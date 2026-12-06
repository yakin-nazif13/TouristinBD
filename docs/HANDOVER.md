# TouristinBD handover

For the people who will run TouristinBD after its developers: an **owner** who uses the admin panel and does not
program, and a **technical maintainer** who sets things up once and is called when something breaks. Sections 1–3
are for both; section 4 is for the maintainer; section 5 is for the owner.

State described: 6 December 2026, branch `traveller-features` at `799fcc2` plus the audit's uncommitted changes
(listed in `docs/FINAL_ASSESSMENT_2026-12-06.md`). The research side is in `research/`.

More detail, linked where needed: [DEPLOYMENT.md](DEPLOYMENT.md), [ADMIN_PANEL.md](ADMIN_PANEL.md),
[VISITOR_SUBMISSIONS.md](VISITOR_SUBMISSIONS.md), [COLLECTION_STEPS.md](COLLECTION_STEPS.md).

---

## 1. What it is

A website for travellers in Bangladesh: "I'm stuck somewhere: what would a local tell me?" It answers from
15,466 traveller reviews (Google Maps, YouTube, Booking.com and visitors) in Bangla, Banglish and English.

* **Near me** (25 / 50 / 100 km) with places sorted into *hidden gems*, *lesser-known* and *popular*.
* **Place pages**: what to do, eat, how to get there, tips and warnings, each line linked to the review it came from.
* **7-day travel alerts**: news naming a place or a Hill Tracts district, plus travellers' "Report a problem" warnings.
* **Chat**, **trip planner**, **compare**, **"too crowded?"** (suggests alternatives, never fragile places).
* **English / বাংলা** switch; **offline mode** (save a district before losing signal).
* **Google sign-in** for saved places and visitor photos.
* **Admin panel** (`/admin`) for the owners: visitor reviews, review batches, API keys, settings and the
  one-click pipeline that collects and processes new reviews.

## 2. What runs where

| Part | Where | Cost | Keeps data? |
|---|---|---|---|
| Website and API (FastAPI, `backend/`, `frontend/`) | Render free web service (`render.yaml`); or any computer with `python -m backend.main` | free | **No**: the disk is wiped on each restart and deploy. The database is rebuilt from `data/*.csv` at every deploy. |
| Review data and every processed output | the GitHub repository (`data/`) | free | Yes: git is the record of the data |
| Pipeline (collect → clean → topics → places → tiers → tests) | GitHub Actions, `.github/workflows/pipeline.yml`, started from the panel or weekly | free minutes; collectors may cost money (below) | Saves results as a commit, only if every test passes |
| Tests on every push | GitHub Actions, `.github/workflows/ci.yml` (40 of the 41 test files) | free | — |
| Saved places, problem reports, visitor photos, pending visitor reviews, Google sign-in | Supabase free project (Singapore) | free | Yes |
| Owner accounts (live site) | Render environment settings (`TOURISTINBD_ADMIN_PASSWORD`, `TOURISTINBD_ADMIN_OWNERS`) | — | Yes |
| API keys (Apify, YouTube, Gemini) | GitHub Actions secrets, pasted in the panel | — | Yes; cannot be read back, only replaced |

```
 traveller ──► Render (site + API, SQLite rebuilt from data/) ──► Supabase (sign-in, saved places,
                    ▲                    │                         reports, photos, pending reviews)
                    │ redeploys on push  │ owner presses "Run"
                    │                    ▼
              GitHub repo  ◄── commit ── GitHub Actions pipeline ──► Apify (Google Maps), YouTube API,
                                                                     Gemini, OpenStreetMap, Wikidata
```

### What it can cost

