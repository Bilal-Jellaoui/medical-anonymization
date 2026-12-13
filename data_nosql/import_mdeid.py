import os
from pymongo import MongoClient

DATA_DIR = "data"
client = MongoClient("mongodb://localhost:27017")
db = client["mdeid_db"]

def lire_ann(chemin):
    entites = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            parts = ligne.rstrip("\n").split("\t")
            if len(parts) < 3 or not parts[0].startswith("T"):
                continue
            try:
                type_, debut, fin = parts[1].split()[:3]
                entites.append({
                    "id_ann": parts[0],
                    "type": type_,
                    "debut": int(debut),
                    "fin": int(fin),
                    "valeur": parts[2],
                })
            except ValueError:
                continue  # entité discontinue, on ignore
    return entites

nb_docs = nb_ents = 0
for langue in os.listdir(DATA_DIR):
    dossier_langue = os.path.join(DATA_DIR, langue)
    if not os.path.isdir(dossier_langue):
        continue
    for split in os.listdir(dossier_langue):
        dossier = os.path.join(dossier_langue, split)
        if not os.path.isdir(dossier):
            continue
        for nom in os.listdir(dossier):
            if not nom.endswith(".txt"):
                continue
            base = nom[:-4]
            chemin_txt = os.path.join(dossier, nom)
            chemin_ann = os.path.join(dossier, base + ".ann")
            if not os.path.exists(chemin_ann):
                print("Pas de .ann pour", chemin_txt)
                continue

            with open(chemin_txt, encoding="utf-8", newline="") as f:
                contenu = f.read()

            doc_id = f"{langue}_{split}_{base}"
            db.documents.replace_one(
                {"_id": doc_id},
                {"_id": doc_id, "langue": langue, "split": split,
                 "fichier": base, "contenu": contenu,
                 "source": "MDeID", "statut": "importe"},
                upsert=True,
            )
            db.entites.delete_many({"doc_id": doc_id})
            ents = lire_ann(chemin_ann)
            for e in ents:
                e["doc_id"] = doc_id
                e["langue"] = langue
            if ents:
                db.entites.insert_many(ents)
            nb_docs += 1
            nb_ents += len(ents)

db.documents.create_index([("langue", 1), ("split", 1)])
db.entites.create_index("doc_id")
db.entites.create_index([("type", 1), ("langue", 1)])
print(f"Import fini: {nb_docs} documents, {nb_ents} entités")