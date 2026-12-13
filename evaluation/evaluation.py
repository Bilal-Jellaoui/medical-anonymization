"""Évaluation : Regex seul vs NLP + Regex (précision, rappel, F1, temps).

Appariement (par catégorie du périmètre) :
  - strict  : même type ET mêmes offsets exacts ;
  - relaxé  : même type ET chevauchement des spans (recouvrement > 0).
Les entités hors périmètre (AGE, PROFESSION, HOSPITAL...) ne sont comptées ni
comme vrais positifs ni comme faux positifs : une prédiction qui les recouvre est ignorée.
Un faux négatif est une entité annotée non masquée par un marqueur du bon type.
Recall "tous types" = part des entités annotées recouvertes par n'importe quel
marqueur (mesure de protection, indépendamment de la catégorie choisie).

Usage :
    python -m evaluation.evaluation --data data/processed/test.json \
        --out evaluation/results_test.json [--max-docs N]
"""
from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from anonymization.anonymizer import MODES, detect
from data.preprocessing import IN_SCOPE


def _overlap(a, b) -> bool:
    return a["start"] < b["end"] and b["start"] < a["end"]


def evaluate_doc(gold: list[dict], pred: list[dict]) -> dict:
    """Retourne les compteurs TP/FP/FN par catégorie (strict et relaxé)."""
    c = {m: defaultdict(Counter) for m in ("strict", "relaxed")}
    scope_gold = [g for g in gold if g["type"] in IN_SCOPE]
    oos_gold = [g for g in gold if g["type"] not in IN_SCOPE]
    any_cover = Counter()

    for g in scope_gold:
        if any(_overlap(g, p) for p in pred):
            any_cover[g["type"]] += 1

    for mode in ("strict", "relaxed"):
        match = (lambda g, p: g["type"] == p["type"] and g["start"] == p["start"] and g["end"] == p["end"]) \
            if mode == "strict" else (lambda g, p: g["type"] == p["type"] and _overlap(g, p))
        for g in scope_gold:
            hit = any(match(g, p) for p in pred)
            c[mode][g["type"]]["TP" if hit else "FN"] += 1
        for p in pred:
            if any(match(g, p) for g in scope_gold):
                continue
            if any(_overlap(g, p) for g in oos_gold):
                continue                       # recouvre une entité hors périmètre
            c[mode][p["type"]]["FP"] += 1
    return {"c": c, "any_cover": any_cover}


def shape(value: str) -> str:
    """Forme d'une valeur (chiffre->9, minuscule->a, majuscule->A) : permet d'analyser les
    oublis sans conserver la valeur sensible dans les fichiers de résultats."""
    return re.sub(r"[A-ZÀ-Ý]", "A", re.sub(r"[a-zà-ÿ]", "a", re.sub(r"\d", "9", value)))


def preservation(text: str, gold: list[dict], pred: list[dict]) -> tuple[int, int]:
    """(mots non sensibles, mots non sensibles masqués à tort) pour un document.

    Un mot = suite de caractères alphanumériques contenant au moins une lettre ; il est « sensible »
    s'il recouvre une entité annotée (périmètre ou hors périmètre : on ne le compte pas).
    """
    total = wrong = 0
    for m in re.finditer(r"\w+", text):
        if not re.search(r"[^\W\d_]", m.group()):
            continue
        tok = {"start": m.start(), "end": m.end()}
        if any(_overlap(tok, g) for g in gold):
            continue
        total += 1
        if any(_overlap(tok, p) for p in pred):
            wrong += 1
    return total, wrong


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4),
            "tp": tp, "fp": fp, "fn": fn}


