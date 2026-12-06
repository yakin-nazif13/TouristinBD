# What changes from the professor-review draft, and why

The draft is the IEEE-format paper of 4 December 2026 (tag `paper-ieee-2026-12-04`; see `VERSIONS.md`). It was
shared with the supervising professor and **not submitted anywhere**. Each change below rests on an experiment
whose plan was on GitHub before it ran (`PREREGISTRATION.md`, commit `78cdeab`), or on the number check
(`verify_paper_numbers.py`, 86 of the draft's numbers reproduced, 0 different). Result files are in
`research/results/`. Where an experiment contradicts the draft, the journal version follows the experiment.

## 1. Track A: "the topic-level long-tail rule finds no long-tail topic"

**Draft.** 38 of 58 topics are scarce; the highest semantic difference (SDD) among them is 0.479, below 0.6, so
no topic is long-tail. The draft uses this to argue for place-level discovery. (Its limitations mention that
its SDD is adapted from Zhang et al.'s; E1 shows that the adaptation decides the answer.)

**Evidence.**

| Experiment | Result |
|---|---|
| E1, SDD definitions | The count depends on the definition: 0 of 38 with the draft's SDD (label embeddings, closest abundant topic); **38 of 38** with Zhang et al.'s own (c-TF-IDF, mean to all topics); 0 with review-centroid SDDs |
| E3a, size dependence | SDD falls as topics grow, under every definition: Spearman ρ −0.43 (c-TF-IDF, 95% CI −0.65 to −0.17), −0.49 (c-TF-IDF within the language group), −0.40 (the draft's SDD, −0.60 to −0.16) |
| E3b, size-matched nulls | With Zhang et al.'s SDD, **100%** of random review samples of each scarce topic's size pass 0.6, even samples taken from the single largest topic. By the pre-registered rule, "38 of 38" is not evidence of niche interests. Every real scarce topic is more distinct than a random mixture of its size (38 of 38), which E8 explains |
| E8, place concentration | **32 of 38** scarce topics take at least half their reviews from one place, against 1 of 20 abundant topics (one-sided Mann–Whitney p = 3.0 × 10⁻⁹, rank-biserial 0.94; medians 0.90 against 0.12). All 32 are beyond what their size explains. It holds with Google Maps reviews only, and without the reassigned outliers (35 of 38) |

**Journal version.** On reviews collected place by place, small topics are mostly the vocabulary of a single
place, and every SDD tested rises as topics shrink. So neither "0 long-tail topics" (the draft) nor "38" (Zhang
et al.'s definition) says anything about niche traveller interests: topic-level long-tail detection here
measures how many reviews a place has. That, not "the rule found nothing", is the reason to look for less-known
places directly (Track B).

## 2. What the four annotators judged

**Draft.** Its second contribution describes the adapted pipeline as "checked blind by four annotators" in the
same sentence as the finding that the long-tail rule "finds nothing", so a reader takes the check to cover that
finding.

**Evidence.** The 50 pairs (Fleiss κ 0.327) ask whether a topic belongs to a travel preference. Nobody judged
whether a topic is a long-tail pattern.

**Journal version.** The study is described as validation of topic-to-preference links. Whether small topics
are distinct interests, single places or noise is H5 (planned, `PREREGISTRATION.md`).

## 3. Tiers against popularity alone (E6)

**Draft.** The tiers agree with one person on 18 of 26 places, Cohen's κ 0.479.

**Evidence** (same 26 places, labels and hand matches; 5,000 bootstrap resamples; difference = system minus
baseline):

| Baseline | κ | Difference (95% CI) | Verdict |
|---|---:|---|---|
| B1: Google review count with the draft's own cut-offs | 0.344 | +0.135 (−0.10 to +0.36) | no detectable difference |
| B1′: as B1, a place with no Google count is lesser-known | 0.137 | +0.342 (+0.06 to +0.59) | system better |
| B2: Google review count as a ranking, the system's class counts | 0.088 | +0.391 (+0.07 to +0.69) | system better |
| B3: our own review count as a ranking, the system's class counts | 0.218 | +0.261 (−0.04 to +0.55) | no detectable difference |

8 of the 26 places have no Google count. B1 counts them as 0 reviews, so it calls them gems, which is close to
the "barely on the map" signal the tier rules use.

**Journal version.** The baselines are reported. The claim is limited to what they support: the tier rules beat
Google counts used as a ranking, and do at least as well as the same cut-offs applied to Google counts alone;
with 26 places, an advantage over that simple rule is not detectable. A larger blind labelling (H1) is needed
before a stronger claim.

## 4. A classical baseline for Track A (E5, LDA)

**Draft.** No topic-model baseline; the conclusion lists comparing LDA as future work.

**Evidence** (LDA per language group with the draft's 39 + 19 topics, five seeds, the draft's vocabulary
settings; pre-registered configuration, not tuned):

| Measure | BERTopic (draft) | LDA, five seeds | Verdict |
|---|---|---|---|
| NPMI coherence, non-Bangla | 0.328 | −0.136 to −0.082 | BERTopic higher on every seed |
| NPMI coherence, Bangla | 0.287 | −0.004 to 0.149 | BERTopic higher on every seed |
| Topic diversity, non-Bangla / Bangla | 0.619 / 0.802 | 0.882–0.918 / 0.903–0.947 | LDA higher on every seed |
| Stability between seeds (adjusted Rand index) | not measured here (E9) | 0.32 (0.28–0.39) | LDA unstable |
| Scarce topics, all passing Zhang et al.'s SDD | 38 of 38 | 38–44, all passing | the same behaviour |

**Journal version.** BERTopic's topics are more coherent but repeat more words across topics; LDA is unstable
across seeds. Under Zhang et al.'s SDD, every small LDA topic passes as well, so "every small topic passes" is a
property of the measure and topic size, not of BERTopic. Caveat: part of BERTopic's coherence comes from
place-bound topics (E8), whose words co-occur because they name the same place. LDA was run as pre-registered,
without tuning; a tuned run would be an exploratory check, labelled as such.

## 4b. Tiers on later data (E7)

**Evidence.** The snapshot's tier rules applied to the data at commit `78cdeab` (reviews collected on 5–6 Dec
added; 62 data files changed): all 115 tiered places keep their tier (κ = 1.0) and no place newly reaches a tier.
Our review count changed for 96 places; the Google review count, which drives most tiers, changed for none.

**Journal version.** Reported as stable over two days of new reviews, and as a weak test: the new reviews came
from places already listed and did not change the Google counts. It does not test whether new places are
found; that needs a later collection that reaches new places, then H1.

## 5. Settings the draft does not state

| Setting | Effect | Journal version |
|---|---|---|
| Topic count capped at 40 (non-Bangla) and 20 (Bangla) | sets how many topics exist, so how many can be scarce | stated; E9 tests caps of 20, 40, 60 and none (pending) |
| 4,864 of 14,841 reviews (32.8%) were outliers moved to their nearest topic | inflates large topics | stated; E8 (b) shows the place finding holds without them |
| The corpus-size test used a different configuration from Track A | the stability it reports is not Track A's | stated; E9 repeats it with Track A's configuration (pending) |

## 6. Wording corrected (from the number check; full list in `TRACEABILITY_MATRIX.md`)

* Entity resolution: B-cubed 0.966 is on 29 spellings in 22 groups, 6 of them with more than one spelling (the
  draft says "29 groups").
* Precision and recall of the preference links: also reported counting the 11 sampled secondary links the
  pipeline does make (P 0.688, R 0.500, F1 0.579, next to the draft's 0.875 / 0.318 / 0.467).
* District portals: 63 portals with a list and 1 without (the draft says all 64).
* Personal data: the journal's data statement says exactly what is stored and what is shared.

## 7. Confirmed, no change

* 86 of the draft's numbers reproduce exactly from the frozen snapshot; 0 differ.
* The person who labelled the tiers did not see the system's tiers (F6, confirmed on 6 Dec 2026).
* The tier cut-offs were committed before the person's labels (git order).

## 8. Still open

E9 (topic cap and the corrected size test, on GitHub Actions; design details fixed in the plan's change log
before it runs), the human checks H1–H5 (annotators needed), and the paid steps (each needs the maintainer's
approval and a cost estimate).
