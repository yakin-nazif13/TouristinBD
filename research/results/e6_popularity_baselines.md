# E6: do the tiers beat popularity alone? (paper snapshot, pre-registered)

Snapshot `paper-ieee-2026-12-04`; the draft's 26 places and person labels; 5,000 bootstrap resamples; seed 20261206. B2 and B3 name 6 gems and 15 popular places, as the system does. 8 of the 26 have no Google count.

| Method | Agree | Cohen's kappa (95% CI) | Gem precision | Gem recall | Predicted gem / lesser-known / popular |
|---|---|---|---:|---:|---|
| system (draft's tiers) | 18/26 | 0.479 (0.14 to 0.74) | 1.00 | 0.86 | 6 / 5 / 15 |
| B1 Google count, draft cut-offs | 15/26 | 0.344 (0.05 to 0.63) | 0.60 | 0.86 | 10 / 6 / 10 |
| B1' as B1, no Google count = lesser-known | 11/26 | 0.137 (-0.14 to 0.39) | 1.00 | 0.29 | 2 / 14 / 10 |
| B2 Google count, system's class counts | 12/26 | 0.088 (-0.18 to 0.36) | 0.50 | 0.43 | 6 / 5 / 15 |
| B3 our review count, system's class counts | 14/26 | 0.218 (-0.07 to 0.49) | 0.67 | 0.57 | 6 / 5 / 15 |

Paired bootstrap, system kappa minus baseline kappa:

| Baseline | Difference | 95% CI | Verdict |
|---|---:|---|---|
| B1 Google count, draft cut-offs | +0.135 | -0.10 to +0.36 | no detectable difference |
| B1' as B1, no Google count = lesser-known | +0.342 | +0.06 to +0.59 | system better |
| B2 Google count, system's class counts | +0.391 | +0.07 to +0.69 | system better |
| B3 our review count, system's class counts | +0.261 | -0.04 to +0.55 | no detectable difference |
