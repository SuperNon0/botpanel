"""Schemas Pydantic representant les entites stockees en base."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ==========================================================
#  Notifications
# ==========================================================
# Type d'action d'un bouton :
#   ha      -> appelle un service Home Assistant (ha_service / ha_entity_id / ha_data_json)
#   link    -> bouton lien Discord natif : ouvre `url` (aucun appel cote BotPanel)
#   webhook -> au clic, BotPanel fait un POST JSON signe vers `url`
#              (ha_data_json = donnees JSON en plus, envoyees dans "data")
ButtonAction = Literal["ha", "link", "webhook"]


class _ButtonActionMixin(BaseModel):
    """Champs et validation communs a tous les boutons d'action."""

    label: str = Field(..., max_length=80)
    style: Literal["primary", "secondary", "success", "danger"] = "primary"
    emoji: Optional[str] = None
    action: ButtonAction = "ha"
    url: Optional[str] = Field(default=None, max_length=2000)
    ha_service: Optional[str] = Field(default=None, description="Ex: light.turn_on")
    ha_entity_id: Optional[str] = None
    ha_data_json: Optional[str] = None
    # Au clic, demander « Tu es sur ? » avant d'agir (sans objet pour un lien).
    confirm: bool = False

    @model_validator(mode="after")
    def _check_action(self):
        if self.action == "ha":
            if not (self.ha_service or "").strip():
                raise ValueError("ha_service est requis pour un bouton Home Assistant")
        else:
            url = (self.url or "").strip()
            if not url:
                raise ValueError("url est requise pour un bouton lien ou webhook")
            # Une URL entierement dynamique ({var:lien}) est verifiee a l'envoi.
            if not url.startswith("{") and not url.lower().startswith(("http://", "https://")):
                raise ValueError("url doit commencer par http:// ou https://")
            self.url = url
        if self.action == "link":   # Discord ouvre l'adresse lui-meme
            self.confirm = False
        return self


class NotificationButton(_ButtonActionMixin):
    id: Optional[int] = None
    position: int = 0


class NotificationField(BaseModel):
    """Champ d'embed (apparait en grille dans Discord).

    `value_template` peut contenir des placeholders qui seront resolus
    au moment de l'envoi via les etats Home Assistant :
        {state:sensor.xxx}              -> etat brut
        {state:sensor.xxx|--}           -> avec fallback si indisponible
        {attr:sensor.xxx:friendly_name} -> attribut precis
        {unit:sensor.xxx}               -> unit_of_measurement
    """

    id: Optional[int] = None
    position: int = 0
    name: str = Field(..., max_length=256)
    value_template: str = Field(..., max_length=1024)
    inline: bool = True


# Comment le message arrive :
#   discret   -> sans son ni alerte sur le telephone (message « silencieux » de Discord)
#   normal    -> selon les reglages Discord du salon
#   important -> la personne est mentionnee (le champ `mention`, sinon le
#                proprietaire du serveur) : ca sonne meme si le salon est en sourdine
Importance = Literal["discret", "normal", "important"]


# Limites de Discord pour un message « enrichi » (Components V2).
ELEMENTS_ENRICHI_MAX, TEXTE_ENRICHI_MAX = 40, 4000


class Block(BaseModel):
    """Un morceau d'un message « enrichi », dans l'ordre d'affichage.

    main      : le titre et le message (avec la petite image a droite)
    fields    : les champs
    buttons   : la rangee de boutons (ceux qui ne sont pas places a cote d'un texte)
    text      : un texte de plus, avec a sa droite une petite image ou un bouton
    images    : 1 a 10 images en mosaique
    separator : un espace, avec ou sans trait
    """

    type: Literal["main", "fields", "buttons", "text", "images", "separator"]
    text: str = Field(default="", max_length=TEXTE_ENRICHI_MAX)
    image: Optional[str] = None
    button: Optional[int] = None     # position du bouton d'action, dans `buttons`
    urls: list[str] = Field(default_factory=list, max_length=10)
    line: bool = True
    large: bool = False


