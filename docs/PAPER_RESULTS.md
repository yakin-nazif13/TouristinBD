# Measured results for the IEEE paper (as of 2026-12-04)

Every number is copied from the file named in its section. **Changed** marks a number that differs from
the draft `TouristinBD_IEEE_paper.docx`.

## Corrections that apply throughout

1. **The 40-review reference for the LLM-reading results (section 8) was read by an AI assistant
   (Claude), not by a person** (`gold.reader = claude-session`). Call it an "AI-produced reference
   reading", never "human gold" or "hand-annotated".
2. **Fact-span F1 has two definitions.** Gemini scores 0.619 when any overlap counts and 0.431 when the
   spans must overlap by at least half (IoU ≥ 0.5). Name the definition wherever you quote a figure.
3. **Two corpora.** The topic and preference analysis (sections 2–4) ran on **14,841** reviews. The current
   collection is **15,518**: it adds 676 YouTube comments and 1 visitor review, and the entity extraction
   in section 5 uses all of them. Say which one each number comes from.

## 1. Corpus

Sources: `data/phase2_report.md`, `data/phase3_language_report.md`, the database.

| | Value |
|---|---|
| Reviews / places / divisions | **15,518** / 116 / 8 (**Changed**: the draft has 14,841) |
| By source | Google Maps 14,603 · YouTube 676 (**new**) · Booking.com 238 · visitor 1 |
| Raw rows → kept | 16,786 → 15,518 (1,099 too short, 169 duplicate texts) |
| Date range | 2011-08-09 to 2026-12-02 |
| Mean rating / five-star share | 4.51 / 66.8% |
| Median length | 33 words (**Changed**: the draft has 35) |
| Language: en / bn / mixed / bn-latn / other / none | 10,481 / 4,521 / 281 / 148 / 84 / 3 |
| Bangla, Banglish or mixed | **31.9%** (**Changed**: the draft has 29.7%) |
| Labelled from the reviewer's original text | 96.5% (**Changed**: the draft has 96.4%) |

## 2. Topics and preferences (corpus of 14,841)

Sources: `data/phase7_preference_frequency.csv`, `data/phase5_validation_report.md`.

- 58 topics; 20 preferences. The long-tail rule (size < 2% **and** SDD > 0.6) finds no niche topic. 38 of
  the 58 topics are scarce (under 2% of reviews; 2,502 reviews, 16.9%), but none is distinct enough: the
  highest SDD among them is 0.479. Source: `data/long_tail_flags.json`.
- Topic → preference similarity (`data/topic_preference_mapping.json`): mean 0.734, range 0.510–0.924;
  53 of 58 topics (91.4%) above 0.6; none below 0.4.
- Review share: Wildlife and Forest Exploration 6,447 (43.4%); Waterfalls and Parks Visits 3,600 (24.3%).
  Together they hold 67.7%.
- Direction 1 (topics): 0 below the similarity threshold, 22 ambiguous (also mapped to their runner-up), 36 pass.
- Direction 2 (preferences): 11 adequate, 9 under-covered, 0 over-covered.

## 3. Human check of the topic → preference matching (**Changed**: replaces the one-annotator pilot)

Source: `data/phase5_human_validation_report.json`. Four annotators (Farhan, Rifat, Unaiza, Yakin) labelled
50 pairs, blind and independently.

| Measure | Value |
|---|---|
| Fleiss' kappa | **0.327** (fair; 95% CI 0.165–0.471) |
| Mean pairwise Cohen's kappa | 0.335 (range 0.010 to 0.557) |
| Pairs with a majority / tied 2–2 | 40 / 10 (ties excluded) |
| Pipeline vs. majority: precision / recall / F1 / accuracy | **0.875 / 0.318 / 0.467** / 0.600 (TP 7, FP 1, FN 15, TN 17) |
| Share of "yes": pipeline's own links / runner-up preference / near misses / random pairs | 0.88 / 0.75 / 0.62 / 0.09 |

