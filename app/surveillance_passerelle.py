"""Surveille la Passerelle de l'extérieur et prévient sur Discord quand elle tombe.

En panne, la Passerelle ne peut pas prévenir elle-même (21/12/2026 : disque plein,
erreur 502, aucune alerte). BotPanel ouvre donc chaque minute
https://super-nono.cc/sante par l'adresse publique (Cloudflare, tunnel, Authentik,
hub : tout le chemin) et envoie :
- passerelle_en_panne après 5 échecs de suite (une seule fois par panne ; les
  coupures plus courtes sont les mises à jour et la sauvegarde du matin) ;
- passerelle_retablie au retour, puis le début et la fin de la panne au hub
  (POST /api/botpanel/passerelle, signé comme les boutons webhook).
Un échec ne compte que si Discord répond (sinon c'est Internet ou BotPanel qui
est coupé). L'état est gardé en base : un redémarrage pendant la panne ne renvoie
pas l'alerte.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone

import httpx

from app.bot.notifications import send_notification
from app.bot.webhooks import SIGNATURE_HEADER, TIMESTAMP_HEADER, get_webhook_secret, sign
from app.db.repositories import NotificationRepository, SettingsRepository
from app.heures import PARIS

logger = logging.getLogger(__name__)

INTERVALLE_S = 60
ECHECS_AVANT_ALERTE = 5
# {"debut", "echecs", "alerte", "fin", "retour", "range"} pendant une panne, sinon {}
REGLAGE = "surveillance_passerelle"
TEMOIN = "https://discord.com/api/v10/gateway"
ENTETES = {"User-Agent": "BotPanel-Surveillance", "Accept": "application/json"}
EN_PANNE = "passerelle_en_panne"
RETABLIE = "passerelle_retablie"


def adresse() -> str:
    """Adresse publique du hub (jamais l'IP locale)."""
    return (os.environ.get("PASSERELLE_HUB_URL", "").strip() or "https://super-nono.cc").rstrip("/")


def _heure(iso: str) -> str:
    d = datetime.fromisoformat(iso).astimezone(PARIS)
    return f"{d:%d/%m} à {d.hour} h {d.minute:02d}"


def _duree(debut: str, fin: str) -> str:
    m = max(1, int((datetime.fromisoformat(fin) - datetime.fromisoformat(debut)).total_seconds() // 60))
    h, m = divmod(m, 60)
    if not h:
        return f"{m} min"
    return f"{h} h {m:02d}" if m else f"{h} h"


async def relever(client: httpx.AsyncClient) -> str:
    """Ce qui ne va pas, en français simple ; vide si la Passerelle répond."""
    try:
        r = await client.get(f"{adresse()}/sante")
    except httpx.TimeoutException:
        return "Elle ne répond pas (délai dépassé)."
    except httpx.HTTPError:
        return "Elle est injoignable."
    try:
        ok = r.status_code == 200 and r.json().get("ok") is True
    except (ValueError, AttributeError):
        ok = False
    return "" if ok else f"Elle répond avec une erreur ({r.status_code})."


async def internet_ok(client: httpx.AsyncClient) -> bool:
    """Discord répond-il ? Sinon c'est Internet (ou BotPanel) qui est coupé."""
    try:
        return (await client.get(TEMOIN)).status_code < 500
    except httpx.HTTPError:
        return False


async def _envoyer(slug: str, variables: dict) -> bool:
    if await NotificationRepository().get_by_slug(slug) is None:
        logger.warning("Surveillance de la Passerelle : la notification %s est à créer dans BotPanel.", slug)
        return False
    if await send_notification(slug, variables, source="surveillance") is None:
        logger.warning("Surveillance de la Passerelle : %s n'est pas partie, nouvel essai dans une minute.", slug)
        return False
    return True


async def _dire_au_hub(client: httpx.AsyncClient, debut: str, fin: str) -> bool:
    """Donne au hub le début et la fin de la panne. True = c'est fait (ou inutile d'insister)."""
    corps = json.dumps({"debut": debut, "fin": fin}).encode()
    ts = str(int(time.time()))
    try:
        r = await client.post(f"{adresse()}/api/botpanel/passerelle", content=corps, headers={
            **ENTETES, "Content-Type": "application/json", TIMESTAMP_HEADER: ts,
            SIGNATURE_HEADER: sign(await get_webhook_secret(), ts, corps)})
    except httpx.HTTPError:
        return False
    if r.status_code >= 400:
        logger.warning("Surveillance de la Passerelle : le hub a refusé le récit de la panne (%s).", r.status_code)
    return r.status_code < 500      # refusé (4xx) : inutile d'insister


async def passage(client: httpx.AsyncClient) -> None:
    """Un relevé. L'état est relu et gardé en base à chaque fois."""
    reglages = SettingsRepository()
    avant = await reglages.get(REGLAGE, {}) or {}
    e = dict(avant)
    maintenant = datetime.now(timezone.utc).isoformat(timespec="seconds")
    base = {"site": "Passerelle", "lien": adresse()}
    probleme = await relever(client)
    if probleme:
        if not await internet_ok(client):
            return                              # c'est Internet (ou BotPanel) qui est coupé
        if e.get("fin"):
            e = {}                              # retombée avant la fin du récit : une nouvelle panne
        e.setdefault("debut", maintenant)
        e["echecs"] = e.get("echecs", 0) + 1
        if e["echecs"] >= ECHECS_AVANT_ALERTE and not e.get("alerte"):
            e["alerte"] = await _envoyer(EN_PANNE, {
                **base, "probleme": probleme, "depuis": _heure(e["debut"]),
                "message": "La Passerelle ne répond plus : aucun site ne s'ouvre."})
    elif e:
        if e.get("echecs", 0) < ECHECS_AVANT_ALERTE:
            e = {}                              # petite coupure : rien à dire
        else:
            e.setdefault("fin", maintenant)
            if e.get("alerte") and not e.get("retour"):
                e["retour"] = await _envoyer(RETABLIE, {
                    **base, "depuis": _heure(e["debut"]), "duree": _duree(e["debut"], e["fin"]),
                    "message": "La Passerelle répond de nouveau."})
            if not e.get("range"):
                e["range"] = await _dire_au_hub(client, e["debut"], e["fin"])
            if e["range"] and (e.get("retour") or not e.get("alerte")):
                e = {}
    if e != avant:
        await reglages.set(REGLAGE, e)


async def surveiller() -> None:
    """Boucle de fond, lancée par app/main.py ; ne s'arrête jamais d'elle-même."""
    # Un seul client : en créer un relit tous les certificats (la boucle attendait à chaque minute).
    async with httpx.AsyncClient(timeout=15, follow_redirects=False, headers=ENTETES) as client:
        while True:
            await asyncio.sleep(INTERVALLE_S)
            try:
                await passage(client)
            except Exception:  # noqa: BLE001 : la surveillance ne s'arrête jamais
                logger.exception("Surveillance de la Passerelle")
