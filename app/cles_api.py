"""Clés API par appareil : la seule façon pour une machine d'entrer dans BotPanel.

Chaque appareil (la Passerelle, Home Assistant, Proxmox…) a sa propre clé :
- 32 octets aléatoires préfixés `bp_` (`secrets.token_urlsafe(32)`, 256 bits) ;
- montrée UNE fois (création ou régénération) ; seule son empreinte SHA-256 est
  gardée (table `cles_api`), comparée à temps constant ;
- jamais dans une adresse ni dans un journal (au plus les 6 premiers caractères) ;
- trois droits : `notifications`, `monitoring`, `integration` ;
- 120 appels par minute au plus (429 au-delà) ; les 200 derniers appels sont notés.

La clé arrive par `Authorization: Bearer bp_…` ou `X-API-Key: bp_…`.
Les chemins concernés et le droit qu'ils demandent : `droit_pour()`.
"""
from __future__ import annotations

import collections
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Optional

from app.db.database import get_connection

logger = logging.getLogger(__name__)

PREFIXE = "bp_"
DROITS = ("notifications", "monitoring", "integration")
TITRES_DROITS = {
    "notifications": "Notifications",
    "monitoring": "Monitoring",
    "integration": "Home Assistant et Proxmox",
}
LIMITE_PAR_MINUTE = 120
APPELS_GARDES = 200
_REPRISE_FAITE = "cles_api_reprise_faite"

# Le droit demandé par chaque chemin machine. "" = toute clé valable suffit.
_CHEMINS: tuple[tuple[str, str], ...] = (
    ("/api/notify", "notifications"),
    ("/api/integration/ping", ""),
    ("/api/integration/notifications", "notifications"),
    ("/api/integration/monitoring", "monitoring"),
    ("/api/integration/state", "integration"),
    ("/api/integration/tout", "integration"),
    ("/api/integration/trigger", "integration"),
    ("/api/integration/proxmox", "integration"),
)


def chemin_machine(path: str) -> bool:
    """Les chemins réservés aux machines (clé obligatoire, jamais une personne)."""
    return path == "/api/notify" or path.startswith("/api/integration")


def droit_pour(path: str) -> Optional[str]:
    """Le droit demandé par un chemin machine ("" : aucune), None : chemin inconnu → tous les droits."""
    for prefixe, droit in _CHEMINS:
        if path == prefixe or path.startswith(prefixe + "/"):
            return droit
    return None


@dataclass
class Cle:
    id: int
    nom: str
    droits: list[str]
    revoquee: bool

    def a_le_droit(self, droit: Optional[str]) -> bool:
        if droit == "":
            return True
        if droit is None:   # chemin machine sans droit connu : il faut tous les droits
            return all(d in self.droits for d in DROITS)
        return droit in self.droits


# ----------------------------------------------------------------- valeurs
def generer() -> str:
    return PREFIXE + secrets.token_urlsafe(32)


def empreinte(cle: str) -> str:
    return hashlib.sha256(cle.encode("utf-8")).hexdigest()


def debut(cle: str) -> str:
    """Les 6 premiers caractères : tout ce qu'on montre ou note d'une clé."""
    return cle[:6]


def lire_cle(entetes) -> str:
    """La clé présentée : `Authorization: Bearer …`, sinon `X-API-Key` (jamais dans l'adresse)."""
    auth = (entetes.get("authorization") or "").strip()
    if auth[:7].lower() == "bearer ":
        cle = auth[7:].strip()
        if cle:
            return cle
    return (entetes.get("x-api-key") or "").strip()


def _droits_propres(droits) -> list[str]:
    vus = [d for d in DROITS if d in (droits or [])]
    return vus


def _ligne(r) -> dict:
    try:
        droits = _droits_propres(json.loads(r["droits"] or "[]"))
    except ValueError:
        droits = []
    return {"id": r["id"], "nom": r["nom"], "debut": r["debut"], "droits": droits,
            "cree_le": r["cree_le"], "dernier_appel": r["dernier_appel"], "revoquee": bool(r["revoquee"])}


# ----------------------------------------------------------------- vérification
async def verifier(presentee: str) -> Optional[Cle]:
    """La clé (révoquée comprise) dont l'empreinte correspond, ou None.

    Toutes les empreintes sont comparées avec hmac.compare_digest (même durée
    quelle que soit la clé)."""
    if not presentee or len(presentee) > 512:
        return None
    h = empreinte(presentee)
    async with get_connection() as db:
        lignes = await db.execute_fetchall("SELECT id, nom, empreinte, droits, revoquee FROM cles_api")
    trouvee = None
    for r in lignes:
        if hmac.compare_digest(r["empreinte"], h) and trouvee is None:
            trouvee = r
    if trouvee is None:
        return None
    try:
        droits = _droits_propres(json.loads(trouvee["droits"] or "[]"))
    except ValueError:
        droits = []
    return Cle(id=trouvee["id"], nom=trouvee["nom"], droits=droits, revoquee=bool(trouvee["revoquee"]))


