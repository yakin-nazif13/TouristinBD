# Admin panel (for the website's owners)

A private page where the owners read the reviews visitors have sent, approve or reject them, and
add the approved ones to the dataset. There is a small "Owner login" link in the public site's footer,
but visitors cannot do anything on the page without an owner's email **and** the shared password.

```
Visitor sends a review  ->  waits in  data/visitor_uploads/pending/
Owner signs in at /admin  ->  Approve or Reject (with a reason)
Owner presses "Add to dataset"  ->  the pipeline runs and the reviews appear on the site
```

## How logging in works
- The owners share **one password**.
- Each owner signs in with **their own email address** plus that password.
- Only emails on the owners' list can sign in, so knowing the password is not enough.
- The owner's email is shown on every approval or rejection, to all owners.

## Setting it up (already done for the first owner)
The panel is switched off until a password is set **and** at least one owner email is added.
On the machine that runs the site:

```bash
.venv/bin/python scripts/manage_admins.py set-password                  # the shared password (hidden prompt)
.venv/bin/python scripts/manage_admins.py add-owner someone@example.com # let this email sign in
.venv/bin/python scripts/manage_admins.py list
.venv/bin/python scripts/manage_admins.py remove-owner someone@example.com   # also signs them out
```

No restart is needed. The password is typed at a hidden prompt, never on the command line, must be at
least 10 characters, and is stored only as a salted hash in `data/admin_users.json`.
**Never commit that file** (git ignores it). Changing the password signs everyone out.

**On a host that erases its files (the free Render plan)**, set the accounts in the host's settings instead,
with no terminal: `TOURISTINBD_ADMIN_PASSWORD` (the shared password, 10–200 characters) and
`TOURISTINBD_ADMIN_OWNERS` (emails separated by commas). The server hashes the password in memory at start.
If both a file and these settings exist, the owners are combined and the file's password wins. An owner set in
the host's settings can only be removed there.

## Using it

