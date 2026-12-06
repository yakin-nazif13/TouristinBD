-- TouristinBD: everything the site keeps permanently, in the owner's free Supabase project.
-- Run once: Supabase dashboard -> SQL Editor -> New query -> paste this whole file -> Run.
-- Safe to run again (after an update to this file): it only adds what is missing and resets the rules.
--
--   1. saved_places     a signed-in traveller's saved places (each sees only their own)
--   2. problem_reports  "Report a problem" warnings; only the site's server reads and writes them
--   3. visitor_photos   photos travellers upload (signed in with Google); hidden automatically after
--      photo_reports   reports from 3 different signed-in people
--   4. the storage bucket "visitor-photos" for the image files
--   5. visitor_submissions  visitor reviews waiting for an owner (and their decisions); only the server
--
-- The free hosting wipes the server's own disk on every restart, which is why these live here.


-- 1. Saved places ----------------------------------------------------------------------------------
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


-- 2. Problem reports -------------------------------------------------------------------------------
-- Written and read only by the site's server (with the service_role key), which checks every report
-- first (5-500 characters, no links, a known place). No policies = no access for anyone else.
create table if not exists public.problem_reports (
  id          text        primary key,
  place       text        not null check (char_length(place) between 1 and 200),
  tier        text,
  kind        text        not null,
  text        text        not null check (char_length(text) between 5 and 500),
  reported_at timestamptz not null default now(),
  source      text        not null default 'traveller report'
);
create index if not exists problem_reports_recent on public.problem_reports (reported_at desc);
alter table public.problem_reports enable row level security;


-- 3. Visitor photos --------------------------------------------------------------------------------
create table if not exists public.visitor_photos (
  id           uuid        primary key default gen_random_uuid(),
  place_name   text        not null check (char_length(place_name) between 1 and 200),
  path         text        not null unique,          -- file in the bucket: <user id>/<file name>
  caption      text        check (caption is null or char_length(caption) <= 200),
  user_id      uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  created_at   timestamptz not null default now(),
  report_count int         not null default 0,
  hidden       boolean     not null default false
);
create index if not exists visitor_photos_place on public.visitor_photos (place_name, created_at desc);
alter table public.visitor_photos enable row level security;
drop policy if exists "photos: anyone sees shown photos" on public.visitor_photos;
drop policy if exists "photos: signed-in add own"       on public.visitor_photos;
drop policy if exists "photos: owner removes own"       on public.visitor_photos;
create policy "photos: anyone sees shown photos" on public.visitor_photos for select using (not hidden);
-- A signed-in traveller adds their own photo, into their own folder, at most 20 a day.
create policy "photos: signed-in add own" on public.visitor_photos for insert to authenticated with check (
  auth.uid() = user_id and report_count = 0 and hidden = false
  and path like auth.uid()::text || '/%'
  and (select count(*) from public.visitor_photos p
       where p.user_id = auth.uid() and p.created_at > now() - interval '1 day') < 20
);
create policy "photos: owner removes own" on public.visitor_photos for delete using (auth.uid() = user_id);
-- No update rule: only the trigger below changes report_count and hidden.

create table if not exists public.photo_reports (
  photo_id   uuid        not null references public.visitor_photos (id) on delete cascade,
  reporter   uuid        not null default auth.uid() references auth.users (id) on delete cascade,
  reason     text        check (reason is null or char_length(reason) <= 200),
  created_at timestamptz not null default now(),
  primary key (photo_id, reporter)                    -- one report per person per photo
);
alter table public.photo_reports enable row level security;
drop policy if exists "photo reports: signed-in add own" on public.photo_reports;
create policy "photo reports: signed-in add own" on public.photo_reports for insert to authenticated
  with check (auth.uid() = reporter);
-- No read rule: who reported what stays private.

-- Hide a photo once 3 different signed-in people have reported it. Change the 3 here to change the rule.
create or replace function public.photo_reported() returns trigger
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  select count(*) into n from public.photo_reports where photo_id = new.photo_id;
  update public.visitor_photos set report_count = n, hidden = (n >= 3) where id = new.photo_id;
  return new;
end $$;
drop trigger if exists photo_reported on public.photo_reports;
create trigger photo_reported after insert on public.photo_reports
  for each row execute function public.photo_reported();


-- Table access for the Data API. Newer projects no longer grant this automatically; the row rules
-- above still decide which rows each person can touch.
grant select, insert, update, delete on public.saved_places   to authenticated;
grant select                         on public.visitor_photos to anon, authenticated;
grant insert, delete                 on public.visitor_photos to authenticated;
grant insert                         on public.photo_reports  to authenticated;
grant all on public.saved_places, public.problem_reports, public.visitor_photos, public.photo_reports to service_role;


-- 4. The bucket for the image files ----------------------------------------------------------------
-- Public to read (the site shows them), 3 MB at most, JPEG/PNG/WebP only. The page shrinks photos
-- before upload, so most are well under 1 MB; the free plan holds 1 GB.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('visitor-photos', 'visitor-photos', true, 3145728, array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do update set public = true, file_size_limit = 3145728,
  allowed_mime_types = array['image/jpeg', 'image/png', 'image/webp'];
drop policy if exists "visitor photos: signed-in upload to own folder" on storage.objects;
drop policy if exists "visitor photos: owner removes own"              on storage.objects;
create policy "visitor photos: signed-in upload to own folder" on storage.objects for insert to authenticated
  with check (bucket_id = 'visitor-photos' and (storage.foldername(name))[1] = auth.uid()::text);
create policy "visitor photos: owner removes own" on storage.objects for delete to authenticated
  using (bucket_id = 'visitor-photos' and owner_id = auth.uid()::text);


-- 5. Visitor reviews waiting for an owner -----------------------------------------------------------
-- The "Add a review" form keeps each review as a file on the server; on a free host those files vanish
-- at every restart. The server also writes every review and every approve/reject decision here, and a
-- restarted server rebuilds its files from this table. Only the server (service key) reads or writes it:
-- row level security is on and there is no rule for anyone else.
create table if not exists public.visitor_submissions (
  id         text        primary key check (id ~ '^V[0-9T]+-[0-9a-f]{6}$'),
  status     text        not null check (status in ('pending', 'approved', 'rejected', 'ingested')),
  record     jsonb       not null,
  updated_at timestamptz not null default now()
);
alter table public.visitor_submissions enable row level security;
grant all on public.visitor_submissions to service_role;
