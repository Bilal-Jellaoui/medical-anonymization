import streamlit as st

from database.database import count, get_collection, ping
from ui_common import collection, sidebar_notice

st.set_page_config(page_title="Anonymisation médicale", page_icon="🩺", layout="wide")
sidebar_notice()

st.title("🩺 Plateforme d'anonymisation de dossiers médicaux")
st.write("Détection et masquage des informations personnelles (noms, adresses, dates, "
         "téléphones, emails, identifiants) avec **spaCy + Presidio + Regex**, "
         "stockage et statistiques dans **MongoDB**.")

col = collection()
ok = ping(col)
c1, c2 = st.columns(2)
c1.metric("MongoDB", "connecté" if ok else "injoignable")
c2.metric("Documents enregistrés", count(col) if ok else "—")
if not ok:
    st.warning("Lancez MongoDB : `docker run -d -p 27017:27017 mongo:7`, puis rechargez la page.")

st.subheader("Parcours de démonstration")
st.markdown("""
1. **Import & traitement** : importer un fichier TXT/JSON fictif et lancer la détection.
2. Comparer le texte avant/après, **vérifier** les entités masquées.
3. **Enregistrer** le résultat dans MongoDB.
4. **Base** : rechercher un terme clinique, consulter, supprimer, exporter.
5. **Dashboard** : statistiques agrégées par catégorie et par document.
6. **Évaluation** : précision / rappel / F1 (Regex seul vs NLP + Regex) et temps avec/sans index.
""")
