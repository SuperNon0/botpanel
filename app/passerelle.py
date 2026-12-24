"""BotPanel derrière la passerelle Authentik de super-nono.cc.

Adaptateur FastAPI du kit d'identification `app/passerelle_kit/passerelle_auth.py`
(copié tel quel depuis SuperNon0/site, passerelle/hub/hub/static/kit/ : ne pas le
modifier). Le kit du panel (`passerelle_kit.py`, même dossier) l'importe sous le
nom `passerelle_auth` : BotPanel utilise CE module-là (un seul exemplaire).

- Personnes : `utilisateur(request)` lit X-Authentik-* SEULEMENT si
  X-Passerelle-Cle est une clé acceptée (`cles_acceptees()` : celle de site.json
  écrit par l'agent, sinon PASSERELLE_CLE). Pas de mot de passe, pas de page de
  connexion, pas de Cloudflare Access dans BotPanel.
- Comptes : un compte par e-mail (table `comptes`), créé ou mis à jour à chaque
  visite. Rôle tiré des groupes Authentik (« authentik Admins » → admin).
- Machines : clés par appareil (`app/cles_api.py`), plus de SERVICE_JETONS.
- MCP : servi par le kit (`app/kit.py`), guichet OAuth compris.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from fastapi import Request

from app.config import settings
from app.db.database import get_connection

# Le kit est rangé tel quel dans app/passerelle_kit/ et s'importe par son nom.
DOSSIER_KIT = Path(__file__).resolve().parent / "passerelle_kit"
if str(DOSSIER_KIT) not in sys.path:
    sys.path.insert(0, str(DOSSIER_KIT))

import passerelle_auth as pa  # noqa: E402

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
    """Retrouve le compte par e-mail (minuscules) ou le crée (modèle exemple_comptes.py).

    Appelée à chaque requête : on lit d'abord, et on n'écrit que s'il y a quelque
    chose à changer (nom, rôle) ou si la dernière visite notée date de plus de 5 min.
    Avant, une page faisait une dizaine d'écritures pour rien. La suspension, elle,
    est relue à chaque fois.
    """
    email = u.email.strip().lower()
    nom, role = u.nom or "", _role_de(u)
    lire = ("SELECT id, email, nom, role, actif, "
            "vu_le < datetime('now', '-5 minutes') AS ancien FROM comptes WHERE email = ?")
    async with get_connection() as db:
        r = await (await db.execute(lire, (email,))).fetchone()
        if r is None or r["nom"] != nom or r["role"] != role or r["ancien"]:
            await db.execute(
                "INSERT INTO comptes (email, nom, role) VALUES (?, ?, ?) "
                "ON CONFLICT(email) DO UPDATE SET nom = excluded.nom, role = excluded.role, "
                "vu_le = datetime('now')",
                (email, nom, role),
            )
            await db.commit()
            r = await (await db.execute(lire, (email,))).fetchone()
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
