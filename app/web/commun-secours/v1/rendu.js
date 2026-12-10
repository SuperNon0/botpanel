/* =========================================================================
   Interface commune v1 — le dessin commun (window.Commun).

   Le MÊME code dessine la page Paramètres d'un site ET l'onglet Paramètres de
   sa fiche dans le hub (2.2) : les deux écrans ne peuvent pas être différents.
   Seule la « source » change (le site lui-même, ou le hub qui passe au site).

   Commun.parametres(el, source, { fiche })   page Paramètres depuis le contrat du site
   Commun.lanceur.ouvrir(source)              liste « Mes sites » (2.6)
   Commun.lanceur.brancher(source)            le logo ouvre la liste
   Commun.bandeau(id, { html, ton, action })  bandeau en haut de page (maintenance, nouvelle version)
   Commun.section(id, dessiner)               section dessinée par le site lui-même (1.3)

   Besoin d'Encre (encre.js) chargé avant. Aucune autre dépendance.
   ========================================================================= */
(() => {
  "use strict";
  const C = (window.Commun = window.Commun || {});
  const E = () => window.Encre;
  const esc = (s) => E().esc(s);
  const ic = (n, c) => E().ic(n, c);

  /* ------------------------------------------------------------ appels */
  /* Appel JSON sur le site (même origine). Les envois portent X-Site: 1 (règle des kits). */
  C.api = async function (methode, url, corps) {
    const o = { method: methode, headers: { Accept: "application/json" }, credentials: "same-origin" };
    if (methode !== "GET") { o.headers["X-Site"] = "1"; o.headers["X-Hub"] = "1"; }
    if (corps !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(corps); }
    let r;
    try { r = await fetch(url, o); } catch (e) { throw new Error("Pas de réseau : réessaie dans un instant."); }
    let d = null;
    try { d = await r.json(); } catch (e) { /* page de connexion, panne */ }
    if (!r.ok || !d || d.ok === false) throw new Error((d && (d.erreur || d.message)) || `Erreur ${r.status}`);
    return d;
  };

  /* Les sources : d'où viennent le contrat et où partent les réglages. */
  C.sourceSite = {
    contrat: () => C.api("GET", "/api/commun/contrat"),
    reglages: (valeurs) => C.api("PUT", "/api/commun/reglages", { valeurs }),
    lire: (quoi) => C.api("GET", `/api/commun/${quoi}`),
    exporter: "/api/commun/donnees/export",
    importer: (corps) => C.api("POST", "/api/commun/donnees/import", corps),
    mesSites: () => C.api("GET", "/api/commun/mes-sites"),
    agirBotpanel: (quoi, corps) => C.api("POST", `/api/commun/botpanel/${quoi}`, corps),
    maj: { lire: "/api/commun/maj", agir: (action) => C.api("POST", `/api/commun/maj/${action}`, {}) },
  };
  C.sourceHub = (siteId, lienSite) => ({
    contrat: () => C.api("GET", `/api/panel/sites/${siteId}/commun/contrat`),
    reglages: (valeurs) => C.api("PUT", `/api/panel/sites/${siteId}/commun/reglages`, { valeurs }),
    lire: (quoi) => C.api("GET", `/api/panel/sites/${siteId}/commun/${quoi}`),
    agirBotpanel: (quoi, corps) => C.api("POST", `/api/panel/sites/${siteId}/commun/botpanel/${quoi}`, corps),
    maj: { lire: `/api/panel/sites/${siteId}/maj`, agir: (action) => C.api("POST", `/api/panel/sites/${siteId}/ordres`, { action }) },
    lienSite,
  });

  /* ------------------------------------------------------------ réglages déclarés (1.3) */
  /* Un réglage = { cle, type: texte|nombre|interrupteur|liste, defaut, phrase, aide, choix: [[v, libellé]] } */
  const aide = (r) => (r.aide ? ` <button type="button" class="q" data-t="${esc(r.phrase)}" data-d="${esc(r.aide)}" aria-label="Aide">?</button>` : "");
  const idChamp = (r) => `cm-r-${r.cle}`;

  function dessinerReglage(r, v) {
    const val = v === undefined || v === null ? r.defaut : v;
    if (r.type === "interrupteur") {
      return `<div class="reg-l"><span class="tx"><b>${esc(r.phrase)}${aide(r)}</b>${r.sous ? `<span>${esc(r.sous)}</span>` : ""}</span>`
        + `<input type="checkbox" class="sw" data-cle="${esc(r.cle)}" aria-label="${esc(r.phrase)}"${val ? " checked" : ""}></div>`;
    }
    if (r.type === "liste") {
      const choix = (r.choix || []).map((c) => (Array.isArray(c) ? c : [c, c]));
      if (choix.length <= 4 && choix.every((c) => String(c[1]).length <= 14)) {
        return `<div class="reg-sec cm-champ"><div class="lbl-mono">${esc(r.phrase)}${aide(r)}</div>`
          + `<div class="seg" role="group" aria-label="${esc(r.phrase)}" data-cle="${esc(r.cle)}">`
          + choix.map(([cv, cl]) => `<button type="button" data-v="${esc(cv)}" class="${String(cv) === String(val) ? "on" : ""}" aria-pressed="${String(cv) === String(val)}">${esc(cl)}</button>`).join("")
          + `</div></div>`;
      }
      return `<div class="reg-sec cm-champ"><label class="lbl" for="${idChamp(r)}">${esc(r.phrase)}${aide(r)}</label>`
        + `<select class="input" id="${idChamp(r)}" data-cle="${esc(r.cle)}">`
        + choix.map(([cv, cl]) => `<option value="${esc(cv)}"${String(cv) === String(val) ? " selected" : ""}>${esc(cl)}</option>`).join("")
        + `</select></div>`;
    }
    const nombre = r.type === "nombre";
    return `<div class="reg-sec cm-champ"><label class="lbl" for="${idChamp(r)}">${esc(r.phrase)}${aide(r)}</label>`
      + `<input class="input" id="${idChamp(r)}" data-cle="${esc(r.cle)}" type="${nombre ? "number" : "text"}"`
      + `${nombre && r.min !== undefined ? ` min="${esc(r.min)}"` : ""}${nombre && r.max !== undefined ? ` max="${esc(r.max)}"` : ""}`
      + ` value="${esc(val)}" autocomplete="off"${nombre ? ' inputmode="numeric"' : ""}></div>`;
  }

  /* Enregistre dès qu'un réglage change (comme Apparence) ; une erreur remet l'ancienne valeur. */
  function brancherReglages(racine, source, sections, valeurs) {
    const types = {};
    sections.forEach((s) => (s.reglages || []).forEach((r) => { types[r.cle] = r; }));
    const envoyer = async (cle, v, annuler) => {
      try {
        const d = await source.reglages({ [cle]: v });
        Object.assign(valeurs, (d && d.valeurs) || { [cle]: v });
        E().toast("Enregistré");
        racine.dispatchEvent(new CustomEvent("commun:reglage", { detail: { cle, valeur: v }, bubbles: true }));
      } catch (e) { annuler(); E().toastErr(e); }
    };
    racine.addEventListener("change", (e) => {
      const el = e.target.closest("[data-cle]");
      if (!el || !types[el.dataset.cle] || el.classList.contains("seg")) return;
      const r = types[el.dataset.cle], avant = valeurs[r.cle] ?? r.defaut;
      let v = el.type === "checkbox" ? el.checked : el.value;
      if (r.type === "nombre") {
        v = Number(v);
        if (!Number.isFinite(v)) { el.value = avant; return E().toastErr(new Error("Un nombre, s'il te plaît.")); }
      }
      envoyer(r.cle, v, () => { if (el.type === "checkbox") el.checked = !!avant; else el.value = avant; });
    });
    racine.addEventListener("click", (e) => {
      const b = e.target.closest(".seg[data-cle] [data-v]");
      if (!b) return;
      const seg = b.closest(".seg"), r = types[seg.dataset.cle];
      if (!r || b.classList.contains("on")) return;
      const allumer = (x) => E().$$("[data-v]", seg).forEach((y) => { y.classList.toggle("on", y === x); y.setAttribute("aria-pressed", y === x); });
      const avant = E().$$("[data-v]", seg).find((y) => y.classList.contains("on"));
      allumer(b);
      envoyer(r.cle, b.dataset.v, () => allumer(avant));
    });
  }

  /* ------------------------------------------------------------ sections dessinées par le site */
  const LIBRES = {};
  C.section = (id, dessiner) => { LIBRES[id] = dessiner; };

  /* ------------------------------------------------------------ sections communes */
  const actif = (k, m) => !!(k.modules && k.modules[m] && k.modules[m].actif);
  const option = (k, m, o, defaut) => {
    const x = k.modules && k.modules[m] && k.modules[m].options;
    return x && o in x ? x[o] : defaut;
  };

  const AIDE_APPARENCE = "Tout s'enregistre dès que tu changes un réglage, et s'applique à tous tes sites et à tous tes appareils.";
  const APPARENCE = `<div class="reg-sec"><div class="lbl-mono">Couleur d'accent</div>
  <div class="pastilles" data-encre-accent role="radiogroup" aria-label="Couleur d'accent">
    <button type="button" class="past" data-v="or" role="radio"><i></i>Or</button><button type="button" class="past" data-v="ambre" role="radio"><i></i>Ambre</button><button type="button" class="past" data-v="corail" role="radio"><i></i>Corail</button><button type="button" class="past" data-v="rose" role="radio"><i></i>Rose</button><button type="button" class="past" data-v="lavande" role="radio"><i></i>Lavande</button>
  </div></div>
<div class="reg-sec"><div class="lbl-mono">Thème</div>
  <div class="seg" data-encre-theme role="group" aria-label="Thème"><button type="button" data-v="auto">Automatique</button><button type="button" data-v="clair">Clair</button><button type="button" data-v="sombre">Sombre</button></div></div>
<div class="reg-sec"><div class="lbl-mono">Taille du texte</div>
  <div class="seg seg-tailles" data-encre-taille role="group" aria-label="Taille du texte"><button type="button" data-v="normale" aria-label="Normale"><span class="t-a t1">A</span></button><button type="button" data-v="grande" aria-label="Grande"><span class="t-a t2">A</span></button><button type="button" data-v="plus-grande" aria-label="Plus grande"><span class="t-a t3">A</span></button><button type="button" data-v="tres-grande" aria-label="Très grande"><span class="t-a t4">A</span></button></div></div>
<div class="reg-sec"><div class="lbl-mono">Confort</div>
  <label class="reg-l"><span class="tx"><b>Contraste renforcé <button type="button" class="q" data-t="Contraste renforcé" data-d="Textes et traits plus marqués." aria-label="Aide">?</button></b></span><input type="checkbox" class="sw" data-encre-interrupteur="contraste" data-oui="renforce" data-non="normal"></label>
  <label class="reg-l"><span class="tx"><b>Moins d'animations <button type="button" class="q" data-t="Moins d'animations" data-d="Les pages et les fenêtres s'affichent sans mouvement." aria-label="Aide">?</button></b></span><input type="checkbox" class="sw" data-encre-interrupteur="mouvement" data-oui="reduit" data-non="normal"></label></div>`;

  function ecranAccueil(nom) {
    const n = esc(nom);
    return `<div class="pwa"><figure class="pwa-ic"><img src="/icone-192.png" width="64" height="64" alt=""><figcaption>${n}</figcaption></figure>
  <div class="pwa-tx"><p data-encre-installer-etat>Utilise l'icône d'installation dans la barre d'adresse, ou le menu du navigateur.</p>
  <button type="button" class="btn pri" data-encre-installer="${n}" hidden>${ic("download", "s18")}Installer</button></div></div>
<div class="faq">
  <details><summary>${ic("help")}Sur iPhone et iPad (Safari)${ic("chev", "s18 chev")}</summary><div class="rep"><p>1. Ouvre ${n} dans Safari.<br>2. Touche le bouton Partager (le carré avec une flèche vers le haut).<br>3. Choisis « Sur l'écran d'accueil », puis « Ajouter ».</p></div></details>
  <details><summary>${ic("help")}Sur Android (Chrome)${ic("chev", "s18 chev")}</summary><div class="rep"><p>1. Touche le bouton « Installer » ci-dessus s'il est affiché.<br>2. Sinon : le menu ⋮ en haut à droite, puis « Installer l'application » (ou « Ajouter à l'écran d'accueil »).</p></div></details>
  <details><summary>${ic("help")}Sur l'ordinateur (Chrome ou Edge)${ic("chev", "s18 chev")}</summary><div class="rep"><p>1. Clique « Installer » ci-dessus, ou l'icône d'installation au bout de la barre d'adresse (un écran avec une flèche).<br>2. Sinon : menu ⋮ → « Caster, enregistrer et partager » → « Installer la page en tant qu'application » (Chrome), ou menu … → « Applications » → « Installer ce site en tant qu'application » (Edge).</p></div></details>
</div>`;
  }

  function monCompte(k) {
    const m = k.moi || {};
    return `<div class="liste-r"><div class="li"><span class="li-ic acc">${ic("user")}</span><span class="tx">${esc(m.nom || m.email || "")}<small>${esc(m.email || "")}</small></span>${m.admin ? '<span class="cm-ici">Admin</span>' : ""}</div></div>
<div class="cm-actions"><a class="btn sm" href="${esc((k.site && k.site.hub) || "")}/parametres#compte">${ic("external", "s16")}Gérer mon compte</a></div>`;
  }

  function donnees(k, source) {
    const imp = option(k, "donnees", "import", true);
    return `<div class="cm-actions">${source.exporter ? `<a class="btn sm" href="${esc(source.exporter)}" download>${ic("download", "s16")}Exporter</a>` : `<span class="statut">L'export se fait depuis le site.</span>`}
${imp && source.importer ? `<button type="button" class="btn sm gh" data-cm-importer>${ic("upload", "s16")}Importer…</button>` : ""}</div>
`;
  }

  /* ------------------------------------------------------------ Claude (MCP) (module à la carte) */
  /* Paramètres → Claude (MCP) : le même écran pour le hub et pour chaque site.
     - un bouton coloré « Se connecter à Claude » (copie le lien et ouvre les connecteurs de Claude), le lien
       à côté, le pas à pas dans le « ? » ;
     - ce que Claude peut faire, rangé Lire / Modifier / Supprimer (capacites = [{titre, genre}], donné par
       le kit : kit.capacites_mcp() / capacitesMcp(), ou par le hub pour son outil « sites ») ;
     - « Déconnecter Claude » en rouge, si o.deconnecter est donné (pas dans la fiche d'un site vue du hub).
     o = { lien, capacites, deconnecter: async () => message } */
  let bpNumero = 0;
  const CONNECTEURS_CLAUDE = "https://claude.ai/customize/connectors";
  const GENRES_CLAUDE = [
    ["lire", "Lire", "eye", "Ce que Claude peut regarder, sans rien changer."],
    ["modifier", "Modifier", "edit", "Ce que Claude peut changer. Pour ce qui compte, il demande d'abord ton accord dans la conversation."],
    ["supprimer", "Supprimer", "trash", "Ce que Claude peut effacer, toujours après ton accord."],
  ];
  C.claude = function (el, o) {
    const B = E().bulles, id = `cl${++bpNumero}`, lien = o.lien || "";
    B[`${id}-tuto`] = { t: "Brancher Claude", d: "Une seule fois, sur claude.ai : ensuite Claude retrouve ce site dans toutes tes conversations.",
      k: "Pas à pas", pre: "1. Touche « Se connecter à Claude » : le lien est copié et Claude s'ouvre sur ses connecteurs.\n"
        + "2. Choisis « Ajouter un connecteur personnalisé ».\n3. Colle le lien, puis « Ajouter ».\n"
        + "4. Touche « Se connecter » à côté du nouveau connecteur.\n5. La page « Autoriser Claude ? » s'ouvre : réponds Autoriser." };
    const caps = o.capacites || [];
    let h = `<div class="cm-cl-co">
  <a class="btn pri" href="${CONNECTEURS_CLAUDE}" target="_blank" rel="noopener" data-cl-co>${ic("plug", "s18")}Se connecter à Claude</a>
  <span class="cm-cl-lien"><span class="mono">${esc(lien)}</span><button type="button" class="ib" data-cl-copier aria-label="Copier le lien">${ic("copy", "s16")}</button></span>
  <button type="button" class="q" data-q="${id}-tuto" aria-label="Comment faire">?</button></div>`;
    for (const [g, titre, icone, aide] of GENRES_CLAUDE) {
      const l = caps.filter((c) => (c.genre || "modifier") === g);
      if (!l.length) continue;
      B[`${id}-${g}`] = { t: titre, d: aide };
      h += `<div class="reg-g cm-bp-g">${titre} <button type="button" class="q" data-q="${id}-${g}" aria-label="Aide">?</button></div>
<div class="liste-r">${l.map((c) => `<div class="li"><span class="li-ic${g === "supprimer" ? " err" : " acc"}">${ic(icone)}</span><span class="tx">${esc(c.titre)}</span></div>`).join("")}</div>`;
    }
    if (o.deconnecter) h += `<div class="cm-actions cm-cl-deco"><button type="button" class="btn dn plein" data-cl-deco>${ic("logout", "s18")}Déconnecter Claude</button></div>`;
    el.innerHTML = h;
    const copier = async () => {
      try { await navigator.clipboard.writeText(lien); return true; } catch (e) { return false; }
    };
    el.querySelector("[data-cl-co]").addEventListener("click", () => {
      // Le lien s'ouvre tout de suite (pas de blocage de fenêtre) ; la copie suit.
      copier().then((ok) => E().toast(ok ? "Lien copié : dans Claude, « Ajouter un connecteur personnalisé » puis colle-le."
        : "Copie impossible ici : utilise le bouton à côté du lien."));
    });
    el.querySelector("[data-cl-copier]").addEventListener("click", (e) => E().copier(lien, e.currentTarget));
    const deco = el.querySelector("[data-cl-deco]");
    if (deco) deco.addEventListener("click", async () => {
      const ok = await E().confirmer("Déconnecter Claude ?", { titre: "Claude (MCP)", ok: "Déconnecter", danger: true,
        detail: "Il faudra refaire « Se connecter » dans Claude." });
      if (!ok) return;
      try { E().toast((await o.deconnecter()) || "Claude est déconnecté."); } catch (x) { E().toastErr(x); }
    });
  };

  /* ------------------------------------------------------------ BotPanel (module à la carte) */
  /* Paramètres → BotPanel : une ligne par message (titre, prêt ou à créer, « ? », « ⋯ »). Tout le détail
     (quand il part, nom, message, variables, adresses) est dans la bulle « ? » : règle de Noë, rien d'écrit
     sous les lignes. Le même dessin sert au hub pour ses propres notifications (modèle de référence).
     src = { lire(), agir(quoi, corps) }. */
  function texteFiche(n) {
    const l = [`Nom : ${n.titre}`, `Slug : ${n.slug}`, `Message :`, n.message, ""];
    if ((n.variables || []).length) l.push("Variables :", ...n.variables.map((v) => `  {var:${v.nom}} : ${v.texte}`), "");
    (n.boutons || []).forEach((b) => l.push(`Bouton « ${b.libelle} » : webhook ${b.url}`, `  Données JSON : ${JSON.stringify(b.donnees || {})}`));
    return l.join("\n").trim();
  }
  C.botpanel = async function (el, src) {
    el.innerHTML = `<div class="liste-r"><div class="li"><span class="sk" style="height: 34px; width: 100%"></span></div></div>`;
    let d;
    try { d = await src.lire(); } catch (e) { el.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; return; }
    const existe = Array.isArray(d.existe) ? new Set(d.existe) : null;
    const notifs = d.notifications || [], actions = d.actions || [];
    const B = E().bulles, id = `bp${++bpNumero}`;
    notifs.forEach((n, i) => {
      const vars = (n.variables || []).map((v) => `{var:${v.nom}}  ${v.texte}`).join("\n");
      const boutons = (n.boutons || []).map((b) => `« ${b.libelle} »`).join(", ");
      B[`${id}-n${i}`] = { t: n.titre, d: n.quand || "", k: "À mettre dans BotPanel",
        pre: `Nom : ${n.slug}\n\nMessage :\n${n.message}${vars ? `\n\nVariables :\n${vars}` : ""}${boutons ? `\n\nBoutons : ${boutons}` : ""}` };
    });
    actions.forEach((a, i) => {
      B[`${id}-a${i}`] = { t: a.titre, d: "Un bouton ou une commande BotPanel lance cette action sur le site. La Passerelle vérifie d'abord que l'appel vient bien de BotPanel.",
        k: "Webhook à mettre dans BotPanel", pre: `Adresse :\n${a.url}\n\nDonnées JSON :\n${JSON.stringify(a.modele || {})}` };
    });
    B[`${id}-aide`] = { t: "Messages envoyés", d: "Les messages que ce site t'envoie sur Discord, par BotPanel. « Prête » : elle existe déjà dans BotPanel. « À créer » : touche ⋯ pour la créer, ou copier sa fiche." };
    B[`${id}-actions`] = { t: "Ce que Discord peut faire ici", d: "Les boutons et commandes de BotPanel qui agissent sur ce site. Touche ⋯ pour copier l'adresse à mettre dans BotPanel, ou pour essayer." };
    const etat = (slug) => existe === null ? "" : existe.has(slug) ? "Prête dans BotPanel" : "À créer dans BotPanel";
    const ligne = (icone, titre, sous, q, cle, attention) => `<div class="li"><span class="li-ic acc">${ic(icone)}</span>
  <span class="tx">${esc(titre)}${sous ? `<small${attention ? ' class="cm-bp-attention"' : ""}>${esc(sous)}</small>` : ""}</span>
  <button type="button" class="q" data-q="${q}" aria-label="Détails">?</button>
  ${src.agir ? `<button type="button" class="ib" data-bp-menu="${cle}" aria-label="Actions">${ic("dots")}</button>` : ""}</div>`;
    let h = "";
    if (d.actif === false) h += `<p class="statut warn">BotPanel est coupé pour ce site : rien ne part.</p>`;
    if (d.botpanel) h += `<p class="statut warn">${esc(d.botpanel)}</p>`;
    if (notifs.length) h += `<div class="reg-g cm-bp-g">Messages envoyés <button type="button" class="q" data-q="${id}-aide" aria-label="Aide">?</button></div>
<div class="liste-r">${notifs.map((n, i) => ligne("bell", n.titre, etat(n.slug), `${id}-n${i}`, `n${i}`, existe !== null && !existe.has(n.slug))).join("")}</div>`;
    if (actions.length) h += `<div class="reg-g cm-bp-g">Ce que Discord peut faire ici <button type="button" class="q" data-q="${id}-actions" aria-label="Aide">?</button></div>
<div class="liste-r">${actions.map((a, i) => ligne("play", a.titre, "", `${id}-a${i}`, `a${i}`, false)).join("")}</div>`;
    if (!notifs.length && !actions.length) h += `<div class="vide">${ic("bell")}<b>Rien pour l'instant</b><span>Ce site n'envoie aucun message sur Discord.</span></div>`;
    el.innerHTML = h;
    const agir = async (quoi, corps, recharger) => {
      try { E().toast((await src.agir(quoi, corps)).message || "Fait."); if (recharger) C.botpanel(el, src); }
      catch (e) { E().toastErr(e); }
    };
    E().$$("[data-bp-menu]", el).forEach((b) => b.addEventListener("click", () => {
      const type = b.dataset.bpMenu[0], i = +b.dataset.bpMenu.slice(1);
      if (type === "n") {
        const n = notifs[i];
        E().menu(b, [
          !(existe && existe.has(n.slug)) ? { texte: "Créer dans BotPanel", icone: "plus", action: () => agir("creer", { slug: n.slug }, true) } : null,
          { texte: "Envoyer un essai", icone: "bell", action: () => agir("essai", { slug: n.slug }) },
          { texte: "Copier la fiche", icone: "copy", action: () => E().copier(texteFiche(n), b) },
        ].filter(Boolean), { titre: n.titre });
      } else {
        const a = actions[i];
        E().menu(b, [
          { texte: "Essayer", icone: "play", action: async () => {
            const donnees = {};
            for (const v of a.donnees || []) {
              const r = await E().demander(a.titre, { label: v.texte, ok: "Continuer" });
              if (r === null || r === undefined) return;
              donnees[v.nom] = r;
            }
            agir("essai-action", { action: a.nom, donnees });
          } },
          { texte: "Copier l'adresse", icone: "copy", action: () => E().copier(a.url, b) },
          { texte: "Copier les données", icone: "copy", action: () => E().copier(JSON.stringify(a.modele || {}), b) },
        ], { titre: a.titre });
      }
    }));
  };

  /* La liste des sections, rangées comme la page Paramètres du hub (groupes de la charte). */
  function sectionsDe(k, source, fiche) {
    const moi = k.moi || {}, admin = fiche || !!moi.admin, out = [];
    const nom = (k.site && k.site.nom) || "Ce site";
    if (!fiche) {
      out.push({ id: "apparence", titre: "Apparence", icone: "palette", groupe: "compte", sous: "Couleur, thème, texte, pour tous les sites", html: APPARENCE, aide: AIDE_APPARENCE });
      if (k.identite && k.identite.mode === "plusieurs" && moi.email)
        out.push({ id: "compte", titre: "Mon compte", icone: "user", groupe: "compte", sous: moi.email, html: monCompte(k), aide: "Ton compte est le même sur tous les sites : il se gère dans la Passerelle." });
      if (actif(k, "ecran_accueil"))
        out.push({ id: "ecran-accueil", titre: "Ajouter à l'écran d'accueil", icone: "download", groupe: "compte", sous: "Installer comme une appli", html: ecranAccueil(nom), aide: `${nom} s'installe comme une appli, sans store, avec sa propre icône : sur le téléphone, la tablette et l'ordinateur.` });
    }
    (k.sections || []).forEach((s) => {
      if (s.admin && !admin) return;
      out.push({ ...s, groupe: s.groupe || "site", declaree: true });
    });
    if (admin) {
      if (actif(k, "donnees")) out.push({ id: "donnees", titre: "Mes données", icone: "layers", groupe: "administration", sous: "Exporter, importer", html: donnees(k, source),
        aide: `Toutes les données de ${nom} dans un seul fichier, pour les garder ou les remettre.${option(k, "donnees", "import", true) ? "" : " L'import est coupé pour ce site."}` });
      if (actif(k, "mcp")) out.push({ id: "claude", titre: "Claude (MCP)", icone: "chat", groupe: "administration", sous: "Brancher Claude sur ce site", html: `<div data-cm-claude></div>`,
        aide: `Branche Claude sur ${nom} : il lit l'état du site et utilise ses outils, toujours après ton accord pour ce qui change quelque chose.`,
 });
      const bp = k.botpanel || {};
      if (actif(k, "botpanel") && (bp.notifications || bp.actions)) out.push({ id: "botpanel", titre: "BotPanel", icone: "bell", groupe: "administration",
        sous: [bp.notifications ? `${bp.notifications} notification${bp.notifications > 1 ? "s" : ""}` : "", bp.actions ? `${bp.actions} action${bp.actions > 1 ? "s" : ""}` : ""].filter(Boolean).join(", "), charger: "botpanel" });
      if (actif(k, "journal")) out.push({ id: "erreurs", titre: "Journal et erreurs", icone: "clock", groupe: "administration", sous: "Erreurs et ce qui s'est passé", charger: "erreurs" });
      if (actif(k, "maj")) out.push({ id: "maj", titre: "Mise à jour", icone: "download", groupe: "administration", sous: "Nouveautés, mise à jour",
        aide: `${nom} se met à jour ici ou depuis le panel de la Passerelle : même chose, même fenêtre. Une sauvegarde est faite d'abord ; si le site ne redémarre pas, il revient tout seul à la version d'avant.`,
        charger: "maj" });
      if (actif(k, "maintenance")) {
        const mt = k.maintenance || {};
        out.push({ id: "maintenance", titre: "Maintenance", icone: "wrench", groupe: "administration", sous: mt.actif ? "En cours" : "Le site est ouvert",
          aide: "Pendant une maintenance, les admins voient le site, les autres une page d'attente. Elle se lance et s'arrête depuis le panel.",
          html: `<p class="statut${mt.actif ? " warn" : " ok"}">${mt.actif ? `Maintenance en cours${mt.message ? ` : « ${esc(mt.message)} »` : ""}` : "Le site est ouvert à tous."}</p>` });
      }
    }
    if (actif(k, "version")) out.push({ id: "version", titre: "Version et nouveautés", icone: "sparkle", groupe: "version", sous: `Version ${(k.site && k.site.version) || "?"}`, charger: "nouveautes" });
    if (actif(k, "aide") && !fiche) out.push({ id: "aide", titre: "Aide et à propos", icone: "help", groupe: "aide", sous: nom,
      aide: "Ce site fait partie de tes sites de la Passerelle : touche le logo en haut pour passer à un autre site. Les « ? » expliquent chaque réglage.",
      html: `<p class="statut">${esc(nom)}, version ${esc((k.site && k.site.version) || "?")}</p>` });
    return out;
  }

  const GROUPES = [["compte", "Mon compte"], ["site", "Ce site"], ["administration", "Administration"], ["version", ""], ["aide", ""]];

  async function chargerListe(el, source, quoi, k) {
    if (quoi === "maj") return C.maj(el, { ...(source.maj || C.sourceSite.maj), nom: (k && k.site && k.site.nom) || "",
      panel: source === C.sourceSite && k && k.site && k.site.hub ? `${k.site.hub}/panel` : "" });
    if (quoi === "botpanel") return C.botpanel(el, { lire: () => source.lire("botpanel"), agir: source.agirBotpanel });
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    try {
      const d = await source.lire(quoi);
      if (quoi === "nouveautes") {
        const l = d.nouveautes || [];
        el.innerHTML = l.length ? `<div class="cm-nouv">${l.slice(0, 20).map((n) => `<div class="cm-n"><div class="lbl-mono">${esc(n.version || "")}${n.date ? ` · ${esc(n.date)}` : ""}</div><b>${esc(n.titre || "")}</b>${n.resume ? `<p class="muted">${esc(n.resume)}</p>` : ""}${[...(n.points || []), ...(n.ajouts || [])].length ? `<ul>${[...(n.points || []), ...(n.ajouts || [])].map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}${(n.corrections || []).length ? `<p class="muted petit">Corrigé : ${n.corrections.map(esc).join(" · ")}</p>` : ""}</div>`).join("")}</div>`
          : `<div class="vide">${ic("sparkle")}<b>Rien de noté pour l'instant</b></div>`;
      } else {
        const l = d.erreurs || [];
        el.innerHTML = (l.length ? `<div class="liste-r">${l.slice(0, 50).map((x) => `<div class="li"><span class="li-ic err">${ic("alert")}</span><span class="tx">${esc(x.message)}<small>${esc(x.quand || "")}${x.chemin ? ` · ${esc(x.chemin)}` : ""}</small></span></div>`).join("")}</div>`
          : `<div class="vide">${ic("check")}<b>Aucune erreur</b><span>Tout va bien.</span></div>`) + `<div data-cm-evts></div>`;
        // Ce qui s'est passé : les événements du site (modules qui se parlent). Un vieux kit n'en a pas : rien.
        source.lire("evenements").then((e) => {
          const ev = (e && e.evenements) || [], zone = el.querySelector("[data-cm-evts]");
          if (!ev.length || !zone) return;
          zone.innerHTML = `<div class="lbl-mono" style="margin-top: 18px">Ce qui s'est passé</div><div class="liste-r">${ev.slice(0, 30).map((x) => `<div class="li"><span class="li-ic">${ic("clock")}</span><span class="tx"><span class="mono">${esc(x.nom)}</span>${x.id !== undefined ? ` n° ${esc(x.id)}` : ""}${x.action ? ` · ${esc(x.action)}` : ""}<small>${esc(x.quand || "")} · ${esc(x.qui || "")}${x.via && x.via !== "site" ? ` · par ${esc(x.via)}` : ""}</small></span></div>`).join("")}</div>`;
        }).catch(() => {});
      }
    } catch (e) { el.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; }
  }

  /* Dessine la page Paramètres dans el. options.fiche : vue du hub (pas de section personnelle). */
  C.parametres = async function (el, source = C.sourceSite, options = {}) {
    const fiche = !!options.fiche;
    let k;
    el.innerHTML = `<p class="statut">Chargement des paramètres…</p>`;
    try { k = await source.contrat(); } catch (e) {
      el.innerHTML = `<div class="vide">${ic("alert")}<b>Paramètres indisponibles</b><span>${esc(e.message)}</span></div>`;
      return null;
    }
    const valeurs = { ...(k.valeurs || {}) };
    const secs = sectionsDe(k, source, fiche);
    const liste = GROUPES.map(([gid, gt]) => {
      const s = secs.filter((x) => x.groupe === gid);
      if (!s.length) return "";
      return `<div data-groupe-reg="${gid}">${gt ? `<div class="reg-g">${gt}</div>` : ""}<div class="liste-r">`
        + s.map((x, i) => `<a class="li" href="#${esc(x.id)}" data-reg="${esc(x.id)}"><span class="li-ic${i === 0 && (gid === "compte" || gid === "site") ? " acc" : ""}">${ic(x.icone || "gear")}</span><span class="tx">${esc(x.titre)}<small>${esc(x.sous || "")}</small></span>${ic("chev", "s18 muted")}</a>`).join("")
        + `</div></div>`;
    }).join("");
    const panneaux = secs.map((x) => {
      let corps = x.html || "", aideSec = x.aide || "";
      if (x.declaree) {
        aideSec = [x.aide || x.intro || "", x.libre && fiche ? "Sur le site, cette section a sa propre présentation ; ici, ses réglages sous leur forme commune." : ""].filter(Boolean).join(" ");
        corps = (x.libre && !fiche ? `<div data-cm-libre="${esc(x.id)}"></div>` : "")
          + (x.libre && fiche && source.lienSite ? `<div class="cm-actions"><a class="btn sm gh" href="${esc(source.lienSite)}/parametres#${esc(x.id)}" target="_blank" rel="noopener">${ic("external", "s16")}L'ouvrir sur le site</a></div>` : "")
          // Une section libre se dessine elle-même sur le site ; ses réglages déclarés sont montrés sous
          // la forme commune dans le hub (le hub ne lance jamais le code d'un site), ou si elle n'a pas de dessin.
          + (!x.libre || fiche || !LIBRES[x.id] ? (x.reglages || []).map((r) => dessinerReglage(r, valeurs[r.cle])).join("") : "");
      }
      if (x.charger) corps = `<div data-cm-charger="${x.charger}"></div>`;
      let q = "";
      if (aideSec || x.pre) {
        E().bulles[`cm-sec-${x.id}`] = { t: x.titre, d: aideSec, pre: x.pre || "", k: x.k || "" };
        q = ` <button type="button" class="q" data-q="cm-sec-${esc(x.id)}" aria-label="Aide">?</button>`;
      }
      return `<section class="carte reg-panneau" data-panneau="${esc(x.id)}" hidden><h2>${ic(x.icone || "gear", "s22 acc")}${esc(x.titre)}${q}</h2>${corps}</section>`;
    }).join("");
    const sortie = !fiche ? `<div><div class="liste-r"><a class="li dn" href="${esc((k.site && k.site.hub) || "")}/deconnexion"><span class="li-ic">${ic("logout")}</span><span class="tx">Se déconnecter<small>De tous les sites</small></span></a></div></div>` : "";
    el.innerHTML = `<div class="reglages" data-encre-parametres${fiche ? ' data-cm-fiche' : ""}>
  <div class="reg-liste"><label class="champ reg-cherche">${ic("search", "s18")}<input type="search" placeholder="Chercher un réglage…" aria-label="Chercher un réglage" data-encre-parametres-filtre></label>${liste}${sortie}</div>
  <div class="reg-det"><a class="btn sm gh reg-retour" href="#">${ic("chevl", "s18")}Paramètres</a>${panneaux}</div></div>`;
    const reg = el.firstElementChild;
    if (fiche) {
      // Dans la fiche, l'adresse garde #parametres (l'onglet) : le panneau se choisit sans toucher à l'adresse.
      reg.classList.add("cm-sans-hash");
      const montrer = (id) => {
        E().$$(".reg-panneau", reg).forEach((p) => { p.hidden = p.dataset.panneau !== id; });
        E().$$("[data-reg]", reg).forEach((a) => a.classList.toggle("on", a.dataset.reg === id));
        reg.classList.add("detail");
      };
      reg.addEventListener("click", (e) => {
        const a = e.target.closest("[data-reg]");
        if (a) { e.preventDefault(); montrer(a.dataset.reg); }
        if (e.target.closest(".reg-retour")) { e.preventDefault(); reg.classList.remove("detail"); }
      });
      if (secs[0]) { montrer(secs[0].id); reg.classList.remove("detail"); }
      const champ = reg.querySelector("[data-encre-parametres-filtre]");
      champ.addEventListener("input", () => {
        const q = E().recherche && champ.value.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
        E().$$(".reg-liste .li", reg).forEach((li) => { li.hidden = !!q && !li.textContent.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().includes(q); });
      });
    } else {
      E().parametres.brancher(reg);
      if (E().apparence && E().apparence.marquer) E().apparence.marquer(reg);
    }
    brancherReglages(reg, source, k.sections || [], valeurs);
    E().$$("[data-cm-charger]", reg).forEach((x) => chargerListe(x, source, x.dataset.cmCharger, k));
    E().$$("[data-cm-libre]", reg).forEach((x) => {
      const f = LIBRES[x.dataset.cmLibre];
      if (!f) return;
      try {
        f(x, { valeurs, contrat: k, enregistrer: async (v) => { const d = await source.reglages(v); Object.assign(valeurs, (d && d.valeurs) || v); return d; } });
      } catch (e) { x.innerHTML = `<p class="statut err">${esc(e.message)}</p>`; }
    });
    const imp = reg.querySelector("[data-cm-importer]");
    if (imp) imp.addEventListener("click", () => importer(source));
    E().$$("[data-cm-copier]", reg).forEach((b) => b.addEventListener("click", () => E().copier(b.dataset.cmCopier, b)));
    const zoneClaude = reg.querySelector("[data-cm-claude]");
    if (zoneClaude) C.claude(zoneClaude, { lien: `${fiche ? (source.lienSite || "") : location.origin}/api/mcp`,
      capacites: (k.mcp && k.mcp.capacites) || [],
      deconnecter: fiche ? null : async () => { await C.api("POST", "/api/mcp/oauth/deconnecter", {}); return "Claude est déconnecté de ce site."; } });
    C.contrat = C.contrat || k;
    return k;
  };

  /* Import commun : choisir le fichier, voir l'aperçu, confirmer (format <site>-export/1). */
  function importer(source) {
    const entree = document.createElement("input");
    entree.type = "file";
    entree.accept = "application/json,.json";
    entree.addEventListener("change", async () => {
      const f = entree.files && entree.files[0];
      if (!f) return;
      let donnees;
      try { donnees = JSON.parse(await f.text()); } catch (e) { return E().toastErr(new Error("Ce fichier n'est pas un export lisible.")); }
      try {
        const a = await source.importer({ donnees, confirmer: false });
        const ok = await E().confirmer(a.apercu || "Remplacer les données par celles du fichier ?",
          { titre: "Importer", ok: "Importer", danger: true, detail: "Une sauvegarde de l'état actuel est faite d'abord." });
        if (!ok) return;
        const r = await source.importer({ donnees, confirmer: true });
        E().toast(r.message || "Import fait.");
      } catch (e) { E().toastErr(e); }
    });
    entree.click();
  }

  /* ------------------------------------------------------------ lanceur (2.6) */
  /* Appui long sur un lien (téléphone) : ouvre à part. Encre.appuiLong ignore les liens, d'où celui-ci. */
  function appuiLongLien(racine, surAppui) {
    let t = null, x0 = 0, y0 = 0, fait = false;
    const stop = () => { clearTimeout(t); t = null; };
    racine.addEventListener("pointerdown", (e) => {
      const a = e.target.closest("a.li");
      if (!a || e.pointerType === "mouse") return;
      x0 = e.clientX; y0 = e.clientY; fait = false; stop();
      t = setTimeout(() => { t = null; fait = true; E().vibrer(12); surAppui(a); }, 480);
    });
    racine.addEventListener("pointermove", (e) => { if (t && (Math.abs(e.clientX - x0) > 9 || Math.abs(e.clientY - y0) > 9)) stop(); }, { passive: true });
    ["pointerup", "pointercancel"].forEach((n) => racine.addEventListener(n, stop));
    racine.addEventListener("click", (e) => { if (fait) { e.preventDefault(); e.stopPropagation(); fait = false; } }, true);
    racine.addEventListener("contextmenu", (e) => { if (e.target.closest("a.li")) e.preventDefault(); });
  }

  const CACHE_SITES = "commun-mes-sites";
  C.lanceur = {
    _source: null,
    async liste(source) {
      try {
        const d = await source.mesSites();
        try { localStorage.setItem(CACHE_SITES, JSON.stringify(d.sites || [])); } catch (e) { /* plein */ }
        return { sites: d.sites || [], horsLigne: false };
      } catch (e) {
        let l = [];
        try { l = JSON.parse(localStorage.getItem(CACHE_SITES) || "[]") || []; } catch (x) { /* rien */ }
        return { sites: l, horsLigne: true };
      }
    },
    async ouvrir(source = this._source || C.sourceSite) {
      const f = E().feuille({ titre: "Mes sites", html: `<p class="statut">Chargement…</p>`, classe: "cm-lanceur" });
      const { sites, horsLigne } = await this.liste(source);
      const html = (sites.length ? `<div class="liste-r cm-sites">${sites.map((s) => {
        const ici = s.actuel || (s.lien && new URL(s.lien, location.href).host === location.host);
        return `<a class="li${ici ? " on" : ""}" href="${esc(s.lien)}"${ici ? ' aria-current="page"' : ""}><span class="li-ic${ici ? " acc" : ""}">${ic(s.icone || "compass")}</span><span class="tx">${esc(s.nom)}<small>${esc(s.description || new URL(s.lien, location.href).host)}</small></span>${ici ? '<span class="cm-ici">Ici</span>' : ic("chev", "s18 muted")}</a>`;
      }).join("")}</div>` : `<div class="vide">${ic("compass")}<b>Liste indisponible</b><span>La Passerelle ne répond pas pour l'instant.</span></div>`)
        + (horsLigne && sites.length ? `<p class="statut">Liste gardée sur cet appareil (la Passerelle ne répond pas).</p>` : "")
        + `<p class="statut cm-astuce">Appui long ou Ctrl+clic : ouvrir à part.</p>`;
      f.corps.innerHTML = html;
      appuiLongLien(f.corps, (a) => window.open(a.href, "_blank", "noopener"));
      return f;
    },
    /* Le logo (ou tout [data-commun-lanceur]) ouvre la liste. Ctrl+clic garde le lien normal. */
    brancher(source) {
      this._source = source;
      document.addEventListener("click", (e) => {
        const a = e.target.closest("[data-commun-lanceur], [data-commun-marque], .top .brand, .side .brand");
        if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        this.ouvrir(source);
      });
      E().$$("[data-commun-lanceur], [data-commun-marque], .top .brand, .side .brand").forEach((a) => {
        a.setAttribute("aria-haspopup", "dialog");
        a.setAttribute("title", "Mes sites");
      });
    },
  };

  /* ------------------------------------------------------------ fenêtre d'avancement (mise à jour) */
  /* Commun.tache.suivre({ titre, url, petit }) : suit une mise à jour. Une fenêtre avec les étapes, qu'on
     réduit en pastille en bas à gauche (barre de progression ; un clic la rouvre). Plusieurs mises à jour
     en même temps : les pastilles s'empilent (trois visibles, puis « +N »). url rend l'état commun de mise
     à jour (le même partout : /api/maj du hub, /api/panel/sites/<id>/maj, /api/commun/maj d'un site).
     Les suivis sont gardés le temps de l'onglet : les pastilles reviennent après un changement de page ou
     un rechargement (Commun.tache.reprendre()). Quand tout est fini sans erreur, la page se recharge. */
  C.tache = (() => {
    const CLE = "cm-taches", FIN = "cm-tache-fin", PETIT = "cm-tache-petit", VISIBLES = 3;
    const ETAPES_MAJ = ["Sauvegarde des données", "Préparation", "Téléchargement du nouveau code", "Installation et redémarrage", "Terminé"];
    const ETAPES_RETOUR = ["Préparation", "Retour à la version d'avant", "Redémarrage", "Terminé"];
    const PCT_MAJ = { 1: 20, 2: 35, 3: 50, 4: 75, 5: 85 };
    let taches = [];          // { id, titre, url, depuis, vu, pct, vue, journal, minuterie }
    let ouverte = null;       // { t, f } : la fenêtre ouverte
    let pile = null;

    const garder = () => {
      try { sessionStorage.setItem(CLE, JSON.stringify(taches.map((t) => ({ titre: t.titre, url: t.url, depuis: t.depuis, vu: t.vu, vue: t.vue && t.vue.fini ? t.vue : null })))); } catch (e) {}
    };
    const petitVoulu = () => { try { return localStorage.getItem(PETIT) === "1"; } catch (e) { return false; } };
    const retenirPetit = (v) => { try { localStorage.setItem(PETIT, v ? "1" : "0"); } catch (e) {} };
    const enCours = (t) => !(t.vue && t.vue.fini);

    /* L'état commun → { pct, texte, ton, fini, etape, etapes, erreurEtape }. */
    function lire(t, e) {
      const m = e.maj || {}, j = e.journal || "", age = Date.now() - t.depuis;
      let etat = m.etat || "";
      // Juste après le lancement, le dernier résultat peut être l'ancien : on attend d'avoir vu la nouvelle.
      if ((etat === "fini" || etat === "echec" || !etat) && !t.vu && age < 25000) etat = "en_attente";
      if (etat === "en_attente" || etat === "en_cours") t.vu = true;
      const retour = m.action === "revenir";
      const etapes = retour ? ETAPES_RETOUR : ETAPES_MAJ;
      if (etat === "fini") return { pct: 100, texte: "Terminé", ton: "ok", fini: true, etapes, etape: etapes.length };
      if (etat === "echec") {
        return { pct: t.pct || 0, texte: m.message || "La mise à jour n'a pas marché.", ton: "err", fini: true, etapes,
          etape: t.vue ? t.vue.etape : 0, erreur: true };
      }
      if (etat === "en_attente") return { pct: 5, texte: e.service === false ? "En attente de l'agent…" : "Démarrage…", ton: "", etapes, etape: 0 };
      if (retour) return { pct: Math.max(t.pct || 0, 50), texte: "Retour à la version d'avant…", ton: "", etapes, etape: 1 };
      const n = [...j.matchAll(/^(\d)\. /gm)].map((x) => +x[1]).pop();
      if (n === 5) return { pct: Math.max(t.pct || 0, PCT_MAJ[5]), texte: "Ça n'a pas démarré : retour à la version d'avant…", ton: "warn", etapes, etape: 3, secours: true };
      if (PCT_MAJ[n]) return { pct: Math.max(t.pct || 0, PCT_MAJ[n]), texte: `${etapes[n - 1]}…`, ton: "", etapes, etape: n - 1 };
      return { pct: Math.max(t.pct || 0, Math.min(90, 10 + Math.round(age / 3000))), texte: "En cours…", ton: "", etapes, etape: 0 };
    }

    const icone = (v) => (v.ton === "err" ? ic("alert", "s18") : v.ton === "ok" ? ic("check", "s18") : ic("spin", "s18 tourne"));
    const classeBarre = (v) => (v.ton === "err" ? "cm-t-err" : v.ton === "ok" ? "ok" : "acc");

    /* La fenêtre : les étapes, une barre, le déroulé replié. */
    function dessinerFenetre() {
      if (!ouverte || ouverte.f.ferme) return;
      const { t, f } = ouverte, v = t.vue || { pct: 5, texte: "Démarrage…", ton: "", etapes: ETAPES_MAJ, etape: 0 };
      const c = f.el;
      c.querySelector("[data-t-ic]").innerHTML = icone(v);
      c.querySelector("[data-t-ic]").className = `cm-t-ic ${v.ton}`;
      c.querySelector("[data-t-texte]").textContent = v.ton === "err" ? "Échec" : v.ton === "ok" ? "Terminé" : v.texte.replace(/…$/, "");
      c.querySelector("[data-t-pct]").textContent = `${v.pct} %`;
      const pg = c.querySelector(".pg");
      pg.className = `pg epais ${classeBarre(v)}`;
      pg.firstElementChild.style.width = `${v.pct}%`;
      const etapes = v.etapes || ETAPES_MAJ;
      c.querySelector("[data-t-etapes]").innerHTML = etapes.map((nom, i) => {
        let etat = i < v.etape ? "fait" : i === v.etape ? "actuelle" : "";
        if (v.ton === "ok") etat = "fait";
        if (v.erreur && i === v.etape) etat = "rate";
        if (v.secours && i === v.etape) etat = "rate";
        const signe = etat === "fait" ? ic("check", "s16") : etat === "rate" ? ic("x", "s16") : etat === "actuelle" ? ic("spin", "s16 tourne") : `<span>${i + 1}</span>`;
        return `<li class="${etat}"><span class="cm-t-pt">${signe}</span><span>${esc(nom)}</span></li>`;
      }).join("") + (v.secours ? `<li class="actuelle"><span class="cm-t-pt">${ic("undo", "s16")}</span><span>Retour à la version d'avant</span></li>` : "");
      const msg = c.querySelector("[data-t-msg]");
      msg.hidden = v.ton !== "err";
      msg.textContent = v.ton === "err" ? v.texte : "";
      const pre = c.querySelector("[data-t-journal]");
      if (t.journal && pre.textContent !== t.journal) {
        const bas = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 8;
        pre.textContent = t.journal;
        if (bas) pre.scrollTop = pre.scrollHeight;
      }
      c.querySelector("[data-t-det]").hidden = !t.journal;
      c.querySelector("[data-t-reduire]").hidden = !enCours(t);
      c.querySelector("[data-t-fermer]").hidden = enCours(t);
    }

    /* Les pastilles, empilées en bas à gauche : les plus récentes en bas, trois visibles. */
    function dessinerPile() {
      const montrees = taches.filter((t) => t.petit && !(ouverte && ouverte.t === t && !ouverte.f.ferme));
      if (!montrees.length) { if (pile) { pile.remove(); pile = null; } return; }
      if (!pile) {
        pile = document.createElement("div");
        pile.className = "cm-t-pile";
        pile.setAttribute("aria-live", "polite");
        pile.addEventListener("click", (e) => {
          const b = e.target.closest("[data-t-id]");
          if (b) ouvrir(taches.find((t) => t.id === b.dataset.tId));
        });
        document.body.append(pile);
      }
      const vues = montrees.slice(-VISIBLES), cachees = montrees.length - vues.length;
      // Mise à jour sur place (pas de innerHTML de toute la pile) : une pastille déjà là ne rejoue pas son entrée.
      let plus = pile.querySelector(".cm-t-plus");
      if (cachees) {
        if (!plus) { plus = document.createElement("div"); plus.className = "cm-t-plus"; pile.prepend(plus); }
        plus.textContent = `+${cachees} autre${cachees > 1 ? "s" : ""}`;
      } else if (plus) plus.remove();
      const ids = vues.map((t) => t.id);
      E().$$(".cm-t-pastille", pile).forEach((b) => { if (!ids.includes(b.dataset.tId)) b.remove(); });
      vues.forEach((t) => {
        const v = t.vue || { pct: 5, texte: "Démarrage…", ton: "" };
        let b = pile.querySelector(`[data-t-id="${t.id}"]`);
        if (!b) { b = document.createElement("button"); b.type = "button"; b.dataset.tId = t.id; pile.append(b); }
        b.className = `cm-t-pastille ${v.ton || ""}`;
        b.setAttribute("aria-label", `${t.titre} : ${v.texte} Touche pour voir.`);
        const html = `<span class="cm-t-ic">${icone(v)}</span><span class="tx"><b>${esc(t.titre)}</b><small>${v.ton === "err" ? "Échec" : v.ton === "ok" ? "Terminé" : `${v.pct} % · ${esc(v.texte.replace(/…$/, ""))}`}</small></span>`
          + `<span class="pg ${classeBarre(v)}"><i style="width:${v.pct}%"></i></span>`;
        if (b.dataset.html !== html) { b.innerHTML = html; b.dataset.html = html; }
      });
    }

    function dessiner() { dessinerFenetre(); dessinerPile(); }

    function ouvrir(t) {
      if (!t) return;
      if (ouverte && !ouverte.f.ferme) ouverte.f.fermer();
      t.petit = false; retenirPetit(false);
      const f = E().feuille({ titre: esc(t.titre), classe: "cm-t-f", html: `<div class="cm-t-ligne"><span class="cm-t-ic" data-t-ic></span><b data-t-texte></b><span class="cm-t-pct mono" data-t-pct></span></div>
<div class="pg epais acc"><i style="width:0%"></i></div>
<ol class="cm-t-etapes" data-t-etapes></ol>
<p class="statut err" data-t-msg hidden></p>
<details class="cm-t-det" data-t-det hidden><summary>Voir le déroulé</summary><pre class="maj-journal" data-t-journal></pre></details>
<div class="cm-actions"><button type="button" class="btn pri" data-t-reduire>${ic("minus", "s18")}Réduire</button><button type="button" class="btn" data-t-fermer hidden>Fermer</button></div>`,
        surFermer: () => {
          // La croix pendant la mise à jour : elle continue, en petit dans le coin. Finie : elle s'en va.
          if (enCours(t)) { t.petit = true; retenirPetit(true); } else retirer(t);
          dessiner();
        } });
      ouverte = { t, f };
      f.el.querySelector("[data-t-reduire]").addEventListener("click", () => f.fermer());
      f.el.querySelector("[data-t-fermer]").addEventListener("click", () => f.fermer());
      dessiner();
    }

    function retirer(t) {
      clearTimeout(t.minuterie);
      taches = taches.filter((x) => x !== t);
      garder();
    }

    function finir() {
      // Tout est fini : sans erreur, la page se recharge (nouvelle version) ; avec une erreur, on la laisse lire.
      if (taches.some(enCours)) return;
      const ok = taches.filter((t) => t.vue && t.vue.ton === "ok");
      if (!ok.length || taches.some((t) => t.vue && t.vue.ton === "err")) return;
      try {
        sessionStorage.setItem(FIN, ok.length > 1 ? `${ok.length} mises à jour terminées.` : `${ok[0].titre} : terminé.`);
        sessionStorage.removeItem(CLE);
      } catch (e) {}
      setTimeout(() => location.reload(), 1500);
    }

    async function tour(t) {
      if (!taches.includes(t)) return;
      try {
        const e = await C.api("GET", t.url);
        if (!taches.includes(t)) return;
        t.journal = e.journal || t.journal;
        t.vue = lire(t, e);
        t.pct = t.vue.pct;
        t.injoignable = 0;
      } catch (err) {
        if (!taches.includes(t)) return;
        // Pendant le redémarrage, le site (ou le hub) ne répond plus un moment : on attend.
        t.injoignable = (t.injoignable || 0) + 1;
        const perdu = t.injoignable > 150;
        t.vue = { ...(t.vue || {}), pct: Math.max(t.pct || 0, 80), texte: perdu ? `Plus de nouvelles : ${err.message}` : "Redémarrage…",
          ton: perdu ? "err" : "", fini: perdu, etapes: (t.vue && t.vue.etapes) || ETAPES_MAJ, etape: Math.max((t.vue && t.vue.etape) || 0, 3) };
      }
      garder();
      dessiner();
      if (t.vue.fini) { finir(); return; }
      t.minuterie = setTimeout(() => tour(t), 2000);
    }

    function ajouter({ titre, url, depuis = Date.now(), vu = false, petit = false, vue = null }) {
      const deja = taches.find((t) => t.url === url);
      if (deja) retirer(deja);
      const t = { id: Math.random().toString(36).slice(2, 9), titre, url, depuis, vu, pct: vue ? vue.pct : 0, vue, petit };
      taches.push(t);
      return t;
    }

    return {
      /* Suit une mise à jour. url : l'adresse de l'état commun. petit : directement en pastille. */
      suivre({ titre = "Mise à jour", url, depuis = Date.now(), vu = false, petit = false } = {}) {
        const deja = taches.find((x) => x.url === url && enCours(x));
        if (deja && vu) { if (!petit) ouvrir(deja); return; }     // déjà suivie : on la montre
        const t = ajouter({ titre, url, depuis, vu, petit: petit || petitVoulu() });
        garder();
        if (t.petit) dessiner(); else ouvrir(t);
        tour(t);
      },
      reprendre() {
        try {
          const fin = sessionStorage.getItem(FIN);
          if (fin) { sessionStorage.removeItem(FIN); E().toast(fin); }
          const liste = JSON.parse(sessionStorage.getItem(CLE) || "[]");
          (Array.isArray(liste) ? liste : []).forEach((d) => {
            if (!d || !d.url || Date.now() - (d.depuis || 0) > 30 * 60000) return;
            const t = ajouter({ ...d, petit: true });
            if (!(t.vue && t.vue.fini)) tour(t);
          });
          garder();
          dessiner();
        } catch (e) { try { sessionStorage.removeItem(CLE); } catch (x) {} }
      },
      get active() { return taches.some(enCours); },
      suit(url) { return taches.some((t) => t.url === url && enCours(t)); },
    };
  })();

  /* ------------------------------------------------------------ section « Mise à jour » (la même partout) */
  /* src : { lire: url de l'état commun, agir(action) → promesse, nom, panel: lien du panel (sites) }. */
  C.maj = async function (el, src) {
    const dateFr = (iso) => {
      if (!iso) return "";
      const d = new Date(iso);
      return isNaN(d) ? iso : d.toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    };
    const titre = `Mise à jour · ${src.nom || "ce site"}`;
    let e;
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    try { e = await C.api("GET", src.lire); } catch (err) {
      el.innerHTML = `<p class="statut err">${esc(err.message)}</p>`
        + (src.panel ? `<div class="cm-actions"><a class="btn sm" href="${esc(src.panel)}">${ic("layers", "s16")}Ouvrir le panel</a></div>` : "");
      return;
    }
    const v = e.version || {}, d = e.dispo || {}, m = e.maj || {};
    const enCours = m.etat === "en_attente" || m.etat === "en_cours";
    let etat = "", ton = "";
    if (e.service === false) { etat = e.mode === "agent" ? "L'agent ne répond pas" : "Service pas installé"; ton = "err"; }
    else if (enCours) { etat = "Mise à jour en cours"; ton = "warn"; }
    else if (m.etat === "echec") { etat = "La dernière a échoué"; ton = "err"; }
    else if (d.etat === "nouveau") { etat = `${d.nombre} nouveauté${d.nombre > 1 ? "s" : ""}`; ton = "ok"; }
    else if (d.etat === "a_jour") etat = "À jour";
    else etat = "Première vérification bientôt";
    const B = E().bulles;
    const id = `cm-maj-${String(src.lire).replace(/[^a-z0-9]/gi, "")}`;
    B[`${id}-v`] = { t: "Version en place", d: [v.id ? `Version ${v.id}` : "", v.date ? `du ${dateFr(v.date)}` : "", v.titre ? `(${v.titre})` : ""].filter(Boolean).join(" ") || "Inconnue" };
    const nouv = (d.etat === "nouveau" ? d.nouveautes || [] : []).map((n) => `• ${n.titre}`).join("\n");
    B[`${id}-e`] = { t: etat, d: [d.verifie_le ? `Vérifié le ${dateFr(d.verifie_le)}. La recherche se fait toute seule toutes les 5 minutes.` : "La recherche se fait toute seule toutes les 5 minutes.",
      m.etat === "echec" && m.message ? `Dernier échec : ${m.message}` : "",
      e.service === false && e.mode !== "agent" ? "Lance une fois ./mettre-a-jour.sh dans le conteneur : ensuite tout se fait d'ici." : ""].filter(Boolean).join(" "),
      pre: nouv, k: nouv ? "Ce qui arrive" : "" };
    el.innerHTML = `<div class="reg-l"><div class="tx"><b>Version</b><span>${esc(v.id || "inconnue")}</span></div><button type="button" class="q" data-q="${id}-v" aria-label="Aide">?</button></div>
<div class="reg-l"><div class="tx"><b>État</b><span>${esc(etat)}</span></div><span class="statut ${ton}">${ton === "ok" ? "Nouveau" : ton === "err" ? "!" : enCours ? "…" : "À jour"}</span><button type="button" class="q" data-q="${id}-e" aria-label="Aide">?</button></div>
<div class="cm-actions"><button type="button" class="btn pri" data-maj-go ${e.service === false ? "disabled" : ""}>${ic(enCours ? "eye" : "download", "s18")}${enCours ? "Voir l'avancement" : "Mettre à jour"}</button><button type="button" class="ib" data-maj-plus aria-label="Plus">${ic("dots")}</button></div>`;
    const suivre = () => C.tache.suivre({ titre, url: src.lire, vu: enCours });
    el.querySelector("[data-maj-go]").addEventListener("click", async (ev) => {
      if (enCours) return suivre();
      if (!(await E().confirmer("Une sauvegarde est faite d'abord. Si le site ne redémarre pas, il revient tout seul à la version d'avant.",
        { titre: `Mettre à jour ${src.nom || "ce site"} ?`, ok: "Mettre à jour" }))) return;
      await E().occupe(ev.currentTarget, async () => {
        try { await src.agir("mettre_a_jour"); C.tache.suivre({ titre, url: src.lire }); }
        catch (err) { E().toastErr(err); }
      });
    });
    el.querySelector("[data-maj-plus]").addEventListener("click", (ev) => {
      const items = [];
      if (enCours) items.push({ texte: "Voir l'avancement", icone: "eye", action: suivre });
      items.push({ texte: "Revenir à la version d'avant", icone: "undo", action: async () => {
        if (!e.precedente) return E().toastErr(new Error("Aucune version d'avant gardée pour l'instant."));
        if (!(await E().confirmer("Le site redémarre pendant une minute.", { titre: "Revenir à la version d'avant ?", ok: "Revenir" }))) return;
        try { await src.agir("revenir"); C.tache.suivre({ titre: `Retour · ${src.nom || "ce site"}`, url: src.lire }); }
        catch (err) { E().toastErr(err); }
      } });
      if (src.panel) items.push({ texte: "Ouvrir le panel", icone: "layers", action: () => { location.href = src.panel; } });
      E().menu(ev.currentTarget, items, { titre: "Mise à jour" });
    });
    // Un retour sur la page pendant une mise à jour : la pastille reprend toute seule.
    if (enCours && !C.tache.suit(src.lire)) C.tache.suivre({ titre, url: src.lire, vu: true, petit: true });
  };

  /* ------------------------------------------------------------ bandeaux */
  C.bandeau = function (id, { html = "", ton = "info", action = null } = {}) {
    let b = document.getElementById(`cm-b-${id}`);
    if (!html) { if (b) b.remove(); return null; }
    if (!b) {
      b = document.createElement("div");
      b.id = `cm-b-${id}`;
      const zone = document.querySelector("[data-commun-bandeaux]") || document.querySelector(".pages .page.on") || document.querySelector("main") || document.body;
      zone.prepend(b);
    }
    b.className = `bandeau-c cm-bandeau cm-${ton}`;
    b.setAttribute("role", ton === "alerte" ? "alert" : "status");
    b.innerHTML = `${ic(ton === "alerte" ? "alert" : ton === "maintenance" ? "wrench" : "sparkle", "s18")}<span>${html}</span>`
      + (action ? `<button type="button" class="btn sm pri">${esc(action.texte)}</button>` : "");
    if (action) b.querySelector("button").addEventListener("click", action.fn);
    return b;
  };
})();
