# Intégration SMS Gateway — SpamGuard AI

SpamGuard AI expose un webhook générique qui reçoit les SMS entrants d'un fournisseur
(SMS Gateway, agrégateur, passerelle interne) et les analyse comme n'importe quel message.

## 1. Principe

```text
Téléphone ──▶ Fournisseur SMS ──▶ POST /api/sms/gateway/webhook
                                        │
                                        ├─ 1. Parse du JSON (alias de clés)
                                        ├─ 2. Résolution du compte via le numéro Gateway
                                        ├─ 3. Vérification HMAC SHA-256 du corps brut
                                        ├─ 4. Déduplication (external_id / content_hash)
                                        └─ 5. Classification NLP + analyse des liens
                                                │
                                                └─▶ Message + Classification + Links
                                                    + Notifications éventuelles
```

- Endpoint **public** (pas de JWT) mais **authentifié par signature**.
- Aucun crawl de lien : seules les chaînes sont analysées.
- Les SMS ne peuvent pas être archivés/supprimés ; seule l'action `read/unread` est
  autorisée côté message SMS.

## 2. Configuration

### Depuis l'interface

**Paramètres → SMS Gateway** :

1. Fournisseur (ex. `mock-gateway`, `twilio`, `vonage`…).
2. Numéro Gateway (le numéro destinataire que le fournisseur utilisera).
3. Référence de compte (optionnel).
4. Secret du webhook (laisser vide pour utiliser `SMS_WEBHOOK_SECRET` du serveur).
5. Enregistrer, puis copier l'URL du webhook affichée.

### Via l'API

```powershell
curl -X POST http://localhost:8000/api/sms/gateway/configure `
  -H "Authorization: Bearer <token>" `
  -H "Content-Type: application/json" `
  -d '{
    "provider": "mock-gateway",
    "gateway_number": "+212600000001",
    "provider_account_ref": "account-ref",
    "webhook_secret": "un-secret-solide"
  }'
```

Statut et URL du webhook :

```powershell
curl http://localhost:8000/api/sms/gateway/status -H "Authorization: Bearer <token>"
```

Réponse :

```json
{
  "configured": true,
  "active": true,
  "provider": "mock-gateway",
  "gateway_number": "+212600000001",
  "webhook_url": "http://localhost:8000/api/sms/gateway/webhook",
  "webhook_status": "active"
}
```

Désactivation :

```powershell
curl -X DELETE http://localhost:8000/api/sms/gateway/disconnect -H "Authorization: Bearer <token>"
```

## 3. Contrat du webhook

`POST /api/sms/gateway/webhook`, `Content-Type: application/json`.

Le parseur accepte plusieurs conventions de nommage (voir
`backend/app/services/sms_gateway.py`) :

| Champ | Clés reconnues |
| --- | --- |
| Expéditeur | `from`, `sender`, `msisdn`, `phone`, `originator` |
| Destinataire | `to`, `recipient`, `destination`, `gateway_number` |
| Contenu | `text`, `message`, `body`, `content`, `sms` |
| Identifiant | `id`, `message_id`, `messageId`, `sms_id`, `uuid` |
| Date | `timestamp`, `received_at`, `date` (ISO 8601) |

Les clés peuvent aussi être imbriquées dans un objet `message` (certains fournisseurs).

Exemple minimal :

```json
{
  "id": "sms-123",
  "from": "+212611111111",
  "to": "+212600000001",
  "text": "Félicitations, vous avez gagné un cadeau : http://promo.xyz/win",
  "timestamp": "2026-12-05T10:30:00Z"
}
```

### Signature

En-tête par défaut : `x-spamguard-signature` (configurable via `SMS_SIGNATURE_HEADER`).

Valeur : HMAC-SHA256 **hexadécimal** calculé sur le **corps brut exact** de la requête,
avec le secret du webhook (celui du compte, sinon `SMS_WEBHOOK_SECRET`).

Python :

```python
import hashlib
import hmac
import json

import requests

secret = "un-secret-solide"
payload = {
    "id": "sms-123",
    "from": "+212611111111",
    "to": "+212600000001",
    "text": "Félicitations, vous avez gagné un cadeau : http://promo.xyz/win",
}
body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
signature = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()

