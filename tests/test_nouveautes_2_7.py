"""BotPanel 2.7.0 : détails repliés, menu « … », formulaires et Snooze au choix.

On contrôle ce qui part vraiment à Discord (JSON des messages et des formulaires) et ce que
reçoit l'action au retour des réponses.
"""

import datetime as dt
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord
from pydantic import ValidationError

from app import mcp_outils, notif_config
from app.bot import ha_actions, rappels
from app.bot import notifications as N
from app.bot import views as V
from app.bot.client import bot
from app.bot.mise_en_page import _couper
from app.bot.webhooks import store_message_vars
from app.db.database import get_connection, init_db
from app.db.models import HaButton, MonitoringBlockIn, NotificationButton, SlashCommandIn, choix_du_snooze
from app.db.repositories import LogRepository, MonitoringRepository, NotificationRepository, SlashCommandRepository
from app.heures import PARIS
from tests import test_messages_enrichis
from tests.test_cles_api import _Base
from tests.test_nouveautes_2_5 import _interaction, _salon
from tests.test_relecture_2 import PERSONNE, _btn, _notif

RANGEE, BOUTON, SECTION, TEXTE, GALERIE, TRAIT, PLIS, MENU, ACTION = 1, 2, 9, 10, 12, 14, 24, 25, 26
IMAGE = "https://exemple.fr/a.png"
PIECE = {"label": "Quelle pièce ?", "options": [
    {"label": "Salon", "value": "light.salon", "default": True}, {"label": "Cuisine", "value": "light.cuisine"}]}


def _reponse(custom_id, message_id=555, **reponses):
    """Les réponses à un formulaire, comme Discord les renvoie."""
    i = _interaction(custom_id, message_id=message_id)
    i.type = discord.InteractionType.modal_submit
    i.data["components"] = [
        {"type": 18, "component": {"custom_id": nom, **({"values": v} if isinstance(v, list) else {"value": v})}}
        for nom, v in reponses.items()]
    i.message.delete = AsyncMock()
    return i


async def _formulaire(interaction) -> dict:
    """Le JSON du formulaire ouvert par ce clic."""
    interaction.response.send_modal = AsyncMock()
    assert await V.dispatch_interaction(interaction)
    fenetre = interaction.response.send_modal.await_args.args[0]
    assert fenetre.is_finished()        # discord.py ne la garde pas en mémoire
    return json.loads(json.dumps(fenetre.to_dict()))


class ReglesTests(unittest.TestCase):
    def test_question(self):
        b = _btn("A", form=[PIECE, {"label": "Durée", "options": {"Court": 5, "Long": 60}}, {"label": "Mot", "type": "text"}],
                 confirm=True)
        self.assertEqual([q.name for q in b.form], ["quelle_piece", "duree", "mot"])
        self.assertEqual([o.value for o in b.form[1].options], ["5", "60"])
        self.assertFalse(b.confirm)      # « Envoyer » vaut déjà confirmation
        self.assertEqual(_btn("L", action="link", url="https://a.fr", form=[PIECE]).form, [])

    def test_formulaire_refuse_avant_discord(self):
        for form in ([{"label": "Seul", "options": ["un"]}], [PIECE, PIECE], [{"label": "x" * 46, "type": "text"}],
                     [{"label": "Double", "options": ["a", "a"]}], [{"label": f"q{i}", "type": "text"} for i in range(6)]):
            with self.subTest(form=form), self.assertRaises(ValidationError):
                _btn("A", form=form)

    def test_menu_de_8_actions_au_plus(self):
        _notif(buttons=[_btn(str(i), menu=True) for i in range(8)], blocks=[])
        with self.assertRaisesRegex(ValidationError, "8 au plus"):
            _notif(buttons=[_btn(str(i), menu=True) for i in range(9)], blocks=[])
        # Sans mise en page enrichie, ce sont des boutons normaux.
        self.assertEqual(len(_notif(buttons=[_btn(str(i), menu=True) for i in range(9)]).buttons), 9)

    def test_bouton_du_menu_jamais_a_cote_d_un_texte(self):
        n = _notif(buttons=[_btn("A", menu=True)], blocks=[{"type": "text", "text": "x", "button": 0}])
        self.assertIsNone(next(b for b in n.blocks if b.type == "text").button)

    def test_plis_comptes_dans_les_40_elements(self):
        textes = [{"type": "text", "text": "x", "fold": "Un"}] * 35     # cadre, mention, pied, titre et 1 pli : 40
        _notif(blocks=textes)
        with self.assertRaisesRegex(ValidationError, "41 éléments"):
            _notif(blocks=textes + [{"type": "separator"}])

    def test_choix_du_snooze(self):
        self.assertEqual(choix_du_snooze([15, "60", "20h", "9:30", "060"]), ["15", "60", "20:00", "09:30"])
        for faux in (["15"], ["demain", "15"], ["25:00", "15"], ["0", "15"]):
            with self.subTest(faux=faux), self.assertRaises(ValueError):
                choix_du_snooze(faux)


