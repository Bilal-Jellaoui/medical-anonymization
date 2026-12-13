"""Tests contre un VRAI MongoDB ($text, explain, hint). Ignorés si le serveur est absent.

    docker run -d -p 27017:27017 --name mongo mongo:7
    MONGO_URI=mongodb://localhost:27017 pytest tests/test_mongo_real.py
"""
import os

import pytest

from anonymization.anonymizer import anonymize
from database import database as db
from database import queries as q

URI = os.getenv("REAL_MONGO_URI", "mongodb://localhost:27017")


@pytest.fixture()
def col():
    c = db.get_collection(URI, db_name="medical_anonymization_test")
    if not db.ping(c):
        pytest.skip("MongoDB réel injoignable")
    c.drop()
    db.ensure_indexes(c)
    texts = ["Jean Dupont, diabète de type 2.", "Marie Curie, hypertension artérielle."] * 50
    db.insert_many(c, [db.build_record(f"R_{i:04d}", "consultation", anonymize(t, "regex"))
                       for i, t in enumerate(texts)])
    yield c
    c.drop()


def test_text_search_utilise_l_index_texte(col):
    res, how = q.search_text(col, "diabète")
    assert how == "$text" and len(res) == 50


def test_benchmark_index(col):
    ids = [d["document_id"] for d in col.find({}, {"document_id": 1, "_id": 0})]
    rows = q.benchmark_index(col, ids, repeats=3)
    assert "IXSCAN" in rows[0]["plan_avec"] and rows[0]["plan_sans"] == "COLLSCAN"
