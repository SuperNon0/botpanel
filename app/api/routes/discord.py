"""Routes proxy vers le bot Discord : lecture des salons, et création d'un salon
(texte, annonces ou forum) rangé dans une catégorie, à la place voulue."""

from __future__ import annotations

import logging
from typing import Literal

import discord
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.bot.client import bot
from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()


async def _get_guild() -> discord.Guild | None:
    if not bot.is_ready():
        return None
    guild = bot.get_guild(settings.discord_guild_id)
    if guild is None:
        try:
            guild = await bot.fetch_guild(settings.discord_guild_id)
        except discord.HTTPException as exc:
            logger.warning("Impossible de fetch la guild : %s", exc)
    return guild


@router.get("/channels")
async def list_text_channels() -> list[dict[str, str]]:
    """Liste les channels texte de la guild (pour autocompletion)."""
    guild = await _get_guild()
    if guild is None:
        return []
    result = [
        {"id": str(ch.id), "name": ch.name, "category": ch.category.name if ch.category else ""}
        for ch in guild.text_channels
    ]
    result.sort(key=lambda c: (c["category"], c["name"]))
    return result


@router.get("/forum-channels")
async def list_forum_channels() -> list[dict[str, str]]:
    """Liste les channels forum de la guild."""
    guild = await _get_guild()
    if guild is None:
        return []
    result = [
        {"id": str(ch.id), "name": ch.name, "category": ch.category.name if ch.category else ""}
        for ch in guild.channels
        if isinstance(ch, discord.ForumChannel)
    ]
    result.sort(key=lambda c: (c["category"], c["name"]))
    return result


# Posts ranges relus au plus : 3 appels a Discord, les plus recents d'abord.
_POSTS_RANGES_MAX = 300


@router.get("/forum-posts")
async def list_forum_posts(channel_id: str = Query(...)) -> list[dict]:
    """Les posts d'un forum, y compris ceux que Discord a ranges (`archived`) faute de
    message recent : un envoi les rouvre, inutile d'en creer un du meme nom."""
    if not bot.is_ready():
        return []
    try:
        channel = bot.get_channel(int(channel_id))
        if channel is None:
            channel = await bot.fetch_channel(int(channel_id))
    except (ValueError, discord.HTTPException):
        return []
    if not isinstance(channel, discord.ForumChannel):
        return []
    fils = {t.id: t for t in channel.threads}
    try:
        async for t in channel.archived_threads(limit=_POSTS_RANGES_MAX):
            fils.setdefault(t.id, t)
    except discord.HTTPException as exc:   # permission « Voir les anciens messages » absente
        logger.warning("Posts ranges du forum %s illisibles : %s", channel_id, exc)
    posts = [
        {"id": str(t.id), "name": t.name, "message_count": t.message_count or 0, "archived": bool(t.archived)}
        for t in fils.values()
    ]
    posts.sort(key=lambda p: (p["archived"], p["name"].lower()))
    return posts


@router.get("/threads")
async def list_active_threads() -> list[dict]:
    """Liste les fils et posts forum actifs de la guild (id utilisable comme salon)."""
    guild = await _get_guild()
    if guild is None:
        return []
    try:
        threads = await guild.active_threads()
    except discord.HTTPException as exc:
        logger.warning("Impossible de lister les fils actifs : %s", exc)
        threads = list(guild.threads)
    result = [
        {
            "id": str(t.id),
            "name": t.name,
            "parent_id": str(t.parent_id or ""),
            "parent": t.parent.name if t.parent else "",
        }
        for t in threads
        if not t.archived
    ]
    result.sort(key=lambda t: (t["parent"], t["name"]))
    return result


# ============================================================
# Catégories et création de salons
# ============================================================
_GENRES = {
    discord.ChannelType.text: "text",
    discord.ChannelType.news: "announcement",
    discord.ChannelType.forum: "forum",
}


def _genre(ch: discord.abc.GuildChannel) -> str | None:
    return _GENRES.get(ch.type)


