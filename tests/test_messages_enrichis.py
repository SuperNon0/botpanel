"""BotPanel 2.6.0 : messages enrichis (Components V2). On contrôle ce qui part vraiment à Discord."""

import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from discord.http import handle_message_parameters
from pydantic import ValidationError

from app import mcp_outils, notif_config, sauvegarde
from app.api.routes.integration import VERSION
from app.bot import mise_en_page
from app.bot import notifications as N
from app.bot.client import bot
from app.db.models import Block, NotificationField
from app.db.repositories import NotificationRepository
from tests.test_cles_api import _Base
from tests.test_nouveautes_2_5 import _salon
from tests.test_relecture_2 import PERSONNE, _btn, _notif

# Numéros de Discord pour chaque élément.
RANGEE, BOUTON, SECTION, TEXTE, VIGNETTE, GALERIE, TRAIT, CADRE = 1, 2, 9, 10, 11, 12, 14, 17
IMAGE = "https://exemple.fr/a.png"
# Un espace avant le titre : l'encadré classique ne sait pas le faire, le message part en enrichi.
ENRICHI = [{"type": "separator", "line": False}, {"type": "main"}]


def _types(blocs):
    return [b.type for b in blocs]


class VersionTests(unittest.TestCase):
    def test_numero_affiche_est_celui_de_la_derniere_nouveaute(self):
        """La Passerelle montre la première entrée de nouveautes.json : la plus récente, une seule fois."""
        versions = [n["version"] for n in json.loads(Path("nouveautes.json").read_text(encoding="utf-8"))]
        self.assertEqual(versions[0], VERSION)
        self.assertEqual(versions, sorted(set(versions), key=lambda v: [int(x) for x in v.split(".")], reverse=True))


class ReglesTests(unittest.TestCase):
    def test_classique_par_defaut(self):
        self.assertIsNone(_notif().blocks)

    def test_titre_champs_et_boutons_jamais_oublies(self):
        n = _notif(buttons=[_btn("A")], fields=[NotificationField(name="n", value_template="v")],
                   blocks=[{"type": "separator"}])
        self.assertEqual(_types(n.blocks), ["main", "separator", "fields", "buttons"])
        self.assertEqual(_types(_notif(blocks=[]).blocks), ["main"])

    def test_un_bouton_n_a_qu_une_place(self):
        n = _notif(buttons=[_btn("A")], blocks=[
            {"type": "text", "text": "un", "button": 0}, {"type": "text", "text": "deux", "button": 0},
            {"type": "text", "text": "trois", "button": 7}, {"type": "main"}, {"type": "main"}])
        self.assertEqual([b.button for b in n.blocks], [0, None, None, None])
        self.assertEqual(_types(n.blocks), ["text", "text", "text", "main"])

    def test_limite_de_discord_dite_a_l_enregistrement(self):
        with self.assertRaisesRegex(ValidationError, "40 au plus"):
            _notif(blocks=[{"type": "separator"}] * 40)
        with self.assertRaises(ValidationError):
            _notif(blocks=[{"type": "images", "urls": [IMAGE] * 11}])


