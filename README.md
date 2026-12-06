<p align="center">
  <img src="app/web/static/favicon.svg" width="96" alt="BotPanel">
</p>

<h1 align="center">BotPanel</h1>

Bot Discord × Home Assistant, administré depuis un site web dédié.  
Hébergé dans un conteneur LXC Proxmox.

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![discord.py 2.4](https://img.shields.io/badge/discord.py-2.4-5865F2)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)

## Fonctionnalités

- **Notifications Discord** configurables depuis le site — HA n'a qu'un seul appel à faire (`rest_command.bot_discord` avec `id: <slug>`)
- **Trois modes d'envoi** par notification : *Direct* (channel texte), *Thread* (fil dans un channel texte, regroupé par groupe), *Forum* (post dans un channel forum Discord)
- **Boutons interactifs** (persistants, survivent au timeout 15 min et aux redémarrages) : Supprimer, Snooze, et boutons d'action au choix : **service Home Assistant**, **lien** (ouvre une page, ex. `{var:lien}`) ou **webhook** (BotPanel appelle ton site, signé HMAC) — voir [Boutons lien et webhook](#boutons-lien-et-webhook)
- **Commandes slash Discord** : deux commandes fixes (`/ha`, `/clear`) + commandes personnalisées entièrement gérées depuis le site (répondre seulement / service / script / scène / notification), avec réponse contenant les **vraies valeurs HA**, en carte (titre, couleur, image), privée ou publique, et **boutons d'action HA**
- **Monitoring temps réel** : messages épinglés édités à intervalle configurable (min. 30 s), recréés automatiquement si supprimés côté Discord, avec **aperçu des vraies valeurs**, unité HA automatique, arrondi, texte libre, images et **boutons d'action HA / « Actualiser »**
- **Templates dans les champs** : syntaxe BotPanel (`{state:sensor.x}`, `{attr:sensor.x:attr}`, `{unit:sensor.x}`) et Jinja HA natif (`{{ states('...') }}`, `{{ state_attr(...) }}`)
- **Texte dynamique via l'API** : variables `{var:nom}` (avec valeur par défaut `{var:nom|défaut}`) remplies par n'importe quel projet — voir [docs/API.md](docs/API.md)
- **Images** : miniature (petite) et **grande image** (affiche), toutes deux compatibles avec les variables — idéal pour une affiche de film/série envoyée dynamiquement (Sonarr, Radarr…)
- **Autocomplétion live** des entités HA, services HA et channels Discord dans tous les formulaires
- **Page Paramètres** rangée en **blocs repliables** (Général, Couleurs, Channels Discord, Intégrations, Sécurité, Sauvegarde) : presets de couleurs (créables aussi depuis les éditeurs) et channels favoris, liste des forums détectés, gestion des threads/posts actifs, mise à jour et redémarrage depuis l'UI
- **Page Historique** : logs de tous les envois et clics de boutons, avec **origine de l'envoi** (Home Assistant / Proxmox / API / Manuel / Test), filtre et purge
- **Intégration Home Assistant native** : composant HA officiel (boutons par notification, action `botpanel.envoyer`, capteurs d'état), sécurisé par une clé API
- **Intégration Proxmox VE / PBS** : les backups/sync envoient leurs notifs directement à BotPanel (webhook natif), avec variables `{var:...}` et couleur auto selon le statut
- **Serveur MCP intégré** sur `/api/mcp`, branché à Claude **par OAuth** (bouton « Se connecter », connexion Authentik, « Autoriser ») : **Claude peut piloter BotPanel** — lister/déclencher/créer/**modifier**/**supprimer** des notifications (boutons d'action HA, images), **créer/modifier/supprimer/exécuter des commandes slash**, **créer/modifier/supprimer/envoyer des blocs de monitoring**, gérer les **couleurs préconfigurées** et les **salons favoris**, choisir la **destination** de chaque envoi (salon, fil, post forum nouveau ou existant, mention), dupliquer / prévisualiser, lister les salons, forums et fils Discord, statistiques, purge de l'historique, redémarrage, mise à jour pilotée du site, envoyer un message ponctuel, lire l'état, l'**historique** et les **erreurs**. Voir [`docs/MCP.md`](docs/MCP.md)
- **Aide contextuelle** : des petits « ? » partout ouvrent une feuille d'explication (fini la page Aide séparée)
- **Aperçu live avec vraies valeurs HA** : l'éditeur de notification résout `{state:...}`/`{attr:...}`/Jinja avec les valeurs réelles récupérées en direct
- **Connexion par la passerelle Authentik** de super-nono.cc : pas de page de connexion ni de mot de passe dans BotPanel, un compte par e-mail créé à la première visite, réservé au groupe « authentik Admins », suspension possible dans Réglages → Comptes
- **PWA installable** + interface animée (respecte « réduire les animations »), squelettes de chargement, états vides illustrés
- **Design « encre » 1.2** (sans le style Verre, retiré du kit ; thème clair / sombre automatique, 5 couleurs d'accent au choix, DM Serif Display + Archivo + DM Mono servies par le site) : barre d'onglets collée en bas sur mobile, menu à gauche sur ordinateur, recherche rapide Ctrl K, listes en tuiles avec recherche, éditeurs avec aperçu Discord collant et barre Enregistrer toujours visible

## Le site web

Le site est l'interface d'administration du bot, accessible sur `http://IP_LXC:8080`. Il regroupe plusieurs sections : Accueil, Notifications, Commandes, Monitoring, Historique et Paramètres.

> **Aide contextuelle** : partout où c'est utile, un petit **« ? »** ouvre une feuille d'explication (slug, mode d'envoi, placeholders, clé API, Claude, sauvegarde…), y compris l'intro de chaque page (Commandes, Monitoring, éditeurs), avec encadrés colorés et blocs de code copiables. Plus besoin d'une page Aide séparée (l'ancienne reste accessible sur `/aide` en secours).

> **Animations** : apparitions en fondu et en cascade, boutons qui s'enfoncent au clic, focus clavier visible, `skeleton` de chargement (`static/js/anim.js` + `static/css/botpanel.css`). Tout est coupé si l'appareil demande de **réduire les animations** (`prefers-reduced-motion`).
>
> **Squelettes de chargement** : les listes (notifications, commandes, monitoring, historique) affichent des blocs animés (`data-skeleton`) le temps que les données arrivent, au lieu d'une zone blanche.
>
> **États vides illustrés** : quand une liste est vide, un écran avec icône + message + bouton d'action s'affiche (au lieu d'un simple texte).
>
> **PWA installable** : BotPanel peut être **ajouté à l'écran d'accueil** (mobile/desktop) et s'ouvre en plein écran comme une app. Fourni par `manifest.webmanifest` + `sw.js` (service worker, servis à la racine) et les icônes `static/icons/`. Le service worker fait du **network-first** avec repli hors-ligne et **ne met jamais en cache les appels `/api/`** (données live / webhooks machines).
>
> **Ajouter à l'écran d'accueil** : **Réglages → Sur le téléphone** montre l'icône qui sera affichée et la marche à suivre (iPhone : Safari → Partager → « Sur l'écran d'accueil » ; Android : menu ⋮ → « Installer l'application » ; bouton **Installer** quand le navigateur le propose). Adresses **fixes, ouvertes sans connexion par la passerelle** (le téléphone les lit sans cookie, ne pas les déplacer) : `/manifest.webmanifest`, `/icones/icone-192.png`, `/icones/icone-512.png`, `/icones/icone-maskable-192.png`, `/icones/icone-maskable-512.png` et `/apple-touch-icon.png` (180 px **opaque**). Fichiers sources dans `static/icons/`, régénérables avec `python tools/gen_icons.py`. Une ancienne icône (capture, lettre) : supprimer le raccourci, recharger, l'ajouter à nouveau.

> **Design « encre » 1.2** : le panel suit le design « encre » (le même que cinéthèque et le hub). Le kit 1.2 complet est dans [`design-encre/`](design-encre/LISEZMOI.md), copié **sans modification** depuis `passerelle/hub/hub/static/encre/` du dépôt SuperNon0/site ; ses fichiers sont servis depuis `static/encre/` (`encre.css`, `encre.js`, `polices.css` + `polices/`, `icones.svg`) et `static/css/botpanel.css` habille les briques propres au panel avec les mêmes jetons. **Pas de style « Verre »** (choix de Noë, retiré du kit en 1.2) : Réglages → Apparence ne propose que l’accent et le thème. Ce qu'il apporte :
> - **Thème clair / sombre** automatique (suit l'appareil, le script du `<head>` pose toujours `data-theme`) ou forcé, et **couleur d'accent au choix** (or, ambre, corail, menthe ou lavande, par défaut lavande) dans **Réglages → Apparence**. Le choix reste **sur l'appareil** (clé `encre-apparence` du navigateur).
> - **Téléphone et tablette** : barre du haut + **barre d'onglets collée au bas de l'écran** (fond plein jusqu'au bord, zone du geste iPhone comprise, le contenu ne défile plus dessous) (Accueil, Notifs, Commandes, Suivi, **Plus** → Historique, Réglages, Aide, Apparence, Mon compte, déconnexion). Elle se cache quand une feuille est ouverte.
> - **Ordinateur** (1000 px et plus) : **menu à gauche** avec le compte et la déconnexion en bas ; le contenu prend **toute la largeur** de l'écran (plus de colonnes de tuiles sur grand écran, aperçu des éditeurs élargi).
> - **Recherche rapide** : `Ctrl K` (⌘ K), la loupe de la barre du haut ou « Rechercher » du menu, pour aller à une page ou créer une notification / commande / bloc. Sur une liste, `/` place le curseur dans la recherche de la liste.
> - **Feuilles** à la place des fenêtres : l'aide « ? », les confirmations et les questions (nom d'un preset de couleur…) montent du bas sur téléphone et s'ouvrent au centre sur ordinateur ; le **bouton retour du téléphone** les referme. Plus aucune boîte grise du navigateur (`alert`, `confirm`, `prompt`).
> - **Messages** (« Enregistré », erreurs) posés au-dessus de la barre d'onglets.
> - **Polices servies par le site** (DM Serif Display, Archivo, DM Mono : plus d'appel à Google Fonts), **icônes au trait** à la place des emojis de l'interface, champs en 16 px (pas de zoom automatique sur iPhone), zoom autorisé, contraste vérifié.
> - **Écran « Connexion requise / Réservé aux administrateurs / Compte suspendu »** et **assistant de configuration** assortis (la connexion elle-même est faite par la passerelle).
> - Gardé de la version précédente : **listes en tuiles** avec recherche et menu **« ⋯ »** (*Cloner* / *Supprimer*), bouton **« + Nouveau »**, **aperçu Discord collé à droite** dans les éditeurs sur grand écran, barre **Annuler / Tester / Enregistrer** collée en bas, **Ctrl+S**, alerte **« Modifications non enregistrées »**.
> - Les couleurs passent toutes par les **jetons** de `encre.css` ; l'aperçu Discord garde volontairement les couleurs de Discord (jetons `--dc-*`).

### Notifications (`/notifications`)

Page principale. Elle liste toutes les notifications enregistrées, **groupées par leur groupe** (le champ « rangement sur le site », indépendant de Discord) si défini. Pour chaque notification on peut : tester l'envoi, éditer, cloner ou supprimer.

Le formulaire d'édition permet de configurer :
- **Identification** : slug, channel Discord cible, **mode d'envoi** (Direct / Thread / Forum) et nom de groupe/post selon le mode
- **Embed** : titre, message (Markdown), couleur (sélecteur + **pastilles de presets**, la pastille **＋** enregistre la couleur actuelle comme nouveau preset), icône, footer, horodatage
- **Boutons** : cases "Supprimer" et "Snooze N min", plus des boutons d'action (texte + emoji, couleur, ordre ↑/↓) dont on choisit le **type** : *Home Assistant* (service, entité avec sélecteur 🔍, data JSON en option avancée), *Lien* (adresse à ouvrir, `{var:...}` accepté) ou *Webhook* (URL appelée au clic + données JSON envoyées)
- **Champs** : fields Discord affichés en grille dans l'embed, avec templates d'états HA

Un **aperçu live** du rendu Discord est affiché pendant l'édition. Un bouton "Tester" envoie la notification dans Discord sans sauvegarder.

> **Aperçu avec vraies valeurs Home Assistant** : l'aperçu résout en direct les placeholders HA (`{state:...}`, `{attr:...}`, `{unit:...}`, Jinja HA) avec les **valeurs réelles** récupérées depuis Home Assistant (endpoint `POST /api/notifications/resolve-preview`, sans rien envoyer sur Discord). Un voyant indique l'état (point vert : valeurs en direct / point rouge : HA injoignable) et un bouton **« Valeurs HA »** rafraîchit. Les `{var:...}` (remplis au déclenchement) restent affichés tels quels. Le bouton **« + entité »** de la barre d'outils ouvre un sélecteur d'entités **groupé par domaine** (💡 Lumières, 🔌 Interrupteurs, 📊 Capteurs, 🌡️ Chauffage/clim…) avec des **puces de filtre** par domaine, une **recherche** par nom/`entity_id`, et l'**état/valeur en direct** affiché à droite de chaque entité (ex. `21.4 °C`, `on`) ; l'entité choisie est insérée sous forme `{state:...|--}` à l'endroit du curseur. Les domaines de **moins de 5 entités** sont automatiquement regroupés dans un fourre-tout **« 🗃️ Divers »** pour garder la barre lisible.

### Commandes (`/commands`)

Gestion des commandes slash personnalisées, **rangées par groupe** (repliables, comme les notifications). Sur chaque ligne : interrupteur **ON/OFF** en un clic, **Tester** (exécute l'action et montre la réponse), **Éditer**, **Cloner** (copie désactivée `<nom>-copie`) et **Supprimer**.

L'éditeur est organisé en blocs :
- **La commande** : nom (après `/`), description Discord, **groupe** (rangement sur le site), active ou non
- **Ce que fait la commande** : *Répondre seulement* (aucune action, ex. `/temperature`), *Service HA*, *Script*, *Scène* ou *Notification BotPanel* (liste déroulante). Sélecteur d'entités 🔍 groupé par domaine
- **Réponse sur Discord** : visible **seulement par l'auteur** ou **par tout le salon** ; message Markdown où les `{state:...}` / `{attr:...}` / Jinja HA sont remplacés par les **vraies valeurs** au moment de la réponse (bouton **+ entité**) ; option **carte** (titre, couleur avec presets, grande image)
- **Aperçu live** avec les valeurs HA réelles (voyant 🟢/🔴)
- **Boutons sous la réponse** : boutons d'action HA, lien ou webhook (ex. « Éteindre »)

Les utilisations des commandes et les clics sur leurs boutons sont tracés dans l'**Historique** (type « Commandes / »). Un compteur affiche le quota utilisé sur les 100 commandes autorisées par Discord ; les noms `ha` et `clear` sont refusés.

### Monitoring (`/monitoring`)

Gestion des blocs de monitoring — des messages épinglés qui se mettent à jour automatiquement dans un channel Discord à intervalle régulier. La liste est **rangée par groupe** ; chaque bloc a un interrupteur **ACTIF/OFF**, **Actualiser** (met le message Discord à jour tout de suite), **Éditer**, **Cloner** (copie désactivée) et **Supprimer**.

Chaque bloc expose :
- un **nom** (placeholders acceptés), une **icône** (emoji, ou URL → miniature), une **couleur** (pastilles de presets) et un **groupe**
- le **channel Discord** cible (favoris ★ en tête) et le **rythme** (30 s, 1 min, 5 min… ou valeur libre, min. 30 s)
- un **texte sous le titre**, une **miniature**, une **grande image** (URLs avec placeholders, ex. caméra), un footer et l'heure de mise à jour
- des **valeurs affichées**, chacune soit **une entité** (état ou attribut, **unité HA ajoutée automatiquement** si le suffixe est vide, **arrondi** 0/1/2 décimales, entité indisponible → « indisponible »), soit un **texte libre** combinant plusieurs placeholders (`{state:sensor.temp|--} °C · {state:sensor.hum|--} %`)
- des **boutons** sous le message : actions HA / lien / webhook et « 🔄 Actualiser » ; après un clic, le bloc est **re-rendu tout de suite** avec le nouvel état

L'**aperçu** de l'éditeur affiche les **vraies valeurs** actuelles de Home Assistant (endpoint `POST /api/monitoring/preview`, sans rien envoyer sur Discord) — avant, il n'affichait que le nom des entités.

Le bot crée le message épinglé au premier cycle et ne fait que l'éditer ensuite. Si le message est supprimé manuellement sur Discord, il est recréé au cycle suivant.

### Réglages (`/settings`)

Chaque réglage n'affiche qu'**une phrase courte** ; les explications détaillées sont derrière le bouton **« ? »**. La page suit la brique **« reglages »** du kit : une **liste** comme sur un téléphone (puis le réglage en plein écran, bouton « Réglages » pour revenir), et **deux colonnes** sur ordinateur (la liste à gauche, le réglage ouvert à droite). Lien direct possible : `/settings#colors`, `#claude`… 

- **Mon compte**
  - **Apparence** (`#apparence`) : couleur d'accent et thème.
  - **Mon compte** (`#compte`) : e-mail et rôle lus depuis la passerelle, liens « Mot de passe et Google » (Authentik) et « Se déconnecter » (de tous les sites).
  - **Sur le téléphone** (`#ecran-accueil`) : aperçu de l'icône, marche à suivre iPhone et Android, bouton **Installer** quand le navigateur le permet.
- **BotPanel**
  - **Général** : URL d'accueil ; **Mise à jour** (branche/commit git, bouton `git pull` + réinstallation + redémarrage automatique).
  - **Couleurs** : presets de couleurs nommés, affichés en **pastilles** dans tous les éditeurs ; on peut aussi en créer un directement depuis un éditeur (pastille **＋**).
  - **Channels Discord** : **channels favoris**, channels texte et forum détectés par le bot, **threads / posts actifs** (bouton « Réinitialiser »).
  - **Intégrations** : **clé API** du module Home Assistant (`X-API-Key`, **masquée par défaut**, Afficher / Copier / Régénérer), **secret des boutons webhook** (masqué), diagnostic du module Home Assistant.
  - **Claude** (`#claude`) : adresse du connecteur (`https://botpanel.super-nono.cc/api/mcp`, Client ID et secret vides ; BotPanel lit la fiche de Claude sur claude.ai, voir [docs/MCP.md](docs/MCP.md)) bouton **« Tester la connexion »** (BotPanel lit-il la fiche de Claude ? dit ce qui bloque) et bouton **« Déconnecter Claude »** (zone sensible : tous les connecteurs devront refaire « Se connecter »).
  - **Comptes** (`#comptes`) : les comptes créés à la première visite (e-mail, rôle, dernière visite), bouton **Suspendre / Réactiver** (pas son propre compte). Un compte suspendu ne peut plus entrer ni utiliser Claude.
  - **Sauvegarde** : export/import JSON de toute la configuration.
- **Se déconnecter** : `/outpost.goauthentik.io/sign_out` (déconnecte de tous les sites).

### Historique (`/historique`)

Journal de toutes les activités du bot : envois de notifications, clics sur les boutons (Supprimer, Snooze, action HA, webhook). Chaque entrée indique la notification concernée, l'**origine de l'envoi** (🏠 Home Assistant / API / Manuel / Test), l'utilisateur (pour les clics), le channel, l'horodatage et si l'opération a réussi. Filtrable et purgeable.

## Commandes slash Discord

### `/ha` — services HA autorisés

Réservé aux administrateurs du serveur Discord configuré. Pour autoriser des services, ajoute par exemple `DISCORD_HA_ALLOWED_SERVICES=light.turn_on,light.turn_off` dans le `.env` puis redémarre BotPanel. Une liste vide interdit les appels via `/ha`. L’intégration Home Assistant, les notifications et les commandes personnalisées gardent leur configuration.

Permet d'appeler n'importe quel service Home Assistant directement depuis Discord.

| Paramètre | Requis | Description |
|-----------|--------|-------------|
| `service` | oui | Service HA au format `domain.action` (ex : `light.turn_on`) |
| `entity` | non | Entity ID cible (ex : `light.salon`) |
| `data` | non | Payload JSON additionnel (ex : `{"brightness": 200}`) |

L'autocomplétion est intelligente : les domaines courants (`light`, `switch`, `script`, `scene`…) apparaissent en tête quand le champ est vide ; la liste des entités se filtre automatiquement selon le domaine du service choisi.

### `/clear` — suppression de messages

Supprime les N derniers messages du salon courant (1 à 1000). Fonctionne aussi
dans les **posts de forum** et les **fils de discussion** (threads).  
Nécessite la permission `Manage Messages` côté utilisateur **et** côté bot.

### Commandes personnalisées

Créées et gérées depuis `/commands` sur le site. Elles sont synchronisées sur la guild instantanément à chaque modification. Cinq types d'action disponibles :

| Type | Comportement |
|------|-------------|
| `message` | Aucune action : la commande répond seulement (ex. `/temperature` qui affiche `{state:sensor.temp_salon}`) |
| `service` | Appelle `domain.action` avec entity et data optionnels |
| `script` | Exécute un script HA (`script.<nom>`) |
| `scene` | Active une scène HA (`scene.turn_on`) |
| `notification` | Envoie une notification BotPanel — choisie dans une **liste déroulante** de toutes les notifications (regroupées par groupe), plus besoin de taper le slug |

> Les noms `ha` et `clear` sont réservés et ne peuvent pas être utilisés pour des commandes personnalisées.

## Architecture

```
app/
├── main.py              # Lance bot + API dans la même event loop asyncio
├── config.py            # Pydantic Settings (lit .env)
├── passerelle_auth.py   # Kit de la passerelle Authentik (copié tel quel de SuperNon0/site)
├── passerelle.py        # Adaptateur FastAPI : identité, comptes par e-mail, guichet OAuth du MCP
├── integration.py       # Clé API machine (X-API-Key) pour l'intégration HA
├── db/
│   ├── database.py      # SQLite async (aiosqlite)
│   ├── models.py        # Schémas Pydantic
│   └── repositories/    # Accès données par entité
│       ├── notifications.py
│       ├── slash_commands.py
│       ├── monitoring.py
│       ├── threads.py
│       ├── logs.py
│       └── settings.py
├── bot/                 # discord.py : client, notifications, views, slash, monitoring
├── ha/                  # Client httpx pour l'API HA
├── api/
│   ├── server.py        # Instanciation FastAPI + montage des routeurs
│   └── routes/          # Un fichier par groupe de routes
└── web/
    ├── templates/        # Templates Jinja2
    └── static/           # CSS + JS + icônes PWA

custom_components/botpanel/   # Composant Home Assistant (HACS) : boutons, capteurs, action
hacs.json                     # Métadonnées HACS
```

## Intégrer un projet (API notifications)

N'importe quel projet peut déclencher une notification Discord via une simple
requête HTTP. Tu crées la notification une fois dans le panel (avec un **slug**),
et ton projet envoie ce slug :

```bash
curl -X POST http://IP_BOTPANEL:8080/api/notify \
  -H "Content-Type: application/json" \
  -d '{"id": "mon_slug"}'
```

Cette route reste **ouverte aux machines, sans connexion** (le hub, les autres sites
en direct sur `http://192.168.0.170:8080`, Home Assistant, Proxmox) : elle ne fait que
déclencher une notification existante. Un jeton `Authorization: Bearer <jeton>` de
`SERVICE_JETONS` est accepté (et noté dans les logs) ; avec `NOTIFY_JETON_REQUIS=1`
dans le `.env`, il devient obligatoire.

👉 **Guide complet avec exemples (Python, Node.js, PHP, Bash, Home Assistant) :
[docs/API.md](docs/API.md)**

### Boutons lien et webhook

Chaque bouton d'action (notifications, commandes, monitoring) a un **type** :

| Type | Au clic | Réglages |
|---|---|---|
| **Home Assistant** | appelle un service HA | service, entité, data JSON |
| **Lien** | Discord ouvre l'adresse (bouton gris, imposé par Discord) | adresse, `{var:...}` / `{state:...}` acceptés |
| **Webhook** | BotPanel fait un `POST` JSON vers l'URL | URL (`{var:...}` accepté), données JSON envoyées |

**Exemple (site de recettes)** : une notification `nouvelle_recette` avec un bouton
*Lien* « Lire la recette » → `{var:lien}`, et un bouton *Webhook* « Ajouter à la
liste » → `https://recettes.lan/api/botpanel`. Le site déclenche :

```bash
curl -X POST http://IP_BOTPANEL:8080/api/notify -H "Content-Type: application/json" \
  -d '{"id": "nouvelle_recette", "vars": {"lien": "https://recettes.lan/r/42", "id": "42"}}'
```

Si l'adresse d'un bouton lien est vide ou invalide une fois les variables
remplies, le bouton est simplement omis (`{var:lien|https://…}` donne une valeur
par défaut).

**Appel webhook** — corps envoyé :

```json
{"event": "button_click", "source": "notification", "source_id": 3,
 "source_name": "nouvelle_recette", "button": "Ajouter à la liste",
 "user": {"id": "…", "name": "…"}, "channel_id": "…", "message_id": "…",
 "vars": {"lien": "…", "id": "42"}, "data": {"recette": "42"}}
```

- `vars` : les variables passées à `/api/notify` pour **ce message** (gardées
  30 jours en base, table `message_vars`, seulement si la notif a un bouton webhook).
- `data` : le JSON « Données envoyées » du bouton, avec les `{var:...}` remplis.
- Réponse facultative `{"message": "Ajoutée !"}` : affichée (en privé) à la personne
  qui a cliqué. Sinon « ✅ <bouton> exécuté ». Délai max 10 s ; un code HTTP ≥ 400
  affiche une erreur et est tracé dans l'Historique.
- **Signature** : en-têtes `X-BotPanel-Timestamp` et
  `X-BotPanel-Signature: sha256=<hex>` = HMAC-SHA256 de `"<timestamp>.<corps brut>"`
  avec le **secret webhook** (Réglages → Intégrations). Vérification en Python :

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(SECRET.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
ok = hmac.compare_digest(expected, request.headers["X-BotPanel-Signature"])
```

## Endpoints

### API REST

| Méthode | Route | Usage |
|---------|-------|-------|
| `POST` | `/api/notify` | Déclenche une notification — `{"id": "<slug>"}` (HA ou tout projet, voir [docs/API.md](docs/API.md)) |
| `GET` | `/api/notifications` | Liste toutes les notifications |
| `POST` | `/api/notifications` | Crée une notification |
| `GET` | `/api/notifications/{id}` | Détail d'une notification |
| `PUT` | `/api/notifications/{id}` | Modifie une notification |
| `DELETE` | `/api/notifications/{id}` | Supprime une notification |
| `POST` | `/api/notifications/{id}/test` | Envoie la notification en test |
| `POST` | `/api/notifications/{id}/duplicate` | Duplique (slug `<original>_copy`) |
| `POST` | `/api/notifications/preview` | Prévisualise sans sauvegarder |
| `POST` | `/api/notifications/resolve-preview` | Résout les placeholders HA d'un brouillon (valeurs réelles, sans envoi) |
| `GET` | `/api/commands` | Liste les commandes slash |
| `POST` | `/api/commands` | Crée une commande slash |
| `PUT` | `/api/commands/{id}` | Modifie une commande slash |
| `DELETE` | `/api/commands/{id}` | Supprime une commande slash |
| `GET` | `/api/commands/quota` | Quota Discord (max 100) |
| `GET` | `/api/commands/{id}` | Détail d'une commande |
| `POST` | `/api/commands/{id}/test` | Exécute l'action de la commande et renvoie sa réponse (valeurs réelles) |
| `POST` | `/api/commands/{id}/duplicate` | Clone une commande (désactivée) |
| `POST` | `/api/commands/preview` | Réponse d'un brouillon avec les vraies valeurs HA (rien n'est exécuté) |
| `GET` | `/api/monitoring` | Liste les blocs de monitoring |
| `POST` | `/api/monitoring` | Crée un bloc |
| `PUT` | `/api/monitoring/{id}` | Modifie un bloc |
| `DELETE` | `/api/monitoring/{id}` | Supprime un bloc |
| `POST` | `/api/monitoring/preview` | Rendu d'un brouillon de bloc avec les vraies valeurs HA (sans envoi) |
| `POST` | `/api/monitoring/{id}/refresh` | Met à jour tout de suite le message Discord du bloc |
| `POST` | `/api/monitoring/{id}/duplicate` | Clone un bloc (désactivé) |
| `GET` | `/api/ha/entities?domain=light` | Entités HA (autocomplétion, filtrable par domaine) |
| `GET` | `/api/ha/services` | Services HA (autocomplétion) |
| `GET` | `/api/ha/ping` | Vérifie la connectivité avec HA |
| `GET` | `/api/discord/channels` | Channels texte de la guild (autocomplétion) |
| `GET` | `/api/discord/forum-channels` | Channels forum de la guild |
| `GET` | `/api/discord/forum-posts?channel_id=X` | Posts actifs d'un channel forum |
| `GET` | `/api/discord/threads` | Fils et posts forum actifs de la guild (id, nom, salon parent) |
| `GET` | `/api/settings/colors` | Presets de couleurs sauvegardés |
| `PUT` | `/api/settings/colors` | Enregistre les presets de couleurs |
| `POST` | `/api/settings/colors` | Ajoute un preset de couleur (même nom = remplacé) |
| `GET` | `/api/settings/channels` | Presets de channels sauvegardés |
| `PUT` | `/api/settings/channels` | Enregistre les presets de channels |
| `GET` | `/api/settings/threads` | Liste les threads Discord actifs |
| `DELETE` | `/api/settings/threads/{id}` | Réinitialise un thread (recréé au prochain envoi) |
| `GET` | `/api/logs` | Historique des envois et clics (filtres : `limit`, `kind`, `notification_id`) |
| `DELETE` | `/api/logs/older/{days}` | Purge les logs de plus de N jours |
| `GET` | `/api/system/info` | Infos système (commit et branche git courants) |
| `POST` | `/api/system/update` | `git fetch && git pull --ff-only` |
| `POST` | `/api/system/restart` | `systemctl restart botpanel` (détaché) |
| `GET` | `/api/settings/integration` | État de l'intégration (clé API, HA joignable, dernière connexion) |
| `POST` | `/api/settings/integration/regenerate` | Régénère la clé API |
| `GET` | `/api/settings/webhook-secret` | Secret de signature des boutons webhook (créé au premier appel) |
| `POST` | `/api/settings/webhook-secret/regenerate` | Régénère ce secret |
| `GET` | `/health` | Vérification de santé — `{"status": "ok"}` |
| `POST` | `/api/mcp` | **Serveur MCP** (JSON-RPC) pour Claude — jeton OAuth du guichet du site (ou jeton `SERVICE_JETONS`). Voir [docs/MCP.md](docs/MCP.md) |
| `GET` | `/api/docs` | Documentation Swagger UI |

#### Connexion et comptes (`/api/auth/*`, personne connectée par la passerelle)

| Méthode | Route | Usage |
|---------|-------|-------|
| `GET` | `/api/auth/me` | La personne connectée (e-mail, nom, groupes, admin) |
| `GET` | `/api/auth/comptes` | Liste des comptes (admins) |
| `POST` | `/api/auth/comptes/{id}/actif` | Suspendre / réactiver un compte (admins) |

#### Guichet OAuth du MCP (modèle `passerelle/docs/mcp-oauth.md`)

| Méthode | Route | Public ? | Usage |
|---------|-------|----------|-------|
| `GET` | `/.well-known/oauth-protected-resource[/api/mcp]` | oui | Fiche de la ressource |
| `GET` | `/.well-known/oauth-authorization-server` | oui | Fiche du guichet (PKCE S256, CIMD) |
| `POST` | `/api/mcp/oauth/inscription` | oui | Inscription d'un client (DCR) |
| `GET`/`POST` | `/api/mcp/oauth/autoriser` | **non** (Authentik) | Page « Autoriser Claude ? » |
| `POST` | `/api/mcp/oauth/jeton` | oui | Code ou renouvellement → jeton |
| `POST` | `/api/mcp/oauth/deconnecter` | **non** (admins) | « Déconnecter Claude » partout |

#### Intégration machine (`/api/integration/*`, clé `X-API-Key` ou jeton `SERVICE_JETONS` requis)

| Méthode | Route | Usage |
|---------|-------|-------|
| `GET` | `/api/integration/ping` | Identité + version (validation config HA) |
| `GET` | `/api/integration/notifications` | Liste compacte des notifications (boutons/action) |
| `GET` | `/api/integration/state` | Capteurs : bot en ligne, envois jour/total, nb notifs, dernière alerte |
| `POST` | `/api/integration/trigger` | Déclenche une notification par `id`/`slug` (origine = home_assistant) |
| `POST` | `/api/integration/proxmox/{slug}` | Webhook Proxmox/PBS → déclenche la notif `slug` (parse le message en `{var:...}`) |

#### PWA

| Méthode | Route | Usage |
|---------|-------|-------|
| `GET` | `/manifest.webmanifest` | Manifest PWA (installable) |
| `GET` | `/sw.js` | Service worker (repli hors-ligne, ne cache jamais `/api/`) |
| `GET` | `/apple-touch-icon.png` | Icône iOS 180 px opaque (publique, aussi `-precomposed`) |
| `GET` | `/icones/icone-192.png` · `-512` · `-maskable-192` · `-maskable-512` | Icônes du manifeste (publiques) |

### Pages web

| Route | Page |
|-------|------|
| `/dashboard` | Accueil : statut du bot/HA + statistiques |
| `/notifications` | Liste des notifications (groupées par groupe) |
| `/notifications/new` | Créer une notification |
| `/notifications/{id}` | Éditer une notification |
| `/commands` | Liste des commandes slash + quota |
| `/commands/new` | Créer une commande |
| `/commands/{id}` | Éditer une commande |
| `/monitoring` | Liste des blocs de monitoring |
| `/monitoring/new` | Créer un bloc |
| `/monitoring/{id}` | Éditer un bloc |
| `/settings` | Réglages (apparence, compte, Claude, comptes, intégrations, mise à jour…) |
| `/historique` | Historique des envois (avec origine) et clics de boutons |
| `/aide` | Page d'aide (modes d'envoi, placeholders, tutoriel Discord) |

## Installation (LXC Proxmox)

### 1. Créer le conteneur

- Template : Debian 12 ou Ubuntu 22.04
- Ressources : 1 vCPU, 512 Mo RAM, 4 Go stockage

### 2. Installer BotPanel

```bash
# Dans le conteneur
apt update && apt install -y git
git clone https://github.com/<user>/botpanel.git /opt/botpanel
cd /opt/botpanel
sudo bash deploy/install_lxc.sh
```

Le script effectue automatiquement :
- Installation des dépendances système et du venv Python
- Création de l'utilisateur système `botpanel`
- Copie et activation du service systemd
- Configuration du sudoers pour le redémarrage depuis l'UI (sans mot de passe)

### 3. Configurer le fichier `.env`

```bash
sudo nano /opt/botpanel/.env
```

Remplir :
- `DISCORD_TOKEN` — token du bot Discord
- `DISCORD_GUILD_ID` — ID du serveur
- `DISCORD_DEFAULT_CHANNEL_ID` — channel par défaut des notifications
- `DISCORD_MONITORING_CHANNEL_ID` — channel du monitoring
- `HA_BASE_URL` — `http://IP_HA:8123`
- `HA_TOKEN` — token longue durée HA

Connexion (passerelle Authentik, **obligatoire** pour entrer) : `PASSERELLE_CLE`, `PASSERELLE_URL_SITE=https://botpanel.super-nono.cc`, `SERVICE_JETONS`, et pour Claude `PASSERELLE_MCP_POUR`, `PASSERELLE_MCP_FICHIER`. `PASSERELLE_MCP_SECRET` est facultatif : vide, la clé OAuth du MCP est tirée de `PASSERELLE_CLE` et de l'adresse du site. Facultatives : `NOTIFY_JETON_REQUIS`, `MCP_ANCIENNE_ADRESSE`, `INTEGRATION_API_KEY` — voir [`.env.example`](.env.example) et [docs/CONNEXION.md](docs/CONNEXION.md).

### 4. Démarrer

```bash
sudo systemctl start botpanel
sudo journalctl -u botpanel -f   # suivre les logs
```

Le site est accessible sur `http://IP_LXC:8080`.

### 5. Publier par la passerelle Authentik

BotPanel est publié par la passerelle de super-nono.cc (hub → Sites → Ajouter :
`botpanel`, `192.168.0.170:8080`). Plus de tunnel ni d'application Cloudflare
Access propres au site : voir [docs/CONNEXION.md](docs/CONNEXION.md).

Pour passer une installation existante à la passerelle, en une commande sur le
LXC : `sudo bash /opt/botpanel/deploy/passerelle.sh` (ou la branche à installer
en argument). Le script demande la clé de la passerelle et, si tu veux, génère les jetons
des machines (le secret MCP reste vide, il est facultatif), met le `.env` à jour (copie de sauvegarde
avant, variables Cloudflare et mot de passe retirées), puis récupère le code et
redémarre le service. Il peut être relancé sans risque.

## Configuration Home Assistant

Deux façons de connecter Home Assistant :
- **Méthode simple (ci-dessous)** : un `rest_command` qui appelle `/api/notify`. Rapide, sans installation dans HA.
- **Composant natif (recommandé)** : boutons + action + capteurs dans HA — voir [Intégration Home Assistant](#intégration-home-assistant-composant-natif).

Ajouter dans `configuration.yaml` :

```yaml
rest_command:
  bot_discord:
    url: "http://IP_LXC:8080/api/notify"
    method: POST
    content_type: "application/json"
    payload: '{"id": "{{ id }}"}'
    timeout: 10
```

Puis dans une automation :

```yaml
action:
  - service: rest_command.bot_discord
    data:
      id: "notif_porte_entree"
```

## Stack

| Composant | Techno |
|-----------|--------|
| Langage | Python 3.11+ |
| Bot | discord.py 2.4 |
| API / Web | FastAPI 0.115 + Uvicorn 0.30 |
| DB | SQLite via aiosqlite 0.20 |
| HTTP client | httpx 0.27 |
| Config | pydantic-settings 2.5 |
| Templates | Jinja2 3.1 |
| Connexion | Passerelle Authentik (`passerelle_auth.py`, sans dépendance) |
| Intégration HA | Composant Home Assistant (config flow + DataUpdateCoordinator) |
| Conteneur | LXC Proxmox + systemd |

## Points d'attention

- **Boutons Discord** : les `custom_id` sont de la forme `bp:<action>:<notif_id>[:<btn_id>]` (actions : `del`, `snz`, `btn`, `preview`, `cbtn`, `mbtn`, `mref`). Les boutons **lien** n'ont pas de `custom_id` (Discord ouvre l'URL lui-même). Un dispatcher global (`on_interaction`) route les clics — aucun besoin de reconstruire les Views au boot.
- **Modes d'envoi** : `thread_mode` sur chaque notification — `none` (direct), `thread` (fil dans channel texte), `forum` (post dans channel forum). Les tests et previews depuis l'éditeur ignorent toujours le mode et vont dans le channel direct. Le `thread_id`/`post_id` est stocké en DB par `(group_name, channel_id)` ; si archivé → désarchivé, si supprimé → recréé automatiquement. En mode forum comme en mode fil, si le fil/post n'est pas en DB, le bot le cherche par nom dans les fils/posts actifs avant d'en créer un nouveau. Via le MCP, les messages rapides (`send_quick_message`) peuvent aussi viser un fil ou un post forum, et `thread_id` permet de poster dans un fil existant.
- **Token HA** : créer un token avec uniquement les permissions nécessaires (lecture états + appel services).
- **Sync slash** : les commandes sont poussées sur la **guild** (pas en global) → propagation immédiate. Les noms `ha` et `clear` sont réservés.
- **Monitoring** : chaque bloc garde l'ID du message épinglé en DB. Si le message a été supprimé côté Discord, il est recréé au cycle suivant. Intervalle minimum : 30 secondes.
- **Redémarrage depuis l'UI** : `POST /api/system/restart` lance le restart en tâche détachée. L'API devient inaccessible quelques secondes ; le frontend poll `/health` pour détecter le retour.
- **Mise à jour depuis l'UI** : `POST /api/system/update` effectue un `git pull --ff-only`. Le sudoers est configuré automatiquement par `install_lxc.sh` — aucune manipulation manuelle nécessaire.

## Premier lancement — assistant de configuration

Au tout premier démarrage, si le fichier `.env` est absent ou incomplet, BotPanel démarre en **mode configuration** : ouvre `http://IP:8080` et un **assistant** te demande toutes les informations (token Discord, IDs de serveur/channels, URL + token Home Assistant). Tu remplis, tu cliques **Enregistrer et démarrer** : le `.env` est écrit automatiquement et le service redémarre tout seul. **Aucune édition de fichier en SSH n'est nécessaire.**

Les appels machine (`/api/notify`, etc.) ne sont jamais bloqués par ce mode.

## Sauvegarde & migration (export / import)

Depuis **Réglages → Sauvegarde** :
- **Exporter** : télécharge un fichier JSON contenant toutes tes données de configuration (notifications, commandes, monitoring, paramètres).
- **Importer** : recharge ce fichier sur une **nouvelle instance** (ou pour restaurer). ⚠️ L'import remplace les données de configuration existantes. L'historique et les états Discord (threads/posts) ne sont pas concernés.

## Sécurité et accès

### Connexion par la passerelle Authentik (décembre 2026)

BotPanel est publié derrière la **passerelle Authentik** de super-nono.cc (voir [docs/CONNEXION.md](docs/CONNEXION.md)) :

- **Plus de page de connexion, de mot de passe ni de Cloudflare Access** dans BotPanel : Authentik connecte la personne avant qu'elle n'arrive.
- **Identité** lue **uniquement** par `app/passerelle_auth.py` (kit copié tel quel) : les en-têtes `X-Authentik-*` ne valent que si `X-Passerelle-Cle` vaut `PASSERELLE_CLE`. De faux en-têtes sans la clé sont refusés (401).
- **Comptes** : un compte par **e-mail** (minuscules) dans la table `comptes`, créé à la première visite. **Rôle tiré des groupes Authentik** : « authentik Admins » → `admin`, sinon `membre`. BotPanel est **réservé aux admins** ; un membre voit « Réservé aux administrateurs ». Suspension dans Réglages → Comptes. Qui peut **entrer** se règle dans le hub (« Réservé à certains groupes »).
- L'ancienne table `admin_auth` (mot de passe hashé PBKDF2, sans e-mail) est **supprimée** au démarrage (`DROP TABLE IF EXISTS`).
- **Chemins machine** (sans personne connectée) : `/api/notify` (ouvert, jeton `SERVICE_JETONS` accepté, obligatoire avec `NOTIFY_JETON_REQUIS=1`), `/api/integration/*` (clé `X-API-Key` ou jeton `SERVICE_JETONS`), `/api/mcp` (jeton OAuth ou `SERVICE_JETONS`), le guichet OAuth du MCP, et les fichiers de l'écran d'accueil.
- **Boutons webhook** : BotPanel signe toujours ses appels (`X-BotPanel-Timestamp`, `X-BotPanel-Signature` = `sha256=` HMAC de `horodatage.corps`), format vérifié par `signature_valide()` du kit et par le hub (`/api/botpanel/decision`).
- **Discord `/ha`** exige les droits administrateur du serveur Discord et une liste de services dans `DISCORD_HA_ALLOWED_SERVICES`.
- **Dev local** : `PASSERELLE_CLE` vide + `PASSERELLE_DEV_EMAIL=toi@exemple.fr` + `PASSERELLE_DEV_ADMIN=1`. Sans clé ni e-mail de dev, personne n'entre.
- Ne publie **jamais** ton fichier `.env` (déjà ignoré par `.gitignore`).

## Intégration Home Assistant (composant natif)

En plus du simple `rest_command` ci-dessus, BotPanel fournit un **vrai composant Home Assistant** (`custom_components/botpanel/`, compatible **HACS**) qui fait apparaître, dans HA :
- **un bouton par notification** (`button.botpanel_…`, appui = envoi Discord) — les nouvelles notifs apparaissent automatiquement ;
- une **action** `botpanel.envoyer` avec **liste déroulante de toutes les notifications** (slug/id en options avancées), utilisable dans les automatisations ;
- des **capteurs** : `binary_sensor` bot Discord en ligne, `sensor` envois du jour / envois total / notifications configurées / dernière alerte.

> **Sens unique** : Home Assistant **déclenche** (par identifiant), il ne configure jamais rien — tout le contenu reste défini sur BotPanel.

Le dépôt est **compatible HACS** (fichier `hacs.json` + composant dans `custom_components/botpanel/` à la racine).

**Étape 1 — récupérer la clé API** : dans BotPanel → **Réglages → Intégrations** → copier la **clé API** (générée automatiquement ; un « ? » explique tout à côté).

**Étape 2 — installer le composant dans Home Assistant** — deux méthodes :

- **Via HACS (recommandé, juste un lien)** : HACS → menu ⋮ → **Dépôts personnalisés** → coller l'URL du dépôt (`https://github.com/SuperNon0/botpanel`), catégorie **Intégration** → **Ajouter** → installer **BotPanel** → **redémarrer Home Assistant**.
- **Manuellement** : copier le dossier puis redémarrer HA :
  ```bash
  cp -r custom_components/botpanel /config/custom_components/
  ```

**Étape 3 — ajouter l'intégration** : Home Assistant → **Paramètres → Appareils et services → « + Ajouter une intégration »** → chercher **BotPanel** → saisir :
- **URL de BotPanel** : `http://IP_LXC:8080`
- **Clé API** : celle copiée à l'étape 1

**Étape 4 — vérifier** : un appareil **BotPanel** apparaît (un **bouton par notification** + les **capteurs**). Côté BotPanel, la carte « **l'intégration marche ?** » affiche « Module HA connecté ».

> HACS installe depuis la **branche par défaut** (`main`) : l'intégration doit donc être présente sur `main`. Le dépôt doit aussi être **public** avec une **description**.

Exemple d'automatisation complet et dépannage : [`custom_components/botpanel/GUIDE.md`](custom_components/botpanel/GUIDE.md).

> **Logo de l'intégration** : Home Assistant l'affiche à partir du dépôt officiel [home-assistant/brands](https://github.com/home-assistant/brands) (pas depuis le composant). Les images aux bonnes tailles et la démarche de soumission sont prêtes dans [`brands/`](brands/).

**Utilisation dans une automatisation** — deux façons :
```yaml
# A) l'action dédiée : choix de la notif dans une liste déroulante
- action: botpanel.envoyer
  data:
    notification: button.botpanel_alerte_porte_garage

# B) appuyer directement sur le bouton de la notif
- action: button.press
  target:
    entity_id: button.botpanel_alerte_porte_garage
```

> Dans l'éditeur d'automatisation, l'action **BotPanel : Envoyer une notification** affiche un champ **Notification** avec la **liste déroulante** de toutes tes notifications (remplie automatiquement).

**Sécurité machine** : une **clé API** (`X-API-Key`, en-tête uniquement) protège les endpoints `/api/integration/*` ; elle se régénère dans les Paramètres (voyant « l'intégration marche ? » : HA joignable, dernière connexion du module, version). Les webhooks existants (`/api/notify`) restent ouverts **sans** clé (rétrocompatibilité HA/Proxmox).

## Intégration Proxmox VE / Proxmox Backup Server

Proxmox VE et PBS envoient leurs notifications (backups, sync, vérif…) **directement** à BotPanel via leur système natif de **webhook** — aucun script, tout se configure dans l'interface Proxmox (*Datacenter → Notifications*).

- **Endpoint** : `POST /api/integration/proxmox/<slug>` (protégé par la **clé API** `X-API-Key`). Le `<slug>` choisit la notification BotPanel à déclencher.
- **Corps du webhook** (format 3 lignes, robuste — pas de JSON à échapper) :
  ```
  {{ severity }}
  {{ title }}
  {{ message }}
  ```
- BotPanel **parse** le message et expose des variables à placer où tu veux dans la notif : `{var:statut}`, `{var:vmid}`, `{var:nom}`, `{var:duree}`, `{var:taille}`, `{var:datastore}`, `{var:message}`… La **couleur passe en rouge automatiquement** sur erreur.
- **PBS (sync)** : variables dédiées `{var:job_id}`, `{var:datastore}` (source), `{var:remote}`, `{var:remote_store}` (destination). Note : une **sync PBS** n'envoie ni durée ni taille dans sa notif (contrairement aux backups PVE) → `{var:duree}` / `{var:taille}` restent vides pour une sync.
- Dans l'éditeur de notification, le bouton **« 🖥️ Proxmox »** affiche la palette de variables (sous le **message** *et* dans la section **Champs**) **et** un **« ? »** avec la config exacte à coller (URL + en-tête + corps, boutons *Copier*). On clique dans un champ puis sur une variable pour l'insérer. Le bouton **Tester** remplit des valeurs d'exemple.
- Côté Proxmox : ajouter une cible **Webhook** + un **Matcher** (ex. type `vzdump` pour les backups, `sync` pour l'envoi vers OVH). Historique BotPanel tagué **« Proxmox »**.
- **Backup multi-VM → tableau récap** : quand un job sauvegarde plusieurs VMs/CT, la variable **`{var:resume}`** fournit un **tableau compact, une ligne courte par VM** (`✅ 108 · Cine · 33s · 1.021 GiB`), dans **une seule notification** (jamais de pavé de logs). La couleur passe en **rouge** si **au moins une** VM a échoué. Les variables `{var:vmid}`, `{var:nom}`, etc. restent dispo (elles prennent la 1ʳᵉ VM) ; pour tout lister, utilise `{var:resume}`.
- Robustesse : les embeds sont **bornés aux limites Discord** (description 4096, champ 1024, total 6000, 25 champs max) — un log très long ne fait plus échouer l'envoi (le texte est tronqué avec …).

### Configurer Proxmox (interface native, aucun script)
1. **Datacenter → Notifications → Notification Targets → Add → Webhook** :
   - **URL** : `http://IP_LXC:8080/api/integration/proxmox/<slug>` (le slug de ta notif BotPanel)
   - **Header** : `X-API-Key: <ta clé BotPanel>`
   - **Body** : le format 3 lignes ci-dessus
2. **Add Matcher** pour router les événements voulus vers cette cible (ex. backups `vzdump`, sync `sync`).
3. Sur tes **jobs de backup**, mettre le **« Notification Mode » = notification system**.

> 💡 Le bouton **« 🖥️ Proxmox »** de l'éditeur affiche cette config **pré-remplie avec ton slug et ta clé** (boutons *Copier*).

## Évolutions futures

Voir [docs/V2-ROADMAP.md](docs/V2-ROADMAP.md).

> Note : les routes machine (`/api/notify`, `/api/integration/*`, `/api/mcp`) restent accessibles sans personne connectée, chacune protégée par sa clé ou son jeton (voir « Sécurité et accès »).

## Livrables

- Code source versionné
- Script de déploiement LXC (`deploy/install_lxc.sh`) + mise à jour (`deploy/update.sh`)
- Unit systemd (`deploy/botpanel.service`)
- Snippet HA prêt à coller (`deploy/homeassistant_rest_command.yaml`)
- **Composant Home Assistant** (`custom_components/botpanel/`, compatible HACS) + guide
- `.env.example` documenté

---

Dev : Noë FOUGERAY — botpanel.super-nono.cc