response = requests.post(
    "http://localhost:8000/api/sms/gateway/webhook",
    data=body,
    headers={"Content-Type": "application/json", "x-spamguard-signature": signature},
    timeout=10,
)
print(response.status_code, response.json())
```

PowerShell :

```powershell
$body = '{"id":"sms-123","from":"+212611111111","to":"+212600000001","text":"Test http://promo.xyz/win"}'
$bytes = [Text.Encoding]::UTF8.GetBytes($body)
$secret = "un-secret-solide"

$hmac = [System.Security.Cryptography.HMACSHA256]::new()
$hmac.Key = [Text.Encoding]::UTF8.GetBytes($secret)
$signature = -join ($hmac.ComputeHash($bytes) | ForEach-Object { $_.ToString("x2") })

Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/api/sms/gateway/webhook" `
  -ContentType "application/json" `
  -Headers @{ "x-spamguard-signature" = $signature } `
  -Body $bytes
```

> Le corps signé doit être **identique octet pour octet** à celui envoyé. Évitez de
> re-sérialiser le JSON entre le calcul et l'envoi.

## 4. Réponses et codes HTTP

| Situation | Code | Corps |
| --- | --- | --- |
| SMS accepté et analysé | 200 | `{"status":"ok","message_id":42}` |
| Doublon (external_id ou contenu) | 200 | `{"status":"duplicate","message_id":42}` |
| JSON invalide | 400 | `{"detail":"Corps JSON invalide"}` |
| Signature absente/invalide | 401 | `{"detail":"Signature du webhook invalide"}` |
| Aucun numéro Gateway actif | 404 | `{"detail":"Aucun numéro Gateway actif…"}` |
| Contenu manquant | 422 | `{"detail":"Contenu SMS manquant"}` |

La déduplication vérifie d'abord `external_id` (si fourni), puis
`sha256("SMS:" + contenu nettoyé)` pour le même utilisateur. Un doublon ne crée ni message
ni notification.

## 5. Simulation hors-ligne

Pour tester sans fournisseur, utilisez la simulation authentifiée :

```powershell
curl -X POST http://localhost:8000/api/sms/gateway/simulate `
  -H "Authorization: Bearer <token>" `
  -H "Content-Type: application/json" `
  -d '{"sender":"+212622222222","content":"Vous avez gagné un iPhone http://promo.xyz/win"}'
```

La réponse contient le détail du message et `"simulated": true`. Le message est enregistré
et visible dans l'application (il est explicitement marqué comme simulé dans l'interface).

## 6. Intégrer un fournisseur réel

1. Créer un numéro chez le fournisseur et pointer son webhook vers l'URL fournie par
   `GET /api/sms/gateway/status`.
2. Configurer le même secret dans SpamGuard AI et, si le fournisseur le permet, dans sa
   console.
3. Vérifier que son payload contient au moins le contenu et le numéro destinataire. Sinon,
   ajouter un petit adaptateur qui mappe son format vers les clés reconnues.
4. Si le fournisseur signe différemment (ex. HMAC base64, en-tête propriétaire,
   Twilio `X-Twilio-Signature`), implémenter la vérification correspondante dans
   `verify_signature` ou dans le routeur. Le schéma fourni est volontairement générique.
5. En production, ajouter un rate limit, une allowlist d'IP fournisseur et des logs
   d'audit.

## 7. Dépannage

| Symptôme | Cause probable | Solution |
| --- | --- | --- |
| `401 Signature invalide` | Corps re-sérialisé, encodage différent, mauvais secret | Signer les octets exacts, vérifier le secret du compte / `SMS_WEBHOOK_SECRET`. |
| `404 Aucun numéro Gateway actif` | Le champ `to` ne correspond à aucun numéro actif | Vérifier le numéro configuré et que la config est active. |
| `duplicate` systématique | Même `id` ou même texte déjà reçu | Utiliser un identifiant unique par SMS ou modifier le contenu. |
| Le SMS n'apparaît pas | Mauvaise destination / config inactive | Vérifier `GET /api/sms/gateway/status` et les logs backend. |
| Signature OK en local, échoue en prod | Reverse proxy qui modifie le corps | Désactiver la réécriture, transmettre le corps brut tel quel. |

## 8. Tests automatisés

`backend/tests/test_api.py::test_sms_gateway_configuration_and_webhook` couvre :
configuration, statut, signature valide, doublon, signature invalide, simulation et
désactivation.

```powershell
Set-Location backend
python -m pytest tests/test_api.py -k sms -v
```
