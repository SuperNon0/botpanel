"""Route dashboard — statistiques aggregees pour la page d'accueil."""

from __future__ import annotations

import asyncio
import math

from fastapi import APIRouter

from app.bot.client import bot
from app.bot.monitoring import etats
from app.db.repositories import LogRepository, NotificationRepository
from app.db.repositories.monitoring import MonitoringRepository
from app.ha import ha_client

router = APIRouter()


@router.get("/stats")
async def dashboard_stats() -> dict:
    """Retourne les stats consolidees pour la page d'accueil."""
    bot_ready = bot.is_ready()
    # `latency` vaut NaN ou l'infini tant que le premier battement n'est pas revenu
    # (le JSON serait invalide) : on n'affiche rien dans ce cas.
    latence = bot.latency if bot_ready else math.nan
    bot_latency = round(latence * 1000, 1) if math.isfinite(latence) else None

    log_repo = LogRepository()
    # Tout en meme temps : Home Assistant (reseau) ne fait plus attendre la base.
    ha_ok, today, week_count, notif_count, blocks, daily = await asyncio.gather(
        ha_client.ping(), log_repo.stats_today(), log_repo.count_week(),
        NotificationRepository().count_all(), MonitoringRepository().list_all(),
        log_repo.daily_counts(7),
    )

    passages = etats()
    return {
        "bot_ready": bot_ready,
        "bot_latency_ms": bot_latency,
        "ha_ok": ha_ok,
        "sent_today": today["sent_ok"],
        "errors_today": today["sent_err"],
        "clicks_today": today["clicks"],
        "monitoring_total": len(blocks),
        "monitoring_enabled": sum(1 for b in blocks if b.enabled),
        # Blocs actifs dont la derniere mise a jour a rate.
        "monitoring_errors": sum(1 for b in blocks if b.enabled and not passages.get(b.id, {"ok": True})["ok"]),
        "notifications_total": notif_count,
        "activity_week": week_count,
        "daily": daily,
    }
