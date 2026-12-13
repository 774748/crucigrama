-- Migration 2: give up (reveal all) excludes from rankings

alter table public.results add column if not exists gave_up boolean not null default false;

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

revoke execute on function public.give_up_puzzle(date) from public, anon;
grant execute on function public.give_up_puzzle(date) to authenticated;
