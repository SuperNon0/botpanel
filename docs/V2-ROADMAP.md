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

## Idées plus larges (à rediscuter)
- **Passer des variables au déclenchement depuis Home Assistant** (on reste
  « par ID pur » pour l'instant).
- **Exemples de notifications prêts à cloner** (Proxmox, HA…).
- **Boutons choisis à l'envoi** (2026-11-26) : laisser un site (ex. RecipeLog)
  envoyer lui-même la liste des boutons dans l'appel `/api/notify`, sans les
  préconfigurer dans le panel. Reporté : les boutons lien/webhook avec
  `{var:...}` couvrent déjà le besoin ; à faire avec un jeton `SERVICE_JETONS`
  obligatoire sur `/api/notify` (déjà possible avec `NOTIFY_JETON_REQUIS=1`).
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
- **Design « encre » 1.2** (clair / sombre, choix de l'accent, Réglages en liste ; style Verre écarté).
- **Connexion par la passerelle Authentik** (SSO de toute la flotte, remplace
  Cloudflare Access et le mot de passe LAN), comptes par e-mail, **MCP en OAuth**
  sur `/api/mcp` ; **PWA** ; animations.
- **Boutons d'action au choix** : Home Assistant, **lien** ou **webhook** signé.
