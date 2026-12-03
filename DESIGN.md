---
name: TouristinBD
description: Travel tips for Bangladesh read from real traveller reviews, laid out as a rickshaw-panel board under the flag's green, red sun and gold light.
colors:
  board: "#FFFFFF"
  ink: "#14181F"
  ink-2: "#465061"
  flag-green: "#006A4E"
  flag-green-deep: "#00513B"
  on-green: "#E3F1F6"
  flag-red: "#F42A41"
  flag-red-ink: "#C21830"
  sun: "#FFC83D"
  sun-deep: "#F5B014"
  sun-wash: "#FFF6DC"
  sun-text: "#FFE08A"
  night: "#062A20"
  marigold-ink: "#7A4D00"
  parrot: "#2FA84F"
  rani: "#D6267C"
  rani-ink: "#A81B60"
  vis-somewhat: "#9BD3A8"
  mist: "#EEF2F1"
  quote-paper: "#F7F9F8"
  green-wash: "#EAF4EF"
  keyline-soft: "rgba(20,24,31,0.16)"
typography:
  land-display:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "clamp(2.5rem, 6vw, 4.6rem)"
    fontWeight: 700
    lineHeight: 1.02
    letterSpacing: "-0.02em"
  display:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "clamp(2.4rem, 5.6vw, 3.8rem)"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.015em"
  page-hero:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "clamp(2.2rem, 5vw, 3.4rem)"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.015em"
  section-head:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "clamp(2rem, 4.4vw, 3.2rem)"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "-0.015em"
  headline:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  title:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "1.3rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  wordmark:
    fontFamily: "'Baloo Da 2', 'Hind Siliguri', system-ui, sans-serif"
    fontSize: "1.45rem"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.01em"
  body:
    fontFamily: "'Hind Siliguri', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
  lede:
    fontFamily: "'Hind Siliguri', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "1.08rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "'Hind Siliguri', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "0.92rem"
    fontWeight: 600
    lineHeight: 1
  day-band:
    fontFamily: "'Hind Siliguri', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "1rem"
    fontWeight: 700
    lineHeight: 1.2
  band:
    fontFamily: "'Hind Siliguri', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "0.84rem"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "0.02em"
  caption:
    fontFamily: "'Hind Siliguri', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "0.74rem"
    fontWeight: 400
    lineHeight: 1.35
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  stage: "10px"
  sheet: "12px"
  quote: "14px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  page-top: "40px"
  land-gap: "72px"
components:
  button-primary:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "10px 20px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.flag-green-deep}"
  button-primary-on-board:
    backgroundColor: "{colors.board}"
    textColor: "{colors.flag-green-deep}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "10px 20px"
    height: "44px"
  button-primary-on-board-hover:
    backgroundColor: "{colors.green-wash}"
  button-ghost:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 18px"
    height: "58px"
  button-ghost-hover:
    backgroundColor: "{colors.green-wash}"
  input-search-plate:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.lede}"
    rounded: "{rounded.md}"
    height: "58px"
  chip-kind:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "40px"
  chip-kind-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.board}"
  chip-action:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "40px"
  chip-action-hover:
    backgroundColor: "{colors.green-wash}"
  chip-check:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 14px"
    height: "40px"
  chip-check-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.board}"
  coverage-chip:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "2px 10px"
  coverage-chip-covered:
    backgroundColor: "{colors.quote-paper}"
    textColor: "{colors.ink}"
  coverage-chip-no-data:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink-2}"
  nav-shellbar:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.on-green}"
    height: "60px"
  nav-tab-active:
    backgroundColor: "{colors.board}"
    textColor: "{colors.flag-green-deep}"
    rounded: "{rounded.sm}"
    height: "44px"
  name-board:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    rounded: "{rounded.lg}"
    padding: "22px"
  tile:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "14px 16px 16px"
  tile-band-here:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-spot:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-food:
    backgroundColor: "{colors.flag-red-ink}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-around:
    backgroundColor: "{colors.sun-deep}"
    textColor: "{colors.ink}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-eat:
    backgroundColor: "{colors.rani-ink}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-stay:
    backgroundColor: "{colors.rani-ink}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-do:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-tips:
    backgroundColor: "{colors.ink-2}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-band-division:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  result-band-place:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  result-band-gem:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  result-band-food:
    backgroundColor: "{colors.flag-red-ink}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  result-band-transport:
    backgroundColor: "{colors.sun-deep}"
    textColor: "{colors.ink}"
    typography: "{typography.band}"
    height: "30px"
  result-band-neutral:
    backgroundColor: "{colors.ink-2}"
    textColor: "{colors.board}"
    typography: "{typography.band}"
    height: "30px"
  tile-quote:
    backgroundColor: "{colors.quote-paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.quote}"
    padding: "10px 14px"
  speciality:
    backgroundColor: "{colors.quote-paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "10px 14px"
  day-band:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.day-band}"
    padding: "8px 14px"
    height: "38px"
  stop-thumb:
    backgroundColor: "{colors.mist}"
    rounded: "{rounded.sm}"
    size: "96px"
  compare-best:
    backgroundColor: "{colors.board}"
    textColor: "{colors.flag-green}"
    rounded: "{rounded.pill}"
    padding: "0 8px"
  compare-nophoto:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    width: "220px"
  chat-bot:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "11px 15px"
  chat-user:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.body}"
    rounded: "{rounded.quote}"
    padding: "11px 15px"
  bar-fill:
    backgroundColor: "{colors.flag-green}"
    rounded: "{rounded.sm}"
    height: "10px"
  bar-fill-alt:
    backgroundColor: "{colors.ink-2}"
    rounded: "{rounded.sm}"
    height: "10px"
  carousel-btn:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    size: "44px"
  carousel-btn-hover:
    backgroundColor: "{colors.green-wash}"
  tree-item:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "6px 10px"
    height: "44px"
  tree-item-hover:
    backgroundColor: "{colors.green-wash}"
  tree-item-active:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
  row-thumb:
    backgroundColor: "{colors.mist}"
    rounded: "{rounded.sm}"
    size: "64px"
  tag-pill:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.pill}"
    padding: "1px 10px"
  sheet-head:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.title}"
    padding: "10px 12px 10px 20px"
  land-hero:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    typography: "{typography.land-display}"
    padding: "64px 24px 40px"
  district-card:
    backgroundColor: "{colors.flag-green-deep}"
    textColor: "{colors.board}"
    rounded: "{rounded.stage}"
    width: "280px"
    height: "370px"
  ring-btn:
    backgroundColor: "{colors.board}"
    textColor: "{colors.flag-green}"
    rounded: "{rounded.pill}"
    size: "48px"
  ring-btn-hover:
    backgroundColor: "{colors.sun}"
    textColor: "{colors.ink}"
  ring-now:
    backgroundColor: "{colors.flag-green-deep}"
    textColor: "{colors.board}"
    rounded: "{rounded.pill}"
    padding: "2px 14px"
  land-cue:
    backgroundColor: "{colors.flag-green-deep}"
    textColor: "{colors.board}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "8px 16px"
  land-cue-hover:
    backgroundColor: "{colors.sun}"
    textColor: "{colors.ink}"
  gem-feature:
    backgroundColor: "{colors.flag-green}"
    textColor: "{colors.board}"
    rounded: "{rounded.stage}"
    padding: "20px 22px 22px"
  gem-row:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "14px 16px"
  gems-ground:
    backgroundColor: "{colors.sun-wash}"
    padding: "56px 24px"
  goal-fact:
    textColor: "{colors.flag-green}"
    padding: "16px 0"
  scroll-rail-strip:
    backgroundColor: "{colors.board}"
    textColor: "{colors.ink-2}"
    height: "34px"
