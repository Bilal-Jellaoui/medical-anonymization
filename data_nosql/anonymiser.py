from pymongo import MongoClient

db = MongoClient("mongodb://localhost:27017")["mdeid_db"]

nb_docs = nb_remplaces = nb_a_verifier = 0

for doc in db.documents.find():
    contenu = doc["contenu"]
    ents = list(db.entites.find({"doc_id": doc["_id"]}))

    ents.sort(key=lambda e: (e["debut"], -e["fin"]))
    retenues, derniere_fin = [], -1
    for e in ents:
        if e["debut"] >= derniere_fin:
            retenues.append(e)
            derniere_fin = e["fin"]

    compteurs, mapping = {}, {}
    a_verifier = False
    for e in retenues:
        val = e["valeur"]
        d, f = e["debut"], e["fin"]
        trouve = False
        if d >= 0 and contenu[d:f] == val:
            trouve = True
        elif d >= 0 and contenu.startswith(val, d):
            f = d + len(val)              # span trop long
            trouve = True
        else:
            i = contenu.find(val, max(0, d - 30)) if val.strip() else -1
            if i != -1 and i <= max(d, 0) + 30:
                d, f = i, i + len(val)    # position décalée
                trouve = True
            elif d >= 0 and len(contenu[d:f]) == len(val):
                trouve = True             # même longueur, valeur différente
        if not trouve:
            e["ok"] = False
            a_verifier = True
            continue
        e["debut"], e["fin"], e["ok"] = d, f, True
        cle = (e["type"], contenu[d:f].strip().lower())
        if cle not in mapping:
            compteurs[e["type"]] = compteurs.get(e["type"], 0) + 1
            mapping[cle] = f"[{e['type']}_{compteurs[e['type']]}]"
        e["pseudo"] = mapping[cle]

    # remplacer de la fin vers le début, en évitant les chevauchements
    retenues.sort(key=lambda e: e["debut"])
    anonymise, limite, n_ok = contenu, len(contenu) + 1, 0
    for e in reversed(retenues):
        if not e["ok"]:
            continue
        if e["fin"] > limite:
            e["ok"] = False
            a_verifier = True
            continue
        anonymise = anonymise[:e["debut"]] + e["pseudo"] + anonymise[e["fin"]:]
        limite = e["debut"]
        n_ok += 1
    nb_remplaces += n_ok

    db.documents_anonymises.replace_one(
        {"_id": doc["_id"]},
        {"_id": doc["_id"], "doc_origine": doc["_id"],
         "langue": doc["langue"], "split": doc["split"],
         "contenu": anonymise, "methode": "pseudonymisation",
         "nb_entites_remplacees": n_ok,
         "statut": "a_verifier" if a_verifier else "anonymise",
         "valide_par_humain": False},
        upsert=True,
    )

    db.table_pseudonymes.delete_many({"doc_id": doc["_id"]})
    if mapping:
        db.table_pseudonymes.insert_many([
            {"doc_id": doc["_id"], "type": t, "valeur_reelle": v, "pseudonyme": p}
            for (t, v), p in mapping.items()
        ])

    nb_docs += 1
    nb_a_verifier += a_verifier

db.documents_anonymises.create_index([("langue", 1), ("statut", 1)])
db.table_pseudonymes.create_index("doc_id")
print(f"Fini: {nb_docs} documents, {nb_remplaces} remplacements, {nb_a_verifier} à vérifier")