| Service | What spends | Limit in place |
|---|---|---|
| Apify (Google Maps; Booking.com, TripAdvisor, Agoda when switched on) | each collection run | **US$ 4 a month** (`monthly_cap_usd`, editable in Settings). The real spend is read from the Apify account before each run; a run that would pass the limit is reduced or skipped. The panel shows the maximum and asks before a paid run. The weekly run spends only if *Let the weekly run spend* is on (off now). |
| YouTube Data API | free daily quota (10,000 units) | 20 places per run ≈ 2,100 units; the panel refuses more than 90 |
| Gemini | free daily quota for reading reviews and naming topics | reading stops cleanly when the quota is used up; renaming topics shows its cost and asks first |
| Render, Supabase, GitHub | nothing on the free plans | — |

## 3. State on 6 December 2026

| | |
|---|---|
| Traveller site | ✅ works locally: 51 of 53 checked API calls behave as expected (the other 2 ask for something the page never asks for) |
| Admin panel and pipeline | ✅ connected to GitHub; 3 runs from the panel, including one paid run, all steps passed |
| Supabase | ✅ sign-in, saved places, photos, problem reports tested live; the pending visitor reviews table (section 5 of `config/supabase_setup.sql`) created and tested live, 8 of 8 checks |
| Public website | ⏸️ **not deployed, on purpose**: the owner wants everything checked on the project computer first. `render.yaml` is ready and tested |
| Google sign-in for the public | ⏸️ the Google OAuth app stays in **Testing** mode (only listed test users can sign in, §4.2) until the site goes public |
| `main` branch | kept the same as `traveller-features` (fast-forward only); check with `git log -1 origin/main` |

---

## 4. Setting it up (maintainer)

### 4.1 On a computer

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements-api.txt     # Windows; on Mac/Linux .venv/bin/pip
.venv/Scripts/python scripts/build_phase8_database.py # data/*.csv -> data/touristinbd.db
.venv/Scripts/python -m backend.main                  # http://127.0.0.1:8000/app/ and /admin
```

Settings go in a file named `.env` at the top of the project (never committed; git ignores it). The server reads
it at start; restart after changing it. The variables are the same as on Render (§4.4).

`requirements.txt` (torch, BERTopic …) is only needed to rerun the topic model. On the original laptop torch
cannot load (Windows Smart App Control); the pipeline on GitHub has no such problem.

### 4.2 Supabase (once)

1. supabase.com → the project → **SQL Editor** → New query → paste **all** of `config/supabase_setup.sql` → Run.
   It is safe to run again. **It must be run again now**: section 5 (`visitor_submissions`, the pending
   visitor reviews) was added on 6 Dec and is not in the live project yet. Until it is, the server prints
   one warning and keeps pending reviews in its own files, which the free Render plan erases.
2. **Authentication → Sign In / Providers → Google**: on, with a Google OAuth client ID and secret.
3. **Authentication → URL Configuration**: Site URL = the public address (`https://<service>.onrender.com/app/`);
   add it and `http://127.0.0.1:8000/app/` to Redirect URLs.
4. **Publishing Google sign-in.** Google Cloud Console → the OAuth app's consent screen / audience → *Publish
   app* (from *Testing* to *In production*). Until then only the test users listed there can sign in. The site
   asks only for basic sign-in information (email, name); Google may still ask to verify the app's name and
   logo, which can take some days. Do this before the site is announced, not on the day.
5. **Project Settings → API**: copy the Project URL, the `anon` key and the `service_role` key into the server's
   settings. The `service_role` key is secret: server settings only, never a page, a chat or git.

What is in Supabase and who can touch it: saved places (each person only their own), problem reports and pending
visitor reviews (only the server, with the service key), visitor photos (anyone sees; signed-in users add;
3 reports hide a photo). Row-level security was checked on 6 Dec with the public key: it can neither read nor write
problem reports.

### 4.3 GitHub (once)

* **Token** for the panel's pipeline button: made by the repository owner (GitHub → Settings → Developer settings
  → Fine-grained token, this repository only, *Actions*, *Secrets* and *Contents*: read and write; set an expiry
  and a calendar reminder). Details: ADMIN_PANEL.md, "Connecting it to GitHub".