---

<!-- Refreshed 2026-11-30 (second pass) from the shipped frontend/index.html, admin.html and officer.html. Changed: the palette is now the Bangladesh flag plus sunlight gold (flag green is the house colour and also marks hidden spots; flag red is the sun and food, with a darker red for small text; gold is sunlight and getting around; rani unchanged); colour tokens renamed to the code's canonical names (the code keeps --peacock, --parrot-ink, --enamel and --marigold-fill as aliases); the hover wash is now green-wash #EAF4EF; marigold-ink is #7A4D00; map V0 is flag green; the shell strip is gold-red-gold and the wordmark carries a red-sun logo; One Job Per Enamel and Neutral Data are replaced by The Flag Roles, Red Is The Sun, Gold Is Light and Green Data rules; the home tab gains a landing (flag-green hero with sun and a 3D district ring, cue, gems on sun wash, goal statement, scroll rail, reveal-on-scroll) with new land-display and section-head steps, a 10px "stage" corner and 3px keyline for its two big photo objects; the known-exceptions list adds the landing's off-scale sizes and colour drift. Captures in .impeccable/review/tabs predate the colour swap in places; the code is the source. -->

# Design System: TouristinBD

## Overview

**Creative North Star: "The Rickshaw-Panel Board"**

The site reads like a painted rickshaw backboard pinned to a white board, coloured by the Bangladesh flag. A flag-green name-board bar carries the wordmark (a red sun with gold rays and a green arc on a white tile) and the navigation; under it a single gold-red-gold strip runs the width of the page, the sun on the horizon. The home tab opens on a full-bleed flag-green field: a big Baloo line, a red sun disc behind it with faint gold rays, and a turning wheel of credited district photos. Every other tab opens with the same left-aligned page hero (a big Baloo question or title and a slate lede), and on the home search, Plan a trip, Compare, Search and Too crowded the tab's controls sit inside a green name-board with a petal row along its edges. Below comes a packed board of boxy tiles, each framed in a 2px ink keyline and topped by a painted band in its kind's colour with a row of white petals and dots. Colour has jobs: green is the house, red is the sun and food, gold is light and getting around, rani is venues.

The ground inside the tabs is plain white and the text is ink-black, so the flag colours carry the character without competing with the evidence. Density is moderate: tiles are compact, but every recommendation carries its proof (a traveller quote, its year, and a "See the review" link). The quote itself is the board's soft shape: a rounded speech card on quote paper, as if the traveller were speaking from inside the panel; in the Ask chat the traveller's own question takes the same soft shape in green. Photos show the place: credited Wikimedia Commons images sit on the district wheel, in tiles, carousels, itinerary stops, compare headers and the detail sheet, and a tile with no photo is still a complete tile. The landing is the one place the site moves on its own: the wheel turns, the sun sinks and swells as the page scrolls, and later sections rise in once. All of it stops for reduced motion. The site speaks plainly: ratings read "4.5 of 5", languages and sources are named in words, and no star glyph appears in text. It is light-only (`color-scheme: light`), uses two web font families and inline SVG, and loads its photos lazily with their space reserved.

It rejects the dark dashboard with an icon rail and four equal cards that it replaced.

**Key Characteristics:**
- White board ground, ink text, 2px ink keylines around every framed object; the landing opens on a full-bleed flag-green field.
- Flag colours bound to jobs: flag green for the house and hidden spots, flag red for the sun and food, sun gold for light and getting around, rani for venues.
- A painted band with a dot-and-petal border on every tile and itinerary day: the signature move.
- Baloo Da 2 for headings and names, Hind Siliguri for everything else; both carry Bengali.
- Near-square corners (4-8px) on every board object; review quotes and the user's chat message are the rounded speech cards, and chips and badges go fully round.
- Every photo credited in place: author, licence and a Wikimedia Commons link.
- Plain words over notation: "x.x of 5", "Bangla", "Google Maps".

## Colors

The Bangladesh flag and its sunlight on a white board: a green house colour, a red sun, gold light, held in check by ink and white. The code keeps older names as aliases (`--peacock` and `--parrot-ink` point at flag green, `--enamel` / `--enamel-ink` at the flag reds, `--marigold-fill` at sun deep); new work uses the flag names.

