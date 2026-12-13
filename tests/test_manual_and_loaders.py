import io
import json

import pytest

from anonymization.anonymizer import anonymize
from anonymization.manual import add_manual, recount
from data.loaders import parse_upload


# ------------------------------------------------ vérification manuelle
def test_ajout_manuel_masque_toutes_les_occurrences():
    t = "Code KX-77 noté. Plus loin KX-77 répété, et KX-770 ne doit pas être touché."
    ents, n = add_manual(t, [], "KX-77", "ID_NUMBER")
    assert n == 2 and all(e["manual"] for e in ents)
    assert t[ents[0]["start"]:ents[0]["end"]] == "KX-77"


def test_ajout_manuel_remplace_une_detection_chevauchante():
    t = "Aleah Taylor consulte."
    base = anonymize(t, "regex")["detected_entities"]
    ents, n = add_manual(t, [{"type": "ADDRESS", "replacement": "[ADRESSE]", "start": 0, "end": 5, "score": .5}],
                         "Aleah Taylor", "PERSON")
    assert n == 1 and len(ents) == 1 and ents[0]["type"] == "PERSON"


def test_ajout_manuel_valeur_introuvable_ou_type_invalide():
    assert add_manual("abc", [], "zzz", "PERSON") == ([], 0)
    assert add_manual("abc", [], "abc", "INCONNU") == ([], 0)
    assert add_manual("abc", [], "  ", "PERSON") == ([], 0)


def test_recount_coherent():
    ents = [{"type": "PERSON"}, {"type": "PERSON"}, {"type": "DATE"}]
    assert recount(ents) == {"total_entities": 3, "by_type": {"PERSON": 2, "DATE": 1}}


# ------------------------------------------------ import de fichiers
def _pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode()
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    return out


def test_import_txt_json_pdf():
    assert parse_upload("note.txt", "Jean Dupont".encode())["note"]["text"] == "Jean Dupont"
    liste = json.dumps([{"document_id": "A", "document_type": "soap", "text": "x"}, {"text": "y"}]).encode()
    docs = parse_upload("dossiers.json", liste)
    assert docs["A"]["type"] == "soap" and "dossiers_002" in docs
    assert list(parse_upload("un.json", json.dumps({"content": "z"}).encode())) == ["un_001"]
    pdf = parse_upload("compte rendu.pdf", _pdf("Jean Dupont 0612345678"))
    assert "Jean Dupont" in next(iter(pdf.values()))["text"]


def test_import_fichiers_inexploitables():
    with pytest.raises(ValueError):
        parse_upload("vide.txt", b"   ")
    with pytest.raises(ValueError):
        parse_upload("sans_texte.json", b'[{"a": 1}]')
    from pypdf import PdfWriter
    buf = io.BytesIO()
    w = PdfWriter(); w.add_blank_page(100, 100); w.write(buf)
    with pytest.raises(ValueError):                        # PDF scanné / sans couche texte
        parse_upload("scan.pdf", buf.getvalue())
