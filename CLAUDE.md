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
  action avec autocomplétion, **sans pousser de valeurs depuis HA**), options des
  commandes slash.
- Quand une idée de la roadmap est implémentée, la **retirer de la roadmap** et la
  documenter dans le README.

## Sécurité (ne pas régresser)
- **Plus de Cloudflare Access, de JWT Cloudflare, de page de connexion ni de mot
  de passe** dans BotPanel : ne pas les réintroduire (voir la partie Connexion).
- Identité lue **uniquement** par `passerelle_auth.py` du kit (`app/passerelle_kit/`,
  via `app/passerelle.py`), avec contrôle de `X-Passerelle-Cle` (`cles_acceptees()` :
  clé de `site.json` écrit par l'agent, sinon `PASSERELLE_CLE`). Ne jamais lire
  `X-Authentik-*` ailleurs.
- BotPanel est réservé au rôle `admin` (groupe « authentik Admins »), comptes par
  e-mail dans la table `comptes`. L'ancienne table `admin_auth` est supprimée (choix de Noë, 2026-12-04).
- Les **routes machine** (`/api/notify`, `/api/integration/*`) demandent **toujours
  une clé par appareil** (`app/cles_api.py`, garde `_garde_machine` de
  `app/api/server.py`) : `Authorization: Bearer bp_…` ou `X-API-Key`, jamais dans
  l'URL ni en clair dans les logs (6 premiers caractères au plus) ; seule l'empreinte
  SHA-256 est en base, comparée avec `hmac.compare_digest`. Droits `notifications`,
  `monitoring`, `integration` ; 401 sans clé / clé révoquée, 403 sans le droit, 429
  au-delà de 120 appels/min. Plus de `SERVICE_JETONS` ni de `NOTIFY_JETON_REQUIS`
  (repris une fois en clés au démarrage). `/api/mcp` : OAuth de Claude (kit).
- BotPanel EST le service de notifications : il envoie vers Discord lui-même. Les
  boutons webhook signent (`X-BotPanel-Signature`, format de `signature_valide()`).

## Workflow git
- Développer sur une **branche dédiée**, jamais directement sur `main`.
- Ne pas merger soi-même ni créer de PR sans demande explicite de l'utilisateur.

## Tests
- Vérifier au minimum : import de l'app (`create_app()`), et les garanties de
  sécurité (`tests/test_access_regressions.py` : faux `X-Authentik-*` sans la clé
  → 401, membre → 403, `/api/notify` et `/api/integration` avec clé d'appareil,
  MCP OAuth de bout en bout ; `tests/test_cles_api.py` : 401/403/429, clé jamais
  en clair, reprise des anciennes clés). `tests/conftest.py` isole le kit (pas de
  vrai `site.json`).
- Dépendances : Python 3.11 ; `requirements.txt` n'installe `audioop-lts` qu'à
  partir de Python 3.13 (marqueur). Le module Home Assistant se teste sans HA
  (`tests/test_ha_component.py`, modules de remplacement).

## Panel de la Passerelle (kit, depuis la 2.0.0)
1. `app/passerelle_kit/` = `passerelle_kit.py`, `passerelle_auth.py`, `LISEZMOI.md`,
   `cas.json` copiés **sans modification** depuis SuperNon0/site
   (`passerelle/kits/python/`, `passerelle/kits/cas.json`,
   `passerelle/hub/hub/static/kit/`). **Ne jamais les modifier** : s'il manque
   quelque chose, le dire à Noë.
   L'agent les remplace sur le serveur à chaque mise à jour : le site peut avoir un kit
   plus récent que celui du dépôt.
2. `app/kit.py` : appli Flask qui ne porte que le kit (`Kit(id="botpanel",
   identite="seul")`), montée **en dernier** à la racine de FastAPI (a2wsgi). Le kit
   sert `/commun/v1/…`, `/api/commun/…`, `/sante`, `/statut`, manifeste, icônes,
   `/sw.js`, `/reglages`, `/api/mcp` + guichet OAuth : ne pas recréer ces routes en
   FastAPI. `_auth_guard` les laisse passer (`K.pour_le_kit`). Pour appeler du code
   async depuis le kit : `executer(coro)` (une seule fonction,
   `run_coroutine_threadsafe(...).result(timeout=20)`).
3. Mise à jour, Mes données (`kit.donnees`, format `botpanel-export/1`, anciens
   exports encore lus), Apparence, Mon compte, Sur le téléphone, Claude : sections
   communes du kit. Plus de mise à jour maison (`deploy/update.sh` supprimé).
4. Outils Claude : schémas dans `app/mcp_outils.py`, déclarés par `kit.outil` dans
   `app/kit.py` (mêmes noms et paramètres, `genre` lire/modifier/supprimer, titre en
   français). Suppression = `confirm="OUI"`. Nouvel outil → l'ajouter à `TOOLS`,
   `HANDLERS` **et** `TITRES_OUTILS`.
   `verifier` (outil `site`) ouvre les pages de `kit.menu` et de `kit.parcours`, FastAPI
   comprises : une page hors de la barre → l'ajouter à `kit.parcours`.
5. **L'IA passe toujours par le hub** : `kit.ia(consigne, texte, schema=…, usage=…)`, dans
   `asyncio.to_thread` (l'appel bloque jusqu'à 100 s). Jamais de clé Anthropic ni d'appel direct
   à Claude dans BotPanel. `/demande` (`app/demande.py`) est en **lecture seule** et n'envoie que
   des noms, puis les valeurs utiles : ne pas y ajouter d'action.
6. `passerelle.json` (racine) décrit le site à l'agent ; `nouveautes.json` (racine,
   la plus récente d'abord) donne la version : à compléter à chaque version.

## Design (interface commune de la Passerelle)
1. Chaque page met dans son `<head>` (`_tete.html`) `/commun/v1/commun.css` et
   `/commun/v1/commun.js` (thème Encre et barre commune servis par le kit), puis `botpanel.css`.
   **Jamais de `?v=` écrit à la main** : `Pages` (`app/api/routes/web.py`) ajoute l'empreinte
   (`kit.versionner`) et envoie la page en `Cache-Control: no-cache`. Toute page HTML passe donc
   par `templates.TemplateResponse`. En JS, une icône commune s'écrit avec `icone("nom")` (`ui.js`).
   Sans copie de l'agent, le kit prend l'interface sur le hub (`PASSERELLE_HUB_URL`,
   sinon déduite de `PASSERELLE_URL_SITE`) et la garde dans `data/commun-secours/`.
   **Aucune copie maison** du style dans le dépôt (ni `encre.css` ni `design-encre/`).
   Ce qui est propre à BotPanel va dans
   `app/web/static/css/botpanel.css`.
2. **Pas de style « Verre »**, pas de vert ajouté : le thème Encre tel quel.
3. **La barre est dessinée par le hub** (depuis la 2.1.0) : menu de gauche, barre
   du haut, onglets du téléphone, « Plus », bas de barre (Paramètres, Aide, Se
   déconnecter). BotPanel déclare ses pages avec `kit.menu` dans `app/kit.py` (voir
   `passerelle/docs/barre-commune.md` de SuperNon0/site) ; `page` = l'`active_page`
   de `<body data-page>`. **Ne jamais redessiner de barre** : `base.html` garde
   seulement le squelette `.app` > `.main` > `main.pages.bp-pages`. Ni Paramètres ni
   Se déconnecter dans `kit.menu`, pas de recherche Ctrl K dans le site. Nouvelle page
   de menu → un `kit.menu` de plus, rien dans les gabarits. Couleurs **uniquement** par les jetons de
   `:root`, jamais d'`alert()`, `confirm()` ou `prompt()` (`Encre.toast` /
   `Encre.confirmer` / `Encre.demander`). Pas d'emoji dans l'interface du site
   (permis dans les messages Discord).
