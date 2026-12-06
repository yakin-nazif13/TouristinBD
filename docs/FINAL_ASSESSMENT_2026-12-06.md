# TouristinBD: final assessment, 6 December 2026

Updated in the evening of 6 December, after experiments E3 to E9 and the annotation materials. Earlier versions
of this file are in git history.

Two separate questions, answered separately:

* **A. Can another administrator run the product without the developer?** Details: [HANDOVER.md](HANDOVER.md).
* **B. Is the research ready for a Q1 journal?** Details: [research/CHANGES_FROM_DRAFT.md](../research/CHANGES_FROM_DRAFT.md)
  and [research/PUBLICATION_READINESS.md](../research/PUBLICATION_READINESS.md).

The IEEE-format draft of 4 December (shared with the supervising professor for review, not submitted anywhere)
is unchanged and still reproduces: it is tagged `paper-ieee-2026-12-04`. Where a new experiment contradicts it,
the journal version will follow the experiment (`research/VERSIONS.md`).

**Status words used below**

| Word | Meaning here |
|---|---|
| Implemented | in the code, committed and pushed |
| Tested | automated tests pass (CI runs them on every push), or a recorded manual check passed |
| Production-verified | checked working against the real outside service it depends on (Supabase, GitHub Actions, Apify, the YouTube API, Gemini). There is no public deployment yet, so nothing is verified on a public server |
| Research-validated | supported by an experiment whose plan was pushed before it ran, with the result committed |
| Pending | not done; the table says what it waits for |

Scores: 5 = ready as is; 4 = minor work; 3 = works or holds, with gaps; 2 = important pieces missing; 1 = not done.

---

## 1. Product readiness