Pairwise kappa: farhan–rifat 0.010, farhan–unaiza 0.307, farhan–yakin 0.256, rifat–unaiza 0.557,
rifat–yakin 0.448, unaiza–yakin 0.433.

95% confidence intervals (bootstrap over pairs, 5,000 resamples, `data/v2/results/confidence_intervals.json`):
precision 0.60–1.00, recall 0.14–0.52, F1 0.23–0.67.

**The 10 ties are not resolved (decision 2026-12-04).** All four annotators voted on them, so nobody
independent was left to break them. Report the 40 decided pairs, with this range over all 50:

| Ties counted as | Precision | Recall | F1 |
|---|---|---|---|
| Left out (40 pairs) | 0.875 | 0.318 | 0.467 |
| All "yes" | 0.900 | 0.281 | 0.429 |
| All "no" | 0.700 | 0.318 | 0.438 |
| Best case for the pipeline | 0.900 | 0.375 | 0.529 |
| Worst case for the pipeline | 0.700 | 0.233 | 0.350 |

In every case the pipeline's links are usually right (precision ≥ 0.70) but it finds a minority of the
links people accept (recall ≤ 0.375).

Reading: when the pipeline links a topic to a preference, the link is usually right. But it misses most
links people accept: broad topics fit several preferences, and people say "yes" to most runner-ups.
Agreement between people is only fair, which limits how much weight these figures can bear.

## 4. Sensitivity to corpus size (**Changed**: Yakin's seeded re-run)

Source: `data/phase6_sensitivity_report.md`.

| Reviews | Topics | Preferences covered | Mean similarity | High-confidence share | Jaccard vs. previous size |
|---:|---:|---:|---:|---:|---:|
| 4,156 | 39 | 17/20 | 0.431 | 0.641 | — |
| 6,827 | 39 | 18/20 | 0.445 | 0.615 | 0.944 |
| 10,983 | 39 | 17/20 | 0.431 | 0.564 | 0.842 |
| 14,842 | 39 | 18/20 | 0.431 | 0.590 | 0.944 |

The stability rule (Jaccard ≥ 0.95) is still not reached. The draft's table (0.850 / 0.842 / 0.889, with
37 topics at the largest size) is out of date.

## 5. Entity extraction and resolution (corpus of 15,518)

Sources: `data/phase4_extraction_report.md`, `data/phase4_resolution_report.md`.

| | Value (**Changed** from the draft where marked) |
|---|---|
| Grounded mentions / reviews with one / distinct surface forms | **7,630** / **3,656** / **744** (draft 7,587 / 3,620 / 743) |
| PLACE / ACTIVITY / FOOD / ACCESS / TIP | 3,731 / 2,045 / 997 / 567 / 290 |
| In Bangla script | **2,818** mentions in **1,175** reviews (draft 2,780 / 1,144) |
| Dropped by the grounding rule | 0 (0.0%) |
| Resolution: surface forms → entities | **840** → 539; 122 with more than one variant (104 beyond letter case) |
| B-cubed precision / recall / F1 (29 hand-made variant groups) | 0.966 / 0.966 / 0.966 |

## 6. Hidden places

Sources: `data/phase4_gazetteer_report.md`, `data/phase4_gem_score_report.md`, `data/fragility_report.md`,
`data/unlisted_place_report.md`, `/api/tiers` (rules `config/tier_rules.json` v2026.2).

- Visibility of the 70 PLACE entities: V0 2, V1 8, V2 18, V3 42.
- 54 gem candidates (out of 146 entities). Top five:

  | Place | Score | Visibility | Reviews |
  |---|---:|---|---:|
  | Gangamati | 0.91 | V0 | 12 |
  | Sardar Bari | 0.80 | V1 | 20 |
  | Pashur | 0.75 | V1 | 10 |
  | Birisiri | 0.75 | V1 | **24** (**Changed**: the draft has 16) |
  | Fatrar Chor | 0.69 | V0 | 3 |

