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

Depuis la 2.0.0, le serveur MCP est le **module « Claude » du kit de la Passerelle**
(`app/passerelle_kit/`, branché par `app/kit.py`) : le kit est le guichet OAuth du
site (modèle `passerelle/docs/mcp-oauth.md` du dépôt SuperNon0/site). L'adresse ne
change pas, et les connexions déjà faites restent valables (clé OAuth tirée de
`PASSERELLE_CLE`, comme avant). Plus de clé dans l'URL ni dans un en-tête.

### claude.ai / app Claude
1. Paramètres → **Connecteurs** → **Ajouter un connecteur personnalisé**.
2. Adresse : **`https://botpanel.super-nono.cc/api/mcp`**, **Client ID et secret vides**.
3. **Se connecter** → connexion Authentik (rien si tu l'es déjà) → **« Autoriser ? »** → Autoriser.

Claude se présente par l'adresse de sa fiche publique (`client_id=https://claude.ai/oauth/mcp-oauth-client-metadata`). BotPanel la lit lui-même : le LXC doit pouvoir **sortir en HTTPS vers claude.ai** (le pare-feu ne bloque que l'entrant). Le lecteur du kit se présente sous le nom `Passerelle-MCP/1.0`, car claude.ai refuse le nom par défaut de Python (sinon « Application inconnue »).

Si la fiche ne peut pas être lue depuis le serveur, BotPanel prend la copie connue de la fiche de Claude (seul retour possible : `https://claude.ai/api/mcp/auth_callback`), uniquement pour cette adresse exacte.

