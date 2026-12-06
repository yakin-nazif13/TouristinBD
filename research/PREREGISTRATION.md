# Pre-registration of experiments E3–E9

Written and committed on 6 December 2026, **before** any of these experiments was run. The commit that adds
this file is the evidence of that order: its time on GitHub is earlier than the commit of any E3–E9 result.
Later changes to this plan are listed at the end, each with its reason and date, and none of them may follow
from a result.

## Why

The professor-review draft of 4 Dec 2026 says Zhang et al.'s topic-level long-tail rule "finds nothing" in this
data (0 long-tail topics). E1 showed that this depends on the SDD definition: with the draft's SDD (label
embeddings, maximum similarity to an abundant topic) 0 of 38 small topics pass; with Zhang et al.'s SDD (mean
c-TF-IDF dissimilarity to all other topics) 38 of 38 pass. Neither number says what the small topics **are**.
These experiments ask that, and test whether the draft's place-level framing (Track B) is the right
conclusion or should be withdrawn.

## Data

All experiments read the frozen snapshot (`git show paper-ieee-2026-12-04:<path>`; 58 topics, 14,841 reviews in
the topic model, 26 person-labelled places for the tiers) unless stated otherwise. E7 also reads data
collected after the freeze and names the commit it read. No experiment writes to `data/`.

Random seeds: 20261206 for every random draw; every result file records the seed and the snapshot.

Analysis code: the scripts for E3 (`sdd_size_null.py`), E5 (`lda_baseline.py`), E6 (`popularity_baselines.py`)
and E8 (`place_concentration.py`) in `research/experiments/` are committed together with this plan, before any
of them was run. A later change to one of them is its own commit, with the reason (a crash, a bug, a plan
change listed below). E7 and E9 are written later, from this plan.

## E3. Is semantic difference just smallness? (Track A, free)

For each SDD definition that can be computed without a language model (c-TF-IDF, mean to all others; c-TF-IDF,
mean to others of the same language group):

* **E3a, size dependence.** Spearman's ρ between log(topic size) and SDD over the 58 topics, with a 95%
  bootstrap interval (5,000 resamples of topics).
* **E3b, size-matched null.** For every scarce topic t (size n_t): 200 pseudo-topics of n_t reviews each,
  replacing t in the c-TF-IDF computation; SDD computed the same way.
  * N1: reviews drawn at random from all topic-model reviews of the same language group.
  * N2: reviews drawn at random from the largest topic of the same language group, which by construction are
    not a distinct interest.
* Reported: the share of null pseudo-topics with SDD > 0.6 at each size; for each real scarce topic, its
  empirical percentile in its N1 null; the number of scarce topics above the 95th percentile of their N1 null
  ("distinct beyond size").
* **Decision rule.** If at least half of the N1 or N2 pseudo-topics of a given size exceed 0.6, the c-TF-IDF
  SDD cannot separate a niche interest from a small random sample at that size, and "38 of 38 long-tail"
  is not reported as evidence of niche interests. The size-adjusted count (topics above their null's 95th
  percentile) is reported instead, whatever it is.

## E8. Are the small topics single places? (Track A against Track B, free)

Each review in the topic model belongs to one place (`place_name`: the place it was collected for). For each
topic: the share of its reviews from its single most frequent place (top-1 share), the number of places, and
the normalised entropy of its place distribution.

* **Hypothesis H8.** Scarce topics have a higher top-1 share than abundant topics. One-sided Mann–Whitney U,
  with the rank-biserial effect size and the medians; α = 0.05.
* A topic is "single-place" if its top-1 share is at least 0.5. Reported: how many of the 38 scarce topics and
  of the 20 abundant topics are single-place, with Wilson intervals.