### Primary
- **Flag Green** (`flag-green`): the house colour. The shell bar, the landing field, every name-board control panel, primary buttons, links and "See the review", the detail-sheet header, the active row of the region tree, the focus ring, the input caret, the carousel scrollbar thumb and the browser theme colour. In content: the "you are here", "things to do" and hidden-spot bands, the "place", "something to do" and "lesser-known spot" search bands, itinerary day bands, the user's chat bubble, the compare "Best" pill and no-photo placeholder, the main bar fill, the gem feature panel, gem-row numerals and tags, and the live numerals in the goal facts.
- **Deep Flag Green** (`flag-green-deep`): the pressed/hover state of primary buttons and links, the label of the active tab and of primary buttons on a name-board, and the darker green behind district cards, the ring caption pill and the landing cue.
- **Green Mist Text** (`on-green`): secondary text on green inside the tabs (inactive tab labels, labels and status lines inside a name-board, counts in the active tree row).

### Secondary: the sun and its light
- **Flag Red** (`flag-red`): the sun. The landing sun disc, the centre of the shell strip, the logo's disc, the red dot of the landing's petal row, the active scroll-rail marker, and the food dot on kind chips. Fills and large shapes only, never small text.
- **Red Ink** (`flag-red-ink`): food lettering and small red text: the food band on tiles and in search, the speciality icon, error text, the connection-banner border, the listening mic, and the admin/officer error colour.
- **Sun** (`sun`): bright gold for light, never small text: the gold rays and glow of the landing field, focus rings and the front-card ring on the district wheel, the hover fill of ring buttons and the landing cue (with ink), and the large gem-feature numeral.
- **Sun Deep** (`sun-deep`): getting around. The band on tiles and search results (always with ink lettering and an inverted petal row), the kind-chip dot, the outer bands of the shell strip, the logo's rays, the text-selection colour, the offline dot in the status flag, and (at 35%) the highlight on matched words.
- **Sun Wash** (`sun-wash`): the warm ground that fades to white behind "Places most maps miss".
- **Sun Text** (`sun-text`): gold lettering on green (5.1:1): the live review count in the landing lede, the tags and "See the review" link in the gem feature.
- **Marigold Ink** (`marigold-ink`): the "waiting" or old badge and the itinerary warning border.

### Tertiary: venues
- **Rani Pink** (`rani` / `rani-ink`): places to eat (OpenStreetMap) on the home board and "where to stay" on the region page. `rani` is the chip dot and a name-board petal; `rani-ink` carries the band and the source-note link.

### Map visibility scale
A four-step scale from unknown to famous, used for gem markers and the map legend: V0 "On no map yet" (`flag-green`), V1 "Barely documented" (`parrot`), V2 "Somewhat known" (`vis-somewhat`), V3 "Famous" (`ink-2`). Darker green means more hidden; famous fades to slate. `parrot` also dots "where to go" on the region page. Legend dots carry a 2px ink ring; approximate locations are drawn with a dashed ring.

### Neutral
- **Board White** (`board`): the page ground and every tile, plate, tree, button and sheet surface; the ring buttons and gem rows on the landing.
- **Ink** (`ink`): body text, headings, every keyline, the selected chip fill, and the band of division cards.
- **Slate Ink** (`ink-2`): secondary text, meta lines, photo credits, unselected icons (about 8:1 on white), outline pills and coverage chips, the second bar fill, and the band of "tips", "review", "travel preference" and "review topic" tiles.
- **Board Mist** (`mist`): photo and thumbnail placeholders, bar tracks, the map ground, hover fill in menus and the phone tab bar.
- **Quote Paper** (`quote-paper`): the speech card behind review quotes and receipts, the speciality callout, the "covered" coverage chip, and the warning and success panels.
- **Green Wash** (`green-wash`): hover fill of ghost buttons, action and check chips, carousel buttons, region-tree rows, the mic button and primary buttons on a name-board; the leading cell in the compare table.
- **Soft Keyline** (`keyline-soft`): the 1px border around quotes and the speciality callout, the indent rule of the district list, the goal-fact dividers, and in-panel dividers (chat receipts and evidence).

### Named Rules
**The Flag Roles Rule.** Each colour means one thing, named by meaning: flag green is the house (shell, actions, controls, data marks, and the here / things-to-do / place / day bands) and also hidden spots, because the flag's field is the country the site helps people find; flag red is the sun and food; gold is sunlight and getting around; rani is venues (places to eat, where to stay). Because green does both jobs, a hidden-spot band and a "you are here" or "place" band share one hex; the label and icon tell them apart, so every green band names its kind in words. Ink and slate bands (division, tips, review, preference, topic) are neutral. Never use red, gold or rani as a general accent.

**The Red Is The Sun Rule.** Bright `flag-red` is a fill or a large shape: the sun disc, the strip's centre, the active rail marker, chip dots, petals. Any red that is text or a lettered band uses `flag-red-ink`.

**The Gold Is Light Rule.** Gold fills (`sun`, `sun-deep`) always carry ink lettering, never white. Small gold lettering on green uses `sun-text`; bright `sun` on green is only for rings, rays, hover fills and display-size numerals.

**The Dark Lettering Rule.** Bands that carry white lettering use the darker tones (`flag-green`, `flag-red-ink`, `rani-ink`, `ink-2`, `ink`). Getting around is the exception: its band is `sun-deep` with ink lettering, and its petal row is inverted to ink.

**The Green Data Rule.** Measures stay out of red, gold and rani: bars are flag green or slate, goal numerals are flag green, coverage chips are ink and slate outlines (dashed for no data), and the map's visibility scale runs from flag green (hidden) through pale greens to slate (famous).

### Known exceptions (debt)
These colour values ship but are not tokens; new work should use the token named instead.
- **#F2A20C** (old marigold) is still the gold petal in the name-board's petal row. Should be `sun-deep`.
- **#E3F1EA** colours the landing lede and the gem feature's meta and proof text, beside `on-green` #E3F1F6 in the tabs. Two mist tints for one job; should be one.
- **#FFE7A3** is the district-card meta line, beside `sun-text` #FFE08A. Should be `sun-text`.
- **#8A5600** is still `--warn` on admin.html and officer.html, while the public site's `marigold-ink` is #7A4D00.

