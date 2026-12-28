# Kit Python (Flask)

`passerelle_kit.py` donne à un site Python tout ce que la Passerelle attend (ARCHITECTURE.md §7) :

- la vérification de la personne (clé du site dans `site.json`, sinon `PASSERELLE_CLE`) ; le module Identité
  (« Moi seul » / « Plusieurs personnes ») ;
- l'interface commune servie depuis la copie de l'agent (`/commun/v1/…`), le manifeste, les icônes, `/sw.js` ;
- la page Paramètres commune : le site déclare ses sections et ses réglages en une ligne (`Reglage(...)`) ;
- `/sante`, `/statut`, `/api/commun/contrat|version|reglages|apparence|mes-sites|comptes|erreurs|nouveautes`,
  `/api/commun/donnees/export|import` ;
- les **comptes du site** (modules qui se parlent, brique 1) : `kit.comptes(groupe=None)`, `kit.compte(id)` rendent les personnes qui peuvent
  ouvrir le site (id = e-mail, comme `proprietaire`), pour CHOISIR une personne ; « Moi seul » : `moi` seul ;
- les **événements** (brique 3) : `@kit.sur("tache.ajoute")` (ou `"tache.*"`, `"*"`) reçoit la donnée (et
  l'événement) ; `kit.emettre("type.quoi", donnee)` ; le registre émet seul `<type>.ajoute|change|supprime`. Une
  erreur d'abonné est notée sans casser l'action ; 5 événements en chaîne au plus. Journal : `kit.evenements()`,
  `/api/commun/evenements` (sans le contenu des données) ;
- le module à la carte **BotPanel** : `kit.notification(slug, titre, variables={…}, sur="tache.ajoute",
  message=…, boutons=[("Marquer faite", "tache_faite")])`, `kit.notifier(slug, **variables)` (par le hub) et
  `@kit.action(nom, titre, donnees={…})` (lancée par BotPanel, par le hub qui vérifie la signature) ;
  Paramètres → BotPanel montre tout ce qu'il faut créer dans BotPanel ;
- l'**IA par le hub** (1.4.0) : `r = kit.ia("Lis ce ticket.", texte, images=[octets], schema={…}, usage="lire un ticket")` rend
  toujours un dictionnaire (`ok`, `texte`, `donnees` si `schema`, `raison`, `message`), jamais d'exception. Il faut un texte ou
  une photo. La clé reste dans le hub ; sans agent, `ok` est faux. L'appel peut durer 100 s : montrer une attente ;
- le **registre de données** (brique 2) : `taches = kit.type_donnees("tache", "Tâches", [Champ("titre", "texte", requis=True),
  Champ("pour", "compte"), Champ("pour_le", "date"), Champ("priorite", "liste", choix=[...]), Champ("faite", "oui_non")])`
  puis `taches.ajouter/lire/changer/supprimer/liste(**filtres)`. Types de champ : texte, nombre, date, oui_non, liste, compte.
  Chaque fiche porte id, proprietaire, auteur, via (« claude » si elle vient du MCP), cree, modifie. Qui voit quoi : le
  propriétaire, la personne nommée dans un champ compte, les admins, le hub ; tout le monde en « Moi seul ». Le registre
  (`registre.sqlite`) part dans l'export de Mes données et revient à l'import ; Claude le lit par l'outil commun
  `donnees` (types, liste, lire) dès qu'un type existe ; les types sont dans `/api/commun/contrat` ;
- la maintenance (page d'attente pour les non-admins) et le journal des erreurs ;
- `/reglages` → `/parametres` ;
- le MCP : `/api/mcp` + guichet OAuth, outil commun `site` (etat, journal, verifier, comptes, mettre_a_jour, revenir,
  ces deux-là via le hub et l'agent, avec `confirm="OUI"`), outils propres au site avec `@kit.outil(...)`
  (`genre="lire"|"modifier"|"supprimer"` et `titre=` : Paramètres → Claude (MCP) range ainsi ce que Claude peut
  faire, `kit.capacites_mcp()`),
  pages ouvertes par « verifier » dans `kit.parcours`.

Il s'appuie sur `passerelle_auth.py` (kit d'identification et MCP, `hub/hub/static/kit/`), à mettre à côté.
Exemple complet : `site-essai/python/app.py`. Tests : `pytest tests` (sur le site d'essai), dont la liste
de cas commune aux deux kits (`kits/cas.json`, voir `kits/LISEZMOI.md`). Le kit Node fait la même chose
(`kits/node/`).

## Notes FastAPI (pas encore essayé sur un vrai site)

Le kit est écrit pour Flask. Pour un site FastAPI : créer une petite appli Flask qui ne porte que le kit,
déclarer d'abord les routes FastAPI, puis monter la Flask **en dernier** à la racine
(`app.mount("/", WSGIMiddleware(flask_kit))`, `from a2wsgi import WSGIMiddleware`) ; les routes FastAPI qui
ont besoin de la personne appellent `passerelle_auth` avec les en-têtes de la requête. Le plus simple reste
souvent de passer le site en Flask.

Avec le kit 1.3.0, deux choses pour un site FastAPI :
- ses pages HTML passent par `kit.versionner(html)` avant l'envoi, avec `Cache-Control: no-cache` sur la page : les
  fichiers communs prennent leur « ?v=<empreinte> » et le navigateur les garde. Sans ça, tout marche, mais chaque page les
  revérifie. Les pages Flask (et Express, kit Node) le font toutes seules ;
- « verifier » ouvre les pages par l'adresse locale du serveur, donc aussi celles de FastAPI : les pages de la barre
  (`kit.menu`) et celles ajoutées à `kit.parcours`.

## Le style : par-dessus Encre, jamais à la place

**Règle ferme de Noë (10/12/2026) : un site ne redéfinit JAMAIS l'interface commune.** Une modification faite
sur le hub doit changer tous les sites, sans prompt par site. Le style commun (Encre, servi par `/commun/v1/`) est
la base de chaque page ; le site ajoute **par-dessus**, jamais à la place :
- aucune règle CSS sur une classe commune seule (`.tabbar`, `.tab`, `.side`, `.side-it`, `.top`, `.pages`,
  `.feuille`, `.voile`, `.toasts`, `.toast`, `.q`, et les autres briques : `.btn`, `.carte`, `.liste-r`…) ;
- aucun jeton d'Encre redéfini (`--bg`, `--card`, `--pop`, `--line`, `--text`, `--accent`, `--ok`, `--prog`,
  `--danger`, `--warn`, `--glass`, `--tab-h`, `--tt`, polices…) ;
- aucun flou : celui de la barre du bas est réglé par Encre (pas de `backdrop-filter`
  dans un site).
Le site écrit ses propres composants avec ses propres classes (un préfixe à lui), avec les jetons d'Encre. Pour une
variante d'un élément commun : une classe à soi posée sur l'élément (`.feuille.bp-aide`), jamais une règle sur la
classe commune seule. S'il manque quelque chose dans Encre, on le demande à Noë : c'est ajouté au hub, pour tous.
Contrôlé tout seul par le hub : Vérification, point **B17**.
