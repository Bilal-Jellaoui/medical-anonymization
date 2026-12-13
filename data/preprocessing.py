"""Préparation du corpus MDeID (français) : BRAT (.txt + .ann) -> JSON.

Étapes (cahier des charges §7) : inspecter le format, extraire textes et
annotations, contrôler les offsets, harmoniser les catégories, éliminer les
doublons, séparer réglage / test.

Usage :
    python -m data.preprocessing --src /chemin/MDeID-main/data/french \
        --out data/processed --n-tuning 100 --n-test 300
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

# Harmonisation des 28 catégories MDeID vers les catégories du projet.
# Les catégories hors périmètre du cahier (AGE, PROFESSION, HOSPITAL,
# ORGANIZATION, LOCATION-OTHER) sont conservées sous "OUT_OF_SCOPE" : elles
# ne comptent ni comme erreur ni comme succès dans l'évaluation.
LABEL_MAP = {
    "PATIENT": "PERSON", "DOCTOR": "PERSON",
    "STREET": "ADDRESS", "CITY": "ADDRESS", "ZIP": "ADDRESS",
    "STATE": "ADDRESS", "COUNTRY": "ADDRESS",
    "DATE": "DATE",
    "PHONE": "PHONE_NUMBER", "FAX": "PHONE_NUMBER",
    "EMAIL": "EMAIL_ADDRESS",
    "MEDICALRECORD": "ID_NUMBER", "ACCOUNT": "ID_NUMBER",
    "HEALTHPLAN": "ID_NUMBER", "IDNUM": "ID_NUMBER", "LICENSE": "ID_NUMBER",
    "SOCIALSECURITY": "ID_NUMBER", "BIOID": "ID_NUMBER",
    "USERNAME": "ID_NUMBER", "VEHICLE": "ID_NUMBER", "DEVICE": "ID_NUMBER",
    "IPADDRESS": "ID_NUMBER", "URL": "ID_NUMBER",
}
IN_SCOPE = ["PERSON", "ADDRESS", "DATE", "PHONE_NUMBER", "EMAIL_ADDRESS", "ID_NUMBER"]

_DOC_TYPES = {
    "discharge": "compte_rendu_sortie", "doctor": "note_medecin",
    "hp": "diagnostic_plan_sante", "nurse": "note_infirmiere",
    "pcr": "note_urgence_ems", "scratch": "note_brouillon", "soap": "note_soap",
}


def parse_ann(path: Path, text: str, stats: Counter) -> list[dict]:
    """Lit un .ann BRAT. Ignore (et compte) les annotations incohérentes."""
    entities = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0].startswith("T"):
            continue
        stats["annotations"] += 1
        label, *spans = parts[1].split(" ", 1)[0], parts[1].split(" ", 1)[1]
        if ";" in spans[0]:                       # entité discontinue
            stats["dropped_discontinuous"] += 1
            continue
        start, end = (int(x) for x in spans[0].split())
        if text[start:end] != parts[2]:           # offset décalé
            stats["dropped_offset_mismatch"] += 1
            continue
        entities.append({
            "type": LABEL_MAP.get(label, "OUT_OF_SCOPE"),
            "source_label": label, "start": start, "end": end,
        })
    # supprime les annotations strictement identiques
    uniq = {(e["start"], e["end"], e["source_label"]): e for e in entities}
    return sorted(uniq.values(), key=lambda e: (e["start"], e["end"]))


def load_split(folder: Path, split: str, stats: Counter) -> list[dict]:
    docs = []
    for txt in sorted(folder.glob("*.txt")):
        text = txt.read_text(encoding="utf-8")
        ann = txt.with_suffix(".ann")
        if not ann.exists():
            continue
        m = re.match(rf"{split}_([a-z]+)_(\d+)", txt.stem)
        kind = m.group(1) if m else "inconnu"
        docs.append({
            "document_id": f"MDEID_FR_{txt.stem}",
            "document_type": _DOC_TYPES.get(kind, kind),
            "source_split": split,
            "text": text,
            "gold_entities": parse_ann(ann, text, stats),
        })
    return docs


def dedupe(docs: list[dict], stats: Counter) -> list[dict]:
    seen, out = set(), []
    for d in docs:
        h = hashlib.sha256(d["text"].strip().encode()).hexdigest()
        if h in seen:
            stats["duplicates_removed"] += 1
            continue
        seen.add(h)
        out.append(d)
    return out


def stratified_sample(docs: list[dict], n: int, rng: random.Random) -> list[dict]:
    """Échantillon proportionnel par type de document."""
    by_type = defaultdict(list)
    for d in docs:
        by_type[d["document_type"]].append(d)
    total, picked = len(docs), []
    for kind, items in sorted(by_type.items()):
        rng.shuffle(items)
        picked += items[: max(1, round(n * len(items) / total))]
    rng.shuffle(picked)
    return picked[:n]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="dossier MDeID .../data/french")
    ap.add_argument("--out", default="data/processed")
    ap.add_argument("--n-tuning", type=int, default=100)
    ap.add_argument("--n-test", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    stats: Counter = Counter()

    train = dedupe(load_split(src / "train", "train", stats), stats)
    test = dedupe(load_split(src / "test", "test", stats), stats)
    tuning = stratified_sample(train, args.n_tuning, rng)   # réglage des règles
    test = stratified_sample(test, args.n_test, rng)         # évaluation finale

    for name, docs in (("tuning", tuning), ("test", test)):
        (out / f"{name}.json").write_text(
            json.dumps(docs, ensure_ascii=False, indent=1), encoding="utf-8")

    cats = Counter(e["type"] for d in test for e in d["gold_entities"])
    report = {"stats": dict(stats), "tuning_docs": len(tuning),
              "test_docs": len(test), "test_gold_by_category": dict(cats)}
    (out / "corpus_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
