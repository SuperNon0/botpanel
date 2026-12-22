# API — envoyer une notification depuis un autre projet

BotPanel expose une API très simple pour que **n'importe quel projet** puisse
déclencher une notification Discord. Le principe :

1. Tu crées la notification **une fois** dans BotPanel (titre, message, couleur,
   channel, boutons…) et tu lui donnes un **slug** (identifiant).
2. Ton projet envoie une simple requête HTTP avec ce slug.
3. BotPanel s'occupe de tout le reste (mise en forme, envoi Discord).

> ✅ Ton projet n'a **rien à savoir** de Discord : il envoie juste un slug. Toute la
> notification est gérée côté BotPanel — tu peux la modifier quand tu veux sans
> retoucher le projet.

---

## Endpoint

```
POST  {BOTPANEL_URL}/api/notify
Authorization: Bearer bp_…
Content-Type: application/json

{ "id": "<slug_de_la_notification>" }
```

- `{BOTPANEL_URL}` = l'adresse de ton BotPanel, ex. `http://192.168.1.20:8080`
  (ou ton domaine si exposé, ex. `https://botpanel.exemple.com`).
- `id` = le **slug** de la notification créée dans le panel.

### Authentification

Depuis la version 2.0.0, **chaque appareil a sa propre clé**, obligatoire :

1. BotPanel → **Paramètres → Intégrations → Appareils connectés → Ajouter un appareil**.
2. Donne-lui un nom (le nom du projet) et le droit **notifications**.
3. Copie la clé `bp_…` : elle n'est montrée **qu'une fois** (sinon « ⋯ » → Régénérer).

Envoie-la dans l'en-tête `Authorization: Bearer bp_…` (ou `X-API-Key: bp_…`),
jamais dans l'adresse. Une clé peut être révoquée à tout moment ; chaque appel est
noté (le « ? » de l'appareil montre les 10 derniers).

> Les sites de la Passerelle passent par **la clé de la Passerelle** : ils n'ont rien
> à régler eux-mêmes.

### Réponses

| Code | Signification |
|------|---------------|
| `200` | Notification envoyée. Corps : `{"status": "sent", "message_id": "..."}` |
| `401` | Pas de clé, clé fausse ou révoquée |
| `403` | La clé n'a pas le droit « notifications » |
| `404` | Slug inconnu |
| `502` | La notification existe mais l'envoi a échoué (channel introuvable, Discord a refusé…) : détail dans l'Historique |
| `422` | Corps JSON invalide (champ `id` manquant) |
| `429` | Plus de 120 appels par minute pour cette clé : réessaie dans une minute |

---

## Texte dynamique — variables `{var:...}`

Ton projet peut injecter des **valeurs dynamiques** dans la notification (nombres,
noms, durées…). Tu écris des **trous** dans le template de la notification (côté
panel), et tu les remplis à l'envoi via le champ `vars`.

**1. Dans le panel**, écris ta notification avec des `{var:nom}` dans le titre, le
message ou les champs :

> Titre : `✅ Backup VM {var:vmid} terminé`
> Message : `Durée : {var:duree} · Taille : {var:taille|inconnue}`

**2. Depuis ton projet**, envoie les valeurs :

```json
POST /api/notify
{
  "id": "backup_done",
  "vars": { "vmid": "100", "duree": "2m34s", "taille": "2.1 Go" }
}
```

**Résultat sur Discord** :
> ✅ Backup VM **100** terminé
> Durée : 2m34s · Taille : 2.1 Go

### Syntaxe des variables

| Écriture dans le template | Comportement |
|---------------------------|--------------|
| `{var:nom}` | Remplacé par la valeur envoyée ; **vide** si non fournie |
| `{var:nom\|défaut}` | Remplacé par la valeur, ou par `défaut` si non fournie |

- Les noms de variables : lettres, chiffres, underscore (ex. `vmid`, `user_name`).
- Les valeurs sont converties en texte. Tu peux même mettre du **Markdown** dans le template autour des variables (`**{var:duree}**`).
- `vars` est **optionnel** : sans lui, les `{var:...}` prennent leur valeur par défaut (ou restent vides).
- Les `{var:...}` fonctionnent dans le **titre, le message, les champs, le footer**,
  la **miniature** ET la **grande image** — pratique pour une affiche de film/série
  dynamique. Exemple : mets `{var:poster}` dans le champ *Grande image (URL)* de la
  notification, puis envoie `"vars": { "poster": "https://.../affiche.jpg" }` → l'affiche
  s'affiche en grand dans l'embed Discord.
- Ils fonctionnent aussi dans les **boutons lien** (adresse à ouvrir, ex.
  `{var:lien}`) et les **boutons webhook** (URL appelée + données envoyées, remplies
  au moment du clic). Détails et vérification de la signature : README, section
  *Boutons lien et webhook*.

---

## Exemples

### cURL
```bash
curl -X POST http://192.168.1.20:8080/api/notify \
  -H "Authorization: Bearer $BOTPANEL_CLE" \
  -H "Content-Type: application/json" \
  -d '{"id": "backup_termine"}'
```

### Python
```python
import os

import requests

BOTPANEL_URL = "http://192.168.1.20:8080"
BOTPANEL_CLE = os.environ["BOTPANEL_CLE"]  # bp_…

def notify(slug: str, **vars) -> None:
    body = {"id": slug}
    if vars:
        body["vars"] = vars
    requests.post(f"{BOTPANEL_URL}/api/notify", json=body, timeout=5,
                  headers={"Authorization": f"Bearer {BOTPANEL_CLE}"})

# simple
notify("backup_termine")
# avec variables dynamiques
notify("backup_done", vmid="100", duree="2m34s", taille="2.1 Go")
```

### Node.js (fetch)
```js
const BOTPANEL_URL = "http://192.168.1.20:8080";
const BOTPANEL_CLE = process.env.BOTPANEL_CLE; // bp_…

async function notify(slug) {
  await fetch(`${BOTPANEL_URL}/api/notify`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${BOTPANEL_CLE}` },
    body: JSON.stringify({ id: slug }),
  });
}

