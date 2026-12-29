"""Repository des notifications, de leurs boutons et fields custom."""

from __future__ import annotations

import json
import logging
from typing import Optional

from app.db.database import get_connection
from app.db.models import (
    Notification,
    NotificationButton,
    NotificationField,
    NotificationIn,
    NotificationLigne,
    NotificationStats,
)

logger = logging.getLogger(__name__)

# Une notification qui n'est pas partie depuis ce temps est « endormie ».
JOURS_ENDORMIE = 90

# Ce qu'une modification de plusieurs notifications peut changer (`update_lot`).
CHAMPS_LOT = ("channel_id", "thread_mode", "group_name", "color", "list_group", "importance")


def _json(valeur: list) -> str | None:
    """Une liste de modeles en JSON court (sans les valeurs par defaut), None si vide."""
    return json.dumps([v.model_dump(exclude_defaults=True) for v in valeur], ensure_ascii=False) if valeur else None


def _ligne(n: NotificationIn) -> dict:
    """Une notification en colonnes de la table `notifications`."""
    return {
        "slug": n.slug, "channel_id": n.channel_id, "title": n.title, "message": n.message,
        "color": n.color, "icon_url": n.icon_url, "image_url": n.image_url or None, "footer": n.footer,
        "show_timestamp": int(n.show_timestamp), "delete_button": int(n.delete_button),
        "snooze_button": int(n.snooze_button), "snooze_minutes": n.snooze_minutes,
        "snooze_choices": json.dumps(n.snooze_choices) if n.snooze_choices else None,
        "group_name": n.group_name or None, "thread_mode": n.thread_mode,
        "mention": n.mention or None, "list_group": n.list_group or None,
        "importance": n.importance, "blocks_json": _json(n.blocks),
    }


def _ligne_bouton(b: NotificationButton, position: int) -> dict:
    """Un bouton en colonnes de la table `notification_buttons`."""
    return {
        "position": position, "label": b.label, "style": b.style, "emoji": b.emoji,
        "ha_service": b.ha_service or "", "ha_entity_id": b.ha_entity_id, "ha_data_json": b.ha_data_json,
        "action": b.action, "url": b.url, "confirm": int(b.confirm), "form_json": _json(b.form),
        "menu": int(b.menu), "menu_group": b.menu_group or None, "description": b.description or None,
    }


async def _ajouter(db, table: str, ligne: dict) -> int:
    cursor = await db.execute(
        f"INSERT INTO {table} ({', '.join(ligne)}) VALUES ({', '.join('?' * len(ligne))})", tuple(ligne.values()))
    return cursor.lastrowid


async def _modifier(db, table: str, id_: int, ligne: dict, plus: str = "") -> int:
    cursor = await db.execute(
        f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in ligne)}{plus} WHERE id = ?", (*ligne.values(), id_))
    return cursor.rowcount


