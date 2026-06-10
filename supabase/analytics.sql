-- Conform 経営・BI 用スキーマ
-- schema.sql / waitlist_admin.sql 実行後に Supabase SQL Editor で Run

-- ---------------------------------------------------------------------------
-- 1. ウェイトリスト拡張（プラン・流入元）
-- ---------------------------------------------------------------------------

alter table public.waitlist_signups
  add column if not exists plan_id text;

alter table public.waitlist_signups
  add column if not exists utm_source text;

alter table public.waitlist_signups
  add column if not exists utm_medium text;

alter table public.waitlist_signups
  add column if not exists utm_campaign text;

comment on column public.waitlist_signups.plan_id is '例: founders_annual';

-- ---------------------------------------------------------------------------
-- 2. Stripe イベント（監査・再処理用）
-- ---------------------------------------------------------------------------

create table if not exists public.stripe_events (
  id text primary key,
  type text not null,
  payload jsonb not null,
  processed_at timestamptz,
  error text,
  created_at timestamptz not null default now()
);

create index if not exists stripe_events_type_idx on public.stripe_events (type);
create index if not exists stripe_events_created_at_idx on public.stripe_events (created_at desc);

alter table public.stripe_events enable row level security;

-- ---------------------------------------------------------------------------
-- 3. 決済（Stripe → 正規化。BI・売上集計の中心）
-- ---------------------------------------------------------------------------

create table if not exists public.payments (
  id uuid primary key default gen_random_uuid(),
  stripe_event_id text references public.stripe_events (id),
  stripe_customer_id text,
  stripe_checkout_session_id text,
  stripe_subscription_id text,
  stripe_invoice_id text,
  email text,
  waitlist_id uuid references public.waitlist_signups (id),
  plan_id text,
  amount_cents integer not null,
  currency text not null default 'jpy',
  status text not null default 'succeeded',
  paid_at timestamptz not null,
  created_at timestamptz not null default now()
);

create unique index if not exists payments_stripe_invoice_id_uidx
  on public.payments (stripe_invoice_id)
  where stripe_invoice_id is not null;

create index if not exists payments_paid_at_idx on public.payments (paid_at desc);
create index if not exists payments_email_idx on public.payments (email);
create index if not exists payments_plan_id_idx on public.payments (plan_id);

alter table public.payments enable row level security;

-- ---------------------------------------------------------------------------
-- 4. 管理用ビュー（Metabase / Supabase Chart からそのまま使える）
-- ---------------------------------------------------------------------------

-- 日別登録数
create or replace view public.v_signups_daily as
select
  date_trunc('day', created_at at time zone 'Asia/Tokyo')::date as signup_date,
  count(*)::int as signups,
  count(*) filter (where plan_id = 'founders_annual')::int as founders_signups
from public.waitlist_signups
group by 1
order by 1 desc;

-- 時間帯別（タイミング分析）
create or replace view public.v_signups_by_hour as
select
  extract(hour from created_at at time zone 'Asia/Tokyo')::int as hour_jst,
  count(*)::int as signups
from public.waitlist_signups
group by 1
order by 1;

-- 流入元 × プラン
create or replace view public.v_signups_by_source as
select
  coalesce(source, 'unknown') as source,
  coalesce(plan_id, 'none') as plan_id,
  count(*)::int as signups,
  min(created_at) as first_at,
  max(created_at) as last_at
from public.waitlist_signups
group by 1, 2
order by signups desc;

-- 日別売上
create or replace view public.v_revenue_daily as
select
  date_trunc('day', paid_at at time zone 'Asia/Tokyo')::date as revenue_date,
  count(*)::int as payment_count,
  sum(amount_cents)::bigint as amount_cents,
  sum(amount_cents) / 100.0 as amount_yen
from public.payments
where status = 'succeeded'
group by 1
order by 1 desc;

-- ファネル（登録 → 課金）
create or replace view public.v_funnel as
select
  (select count(*)::int from public.waitlist_signups) as total_registered,
  (select count(*)::int from public.waitlist_signups where status in ('paid', 'active')) as total_paid,
  (select count(*)::int from public.waitlist_signups where status = 'invited') as total_invited,
  (select coalesce(sum(amount_cents), 0)::bigint from public.payments where status = 'succeeded') as total_revenue_cents,
  (select coalesce(sum(amount_cents), 0) / 100.0 from public.payments where status = 'succeeded') as total_revenue_yen;

-- KPI サマリー（ダッシュボード1枚目）
-- max_slots はアプリの WAITLIST_MAX（既定 100）。変更時は Metabase で定数を上書き可。
create or replace view public.v_management_summary as
select
  w.total_registered,
  100 as max_slots,
  greatest(0, 100 - w.total_registered) as remaining_slots,
  w.signups_last_7d,
  w.signups_last_24h,
  coalesce(r.revenue_last_7d_yen, 0) as revenue_last_7d_yen,
  coalesce(r.revenue_all_time_yen, 0) as revenue_all_time_yen,
  coalesce(f.total_paid, 0) as paid_users,
  case
    when w.total_registered > 0
    then round(100.0 * coalesce(f.total_paid, 0) / w.total_registered, 1)
    else 0
  end as conversion_rate_pct
from (
  select
    count(*)::int as total_registered,
    count(*) filter (where created_at >= now() - interval '7 days')::int as signups_last_7d,
    count(*) filter (where created_at >= now() - interval '24 hours')::int as signups_last_24h
  from public.waitlist_signups
) w
cross join (select * from public.v_funnel) f
left join (
  select
    coalesce(sum(amount_cents) filter (where paid_at >= now() - interval '7 days'), 0) / 100.0 as revenue_last_7d_yen,
    coalesce(sum(amount_cents), 0) / 100.0 as revenue_all_time_yen
  from public.payments
  where status = 'succeeded'
) r on true;

-- 週次トレンド（登録 + 売上）
create or replace view public.v_weekly_trends as
with signup_weeks as (
  select
    date_trunc('week', created_at at time zone 'Asia/Tokyo')::date as week_start,
    count(*)::int as signups
  from public.waitlist_signups
  group by 1
),
revenue_weeks as (
  select
    date_trunc('week', paid_at at time zone 'Asia/Tokyo')::date as week_start,
    sum(amount_cents) / 100.0 as revenue_yen
  from public.payments
  where status = 'succeeded'
  group by 1
),
all_weeks as (
  select week_start from signup_weeks
  union
  select week_start from revenue_weeks
)
select
  w.week_start,
  coalesce(s.signups, 0) as signups,
  coalesce(r.revenue_yen, 0) as revenue_yen
from all_weeks w
left join signup_weeks s using (week_start)
left join revenue_weeks r using (week_start)
order by w.week_start desc;
