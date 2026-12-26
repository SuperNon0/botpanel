"""Configuration de notification à copier-coller (format « botpanel-notification/1 »).

Le format est celui de l'outil MCP `create_notification` (couleur en hex,
`destination` + `thread_name`, champs `{name, value, inline}`, boutons avec
`ha_data` en objet), plus `channel` : le NOM du salon, pour qu'un autre site ou un
assistant puisse écrire une configuration sans connaître les ids Discord.

- `lire_config(texte, salons)` : lit un texte collé (JSON nu, bloc ```json```,
  texte autour) et renvoie une notification prête à remplir l'éditeur + les
  avertissements. Rien n'est enregistré : l'éditeur montre le résultat et la
  personne enregistre elle-même.
- `exporter_config(notif, noms)` : l'inverse, pour « Copier la configuration ».
- `MODELE` : le texte à donner à un autre site pour qu'il écrive ce format.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Optional

from pydantic import ValidationError

from app.db.models import (
    Block, FormOption, FormQuestion, Notification, NotificationButton, NotificationField, choix_du_snooze,
)

FORMAT = "botpanel-notification/1"

_MODES = {"channel": "none", "none": "none", "direct": "none", "salon": "none",
          "thread": "thread", "fil": "thread", "forum": "forum"}
_STYLES = {"primary", "secondary", "success", "danger"}
_IMPORTANCES = {"discret": "discret", "silent": "discret", "low": "discret", "normal": "normal", "": "normal",
                "important": "important", "high": "important", "urgent": "important"}


class ConfigInvalide(ValueError):
    """Le texte collé ne contient pas de configuration lisible."""


# ----------------------------------------------------------------------
#  Lecture du texte collé
# ----------------------------------------------------------------------
def extraire_json(texte: str) -> dict:
    """Trouve l'objet JSON dans un texte collé (bloc de code, phrase autour...)."""
    t = (texte or "").strip()
    if not t:
        raise ConfigInvalide("Rien à coller.")
    bloc = re.search(r"```(?:json|JSON)?\s*(.*?)```", t, re.S)
    if bloc:
        t = bloc.group(1).strip()
    debut, fin = t.find("{"), t.rfind("}")
    if debut < 0 or fin <= debut:
        raise ConfigInvalide("Aucun objet JSON trouvé (il doit commencer par { et finir par }).")
    brut = t[debut:fin + 1]
    try:
        data = json.loads(brut)
    except json.JSONDecodeError as exc:
        # Guillemets typographiques collés depuis un traitement de texte.
        propre = brut.replace("\u201c", '"').replace("\u201d", '"')
        propre = re.sub(r",\s*([}\]])", r"\1", propre)  # virgule finale
        try:
            data = json.loads(propre)
        except json.JSONDecodeError:
            raise ConfigInvalide(f"JSON illisible (ligne {exc.lineno}, colonne {exc.colno}).") from None
    if isinstance(data, dict) and isinstance(data.get("notification"), dict):
        data = data["notification"]
    if not isinstance(data, dict):
        raise ConfigInvalide("La configuration doit être un objet JSON.")
    return data


def _normaliser(nom: str) -> str:
    s = unicodedata.normalize("NFKD", str(nom or "")).lower()
    return "".join(c for c in s if c.isalnum())


def trouver_salon(nom: str, salons: list[dict]) -> Optional[dict]:
    """Salon dont le nom correspond (sans #, emoji, accents ni casse)."""
    cle = _normaliser(nom)
    if not cle:
        return None
    exacts = [s for s in salons if _normaliser(s.get("name", "")) == cle]
    if len(exacts) == 1:
        return exacts[0]
    proches = [s for s in salons if cle in _normaliser(s.get("name", ""))]
    return proches[0] if len(proches) == 1 else None


def nom_du_post(titre: str, slug: str) -> str:
    """Post de forum sans nom : le titre, ou le slug si le titre se remplit à l'envoi."""
    return (titre if titre and "{" not in titre else slug)[:100]


def slug_depuis(texte: str) -> str:
    s = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:64] or "notification"


def _texte(v: Any) -> str:
    return "" if v is None else str(v)


def _couleur(v: Any, avert: list[str]) -> int:
    if v is None or v == "":
        return 0xE8C547
    if isinstance(v, bool):
        return 0xE8C547
    if isinstance(v, int):
        return v & 0xFFFFFF
    s = str(v).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        return int(s, 16) & 0xFFFFFF
    except ValueError:
        avert.append(f"Couleur « {v} » illisible : couleur par défaut.")
        return 0xE8C547


