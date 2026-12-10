"""Outils Claude : tous déclarés au kit (avec genre et titre), et les nouveautés de la 2.0.0."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import cles_api
from app import kit as K
from app import mcp_outils
from app.config import settings
from app.db.database import init_db
from app.db.repositories import SlashCommandRepository


class DeclarationTests(unittest.TestCase):
    def test_chaque_outil_a_son_code_son_titre_et_sa_place_dans_le_kit(self):
        noms = [t["name"] for t in mcp_outils.TOOLS]
        self.assertEqual(len(noms), len(set(noms)))
        self.assertEqual(set(noms), set(mcp_outils.HANDLERS))
        self.assertEqual(set(noms), set(K.TITRES_OUTILS))
        for nom, (genre, titre) in K.TITRES_OUTILS.items():
            self.assertIn(genre, ("lire", "modifier", "supprimer"), nom)
            self.assertTrue(titre, nom)

    def test_commande_webhook_dans_le_schema(self):
        props = {t["name"]: t for t in mcp_outils.TOOLS}["create_command"]["inputSchema"]["properties"]
        self.assertIn("webhook", props["action_type"]["enum"])
        self.assertIn("url", props)
        self.assertIn("webhook_data", props)


class OutilsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(settings, "database_path", Path(directory) / "test.db"))
        await init_db()

    async def test_creer_une_commande_webhook(self):
        with patch("app.api.routes.slash_commands._resync_discord", new=AsyncMock()):
            await mcp_outils.HANDLERS["create_command"]({
                "name": "courses", "description": "Liste de courses", "action_type": "webhook",
                "url": "https://super-nono.cc/api/botpanel/action/recettes/courses",
                "webhook_data": {"qui": "{var:user}"}})
        cmd = await SlashCommandRepository().get_by_name("courses")
        self.assertEqual(cmd.url, "https://super-nono.cc/api/botpanel/action/recettes/courses")
        self.assertEqual(cmd.ha_data_json, '{"qui": "{var:user}"}')

    async def test_commande_webhook_sans_adresse_refusee(self):
        with patch("app.api.routes.slash_commands._resync_discord", new=AsyncMock()):
            with self.assertRaises(Exception):
                await mcp_outils.HANDLERS["create_command"]({
                    "name": "vide", "description": "d", "action_type": "webhook"})

    async def test_appareils_sans_la_cle(self):
        cle, _ = await cles_api.creer("Home Assistant", ["integration"])
        texte = await mcp_outils.HANDLERS["list_devices"]({})
        self.assertIn("Home Assistant", texte)
        self.assertNotIn(cle, texte)
        self.assertNotIn(cle[:10], texte)

    async def test_salon_de_la_passerelle(self):
        await mcp_outils.HANDLERS["set_passerelle_channel"]({"channel_id": "123"})
        self.assertIn("123", await mcp_outils.HANDLERS["get_passerelle_channel"]({}))
        with self.assertRaises(ValueError):
            await mcp_outils.HANDLERS["set_passerelle_channel"]({"channel_id": "salon"})


if __name__ == "__main__":
    unittest.main()
