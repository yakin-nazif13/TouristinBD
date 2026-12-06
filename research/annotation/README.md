# Human checks H1–H5: how to run them

These are the blind human checks planned in [../PREREGISTRATION.md](../PREREGISTRATION.md) (section "Human
validation"). People answer the same questions the system answers, without seeing the system's answers, and
the system is then measured against the people. **No AI output is ever used as a label.**

| Task | Question | Items | Time per person |
|---|---|---|---|
| H1 | How well known is each place? (popular, lesser known, hidden gem) | the draft's 44 tier places | about 25 min |
| H2 | Is it a real place, and in which district? | the draft's 34 published places | about 15 min |
| H3 | Do two spellings mean the same place (or food, or activity)? | 192 pairs: one per multi-spelling entity (122), 45 near misses, 25 near merges | about 45 min |
| H4 | Mark places, food, activities, access and tips in reviews | **not ready yet**, see below | |
| H5 | Is each small topic a shared interest, one place, or noise? | the 38 small ("scarce") topics and 15 large ones as controls | about 50 min |

About 2 hours 15 minutes per person for H1, H2, H3 and H5.

## Files

| File | What it is |
|---|---|
| [GUIDELINES.md](GUIDELINES.md) | What the annotators read; copied into every kit |
| `make_kits.py` | Builds one kit per annotator from the frozen snapshot |
| `score_annotations.py` | `collect`: checks the returned sheets and saves the answers; `score`: the agreement and the comparisons with the system |
| `labels/` | The human labels (answers only, no review text, no notes): committed once collected |
| `kits/`, `returned/` | Local only, **never committed**: the kits and the filled sheets quote reviews |

## Who can annotate

* At least **three people**, the same people for every task if possible. More people give narrower intervals.
* People who know travel in Bangladesh and read both Bangla and English (H3 and H5 mix the two).
* Not someone who has seen the system's answers: not the developers, and not the draft's annotator, whose
  labels are kept as they are and compared with the new ones.
* Tell each person, before they start, what the work is for: their answers are published as research labels
  under a code (A1, A2, ...), never under their name, and they may stop at any time. Ask whether your
  university needs ethics approval or a waiver for this kind of task before you start.

## Steps

From the repository root, with the project's environment (`pip install -r requirements.txt`; torch is not
needed) and the snapshot tag (`git fetch --tags`):

1. **Give each person a code** (A1, A2, A3 ...). Keep the list of who is who **outside** the repository.
2. **Build the kits:**
   ```bash
   python research/annotation/make_kits.py --annotators A1,A2,A3
   ```
   This takes about a minute (H3 re-runs the draft's spelling resolver in a temporary copy of the snapshot).
   Each person gets `research/annotation/kits/<code>/`: send them their own folder as a zip. Everyone gets the
   same items in a different order; nothing in a kit shows the system's answer, a topic's name or its size.
3. **Collect the sheets** into `research/annotation/returned/<code>/` under the same file names
   (`h1_tiers.csv`, `h2_places.csv`, `h3_spellings.csv`, `h5_topics.csv`), then check them:
   ```bash
   python research/annotation/score_annotations.py collect
   ```
   It lists blank answers, answers it does not recognise and rows that do not belong. **Never correct an
   answer yourself**: send the person the list, ask them, put their corrected sheet in place of the old one,
   and run `collect` again. Spelling variants (`Lesser-known`, `Yes`, `Don't know`) and sheets saved by Excel
   with semicolons are understood. The answers go to `research/annotation/labels/`.
4. **Score:**
   ```bash
   python research/annotation/score_annotations.py score
   ```
   This writes `research/results/h_annotation_scores.json` and `.md` in about a minute.
5. **Commit** `research/annotation/labels/` and the two result files. Never commit `kits/` or `returned/`.

## What the scores mean

* **Krippendorff's alpha** (nominal), with a 95% bootstrap interval over items: agreement between the people,
  corrected for chance. "Don't know", "can't tell" and blanks count as missing. Alpha is low when almost every
  answer is the same (for example every place in H2 is real) even if the people rarely disagree, so the share
  of agreeing answer pairs is reported next to it.
* **Reference answer**: for each item, the majority of the people who answered it (none on a tie).
* **H1**: the system's tier against the reference on the places the system has a tier for (matched to the sheet's
  names exactly as the draft did), and the draft annotator's tiers against the same reference.
* **H2**: the share of places that are real by the reference, with a Wilson interval; the districts people gave
  against ours (old and new official spellings, such as Chittagong and Chattogram, count as the same; the rest
  are listed for a person to check).
* **H3**: the system's merges against the reference: precision, recall and F1 over the judged pairs, B-cubed over
  the spellings in them, and the three kinds of pair separately.
* **H5**: the reference answer for the small topics and the controls, and for each definition of the semantic
  difference degree the AUC for telling a shared interest from a single place or noise. Also, marked as
  exploratory, E8's automatic "bound to one place" flag against the people's "single" answers.

## H4 is not ready yet

H4 asks for spans of five kinds (PLACE, FOOD, ACTIVITY, ACCESS, TIP) in at least 150 reviews, the same reviews
for every annotator. The span tool (`scripts/gold_set.py`, `SPAN_TYPES`) knows only the first three kinds, so it
has to be extended to ACCESS and TIP, and the review sample drawn, before H4 can start. Its measures are
planned already: token-level kappa and span F1 between annotators.
