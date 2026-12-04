"""Endpoint appele par Home Assistant via rest_command.

HA fait un POST /api/notify avec un payload { "id": "<slug>" } pour declencher
l'envoi de la notification correspondante.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app import passerelle as P
from app.bot.notifications import send_notification

logger = logging.getLogger(__name__)
router = APIRouter()


class NotifyPayload(BaseModel):
    id: str  # slug de la notification
    # Variables dynamiques optionnelles : remplissent les {var:nom} du template.
    # Ex: {"vmid": "100", "duree": "2m34s"}
    vars: Optional[dict] = None


def _jeton_requis() -> bool:
    """NOTIFY_JETON_REQUIS=1 : /api/notify refuse les appels sans jeton SERVICE_JETONS."""
    return os.environ.get("NOTIFY_JETON_REQUIS", "").strip() == "1"


@router.post("/notify")
async def notify(payload: NotifyPayload, request: Request) -> dict[str, str]:
    """Declenche l'envoi d'une notification Discord.

    Appele par HA ou n'importe quel projet :
        POST /api/notify
        { "id": "notif_porte_entree" }

    Avec variables dynamiques (remplissent les {var:nom} du template) :
        { "id": "backup_done", "vars": { "vmid": "100", "duree": "2m34s" } }

    Chemin MACHINE ouvert sans connexion (hub, autres sites, HA, Proxmox) : il ne
    fait que déclencher une notification existante. Un jeton SERVICE_JETONS
    (`Authorization: Bearer …`) est accepté et noté ; il devient obligatoire avec
    NOTIFY_JETON_REQUIS=1. Aucune lecture d'identité ici.
    """
    appelant = P.machine(request)
    if appelant is None and _jeton_requis():
        raise HTTPException(status_code=401, detail="Jeton manquant ou invalide.")
    if appelant:
        logger.info("/api/notify %s appelé par %s", payload.id, appelant)
    message = await send_notification(payload.id, payload.vars, source="api")
    if message is None:
        raise HTTPException(status_code=404, detail=f"Notification '{payload.id}' introuvable ou echec d'envoi")
    return {"status": "sent", "message_id": str(message.id)}
