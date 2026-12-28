"""Taches periodiques de monitoring (multi-blocs).

Chaque bloc actif maintient un message Discord epingle qui est EDITE
(jamais supprime/recree) a chaque cycle. L'ID du message est persiste
dans la table monitoring_blocks pour survivre aux redemarrages.

Pour activer/desactiver/modifier a chaud depuis l'API :
  - update du bloc en DB
  - appel de `refresh_block_task(bot, block_id)`
  - ou `stop_block_task(block_id)` lors d'une suppression

Structure de `config_json` : voir `MonitoringBlockIn` (app/db/models.py).
Les textes (titre, description, footer, libelles, valeurs libres, URLs
d'image) acceptent les placeholders HA {state:...}/{attr:...}/{unit:...} et
le Jinja HA, resolus a chaque cycle avec les VRAIES valeurs.

Boutons sous le message (optionnels) : actions HA du bloc + « Actualiser » ;
apres un clic, le message est re-rendu immediatement (`refresh_block_now`).
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
from typing import Any, Optional

import discord

from app.bot.ha_actions import build_ha_buttons_view
from app.config import settings
from app.db.models import HaButton, MonitoringBlock
from app.db.repositories import LogRepository, MonitoringRepository
from app.ha import ha_client
from app.ha.client import HomeAssistantError

logger = logging.getLogger(__name__)


# block_id -> asyncio.Task
_tasks: dict[int, asyncio.Task] = {}

# Un verrou par bloc : la boucle, « Actualiser » et un clic sur un bouton pouvaient
# se croiser et poster chacun leur message.
_verrous: dict[int, asyncio.Lock] = {}


# -------------------------------------------------------------------
# Lecture de la config d'un bloc
# -------------------------------------------------------------------
def block_config(block: MonitoringBlock) -> dict[str, Any]:
    try:
        cfg = json.loads(block.config_json or "{}")
    except json.JSONDecodeError:
        cfg = {}
    return cfg if isinstance(cfg, dict) else {}


def block_buttons(block: MonitoringBlock) -> list[HaButton]:
    """Boutons d'action HA du bloc (les entrees invalides sont ignorees)."""
    out: list[HaButton] = []
    for item in block_config(block).get("buttons") or []:
        try:
            if item.get("label"):
                out.append(HaButton(**item))
        except Exception:  # noqa: BLE001
            logger.warning("Bouton monitoring invalide ignore : %r", item)
    return out


def _is_url(value: str | None) -> bool:
    return bool(value) and str(value).strip().lower().startswith(("http://", "https://"))


# -------------------------------------------------------------------
# Resolution des valeurs
# -------------------------------------------------------------------
async def _tpl(text: str | None) -> str:
    """Resout {state:...}/{attr:...}/{unit:...}/Jinja HA dans un texte."""
    from app.bot.notifications import _resolve_template  # import tardif (cycle bot)

    if not text:
        return ""
    try:
        return await _resolve_template(text, None, resolve_vars=False)
    except Exception as exc:  # noqa: BLE001 — un champ ne doit jamais casser le bloc
        logger.warning("Resolution monitoring echouee (%r) : %s", text, exc)
        return text


def _format_number(value: Any, decimals: Any) -> Any:
    """Arrondit une valeur numerique si `decimals` est renseigne (sinon inchange)."""
    if decimals in (None, ""):
        return value
    try:
        return f"{float(value):.{max(0, min(6, int(decimals)))}f}"
    except (TypeError, ValueError):
        return value


