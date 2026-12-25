// Appels à l'API de BotPanel : une seule fonction, des messages d'erreur lisibles.
const API = (() => {
  // Champs du formulaire nommés dans les erreurs de saisie (422) du serveur.
  const CHAMPS = {
    slug: "slug", title: "titre", message: "message", footer: "pied de message", name: "nom",
    description: "description", channel_id: "salon", color: "couleur", image_url: "grande image",
    icon_url: "miniature", snooze_minutes: "durée du Snooze", interval_seconds: "intervalle",
    label: "texte du bouton", url: "adresse", response_message: "réponse", config_json: "contenu du bloc",
  };

  const EXPIREE = "Ta connexion a expiré : reconnecte-toi.";

  // `detail` est un texte, ou la liste des champs refusés (FastAPI).
  function lisible(detail, statut) {
    if (typeof detail === "string" && detail) return detail;
    if (Array.isArray(detail) && detail.length) {
      return detail.slice(0, 3).map(d => {
        const loc = (d.loc || []).filter(x => x !== "body");
        const champ = CHAMPS[loc.find(x => CHAMPS[x])] || "";
        const rang = typeof loc[1] === "number" ? `${{ buttons: "bouton", fields: "champ" }[loc[0]] || loc[0]} ${loc[1] + 1}` : "";
        const c = d.ctx || {};
        const quoi = {
          string_too_long: `trop long (${c.max_length} caractères au plus)`,
          string_too_short: c.min_length > 1 ? `trop court (${c.min_length} caractères au moins)` : "vide",
          string_pattern_mismatch: "minuscules, chiffres et _ seulement",
          missing: "manquant",
          int_parsing: "un nombre est attendu",
          greater_than_equal: `${c.ge} au moins`,
          less_than_equal: `${c.le} au plus`,
        }[d.type] || String(d.msg || "refusé").replace(/^Value error, /, "");
        const ou = [rang, champ].filter(Boolean).join(", ");
        const phrase = ou ? `${ou} : ${quoi}` : quoi;
        return phrase.charAt(0).toUpperCase() + phrase.slice(1);
      }).join(" · ");
    }
    return statut >= 500 ? `BotPanel a eu un souci (erreur ${statut}). Réessaie dans un instant.` : `Erreur ${statut}`;
  }

  // Connexion expirée ? L'interface commune vérifie, et montre son bandeau « Se reconnecter ».
  async function expiree() {
    const connexion = window.Commun && Commun.connexion;
    return !!connexion && (await connexion.verifier()).expiree;
  }

  async function appel(methode, chemin, corps) {
    const o = { method: methode, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (corps !== undefined && corps !== null) {
      o.headers["Content-Type"] = "application/json";
      o.body = JSON.stringify(corps);
    }
    let r;
    try {
      r = await fetch(`/api${chemin}`, o);
    } catch {
      // Réseau coupé, ou la passerelle renvoie vers sa page de connexion (autre adresse).
      if (await expiree()) throw new Error(EXPIREE);
      throw new Error(navigator.onLine === false
        ? "Pas de réseau : réessaie dans un instant."
        : "BotPanel ne répond pas. Réessaie dans un instant.");
    }
    if (r.status === 204) return null;
    let d = null;
    const json = (r.headers.get("Content-Type") || "").includes("json");
    if (json) { try { d = await r.json(); } catch { /* réponse coupée */ } }
    if (r.status === 401 || (r.ok && !json)) {
      await expiree();
      throw new Error(EXPIREE);
    }
    if (!r.ok) throw new Error(lisible(d && d.detail, r.status));
    return d;
  }

  // ---- Affichage immédiat ------------------------------------------------
  // `voir(chemin, afficher)` : montre tout de suite la dernière réponse connue
  // (gardée dans l'onglet), puis la fraîche si elle a changé. `afficher(donnees)`.
  // Rejette si le serveur ne répond pas ; ce qui est affiché y reste.
  // `zone` : quand plusieurs chemins s'affichent au même endroit (filtres).
  const CLE = "bp-vu:";
  const montres = new Map();  // zone → { chemin, texte } affiché en ce moment
  function garde(chemin) {
    try { return sessionStorage.getItem(CLE + chemin); } catch { return null; }
  }
  async function voir(chemin, afficher, zone = chemin) {
    const ici = () => { const m = montres.get(zone); return m && m.chemin === chemin ? m.texte : null; };
    const avant = ici() === null && garde(chemin);
    if (avant) {
      try { afficher(JSON.parse(avant)); montres.set(zone, { chemin, texte: avant }); } catch { /* gardé illisible */ }
    }
    const d = await appel("GET", chemin);
    const texte = JSON.stringify(d);
    if (texte !== ici()) { afficher(d); montres.set(zone, { chemin, texte }); }
    try { sessionStorage.setItem(CLE + chemin, texte); } catch { /* stockage plein ou coupé */ }
    return d;
  }

  // ---- Une seule fois par page ------------------------------------------
  // Listes longues (entités, services HA) demandées par plusieurs champs.
  const promesses = new Map();
  function uneFois(chemin) {
    if (!promesses.has(chemin)) {
      const p = appel("GET", chemin);
      p.catch(() => promesses.delete(chemin));  // raté : on redemandera
      promesses.set(chemin, p);
    }
    return promesses.get(chemin);
  }

  return {
    get: (chemin) => appel("GET", chemin),
    post: (chemin, corps) => appel("POST", chemin, corps),
    put: (chemin, corps) => appel("PUT", chemin, corps),
    del: (chemin) => appel("DELETE", chemin),
    voir, uneFois,
  };
})();
