"""Vues Discord et boutons persistants pour les notifications.

Chaque bouton a un `custom_id` stable encodant le type d'action et l'ID cible en
base. Un seul routeur (`dispatch_interaction`, branche sur `on_interaction`) recoit
tous les clics et les reponses aux formulaires, meme apres un redemarrage du bot.
"""

from __future__ import annotations

import asyncio
import logging

import discord
from discord.ui import Button, View

from app.bot import formulaires, rappels
from app.bot.ha_actions import (
    call_ha_button, empreinte_action, make_button, resolve_link_url, retrouver_bouton, sans_suivi,
)
from app.bot.webhooks import WebhookError, call_webhook, load_message_vars
from app.db.models import FormQuestion, HaButton, Notification, NotificationButton
from app.db.repositories import LogRepository, NotificationRepository
from app.ha.client import HomeAssistantError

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
#     - bp:oui:<message_id>:<suite>   -> « Oui » a la question « Tu es sur ? » ; suite =
#       l'identifiant du bouton d'origine, sans « bp: » (btn:12:34, cbtn:3:0:ab12cd34…)
#     - bp:non:0                      -> « Annuler » a cette question
#     - bp:form:<suite>               -> reponses au formulaire du bouton d'origine
#       (la aussi, suite = son identifiant sans « bp: »)
# -----------------------------------------------------------------
CUSTOM_ID_PREFIX = "bp"
ME_LE_RAPPELER = "Me le rappeler"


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
async def build_notification_buttons(
    notif: Notification, variables: dict | None = None
) -> tuple[dict[int, Button], list[Button]]:
    """Les boutons d'une notification : ceux d'action par position dans
    `notif.buttons` (un lien vide est saute), puis Snooze et Supprimer.

    - Si notif.id est falsy (test ephemere d'une notif non sauvegardee) :
      tous les boutons sont en mode 'preview' et repondent "test, non actif".
    - Si notif.id est set : les boutons avec un id en DB sont interactifs,
      ceux sans id (nouveaux dans l'editeur, pas encore sauves) restent
      en mode preview.
    - Les boutons lien ouvrent directement leur URL ({var:...} resolus avec
      `variables`), meme en test.
    """
    is_preview_notif = not notif.id
    actions: dict[int, Button] = {}
    systeme: list[Button] = []

    liens = await asyncio.gather(*(resolve_link_url(b, variables) for b in notif.buttons))
    for idx, (btn, lien) in enumerate(zip(notif.buttons, liens)):
        if len(actions) >= 23:  # garde la place pour Snooze / Supprimer
            break
        if is_preview_notif or not btn.id:
            cid = _cid_preview(idx)
        else:
            cid = _cid_custom(notif.id, btn.id)
        item = make_button(btn, cid, lien)
        if item is not None:
            actions[idx] = item

    if notif.snooze_button:
        systeme.append(
            Button(
                style=discord.ButtonStyle.secondary,
                label=ME_LE_RAPPELER + "…" if notif.snooze_choices else f"Snooze {notif.snooze_minutes}min",
                emoji="\U0001f514",  # bell
                custom_id=_cid_preview(900) if is_preview_notif else _cid_snooze(notif.id),
            )
        )

    if notif.delete_button:
        systeme.append(
            Button(
                style=discord.ButtonStyle.danger,
                label="Supprimer",
                emoji="\U0001f5d1",  # wastebasket
                custom_id=_cid_preview(901) if is_preview_notif else _cid_delete(notif.id),
            )
        )

    return actions, systeme


def vue_classique(actions: dict[int, Button], systeme: list[Button]) -> View:
    """La View (persistante) d'un message classique : tous ses boutons a la suite."""
    view = View(timeout=None)
    for item in (*actions.values(), *systeme):
        view.add_item(item)
    return sans_suivi(view)


