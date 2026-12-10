"""Style de secours : servi tant que l'agent n'a pas copié l'interface commune, puis la copie de l'agent prend le dessus."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.api.server import app


class SecoursTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dossier = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PASSERELLE_SITE_JSON": str(self.dossier / "site.json")}))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://testserver"))

    async def test_sans_agent_le_style_de_secours_est_servi(self):
        for chemin, type_ in (("commun.css", "text/css"), ("commun.js", "javascript"),
                              ("icones.svg", "image/svg"), ("polices/archivo-latin.woff2", "font")):
            r = await self.client.get(f"/commun/v1/{chemin}")
            self.assertEqual(r.status_code, 200, chemin)
            self.assertIn(type_, r.headers["content-type"], chemin)
            self.assertEqual(r.headers["cache-control"], "no-cache")
        self.assertEqual((await self.client.get("/commun/v1/rien.css")).status_code, 503)
        self.assertEqual((await self.client.get("/commun/v1/../kit.py")).status_code, 404)

    async def test_la_copie_de_l_agent_prend_le_dessus(self):
        v1 = self.dossier / "commun" / "v1"
        v1.mkdir(parents=True)
        (v1 / "manifeste.json").write_text(json.dumps({"format": 1, "version": "v1"}))
        (v1 / "commun.css").write_text("/* copie de l'agent */")
        r = await self.client.get("/commun/v1/commun.css")
        self.assertEqual(r.status_code, 200)
        self.assertIn("copie de l'agent", r.text)
