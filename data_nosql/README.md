# Partie Data / NoSQL (Membre 2)

Ordre d'exécution (MongoDB local, base `mdeid_db`):
1. `python import_mdeid.py`  : importe le dataset MDeID (dossier `data/`)
2. `python anonymiser.py`    : crée `documents_anonymises` et `table_pseudonymes`
3. `python securite.py`      : `audit_logs` + validation $jsonSchema
4. `python requetes.py`      : requêtes d'agrégation

Dataset: MDeID (non inclus, licence propre). Dépendance: `pip install pymongo`
