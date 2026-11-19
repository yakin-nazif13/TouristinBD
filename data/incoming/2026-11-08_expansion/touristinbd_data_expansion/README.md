# TouristinBD data expansion (8 Nov 2026)

New open data on Bangladesh tourist places, split into parts so each kind of data stays separate.
It builds on the repo `yakin-nazif13/TouristinBD`. That repo already holds about 14,800 reviews of 116 places
in `data/processed_reviews.csv`: about 10.3k English, 3.6k Bangla and 845 Banglish.
Every row here says whether that place is already in the corpus (`in_touristinbd_corpus`).

| Part | File | Rows | What it is |
|---|---|---|---|
| 1. Place details | `part1_place_details/wikidata_places.csv` | 2,283 | Every Bangladesh place on Wikidata in a tourism-relevant class: waterfalls, beaches, islands, hills, forests, haors, archaeological sites, zamindar baris, forts, mosques, temples, museums, parks, resorts. Gives English and Bangla names, aliases, descriptions in both languages, district and division, coordinates, Wikipedia links (en/bn), image, website, heritage status, OSM id, and TripAdvisor or Google CID where Wikidata has them. |
| 2. Wikivoyage | `part2_wikivoyage/wikivoyage_listings.csv` | 712 | Traveller-written see / do / eat / drink / sleep / buy / go listings from 66 Bangladesh destination pages, with descriptions, hours, prices, directions and coordinates. |
| | `part2_wikivoyage/wikivoyage_destinations.csv` | 66 | The destination pages themselves, with their intro text. |
| 3. Long-tail places | `part3_long_tail/long_tail_candidates.csv` | 1,361 | Places from part 1 that are **not** in the corpus, ranked by `long_tail_score`, with `priority` A (top 300), B (next 500) and C (the rest). `visibility_tier`: 970 are lesser-known (0-2 wiki links), 359 moderately known, and 32 well known but still missing from the corpus. |
| | `part3_long_tail/long_tail_from_wikivoyage.csv` | 323 | Wikivoyage see/do spots that are not in the corpus. |
| 4. Reviews collection | `part4_reviews_collection/apify_inputs/` | | Ready-to-paste Apify inputs to collect Google Maps reviews (English, Bangla and Banglish, kept verbatim) and Booking.com reviews for the places above. |
| Scripts | `scripts/places_from_crawler.py` | | Turns the step 1 Apify export into the place-list format that `scripts/import_place_list.py` reads. |

## Collecting reviews for the new places

This follows the repo's own process (`docs/DATA_COLLECTION.md`). A step is added at the start because the new places have no Google place_id yet.

1. **Find each place on Google Maps.** Run the Apify actor `compass/crawler-google-places` with
   `step1_find_places_priority_A.json` first, then B, then C, then `step1_find_places_wikivoyage.json`.
   Each search returns one place with its `placeId` and review count. `maxReviews` is 0, so this step is cheap.
   Export the results as JSON.
2. **Convert the export into a place list.**
   `python3 scripts/places_from_crawler.py export.json --districts <repo>/data/bd_districts.csv --targets part3_long_tail/long_tail_candidates.csv -o new_place_list.csv`
   Check the names: a search can occasionally land on a nearby shop or a hotel with the same name.
3. **Plan the review runs with the repo's tool.**
   `python3 scripts/import_place_list.py new_place_list.csv --dry-run`, then run it again without `--dry-run`.
   This writes the `compass/google-maps-reviews-scraper` inputs into `data/scrape_batches/`: the relevant, newest and **bn** runs.
   The `bn` run is what returns Bangla and Banglish reviews as the reviewer wrote them.
4. **Import the reviews** with `scripts/add_reviews.py --source google_maps`, as described in the repo docs.
   Keep `personalData` off.

**Booking.com:** `booking_search_by_destination.json` has one search input per destination (44 destinations, from the Wikivoyage pages)
for `voyager/booking-scraper`. Pass the hotel URLs it returns to `voyager/booking-reviews-scraper`, then import with `--rating-scale 10`.
Part 2 also lists 142 hotels by name (`listing_type = sleep`).

Actor input field names sometimes change. If a field is rejected, check the actor's input page.


## Reviews collected so far (8 Nov 2026, Apify free credit)

All files are in `part4_reviews_collection/`. The two `ALL_` files merge both runs, with duplicates removed.

| File | Rows | What it is |
|---|---|---|
| `ALL_google_places_found.csv` | 300 | Google Maps place for each long-tail search: place_id, rating, total review count, address, coordinates, open or closed. `match_check = check by hand` (76 rows) means Google's title differs from the name searched. Some of these are only spelling differences (Sir PC Roy House); others are a wrong hit (a hospital instead of a palace museum). `already_in_corpus = yes` (13 rows) means the place is already in the repo. |
| `ALL_google_reviews.csv` | 1,418 | Written reviews, up to 15 newest per place. `review_text_original` is exactly what the reviewer wrote: 500 in Bangla, about 850 English, and 24 mixed-script Bangla/English. Romanised Banglish shows up as `latin` and needs the repo's Banglish classifier. `review_text` is Google's English translation, or the original if it was already English. Reviews with only a star rating are not included. Review ids already in `processed_reviews.csv` are removed. Reviewer names are not collected. |
| `new_place_list_for_import.csv` | 300 | The same places in the format `scripts/import_place_list.py` reads. |
| `collected_google_maps_priority_A/`, `collected_google_maps_round2/` | | The two runs separately. |

To add these to the corpus, check the `check by hand` rows first. Delete the wrong ones from both files.
Then run `import_place_list.py new_place_list_for_import.csv` so the place names are registered.
Then run `add_reviews.py ALL_google_reviews.csv --source google_maps --name longtail_round1`.
That script already recognises these column names.

Cost: about $4.14 of the $5 monthly free credit (cycle ends 21 Nov 2026).
Priority A was fully covered. Priority B got 60 searches, of which about 48 found a place. Priority B and C still need to be run.

## Notes on the data

- `district_source`: `wikidata` means Wikidata states the district. `nearest district centre (approx.)` means it was
  estimated from the coordinates and can be wrong near district borders. 267 places in part 1 have no coordinates or district.
- About 650 of the Wikidata items are wetlands and beels, many of them bulk-imported with only a Bangla name.
  The long-tail list drops those that have no English name, no description and no Wikipedia article.
- The corpus match uses exact names, the repo's alias, spelling and Bangla-name files, Wikidata QIDs from `phase4_gazetteer.csv`,
  and a strict fuzzy match. A place listed as "no" may still be in the corpus under a very different spelling.
- OpenStreetMap (Overpass) refused connections from the collection machine, so OSM data is not included yet.
  Where Wikidata knows the OSM id, it is in the `osm` column.
- YouTube and Bangla blogs are deferred, as agreed.

## Sources and licences

| Source | How it was collected | Licence |
|---|---|---|
| Wikidata | SPARQL queries to query.wikidata.org | CC0 (public domain) |
| Wikivoyage (English) | MediaWiki API, page wikitext, starting from the Bangladesh page and following its breadcrumb hierarchy | CC BY-SA 4.0: credit Wikivoyage and share alike if you republish the text |
| Google Maps, Booking.com | Not collected yet. These need Apify actors run with your Apify account. | Subject to each site's terms. Keep reviewer personal data off. |