# ----------------------------------------------------------------- limite par clé
_fenetres: dict[int, collections.deque] = {}
_verrou = threading.Lock()


def depasse_limite(cle_id: int, maintenant: float | None = None) -> bool:
    """True si cette clé a déjà fait LIMITE_PAR_MINUTE appels dans la dernière minute.

    L'appel en cours est compté s'il passe."""
    t = time.monotonic() if maintenant is None else maintenant
    with _verrou:
        f = _fenetres.setdefault(cle_id, collections.deque())
        while f and t - f[0] >= 60:
            f.popleft()
        if len(f) >= LIMITE_PAR_MINUTE:
            return True
        f.append(t)
        return False


def oublier_limites() -> None:
    with _verrou:
        _fenetres.clear()


# ----------------------------------------------------------------- journal des appels
# En mémoire, puis en base par lots (toutes les 5 minutes, avant chaque lecture et à
# l'arrêt) : Home Assistant appelle toutes les 30 secondes, une écriture à chaque fois
# usait le disque pour rien.
_appels: collections.deque = collections.deque(maxlen=2000)


async def noter_appel(cle_id: int, methode: str, chemin: str, statut: int) -> None:
    _appels.append((cle_id, time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
                    methode[:10], chemin[:200], int(statut)))


async def ecrire_appels() -> int:
    """Vide les appels en attente dans la base. Rend leur nombre."""
    lot = list(_appels)
    _appels.clear()
    if not lot:
        return 0
    try:
        async with get_connection() as db:
            await db.executemany(           # une clé supprimée entre-temps : ses appels aussi
                "INSERT INTO cles_api_appels (cle_id, quand, methode, chemin, statut) "
                "SELECT id, ?2, ?3, ?4, ?5 FROM cles_api WHERE id = ?1", lot)
            for cle_id, quand in {a[0]: a[1] for a in lot}.items():    # le dernier de chaque clé
                await db.execute(
                    "DELETE FROM cles_api_appels WHERE cle_id = ? AND id NOT IN "
                    "(SELECT id FROM cles_api_appels WHERE cle_id = ? ORDER BY id DESC LIMIT ?)",
                    (cle_id, cle_id, APPELS_GARDES),
                )
                await db.execute("UPDATE cles_api SET dernier_appel = ? WHERE id = ?", (quand, cle_id))
            await db.commit()
    except BaseException:               # base occupée ou arrêt en cours : gardés pour la prochaine fois
        _appels.extendleft(reversed(lot))
        raise
    return len(lot)


async def appels(cle_id: int, n: int = 10) -> list[dict]:
    await ecrire_appels()
    async with get_connection() as db:
        lignes = await db.execute_fetchall(
            "SELECT quand, methode, chemin, statut FROM cles_api_appels WHERE cle_id = ? ORDER BY id DESC LIMIT ?",
            (cle_id, max(1, min(int(n), APPELS_GARDES))),
        )
    return [dict(r) for r in lignes]


# ----------------------------------------------------------------- gestion (Paramètres → Intégrations)
async def lister() -> list[dict]:
    await ecrire_appels()
    async with get_connection() as db:
        lignes = await db.execute_fetchall("SELECT * FROM cles_api ORDER BY revoquee, id")
    return [_ligne(r) for r in lignes]


async def lire(cle_id: int) -> Optional[dict]:
    await ecrire_appels()
    async with get_connection() as db:
        cur = await db.execute("SELECT * FROM cles_api WHERE id = ?", (cle_id,))
        r = await cur.fetchone()
    return _ligne(r) if r else None


def _nom_propre(nom: str) -> str:
    nom = " ".join(str(nom or "").split())[:60]
    if not nom:
        raise ValueError("Donne un nom à l'appareil.")
    return nom


async def creer(nom: str, droits) -> tuple[str, dict]:
    """Crée une clé ; rend (clé en clair, fiche). La clé n'est plus jamais lisible ensuite."""
    nom = _nom_propre(nom)
    droits = _droits_propres(droits)
    cle = generer()
    async with get_connection() as db:
        cur = await db.execute(
            "INSERT INTO cles_api (nom, empreinte, debut, droits) VALUES (?, ?, ?, ?)",
            (nom, empreinte(cle), debut(cle), json.dumps(droits)),
        )
        cle_id = cur.lastrowid
        await db.commit()
    logger.info("Clé API créée : %s (%s…)", nom, debut(cle))
    return cle, await lire(cle_id)


