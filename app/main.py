"""Point d'entree : lance le bot Discord et l'API FastAPI ensemble.

Tous deux tournent dans la meme event loop asyncio afin de partager
l'instance `bot` et le client HA.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from contextlib import nullcontext

import uvicorn

from app import cles_api, log_buffer
from app.api.server import app
from app.bot.client import start_bot, stop_bot
from app.config import settings
from app.db.database import init_db
from app.ha import ha_client
from app import surveillance_ha, surveillance_passerelle

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    log_buffer.install()


async def _run_api() -> None:
    """Lance uvicorn dans la boucle courante (sans block)."""
    config = uvicorn.Config(
        app=app,
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
    server = uvicorn.Server(config)
    # Desactive la gestion des signaux par uvicorn (on la fait depuis main).
    server.capture_signals = nullcontext  # type: ignore[method-assign]
    await server.serve()


# Entretien quotidien : les passages de monitoring (une ligne par bloc a chaque
# cycle) ne sont gardes que quelques jours, sinon l'historique grossit sans fin.
MONITORING_JOURS_GARDES = 7
_ENTRETIEN_ATTENTE = 6 * 3600   # toutes les 6 heures


async def _entretien() -> None:
    from app.db.repositories import LogRepository

    while True:
        # Attente d'abord : rien a faire au demarrage, et un arret pendant l'attente
        # ne laisse aucune connexion a la base ouverte.
        await asyncio.sleep(_ENTRETIEN_ATTENTE)
        try:
            n = await LogRepository().purge_kind_older_than("monitoring", MONITORING_JOURS_GARDES)
            if n:
                logger.info("Entretien : %d passage(s) de monitoring de plus de %d jours retires.",
                            n, MONITORING_JOURS_GARDES)
        except Exception:  # noqa: BLE001 — l'entretien ne doit jamais arreter BotPanel
            logger.exception("Entretien de l'historique impossible")


# De la memoire a la base : les avertissements du serveur (journal_serveur), et moins
# souvent les appels des appareils (cles_api_appels).
_JOURNAL_ATTENTE = 5
_APPELS_ATTENTE = 300


async def _journal() -> None:
    while True:
        await asyncio.sleep(_JOURNAL_ATTENTE)
        await log_buffer.ecrire()


async def _ecrire_appels() -> None:
    try:
        await cles_api.ecrire_appels()
    except Exception:  # noqa: BLE001 — ils restent en memoire jusqu'au prochain passage
        logger.exception("Appels des appareils impossibles à enregistrer")


async def _appels() -> None:
    while True:
        await asyncio.sleep(_APPELS_ATTENTE)
        await _ecrire_appels()


async def _main() -> None:
    _configure_logging()
    await init_db()

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _request_stop() -> None:
        logger.info("Signal recu, arret en cours...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_stop)
        except NotImplementedError:
            # Windows ne supporte pas add_signal_handler
            pass

    async def run_bot() -> None:
        try:
            await start_bot()
        except Exception:
            logger.exception("Discord indisponible : le panneau et l’API restent accessibles.")

    api_task = asyncio.create_task(_run_api(), name="api")
    stop_task = asyncio.create_task(stop_event.wait(), name="stop")
    entretien_task = asyncio.create_task(_entretien(), name="entretien")
    journal_task = asyncio.create_task(_journal(), name="journal")
    appels_task = asyncio.create_task(_appels(), name="appels")
    bot_task = asyncio.create_task(run_bot(), name="bot") if settings.is_configured else None
    garde_tasks = [
        asyncio.create_task(surveillance_passerelle.surveiller(), name="surveillance-passerelle"),
        asyncio.create_task(surveillance_ha.surveiller(), name="surveillance-ha"),
    ] if settings.is_configured else []
    if bot_task is None:
        logger.warning("Configuration incomplète : assistant disponible sur /setup.")

    try:
        done, _ = await asyncio.wait([api_task, stop_task], return_when=asyncio.FIRST_COMPLETED)
        if api_task in done:
            await api_task
            if not stop_event.is_set():
                raise RuntimeError("Le serveur HTTP s’est arrêté de façon inattendue.")
    finally:
        logger.info("Arrêt des services…")
        tasks = [api_task, stop_task, entretien_task, journal_task, appels_task, *garde_tasks]
        if bot_task is not None:
            tasks.append(bot_task)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await stop_bot()
        finally:
            await ha_client.close()
            await _ecrire_appels()
            await log_buffer.ecrire()   # rien ne se perd a l'arret


def main() -> None:
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
