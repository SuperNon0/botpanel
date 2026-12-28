"""passerelle_kit.py : le kit Python d'un site de la Passerelle (Flask). Étape 3 du panel.

Il donne à un site, en quelques lignes, tout ce que la Passerelle attend de lui :
les adresses standard (ARCHITECTURE.md §7), l'interface commune servie depuis la copie de l'agent,
la page Paramètres commune avec les sections du site, la vérification de la personne connectée
(clé du site, module Identité), la maintenance, les erreurs, l'export et l'import.

    from passerelle_kit import Kit, Reglage

    kit = Kit(app, id="essai", nom="Essai", identite="plusieurs")
    kit.section("essai", "Essai", icone="sparkle", reglages=[
        Reglage("essai_titre", "texte", "Bonjour", "Le titre de la page", aide="Affiché en haut de l'accueil."),
        Reglage("essai_actif", "interrupteur", True, "Montrer la carte d'essai"),
        Reglage("essai_couleur", "liste", "lavande", "Couleur de la carte", choix=[("lavande", "Lavande"), ("rose", "Rose")]),
    ])
    kit.reglage("essai_titre")      # la valeur enregistrée, sinon ESSAI_TITRE du .env, sinon le défaut

Chaque page du site met deux lignes dans son <head> :
    <link rel="stylesheet" href="/commun/v1/commun.css">
    <script src="/commun/v1/commun.js"></script>
et la page Paramètres un seul élément : <div data-commun-parametres></div>.

Besoin de passerelle_auth.py (le kit d'identification, hub/hub/static/kit/) à côté, ou dans le chemin Python.

Variables d'environnement (en plus de celles de passerelle_auth.py) :
  PASSERELLE_SITE_JSON   site.json écrit par l'agent (défaut /var/lib/passerelle-agent/site.json) ;
                         la copie de l'interface commune est à côté (dossier commun/)
  PASSERELLE_DONNEES     dossier des données du kit (réglages, erreurs) ; défaut : celui passé à Kit()
"""

from __future__ import annotations

import base64
import collections
import hmac
import hashlib
import gzip
import http.client
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from functools import wraps
from html import escape
from pathlib import Path
from typing import Any, Callable

from flask import Response, abort, after_this_request, g, has_request_context, jsonify, redirect, request, send_from_directory
from werkzeug.exceptions import HTTPException

import passerelle_auth as pa

VERSION_KIT = "1.4.0"  # même numéro que le kit Node : 1.4.0 = kit.ia (demandes à Claude par le hub) ; 1.3.0 = interface commune compressée et gardée par le navigateur ; 1.2.1 = code de Claude à usage unique entre processus
VERSIONS_COMMUNES = ("v1",)
TYPES = ("texte", "nombre", "interrupteur", "liste")

# Modules communs qu'un site peut avoir (mêmes noms que le catalogue du hub, modules/panel).
MODULES_COMMUNS = ("parametres", "apparence", "identite", "ecran_accueil", "donnees", "maj", "version",
                   "journal", "statut", "aide", "maintenance", "mcp", "botpanel")
# Les seuls modules que le hub peut couper (onglet Modules) ; les autres sont la base, toujours là.
MODULES_A_LA_CARTE = ("mcp", "botpanel")
VERSIONS_MCP = ("2025-06-18", "2025-03-26", "2024-11-05")
# Adresses du guichet OAuth du MCP ouvertes sans connexion (docs/mcp-oauth.md). /api/mcp/oauth/autoriser
# reste derrière Authentik : c'est là que la personne dit « Autoriser ».
PUBLICS_MCP = ("/api/mcp", "/api/mcp/oauth/inscription", "/api/mcp/oauth/jeton",
               "/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource")


class ErreurOutil(Exception):
    """Message d'un outil MCP montré tel quel à Claude (en français simple)."""


class ErreurDonnees(ErreurOutil):
    """Donnée refusée (champ manquant, valeur invalide, pas à toi) : message lisible, montré tel quel."""


# ------------------------------------------------------------------ registre (modules qui se parlent, 2)
TYPES_CHAMPS = ("texte", "nombre", "date", "oui_non", "liste", "compte")
RESERVES = ("id", "type", "proprietaire", "auteur", "via", "cree", "modifie")
RE_NOM_DONNEE = re.compile(r"[a-z][a-z0-9_]{0,30}")
RE_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?Z?)?")
SCHEMA_REGISTRE = """
CREATE TABLE IF NOT EXISTS registre (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    type         TEXT NOT NULL,
    proprietaire TEXT NOT NULL,
    auteur       TEXT NOT NULL,
    via          TEXT NOT NULL,
    cree         TEXT NOT NULL,
    modifie      TEXT NOT NULL,
    valeurs      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS registre_type ON registre (type, id);
"""
OUTIL_DONNEES = {"name": "donnees", "description": "Lire les données du site : types (la liste et leurs champs), "
                 "liste (type, filtres), lire (type, id).", "annotations": {"readOnlyHint": True},
                 "inputSchema": {"type": "object", "properties": {
                     "action": {"type": "string", "enum": ["types", "liste", "lire"]},
                     "type": {"type": "string"}, "id": {"type": "integer"}, "filtres": {"type": "object"}},
                     "required": ["action"]}}


# ------------------------------------------------------------------ événements et BotPanel (modules qui se parlent, 3)
RE_EVENEMENT = re.compile(r"[a-z][a-z0-9_]{0,30}\.[a-z][a-z0-9_]{0,30}")
RE_ABONNEMENT = re.compile(r"\*|[a-z][a-z0-9_]{0,30}\.(\*|[a-z][a-z0-9_]{0,30})")
RE_SLUG = re.compile(r"[a-z][a-z0-9_]{0,40}")
PROFONDEUR_MAX = 5       # un événement qui en déclenche un autre… au plus 5 de suite (pas de boucle sans fin)


@dataclass
class Notification:
    """Une notification BotPanel déclarée par le site (kit.notification). slug : court, sans le préfixe du site."""
    slug: str
    titre: str
    variables: dict = field(default_factory=dict)     # {nom: explication}
    sur: str = ""                                     # événement qui l'envoie toute seule
    message: str = ""                                 # message proposé pour BotPanel
    boutons: list = field(default_factory=list)       # [(libellé, action déclarée)]
    champs: list = field(default_factory=list)        # [(nom, valeur avec {var:…}, en ligne ?)] : champs de l'embed


@dataclass
class Action:
    """Une action que BotPanel peut lancer sur le site (bouton ou commande), par le hub (kit.action)."""
    nom: str
    titre: str
    donnees: dict = field(default_factory=dict)       # {nom: explication}
    fonction: Callable | None = None


@dataclass
class Champ:
    """Un champ d'un type de données : texte, nombre, date, oui_non, liste (avec choix), compte (une personne)."""
    nom: str
    type: str = "texte"  # noqa: A003
    titre: str = ""
    requis: bool = False
    choix: list = field(default_factory=list)

    def __post_init__(self):
        if not RE_NOM_DONNEE.fullmatch(self.nom) or self.nom in RESERVES:
            raise ValueError(f"Nom de champ invalide ou réservé : {self.nom}")
        if self.type not in TYPES_CHAMPS:
            raise ValueError(f"Type de champ inconnu : {self.type} ({', '.join(TYPES_CHAMPS)})")
        if self.type == "liste" and not self.choix:
            raise ValueError(f"Le champ liste « {self.nom} » a besoin de choix")
        self.titre = self.titre or self.nom.replace("_", " ").capitalize()


