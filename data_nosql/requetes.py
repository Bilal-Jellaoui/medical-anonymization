from pymongo import MongoClient

db = MongoClient("mongodb://localhost:27017")["mdeid_db"]

def afficher(titre, pipeline, coll):
    print("\n==", titre)
    for r in db[coll].aggregate(pipeline):
        print(r)

# 1. Nombre de documents par langue et par split
afficher("Documents par langue/split", [
    {"$group": {"_id": {"langue": "$langue", "split": "$split"}, "n": {"$sum": 1}}},
    {"$sort": {"_id.langue": 1, "_id.split": 1}},
], "documents")

# 2. Nombre d'entités par type
afficher("Entités par type", [
    {"$group": {"_id": "$type", "n": {"$sum": 1}}},
    {"$sort": {"n": -1}},
], "entites")

# 3. Entités par type et par langue
afficher("Entités par type et langue", [
    {"$group": {"_id": {"langue": "$langue", "type": "$type"}, "n": {"$sum": 1}}},
    {"$sort": {"_id.langue": 1, "n": -1}},
], "entites")

# 4. Moyenne d'entités par document, par langue
afficher("Moyenne entités/document", [
    {"$group": {"_id": {"langue": "$langue", "doc": "$doc_id"}, "n": {"$sum": 1}}},
    {"$group": {"_id": "$_id.langue", "moyenne": {"$avg": "$n"}}},
    {"$sort": {"moyenne": -1}},
], "entites")

# 5. Top 10 des noms de patients les plus fréquents (français)
afficher("Top patients (french)", [
    {"$match": {"langue": "french", "type": "PATIENT"}},
    {"$group": {"_id": "$valeur", "n": {"$sum": 1}}},
    {"$sort": {"n": -1}},
    {"$limit": 10},
], "entites")