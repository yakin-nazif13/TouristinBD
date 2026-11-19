# Gold set: annotation guidelines

The gold set is the answer key for the paper. Every extractor (the engine, the
translation baseline, standard NER, the LLM) is scored against what you mark here.
That only works if your marks are **yours alone** and **consistent**, so please read
this once fully before starting, and keep it open while you work.

You will see real reviews in Bangla, Banglish, English and mixed text. For each one,
mark every **place**, **food** and **activity** it names. That is the whole task.

## Rules

1. **Work alone.** Do not discuss any review until you have both finished the
   100 shared reviews. Afterwards, disagreements are settled separately; never edit
   your own file to match someone else's.
2. **No AI tools.** No ChatGPT, Gemini, Claude or translation apps. The LLM is one of
   the systems being measured.
3. **Don't look at the engine.** Don't open `data/phase4_*`, the website's Discoveries,
   Gem map or Explore tabs, or the place cards while annotating. They show the
   engine's answers.
4. **When unsure, decide anyway and write a note.** The notes explain disagreements
   later.
5. Take breaks. About 30–60 seconds per review; each of you has 275 reviews, so plan
   on roughly 3–4 hours in several sittings. Everything saves as you go.

## The three types

### PLACE: a named location a visitor could go to

Mark it if it has a **name** and you could travel to it.

| Mark | Don't mark |
|---|---|
| Kuakata, কুয়াকাটা, Cox's Bazar, Sajek | the beach, the hotel, সমুদ্র সৈকত |
| Laboni Beach, Kuakata Sea Beach | "a small island nearby" |
| নীলগিরি, Nilachal, Golden Temple | Bangladesh, Bangla (the country or language) |
| Gangamati, গঙ্গামতির চর, Fatrar Chor | tea garden, waterfall, ঝর্ণা (no name) |
| a named hotel, resort, restaurant, shop: Hotel Sea Crown, Pan Pacific | the restaurant, a local shop |
| districts, towns, upazilas, rivers, hills: Bandarban, Padma, Kaptai Lake | directions alone: north side, ঘাটে |

- **Foreign places**: don't mark them ("better than Maldives"). If you can't tell
  whether a place is in Bangladesh, mark it and add a note.
