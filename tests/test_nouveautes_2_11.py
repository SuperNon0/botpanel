"""2.11.0 : l'aperçu rempli avec le dernier vrai envoi, et /demande (une question à la maison)."""

import datetime as dt
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord
import httpx

from app import demande, sauvegarde
from app.bot import notifications as N
from app.bot import slash_sync
from app.db.database import get_connection, init_db
from app.db.repositories import LogRepository, NotificationRepository
from app.ha import ha_client
from app.ha.client import HomeAssistantError
from app.heures import PARIS
from tests.test_cles_api import _Base
from tests.test_relecture_2 import PERSONNE, _btn, _notif


class DernierEnvoiTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.notif = await NotificationRepository().create(
            _notif(title="{var:nom}", message="Poids : {var:poids|?}", buttons=[_btn("Lampe")]))
        self.poster = self.enterContext(patch.object(N, "_poster", AsyncMock(return_value=(SimpleNamespace(id=55), None))))
        self.enterContext(patch.object(N, "_resolve_channel", AsyncMock(return_value=SimpleNamespace(id=10, guild=None))))

    async def valeurs(self) -> dict:
        r = await self.client.get(f"/api/notifications/{self.notif.id}/valeurs", headers=PERSONNE)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    async def test_un_vrai_envoi_garde_ses_valeurs(self):
        self.assertEqual(await self.valeurs(), {"quand": None, "valeurs": {}})
        await N.send_notification_object(self.notif, {"nom": "Minou", "poids": 3.02, "jours": ["lundi", "mardi"]}, "api")
        d = await self.valeurs()
        self.assertEqual(d["valeurs"], {"nom": "Minou", "poids": 3.02, "jours": ["lundi", "mardi"]})
        self.assertEqual(d["quand"], (await NotificationRepository().stats(self.notif.id))[self.notif.id].dernier_envoi)

    async def test_essais_echecs_et_envois_sans_valeurs_ne_changent_rien(self):
        await N.send_notification_object(self.notif, {"nom": "Minou"}, "api")
        await N.send_notification_object(self.notif, {"nom": "Essai"}, "test")
        await N.send_notification_object(self.notif, None, "manuel")
        self.poster.side_effect = N.SalonIndisponible("parti")
        await N.send_notification_object(self.notif, {"nom": "Raté"}, "api")
        self.assertEqual((await self.valeurs())["valeurs"], {"nom": "Minou"})

    async def test_un_journal_interminable_est_coupe(self):
        await N.send_notification_object(self.notif, {"nom": "x" * 50_000}, "proxmox")
        self.assertEqual(len((await self.valeurs())["valeurs"]["nom"]), 6000)

    async def test_tester_envoie_ce_que_montre_l_apercu(self):
        await N.send_notification_object(self.notif, {"nom": "Minou", "poids": 3}, "api")
        r = await self.client.post(f"/api/notifications/{self.notif.id}/test", headers=PERSONNE)
        self.assertEqual(r.status_code, 202, r.text)
        embed = self.poster.await_args.args[1]["embed"]
        self.assertEqual((embed.title, embed.description), ("Minou", "Poids : 3"))
        r = await self.client.post(f"/api/notifications/preview?as_id={self.notif.id}", headers=PERSONNE,
                                   json={**self.notif.model_dump(exclude={"id"}), "valeurs": {"nom": "Felix"}})
        self.assertEqual(r.status_code, 202, r.text)
        embed = self.poster.await_args.args[1]["embed"]
        self.assertEqual((embed.title, embed.description), ("Felix", "Poids : ?"))

    async def test_les_boutons_d_un_essai_n_ont_pas_les_vraies_valeurs(self):
        with patch.object(N, "store_message_vars", AsyncMock()) as garder:
            await N.send_notification_object(self.notif, {"nom": "Minou"}, "test")
            garder.assert_not_awaited()
            await N.send_notification_object(self.notif, {"nom": "Minou"}, "api")
            garder.assert_awaited_once()

    async def test_gardees_apres_un_import_perdues_avec_la_notification(self):
        await N.send_notification_object(self.notif, {"nom": "Minou"}, "api")
        fichier = await sauvegarde.exporter_tables()
        self.assertNotIn("Minou", json.dumps(fichier))       # l'export ne porte que la configuration
        await sauvegarde.importer_tables(fichier["tables"])
        self.assertEqual((await self.valeurs())["valeurs"], {"nom": "Minou"})
        self.assertEqual((await NotificationRepository().stats(self.notif.id))[self.notif.id].envois, 1)
        await NotificationRepository().delete(self.notif.id)
        self.assertEqual((await self.valeurs())["valeurs"], {})

    async def test_reprise_depuis_une_base_2_10(self):
        for mid, valeurs in (("1", {"nom": "vieux"}), ("2", {"nom": "Minou"}), ("3", {"nom": "essai"})):
            await N.store_message_vars(mid, valeurs)
            await LogRepository().add(kind="send", notification_id=self.notif.id, message_id=mid,
                                      source="test" if mid == "3" else "api")
        with sqlite3.connect(self.db_path) as db:
            db.execute("DROP TABLE notification_valeurs")
        await init_db()
        self.assertEqual((await self.valeurs())["valeurs"], {"nom": "Minou"})
        async with get_connection() as db:                  # une seule fois
            await db.execute("DELETE FROM notification_valeurs")
            await db.commit()
        await init_db()
        self.assertEqual((await self.valeurs())["valeurs"], {})