1. Open **`/admin`** (for example http://127.0.0.1:8000/admin, or the "Owner login" link in the site footer) and sign in with your email and the shared password.
2. The buttons at the top show how many reviews are *Pending*, *Approved*, *Rejected* and
   *Added to dataset*. Click one to see that list.
3. Each card shows the place, stars, when it was sent and the full text (Bangla is fine).
   - **Approve**: type a reason. If it is a *new place*, also choose its **division** (and check the
     district and town). The division is needed so the itinerary planner and district register can
     place it.
   - **Reject**: type a reason.
   - You can change your mind about an approved or rejected review until it has been added to the
     dataset. Both decisions stay on record.
4. When you have approved what you want, press **Add N approved reviews to the dataset**. What it does
   depends on where the panel runs:
   - **On the live site, or any server connected to GitHub**: the button becomes *Send to the next
     pipeline run*. The approved reviews are written to the repository (`data/visitor_queue/`), and the
     next pipeline run adds them; a free refresh is enough. The card then says how many are waiting. Once
     a run has added them, the panel marks them as added (it checks at most once a minute). A review that
     has been sent can no longer be changed.
   - **On a computer without a GitHub connection**: it runs the steps here and shows each one as it goes:
     add -> clean -> language label -> mentions -> merge spellings -> check maps -> gem score ->
     verification queue -> rebuild database. It takes a few minutes. *Skip the live map lookups* works
     without internet (new names are then "unknown", never "hidden"); *Only add and clean* skips the
     later steps.
5. If a step fails, the approved reviews stay where they are. Fix the cause and press the button again.
6. Sign out when you finish. Sessions also end after 8 hours, or when the server restarts.

Your email on every decision comes from your login. It cannot be typed in or changed on the page.

## Safeguards

| Risk | Protection |
|---|---|
| A visitor approves their own review | every admin route needs a signed-in owner (a registered email **and** the password); the tests check **every** route in the API's schema returns 401 without one |
| Guessing the password | 5 wrong tries on an email (or 10 from one computer) locks sign-in for 15 minutes |
| Stolen accounts file | the password is stored as a salted scrypt hash; the file is readable by its owner only |
| Finding out which emails are owners | a wrong password and an unregistered email give the same answer and take the same time |
| Another website acting as the owner | no cookies are used; the page sends a token in a header |
| Hostile text inside a review | the page shows review text as plain text only, never as HTML |
| Private text kept by browsers | admin responses are sent with `Cache-Control: no-store` |
| Two ingests at once | one at a time (also across the command line and the panel) |
| Sloppy audit trail | a reason and the owner's email are recorded for every decision |

## Settings

| Environment variable | Meaning | Default |
|---|---|---|
| `TOURISTINBD_ADMIN_PASSWORD` | the shared password, set in the host's settings (instead of the file) | (unset) |
| `TOURISTINBD_ADMIN_OWNERS` | owner emails, comma-separated, set in the host's settings | (unset) |
| `TOURISTINBD_ADMIN_USERS_FILE` | where the owner accounts are stored | `data/admin_users.json` |
| `TOURISTINBD_UPLOADS_DIR` | where visitor reviews are stored (also copied to Supabase when it is set up) | `data/visitor_uploads` |
| `TOURISTINBD_REPORT_LIMIT` | "Report a problem" warnings one visitor may send per hour | `10` |
| `GITHUB_REPO` | the repository the pipeline button runs on | (unset: button off) |
| `GITHUB_TOKEN` | lets the button start runs, save keys and save settings | (unset: button off) |
| `GITHUB_BRANCH` | the branch runs use | `main` |

## The "Run the pipeline" button

One click refreshes everything (clean → language → mentions → spelling merge → map check → gem score →
what places offer → fragility → official lists → queue → database → tests). It runs on GitHub Actions
(`.github/workflows/pipeline.yml`), because the topic model needs more than a free web host has, and
saves results only when every test passes. Render then rebuilds the live site from the new data.

- **Two buttons.** *Collect new reviews and refresh* runs the collectors first and shows the most it could
  spend before asking. *Refresh without collecting (free)* never spends anything.
- **Collectors** (switch each on or off under Settings → Sources):
  - *Google Maps* (Apify): only reviews newer than the last collection (`data/collection_state.json`), an
    English and a Bangla pass (the Bangla pass returns reviews exactly as written), and once a month a check
    of which places Google marks permanently closed; those are never suggested on the site.
  - *YouTube* (free daily quota): comments on travel videos about a rotating set of places; optionally the
    passages of transcripts that name a listed place.
  - *OpenStreetMap* (free, monthly): every named restaurant and café in Bangladesh, for "Places to eat".
  - *Booking.com, TripAdvisor, Agoda* (Apify): list the pages to collect in `config/targets_<source>.csv`
    (columns `place_name,url`). Their actor input fields are not yet confirmed on a live run.
  - Actor names, inputs and prices are in `config/collectors.json`: when an actor changes its fields or
    prices, edit that file, not the code.
- **Money.** Before any Apify run, this month's real spend is read from the Apify account; a run that would
  pass the monthly limit asks for fewer reviews or is skipped. Every run's real cost is recorded in
  `data/collection_state.json`. A weekly run spends only if *Let the weekly run spend* is on.
- **Every collected batch** goes through the integrity checks; a held batch waits in the panel. On the live
  site, Accept / Undo / Restore are recorded on GitHub and carried out at the start of the next run.
  A star rating without text (most Google Maps reviews) is normal and never holds a batch.
- **If a paid batch fails to import**, the run still finishes, but the Pipeline box shows a red warning under
  *Last saved run* (and GitHub's run page a yellow one), and the "newest review" bookmark is not moved.
  The batch is listed under *Paid batches that did not import*, and **every following run imports it again
  from Apify's stored copy** (step *Bring in paid batches that failed to import*): free, nothing is scraped
  again, possible for 7 days. After 3 failed tries it stops and the panel offers *Try again at the next run*.
  By hand, the same is `python scripts/import_apify_dataset.py --retry-failed`, or `--list` and then
  `--dataset <id> --lang en` (needs `APIFY_TOKEN` in `.env`).
- **If a step fails after collecting**, nothing processed is published (the site keeps showing the last good
  run), but what was collected is kept: step *Keep what was collected* commits it before any processing
  starts, and the workflow's last step pushes it and records where the run stopped. The Pipeline box then
  says *The last run stopped at "…"* and which batches were kept; the next run processes them.
- **A free refresh** keeps the current topics and takes about 15 minutes.
- **"Re-find and re-name topics with AI"** (Settings) also re-runs BERTopic, names the topics with Gemini
  (about one AI call per topic) and refreshes the research numbers. These only run together: new topics
  with old names would point the names at the wrong topics. The panel shows the cost and asks first.
- **Weekly schedule**: a switch in Settings; GitHub checks it every Sunday at 2 am Bangladesh time.
- **AI model name** is a setting: when Google retires a model, type the new name there; no code change.
- From a terminal, the same steps: `python scripts/run_pipeline.py --list | --estimate | (no flag = run all)`.
  After changing the step list in `run_pipeline.py`, run `python scripts/run_pipeline.py --write-workflow`.

### Connecting it to GitHub (once)

The server needs two environment variables (on Render: Dashboard → the service → Environment):

| Variable | Value |
|---|---|
| `GITHUB_REPO` | `owner/name`, e.g. `yakin-nazif13/TouristinBD` |
| `GITHUB_TOKEN` | a GitHub token for that repository (below) |

Making the token, by whoever owns the repository (fine-grained tokens can only reach repositories their
creator owns): GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** →
Generate new token → *Repository access*: only this repository → *Permissions*: **Actions: Read and write**,
**Secrets: Read and write**, **Contents: Read and write** (Metadata: read is added automatically) → set an
expiry date and put a reminder in the calendar to renew it. A collaborator who is not the owner can use a
classic token with the `repo` and `workflow` scopes instead.

**API keys** (Apify, YouTube, Gemini) are then pasted in the panel under *API keys*. Before saving, the server
asks the provider whether the key works (one free request): a refused key is **not saved** and the panel says
why; if the provider cannot be reached, the key is saved and marked *not checked*. Saved keys are encrypted on
the server with the repository's public key and stored as GitHub secrets: the server never keeps them,
and nobody can read them back, only replace them. Each new maintainer pastes their own.

**Running the site on your own computer:** put the same lines in the `.env` file at the top of the project
(it is never committed), then restart the server:

    GITHUB_REPO=yakin-nazif13/TouristinBD
    GITHUB_TOKEN=<the token>
    GITHUB_BRANCH=main

The panel's Pipeline box then says *Connected to … (branch main)* and both run buttons work. A run uses the
code on that branch on GitHub, not the code on your computer: push changes first, or set `GITHUB_BRANCH`
to the branch you pushed.

## Permanent storage and Google sign-in (Supabase), once

The free hosting wipes the server's own disk on every restart. A free Supabase project keeps what must
last: travellers' saved places (with Google sign-in), "Report a problem" warnings, and visitors' photos.

1. supabase.com → New project. Then *SQL Editor* → New query → paste all of `config/supabase_setup.sql` → Run.
   It is safe to run again after this file changes (**run it again after 6 Dec 2026**: section 5 is new). It sets up:
   - **saved places**: each traveller sees and changes only their own;
   - **problem reports**: only the site's server reads and writes them, after its own checks; warnings that
     were kept in the server's file while Supabase was unreachable are moved over automatically;
   - **visitor reviews waiting for a decision**: only the server; a restarted server gets them back from here;
   - **visitor photos**: anyone sees them; adding or reporting one needs Google sign-in; a photo reported
     by 3 different people is hidden automatically; at most 20 photos per person per day, 3 MB each.
2. *Authentication → Sign In / Providers → Google*: turn it on and paste a Google OAuth client ID and secret
   (Google Cloud Console → APIs & Services → Credentials → OAuth client ID → Web application; its
   *Authorised redirect URI* is the callback URL Supabase shows on that page).
3. *Authentication → URL Configuration*: Site URL = the site's address (e.g. `https://<your-site>/app/`),
   and add the same address to *Redirect URLs* (and `http://127.0.0.1:8000/app/` for local testing).
4. *Project Settings → API* (or *API Keys*): copy the Project URL, the `anon` public key and the
   `service_role` secret key into the server's settings (`.env` locally, Environment on Render), then restart:

        SUPABASE_URL=https://<project>.supabase.co
        SUPABASE_ANON_KEY=<anon public key>
        SUPABASE_SERVICE_KEY=<service_role secret key>

The anon key is meant to be public; the row rules in step 1 are what protect the data. The service_role
key is **secret**: it goes only in the server's settings, never in a page or in git.

Without these settings everything still works: saved places stay on the traveller's device, warnings and
visitor reviews are kept in the server's own files (lost when free hosting restarts), and the photo section
does not appear.

A hidden photo is no longer listed anywhere on the site, but its file stays in the bucket. To delete it
for good: Supabase → *Table Editor → visitor_photos* (filter `hidden = true`) for its `path`, then
*Storage → visitor-photos* → delete that file.

## Before a public launch
- **Use HTTPS.** Over plain `http://` a password and token can be read in transit. Local use is fine;
  Render and similar hosts give HTTPS automatically.
- **Saved disk.** The free Render plan erases files on every restart. Owner accounts therefore go in the
  host's settings (`TOURISTINBD_ADMIN_PASSWORD`, `TOURISTINBD_ADMIN_OWNERS`), and visitor reviews and
  warnings are kept in Supabase (section 5 of `config/supabase_setup.sql` must have been run).
- **"Add to dataset" needs the research packages** (`rapidfuzz`, `scikit-learn`, `vaderSentiment`,
  `langdetect`) and the pipeline scripts. The slim public image does not include them, so the panel
  says so instead of half-running. Either build a fuller image, or approve on the public site and run
  `python scripts/process_submissions.py --ingest` on your own computer.
- **A shared password is a weaker design.** The email is a label, not proof: anyone who knows the
  password and an owner's email can act as that owner, so the "who approved it" record is only as
  trustworthy as the password's secrecy. Keep it private, change it when someone leaves
  (`set-password`), and choose a longer, less guessable one than a short pattern before a public launch.
  Per-owner passwords would remove the weakness.
- Sign-in lock-outs are in memory and reset on restart. A determined attacker can also lock an owner's
  name for 15 minutes by failing on purpose; that is a nuisance, not a break-in.
- Roles (for example, district officers who may only verify their own district) are future work
  (`docs/BUILD_PLAN.txt`, section 7.3). Every owner can currently do everything the panel offers.

## Tests
`scripts/test_admin.py` (129 checks): the shared password and owner emails (including "the right password
with an unregistered email is refused"), sessions, lock-out, every admin route refusing a
visitor, the approver coming from the login, the full background ingest on a throwaway copy of the
data (including a second run being refused), and the page itself (no stored credentials, no HTML built
from visitor text, every route and element it uses exists).
