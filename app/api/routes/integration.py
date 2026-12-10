"""API machine : Home Assistant, Proxmox, la Passerelle.

Toutes ces routes demandent une cle par appareil (`Authorization: Bearer bp_…`
ou `X-API-Key`), verifiee en amont par le garde (`app/api/server.py`) avec le
droit du chemin (`app/cles_api.py`). Elles ne dependent JAMAIS du login humain.

- GET  /api/integration/ping                    -> identite + version + la cle utilisee (toute cle)
- GET  /api/integration/notifications           -> liste des notifs (droit notifications)
- POST /api/integration/notifications           -> cree une notif (droit notifications, la Passerelle)
- GET  /api/integration/monitoring              -> blocs de monitoring (droit monitoring)
- POST /api/integration/monitoring/{id}/refresh -> met a jour un bloc tout de suite (droit monitoring)
- GET  /api/integration/state                   -> capteurs (droit integration)
- POST /api/integration/trigger                 -> declenche une notif (droit integration)
- POST /api/integration/proxmox/{slug}          -> webhook Proxmox / PBS (droit integration)
"""
from __future__ import annotations

import json
import logging
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app.db.models import NotificationIn
from app.db.repositories import LogRepository, MonitoringRepository, NotificationRepository, SettingsRepository

logger = logging.getLogger(__name__)
router = APIRouter()

VERSION = "2.0.0"
GROUPE_PASSERELLE = "Passerelle"
SALON_PASSERELLE = "passerelle_salon_defaut"

_COLOR_ERROR = 0xE85C47    # rouge — override auto sur erreur
_COLOR_WARNING = 0xE87C47  # orange — override auto sur avertissement


class TriggerIn(BaseModel):
    id: int | None = None
    slug: str | None = None


@router.get("/ping")
async def ping(request: Request) -> dict:
    """Identite du serveur et de la cle utilisee (sert a valider l'URL + la cle cote Home Assistant)."""
    cle = getattr(request.state, "cle_api", None)
    return {
        "name": "BotPanel", "version": VERSION, "ok": True,
        "cle": {"nom": cle.nom, "droits": cle.droits} if cle else None,
    }


def _detail_validation(exc: ValidationError) -> str:
    """Erreurs pydantic en une phrase lisible (le hub montre `detail` tel quel)."""
    morceaux = []
    for e in exc.errors():
        ou = ".".join(str(x) for x in e.get("loc", ()) if x != "__root__")
        msg = str(e.get("msg", "")).removeprefix("Value error, ")
        morceaux.append(f"{ou} : {msg}" if ou else msg)
    return " ; ".join(morceaux)[:500] or "Donnees invalides."


@router.post("/notifications")
async def create_from_machine(request: Request):
    """Cree une notification envoyee par la Passerelle (« Creer dans BotPanel »).

    Corps : slug, title, message, buttons (comme l'editeur), channel_id (facultatif :
    sinon le salon par defaut de la Passerelle, Parametres -> Integrations).
    Slug deja la : rien n'est touche (Noe a pu la retoucher), 200 {"ok", "existe"}.
    Sinon : creee dans le groupe « Passerelle », 201 {"ok", "id"}.
    """
    try:
        corps = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(422, "Corps JSON illisible.")
    if not isinstance(corps, dict):
        raise HTTPException(422, "Le corps doit etre un objet JSON.")
    salon = str(corps.get("channel_id") or "").strip() or str(await SettingsRepository().get(SALON_PASSERELLE, "") or "")
    donnees = {
        "slug": corps.get("slug"), "title": corps.get("title"), "message": corps.get("message"),
        "buttons": corps.get("buttons") or [], "channel_id": salon or "0",
        "list_group": GROUPE_PASSERELLE,
    }
    try:
        notif = NotificationIn(**donnees)
    except ValidationError as exc:
        raise HTTPException(422, _detail_validation(exc))
    repo = NotificationRepository()
    deja = await repo.get_by_slug(notif.slug)
    if deja is not None:
        return {"ok": True, "existe": True, "id": deja.id}
    if not salon:
        raise HTTPException(422, "Choisis le salon par défaut dans BotPanel → Paramètres → Intégrations.")
    cree = await repo.create(notif)
    cle = getattr(request.state, "cle_api", None)
    try:
        await LogRepository().add(
            kind="create", notification_id=cree.id, notification_slug=cree.slug, channel_id=cree.channel_id,
            detail=f"Creee par {cle.nom if cle else 'une machine'}", source="passerelle",
        )
    except Exception:  # noqa: BLE001 — le journal ne doit pas faire echouer la creation
        logger.exception("Journal de la creation de %s impossible", cree.slug)
    return JSONResponse({"ok": True, "id": cree.id}, status_code=201)