def _etat(entity_id: str, state: str, nom: str, **attributs) -> dict:
    return {"entity_id": entity_id, "state": state, "last_changed": "2026-12-28T07:12:00+00:00",
            "attributes": {"friendly_name": nom, **attributs}}


ETATS = [
    _etat("lock.serrure", "locked", "Serrure de l'entrée", access_token="jeton-secret"),
    _etat("sensor.minou_poids", "3.01", "Poids de Minou", unit_of_measurement="kg"),
    _etat("binary_sensor.fenetre", "on", "Fenêtre", device_class="window"),
    _etat("camera.salon", "idle", "Caméra du salon"),
    _etat("input_text.code", "1234", "Code de l'alarme"),
]


class DemandeTests(_Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.litiere = await NotificationRepository().create(_notif(slug="litiere", title="Minou est passé", list_group="Litière"))
        self.etats = self.enterContext(patch.object(ha_client, "get_states", AsyncMock(return_value=ETATS)))
        self.passe = self.enterContext(patch.object(ha_client, "get_history", AsyncMock(return_value={})))
        self.service = self.enterContext(patch.object(ha_client, "call_service", AsyncMock()))
        self.envoi = self.enterContext(patch.object(N, "send_notification_object", AsyncMock()))
        self.demandes: list[SimpleNamespace] = []

    def claude(self, *reponses):
        """Claude répond ceci, dans l'ordre : des données, ou un refus du hub."""
        suite = iter(reponses)

        def ia(consigne, texte="", images=None, schema=None, usage=""):
            self.demandes.append(SimpleNamespace(consigne=consigne, texte=texte, schema=schema))
            r = next(suite)
            if isinstance(r, str):
                return {"ok": False, "texte": "", "donnees": None, "raison": "plafond", "message": r}
            return {"ok": True, "texte": json.dumps(r), "donnees": r, "raison": "", "message": ""}

        from app.kit import kit
        self.enterContext(patch.object(kit, "ia", ia))

    @staticmethod
    def choix(*entites, notifications=(), jours=0, tout=False) -> dict:
        return {"entites": list(entites), "notifications": list(notifications), "jours": jours, "tout": tout}

    async def test_seules_les_valeurs_utiles_partent(self):
        self.claude(self.choix("lock.serrure"), {"reponse": "Oui, verrouillée.", "utilise": ["lock.serrure"]})
        r = await demande.repondre("La porte est verrouillée ?")
        self.assertEqual(r, demande.Reponse("Oui, verrouillée.", "D'après Home Assistant (Serrure de l'entrée)."))
        catalogue, donnees = (d.texte for d in self.demandes)
        self.assertIn("sensor.minou_poids | Poids de Minou", catalogue)
        self.assertNotIn("3.01", catalogue)                 # des noms, pas de valeurs
        self.assertIn("verrouillé", donnees)
        for ailleurs in ("Minou", "3.01", "Fenêtre", "jeton-secret"):
            self.assertNotIn(ailleurs, donnees)
        self.passe.assert_not_awaited()

    async def test_ni_camera_ni_texte_libre(self):
        self.claude(self.choix("camera.salon", "input_text.code", "sensor.inventee"))
        r = await demande.repondre("Quel est le code de l'alarme ?")
        self.assertIn("rien trouvé", r.texte)
        self.assertEqual(len(self.demandes), 1)             # rien à lire : pas de second appel
        self.assertNotIn("input_text", self.demandes[0].texte)
        self.assertNotIn("camera", self.demandes[0].texte)

    async def test_jamais_d_action(self):
        self.claude(self.choix("lock.serrure", notifications=["litiere"], jours=2, tout=True),
                    {"reponse": "Je ne peux pas l'ouvrir.", "utilise": []})
        await demande.repondre("Ouvre la porte")
        self.service.assert_not_awaited()
        self.envoi.assert_not_awaited()

    async def test_la_source_ne_cite_que_ce_qui_existe(self):
        self.claude(self.choix("sensor.minou_poids", notifications=["litiere"]),
                    {"reponse": "Ce matin, 3,01 kg.", "utilise": ["sensor.minou_poids", "litiere", "sensor.fausse", 4]})
        r = await demande.repondre("Quand Minou a été pesé ?")
        self.assertEqual(r.source, "D'après Home Assistant (Poids de Minou) et l'Historique (groupe Litière).")

    async def test_historique_de_botpanel(self):
        for source, valeurs in (("api", {"poids": "3,02 kg"}), ("test", {"poids": "essai"}), ("api", {"poids": "3,01 kg"})):
            await LogRepository().add(kind="send", notification_id=self.litiere.id, notification_slug="litiere",
                                      source=source, valeurs=valeurs)
        self.claude(self.choix(notifications=["litiere"], jours=7), {"reponse": "Deux fois.", "utilise": ["litiere"]})
        await demande.repondre("Combien de fois Minou est passé ?")
        donnees = self.demandes[1].texte
        self.assertIn("2 envoi(s) en tout", donnees)
        self.assertIn("poids = 3,01 kg", donnees)
        self.assertIn(f"{dt.datetime.now(PARIS):%d/%m} 2 fois", donnees)
        self.assertNotIn("essai", donnees)

    async def test_home_assistant_muet(self):
        self.etats.side_effect = HomeAssistantError("coupé")
        self.claude(self.choix(notifications=["litiere"]), {"reponse": "Jamais.", "utilise": ["litiere"]})
        r = await demande.repondre("Minou est passé ?")
        self.assertEqual(r.source, "D'après l'Historique (groupe Litière). Home Assistant ne répond pas.")
        self.assertTrue(r.ok)

    async def test_passe_illisible_on_repond_quand_meme(self):
        self.passe.side_effect = HomeAssistantError("trop long")
        self.claude(self.choix("lock.serrure", jours=3), {"reponse": "Oui.", "utilise": []})
        self.assertEqual((await demande.repondre("Et hier ?")).texte, "Oui.")
        self.assertIn("n'a pas pu être lu", self.demandes[1].texte)

    async def test_ia_pas_reglee_ou_reponse_bancale(self):
        self.claude("L'IA n'est pas encore réglée dans la Passerelle.")
        self.assertEqual(await demande.repondre("Alors ?"),
                         demande.Reponse("L'IA n'est pas encore réglée dans la Passerelle.", ok=False))
        self.claude({"entites": "lock.serrure", "jours": None})
        self.assertIn("rien trouvé", (await demande.repondre("Alors ?")).texte)
        self.claude(self.choix("lock.serrure"), {})
        self.assertFalse((await demande.repondre("Alors ?")).ok)

    async def test_catalogue_borne_les_noms_proches_d_abord(self):
        self.etats.return_value = [_etat(f"sensor.vm_{i:04}", "1", f"Machine numéro {i}") for i in range(3000)] + ETATS
        self.claude(self.choix())
        await demande.repondre("Combien elle pèse, Minou ?")
        texte = self.demandes[0].texte
        self.assertLess(len(texte), 81_000)
        self.assertLess(texte.index("sensor.minou_poids"), texte.index("sensor.vm_0000"))

    async def test_commande_discord(self):
        commande = slash_sync._build_demande_command()
        self.assertEqual(commande.name, "demande")
        self.assertIn("demande", slash_sync.RESERVED_NAMES)
        inter = SimpleNamespace(
            guild_id=slash_sync.settings.discord_guild_id, channel_id=1,
            user=Mock(spec=discord.Member, id=7, guild_permissions=SimpleNamespace(administrator=True)),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()), followup=SimpleNamespace(send=AsyncMock()))
        with patch.object(demande, "repondre", AsyncMock(return_value=demande.Reponse("Oui.", "D'après Home Assistant."))):
            await slash_sync._build_demande_command().callback(inter, "La porte ?")
        envoye = inter.followup.send.await_args.kwargs
        self.assertTrue(envoye["ephemeral"])
        self.assertEqual((envoye["embed"].title, envoye["embed"].description, envoye["embed"].footer.text),
                         ("La porte ?", "Oui.", "D'après Home Assistant."))
        with patch.object(demande, "repondre", AsyncMock(side_effect=RuntimeError("x"))):
            await slash_sync._build_demande_command().callback(inter, "Et là ?")
        self.assertIn("pas réussi", inter.followup.send.await_args.args[0])
        lignes = await LogRepository().list_recent(kind="command")
        self.assertEqual([(l.notification_slug, l.success) for l in lignes], [("/demande", False), ("/demande", True)])

        inter.user.guild_permissions.administrator = False
        with patch.object(demande, "repondre", AsyncMock()) as repondre:
            await slash_sync._build_demande_command().callback(inter, "Et moi ?")
            repondre.assert_not_awaited()


