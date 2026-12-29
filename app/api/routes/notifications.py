"""CRUD des notifications."""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app import notif_config

from app.db.models import Importance, Notification, NotificationIn, NotificationLigne, NotificationStats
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
    extras: list[str] = Field(default_factory=list, max_length=300)   # textes et images des blocs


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
        *(_r(t) for t in payload.extras),
    )
    noms, valeurs, extras = textes[5:5 + n], textes[5 + n:5 + 2 * n], textes[5 + 2 * n:]
    return {
        "ha_ok": bool(ha_ok),
        **dict(zip(("title", "message", "footer", "icon_url", "image_url"), textes)),
        "fields": [{"name": nom, "value_template": v} for nom, v in zip(noms, valeurs)],
        "extras": extras,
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


@router.get("/liste")
async def liste_des_notifications() -> list[NotificationLigne]:
    """Pour les listes et les suggestions du site : tout sauf le contenu des messages."""
    return await repo.lignes()


@router.get("/stats")
async def vie_des_notifications() -> dict[int, NotificationStats]:
    """Dernier envoi, nombre d'envois, clics et échecs de chaque notification : {id: {...}}."""
    return await repo.stats()


# ----------------------------------------------------------------------
# Modifier plusieurs notifications d'un coup : salon, couleur, groupe, importance.
# `apercu` dit ce qui changerait, sans rien enregistrer.
# ----------------------------------------------------------------------
class ModifLot(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=500)
    # Un champ absent (ou null) n'est pas touché.
    channel_id: Optional[str] = Field(default=None, pattern=r"^\d{1,32}$")
    forum: bool = False                 # channel_id est un forum
    post: Optional[str] = Field(default=None, max_length=100)   # post du forum, le même pour toutes
    color: Optional[int] = Field(default=None, ge=0, le=0xFFFFFF)
    list_group: Optional[str] = Field(default=None, max_length=64)   # "" : sans groupe
    importance: Optional[Importance] = None
    apercu: bool = False


def _destination_lot(n: Notification, lot: ModifLot) -> dict:
    """La nouvelle destination, en gardant ce qui a encore un sens (fil, nom du post)."""
    if lot.forum:
        nom = (lot.post or "").strip() or n.group_name or notif_config.nom_du_post(n.title, n.slug)
        return {"channel_id": lot.channel_id, "thread_mode": "forum", "group_name": nom[:100]}
    if n.thread_mode == "forum":        # un salon texte n'a pas de post : envoi direct
        return {"channel_id": lot.channel_id, "thread_mode": "none", "group_name": None}
    return {"channel_id": lot.channel_id}


def _changements_lot(n: Notification, lot: ModifLot) -> dict:
    """Les champs de `n` qui changeraient vraiment."""
    voulu = _destination_lot(n, lot) if lot.channel_id else {}
    if lot.color is not None:
        voulu["color"] = lot.color
    if lot.list_group is not None:
        voulu["list_group"] = lot.list_group.strip() or None
    if lot.importance is not None:
        voulu["importance"] = lot.importance
    return {champ: v for champ, v in voulu.items() if getattr(n, champ) != v}


@router.post("/lot")
async def modifier_lot(lot: ModifLot) -> dict:
    demandees = set(lot.ids)
    notifs = [n for n in await repo.list_all() if n.id in demandees]
    if len(notifs) != len(demandees):
        raise HTTPException(404, "Une de ces notifications n'existe plus : recharge la page.")
    changements = {n.id: c for n in notifs if (c := _changements_lot(n, lot))}
    if not lot.apercu:
        await repo.update_lot(changements)
    return {
        "modifiees": [
            {"id": n.id, "title": n.title, "avant": {c: getattr(n, c) for c in changements[n.id]},
             "apres": changements[n.id]}
            for n in notifs if n.id in changements
        ],
        "identiques": len(notifs) - len(changements),
    }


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


@router.get("/{notif_id}/valeurs")
async def valeurs_du_dernier_envoi(notif_id: int) -> dict:
    """Les {var:...} du dernier vrai envoi, pour remplir l'aperçu : {quand, valeurs}."""
    quand, valeurs = await repo.dernier_envoi(notif_id)
    return {"quand": quand, "valeurs": valeurs}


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
    """Envoie la notification pour test, avec les valeurs de son dernier vrai envoi."""
    from app.bot.notifications import send_notification

    notif = await repo.get_by_id(notif_id)
    if notif is None:
        raise HTTPException(404, "Notification introuvable")
    _, valeurs = await repo.dernier_envoi(notif_id)
    msg = await send_notification(notif.slug, valeurs, source="test")
    if msg is None:
        raise HTTPException(502, await _raison_echec())
    return {"status": "sent", "message_id": str(msg.id)}


class EssaiIn(NotificationIn):
    valeurs: dict[str, Any] = Field(default_factory=dict)   # les {var:...} montrées dans l'aperçu


@router.post("/preview", status_code=202)
async def preview_notification(
    payload: EssaiIn,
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
        id=existing.id if existing else 0, **payload.model_dump(exclude={"buttons", "valeurs"}), buttons=boutons,
    )

    msg = await send_notification_object(ephemeral, payload.valeurs, source="test")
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
