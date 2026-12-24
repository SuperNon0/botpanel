# Configuration de notification à copier-coller (`botpanel-notification/1`)

But : faire écrire une notification complète par un autre site ou un assistant,
puis la coller dans BotPanel (Notifications → **Coller une config**). Tout
l'éditeur se remplit ; on relit et on clique **Enregistrer**.

## Où c'est dans BotPanel

- **Liste des notifications** → « Coller une config » : ouvre une nouvelle
  notification avec la feuille de collage.
- **Éditeur** → « Coller une config » : feuille avec
  - la zone de collage + **Remplir le formulaire** ;
  - **Copier le modèle pour un autre site** : le texte ci-dessous, à donner tel quel ;
  - en modification, **Copier la configuration de cette notification** : la
    notification au même format, pour servir d'exemple de style.

## Règles de lecture

- Le JSON peut être nu, dans un bloc ```` ```json ```` ou entouré de texte. Une
  virgule finale et les guillemets typographiques sont tolérés. Un objet
  `{"notification": {...}}` est aussi accepté.
- `channel` = nom du salon : comparé sans `#`, emoji, accents ni casse (nom exact,
  sinon un seul salon qui le contient). Si le nom est celui d'un **forum**, le mode
  passe en Forum. `channel_id` (id Discord) et `thread_id` (fil / post existant)
  restent possibles.
- Pas de slug : il est tiré du titre. Slug déjà pris : suffixe `_2`, `_3`…
  En modification d'une notification, son slug actuel est **gardé** (Home
  Assistant et les sites l'appellent déjà).
- Les clés internes de l'API sont aussi lues (`thread_mode`, `group_name`,
  `value_template`, `ha_data_json`, couleur en entier).
- `importance` = `discret`, `normal` ou `important` (`silent`, `high`, `urgent` sont
  compris) ; une valeur inconnue donne `normal`, et c'est dit. `confirm: true` sur un
  bouton pose la question « Tu es sûr ? » au clic.
- Mode forum sans `thread_name` : le post prend le titre (l'identifiant si le titre contient
  des variables).
- Bouton incomplet (ex. action `ha` sans `ha_service`) : écarté. Salon introuvable,
  titre manquant… : la feuille liste les points « à vérifier ».
- Rien n'est enregistré par le collage (`POST /api/notifications/config/lire`
  ne fait que lire).

## Message enrichi (`blocks`)

Facultatif. La suite des blocs du message, dans l'ordre d'affichage ; sans `blocks`, le
message est classique.

```json
"blocks": [
  {"type": "images", "urls": ["{var:affiche}"]},
  {"type": "main"},
  {"type": "separator"},
  {"type": "text", "text": "**Durée** {var:duree}", "button": "Voir la fiche"},
  {"type": "text", "text": "Avec {var:acteur}", "image": "{var:photo}"},
  {"type": "buttons"}
]
```

- `main` (titre et message), `fields` et `buttons` sont ajoutés s'ils manquent.
- `text` : à droite, une petite `image`, ou un `button` désigné par son texte.
- `images` : 1 à 10 adresses. `separator` : `line: false` pour un simple espace,
  `large: true` pour plus de place.
- `fold: "Titre"` sur un bloc (sauf `main`) le replie sous ce titre ; `fold_hint` = petite
  ligne dessous, `fold_open: true` = ouvert à l'arrivée. Deux blocs de suite au même titre
  partagent le même détail.
- Un bloc illisible est ignoré et listé dans les points « à vérifier ».
- Discord n'a pas de colonnes. 40 éléments et 4000 caractères au plus par message.

## Questions, menu et Snooze au choix

```json
"snooze_button": true,
"snooze_choices": ["15", "60", "20:00"],
"buttons": [
  {
    "label": "Allumer…", "action": "ha",
    "ha_service": "light.turn_on", "ha_entity_id": "{var:piece}",
    "form": [
      {"name": "piece", "label": "Quelle pièce ?", "options": [
        {"label": "Salon", "value": "light.salon", "default": true},
        {"label": "Cuisine", "value": "light.cuisine"}
      ]}
    ]
  },
  {
    "label": "Mode cinéma", "action": "ha", "ha_service": "scene.turn_on", "ha_entity_id": "scene.cinema",
    "menu": true, "menu_group": "Ambiances", "description": "Il fait {state:sensor.temp_salon} °C"
  }
]
```

- `form` : 1 à 5 questions. `type` = `choice` (défaut), `checks` (la réponse est une liste)
  ou `text`. `options` accepte aussi de simples textes. Sans `name`, il est tiré de `label`.
  Un webhook reçoit les réponses dans `vars` et dans `form`.
