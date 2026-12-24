// Page Notifications : choisir des lignes, puis changer leur salon, leur couleur, leur
// groupe ou leur importance d'un coup. Le serveur dit d'abord ce qui changerait
// (POST /notifications/lot avec `apercu`), rien n'est enregistré avant « Enregistrer ».
function modifierPlusieurs({ root, notifs, groupeDe, recharger }) {
  const $ = (id) => document.getElementById(id);
  const barre = $("lot");
  const choisies = new Set();
  let actif = false;

  function compter() {
    const n = choisies.size;
    $("lot-nb").textContent = n ? `${n} choisie${n > 1 ? "s" : ""}` : "Touche les notifications à modifier";
    $("lot-modifier").disabled = !n;
  }

  // Une case par ligne, et une par groupe (tout le groupe).
  function redessine() {
    root.classList.toggle("bp-choix", actif);
    if (!actif) return;
    root.querySelectorAll(".card-row[data-id]").forEach(r => {
      const pris = choisies.has(+r.dataset.id);
      r.classList.toggle("bp-pris", pris);
      r.setAttribute("role", "checkbox");
      r.setAttribute("aria-checked", String(pris));
      r.tabIndex = 0;
    });
    root.querySelectorAll(".group-card").forEach(g => {
      const lignes = [...g.querySelectorAll(".card-row:not(.row-hidden)")];
      const toutes = lignes.length > 0 && lignes.every(r => choisies.has(+r.dataset.id));
      let b = g.querySelector("summary .bp-tout");
      if (!b) {
        b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-secondary btn-small bp-tout";
        g.querySelector("summary").append(b);
      }
      b.textContent = toutes ? "Aucune" : "Toutes";
      b.dataset.toutes = toutes ? "" : "1";
    });
    compter();
  }

  function ouvrir(oui) {
    actif = oui;
    choisies.clear();
    barre.hidden = !oui;
    $("choisir").hidden = oui;
    document.querySelector(".fab").hidden = oui;
    if (oui) redessine();
    else {
      root.classList.remove("bp-choix");
      root.querySelectorAll(".bp-tout").forEach(b => b.remove());
      root.querySelectorAll(".card-row[data-id]").forEach(r => {
        r.classList.remove("bp-pris");
        ["role", "aria-checked", "tabindex"].forEach(a => r.removeAttribute(a));
      });
    }
  }

  const basculer = (id, oui) => { if (oui) choisies.add(id); else choisies.delete(id); };

  // Avant les boutons de la ligne (Tester, Éditer…), qui dorment pendant le choix.
  root.addEventListener("click", (e) => {
    if (!actif) return;
    const tout = e.target.closest(".bp-tout");
    const ligne = e.target.closest(".card-row[data-id]");
    if (!tout && !ligne) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (tout) {
      tout.closest(".group-card").querySelectorAll(".card-row:not(.row-hidden)")
        .forEach(r => basculer(+r.dataset.id, !!tout.dataset.toutes));
    } else {
      const id = +ligne.dataset.id;
      basculer(id, !choisies.has(id));
    }
    redessine();
  }, true);
  root.addEventListener("keydown", (e) => {
    if (!actif || ![" ", "Enter"].includes(e.key) || !e.target.matches(".card-row[data-id]")) return;
    e.preventDefault();
    e.target.click();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && actif && !document.querySelector(".feuille")) ouvrir(false);
  });
  $("choisir").addEventListener("click", () => ouvrir(true));
  $("lot-fin").addEventListener("click", () => ouvrir(false));
  $("lot-modifier").addEventListener("click", (e) => occupe(e.currentTarget, feuille));

  // ---- La feuille : quoi changer, puis le résumé ----
  const GARDER = "Ne pas changer";
  const NOUVEAU = "__nouveau__";
  const IMPORTANCE = { discret: "Discret", normal: "Normal", important: "Important" };

  async function feuille() {
    const ids = [...choisies];
    const [salons, forums, couleurs] = await Promise.all(
      ["/discord/channels", "/discord/forum-channels", "/settings/colors"].map(c => API.get(c).catch(() => [])));
    const nomSalon = Object.fromEntries([...salons, ...forums].map(s => [s.id, `#${s.name}`]));
    const groupes = [...new Set(notifs().map(groupeDe).filter(Boolean))].sort((a, b) => a.localeCompare(b, "fr"));
    const opt = (v, t) => `<option value="${esc(v)}">${esc(t)}</option>`;
    const listeSalons = (titre, liste, genre) => liste.length
      ? `<optgroup label="${titre}">${liste.map(s =>
        opt(`${genre}:${s.id}`, `#${s.name}${s.category ? ` (${s.category})` : ""}`)).join("")}</optgroup>` : "";

    const f = Encre.feuille({
      titre: `Modifier ${ids.length} notification${ids.length > 1 ? "s" : ""}`,
      classe: "bp-lot",
      html: `
        <form class="form" data-etape="choix">
          <label class="lbl" for="lot-salon">Salon</label>
          <select class="form-select" id="lot-salon">${opt("", GARDER)}
            ${listeSalons("Salons", salons, "salon")}${listeSalons("Forums", forums, "forum")}</select>
          <input class="form-input" id="lot-post" maxlength="100" placeholder="Post (vide : chacune garde le sien)" hidden>
          <label class="lbl" for="lot-groupe">Groupe sur le site</label>
          <select class="form-select" id="lot-groupe">${opt("", GARDER)}${opt("sans", "Sans groupe")}
            ${groupes.map(g => opt(`g:${g}`, g)).join("")}${opt(NOUVEAU, "+ Nouveau groupe…")}</select>
          <input class="form-input" id="lot-nouveau" maxlength="64" placeholder="Nom du groupe" hidden>
          <label class="lbl" for="lot-importance">Importance</label>
          <select class="form-select" id="lot-importance">${opt("", GARDER)}
            ${Object.entries(IMPORTANCE).map(([v, t]) => opt(v, t)).join("")}</select>
          <label class="form-checkbox"><input type="checkbox" id="lot-couleur-oui"> Changer la couleur</label>
          <div class="bp-cote" id="lot-couleurs" hidden>
            <input type="color" id="lot-couleur" value="${colorToHex(couleurs[0] ? couleurs[0].color : 0xE8C547)}" aria-label="Couleur">
            <div class="swatches">${couleurs.map(c =>
              `<button type="button" class="swatch" data-c="${colorToHex(c.color)}" style="background:${colorToHex(c.color)};" title="${esc(c.name)}"></button>`).join("")}</div>
          </div>
          <p class="bp-rien" id="lot-rien" role="alert" hidden></p>
          <div class="conf"><div class="bts"><button type="button" class="btn" data-fermer>Annuler</button>
            <button type="submit" class="btn pri">Voir le résumé</button></div></div>
        </form>
        <div data-etape="resume" hidden>
          <p class="hint" id="lot-dit"></p>
          <div class="bp-resume" id="lot-liste"></div>
          <div class="conf"><div class="bts"><button type="button" class="btn" id="lot-retour">Retour</button>
            <button type="button" class="btn pri" id="lot-ok">Enregistrer</button></div></div>
        </div>`,
    });
    const el = (id) => f.el.querySelector(`#${id}`);
    const etape = (nom) => f.el.querySelectorAll("[data-etape]").forEach(x => { x.hidden = x.dataset.etape !== nom; });

    el("lot-salon").addEventListener("change", (e) => { el("lot-post").hidden = !e.target.value.startsWith("forum:"); });
    el("lot-groupe").addEventListener("change", (e) => {
      const nouveau = e.target.value === NOUVEAU;
      el("lot-nouveau").hidden = !nouveau;
      el("lot-nouveau").required = nouveau;
      if (nouveau) el("lot-nouveau").focus();
    });
    el("lot-couleur-oui").addEventListener("change", (e) => { el("lot-couleurs").hidden = !e.target.checked; });
    el("lot-couleurs").addEventListener("click", (e) => {
      const c = e.target.closest("[data-c]");
      if (c) el("lot-couleur").value = c.dataset.c;
    });

    function demande() {
      const d = { ids };
      const [genre, salon] = el("lot-salon").value.split(":");
      if (salon) {
        d.channel_id = salon;
        d.forum = genre === "forum";
        if (d.forum) d.post = el("lot-post").value.trim() || null;
      }
      const g = el("lot-groupe").value;
      if (g === "sans") d.list_group = "";
      else if (g === NOUVEAU) d.list_group = el("lot-nouveau").value.trim();
      else if (g) d.list_group = g.slice(2);
      if (el("lot-importance").value) d.importance = el("lot-importance").value;
      if (el("lot-couleur-oui").checked) d.color = hexToInt(el("lot-couleur").value);
      return d;
    }

    // « #portes → #alertes », « groupe Maison → sans groupe »…
    const pastille = (c) => `<span class="bp-pastille" style="background:${colorToHex(c)};"></span>`;
    function ligne(m) {
      const { avant: a, apres: b } = m;
      const dits = [];
      const ou = (x) => esc(nomSalon[x] || `salon ${x}`);
      if ("channel_id" in b) dits.push(`${ou(a.channel_id)} → ${ou(b.channel_id)}`);
      if (b.thread_mode === "forum" || (!("thread_mode" in b) && b.group_name)) dits.push(`post « ${esc(b.group_name || "")} »`);
      if (b.thread_mode === "none") dits.push("envoi direct dans le salon");
      if ("list_group" in b) dits.push(`groupe ${esc(a.list_group || "aucun")} → ${esc(b.list_group || "aucun")}`);
      if ("importance" in b) dits.push(`${IMPORTANCE[a.importance]} → ${IMPORTANCE[b.importance]}`);
      if ("color" in b) dits.push(`couleur ${pastille(a.color)} → ${pastille(b.color)}`);
      return `<div class="card-row"><div><strong>${esc(m.title)}</strong>
        <div class="card-row-meta">${dits.join(" &middot; ")}</div></div></div>`;
    }

    // Dit dans la feuille : un petit message en bas d'écran cacherait les boutons.
    const rien = (texte) => { el("lot-rien").textContent = texte; el("lot-rien").hidden = !texte; };
    f.el.querySelector("form").addEventListener("input", () => rien(""));
    f.el.querySelector("form").addEventListener("submit", (e) => {
      e.preventDefault();
      if (Object.keys(demande()).length === 1) { rien("Choisis au moins une chose à changer."); return; }
      occupe(f.el.querySelector('[type="submit"]'), async () => {
        const r = await API.post("/notifications/lot", { ...demande(), apercu: true });
        const n = r.modifiees.length;
        if (!n) { rien("Rien à changer : elles sont déjà comme ça."); return; }
        el("lot-dit").textContent = `${n} notification${n > 1 ? "s vont" : " va"} changer`
          + (r.identiques ? `, ${r.identiques} déjà comme ça.` : ".");
        el("lot-liste").innerHTML = r.modifiees.map(ligne).join("");
        etape("resume");
      });
    });
    el("lot-retour").addEventListener("click", () => etape("choix"));
    el("lot-ok").addEventListener("click", (e) => occupe(e.currentTarget, async () => {
      const r = await API.post("/notifications/lot", demande());
      const n = r.modifiees.length;
      f.fermer();
      ouvrir(false);
      toast(`${n} notification${n > 1 ? "s modifiées" : " modifiée"}.`);
      await recharger();
    }));
  }

  return { actif: () => actif, redessine };
}
