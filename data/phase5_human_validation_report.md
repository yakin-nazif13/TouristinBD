# Phase 5 — human validation report

Generated: 2026-12-04T12:46:09Z

- Annotators: farhan, rifat, unaiza, yakin (4)
- Pairs labelled by everyone: 50 / 50
- **Fleiss' kappa: 0.327** (fair)
- Mean pairwise Cohen's kappa: 0.335 (fair)
- Ties (no majority, excluded below): 10 — T10-P12, T13-P11, T1-P02, T30-P12, T5-P01, T30-P13, T42-P14, T56-P10, T20-P04, T34-P11

## Pairwise Cohen's kappa

| Annotators | kappa | Interpretation | Raw agreement | n |
|---|---|---|---|---|
| farhan / rifat | 0.010 | slight | 0.500 | 50 |
| farhan / unaiza | 0.307 | fair | 0.640 | 50 |
| farhan / yakin | 0.256 | fair | 0.660 | 50 |
| rifat / unaiza | 0.557 | moderate | 0.780 | 50 |
| rifat / yakin | 0.448 | moderate | 0.720 | 50 |
| unaiza / yakin | 0.433 | moderate | 0.700 | 50 |

## Pipeline mapping vs. human consensus

`expected_relation = 1` means the pipeline maps the topic to the preference.

- Precision: **0.875**  Recall: **0.318**  F1: 0.467  Accuracy: 0.600  (n = 40)
- Confusion: TP 7, FP 1, FN 15, TN 17

| Pair type | Pipeline expects | Decided pairs | Humans said yes | Yes rate |
|---|---|---|---|---|
| hard_negative | 0 | 13 | 8 | 0.62 |
| mapped_positive | 1 | 8 | 7 | 0.88 |
| random_negative | 0 | 11 | 1 | 0.09 |
| second_best_challenger | 0 | 8 | 6 | 0.75 |

## Per annotator

| Annotator | Labelled | Yes rate | Pipeline precision | Pipeline recall |
|---|---|---|---|---|
| farhan | 50 | 0.62 | 0.700 | 0.226 |
| rifat | 50 | 0.48 | 0.700 | 0.292 |
| unaiza | 50 | 0.42 | 0.700 | 0.333 |
| yakin | 50 | 0.68 | 0.900 | 0.265 |

## Pairs with any disagreement (discuss only after all labels are in)

| Pair | Type | Yes | No |
|---|---|---|---|
| T4-P12 | hard_negative | 1 | 3 |
| T6-P12 | hard_negative | 3 | 1 |
| T7-P11 | hard_negative | 3 | 1 |
| T7-P14 | hard_negative | 3 | 1 |
| T7-P01 | hard_negative | 1 | 3 |
| T10-P12 | hard_negative | 2 | 2 |
| T13-P11 | hard_negative | 2 | 2 |
| T35-P08 | hard_negative | 3 | 1 |
| T45-P01 | hard_negative | 1 | 3 |
| T47-P12 | hard_negative | 3 | 1 |
| T1-P02 | mapped_positive | 2 | 2 |
| T2-P02 | mapped_positive | 3 | 1 |
| T15-P01 | mapped_positive | 3 | 1 |
| T30-P12 | mapped_positive | 2 | 2 |
| T5-P01 | random_negative | 2 | 2 |
| T5-P11 | random_negative | 1 | 3 |
| T11-P18 | random_negative | 1 | 3 |
| T25-P09 | random_negative | 1 | 3 |
| T30-P13 | random_negative | 2 | 2 |
| T37-P15 | random_negative | 1 | 3 |
| T41-P15 | random_negative | 1 | 3 |
| T42-P14 | random_negative | 2 | 2 |
| T44-P05 | random_negative | 1 | 3 |
| T44-P10 | random_negative | 1 | 3 |
| T49-P12 | random_negative | 1 | 3 |
| T56-P10 | random_negative | 2 | 2 |
| T2-P03 | second_best_challenger | 3 | 1 |
| T15-P02 | second_best_challenger | 3 | 1 |
| T20-P04 | second_best_challenger | 2 | 2 |
| T34-P11 | second_best_challenger | 2 | 2 |