class QuandTests(unittest.TestCase):
    def test_echeance_et_mots(self):
        soir = dt.datetime(2026, 12, 24, 21, 30)
        matin = dt.datetime(2026, 12, 24, 8, 0)
        for choix, maintenant, attendu, mots in (
            ("15", soir, dt.datetime(2026, 12, 24, 21, 45), "dans 15 minutes"),
            ("60", soir, dt.datetime(2026, 12, 24, 22, 30), "dans 1 heure"),
            ("90", soir, dt.datetime(2026, 12, 24, 23, 0), "dans 1 h 30"),
            ("20:00", matin, dt.datetime(2026, 12, 24, 20, 0), "ce soir à 20:00"),
            ("20:00", soir, dt.datetime(2026, 12, 25, 20, 0), "demain à 20:00"),
            ("09:00", soir, dt.datetime(2026, 12, 25, 9, 0), "demain matin à 9:00"),
            ("09:00", matin, dt.datetime(2026, 12, 24, 9, 0), "aujourd'hui à 9:00"),
        ):
            with self.subTest(choix=choix, maintenant=maintenant):
                self.assertEqual(rappels.echeance(choix, maintenant), attendu)
                self.assertEqual(rappels.en_mots(choix, maintenant), mots)


    def test_heure_de_paris_meme_sur_un_serveur_en_utc(self):
        midi_utc = dt.datetime(2026, 7, 14, 12, 0, tzinfo=dt.timezone.utc)
        quand = rappels.echeance("20:00", midi_utc.astimezone(PARIS))
        self.assertEqual(quand.astimezone(dt.timezone.utc), midi_utc.replace(hour=18))
        # La nuit du changement d'heure, 60 minutes restent 60 minutes.
        nuit = dt.datetime(2026, 10, 25, 2, 30, tzinfo=PARIS)
        self.assertEqual(rappels.echeance("60", nuit).timestamp() - nuit.timestamp(), 3600)