def run(docs: list[dict], mode: str, collect_errors: int = 0) -> dict:
    agg = {m: defaultdict(Counter) for m in ("strict", "relaxed")}
    cover, gold_n = Counter(), Counter()
    fn_examples, fp_examples = [], []
    pres_total = pres_wrong = 0
    elapsed = 0.0
    for d in docs:
        t0 = time.perf_counter()
        preds = [{"type": r.entity_type, "start": r.start, "end": r.end}
                 for r in detect(d["text"], mode)]
        elapsed += time.perf_counter() - t0
        res = evaluate_doc(d["gold_entities"], preds)
        t_, w_ = preservation(d["text"], d["gold_entities"], preds)
        pres_total += t_
        pres_wrong += w_
        for m in agg:
            for cat, cnt in res["c"][m].items():
                agg[m][cat].update(cnt)
        cover.update(res["any_cover"])
        gold_n.update(g["type"] for g in d["gold_entities"] if g["type"] in IN_SCOPE)
        if collect_errors:
            for g in d["gold_entities"]:
                if g["type"] in IN_SCOPE and not any(
                        p["type"] == g["type"] and _overlap(g, p) for p in preds):
                    fn_examples.append((g["type"], g["source_label"], shape(d["text"][g["start"]:g["end"]])))
            for p in preds:
                if not any(_overlap(g, p) for g in d["gold_entities"]):
                    fp_examples.append((p["type"], d["text"][p["start"]:p["end"]]))
    out = {"mode": mode, "n_docs": len(docs),
           "total_time_s": round(elapsed, 2),
           "avg_ms_per_doc": round(1000 * elapsed / max(1, len(docs)), 1), "metrics": {}}
    for m in agg:
        per_cat = {cat: prf(agg[m][cat]["TP"], agg[m][cat]["FP"], agg[m][cat]["FN"])
                   for cat in IN_SCOPE}
        tp = sum(v["tp"] for v in per_cat.values())
        fp = sum(v["fp"] for v in per_cat.values())
        fn = sum(v["fn"] for v in per_cat.values())
        out["metrics"][m] = {"per_category": per_cat, "micro": prf(tp, fp, fn)}
    out["recall_any_marker"] = {
        "per_category": {c: round(cover[c] / gold_n[c], 4) if gold_n[c] else None for c in IN_SCOPE},
        "micro": round(sum(cover.values()) / max(1, sum(gold_n.values())), 4)}
    out["preservation"] = {
        "mots_non_sensibles": pres_total, "masques_a_tort": pres_wrong,
        "taux_preservation": round(1 - pres_wrong / max(1, pres_total), 4)}
    if collect_errors:
        out["false_negatives_top"] = Counter(
            f"{t}/{l}" for t, l, _ in fn_examples).most_common(15)
        out["fn_formes"] = Counter(f"{t}/{l}: {f}" for t, l, f in fn_examples).most_common(collect_errors)
        out["fp_top"] = Counter(v.lower() for _, v in fp_examples).most_common(25)
        out["fp_by_type"] = Counter(t for t, _ in fp_examples).most_common()
        out["fp_examples"] = fp_examples[:collect_errors]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/processed/test.json")
    ap.add_argument("--out", default="evaluation/results_test.json")
    ap.add_argument("--max-docs", type=int, default=0)
    ap.add_argument("--errors", type=int, default=40, help="nb d'exemples d'erreurs gardés")
    args = ap.parse_args()
    docs = json.loads(Path(args.data).read_text(encoding="utf-8"))
    if args.max_docs:
        docs = docs[: args.max_docs]
    results = {m: run(docs, m, args.errors) for m in MODES}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    for m, r in results.items():
        mi = r["metrics"]["relaxed"]["micro"]
        st = r["metrics"]["strict"]["micro"]
        print(f"{m:10s} relaxé P={mi['precision']:.3f} R={mi['recall']:.3f} F1={mi['f1']:.3f} | "
              f"strict F1={st['f1']:.3f} | rappel tous types={r['recall_any_marker']['micro']:.3f} | "
              f"préservation mots non sensibles={r['preservation']['taux_preservation']:.4f} | {r['avg_ms_per_doc']} ms/doc")
        for cat, v in r["metrics"]["relaxed"]["per_category"].items():
            print(f"    {cat:14s} P={v['precision']:.2f} R={v['recall']:.2f} F1={v['f1']:.2f}  (TP {v['tp']} FP {v['fp']} FN {v['fn']})")


if __name__ == "__main__":
    main()
