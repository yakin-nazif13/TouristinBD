# Phase 4 — Locals versus visitors

What domestic reviewers mention that foreign ones do not (BUILD_PLAN 5.6).

- Reviews: **15172**
- Domestic: **4884** · Foreign: **62** · Unknown: 10226
- Labelled: **32.6%** of the corpus

## How the label is derived

| signal | use |
| --- | --- |
| `user_location` | stated country; Bangladesh -> domestic, else foreign |
| `language_label` | Bangla/Banglish/mixed -> domestic, where no location exists |
| `reviewer_is_local_guide` | **not used** — see below |

The plan lists `reviewer_is_local_guide` as a proxy, but it is Google's badge
for contribution volume rather than a statement of residency, and 274 of the
300 reviews carrying it are True. A signal that applies to nine in ten
reviewers cannot separate two audiences, so using it would produce a
confident-looking split that means nothing.

## By entity_type

| group | domestic | foreign | domestic share | foreign share | comparable |
| --- | --- | --- | --- | --- | --- |
| PLACE | 1821 | 0 | 60.1% | 0.0% | no |
| ACTIVITY | 543 | 4 | 17.9% | 57.1% | no |
| FOOD | 373 | 2 | 12.3% | 28.6% | no |
| ACCESS | 283 | 0 | 9.3% | 0.0% | no |
| TIP | 11 | 1 | 0.4% | 14.3% | no |

## By division

| group | domestic | foreign | domestic share | foreign share | comparable |
| --- | --- | --- | --- | --- | --- |
| Chattogram | 1541 | 5 | 50.8% | 71.4% | yes |
| Sylhet | 384 | 2 | 12.7% | 28.6% | no |
| Khulna | 331 | 0 | 10.9% | 0.0% | no |
| Barishal | 236 | 0 | 7.8% | 0.0% | no |
| Rajshahi | 208 | 0 | 6.9% | 0.0% | no |
| Mymensingh | 134 | 0 | 4.4% | 0.0% | no |
| Rangpur | 102 | 0 | 3.4% | 0.0% | no |
| Dhaka | 95 | 0 | 3.1% | 0.0% | no |

## By visibility

| group | domestic | foreign | domestic share | foreign share | comparable |
| --- | --- | --- | --- | --- | --- |
| V3 | 1420 | 0 | 46.9% | 0.0% | no |
| unknown | 1210 | 7 | 39.9% | 100.0% | yes |
| V2 | 320 | 0 | 10.6% | 0.0% | no |
| V1 | 66 | 0 | 2.2% | 0.0% | no |
| V0 | 15 | 0 | 0.5% | 0.0% | no |

## By entity

| group | domestic | foreign | domestic share | foreign share | comparable |
| --- | --- | --- | --- | --- | --- |
| Cox's Bazar | 335 | 0 | 11.1% | 0.0% | no |
| Bandarban | 274 | 0 | 9.0% | 0.0% | no |
| CNG auto-rickshaw | 165 | 0 | 5.4% | 0.0% | no |
| Picnic | 156 | 0 | 5.1% | 0.0% | no |
| Sitakunda | 152 | 0 | 5.0% | 0.0% | no |
| Padma | 139 | 0 | 4.6% | 0.0% | no |
| Bagerhat | 133 | 0 | 4.4% | 0.0% | no |
| Guava | 124 | 0 | 4.1% | 0.0% | no |
| Trekking and hiking | 101 | 0 | 3.3% | 0.0% | no |
| Rangamati | 95 | 0 | 3.1% | 0.0% | no |
| Khagrachari | 90 | 0 | 3.0% | 0.0% | no |
| Boat ride | 73 | 1 | 2.4% | 14.3% | no |
| Sundarbans | 73 | 0 | 2.4% | 0.0% | no |
| Sreemangal | 71 | 0 | 2.3% | 0.0% | no |
| Engine boat (trawler) | 65 | 0 | 2.1% | 0.0% | no |

## What this does and does not establish

A group is marked comparable only with at least 5 mentions from
both audiences. Below that the shares are printed for completeness but no
difference should be read from them: a ratio built on two observations is
not a finding, and a significance test on single-digit counts produces a
p-value that means nothing.

## Notes

- reviewer_is_local_guide is deliberately not used: it is Google's contribution-volume badge, not a residency signal, and 274 of the 300 reviews that carry it are True — a proxy that says yes to nine in ten reviewers cannot separate two audiences
- 4946/15172 reviews could be labelled (32.6%); user_location is supplied by Booking.com but not by Google Maps
- no entity_type group has at least 5 mentions from both audiences, so no comparison is reported for it
- no entity group has at least 5 mentions from both audiences, so no comparison is reported for it
- 4603 of 7641 mentions sit in reviews that cannot be labelled. user_location comes from Booking.com, whose reviews are about hotels and rarely name another place, while almost every mention comes from a Google Maps review, which supplies no location. The source that identifies the reviewer is not the source that carries the evidence.