class PlisEtMenuTests(_Base):
    _envoyer = test_messages_enrichis.EnvoiTests._envoyer

    async def test_plis(self):
        _, cadre, charge = await self._envoyer({"n": "5", "journal": "ligne 1\nligne 2"}, blocks=[
            {"type": "main"},
            {"type": "text", "text": "{var:journal}", "fold": "Détail de {var:n} machines", "fold_hint": "Durée et taille"},
            {"type": "images", "urls": [IMAGE], "fold": "Détail de {var:n} machines"},
            {"type": "text", "text": "1,2 To", "fold": "Espace restant", "fold_open": True},
            {"type": "text", "text": "{var:rien}", "fold": "Vide"},
            {"type": "separator"},
            {"type": "text", "text": "fin", "fold": "Après"}])
        self.assertEqual(charge["flags"], 1 << 15)
        self.assertEqual([c["type"] for c in cadre], [TEXTE, PLIS, TRAIT, PLIS])
        un, deux = cadre[1]["items"]     # « Vide » n'a rien à montrer : pas de pli
        self.assertEqual((un["label"], un["description"], un["expanded"]), ("Détail de 5 machines", "Durée et taille", False))
        self.assertEqual([c["type"] for c in un["components"]], [TEXTE, GALERIE])
        self.assertEqual((deux["label"], deux["expanded"]), ("Espace restant", True))
        self.assertNotIn("description", deux)

    async def test_long_rapport_coupe_garde_son_cadre_de_code(self):
        _, cadre, _ = await self._envoyer({"journal": "INFO: une ligne\n" * 900}, footer="Proxmox", blocks=[
            {"type": "main"}, {"type": "text", "text": "```\n{var:journal}\n```", "fold": "Rapport complet"}])
        rapport = cadre[1]["items"][0]["components"][0]["content"]
        self.assertTrue(rapport.startswith("```\n") and rapport.endswith("…\n```"), rapport[-20:])
        self.assertEqual(rapport.count("```"), 2)
        titre, pied = cadre[0]["content"], cadre[-1]["content"]
        self.assertLessEqual(len(titre) + len("Rapport complet") + len(rapport) + len(pied), 4000)

    def test_coupe_a_toutes_les_longueurs(self):
        texte = "avant ```code``` puis ```\nlong journal\n``` fin"
        for limite in range(len(texte) + 1):
            coupe = _couper(texte, limite)
            self.assertLessEqual(len(coupe), limite)
            self.assertEqual(coupe.count("```") % 2, 0, (limite, coupe))

    async def test_plus_de_10_plis(self):
        _, cadre, _ = await self._envoyer(blocks=[{"type": "text", "text": "x", "fold": str(i)} for i in range(12)])
        self.assertEqual([len(c["items"]) for c in cadre if c["type"] == PLIS], [10, 2])

    async def test_boutons_replies_et_grande_image_dehors(self):
        _, cadre, _ = await self._envoyer(image_url=IMAGE, buttons=[_btn("A")], blocks=[
            {"type": "main"}, {"type": "buttons", "fold": "Actions"}])
        self.assertEqual([c["type"] for c in cadre], [TEXTE, GALERIE, PLIS])
        self.assertEqual(cadre[2]["items"][0]["components"][0]["type"], RANGEE)

    async def test_menu(self):
        boutons = [_btn("Tout éteindre"), _btn("Cinéma", menu=True, menu_group="Ambiances", emoji="🎬"),
                   _btn("Salon", menu=True, menu_group="Pièces", description="Allumé à {var:pct} %"),
                   _btn("Repas", menu=True, menu_group="Ambiances", style="danger"),
                   _btn("Ouvrir", action="link", url="{var:lien}", menu=True)]
        _, cadre, _ = await self._envoyer({"pct": 80, "lien": "https://exemple.fr"}, buttons=boutons,
                                          delete_button=True, blocks=[])
        rangee = cadre[-1]
        self.assertEqual([c["type"] for c in rangee["components"]], [BOUTON, BOUTON, MENU])
        groupes = rangee["components"][-1]["groups"]
        self.assertEqual([g.get("label") for g in groupes], ["Ambiances", "Pièces", None])
        cinema, repas = groupes[0]["components"]
        self.assertEqual((cinema["type"], cinema["style"], cinema["emoji"]["name"]), (ACTION, 1, "🎬"))
        self.assertTrue(cinema["custom_id"].startswith("bp:btn:"))
        self.assertEqual(repas["style"], 2)
        self.assertEqual(groupes[1]["components"][0]["description"], "Allumé à 80 %")
        lien = groupes[2]["components"][0]
        self.assertEqual((lien["style"], lien["url"]), (3, "https://exemple.fr"))
        self.assertNotIn("custom_id", lien)

    async def test_mise_en_page_refusee_l_alerte_arrive_en_classique(self):
        refus = discord.HTTPException(SimpleNamespace(status=400, reason="Bad Request"), {"code": 50035, "message": "Invalid"})
        notif = await NotificationRepository().create(_notif(
            buttons=[_btn("A", menu=True)], blocks=[{"type": "text", "text": "x", "fold": "D"}]))
        salon = _salon()
        normal = salon.send.return_value
        with patch.object(bot, "get_channel", return_value=salon):
            salon.send.side_effect = [refus, normal]
            self.assertIs(await N.send_notification_object(notif, source="api"), normal)
            envoi = salon.send.await_args.kwargs
            self.assertEqual(envoi["embed"].title, "Porte")
            self.assertEqual([b.label for b in envoi["view"].children], ["A"])
            dernier = (await LogRepository().list_recent(kind="send"))[0]
            self.assertTrue(dernier.success)
            self.assertIn("mise en page refusée", dernier.detail)
            # Un essai montre l'erreur, il ne la cache pas.
            salon.send.side_effect = [refus, normal]
            self.assertIsNone(await N.send_notification_object(notif, source="test"))

    async def test_discord_py_ne_garde_aucun_message(self):
        for blocs in (None, []):
            salon = _salon()
            notif = _notif(slug="a" if blocs is None else "b", buttons=[_btn("A")], blocks=blocs)
            with patch.object(bot, "get_channel", return_value=salon):
                await N.send_notification_object(await NotificationRepository().create(notif))
            self.assertTrue(salon.send.await_args.kwargs["view"].is_finished())


class FormulaireTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.ha = self.enterContext(patch.object(ha_actions.ha_client, "call_service", AsyncMock()))

    async def _bouton(self, **kw):
        n = await NotificationRepository().create(_notif(buttons=[
            NotificationButton(**{"label": "Allumer", "ha_service": "light.turn_on", **kw})]))
        return f"bp:btn:{n.id}:{n.buttons[0].id}"

    async def test_question_puis_action_home_assistant(self):
        cid = await self._bouton(ha_entity_id="{var:quelle_piece}", ha_data_json='{"brightness_pct": "{var:niveau|50}"}',
                                 form=[PIECE])
        fenetre = await _formulaire(_interaction(cid))
        self.ha.assert_not_awaited()
        self.assertEqual(fenetre["title"], "Allumer")
        self.assertLessEqual(len(fenetre["custom_id"]), 100)
        champ = fenetre["components"][0]
        self.assertEqual((champ["type"], champ["label"], champ["component"]["type"]), (18, "Quelle pièce ?", 21))
        self.assertEqual([(o["value"], o.get("default")) for o in champ["component"]["options"]],
                         [("light.salon", True), ("light.cuisine", False)])

        i = _reponse(fenetre["custom_id"], quelle_piece="light.cuisine")
        self.assertTrue(await V.dispatch_interaction(i))
        self.ha.assert_awaited_once_with("light", "turn_on", {"entity_id": "light.cuisine", "brightness_pct": "50"})
        i.followup.send.assert_awaited_once()
        clic = (await LogRepository().list_recent(kind="button"))[0]
        self.assertEqual((clic.success, clic.message_id), (True, "555"))
        self.assertIn("quelle_piece : light.cuisine", clic.detail)

    async def test_cases_cochees_et_variables_du_message(self):
        cid = await self._bouton(ha_entity_id="{var:pieces}", ha_data_json='{"film": "{var:film}", "ou": "vers {var:pieces}"}',
                                 form=[{**PIECE, "name": "pieces", "type": "checks", "required": False}])
        champ = (await _formulaire(_interaction(cid)))["components"][0]["component"]
        self.assertEqual((champ["type"], champ["min_values"], champ["max_values"], champ["required"]), (22, 0, 2, False))
        await store_message_vars("555", {"film": "Dune"})
        await V.dispatch_interaction(_reponse(cid.replace("bp:", "bp:form:", 1), pieces=["light.salon", "light.cuisine"]))
        self.ha.assert_awaited_once_with("light", "turn_on", {
            "entity_id": ["light.salon", "light.cuisine"], "film": "Dune", "ou": "vers light.salon, light.cuisine"})

    async def test_rien_de_choisi_ne_vise_pas_toute_la_maison(self):
        cid = await self._bouton(ha_entity_id="{var:pieces}",
                                 form=[{**PIECE, "name": "pieces", "type": "checks", "required": False}])
        await V.dispatch_interaction(_reponse(cid.replace("bp:", "bp:form:", 1), pieces=[]))
        self.ha.assert_not_awaited()
        self.assertFalse((await LogRepository().list_recent(kind="button"))[0].success)

    async def test_webhook_recoit_les_reponses(self):
        cid = await self._bouton(action="webhook", ha_service=None, url="https://exemple.fr/{var:mot}",
                                 ha_data_json='{"m": "{var:mot}"}', form=[{"label": "Mot", "type": "text"}])
        champ = (await _formulaire(_interaction(cid)))["components"][0]["component"]
        self.assertEqual((champ["type"], champ["custom_id"], champ["required"]), (4, "mot", True))
        with patch("app.bot.webhooks.httpx.AsyncClient") as client:
            post = client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=SimpleNamespace(status_code=200, json=lambda: {"message": "Ajouté"}))
            i = _reponse(cid.replace("bp:", "bp:form:", 1), mot="pomme")
            await V.dispatch_interaction(i)
        self.assertEqual(post.await_args.args[0], "https://exemple.fr/pomme")
        corps = json.loads(post.await_args.kwargs["content"])
        self.assertEqual((corps["form"], corps["vars"], corps["data"]), ({"mot": "pomme"}, {"mot": "pomme"}, {"m": "pomme"}))
        self.assertEqual(i.followup.send.await_args.args[0], "Ajouté")

    async def test_sous_une_commande_et_sous_un_bloc_de_monitoring(self):
        bouton = HaButton(label="Allumer", ha_service="light.turn_on", ha_entity_id="{var:quelle_piece}", form=[PIECE])
        cmd = await SlashCommandRepository().create(SlashCommandIn(
            name="lum", description="x", action_type="message", reply_template="y", buttons=[bouton]))
        bloc = await MonitoringRepository().create(MonitoringBlockIn(
            name="Salon", config_json=json.dumps({"buttons": [bouton.model_dump()]})))
        self.enterContext(patch("app.bot.monitoring.refresh_block_now", AsyncMock(return_value=(True, ""))))
        self.enterContext(patch.object(V.asyncio, "sleep", AsyncMock()))
        for cid in (V.cid_command_button(cmd.id, 0, bouton), V.cid_monitoring_button(bloc.id, 0, bouton)):
            with self.subTest(cid=cid):
                self.ha.reset_mock()
                fenetre = await _formulaire(_interaction(cid))
                await V.dispatch_interaction(_reponse(fenetre["custom_id"], quelle_piece="light.cuisine"))
                self.ha.assert_awaited_once_with("light", "turn_on", {"entity_id": "light.cuisine"})

    async def test_bouton_retire_pendant_que_le_formulaire_est_ouvert(self):
        i = _reponse("bp:form:btn:1:99", x="y")
        self.assertTrue(await V.dispatch_interaction(i))
        self.ha.assert_not_awaited()
        self.assertTrue(i.response.send_message.await_args.kwargs["ephemeral"])

    async def test_identifiant_inattendu_ignore(self):
        for cid in ("bp:form", "bp:form:del:1", "bp:form:oui:5:btn:1:2", "autre:form:btn:1:2"):
            with self.subTest(cid=cid):
                self.assertFalse(await V.dispatch_interaction(_reponse(cid)))


class SnoozeTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.enterContext(patch.object(bot, "wait_until_ready", AsyncMock()))
        self.envoi = self.enterContext(patch.object(N, "send_notification_object", AsyncMock()))

    async def asyncTearDown(self):
        for tache in list(rappels._taches.values()):
            tache.cancel()
        rappels._taches.clear()
        await super().asyncTearDown()

    async def _en_base(self):
        async with get_connection() as db:
            return [dict(r) for r in await db.execute_fetchall("SELECT * FROM rappels")]

    async def test_au_choix(self):
        n = await NotificationRepository().create(_notif(snooze_button=True, snooze_choices=["60", "20:00"]))
        await store_message_vars("555", {"film": "Dune"})
        _, (bouton,) = await V.build_notification_buttons(n)
        self.assertEqual(bouton.label, "Me le rappeler…")
        fenetre = await _formulaire(_interaction(bouton.custom_id))
        quand, options = (c["component"] for c in fenetre["components"])
        self.assertEqual([o["value"] for o in quand["options"]], ["60", "20:00"])
        self.assertEqual(quand["options"][0]["label"], "Dans 1 heure")
        self.assertFalse(options["required"])

        i = _reponse(fenetre["custom_id"], quand="60", options=["discret"])
        self.assertTrue(await V.dispatch_interaction(i))
        i.message.delete.assert_awaited_once()
        self.assertIn("revient dans 1 heure", i.followup.send.await_args.args[0])
        (rappel,) = await self._en_base()
        self.assertAlmostEqual(rappel["quand"], time.time() + 3600, delta=5)
        self.assertEqual((rappel["discret"], json.loads(rappel["vars_json"])), (1, {"film": "Dune"}))

    async def test_duree_fixe_comme_avant(self):
        n = await NotificationRepository().create(_notif(snooze_button=True, snooze_minutes=20))
        i = _interaction(f"bp:snz:{n.id}")
        i.message.delete = AsyncMock()
        await V.dispatch_interaction(i)
        self.assertAlmostEqual((await self._en_base())[0]["quand"], time.time() + 1200, delta=5)
        self.assertEqual((await LogRepository().list_recent(kind="snooze"))[0].button_label, "Snooze 20min")

    async def test_garde_apres_un_redemarrage_puis_envoye_une_fois(self):
        n = await NotificationRepository().create(_notif(snooze_button=True))
        async with get_connection() as db:
            for quand, discret in ((int(time.time()) - 60, 1), (int(time.time()) + 3600, 0)):
                await db.execute("INSERT INTO rappels (notification_id, quand, discret, vars_json) VALUES (?, ?, ?, ?)",
                                 (n.id, quand, discret, '{"a": "b"}'))
            await db.commit()
        await rappels.reprendre()
        await rappels.reprendre()           # une reconnexion ne double rien
        self.assertEqual(len(rappels._taches), 2)
        await rappels._taches[1]
        self.envoi.assert_awaited_once()
        notif, variables = self.envoi.await_args.args
        self.assertEqual((notif.importance, variables, self.envoi.await_args.kwargs), ("discret", {"a": "b"}, {"source": "snooze"}))
        self.assertEqual([r["id"] for r in await self._en_base()], [2])

    async def test_notification_supprimee_rappel_oublie(self):
        n = await NotificationRepository().create(_notif(snooze_button=True))
        await rappels.programmer(n.id, "60")
        await NotificationRepository().delete(n.id)
        self.assertEqual(await self._en_base(), [])


