"""Instance du bot Discord + boot."""

from __future__ import annotations

import asyncio
import logging

import aiohttp
import discord
from discord.ext import commands

from app.config import settings

logger = logging.getLogger(__name__)


intents = discord.Intents.default()
intents.message_content = False  # pas besoin, on n'ecoute pas les messages


class BotPanelBot(commands.Bot):
    """Bot Discord BotPanel.

    Le re-enregistrement des vues persistantes et la sync des slash commands
    sont faits dans `setup_hook` pour etre pret des la connexion.
    """

    def __init__(self) -> None:
        # BotPanel n'a que des commandes slash : pas de prefixe « ! » ni de commande
        # « help » (ils demandaient de lire les messages, d'ou un avertissement
        # « message content intent » a chaque demarrage).
        super().__init__(command_prefix=commands.when_mentioned, help_command=None, intents=intents)
        self._ecoute = False

    async def setup_hook(self) -> None:
        # Import tardif pour eviter les cycles.
        from app.bot.views import register_persistent_views
        from app.bot.slash_sync import sync_slash_commands
        from app.bot.monitoring import start_monitoring_tasks
        from app.bot.rappels import reprendre

        if not self._ecoute:    # une seule fois, meme apres une connexion ratee
            await register_persistent_views(self)
            self._ecoute = True
        await sync_slash_commands(self)
        await start_monitoring_tasks(self)
        await reprendre()

    async def on_ready(self) -> None:
        logger.info("Bot connecte : %s (id=%s)", self.user, self.user.id if self.user else "?")


bot = BotPanelBot()


# Attente entre deux tentatives quand Discord est injoignable AU DEMARRAGE (box ou
# serveur qui redemarre avant Internet). Une fois connecte, discord.py se reconnecte seul.
_ATTENTES_CONNEXION = (5, 15, 30, 60)


async def start_bot() -> None:
    """Lance la connexion Discord (appele depuis main.py).

    Avant, un demarrage sans Internet laissait le bot hors ligne jusqu'au prochain
    redemarrage de BotPanel : on reessaie maintenant jusqu'a ce que ca passe. Un
    token refuse (LoginFailure) reste une erreur definitive.
    """
    essai = 0
    while True:
        try:
            await bot.start(settings.discord_token)
            return
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, discord.DiscordServerError) as exc:
            attente = _ATTENTES_CONNEXION[min(essai, len(_ATTENTES_CONNEXION) - 1)]
            essai += 1
            logger.warning("Discord injoignable au démarrage (%s) : nouvel essai dans %d s.",
                           type(exc).__name__, attente)
            await _fermer_session()
            await asyncio.sleep(attente)


async def _fermer_session() -> None:
    """Ferme la session HTTP d'une connexion ratee, pour que la suivante reparte de zero."""
    try:
        await bot.http.close()
        bot.http.connector = discord.utils.MISSING
        bot.http.clear()
    except Exception:  # noqa: BLE001
        logger.debug("Fermeture de la session Discord", exc_info=True)


async def stop_bot() -> None:
    if not bot.is_closed():
        await bot.close()
