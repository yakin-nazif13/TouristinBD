---
version: 1
slug: "frontend-index-html"
primary_target: "frontend/index.html"
related_targets: []
---

# Surface brief: public site shell + "Where are you?" home (frontend/index.html, #tab-near)

## Scope and mode
Operate (a traveller completes a search task). Scope: the shared shell (header, navigation, footer, design tokens) and the home panel `#tab-near`. Other tabs keep their layouts and inherit the new tokens only.

## Audience, job, constraints
Travellers in Bangladesh, often on a budget Android phone over mobile data. Job: say where they are, then get hidden spots, how to get around, local food and places to eat, each backed by the review it came from. Binding: every recommendation shows its evidence (quote + year + see review); WCAG 2.2 AA. (Changed 2026-11-30 by the user: lightness on cheap phones is no longer binding; photos and carousels are welcome.) no Inter; at most two font families; no new JS libraries; inline SVG, no emoji icons. User references: boxy tiles (Mindtrip), clean and airy (Wanderlog), a dominant search box and a Pinterest-style board (Layla). Photos: verified free Wikimedia Commons thumbnails with credits, lazy-loaded; a tile without a photo is a complete tile.

## Critique fixes in scope (top 3)
Evidence shown with year and link; places-to-eat labelled as OpenStreetMap; footer no longer claims gems are person-checked; detail opens beside the tap in a sheet with a skeleton and close; place recorded in the URL; board collapses to the top items per kind with Show all; Getting around moves up.

## Direction contract
THESIS: The home page is a painted name-board and a pin board: one big search plate, then a masonry board of evidence tiles framed like rickshaw backboard panels. It refuses the dark dashboard with an icon rail and four equal cards.
OWN-WORLD: (amended 2026-11-30 at the user's request: "accent of #006A4E and #F42A41 as they represent bangladesh flag as well as golden or yellow throughout the website to represent the sunlight theme") White board ground and ink-black text inside the tabs; the landing opens on a full-bleed flag-green field with a red sun disc and gold rays. Flag green #006A4E owns the shell bar, primary actions and hidden spots; flag red #F42A41 is the sun and local food (small red text uses #C21830); gold is sunlight and getting around, always with ink lettering on gold fills and #FFE08A for gold lettering on green; rani pink = places to eat. Tiles are boxy (near-square corners, 2px ink keyline) with a painted top band in their kind's colour carrying a dot-and-petal border, the signature move. Baloo Da 2 for headings and names, Hind Siliguri for body; both cover Bangla.
STORY: (amended 2026-11-30) The traveller lands on a turning wheel of district photos and can open any district's places; scrolls to "Where are you?", types or picks a place (or taps Near me), and a board appears: hidden spots with photos first, then getting around, food and places to eat. Below that, the long-tail hidden places the project found, each with its quote and proof, and a closing statement of the project's goal with its live numbers. Every tile carries its proof (quote, year, see review). Tapping opens a sheet with the place or the full review; the URL keeps the place.
FIRST VIEWPORT: (amended 2026-11-30, the user asked for "an immersive 3d carousel of different districts' photos" first) Desktop: flag-green top bar with a gold-red-gold stripe (wordmark left, five labelled tabs plus More). Below, a full-bleed flag-green hero with the red sun: large "Bangladesh, the way travellers wrote it", one-line lede with the live review count, and a CSS-3D wheel of credited district photos with previous / pause / next controls; a side rail names the four sections. Phone: slim top bar, the same hero with the wheel as a swipeable row whose cards tilt by distance from centre, a "Find what is near you" cue above the five-item bottom tab bar; a section strip appears under the bar once the hero has gone by.
FORM: Rickshaw-art panel board, position 1 on my ordered list (chosen by the user as Impeccable's pick over the assigned gamcha check); seed:f872f9e98ed18a42
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
