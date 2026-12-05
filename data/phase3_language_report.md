# Phase 3 — Language pipeline

Four-way label (BUILD_PLAN 4.1) on the reviewer's own text where Phase 2
kept it, plus section 4.2 normalisation and a phonetic matching key.

- Reviews: **15172**
- Bangla / Banglish / mixed: **31.1%** (section 3 targets at least 20% of the collected corpus)
- Labelled from the reviewer's original text: 96.5%

## By label

| label | reviews |
| --- | --- |
| (none) | 3 |
| bn | 4310 |
| bn-latn | 127 |
| en | 10425 |
| mixed | 276 |
| other | 31 |

## How each label was reached

| method | reviews |
| --- | --- |
| heuristic | 142 |
| lid | 8818 |
| no-letters | 3 |
| script | 4310 |
| script-mix | 261 |
| short-text | 1638 |

## Notes

- no trained Banglish classifier; using the lexicon heuristic (train it with scripts/banglish_classifier.py --train)
- fastText lid.176 not present; using langdetect for Latin-script languages