## Typography

**Display Font:** Baloo Da 2 (weights 500-800, with Hind Siliguri, system-ui fallback)
**Body Font:** Hind Siliguri (weights 400-600, with system-ui, -apple-system, Segoe UI, Roboto fallback)

Both load from Google Fonts with their Bengali subsets, so Bangla reviews and names render in the same voice as English.

**Character:** Baloo Da 2 is round, warm and slightly hand-lettered, like the painted names on a rickshaw panel; Hind Siliguri is a plain, sturdy reading face that keeps quotes and meta lines calm.

### Hierarchy
- **Land display** (700, `clamp(2.5rem, 6vw, 4.6rem)`, 1.02, -0.02em): the single white line on the landing field ("Bangladesh, the way travellers wrote it").
- **Display** (700, `clamp(2.4rem, 5.6vw, 3.8rem)`, 1.15, -0.015em): the "Where are you?" question above the home name-board, over a 1.08rem slate lede held to 56ch.
- **Page hero** (700, `clamp(2.2rem, 5vw, 3.4rem)`, 1.15, -0.015em): the title that opens every other tab, with a 1.08rem slate lede held to 58ch.
- **Section head** (700, `clamp(2rem, 4.4vw, 3.2rem)`, 1.05, -0.015em): the landing's later sections ("Places most maps miss", "Most travel sites count stars. We read the words.").
- **Headline** (700, 1.5rem, 1.15): panel headings and the "near <place>" line above the board.
- **Title** (700, 1.3rem, 1.15): place names on tiles, gem rows, itinerary stops, quote cards and carousel headings; 1.1rem on search results; 1.08rem for names in row items.
- **Wordmark** (800, 1.45rem): the TouristinBD name in the shell bar.
- **Body** (400, 1rem, 1.55): reading text, chat messages and review quotes (receipts 0.9rem at 1.6). Ledes are 1.08rem.
- **Label** (600, 0.92-0.98rem): buttons, chips, tabs, selects and the landing cue. Region-tree rows are 500 at 0.95rem (600 for divisions and the active row), with tabular counts at 0.84rem.
- **Day band** (700, 1rem, 1.2): the day heading painted into an itinerary day band.
- **Band** (700, 0.84rem, letter-spacing 0.02em): the kind name painted into each tile band. Sentence case, never uppercase.
- **Caption** (400, 0.74-0.75rem, 1.35): photo credits under tile photos and in the photo strip.

Headings use `text-wrap: balance` and a slight negative tracking (-0.01em; -0.015em on display, page-hero and section heads; -0.02em on the land display). Counts use tabular figures.

### Known exceptions (debt)
The values below ship but sit off the steps above. New work should not reuse them; each should fold into a neighbouring step when its component is next touched.
- **1.9rem**: How it works stat numbers (`.stat .value`), the current region name (`.browse-title`), and now the district name on wheel cards (`.d-name`, 800). Nearest steps: headline 1.5rem or the section head.
- **0.8rem**: small outlined pills (tag pills, status badges, map badges, kind badges in search, the Best pill), photo credit lines (`.credit`) and the section names in the phone scroll strip. Nearest step: 0.84rem.
- **1.15rem**: the title in the detail-sheet header. Nearest step: title 1.3rem or 1.08rem.
- **0.88rem**: the footer owner line and the proof link in gem rows. Should be 0.9rem or 0.92rem.
- **1.25rem**: the wordmark on phones (760px and below).
- **0.7rem / 0.78rem**: the credit chip on district cards and the photo caption in the gem feature. Nearest step: caption 0.74rem.
- **1.02-1.12rem ledes**: the landing lede (1.12rem, 1.02rem on phones), the gems lede (1.06rem), the goal statement (1.1rem) and goal-fact text (1.05rem). Nearest step: lede 1.08rem.
- **Landing one-off sizes**: the gem-feature title `clamp(1.8rem, 3.4vw, 2.6rem)`, goal numerals `clamp(2rem, 4vw, 2.8rem)` (800) and gem-row numerals 2rem (800). Display-size numerals are part of the landing's voice, but they have no shared step yet.

### Named Rules
**The Two Families Rule.** Baloo Da 2 and Hind Siliguri are the only faces. Names, headings and big numerals in Baloo; every other word in Hind. The one sanctioned exception is the owners' admin page, which loads no web fonts (a test requires it) and so falls back to system-ui; it adds no third family.

**The Plain Words Rule.** Text says things the way a traveller would: ratings as "4.5 of 5" (one decimal), never "4.49/5" or a ★ glyph; language codes as names ("Bangla", "Banglish", "Bangla and English"); sources as names ("Google Maps", "Booking.com", "Visitors to this site"); "reviews", never "review(s)".

## Layout

A single centred column, max width 1180px, with 24px side padding (16px on phones) and 40px top / 72px bottom page padding (28px / 40px on phones). Every tab except home opens with the left-aligned page hero held to 760px (12px gap, 26px below it).

The home tab is a long landing, top to bottom: the full-bleed green hero (breaks out of the column to 100vw; its copy stays aligned to the 1180px column; 64px top, 40px bottom padding), the "Where are you?" display and name-board (56px top padding), the board of results, the full-bleed "Places most maps miss" band on sun wash (72px above, 56px padding, 4px ink top rule), and the goal section (72px above). The gems band is a two-column grid (1.15fr / 1fr, 22px gap): a sticky feature panel (top 96px) beside a numbered list of rows 12px apart. The goal section is two equal columns (28px / 56px gaps) of statement and facts, with the next-step buttons spanning both. At 760px both collapse to one column and the feature stops sticking.

