-- Crucigrama Diario: competition schema (run once in Supabase > SQL Editor)

create extension if not exists pgcrypto with schema extensions;

-- Tables ---------------------------------------------------------------

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  nickname text not null
    check (char_length(nickname) between 3 and 20 and nickname ~ '^[A-Za-z0-9_ÁÉÍÓÚÜÑáéíóúüñ]+$'),
  created_at timestamptz not null default now()
);

create unique index profiles_nickname_key on public.profiles (lower(nickname));

create table public.solutions (
  puzzle_date date primary key,
  answer_hash text not null
);

create table public.results (
  user_id uuid not null references public.profiles(id) on delete cascade,
  puzzle_date date not null references public.solutions(puzzle_date) on delete cascade,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  checks int not null default 0,
  reveals int not null default 0,
  raw_seconds int,
  final_seconds int,
  gave_up boolean not null default false,
  primary key (user_id, puzzle_date)
);
create index results_date_idx on public.results (puzzle_date, final_seconds);

create table public.leagues (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(name) between 3 and 30),
  code text not null unique,
  owner_id uuid not null references public.profiles(id) on delete cascade,
  created_at timestamptz not null default now()
);

create table public.league_members (
  league_id uuid not null references public.leagues(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  joined_at timestamptz not null default now(),
  primary key (league_id, user_id)
);
create index league_members_user_idx on public.league_members (user_id);

-- Row level security ---------------------------------------------------

alter table public.profiles enable row level security;
alter table public.solutions enable row level security;
alter table public.results enable row level security;
alter table public.leagues enable row level security;
alter table public.league_members enable row level security;

create or replace function public.is_member(p_league uuid)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from league_members where league_id = p_league and user_id = auth.uid());
$$;

create policy "profiles: read" on public.profiles for select to authenticated using (true);
create policy "profiles: create own" on public.profiles for insert to authenticated with check (id = auth.uid());
create policy "profiles: update own" on public.profiles for update to authenticated using (id = auth.uid()) with check (id = auth.uid());

create policy "results: read own" on public.results for select to authenticated using (user_id = auth.uid());

create policy "leagues: read if member" on public.leagues for select to authenticated using (public.is_member(id));
create policy "members: read if member" on public.league_members for select to authenticated using (public.is_member(league_id));

-- solutions: no policies, only the service key (GitHub workflow) can write or read it.

-- Game functions -------------------------------------------------------

create or replace function public.start_puzzle(p_date date)
returns timestamptz language plpgsql security definer set search_path = public as $$
declare v_start timestamptz;
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  if not exists (select 1 from profiles where id = auth.uid()) then raise exception 'nickname required'; end if;
  if not exists (select 1 from solutions where puzzle_date = p_date) then raise exception 'unknown puzzle'; end if;
  insert into results (user_id, puzzle_date) values (auth.uid(), p_date) on conflict do nothing;
  select started_at into v_start from results where user_id = auth.uid() and puzzle_date = p_date;
  return v_start;
end $$;

create or replace function public.finish_puzzle(p_date date, p_answer text, p_checks int, p_reveals int)
returns int language plpgsql security definer set search_path = public as $$
declare
  v_row results;
  v_raw int;
  v_final int;
begin
  select * into v_row from results where user_id = auth.uid() and puzzle_date = p_date for update;
  if not found then raise exception 'puzzle not started'; end if;
  if v_row.gave_up then return null; end if;
  if v_row.finished_at is not null then return v_row.final_seconds; end if;
  if encode(extensions.digest(upper(p_answer), 'sha256'), 'hex')
     <> (select answer_hash from solutions where puzzle_date = p_date) then
    raise exception 'wrong answer';
  end if;
  v_raw := greatest(1, extract(epoch from now() - v_row.started_at)::int);
  v_final := v_raw + greatest(p_checks, 0) * 30 + greatest(p_reveals, 0) * 60;
  update results set finished_at = now(), checks = greatest(p_checks, 0), reveals = greatest(p_reveals, 0),
         raw_seconds = v_raw, final_seconds = v_final
   where user_id = auth.uid() and puzzle_date = p_date;
  return v_final;
end $$;

create or replace function public.give_up_puzzle(p_date date)
returns void language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception 'not authenticated'; end if;
  update results set gave_up = true, finished_at = coalesce(finished_at, now()), final_seconds = null, raw_seconds = null
   where user_id = auth.uid() and puzzle_date = p_date and finished_at is null;
end $$;

-- Leagues --------------------------------------------------------------

create or replace function public.create_league(p_name text)
returns table (id uuid, code text) language plpgsql security definer set search_path = public as $$
declare
  v_code text;
  v_id uuid;
  chars text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