class EnvoiTests(_Base):
    async def _envoyer(self, variables=None, **kw):
        """Envoie la notification et renvoie (mention, éléments du cadre, charge utile)."""
        salon = _salon()
        notif = await NotificationRepository().create(_notif(**kw))
        with patch.object(bot, "is_ready", return_value=True), \
                patch.object(bot, "get_channel", return_value=salon):
            self.assertIsNotNone(await N.send_notification_object(notif, variables=variables, source="api"))
        envoi = dict(salon.send.await_args.kwargs)
        self.silencieux = envoi.pop("silent", False)
        with handle_message_parameters(**envoi) as p:
            charge = json.loads(json.dumps(p.payload))
        dehors, cadre = charge["components"][:-1], charge["components"][-1]
        self.assertEqual(cadre["type"], CADRE)
        return [d["content"] for d in dehors], cadre["components"], charge

    async def test_ordre_choisi_et_elements_a_cote(self):
        mention, cadre, charge = await self._envoyer(
            {"film": "Dune", "affiche": IMAGE}, color=0x112233, footer="Plex", delete_button=True,
            buttons=[_btn("Allumer"), _btn("Fermer")],
            fields=[NotificationField(name="Note", value_template="8"), NotificationField(name="Durée", value_template="2 h")],
            blocks=[{"type": "images", "urls": ["{var:affiche}", "pas une adresse", IMAGE]}, {"type": "main"},
                    {"type": "separator", "line": False, "large": True},
                    {"type": "text", "text": "**{var:film}**", "button": 1},
                    {"type": "text", "text": "Affiche", "image": "{var:affiche}"},
                    {"type": "fields"}, {"type": "buttons"}])
        self.assertEqual(charge["flags"], 1 << 15)
        self.assertFalse(charge.get("content") or charge.get("embeds"))
        self.assertEqual([c["type"] for c in cadre], [GALERIE, TEXTE, TRAIT, SECTION, SECTION, TEXTE, RANGEE, TEXTE])
        self.assertEqual(len(cadre[0]["items"]), 2)
        self.assertEqual(cadre[1]["content"], "### Porte\nouverte")
        self.assertEqual((cadre[2]["divider"], cadre[2]["spacing"]), (False, 2))
        self.assertEqual((cadre[3]["components"][0]["content"], cadre[3]["accessory"]["label"]), ("**Dune**", "Fermer"))
        self.assertEqual(cadre[4]["accessory"]["type"], VIGNETTE)
        self.assertEqual(cadre[5]["content"], "**Note**\n8\n**Durée**\n2 h")
        # « Fermer » est à côté de son texte : il n'est pas répété dans la rangée.
        self.assertEqual([b["label"] for b in cadre[6]["components"]], ["Allumer", "Supprimer"])
        self.assertTrue(cadre[7]["content"].startswith("-# Plex"))
        self.assertEqual(mention, [])

    async def test_champs_seuls_melanges_aux_traits(self):
        """2.8.0 : un champ par bloc, entre deux traits, avec un bouton à sa droite."""
        _, cadre, _ = await self._envoyer(
            {"t": "17.2"}, buttons=[_btn("Rallumer")], blocks=[
                {"type": "main"}, {"type": "text", "name": "Température", "text": "{var:t}°C"},
                {"type": "separator"}, {"type": "text", "name": "Statut", "text": "Éteint", "button": 0, "same_line": True}])
        self.assertEqual([c["type"] for c in cadre], [TEXTE, TEXTE, TRAIT, SECTION])
        self.assertEqual(cadre[1]["content"], "**Température**\n17.2°C")
        self.assertEqual((cadre[3]["components"][0]["content"], cadre[3]["accessory"]["label"]),
                         ("**Statut** Éteint", "Rallumer"))

    async def test_champs_cote_a_cote_en_fausses_colonnes(self):
        """2.8.1 : en enrichi, les champs « côte à côte » qui se suivent sont alignés en police fixe."""
        champ = lambda n, v: {"type": "text", "name": n, "text": v, "inline": True}
        _, cadre, _ = await self._envoyer(blocks=[
            *ENRICHI, champ("🌡 Température", "17.2 °C"), champ("Humidité", "56 %"), champ("Statut", "**Éteint**"),
            {"type": "separator"}, champ("Seul", "1")])
        self.assertEqual([c["type"] for c in cadre], [TRAIT, TEXTE, TEXTE, TRAIT, TEXTE])
        self.assertEqual(cadre[2]["content"],
                         "```\n🌡 Température  Humidité  Statut\n17.2 °C         56 %      Éteint\n```")
        self.assertEqual(cadre[4]["content"], "**Seul**\n1")

    async def test_champs_textes_et_traits_partent_en_classique(self):
        """2.8.2 : titre, trait, champs, texte, image, boutons : vrais champs dans un encadré."""
        salon = _salon()
        notif = await NotificationRepository().create(_notif(buttons=[_btn("Allumer")], blocks=[
            {"type": "main"}, {"type": "separator"},
            {"type": "text", "name": "Température", "text": "17 °C", "inline": True},
            {"type": "text", "name": "Statut", "text": "Éteint", "inline": True},
            {"type": "text", "text": "Une ligne"}, {"type": "separator", "line": False},
            {"type": "images", "urls": [IMAGE]}, {"type": "buttons"}]))
        with patch.object(bot, "is_ready", return_value=True), patch.object(bot, "get_channel", return_value=salon):
            await N.send_notification_object(notif, source="api")
        embed = salon.send.await_args.kwargs["embed"]
        self.assertEqual([(f.name, f.value, f.inline) for f in embed.fields], [
            ("\u200b", "\u2500" * 22, False), ("Température", "17 °C", True), ("Statut", "Éteint", True),
            ("\u200b", "Une ligne", False), ("\u200b", "\u200b", False)])
        self.assertEqual(embed.image.url, IMAGE)
        # Un bouton à droite d'un champ : l'encadré ne sait pas, le message reste enrichi.
        self.assertIsNone(mise_en_page.en_classique(_notif(buttons=[_btn("A")], blocks=[
            {"type": "main"}, {"type": "text", "name": "T", "text": "1", "button": 0}])))

    async def test_grande_image_du_formulaire_gardee(self):
        _, cadre, _ = await self._envoyer(image_url=IMAGE, delete_button=True, blocks=ENRICHI)
        self.assertEqual([c["type"] for c in cadre], [TRAIT, TEXTE, GALERIE, RANGEE])

    async def test_seule_la_mention_choisie_sonne(self):
        mention, _, charge = await self._envoyer(
            {"journal": "@everyone <@5>"}, message="{var:journal}", importance="important", blocks=ENRICHI)
        self.assertEqual(mention, ["<@777>"])
        permis = charge["allowed_mentions"]
        self.assertEqual((permis.get("parse"), permis.get("users"), permis.get("roles")), ([], [777], []))

    async def test_4000_caracteres_au_plus_en_tout(self):
        _, cadre, _ = await self._envoyer(message="a" * 3000, footer="pied", blocks=[
            {"type": "main"}, {"type": "text", "text": "b" * 3000}, {"type": "text", "text": "de trop"}])
        textes = [c["content"] for c in cadre]
        self.assertLessEqual(sum(map(len, textes)), 4000)
        self.assertTrue(textes[1].endswith("b…"))
        self.assertTrue(textes[-1].startswith("-# pied"))

    async def test_texte_vide_a_l_envoi_laisse_le_bouton(self):
        _, cadre, _ = await self._envoyer(buttons=[_btn("A")], blocks=[
            {"type": "main"}, {"type": "text", "text": "{var:rien}", "button": 0}])
        self.assertEqual([c["type"] for c in cadre], [TEXTE, RANGEE])

    async def test_discret(self):
        await self._envoyer(importance="discret", blocks=ENRICHI)
        self.assertIs(self.silencieux, True)


