import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ui_common import TYPE_LABELS, sidebar_notice

st.set_page_config(page_title="Évaluation", page_icon="🧪", layout="wide")
sidebar_notice()
st.title("🧪 Évaluation : Regex seul vs NLP + Regex")

path = Path("evaluation/results_test.json")
if not path.exists():
    st.warning("Lancez : `python -m evaluation.evaluation --data data/processed/test.json`")
    st.stop()
res = json.loads(path.read_text(encoding="utf-8"))
view = st.radio("Appariement", ["relaxed", "strict"], horizontal=True,
                format_func=lambda x: "relaxé (même type + chevauchement)" if x == "relaxed" else "strict (offsets exacts)")

summary, per_cat = [], []
for mode, r in res.items():
    mi = r["metrics"][view]["micro"]
    summary.append({"moteur": mode, "précision": mi["precision"], "rappel": mi["recall"],
                    "F1": mi["f1"], "rappel (tous types)": r["recall_any_marker"]["micro"],
                    "mots non sensibles préservés": r["preservation"]["taux_preservation"],
                    "ms / document": r["avg_ms_per_doc"], "documents": r["n_docs"]})
    for cat, v in r["metrics"][view]["per_category"].items():
        per_cat.append({"moteur": mode, "catégorie": TYPE_LABELS.get(cat, cat), **v})
st.subheader("Résultats globaux (micro-moyenne)")
st.dataframe(pd.DataFrame(summary), hide_index=True, width="stretch")

dfc = pd.DataFrame(per_cat)
st.plotly_chart(px.bar(dfc, x="catégorie", y="f1", color="moteur", barmode="group",
                       title="F1 par catégorie"), width="stretch")
st.dataframe(dfc, hide_index=True, width="stretch")

nr = res.get("nlp+regex", {})
if nr.get("false_negatives_top"):
    st.subheader("Informations sensibles non détectées (faux négatifs)")
    st.dataframe(pd.DataFrame(nr["false_negatives_top"], columns=["type / étiquette MDeID", "occurrences"]),
                 hide_index=True)
if nr.get("fp_top"):
    st.subheader("Faux positifs fréquents (termes masqués à tort)")
    st.dataframe(pd.DataFrame(nr["fp_top"], columns=["texte masqué à tort", "occurrences"]), hide_index=True)

idx = Path("evaluation/results_index.json")
st.subheader("Temps de recherche MongoDB : avec vs sans index")
if idx.exists():
    j = json.loads(idx.read_text(encoding="utf-8"))
    st.caption(f"{j['n_documents']} documents")
    st.dataframe(pd.DataFrame(j["rows"]), hide_index=True, width="stretch")
else:
    st.info("Non mesuré : `python -m database.seed --n 5000` puis `python -m database.benchmark`.")
