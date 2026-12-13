# Plateforme d'anonymisation de dossiers médicaux (spaCy + Presidio + Regex + MongoDB)

Mini-projet NoSQL (Master) : détecte et masque noms, adresses, dates, téléphones, emails et
identifiants dans des textes médicaux **synthétiques**, stocke le résultat dans MongoDB et l'expose
dans une application Streamlit. Corpus : [MDeID](https://github.com/microsoft/MDeID) (français).

> ⚠️ L'anonymisation automatique ne garantit pas l'absence de risque de réidentification.
> Ni le texte original ni les valeurs sensibles ne sont écrits dans MongoDB ni dans les logs.

## Installation

```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python -m spacy download fr_core_news_md
cp .env.example .env                                   # MONGO_URI=mongodb://localhost:27017
docker run -d -p 27017:27017 --name mongo mongo:7      # ou MongoDB Community installé en local
```

## Lancer

```bash
streamlit run app.py
```

Sans serveur MongoDB (démo/tests uniquement) : `MONGO_URI=mongomock://` (base en mémoire, perdue à l'arrêt).

## Reproduire le corpus et l'évaluation

```bash
# 1. Corpus : MDeID/data/french (BRAT .txt + .ann) -> JSON (réglage / test)
python -m data.preprocessing --src /chemin/MDeID-main/data/french --out data/processed \
       --n-tuning 100 --n-test 300
# 2. Évaluation Regex seul vs NLP + Regex sur le jeu de TEST
python -m evaluation.evaluation --data data/processed/test.json --out evaluation/results_test.json
# 3. Temps de recherche avec / sans index (vrai MongoDB requis)
python -m database.seed --n 5000            # collection dédiée benchmark_records
python -m database.benchmark --out evaluation/results_index.json
# 4. Tests
pytest -q            # + tests/test_mongo_real.py si MongoDB tourne
```

## Architecture

```
data/preprocessing.py       BRAT -> JSON, offsets contrôlés, doublons, réglage/test, harmonisation des catégories
anonymization/recognizers.py  règles Regex françaises (dates, téléphones, emails, identifiants, adresses)
anonymization/anonymizer.py   spaCy fr_core_news_md + Presidio, 2 modes : "regex" et "nlp+regex"
anonymization/stoplist.py     termes médicaux à ne pas masquer (alimentée sur le jeu de réglage)
anonymization/manual.py       ajout manuel d'une entité oubliée (vérification humaine)
data/loaders.py             import TXT / JSON / PDF textuel
database/database.py        connexion, index (unique, texte français, filtres), CRUD
database/queries.py         $text, agrégations $match/$unwind/$group/$sort, benchmark index
evaluation/evaluation.py    précision / rappel / F1 par catégorie, strict et relaxé, temps
app.py + pages/             Streamlit : import, avant/après + vérification, base, dashboard, évaluation
docs/                       guide utilisateur et contrat entre modules (interfaces Python + JSON)
```

Contrat du moteur : `anonymize(text, mode) -> {"anonymized_text", "detected_entities":[{type, replacement, start, end, score}], "statistics":{total_entities, processing_time_ms, by_type}}`.

Document MongoDB (`medical_anonymization.medical_records`) : `document_id` (unique), `document_type`,
`anonymized_text` (index texte français), `detected_entities[]` (tableau imbriqué, sans valeurs),
`statistics`, `status` (`processed`/`verified`), `metadata`, `created_at` (date BSON).

## Corpus

MDeID, français : 453 documents (train) + 410 (test), 7 types de notes, synthétiques. 32 annotations sur
20 450 ont un offset incohérent et sont écartées ; aucun doublon exact. Échantillon stratifié :
**98 documents de réglage** (train) et **300 de test** (test) ; le jeu de test n'a servi à aucun réglage.
Catégories MDeID harmonisées : PERSON (PATIENT, DOCTOR), ADDRESS (STREET, CITY, ZIP, STATE, COUNTRY),
DATE, PHONE_NUMBER (PHONE, FAX), EMAIL_ADDRESS, ID_NUMBER (MEDICALRECORD, ACCOUNT, HEALTHPLAN, IDNUM,
LICENSE, SOCIALSECURITY, BIOID, USERNAME, VEHICLE, DEVICE, IPADDRESS, URL). AGE, PROFESSION, HOSPITAL,
ORGANIZATION et LOCATION-OTHER sont hors périmètre du cahier et ne comptent ni en succès ni en erreur.
Licence MDeID : CC BY-NC 4.0 (citer Surana et al., J. Biomed. Inform., 2026, doi:10.1016/j.jbi.2026.105106).

## Résultats (300 documents de test, 6 146 entités annotées dans le périmètre)

Appariement relaxé = même catégorie + chevauchement ; strict = offsets exacts.
Les règles ont été réglées sur les 98 documents de réglage uniquement ; le test n'a servi qu'aux mesures
finales (F1 réglage 0,911 / test 0,909 : pas de sur-apprentissage visible).

| Moteur | Précision | Rappel | F1 relaxé | F1 strict | Rappel tous types | Mots non sensibles préservés | ms / doc |
|---|---|---|---|---|---|---|---|
| Regex seul | 0,989 | 0,586 | 0,736 | 0,640 | 0,588 | 99,93 % (66 masqués à tort) | 4,7 |
| NLP + Regex | 0,940 | 0,879 | **0,909** | 0,844 | 0,891 | 99,64 % (367 masqués à tort) | 86,5 |

F1 relaxé par catégorie (Regex seul → NLP + Regex) : Personne 0,00 → 0,94 ; Adresse 0,89 → 0,84 ;
Date 0,99 → 0,99 ; Téléphone 1,00 → 1,00 ; Email 1,00 → 1,00 ; Identifiant 0,88 → 0,88.

**Préservation du contenu médical (§11).** Mesurée sur 101 313 mots non sensibles : NLP + Regex en masque à tort
367 (0,36 %), Regex seul 66 (0,07 %). Cette mesure est naturellement élevée (la plupart des mots ne sont pas
sensibles) : le chiffre parlant est le nombre de faux positifs par catégorie (ci-dessous) et la liste des termes
masqués à tort (page *Évaluation*), qui sert à alimenter la liste d'exclusion.

**Lecture.** Dates, téléphones et emails sont quasi parfaits (formats réguliers). Le NER spaCy apporte les noms
(rappel 0,95) mais crée des faux positifs sur des termes médicaux capitalisés ; les règles seules restent meilleures
sur les adresses. Faux positifs sur le test : 145 ADDRESS, 91 PERSON, 29 ID_NUMBER (ex. « Kernig », « fluides IV »,
« saturation »). **Informations sensibles non détectées** (faux négatifs, par ordre) : codes postaux isolés (85),
MEDICALRECORD (85), DEVICE (65), VEHICLE (55), USERNAME (54), HEALTHPLAN (49), noms de patients (49), villes (45).
Un identifiant aléatoire sans contexte est indiscernable d'un mot ordinaire : une relecture humaine reste nécessaire,
d'où la page de vérification (décocher un masquage, ou **ajouter** une valeur oubliée). Les règles ont été réglées sur
MDeID (adresses de style anglo-saxon traduites) : les résultats ne se transposent pas tels quels à de vrais dossiers français.

**Améliorations issues de l'analyse d'erreurs (jeu de réglage uniquement)** : bug d'expression des identifiants corrigé
(« du patient » masqué), sigles et codes (SEP, TP53, L4-L5) écartés des lieux, lieux NER gardés seulement en contexte d'adresse,
rubriques et suffixes médicaux écartés des noms, spans NER coupés au saut de ligne (un nom suivi d'un titre n'était plus masqué),
règles pour les codes aléatoires à deux blocs et pour les codes postaux, propagation intra-document des valeurs détectées.
Compromis assumé : le filtrage des lieux améliore la précision au prix d'un léger recul du rappel sur les adresses.

## Index MongoDB : avec / sans (5 000 documents, MongoDB 8 local, mesuré par l'équipe)

| Requête | Avec index | Sans index | Gain | Plan avec → sans |
|---|---|---|---|---|
| `document_id = X` (×20) | 10,4 ms | 70,7 ms | ×6,8 | `EXPRESS_IXSCAN` → `COLLSCAN` |
| texte contient « diabète » (`$text` vs `$regex`) | 2,1 ms | 55,4 ms | ×26,8 | `IXSCAN` → `COLLSCAN` |
| contient une entité `PHONE_NUMBER` | 10,9 ms | 12,1 ms | ×1,1 | `IXSCAN` → `COLLSCAN` |

Lecture : l'index aide quand la requête est **sélective** (identifiant, mot rare). Il n'aide presque pas sur
`PHONE_NUMBER` car 67,9 % des documents (3 393 / 5 000) répondent à la requête. Réserves : (1) `$text` (mots, racinisation
française) et `$regex` (sous-chaîne) ne sont pas des requêtes strictement équivalentes ; (2) les 5 000 documents sont les 300
documents de test dupliqués : les temps sont fiables, la diversité des données non ; (3) les gains augmentent avec la taille de la base.

## Conformité au cahier des charges

| § | Exigence | État | Où |
|---|---|---|---|
| 2 | Import TXT / JSON, PDF textuel (option) | ✅ | `data/loaders.py`, page *Import* |
| 2 | Détection noms, adresses, dates, téléphones, emails, identifiants | ✅ (F1 0,909) | `anonymization/` |
| 2 | Marqueurs génériques | ✅ | `[PERSONNE]`, `[DATE]`, `[TELEPHONE]`… |
| 2 | Avant/après + vérification manuelle | ✅ (décocher + ajouter) | page *Import* |
| 2 | Enregistrer, consulter, rechercher, supprimer, exporter | ✅ | pages *Import* et *Base* |
| 2 | Statistiques par catégorie et par document | ✅ | page *Dashboard* |
| 3 | Exemple « Jean Dupont… » | ✅ test automatique | `tests/test_anonymizer.py` |
| 4 | Ni texte original ni valeur sensible en base / journaux | ✅ vérifié par tests (base, `print`, fichiers de résultats) | `tests/` |
| 5 | spaCy `fr_core_news_md` + Presidio configurés pour le français | ✅ | `anonymizer.py` |
| 6 | Modèle documentaire, tableaux imbriqués, index unique, index texte, `$match/$unwind/$group/$sort`, `created_at` BSON, modification limitée | ✅ | `database/` |
| 7 | MDeID français, offsets contrôlés, catégories harmonisées, doublons, réglage / test, 200-500 docs | ✅ (98 + 300) | `data/preprocessing.py` |
| 8 | Livrables par membre (anonymizer, recognizers, tests, preprocessing, database, queries, evaluation, app, pages, doc utilisateur) | ✅ | `docs/guide_utilisateur.md` |
| 9 | Organisation du dépôt | ✅ | racine |
| 11 | Regex vs NLP+Regex : P / R / F1 + temps ; contenu médical ; faux négatifs ; index avec/sans | ✅ | `evaluation/`, sections ci-dessus |
| 12 | Application, dépôt Git, corpus, base, évaluation, **rapport, présentation** | ⏳ rapport et présentation à rédiger ; dépôt Git à publier | — |
| 13 | Scénario de démonstration en 6 étapes | ✅ | section ci-dessous |

## Limites et honnêteté de la mesure

- Les temps avec/sans index dépendent de la machine et ont été mesurés sur un MongoDB local (voir ci-dessus).
  `tests/test_mongo_real.py` valide `$text` et les plans d'exécution sur un vrai serveur ; les autres tests tournent
  avec `mongomock` (sans `$text`, repli automatique sur `$regex`). Total : 57 tests + 2 sur vrai MongoDB.
- Les ms/document dépendent fortement de la machine (≈ 85 ms/doc ici ; plusieurs centaines sur un portable).
- Le rappel relaxé surestime légèrement la qualité de masquage (une entité partiellement couverte compte).
- Pas d'OCR : les PDF scannés sont refusés avec un message explicite.
- L'application garde le texte original uniquement dans `st.session_state` (mémoire) ; il disparaît à la fermeture de l'onglet.
- Les fichiers `evaluation/results_*.json` ne contiennent que des **formes** des valeurs non détectées (`Aaaa 9999`),
  jamais les valeurs elles-mêmes.

## Démonstration (6 étapes)

1. Import : cocher « utiliser 5 documents du corpus MDeID » ou déposer un TXT/JSON → *Charger*.
2. *Anonymiser* (mode `nlp+regex`).
3. Comparer avant/après, décocher les masquages injustifiés, ajouter une information oubliée → *Appliquer la vérification*.
4. *Enregistrer dans MongoDB*.
5. Page *Base* : rechercher un terme clinique (« diabète ») ; page *Dashboard* : agrégations.
6. Exporter en JSON/CSV ; page *Évaluation* : métriques mesurées.

Formats acceptés à l'import : TXT, PDF textuel, et JSON : un objet ou une liste d'objets `{"document_id", "document_type", "text"}`.
- Interface Streamlit (app.py, pages/, ui_common.py) : Bilal Jellaoui