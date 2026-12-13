"""Vérification manuelle : ajout d'entités oubliées par le moteur (faux négatifs).

Fonctions pures (sans Streamlit) pour pouvoir les tester.
"""
from __future__ import annotations

import re

from .anonymizer import MARKERS


def add_manual(text: str, entities: list[dict], value: str, etype: str) -> tuple[list[dict], int]:
    """Masque toutes les occurrences exactes de `value` dans `text` avec la catégorie `etype`.

    Les entités détectées qui chevauchent une occurrence ajoutée sont remplacées.
    Retourne (nouvelle liste triée, nombre d'occurrences ajoutées).
    """
    value = value.strip()
    if not value or etype not in MARKERS:
        return entities, 0
    new = [{"type": etype, "replacement": MARKERS[etype], "start": m.start(), "end": m.end(),
            "score": 1.0, "manual": True}
           for m in re.finditer(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text)]
    if not new:
        return entities, 0
    kept = [e for e in entities
            if not any(e["start"] < n["end"] and n["start"] < e["end"] for n in new)]
    return sorted(kept + new, key=lambda e: e["start"]), len(new)


def recount(entities: list[dict]) -> dict:
    """Statistiques cohérentes avec la liste d'entités finale."""
    by_type: dict[str, int] = {}
    for e in entities:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    return {"total_entities": len(entities), "by_type": by_type}