- `menu: true` range le bouton derrière « ••• » (8 au plus) : le message devient enrichi.
- `snooze_choices` : 2 à 10 minutes ou heures (de Paris) ; vide = durée fixe `snooze_minutes`.

## Modèle donné à l'autre site

C'est le texte copié par « Copier le modèle pour un autre site »
(`app/notif_config.py`, `MODELE`) :

````text
Écris la configuration d'une notification Discord pour BotPanel, au format JSON « botpanel-notification/1 » ci-dessous. Réponds uniquement avec le JSON (un seul objet).

Clés (seuls title et message sont obligatoires) :
- slug : identifiant unique, minuscules, chiffres et _ (c'est lui qu'on appelle pour l'envoyer).
- title (256 car. max), message (4000 car. max, markdown Discord : **gras**, *italique*, `code`).
- color : couleur hex "#rrggbb" de la barre de l'embed.
- channel : nom du salon Discord (ou channel_id si tu connais l'id).
- destination : "channel" (directement dans le salon), "thread" (dans un fil du salon texte) ou "forum" (dans un post d'un salon forum) ; thread_name = nom du fil ou du post, créé s'il n'existe pas (obligatoire pour thread ; un post sans nom prend le titre).
- importance : "discret" (arrive sans sonner), "normal" ou "important" (mentionne la personne : à garder pour ce qui demande d'agir tout de suite).
- mention : "@everyone", "@here", "<@&ID_ROLE>" ou "<@ID_USER>" (facultatif).
- footer, show_timestamp (true/false), icon_url (petite image), image_url (grande image), list_group (rangement dans BotPanel).
- fields : liste de {name, value, inline} affichés en grille.
- delete_button, snooze_button (true/false), snooze_minutes ; ou snooze_choices, 2 à 10 durées en minutes ou heures ("60", "20:00") parmi lesquelles la personne choisit.
- buttons : liste de boutons {label, action, style, emoji} ; action = "link" (url à ouvrir), "webhook" (url appelée en POST au clic) ou "ha" (ha_service, ha_entity_id, ha_data = objet) ; style = primary, secondary, success ou danger ; confirm = true demande « Tu es sûr ? » au clic, pour une action risquée (éteindre, redémarrer, ouvrir).
- form, dans un bouton (facultatif) : 1 à 5 questions posées au clic, {name, label, type, options, required} ; type = "choice" (un seul choix), "checks" (cases à cocher) ou "text" ; options = liste de textes ou de {label, value, description, default}. La réponse remplit {var:<name>} dans url, ha_entity_id et ha_data.
- menu, dans un bouton (facultatif) : true le range dans le menu « … » au bout des boutons, 8 au plus ; menu_group = titre au-dessus, description = petite ligne dessous.
- blocks (facultatif) : message « enrichi », liste de blocs dans l'ordre d'affichage : {"type": "main"} (titre et message), {"type": "fields"}, {"type": "buttons"}, {"type": "text", "text", "image" ou "button" (texte d'un bouton) affiché à droite}, {"type": "images", "urls": [1 à 10]}, {"type": "separator"}. fold = "Titre" sur un bloc le replie sous ce titre (fold_hint : petite ligne, fold_open : true pour l'ouvrir d'avance) : pour un détail long. Sans blocks : message classique.

Variables dans les textes :
- {var:nom} : valeur envoyée au moment du déclenchement (POST /api/notify avec {"id": "<slug>", "variables": {"nom": "..."}}).
- {state:entite|repli}, {attr:entite:attribut}, {unit:entite} : valeurs Home Assistant.

Exemple :
{
  "format": "botpanel-notification/1",
  "slug": "sauvegarde_terminee",
  "title": "Sauvegarde terminée",
  "message": "La sauvegarde de **{var:nom}** est finie en {var:duree}.",
  "color": "#3ba55d",
  "channel": "sauvegardes",
  "destination": "forum",
  "thread_name": "Sauvegardes nocturnes",
  "mention": "",
  "footer": "Mon site",
  "show_timestamp": true,
  "fields": [
    {
      "name": "Taille",
      "value": "{var:taille}",
      "inline": true
    },
    {
      "name": "Température NAS",
      "value": "{state:sensor.nas_temperature|--} °C",
      "inline": true
    }
  ],
  "delete_button": true,
  "snooze_button": false,
  "buttons": [
    {
      "label": "Ouvrir le site",
      "action": "link",
      "url": "https://exemple.fr/sauvegardes"
    },
    {
      "label": "Relancer",
      "action": "webhook",
      "style": "primary",
      "url": "https://exemple.fr/api/relancer"
    },
    {
      "label": "Éteindre le NAS",
      "action": "ha",
      "style": "danger",
      "confirm": true,
      "ha_service": "switch.turn_off",
      "ha_entity_id": "switch.nas"
    }
  ]
}
````
