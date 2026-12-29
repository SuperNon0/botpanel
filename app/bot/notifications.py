"""Construction et envoi des notifications Discord."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
from typing import Awaitable, Callable

import aiohttp
import discord

from app.bot.client import bot
from app.bot import mise_en_page
from app.bot.views import build_notification_buttons, vue_classique
from app.bot.webhooks import resolve_vars as _resolve_vars, store_message_vars
from app.config import settings
from app.db.models import Notification
from app.db.repositories import LogRepository, NotificationRepository
from app.ha import ha_client

logger = logging.getLogger(__name__)


STYLE_TO_COLOR: dict[str, int] = {
    "yellow": 0xFFD93D,
    "green": 0x4ADE80,
    "purple": 0x8B5CF6,
    "orange": 0xF59E0B,
    "red": 0xEF4444,
}


# ----------------------------------------------------------------------
# Resolution des placeholders {state:..} {attr:..} {unit:..}
# ----------------------------------------------------------------------
# Syntaxe :
#   {state:sensor.xxx}            -> etat brut (str(state))
#   {state:sensor.xxx|--}         -> avec fallback si indisponible
#   {attr:sensor.xxx:friendly_name}
#   {attr:sensor.xxx:friendly_name|--}
#   {unit:sensor.xxx}             -> unit_of_measurement
PLACEHOLDER_RE = re.compile(
    r"\{(state|attr|unit):([a-zA-Z0-9_.]+)(?::([a-zA-Z0-9_]+))?(?:\|([^}]*))?\}"
)


async def _resolve_template(
    template: str, variables: dict | None = None, resolve_vars: bool = True
) -> str:
    """Remplace les placeholders dans une string.

    Trois syntaxes supportees :
      0. Variables API (remplacees en premier, sans round-trip) :
         {var:nom}  {var:nom|defaut}
      1. Syntaxe BotPanel (rapide, no round-trip si pas utilisee) :
         {state:sensor.x}  {state:sensor.x|--}
         {attr:sensor.x:friendly_name}  {unit:sensor.x}
      2. Syntaxe Jinja Home Assistant (envoyee a /api/template) :
         {{ states('sensor.x') }}
         {{ state_attr('sensor.x', 'attr') }}
         {% if ... %}...{% endif %}

    Si plusieurs sont presentes : on resout d'abord les variables API, puis les
    placeholders BotPanel, puis on envoie le resultat a HA pour le Jinja restant.
    """
    if not template or "{" not in template:
        return template

    # 1) Resolution des placeholders BotPanel (rapide, fetch en local)
    if PLACEHOLDER_RE.search(template):
        entities: dict[str, dict | None] = {}
        for match in PLACEHOLDER_RE.finditer(template):
            entity_id = match.group(2)
            if entity_id not in entities:
                entities[entity_id] = None

        async def _lire(entity_id: str) -> dict | None:
            try:
                return await ha_client.get_state(entity_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning("HA get_state(%s) a echoue : %s", entity_id, exc)
                return None

        # Toutes les entites du texte sont lues EN MEME TEMPS (avant : une par une).
        ids = list(entities)
        for entity_id, state in zip(ids, await asyncio.gather(*(_lire(e) for e in ids))):
            entities[entity_id] = state

        def replace(match: re.Match) -> str:
            kind = match.group(1)
            entity_id = match.group(2)
            attr = match.group(3)
            fallback = match.group(4) if match.group(4) is not None else "?"
            state = entities.get(entity_id)
            if state is None:
                return fallback
            if kind == "state":
                return str(state.get("state", fallback))
            if kind == "unit":
                return str(state.get("attributes", {}).get("unit_of_measurement", fallback))
            if kind == "attr":
                if not attr:
                    return fallback
                value = state.get("attributes", {}).get(attr)
                return str(value) if value is not None else fallback
            return fallback

        template = PLACEHOLDER_RE.sub(replace, template)

    # 2) Si la string contient encore du Jinja HA, on demande a HA de la rendre.
    if "{{" in template or "{%" in template:
        try:
            template = await ha_client.render_template(template)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Rendu Jinja HA echoue : %s", exc)

    # 3) Variables dynamiques fournies par l'API — remplacees EN DERNIER pour que
    # leur contenu (potentiellement du texte externe, ex. un log de backup Proxmox)
    # ne soit PAS re-interprete comme un placeholder/Jinja.
    # (resolve_vars=False pour l'apercu editeur : on garde les {var:...} visibles.)
    if resolve_vars:
        template = _resolve_vars(template, variables)

    return template


# ----------------------------------------------------------------------
# Construction de l'embed
# ----------------------------------------------------------------------
_FR_MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def _format_fr_datetime(now: dt.datetime) -> str:
    """Renvoie une date FR absolue : '28 avril 2026 à 14:05'.

    On evite le rendu Discord auto ('aujourd'hui a ...') en n'utilisant
    pas `embed.timestamp` mais en injectant la date directement dans le footer.
    """
    return f"{now.day} {_FR_MONTHS[now.month - 1]} {now.year} à {now:%H:%M}"


# Limites imposees par l'API Discord sur un embed (au-dela -> 400/500).
_LIM_TITLE, _LIM_DESC, _LIM_FNAME, _LIM_FVALUE, _LIM_FOOTER = 256, 4096, 256, 1024, 2048
_LIM_TOTAL, _LIM_FIELDS = 6000, 25


def _clip(text: str, limit: int) -> str:
    """Tronque un texte a `limit` caracteres (ajoute … si coupe)."""
    text = text or ""
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _url_image(url: str | None, quoi: str, slug: str) -> str:
    """Adresse d'image utilisable, ou "" : une adresse invalide (variable vide, texte
    a la place d'un lien) faisait refuser TOUT le message par Discord."""
    url = (url or "").strip()
    if not url:
        return ""
    if not url.lower().startswith(("http://", "https://")) or any(c.isspace() for c in url):
        logger.warning("Notification '%s' : %s ignorée, l'adresse n'est pas un lien : %r", slug, quoi, url[:120])
        return ""
    return url


async def build_embed(notif: Notification, variables: dict | None = None) -> discord.Embed:
    """Construit l'embed Discord d'une notification (resolution des placeholders incluse).

    `variables` : dictionnaire optionnel fourni via l'API pour remplir les {var:nom}
    dans le titre, le message et les champs. Toutes les parties sont bornees aux
    limites Discord (un message tres long — ex. backup multi-VM Proxmox — ne fait
    plus echouer l'envoi).
    """
    # Tous les textes sont resolus EN MEME TEMPS (chacun peut interroger Home
    # Assistant) : avant, titre, message, images, pied et champs passaient un par un.
    async def r(text: str | None) -> str:
        return await _resolve_template(text, variables) if text else ""

    ordered = sorted(notif.fields, key=lambda f: (f.position, f.id or 0))[:_LIM_FIELDS]
    textes = await asyncio.gather(
        r(notif.title), r(notif.message), r(notif.icon_url), r(notif.image_url), r(notif.footer),
        *(r(f.name) for f in ordered), *(r(f.value_template) for f in ordered),
    )
    title_raw, desc_raw, icon_url, image_url, footer_raw = textes[:5]
    names = textes[5:5 + len(ordered)]
    values = textes[5 + len(ordered):]

    title = _clip(title_raw, _LIM_TITLE)
    description = _clip(desc_raw, _LIM_DESC)

    embed = discord.Embed(
        title=title,
        description=description,
        color=notif.color,
    )
    # Budget total de l'embed (6000). On decompte au fur et a mesure et on
    # s'arrete d'ajouter des champs si on approche la limite.
    used = len(title) + len(description)
    # Miniature et grande image : {var:...} et placeholders acceptes
    # (ex. une affiche de film/serie envoyee via l'API).
    if icon := _url_image(icon_url, "la petite image", notif.slug):
        embed.set_thumbnail(url=icon)
    if image := _url_image(image_url, "la grande image", notif.slug):
        embed.set_image(url=image)

    # Footer = footer texte + (optionnel) date absolue.
    footer_parts: list[str] = []
    if notif.footer:
        footer_parts.append(footer_raw)
    if notif.show_timestamp:
        footer_parts.append(_format_fr_datetime(dt.datetime.now()))
    if footer_parts:
        # Le pied compte aussi dans les 6000 caracteres : titre + message + pied
        # au maximum depasseraient, et Discord refuserait le message.
        footer_text = _clip(" \u00b7 ".join(footer_parts), min(_LIM_FOOTER, _LIM_TOTAL - used))
        embed.set_footer(text=footer_text)
        used += len(footer_text)

    # Fields custom : max 25 champs et budget total de 6000 caracteres.
    for fld, name_raw, value_raw in zip(ordered, names, values):
        name = _clip(name_raw, _LIM_FNAME) or "\u200b"
        value = _clip(value_raw, _LIM_FVALUE) or "\u200b"
        if used + len(name) + len(value) > _LIM_TOTAL:
            break
        used += len(name) + len(value)
        embed.add_field(name=name, value=value, inline=fld.inline)

    return embed


# ----------------------------------------------------------------------
# Appels a Discord : nouvel essai et raison lisible
# ----------------------------------------------------------------------
class SalonIndisponible(Exception):
    """Salon supprime, interdit, ou Discord qui ne repond pas (texte pour l'historique)."""


# discord.py reessaie seul les erreurs 500, 502 et 504, mais ni la 503 ni une
# connexion impossible : ces envois etaient perdus. Total sous les 10 s que Home
# Assistant attend avant d'abandonner.
_ATTENTES_ESSAI = (1.0, 3.0)

_RAISONS = {
    10003: "Salon introuvable (supprimé ?)",
    50001: "Le bot n'a pas accès à ce salon",
    50013: "Il manque une permission au bot dans ce salon",
    50035: "Message refusé par Discord",
    160005: "Ce fil est verrouillé",
}


# Ce qui arrive quand Discord ou Internet ne repond pas : une ligne suffit dans le journal.
PANNES = (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError, OSError)


def raison_discord(exc: BaseException) -> str:
    """Erreur Discord en une ligne lisible, avec le texte d'origine a la suite."""
    if isinstance(exc, SalonIndisponible):
        return str(exc)
    if isinstance(exc, discord.HTTPException):
        texte = _RAISONS.get(exc.code)
        if texte is None and exc.status >= 500:
            texte = f"Discord ne répond pas ({exc.status})"
        return (f"{texte} · {exc}" if texte else str(exc))[:300]
    if isinstance(exc, (aiohttp.ClientError, asyncio.TimeoutError, OSError)):
        return f"Discord injoignable ({type(exc).__name__})"
    return f"{type(exc).__name__} : {exc}"[:300]


async def avec_essais(appel: Callable[[], Awaitable]):
    """Execute un appel Discord ; 2 nouveaux essais si Discord est indisponible.

    Seulement quand le message n'est pas arrive (503, connexion impossible) : une
    reponse perdue en route pourrait, elle, creer un doublon.
    """
    for attente in (*_ATTENTES_ESSAI, None):
        try:
            return await appel()
        except discord.DiscordServerError as exc:
            if exc.status != 503 or attente is None:
                raise
        except aiohttp.ClientConnectorError:
            if attente is None:
                raise
        await asyncio.sleep(attente)


async def _resolve_channel(channel_id: str) -> discord.abc.Messageable:
    """Le salon (cache, sinon lu chez Discord). Leve SalonIndisponible avec la raison."""
    try:
        cid = int(channel_id)
    except (TypeError, ValueError):
        raise SalonIndisponible(f"Identifiant de salon invalide : {str(channel_id)[:40]!r}") from None
    channel = bot.get_channel(cid)
    if channel is not None:
        return channel  # type: ignore[return-value]
    try:
        return await avec_essais(lambda: bot.fetch_channel(cid))  # type: ignore[return-value]
    except discord.NotFound as exc:
        raise SalonIndisponible(f"Salon {cid} introuvable (supprimé ?)") from exc
    except (discord.HTTPException, aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
        raise SalonIndisponible(f"Salon {cid} : {raison_discord(exc)}") from exc
    except (AttributeError, RuntimeError, discord.DiscordException) as exc:
        # Bot pas encore connecte : discord.py n'a pas de session HTTP.
        raise SalonIndisponible("Le bot Discord n'est pas connecté") from exc


async def send_notification(
    slug: str, variables: dict | None = None, source: str | None = None
) -> discord.Message | None:
    """Envoie la notification identifiee par `slug` dans son channel Discord.

    `variables` : valeurs dynamiques optionnelles (API) pour les {var:nom}.
    `source`    : origine de l'envoi (ex. "home_assistant", "api", "manuel").
    """
    repo = NotificationRepository()
    notif = await repo.get_by_slug(slug)
    if notif is None:
        logger.warning("Notification inconnue : %s", slug)
        return None
    return await send_notification_object(notif, variables, source=source)


# Nom du post / fil ou vont les tests quand la notification n'en a pas.
TEST_POST_NAME = "Tests BotPanel"


# Un verrou par (salon, nom du fil) : deux envois au meme moment vers un nouveau
# groupe creaient chacun leur fil.
_verrous_fils: dict[tuple[str, str], asyncio.Lock] = {}


def _verrou_fil(salon_id: int, nom: str) -> asyncio.Lock:
    return _verrous_fils.setdefault((str(salon_id), nom), asyncio.Lock())


async def _thread_by_id(stored_id: str | None, *, neuf: bool = False) -> discord.Thread | None:
    """Fil / post enregistre (desarchive au besoin), ou None s'il n'existe plus.

    Les fils actifs sont deja en memoire (discord.py les suit) : on ne demande a
    Discord que ceux qui n'y sont pas, ou si `neuf`.
    """
    if not stored_id:
        return None
    existing = None if neuf else bot.get_channel(int(stored_id))
    if existing is None:
        try:
            existing = await avec_essais(lambda: bot.fetch_channel(int(stored_id)))
        except discord.NotFound:
            return None
        except discord.HTTPException as exc:
            logger.warning("Fil %s illisible : %s", stored_id, exc)
            return None
    if not isinstance(existing, discord.Thread):
        return None
    if existing.archived:
        await existing.edit(archived=False)
    return existing


async def _find_thread(
    parent: discord.TextChannel | discord.ForumChannel, name: str, *, neuf: bool = False
) -> discord.Thread | None:
    """Le fil / post de ce groupe : celui qu'on a enregistre, sinon un du meme nom."""
    from app.db.repositories.threads import ThreadRepository

    repo = ThreadRepository()
    thread = await _thread_by_id(await repo.get_thread_id(name, str(parent.id)), neuf=neuf)
    if thread is None:
        thread = await _thread_by_name(parent, name, neuf=neuf)
        if thread is not None:
            await repo.upsert(name, str(parent.id), str(thread.id))
    return thread


# Fils et posts ranges (archives) relus au plus, les plus recents d'abord : 3 appels a
# Discord. La liste de l'editeur (/api/discord/forum-posts) montre les memes.
FILS_RANGES_MAX = 300


async def _thread_by_name(
    parent: discord.TextChannel | discord.ForumChannel, name: str, *, neuf: bool = False
) -> discord.Thread | None:
    """Fil / post deja present avec ce nom, actif OU archive (cree a la main, ou
    oublie) : on le reprend au lieu d'en creer un doublon."""
    for t in ([] if neuf else parent.threads):   # neuf : le cache vient de se tromper
        if t.name == name:
            if t.archived:
                await t.edit(archived=False)
            return t
    try:
        async for t in parent.archived_threads(limit=FILS_RANGES_MAX):
            if t.name == name:
                await t.edit(archived=False)
                return t
    except discord.HTTPException as exc:  # permission manquante : on n'insiste pas
        logger.debug("Fils archives illisibles dans #%s : %s", parent.id, exc)
    return None


async def _send_to_thread(
    channel: discord.TextChannel, group_name: str, envoi: dict
) -> tuple[discord.Message, str]:
    """Envoie dans le fil de ce groupe (retrouve ou cree). Renvoie (message, detail)."""
    from app.db.repositories.threads import ThreadRepository

    for neuf in (False, True):
        async with _verrou_fil(channel.id, group_name):
            thread = await _find_thread(channel, group_name, neuf=neuf)
            if thread is None:
                thread = await avec_essais(lambda: channel.create_thread(
                    name=group_name[:100],
                    auto_archive_duration=10080,
                    type=discord.ChannelType.public_thread,
                ))
                await ThreadRepository().upsert(group_name, str(channel.id), str(thread.id))
                logger.info("Thread '%s' cree (id=%s) dans #%s", group_name, thread.id, channel.id)
        try:
            return await avec_essais(lambda: thread.send(**envoi)), f"thread:{group_name}"
        except discord.NotFound:   # fil supprime a l'instant, encore en memoire
            if neuf:
                raise
    raise AssertionError("inatteignable")


def _mention(notif: Notification, channel) -> str | None:
    """Texte au-dessus de l'embed. Une notification « importante » sans mention choisie
    mentionne le proprietaire du serveur : ca sonne meme si le salon est en sourdine."""
    if notif.mention:
        return notif.mention
    if notif.importance != "important":
        return None
    proprietaire = getattr(getattr(channel, "guild", None), "owner_id", None)
    if not proprietaire:
        logger.warning("Notification '%s' importante : proprietaire du serveur inconnu, "
                       "personne n'est mentionne.", notif.slug)
        return None
    return f"<@{proprietaire}>"


def _message_classique(embed: discord.Embed, boutons: tuple, mention: str | None) -> dict:
    return {"content": mention, "embed": embed, "view": vue_classique(*boutons)}


async def _message(notif: Notification, embed: discord.Embed, boutons: tuple, mention: str | None,
                   variables: dict | None) -> dict:
    """Ce qu'on donne a Discord : un encadre et ses boutons, ou un message enrichi."""
    if notif.blocks is None:
        return _message_classique(embed, boutons, mention)
    vue = await mise_en_page.construire(
        notif, embed, *boutons, mention=mention,
        resoudre=lambda texte: _resolve_template(texte, variables),
        image_valide=lambda url, quoi: _url_image(url, quoi, notif.slug),
    )
    return {"view": vue, "allowed_mentions": mise_en_page.mentions_permises(mention)}


def _forum_tags(forum: discord.ForumChannel) -> list:
    """Un forum peut exiger une etiquette : on met alors la premiere disponible
    (sinon Discord refuse la creation du post)."""
    if forum.flags.require_tag and forum.available_tags:
        return [forum.available_tags[0]]
    return []


async def _send_to_forum(
    forum: discord.ForumChannel, group_name: str, envoi: dict
) -> tuple[discord.Message, str]:
    """Envoie dans un post forum existant ou en cree un nouveau.

    Retourne (message, detail_log).
    - Post existant (DB, actif ou archive) : envoi comme reponse dans le post.
    - Nouveau post : le premier embed est le message d'ouverture du post.
    Une erreur d'ENVOI ne cree jamais un second post (avant : un echec passager
    de Discord faisait creer un doublon), sauf si le post vient d'etre supprime.
    """
    from app.db.repositories.threads import ThreadRepository

    for neuf in (False, True):
        async with _verrou_fil(forum.id, group_name):
            thread = await _find_thread(forum, group_name, neuf=neuf)
            if thread is None:
                kwargs = dict(envoi)
                tags = _forum_tags(forum)
                if tags:
                    kwargs["applied_tags"] = tags
                result = await avec_essais(lambda: forum.create_thread(
                    name=group_name[:100], auto_archive_duration=10080, **kwargs,
                ))
                await ThreadRepository().upsert(group_name, str(forum.id), str(result.thread.id))
                logger.info("Post forum '%s' cree (id=%s) dans #%s", group_name, result.thread.id, forum.id)
                return result.message, f"forum_new:{group_name}"
        try:
            return await avec_essais(lambda: thread.send(**envoi)), f"forum:{group_name}"
        except discord.NotFound:
            if neuf:
                raise
    raise AssertionError("inatteignable")


async def _poster(channel, envoi: dict, mode: str, groupe: str) -> tuple[discord.Message, str | None]:
    """Envoie au bon endroit : post du forum, fil, ou directement dans le salon.
    Renvoie (message, detail pour l'historique)."""
    if isinstance(channel, discord.ForumChannel):       # un forum n'accepte que des posts
        return await _send_to_forum(channel, groupe, envoi)
    if mode == "thread" and isinstance(channel, discord.TextChannel):
        return await _send_to_thread(channel, groupe, envoi)
    if not hasattr(channel, "send"):
        raise SalonIndisponible("Ce salon n'accepte pas de message (catégorie ou vocal)")
    return await avec_essais(lambda: channel.send(**envoi)), None


async def send_notification_object(
    notif: Notification,
    variables: dict | None = None,
    source: str | None = None,
    *,
    use_groups: bool = False,
) -> discord.Message | None:
    """Envoie une notification selon son thread_mode.

    - none   : envoi direct dans le channel
    - thread : envoi dans un fil du channel texte (cree/recupere par group_name)
    - forum  : envoi dans un post du channel forum (cree/recupere par group_name)
    Les tests et previews (notif.id == 0) ignorent thread/forum et vont dans le channel,
    sauf si `use_groups` (message rapide MCP, qui vise vraiment un fil / post).

    `variables` : valeurs dynamiques optionnelles (API) pour les {var:nom}.
    """
    channel_id = notif.channel_id or str(settings.discord_default_channel_id)
    log_repo = LogRepository()
    # Des blocs qu'un encadré classique sait montrer partent en classique : vrais champs.
    notif = mise_en_page.en_classique(notif) or notif
    # Origine de l'envoi (pour l'historique) : fournie par l'appelant, sinon
    # "test" pour un apercu (id=0), "manuel" pour un envoi normal.
    src = source or ("test" if not notif.id else "manuel")

    pour_de_vrai = bool(notif.id or use_groups)
    use_mode = notif.thread_mode if pour_de_vrai and notif.group_name else "none"

    try:
        # Le salon et les textes (qui interrogent Home Assistant) en meme temps.
        channel, embed, boutons = await asyncio.gather(
            _resolve_channel(channel_id),
            build_embed(notif, variables),
            build_notification_buttons(notif, variables),
        )
        mention = _mention(notif, channel)
        # Nom du fil ou du post. Forum sans nom de post : les tests vont dans le post
        # « Tests BotPanel », un envoi reel dans un post au nom du titre.
        groupe = (notif.group_name if use_mode != "none"
                  else (embed.title or notif.slug)[:100] if pour_de_vrai else "") or TEST_POST_NAME
        # Arrive sans son ni alerte sur le telephone.
        discret = {"silent": True} if notif.importance == "discret" else {}

        envoi = await _message(notif, embed, boutons, mention, variables)
        try:
            message, log_detail = await _poster(channel, {**envoi, **discret}, use_mode, groupe)
        except discord.HTTPException as exc:
            # Mise en page refusee : une alerte doit arriver quand meme, en classique.
            # Pas pour un essai, qui sert justement a voir ce qui ne va pas.
            if notif.blocks is None or exc.status != 400 or src == "test":
                raise
            raison = raison_discord(exc)
            logger.error("Notification '%s' : mise en page enrichie refusée, envoyée en classique : %s",
                         notif.slug, raison)
            envoi = _message_classique(embed, boutons, mention)
            message, _ = await _poster(channel, {**envoi, **discret}, use_mode, groupe)
            log_detail = f"envoyée en classique, mise en page refusée : {raison}"[:300]
        if log_detail is None and not pour_de_vrai:
            log_detail = "ephemere (test)"

    except Exception as exc:  # noqa: BLE001 — tout echec d'envoi laisse une trace dans l'historique
        raison = raison_discord(exc)
        attendue = isinstance(exc, (SalonIndisponible, *PANNES))
        logger.error("Echec envoi notification %s : %s", notif.slug, raison,
                     exc_info=None if attendue else exc)
        await log_repo.add(
            kind="send",
            notification_id=notif.id or None,
            notification_slug=notif.slug,
            channel_id=channel_id,
            success=False,
            detail=raison[:300],
            source=src,
        )
        return None

    logger.info("Notification '%s' envoyee [mode=%s] (msg=%s)", notif.slug, use_mode, message.id)
    # Le message est parti : un souci de base ne doit pas faire croire a un echec
    # (l'appelant renverrait la notification).
    try:
        # Garde les {var:...} pour les boutons (resolues au clic) et pour le Snooze
        # (le re-envoi reprend les memes valeurs au lieu de cases vides).
        # Pas pour un essai : cliquer dans l'essai n'agit pas sur le vrai dernier envoi.
        if variables and src != "test" and (notif.snooze_button or any(b.action != "link" for b in notif.buttons)):
            await store_message_vars(str(message.id), variables)
        await log_repo.add(
            kind="send",
            notification_id=notif.id or None,
            notification_slug=notif.slug,
            channel_id=channel_id,
            message_id=str(message.id),
            success=True,
            detail=log_detail,
            source=src,
            valeurs=variables,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Notification '%s' envoyee, mais pas notee dans l'historique", notif.slug)
    return message