class PasseTests(_Base):
    """Le passé de Home Assistant : la demande, et ce qu'on en garde."""

    async def test_lecture(self):
        vus = []

        def ha(requete: httpx.Request) -> httpx.Response:
            vus.append(requete)
            return httpx.Response(200, json=[[{"entity_id": "lock.serrure", "state": "locked", "last_changed": "2026-12-27T23:00:00+00:00"},
                                              {"state": "unlocked", "last_changed": "2026-12-28T07:00:00+00:00"}], []])

        async with httpx.AsyncClient(transport=httpx.MockTransport(ha), base_url="http://ha") as client:
            with patch.object(ha_client, "_client", client):
                passe = await ha_client.get_history(["lock.serrure", "sensor.x"], dt.datetime(2026, 12, 28, tzinfo=PARIS))
        self.assertEqual([p["state"] for p in passe["lock.serrure"]], ["locked", "unlocked"])
        self.assertEqual(vus[0].url.raw_path.split(b"?")[0], b"/api/history/period/2026-12-27T23%3A00%3A00%2B00%3A00")
        self.assertEqual(vus[0].url.params["filter_entity_id"], "lock.serrure,sensor.x")
        self.assertIn("end_time", vus[0].url.params)

    def points(self, *etats):
        depart = dt.datetime(2026, 12, 27, 8, tzinfo=dt.timezone.utc)
        return [{"state": s, "last_changed": (depart + dt.timedelta(hours=6 * i)).isoformat()} for i, s in enumerate(etats)]

    async def test_resume_compte_par_jour(self):
        fenetre = ETATS[2]
        lignes = demande._resumer(fenetre, self.points("off", "on", "unavailable", "on", "off", "on"))
        self.assertEqual(lignes, [
            "  27/12, total : 1 fois ouvert", "  28/12, total : 1 fois fermé, 1 fois ouvert",
            "  changements : 27/12 15:00 ouvert ; 28/12 09:00 fermé ; 28/12 15:00 ouvert"])

    async def test_resume_des_nombres(self):
        lignes = demande._resumer(ETATS[1], self.points("3.05", *(str(3 + i / 100) for i in range(60))))
        self.assertIn("  27/12 : de 3 à 3.01, plus bas 3, plus haut 3.01", lignes)
        self.assertIn("40 derniers changements", lignes[-1])
        self.assertEqual(demande._resumer(ETATS[1], self.points("3.05", "3.05")), ["  aucun changement sur la période"])

    async def test_une_date_se_lit_a_l_heure_de_paris(self):
        vue = _etat("sensor.vue", "2026-12-06T08:08:23+00:00", "Vue", device_class="timestamp")
        self.assertEqual(demande._dire(vue, vue["state"]), "06/12/2026 09:08")
        self.assertEqual(demande._dire(vue, "unavailable"), "ne répond pas")
