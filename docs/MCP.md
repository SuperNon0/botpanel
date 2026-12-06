# Serveur MCP BotPanel — piloter BotPanel depuis Claude

BotPanel expose un **serveur MCP** (Model Context Protocol) intégré. Une fois
connecté à Claude (claude.ai, app Claude ou Claude Desktop), **Claude peut agir
sur BotPanel** : gérer les notifications, les commandes slash, les blocs de
monitoring et les couleurs préconfigurées, envoyer un message ponctuel sur Discord, lire l'état, l'historique et
les erreurs.

> Exemple : « Claude, crée une notif qui prévient quand la porte du garage
> s'ouvre » → Claude lit l'entité dans Home Assistant **et** crée la notification
> dans BotPanel, en direct.

## Se connecter (OAuth, par la passerelle Authentik)

BotPanel est **son propre guichet OAuth** (modèle `passerelle/docs/mcp-oauth.md`
du dépôt SuperNon0/site, code du kit `app/passerelle_auth.py`). Plus de clé dans
l'URL ni dans un en-tête.

### claude.ai / app Claude
1. Paramètres → **Connecteurs** → **Ajouter un connecteur personnalisé**.
2. Adresse : **`https://botpanel.super-nono.cc/api/mcp`**, **Client ID et secret vides**.
3. **Se connecter** → connexion Authentik (rien si tu l'es déjà) → **« Autoriser ? »** → Autoriser.

Claude se présente par l'adresse de sa fiche publique (`client_id=https://claude.ai/oauth/mcp-oauth-client-metadata`). BotPanel la lit lui-même : le LXC doit pouvoir **sortir en HTTPS vers claude.ai** (le pare-feu ne bloque que l'entrant). Le lecteur se présente sous le nom `BotPanel-MCP/1.0`, car claude.ai refuse le nom par défaut de Python (sinon « Application inconnue »).

Si la fiche ne peut pas être lue depuis le serveur, BotPanel prend la copie connue de la fiche de Claude (seul retour possible : `https://claude.ai/api/mcp/auth_callback`), uniquement pour cette adresse exacte.

