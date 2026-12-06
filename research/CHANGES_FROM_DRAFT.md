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

## 4c. The topic cap and the size test (E9)

**Draft.** It does not say that the code caps the topics at 40 (non-Bangla) and 20 (Bangla), and its corpus-size
test (39 topics at every size; Jaccard 0.944, 0.842, 0.944 between sizes) used a different configuration from
Track A.

**Evidence** (BERTopic refitted on GitHub Actions with the draft's settings and its 14,841 reviews, seeds 42, 43
and 44; ranges are over the seeds; run 47625529413, `research/results/e9_topic_cap.md`):

| Cap (non-Bangla / Bangla) | Topics | Scarce (draft's cut) | Pass Zhang et al.'s SDD | Pass a review-centroid SDD | More distinct than size explains | Mostly one place (exploratory) | ARI with the draft | ARI between seeds |
|---|---:|---:|---|---|---|---|---|---|
| 20 / 10 | 28 | 18–20 | all | none | all | 11–13 | 0.30–0.60 | 0.47–0.92 |
| 40 / 20 (the draft's) | 58 | 39–43 | all | none | all | 36 | 0.57–0.73 | 0.58–0.79 |
| 60 / 30 | 88 | 48–50 | all | none | all but one (one seed) | 43–45 | 0.52–0.61 | 0.64–0.72 |
| none | 125–131 (63–65 + 62–67) | 49–50 | all | none | 47–48 | 44–46 | 0.27–0.29 | 0.76–0.80 |

With the c-TF-IDF SDD computed within each language group, 17–18 of the 18–20 scarce topics pass at cap 20, and
all pass at the other caps. With Zhang et al.'s own 2% cut, more topics count as scarce (19–21, 49–52, 76–81 and
115–122 at the four caps): again every one passes Zhang et al.'s SDD and none a review-centroid SDD, 96–100%
are more distinct than their size explains, and 52–76% are mostly one place.

*Size test with Track A's configuration* (two language groups, caps 40 and 20; the draft's four sizes and its
preference mapping): 58 topics at every size and seed, so the count is again the cap; 16–20 of the 20
preferences covered; Jaccard between consecutive sizes 0.75–1.0. The draft's criterion (Jaccard at least 0.95)
is first met at 6,827 reviews with seed 43 (0.90 at the next two sizes), only at the full corpus with seed 44,
and never with seed 42. (Our sizes
are one review smaller than the draft's, 4,155 against 4,156 and so on: the draft's test read one review that
is not in the topic model.)

**Journal version.** The cap is stated, and it decides the number of topics: with a cap the fit always ends at
it, and the number of scarce topics rises with it; without one, BERTopic finds 125–131 topics, and the Bangla
group's 62–67 are three times its cap of 20. It does not decide the long-tail verdict: at every cap and seed,
every scarce topic passes Zhang et al.'s SDD and none passes a review-centroid SDD, so the verdict is set by
the SDD definition (E1), and the small topics stay mostly single places (E8). The topics themselves vary: the
refit with the draft's own settings agrees with the draft's partition only in part (ARI 0.71 with seed 42;
library versions differ from the draft's, which were not recorded), the seeds disagree with each other (ARI
0.47–0.92), and the same seed does not guarantee the same partition from one machine to another: the cap-60 and
uncapped jobs' clusterings differ from the cap-20 and cap-40 jobs' (different outlier shares for the same
seeds), with the same embeddings and library versions, and the cap cannot change which reviews are outliers. Topic-level results are
therefore reported over seeds, not from one fit. The size test's "39 topics each time" is the cap, and with
Track A's configuration the preference set does not settle consistently across seeds.

## 5. Settings the draft does not state

| Setting | Effect | Journal version |
|---|---|---|
| Topic count capped at 40 (non-Bangla) and 20 (Bangla) | sets how many topics exist, so how many can be scarce | stated; E9 (§4c): the cap sets the count, not the long-tail verdict |
| 4,864 of 14,841 reviews (32.8%) were outliers moved to their nearest topic | inflates large topics | stated; E8 (b) shows the place finding holds without them |
| The corpus-size test used a different configuration from Track A | the stability it reports is not Track A's | stated; E9 (§4c): with Track A's configuration the count is the cap and the preference set does not settle consistently |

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

The human checks H1–H5 (materials in `research/annotation/`; annotators needed; H4 also needs the span tool
extended), and the paid steps (each needs the maintainer's approval and a cost estimate).
