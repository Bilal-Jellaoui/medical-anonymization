"""Temps de recherche MongoDB avec / sans index (nécessite un vrai serveur).

    python -m database.benchmark --out evaluation/results_index.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .database import get_collection, ping
from .queries import benchmark_index

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--uri", default=None)
    ap.add_argument("--collection", default="benchmark_records",
                    help="collection dédiée (ne pas mélanger avec medical_records)")
    ap.add_argument("--out", default="evaluation/results_index.json")
    a = ap.parse_args()
    col = get_collection(a.uri, collection=a.collection)
    if not ping(col):
        raise SystemExit("MongoDB injoignable : lancez `docker run -d -p 27017:27017 mongo:7`.")
    ids = [d["document_id"] for d in col.find({}, {"document_id": 1, "_id": 0}).limit(5000)]
    rows = benchmark_index(col, ids)
    Path(a.out).write_text(json.dumps({"n_documents": col.count_documents({}), "rows": rows},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(r)