**« Application inconnue » ?** Réglages → Claude → **Tester la connexion** : BotPanel lit la fiche de Claude et dit ce qui bloque (DNS, adresse privée, pas d'accès Internet, refus HTTP). Un succès efface aussi un ancien échec gardé 10 min en cache.

### Claude Code
```bash
claude mcp add --transport http botpanel https://botpanel.super-nono.cc/api/mcp
```
puis `/mcp` → « Authenticate ».

### Une machine (script, Home Assistant)
`Authorization: Bearer <jeton>` d'un jeton `SERVICE_JETONS` du `.env`, sur
`/api/mcp` (adresse publique ou `http://192.168.0.170:8080/api/mcp`).

### Qui peut brancher Claude
- `PASSERELLE_MCP_POUR=admins` (défaut) : le groupe « authentik Admins ».
- Le compte doit aussi être **actif** dans BotPanel (Réglages → Comptes),
  vérifié **à chaque appel**.
- Jetons : accès 1 h, renouvellement 60 jours, PKCE S256 obligatoire.

### Déconnecter Claude
Réglages → **Claude** → **Déconnecter** (`POST /api/mcp/oauth/deconnecter`,
admins) : tous les jetons déjà donnés cessent de marcher (compteur dans
`PASSERELLE_MCP_FICHIER`, par défaut `data/mcp-oauth.json`).

### L'ancienne adresse `/mcp`
L'ancienne adresse (`/mcp` ou `/mcp/<clé>` avec la clé API) répond **410** avec la
nouvelle adresse. Pour la garder **le temps de reconnecter Claude**, mets
`MCP_ANCIENNE_ADRESSE=1` dans le `.env`, puis retire-la.

### Chemins à ouvrir dans le hub
`/api/mcp$`, `/api/mcp/oauth/inscription`, `/api/mcp/oauth/jeton`,
`/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`.
**Jamais** `/api/mcp/oauth/autoriser` ni `/api/mcp/oauth/deconnecter`.

## Outils exposés
| Outil | Rôle |
|-------|------|
| `list_notifications` | Liste les notifications (slug, titre, groupe) |
| `send_notification` | Déclenche une notif existante (par slug, + variables) |
| `create_notification` | Crée une nouvelle notification (titre, message, **destination** salon / fil / post forum, mention, couleur, champs, **images**, **boutons d'action** HA / lien / webhook, boutons Supprimer/Snooze, horodatage) |
| `update_notification` | Modifie une notification existante (par slug) — seuls les champs fournis changent (destination comprise) ; peut la renommer |
| `delete_notification` | Supprime définitivement une notification (par slug) |
| `send_quick_message` | Envoie un message ponctuel (sans sauvegarder) dans un salon, un **fil** ou un **post forum**, nouveau ou existant ; champs, mention, boutons **lien** |
| `get_state` | État : bot en ligne, envois du jour / total, dernière alerte |
| `list_history` | Historique (envois, commandes, monitoring, clics), filtrable par type |
| `list_errors` | Erreurs récentes : échecs de l'historique + avertissements/erreurs du serveur depuis le dernier redémarrage |
| `list_commands` | Liste les commandes slash (nom, action, état) |
| `get_command` | Détail complet d'une commande (par nom) |
| `create_command` | Crée une commande slash (action HA, script, scène, notification ou simple réponse ; réponse en encadré, boutons HA / lien / webhook) — synchronisée sur Discord |
| `update_command` | Modifie une commande (par nom) — seuls les champs fournis changent ; peut la renommer |
| `delete_command` | Supprime définitivement une commande |
| `run_command` | Exécute une commande comme sur Discord et renvoie sa réponse (tracé dans l'historique, source `mcp`) |
| `list_monitoring` | Liste les blocs de monitoring (id, nom, actif, salon, fréquence) |
| `get_monitoring` | Détail d'un bloc (par id) + rendu actuel avec les vraies valeurs HA |
| `create_monitoring` | Crée un bloc (champs HA, description, images, boutons HA / lien / webhook, bouton Actualiser) — inactif sauf `enabled=true` |
| `update_monitoring` | Modifie un bloc (par id) — seuls les champs fournis changent ; `enabled=true` l'active |
| `delete_monitoring` | Supprime définitivement un bloc |
| `send_monitoring` | Envoie / met à jour tout de suite le message Discord d'un bloc actif |
| `list_colors` | Liste les couleurs préconfigurées (nom + hex) |
| `set_color` | Crée une couleur préconfigurée, ou la modifie si le nom existe (peut la renommer) |
| `delete_color` | Supprime une couleur préconfigurée |
| `get_notification` | Détail complet d'une notification (par slug) |
| `duplicate_notification` | Duplique une notification (slug `new_slug`, sinon `<slug>_copy`) |
| `preview_notification` | Aperçu d'une notification avec les vraies valeurs HA, **sans l'envoyer** |
| `duplicate_command` | Duplique une commande (copie `<nom>-copie`, créée désactivée) |
| `duplicate_monitoring` | Duplique un bloc (copie créée inactive) |
| `list_channels` | Liste les salons Discord (texte, `kind=forum`, ou `kind=thread` pour les fils / posts actifs) avec leur id |
| `list_forum_posts` | Liste les posts actifs d'un salon forum |
| `list_favorite_channels` / `set_favorite_channel` / `delete_favorite_channel` | Gère les salons favoris |
| `list_threads` / `delete_thread` | Liste les fils Discord des groupes / en oublie un (le prochain envoi recrée un fil) |
| `get_stats` | Statistiques du tableau de bord (jour, semaine, 7 derniers jours) |
| `purge_history` | Supprime l'historique de plus de N jours — **n'agit QUE si `confirm="OUI"`** |
| `get_system_info` | Version (commit), branche et dossier du site |
| `restart_site` | Redémarre le service — **n'agit QUE si `confirm="OUI"`** |
| `get_home_url` / `set_home_url` | Lit / change l'URL d'accueil des Paramètres |
| `check_update` | Vérifie si une mise à jour du code est disponible (git) — lecture seule |
| `update_site` | **Sauvegarde le code** puis met à jour + redémarre — **n'agit QUE si `confirm="OUI"`** |
| `rollback_site` | Revient à la dernière sauvegarde + redémarre — **n'agit QUE si `confirm="OUI"`** |

### Destination (salon, fil, forum)

`create_notification`, `update_notification` et `send_quick_message` prennent les mêmes paramètres, comme le choix « mode d'envoi » de l'éditeur :

| Paramètre | Effet |
|---|---|
| `destination` | `channel` (défaut) = dans le salon ; `thread` = dans un fil du salon texte ; `forum` = dans un post du salon forum (`channel_id` = id du forum) |
| `thread_name` | Nom du fil ou du post (requis avec `thread` / `forum`). S'il existe déjà, il est repris ; sinon il est créé |
| `thread_id` | Id d'un fil ou post **existant** (voir `list_channels kind=thread` ou `list_forum_posts`) : on poste directement dedans |
| `mention` | Texte au-dessus de l'embed pour notifier (`@everyone`, `<@&ID_ROLE>`…) |

Exemple : « envoie un message rapide dans le forum Sauvegardes, post *Proxmox* » →
`send_quick_message {channel_id: <id forum>, destination: "forum", thread_name: "Proxmox", …}`.

Un message rapide n'est pas enregistré : il n'accepte que des boutons **lien**. Pour des boutons HA ou webhook, crée une notification puis envoie-la.

### Mise à jour pilotée par Claude (sécurisée)
Claude peut mettre à jour l'instance, mais avec une **double sécurité** :
1. L'outil `update_site` **refuse d'agir** sans `confirm="OUI"` (sinon il renvoie juste un aperçu des changements, sans rien modifier).
2. Avant d'appliquer, il crée un **tag de sauvegarde** `botpanel-pre-update` sur l'état actuel → rollback possible à tout moment avec `rollback_site`.

Dans la pratique : Claude **demande toujours** ton accord, puis, sur ton feu vert, fait la sauvegarde + `git fetch` + `git reset --hard origin/<branche>` + (pip si venv) + redémarrage. Prérequis identiques au bouton « Mettre à jour » (le dossier appartient à l'utilisateur du service, et une règle sudoers pour le restart si besoin).

> Après une mise à jour qui ajoute des outils : **reconnecte le connecteur** puis
> ouvre une **nouvelle conversation** (une conversation déjà ouverte garde l'ancienne
> liste d'outils).

> Les erreurs serveur lues par `list_errors` sont gardées **en mémoire** (200
> dernières, niveau WARNING et plus) : elles repartent de zéro à chaque redémarrage.

> Volontairement **non exposés** au MCP : comptes, régénération de la clé API et
> du secret webhook, et import de sauvegarde.

## Sécurité
- `/api/mcp` est un chemin **public** dans le hub, mais BotPanel exige un jeton OAuth
  signé (`ra_…`, lié au site) ou un jeton `SERVICE_JETONS` ; sinon **401** avec
  `WWW-Authenticate: Bearer resource_metadata=…` (ce qui fait apparaître
  « Se connecter » dans Claude).
- La page « Autoriser ? » reste **derrière Authentik**.
- Transport : MCP « Streamable HTTP » (JSON-RPC), sans dépendance externe ajoutée.

## Détails techniques
- Endpoint : `POST /api/mcp` (JSON-RPC 2.0). `GET /api/mcp` → 405 (pas de flux SSE serveur).
- Implémentation : `app/api/routes/mcp_server.py` (aucune lib MCP tierce, pour ne
  pas diverger de la stack figée de BotPanel).
