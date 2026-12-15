"""Moteur d'anonymisation : spaCy (fr) + Presidio + règles Regex.

Contrat (identique pour les 3 membres) :

    anonymize(text, mode="nlp+regex") -> {
        "anonymized_text": str,
        "detected_entities": [{"type","replacement","start","end","score"}],
        "statistics": {"total_entities", "processing_time_ms", "by_type"},
    }

Les valeurs originales ne sont JAMAIS renvoyées dans detected_entities ni
écrites dans les logs : seuls type, marqueur, offsets et score sont exposés.
"""
from __future__ import annotations

import logging
import re
import time
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import SpacyRecognizer
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

from .recognizers import LANG, regex_recognizers
from .stoplist import HEADER_WORDS, MEDICAL_STOPLIST, MEDICAL_SUFFIXES

# Aucun texte patient dans les journaux : on coupe les logs verbeux.
for _name in ("presidio-analyzer", "presidio-anonymizer", "presidio_analyzer"):
    logging.getLogger(_name).setLevel(logging.ERROR)

MODES = ("regex", "nlp+regex")
SPACY_MODEL = "fr_core_news_md"

MARKERS = {
    "PERSON": "[PERSONNE]",
    "ADDRESS": "[ADRESSE]",
    "DATE": "[DATE]",
    "PHONE_NUMBER": "[TELEPHONE]",
    "EMAIL_ADDRESS": "[EMAIL]",
    "ID_NUMBER": "[IDENTIFIANT]",
}
# Priorité en cas de chevauchement de types différents (plus haut = gagne).
_PRIORITY = {"EMAIL_ADDRESS": 6, "ID_NUMBER": 5, "PHONE_NUMBER": 4, "DATE": 3,
             "ADDRESS": 2, "PERSON": 1}
# Le NER de spaCy fr : PER/LOC/ORG/MISC. On garde PER et LOC ; ORG et MISC sont
# ignorés (noms de médicaments, d'examens, d'organismes : faux positifs).
_SPACY_TO_PRESIDIO = {"PER": "PERSON", "LOC": "ADDRESS"}
NER_SCORE = 0.85


@lru_cache(maxsize=1)
def _analyzer() -> AnalyzerEngine:
    conf = {
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": LANG, "model_name": SPACY_MODEL}],
        "ner_model_configuration": {
            "model_to_presidio_entity_mapping": _SPACY_TO_PRESIDIO,
            "labels_to_ignore": ["ORG", "MISC"],
            "low_score_entity_names": [],
        },
    }
    nlp = NlpEngineProvider(nlp_configuration=conf).create_engine()
    registry = RecognizerRegistry(supported_languages=[LANG])
    registry.add_recognizer(SpacyRecognizer(
        supported_language=LANG, supported_entities=["PERSON", "ADDRESS"],
        ner_strength=NER_SCORE))
    for rec in regex_recognizers():
        registry.add_recognizer(rec)
    return AnalyzerEngine(nlp_engine=nlp, registry=registry, supported_languages=[LANG])


@lru_cache(maxsize=1)
def _anonymizer() -> AnonymizerEngine:
    return AnonymizerEngine()


@lru_cache(maxsize=1)
def _regex_only():
    return regex_recognizers()


_LINE_START = re.compile(r"(?:^|\n)[ \t>*#\-|\u2022]*$")


def _is_noise(text: str, r: RecognizerResult) -> bool:
    """Filtre les sorties NER peu fiables (faux positifs fréquents en clinique)."""
    meta = r.recognition_metadata or {}
    if r.entity_type not in ("PERSON", "ADDRESS") or \
            not str(meta.get(RecognizerResult.RECOGNIZER_NAME_KEY, "")).startswith("Spacy"):
        return False                       # seules les entités issues du NER spaCy
    span = text[r.start:r.end].strip()
    low = span.lower()
    words = low.replace("-", " ").split()
    if low in MEDICAL_STOPLIST or (words and all(w in MEDICAL_STOPLIST for w in words)):
        return True
    if len(span) < 3 or not span[0].isupper():
        return True
    # un mot isolé en début de ligne = titre de section ou puce de liste médicale
    # (« Informations », « - Leucopénie »), rarement un nom de personne ou de lieu
    if len(words) == 1 and _LINE_START.search(text[max(0, r.start - 12):r.start]):
        return True
    if r.entity_type == "PERSON":
        if any(c.isdigit() for c in span) or "\n" in span or span.endswith(":") or "**" in span:
            return True
        if any(w.strip(".,:;()'’") in HEADER_WORDS for w in words):
            return True
        if len(words) == 1 and len(low) >= 8 and low.endswith(MEDICAL_SUFFIXES):
            return True
    if r.entity_type == "ADDRESS" and not _address_context(text, r):
        return True
    if r.entity_type == "ADDRESS":
        # sigles et codes (SEP, SNC, TP53, L4-L5, NYHA III) : jamais un lieu
        letters = [c for c in span if c.isalpha()]
        if any(c.isdigit() for c in span) or (len(letters) >= 2 and all(c.isupper() for c in letters)):
            return True
    return False


_ADDR_BEFORE = re.compile(
    r"(?:,|:|\b(?:à|au|aux|en|vers|dans|près de|originaire de|habite|réside|"
    r"née? à|ville|pays|lieu|adresse|domicile)|\bde|\bd['’])\s*(?:l['’]|la\s+|le\s+|les\s+)?$", re.I)
_ADDR_AFTER = re.compile(r"^\s*(?:,\s*(?:\d|France|Belgique|Suisse|Canada)|\d{4,5}\b)")


