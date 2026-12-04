"""Train the small model that reads reviews for free, then read every review with it.

Runs where torch runs: Google Colab / Kaggle (GPU, ~20-30 min) or a GitHub runner (CPU, slower).

    python train_student.py --data student --out results [--model xlm-roberta-base]

Input (made by scripts/student_data.py --prepare):
    student/labelled.jsonl   reviews the big model read; split = train | test | gold | gold_hand
    student/all_reviews.jsonl every review in the corpus
    student/meta.json        kinds, stances, relations, logic version

What it learns (all from the big model's answers on the train split):
    1. which parts of a review are useful facts, and of what kind   (token tagging)
    2. for each fact: does the reviewer recommend or warn            (stance)
    3. for each fact: here, nearby, elsewhere, ...                   (relation)
    4. for each review: first-hand visit? copied text?               (review level)

What it reports (results/metrics.json):
    test       student vs the big model on reviews held out from training
    gold       student vs the big model on the hand-read reviews
    gold_hand  student vs the hand-read answers themselves
Then it reads all reviews and writes results/visitor_reports_student.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
from transformers import (AutoModelForSequenceClassification, AutoModelForTokenClassification, AutoTokenizer,
                          DataCollatorForTokenClassification, DataCollatorWithPadding, Trainer, TrainingArguments)

from student_metrics import label_scores, span_scores

SEED = 42
os.environ.setdefault("WANDB_DISABLED", "true")


def set_seed(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def training_args(out: Path, epochs: float, batch: int, lr: float, n_items: int) -> TrainingArguments:
    # Warm up over the first 10% of steps. transformers 5 removed `warmup_ratio`, so the steps
    # are counted here and passed as `warmup_steps`, which every version accepts.
    steps = max(1, int(np.ceil(n_items / batch) * epochs))
    return TrainingArguments(
        output_dir=str(out), num_train_epochs=epochs, per_device_train_batch_size=batch,
        learning_rate=lr, weight_decay=0.01, warmup_steps=int(steps * 0.1), logging_steps=50,
        save_strategy="no", report_to=[], seed=SEED, fp16=torch.cuda.is_available(),
    )


# --------------------------------------------------------------------------- 1. fact spans

class Tagger:
    def __init__(self, model_name: str, kinds: list[str], max_len: int):
        self.labels = ["O"] + [f"{p}-{k}" for k in kinds for p in ("B", "I")]
        self.lid = {l: i for i, l in enumerate(self.labels)}
        self.tok = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForTokenClassification.from_pretrained(
            model_name, num_labels=len(self.labels),
            id2label=dict(enumerate(self.labels)), label2id=self.lid)
        self.max_len = max_len

    def encode(self, text: str, spans: list[dict]) -> dict:
        enc = self.tok(text, truncation=True, max_length=self.max_len, return_offsets_mapping=True)
        labels, current = [], None
        for s, e in enc.pop("offset_mapping"):
            if s == e:
                labels.append(-100)
                continue
            span = next((sp for sp in spans if sp["start"] <= s < sp["end"]), None)
            if span is None or span["kind"] not in {l[2:] for l in self.labels[1:]}:
                labels.append(self.lid["O"])
                current = None
                continue
            tag = "I" if current is span else "B"
            labels.append(self.lid[f"{tag}-{span['kind']}"])
            current = span
        enc["labels"] = labels
        return enc

    def train(self, docs: list[dict], out: Path, epochs: float, batch: int, lr: float) -> None:
        data = [self.encode(d["text"], d["spans"]) for d in docs]
        Trainer(model=self.model, args=training_args(out, epochs, batch, lr, len(data)), train_dataset=data,
                data_collator=DataCollatorForTokenClassification(self.tok)).train()

    @torch.no_grad()
    def predict(self, texts: list[str], batch: int = 32) -> list[list[dict]]:
        self.model.eval()
        device = self.model.device
        results = []
        for i in range(0, len(texts), batch):
            chunk = texts[i:i + batch]
            enc = self.tok(chunk, truncation=True, max_length=self.max_len, padding=True,
                           return_offsets_mapping=True, return_tensors="pt")
            offsets = enc.pop("offset_mapping").tolist()
            probs = torch.softmax(self.model(**{k: v.to(device) for k, v in enc.items()}).logits, -1).cpu()
            for row, text in enumerate(chunk):
                spans, cur = [], None
                best = probs[row].max(-1)
                for t, (s, e) in enumerate(offsets[row]):
                    if s == e:
                        continue
                    label = self.labels[int(best.indices[t])]
                    conf = float(best.values[t])
                    if label == "O":
                        cur = None
                        continue
                    tag, kind = label.split("-", 1)
                    if cur is not None and tag == "I" and cur["kind"] == kind:
                        cur["end"] = e
                        cur["_c"].append(conf)
                    else:
                        cur = {"start": s, "end": e, "kind": kind, "_c": [conf]}
                        spans.append(cur)
                for sp in spans:
                    sp["confidence"] = round(sum(sp["_c"]) / len(sp["_c"]), 4)
                    del sp["_c"]
                    sp["text"] = text[sp["start"]:sp["end"]]
                results.append([sp for sp in spans if sp["text"].strip()])
        return results


# --------------------------------------------------------------------------- 2-4. labels

class Labeller:
    """One label per item; the item is a fact in its review (pair input) or a whole review."""

    def __init__(self, model_name: str, labels: list[str], max_len: int):
        self.labels = labels
        self.lid = {l: i for i, l in enumerate(labels)}
        self.tok = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_name, num_labels=len(labels), id2label=dict(enumerate(labels)), label2id=self.lid)
        self.max_len = max_len

    def _enc(self, first: str, second: str | None):
        if second is None:
            return self.tok(first, truncation=True, max_length=self.max_len)
        return self.tok(first, second, truncation="only_second", max_length=self.max_len)

    def train(self, items: list[tuple[str, str | None, str]], out: Path, epochs: float, batch: int, lr: float):
        data = []
        for first, second, label in items:
            if label in self.lid:
                enc = self._enc(first, second)
                enc["labels"] = self.lid[label]
                data.append(enc)
        Trainer(model=self.model, args=training_args(out, epochs, batch, lr, len(data)), train_dataset=data,
                data_collator=DataCollatorWithPadding(self.tok)).train()

    @torch.no_grad()
    def predict(self, items: list[tuple[str, str | None]], batch: int = 64) -> list[tuple[str, float]]:
        self.model.eval()
        out = []
        for i in range(0, len(items), batch):
            chunk = items[i:i + batch]
            firsts = [a for a, _ in chunk]
            seconds = [b for _, b in chunk]
            if all(s is None for s in seconds):
                enc = self.tok(firsts, truncation=True, max_length=self.max_len, padding=True, return_tensors="pt")
            else:
                enc = self.tok(firsts, seconds, truncation="only_second", max_length=self.max_len,
                               padding=True, return_tensors="pt")
            probs = torch.softmax(self.model(**{k: v.to(self.model.device) for k, v in enc.items()}).logits, -1)
            best = probs.max(-1)
            out.extend((self.labels[int(j)], round(float(c), 4))
                       for j, c in zip(best.indices.cpu(), best.values.cpu()))
        return out


def fact_items(docs: list[dict], field: str) -> list[tuple[str, str, str]]:
    return [(sp["text"], d["text"], sp[field]) for d in docs for sp in d["spans"] if sp.get(field)]


# --------------------------------------------------------------------------- run

def read_all(tagger, stance, relation, firsthand, copied, texts: list[str]):
    spans = tagger.predict(texts)
    pairs = [(sp["text"], t) for t, ss in zip(texts, spans) for sp in ss]
    st = stance.predict(pairs) if pairs else []
    rel = relation.predict(pairs) if pairs else []
    k = 0
    for ss in spans:
        for sp in ss:
            sp["stance"], sp["stance_confidence"] = st[k]
            sp["relation"], sp["relation_confidence"] = rel[k]
            k += 1
    fh = firsthand.predict([(t, None) for t in texts])
    cp = copied.predict([(t, None) for t in texts])
    return spans, fh, cp


def evaluate(name: str, docs: list[dict], models) -> dict:
    if not docs:
        return {"reviews": 0}
    spans, fh, cp = read_all(*models, [d["text"] for d in docs])
    result = span_scores([(p, d["spans"]) for p, d in zip(spans, docs)])
    result["first_hand_visit"] = label_scores([x for x, _ in fh], [d["first_hand_visit"] for d in docs])
    result["looks_copied"] = label_scores([x for x, _ in cp], [d["looks_copied"] for d in docs])
    # Attribute accuracy when the fact itself is given (separates "found the fact" from "read it right").
    stance, relation = models[1], models[2]
    for field, model in (("stance", stance), ("relation", relation)):
        items = fact_items(docs, field)
        if items:
            pred = model.predict([(a, b) for a, b, _ in items])
            result[f"{field}_given_fact"] = label_scores([p for p, _ in pred], [g for _, _, g in items])
    by_lang = {}
    for lang in sorted({d.get("language") or "?" for d in docs}):
        idx = [i for i, d in enumerate(docs) if (d.get("language") or "?") == lang]
        s = span_scores([(spans[i], docs[i]["spans"]) for i in idx])
        by_lang[lang] = {"reviews": len(idx), "span_overlap_f1": s["span_overlap"]["f1"],
                         "span_and_kind_f1": s["span_and_kind"]["f1"]}
    result["by_language"] = by_lang
    print(f"[{name}] reviews={len(docs)} span F1={result['span_overlap']['f1']} "
          f"span+kind F1={result['span_and_kind']['f1']}")
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="student")
    ap.add_argument("--out", default="results")
    ap.add_argument("--model", default="xlm-roberta-base")
    ap.add_argument("--epochs", type=float, default=5)
    ap.add_argument("--label-epochs", type=float, default=3)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--skip-all", action="store_true", help="do not read the whole corpus")
    ap.add_argument("--save-models", action="store_true")
    args = ap.parse_args()

    set_seed()
    started = time.time()
    data, out = Path(args.data), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
    docs = read_jsonl(data / "labelled.jsonl")
    split = {s: [d for d in docs if d["split"] == s] for s in ("train", "test", "gold", "gold_hand")}
    print({s: len(v) for s, v in split.items()}, "device:", "cuda" if torch.cuda.is_available() else "cpu")
    train = split["train"]

    tagger = Tagger(args.model, meta["kinds"], args.max_len)
    tagger.train(train, out / "ckpt_tagger", args.epochs, args.batch, args.lr)
    stance = Labeller(args.model, meta["stances"], 256)
    stance.train(fact_items(train, "stance"), out / "ckpt_stance", args.label_epochs, 32, args.lr)
    relation = Labeller(args.model, meta["relations"], 256)
    relation.train(fact_items(train, "relation"), out / "ckpt_relation", args.label_epochs, 32, args.lr)
    firsthand = Labeller(args.model, ["yes", "no", "unclear"], 256)
    firsthand.train([(d["text"], None, d["first_hand_visit"]) for d in train],
                    out / "ckpt_firsthand", args.label_epochs, 32, args.lr)
    copied = Labeller(args.model, ["False", "True"], 256)
    copied.train([(d["text"], None, d["looks_copied"]) for d in train],
                 out / "ckpt_copied", args.label_epochs, 32, args.lr)
    models = (tagger, stance, relation, firsthand, copied)

    metrics = {"model": args.model, "logic_version": meta["logic_version"], "teacher": meta["teacher_model"],
               "train_reviews": len(train), "train_facts": sum(len(d["spans"]) for d in train),
               "settings": vars(args)}
    for name in ("test", "gold", "gold_hand"):
        metrics[name] = evaluate(name, split[name], models)
    metrics["train_minutes"] = round((time.time() - started) / 60, 1)
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.skip_all:
        corpus = read_jsonl(data / "all_reviews.jsonl")
        t0 = time.time()
        spans, fh, cp = read_all(*models, [r["text"] for r in corpus])
        name = f"student-{args.model.split('/')[-1]}-{meta['logic_version']}"
        with (out / "visitor_reports_student.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["review_id", "place_name", "place_district", "language", "text_as_written", "start", "end",
                        "kind", "stance", "relation", "confidence", "stance_confidence", "relation_confidence",
                        "logic_version", "model"])
            for r, ss in zip(corpus, spans):
                for sp in ss:
                    w.writerow([r["id"], r.get("place_name"), r.get("district"), r.get("language"), sp["text"],
                                sp["start"], sp["end"], sp["kind"], sp["stance"], sp["relation"], sp["confidence"],
                                sp["stance_confidence"], sp["relation_confidence"], meta["logic_version"], name])
        with (out / "reviews_student.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["review_id", "first_hand_visit", "first_hand_confidence", "looks_copied",
                        "copied_confidence", "n_facts", "model"])
            for r, ss, (a, ac), (b, bc) in zip(corpus, spans, fh, cp):
                w.writerow([r["id"], a, ac, b, bc, len(ss), name])
        metrics["read_all"] = {"reviews": len(corpus), "facts": sum(len(s) for s in spans),
                               "minutes": round((time.time() - t0) / 60, 1)}
        (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        print("read all:", metrics["read_all"])

    if args.save_models:
        for label, m in zip(("tagger", "stance", "relation", "firsthand", "copied"), models):
            m.model.save_pretrained(out / "models" / label)
            m.tok.save_pretrained(out / "models" / label)
    for ckpt in out.glob("ckpt_*"):
        import shutil
        shutil.rmtree(ckpt, ignore_errors=True)
    print(json.dumps({k: metrics[k] for k in ("test", "gold_hand") if k in metrics}, indent=2)[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
