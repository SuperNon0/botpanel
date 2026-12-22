"""Garanties d'accès derrière la passerelle Authentik (voir app/passerelle.py)."""
import asyncio
import base64
import hashlib
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, PropertyMock, patch
from urllib.parse import parse_qs, urlsplit

import discord
import httpx

from app import main
from app.api.server import app
from app.bot.slash_sync import _build_generic_ha_command
from app.config import settings
from app.db.database import init_db
from app import cles_api
from app.db.repositories import SettingsRepository

CLE = "cle-de-la-passerelle-" + "0123456789" * 3  # 51 caractères, comme la vraie (48)
BASE = "https://botpanel.super-nono.cc"


def personne(email="noe@exemple.fr", groupes="authentik Admins|Membres", cle=CLE):
    h = {"X-Authentik-Email": email, "X-Authentik-Name": "Noë Test".encode(), "X-Authentik-Groups": groupes}
    if cle is not None:
        h["X-Passerelle-Cle"] = cle
    return h


class AccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(settings, "database_path", Path(directory) / "test.db"))
        self.enterContext(patch.dict(os.environ, {
            "PASSERELLE_CLE": CLE, "PASSERELLE_URL_SITE": BASE,
            "PASSERELLE_MCP_SECRET": CLE,  # app/kit.py la tire de PASSERELLE_CLE au démarrage
            "PASSERELLE_MCP_FICHIER": str(Path(directory) / "mcp.json"),
            "PASSERELLE_DEV_EMAIL": "",
        }))
        self.enterContext(patch.object(type(settings), "is_configured", new_callable=PropertyMock, return_value=True))
        await init_db()
        cles_api.oublier_limites()
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://testserver"
        ))
        self.settings = SettingsRepository()

    async def test_person_with_key_gets_in_and_account_is_created_by_email(self):
        r = await self.client.get("/api/auth/me", headers=personne(email="Noe@Exemple.FR"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["email"], "noe@exemple.fr")
        self.assertTrue(r.json()["admin"])
        comptes = (await self.client.get("/api/auth/comptes", headers=personne())).json()
        self.assertEqual([c["email"] for c in comptes], ["noe@exemple.fr"])
        page = await self.client.get("/dashboard", headers={**personne(), "Accept": "text/html"})
        self.assertEqual(page.status_code, 200)

    async def test_forged_authentik_headers_without_key_are_refused(self):
        for h in (personne(cle=None), personne(cle="mauvaise-cle")):
            self.assertEqual((await self.client.get("/api/dashboard", headers=h)).status_code, 401)
            self.assertEqual((await self.client.get("/api/auth/comptes", headers=h)).status_code, 401)
            page = await self.client.get("/parametres", headers={**h, "Accept": "text/html"})
            self.assertEqual(page.status_code, 401)
            self.assertIn("Connexion requise", page.text)

    async def test_members_and_suspended_accounts_are_refused(self):
        r = await self.client.get("/api/dashboard", headers=personne(email="ami@exemple.fr", groupes="Membres"))
        self.assertEqual(r.status_code, 403)
        compte = [c for c in (await self.client.get("/api/auth/comptes", headers=personne())).json()
                  if c["email"] == "ami@exemple.fr"][0]
        self.assertEqual(compte["role"], "membre")
        await self.client.get("/api/auth/me", headers=personne(email="admin2@exemple.fr"))
        autre = [c for c in (await self.client.get("/api/auth/comptes", headers=personne())).json()
                 if c["email"] == "admin2@exemple.fr"][0]
        r = await self.client.post(f"/api/auth/comptes/{autre['id']}/actif", json={"actif": False}, headers=personne())
        self.assertEqual(r.status_code, 200)
        self.assertEqual((await self.client.get("/api/dashboard", headers=personne(email="admin2@exemple.fr"))).status_code, 403)

    async def test_old_login_and_cloudflare_routes_are_gone(self):
        for path in ("/api/auth/login", "/api/auth/cf-config", "/api/auth/password"):
            self.assertIn((await self.client.post(path, json={}, headers=personne())).status_code, (404, 405))
        cf = {"Cf-Access-Authenticated-User-Email": "noe@exemple.fr", "Cf-Access-Jwt-Assertion": "x.y.z"}
        self.assertEqual((await self.client.get("/api/dashboard", headers=cf)).status_code, 401)

    async def test_home_assistant_integration_and_notify_need_a_device_key(self):
        cle, _ = await cles_api.creer("Home Assistant", ["notifications", "integration"])
        response = await self.client.get("/api/integration/ping", headers={"X-API-Key": cle})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        self.assertEqual(response.json()["cle"]["nom"], "Home Assistant")
        fiche = [c for c in await cles_api.lister() if c["nom"] == "Home Assistant"][0]
        self.assertIsNotNone(fiche["dernier_appel"])
        self.assertEqual((await self.client.get("/api/integration/ping")).status_code, 401)
        # Une personne connectée n'est pas une machine.
        self.assertEqual((await self.client.get("/api/integration/ping", headers=personne())).status_code, 401)
        r = await self.client.get("/api/integration/ping", headers={"Authorization": "Bearer " + cle})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((await self.client.post("/api/notify", json={"id": "x"})).status_code, 401)
        with patch("app.api.routes.ha_hook.send_notification", new=AsyncMock(return_value=SimpleNamespace(id=42))) as send:
            response = await self.client.post("/api/notify", json={"id": "ha_test", "vars": {"device": "test"}},
                                              headers={"Authorization": "Bearer " + cle})
            self.assertEqual(response.json(), {"status": "sent", "message_id": "42"})
            send.assert_awaited_once_with("ha_test", {"device": "test"}, source="api")

    async def test_home_screen_files_stay_public(self):
        response = await self.client.get("/apple-touch-icon.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        manifest = (await self.client.get("/manifest.webmanifest")).json()
        purposes = {icon["purpose"] for icon in manifest["icons"]}
        self.assertEqual(purposes, {"any", "maskable"})
        for icon in manifest["icons"]:
            r = await self.client.get(icon["src"])
            self.assertEqual(r.status_code, 200, icon["src"])
            self.assertEqual(r.headers["content-type"], "image/png")
        for path in ("/health", "/sante", "/statut"):
            self.assertEqual((await self.client.get(path)).status_code, 200, path)

    async def test_common_pages_are_served_by_the_kit(self):
        r = await self.client.get("/api/commun/contrat", headers=personne())
        self.assertEqual(r.status_code, 200)
        # Barre commune : BotPanel déclare ses 6 pages, le hub dessine la barre.
        menus = r.json()["menus"]
        self.assertEqual([m["nom"] for m in menus],
                         ["Accueil", "Notifications", "Commandes", "Monitoring", "Historique", "Aide"])
        self.assertEqual([m["nom"] for m in menus if m.get("onglet")], ["Accueil", "Notifications", "Commandes", "Monitoring"])
        r = await self.client.get("/reglages", headers=personne())
        self.assertIn(r.status_code, (301, 308))
        self.assertTrue(r.headers["location"].endswith("/parametres"))
        # Réglages communs : refusés sans la clé de la passerelle.
        self.assertIn((await self.client.get("/api/commun/reglages", headers=personne(cle=None))).status_code, (401, 403))

    async def test_mcp_oauth_end_to_end(self):
        # 1. Sans jeton : 401 + où se connecter.
        r = await self.client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(r.status_code, 401)
        self.assertIn(f'resource_metadata="{BASE}/.well-known/oauth-protected-resource/api/mcp"', r.headers["www-authenticate"])
        # 2. Fiches publiques.
        fiche = (await self.client.get("/.well-known/oauth-protected-resource/api/mcp")).json()
        self.assertEqual(fiche["resource"], BASE + "/api/mcp")
        serveur = (await self.client.get("/.well-known/oauth-authorization-server")).json()
        self.assertEqual(serveur["code_challenge_methods_supported"], ["S256"])
        # 3. Inscription (DCR).
        retour = "https://claude.ai/api/mcp/auth_callback"
        r = await self.client.post("/api/mcp/oauth/inscription", json={"redirect_uris": [retour], "token_endpoint_auth_method": "none"})
        self.assertEqual(r.status_code, 201)
        client_id = r.json()["client_id"]
        # 4. « Autoriser ? » : sans la clé de la passerelle, refusé.
        verif = "v" * 50
        defi = base64.urlsafe_b64encode(hashlib.sha256(verif.encode()).digest()).rstrip(b"=").decode()
        params = {"client_id": client_id, "redirect_uri": retour, "response_type": "code", "state": "abc",
                  "code_challenge": defi, "code_challenge_method": "S256"}
        r = await self.client.get("/api/mcp/oauth/autoriser", params=params, headers=personne(cle=None))
        self.assertEqual(r.status_code, 401)
        r = await self.client.get("/api/mcp/oauth/autoriser", params=params, headers=personne(groupes="Membres"))
        self.assertEqual(r.status_code, 403)
        r = await self.client.get("/api/mcp/oauth/autoriser", params=params, headers=personne())
        self.assertEqual(r.status_code, 200)
        billet = re.search(r'name="billet" value="([^"]+)"', r.text).group(1)
        r = await self.client.post("/api/mcp/oauth/autoriser", data={"billet": billet, "choix": "autoriser"}, headers=personne())
        self.assertEqual(r.status_code, 303)
        code = parse_qs(urlsplit(r.headers["location"]).query)["code"][0]
        # 5. Code → jeton (PKCE).
        r = await self.client.post("/api/mcp/oauth/jeton", data={
            "grant_type": "authorization_code", "code": code, "client_id": client_id,
            "redirect_uri": retour, "code_verifier": verif})
        self.assertEqual(r.status_code, 200, r.text)
        acces = r.json()["access_token"]
        # 6. Appel MCP avec le jeton.
        auth = {"Authorization": f"Bearer {acces}", "Accept": "application/json, text/event-stream"}
        r = await self.client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                                   headers={"Authorization": f"Bearer {acces}"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(t["name"] == "list_notifications" for t in r.json()["result"]["tools"]))
        # Une clé d'appareil n'ouvre pas le MCP (réservé à Claude, par OAuth).
        cle, _ = await cles_api.creer("Machine", list(cles_api.DROITS))
        r = await self.client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "ping"},
                                   headers={"Authorization": "Bearer " + cle})
        self.assertEqual(r.status_code, 401)
        # 7. « Déconnecter Claude » (admins) : le jeton ne vaut plus rien.
        self.assertIn((await self.client.post("/api/mcp/oauth/deconnecter", headers=personne(cle=None))).status_code, (401, 403))
        # Kit 1.2 : sans l'en-tête X-Site posé par nos pages (formulaire d'un autre site) → refusé.
        self.assertEqual((await self.client.post("/api/mcp/oauth/deconnecter", headers=personne())).status_code, 403)
        r = await self.client.post("/api/mcp/oauth/deconnecter", headers={**personne(), "X-Site": "1"})
        self.assertEqual(r.status_code, 200)
        r = await self.client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "ping"}, headers=auth)
        self.assertEqual(r.status_code, 401)

    async def test_old_mcp_address_is_gone(self):
        corps = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        for path in ("/mcp", "/mcp/une-cle"):
            r = await self.client.post(path, json=corps, headers=personne())
            self.assertIn(r.status_code, (404, 405), path)


class DiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_ha_command_requires_admin_and_allowed_service(self):
        member = Mock(spec=discord.Member)
        member.guild_permissions = discord.Permissions.none()
        interaction = SimpleNamespace(
            guild_id=42, user=member, response=AsyncMock(), followup=AsyncMock(),
        )
        command = _build_generic_ha_command()
        with patch.object(settings, "discord_guild_id", 42), \
             patch.object(settings, "discord_ha_allowed_services", "light.turn_on"), \
             patch("app.bot.slash_sync.ha_client.call_service", new=AsyncMock()) as call:
            await command.callback(interaction, "light.turn_on")
            member.guild_permissions = discord.Permissions(administrator=True)
            await command.callback(interaction, "lock.unlock")
            await command.callback(interaction, "light.turn_on", data="[]")
            call.assert_not_awaited()
            await command.callback(interaction, "light.turn_on", entity="light.kitchen")
            call.assert_awaited_once_with("light", "turn_on", {"entity_id": "light.kitchen"})

    async def test_discord_failure_keeps_http_task_alive(self):
        api_started = asyncio.Event()
        discord_failed = asyncio.Event()

        async def run_api():
            api_started.set()
            await asyncio.Future()

        async def fail_bot():
            discord_failed.set()
            raise RuntimeError("invalid Discord token")

        self.enterContext(patch.object(main, "settings", SimpleNamespace(is_configured=True)))
        self.enterContext(patch.object(main, "_configure_logging"))
        self.enterContext(patch.object(main, "init_db", new=AsyncMock()))
        self.enterContext(patch.object(main, "_run_api", new=run_api))
        self.enterContext(patch.object(main, "start_bot", new=fail_bot))
        self.enterContext(patch.object(main, "stop_bot", new=AsyncMock()))
        self.enterContext(patch.object(main.ha_client, "close", new=AsyncMock()))
        self.enterContext(patch.object(asyncio.get_running_loop(), "add_signal_handler", side_effect=NotImplementedError))
        with self.assertLogs(main.logger, level="ERROR"):
            task = asyncio.create_task(main._main())
            try:
                await asyncio.wait_for(api_started.wait(), timeout=2)
                await asyncio.wait_for(discord_failed.wait(), timeout=2)
                self.assertFalse(task.done())
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