def questions_et_menu(b: dict) -> dict:
    """Le formulaire d'un bouton et sa place dans le menu « … » (configuration et outils Claude)."""
    return {
        "form": b.get("form") or [],
        "menu": bool(b.get("menu") or b.get("menu_group")),
        "menu_group": b.get("menu_group") or None,
        "description": b.get("description") or None,
    }


def _ecrire_option(o: FormOption) -> dict | str:
    d = o.model_dump(exclude_defaults=True)
    if o.value == o.label:
        del d["value"]
    return d if len(d) > 1 else o.label


def ecrire_questions(questions: list[FormQuestion]) -> list[dict]:
    """L'inverse : sans ce qui se devine (type par défaut, valeur identique au libellé)."""
    return [{**q.model_dump(exclude_defaults=True, exclude={"options"}),
             **({"options": [_ecrire_option(o) for o in q.options]} if q.options else {})} for q in questions]


def _bouton(b: dict, i: int, avert: list[str]) -> Optional[dict]:
    if not isinstance(b, dict):
        avert.append(f"Bouton {i + 1} ignoré (ce n'est pas un objet).")
        return None
    data = b.get("ha_data")
    data_json = b.get("ha_data_json")
    if isinstance(data, (dict, list)):
        data_json = json.dumps(data, ensure_ascii=False)
    elif isinstance(data, str) and data.strip():
        data_json = data
    style = b.get("style") or "primary"
    action = b.get("action") or ("link" if b.get("url") and not b.get("ha_service") else "ha")
    brut = {
        "label": _texte(b.get("label") or b.get("text")).strip(),
        "style": style if style in _STYLES else "primary",
        "emoji": b.get("emoji") or None,
        "action": action,
        "url": b.get("url") or None,
        "ha_service": b.get("ha_service") or b.get("service") or None,
        "ha_entity_id": b.get("ha_entity_id") or b.get("entity_id") or None,
        "ha_data_json": data_json or None,
        "confirm": b.get("confirm") is True,
        "position": i,
        **questions_et_menu(b),
    }
    try:
        return NotificationButton(**brut).model_dump(exclude={"id"})
    except ValidationError as exc:
        raison = exc.errors()[0].get("msg", "incomplet").replace("Value error, ", "")
        avert.append(f"Bouton « {brut['label'] or i + 1} » ignoré : {raison}.")
        return None


def _champ(f: dict, i: int, avert: list[str]) -> Optional[dict]:
    if not isinstance(f, dict):
        avert.append(f"Champ {i + 1} ignoré (ce n'est pas un objet).")
        return None
    valeur = f.get("value", f.get("value_template", ""))
    try:
        return NotificationField(
            name=_texte(f.get("name"))[:256], value_template=_texte(valeur)[:1024],
            inline=f.get("inline") is not False, position=i,
        ).model_dump(exclude={"id"})
    except ValidationError:
        avert.append(f"Champ {i + 1} ignoré.")
        return None


def lire_blocs(brut: Any, libelles: list[str], avert: list[str]) -> Optional[list[dict]]:
    """Les blocs d'un message enrichi ; None (message classique) s'il n'y en a pas.

    `button` (bouton a cote d'un texte) = le texte du bouton, ou son numero (0 = le premier).
    """
    if not brut:
        return None
    if not isinstance(brut, list):
        avert.append("« blocks » doit être une liste : ignoré.")
        return None
    blocs = []
    for i, b in enumerate(brut):
        b = {"type": b} if isinstance(b, str) else b
        if not isinstance(b, dict):
            avert.append(f"Bloc {i + 1} ignoré (ce n'est pas un objet).")
            continue
        b = {**b}
        bouton = b.get("button")
        if isinstance(bouton, str):
            b["button"] = libelles.index(bouton) if bouton in libelles else None
            if b["button"] is None:
                avert.append(f"Bloc {i + 1} : aucun bouton « {bouton} ».")
        if isinstance(b.get("urls"), str):
            b["urls"] = [b["urls"]]
        try:
            blocs.append(Block(**{k: v for k, v in b.items() if v is not None}).model_dump(exclude_defaults=True))
        except ValidationError as exc:
            e = exc.errors()[0]
            avert.append(f"Bloc {i + 1} ignoré ({'.'.join(map(str, e['loc']))} : {e['msg']}).")
    return blocs or None


def enrichir_si_menu(blocs: Optional[list], menu: bool) -> Optional[list]:
    """Discord n'accepte un menu que dans un message enrichi : on y passe si besoin."""
    return [{"type": "main"}] if menu and blocs is None else blocs