class NotificationRepository:
    """CRUD notifications + boutons + fields associes."""

    async def list_all(self) -> list[Notification]:
        """Toutes les notifications, en 3 lectures (avant : 2 de plus par notification)."""
        async with get_connection() as db:
            rows = await db.execute_fetchall("SELECT * FROM notifications ORDER BY slug")
            boutons, champs = await self._list_buttons(db), await self._list_fields(db)
        return [self._row_to_model(r, boutons.get(r["id"], []), champs.get(r["id"], [])) for r in rows]

    async def lignes(self) -> list[NotificationLigne]:
        """La liste sans le contenu des messages : une seule lecture, dix fois moins de donnees."""
        async with get_connection() as db:
            rows = await db.execute_fetchall(
                """
                SELECT id, slug, title, channel_id, color, footer, show_timestamp, delete_button,
                       snooze_button, snooze_minutes, snooze_choices, group_name, list_group,
                       COALESCE(thread_mode, 'none') AS thread_mode, importance,
                       (SELECT COUNT(*) FROM notification_buttons b WHERE b.notification_id = n.id) AS boutons
                FROM notifications n ORDER BY slug
                """)
        return [NotificationLigne(**{**dict(r), "snooze_choices": json.loads(r["snooze_choices"] or "[]")})
                for r in rows]

    async def list_slugs(self, sauf_id: int | None = None) -> set[str]:
        """Les slugs deja pris (sans lire toute la configuration)."""
        async with get_connection() as db:
            rows = await db.execute_fetchall("SELECT id, slug FROM notifications")
        return {r["slug"] for r in rows if r["id"] != sauf_id}

    async def _une(self, clause: str, valeur) -> Optional[Notification]:
        async with get_connection() as db:
            cursor = await db.execute(f"SELECT * FROM notifications WHERE {clause} = ?", (valeur,))
            row = await cursor.fetchone()
            if row is None:
                return None
            boutons = await self._list_buttons(db, row["id"])
            champs = await self._list_fields(db, row["id"])
        return self._row_to_model(row, boutons.get(row["id"], []), champs.get(row["id"], []))

    async def get_by_slug(self, slug: str) -> Optional[Notification]:
        return await self._une("slug", slug)

    async def get_by_id(self, notif_id: int) -> Optional[Notification]:
        return await self._une("id", notif_id)

    async def create(self, payload: NotificationIn) -> Notification:
        async with get_connection() as db:
            notif_id = await _ajouter(db, "notifications", _ligne(payload))
            await self._replace_buttons(db, notif_id, payload.buttons)
            await self._replace_fields(db, notif_id, payload.fields)
            await db.commit()
        result = await self.get_by_id(notif_id)
        assert result is not None
        return result

    async def update(self, notif_id: int, payload: NotificationIn) -> Optional[Notification]:
        async with get_connection() as db:
            if not await _modifier(db, "notifications", notif_id, _ligne(payload), ", updated_at = datetime('now')"):
                return None
            await self._replace_buttons(db, notif_id, payload.buttons)
            await self._replace_fields(db, notif_id, payload.fields)
            await db.commit()
        return await self.get_by_id(notif_id)

    async def update_lot(self, changements: dict[int, dict]) -> int:
        """Change quelques champs de plusieurs notifications, tout ou rien.

        `changements` : {id: {champ: valeur}}, champs parmi `CHAMPS_LOT`. Les textes,
        boutons et champs de l'embed ne sont pas touches.
        """
        n = 0
        async with get_connection() as db:
            for notif_id, champs in changements.items():
                if inconnus := set(champs) - set(CHAMPS_LOT):
                    raise ValueError(f"Champs non modifiables en lot : {sorted(inconnus)}")
                if not champs:
                    continue
                cursor = await db.execute(
                    f"UPDATE notifications SET {', '.join(f'{c} = ?' for c in champs)}, "
                    "updated_at = datetime('now') WHERE id = ?",
                    (*champs.values(), notif_id),
                )
                n += cursor.rowcount
            await db.commit()
        return n

    async def stats(self, notif_id: int | None = None) -> dict[int, NotificationStats]:
        """La vie de chaque notification (toutes, ou une seule)."""
        async with get_connection() as db:
            rows = await db.execute_fetchall(
                f"""
                SELECT n.id, COALESCE(s.envois, 0) AS envois, COALESCE(s.echecs, 0) AS echecs,
                       COALESCE(s.clics, 0) AS clics, s.dernier_envoi, s.dernier_echec, s.dernier_clic,
                       COALESCE(s.dernier_envoi, n.created_at) < datetime('now', ?) AS endormie
                FROM notifications n LEFT JOIN notification_stats s ON s.notification_id = n.id
                {"" if notif_id is None else "WHERE n.id = ?"}
                """,
                (f"-{JOURS_ENDORMIE} days",) + (() if notif_id is None else (notif_id,)),
            )
        return {r["id"]: NotificationStats(**{k: r[k] for k in r.keys() if k != "id"}) for r in rows}

    async def dernier_envoi(self, notif_id: int) -> tuple[Optional[str], dict]:
        """Date (UTC) et {var:...} du dernier vrai envoi qui en portait ; (None, {}) sinon."""
        async with get_connection() as db:
            rows = await db.execute_fetchall(
                "SELECT vars_json, envoye_le FROM notification_valeurs WHERE notification_id = ?", (notif_id,))
        return (rows[0]["envoye_le"], json.loads(rows[0]["vars_json"])) if rows else (None, {})

    async def delete(self, notif_id: int) -> bool:
        async with get_connection() as db:
            cursor = await db.execute(
                "DELETE FROM notifications WHERE id = ?", (notif_id,)
            )
            await db.commit()
            return cursor.rowcount > 0

    # -------- internes --------
    async def _list_buttons(self, db, notif_id: int | None = None) -> dict[int, list[NotificationButton]]:
        """Boutons ranges par notification (toutes, ou une seule)."""
        rows = await db.execute_fetchall(
            f"""
            SELECT notification_id, id, position, label, style, emoji, action, url,
                   ha_service, ha_entity_id, ha_data_json, confirm,
                   form_json, menu, menu_group, description
            FROM notification_buttons
            {"" if notif_id is None else "WHERE notification_id = ?"}
            ORDER BY position, id
            """,
            () if notif_id is None else (notif_id,),
        )
        out: dict[int, list[NotificationButton]] = {}
        for row in rows:
            data = dict(row)
            nid = data.pop("notification_id")
            data["action"] = data.get("action") or "ha"
            data["ha_service"] = data.get("ha_service") or None
            formulaire = data.pop("form_json")
            try:
                data["form"] = json.loads(formulaire) if formulaire else []
                out.setdefault(nid, []).append(NotificationButton(**data))
            except ValueError:  # ligne incoherente : on l'ignore plutot que tout casser
                logger.warning("Bouton %s invalide ignore", data.get("id"))
        return out

    async def _list_fields(self, db, notif_id: int | None = None) -> dict[int, list[NotificationField]]:
        """Champs ranges par notification (toutes, ou une seule)."""
        rows = await db.execute_fetchall(
            f"""
            SELECT notification_id, id, position, name, value_template, inline
            FROM notification_fields
            {"" if notif_id is None else "WHERE notification_id = ?"}
            ORDER BY position, id
            """,
            () if notif_id is None else (notif_id,),
        )
        out: dict[int, list[NotificationField]] = {}
        for row in rows:
            out.setdefault(row["notification_id"], []).append(NotificationField(
                id=row["id"], position=row["position"], name=row["name"],
                value_template=row["value_template"], inline=bool(row["inline"]),
            ))
        return out

    async def _replace_buttons(self, db, notif_id: int, buttons: list[NotificationButton]) -> None:
        """Enregistre les boutons en GARDANT leurs ids.

        Les messages deja envoyes sur Discord portent l'id de chaque bouton
        (`bp:btn:<notif>:<bouton>`). Il faut donc qu'un id designe toujours le MEME
        bouton : le recreer casserait les anciens messages, et le donner a un autre
        leur ferait executer une autre action (ouvrir au lieu de fermer).

        1. l'editeur du site renvoie l'id de chaque bouton : on le suit ;
        2. sans id (Claude, configuration collee), on reconnait un bouton a son
           libelle et a son action, puis a son action seule ;
        3. si le nombre de boutons n'a pas change, un bouton reste non reconnu est
           celui de la meme place, modifie ;
        4. sinon c'est un nouveau bouton : nouvel id, jamais un id recycle.
        """
        rows = await db.execute_fetchall(
            "SELECT id, label, action, url, ha_service, ha_entity_id, ha_data_json "
            "FROM notification_buttons WHERE notification_id = ? ORDER BY position, id",
            (notif_id,),
        )
        existants = [dict(r) for r in rows]

        def action(b) -> tuple:
            lire = b.get if isinstance(b, dict) else (lambda champ: getattr(b, champ))
            return tuple(lire(c) or "" for c in ("action", "url", "ha_service", "ha_entity_id", "ha_data_json"))

        libres = {e["id"]: e for e in existants}
        cibles: list[int | None] = [None] * len(buttons)

        def prendre(idx: int, bid: int) -> None:
            cibles[idx] = bid
            del libres[bid]

        for idx, btn in enumerate(buttons):
            if btn.id is not None and btn.id in libres:
                prendre(idx, btn.id)
        # L'editeur donne 0 a un bouton qu'on vient d'ajouter : des qu'un id est donne,
        # un bouton non reconnu est donc un nouveau, on ne lui cherche pas d'ancien.
        if all(b.id is None for b in buttons):
            for exact in (True, False):
                for idx, btn in enumerate(buttons):
                    if cibles[idx] is None:
                        trouve = next((e["id"] for e in libres.values() if action(e) == action(btn)
                                       and (not exact or e["label"] == btn.label)), None)
                        if trouve is not None:
                            prendre(idx, trouve)
            if len(buttons) == len(existants):
                for idx in range(len(buttons)):
                    if cibles[idx] is None and existants[idx]["id"] in libres:
                        prendre(idx, existants[idx]["id"])

        for bid in libres:
            await db.execute("DELETE FROM notification_buttons WHERE id = ?", (bid,))
        for idx, (btn, bid) in enumerate(zip(buttons, cibles)):
            ligne = _ligne_bouton(btn, idx)
            if bid is not None:
                await _modifier(db, "notification_buttons", bid, ligne)
            else:
                await _ajouter(db, "notification_buttons", {"notification_id": notif_id, **ligne})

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
                    notif_id, idx, fld.name,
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
        importance = row["importance"] if "importance" in keys else None
        blocks_json = row["blocks_json"] if "blocks_json" in keys else None
        snooze_choices = row["snooze_choices"] if "snooze_choices" in keys else None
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
            snooze_choices=json.loads(snooze_choices) if snooze_choices else [],
            group_name=group_name,
            list_group=list_group,
            thread_mode=thread_mode or "none",
            mention=mention or None,
            importance=importance if importance in ("discret", "important") else "normal",
            buttons=buttons,
            fields=fields,
            blocks=json.loads(blocks_json) if blocks_json else None,
        )
