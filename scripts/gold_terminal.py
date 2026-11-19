"""Annotate the gold set in a terminal (e.g. VS Code's), instead of the browser page.

Same reviews, same order, same rules (docs/ANNOTATION_GUIDELINES.md) and the
same file, data/gold/annotations/<annotator>.jsonl, as `gold_set.py --annotate`,
so the two can be used interchangeably. Every word of the review is shown with
a number; you mark spans by number:

    p 12        word 12 is a PLACE           f 3-4   words 3 to 4 are a FOOD
    a 7         ACTIVITY                     p 12~   word 12 without its Bangla
    p Kuakata   every occurrence of this             case ending (সাজেকে -> সাজেক);
                text not yet marked                  asks if the split is unclear
    r 2         toggle "the reviewed place" on span 2
    d 2         delete span 2                u       undo the last change
    n           write a note                 s       skip (asks why)
    Enter       done: save and go on         b       back to the previous review
    j 40        jump to review 40            q       quit (everything is saved)

Run:
    .venv\\Scripts\\python.exe scripts\\gold_terminal.py --annotator yourname
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gold_set as gs  # noqa: E402
from gem_schema import BANGLA_SUFFIXES  # noqa: E402
from language_id import normalize_bangla  # noqa: E402

# Same characters the browser page trims from the edges of a selection.
EDGE = set(" \t\r\n.,;:!?()[]{}\"“”‘’'`-–—।|*•…")
TOKEN_RE = re.compile(r"\S+")
TYPE_KEYS = {"p": "PLACE", "f": "FOOD", "a": "ACTIVITY"}
COLOR = {"PLACE": "\033[44;97m", "FOOD": "\033[43;30m", "ACTIVITY": "\033[42;30m"}
DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"


class CommandError(ValueError):
    pass


def tokens(text: str) -> list[tuple[int, int]]:
    """Each word's (start, end), with surrounding punctuation trimmed off."""
    out = []
    for m in TOKEN_RE.finditer(text):
        start, end = m.start(), m.end()
        while start < end and text[start] in EDGE:
            start += 1
        while end > start and text[end - 1] in EDGE:
            end -= 1
        if start < end:
            out.append((start, end))
    return out


def ending_options(text: str, start: int, end: int) -> list[int]:
    """Possible end offsets with one Bangla case ending removed, shortest cut first.

    Only on request (the `~`), and the annotator chooses: a name can itself end
    in what looks like an ending (কক্সবাজার ends in র), and the split is often
    ambiguous by spelling alone (সাজেকে is সাজেক + ে, not সাজে + কে).
    """
    return [end - k for k in range(1, min(8, end - start))
            if normalize_bangla(text[end - k:end]) in BANGLA_SUFFIXES]


def overlaps(spans: list[dict], start: int, end: int) -> dict | None:
    return next((s for s in spans if start < s["end"] and s["start"] < end), None)


def resolve_target(arg: str, text: str, toks: list[tuple[int, int]], spans: list[dict],
                   choose=None) -> list[tuple[int, int]]:
    """The (start, end) ranges a p/f/a argument refers to.

    `choose(options)` picks among several ways to drop a case ending and returns
    an index, or None to cancel.
    """
    m = re.fullmatch(r"(\d+)(?:-(\d+))?(~?)", arg.strip())
    if m:
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= first <= last <= len(toks):
            raise CommandError(f"words are numbered 1 to {len(toks)}")
        start, end = toks[first - 1][0], toks[last - 1][1]
        if m.group(3):
            ends = ending_options(text, start, end)
            if not ends:
                raise CommandError(f"'{text[start:end]}' does not end in a known Bangla case ending")
            pick = 0 if len(ends) == 1 else (choose([text[start:e] for e in ends]) if choose else None)
            if pick is None:
                raise CommandError("cancelled")
            end = ends[pick]
        return [(start, end)]
    literal = arg.strip().strip('"')
    if not literal:
        raise CommandError("give word numbers (p 12, p 3-4) or the text itself (p Kuakata)")
    hits, at = [], 0
    pattern = re.compile(re.escape(literal), re.IGNORECASE)
    while (m := pattern.search(text, at)):
        if not overlaps(spans, m.start(), m.end()):
            hits.append((m.start(), m.end()))
        at = m.end()
    if not hits:
        raise CommandError(f"'{literal}' is not in the text (or is already marked); try word numbers")
    return hits


def apply(line: str, text: str, toks: list[tuple[int, int]], spans: list[dict],
          choose=None) -> tuple[list[dict], str]:
    """One editing command -> the new span list and what happened. Pure, for testing."""
    head, _, arg = line.strip().partition(" ")
    head = head.lower()
    if head in TYPE_KEYS:
        new = list(spans)
        added = []
        for start, end in resolve_target(arg, text, toks, new, choose):
            clash = overlaps(new, start, end)
            if clash:
                raise CommandError(f"'{text[start:end]}' overlaps '{clash['surface']}'; delete that first")
            new.append({"start": start, "end": end, "type": TYPE_KEYS[head],
                        "surface": text[start:end], "reviewed_place": False})
            added.append(text[start:end])
        new.sort(key=lambda s: s["start"])
        return new, f"marked {TYPE_KEYS[head]}: " + ", ".join(added)
    if head in ("r", "d"):
        if not arg.strip().isdigit() or not 1 <= int(arg) <= len(spans):
            raise CommandError(f"give a span number, 1 to {len(spans)}" if spans else "no spans yet")
        i = int(arg) - 1
        new = [dict(s) for s in spans]
        if head == "d":
            gone = new.pop(i)
            return new, f"removed '{gone['surface']}'"
        if new[i]["type"] != "PLACE":
            raise CommandError("only a PLACE can be the reviewed place")
        new[i]["reviewed_place"] = not new[i]["reviewed_place"]
        return new, f"'{new[i]['surface']}' " + ("is" if new[i]["reviewed_place"] else "is not") + " the reviewed place"
    raise CommandError("unknown command; type ? for help")


