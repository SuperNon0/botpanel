"""CRUD des notifications."""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app import notif_config

from app.db.models import Notification, NotificationIn
from app.db.repositories import LogRepository, NotificationRepository

router = APIRouter()
repo = NotificationRepository()

_SLUG_MAX, _TITRE_MAX = 64, 256


def titre_copie(titre: str) -> str:
    """« Titre (copie) », dans la limite de Discord."""
    suffixe = " (copie)"
    return titre[:_TITRE_MAX - len(suffixe)] + suffixe


async def _raison_echec() -> str:
    """Pourquoi le dernier envoi a échoué (tel que noté dans l'historique)."""
    dernier = await LogRepository().list_recent(limit=1, kind="send", success=False)
    return f"Envoi impossible : {dernier[0].detail}" if dernier and dernier[0].detail else "Envoi impossible"


# ----------------------------------------------------------------------
# Apercu resolu : renvoie les textes avec les VRAIES valeurs Home Assistant
# ({state:...}, {attr:...}, {unit:...}, Jinja HA), sans rien envoyer sur Discord.
# Les {var:...} (remplis au declenchement) sont laisses visibles tels quels.
# ----------------------------------------------------------------------
class PreviewField(BaseModel):
    name: str = ""
    value_template: str = ""


class ResolvePreviewIn(BaseModel):
    title: str = ""
    message: str = ""
    footer: str = ""
    icon_url: str = ""
    image_url: str = ""
    fields: list[PreviewField] = []


@router.post("/resolve-preview")
async def resolve_preview(payload: ResolvePreviewIn) -> dict:
    """Resout les placeholders HA d'un brouillon de notification (apercu editeur)."""
    from app.bot.notifications import _resolve_template
    from app.ha import ha_client

    async def _r(s: str) -> str:
        try:
            return await _resolve_template(s or "", None, resolve_vars=False)
        except Exception:  # noqa: BLE001 — l'apercu ne doit jamais planter
            return s or ""

    # Tout en meme temps. Home Assistant joignable ? (permet a l'editeur d'afficher un
    # voyant fiable plutot qu'un "en direct" trompeur quand HA est en fait injoignable.)
    n = len(payload.fields)
    ha_ok, *textes = await asyncio.gather(
        ha_client.ping(),
        _r(payload.title), _r(payload.message), _r(payload.footer), _r(payload.icon_url), _r(payload.image_url),
        *(_r(f.name) for f in payload.fields), *(_r(f.value_template) for f in payload.fields),
    )
    noms, valeurs = textes[5:5 + n], textes[5 + n:]
    return {
        "ha_ok": bool(ha_ok),
        **dict(zip(("title", "message", "footer", "icon_url", "image_url"), textes)),
        "fields": [{"name": nom, "value_template": v} for nom, v in zip(noms, valeurs)],
    }


# ----------------------------------------------------------------------
# Configuration à copier-coller (format botpanel-notification/1, app/notif_config.py)
# Coller ne crée rien : la route renvoie de quoi remplir l'éditeur, la personne
# relit puis enregistre.
# ----------------------------------------------------------------------
class ConfigCollee(BaseModel):
    texte: str = Field(..., max_length=100_000)
    notif_id: Optional[int] = None  # édition : son propre slug n'est pas « pris »


async def _salons_discord() -> tuple[list[dict], list[dict]]:
    from app.api.routes.discord import list_forum_channels, list_text_channels

    try:
        return await list_text_channels(), await list_forum_channels()
    except Exception:  # noqa: BLE001 — bot hors ligne : on lit quand même la config
        return [], []


@router.post("/config/lire")
async def lire_configuration(payload: ConfigCollee) -> dict:
    salons, forums = await _salons_discord()
    slugs = await repo.list_slugs(sauf_id=payload.notif_id)
    try:
        return notif_config.lire_config(payload.texte, salons, forums, slugs)
    except notif_config.ConfigInvalide as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/config/modele")
async def modele_configuration() -> dict:
    return {"format": notif_config.FORMAT, "texte": notif_config.MODELE}