class NotificationIn(BaseModel):
    """Payload de creation/modification d'une notification."""

    slug: str = Field(..., pattern=r"^[a-z0-9_]+$", max_length=64)
    channel_id: str
    title: str = Field(..., max_length=256)
    message: str = Field(..., max_length=4000)
    color: int = 0xFFFF00
    icon_url: Optional[str] = None
    image_url: Optional[str] = None
    footer: Optional[str] = None
    show_timestamp: bool = False
    delete_button: bool = False
    snooze_button: bool = False
    snooze_minutes: int = 15
    # group_name : nom du fil (thread) ou du post (forum) cote Discord
    group_name: Optional[str] = Field(default=None, max_length=100)   # nom du fil / post Discord
    # list_group : rangement sur la liste du site (independant de Discord)
    list_group: Optional[str] = Field(default=None, max_length=64)
    thread_mode: Literal["none", "thread", "forum"] = "none"
    mention: Optional[str] = Field(default=None, max_length=128)
    importance: Importance = "normal"
    buttons: list[NotificationButton] = Field(default_factory=list)
    fields: list[NotificationField] = Field(default_factory=list)
    # None : message classique (encadre). Sinon message enrichi, dans cet ordre.
    blocks: Optional[list[Block]] = None

    @model_validator(mode="after")
    def _blocs_complets(self) -> "NotificationIn":
        """Un message enrichi montre toujours tout : le titre et le message, et les
        champs et boutons s'il y en a, meme si on a oublie leur place."""
        if self.blocks is None:
            return self
        blocs: list[Block] = []
        uniques, places = set(), set()
        for b in self.blocks:
            if b.type in ("main", "fields", "buttons"):
                if b.type in uniques:
                    continue
                uniques.add(b.type)
            if b.button is not None:
                if b.type != "text" or b.image or b.button in places or not 0 <= b.button < len(self.buttons):
                    b = b.model_copy(update={"button": None})
                else:
                    places.add(b.button)
            blocs.append(b)
        if "main" not in uniques:
            blocs.insert(0, Block(type="main"))
        rangee = len(self.buttons) - len(places) + self.snooze_button + self.delete_button
        fin = next((i for i, b in enumerate(blocs) if b.type == "buttons"), len(blocs))
        if self.fields and "fields" not in uniques:
            blocs.insert(fin, Block(type="fields"))
        if rangee and "buttons" not in uniques:
            blocs.append(Block(type="buttons"))
        self.blocks = blocs
        # Cadre, mention et pied comptent toujours, pour qu'un changement
        # d'importance ne fasse pas depasser la limite apres coup.
        n = 3 + sum({"text": 3 if b.image or b.button is not None else 1,
                     "main": 3 if self.icon_url else 1,
                     "buttons": rangee + (rangee + 4) // 5}.get(b.type, 1) for b in blocs)
        n += bool(self.image_url) and not any(b.type == "images" for b in blocs)
        if n > ELEMENTS_ENRICHI_MAX:
            raise ValueError(f"message trop chargé pour Discord : {n} éléments, {ELEMENTS_ENRICHI_MAX} au plus. "
                             "Retire des blocs ou des boutons")
        return self

    @field_validator("snooze_minutes")
    @classmethod
    def _snooze_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("snooze_minutes doit etre >= 1")
        return v


class Notification(NotificationIn):
    id: int


class NotificationStats(BaseModel):
    """La vie d'une notification (envois d'essai non comptes). Dates en UTC."""

    envois: int = 0
    echecs: int = 0
    clics: int = 0
    dernier_envoi: Optional[str] = None
    dernier_echec: Optional[str] = None
    dernier_clic: Optional[str] = None
    # Rien n'est parti depuis 3 mois (et elle existe depuis plus longtemps que ca).
    endormie: bool = False


# ==========================================================
#  Boutons d'action HA generiques (commandes + monitoring)
# ==========================================================
class HaButton(_ButtonActionMixin):
    """Bouton d'action Discord (Home Assistant, lien ou webhook).

    Meme forme que les boutons de notification, mais stocke en JSON
    (commandes : colonne `buttons_json`, monitoring : `config_json.buttons`).
    """


# ==========================================================
#  Commandes slash
# ==========================================================
# "message" = pas d'action HA, la commande repond juste (ex: /temperature
# qui affiche {state:sensor.temp_salon}).
# "webhook" = POST JSON signe vers `url` (meme appel que les boutons webhook,
# event "slash_command") ; ha_data_json = donnees envoyees dans "data".
ActionType = Literal["service", "script", "scene", "notification", "message", "webhook"]


class SlashCommandIn(BaseModel):
    name: str = Field(..., pattern=r"^[a-z0-9_-]{1,32}$")
    description: str = Field(..., max_length=100)
    action_type: ActionType
    ha_service: Optional[str] = None
    ha_entity_id: Optional[str] = None
    ha_data_json: Optional[str] = None
    notification_slug: Optional[str] = None
    # Reponse : texte avec placeholders HA ({state:...}, Jinja) resolus a l'envoi.
    response_message: str = Field("OK", max_length=4000)
    response_ephemeral: bool = True          # visible seulement par l'auteur
    response_embed: bool = False             # reponse en embed (titre/couleur/image)
    response_title: Optional[str] = Field(default=None, max_length=256)
    response_color: int = Field(0xE8C547, ge=0, le=0xFFFFFF)
    response_image_url: Optional[str] = None
    buttons: list[HaButton] = Field(default_factory=list, max_length=20)
    # list_group : rangement sur la liste du site
    list_group: Optional[str] = Field(default=None, max_length=64)
    # action "webhook" : adresse appelee ({var:...} acceptes)
    url: Optional[str] = Field(default=None, max_length=2000)
    enabled: bool = True

    @model_validator(mode="after")
    def _check_webhook(self):
        if self.action_type == "webhook":
            url = (self.url or "").strip()
            if not url:
                raise ValueError("url est requise pour une commande webhook")
            if not url.startswith("{") and not url.lower().startswith(("http://", "https://")):
                raise ValueError("url doit commencer par http:// ou https://")
            self.url = url
            if self.ha_data_json:
                import json as _json
                try:
                    _json.loads(self.ha_data_json)
                except ValueError as exc:
                    raise ValueError("les donnees du webhook doivent etre du JSON") from exc
        return self


class SlashCommand(SlashCommandIn):
    id: int


# ==========================================================
#  Monitoring
# ==========================================================
class MonitoringBlockIn(BaseModel):
    """Payload de creation/modification d'un bloc de monitoring.

    `config_json` est un JSON serialise. Structure libre, mais le bot lit :
        {
          "description": "Texte sous le titre ({state:...} / Jinja acceptes)",
          "thumbnail_url": "https://...",   # petite image (placeholders acceptes)
          "image_url": "https://...",       # grande image
          "show_timestamp": true,           # date de mise a jour dans le footer
          "refresh_button": true,           # bouton "Actualiser" sous le message
          "buttons": [ {label, style, emoji, ha_service, ha_entity_id, ha_data_json} ],
          "fields": [
            {
              "label": "Temperature",       # placeholders acceptes
              "icon": "\U0001f321️",
              "entity_id": "sensor.temp_salon",
              "attribute": null,           # ou "humidity" pour lire un attribut
              "suffix": "°C",              # vide = unite HA automatique
              "decimals": 1,               # arrondi optionnel des nombres
              "value_template": "",        # si rempli : remplace entity_id
              "inline": true
            }
          ]
        }
    """

    name: str = Field("Bloc", max_length=128)
    icon: Optional[str] = None
    color: int = 0x49A0DF  # bleu par defaut
    enabled: bool = False
    channel_id: Optional[str] = None
    interval_seconds: int = Field(300, ge=30)
    footer: Optional[str] = None
    config_json: str = "{}"
    # list_group : rangement sur la liste du site
    list_group: Optional[str] = Field(default=None, max_length=64)


class MonitoringBlock(MonitoringBlockIn):
    id: int
    message_id: Optional[str] = None
    message_channel_id: Optional[str] = None    # salon ou se trouve ce message


# ==========================================================
#  Settings (presets globaux)
# ==========================================================
class ColorPreset(BaseModel):
    name: str = Field(..., max_length=64)
    color: int = Field(..., ge=0, le=0xFFFFFF)


class ChannelPreset(BaseModel):
    name: str = Field(..., max_length=64)
    channel_id: str = Field(..., max_length=32)


# ==========================================================
#  Threads Discord
# ==========================================================
class NotificationThread(BaseModel):
    id: int
    group_name: str
    channel_id: str
    thread_id: str
    created_at: str


# ==========================================================
#  Historique
# ==========================================================
class NotificationLog(BaseModel):
    id: int
    notification_id: Optional[int] = None
    notification_slug: Optional[str] = None
    channel_id: Optional[str] = None
    message_id: Optional[str] = None
    kind: str
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    button_label: Optional[str] = None
    detail: Optional[str] = None
    source: Optional[str] = None
    success: bool = True
    created_at: str
