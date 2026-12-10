"""Refait la copie de secours de l'interface commune (app/web/commun-secours/v1/).

Elle sert seulement tant que l'agent de la Passerelle n'a pas encore copié
l'interface commune sur le LXC : BotPanel garde ainsi son style dès la première
mise à jour. Même assemblage que le hub (passerelle/hub/hub/modules/commun) :

    python tools/commun_secours.py /chemin/vers/SuperNon0/site
"""
import hashlib
import json
import sys
from pathlib import Path

site = Path(sys.argv[1] if len(sys.argv) > 1 else "../site")
HUB = site / "passerelle" / "hub" / "hub"
ENCRE, D = HUB / "static" / "encre", HUB / "commun" / "v1"
SORTIE = Path(__file__).resolve().parents[1] / "app" / "web" / "commun-secours" / "v1"

marque = json.dumps({"nom": "Passerelle", "lettre": "P", "mots": ["Passe", "relle"],
                     "hub": "https://super-nono.cc"}, ensure_ascii=False).encode()
f = {
    "commun.css": [ENCRE / "polices.css", ENCRE / "encre.css", D / "rendu.css"],
    "commun.js": [D / "tete.js", ENCRE / "encre.js", D / "rendu.js", D / "demarrage.js"],
    "rendu.css": [D / "rendu.css"],
    "rendu.js": [D / "rendu.js"],
    "icones.svg": [ENCRE / "icones.svg"],
    "marque.json": [marque],
    "sw.js": [D / "sw.js"],
}
for p in sorted((ENCRE / "polices").glob("*.woff2")):
    f[f"polices/{p.name}"] = [p]

fichiers = {}
for chemin, sources in f.items():
    morceaux = [s.read_bytes() if isinstance(s, Path) else s for s in sources]
    sep = b"\n;\n" if chemin.endswith(".js") and len(morceaux) > 1 else b"\n"
    contenu = sep.join(morceaux) if len(morceaux) > 1 else morceaux[0]
    (SORTIE / chemin).parent.mkdir(parents=True, exist_ok=True)
    (SORTIE / chemin).write_bytes(contenu)
    fichiers[chemin] = {"sha256": hashlib.sha256(contenu).hexdigest(), "taille": len(contenu)}
resume = "\n".join(f"{c}:{x['sha256']}" for c, x in sorted(fichiers.items()))
(SORTIE / "manifeste.json").write_text(json.dumps(
    {"format": 1, "version": "v1", "empreinte": hashlib.sha256(resume.encode()).hexdigest()[:16],
     "fichiers": dict(sorted(fichiers.items())), "secours": True}, ensure_ascii=False), encoding="utf-8")
print(f"{len(fichiers)} fichiers dans {SORTIE}")
