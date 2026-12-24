"""Vues Discord et boutons persistants pour les notifications.

Strategie pour le timeout 15 min des boutons : toutes les Views utilisent
`timeout=None` et chaque bouton a un `custom_id` stable encodant le type d'action
et l'ID cible en base. Un handler unique (`PersistentDispatcher`) est enregistre
au demarrage via `bot.add_view(...)` pour intercepter les clics meme apres
redemarrage du bot.
"""

from __future__ import annotations

import asyncio
import logging

import discord
from discord.ui import Button, View

from app.bot.ha_actions import (
    call_ha_button, empreinte_action, make_button, resolve_link_url, retrouver_bouton,
)
from app.bot.webhooks import WebhookError, call_webhook, load_message_vars
from app.db.models import HaButton, Notification, NotificationButton
from app.db.repositories import LogRepository, NotificationRepository

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------
# Helpers custom_id
# -----------------------------------------------------------------
#   Format : "bp:<action>:<notif_id>[:<button_id>]"
#     - bp:del:<notif_id>             -> supprime le message
#     - bp:snz:<notif_id>             -> re-envoie la notif apres N minutes
#     - bp:btn:<notif_id>:<button_id> -> action (HA ou webhook) du bouton custom
#     - bp:cbtn:<cmd_id>:<idx>:<empreinte>   -> bouton sous la reponse d'une commande
#     - bp:mbtn:<block_id>:<idx>:<empreinte> -> bouton sous un bloc de monitoring
#       (empreinte de l'action, voir `ha_actions.retrouver_bouton` ; absente sur les
#       messages d'avant la 2.4.0)
#   Les boutons « lien » n'ont pas de custom_id : Discord ouvre l'URL lui-meme.
#     - bp:mref:<block_id>            -> « Actualiser » un bloc de monitoring
# -----------------------------------------------------------------
CUSTOM_ID_PREFIX = "bp"

# Re-envois « Snooze » en attente (references gardees jusqu'a la fin de la tache).
_snooze_tasks: set[asyncio.Task] = set()


def _cid_delete(notif_id: int) -> str:
    return f"{CUSTOM_ID_PREFIX}:del:{notif_id}"


def _cid_snooze(notif_id: int) -> str:
    return f"{CUSTOM_ID_PREFIX}:snz:{notif_id}"


def _cid_custom(notif_id: int, button_id: int) -> str:
    return f"{CUSTOM_ID_PREFIX}:btn:{notif_id}:{button_id}"


def _cid_preview(idx: int) -> str:
    return f"{CUSTOM_ID_PREFIX}:preview:{idx}"


def cid_command_button(cmd_id: int, idx: int, button: HaButton) -> str:
    return f"{CUSTOM_ID_PREFIX}:cbtn:{cmd_id}:{idx}:{empreinte_action(button)}"


def cid_monitoring_button(block_id: int, idx: int, button: HaButton) -> str:
    return f"{CUSTOM_ID_PREFIX}:mbtn:{block_id}:{idx}:{empreinte_action(button)}"


def cid_monitoring_refresh(block_id: int) -> str:
    return f"{CUSTOM_ID_PREFIX}:mref:{block_id}"


# -----------------------------------------------------------------
# View construite a l'envoi d'une notification
# -----------------------------------------------------------------
async def build_notification_view(notif: Notification, variables: dict | None = None) -> View:
    """Cree une View persistante avec les boutons configures.

    - Si notif.id est falsy (test ephemere d'une notif non sauvegardee) :
      tous les boutons sont en mode 'preview' et repondent "test, non actif".
    - Si notif.id est set : les boutons avec un id en DB sont interactifs,
      ceux sans id (nouveaux dans l'editeur, pas encore sauves) restent
      en mode preview.
    - Les boutons lien ouvrent directement leur URL ({var:...} resolus avec
      `variables`), meme en test.
    """
    view = View(timeout=None)
    is_preview_notif = not notif.id

    liens = await asyncio.gather(*(resolve_link_url(b, variables) for b in notif.buttons))
    for idx, (btn, lien) in enumerate(zip(notif.buttons, liens)):
        if len(view.children) >= 23:  # garde la place pour Snooze / Supprimer
            break
        if is_preview_notif or not btn.id:
            cid = _cid_preview(idx)
        else:
            cid = _cid_custom(notif.id, btn.id)
        item = make_button(btn, cid, lien)
        if item is not None:
            view.add_item(item)

    if notif.snooze_button:
        view.add_item(
            Button(
                style=discord.ButtonStyle.secondary,
                label=f"Snooze {notif.snooze_minutes}min",
                emoji="\U0001f514",  # bell
                custom_id=_cid_preview(900) if is_preview_notif else _cid_snooze(notif.id),
            )
        )

    if notif.delete_button:
        view.add_item(
            Button(
                style=discord.ButtonStyle.danger,
                label="Supprimer",
                emoji="\U0001f5d1",  # wastebasket
                custom_id=_cid_preview(901) if is_preview_notif else _cid_delete(notif.id),
            )
        )

    return view


