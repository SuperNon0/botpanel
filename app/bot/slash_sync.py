"""Synchronisation dynamique des commandes slash Discord.

Les commandes sont definies dans la DB (table slash_commands) et reconstruites
a chaque (re)demarrage du bot ou a chaque modif via l'API.

On utilise `CommandTree.add_command()` avec des `app_commands.Command` crees
dynamiquement. Toutes les commandes partagent le meme handler (`_execute_command`)
qui lit l'action dans la DB et appelle HA en consequence.
"""

from __future__ import annotations

import asyncio
import json
import logging

import aiohttp
import discord
from discord import app_commands

from app import demande
from app.bot.ha_actions import build_ha_buttons_view, call_ha_service
from app.config import settings
from app.db.models import SlashCommand
from app.db.repositories import SlashCommandRepository
from app.ha import ha_client
from app.ha.client import HomeAssistantError

logger = logging.getLogger(__name__)

# Noms de commandes fixes (non utilisables pour une commande personnalisee).
RESERVED_NAMES = {"ha", "clear", "demande"}

_COULEUR_DEMANDE = 0x49A0DF


def _make_callback(command: SlashCommand):
    """Cree le callback d'une commande slash a partir de sa config DB.

    Chaque callback est une closure qui capture l'ID de la commande ;
    on re-lit la DB a l'execution pour toujours utiliser la derniere version.
    """
    cmd_id = command.id

    async def _callback(interaction: discord.Interaction) -> None:
        repo = SlashCommandRepository()
        cmd = await repo.get_by_id(cmd_id)
        if cmd is None or not cmd.enabled:
            await interaction.response.send_message(
                "Cette commande n'est plus disponible.", ephemeral=True
            )
            return

        if cmd.action_type == "webhook":
            await _run_webhook_command(interaction, cmd)
            return

        await interaction.response.defer(ephemeral=cmd.response_ephemeral, thinking=True)
        try:
            await _execute_action(cmd)
        except HomeAssistantError as exc:
            logger.error("Erreur execution commande %s : %s", cmd.name, exc)
            await _log_command(interaction, cmd, success=False, detail=str(exc))
            await interaction.followup.send(
                f"\u274c Erreur : {exc}", ephemeral=True
            )
            return

        content, embed, view = await build_command_response(cmd)
        kwargs: dict = {"ephemeral": cmd.response_ephemeral}
        if content:
            kwargs["content"] = content
        if embed is not None:
            kwargs["embed"] = embed
        if view is not None:
            kwargs["view"] = view
        if "content" not in kwargs and "embed" not in kwargs:
            kwargs["content"] = "\u2705"
        await interaction.followup.send(**kwargs)
        await _log_command(interaction, cmd, success=True)

    return _callback


def webhook_context(cmd: SlashCommand, user, channel_id) -> tuple[dict, dict]:
    """(contexte, variables) d'une commande webhook.

    Les commandes n'ont pas d'options : les variables sont celles de l'appel
    ({var:user}, {var:user_id}, {var:channel_id}, {var:commande}).
    """
    variables = {
        "commande": cmd.name,
        "user": str(user) if user else "",
        "user_id": str(user.id) if user else "",
        "channel_id": str(channel_id) if channel_id else "",
    }
    context = {
        "event": "slash_command",
        "source": "command",
        "source_id": cmd.id,
        "source_name": cmd.name,
        "command": cmd.name,
        "user": {"id": str(user.id), "name": str(user)} if user else None,
        "channel_id": str(channel_id) if channel_id else None,
    }
    return context, variables


async def call_command_webhook(cmd: SlashCommand, user=None, channel_id=None) -> str:
    """Appelle l'adresse d'une commande webhook (meme POST signe que les boutons).

    Renvoie le texte a montrer : le `message` du site, sinon la reponse de la
    commande. Leve WebhookError avec un message clair (« le site a repondu 404 »).
    """
    from app.bot.webhooks import call_webhook

    context, variables = webhook_context(cmd, user, channel_id)
    answer = await call_webhook(cmd.url or "", data_json=cmd.ha_data_json, variables=variables, context=context)
    return answer or (cmd.response_message or "").strip() or f"\u2705 /{cmd.name} : c'est fait."