def ecrire_blocs(blocs: Optional[list[Block]], libelles: list[str]) -> list[dict]:
    sortie = []
    for b in blocs or []:
        d = b.model_dump(exclude_defaults=True)
        if "button" in d:
            d["button"] = libelles[d["button"]]
        sortie.append(d)
    return sortie


def lire_config(texte: str, salons: Optional[list[dict]] = None,
                forums: Optional[list[dict]] = None, slugs_pris: Optional[set] = None) -> dict:
    """Texte collé -> {"notification": {...}, "avertissements": [...]}.

    `salons` / `forums` : listes {id, name} du serveur Discord (pour `channel`).
    `slugs_pris` : slugs déjà utilisés (un slug pris reçoit un suffixe _2, _3...).
    """
    cfg = extraire_json(texte)
    avert: list[str] = []
    salons, forums, slugs_pris = salons or [], forums or [], slugs_pris or set()

    fmt = cfg.get("format")
    if fmt and fmt != FORMAT:
        avert.append(f"Format « {fmt} » inconnu : lu comme {FORMAT}.")

    title = _texte(cfg.get("title")).strip()
    message = _texte(cfg.get("message", cfg.get("description", "")))
    if not title:
        avert.append("Pas de titre : à compléter.")
    if not message.strip():
        avert.append("Pas de message : à compléter.")

    # Slug : donné, sinon tiré du titre ; suffixe si déjà pris.
    slug = slug_depuis(cfg.get("slug") or title)
    if cfg.get("slug") and slug != str(cfg["slug"]):
        avert.append(f"Slug corrigé en « {slug} » (minuscules, chiffres, _).")
    if slug in slugs_pris:
        base, n = slug[:60], 2
        while f"{base}_{n}" in slugs_pris:
            n += 1
        avert.append(f"Le slug « {slug} » existe déjà : « {base}_{n} » proposé.")
        slug = f"{base}_{n}"

    # Destination : thread_id > destination/thread_mode ; channel_id ou nom du salon.
    dest = str(cfg.get("destination") or cfg.get("thread_mode") or "channel").strip().lower()
    mode = _MODES.get(dest)
    if mode is None:
        avert.append(f"Destination « {dest} » inconnue : envoi direct dans le salon.")
        mode = "none"
    group_name = _texte(cfg.get("thread_name") or cfg.get("group_name")).strip()[:100] or None
    channel_id = _texte(cfg.get("channel_id")).strip()
    thread_id = _texte(cfg.get("thread_id")).strip()
    nom_salon = _texte(cfg.get("channel") or cfg.get("channel_name") or cfg.get("forum")).strip()
    if thread_id:
        channel_id, mode, group_name = thread_id, "none", None
    elif not channel_id and nom_salon:
        if nom_salon.isdigit():
            channel_id = nom_salon
        else:
            liste = forums if mode == "forum" else salons
            trouve = trouver_salon(nom_salon, liste)
            if trouve is None and mode == "none":
                # Un forum nommé comme ça ? On bascule en mode forum.
                trouve = trouver_salon(nom_salon, forums)
                if trouve is not None:
                    mode = "forum"
            if trouve is not None:
                channel_id = str(trouve["id"])
            else:
                avert.append(f"Salon « {nom_salon} » introuvable sur le serveur : choisis-le dans la liste.")
    if not channel_id and not nom_salon:
        avert.append("Aucun salon indiqué : choisis-le dans la liste.")
    if mode == "forum" and not group_name:
        group_name = nom_du_post(title, slug)
    if mode == "thread" and not group_name:
        avert.append("Nom du fil manquant : à compléter.")
    if mode == "none":
        group_name = None

    importance = _IMPORTANCES.get(_texte(cfg.get("importance")).strip().lower())
    if importance is None:
        avert.append(f"Importance « {cfg['importance']} » inconnue (discret, normal ou important) : normal.")
        importance = "normal"

    try:
        snooze = max(1, int(cfg.get("snooze_minutes") or 15))
    except (TypeError, ValueError):
        snooze = 15

    def _liste(cle: str) -> list:
        v = cfg.get(cle) or []
        if not isinstance(v, list):
            avert.append(f"« {cle} » doit être une liste : ignoré.")
            return []
        return v

    boutons = [x for x in (_bouton(b, i, avert) for i, b in enumerate(_liste("buttons"))) if x]
    champs = [x for x in (_champ(f, i, avert) for i, f in enumerate(_liste("fields"))) if x]
    for i, b in enumerate(boutons):
        b["position"] = i
    for i, f in enumerate(champs):
        f["position"] = i
    choix: list[str] = []
    try:
        choix = choix_du_snooze(cfg.get("snooze_choices"))
    except ValueError as exc:
        avert.append(f"Choix du Snooze ignorés : {exc}.")
    if len(boutons) > 25:
        avert.append("Plus de 25 boutons : Discord n'en affiche que 25.")

    notif = {
        "slug": slug,
        "channel_id": channel_id,
        "title": title[:256],
        "message": message[:4000],
        "color": _couleur(cfg.get("color"), avert),
        "icon_url": _texte(cfg.get("icon_url") or cfg.get("thumbnail")).strip() or None,
        "image_url": _texte(cfg.get("image_url") or cfg.get("image")).strip() or None,
        "footer": _texte(cfg.get("footer")).strip() or None,
        "show_timestamp": bool(cfg.get("show_timestamp", cfg.get("timestamp", False))),
        "delete_button": bool(cfg.get("delete_button")),
        "snooze_button": bool(cfg.get("snooze_button")),
        "snooze_minutes": snooze,
        "snooze_choices": choix,
        "group_name": group_name,
        "list_group": _texte(cfg.get("list_group")).strip()[:64] or None,
        "thread_mode": mode,
        "mention": _texte(cfg.get("mention")).strip()[:128] or None,
        "importance": importance,
        "buttons": boutons,
        "fields": champs,
        "blocks": enrichir_si_menu(lire_blocs(cfg.get("blocks"), [b["label"] for b in boutons], avert),
                                   any(b["menu"] for b in boutons)),
    }
    return {"notification": notif, "avertissements": avert}


