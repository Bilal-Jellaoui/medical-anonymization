"""Intégration : import -> moteur -> vérification -> MongoDB -> recherche -> statistiques -> export."""
import json
import re
from pathlib import Path

import pytest

from anonymization.anonymizer import anonymize, apply_replacements
from anonymization.manual import add_manual, recount
from data.loaders import parse_upload
from database import database as db
from database import queries as q

ROOT = Path(__file__).resolve().parents[1]
DOSSIER = ("Jean Dupont, né le 15/03/1985, souffre de diabète de type 2. Téléphone : 0612345678. "
           "Contact : jean.dupont@example.org. Dossier médical : AB 12345.")


@pytest.fixture()
def col():
    c = db.get_collection("mongomock://", collection="integration")
    c.drop()
    db.ensure_indexes(c)
    return c


def test_parcours_complet(col):
    # 1-2. import + détection
    (did, doc), = parse_upload("dossier_001.txt", DOSSIER.encode()).items()
    res = anonymize(doc["text"])
    # 3. vérification manuelle : on ajoute une information oubliée
    ents, n = add_manual(doc["text"], res["detected_entities"], "diabète", "ID_NUMBER")
    assert n == 1
    ents = [e for e in ents if not e.get("manual")]          # puis on retire l'ajout abusif
    final_text = apply_replacements(doc["text"], ents)
    payload = {**res, "anonymized_text": final_text, "detected_entities": ents,
               "statistics": {**res["statistics"], **recount(ents)}}
    # 4. enregistrement
    db.insert_record(col, db.build_record(did, doc["type"], payload, status="verified"))
    stored = db.get_record(col, did)
    assert stored["status"] == "verified" and stored["statistics"]["by_type"] == recount(ents)["by_type"]
    for valeur in ("Dupont", "15/03/1985", "0612345678", "jean.dupont@example.org", "AB 12345"):
        assert valeur not in json.dumps(stored, default=str)        # aucune valeur sensible en base
    # 5. recherche d'un terme clinique + statistiques
    hits, _ = q.search_text(col, "diabète", status="verified")
    assert [h["document_id"] for h in hits] == [did]
    assert {r["type"] for r in q.entities_by_type(col, status="verified")} >= {"PERSON", "DATE", "PHONE_NUMBER"}
    # 6. export : le document exporté reste sérialisable et sans texte original
    exported = json.dumps(stored, default=str, ensure_ascii=False)
    assert "anonymized_text" in exported and "original" not in exported


def test_aucun_print_ni_journalisation_de_texte():
    """Aucun print() dans les modules qui manipulent du texte patient (anonymisation, base, interface)."""
    fichiers = [*ROOT.glob("anonymization/*.py"), ROOT / "database/database.py",
                ROOT / "database/queries.py", ROOT / "app.py", ROOT / "ui_common.py", *ROOT.glob("pages/*.py")]
    for f in fichiers:
        src = f.read_text(encoding="utf-8")
        assert not re.search(r"\bprint\(", src), f"print() dans {f.name}"
        assert not re.search(r"logging\.(debug|info|warning|error|exception)\(", src), f"log dans {f.name}"


def test_resultats_evaluation_sans_valeurs_sensibles():
    f = ROOT / "evaluation/results_test.json"
    if not f.exists():
        pytest.skip("évaluation non générée")
    data = json.loads(f.read_text(encoding="utf-8"))
    for mode in data.values():
        assert "fn_examples" not in mode                    # seules des formes (Aaaa 9999) sont conservées


def test_pages_streamlit_parcours_et_ajout_manuel():
    at_mod = pytest.importorskip("streamlit.testing.v1")
    if not (ROOT / "data/processed/test.json").exists():
        pytest.skip("corpus absent")
    import os
    os.environ["MONGO_URI"] = "mongomock://"
    os.chdir(ROOT)
    at = at_mod.AppTest.from_file(str(ROOT / "pages/1_Import_et_Traitement.py"), default_timeout=180).run()
    at.checkbox[0].check().run()
    [b for b in at.button if b.label == "Charger les documents"][0].click().run()
    [b for b in at.button if "Anonymiser" in b.label][0].click().run()
    assert not at.exception
    # ajout manuel d'une information « oubliée » via le formulaire
    did = next(iter(at.session_state["docs"]))
    mot = re.search(r"\b[Pp]atient\b", at.session_state["docs"][did]["text"]).group()
    avant = at.session_state["results"][did]["statistics"]["total_entities"]
    [t for t in at.text_input if "Valeur" in t.label][0].set_value(mot)
    at.get("form_submit_button")[0].click().run()
    apres = at.session_state["results"][did]["statistics"]["total_entities"]
    assert not at.exception and apres > avant
    assert any(e.get("manual") for e in at.session_state["results"][did]["detected_entities"])
    [b for b in at.button if "Appliquer" in b.label][0].click().run()
    [b for b in at.button if "Enregistrer dans MongoDB" in b.label][0].click().run()
    assert not at.exception and any("enregistré" in s.value for s in at.success)
    for page in ("pages/2_Base_de_donnees.py", "pages/3_Dashboard.py", "pages/4_Evaluation.py"):
        assert not at_mod.AppTest.from_file(str(ROOT / page), default_timeout=120).run().exception