The district wheel sits in a 440px stage with 1500px perspective: 12 cards of 280 × 370px on a 3D ring, with the controls centred beneath. At 760px and below the stage flattens into a scroll-snapped row of 76vw cards (max 320px, 330px tall) running edge to edge; the controls hide and swiping replaces them.

The scroll rail is a fixed column of four dots at the right edge (18px in, vertically centred) at 1280px and wider. Narrower, it appears only once the hero has scrolled past, as a 34px white strip of four equal section links pinned under the shell bar.

The board is a CSS grid of `minmax(260px, 1fr)` auto-fill columns with a 16px column gap and a 16px bottom margin per tile, packed with row spans on a 6px row track so tab order follows reading order. Search results use a `minmax(260px, 1fr)` auto-fit grid with 12px gaps. At 760px and below the board collapses to one column.

Itinerary days stack full width, 18px apart; each stop pairs a 96px thumbnail with its text (14px gap), stacking at 560px. The compare table scrolls sideways inside its own 2px ink frame. Carousels are a single scroll-snapped row of 240-280px cards with a 16px gap. The Explore-by-region page is a 270px sticky region tree beside a fluid main column, 28px apart; at 900px the tree folds behind a "Change region" ghost button.

Breakpoints observed: 1280px (scroll rail becomes the dot column), 1100px (live status flag hides), 900px (tab labels shorten; region tree folds), 760px (phone layout: bottom tab bar, full-width search plate, flat district row, one-column landing sections, bottom-sheet detail), 640px (map height 560px to 420px), 560px (itinerary stop thumbnails stack).

Spacing steps that recur: 4, 8, 12, 16 and 24px, with 10px for in-row gaps, 22px inside the name-board, share form and gem panels, and 56 / 72px between landing sections.

## Elevation & Depth

Depth comes from ink keylines and solid colour blocks, not from shadow. Every framed object carries a 2px ink border; the shell bar and the landing hero have a 4px ink bottom rule, and the gems band a 4px ink top rule. Shadows are faint and supporting on the board. The landing is the one place with real depth: the CSS-3D wheel, a sun glow, and dimmed far cards.

### Shadow Vocabulary
- **Tile hairline** (`box-shadow: 0 1px 2px rgba(20,24,31,0.08)`): resting board tiles.
- **Hover lift** (`box-shadow: 0 10px 22px -12px rgba(20,24,31,0.35)`): an interactive tile or search result under the pointer or holding focus, together with a 3px rise.
- **Floating layer** (`box-shadow: 0 18px 40px -18px rgba(20,24,31,0.3)`): the More menu and the detail sheet (backdrop ink at 45%).
- **District card** (`box-shadow: 0 22px 40px -18px rgba(0,0,0,0.6)`): cards on the wheel; the front card adds a 4px `sun` ring (`0 0 0 4px #FFC83D, 0 30px 50px -18px rgba(0,0,0,0.7)`), side cards dim to 82% brightness and far cards to 45% with less saturation.
- **Sun glow** (`box-shadow: 0 0 0 18px rgba(255,200,61,0.16), 0 0 120px 40px rgba(255,200,61,0.28)`): the halo around the landing sun only.

### Named Rules
**The Keyline Rule.** Separation is an ink line. A shadow never replaces a keyline; it only sits under one.

**The Lift Means Open Rule.** Only things that open something lift on hover (a 2-3px rise and a shadow, the photo easing to 1.04 scale). Tiles and results that only hold content stay still.

## Shapes

Boxy and near-square, like painted tin panels. Corners: 4px for buttons, tabs, region-tree rows, thumbnails and photo frames, the no-photo placeholder, bar fills, the close button and the rail labels; 6px for tiles, the search plate, ghost and carousel buttons, selects and inputs, the region tree, the chat window and bot bubble, itinerary days, the compare frame and the speciality callout; 8px for the name-board and gem rows; 12px only for the top corners of the phone bottom sheet. Chips, status badges, tag pills, coverage chips, the Best pill, gem tags, the ring caption, the landing cue and the rail dots are full pills (999px).

**The Stage Rule.** The landing's two big photo objects, the district cards and the gem feature panel, are heavier than board objects: a 3px ink keyline and 10px corners (`stage`). Nothing else takes this weight; the goal facts' 3px top rule is the only other 3px line.

**The Speech Card Exception.** Speech is the one deliberately soft shape. A traveller's words (review quotes, receipts, chat receipts) are a speech card with 14px corners and a 4px bottom-left tail (`border-radius: 14px 14px 14px 4px`) on quote paper inside a 1px soft keyline; a critical review uses a dashed keyline; inside the green gem feature the card turns white. The user's own question in the Ask chat is the mirror image: green, `14px 14px 4px 14px`. The bot's reply stays a boxy 6px panel. Tiles, buttons, the region tree and the board carousels' controls stay boxy.

Tiles and itinerary days clip their contents with `overflow: hidden`, and every internal division (band to photo, photo to body) is a 2px ink rule.

The dot-and-petal border (a tilted petal, a dot, a smaller dot, repeated) is the recurring ornament. It appears in painted bands and edges only: white petals in every tile and day band (inverted to ink on gold), a petal row along the top and bottom of every name-board, and once along the foot of the landing hero in sun gold, white and flag red. The shell strip under the bar is a plain gold-red-gold band (44 / 12 / 44%), not a petal row.

## Components

### Buttons
Solid, square-shouldered, and always at least 44px tall.
- **Shape:** gently squared (4px for primary, 6px for ghost).
- **Primary:** flag-green fill, white 600-weight label, 2px green border, 10px 20px padding, 44px minimum height. Used for Find, Explore by region and other committing actions.
- **Primary on a name-board:** inverted: white fill, deep-green label, 2px ink border; hover fills with green wash. Used for Plan, Compare, Search and Check.
- **Hover / Focus:** hover deepens to deep green; focus shows a 2px green outline at 2px offset. Inside a name-board every control's focus ring is 3px white at 3px offset. Disabled drops to 50% opacity.
- **Ghost:** white fill, ink label, 2px ink border, 58px tall beside the search plate (50px on phones), with a green inline SVG icon; hover fills with green wash. Used for "Use my location", "See every hidden place on the map", the goal section's secondary links and "Change region".
- **Link button:** a real `<button>` styled as underlined green text (1px underline, 3px offset, thickens to 2px on hover). Used for "See the review", "All n mentions" and entity names.