# -----------------------------------------------------------------
# Dispatcher persistant
# -----------------------------------------------------------------
class Clic:
    """Un clic sur un bouton d'action, jusqu'a la reponse.

    Un bouton peut d'abord demander « Tu es sur ? » ou poser des questions (formulaire) :
    la suite arrive alors dans une AUTRE interaction, qui repasse par le meme chemin.
    - « Oui » vient de la question, un message que seule la personne voit : on le reecrit
      au lieu d'en ajouter un, et le message de la notification est celui note dans
      l'identifiant ;
    - les reponses au formulaire viennent du message de la notification.
    """

    def __init__(self, interaction: discord.Interaction, custom_id: str, message_id: str | None = None,
                 reponses: dict | None = None) -> None:
        self.interaction = interaction
        self.custom_id = custom_id
        self.reponses = reponses
        self.confirme = message_id is not None
        if message_id is None and interaction.message:
            message_id = str(interaction.message.id)
        self.message_id = message_id

    def _suite(self, etape: str) -> str:
        """L'identifiant qui ramene ici apres une question : bp:<etape>:<bouton d'origine>."""
        return f"{CUSTOM_ID_PREFIX}:{etape}:{self.custom_id.removeprefix(CUSTOM_ID_PREFIX + ':')}"

    async def refuser(self, texte: str) -> None:
        """Repond sans rien faire (bouton disparu...)."""
        if self.confirme:
            await self.interaction.response.edit_message(content=texte, view=None)
        else:
            await self.interaction.response.send_message(texte, ephemeral=True)

    async def questionner(self, titre: str, questions: list[FormQuestion]) -> None:
        await formulaires.ouvrir(self.interaction, titre, self._suite("form"), questions)

    async def commencer(self, button: HaButton | None = None) -> bool:
        """Accuse le clic (Discord n'attend que 3 secondes). False : une question
        vient d'etre posee, il n'y a rien a executer pour l'instant."""
        if self.confirme:
            await self.interaction.response.edit_message(content="C'est parti…", view=None)
            return True
        if button is not None and self.reponses is None:
            if button.form:
                await self.questionner(button.label, button.form)
                return False
            if button.confirm:
                await self._demander_confirmation(button)
                return False
        await self.interaction.response.defer(ephemeral=True, thinking=True)
        return True

    async def _demander_confirmation(self, button: HaButton) -> None:
        view = View(timeout=None)
        view.add_item(Button(
            style=discord.ButtonStyle.danger if button.style == "danger" else discord.ButtonStyle.primary,
            label="Oui", custom_id=self._suite(f"oui:{self.message_id or 0}"),
        ))
        view.add_item(Button(style=discord.ButtonStyle.secondary, label="Annuler",
                             custom_id=f"{CUSTOM_ID_PREFIX}:non:0"))
        await self.interaction.response.send_message(
            f"Tu es sûr ? « {button.label} » va être lancé.", view=sans_suivi(view), ephemeral=True,
        )

    async def repondre(self, texte: str) -> None:
        if self.confirme:
            await self.interaction.edit_original_response(content=texte, view=None)
        else:
            await self.interaction.followup.send(texte, ephemeral=True)


async def run_button_action(
    clic: Clic, button: HaButton | NotificationButton, *, source: str, source_id: int, source_name: str,
) -> tuple[bool, str, str]:
    """Execute l'action d'un bouton cliquable (HA ou webhook).

    Les {var:...} de l'action prennent les valeurs de l'envoi du message, puis les
    reponses au formulaire. Renvoie (succes, detail pour l'historique, reponse
    ephemere pour Discord).
    """
    if button.action == "link":  # normalement jamais clique cote bot
        return True, "lien", "Lien."

    reponses = clic.reponses or {}
    variables = {**await load_message_vars(clic.message_id), **reponses}
    dits = f" · {formulaires.resume(reponses)}" if reponses else ""
    cible = "webhook" if button.action == "webhook" else button.ha_service or ""
    fait = f"\u2705 {button.label} : c'est fait."
    try:
        if button.action == "webhook":
            interaction = clic.interaction
            user = interaction.user
            context = {
                "source": source,
                "source_id": source_id,
                "source_name": source_name,
                "button": button.label,
                "user": {"id": str(user.id), "name": str(user)} if user else None,
                "channel_id": str(interaction.channel_id) if interaction.channel_id else None,
                "message_id": clic.message_id,
            }
            if clic.reponses is not None:
                context["form"] = reponses
            fait = await call_webhook(
                button.url or "", data_json=button.ha_data_json, variables=variables, context=context) or fait
        else:
            await call_ha_button(button, variables)
    except (WebhookError, HomeAssistantError) as exc:
        logger.warning("Bouton « %s » (%s) : %s", button.label, cible, exc)
        return False, f"{cible} -> {exc}{dits}", f"\u274c Erreur : {exc}"
    except Exception as exc:  # noqa: BLE001
        logger.exception("Erreur du bouton « %s » (%s)", button.label, cible)
        return False, f"{cible} -> {exc}{dits}", f"\u274c Erreur : {exc}"
    return True, cible + dits, fait


