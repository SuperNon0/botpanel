# Connexion & sécurité du panel

BotPanel est publié derrière la **passerelle Authentik de super-nono.cc**
(dépôt SuperNon0/site, `passerelle/docs/brancher-un-projet.md`). C'est Authentik
qui connecte les personnes : **BotPanel n'a plus de page de connexion, de mot de
passe ni de Cloudflare Access**.

| Qui | Par où | Qui vérifie |
|---|---|---|
| Une personne, dans un navigateur | `https://botpanel.super-nono.cc` | Authentik, puis BotPanel (`X-Passerelle-Cle`) |
| Un site, le hub, Home Assistant, Proxmox | `http://192.168.0.170:8080/api/…` en direct | le pare-feu Proxmox, puis BotPanel (clé de l'appareil) |
| Claude (MCP) | `https://botpanel.super-nono.cc/api/mcp` | le guichet OAuth du kit de la Passerelle |

---

## 1. Les personnes

- La passerelle ajoute `X-Authentik-Email`, `-Name`, `-Groups`… et le secret
  `X-Passerelle-Cle`. BotPanel ne croit ces en-têtes **que si** la clé est une clé
  acceptée (`cles_acceptees()` du kit `app/passerelle_kit/passerelle_auth.py`, copié
  tel quel : la clé de `site.json` écrit par l'agent du panel, sinon `PASSERELLE_CLE`). Sans la clé, ou
  avec une fausse : **401 « Connexion requise »**.
- **Comptes** : un compte par e-mail (en minuscules) dans la table `comptes`, créé à
  la première visite, nom et rôle mis à jour à chaque visite.
- **Rôle** : tiré des groupes Authentik. « authentik Admins » → `admin`, sinon
  `membre`. **BotPanel est réservé aux admins** : un membre voit « Réservé aux
  administrateurs » (403).
- **Les personnes se gèrent dans Authentik** (plus de section Comptes dans BotPanel).
  Un compte suspendu en base (`actif = 0`) ne peut plus entrer ni utiliser Claude.
- **Qui peut entrer sur le site** : se règle dans le hub (Sites → botpanel →
  « Réservé à certains groupes »).
- **Se déconnecter** : `/outpost.goauthentik.io/sign_out` (tous les sites).
  **Mon compte** (mot de passe, Google) : `https://auth.super-nono.cc/if/user/`.
- L'ancienne table `admin_auth` (mot de passe hashé, sans e-mail) est supprimée au démarrage.

## 2. Les machines : une clé par appareil

Chaque machine a **sa propre clé** `bp_…` (Paramètres → Intégrations → **Appareils
connectés** → Ajouter un appareil), envoyée en `Authorization: Bearer bp_…` ou
`X-API-Key: bp_…`. La Passerelle a la sienne (tous les sites passent par elle), Home
Assistant et Proxmox ont chacun la leur.

| Chemin | Droit demandé |
|---|---|
| `POST /api/notify` | notifications |
| `GET /api/integration/notifications` | notifications |
| `/api/integration/monitoring…` | monitoring |
| `/api/integration/state`, `/trigger`, `/proxmox/…` | integration |
| `GET /api/integration/tout` | integration **et** notifications (la clé, l'état et la liste en un appel) |
| `/api/integration/ping` | toute clé valable (rend son nom et ses droits) |

- Pas de clé, fausse ou révoquée → **401** ; sans le droit → **403** ; plus de 120
  appels par minute → **429**. Plus de `NOTIFY_JETON_REQUIS` : la clé est toujours
  obligatoire.
- Seule l'empreinte SHA-256 est gardée ; la clé n'est montrée qu'à la création (ou
  après « Régénérer »). Chaque appel est noté (200 derniers par clé).
- Les anciens `INTEGRATION_API_KEY` / `SERVICE_JETONS` sont repris une fois au
  démarrage (« Ancienne clé (Home Assistant) », « Ancien jeton 1 (nom) »), avec tous
  les droits. À remplacer par des clés neuves, puis à révoquer.

| Autres chemins | Protection |
|---|---|
| `/api/mcp` | jeton OAuth du guichet (Claude), servi par le kit |
| `/sante`, `/statut`, `/manifest.webmanifest`, icônes, `/sw.js`, `/static/…`, `/health` | ouverts (inoffensifs) |
| `/commun/…`, `/api/commun/…` | le kit se protège lui-même (personne connectée ou jeton du hub) |

Les **boutons webhook** de BotPanel signent leurs appels (`X-BotPanel-Timestamp`,
`X-BotPanel-Signature`) avec le secret de Paramètres → Intégrations ; le hub vérifie
la signature sur `https://super-nono.cc/api/botpanel/decision`.

## 3. Ce qu'il faut régler

**`.env`** (voir `.env.example`) : `PASSERELLE_CLE`, `PASSERELLE_URL_SITE`,
`PASSERELLE_MCP_POUR`, `PASSERELLE_MCP_FICHIER`. `PASSERELLE_MCP_SECRET` reste vide :
BotPanel prend alors `PASSERELLE_CLE` (avec l'adresse du site), comme avant, donc
les connexions de Claude restent valables. Quand l'agent du panel écrit `site.json`
(`PASSERELLE_SITE_JSON`), la clé du site vient de là.

**Style sans agent** : tant que l'agent n'a pas copié l'interface commune, le kit
la prend sur le hub (`https://super-nono.cc/commun/v1/`, ouvert sans connexion),
vérifie chaque fichier (SHA-256) et la garde dans `data/commun-secours/`. Adresse
du hub : `PASSERELLE_HUB_URL`, sinon déduite de `PASSERELLE_URL_SITE`. Le service
doit pouvoir écrire dans `data/` (c'est le cas avec `install_lxc.sh`).

**Hub** : il appelle `/api/notify` (envoi) et `GET /api/integration/notifications` (liste) en direct
(`http://192.168.0.170:8080`) avec **la clé de l'appareil « Passerelle »** à créer
dans Appareils connectés.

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
sont déjà ouverts par le hub sur tous les sites ; `/sante` est lu en local par
l'agent, pas besoin de l'ouvrir. Retirer `/mcp` de la liste par défaut du hub :
l'ancienne adresse n'existe plus.) **Jamais** `/api/mcp/oauth`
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