- Fragility: 13 protected, 9 in an Ecologically Critical Area, 2 managed, 99 neither, 5 unknown; 23
  suggested for limited promotion.
- Place names found by their shape: 512 pass the gate; **397** are new (**Changed**: the draft has 394).
  None has been reviewed by a person yet.
- Tiers (**new**): 81 popular, 28 lesser-known, 6 hidden gems.

## 7. Translation loss, the official lists, coverage, audiences

Sources: `data/translation_loss_report.md`, `data/official_register_report.md`, `data/coverage_report.md`,
`data/phase4_audience_report.md`.

- **Translation (unchanged).** Over 285 Bangla reviews, 69% of the named entities survive translation
  (95% CI 60–77%); at most 83% would survive even if every respelled name were matched. 58 of 84 places
  survive. Google kept the meaning of 0 of 10 Banglish reviews. Lost in translation and little-known:
  9 of 22, against 0 of 8 missed by our own lists (Fisher p = 0.067, not significant).
- **Official lists (unchanged).** 783 spots across 64 portals. 20 of 100 reviewed places appear on their
  own district's list. 11 of 38 lesser-known candidates are listed somewhere. Travellers mention 29 of the
  783 official spots (4%). 30 possible matches wait for a person.
- **Coverage.** 32 of 64 districts have no reviewed place, 13 are thin and 19 are covered. The three
  busiest districts hold **33%** of reviews (**Changed**: the draft has 32%).
- **Audiences.** Reviewer origin is known for **33.4%** of reviews: 5,121 domestic, 62 foreign
  (**Changed**: the draft has 31.3%, 4,579 and 62). That is too few foreign reviews to compare the two groups.

## 8. Reading reviews with an LLM (Gemini) — AI reference, see correction 1

Sources: `data/v2/understand_log_v2026.3.json`, `data/v2/results/teacher_vs_gold_v2026.3.json`,
`data/v2/results/baseline_vs_gold.json`.

The run used `gemini-3.5-flash`: 15 requests read 1,202 reviews (95 failed) and kept 1,688 traveller
reports. Another 127 reports were dropped because the review did not contain their text, place, detail or
visit time.

| Measure (40 reviews, 109 reference facts) | Gemini | Word-list baseline |
|---|---|---|
| Fact spans, any overlap: P / R / F1 | 0.778 / 0.514 / 0.619 | 0.594 / 0.174 / 0.270 |
| Fact spans, IoU ≥ 0.5: P / R / F1 | 0.542 / 0.358 / 0.431 | 0.156 / 0.046 / 0.071 |
| Kind of fact (matched spans): agreement (kappa) | 0.821 (0.796) | — |
| Recommends / warns (matched spans): agreement (kappa) | 0.872 (0.809) | — |
| Copied-review detection: accuracy (kappa) | 0.975 (0.908) | — |
| First-hand visit: accuracy (kappa) | 0.425 (0.107) | — |

## 9. A small multilingual model trained on Gemini's output (student)

Source: `data/v2/student_results.zip` → `metrics.json`.

`xlm-roberta-base`, trained on 1,123 reviews (1,606 facts) in 6.0 minutes on Colab. It then read all
14,841 reviews (14,854 facts) in 5.7 minutes.

| Measure | vs. Gemini (130 held-out reviews) | vs. AI reference (40 reviews) |
|---|---|---|
| Fact spans, overlap: P / R / F1 | 0.322 / 0.300 / 0.311 | 0.352 / 0.174 / 0.233 |
| Kind (matched spans): agreement (kappa) | 0.896 (0.820) | 0.842 (0.777) |
| Recommends / warns given a fact: accuracy (kappa) | 0.794 (0.683) | 0.771 (0.651) |
| Copied-review detection: accuracy (kappa) | 0.969 (0.901) | 0.925 (0.754) |
| First-hand visit: accuracy (kappa) | 0.869 (0.681) | 0.400 (0.077) |

