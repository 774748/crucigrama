-- Migration 4: pause support for the official time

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
