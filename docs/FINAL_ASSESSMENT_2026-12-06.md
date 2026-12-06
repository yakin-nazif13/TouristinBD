# TouristinBD: final assessment, 6 December 2026

Two separate questions, answered separately:

* **A. Is the product ready to hand over and run in public?** Details: [HANDOVER.md](HANDOVER.md).
* **B. Is the research ready for a strong journal?** Details: [research/PUBLICATION_READINESS.md](../research/PUBLICATION_READINESS.md).

A good answer to one says nothing about the other. The IEEE-format draft of 4 December (shared with the supervising
professor for review, not submitted to any venue) was not changed, and none of its numbers were updated to match the
live data.

---

## 1. The two scorecards

Scale for both: 5 = ready as is; 4 = minor work; 3 = works or holds, with gaps that can be fixed with what exists;
2 = important pieces missing; 1 = not done.

| A. Product | Score | | B. Research | Score |
|---|:-:|---|---|:-:|
| Traveller features | 4 | | Reproducibility of reported numbers | 4 |
| Pipeline automation | 4 | | Separation of experiment and live data | 4 |
| Admin independence | 3 | | Settings fixed before the test labels | 4 |
| Permanent storage | 3 → 4 after SQL §5 | | Method disclosure | 3 |
| Deployment | 2 | | Validity of the headline claim | 2 |
| Security | 3 | | Human validation | 2 |
| Testing and reliability | 4 | | Extraction evaluation | 2 |
| Integrations | 3 | | Robustness and sensitivity | 3 |
| Documentation | 4 | | Baselines | 1 |
| Legal and data rights | 2 | | Generalisation | 1 |
| | | | Related work and positioning | 2 |
| | | | Ethics and data rights | 2 |

**A, overall.** Ready for the 8 December demo on a laptop. Ready for a public site after three tasks for the
maintainer (Supabase SQL section 5, publishing the Google sign-in app, creating the Render service), about an
hour of work plus Google's review time. The data's terms of use should be settled before the site is promoted.

**B, overall.** The 4 December draft is reproducible: 86 of 86 checked numbers recompute from the frozen
snapshot. It is not ready for a Q1 journal: the long-tail result depends on the SDD definition, the topic count
is capped in code without saying so, the human checks of Track B are thin, and there are no baselines or
hold-out tests. With the work listed in PUBLICATION_READINESS.md §10, a journal submission is reasonable;
acceptance cannot be promised.

---

## 2. Evidence

### 2.1 Tests (final regression after all fixes)

Every `scripts/test_*.py` file was run with the project's environment after all the fixes (6 Dec, 00:48–01:15 UTC):

| Result | Files |
|---|---|
| Passed in the full run | **40 of 41**, including `test_supabase_store.py` (38 checks), `test_pipeline.py` (95), `test_phase12_deployment.py` (60), `test_understand_reviews.py` (139), `test_submissions.py`, `test_tiers_alerts.py` |
| Failed once, then passed | `test_admin.py`: in the full run, the practice "add to dataset" run on a throwaway copy of the data ended `failed` (1 failed check). Rerun three times (server stopped; server running; server running under load): **129 passed, 0 failed** each time. The cause could not be recovered because the test cut its message short; it now prints the error first. The test proves the real data folder was untouched in every run. |
| Batch fingerprints (`batch_checks.py --verify`) | pass: no collected review has been altered |
| Database build | passes; it fails only while a running server holds the file open (a Windows file lock), which is why the suite's first build step reported an error while the site was up |

`test_topic_assignment.py` is the only file CI does not run (it needs torch); it passed here.

### 2.2 The running site

`scratchpad/smoke.py` against the restarted local server (new code): **51 of 53** endpoint calls as expected; the
2 others ask `/api/places` for entities, which the page never does. Every admin route answers 401 without a
sign-in.

### 2.3 Supabase, live

* A "Report a problem" warning sent through the site arrived in `problem_reports` and was shown in the alerts
  (then removed). The traveller's earlier test on 5–6 Dec had not reached Supabase; it works now.
* With the public (anon) key, `problem_reports` can be neither read nor written. (The saved-places and photo rules
  are in `config/supabase_setup.sql` and were tested by signing in and saving on 5–6 Dec; they were not re-probed here.)
* `visitor_submissions` does not exist yet: the server prints its one-time warning and keeps working on files.

### 2.4 Research

