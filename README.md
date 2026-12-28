<p align="center">
  <img src="app/web/static/favicon.svg" width="96" alt="BotPanel">
</p>

<h1 align="center">BotPanel</h1>

Bot Discord × Home Assistant, administré depuis un site web dédié.  
Hébergé dans un conteneur LXC Proxmox.

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![discord.py 2.7](https://img.shields.io/badge/discord.py-2.7-5865F2)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688)

## Fonctionnalités

- **Notifications Discord** configurables depuis le site — HA n'a qu'un seul appel à faire (`rest_command.bot_discord` avec `id: <slug>`)
- **Création rapide** (2.6.0) : un titre et un message suffisent. Une nouvelle notification reprend le salon, la couleur et le rangement de la dernière, son identifiant vient du titre, et le reste est replié
- **Messages enrichis** (2.6.0) : plusieurs images en mosaïque, séparateurs, textes avec une petite image ou un bouton à droite, le tout dans l'ordre voulu (Components V2 de Discord). Les notifications existantes restent classiques
- **Site animé** : les animations communes du hub (cascade, compteurs, graphique), et des blocs qui suivent le doigt et glissent à leur place quand on les range — voir [Le site web](#le-site-web)
- **Une seule mise en page** (2.8.0) : champs, textes, images, séparateurs et boutons en blocs rangés au doigt ; envoi en classique (colonnes) quand c'est possible, sinon en enrichi (nom du champ puis valeur dessous, bouton à droite d'un champ)
- **Détail repliable** (2.7.0) : dans un message enrichi, un bloc caché sous un titre, que chacun ouvre chez soi (journal, longue liste)
- **Menu « ••• »** (2.7.0) : jusqu'à 8 actions rangées derrière un bouton, par groupes, Home Assistant, webhook et lien mélangés
- **Questions au clic** (2.7.0) : un bouton ouvre un petit formulaire dans Discord (quelle pièce ? combien de temps ?), puis agit avec les réponses — voir [Questions au clic](#questions-au-clic-formulaire)
- **Snooze au choix** (2.7.0) : « Me le rappeler… » demande quand (15 min, 1 h, 20:00…) ; un rappel survit à un redémarrage de BotPanel et à une coupure (nouveaux essais pendant 4 h, 2.10.0)
- **Trois modes d'envoi** par notification : *Direct* (channel texte), *Thread* (fil dans un channel texte, regroupé par groupe), *Forum* (post dans un channel forum Discord)
- **Boutons interactifs** (persistants, survivent au timeout 15 min et aux redémarrages) : Supprimer, Snooze, et boutons d'action au choix : **service Home Assistant**, **lien** (ouvre une page, ex. `{var:lien}`) ou **webhook** (BotPanel appelle ton site, signé HMAC) — voir [Boutons lien et webhook](#boutons-lien-et-webhook)
- **Discret, normal ou important** (2.5.0) : réglé une fois par notification. *Discret* arrive sans sonner ; *normal* suit les réglages Discord du salon ; *important* mentionne la personne choisie, sinon le propriétaire du serveur
- **« Tu es sûr ? »** (2.5.0) : une case à cocher sur chaque bouton Home Assistant ou webhook. L'appui affiche une question que seule la personne voit ; l'action part après « Oui »
- **Vie de chaque notification** (2.5.0) : dernier envoi, nombre d'envois, échecs et clics, sur chaque ligne et dans l'éditeur ; filtre « Rien depuis 3 mois »
- **Modifier plusieurs notifications à la fois** (2.5.0) : salon ou forum, groupe, importance, couleur, avec un résumé avant d'enregistrer
- **Poser une question à ta maison** (2.11.0) : `/demande` répond avec les valeurs de Home Assistant et l'Historique (« Quand le chat a été pesé ? »), visible de toi seul, sans jamais rien changer — voir [`/demande`](#demande--une-question-à-ta-maison)
- **Commandes slash Discord** : trois commandes fixes (`/ha`, `/clear`, `/demande`) + commandes personnalisées entièrement gérées depuis le site (répondre seulement / service / script / scène / notification / **webhook** vers un site), avec réponse contenant les **vraies valeurs HA**, en carte (titre, couleur, image), privée ou publique, et **boutons d'action HA**
- **Monitoring temps réel** : messages épinglés édités à intervalle configurable (min. 30 s), recréés automatiquement si supprimés côté Discord, avec **aperçu des vraies valeurs**, unité HA automatique, arrondi, texte libre, images et **boutons d'action HA / « Actualiser »**
- **Templates dans les champs** : syntaxe BotPanel (`{state:sensor.x}`, `{attr:sensor.x:attr}`, `{unit:sensor.x}`) et Jinja HA natif (`{{ states('...') }}`, `{{ state_attr(...) }}`)
- **Texte dynamique via l'API** : variables `{var:nom}` (avec valeur par défaut `{var:nom|défaut}`) remplies par n'importe quel projet — voir [docs/API.md](docs/API.md)
- **Images** : miniature (petite) et **grande image** (affiche), toutes deux compatibles avec les variables — idéal pour une affiche de film/série envoyée dynamiquement (Sonarr, Radarr…)
- **Création de salons Discord depuis le panel** : « + Nouveau salon… » au bas de la liste des salons (éditeurs de notification et de monitoring) crée le salon sur Discord (texte, annonces ou forum), rangé dans la catégorie voulue (ou une nouvelle) à la place voulue, puis le sélectionne ; aussi dans **Paramètres → Channels Discord** et par l'outil Claude `create_channel`. Les fils et posts de forum se créent tout seuls au premier envoi. Le bot a besoin de la permission **Gérer les salons**
- **Autocomplétion live** des entités HA, services HA et channels Discord dans tous les formulaires
- **Panel de la Passerelle** (version 2.6.0) : BotPanel embarque le kit commun des sites de Noë. La page **Paramètres** (`/parametres`) montre les sections communes (Mise à jour, Mes données, Claude, Apparence, Mon compte, Sur le téléphone…) et celles de BotPanel (Général, Couleurs, Channels Discord, Intégrations) — voir [Panel de la Passerelle](#panel-de-la-passerelle)
- **Clés par appareil** : chaque machine (Passerelle, Home Assistant, Proxmox…) a sa propre clé `bp_…`, avec ses droits, son journal d'appels et une limite de 120 appels par minute ; révocable à tout moment dans **Paramètres → Intégrations → Appareils connectés** — voir [Clés par appareil](#clés-par-appareil)
- **Surveillance de la Passerelle** : chaque minute, BotPanel ouvre `https://super-nono.cc/sante` par l'adresse publique (Cloudflare, tunnel, Authentik, hub). Après 5 échecs de suite (les coupures plus courtes sont les mises à jour et la sauvegarde du matin), il envoie la notification `passerelle_en_panne`, une seule fois par panne ; au retour, `passerelle_retablie` avec la durée, puis il donne le début et la fin de la panne au hub (`POST /api/botpanel/passerelle`, signé comme les boutons webhook). Un échec ne compte que si Discord répond (sinon c'est Internet qui est coupé) ; l'état est gardé en base, un redémarrage ne renvoie pas l'alerte. Les deux notifications se créent dans BotPanel (variables `{var:probleme}`, `{var:depuis}`, `{var:duree}`, `{var:lien}`) ; si elles manquent, un avertissement va dans le journal (`app/surveillance_passerelle.py`)
- **Surveillance de Home Assistant et du monitoring** (2.5.0) : un message sur Discord quand Home Assistant ne répond plus depuis 5 minutes, un autre au retour avec la durée ; pareil pour un bloc de monitoring qui n'arrive plus à se mettre à jour (salon supprimé, permission retirée…). Une panne de Discord ou d'Internet n'est pas comptée, un redémarrage ne renvoie pas l'alerte. Rien à préparer : le message par défaut part dans le salon par défaut. Pour choisir le salon ou le texte, créer une notification avec le slug `ha_en_panne`, `ha_retabli` (variables `{var:probleme}`, `{var:depuis}`, `{var:duree}`, `{var:lien}`), `monitoring_en_panne` ou `monitoring_retabli` (en plus : `{var:bloc}`). Se coupe dans **Paramètres → Général → « Prévenir en cas de panne »** (`app/surveillance_ha.py`)
- **Page Historique** : tous les envois et clics de boutons rangés par jour, avec **origine de l'envoi** (Home Assistant / Proxmox / API / Manuel / Test / Surveillance) et **raison des échecs** en clair ; filtres (dont **Échecs**) et purge. Les appels refusés (mauvaise clé, notification inconnue) y sont aussi
- **Envois plus sûrs** : si Discord répond « indisponible » (503) ou ne répond pas à la connexion, l'envoi est retenté 2 fois ; si Internet manque au démarrage, le bot réessaie tout seul
- **Intégration Home Assistant native** : composant HA (1.3.0 : boutons par notification, action `botpanel.envoyer`, capteurs d'état, capteur « Clé BotPanel »), avec sa propre clé d'appareil ; une clé refusée déclenche « Reconfigurer » dans HA
- **Intégration Proxmox VE / PBS** : les backups/sync envoient leurs notifs directement à BotPanel (webhook natif), avec variables `{var:...}` et couleur auto selon le statut
- **Serveur MCP intégré** sur `/api/mcp` (module « Claude » du kit de la Passerelle), branché à Claude **par OAuth** (bouton « Se connecter », connexion Authentik, « Autoriser ») : **Claude peut piloter BotPanel** — lister/déclencher/créer/**modifier**/**supprimer** des notifications (boutons d'action HA, images), **créer/modifier/supprimer/exécuter des commandes slash**, **créer/modifier/supprimer/envoyer des blocs de monitoring**, gérer les **couleurs préconfigurées** et les **salons favoris**, choisir la **destination** de chaque envoi (salon, fil, post forum nouveau ou existant, mention), dupliquer / prévisualiser, lister les salons, forums et fils Discord, statistiques, purge de l'historique, voir les **appareils connectés** (sans leur clé), **créer un salon Discord** (texte, annonces ou forum, dans une catégorie, à la place voulue), créer des **commandes webhook**, envoyer un message ponctuel, lire l'état, l'**historique** et les **erreurs**. Voir [`docs/MCP.md`](docs/MCP.md)
- **Aide contextuelle** : des petits « ? » partout ouvrent une feuille d'explication (fini la page Aide séparée)
- **Aperçu live avec vraies valeurs HA** : l'éditeur de notification résout `{state:...}`/`{attr:...}`/Jinja avec les valeurs réelles récupérées en direct
- **Connexion par la passerelle Authentik** de super-nono.cc : pas de page de connexion ni de mot de passe dans BotPanel, un compte par e-mail créé à la première visite, réservé au groupe « authentik Admins »
- **Appli sur l'écran d'accueil** (manifeste et icônes servis par le kit) + interface animée (respecte « réduire les animations »), squelettes de chargement, états vides illustrés
- **Interface commune de la Passerelle** (thème Encre servi par `/commun/v1/commun.css` et `commun.js`, sans Verre) : **barre commune dessinée par le hub** (menu à gauche sur ordinateur, onglets et « Plus » sur téléphone ; BotPanel déclare seulement ses pages), listes en tuiles avec recherche, éditeurs avec aperçu Discord collant et barre Enregistrer toujours visible

## Le site web

Le site est l'interface d'administration du bot, accessible sur `http://IP_LXC:8080`. Il regroupe plusieurs sections : Accueil, Notifications, Commandes, Monitoring, Historique et Paramètres.

> **Aide contextuelle** : partout où c'est utile, un petit **« ? »** ouvre une feuille d'explication (identifiant, salon ou forum, placeholders, clé API, Claude, sauvegarde…), y compris l'intro de chaque page (Commandes, Monitoring, éditeurs), avec encadrés colorés et blocs de code copiables. Plus besoin d'une page Aide séparée (l'ancienne reste accessible sur `/aide` en secours).

> **Animations** (2.10.0 : toutes prises au hub) : BotPanel n'écrit plus aucune animation, il utilise celles de l'interface commune (`Anim`, `Encre`, voir `passerelle/docs/animations.md` du dépôt SuperNon0/site) : une amélioration faite sur le hub se voit donc ici sans rien changer. Les listes arrivent en cascade (une seule fois), les compteurs de l'accueil montent (`data-nombre`), les barres du graphique poussent (`.vb`), un bouton qui travaille tourne puis dessine sa coche (`Encre.occupe`), le menu « ⋯ » est celui du hub (feuille du bas sur téléphone). Dans les éditeurs, blocs, boutons et valeurs **glissent à leur nouvelle place** (`rangerLignes` dans `static/js/editor.js`, qui s'appuie sur `Anim.ranger`) ; un bloc tenu **suit le doigt**, les autres s'écartent, et la page défile toute seule près du haut ou du bas de l'écran. « Moins d'animations » (Paramètres) et le réglage de l'appareil coupent tout. S'il en manque une, elle se demande au projet Hub ; un test vérifie qu'aucune n'est écrite dans le site.
>
> **Squelettes de chargement** : à la première visite, les listes (notifications, commandes, monitoring, historique) affichent des blocs animés (`data-skeleton`) le temps que les données arrivent. Ensuite, la **dernière liste vue s'affiche tout de suite** (gardée dans l'onglet, `sessionStorage`) puis se met à jour.
>
> **Pages rapides (2.4.0)** : les fichiers `/static/…` ont une adresse qui change avec leur contenu (`?v=<empreinte>`, `app/statique.py`) : le navigateur les garde un an sans redemander, et une mise à jour est visible tout de suite. Les fichiers de l'interface commune (`/commun/v1/…`) sont gardés de la même façon depuis la 2.7.2 : chaque page est redemandée (`Cache-Control: no-cache`) et porte l'empreinte de la copie servie (`kit.versionner`), donc un changement fait sur le hub se voit à la page suivante. Les réponses de plus de 1 Ko sont **compressées** (gzip), sauf `/api/mcp` et celles qui le sont déjà (interface commune). Les entités Home Assistant ne sont demandées qu'au moment d'ouvrir une liste, une fois par page.
>
> **Retour à sa place** : après avoir enregistré ou annulé, la liste revient sur la ligne modifiée, une lumière en fait le tour. Un double clic n'envoie qu'une fois.
>
> **Changements non enregistrés** : quitter un éditeur modifié demande confirmation. Dans le logiciel Multi-outils, qui n'a pas la fenêtre « Quitter la page ? » des navigateurs, c'est BotPanel qui pose la question (2.10.0) ; avant, le logiciel annulait le départ sans rien dire et le site semblait figé (`static/js/ux.js`).
>
> **États vides illustrés** : quand une liste est vide, un écran avec icône + message + bouton d'action s'affiche (au lieu d'un simple texte).
>
> **Écran d'accueil** : le kit sert `/manifest.webmanifest`, `/sw.js`, `/apple-touch-icon.png`, `/icone-192.png`, `/icone-512.png`, `/icone-maskable.png` et `/favicon.ico` (le logo dessiné par le hub quand `site.json` en donne un, kit 1.2 ; sinon les fichiers de `app/web/static/icones/`), ouverts sans connexion par la passerelle. La marche à suivre est dans **Paramètres → Sur le téléphone** (section commune).

> **Interface commune** : chaque page charge `/commun/v1/commun.css` et `/commun/v1/commun.js` (le thème Encre, servis par le kit à partir de la copie de l'agent de la Passerelle ; sans agent, le kit la prend lui-même sur le hub (`/commun/v1/`, chaque fichier vérifié par SHA-256, gardée dans `data/commun-secours/`, revérifiée toutes les 6 h) ; aucune copie d'Encre dans le dépôt). `static/css/botpanel.css` habille seulement les briques propres au panel avec les mêmes jetons : il ne redéfinit **aucun** élément commun (barre du bas, menu, pages, boutons, jetons, flou), donc une modification faite sur le hub change aussi BotPanel (point B17 de la Vérification de la Passerelle). **Pas de style « Verre »**. Ce qu'elle apporte :
> - **Thème clair / sombre** automatique (suit l'appareil, le script du `<head>` pose toujours `data-theme`) ou forcé, et **couleur d'accent au choix** dans **Paramètres → Apparence** (section commune du kit).
> - **Barre commune (depuis la 2.1.0)** : **toute la barre est dessinée par le hub** (`Commun.barre` de l'interface commune), comme sur tous les sites de la Passerelle. BotPanel déclare seulement ses pages avec `kit.menu` dans `app/kit.py` : Accueil, Notifications, Commandes, Monitoring (les 4 onglets du téléphone), Historique, Aide. Les gabarits n'ont plus que le squelette `.app` > `.main` > `main.pages` et `<body data-page>` qui allume le bon menu.
> - **Ordinateur** (1000 px et plus) : **menu à gauche** (logo Passerelle qui ouvre « Mes sites », les pages, puis en bas la personne, **Paramètres**, **Aide** (la page `/aide` de BotPanel) et **Se déconnecter**) ; le contenu prend **toute la largeur** de l'écran.
> - **Téléphone et tablette** : barre du haut (logo et nom) + **4 onglets** (Accueil, Notifications, Commandes, Monitoring) et **Plus** (Historique, Paramètres, Apparence, Aide, Se déconnecter). Mon compte et Apparence restent aussi dans Paramètres.
> - **Pas de recherche Ctrl K** dans BotPanel (choix de Noë du 15/12/2026 : la recherche reste sur le hub). Sur une liste, `/` place toujours le curseur dans la recherche de la liste.
> - **Feuilles** à la place des fenêtres : l'aide « ? », les confirmations et les questions (nom d'un preset de couleur…) montent du bas sur téléphone et s'ouvrent au centre sur ordinateur ; le **bouton retour du téléphone** les referme. Plus aucune boîte grise du navigateur (`alert`, `confirm`, `prompt`).
> - **Messages** (« Enregistré », erreurs) posés au-dessus de la barre du bas.
> - **Polices servies par le site** (DM Serif Display, Archivo, DM Mono : plus d'appel à Google Fonts), **icônes au trait** à la place des emojis de l'interface, champs en 16 px (pas de zoom automatique sur iPhone), zoom autorisé, contraste vérifié.
> - **Écran « Connexion requise / Réservé aux administrateurs / Compte suspendu »** et **assistant de configuration** assortis (la connexion elle-même est faite par la passerelle).
> - Gardé de la version précédente : **listes en tuiles** avec recherche et menu **« ⋯ »** (*Cloner* / *Supprimer*), bouton **« + Nouveau »**, **aperçu Discord collé à droite** dans les éditeurs sur grand écran, barre **Annuler / Tester / Enregistrer** collée en bas, **Ctrl+S**, alerte **« Modifications non enregistrées »**.
> - Les couleurs passent toutes par les **jetons** de `encre.css` ; l'aperçu Discord garde volontairement les couleurs de Discord (jetons `--dc-*`).

### Accueil (`/dashboard`)

État du bot et de Home Assistant, puis des tuiles **cliquables** : envois, échecs et clics du jour (« Échecs » ouvre l'Historique filtré), monitoring (avec le nombre de blocs dont la dernière mise à jour a raté), notifications, activité de la semaine. Dessous, le graphique des 7 derniers jours (envois et échecs) et l'activité récente. Les chiffres du jour repartent à minuit **à l'heure du serveur** et se mettent en pause quand l'onglet est caché.

### Accueil (`/dashboard`)

État du bot et de Home Assistant, puis des tuiles **cliquables** : notifications, commandes, monitoring (avec le nombre de blocs dont la dernière mise à jour a raté), envois, clics et erreurs du jour (l'erreur ouvre l'Historique filtré sur les échecs). Dessous, le graphique des 7 derniers jours (envois et échecs) et l'activité récente. Les chiffres suivent la **journée de Paris** (heure du serveur) et se mettent en pause quand l'onglet est caché.

### Notifications (`/notifications`)

Page principale. Elle liste toutes les notifications enregistrées, **groupées par leur groupe** (le champ « rangement sur le site », indépendant de Discord) si défini. Pour chaque notification on peut : tester l'envoi, éditer, cloner ou supprimer.

Sous chaque titre : le **dernier envoi**, le nombre d'envois, les clics et les échecs (les essais ne comptent pas). La pastille **« Rien depuis 3 mois »** ne garde que les notifications endormies. Les compteurs partent de l'Historique au passage à la 2.5.0, puis vivent à part : vider l'Historique ne les remet pas à zéro.

**« Sélectionner »** transforme la liste en choix (une ligne, ou tout un groupe). « Modifier » ouvre une feuille : salon ou forum, groupe, importance, couleur ; ce qui reste sur « Ne pas changer » n'est pas touché. Un **résumé** montre ce qui va changer, ligne par ligne, avant d'enregistrer ; tout est enregistré d'un coup, ou rien. Vers un forum, chaque notification garde son post (ou prend son titre), sauf si un post commun est donné.

L'éditeur commence par **ce qu'il faut pour envoyer** ; le reste est replié, avec ce qu'il contient écrit à droite (« 3 champs », « Classique »…) :
- **Où** : un seul menu pour les favoris, les salons et les forums. Un salon texte propose « Dans un fil », un forum demande le post. **« + Nouveau salon ou forum… »** ouvre une feuille (nom, type, catégorie, place) : le salon est créé sur Discord et choisi tout de suite. « Coller l'ID… » accepte aussi un fil existant
- **Post du forum** : un seul champ de recherche qui montre les posts actifs, puis ceux que Discord a **rangés** (300 au plus). Un envoi rouvre un post rangé ; un nom inconnu crée un nouveau post ; **vide, le post prend le titre** de la notification
- **Titre et message** (Markdown), avec **« + entité »** (valeur Home Assistant) et **« + variable »** (valeur donnée à l'envoi). L'**identifiant** (slug) est tiré du titre pour une nouvelle notification, sans doublon ; « Changer » permet de l'écrire soi-même. Il ne bouge plus une fois la notification créée
- **Couleur** (sélecteur + **pastilles de presets**, la pastille **＋** enregistre la couleur actuelle)
- **Importance** : *Discret*, *Normal* ou *Important*. **Qui est mentionné** (`@everyone`, `@here`, un rôle, une personne) n'apparaît que pour une notification importante, ou si une mention est déjà réglée
- **Boutons** : cases « Supprimer » et « Snooze » (N minutes, ou **« Me demander quand »** : 2 à 10 durées ou heures proposées au clic), plus des boutons d'action (texte + emoji, couleur, ordre ↑/↓) dont on choisit le **type** : *Home Assistant* (service, entité avec sélecteur 🔍, data JSON en option avancée), *Lien* (adresse à ouvrir, `{var:...}` accepté) ou *Webhook* (URL appelée au clic + données JSON envoyées). Case **« Demander « Tu es sûr ? » »** pour les actions risquées (garage, alarme, redémarrage). **« Questions posées au clic »** ouvre un formulaire, **« Dans le menu ••• »** range le bouton au bout de la rangée
- **Petite image et pied de message** (replié) : petite image, pied, date
- **Mise en page** (replié, 2.8.0) : **une seule** mise en page en blocs (champs, textes, images, séparateurs, boutons), voir ci-dessous
- **Rangement sur le site** (replié) : le groupe dans la liste, indépendant de Discord

**Nouvelle notification** : elle reprend le salon (et le post ou le fil s'il est partagé), la couleur, le groupe, le pied, la date et les cases Supprimer / Snooze de la **dernière notification créée**. « Changer » en choisit une autre, ou les réglages de départ. L'importance, la mention, les textes et les boutons d'action ne sont jamais repris.

**Une seule mise en page** (2.8.0) : plus de choix « Classique / Enrichie » dans l'éditeur. On ajoute des blocs et on les range **en restant appuyé sur leur nom puis en glissant** (doigt ou souris ; ↑ ↓ restent pour le clavier). Chaque **champ** est un bloc (nom, valeur, « Côte à côte » en classique ou « Valeur à côté du nom » en enrichi, seul le réglage utile est montré, et un bouton ou une petite image à droite). BotPanel choisit le format tout seul : **classique** (vrais champs Discord, « côte à côte » en colonnes) quand la mise en page le permet, c'est-à-dire titre et message d'abord, puis **champs et textes dans n'importe quel ordre** (un texte devient un champ pleine largeur ; 2.8.3 : un séparateur fait passer en enrichi, plus de faux trait dans les champs), une grande image, les boutons en dernier, sans rien de replié, à côté ni de menu ; sinon **enrichi**. Que des champs : enregistrée sans blocs comme avant ; avec textes ou traits : blocs gardés, envoi en classique (`en_classique()` de `app/bot/mise_en_page.py`). L'éditeur le dit sous « Mise en page » et l'aperçu suit. Les notifications existantes ne changent pas tant qu'on ne les modifie pas ; une notification enrichie enregistrée garde ses champs en blocs `text` avec `name`.

**Mise en page enrichie** (2.6.0) : on ajoute des **champs** seuls (bloc `text` avec `name` : nom en gras, la valeur dessous ou à côté avec `same_line`, `inline` = colonnes en classique seulement, avec un bouton ou une petite image à droite), des **textes** (avec, à droite, une petite image ou un des boutons), des **images** (1 à 10 adresses, en mosaïque) et des **séparateurs**, puis on range tous les blocs avec ↑ ↓, y compris « Titre et message », « Champs » et « Boutons ». L'aperçu range la mosaïque comme Discord et montre les titres (`#`, `##`, `###`) et les petites lignes (`-#`). Limites de Discord : **pas de colonnes** ni de tableau (chaque champ y a donc son **nom en gras puis sa valeur dessous**, ou à côté avec « Valeur à côté du nom »  ; 2.8.3 : plus de fausses colonnes en police fixe, l'éditeur dit pourquoi le message part en enrichi), 40 éléments et 4000 caractères par message (au-delà, le texte est coupé à l'envoi, et un bloc de code coupé est refermé ; trop d'éléments est refusé à l'enregistrement). Dans un message enrichi, **seule la mention choisie sonne** : un « @everyone » arrivé par une variable ne prévient personne. Rendu : `app/bot/mise_en_page.py` ; blocs gardés dans `notifications.blocks_json` (vide = classique).

**Détail repliable** (2.7.0) : « + Détail repliable », ou la case « Replié sous un titre » de n'importe quel bloc sauf « Titre et message ». Le titre et la petite ligne dessous acceptent variables et valeurs Home Assistant ; « Ouvert à l'arrivée » le montre d'avance. Deux blocs de suite au même titre partagent le même détail ; un détail sans rien à montrer n'est pas envoyé.

**Menu « ••• »** (2.7.0) : 8 actions au plus, regroupées par « Titre au-dessus », chacune avec une petite ligne facultative (`{state:…}` accepté). Discord ne l'accepte que dans un message enrichi : cocher la case y passe tout seul. En classique, ces boutons restent de simples boutons.

**Si Discord refuse la mise en page** (erreur 400), la notification part quand même en classique, et l'Historique le dit. Un essai (« Tester ») montre l'erreur au lieu de la contourner. Les éléments que discord.py 2.7 ne connaît pas encore sont dans `app/bot/composants.py`.

Un bouton d'action incomplet (service, adresse ou nom manquant) est signalé à l'enregistrement, au lieu de disparaître en silence.

Un **aperçu live** du rendu Discord est affiché pendant l'édition. Un bouton "Tester" envoie la notification dans Discord sans sauvegarder.

**L'aperçu se remplit avec le dernier vrai envoi** (2.11.0) : à la place des `{var:...}`, les valeurs de la dernière fois (« Rempli avec l'envoi d'hier 19:32 »). Un texte que Discord couperait et une image absente se voient tout de suite ; « Voir les variables » les remontre. « Tester » envoie ce que montre l'aperçu, mais ses boutons ne reçoivent pas ces valeurs : un clic dans un essai n'agit pas sur le vrai dernier envoi. BotPanel garde un seul jeu de valeurs par notification (table `notification_valeurs`, 6000 caractères par valeur) ; les essais, les échecs et les envois sans valeurs ne le changent pas, et il ne part pas dans l'export.

> **Coller une configuration (2.2.0)** : le bouton **« Coller une config »** (en haut de l'éditeur, ou sur la liste pour une nouvelle notification) ouvre une feuille où l'on colle un JSON au format `botpanel-notification/1` : **tout le formulaire se remplit** (salon, fil / post forum, texte, couleur, images, champs, boutons, mention, mise en page). Rien n'est enregistré avant « Enregistrer ». Le format est celui de l'outil MCP `create_notification`, plus `channel` = **nom du salon** (sans #, emoji, accents ni casse ; un nom de forum passe en mode Forum). Le JSON peut être dans un bloc de code ou entouré de texte ; un slug déjà pris reçoit `_2` ; en modification le slug actuel est gardé ; les boutons incomplets sont écartés et listés dans « à vérifier ». Dans la même feuille : **« Copier le modèle pour un autre site »** (consignes + exemple à donner à un site ou un assistant) et, en modification, **« Copier la configuration de cette notification »** (exemple de style). Format complet : [docs/CONFIG-NOTIFICATION.md](docs/CONFIG-NOTIFICATION.md). Pour que le hub ou un site de la Passerelle prépare ses notifications à coller (sans jamais les créer lui-même) : [docs/HUB-NOTIFICATIONS-A-COLLER.md](docs/HUB-NOTIFICATIONS-A-COLLER.md).

> **Aperçu avec vraies valeurs Home Assistant** : l'aperçu résout en direct les placeholders HA (`{state:...}`, `{attr:...}`, `{unit:...}`, Jinja HA) avec les **valeurs réelles** récupérées depuis Home Assistant (endpoint `POST /api/notifications/resolve-preview`, sans rien envoyer sur Discord). Un voyant indique l'état (point vert : valeurs en direct / point rouge : HA injoignable) et un bouton **« Valeurs HA »** rafraîchit. Les `{var:...}` (remplis au déclenchement) restent affichés tels quels. Le bouton **« + entité »** de la barre d'outils ouvre un sélecteur d'entités **groupé par domaine** (💡 Lumières, 🔌 Interrupteurs, 📊 Capteurs, 🌡️ Chauffage/clim…) avec des **puces de filtre** par domaine, une **recherche** par nom/`entity_id`, et l'**état/valeur en direct** affiché à droite de chaque entité (ex. `21.4 °C`, `on`) ; l'entité choisie est insérée sous forme `{state:...|--}` à l'endroit du curseur. Les domaines de **moins de 5 entités** sont automatiquement regroupés dans un fourre-tout **« 🗃️ Divers »** pour garder la barre lisible.

### Commandes (`/commands`)

Gestion des commandes slash personnalisées, **rangées par groupe** (repliables, comme les notifications). Sur chaque ligne : interrupteur **Active / Arrêtée** en un clic, **Tester** (exécute l'action et montre la réponse), **Éditer**, **Cloner** (copie désactivée `<nom>-copie`) et **Supprimer**.

L'éditeur est organisé en blocs :
- **La commande** : nom (après `/`), description Discord, **groupe** (rangement sur le site), active ou non
- **Ce que fait la commande** : *Répondre seulement* (aucune action, ex. `/temperature`), *Service HA*, *Script*, *Scène* ou *Notification BotPanel* (liste déroulante). Sélecteur d'entités 🔍 groupé par domaine
- **Réponse sur Discord** : visible **seulement par l'auteur** ou **par tout le salon** ; message Markdown où les `{state:...}` / `{attr:...}` / Jinja HA sont remplacés par les **vraies valeurs** au moment de la réponse (bouton **+ entité**) ; option **carte** (titre, couleur avec presets, grande image)
- **Aperçu live** avec les valeurs HA réelles (voyant 🟢/🔴)
- **Boutons sous la réponse** : boutons d'action HA, lien ou webhook (ex. « Éteindre »)

Les utilisations des commandes et les clics sur leurs boutons sont tracés dans l'**Historique** (type « Commandes / »). Un compteur affiche le quota utilisé sur les 100 commandes autorisées par Discord ; les noms `ha`, `clear` et `demande` sont refusés. Si Discord refuse la mise à jour des commandes ou ne répond pas, la commande est bien enregistrée et un message le dit.

### Monitoring (`/monitoring`)

Gestion des blocs de monitoring — des messages épinglés qui se mettent à jour automatiquement dans un channel Discord à intervalle régulier. La liste est **rangée par groupe** ; chaque ligne montre le salon et le **dernier passage** (ou la raison de l'échec), avec un interrupteur **Actif / Arrêté**, **Actualiser** (met le message Discord à jour tout de suite), **Éditer**, **Cloner** (copie désactivée) et **Supprimer**.

Chaque bloc expose :
- un **nom** (placeholders acceptés), une **icône** (emoji, ou URL → miniature), une **couleur** (pastilles de presets) et un **groupe**
- le **channel Discord** cible (favoris ★ en tête) et le **rythme** (30 s, 1 min, 5 min… ou valeur libre, min. 30 s)
- un **texte sous le titre**, une **miniature**, une **grande image** (URLs avec placeholders, ex. caméra), un footer et l'heure de mise à jour
- des **valeurs affichées**, chacune soit **une entité** (état ou attribut, **unité HA ajoutée automatiquement** si le suffixe est vide, **arrondi** 0/1/2 décimales, entité indisponible → « indisponible »), soit un **texte libre** combinant plusieurs placeholders (`{state:sensor.temp|--} °C · {state:sensor.hum|--} %`)
- des **boutons** sous le message : actions HA / lien / webhook (avec « Tu es sûr ? » au choix) et « 🔄 Actualiser » ; après un clic, le bloc est **re-rendu tout de suite** avec le nouvel état

L'**aperçu** de l'éditeur affiche les **vraies valeurs** actuelles de Home Assistant (endpoint `POST /api/monitoring/preview`, sans rien envoyer sur Discord) — avant, il n'affichait que le nom des entités.

Le bot crée le message épinglé au premier cycle et ne fait que l'éditer ensuite, directement par son id (un seul appel Discord par cycle). Si le message est supprimé manuellement sur Discord, il est recréé au cycle suivant ; une panne passagère de Discord ne crée **pas** de second message (2.1.1). Changer le salon d'un bloc **retire l'ancien message** et en poste un dans le nouveau (2.4.0). **Arrêter ou supprimer** un bloc propose d'effacer aussi son message (case cochée d'avance, 2.5.0). Après un échec, le bloc réessaie **chaque minute pendant 10 minutes**, puis reprend son rythme. L'Historique ne note que les **changements** : le premier échec avec sa raison, puis le retour à la normale, plus chaque passage. Les lignes de monitoring sont gardées **7 jours** (entretien automatique toutes les 6 heures).

### Paramètres (`/parametres`)

`/parametres` est la **page commune du kit** de la Passerelle (`/settings` et `/reglages` y redirigent). Chaque réglage n'affiche qu'**une phrase courte** ; les explications sont derrière le bouton **« ? »**, les actions secondaires dans le menu **« ⋯ »**.

- **Sections communes (kit)** : Mise à jour (par l'agent de la Passerelle, sauvegarde avant et retour tout seul si ça ne redémarre pas), Mes données (export / import au format `botpanel-export/1`, les anciens fichiers d'export sont encore lus), Claude (MCP), Apparence, Mon compte, Sur le téléphone, Journal et erreurs.
- **Général** : adresse de la page d'accueil (réglage `page_accueil`, lue et changée aussi par les outils Claude). Depuis la 2.1.0, elle ne sert plus à la barre : le logo de la barre commune ouvre toujours « Mes sites ». **Prévenir en cas de panne** : messages quand Home Assistant ou un bloc de monitoring ne répond plus (oui par défaut).
- **Couleurs** : presets de couleurs nommés, affichés en **pastilles** dans tous les éditeurs ; on peut aussi en créer un depuis un éditeur (pastille **＋**).
- **Channels Discord** : **channels favoris**, channels texte et forum détectés par le bot (bouton **Nouveau salon** pour en créer un sur Discord), **threads / posts actifs** (« ⋯ » → Réinitialiser).
- **Intégrations** : **Appareils connectés** (une clé par appareil, voir [Clés par appareil](#clés-par-appareil)), **secret des boutons webhook** (« ⋯ » → Copier / Régénérer), Home Assistant joignable.

Les personnes se gèrent dans Authentik (groupe « authentik Admins ») : plus de section Comptes.

### Historique (`/historique`)

Journal de toutes les activités du bot, **un titre par jour** : envois de notifications, clics sur les boutons (Supprimer, Snooze, action HA, webhook), commandes, monitoring. Chaque entrée indique la notification concernée, l'**origine de l'envoi** (Home Assistant / Proxmox / API / Manuel / Test / Snooze / Claude), la personne (pour les clics), l'heure et, si l'opération a raté, **la raison en clair** (« Le bot n'a pas la permission d'écrire dans ce salon », « Salon introuvable »…).

- **Filtres** en pastilles : Tout (sans les passages de monitoring réussis), Échecs, Envois, Boutons, Commandes, Snooze, Suppressions, Monitoring. L'adresse garde le filtre (`?kind=send`, `?echecs=1`). **« Voir plus »** remonte plus loin.
- **Appels refusés** (2.4.0) : une machine qui se présente avec une mauvaise clé, ou qui demande une notification inconnue, laisse une ligne (heure, chemin, début de la clé au plus : 6 caractères). Les appels répétés sont regroupés (« × 12, dernier à 08:15 ») et limités à 30 lignes nouvelles par heure (`app/refus.py`).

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

### `/demande` — une question à ta maison

`/demande question:La porte est verrouillée ?` (2.11.0). Réservé aux administrateurs du serveur Discord ; la réponse n'est visible que de toi, et finit par sa source (« D'après Home Assistant (Serrure). »).

- **Lecture seule** : la commande n'appelle aucun service Home Assistant et n'envoie aucune notification (`app/demande.py`).
- **Ce qui part chez Claude** : d'abord ta question et les *noms* de tes appareils et de tes notifications, sans leurs valeurs, pour choisir quoi lire ; puis les valeurs et les dates choisies, et rien d'autre. Jamais les caméras, les champs de texte libres (`input_text`) ni les attributs hors liste.
- **Jusqu'où elle remonte** : 10 jours dans Home Assistant (ce qu'il garde par défaut), 30 jours dans l'Historique de BotPanel, avec les valeurs du dernier envoi de chaque notification.
- **L'IA passe par le hub** (`kit.ia`, kit 1.4.0) : la clé Anthropic et le plafond de dépense se règlent dans la Passerelle → Paramètres → Intelligence artificielle. Sans clé, la commande le dit. Compter environ 0,003 $ par question avec un millier d'appareils.
- Si Home Assistant ne répond pas, la réponse vient de l'Historique seul et le dit. Chaque question laisse une ligne dans l'Historique.

### Commandes personnalisées

Créées et gérées depuis `/commands` sur le site. Elles sont synchronisées sur la guild instantanément à chaque modification. Six types d'action disponibles :

| Type | Comportement |
|------|-------------|
| `message` | Aucune action : la commande répond seulement (ex. `/temperature` qui affiche `{state:sensor.temp_salon}`) |
| `service` | Appelle `domain.action` avec entity et data optionnels |
| `script` | Exécute un script HA (`script.<nom>`) |
| `scene` | Active une scène HA (`scene.turn_on`) |
| `notification` | Envoie une notification BotPanel — choisie dans une **liste déroulante** de toutes les notifications (regroupées par groupe), plus besoin de taper le slug |
| `webhook` | `POST` signé vers l'adresse d'un site (comme les boutons webhook, événement `slash_command`) ; le `message` rendu par le site s'affiche en message éphémère, une erreur est dite en clair (« le site a répondu 404 »). Variables : `{var:user}`, `{var:user_id}`, `{var:channel_id}`, `{var:commande}`. Pour une action d'un site de la Passerelle : copier l'adresse et les données depuis Paramètres → BotPanel du site |

> Les noms `ha`, `clear` et `demande` sont réservés et ne peuvent pas être utilisés pour des commandes personnalisées.

## Architecture

```
app/
├── main.py              # Lance bot + API dans la même event loop asyncio
├── config.py            # Pydantic Settings (lit .env)
├── passerelle_kit/      # Kit de la Passerelle (copié tel quel de SuperNon0/site)
├── passerelle.py        # Adaptateur FastAPI : identité, comptes par e-mail
├── kit.py               # Petite appli Flask qui porte le kit (pages communes, MCP)
├── mcp_outils.py        # Outils de Claude
├── demande.py           # /demande : question à la maison, par l'IA du hub (lecture seule)
├── cles_api.py          # Clés par appareil
├── refus.py             # Appels refusés notés dans l'Historique (regroupés, limités)
├── log_buffer.py        # Avertissements et erreurs du serveur, gardés en base (500)
├── statique.py          # /static : adresses versionnées, cache long, compression
├── heures.py            # Dates de la base (UTC) à l'heure du serveur
├── sauvegarde.py        # Export / import de la configuration
├── surveillance_passerelle.py  # Prévient quand la Passerelle tombe
├── surveillance_ha.py   # Pareil pour Home Assistant et les blocs de monitoring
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
├── bot/                 # discord.py : client, notifications, mise_en_page + composants (messages enrichis), views, formulaires, rappels (Snooze), slash, monitoring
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
  -H "Authorization: Bearer bp_…" \
  -H "Content-Type: application/json" \
  -d '{"id": "mon_slug"}'
```

Cette route est appelée par des **machines** (le hub en direct sur
`http://192.168.0.170:8080`, Home Assistant, Proxmox, tes projets). Depuis la 2.0.0,
**une clé d'appareil est obligatoire** (droit « notifications ») : voir
[Clés par appareil](#clés-par-appareil).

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
curl -X POST http://IP_BOTPANEL:8080/api/notify -H "Authorization: Bearer bp_…" -H "Content-Type: application/json" \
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
 "vars": {"lien": "…", "id": "42"}, "data": {"recette": "42"},
 "form": {"portions": "6"}}
```

- `vars` : les variables passées à `/api/notify` pour **ce message** (gardées
  30 jours en base, table `message_vars`, seulement si la notif a un bouton Home Assistant ou webhook, ou le Snooze),
  et les réponses au formulaire.
- `form` : les réponses seules, si le bouton pose des questions (une liste pour des cases à cocher).
- `data` : le JSON « Données envoyées » du bouton, avec les `{var:...}` remplis.
- Réponse facultative `{"message": "Ajoutée !"}` : affichée (en privé) à la personne
  qui a cliqué. Sinon « ✅ <bouton> exécuté ». Délai max 10 s ; un code HTTP ≥ 400
  affiche une erreur et est tracé dans l'Historique.
- **Signature** : en-têtes `X-BotPanel-Timestamp` et
  `X-BotPanel-Signature: sha256=<hex>` = HMAC-SHA256 de `"<timestamp>.<corps brut>"`
  avec le **secret webhook** (Paramètres → Intégrations). Vérification en Python :

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(SECRET.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
ok = hmac.compare_digest(expected, request.headers["X-BotPanel-Signature"])
```

### Questions au clic (formulaire)

Un bouton Home Assistant ou webhook (notifications, commandes, monitoring) peut poser
**1 à 5 questions** avant d'agir. Discord ouvre une petite fenêtre ; l'action part après
« Envoyer », et rien ne se passe si on la ferme.

| Réponse | Ce que la personne voit | Ce que reçoit l'action |
|---|---|---|
| **Un seul choix** | 2 à 10 choix | la valeur du choix |
| **Des cases à cocher** | 1 à 10 cases | une liste |
| **Un texte** | une zone à remplir | le texte |

- Les choix s'écrivent un par ligne : `* Salon = light.salon | Celle du film` (`*` = choisi
  d'avance, `= valeur` = ce que reçoit l'action, `| précision` = petite ligne dessous).
- Chaque réponse remplit une variable, à mettre dans l'entité, les données JSON ou l'adresse :
  `{var:quelle_piece}`. Des cases cochées dans l'entité visent toutes les entités choisies.
- Le **service** Home Assistant n'accepte jamais de variable, et une entité restée vide
  n'est pas envoyée : l'action ne vise jamais toute la maison par accident.
- L'Historique garde les réponses à côté du clic.
- Rien n'est gardé en mémoire entre la question et la réponse (`app/bot/formulaires.py`).

## Clés par appareil

Chaque machine qui appelle BotPanel a **sa propre clé** : la Passerelle (tous les sites
passent par elle), Home Assistant, Proxmox… Elles se gèrent dans **Paramètres →
Intégrations → Appareils connectés** :

- **Ajouter un appareil** : un nom et des droits ; la clé `bp_…` (`bp_` +
  `secrets.token_urlsafe(32)`) est montrée **une seule fois**, avec un bouton Copier.
- Chaque ligne dit « Utilisée il y a 3 min », « Jamais utilisée » ou « Révoquée » ; le « ? »
  montre les droits et les 10 derniers appels ; le menu « ⋯ » propose Régénérer, Révoquer
  et Supprimer (avec confirmation).
- **Droits** : `notifications` (`/api/notify`, liste des notifications par
  `/api/integration/notifications`), `monitoring` (`/api/integration/monitoring`),
  `integration` (`/api/integration/state`, `/trigger`, `/proxmox/…`).
  `/api/integration/ping` accepte toute clé valable et rend son nom et ses droits.
  `/api/integration/tout` (2.10.0) rend la clé, l'état et les notifications en un seul appel :
  il demande `integration` **et** `notifications`.
- **Envoi** : `Authorization: Bearer bp_…` (à préférer) ou `X-API-Key: bp_…`. Jamais dans
  l'adresse.
- **Réponses** : pas de clé, clé fausse ou révoquée → **401** ; clé sans le droit → **403**
  (le message dit lequel) ; plus de **120 appels par minute** pour une clé → **429**
  (`Retry-After: 60`).
- Seule l'**empreinte SHA-256** est gardée en base (comparée à temps constant) ; les logs
  ne montrent que les 6 premiers caractères. Chaque appel est noté (date, chemin, statut),
  200 derniers par clé ; ils sont écrits par lot, toutes les 5 minutes et quand on les regarde
  (2.10.0).
- **Reprise** : au premier démarrage de la 2.0.0, l'ancienne clé de Home Assistant
  (`INTEGRATION_API_KEY` ou celle des Paramètres) devient « Ancienne clé (Home
  Assistant) » et chaque jeton `SERVICE_JETONS` devient « Ancien jeton 1 (nom) »… avec
  tous les droits : rien ne casse le jour de la mise à jour. Remplace-les ensuite par
  des clés neuves et révoque les anciennes.

> Les notifications se créent **uniquement** à la main dans BotPanel ou par Claude (MCP) : les sites et le hub ne font que les **envoyer** (`/api/notify`) et lire leur liste. Plus de « Créer dans BotPanel » ni de salon de la Passerelle (2.0.2).

## Panel de la Passerelle

BotPanel fait partie du panel de la Passerelle (`passerelle.json` à la racine, notes de
version dans `nouveautes.json`) :

- Le **kit** (`app/passerelle_kit/` : `passerelle_kit.py`, `passerelle_auth.py`,
  `LISEZMOI.md`, `cas.json`, copiés **sans modification** depuis SuperNon0/site) est porté
  par une petite appli Flask (`app/kit.py`), montée en dernier à la racine de FastAPI
  (a2wsgi). Il sert les adresses communes : `/commun/v1/…`, `/api/commun/…`, `/sante`,
  `/statut`, `/manifest.webmanifest`, les icônes, `/sw.js`, `/reglages`, `/api/mcp` et
  son guichet OAuth. Le code asynchrone de BotPanel est appelé depuis le kit par
  `executer()` (`asyncio.run_coroutine_threadsafe`, 20 s au plus).
- **Mise à jour** : faite par l'agent de la Passerelle (Paramètres → Mise à jour, ou le
  panel). L'ancienne mise à jour maison (`deploy/update.sh`, carte, outils Claude
  `check_update` / `update_site` / `rollback_site` / `restart_site`) est retirée : Claude
  utilise l'outil commun `site` du kit. Son action `verifier` ouvre aussi les pages de
  BotPanel (celles de la barre, Paramètres et les créations), par l'adresse locale.
- **Connexion expirée** : quand un appel échoue, BotPanel demande à l'interface commune de
  vérifier (`Commun.connexion.verifier()`) ; le bandeau commun propose « Se reconnecter ».
- **Claude** : les outils de BotPanel gardent leurs noms et paramètres (`@kit.outil`),
  rangés en Lire / Modifier / Supprimer ; une suppression demande toujours
  `confirm="OUI"`. L'adresse ne change pas : `https://botpanel.super-nono.cc/api/mcp`, et
  les connexions déjà faites restent valables (clé OAuth tirée de `PASSERELLE_CLE`).
- Limite connue : l'action « vérifier » de l'outil `site` ouvre les pages avec le client
  de test de Flask, qui ne voit que les adresses du kit (`/statut`, `/sante`, …), pas les
  pages FastAPI de BotPanel.

## Endpoints

### API REST

| Méthode | Route | Usage |
|---------|-------|-------|
| `POST` | `/api/notify` | Déclenche une notification — `{"id": "<slug>"}` (HA ou tout projet, voir [docs/API.md](docs/API.md)) |
| `GET` | `/api/notifications` | Liste toutes les notifications, en entier |
| `GET` | `/api/notifications/liste` | La même liste en léger (sans les textes, nombre de boutons) : c'est elle qu'affiche le site |
| `POST` | `/api/notifications` | Crée une notification |
| `GET` | `/api/notifications/{id}` | Détail d'une notification |
| `PUT` | `/api/notifications/{id}` | Modifie une notification |
| `DELETE` | `/api/notifications/{id}` | Supprime une notification |
| `POST` | `/api/notifications/{id}/test` | Envoie la notification en test |
| `GET` | `/api/notifications/stats` | Vie de chaque notification : `{id: {envois, echecs, clics, dernier_envoi, dernier_echec, dernier_clic, endormie}}` |
| `POST` | `/api/notifications/lot` | Modifie plusieurs notifications : `ids`, puis `channel_id` (+ `forum`, `post`), `color`, `list_group` (`""` = sans groupe), `importance` ; `apercu: true` dit ce qui changerait sans enregistrer |
| `POST` | `/api/notifications/{id}/duplicate` | Duplique (slug `<original>_copy`) |
| `POST` | `/api/notifications/preview` | Prévisualise sans sauvegarder |
| `POST` | `/api/notifications/resolve-preview` | Résout les placeholders HA d'un brouillon (valeurs réelles, sans envoi) ; `extras` = autres textes à résoudre (blocs d'un message enrichi) |
| `POST` | `/api/notifications/config/lire` | Lit une configuration collée (`{"texte": "...", "notif_id": null}`) et renvoie `{notification, avertissements}`, sans rien enregistrer |
| `GET` | `/api/notifications/config/modele` | Modèle `botpanel-notification/1` à donner à un autre site |
| `GET` | `/api/notifications/{id}/config` | Configuration d'une notification, au même format (« Copier la configuration ») |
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
| `PUT` | `/api/monitoring/{id}` | Modifie un bloc ; `?effacer_message=true` retire aussi le message Discord d'un bloc arrêté |
| `DELETE` | `/api/monitoring/{id}` | Supprime un bloc ; `?effacer_message=true` : son message Discord aussi. Réponse `{"message_efface": true / false / null}` (`false` : Discord a refusé, `null` : rien à effacer) |
| `POST` | `/api/monitoring/preview` | Rendu d'un brouillon de bloc avec les vraies valeurs HA (sans envoi) |
| `GET` | `/api/monitoring/etats` | Dernier passage de chaque bloc depuis le démarrage : `{id: {ok, detail, quand}}` (UTC) |
| `POST` | `/api/monitoring/{id}/refresh` | Met à jour tout de suite le message Discord du bloc (502 avec la raison si ça rate) |
| `POST` | `/api/monitoring/{id}/duplicate` | Clone un bloc (désactivé) |
| `GET` | `/api/ha/entities?domain=light` | Entités HA (autocomplétion, filtrable par domaine) |
| `GET` | `/api/ha/services` | Services HA (autocomplétion) |
| `GET` | `/api/ha/ping` | Vérifie la connectivité avec HA |
| `GET` | `/api/discord/channels` | Channels texte de la guild (autocomplétion) |
| `GET` | `/api/discord/forum-channels` | Channels forum de la guild |
| `GET` | `/api/discord/forum-posts?channel_id=X` | Posts d'un channel forum, actifs puis rangés (`archived`) |
| `GET` | `/api/discord/threads` | Fils et posts forum actifs de la guild (id, nom, salon parent) |
| `GET` | `/api/discord/categories` | Catégories dans l'ordre de Discord avec leurs salons texte / annonces / forum (la première, id vide, = sans catégorie) |
| `POST` | `/api/discord/channels` | Crée un salon : `{name, kind: text\|announcement\|forum, category_id \| new_category, position: start\|end\|<id du salon après lequel>, topic}`. 403 si le bot n'a pas « Gérer les salons » |
| `GET` | `/api/settings/colors` | Presets de couleurs sauvegardés |
| `PUT` | `/api/settings/colors` | Enregistre les presets de couleurs |
| `POST` | `/api/settings/colors` | Ajoute un preset de couleur (même nom = remplacé) |
| `GET` | `/api/settings/channels` | Presets de channels sauvegardés |
| `PUT` | `/api/settings/channels` | Enregistre les presets de channels |
| `GET` | `/api/settings/threads` | Liste les threads Discord actifs |
| `DELETE` | `/api/settings/threads/{id}` | Réinitialise un thread (recréé au prochain envoi) |
| `GET` | `/api/logs` | Historique, du plus récent au plus ancien (filtres : `limit`, `kind`, `notification_id`, `success=false` pour les échecs, `monitoring=false` sans les passages réussis, `avant_id` pour la suite) |
| `DELETE` | `/api/logs/older/{days}` | Purge les logs de plus de N jours |
| `GET` | `/api/settings/home-url` | Adresse de la page d'accueil (réglage `page_accueil` ; ne change plus le logo de la barre) |
| `GET` | `/api/settings/integration` | HA joignable, version |
| `GET` | `/api/cles` | Appareils connectés (clés : nom, début, droits, dernier appel, révoquée) |
| `POST` | `/api/cles` | Ajoute un appareil → `{cle, fiche}` (clé montrée une seule fois) |
| `GET` | `/api/cles/{id}/appels?n=10` | Derniers appels d'une clé |
| `PUT` | `/api/cles/{id}` | Renomme / change les droits |
| `POST` | `/api/cles/{id}/regenerer` | Nouvelle clé (l'ancienne ne vaut plus rien) |
| `POST` | `/api/cles/{id}/revoquer` | Révoque |
| `DELETE` | `/api/cles/{id}` | Supprime |
| `GET` | `/api/settings/webhook-secret` | Secret de signature des boutons webhook (créé au premier appel) |
| `POST` | `/api/settings/webhook-secret/regenerate` | Régénère ce secret |
| `GET` | `/health` | Vérification de santé — `{"status": "ok"}` |
| `POST` | `/api/mcp` | **Serveur MCP** (JSON-RPC) pour Claude, servi par le kit — jeton OAuth du guichet du site. Voir [docs/MCP.md](docs/MCP.md) |
| `GET` | `/api/docs` | Documentation Swagger UI |

#### Connexion et comptes (`/api/auth/*`, personne connectée par la passerelle)

| Méthode | Route | Usage |
|---------|-------|-------|
| `GET` | `/api/auth/me` | La personne connectée (e-mail, nom, groupes, admin) |
| `GET` | `/api/auth/comptes` | Liste des comptes (admins) |
| `POST` | `/api/auth/comptes/{id}/actif` | Suspendre / réactiver un compte (admins, sans écran depuis la 2.0.0) |

#### Guichet OAuth du MCP (modèle `passerelle/docs/mcp-oauth.md`)

| Méthode | Route | Public ? | Usage |
|---------|-------|----------|-------|
| `GET` | `/.well-known/oauth-protected-resource[/api/mcp]` | oui | Fiche de la ressource |
| `GET` | `/.well-known/oauth-authorization-server` | oui | Fiche du guichet (PKCE S256, CIMD) |
| `POST` | `/api/mcp/oauth/inscription` | oui | Inscription d'un client (DCR) |
| `GET`/`POST` | `/api/mcp/oauth/autoriser` | **non** (Authentik) | Page « Autoriser Claude ? » |
| `POST` | `/api/mcp/oauth/jeton` | oui | Code ou renouvellement → jeton |
| `POST` | `/api/mcp/oauth/deconnecter` | **non** (admins) | « Déconnecter Claude » partout |

#### Intégration machine (`/api/integration/*`, clé d'appareil requise)

| Méthode | Route | Droit | Usage |
|---------|-------|-------|-------|
| `GET` | `/api/integration/ping` | (toute clé) | Version + nom et droits de la clé |
| `GET` | `/api/integration/notifications` | notifications | Liste compacte des notifications (boutons/action) |
| `GET` | `/api/integration/monitoring` | monitoring | Blocs de monitoring (id, nom, actif) |
| `POST` | `/api/integration/monitoring/{id}/refresh` | monitoring | Met à jour tout de suite le message d'un bloc |
| `GET` | `/api/integration/state` | integration | Capteurs : bot en ligne, envois jour/total, nb notifs, dernière alerte |
| `POST` | `/api/integration/trigger` | integration | Déclenche une notification par `id`/`slug` (origine = home_assistant) |
| `POST` | `/api/integration/proxmox/{slug}` | integration | Webhook Proxmox/PBS → déclenche la notif `slug` (parse le message en `{var:...}`) |

#### Adresses communes (kit de la Passerelle)

| Méthode | Route | Usage |
|---------|-------|-------|
| `GET` | `/sante`, `/statut` | Santé (texte `ok`) et page d'état |
| `GET` | `/api/commun/contrat`, `/version`, `/reglages`, `/nouveautes`… | API commune du panel |
| `GET`/`POST` | `/api/commun/donnees/export` · `/import` | Mes données (`botpanel-export/1`, anciens exports lus) |
| `GET` | `/commun/v1/commun.css`, `/commun/v1/commun.js`, `/commun/v1/icones.svg` | Interface commune |
| `GET` | `/manifest.webmanifest`, `/sw.js`, `/apple-touch-icon.png`, `/icone-192.png`, `/icone-512.png`, `/icone-maskable.png` | Écran d'accueil (publics) |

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
| `/parametres` | Paramètres (page commune du kit + sections de BotPanel ; `/settings` et `/reglages` y redirigent) |
| `/historique` | Historique des envois (avec origine), clics et appels refusés ; `?kind=send`, `?echecs=1` |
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

Connexion (passerelle Authentik, **obligatoire** pour entrer) : `PASSERELLE_CLE` (ou la clé de `site.json` écrit par l'agent du panel), `PASSERELLE_URL_SITE=https://botpanel.super-nono.cc`, et pour Claude `PASSERELLE_MCP_POUR`, `PASSERELLE_MCP_FICHIER`. `PASSERELLE_MCP_SECRET` est facultatif : vide, BotPanel prend `PASSERELLE_CLE` (les connexions de Claude restent valables). Facultatives : `PASSERELLE_SITE_JSON`, `PASSERELLE_DONNEES`, `PASSERELLE_HUB_URL` (adresse du hub pour le style sans agent ; vide = déduite de `PASSERELLE_URL_SITE`, soit `https://super-nono.cc`). Les machines n'ont plus de jeton dans le `.env` : clés par appareil. Voir [`.env.example`](.env.example) et [docs/CONNEXION.md](docs/CONNEXION.md).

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
en argument). Le script demande la clé de la passerelle (le secret MCP reste vide, il
est facultatif), met le `.env` à jour (copie de sauvegarde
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
    headers:
      Authorization: !secret botpanel_cle
    payload: '{"id": "{{ id }}"}'
    timeout: 10
```

Et dans `secrets.yaml` (clé d'un appareil « Home Assistant », droit notifications) :

```yaml
botpanel_cle: "Bearer bp_…"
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
| Bot | discord.py 2.7 |
| API / Web | FastAPI 0.115 + Uvicorn 0.30 |
| DB | SQLite via aiosqlite 0.20 |
| HTTP client | httpx 0.27 |
| Config | pydantic-settings 2.5 |
| Templates | Jinja2 3.1 |
| Connexion | Passerelle Authentik (`passerelle_auth.py` du kit, sans dépendance) |
| Panel | Kit de la Passerelle (Flask 3.1 monté par a2wsgi) |
| Intégration HA | Composant Home Assistant (config flow + DataUpdateCoordinator) |
| Conteneur | LXC Proxmox + systemd |

## Points d'attention

- **Boutons Discord** : les `custom_id` sont de la forme `bp:<action>:<notif_id>[:<btn_id>]` (actions : `del`, `snz`, `btn`, `preview`, `cbtn`, `mbtn`, `mref`). Un bouton avec « Tu es sûr ? » répond par une question dont le « Oui » porte `bp:oui:<message>:<bouton d'origine>` : le clic, l'Historique et le webhook gardent le message d'origine. Un formulaire porte `bp:form:<bouton d'origine>`. **Modifier une notification garde l'id de ses boutons**, même si on en retire ou si on change leur ordre (2.4.0 : id donné, sinon le bouton qui fait la même action). Pour les commandes et le monitoring, l'id porte aussi une **empreinte de l'action** : un bouton d'un ancien message fait toujours ce qu'il annonçait, ou répond qu'il n'existe plus, jamais autre chose. Le **Snooze** renvoie la notification avec les mêmes `{var:...}` que le message d'origine ; les rappels en attente sont en base (table `rappels`), repris au démarrage, et une heure passée pendant l'arrêt part au retour. « 20:00 » est l'heure de Paris. Les boutons **lien** n'ont pas de `custom_id` (Discord ouvre l'URL lui-même). Un dispatcher global (`on_interaction`) route les clics — aucun besoin de reconstruire les Views au boot.
- **Modes d'envoi** : `thread_mode` sur chaque notification — `none` (direct), `thread` (fil dans channel texte), `forum` (post dans channel forum). Les tests et previews depuis l'éditeur ignorent le mode et vont dans le channel direct ; **dans un forum** (qui n'accepte que des posts), ils vont dans le post « Tests BotPanel » (avant : erreur 500). Le `thread_id`/`post_id` est stocké en DB par `(group_name, channel_id)` ; si archivé → désarchivé, si supprimé → recréé automatiquement. En mode forum comme en mode fil, si le fil/post n'est pas en DB, le bot le cherche par nom dans les fils/posts **actifs puis archivés** (300 derniers) avant d'en créer un nouveau. Un forum qui **exige une étiquette** reçoit la première étiquette disponible. Une erreur d'envoi dans un post existant ne crée plus de doublon, ni deux envois au même moment dans un groupe neuf (2.4.0). Via le MCP, les messages rapides (`send_quick_message`) peuvent aussi viser un fil ou un post forum, et `thread_id` permet de poster dans un fil existant.
- **Token HA** : créer un token avec uniquement les permissions nécessaires (lecture états + appel services).
- **Sync slash** : les commandes sont poussées sur la **guild** (pas en global) → propagation immédiate. Les noms `ha`, `clear` et `demande` sont réservés.
- **Monitoring** : chaque bloc garde l'ID du message épinglé en DB. Si le message a été supprimé côté Discord, il est recréé au cycle suivant. Intervalle minimum : 30 secondes.
- **Home Assistant** : un seul client HTTP partagé. Les valeurs `{state:...}` d'un message sont lues **en même temps** ; la liste des entités (autocomplétion du site et de `/ha`) est gardée 30 s, celle des services 5 min, le test « HA joignable » 10 s.
- **Base SQLite** : mode **WAL** et attente de 10 s si la base est occupée (monitoring, API et kit écrivent en même temps sans « database is locked »).
- **`/api/notify`, `/api/integration/trigger` et `/api/integration/proxmox/<slug>`** : 404 si la notification n'existe pas, **502** si elle existe mais que l'envoi a raté (raison dans l'Historique).
- **Nouvel essai** : un envoi est retenté 2 fois (après 1 s puis 3 s) seulement quand rien n'a pu partir (Discord répond 503, ou la connexion échoue) : jamais de message en double.
- **Démarrage sans Internet** : le bot réessaie de se connecter à Discord (5 s, 15 s, 30 s, puis toutes les minutes) ; le site, lui, marche tout de suite. Un token refusé reste une erreur définitive.
- **Journal du serveur** : les 500 derniers avertissements et erreurs sont gardés en base (table `journal_serveur`), donc encore là après un redémarrage ; Claude les lit avec `list_errors`.
- **Mise à jour** : par l'agent de la Passerelle (Paramètres → Mise à jour), qui lit `passerelle.json` (commande `installer`, adresse `sante`).

## Premier lancement — assistant de configuration

Au tout premier démarrage, si le fichier `.env` est absent ou incomplet, BotPanel démarre en **mode configuration** : ouvre `http://IP:8080` et un **assistant** te demande toutes les informations (token Discord, IDs de serveur/channels, URL + token Home Assistant). Tu remplis, tu cliques **Enregistrer et démarrer** : le `.env` est écrit automatiquement et le service redémarre tout seul. **Aucune édition de fichier en SSH n'est nécessaire.**

Les appels machine (`/api/notify`, etc.) ne sont pas bloqués par ce mode (ils demandent toujours leur clé).

## Sauvegarde & migration (export / import)

Depuis **Paramètres → Mes données** (section commune du kit) :
- **Exporter** : un fichier JSON au format `botpanel-export/1` (notifications, commandes, monitoring, couleurs, channels, réglages, appareils connectés par empreinte).
- **Importer** : remplace la configuration (historique et états Discord non touchés), puis met Discord à jour sans redémarrage (monitoring et commandes). Le fichier de cette même instance ne crée pas de second message de monitoring ; le secret des boutons webhook reste s'il n'est pas dans le fichier. Les **anciens fichiers d'export** de BotPanel sont encore acceptés.

## Sécurité et accès

### Connexion par la passerelle Authentik (décembre 2026)

BotPanel est publié derrière la **passerelle Authentik** de super-nono.cc (voir [docs/CONNEXION.md](docs/CONNEXION.md)) :

- **Plus de page de connexion, de mot de passe ni de Cloudflare Access** dans BotPanel : Authentik connecte la personne avant qu'elle n'arrive.
- **Identité** lue **uniquement** par `passerelle_auth.py` du kit (`app/passerelle_kit/`, copié tel quel, via `app/passerelle.py`) : les en-têtes `X-Authentik-*` ne valent que si `X-Passerelle-Cle` est une clé acceptée (`cles_acceptees()` : celle de `site.json` écrit par l'agent, sinon `PASSERELLE_CLE`). De faux en-têtes sans la clé sont refusés (401).
- **Comptes** : un compte par **e-mail** (minuscules) dans la table `comptes`, créé à la première visite. **Rôle tiré des groupes Authentik** : « authentik Admins » → `admin`, sinon `membre`. BotPanel est **réservé aux admins** ; un membre voit « Réservé aux administrateurs ». Qui peut **entrer** se règle dans le hub (« Réservé à certains groupes »).
- L'ancienne table `admin_auth` (mot de passe hashé PBKDF2, sans e-mail) est **supprimée** au démarrage (`DROP TABLE IF EXISTS`).
- **Chemins machine** (sans personne connectée) : `/api/notify` et `/api/integration/*` demandent **toujours une clé d'appareil** avec le bon droit (voir [Clés par appareil](#clés-par-appareil)) ; `/api/mcp` demande le jeton OAuth de Claude. Le guichet OAuth du MCP et les fichiers de l'écran d'accueil sont servis par le kit.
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

**Étape 1 — créer la clé** : dans BotPanel → **Paramètres → Intégrations → Appareils connectés → Ajouter un appareil** « Home Assistant », droits **notifications** et **integration** → copier la clé (montrée une seule fois).

**Étape 2 — installer le composant dans Home Assistant** — deux méthodes :

- **Via HACS (recommandé, juste un lien)** : HACS → menu ⋮ → **Dépôts personnalisés** → coller l'URL du dépôt (`https://github.com/SuperNon0/botpanel`), catégorie **Intégration** → **Ajouter** → installer **BotPanel** → **redémarrer Home Assistant**.
- **Manuellement** : copier le dossier puis redémarrer HA :
  ```bash
  cp -r custom_components/botpanel /config/custom_components/
  ```

**Étape 3 — ajouter l'intégration** : Home Assistant → **Paramètres → Appareils et services → « + Ajouter une intégration »** → chercher **BotPanel** → saisir :
- **URL de BotPanel** : `http://IP_LXC:8080`
- **Clé de l'appareil** : celle copiée à l'étape 1 (vérifiée sur `/api/integration/ping` avant d'être enregistrée)

**Étape 4 — vérifier** : un appareil **BotPanel** apparaît (un **bouton par notification** + les **capteurs**, dont « Clé BotPanel » en diagnostic). Côté BotPanel, la clé « Home Assistant » affiche « Utilisée il y a … ».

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

**Sécurité machine** : le composant (1.3.0) envoie sa clé dans `Authorization: Bearer` **et** `X-API-Key`. Clé refusée (401) → Home Assistant propose **« Reconfigurer »** et ne redemande que la clé ; clé sans le droit (403) → message clair avec le droit manquant ; trop d'appels (429) → nouvel essai au cycle suivant, sans erreur rouge. Le menu de l'intégration propose aussi « Reconfigurer » pour changer l'adresse.

## Intégration Proxmox VE / Proxmox Backup Server

Proxmox VE et PBS envoient leurs notifications (backups, sync, vérif…) **directement** à BotPanel via leur système natif de **webhook** — aucun script, tout se configure dans l'interface Proxmox (*Datacenter → Notifications*).

- **Endpoint** : `POST /api/integration/proxmox/<slug>` (clé d'un appareil « Proxmox », droit **integration**). Le `<slug>` choisit la notification BotPanel à déclencher.
- **Corps du webhook** (format 3 lignes, robuste — pas de JSON à échapper) :
  ```
  {{ severity }}
  {{ title }}
  {{ message }}
  ```
- BotPanel **parse** le message et expose des variables à placer où tu veux dans la notif : `{var:statut}`, `{var:vmid}`, `{var:nom}`, `{var:duree}`, `{var:taille}`, `{var:datastore}`, `{var:message}`… La **couleur passe en rouge automatiquement** sur erreur.
- **PBS (sync)** : variables dédiées `{var:job_id}`, `{var:datastore}` (source), `{var:remote}`, `{var:remote_store}` (destination). Note : une **sync PBS** n'envoie ni durée ni taille dans sa notif (contrairement aux backups PVE) → `{var:duree}` / `{var:taille}` restent vides pour une sync.
- Dans l'éditeur de notification, le bouton **« 🖥️ Proxmox »** affiche la palette de variables (sous le **message** *et* dans la section **Champs**) **et** un **« ? »** avec la config exacte à coller (URL + en-tête + corps, boutons *Copier*). On clique dans un champ puis sur une variable pour l'insérer. Avant le premier vrai backup, l'aperçu et **Tester** utilisent des valeurs d'exemple ; ensuite, celles du dernier envoi.
- Côté Proxmox : ajouter une cible **Webhook** + un **Matcher** (ex. type `vzdump` pour les backups, `sync` pour l'envoi vers OVH). Historique BotPanel tagué **« Proxmox »**.
- **Backup multi-VM → tableau récap** : quand un job sauvegarde plusieurs VMs/CT, la variable **`{var:resume}`** fournit un **tableau compact, une ligne courte par VM** (`✅ 108 · Cine · 33s · 1.021 GiB`), dans **une seule notification** (jamais de pavé de logs). La couleur passe en **rouge** si **au moins une** VM a échoué. Les variables `{var:vmid}`, `{var:nom}`, etc. restent dispo (elles prennent la 1ʳᵉ VM) ; pour tout lister, utilise `{var:resume}`.
- Robustesse : les embeds sont **bornés aux limites Discord** (description 4096, champ 1024, total 6000, 25 champs max) — un log très long ne fait plus échouer l'envoi (le texte est tronqué avec …).

### Configurer Proxmox (interface native, aucun script)
1. **Datacenter → Notifications → Notification Targets → Add → Webhook** :
   - **URL** : `http://IP_LXC:8080/api/integration/proxmox/<slug>` (le slug de ta notif BotPanel)
   - **Header** : `Authorization: Bearer <clé de l'appareil Proxmox>` (ou `X-API-Key: <clé>`)
   - **Body** : le format 3 lignes ci-dessus
2. **Add Matcher** pour router les événements voulus vers cette cible (ex. backups `vzdump`, sync `sync`).
3. Sur tes **jobs de backup**, mettre le **« Notification Mode » = notification system**.

> 💡 Le bouton **« 🖥️ Proxmox »** de l'éditeur affiche cette config **pré-remplie avec ton slug** (boutons *Copier*) ; la clé se crée dans Appareils connectés.

## Évolutions futures

Voir [docs/V2-ROADMAP.md](docs/V2-ROADMAP.md).

> Note : les routes machine (`/api/notify`, `/api/integration/*`, `/api/mcp`) restent accessibles sans personne connectée, chacune protégée par sa clé d'appareil ou le jeton de Claude (voir « Sécurité et accès »).

## Livrables

- Code source versionné
- Script de déploiement LXC (`deploy/install_lxc.sh`) + passage à la passerelle (`deploy/passerelle.sh`) ; mise à jour par l'agent de la Passerelle (`passerelle.json`)
- Unit systemd (`deploy/botpanel.service`)
- Snippet HA prêt à coller (`deploy/homeassistant_rest_command.yaml`)
- **Composant Home Assistant** (`custom_components/botpanel/`, compatible HACS) + guide
- `.env.example` documenté

---

Dev : Noë FOUGERAY — botpanel.super-nono.cc
