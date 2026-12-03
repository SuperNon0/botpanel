"""Routes du site web (pages HTML servies via Jinja)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates


TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "web" / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter()


# ----------------------------------------------------------------------
# PWA : manifest + service worker (servis a la racine pour un scope "/").
# ----------------------------------------------------------------------
_MANIFEST = {
    "id": "/",
    "name": "BotPanel",
    "short_name": "BotPanel",
    "description": "Bot Discord x Home Assistant — panneau d'administration",
    "lang": "fr",
    "start_url": "/dashboard",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#0b0f17",
    "theme_color": "#0b0f17",
    # Icônes dans /icones/ : le hub ouvre ces adresses sans connexion (un téléphone
    # les lit sans cookie). Ne pas les déplacer.
    "icons": [
        {"src": "/icones/icone-192.png?v=4", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icones/icone-512.png?v=4", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/icones/icone-maskable-192.png?v=4", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
        {"src": "/icones/icone-maskable-512.png?v=4", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

_ICONS_DIR = Path(__file__).resolve().parents[2] / "web" / "static" / "icons"

# Service worker : network-first, cache de repli hors-ligne. Ne met JAMAIS en
# cache les appels /api/ (donnees live / webhooks machines).
_SERVICE_WORKER = """\
const CACHE = 'botpanel-v4';  // suit la version du site (Encre & Verre 1.1, passerelle)
self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) =>
    Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/')) return; // jamais de cache pour l'API
  e.respondWith(
    fetch(req).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
      return res;
    }).catch(() => caches.match(req))
  );
});
"""


@router.get("/manifest.webmanifest", include_in_schema=False)
async def pwa_manifest():
    return JSONResponse(_MANIFEST, media_type="application/manifest+json")


@router.api_route("/apple-touch-icon.png", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route("/apple-touch-icon-precomposed.png", methods=["GET", "HEAD"], include_in_schema=False)
async def apple_touch_icon():
    # iOS cherche aussi cette adresse à la racine (icône d'écran d'accueil).
    return FileResponse(_ICONS_DIR / "apple-touch-icon.png", media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})


_ICONES = {
    "icone-192.png": "icon-192.png",
    "icone-512.png": "icon-512.png",
    "icone-maskable-192.png": "icon-maskable-192.png",
    "icone-maskable-512.png": "icon-maskable-512.png",
}


@router.api_route("/icones/{nom}", methods=["GET", "HEAD"], include_in_schema=False)
async def icone(nom: str):
    fichier = _ICONES.get(nom)
    if fichier is None:
        return Response(status_code=404)
    return FileResponse(_ICONS_DIR / fichier, media_type="image/png",
                        headers={"Cache-Control": "public, max-age=86400"})


@router.get("/sw.js", include_in_schema=False)
async def pwa_service_worker():
    return Response(
        _SERVICE_WORKER,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


@router.get("/setup", response_class=HTMLResponse)
async def page_setup(request: Request):
    return templates.TemplateResponse(
        "setup.html", {"request": request, "active_page": "setup"}
    )


@router.get("/dashboard", response_class=HTMLResponse)
async def page_dashboard(request: Request):
    return templates.TemplateResponse(
        "dashboard.html", {"request": request, "active_page": "dashboard"}
    )


@router.get("/notifications", response_class=HTMLResponse)
async def page_notifications(request: Request):
    return templates.TemplateResponse(
        "notifications/list.html", {"request": request, "active_page": "notifications"}
    )


@router.get("/notifications/new", response_class=HTMLResponse)
async def page_notification_new(request: Request):
    return templates.TemplateResponse(
        "notifications/edit.html",
        {"request": request, "active_page": "notifications", "notif_id": None},
    )


@router.get("/notifications/{notif_id}", response_class=HTMLResponse)
async def page_notification_edit(request: Request, notif_id: int):
    return templates.TemplateResponse(
        "notifications/edit.html",
        {"request": request, "active_page": "notifications", "notif_id": notif_id},
    )


@router.get("/commands", response_class=HTMLResponse)
async def page_commands(request: Request):
    return templates.TemplateResponse(
        "commands/list.html", {"request": request, "active_page": "commands"}
    )


@router.get("/commands/new", response_class=HTMLResponse)
async def page_command_new(request: Request):
    return templates.TemplateResponse(
        "commands/edit.html",
        {"request": request, "active_page": "commands", "cmd_id": None},
    )


@router.get("/commands/{cmd_id}", response_class=HTMLResponse)
async def page_command_edit(request: Request, cmd_id: int):
    return templates.TemplateResponse(
        "commands/edit.html",
        {"request": request, "active_page": "commands", "cmd_id": cmd_id},
    )


@router.get("/monitoring", response_class=HTMLResponse)
async def page_monitoring(request: Request):
    return templates.TemplateResponse(
        "monitoring/list.html", {"request": request, "active_page": "monitoring"}
    )


@router.get("/monitoring/new", response_class=HTMLResponse)
async def page_monitoring_new(request: Request):
    return templates.TemplateResponse(
        "monitoring/edit.html",
        {"request": request, "active_page": "monitoring", "block_id": None},
    )


@router.get("/monitoring/{block_id}", response_class=HTMLResponse)
async def page_monitoring_edit(request: Request, block_id: int):
    return templates.TemplateResponse(
        "monitoring/edit.html",
        {"request": request, "active_page": "monitoring", "block_id": block_id},
    )


@router.get("/settings", response_class=HTMLResponse)
async def page_settings(request: Request):
    return templates.TemplateResponse(
        "settings/index.html", {"request": request, "active_page": "settings"}
    )


@router.get("/historique", response_class=HTMLResponse)
async def page_history(request: Request):
    return templates.TemplateResponse(
        "history/index.html", {"request": request, "active_page": "historique"}
    )


@router.get("/aide", response_class=HTMLResponse)
async def page_help(request: Request):
    return templates.TemplateResponse(
        "help/index.html", {"request": request, "active_page": "aide"}
    )