# ----------------------------------------------------------------------
#  Export (« Copier la configuration »)
# ----------------------------------------------------------------------
def exporter_config(n: Notification, nom_salon: str = "") -> dict:
    """Notification enregistrée -> configuration lisible au même format."""
    cfg: dict[str, Any] = {"format": FORMAT, "slug": n.slug, "title": n.title, "message": n.message,
                           "color": f"#{n.color & 0xFFFFFF:06x}"}
    if nom_salon:
        cfg["channel"] = nom_salon
    cfg["channel_id"] = n.channel_id
    if n.thread_mode != "none":
        cfg["destination"] = "thread" if n.thread_mode == "thread" else "forum"
        cfg["thread_name"] = n.group_name or ""
    if n.importance != "normal":
        cfg["importance"] = n.importance
    for cle in ("mention", "footer", "icon_url", "image_url", "list_group"):
        if getattr(n, cle):
            cfg[cle] = getattr(n, cle)
    for cle in ("show_timestamp", "delete_button", "snooze_button"):
        if getattr(n, cle):
            cfg[cle] = True
    if n.snooze_button:
        cfg["snooze_minutes"] = n.snooze_minutes
        if n.snooze_choices:
            cfg["snooze_choices"] = n.snooze_choices
    if n.fields:
        cfg["fields"] = [{"name": f.name, "value": f.value_template, "inline": f.inline} for f in n.fields]
    if n.buttons:
        boutons = []
        for b in n.buttons:
            d: dict[str, Any] = {"label": b.label, "action": b.action}
            if b.action != "link":
                d["style"] = b.style
            if b.emoji:
                d["emoji"] = b.emoji
            if b.url:
                d["url"] = b.url
            if b.ha_service:
                d["ha_service"] = b.ha_service
            if b.ha_entity_id:
                d["ha_entity_id"] = b.ha_entity_id
            if b.ha_data_json:
                try:
                    d["ha_data"] = json.loads(b.ha_data_json)
                except json.JSONDecodeError:
                    d["ha_data"] = b.ha_data_json
            if b.confirm:
                d["confirm"] = True
            if b.form:
                d["form"] = ecrire_questions(b.form)
            if b.menu:
                d.update({"menu": True, **{c: getattr(b, c) for c in ("menu_group", "description") if getattr(b, c)}})
            boutons.append(d)
        cfg["buttons"] = boutons
    if n.blocks:
        cfg["blocks"] = ecrire_blocs(n.blocks, [b.label for b in n.buttons])
    return cfg


# ----------------------------------------------------------------------
#  Modèle à donner à un autre site / un assistant
# ----------------------------------------------------------------------
_EXEMPLE = {
    "format": FORMAT,
    "slug": "sauvegarde_terminee",
    "title": "Sauvegarde terminée",
    "message": "La sauvegarde de **{var:nom}** est finie en {var:duree}.",
    "color": "#3ba55d",
    "channel": "sauvegardes",
    "destination": "forum",
    "thread_name": "Sauvegardes nocturnes",
    "mention": "",
    "footer": "Mon site",
    "show_timestamp": True,
    "fields": [
        {"name": "Taille", "value": "{var:taille}", "inline": True},
        {"name": "Température NAS", "value": "{state:sensor.nas_temperature|--} °C", "inline": True},
    ],
    "delete_button": True,
    "snooze_button": False,
    "buttons": [
        {"label": "Ouvrir le site", "action": "link", "url": "https://exemple.fr/sauvegardes"},
        {"label": "Relancer", "action": "webhook", "style": "primary", "url": "https://exemple.fr/api/relancer"},
        {"label": "Éteindre le NAS", "action": "ha", "style": "danger", "confirm": True,
         "ha_service": "switch.turn_off", "ha_entity_id": "switch.nas"},
    ],
}

