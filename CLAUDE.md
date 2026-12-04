# CLAUDE.md — conventions du projet BotPanel

Instructions lues automatiquement par Claude Code à chaque session. À respecter
pour toute contribution.

## Règle : documentation à jour (IMPORTANTE)
- **À CHAQUE nouvelle fonctionnalité ou modification de comportement, mettre à
  jour le `README.md` dans le même changement** (section concernée : Sécurité,
  Fonctionnalités, Configuration, `.env`…). Une PR qui change le comportement
  sans toucher au README est incomplète.
- Mettre aussi à jour les docs concernées : `docs/CONNEXION.md` (auth),
  `.env.example` (nouvelle variable), `docs/V2-ROADMAP.md` (idée reportée en V2).
- Si un réglage devient configurable dans l'UI, le documenter (README + doc).

## Règle : futures nouveautés notées (IMPORTANTE)
- **Dès que l'utilisateur évoque ou décide une fonctionnalité future** (reportée,
  « pour plus tard », « pour la V2 »…), **la consigner dans `docs/V2-ROADMAP.md`**
  (quoi + pourquoi + décisions prises), pour ne rien perdre entre les sessions.
- Y sont déjà notés : intégration Home Assistant (notifications en entités +
  action avec autocomplétion, **sans pousser de valeurs depuis HA**), clé API
  (`X-API-Key`) sur `/api/notify` + webhooks (à faire avec l'HA).
- Quand une idée de la roadmap est implémentée, la **retirer de la roadmap** et la
  documenter dans le README.

## Sécurité (ne pas régresser)
- **Plus de Cloudflare Access, de JWT Cloudflare, de page de connexion ni de mot
  de passe** dans BotPanel : ne pas les réintroduire (voir la partie Connexion).
- Identité lue **uniquement** par `app/passerelle_auth.py` (via `app/passerelle.py`),
  avec contrôle de `X-Passerelle-Cle`. Ne jamais lire `X-Authentik-*` ailleurs.
- BotPanel est réservé au rôle `admin` (groupe « authentik Admins »), comptes par
  e-mail dans la table `comptes`. L'ancienne table `admin_auth` est supprimée (choix de Noë, 2026-12-04).
- Les **routes machine** restent ouvertes sans personne connectée et se
  protègent elles-mêmes : `/api/notify` (jeton `SERVICE_JETONS` accepté,
  obligatoire avec `NOTIFY_JETON_REQUIS=1`), `/api/integration/*` (clé `X-API-Key`
  ou `SERVICE_JETONS`), `/api/mcp` (OAuth ou `SERVICE_JETONS`).
- BotPanel EST le service de notifications : il envoie vers Discord lui-même. Les
  boutons webhook signent (`X-BotPanel-Signature`, format de `signature_valide()`).

## Workflow git
- Développer sur une **branche dédiée**, jamais directement sur `main`.
- Ne pas merger soi-même ni créer de PR sans demande explicite de l'utilisateur.

## Tests
- Vérifier au minimum : import de l'app (`create_app()`), et les garanties de
  sécurité (`tests/test_access_regressions.py` : faux `X-Authentik-*` sans la clé
  → 401, membre → 403, `/api/notify` et `/api/integration` ouverts aux machines,
  MCP OAuth de bout en bout).
- Dépendances : Python 3.11 ; installer `requirements.txt` **sans** `audioop-lts`
  (incompatible < 3.13).

## Design (Encre, kit 1.2)
1. `design-encre/` = copie **sans modification** de `passerelle/hub/hub/static/encre/`
   (dépôt SuperNon0/site). Les fichiers servis sont dans `app/web/static/encre/`.
   Ce qui est propre à BotPanel va dans `app/web/static/css/botpanel.css`.
2. **Pas de style « Verre »** (choix de Noë, 2026-12-03, retiré du kit en 1.2) : Réglages → Apparence ne propose que la couleur d'accent et le
   thème. Le script du `<head>` (`_encre_head.html`, clé localStorage
   « encre-apparence ») pose accent et thème avant l'affichage et pose **toujours**
   `data-theme`, même en automatique. `<html data-accent-defaut="lavande" data-style-defaut="encre">`.
3. Ordre dans le `<head>` : script d'apparence, `polices.css`, `encre.css`,
   `botpanel.css`, `encre.js` en `defer`.
4. Toutes les pages étendent `base.html` : menu de gauche sur ordinateur, barre
   d'onglets `.tabbar` sur téléphone (collée en bas, choix antérieur de Noë),
   feuille « Plus », recherche rapide. Réglages en liste (brique `reglages`).
   Couleurs **uniquement** par les jetons de `:root` (n'en inventer aucune), jamais
   d'`alert()`, `confirm()` ou `prompt()` (utiliser `Encre.toast` / `confirmBox` /
   `Encre.demander`). Vérifier la liste de la section 11 du LISEZMOI.
5. Écran d'accueil : `/manifest.webmanifest`, `/icones/…`, `/apple-touch-icon.png`
   à ces adresses exactes (ouvertes sans connexion par le hub).

## Connexion : passerelle Authentik (super-nono.cc)

> Bloc repris de `CLAUDE-passerelle.md` (kit de SuperNon0/site). Dans BotPanel
> (FastAPI, pas Flask) : le kit est `app/passerelle_auth.py` (copié tel quel),
> l'adaptateur est `app/passerelle.py` (`utilisateur(request)`, `machine(request)`,
> `assurer_compte`, `acces_mcp`, routes du guichet), et le garde `_auth_guard` de
> `app/api/server.py` tient lieu de `@admin_requis` (liste des chemins publics :
> `_PUBLIC_PREFIXES` / `_PUBLIC_EXACT`).

