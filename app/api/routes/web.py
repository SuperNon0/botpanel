"""Routes du site web (pages HTML servies via Jinja)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import kit as K
from app import statique


class Pages(Jinja2Templates):
    """Les pages HTML. Les fichiers de l'interface commune y prennent leur empreinte
    (« ?v=… ») : le navigateur les garde au lieu de les redemander à chaque page. La page,
    elle, est toujours redemandée : un changement fait sur le hub se voit à la suivante."""

    def TemplateResponse(self, *args, **kwargs) -> HTMLResponse:
        page = super().TemplateResponse(*args, **kwargs)
        page.body = K.kit.versionner(page.body.decode()).encode()
        page.headers["Content-Length"] = str(len(page.body))
        page.headers["Cache-Control"] = "no-cache"
        return page


TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "web" / "templates"
templates = Pages(directory=str(TEMPLATES_DIR))
templates.env.globals["statique"] = statique.adresse

router = APIRouter()


# Manifeste, icônes de l'écran d'accueil et service worker : servis par le kit de la
# Passerelle (app/kit.py) aux adresses communes (/manifest.webmanifest, /icone-*.png,
# /apple-touch-icon.png, /sw.js).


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


@router.get("/parametres", response_class=HTMLResponse)
async def page_parametres(request: Request):
    """Page Paramètres commune : dessinée par l'interface commune de la Passerelle
    (<div data-commun-parametres>), avec les sections de BotPanel (app/kit.py)."""
    return templates.TemplateResponse(
        "parametres.html", {"request": request, "active_page": "parametres"}
    )


@router.get("/settings", include_in_schema=False)
async def page_settings_ancienne() -> RedirectResponse:
    return RedirectResponse("/parametres", status_code=301)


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