@router.get("/{notif_id}/config")
async def exporter_configuration(notif_id: int) -> dict:
    n = await repo.get_by_id(notif_id)
    if n is None:
        raise HTTPException(status_code=404, detail="Notification introuvable")
    salons, forums = await _salons_discord()
    nom = next((s["name"] for s in salons + forums if s["id"] == n.channel_id), "")
    return notif_config.exporter_config(n, nom)


@router.get("", response_model=list[Notification])
async def list_notifications() -> list[Notification]:
    return await repo.list_all()


@router.post("", response_model=Notification, status_code=201)
async def create_notification(payload: NotificationIn) -> Notification:
    existing = await repo.get_by_slug(payload.slug)
    if existing is not None:
        raise HTTPException(409, f"slug '{payload.slug}' déjà utilisé")
    return await repo.create(payload)


@router.get("/{notif_id}", response_model=Notification)
async def get_notification(notif_id: int) -> Notification:
    notif = await repo.get_by_id(notif_id)
    if notif is None:
        raise HTTPException(404, "Notification introuvable")
    return notif


@router.put("/{notif_id}", response_model=Notification)
async def update_notification(notif_id: int, payload: NotificationIn) -> Notification:
    # Verifie l'unicite du slug (si on le change)
    by_slug = await repo.get_by_slug(payload.slug)
    if by_slug is not None and by_slug.id != notif_id:
        raise HTTPException(409, f"slug '{payload.slug}' déjà utilisé")
    notif = await repo.update(notif_id, payload)
    if notif is None:
        raise HTTPException(404, "Notification introuvable")
    return notif


@router.delete("/{notif_id}", status_code=204, response_class=Response)
async def delete_notification(notif_id: int):
    ok = await repo.delete(notif_id)
    if not ok:
        raise HTTPException(404, "Notification introuvable")
    return Response(status_code=204)


@router.post("/{notif_id}/test", status_code=202)
async def test_notification(notif_id: int) -> dict[str, str]:
    """Envoie la notification pour test."""
    from app.bot.notifications import send_notification

    notif = await repo.get_by_id(notif_id)
    if notif is None:
        raise HTTPException(404, "Notification introuvable")
    msg = await send_notification(notif.slug, source="test")
    if msg is None:
        raise HTTPException(502, await _raison_echec())
    return {"status": "sent", "message_id": str(msg.id)}


@router.post("/preview", status_code=202)
async def preview_notification(
    payload: NotificationIn,
    as_id: int | None = None,
) -> dict[str, str]:
    """Envoie une notification non persistee pour test depuis l'editeur.

    Si `as_id` est fourni (= edition d'une notif existante), les boutons deja
    enregistres gardent leur id : un clic execute la version SAUVEGARDEE de leur
    action. Les nouveaux, et tous ceux d'un brouillon jamais enregistre, sont en
    mode "preview" et repondent en ephemere.
    """
    from app.bot.notifications import send_notification_object

    existing = await repo.get_by_id(as_id) if as_id is not None else None
    connus = {b.id for b in existing.buttons} if existing else set()
    boutons = [b if b.id in connus else b.model_copy(update={"id": None}) for b in payload.buttons]
    ephemeral = Notification(
        id=existing.id if existing else 0, **payload.model_dump(exclude={"buttons"}), buttons=boutons,
    )

    msg = await send_notification_object(ephemeral, source="test")
    if msg is None:
        raise HTTPException(502, await _raison_echec())
    return {"status": "sent", "message_id": str(msg.id)}


@router.post("/{notif_id}/duplicate", response_model=Notification, status_code=201)
async def duplicate_notification(notif_id: int) -> Notification:
    """Duplique une notification existante (slug `<original>_copy`).

    Si le slug `_copy` existe deja, on incremente : `_copy2`, `_copy3`, ...
    """
    src = await repo.get_by_id(notif_id)
    if src is None:
        raise HTTPException(404, "Notification introuvable")

    pris = await repo.list_slugs()
    n = 1
    while True:
        suffixe = "_copy" if n == 1 else f"_copy{n}"
        slug = src.slug[:_SLUG_MAX - len(suffixe)] + suffixe
        if slug not in pris:
            break
        n += 1

    payload = NotificationIn(
        **{**src.model_dump(exclude={"id"}), "slug": slug, "title": titre_copie(src.title)}
    )
    return await repo.create(payload)
