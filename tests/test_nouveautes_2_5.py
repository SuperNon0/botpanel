"""BotPanel 2.5.0 : importance, « Tu es sûr ? », alerte Home Assistant, message retiré avec
son bloc, vie de chaque notification, modification de plusieurs, posts rangés."""

import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from app import mcp_outils, sauvegarde
from app import surveillance_ha as S
from app.bot import monitoring as M
from app.bot import notifications as N
from app.bot import views as V
from app.bot.client import bot
from app.db.database import init_db
from app.db.models import HaButton, MonitoringBlockIn, NotificationButton, SlashCommandIn
from app.db.repositories import (
    LogRepository, MonitoringRepository, NotificationRepository, SettingsRepository, SlashCommandRepository,
)
from tests.test_cles_api import _Base
from tests.test_relecture_2 import PERSONNE, _btn, _erreur_discord, _notif


def _salon(classe=discord.TextChannel, **kw):
    salon = MagicMock(spec=classe, id=10, guild=SimpleNamespace(owner_id=777), **kw)
    salon.send = AsyncMock(return_value=SimpleNamespace(id=1000))
    return salon


class ImportanceTests(_Base):
    async def _envoyer(self, salon=None, **kw):
        salon = salon or _salon()
        notif = await NotificationRepository().create(_notif(**kw))
        with patch.object(bot, "is_ready", return_value=True), \
                patch.object(bot, "get_channel", return_value=salon):
            self.assertIsNotNone(await N.send_notification_object(notif, source="api"))
        return salon

    async def test_discret_arrive_sans_sonner(self):
        envoi = (await self._envoyer(importance="discret")).send.await_args.kwargs
        self.assertIs(envoi["silent"], True)
        self.assertIsNone(envoi["content"])

    async def test_normal_ne_change_rien(self):
        envoi = (await self._envoyer()).send.await_args.kwargs
        self.assertNotIn("silent", envoi)
        self.assertIsNone(envoi["content"])

    async def test_important_mentionne_le_proprietaire_ou_la_personne_choisie(self):
        self.assertEqual((await self._envoyer(importance="important")).send.await_args.kwargs["content"], "<@777>")
        envoi = (await self._envoyer(slug="b", importance="important", mention="<@42>")).send.await_args.kwargs
        self.assertEqual(envoi["content"], "<@42>")

    async def test_discret_dans_un_nouveau_post_de_forum(self):
        """discord.py 2.4 refuse `silent` à l'ouverture d'un post : l'envoi doit partir quand même."""
        forum = MagicMock(spec=discord.ForumChannel, id=10, threads=[], flags=SimpleNamespace(require_tag=False),
                          guild=SimpleNamespace(owner_id=777))

        async def aucun(**k):
            for x in ():
                yield x
        forum.archived_threads = aucun
        forum.create_thread = AsyncMock(return_value=SimpleNamespace(
            message=SimpleNamespace(id=1), thread=SimpleNamespace(id=2, name="Infos")))
        await self._envoyer(forum, importance="discret", thread_mode="forum", group_name="Infos")
        self.assertNotIn("silent", forum.create_thread.await_args.kwargs)

    async def test_importance_inconnue_refusee(self):
        r = await self.client.post("/api/notifications", headers=PERSONNE,
                                   json={**_notif().model_dump(), "importance": "énorme"})
        self.assertEqual(r.status_code, 422)


def _interaction(custom_id, message_id=555):
    i = MagicMock(spec=discord.Interaction)
    i.type = discord.InteractionType.component
    i.data = {"custom_id": custom_id}
    i.message = SimpleNamespace(id=message_id)
    i.channel_id = 10
    i.user = SimpleNamespace(id=7, name="noe")
    i.response = MagicMock(send_message=AsyncMock(), edit_message=AsyncMock(), defer=AsyncMock())
    i.followup = MagicMock(send=AsyncMock())
    i.edit_original_response = AsyncMock()
    return i


class ConfirmationTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.action = self.enterContext(patch.object(
            V, "run_button_action", AsyncMock(return_value=(True, "light.turn_on", "✅ Fait"))))

    async def _notification(self, confirm=True):
        n = await NotificationRepository().create(_notif(buttons=[_btn("Garage", style="danger", confirm=confirm)]))
        return n, f"bp:btn:{n.id}:{n.buttons[0].id}"

    async def _question(self, custom_id):
        """Clique et renvoie les identifiants (Oui, Annuler) de la question posée."""
        i = _interaction(custom_id)
        self.assertTrue(await V.dispatch_interaction(i))
        self.action.assert_not_awaited()
        appel = i.response.send_message.await_args
        self.assertTrue(appel.kwargs["ephemeral"])
        self.assertIn("Tu es sûr", appel.args[0])
        return [b.custom_id for b in appel.kwargs["view"].children]

    async def test_sans_confirmation_l_action_part_tout_de_suite(self):
        _, cid = await self._notification(confirm=False)
        i = _interaction(cid)
        await V.dispatch_interaction(i)
        self.action.assert_awaited_once()
        i.followup.send.assert_awaited_once()

    async def test_oui_lance_l_action_une_fois_et_garde_le_message_d_origine(self):
        n, cid = await self._notification()
        oui, _ = await self._question(cid)
        # Discord rapporte alors l'identifiant de la question, pas celui de la notification.
        i = _interaction(oui, message_id=999)
        self.assertTrue(await V.dispatch_interaction(i))
        self.action.assert_awaited_once()
        self.assertEqual(self.action.await_args.kwargs["message_id"], "555")
        i.edit_original_response.assert_awaited_once()
        self.assertIsNone(i.edit_original_response.await_args.kwargs["view"])
        clics = await LogRepository().list_recent(kind="button")
        self.assertEqual([(c.message_id, c.success) for c in clics], [("555", True)])
        self.assertEqual((await NotificationRepository().stats(n.id))[n.id].clics, 1)

    async def test_annuler_ne_lance_rien(self):
        _, cid = await self._notification()
        _, non = await self._question(cid)
        i = _interaction(non)
        self.assertTrue(await V.dispatch_interaction(i))
        self.action.assert_not_awaited()
        self.assertIsNone(i.response.edit_message.await_args.kwargs["view"])
        self.assertEqual(await LogRepository().list_recent(kind="button"), [])

    async def test_bouton_disparu_entre_la_question_et_le_oui(self):
        n, cid = await self._notification()
        oui, _ = await self._question(cid)
        await NotificationRepository().update(n.id, _notif(buttons=[]))
        i = _interaction(oui)
        await V.dispatch_interaction(i)
        self.action.assert_not_awaited()
        self.assertIn("n'existe plus", i.response.edit_message.await_args.kwargs["content"])

    async def test_bouton_sous_une_commande(self):
        cmd = await SlashCommandRepository().create(SlashCommandIn(
            name="nas", description="x", action_type="message", reply_template="y",
            buttons=[HaButton(label="Éteindre", ha_service="switch.turn_off", confirm=True)]))
        oui, _ = await self._question(f"bp:cbtn:{cmd.id}:0")
        self.assertLessEqual(len(oui), 100)         # limite de Discord
        await V.dispatch_interaction(_interaction(oui))
        self.action.assert_awaited_once()

    async def test_le_oui_ne_sert_qu_aux_boutons_d_action(self):
        self.assertFalse(await V.dispatch_interaction(_interaction("bp:oui:1:delete:3")))

    def test_un_lien_ne_demande_rien(self):
        self.assertFalse(NotificationButton(label="Voir", action="link", url="https://x.fr", confirm=True).confirm)


class SurveillanceHaTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.probleme = ""
        self.envois = []
        self.parti = True

        async def envoyer(notif, variables, **kw):
            self.envois.append((notif.slug, notif.id, variables))
            return object() if self.parti else None

        async def probleme():
            return self.probleme
        self.enterContext(patch.object(S, "send_notification_object", envoyer))
        self.enterContext(patch.object(S.ha_client, "probleme", probleme))
        self.enterContext(patch.dict(M._etats, clear=True))

    async def _vieillir(self, minutes):
        """Comme si la panne en cours avait commencé plus tôt."""
        etat = await SettingsRepository().get(S.REGLAGE, {})
        etat["ha"]["debut"] = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat(timespec="seconds")
        await SettingsRepository().set(S.REGLAGE, etat)

    async def test_une_alerte_puis_un_retour_avec_la_duree(self):
        self.probleme = "Il est injoignable."
        await S.passage()
        self.assertEqual(self.envois, [])            # moins de 5 minutes
        await self._vieillir(12)
        await S.passage()
        await S.passage()
        self.assertEqual([e[0] for e in self.envois], ["ha_en_panne"])
        self.assertEqual(self.envois[0][2]["probleme"], "Il est injoignable.")
        self.probleme = ""
        await S.passage()
        self.assertEqual([e[0] for e in self.envois], ["ha_en_panne", "ha_retabli"])
        self.assertIn("12", self.envois[1][2]["duree"])
        self.assertEqual(await SettingsRepository().get(S.REGLAGE, {}), {})

    async def test_coupure_courte_sans_message(self):
        self.probleme = "Il est injoignable."
        await S.passage()
        self.probleme = ""
        await S.passage()
        self.assertEqual(self.envois, [])

    async def test_alerte_pas_partie_reessayee(self):
        self.probleme, self.parti = "Il est injoignable.", False
        await S.passage()
        await self._vieillir(6)
        await S.passage()
        self.parti = True
        await S.passage()
        await S.passage()
        self.assertEqual(len(self.envois), 2)

    async def test_notification_du_meme_nom_utilisee(self):
        n = await NotificationRepository().create(_notif(slug="ha_en_panne"))
        self.probleme = "Il est injoignable."
        await S.passage()
        await self._vieillir(6)
        await S.passage()
        self.assertEqual(self.envois[0][1], n.id)

    async def _bloc(self, detail):
        b = await MonitoringRepository().create(MonitoringBlockIn(
            name="Serveur", channel_id="10", enabled=True, interval_seconds=60))
        depuis = (datetime.now(timezone.utc) - timedelta(minutes=8)).isoformat(timespec="seconds")
        M._etats[b.id] = {"ok": False, "detail": detail, "depuis": depuis, "quand": "x"}
        return b

    async def test_bloc_de_monitoring_en_echec_puis_retabli(self):
        b = await self._bloc("Salon introuvable.")
        await S.passage()
        await S.passage()
        self.assertEqual([(e[0], e[2]["bloc"]) for e in self.envois], [("monitoring_en_panne", "Serveur")])
        M._etats[b.id] = {"ok": True, "detail": None, "depuis": None, "quand": "x"}
        await S.passage()
        self.assertEqual([e[0] for e in self.envois], ["monitoring_en_panne", "monitoring_retabli"])

    async def test_panne_de_discord_pas_comptee(self):
        await self._bloc("Discord a répondu 503.")
        await S.passage()
        self.assertEqual(self.envois, [])

    async def test_bloc_en_echec_reessaye_chaque_minute_au_debut(self):
        b = (await self._bloc("Salon introuvable.")).model_copy(update={"interval_seconds": 3600})
        self.assertEqual(M._attente(b), 60)
        M._etats[b.id]["depuis"] = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
        self.assertEqual(M._attente(b), 3600)
        M._etats.clear()
        self.assertEqual(M._attente(b), 3600)


class MessageDuBlocTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.message = MagicMock(delete=AsyncMock())
        salon = _salon()
        salon.get_partial_message = MagicMock(return_value=self.message)
        self.enterContext(patch.object(bot, "is_ready", return_value=True))
        self.enterContext(patch.object(M, "_get_channel", AsyncMock(return_value=salon)))
        self.repo = MonitoringRepository()
        self.bloc = await self.repo.create(MonitoringBlockIn(name="NAS", channel_id="10", enabled=False))
        await self.repo.set_message_id(self.bloc.id, "888", "10")

    async def _supprimer(self, suite=""):
        r = await self.client.delete(f"/api/monitoring/{self.bloc.id}{suite}", headers=PERSONNE)
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(await self.repo.get_by_id(self.bloc.id))
        return r.json()["message_efface"]

    async def test_supprimer_efface_le_message_seulement_si_demande(self):
        self.assertIsNone(await self._supprimer())
        self.message.delete.assert_not_awaited()

    async def test_supprimer_avec_le_message(self):
        self.assertIs(await self._supprimer("?effacer_message=true"), True)
        self.message.delete.assert_awaited_once()

    async def test_refus_de_discord_dit_et_bloc_supprime_quand_meme(self):
        self.message.delete.side_effect = _erreur_discord(403, discord.Forbidden)
        self.assertIs(await self._supprimer("?effacer_message=true"), False)

    async def test_message_deja_efface_a_la_main(self):
        self.message.delete.side_effect = _erreur_discord(404, discord.NotFound)
        self.assertIs(await self._supprimer("?effacer_message=true"), True)

    async def test_arreter_en_effacant_oublie_le_message(self):
        corps = MonitoringBlockIn(name="NAS", channel_id="10", enabled=False).model_dump()
        r = await self.client.put(f"/api/monitoring/{self.bloc.id}?effacer_message=true", json=corps, headers=PERSONNE)
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["message_id"])
        self.message.delete.assert_awaited_once()

    async def test_outil_claude_efface_par_defaut(self):
        texte = await mcp_outils.HANDLERS["delete_monitoring"]({"id": self.bloc.id})
        self.assertIn("effacé", texte)
        self.message.delete.assert_awaited_once()


class VieTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.repo = NotificationRepository()
        self.n = await self.repo.create(_notif())

    async def _note(self, **kw):
        await LogRepository().add(**{"kind": "send", "notification_id": self.n.id, "notification_slug": "porte", **kw})

    async def test_compte_envois_echecs_et_clics_sans_les_essais(self):
        await self._note()
        await self._note()
        await self._note(source="test")
        await self._note(success=False)
        await self._note(kind="button")
        await self._note(kind="snooze")
        r = await self.client.get("/api/notifications/stats", headers=PERSONNE)
        vie = r.json()[str(self.n.id)]
        self.assertEqual((vie["envois"], vie["echecs"], vie["clics"]), (2, 1, 2))
        self.assertFalse(vie["endormie"])

    async def test_l_historique_vide_ne_remet_pas_les_compteurs_a_zero(self):
        await self._note()
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.execute("DELETE FROM notification_logs")
        self.assertEqual((await self.repo.stats(self.n.id))[self.n.id].envois, 1)

    async def test_rien_depuis_trois_mois(self):
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.execute("UPDATE notifications SET created_at = datetime('now', '-100 days')")
        self.assertTrue((await self.repo.stats())[self.n.id].endormie)
        await self._note()
        self.assertFalse((await self.repo.stats())[self.n.id].endormie)

    async def test_reprise_de_l_historique_une_seule_fois(self):
        await self._note()
        await self._note(success=False)
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.execute("DROP TABLE notification_stats")      # une base de la 2.4.0
        await init_db()
        await init_db()
        vie = (await self.repo.stats())[self.n.id]
        self.assertEqual((vie.envois, vie.echecs), (1, 1))

    async def test_import_garde_les_compteurs(self):
        await self._note()
        await sauvegarde.importer_tables((await sauvegarde.exporter_tables())["tables"])
        self.assertEqual((await self.repo.stats())[self.n.id].envois, 1)

    async def test_supprimer_la_notification_supprime_sa_vie(self):
        await self._note()
        await self.repo.delete(self.n.id)
        await self._note(kind="button")                       # clic sur un vieux message
        self.assertEqual(await self.repo.stats(), {})


class LotTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.repo = NotificationRepository()
        self.a = await self.repo.create(_notif(slug="a", list_group="Maison", buttons=[_btn("Un")]))
        self.b = await self.repo.create(_notif(slug="b", channel_id="20", color=0xFF0000,
                                               thread_mode="forum", group_name="Infos"))

    async def _lot(self, statut=200, **kw):
        r = await self.client.post("/api/notifications/lot", headers=PERSONNE,
                                   json={"ids": [self.a.id, self.b.id], **kw})
        self.assertEqual(r.status_code, statut, r.text)
        return r.json()

    async def test_apercu_ne_change_rien(self):
        r = await self._lot(color=0xFF0000, apercu=True)
        self.assertEqual([m["id"] for m in r["modifiees"]], [self.a.id])
        self.assertEqual(r["modifiees"][0]["apres"], {"color": 0xFF0000})
        self.assertEqual(r["identiques"], 1)
        self.assertEqual((await self.repo.get_by_id(self.a.id)).color, self.a.color)

    async def test_seuls_les_champs_demandes_changent(self):
        await self._lot(importance="discret", list_group="Nuit")
        for avant in (self.a, self.b):
            apres = await self.repo.get_by_id(avant.id)
            change = {"importance", "list_group", "updated_at"}
            self.assertEqual(apres.model_dump(exclude=change), avant.model_dump(exclude=change))
            self.assertEqual((apres.importance, apres.list_group), ("discret", "Nuit"))
        await self._lot(list_group="")
        self.assertIsNone((await self.repo.get_by_id(self.a.id)).list_group)

    async def test_vers_un_forum_chacune_garde_son_post(self):
        await self._lot(channel_id="30", forum=True)
        a, b = await self.repo.get_by_id(self.a.id), await self.repo.get_by_id(self.b.id)
        self.assertEqual((a.thread_mode, a.group_name, a.channel_id), ("forum", "Porte", "30"))
        self.assertEqual((b.thread_mode, b.group_name, b.channel_id), ("forum", "Infos", "30"))
        await self._lot(channel_id="30", forum=True, post="Tout")
        self.assertEqual((await self.repo.get_by_id(self.b.id)).group_name, "Tout")

    async def test_d_un_forum_vers_un_salon(self):
        await self._lot(channel_id="40")
        b = await self.repo.get_by_id(self.b.id)
        self.assertEqual((b.thread_mode, b.group_name, b.channel_id), ("none", None, "40"))

    async def test_notification_disparue_rien_n_est_change(self):
        await self.repo.delete(self.b.id)
        await self._lot(statut=404, color=1)
        self.assertEqual((await self.repo.get_by_id(self.a.id)).color, self.a.color)

    async def test_sans_etre_connecte(self):
        r = await self.client.post("/api/notifications/lot", json={"ids": [self.a.id], "color": 1})
        self.assertEqual(r.status_code, 401)


