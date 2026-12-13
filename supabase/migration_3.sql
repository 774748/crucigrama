-- Migration 3: public day stats, public global ranking

create or replace function public.day_stats(p_date date)
returns table (players bigint, avg_seconds int, best_seconds int)
language sql stable security definer set search_path = public as $$
  select count(*), avg(final_seconds)::int, min(final_seconds)
    from results
   where puzzle_date = p_date and finished_at is not null and not gave_up;
$$;

revoke execute on function public.day_stats(date) from public;
grant execute on function public.day_stats(date), public.global_day(date, int) to anon, authenticated;
