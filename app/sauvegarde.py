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
# Réglages propres à cette instance : ni exportés, ni remplacés par un import.
_REGLAGES_GARDES = ("cles_api_reprise_faite", "surveillance_passerelle", "surveillance_ha")
# Le secret des webhooks est connu des autres sites : un fichier qui l'a le remet en
# place (restauration), un fichier qui ne l'a pas ne doit pas l'effacer.
_SECRET_WEBHOOK = "webhook_secret"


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
    gardes = list(_REGLAGES_GARDES)
    if not any(isinstance(r, dict) and r.get("key") == _SECRET_WEBHOOK for r in tables.get("settings") or []):
        gardes.append(_SECRET_WEBHOOK)
    async with get_connection() as db:
        # Les messages Discord déjà épinglés ici : si le fichier vient de cette même
        # instance, chaque bloc retrouve le sien (sinon un second message serait posté).
        en_place = {
            r["id"]: r for r in await db.execute_fetchall(
                "SELECT id, channel_id, message_id, message_channel_id FROM monitoring_blocks "
                "WHERE message_id IS NOT NULL")
        }
        # Les compteurs et les valeurs du dernier envoi partent avec leur notification :
        # remis après l'import pour celles qui reviennent (même id, même slug).
        vecu = {
            table: [dict(r) for r in await db.execute_fetchall(
                f"SELECT s.*, n.slug FROM {table} s JOIN notifications n ON n.id = s.notification_id")]
            for table in ("notification_stats", "notification_valeurs")
        }
        try:
            for table in reversed(EXPORT_TABLES):
                if table == "settings":
                    await db.execute(
                        f"DELETE FROM settings WHERE key NOT IN ({', '.join('?' for _ in gardes)})",
                        gardes,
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
                    if table == "monitoring_blocks":
                        ici = en_place.get(row.get("id"))
                        meme = ici is not None and ici["message_id"] == row.get("message_id")
                        # Sur une autre instance, l'id du message n'a plus de sens :
                        # le bot en postera un nouveau.
                        row = {**row, "message_id": ici["message_id"] if meme else None,
                               "message_channel_id": ici["message_channel_id"] if meme else None}
                    cols = [c for c in row.keys() if c in valid_cols]
                    if not cols:
                        continue
                    await db.execute(
                        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
                        [row[c] for c in cols],
                    )
                    count += 1
                imported[table] = count
            for table, lignes in vecu.items():
                for ligne in lignes:
                    cols = [c for c in ligne if c != "slug"]
                    await db.execute(
                        f"INSERT INTO {table} ({', '.join(cols)}) SELECT {', '.join(f':{c}' for c in cols)} "
                        "FROM notifications WHERE id = :notification_id AND slug = :slug", ligne)
            await db.commit()
        except Exception:
            await db.rollback()
            raise
    logger.info("Import effectué : %s", imported)
    await _appliquer_sur_discord()
    return imported


async def _appliquer_sur_discord() -> None:
    """Après un import : relance les blocs de monitoring et renvoie les commandes
    slash à Discord (avant, il fallait redémarrer BotPanel)."""
    from app.bot.client import bot
    from app.bot.monitoring import start_monitoring_tasks
    from app.bot.slash_sync import sync_slash_commands

    if not bot.is_ready():
        return      # le bot fera tout cela en se connectant
    try:
        await start_monitoring_tasks(bot)
        await sync_slash_commands(bot)
    except Exception:  # noqa: BLE001 — l'import, lui, est bien fait
        logger.exception("Import fait, mais Discord n'a pas pu être mis à jour")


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