async def _log_click(
    interaction: discord.Interaction,
    *,
    notif_id: int,
    kind: str,
    button_label: str,
    slug: str | None = None,
    detail: str | None = None,
    success: bool = True,
    message_id: str | None = None,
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
        message_id=message_id or (str(interaction.message.id) if interaction.message else None),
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


async def _handle_snooze(clic: Clic, notif_id: int) -> None:
    interaction = clic.interaction
    notif = await NotificationRepository().get_by_id(notif_id)
    if notif is None:
        await clic.refuser("Notification introuvable.")
        return
    if notif.snooze_choices and clic.reponses is None:
        await clic.questionner(ME_LE_RAPPELER, rappels.questions(notif.snooze_choices))
        return

    # Repondre d'abord : Discord n'attend que 3 secondes, et la suppression du
    # message pouvait les prendre (« Echec de l'interaction » alors que tout allait bien).
    await clic.commencer()
    reponses = clic.reponses or {}
    quand = await rappels.programmer(
        notif_id, reponses.get(rappels.QUAND) or str(notif.snooze_minutes),
        # Les {var:...} du message d'origine (ex. nom du film, VM) : le re-envoi les reprend.
        await load_message_vars(clic.message_id),
        discret=rappels.DISCRET in (reponses.get(rappels.OPTIONS) or []),
    )

    # Le rappel est note : on peut retirer le message courant.
    try:
        if interaction.message:
            await interaction.message.delete()
    except discord.HTTPException as exc:
        logger.warning("Snooze : message d'origine non supprimé (%s)", exc)

    await _log_click(
        interaction, notif_id=notif_id, slug=notif.slug, kind="snooze",
        button_label=ME_LE_RAPPELER if reponses else f"Snooze {notif.snooze_minutes}min",
        detail=f"Renvoi {quand}",
    )
    await clic.repondre(f"C'est noté : la notification revient {quand}.")


async def _handle_custom_button(clic: Clic, notif_id: int, button_id: int) -> None:
    repo = NotificationRepository()
    notif = await repo.get_by_id(notif_id)
    if notif is None:
        await clic.refuser("Notification introuvable.")
        return

    target: NotificationButton | None = next(
        (b for b in notif.buttons if b.id == button_id), None
    )
    if target is None:
        await clic.refuser("Ce bouton n'existe plus : la notification a été modifiée depuis.")
        return

    if not await clic.commencer(target):
        return
    ok, detail, reply = await run_button_action(
        clic, target, source="notification", source_id=notif_id, source_name=notif.slug)
    await _log_click(
        clic.interaction, notif_id=notif_id, slug=notif.slug, kind="button",
        button_label=target.label, detail=detail[:300], success=ok, message_id=clic.message_id,
    )
    await clic.repondre(reply)


async def _handle_command_button(clic: Clic, cmd_id: int, idx: int, empreinte: str | None = None) -> None:
    """Bouton d'action sous la reponse d'une commande slash."""
    from app.db.repositories import SlashCommandRepository

    interaction = clic.interaction

    cmd = await SlashCommandRepository().get_by_id(cmd_id)
    target = retrouver_bouton(cmd.buttons, idx, empreinte) if cmd else None
    if target is None:
        await clic.refuser("Ce bouton n'existe plus : relance la commande.")
        return

    if not await clic.commencer(target):
        return
    ok, detail, reply = await run_button_action(
        clic, target, source="command", source_id=cmd_id, source_name=cmd.name)
    await LogRepository().add(
        kind="button", notification_slug=f"/{cmd.name}",
        channel_id=str(interaction.channel_id) if interaction.channel_id else None,
        user_id=str(interaction.user.id) if interaction.user else None,
        user_name=str(interaction.user) if interaction.user else None,
        button_label=target.label, detail=detail[:300], success=ok,
    )
    await clic.repondre(reply)


async def _handle_monitoring_button(
    clic: Clic, block_id: int, idx: int | None, empreinte: str | None = None
) -> None:
    """Bouton sous un bloc de monitoring : action HA (idx) ou « Actualiser » (None).

    Dans les deux cas, le message du bloc est re-rendu juste apres pour que
    les valeurs affichees refletent tout de suite le nouvel etat.
    """
    from app.bot.monitoring import block_buttons, refresh_block_now
    from app.db.repositories import MonitoringRepository

    interaction = clic.interaction
    block = await MonitoringRepository().get_by_id(block_id)
    if block is None:
        await clic.refuser("Bloc introuvable.")
        return
    target = retrouver_bouton(block_buttons(block), idx, empreinte) if idx is not None else None
    if idx is not None and target is None:
        await clic.refuser("Ce bouton n'existe plus : le bloc a été modifié depuis.")
        return

    if not await clic.commencer(target):
        return

    async def noter(label: str, detail: str, ok: bool) -> None:
        await LogRepository().add(
            kind="button", notification_slug=block.name,
            channel_id=str(interaction.channel_id) if interaction.channel_id else None,
            user_id=str(interaction.user.id) if interaction.user else None,
            user_name=str(interaction.user) if interaction.user else None,
            button_label=label, detail=detail[:300], success=ok,
        )

    label, detail = "Actualiser", "monitoring"
    if target is not None:
        label = target.label
        ok, detail, reply = await run_button_action(
            clic, target, source="monitoring", source_id=block_id, source_name=block.name)
        if not ok:
            await noter(label, detail, False)
            await clic.repondre(reply)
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
    await clic.repondre(texte)


async def dispatch_interaction(interaction: discord.Interaction) -> bool:
    """Route une interaction vers le handler adequat.

    Retourne True si l'interaction a ete prise en charge par BotPanel.
    """
    if interaction.type not in (discord.InteractionType.component, discord.InteractionType.modal_submit):
        return False
    data = interaction.data or {}
    custom_id = data.get("custom_id", "")
    if not custom_id.startswith(f"{CUSTOM_ID_PREFIX}:"):
        return False

    parts = custom_id.split(":")
    # parts: ["bp", action, notif_id, (button_id)?]
    message_id = reponses = None
    if parts[1] in ("oui", "form"):     # suite d'une question : le bouton d'origine est au bout
        if parts[1] == "oui":           # bp:oui:<message>:<bouton d'origine>
            message_id, parts = parts[2], ["bp", *parts[3:]]
        else:                           # bp:form:<bouton d'origine>
            reponses, parts = formulaires.lire_reponses(data), ["bp", *parts[2:]]
        custom_id = ":".join(parts)
        if len(parts) < 3 or parts[1] not in ("btn", "cbtn", "mbtn", "snz"):
            return False
    if len(parts) < 3:
        return False
    if parts[1] == "non":
        await interaction.response.edit_message(content="Annulé, rien n'a été lancé.", view=None)
        return True
    clic = Clic(interaction, custom_id, message_id, reponses)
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
        await _handle_snooze(clic, notif_id)
        return True
    if action == "btn" and len(parts) == 4:
        try:
            button_id = int(parts[3])
        except ValueError:
            return False
        await _handle_custom_button(clic, notif_id, button_id)
        return True
    if action in ("cbtn", "mbtn") and len(parts) in (4, 5):
        try:
            idx = int(parts[3])
        except ValueError:
            return False
        empreinte = parts[4] if len(parts) == 5 else None
        if action == "cbtn":
            await _handle_command_button(clic, notif_id, idx, empreinte)
        else:
            await _handle_monitoring_button(clic, notif_id, idx, empreinte)
        return True
    if action == "mref":
        await _handle_monitoring_button(clic, notif_id, None)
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
