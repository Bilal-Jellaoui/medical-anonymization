# Guide utilisateur — Plateforme d'anonymisation de dossiers médicaux

> Prototype pédagogique : **données synthétiques uniquement**. L'anonymisation automatique ne garantit
> pas l'absence de risque de réidentification ; une relecture humaine reste nécessaire.

## 1. Démarrer
1. Lancer MongoDB (`docker run -d -p 27017:27017 --name mongo mongo:7` ou service Windows).
2. Dans le dossier du projet, environnement activé : `python -m streamlit run app.py`.
3. Ouvrir http://localhost:8501. L'accueil indique si MongoDB est connecté et le nombre de documents.

## 2. Page « Import et Traitement »
| Étape | Action |
|---|---|
| Importer | Déposer des fichiers **TXT**, **JSON** (un objet ou une liste `{"document_id","document_type","text"}`) ou **PDF textuel** (les PDF scannés ne sont pas lus : pas d'OCR). Cliquer *Charger les documents*. |
| Détecter | Choisir le moteur : `regex` (rapide, règles seules) ou `nlp+regex` (spaCy + règles, plus complet). Cliquer *Anonymiser*. |
| Comparer | Le texte **avant** (en mémoire de session) et **après** s'affichent côte à côte, avec le nombre d'entités et le temps. |
| Vérifier | Dans le tableau, décocher **Garder** pour annuler un masquage injustifié (ex. terme médical). |
| Compléter | Dépliant **« Ajouter une information oubliée »** : saisir la valeur exacte, choisir la catégorie ; toutes ses occurrences sont masquées. |
| Valider | *Appliquer la vérification* : le texte final est recalculé et le statut passe à « vérifié ». |
| Enregistrer | *Enregistrer dans MongoDB* : seul le texte anonymisé et les métadonnées des entités sont stockés. |

Le texte original n'existe que dans la mémoire de la session : il disparaît à la fermeture de l'onglet.

## 3. Page « Base de données »
- Recherche plein texte (ex. « diabète ») avec filtres par statut et par catégorie d'entité.
- Tableau des documents, export **CSV** ou **JSON**, consultation d'un document, note de relecture, suppression.

## 4. Page « Dashboard »
Indicateurs (documents, entités, entités par document, temps moyen, documents vérifiés), entités par catégorie,
par document et par type de document.

## 5. Page « Évaluation »
Comparaison **Regex seul / NLP + Regex** (précision, rappel, F1, temps), préservation du contenu non sensible,
informations non détectées, faux positifs fréquents et temps de recherche MongoDB avec / sans index.

## 6. Dépannage
| Message | Cause / solution |
|---|---|
| « MongoDB est injoignable » | Démarrer MongoDB, vérifier `MONGO_URI` dans `.env`. |
| `ModuleNotFoundError` | Environnement non activé ou `pip install -r requirements.txt` interrompu : relancer. |
| « déjà présent (document_id unique) » | Un document de même identifiant existe : le supprimer dans *Base de données*. |
| PDF refusé | PDF scanné sans couche texte : fournir un PDF textuel, un TXT ou un JSON. |
