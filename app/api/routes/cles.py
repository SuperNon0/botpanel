"""Appareils connectés : les clés API par appareil (Paramètres → Intégrations).

Réservé aux admins (garde de `app/api/server.py`). Une clé en clair n'est rendue
QU'UNE fois : à la création et à la régénération.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app import cles_api

router = APIRouter()


class CleIn(BaseModel):
    nom: str = Field(..., max_length=60)
    droits: list[str] = Field(default_factory=list)


class CleChange(BaseModel):
    nom: str | None = Field(default=None, max_length=60)
    droits: list[str] | None = None


@router.get("")
async def lister() -> dict:
    return {"cles": await cles_api.lister(), "droits": [
        {"id": d, "titre": cles_api.TITRES_DROITS[d]} for d in cles_api.DROITS
    ], "limite": cles_api.LIMITE_PAR_MINUTE}


@router.post("", status_code=201)
async def creer(payload: CleIn) -> dict:
    try:
        cle, fiche = await cles_api.creer(payload.nom, payload.droits)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"cle": cle, "fiche": fiche}


@router.get("/{cle_id}/appels")
async def appels(cle_id: int, n: int = 10) -> dict:
    fiche = await cles_api.lire(cle_id)
    if fiche is None:
        raise HTTPException(404, "Appareil introuvable.")
    return {"fiche": fiche, "appels": await cles_api.appels(cle_id, n)}


@router.put("/{cle_id}")
async def modifier(cle_id: int, payload: CleChange) -> dict:
    if await cles_api.lire(cle_id) is None:
        raise HTTPException(404, "Appareil introuvable.")
    try:
        return {"fiche": await cles_api.modifier(cle_id, payload.nom, payload.droits)}
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.post("/{cle_id}/regenerer")
async def regenerer(cle_id: int) -> dict:
    r = await cles_api.regenerer(cle_id)
    if r is None:
        raise HTTPException(404, "Appareil introuvable.")
    cle, fiche = r
    return {"cle": cle, "fiche": fiche}


@router.post("/{cle_id}/revoquer")
async def revoquer(cle_id: int) -> dict:
    if not await cles_api.revoquer(cle_id):
        raise HTTPException(404, "Appareil introuvable.")
    return {"ok": True}


@router.delete("/{cle_id}", status_code=204, response_class=Response)
async def supprimer(cle_id: int) -> Response:
    if not await cles_api.supprimer(cle_id):
        raise HTTPException(404, "Appareil introuvable.")
    return Response(status_code=204)
