"""Application FastAPI : API REST + serveur du site web."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import (
    auth as auth_routes,
    backup as backup_routes,
    dashboard as dashboard_routes,
    discord as discord_routes,
    ha_hook,
    ha_proxy,
    integration as integration_routes,
    logs,
    mcp_server,
    monitoring,
    notifications,
    setup as setup_routes,
    settings as settings_routes,
    slash_commands,
    system as system_routes,
    web,
)
from app import passerelle as P
from app.config import settings

logger = logging.getLogger(__name__)


# Chemins toujours accessibles, meme en mode configuration (sinon on ne pourrait
# pas afficher /setup, servir le CSS, ni verifier l'etat du service).
_SETUP_ALLOWED_PREFIXES = ("/setup", "/api/setup", "/static", "/health", "/api/system",
                           "/manifest.webmanifest", "/apple-touch-icon", "/icones/", "/favicon")

# Chemins ouverts SANS personne connectee (a declarer dans le hub, sauf les
# fichiers de l'ecran d'accueil que le hub ouvre deja sur tous les sites).
# Aucune lecture d'identite ni action d'admin dessus : chacun se protege lui-meme.
#   - fichiers statiques, sante, manifeste, icones, service worker ;
#   - /api/notify : declenche une notification (hub, autres sites, HA, Proxmox) ;
#   - guichet OAuth du MCP (fiches, inscription, jeton) : le kit verifie tout ;
#   - /api/mcp : verifie le jeton OAuth ou SERVICE_JETONS dans la route.
_PUBLIC_PREFIXES = (
    "/static/", "/health", "/favicon", "/manifest.webmanifest", "/apple-touch-icon",
    "/icones/", "/sw.js",
    "/api/notify",
    "/.well-known/oauth-protected-resource", "/.well-known/oauth-authorization-server",
    "/api/mcp/oauth/inscription", "/api/mcp/oauth/jeton",
)
_PUBLIC_EXACT = ("/api/mcp", "/api/mcp/")
# Page « Autoriser Claude ? » : derriere Authentik (jamais publique), mais ouverte a
# toute personne connectee : le kit applique PASSERELLE_MCP_POUR lui-meme.
_PERSONNE_SEULE = ("/api/mcp/oauth/autoriser",)


def _est_public(path: str) -> bool:
    if path in _PUBLIC_EXACT or path.startswith(_PUBLIC_PREFIXES):
        return True
    # Ancienne adresse du MCP (/mcp, cle API) : la route decide (MCP_ANCIENNE_ADRESSE).
    return path == "/mcp" or path.startswith("/mcp/")


async def _setup_guard(request, call_next):
    """En mode configuration, redirige les pages web vers l'assistant /setup.

    IMPORTANT : ne bloque JAMAIS les routes /api/... utilisees par des machines
    (Home Assistant, Proxmox). Seule la navigation web (GET HTML) est redirigee.
    """
    if not settings.is_configured:
        path = request.url.path
        if not any(path.startswith(p) for p in _SETUP_ALLOWED_PREFIXES):
            accept = request.headers.get("accept", "")
            if request.method == "GET" and "text/html" in accept:
                return RedirectResponse("/setup")
    return await call_next(request)


def _refus(request, statut: int, titre: str, texte: str, email: str | None = None):
    """401/403 : page assortie au design pour un navigateur, JSON pour le reste."""
    accept = request.headers.get("accept", "")
    if request.method == "GET" and "text/html" in accept:
        # Import differe pour eviter un cycle a l'import du module.
        from app.api.routes.web import templates
        return templates.TemplateResponse(
            "acces.html",
            {"request": request, "titre": titre, "texte": texte, "email": email,
             "deconnexion": P.LIEN_DECONNEXION},
            status_code=statut,
        )
    return JSONResponse({"detail": texte}, status_code=statut)


async def _auth_guard(request, call_next):
    """Controle d'acces derriere la passerelle Authentik.

    - Personnes : identite lue SEULEMENT via passerelle_auth (X-Passerelle-Cle
      verifiee), compte retrouve par e-mail (cree s'il manque), role admin requis.
    - Machines : /api/integration/* (cle X-API-Key de BotPanel ou jeton
      SERVICE_JETONS), /api/notify et le MCP (chemins publics, voir plus haut).
    """
    path = request.url.path
    # Endpoints machine de l'integration Home Assistant : cle API (X-API-Key) ou
    # jeton SERVICE_JETONS, jamais une personne. Verifie TOUJOURS.
    if path.startswith("/api/integration"):
        from app.integration import verify_api_key, touch_last_seen
        if await verify_api_key(request) or P.machine(request):
            await touch_last_seen()
            return await call_next(request)
        return JSONResponse({"detail": "Cle API invalide ou absente."}, status_code=401)

    if _est_public(path):
        return await call_next(request)

    u = P.utilisateur(request)
    if u is None:
        return _refus(request, 401, "Connexion requise",
                      "BotPanel s'ouvre par la passerelle de super-nono.cc, qui te connecte.")
    if path.startswith(_PERSONNE_SEULE):
        return await call_next(request)
    compte = await P.assurer_compte(u)
    request.state.compte = compte
    if not compte.actif:
        return _refus(request, 403, "Compte suspendu",
                      "Ton compte est suspendu dans BotPanel.", u.email)
    if not compte.admin:
        return _refus(request, 403, "Réservé aux administrateurs",
                      "BotPanel est réservé au groupe « authentik Admins ».", u.email)
    return await call_next(request)


def create_app() -> FastAPI:
    """Instancie l'application FastAPI."""
    app = FastAPI(
        title="BotPanel",
        description="Bot Discord x Home Assistant — pilote depuis botpanel.super-nono.cc",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    # Middlewares (le dernier ajoute s'execute en premier) :
    # connexion (passerelle Authentik), puis redirection vers l'assistant de config.
    app.add_middleware(BaseHTTPMiddleware, dispatch=_auth_guard)
    app.add_middleware(BaseHTTPMiddleware, dispatch=_setup_guard)

    # --- API ---
    app.include_router(auth_routes.router, prefix="/api/auth", tags=["auth"])
    app.include_router(setup_routes.router, prefix="/api/setup", tags=["setup"])
    app.include_router(backup_routes.router, prefix="/api/backup", tags=["backup"])
    app.include_router(dashboard_routes.router, prefix="/api/dashboard", tags=["dashboard"])
    app.include_router(ha_hook.router, prefix="/api", tags=["ha-hook"])
    app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])
    app.include_router(slash_commands.router, prefix="/api/commands", tags=["commands"])
    app.include_router(monitoring.router, prefix="/api/monitoring", tags=["monitoring"])
    app.include_router(ha_proxy.router, prefix="/api/ha", tags=["ha"])
    app.include_router(settings_routes.router, prefix="/api/settings", tags=["settings"])
    app.include_router(integration_routes.router, prefix="/api/integration", tags=["integration"])
    app.include_router(P.router, tags=["mcp"])
    app.include_router(mcp_server.router, tags=["mcp"])
    app.include_router(discord_routes.router, prefix="/api/discord", tags=["discord"])
    app.include_router(logs.router, prefix="/api/logs", tags=["logs"])
    app.include_router(system_routes.router, prefix="/api/system", tags=["system"])

    # --- Site web (Jinja templates) ---
    app.include_router(web.router, tags=["web"])

    # --- Assets statiques ---
    static_dir = Path(__file__).resolve().parent.parent / "web" / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def _root() -> RedirectResponse:
        if not settings.is_configured:
            return RedirectResponse("/setup")
        return RedirectResponse("/dashboard")

    @app.get("/health", include_in_schema=False)
    async def _health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
