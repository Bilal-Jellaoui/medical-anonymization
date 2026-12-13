"""Charge N documents anonymisés dans MongoDB (pour mesurer index vs sans index).

    python -m database.seed --corpus data/processed/test.json --n 5000

Les textes sont anonymisés (regex, rapide) puis dupliqués avec de nouveaux
identifiants : seule la version anonymisée atteint la base.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from anonymization.anonymizer import anonymize
from .database import build_record, ensure_indexes, get_collection, insert_many


def seed(col, corpus: list[dict], n: int, mode: str = "regex") -> int:
    ensure_indexes(col)
    base = []
    for d in corpus:
        base.append((d["document_type"], anonymize(d["text"], mode)))
    rng = random.Random(0)
    batch, total = [], 0
    for i in range(n):
        dtype, res = base[i % len(base)] if i < len(base) else rng.choice(base)
        batch.append(build_record(f"SEED_{i:06d}", dtype, res, mode=mode, source="seed"))
        if len(batch) == 1000:
            total += insert_many(col, batch)
            batch = []
    total += insert_many(col, batch)
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="data/processed/test.json")
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--uri", default=None)
    ap.add_argument("--collection", default="benchmark_records",
                    help="collection dédiée (ne pas mélanger avec medical_records)")
    a = ap.parse_args()
    docs = json.loads(Path(a.corpus).read_text(encoding="utf-8"))
    print(seed(get_collection(a.uri, collection=a.collection), docs, a.n), "documents insérés")
