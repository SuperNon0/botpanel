# Connexion & sécurité du panel

BotPanel est publié derrière la **passerelle Authentik de super-nono.cc**
(dépôt SuperNon0/site, `passerelle/docs/brancher-un-projet.md`). C'est Authentik
qui connecte les personnes : **BotPanel n'a plus de page de connexion, de mot de
passe ni de Cloudflare Access**.

| Qui | Par où | Qui vérifie |
|---|---|---|
| Une personne, dans un navigateur | `https://botpanel.super-nono.cc` | Authentik, puis BotPanel (`X-Passerelle-Cle`) |
| Un site, le hub, Home Assistant, Proxmox | `http://192.168.0.170:8080/api/…` en direct | le pare-feu Proxmox, puis BotPanel (jeton ou clé) |
| Claude (MCP) | `https://botpanel.super-nono.cc/api/mcp` | le guichet OAuth de BotPanel |

---

## 1. Les personnes

- La passerelle ajoute `X-Authentik-Email`, `-Name`, `-Groups`… et le secret
  `X-Passerelle-Cle`. BotPanel ne croit ces en-têtes **que si** la clé vaut
  `PASSERELLE_CLE` (kit `app/passerelle_auth.py`, copié tel quel). Sans la clé, ou
  avec une fausse : **401 « Connexion requise »**.
- **Comptes** : un compte par e-mail (en minuscules) dans la table `comptes`, créé à
  la première visite, nom et rôle mis à jour à chaque visite.
- **Rôle** : tiré des groupes Authentik. « authentik Admins » → `admin`, sinon
  `membre`. **BotPanel est réservé aux admins** : un membre voit « Réservé aux
  administrateurs » (403).
- **Suspendre quelqu'un dans BotPanel seulement** : Réglages → Comptes → Suspendre.
  Il ne peut plus entrer, et Claude est coupé pour lui.
- **Qui peut entrer sur le site** : se règle dans le hub (Sites → botpanel →
  « Réservé à certains groupes »).
- **Se déconnecter** : `/outpost.goauthentik.io/sign_out` (tous les sites).
  **Mon compte** (mot de passe, Google) : `https://auth.super-nono.cc/if/user/`.
- L'ancienne table `admin_auth` (mot de passe hashé, sans e-mail) est supprimée au démarrage.

## 2. Les machines

| Chemin | Protection |
|---|---|
| `POST /api/notify` | ouvert (déclenche seulement une notification existante) ; jeton `SERVICE_JETONS` accepté et noté ; **obligatoire** avec `NOTIFY_JETON_REQUIS=1` |
| `/api/integration/*` (module Home Assistant, webhooks Proxmox) | clé `X-API-Key` de BotPanel (Réglages → Intégrations) **ou** jeton `SERVICE_JETONS` |
| `/api/mcp` | jeton OAuth du guichet (Claude) ou jeton `SERVICE_JETONS` |
| `/manifest.webmanifest`, `/icones/…`, `/apple-touch-icon.png`, `/sw.js`, `/static/…`, `/health` | ouverts (inoffensifs) |

`SERVICE_JETONS=nom:jeton,nom2:jeton2` (jetons d'au moins 24 caractères ; le hub
en génère un : « Brancher un projet »). Une machine l'envoie en
`Authorization: Bearer <jeton>`.

Les **boutons webhook** de BotPanel signent leurs appels (`X-BotPanel-Timestamp`,
`X-BotPanel-Signature`) avec le secret de Réglages → Intégrations ; le hub vérifie
la signature sur `https://super-nono.cc/api/botpanel/decision`.

## 3. Ce qu'il faut régler

**`.env`** (voir `.env.example`) : `PASSERELLE_CLE`, `PASSERELLE_URL_SITE`,
`SERVICE_JETONS` (si des machines appellent BotPanel), `PASSERELLE_MCP_POUR`,
`PASSERELLE_MCP_FICHIER`. `PASSERELLE_MCP_SECRET` reste vide : la clé OAuth du
MCP est alors tirée de `PASSERELLE_CLE` et de l'adresse du site (propre à BotPanel).

**Hub** → Sites → botpanel → **Chemins ouverts sans connexion** :

```
/api/notify
/api/integration
/api/mcp$
/api/mcp/oauth/inscription
/api/mcp/oauth/jeton
/.well-known/oauth-protected-resource
/.well-known/oauth-authorization-server
```

(`/api/integration` seulement si Home Assistant ou Proxmox passent par l'adresse
publique ; en direct sur `192.168.0.170:8080`, inutile. Le manifeste et les icônes
sont déjà ouverts par le hub sur tous les sites.) **Jamais** `/api/mcp/oauth`
entier : `/api/mcp/oauth/autoriser` reste derrière Authentik.

**Pare-feu Proxmox** du LXC de BotPanel : entrée DROP par défaut, puis ACCEPT sur
le port 8080 depuis l'IP de la passerelle et depuis chaque machine qui appelle
BotPanel en direct (hub, autres sites, Home Assistant, Proxmox VE / PBS), SSH depuis
le réseau local.

**Vérifier** depuis le LXC de la passerelle :

```bash
./verifier-site.sh botpanel 192.168.0.170:8080 --page-privee /api/auth/comptes
```

## 4. Développer sur ton PC

`PASSERELLE_CLE` vide + `PASSERELLE_DEV_EMAIL=toi@exemple.fr` +
`PASSERELLE_DEV_ADMIN=1` : BotPanel fait comme si tu étais connecté. Dès que
`PASSERELLE_CLE` est rempli, ce mode est ignoré. Sans clé ni e-mail de dev,
**personne n'entre** (c'est voulu).

## 5. Bloqué dehors ?

- « Connexion requise » sur l'adresse publique : le site n'est pas encore ajouté au
  hub, ou `PASSERELLE_CLE` du `.env` de BotPanel n'est pas la même que celle de la
  passerelle. Corrige le `.env`, puis `sudo systemctl restart botpanel`.
- « Réservé aux administrateurs » : ajoute-toi au groupe « authentik Admins » dans
  Authentik.
- « Compte suspendu » : réactive-le depuis un autre compte admin, ou en base :
  `sqlite3 data/botpanel.db "UPDATE comptes SET actif = 1 WHERE email = 'toi@exemple.fr'"`.