@router.get("/monitoring")
async def list_monitoring_for_machines() -> list[dict]:
    """Blocs de monitoring (id, nom, actif) pour une machine (droit monitoring)."""
    blocs = await MonitoringRepository().list_all()
    return [{"id": b.id, "name": b.name, "enabled": b.enabled, "group": b.list_group or ""} for b in blocs]


@router.post("/monitoring/{block_id}/refresh")
async def refresh_monitoring_from_machine(block_id: int) -> dict:
    """Met a jour tout de suite le message Discord d'un bloc (droit monitoring)."""
    from app.api.routes.monitoring import refresh_block
    return await refresh_block(block_id)


@router.get("/notifications")
async def list_for_integration() -> list[dict]:
    """Liste compacte des notifications (pour construire boutons + autocompletion)."""
    notifs = await NotificationRepository().list_all()
    return [
        {"id": n.id, "slug": n.slug, "title": n.title, "group": n.list_group or ""}
        for n in notifs
    ]


@router.get("/state")
async def integration_state() -> dict:
    """Etat expose a Home Assistant (capteurs lecture seule)."""
    # Import differe : evite de charger discord si le bot n'est pas necessaire.
    try:
        from app.bot.client import bot
        bot_online = bool(bot.is_ready())
    except Exception:  # noqa: BLE001
        bot_online = False

    log_repo = LogRepository()
    today = await log_repo.stats_today()
    total = await log_repo.count_sends_total()
    last = await log_repo.last_send()
    notif_count = await NotificationRepository().count_all()

    return {
        "bot_online": bot_online,
        "sent_today": today["sent_ok"],
        "sent_total": total,
        "notif_count": notif_count,
        "last_alert": last,  # {slug, created_at, source} ou None
    }


@router.post("/trigger")
async def trigger(payload: TriggerIn) -> dict:
    """Declenche une notification par `id` ou `slug` (origine = home_assistant)."""
    from app.bot.notifications import send_notification

    slug = payload.slug
    if slug is None and payload.id is not None:
        notif = await NotificationRepository().get_by_id(payload.id)
        if notif is None:
            raise HTTPException(404, "Notification introuvable")
        slug = notif.slug
    if not slug:
        raise HTTPException(422, "Fournis un id ou un slug de notification.")

    msg = await send_notification(slug, source="home_assistant")
    if msg is None:
        raise HTTPException(500, "Echec d'envoi (voir logs)")
    return {"status": "sent", "slug": slug, "message_id": str(msg.id)}


