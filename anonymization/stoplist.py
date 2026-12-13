"""Termes médicaux que le NER prend à tort pour des noms ou des lieux.

Liste alimentée par l'analyse des faux positifs sur le jeu de RÉGLAGE
(jamais sur le jeu de test). Comparaison en minuscules.
"""
MEDICAL_STOPLIST = {
    "alzheimer", "parkinson", "basedow", "crohn", "hodgkin", "cushing", "addison",
    "raynaud", "asperger", "down", "marfan", "huntington", "hashimoto", "paget",
    "sjögren", "sjogren", "wilson", "graves", "ménière", "meniere", "guillain-barré",
    "kawasaki", "behçet", "behcet", "burkitt", "ewing", "wegener", "bell", "tourette",
    "covid", "covid-19", "sras", "vih", "ecg", "irm", "tdm", "ct", "pet-ct", "hba1c",
    "dr", "dr.", "docteur", "patient", "patiente",
    # mots courants / titres de section pris pour des lieux ou des noms (réglage)
    "adresse", "du", "sortie", "fax", "veuillez", "informations", "information",
    "instructions", "fréquence", "température", "hôpital", "masse", "normal",
    "raison", "emt", "soins", "médecin", "famille", "est", "cancer",
    "adénocarcinome", "troponine", "état", "temp", "whipple", "pouls",
    "observations", "signes", "profession", "procédures", "plan", "téléphone",
    "progression", "pays", "lithotripsie", "ta", "pa", "fc", "fr", "spo2",
    "diagnostic", "examen", "traitement", "antécédents", "allergies", "notes",
    "résultats", "médicaments", "évaluation", "hospitalisation", "service",
    "urgence", "urgences", "clinique", "ville", "rue", "date", "nom", "âge",
}

# Mots de titres/rubriques : un « nom » qui en contient un est une rubrique, pas une personne.
HEADER_WORDS = {
    "raison", "informations", "information", "instructions", "médecin", "antécédents",
    "détails", "santé", "section", "sections", "hospitalisation", "sortie", "visite",
    "fax", "adresse", "plan", "infirmière", "infirmier", "patient", "patiente",
    "familiaux", "personnelle", "principal", "admetteur", "diagnostic", "traitement",
    "orientation", "organiser", "normale", "légères", "résumé", "rapport", "notes",
    "examen", "signes", "vitaux", "contact", "assurance", "médicaux", "cas",
}

# Éponymes médicaux, médicaments et unités souvent pris pour des noms.
MEDICAL_STOPLIST |= {
    "lynch", "heck", "goltz-gorlin", "goltz", "gorlin", "widal", "storz", "celsius",
    "fahrenheit", "cytarabine", "daunorubicine", "tamoxifène", "metformine",
    "vignos", "glasgow", "apgar", "nyha", "asherman", "staphylococcus",
}

# Suffixes médicaux (mots isolés d'au moins 8 lettres) : -émie, -pénie, -pathie, -ite, -ose...
MEDICAL_SUFFIXES = ("émie", "pénie", "pathie", "ectomie", "ostomie", "scopie", "graphie",
                    "logie", "plasie", "trophie", "urie", "algie", "ite", "ose", "ome",
                    "ase", "ique")