async def _run_webhook_command(interaction: discord.Interaction, cmd: SlashCommand) -> None:
    """Commande webhook : reponse ephemere (le message du site, ou l'erreur en clair)."""
    from app.bot.webhooks import WebhookError

    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        text = await call_command_webhook(cmd, interaction.user, interaction.channel_id)
    except WebhookError as exc:
        logger.warning("Commande webhook /%s : %s", cmd.name, exc)
        await _log_command(interaction, cmd, success=False, detail=f"webhook -> {exc}")
        await interaction.followup.send(f"\u274c Erreur : {exc}", ephemeral=True)
        return
    await interaction.followup.send(text[:2000], ephemeral=True)
    await _log_command(interaction, cmd, success=True, detail="webhook")


async def _log_command(
    interaction: discord.Interaction, cmd: SlashCommand, *, success: bool,
    detail: str | None = None,
) -> None:
    """Trace l'utilisation d'une commande dans l'historique."""
    await _noter(interaction, cmd.name, detail or cmd.action_type, success)


async def _noter(interaction: discord.Interaction, nom: str, detail: str, success: bool) -> None:
    from app.db.repositories import LogRepository

    user = interaction.user
    try:
        await LogRepository().add(
            kind="command",
            notification_slug=f"/{nom}",
            channel_id=str(interaction.channel_id) if interaction.channel_id else None,
            user_id=str(user.id) if user else None,
            user_name=str(user) if user else None,
            detail=detail[:300],
            source="discord",
            success=success,
        )
    except Exception:  # noqa: BLE001 — l'historique ne doit pas casser la commande
        logger.exception("Log de la commande /%s impossible", nom)


async def render_command_response(cmd: SlashCommand) -> dict:
    """Textes de la reponse avec les VRAIES valeurs HA (placeholders + Jinja).

    Utilise par Discord et par le bouton « Tester » du site.
    """
    from app.bot.notifications import _resolve_template  # import tardif (cycle bot)

    async def r(text: str | None) -> str:
        if not text:
            return ""
        try:
            return await _resolve_template(text, None, resolve_vars=False)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Resolution reponse /%s echouee : %s", cmd.name, exc)
            return text

    title, message, image = await asyncio.gather(
        r(cmd.response_title), r(cmd.response_message), r(cmd.response_image_url),
    )
    return {
        "title": title[:256],
        "message": message[: 4096 if cmd.response_embed else 2000],
        "image_url": image.strip(),
    }


async def build_command_response(
    cmd: SlashCommand,
) -> tuple[str | None, discord.Embed | None, discord.ui.View | None]:
    """Construit (texte, embed, boutons) de la reponse d'une commande."""
    from app.bot.views import cid_command_button

    data = await render_command_response(cmd)
    view = await build_ha_buttons_view(cmd.buttons, lambda idx, btn: cid_command_button(cmd.id, idx, btn))

    if not cmd.response_embed:
        return (data["message"] or None), None, view

    embed = discord.Embed(
        title=data["title"] or None,
        description=data["message"] or None,
        color=cmd.response_color,
    )
    if data["image_url"].lower().startswith(("http://", "https://")):
        embed.set_image(url=data["image_url"])
    return None, embed, view


