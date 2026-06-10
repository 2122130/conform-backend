-- Conform edit_logs — run in Supabase SQL Editor
create extension if not exists "pgcrypto";

create table if not exists public.edit_logs (
  id uuid primary key default gen_random_uuid(),
  user_prompt text not null,
  parsed_tasks jsonb not null default '{}'::jsonb,
  is_undone boolean not null default false,
  created_at timestamptz not null default now()
);

create index if not exists edit_logs_created_at_idx on public.edit_logs (created_at desc);
create index if not exists edit_logs_is_undone_idx on public.edit_logs (is_undone);

-- RLS: enable and allow service_role key from backend only
alter table public.edit_logs enable row level security;

-- Service role bypasses RLS. For anon key, add policies as needed:
-- create policy "service insert" on public.edit_logs for insert to authenticated with check (true);