Span overlap F1 against Gemini, by language: English 0.376 (54 reviews), Bangla 0.290 (45), mixed 0.194 (23).

## 10. Do the tiers match a person? (**new**)

Sources: `data/gold/tier_examples_unaiza.csv` (labels), `data/v2/results/tiers_vs_person.json`,
`data/v2/results/confidence_intervals.json`. One annotator (Unaiza) labelled 44 places as hidden gem,
lesser-known or popular without seeing the system's tier; 3 were "don't know", so 41 are scored.

- **Coverage:** the system puts 26 of the 41 places into a tier (63%). 5 of the other 15 are left out on
  purpose by the "not a place" rule (Muradpur, Muktagachha, Mongla, Pashur, Sitakunda). 10 are not in the
  system at all (Moheshkhali, Sonadia Island, Niladri Lake, Konglak, Lalmai, Rajkandi, Chera Dwip, Baluar
  Char, Tejpur, Mirpur).
- **Agreement on the 26 tiered places: 18/26 = 69.2% (95% CI 50.0–84.6%), Cohen's kappa 0.479 (95% CI
  0.15–0.74).** Three sheet names are in Bangla and were matched by hand to the system's English names:
  হিমছড়ি পাহাড় = Himchari Fountain and Hill, হাম ঝর্ণা = Hum Hum Waterfall, and (likely, not certain)
  শাপলা বিল = Dibir Haor Shapla Bil. Without the uncertain one: 18/25 = 72.0%, kappa 0.524.
- **Strict score** (every untiered place counted wrong): 39.0%, kappa 0.222.

| Tier | Precision | Recall | Person said / system said |
|---|---|---|---|
| Hidden gem | **1.00** | 0.86 | 7 / 6 |
| Lesser-known | 0.20 | 0.20 | 5 / 5 |
| Popular | 0.73 | 0.79 | 14 / 15 |

- All 6 system gems are gems to the annotator; the one gem it misses is China Matir Pahar (it says
  lesser-known: 201 Google reviews).
- Lesser-known is the weak tier. Guliakhali, Puthia and Alutila have over 1,000 Google reviews (the
  popular cut-off), and Nilgiri is on the government list with 164 traveller reviews, so the system calls
  them popular; the person calls them lesser-known. Do not move the cut-off to fit these labels: that would
  tune the rules on the test set.
- **Two answers were corrected after the first pass** and are marked in the sheet: Sada Matir Pahar
  (mixed up with Sada Pathor, Sylhet) and Birisiri. The annotator said she "remembered" Birisiri "from the
  project"; if that memory came from the system's own gem list, the label is not independent. Leaving
  Birisiri out: 17/25 = 68.0%, kappa 0.444, gem precision 1.00, recall 0.83.

## 11. Are the discovered places real? (**new**)

Sources: `data/gold/discovery_check_unaiza.csv`, `data/v2/results/discovery_check.json`. One annotator judged
every published hidden gem (6) and lesser-known place (28), shown in shuffled order without the tier.
Answers: Y real, in the district shown; D real, other district; N not a real place or not for tourists;
?a don't know whether it is real; ?b real, unsure of the district.

| | Places | Real | Not real / not for tourists | Unknown (left out) | Precision (95% Wilson CI) |
|---|---|---|---|---|---|
| All published | 34 | 27 | 1 | 6 | **96.4%** (82.3–99.4%) |
| Hidden gems | 6 | 6 | 0 | 0 | **100%** (61.0–100%) |
| Lesser-known | 28 | 21 | 1 | 6 | **95.5%** (78.2–99.2%) |

- Not for tourists: Hatirjheel Lake (her words: "not tourist").
- District checked for 11 places: 10 right (**90.9%**, 62.3–98.4%). Wrong: Padma Garden Footbridge. No
  district stored at all: Madhabpur Lake.
- Unknown to the annotator: Hatir Banglow, Sreepur Zero Point, Ali Amjad's Clock, Dibir Haor Shapla Bil,
  Baithakata Floating Market, Bhimruli Floating Guava Market.

