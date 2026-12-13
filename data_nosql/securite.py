from pymongo import MongoClient
from datetime import datetime, timezone

db = MongoClient("mongodb://localhost:27017")["mdeid_db"]

# 1. Collection audit_logs
if "audit_logs" not in db.list_collection_names():
    db.create_collection("audit_logs")
db.audit_logs.create_index([("utilisateur", 1), ("date", -1)])
db.audit_logs.insert_one({
    "utilisateur": "systeme",
    "role": "admin",
    "action": "anonymisation_batch",
    "collection": "documents_anonymises",
    "date": datetime.now(timezone.utc),
})

# 2. Validation de schéma sur documents_anonymises
schema = {"$jsonSchema": {
    "bsonType": "object",
    "required": ["doc_origine", "langue", "contenu", "statut"],
    "properties": {
        "doc_origine": {"bsonType": "string"},
        "langue": {"bsonType": "string"},
        "contenu": {"bsonType": "string"},
        "statut": {"enum": ["anonymise", "a_verifier", "valide"]},
        "valide_par_humain": {"bsonType": "bool"},
    },
}}
db.command("collMod", "documents_anonymises",
           validator=schema, validationLevel="moderate")
print("Audit + validation de schéma OK")
