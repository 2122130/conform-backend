-- waitlist_signups 拡張（登録者管理・課金判断用）
-- Supabase SQL Editor で schema.sql 実行後に、必要ならこちらも実行

alter table public.waitlist_signups
  add column if not exists status text not null default 'registered';

alter table public.waitlist_signups
  add column if not exists plan text;

alter table public.waitlist_signups
  add column if not exists paid_at timestamptz;

comment on column public.waitlist_signups.status is 'registered | invited | paid | active';
comment on column public.waitlist_signups.plan is '例: beta_1yr_5000';

create index if not exists waitlist_signups_status_idx
  on public.waitlist_signups (status);