def render(text: str, toks: list[tuple[int, int]], spans: list[dict], width: int) -> str:
    """The review wrapped to the terminal, every word numbered, marked words coloured."""
    lines, line, used = [], [], 0
    for n, (start, end) in enumerate(toks, 1):
        span = overlaps(spans, start, end)
        word = text[start:end]
        piece = f"{DIM}{n}{RESET}" + (f"{COLOR[span['type']]}{word}{RESET}" if span else word)
        size = len(str(n)) + len(word) + 1
        if line and used + size > width:
            lines.append(" ".join(line))
            line, used = [], 0
        line.append(piece)
        used += size
    if line:
        lines.append(" ".join(line))
    return "\n".join("  " + l for l in lines)


def show(item, index: int, total: int, done: int, spans: list[dict], note: str, saved: str) -> None:
    width = max(40, min(110, shutil.get_terminal_size((100, 30)).columns) - 4)
    print("\n" + "=" * width)
    print(f"{BOLD}Review {index + 1} of {total}{RESET}   {done} reviewed   [{saved}]")
    print(f"Written about: {BOLD}{item.place_name}{RESET}" + (f", {item.city}" if item.city else ""))
    print("-" * width)
    print(render(item.text, tokens(item.text), spans, width))
    print("-" * width)
    if spans:
        for k, s in enumerate(spans, 1):
            flag = "  (the reviewed place)" if s["reviewed_place"] else ""
            print(f"  {k}. {COLOR[s['type']]}{s['type']:<8}{RESET} {s['surface']}{flag}")
    else:
        print(f"  {DIM}nothing marked; if it names no place, food or activity, just press Enter{RESET}")
    if note:
        print(f"  note: {note}")
    print(f"{DIM}p/f/a <n | n-m | n~ | text>   r <span>  d <span>  u  n  s  b  j <n>  q   Enter = done   ? = help{RESET}")


def choose(options: list[str]) -> int | None:
    print("Which is the name?")
    for k, option in enumerate(options, 1):
        print(f"  {k}) {option}")
    answer = input("number (Enter to cancel): ").strip()
    return int(answer) - 1 if answer.isdigit() and 1 <= int(answer) <= len(options) else None


def run(annotator: str) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    items = gs.items_for(gs.load_pool(), annotator)
    order = items["review_id"].tolist()
    path = gs.annotations_path(annotator)
    records = gs.read_annotations(path)
    print(f"Annotating as '{annotator}': {len(items)} reviews, {len(records)} already saved -> {path}")
    if "assigned_to" not in gs.load_pool().columns:
        print("(Only the 100 shared reviews are open until the annotators are assigned.)")

    def first_open(after: int = -1) -> int | None:
        for k in range(1, len(items) + 1):
            j = (after + k) % len(items)
            if order[j] not in records:
                return j
        return None

    index = first_open()
    if index is None:
        print("Everything is already reviewed.")
        return 0
    while True:
        item = items.iloc[index]
        rid, text = item.review_id, item.text
        rec = records.get(rid)
        spans = [dict(s) for s in rec["spans"]] if rec else []
        note = rec["note"] if rec else ""
        history: list[list[dict]] = []
        toks = tokens(text)
        message = ""
        move: int | None = None
        while move is None:
            state = "unsaved" if history else ("skipped" if rec and rec["status"] == "skip" else
                                               "saved" if rec else "new")
            show(item, index, len(items), len(records), spans, note, state)
            if message:
                print(message)
            try:
                line = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                line = "q"
            cmd = line.split(" ")[0].lower()
            message = ""
            if cmd == "q":
                if history:
                    print("This review's changes are not saved (press Enter to save first).")
                    if input("Quit anyway? [y/N] ").strip().lower() != "y":
                        continue
                print(f"Saved: {len(records)} of {len(items)} reviewed.")
                return 0
            if cmd == "?":
                print(__doc__)
                input("(Enter to go back) ")
                continue
            if cmd == "u":
                if history:
                    spans = history.pop()
                else:
                    message = "nothing to undo"
                continue
            if cmd == "n":
                note = input("note: ").strip()
                history.append(spans)
                continue
            if cmd in ("", "s"):
                status = "done" if cmd == "" else "skip"
                if status == "skip":
                    if spans:
                        message = "delete the spans before skipping, or press Enter for done"
                        continue
                    note = note or input("why skip? ").strip()
                try:
                    record = gs.validate_record({"review_id": rid, "status": status,
                                                 "spans": spans, "note": note}, text)
                except ValueError as exc:
                    message = f"not saved: {exc}"
                    continue
                records[rid] = record
                gs.write_annotations(path, records, order)
                nxt = first_open(index)
                if nxt is None:
                    print(f"\nAll {len(items)} reviews are done. Thank you.")
                    return 0
                move = nxt
                continue
            if cmd in ("b", "j"):
                if history and input("Leave without saving this review? [y/N] ").strip().lower() != "y":
                    continue
                if cmd == "b":
                    move = max(0, index - 1)
                else:
                    target = line[1:].strip()
                    if target.isdigit() and 1 <= int(target) <= len(items):
                        move = int(target) - 1
                    else:
                        message = f"jump to 1 to {len(items)}"
                continue
            try:
                new, message = apply(line, text, toks, spans, choose)
            except CommandError as exc:
                message = f"! {exc}"
                continue
            history.append(spans)
            spans = new
        index = move


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--annotator", required=True, help="your first name, lower case")
    args = parser.parse_args()
    try:
        return run(args.annotator.strip().lower())
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