def _address_context(text: str, r: RecognizerResult) -> bool:
    """Un lieu NER n'est gardé que dans un contexte d'adresse (préposition, virgule,
    libellé « Ville : », code postal ou pays voisin) ; sinon c'est le plus souvent un terme médical."""
    before = text[max(0, r.start - 25):r.start]
    after = text[r.end:r.end + 15]
    return bool(_ADDR_BEFORE.search(before) or _ADDR_AFTER.search(after))


def _trim_ner(text: str, r: RecognizerResult) -> RecognizerResult | None:
    """spaCy déborde parfois sur la ligne suivante (« Aleah Taylor\\n\\nHôpital ») : on coupe
    le span au premier saut de ligne et on retire la ponctuation de bord."""
    if not _from_ner(r) or r.entity_type not in ("PERSON", "ADDRESS"):
        return r
    span = text[r.start:r.end]
    cut = span.split("\n", 1)[0]
    stripped = cut.rstrip(" \t:;,.*-")
    if not stripped.strip():
        return None
    if len(stripped) == len(span):
        return r
    return RecognizerResult(r.entity_type, r.start, r.start + len(stripped), r.score,
                            r.analysis_explanation, r.recognition_metadata)


def _from_ner(r: RecognizerResult) -> bool:
    meta = r.recognition_metadata or {}
    return str(meta.get(RecognizerResult.RECOGNIZER_NAME_KEY, "")).startswith("Spacy")


def _propagate(text: str, results: list[RecognizerResult]) -> list[RecognizerResult]:
    """Cohérence intra-document : une valeur détectée est masquée partout où elle
    réapparaît (un identifiant ou un nom cité sans son libellé, par exemple)."""
    extra, seen = [], set()
    for r in results:
        if r.entity_type not in ("ID_NUMBER", "PERSON", "ADDRESS"):
            continue
        if r.entity_type == "ADDRESS" and _from_ner(r):
            continue          # un « lieu » NER isolé est trop souvent un terme médical
        val = text[r.start:r.end]
        words = val.lower().replace("-", " ").split()
        if (len(val) < 4 or val in seen or val.lower() in MEDICAL_STOPLIST
                or all(w in MEDICAL_STOPLIST for w in words)):
            continue
        seen.add(val)
        for m in re.finditer(r"(?<!\w)" + re.escape(val) + r"(?!\w)", text):
            if m.start() != r.start:
                extra.append(RecognizerResult(r.entity_type, m.start(), m.end(), 0.6))
        if r.entity_type == "PERSON":      # « Dr. Taylor » après « Fiona Taylor »
            for tok in val.split():
                if len(tok) >= 5 and tok[0].isupper() and tok.lower() not in MEDICAL_STOPLIST:
                    for m in re.finditer(r"(?<!\w)" + re.escape(tok) + r"(?!\w)", text):
                        extra.append(RecognizerResult("PERSON", m.start(), m.end(), 0.55))
    return results + extra


def _resolve_overlaps(results: list[RecognizerResult]) -> list[RecognizerResult]:
    """Garde une seule entité par zone : priorité de type, puis score, puis longueur."""
    ranked = sorted(results, key=lambda r: (
        -_PRIORITY.get(r.entity_type, 0), -r.score, -(r.end - r.start), r.start))
    kept: list[RecognizerResult] = []
    for r in ranked:
        if all(r.end <= k.start or r.start >= k.end for k in kept):
            kept.append(r)
    return sorted(kept, key=lambda r: r.start)


def detect(text: str, mode: str = "nlp+regex") -> list[RecognizerResult]:
    if mode not in MODES:
        raise ValueError(f"mode doit être l'un de {MODES}")
    # Empty input is a no-op; avoid loading the French NLP model unnecessarily.
    if not text or not text.strip():
        return []
    if mode == "regex":
        raw = [r for rec in _regex_only() for r in rec.analyze(text, [], None)]
    else:
        raw = _analyzer().analyze(text=text, language=LANG, entities=list(MARKERS))
    raw = [t for t in (_trim_ner(text, r) for r in raw) if t is not None]
    raw = [r for r in raw if not _is_noise(text, r)]
    return _resolve_overlaps(_propagate(text, _resolve_overlaps(raw)))


def anonymize(text: str, mode: str = "nlp+regex") -> dict:
    t0 = time.perf_counter()
    results = detect(text, mode)
    operators = {t: OperatorConfig("replace", {"new_value": m}) for t, m in MARKERS.items()}
    anonymized = _anonymizer().anonymize(
        text=text, analyzer_results=results, operators=operators).text
    elapsed = (time.perf_counter() - t0) * 1000
    by_type: dict[str, int] = {}
    for r in results:
        by_type[r.entity_type] = by_type.get(r.entity_type, 0) + 1
    return {
        "anonymized_text": anonymized,
        "detected_entities": [
            {"type": r.entity_type, "replacement": MARKERS[r.entity_type],
             "start": r.start, "end": r.end, "score": round(float(r.score), 2)}
            for r in results],
        "statistics": {"total_entities": len(results),
                       "processing_time_ms": round(elapsed, 1), "by_type": by_type},
    }


def apply_replacements(text: str, entities: list[dict]) -> str:
    """Reconstruit le texte anonymisé à partir des entités (après vérification)."""
    out, pos = [], 0
    for e in sorted(entities, key=lambda e: e["start"]):
        out += [text[pos:e["start"]], e["replacement"]]
        pos = e["end"]
    out.append(text[pos:])
    return "".join(out)