async def _resolve_field_value(field: dict[str, Any]) -> str:
    """Resout la valeur a afficher pour un field d'un bloc monitoring.

    Deux modes :
      - `value_template` rempli : texte libre avec placeholders HA / Jinja
        (ex. "{state:sensor.temp|--} °C / {state:sensor.hum}%") ;
      - sinon `entity_id` (+ `attribute`) : la valeur de l'entite, avec le
        suffixe choisi ou, a defaut, l'unite HA de l'entite.
    """
    template = (field.get("value_template") or "").strip()
    entity_id = (field.get("entity_id") or "").strip()
    # Un placeholder colle dans « entite » est traite comme un template.
    if not template and "{" in entity_id:
        template, entity_id = entity_id, ""
    if template:
        return await _tpl(template) or "\u200b"

    if not entity_id:
        return "_entité manquante_"

    try:
        state = await ha_client.get_state(entity_id)
    except HomeAssistantError:
        state = None
    if state is None:
        return "_indisponible_"

    attrs = state.get("attributes", {}) or {}
    attribute = (field.get("attribute") or "").strip()
    if attribute:
        value = attrs.get(attribute)
        if value is None:
            return "_attribut absent_"
    else:
        value = state.get("state", "?")
        if value in ("unavailable", "unknown"):
            return "_indisponible_"

    value = _format_number(value, field.get("decimals"))
    suffix = field.get("suffix")
    if not suffix and not attribute:
        suffix = attrs.get("unit_of_measurement") or ""
    text = f"**{value}**"
    if suffix:
        text = f"{text} {suffix}"
    return text


async def render_block(block: MonitoringBlock) -> dict[str, Any]:
    """Calcule le contenu affiche d'un bloc (valeurs HA reelles incluses).

    Sert a la fois a l'embed Discord et a l'apercu de l'editeur.
    """
    cfg = block_config(block)
    champs = (cfg.get("fields") or [])[:25]

    # Tout est demande a Home Assistant EN MEME TEMPS (avant : un champ apres l'autre).
    n = len(champs)
    textes = await asyncio.gather(
        _tpl(block.name), _tpl(cfg.get("thumbnail_url")), _tpl(cfg.get("image_url")),
        _tpl(cfg.get("description")), _tpl(block.footer),
        *(_tpl(f.get("label")) for f in champs),
        *(_resolve_field_value(f) for f in champs),
    )
    title, thumbnail, image, description, footer = textes[:5]
    libelles, valeurs = textes[5:5 + n], textes[5 + n:]

    title = title or "Monitoring"
    icon = (block.icon or "").strip()
    thumbnail, image = thumbnail.strip(), image.strip()
    if icon and _is_url(icon):
        thumbnail = thumbnail or icon      # une icone URL devient la miniature
    elif icon:
        title = f"{icon}  {title}"

    # Limites Discord : 6000 caracteres pour tout le message, pied compris.
    title, footer = title[:256], (footer or "Mise à jour")[:2048]
    description = description[: min(4096, 6000 - len(title) - len(footer))]
    reste = 6000 - len(title) - len(footer) - len(description)

    fields: list[dict[str, Any]] = []
    for field, label, valeur in zip(champs, libelles, valeurs):
        label = label or field.get("entity_id") or "Champ"
        if field.get("icon"):
            label = f"{field['icon']} {label}"
        label, valeur = label[:256], valeur[:1024]
        reste -= len(label) + len(valeur)
        if reste < 0:
            break
        fields.append({"name": label, "value": valeur, "inline": bool(field.get("inline", True))})

    return {
        "title": title,
        "description": description,
        "fields": fields,
        "footer": footer,
        "show_timestamp": cfg.get("show_timestamp", True) is not False,
        "thumbnail_url": thumbnail if _is_url(thumbnail) else "",
        "image_url": image if _is_url(image) else "",
        "buttons": [b.model_dump() for b in block_buttons(block)],
        "refresh_button": bool(cfg.get("refresh_button")),
    }


async def _build_embed(block: MonitoringBlock) -> discord.Embed:
    data = await render_block(block)
    embed = discord.Embed(
        title=data["title"],
        description=data["description"] or None,
        color=block.color,
        timestamp=dt.datetime.now(dt.timezone.utc) if data["show_timestamp"] else None,
    )
    if not data["fields"] and not data["description"]:
        embed.description = "_Aucun champ configuré._"
    for f in data["fields"]:
        embed.add_field(name=f["name"], value=f["value"] or "\u200b", inline=f["inline"])
    if data["thumbnail_url"]:
        embed.set_thumbnail(url=data["thumbnail_url"])
    if data["image_url"]:
        embed.set_image(url=data["image_url"])
    embed.set_footer(text=data["footer"])
    return embed


