"""Journal du serveur : les avertissements et erreurs, gardés en base.

Un handler `logging` reçoit chaque message de niveau WARNING et plus. Il ne fait
que le poser dans une file en mémoire (il peut être appelé depuis n'importe quel
fil, et ne doit jamais ralentir ni casser l'app) ; `ecrire()` la vide dans la table
`journal_serveur`, toutes les quelques secondes (`app/main.py`) et avant chaque
lecture. Ainsi rien n'est perdu au redémarrage.

- un message identique revu dans les 24 h ne fait qu'augmenter son compteur ;
- 500 lignes au plus, les plus anciennes partent les premières.

Lu par l'outil MCP `list_errors`, pour que Claude voie les erreurs sans accès au
journal système.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from collections import deque

LIGNES_GARDEES = 500
_FILE_MAX = 1000        # si la base est bloquée, on garde les plus récents

_file: deque[dict] = deque(maxlen=_FILE_MAX)
_verrou = threading.Lock()


class _JournalHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage()
            if record.exc_info and record.exc_info[1] is not None:
                msg = f"{msg} — {type(record.exc_info[1]).__name__}: {record.exc_info[1]}"
            quand = dt.datetime.fromtimestamp(record.created, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            with _verrou:
                _file.append({"quand": quand, "niveau": record.levelname,
                              "source": record.name, "message": msg[:1000]})
        except Exception:  # noqa: BLE001 — ne jamais casser le logging
            pass


_handler = _JournalHandler(level=logging.WARNING)


def install() -> None:
    """Branche le handler sur le logger racine (idempotent)."""
    root = logging.getLogger()
    if _handler not in root.handlers:
        root.addHandler(_handler)


async def ecrire() -> int:
    """Vide la file en base. Rend le nombre de messages écrits."""
    from app.db.database import get_connection

    with _verrou:
        lot = list(_file)
        _file.clear()
    if not lot:
        return 0
    try:
        async with get_connection() as db:
            for m in lot:
                cur = await db.execute(
                    "UPDATE journal_serveur SET fois = fois + 1, dernier = ? WHERE id = ("
                    "SELECT id FROM journal_serveur WHERE niveau = ? AND source = ? AND message = ? "
                    "AND dernier >= datetime(?, '-1 day') ORDER BY id DESC LIMIT 1)",
                    (m["quand"], m["niveau"], m["source"], m["message"], m["quand"]),
                )
                if cur.rowcount == 0:
                    await db.execute(
                        "INSERT INTO journal_serveur (premier, dernier, niveau, source, message) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (m["quand"], m["quand"], m["niveau"], m["source"], m["message"]),
                    )
            await db.execute(
                "DELETE FROM journal_serveur WHERE id NOT IN "
                "(SELECT id FROM journal_serveur ORDER BY dernier DESC, id DESC LIMIT ?)",
                (LIGNES_GARDEES,),
            )
            await db.commit()
    except BaseException as exc:  # base occupée, ou arrêt en cours : on remet la file
        with _verrou:
            _file.extendleft(reversed(lot))
        if isinstance(exc, Exception):
            return 0
        raise
    return len(lot)


async def recent(limit: int = 50) -> list[dict]:
    """Les `limit` derniers messages, du plus récent au plus ancien (heures UTC)."""
    from app.db.database import get_connection

    await ecrire()
    async with get_connection() as db:
        lignes = await db.execute_fetchall(
            "SELECT premier, dernier, niveau, source, message, fois FROM journal_serveur "
            "ORDER BY dernier DESC, id DESC LIMIT ?", (int(limit),),
        )
    return [dict(r) for r in lignes]
