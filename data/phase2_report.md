# Phase 2 — preprocessing report

Generated: 2026-12-05T21:12:12Z

- Inputs: real_reviews_all_trimmed.csv, real_reviews_bangla_runs.csv, real_reviews_batch1.csv, real_reviews_booking_batch1.csv, real_reviews_visitor_20261123.csv, real_reviews_yt_20261203.csv, real_reviews_yt_20261205.csv
- Output: `data/processed_reviews.csv` — **15172 reviews** across 116 places (from 17921 raw rows)
- Dropped: 1099 too short, 173 duplicate text, 0 duplicate id, 1477 YouTube comments not about the place ({'question': 574, 'off_topic': 515, 'about_video': 414, 'about_place': 304}; see `data/youtube_relevance.csv`)
- By source: {'google_maps': 14603, 'youtube': 330, 'booking.com': 238, 'visitor': 1}
- By detected language: {'en': 10367, 'bn': 3852, 'bn-en-mixed': 855, 'id': 25, 'sl': 11, 'sq': 11, 'no': 7, 'hr': 5, 'nl': 4, 'fr': 4, 'tr': 4, 'et': 4, 'so': 3, 'fi': 3, 'sv': 3, 'de': 2, 'af': 2, 'sk': 2, 'ko': 1, 'unknown': 1, 'ar': 1, 'ro': 1, 'es': 1, 'hu': 1, 'ca': 1, 'tl': 1}
- Original-language text kept for 14634 reviews; 318 of them were machine-translated by the platform

## Warnings

- 199 review(s) have no topic assignment yet. They will load with topic_id NULL — counted in ratings and totals, but contributing no preference evidence to recommendations or itineraries. Re-run Phase 3 (and then Phase 4) to cluster them.

## Notes

- loaded 11298 row(s) from real_reviews_all_trimmed.csv
- loaded 4269 row(s) from real_reviews_bangla_runs.csv
- loaded 300 row(s) from real_reviews_batch1.csv
- loaded 240 row(s) from real_reviews_booking_batch1.csv
- loaded 1 row(s) from real_reviews_visitor_20261123.csv
- loaded 678 row(s) from real_reviews_yt_20261203.csv
- loaded 1135 row(s) from real_reviews_yt_20261205.csv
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
- YouTube: 26 comment(s) the filter would drop are kept because people annotated them in the gold set
- YouTube: kept 330 of 1807 comments as about the place; 574 question, 515 off_topic, 414 about_video, 304 about_place (details in data/youtube_relevance.csv)
