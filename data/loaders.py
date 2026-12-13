"""Lecture des fichiers importés : TXT, JSON (un document ou une liste) et PDF textuel."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path


def pdf_text(data: bytes) -> str:
    """Texte d'un PDF textuel. Les PDF scannés (sans couche texte) ne sont pas gérés : pas d'OCR."""
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages).strip()


def parse_upload(name: str, data: bytes) -> dict[str, dict]:
    """Retourne {document_id: {"text": ..., "type": ...}}. Lève ValueError si inexploitable."""
    stem = re.sub(r"\W+", "_", Path(name).stem) or "document"
    low = name.lower()
    if low.endswith(".pdf"):
        text = pdf_text(data)
        if not text:
            raise ValueError("PDF sans couche texte (scanné) : non supporté")
        return {stem: {"text": text, "type": "consultation"}}
    raw = data.decode("utf-8", errors="replace")
    if low.endswith(".json"):
        parsed = json.loads(raw)
        items = parsed if isinstance(parsed, list) else [parsed]
        out = {}
        for i, it in enumerate(items):
            text = it.get("text") or it.get("content") or it.get("texte") or ""
            if text:
                out[str(it.get("document_id", f"{stem}_{i + 1:03d}"))] = {
                    "text": text, "type": it.get("document_type", "consultation")}
        if not out:
            raise ValueError("JSON sans champ texte (text / content / texte)")
        return out
    if not raw.strip():
        raise ValueError("fichier vide")
    return {stem: {"text": raw, "type": "consultation"}}
