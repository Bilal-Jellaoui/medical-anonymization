import pytest
from pymongo.errors import DuplicateKeyError

from anonymization.anonymizer import anonymize
from database import database as db
from database import queries as q


@pytest.fixture()
def col():
    c = db.get_collection("mongomock://", collection="test_records")
    c.drop()
    db.ensure_indexes(c)
    for i, t in enumerate([
        "Jean Dupont, né le 15/03/1985, diabète. Tel 0612345678.",
        "Marie Curie, hypertension, contact marie@example.org.",
        "Paul Martin, diabète de type 2."]):
        db.insert_record(c, db.build_record(f"MED_{i:03d}", "consultation", anonymize(t, "nlp+regex")))
    return c


def test_aucun_texte_original_en_base(col):
    for r in col.find({}):
        assert "Dupont" not in str(r) and "Curie" not in str(r)
        assert "0612345678" not in str(r) and "marie@example.org" not in str(r)
        assert "original_text" not in r and "text" not in r
        for e in r["detected_entities"]:
            assert set(e) <= {"type", "replacement", "start", "end", "score", "verified", "manual"}


def test_created_at_est_une_date_bson(col):
    from datetime import datetime
    assert isinstance(col.find_one()["created_at"], datetime)


def test_index_unique(col):
    with pytest.raises(DuplicateKeyError):
        db.insert_record(col, db.build_record("MED_000", "x", anonymize("a", "regex")))


def test_crud(col):
    assert db.count(col) == 3
    assert db.get_record(col, "MED_001")["document_id"] == "MED_001"
    ok = db.update_verified(col, "MED_000", "[DATE] diabète", [], "relu")
    r = db.get_record(col, "MED_000")
    assert ok and r["status"] == "verified" and r["metadata"]["reviewer_note"] == "relu"
    assert not db.update_metadata(col, "MED_000", {"anonymized_text": "pirate"})
    assert db.delete_record(col, "MED_002") and db.count(col) == 2


def test_recherche(col):
    res, how = q.search_text(col, "diabète")
    assert {r["document_id"] for r in res} == {"MED_000", "MED_002"}
    assert how in ("$text", "$regex")


def test_agregations(col):
    by_type = {r["type"]: r["count"] for r in q.entities_by_type(col)}
    assert by_type["DATE"] == 1 and by_type["PHONE_NUMBER"] == 1 and by_type["EMAIL_ADDRESS"] == 1
    g = q.global_stats(col)
    assert g["documents"] == 3 and g["total_entities"] == sum(by_type.values())
    assert q.entities_per_document(col)[0]["entities"] >= 1
    assert q.entity_type_by_document_type(col)
