# Phase 3 — Language pipeline

Four-way label (BUILD_PLAN 4.1) on the reviewer's own text where Phase 2
kept it, plus section 4.2 normalisation and a phonetic matching key.

- Reviews: **15466**
- Bangla / Banglish / mixed: **31.0%** (section 3 targets at least 20% of the collected corpus)
- Labelled from the reviewer's original text: 96.5%

## By label

| label | reviews |
| --- | --- |
| (none) | 4 |
| bn | 4384 |
| bn-latn | 129 |
| en | 10633 |
| mixed | 280 |
| other | 36 |

## How each label was reached

| method | reviews |
| --- | --- |
| heuristic | 144 |
| lid | 8937 |
| no-letters | 4 |
| script | 4384 |
| script-mix | 265 |
| short-text | 1732 |

## Notes

- no trained Banglish classifier; using the lexicon heuristic (train it with scripts/banglish_classifier.py --train)
- fastText lid.176 not present; using langdetect for Latin-script languages
