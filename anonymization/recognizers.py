"""Règles Regex (français) pour Presidio.

Catégories du projet : PERSON, ADDRESS, DATE, PHONE_NUMBER, EMAIL_ADDRESS,
ID_NUMBER. PERSON et une partie de ADDRESS viennent du NER spaCy ; tout le
reste vient des règles ci-dessous.
"""
from __future__ import annotations

import re
from typing import List, Optional

from presidio_analyzer import EntityRecognizer, RecognizerResult

LANG = "fr"

# --------------------------------------------------------------------------
# Brique générique : regex dont on ne garde que le groupe "val" (ou tout).
# --------------------------------------------------------------------------
class RegexRecognizer(EntityRecognizer):
    def __init__(self, entity: str, patterns: list[tuple[str, float]],
                 name: str, flags: int = 0):
        super().__init__(supported_entities=[entity], supported_language=LANG, name=name)
        self.entity = entity
        self._patterns = [(re.compile(p, flags), s) for p, s in patterns]

    def load(self) -> None:  # requis par EntityRecognizer
        pass

    def analyze(self, text: str, entities: List[str],
                nlp_artifacts=None) -> List[RecognizerResult]:
        if entities and self.entity not in entities:
            return []
        out = []
        for rx, score in self._patterns:
            for m in rx.finditer(text):
                g = "val" if "val" in rx.groupindex else 0
                if m.start(g) < m.end(g):
                    out.append(RecognizerResult(self.entity, m.start(g), m.end(g), score))
        return out


# --------------------------------------------------------------------------
# Motifs
# --------------------------------------------------------------------------
MOIS = (r"(?:janvier|janv\.?|février|févr\.?|fév\.?|mars|avril|avr\.?|mai|juin|"
        r"juillet|juil\.?|août|septembre|sept\.?|octobre|oct\.?|novembre|nov\.?|"
        r"décembre|déc\.?)")
JOURS = r"(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)"

DATE_PATTERNS = [
    # samedi 25 juin 1994 / 10 août 2006 / 8 juil. 1978 / 1er mars 2020
    (rf"\b(?:{JOURS}\s+)?\d{{1,2}}(?:er)?\s+{MOIS}(?=[\s,.;:)\]]|$)\s*(?:\d{{4}})?", 0.85),
    (rf"\b{MOIS}\s+\d{{4}}\b", 0.6),
    # 15/03/1985, 15-03-1985, 15.03.1985, 1985-03-15
    (r"\b\d{1,2}[/\-.]\d{1,2}[/\-.](?:\d{4}|\d{2})\b", 0.85),
    (r"\b(?:19|20)\d{2}[/\-.]\d{1,2}[/\-.]\d{1,2}\b", 0.85),
]

PHONE_PATTERNS = [
    # Français : 06 12 34 56 78, 0612345678, +33 6 12 34 56 78
    (r"(?<![\w.])(?:\+33|0033|0)\s?[1-9](?:[\s.\-]?\d{2}){4}(?![\w])", 0.85),
    # Nord-américain / international tel que dans MDeID :
    # (526)883-3245, 509.884.7597, +1-594-406-0708x031, 001-215-731-6873x18214
    (r"(?<![\w.])(?:(?:\+|00)\d{1,3}[\s.\-])?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]\d{4}(?:\s?(?:x|ext\.?|poste)\s?\d{1,6})?(?![\w])", 0.8),
    # 10 chiffres collés
    (r"(?<![\w.\-])\d{10}(?![\w\-])", 0.55),
]

