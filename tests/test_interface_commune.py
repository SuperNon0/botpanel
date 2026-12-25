"""Interface commune (kit 1.3.0) : pages avec l'empreinte de la copie servie, fichiers
gardés par le navigateur et compressés une seule fois, pages ouvertes par « verifier »."""

import gzip
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from unittest.mock import patch

from app import kit as K
from tests.test_cles_api import _Base
from tests.test_relecture_2 import PERSONNE

GZIP = {"Accept-Encoding": "gzip"}
STYLE = b":root { --essai: 1; }\n" * 200
FICHIERS = {"commun.css": STYLE, "commun.js": b"// commun\n" * 200, "icones.svg": b"<svg></svg>",
            "sw.js": b"// sw"}


class InterfaceCommuneTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        agent = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PASSERELLE_SITE_JSON": str(agent / "site.json")}))
        self.copie = agent / "commun" / "v1"
        self.copie.mkdir(parents=True)
        self.publier("abc123")

    def publier(self, empreinte):
        """Comme l'agent : les fichiers et leur manifeste."""
        for nom, contenu in FICHIERS.items():
            (self.copie / nom).write_bytes(contenu)
        (self.copie / "manifeste.json").write_text(json.dumps({"empreinte": empreinte, "fichiers": {
            nom: {"sha256": hashlib.sha256(contenu).hexdigest()} for nom, contenu in FICHIERS.items()}}))

    async def _page(self, chemin="/dashboard", **entetes):
        return await self.client.get(chemin, headers={**PERSONNE, "Accept": "text/html", **entetes})

    async def test_la_page_porte_l_empreinte_et_n_est_jamais_gardee(self):
        for chemin in ("/dashboard", "/notifications/new", "/parametres", "/setup"):
            with self.subTest(chemin=chemin):
                r = await self._page(chemin)
                self.assertEqual((r.status_code, r.headers["cache-control"]), (200, "no-cache"))
                communs = set(re.findall(r'"(/commun/v1/(?:commun\.\w+|icones\.svg)[^"#]*)', r.text))
                self.assertLessEqual({"/commun/v1/commun.css?v=abc123", "/commun/v1/commun.js?v=abc123"}, communs)
                self.assertTrue(all(a.endswith("?v=abc123") for a in communs), communs)
        self.publier("def456")      # une nouvelle interface sur le hub : visible à la page suivante
        self.assertIn("/commun/v1/commun.css?v=def456", (await self._page()).text)

    async def test_refus_et_page_compressee(self):
        r = await self.client.get("/dashboard", headers={"Accept": "text/html"})
        self.assertEqual((r.status_code, r.headers["cache-control"]), (401, "no-cache"))
        self.assertIn("commun.css?v=abc123", r.text)
        r = await self._page(**GZIP)
        self.assertEqual(r.headers["content-encoding"], "gzip")
        self.assertTrue(r.text.rstrip().endswith("</html>"))        # la longueur annoncée est la bonne

    async def test_sans_copie_de_l_interface_la_page_s_affiche(self):
        (self.copie / "manifeste.json").unlink()
        self.assertIn('href="/commun/v1/commun.css"', (await self._page()).text)

    async def test_fichier_commun_compresse_une_seule_fois(self):
        async with self.client.stream("GET", "/commun/v1/commun.css?v=abc123", headers=GZIP) as r:
            brut = b"".join([bout async for bout in r.aiter_raw()])
        self.assertEqual(r.headers.get_list("content-encoding"), ["gzip"])
        self.assertEqual(gzip.decompress(brut), STYLE)
        self.assertIn("immutable", r.headers["cache-control"])
        r = await self.client.get("/commun/v1/commun.css?v=ancienne", headers=GZIP)
        self.assertEqual((r.content, r.headers["cache-control"]), (STYLE, "no-cache"))

    async def test_toutes_les_pages_ouvertes_par_verifier_repondent(self):
        pages = [*K.kit.parcours, *(m.adresse for m in K.kit.menus)]
        self.assertIn("/parametres", pages)
        for page in pages:
            with self.subTest(page=page):
                self.assertEqual((await self.client.get(page, headers=PERSONNE)).status_code, 200)
