# Guide utilisateur — SpamGuard AI

Guide pas à pas pour utiliser l'application, de la création du compte aux analyses
avancées (imports, Gmail, SMS Gateway).

## 1. Démarrer

1. Lancer le backend :

   ```powershell
   Set-Location backend
   python -m uvicorn app.main:app --reload
   ```

2. Lancer le frontend (autre terminal) :

   ```powershell
   Set-Location frontend
   npm run dev
   ```

3. Ouvrir **http://localhost:5173**. L'API est disponible sur
   **http://localhost:8000** (documentation : `/api/docs`).

## 2. Créer un compte et se connecter

- **Inscription** (`/register`) : nom complet (optionnel), email, mot de passe d'au moins
  8 caractères. L'email doit être unique.
- **Connexion** (`/login`) : email + mot de passe. Le jeton est conservé localement et
  toutes les requêtes suivantes sont authentifiées.
- La session expire au bout de la durée configurée (`ACCESS_TOKEN_EXPIRE_MINUTES`).
  En cas de jeton invalide, vous êtes redirigé vers la connexion.
- **Déconnexion** : bouton dans la barre latérale ou dans **Paramètres**.

## 3. Dashboard

Le tableau de bord (`/`) résume votre activité :

- cartes : total analysé, spam détecté, liens à risque, alertes non lues ;
- courbe des 7 derniers jours ;
- derniers messages avec leur verdict ;
- répartition des verdicts et des niveaux de risque ;
- état des modèles champions (version, métriques) ;
- un message d'accueil s'affiche tant qu'aucun message n'a été analysé.

## 4. Messages

La page **Messages** (`/messages`) liste tous vos messages (email, SMS, imports).

- Filtres par canal (Tous / Email / SMS), par verdict (SPAM / HAM) et par risque
  (faible / moyen / élevé).
- Recherche plein texte (expéditeur, objet, contenu), débouncée.
- Pagination par 20 ; cliquez sur une ligne pour ouvrir le détail.
- Si vous arrivez depuis un import (`/messages?import_id=…`), un filtre « Import » est
  affiché et peut être retiré.

### Détail d'un message

Affiche le contenu complet, le verdict NLP avec la confiance, les signaux détectés, et
pour chaque lien : verdict URL, confiance, niveau de risque et indicateurs.

Actions disponibles :

- marquer **lu / non lu** ;
- pour les emails **Gmail** : ajouter/retirer le label SpamGuard, archiver, mettre à la
  corbeille (confirmation demandée) ;
- les SMS simulés sont identifiés et ne proposent pas d'action destructive.

> Un message ne peut jamais être supprimé depuis l'application ; les actions Gmail sont
> explicites et déclenchées par vous.

## 5. Historique

La page **Historique** (`/history`) présente une chronologie groupée par jour, du plus
récent au plus ancien, avec « Charger plus » (25 éléments par page). Idéal pour suivre
l'évolution des analyses dans le temps.

## 6. Importer des messages

La page **Imports** (`/imports`) permet d'analyser un lot de messages.

1. Glissez-déposez un fichier ou cliquez pour le sélectionner.
2. Formats acceptés : **.csv**, **.json**, **.txt** (10 Mo maximum).
3. Colonnes attendues :
   - CSV : `content` (obligatoire), `sender` et `subject` (optionnels) ;
   - JSON : liste d'objets avec les mêmes champs ;
   - TXT : un message par ligne.
4. Le traitement est lancé en arrière-plan ; la progression s'affiche et la liste se
   rafraîchit automatiquement pendant le traitement.
5. À la fin, consultez le rapport : lignes importées, doublons ignorés, lignes rejetées
   avec leur raison, et un lien vers les messages de cet import.

Les doublons (même contenu déjà analysé) sont ignorés pour éviter les analyses en double.

## 7. Analyseur de liens

La page **Analyser un lien** (`/links`) analyse une URL **sans jamais la visiter**.

