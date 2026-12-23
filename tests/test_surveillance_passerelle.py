"""Surveillance de la Passerelle : alerte après 5 échecs, retour, récit signé au hub."""

import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app import surveillance_passerelle as S
from app.bot import webhooks
from app.config import settings
from app.db.database import init_db
from app.db.repositories import SettingsRepository


class _Notifs:
    """Remplace NotificationRepository : les slugs présents « existent »."""
    existantes = {S.EN_PANNE, S.RETABLIE}

    async def get_by_slug(self, slug):
        return object() if slug in self.existantes else None


class SurveillanceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(settings, "database_path", Path(directory) / "test.db"))
        self.enterContext(patch.dict("os.environ", {"PASSERELLE_HUB_URL": "https://hub.test"}))
        await init_db()
        _Notifs.existantes = {S.EN_PANNE, S.RETABLIE}
        self.enterContext(patch.object(S, "NotificationRepository", _Notifs))
        self.envois: list[tuple[str, dict]] = []

        async def faux_envoi(slug, variables=None, source=None):
            self.envois.append((slug, variables))
            return object()

        self.enterContext(patch.object(S, "send_notification", faux_envoi))
        self.sante = httpx.Response(200, json={"ok": True})
        self.discord_ok = True
        self.hub: list[httpx.Request] = []
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(self._repondre))

    async def asyncTearDown(self):
        await self.client.aclose()

    def _repondre(self, req: httpx.Request) -> httpx.Response:
        if req.url.host == "discord.com":
            if not self.discord_ok:
                raise httpx.ConnectError("coupé", request=req)
            return httpx.Response(200, json={"url": "wss://gateway.discord.gg"})
        if req.url.path == "/sante":
            if isinstance(self.sante, Exception):
                raise self.sante
            return self.sante
        if req.url.path == "/api/botpanel/passerelle":
            self.hub.append(req)
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    async def _passages(self, n):
        for _ in range(n):
            await S.passage(self.client)

    def _panne(self):
        self.sante = httpx.Response(502, text="Bad gateway")

    def _slugs(self):
        return [s for s, _ in self.envois]

    async def test_quatre_echecs_puis_retour_rien(self):
        self._panne()
        await self._passages(4)
        self.sante = httpx.Response(200, json={"ok": True})
        await self._passages(1)
        self.assertEqual(self.envois, [])
        self.assertEqual(self.hub, [])
        self.assertEqual(await SettingsRepository().get(S.REGLAGE, {}), {})

    async def test_cinq_echecs_une_seule_alerte(self):
        self._panne()
        await self._passages(5)
        self.assertEqual(self._slugs(), [S.EN_PANNE])
        self.assertIn("502", self.envois[0][1]["probleme"])
        await self._passages(5)
        self.assertEqual(self._slugs(), [S.EN_PANNE])

    async def test_redemarrage_ne_renvoie_pas(self):
        self._panne()
        await self._passages(5)
        # Nouveau client = BotPanel redémarré : l'état vient de la base.
        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(self._repondre))
        await self._passages(3)
        self.assertEqual(self._slugs(), [S.EN_PANNE])

    async def test_retour_previent_et_signe_le_recit(self):
        self._panne()
        await self._passages(6)
        self.sante = httpx.Response(200, json={"ok": True})
        await self._passages(2)
        self.assertEqual(self._slugs(), [S.EN_PANNE, S.RETABLIE])
        self.assertIn("duree", self.envois[1][1])
        self.assertEqual(len(self.hub), 1)
        req = self.hub[0]
        corps = req.content
        self.assertEqual(set(json.loads(corps)), {"debut", "fin"})
        ts = req.headers[webhooks.TIMESTAMP_HEADER]
        secret = await webhooks.get_webhook_secret()
        attendu = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + corps,
                                       hashlib.sha256).hexdigest()
        self.assertEqual(req.headers[webhooks.SIGNATURE_HEADER], attendu)
        self.assertEqual(await SettingsRepository().get(S.REGLAGE, {}), {})

    async def test_discord_coupe_rien_ne_compte(self):
        self._panne()
        self.discord_ok = False
        await self._passages(10)
        self.assertEqual(self.envois, [])
        self.assertEqual(await SettingsRepository().get(S.REGLAGE, {}), {})

    async def test_html_en_200_et_injoignable_sont_des_echecs(self):
        self.sante = httpx.Response(200, text="<html>Connexion</html>")
        await self._passages(3)
        self.sante = httpx.ConnectError("refusé")
        await self._passages(2)
        self.assertEqual(self._slugs(), [S.EN_PANNE])
        self.assertIn("injoignable", self.envois[0][1]["probleme"])

    async def test_notification_creee_pendant_la_panne(self):
        _Notifs.existantes = set()
        self._panne()
        with self.assertLogs("app.surveillance_passerelle", "WARNING"):
            await self._passages(6)
        self.assertEqual(self.envois, [])
        _Notifs.existantes = {S.EN_PANNE, S.RETABLIE}
        await self._passages(1)
        self.assertEqual(self._slugs(), [S.EN_PANNE])

    def test_duree_et_heure(self):
        self.assertEqual(S._duree("2026-12-21T06:00:00+00:00", "2026-12-21T06:07:30+00:00"), "7 min")
        self.assertEqual(S._duree("2026-12-21T06:00:00+00:00", "2026-12-21T08:05:00+00:00"), "2 h 05")
        self.assertEqual(S._duree("2026-12-21T06:00:00+00:00", "2026-12-21T07:00:00+00:00"), "1 h")
        self.assertEqual(S._heure("2026-12-21T06:04:00+00:00"), "21/12 à 7 h 04")


if __name__ == "__main__":
    unittest.main()
