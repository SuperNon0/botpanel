# Feuille de route BotPanel — à faire / idées

> Les fonctionnalités **implémentées** sont retirées d'ici et documentées dans le
> `README.md`. Ce fichier ne garde que ce qui reste à faire ou à décider.

## À faire (manuel, hors code)
- **Logo de l'intégration HA** : soumettre `brands/custom_integrations/botpanel/`
  (icon.png + @2x, déjà prêts) au dépôt officiel
  [home-assistant/brands](https://github.com/home-assistant/brands) via une PR.
  Tant que ce n'est pas mergé là-bas, HA/HACS affichent l'icône par défaut. Voir
  `brands/README.md` pour la démarche.

## À affiner
- **Parseur Proxmox** (`app/api/routes/integration.py`) : calé sur un **vrai
  backup vzdump PVE** (nom via `CT Name:`, datastore via `--storage`,
  durée/taille via le tableau *Details* / `Total …`), avec un **récap multi-VM**
  (`{var:resume}` = une ligne par VM, 1 seule notif). **PBS sync** géré (variables
  `{var:job_id}`, `{var:remote}`, `{var:remote_store}` + datastore source).
  `{var:message}`, `{var:statut}`, `{var:titre}` restent toujours garantis.

## Choisi par Noë, à faire ensuite (2026-12-24)
Choix faits parmi 34 propositions (https://claude.ai/artifact/QFH9aFSBtxcvPR1ASqs9a4,
privé) ; les sept autres sont livrées dans la 2.5.0.
- **Créer une notification plus simplement** : revoir l'éditeur pour aller plus vite
  (demande de Noë : « que tu revois l'optimisation pour créer une notification »).
- **Messages plus beaux (Components V2 de Discord)** : plusieurs images, colonnes,
  séparateurs ; textes, images et boutons dans l'ordre voulu. Demande discord.py 2.6
  ou plus. Les notifications actuelles ne changent pas. Fait en même temps que
  l'éditeur, car c'est la même page. À lever au passage : avec discord.py 2.4, un
  message discret qui ouvre un nouveau post de forum n'est pas silencieux.
- **Pas de limite des boutons par rôle** : Noë est seul sur son serveur Discord. À
  revoir si quelqu'un d'autre y entre.

## Idées plus larges (à rediscuter)
- **Passer des variables au déclenchement depuis Home Assistant** (on reste
  « par ID pur » pour l'instant).
- **Exemples de notifications prêts à cloner** (Proxmox, HA…).
- **Boutons choisis à l'envoi** (2026-11-26) : laisser un site (ex. RecipeLog)
  envoyer lui-même la liste des boutons dans l'appel `/api/notify`, sans les
  préconfigurer dans le panel. Reporté : les boutons lien/webhook avec
  `{var:...}` couvrent déjà le besoin ; la clé par appareil est désormais
  obligatoire sur `/api/notify` (2.0.0), ce qui rend la chose possible.
- **Options des commandes slash** (2026-12-10) : les commandes personnalisées
  n'ont pas d'options Discord (`/courses article:lait`). Une commande « webhook »
  n'envoie donc que `{var:user}`, `{var:user_id}`, `{var:channel_id}`,
  `{var:commande}`. À ajouter : des options déclarées dans l'éditeur, passées en
  `{var:<option>}` au site appelé.
- **Vérification des pages FastAPI par l'outil `site`** (2026-12-10) : l'action
  `verifier` du kit ouvre les pages avec le client de test de SA Flask, qui ne voit
  que les adresses du kit. À voir avec le kit de la Passerelle (kit non modifiable
  dans BotPanel).
- **Écran des comptes** (2026-12-10) : la section Comptes est retirée (personnes
  gérées dans Authentik) ; l'API `/api/auth/comptes` (suspendre / réactiver) reste,
  sans écran. À retirer ou à rebrancher sur la section commune « Comptes » du kit.
- **Autres types d'action de bouton** : « envoyer une autre notification »,
  « lancer une commande »… Le champ `action` des boutons est prévu pour ça.

## Déjà livré (voir README pour le détail)
- Intégration **Home Assistant** (composant : boutons, capteurs, action) + clé API.
- **Aperçu live** de l'éditeur avec vraies valeurs HA + sélecteur d'entités.
- **Commandes / Monitoring** au niveau des notifications (vraies valeurs, boutons HA,
  images, groupes, cloner/tester) + presets
  de couleurs créables depuis les éditeurs.
- **Source dans l'historique** (Home Assistant / Proxmox / API / Manuel / Test).
- Intégration **Proxmox / PBS** (webhook natif → notif, variables, couleur auto).
- **Aide contextuelle** (« ? » → feuille) partout, en remplacement de la page Aide.
- **Design « encre »** puis **interface commune de la Passerelle** (2.0.0 : `/commun/v1/…`, style Verre écarté).
- **Panel de la Passerelle** (2.0.0) : Mise à jour, Mes données, Claude, Apparence par le kit ; **clés par appareil** ; création de notifications par la Passerelle ; commandes slash « webhook ».
- **Connexion par la passerelle Authentik** (SSO de toute la flotte, remplace
  Cloudflare Access et le mot de passe LAN), comptes par e-mail, **MCP en OAuth**
  sur `/api/mcp` ; **PWA** ; animations.
- **Boutons d'action au choix** : Home Assistant, **lien** ou **webhook** signé.
- **Choix de Noë du 24/12** (2.5.0) : discret / normal / important, « Tu es sûr ? », alerte
  Home Assistant et monitoring, message retiré avec son bloc, vie de chaque notification,
  modification de plusieurs à la fois, posts de forum rangés.