- Saisissez une URL (le schéma `http://` est ajouté si besoin) et lancez l'analyse.
- Résultat : verdict `PHISHING`, `LÉGITIME` ou `À VÉRIFIER`, confiance, niveau de risque,
  indicateurs déclenchés (IP dans l'hôte, TLD suspect, mots-clés, `@`, punycode, port,
  entropie de l'hôte…), ainsi que la traçabilité du modèle.
- Les analyses de la session sont conservées dans une liste locale.
- Une légende explique chaque niveau.

> `À VÉRIFIER` signifie que le modèle est incertain : prudence, ne cliquez pas avant
> vérification par un autre moyen.

## 8. Connecter Gmail

> Nécessite que le serveur soit configuré (`GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`,
> `GMAIL_REDIRECT_URI`). Sinon, un message d'aide s'affiche.

1. **Paramètres → Connexion Gmail → Connecter Gmail** : vous êtes redirigé vers Google.
2. Autorisez la lecture de la boîte. Au retour, un bandeau confirme la connexion.
3. **Synchroniser** lit les emails récents (`max_results=50` par défaut), les analyse et
   crée les messages correspondants.
4. **Déconnecter** supprime les jetons stockés pour ce compte.

Aucune action n'est appliquée automatiquement à votre boîte : les labels, archivage et
corbeille restent manuels, depuis le détail d'un message.

## 9. Configurer un SMS Gateway

1. **Paramètres → SMS Gateway** : renseignez le fournisseur, le numéro Gateway (obligatoire),
   la référence de compte (optionnel) et le secret du webhook (laisser vide pour utiliser
   celui du serveur).
2. Enregistrez, puis copiez l'**URL du webhook** affichée et configurez-la chez votre
   fournisseur avec la signature HMAC SHA-256.
3. Chaque SMS reçu est analysé et apparaît dans **Messages** (canal SMS).
4. **Désactiver** coupe la réception.

Pour tester sans fournisseur, utilisez **Simuler un SMS** : le message est enregistré,
marqué `SIMULÉ`, et son verdict s'affiche immédiatement.

Détails techniques (payload, signature, codes d'erreur) : voir
[SMS_GATEWAY.md](SMS_GATEWAY.md).

## 10. Notifications

La page **Notifications** (`/notifications`) regroupe les alertes générées lors des
analyses (spam détecté, lien à risque, import terminé, etc.).

- Onglets **Toutes** / **Non lues**.
- Marquez une notification ou tout comme lu ; le compteur de la barre latérale se met à
  jour immédiatement.
- Les notifications ne contiennent pas de données sensibles inutiles (résumé seulement).

## 11. Paramètres

La page **Paramètres** (`/settings`) centralise :

- votre profil (nom, email, date de création) et la déconnexion ;
- l'état de la connexion Gmail (connecté / non connecté / non configuré) ;
- la configuration SMS Gateway et la simulation ;
- les modèles actifs : nom, version, algorithme, métriques, dataset et run, avec un bouton
  **Recharger** après un nouvel entraînement.

## 12. Comprendre les verdicts

| Verdict | Signification |
| --- | --- |
| **SPAM** | Message probablement indésirable. |
| **HAM** | Message probablement légitime. |
| **PHISHING** | Lien très probablement malveillant. |
| **LÉGITIME** | Lien probablement sûr. |
| **À VÉRIFIER** | Confiance insuffisante : ne cliquez pas, vérifiez autrement. |

Niveaux de risque des liens : **faible**, **moyen**, **élevé**, calculés à partir de la
confiance et des indicateurs.

> Les modèles sont entraînés sur des données synthétiques : les scores sont indicatifs et
> ne remplacent pas votre jugement. En cas de doute, ne cliquez pas.

## 13. Confidentialité et sécurité

- Les liens ne sont jamais ouverts ni visités par le serveur (protection SSRF).
- Les mots de passe sont stockés hachés (PBKDF2) ; les secrets OAuth/SMS sont chiffrés.
- Les jetons Gmail sont chiffrés au repos et supprimés à la déconnexion.
- Le webhook SMS est authentifié par signature HMAC.
- Les notifications et les journaux ne doivent pas contenir de contenu sensible inutile.

## 14. FAQ / dépannage

| Problème | Solution |
| --- | --- |
| « Identifiants invalides » | Vérifiez l'email et le mot de passe ; le compte doit exister. |
| « Email déjà utilisé » | Connectez-vous ou utilisez un autre email. |
| Gmail « Non configuré » | Renseignez les variables Gmail côté backend et redémarrez. |
| L'import échoue | Vérifiez l'extension, la taille (≤ 10 Mo) et la présence de `content`. |
| Des lignes sont ignorées | Doublons ou lignes sans contenu ; consultez le rapport. |
| Le SMS n'arrive pas | Vérifiez l'URL du webhook, le numéro Gateway et la signature. |
| Les modèles semblent obsolètes | **Paramètres → Recharger**, ou `POST /api/model/reload`. |
| `401` après un moment | Session expirée : reconnectez-vous. |

Pour aller plus loin : [README](../README.md), [Architecture](ARCHITECTURE.md),
[MLOps](MLOPS.md), [SMS Gateway](SMS_GATEWAY.md).
