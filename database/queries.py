"""Recherche, agrégations et comparaison avec / sans index."""
from __future__ import annotations

import re
import statistics
import time
from typing import Optional

from pymongo.collection import Collection
from pymongo.errors import OperationFailure


# ------------------------------------------------------------- recherche
def search_text(col: Collection, term: str, status: Optional[str] = None,
                entity_type: Optional[str] = None, limit: int = 50) -> tuple[list[dict], str]:
    """Recherche plein texte ($text, index français). Retourne (résultats, méthode).

    Repli automatique sur $regex si $text n'est pas disponible (ex. mongomock).
    """
    flt: dict = {}
    if status:
        flt["status"] = status
    if entity_type:
        flt["detected_entities.type"] = entity_type
    proj = {"_id": 0, "document_id": 1, "document_type": 1, "status": 1,
            "anonymized_text": 1, "statistics": 1, "created_at": 1}
    try:
        cur = col.find({**flt, "$text": {"$search": term}},
                       {**proj, "score": {"$meta": "textScore"}}).sort(
            [("score", {"$meta": "textScore"})]).limit(limit)
        return list(cur), "$text"
    except (OperationFailure, NotImplementedError, TypeError):  # TypeError: mongomock
        rx = {"$regex": re.escape(term), "$options": "i"}
        return list(col.find({**flt, "anonymized_text": rx}, proj).limit(limit)), "$regex"


# ------------------------------------------------------------- agrégations
def entities_by_type(col: Collection, status: Optional[str] = None) -> list[dict]:
    """Nombre d'entités par catégorie ($match, $unwind, $group, $sort)."""
    pipe: list[dict] = []
    if status:
        pipe.append({"$match": {"status": status}})
    pipe += [
        {"$unwind": "$detected_entities"},
        {"$group": {"_id": "$detected_entities.type", "count": {"$sum": 1},
                    "avg_score": {"$avg": "$detected_entities.score"}}},
        {"$sort": {"count": -1}},
    ]
    return [{"type": r["_id"], "count": r["count"],
             "avg_score": round(r["avg_score"] or 0, 3)} for r in col.aggregate(pipe)]


def entities_per_document(col: Collection, limit: int = 50) -> list[dict]:
    """Entités par document ($unwind + $group par document_id)."""
    pipe = [
        {"$unwind": "$detected_entities"},
        {"$group": {"_id": "$document_id", "document_type": {"$first": "$document_type"},
                    "entities": {"$sum": 1},
                    "types": {"$addToSet": "$detected_entities.type"}}},
        {"$sort": {"entities": -1}},
        {"$limit": limit},
    ]
    return [{"document_id": r["_id"], "document_type": r["document_type"],
             "entities": r["entities"], "types": sorted(r["types"])}
            for r in col.aggregate(pipe)]


def entity_type_by_document_type(col: Collection) -> list[dict]:
    """Croisement type de document x catégorie d'entité."""
    pipe = [
        {"$unwind": "$detected_entities"},
        {"$group": {"_id": {"doc": "$document_type", "type": "$detected_entities.type"},
                    "count": {"$sum": 1}}},
        {"$sort": {"_id.doc": 1, "count": -1}},
    ]
    return [{"document_type": r["_id"]["doc"], "type": r["_id"]["type"],
             "count": r["count"]} for r in col.aggregate(pipe)]


def global_stats(col: Collection) -> dict:
    pipe = [{"$group": {
        "_id": None, "documents": {"$sum": 1},
        "avg_entities": {"$avg": "$statistics.total_entities"},
        "avg_time_ms": {"$avg": "$statistics.processing_time_ms"},
        "total_entities": {"$sum": "$statistics.total_entities"},
        "verified": {"$sum": {"$cond": [{"$eq": ["$status", "verified"]}, 1, 0]}},
    }}]
    r = next(iter(col.aggregate(pipe)), None)
    if not r:
        return {"documents": 0, "avg_entities": 0, "avg_time_ms": 0,
                "total_entities": 0, "verified": 0}
    return {"documents": r["documents"], "total_entities": r["total_entities"],
            "avg_entities": round(r["avg_entities"] or 0, 2),
            "avg_time_ms": round(r["avg_time_ms"] or 0, 1), "verified": r["verified"]}