async def _execute_action(cmd: SlashCommand) -> None:
    """Execute l'action associee a une commande slash."""
    if cmd.action_type == "message":
        return  # la commande se contente de repondre

    if cmd.action_type == "webhook":
        from app.bot.webhooks import WebhookError
        try:
            await call_command_webhook(cmd)
        except WebhookError as exc:
            raise HomeAssistantError(str(exc)) from exc
        return

    if cmd.action_type == "service":
        await call_ha_service(cmd.ha_service, cmd.ha_entity_id, cmd.ha_data_json)

    elif cmd.action_type == "script":
        # ha_entity_id est attendu sous la forme "script.mon_script"
        if not cmd.ha_entity_id or not cmd.ha_entity_id.startswith("script."):
            raise HomeAssistantError(f"Script invalide : {cmd.ha_entity_id}")
        script_name = cmd.ha_entity_id.split(".", 1)[1]
        await call_ha_service(f"script.{script_name}", None, cmd.ha_data_json)

    elif cmd.action_type == "scene":
        if not cmd.ha_entity_id or not cmd.ha_entity_id.startswith("scene."):
            raise HomeAssistantError(f"Scene invalide : {cmd.ha_entity_id}")
        await ha_client.call_service(
            "scene", "turn_on", {"entity_id": cmd.ha_entity_id}
        )

    elif cmd.action_type == "notification":
        from app.bot.notifications import send_notification
        if not cmd.notification_slug:
            raise HomeAssistantError("Aucune notification associée")
        message = await send_notification(cmd.notification_slug, source="commande")
        if message is None:
            raise HomeAssistantError(
                f"Échec d'envoi de la notification '{cmd.notification_slug}'"
            )

    else:
        raise HomeAssistantError(f"action_type inconnu : {cmd.action_type}")


# ----------------------------------------------------------------------
# Commande generique /ha — appel libre de n'importe quel service HA
# ----------------------------------------------------------------------
# Discord cappe les autocompletes a 25 entrees -> on prefere afficher les
# domaines les plus courants en tete quand le champ est vide, et trier
# les correspondances par pertinence (prefixe puis substring).
_PREFERRED_SERVICE_DOMAINS = [
    "light", "switch", "script", "scene", "automation", "climate",
    "media_player", "fan", "cover", "lock", "input_boolean", "input_select",
    "vacuum", "notify", "homeassistant", "remote", "humidifier",
]


def _rank(value: str, query: str) -> int:
    """Plus petit = plus pertinent."""
    v = value.lower()
    if not query:
        return 0
    if v.startswith(query):
        return 0
    if f".{query}" in v:
        return 1
    return 2


def _can_use_generic_ha(interaction: discord.Interaction) -> bool:
    return (interaction.guild_id == settings.discord_guild_id
            and isinstance(interaction.user, discord.Member)
            and interaction.user.guild_permissions.administrator)


def _allowed_ha_services() -> set[str]:
    return {value.strip() for value in settings.discord_ha_allowed_services.split(",") if value.strip()}


async def _ha_service_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    if not _can_use_generic_ha(interaction):
        return []
    allowed = _allowed_ha_services()
    try:
        services = [s for s in await ha_client.list_services_flat() if s["service"] in allowed]
    except Exception:  # noqa: BLE001
        return []

    q = (current or "").strip().lower()

    if not q:
        # Aucune saisie : on ramene en tete les domaines courants
        head: list[dict] = []
        seen: set[str] = set()
        for domain in _PREFERRED_SERVICE_DOMAINS:
            for s in services:
                svc = s["service"]
                if svc.startswith(f"{domain}.") and svc not in seen:
                    head.append(s)
                    seen.add(svc)
        # Complete avec les autres
        rest = [s for s in services if s["service"] not in seen]
        ordered = head + rest
        return [
            app_commands.Choice(name=s["service"][:100], value=s["service"][:100])
            for s in ordered[:25]
        ]

    matches = [s for s in services if q in s["service"].lower()]
    matches.sort(key=lambda s: (_rank(s["service"], q), s["service"]))
    return [
        app_commands.Choice(name=s["service"][:100], value=s["service"][:100])
        for s in matches[:25]
    ]


async def _ha_entity_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    if not _can_use_generic_ha(interaction) or getattr(interaction.namespace, "service", None) not in _allowed_ha_services():
        return []
    try:
        entities = await ha_client.list_entity_ids()
    except Exception:  # noqa: BLE001
        return []

    # Filtre par domaine du service deja choisi (ex: light.turn_off -> light.*).
    # `homeassistant.*` accepte n'importe quelle entite, donc on ne filtre pas.
    service_value = getattr(interaction.namespace, "service", None)
    domain_filter: str | None = None
    if isinstance(service_value, str) and "." in service_value:
        domain = service_value.split(".", 1)[0]
        if domain and domain != "homeassistant":
            domain_filter = domain

    if domain_filter:
        entities = [e for e in entities if e["entity_id"].startswith(f"{domain_filter}.")]

    q = (current or "").strip().lower()
    matches = [
        e for e in entities
        if not q or q in e["entity_id"].lower() or q in (e.get("friendly_name") or "").lower()
    ]
    if q:
        matches.sort(key=lambda e: (
            _rank(e["entity_id"], q),
            _rank((e.get("friendly_name") or "").lower(), q),
            e["entity_id"],
        ))
    return [
        app_commands.Choice(
            name=f"{e['friendly_name']} ({e['entity_id']})"[:100],
            value=e["entity_id"][:100],
        )
        for e in matches[:25]
    ]