* **API keys** are then pasted in the panel (§5.2), not in GitHub's own pages.

### 4.4 Render (once): the public site

Nobody has done this yet. About 20 minutes.

1. render.com → sign in with GitHub → **New → Blueprint** → choose the repository and the branch `main`.
2. Render reads `render.yaml` and asks for each secret. Fill in:

   | Variable | Value |
   |---|---|
   | `TOURISTINBD_ADMIN_PASSWORD` | the owners' shared password, 10+ characters, not used anywhere else |
   | `TOURISTINBD_ADMIN_OWNERS` | owner emails separated by commas |
   | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY` | from §4.2 step 5 |
   | `GITHUB_REPO` | `yakin-nazif13/TouristinBD` |
   | `GITHUB_TOKEN` | the token from §4.3 |
   | `GITHUB_BRANCH` | `main` |

   Any of them can be left empty: that part switches itself off and the panel says so. `FORWARDED_ALLOW_IPS` is
   already set in the blueprint (it lets the spam limits see each visitor's own address behind Render's proxy).
3. Create. The build installs `requirements-api.txt` and builds the database (a few minutes).
4. Check: `https://<service>.onrender.com/health` says the database is ready; `/app/` loads; `/admin` lets an
   owner sign in; the Pipeline box says *Connected*.
5. Put the address into Supabase (§4.2 step 3).

The free instance sleeps after about 15 minutes without visitors and takes about 30 seconds to wake. For the demo,
open the site a minute before.

**Changing an owner or the password later**: Render → the service → **Environment** → edit → *Save, rebuild and
deploy*. Changing the password signs everyone out. Owners listed there cannot be removed from the command line;
remove them in Render.

## 5. Owner's guide (no terminal needed)

Open `/admin` (or the "Owner login" link in the site's footer) and sign in with your email and the shared password.
Five wrong passwords lock that email for 15 minutes.

### 5.1 Visitor reviews

Pending reviews show as cards. **Approve** (give a reason; for a new place also choose its division) or
**Reject** (give a reason). Your email is recorded on each decision. With Supabase section 5 in place, pending
and approved reviews survive restarts.

*Add N approved reviews to the dataset*: on the public site this sends them to the repository, and the next
pipeline run adds them (a free refresh is enough). The panel marks them as added afterwards. No computer or
terminal is needed.

### 5.2 API keys

*Pipeline → API keys*: paste the Apify, YouTube and Gemini keys. Before saving, the server asks the provider whether
the key works:

* **set · checked**: the provider accepted it.
* **"Not saved: …"**: the provider refused it (wrong or revoked key). Nothing was changed.
* **set · not checked**: the provider could not be reached; the key was saved anyway. Check it on the next run.

Keys cannot be read back, only replaced. Each new maintainer pastes their own.

### 5.3 Settings

Sources on/off (Google Maps, YouTube, OpenStreetMap on; Booking.com, TripAdvisor, Agoda off), the monthly money
limit, YouTube places per run, the Gemini model name (when Google retires a model, type the new name here),
the weekly schedule, and whether the weekly run may spend. Saving a setting makes a commit on GitHub.

### 5.4 Running the pipeline

* **Refresh without collecting (free)**: about 15 minutes; reprocesses the current reviews.
* **Collect new reviews and refresh**: shows the most it could spend, then asks. About 45 minutes.
* The Pipeline box shows each step. The results are saved (a commit on GitHub) **only if every test passes**;
  Render then redeploys with the new data.
* **Red warning under "Last saved run"**: a paid batch failed to import. The money is not lost: the next runs
  import it again from Apify's stored copy (free, within 7 days) and the panel lists it under *Paid batches
  that did not import*. After 3 failed tries, press *Try again at the next run*, or tell the maintainer (§6).
* **"The last run stopped at …"**: a step failed. Nothing half-done was published; what the run collected was
  kept, and the next run processes it. Run it again; if it stops at the same step twice, tell the maintainer.

### 5.5 Review batches

Each collected batch is checked for broken text (wrongly decoded or cut Bangla), duplicates and anything unusual;
broken rows are set aside, and every kept review gets a fingerprint so that no later step can change it unnoticed.
A batch with something unusual is held and waits in *Batches* with a spot-check of sample reviews. **Accept**, **Undo** (take a batch out) and **Restore** are
recorded on GitHub and carried out at the start of the next run.

### 5.6 Travellers' warnings

"Report a problem" warnings go to Supabase and appear in the 7-day alerts. A visitor can send 10 an hour
(`TOURISTINBD_REPORT_LIMIT`). Reports sent offline are kept on the phone and sent when the signal returns.

## 6. What still needs the maintainer

| Task | Why | How |
|---|---|---|
| Recover a paid batch the automatic retries could not import | only if importing fails 3 times (a bug to fix first) | fix the cause, then the panel's *Try again at the next run*; by hand: `python scripts/import_apify_dataset.py --retry-failed` (or `--list`, then `--dataset <id> --lang en`), within 7 days |
| A run that stops at the same step twice | a bug or a broken input | the run's log on GitHub (the panel's *Open on GitHub*) |
| Change the topic model's settings or the tier rules | research decisions | `config/tier_rules.json`; `scripts/corpus_scaling.py` |
| Renew the GitHub token | it expires | §4.3, then update `GITHUB_TOKEN` on Render |
| Add a new collector (e.g. switch on Booking.com) | actor inputs not yet confirmed on a live run | `config/collectors.json`, `config/targets_<source>.csv`; test with a small paid run, after asking |