class TypeDonnees:
    """Un type de données rangé par le kit (registre.sqlite dans le dossier des données du site).

    Chaque donnée garde : id, type, proprietaire (comme kit.proprietaire()), auteur (qui l'a écrite),
    via (site, claude ou hub), cree, modifie, et ses champs. Elle passe toute seule dans Mes données
    (export, import), dans les sauvegardes du panel (le fichier est dans le dossier des données) et dans
    l'outil Claude « donnees » (lecture)."""

    def __init__(self, kit: "Kit", nom: str, titre: str, champs: list[Champ], besoin: tuple):
        self.kit, self.nom, self.titre, self.champs, self.besoin = kit, nom, titre, champs, tuple(besoin)

    def schema(self) -> dict:
        return {"nom": self.nom, "titre": self.titre, "besoin": list(self.besoin),
                "champs": [{k: v for k, v in asdict(c).items() if v not in ([], False) or k == "requis"}
                           for c in self.champs]}

    # ---------------------------------------------------------- valeurs
    def _valider(self, valeurs: dict, avant: dict | None = None, souple: bool = False) -> dict:
        if not isinstance(valeurs, dict):
            raise ErreurDonnees("Les valeurs vont dans un objet {champ: valeur}.")
        connus = {c.nom: c for c in self.champs}
        inconnus = [k for k in valeurs if k not in connus]
        if inconnus:
            raise ErreurDonnees(f"Champ inconnu pour « {self.titre} » : {', '.join(inconnus)}. "
                                f"Champs : {', '.join(connus)}.")
        out = dict(avant or {})
        for k, v in valeurs.items():
            out[k] = self._valeur(connus[k], v, souple)
        manquants = [c.titre for c in self.champs if c.requis and out.get(c.nom) in (None, "")]
        if manquants:
            raise ErreurDonnees(f"À remplir : {', '.join(manquants)}.")
        return out

    def _valeur(self, c: Champ, v: Any, souple: bool = False) -> Any:
        if v is None or v == "":
            return None
        if c.type == "texte":
            if not isinstance(v, (str, int, float)):
                raise ErreurDonnees(f"« {c.titre} » : un texte.")
            return str(v)[:5000]
        if c.type == "nombre":
            if isinstance(v, bool):
                raise ErreurDonnees(f"« {c.titre} » : un nombre.")
            try:
                n = float(str(v).replace(",", "."))
            except ValueError:
                raise ErreurDonnees(f"« {c.titre} » : un nombre.") from None
            if n != n or n in (float("inf"), float("-inf")):
                raise ErreurDonnees(f"« {c.titre} » : un nombre.")
            return int(n) if n.is_integer() else n
        if c.type == "date":
            if not isinstance(v, str) or not RE_DATE.fullmatch(v):
                raise ErreurDonnees(f"« {c.titre} » : une date AAAA-MM-JJ.")
            return v
        if c.type == "oui_non":
            if isinstance(v, bool):
                return v
            if str(v).lower() in ("oui", "true", "1"):
                return True
            if str(v).lower() in ("non", "false", "0"):
                return False
            raise ErreurDonnees(f"« {c.titre} » : oui ou non.")
        if c.type == "liste":
            if v not in c.choix:
                raise ErreurDonnees(f"« {c.titre} » : un de {', '.join(map(str, c.choix))}.")
            return v
        # compte : une personne du site (kit.comptes()) ; sans liste encore reçue, une adresse suffit
        x = str(v).strip().lower()
        ids = {p["id"] for p in self.kit.comptes()}
        if (ids and x not in ids and not souple) or not x or len(x) > 200:
            raise ErreurDonnees(f"« {c.titre} » : une personne du site (action comptes de l'outil site).")
        return x

    # ---------------------------------------------------------- qui
    def _qui(self) -> tuple[str, str, str]:
        """(proprietaire, auteur, via) pour l'appel en cours."""
        if not has_request_context():
            return "moi" if self.kit.mode_identite() == "seul" else "site", "site", "site"
        if self.kit._hub():
            via = g.get("_pk_via") or "hub"          # « botpanel » : une action lancée depuis Discord
            return "moi" if self.kit.mode_identite() == "seul" else via, via, via
        u = self.kit.utilisateur()
        auteur = "moi" if self.kit.mode_identite() == "seul" else (u.email.lower() if u else "site")
        return self.kit.proprietaire(), auteur, g.get("_pk_via") or "site"

    def peut(self, d: dict) -> bool:
        """La personne en cours peut lire et changer cette donnée : la sienne, celle qui la nomme dans un
        champ « compte », ou n'importe laquelle pour un admin, le hub, ou en « Moi seul »."""
        if not has_request_context() or self.kit.mode_identite() == "seul" or self.kit._hub() or self.kit.est_admin():
            return True
        moi = self.kit.proprietaire()
        return d.get("proprietaire") == moi or any(
            c.type == "compte" and d.get(c.nom) == moi for c in self.champs)

    # ---------------------------------------------------------- base
    def _ligne(self, r) -> dict:
        try:
            valeurs = json.loads(r["valeurs"])
        except ValueError:
            valeurs = {}
        return {"id": r["id"], "type": r["type"], **{c.nom: valeurs.get(c.nom) for c in self.champs},
                "proprietaire": r["proprietaire"], "auteur": r["auteur"], "via": r["via"],
                "cree": r["cree"], "modifie": r["modifie"]}

    def _brut(self, ident) -> dict | None:
        try:
            ident = int(ident)
        except (TypeError, ValueError):
            return None
        with self.kit._registre() as db:
            r = db.execute("SELECT * FROM registre WHERE type = ? AND id = ?", (self.nom, ident)).fetchone()
        return self._ligne(r) if r else None

    def ajouter(self, valeurs: dict) -> dict:
        v = self._valider(valeurs)
        proprietaire, auteur, via = self._qui()
        t = _maintenant_iso()
        with self.kit._registre() as db:
            cur = db.execute("INSERT INTO registre (type, proprietaire, auteur, via, cree, modifie, valeurs) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (self.nom, proprietaire, auteur, via, t, t, json.dumps(v, ensure_ascii=False)))
            ident = cur.lastrowid
        d = self._brut(ident)
        self.kit._emettre(f"{self.nom}.ajoute", d)
        return d

    def lire(self, ident, tous: bool = False) -> dict | None:
        d = self._brut(ident)
        return d if d and (tous or self.peut(d)) else None

    def changer(self, ident, valeurs: dict) -> dict:
        d = self._brut(ident)
        if d is None or not self.peut(d):
            raise ErreurDonnees(f"{self.titre} n° {ident} : introuvable.")
        avant = {c.nom: d.get(c.nom) for c in self.champs}
        v = self._valider(valeurs, avant)
        _, auteur, via = self._qui()
        with self.kit._registre() as db:
            db.execute("UPDATE registre SET valeurs = ?, modifie = ?, auteur = ?, via = ? WHERE type = ? AND id = ?",
                       (json.dumps(v, ensure_ascii=False), _maintenant_iso(), auteur, via, self.nom, d["id"]))
        apres = self._brut(d["id"])
        self.kit._emettre(f"{self.nom}.change", apres, avant=d)
        return apres

    def supprimer(self, ident) -> dict:
        d = self._brut(ident)
        if d is None or not self.peut(d):
            raise ErreurDonnees(f"{self.titre} n° {ident} : introuvable.")
        with self.kit._registre() as db:
            db.execute("DELETE FROM registre WHERE type = ? AND id = ?", (self.nom, d["id"]))
        self.kit._emettre(f"{self.nom}.supprime", d)
        return d

    def liste(self, tous: bool = False, limite: int = 200, **filtres) -> list[dict]:
        """Les données visibles par la personne en cours (tous=True : toutes), les plus récentes d'abord.
        filtres : champ=valeur (égalité)."""
        connus = {c.nom for c in self.champs} | {"proprietaire", "auteur", "via"}
        inconnus = [k for k in filtres if k not in connus]
        if inconnus:
            raise ErreurDonnees(f"Filtre inconnu : {', '.join(inconnus)}.")
        with self.kit._registre() as db:
            lignes = db.execute("SELECT * FROM registre WHERE type = ? ORDER BY id DESC", (self.nom,)).fetchall()
        out = []
        for r in lignes:
            d = self._ligne(r)
            if (tous or self.peut(d)) and all(d.get(k) == v for k, v in filtres.items()):
                out.append(d)
                if len(out) >= max(1, min(int(limite), 5000)):
                    break
        return out

    def tout(self) -> list[dict]:
        return list(reversed(self.liste(tous=True, limite=5000)))


# Ce que Claude peut faire, montré dans Paramètres → Claude (MCP), rangé par genre (même liste dans les deux kits).
GENRES_OUTIL = ("lire", "modifier", "supprimer")
CAPACITES_SITE = (
    ("Voir l'état du site", "lire", "site"),
    ("Lire le journal des erreurs", "lire", "site"),
    ("Vérifier que les pages s'ouvrent", "lire", "site"),
    ("Voir les personnes du site", "lire", "site"),
    ("Mettre à jour le site, après ton accord", "modifier", "site"),
    ("Revenir à la version d'avant, après ton accord", "modifier", "site"),
)

# UN SEUL outil commun, description courte (chaque outil est redécrit à Claude à chaque conversation).
MOI = {"id": "moi", "nom": "Moi", "email": "", "groupes": [], "admin": True}
OUTIL_SITE = {"name": "site", "description": "Gérer le site : etat, journal (erreurs récentes), verifier (ouvre "
              "chaque page), comptes (les personnes du site, avec leur id), mettre_a_jour, revenir (version "
              "précédente). Ces deux-là : confirm=\"OUI\".",
              "inputSchema": {"type": "object", "properties": {
                  "action": {"type": "string", "enum": ["etat", "journal", "verifier", "comptes", "mettre_a_jour",
                                                        "revenir"]},
                  "confirm": {"type": "string"}}, "required": ["action"]}}


@dataclass
class Reglage:
    """Un réglage déclaré en une ligne : il s'affiche comme les réglages communs (bulle « ? » comprise)."""
    cle: str
    type: str
    defaut: Any
    phrase: str
    aide: str = ""
    choix: list = field(default_factory=list)   # liste : [(valeur, libellé), …]
    min: float | None = None
    max: float | None = None
    sous: str = ""

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", self.cle):
            raise ValueError(f"Réglage « {self.cle} » : nom en minuscules, chiffres et _ seulement")
        if self.type not in TYPES:
            raise ValueError(f"Réglage « {self.cle} » : type « {self.type} » inconnu ({', '.join(TYPES)})")
        if self.type == "liste" and not self.choix:
            raise ValueError(f"Réglage « {self.cle} » : une liste a besoin de choix")
        self.choix = [list(c) if isinstance(c, (list, tuple)) else [c, c] for c in self.choix]

    def lire_texte(self, brut: str) -> Any:
        """Une valeur venue du .env (texte) dans le bon type ; ValueError sinon."""
        if self.type == "interrupteur":
            return brut.strip().lower() in ("1", "oui", "true", "vrai", "on")
        return self.verifier(brut)

    def verifier(self, v: Any) -> Any:
        """La valeur dans le bon type, ou ValueError avec une phrase lisible."""
        if self.type == "interrupteur":
            if not isinstance(v, bool):
                raise ValueError("oui ou non attendu")
            return v
        if self.type == "nombre":
            if isinstance(v, bool):
                raise ValueError("un nombre attendu")
            try:
                n = float(v)
            except (TypeError, ValueError):
                raise ValueError("un nombre attendu") from None
            if n != n or n in (float("inf"), float("-inf")):
                raise ValueError("un nombre attendu")
            if (self.min is not None and n < self.min) or (self.max is not None and n > self.max):
                raise ValueError(f"entre {self.min} et {self.max}")
            return int(n) if n.is_integer() else n
        if self.type == "liste":
            if str(v) not in [str(c[0]) for c in self.choix]:
                raise ValueError("un des choix proposés")
            return next(c[0] for c in self.choix if str(c[0]) == str(v))
        if not isinstance(v, str) or len(v) > 2000:
            raise ValueError("un texte de 2000 signes au plus")
        return v.strip()


@dataclass
class Section:
    id: str
    titre: str
    icone: str = "gear"
    groupe: str = "site"
    sous: str = ""
    intro: str = ""
    reglages: list[Reglage] = field(default_factory=list)
    libre: bool = False     # dessinée par le site lui-même (Commun.section(id, fonction) dans sa page)
    admin: bool = True      # réglages du site : admins (et hub) seulement, par défaut


@dataclass
class Menu:
    """Une page du site dans la barre commune (dessinée par le hub, charte 24)."""
    nom: str
    adresse: str
    icone: str = "dot"
    groupe: str = ""        # vide = liste principale ; sinon un titre (ex. « Outils ») au-dessus d'un groupe
    onglet: bool = False    # True = un des 3 onglets du bas sur téléphone (sinon les 3 premiers de la liste)
    page: str = ""          # le data-page de <body> qui allume ce menu (défaut : tiré de l'adresse)
    admin: bool = False     # montré aux admins seulement
    pastille: Callable[[], int] | None = None   # un nombre à côté du menu (ex. captures), lu à chaque contrat


def _page_de(adresse: str) -> str:
    """« / » → accueil ; « /films/12 » → films ; « /#bibliotheque » → bibliotheque (site à une seule page)."""
    chemin, _, ancre = adresse.split("?")[0].partition("#")
    chemin = chemin.strip("/")
    if not chemin and ancre.strip("/"):
        return ancre.strip("/").split("/")[0]
    return chemin.split("/")[0] if chemin else "accueil"


def _menu_contrat(m: "Menu") -> dict:
    d = {k: v for k, v in asdict(m).items() if k not in ("admin", "pastille") and v not in ("", False)}
    if m.pastille:
        try:
            n = int(m.pastille() or 0)
        except Exception:   # noqa: BLE001 (une pastille cassée ne casse pas la barre)
            n = 0
        if n:
            d["pastille"] = n
    return d


def _nb_parametres(f: Callable) -> int:
    import inspect
    try:
        return len([p for p in inspect.signature(f).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 1


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _type_image(octets: bytes) -> str:
    """Le type d'une photo d'après ses premiers octets (jamais d'après son nom)."""
    for debut, type_ in ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF8", "image/gif")):
        if octets.startswith(debut):
            return type_
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError("Photo illisible : JPEG, PNG, WebP ou GIF seulement.")


def _ecrire_atomique(chemin: Path, contenu: str) -> None:
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(contenu, encoding="utf-8")
    os.replace(tmp, chemin)


class Kit:
    def __init__(self, app, *, id: str, nom: str, donnees: str | os.PathLike = "donnees",  # noqa: A002
                 identite: str = "plusieurs", nouveautes: str = "nouveautes.json", icones: str = "",
                 couleur_fond: str = "#0b0f17", modules: dict | None = None, publics: tuple = ()):
        if identite not in ("seul", "plusieurs"):
            raise ValueError("identite : « seul » (Moi seul) ou « plusieurs » (Plusieurs personnes)")
        self.app, self.id, self.nom = app, id, nom
        self.identite_defaut = identite
        self.dossier = Path(os.environ.get("PASSERELLE_DONNEES") or donnees).resolve()
        self._icones_essai: dict[str, float] = {}
        self.dossier.mkdir(parents=True, exist_ok=True)
        racine = Path(app.root_path)
        self.fichier_nouveautes = (racine / nouveautes) if not os.path.isabs(nouveautes) else Path(nouveautes)
        self.dossier_icones = (racine / icones) if icones else racine / "static" / "icones"
        self.couleur_fond = couleur_fond
        self.publics = tuple(publics)
        self.sections: list[Section] = []
        self.menus: list[Menu] = []
        # Modules que le site SAIT faire, avec leurs options par défaut. Le hub les allume ou les coupe
        # (site.json) ; une option du hub passe avant celle d'ici. Aucune valeur bloquée.
        self.modules: dict[str, dict] = {m: {} for m in MODULES_COMMUNS if m != "donnees"}
        for m, opts in (modules or {}).items():
            if opts is False:
                self.modules.pop(m, None)
            else:
                self.modules[m] = dict(opts or {})
        self.outils: dict[str, dict] = {}
        # Pages ouvertes par l'action « verifier » de l'outil site (charte E14) : le site AJOUTE les siennes.
        self.parcours: list[str] = ["/", "/parametres", "/statut", "/manifest.webmanifest", "/sw.js",
                                    "/api/commun/contrat", "/api/commun/version"]
        self._exporter: Callable | None = None
        self._importer: Callable | None = None
        self.types: dict[str, TypeDonnees] = {}
        self._schema_pret = False
        self._verrou = threading.Lock()
        self._erreurs = collections.deque(maxlen=200)
        self._verrou_secours = threading.Lock()
        self._secours_essai: dict[str, float] = {}
        self._gzip: dict[str, tuple] = {}
        self._charger_erreurs()
        self._abonnes: dict[str, list[Callable]] = {}
        self._evenements = collections.deque(maxlen=200)
        self._charger_evenements()
        self._fil = threading.local()
        self.notifications: dict[str, Notification] = {}
        self.actions: dict[str, Action] = {}
        self._brancher()

    # ------------------------------------------------------------ déclarations du site
    def section(self, id: str, titre: str, **kw) -> Section:  # noqa: A002
        s = Section(id, titre, **kw)
        if any(x.id == id for x in self.sections):
            raise ValueError(f"Section « {id} » déjà déclarée")
        self.sections.append(s)
        return s

    def menu(self, nom: str, adresse: str, icone: str = "dot", **kw) -> Menu:
        """Ajoute une page dans la barre commune, dans l'ordre des appels. Le hub dessine toute la barre
        (menu de gauche, barre du haut, onglets du téléphone, « Plus », bas de barre) : le site ne la
        dessine plus. Paramètres et Se déconnecter sont déjà en bas : ne pas les déclarer. Une page d'aide à
        lui (« /aide ») se déclare : le bouton Aide du bas de barre l'ouvre au lieu de l'aide commune."""
        nom = (nom or "").strip()
        if not nom or len(nom) > 40:
            raise ValueError("menu : un nom de 1 à 40 signes")
        if not (adresse.startswith("/") and not adresse.startswith("//")) and not adresse.startswith("https://"):
            raise ValueError(f"menu « {nom} » : une adresse qui commence par / (ou https:// pour un lien externe)")
        if _page_de(adresse) in ("parametres", "reglages"):
            raise ValueError(f"menu « {nom} » : Paramètres est déjà en bas de la barre")
        if any(m.adresse == adresse for m in self.menus):
            raise ValueError(f"menu « {nom} » : adresse déjà déclarée")
        m = Menu(nom, adresse, icone or "dot", **kw)
        if not m.page:
            m.page = "" if adresse.startswith("https://") else _page_de(adresse)
        self.menus.append(m)
        return m

    def donnees(self, exporter: Callable[[], Any], importer: Callable[[Any, bool], str] | None = None,
                **options) -> None:
        """Module « Mes données » : exporter() rend les données ; importer(donnees, confirmer) rend
        l'aperçu (confirmer=False) puis fait l'import (confirmer=True) et rend un message."""
        self._exporter, self._importer = exporter, importer
        self.modules["donnees"] = {"import": importer is not None, **options}

    def type_donnees(self, nom: str, titre: str = "", champs: dict | list | None = None,
                     besoin: tuple | list = ()) -> TypeDonnees:
        """Déclare un type de données rangé par le kit (modules qui se parlent, brique 2) :

            notes = kit.type_donnees("note", "Notes", {"titre": "texte", "pour": "compte",
                                                       "etat": Champ("etat", "liste", choix=["à faire", "fait"])})
            notes.ajouter({"titre": "Pain", "pour": "lea@exemple.fr"})

        champs : {nom: type} ou {nom: Champ(...)} ou [Champ(...)] ; types : texte, nombre, date, oui_non,
        liste (choix=[...]), compte (une personne de kit.comptes())."""
        if not RE_NOM_DONNEE.fullmatch(nom) or nom in self.types:
            raise ValueError(f"Nom de type invalide ou déjà pris : {nom}")
        liste = []
        for k, c in (champs.items() if isinstance(champs, dict) else enumerate(champs or [])):
            if isinstance(c, Champ):
                liste.append(c if isinstance(k, int) or c.nom == k else Champ(k, c.type, c.titre, c.requis, c.choix))
            elif isinstance(c, dict):
                liste.append(Champ(k, **c))
            else:
                liste.append(Champ(k, str(c)))
        if not liste:
            raise ValueError(f"Le type « {nom} » a besoin d'au moins un champ")
        t = TypeDonnees(self, nom, titre or nom.capitalize(), liste, tuple(besoin))
        self.types[nom] = t
        return t

    def _registre(self) -> sqlite3.Connection:
        """La base du registre (registre.sqlite, dans le dossier des données : sauvegardée par le panel).
        À utiliser en « with » : la transaction est validée à la sortie."""
        db = sqlite3.connect(self.dossier / "registre.sqlite", timeout=15)
        db.row_factory = sqlite3.Row
        if not self._schema_pret:
            db.executescript(SCHEMA_REGISTRE)
            self._schema_pret = True
        return db

    def _emettre(self, evenement: str, donnee: dict, **autres) -> None:
        self.emettre(evenement, donnee)

    # ------------------------------------------------------------ événements (modules qui se parlent, 3)
    def sur(self, evenement: str, fonction: Callable | None = None):
        """Abonne une fonction à un événement : « tache.ajoute », « tache.* » (tout un type) ou « * ».

            @kit.sur("tache.ajoute")
            def prevenir(tache, evt): ...       # evt : {nom, quand, qui, via, donnee}

        La fonction reçoit la donnée (et l'événement si elle prend deux paramètres). Une erreur dans un
        abonné est notée dans le journal du site et n'empêche jamais l'action qui a émis l'événement."""
        if not RE_ABONNEMENT.fullmatch(evenement):
            raise ValueError(f"Événement invalide : {evenement} (type.quoi, type.* ou *)")

        def deco(f: Callable):
            self._abonnes.setdefault(evenement, []).append(f)
            return f
        return deco(fonction) if fonction is not None else deco

    def emettre(self, evenement: str, donnee: dict | None = None) -> dict:
        """Émet un événement (« type.quoi ») : il est noté dans le journal des événements, puis chaque abonné
        est appelé, dans l'ordre. Le registre émet tout seul <type>.ajoute, <type>.change, <type>.supprime."""
        if not RE_EVENEMENT.fullmatch(evenement):
            raise ValueError(f"Événement invalide : {evenement} (type.quoi)")
        donnee = dict(donnee or {})
        qui, via = "site", "site"
        if has_request_context():
            if self._hub():
                qui, via = "hub", g.get("_pk_via") or "hub"
            else:
                u = self.utilisateur()
                qui = "moi" if self.mode_identite() == "seul" else (u.email.lower() if u else "site")
                via = g.get("_pk_via") or "site"
        evt = {"nom": evenement, "quand": _maintenant_iso(), "qui": qui, "via": via, "donnee": donnee}
        self._noter_evenement(evt)
        profondeur = getattr(self._fil, "profondeur", 0)
        if profondeur >= PROFONDEUR_MAX:
            self.noter_erreur(f"Événement {evenement} : trop d'événements en chaîne, arrêt (boucle ?)")
            return evt
        type_ = evenement.split(".", 1)[0]
        abonnes = self._abonnes.get(evenement, []) + self._abonnes.get(f"{type_}.*", []) + self._abonnes.get("*", [])
        self._fil.profondeur = profondeur + 1
        try:
            for f in abonnes:
                try:
                    f(donnee, evt) if _nb_parametres(f) >= 2 else f(donnee)
                except Exception as e:  # noqa: BLE001 (un abonné ne casse jamais l'action)
                    self.noter_erreur(f"Événement {evenement} : {getattr(f, '__name__', 'abonné')} a échoué ({e})",
                                      traceback.format_exc())
        finally:
            self._fil.profondeur = profondeur
        return evt

    def _fichier_evenements(self) -> Path:
        return self.dossier / "evenements.jsonl"

    def _charger_evenements(self) -> None:
        try:
            for ligne in self._fichier_evenements().read_text(encoding="utf-8").splitlines()[-200:]:
                try:
                    self._evenements.append(json.loads(ligne))
                except ValueError:
                    pass
        except OSError:
            pass

    def _noter_evenement(self, evt: dict) -> None:
        """Le journal garde le nom, qui, par où, et seulement le numéro et le type de la donnée (pas son contenu)."""
        d = evt["donnee"]
        trace = {"nom": evt["nom"], "quand": evt["quand"], "qui": evt["qui"], "via": evt["via"]}
        for k in ("id", "type", "action"):
            if isinstance(d.get(k), (int, str)):
                trace[k] = d[k] if isinstance(d[k], int) else str(d[k])[:60]
        with self._verrou:
            self._evenements.append(trace)
            try:
                _ecrire_atomique(self._fichier_evenements(),
                                 "\n".join(json.dumps(x, ensure_ascii=False) for x in self._evenements) + "\n")
            except OSError:
                pass

    def evenements(self) -> list[dict]:
        """Les derniers événements, les plus récents d'abord (Journal du site, fiche du hub)."""
        return list(reversed(self._evenements))[:50]

    # ------------------------------------------------------------ BotPanel (module à la carte)
    def prefixe_botpanel(self) -> str:
        """Le début de chaque slug de ce site (« essai »), pour ne jamais se mélanger avec un autre site."""
        sj = self.site_json() or {}
        return re.sub(r"[^a-z0-9]+", "_", str(sj.get("site") or self.id).lower()).strip("_") or "site"

    def slug_botpanel(self, slug: str) -> str:
        return f"{self.prefixe_botpanel()}_{slug}"

    def notification(self, slug: str, titre: str, variables: dict | None = None, sur: str = "",
                     message: str = "", boutons: list | tuple = (), champs: list | tuple = ()) -> Notification:
        """Déclare une notification BotPanel (module à la carte « botpanel ») :

            kit.notification("tache_ajoutee", "Nouvelle tâche", sur="tache.ajoute",
                             variables={"titre": "Titre de la tâche", "pour": "Personne concernée"},
                             boutons=[("Marquer faite", "tache_faite")],
                             champs=[("Pour", "{var:pour}"), ("Numéro", "{var:id}")])

        champs : les champs de l'embed Discord (BotPanel → « Champs »), (nom, valeur) ou (nom, valeur, en_ligne) ;
        en ligne par défaut (côte à côte).

        sur : un événement qui l'envoie toute seule, avec les champs de la donnée du même nom que les
        variables (un champ « compte » donne le nom de la personne). Sinon : kit.notifier(slug, **variables).
        Paramètres → BotPanel montre le slug complet, les variables, le message proposé, et si elle existe."""
        if not RE_SLUG.fullmatch(slug) or slug in self.notifications:
            raise ValueError(f"Slug de notification invalide ou déjà pris : {slug}")
        variables = {str(k): str(v) for k, v in (variables or {}).items()}
        for k in variables:
            if not RE_NOM_DONNEE.fullmatch(k):
                raise ValueError(f"Nom de variable invalide : {k}")
        liste = []
        for c in champs:
            if not isinstance(c, (list, tuple)) or len(c) not in (2, 3) or not str(c[0]).strip():
                raise ValueError("champs : [(nom, valeur)] ou [(nom, valeur, en_ligne)]")
            liste.append([str(c[0]), str(c[1]), bool(c[2]) if len(c) == 3 else True])
        if len(liste) > 25:
            raise ValueError("champs : 25 au plus (limite de Discord)")
        n = Notification(slug, titre, variables, sur, message, [list(b) for b in boutons], liste)
        for b in n.boutons:
            if len(b) != 2 or not RE_SLUG.fullmatch(str(b[1])):
                raise ValueError("boutons : [(libellé, action déclarée avec kit.action)]")
        self.notifications[slug] = n
        if sur:
            def envoyer(donnee, evt, n=n):
                self.notifier(n.slug, **self._variables_de(n, donnee, evt))
            envoyer.__name__ = f"botpanel_{slug}"
            self.sur(sur, envoyer)
        return n

    def _variables_de(self, n: Notification, donnee: dict, evt: dict) -> dict:
        out = {}
        champs_compte = {c.nom for t in self.types.values() for c in t.champs if c.type == "compte"}
        for k in n.variables:
            v = donnee.get(k)
            if k in champs_compte and isinstance(v, str):
                c = self.compte(v)
                v = c["nom"] if c else v
            elif k == "site":
                v = self.nom
            elif k == "qui" and v is None:
                v = evt.get("qui")
            out[k] = "" if v is None else ("oui" if v is True else "non" if v is False else v)
        return out

    def notifier(self, slug: str, attendre: bool = False, **variables) -> bool | tuple[bool, str]:
        """Envoie une notification déclarée, par le hub puis BotPanel. Sans effet si le module est coupé.
        Par défaut l'envoi part en arrière-plan (rend True) ; attendre=True rend (ok, message)."""
        if slug not in self.notifications:
            raise ValueError(f"Notification non déclarée : {slug} (kit.notification)")
        if not self.actif("botpanel"):
            return (False, "Le module BotPanel est coupé pour ce site.") if attendre else False
        corps = {"slug": self.slug_botpanel(slug), "vars": {str(k): str(v)[:1000] for k, v in variables.items()}}
        if not attendre:
            threading.Thread(target=self._appeler_hub, args=("POST", "/api/site/v1/botpanel/notifier", corps),
                             daemon=True).start()
            return True
        code, d = self._appeler_hub("POST", "/api/site/v1/botpanel/notifier", corps)
        return code == 200, str(d.get("message") or d.get("erreur") or "")

    def ia(self, consigne: str, texte: str = "", images: list | None = None, schema: dict | None = None,
           usage: str = "") -> dict:
        """Une petite demande à Claude, par le hub (il garde la clé et compte la dépense) :

            r = kit.ia("Donne le total et la date de ce ticket.", images=[photo], usage="lire un ticket",
                       schema={"type": "object", "properties": {"total": {"type": "number"}, "date": {"type": "string"}},
                               "required": ["total", "date"], "additionalProperties": False})
            if r["ok"]: r["donnees"]["total"]          # sans schema : r["texte"]
            else: r["message"]                         # à montrer à la personne ; r["raison"] pour le code

        images : octets (bytes) de photos JPEG, PNG, WebP ou GIF, 5 au plus, 3,5 Mo chacune. La réponse peut prendre
        plus d'une minute : montre une attente. Ne lève pas d'erreur si l'IA ne répond pas."""
        corps = {"consigne": consigne, "texte": texte, "usage": usage, "schema": schema,
                 "images": [{"type": _type_image(i), "donnees": base64.b64encode(i).decode()} for i in images or []]}
        code, d = self._appeler_hub("POST", "/api/site/v1/ia", corps, delai=100)
        ok = code == 200 and bool(d.get("ok"))
        return {"ok": ok, "texte": str(d.get("texte") or ""), "donnees": d.get("donnees"),
                "raison": "" if ok else str(d.get("raison") or "erreur"),
                "message": "" if ok else str(d.get("message") or d.get("erreur") or "L'IA n'a pas répondu.")}

    def action(self, nom: str, titre: str, donnees: dict | None = None):
        """Déclare une action que BotPanel peut lancer (bouton d'une notification, commande), par le hub :

            @kit.action("tache_faite", "Marquer la tâche faite", donnees={"id": "Numéro de la tâche"})
            def faite(d, qui):
                taches.changer(d["id"], {"faite": True})
                return "Tâche marquée faite"

        d : les données envoyées par BotPanel (textes) ; qui : le nom Discord de la personne qui a cliqué.
        Le texte rendu s'affiche dans Discord. ErreurOutil("…") pour un refus lisible."""
        if not RE_SLUG.fullmatch(nom) or nom in self.actions:
            raise ValueError(f"Nom d'action invalide ou déjà pris : {nom}")

        def deco(f: Callable):
            self.actions[nom] = Action(nom, titre, {str(k): str(v) for k, v in (donnees or {}).items()}, f)
            return f
        return deco

    def _adresse_action(self, nom: str) -> str:
        hub = str((self.site_json() or {}).get("hub") or "").rstrip("/")
        return f"{hub}/api/botpanel/action/{self.prefixe_botpanel()}/{nom}"

    def _quand(self, sur: str) -> str:
        """Quand la notification part, en une phrase simple (montrée dans la bulle « ? »)."""
        if not sur:
            return "Envoyée par le site quand il en a besoin."
        type_, _, quoi = sur.partition(".")
        mots = {"ajoute": "ajout", "change": "changement", "supprime": "suppression"}
        t = self.types.get(type_)
        if t and quoi in mots:
            return f"Part toute seule à chaque {mots[quoi]} dans « {t.titre} »."
        return f"Part toute seule à chaque événement « {sur} »."

    def fiches_botpanel(self) -> dict:
        """Ce que montre Paramètres → BotPanel : chaque notification (slug complet, variables, message
        proposé, boutons) et chaque action (adresse du webhook, données à envoyer)."""
        notifs = []
        for n in self.notifications.values():
            message = n.message or "\n".join(f"{v} : {{var:{k}}}" for k, v in n.variables.items()) or n.titre
            boutons = []
            for libelle, act in n.boutons:
                a = self.actions.get(act)
                boutons.append({"libelle": libelle, "action": act, "url": self._adresse_action(act),
                                "donnees": {k: f"{{var:{k}}}" for k in (a.donnees if a else {})}})
            notifs.append({"slug": self.slug_botpanel(n.slug), "court": n.slug, "titre": n.titre, "sur": n.sur,
                           "quand": self._quand(n.sur),
                           "message": message, "boutons": boutons, "pied": self.nom,
                           "champs": [{"nom": c[0], "valeur": c[1], "en_ligne": c[2]} for c in n.champs],
                           "variables": [{"nom": k, "texte": v} for k, v in n.variables.items()]})
        actions = [{"nom": a.nom, "titre": a.titre, "url": self._adresse_action(a.nom),
                    "donnees": [{"nom": k, "texte": v} for k, v in a.donnees.items()],
                    "modele": {k: f"{{var:{k}}}" for k in a.donnees}} for a in self.actions.values()]
        return {"actif": self.actif("botpanel"), "prefixe": self.prefixe_botpanel(),
                "notifications": notifs, "actions": actions}

    def _lancer_action(self, nom: str, donnees: Any, qui: str) -> tuple[int, dict]:
        a = self.actions.get(nom)
        if a is None or not self.actif("botpanel"):
            return 404, {"ok": False, "message": "Action inconnue sur ce site."}
        donnees = donnees if isinstance(donnees, dict) else {}
        d = {k: str(donnees.get(k, "")) for k in a.donnees}
        g._pk_via = "botpanel"
        try:
            texte = a.fonction(d, qui) if a.fonction else ""
        except ErreurOutil as e:
            return 200, {"ok": False, "message": f"❌ {e}"}
        self.emettre("botpanel.action", {"action": nom})
        return 200, {"ok": True, "message": str(texte or f"{a.titre} : fait.")[:1500]}

    def _exporter_registre(self) -> dict:
        return {nom: t.tout() for nom, t in self.types.items()}

    def _importer_registre(self, registre: Any, confirmer: bool) -> str:
        if not isinstance(registre, dict):
            raise ValueError("Le registre du fichier est illisible.")
        a_faire = {}
        for nom, lignes in registre.items():
            t = self.types.get(nom)
            if t is None or not isinstance(lignes, list):
                continue
            propres = []
            for d in lignes:
                if not isinstance(d, dict):
                    continue
                try:
                    v = t._valider({c.nom: d.get(c.nom) for c in t.champs if c.nom in d}, souple=True)
                except ErreurDonnees as e:
                    raise ValueError(f"{t.titre} n° {d.get('id')} : {e}") from None
                propres.append((d, v))
            a_faire[nom] = propres
        resume = ", ".join(f"{len(l)} {self.types[n].titre.lower()}" for n, l in a_faire.items()) or "rien"
        if not confirmer:
            return f"Remplacer par : {resume}."
        t0 = _maintenant_iso()
        with self._registre() as db:
            for nom, lignes in a_faire.items():
                db.execute("DELETE FROM registre WHERE type = ?", (nom,))
                for d, v in lignes:
                    db.execute("INSERT INTO registre (type, proprietaire, auteur, via, cree, modifie, valeurs) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?)",
                               (nom, str(d.get("proprietaire") or "moi")[:200], str(d.get("auteur") or "import")[:200],
                                str(d.get("via") or "import")[:20], str(d.get("cree") or t0)[:40],
                                str(d.get("modifie") or t0)[:40], json.dumps(v, ensure_ascii=False)))
        return f"Importé : {resume}."

    def _outil_donnees(self, action: str = "", type: str = "", id: int | None = None,  # noqa: A002
                       filtres: dict | None = None) -> Any:
        """L'outil Claude « donnees » (lecture seule), avec les droits de la personne qui a branché Claude."""
        if action == "types":
            return {"types": [t.schema() for t in self.types.values()]}
        t = self.types.get(type)
        if t is None:
            raise ErreurOutil(f"Type inconnu : {type or '(vide)'}. Types : {', '.join(self.types) or 'aucun'}.")
        if action == "liste":
            return {"type": t.nom, "donnees": t.liste(**(filtres if isinstance(filtres, dict) else {}))}
        if action == "lire":
            d = t.lire(id)
            if d is None:
                raise ErreurOutil(f"{t.titre} n° {id} : introuvable.")
            return d
        raise ErreurOutil("Action inconnue : types, liste ou lire.")

    # ------------------------------------------------------------ site.json et modules
    def site_json(self) -> dict | None:
        return pa.site_json()

    def module(self, m: str) -> dict | None:
        """{"actif": bool, "options": {...}} pour un module que le site sait faire, sinon None.
        Sans site.json (site pas encore branché) : tout ce que le site sait faire est allumé."""
        if m not in self.modules:
            return None
        sj = self.site_json() or {}
        venu = (sj.get("modules") or {}).get(m) if isinstance(sj.get("modules"), dict) else None
        options = dict(self.modules[m])
        actif = True
        if isinstance(venu, dict):
            if m in MODULES_A_LA_CARTE:
                actif = bool(venu.get("actif", True))
            if isinstance(venu.get("options"), dict):
                options.update(venu["options"])
        return {"actif": actif, "options": options}

    def empreinte_etat(self) -> str:
        """Change quand un module est allumé ou coupé, ou que l'identité change : les pages ouvertes se
        rechargent alors toutes seules (Veille de l'interface commune)."""
        etat = {"modules": {m: self.module(m) for m in sorted(self.modules)}, "identite": self.mode_identite(),
                "maintenance": bool(self.maintenance().get("actif"))}
        return hashlib.sha256(json.dumps(etat, sort_keys=True, default=str).encode()).hexdigest()[:12]

    def actif(self, m: str) -> bool:
        x = self.module(m)
        return bool(x and x["actif"])

    def mode_identite(self) -> str:
        x = self.module("identite")
        mode = (x or {}).get("options", {}).get("mode", self.identite_defaut) if x and x["actif"] else "seul"
        return mode if mode in ("seul", "plusieurs") else self.identite_defaut

    def groupe_admins(self) -> str:
        sj = self.site_json() or {}
        g_ = (sj.get("groupes") or {}).get("admins") if isinstance(sj.get("groupes"), dict) else None
        return g_ or os.environ.get("PASSERELLE_GROUPE_ADMINS", "authentik Admins")

    # ------------------------------------------------------------ comptes du site (modules qui se parlent, 1)
    def comptes(self, groupe: str | None = None) -> list[dict]:
        """Les personnes qui peuvent ouvrir ce site, venues d'Authentik par le hub (site.json « comptes ») :
        [{id, nom, email, groupes, admin}], id = e-mail en minuscules (comme proprietaire()). Pour CHOISIR une
        personne, jamais pour entrer. En « Moi seul » : une seule entrée, « moi ». groupe= : ce groupe seulement."""
        if self.mode_identite() == "seul":
            return [dict(MOI)]
        sj = self.site_json() or {}
        out = []
        liste = sj.get("comptes") if isinstance(sj.get("comptes"), list) else []
        for c in liste:
            if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not c["id"]:
                continue
            gs = [str(x) for x in c.get("groupes") or [] if isinstance(x, str)]
            if groupe and groupe not in gs:
                continue
            out.append({"id": c["id"].lower(), "nom": str(c.get("nom") or c["id"]), "email": str(c.get("email") or ""),
                        "groupes": gs, "admin": bool(c.get("admin"))})
        return out

    def compte(self, ident: str) -> dict | None:
        """Une personne du site par son id (e-mail, ou « moi »), sinon None."""
        ident = str(ident or "").strip().lower()
        return next((c for c in self.comptes() if c["id"] == ident), None)

    def maintenance(self) -> dict:
        sj = self.site_json() or {}
        m = sj.get("maintenance") if isinstance(sj.get("maintenance"), dict) else {}
        return {"actif": bool(m.get("actif")), "message": str(m.get("message") or ""), "fin": m.get("fin")}

    def version(self) -> str:
        try:
            l = json.loads(self.fichier_nouveautes.read_text(encoding="utf-8"))
            return str(l[0].get("version") or "") if isinstance(l, list) and l else ""
        except (OSError, ValueError, AttributeError):
            return ""

    # ------------------------------------------------------------ qui appelle
    def _hub(self) -> bool:
        """Le hub, avec le jeton du site (Authorization: Bearer), comparé à temps constant."""
        if "_pk_hub" not in g:
            auth = request.headers.get("Authorization", "")
            jeton = str((self.site_json() or {}).get("jeton") or "")
            g._pk_hub = bool(len(jeton) >= 20 and auth.startswith("Bearer ")
                             and hmac.compare_digest(auth[7:].strip().encode(), jeton.encode()))
        return g._pk_hub

    def utilisateur(self) -> pa.Utilisateur | None:
        """La personne connectée (clé du site vérifiée), ou None."""
        if "_pk_u" not in g:
            g._pk_u = pa.lire_utilisateur(request.headers)
        return g._pk_u

    def est_admin(self) -> bool:
        u = self.utilisateur()
        return bool(u and self.groupe_admins() in u.groupes)

    def proprietaire(self) -> str:
        """À qui sont les données : « moi » en mode Moi seul, l'adresse de la personne sinon."""
        u = self.utilisateur()
        if self.mode_identite() == "seul" or u is None:
            return "moi"
        return u.email.lower()

    def moi(self) -> dict | None:
        u = self.utilisateur()
        if u is None:
            return None
        if self.mode_identite() == "seul":
            # Moi seul : le site ne se sert pas de qui est connecté (ni Mon compte, ni données par personne).
            return {"email": "", "nom": "", "admin": self.est_admin(), "seul": True}
        return {"email": u.email, "nom": u.nom, "admin": self.est_admin(), "seul": False}

    # ------------------------------------------------------------ réglages
    def _fichier_reglages(self) -> Path:
        return self.dossier / "reglages.json"

    def _reglages_enregistres(self) -> dict:
        try:
            d = json.loads(self._fichier_reglages().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _tous_reglages(self) -> dict[str, Reglage]:
        return {r.cle: r for s in self.sections for r in s.reglages}

    def reglage(self, cle: str) -> Any:
        """Enregistré (Paramètres, depuis le site ou le hub) > .env (CLE en majuscules) > défaut."""
        r = self._tous_reglages().get(cle)
        if r is None:
            raise KeyError(cle)
        enr = self._reglages_enregistres()
        if cle in enr:
            return enr[cle]
        env = os.environ.get(cle.upper())
        if env is not None:
            try:
                return r.lire_texte(env)
            except ValueError:
                pass
        return r.defaut

    def valeurs(self, admin: bool = True) -> dict:
        return {r.cle: self.reglage(r.cle) for s in self.sections if admin or not s.admin for r in s.reglages}

    def enregistrer(self, changes: dict) -> dict:
        """Vérifie puis enregistre ; ValueError (message lisible) si un réglage est refusé."""
        tous = self._tous_reglages()
        propres = {}
        for cle, v in changes.items():
            r = tous.get(cle)
            if r is None:
                raise ValueError(f"Réglage inconnu : {cle}")
            try:
                propres[cle] = r.verifier(v)
            except ValueError as e:
                raise ValueError(f"{r.phrase} : {e}") from None
        with self._verrou:
            enr = self._reglages_enregistres()
            enr.update(propres)
            _ecrire_atomique(self._fichier_reglages(), json.dumps(enr, ensure_ascii=False, indent=1))
        return propres

    # ------------------------------------------------------------ erreurs (Journal et erreurs, /statut)
    def _fichier_erreurs(self) -> Path:
        return self.dossier / "erreurs.jsonl"

    def _charger_erreurs(self) -> None:
        try:
            for ligne in self._fichier_erreurs().read_text(encoding="utf-8").splitlines()[-200:]:
                try:
                    self._erreurs.append(json.loads(ligne))
                except ValueError:
                    pass
        except OSError:
            pass

    def noter_erreur(self, message: str, detail: str = "", chemin: str = "") -> None:
        e = {"quand": _maintenant_iso(), "t": time.time(), "message": message[:500], "detail": detail[-4000:],
             "chemin": chemin[:200], "version": self.version()}
        with self._verrou:
            self._erreurs.append(e)
            try:
                _ecrire_atomique(self._fichier_erreurs(),
                                 "\n".join(json.dumps(x, ensure_ascii=False) for x in self._erreurs) + "\n")
            except OSError:
                pass

    def erreurs(self) -> list[dict]:
        return list(reversed(self._erreurs))[:50]

    # ------------------------------------------------------------ relais vers le hub
    def _relayer(self, methode: str, chemin: str, corps: dict | None = None) -> tuple[int, dict]:
        """Au nom de la personne connectée (le hub lit qui dans X-Passerelle-Pour)."""
        u = self.utilisateur()
        if u is None:
            return 503, {"ok": False, "erreur": "La Passerelle n'est pas branchée à ce site."}
        return self._appeler_hub(methode, chemin, corps, u)

    def _appeler_hub(self, methode: str, chemin: str, corps: dict | None = None,
                     u: pa.Utilisateur | None = None, delai: float = 4) -> tuple[int, dict]:
        """Le site parle au hub avec son jeton (site.json) ; u : la personne pour qui, si besoin."""
        sj = self.site_json() or {}
        hub, jeton = str(sj.get("hub") or ""), str(sj.get("jeton") or "")
        if not hub.startswith(("https://", "http://127.0.0.1", "http://localhost")) or not jeton:
            return 503, {"ok": False, "erreur": "La Passerelle n'est pas branchée à ce site."}
        entetes = {"Authorization": f"Bearer {jeton}", "Content-Type": "application/json",
                   "Accept": "application/json", "User-Agent": f"passerelle-kit/{VERSION_KIT}"}
        if u is not None:
            entetes.update({"X-Passerelle-Pour": u.email, "X-Passerelle-Groupes": "|".join(u.groupes)})
        req = urllib.request.Request(hub.rstrip("/") + chemin, method=methode,
                                     data=json.dumps(corps).encode() if corps is not None else None,
                                     headers=entetes)
        try:
            with urllib.request.urlopen(req, timeout=delai) as r:   # noqa: S310 (adresse du hub, de site.json)
                return r.status, json.loads(r.read(1 << 20) or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read(1 << 16) or b"{}")
            except ValueError:
                return e.code, {"ok": False, "erreur": f"La Passerelle a répondu {e.code}."}
        except (OSError, ValueError):
            return 502, {"ok": False, "erreur": "La Passerelle ne répond pas."}

    # ------------------------------------------------------------ contrat
    def contrat(self) -> dict:
        hub = self._hub()
        admin = hub or self.est_admin()
        sj = self.site_json() or {}
        sections = []
        for s in self.sections:
            if s.admin and not admin:
                continue
            d = asdict(s)
            d["reglages"] = [{k: v for k, v in asdict(r).items() if v not in (None, "", [])} | {"defaut": r.defaut}
                             for r in s.reglages]
            sections.append(d)
        return {
            "ok": True, "format": 1, "kit": VERSION_KIT,
            "site": {"id": str(sj.get("site") or self.id), "nom": self.nom, "version": self.version(),
                     "hub": str(sj.get("hub") or "")},
            "moi": None if hub else self.moi(),
            "identite": {"mode": self.mode_identite()},
            "modules": {m: self.module(m) for m in self.modules},
            "sections": sections,
            "valeurs": self.valeurs(admin=admin),
            "maintenance": self.maintenance(),
            "types": [t.schema() for t in self.types.values()],
            "botpanel": {"notifications": len(self.notifications), "actions": len(self.actions)},
            "mcp": {"capacites": self.capacites_mcp()},
            "menus": [_menu_contrat(m) for m in self.menus if admin or not m.admin],
        }

    # ------------------------------------------------------------ pages d'attente
    def _page(self, titre: str, texte: str, statut: int) -> Response:
        html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{escape(titre)} · {escape(self.nom)}</title>
<link rel="stylesheet" href="/commun/v1/commun.css"><script src="/commun/v1/commun.js"></script></head>
<body><main class="cm-attente"><div class="carte"><svg class="i s22 acc" aria-hidden="true"><use href="/commun/v1/icones.svg#i-wrench"/></svg>
<h1>{escape(titre)}</h1><p>{escape(texte)}</p></div></main></body></html>"""
        return Response(html, status=statut, mimetype="text/html", headers={"Retry-After": "120", "Cache-Control": "no-store"})

    # ------------------------------------------------------------ branchement Flask
    def _public(self, chemin: str) -> bool:
        if chemin in ("/sante", "/statut", "/manifest.webmanifest", "/sw.js", "/favicon.ico", "/apple-touch-icon.png"):
            return True
        if chemin.startswith("/commun/") or re.fullmatch(r"/icone-(192|512|maskable)\.png", chemin):
            return True
        if chemin in PUBLICS_MCP or chemin.startswith("/.well-known/oauth-protected-resource/"):
            return True
        return any(chemin == p or chemin.startswith(p.rstrip("/") + "/") for p in self.publics)

    def _brancher(self) -> None:
        app, kit = self.app, self

        def refus(code: int, texte: str):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "erreur": texte}), code
            return kit._page("Accès refusé" if code != 401 else "Connexion requise", texte, code)

        @app.before_request
        def _garde():
            chemin = request.path
            if kit._public(chemin):
                return None
            hub = chemin.startswith("/api/commun/") and kit._hub()
            if not hub and kit.utilisateur() is None:
                return refus(401, "Passe par la Passerelle pour ouvrir ce site.")
            if request.method not in ("GET", "HEAD", "OPTIONS") and chemin.startswith("/api/commun/") \
                    and not hub and request.headers.get("X-Site") != "1":
                return refus(403, "Appel refusé (en-tête X-Site manquant).")
            mt = kit.maintenance()
            if mt["actif"] and kit.actif("maintenance") and not hub and not kit.est_admin():
                if chemin.startswith("/api/"):
                    return jsonify({"ok": False, "erreur": "Maintenance en cours.", "maintenance": mt}), 503
                return kit._page("Maintenance en cours", mt["message"] or "Le site revient très vite.", 503)
            return None

        @app.errorhandler(Exception)
        def _erreur(e):
            if isinstance(e, HTTPException):
                return e
            kit.noter_erreur(f"{type(e).__name__} : {e}", traceback.format_exc(), request.path)
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "erreur": "Erreur du site : elle est notée dans le journal."}), 500
            return kit._page("Oups", "Une erreur est arrivée. Elle est notée dans le journal du site.", 500)

        def hub_ou_admin(f):
            @wraps(f)
            def emballe(*a, **kw):
                if not (kit._hub() or kit.est_admin()):
                    return refus(403, "Réservé aux administrateurs.")
                return f(*a, **kw)
            return emballe

        def regle(chemin, nom, f, methodes=("GET",)):
            app.add_url_rule(chemin, f"passerelle_{nom}", f, methods=list(methodes))

        # --- ancienne adresse de la page Paramètres (charte C1)
        regle("/reglages", "reglages_ancienne", lambda: redirect("/parametres", 301))

        # --- santé et statut (le hub, par l'adresse locale)
        regle("/sante", "sante", lambda: Response("ok", mimetype="text/plain"))

        def statut():
            limite = time.time() - 3600
            problemes = []
            if kit.site_json() is not None and not pa.cles_acceptees():
                # site.json illisible ou agent coupé : le site repasse sur PASSERELLE_CLE ; sans elle, personne n'entre.
                problemes.append("Aucune clé d'entrée (agent coupé et pas de PASSERELLE_CLE) : personne n'entre")
            if kit.dossier_interface("v1") is None:
                problemes.append("Interface commune introuvable (pas d'agent, hub injoignable)")
            return jsonify({"ok": not problemes, "version": kit.version(), "maintenance": kit.maintenance()["actif"],
                            "problemes": problemes, "erreurs_1h": sum(1 for e in kit._erreurs if e.get("t", 0) > limite)})
        regle("/statut", "statut", statut)

        # --- contrat, version, réglages
        regle("/api/commun/contrat", "contrat", lambda: jsonify(kit.contrat()))
        regle("/api/commun/version", "version", lambda: jsonify({"ok": True, "version": kit.version(),
                                                                 "commun": kit.commun_copie(), "etat": kit.empreinte_etat()}))

        @hub_ou_admin
        def reglages():
            if request.method == "GET":
                return jsonify({"ok": True, "valeurs": kit.valeurs()})
            corps = request.get_json(silent=True) or {}
            changes = corps.get("valeurs") if isinstance(corps.get("valeurs"), dict) else None
            if not changes:
                return jsonify({"ok": False, "erreur": "Aucun réglage reçu."}), 422
            try:
                kit.enregistrer(changes)
            except ValueError as e:
                return jsonify({"ok": False, "erreur": str(e)}), 422
            return jsonify({"ok": True, "valeurs": kit.valeurs()})
        regle("/api/commun/reglages", "reglages", reglages, ("GET", "PUT"))

        # --- relais vers la Passerelle (compte de la personne)
        def apparence():
            if kit.utilisateur() is None or not kit.actif("apparence"):
                return jsonify({"ok": False, "erreur": "Personne connectée requise."}), 403
            if request.method == "GET":
                code, d = kit._relayer("GET", "/api/site/v1/apparence")
            else:
                code, d = kit._relayer("PUT", "/api/site/v1/apparence", request.get_json(silent=True) or {})
            return jsonify(d), code
        regle("/api/commun/apparence", "apparence", apparence, ("GET", "PUT"))

        def mes_sites():
            if kit.utilisateur() is None:
                return jsonify({"ok": False, "erreur": "Personne connectée requise."}), 403
            code, d = kit._relayer("GET", "/api/site/v1/mes-sites")
            return jsonify(d), code
        regle("/api/commun/mes-sites", "mes_sites", mes_sites)

        def comptes():
            if kit.utilisateur() is None and not kit._hub():
                return jsonify({"ok": False, "erreur": "Personne connectée requise."}), 403
            return jsonify({"ok": True, "comptes": [{k: c[k] for k in ("id", "nom", "groupes", "admin")}
                                                    for c in kit.comptes(request.args.get("groupe") or None)]})
        regle("/api/commun/comptes", "comptes", comptes)

        # --- erreurs et nouveautés
        regle("/api/commun/erreurs", "erreurs", hub_ou_admin(lambda: jsonify({"ok": True, "erreurs": kit.erreurs()})))

        def nouveautes():
            try:
                l = json.loads(kit.fichier_nouveautes.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                l = []
            return jsonify({"ok": True, "nouveautes": l if isinstance(l, list) else []})
        regle("/api/commun/nouveautes", "nouveautes", nouveautes)

        # --- événements (modules qui se parlent, 3)
        regle("/api/commun/evenements", "evenements",
              hub_ou_admin(lambda: jsonify({"ok": True, "evenements": kit.evenements()})))

        # --- BotPanel (module à la carte) : fiches, essai, création, actions lancées par le hub
        @hub_ou_admin
        def botpanel():
            f = kit.fiches_botpanel()
            if f["actif"] and not kit._hub() and (f["notifications"] or f["actions"]):
                code, d = kit._appeler_hub("GET", "/api/site/v1/botpanel/existe")
                f["existe"] = d.get("slugs") if code == 200 else None
                f["botpanel"] = "" if code == 200 else str(d.get("message") or d.get("erreur") or "BotPanel injoignable.")
            return jsonify({"ok": True, **f})
        regle("/api/commun/botpanel", "botpanel", botpanel)

        def personne_admin():
            return kit.utilisateur() is not None and kit.est_admin()

        def botpanel_essai():
            if not personne_admin():
                return refus(403, "Réservé aux administrateurs.")
            slug = str((request.get_json(silent=True) or {}).get("slug") or "")
            n = next((x for x in kit.notifications.values() if kit.slug_botpanel(x.slug) == slug), None)
            if n is None:
                return jsonify({"ok": False, "erreur": "Notification inconnue."}), 404
            ok, texte = kit.notifier(n.slug, attendre=True, **{k: f"({v})" for k, v in n.variables.items()})
            if not ok:
                return jsonify({"ok": False, "erreur": texte or "Pas envoyée."}), 502
            return jsonify({"ok": True, "message": f"« {slug} » est partie : regarde Discord."})
        regle("/api/commun/botpanel/essai", "botpanel_essai", botpanel_essai, ("POST",))

        def botpanel_essai_action():
            if not personne_admin():
                return refus(403, "Réservé aux administrateurs.")
            corps = request.get_json(silent=True) or {}
            u = kit.utilisateur()
            code, d = kit._lancer_action(str(corps.get("action") or ""), corps.get("donnees"),
                                         f"essai ({u.nom or u.email})")
            return jsonify({**d, "ok": d.get("ok", False) and code == 200}), code
        regle("/api/commun/botpanel/essai-action", "botpanel_essai_action", botpanel_essai_action, ("POST",))

        # --- Mise à jour du site, depuis ses propres Paramètres (comme depuis le panel) : le hub donne l'ordre à l'agent.
        def maj_etat():
            if not personne_admin():
                return refus(403, "Réservé aux administrateurs.")
            code, d = kit._relayer("GET", "/api/site/v1/maj")
            return jsonify(d), code
        regle("/api/commun/maj", "maj_etat", maj_etat)

        def maj_agir(action):
            if not personne_admin():
                return refus(403, "Réservé aux administrateurs.")
            if action not in ("mettre_a_jour", "revenir"):
                return refus(404, "Action inconnue.")
            code, d = kit._relayer("POST", "/api/site/v1/ordres", {"action": action, "via": "site"})
            return jsonify(d), code
        regle("/api/commun/maj/<action>", "maj_agir", maj_agir, ("POST",))

        def botpanel_action(nom):
            if not kit._hub():
                return refus(403, "Seule la Passerelle lance une action BotPanel.")
            corps = request.get_json(silent=True) or {}
            code, d = kit._lancer_action(nom, corps.get("donnees"), str(corps.get("qui") or "BotPanel")[:80])
            return jsonify(d), code
        regle("/api/commun/botpanel/action/<nom>", "botpanel_action", botpanel_action, ("POST",))

        # --- Mes données (format commun <site>-export/1)
        @hub_ou_admin
        def exporter():
            if not kit.actif("donnees") or (kit._exporter is None and not kit.types):
                return refus(404, "Mes données est coupé pour ce site.")
            corps = {"format": f"{kit.id}-export/1", "site": kit.id, "version": kit.version(),
                     "date": _maintenant_iso(), "donnees": kit._exporter() if kit._exporter else {}}
            if kit.types:
                corps["registre"] = kit._exporter_registre()
            nom = f"{kit.id}-export-{datetime.now().strftime('%Y-%m-%d')}.json"
            return Response(json.dumps(corps, ensure_ascii=False, indent=1), mimetype="application/json",
                            headers={"Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "no-store"})
        regle("/api/commun/donnees/export", "exporter", exporter)

        @hub_ou_admin
        def importer():
            m = kit.module("donnees")
            if not m or not m["actif"] or (kit._importer is None and not kit.types) or m["options"].get("import") is False:
                return jsonify({"ok": False, "erreur": "L'import est coupé pour ce site."}), 403
            corps = request.get_json(silent=True) or {}
            d = corps.get("donnees")
            if not isinstance(d, dict) or d.get("format") != f"{kit.id}-export/1":
                return jsonify({"ok": False, "erreur": f"Ce fichier n'est pas un export de {kit.nom}."}), 422
            confirmer = corps.get("confirmer") is True
            try:
                textes = []
                if kit.types and "registre" in d:
                    textes.append(kit._importer_registre(d["registre"], False))   # tout vérifier avant d'écrire
                if kit._importer is not None:
                    textes.append(kit._importer(d.get("donnees"), confirmer) or ("Import fait." if confirmer else ""))
                if confirmer and kit.types and "registre" in d:
                    textes[0] = kit._importer_registre(d["registre"], True)
                texte = " ".join(t for t in textes if t)
                if confirmer:
                    return jsonify({"ok": True, "message": texte or "Import fait."})
                return jsonify({"ok": True, "apercu": texte or "Importer ce fichier ?"})
            except ValueError as e:
                return jsonify({"ok": False, "erreur": str(e)}), 422
        regle("/api/commun/donnees/import", "importer", importer, ("POST",))

        # --- interface commune, depuis la copie de l'agent
        def commun(version, chemin):
            if version not in VERSIONS_COMMUNES or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)*", chemin):
                abort(404)
            # La copie de l'agent d'abord ; sans agent, la copie de secours prise sur le hub par le kit.
            dossier = kit.dossier_interface(version)
            if dossier is None:
                return Response("Interface commune introuvable : ni l'agent, ni le hub ne l'ont donnée.", status=503,
                                mimetype="text/plain")
            return kit._servir_interface(dossier, chemin)
        regle("/commun/<version>/<path:chemin>", "commun", commun)

        # Passe avant les after_request du site : une page qu'il compresse lui-même porte déjà l'empreinte.
        @app.before_request
        def _versionner_ensuite():
            after_this_request(_versionner)

        def _versionner(r):
            if r.mimetype != "text/html" or r.direct_passthrough or r.is_streamed or r.headers.get("Content-Encoding"):
                return r
            # Une page que le site laisse garder par le navigateur ne reçoit pas l'empreinte : elle vieillirait avec.
            if r.headers.get("Cache-Control") and not (r.cache_control.no_cache or r.cache_control.no_store):
                return r
            avant = r.get_data()
            apres = kit.versionner(avant.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
            if apres != avant:
                r.set_data(apres)
                # La page porte l'empreinte : elle doit toujours être redemandée, sinon elle garderait l'ancien style.
                r.headers.pop("ETag", None)
                r.headers.pop("Last-Modified", None)
                r.headers.setdefault("Cache-Control", "no-cache")
                g.page_versionnee = True
            return r

        # Enregistré à la création du kit, donc passé en dernier : si le site a rendu la page gardable entre-temps, non.
        @app.after_request
        def _page_versionnee_jamais_gardee(r):
            if g.get("page_versionnee") and not (r.cache_control.no_cache or r.cache_control.no_store):
                r.headers["Cache-Control"] = "no-cache"
            return r

        # --- appli sur l'écran d'accueil (règle PWA de la charte)
        def manifeste():
            m = {"name": kit.nom, "short_name": kit.nom[:12], "start_url": "/", "scope": "/", "display": "standalone",
                 "lang": "fr", "theme_color": kit.couleur_fond, "background_color": kit.couleur_fond,
                 "icons": [{"src": "/icone-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                           {"src": "/icone-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                           {"src": "/icone-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}
            return Response(json.dumps(m, ensure_ascii=False), mimetype="application/manifest+json")
        regle("/manifest.webmanifest", "manifeste", manifeste)

        def icone(nom):
            # Le logo dessiné par le hub (site.json « icone »), sinon les icônes du site lui-même.
            p = kit.icone_du_hub(nom)
            if p is not None:
                return send_from_directory(p.parent, p.name, mimetype="image/png", max_age=3600)
            r = send_from_directory(kit.dossier_icones, nom, max_age=86400)
            return r
        for nom in ("icone-192.png", "icone-512.png", "icone-maskable.png", "apple-touch-icon.png"):
            app.add_url_rule(f"/{nom}", f"passerelle_icone_{nom}", lambda nom=nom: icone(nom))
        app.add_url_rule("/favicon.ico", "passerelle_favicon", lambda: icone("icone-192.png"))

        def sw():
            r = commun("v1", "sw.js")
            r.headers["Service-Worker-Allowed"] = "/"
            return r
        regle("/sw.js", "sw", sw)
        self._brancher_mcp()

    # ------------------------------------------------------------ MCP (Claude) : un lien, un outil commun « site »
    def outil(self, nom: str, description: str, proprietes: dict | None = None, requis: list | None = None,
              genre: str = "modifier", titre: str = ""):
        """Ajoute un outil MCP propre au site (description courte : elle coûte des crédits à chaque conversation).

            @kit.outil("chercher", "Cherche un titre.", {"texte": {"type": "string"}}, requis=["texte"],
                       genre="lire", titre="Chercher un titre")
            def chercher(texte): return {"resultats": [...]}

        genre : lire, modifier ou supprimer (rangement de Paramètres → Claude, et indice donné à Claude) ;
        titre : ce que la personne lit dans cette liste (sinon la description). Un outil rend un dict (ou un
        texte) ; lever ErreurOutil("…") pour un message à Claude. Toute suppression ou mise à jour demande
        confirm="OUI" (règle commune)."""
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", nom) or nom in ("site", "donnees"):
            raise ValueError(f"Nom d'outil invalide : {nom}")
        if genre not in GENRES_OUTIL:
            raise ValueError(f"Genre d'outil invalide : {genre} (lire, modifier ou supprimer)")

        def deco(f: Callable):
            self.outils[nom] = {"f": f, "genre": genre, "titre": titre or description.rstrip("."), "schema": {
                "name": nom, "description": description, "inputSchema": {
                    "type": "object", "properties": proprietes or {}, "required": list(requis or [])},
                "annotations": {"title": titre or description.rstrip("."), "readOnlyHint": genre == "lire",
                                "destructiveHint": genre == "supprimer"}}}
            return f
        return deco

    def capacites_mcp(self) -> list[dict]:
        """Ce que Claude peut faire sur ce site : [{titre, genre, outil}], communs d'abord puis ceux du site."""
        out = [{"titre": t, "genre": g, "outil": o} for t, g, o in CAPACITES_SITE]
        if self.types:
            out.append({"titre": "Lire les données : " + ", ".join(t.titre for t in self.types.values()),
                        "genre": "lire", "outil": "donnees"})
        out += [{"titre": o["titre"], "genre": o["genre"], "outil": n} for n, o in sorted(self.outils.items())]
        return out

    def base_publique(self) -> str:
        """https://essai.super-nono.cc : PASSERELLE_URL_SITE, sinon l'adresse donnée par le hub (site.json)."""
        fixe = os.environ.get("PASSERELLE_URL_SITE", "").strip().rstrip("/")
        lien = str((self.site_json() or {}).get("lien") or "").rstrip("/")
        return fixe or (lien if lien.startswith("https://") else "") or pa.base_site(request.headers)

    def _preparer_mcp(self) -> None:
        """Clé du guichet OAuth : PASSERELLE_MCP_SECRET, sinon une clé tirée une fois et gardée dans les
        données du kit (les jetons de Claude restent valables quand la clé d'en-tête du site change)."""
        if not os.environ.get("PASSERELLE_MCP_SECRET"):
            f = self.dossier / "mcp-secret"
            import secrets as _s
            try:   # création exclusive : plusieurs processus (gunicorn) gardent la même clé
                fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as sortie:
                    sortie.write(_s.token_urlsafe(32))
            except FileExistsError:
                pass
            secret = ""
            for _ in range(50):
                secret = f.read_text(encoding="utf-8").strip()
                if len(secret) >= 32:
                    break
                time.sleep(0.02)
            if len(secret) < 32:
                raise RuntimeError(f"{f} abîmé : supprime-le, le site en tire un nouveau (Claude devra se reconnecter).")
            os.environ["PASSERELLE_MCP_SECRET"] = secret
        os.environ.setdefault("PASSERELLE_MCP_FICHIER", str(self.dossier / "mcp-oauth.json"))

    def _outil_site(self, action: str = "", confirm: str = "") -> Any:
        """L'outil commun à tous les sites (charte E5) : etat, journal, verifier, comptes, mettre_a_jour, revenir."""
        if action == "etat":
            code, hub = self._relayer("GET", "/api/site/v1/etat")
            return {"site": self.nom, "version": self.version(), "maintenance": self.maintenance()["actif"],
                    "erreurs_1h": sum(1 for e in self._erreurs if e.get("t", 0) > time.time() - 3600),
                    "modules": sorted(m for m in self.modules if self.actif(m)),
                    "outils": ["site", *sorted(self.outils)],
                    "passerelle": hub if code == 200 else {"erreur": hub.get("erreur") or hub.get("message")}}
        if action == "journal":
            code, hub = self._relayer("GET", "/api/site/v1/etat")
            return {"erreurs_recentes": self.erreurs()[:30],
                    "dernieres_actions": hub.get("dernieres_actions", []) if code == 200 else []}
        if action == "verifier":
            return self._parcourir()
        if action == "comptes":
            return {"comptes": [{k: c[k] for k in ("id", "nom", "groupes")} for c in self.comptes()]}
        if action in ("mettre_a_jour", "revenir"):
            if confirm != "OUI":
                raise ErreurOutil("Demande d'abord l'accord de Noë, puis relance avec confirm=\"OUI\".")
            code, d = self._relayer("POST", "/api/site/v1/ordres", {"action": action})
            if code != 200:
                raise ErreurOutil(d.get("message") or d.get("erreur") or f"La Passerelle a répondu {code}.")
            return d.get("message") or "C'est demandé."
        raise ErreurOutil("Action inconnue : etat, journal, verifier, comptes, mettre_a_jour ou revenir.")

    def _parcourir(self) -> dict:
        """Ouvre chaque page de self.parcours et de la barre (kit.menu), comme la personne connectée, et dit ce qui
        ne va pas."""
        u = self.utilisateur()
        sj = self.site_json() or {}
        cles = [c.get("valeur") for c in sj.get("cles") or [] if isinstance(c, dict)] or [pa._cle_passerelle()]
        entetes = {"X-Passerelle-Cle": cles[0] or "", "X-Authentik-Email": u.email if u else "verification@site",
                   "X-Authentik-Username": u.email if u else "verification", "X-Authentik-Groups":
                   "|".join(u.groupes) if u else self.groupe_admins()}
        pages, echecs = [], 0
        ouvrir = self._ouvrir_en_vrai() or (lambda chemin, h: self.app.test_client().get(chemin, headers=h).status_code)
        barre = [m.adresse.split("#")[0] for m in self.menus
                 if m.adresse.startswith("/") and (not m.admin or not u or self.est_admin())]
        for chemin in dict.fromkeys([*self.parcours, *barre]):
            t0 = time.perf_counter()
            try:
                statut = ouvrir(chemin, entetes)
            except Exception:  # noqa: BLE001 : une page qui plante doit apparaître, pas tout casser
                statut = 500
            echecs += statut >= 400
            pages.append({"page": chemin, "statut": statut, "ok": statut < 400,
                          "ms": round((time.perf_counter() - t0) * 1000)})
        return {"bilan": "tout est OK" if not echecs else f"{echecs} page(s) en échec", "pages": pages}

    @staticmethod
    def _ouvrir_en_vrai() -> Callable | None:
        """Kit monté dans une autre appli (FastAPI) : ses pages à elle ne sont pas dans Flask, on passe donc par l'adresse
        locale du serveur. Sinon None : appel interne, qui marche même avec un seul processus."""
        scope = request.environ.get("asgi.scope")
        hote, port = (scope.get("server") or (None, None)) if isinstance(scope, dict) else (None, None)
        if not port:
            return None

        def ouvrir(chemin: str, entetes: dict) -> int:
            c = http.client.HTTPConnection(hote, port, timeout=8)
            try:
                c.request("GET", chemin, headers={k: v.encode("utf-8") for k, v in entetes.items()})
                return c.getresponse().status        # une redirection compte comme bonne, sans la suivre
            finally:
                c.close()
        return ouvrir

    def _mcp_traiter(self, m: dict) -> dict | None:
        id_, methode, p = m.get("id"), m.get("method"), m.get("params") or {}
        if id_ is None:
            return None
        ok = lambda r: {"jsonrpc": "2.0", "id": id_, "result": r}  # noqa: E731
        if methode == "initialize":
            v = p.get("protocolVersion")
            return ok({"protocolVersion": v if v in VERSIONS_MCP else VERSIONS_MCP[0],
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": self.nom, "version": self.version() or "0"},
                       "instructions": f"Accès à {self.nom}. Réponds en français. Pour tester le site : outil site, "
                                       "action etat puis verifier. Demande toujours confirmation avant une suppression "
                                       "ou une mise à jour (confirm=\"OUI\")."})
        if methode == "ping":
            return ok({})
        if methode == "tools/list":
            return ok({"tools": [OUTIL_SITE] + ([OUTIL_DONNEES] if self.types else [])
                       + [o["schema"] for o in self.outils.values()]})
        if methode == "tools/call":
            nom, args = p.get("name"), p.get("arguments") or {}
            f = self._outil_site if nom == "site" else (
                self._outil_donnees if nom == "donnees" and self.types else (self.outils.get(nom) or {}).get("f"))
            if f is None:
                return {"jsonrpc": "2.0", "id": id_, "error": {"code": -32602, "message": f"Outil inconnu : {nom}"}}
            try:
                r = f(**args) if isinstance(args, dict) else f()
                texte = r if isinstance(r, str) else json.dumps(r, ensure_ascii=False, indent=1, default=str)
                return ok({"content": [{"type": "text", "text": texte}], "isError": False})
            except ErreurOutil as e:
                return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
            except TypeError as e:
                return ok({"content": [{"type": "text", "text": f"Arguments incorrects : {e}"}], "isError": True})
            except Exception as e:  # noqa: BLE001
                self.noter_erreur(f"Outil MCP {nom} : {type(e).__name__} : {e}", traceback.format_exc(), "/api/mcp")
                return ok({"content": [{"type": "text", "text": "Erreur du site : elle est notée dans le journal."}],
                           "isError": True})
        return {"jsonrpc": "2.0", "id": id_, "error": {"code": -32601, "message": f"Méthode inconnue : {methode}"}}

    def _brancher_mcp(self) -> None:
        """/api/mcp et le guichet OAuth (passerelle_auth, modèle RecipeLog). Module « mcp » coupé = 404."""
        app, kit = self.app, self
        self._preparer_mcp()

        def flask_(r):
            return Response(r.corps, status=r.statut, headers=r.entetes)

        def ouvert():
            if not kit.actif("mcp"):
                abort(404)
            if request.method == "OPTIONS":
                return Response(status=204, headers=pa.CORS)
            return None

        def mcp():
            x = ouvert()
            if x is not None:
                return x
            base = kit.base_publique()
            u = pa.verifier_jeton_mcp(base, request.headers.get("Authorization", ""))
            if u is None:
                return flask_(pa.refus_mcp(base, bool(request.headers.get("Authorization"))))
            g._pk_u = u                         # la personne de Claude, pour les relais vers le hub
            g._pk_via = "claude"
            if request.method != "POST":
                return Response("", 405, {"Allow": "POST", **pa.CORS})
            corps = request.get_json(silent=True)
            if isinstance(corps, list):
                rep = [r for r in (kit._mcp_traiter(m) for m in corps[:20] if isinstance(m, dict)) if r]
                return (jsonify(rep), 200, pa.CORS) if rep else Response("", 202, pa.CORS)
            if not isinstance(corps, dict):
                return jsonify({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON illisible"}}), 400
            r = kit._mcp_traiter(corps)
            return (jsonify(r), 200, pa.CORS) if r else Response("", 202, pa.CORS)

        def ressource(_suite=None):
            return ouvert() or flask_(pa.fiche_ressource(kit.base_publique(), kit.nom))

        def serveur():
            return ouvert() or flask_(pa.fiche_serveur(kit.base_publique()))

        def inscription():
            return ouvert() or flask_(pa.inscrire(kit.base_publique(), request.get_json(silent=True)))

        def autoriser():
            x = ouvert()
            if x is not None:
                return x
            if request.method == "POST":
                return flask_(pa.autoriser_post(kit.base_publique(), request.form, kit.utilisateur()))
            return flask_(pa.autoriser_get(kit.base_publique(), request.args, kit.utilisateur()))

        def jeton():
            x = ouvert()
            if x is not None:
                return x
            form = request.form if request.form else (request.get_json(silent=True) or {})
            return flask_(pa.jeton(kit.base_publique(), form, request.headers.get("Authorization", "")))

        def deconnecter():
            # En-tête posé par nos pages : le formulaire d'un autre site ne peut pas l'envoyer.
            if not (request.headers.get("X-Site") or request.headers.get("X-Hub")):
                return jsonify({"ok": False, "erreur": "Demande refusée : recharge la page."}), 403
            if not (kit._hub() or kit.est_admin()):
                return jsonify({"ok": False, "erreur": "Réservé aux administrateurs."}), 403
            return jsonify({"ok": True, "generation": pa.tout_deconnecter()})

        m = ["GET", "OPTIONS"]
        app.add_url_rule("/api/mcp", "passerelle_mcp", mcp, methods=["GET", "POST", "DELETE", "OPTIONS"])
        app.add_url_rule("/.well-known/oauth-protected-resource", "passerelle_mcp_ressource", ressource, methods=m)
        app.add_url_rule("/.well-known/oauth-protected-resource/<path:_suite>", "passerelle_mcp_ressource2", ressource,
                         methods=m)
        app.add_url_rule("/.well-known/oauth-authorization-server", "passerelle_mcp_serveur", serveur, methods=m)
        app.add_url_rule("/api/mcp/oauth/inscription", "passerelle_mcp_inscription", inscription,
                         methods=["POST", "OPTIONS"])
        app.add_url_rule("/api/mcp/oauth/autoriser", "passerelle_mcp_autoriser", autoriser, methods=["GET", "POST"])
        app.add_url_rule("/api/mcp/oauth/jeton", "passerelle_mcp_jeton", jeton, methods=["POST", "OPTIONS"])
        app.add_url_rule("/api/mcp/oauth/deconnecter", "passerelle_mcp_deconnecter", deconnecter, methods=["POST"])

    def commun_copie(self) -> dict:
        """Les versions de l'interface commune copiées par l'agent, avec leur empreinte (vérification 2.8)."""
        out = {}
        racine = self._dossier_commun()
        for d in sorted(racine.glob("v[0-9]*")) if racine.is_dir() else []:
            try:
                out[d.name] = str(json.loads((d / "manifeste.json").read_text(encoding="utf-8")).get("empreinte") or "")
            except (OSError, ValueError):
                out[d.name] = ""
        return out

    # ---------------------------------------------------------------- interface commune : servie vite (24/12/2026)
    # Une page demande /commun/v1/commun.css?v=<empreinte> (ajouté tout seul) : le navigateur garde le fichier, sans
    # revérifier à chaque page. Une nouvelle interface = une nouvelle empreinte = une nouvelle adresse. Une empreinte
    # qui n'est pas celle de la copie servie n'est jamais gardée. Sans « ?v= » : toujours revérifié, comme avant.
    COMPRIMES = (".css", ".js", ".svg", ".json")

    @staticmethod
    def _manifeste_du_dossier(dossier: Path) -> dict:
        try:
            m = json.loads((dossier / "manifeste.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return m if isinstance(m, dict) else {}

    def _empreinte_du_dossier(self, dossier: Path) -> str:
        e = str(self._manifeste_du_dossier(dossier).get("empreinte", ""))
        return e if re.fullmatch(r"[0-9a-f]{3,64}", e) else ""

    def _empreinte_connue(self, dossier: Path, chemin: str, v: str) -> bool:
        """v = l'empreinte de toute l'interface, ou le début de celle de ce fichier (polices : posée par le hub dans
        commun.css, pour ne pas reprendre toutes les polices quand seule une couleur change)."""
        if not re.fullmatch(r"[0-9a-f]{3,64}", v):
            return False
        m = self._manifeste_du_dossier(dossier)
        fichiers = m.get("fichiers") if isinstance(m.get("fichiers"), dict) else {}
        f = fichiers.get(chemin) if isinstance(fichiers.get(chemin), dict) else {}
        return v == m.get("empreinte") or (len(v) >= 12 and str(f.get("sha256", "")).startswith(v))

    def versionner(self, html: str) -> str:
        """Ajoute l'empreinte aux fichiers communs d'une page. Fait tout seul pour les pages Flask ; un site FastAPI
        l'appelle sur ses pages avant de les envoyer (avec « Cache-Control: no-cache » sur la page)."""
        if "/commun/v" not in html:
            return html
        empreintes: dict[str, str] = {}

        def ajouter(m: re.Match) -> str:
            v = m.group(2)
            if v not in empreintes:
                # Seulement une copie déjà là : jamais de téléchargement pendant qu'une page s'affiche.
                dossier = next((d for d in (self._dossier_commun() / v, self.dossier / "commun-secours" / v)
                                if (d / "manifeste.json").exists()), None)
                empreintes[v] = self._empreinte_du_dossier(dossier) if dossier else ""
            return f"{m.group(0)}?v={empreintes[v]}" if empreintes[v] else m.group(0)
        return re.sub(r"""(["'])/commun/(v[0-9]+)/(?:commun\.css|commun\.js|icones\.svg)(?=["'#])""", ajouter, html)

    def _servir_interface(self, dossier: Path, chemin: str) -> Response:
        # Le dossier réel, une fois pour toutes : l'agent peut changer le lien entre l'empreinte et le fichier.
        dossier = dossier.resolve()
        cache = "no-cache"
        if chemin not in ("manifeste.json", "sw.js") and self._empreinte_connue(dossier, chemin, request.args.get("v", "")):
            cache = "public, max-age=31536000, immutable"
        r = self._comprime(dossier / chemin) if chemin.endswith(self.COMPRIMES) and "gzip" in request.accept_encodings else None
        if r is None:
            r = send_from_directory(dossier, chemin, max_age=0)
        if chemin.endswith(self.COMPRIMES):
            r.vary.add("Accept-Encoding")
        r.headers["Cache-Control"] = cache
        return r

    def _comprime(self, fichier: Path) -> Response | None:
        """Le fichier compressé, gardé en mémoire tant qu'il ne change pas ; None : à envoyer tel quel."""
        try:
            s = fichier.stat()
            etat = (str(fichier), s.st_ino, s.st_mtime_ns, s.st_size)
            deja = self._gzip.get(fichier.name)
            if deja is None or deja[0] != etat:
                brut = fichier.read_bytes()
                deja = self._gzip[fichier.name] = (etat, hashlib.sha256(brut).hexdigest()[:32], gzip.compress(brut, 6, mtime=0))
        except OSError:
            return None
        r = Response(deja[2], content_type=self.TYPES_INTERFACE[fichier.suffix], headers={"Content-Encoding": "gzip"})
        r.set_etag(deja[1] + "-gz")
        return r.make_conditional(request)

    TYPES_INTERFACE = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                       ".svg": "image/svg+xml; charset=utf-8", ".json": "application/json"}

    def _dossier_commun(self) -> Path:
        return Path(os.environ.get("PASSERELLE_SITE_JSON", "/var/lib/passerelle-agent/site.json")).parent / "commun"

    # ---------------------------------------------------------------- logo dessiné par le hub (module logos)
    # site.json « icone » : {"empreinte": "…", "fichiers": {"icone-192.png": "https://hub/marque/site-3-192.png?v=…"}}.
    # Le kit prend chaque image une fois sur le hub (adresse ouverte sans connexion), la garde dans
    # PASSERELLE_DONNEES/icones-hub/<empreinte>/ et la sert lui-même. Hub injoignable : les icônes du site.
    ICONES_HUB = ("icone-192.png", "icone-512.png", "icone-maskable.png", "apple-touch-icon.png")

    def icone_du_hub(self, nom: str) -> Path | None:
        sj = self.site_json() or {}
        ic = sj.get("icone")
        if nom not in self.ICONES_HUB or not isinstance(ic, dict):
            return None
        e = str(ic.get("empreinte") or "")
        url = str((ic.get("fichiers") or {}).get(nom) or "") if isinstance(ic.get("fichiers"), dict) else ""
        hub = str(sj.get("hub") or "").rstrip("/")
        if not re.fullmatch(r"[0-9a-f]{10}", e) or not hub or not url.startswith(hub + "/marque/"):
            return None
        p = self.dossier / "icones-hub" / e / nom
        if p.exists():
            return p
        cle = f"{e}/{nom}"
        if time.time() - self._icones_essai.get(cle, 0) < 60:
            return None                                   # dernier essai raté il y a moins d'une minute
        self._icones_essai[cle] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "passerelle-kit"})
            with urllib.request.urlopen(req, timeout=5) as r:   # noqa: S310 (adresse du hub, de site.json)
                b = r.read((1 << 20) + 1)
            if len(b) > 1 << 20 or not b.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("ce n'est pas une image PNG")
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(b)
            os.replace(tmp, p)
            # Les anciens logos (autre couleur, autre symbole) ne servent plus.
            for vieux in (self.dossier / "icones-hub").iterdir():
                if vieux.name != e and vieux.is_dir():
                    shutil.rmtree(vieux, ignore_errors=True)
            return p
        except Exception as ex:  # noqa: BLE001 : le site garde ses propres icônes
            self.noter_erreur(f"Logo du hub : {ex}", chemin="/" + nom)
            return None

    # ---------------------------------------------------------------- interface commune : copie de secours
    # Sans agent (site pas encore branché au panel), le site s'affiche quand même : le kit prend lui-même
    # l'interface commune sur le hub (/commun/<version>/, ouverte sans connexion), vérifie chaque fichier avec
    # le manifeste (SHA-256) et la garde dans PASSERELLE_DONNEES/commun-secours/. Dès que l'agent a copié la
    # sienne, c'est elle qui est servie. Adresse du hub : PASSERELLE_HUB_URL, sinon déduite de
    # PASSERELLE_URL_SITE (https://botpanel.super-nono.cc → https://super-nono.cc). Jamais de l'en-tête Host.

    SECOURS_FRAIS = 6 * 3600       # revérifie le hub au plus toutes les 6 h
    SECOURS_REESSAI = 60           # hub injoignable et aucune copie : nouvel essai après 1 min

    def dossier_interface(self, version: str) -> Path | None:
        """Le dossier d'où servir /commun/<version>/ : la copie de l'agent, sinon celle de secours."""
        agent = self._dossier_commun() / version
        if (agent / "manifeste.json").exists():
            return agent
        return self._commun_secours(version)

    def hub_public(self) -> str:
        u = os.environ.get("PASSERELLE_HUB_URL", "").strip().rstrip("/")
        if re.fullmatch(r"https?://[A-Za-z0-9.-]+(:[0-9]+)?", u):
            return u
        m = re.fullmatch(r"(https?)://[A-Za-z0-9-]+\.([A-Za-z0-9.-]+\.[A-Za-z]{2,})/?",
                         os.environ.get("PASSERELLE_URL_SITE", "").strip())
        return f"{m.group(1)}://{m.group(2)}" if m else ""

    def _commun_secours(self, version: str) -> Path | None:
        dossier = self.dossier / "commun-secours" / version
        present = (dossier / "manifeste.json").exists()
        attente = self.SECOURS_FRAIS if present else self.SECOURS_REESSAI
        if time.time() - self._secours_essai.get(version, 0) < attente:
            return dossier if present else None
        with self._verrou_secours:
            present = (dossier / "manifeste.json").exists()
            if time.time() - self._secours_essai.get(version, 0) >= attente:
                self._secours_essai[version] = time.time()
                try:
                    self._telecharger_interface(version, dossier)
                except Exception as e:  # noqa: BLE001 : le site reste debout, on garde l'ancienne copie
                    self.noter_erreur(f"Interface commune de secours : {e}", chemin="/commun/" + version)
            return dossier if (dossier / "manifeste.json").exists() else None

    def _telecharger_interface(self, version: str, dossier: Path) -> None:
        hub = self.hub_public()
        if not hub:
            raise ValueError("adresse du hub inconnue (PASSERELLE_HUB_URL ou PASSERELLE_URL_SITE)")

        def lire(chemin: str, maxi: int) -> bytes:
            req = urllib.request.Request(f"{hub}/commun/{version}/{chemin}", headers={"User-Agent": "passerelle-kit"})
            with urllib.request.urlopen(req, timeout=15) as r:
                b = r.read(maxi + 1)
            if len(b) > maxi:
                raise ValueError(f"{chemin} trop lourd")
            return b

        brut = lire("manifeste.json", 1 << 20)
        m = json.loads(brut)
        fichiers = m.get("fichiers") if isinstance(m, dict) else None
        if (m.get("format") != 1 or m.get("version") != version or not isinstance(fichiers, dict)
                or not 0 < len(fichiers) <= 500 or not re.fullmatch(r"[0-9a-f]{16}", str(m.get("empreinte", "")))):
            raise ValueError("manifeste invalide")
        total = 0
        for c, f in fichiers.items():
            if (not re.fullmatch(r"[a-z0-9][a-z0-9._-]*(/[a-z0-9][a-z0-9._-]*)*", c) or ".." in c
                    or c == "manifeste.json" or not isinstance(f, dict)
                    or not re.fullmatch(r"[0-9a-f]{64}", str(f.get("sha256", "")))
                    or not isinstance(f.get("taille"), int) or not 0 <= f["taille"] <= 8 << 20):
                raise ValueError(f"manifeste : fichier refusé « {c} »")
            total += f["taille"]
        if total > 40 << 20:
            raise ValueError("interface trop lourde")
        ancien = dossier / "manifeste.json"
        if ancien.exists():
            try:
                if json.loads(ancien.read_text(encoding="utf-8")).get("empreinte") == m["empreinte"]:
                    return                                     # déjà à jour
            except (OSError, ValueError):
                pass
        neuf = dossier.parent / f".{version}-neuf"
        if neuf.exists():
            shutil.rmtree(neuf)
        for c, f in fichiers.items():
            b = lire(c, f["taille"])
            if len(b) != f["taille"] or hashlib.sha256(b).hexdigest() != f["sha256"]:
                raise ValueError(f"« {c} » ne correspond pas au manifeste")
            cible = neuf / c
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_bytes(b)
        (neuf / "manifeste.json").write_bytes(brut)
        vieux = dossier.parent / f".{version}-vieux"
        if vieux.exists():
            shutil.rmtree(vieux)
        if dossier.exists():
            dossier.rename(vieux)
        neuf.rename(dossier)
        shutil.rmtree(vieux, ignore_errors=True)
