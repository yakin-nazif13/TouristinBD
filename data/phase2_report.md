# Phase 2 — preprocessing report

Generated: 2026-12-03T21:04:00Z

- Inputs: real_reviews_all_trimmed.csv, real_reviews_bangla_runs.csv, real_reviews_batch1.csv, real_reviews_booking_batch1.csv, real_reviews_visitor_20261123.csv, real_reviews_yt_20261203.csv
- Output: `data/processed_reviews.csv` — **15518 reviews** across 116 places (from 16786 raw rows)
- Dropped: 1099 too short, 169 duplicate text, 0 duplicate id
- By source: {'google_maps': 14603, 'youtube': 676, 'booking.com': 238, 'visitor': 1}
- By detected language: {'en': 10435, 'bn': 4057, 'bn-en-mixed': 866, 'id': 40, 'sl': 21, 'no': 14, 'sq': 14, 'et': 8, 'so': 8, 'af': 6, 'sv': 6, 'tr': 5, 'hr': 5, 'fi': 5, 'nl': 4, 'fr': 4, 'sk': 3, 'it': 3, 'sw': 3, 'de': 2, 'ko': 1, 'unknown': 1, 'ar': 1, 'ro': 1, 'es': 1, 'pt': 1, 'hu': 1, 'pl': 1, 'ca': 1}
- Original-language text kept for 14980 reviews; 318 of them were machine-translated by the platform

## Warnings

- 676 review(s) have no topic assignment yet. They will load with topic_id NULL — counted in ratings and totals, but contributing no preference evidence to recommendations or itineraries. Re-run Phase 3 (and then Phase 4) to cluster them.

## Notes

- loaded 11298 row(s) from real_reviews_all_trimmed.csv
- loaded 4269 row(s) from real_reviews_bangla_runs.csv
- loaded 300 row(s) from real_reviews_batch1.csv
- loaded 240 row(s) from real_reviews_booking_batch1.csv
- loaded 1 row(s) from real_reviews_visitor_20261123.csv
- loaded 678 row(s) from real_reviews_yt_20261203.csv
- place renamed to its final name: 'Kuakata Beach' -> 'Kuakata Sea Beach'
- place renamed to its final name: 'Sompur Mahavihar (Paharpur)' -> 'Somapura Mahavihara (Paharpur)'
- dropped as too short (< 10 chars): '❤️👍'
- dropped as too short (< 10 chars): '♥'
- dropped as too short (< 10 chars): 'Very nice'
- dropped as too short (< 10 chars): 'Good'
- dropped as too short (< 10 chars): 'Fantastic'
- dropped as an exact duplicate of an earlier review: 'If you are visiting Dinajpur, Then Visit Kantajeu Temple. Its one of the must visit place in Dinajpur . Beautiful terracotta work on the wall of the temple makes it look magnificent. Built in 1752 by Pran Nath, a renowned maharaja from Dinajpur. The temple was built in a navaratna style before the destruction caused by the earthquake of 1897. But still its look beautiful.. Though its a Hindu temple but it have great historical and architecture value. Reminds the golden past. People from any religion can visit this.'
- dropped as an exact duplicate of an earlier review: 'Beautiful place'
- dropped as an exact duplicate of an earlier review: 'Nice place'
- dropped as an exact duplicate of an earlier review: 'nice place'
- dropped as an exact duplicate of an earlier review: 'historical'
