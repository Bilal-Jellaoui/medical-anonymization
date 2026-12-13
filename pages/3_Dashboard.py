import pandas as pd
import plotly.express as px
import streamlit as st

from database.queries import (documents_over_time, entities_by_type, entities_per_document,
                              entity_type_by_document_type, global_stats)
from ui_common import TYPE_LABELS, require_db, sidebar_notice

st.set_page_config(page_title="Dashboard", page_icon="📊", layout="wide")
sidebar_notice()
st.title("📊 Statistiques agrégées")
col = require_db()

g = global_stats(col)
if not g["documents"]:
    st.info("La base est vide : enregistrez d'abord des documents.")
    st.stop()
a, b, c, d, e = st.columns(5)
a.metric("Documents", g["documents"])
b.metric("Entités", g["total_entities"])
c.metric("Entités / doc", g["avg_entities"])
d.metric("Temps moyen", f"{g['avg_time_ms']:.0f} ms")
e.metric("Vérifiés", g["verified"])

left, right = st.columns(2)
bt = pd.DataFrame(entities_by_type(col))
bt["catégorie"] = bt["type"].map(TYPE_LABELS).fillna(bt["type"])
left.plotly_chart(px.bar(bt, x="catégorie", y="count", text="count",
                         title="Entités par catégorie (agrégation $unwind/$group/$sort)"),
                  width="stretch")
pd_ = pd.DataFrame(entities_per_document(col, 20))
right.plotly_chart(px.bar(pd_, x="document_id", y="entities", color="document_type",
                          title="Entités par document (top 20)"), width="stretch")

cross = pd.DataFrame(entity_type_by_document_type(col))
if not cross.empty:
    pivot = cross.pivot_table(index="document_type", columns="type", values="count", fill_value=0)
    st.plotly_chart(px.imshow(pivot, text_auto=True, aspect="auto",
                              title="Type de document × catégorie d'entité"),
                    width="stretch")
ot = pd.DataFrame(documents_over_time(col))
if len(ot) > 1:
    st.plotly_chart(px.line(ot, x="day", y="documents", markers=True,
                            title="Documents traités par jour"), width="stretch")
st.dataframe(bt[["catégorie", "count", "avg_score"]], hide_index=True, width="stretch")
