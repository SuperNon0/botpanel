"""BotPanel derrière la passerelle Authentik de super-nono.cc.

Adaptateur FastAPI du kit `app/passerelle_auth.py` (copié tel quel depuis
SuperNon0/site, passerelle/hub/hub/static/kit/ : ne pas le modifier).

- Personnes : `utilisateur(request)` lit X-Authentik-* SEULEMENT si
  X-Passerelle-Cle vaut PASSERELLE_CLE (sinon None). Pas de mot de passe, pas
  de page de connexion, pas de Cloudflare Access dans BotPanel.
- Comptes : un compte par e-mail (table `comptes`), créé ou mis à jour à chaque
  visite. Rôle tiré des groupes Authentik (« authentik Admins » → admin).
- Machines : `machine(request)` = nom du jeton SERVICE_JETONS présenté.
- MCP : guichet OAuth du site (docs/mcp-oauth.md du dépôt SuperNon0/site),
  routes publiées par `router` ci-dessous ; `acces_mcp(request)` pour /api/mcp.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app import passerelle_auth as pa
from app.config import settings
from app.db.database import get_connection

# Compteur « Déconnecter Claude » : à côté de la base (dossier data/, sauvegardé),
# sauf si PASSERELLE_MCP_FICHIER le place ailleurs.
os.environ.setdefault("PASSERELLE_MCP_FICHIER", str(Path(settings.database_path).parent / "mcp-oauth.json"))

LIEN_DECONNEXION = pa.LIEN_DECONNEXION
LIEN_MON_COMPTE = "https://auth.super-nono.cc/if/user/"

ROLE_ADMIN = "admin"
ROLE_MEMBRE = "membre"


# ----------------------------------------------------------------- identité
def utilisateur(request: Request) -> Optional[pa.Utilisateur]:
    """La personne connectée par Authentik (clé de la passerelle vérifiée), ou None."""
    if not hasattr(request.state, "passerelle_u"):
        request.state.passerelle_u = pa.lire_utilisateur(request.headers)
    return request.state.passerelle_u


def machine(request: Request) -> Optional[str]:
    """Le nom de la machine dont le jeton SERVICE_JETONS est valide, ou None."""
    if not hasattr(request.state, "passerelle_m"):
        request.state.passerelle_m = pa.lire_machine(request.headers, request.query_params)
    return request.state.passerelle_m


# ----------------------------------------------------------------- comptes
@dataclass
class Compte:
    id: int
    email: str
    nom: str
    role: str
    actif: bool

    @property
    def admin(self) -> bool:
        return self.role == ROLE_ADMIN


def _role_de(u: pa.Utilisateur) -> str:
    return ROLE_ADMIN if u.admin else ROLE_MEMBRE


async def assurer_compte(u: pa.Utilisateur) -> Compte:
    """Retrouve le compte par e-mail (minuscules) ou le crée (modèle exemple_comptes.py)."""
    email = u.email.strip().lower()
    async with get_connection() as db:
        await db.execute(
            "INSERT INTO comptes (email, nom, role) VALUES (?, ?, ?) "
            "ON CONFLICT(email) DO UPDATE SET nom = excluded.nom, role = excluded.role, "
            "vu_le = datetime('now')",
            (email, u.nom or "", _role_de(u)),
        )
        await db.commit()
        cur = await db.execute("SELECT id, email, nom, role, actif FROM comptes WHERE email = ?", (email,))
        r = await cur.fetchone()
    return Compte(id=r["id"], email=r["email"], nom=r["nom"], role=r["role"], actif=bool(r["actif"]))


async def lister_comptes() -> list[dict]:
    async with get_connection() as db:
        cur = await db.execute(
            "SELECT id, email, nom, role, actif, cree_le, vu_le FROM comptes ORDER BY vu_le DESC"
        )
        return [dict(r) for r in await cur.fetchall()]


async def regler_actif(compte_id: int, actif: bool) -> bool:
    async with get_connection() as db:
        cur = await db.execute("UPDATE comptes SET actif = ? WHERE id = ?", (1 if actif else 0, compte_id))
        await db.commit()
        return cur.rowcount > 0


def _compte_actif(email: str) -> bool:
    """Règle du MCP, vérifiée à chaque appel : le compte n'est pas suspendu dans BotPanel.

    Appelée par le kit en code synchrone : lecture SQLite directe (très courte).
    Un compte inconnu (jamais venu sur le site) est accepté : le guichet a déjà
    vérifié qu'il pouvait brancher Claude (PASSERELLE_MCP_POUR).
    """
    try:
        with sqlite3.connect(settings.database_path, timeout=5) as db:
            r = db.execute("SELECT actif FROM comptes WHERE email = ?", (email.strip().lower(),)).fetchone()
    except sqlite3.Error:
        return True
    return r is None or bool(r[0])


pa.regle_mcp = _compte_actif


# Claude se présente par l'adresse de sa fiche (CIMD) :
# client_id=https://claude.ai/oauth/mcp-oauth-client-metadata. Le kit lit cette
# fiche avec urllib, dont le nom par défaut (« Python-urllib/3.x ») est refusé
# par claude.ai (403) : la fiche est alors introuvable et l'autorisation répond
# « Application inconnue ». On donne un nom au lecteur, sans toucher au kit ni à
# ses protections (https:443, pas d'IP privée, pas de redirection, 5 s, 20 Ko).
class _LecteurFicheNomme(pa._SansRedirection):
    NOM = "BotPanel-MCP/1.0 (+https://botpanel.super-nono.cc)"

    def https_request(self, req):
        req.add_header("User-Agent", self.NOM)
        return req


pa._SansRedirection = _LecteurFicheNomme


# Filet de sécurité : si la fiche de Claude ne peut pas être lue depuis le
# serveur (claude.ai filtre certains clients, DNS local, pas de sortie Internet…),
# on prend sa copie connue. Elle ne sert QUE pour cette adresse exacte, et son
# seul retour possible est https://claude.ai/api/mcp/auth_callback : un code
# d'autorisation ne peut donc partir que vers claude.ai, comme avec la fiche lue.
FICHE_CLAUDE = "https://claude.ai/oauth/mcp-oauth-client-metadata"
_FICHE_CLAUDE_CONNUE = {
    "client_id": FICHE_CLAUDE,
    "client_name": "Claude",
    "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
    "token_endpoint_auth_method": "none",
}
_lire_fiche_kit = pa.lire_fiche_cimd


def _lire_fiche(adresse: str) -> dict | None:
    fiche = _lire_fiche_kit(adresse)
    if fiche is None and adresse == FICHE_CLAUDE:
        return dict(_FICHE_CLAUDE_CONNUE)
    return fiche


pa.lire_fiche_cimd = _lire_fiche


# ----------------------------------------------------------------- MCP : guichet OAuth
def _reponse(r: pa.Reponse) -> Response:
    return Response(content=r.corps, status_code=r.statut, headers=r.entetes)


def _base(request: Request) -> str:
    return pa.base_site(request.headers)


def _preflight() -> Response:
    return Response(status_code=204, headers=pa.CORS)


async def acces_mcp(request: Request) -> pa.Utilisateur | str | Response:
    """Pour /api/mcp : la personne (jeton OAuth du guichet) ou la machine (SERVICE_JETONS).

    Renvoie la réponse 401 (avec WWW-Authenticate, qui fait apparaître
    « Se connecter » dans Claude) si rien n'est valable.
    """
    autorisation = request.headers.get("authorization", "")
    u = pa.verifier_jeton_mcp(_base(request), autorisation)
    if u is not None:
        request.state.passerelle_u = u
        return u
    m = machine(request)
    if m is not None:
        return m
    return _reponse(pa.refus_mcp(_base(request), "authorization" in request.headers))


router = APIRouter()
NOM_MCP = "BotPanel"


@router.api_route("/.well-known/oauth-protected-resource", methods=["GET", "OPTIONS"], include_in_schema=False)
@router.api_route("/.well-known/oauth-protected-resource/{suite:path}", methods=["GET", "OPTIONS"], include_in_schema=False)
async def mcp_fiche_ressource(request: Request, suite: str = "") -> Response:
    if request.method == "OPTIONS":
        return _preflight()
    return _reponse(pa.fiche_ressource(_base(request), NOM_MCP))


@router.api_route("/.well-known/oauth-authorization-server", methods=["GET", "OPTIONS"], include_in_schema=False)
async def mcp_fiche_serveur(request: Request) -> Response:
    if request.method == "OPTIONS":
        return _preflight()
    return _reponse(pa.fiche_serveur(_base(request)))


@router.api_route("/api/mcp/oauth/inscription", methods=["POST", "OPTIONS"], include_in_schema=False)
async def mcp_inscription(request: Request) -> Response:
    if request.method == "OPTIONS":
        return _preflight()
    try:
        demande = await request.json()
    except Exception:  # noqa: BLE001
        demande = None
    return _reponse(pa.inscrire(_base(request), demande))


@router.api_route("/api/mcp/oauth/autoriser", methods=["GET", "POST"], include_in_schema=False)
async def mcp_autoriser(request: Request) -> Response:
    # Derrière Authentik : la personne arrive connectée (jamais un chemin public).
    u = utilisateur(request)
    base = _base(request)
    if request.method == "POST":
        form = dict(await request.form())
        return _reponse(await asyncio.to_thread(pa.autoriser_post, base, form, u))
    params = dict(request.query_params)
    return _reponse(await asyncio.to_thread(pa.autoriser_get, base, params, u))


@router.api_route("/api/mcp/oauth/jeton", methods=["POST", "OPTIONS"], include_in_schema=False)
async def mcp_jeton(request: Request) -> Response:
    if request.method == "OPTIONS":
        return _preflight()
    type_corps = request.headers.get("content-type", "")
    if "application/json" in type_corps:
        try:
            form = await request.json()
        except Exception:  # noqa: BLE001
            form = {}
    else:
        form = dict(await request.form())
    if not isinstance(form, dict):
        form = {}
    return _reponse(await asyncio.to_thread(pa.jeton, _base(request), form, request.headers.get("authorization", "")))


@router.post("/api/mcp/oauth/deconnecter", include_in_schema=False)
async def mcp_deconnecter(request: Request) -> Response:
    """Bouton « Déconnecter Claude » : tous les connecteurs devront refaire « Se connecter »."""
    u = utilisateur(request)
    if u is None or not u.admin:
        return JSONResponse({"erreur": "Réservé aux administrateurs."}, status_code=403)
    return JSONResponse({"ok": True, "generation": await asyncio.to_thread(pa.tout_deconnecter)})


# ----------------------------------------------------------------- MCP : diagnostic


def _diagnostic_fiche(adresse: str) -> dict:
    """Lit la fiche CIMD comme le kit, mais dit POURQUOI ça échoue (Réglages → Claude)."""
    etapes: list[str] = []
    u = urlsplit(adresse)
    hote = u.hostname or ""
    try:
        ips = sorted({i[4][0] for i in pa.socket.getaddrinfo(hote, 443, proto=pa.socket.IPPROTO_TCP)})
        etapes.append(f"DNS {hote} → {', '.join(ips)}")
    except OSError as e:
        return {"ok": False, "etapes": etapes, "erreur": f"DNS : {hote} introuvable depuis le serveur ({e})."}
    if pa._adresse_privee(hote):
        return {"ok": False, "etapes": etapes,
                "erreur": f"{hote} pointe vers une adresse privée : le kit refuse de la lire (DNS local qui réécrit ?)."}
    debut = time.monotonic()
    try:
        ouvreur = urllib.request.build_opener(pa._SansRedirection, urllib.request.ProxyHandler({}))
        req = urllib.request.Request(adresse, headers={"Accept": "application/json"})
        with ouvreur.open(req, timeout=5) as r:
            statut, brut = r.status, r.read(20 * 1024 + 1)
    except urllib.error.HTTPError as e:
        return {"ok": False, "etapes": etapes, "erreur": f"claude.ai répond HTTP {e.code} (refus ou redirection)."}
    except (OSError, urllib.error.URLError) as e:
        return {"ok": False, "etapes": etapes,
                "erreur": f"Connexion HTTPS impossible vers {hote} ({getattr(e, 'reason', e)}). Le serveur peut-il sortir sur Internet ?"}
    etapes.append(f"HTTPS {statut} en {int((time.monotonic() - debut) * 1000)} ms, {len(brut)} octets")
    try:
        fiche = json.loads(brut)
    except ValueError:
        return {"ok": False, "etapes": etapes, "erreur": "La réponse n'est pas du JSON."}
    pa._fiches_cimd.pop(adresse, None)  # oublie un ancien échec gardé en cache
    ok = isinstance(fiche, dict) and fiche.get("client_id") == adresse
    return {"ok": ok, "etapes": etapes, "client": fiche.get("client_name") if isinstance(fiche, dict) else None,
            "erreur": None if ok else "Fiche lue mais invalide (client_id différent)."}


@router.get("/api/mcp/oauth/diagnostic", include_in_schema=False)
async def mcp_diagnostic(request: Request) -> Response:
    """Réglages → Claude → « Tester » : BotPanel arrive-t-il à lire la fiche de Claude ?"""
    u = utilisateur(request)
    if u is None or not u.admin:
        return JSONResponse({"erreur": "Réservé aux administrateurs."}, status_code=403)
    return JSONResponse(await asyncio.to_thread(_diagnostic_fiche, FICHE_CLAUDE))
