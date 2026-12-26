"""Messages « enrichis » : les Components V2 de Discord, dans l'ordre choisi.

Une notification avec des blocs (`Notification.blocks`) part comme une suite de textes,
images, séparateurs, boutons et détails repliés, dans un cadre à sa couleur, au lieu
de l'encadré (embed) habituel. Discord n'a pas de colonnes : ce qui s'en approche est
un texte avec une petite image ou un bouton à sa droite.

Textes, images et boutons viennent de l'embed et des boutons déjà construits pour
l'envoi : mêmes variables, mêmes valeurs Home Assistant, mêmes contrôles d'adresse.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from typing import Awaitable, Callable, Iterable

import discord
from discord import ui

from app.bot.composants import Menu, Plis
from app.bot.ha_actions import sans_suivi
from app.db.models import TEXTE_ENRICHI_MAX, Block, Notification, NotificationField

Resoudre = Callable[[str], Awaitable[str]]


def _couper(texte: str, limite: int) -> str:
    if len(texte) <= limite:
        return texte
    if limite <= 0:
        return ""
    if "```" not in texte:
        return texte[:limite - 1].rstrip() + "…"
    # Un bloc de code coupé (journal, rapport) est refermé, sinon Discord le montre en vrac.
    coupe = texte[:max(0, limite - 5)].rstrip() + "…"
    return coupe + "\n```" if coupe.count("```") % 2 else coupe


def _une_ligne(texte: str, limite: int = 100) -> str:
    return _couper(" ".join(texte.split()), limite)


def texte_des_champs(champs: list[tuple[str, str, bool]]) -> str:
    """Les champs en texte (Discord n'a pas de colonnes en enrichi) : le nom en gras,
    la valeur dessous ; `meme_ligne` la met à côté du nom (au choix, 2.8.1)."""
    lignes: list[str] = []
    for nom, valeur, meme_ligne in champs:
        nom, valeur = nom.strip("\u200b").strip(), valeur.strip("\u200b").strip()
        if not nom:
            lignes.append(valeur)
        elif meme_ligne and "\n" not in valeur:
            lignes.append(f"**{nom}** {valeur}".strip())
        else:
            lignes.append(f"**{nom}**\n{valeur}".strip())
    return "\n".join(l for l in lignes if l)


# Un trait dans l'encadré classique : assez court pour ne pas passer à la ligne sur un téléphone.
TRAIT_CLASSIQUE = "\u2500" * 22
_CLASSIQUE = re.compile(r"m[ctsf]*i?b?")


def en_classique(notif: Notification) -> Notification | None:
    """La notification en encadré classique (vrais champs, colonnes), si ses blocs
    le permettent : titre et message d'abord, puis champs, textes et traits dans
    n'importe quel ordre, une grande image, les boutons en dernier ; rien de replié,
    rien à droite, pas de menu. Textes et traits deviennent des champs pleine largeur.
    Sinon None : elle part en enrichi."""
    blocs = notif.blocks
    if not blocs or any(b.menu for b in notif.buttons) or any(b.fold for b in blocs):
        return None
    sorte = {"main": "m", "buttons": "b", "separator": "s", "fields": "f"}
    suite = ""
    for b in blocs:
        if b.type == "text":
            if b.button is not None or b.image or len(b.text) > 1024:
                return None
            suite += "c" if b.name.strip() else "t"
        elif b.type == "images":
            if len(b.urls) != 1:
                return None
            suite += "i"
        else:
            suite += sorte[b.type]
    if not _CLASSIQUE.fullmatch(suite):
        return None
    champs: list[NotificationField] = []
    for b in blocs:
        if b.type == "fields":
            champs += sorted(notif.fields, key=lambda f: (f.position, f.id or 0))
        elif b.type == "text":
            champs.append(NotificationField(name=b.name.strip(), value_template=b.text,
                                            inline=b.inline if b.name.strip() else False))
        elif b.type == "separator":
            champs.append(NotificationField(name="", value_template=TRAIT_CLASSIQUE if b.line else "", inline=False))
    if len(champs) > 25:
        return None
    image = next((b.urls[0] for b in blocs if b.type == "images"), notif.image_url)
    champs = [f.model_copy(update={"position": i, "id": None}) for i, f in enumerate(champs)]
    return notif.model_copy(update={"blocks": None, "fields": champs, "image_url": image})


LARGEUR_TELEPHONE = 40      # caractères d'un bloc de code sur un téléphone, à peu près, avant de passer à la ligne


def _largeur(texte: str) -> int:
    """Largeur à l'écran en police fixe : un emoji ou un idéogramme en prend deux."""
    n = 0
    for c in texte:
        if unicodedata.combining(c) or c in "\u200b\u200d\ufe0e\ufe0f":
            continue
        n += 2 if ord(c) >= 0x1F000 or unicodedata.east_asian_width(c) in "WF" else 1
    return n


def _propre(texte: str) -> list[str]:
    """Un texte pour un bloc de code : sans gras ni accents graves, ligne par ligne."""
    texte = re.sub(r"(\*\*|__|`)", "", texte.strip("\u200b").strip())
    return texte.splitlines() or [""]


def colonnes(champs: list[tuple[str, str]]) -> str:
    """Des champs « côte à côte » en fausses colonnes : Discord n'en a pas en enrichi,
    donc noms et valeurs alignés dans un bloc de code (police fixe). Trois par rangée,
    moins si la rangée dépasse la largeur d'un téléphone."""
    cases = [(_propre(nom), _propre(valeur)) for nom, valeur in champs]
    rangees: list[list] = []
    for case in cases:
        essai = (rangees[-1] if rangees else []) + [case]
        large = sum(max(map(_largeur, n + v)) for n, v in essai) + 2 * (len(essai) - 1)
        if rangees and len(essai) <= 3 and large <= LARGEUR_TELEPHONE:
            rangees[-1] = essai
        else:
            rangees.append([case])
    lignes: list[str] = []
    for rangee in rangees:
        largeurs = [max(map(_largeur, n + v)) for n, v in rangee]
        for partie in (0, 1):                       # les noms, puis les valeurs
            hauteur = max(len(case[partie]) for case in rangee)
            for i in range(hauteur):
                morceaux = [(case[partie][i] if i < len(case[partie]) else "") for case in rangee]
                lignes.append("  ".join(m + " " * (l - _largeur(m)) for m, l in zip(morceaux, largeurs)).rstrip())
        lignes.append("")
    return "```\n" + "\n".join(lignes).rstrip("\n") + "\n```"


def mentions_permises(mention: str | None) -> discord.AllowedMentions:
    """Seule la mention choisie sonne. Dans un message enrichi, le texte sonnerait
    aussi : un « @everyone » venu d'une variable (journal, titre de film…) ne doit pas."""
    mention = mention or ""
    return discord.AllowedMentions(
        everyone="@everyone" in mention or "@here" in mention,
        users=[discord.Object(int(i)) for i in re.findall(r"<@!?(\d+)>", mention)],
        roles=[discord.Object(int(i)) for i in re.findall(r"<@&(\d+)>", mention)],
    )


def _rangees(boutons: list[ui.Item]) -> list[ui.ActionRow]:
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
    ranges = [i for i in actions if notif.buttons[i].menu]      # ceux du menu « … »

    async def resoudre_tous(textes: Iterable[str | None]) -> list[str]:
        return await asyncio.gather(*(resoudre(t or "") for t in textes))

    # Tous les textes propres aux blocs EN MEME TEMPS, comme pour l'embed.
    textes, noms, images, adresses, titres, precisions, explications = await asyncio.gather(
        resoudre_tous(b.text for b in blocs),
        resoudre_tous(b.name for b in blocs),
        resoudre_tous(b.image for b in blocs),
        asyncio.gather(*(resoudre_tous(b.urls) for b in blocs)),
        resoudre_tous(b.fold for b in blocs),
        resoudre_tous(b.fold_hint for b in blocs),
        resoudre_tous(notif.buttons[i].description for i in ranges),
    )

    pied = "\n".join(f"-# {l}" for l in (embed.footer.text or "").splitlines() if l.strip())
    # 4000 caractères pour tout le message : la mention, le pied et les titres des plis d'abord.
    reste = TEXTE_ENRICHI_MAX - len(mention or "") - len(pied) - sum(map(len, (*titres, *precisions)))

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
    en_rangee = [bouton for i, bouton in actions.items() if i not in a_cote and i not in ranges] + systeme
    menu = Menu()
    for i, explication in zip(ranges, explications):
        menu.ajouter(actions[i], notif.buttons[i].menu_group or "", _une_ligne(explication))
    if menu:
        en_rangee.append(menu)

    def elements(bloc: Block, contenu: str, image: str, urls: list[str]) -> list[ui.Item | None]:
        """Ce que devient un bloc : zéro, un ou plusieurs éléments de Discord."""
        if bloc.type == "main":
            titre = _une_ligne(embed.title or "", 256)
            t = texte((f"### {titre}\n" if titre else "") + (embed.description or ""))
            vignette = embed.thumbnail.url
            return [ui.Section(t, accessory=ui.Thumbnail(vignette)) if t is not None and vignette else t]
        if bloc.type == "text":
            t = texte(contenu)
            vignette = image_valide(image, "la petite image d'un texte")
            bouton = actions.get(bloc.button) if bloc.button in a_cote else None
            if t is None:                           # texte vide : le bouton reste
                return [ui.ActionRow(bouton)] if bouton is not None else []
            a_droite = ui.Thumbnail(vignette) if vignette else bouton
            return [ui.Section(t, accessory=a_droite) if a_droite is not None else t]
        if bloc.type == "fields":
            return [texte(texte_des_champs([(f.name, f.value, False) for f in embed.fields]))]
        if bloc.type == "images":
            return [galerie(urls)]
        if bloc.type == "separator":
            return [ui.Separator(
                visible=bloc.line,
                spacing=discord.SeparatorSpacing.large if bloc.large else discord.SeparatorSpacing.small)]
        return _rangees(en_rangee)

    # La grande image du formulaire, tant qu'aucun bloc d'images ne la remplace.
    grande = embed.image.url if not any(b.type == "images" for b in blocs) else None
    cadre: list[ui.Item] = []
    pli: str | None = None                          # titre du pli en cours, et ce qu'il contient
    dedans: list[ui.Item] = []
    # Un champ seul (bloc texte avec un nom) : comme dans le bloc « Champs ». Ceux « côte à
    # côte » qui se suivent (rien à droite, même pli) vont ensemble en fausses colonnes.
    def en_colonne(i: int) -> bool:
        b = blocs[i]
        return b.type == "text" and bool(noms[i].strip()) and b.inline and b.button is None and not b.image
    sortie = list(textes)
    i = 0
    while i < len(blocs):
        j = i
        while j < len(blocs) and en_colonne(j) and blocs[j].fold == blocs[i].fold:
            j += 1
        if j - i >= 2:
            sortie[i] = colonnes([(noms[k], textes[k]) for k in range(i, j)])
            for k in range(i + 1, j):
                sortie[k] = ""                      # déjà dans les colonnes du premier
            i = j
            continue
        b = blocs[i]
        if b.type == "text" and noms[i].strip():
            sortie[i] = texte_des_champs([(noms[i], textes[i], b.same_line)])
        i += 1
    textes = sortie
    for bloc, contenu, image, urls, titre, precision in zip(blocs, textes, images, adresses, titres, precisions):
        if bloc.type == "buttons" and grande:
            cadre.append(galerie([grande]))
            grande = None
        ajout = [e for e in elements(bloc, contenu, image, urls) if e is not None]
        if not ajout:                               # rien à montrer : pas de pli vide non plus
            continue
        if bloc.fold is None:
            cadre.extend(ajout)
        else:
            plis = cadre[-1] if cadre and isinstance(cadre[-1], Plis) else None
            if plis is None or pli != bloc.fold:
                if plis is None or plis.plein:
                    plis = Plis()
                    cadre.append(plis)
                dedans = plis.ajouter(_une_ligne(titre) or "Détail", _une_ligne(precision), bloc.fold_open)
            dedans.extend(ajout)
        pli = bloc.fold
    if grande:
        cadre.append(galerie([grande]))
    if pied:
        cadre.append(ui.TextDisplay(pied))

    vue = ui.LayoutView(timeout=None)
    if mention:
        vue.add_item(ui.TextDisplay(mention))
    vue.add_item(ui.Container(*(x for x in cadre if x is not None), accent_colour=notif.color & 0xFFFFFF))
    return sans_suivi(vue)
