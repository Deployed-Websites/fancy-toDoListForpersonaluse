-- Real push setup for the task dashboard. Paste ALL of this into Supabase -> SQL Editor -> New query -> Run.
-- Safe to run again. Use the generated copy (supabase-push-setup.local.sql) from setup-push.mjs: it already has your secret filled in.

-- 1. Extensions the schedule needs
do $$ begin create extension if not exists pg_cron with schema pg_catalog; exception when others then raise notice 'pg_cron: %', sqlerrm; end $$;
do $$ begin create extension if not exists pg_net with schema extensions; exception when others then raise notice 'pg_net: %', sqlerrm; end $$;

-- 2. Tables
create table if not exists public.notif_settings (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  ov jsonb not null default '{}'::jsonb,
  cfg jsonb not null default '{}'::jsonb,
  tz text,
  updated timestamptz not null default now());
create table if not exists public.push_subs (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  endpoint text not null unique,
  p256dh text not null,
  auth text not null,
  device text,
  min_level text not null default 'low' check (min_level in ('low','med','high','crit')),
  created timestamptz not null default now(),
  last_ok timestamptz,
  muted jsonb not null default '[]'::jsonb);
-- for installs made before per-device project hiding existed (safe to run again)
alter table public.push_subs add column if not exists muted jsonb not null default '[]'::jsonb;
create table if not exists public.push_state (
  user_id uuid primary key references auth.users(id) on delete cascade,
  st jsonb not null default '{}'::jsonb,
  updated timestamptz not null default now());

-- 3. Row level security: you can only see and change your own rows. push_state is for the server function only.
alter table public.notif_settings enable row level security;
alter table public.push_subs enable row level security;
alter table public.push_state enable row level security;
drop policy if exists own_settings on public.notif_settings;
create policy own_settings on public.notif_settings for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
drop policy if exists own_subs on public.push_subs;
create policy own_subs on public.push_subs for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
revoke all on public.notif_settings, public.push_subs, public.push_state from anon;
revoke all on public.push_state from authenticated;
grant select, insert, update, delete on public.notif_settings to authenticated;
grant select, insert, update, delete on public.push_subs to authenticated;

-- The server function runs as service_role. With automatic API grants switched off it gets nothing unless we say so,
-- including on your existing tasks and app_state tables that it reads.
grant usage on schema public to service_role;
grant select, insert, update, delete on public.notif_settings, public.push_subs, public.push_state to service_role;
grant select on public.tasks, public.app_state to service_role;

-- 4. The secret the schedule sends to the function so only the schedule can trigger a run
do $$
begin
  if exists (select 1 from vault.secrets where name = 'push_cron_secret') then
    perform vault.update_secret((select id from vault.secrets where name = 'push_cron_secret'), '__CRON_SECRET__');
  else
    perform vault.create_secret('__CRON_SECRET__', 'push_cron_secret', 'Shared secret for the push-check schedule');
  end if;
end $$;

-- 5. The schedule: every 5 minutes to begin with. The Notifications tab changes it from then on.
select cron.schedule(
  'push-check',
  '*/5 * * * *',
  $cmd$
  select net.http_post(
    url := 'https://vtivmamvsjmpqritbfzw.supabase.co/functions/v1/push-check',
    headers := jsonb_build_object('Content-Type', 'application/json',
      'x-cron-secret', (select decrypted_secret from vault.decrypted_secrets where name = 'push_cron_secret')),
    body := '{}'::jsonb,
    timeout_milliseconds := 20000)
  $cmd$);

-- 6. Lets the Notifications tab change the schedule (only the schedule text, nothing else)
create or replace function public.set_push_schedule(expr text)
returns text language plpgsql security definer set search_path = public, cron as $$
declare jid bigint;
begin
  if auth.uid() is null then raise exception 'not signed in'; end if;
  if expr is null or length(expr) > 120 or expr !~ '^[0-9*/,-]+( [0-9*/,-]+){4}$' then raise exception 'not a valid schedule'; end if;
  select jobid into jid from cron.job where jobname = 'push-check';
  if jid is null then raise exception 'the push-check job does not exist'; end if;
  perform cron.alter_job(jid, schedule := expr);
  return expr;
end $$;
revoke all on function public.set_push_schedule(text) from public, anon;
grant execute on function public.set_push_schedule(text) to authenticated;

-- 7. Lets the tab show that the schedule is really running
create or replace function public.push_status()
returns jsonb language plpgsql security definer set search_path = public, cron, net as $$
declare jid bigint; sch text; act boolean; lrun timestamptz; lstat text; lcode int; lat timestamptz;
begin
  if auth.uid() is null then raise exception 'not signed in'; end if;
  select jobid, schedule, active into jid, sch, act from cron.job where jobname = 'push-check';
  select start_time, status into lrun, lstat from cron.job_run_details where jobid = jid order by start_time desc limit 1;
  select status_code, created into lcode, lat from net._http_response order by created desc limit 1;
  return jsonb_build_object('schedule', sch, 'active', act, 'last_run', lrun, 'last_run_status', lstat, 'last_http', lcode, 'last_http_at', lat);
end $$;
revoke all on function public.push_status() from public, anon;
grant execute on function public.push_status() to authenticated;

-- 8. Done. You should see the job listed here:
select jobid, jobname, schedule, active from cron.job where jobname = 'push-check';