class PostsRangesTests(_Base):
    async def _posts(self, archives):
        def fil(i, nom, range_=False):
            return SimpleNamespace(id=i, name=nom, message_count=3, archived=range_)
        forum = MagicMock(spec=discord.ForumChannel, threads=[fil(1, "Zinc"), fil(2, "Alarme")])
        forum.archived_threads = lambda **k: archives([fil(3, "Ancien", True), fil(2, "Alarme", True)])
        with patch.object(bot, "is_ready", return_value=True), patch.object(bot, "get_channel", return_value=forum):
            r = await self.client.get("/api/discord/forum-posts?channel_id=30", headers=PERSONNE)
        self.assertEqual(r.status_code, 200, r.text)
        return [(p["name"], p["archived"]) for p in r.json()]

    async def test_actifs_d_abord_puis_ranges_sans_doublon(self):
        async def archives(fils):
            for f in fils:
                yield f
        self.assertEqual(await self._posts(archives), [("Alarme", False), ("Zinc", False), ("Ancien", True)])

    async def test_ranges_illisibles_les_actifs_restent(self):
        async def archives(fils):
            raise _erreur_discord(403, discord.Forbidden)
            yield
        self.assertEqual(await self._posts(archives), [("Alarme", False), ("Zinc", False)])


class ConfigEtOutilsTests(_Base):
    async def test_config_aller_retour(self):
        n = await NotificationRepository().create(_notif(importance="discret", buttons=[_btn("Un", confirm=True)]))
        cfg = (await self.client.get(f"/api/notifications/{n.id}/config", headers=PERSONNE)).text
        with patch.object(bot, "is_ready", return_value=False):
            r = await self.client.post("/api/notifications/config/lire", headers=PERSONNE, json={"texte": cfg})
        self.assertEqual(r.status_code, 200, r.text)
        lue = r.json()["notification"]
        self.assertEqual((lue["importance"], lue["buttons"][0]["confirm"]), ("discret", True))

    async def test_outils_claude(self):
        with patch.object(bot, "is_ready", return_value=False):
            await mcp_outils.HANDLERS["create_notification"]({
                "slug": "garage", "title": "Garage", "message": "ouvert", "channel_id": "10", "importance": "important",
                "buttons": [{"label": "Fermer", "action": "ha", "ha_service": "cover.close_cover", "confirm": True}]})
        n = await NotificationRepository().get_by_slug("garage")
        self.assertEqual((n.importance, n.buttons[0].confirm), ("important", True))
        await mcp_outils.HANDLERS["update_notification"]({"slug": "garage", "title": "Porte du garage"})
        n = await NotificationRepository().get_by_slug("garage")
        self.assertEqual((n.importance, n.buttons[0].confirm), ("important", True))
        self.assertIn("aucun envoi noté", await mcp_outils.HANDLERS["list_notifications"]({}))


if __name__ == "__main__":
    unittest.main()
