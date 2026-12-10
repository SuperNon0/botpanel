"""Réglages communs des tests : le kit écrit dans un dossier temporaire et ne lit
pas le site.json d'un vrai agent (mode « ancien » : PASSERELLE_CLE)."""
import os
import tempfile
from pathlib import Path

_DOSSIER = Path(tempfile.mkdtemp(prefix="botpanel-tests-"))
os.environ.setdefault("PASSERELLE_DONNEES", str(_DOSSIER / "donnees"))
os.environ["PASSERELLE_SITE_JSON"] = str(_DOSSIER / "pas-de-site.json")
(_DOSSIER / "donnees").mkdir(exist_ok=True)