begin
  if not exists (select 1 from profiles where profiles.id = auth.uid()) then raise exception 'nickname required'; end if;
  if (select count(*) from leagues where owner_id = auth.uid()) >= 10 then raise exception 'too many leagues'; end if;
  loop
    v_code := (select string_agg(substr(chars, 1 + floor(random() * length(chars))::int, 1), '') from generate_series(1, 6));
    exit when not exists (select 1 from leagues where leagues.code = v_code);
  end loop;
  insert into leagues (name, code, owner_id) values (trim(p_name), v_code, auth.uid()) returning leagues.id into v_id;
  insert into league_members (league_id, user_id) values (v_id, auth.uid());
  return query select v_id, v_code;
end $$;

create or replace function public.join_league(p_code text)
returns table (id uuid, name text) language plpgsql security definer set search_path = public as $$
declare v_league leagues;
begin
  if not exists (select 1 from profiles where profiles.id = auth.uid()) then raise exception 'nickname required'; end if;
  select * into v_league from leagues where leagues.code = upper(trim(p_code));
  if not found then raise exception 'league not found'; end if;
  if (select count(*) from league_members where league_id = v_league.id) >= 50 then raise exception 'league full'; end if;
  insert into league_members (league_id, user_id) values (v_league.id, auth.uid()) on conflict do nothing;
  return query select v_league.id, v_league.name;
end $$;

create or replace function public.leave_league(p_league uuid)
returns void language sql security definer set search_path = public as $$
  delete from league_members where league_id = p_league and user_id = auth.uid();
$$;

create or replace function public.my_leagues()
returns table (id uuid, name text, code text, members bigint, is_owner boolean)
language sql stable security definer set search_path = public as $$
  select l.id, l.name, l.code, (select count(*) from league_members m where m.league_id = l.id), l.owner_id = auth.uid()
    from leagues l join league_members me on me.league_id = l.id and me.user_id = auth.uid()
   order by l.created_at;
$$;

-- Rankings -------------------------------------------------------------

create or replace function public.league_day(p_league uuid, p_date date)
returns table (pos bigint, nickname text, final_seconds int, checks int, reveals int, is_me boolean)
language sql stable security definer set search_path = public as $$
  select rank() over (order by r.final_seconds), p.nickname, r.final_seconds, r.checks, r.reveals, p.id = auth.uid()
    from league_members m
    join profiles p on p.id = m.user_id
    join results r on r.user_id = m.user_id and r.puzzle_date = p_date and r.finished_at is not null and not r.gave_up
   where m.league_id = p_league and public.is_member(p_league)
   order by r.final_seconds;
$$;

create or replace function public.league_week(p_league uuid, p_date date)
returns table (pos bigint, nickname text, points bigint, days_played bigint, is_me boolean)
language sql stable security definer set search_path = public as $$
  with daily as (
    select r.user_id, r.puzzle_date,
           rank() over (partition by r.puzzle_date order by r.final_seconds) as day_pos
      from results r join league_members m on m.user_id = r.user_id and m.league_id = p_league
     where r.finished_at is not null and not r.gave_up
       and r.puzzle_date between date_trunc('week', p_date)::date and date_trunc('week', p_date)::date + 6
  ), totals as (
    select user_id,
           sum(coalesce((array[10, 8, 6, 5, 4, 3, 2, 1])[day_pos], 0)) as points,
           count(*) as days_played
      from daily group by user_id
  )
  select rank() over (order by t.points desc), p.nickname, t.points, t.days_played, p.id = auth.uid()
    from totals t join profiles p on p.id = t.user_id
   where public.is_member(p_league)
   order by t.points desc, p.nickname;
$$;

create or replace function public.league_alltime(p_league uuid)
returns table (nickname text, wins bigint, played bigint, best_seconds int, avg_seconds int, is_me boolean)
language sql stable security definer set search_path = public as $$
  with daily as (
    select r.user_id, r.final_seconds,
           rank() over (partition by r.puzzle_date order by r.final_seconds) as day_pos
      from results r join league_members m on m.user_id = r.user_id and m.league_id = p_league
     where r.finished_at is not null and not r.gave_up
  )
  select p.nickname, count(*) filter (where day_pos = 1), count(*), min(final_seconds), avg(final_seconds)::int, p.id = auth.uid()
    from daily d join profiles p on p.id = d.user_id
   where public.is_member(p_league)
   group by p.id, p.nickname
   order by 2 desc, 4;
$$;

