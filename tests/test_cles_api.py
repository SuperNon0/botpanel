"""Clés par appareil (app/cles_api.py) et création de notifications par la Passerelle."""
import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import PropertyMock, patch

import httpx

from app import cles_api
from app.api.server import app
from app.bot import webhooks
from app.config import settings
from app.db.database import init_db
from app.db.models import SlashCommand
from app.db.repositories import NotificationRepository, SettingsRepository

CLE_PASSERELLE = "cle-de-la-passerelle-" + "0123456789" * 3


def bearer(cle: str) -> dict:
    return {"Authorization": f"Bearer {cle}"}


class _Base(unittest.IsolatedAsyncioTestCase):
    env: dict = {}

    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.db_path = Path(directory) / "test.db"
        self.enterContext(patch.object(settings, "database_path", self.db_path))
        self.enterContext(patch.dict(os.environ, {
            "PASSERELLE_CLE": CLE_PASSERELLE, "PASSERELLE_DEV_EMAIL": "",
            "SERVICE_JETONS": "", "INTEGRATION_API_KEY": "", **self.env,
        }))
        self.enterContext(patch.object(type(settings), "is_configured", new_callable=PropertyMock, return_value=True))
        await self.avant_init()
        await init_db()
        cles_api.oublier_limites()
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://testserver"))

    async def avant_init(self):
        pass


class ClesTests(_Base):
    async def test_sans_cle_401_partout(self):
        for methode, chemin in (("POST", "/api/notify"), ("GET", "/api/integration/ping"),
                                ("GET", "/api/integration/state"), ("POST", "/api/integration/trigger"),
                                ("GET", "/api/integration/notifications"), ("GET", "/api/integration/proxmox/x")):
            r = await self.client.request(methode, chemin, json={})
            self.assertEqual(r.status_code, 401, chemin)
            r = await self.client.request(methode, chemin, json={}, headers=bearer("bp_fausse"))
            self.assertEqual(r.status_code, 401, chemin)

    async def test_cle_revoquee_401(self):
        cle, fiche = await cles_api.creer("Proxmox", ["integration"])
        self.assertEqual((await self.client.get("/api/integration/ping", headers=bearer(cle))).status_code, 200)
        await cles_api.revoquer(fiche["id"])
        self.assertEqual((await self.client.get("/api/integration/ping", headers=bearer(cle))).status_code, 401)
        self.assertEqual((await self.client.get("/api/integration/ping", headers={"X-API-Key": cle})).status_code, 401)

    async def test_regenerer_invalide_l_ancienne(self):
        cle, fiche = await cles_api.creer("HA", ["integration"])
        neuve, _ = await cles_api.regenerer(fiche["id"])
        self.assertNotEqual(cle, neuve)
        self.assertEqual((await self.client.get("/api/integration/ping", headers=bearer(cle))).status_code, 401)
        self.assertEqual((await self.client.get("/api/integration/ping", headers=bearer(neuve))).status_code, 200)

    async def test_sans_le_droit_403(self):
        cle, _ = await cles_api.creer("Proxmox", ["integration"])
        r = await self.client.post("/api/notify", json={"id": "x"}, headers=bearer(cle))
        self.assertEqual(r.status_code, 403)
        self.assertIn("notifications", r.json()["detail"])
        r = await self.client.get("/api/integration/notifications", headers=bearer(cle))
        self.assertEqual(r.status_code, 403)
        r = await self.client.get("/api/integration/monitoring", headers=bearer(cle))
        self.assertEqual(r.status_code, 403)
        cle2, _ = await cles_api.creer("Passerelle", ["notifications"])
        self.assertEqual((await self.client.get("/api/integration/state", headers=bearer(cle2))).status_code, 403)

    async def test_121e_appel_429(self):
        cle, fiche = await cles_api.creer("Bavard", ["integration"])
        for _ in range(cles_api.LIMITE_PAR_MINUTE):
            self.assertEqual((await self.client.get("/api/integration/ping", headers=bearer(cle))).status_code, 200)
        r = await self.client.get("/api/integration/ping", headers=bearer(cle))
        self.assertEqual(r.status_code, 429)
        self.assertIn("120", r.json()["detail"])
        # Une autre clé n'est pas gênée.
        autre, _ = await cles_api.creer("Calme", ["integration"])
        self.assertEqual((await self.client.get("/api/integration/ping", headers=bearer(autre))).status_code, 200)
        # Journal : 200 appels gardés au plus.
        for _ in range(100):
            await cles_api.noter_appel(fiche["id"], "GET", "/api/integration/ping", 200)
        self.assertEqual(len(await cles_api.appels(fiche["id"], 500)), cles_api.APPELS_GARDES)

    async def test_cle_jamais_en_clair_en_base(self):
        cle, _ = await cles_api.creer("HA", ["notifications", "integration"])
        await self.client.get("/api/integration/ping", headers=bearer(cle))
        self.assertTrue(cle.startswith("bp_"))
        with sqlite3.connect(self.db_path) as db:
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                for ligne in db.execute(f"SELECT * FROM {table}").fetchall():
                    self.assertNotIn(cle, " ".join(str(v) for v in ligne), table)
            row = db.execute("SELECT empreinte, debut FROM cles_api").fetchone()
        self.assertEqual(row[0], hashlib.sha256(cle.encode()).hexdigest())
        self.assertLessEqual(len(row[1]), 6)


