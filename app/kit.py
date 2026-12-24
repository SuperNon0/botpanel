"""BotPanel dans le panel de la Passerelle : le kit commun, branché dans FastAPI.

Le kit (`app/passerelle_kit/passerelle_kit.py`, copié tel quel depuis SuperNon0/site,
passerelle/kits/python/ : ne pas le modifier) est écrit pour Flask. Comme le dit
son LISEZMOI (« Notes FastAPI ») :
- une petite appli Flask ne porte QUE le kit (`flask_kit`) ;
- `app/api/server.py` déclare d'abord toutes ses routes FastAPI, puis monte la Flask
  en dernier, à la racine (`monter(app)`, a2wsgi) ;
- les adresses communes passent ainsi par le kit : `/commun/v1/…`, `/api/commun/…`,
  `/sante`, `/statut`, `/manifest.webmanifest`, les icônes, `/sw.js`, `/reglages`,
  `/api/mcp` et son guichet OAuth. Le kit fait son propre contrôle (clé du site dans
  site.json, sinon PASSERELLE_CLE ; jeton du hub ; jeton OAuth de Claude).

Le code du kit tourne dans un fil à part (WSGI). Pour appeler le code asynchrone de
BotPanel (réglages, export, outils Claude), `executer(coro)` passe par la boucle
principale, retenue à chaque requête (`retenir_boucle()`).
"""
from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from a2wsgi import WSGIMiddleware
from flask import Flask

from app import passerelle as P  # met app/passerelle_kit dans le chemin, règle passerelle_auth
from app.config import PROJECT_ROOT, settings

from passerelle_kit import ErreurOutil, Kit, Reglage  # noqa: E402  (dossier du kit, voir app/passerelle.py)

logger = logging.getLogger(__name__)

# Guichet OAuth de Claude : sans PASSERELLE_MCP_SECRET, le kit tirerait une clé neuve
# (Claude devrait se reconnecter). BotPanel tirait déjà la sienne de PASSERELLE_CLE
# (et de l'adresse du site) : on la garde, les jetons de Claude restent valables.
if not os.environ.get("PASSERELLE_MCP_SECRET", "").strip() and len(P.pa._cle_passerelle()) >= 32:
    os.environ["PASSERELLE_MCP_SECRET"] = P.pa._cle_passerelle()

DONNEES = Path(os.environ.get("PASSERELLE_DONNEES") or Path(settings.database_path).parent)

flask_kit = Flask("botpanel_kit", root_path=str(PROJECT_ROOT))
kit = Kit(
    flask_kit, id="botpanel", nom="BotPanel", donnees=DONNEES, identite="seul",
    icones="app/web/static/icones", couleur_fond="#0b0f17",
    # BotPanel EST le service de notifications : pas de module « BotPanel » chez lui.
    modules={"botpanel": False},
)

# Barre commune : BotPanel donne seulement la liste de ses pages, le hub dessine toute
# la barre (menu de gauche, barre du haut, onglets du téléphone, « Plus », bas de barre
# avec Paramètres, Aide, Se déconnecter). Voir passerelle/docs/barre-commune.md du dépôt
# SuperNon0/site. `page` = le `active_page` posé sur <body data-page>. Ne jamais
# redessiner de barre dans les gabarits.
kit.menu("Accueil", "/dashboard", icone="home", page="dashboard", onglet=True)
kit.menu("Notifications", "/notifications", icone="bell", onglet=True)
kit.menu("Commandes", "/commands", icone="hash", page="commands", onglet=True)
kit.menu("Monitoring", "/monitoring", icone="signal", onglet=True)
kit.menu("Historique", "/historique", icone="clock")
kit.menu("Aide", "/aide", icone="help")   # le bouton Aide du bas de barre ouvre cette page
# Pages ouvertes par l'outil Claude « site » (action verifier). Le kit les ouvre avec
# le client de test de SA Flask : seules les adresses du kit y répondent (les pages
# FastAPI de BotPanel n'y sont pas, voir la PR « panel-passerelle »).
kit.parcours = ["/statut", "/sante", "/manifest.webmanifest", "/sw.js", "/api/commun/contrat",
                "/api/commun/version"]


# ----------------------------------------------------------------- boucle principale
_boucle: asyncio.AbstractEventLoop | None = None


def retenir_boucle() -> None:
    """Garde la boucle asyncio principale (appelé au démarrage et à chaque requête)."""
    global _boucle
    try:
        _boucle = asyncio.get_running_loop()
    except RuntimeError:
        pass


def executer(coro, timeout: float = 20):
    """Lance une coroutine de BotPanel depuis le fil du kit et rend son résultat."""
    boucle = _boucle
    if boucle is None or boucle.is_closed() or not boucle.is_running():
        return asyncio.run(coro)   # pas de boucle en marche (outil en ligne de commande)
    return asyncio.run_coroutine_threadsafe(coro, boucle).result(timeout=timeout)