async def _build_view(block: MonitoringBlock) -> discord.ui.View | None:
    """Boutons sous le message : actions HA + « Actualiser » optionnel."""
    from app.bot.views import cid_monitoring_button, cid_monitoring_refresh

    extra = []
    if block_config(block).get("refresh_button"):
        extra.append(discord.ui.Button(
            style=discord.ButtonStyle.secondary,
            label="Actualiser",
            emoji="\U0001f504",
            custom_id=cid_monitoring_refresh(block.id),
        ))
    return await build_ha_buttons_view(
        block_buttons(block),
        lambda idx, btn: cid_monitoring_button(block.id, idx, btn),
        extra,
    )


# -------------------------------------------------------------------
# Message a editer (creation si absent)
# -------------------------------------------------------------------
def _salon_du_bloc(block: MonitoringBlock) -> str:
    return block.channel_id or str(settings.discord_monitoring_channel_id)


async def _get_channel(bot_: discord.Client, cid: int):
    return bot_.get_channel(cid) or await bot_.fetch_channel(cid)


async def _post_new_message(
    channel, block: MonitoringBlock, embed: discord.Embed, view
) -> tuple[Optional[discord.Message], Optional[str]]:
    """Poste (et epingle) un nouveau message pour le bloc. Renvoie (message, erreur)."""
    from app.bot.notifications import avec_essais, raison_discord

    contenu = {"embed": embed} if view is None else {"embed": embed, "view": view}
    try:
        message = await avec_essais(lambda: channel.send(**contenu))
    except discord.HTTPException as exc:
        logger.error("Echec envoi message monitoring %s : %s", block.id, exc)
        return None, raison_discord(exc)
    await MonitoringRepository().set_message_id(block.id, str(message.id), _salon_du_bloc(block))
    try:
        await message.pin(reason="BotPanel monitoring")
    except discord.HTTPException:
        logger.warning("Bloc « %s » : message non épinglé (permission « Gérer les messages » manquante ?)",
                       block.name)
    return message, None


async def _retirer_message(bot_: discord.Client, salon_id: str, message_id: str) -> bool:
    """Efface un message de monitoring poste par le bot (il resterait epingle et fige).
    True s'il n'est plus la, meme s'il avait deja ete efface a la main."""
    try:
        salon = await _get_channel(bot_, int(salon_id))
        await salon.get_partial_message(int(message_id)).delete()
    except discord.NotFound:
        pass
    except (discord.HTTPException, AttributeError, TypeError, ValueError) as exc:
        logger.warning("Message de monitoring non retiré (salon %s) : %s", salon_id, exc)
        return False
    return True


async def retirer_message_du_bloc(bot_: discord.Client, block: MonitoringBlock) -> bool:
    """Bloc arrete ou sur le point d'etre supprime : efface son message Discord.
    Sa tache doit deja etre arretee (sinon elle en reposterait un)."""
    if not block.message_id:
        return True
    if not await _retirer_message(bot_, block.message_channel_id or _salon_du_bloc(block), block.message_id):
        return False
    await MonitoringRepository().set_message_id(block.id, None)
    return True


