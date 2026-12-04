-- TouristinBD: saved places for signed-in travellers.
-- Run once in the Supabase dashboard: SQL Editor -> New query -> paste -> Run.
-- Each traveller can read, add and remove only their own rows.

create table if not exists public.saved_places (
  user_id    uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  place_name text        not null check (char_length(place_name) between 1 and 200),
  tier       text,
  note       text        check (note is null or char_length(note) <= 500),
  saved_at   timestamptz not null default now(),
  primary key (user_id, place_name)
);

alter table public.saved_places enable row level security;

drop policy if exists "own rows: read"   on public.saved_places;
drop policy if exists "own rows: add"    on public.saved_places;
drop policy if exists "own rows: change" on public.saved_places;
drop policy if exists "own rows: remove" on public.saved_places;

create policy "own rows: read"   on public.saved_places for select using (auth.uid() = user_id);
create policy "own rows: add"    on public.saved_places for insert with check (auth.uid() = user_id);
create policy "own rows: change" on public.saved_places for update using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "own rows: remove" on public.saved_places for delete using (auth.uid() = user_id);
