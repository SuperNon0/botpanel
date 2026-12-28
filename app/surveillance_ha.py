"""Prévient sur Discord quand Home Assistant ou un bloc de monitoring ne répond plus.

Même principe que la surveillance de la Passerelle, un relevé par minute :
- Home Assistant injoignable depuis 5 minutes : un message ; un autre au retour,
  avec la durée ;
- un bloc de monitoring actif en échec depuis 5 minutes (salon supprimé, permission
  retirée…) : pareil. Un échec dû à Discord lui-même n'est pas compté.

Le message : la notification du même nom si elle existe dans BotPanel (ha_en_panne,
ha_retabli, monitoring_en_panne, monitoring_retabli), sinon le texte de `PAR_DEFAUT`
dans le salon par défaut. Rien n'est créé tout seul dans la liste des notifications.
L'état est gardé en base : un redémarrage pendant une panne ne renvoie pas l'alerte.
Réglage : Paramètres → Général → « Prévenir en cas de panne ».
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.bot.notifications import send_notification_object
from app.config import settings
from app.db.models import Notification
from app.db.repositories import MonitoringRepository, NotificationRepository, SettingsRepository
from app.ha import ha_client
from app.surveillance_passerelle import ENTETES, _duree, _heure, internet_ok

logger = logging.getLogger(__name__)

INTERVALLE_S = 60
DELAI = timedelta(minutes=5)
# {"ha": {"debut", "alerte", "fin"}, "blocs": {"<id>": {…}}} pendant une panne, sinon {}
REGLAGE = "surveillance_ha"

PAR_DEFAUT: dict[str, dict] = {
    "ha_en_panne": {
        "title": "Home Assistant ne répond plus", "color": 0xEF4444,
        "message": "{var:probleme}\nDepuis le {var:depuis}. En attendant, les boutons, les commandes "
                   "et les valeurs en direct ne marchent pas.",
    },
    "ha_retabli": {
        "title": "Home Assistant répond de nouveau", "color": 0x4ADE80,
        "message": "La panne a duré {var:duree}, depuis le {var:depuis}.",
    },
    "monitoring_en_panne": {
        "title": "Monitoring « {var:bloc} » : plus de mise à jour", "color": 0xEF4444,
        "message": "{var:probleme}\nDepuis le {var:depuis}.",
    },
    "monitoring_retabli": {
        "title": "Monitoring « {var:bloc} » : de nouveau à jour", "color": 0x4ADE80,
        "message": "L'interruption a duré {var:duree}, depuis le {var:depuis}.",
    },
}


async def _envoyer(slug: str, variables: dict) -> bool:
    notif = await NotificationRepository().get_by_slug(slug)
    if notif is None:
        notif = Notification(id=0, slug=slug, channel_id=str(settings.discord_default_channel_id),
                             footer="BotPanel", **PAR_DEFAUT[slug])
    # use_groups : un vrai envoi (id 0 serait pris pour un essai).
    return await send_notification_object(notif, variables, source="surveillance", use_groups=True) is not None


async def _suivre(etat: dict, probleme: str, depuis: str | None, noms: tuple[str, str], variables: dict) -> dict:
    """Fait avancer l'état d'une panne ; {} quand il n'y a plus rien à suivre."""
    maintenant = datetime.now(timezone.utc)
    etat = {**etat}
    if probleme:
        etat.pop("fin", None)                   # retombé avant l'annonce du retour : même panne
        etat.setdefault("debut", depuis or maintenant.isoformat(timespec="seconds"))
        if not etat.get("alerte") and maintenant - datetime.fromisoformat(etat["debut"]) >= DELAI:
            etat["alerte"] = await _envoyer(noms[0], {
                **variables, "probleme": probleme, "depuis": _heure(etat["debut"])})
        return etat
    if etat.get("alerte") and not await _envoyer(noms[1], {
            **variables, "depuis": _heure(etat["debut"]),
            "duree": _duree(etat["debut"], etat.setdefault("fin", maintenant.isoformat(timespec="seconds")))}):
        return etat                             # pas parti : nouvel essai dans une minute
    return {}


async def _suivre_blocs(avant: dict) -> dict:
    from app.bot.monitoring import etats

    apres: dict = {}
    passages = etats()
    for bloc in await MonitoringRepository().list_all():
        etat = avant.get(str(bloc.id), {})
        passage = passages.get(bloc.id)
        if not bloc.enabled:
            continue                            # arrêté : plus rien à surveiller
        if passage is None or (not passage["ok"] and str(passage["detail"]).startswith("Discord")):
            suite = etat                        # pas encore passé, ou c'est Discord qui est en panne
        else:
            suite = await _suivre(etat, "" if passage["ok"] else passage["detail"] or "Raison inconnue.",
                                  passage.get("depuis"), ("monitoring_en_panne", "monitoring_retabli"),
                                  {"bloc": bloc.name})
        if suite:
            apres[str(bloc.id)] = suite
    return apres


async def passage() -> None:
    """Un relevé. L'état est relu et gardé en base à chaque fois."""
    reglages = SettingsRepository()
    avant = await reglages.get(REGLAGE, {}) or {}
    apres = {
        "ha": await _suivre(avant.get("ha") or {}, await ha_client.probleme(), None,
                            ("ha_en_panne", "ha_retabli"), {"lien": settings.ha_base_url}),
        "blocs": await _suivre_blocs(avant.get("blocs") or {}),
    }
    apres = {k: v for k, v in apres.items() if v}
    if apres != avant:
        await reglages.set(REGLAGE, apres)


async def active() -> bool:
    """Réglage « Prévenir en cas de panne » (oui par défaut)."""
    from app.kit import kit

    return bool(await asyncio.to_thread(kit.reglage, "alerte_panne"))


async def rien_a_dire() -> bool:
    """Tout va bien et aucune panne en cours : inutile de vérifier Internet."""
    from app.bot.monitoring import etats

    return (all(p["ok"] for p in etats().values()) and not await SettingsRepository().get(REGLAGE, {})
            and not await ha_client.probleme())


async def surveiller() -> None:
    """Boucle de fond, lancée par app/main.py ; ne s'arrête jamais d'elle-même."""
    while True:
        await asyncio.sleep(INTERVALLE_S)
        try:
            if not await active():
                if await SettingsRepository().get(REGLAGE, {}):
                    await SettingsRepository().set(REGLAGE, {})
                continue
            if await rien_a_dire():
                continue
            # Internet coupé : Discord est injoignable, un message ne partirait pas.
            async with httpx.AsyncClient(timeout=15, headers=ENTETES) as client:
                if not await internet_ok(client):
                    continue
            await passage()
        except Exception:  # noqa: BLE001 : la surveillance ne s'arrête jamais
            logger.exception("Surveillance de Home Assistant")
