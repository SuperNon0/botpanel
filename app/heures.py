"""Heures : la base garde de l'UTC (`datetime('now')`), les gens lisent leur heure.

`locale("2026-12-24 10:38:02")` → « 24/12/2026 11:38 » (fuseau du serveur, celui
qu'utilise déjà le pied des messages Discord).
"""
from __future__ import annotations

import datetime as dt


def locale(valeur: str | None, *, secondes: bool = False) -> str:
    if not valeur:
        return "—"
    try:
        d = dt.datetime.fromisoformat(str(valeur).strip().replace("Z", "+00:00"))
    except ValueError:
        return str(valeur)
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone().strftime("%d/%m/%Y %H:%M:%S" if secondes else "%d/%m/%Y %H:%M")
