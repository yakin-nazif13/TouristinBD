# Versions of the TouristinBD research

Three things must never be confused: the draft the professor reviewed, the experiments run after it, and the
journal manuscript. Each has its own record. A result is never overwritten by a later run: new runs write new
files, and every result file says which data it read.

## 1. The professor-review draft (4 December 2026)

| | |
|---|---|
| Status | IEEE conference format; shared with the supervising professor for academic review. **Not submitted to any conference or journal.** |
| Code and data | tag `paper-ieee-2026-12-04` = commit `7aa9e6c` (pushed to GitHub on 6 Dec 2026) |
| File hashes | `research/paper_snapshot_manifest.json` (61 files; raw batches and human labels unchanged since) |
| Manuscript source | `paper/` on the project laptop. It is kept out of this public repository on purpose (`.git/info/exclude`). Its own private history is `paper/.git`: commit 1 = the zip of 21:48 (`TouristinBD_paper.zip`), commit 2 = the local copy of 22:35 (one sentence differs), tag `professor-review-2026-12-04` |
| Reproduction | `python research/verify_paper_numbers.py --tiers` → `research/results/paper_verification.json` (6 Dec: 86 match, 0 differ, 7 findings) |
| Rule | never edited. If its source differs from what the professor received, the received version is added to `paper/` as a new commit, not written over the old one. |

## 2. Experiments after the draft (from 6 December 2026)

Scripts in `research/experiments/`, results in `research/results/`, one ID each:

| ID | Question | Reads | Status |
|---|---|---|---|
| E1 | Does "no long-tail topic" depend on the SDD definition? | snapshot | done 6 Dec |
| E2 | How sensitive are the tiers to their cut-offs, and the gem ranking to its weights? | snapshot | done 6 Dec |
| E3, E5, E6, E7, E8 | see `research/PREREGISTRATION.md` | snapshot (E7 also commit `78cdeab`) | done 6 Dec; plan pushed first (`78cdeab`) |
| E9 | topic cap and the corrected size test | snapshot, refitted on GitHub Actions | done 6 Dec (run 47625529413); details fixed first (`93fc23b`) |
| H1–H5 | human checks of tiers, places, spellings, spans and small topics | snapshot | materials ready (`09fc3d7`); annotators needed; H4 needs the span tool extended |

"Reads snapshot" means `git show paper-ieee-2026-12-04:<path>`, never the live `data/` folder. An experiment that
also reads later data (the temporal hold-out) names the commit it read in its result file.

`research/PREREGISTRATION.md` was committed before E3–E9 were run; its commit time is the evidence that the
analysis plan did not follow the results.

## 3. The journal manuscript

| | |
|---|---|
| Where | `paper/journal/` (private, like the draft), versions as commits in `paper/.git`, tags `journal-draft-N` |
| Data | a new frozen tag (`journal-data-<date>`) once the journal's results are final; until then every number names its experiment ID |
| What changed and why | `research/CHANGES_FROM_DRAFT.md`: each finding that differs from the draft, with the experiment that supports the change |

The draft's conclusions are not kept for their own sake: where an experiment contradicts the draft, the journal
version follows the experiment (the supervising author's decision, 6 Dec 2026).
