# Phase 3 — Language pipeline

Four-way label (BUILD_PLAN 4.1) on the reviewer's own text where Phase 2
kept it, plus section 4.2 normalisation and a phonetic matching key.

- Reviews: **14947**
- Bangla / Banglish / mixed: **30.1%** (section 3 targets at least 20% of the collected corpus)
- Labelled from the reviewer's original text: 96.4%

## By label

| label | reviews |
| --- | --- |
| (none) | 3 |
| bn | 4126 |
| bn-latn | 104 |
| en | 10411 |
| mixed | 275 |
| other | 28 |

## How each label was reached

| method | reviews |
| --- | --- |
| heuristic | 119 |
| lid | 8807 |
| no-letters | 3 |
| script | 4126 |
| script-mix | 260 |
| short-text | 1632 |

## Notes

- no trained Banglish classifier; using the lexicon heuristic (train it with scripts/banglish_classifier.py --train)
- fastText lid.176 not present; using langdetect for Latin-script languages