## 7. Integrations

| Source | Status | Notes |
|---|---|---|
| Google Maps reviews (Apify actor) | **active** | English and Bangla passes; only reviews newer than the last run; monthly check for permanently closed places |
| YouTube comments (YouTube Data API) | **active** | rotating places; a relevance filter drops questions, off-topic and video-only comments (545 of the first 676) |
| OpenStreetMap (Overpass) | **active**, monthly | restaurants and cafés for "Places to eat" |
| Gemini | **active** | reads new reviews (what travellers report); names topics only when asked |
| Wikidata, Nominatim (OSM) | **active** | how well known a place is (visibility V0–V3); a failed lookup means "unknown", never "hidden" |
| Google News RSS | **active** | 7-day alerts; slow on a cold cache (about 17 s for the watch list) |
| Booking.com, TripAdvisor, Agoda (Apify) | **off** | code is ready; actor input fields not confirmed on a live run |

All terms of use apply to the people running the site. Google Maps and Booking.com restrict automated collection
and reuse of their content; the YouTube API terms limit storage of API data. Get advice from the university before
a public launch (research/PUBLICATION_READINESS.md §9).

## 8. Backups and rollback

| What | Backup | Rollback |
|---|---|---|
| Reviews and processed data | every pipeline run is a commit on GitHub | `git revert <run commit>` and push; Render redeploys. Or *Undo* a single batch in the panel. |
| The paper's experiment | tag `paper-ieee-2026-12-04` (push it to GitHub: not done yet) | read-only; see `research/` |
| Supabase data | the free plan has no downloadable backups | export each table now and then: Table Editor → table → *Export to CSV* |
| Owner accounts | Render Environment | edit there |
| API keys | cannot be read back from GitHub | keep the originals in a password manager; paste again if lost |
| A bad deploy | Render keeps earlier deploys | Render → the service → *Events* → an earlier deploy → *Rollback* |

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `/admin` says the panel is off | no password or no owner set | §4.4 step 2 (Render) or `.env` (computer); restart |
| Right password, sign-in refused | email not in the owner list, or locked for 15 minutes | check `TOURISTINBD_ADMIN_OWNERS`; wait |
| Pipeline buttons are grey | `GITHUB_REPO` or `GITHUB_TOKEN` missing or expired | §4.3; update on Render |
| A key shows "set · not checked" | the provider was unreachable when saving | fine if the next run works; otherwise paste it again |
| Run failed at a test step | the new data broke a check; nothing was saved | open the run on GitHub (link in the panel); the failing test names the problem |
| Red warning after a paid run | a collected batch could not be imported | §6, within 7 days |
| Google sign-in fails for a visitor | OAuth app still in Testing | §4.2 step 4 |
| Server log: "visitor_submissions … missing" | Supabase section 5 not run | §4.2 step 1 |
| "You have sent several warnings already" | the visitor sent 10 reports in an hour | expected; raise `TOURISTINBD_REPORT_LIMIT` if needed |
| Site takes 30 s to open | the free instance was asleep | expected on the free plan |
| Every page 503 | database missing or built by older code | redeploy (the build rebuilds it) |