- **The reviewed place**: the page tells you which place the review was written about.
  If a PLACE span *is* that place, or a short form of it (a review of "Kuakata Sea
  Beach" saying "Kuakata"), tick **the reviewed place** (or press `R`). Mark it either
  way; the tick lets us measure how the engine handles a review naming its own place.

### FOOD: a specific dish, sweet, drink or local product you eat

| Mark | Don't mark |
|---|---|
| shutki, শুটকি, ilish, ইলিশ, chingri | food, খাবার, lunch, breakfast, snacks |
| bamboo chicken, কটকটি, Kushtia kulfi, roshmalai | the restaurant's name (that is a PLACE) |
| seven-layer tea, ডাব, coconut water, fuchka | "tea garden" (not food), "fish market" |
| pitha, ভর্তা, biryani, khichuri | "spicy", "delicious", price words |

Mark **tea** or **চা** as FOOD when someone drinks it, not in "tea estate" or "tea garden".

### ACTIVITY: a specific thing to do there

| Mark | Don't mark |
|---|---|
| boat ride, নৌকা ভ্রমণ, trekking, hiking | visit, go, ঘুরতে যাওয়া, travel, tour |
| swimming, kayaking, camping, bird watching | enjoy, relax, spend time, আড্ডা (unless clearly an activity) |
| সূর্যাস্ত দেখা, sunrise watching, fishing | "nice place for family" |
| shopping, photography, cycling, horse riding | "good for picnic" → **mark "picnic"** (a thing you do) |

Transport used only to get there (bus, CNG, launch) is **not** an activity. A boat
ride taken *for fun* is.

## Boundaries

- **Mark every occurrence.** If "Kuakata" appears three times, mark all three.
- **Mark the longest name**, not a part of it: "Kuakata Sea Beach" as one PLACE, not
  "Kuakata" inside it. "Rangamati Hanging Bridge" is one PLACE.
- **Lists are separate spans**: "Kuakata, Kotka and Kochikhali" → three PLACEs.
- **Leave out Bangla case endings where you can**: সাজেকে → mark সাজেক; বান্দরবানের →
  বান্দরবান; আলুটিলায় → আলুটিলা. Selecting part of a word is fine. If you slip, it is
  not fatal: the scorer also reports a relaxed match on overlap.
- **Leave out** "the", "a", and surrounding punctuation (the tool trims spaces and
  punctuation automatically). Keep "'s" when it is part of a name (Cox's Bazar).
- **Misspellings are marked as written**: "Kuakta", "Guliyakhali", "Shajek" are PLACEs.
- **No overlaps.** One stretch of text gets one type. If a name is both a place and a
  food ("Kushtia kulfi"), mark the whole as FOOD; the place in it is part of the dish's
  name.

## Skipping

Skip only if the review is unreadable, not a review (spam, an ad, a phone number), or in
a language you can't read. Write the reason in the note. A review that is readable but
names nothing is **not** a skip: press **Done** with no spans. That answer matters as
much as any span.

## How to run it

Pull the latest `main` first.

```
.venv\Scripts\python.exe scripts\gold_set.py --annotate --annotator yourname
```

A browser tab opens at `http://127.0.0.1:8765/`. Select words with the mouse
(double-click selects one word), then press:

| Key | Does |
|---|---|
| `1` or `P` | mark the selection as PLACE |
| `2` or `F` | FOOD |
| `3` or `A` | ACTIVITY |
| click a highlight, then `R` | toggle "the reviewed place" |
| click a highlight, then `Del` | remove it |
| `Enter` | Done: save and go to the next unfinished review |

**Or in a terminal** (e.g. VS Code's, Ctrl+`). Same reviews, same file, so you can
switch between the two:

```
.venv\Scripts\python.exe scripts\gold_terminal.py --annotator yourname
```

Every word is shown with a number. `p 12` marks word 12 as a PLACE, `f 3-4` marks
words 3 to 4 as a FOOD, `a 7` an ACTIVITY. `p 12~` marks word 12 without its Bangla
ending (it asks when the split is unclear), and `p Kuakata` marks every unmarked
occurrence of that text. `r 2` toggles "the reviewed place" on span 2, `d 2` deletes
it, `u` undoes. `n` adds a note, `s` skips, **Enter saves as Done**, `b` goes back,
`q` quits. Type `?` for the full list.

Every Done is written straight to `data/gold/annotations/yourname.jsonl`. You can stop
any time (Ctrl+C in the terminal) and pick up where you left off. Check progress with:

```
.venv\Scripts\python.exe scripts\gold_set.py --status
```

When you finish, commit **only your own file**:

```
git add data/gold/annotations/yourname.jsonl
git commit -m "Gold set annotations: yourname"
git push
```

## After both of you finish the shared reviews

```
.venv\Scripts\python.exe scripts\gold_agreement.py
```

This writes `data/gold/gold_agreement_report.md`: token-level Cohen's kappa with a 95%
bootstrap interval, span F1 (strict and relaxed) by type and by language, and the list
of reviews to adjudicate. Report the numbers whatever they are.

## How the sample was drawn (for the methods section)

`scripts/gold_set.py --build-pool`, seed 42: 450 reviews from the 14,841-review corpus,
stratified by language label (Bangla 150, English 150, mixed 75, Banglish 75) and spread
across places in turn so no venue dominates (116 places covered). Banglish and mixed text
are over-represented on purpose; Banglish is capped by the 92 texts in the whole corpus.
Reviews under 20 or over 1,500 characters are excluded; the exact counts per stratum are
in `data/gold/gold_pool_report.json`. 100 reviews (25 per language) are annotated by both
annotators; the other 350 are split evenly within each language. Each annotator sees
their reviews in a different, reproducible order. The text shown is exactly the text the
extractors read, so offsets compare directly.
