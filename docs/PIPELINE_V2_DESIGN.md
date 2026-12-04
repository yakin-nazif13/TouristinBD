# TouristinBD pipeline v2: design

Status: **draft for approval** (4 December 2026). Nothing here is built yet.
Written for: the project team (Unaiza, Yakin), the supervisor, and whoever
runs TouristinBD after us.

---

## 1. What the system is for

TouristinBD finds places in Bangladesh worth visiting that most travellers never
hear about, and tells a traveller what to do, eat and know there, from what real
visitors wrote, in Bangla, Banglish or English.

Every place ends up in exactly one of three tiers:

| Tier | Rule | Example | What the traveller gets |
|---|---|---|---|
| **Hidden gem** | Visitors actually went there, **and** it is not on official lists, not on maps (or barely), and hard to find online | Gangamati, Fatrar Chor | Discovery + full profile |
| **Lesser-known** | It is on maps or lists, but few people go or write about it | Moheshkhali | Full profile, labelled lesser-known |
| **Popular** | Official, well documented, heavily reviewed | Mahasthangarh, Cox's Bazar | **What's happening now**: recent reports on food, transport, crowds, closures, with dates |

Rule that fixes the old gem list: **any strong sign of fame moves a place up a
tier. Fame never just lowers a score.** (The old score put Mahasthangarh,
which is on Bogura's official list and in 16 Wikipedia languages, at gem #9.)

A place's full profile answers:
- **Why it's here:** how it was found, and why we think it's hidden or lesser-known
- **What to do:** activities visitors did and recommend
- **What to eat:** dishes and food spots, marked **at** the place or **nearby** (with distance)
- **When to go:** seasons and times of day visitors mention
- **How to get there:** routes, vehicles and fares visitors describe
- **Know before you go:** prices, problems, warnings, closures, newest first
- **Evidence:** every line links to the visitor's own words, with source and date

---

## 2. The flow

```
 ┌─────────────────────── runs again every time, same logic ───────────────────────┐
 │                                                                                  │
 │  COLLECT        Google Maps · Booking.com · YouTube · visitor submissions        │
 │     │           · official district lists              (only what's new)         │
 │  CHECK          integrity, duplicates, copied text (e.g. Wikipedia pastes)       │
 │     │                                                                            │
 │  LANGUAGE       Bangla / Banglish / English / mixed; original text always kept   │
 │     │                                                                            │
 │  UNDERSTAND     each review/comment → visitor reports (section 3)                │
 │     │                                                                            │
 │  LOCATE         where each mentioned place really is; "unresolved" if unknown    │
 │     │                                                                            │
 │  MATCH          same place, different spellings/scripts → one place              │
 │     │                                                                            │
 │  TIER           hidden gem / lesser-known / popular  (section 6)                 │
 │     │                                                                            │
 │  VERIFY         a person confirms gems before the public sees them               │
 │     │                                                                            │
 │  LOOP ──────────► verified gems & lesser-known places become new collection      │
 │     │             targets, so their profiles grow                                │
 │  BUILD          profiles + "what's happening now" + database                     │
 │     │                                                                            │
 │  QUALITY GATE   tests, incl. the fixed language test set; fail = nothing saved  │
 └──────────────────────────────────────────────────────────────────────────────────┘
```

Most of COLLECT, CHECK, LANGUAGE, MATCH, VERIFY, BUILD and the QUALITY GATE
already exist. **UNDERSTAND, LOCATE, TIER and the LOOP are new or rebuilt.**

---

## 3. The visitor report: the one shape everything becomes

Every useful thing in a review, comment or video description becomes one record:

| Field | Meaning | Example |
|---|---|---|
| `text_as_written` | Exact words from the source, never translated or corrected | "কোলাতলীর কাছে একটা ছোট সি-ফুড রেস্টুরেন্ট" |
| `english_gloss` | Optional English meaning, clearly marked as a gloss | "a small seafood restaurant near Kolatoli" |
| `kind` | attraction · natural spot · restaurant/food spot · dish · activity · neighbourhood/village · town/upazila · district/region · river/water body · transport · price · problem/warning · season/time tip · accommodation | restaurant/food spot |
| `named` | Has a proper name, or only described | described |
| `where` | Place it's in or near, as the source says | Kolatoli, Cox's Bazar |
| `relation` | **here** (at the reviewed place) · **nearby** · **elsewhere** (a different destination) · **comparison** · **not in Bangladesh** | nearby |
| `first_hand` | The writer went there themselves (yes / no / unclear) | yes |
| `stance` | recommends · warns · neutral | recommends |
| `details` | Season, time of day, price, duration, vehicle, if stated | "reasonable prices", "evening" |
| `source`, `source_id`, `date` | Where and when it was written | google_maps, review 123, 2026-11-20 |
| `confidence`, `logic_version` | How sure the extractor was; which rules produced it | 0.8, v2026.1 |

Hard rules:
1. `text_as_written` must appear exactly in the source, or the record is dropped.
2. If the model doesn't understand a Bangla or Banglish phrase, it keeps the
   phrase, leaves the gloss empty and marks it for a person. It never guesses a
   meaning.
3. A place mentioned inside a review of somewhere else **does not inherit that
   place's district**. Its location comes from section 5, or it is `unresolved`.

---

## 4. Sources, keys and cost

| Source | What it contributes | Key the owner pastes | Cost | Note |
|---|---|---|---|---|
| Google Maps reviews (via Apify) | Bulk of visitor reviews; closure checks | `APIFY_TOKEN` | Paid. Estimate today: **$3.60 per run** for 100 places × 16 new reviews × (English + Bangla) + closure check | Scraping is against Google's terms. Must be stated in the paper's limitations and in the handover guide. |
| Booking.com (via Apify) | Hotel guest reviews, reviewer country | `APIFY_TOKEN` | Paid | Same caveat. No target pages listed yet. |
| YouTube Data API | Gem discovery alongside Google Maps and Booking.com (all three are read the same way): video titles, descriptions and comments for "hidden place" searches per district, in English and Bangla | `YOUTUBE_API_KEY` (free, Google Cloud) | Free: 10,000 units/day, one search = 100 units | Transcripts of other people's videos are **not** available through the official API; left out for now |
| Gemini (or OpenAI) | Reading and understanding the text (section 3) | `GEMINI_API_KEY` | Free tier, then paid per call | The model is a setting; see section 7 |
| District portals | Official tourist-spot lists | none | Free | Already collected: 783 spots |
| OpenStreetMap / Wikidata | Coordinates, fame signals | none | Free | Already used |
| Visitor submissions | Local knowledge not online | none | Free | Human-approved |

**Budget reality:** the Apify cap is set to $4/month in the admin panel. One
full Google Maps run is about $3.60. So "the past 7 days" for every popular place
every week doesn't fit the free credit. Options: weekly for the ~25 busiest
places only (about $0.90 a week), or all places once a month. To be decided.

---

## 5. Bangla, Banglish and mixed text

What already exists: four-way language labels, Bangla normalisation, a
script-independent sound key (কুয়াকাটা = Kuakata), original text always kept,
and the translation-loss study (Google Translate loses about 31% of the place
names in Bangla reviews and turns Banglish into nonsense).

What v2 adds:
- **Understanding runs on the original text**, never on a translation.
- The extraction instructions include worked Bangla, Banglish and mixed examples
  ("Onek hatte hoy, but view onek sundor" → a problem: lots of walking; a
  recommendation: the view).
- Every place and dish gets a Bangla name and an English name where both are
  known, so a search in either finds it.
- **A fixed Bangla/Banglish test set**, labelled by native speakers, is the proof
  the system understands Bangla. Results are reported per language, never only
  as an overall number.
- YouTube searches run in both languages: "hidden place Cox's Bazar",
  "অচেনা জায়গা", "অজানা", "কেউ যায় না", "লুকানো সৌন্দর্য".

---

## 6. Tier rules and the gem loop

Signals per place, all recorded so a tier can be explained:

| Signal | Source | Cost |
|---|---|---|
| On the district's official list | district portals | free |
| Wikipedia / Wikidata presence (number of language editions) | Wikidata | free |
| On OpenStreetMap, and how prominent | OSM | free |
| Google Maps listing and its review count | Apify | paid, small |
| Number of YouTube videos naming it | YouTube API | free quota |
| Independent first-hand visits in our data | visitor reports | free |
| Visitors recommend it (not just mention it) | visitor reports | free |

Draft rule (cut-offs set from the team's labelled examples, then frozen):
- **Popular** if any strong fame signal: official list, a well-developed
  Wikipedia presence, or a high Google Maps review count.
- **Lesser-known** if it's on maps or lists but with weak signals.
- **Hidden gem** only if all fame signals are weak or absent **and** at least two
  independent first-hand visits recommend it.
- **Not a tourist place** (a town, upazila, river, administrative area or a place
  outside Bangladesh) stays out of the tiers. Towns and rivers can still be
  *locations* in a profile.

The cut-offs come from places whose tier the team already knows
(`data/gold/tier_examples_unaiza.csv`): half to set them, half to check them.

**The loop:** a verified gem or lesser-known place is added to the collection
targets (its own Google Maps page if it has one, YouTube searches for its name in
both scripts). Each run adds material about it, and its profile grows. Without
this, a gem stays at the one or two sentences it was found in.

---

## 7. Reusable for years: "paste keys, press run, same logic"

**The owner is assumed to have no technical knowledge.** The only thing they
ever do is copy and paste keys. Everything else has a working default, and the
pipeline runs on its own schedule.

What the future owner does:
1. Opens the admin panel, signs in.
2. Pastes the keys (Apify, YouTube, Gemini). Each key is checked automatically
   the moment it's pasted, with a plain answer: "works" or "this key was refused".
3. That's it. Collection, cleaning, understanding, tiering and publishing run by
   themselves on the schedule, within the money limit already set.

Nothing in the panel requires knowing what a pipeline, a model or a source is.
Problems are reported in plain sentences with one action: "The YouTube key
stopped working. Paste a new one here."

How "same logic as 2026" is guaranteed:
- **The logic is data, not code.** Extraction instructions, the list of kinds,
  YouTube search phrases and tier cut-offs live in one versioned file
  (`config/logic/v2026.1.json`). Every output row records `logic_version`.
- **The AI model will change; the result must not.** Models are retired every
  year or so, so freezing the model is impossible. Instead, every run first
  checks the configured model against the **fixed test set** (section 5). If it
  scores below the 2026 level, the run stops and the panel says which model to
  change. That's what keeps 2031 results comparable with 2026.
- **New data only, the same way.** Each run processes only what's new. If the
  logic version is ever deliberately changed, a **Reprocess all** button reruns
  everything under the new version, and the old version's results stay
  archived.
- **Sources are plug-ins.** Each source is a small collector that outputs the
  shared review format. A new website in 2031 needs only a new collector; the
  understanding, locating and tiering stay untouched.
- **Collectors are the part that will break** (websites and Apify actors
  change). So each run reports per source: last success, new items, failures.
  A source that suddenly returns zero items is flagged, not treated as "no new
  reviews".
- **Handover guide:** one page: where to get each key, where to paste it.
  Nothing more is needed to run the site.

---

## 8. How this relates to the original paper (Zhang et al., 2026)

The paper finds **long-tail preferences** in reviews: interests that are rare but
genuinely distinct from the common ones. Its pipeline: topic modelling →
LLM topic interpretation → LLM preference hierarchy → embedding mapping →
long tail = small (< 2% of reviews) **and** semantically distinct (SDD > 0.6) →
bidirectional validation → sensitivity analysis. We ran it faithfully: on this
corpus it finds **0** long-tail preferences.

v2 keeps the paper's idea and changes the unit from *topic* to *place and
experience*:

| Paper (topic level) | TouristinBD v2 (place level) |
|---|---|
| LLM interprets each topic | LLM reads each review into visitor reports |
| Preference hierarchy | Kinds of things + three tiers |
| Embedding mapping topic → preference | Matching mentions → one place (spellings, scripts) and → official lists |
| Long tail = rare **and** distinct | Hidden gem = rarely documented **and** distinct from popular places **and** visited first-hand |
| Bidirectional validation | Gem precision (are our gems real?) + coverage (do we find gems people know?) |
| Sensitivity analysis | Do tiers hold with less data, and over the years? |

The research story: **the paper's topic-level method, run on Bangladeshi reviews,
finds no long tail. Place-level understanding of the original Bangla/Banglish
text finds the long tail the topics hide (hidden gems and lesser-known places)
and does so traceably.** The original method stays in the paper as the baseline.
Its result is a finding, not a failure.

---

## 9. Build order (each stage ends with a check by a person)

| Stage | Work | Check before moving on | Costs |
|---|---|---|---|
| 1 | Approve this design; team labels the tier sheet | Both of you label it, independently | free |
| 2 | Logic file + extended extractor (section 3) | **Pilot: ~100 Google reviews** (mixed languages); you read every result | ~100 Gemini calls |
| 3 | YouTube collector for gem discovery | **Pilot: 3 districts** (Cox's Bazar, Patuakhali, Sylhet), both languages | free quota |
| 3b | Google Maps and Booking.com collection also feeds discovery (same reader) | Spot-check | Apify within cap |
| 4 | LOCATE + MATCH rebuilt | Spot-check 50 places; investigate why only 29 of 444 official spots match | free |
| 5 | TIER rules from the labelled examples | Tiers vs. your labels on the held-out half | free (+ small Apify for Maps counts) |
| 6 | Full run on all data | Totals, per-language quality on the test set | Gemini calls; estimate first |
| 7 | Profiles + "what's happening now" (backend) | You read 10 profiles | free |
| 8 | The loop + scheduled collection | One loop run on verified gems | Apify within cap |
| 9 | Admin: key test, source status, reprocess, operator guide | A dry handover: someone follows the guide alone | free |
| 10 | Website (with Yakin): near-me start, three tier sections, profiles, EN/BN switch, rebuilt planner, Google sign-in + saved places, photos with report-to-hide, problem warnings, officer toolkit removed, offline mode (download a district); Supabase for permanent storage | — | free |
| 11 | Research: second annotator, kappa, baselines, paper | — | free |

Nothing that costs money or quota runs without the team's go-ahead and a cost
estimate.

---

## 9a. Traveller features (decided 4 December 2026)

| Feature | How it behaves |
|---|---|
| **Start page** | "Where are you?": phone location or a typed place. The traveller chooses how far "near" is. |
| **Tiers** | Three separate sections: Hidden gems, Lesser-known, Popular. |
| **Publishing** | **No person approves places.** A gem is published automatically when it has 2+ independent first-hand visits from 2+ sources, a known location in Bangladesh, and is not private and not fragile or protected. Every place shows how much evidence it has ("4 visitor reports, latest June 2026"). The team checks a sample **once**, to report the rules' accuracy in the paper. |
| **Report a problem** | Travellers can report a place as wrong, closed, missing or unsafe. Reports show as dated warnings on the place; they never hide it. |
| **Officer toolkit** | Removed. |
| **What's happening now** | The very-visited spots (Cox's Bazar, Sreemangal, Sajek…, chosen from official tourism figures if published per place, otherwise Google review counts) show the last 7 days; if nothing that week, the most recent report with its date. All other places show newest first, any age, always dated. |
| **Travel alerts (last 7 days)** | Safety-critical, especially the Chittagong Hill Tracts (on 4 Dec 2026: Sajek closed for 38 days by armed conflict and road blockades; a fatal gunfight in Bandarban on 3 Dec). Sources: **news** (Google News feed, Bangla + English, free, no key, all 64 districts daily, Hill Tracts always), **travellers' own in-app reports**, newest **Google Maps** reviews, **YouTube** comments, **Booking.com**. Keyword search alone is noisy (a "blockade" search also returned Panchagarh and Iran), so each headline must name the place and the AI reader confirms whether it is a travel problem and where. News is shown as headline + outlet + date + link only, labelled "from the news". Shown as a "Travel alerts" card on "Where are you?" and as warnings on affected places and directions; "too crowded? go here instead" offers alternatives. Weekly review collection covers the Hill Tracts plus the ~25 busiest destinations (by Google review count, grouped by destination, city parks excluded). |
| **Missing profile info** | Filled from the nearest places, labelled "nearby" with the distance. |
| **Trip planner** | Uses month/season, real distances between stops, a mix of gems and popular places, and a budget from visitor-reported prices. |
| **Chat, compare, "too crowded"** | Kept. Chat replies come from the visitor reports (no AI-written answers), in the site's current language. "Quieter" becomes "less-reviewed". |
| **Language** | English/Bangla switch for the whole interface. Visitor quotes are always shown as written. |
| **Saved places** | Google sign-in; saved lists follow the traveller across devices. |
| **Photos** | A free (Wikimedia) photo if one exists; the YouTube video the place was found in; visitor-uploaded photos. **A visitor photo is hidden automatically after a few reports** (unlike places, which only get warnings). |
| **Offline mode** | The places this project is about (Hill Tracts, Sundarbans, haors, chars) often have no signal. A traveller can **download a district** on Wi-Fi (gems, food, transport, warnings, quotes; mostly text, a few MB), and areas already viewed are kept automatically. With no signal, "Where are you?" still works from the phone's GPS plus the saved data, and saved trips open. Offline it can't show live map images (unless downloaded), YouTube videos or sign-in; problem reports wait on the phone and send when signal returns. Nothing for the owner to manage, and no keys. |
| **Permanent storage** | **Supabase** (free tier) holds accounts, saved places, visitor photos, problem reports and visitor submissions, because the hosting rebuilds the site's own database on every run. |

Keys the owner pastes, all free to start: **Gemini**, **YouTube Data API**,
**Apify** (Google Maps and Booking.com collection, within the monthly cap),
**Google sign-in client ID**, **Supabase project URL + key**.

---

## 10. Open decisions

1. **Weekly "what's happening now":** busiest ~25 places weekly, or all places
   monthly, within the $4 Apify cap?
2. **Google Maps terms:** keep collecting through Apify and state it honestly, or
   use Google only for the existing data and grow through YouTube and visitor
   submissions?
3. **Keys:** a YouTube Data API key and a Gemini key are needed before stages 2
   and 3. Neither is on this machine. (The pipeline's GitHub secrets may hold some.)
