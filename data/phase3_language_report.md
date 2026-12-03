# Phase 3 — Language pipeline

Four-way label (BUILD_PLAN 4.1) on the reviewer's own text where Phase 2
kept it, plus section 4.2 normalisation and a phonetic matching key.

- Reviews: **15518**
- Bangla / Banglish / mixed: **31.9%** (section 3 targets at least 20% of the collected corpus)
- Labelled from the reviewer's original text: 96.5%

## By label

| label | reviews |
| --- | --- |
| (none) | 3 |
| bn | 4521 |
| bn-latn | 148 |
| en | 10481 |
| mixed | 281 |
| other | 84 |

## How each label was reached

| method | reviews |
| --- | --- |
| heuristic | 163 |
| lid | 8890 |
| no-letters | 3 |
| script | 4521 |
| script-mix | 266 |
| short-text | 1675 |

## Notes

- no trained Banglish classifier; using the lexicon heuristic (train it with scripts/banglish_classifier.py --train)
- fastText lid.176 not present; using langdetect for Latin-script languages