## 12. Gold set: do two people mark the same facts? (**new**, partial)

Source: `data/gold/gold_agreement_report.md`. Farhan (updated 2026-12-04) and Rifat, 100 shared reviews.
Yakin's annotation is in progress; these numbers will change when it is in.

| | Value |
|---|---|
| Token-level Cohen's kappa | **0.405** (95% CI 0.332–0.478), moderate |
| Span F1, exact / partial overlap | 0.305 / 0.440 |
| PLACE / ACTIVITY / FOOD, partial F1 | 0.486 / 0.340 / 0.545 |
| By language, partial F1: bn / en / mixed / bn-latn | 0.400 / 0.536 / 0.400 / 0.519 |
| "Is this the reviewed place?" agreement | 0.820 over 61 matched place spans |
| Spans marked: Farhan / Rifat | 160 / 299 (Rifat marks every geographic word, e.g. "Bangladesh", districts) |
| Reviews to adjudicate | 84 |

Until a person-made reference exists, sections 8 and 9 keep using the AI-produced reference (correction 1).

## 13. Banglish detection (**new**; the classifier is dropped, decision 2026-12-04)

- **The classifier could not be trained.** Farhan and Rifat each labelled the same 500 Latin-script texts
  (`data/banglish_labels/`). The pool was drawn in October, before the YouTube collection, and is almost all
  English: Farhan 499 English / 1 Banglish, Rifat 490 English / 10 mixed. Raw agreement 98.0%, Cohen's kappa
  0.089: they never agreed on a single Banglish or mixed text, so there is only one class to learn from.
  Report it as future work.
- **The off-the-shelf detector misreads Banglish.** 157 Latin-script texts in the corpus carry another
  language's tag (Indonesian, Slovenian, Somali, Albanian, Norwegian…): 88 YouTube, 68 Google Maps, 1
  Booking.com. A person (Unaiza) labelled a random 12 of them without seeing the tag
  (`data/gold/banglish_detector_check_unaiza.csv`, `data/v2/results/banglish_detector_check.json`):
  8 Banglish, 3 mixed, 1 English, 0 in another language. So **11 of 12 (91.7%, 95% CI 64.6–98.5%) are
  Banglish or mixed**, and **the detector's tag was wrong for all 12 (95% CI 75.7–100%)**. Example:
  "vlo lagse... nijer car ba bike thakle onek vlo hoy" was tagged Slovenian. A sample of 12 is small; quote
  the interval.

## 14. Comparison with Zhang, Nguyen and Shimizu (2026)

Source for their numbers: Zhang, T., Nguyen, V.T., Shimizu, T. (2026), *Journal of Open Innovation:
Technology, Market, and Complexity* 12, 100757, doi:10.1016/j.joitmc.2026.100757 (page and table given).

