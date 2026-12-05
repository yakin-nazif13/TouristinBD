# Phase 8 — Database Build Report

- Built (UTC): 2026-12-05T20:36:28Z
- Database: `data/touristinbd.db` (schema version 3)

## Row counts

| table | rows |
| --- | --- |
| places | 116 |
| topics | 58 |
| reviews | 14973 |
| preferences | 20 |
| topic_preference_map | 80 |
| long_tail_flags | 58 |
| validation_precision | 58 |
| validation_coverage | 20 |
| validation_recommendations | 32 |
| validation_manual_sample | 50 |
| sensitivity_metrics | 5 |
| sensitivity_mappings | 156 |
| review_language | 14973 |
| entities | 539 |
| entity_variants | 840 |
| mentions | 7597 |
| gems | 54 |
| place_attributes | 1110 |
| local_specialities | 15 |
| place_connections | 168 |
| district_coverage | 64 |
| official_spots | 783 |
| official_links | 40 |
| fragility_flags | 128 |
| place_status | 2 |
| eat_listings | 5739 |
| place_closures | 0 |
| place_popularity | 100 |
| unlisted_candidates | 509 |

## Views

- `v_city_preference_rollup`
- `v_city_stats`
- `v_dataset_overview`
- `v_entity_evidence`
- `v_entity_freshness`
- `v_gems`
- `v_language_mix`
- `v_mention_evidence`
- `v_place_stats`
- `v_preference_frequency`
- `v_rating_distribution`
- `v_review_preference`
- `v_review_preference_all`
- `v_temporal_volume`
- `v_venue_preference_rollup`

## Build notes

- 22 near-tied topic(s) are also mapped to their runner-up preference
- phase5 manual review sample: 40/50 pairs carry a human_label
- gems: 1 gem(s) have no coordinates, so the map cannot show them: Madhabpur Lake
- missing optional input: place_closures.csv (skipped)
- place_closures.csv absent or empty
