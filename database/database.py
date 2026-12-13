"""Accès MongoDB : connexion, index, CRUD.

Base : medical_anonymization / collection : medical_records.
Règle de sécurité : on ne stocke JAMAIS le texte original ni les valeurs
sensibles ; seuls le texte anonymisé et, pour chaque entité, type, marqueur,
offsets et score sont enregistrés.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Optional

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection

try:                                    # .env facultatif
    from dotenv import load_dotenv
    load_dotenv()
except Exception:                       # pragma: no cover
    pass

DB_NAME = os.getenv("MONGO_DB", "medical_anonymization")
COLLECTION_NAME = os.getenv("MONGO_COLLECTION", "medical_records")


def get_collection(uri: Optional[str] = None, db_name: str = DB_NAME,
                   collection: str = COLLECTION_NAME) -> Collection:
    """Retourne la collection. `mongomock://` = base en mémoire (tests/démo sans serveur)."""
    uri = uri or os.getenv("MONGO_URI", "mongodb://localhost:27017")
    if uri.startswith("mongomock://"):
        import mongomock
        client = _MOCK_CLIENT.setdefault("c", mongomock.MongoClient())
    else:
        client = MongoClient(uri, serverSelectionTimeoutMS=3000)
    return client[db_name][collection]


_MOCK_CLIENT: dict = {}


def ping(col: Collection) -> bool:
    try:
        col.database.client.admin.command("ping")
        return True
    except Exception:
        return False


def ensure_indexes(col: Collection) -> None:
    """Index unique sur document_id, index textuel (français) et index de filtre."""
    col.create_index("document_id", unique=True, name="uniq_document_id")
    col.create_index([("anonymized_text", "text")], default_language="french",
                     name="text_anonymized")
    col.create_index([("status", ASCENDING), ("created_at", DESCENDING)], name="status_created")
    col.create_index("detected_entities.type", name="entity_type")
    col.create_index("document_type", name="document_type")


def build_record(document_id: str, document_type: str, result: dict,
                 mode: str = "nlp+regex", source: str = "upload",
                 status: str = "processed") -> dict:
    """Construit le document MongoDB à partir de la sortie de anonymize().

    Les entités sont nettoyées : aucune valeur originale n'est conservée.
    """
    entities = [{"type": e["type"], "replacement": e["replacement"],
                 "start": e["start"], "end": e["end"], "score": e.get("score"),
                 "verified": e.get("verified", False), "manual": e.get("manual", False)}
                for e in result["detected_entities"]]
    stats = dict(result["statistics"])
    return {
        "document_id": document_id,
        "document_type": document_type,
        "anonymized_text": result["anonymized_text"],
        "detected_entities": entities,
        "statistics": stats,
        "status": status,                       # processed | verified
        "metadata": {"mode": mode, "source": source},
        "created_at": datetime.now(timezone.utc),   # date BSON, pas une chaîne
    }


# ---------------------------------------------------------------- CRUD
def insert_record(col: Collection, record: dict, replace: bool = False) -> str:
    if replace:
        col.replace_one({"document_id": record["document_id"]}, record, upsert=True)
    else:
        col.insert_one(record)
    return record["document_id"]


def insert_many(col: Collection, records: list[dict]) -> int:
    if not records:
        return 0
    return len(col.insert_many(records, ordered=False).inserted_ids)


def get_record(col: Collection, document_id: str) -> Optional[dict]:
    return col.find_one({"document_id": document_id}, {"_id": 0})


def list_records(col: Collection, query: Optional[dict] = None, limit: int = 100,
                 skip: int = 0) -> list[dict]:
    cur = col.find(query or {}, {"_id": 0}).sort("created_at", DESCENDING)
    return list(cur.skip(skip).limit(limit))


def count(col: Collection, query: Optional[dict] = None) -> int:
    return col.count_documents(query or {})


def update_verified(col: Collection, document_id: str, anonymized_text: str,
                    entities: list[dict], reviewer_note: str = "") -> bool:
    """Enregistre le résultat vérifié (texte final, entités gardées) et les métadonnées."""
    by_type: dict[str, int] = {}
    for e in entities:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    res = col.update_one({"document_id": document_id}, {"$set": {
        "anonymized_text": anonymized_text,
        "detected_entities": [{**e, "verified": True} for e in entities],
        "statistics.total_entities": len(entities),
        "statistics.by_type": by_type,
        "status": "verified",
        "metadata.reviewer_note": reviewer_note,
        "verified_at": datetime.now(timezone.utc),
    }})
    return res.matched_count == 1


def update_metadata(col: Collection, document_id: str, fields: dict[str, Any]) -> bool:
    """Modifie uniquement des métadonnées non sensibles (type de document, note...)."""
    allowed = {"document_type", "metadata.reviewer_note", "status"}
    safe = {k: v for k, v in fields.items() if k in allowed}
    if not safe:
        return False
    return col.update_one({"document_id": document_id}, {"$set": safe}).matched_count == 1


def delete_record(col: Collection, document_id: str) -> bool:
    return col.delete_one({"document_id": document_id}).deleted_count == 1


def delete_many(col: Collection, query: dict) -> int:
    return col.delete_many(query).deleted_count
