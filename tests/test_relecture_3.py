"""Relecture du 27/12/2026 (2.10.0) : moins d'appels et d'écritures, rappels gardés pendant une
coupure, animations prises au hub, pas de blocage muet dans Multi-outils."""

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiohttp

from app import cles_api, surveillance_ha
from app.bot import monitoring as M
from app.bot import rappels
from app.db.database import get_connection
from app.db.models import MonitoringBlockIn, SlashCommandIn
from app.db.repositories import MonitoringRepository, NotificationRepository, SlashCommandRepository
from app.mcp_outils import HANDLERS
from tests.test_cles_api import _Base, bearer
from tests.test_relecture_2 import PERSONNE, _btn, _notif

WEB = Path(__file__).parents[1] / "app" / "web"


async def _compte(requete: str) -> int:
    async with get_connection() as db:
        return (await (await db.execute(requete)).fetchone())[0]


class HomeAssistantTests(_Base):
    """Le module Home Assistant : un appel au lieu de trois."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        await NotificationRepository().create(_notif(buttons=[_btn("Allumer"), _btn("Fermer")]))
        self.cle, _ = await cles_api.creer("Home Assistant", ["notifications", "integration"])

    async def test_tout_en_un_appel_comme_les_trois(self):
        async def lire(chemin):
            r = await self.client.get(f"/api/integration/{chemin}", headers=bearer(self.cle))
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()

        tout = await lire("tout")
        self.assertEqual(tout["notifications"], await lire("notifications"))
        self.assertEqual(tout["state"].keys(), (await lire("state")).keys())
        self.assertEqual(tout["cle"], (await lire("ping"))["cle"])
        self.assertEqual(tout["cle"]["nom"], "Home Assistant")

    async def test_tout_demande_les_deux_droits(self):
        self.assertEqual((await self.client.get("/api/integration/tout")).status_code, 401)
        for droits in (["integration"], ["notifications"], ["monitoring"]):
            cle, _ = await cles_api.creer("Autre", droits)
            r = await self.client.get("/api/integration/tout", headers=bearer(cle))
            self.assertEqual(r.status_code, 403, droits)


class AppelsDesClesTests(_Base):
    async def avant_init(self):
        cles_api._appels.clear()

    async def test_ecrits_par_lot_mais_visibles_tout_de_suite(self):
        cle, _ = await cles_api.creer("Capteur", ["integration"])
        for _ in range(3):
            await self.client.get("/api/integration/ping", headers=bearer(cle))
        self.assertEqual(await _compte("SELECT COUNT(*) FROM cles_api_appels"), 0)   # rien écrit par appel
        fiche = next(c for c in await cles_api.lister() if c["nom"] == "Capteur")
        self.assertIsNotNone(fiche["dernier_appel"])
        self.assertEqual(await _compte("SELECT COUNT(*) FROM cles_api_appels"), 3)

    async def test_base_occupee_les_appels_ne_sont_pas_perdus(self):
        cle, _ = await cles_api.creer("Capteur", ["integration"])
        await self.client.get("/api/integration/ping", headers=bearer(cle))
        with patch.object(cles_api, "get_connection", side_effect=OSError("disque")), self.assertRaises(OSError):
            await cles_api.ecrire_appels()
        await cles_api.ecrire_appels()
        self.assertEqual(await _compte("SELECT COUNT(*) FROM cles_api_appels"), 1)

    async def test_cle_supprimee_entre_temps(self):
        cle, fiche = await cles_api.creer("Capteur", ["integration"])
        await self.client.get("/api/integration/ping", headers=bearer(cle))
        async with get_connection() as db:
            await db.execute("DELETE FROM cles_api WHERE id = ?", (fiche["id"],))
            await db.commit()
        await cles_api.ecrire_appels()
        self.assertEqual(await _compte("SELECT COUNT(*) FROM cles_api_appels"), 0)


class ListeTests(_Base):
    async def test_liste_legere(self):
        await NotificationRepository().create(_notif(buttons=[_btn("Allumer"), _btn("Fermer")], message="x" * 1500))
        r = await self.client.get("/api/notifications/liste", headers=PERSONNE)
        self.assertEqual(r.status_code, 200)
        ligne = r.json()[0]
        self.assertEqual((ligne["slug"], ligne["title"], ligne["boutons"]), ("porte", "Porte", 2))
        self.assertNotIn("message", ligne)
        self.assertLess(len(r.content), 500)
        self.assertEqual((await self.client.get("/api/notifications/liste")).status_code, 401)


class RappelsTests(_Base):
    async def _rappel(self):
        notif = await NotificationRepository().create(_notif())
        async with get_connection() as db:
            c = await db.execute("INSERT INTO rappels (notification_id, quand, discret) VALUES (?, 0, 0)", (notif.id,))
            await db.commit()
        return c.lastrowid

    async def test_discord_coupe_le_rappel_repart(self):
        rappel, restants = await self._rappel(), []

        async def partir(_):
            restants.append(await _compte("SELECT COUNT(*) FROM rappels"))
            return len(restants) == 3                         # les deux premiers essais échouent

        with patch.object(rappels, "_partir", side_effect=partir), patch.object(rappels, "ESSAIS", (0, 0, 0)):
            await rappels._envoyer(rappel, 0)
        self.assertEqual(restants, [1, 1, 1])                 # toujours en base tant qu'il n'est pas parti
        self.assertEqual(await _compte("SELECT COUNT(*) FROM rappels"), 0)

    async def test_notification_supprimee_rien_a_envoyer(self):
        rappel = await self._rappel()
        async with get_connection() as db:
            await db.execute("DELETE FROM notifications")
            await db.commit()
        with patch("app.bot.client.bot.wait_until_ready", AsyncMock()):
            self.assertTrue(await rappels._partir(rappel))


class CommandesTests(_Base):
    async def test_discord_resynchronise_seulement_si_besoin(self):
        await SlashCommandRepository().create(SlashCommandIn(
            name="meteo", description="La météo", action_type="message", response_message="Beau"))
        with patch("app.api.routes.slash_commands._resync_discord", AsyncMock(return_value="")) as synchro:
            await HANDLERS["update_command"]({"name": "meteo", "response_message": "Pluie"})
            self.assertEqual(synchro.await_count, 0)          # Discord ne voit pas la réponse
            await HANDLERS["update_command"]({"name": "meteo", "description": "Le temps"})
            self.assertEqual(synchro.await_count, 1)


class CoupureTests(_Base):
    async def test_internet_coupe_une_ligne_sans_trace(self):
        bloc = await MonitoringRepository().create(
            MonitoringBlockIn(name="Salon", enabled=True, channel_id="10", interval_seconds=300, config={"fields": []}))
        for exc, niveau, trace in ((aiohttp.ClientConnectionError("coupé"), "WARNING", False),
                                   (KeyError("bug"), "ERROR", True)):
            with patch.object(M, "_update_block_message", AsyncMock(side_effect=exc)), self.assertLogs(M.logger, "WARNING") as vu:
                await M._passage(None, bloc.id)
            self.assertEqual(vu.records[0].levelname, niveau)
            self.assertEqual(bool(vu.records[0].exc_info), trace)

    async def test_rien_vers_internet_quand_tout_va_bien(self):
        blocs = {1: {"ok": True}}
        with patch.object(surveillance_ha, "ha_client", SimpleNamespace(probleme=AsyncMock(return_value=""))) as ha, \
                patch.object(M, "etats", return_value=blocs):
            self.assertTrue(await surveillance_ha.rien_a_dire())
            blocs[1] = {"ok": False}
            self.assertFalse(await surveillance_ha.rien_a_dire())
            blocs[1] = {"ok": True}
            ha.probleme.return_value = "Il est injoignable."
            self.assertFalse(await surveillance_ha.rien_a_dire())


class PagesTests(_Base):
    async def test_variables_ou_vars(self):
        notif = await NotificationRepository().create(_notif(message="{var:piece}"))
        cle, _ = await cles_api.creer("Script", ["notifications"])
        for nom in ("vars", "variables"):
            with patch("app.api.routes.ha_hook.send_notification", AsyncMock(return_value=SimpleNamespace(id=1))) as envoi:
                r = await self.client.post("/api/notify", json={"id": notif.slug, nom: {"piece": "Salon"}}, headers=bearer(cle))
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn({"piece": "Salon"}, [*envoi.await_args.args, *envoi.await_args.kwargs.values()])

    async def test_pas_encore_configure_vers_setup(self):
        from app.config import settings
        from unittest.mock import PropertyMock
        with patch.object(type(settings), "is_configured", new_callable=PropertyMock, return_value=False):
            r = await self.client.get("/dashboard", headers={**PERSONNE, "Accept": "text/html"})
            self.assertEqual(r.headers.get("location"), "/setup")
            self.assertEqual((await self.client.get("/api/dashboard/stats")).status_code, 401)

    def test_aucune_animation_ecrite_dans_le_site(self):
        """Règle de Noë (26/12/2026) : les animations viennent toutes du hub."""
        for f in [*WEB.glob("static/**/*.css"), *WEB.glob("static/**/*.js"), *WEB.glob("templates/**/*.html")]:
            self.assertIsNone(re.search(r"@keyframes|\.animate\(", f.read_text()), f.name)