| Check | Result |
|---|---|
| `research/verify_paper_numbers.py --tiers` | 86 match, 0 differ, 7 findings |
| Tiers rebuilt from the snapshot's code | 6 / 28 / 81, as in the paper |
| `research/make_snapshot_manifest.py` | 61 files hashed; raw batches and human labels unchanged since the snapshot |
| E1, SDD definitions | 0 long-tail topics under the paper's SDD, 38 of 38 under Zhang et al.'s |
| E2, tier and weight sensitivity | gem precision 1.00 in all 144 settings; κ 0.226–0.554; Gangamati first in 1,000 of 1,000 re-weightings |
| 15,518 vs 15,466 | both right: snapshot vs live data (YouTube relevance filter −545; new batches +493) |

---

## 3. What the audit changed

None of these are committed yet.

**Fixes to the product** (each with tests):

| Problem found | Fix | Files |
|---|---|---|
| On Render the admin panel would be off: accounts lived in a file the free plan erases | owners and password can be set in the host's settings | `backend/admin_auth.py`, `render.yaml`, `scripts/test_admin.py` |
| Pending visitor reviews would be lost on every restart | copied to Supabase; a restarted server gets them back | `backend/submissions.py`, `backend/supabase_store.py`, `config/supabase_setup.sql` §5, `scripts/test_supabase_store.py` |
| Warnings saved to a file while Supabase was unreachable stayed there and were lost | moved to Supabase automatically, at most once a minute | `backend/routers/alerts.py`, `backend/supabase_store.py` |
| Behind Render's proxy every visitor would share one address, so one visitor's spam limit would block everyone | `FORWARDED_ALLOW_IPS` set | `render.yaml`, `scripts/test_phase12_deployment.py` |
| "Report a problem" had no spam limit | 10 per visitor per hour (setting `TOURISTINBD_REPORT_LIMIT`) | `backend/routers/alerts.py`, `scripts/test_supabase_store.py` |
| Offline reports were dropped if the server said "too many" | kept on the phone and retried later | `frontend/sw.js` |
| A mistyped API key was saved silently and only failed during a run | the provider is asked first; refused keys are not saved | `backend/key_checks.py` (new), `backend/routers/admin.py`, `frontend/admin.html`, `scripts/test_pipeline.py` |
| CI skipped 3 test files | added (40 of 41 now; the 41st needs torch) | `.github/workflows/ci.yml` |
| A failing admin test hid its error message | the error is printed first | `scripts/test_admin.py` |
| One admin test failed on Windows (file permissions) | skipped on Windows only | `scripts/test_admin.py` |
| Render secrets were not declared in the blueprint | declared with `sync: false` (Render asks; nothing secret in git) | `render.yaml` |

**New documents and research files:** `docs/HANDOVER.md`, this file, `research/` (README, PAPER_SNAPSHOT,
TRACEABILITY_MATRIX, PUBLICATION_READINESS, `verify_paper_numbers.py`, two experiments, the manifest and the
results). `docs/ADMIN_PANEL.md`, `docs/DEPLOYMENT.md` and the comments in `render.yaml` were updated for the
fixes above.

**Not changed:** the paper, its numbers, any data file, any human label, the money and quota limits, any test's
safeguards. `data/phase8_build_report.*` show a new build time from the local test runs; they should not be
committed.

**Tag created locally:** `paper-ieee-2026-12-04` → `7aa9e6c`.

---

## 4. Decisions needed (answers recorded later on 6 December)

1. **Commit and push** the changes above: done, `d73e5aa` on `traveller-features` and `main`.
2. **Push the tag** `paper-ieee-2026-12-04`: done; it points at `7aa9e6c` on GitHub.
3. **The status report** `docs/STATUS_REPORT_2026-12-06.md`: kept out for now (the maintainer's choice).
4. **Section 5** of `config/supabase_setup.sql`: run by the maintainer. Tested live the same day: a pending review
   sent through the running site reached `visitor_submissions`, was invisible to the public key, and came back
   after the server's uploads folder was wiped (8 of 8 checks; the test row was removed afterwards).
5. **Discovery check (F6):** the annotator confirms the tier column was not visible while labelling: the check was
   blind, as the draft says.
6. **Publishing Google sign-in and creating the Render service:** on hold until everything has been verified on
   the maintainer's computer (the maintainer's choice).

The paper of 4 December is the draft shared with the supervising professor for review; it was not submitted to any
venue. See `research/VERSIONS.md`.
