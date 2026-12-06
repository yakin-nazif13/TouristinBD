# Research-to-implementation traceability matrix

Paper: the IEEE-format professor-review draft of 4 Dec 2026 (not submitted to any venue). Snapshot: tag `paper-ieee-2026-12-04` (commit `7aa9e6c`).
Evidence: `research/results/paper_verification.json` (run 6 Dec 2026, 86 match / 0 differ / 7 findings),
`research/results/e1_sdd_definitions.*`, `research/results/e2_tier_sensitivity.*`.

**Status key.** ✅ matches: code does what the paper says and the number reproduces. ⚠️ matches with a caveat:
the number reproduces but the paper leaves out something a reader needs, or the evidence is thinner than the
wording suggests. ❌ does not match: the paper's description is not what the code does. ⏸ not reproducible here:
the saved output is the only record (LLM, GPU, or unrecorded environment).

## Data (§III, Table I)

| Claim | Code | Data / config | Reproduced | Status |
|---|---|---|---|---|
| 15,518 reviews, 116 places, 8 divisions | `scripts/run_phase2_preprocessing.py` | 6 `data/real_reviews_*.csv` batches → `processed_reviews.csv` | 15,518 / 116 / 8 | ✅ |
| By source 14,603 / 676 / 238 / 1 | same | same | identical | ⚠️ 545 of the 676 YouTube comments were later judged not about the place (PAPER_SNAPSHOT.md) |
| 16,786 raw rows; 1,099 too short; 169 duplicates | `run_phase2_preprocessing.py` (`MIN_CLEAN_LENGTH`, < 10 characters; exact-text dedup) | `phase2_report.md` | identical (read) | ✅ |
| Booking.com ratings converted to a 5-point scale | `add_reviews.py --rating-scale 10` | `config/collectors.json` (`rating_scale`) | — | ✅ (code inspection) |
| No reviewer names or photos stored | `add_reviews.py` column mapping | committed batches have no name/author/photo columns | checked all 8 batches | ⚠️ `source_url` links back to each public review (and so to the reviewer's profile); raw Apify exports in `data/collected/` (git-ignored) contain names |
| Date range Aug 2011 – Dec 2026; mean rating 4.51; five-star 66.8% | — | `processed_reviews.csv` | identical | ✅ |
| Language counts 10,481 / 4,521 / 281 / 148 / 84; 31.9% Bangla, Banglish or mixed; 96.5% from original text | `scripts/language_id.py`, `run_phase3_language_pipeline.py` | `phase3_language_labels.csv` | identical | ✅ |
| Mixed only if the smaller script has ≥ 2 words and ≥ 25% | `language_id.py` `MIXED_MIN_WORDS = 2`, `MIXED_MIN_SHARE = 0.25` | — | — | ✅ |
| 39 common Banglish words | `language_id.py` `BANGLISH_MARKERS` (45) minus `ENGLISH_DECOYS` (6) = 39 | — | 39 | ✅ |
| Latin text under 50 characters labelled English | `language_id.py` `SHORT_TEXT_MAX = 50` | — | — | ✅ |
| Bangla normalisation (NFC, hidden characters, nukta) | `language_id.py` | — | covered by `test_language_id.py` | ✅ |
| Rough phonetic key (Guliakhali / Gulyakhali / Bangla) | `scripts/gem_schema.py` phonetic key | — | `test_resolve_entities.py` | ✅ |
| 64 district portals, 783 official spots | `scripts/scrape_district_portals.py`, `reconcile_official_list.py` | `official_register_report.json` | 783; 63 portals with a list, 1 without | ⚠️ "all 64 portals" = 63 lists + 1 portal that publishes none |

## Track A: topics and preferences (§IV-A, §V-A, §V-B, Tables II–III)

| Claim | Code | Data / config | Reproduced | Status |
|---|---|---|---|---|
| multilingual-e5-base embeddings; Bangla clustered separately | `run_phase3_huggingface_bertopic.py`, `topic_embedding.CLUSTER_MODEL_NAME` | — | — | ⏸ (needs torch) |
| UMAP 15 neighbours, 5 components, min_dist 0, cosine, fixed seed | `run_phase3_huggingface_bertopic.py:164`, seed 42 | — | — | ✅ (code) |
| Minimum topic size 0.4% of the group | `corpus_scaling.MIN_TOPIC_SIZE_FRACTION = 0.004` | — | — | ✅ |
| *(not in the paper)* topic count reduced to 40 (non-Bangla) and 20 (Bangla) | `corpus_scaling.LARGE_CORPUS_MAX_TOPICS = 40`, `BANGLA_MAX_TOPICS = 20` | — | 58 = 39 + 19 | ❌ **undisclosed**: the topic count is a setting, not a finding (F1) |
| Outliers moved to the nearest topic and marked | `run_phase3_huggingface_bertopic.py` | `reviews_with_topics.csv` `topic_assignment` | 4,864 of 14,841 (32.8%) reassigned | ⚠️ share not reported; 52% of "Waterfalls and Parks" and 60% of "Hotel Stay" reviews are reassigned outliers (E1) |
| Gemini temperature 0.2 names topics and builds a 3-level hierarchy | `run_phase4_preference_classification.py:263` | `stage1_topic_interpretations.json`, `topic_preferences.json` | saved output | ⏸ |
| Stage 3 link: argmax cosine (MiniLM), accept if ≥ 0.4 | `run_phase4_preference_classification.py` `TAU_SIM = 0.4` | `topic_preference_mapping.json` | — | ✅ |
| 58 topics (39 + 19), 20 preferences, 7 groups | — | same | 58 / 39+19 / 20 | ✅ |
| Mean similarity 0.734 (0.510–0.924); 91.4% > 0.6; none < 0.4 | — | same | identical | ✅ |
| SDD = 1 − max cos to a large topic, > 0.6 | `stage4_long_tail()` `SDD_THRESHOLD = 0.6`, label+interpretation text embedded with MiniLM | `long_tail_flags.json` | identical | ⚠️ the paper's "e_t" is the embedding of the Gemini-written label, not of the reviews; the result depends entirely on the SDD definition (F2, E1) |
| Scarcity cut min(2%, 0.5/│T│) | `corpus_scaling.scarcity_threshold()` | — | 0.862% for 58 topics | ✅ |
| 38 of 58 topics scarce (16.9% of reviews); 51 below 2%; highest SDD 0.479; 0 long-tail | — | `long_tail_flags.json` | identical (2,502 reviews) | ✅ number / ⚠️ interpretation (F2) |
| Direction 1: 36 pass, 22 close calls (gap < 0.08) linked to both | `run_phase5_bidirectional_validation.py` `AMBIGUITY_MARGIN = 0.08` | `topic_preference_secondary.csv` (22 rows) | 36 / 22 | ✅ |
| Direction 2: < 3 or > 20 topics; 11 / 9 / 0 | same, `MIN/MAX_TOPICS_PER_PREFERENCE` | `phase5_validation_report.json` | 11 / 9 / 0 | ✅ |
| Table II preference sizes (14,841 reviews) | `run_phase7_statistics_visualization.py` | `phase7_preference_frequency.csv` | identical; each row equals its topics' sum | ✅ |
| 50 pairs: 10 own, 10 second-best, 15 near misses, 15 random; 4 blind annotators | sample drawn by `run_phase5_bidirectional_validation.py`; labelled with `label_validation_sample.py` | `phase5_manual_review_sample.csv`, `human_labels/labels_*.csv` | 10/10/15/15; labels from 4 files | ✅ |
| Fleiss κ 0.327, mean Cohen κ 0.335 | `scripts/compute_human_agreement.py` | same | 0.327 / 0.335 (own code) | ✅ |
| Precision 0.875, recall 0.318, F1 0.467 on 40 decided pairs | same | same | identical | ⚠️ the 11 sampled secondary links the pipeline *does* make are scored as "no"; counting them: P 0.688, R 0.500, F1 0.579 (F3) |
| Size test: 4,156 / 6,827 / 10,983 / 14,842; 39 topics each; Jaccard 0.944 / 0.842 / 0.944 | `run_phase6_sensitivity_analysis.py` | `phase6_sensitivity_report.json` | identical (read) | ⚠️ the size test uses a different configuration (one model, no Bangla split, no Gemini names, mean similarity 0.43 vs 0.734) and the same topic cap, so "39 each time" is the cap (F1) |

## Track B: places (§IV-B, §IV-C, §V-C to §V-F, Table IV)

| Claim | Code | Data / config | Reproduced | Status |
|---|---|---|---|---|
| Gazetteer reader: place names, mined Bangla names, reviewed food/activity/transport lists | `scripts/extract_mentions.py`, `build_gazetteer.py`, `mine_bangla_place_names.py`, `config/logic/` | `phase4_mentions.csv` | — | ✅ |
| Grounding rule (quote, place, detail must be in the review) | `gem_schema.find_span`, `understand_reviews.py` | `test_gem_schema.py`, `test_understand_reviews.py` | 0 gazetteer drops; 127 Gemini drops (74+13+37+3) | ✅ |
| 7,630 mentions in 3,656 reviews; 3,731 / 2,045 / 997 / 567 / 290 | `extract_mentions.py` | `phase4_mentions.csv` | identical (own count) | ✅ |
| 2,818 Bangla-script mentions in 1,175 reviews | — | same | identical | ✅ |
| m(a,b) = 0.40 phonetic + 0.25 string + 0.20 containment + 0.15 geography; merge ≥ 0.72; weights set before testing | `resolve_entities.py:78-79` `WEIGHTS`, `MERGE_THRESHOLD` | — | constants match; weights in git since 6 Oct 2026 | ✅ |
| 840 spellings → 539 entities; 122 with > 1 spelling | `resolve_entities.py` | `phase4_entity_variants.csv` | identical | ✅ |
| B-cubed P = R = F1 = 0.966 "on 29 hand-made groups of spelling variants" | `resolve_entities.bcubed()` | `entity_resolution_gold.csv` | 0.966 (own code) | ❌ wording: 29 *spellings* in 22 groups, only 6 with more than one spelling, written by the developers; too small to support the claim (F4) |
| Visibility V0–V3 from OSM and Wikidata; lookup failure → unknown, never V0 | `build_gazetteer.py` | `phase4_gazetteer.csv` | 2 / 8 / 18 / 42 of 70 | ✅ |
| Gem score weights 0.30 / 0.30 / 0.15 / 0.15 / 0.10; mentions capped at 10; V0 1, V1 0.65, V2 0.30, V3 0; missing terms rescaled | `score_gems.py:97-112, 341` | `phase4_gem_scores.csv` | rescoring from stored terms: max error 5.5e-5 | ✅ |
| 54 candidates of 146 entities; top five (Table IV) | `score_gems.py` | same | identical | ✅ |
| *(implicit)* the gem score decides the tiers | `backend/routers/tiers.py` | — | the tier rules never read the gem score | ⚠️ the score only orders lists; say so |
| Tier rules: popular ≥ 1,000 Google reviews or V3 or official + ≥ 20; gem V0/V1, ≤ 100, not official, ≥ 2 reviews; 25 km "part of"; rivers/towns left out | `backend/routers/tiers.py` | `config/tier_rules.json` v2026.2 | — | ✅ |
| 6 gems, 28 lesser-known, 81 popular | same | snapshot database | **rebuilt**: 6 / 28 / 81 | ✅ |
| Cut-offs set on 3 examples before testing | — | `tier_rules.json` v2026.2 (popular cut moved from 5,000 to 1,000) | git order checked | ✅ v2026.2 was committed at 17:27 on 4 Dec together with a **blank** labelling sheet (`7754ee4`); the person's labels were committed at 20:03 (`4e91bfd`) |
| Fragile: 13 protected, 9 ECA; never suggested as alternatives | `fragility_flags.py`, `backend/routers/valve.py` | `fragility_flags.csv` | 13 / 9 | ✅ (tested in `test_valve_officer.py`) |

## Person checks (§V-D, §V-E, Tables V–VI)

| Claim | Code | Data | Reproduced | Status |
|---|---|---|---|---|
| Tiers vs a person: 26 places, 18 agree (69.2%), κ 0.479 (0.15–0.74), gem P 1.00 R 0.86, popular 0.73 / 0.79, lesser-known 0.20 | no committed script for the 26-place version | `gold/tier_examples_unaiza.csv`, `v2/results/tiers_vs_person.json` | identical **after** adding 3 documented hand matches | ⚠️ the committed comparison has 23 places; the step that makes 26 is manual (F5) |
| Without Birisiri: 68.0%, κ 0.444 | — | — | not recomputed | — |
| 96.4% of published places real (27/28, Wilson 82.3–99.4); gems 6/6 | — | `gold/discovery_check_unaiza.csv` | identical | ⚠️ 15 of the 27 "real" are "real, unsure of district" (F6) |
| Annotator "had not seen the system's tiers" | — | same | — | ✅ confirmed by the annotator on 6 Dec 2026: the tier column was not visible while labelling (F6) |
| District right for 10 of 11 | — | same | not recomputed | — |
| Gold set: 3 annotators, 100 reviews, token κ 0.405–0.414, span F1 0.44–0.49; majority → 90 reviews, 151 spans (88 / 55 / 8) | `scripts/gold_agreement.py`, `gold_vs_systems.py` | `gold/annotations/*.jsonl`, `extractors_vs_human_gold.json` | 90 reviews / 151 spans (read) | ⚠️ FOOD has 8 spans; Gemini was scored on 41 of the 90 reviews, the others on 89–90 |
| Gazetteer P .67, R .12, F1 .20 vs the human majority | same | same | read | ⏸ |
| Gemini read 1,202 reviews in 15 requests, 1,688 reports, 127 dropped | `scripts/understand_reviews.py` | `v2/understand_log_v2026.3.json` | 1,202 / 15 / 1,688 / 127 (read) | ⏸ |
| Table V against a 40-review **AI** reference | `scripts/student_metrics.py` | `v2/results/teacher_vs_gold_v2026.3.json`, `baseline_vs_gold.json` | read | ⚠️ the reference was made by an AI assistant (correctly labelled in the paper) |
| Student model: 1,123 reviews, 6.0 min, read 14,841 in 5.7 min, κ 0.820 / 0.901 / 0.681 | `scripts/train_student.py` | `v2/student_results.zip` | read | ⏸ |
| Translation keeps 69% (60–77%); ≤ 83% if respelled; places 58/84; Banglish 0/10 | `scripts/translation_loss.py` | `translation_loss_pairs.csv`, report | 68/99 = 0.69; 58/84 (own count) | ✅ |
| Detector misreads: 157 texts; 12 checked, 11 Banglish/mixed (64.6–98.5), wrong for 12/12 (75.7–100) | — | `gold/banglish_detector_check_unaiza.csv` | identical (lower bound is 75.75) | ✅ |
| Official lists: 20 of 100 reviewed places; 29 of 783 spots (4%) | `reconcile_official_list.py` | `official_register_report.json` | identical (read) | ✅ |
| 512 names pass the toponym filter, 397 on no list | `discover_unlisted_places.py` | `unlisted_place_report.md` | not recomputed | — |
| Coverage 32 / 13 / 19 districts; top three hold 33% | `coverage_gaps.py` | `coverage_report.json` | identical (read) | ✅ |
| Origin known for 33.4% (5,121 domestic, 62 foreign) | `analyze_audience.py` | `phase4_audience_report.json` | identical (read) | ✅ |
| Bootstrap 5,000 resamples; Wilson for proportions | `scripts/student_metrics.py` and the 4 Dec session (seed 20261204) | `v2/results/confidence_intervals.json` | κ interval 0.16–0.74 with Python's generator | ✅ |

## The system (§IV-D)

| Claim | Where | Status on 6 Dec 2026 |
|---|---|---|
| SQLite + FastAPI + plain HTML/JS site | `backend/`, `frontend/` | ✅ 51 of 53 endpoint calls behave as expected; the 2 others ask `/api/places` for entities, which the page never does |
| Near me 25/50/100 km with three tiers | `backend/routers/nearby.py` | ✅ |
| Place pages with five sections, each line linked to its review | `backend/routers/tiers.py` (`/api/profile`), `/api/receipts` | ✅ |
| 7-day alerts: news naming a place or a Hill Tracts district, plus traveller reports | `backend/routers/alerts.py` | ✅ (Google News RSS; slow on a cold cache: 17 s for the watch list) |
| Chat answers from the database | `backend/routers/chat.py` | ✅ English / Banglish; Bangla questions only reach search |
| Trip planner, compare, "too crowded?" | `itinerary.py`, `valve.py` | ✅ (compare works on the 116 collected places only) |
| Admin panel: keys, monthly limit, one-click pipeline | `frontend/admin.html`, `backend/routers/admin.py`, `.github/workflows/pipeline.yml` | ✅ locally and on GitHub; not yet deployed publicly (docs/HANDOVER.md) |
| 38 test suites, ~2,400 checks, run on every push | `scripts/test_*.py`, `.github/workflows/ci.yml` | ⚠️ 38 files at the snapshot, but CI ran 35 of them; 41 files and 40 in CI now |