4. Paramètres (`/parametres`, page commune) : sections BotPanel déclarées dans
   `app/kit.py` (Général en `Reglage`, Couleurs / Channels Discord / Intégrations en
   `libre=True` dessinées par `Commun.section` dans `static/js/parametres.js`).
   Chaque explication dans un « ? » (`<button type="button" class="q" data-t="…"
   data-d="…">?</button>`), un seul bouton principal, le reste dans « ⋯ »
   (`Encre.menu`).
5. **Ne jamais redéfinir l'interface commune** (règle de Noë, 10/12/2026 ; point
   **B17** de Sites → Vérification). Une modification faite sur le hub doit changer
   tous les sites, sans prompt par site. Donc, dans `botpanel.css`, les `<style>`
   des gabarits et les `style="…"` :
   - aucune règle sur une classe commune seule : `.tabbar`, `.tab`, `.side`,
     `.side-it`, `.top`, `.pages`, `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`,
     ni les autres briques d'Encre (`.btn`, `.carte`, `.liste-r`, `.seg`, `.conf`…) ;
   - aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`,
     `--accent`, `--ok`, `--prog`, `--danger`, `--warn`, `--glass`, `--tab-h`,
     `--tt`, les polices…). Les alias à BotPanel (`--accent2`, `--border`…) qui
     renvoient vers Encre restent permis ;
   - aucun `backdrop-filter` : le seul flou de la charte est celui de la barre du
     bas, réglé par Encre.
   Ce que BotPanel ajoute a ses propres classes (`bp-`, `gf-`…), écrites avec les
   jetons. Pour une variante d'un élément commun, poser une classe à soi dessus
   (`.pages.bp-pages`, `.seg.bp-seg`), jamais une règle sur la classe commune
   seule. S'il manque quelque chose dans Encre, le dire à Noë : ça s'ajoute au hub,
   pour tous les sites.
6. **Aucune animation dans BotPanel** (règle de Noë, 26/12/2026) : ni `@keyframes`, ni
   `.animate()`. Elles viennent toutes du hub (`Anim.…`, `Encre.occupe`, `Encre.animerEntree`,
   `data-nombre`, `.vb` : `passerelle/docs/animations.md` de SuperNon0/site), appelées avec
   `window.Anim && …`. Il en manque une → la demander au projet Hub. Une liste qu'on range passe
   par `rangerLignes` (`static/js/editor.js`). Un test le vérifie (`tests/test_relecture_3.py`).
7. Écran d'accueil : `/manifest.webmanifest`, `/icone-192.png`, `/icone-512.png`,
   `/icone-maskable.png`, `/apple-touch-icon.png` (fichiers dans
   `app/web/static/icones/`), servis par le kit.

## Connexion : passerelle Authentik (super-nono.cc)

> Bloc repris de `CLAUDE-passerelle.md` (kit de SuperNon0/site). Dans BotPanel
> (FastAPI, pas Flask) : le kit est dans `app/passerelle_kit/` (copié tel quel),
> l'adaptateur est `app/passerelle.py` (`utilisateur(request)`, `assurer_compte`),
> le MCP et son guichet sont servis par le kit (`app/kit.py`), et le garde
> `_auth_guard` de `app/api/server.py` tient lieu de `@admin_requis` (chemins
> publics : `_PUBLIC_PREFIXES`, adresses du kit : `K.pour_le_kit`). Les machines
> utilisent des clés par appareil (`app/cles_api.py`), pas `SERVICE_JETONS`.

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
- Dev local : `PASSERELLE_CLE` vide + `PASSERELLE_DEV_EMAIL=...` (+ `PASSERELLE_DEV_ADMIN=1`),
  sans `site.json` (`PASSERELLE_SITE_JSON` vers un fichier absent).
- Variables `.env` : `PASSERELLE_CLE`, `PASSERELLE_SITE_JSON`, `PASSERELLE_DONNEES`.
  Les machines ont des clés par appareil (Paramètres → Intégrations → Appareils connectés).

Guides complets : `passerelle/docs/brancher-un-projet.md` et `passerelle/docs/mcp-oauth.md` du dépôt SuperNon0/site.

## Stack (rappel)
FastAPI + uvicorn + discord.py dans une même boucle asyncio ; SQLite/aiosqlite ;
templates Jinja2 ; kit de la Passerelle (Flask via a2wsgi) ; interface commune
`/commun/v1/` + couche panel `static/css/botpanel.css`. Couleurs uniquement via les
jetons, jamais d'`alert/confirm/prompt` (`Encre.toast` / `Encre.confirmer` /
`Encre.demander`).