Ce site est publié derrière la passerelle de Noë (Authentik). Règles à respecter :

- **Pas de page de connexion, pas de mot de passe, pas de Cloudflare Access** dans
  l'app. Authentik connecte les personnes avant qu'elles n'arrivent ici.
- L'identité se lit **uniquement** avec `passerelle_auth.py` / `passerelle-auth.ts`
  (copié tel quel dans le projet, ne pas le réécrire) : `utilisateur()` /
  `lireUtilisateur()`. Ne jamais lire `X-Authentik-*` directement : ils ne valent
  que si `X-Passerelle-Cle` correspond à `PASSERELLE_CLE`.
- Une personne est identifiée par son **e-mail** (`X-Authentik-Email`), en minuscules.
  Admin = groupe « authentik Admins » (`u.admin`).
- Pages : `@connexion_requise` ou `@admin_requis`. API appelées aussi par des
  machines : `@personne_ou_machine`. Appels de machines seulement : `@machine_requise`.
- Tout ce qui est appelé par une machine (autre site sur l'IP locale, Home
  Assistant, webhook) arrive **sans** Authentik : vérifier un jeton
  (`SERVICE_JETONS`, `Authorization: Bearer`) ou une signature HMAC
  (`signature_valide`). Jamais de chemin public qui modifie des données sans vérification.
- **MCP (connecteur Claude)** : le site est son propre guichet OAuth (modèle
  RecipeLog), voir `passerelle/docs/mcp-oauth.md`. Rien à créer dans Authentik.
  - Flask : `brancher_mcp(app, nom="…")` puis `@mcp_requis` sur `/api/mcp`.
    TypeScript : `guichetMcp(req, "…")` en tête du routeur, `accesMcp(req)` dans `/api/mcp`.
    Ne pas réécrire l'OAuth, ne pas inventer de clé dans l'URL ni d'en-tête.
  - Serveur MCP sur `/api/mcp` uniquement. Chemins publics dans le hub :
    `/api/mcp$`, `/api/mcp/oauth/inscription`, `/api/mcp/oauth/jeton`,
    `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`.
    `/api/mcp/oauth/autoriser` et `/deconnecter` restent derrière Authentik.
  - `.env` : `PASSERELLE_URL_SITE=https://<site>.super-nono.cc`,
    `PASSERELLE_MCP_SECRET` (facultatif : vide = clé tirée de `PASSERELLE_CLE` et de l'adresse du site ; ne pas le demander à Noë), `PASSERELLE_MCP_POUR`
    (`admins` par défaut, `tous` ou un groupe), `PASSERELLE_MCP_FICHIER` (dossier sauvegardé).
  - Bouton « Déconnecter Claude » dans l'admin : `POST /api/mcp/oauth/deconnecter`.
  - Dans Claude : adresse `https://<site>.super-nono.cc/api/mcp`, Client ID et secret vides.
- **Comptes** : un compte local par e-mail, créé à la première visite (modèle :
  `exemple_comptes.py` du kit). Rôles et suspension dans le site ; qui peut
  **entrer** se règle dans le hub (« Réservé à certains groupes »), pas dans l'app.
- **Pages ouvertes à tous** (ex. salon de jeu par QR code, WebSocket) : chemins
  publics déclarés dans le hub, aucune lecture d'identité Authentik dessus,
  actions limitées, jamais d'action d'admin.
- **Appli sur l'écran d'accueil** : `/manifest.webmanifest`, icônes dans `/icones/`,
  `/apple-touch-icon.png` à la racine, entrée « Ajouter à l'écran d'accueil » dans
  Réglages. Le hub laisse toujours passer ces chemins sans connexion (le téléphone
  les lit sans cookie) : ne les déplace pas, sinon le raccourci prend l'icône de la
  page de connexion.
- Lien « Se déconnecter » : `/outpost.goauthentik.io/sign_out`.
  Lien « Mon compte » : `https://auth.super-nono.cc/if/user/`.
- Tout nouveau chemin public doit être ajouté dans le hub (Sites → le site →
  Chemins ouverts sans connexion) et signalé à Noë.
- Notifications : via BotPanel (`POST {BOTPANEL_URL}/api/notify`, adresse locale), jamais Discord en direct.
- Dev local : `PASSERELLE_CLE` vide + `PASSERELLE_DEV_EMAIL=...` (+ `PASSERELLE_DEV_ADMIN=1`).
- Variables `.env` : `PASSERELLE_CLE`, `SERVICE_JETONS` (format `nom:jeton,nom2:jeton2`, jetons d'au moins 24 caractères).

Guides complets : `passerelle/docs/brancher-un-projet.md` et `passerelle/docs/mcp-oauth.md` du dépôt SuperNon0/site.

## Stack (rappel)
FastAPI + uvicorn + discord.py dans une même boucle asyncio ; SQLite/aiosqlite ;
templates Jinja2 ; design « encre » (kit dans `design-encre/`, servi depuis
`app/web/static/encre/` ; couche panel `static/css/botpanel.css`). Couleurs
uniquement via les jetons de `encre.css`, jamais d'`alert/confirm/prompt`
(utiliser `Encre.toast` / `confirmBox` / `Encre.demander`).
