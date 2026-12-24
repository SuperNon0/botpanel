"""Les appels de machines qui n'aboutissent pas, notés dans l'historique.

Avant, un appel refusé (clé fausse, droit manquant, trop d'appels) ou qui visait
une notification inexistante ne laissait qu'un message dans le journal du serveur :
impossible à voir depuis le panel. Ici, il a sa ligne dans l'historique.

Deux gardes contre l'inondation (un script oublié qui appelle toutes les minutes,
ou quelqu'un qui essaie des clés au hasard) :
- le même appel, avec le même début de clé, tient sur UNE ligne par heure
  (« × 12, dernier à 14:05 ») ;
- au plus 30 lignes nouvelles par heure, le reste n'est que compté dans le journal.

Jamais la clé, au plus ses 6 premiers caractères (règle de `cles_api.py`).
"""
from __future__ import annotations

import datetime as dt
import logging
import re
import time
from collections import deque
from dataclasses import dataclass

logger = logging.getLogger(__name__)

FENETRE = 3600           # secondes : durée de vie d'une ligne regroupée
LIGNES_PAR_FENETRE = 30

_SLUG_RE = re.compile(r"^[a-z0-9_]{1,64}$")


@dataclass
class _Groupe:
    depuis: float
    log_id: int
    fois: int


_groupes: dict[tuple, _Groupe] = {}
_nouvelles: deque[float] = deque()


def oublier() -> None:
    """Repart de zéro (tests)."""
    _groupes.clear()
    _nouvelles.clear()


def slug_du_chemin(path: str) -> str | None:
    """`/api/integration/proxmox/<slug>` → le slug visé (s'il ressemble à un slug)."""
    debut = "/api/integration/proxmox/"
    if not path.startswith(debut):
        return None
    slug = path[len(debut):]
    return slug if _SLUG_RE.match(slug) else None


def _propre(texte: str, n: int) -> str:
    """Une ligne courte, sans caractère de contrôle (le texte vient de l'extérieur)."""
    return "".join(c if c.isprintable() else " " for c in str(texte))[:n]


async def noter(*, kind: str, slug: str | None, raison: str, chemin: str, qui: str = "",
                source: str = "api", notification_id: int | None = None) -> None:
    """Note un appel qui n'a pas abouti. Ne lève jamais d'erreur."""
    from app.db.repositories import LogRepository

    chemin = _propre(chemin, 120)
    slug = _propre(slug, 64) if slug else None
    detail = f"{raison} · {chemin}"
    cle = (kind, slug, detail, qui)
    maintenant = time.monotonic()
    try:
        repo = LogRepository()
        groupe = _groupes.get(cle)
        if groupe is not None and maintenant - groupe.depuis < FENETRE:
            groupe.fois += 1
            heure = dt.datetime.now().strftime("%H:%M")
            await repo.set_detail(groupe.log_id, f"{detail} · × {groupe.fois}, dernier à {heure}")
            return

        while _nouvelles and maintenant - _nouvelles[0] >= FENETRE:
            _nouvelles.popleft()
        if len(_nouvelles) >= LIGNES_PAR_FENETRE:
            return
        for vieux in [k for k, g in _groupes.items() if maintenant - g.depuis >= FENETRE]:
            del _groupes[vieux]
        _nouvelles.append(maintenant)
        log_id = await repo.add(
            kind=kind, notification_id=notification_id, notification_slug=slug,
            user_name=_propre(qui, 60) or None, detail=detail, source=source, success=False,
        )
        _groupes[cle] = _Groupe(depuis=maintenant, log_id=log_id, fois=1)
    except Exception:  # noqa: BLE001 — l'historique ne doit jamais casser la réponse
        logger.exception("Appel refusé impossible à noter dans l'historique")
