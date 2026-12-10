"""Mes données : export / import de toute la configuration de BotPanel.

Branché sur le module commun « Mes données » du kit (`app/kit.py`,
`kit.donnees(exporter, importer)`) : Paramètres → Mes données, et le panel.
Le fichier est au format commun `botpanel-export/1` :
    {"format": "botpanel-export/1", "site": "botpanel", "version", "date",
     "donnees": {"tables": {notifications: [...], ...}}}
Les anciens fichiers de BotPanel ({"format": "botpanel-export/1", "tables": {...}})
se lisent toujours (voir `ancien_vers_commun`).

Les journaux (historique), les clés par appareil et les états runtime Discord
(threads/posts) ne sont PAS exportés : ce sont des données propres à une instance.
"""

from __future__ import annotations

import logging

import json

from app.db.database import get_connection

logger = logging.getLogger(__name__)

# Tables exportees, dans un ordre qui respecte les cles etrangeres a l'import
# (les notifications avant leurs boutons/fields).
EXPORT_TABLES: list[str] = [
    "notifications",
    "notification_buttons",
    "notification_fields",
    "slash_commands",
    "monitoring_blocks",
    "settings",
]

EXPORT_FORMAT = "botpanel-export/1"


async def _table_columns(db, table: str) -> list[str]:
    cursor = await db.execute(f"PRAGMA table_info({table})")
    rows = await cursor.fetchall()
    return [r["name"] for r in rows]


TITRES = {
    "notifications": "notification(s)",
    "slash_commands": "commande(s)",
    "monitoring_blocks": "bloc(s) de monitoring",
    "settings": "réglage(s)",
}
# Réglages propres à cette instance : jamais remplacés par un import.
_REGLAGES_GARDES = ("cles_api_reprise_faite",)


async def exporter_tables() -> dict:
    """{"tables": {table: [lignes]}} : toute la configuration."""
    data: dict[str, list[dict]] = {}
    async with get_connection() as db:
        for table in EXPORT_TABLES:
            try:
                rows = await db.execute_fetchall(f"SELECT * FROM {table}")
                data[table] = [dict(r) for r in rows]
            except Exception as exc:  # noqa: BLE001 — table absente sur vieille base
                logger.warning("Export : table %s ignoree (%s)", table, exc)
                data[table] = []
    data["settings"] = [r for r in data.get("settings", []) if r.get("key") not in _REGLAGES_GARDES]
    return {"tables": data}


def verifier_tables(donnees) -> dict:
    """Les tables du fichier, vérifiées ; ValueError (phrase lisible) sinon."""
    tables = donnees.get("tables") if isinstance(donnees, dict) else None
    if not isinstance(tables, dict):
        raise ValueError("Ce fichier ne contient pas de configuration BotPanel lisible.")
    for table in EXPORT_TABLES:
        if not isinstance(tables.get(table) or [], list):
            raise ValueError(f"La partie « {table} » du fichier est illisible.")
    return tables


def resume(tables: dict) -> str:
    morceaux = [f"{len(tables.get(t) or [])} {titre}" for t, titre in TITRES.items()]
    return ", ".join(morceaux)


async def importer_tables(tables: dict) -> dict[str, int]:
    """Remplace toute la configuration par celle du fichier (une seule transaction)."""
    imported: dict[str, int] = {}
    async with get_connection() as db:
        try:
            for table in reversed(EXPORT_TABLES):
                if table == "settings":
                    await db.execute(
                        f"DELETE FROM settings WHERE key NOT IN ({', '.join('?' for _ in _REGLAGES_GARDES)})",
                        _REGLAGES_GARDES,
                    )
                else:
                    await db.execute(f"DELETE FROM {table}")
            for table in EXPORT_TABLES:
                rows = tables.get(table) or []
                valid_cols = set(await _table_columns(db, table))
                count = 0
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    if table == "settings" and row.get("key") in _REGLAGES_GARDES + ("integration_api_key",):
                        continue
                    # Sur une nouvelle instance, l'ID de message Discord n'a plus
                    # de sens : le bot recreera le message de monitoring.
                    if table == "monitoring_blocks":
                        row = {**row, "message_id": None}
                    cols = [c for c in row.keys() if c in valid_cols]
                    if not cols:
                        continue
                    await db.execute(
                        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                        [row[c] for c in cols],
                    )
                    count += 1
                imported[table] = count
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    logger.info("Import effectue : %s", imported)
    return imported


def ancien_vers_commun(corps: bytes) -> bytes:
    """Corps de POST /api/commun/donnees/import : un ancien export BotPanel
    ({"format": "botpanel-export/1", "tables": {...}}, sans "donnees") est remis
    au format commun, pour que le kit le lise. Tout le reste passe tel quel."""
    try:
        d = json.loads(corps or b"{}")
    except ValueError:
        return corps
    fichier = d.get("donnees") if isinstance(d, dict) else None
    if (isinstance(fichier, dict) and fichier.get("format") == EXPORT_FORMAT
            and "tables" in fichier and "donnees" not in fichier):
        d["donnees"] = {"format": EXPORT_FORMAT, "site": "botpanel", "donnees": {"tables": fichier["tables"]}}
        return json.dumps(d, ensure_ascii=False).encode()
    return corps
