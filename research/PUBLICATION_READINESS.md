# Research and publication readiness

Audit date: 6 December 2026. Subject: the IEEE-format draft of 4 December 2026, shared with the supervising professor for review and not
submitted to any venue ("TouristinBD:
Finding Hidden Destinations in Bangla, Banglish and English Traveller Reviews Where Topic-Level Long-Tail Mining
Fails"), and what a journal version would need. The draft was **not** changed. No number in it was
"corrected" to match the live database. No new annotation was created, and no AI output is presented here as a
human label.

Companion files: [TRACEABILITY_MATRIX.md](TRACEABILITY_MATRIX.md) (every claim → code → data → status),
[PAPER_SNAPSHOT.md](PAPER_SNAPSHOT.md) (the frozen dataset and how the live data moved away from it),
[README.md](README.md) (how to rerun everything).

---

## 1. Summary

**The professor-review draft is reproducible.** Every number checked could be traced to committed code and data. A
new, independent script recomputed 86 of the paper's figures from the frozen snapshot and all 86 match. That
includes the tier counts (6 / 28 / 81), which were rebuilt from scratch with the snapshot's own code. The
15,518 in the paper and the 15,466 on the live site are both correct; they describe different datasets
(PAPER_SNAPSHOT.md).

**It is not yet ready for a Q1 journal.** The main reasons are below. None of them means a number in the paper
is wrong; they are about what the numbers can support.

1. The headline finding, that topic-level long-tail mining finds nothing, holds under the paper's own measure
   of semantic difference (SDD) but **reverses** under the measure used by Zhang et al. (all 38 scarce topics
   become long-tail; E1, §4.1). The paper mentions an "adapted SDD" only in its limitations.
2. The number of topics is capped in code (40 non-Bangla, 20 Bangla). The paper does not say so, and the
   "39 topics at every corpus size" result follows from the cap (F1).
3. The human evidence for Track B is thin: one annotator for tiers and the discovery check, a 29-spelling
   resolution gold set written by the developers, and an AI-made reference for the reader comparison (Table V).
4. There are no baselines (LDA, BERTopic alone, an LLM alone) and no test outside this one dataset.

A journal version is realistic if the work in §10 is done. No venue or outcome can be promised.

---

## 2. What was checked and how

| Check | Tool | Result |
|---|---|---|
| Recompute the paper's numbers from the frozen snapshot | `research/verify_paper_numbers.py --tiers` (own statistics code: Wilson, Cohen, Fleiss, B-cubed, precision/recall) | **86 match, 0 differ**, 7 methodological findings |
| Freeze the experiment | tag `paper-ieee-2026-12-04` → commit `7aa9e6c` (4 Dec 2026, 21:35) | tag pushed to GitHub on 6 Dec 2026 (it is an annotated tag: its own id is `9e0134e`, the commit it points to is `7aa9e6c`) |
| Hash the inputs and outputs | `research/make_snapshot_manifest.py` → `paper_snapshot_manifest.json` | 61 files. The raw batches and every human label file are unchanged since; 18 derived files changed |
| Explain 15,518 vs 15,466 | git history, batch ledger, pipeline runs | YouTube relevance filter (−545), then two new batches (+199 YouTube, +294 Google Maps) |
| Was each setting fixed before the test labels? | git commit order | tier rules v2026.2 committed with a **blank** sheet at 17:27; labels at 20:03. Resolution weights in git since 6 Oct |
| Does the long-tail result depend on the SDD definition? | E1, `experiments/sdd_definitions.py` | yes (§4.1) |
| Do the tiers and gem ranking depend on the cut-offs and weights? | E2, `experiments/tier_sensitivity.py` | tiers moderately; gem precision does not (§4.2) |

How each number was obtained is marked in `results/paper_verification.json`: *recomputed* (from the rows),
*rebuilt* (the database was regenerated in a temporary worktree), *read* (taken from a saved report that cannot
be regenerated without torch or an LLM) or *counted*.

---

## 3. Findings

Findings F1–F6 come from the verification script. The others came up while tracing the claims.

| # | Finding | Effect on the paper | What a journal version should do |
|---|---|---|---|
| **F1** | `corpus_scaling.LARGE_CORPUS_MAX_TOPICS = 40` and `BANGLA_MAX_TOPICS = 20` reduce every BERTopic run with more than 2,000 reviews. 58 = 39 + 19, and the size test's "39 topics each time" is the cap. | The topic count and its stability are settings, not findings. Not disclosed. | State the cap. Report the uncapped topic count, and run the size test without the cap. |
| **F2** | The paper's SDD embeds the Gemini-written topic label with MiniLM and takes 1 − the highest similarity to a large topic. Zhang et al. use the mean c-TF-IDF dissimilarity to all other topics. | Under Zhang et al.'s measure, 38/38 scarce topics are long-tail (E1). The title's claim is definition-dependent. | Report both measures. Either argue why the label-embedding measure is the right one, or reframe the claim (§4.1). |
| **F3** | 11 of the 50 sampled topic–preference pairs are secondary links that the pipeline creates for close calls, but the evaluation scores them as a pipeline "no". | Counting them as "yes": P 0.688, R 0.500, F1 0.579 (paper: 0.875 / 0.318 / 0.467). The paper reports ranges for the 10 *tied* pairs, not this. | Report both scorings, and say which one reflects the deployed system. |
| **F4** | The resolution gold set has 35 spellings in 22 groups. 29 spellings occur in the corpus, and only 6 of the groups have more than one spelling. It was written by the developers. | "29 hand-made groups of spelling variants" overstates it. B-cubed 0.966 on mostly singletons says little about merging. | A larger gold set made by people who did not build the resolver, sampled from the 122 multi-spelling entities and the near-threshold pairs. |
| **F5** | The 26-place tier comparison needs three Bangla sheet names matched to entities by hand (documented in `docs/PAPER_RESULTS.md` §10). No committed script does it; the committed comparison file has 23 places. | Reproducible only with the documented matches (now in `verify_paper_numbers.py`). | Commit the matching as code and data. |
| **F6** | In the discovery check, 15 of the 27 "real" answers are "?b" (real, unsure of the district) and one answer is "?", which is not one of the sheet's codes. The committed sheet has the system's tier in a column next to each answer. | The paper says the annotator had not seen the tiers. That cannot be confirmed from the repository. | **Answered 6 Dec 2026:** the annotator states the tier column was not visible while labelling, so the check was blind as the draft says. The 15 "?b" answers (district unsure) remain; a second blind annotator (H2) is still needed for agreement. |
| F7 | 4,864 of the 14,841 topic-model reviews (32.8%) were HDBSCAN outliers moved to their nearest topic. The share is 52% for "Waterfalls and Parks Visits" and 60% for "Hotel Stay and Staff Service". | Table II mixes real cluster members with forced assignments. Not reported. | Report the outlier share per preference, or Table II without reassigned outliers. |
| F8 | 670 of the 676 YouTube comments were given the topic "Wildlife and Forest Exploration" by nearest topic, and 545 of the 676 were later judged not about the place. | They are counted in Table I, in the 31.9% language share and in Track B's input (7,630 mentions). The topic model (14,841 reviews) did not use them. | Use the filtered corpus or justify keeping them (PAPER_SNAPSHOT.md). |
| F9 | The size test fits one BERTopic model on all reviews with no Bangla/other split and no Gemini names. Its mean topic–preference similarity is 0.43, against 0.734 for the main model. | It tests a different configuration from Track A. | Run the size test with the Track A configuration. |
| F10 | The human gold set (3 annotators, 100 reviews → 90 with a majority) has only 8 FOOD spans, and Gemini was scored on 41 of the 90 reviews (the others on 89–90). | FOOD results and the Gemini row of the gold table rest on very few items. | Annotate more reviews (§10). Score every reader on the same reviews. |
| F11 | Table V compares the readers against a 40-review reference made by an AI assistant. The paper says so. | It measures agreement with another model, not accuracy. | Replace it with the human majority, or a new human reference. |
| F12 | `requirements.txt` is not pinned, and the topic model was last fitted on 25 Oct 2026 without recording library versions. | The topic model cannot be refitted to the same result with certainty. | Pin versions and refit in a recorded environment (§7). |
| F13 | The paper says "We store no personal data". The committed batches have no reviewer names, but `source_url` links each review to its public page (and so to the reviewer's profile), and the raw Apify exports kept on the developer's machine (`data/collected/`, git-ignored) contain reviewer names. | The statement is true of the repository, not of everything collected. | Reword. Delete or separate the raw exports after import (§9). |

Things that hold up well: the tier cut-offs were committed before the person's labels (git order checked); the
resolution weights were in git two months before the test; the topic–preference similarity, the two-way check,
the human agreement statistics, extraction counts, visibility, gem scores, tiers, the Banglish detector check and
the translation-loss figures all recompute exactly; and the paper already reports several weaknesses honestly
(weak lesser-known tier, extraction recall of 12–16%, the AI reference, the single annotator).

---

## 4. Experiments run during this audit

Both read the frozen snapshot only. They are sensitivity analyses, not searches for better settings: the
person's labels remain the paper's test labels, and the paper's numbers stay as they are.

### 4.1 E1: the long-tail rule under five SDD definitions

58 topics; scarcity at the paper's cut, min(2%, 0.5/|T|) = 0.862% (38 scarce topics), and at Zhang et al.'s 2%
(51 scarce topics). Long-tail = scarce and SDD > 0.6.

| SDD definition | Highest SDD among the 38 | Long-tail (paper's cut) | Long-tail (2% cut) |
|---|---:|---:|---:|
| Paper: Gemini label embedding, 1 − max similarity to an abundant topic | 0.479 | **0** | 0 |
| Zhang et al.: c-TF-IDF, mean dissimilarity to all other topics | 0.944 | **38** (11 Bangla) | 51 (17 Bangla) |
| c-TF-IDF, mean to others in the same language group | 0.859 | 38 | 51 |
| Review centroid, 1 − max similarity to an abundant topic | 0.078 | 0 | 0 |
| Review centroid, mean to all others | 0.146 | 0 | 0 |

**Reading.** c-TF-IDF vectors of small topics share few words with anything, so their dissimilarity is close to 1
almost by construction. That is a weakness of the original rule, and a fair point for the paper to make. But the
paper's alternative (embedding a one-line label) and the review-centroid versions all say "nothing is
semantically distinct". So the outcome is decided by the choice of representation, not by the data. A journal
version should present this as the finding: *Zhang et al.'s SDD flags every small topic, and embedding-based
SDDs flag none, so SDD alone does not identify a long tail in this corpus.* That is a defensible claim; "topic-level
long-tail mining fails" without the qualification is not.

### 4.2 E2: tiers and the gem score under other cut-offs and weights

* **Tier cut-offs**, one at a time and as a full grid of 144 settings: Cohen's κ with the person ranges from
  0.226 to 0.554 (paper: 0.479, median 0.453). The number of hidden gems stays between 4 and 6. **Gem precision
  is 1.00 in all 144 settings.** The popular cut at 5,000 Google reviews (the earlier v2026.1 value) would have
  given κ 0.554, higher than the paper's. That the developers moved away from it before labelling supports the
  claim that the cut was not tuned on the test labels.
* **Gem-score weights.** Rescoring from the stored terms reproduces the published scores (largest error
  5.5 × 10⁻⁵). Leaving out the hidden-ness term changes the top five the most (2 of 5 kept); leaving out
  distinctiveness or sentiment changes nothing in the top five. Across 1,000 random re-weightings around the
  declared weights (Dirichlet, concentration 20), the top five were identical 42% of the time, the mean top-five
  overlap was 4.31, the median Kendall τ 0.856, and Gangamati was first every time.
* **The tiers do not use the gem score.** The rules in `config/tier_rules.json` read Google review counts,
  visibility and the official lists only. The gem score orders lists inside a tier. A reader of the paper could
  assume otherwise; a journal version should say it plainly.

---

## 5. Human validation: what exists and what is missing

| Check | People | Items | Agreement | Gap |
|---|---|---|---|---|
| Topic–preference links | 4 project members, labelling separately | 50 pairs (40 decided by majority) | Fleiss κ 0.327 | Fair agreement only. The annotators built the system. |
| Gold set of spans | 3 project members | 100 reviews → 90 with a majority, 151 spans | token κ 0.405–0.414 | 8 FOOD spans; no ACCESS or TIP spans at all, though Track B extracts them |
| Tier labels | 1 project member | 44 places (26 scored) | — (single annotator) | No inter-annotator agreement possible |
| Discovery (is it real?) | 1 project member | 34 places | — | Blind (annotator's statement, 6 Dec; F6) |
| Banglish detector misreads | 1 project member | 12 texts | — | Small sample (the paper reports the interval) |
| Entity resolution | developers | 29 spellings | — | Not independent, mostly singletons (F4) |
| Reader comparison (Table V) | **AI assistant**, not people | 40 reviews | — | Not a human reference (F11) |

**Minimum for a journal version** (none of this has been done; it needs people, so it was not done in the audit):
two more annotators, not involved in building the tier rules, label the same 44 places and the same 34 discovery
places blind (system tier column removed), giving Fleiss κ and majority labels; a resolution gold set of about 150–200
spellings drawn from the 122 multi-spelling entities and from pairs scored between 0.6 and 0.8; and the human
span gold set extended to ACCESS and TIP, with at least 30–50 FOOD spans.

## 6. Extraction recall, baselines and generalisation

**Recall.** Against the human majority, the gazetteer reader finds 12% of the human spans (overlap recall 0.119,
precision 0.667) and 16% if the reviewed place is left out. For places alone, recall is 6%. The paper states this
(§V, "Gemini, the student model and the human gold set", and limitation 3). It matters more than the paper's emphasis suggests: the gem score counts mentions, so a
place that people write about in words the gazetteer does not know is under-counted. A journal version should
estimate how many of the 54 gem candidates and 6 gems would change if recall were higher; for example, by
rerunning the scoring with Gemini's grounded reports added to the gazetteer's mentions on the 1,202 reviews
Gemini read.

**Baselines (not run).** The paper lists LDA, BERTopic alone and an LLM alone as future work, as Zhang et al.
compared. For Track B, the obvious baselines are: popularity (fewest Google reviews), a translate-then-English-NER
pipeline (the translation-loss experiment already shows what it loses), and an LLM asked directly to name hidden
places from the same reviews. Without at least one baseline for Track B, a journal reviewer will not be able to
tell how much the gazetteer, resolution and visibility steps add.

**Generalisation (not tested).** One country, 116 places chosen by the developers, 94% Google Maps, 32 of 64
districts with no data. Options, cheapest first: a held-out set of districts collected after the rules were fixed;
a temporal hold-out (the 5–6 Dec batches postdate the rules: 294 new Google Maps and 199 YouTube reviews); or a
second low-resource setting (another South Asian language pair). The first two can reuse the existing pipeline.

## 7. Reproducibility and environment

* The paper's numbers recompute from a tagged commit without torch, a GPU or an API key (README.md).
* **Cannot be regenerated:** the BERTopic topics (needs torch; library versions not recorded), the Gemini topic
  names and preference hierarchy (non-deterministic LLM output; the saved JSON is the record), the Gemini review
  reading and the student model (LLM and GPU; the saved logs and `student_results.zip` are the record).
* The audit machine's versions (6 Dec 2026) are listed in README.md. They are **not** guaranteed to be the
  versions used on 25 Oct.
* For a journal version: pin `requirements.txt` (or publish a lock file), refit the topic model once in that
  environment, record the model revisions (Hugging Face commit hashes) and the Gemini model string and date, and
  tag the new snapshot before any analysis.
* The tag `paper-ieee-2026-12-04` exists only on this computer until it is pushed.

## 8. Related work and positioning

Citations below were checked during the audit at the link given; "found in search" means the record was seen in
a search result but the full text was not read.

| Work | Relevance | Checked |
|---|---|---|
| Zhang, Nguyen & Shimizu (2026), *J. Open Innov. Technol. Mark. Complex.* 12(2), 100757, doi:10.1016/j.joitmc.2026.100757 | The method Track A replicates (BERTopic + LLM, bidirectional validation, long-tail rule) | publisher page |
| Kim & Lee (2024), "POI GPT: Extracting POI Information from Social Media Text Data", ISPRS Archives XLVIII-4/W10-2024, 113, doi:10.5194/isprs-archives-XLVIII-4-W10-2024-113-2024 | LLM place extraction from social media text with expert annotation: the closest prior work for Track B's readers | publisher page |
| Bellogín, Dietz & Sánchez (2025), *Information Technology & Tourism* 27(1), doi:10.1007/s40558-024-00304-0 | Data characteristics and popularity bias in POI recommendation: the closest framing for "hidden gems" | IDEAS listing and preprint |
| BnSentMix (LoResLM workshop 2025, arXiv:2408.08964) | 20,000 Bengali–English code-mixed texts from Facebook, YouTube and e-commerce: the closest Banglish resource; could support a Banglish classifier (paper limitation 6) | ACL Anthology |
| GER-LLM (EMNLP 2025) | LLMs for geospatial entity resolution: related to the resolution step | found in search |
| An MDPI 2025 article using BERT and BERTopic on 228,062 Ctrip reviews | Recent BERTopic-on-destination-reviews work | found in search |
| LLM-enhanced BERTopic vs LDA and NMF on a tourism corpus (FAIA, 2025, doi:10.3233/FAIA250575) | A baseline comparison of the kind the paper lacks; corpus is scientific tourism articles, not reviews | found in search |

The paper's 28 references include the method sources (BERTopic, UMAP, HDBSCAN, Sentence-BERT, BanglaBERT, E5,
XLM-R, Fellegi–Sunter, B-cubed, Fleiss, Wilson, Efron) but no recent work on POI extraction, popularity bias in
tourism recommendation, or Bangla–English code-mixing. A journal version needs a related-work section that places
TouristinBD among these. The audit's searches were not exhaustive; a systematic search (Scopus or Web of Science,
2022–2026) is needed before submission.

**Positioning that the evidence supports.** (a) A replication of Zhang et al. in a multilingual low-resource
setting, showing the long-tail rule's outcome is decided by the SDD representation; (b) place-level discovery with
grounded extraction and an outside visibility signal, with high gem precision under every tier setting tested; (c)
measured translation loss for Bangla and Banglish reviews. (c) is the most self-contained result and is already
well measured.

## 9. Ethics and data rights

* **Collection.** Google Maps reviews were collected through Apify actors, Booking.com reviews likewise, YouTube
  comments through the YouTube Data API. Google Maps' and Booking.com's terms restrict automated collection and
  redistribution, and the YouTube API Services terms limit how long API data may be stored and require deletion
  on request. These are legal questions for the university, not something this audit can settle. **Get
  institutional advice before releasing the dataset or the review texts.**
* **Personal data.** Reviewer names and photos are not stored in the committed data. Each review keeps a
  `source_url`, which leads to the public review and its author. The raw exports on the developer's machine
  (`data/collected/`, not in git) do contain names. The paper's "We store no personal data" should be reworded
  (F13), and the raw exports should be deleted after import or kept in an access-controlled place.
* **Annotators.** All human labels came from the four project members (Farhan, Rifat, Unaiza, Yakin). No ethics approval was needed for that, but a
  journal will ask how annotators were chosen and whether they were blind (F6 was answered on 6 Dec: blind).
* **Harm to places.** The paper's fragility rule (protected areas and ECAs are never suggested as alternatives)
  is implemented and tested (`test_valve_officer.py`). The live site also leaves out places marked `sensitive`
  (added after the paper).
* **Release.** The safest public release is the derived data without review text: review ids, language labels,
  topic ids, mention offsets, entity tables, visibility, annotations and scripts, with the review text available
  on request under the platforms' terms.
* **AI use.** Gemini named topics and read reviews; an AI assistant made the Table V reference and helped write
  the software. The paper states the first two. Most journals now require an AI-use statement; a journal version
  should include one.

## 10. Recommended work before a journal submission

In order of value per effort. Items 1–4 need only the existing data and scripts; items 5–8 need people.

| # | Work | Needs | Answers | Status (6 Dec, evening) |
|---|---|---|---|---|
| 1 | Disclose the topic caps and report the uncapped run; rerun the size test with the Track A configuration | torch machine (Colab), ~1 day | F1, F9 | **Done**: E9, on GitHub Actions (CHANGES_FROM_DRAFT §4c) |
| 2 | Report E1: both SDD definitions and the reframed claim | text only (results exist) | F2 | **Done** in CHANGES_FROM_DRAFT §1; to be written into the journal manuscript |
| 3 | Report both scorings of the secondary links; outlier shares per preference; corpus with and without off-topic YouTube | existing data, ~1 day | F3, F7, F8 | Partly: both scorings in CHANGES_FROM_DRAFT §6; without the reassigned outliers in E8 (b) |
| 4 | Pin the environment, refit once, tag a new snapshot; commit the 3 hand matches as data | ~1 day | F5, F12 | Pending: the journal snapshot (E9 records its library versions) |
| 5 | Two more blind annotators for the tier labels and the discovery check | 2 people × ~3 hours | F6, single-annotator limitation | Materials ready (H1, H2 in `annotation/`); people needed |
| 6 | Larger, independent resolution gold set (150–200 spellings) | 2 people × ~4 hours | F4 | Materials ready (H3, 192 pairs); people needed |
| 7 | Extend the span gold set (FOOD, ACCESS, TIP; same reviews for every reader); replace the AI reference in Table V | 2–3 people × ~6 hours; Gemini calls for the uncovered reviews (**paid**, ask first) | F10, F11 | Pending: the span tool needs ACCESS and TIP (H4); paid part needs approval |
| 8 | At least one Track B baseline (popularity, translate-then-NER, or LLM-direct) and one Track A baseline (LDA) | 2–3 days; the LLM baseline costs Gemini quota (**paid**, ask first) | baselines | **Done** for LDA (E5) and popularity (E6); LLM-direct pending (paid) |
| 9 | Hold-out evaluation on reviews collected after the rules were fixed | existing 6 Dec batches, ~1 day | generalisation | **Done**, weak: E7 (two days of new reviews, same places) |
| 10 | Systematic related-work search; ethics and data-rights advice from the university | library access; supervisor | §8, §9 | Started: 18 checked candidates (private notes); systematic search and university advice pending |

Nothing in this list requires changing the professor-review draft, which stays as it is for comparison. The journal
version is a new manuscript with its own frozen snapshot (see research/VERSIONS.md).

## 11. Target journals (rankings checked on 6 December 2026)

The figures are SCImago's (Scopus data as of March 2026; 2025 is the latest year). SCImago refuses automated
reading, so its pages were read through a search index, not opened directly: **confirm each figure in a browser
before choosing** (about a minute per journal), and in Journal Citation Reports through the university library if
the department counts JCR quartiles rather than SCImago's.

| Journal | SJR 2025 (2024) | Quartiles shown by SCImago | Fit |
|---|---|---|---|
| **Information Technology & Tourism** (Springer) | 1.876 (1.604) | Q1 in 2024 in all three of its categories (Tourism, Leisure and Hospitality Management; Information Systems; Computer Science Applications); best quartile Q1 in 2025, 13th of 156 in Tourism, Leisure and Hospitality Management | The closest scope: information technology in tourism, technical and social-science papers both accepted, double-blind review. Bellogín et al. (2025) published related work there |
| **Information Processing & Management** (Elsevier) | 1.845 (2.062) | Q1 in 2025 in Computer Science Applications, Information Systems, Library and Information Sciences, Media Technology, and Management Science and Operations Research | The methodological finding (a topic-level long-tail rule that measures review counts) is its kind of contribution; the highest bar here |
| Expert Systems with Applications (Elsevier) | 1.939 | Q1 in 2025 in Artificial Intelligence, Computer Science Applications, Engineering (miscellaneous) | Applied AI systems with evaluation; a very large journal |
| IEEE Transactions on Computational Social Systems | 1.220 (1.257) | Q1 in 2025 in Social Sciences (miscellaneous); Q1 in Modeling and Simulation and in Human-Computer Interaction in recent years | The social-computing angle: translation loss, gaps in what platforms cover |
| IEEE Access | 0.884 | Q1 in 2025 in Computer Science, Engineering and Materials Science (each "miscellaneous") | Broad and fast; fully open access, so the authors pay an article fee |
| Language Resources and Evaluation (Springer) | 0.574 | Q1 in Linguistics and Language (2019–2025) and Library and Information Sciences; Q2 in Computer Science Applications | Only if the paper centres on the annotated Bangla/Banglish resource, which the platforms' terms restrict (§9) |

**Recommendation.**

1. **First choice: Information Technology & Tourism.** It is the closest fit, Q1 in every category SCImago lists
   for it, and the contribution the evidence now supports is of its kind: in a multilingual, low-resource
   setting, topic-level long-tail detection measures how many reviews a place has (E1, E3, E8); place-level
   discovery with grounded extraction and an outside visibility signal, compared with popularity baselines (E6);
   measured translation loss for Bangla and Banglish.
2. **If the human checks come out strong: Information Processing & Management.** A higher bar and a more
   methodological readership; it would need H1, H3 and H5 complete and a systematic related-work search.
3. **Alternatives:** IEEE Transactions on Computational Social Systems, or Expert Systems with Applications.

Not first choices: IEEE Access (an article fee, and the breadth gives the paper no natural readership) and
Language Resources and Evaluation (it would need the annotated reviews released, which §9 advises against for
now). Before submitting anywhere: H1 and H5 at least, the data statement (§9), an AI-use statement, and the
systematic related-work search (item 10). No journal's decision can be predicted from these figures, and the
category a journal is Q1 in is not always the one a paper is judged in.

## 12. Scorecard B as audited on the morning of 6 December

Kept as the audit found it. The current research scorecard is in
[docs/FINAL_ASSESSMENT_2026-12-06.md](../docs/FINAL_ASSESSMENT_2026-12-06.md) §2.

Scale: 5 = ready for a Q1 journal as is; 4 = minor work; 3 = clear gaps that can be fixed with existing data;
2 = gaps that need new evidence; 1 = missing.

| Area | Score | Evidence |
|---|:-:|---|
| Reproducibility of reported numbers | **4** | 86 of 86 recomputed or rebuilt from a tagged snapshot; topic model and LLM steps are records, not reruns; versions unrecorded (F12) |
| Separation of experiment and live data | **4** | snapshot tagged, hashed (61 files), explained (PAPER_SNAPSHOT.md); tag not yet pushed |
| Pre-registration of settings | **4** | tier rules and resolution weights committed before the test labels (git order) |
| Method disclosure | **3** | topic caps, SDD variant, secondary-link scoring, outlier share not stated (F1–F3, F7) |
| Validity of the headline claim | **2** | the long-tail result reverses under Zhang et al.'s SDD (E1); needs reframing |
| Human validation | **2** | single annotator for tiers and discovery; developer-made resolution gold; AI reference in Table V (F4, F11); the discovery check was blind (F6, answered) |
| Extraction evaluation | **2** | honest, but recall 12–16% against people and only 8 FOOD spans (F10) |
| Robustness and sensitivity | **3** | E2: gem precision 1.00 in all 144 settings, κ 0.23–0.55; E1: Track A fragile |
| Baselines | **1** | none run (item 8) |
| Generalisation | **1** | one country, convenience sample, no hold-out (item 9) |
| Related work and positioning | **2** | 28 references, few recent ones in the closest areas (§8) |
| Ethics and data rights | **2** | fragility rule implemented; platform terms and the personal-data statement need attention (§9) |

**Overall.** As a conference-style draft: sound, honest about most of its limits, and reproducible. For a Q1 journal:
not ready today. Items 1–4 and 9 can be done with what exists. Items 5–8 need more people and some paid LLM
calls. After them, a submission to a journal such as IEEE Access or Information Technology & Tourism would be
reasonable; acceptance cannot be guaranteed.

---

### Sources

- Zhang, Nguyen & Shimizu (2026): [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S2199853126000430)
- IEEE Access SJR 2024: [IEEE Access bibliometrics](https://ieeeaccess.ieee.org/about/bibliometrics/)
- POI GPT (2024): [ISPRS Archives](https://isprs-archives.copernicus.org/articles/XLVIII-4-W10-2024/113/2024/)
- Bellogín, Dietz & Sánchez (2025): [IDEAS/RePEc](https://ideas.repec.org/a/spr/infott/v27y2025i1d10.1007_s40558-024-00304-0.html), [preprint](https://repositorio.comillas.edu/jspui/bitstream/11531/97716/2/IIT-25-007R_preview.pdf)
- BnSentMix: [ACL Anthology](https://aclanthology.org/2025.loreslm-1.4), [arXiv](https://arxiv.org/html/2408.08964v3)
- GER-LLM (found in search): [EMNLP 2025 PDF](https://aclanthology.org/anthology-files/pdf/emnlp/2025.emnlp-main.1186.pdf)
- BERTopic on Ctrip reviews (found in search): [MDPI](https://mdpi.com/0718-1876/20/1/22)
- LLM-enhanced BERTopic in tourism (found in search): [SAGE/FAIA](https://journals.sagepub.com/doi/reader/10.3233/FAIA250575)
- Expert Systems with Applications and Information Processing & Management (secondary): [scijournal.org ESWA](https://scijournal.org/expert-syst-appl), [researcher.life IP&M](https://researcher.life/journal/information-processing-management/4555)
- IEEE TCSS (secondary): [scijournal.org](https://scijournal.org/ieee-transactions-on-computational-social-sys)
- SCImago pages, read through a search index on 6 Dec 2026 (the site refuses automated reading):
  [Information Technology and Tourism](https://www.scimagojr.com/journalsearch.php?q=21100304858&tip=sid&clean=0),
  [Information Processing and Management](https://www.scimagojr.com/journalsearch.php?q=12689&tip=sid&clean=0),
  [Expert Systems with Applications](https://www.scimagojr.com/journalsearch.php?q=24201&tip=sid),
  [IEEE Transactions on Computational Social Systems](https://www.scimagojr.com/journalsearch.php?q=21100364916&tip=sid&clean=0),
  [IEEE Access](https://www.scimagojr.com/journalsearch.php?q=21100374601&tip=sid&clean=0),
  [Language Resources and Evaluation](https://www.scimagojr.com/journalsearch.php?q=145663&tip=sid)
- Information Technology & Tourism, aims and scope: [Springer](https://link.springer.com/journal/40558/aims-and-scope)
