import json

import pandas as pd
import streamlit as st

from database.database import count, delete_record, get_record, list_records, update_metadata
from database.queries import search_text
from ui_common import TYPE_LABELS, require_db, sidebar_notice

st.set_page_config(page_title="Base de données", page_icon="🗄️", layout="wide")
sidebar_notice()
st.title("🗄️ Résultats enregistrés")
col = require_db()

f1, f2, f3 = st.columns([3, 1, 1])
term = f1.text_input("Recherche plein texte (ex. diabète, hypertension)")
status = f2.selectbox("Statut", ["tous", "processed", "verified"])
etype = f3.selectbox("Contient l'entité", ["toutes"] + list(TYPE_LABELS))

if term:
    rows, how = search_text(col, term, None if status == "tous" else status,
                            None if etype == "toutes" else etype)
    st.caption(f"{len(rows)} résultat(s) — méthode : `{how}`")
else:
    q: dict = {}
    if status != "tous":
        q["status"] = status
    if etype != "toutes":
        q["detected_entities.type"] = etype
    rows = list_records(col, q, limit=200)
    st.caption(f"{count(col, q)} document(s)")

if not rows:
    st.info("Aucun document.")
    st.stop()

df = pd.DataFrame([{"document_id": r["document_id"], "type": r.get("document_type"),
                    "statut": r.get("status"),
                    "entités": r.get("statistics", {}).get("total_entities"),
                    "temps (ms)": r.get("statistics", {}).get("processing_time_ms"),
                    "créé le": r.get("created_at")} for r in rows])
st.dataframe(df, width="stretch", hide_index=True)

c1, c2 = st.columns(2)
c1.download_button("⬇️ Export CSV", df.to_csv(index=False).encode("utf-8"),
                   "medical_records.csv", "text/csv")
export = [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()} for r in rows]
c2.download_button("⬇️ Export JSON (complet)",
                   json.dumps(export, ensure_ascii=False, indent=1).encode("utf-8"),
                   "medical_records.json", "application/json")

st.divider()
did = st.selectbox("Consulter un document", [r["document_id"] for r in rows])
rec = get_record(col, did)
if rec:
    st.text_area("Texte anonymisé", rec["anonymized_text"], height=260, disabled=True)
    st.json({k: rec[k] for k in ("statistics", "status", "metadata", "document_type") if k in rec},
            expanded=False)
    note = st.text_input("Note de relecture (métadonnée non sensible)",
                         rec.get("metadata", {}).get("reviewer_note", ""))
    b1, b2 = st.columns(2)
    if b1.button("Enregistrer la note"):
        update_metadata(col, did, {"metadata.reviewer_note": note})
        st.success("Note enregistrée.")
    if b2.button("🗑️ Supprimer ce document"):
        delete_record(col, did)
        st.success("Supprimé.")
        st.rerun()
