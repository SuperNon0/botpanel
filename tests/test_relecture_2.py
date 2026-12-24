"""Relecture du 24/12/2026 (2.4.0) : journal en base, refus visibles, boutons reconnus,
nouveaux essais vers Discord, monitoring, import, fichiers statiques versionnés."""

import asyncio
import logging
import re
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from app import cles_api, log_buffer, refus, sauvegarde, statique
from app.api.server import app, create_app
from app.bot import monitoring as M
from app.bot import notifications as N
from app.bot.ha_actions import empreinte_action, retrouver_bouton
from app.db.database import get_connection
from app.db.models import HaButton, MonitoringBlockIn, Notification, NotificationButton, NotificationIn
from app.db.repositories import LogRepository, MonitoringRepository, NotificationRepository
from tests.test_cles_api import CLE_PASSERELLE, _Base, bearer

PERSONNE = {
    "X-Passerelle-Cle": CLE_PASSERELLE, "X-Authentik-Email": "personne@exemple.fr",
    "X-Authentik-Name": "Personne", "X-Authentik-Groups": "authentik Admins",
}


def _erreur_discord(statut: int, classe=discord.DiscordServerError, code: int = 0):
    exc = classe(SimpleNamespace(status=statut, reason="x"), {"code": code, "message": "x"})
    return exc


def _btn(label, **kw):
    return NotificationButton(label=label, ha_service=f"light.{label.lower()}", **kw)


def _notif(**kw):
    return NotificationIn(**{"slug": "porte", "channel_id": "10", "title": "Porte", "message": "ouverte", **kw})


class JournalTests(_Base):
    async def test_les_avertissements_survivent_au_redemarrage(self):
        log_buffer.install()
        self.enterContext(patch.object(log_buffer, "_file", log_buffer.deque(maxlen=10)))
        for _ in range(3):
            logging.getLogger("essai").warning("Salon %s introuvable", 12)
        logging.getLogger("essai").error("Autre souci")
        lignes = [l for l in await log_buffer.recent(10) if l["source"] == "essai"]
        self.assertEqual({(l["message"], l["fois"]) for l in lignes},
                         {("Salon 12 introuvable", 3), ("Autre souci", 1)})
        # La file en mémoire est vide : tout est lu depuis la base.
        self.assertFalse(log_buffer._file)

    async def test_nombre_de_lignes_borne(self):
        self.enterContext(patch.object(log_buffer, "LIGNES_GARDEES", 5))
        log_buffer.install()
        for i in range(12):
            logging.getLogger("essai").warning("message %d", i)
        self.assertEqual(len(await log_buffer.recent(50)), 5)


class RefusTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        refus.oublier()

    async def _historique(self, **kw):
        return await LogRepository().list_recent(limit=50, **kw)

    async def test_appel_refuse_note_une_seule_ligne_sans_la_cle(self):
        cle = "bp_" + "z" * 40
        for _ in range(4):
            r = await self.client.post("/api/integration/proxmox/sauvegarde", headers=bearer(cle), content="x")
            self.assertEqual(r.status_code, 401)
        lignes = await self._historique(kind="refus")
        self.assertEqual(len(lignes), 1)
        self.assertEqual(lignes[0].notification_slug, "sauvegarde")
        self.assertIn("× 4", lignes[0].detail)
        self.assertFalse(lignes[0].success)
        self.assertNotIn(cle[:8], f"{lignes[0].detail} {lignes[0].user_name}")

    async def test_pas_d_inondation(self):
        for i in range(refus.LIGNES_PAR_FENETRE + 10):
            await self.client.post(f"/api/integration/proxmox/inconnu_{i}", headers=bearer("bp_x"), content="x")
        self.assertEqual(len(await self._historique(kind="refus")), refus.LIGNES_PAR_FENETRE)

    async def test_notification_inconnue_404_et_notee(self):
        cle, _ = await cles_api.creer("Tout", ["notifications", "integration"])
        for chemin, corps in (("/api/notify", {"id": "absente"}),
                              ("/api/integration/trigger", {"slug": "absente"}),
                              ("/api/integration/proxmox/absente", {"title": "x"})):
            r = await self.client.post(chemin, json=corps, headers=bearer(cle))
            self.assertEqual(r.status_code, 404, chemin)
        lignes = [l for l in await self._historique(success=False) if l.notification_slug == "absente"]
        self.assertEqual(len(lignes), 3)

    async def test_envoi_rate_502(self):
        cle, _ = await cles_api.creer("HA", ["integration"])
        await NotificationRepository().create(_notif())
        with patch("app.bot.notifications.send_notification", AsyncMock(return_value=None)):
            r = await self.client.post("/api/integration/trigger", json={"slug": "porte"}, headers=bearer(cle))
        self.assertEqual(r.status_code, 502)