### Chips
Interactive chips are white pills with a 2px ink border, 40px tall, an ink 600-weight 0.92rem label and 14px side padding.
- **Kind chip (filter):** a 10px dot in the kind's fill (flag green, flag red, sun deep, rani; parrot for "where to go") and a tabular count. Selected inverts to ink with white text. Hover nudges up 1px. Disabled chips drop to 45% opacity.
- **Action chip:** a suggested question or quick pick; hover fills with green wash and nudges up 1px.
- **Check chip:** a travel-preference checkbox drawn as a pill; the real checkbox stays in the label, visually hidden; checked inverts to ink with white text (its sub-label turns on-green). The focus ring is drawn on the label.
- **Coverage chip:** a neutral outline pill (1.5px, 2px 10px padding, 0.9rem): covered is ink on quote paper, thin is ink on a slate outline, no data is slate with a dashed outline.
- **Status badge / tag pill:** a small outlined pill (1.5px border, 600 label, 1px 10px padding) on white: green for checked, ok, recent or "Local speciality", marigold-ink dashed for waiting or old, slate ink otherwise.
- **Gem tag:** a 0.84rem 600 pill with a 2px border in its own text colour, naming visibility ("On no map yet"): green on gem rows, sun-text on the green feature.

### Cards / Containers: the tile
- **Corner Style:** 6px, clipped.
- **Background:** board white.
- **Shadow Strategy:** tile hairline at rest; hover lift on interactive tiles.
- **Border:** 2px ink.
- **Structure:** painted band (30px, kind colour, inline SVG icon, kind name, petal row) / optional photo with credit caption / body (14px 16px 16px, 8px gaps) holding the title, meta line, the quote as a speech card, and the proof line.
- **Interactive tiles:** rise 3px with the hover-lift shadow on hover or focus-within (0.18s, `cubic-bezier(.2,.7,.2,1)`), photo eases to 1.04 (0.35s).
- **Home band kinds:** here and hidden spot (flag green), food (red ink), getting around (sun deep, ink lettering, inverted petals), places to eat (rani ink).
- **Region band kinds:** go (flag green), stay (rani ink), eat (red ink), do (flag green), getting there (sun deep, ink lettering), tips (slate ink), division (ink).

### Search result tile
The same boxy tile with a band naming what each result is: place, something to do and lesser-known spot (flag green), food (red ink), getting around (sun deep with ink lettering), and review, travel preference, review topic, town or district (slate ink). A result with a photo floats an 84 × 64 thumbnail to the right. A green 600 hint line names what clicking does; matched words are highlighted in sun deep at 35%. Results that open something lift; static results do not.

### Proof line
Every recommendation ends in a proof line: a wrapping row (4px 10px gaps, 0.85rem slate) carrying the year in plain words ("review from 2024") and a "See the review" link button in green at 0.92rem. On the green gem feature the line turns mist and the link sun-text. Where the review id is missing the link is left out, never faked.

### Review quote (speech card)
A `<blockquote>` on quote paper with a 1px soft keyline, 10px 14px padding and speech-card corners; 1rem body text at 1.55, in curly quotes, followed by the proof line. Receipts use the same card at 0.9rem / 1.6.

### Ask chat
A 440px scrolling chat window in a 2px ink frame (6px corners, 18px padding). The bot's reply is a plain boxy white bubble (2px ink, 6px, up to 82% wide); the user's message is a green bubble with white text and the mirrored speech-card tail. Receipts under a reply are speech cards with place, month, language name and "See the review". The composer is a 58px plate holding the input, a 44px mic button (red-ink fill while listening) and a 46px green send button.

### Row items
Inside a group tile, each entry is a row: an optional 64px thumbnail beside a 1.08rem Baloo name and a slate meta line, with the quote and proof beneath, divided by an 8% ink hairline.

### Itinerary day
A boxy day panel headed by a green day band (38px, white 1rem 700 Hind lettering and the white petal row), then a slate travel line and the stops: a 96px thumbnail, a 1.3rem Baloo name, meta, why line, speech-card quote and proof line. A marigold-ink bordered warning on quote paper flags limits.

### Compare table
A full-width table inside a sideways-scrolling 2px ink frame. Each place column opens with a 4:3 photo (up to 220px) or the solid-green no-photo placeholder. The leading value in each row is bold on green wash with a green outline "Best" pill; ties show no pill.

### Speciality callout
A quote-paper strip with a 1px soft keyline and 6px corners carrying an 18px red-ink dish icon and one line naming the local speciality.

### Carousel
A heading row (1.3rem Baloo title, previous/next buttons right) over a scroll-snapped track. Buttons are 44px boxy squares: white, ink icon, 2px ink keyline, 6px corners; hover green wash, press 0.96, dimmed to 35% at either end.

### Bars (How it works)
A 10px mist track with 4px corners and a fill in flag green, or slate for the second series. The admin and officer pages use the same green bar.

### Map
A 2px ink frame with 6px corners on a mist ground (560px, 420px at 640px and below). Gem markers fill with the visibility scale and are ringed in ink; dashed rings mark approximate locations. A slate legend and 40px pill-framed checkboxes (native box tinted green) filter by visibility.

### Inputs / Fields
- **Search plate:** a white plate, 2px ink border, 6px corners, 58px tall, with a slate magnifier, a 1.08rem 500 input and the primary Find button seated inside with a 5px inset. Placeholder #5B6575.
- **Focus:** on the name-board the plate takes a 3px white outline at 3px offset; the inner input a 2px green outline. Caret is green.
- **Select / text / number:** 44px tall, 2px ink border, 6px corners. Focus is a 2px green outline.
- **Error:** status text in red ink (white and bold on a name-board).