class AllerRetourTests(_Base):
    CONFIG = {
        "title": "Lumières", "message": "Salon", "channel_id": "10", "snooze_button": True, "snooze_choices": ["15", "20:00"],
        "buttons": [
            {"label": "Allumer", "action": "ha", "style": "primary", "ha_service": "light.turn_on", "ha_entity_id": "{var:piece}",
             "form": [{"name": "piece", "label": "Quelle pièce ?", "options": [
                 {"label": "Salon", "value": "light.salon", "default": True}, "Autre"]}]},
            {"label": "Cinéma", "action": "ha", "style": "primary", "ha_service": "scene.turn_on", "menu": True,
             "menu_group": "Ambiances", "description": "Tout tamisé"}],
        "blocks": [{"type": "main"}, {"type": "text", "text": "x", "fold": "Détail", "fold_hint": "Petite ligne", "fold_open": True},
                   {"type": "buttons"}],
    }

    async def test_configuration_collee_enregistree_copiee(self):
        lue = notif_config.lire_config(json.dumps(self.CONFIG))
        self.assertEqual(lue["avertissements"], [])
        r = await self.client.post("/api/notifications", headers=PERSONNE, json=lue["notification"])
        self.assertEqual(r.status_code, 201, r.text)
        copie = notif_config.exporter_config(await NotificationRepository().get_by_id(r.json()["id"]))
        for cle in ("buttons", "blocks", "snooze_choices"):
            self.assertEqual(copie[cle], self.CONFIG[cle], cle)

    async def test_claude(self):
        args = {k: v for k, v in self.CONFIG.items() if k != "blocks"}
        await mcp_outils.HANDLERS["create_notification"]({**args, "slug": "lum"})
        n = await NotificationRepository().get_by_slug("lum")
        self.assertEqual([b.type for b in n.blocks], ["main", "buttons"])      # le menu demande l'enrichi
        self.assertEqual((n.buttons[0].form[0].name, n.snooze_choices), ("piece", ["15", "20:00"]))
        apercu = await mcp_outils.HANDLERS["preview_notification"]({"slug": "lum"})
        self.assertIn("{var:piece}", apercu)
        self.assertIn("dans le menu", apercu)
        # Avec des détails repliés (« can only join an iterable » en 2.7.0).
        await mcp_outils.HANDLERS["update_notification"]({"slug": "lum", "blocks": [
            {"type": "main"}, {"type": "text", "text": "x", "fold": "Détail {var:n}"}, {"type": "separator", "fold": "Autre"}]})
        for variables, attendu in (({"n": "5"}, "« Détail 5 », « Autre »"), (None, "« Détail {var:n} », « Autre »")):
            apercu = await mcp_outils.HANDLERS["preview_notification"]({"slug": "lum", "variables": variables})
            self.assertIn(f"Replié sous : {attendu}", apercu)
        await mcp_outils.HANDLERS["update_notification"]({"slug": "lum", "snooze_choices": []})
        self.assertEqual((await NotificationRepository().get_by_slug("lum")).snooze_choices, [])

    async def test_choix_de_snooze_illisible_signale(self):
        lue = notif_config.lire_config(json.dumps({**self.CONFIG, "snooze_choices": ["bientôt", "15"]}))
        self.assertEqual(lue["notification"]["snooze_choices"], [])
        self.assertIn("bientôt", " ".join(lue["avertissements"]))

    async def test_base_d_avant_mise_a_niveau(self):
        repo = NotificationRepository()
        n = await repo.create(_notif(buttons=[_btn("A")], snooze_button=True))
        async with get_connection() as db:      # la base telle que la laisse la 2.6.0
            await db.execute("DROP TABLE rappels")
            await db.execute("ALTER TABLE notifications DROP COLUMN snooze_choices")
            for colonne in ("form_json", "menu", "menu_group", "description"):
                await db.execute(f"ALTER TABLE notification_buttons DROP COLUMN {colonne}")
            await db.commit()
        await init_db()
        self.assertEqual((await repo.get_by_id(n.id)).model_dump(), n.model_dump())

    async def test_ids_des_boutons_gardes(self):
        repo = NotificationRepository()
        n = await repo.create(_notif(buttons=[_btn("A"), _btn("B", menu=True)], blocks=[]))
        maj = await repo.update(n.id, n.model_copy(update={"buttons": [n.buttons[1], n.buttons[0]]}))
        self.assertEqual([(b.id, b.menu) for b in maj.buttons], [(n.buttons[1].id, True), (n.buttons[0].id, False)])


if __name__ == "__main__":
    unittest.main()