MODELE = (
    "Écris la configuration d'une notification Discord pour BotPanel, au format JSON "
    f"« {FORMAT} » ci-dessous. Réponds uniquement avec le JSON (un seul objet).\n\n"
    "Clés (seuls title et message sont obligatoires) :\n"
    "- slug : identifiant unique, minuscules, chiffres et _ (c'est lui qu'on appelle pour l'envoyer).\n"
    "- title (256 car. max), message (4000 car. max, markdown Discord : **gras**, *italique*, `code`).\n"
    "- color : couleur hex \"#rrggbb\" de la barre de l'embed.\n"
    "- channel : nom du salon Discord (ou channel_id si tu connais l'id).\n"
    "- destination : \"channel\" (directement dans le salon), \"thread\" (dans un fil du salon texte) "
    "ou \"forum\" (dans un post d'un salon forum) ; thread_name = nom du fil ou du post, créé s'il "
    "n'existe pas (obligatoire pour thread ; un post sans nom prend le titre).\n"
    "- importance : \"discret\" (arrive sans sonner), \"normal\" ou \"important\" (mentionne la personne : "
    "à garder pour ce qui demande d'agir tout de suite).\n"
    "- mention : \"@everyone\", \"@here\", \"<@&ID_ROLE>\" ou \"<@ID_USER>\" (facultatif).\n"
    "- footer, show_timestamp (true/false), icon_url (petite image), image_url (grande image), "
    "list_group (rangement dans BotPanel).\n"
    "- fields : liste de {name, value, inline} affichés en grille.\n"
    "- delete_button, snooze_button (true/false), snooze_minutes ; ou snooze_choices, 2 à 10 durées en minutes ou "
    "heures (\"60\", \"20:00\") parmi lesquelles la personne choisit.\n"
    "- buttons : liste de boutons {label, action, style, emoji} ; action = \"link\" (url à ouvrir), "
    "\"webhook\" (url appelée en POST au clic) ou \"ha\" (ha_service, ha_entity_id, ha_data = objet) ; "
    "style = primary, secondary, success ou danger ; confirm = true demande « Tu es sûr ? » au clic, pour une "
    "action risquée (éteindre, redémarrer, ouvrir).\n"
    "- form, dans un bouton (facultatif) : 1 à 5 questions posées au clic, {name, label, type, options, required} ; "
    "type = \"choice\" (un seul choix), \"checks\" (cases à cocher) ou \"text\" ; options = liste de textes ou de "
    "{label, value, description, default}. La réponse remplit {var:<name>} dans url, ha_entity_id et ha_data.\n"
    "- menu, dans un bouton (facultatif) : true le range dans le menu « … » au bout des boutons, 8 au plus ; "
    "menu_group = titre au-dessus, description = petite ligne dessous.\n"
    "- blocks (facultatif) : message « enrichi », liste de blocs dans l'ordre d'affichage : {\"type\": \"main\"} "
    "(titre et message), {\"type\": \"fields\"}, {\"type\": \"buttons\"}, {\"type\": \"text\", \"text\", "
    "\"image\" ou \"button\" (texte d'un bouton) affiché à droite ; avec \"name\" c'est un champ seul, valeur dessous sauf \"same_line\": true}, {\"type\": \"images\", \"urls\": [1 à 10]}, "
    "{\"type\": \"separator\"}. fold = \"Titre\" sur un bloc le replie sous ce titre (fold_hint : petite ligne, "
    "fold_open : true pour l'ouvrir d'avance) : pour un détail long. Sans blocks : message classique.\n\n"
    "Variables dans les textes :\n"
    "- {var:nom} : valeur envoyée au moment du déclenchement (POST /api/notify avec "
    "{\"id\": \"<slug>\", \"variables\": {\"nom\": \"...\"}}).\n"
    "- {state:entite|repli}, {attr:entite:attribut}, {unit:entite} : valeurs Home Assistant.\n\n"
    "Exemple :\n"
    + json.dumps(_EXEMPLE, ensure_ascii=False, indent=2)
)