### Navigation
- **Desktop:** a sticky flag-green bar (60px): the wordmark with its sun logo left, labelled tabs right (Near me, Regions, Map, Ask, Plan a trip, More; 600, 0.95rem, on-green text, 44px, 4px corners, 18px SVG icons). Hover is a 12% white wash; the active tab becomes a white chip with deep-green text. "More" opens a white menu with a 2px ink border and the floating-layer shadow. A 4px ink rule and the gold-red-gold strip sit under the bar.
- **Phone (760px and below):** the bar slims to 54px and the tabs move to a fixed white bottom bar with a 2px ink top rule; the active item gets deep-green text and a 3px green top inset.

### Region tree
A white panel in a 2px ink keyline with 44px row buttons; hover green wash, the active row green with white text and on-green count, focus an inset 2px green outline.

### Name-board (signature)
The green control panel: 2px ink border, 8px corners, 22px padding (22px 14px on phones), with the petal row along its top and bottom edges. It holds the home search row and the form row on Plan a trip, Compare, Search and Too crowded. Labels and status text inside it are on-green; primary buttons invert to white and every focus ring is 3px white.

### Opening film (home, first screen)
The page opens on full-screen drone footage of Bangladesh (Wikimedia Commons, Nishaan Ahmed, CC BY 3.0), muted and looping only its clean middle (14s to 128s, skipping the source's caption and closing card), zoomed 1.36× to crop the letterbox bars baked into the file. A still of Nilgiri, Bandarban (Moheen Reeyad, CC BY-SA 4.0) sits underneath as poster and is the whole opening when motion is reduced, data saver is on, or the browser cannot play WebM VP9 or the QuickTime fallback. Over it: "Explore Bangladesh" in Baloo Da 2 800 at clamp(3.2rem, 9vw, 7.4rem), a centred one-line sub with the live review count in `sun-text`, two short columns at the foot on desktop, a pause/play ring button (WCAG 2.2.2), the credit pill and a "Scroll to explore" cue. A green-night shade (`rgba(3,30,22,…)`) darkens top and foot so white type holds. The footage stays full-bleed (no frame, no green showing around it): through a short 140vh pinned runway (125vh on phones) it zooms in slightly while the words fade and lift, then it scrolls away and the district wheel follows directly. The video only loads when it will play and pauses when off screen. Layout inspired by the community "Saudi Tourism Website" template's photo-first opening; none of its images or logos are used.

### Places travellers love (rounded photo wall)
On the `night` ground (#062A20, flag green at night), six of the most reviewed attractions with a free photo sit in a three-column masonry of 26px-radius boxes (spans 8/5/6/8/5/7 rows of 58px). Each box: cover photo under a green-night gradient, the name in Baloo Da 2 800 (clamp 1.6–2.15rem) and its district at the top, and at the foot a 46px gold rating disc with ink numerals, "Rated x.x of 5" and the review count. The whole box is a button that opens the place sheet (its reviews); the credit link sits top-right. Lift and 1.04 photo zoom on hover. Photos come from `boxPhoto()`, which prefers the place's main image and skips close-ups and archive scans (flowers, birds, 18xx/19xx scans). Two columns under 900px, one under 760px. Inspired by the template's "Best Destinations" grid.

### Closing banner
A 28px-radius, 3px-keylined photo banner (Ratargul Swamp Forest, Asad Uj Jaman Shuvo, CC BY-SA 4.0) with a left-to-right green-night shade, "Plan your trip through Bangladesh" at clamp(2.1rem, 4.6vw, 3.8rem) and an 88px circular arrow button that turns gold with ink on hover; it opens Plan a trip. Inspired by the template's closing "Explore" banner.

### Landing hero (home)
A full-bleed flag-green field with a 4px ink foot and the gold-white-red petal row 10px above it. Behind the copy, faint gold conic rays (12° repeat at 10% gold) and a gold glow rise from below, and a red sun disc (up to 560px, radial red with a gold halo) sits low behind the wheel. The white land-display line and a mist lede (live review count in sun-text) lead. As the page scrolls (`--hero-p` from 0 to 1) the sun sinks 38% and swells to 1.35×, the copy fades and lifts 40px, and the stage lifts 30px.

### District wheel (signature)
Twelve credited district photo cards on a CSS-3D ring. Each card is 280 × 370px, a 3px ink keyline and 10px corners over deep green, the photo cover-cropped under a dark-green gradient, with an 800 Baloo district name and a pale-gold meta line. A stretched button covers the card and opens that district's places; a small credit chip (author and licence, linked to Commons) sits top right above it. The front card takes a 4px sun ring; side and far cards dim. The ring turns 0.9s `cubic-bezier(.16,1,.3,1)`, advances itself every 3.8s (pausing on hover, focus, a hidden tab or the pause button) and can be dragged. Controls below: three 48px round white buttons with green icons (previous, pause / play, next; hover sun fill with ink icon and a 2px rise, focus 3px sun ring) and a deep-green caption pill naming the front district (polite live region). At 760px and below it becomes a swipeable scroll-snap row whose cards tilt up to 24° and shrink up to 12% by distance from centre; autoplay and controls are off.

### Landing cue
A deep-green pill (2px ink, 8px 16px, white 600 label, "Find what is near you") with a down arrow that bobs three times; hover fills with sun and ink. It scrolls to the name-board.

### Hidden places (gems band)
On the sun-wash ground: a sticky gem feature (flag green, 3px ink, 10px corners) with a 16:10 credited photo, a large sun numeral beside the name, a sun-text visibility tag, mist meta, a white speech card and the proof line; beside it, numbered gem rows (white, 2px ink, 8px corners, 14px 16px) with a 2rem green Baloo counter in the left column, a 1.3rem title, a green tag and slate meta, the quote, and an "All n mentions" link that opens the place.

### Goal facts
A list under a 3px ink top rule, rows divided by soft keylines: each fact leads with a display-size flag-green Baloo numeral fed live from the data, followed by one slate sentence.

### Scroll rail
Four 14px white dots with 2px ink rings, fixed at the right edge at 1280px and wider; the section name appears as a white label with an ink border on hover, focus or when current, and the current dot fills flag red and grows 1.35×. Narrower, once the hero has passed, it becomes a 34px white strip under the shell bar with four equal links and a 4px flag-red underline on the current one.

### Reveal on scroll
The gems and goal sections are visible by default. Only when motion is allowed and a section starts below the fold does script arm it (`reveal-armed` / `reveal-wait`): it waits 28px low, transparent and blurred 4px, then rises in once over 0.9s when it arrives (`reveal-in`).

### Reduced motion
Under `prefers-reduced-motion: reduce` the wheel does not autoplay (pause starts pressed), the hero's scroll transforms and the phone tilt are skipped, reveals are never armed, smooth scrolling becomes instant, the cue stops bobbing and all transitions collapse to 0.01ms.

### Detail sheet
One `<dialog>` shared by every tab: a 560px side sheet (2px ink left border, floating shadow) that becomes a bottom sheet at 760px (12px top corners, max 88vh). Its sticky header is green with a white title and a 44px close button on a 14% white wash; a credited photo carousel sits above the place card; loading shows a shimmer skeleton. Closing returns focus to the opener.

### Admin and officer pages
The owners' and officers' pages share the light tokens through a late alignment layer: white ground, ink text, slate secondary, flag-green accent, ok and bars, red-ink error, deep-green hover label, green-wash button hover, quote-paper soft panels. Cards, inputs and buttons take the 2px ink keyline with 6px corners and a 44px minimum. Officer loads Baloo Da 2 and Hind Siliguri; admin loads no web fonts.

### Footer
Left-aligned slate text at 0.9rem above a 2px ink rule, wrapping into a flex row with the project note left and the data-server and owner links right.

### Known exceptions (debt)
These ship but break a rule above; they are recorded so new work does not copy them.
- **Round ring buttons.** The wheel's 48px controls are circles, not boxy squares. Scoped to the district wheel; board carousels keep 44px boxy buttons.
- **Gem rows lift without opening.** A gem row rises 2px with the floating-layer shadow on hover, but only its "All n mentions" link opens anything (Lift Means Open).
- **Uppercase status flag.** The live status flag in the shell bar ("LIVE · UPDATED …", "CONNECTING…") is 0.75rem uppercase with 0.04em tracking, against the no-tiny-uppercase rule.

## Do's and Don'ts

### Do:
- **Do** give each colour one job by meaning: flag green for the house and hidden spots, flag red for the sun and food, gold for sunlight and getting around, rani for venues; name every green band's kind in words, since house and hidden spots share the hex.
- **Do** keep bright flag red to fills and large shapes, and use red ink (#C21830) for any red text or lettered band.
- **Do** letter gold fills in ink, and use sun-text (#FFE08A) for small gold lettering on green.
- **Do** letter bands in white on the darker tones (flag green, red ink, rani ink, slate, ink) and in ink on sun deep.
- **Do** frame every board object with a 2px ink keyline and near-square corners (4-8px); speech cards are the rounded exception, and only the landing's district cards and gem feature take the 3px / 10px stage weight.
- **Do** set every traveller quote as a speech card: quote paper, 1px soft keyline, `14px 14px 14px 4px` corners; the user's chat message mirrors it in green.
- **Do** end every recommendation with a proof line: the quote, its year in words and a "See the review" link.
- **Do** open every tab with the page hero (the home tab with the landing hero); where a tab's job starts from a form, put its controls in a green name-board, with primary buttons inverted to white and 3px white focus rings inside it.
- **Do** credit every photo where it appears: author, licence and a link to its Wikimedia Commons page, including on the district wheel and gem feature. Photos are lazy-loaded with their space reserved; a tile or stop with no photo is complete without one.
- **Do** use carousels for runs of places or photos: scroll-snapped, swipeable, with 44px boxy previous/next buttons that disable at the ends.
- **Do** keep buttons and rows at least 44px tall and chips at least 40px, keep the focus ring visible (2px green; 3px white on a name-board; 3-4px sun on the green landing), and keep text contrast at WCAG 2.2 AA or better.
- **Do** keep checkbox chips real checkboxes: hide the input visually, never remove it, and draw the focus ring on the label.
- **Do** write ratings as "x.x of 5" and name languages and sources in words.
- **Do** draw icons as inline SVG with `currentColor` strokes.
- **Do** keep board motion small (state changes 0.15s, chip nudge 1px, tile lift 3px at 0.18s, photo zoom 1.04 at 0.35s) and let the landing alone move at scale (ring turn and reveals 0.9s `cubic-bezier(.16,1,.3,1)`, scroll-linked sun); make content visible without script, and switch off autoplay, scroll transforms and reveals under `prefers-reduced-motion`.

### Don't:
- **Don't** put white text on the bright fills (flag red as small text, sun, sun deep, parrot, rani); they are for discs, dots, strips, markers, rays and petals.
- **Don't** colour bars, coverage chips or numerals with red, gold or rani; measures are flag green or slate, coverage is neutral.
- **Don't** add a third font family or swap in Inter; Baloo Da 2 and Hind Siliguri cover both scripts.
- **Don't** add a dark theme; the site is light-only (the green landing field is a surface, not a theme).
- **Don't** use shadows in place of keylines, or stack heavier shadows on resting tiles.
- **Don't** round tiles, buttons, the bot's chat reply, the region tree or board carousel controls to match the speech card; the soft shape belongs to speech alone.
- **Don't** lift things that do not open anything.
- **Don't** use emoji or text glyphs as icons, and don't put ★ in text.
- **Don't** spread the dot-and-petal border beyond the tile and day bands, the name-board edges and the one row at the foot of the landing hero.
- **Don't** set labels in tiny uppercase tracking; band and chip labels are sentence case.
- **Don't** reuse the off-scale sizes listed under Known exceptions in new work.