# ----------------------------------------------------------------- Paramètres : sections de BotPanel
kit.section(
    "general", "Général", icone="home", sous="Page d'accueil, alertes de panne",
    intro="Les réglages de BotPanel lui-même.",
    reglages=[Reglage(
        "page_accueil", "texte", "", "Adresse de la page d'accueil",
        aide="Gardée pour les outils Claude (get/set_home_url). Depuis la 2.1.0, la barre vient du hub : "
             "son logo ouvre toujours « Mes sites », cette adresse ne change plus la barre.",
    ), Reglage(
        "alerte_panne", "interrupteur", True, "Prévenir en cas de panne",
        aide="Un message sur Discord quand Home Assistant ou un bloc de monitoring ne répond plus depuis "
             "5 minutes, et un autre au retour, avec la durée. Il part dans le salon par défaut. Pour choisir "
             "le salon ou le texte, crée une notification nommée ha_en_panne, ha_retabli, monitoring_en_panne "
             "ou monitoring_retabli : BotPanel l'utilise à la place.",
    )],
)
kit.section(
    "couleurs", "Couleurs", icone="palette", sous="Couleurs préconfigurées", libre=True,
    intro="Tes couleurs, proposées en pastilles dans les éditeurs de notifications, de commandes et de monitoring.",
)
kit.section(
    "discord", "Channels Discord", icone="chat", sous="Favoris, forums, fils", libre=True,
    intro="Les salons favoris passent en premier dans les éditeurs. Les fils et posts forum sont créés "
          "tout seuls par les notifications ; « Réinitialiser » en fait créer un nouveau au prochain envoi.",
)
kit.section(
    "integrations", "Intégrations", icone="plug", sous="Appareils connectés, webhooks", libre=True,
    intro="Les machines qui parlent à BotPanel (la Passerelle, Home Assistant, Proxmox) ont chacune leur clé. "
          "Les boutons et commandes webhook signent leurs appels avec le secret des webhooks.",
)


async def lire_page_accueil() -> str:
    """L'adresse de la page d'accueil (réglage du kit ; reprise de l'ancien réglage « home_url »)."""
    url = str(await asyncio.to_thread(kit.reglage, "page_accueil") or "")
    if url:
        return url
    from app.db.repositories import SettingsRepository

    ancien = str(await SettingsRepository().get("home_url", "") or "").strip()
    if ancien:
        await asyncio.to_thread(kit.enregistrer, {"page_accueil": ancien})
    return ancien


async def regler_page_accueil(url: str) -> str:
    from app.db.repositories import SettingsRepository

    propres = await asyncio.to_thread(kit.enregistrer, {"page_accueil": (url or "").strip()})
    await SettingsRepository().set("home_url", "")   # l'ancien réglage ne revient plus
    return str(propres.get("page_accueil") or "")


# ----------------------------------------------------------------- Mes données
def _exporter() -> dict:
    from app.sauvegarde import exporter_tables

    return executer(exporter_tables(), timeout=60)


def _importer(donnees, confirmer: bool) -> str:
    from app import sauvegarde

    tables = sauvegarde.verifier_tables(donnees)
    if not confirmer:
        return f"Remplacer toute la configuration de BotPanel par celle du fichier : {sauvegarde.resume(tables)} ?"
    try:
        executer(sauvegarde.importer_tables(tables), timeout=120)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Import impossible : {exc}") from exc
    return f"Import fait : {sauvegarde.resume(tables)}. Recharge la page."


kit.donnees(_exporter, _importer)


