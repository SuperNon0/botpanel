"""Rappels : une notification remise à plus tard (bouton Snooze).

Chaque rappel est en base (table `rappels`) jusqu'à son envoi : ni un redémarrage, ni une
coupure d'Internet ne le perd. Une heure passée pendant l'arrêt part au retour.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import time

from app.db.database import get_connection
from app.db.models import FormOption, FormQuestion
from app.db.repositories import NotificationRepository
from app.heures import PARIS

logger = logging.getLogger(__name__)

QUAND, OPTIONS, DISCRET = "quand", "options", "discret"     # questions et réponse du formulaire

# Discord ou Internet coupé à l'heure dite : nouveaux essais (en secondes), environ 4 h en tout.
ESSAIS = (60, 300, 900, 1800, 3600, 7200)

_taches: dict[int, asyncio.Task] = {}


# ----------------------------------------------------------------------
# Quand ?
# ----------------------------------------------------------------------
def echeance(choix: str, maintenant: dt.datetime) -> dt.datetime:
    """« 60 » : dans 60 minutes. « 20:00 » : la prochaine fois qu'il est 20 h."""
    if ":" not in choix:
        return dt.datetime.fromtimestamp(maintenant.timestamp() + 60 * int(choix), maintenant.tzinfo)
    heure, minute = map(int, choix.split(":"))
    quand = maintenant.replace(hour=heure, minute=minute, second=0, microsecond=0)
    return quand if quand > maintenant else quand + dt.timedelta(days=1)


def en_mots(choix: str, maintenant: dt.datetime) -> str:
    """« dans 1 h 30 », « ce soir à 20:00 », « demain matin à 9:00 »."""
    if ":" not in choix:
        heures, minutes = divmod(int(choix), 60)
        if not heures:
            return f"dans {minutes} minute{'s' if minutes > 1 else ''}"
        return f"dans {heures} h {minutes:02d}" if minutes else f"dans {heures} heure{'s' if heures > 1 else ''}"
    quand = echeance(choix, maintenant)
    if quand.date() == maintenant.date():
        jour = "ce soir" if quand.hour >= 18 else "aujourd'hui"
    else:
        jour = "demain matin" if quand.hour < 12 else "demain"
    return f"{jour} à {quand.hour}:{quand.minute:02d}"


def questions(choix: list[str]) -> list[FormQuestion]:
    """Le formulaire du Snooze, avec les heures dites au moment du clic."""
    maintenant = dt.datetime.now(PARIS)
    dits = [(c, en_mots(c, maintenant)) for c in choix]
    return [
        FormQuestion(name=QUAND, label="Quand ?", options=[
            FormOption(label=mots[0].upper() + mots[1:], value=c, default=i == 0) for i, (c, mots) in enumerate(dits)]),
        FormQuestion(name=OPTIONS, label="Options", type="checks", required=False, options=[
            FormOption(label="Rappeler sans sonner", value=DISCRET)]),
    ]


# ----------------------------------------------------------------------
# En attente, puis envoi
# ----------------------------------------------------------------------
async def programmer(notif_id: int, choix: str, variables: dict | None = None, *, discret: bool = False) -> str:
    """Note le rappel et l'attend. Renvoie quand il partira, en mots."""
    maintenant = dt.datetime.now(PARIS)
    quand = int(echeance(choix, maintenant).timestamp())
    async with get_connection() as db:
        cursor = await db.execute(
            "INSERT INTO rappels (notification_id, quand, discret, vars_json) VALUES (?, ?, ?, ?)",
            (notif_id, quand, int(discret),
             json.dumps(variables, ensure_ascii=False, default=str) if variables else None))
        await db.commit()
    _attendre(cursor.lastrowid, quand)
    return en_mots(choix, maintenant)


async def reprendre() -> None:
    """Au démarrage : les rappels encore en attente."""
    async with get_connection() as db:
        lignes = await db.execute_fetchall("SELECT id, quand FROM rappels")
    for ligne in lignes:
        if ligne["id"] not in _taches:
            _attendre(ligne["id"], ligne["quand"])
    if lignes:
        logger.info("%d rappel(s) en attente", len(lignes))


def _attendre(rappel_id: int, quand: int) -> None:
    tache = asyncio.create_task(_envoyer(rappel_id, quand), name=f"rappel:{rappel_id}")
    _taches[rappel_id] = tache
    tache.add_done_callback(lambda _: _taches.pop(rappel_id, None))


async def _envoyer(rappel_id: int, quand: int) -> None:
    await asyncio.sleep(max(0, quand - time.time()))
    for attente in (0, *ESSAIS):
        await asyncio.sleep(attente)
        if await _partir(rappel_id):
            break
    else:
        logger.error("Rappel %d abandonné : Discord n'a pas répondu pendant 4 h.", rappel_id)
    async with get_connection() as db:
        await db.execute("DELETE FROM rappels WHERE id = ?", (rappel_id,))
        await db.commit()


async def _partir(rappel_id: int) -> bool:
    """Envoie le rappel. True s'il n'y a plus rien à envoyer (parti, ou notification supprimée)."""
    from app.bot.client import bot                                  # imports tardifs (cycle)
    from app.bot.notifications import send_notification_object

    await bot.wait_until_ready()
    async with get_connection() as db:
        cursor = await db.execute("SELECT * FROM rappels WHERE id = ?", (rappel_id,))
        rappel = await cursor.fetchone()
    notif = await NotificationRepository().get_by_id(rappel["notification_id"]) if rappel else None
    if notif is None:
        return True
    if rappel["discret"]:
        notif = notif.model_copy(update={"importance": "discret"})
    variables = json.loads(rappel["vars_json"]) if rappel["vars_json"] else None
    return await send_notification_object(notif, variables, source="snooze") is not None