# ----------------------------------------------------------------------
# Webhook Proxmox / PBS -> notification BotPanel
# ----------------------------------------------------------------------
def parse_proxmox(raw: str, content_type: str = "") -> dict:
    """Extrait des variables exploitables d'un webhook Proxmox / PBS.

    Deux formats acceptes :
      - JSON : {"severity","title","message"} (ou severite/titre)
      - Texte (recommande, robuste) : 3 lignes = severite / titre / message.
    Renvoie toujours au minimum {severite, titre, message, statut}. Les autres
    champs (vmid, nom, duree, taille, datastore) sont extraits « best-effort ».
    """
    raw = (raw or "").strip()
    severite = titre = message = ""

    # On decide du format par le CONTENU, pas par le Content-Type : Proxmox
    # pre-remplit souvent "application/json" meme quand le corps est le texte
    # 3 lignes recommande. On ne tente le JSON que si le corps ressemble a du JSON.
    looks_json = raw.startswith("{") or raw.startswith("[")
    parsed = False
    if looks_json:
        try:
            j = json.loads(raw)
            severite = str(j.get("severity") or j.get("severite") or "").strip()
            titre = str(j.get("title") or j.get("titre") or "").strip()
            message = str(j.get("message") or j.get("text") or "").strip()
            parsed = True
        except Exception:  # noqa: BLE001
            parsed = False
    if not parsed:
        lines = raw.split("\n")
        severite = lines[0].strip() if lines else ""
        titre = lines[1].strip() if len(lines) > 1 else ""
        message = "\n".join(lines[2:]).strip() if len(lines) > 2 else ""

    # Gravite : d'abord le champ severity, complete par des mots-cles du titre
    # (Proxmox met "backup successful" / "backup failed" dans le titre).
    sev = severite.lower()
    tl = titre.lower()
    is_error = sev in ("error", "err", "critical", "alert") or "fail" in tl
    is_warn = (not is_error) and (sev in ("warning", "warn") or "warn" in tl)
    statut = "❌ Erreur" if is_error else ("⚠️ Avertissement" if is_warn else "✅ OK")

    def _first(*patterns: str) -> str:
        """Renvoie la 1re capture non vide en essayant les motifs dans l'ordre."""
        for pat in patterns:
            m = re.search(pat, message, re.IGNORECASE)
            if m and m.group(1).strip():
                return m.group(1).strip()
        return ""

    # Motifs calés sur un vrai backup vzdump PVE (+ repli generique).
    vmid = _first(
        r"Backup of VM\s+([0-9]{2,})",
        r"backup-id[ =]+([0-9]{2,})",
        r"\bVM\s+([0-9]{2,})\b",
        r"\b([0-9]{2,})\s+\S+\s+(?:ok|err|failed|error|warn)\b",  # ligne du tableau Details
        r"\b(?:vmid|ct|guest)[\s:=#]*([0-9]{2,})",
    )
    nom = _first(
        r"(?:CT|VM)\s+Name:\s*([^\n]+)",          # ligne de log fiable (« CT Name: Cine »)
        r"\b(?:hostname|guest[\s-]*name)[\s:=]+([^\n,;]+)",
    )
    duree = _first(
        # Accepte les formats humains multi-unites (« 1m 6s », « 2h 3m 4s ») ET
        # les valeurs simples (« 33s », « 00:01:06 »). L'ancien motif s'arretait
        # au 1er espace et coupait « 1m 6s » en « 1m ».
        r"(?:Total running time|running time|duration|dur[ée]e|total time)[ \t:=]+"
        r"((?:\d+(?:[.,]\d+)?\s*[hmsjd]\s*)+|[0-9][0-9:\.,]*)",
        r"Finished Backup of VM[^\n(]*\(([0-9:]+)\)",   # « (00:00:33) »
    )
    taille = _first(
        r"Total size[ \t:=]+([0-9][0-9\.,]*\s?[KMGT]i?B)",
        r"([0-9][0-9\.,]*\s?[KMGT]i?B)",
    )
    datastore = _first(
        r"\bDatastore:\s*([^\n]+)",                # notif PBS (« Datastore: local-store »)
        r"--storage\s+(\S+)",                      # commande vzdump (« --storage pbs-local »)
        r"\b(?:datastore|storage)[\s:=]+([^\s,;'\"]+)",
    )
    # Champs specifiques aux jobs PBS de sync — vides pour un backup PVE.
    job_id = _first(r"\bJob ID:\s*([^\n]+)")
    remote = _first(r"\bRemote:\s*([^\n]+)")
    remote_store = _first(r"\bRemote Store:\s*([^\n]+)")

    data = {
        "severite": severite,
        "titre": titre,
        "message": message,
        "statut": statut,
        "vmid": vmid,
        "nom": nom,
        "duree": duree,
        "taille": taille,
        "datastore": datastore,
        "job_id": job_id,
        "remote": remote,
        "remote_store": remote_store,
    }
    data["_is_error"] = is_error
    data["_is_warn"] = is_warn
    return data