* Sensitivity: (a) Google Maps reviews only, leaving out the 238 Booking.com reviews, which are collected from
  hotel pages and filed under a nearby listed place; (b) only reviews the clustering placed in a topic, leaving out the 4,864
  outliers that were moved to their nearest topic afterwards. (The plan first said "YouTube comments left
  out"; before anything was run, a check of the snapshot's sources showed the topic model contains no YouTube
  comments: they were added after the fit, as 677 incremental assignments.)
* **Size-matched null** (for the same reason as E3: a small random sample has a higher top-1 share by chance).
  For each topic, 200 random samples of n_t reviews from the topic model's reviews of the same language group;
  a topic is called **place-bound** only if it is single-place **and** its top-1 share is above the 95th
  percentile of its null.
* **Decision rule.** If H8 holds and most (more than half) of the scarce topics are place-bound, the journal
  version describes the small topics as mostly place-bound and uses this as the motivation for place-level
  discovery. Otherwise that framing is dropped, and the counts are reported as they are.

## E5. LDA baseline (Track A, free)

LDA (scikit-learn, online variational Bayes, `random_state` 0–4) fitted separately to the two language groups,
with k = 39 (non-Bangla) and k = 19 (Bangla) to match the draft's 58 topics, on the same reviews and the same
token pattern as E1.

* Measures for LDA and for the draft's BERTopic topics: NPMI coherence (top 10 words, document co-occurrence in
  the same corpus), topic diversity (share of unique words among the top 25 of every topic), size distribution,
  long-tail counts under both scarcity cut-offs and both c-TF-IDF SDDs, and the E3 size-adjusted count.
* Stability across the five LDA seeds: mean pairwise adjusted Rand index of the review partitions.
* Vocabulary, fixed beforehand: the draft's BERTopic vectorizer settings (`TOKEN_PATTERN` and its English plus
  Bangla stop-word list, `scripts/topic_embedding.py` in the snapshot), unigrams, words in at least 2 reviews.
  The BERTopic topics' top words are recomputed with c-TF-IDF from the same matrix, so both models are scored
  on the same words (the draft's own topic words include two-word phrases). LDA: `learning_method="online"`,
  `max_iter=20`, scikit-learn's default priors; each review belongs to its most probable topic, and a topic
  that no review falls in is reported and left out of the counts.
* No model is called better unless the difference holds for every seed.

## E6. Popularity baselines for the tiers (Track B, free)

On the same 26 places, with the same person labels and documented hand matches as the draft:

* B1: Google review count alone, with the draft's own cut-offs (popular at 1,000 or more; hidden gem at 100 or
  fewer; lesser-known otherwise).
* B2: Google review count alone, with the class counts the system produced (the same number of gems and of
  popular places among the 26), so the class balance cannot explain a difference.
* B3: the number of reviews in our own data alone, with the same class counts.
* A place with no Google review count counts as 0 reviews in B1 and B2 (it is not on Google Maps, or barely);
  sensitivity: in B1, such a place is lesser-known instead. In B2 and B3, ties are broken by place name, so
  the result does not depend on the order of the file.
* Measures: Cohen's κ, accuracy, gem precision and recall; 95% bootstrap intervals (5,000 resamples of places);
  paired bootstrap of the κ difference between the system and each baseline.
* With 26 places the intervals will be wide; a difference whose interval includes 0 is reported as "no
  detectable difference", not as a win.

## E7. Temporal hold-out (Track B, free)

The tier rules and code of the snapshot, applied to the places as they stand after reviews collected after the
freeze (5–6 Dec 2026) were added:

* For places in both: the share whose tier is unchanged, and κ between snapshot and later tiers.
* Places that newly reach a tier: listed for the blind annotation in H1; no accuracy is claimed for them until
  people have labelled them.

## E9. The topic cap (Track A, GitHub Actions, free)

The code caps topics at 40 (non-Bangla) and 20 (Bangla) (`scripts/corpus_scaling.py`), which the draft does not
say. BERTopic is refitted with the draft's settings and caps of 20, 40, 60 and none, three seeds each, on the
snapshot's reviews (multilingual-e5-base embeddings recomputed on the runner).

