"""Endpoint appele par Home Assistant via rest_command.

HA fait un POST /api/notify avec un payload { "id": "<slug>" } pour declencher
l'envoi de la notification correspondante.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import AliasChoices, BaseModel, Field

from app import refus
from app.bot.notifications import send_notification
from app.db.repositories import NotificationRepository

logger = logging.getLogger(__name__)
router = APIRouter()


class NotifyPayload(BaseModel):
    id: str  # slug de la notification
    # Variables dynamiques optionnelles : remplissent les {var:nom} du template.
    # Ex: {"vmid": "100", "duree": "2m34s"}
    # `variables` marche aussi : c'est le nom que donnait la config copiee jusqu'a la 2.9.0.
    vars: Optional[dict] = Field(None, validation_alias=AliasChoices("vars", "variables"))


@router.post("/notify")
async def notify(payload: NotifyPayload, request: Request) -> dict[str, str]:
    """Declenche l'envoi d'une notification Discord.

    Appele par HA ou n'importe quel projet :
        POST /api/notify
        { "id": "notif_porte_entree" }

    Avec variables dynamiques (remplissent les {var:nom} du template) :
        { "id": "backup_done", "vars": { "vmid": "100", "duree": "2m34s" } }

    Chemin MACHINE : une clé par appareil avec le droit `notifications` est
    OBLIGATOIRE (`Authorization: Bearer bp_…` ou `X-API-Key`), vérifiée par le
    garde (`app/api/server.py`). Aucune lecture d'identité ici.
    """
    cle = getattr(request.state, "cle_api", None)
    if cle is not None:
        logger.info("/api/notify %s appelé par %s", payload.id, cle.nom)
    message = await send_notification(payload.id, payload.vars, source="api")
    if message is None:
        if await NotificationRepository().get_by_slug(payload.id) is None:
            await refus.noter(kind="send", slug=payload.id, raison="Aucune notification de ce nom",
                              chemin="/api/notify", qui=cle.nom if cle is not None else "")
            raise HTTPException(status_code=404, detail=f"Notification '{payload.id}' introuvable")
        # La notification existe mais Discord a refuse ou le salon a disparu :
        # 502 (et non plus 404) pour que l'appelant sache que ce n'est pas le nom.
        raise HTTPException(status_code=502, detail=f"Échec d'envoi de '{payload.id}' (voir Historique de BotPanel)")
    return {"status": "sent", "message_id": str(message.id)}