## 10. Security notes

* Secrets live only in Render's Environment, GitHub secrets and the local `.env`. None is in git; the tests check
  that `render.yaml` holds no secret values.
* Owners share one password; the email is a label, not proof. Change the password when someone leaves.
* Sign-in lock-outs and spam limits are kept in memory and reset on restart.
* Visitor text is always shown as plain text, never as HTML. Admin responses are not cached by browsers.
* The `service_role` key bypasses Supabase's row rules: treat it like the database password.

## 11. Known issues and limits

1. The public site has not been deployed (§4.4).
2. Google sign-in is limited to test users until the OAuth app is published (§4.2).
3. Supabase section 5 has not been run on the live project (§4.2).
4. A paid batch that fails to import 3 times needs the maintainer to fix the cause (§6); the panel can then
   queue it once more, while Apify keeps it (7 days).
5. Supabase free plan: no downloadable backups; check whether it pauses inactive projects.
6. Chat understands English and Banglish; Bangla-script questions fall back to search.
7. The alerts watch list is slow when its cache is cold (about 17 s).
8. Booking.com, TripAdvisor and Agoda collectors are untested on live runs.
9. One shared owner password; no roles (every owner can do everything).
10. The data's terms-of-use questions are open (§7).
11. Feature ideas discussed with Yakin (tier sections, price warnings, …) are not built.

## 12. Scorecard A: product readiness

Scale: 5 = ready for the public as is; 4 = minor work; 3 = works, with gaps an owner will notice; 2 = important
pieces missing; 1 = not done.

| Area | Score | Evidence |
|---|:-:|---|
| Traveller features | **4** | all features work locally; 51/53 API calls as expected; bilingual and offline modes tested; Bangla chat limited |
| Pipeline automation | **4** | one click, ran end to end (free and paid); results saved only when every test passes; monthly money limit enforced; failed imports now warn |
| Admin independence | **3** | keys (now checked before saving), settings, runs, batches and review decisions need no terminal; owners are set in Render; adding visitor reviews and recovering a failed import still need one |
| Permanent storage | **3** | problem reports verified end to end in Supabase; pending reviews moved to Supabase in code and tests, but the live table is not created yet (4 once §4.2 step 1 is done) |
| Deployment | **2** | blueprint complete and tested (60 checks), never deployed; no public address yet |
| Security | **3** | row-level security checked live; secrets out of git; scrypt hashing, lock-outs, spam limits that work behind the proxy; shared password; OAuth in testing |
| Testing and reliability | **4** | 41 test files, 40 in CI; all pass locally after the fixes, one after a rerun (FINAL_ASSESSMENT §2.1) |
| Integrations | **3** | four sources active and tested; three paid sources untested live |
| Documentation | **4** | this guide plus the existing operator guides, updated for the audit's changes |
| Legal and data rights | **2** | platform terms not reviewed by the university |

**Overall.** Ready for the 8 December demo on a laptop today, and for a public site once §4.2 (steps 1 and 4) and
§4.4 are done, which is about an hour of the maintainer's time plus Google's review of the sign-in app. The terms
of use should be settled before the site is promoted.
