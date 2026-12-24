"""Éléments de message que discord.py 2.7 ne connaît pas encore (Discord, 17/12/2026).

- `Plis` : des détails repliés, que chacun ouvre chez soi (« Collapsible », type 24) ;
- `Menu` : les actions rangées derrière « … » (« Overflow Menu », type 25).

discord.py envoie à Discord le JSON que chaque élément lui donne : il suffit donc
d'écrire ce JSON. Les clics du menu arrivent comme ceux d'un bouton, avec le même
`custom_id`, et passent par `views.dispatch_interaction`.
"""

from __future__ import annotations

from typing import Iterator

import discord
from discord import ui

from app.db.models import MENU_MAX, PLIS_MAX

_PLIS, _MENU, _ACTION = 24, 25, 26
_NORMAL, _DANGER, _LIEN = 1, 2, 3


class _Element(ui.Item):
    """Un élément envoyé tel quel, réservé aux messages enrichis."""

    def _is_v2(self) -> bool:
        return True


class Plis(_Element):
    """Des plis à la suite : un titre, une petite ligne, et ce qu'on voit en l'ouvrant."""

    def __init__(self) -> None:
        super().__init__()
        self._plis: list[dict] = []

    @property
    def plein(self) -> bool:
        return len(self._plis) >= PLIS_MAX

    def ajouter(self, titre: str, precision: str = "", ouvert: bool = False) -> list[ui.Item]:
        """Un pli de plus. Renvoie sa liste d'éléments, à remplir."""
        contenu: list[ui.Item] = []
        pli = {"label": titre, "expanded": ouvert, "components": contenu}
        if precision:
            pli["description"] = precision
        self._plis.append(pli)
        return contenu

    def _has_children(self) -> bool:
        return True

    def walk_children(self) -> Iterator[ui.Item]:
        for pli in self._plis:
            for element in pli["components"]:
                yield element
                if element._has_children():
                    yield from element.walk_children()

    @property
    def _total_count(self) -> int:
        return 1 + sum(1 for _ in self.walk_children())

    def to_component_dict(self) -> dict:
        return {"type": _PLIS, "items": [
            {**pli, "components": [e.to_component_dict() for e in pli["components"]]} for pli in self._plis]}


class Menu(_Element):
    """Le bouton « … » : des boutons ordinaires, rangés par groupe dans une liste."""

    def __init__(self) -> None:
        super().__init__()
        self._groupes: dict[str, list[dict]] = {}

    def ajouter(self, bouton: ui.Button, groupe: str = "", precision: str = "") -> None:
        if sum(map(len, self._groupes.values())) >= MENU_MAX:
            return
        action = {"type": _ACTION, "label": bouton.label}
        if bouton.url:
            action.update(style=_LIEN, url=bouton.url)
        else:
            danger = bouton.style is discord.ButtonStyle.danger
            action.update(style=_DANGER if danger else _NORMAL, custom_id=bouton.custom_id)
        if precision:
            action["description"] = precision
        if bouton.emoji:
            action["emoji"] = bouton.emoji.to_dict()
        self._groupes.setdefault(groupe, []).append(action)

    def __bool__(self) -> bool:
        return bool(self._groupes)

    def to_component_dict(self) -> dict:
        return {"type": _MENU, "groups": [
            {**({"label": titre} if titre else {}), "components": actions}
            for titre, actions in self._groupes.items()]}
