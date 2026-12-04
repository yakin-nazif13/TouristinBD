"""Scores for comparing two readers of the same reviews (no torch, no network).

A "reader" is whoever marked the useful facts in a review: a person, Gemini, or
the small trained model. Each fact is a span of the review's own text (start,
end) with a kind (price, transport, problem, ...), a stance and a relation.

Two facts are the same fact when their character spans overlap enough
(intersection over union >= 0.5 by default). On matched pairs we then ask
whether the two readers also agree on kind, stance and relation.
"""

from __future__ import annotations

from collections import Counter


def iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    union = max(a[1], b[1]) - min(a[0], b[0])
    return inter / union if union > 0 else 0.0


def match(pred: list[dict], gold: list[dict], threshold: float = 0.5) -> list[tuple[int, int, float]]:
    """Greedy one-to-one matching, best overlap first. Deterministic."""
    candidates = sorted(
        ((iou((p["start"], p["end"]), (g["start"], g["end"])), i, j)
         for i, p in enumerate(pred) for j, g in enumerate(gold)),
        key=lambda t: (-t[0], t[1], t[2]),
    )
    used_p, used_g, pairs = set(), set(), []
    for score, i, j in candidates:
        if score < threshold:
            break
        if i in used_p or j in used_g:
            continue
        used_p.add(i)
        used_g.add(j)
        pairs.append((i, j, score))
    return pairs


def _prf(tp: int, n_pred: int, n_gold: int) -> dict:
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_gold if n_gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)}


def cohen_kappa(a: list, b: list) -> float | None:
    if not a:
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    if expected >= 1.0:
        return 1.0 if observed == 1.0 else 0.0
    return round((observed - expected) / (1 - expected), 4)


def span_scores(docs: list[tuple[list[dict], list[dict]]], threshold: float = 0.5) -> dict:
    """docs: one (pred_spans, gold_spans) pair per review."""
    n_pred = n_gold = tp = exact = typed = 0
    kind_pairs, stance_pairs, relation_pairs = [], [], []
    per_kind_pred, per_kind_gold, per_kind_tp = Counter(), Counter(), Counter()
    for pred, gold in docs:
        n_pred += len(pred)
        n_gold += len(gold)
        per_kind_pred.update(p["kind"] for p in pred)
        per_kind_gold.update(g["kind"] for g in gold)
        for i, j, _ in match(pred, gold, threshold):
            p, g = pred[i], gold[j]
            tp += 1
            exact += (p["start"], p["end"]) == (g["start"], g["end"])
            kind_pairs.append((p["kind"], g["kind"]))
            if p["kind"] == g["kind"]:
                typed += 1
                per_kind_tp[g["kind"]] += 1
            if "stance" in p and "stance" in g:
                stance_pairs.append((p["stance"], g["stance"]))
            if "relation" in p and "relation" in g:
                relation_pairs.append((p["relation"], g["relation"]))

    def agreement(pairs):
        if not pairs:
            return {"n": 0, "agreement": None, "kappa": None}
        a, b = zip(*pairs)
        return {"n": len(pairs), "agreement": round(sum(x == y for x, y in pairs) / len(pairs), 4),
                "kappa": cohen_kappa(list(a), list(b))}

    return {
        "reviews": len(docs),
        "facts_pred": n_pred,
        "facts_gold": n_gold,
        "span_overlap": _prf(tp, n_pred, n_gold),
        "span_exact": _prf(exact, n_pred, n_gold),
        "span_and_kind": _prf(typed, n_pred, n_gold),
        "kind_on_matched": agreement(kind_pairs),
        "stance_on_matched": agreement(stance_pairs),
        "relation_on_matched": agreement(relation_pairs),
        "per_kind": {k: {**_prf(per_kind_tp[k], per_kind_pred[k], per_kind_gold[k]), "support": per_kind_gold[k]}
                     for k in sorted(set(per_kind_gold) | set(per_kind_pred))},
    }


def label_scores(pred: list, gold: list) -> dict:
    """Accuracy, macro F1 and kappa for one label per item."""
    if not gold:
        return {"n": 0}
    labels = sorted(set(gold) | set(pred))
    f1s = []
    for lab in labels:
        tp = sum(p == g == lab for p, g in zip(pred, gold))
        f1s.append(_prf(tp, sum(p == lab for p in pred), sum(g == lab for g in gold))["f1"])
    return {"n": len(gold), "accuracy": round(sum(p == g for p, g in zip(pred, gold)) / len(gold), 4),
            "macro_f1": round(sum(f1s) / len(f1s), 4), "kappa": cohen_kappa(list(pred), list(gold))}
