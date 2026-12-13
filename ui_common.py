"""Aides partagées par les pages Streamlit."""
from __future__ import annotations

import streamlit as st

from database.database import ensure_indexes, get_collection, ping

TYPE_LABELS = {
    "PERSON": "Personne", "ADDRESS": "Adresse", "DATE": "Date",
    "PHONE_NUMBER": "Téléphone", "EMAIL_ADDRESS": "Email", "ID_NUMBER": "Identifiant",
}


@st.cache_resource(show_spinner=False)
def collection():
    col = get_collection()
    if ping(col):
        ensure_indexes(col)
    return col


def require_db():
    """Affiche une erreur claire et stoppe la page si MongoDB est injoignable."""
    col = collection()
    if not ping(col):
        st.error("MongoDB est injoignable. Lancez-le (`docker run -d -p 27017:27017 mongo:7`) "
                 "puis vérifiez `MONGO_URI` dans `.env`.")
        st.stop()
    return col


@st.cache_resource(show_spinner="Chargement du modèle spaCy…")
def warm_engine():
    from anonymization.anonymizer import anonymize
    anonymize("Initialisation.", "nlp+regex")
    return True


def sidebar_notice() -> None:
    st.sidebar.info(
        "Prototype pédagogique. Données **synthétiques uniquement**. "
        "L'anonymisation automatique ne garantit pas l'absence de risque de "
        "réidentification : une vérification humaine reste nécessaire.")