def documents_over_time(col: Collection) -> list[dict]:
    pipe = [{"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}},
                        "documents": {"$sum": 1}}}, {"$sort": {"_id": 1}}]
    return [{"day": r["_id"], "documents": r["documents"]} for r in col.aggregate(pipe)]


# ------------------------------------------------------ index vs sans index
def _winning_stage(plan: dict) -> str:
    """Retourne l'étape principale du plan (IXSCAN, COLLSCAN, TEXT...)."""
    stages = []

    def walk(node):
        if isinstance(node, dict):
            if "stage" in node:
                stages.append(node["stage"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(plan.get("queryPlanner", {}).get("winningPlan", plan))   # plan retenu, pas les plans rejetés
    for st in stages:                      # IXSCAN, EXPRESS_IXSCAN (MongoDB 8), ...
        if "IXSCAN" in st:
            return st
    for st in ("TEXT_MATCH", "TEXT", "COLLSCAN"):
        if st in stages:
            return st
    return stages[0] if stages else "?"


def _time_ms(fn, repeats: int) -> float:
    samples = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000)
    return statistics.median(samples)


def benchmark_index(col: Collection, doc_ids: list[str], term: str = "diabète",
                    repeats: int = 15) -> list[dict]:
    """Compare les temps avec index et sans index (hint $natural = parcours complet).

    Nécessite un vrai serveur MongoDB (explain/hint). 3 requêtes :
      1. lecture par document_id (index unique)
      2. recherche textuelle ($text, index texte) vs $regex (balayage)
      3. filtre sur detected_entities.type (index multikey)
    """
    sample = doc_ids[:: max(1, len(doc_ids) // 20)][:20] or doc_ids[:1]
    natural = [("$natural", 1)]
    rows = []

    def lookup(hint=None):
        for d in sample:
            c = col.find({"document_id": d}, {"_id": 1})
            list(c.hint(hint) if hint else c)

    rows.append({"requete": "document_id = X (x20)",
                 "avec_index_ms": _time_ms(lookup, repeats),
                 "sans_index_ms": _time_ms(lambda: lookup(natural), repeats),
                 "plan_avec": _winning_stage(col.find({"document_id": sample[0]}).explain()),
                 "plan_sans": _winning_stage(col.find({"document_id": sample[0]}).hint(natural).explain())})

    rx = {"anonymized_text": {"$regex": term, "$options": "i"}}
    rows.append({"requete": f"texte contient « {term} »  ($text vs $regex)",
                 "avec_index_ms": _time_ms(lambda: list(col.find({"$text": {"$search": term}}, {"_id": 1})), repeats),
                 "sans_index_ms": _time_ms(lambda: list(col.find(rx, {"_id": 1}).hint(natural)), repeats),
                 "plan_avec": _winning_stage(col.find({"$text": {"$search": term}}).explain()),
                 "plan_sans": _winning_stage(col.find(rx).hint(natural).explain())})

    flt = {"detected_entities.type": "PHONE_NUMBER"}
    rows.append({"requete": "contient une entité PHONE_NUMBER",
                 "avec_index_ms": _time_ms(lambda: list(col.find(flt, {"_id": 1})), repeats),
                 "sans_index_ms": _time_ms(lambda: list(col.find(flt, {"_id": 1}).hint(natural)), repeats),
                 "plan_avec": _winning_stage(col.find(flt).explain()),
                 "plan_sans": _winning_stage(col.find(flt).hint(natural).explain())})
    for r in rows:
        r["avec_index_ms"] = round(r["avec_index_ms"], 3)
        r["sans_index_ms"] = round(r["sans_index_ms"], 3)
        r["gain_x"] = round(r["sans_index_ms"] / r["avec_index_ms"], 1) if r["avec_index_ms"] else None
    return rows
