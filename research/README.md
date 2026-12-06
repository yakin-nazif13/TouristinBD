# TouristinBD research artefact

This folder lets someone other than the original developers check the results of the IEEE-format draft of
4 December 2026, which went to the supervising professor for review and was not submitted to any venue ("TouristinBD: Finding Hidden Destinations in Bangla, Banglish and English Traveller
Reviews Where Topic-Level Long-Tail Mining Fails"), and keeps that experiment apart from the live website's data.

| File | What it is |
|---|---|
| [PUBLICATION_READINESS.md](PUBLICATION_READINESS.md) | The research audit: what reproduces, what does not, threats to validity, what a journal version needs |
| [TRACEABILITY_MATRIX.md](TRACEABILITY_MATRIX.md) | Every claim in the paper → code → data → evidence → status |
| [PAPER_SNAPSHOT.md](PAPER_SNAPSHOT.md) | Which commit and which data produced the paper, and what changed afterwards |
| `paper_snapshot_manifest.json` | SHA-256 and git blob id of the 61 files the paper's numbers come from |
| `verify_paper_numbers.py` | Recomputes the paper's numbers from the frozen snapshot with its own statistics code |
| `experiments/sdd_definitions.py` | E1: the long-tail rule under five definitions of the semantic difference degree |
| `experiments/tier_sensitivity.py` | E2: tiers and gem score under other cut-offs and weights |
| [VERSIONS.md](VERSIONS.md) | The draft, the experiments after it and the journal manuscript, kept apart |
| [PREREGISTRATION.md](PREREGISTRATION.md) | The plan for E3–E9 and H1–H5, pushed before any of them ran |
| `experiments/sdd_size_null.py` | E3: is a high semantic difference just a small topic? (size-matched nulls) |
| `experiments/lda_baseline.py` | E5: LDA against the draft's BERTopic topics |
| `experiments/popularity_baselines.py` | E6: the tiers against popularity alone |
| `experiments/temporal_holdout.py` | E7: the snapshot's tier rules on later data |
| `experiments/place_concentration.py` | E8: are the small topics single places? |
| `experiments/topic_cap.py` | E9: the topic cap and the corrected size test (needs torch: runs on GitHub Actions, `.github/workflows/research-e9.yml`) |
| [annotation/](annotation/README.md) | H1–H5: kits, guidelines and scoring for the human checks |
| [CHANGES_FROM_DRAFT.md](CHANGES_FROM_DRAFT.md) | Each finding that changes from the draft, with the experiment behind it |
| `results/` | The outputs of the scripts above (JSON and Markdown) |

## The frozen experiment

The paper's numbers come from commit `7aa9e6c` (4 Dec 2026, 21:35 Bangladesh time), tagged **`paper-ieee-2026-12-04`**.
The website has moved on since (15,466 reviews on 6 Dec, not 15,518); nothing here changes the snapshot. Every
script in this folder reads the snapshot through `git show paper-ieee-2026-12-04:<path>`, never the working
tree, so later pipeline runs cannot change their answers. If the tag is missing in a clone, the scripts fall
back to the commit id.

## Reproduce (about 5 minutes, no model, no API key, no GPU)

From the repository root, with the project's environment (`pip install -r requirements.txt`; torch is **not**
needed for anything in this folder):

```bash
git fetch --tags                                   # the snapshot tag
python research/verify_paper_numbers.py --tiers    # 86 checks, ~2 min (rebuilds the snapshot database)
python research/experiments/sdd_definitions.py     # E1, ~20 s
python research/experiments/tier_sensitivity.py    # E2, ~2 min
python research/experiments/sdd_size_null.py       # E3, ~3 min
python research/experiments/lda_baseline.py        # E5, ~9 min
python research/experiments/popularity_baselines.py  # E6, ~1 min (rebuilds the snapshot database)
python research/experiments/temporal_holdout.py    # E7, ~3 min (two database rebuilds; reads HEAD's data too)
python research/experiments/place_concentration.py # E8, < 1 min
python research/make_snapshot_manifest.py          # hashes of the snapshot's inputs and outputs
```