# -----------------------------------------------------------------
# Dispatcher persistant
# -----------------------------------------------------------------
class PersistentDispatcher(View):
    """View enregistree une fois au boot pour router tous les clics BotPanel.

    Elle ne contient aucun bouton "en dur" ; elle utilise `interaction_check`
    sur une vue vide — en pratique, discord.py route par custom_id des qu'on
    enregistre une view persistante avec un bouton qui a un custom_id et
    timeout=None. On s'appuie donc sur un routing manuel via on_interaction.
    """

    def __init__(self) -> None:
        super().__init__(timeout=None)


async def run_button_action(
    interaction: discord.Interaction,
    button: HaButton | NotificationButton,
    *,
    source: str,
    source_id: int,
    source_name: str,
) -> tuple[bool, str, str]:
    """Execute l'action d'un bouton cliquable (HA ou webhook).

    Renvoie (succes, detail pour l'historique, reponse ephemere pour Discord).
    """
    if button.action == "webhook":
        message_id = str(interaction.message.id) if interaction.message else None
        user = interaction.user
        context = {
            "source": source,
            "source_id": source_id,
            "source_name": source_name,
            "button": button.label,
            "user": {"id": str(user.id), "name": str(user)} if user else None,
            "channel_id": str(interaction.channel_id) if interaction.channel_id else None,
            "message_id": message_id,
        }
        try:
            answer = await call_webhook(
                button.url or "",
                data_json=button.ha_data_json,
                variables=await load_message_vars(message_id),
                context=context,
            )
        except WebhookError as exc:
            logger.warning("Bouton webhook « %s » : %s", button.label, exc)
            return False, f"webhook -> {exc}", f"\u274c Erreur : {exc}"
        except Exception as exc:  # noqa: BLE001
            logger.exception("Erreur bouton webhook « %s »", button.label)
            return False, f"webhook -> {exc}", f"\u274c Erreur : {exc}"
        return True, "webhook", answer or f"\u2705 {button.label} : c'est fait."

    if button.action == "link":  # normalement jamais clique cote bot
        return True, "lien", "Lien."

    try:
        await call_ha_button(button)
    except Exception as exc:  # HomeAssistantError remonte ici
        logger.error("Erreur appel HA depuis bouton « %s » : %s", button.label, exc)
        return False, f"{button.ha_service} -> {exc}", f"\u274c Erreur : {exc}"
    return True, button.ha_service or "", f"\u2705 {button.label} : c'est fait."


async def _log_click(
    interaction: discord.Interaction,
    *,
    notif_id: int,
    kind: str,
    button_label: str,
    slug: str | None = None,
    detail: str | None = None,
    success: bool = True,
) -> None:
    user = interaction.user
    if slug is None:
        notif = await NotificationRepository().get_by_id(notif_id)
        slug = notif.slug if notif else None
    await LogRepository().add(
        kind=kind,
        notification_id=notif_id,
        notification_slug=slug,
        channel_id=str(interaction.channel_id) if interaction.channel_id else None,
        message_id=str(interaction.message.id) if interaction.message else None,
        user_id=str(user.id) if user else None,
        user_name=str(user) if user else None,
        button_label=button_label,
        detail=detail,
        success=success,
    )


async def _handle_delete(interaction: discord.Interaction, notif_id: int) -> None:
    if interaction.message is None:
        await interaction.response.send_message("Message introuvable.", ephemeral=True)
        return
    # Accuse le clic tout de suite : sans reponse, Discord affichait
    # « Echec de l'interaction » meme quand le message etait bien supprime.
    await interaction.response.defer()
    try:
        await interaction.message.delete()
        await _log_click(interaction, notif_id=notif_id, kind="delete", button_label="Supprimer")
    except discord.HTTPException as exc:
        logger.error("Echec suppression message : %s", exc)
        await _log_click(
            interaction, notif_id=notif_id, kind="delete",
            button_label="Supprimer", detail=str(exc)[:200], success=False,
        )
        await interaction.followup.send("Impossible de supprimer le message.", ephemeral=True)


