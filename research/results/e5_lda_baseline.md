# E5: LDA baseline against the draft's BERTopic topics (paper snapshot, pre-registered)

Snapshot `paper-ieee-2026-12-04`; LDA seeds [0, 1, 2, 3, 4]; vocabulary: the draft's token pattern and stop words, unigrams, min_df 2.

## Coherence and diversity (per language group)

| Group | Model | NPMI (top 10) | Diversity (top 25) | Empty topics |
|---|---|---:|---:|---:|
| bangla (k=19, 4,436 reviews) | BERTopic (draft) | 0.2869 | 0.802 | 0 |
| | LDA seed 0 | 0.0357 | 0.947 | 0 |
| | LDA seed 1 | 0.1491 | 0.903 | 0 |
| | LDA seed 2 | 0.0247 | 0.907 | 0 |
| | LDA seed 3 | -0.0039 | 0.922 | 0 |
| | LDA seed 4 | -0.0014 | 0.937 | 0 |
| | **verdict** | BERTopic higher on every seed | LDA higher on every seed | |
| other (k=39, 10,405 reviews) | BERTopic (draft) | 0.3283 | 0.619 | 0 |
| | LDA seed 0 | -0.0822 | 0.882 | 0 |
| | LDA seed 1 | -0.1125 | 0.905 | 0 |
| | LDA seed 2 | -0.1102 | 0.895 | 0 |
| | LDA seed 3 | -0.1259 | 0.918 | 0 |
| | LDA seed 4 | -0.1358 | 0.915 | 0 |
| | **verdict** | BERTopic higher on every seed | LDA higher on every seed | |

## Long tail (both groups together; SDD as E1; size-adjusted as E3)

| Partition | Topics | Sizes min / median / max | Cut | Scarce | Long-tail by rule (mean / same group) | Distinct beyond size (mean / same group) |
|---|---:|---|---|---:|---|---|
| BERTopic (draft) | 58 | 23 / 78 / 2607 | paper min(2%, 0.5/|T|) | 38 | 38 / 38 | 38 / 37 |
| BERTopic (draft) | 58 | 23 / 78 / 2607 | Zhang et al. 2% | 51 | 51 / 51 | 50 / 50 |
| LDA seed 0 | 58 | 2 / 38 / 2846 | paper min(2%, 0.5/|T|) | 41 | 41 / 41 | 39 / 41 |
| LDA seed 0 | 58 | 2 / 38 / 2846 | Zhang et al. 2% | 46 | 46 / 46 | 44 / 46 |
| LDA seed 1 | 58 | 6 / 38 / 2608 | paper min(2%, 0.5/|T|) | 41 | 41 / 41 | 35 / 40 |
| LDA seed 1 | 58 | 6 / 38 / 2608 | Zhang et al. 2% | 45 | 45 / 45 | 39 / 44 |
| LDA seed 2 | 58 | 2 / 44 / 3081 | paper min(2%, 0.5/|T|) | 38 | 38 / 38 | 32 / 37 |
| LDA seed 2 | 58 | 2 / 44 / 3081 | Zhang et al. 2% | 47 | 47 / 47 | 40 / 46 |
| LDA seed 3 | 58 | 2 / 37 / 4912 | paper min(2%, 0.5/|T|) | 44 | 44 / 44 | 36 / 39 |
| LDA seed 3 | 58 | 2 / 37 / 4912 | Zhang et al. 2% | 47 | 47 / 47 | 38 / 42 |
| LDA seed 4 | 58 | 4 / 32 / 2491 | paper min(2%, 0.5/|T|) | 43 | 43 / 43 | 39 / 42 |
| LDA seed 4 | 58 | 4 / 32 / 2491 | Zhang et al. 2% | 47 | 47 / 47 | 43 / 46 |

LDA stability: mean pairwise ARI 0.321 (range 0.276 to 0.387); ARI with the draft's partition: 0.241, 0.205, 0.250, 0.194, 0.157.