def _build_generic_ha_command() -> app_commands.Command:
    """Factory : retourne une nouvelle instance de la commande /ha a chaque appel
    (necessaire pour pouvoir la re-ajouter a un tree apres clear_commands)."""

    @app_commands.command(name="ha", description="Appelle un service Home Assistant autorisé")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        service="Service HA (ex: light.turn_on)",
        entity="Entity ID cible (optionnel)",
        data="Payload JSON additionnel (optionnel)",
    )
    @app_commands.autocomplete(
        service=_ha_service_autocomplete,
        entity=_ha_entity_autocomplete,
    )
    async def _generic_ha_command(
        interaction: discord.Interaction,
        service: str,
        entity: str | None = None,
        data: str | None = None,
    ) -> None:
        if not _can_use_generic_ha(interaction):
            await interaction.response.send_message("Commande réservée aux administrateurs du serveur.", ephemeral=True)
            return
        if "." not in service or service not in _allowed_ha_services():
            await interaction.response.send_message("Service Home Assistant non autorisé pour /ha.", ephemeral=True)
            return
        domain, srv = service.split(".", 1)

        payload: dict = {}
        if data:
            try:
                payload = json.loads(data)
            except json.JSONDecodeError as exc:
                await interaction.response.send_message(
                    f"❌ JSON invalide : {exc}", ephemeral=True
                )
                return
        if not isinstance(payload, dict):
            await interaction.response.send_message("Le JSON doit être un objet.", ephemeral=True)
            return
        if entity:
            payload["entity_id"] = entity

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await ha_client.call_service(domain, srv, payload)
        except HomeAssistantError as exc:
            await interaction.followup.send(
                f"❌ Erreur HA : {exc}", ephemeral=True
            )
            return

        target = f" sur `{entity}`" if entity else ""
        await interaction.followup.send(
            f"✅ `{service}`{target} : c'est fait.", ephemeral=True
        )

    return _generic_ha_command