async def _update_block_message(
    bot_: discord.Client, block: MonitoringBlock
) -> tuple[Optional[discord.Message], bool, Optional[str]]:
    """Re-rend le bloc et edite son message. Renvoie (message, ok, detail).

    - Le message est edite directement par son id (un appel Discord par cycle
      au lieu de deux : plus de lecture du message avant chaque edition).
    - Il n'est recree QUE s'il a vraiment disparu (supprime a la main) ou si le
      bloc a change de salon. Une panne passagere de Discord ne cree plus de
      second message epingle.
    """
    from app.bot.notifications import avec_essais, raison_discord

    salon_id = _salon_du_bloc(block)
    try:
        channel = await _get_channel(bot_, int(salon_id))
    except (TypeError, ValueError):
        return None, False, f"Identifiant de salon invalide : {salon_id!r}"
    except discord.NotFound:
        return None, False, f"Salon {salon_id} introuvable (supprimé ?)"
    except discord.HTTPException as exc:
        return None, False, raison_discord(exc)
    if not hasattr(channel, "send"):
        return None, False, "Ce salon n'accepte pas de message (forum ou catégorie) : choisis un salon texte ou un fil."

    try:
        embed, view = await asyncio.gather(_build_embed(block), _build_view(block))
    except HomeAssistantError as exc:
        logger.warning("HA indisponible pour bloc %s : %s", block.id, exc)
        return None, False, f"Home Assistant indisponible : {exc}"[:300]

    a_demenage = bool(block.message_id and block.message_channel_id
                      and block.message_channel_id != salon_id)
    if block.message_id and not a_demenage and hasattr(channel, "get_partial_message"):
        try:
            partial = channel.get_partial_message(int(block.message_id))
            # view=None retire d'eventuels anciens boutons supprimes dans l'editeur.
            message = await avec_essais(lambda: partial.edit(embed=embed, view=view))
            return message, True, None
        except discord.NotFound:
            logger.info("Message monitoring introuvable pour bloc %s, recreation.", block.id)
        except discord.HTTPException as exc:
            logger.error("Edit du message monitoring %s echoue : %s", block.id, exc)
            return None, False, raison_discord(exc)

    message, erreur = await _post_new_message(channel, block, embed, view)
    if message is not None and a_demenage:
        await _retirer_message(bot_, block.message_channel_id, block.message_id)
    return message, message is not None, erreur


# Dernier passage de chaque bloc (en memoire) : {block_id: {"ok", "quand", "detail",
# "depuis"}} ; "depuis" = premier echec d'une serie, sinon None. Affiche dans la liste
# du site et lu par app/surveillance_ha.py ; l'historique ne note que les changements.
_etats: dict[int, dict[str, Any]] = {}


def etats() -> dict[int, dict[str, Any]]:
    return _etats