* Measures: number of topics, outlier share, adjusted Rand index against the draft's partition and between seeds,
  long-tail counts under the c-TF-IDF SDDs and the review-centroid SDDs, and the E3 size-adjusted count.
* The draft's SDD needs Gemini topic names. It is computed only if the maintainer approves the cost; otherwise
  the result is reported without it, and the top c-TF-IDF words are used as a named stand-in, never as the
  draft's measure.
* The corrected size test repeats the draft's four subset sizes with Track A's own configuration (two language
  groups, the caps above).

## Human validation (people needed; materials in `research/annotation/`)

| ID | Task | Items | Agreement reported |
|---|---|---|---|
| H1 | Tier of each place, blind (no system tier) | the draft's 44 places, plus E7's new places | Krippendorff's α (nominal), with a bootstrap interval |
| H2 | Is the place real, and where is it? Blind | the draft's 34 places | α, Wilson intervals for "real" |
| H3 | Same place or not? | 150–200 spelling pairs: all multi-spelling groups plus pairs near the 0.72 cut-off | α; B-cubed against the majority |
| H4 | Spans of all five kinds (PLACE, FOOD, ACTIVITY, ACCESS, TIP) | at least 150 reviews, the same ones for every annotator | token κ, span F1 between annotators |
| H5 | Is each small topic a distinct interest, a single place, or noise? | the 38 scarce topics and 15 abundant controls; top words and 6 reviews each, no labels or sizes | α; each SDD definition scored against the majority (AUC) |

The draft's annotator labels are kept as they are; new annotators label without seeing them or the system's
output. No AI output is ever used as a human label.

## Paid steps (each needs the maintainer's approval and a cost estimate first)

LLM-only baselines (Gemini asked directly for preferences and for hidden places), Gemini names for E9's topics,
and Gemini on the rest of the gold set. None of them is run under this plan without that approval.

## Changes to this plan

**6 Dec 2026, before E9 was written or run: details the plan left open.**

* Caps: the non-Bangla group gets the cap c (20, 40, 60, none) and the Bangla group c / 2 (10, 20, 30, none),
  keeping the draft's 2 : 1 ratio (40 and 20). "None" means BERTopic does not reduce the topics at all.
* Seeds: UMAP seeds 42 (the draft's), 43 and 44.
* Data: the snapshot's 14,841 topic-model reviews (`topic_assignment` cluster or reassigned), split by
  `detected_language` as the draft's script does, with the draft's own code for embeddings, clustering and
  outlier reassignment (read from the snapshot), so only the cap and the seed change.
* The library versions behind the draft are not recorded (`requirements.txt` does not pin them), so a refit
  with the draft's settings need not reproduce its partition. E9 records the versions it ran with and reports
  the adjusted Rand index against the draft's partition instead of assuming equality.
* Size test: the draft's four sizes, its stratified sampling and its preference mapping (MiniLM against the
  fixed taxonomy, no LLM), but Track A's configuration (two language groups, caps 40 and 20).

**6 Dec 2026, before any annotation was handed out or collected: how H2 and H3 are scored.**

* H3 is a sample of pairs, not a full clustering, so B-cubed is computed on the judged pairs only: their
  spellings are grouped once by the system's merges and once by the majority's "same", using the same pairs
  for both. Precision, recall and F1 over the judged pairs are reported next to it, and so are the three kinds
  of pair separately (one per multi-spelling entity, near misses, near merges).
* H2's districts: an answer matches ours when it names the same district in an old or new official spelling
  (Chittagong and Chattogram, for example); every other answer is listed for a person to check.
* With alpha, every task also reports the share of answer pairs that agree, since alpha is low when nearly all
  answers are the same.
* Added as exploratory, outside the plan: E8's automatic "bound to one place" flag against H5's "single".
