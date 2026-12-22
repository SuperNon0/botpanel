/* =========================================================================
   Paramètres de BotPanel : les sections « libres » dessinées par BotPanel
   dans la page commune (Commun.section, interface commune de la Passerelle).
     - couleurs      : couleurs préconfigurées
     - discord       : salons favoris, salons du bot, forums, fils
     - integrations  : appareils connectés (clés API), salon de la Passerelle,
                       secret des webhooks, Home Assistant
   Règles : un titre, un état court, un « ? » pour le détail ; un bouton principal
   au plus, le reste dans le menu « ⋯ » (Encre.menu). Jamais alert/confirm/prompt.
   ========================================================================= */
(() => {
  "use strict";
  const C = window.Commun, E = window.Encre;
  if (!C || !E) return;
  const ic = (n, c) => `<svg class="i${c ? " " + c : ""}" aria-hidden="true"><use href="/commun/v1/icones.svg#i-${n}"/></svg>`;
  const q = (t, d) => `<button type="button" class="q" data-t="${esc(t)}" data-d="${esc(d)}" aria-label="Aide">?</button>`;
  const erreur = (e) => toast(e && e.message ? e.message : String(e), "error");

  function ilYa(iso) {
    if (!iso) return "";
    const d = new Date(/Z|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso.replace(" ", "T") + "Z");
    const s = Math.max(0, (Date.now() - d.getTime()) / 1000);
    if (s < 60) return "à l'instant";
    if (s < 3600) return `il y a ${Math.round(s / 60)} min`;
    if (s < 86400) return `il y a ${Math.round(s / 3600)} h`;
    return `il y a ${Math.round(s / 86400)} j`;
  }

  /* ------------------------------------------------------------ Couleurs */
  C.section("couleurs", async (el) => {
    let couleurs = [];
    const dessiner = () => {
      el.innerHTML = (couleurs.length ? couleurs.map((c, i) => `
        <div class="reg-l" data-i="${i}">
          <input type="color" value="${colorToHex(c.color || 0)}" aria-label="Couleur" data-k="color">
          <div class="tx"><input class="input" value="${esc(c.name || "")}" placeholder="Alerte porte" aria-label="Nom" data-k="name"></div>
          <button type="button" class="ib" data-del aria-label="Retirer">${ic("x", "s18")}</button>
        </div>`).join("") : `<div class="vide">${ic("palette")}<b>Aucune couleur</b></div>`)
        + `<div class="cm-actions" style="display:flex;gap:8px;justify-content:space-between;margin-top:12px">
             <button type="button" class="btn sm gh" data-ajout>${ic("plus", "s16")}Ajouter</button>
             <button type="button" class="btn pri" data-garder>Enregistrer</button></div>`;
    };
    el.addEventListener("input", (e) => {
      const ligne = e.target.closest("[data-i]");
      if (!ligne || !e.target.dataset.k) return;
      const c = couleurs[+ligne.dataset.i];
      if (e.target.dataset.k === "color") c.color = hexToInt(e.target.value); else c.name = e.target.value;
    });
    el.addEventListener("click", async (e) => {
      if (e.target.closest("[data-del]")) { couleurs.splice(+e.target.closest("[data-i]").dataset.i, 1); dessiner(); }
      else if (e.target.closest("[data-ajout]")) {
        couleurs.push({ name: "", color: 0xE8C547 }); dessiner();
        const champs = el.querySelectorAll('[data-k="name"]'); if (champs.length) champs[champs.length - 1].focus();
      } else if (e.target.closest("[data-garder]")) {
        try {
          const propres = couleurs.filter((c) => (c.name || "").trim()).map((c) => ({ name: c.name.trim().slice(0, 64), color: c.color }));
          couleurs = await API.put("/settings/colors", propres); dessiner(); toast("Couleurs enregistrées.");
        } catch (err) { erreur(err); }
      }
    });
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    try { couleurs = await API.get("/settings/colors"); } catch (err) { couleurs = []; erreur(err); }
    dessiner();
  });

  /* ------------------------------------------------------------ Channels Discord */
  C.section("discord", async (el) => {
    let favoris = [], salons = [], forums = [], fils = [];
    const ligneFavori = (f, i) => `
      <div class="reg-l" data-i="${i}">
        ${ic("star", "s18 acc")}
        <div class="tx" style="display:flex;gap:8px;flex-wrap:wrap">
          <input class="input" style="flex:1 1 140px" value="${esc(f.name || "")}" placeholder="Alertes maison" aria-label="Nom" data-k="name">
          <input class="input mono" style="flex:1 1 170px" value="${esc(f.channel_id || "")}" placeholder="ID du salon" inputmode="numeric" aria-label="ID du salon" data-k="channel_id">
        </div>
        <button type="button" class="ib" data-del aria-label="Retirer">${ic("x", "s18")}</button>
      </div>`;
    const dessiner = () => {
      const ids = new Set(favoris.map((f) => String(f.channel_id)));
      el.innerHTML = `
        <div class="lbl-mono">Favoris ${q("Salons favoris", "Proposés en premier (étoile) dans les éditeurs de notifications, de commandes et de monitoring.")}</div>
        <div data-favoris>${favoris.length ? favoris.map(ligneFavori).join("") : `<p class="statut">Aucun favori.</p>`}</div>
        <div style="display:flex;gap:8px;justify-content:space-between;margin:12px 0 18px">
          <button type="button" class="btn sm gh" data-ajout>${ic("plus", "s16")}Ajouter un ID</button>
          <button type="button" class="btn pri" data-garder>Enregistrer</button></div>
        <div style="display:flex;align-items:center;gap:8px">
          <div class="lbl-mono" style="flex:1">Salons du bot ${q("Salons du bot", "Les salons texte que le bot voit sur le serveur. L'étoile en fait un favori. « Nouveau salon » le crée sur Discord (le bot a besoin de la permission Gérer les salons).")}</div>
          <button type="button" class="btn sm gh" data-nouveau>${ic("plus", "s16")}Nouveau salon</button></div>
        <div>${salons.length ? salons.map((s) => `
          <div class="reg-l"><div class="tx"><b># ${esc(s.name)}</b><span class="mono">${s.category ? esc(s.category) + " · " : ""}${esc(s.id)}</span></div>
            ${ids.has(String(s.id)) ? `<span class="statut">Favori</span>` : `<button type="button" class="ib" data-fav="${esc(s.id)}" data-nom="${esc(s.name)}" aria-label="Mettre en favori">${ic("star", "s18")}</button>`}</div>`).join("")
          : `<p class="statut">Aucun salon (le bot est-il en ligne ?).</p>`}</div>
        <div class="lbl-mono" style="margin-top:18px">Forums ${q("Salons forum", "Utilisables avec la destination « Post forum » des notifications.")}</div>
        <div>${forums.length ? forums.map((f) => `<div class="reg-l"><div class="tx"><b># ${esc(f.name)}</b><span class="mono">${f.category ? esc(f.category) + " · " : ""}${esc(f.id)}</span></div></div>`).join("")
          : `<p class="statut">Aucun forum.</p>`}</div>
        <div class="lbl-mono" style="margin-top:18px">Fils et posts ${q("Fils et posts mémorisés", "Créés tout seuls par les notifications rangées dans un fil ou un post forum. « Réinitialiser » : un nouveau est créé au prochain envoi.")}</div>
        <div>${fils.length ? fils.map((t) => `<div class="reg-l"><div class="tx"><b>${esc(t.group_name)}</b><span class="mono">${esc(t.channel_id)} · ${esc(t.thread_id)}</span></div>
            <button type="button" class="ib" data-menu-fil="${t.id}" aria-label="Actions">${ic("dots", "s18")}</button></div>`).join("")
          : `<p class="statut">Aucun fil.</p>`}</div>`;
    };
    const garder = async () => {
      const propres = favoris.map((f) => ({ name: (f.name || "").trim().slice(0, 64), channel_id: String(f.channel_id || "").trim() }))
        .filter((f) => f.name && /^\d{5,32}$/.test(f.channel_id));
      if (propres.length !== favoris.length) toast("Favoris incomplets ignorés (nom et ID numérique).", "error");
      favoris = await API.put("/settings/channels", propres); dessiner(); toast("Favoris enregistrés.");
    };
    el.addEventListener("input", (e) => {
      const l = e.target.closest("[data-i]");
      if (l && e.target.dataset.k) favoris[+l.dataset.i][e.target.dataset.k] = e.target.value;
    });
    el.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      try {
        if (b.hasAttribute("data-del")) { favoris.splice(+b.closest("[data-i]").dataset.i, 1); dessiner(); }
        else if (b.hasAttribute("data-ajout")) { favoris.push({ name: "", channel_id: "" }); dessiner(); }
        else if (b.hasAttribute("data-garder")) await garder();
        else if (b.hasAttribute("data-nouveau")) {
          const salon = await ouvrirNouveauSalon({ genres: ["text", "announcement", "forum"] });
          if (salon) {
            const [s1, s2] = await Promise.all([API.get("/discord/channels"), API.get("/discord/forum-channels")]);
            salons = s1; forums = s2;
            if (salon.kind === "forum" && !forums.some((f) => f.id === salon.id)) forums.push(salon);
            if (salon.kind !== "forum" && !salons.some((x) => x.id === salon.id)) salons.push(salon);
            dessiner();
          }
        }
        else if (b.dataset.fav) { favoris.push({ name: b.dataset.nom, channel_id: b.dataset.fav }); await garder(); }
        else if (b.dataset.menuFil) {
          E.menu(b, [{ icone: "refresh", texte: "Réinitialiser", danger: true, action: async () => {
            if (!await E.confirmer("Ce fil sera recréé au prochain envoi.", { titre: "Réinitialiser le fil", ok: "Réinitialiser", danger: true })) return;
            try { await API.del("/settings/threads/" + b.dataset.menuFil); fils = await API.get("/settings/threads"); dessiner(); toast("Fil réinitialisé."); }
            catch (err) { erreur(err); }
          } }]);
        }
      } catch (err) { erreur(err); }
    });
    el.innerHTML = `<p class="statut">Chargement…</p>`;
    const [a, b, c, d] = await Promise.allSettled([API.get("/settings/channels"), API.get("/discord/channels"),
      API.get("/discord/forum-channels"), API.get("/settings/threads")]);
    favoris = a.value || []; salons = b.value || []; forums = c.value || []; fils = d.value || [];
    dessiner();
  });

  /* ------------------------------------------------------------ Intégrations */
  C.section("integrations", async (el) => {
    let data = { cles: [], droits: [], limite: 120 }, integ = {}, salons = [];

    const etat = (k) => k.revoquee ? "Révoquée" : (k.dernier_appel ? `Utilisée ${ilYa(k.dernier_appel)}` : "Jamais utilisée");
    const nomsDroits = (k) => k.droits.length
      ? k.droits.map((d) => (data.droits.find((x) => x.id === d) || { titre: d }).titre).join(", ") : "aucun";

    const dessiner = () => {
      const options = [`<option value="">Aucun</option>`].concat(salons.map((s) =>
        `<option value="${esc(s.id)}"${String(s.id) === String(integ.salon_passerelle || "") ? " selected" : ""}># ${esc(s.name)}${s.category ? " · " + esc(s.category) : ""}</option>`));
      if (integ.salon_passerelle && !salons.some((s) => String(s.id) === String(integ.salon_passerelle)))
        options.push(`<option value="${esc(integ.salon_passerelle)}" selected>${esc(integ.salon_passerelle)}</option>`);
      el.innerHTML = `
        <div class="sec-h" style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
          <div class="lbl-mono" style="flex:1">Appareils connectés ${q("Appareils connectés", "La Passerelle a sa propre clé : c'est par elle que passent tous les sites. Home Assistant et Proxmox ont chacun la leur.")}</div>
          <button type="button" class="btn pri sm" data-ajout>${ic("plus", "s16")}Ajouter un appareil</button>
        </div>
        <div>${data.cles.length ? data.cles.map((k) => `
          <div class="reg-l" data-cle="${k.id}">
            <span class="li-ic${k.revoquee ? "" : " acc"}">${ic("key")}</span>
            <div class="tx"><b>${esc(k.nom)} <button type="button" class="q" data-detail="${k.id}" aria-label="Détails">?</button></b><span${k.revoquee ? ' class="statut err"' : ""}>${esc(etat(k))}</span></div>
            <button type="button" class="ib" data-menu="${k.id}" aria-label="Actions">${ic("dots", "s18")}</button>
          </div>`).join("") : `<div class="vide">${ic("key")}<b>Aucun appareil</b><span>Sans clé, aucune machine n'entre dans BotPanel.</span></div>`}</div>

        <div class="reg-l bp-champ" style="margin-top:12px">
          <div class="tx"><b>Salon de la Passerelle ${q("Salon de la Passerelle", "Les notifications créées par la Passerelle (« Créer dans BotPanel ») y sont postées quand elles ne donnent pas de salon.")}</b></div>
          <select class="select" data-salon aria-label="Salon de la Passerelle">${options.join("")}</select>
        </div>
        <div class="reg-l">
          <div class="tx"><b>Secret des webhooks ${q("Secret des webhooks", "Signe les appels des boutons et des commandes webhook (en-tête X-BotPanel-Signature) : le site appelé vérifie ainsi qu'ils viennent bien de BotPanel. La Passerelle le connaît déjà.")}</b><span>Masqué</span></div>
          <button type="button" class="ib" data-menu-secret aria-label="Actions">${ic("dots", "s18")}</button>
        </div>
        <div class="reg-l">
          <div class="tx"><b>Home Assistant ${q("Home Assistant", "Le module BotPanel de Home Assistant (HACS) se connecte avec la clé d'un appareil « Home Assistant » (droits Notifications et Home Assistant et Proxmox). BotPanel joint aussi Home Assistant pour les boutons et les valeurs des messages.")}</b>
            <span class="${integ.ha_reachable ? "statut ok" : "statut err"}">${integ.ha_reachable ? "Joignable" : "Injoignable"}</span></div>
        </div>`;
    };

    const charger = async () => {
      try { data = await API.get("/cles"); } catch (err) { erreur(err); }
      dessiner();
    };

    /* La clé en clair, une seule fois. */
    const montrerCle = (cle, nom) => {
      const f = E.feuille({ titre: esc(nom), html: `
        <div class="form">
          <p class="statut">Copie-la maintenant : elle ne sera plus jamais montrée.</p>
          <div class="copie"><code class="mono" style="word-break:break-all">${esc(cle)}</code></div>
          <div class="conf"><div class="bts"><button type="button" class="btn" data-fin>Fermer</button>
          <button type="button" class="btn pri" data-copier>${ic("copy", "s16")}Copier</button></div></div>
        </div>` });
      f.el.querySelector("[data-copier]").addEventListener("click", (e) => E.copier(cle, e.currentTarget));
      f.el.querySelector("[data-fin]").addEventListener("click", () => f.fermer());
    };

    const ajouter = () => {
      const f = E.feuille({ titre: "Ajouter un appareil", html: `
        <form class="form">
          <label class="lbl" for="bp-cle-nom">Nom</label>
          <input class="input" id="bp-cle-nom" maxlength="60" placeholder="Passerelle, Home Assistant, Proxmox…" autocomplete="off" required>
          <div class="lbl">Droits ${q("Droits", "Notifications : envoyer (/api/notify), lister et créer des notifications. Monitoring : les adresses de monitoring. Home Assistant et Proxmox : état, déclenchement, webhook Proxmox.")}</div>
          ${data.droits.map((d) => `<div class="reg-l"><div class="tx"><b>${esc(d.titre)}</b></div><input type="checkbox" class="sw" name="droit" value="${esc(d.id)}" checked aria-label="${esc(d.titre)}"></div>`).join("")}
          <div class="conf"><div class="bts"><button type="button" class="btn" data-non>Annuler</button>
          <button type="submit" class="btn pri">Créer la clé</button></div></div>
        </form>` });
      f.el.querySelector("[data-non]").addEventListener("click", () => f.fermer());
      f.el.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const nom = f.el.querySelector("#bp-cle-nom").value.trim();
        if (!nom) return;
        const droits = [...f.el.querySelectorAll('input[name="droit"]:checked')].map((x) => x.value);
        try {
          const r = await API.post("/cles", { nom, droits });
          await f.fermer(); await charger(); montrerCle(r.cle, nom);
        } catch (err) { erreur(err); }
      });
    };

    const details = async (id, bouton) => {
      try {
        const d = await API.get(`/cles/${id}/appels?n=10`);
        const k = d.fiche;
        const appels = d.appels.length ? d.appels.map((a) => `${a.quand.slice(5, 16)} · ${a.methode} ${a.chemin} → ${a.statut}`).join("\n") : "Aucun appel.";
        E.bulles[`bp-cle-${id}`] = { t: k.nom, d: `Droits : ${nomsDroits(k)}. Clé commençant par ${k.debut}…, créée le ${k.cree_le.slice(0, 10)}. Limite : ${data.limite} appels par minute.`, k: "10 derniers appels", pre: appels };
        bouton.dataset.q = `bp-cle-${id}`;
        if (E.ouvrirBulle) E.ouvrirBulle(bouton); else toast(`Droits : ${nomsDroits(k)}`);
      } catch (err) { erreur(err); }
    };

    const menuCle = (id, bouton) => {
      const k = data.cles.find((x) => x.id === id);
      if (!k) return;
      E.menu(bouton, [
        { icone: "refresh", texte: "Régénérer", action: async () => {
          if (!await E.confirmer(`L'ancienne clé de « ${k.nom} » cessera de marcher tout de suite.`, { titre: "Régénérer la clé", ok: "Régénérer", danger: true })) return;
          try { const r = await API.post(`/cles/${id}/regenerer`); await charger(); montrerCle(r.cle, k.nom); } catch (err) { erreur(err); }
        } },
        k.revoquee ? null : { icone: "lock", texte: "Révoquer", danger: true, action: async () => {
          if (!await E.confirmer(`« ${k.nom} » ne pourra plus appeler BotPanel. Régénérer la rendra de nouveau utilisable.`, { titre: "Révoquer la clé", ok: "Révoquer", danger: true })) return;
          try { await API.post(`/cles/${id}/revoquer`); await charger(); toast("Clé révoquée."); } catch (err) { erreur(err); }
        } },
        { icone: "trash", texte: "Supprimer", danger: true, action: async () => {
          if (!await E.confirmer(`« ${k.nom} » et ses derniers appels seront supprimés.`, { titre: "Supprimer l'appareil", ok: "Supprimer", danger: true })) return;
          try { await API.del(`/cles/${id}`); await charger(); toast("Appareil supprimé."); } catch (err) { erreur(err); }
        } },
      ], { titre: k.nom });
    };

    const menuSecret = (bouton) => E.menu(bouton, [
      { icone: "copy", texte: "Copier le secret", action: async () => {
        try { const r = await API.get("/settings/webhook-secret"); E.copier(r.secret, bouton); } catch (err) { erreur(err); }
      } },
      { icone: "refresh", texte: "Régénérer", danger: true, action: async () => {
        if (!await E.confirmer("Les sites qui vérifient l'ancien secret refuseront les clics jusqu'à ce que tu leur donnes le nouveau.", { titre: "Régénérer le secret", ok: "Régénérer", danger: true })) return;
        try { await API.post("/settings/webhook-secret/regenerate"); toast("Secret régénéré."); } catch (err) { erreur(err); }
      } },
    ], { titre: "Secret des webhooks" });

    el.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.hasAttribute("data-ajout")) ajouter();
      else if (b.dataset.detail) { e.stopPropagation(); details(+b.dataset.detail, b); }
      else if (b.dataset.menu) menuCle(+b.dataset.menu, b);
      else if (b.hasAttribute("data-menu-secret")) menuSecret(b);
    }, true);
    el.addEventListener("change", async (e) => {
      if (!e.target.matches("[data-salon]")) return;
      try { integ = { ...integ, ...(await API.put("/settings/passerelle-salon", { channel_id: e.target.value })) };
        integ.salon_passerelle = e.target.value; toast("Salon enregistré."); }
      catch (err) { erreur(err); }
    });

    el.innerHTML = `<p class="statut">Chargement…</p>`;
    const [a, b, c] = await Promise.allSettled([API.get("/cles"), API.get("/settings/integration"), API.get("/discord/channels")]);
    if (a.value) data = a.value; else if (a.reason) erreur(a.reason);
    integ = b.value || {}; salons = c.value || [];
    dessiner();
  });
})();
