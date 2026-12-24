"""Messages « enrichis » : les Components V2 de Discord, dans l'ordre choisi.

Une notification avec des blocs (`Notification.blocks`) part comme une suite de textes,
images, séparateurs et boutons, dans un cadre à sa couleur, au lieu de l'encadré
(embed) habituel. Discord n'a pas de colonnes : ce qui s'en approche est un texte
avec une petite image ou un bouton à sa droite.

Textes, images et boutons viennent de l'embed et des boutons déjà construits pour
l'envoi : mêmes variables, mêmes valeurs Home Assistant, mêmes contrôles d'adresse.
"""

from __future__ import annotations

import asyncio
import re
from typing import Awaitable, Callable

import discord
from discord import ui

from app.db.models import TEXTE_ENRICHI_MAX, Block, Notification

Resoudre = Callable[[str], Awaitable[str]]


def _couper(texte: str, limite: int) -> str:
    if len(texte) <= limite:
        return texte
    return texte[:limite - 1].rstrip() + "…" if limite > 0 else ""


def texte_des_champs(champs: list[tuple[str, str, bool]]) -> str:
    """Les champs en texte : ceux « en grille » à la suite sur une ligne, les autres dessous."""
    lignes: list[str] = []
    suite: list[str] = []

    def finir() -> None:
        if suite:
            lignes.append("\u2003".join(suite))
            suite.clear()

    for nom, valeur, en_ligne in champs:
        nom, valeur = nom.strip("\u200b").strip(), valeur.strip("\u200b").strip()
        if en_ligne and "\n" not in valeur:
            suite.append(f"**{nom}** {valeur}".strip() if nom else valeur)
        else:
            finir()
            lignes.append(f"**{nom}**\n{valeur}".strip() if nom else valeur)
    finir()
    return "\n".join(l for l in lignes if l)


def mentions_permises(mention: str | None) -> discord.AllowedMentions:
    """Seule la mention choisie sonne. Dans un message enrichi, le texte sonnerait
    aussi : un « @everyone » venu d'une variable (journal, titre de film…) ne doit pas."""
    mention = mention or ""
    return discord.AllowedMentions(
        everyone="@everyone" in mention or "@here" in mention,
        users=[discord.Object(int(i)) for i in re.findall(r"<@!?(\d+)>", mention)],
        roles=[discord.Object(int(i)) for i in re.findall(r"<@&(\d+)>", mention)],
    )


def _rangees(boutons: list[ui.Button]) -> list[ui.ActionRow]:
    return [ui.ActionRow(*boutons[i:i + 5]) for i in range(0, len(boutons), 5)]


async def construire(
    notif: Notification,
    embed: discord.Embed,
    actions: dict[int, ui.Button],
    systeme: list[ui.Button],
    *,
    mention: str | None = None,
    resoudre: Resoudre,
    image_valide: Callable[[str, str], str],
) -> ui.LayoutView:
    """Le message enrichi.

    `embed`    : l'encadré déjà rempli (titre, message, champs, images, pied, couleur).
    `actions`  : boutons d'action, par position dans `notif.buttons`.
    `systeme`  : Snooze et Supprimer, toujours dans la rangée de boutons.
    `resoudre` : remplit les variables et les valeurs Home Assistant d'un texte.
    `image_valide(adresse, quoi)` : l'adresse, ou "" si elle ferait refuser le message.
    """
    blocs: list[Block] = notif.blocks or []
    # Tous les textes propres aux blocs EN MEME TEMPS, comme pour l'embed.
    textes = await asyncio.gather(*(resoudre(b.text) for b in blocs))
    images = await asyncio.gather(*(resoudre(b.image or "") for b in blocs))
    adresses = await asyncio.gather(*(
        asyncio.gather(*(resoudre(u) for u in b.urls)) for b in blocs))

    pied = "\n".join(f"-# {l}" for l in (embed.footer.text or "").splitlines() if l.strip())
    # 4000 caractères pour tout le message : la mention et le pied d'abord.
    reste = TEXTE_ENRICHI_MAX - len(mention or "") - len(pied)

    def texte(contenu: str) -> ui.TextDisplay | None:
        nonlocal reste
        contenu = _couper(contenu.strip(), reste)
        if not contenu:
            return None                             # Discord refuse un texte vide
        reste -= len(contenu)
        return ui.TextDisplay(contenu)

    def galerie(urls: list[str]) -> ui.MediaGallery | None:
        bonnes = [u for u in (image_valide(u, "une image") for u in urls) if u]
        return ui.MediaGallery(*(discord.MediaGalleryItem(u) for u in bonnes[:10])) if bonnes else None

    a_cote = {b.button for b in blocs if b.type == "text" and b.button is not None and not b.image}
    en_rangee = [bouton for i, bouton in actions.items() if i not in a_cote] + systeme
    # La grande image du formulaire, tant qu'aucun bloc d'images ne la remplace.
    grande = embed.image.url if not any(b.type == "images" for b in blocs) else None

    cadre: list[ui.Item] = []
    for bloc, contenu, image, urls in zip(blocs, textes, images, adresses):
        if bloc.type == "main":
            titre = " ".join((embed.title or "").split())
            t = texte((f"### {titre}\n" if titre else "") + (embed.description or ""))
            if t is not None:
                vignette = embed.thumbnail.url
                cadre.append(ui.Section(t, accessory=ui.Thumbnail(vignette)) if vignette else t)
        elif bloc.type == "text":
            t = texte(contenu)
            vignette = image_valide(image, "la petite image d'un texte")
            bouton = actions.get(bloc.button) if bloc.button in a_cote else None
            if t is None:
                if bouton is not None:              # texte vide : le bouton reste
                    cadre.append(ui.ActionRow(bouton))
            elif vignette:
                cadre.append(ui.Section(t, accessory=ui.Thumbnail(vignette)))
            elif bouton is not None:
                cadre.append(ui.Section(t, accessory=bouton))
            else:
                cadre.append(t)
        elif bloc.type == "fields":
            t = texte(texte_des_champs([(f.name, f.value, bool(f.inline)) for f in embed.fields]))
            if t is not None:
                cadre.append(t)
        elif bloc.type == "images":
            g = galerie(list(urls))
            if g is not None:
                cadre.append(g)
        elif bloc.type == "separator":
            cadre.append(ui.Separator(
                visible=bloc.line,
                spacing=discord.SeparatorSpacing.large if bloc.large else discord.SeparatorSpacing.small))
        elif bloc.type == "buttons":
            if grande:
                cadre.append(galerie([grande]))
                grande = None
            cadre.extend(_rangees(en_rangee))
    if grande:
        cadre.append(galerie([grande]))
    if pied:
        cadre.append(ui.TextDisplay(pied))

    vue = ui.LayoutView(timeout=None)
    if mention:
        vue.add_item(ui.TextDisplay(mention))
    vue.add_item(ui.Container(*(x for x in cadre if x is not None), accent_colour=notif.color & 0xFFFFFF))
    return vue