create or replace function public.global_day(p_date date, p_limit int default 100)
returns table (pos bigint, nickname text, final_seconds int, is_me boolean)
language sql stable security definer set search_path = public as $$
  select * from (
    select rank() over (order by r.final_seconds) as pos, p.nickname, r.final_seconds, p.id = auth.uid() as is_me
      from results r join profiles p on p.id = r.user_id
     where r.puzzle_date = p_date and r.finished_at is not null and not r.gave_up
  ) t
  where t.pos <= least(p_limit, 500) or t.is_me
  order by t.pos;
$$;

create or replace function public.my_stats()
returns table (played bigint, best_seconds int, avg_seconds int, current_streak int, max_streak int)
language sql stable security definer set search_path = public as $$
  with days as (
    select puzzle_date, final_seconds,
           puzzle_date - (row_number() over (order by puzzle_date))::int as grp
      from results where user_id = auth.uid() and finished_at is not null and not gave_up
  ), streaks as (
    select grp, count(*)::int as len, max(puzzle_date) as last_day from days group by grp
  )
  select (select count(*) from days),
         (select min(final_seconds) from days),
         (select avg(final_seconds)::int from days),
         coalesce((select len from streaks where last_day >= current_date - 1 order by last_day desc limit 1), 0),
         coalesce((select max(len) from streaks), 0);
$$;

-- Permissions ----------------------------------------------------------

revoke execute on function
  public.start_puzzle(date), public.finish_puzzle(date, text, int, int), public.give_up_puzzle(date),
  public.create_league(text), public.join_league(text), public.leave_league(uuid), public.my_leagues(),
  public.league_day(uuid, date), public.league_week(uuid, date), public.league_alltime(uuid),
  public.global_day(date, int), public.my_stats(), public.is_member(uuid)
from public, anon;
grant execute on function
  public.start_puzzle(date), public.finish_puzzle(date, text, int, int), public.give_up_puzzle(date),
  public.create_league(text), public.join_league(text), public.leave_league(uuid), public.my_leagues(),
  public.league_day(uuid, date), public.league_week(uuid, date), public.league_alltime(uuid),
  public.global_day(date, int), public.my_stats(), public.is_member(uuid)
to authenticated;

create or replace function public.day_stats(p_date date)
returns table (players bigint, avg_seconds int, best_seconds int)
language sql stable security definer set search_path = public as $$
  select count(*), avg(final_seconds)::int, min(final_seconds)
    from results
   where puzzle_date = p_date and finished_at is not null and not gave_up;
$$;

revoke execute on function public.day_stats(date) from public;
grant execute on function public.day_stats(date), public.global_day(date, int) to anon, authenticated;

alter table public.results add column if not exists paused_at timestamptz;
alter table public.results add column if not exists paused_seconds int not null default 0;

create or replace function public.pause_puzzle(p_date date)
returns void language sql security definer set search_path = public as $$
  update results set paused_at = now()
   where user_id = auth.uid() and puzzle_date = p_date and finished_at is null and paused_at is null;
$$;

create or replace function public.resume_puzzle(p_date date)
returns int language plpgsql security definer set search_path = public as $$
declare v int;
begin
  update results
     set paused_seconds = paused_seconds + extract(epoch from now() - paused_at)::int, paused_at = null
   where user_id = auth.uid() and puzzle_date = p_date and paused_at is not null;
  select paused_seconds into v from results where user_id = auth.uid() and puzzle_date = p_date;
  return coalesce(v, 0);
end $$;

create or replace function public.finish_puzzle(p_date date, p_answer text, p_checks int, p_reveals int)
returns int language plpgsql security definer set search_path = public as $$
declare
  v_row results;
  v_raw int;
  v_final int;
begin
  select * into v_row from results where user_id = auth.uid() and puzzle_date = p_date for update;
  if not found then raise exception 'puzzle not started'; end if;
  if v_row.gave_up then return null; end if;
  if v_row.finished_at is not null then return v_row.final_seconds; end if;
  if encode(extensions.digest(upper(p_answer), 'sha256'), 'hex')
     <> (select answer_hash from solutions where puzzle_date = p_date) then
    raise exception 'wrong answer';
  end if;
  v_raw := greatest(1, extract(epoch from now() - v_row.started_at)::int - v_row.paused_seconds
           - coalesce(extract(epoch from now() - v_row.paused_at)::int, 0));
  v_final := v_raw + greatest(p_checks, 0) * 30 + greatest(p_reveals, 0) * 60;
  update results set finished_at = now(), paused_at = null, checks = greatest(p_checks, 0), reveals = greatest(p_reveals, 0),
         raw_seconds = v_raw, final_seconds = v_final
   where user_id = auth.uid() and puzzle_date = p_date;
  return v_final;
end $$;

revoke execute on function public.pause_puzzle(date), public.resume_puzzle(date) from public, anon;
grant execute on function public.pause_puzzle(date), public.resume_puzzle(date) to authenticated;
