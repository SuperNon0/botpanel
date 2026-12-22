"""Création d'un salon Discord depuis le panel (route + outil MCP), sans Discord."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import discord

from app import mcp_outils
from app.api.routes import discord as routes
from app.api.routes.discord import NouveauSalon, SalonErreur, creer_salon


def _categorie(cid=10, nom="Maison"):
    cat = MagicMock(spec=discord.CategoryChannel)
    cat.id, cat.name = cid, nom
    return cat


def _salon(sid, cat=None):
    return SimpleNamespace(id=sid, name=f"s{sid}", category_id=cat.id if cat else None,
                           category=cat, move=AsyncMock())


class CreerSalonTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cat = _categorie()
        self.voisin = _salon(20, self.cat)
        self.cree = _salon(99, self.cat)
        objets = {10: self.cat, 20: self.voisin, 30: _salon(30)}
        self.guild = SimpleNamespace(
            get_channel=lambda i: objets.get(i),
            create_text_channel=AsyncMock(return_value=self.cree),
            create_forum=AsyncMock(return_value=self.cree),
            create_category=AsyncMock(return_value=_categorie(11, "Neuve")),
        )
        self.enterContext(patch.object(routes, "_get_guild", AsyncMock(return_value=self.guild)))

    async def test_texte_place_apres_un_salon(self):
        r = await creer_salon(NouveauSalon(name="alertes", category_id="10", position="20", topic="t"))
        self.guild.create_text_channel.assert_awaited_once()
        kw = self.guild.create_text_channel.await_args.kwargs
        self.assertIs(kw["category"], self.cat)
        self.assertEqual((kw["news"], kw["topic"]), (False, "t"))
        self.cree.move.assert_awaited_once_with(after=self.voisin)
        self.assertEqual((r["id"], r["kind"], r["category"]), ("99", "text", "Maison"))

    async def test_annonces_et_forum(self):
        await creer_salon(NouveauSalon(name="news", kind="announcement", position="start"))
        self.assertTrue(self.guild.create_text_channel.await_args.kwargs["news"])
        self.cree.move.assert_awaited_with(beginning=True)
        r = await creer_salon(NouveauSalon(name="suivi", kind="forum", category_id="10"))
        self.guild.create_forum.assert_awaited_once()
        self.assertEqual(r["kind"], "forum")
        self.cree.move.assert_awaited_with(end=True)

    async def test_nouvelle_categorie(self):
        await creer_salon(NouveauSalon(name="a", new_category="Neuve"))
        self.guild.create_category.assert_awaited_once()
        self.assertEqual(self.guild.create_text_channel.await_args.kwargs["category"].id, 11)

    async def test_place_invalide_ne_cree_rien(self):
        for data in (NouveauSalon(name="a", category_id="10", position="30"),   # autre catégorie
                     NouveauSalon(name="a", new_category="X", position="20")):  # catégorie neuve vide
            with self.assertRaises(SalonErreur):
                await creer_salon(data)
        self.guild.create_text_channel.assert_not_awaited()
        self.guild.create_category.assert_not_awaited()

    async def test_sans_permission(self):
        self.guild.create_text_channel.side_effect = discord.Forbidden(MagicMock(status=403, reason="x"), "Missing Permissions")
        with self.assertRaises(SalonErreur) as ctx:
            await creer_salon(NouveauSalon(name="a"))
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn("Gérer les salons", str(ctx.exception))

    async def test_outil_mcp(self):
        texte = await mcp_outils._tool_create_channel({"name": "alertes", "category_id": "10"})
        self.assertIn("id 99", texte)
        self.assertIn("create_channel", mcp_outils.HANDLERS)

    async def test_bot_hors_ligne(self):
        routes._get_guild.return_value = None
        with self.assertRaises(SalonErreur) as ctx:
            await creer_salon(NouveauSalon(name="a"))
        self.assertEqual(ctx.exception.status, 503)
