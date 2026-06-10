-- Metabase 用 read-only ロール（任意・本番 BI 接続時）
-- Supabase SQL Editor で Run 後、Metabase にこのユーザーの接続文字列を渡す

do $$
begin
  if not exists (select from pg_roles where rolname = 'metabase_readonly') then
    create role metabase_readonly login password 'CHANGE_ME_STRONG_PASSWORD';
  end if;
end
$$;

grant usage on schema public to metabase_readonly;
grant select on all tables in schema public to metabase_readonly;
grant select on all sequences in schema public to metabase_readonly;
alter default privileges in schema public grant select on tables to metabase_readonly;

-- ビューにも select
grant select on public.v_signups_daily to metabase_readonly;
grant select on public.v_signups_by_hour to metabase_readonly;
grant select on public.v_signups_by_source to metabase_readonly;
grant select on public.v_revenue_daily to metabase_readonly;
grant select on public.v_funnel to metabase_readonly;
grant select on public.v_management_summary to metabase_readonly;
grant select on public.v_weekly_trends to metabase_readonly;

-- 接続例（Supabase → Settings → Database → Connection string）
-- postgresql://metabase_readonly:PASSWORD@db.xxxx.supabase.co:5432/postgres