class CimdTests(unittest.TestCase):
    """Claude se présente par l'adresse de sa fiche (CIMD) : elle doit être lue et acceptée."""

    def test_lecteur_de_fiche_se_nomme(self):
        """claude.ai refuse « Python-urllib » (403) : le kit envoie son propre User-Agent."""
        import inspect
        from app import passerelle as P
        source = inspect.getsource(P._lire_fiche_kit)
        self.assertIn("User-Agent", source)

    def test_fiche_de_claude_acceptee(self):
        from app.passerelle import pa
        cid = "https://claude.ai/oauth/mcp-oauth-client-metadata"
        fiche = {"client_id": cid, "client_name": "Claude", "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
                 "token_endpoint_auth_method": "none"}
        with patch.object(pa, "lire_fiche_cimd", return_value=fiche):
            client = pa.trouver_client(BASE, cid)
        self.assertEqual(client["nom"], "Claude")

    def test_fiche_de_claude_connue_si_illisible(self):
        from app import passerelle as P
        from app.passerelle import pa
        with patch.object(P, "_lire_fiche_kit", return_value=None):
            client = pa.trouver_client(BASE, P.FICHE_CLAUDE)
            self.assertEqual(client["retours"], ["https://claude.ai/api/mcp/auth_callback"])
            self.assertIsNone(pa.trouver_client(BASE, "https://exemple.fr/fiche"))
