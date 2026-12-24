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
    cles as cles_routes,
    dashboard as dashboard_routes,
    discord as discord_routes,
    ha_hook,
    ha_proxy,
    integration as integration_routes,
    logs,
    monitoring,
    notifications,
    setup as setup_routes,
    settings as settings_routes,
    slash_commands,
    web,
)
from app import cles_api
from app import kit as K
from app import passerelle as P
from app import refus
from app.config import settings

logger = logging.getLogger(__name__)


# Chemins toujours accessibles, meme en mode configuration (sinon on ne pourrait
# pas afficher /setup, servir le CSS, ni verifier l'etat du service).
_SETUP_ALLOWED_PREFIXES = ("/setup", "/api/setup", "/static", "/health")

# Chemins ouverts SANS personne connectee : fichiers statiques et /health. Les
# adresses communes (/sante, /statut, manifeste, icones, /commun/, /api/commun/,
# /api/mcp et son guichet) passent par le kit, qui se protege lui-meme
# (app/kit.py, `pour_le_kit`). Les chemins machine (/api/notify, /api/integration/*)
# demandent une cle par appareil (app/cles_api.py).
_PUBLIC_PREFIXES = ("/static/", "/health")


def _est_public(path: str) -> bool:
    return path.startswith(_PUBLIC_PREFIXES)


async def _setup_guard(request, call_next):
    """En mode configuration, redirige les pages web vers l'assistant /setup.

    IMPORTANT : ne bloque JAMAIS les routes /api/... utilisees par des machines
    (Home Assistant, Proxmox). Seule la navigation web (GET HTML) est redirigee.
    """
    if not settings.is_configured:
        path = request.url.path
        if not any(path.startswith(p) for p in _SETUP_ALLOWED_PREFIXES) and not K.pour_le_kit(path):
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


async def _garde_machine(request, call_next, path: str):
    """Chemins machine : une cle par appareil, avec le droit du chemin, 120 appels/min."""
    presentee = cles_api.lire_cle(request.headers)
    cle = await cles_api.verifier(presentee) if presentee else None
    if cle is None or cle.revoquee:
        if cle is not None:
            raison, qui = "Clé révoquée", cle.nom
        elif presentee:
            raison, qui = f"Clé inconnue ({cles_api.debut(presentee)}…)", ""
        else:
            raison, qui = "Aucune clé présentée", ""
        logger.warning("Appel refusé sur %s : %s", path[:200], raison)
        await refus.noter(kind="refus", slug=refus.slug_du_chemin(path), raison=raison, chemin=path, qui=qui)
        return JSONResponse({"detail": "Clé API manquante, fausse ou révoquée."}, status_code=401)
    methode = request.method
    if cles_api.depasse_limite(cle.id):
        await cles_api.noter_appel(cle.id, methode, path, 429)
        await refus.noter(kind="refus", slug=refus.slug_du_chemin(path), chemin=path, qui=cle.nom,
                          raison=f"Plus de {cles_api.LIMITE_PAR_MINUTE} appels par minute")
        return JSONResponse(
            {"detail": f"Trop d'appels pour la clé « {cle.nom} » : {cles_api.LIMITE_PAR_MINUTE} par minute "
                       "au plus. Réessaie dans une minute."},
            status_code=429, headers={"Retry-After": "60"},
        )
    droit = cles_api.droit_pour(path)
    if not cle.a_le_droit(droit):
        await cles_api.noter_appel(cle.id, methode, path, 403)
        await refus.noter(kind="refus", slug=refus.slug_du_chemin(path), chemin=path, qui=cle.nom,
                          raison=f"Droit « {droit} » manquant" if droit else "Il faut tous les droits")
        quoi = f"le droit « {droit} »" if droit else "tous les droits"
        return JSONResponse(
            {"detail": f"La clé « {cle.nom} » n'a pas {quoi} (BotPanel → Paramètres → Intégrations "
                       "→ Appareils connectés)."},
            status_code=403,
        )
    request.state.cle_api = cle
    response = await call_next(request)
    await cles_api.noter_appel(cle.id, methode, path, response.status_code)
    return response


async def _auth_guard(request, call_next):
    """Controle d'acces derriere la passerelle Authentik.

    - Machines : /api/notify et /api/integration/* demandent une cle par appareil
      (app/cles_api.py), jamais une personne. Verifie TOUJOURS.
    - Adresses communes (kit de la Passerelle) : le kit se protege lui-meme.
    - Personnes : identite lue SEULEMENT via passerelle_auth (X-Passerelle-Cle
      verifiee : cle de site.json, sinon PASSERELLE_CLE), compte retrouve par
      e-mail (cree s'il manque), role admin requis.
    """
    K.retenir_boucle()
    path = request.url.path
    if cles_api.chemin_machine(path):
        return await _garde_machine(request, call_next, path)

    if _est_public(path) or K.pour_le_kit(path):
        return await call_next(request)

    u = P.utilisateur(request)
    if u is None:
        return _refus(request, 401, "Connexion requise",
                      "BotPanel s'ouvre par la passerelle de super-nono.cc, qui te connecte.")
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
    app.include_router(dashboard_routes.router, prefix="/api/dashboard", tags=["dashboard"])
    app.include_router(ha_hook.router, prefix="/api", tags=["ha-hook"])
    app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])
    app.include_router(slash_commands.router, prefix="/api/commands", tags=["commands"])
    app.include_router(monitoring.router, prefix="/api/monitoring", tags=["monitoring"])
    app.include_router(ha_proxy.router, prefix="/api/ha", tags=["ha"])
    app.include_router(settings_routes.router, prefix="/api/settings", tags=["settings"])
    app.include_router(integration_routes.router, prefix="/api/integration", tags=["integration"])
    app.include_router(cles_routes.router, prefix="/api/cles", tags=["cles"])
    app.include_router(discord_routes.router, prefix="/api/discord", tags=["discord"])
    app.include_router(logs.router, prefix="/api/logs", tags=["logs"])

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

    @app.on_event("startup")
    async def _retenir_boucle() -> None:
        K.retenir_boucle()

    # --- Kit de la Passerelle : monte EN DERNIER, a la racine (il prend le reste).
    K.monter(app)
    return app


app = create_app()