async def _handle_snooze(interaction: discord.Interaction, notif_id: int) -> None:
    # Repondre d'abord : Discord n'attend que 3 secondes, et la suppression du
    # message pouvait les prendre (« Echec de l'interaction » alors que tout allait bien).
    await interaction.response.defer(ephemeral=True, thinking=True)
    repo = NotificationRepository()
    notif = await repo.get_by_id(notif_id)
    if notif is None:
        await interaction.followup.send("Notification introuvable.", ephemeral=True)
        return

    delay = max(1, notif.snooze_minutes) * 60
    # Les {var:...} du message d'origine (ex. nom du film, VM) : le re-envoi les reprend.
    variables = await load_message_vars(str(interaction.message.id)) if interaction.message else {}

    async def _resend() -> None:
        await asyncio.sleep(delay)
        from app.bot.notifications import send_notification  # import tardif
        await send_notification(notif.slug, variables or None, source="snooze")

    # On garde une reference a la tache (sinon Python peut l'oublier en route).
    task = asyncio.create_task(_resend(), name=f"snooze:{notif.slug}")
    _snooze_tasks.add(task)
    task.add_done_callback(_snooze_tasks.discard)

    # Le rappel est lance : on peut retirer le message courant.
    try:
        if interaction.message:
            await interaction.message.delete()
    except discord.HTTPException as exc:
        logger.warning("Snooze : message d'origine non supprimé (%s)", exc)

    await _log_click(
        interaction, notif_id=notif_id, slug=notif.slug, kind="snooze",
        button_label=f"Snooze {notif.snooze_minutes}min",
        detail=f"Renvoi dans {notif.snooze_minutes} min",
    )
    await interaction.followup.send(
        f"C'est noté : la notification revient dans {notif.snooze_minutes} min.", ephemeral=True,
    )


async def _handle_custom_button(
    interaction: discord.Interaction, notif_id: int, button_id: int
) -> None:
    repo = NotificationRepository()
    notif = await repo.get_by_id(notif_id)
    if notif is None:
        await interaction.response.send_message(
            "Notification introuvable.", ephemeral=True
        )
        return

    target: NotificationButton | None = next(
        (b for b in notif.buttons if b.id == button_id), None
    )
    if target is None:
        await interaction.response.send_message(
            "Ce bouton n'existe plus : la notification a été modifiée depuis.", ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)
    ok, detail, reply = await run_button_action(
        interaction, target, source="notification", source_id=notif_id, source_name=notif.slug,
    )
    await _log_click(
        interaction, notif_id=notif_id, slug=notif.slug, kind="button",
        button_label=target.label, detail=detail[:300], success=ok,
    )
    await interaction.followup.send(reply, ephemeral=True)


async def _handle_command_button(
    interaction: discord.Interaction, cmd_id: int, idx: int, empreinte: str | None = None
) -> None:
    """Bouton d'action sous la reponse d'une commande slash."""
    from app.db.repositories import SlashCommandRepository

    cmd = await SlashCommandRepository().get_by_id(cmd_id)
    target = retrouver_bouton(cmd.buttons, idx, empreinte) if cmd else None
    if target is None:
        await interaction.response.send_message(
            "Ce bouton n'existe plus : relance la commande.", ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True, thinking=True)
    ok, detail, reply = await run_button_action(
        interaction, target, source="command", source_id=cmd_id, source_name=cmd.name,
    )
    await LogRepository().add(
        kind="button", notification_slug=f"/{cmd.name}",
        channel_id=str(interaction.channel_id) if interaction.channel_id else None,
        user_id=str(interaction.user.id) if interaction.user else None,
        user_name=str(interaction.user) if interaction.user else None,
        button_label=target.label, detail=detail[:300], success=ok,
    )
    await interaction.followup.send(reply, ephemeral=True)