class BoutonsTests(_Base):
    async def test_retirer_ou_deplacer_garde_les_ids(self):
        repo = NotificationRepository()
        n = await repo.create(_notif(buttons=[_btn("A"), _btn("B"), _btn("C")]))
        a, b, c = (x.id for x in n.buttons)

        # Un appelant qui ne donne pas d'id (ancien outil) : reconnus par leur action.
        n = await repo.update(n.id, _notif(buttons=[_btn("C"), _btn("B")]))
        self.assertEqual([x.id for x in n.buttons], [c, b])

        # id 0 = bouton nouveau (éditeur), jamais l'id d'un bouton retiré.
        n = await repo.update(n.id, _notif(buttons=[_btn("B", id=b), _btn("A", id=0)]))
        self.assertEqual(n.buttons[0].id, b)
        self.assertNotIn(n.buttons[1].id, (a, b, c))

    def test_empreinte_des_boutons_sans_id(self):
        on = HaButton(label="Allumer", ha_service="light.turn_on", ha_entity_id="light.salon")
        off = HaButton(label="Éteindre", ha_service="light.turn_off", ha_entity_id="light.salon")
        vise = empreinte_action(on)
        self.assertIs(retrouver_bouton([on, off], 0, vise), on)
        self.assertIs(retrouver_bouton([off, on], 0, vise), on)         # déplacé
        self.assertIsNone(retrouver_bouton([off], 0, vise))              # retiré : rien n'est exécuté
        self.assertIs(retrouver_bouton([off], 0, None), off)            # message d'avant la 2.4.0
        renomme = on.model_copy(update={"label": "Lumière", "style": "danger"})
        self.assertIs(retrouver_bouton([renomme], 0, vise), renomme)


class DiscordTests(_Base):
    async def test_nouvel_essai_seulement_si_rien_n_est_parti(self):
        dormir = AsyncMock()
        with patch.object(N.asyncio, "sleep", dormir):
            ok = AsyncMock(side_effect=[_erreur_discord(503), "message"])
            self.assertEqual(await N.avec_essais(ok), "message")
            for exc in (_erreur_discord(500), _erreur_discord(403, discord.Forbidden)):
                rate = AsyncMock(side_effect=exc)
                with self.assertRaises(discord.HTTPException):
                    await N.avec_essais(rate)
                self.assertEqual(rate.await_count, 1)
            toujours = AsyncMock(side_effect=_erreur_discord(503))
            with self.assertRaises(discord.DiscordServerError):
                await N.avec_essais(toujours)
            self.assertEqual(toujours.await_count, 3)

    async def test_echec_note_avec_sa_raison(self):
        notif = await NotificationRepository().create(_notif())
        salon = MagicMock(spec=discord.TextChannel)
        salon.id = 10
        salon.send = AsyncMock(side_effect=_erreur_discord(403, discord.Forbidden, 50013))
        with patch.object(N, "_resolve_channel", AsyncMock(return_value=salon)):
            self.assertIsNone(await N.send_notification_object(notif, source="api"))
        ligne = (await LogRepository().list_recent(limit=1))[0]
        self.assertFalse(ligne.success)
        self.assertIn("permission", ligne.detail)

    async def test_image_invalide_et_texte_trop_long(self):
        n = Notification(id=1, slug="x", channel_id="1", title="t" * 256, message="m" * 4000,
                         footer="f" * 2000, image_url="pas une adresse", icon_url="https://exemple.fr/i.png",
                         fields=[{"name": "n" * 200, "value_template": "v" * 1000} for _ in range(3)])
        embed = await N.build_embed(n)
        self.assertLessEqual(len(embed), 6000)
        self.assertIsNone(embed.image.url)
        self.assertEqual(embed.thumbnail.url, "https://exemple.fr/i.png")

    async def test_deux_envois_en_meme_temps_un_seul_fil(self):
        fil = MagicMock(spec=discord.Thread)
        fil.id, fil.archived = 77, False
        fil.send = AsyncMock(return_value=SimpleNamespace(id=1))
        salon = MagicMock(spec=discord.TextChannel)
        salon.id, salon.threads = 10, []

        async def creer(**_):
            await asyncio.sleep(0.01)
            return fil

        async def archives(**_):
            for t in ():
                yield t

        salon.create_thread = AsyncMock(side_effect=creer)
        salon.archived_threads = archives
        with patch.object(N.bot, "get_channel", lambda i: fil if i == 77 else None):
            await asyncio.gather(*(N._send_to_thread(salon, "Alarme", {"content": "x"}) for _ in range(3)))
        self.assertEqual(salon.create_thread.await_count, 1)
        self.assertEqual(fil.send.await_count, 3)


class MonitoringTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        M._etats.clear()
        self.salons = {}
        for i in (10, 20):
            salon = MagicMock(spec=discord.TextChannel)
            salon.id = i
            message = SimpleNamespace(id=1000 + i, pin=AsyncMock())
            salon.send = AsyncMock(return_value=message)
            salon.partiel = MagicMock(edit=AsyncMock(return_value=message), delete=AsyncMock())
            salon.get_partial_message = MagicMock(return_value=salon.partiel)
            self.salons[i] = salon
        self.bot = SimpleNamespace(get_channel=self.salons.get)
        self.repo = MonitoringRepository()

    async def test_changer_de_salon_retire_l_ancien_message(self):
        bloc = await self.repo.create(MonitoringBlockIn(name="Météo", channel_id="10", enabled=True))
        self.assertEqual(await M.refresh_block_now(self.bot, bloc.id), (True, None))
        await self.repo.update(bloc.id, MonitoringBlockIn(name="Météo", channel_id="20", enabled=True))
        self.assertEqual(await M.refresh_block_now(self.bot, bloc.id), (True, None))
        self.salons[10].partiel.delete.assert_awaited_once()
        self.assertEqual((await self.repo.get_by_id(bloc.id)).message_id, "1020")
        # Passage suivant : édition, pas de second message.
        await M.refresh_block_now(self.bot, bloc.id)
        self.assertEqual(self.salons[20].send.await_count, 1)

    async def test_historique_seulement_quand_l_etat_change(self):
        bloc = await self.repo.create(MonitoringBlockIn(name="Météo", channel_id="10", enabled=True))
        await M.refresh_block_now(self.bot, bloc.id)
        await M.refresh_block_now(self.bot, bloc.id)
        self.assertEqual(await LogRepository().list_recent(limit=10), [])
        edition = self.salons[10].partiel.edit
        edition.side_effect = _erreur_discord(403, discord.Forbidden, 50001)
        ok, raison = await M.refresh_block_now(self.bot, bloc.id)
        self.assertFalse(ok)
        self.assertIn("accès", raison)
        await M.refresh_block_now(self.bot, bloc.id)
        edition.side_effect = None
        await M.refresh_block_now(self.bot, bloc.id)
        self.assertEqual([l.success for l in await LogRepository().list_recent(limit=10)], [True, False])
        self.assertTrue(M.etats()[bloc.id]["ok"])

    async def test_route_etats(self):
        M._etats[3] = {"ok": False, "detail": "Salon introuvable", "quand": "2026-12-24 10:00:00"}
        r = await self.client.get("/api/monitoring/etats", headers=PERSONNE)
        self.assertEqual(r.json(), {"3": M._etats[3]})


class ImportTests(_Base):
    async def test_meme_instance_garde_messages_et_secret(self):
        repo = MonitoringRepository()
        bloc = await repo.create(MonitoringBlockIn(name="Météo", channel_id="10"))
        await repo.set_message_id(bloc.id, "555", "10")
        async with get_connection() as db:
            await db.execute("INSERT INTO settings (key, value_json) VALUES (?, ?)",
                             ("webhook_secret", '"garde-moi"'))
            await db.commit()
        tables = (await sauvegarde.exporter_tables())["tables"]
        tables["settings"] = [r for r in tables["settings"] if r["key"] != "webhook_secret"]
        await sauvegarde.importer_tables(tables)
        self.assertEqual((await repo.get_by_id(bloc.id)).message_id, "555")
        async with get_connection() as db:
            lignes = await db.execute_fetchall("SELECT value_json FROM settings WHERE key = 'webhook_secret'")
        self.assertEqual([r["value_json"] for r in lignes], ['"garde-moi"'])

        # Le fichier d'une autre instance : l'id de message n'a pas de sens ici.
        tables["monitoring_blocks"][0]["message_id"] = "999"
        await sauvegarde.importer_tables(tables)
        self.assertIsNone((await repo.get_by_id(bloc.id)).message_id)


