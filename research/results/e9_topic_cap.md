# E9: the topic cap and the corrected size test (paper snapshot, pre-registered)

Snapshot `paper-ieee-2026-12-04`; UMAP seeds [42, 43, 44]; libraries: {'bertopic': '0.17.4', 'umap-learn': '0.6.0', 'hdbscan': '0.8.44', 'sentence-transformers': '6.3.0', 'torch': '2.15.0+cpu', 'scikit-learn': '1.9.1', 'numpy': '2.5.5', 'scipy': '1.18.1', 'pandas': '3.1.2', 'python': '3.12.16'}.

## Caps (non-Bangla / Bangla)

| Caps | Seed | Topics (non-Bangla + Bangla) | Outlier share (non-Bangla / Bangla) | ARI with the draft | Cut | Scarce | Long-tail by rule: c-TF-IDF mean / same group / centroid mean / centroid max-to-abundant | Distinct beyond size (c-TF-IDF mean / same group) | Single-place scarce (exploratory) |
|---|---:|---|---|---:|---|---:|---|---|---:|
| 20 / 10 | 42 | 19 + 9 | 0.33 / 0.34 | 0.597 | paper min(2%, 0.5/|T|) | 18 | 18 / 17 / 0 / 0 | 18 / 18 | 13 |
| 20 / 10 | 42 | 19 + 9 | 0.33 / 0.34 | 0.597 | Zhang et al. 2% | 19 | 19 / 17 / 0 / 0 | 19 / 19 | 13 |
| 20 / 10 | 43 | 19 + 9 | 0.33 / 0.33 | 0.602 | paper min(2%, 0.5/|T|) | 19 | 19 / 18 / 0 / 0 | 19 / 19 | 12 |
| 20 / 10 | 43 | 19 + 9 | 0.33 / 0.33 | 0.602 | Zhang et al. 2% | 19 | 19 / 18 / 0 / 0 | 19 / 19 | 12 |
| 20 / 10 | 44 | 19 + 9 | 0.12 / 0.30 | 0.300 | paper min(2%, 0.5/|T|) | 20 | 20 / 17 / 0 / 0 | 20 / 20 | 11 |
| 20 / 10 | 44 | 19 + 9 | 0.12 / 0.30 | 0.300 | Zhang et al. 2% | 21 | 21 / 18 / 0 / 0 | 21 / 21 | 11 |
| 20 / 10 | between seeds | ARI 0.924, 0.465, 0.474 | | | | | | | |
| 40 / 20 | 42 | 39 + 19 | 0.33 / 0.34 | 0.708 | paper min(2%, 0.5/|T|) | 41 | 41 / 41 / 0 / 0 | 41 / 41 | 36 |
| 40 / 20 | 42 | 39 + 19 | 0.33 / 0.34 | 0.708 | Zhang et al. 2% | 52 | 52 / 52 / 0 / 0 | 51 / 52 | 37 |
| 40 / 20 | 43 | 39 + 19 | 0.33 / 0.33 | 0.733 | paper min(2%, 0.5/|T|) | 39 | 39 / 39 / 0 / 0 | 39 / 39 | 36 |
| 40 / 20 | 43 | 39 + 19 | 0.33 / 0.33 | 0.733 | Zhang et al. 2% | 49 | 49 / 49 / 0 / 0 | 48 / 49 | 37 |
| 40 / 20 | 44 | 39 + 19 | 0.12 / 0.30 | 0.571 | paper min(2%, 0.5/|T|) | 43 | 43 / 43 / 0 / 0 | 43 / 43 | 36 |
| 40 / 20 | 44 | 39 + 19 | 0.12 / 0.30 | 0.571 | Zhang et al. 2% | 52 | 52 / 52 / 0 / 0 | 51 / 52 | 37 |
| 40 / 20 | between seeds | ARI 0.790, 0.703, 0.580 | | | | | | | |
| 60 / 30 | 42 | 59 + 29 | 0.32 / 0.36 | 0.518 | paper min(2%, 0.5/|T|) | 48 | 48 / 48 / 0 / 0 | 48 / 48 | 43 |
| 60 / 30 | 42 | 59 + 29 | 0.32 / 0.36 | 0.518 | Zhang et al. 2% | 76 | 76 / 76 / 0 / 0 | 76 / 76 | 48 |
| 60 / 30 | 43 | 59 + 29 | 0.34 / 0.35 | 0.585 | paper min(2%, 0.5/|T|) | 50 | 50 / 50 / 0 / 0 | 49 / 50 | 45 |
| 60 / 30 | 43 | 59 + 29 | 0.34 / 0.35 | 0.585 | Zhang et al. 2% | 81 | 81 / 81 / 0 / 0 | 78 / 81 | 49 |
| 60 / 30 | 44 | 59 + 29 | 0.32 / 0.31 | 0.612 | paper min(2%, 0.5/|T|) | 48 | 48 / 48 / 0 / 0 | 48 / 48 | 45 |
| 60 / 30 | 44 | 59 + 29 | 0.32 / 0.31 | 0.612 | Zhang et al. 2% | 77 | 77 / 77 / 0 / 0 | 75 / 77 | 51 |
| 60 / 30 | between seeds | ARI 0.681, 0.719, 0.637 | | | | | | | |
| none / none | 42 | 63 + 62 | 0.32 / 0.31 | 0.292 | paper min(2%, 0.5/|T|) | 50 | 50 / 50 / 0 / 0 | 48 / 49 | 46 |
| none / none | 42 | 63 + 62 | 0.32 / 0.31 | 0.292 | Zhang et al. 2% | 115 | 115 / 115 / 0 / 0 | 111 / 114 | 73 |
| none / none | 43 | 65 + 66 | 0.33 / 0.33 | 0.272 | paper min(2%, 0.5/|T|) | 50 | 50 / 50 / 0 / 0 | 47 / 49 | 44 |
| none / none | 43 | 65 + 66 | 0.33 / 0.33 | 0.272 | Zhang et al. 2% | 122 | 122 / 122 / 0 / 0 | 117 / 121 | 75 |
| none / none | 44 | 63 + 67 | 0.34 / 0.34 | 0.292 | paper min(2%, 0.5/|T|) | 49 | 49 / 49 / 0 / 0 | 47 / 48 | 44 |
| none / none | 44 | 63 + 67 | 0.34 / 0.34 | 0.292 | Zhang et al. 2% | 122 | 122 / 122 / 0 / 0 | 118 / 120 | 74 |
| none / none | between seeds | ARI 0.770, 0.762, 0.800 | | | | | | | |

## Corrected size test (Track A's configuration: two groups, caps 40 / 20)

Stable when the Jaccard similarity of linked preferences between consecutive sizes reaches 0.95.

| Seed | n = 4,155 | n = 6,827 | n = 10,982 | n = 14,841 | Stable from |
|---|---|---|---|---|---|
| 42 | 39+19 topics, 16 prefs, J 1.0 | 39+19 topics, 19 prefs, J 0.75 | 39+19 topics, 19 prefs, J 0.9 | 39+19 topics, 19 prefs, J 0.9 | never |
| 43 | 39+19 topics, 20 prefs, J 1.0 | 39+19 topics, 20 prefs, J 1.0 | 39+19 topics, 18 prefs, J 0.9 | 39+19 topics, 20 prefs, J 0.9 | 6827 |
| 44 | 39+19 topics, 18 prefs, J 1.0 | 39+19 topics, 18 prefs, J 0.8947 | 39+19 topics, 19 prefs, J 0.85 | 39+19 topics, 20 prefs, J 0.95 | 14841 |
