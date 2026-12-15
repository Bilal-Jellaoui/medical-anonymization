import pytest

from anonymization.anonymizer import anonymize, apply_replacements

EXEMPLE = "Jean Dupont, né le 15/03/1985, souffre de diabète de type 2. Téléphone : 0612345678."
SORTIE = "[PERSONNE], né le [DATE], souffre de diabète de type 2. Téléphone : [TELEPHONE]."


def test_exemple_du_cahier_des_charges():
    r = anonymize(EXEMPLE, "nlp+regex")
    assert r["anonymized_text"] == SORTIE
    assert r["statistics"]["total_entities"] == 3


@pytest.mark.parametrize("texte,marqueur,valeur", [
    ("Contact : jean.dupont@example.org pour le suivi.", "[EMAIL]", "jean.dupont@example.org"),
    ("Appeler le 06 12 34 56 78 demain.", "[TELEPHONE]", "06 12 34 56 78"),
    ("Appeler le +33 6 12 34 56 78 demain.", "[TELEPHONE]", "+33 6 12 34 56 78"),
    ("Rendez-vous le 10 août 2006 à l'hôpital.", "[DATE]", "10 août 2006"),
    ("Né le 15/03/1985.", "[DATE]", "15/03/1985"),
    ("Sécurité sociale : 620-880-886", "[IDENTIFIANT]", "620-880-886"),
    ("Adresse IP : 70.139.107.11", "[IDENTIFIANT]", "70.139.107.11"),
    ("Domicile : 445 Maria Corner Apt. 435, Lyon", "[ADRESSE]", "445 Maria Corner Apt. 435"),
    ("Le patient habite 12 rue de la Paix à Paris.", "[ADRESSE]", "12 rue de la Paix"),
    ("Numéro de dossier médical : Lz 83674Ao", "[IDENTIFIANT]", "Lz 83674Ao"),
])
@pytest.mark.parametrize("mode", ["regex", "nlp+regex"])
def test_une_categorie_par_regle(texte, marqueur, valeur, mode):
    r = anonymize(texte, mode)
    assert marqueur in r["anonymized_text"]
    assert valeur not in r["anonymized_text"]


def test_nom_detecte_par_spacy_mais_pas_par_regex():
    t = "Le patient Jens Christiaens est suivi pour une hypertension."
    assert "[PERSONNE]" in anonymize(t, "nlp+regex")["anonymized_text"]
    assert "[PERSONNE]" not in anonymize(t, "regex")["anonymized_text"]


def test_contenu_medical_preserve():
    t = "Maladie de Parkinson, diabète de type 2, hypertension, metformine 500 mg."
    out = anonymize(t, "nlp+regex")["anonymized_text"]
    for terme in ("Parkinson", "diabète", "hypertension", "metformine"):
        assert terme in out


def test_contrat_de_sortie_sans_valeur_sensible():
    r = anonymize(EXEMPLE)
    assert set(r) == {"anonymized_text", "detected_entities", "statistics"}
    for e in r["detected_entities"]:
        assert set(e) == {"type", "replacement", "start", "end", "score"}
        assert "text" not in e and "value" not in e
    assert set(r["statistics"]) >= {"total_entities", "processing_time_ms"}


def test_valeur_repetee_masquee_partout():
    t = "Compte : Uty-09927k.\nPlus loin, Uty-09927k apparaît encore."
    assert "Uty-09927k" not in anonymize(t, "regex")["anonymized_text"]


def test_texte_vide_et_mode_invalide():
    assert anonymize("")["detected_entities"] == []
    with pytest.raises(ValueError):
        anonymize("x", "inconnu")


def test_texte_vide_n_initialise_pas_spacy(monkeypatch):
    import anonymization.anonymizer as module

    def unexpected_analyzer():
        pytest.fail("spaCy ne doit pas être chargé pour un texte vide")

    monkeypatch.setattr(module, "_analyzer", unexpected_analyzer)
    result = anonymize("   ", "nlp+regex")

    assert result["anonymized_text"] == "   "
    assert result["detected_entities"] == []
    assert result["statistics"]["total_entities"] == 0


def test_apply_replacements_apres_verification():
    r = anonymize(EXEMPLE)
    sans_date = [e for e in r["detected_entities"] if e["type"] != "DATE"]
    out = apply_replacements(EXEMPLE, sans_date)
    assert "15/03/1985" in out and "[PERSONNE]" in out and "[DATE]" not in out


# ---- Régressions corrigées après l'analyse d'erreurs (jeu de réglage) ----
def test_du_patient_nest_pas_un_identifiant():
    t = "L'identifiant du véhicule du patient est DJI 845. Le nom suit."
    out = anonymize(t, "regex")["anonymized_text"]
    assert "du patient" in out and "DJI 845" not in out


def test_sigles_et_termes_medicaux_non_masques_comme_lieux():
    t = "Rechute de la SEP, infection du SNC, stade NYHA III, mutation TP53, Diabète de type 2."
    out = anonymize(t, "nlp+regex")["anonymized_text"]
    for terme in ("SEP", "SNC", "TP53", "Diabète"):
        assert terme in out


def test_rubriques_non_masquees_comme_personnes():
    t = "**Médecin Principal** : Dr Martin\n**Instructions de Sortie** : repos."
    out = anonymize(t, "nlp+regex")["anonymized_text"]
    assert "Médecin Principal" in out and "Instructions de Sortie" in out


@pytest.mark.parametrize("code", ["bums-36289", "AHE-166", "LJdHON-77k", "415786 FRR"])
def test_codes_aleatoires_sans_libelle(code):
    out = anonymize(f"Le dossier a été déposé sous {code} dans la base.", "regex")["anonymized_text"]
    assert code not in out and "[IDENTIFIANT]" in out


def test_unites_cliniques_non_masquees():
    t = "Tension 120 mmHg, 36 mEq, COVID-19, de 12-73 U/L, CD3-, T1-T2."
    assert anonymize(t, "regex")["anonymized_text"] == t


def test_nom_suivi_dun_saut_de_ligne_est_masque():
    # spaCy renvoie parfois « Aleah Taylor\n\nHôpital » : seul le nom doit être masqué
    t = "**Détails du médecin :**\n\nNom : Aleah Taylor\n\nHôpital : Novi Sad 1955\n"
    out = anonymize(t, "nlp+regex")["anonymized_text"]
    assert "Aleah" not in out and "Taylor" not in out
    assert "Hôpital :" in out