class AllerRetourTests(_Base):
    BLOCS = [{"type": "text", "text": "Suivi", "button": "Voir"}, {"type": "images", "urls": [IMAGE]},
             {"type": "separator", "large": True}]

    async def test_panel(self):
        corps = {**_notif().model_dump(), "blocks": [{"type": "text", "text": "Bonjour"}]}
        r = await self.client.post("/api/notifications", headers=PERSONNE, json=corps)
        self.assertEqual(r.status_code, 201, r.text)
        n = r.json()
        self.assertEqual([b["type"] for b in n["blocks"]], ["main", "text"])
        r = await self.client.put(f"/api/notifications/{n['id']}", headers=PERSONNE, json={**n, "blocks": None})
        self.assertIsNone(r.json()["blocks"])
        r = await self.client.post("/api/notifications", headers=PERSONNE,
                                   json={**corps, "slug": "b", "blocks": [{"type": "separator"}] * 40})
        self.assertEqual(r.status_code, 422)

    async def test_apercu_remplit_aussi_les_blocs(self):
        with patch.object(N.ha_client, "get_state", AsyncMock(return_value={"state": "21", "attributes": {}})):
            r = await self.client.post("/api/notifications/resolve-preview", headers=PERSONNE, json={
                "title": "", "message": "", "fields": [], "extras": ["Il fait {state:sensor.t}", "fixe"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["extras"], ["Il fait 21", "fixe"])

    async def test_config_collee_puis_copiee(self):
        cfg = {"title": "Colis", "message": "arrivé", "buttons": [
            {"label": "Autre", "action": "link", "url": "https://exemple.fr"},
            {"label": "Voir", "action": "link", "url": "https://exemple.fr"}], "blocks": self.BLOCS}
        lu = notif_config.lire_config(json.dumps(cfg))
        n = await NotificationRepository().create(_notif(**{**lu["notification"], "channel_id": "1"}))
        self.assertEqual(n.blocks[1].button, 1)
        copie = notif_config.exporter_config(n, "général")
        self.assertEqual(copie["blocks"][1], self.BLOCS[0])
        relu = notif_config.lire_config(json.dumps(copie))["notification"]["blocks"]
        self.assertEqual([Block(**b) for b in relu], n.blocks)
        lu = notif_config.lire_config(json.dumps({**cfg, "blocks": [{"type": "text", "button": "Rien"}, {"type": "x"}]}))
        self.assertTrue(any("aucun bouton « Rien »" in a for a in lu["avertissements"]))
        self.assertTrue(any("Bloc 2 ignoré" in a for a in lu["avertissements"]))

    async def test_export_et_import_des_donnees(self):
        repo = NotificationRepository()
        n = await repo.create(_notif(blocks=[{"type": "text", "text": "Bonjour"}]))
        tables = (await sauvegarde.exporter_tables())["tables"]
        await repo.delete(n.id)
        await sauvegarde.importer_tables(tables)
        self.assertEqual((await repo.get_by_slug("porte")).blocks, n.blocks)

    async def test_forum_sans_nom_de_post_prend_le_titre(self):
        forums = [{"id": "5", "name": "alertes"}]
        for titre, attendu in (("Colis", "Colis"), ("Colis {var:n}", "colis_var_n")):
            lu = notif_config.lire_config(json.dumps({"title": titre, "message": "m", "channel": "alertes"}), [], forums)
            self.assertEqual((lu["notification"]["group_name"], lu["avertissements"]), (attendu, []))

    async def test_outils_claude(self):
        with patch.object(mcp_outils, "_destination_warning", AsyncMock(return_value="")):
            await mcp_outils.HANDLERS["create_notification"]({
                "slug": "film", "title": "Film", "message": "m", "channel_id": "1", "blocks": self.BLOCS,
                "buttons": [{"label": "Voir", "action": "link", "url": "https://exemple.fr"}]})
            repo = NotificationRepository()
            self.assertEqual(_types((await repo.get_by_slug("film")).blocks), ["main", "text", "images", "separator"])
            # Un bouton ajouté devant : celui du texte suit.
            await mcp_outils.HANDLERS["update_notification"]({"slug": "film", "buttons": [
                {"label": "Neuf", "action": "link", "url": "https://exemple.fr"},
                {"label": "Voir", "action": "link", "url": "https://exemple.fr"}]})
            n = await repo.get_by_slug("film")
            self.assertEqual((n.blocks[1].button, _types(n.blocks)[-1]), (1, "buttons"))
            await mcp_outils.HANDLERS["update_notification"]({"slug": "film", "blocks": []})
            self.assertIsNone((await repo.get_by_slug("film")).blocks)
            with self.assertRaisesRegex(ValueError, "aucun bouton"):
                await mcp_outils.HANDLERS["update_notification"]({
                    "slug": "film", "blocks": [{"type": "text", "text": "x", "button": "Rien"}]})