**« Application inconnue » ?** Vérifie que le LXC sort bien vers claude.ai ; la copie connue de la fiche sert de filet (l'ancien bouton « Tester la connexion » est remplacé par la section commune **Paramètres → Claude** du kit).

### Claude Code
```bash
claude mcp add --transport http botpanel https://botpanel.super-nono.cc/api/mcp
```
puis `/mcp` → « Authenticate ».

### Une machine (script, Home Assistant)
Le MCP est réservé à Claude (OAuth). Une machine passe par l'API, avec sa clé
d'appareil (voir [API.md](API.md)).

### Qui peut brancher Claude
- `PASSERELLE_MCP_POUR=admins` (défaut) : le groupe « authentik Admins ».
- Le compte ne doit pas être suspendu dans la base de BotPanel (table `comptes`),
  vérifié **à chaque appel**.
- Jetons : accès 1 h, renouvellement 60 jours, PKCE S256 obligatoire.

### Déconnecter Claude
Paramètres → **Claude** → bouton rouge **Déconnecter Claude** (`POST /api/mcp/oauth/deconnecter`,
admins ou hub) : tous les jetons déjà donnés cessent de marcher (compteur dans
`PASSERELLE_MCP_FICHIER`, par défaut `data/mcp-oauth.json`).

### L'ancienne adresse `/mcp`
Retirée (404) : `MCP_ANCIENNE_ADRESSE` n'existe plus.

### Chemins à ouvrir dans le hub
`/api/mcp$`, `/api/mcp/oauth/inscription`, `/api/mcp/oauth/jeton`,
`/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`.
**Jamais** `/api/mcp/oauth/autoriser` ni `/api/mcp/oauth/deconnecter`.

## Outils exposés
| Outil | Rôle |
|-------|------|
| `list_notifications` | Liste les notifications (slug, titre, groupe, importance, nombre d'envois, d'échecs et de clics, dernier envoi) |
| `send_notification` | Déclenche une notif existante (par slug, + variables) |
| `create_notification` | Crée une nouvelle notification (titre, message, **destination** salon / fil / post forum, **importance**, mention, couleur, champs, **images**, **boutons d'action** HA / lien / webhook avec `confirm` au choix, boutons Supprimer/Snooze, horodatage, mise en page **enrichie** avec `blocks`) |
| `update_notification` | Modifie une notification existante (par slug) — seuls les champs fournis changent (destination comprise) ; peut la renommer |
| `delete_notification` | Supprime définitivement une notification (par slug) |
| `send_quick_message` | Envoie un message ponctuel (sans sauvegarder) dans un salon, un **fil** ou un **post forum**, nouveau ou existant ; champs, importance, mention, boutons **lien** |
| `get_state` | État : bot en ligne, envois du jour / total, dernière alerte |
| `list_history` | Historique (envois, commandes, monitoring, clics, appels refusés), filtrable par type. `all` laisse de côté les passages de monitoring réussis |
| `list_errors` | Erreurs récentes : échecs de l'historique (dont les appels refusés) + avertissements/erreurs du serveur, gardés d'un redémarrage à l'autre |
| `list_commands` | Liste les commandes slash (nom, action, état) |
| `get_command` | Détail complet d'une commande (par nom) |
| `create_command` | Crée une commande slash (action HA, script, scène, notification ou simple réponse ; réponse en encadré, boutons HA / lien / webhook) — synchronisée sur Discord |
| `update_command` | Modifie une commande (par nom) — seuls les champs fournis changent ; peut la renommer |
| `delete_command` | Supprime définitivement une commande |
| `run_command` | Exécute une commande comme sur Discord et renvoie sa réponse (tracé dans l'historique, source `mcp`) |
| `list_monitoring` | Liste les blocs de monitoring (id, nom, actif, salon, fréquence) |
| `get_monitoring` | Détail d'un bloc (par id) + rendu actuel avec les vraies valeurs HA |
| `create_monitoring` | Crée un bloc (champs HA, description, images, boutons HA / lien / webhook, bouton Actualiser) — inactif sauf `enabled=true` |
| `update_monitoring` | Modifie un bloc (par id) — seuls les champs fournis changent ; `enabled=true` l'active ; avec `enabled=false`, `delete_message=true` efface aussi son message Discord |
| `delete_monitoring` | Supprime définitivement un bloc, et son message Discord (sauf `delete_message=false`) |
| `send_monitoring` | Envoie / met à jour tout de suite le message Discord d'un bloc actif |
| `list_colors` | Liste les couleurs préconfigurées (nom + hex) |
| `set_color` | Crée une couleur préconfigurée, ou la modifie si le nom existe (peut la renommer) |
| `delete_color` | Supprime une couleur préconfigurée |
| `get_notification` | Détail complet d'une notification (par slug), et sa vie (envois, échecs, clics) |
| `duplicate_notification` | Duplique une notification (slug `new_slug`, sinon `<slug>_copy`) |
| `preview_notification` | Aperçu d'une notification avec les vraies valeurs HA, **sans l'envoyer** |
| `duplicate_command` | Duplique une commande (copie `<nom>-copie`, créée désactivée) |
| `duplicate_monitoring` | Duplique un bloc (copie créée inactive) |
| `list_channels` | Liste les salons Discord (texte, `kind=forum`, `kind=thread` pour les fils / posts actifs, ou `kind=category` pour les catégories et leurs salons dans l'ordre) avec leur id |
| `create_channel` | Crée un salon texte, annonces ou forum (`kind`), dans une catégorie (`category_id`) ou une nouvelle (`new_category`), placé avec `position` (`start`, `end` ou l'id du salon après lequel). Le bot doit avoir « Gérer les salons » |
| `list_forum_posts` | Liste les posts d'un salon forum, actifs puis rangés (un envoi rouvre un post rangé) |
| `list_favorite_channels` / `set_favorite_channel` / `delete_favorite_channel` | Gère les salons favoris |
| `list_threads` / `delete_thread` | Liste les fils Discord des groupes / en oublie un (le prochain envoi recrée un fil) |
| `get_stats` | Statistiques du tableau de bord (jour, semaine, 7 derniers jours) |
| `purge_history` | Supprime l'historique de plus de N jours — **n'agit QUE si `confirm="OUI"`** |
| `get_system_info` | Version (celle de `nouveautes.json`), commit, branche et dossier du site |
| `get_home_url` / `set_home_url` | Lit / change l'URL d'accueil des Paramètres |
| `list_devices` | Liste les appareils connectés (nom, droits, dernier appel, révoquée) — **jamais la clé** |
| `site` (outil commun du kit) | `etat`, `journal`, `verifier`, `comptes`, `mettre_a_jour`, `revenir` — la mise à jour passe par l'agent de la Passerelle, après ton accord |

### Destination (salon, fil, forum)

`create_notification`, `update_notification` et `send_quick_message` prennent les mêmes paramètres, comme le menu « Où » de l'éditeur :

| Paramètre | Effet |
|---|---|
| `destination` | `channel` (défaut) = dans le salon ; `thread` = dans un fil du salon texte ; `forum` = dans un post du salon forum (`channel_id` = id du forum) |
| `thread_name` | Nom du fil ou du post (requis avec `thread` / `forum`). S'il existe déjà, il est repris ; sinon il est créé |
| `thread_id` | Id d'un fil ou post **existant** (voir `list_channels kind=thread` ou `list_forum_posts`) : on poste directement dedans |
| `mention` | Texte au-dessus de l'embed pour notifier (`@everyone`, `<@&ID_ROLE>`…) |
| `importance` | `discret` = arrive sans sonner ; `normal` (défaut) ; `important` = mentionne la personne (`mention`, sinon le propriétaire du serveur) |

### Message enrichi (`blocks`)

`create_notification` et `update_notification` acceptent `blocks` : la suite des blocs du message, dans l'ordre d'affichage. Sans `blocks` le message est classique ; `blocks: []` y revient.

| Bloc | Contenu |
|---|---|
| `{type: "main"}`, `{type: "fields"}`, `{type: "buttons"}` | Titre et message, champs, rangée de boutons (ajoutés s'ils manquent) |
| `{type: "text", text, image}` ou `{type: "text", text, button}` | Un texte de plus, avec à droite une petite image, ou un des `buttons` désigné par son texte |
| `{type: "images", urls: [...]}` | 1 à 10 images en mosaïque |
| `{type: "separator", line, large}` | Un trait (ou un espace avec `line: false`), plus grand avec `large: true` |

Sur tout bloc sauf `main`, `fold: "Titre"` le replie sous ce titre (`fold_hint` = petite ligne dessous, `fold_open: true` = ouvert à l'arrivée) : pour un journal ou une longue liste.

Discord n'a pas de colonnes. 40 éléments et 4000 caractères au plus par message.

### Questions au clic, menu et Snooze au choix

| Réglage | Effet |
|---|---|
| `form` (sur un bouton HA ou webhook) | 1 à 5 questions posées au clic : `{name, label, type, options, required}`, `type` = `choice`, `checks` ou `text`. La réponse remplit `{var:<name>}` dans `ha_entity_id`, `ha_data` ou `url`. Aussi pour les commandes et le monitoring |
| `menu: true` (bouton de notification) | Rangé derrière « ••• », 8 au plus ; `menu_group` = titre au-dessus, `description` = petite ligne dessous. Le message devient enrichi |
| `snooze_choices` | 2 à 10 minutes ou heures (`["15", "60", "20:00"]`) proposées par « Me le rappeler… » ; `[]` revient à la durée fixe |

### Boutons risqués

Sur un bouton HA ou webhook, `confirm: true` pose la question « Tu es sûr ? » avant d'agir (garage, alarme, redémarrage…).

Exemple : « envoie un message rapide dans le forum Sauvegardes, post *Proxmox* » →
`send_quick_message {channel_id: <id forum>, destination: "forum", thread_name: "Proxmox", …}`.

Un message rapide n'est pas enregistré : il n'accepte que des boutons **lien**. Pour des boutons HA ou webhook, crée une notification puis envoie-la.

### Mise à jour pilotée par Claude
Les anciens outils `check_update`, `update_site`, `rollback_site` et `restart_site`
sont retirés : la mise à jour passe par l'outil commun `site` du kit
(`mettre_a_jour`, `revenir`), fait par l'agent de la Passerelle avec une sauvegarde
avant et un retour tout seul si le site ne redémarre pas. Claude demande toujours
ton accord.

Dans Paramètres → Claude, les outils sont rangés en **Lire / Modifier / Supprimer**.
Les outils de BotPanel gardent leurs noms et leurs paramètres ; une suppression
demande toujours `confirm="OUI"`.

> Après une mise à jour qui ajoute des outils : **reconnecte le connecteur** puis
> ouvre une **nouvelle conversation** (une conversation déjà ouverte garde l'ancienne
> liste d'outils).

> Les erreurs serveur lues par `list_errors` sont gardées **en base** (500 dernières,
> niveau WARNING et plus, les répétitions regroupées avec « × N ») : elles sont encore là
> après un redémarrage.

> Commandes slash : `create_command` / `update_command` acceptent `action_type="webhook"`
> avec `url` et `webhook_data` (variables `{var:user}`, `{var:user_id}`,
> `{var:channel_id}`, `{var:commande}`).
>
> Volontairement **non exposés** au MCP : créer, régénérer ou révoquer une clé
> d'appareil (une clé ne doit jamais passer par une conversation), régénération du
> secret webhook, et import de sauvegarde.

## Sécurité
- `/api/mcp` est un chemin **public** dans le hub, mais BotPanel exige un jeton OAuth
  signé (`ra_…`, lié au site) ; sinon **401** avec
  `WWW-Authenticate: Bearer resource_metadata=…` (ce qui fait apparaître
  « Se connecter » dans Claude).
- La page « Autoriser ? » reste **derrière Authentik**.
- Transport : MCP « Streamable HTTP » (JSON-RPC), sans dépendance externe ajoutée.

## Détails techniques
- Endpoint : `POST /api/mcp` (JSON-RPC 2.0). `GET /api/mcp` → 405 (pas de flux SSE serveur).
- Implémentation : les outils sont dans `app/mcp_outils.py` (schémas `TOOLS` et
  `HANDLERS`), déclarés au kit par `app/kit.py` (`kit.outil`, genre et titre en
  français) ; le protocole et OAuth sont ceux du kit. Aucune lib MCP tierce.
