"""Boutons d'action partages (notifications, commandes slash, monitoring).

Trois types d'action (`action`) : `ha` (service Home Assistant), `link` (bouton
lien Discord natif) et `webhook` (POST vers une URL, voir `webhooks.py`).

Les notifications ont leurs boutons en table (avec un id) ; les commandes et
les blocs de monitoring les stockent en JSON et les identifient par leur
position ET l'empreinte de leur action (`empreinte_action`), pour qu'un ancien
message n'execute jamais l'action d'un autre bouton. Ce module regroupe :
  - l'appel du service HA d'un bouton (`call_ha_button`) ;
  - la construction d'une View Discord persistante (`build_ha_buttons_view`).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import Callable, Iterable

import discord
from discord import ui
from discord.ui import Button, View

from app.bot.webhooks import resolve_in
from app.db.models import HaButton
from app.ha import ha_client
from app.ha.client import HomeAssistantError

logger = logging.getLogger(__name__)


DISCORD_STYLES: dict[str, discord.ButtonStyle] = {
    "primary": discord.ButtonStyle.primary,
    "secondary": discord.ButtonStyle.secondary,
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
}


async def call_ha_service(
    service: str | None, entity_id: str | None = None, data_json: str | None = None,
    variables: dict | None = None,
) -> None:
    """Appelle `domaine.action` avec entity_id + data JSON optionnels.

    `variables` : valeurs des {var:...} de l'entite et des donnees (celles de l'envoi
    et les reponses au formulaire). Le service, lui, est toujours celui qui est ecrit.
    Leve HomeAssistantError si le service est invalide ou si HA refuse.
    """
    if not service or "." not in service:
        raise HomeAssistantError(f"Service HA invalide : {service}")
    domain, srv = service.split(".", 1)

    data: dict = {}
    if data_json:
        try:
            parsed = json.loads(data_json)
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            logger.warning("ha_data_json invalide ignore : %r", data_json)
    data = resolve_in(data, variables or {})
    if entity_id:
        data["entity_id"] = resolve_in(entity_id, variables or {})
        if not data["entity_id"]:       # rien de choisi : ne pas viser toute la maison
            raise HomeAssistantError(f"aucune entité à la place de {entity_id}")

    await ha_client.call_service(domain, srv, data)


async def call_ha_button(button: HaButton, variables: dict | None = None) -> None:
    await call_ha_service(button.ha_service, button.ha_entity_id, button.ha_data_json, variables)


def _valid_link(url: str | None) -> bool:
    return bool(url) and url.lower().startswith(("http://", "https://"))


async def resolve_link_url(button: HaButton, variables: dict | None = None) -> str | None:
    """URL finale d'un bouton lien ({var:...}, {state:...} et Jinja HA resolus).

    Renvoie None si l'URL obtenue n'est pas un lien http(s) valide : le bouton
    est alors simplement omis (Discord refuserait tout le message sinon).
    """
    if button.action != "link":
        return None
    from app.bot.notifications import _resolve_template  # import tardif (cycle)

    url = (await _resolve_template(button.url or "", variables)).strip()
    if not _valid_link(url):
        logger.warning("Bouton lien « %s » ignore : URL invalide %r", button.label, url)
        return None
    return url[:512]  # limite Discord


def empreinte_action(button: HaButton) -> str:
    """Empreinte courte de CE QUE FAIT le bouton (pas de son libelle ni de sa couleur)."""
    morceaux = (button.action, button.ha_service, button.ha_entity_id, button.ha_data_json, button.url)
    return hashlib.sha256("\x1f".join(m or "" for m in morceaux).encode()).hexdigest()[:8]


def retrouver_bouton(buttons: list, idx: int, empreinte: str | None):
    """Le bouton vise par un clic, ou None s'il n'existe plus.

    Les boutons des commandes et du monitoring n'ont pas d'id en base. Avant, seule
    la position comptait : retirer ou deplacer un bouton faisait executer une AUTRE
    action aux messages deja envoyes. L'empreinte tranche : on cherche le bouton qui
    fait la meme chose, ou qu'il soit. Sans empreinte (messages d'avant la 2.4.0),
    la position reste le seul indice.
    """
    a_sa_place = buttons[idx] if 0 <= idx < len(buttons) else None
    if empreinte is None:
        return a_sa_place
    if a_sa_place is not None and empreinte_action(a_sa_place) == empreinte:
        return a_sa_place
    return next((b for b in buttons if empreinte_action(b) == empreinte), None)


def make_button(button: HaButton, custom_id: str, link_url: str | None = None) -> Button | None:
    """Bouton Discord pour une action (lien natif ou bouton route par custom_id)."""
    label = (button.label or "")[:80] or "Action"
    if button.action == "link":
        if not link_url:
            return None
        return Button(style=discord.ButtonStyle.link, label=label,
                      emoji=button.emoji or None, url=link_url)
    return Button(
        style=DISCORD_STYLES.get(button.style, discord.ButtonStyle.primary),
        label=label,
        emoji=button.emoji or None,
        custom_id=custom_id,
    )


def sans_suivi(view: ui.View | ui.LayoutView) -> ui.View | ui.LayoutView:
    """Une vue que discord.py envoie sans la retenir.

    Les clics passent tous par `views.dispatch_interaction`, grace au `custom_id`. Sans
    ca, discord.py gardait en memoire chaque message envoye, jusqu'au redemarrage.
    """
    view.stop()
    return view


async def build_ha_buttons_view(
    buttons: Iterable[HaButton],
    custom_id: Callable[[int, HaButton], str],
    extra: Iterable[Button] = (),
    variables: dict | None = None,
) -> View | None:
    """View persistante (timeout=None) : un bouton Discord par bouton d'action.

    `custom_id(idx, bouton)` donne l'identifiant stable du bouton n°idx (route par
    le dispatcher de `views.py`). `extra` ajoute des boutons systeme (ex.
    « Actualiser »). Renvoie None s'il n'y a aucun bouton (Discord refuse
    une View vide sur certains envois).
    """
    view = View(timeout=None)
    buttons = list(buttons)
    liens = await asyncio.gather(*(resolve_link_url(b, variables) for b in buttons))
    for idx, (btn, lien) in enumerate(zip(buttons, liens)):
        if len(view.children) >= 25:  # limite Discord
            break
        item = make_button(btn, custom_id(idx, btn), lien)
        if item is not None:
            view.add_item(item)
    for item in extra:
        if len(view.children) >= 25:
            break
        view.add_item(item)
    return sans_suivi(view) if view.children else None