async def regenerer(cle_id: int) -> Optional[tuple[str, dict]]:
    """Nouvelle valeur pour la même fiche (l'ancienne cesse de marcher, la fiche redevient active)."""
    cle = generer()
    async with get_connection() as db:
        cur = await db.execute(
            "UPDATE cles_api SET empreinte = ?, debut = ?, revoquee = 0 WHERE id = ?",
            (empreinte(cle), debut(cle), cle_id),
        )
        await db.commit()
        if cur.rowcount == 0:
            return None
    oublier_limites()
    return cle, await lire(cle_id)


async def revoquer(cle_id: int) -> bool:
    async with get_connection() as db:
        cur = await db.execute("UPDATE cles_api SET revoquee = 1 WHERE id = ?", (cle_id,))
        await db.commit()
        return cur.rowcount > 0


async def supprimer(cle_id: int) -> bool:
    async with get_connection() as db:
        await db.execute("DELETE FROM cles_api_appels WHERE cle_id = ?", (cle_id,))
        cur = await db.execute("DELETE FROM cles_api WHERE id = ?", (cle_id,))
        await db.commit()
        return cur.rowcount > 0


async def modifier(cle_id: int, nom: str | None = None, droits=None) -> Optional[dict]:
    async with get_connection() as db:
        if nom is not None:
            await db.execute("UPDATE cles_api SET nom = ? WHERE id = ?", (_nom_propre(nom), cle_id))
        if droits is not None:
            await db.execute("UPDATE cles_api SET droits = ? WHERE id = ?", (json.dumps(_droits_propres(droits)), cle_id))
        await db.commit()
    return await lire(cle_id)


# ----------------------------------------------------------------- reprise de l'existant
def _anciens_jetons() -> list[tuple[str, str]]:
    """SERVICE_JETONS (« nom:jeton,nom2:jeton2 ») → [(nom, jeton)]."""
    out = []
    for morceau in (os.environ.get("SERVICE_JETONS") or "").split(","):
        nom, _, jeton = morceau.strip().partition(":")
        if jeton.strip():
            out.append((nom.strip(), jeton.strip()))
    return out


async def reprendre_anciennes_cles() -> int:
    """Une seule fois : chaque ancienne clé devient une clé par appareil, avec tous les droits.

    - la clé de l'intégration Home Assistant (réglage `integration_api_key`, sinon
      INTEGRATION_API_KEY du .env) → « Ancienne clé (Home Assistant) » ;
    - chaque jeton SERVICE_JETONS → « Ancien jeton 1 (nom) »…
    Seule l'empreinte est gardée ; la clé en clair est retirée de la base. Ainsi Home
    Assistant et le hub marchent encore le jour de la mise à jour, sans rien toucher.
    Rend le nombre de clés reprises."""
    from app.config import settings as app_settings
    from app.db.repositories import SettingsRepository

    repo = SettingsRepository()
    if await repo.get(_REPRISE_FAITE, False):
        return 0
    a_reprendre: list[tuple[str, str]] = []
    cle_ha = await repo.get("integration_api_key", None)
    if not cle_ha:
        cle_ha = app_settings.integration_api_key or os.environ.get("INTEGRATION_API_KEY", "")
    if (cle_ha or "").strip():
        a_reprendre.append(("Ancienne clé (Home Assistant)", cle_ha.strip()))
    for i, (nom, jeton) in enumerate(_anciens_jetons(), start=1):
        a_reprendre.append((f"Ancien jeton {i}" + (f" ({nom})" if nom else ""), jeton))
    n = 0
    async with get_connection() as db:
        for nom, valeur in a_reprendre:
            cur = await db.execute(
                "INSERT OR IGNORE INTO cles_api (nom, empreinte, debut, droits) VALUES (?, ?, ?, ?)",
                (nom, empreinte(valeur), debut(valeur), json.dumps(list(DROITS))),
            )
            n += cur.rowcount
        # La clé en clair ne reste pas en base (seule l'empreinte compte désormais).
        await db.execute("DELETE FROM settings WHERE key = 'integration_api_key'")
        await db.commit()
    await repo.set(_REPRISE_FAITE, True)
    if n:
        logger.info("Reprise : %d ancienne(s) clé(s) gardée(s) par empreinte.", n)
    return n