# ----------------------------------------------------------------- Claude (MCP) : les outils de BotPanel
# Mêmes noms et mêmes paramètres qu'avant (app/mcp_outils.py) ; ici, le genre (rangement
# de Paramètres → Claude) et ce que la personne lit dans la liste.
TITRES_OUTILS: dict[str, tuple[str, str]] = {
    "list_notifications": ("lire", "Lister les notifications"),
    "get_notification": ("lire", "Lire une notification"),
    "preview_notification": ("lire", "Voir l'aperçu d'une notification"),
    "send_notification": ("modifier", "Envoyer une notification"),
    "create_notification": ("modifier", "Créer une notification"),
    "update_notification": ("modifier", "Modifier une notification"),
    "duplicate_notification": ("modifier", "Dupliquer une notification"),
    "delete_notification": ("supprimer", "Supprimer une notification"),
    "send_quick_message": ("modifier", "Envoyer un message ponctuel sur Discord"),
    "get_state": ("lire", "Voir l'état de BotPanel"),
    "get_stats": ("lire", "Voir les statistiques"),
    "get_system_info": ("lire", "Voir la version et le dossier"),
    "list_history": ("lire", "Lire l'historique"),
    "list_errors": ("lire", "Lire les erreurs récentes"),
    "purge_history": ("supprimer", "Vider l'historique ancien, après ton accord"),
    "list_commands": ("lire", "Lister les commandes slash"),
    "get_command": ("lire", "Lire une commande slash"),
    "create_command": ("modifier", "Créer une commande slash"),
    "update_command": ("modifier", "Modifier une commande slash"),
    "duplicate_command": ("modifier", "Dupliquer une commande slash"),
    "run_command": ("modifier", "Lancer une commande slash"),
    "delete_command": ("supprimer", "Supprimer une commande slash"),
    "list_monitoring": ("lire", "Lister les blocs de monitoring"),
    "get_monitoring": ("lire", "Lire un bloc de monitoring"),
    "create_monitoring": ("modifier", "Créer un bloc de monitoring"),
    "update_monitoring": ("modifier", "Modifier un bloc de monitoring"),
    "duplicate_monitoring": ("modifier", "Dupliquer un bloc de monitoring"),
    "send_monitoring": ("modifier", "Mettre à jour un bloc de monitoring sur Discord"),
    "delete_monitoring": ("supprimer", "Supprimer un bloc de monitoring"),
    "list_colors": ("lire", "Lister les couleurs"),
    "set_color": ("modifier", "Créer ou changer une couleur"),
    "delete_color": ("supprimer", "Supprimer une couleur"),
    "list_channels": ("lire", "Lister les salons Discord"),
    "list_forum_posts": ("lire", "Lister les posts d'un forum"),
    "create_channel": ("modifier", "Créer un salon Discord"),
    "list_favorite_channels": ("lire", "Lister les salons favoris"),
    "set_favorite_channel": ("modifier", "Ajouter ou changer un salon favori"),
    "delete_favorite_channel": ("supprimer", "Retirer un salon favori"),
    "list_threads": ("lire", "Lister les fils mémorisés"),
    "delete_thread": ("supprimer", "Oublier un fil mémorisé"),
    "get_home_url": ("lire", "Lire l'adresse de la page d'accueil"),
    "set_home_url": ("modifier", "Changer l'adresse de la page d'accueil"),
    "list_devices": ("lire", "Voir les appareils connectés"),
}


def _outil(nom: str):
    from app.mcp_outils import HANDLERS

    def appeler(**args):
        try:
            return executer(HANDLERS[nom](args), timeout=90)
        except ErreurOutil:
            raise
        except Exception as exc:  # noqa: BLE001 — erreur d'outil : montrée à Claude, comme avant
            logger.warning("Outil MCP '%s' a échoué : %s", nom, exc)
            raise ErreurOutil(f"Erreur : {exc}") from exc

    appeler.__name__ = f"outil_{nom}"
    return appeler


def _brancher_outils() -> None:
    from app.mcp_outils import TOOLS

    for t in TOOLS:
        nom = t["name"]
        genre, titre = TITRES_OUTILS.get(nom, ("modifier", ""))
        schema = t.get("inputSchema") or {}
        kit.outil(nom, t["description"], schema.get("properties") or {}, schema.get("required") or [],
                  genre=genre, titre=titre)(_outil(nom))


_brancher_outils()


# ----------------------------------------------------------------- montage dans FastAPI
class _KitASGI:
    """La Flask du kit, en ASGI. Un ancien export de BotPanel envoyé à l'import commun
    est remis au format commun avant d'arriver au kit (app/sauvegarde.py)."""

    TAILLE_MAX = 50 * 1024 * 1024

    def __init__(self, wsgi) -> None:
        self.app = WSGIMiddleware(wsgi)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("method") == "POST" and scope.get("path") == "/api/commun/donnees/import":
            from app.sauvegarde import ancien_vers_commun

            corps, suite = b"", True
            while suite:
                m = await receive()
                corps += m.get("body", b"")
                suite = m.get("more_body", False)
                if len(corps) > self.TAILLE_MAX:
                    break
            corps = ancien_vers_commun(corps)
            entetes = [(k, v) for k, v in scope.get("headers", []) if k.lower() != b"content-length"]
            scope = {**scope, "headers": entetes + [(b"content-length", str(len(corps)).encode())]}
            lu = False

            async def rejouer():
                nonlocal lu
                if not lu:
                    lu = True
                    return {"type": "http.request", "body": corps, "more_body": False}
                return await receive()

            return await self.app(scope, rejouer, send)
        return await self.app(scope, receive, send)


def monter(app) -> None:
    """À appeler APRÈS avoir déclaré toutes les routes FastAPI : le kit prend le reste."""
    app.mount("/", _KitASGI(flask_kit))


# Adresses servies par le kit : le garde de BotPanel les laisse passer, le kit se protège.
KIT_EXACT = frozenset({
    "/sante", "/statut", "/manifest.webmanifest", "/sw.js", "/favicon.ico", "/apple-touch-icon.png",
    "/icone-192.png", "/icone-512.png", "/icone-maskable.png", "/reglages", "/api/mcp",
})
KIT_PREFIXES = ("/commun/", "/api/commun/", "/api/mcp/", "/.well-known/oauth-")


def pour_le_kit(path: str) -> bool:
    return path in KIT_EXACT or path.startswith(KIT_PREFIXES)
