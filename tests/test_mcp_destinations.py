"""MCP : destinations des notifications et messages rapides (salon, fil, forum)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import mcp_outils as mcp_server
from app.config import settings
from app.db.database import init_db
from app.db.repositories import NotificationRepository


class ApplyDestinationTests(unittest.TestCase):
    def _data(self):
        return {"channel_id": "100", "thread_mode": "none", "group_name": None, "mention": None}

    def test_thread_and_forum_need_a_name(self):
        for dest in ("thread", "forum"):
            with self.assertRaises(ValueError):
                mcp_server._apply_destination({"destination": dest}, self._data())

    def test_forum_with_name(self):
        data = self._data()
        mcp_server._apply_destination({"destination": "forum", "thread_name": "Backups"}, data)
        self.assertEqual((data["thread_mode"], data["group_name"]), ("forum", "Backups"))

    def test_existing_thread_id_replaces_channel(self):
        data = {**self._data(), "thread_mode": "thread", "group_name": "Vieux"}
        mcp_server._apply_destination({"thread_id": "555"}, data)
        self.assertEqual((data["channel_id"], data["thread_mode"], data["group_name"]), ("555", "none", None))

    def test_back_to_channel_clears_group(self):
        data = {**self._data(), "thread_mode": "forum", "group_name": "X"}
        mcp_server._apply_destination({"destination": "channel", "mention": "@everyone"}, data)
        self.assertEqual((data["thread_mode"], data["group_name"], data["mention"]), ("none", None, "@everyone"))

    def test_schemas_expose_destination(self):
        tools = {t["name"]: t for t in mcp_server.TOOLS}
        for name in ("create_notification", "update_notification", "send_quick_message"):
            props = tools[name]["inputSchema"]["properties"]
            for key in ("destination", "thread_name", "thread_id", "mention"):
                self.assertIn(key, props, f"{name}.{key}")


class NotificationToolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(settings, "database_path", Path(directory) / "test.db"))
        await init_db()

    async def test_create_then_update_destination(self):
        await mcp_server._tool_create_notification({
            "slug": "sauvegarde", "title": "t", "message": "m", "channel_id": "200",
            "destination": "forum", "thread_name": "Backups", "mention": "<@&1>",
            "show_timestamp": True, "snooze_minutes": 30,
            "fields": [{"name": "a", "value": "b", "inline": False}],
        })
        n = await NotificationRepository().get_by_slug("sauvegarde")
        self.assertEqual((n.thread_mode, n.group_name, n.mention), ("forum", "Backups", "<@&1>"))
        self.assertTrue(n.show_timestamp)
        self.assertEqual(n.snooze_minutes, 30)
        self.assertFalse(n.fields[0].inline)

        await mcp_server._tool_update_notification({"slug": "sauvegarde", "thread_id": "999"})
        n = await NotificationRepository().get_by_slug("sauvegarde")
        self.assertEqual((n.channel_id, n.thread_mode, n.group_name), ("999", "none", None))

    async def test_quick_message_goes_to_thread(self):
        sent = AsyncMock(return_value=type("M", (), {"id": 1, "channel": type("C", (), {"id": 7})()})())
        with patch("app.bot.notifications.send_notification_object", sent):
            out = await mcp_server._tool_send_quick_message({
                "title": "t", "message": "m", "channel_id": "300",
                "destination": "thread", "thread_name": "Alertes",
                "buttons": [{"label": "Voir", "action": "link", "url": "https://exemple.fr"}],
            })
        notif = sent.await_args.args[0]
        self.assertEqual((notif.thread_mode, notif.group_name), ("thread", "Alertes"))
        self.assertTrue(sent.await_args.kwargs["use_groups"])
        self.assertIn("Alertes", out)

    async def test_quick_message_refuses_ha_buttons(self):
        with self.assertRaises(ValueError):
            await mcp_server._tool_send_quick_message({
                "title": "t", "message": "m", "channel_id": "300",
                "buttons": [{"label": "Allumer", "ha_service": "light.turn_on"}],
            })


if __name__ == "__main__":
    unittest.main()
