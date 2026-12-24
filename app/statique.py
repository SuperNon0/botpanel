"""Fichiers statiques de BotPanel : adresses versionnees et compression.

- `adresse("js/api.js")` → `/static/js/api.js?v=<empreinte du contenu>` : le
  navigateur garde le fichier un an et ne redemande que ce qui a change. Plus de
  numero de version a augmenter a la main dans les gabarits.
- `Compression` : gzip pour les pages, l'API et les textes (la liste des
  notifications est 25 fois plus petite, celle des entites Home Assistant 13 fois).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from starlette.middleware.gzip import GZipMiddleware
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

DOSSIER = Path(__file__).resolve().parent / "web" / "static"

_UN_AN = "public, max-age=31536000, immutable"
# (date, taille) du fichier → empreinte : relu seulement quand le fichier change.
_empreintes: dict[str, tuple[tuple[int, int], str]] = {}


def empreinte(nom: str) -> str:
    """Empreinte courte du fichier `nom` (chemin sous /static), "" s'il manque."""
    try:
        chemin = DOSSIER / nom
        etat = chemin.stat()
        cle = (etat.st_mtime_ns, etat.st_size)
        connue = _empreintes.get(nom)
        if connue and connue[0] == cle:
            return connue[1]
        valeur = hashlib.sha256(chemin.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""
    _empreintes[nom] = (cle, valeur)
    return valeur


def adresse(nom: str) -> str:
    """Adresse a mettre dans les gabarits (fonction Jinja `statique`)."""
    v = empreinte(nom)
    return f"/static/{nom}?v={v}" if v else f"/static/{nom}"


class FichiersStatiques(StaticFiles):
    """StaticFiles, avec le cache du navigateur regle selon l'adresse demandee."""

    async def get_response(self, path: str, scope: Scope):
        reponse = await super().get_response(path, scope)
        demandee = scope.get("query_string", b"").decode("latin-1")
        # Cache long seulement si l'empreinte demandee est bien celle du fichier : une
        # page d'avant une mise a jour ne doit pas garder un an le nouveau fichier.
        a_jour = demandee.startswith("v=") and demandee[2:] == empreinte(path)
        reponse.headers["Cache-Control"] = _UN_AN if a_jour else "no-cache"
        return reponse


class Compression:
    """gzip, sauf pour le connecteur Claude (reponses en flux) et les images."""

    _SANS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2")

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=1000, compresslevel=5)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        chemin = scope.get("path", "")
        if scope["type"] != "http" or chemin.startswith("/api/mcp") or chemin.endswith(self._SANS):
            await self.app(scope, receive, send)
            return
        await self.gzip(scope, receive, send)