async def _handle_monitoring_button(
    interaction: discord.Interaction, block_id: int, idx: int | None, empreinte: str | None = None
) -> None:
    """Bouton sous un bloc de monitoring : action HA (idx) ou « Actualiser » (None).

    Dans les deux cas, le message du bloc est re-rendu juste apres pour que
    les valeurs affichees refletent tout de suite le nouvel etat.
    """
    from app.bot.monitoring import block_buttons, refresh_block_now
    from app.db.repositories import MonitoringRepository

    block = await MonitoringRepository().get_by_id(block_id)
    if block is None:
        await interaction.response.send_message("Bloc introuvable.", ephemeral=True)
        return

    await interaction.response.defer(ephemeral=True, thinking=True)

    async def noter(label: str, detail: str, ok: bool) -> None:
        await LogRepository().add(
            kind="button", notification_slug=block.name,
            channel_id=str(interaction.channel_id) if interaction.channel_id else None,
            user_id=str(interaction.user.id) if interaction.user else None,
            user_name=str(interaction.user) if interaction.user else None,
            button_label=label, detail=detail[:300], success=ok,
        )

    label, detail = "Actualiser", "monitoring"
    if idx is not None:
        target = retrouver_bouton(block_buttons(block), idx, empreinte)
        if target is None:
            await interaction.followup.send(
                "Ce bouton n'existe plus : le bloc a été modifié depuis.", ephemeral=True
            )
            return
        label = target.label
        ok, detail, reply = await run_button_action(
            interaction, target, source="monitoring", source_id=block_id, source_name=block.name,
        )
        if not ok:
            await noter(label, detail, False)
            await interaction.followup.send(reply, ephemeral=True)
            return
        # Laisse a HA le temps d'appliquer le changement avant de relire l'etat.
        await asyncio.sleep(1.5)

    maj, _ = await refresh_block_now(interaction.client, block_id)
    # L'action a marche : si seul le message du bloc n'a pas pu etre mis a jour, on le dit.
    await noter(label, detail if maj else f"{detail} · bloc non mis à jour", maj or idx is not None)
    if maj:
        texte = f"\u2705 {label} : bloc mis à jour."
    elif idx is not None:
        texte = f"\u2705 {label} : c'est fait. \u26a0\ufe0f Mais le bloc n'a pas pu être mis à jour."
    else:
        texte = "\u26a0\ufe0f Le bloc n'a pas pu être mis à jour (voir l'historique)."
    await interaction.followup.send(texte, ephemeral=True)


async def dispatch_interaction(interaction: discord.Interaction) -> bool:
    """Route une interaction vers le handler adequat.

    Retourne True si l'interaction a ete prise en charge par BotPanel.
    """
    if interaction.type != discord.InteractionType.component:
        return False
    custom_id = interaction.data.get("custom_id", "") if interaction.data else ""
    if not custom_id.startswith(f"{CUSTOM_ID_PREFIX}:"):
        return False

    parts = custom_id.split(":")
    # parts: ["bp", action, notif_id, (button_id)?]
    if len(parts) < 3:
        return False
    action = parts[1]
    try:
        notif_id = int(parts[2])
    except ValueError:
        return False

    if action == "preview":
        await interaction.response.send_message(
            "🧪 Bouton de **test** : non actif tant que la notification n'est pas enregistrée.",
            ephemeral=True,
        )
        return True
    if action == "del":
        await _handle_delete(interaction, notif_id)
        return True
    if action == "snz":
        await _handle_snooze(interaction, notif_id)
        return True
    if action == "btn" and len(parts) == 4:
        try:
            button_id = int(parts[3])
        except ValueError:
            return False
        await _handle_custom_button(interaction, notif_id, button_id)
        return True
    if action in ("cbtn", "mbtn") and len(parts) in (4, 5):
        try:
            idx = int(parts[3])
        except ValueError:
            return False
        empreinte = parts[4] if len(parts) == 5 else None
        if action == "cbtn":
            await _handle_command_button(interaction, notif_id, idx, empreinte)
        else:
            await _handle_monitoring_button(interaction, notif_id, idx, empreinte)
        return True
    if action == "mref":
        await _handle_monitoring_button(interaction, notif_id, None)
        return True
    return False


async def register_persistent_views(bot_: discord.Client) -> None:
    """Enregistre le listener d'interactions au boot du bot.

    discord.py 2.x peut router les components via add_view ; on prefere ici
    un listener global pour ne pas avoir a reconstruire toutes les Views au
    boot (les notifs sont dynamiques).
    """
    async def _listener(interaction: discord.Interaction) -> None:
        try:
            await dispatch_interaction(interaction)
        except Exception:
            logger.exception("Erreur dans dispatch_interaction")

    bot_.add_listener(_listener, name="on_interaction")
    logger.info("Dispatcher BotPanel enregistre sur on_interaction")
