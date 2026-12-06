# E2: sensitivity of the tiers and the gem score (paper snapshot)

Not a search for better cut-offs: the person's labels are the paper's test labels.

Baseline (paper rules): {'gem': 6, 'lesser_known': 28, 'popular': 81}, agreement 18/26, kappa 0.479, gem precision 1.0 recall 0.86.

## One cut-off at a time

| Setting changed | Gems / lesser / popular | Scored | Agree | kappa | Gem P / R | Lesser P / R | Popular P / R |
|---|---|---:|---:|---:|---|---|---|
| popular.google_reviews_at_least = 500 | 6 / 21 / 88 | 26 | 18 | 0.454 | 1.0 / 0.86 | 0.0 / 0.0 | 0.71 / 0.86 |
| popular.google_reviews_at_least = 2000 | 6 / 35 / 74 | 26 | 18 | 0.479 | 1.0 / 0.86 | 0.2 / 0.2 | 0.73 / 0.79 |
| popular.google_reviews_at_least = 5000 | 6 / 45 / 64 | 26 | 19 | 0.554 | 1.0 / 0.86 | 0.33 / 0.4 | 0.79 / 0.79 |
| popular.official_list_and_traveller_reviews_at_least = 10 | 6 / 28 / 81 | 26 | 18 | 0.479 | 1.0 / 0.86 | 0.2 / 0.2 | 0.73 / 0.79 |
| popular.official_list_and_traveller_reviews_at_least = 50 | 6 / 30 / 79 | 26 | 16 | 0.376 | 1.0 / 0.86 | 0.14 / 0.2 | 0.69 / 0.64 |
| gem.google_reviews_at_most = 50 | 4 / 30 / 81 | 26 | 16 | 0.355 | 1.0 / 0.57 | 0.14 / 0.2 | 0.73 / 0.79 |
| gem.google_reviews_at_most = 200 | 6 / 28 / 81 | 26 | 18 | 0.479 | 1.0 / 0.86 | 0.2 / 0.2 | 0.73 / 0.79 |
| gem.google_reviews_at_most = 300 | 6 / 28 / 81 | 26 | 18 | 0.479 | 1.0 / 0.86 | 0.2 / 0.2 | 0.73 / 0.79 |
| gem.traveller_reviews_at_least = 1 | 6 / 28 / 81 | 26 | 18 | 0.479 | 1.0 / 0.86 | 0.2 / 0.2 | 0.73 / 0.79 |
| gem.traveller_reviews_at_least = 3 | 6 / 28 / 81 | 26 | 18 | 0.479 | 1.0 / 0.86 | 0.2 / 0.2 | 0.73 / 0.79 |

## Full grid (144 settings)

kappa ranges 0.226 to 0.554 (median 0.4525); the number of gems ranges 4 to 6; gem precision is 1.0 in 100% of settings (lowest 1.0).

## Gem score weights

Rescoring from the stored terms reproduces the published scores (max error 5.5e-05).

| Left out | Top-5 overlap | Top-10 overlap | Kendall tau | New top 5 |
|---|---:|---:|---:|---|
| without mentions | 3 | 6 | 0.47 | Gangamati, Fatrar Chor, Sada Matir Pahar, Sardar Bari, Shashi Lodge |
| without hidden | 2 | 4 | 0.656 | Ahsan Manzil, Gangamati, Sardar Bari, Sundarbans, Sonargaon |
| without distinct | 5 | 10 | 0.936 | Gangamati, Sardar Bari, Pashur, Birisiri, Fatrar Chor |
| without sentiment | 5 | 10 | 0.92 | Gangamati, Sardar Bari, Pashur, Birisiri, Fatrar Chor |
| without recency | 4 | 9 | 0.862 | Gangamati, Birisiri, Sardar Bari, Pashur, Nilgiri |

1,000 random re-weightings around the declared weights: top-5 identical in 42%, mean top-5 overlap 4.31, mean top-10 overlap 8.57, median Kendall tau 0.856 (5th percentile 0.713); Gangamati ranks first in 100%.