| Area | Score | Status | Fixed during the audit | Evidence | Still outstanding |
|---|:-:|---|---|---|---|
| Functionality | **4** | implemented, tested; Supabase features production-verified | API keys checked with the provider before saving; spam limit on "Report a problem"; offline reports kept and retried | 51 of 53 API calls as expected (§3.2); frontend-contract, chatbot, itinerary and comparison tests in CI | Bangla-script chat questions fall back to search; feature ideas discussed with Yakin are not built |
| Reliability | **4** | tested | pending visitor reviews survive restarts (Supabase); warnings saved while offline move to Supabase; a test that wrote into the real data folder now redirected and guarded | the test workflow passed on every push today (§3.1); 41 test files, 40 in CI, the 41st (needs torch) passes on its own | one admin test failed once in the morning's full local run; it now prints its error first and has not failed since |
| Backend–frontend integration | **4** | tested; production-verified with Supabase | — | frontend-contract tests; sign-in, saved places, photos and problem reports tested live; pending-review table 8 of 8 live checks | checked on this computer only, not on a public server |
| Data quality | **3** | tested; tiers research-validated over two days | — | batch fingerprints verified (no collected review altered); YouTube relevance filter (545 of the first 676 comments dropped); tiers unchanged on later data (E7) | place extraction finds 12–16% of the spans people mark (the draft's F10); spelling resolution checked only on a small developer-made set; human checks H1–H3 pending (§4) |
| API integrations | **3** | active sources production-verified | keys checked before saving; paid collection kept when a later step fails; failed imports retried | Google Maps (Apify), YouTube Data API, OpenStreetMap, Gemini, Wikidata and Nominatim, Google News: used by real runs | Booking.com, TripAdvisor and Agoda collectors are off and untested on a live run; terms-of-use questions (§4, action 1) |
| Security | **3** | tested; Supabase rules production-verified | spam limits work behind Render's proxy; Render secrets declared, nothing secret in git | the public (anon) key can neither read nor write problem reports or pending reviews (checked live); scrypt password hashing and lock-outs tested | one shared owner password, no roles; Google sign-in in Testing mode; no public server to check yet |
| Administrator independence | **4** | implemented, tested | approved visitor reviews reach the dataset from the panel, without a terminal; failed paid imports are retried automatically, then by a button | HANDOVER §5, the owner's guide, needs no terminal | creating owner accounts on a computer takes one command (on Render, its settings page); research settings need a developer |
| Pipeline reliability | **4** | production-verified | paid collection kept when a later step fails; failed imports retried up to 3 times within Apify's 7-day window | scheduled run 47592411925 passed (6 Dec, 01:18 UTC); three runs from the panel, one of them paid, all steps passed; results are saved only when every test passes; the Apify limit of US$4 a month is enforced | a batch that fails to import 3 times needs its cause fixed (HANDOVER §6) |
| Deployment | **2** | implemented and tested; **not deployed, by the owner's choice** | Render blueprint: owner accounts in its settings, proxy setting, secrets declared | 60 deployment checks pass in CI | no public address; the Google sign-in app is unpublished; both wait for the owner (§4, action 6) |
| Maintainability | **4** | — | CI runs 40 of the 41 test files (37 before) | operator guides; settings in `config/`; `main` kept equal to `traveller-features` | library versions are not pinned in `requirements.txt` (also a research issue, F12) |
| Handover | **4** | — | HANDOVER.md written; ADMIN_PANEL, DEPLOYMENT and VISITOR_SUBMISSIONS updated | HANDOVER §4–§11: setup, owner's guide, integrations, backups, troubleshooting, known issues | the Render steps have not been run for real; Supabase's free plan has no downloadable backups (export tables by hand, HANDOVER §8) |

**Overall.** Ready for the 8 December demo on this computer, and an owner can run it day to day without the
developer. Ready for the public once the owner decides: three steps (create the Render service, publish the
Google sign-in app, put the owners in Render's settings), about an hour plus Google's review, after the
terms-of-use decisions in §4.

---

## 2. Research readiness

The morning's audit scores are in `research/PUBLICATION_READINESS.md` §12; "→" shows the change.

| Area | Score | Status | Done since the audit | Evidence | Still outstanding |
|---|:-:|---|---|---|---|
| Novelty | **3** | research-validated in part | the contribution restated on evidence: on reviews collected place by place, topic-level long-tail detection measures how many reviews a place has (E1, E3, E8); place-level discovery tested against popularity baselines (E6) | CHANGES_FROM_DRAFT §1, §3 | a systematic literature search must confirm no one has shown this before |
| Literature positioning | 2 → **2** | pending | 18 candidate works checked (popularity bias in place recommendation, the validity of topic coherence, LLM place names, code-mixed Bangla, agreement statistics) and a positioning plan, in the private notes; target journals checked (PUBLICATION_READINESS §11) | — | the related-work section itself; a systematic Scopus or Web of Science search (library access) |
| Methodological correctness | 3 → **4** | research-validated | every setting the draft did not state is now tested: the SDD definition (E1), topic size (E3), the outlier reassignment (E8 b), the topic cap and the size test's configuration (E9) | the plan was pushed before the runs (`78cdeab` before `7f4df61`); CHANGES_FROM_DRAFT | topic partitions vary between seeds and between machines (E9), so topic-level results are reported over seeds; library versions to be pinned in the journal's snapshot |
| Dataset quality | **3** | tested | the snapshot's 61 files hashed and versioned; live data kept apart | snapshot manifest; E7; E8 shows that collecting place by place shapes the topics | one country and a convenience sample; data terms unresolved (Ethics) |
| Long-tail analysis | 2 → **4** | research-validated | size-matched nulls and size dependence (E3), place concentration (E8), LDA behaves the same (E5), topic caps (E9) | `research/results/` e3, e5, e8, e9 | H5: people judge whether the small topics are interests, single places or noise |
| Human validation | 2 → **2** | materials implemented and tested; labels pending | blind kits for H1, H2, H3 and H5, guidelines, sheet checks and scoring; tested on made-up sheets (it reproduces the draft's 18 of 26 places and κ 0.479, and its alpha matches Krippendorff's published example) | `research/annotation/` | at least three annotators (§4, action 3); H4 needs the span tool extended to ACCESS and TIP |
| Extraction performance | **2** | pending | — | the draft's span gold set: 3 annotators, 90 reviews, token κ 0.41, 8 FOOD spans | H4; Gemini on the 49 gold reviews it was not scored on (paid, §4 action 4) |
| Baseline comparisons | 1 → **3** | research-validated | Track A: LDA with five seeds (E5); Track B: four popularity baselines (E6); tiers on later data (E7, a weak test) | results e5, e6, e7 | the LLM-only baselines (paid, §4 action 4); a tuned LDA, as an exploratory check |
| Statistical reliability | **4** | research-validated | plans pushed before runs; bootstrap and Wilson intervals; effect sizes; fixed seeds; sensitivity analyses | PREREGISTRATION; every results file | small samples (26 places, 38 topics); the four baselines are compared without a multiple-comparison correction (each has its own interval) |
| Reproducibility | **4** | tested | the draft's numbers re-checked (86 of 86); every experiment reads the frozen snapshot; E9 records its library versions | verify_paper_numbers, the manifest, VERSIONS | the library versions behind the draft were not recorded, so a refit need not reproduce its topics (E9 measures how far) |
| Ethics | **2** | assessment written; decisions pending | a per-source data-rights and ethics assessment with options (private note on this computer) | — | the decisions in §4 (actions 1–2); approval or a waiver for the annotation |
| Manuscript readiness | **2** | pending | what changes from the draft, with its evidence (CHANGES_FROM_DRAFT); venue recommendation; related-work candidates | — | the journal manuscript itself (kept private), whose validation section needs H1 and H5 |

**Overall.** Much stronger than this morning. The draft's methodological gaps (settings it does not state, no
baselines, no control for topic size) are now tested by experiments whose plans were pushed first, and its
main finding is revised on that evidence (CHANGES_FROM_DRAFT §1). Not yet ready to submit: the human checks need
people, and the related-work section, the data statement and the manuscript are not written. First-choice
venue: Information Technology & Tourism (Q1 in all its SCImago categories; PUBLICATION_READINESS §11).
Acceptance cannot be promised.

---

## 3. Evidence

### 3.1 Commits on 6 December (both `main` and `traveller-features`)

| Commit | What |
|---|---|
| `d73e5aa` | the audit's product fixes, HANDOVER, the research audit and number check |
| `3a6a942` | pipeline: paid collection kept when a later step fails, failed imports retried, visitor reviews from the live site queued; a test that wrote into the real data folder fixed |
| `78cdeab` | the plan for E3–E9 and H1–H5, with its analysis code, pushed before any of them ran |
| `93fc23b` | E9's details fixed before E9 was written |
| `7f4df61` | results of E3, E5, E6, E7 and E8; CHANGES_FROM_DRAFT |
| `f153df6` | E9's script and its GitHub Actions workflow |
| `09fc3d7` | annotation kits, guidelines and scoring |
| after `09fc3d7` | E9's results; this assessment; handover corrections; target journals |

Tag `paper-ieee-2026-12-04` → `7aa9e6c` (the draft's snapshot), on GitHub.

### 3.2 Tests and checks

| Check | Result |
|---|---|
| GitHub Actions, `tests` workflow | passed on `d73e5aa` (run 47620629428), `78cdeab` (47623840642), `7f4df61` (47624641005), `f153df6` (47625520037), `09fc3d7` (47626753850) |
| Full local run (morning) | 40 of 41 test files passed at once; `test_admin.py` passed on 3 reruns (129 checks each) |
| The running site on this computer | 51 of 53 API calls as expected; every admin route answers 401 without a sign-in |
| Supabase, live | problem reports arrive and are hidden from the public key; pending visitor reviews survive a wiped uploads folder (8 of 8) |
| The real data folder during tests | unchanged (a guard in `test_collectors.py`, proven by breaking it on purpose) |

### 3.3 Research outputs (`research/results/`)

| Experiment | Result |
|---|---|
| Number check | 86 of the draft's numbers reproduce, 0 differ |
| E1, SDD definitions | 0 of 38 scarce topics pass with the draft's SDD, 38 of 38 with Zhang et al.'s |
| E2, tier sensitivity | gem precision 1.00 in all 144 settings; κ 0.23–0.55 |
| E3, size | SDD falls as topics grow under every definition (ρ −0.40 to −0.49); with Zhang et al.'s SDD, 100% of random samples of each scarce topic's size pass |
| E5, LDA | BERTopic more coherent (non-Bangla NPMI 0.33 against −0.14 to −0.08), LDA more diverse and unstable between seeds (ARI 0.32); small LDA topics pass Zhang et al.'s SDD too |
| E6, popularity baselines | κ 0.479 against 0.088–0.344; better than two of four baselines, no detectable difference from the other two |
| E7, later data | 115 of 115 tiers unchanged (a weak test: Google counts did not change) |
| E8, place concentration | 32 of 38 scarce topics are mostly one place, against 1 of 20 large ones (p = 3.0 × 10⁻⁹) |
| E9, topic caps | with a cap, the topic count is the cap (28, 58, 88 topics); without one, 125–131. At every cap, seed and scarcity cut, every scarce topic passes Zhang et al.'s SDD and none a review-centroid SDD; 52–94% of scarce topics are mostly one place. The same seed can give a different partition on another machine |

---

## 4. Actions needed from the owner

Each is explained in the 7-point form in the handover message of 6 December; in short:

| # | Action | Blocks | Where |
|---|---|---|---|
| 1 | Decide how the collected review texts may be kept and shared (repository visibility, YouTube's 30-day rule, Booking.com, phone numbers in reviews) | a public launch; releasing data; the journal's data statement | the private data-rights note on this computer (`paper/notes/`) |
| 2 | Check which Gemini plan the project's key is on (free or paid) | the data statement; whether reviews may go to the free tier | Google AI Studio |
| 3 | Find at least three annotators and ask the university whether the annotation needs ethics approval | the human checks H1, H2, H3, H5 | `research/annotation/README.md` |
| 4 | Approve or decline the paid research steps (estimates given with the request) | Gemini topic names for E9; LLM-only baselines; Gemini on the rest of the gold set | `research/PREREGISTRATION.md`, "Paid steps" |
| 5 | Put the exact PDF the professor received into `paper/` | an exact record of the professor's version (names and maybe one or two numbers were edited after the snapshot) | `paper/` on this computer |
| 6 | Decide when to go public (nothing needed until then) | the public site; Google sign-in for everyone | HANDOVER §4.4 |

## 5. Not changed

The draft and its numbers, any collected data file, any human label, the money and quota limits, and every
test's safeguards. No AI output was used as a human label.
