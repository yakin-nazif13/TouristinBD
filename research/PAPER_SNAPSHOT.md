# The paper's dataset and how the live dataset moved away from it

## The professor-review draft's experiment

| | |
|---|---|
| Paper | IEEE conference format; shared with the supervising professor for review on 4 Dec 2026, not submitted to any venue. Source: `paper/main.tex`, kept out of this public repository by `.git/info/exclude`; its own private history is in `paper/.git` (tag `professor-review-2026-12-04`). The zip of 21:48 differs from the 22:35 copy by one sentence in §V-A. The PDF the professor received (`IEEE Paper CSE499B.pdf`, compiled on Overleaf) differs from the 22:35 copy in the author names (placeholders in `main.tex`), a "none: 3" entry added to Table I's language row (10,481 + 4,521 + 281 + 148 + 84 + 3 = 15,518), the acknowledgment (removed) and some wording; every number printed in the PDF also appears in `main.tex` (checked 6 Dec 2026). |
| Commit | `7aa9e6c9e88cca3317f53fc9b8831ff72b3b39c6`, 4 Dec 2026 21:35 Bangladesh time, "Student model training data and bundle" |
| Tag | `paper-ieee-2026-12-04` (annotated; created 6 Dec 2026 during the audit) |
| Results summary written for the paper | `docs/PAPER_RESULTS.md` at that commit |
| Inputs and outputs with hashes | `research/paper_snapshot_manifest.json` (61 files) |

**Why this commit.** It is the last commit on the paper's line of work before Yakin's branch (YouTube relevance
filter, 21:10) was merged at 21:36. At this commit the corpus report says 15,518 reviews (Google Maps 14,603,
YouTube 676, Booking.com 238, visitor 1), the extraction report says 7,630 mentions, and the rebuilt database sorts
the places into 6 / 28 / 81 tiers: the paper's figures. `verify_paper_numbers.py` recomputes 86 of the paper's
numbers from this commit and all 86 match.

Two corpora inside the snapshot, as the paper says:

* **14,841 reviews** for the topic model (Track A): Google Maps and Booking.com reviews present when the topic model
  was last fitted (25 Oct 2026, commit `a710338`, Yakin).
* **15,518 reviews** for everything else (Track B, Table I): the above plus 676 YouTube comments and 1 visitor review,
  which were given their nearest topic afterwards (`topic_assignment = incremental`).

## What changed after the paper (the live dataset)

| When | Commit | Reviews | What happened |
|---|---|---:|---|
| 4 Dec 21:35 | `7aa9e6c` | **15,518** | the paper's snapshot |
| 4 Dec 21:59 | `3ff298e` (Yakin) | 14,973 | YouTube relevance filter: 545 of the 676 comments were judged not about the place (262 questions, 199 off-topic, 110 about the video) and left out; 131 kept. Tier rules also leave out places marked `sensitive`. |
| 5 Dec | pipeline run 47568980977 | 15,172 | paid collection: 1,135 new YouTube comments, 199 kept by the filter. The Google Maps import failed (a column-mapping bug, fixed in `04cdb1d`). |
| 6 Dec | `1ee98dd`, `32c0cbc` | **15,466** | the Google Maps batch (1,229 rows) recovered from Apify's stored results and imported; 294 of its reviews are new after the length and duplicate checks. |

In raw rows: 16,786 → 19,150 (+1,229 Google Maps, +1,135 YouTube). Of the 2,364 new rows, 909 are too short
(mostly star-only Google ratings), 30 are duplicates and 932 YouTube comments are not about the place, leaving
+294 Google Maps and +199 YouTube reviews.

**The two numbers are both right; they describe different datasets.** The paper must keep reporting 15,518
(that is what its experiments ran on). The live site's figure will keep growing. A journal version should either
report the snapshot and say so, or rerun every experiment on a new frozen snapshot and report that instead, never
a mix.

### Consequences for the paper's numbers

* **545 of the paper's 676 YouTube comments are, by the later filter's judgement, not about the place.** They are
  in Table I, in the 31.9% language share and in Track B's input (7,630 mentions). They are not in the topic model
  (Track A used 14,841 reviews without YouTube). In the snapshot, 670 of the 676 were assigned to "Wildlife and
  Forest Exploration" by nearest topic. A journal version should report the filtered corpus or justify keeping them.
* The raw review batches and every human label file are **unchanged** since the snapshot (identical git blobs).
  The 18 files that changed are derived outputs (`processed_reviews.csv`, mentions, entities, gem scores,
  visibility, coverage, audiences, the Gemini reading log) plus `config/tier_rules.json` (the `sensitive`
  exclusion). The tier counts are still 6 / 28 / 81 on 6 Dec.
* Current derived figures (6 Dec, live): 7,716 mentions in 3,705 reviews, 843 spellings → 542 entities, 122 with
  more than one spelling. These are **not** paper numbers.

### Test-suite counts

The paper says "38 test suites with about 2,400 checks". At the snapshot there are exactly 38 `scripts/test_*.py`
files. Three were added afterwards (`test_youtube_relevance.py` and `test_decision_desk.py` on 4 Dec,
`test_supabase_store.py` on 6 Dec), giving the 41 in the 6 Dec status report. "About 2,400 checks" was not
recomputed. CI at the snapshot ran 35 of the 38; since 6 Dec it runs 40 of the 41 (`test_topic_assignment.py`
needs torch and runs with the pipeline instead).
