"""Coller / copier une configuration de notification (format botpanel-notification/1)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from app import notif_config as nc
from app.api.routes import notifications as routes
from app.config import settings
from app.db.database import init_db
from app.db.models import NotificationIn
from app.db.repositories import NotificationRepository

SALONS = [{"id": "11", "name": "🔔・alertes", "category": "Maison"},
          {"id": "12", "name": "général", "category": ""}]
FORUMS = [{"id": "21", "name": "sauvegardes", "category": "Serveurs"}]


class LectureTests(unittest.TestCase):
    def test_exemple_du_modele_rempli_tout(self):
        texte = nc.MODELE.split("Exemple :\n", 1)[1]
        res = nc.lire_config(texte, SALONS, FORUMS)
        n = res["notification"]
        self.assertEqual(res["avertissements"], [])
        self.assertEqual((n["channel_id"], n["thread_mode"], n["group_name"]),
                         ("21", "forum", "Sauvegardes nocturnes"))
        self.assertEqual(n["color"], 0x3BA55D)
        self.assertEqual(len(n["buttons"]), 3)
        self.assertEqual(n["fields"][1]["value_template"], "{state:sensor.nas_temperature|--} °C")
        NotificationIn(**n)  # enregistrable tel quel

    def test_bloc_de_code_et_texte_autour(self):
        texte = 'Voici :\n```json\n{"title": "Porte", "message": "Ouverte", "channel": "alertes",}\n```\nBonne journée'
        n = nc.lire_config(texte, SALONS, FORUMS)["notification"]
        self.assertEqual((n["title"], n["channel_id"], n["slug"]), ("Porte", "11", "porte"))

    def test_nom_de_forum_bascule_en_forum(self):
        res = nc.lire_config('{"title":"t","message":"m","channel":"#Sauvegardes","thread_name":"Nuit"}',
                             SALONS, FORUMS)
        self.assertEqual(res["notification"]["thread_mode"], "forum")
        self.assertEqual(res["notification"]["channel_id"], "21")

    def test_slug_pris_et_salon_inconnu(self):
        res = nc.lire_config('{"slug":"porte","title":"t","message":"m","channel":"inconnu"}',
                             SALONS, FORUMS, {"porte", "porte_2"})
        self.assertEqual(res["notification"]["slug"], "porte_3")
        self.assertEqual(res["notification"]["channel_id"], "")
        self.assertEqual(len(res["avertissements"]), 2)

    def test_bouton_incomplet_ignore_avec_avertissement(self):
        res = nc.lire_config(json.dumps({"title": "t", "message": "m", "channel_id": "5", "buttons": [
            {"label": "Ok", "action": "link", "url": "https://a.fr"},
            {"label": "Sans service", "action": "ha"},
        ]}))
        self.assertEqual([b["label"] for b in res["notification"]["buttons"]], ["Ok"])
        self.assertTrue(any("Sans service" in a for a in res["avertissements"]))

    def test_format_interne_accepte(self):
        n = nc.lire_config(json.dumps({"title": "t", "message": "m", "channel_id": "5", "color": 255,
                                       "thread_mode": "thread", "group_name": "Fil",
                                       "fields": [{"name": "a", "value_template": "b"}],
                                       "buttons": [{"label": "x", "ha_service": "light.toggle",
                                                    "ha_data_json": "{\"a\": 1}"}]}))["notification"]
        self.assertEqual((n["color"], n["thread_mode"], n["group_name"]), (255, "thread", "Fil"))
        self.assertEqual(n["fields"][0]["value_template"], "b")
        self.assertEqual(n["buttons"][0]["ha_data_json"], "{\"a\": 1}")

    def test_texte_sans_json(self):
        with self.assertRaises(nc.ConfigInvalide):
            nc.lire_config("bonjour")
        with self.assertRaises(nc.ConfigInvalide):
            nc.lire_config("{pas du json}")


class RoutesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(settings, "database_path", Path(directory) / "test.db"))
        self.enterContext(patch.object(routes, "_salons_discord", AsyncMock(return_value=(SALONS, FORUMS))))
        await init_db()

    async def test_copier_puis_coller_redonne_la_meme_notification(self):
        texte = nc.MODELE.split("Exemple :\n", 1)[1]
        lu = await routes.lire_configuration(routes.ConfigCollee(texte=texte))
        creee = await NotificationRepository().create(NotificationIn(**lu["notification"]))

        cfg = await routes.exporter_configuration(creee.id)
        self.assertEqual(cfg["channel"], "sauvegardes")
        self.assertEqual(cfg["buttons"][2]["ha_service"], "switch.turn_off")

        relu = await routes.lire_configuration(routes.ConfigCollee(texte=json.dumps(cfg), notif_id=creee.id))
        self.assertEqual(relu["avertissements"], [])
        attendu = NotificationIn(**lu["notification"]).model_dump(exclude={"buttons", "fields"})
        self.assertEqual(NotificationIn(**relu["notification"]).model_dump(exclude={"buttons", "fields"}), attendu)

        # Nouvelle notification depuis la même config : le slug est déjà pris.
        autre = await routes.lire_configuration(routes.ConfigCollee(texte=json.dumps(cfg)))
        self.assertEqual(autre["notification"]["slug"], "sauvegarde_terminee_2")

    async def test_texte_illisible_400(self):
        with self.assertRaises(HTTPException) as ctx:
            await routes.lire_configuration(routes.ConfigCollee(texte="rien"))
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_modele(self):
        m = await routes.modele_configuration()
        self.assertIn("botpanel-notification/1", m["texte"])


if __name__ == "__main__":
    unittest.main()