async def _noter_passage(
    block: MonitoringBlock, message: Optional[discord.Message], ok: bool, detail: Optional[str]
) -> None:
    """Garde l'etat du bloc, et n'ecrit dans l'historique que s'il a CHANGE.

    Avant, chaque passage reussi faisait une ligne (plus de 100 par jour) : les
    envois et les vraies erreurs etaient noyes.
    """
    avant = _etats.get(block.id)
    maintenant = dt.datetime.now(dt.timezone.utc)
    depuis = None if ok else (avant or {}).get("depuis") or maintenant.isoformat(timespec="seconds")
    _etats[block.id] = {
        "ok": ok, "detail": detail, "depuis": depuis,
        "quand": maintenant.strftime("%Y-%m-%d %H:%M:%S"),
    }
    if ok:
        if avant is None or avant["ok"]:
            return
        detail = "De nouveau à jour"
    elif avant is not None and not avant["ok"] and avant["detail"] == detail:
        return
    try:
        await LogRepository().add(
            kind="monitoring",
            notification_slug=block.name,
            channel_id=block.channel_id,
            message_id=str(message.id) if message else None,
            detail=detail,
            success=ok,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Historique du bloc %s impossible", block.id)


async def _passage(bot_: discord.Client, block_id: int) -> tuple[Optional[MonitoringBlock], bool, Optional[str]]:
    """Un passage complet : relit le bloc, met son message a jour, garde l'etat.

    Renvoie (bloc, ok, detail) ; bloc vaut None s'il est supprime ou desactive.
    """
    async with _verrous.setdefault(block_id, asyncio.Lock()):
        block = await MonitoringRepository().get_by_id(block_id)
        if block is None or not block.enabled:
            return None, False, "Bloc désactivé ou supprimé"
        try:
            message, ok, detail = await _update_block_message(bot_, block)
        except Exception as exc:  # noqa: BLE001 — la boucle ne doit jamais mourir en silence
            from app.bot.notifications import PANNES, raison_discord

            message, ok, detail = None, False, raison_discord(exc)
            if isinstance(exc, PANNES):         # Internet coupé : rien à corriger dans BotPanel
                logger.warning("Bloc « %s » pas mis à jour : %s", block.name, detail)
            else:
                logger.exception("Cycle de monitoring en erreur (bloc %s)", block_id)
        await _noter_passage(block, message, ok, detail)
        return block, ok, detail


async def refresh_block_now(bot_: discord.Client, block_id: int) -> tuple[bool, Optional[str]]:
    """Met a jour tout de suite le message d'un bloc actif (bouton / panel).
    Renvoie (ok, raison de l'echec)."""
    _, ok, detail = await _passage(bot_, block_id)
    return ok, detail


# -------------------------------------------------------------------
# Boucle d'un bloc
# -------------------------------------------------------------------
# Apres un echec, nouvel essai toutes les minutes pendant ce temps-la, puis au rythme
# habituel : un bloc mis a jour toutes les heures ne reste pas une heure sur un raté.
_ESSAIS_RAPPROCHES = dt.timedelta(minutes=10)


def _attente(block: MonitoringBlock) -> int:
    """Secondes avant le prochain passage."""
    normale = max(30, block.interval_seconds)
    depuis = (_etats.get(block.id) or {}).get("depuis")
    if depuis and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(depuis) < _ESSAIS_RAPPROCHES:
        return min(normale, 60)
    return normale


async def _block_loop(bot_: discord.Client, block_id: int) -> None:
    logger.info("Demarrage task monitoring bloc=%s", block_id)
    while True:
        try:
            block, _, _ = await _passage(bot_, block_id)
        except Exception:  # noqa: BLE001 — base occupee : on reessaie au prochain tour
            logger.exception("Lecture du bloc %s impossible", block_id)
            await asyncio.sleep(60)
            continue
        if block is None:
            logger.info("Arret task monitoring bloc=%s (desactive ou supprime).", block_id)
            return
        await asyncio.sleep(_attente(block))


# -------------------------------------------------------------------
# API du module (appele depuis client.py et les routes API)
# -------------------------------------------------------------------
async def stop_block_task(block_id: int) -> None:
    """Stoppe la task d'un bloc (avant suppression ou desactivation)."""
    existing = _tasks.pop(block_id, None)
    _etats.pop(block_id, None)
    if existing is not None and not existing.done():
        # On laisse finir un passage en cours : l'interrompre entre l'envoi du
        # message et l'enregistrement de son id laissait un message orphelin.
        async with _verrous.setdefault(block_id, asyncio.Lock()):
            existing.cancel()
        await asyncio.gather(existing, return_exceptions=True)


async def refresh_block_task(bot_: discord.Client, block_id: int) -> None:
    """Redemarre la task d'un bloc (apres modif via l'API)."""
    await stop_block_task(block_id)

    repo = MonitoringRepository()
    block = await repo.get_by_id(block_id)
    if block is None or not block.enabled:
        return

    task = asyncio.create_task(_block_loop(bot_, block_id), name=f"monitor:{block_id}")
    _tasks[block_id] = task


async def start_monitoring_tasks(bot_: discord.Client) -> None:
    """(Re)demarre les taches de tous les blocs actives, arrete celles des blocs
    disparus (demarrage du bot, import d'une sauvegarde)."""
    repo = MonitoringRepository()
    blocks = await repo.list_all()
    actifs = {b.id for b in blocks if b.enabled}
    for block_id in [i for i in _tasks if i not in actifs]:
        await stop_block_task(block_id)
    for block in blocks:
        if block.enabled:
            await refresh_block_task(bot_, block.id)
    logger.info("%d tasks de monitoring actives", sum(1 for b in blocks if b.enabled))
