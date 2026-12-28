"""Repository des logs (envois de notifications + clics de boutons)."""

from __future__ import annotations

import json
from typing import Optional

from app.db.database import get_connection
from app.db.models import NotificationLog


# Ce qui compte comme une erreur, partout pareil : tout echec, sauf le monitoring
# (son etat se lit dans sa propre page).
_ERREUR = "success = 0 AND kind != 'monitoring'"

# Un journal de sauvegarde peut faire des pages : Discord n'en montre que 4096 caracteres.
_VALEUR_MAX = 6000


def _valeurs_json(valeurs: dict) -> str:
    def court(v):
        return [court(x) for x in v[:25]] if isinstance(v, list) else v[:_VALEUR_MAX] if isinstance(v, str) else v
    return json.dumps({k: court(v) for k, v in valeurs.items()}, ensure_ascii=False, default=str)


class LogRepository:
    """Une ligne par evenement. Seul le detail d'un refus repete est reecrit
    (`app/refus.py` : un meme appel tient sur une ligne par heure)."""

    async def set_detail(self, log_id: int, detail: str) -> None:
        async with get_connection() as db:
            await db.execute("UPDATE notification_logs SET detail = ? WHERE id = ?", (detail[:300], log_id))
            await db.commit()

    async def add(
        self,
        *,
        kind: str,
        notification_id: Optional[int] = None,
        notification_slug: Optional[str] = None,
        channel_id: Optional[str] = None,
        message_id: Optional[str] = None,
        user_id: Optional[str] = None,
        user_name: Optional[str] = None,
        button_label: Optional[str] = None,
        detail: Optional[str] = None,
        source: Optional[str] = None,
        success: bool = True,
        valeurs: Optional[dict] = None,
    ) -> int:
        """`valeurs` : les {var:...} de cet envoi, gardees si c'est un vrai envoi reussi."""
        async with get_connection() as db:
            cursor = await db.execute(
                """
                INSERT INTO notification_logs (
                    notification_id, notification_slug, channel_id, message_id,
                    kind, user_id, user_name, button_label, detail, source, success
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    notification_id, notification_slug, channel_id, message_id,
                    kind, user_id, user_name, button_label, detail, source, int(success),
                ),
            )
            log_id = cursor.lastrowid
            if notification_id and source != "test":
                await self._compter(db, notification_id, log_id, kind, success)
                if valeurs and success:
                    await db.execute(
                        """
                        INSERT OR REPLACE INTO notification_valeurs (notification_id, vars_json, envoye_le)
                        SELECT n.id, ?, l.created_at FROM notifications n, notification_logs l
                        WHERE n.id = ? AND l.id = ?
                        """,
                        (_valeurs_json(valeurs), notification_id, log_id),
                    )
            await db.commit()
            return log_id

    async def _compter(self, db, notification_id: int, log_id: int, kind: str, success: bool) -> None:
        """Tient les compteurs de la notification (`NotificationStats`)."""
        if kind == "send":
            nombre, date = ("envois", "dernier_envoi") if success else ("echecs", "dernier_echec")
        elif kind in ("button", "snooze", "delete"):
            nombre, date = "clics", "dernier_clic"
        else:
            return
        # Rien si la notification a ete supprimee entre-temps (clic sur un vieux message).
        await db.execute(
            f"""
            INSERT INTO notification_stats (notification_id, {nombre}, {date})
            SELECT n.id, 1, l.created_at FROM notifications n, notification_logs l
            WHERE n.id = ? AND l.id = ?
            ON CONFLICT(notification_id) DO UPDATE
               SET {nombre} = {nombre} + 1, {date} = excluded.{date}
            """,
            (notification_id, log_id),
        )

    async def envois_depuis(self, jours: int, ids: Optional[list[int]] = None, limite: int = 200) -> list[NotificationLog]:
        """Les vrais envois des derniers jours (essais exclus), du plus recent au plus ancien ;
        `ids` : seulement ceux de ces notifications."""
        filtre = "" if ids is None else f"AND notification_id IN ({', '.join('?' for _ in ids)})"
        async with get_connection() as db:
            rows = await db.execute_fetchall(
                f"""
                SELECT * FROM notification_logs
                WHERE kind = 'send' AND COALESCE(source, '') != 'test' AND created_at >= datetime('now', ?) {filtre}
                ORDER BY id DESC LIMIT ?
                """,
                (f"-{jours} days", *(ids or ()), limite),
            )
        return [NotificationLog(**dict(r)) for r in rows]

    async def list_recent(
        self,
        *,
        limit: int = 200,
        kind: Optional[str] = None,
        notification_id: Optional[int] = None,
        success: Optional[bool] = None,
        sauf_monitoring_ok: bool = False,
        avant_id: Optional[int] = None,
    ) -> list[NotificationLog]:
        """Les lignes les plus recentes.

        `sauf_monitoring_ok` : sans les passages de monitoring reussis (avant la 2.4.0,
        chacun faisait une ligne). `avant_id` : la suite d'une liste deja affichee.
        """
        clauses: list[str] = []
        params: list = []
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if sauf_monitoring_ok:
            clauses.append("NOT (kind = 'monitoring' AND success = 1 AND detail IS NULL)")
        if avant_id is not None:
            clauses.append("id < ?")
            params.append(avant_id)
        if notification_id is not None:
            clauses.append("notification_id = ?")
            params.append(notification_id)
        if success is not None:
            clauses.append("success = ?")
            params.append(int(success))
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)

        async with get_connection() as db:
            cursor = await db.execute(
                f"""
                SELECT * FROM notification_logs
                {where}
                ORDER BY id DESC
                LIMIT ?
                """,
                params,
            )
            rows = await cursor.fetchall()

        return [NotificationLog(**dict(row)) for row in rows]

    async def stats_today(self) -> dict:
        """Compte les envois/erreurs/clics depuis minuit, heure du serveur.

        Avant, la journee commencait a minuit UTC : 1 h ou 2 h du matin en France.
        """
        async with get_connection() as db:
            cursor = await db.execute(
                f"""
                SELECT
                    SUM(CASE WHEN kind='send'  AND success=1 THEN 1 ELSE 0 END),
                    SUM(CASE WHEN {_ERREUR} THEN 1 ELSE 0 END),
                    SUM(CASE WHEN kind IN ('button','snooze','delete','command') THEN 1 ELSE 0 END)
                FROM notification_logs
                WHERE created_at >= datetime('now', 'localtime', 'start of day', 'utc')
                """
            )
            row = await cursor.fetchone()
            return {
                "sent_ok": row[0] or 0,
                "sent_err": row[1] or 0,
                "clicks": row[2] or 0,
            }

    async def count_sends_total(self) -> int:
        """Nombre total d'envois reussis (kind='send', success=1)."""
        async with get_connection() as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM notification_logs WHERE kind='send' AND success=1"
            )
            row = await cursor.fetchone()
            return row[0] or 0

    async def last_send(self) -> Optional[dict]:
        """Dernier envoi reussi : {slug, created_at, source} ou None."""
        async with get_connection() as db:
            cursor = await db.execute(
                """
                SELECT notification_slug, created_at, source
                FROM notification_logs
                WHERE kind='send' AND success=1
                ORDER BY id DESC LIMIT 1
                """
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            return {"slug": row[0], "created_at": row[1], "source": row[2]}

    async def count_week(self) -> int:
        """Compte les evenements des 7 derniers jours (hors passages de monitoring)."""
        async with get_connection() as db:
            cursor = await db.execute(
                "SELECT COUNT(*) FROM notification_logs "
                "WHERE created_at >= datetime('now', '-7 days') AND kind != 'monitoring'"
            )
            row = await cursor.fetchone()
            return row[0] or 0

    async def daily_counts(self, days: int = 7) -> list[dict]:
        """Envois reussis et erreurs par jour (heure du serveur) sur les N derniers jours."""
        async with get_connection() as db:
            cursor = await db.execute(
                f"""
                SELECT date(created_at, 'localtime') as day,
                       SUM(CASE WHEN kind='send' AND success=1 THEN 1 ELSE 0 END) as sent,
                       SUM(CASE WHEN {_ERREUR} THEN 1 ELSE 0 END) as errors
                FROM notification_logs
                WHERE created_at >= datetime('now', 'localtime', 'start of day', ?, 'utc')
                GROUP BY day
                ORDER BY day ASC
                """,
                (f"-{int(days) - 1} days",),
            )
            rows = await cursor.fetchall()
            by_day = {row["day"]: {"sent": row["sent"], "errors": row["errors"]} for row in rows}

        import datetime
        result = []
        today = datetime.date.today()
        for i in range(days - 1, -1, -1):
            d = str(today - datetime.timedelta(days=i))
            v = by_day.get(d, {"sent": 0, "errors": 0})
            result.append({"day": d, "sent": v["sent"], "errors": v["errors"]})
        return result

    async def purge_kind_older_than(self, kind: str, days: int) -> int:
        """Supprime les lignes d'un type plus vieilles que `days` jours."""
        async with get_connection() as db:
            cursor = await db.execute(
                "DELETE FROM notification_logs WHERE kind = ? AND created_at < datetime('now', ?)",
                (kind, f"-{int(days)} days"),
            )
            await db.commit()
            return cursor.rowcount or 0

    async def purge_older_than(self, days: int) -> int:
        async with get_connection() as db:
            cursor = await db.execute(
                "DELETE FROM notification_logs WHERE created_at < datetime('now', ?)",
                (f"-{int(days)} days",),
            )
            await db.commit()
            return cursor.rowcount or 0