class PagesTests(_Base):
    async def test_fichiers_statiques_versionnes(self):
        page = (await self.client.get("/dashboard", headers=PERSONNE)).text
        adresses = re.findall(r'"(/static/[^"]+)"', page)
        self.assertGreater(len(adresses), 5)
        for a in adresses:
            self.assertRegex(a, r"\?v=[0-9a-f]{12}$")
            r = await self.client.get(a)
            self.assertEqual(r.status_code, 200)
            self.assertIn("immutable", r.headers["cache-control"])
        # Une empreinte qui n'est pas (ou plus) celle du fichier : pas de cache long.
        r = await self.client.get("/static/js/api.js?v=ancienne")
        self.assertEqual(r.headers["cache-control"], "no-cache")
        self.assertEqual(statique.adresse("js/absent.js"), "/static/js/absent.js")

    async def test_compression_sauf_connecteur_claude(self):
        gzip = {"Accept-Encoding": "gzip"}
        r = await self.client.get("/dashboard", headers={**PERSONNE, **gzip})
        self.assertEqual(r.headers.get("content-encoding"), "gzip")
        r = await self.client.post("/api/mcp", headers=gzip, json={})
        self.assertIsNone(r.headers.get("content-encoding"))

    async def test_dupliquer_un_nom_long(self):
        n = await NotificationRepository().create(_notif(slug="s" * 64, title="t" * 256))
        for _ in range(2):
            r = await self.client.post(f"/api/notifications/{n.id}/duplicate", headers=PERSONNE)
            self.assertEqual(r.status_code, 201)
            self.assertLessEqual(len(r.json()["slug"]), 64)

    async def test_historique_suite_et_monitoring_masque(self):
        logs = LogRepository()
        for i in range(5):
            await logs.add(kind="send", notification_slug=f"n{i}", success=i != 2)
        await logs.add(kind="monitoring", notification_slug="Météo", success=True)
        await logs.add(kind="monitoring", notification_slug="Serveur", success=False)
        r = (await self.client.get("/api/logs?limit=3&monitoring=false", headers=PERSONNE)).json()
        self.assertEqual([l["notification_slug"] for l in r], ["Serveur", "n4", "n3"])
        r = (await self.client.get(f"/api/logs?limit=9&monitoring=false&avant_id={r[-1]['id']}",
                                   headers=PERSONNE)).json()
        self.assertEqual([l["notification_slug"] for l in r], ["n2", "n1", "n0"])
        r = (await self.client.get("/api/logs?success=false", headers=PERSONNE)).json()
        self.assertEqual([l["notification_slug"] for l in r], ["Serveur", "n2"])

    async def test_accueil_compte_les_blocs_en_echec(self):
        bloc = await MonitoringRepository().create(MonitoringBlockIn(name="Météo", enabled=True))
        self.enterContext(patch.dict(M._etats, {bloc.id: {"ok": False, "detail": "x", "quand": "x"}}, clear=True))
        with patch("app.api.routes.dashboard.ha_client.ping", AsyncMock(return_value=True)):
            r = (await self.client.get("/api/dashboard/stats", headers=PERSONNE)).json()
        self.assertEqual((r["monitoring_enabled"], r["monitoring_errors"]), (1, 1))
        self.assertIsNone(r["bot_latency_ms"])

    async def test_visite_sans_ecriture_en_base(self):
        await self.client.get("/api/auth/me", headers=PERSONNE)
        with patch("app.passerelle.get_connection", wraps=get_connection) as lire:
            await self.client.get("/api/auth/me", headers=PERSONNE)
            self.assertLessEqual(lire.call_count, 1)

    async def test_commande_enregistree_meme_si_discord_refuse(self):
        corps = {"name": "essai", "description": "x", "action_type": "message", "response_message": "ok"}
        with patch("app.bot.client.bot.is_ready", return_value=True), \
             patch("app.bot.slash_sync.sync_slash_commands", AsyncMock(return_value=False)):
            r = await self.client.post("/api/commands", json=corps, headers=PERSONNE)
        self.assertEqual(r.status_code, 201)
        self.assertIn("Discord", r.json()["avertissement"])


class ConnexionDiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_demarrage_sans_internet_reessaie(self):
        from app.bot import client

        demarrer = AsyncMock(side_effect=[OSError("pas de réseau"), OSError("pas de réseau"), None])
        with patch.object(client.bot, "start", demarrer), patch.object(client, "_fermer_session", AsyncMock()), \
             patch.object(client.asyncio, "sleep", AsyncMock()) as dormir:
            await client.start_bot()
        self.assertEqual(demarrer.await_count, 3)
        self.assertEqual([a.args[0] for a in dormir.await_args_list], [5, 15])

    async def test_jeton_refuse_reste_definitif(self):
        from app.bot import client

        with patch.object(client.bot, "start", AsyncMock(side_effect=discord.LoginFailure("non"))):
            with self.assertRaises(discord.LoginFailure):
                await client.start_bot()

    def test_app_creee(self):
        self.assertIsNotNone(create_app())
        self.assertIsNotNone(app)
