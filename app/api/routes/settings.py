"""Settings globaux : presets de couleurs, channels et threads Discord."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from app.db.models import ChannelPreset, ColorPreset, NotificationThread
from app.db.repositories import SettingsRepository, ThreadRepository

router = APIRouter()
repo = SettingsRepository()
thread_repo = ThreadRepository()


@router.get("/colors", response_model=list[ColorPreset])
async def get_color_presets() -> list[ColorPreset]:
    raw = await repo.get_color_presets()
    return [ColorPreset(**c) for c in raw]


@router.put("/colors", response_model=list[ColorPreset])
async def set_color_presets(payload: list[ColorPreset]) -> list[ColorPreset]:
    await repo.set("color_presets", [c.model_dump() for c in payload])
    return payload


@router.post("/colors", response_model=list[ColorPreset], status_code=201)
async def add_color_preset(payload: ColorPreset) -> list[ColorPreset]:
    """Ajoute un preset (depuis un editeur). Un preset du meme nom est remplace."""
    raw = [c for c in await repo.get_color_presets() if c.get("name") != payload.name]
    raw.append(payload.model_dump())
    await repo.set("color_presets", raw)
    return [ColorPreset(**c) for c in raw]


@router.get("/channels", response_model=list[ChannelPreset])
async def get_channel_presets() -> list[ChannelPreset]:
    raw = await repo.get_channel_presets()
    return [ChannelPreset(**c) for c in raw]


@router.put("/channels", response_model=list[ChannelPreset])
async def set_channel_presets(payload: list[ChannelPreset]) -> list[ChannelPreset]:
    await repo.set("channel_presets", [c.model_dump() for c in payload])
    return payload


@router.get("/home-url")
async def get_home_url() -> dict:
    """Adresse de la page d'accueil (réglage « page_accueil » du kit, Paramètres → Général)."""
    from app.kit import lire_page_accueil
    return {"url": await lire_page_accueil()}


@router.put("/home-url")
async def set_home_url(payload: dict) -> dict:
    from app.kit import regler_page_accueil
    try:
        url = await regler_page_accueil(str(payload.get("url", "")))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"url": url}


# ----------------------------------------------------------------------
# Integration : diagnostic Home Assistant + salon par defaut de la Passerelle
# ----------------------------------------------------------------------
@router.get("/integration")
async def get_integration() -> dict:
    """Etat de l'integration : HA joignable, version de l'API machine, salon de la Passerelle."""
    from app.ha import ha_client
    from app.api.routes.integration import SALON_PASSERELLE, VERSION

    try:
        ha_ok = await ha_client.ping()
    except Exception:  # noqa: BLE001
        ha_ok = False
    return {
        "ha_reachable": bool(ha_ok),
        "version": VERSION,
        "salon_passerelle": str(await repo.get(SALON_PASSERELLE, "") or ""),
    }


@router.put("/passerelle-salon")
async def set_passerelle_channel(payload: dict) -> dict:
    """Salon des notifications créées par la Passerelle quand elle n'en donne pas."""
    from app.api.routes.integration import SALON_PASSERELLE

    salon = str(payload.get("channel_id") or "").strip()
    if salon and not salon.isdigit():
        raise HTTPException(422, "Choisis un salon dans la liste.")
    await repo.set(SALON_PASSERELLE, salon)
    return {"channel_id": salon}


# ----------------------------------------------------------------------
# Boutons webhook : secret de signature (X-BotPanel-Signature)
# ----------------------------------------------------------------------
@router.get("/webhook-secret")
async def get_webhook_secret_route() -> dict:
    from app.bot.webhooks import get_webhook_secret
    return {"secret": await get_webhook_secret()}


@router.post("/webhook-secret/regenerate")
async def regenerate_webhook_secret_route() -> dict:
    from app.bot.webhooks import regenerate_webhook_secret
    return {"secret": await regenerate_webhook_secret()}


@router.get("/threads", response_model=list[NotificationThread])
async def get_threads() -> list[NotificationThread]:
    return await thread_repo.list_all()


@router.delete("/threads/{entry_id}", status_code=204, response_class=Response)
async def delete_thread(entry_id: int) -> Response:
    ok = await thread_repo.delete(entry_id)
    if not ok:
        raise HTTPException(404, "Thread introuvable")
    return Response(status_code=204)