def _build_clear_command() -> app_commands.Command:
    """Factory : commande /clear count:<n> pour purger un channel."""

    @app_commands.command(name="clear", description="Supprime les N derniers messages du channel ou post de forum courant")
    @app_commands.describe(count="Nombre de messages à supprimer (1-1000)")
    async def _clear(interaction: discord.Interaction, count: app_commands.Range[int, 1, 1000]) -> None:
        channel = interaction.channel
        # TextChannel (salon texte) OU Thread (post de forum / fil de discussion) :
        # les deux savent purger, verifier les permissions et exposent .guild.
        if channel is None or not isinstance(channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message(
                "❌ Cette commande ne marche que dans un salon texte ou un post de forum.",
                ephemeral=True,
            )
            return

        # Permission cote utilisateur
        member = interaction.user
        if isinstance(member, discord.Member) and not channel.permissions_for(member).manage_messages:
            await interaction.response.send_message(
                "❌ Tu as besoin de la permission « Gérer les messages » pour utiliser cette commande.",
                ephemeral=True,
            )
            return

        # Permission cote bot
        me = channel.guild.me if channel.guild else None
        if me and not channel.permissions_for(me).manage_messages:
            await interaction.response.send_message(
                "❌ Le bot n'a pas la permission « Gérer les messages » sur ce salon. "
                "Ajoute-la dans Paramètres du serveur > Rôles, ou réinvite le bot.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            deleted = await channel.purge(limit=count, reason=f"/clear par {interaction.user}")
        except discord.HTTPException as exc:
            await interaction.followup.send(
                f"❌ Erreur lors de la suppression : {exc}", ephemeral=True
            )
            return

        await interaction.followup.send(
            f"🧹 {len(deleted)} message(s) supprimé(s).", ephemeral=True
        )

    return _clear


def _build_demande_command() -> app_commands.Command:
    """Factory : /demande question:<texte>, repondu par l'IA du hub (app/demande.py). Lecture seule."""

    @app_commands.command(name="demande", description="Pose une question à ta maison (lecture seule)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(question="Par exemple : la porte est verrouillée ?")
    async def _demande(interaction: discord.Interaction, question: app_commands.Range[str, 3, demande.QUESTION_MAX]) -> None:
        if not _can_use_generic_ha(interaction):
            await interaction.response.send_message("Commande réservée aux administrateurs du serveur.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            reponse = await demande.repondre(question)
        except Exception as exc:  # noqa: BLE001 — sans réponse, Discord resterait sur « réfléchit… »
            logger.exception("/demande : réponse impossible")
            await _noter(interaction, "demande", f"{question} -> {type(exc).__name__}", False)
            await interaction.followup.send("❌ Je n'ai pas réussi à répondre. Le détail est dans le journal de BotPanel.",
                                            ephemeral=True)
            return
        if reponse.ok:
            embed = discord.Embed(title=question[:256], description=reponse.texte[:4096], color=_COULEUR_DEMANDE)
            if reponse.source:
                embed.set_footer(text=reponse.source[:2048])
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.followup.send(f"❌ {reponse.texte}"[:2000], ephemeral=True)
        await _noter(interaction, "demande", question if reponse.ok else f"{question} -> {reponse.texte}", reponse.ok)

    return _demande


# Deux synchronisations en meme temps se marcheraient dessus (l'une vide l'arbre
# pendant que l'autre le remplit).
_verrou_sync = asyncio.Lock()


async def sync_slash_commands(bot_: discord.Client) -> bool:
    """(Re)construit et pousse toutes les slash commands vers Discord, une a la fois.
    Renvoie False si Discord a refuse (la raison est dans le journal)."""
    async with _verrou_sync:
        return await _sync_slash_commands(bot_)


async def _sync_slash_commands(bot_: discord.Client) -> bool:
    """Le travail lui-meme.

    On cible la guild configuree pour avoir une sync instantanee (sinon
    les commandes globales prennent jusqu'a 1h a se propager).
    """
    tree: app_commands.CommandTree = bot_.tree  # type: ignore[attr-defined]
    guild = discord.Object(id=settings.discord_guild_id)

    # Reset des commandes de la guild
    tree.clear_commands(guild=guild)

    # 1) Commandes generiques (toujours presentes)
    for builder in (_build_generic_ha_command, _build_clear_command, _build_demande_command):
        try:
            tree.add_command(builder(), guild=guild)
        except app_commands.CommandAlreadyRegistered as exc:
            logger.warning("Commande generique deja enregistree : %s", exc)

    # 2) Commandes dynamiques de la DB
    repo = SlashCommandRepository()
    commands = await repo.list_all(only_enabled=True)

    RESERVED = RESERVED_NAMES
    for cmd in commands:
        if cmd.name in RESERVED:
            logger.warning("Commande DB ignoree (nom reserve) : %s", cmd.name)
            continue
        dynamic_cmd = app_commands.Command(
            name=cmd.name,
            description=cmd.description[:100] or "Commande BotPanel",
            callback=_make_callback(cmd),
        )
        try:
            tree.add_command(dynamic_cmd, guild=guild)
        except app_commands.CommandAlreadyRegistered:
            logger.warning("Commande deja enregistree : %s", cmd.name)

    try:
        synced = await tree.sync(guild=guild)
        names = ", ".join(c.name for c in synced) or "(aucune)"
        logger.info(
            "%d commandes slash synchronisees sur la guild %s : %s",
            len(synced), settings.discord_guild_id, names,
        )
        return True
    # Refus de Discord, mais aussi coupure reseau : la commande reste enregistree ici.
    except (discord.DiscordException, aiohttp.ClientError, OSError, asyncio.TimeoutError) as exc:
        logger.error("Commandes slash non synchronisées avec Discord : %s", exc)
        return False