| | Zhang et al. | TouristinBD |
|---|---|---|
| Data | 265,518 TripAdvisor reviews of Tokyo, English only (Table 2) | 14,841 reviews for topics, 15,518 for places; Google Maps, YouTube, Booking.com; 31.9% Bangla, Banglish or mixed |
| Clustering embedding | all-MiniLM-L6-v2, English (Fig. 2) | multilingual-e5-base |
| UMAP | n_neighbors 15, n_components 5, min_dist 0, cosine | same |
| LLM | GPT-4, temperature 0.3 (§3.4.1) | Gemini |
| Topics → preferences | 1,071 → 212 (219 after two cycles) (Tables 3, 5, 11) | 58 → 20 |
| Long-tail rule | size < 2% and SDD > 0.6; SDD = mean cosine dissimilarity of c-TF-IDF vectors to all other topics (§3.4.2.4) | size < 2% and SDD > 0.6; **SDD = 1 − highest embedding similarity to an abundant topic (a different definition)** |
| Long tail found | 89 preferences (42%) from 6.1% of reviews (Table 7) | **0** (38 topics scarce, highest SDD 0.479) |
| Similarity threshold | 0.4 | 0.4 |
| Mean similarity | 0.58 → 0.67 after two manual cycles (Table 11) | 0.734 |
| Share above 0.6 / below 0.4 | 56.3% → 73.8% / 12.4% → 4.2% (Table 11) | 91.4% / 0% |
| Coverage (< 3 / 3–20 / > 20 topics) | 16.0% / 77.8% / 6.1% of 212 preferences (Table 10) | 9 / 11 / 0 of 20 preferences |
| Human check | 2 reviewers on flagged mappings only, with a rubric; Cohen's κ = 0.73; disagreements resolved by discussion (§3.5.4) | 4 annotators, blind, 50 pairs including runner-ups, near misses and random pairs; Fleiss κ 0.327 (0.165–0.471); ties left unresolved |
| Sensitivity | 20K–100K; stable from 80K; 40K "viable minimum" (Table 12, §4.5) | 4,156–14,842; never stable (Jaccard 0.944 / 0.842 / 0.944) |
| Baseline benchmark | LDA / BERTopic / LLM-only / combined: long-tail capture 10, 26, 17, 42 of 42 (Table 4) | not run |
| Validation against outside data | none: "all validation assessments rely on the same TripAdvisor dataset" (§5.3) | official tourist lists of 64 districts; a person's check of every published gem |

**Read the comparison with these limits:**

- Similarity scores from different embedding models are not on one scale, so 0.734 vs 0.67 does not show
  a better mapping. The human check (recall 0.318) is the better guide.
- The SDD definitions differ, so "0 vs 89 long-tail" is not a like-for-like failure of their rule.
- Our corpus (14,841) is below their own recommended minimum of 40,000 (§4.5). Their method finding no long
  tail here partly reflects data size. That is the point for a low-resource destination: Bangla-language
  reviews of Bangladeshi places will not reach 80,000 for most places.
- Their κ = 0.73 was measured only on flagged mappings, after a rubric, by two reviewers. Ours covers random
  and near-miss pairs, blind, with four people, so it is a harder test. The two kappas are not comparable.

**What this work adds that they do not have** (each backed by a section above):

1. Bangla, Banglish and mixed reviews, read in the reviewer's own words (§1; their limitation 1, §5.3).
2. Long tail at the level of places, not topics: 6 hidden gems, all 6 confirmed real by a person, and 28
   lesser-known places, 95.5% confirmed (§10, §11).
3. A measure of what translation loses: 69% of named places survive translation; 0 of 10 Banglish reviews
   kept their meaning (§7).
4. Validation against independent data: the official tourist lists (§7; their limitation 3, §5.3).
5. Every extracted fact is tied to the review text it came from: 7,630 mentions, 0 dropped by the grounding
   rule (§5).
6. A small free model that reads all 14,841 reviews in 5.7 minutes after learning from Gemini (§9),
   against their cost argument that an LLM cannot read a whole corpus (§4.2.3).
7. Change over time and the last 7 days of news for each place (the running system); they list temporal
   dynamics as future work (§5.3, limitation 2).
8. A working traveller application and a one-click pipeline a non-programmer can rerun; they leave the
   step from preferences to products as future work (§4.3.3).

## Still to do (as of 2026-12-04)

| Item | Who | Status |
|---|---|---|
| Gold set: Yakin's 100 shared reviews, then three-way agreement and a person-made reference for §8–9 | Yakin, then computed | in progress |
| Banglish: a person checks a sample of the 157 misread texts | Unaiza | **done** (12 texts, §13) |
| Phase 5 ties | — | left unresolved by decision; report the range (§3) |
| Baseline benchmark like their Table 4 (LDA, BERTopic only, LLM only) | optional | not run |
| 397 unlisted names and 30 official-list matches | optional | not checked by a person |
| Single-annotator results (§10, §11) and the Birisiri note | — | state as a limitation |