await notify("backup_termine");
```

### PHP
```php
$url = "http://192.168.1.20:8080/api/notify";
$ch = curl_init($url);
curl_setopt_array($ch, [
  CURLOPT_POST => true,
  CURLOPT_HTTPHEADER => ["Content-Type: application/json", "Authorization: Bearer " . getenv("BOTPANEL_CLE")],
  CURLOPT_POSTFIELDS => json_encode(["id" => "backup_termine"]),
  CURLOPT_RETURNTRANSFER => true,
]);
curl_exec($ch);
curl_close($ch);
```

### Bash (fonction réutilisable)
```bash
BOTPANEL_URL="http://192.168.1.20:8080"
BOTPANEL_CLE="bp_…"
notify() { curl -s -X POST "$BOTPANEL_URL/api/notify" \
  -H "Authorization: Bearer $BOTPANEL_CLE" \
  -H "Content-Type: application/json" -d "{\"id\": \"$1\"}" > /dev/null; }

notify "backup_termine"
```

### Home Assistant (`rest_command`)
```yaml
rest_command:
  bot_discord:
    url: "http://192.168.1.20:8080/api/notify"
    method: POST
    content_type: "application/json"
    headers:
      Authorization: !secret botpanel_cle
    payload: '{"id": "{{ id }}"}'
```
Avec, dans `secrets.yaml` : `botpanel_cle: "Bearer bp_…"`.
Puis dans une automatisation :
```yaml
action:
  - service: rest_command.bot_discord
    data:
      id: "backup_termine"
```

---

## Bonnes pratiques d'intégration

Pour tes futurs projets, mets ces deux valeurs dans la **configuration** (fichier
`.env`, variables d'environnement, settings…) plutôt qu'en dur dans le code :

```env
BOTPANEL_URL=http://192.168.1.20:8080
BOTPANEL_CLE=bp_…
```

Et garde une petite fonction `notify(slug)` (voir exemples ci-dessus) que tu appelles
partout où le projet doit prévenir. Ainsi, changer l'adresse de BotPanel ne demande
qu'une seule modification.

## Dépannage

- **`401`** : la clé manque, est fausse ou a été révoquée/régénérée — crée-en une
  dans Appareils connectés.
- **`403`** : la clé existe mais n'a pas le droit « notifications ».

- **`404`** : vérifie que le slug existe bien dans BotPanel (page Notifications) et
  qu'il est écrit exactement pareil (minuscules, underscores).
- **`502`** : la notification existe mais Discord a refusé l'envoi ou le salon a
  disparu : le détail est dans l'Historique de BotPanel.
- **Connexion refusée / timeout** : le projet n'atteint pas BotPanel — vérifie
  l'adresse, le port, et que les deux sont sur le même réseau (ou le tunnel).
- **Rien n'arrive sur Discord alors que la réponse est `200`** : le bot n'est
  peut-être pas connecté, ou le channel de la notification n'existe plus — regarde
  la page **Historique** du panel.

---

## Créer une notification depuis un site (Passerelle)

`POST {BOTPANEL_URL}/api/integration/notifications` (droit **notifications**) :

```json
{"slug": "recette_prete", "title": "Recette prête", "message": "{var:nom} est prête",
 "buttons": [{"label": "Ajouter", "action": "webhook", "url": "https://…"}]}
```

| Code | Signification |
|------|---------------|
| `201` | Créée dans le groupe « Passerelle » : `{"ok": true, "id": …}` |
| `200` | Le slug existe déjà, rien n'est touché : `{"ok": true, "existe": true, "id": …}` |
| `422` | Données invalides (ex. bouton webhook sans adresse) ou pas de salon : « Choisis le salon par défaut dans BotPanel → Paramètres → Intégrations » |

`channel_id` est facultatif : sans lui, BotPanel prend le salon par défaut de la
Passerelle (Paramètres → Intégrations). `GET` sur la même adresse liste les
notifications.