E9 needs torch, so it runs on GitHub Actions: **Actions → research-e9 → Run workflow** (about 40 minutes on
GitHub's free runners, no secrets). Download the `e9-results` artifact and copy its files into `research/results/`.
On a machine where torch loads: `python research/experiments/topic_cap.py embed --out e9_embeddings.npy`, then
`cap --cap 20` (also 40, 60 and 0 for none) and `size`, each with `--embeddings e9_embeddings.npy`, then `summarise`.

`verify_paper_numbers.py` exits with code 1 if any recomputed number disagrees with the paper. On 6 Dec 2026 it
reported **86 match, 0 differ, 7 findings** (the findings are methodological points, listed in
PUBLICATION_READINESS.md §3).

## What can and cannot be regenerated

| Stage | Regenerated here? | Why / how to regenerate |
|---|---|---|
| Corpus statistics, language mix (Table I) | Yes, recomputed | from `processed_reviews.csv` and `phase3_language_labels.csv` |
| Topic–preference similarity, long-tail rule, two-way check | Yes, recomputed from saved topic outputs | the saved outputs are the experiment's record |
| BERTopic topics themselves | **No** | needs torch; library versions were not recorded (see below). Rerun: `scripts/run_phase3_huggingface_bertopic.py`, seed 42 |
| Topic names and preference hierarchy (Gemini) | **No** | LLM output is not deterministic; the saved JSON (`stage1_topic_interpretations.json`, `topic_preferences.json`) is the record |
| Four-annotator human check (Table III) | Yes, recomputed from the raw labels | `data/human_labels/labels_*.csv` |
| Extraction, resolution, B-cubed, visibility, gem score | Yes, recomputed from saved outputs | rerun end to end with `scripts/run_pipeline.py` steps 15–18 (no torch) |
| Tiers (6 / 28 / 81) | Yes, **rebuilt** | the snapshot database is rebuilt with the snapshot's own code and rules |
| Tier agreement with a person (κ 0.479) | Yes, with three documented hand matches | see PUBLICATION_READINESS.md finding F5 |
| Discovery check, Banglish detector check, translation loss | Yes, recomputed | from the committed person labels and pairs |
| Gemini reading (Table V), student model | **No** (read from saved results) | LLM and GPU training; saved logs and `student_results.zip` are the record |

### Environment

`requirements.txt` is not pinned, and the topic model in the snapshot was last fitted on 25 Oct 2026 (commit
`a710338`) without recording library versions. The versions installed on the audit machine on 6 Dec 2026 were
bertopic 0.17.4, umap-learn 0.5.12, hdbscan 0.8.44, sentence-transformers 6.1.0, torch 2.14.1, scikit-learn
1.9.1, numpy 2.5.3, pandas 3.0.6, Python 3.14.7. These are **not** guaranteed to be the versions used for the
paper. A journal version should refit the topic model in a pinned environment and record it (PUBLICATION_READINESS.md §7).

Models named in the paper: `intfloat/multilingual-e5-base` (clustering), `paraphrase-multilingual-MiniLM-L12-v2`
(topic–preference matching and SDD), `gemini-3.5-flash` (topic naming at temperature 0.2, review reading),
`xlm-roberta-base` (student). Seeds: 42 for UMAP/BERTopic and the size test; 20261204 for the bootstrap
intervals.

## Data that cannot be published as is

The review texts are third-party content collected from Google Maps, YouTube and Booking.com through Apify and
the YouTube Data API. Their terms restrict redistribution (PUBLICATION_READINESS.md §9). Before releasing a
dataset publicly, get advice from the university; the safest release is the derived data (review ids, language
labels, annotations, mention offsets, entity tables) without the review text.