@router.get("/categories")
async def list_categories() -> list[dict]:
    """Catégories du serveur, dans l'ordre de Discord, avec leurs salons texte,
    annonces et forum (dans l'ordre). La première entrée (id "") regroupe les
    salons hors catégorie. Sert à choisir où placer un nouveau salon."""
    guild = await _get_guild()
    if guild is None:
        return []
    result = []
    for cat, chans in guild.by_category():
        salons = [
            {"id": str(ch.id), "name": ch.name, "kind": _genre(ch)}
            for ch in chans
            if _genre(ch)
        ]
        if cat is None:
            result.append({"id": "", "name": "", "channels": salons})
        else:
            result.append({"id": str(cat.id), "name": cat.name, "channels": salons})
    if not result or result[0]["id"] != "":
        result.insert(0, {"id": "", "name": "", "channels": []})
    return result


class NouveauSalon(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    kind: Literal["text", "announcement", "forum"] = "text"
    category_id: str | None = None  # "" ou None = hors catégorie
    new_category: str | None = Field(None, max_length=100)  # crée la catégorie
    position: str = "end"  # "start", "end" ou l'id du salon après lequel placer
    topic: str | None = Field(None, max_length=1024)


class SalonErreur(Exception):
    """Erreur lisible par une personne (statut HTTP joint)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


async def creer_salon(data: NouveauSalon) -> dict:
    """Crée le salon sur Discord et le place. Lève SalonErreur."""
    guild = await _get_guild()
    if guild is None:
        raise SalonErreur("Bot Discord hors ligne.", 503)
    nom = data.name.strip()
    if not nom:
        raise SalonErreur("Donne un nom au salon.")
    raison = "Créé depuis BotPanel"
    try:
        categorie: discord.CategoryChannel | None = None
        nouvelle_cat = (data.new_category or "").strip()
        if not nouvelle_cat and data.category_id:
            categorie = guild.get_channel(int(data.category_id))
            if not isinstance(categorie, discord.CategoryChannel):
                raise SalonErreur("Catégorie introuvable.", 404)

        # Place voulue, vérifiée AVANT de créer quoi que ce soit.
        place = (data.position or "end").strip() or "end"
        apres = None
        if place not in ("start", "end"):
            if nouvelle_cat:
                raise SalonErreur("Une nouvelle catégorie est vide : place le salon au début ou à la fin.")
            apres = guild.get_channel(int(place))
            cat_id = categorie.id if categorie else None
            if apres is None or apres.category_id != cat_id:
                raise SalonErreur("Le salon de référence n'est pas dans cette catégorie.")
        if nouvelle_cat:
            categorie = await guild.create_category(nouvelle_cat, reason=raison)

        sujet = {"topic": data.topic.strip()} if (data.topic or "").strip() else {}
        if data.kind == "forum":
            salon = await guild.create_forum(nom, category=categorie, reason=raison, **sujet)
        else:
            salon = await guild.create_text_channel(
                nom, category=categorie, news=data.kind == "announcement", reason=raison, **sujet,
            )

        # Placement dans la catégorie (texte, annonces et forums se rangent ensemble).
        try:
            if place == "start":
                await salon.move(beginning=True)
            elif apres is not None:
                await salon.move(after=apres)
            else:
                await salon.move(end=True)
        except (ValueError, discord.HTTPException) as exc:
            # Le salon existe : on ne le casse pas pour une place mal résolue.
            logger.warning("Salon %s créé mais pas déplacé : %s", salon.id, exc)
    except discord.Forbidden:
        raise SalonErreur(
            "Le bot n'a pas la permission « Gérer les salons » sur ce serveur (ou dans cette catégorie).", 403,
        ) from None
    except discord.HTTPException as exc:
        texte = exc.text or str(exc)
        if data.kind == "announcement" and exc.code == 50024:
            texte = "Les salons d'annonces demandent un serveur Communauté."
        elif data.kind == "forum" and exc.code == 50024:
            texte = "Les forums demandent un serveur Communauté."
        raise SalonErreur(f"Discord a refusé : {texte}", 400) from None
    except ValueError:
        raise SalonErreur("Identifiant invalide.") from None

    logger.info("Salon #%s (%s) créé depuis BotPanel", salon.name, data.kind)
    return {
        "id": str(salon.id),
        "name": salon.name,
        "kind": data.kind,
        "category_id": str(salon.category_id or ""),
        "category": salon.category.name if salon.category else "",
    }


@router.post("/channels", status_code=201)
async def create_channel(data: NouveauSalon) -> dict:
    """Crée un salon texte, annonces ou forum (permission « Gérer les salons »)."""
    try:
        return await creer_salon(data)
    except SalonErreur as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from None