# Une ligne du tableau « Details » d'un backup vzdump :
#   VMID  Name    Status  Time       Size         Filename
#   108   Cine    ok      33s        1.021 GiB    ct/108/2026-...
#   100   debian  ok      1m 24s     2.673 GiB    ct/100/2026-...   <- duree avec espace !
# On ne DEVINE PLUS le format de la duree (il variait : « 33s », « 1m 24s »,
# « 00:01:24 »...). On ancre la ligne sur sa STRUCTURE : un numero de VM au debut,
# une TAILLE + un nom de fichier a la fin ; la duree est tout ce qu'il y a entre
# le statut et la taille (capture non gourmande). Robuste quel que soit le format.
_SIZE_COL = r"(?:[0-9][0-9.,]*\s*[KMGTP]i?B|0\s*B|-)"
_VM_ROW_RE = re.compile(
    r"^[ \t]*(\d{2,})[ \t]+(\S+)[ \t]+(\w+)[ \t]+(.+?)[ \t]+("
    + _SIZE_COL
    + r")[ \t]+\S+[ \t]*$",
    re.MULTILINE,
)


def proxmox_vm_rows(message: str) -> list[dict]:
    """Extrait une entree par VM depuis le tableau « Details » (multi-VM).

    Renvoie [] si aucun tableau (ex. PBS sync) -> l'appelant retombe sur l'envoi
    unique classique.
    """
    rows: list[dict] = []
    for m in _VM_ROW_RE.finditer(message or ""):
        vmid, nom, status, duree, taille = m.groups()
        st = status.lower()
        rows.append(
            {
                "vmid": vmid,
                "nom": nom,
                "duree": duree.strip(),
                "taille": taille.strip(),
                "_ok": st in ("ok", "done", "success", "successful"),
            }
        )
    return rows


def proxmox_resume(rows: list[dict]) -> str:
    """Construit un tableau recap compact : une ligne courte par VM.

    Ex. « ✅ 108 · Cine · 33s · 1.021 GiB ». Vide s'il n'y a pas de tableau
    (ex. PBS sync). Reste tres court meme avec beaucoup de VMs.
    """
    lines = []
    for r in rows:
        emoji = "✅" if r["_ok"] else "❌"
        parts = [r["vmid"], r.get("nom", ""), r.get("duree", ""), r.get("taille", "")]
        parts = [p for p in parts if p]
        lines.append(f"{emoji} " + " · ".join(parts))
    return "\n".join(lines)


@router.post("/proxmox/{slug}")
async def proxmox_webhook(slug: str, request: Request) -> dict:
    """Recoit un webhook Proxmox/PBS et declenche la notification `slug`.

    Le corps (texte ou JSON) est parse en variables {var:...} injectees dans le
    template de la notification. La couleur passe en rouge/orange auto selon la
    gravite. Origine dans l'historique : « proxmox ».
    """
    from app.bot.notifications import send_notification_object

    raw = (await request.body()).decode("utf-8", "replace")
    data = parse_proxmox(raw, request.headers.get("content-type", ""))

    notif = await NotificationRepository().get_by_slug(slug)
    if notif is None:
        raise HTTPException(404, f"Notification '{slug}' introuvable")

    # Tableau recap compact : une ligne courte par VM (multi-VM).
    rows = proxmox_vm_rows(data["message"])
    resume = proxmox_resume(rows)
    any_vm_error = any(not r["_ok"] for r in rows)
    is_error = data["_is_error"] or any_vm_error
    is_warn = data["_is_warn"] and not is_error

    # Override couleur selon la gravite (sans toucher la config sauvegardee).
    target = notif
    if is_error:
        target = notif.model_copy(update={"color": _COLOR_ERROR})
    elif is_warn:
        target = notif.model_copy(update={"color": _COLOR_WARNING})

    variables = {k: v for k, v in data.items() if not k.startswith("_")}
    variables["resume"] = resume  # {var:resume} = tableau recap de toutes les VMs
    msg = await send_notification_object(target, variables=variables, source="proxmox")
    if msg is None:
        raise HTTPException(500, "Echec d'envoi (voir logs)")
    return {"status": "sent", "slug": slug, "message_id": str(msg.id)}
