"""Formulaires : les questions qu'un bouton pose avant d'agir.

Au clic, Discord ouvre une petite fenêtre ; les réponses reviennent dans une nouvelle
interaction, qui porte l'identifiant du bouton d'origine (`bp:form:<bouton>`). Rien
n'est gardé en mémoire entre les deux : un redémarrage de BotPanel ne perd rien.
"""

from __future__ import annotations

import discord
from discord import ui

from app.db.models import FormQuestion


def _champ(q: FormQuestion) -> ui.Item:
    if q.type == "text":
        return ui.TextInput(custom_id=q.name, required=q.required, max_length=1000)
    options = [o.model_dump() for o in q.options]
    if q.type == "choice":
        return ui.RadioGroup(custom_id=q.name, required=q.required,
                             options=[discord.RadioGroupOption(**o) for o in options])
    return ui.CheckboxGroup(custom_id=q.name, required=q.required, min_values=int(q.required),
                            max_values=len(options), options=[discord.CheckboxGroupOption(**o) for o in options])


async def ouvrir(interaction: discord.Interaction, titre: str, custom_id: str, questions: list[FormQuestion]) -> None:
    """Ouvre le formulaire : la réponse au clic, à donner dans les 3 secondes."""
    fenetre = ui.Modal(title=titre[:45], custom_id=custom_id)
    for q in questions:
        fenetre.add_item(ui.Label(text=q.label, description=q.description or None, component=_champ(q)))
    fenetre.stop()      # les réponses passent par le dispatcher : discord.py n'a rien à retenir
    await interaction.response.send_modal(fenetre)


def lire_reponses(data: dict) -> dict[str, str | list[str]]:
    """Les réponses reçues, par nom de question (une liste pour des cases à cocher)."""
    reponses: dict[str, str | list[str]] = {}
    for ligne in data.get("components") or []:
        champ = ligne.get("component") or {}
        if nom := champ.get("custom_id"):
            reponses[nom] = list(champ["values"] or []) if "values" in champ else str(champ.get("value") or "")
    return reponses


def resume(reponses: dict) -> str:
    """« piece : Salon · duree : 15 », pour l'historique."""
    return " · ".join(f"{nom} : {', '.join(v) if isinstance(v, list) else v or '—'}" for nom, v in reponses.items())
