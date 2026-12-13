import json
from pathlib import Path

import pandas as pd
import streamlit as st

from anonymization.anonymizer import MARKERS, MODES, anonymize, apply_replacements
from anonymization.manual import add_manual, recount
from data.loaders import parse_upload
from database.database import build_record, insert_record
from ui_common import TYPE_LABELS, require_db, sidebar_notice, warm_engine

st.set_page_config(page_title="Import & traitement", page_icon="📥", layout="wide")
sidebar_notice()
st.title("📥 Import, détection et vérification")
col = require_db()

# Les textes ORIGINAUX restent uniquement en mémoire de session (jamais en base ni dans les logs).
ss = st.session_state
ss.setdefault("docs", {})        # id -> {"text", "type"}
ss.setdefault("results", {})     # id -> sortie de anonymize()
ss.setdefault("verified", {})    # id -> {"text", "entities"}


up = st.file_uploader("Fichiers TXT, JSON (liste de documents ou un document) ou PDF textuel",
                      type=["txt", "json", "pdf"], accept_multiple_files=True)
sample = Path("data/processed/test.json")
use_sample = False
if sample.exists():
    use_sample = st.checkbox("…ou utiliser 5 documents du corpus MDeID (synthétique, test)")

if st.button("Charger les documents", disabled=not (up or use_sample)):
    ss.docs, ss.results, ss.verified = {}, {}, {}
    for f in up or []:
        try:
            ss.docs.update(parse_upload(f.name, f.getvalue()))
        except Exception as e:
            st.error(f"{f.name} : fichier inexploitable ({type(e).__name__}"
                     f"{': ' + str(e) if isinstance(e, ValueError) else ''}).")
    if use_sample:
        for d in json.loads(sample.read_text(encoding="utf-8"))[:5]:
            ss.docs[d["document_id"]] = {"text": d["text"], "type": d["document_type"]}

if not ss.docs:
    st.info("Importez un fichier pour commencer.")
    st.stop()

st.success(f"{len(ss.docs)} document(s) chargé(s).")
mode = st.radio("Moteur de détection", MODES, index=1, horizontal=True,
                help="regex : règles seules (rapide) ; nlp+regex : spaCy + règles (plus complet).")
if st.button("🔍 Anonymiser", type="primary"):
    if mode == "nlp+regex":
        warm_engine()
    with st.spinner("Détection en cours…"):
        for did, d in ss.docs.items():
            ss.results[did] = anonymize(d["text"], mode)
            ss.verified.pop(did, None)
    ss.mode = mode

if not ss.results:
    st.stop()

did = st.selectbox("Document", list(ss.results))
doc, res = ss.docs[did], ss.results[did]
stats = res["statistics"]
m1, m2, m3 = st.columns(3)
m1.metric("Entités détectées", stats["total_entities"])
m2.metric("Temps", f"{stats['processing_time_ms']:.0f} ms")
m3.metric("Statut", "vérifié" if did in ss.verified else "à vérifier")

final_text = ss.verified[did]["text"] if did in ss.verified else res["anonymized_text"]
left, right = st.columns(2)
left.subheader("Avant (mémoire de session)")
left.text_area("original", doc["text"], height=360, label_visibility="collapsed", disabled=True)
right.subheader("Après")
right.text_area("anonymisé", final_text, height=360, label_visibility="collapsed", disabled=True)

st.subheader("Vérification manuelle")
st.caption("Décochez « Garder » pour annuler un masquage injustifié (ex. terme médical pris pour un nom).")
rows = [{"Garder": True, "Type": TYPE_LABELS.get(e["type"], e["type"]), "_type": e["type"],
         "Extrait original": doc["text"][e["start"]:e["end"]].replace("\n", " ")[:60],
         "Marqueur": e["replacement"], "Score": e["score"], "_i": i}
        for i, e in enumerate(res["detected_entities"])]
if rows:
    edited = st.data_editor(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        disabled=["Type", "Extrait original", "Marqueur", "Score"],
        column_config={"_type": None, "_i": None},
        key=f"ed_{did}_{len(res['detected_entities'])}")
    if st.button("✅ Appliquer la vérification"):
        kept = [res["detected_entities"][int(i)] for i in edited.loc[edited["Garder"], "_i"]]
        ss.verified[did] = {"text": apply_replacements(doc["text"], kept), "entities": kept}
        st.rerun()
else:
    st.info("Aucune entité détectée dans ce document.")

with st.expander("➕ Ajouter une information oubliée par le moteur"):
    st.caption("Saisissez la valeur exacte à masquer : toutes ses occurrences dans ce document seront masquées.")
    with st.form(f"manual_{did}", clear_on_submit=True):
        mv = st.text_input("Valeur à masquer (telle qu'écrite dans le texte)")
        mt = st.selectbox("Catégorie", list(MARKERS), format_func=lambda t: TYPE_LABELS.get(t, t))
        if st.form_submit_button("Ajouter"):
            ents, n = add_manual(doc["text"], res["detected_entities"], mv, mt)
            if n:
                res["detected_entities"] = ents
                res["anonymized_text"] = apply_replacements(doc["text"], ents)
                res["statistics"] = {**res["statistics"], **recount(ents)}
                ss.verified.pop(did, None)      # la liste a changé : à revalider
                st.rerun()
            else:
                st.warning("Valeur introuvable dans le texte (respectez la casse et les espaces).")

st.divider()
if st.button("💾 Enregistrer dans MongoDB"):
    saved, dup = 0, 0
    for k, r in ss.results.items():
        v = ss.verified.get(k)
        payload = {**r}
        if v:
            payload.update(anonymized_text=v["text"], detected_entities=v["entities"],
                           statistics={**r["statistics"], **recount(v["entities"])})
        rec = build_record(k, ss.docs[k]["type"], payload, mode=ss.get("mode", mode),
                           status="verified" if v else "processed")
        try:
            insert_record(col, rec)
            saved += 1
        except Exception:
            dup += 1
    st.success(f"{saved} document(s) enregistré(s)." + (f" {dup} déjà présent(s) (document_id unique)." if dup else ""))
