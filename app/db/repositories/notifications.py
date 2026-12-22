"""Repository des notifications, de leurs boutons et fields custom."""

from __future__ import annotations

import logging
from typing import Optional

from app.db.database import get_connection
from app.db.models import (
    Notification,
    NotificationButton,
    NotificationField,
    NotificationIn,
)

logger = logging.getLogger(__name__)


class NotificationRepository:
    """CRUD notifications + boutons + fields associes."""

    async def list_all(self) -> list[Notification]:
        async with get_connection() as db:
            rows = await db.execute_fetchall(
                "SELECT * FROM notifications ORDER BY slug"
            )
            notifs: list[Notification] = []
            for row in rows:
                buttons = await self._list_buttons(db, row["id"])
                fields = await self._list_fields(db, row["id"])
                notifs.append(self._row_to_model(row, buttons, fields))
            return notifs

    async def get_by_slug(self, slug: str) -> Optional[Notification]:
        async with get_connection() as db:
            cursor = await db.execute(
                "SELECT * FROM notifications WHERE slug = ?", (slug,)
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            buttons = await self._list_buttons(db, row["id"])
            fields = await self._list_fields(db, row["id"])
            return self._row_to_model(row, buttons, fields)

    async def get_by_id(self, notif_id: int) -> Optional[Notification]:
        async with get_connection() as db:
            cursor = await db.execute(
                "SELECT * FROM notifications WHERE id = ?", (notif_id,)
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            buttons = await self._list_buttons(db, row["id"])
            fields = await self._list_fields(db, row["id"])
            return self._row_to_model(row, buttons, fields)

    async def create(self, payload: NotificationIn) -> Notification:
        async with get_connection() as db:
            cursor = await db.execute(
                """
                INSERT INTO notifications (
                    slug, channel_id, title, message, color, icon_url, footer,
                    show_timestamp, delete_button, snooze_button, snooze_minutes,
                    group_name, thread_mode, mention, list_group, image_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.slug, payload.channel_id, payload.title, payload.message,
                    payload.color, payload.icon_url, payload.footer,
                    int(payload.show_timestamp), int(payload.delete_button),
                    int(payload.snooze_button), payload.snooze_minutes,
                    payload.group_name or None, payload.thread_mode,
                    payload.mention or None, payload.list_group or None,
                    payload.image_url or None,
                ),
            )
            notif_id = cursor.lastrowid
            await self._replace_buttons(db, notif_id, payload.buttons)
            await self._replace_fields(db, notif_id, payload.fields)
            await db.commit()
        result = await self.get_by_id(notif_id)
        assert result is not None
        return result

    async def update(self, notif_id: int, payload: NotificationIn) -> Optional[Notification]:
        async with get_connection() as db:
            cursor = await db.execute(
                """
                UPDATE notifications SET
                    slug = ?, channel_id = ?, title = ?, message = ?, color = ?,
                    icon_url = ?, footer = ?, show_timestamp = ?, delete_button = ?,
                    snooze_button = ?, snooze_minutes = ?, group_name = ?,
                    thread_mode = ?, mention = ?, list_group = ?, image_url = ?,
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    payload.slug, payload.channel_id, payload.title, payload.message,
                    payload.color, payload.icon_url, payload.footer,
                    int(payload.show_timestamp), int(payload.delete_button),
                    int(payload.snooze_button), payload.snooze_minutes,
                    payload.group_name or None, payload.thread_mode,
                    payload.mention or None, payload.list_group or None,
                    payload.image_url or None, notif_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
            await self._replace_buttons(db, notif_id, payload.buttons)
            await self._replace_fields(db, notif_id, payload.fields)
            await db.commit()
        return await self.get_by_id(notif_id)

    async def delete(self, notif_id: int) -> bool:
        async with get_connection() as db:
            cursor = await db.execute(
                "DELETE FROM notifications WHERE id = ?", (notif_id,)
            )
            await db.commit()
            return cursor.rowcount > 0

    # -------- internes --------
    async def _list_buttons(self, db, notif_id: int) -> list[NotificationButton]:
        cursor = await db.execute(
            """
            SELECT id, position, label, style, emoji, action, url,
                   ha_service, ha_entity_id, ha_data_json
            FROM notification_buttons
            WHERE notification_id = ?
            ORDER BY position, id
            """,
            (notif_id,),
        )
        rows = await cursor.fetchall()
        out: list[NotificationButton] = []
        for row in rows:
            data = dict(row)
            data["action"] = data.get("action") or "ha"
            data["ha_service"] = data.get("ha_service") or None
            try:
                out.append(NotificationButton(**data))
            except ValueError:  # ligne incoherente : on l'ignore plutot que tout casser
                logger.warning("Bouton %s invalide ignore", data.get("id"))
        return out

    async def _list_fields(self, db, notif_id: int) -> list[NotificationField]:
        cursor = await db.execute(
            """
            SELECT id, position, name, value_template, inline
            FROM notification_fields
            WHERE notification_id = ?
            ORDER BY position, id
            """,
            (notif_id,),
        )
        rows = await cursor.fetchall()
        return [
            NotificationField(
                id=row["id"],
                position=row["position"],
                name=row["name"],
                value_template=row["value_template"],
                inline=bool(row["inline"]),
            )
            for row in rows
        ]

    async def _replace_buttons(self, db, notif_id: int, buttons: list[NotificationButton]) -> None:
        """Enregistre les boutons en GARDANT leurs ids.

        Les messages deja envoyes sur Discord portent l'id de chaque bouton
        (`bp:btn:<notif>:<bouton>`) : si on recreait les lignes, tous les
        boutons des anciens messages repondraient « Bouton introuvable » apres
        la moindre modification de la notification. On reprend donc l'id donne
        s'il appartient a cette notification, sinon l'id du bouton a la meme
        place ; seuls les boutons en trop sont supprimes.
        """
        cursor = await db.execute(
            "SELECT id FROM notification_buttons WHERE notification_id = ? ORDER BY position, id",
            (notif_id,),
        )
        existants = [row[0] for row in await cursor.fetchall()]
        libres = set(existants)
        cibles: list[int | None] = [None] * len(buttons)
        for idx, btn in enumerate(buttons):          # 1) id explicite de cette notif
            if btn.id is not None and btn.id in libres:
                cibles[idx] = btn.id
                libres.discard(btn.id)
        for idx in range(len(buttons)):              # 2) sinon, l'id a la meme place
            if cibles[idx] is None and idx < len(existants) and existants[idx] in libres:
                cibles[idx] = existants[idx]
                libres.discard(existants[idx])
        for idx in range(len(buttons)):              # 3) sinon, n'importe quel id libre
            if cibles[idx] is None and libres:
                cibles[idx] = min(libres)
                libres.discard(cibles[idx])

        for bid in libres:
            await db.execute("DELETE FROM notification_buttons WHERE id = ?", (bid,))
        for idx, btn in enumerate(buttons):
            valeurs = (
                btn.position or idx, btn.label, btn.style, btn.emoji,
                btn.ha_service or "", btn.ha_entity_id, btn.ha_data_json,
                btn.action, btn.url,
            )
            if cibles[idx] is not None:
                await db.execute(
                    """
                    UPDATE notification_buttons SET
                        position = ?, label = ?, style = ?, emoji = ?,
                        ha_service = ?, ha_entity_id = ?, ha_data_json = ?, action = ?, url = ?
                    WHERE id = ?
                    """,
                    (*valeurs, cibles[idx]),
                )
            else:
                await db.execute(
                    """
                    INSERT INTO notification_buttons (
                        notification_id, position, label, style, emoji,
                        ha_service, ha_entity_id, ha_data_json, action, url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (notif_id, *valeurs),
                )

    async def _replace_fields(self, db, notif_id: int, fields: list[NotificationField]) -> None:
        await db.execute(
            "DELETE FROM notification_fields WHERE notification_id = ?", (notif_id,)
        )
        for idx, fld in enumerate(fields):
            await db.execute(
                """
                INSERT INTO notification_fields (
                    notification_id, position, name, value_template, inline
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    notif_id, fld.position or idx, fld.name,
                    fld.value_template, int(fld.inline),
                ),
            )

    async def count_all(self) -> int:
        async with get_connection() as db:
            cursor = await db.execute("SELECT COUNT(*) FROM notifications")
            row = await cursor.fetchone()
            return row[0] or 0

    def _row_to_model(
        self,
        row,
        buttons: list[NotificationButton],
        fields: list[NotificationField],
    ) -> Notification:
        # group_name, list_group, thread_mode et mention peuvent etre absents sur
        # les bases anterieures.
        keys = row.keys() if hasattr(row, "keys") else []
        group_name = row["group_name"] if "group_name" in keys else None
        list_group = row["list_group"] if "list_group" in keys else None
        thread_mode = row["thread_mode"] if "thread_mode" in keys else "none"
        mention = row["mention"] if "mention" in keys else None
        image_url = row["image_url"] if "image_url" in keys else None
        return Notification(
            id=row["id"],
            slug=row["slug"],
            channel_id=row["channel_id"],
            title=row["title"],
            message=row["message"],
            color=row["color"],
            icon_url=row["icon_url"],
            image_url=image_url,
            footer=row["footer"],
            show_timestamp=bool(row["show_timestamp"]),
            delete_button=bool(row["delete_button"]),
            snooze_button=bool(row["snooze_button"]),
            snooze_minutes=row["snooze_minutes"],
            group_name=group_name,
            list_group=list_group,
            thread_mode=thread_mode or "none",
            mention=mention or None,
            buttons=buttons,
            fields=fields,
        )
