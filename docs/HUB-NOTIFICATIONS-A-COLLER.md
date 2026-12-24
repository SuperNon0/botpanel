# Pour le hub : préparer des notifications à coller dans BotPanel

Fichier à donner au projet de la Passerelle (SuperNon0/site) ou à Claude quand il
travaille sur le hub ou sur un site de la Passerelle. Il explique comment un site
**prépare** une notification BotPanel que Noë **colle** ensuite dans le panel.

## La règle

- Un site ou le hub **ne crée jamais** de notification dans BotPanel (décision de
  Noë, 10/12/2026 : il n'y a plus de `POST /api/integration/notifications`). Seuls
  Noë, dans BotPanel, et Claude, par le MCP sur demande de Noë, en créent.
- Le site écrit donc un **JSON au format `botpanel-notification/1`** et propose un
  bouton **« Copier pour BotPanel »**. Noë ouvre BotPanel → Notifications →
  **Coller une config**, colle le JSON, relit, puis clique **Enregistrer**.
- Pour **envoyer** la notification ensuite, le site appelle comme d'habitude
  `POST {BOTPANEL_URL}/api/notify` avec sa clé d'appareil (`docs/API.md`) :
  `{"id": "<slug>", "variables": {...}}`.

## Ce que le site doit faire

1. Pour chaque événement qu'il veut notifier (sauvegarde finie, demande d'accès,
   erreur…), écrire une configuration (exemple plus bas). Le `slug` doit être stable,
   préfixé par le site (`cine_sortie`, `hub_demande_acces`…), parce que c'est lui
   que le site appellera dans `/api/notify`.
2. Mettre les valeurs qui changent à chaque envoi en `{var:nom}` (titre du film,
   nom de la personne…). Le site les envoie dans `variables` au moment de l'envoi.
3. Afficher, dans ses Paramètres ou sur la page de la fonction, un bouton
   **« Copier pour BotPanel »** qui copie le JSON (`navigator.clipboard.writeText`),
   avec une phrase d'aide du genre « Colle-le dans BotPanel → Notifications →
   Coller une config ». Le hub peut aussi proposer une page qui liste les
   configurations de tous les sites.
4. Ne pas mettre d'id Discord en dur : donner le **nom** du salon dans `channel`.
   BotPanel le retrouve (sans `#`, emoji, accents ni casse). Si le nom est celui d'un
   forum, BotPanel passe en mode Forum ; donner alors `thread_name` (le post est
   créé s'il n'existe pas ; sans nom, il prend le titre). Si le salon n'existe pas, Noë le choisit à la main.

## Le format

Les clés sont celles de l'outil MCP `create_notification`. Seuls `title` et
`message` sont obligatoires.

| Clé | Rôle |
|-----|------|
| `format` | `"botpanel-notification/1"` (conseillé) |
| `slug` | Identifiant unique : minuscules, chiffres, `_` |
| `title`, `message` | Titre (256 car.) et texte (4000 car., markdown Discord) |
| `color` | `"#rrggbb"` |
| `channel` / `channel_id` / `thread_id` | Nom du salon, ou son id, ou un fil existant |
| `destination`, `thread_name` | `channel`, `thread` (fil du salon texte) ou `forum` ; nom du fil / post |
| `importance` | `"discret"` (arrive sans sonner), `"normal"` (défaut) ou `"important"` (mentionne Noë : à garder pour ce qui demande d'agir tout de suite) |
| `mention` | `"@everyone"`, `"@here"`, `"<@&ID_ROLE>"`, `"<@ID_USER>"` |
| `footer`, `show_timestamp`, `icon_url`, `image_url`, `list_group` | Pied, horodatage, miniature, grande image, rangement dans BotPanel |
| `fields` | `[{"name", "value", "inline"}]` |
| `delete_button`, `snooze_button`, `snooze_minutes`, `snooze_choices` | Boutons gérés par le bot ; `snooze_choices` (`["15", "60", "20:00"]`) laisse choisir quand |
| `buttons` | `[{"label", "action", "style", "emoji", "confirm", ...}]` ; `confirm: true` demande « Tu es sûr ? » au clic ; `action` = `link` (`url`), `webhook` (`url` appelée en POST signé `X-BotPanel-Signature`) ou `ha` (`ha_service`, `ha_entity_id`, `ha_data`) ; `form` = questions posées au clic, `menu` = rangé derrière « ••• » ; détail dans [CONFIG-NOTIFICATION.md](CONFIG-NOTIFICATION.md#questions-menu-et-snooze-au-choix) |
| `blocks` | Facultatif : message « enrichi », la suite des blocs dans l'ordre d'affichage (`main`, `fields`, `buttons`, `text`, `images`, `separator`) ; détail dans [CONFIG-NOTIFICATION.md](CONFIG-NOTIFICATION.md#message-enrichi-blocks). `fold: "Titre"` replie un bloc. Sans `blocks` : message classique |

Variables : `{var:nom}` (envoyée par le site), `{state:entite|repli}`,
`{attr:entite:attribut}`, `{unit:entite}` (valeurs Home Assistant).

Le détail de la lecture (blocs de code tolérés, slug déjà pris, avertissements)
est dans [CONFIG-NOTIFICATION.md](CONFIG-NOTIFICATION.md). Le texte exact à donner
à un assistant s'obtient aussi dans BotPanel : éditeur → Coller une config →
**Copier le modèle pour un autre site**.

## Exemple (hub : demande d'accès)

```json
{
  "format": "botpanel-notification/1",
  "slug": "hub_demande_acces",
  "title": "Demande d'accès",
  "message": "**{var:nom}** ({var:email}) demande l'accès à **{var:site}**.",
  "color": "#e8c547",
  "channel": "passerelle",
  "destination": "forum",
  "thread_name": "Demandes d'accès",
  "show_timestamp": true,
  "fields": [
    {"name": "Site", "value": "{var:site}", "inline": true},
    {"name": "Groupe demandé", "value": "{var:groupe}", "inline": true}
  ],
  "delete_button": true,
  "buttons": [
    {"label": "Ouvrir la demande", "action": "link", "url": "{var:lien}"}
  ]
}
```

Envoi par le hub :

```http
POST {BOTPANEL_URL}/api/notify
Authorization: Bearer bp_…
Content-Type: application/json

{"id": "hub_demande_acces", "variables": {"nom": "Alex", "email": "alex@exemple.fr",
 "site": "Ciné", "groupe": "Famille", "lien": "https://hub.super-nono.cc/demandes/42"}}
```

## Côté BotPanel

- Lecture : `app/notif_config.py` (`lire_config`), route
  `POST /api/notifications/config/lire` (ne fait que lire, rien n'est enregistré).
- Copie d'une notification existante au même format :
  `GET /api/notifications/{id}/config`.
- Si le format évolue, passer à `botpanel-notification/2` et mettre ce fichier à jour.
