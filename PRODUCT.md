# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

**Primary: travellers in Bangladesh** (confirmed). Domestic and foreign tourists deciding where to go, what to eat, and what lesser-known places are near where they are or plan to be. The public website leads with them.

Secondary audiences, served by their own pages and never at the traveller's expense:
- Tourism officers and planners: crowd pressure, fragile or restricted places, districts with little data, gaps in official tourist lists (`/officer`, in testing).
- The research team and supervisors: how the method works and how well it was validated ("How it works" tab).
- Site owners: moderating visitor reviews, checking data batches, running the pipeline (`/admin`).

## Product Purpose

TouristinBD reads what travellers write about places in Bangladesh (Google Maps and Booking.com reviews, in English, Bangla and Banglish) and turns it into travel preferences, recommendations, trip plans, local food and lesser-known places worth visiting. It is a university research project (CSE 499A) whose website demonstrates the method on real data.

Success: a traveller finds a place, food or route they would not have found on a generic review site, and can see the real reviews that support it.

## Positioning

Recommendations come from what visitors actually wrote, summarised into preferences and hidden places, rather than from star averages, adverts or editors. Bangla and Banglish reviews count as evidence, which most travel sites ignore.

## Operating Context

- Travellers use the public site at `/app/`: "Where are you?" (nearby hidden spots, local food, places to eat, getting around), Ask a question (chat that cites reviews, English or Bangla), Plan a trip, Compare places, Search, Explore by region (division → district), Too crowded or closed? (in testing), Map of hidden places, Tell us what locals know (visitor reviews).
- Owners work in `/admin`: approve or reject visitor reviews, inspect and undo data batches, start the pipeline on GitHub Actions.
- Officers work in `/officer`: verify hidden-gem candidates, see fragility flags and official-list comparisons (in testing).
- Data refreshes run on GitHub Actions; Render redeploys the live site from the committed data.

## Capabilities and Constraints

- Stack in place: FastAPI backend with a SQLite database rebuilt from pipeline outputs; plain HTML/CSS/JS frontend pages (`frontend/index.html`, `admin.html`, `officer.html`) served by the backend. No frontend framework or build step.
- **Changed 2026-11-30 (user): lightness on cheap phones is no longer binding.** Online photos, carousels and richer media are welcome; pages should still load sensibly (lazy images, sized thumbnails), but the visual experience now outranks minimum weight.
- **Binding: evidence is shown** (confirmed). Every recommendation links back to the real review(s) it came from.
- Hidden-gem candidates are unverified until the team checks them in the officer toolkit; the site currently labels them "not yet checked by our team".
- Topics and preference IDs are frozen between deliberate refits; design must not assume new reviews carry a topic.
- Undecided: whether Bangla parity and visible "in testing / unverified" labels are binding product commitments (offered at init, not selected).

## Evidence on Hand

- 14,841 reviews (plus locally added visitor reviews), 116 places across all 8 divisions, about 30% Bangla or Banglish.
- 58 topics mapped to 20 travel preferences; 54 hidden-gem candidates; 5,739 places to eat (OpenStreetMap); 783 official tourist spots from the 64 district portals.
- Screenshots of current pages: `docs/screenshots/`. Project review: https://claude.ai/artifact/8S6uWJ89kFWMNw2yphFS7r
- Photos: free Wikimedia Commons images with author and licence, listed in `frontend/place-images.json` (from `scripts/fetch_place_images.py`).
- Absent, do not fabricate: no logo or brand assets, no commissioned photography, no testimonials, no usage numbers, no verified gems yet, no completed human-validation labels.

## Product Principles

1. Evidence before claims: show the review behind every suggestion.
2. Travellers first: the public site answers "where should I go and what is near me" before anything about the method.
3. Show the place: real, credited photos wherever free ones exist, loaded sensibly.
4. Say what is known and what is not: never present a candidate or unvalidated result as settled.

## Accessibility & Inclusion

WCAG 2.2 AA (confirmed): contrast, keyboard operation, visible focus, readable text sizes, sensible reflow at phone widths.
