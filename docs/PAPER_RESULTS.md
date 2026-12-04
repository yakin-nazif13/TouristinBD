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

- 58 topics; 20 preferences. All 58 topics are mainstream, so the long-tail rule finds no niche topic.
  The draft is unchanged here.
- Review share: Wildlife and Forest Exploration 6,447 (43.4%); Waterfalls and Parks Visits 3,600 (24.3%).
  Together they hold 67.7%.
- Direction 1 (topics): 0 below the similarity threshold, 22 ambiguous (also mapped to their runner-up), 36 pass.
- Direction 2 (preferences): 11 adequate, 9 under-covered, 0 over-covered.

## 3. Human check of the topic → preference matching (**Changed**: replaces the one-annotator pilot)

Source: `data/phase5_human_validation_report.json`. Four annotators (Farhan, Rifat, Unaiza, Yakin) labelled
50 pairs, blind and independently.

| Measure | Value |
|---|---|
| Fleiss' kappa | **0.327** (fair) |
| Mean pairwise Cohen's kappa | 0.335 (range 0.010 to 0.557) |
| Pairs with a majority / tied 2–2 | 40 / 10 (ties excluded) |
| Pipeline vs. majority: precision / recall / F1 / accuracy | **0.875 / 0.318 / 0.467** / 0.600 (TP 7, FP 1, FN 15, TN 17) |
| Share of "yes": pipeline's own links / runner-up preference / near misses / random pairs | 0.88 / 0.75 / 0.62 / 0.09 |

Pairwise kappa: farhan–rifat 0.010, farhan–unaiza 0.307, farhan–yakin 0.256, rifat–unaiza 0.557,
rifat–yakin 0.448, unaiza–yakin 0.433.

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

## Not measured yet

- Gold-set agreement: only Farhan has finished (100 overlap reviews, 96 annotated).
- Precision of hidden-place discovery: none of the 54 candidates or 397 new names has been checked by a person.
- Comparison with Zhang, Nguyen and Shimizu: their reported figures have not been checked against their paper.
