# Contrat entre modules (interfaces Python et format JSON)

Défini dès le premier jour par les trois membres ; tout changement doit être discuté avant d'être codé.

## Moteur — `anonymization/anonymizer.py` (Membre 1)
```python
anonymize(text: str, mode: str = "nlp+regex") -> dict   # mode : "regex" | "nlp+regex"
# {
#   "anonymized_text": "[PERSONNE], né le [DATE] ...",
#   "detected_entities": [{"type": "PERSON", "replacement": "[PERSONNE]", "start": 0, "end": 11, "score": 0.85}],
#   "statistics": {"total_entities": 3, "processing_time_ms": 112.0, "by_type": {"PERSON": 1, "DATE": 1}}
# }
```
Catégories : `PERSON`, `ADDRESS`, `DATE`, `PHONE_NUMBER`, `EMAIL_ADDRESS`, `ID_NUMBER` ; marqueurs
`[PERSONNE]`, `[ADRESSE]`, `[DATE]`, `[TELEPHONE]`, `[EMAIL]`, `[IDENTIFIANT]`.
Les offsets `start`/`end` se rapportent au texte original ; la **valeur** détectée n'est jamais renvoyée.

## Base — `database/database.py`, `database/queries.py` (Membre 2)
Document de `medical_anonymization.medical_records` :
```json
{ "document_id": "MED_001", "document_type": "consultation",
  "anonymized_text": "[PERSONNE] souffre de diabète.",
  "detected_entities": [{"type": "PERSON", "replacement": "[PERSONNE]", "start": 0, "end": 11,
                         "score": 0.85, "verified": false, "manual": false}],
  "statistics": {"total_entities": 1, "processing_time_ms": 120, "by_type": {"PERSON": 1}},
  "status": "processed", "metadata": {"mode": "nlp+regex", "source": "upload"},
  "created_at": ISODate("2026-12-08T10:00:00Z") }
```
Index : unique `document_id` ; texte `anonymized_text` (français) ; `status+created_at` ; `detected_entities.type` ; `document_type`.
Fonctions : `build_record`, `insert_record`, `get_record`, `list_records`, `update_verified`, `update_metadata`,
`delete_record` ; `search_text`, `entities_by_type`, `entities_per_document`, `entity_type_by_document_type`,
`global_stats`, `benchmark_index`.

## Interface — `app.py`, `pages/` (Membre 3)
N'appelle que les fonctions ci-dessus. Le texte original reste dans `st.session_state`.
Import : TXT, JSON (`{"document_id","document_type","text"}` ou liste), PDF textuel (`data/loaders.py`).

## Corpus annoté — `data/processed/*.json` (Membre 2)
```json
{ "document_id": "MDEID_FR_test_hp_40", "document_type": "diagnostic_plan_sante", "source_split": "test",
  "text": "...", "gold_entities": [{"type": "PERSON", "source_label": "PATIENT", "start": 12, "end": 24}] }
```