class RepriseTests(_Base):
    env = {"INTEGRATION_API_KEY": "ancienne-cle-ha-" + "x" * 20,
           "SERVICE_JETONS": "hub:" + "h" * 30 + ",court:abc"}

    async def test_anciennes_cles_reprises(self):
        noms = {c["nom"]: c for c in await cles_api.lister()}
        self.assertIn("Ancienne clé (Home Assistant)", noms)
        self.assertIn("Ancien jeton 1 (hub)", noms)
        self.assertEqual(set(noms["Ancien jeton 1 (hub)"]["droits"]), set(cles_api.DROITS))
        r = await self.client.get("/api/integration/ping", headers={"X-API-Key": "ancienne-cle-ha-" + "x" * 20})
        self.assertEqual(r.status_code, 200)
        r = await self.client.get("/api/integration/ping", headers=bearer("h" * 30))
        self.assertEqual(r.status_code, 200)
        # Relancer ne duplique rien.
        self.assertEqual(await cles_api.reprendre_anciennes_cles(), 0)


class RepriseDepuisLaBaseTests(_Base):
    async def avant_init(self):
        await init_db()
        repo = SettingsRepository()
        await repo.set("integration_api_key", "cle-en-base-" + "y" * 20)
        await repo.set("cles_api_reprise_faite", False)

    async def test_cle_du_reglage_reprise_puis_retiree(self):
        self.assertIsNone(await SettingsRepository().get("integration_api_key", None))
        r = await self.client.get("/api/integration/ping", headers={"X-API-Key": "cle-en-base-" + "y" * 20})
        self.assertEqual(r.status_code, 200)


class CreationParLaPasserelleTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.cle, _ = await cles_api.creer("Passerelle", ["notifications"])

    async def _creer(self, corps):
        return await self.client.post("/api/integration/notifications", json=corps, headers=bearer(self.cle))

    async def test_sans_salon_422_puis_creee_puis_existe(self):
        corps = {"slug": "recette_prete", "title": "Recette prête", "message": "{var:nom} est prête"}
        r = await self._creer(corps)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Choisis le salon par défaut", r.json()["detail"])

        await SettingsRepository().set("passerelle_salon_defaut", "123456")
        r = await self._creer(corps)
        self.assertEqual(r.status_code, 201, r.text)
        notif_id = r.json()["id"]
        notif = await NotificationRepository().get_by_slug("recette_prete")
        self.assertEqual((notif.channel_id, notif.list_group), ("123456", "Passerelle"))

        r = await self._creer({**corps, "title": "Autre titre"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True, "existe": True, "id": notif_id})
        self.assertEqual((await NotificationRepository().get_by_slug("recette_prete")).title, "Recette prête")

    async def test_salon_donne_dans_le_corps(self):
        r = await self._creer({"slug": "avec_salon", "title": "T", "message": "M", "channel_id": "999"})
        self.assertEqual(r.status_code, 201)

    async def test_bouton_webhook_sans_adresse_422(self):
        await SettingsRepository().set("passerelle_salon_defaut", "123456")
        r = await self._creer({"slug": "avec_bouton", "title": "T", "message": "M",
                               "buttons": [{"label": "Ajouter", "action": "webhook"}]})
        self.assertEqual(r.status_code, 422)
        self.assertIsNone(await NotificationRepository().get_by_slug("avec_bouton"))

    async def test_liste_garde_le_droit_notifications(self):
        r = await self.client.get("/api/integration/notifications", headers=bearer(self.cle))
        self.assertEqual(r.status_code, 200)


class CommandeWebhookTests(_Base):
    async def test_commande_webhook_signee(self):
        from app.bot.slash_sync import call_command_webhook

        vu = {}

        def handler(request: httpx.Request) -> httpx.Response:
            vu["url"], vu["corps"], vu["entetes"] = str(request.url), request.content, request.headers
            return httpx.Response(200, json={"message": "Liste mise à jour"})

        vrai_client = httpx.AsyncClient

        def faux_client(**kw):
            return vrai_client(transport=httpx.MockTransport(handler), **kw)

        cmd = SlashCommand(id=3, name="courses", description="d", action_type="webhook",
                           url="https://super-nono.cc/api/botpanel/action/recettes/courses",
                           ha_data_json='{"qui": "{var:user}"}', response_message="")
        user = type("U", (), {"id": 77, "__str__": lambda self: "noe"})()
        with patch.object(webhooks.httpx, "AsyncClient", faux_client):
            texte = await call_command_webhook(cmd, user, 555)

        self.assertEqual(texte, "Liste mise à jour")
        self.assertEqual(vu["url"], "https://super-nono.cc/api/botpanel/action/recettes/courses")
        corps = json.loads(vu["corps"])
        self.assertEqual(corps["event"], "slash_command")
        self.assertEqual(corps["data"], {"qui": "noe"})
        self.assertEqual(corps["vars"]["channel_id"], "555")
        secret = await webhooks.get_webhook_secret()
        ts = vu["entetes"]["X-BotPanel-Timestamp"]
        attendu = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + vu["corps"], hashlib.sha256).hexdigest()
        self.assertEqual(vu["entetes"]["X-BotPanel-Signature"], attendu)
        from app.passerelle import pa
        self.assertTrue(pa.signature_valide(vu["corps"], ts, vu["entetes"]["X-BotPanel-Signature"], secret))

    async def test_erreur_du_site_en_clair(self):
        from app.bot.slash_sync import call_command_webhook

        vrai_client = httpx.AsyncClient

        def faux_client(**kw):
            return vrai_client(transport=httpx.MockTransport(lambda r: httpx.Response(404)), **kw)

        cmd = SlashCommand(id=4, name="x", description="d", action_type="webhook", url="https://site/a")
        with patch.object(webhooks.httpx, "AsyncClient", faux_client):
            with self.assertRaisesRegex(webhooks.WebhookError, "404"):
                await call_command_webhook(cmd)


if __name__ == "__main__":
    unittest.main()
