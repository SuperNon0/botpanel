"""CRUD des notifications."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app import notif_config

from app.db.models import Notification, NotificationIn
from app.db.repositories import NotificationRepository

router = APIRouter()
repo = NotificationRepository()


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

    # Home Assistant joignable ? (permet a l'editeur d'afficher un voyant fiable
    # plutot qu'un "en direct" trompeur quand HA est en fait injoignable.)
    try:
        ha_ok = bool(await ha_client.ping())
    except Exception:  # noqa: BLE001
        ha_ok = False

    return {
        "ha_ok": ha_ok,
        "title": await _r(payload.title),
        "message": await _r(payload.message),
        "footer": await _r(payload.footer),
        "icon_url": await _r(payload.icon_url),
        "image_url": await _r(payload.image_url),
        "fields": [
            {"name": await _r(f.name), "value_template": await _r(f.value_template)}
            for f in payload.fields
        ],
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
    slugs = {n.slug for n in await repo.list_all() if n.id != payload.notif_id}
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
        raise HTTPException(409, f"slug '{payload.slug}' deja utilise")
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
        raise HTTPException(409, f"slug '{payload.slug}' deja utilise")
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
        raise HTTPException(500, "Echec d'envoi (voir logs)")
    return {"status": "sent", "message_id": str(msg.id)}


@router.post("/preview", status_code=202)
async def preview_notification(
    payload: NotificationIn,
    as_id: int | None = None,
) -> dict[str, str]:
    """Envoie une notification non persistee pour test depuis l'editeur.

    Si `as_id` est fourni (= edition d'une notif existante), on reutilise
    cet ID + les IDs des boutons par position pour que les clics fonctionnent
    (ils executeront la version SAUVEGARDEE de l'action).
    Sinon, les boutons sont en mode "preview" et repondent en ephemere.
    """
    from app.bot.notifications import send_notification_object

    notif_id = 0
    saved_button_ids: list[int | None] = []
    if as_id is not None:
        existing = await repo.get_by_id(as_id)
        if existing is not None:
            notif_id = existing.id
            saved_button_ids = [b.id for b in existing.buttons]

    # On reconstruit la notif a partir du payload, mais en injectant les IDs
    # sauvegardes sur les boutons par position.
    payload_dict = payload.model_dump()
    for idx, btn in enumerate(payload_dict.get("buttons", [])):
        if idx < len(saved_button_ids) and saved_button_ids[idx] is not None:
            btn["id"] = saved_button_ids[idx]
    ephemeral = Notification(id=notif_id, **payload_dict)

    msg = await send_notification_object(ephemeral, source="test")
    if msg is None:
        raise HTTPException(500, "Echec d'envoi (voir logs)")
    return {"status": "sent", "message_id": str(msg.id)}


@router.post("/{notif_id}/duplicate", response_model=Notification, status_code=201)
async def duplicate_notification(notif_id: int) -> Notification:
    """Duplique une notification existante (slug `<original>_copy`).

    Si le slug `_copy` existe deja, on incremente : `_copy2`, `_copy3`, ...
    """
    src = await repo.get_by_id(notif_id)
    if src is None:
        raise HTTPException(404, "Notification introuvable")

    # Trouve un slug libre
    base = f"{src.slug}_copy"
    slug = base
    n = 2
    while await repo.get_by_slug(slug) is not None:
        slug = f"{base}{n}"
        n += 1

    payload = NotificationIn(
        **{**src.model_dump(exclude={"id"}), "slug": slug, "title": f"{src.title} (copie)"}
    )
    return await repo.create(payload)
