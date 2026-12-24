"""Corrections de la relecture du 22/12/2026 : boutons qui gardent leur id,
forum sans nom de post, Snooze avec ses variables, monitoring sans doublon,
cache Home Assistant."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from app.config import settings
from app.db.database import init_db
from app.db.models import MonitoringBlock, Notification, NotificationButton, NotificationIn
from app.db.repositories import NotificationRepository


def _btn(label, **kw):
    return NotificationButton(label=label, ha_service="light.toggle", **kw)


def _notif(**kw):
    base = dict(slug="porte", channel_id="10", title="Porte", message="ouverte")
    base.update(kw)
    return NotificationIn(**base)


class _Db(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(settings, "database_path", Path(directory) / "test.db"))
        await init_db()


class ButtonIdsTests(_Db):
    async def test_ids_survive_an_edit(self):
        repo = NotificationRepository()
        n = await repo.create(_notif(buttons=[_btn("A"), _btn("B")]))
        ids = [b.id for b in n.buttons]

        # L'editeur renvoie les boutons sans id : ils gardent celui de leur place.
        n2 = await repo.update(n.id, _notif(title="Autre", buttons=[_btn("A2"), _btn("B2")]))
        self.assertEqual([b.id for b in n2.buttons], ids)
        self.assertEqual([b.label for b in n2.buttons], ["A2", "B2"])

        # Un id donne (MCP) est repris tel quel, meme si l'ordre change.
        n3 = await repo.update(n.id, _notif(buttons=[_btn("B", id=ids[1]), _btn("A", id=ids[0]), _btn("C")]))
        self.assertEqual([b.id for b in n3.buttons][:2], [ids[1], ids[0]])
        self.assertNotIn(n3.buttons[2].id, ids)

        # Bouton retire : sa ligne disparait.
        n4 = await repo.update(n.id, _notif(buttons=[_btn("B", id=ids[1])]))
        self.assertEqual([b.id for b in n4.buttons], [ids[1]])

    async def test_ids_of_another_notification_are_not_taken(self):
        repo = NotificationRepository()
        a = await repo.create(_notif(buttons=[_btn("A")]))
        b = await repo.create(_notif(slug="copie", buttons=[_btn("A", id=a.buttons[0].id)]))
        self.assertNotEqual(b.buttons[0].id, a.buttons[0].id)
        self.assertEqual(len((await repo.get_by_id(a.id)).buttons), 1)


class ForumWithoutPostTests(_Db):
    async def test_test_send_in_a_forum_goes_to_the_test_post(self):
        from app.bot import notifications as N

        forum = MagicMock(spec=discord.ForumChannel)
        sent = SimpleNamespace(id=42)
        to_forum = AsyncMock(return_value=(sent, "forum_new:Tests BotPanel"))
        with patch.object(N, "_resolve_channel", AsyncMock(return_value=forum)), \
             patch.object(N, "build_embed", AsyncMock(return_value=discord.Embed(title="t"))), \
             patch.object(N, "build_notification_buttons", AsyncMock(return_value=({}, []))), \
             patch.object(N, "_send_to_forum", to_forum):
            msg = await N.send_notification_object(Notification(id=0, slug="x", channel_id="1", title="t", message="m"))
        self.assertIs(msg, sent)
        self.assertEqual(to_forum.await_args.args[1], N.TEST_POST_NAME)

    async def test_channel_without_send_is_logged_not_crashing(self):
        from app.bot import notifications as N

        categorie = SimpleNamespace(id=1)   # pas de .send
        logs = AsyncMock()
        with patch.object(N, "_resolve_channel", AsyncMock(return_value=categorie)), \
             patch.object(N, "build_embed", AsyncMock(return_value=discord.Embed(title="t"))), \
             patch.object(N, "build_notification_buttons", AsyncMock(return_value=({}, []))), \
             patch.object(N.LogRepository, "add", logs):
            msg = await N.send_notification_object(Notification(id=3, slug="x", channel_id="1", title="t", message="m"))
        self.assertIsNone(msg)
        self.assertFalse(logs.await_args.kwargs["success"])

    def test_required_tag_is_applied(self):
        from app.bot.notifications import _forum_tags

        tag = object()
        forum = SimpleNamespace(flags=SimpleNamespace(require_tag=True), available_tags=[tag])
        self.assertEqual(_forum_tags(forum), [tag])
        forum.flags.require_tag = False
        self.assertEqual(_forum_tags(forum), [])


class SnoozeVarsTests(_Db):
    async def test_vars_are_kept_for_snooze(self):
        from app.bot import notifications as N
        from app.bot.webhooks import load_message_vars

        channel = MagicMock()
        channel.send = AsyncMock(return_value=SimpleNamespace(id=77))
        notif = Notification(id=5, slug="film", channel_id="1", title="{var:titre}", message="m", snooze_button=True)
        with patch.object(N, "_resolve_channel", AsyncMock(return_value=channel)), \
             patch.object(N, "build_notification_buttons", AsyncMock(return_value=({}, []))):
            await N.send_notification_object(notif, {"titre": "Dune"})
        self.assertEqual(await load_message_vars("77"), {"titre": "Dune"})


class MonitoringTests(unittest.IsolatedAsyncioTestCase):
    def _block(self):
        return MonitoringBlock(id=1, name="Maison", enabled=True, channel_id="9", message_id="500")

    async def _run(self, edit_side_effect):
        from app.bot import monitoring as M

        partial = MagicMock()
        partial.edit = AsyncMock(side_effect=edit_side_effect)
        channel = MagicMock()
        channel.get_partial_message = MagicMock(return_value=partial)
        bot = MagicMock()
        bot.get_channel = MagicMock(return_value=channel)
        post = AsyncMock(return_value=(SimpleNamespace(id=600), None))
        with patch.object(M, "_build_embed", AsyncMock(return_value=discord.Embed())), \
             patch.object(M, "_build_view", AsyncMock(return_value=None)), \
             patch.object(M, "_post_new_message", post):
            result = await M._update_block_message(bot, self._block())
        return result, post

    async def test_edit_by_id_without_fetch(self):
        (msg, ok, _), post = await self._run([SimpleNamespace(id=500)])
        self.assertTrue(ok)
        post.assert_not_awaited()

    async def test_discord_hiccup_does_not_create_a_second_message(self):
        resp = SimpleNamespace(status=503, reason="Service Unavailable")
        (msg, ok, detail), post = await self._run(discord.HTTPException(resp, "panne"))
        self.assertFalse(ok)
        post.assert_not_awaited()

    async def test_deleted_message_is_recreated(self):
        resp = SimpleNamespace(status=404, reason="Not Found")
        (msg, ok, _), post = await self._run(discord.NotFound(resp, "absent"))
        self.assertTrue(ok)
        post.assert_awaited_once()


class HaCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_entities_and_ping_are_cached(self):
        from app.ha.client import HomeAssistantClient

        client = HomeAssistantClient("http://ha", "x" * 20)
        self.addAsyncCleanup(client.close)
        calls = []

        async def fake(method, path, **kw):
            calls.append(path)
            return [{"entity_id": "light.salon", "state": "on", "attributes": {}}] if path == "/api/states" else {}

        with patch.object(client, "_request", side_effect=fake):
            for _ in range(5):
                await client.list_entity_ids()
                await client.ping()
        self.assertEqual(calls.count("/api/states"), 1)
        self.assertEqual(calls.count("/api/"), 1)


if __name__ == "__main__":
    unittest.main()