EMAIL_PATTERNS = [(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+", 0.95)]

# Numéros structurés (identifiants dont la forme est reconnaissable seule)
ID_FORM_PATTERNS = [
    (r"(?<!\d)\d{3}-\d{3}-\d{3}(?![\d\-])", 0.8),            # 620-880-886
    (r"(?<!\d)\d{3}-\d{7}-\d{2}(?!\d)", 0.85),                # 826-0549139-14
    (r"(?<!\d)\d{6}-\d{4}(?!\d)", 0.7),                       # 066918-6369
    (r"(?<!\d)\d\s\d{2}\s\d{2}\s\d{2}\s\d{3}\s\d{3}(?:\s\d{2})?(?!\d)", 0.8),  # NIR (avec espaces)
    (r"(?<!\d)[12]\d{2}(?:0[1-9]|1[0-2])\d{2}\d{3}\d{3}(?:\d{2})?(?!\d)", 0.7),  # NIR compact
    (r"\b[\w\-]+(?:\.[\w\-]+)*\.(?:com|net|org|biz|info|edu|gov)\b(?:/[^\s<>\")]*)?", 0.6),  # domaine nu
    (r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)", 0.8),           # IPv4
    (r"\bhttps?://[^\s<>\")]+", 0.85),                        # URL
    # jetons « aléatoires » (identifiants d'utilisateur) : minuscule initiale + >=2 majuscules internes,
    # ou mélange minuscules/majuscules/chiffres d'au moins 7 caractères
    (r"(?<![\w\-])[a-z][a-z0-9]*[A-Z]+[a-z0-9]*[A-Z]+[A-Za-z0-9]*(?![\w\-])(?<=\w{6})", 0.5),
    (r"(?<![\w\-])(?=[A-Za-z0-9]*[a-z])(?=[A-Za-z0-9]*[A-Z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{7,16}(?![\w\-])", 0.5),
    # codes à 2 blocs d'allure aléatoire (identifiants sans libellé) ; les unités cliniques sont exclues
    (r"(?<![\w\-])[A-Za-z]{2,8}-\d{3,7}[A-Za-z]{0,3}(?![\w\-])", 0.5),                    # bums-36289, AHE-166
    (r"(?<![\w\-])[A-Za-z]*[a-z][A-Z][A-Za-z]*-\d{2,5}[A-Za-z]{0,3}(?![\w\-])", 0.5),     # LJdHON-77k
    (r"(?<![\w\-])[A-Za-z]{1,6}-(?=[A-Za-z0-9]*[a-z][A-Z])[A-Za-z0-9]{3,10}(?![\w\-])", 0.5),  # CZ-DrjeoiB
    (r"(?<![\w\-])\d{2,7}[ \-](?!(?:mmHg|mEq|UI|IU|mL|ml|dL|kg|mg|mmol|bpm|pg|ng|cm|mm)\b)(?:[A-Z]{2,4}|(?=[A-Za-z]*[a-z][A-Z])[A-Za-z]{4,8})(?![\\w\\-])", 0.5),  # 415786 FRR
    (r"\bwww\.[\w\-]+(?:\.[\w\-]+)+(?:/[^\s<>\")]*)?", 0.85),
]

# Identifiants précédés d'un libellé (« Dossier médical : Lz 83674Ao »).
# La valeur est un code alphanumérique (1 à 2 blocs) contenant ≥ 1 chiffre.
_ID_LABELS = (
    r"(?:dossier\s+m[ée]dical|num[ée]ro\s+de\s+dossier(?:\s+m[ée]dical)?|"
    r"n°\s*de\s+dossier|\bMRN|\bIPP|identifiant(?:\s+(?:biom[ée]trique|unique|patient))?|"
    r"\bID(?:\s+(?:biom[ée]trique|patient|appareil|de\s+l['’]appareil))?|\bBioID|"
    r"num[ée]ro\s+d['’]identification|"
    r"(?:num[ée]ro\s+de\s+)?compte(?:\s+patient)?|"
    r"s[ée]curit[ée]\s+sociale|\bSSN|"
    r"permis(?:\s+de\s+conduire)?|licence(?:\s+professionnelle)?|"
    r"plan\s+de\s+sant[ée]|assurance(?:\s+(?:maladie|du\s+patient))?|"
    r"plaque\s+d['’]immatriculation|immatriculation|"
    r"nom\s+d['’]utilisateur|utilisateur|"
    r"num[ée]ro\s+(?:de\s+s[ée]rie\s+)?de\s+l['’]appareil|num[ée]ro\s+de\s+s[ée]rie|"
    r"appareil(?:\s+d['’]origine)?|autre\s+id|\bEMR|\bURL|v[ée]hicule|d[ée]tails\s+du\s+v[ée]hicule|"
    r"num[ée]ro\s+d['’]identification(?:\s+unique)?(?:\s+de\s+l['’]h[ôo]pital)?|"
    r"(?:agent|assistant|accompagnateur)\s+(?:SMU\s+)?)"
)
# Code d'1 ou 2 blocs ; le chiffre doit être DANS le code (et non plus loin dans la phrase).
_CODE = (r"(?:(?=[A-Za-z0-9]{0,11}\d)[A-Za-z0-9]{2,12}(?:[ \-][A-Za-z0-9]{2,12})?"
         r"|[A-Za-z0-9]{2,12}[ \-](?=[A-Za-z0-9]{0,11}\d)[A-Za-z0-9]{2,12})")
# Code sans chiffre exigé : seulement après un séparateur explicite (« : » ou « est »)
_CODE_ANY = r"(?!(?i:est|sont|avec|pour|dans|que|les|des|une|par|sur|aux|qui|son|sa|ses|du|de|la|le)\b)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{3,12}(?:[ \-][A-Za-z0-9]{3,12})?"
ID_CONTEXT_PATTERNS = [
    (rf"(?i:{_ID_LABELS})(?:\s+(?i:du|de\s+la|de\s+l['’]|de)\s+\w+)?\s*(?:\*\*)?\s*[:\-]?\s*(?:\*\*)?\s*(?i:est\s+|:\s*)?(?P<val>{_CODE})", 0.7),
    (rf"(?i:{_ID_LABELS})(?:\s+(?i:du|de\s+la|de\s+l['’]|de)\s+\w+)?\s*(?:\*\*)?\s*(?:(?::|\best)\s*)(?:\*\*)?\s*(?P<val>{_CODE_ANY})(?=\s*(?:\n|$|[.,;]|\s[a-zàâéèêôùç]))", 0.6),
    (rf"(?i:\[(?:SSN|ID|MRN|ACCOUNT|IDNUM)[^\]]*?:?)\s*(?P<val>{_CODE})", 0.6),
]

_STREET_SUFFIX = (
    r"Alley|Avenue|Bypass|Camp|Canyon|Cape|Causeway|Center|Circle|Cliffs?|Club|"
    r"Corners?|Course|Court|Courts|Cove|Creek|Crescent|Crest|Crossing|Crossroad|"
    r"Curve|Dale|Dam|Divide|Drive|Drives|Estates?|Expressway|Extension|Falls?|"
    r"Ferry|Field|Fields|Flat|Flats|Ford|Forest|Forge|Fork|Forks|Fort|Freeway|"
    r"Garden|Gardens|Gateway|Glen|Green|Grove|Harbor|Harbors|Haven|Heights|"
    r"Highway|Hill|Hills|Hollow|Inlet|Island|Islands|Isle|Junction|Key|Keys|"
    r"Knoll|Knolls|Lake|Lakes|Land|Landing|Lane|Light|Lights|Loaf|Lock|Locks|"
    r"Lodge|Loop|Mall|Manor|Manors|Meadow|Meadows|Mews|Mill|Mills|Mission|"
    r"Motorway|Mount|Mountain|Mountains|Neck|Orchard|Oval|Overpass|Park|Parks|"
    r"Parkway|Pass|Passage|Path|Pike|Pine|Pines|Place|Plain|Plains|Plaza|Point|"
    r"Points|Port|Ports|Prairie|Radial|Ramp|Ranch|Rapid|Rapids|Rest|Ridge|Ridges|"
    r"River|Road|Roads|Route|Row|Rue|Run|Shoal|Shoals|Shore|Shores|Skyway|Spring|"
    r"Springs|Spur|Spurs|Square|Squares|Station|Stravenue|Stream|Street|Streets|"
    r"Summit|Terrace|Throughway|Trace|Track|Trafficway|Trail|Tunnel|Turnpike|"
    r"Underpass|Union|Common|Commons|Center|Unions|Valley|Valleys|Viaduct|View|Views|Village|Villages|"
    r"Ville|Vista|Walk|Walks|Wall|Way|Ways|Well|Wells"
)
_CAP = r"[A-ZÀ-Ý][\wÀ-ÿ'’\-]*"
ADDRESS_PATTERNS = [
    # n° + (code) + 1-3 mots capitalisés + Apt./Suite : « 8576 Alain Common Apt. 590 »
    (rf"\b\d{{1,5}}(?:\s\d{{1,5}})?\s+{_CAP}(?:\s{_CAP}){{0,2}}\s+(?:Apt\.?|Suite|Appt\.?)\s*\d+(?:\s\d{{1,4}}\b)?", 0.8),
    # « 66252 route Céline Apt. 820 », « 18230 route Christine », « 13542 allé Alice »
    (rf"\b\d{{1,4}}\s+\d{{3,5}}\s+(?i:route|all[ée]e?|rue|avenue|boulevard|chemin|impasse|place)\s+{_CAP}(?:\s{_CAP}){{0,2}}(?:\s+(?:Apt\.?|Suite)\s*\d+(?:\s\d{{1,4}}\b)?)?", 0.8),
    # « Villemomble, 67 2489, Canada » : état + code postal avant le pays
    (r"(?<=,\s)\d{1,3}\s\d{4}(?=,\s*(?:France|Belgique|Suisse|Canada)\b)", 0.7),
    # pays fréquents du corpus
    (r"\b(?:France|Belgique|Suisse|Canada)\b", 0.55),
    # « l'état 36 »
    (r"\bl['’][ée]tat\s+(?P<val>\d{1,3})\b", 0.7),
    # 445 Maria Corner Apt. 435 / 140 8440 Sara Overpass Suite 900
    (rf"\b\d{{1,5}}(?:\s\d{{1,5}})?\s+{_CAP}(?:\s{_CAP}){{0,2}}\s+(?:{_STREET_SUFFIX})\b"
     rf"(?:\s+(?:Apt\.?|Suite|Appt\.?|Bât\.?)\s*\d+)?(?:\s\d{{1,4}}\b)?", 0.8),
    # 12 rue de la Paix, 8 avenue Victor Hugo, 3 bis boulevard ...
    (rf"\b\d{{1,4}}(?:\s?(?:bis|ter))?,?\s+(?i:rue|avenue|av\.|boulevard|bd|chemin|impasse|"
     rf"all[ée]e|place|route|quai|cours|passage)\s+(?:(?i:de\s+la|de\s+l['’]|du|des|de|d['’])\s*)?{_CAP}(?:[ \-]{_CAP}){{0,3}}", 0.85),
    # Code postal / ZIP avec libellé
    (r"(?i:code\s+postal|ZIP|CP)(?:\s+du\s+patient)?\s*(?:[:\-]|est)?\s*(?P<val>\d{4,5})\b", 0.8),
    # Ville / Pays / État avec libellé
    (rf"(?i:\bville|\bpays|\b[ée]tat|\br[ée]gion)\s*(?:du\s+patient|du\s+patient|de\s+r[ée]sidence)?\s*(?:est\s*|[:\-]\s*)(?P<val>\d{{1,3}}\b|{_CAP}(?:[ \-]{_CAP}){{0,3}})", 0.7),
    # « …Suite 462, 5860 » / « Yvette Avenue, 8192 Athis Val de Rouvre, France » : code postal après la rue
    (r"(?:Suite|Apt\.?|Appt\.?)\s*\d{1,4},?\s+(?P<val>\d{4,5})\b", 0.7),
    (rf",\s*(?P<val>\d{{4,5}})(?=\s+{_CAP}(?:[ \-](?:(?:de|du|des|la|le|sur|sous|en|d['’]|l['’])\s*)?{_CAP}){{0,3}}\s*[,(])", 0.6),
    # « Tertry, 36, Canada » : état numérique avant le pays ; « Belgique, 8203 » : code postal après le pays
    (r"(?<=,\s)\d{1,3}(?=,\s*(?:France|Belgique|Suisse|Canada)\b)", 0.7),
    (r"(?:France|Belgique|Suisse|Canada),\s*(?P<val>\d{4,5})\b", 0.6),
    # « état 37 »
    (r"(?i:\b[ée]tat(?:\s+de\s+r[ée]sidence)?)\s+(?P<val>\d{1,3})\b", 0.7),
    # « 6075 Bagnolet, Belgique » : code postal (4-5 chiffres) + ville + pays
    (rf",\s*(?P<val>\d{{4,5}}\s+{_CAP}(?:[ \-]{_CAP}){{0,2}})(?=,\s*(?:France|Belgique|Suisse|Canada)\b)", 0.7),
]


def regex_recognizers() -> list[RegexRecognizer]:
    return [
        RegexRecognizer("EMAIL_ADDRESS", EMAIL_PATTERNS, "EmailFR"),
        RegexRecognizer("PHONE_NUMBER", PHONE_PATTERNS, "TelephoneFR"),
        RegexRecognizer("DATE", DATE_PATTERNS, "DateFR", re.IGNORECASE),
        RegexRecognizer("ID_NUMBER", ID_FORM_PATTERNS + ID_CONTEXT_PATTERNS, "IdentifiantFR"),
        RegexRecognizer("ADDRESS", ADDRESS_PATTERNS, "AdresseFR"),
    ]
