"""Qui est connecté, et les comptes (passerelle Authentik).

Plus de page de connexion ni de mot de passe dans BotPanel : Authentik connecte
la personne avant qu'elle n'arrive ici (voir app/passerelle.py).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app import passerelle as P

router = APIRouter()


class ActifPayload(BaseModel):
    actif: bool


@router.get("/me")
async def me(request: Request) -> dict:
    """La personne connectée (lue par le garde, clé de la passerelle vérifiée)."""
    u = P.utilisateur(request)
    compte = getattr(request.state, "compte", None)
    if u is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "email": u.email,
        "nom": u.nom,
        "groupes": u.groupes,
        "admin": bool(compte.admin) if compte else u.admin,
        "role": compte.role if compte else None,
        "deconnexion": P.LIEN_DECONNEXION,
        "mon_compte": P.LIEN_MON_COMPTE,
    }


def _admin(request: Request) -> None:
    compte = getattr(request.state, "compte", None)
    if compte is None or not compte.admin:
        raise HTTPException(403, "Réservé aux administrateurs.")


@router.get("/comptes")
async def comptes(request: Request) -> list[dict]:
    _admin(request)
    return await P.lister_comptes()


@router.post("/comptes/{compte_id}/actif")
async def regler_actif(compte_id: int, payload: ActifPayload, request: Request) -> dict:
    _admin(request)
    if compte_id == request.state.compte.id and not payload.actif:
        raise HTTPException(422, "Tu ne peux pas suspendre ton propre compte.")
    if not await P.regler_actif(compte_id, payload.actif):
        raise HTTPException(404, "Compte introuvable.")
    return {"ok": True}
