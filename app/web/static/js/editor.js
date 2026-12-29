/* BotPanel — briques partagees des editeurs (notifications, commandes, monitoring).
   - rendu Markdown Discord + utilitaires couleur/date
   - selecteur d'entites Home Assistant (modal groupee par domaine)
   - presets de couleurs en pastilles (+ creation d'un preset depuis l'editeur)
   - liste deroulante des channels Discord
   - constructeur de boutons d'action (HA, lien, webhook)
   - listes repliables par groupe (pages liste) */

// ============================================================
// Utilitaires
// ============================================================
function renderDiscordMd(text) {
  let html = esc(text);
  html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/__(.+?)__/g, "<u>$1</u>");
  html = html.replace(/~~(.+?)~~/g, "<s>$1</s>");
  html = html.replace(/`([^`]+?)`/g, "<code>$1</code>");
  html = html.replace(/(^|[^*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");
  // Titres (#, ##, ###) et petites lignes grises (-#), en début de ligne.
  html = html.replace(/^(#{1,3}) +(.+)$/gm, (_, d, t) => `<strong class="bp-md-t${d.length}">${t}</strong>`);
  html = html.replace(/^-# +(.+)$/gm, '<small class="bp-md-petit">$1</small>');
  return html;
}

function colorToHex(n) {
  return "#" + ((n || 0) & 0xFFFFFF).toString(16).padStart(6, "0");
}
function hexToInt(h) {
  return parseInt((h || "#000000").replace("#", ""), 16);
}

function formatTsFr(d) {
  const months = ["janvier","février","mars","avril","mai","juin",
                  "juillet","août","septembre","octobre","novembre","décembre"];
  const pad = n => String(n).padStart(2, "0");
  return `${d.getDate()} ${months[d.getMonth()]} ${d.getFullYear()} à ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

// Couleurs des boutons Discord (apercu)
const STYLE_BG = {
  primary: "#5865f2", secondary: "#4e5058",
  success: "#248046", danger: "#da373c",
};
const STYLE_LABEL = {
  primary: "Bleu", secondary: "Gris", success: "Vert", danger: "Rouge",
};

// Detecte un placeholder HA ({state:..}, {attr:..}, {unit:..}) ou du Jinja HA.
const HA_PLACEHOLDER_RE = /\{(state|attr|unit):|\{\{|\{%/;
function hasHaPlaceholder(...parts) {
  return parts.some(s => HA_PLACEHOLDER_RE.test(s || ""));
}

// ---- Valeurs Home Assistant dans l'aperçu ----
// Le serveur résout les textes entiers. Pendant la frappe, on garde les dernières valeurs
// connues à leur place : l'aperçu suit chaque lettre sans attendre la réponse suivante.
const VALEUR_RE = /\{\{[\s\S]*?\}\}|\{(?:state|attr|unit):[^{}]*\}/g;
const _textesResolus = new Map();   // texte tapé → texte résolu
const _valeursHa = new Map();       // {state:…} → valeur

function retenirValeurs(brut, resolu) {
  if (!hasHaPlaceholder(brut) || resolu == null) return;
  _textesResolus.set(brut, resolu);
  const cles = brut.match(VALEUR_RE) || [];
  const fixes = brut.split(VALEUR_RE);
  if (!resolu.startsWith(fixes[0])) return;
  let pos = fixes[0].length;
  for (let i = 0; i < cles.length; i++) {
    const suite = fixes[i + 1];
    const fin = suite ? resolu.indexOf(suite, pos) : (i === cles.length - 1 ? resolu.length : pos);
    if (fin < 0) return;
    _valeursHa.set(cles[i], resolu.slice(pos, fin));
    pos = fin + suite.length;
  }
}
function avecValeurs(brut) {
  const texte = !hasHaPlaceholder(brut) ? brut || ""
    : _textesResolus.get(brut) ?? brut.replace(VALEUR_RE, c => _valeursHa.get(c) ?? c);
  return _valeursEnvoi ? remplirVariables(texte, _valeursEnvoi) : texte;
}

// ---- Valeurs d'un envoi ({var:…}) dans l'aperçu ----
let _valeursEnvoi = null;           // null : les {var:…} restent écrits tels quels
const VAR_RE = /\{var:([a-zA-Z0-9_]+)(?:\|([^}]*))?\}/g;
// Comme resolve_vars (app/bot/webhooks.py) : remplies en dernier, vides si elles manquent.
function remplirVariables(texte, valeurs) {
  return texte.replace(VAR_RE, (_, nom, defaut) => {
    const v = valeurs[nom];
    return v == null ? defaut || "" : Array.isArray(v) ? v.join(", ") : String(v);
  });
}

// Voyant d'etat de l'apercu (valeurs HA en direct / HA injoignable)
function setResolveStatus(el, kind) {
  if (!el) return;
  const [cls, txt] =
    kind === "ok"      ? ["ok", "valeurs HA en direct"] :
    kind === "loading" ? ["wait", "récupération…"] :
    kind === "err"     ? ["err", "Home Assistant injoignable"] :
                         ["off", "aucune entité HA"];
  el.innerHTML = `<span class="bp-dot ${cls}" aria-hidden="true"></span>${txt}`;
}

// Lance `fn` apres `ms` sans nouvel appel (frappe clavier).
function debounce(fn, ms) {
  let t = null;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

// Boutons de l'apercu Discord ; `menu` : ceux ranges derriere « … » (messages enrichis).
function previewButtonsHtml(buttons, extra, menu) {
  const out = (extra || []).map(label => `<span class="d-btn d-btn-secondary">${esc(label)}</span>`);
  if (menu && menu.length) out.push(previewMenuHtml(menu));
  [...(buttons || [])].reverse().forEach(b => {
    const isLink = b.action === "link";
    const bg = isLink ? STYLE_BG.secondary : (STYLE_BG[b.style] || STYLE_BG.primary);
    out.unshift(`<span class="d-btn" style="background:${bg};">${b.emoji ? esc(b.emoji) + " " : ""}${esc(b.label || "Action")}${isLink ? " ↗" : ""}</span>`);
  });
  return out.join("");
}

function previewMenuHtml(menu) {
  const groupes = new Map();
  menu.forEach(b => {
    const titre = (b.menu_group || "").trim();
    groupes.set(titre, [...(groupes.get(titre) || []), b]);
  });
  const ligne = (b) => `<div class="d-menu-ligne${b.style === "danger" && b.action !== "link" ? " danger" : ""}">
      ${b.emoji ? `<span>${esc(b.emoji)}</span>` : ""}<span class="d-menu-texte">${esc(b.label || "Action")}
      ${(b.description || "").trim() ? `<small>${esc(avecValeurs(b.description))}</small>` : ""}</span>${b.action === "link" ? "<span>↗</span>" : ""}</div>`;
  return `<details class="d-menu" data-cle="menu"><summary class="d-btn d-btn-secondary" aria-label="Autres actions">•••</summary>
    <div class="d-menu-liste">${[...groupes].map(([titre, liste]) =>
      `<div class="d-menu-groupe">${titre ? `<div class="d-menu-titre">${esc(titre)}</div>` : ""}${liste.map(ligne).join("")}</div>`).join("")}</div></details>`;
}

// ============================================================
// Selecteur d'entites Home Assistant (modal)
// ============================================================
let _haEntities = null;
let _haErreur = "";
async function loadEntities() {
  try { _haEntities = await API.uneFois("/ha/entities"); _haErreur = ""; }
  catch (e) { _haEntities = []; _haErreur = e.message; }
  return _haEntities;
}

// Domaines connus : libelle FR + icone (les autres sont affiches tels quels).
const DOMAIN_META = {
  light:         ["Lumières", "💡"],
  switch:        ["Interrupteurs", "🔌"],
  sensor:        ["Capteurs", "📊"],
  binary_sensor: ["Capteurs bin.", "⚪"],
  climate:       ["Chauffage/clim", "🌡️"],
  cover:         ["Volets", "🪟"],
  lock:          ["Serrures", "🔒"],
  person:        ["Personnes", "🧍"],
  device_tracker:["Présence", "📍"],
  media_player:  ["Média", "🎵"],
  fan:           ["Ventilation", "🌀"],
  vacuum:        ["Aspirateurs", "🧹"],
  camera:        ["Caméras", "📷"],
  weather:       ["Météo", "⛅"],
  automation:    ["Automatisations", "⚙️"],
  scene:         ["Scènes", "🎬"],
  script:        ["Scripts", "📜"],
  input_boolean: ["Booléens", "🔘"],
  input_number:  ["Nombres", "🔢"],
  sun:           ["Soleil", "☀️"],
  button:        ["Boutons", "🔴"],
  input_button:  ["Boutons", "🔴"],
  number:        ["Nombres", "🔢"],
  update:        ["Mises à jour", "⬆️"],
  select:        ["Listes", "📋"],
  input_select:  ["Listes", "📋"],
  input_text:    ["Textes", "📝"],
  input_datetime:["Dates/heures", "📅"],
  timer:         ["Minuteries", "⏲️"],
};
const SMALL_MAX = 5;          // domaines avec < SMALL_MAX entites -> regroupes dans « Divers »
const DIVERS = "__divers__";  // cle synthetique du groupe fourre-tout
function domainLabel(d) { return d === DIVERS ? "Divers" : (DOMAIN_META[d] || [d, "📦"])[0]; }
function domainIcon(d)  { return d === DIVERS ? "🗃️" : (DOMAIN_META[d] || [d, "📦"])[1]; }
function entDomainOf(e) { return e.domain || (e.entity_id || "").split(".")[0]; }

let _entModal = null, _entOnPick = null, _entDomain = null;

function _entEls() {
  if (_entModal) return _entModal;
  const wrap = document.createElement("div");
  wrap.className = "ent-modal";
  wrap.innerHTML = `
    <div class="ent-modal-box">
      <div class="ent-modal-head">
        <strong>Choisir une entité Home Assistant</strong>
        <button type="button" class="btn btn-secondary btn-small" data-ent-close>Fermer</button>
      </div>
      <input type="text" class="form-input" data-ent-search placeholder="Filtrer par nom ou entity_id…">
      <div class="ent-domain-bar" data-ent-bar></div>
      <div class="ent-modal-list" data-ent-list></div>
      <div class="form-hint" data-ent-hint style="margin-top:0.5rem;"></div>
    </div>`;
  document.body.appendChild(wrap);
  _entModal = {
    root: wrap,
    search: wrap.querySelector("[data-ent-search]"),
    bar: wrap.querySelector("[data-ent-bar]"),
    list: wrap.querySelector("[data-ent-list]"),
    hint: wrap.querySelector("[data-ent-hint]"),
  };
  _entModal.search.addEventListener("input", () => _renderEntList(_entModal.search.value));
  _entModal.bar.addEventListener("click", (e) => {
    const chip = e.target.closest(".ent-chip");
    if (!chip) return;
    _entDomain = chip.dataset.domain || null;
    _renderDomainBar();
    _renderEntList(_entModal.search.value);
  });
  wrap.querySelector("[data-ent-close]").addEventListener("click", closeEntityPicker);
  wrap.addEventListener("click", (e) => { if (e.target === wrap) closeEntityPicker(); });
  _entModal.list.addEventListener("click", (e) => {
    const item = e.target.closest(".ent-item");
    if (!item || !_entOnPick) return;
    const cb = _entOnPick;
    closeEntityPicker();
    cb(item.dataset.eid);
  });
  return _entModal;
}

function _domainCounts() {
  const c = {};
  for (const e of (_haEntities || [])) {
    const d = entDomainOf(e);
    c[d] = (c[d] || 0) + 1;
  }
  return c;
}
function _bucketOf(e, counts) {
  const d = entDomainOf(e);
  return (counts[d] || 0) < SMALL_MAX ? DIVERS : d;
}

function _renderDomainBar() {
  const counts = _domainCounts();
  const bucket = {};
  for (const e of (_haEntities || [])) {
    const b = _bucketOf(e, counts);
    bucket[b] = (bucket[b] || 0) + 1;
  }
  const keys = Object.keys(bucket).filter(k => k !== DIVERS)
    .sort((a, b) => bucket[b] - bucket[a] || a.localeCompare(b));
  const total = (_haEntities || []).length;
  const chip = (val, label, icon, n, active) =>
    `<button type="button" class="ent-chip${active ? " active" : ""}" data-domain="${val === null ? "" : esc(val)}">`
    + `${icon} ${esc(label)}<span class="ent-chip-count">${n}</span></button>`;
  let html = chip(null, "Tous", "🗂️", total, _entDomain === null);
  html += keys.map(d =>
    chip(d, domainLabel(d), domainIcon(d), bucket[d], _entDomain === d)).join("");
  if (bucket[DIVERS])  // le fourre-tout en dernier
    html += chip(DIVERS, "Divers", domainIcon(DIVERS), bucket[DIVERS], _entDomain === DIVERS);
  _entEls().bar.innerHTML = html;
}

function _renderEntList(filter) {
  const q = norm(filter);
  const counts = _domainCounts();
  const matches = (_haEntities || []).filter(e =>
    (_entDomain === null || _bucketOf(e, counts) === _entDomain) &&
    (!q || e.entity_id.toLowerCase().includes(q) || norm(e.friendly_name).includes(q)));

  // Regroupe par bucket (les petits domaines sont fondus dans « Divers »).
  const groups = {};
  for (const e of matches) {
    const b = _bucketOf(e, counts);
    (groups[b] = groups[b] || []).push(e);
  }
  const order = Object.keys(groups).filter(k => k !== DIVERS)
    .sort((a, b) => groups[b].length - groups[a].length || a.localeCompare(b));
  if (groups[DIVERS]) order.push(DIVERS);  // « Divers » toujours a la fin

  let shown = 0, html = "";
  for (const d of order) {
    if (shown >= 400) break;
    const items = groups[d];
    html += `<div class="ent-group-head">${domainIcon(d)} ${esc(domainLabel(d))}`
      + `<span class="ent-group-count"> · ${items.length}</span></div>`;
    for (const e of items) {
      if (shown >= 400) break;
      shown++;
      const val = e.state ? esc(e.state) + (e.unit ? " " + esc(e.unit) : "") : "";
      html += `<div class="ent-item" data-eid="${esc(e.entity_id)}">
        <div class="ent-item-row">
          <div class="ent-item-main">
            <strong>${esc(e.friendly_name || e.entity_id)}</strong>
            <code>${esc(e.entity_id)}</code>
          </div>
          ${val ? `<div class="ent-state" title="${val}">${val}</div>` : ""}
        </div>
      </div>`;
    }
  }
  _entEls().list.innerHTML = html
    || `<div class="empty-state">${_haErreur ? "Home Assistant injoignable : réessaie dans un instant." : "Aucune entité"}</div>`;
}

async function openEntityPicker(onPick, hint) {
  const els = _entEls();
  _entOnPick = onPick;
  els.hint.textContent = hint || "Clique sur une entité pour l'insérer.";
  els.search.value = "";
  _entDomain = null;
  els.root.classList.add("open");
  if (!_haEntities || !_haEntities.length) {
    els.bar.innerHTML = "";
    els.list.innerHTML = `<div class="empty-state">Chargement des entités…</div>`;
  }
  await loadEntities();
  _renderDomainBar();
  _renderEntList("");
  setTimeout(() => els.search.focus(), 50);
}

function closeEntityPicker() {
  if (_entModal) _entModal.root.classList.remove("open");
  _entOnPick = null;
}

// Ouvre le selecteur et insere {state:<entite>|--} a la position du curseur.
function pickEntityInto(inputEl) {
  openEntityPicker((eid) => insertAtCursor(inputEl, `{state:${eid}|--}`),
    "L'entité est insérée comme {state:…|--} : sa valeur en direct.");
}

// ============================================================
// Presets de couleurs : pastilles cliquables + « enregistrer comme preset »
// ============================================================
function bindColorPresets(colorInput, container) {
  let presets = [];

  function render() {
    const cur = (colorInput.value || "").toLowerCase();
    container.innerHTML = presets.map((p, i) => {
      const hex = colorToHex(p.color);
      return `<button type="button" class="swatch${hex === cur ? " active" : ""}" data-i="${i}"
                title="${esc(p.name)} (${hex})" style="background:${hex};"></button>`;
    }).join("") +
      `<button type="button" class="swatch swatch-add" data-add title="Enregistrer la couleur actuelle comme preset">＋</button>`;
  }

  container.addEventListener("click", async (e) => {
    const sw = e.target.closest(".swatch");
    if (!sw) return;
    if (sw.dataset.add !== undefined) {
      const name = ((await Encre.demander("Nouveau preset de couleur", { label: "Nom", placeholder: "Ex. : Alerte porte", ok: "Enregistrer" })) || "").trim();
      if (!name) return;
      try {
        presets = await API.post("/settings/colors", { name: name.slice(0, 64), color: hexToInt(colorInput.value) });
        toast(`Preset « ${name} » enregistré`);
        render();
      } catch (err) { toast(err.message, "error"); }
      return;
    }
    const p = presets[+sw.dataset.i];
    if (!p) return;
    colorInput.value = colorToHex(p.color);
    colorInput.dispatchEvent(new Event("input", { bubbles: true }));
  });
  colorInput.addEventListener("input", render);
  colorInput.addEventListener("change", render);
  render();
  API.voir("/settings/colors", (d) => { presets = d; render(); }).catch(() => { /* pastilles en moins */ });
}

// ============================================================
// Channels Discord : favoris (Parametres) + channels detectes par le bot
// ============================================================
const NOUVEAU_SALON = "__nouveau_salon__";
const GENRES_SALON = { text: "Texte", announcement: "Annonces", forum: "Forum" };

// Liste déroulante des salons : favoris, salons vus par le bot, puis
// « + Nouveau salon… » qui crée le salon sur Discord sans quitter l'éditeur.
//   opts.genres  : genres proposés à la création (défaut texte + annonces)
//   opts.onForum : appelé avec le salon si on crée un forum depuis ce menu
async function bindChannelSelect(sel, idInput, emptyLabel, opts = {}) {
  let presets = [], botCh = [];
  const opt = (c) => `<option value="${esc(c.id)}"># ${esc(c.name)}${c.category ? " — " + esc(c.category) : ""}</option>`;
  // Le champ ID fait foi : le menu montre le salon correspondant, s'il est connu.
  const syncSel = () => {
    const v = idInput.value.trim();
    sel.value = v && [...sel.options].some(o => o.value === v) ? v : "";
  };
  const dessiner = () => {
    const out = [`<option value="">${esc(emptyLabel || "— choisir —")}</option>`];
    if (presets.length) {
      out.push('<optgroup label="★ Favoris">');
      presets.forEach(p => out.push(`<option value="${esc(p.channel_id)}">★ ${esc(p.name)}</option>`));
      out.push('</optgroup>');
    }
    if (botCh.length) {
      out.push('<optgroup label="Détectés par le bot">');
      botCh.forEach(c => out.push(opt(c)));
      out.push('</optgroup>');
    }
    out.push(`<option value="${NOUVEAU_SALON}">+ Nouveau salon…</option>`);
    sel.innerHTML = out.join("");
    syncSel();
  };
  sel.addEventListener("change", async () => {
    if (sel.value === NOUVEAU_SALON) {
      const courant = idInput.value.trim();
      syncSel();
      const salon = await ouvrirNouveauSalon({ genres: opts.genres, pres: courant });
      if (!salon) return;
      if (salon.kind === "forum" && opts.onForum) { opts.onForum(salon); return; }
      botCh.push({ id: salon.id, name: salon.name, category: salon.category });
      dessiner();
      sel.value = salon.id;
    }
    idInput.value = sel.value;
    idInput.dispatchEvent(new Event("input", { bubbles: true }));
  });
  idInput.addEventListener("input", syncSel);
  dessiner();
  // Salons connus tout de suite (gardés dans l'onglet), puis la liste fraîche.
  await Promise.allSettled([
    API.voir("/settings/channels", (d) => { presets = d; dessiner(); }),
    API.voir("/discord/channels", (d) => { botCh = d; dessiner(); }),
  ]);
}

// Fenêtre « Nouveau salon » : nom, genre, catégorie (ou nouvelle), place.
//   genres : liste parmi text / announcement / forum
//   pres   : id d'un salon existant, pour proposer sa catégorie et la place juste après
//   genre  : genre choisi au départ
// Renvoie le salon créé ({id, name, kind, category_id, category}) ou null.
async function ouvrirNouveauSalon({ genres, pres, genre } = {}) {
  genres = (genres && genres.length) ? genres : ["text", "announcement"];
  genre = genres.includes(genre) ? genre : genres[0];
  let cats = [];
  try { cats = await API.get("/discord/categories"); }
  catch (err) { toast(err.message, "error"); return null; }
  if (!cats.length) { toast("Bot Discord hors ligne.", "error"); return null; }
  const catPres = pres ? cats.find(c => c.channels.some(ch => ch.id === pres)) : null;

  return new Promise((resolve) => {
    let fini = false;
    const finir = (v) => { if (!fini) { fini = true; resolve(v); } };
    const f = Encre.feuille({ titre: "Nouveau salon", html: `
      <form class="form" autocomplete="off">
        <label class="lbl" for="bp-ns-nom">Nom</label>
        <input class="input" id="bp-ns-nom" maxlength="100" placeholder="alertes-maison" required>
        ${genres.length > 1 ? `
        <label class="lbl" for="bp-ns-genre">Type <button type="button" class="q" data-t="Type de salon" data-d="Texte : salon classique. Annonces : salon que les autres serveurs peuvent suivre (serveur Communauté). Forum : chaque notification va dans un post (serveur Communauté).">?</button></label>
        <select class="select" id="bp-ns-genre">${genres.map(g =>
          `<option value="${g}"${g === genre ? " selected" : ""}>${GENRES_SALON[g]}</option>`).join("")}</select>` : ""}
        <label class="lbl" for="bp-ns-cat">Catégorie</label>
        <select class="select" id="bp-ns-cat">
          ${cats.map(c => `<option value="${esc(c.id)}"${catPres && catPres.id === c.id ? " selected" : ""}>${c.id ? esc(c.name) : "Sans catégorie"}</option>`).join("")}
          <option value="${NOUVEAU_SALON}">+ Nouvelle catégorie…</option>
        </select>
        <input class="input" id="bp-ns-newcat" maxlength="100" placeholder="Nom de la catégorie" hidden>
        <label class="lbl" for="bp-ns-place">Place</label>
        <select class="select" id="bp-ns-place"></select>
        <div class="conf"><div class="bts"><button type="button" class="btn" data-non>Annuler</button>
        <button type="submit" class="btn pri">Créer le salon</button></div></div>
      </form>` });
    const $ = (s) => f.el.querySelector(s);
    const catSel = $("#bp-ns-cat"), placeSel = $("#bp-ns-place"), newCat = $("#bp-ns-newcat");
    const dessinerPlaces = () => {
      const nouvelle = catSel.value === NOUVEAU_SALON;
      newCat.hidden = !nouvelle;
      newCat.required = nouvelle;
      const cat = cats.find(c => c.id === catSel.value);
      const chans = nouvelle || !cat ? [] : cat.channels;
      placeSel.innerHTML = `<option value="end">À la fin</option><option value="start">Au début</option>` +
        chans.map(ch => `<option value="${esc(ch.id)}">Après #${esc(ch.name)}</option>`).join("");
      if (pres && chans.some(ch => ch.id === pres)) placeSel.value = pres;
    };
    catSel.addEventListener("change", () => { dessinerPlaces(); if (!newCat.hidden) newCat.focus(); });
    dessinerPlaces();
    $("[data-non]").addEventListener("click", () => { finir(null); f.fermer(); });
    $("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const nouvelle = catSel.value === NOUVEAU_SALON;
      const corps = {
        name: $("#bp-ns-nom").value.trim(),
        kind: $("#bp-ns-genre") ? $("#bp-ns-genre").value : genre,
        category_id: nouvelle ? null : (catSel.value || null),
        new_category: nouvelle ? newCat.value.trim() : null,
        position: placeSel.value,
      };
      if (!corps.name) return;
      const bouton = $('button[type="submit"]');
      bouton.disabled = true;
      try {
        const salon = await API.post("/discord/channels", corps);
        toast(`Salon #${salon.name} créé`);
        finir(salon);
        f.fermer();
      } catch (err) {
        toast(err.message, "error");
        bouton.disabled = false;
      }
    });
    // Fermée autrement (croix, voile, retour du téléphone) : rien de créé.
    const surveiller = setInterval(() => { if (f.ferme) { clearInterval(surveiller); finir(null); } }, 300);
    setTimeout(() => $("#bp-ns-nom").focus(), 50);
  });
}

// ============================================================
// Choix parmi quelques valeurs, tout visible (segments « encre »).
//   el : <div class="seg"><button data-v="…">…</button>…</div>
// Renvoie { lire(), mettre(valeur) }. `surChoix(valeur)` : après un clic et après mettre().
// ============================================================
function segments(el, surChoix) {
  const boutons = [...el.querySelectorAll("[data-v]")];
  el.setAttribute("role", "group");
  let valeur = "";
  const mettre = (v) => {
    valeur = v;
    boutons.forEach(b => {
      b.classList.toggle("on", b.dataset.v === v);
      b.setAttribute("aria-pressed", String(b.dataset.v === v));
    });
    if (surChoix) surChoix(v);
  };
  boutons.forEach(b => b.addEventListener("click", () => {
    if (b.dataset.v === valeur) return;
    mettre(b.dataset.v);
    b.dispatchEvent(new Event("input", { bubbles: true }));   // « modifications non enregistrées »
  }));
  return { lire: () => valeur, mettre };
}

// ============================================================
// Liste qu'on range (boutons, valeurs, blocs) : le même objet garde sa ligne d'un dessin à
// l'autre, et le hub fait glisser celles qui changent de place (Anim.ranger).
// Renvoie dessiner(objets, (objet, rang) => html de sa ligne). `apres` règle ce qui change la
// hauteur des lignes, avant que le hub mesure leur nouvelle place.
// ============================================================
function rangerLignes(zone, vide, apres = () => {}) {
  const lignes = new WeakMap();
  const neuve = (html) => {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstElementChild;
  };
  const placer = (objets, html) => {
    zone.replaceChildren(...objets.map((o, i) => {
      const l = neuve(html(o, i)), garde = lignes.get(o);
      if (!garde) { lignes.set(o, l); return l; }
      garde.className = l.className;
      garde.style.transform = "";                  // bloc posé après un glisser
      Object.assign(garde.dataset, l.dataset);
      garde.replaceChildren(...l.childNodes);
      return garde;
    }));
    apres();
  };
  return (objets, html) => {
    if (!objets.length) zone.innerHTML = `<div class="hint" style="margin:0;">${vide}</div>`;
    // Rien d'animé quand tout est nouveau (la page arrive, une configuration est collée).
    else if (window.Anim && objets.some(o => lignes.has(o))) Anim.ranger(zone, () => placer(objets, html));
    else placer(objets, html);
  };
}

// ============================================================
// Constructeur de boutons d'action (Home Assistant, lien, webhook)
//   list     : tableau d'objets {label, style, emoji, action, url,
//              ha_service, ha_entity_id, ha_data_json}
//              (modifie sur place : les champs inconnus, ex. id, sont conserves)
//   onChange : rappel apres chaque modif (apercu)
//   menu     : notifications seulement, { actif(), activer() } : les boutons
//              peuvent aller dans le menu « … » d'un message enrichi
// ============================================================
const BTN_ACTIONS = [
  ["ha", "Home Assistant"],
  ["link", "Lien"],
  ["webhook", "Webhook"],
];

function createHaButtonsBuilder(container, getList, onChange, menu) {
  const changed = () => { if (onChange) onChange(); };
  const dansLeMenu = (b) => !!(menu && b.menu && menu.actif());
  brancherQuestions(container, el => getList()[+el.closest("[data-bidx]").dataset.bidx], () => {
    changed();
    container.querySelectorAll("[data-bconfirm]").forEach(c => { c.closest("label").hidden = !!formDe(c).length; });
  });
  const formDe = (el) => getList()[+el.closest("[data-bidx]").dataset.bidx].form || [];

  function actionFields(b) {
    const act = b.action || "ha";
    if (act === "ha") {
      return `
          <div>
            <label class="form-label">Action HA (service)</label>
            <input class="form-input ha-service-input" data-bk="ha_service" value="${esc(b.ha_service || "")}" placeholder="light.toggle">
          </div>
          <div>
            <label class="form-label">Entité</label>
            <div style="display:flex; gap:0.3rem;">
              <input class="form-input ha-entity-input" data-bk="ha_entity_id" value="${esc(b.ha_entity_id || "")}" placeholder="light.salon" style="flex:1;">
              <button type="button" class="md-btn" data-bpick title="Choisir une entité" aria-label="Choisir une entité">${icone("search", "s16")}</button>
            </div>
          </div>`;
    }
    const isLink = act === "link";
    return `
          <div class="ha-btn-wide">
            <label class="form-label">${isLink ? "Adresse à ouvrir" : "URL appelée au clic"}<button type="button" class="help-dot" data-help="${isLink ? "btn_link" : "btn_webhook"}">?</button></label>
            <input class="form-input" data-bk="url" value="${esc(b.url || "")}" placeholder="${isLink ? "https://… ou {var:lien}" : "https://monsite/api/botpanel"}" inputmode="url">
          </div>`;
  }

  const dessiner = rangerLignes(container, "Aucun bouton pour l'instant.");
  function render() {
    const list = getList();
    dessiner(list, (b, i) => {
      const act = b.action || "ha";
      const advOpen = b.ha_data_json ? "open" : "";
      return `
      <div class="ha-btn-row" data-bidx="${i}">
        <div class="btn-action-pick" role="group" aria-label="Type d'action">
          ${BTN_ACTIONS.map(([v, l]) =>
            `<button type="button" class="md-btn ${v === act ? "active" : ""}" data-bact="${v}" aria-pressed="${v === act}">${l}</button>`).join("")}
        </div>
        <div class="ha-btn-grid">
          <div>
            <label class="form-label">Texte du bouton</label>
            <div style="display:flex; gap:0.3rem;">
              <input class="form-input" data-bk="emoji" value="${esc(b.emoji || "")}" placeholder="😀" style="width:3.2rem; text-align:center;">
              <input class="form-input" data-bk="label" value="${esc(b.label || "")}" placeholder="${act === "link" ? "Lire la recette" : "Allumer"}" style="flex:1;">
              <button type="button" class="md-btn" data-bemoji title="Choisir un emoji">😀</button>
            </div>
          </div>
          <div>
            <label class="form-label">Couleur</label>
            ${act === "link"
              ? `<select class="form-select" disabled title="Discord affiche toujours les liens en gris"><option>Gris (lien)</option></select>`
              : `<select class="form-select" data-bk="style">
              ${Object.keys(STYLE_BG).map(s =>
                `<option value="${s}" ${s === (b.style || "primary") ? "selected" : ""}>${STYLE_LABEL[s]}</option>`).join("")}
            </select>`}
          </div>
          ${actionFields(b)}
        </div>
        ${act === "link" ? "" : `
        <details class="ha-btn-adv" ${advOpen}>
          <summary>${act === "ha" ? "Options avancées (data JSON)" : "Données envoyées (JSON)"}</summary>
          <input class="form-input" data-bk="ha_data_json" value="${esc(b.ha_data_json || "")}" placeholder='${act === "ha" ? '{"brightness": 255}' : '{"recette": "{var:id}"}'}'>
        </details>`}
        ${act === "link" ? "" : `
        <details class="ha-btn-adv" ${(b.form || []).length ? "open" : ""}>
          <summary>Questions posées au clic<button type="button" class="help-dot" data-help="btn_form">?</button></summary>
          <div data-questions>${questionsHtml(b.form || [])}</div>
          <button type="button" class="md-btn" data-qajouter ${(b.form || []).length >= QUESTIONS_MAX ? "hidden" : ""}>+ Question</button>
        </details>`}
        ${dansLeMenu(b) ? `
        <div class="bp-cote bp-dessous">
          <input class="form-input" data-bk="menu_group" value="${esc(b.menu_group || "")}" maxlength="80" placeholder="Titre au-dessus (facultatif)" aria-label="Titre au-dessus, dans le menu">
          <input class="form-input" data-bk="description" value="${esc(b.description || "")}" maxlength="300" placeholder="Petite ligne dessous (facultatif)" aria-label="Petite ligne dessous, dans le menu">
        </div>` : ""}
        <div class="ha-btn-tools">
          <div class="bp-question">
            ${menu ? `<label class="form-checkbox"><input type="checkbox" data-bmenu ${dansLeMenu(b) ? "checked" : ""}> Dans le menu •••<button type="button" class="help-dot" data-help="btn_menu">?</button></label>` : ""}
            ${act === "link" ? "" : `<label class="form-checkbox" ${(b.form || []).length ? "hidden" : ""}><input type="checkbox" data-bconfirm ${b.confirm ? "checked" : ""}> Demander « Tu es sûr ? »</label>`}
          </div>
          <button type="button" class="md-btn" data-bup ${i === 0 ? "disabled" : ""} title="Monter">↑</button>
          <button type="button" class="md-btn" data-bdown ${i === list.length - 1 ? "disabled" : ""} title="Descendre">↓</button>
          <button type="button" class="btn btn-danger btn-small" data-bdel>Retirer</button>
        </div>
      </div>`;
    });

    container.querySelectorAll(".ha-btn-row").forEach(row => {
      const idx = +row.dataset.bidx;
      const item = () => getList()[idx];
      row.querySelectorAll("[data-bk]").forEach(inp => {
        const sync = () => { item()[inp.dataset.bk] = inp.value; changed(); };
        inp.addEventListener("input", sync);
        inp.addEventListener("change", sync);
      });
      const question = row.querySelector("[data-bconfirm]");
      if (question) question.addEventListener("change", () => { item().confirm = question.checked; changed(); });
      const rangeAuMenu = row.querySelector("[data-bmenu]");
      if (rangeAuMenu) rangeAuMenu.addEventListener("change", () => {
        item().menu = rangeAuMenu.checked;
        if (rangeAuMenu.checked) menu.activer();
        render(); changed();
      });
      row.querySelectorAll("[data-bact]").forEach(btn => btn.addEventListener("click", () => {
        if ((item().action || "ha") === btn.dataset.bact) return;
        item().action = btn.dataset.bact;
        render(); changed();
      }));
      row.querySelector("[data-bemoji]").addEventListener("click", () =>
        openEmojiPicker((e) => {
          const inp = row.querySelector('[data-bk="emoji"]');
          inp.value = e;
          inp.dispatchEvent(new Event("input", { bubbles: true }));
        }));
      const pick = row.querySelector("[data-bpick]");
      if (pick) pick.addEventListener("click", () =>
        openEntityPicker((eid) => {
          const inp = row.querySelector('[data-bk="ha_entity_id"]');
          inp.value = eid;
          inp.dispatchEvent(new Event("input", { bubbles: true }));
        }, "Entité ciblée par le bouton."));
      const move = (delta) => {
        const list = getList();
        const [it] = list.splice(idx, 1);
        list.splice(idx + delta, 0, it);
        render(); changed();
      };
      row.querySelector("[data-bup]").addEventListener("click", () => move(-1));
      row.querySelector("[data-bdown]").addEventListener("click", () => move(1));
      row.querySelector("[data-bdel]").addEventListener("click", () => {
        getList().splice(idx, 1);
        render(); changed();
      });
      const svc = row.querySelector(".ha-service-input");
      if (svc) attachAutocomplete(svc, "/ha/services", it => it.service, it => it.service);
      const ent = row.querySelector(".ha-entity-input");
      if (ent) attachAutocomplete(ent, "/ha/entities", it => it.friendly_name, it => it.entity_id);
    });
  }

  return {
    render,
    add() {
      getList().push({ label: "Action", style: "primary", emoji: "", action: "ha", url: "", ha_service: "", ha_entity_id: "", ha_data_json: "" });
      render(); changed();
    },
  };
}

// Un bouton est complet s'il a un texte et sa cible (service HA ou URL).
function isButtonComplete(b) {
  if (!(b.label || "").trim()) return false;
  return (b.action || "ha") === "ha" ? !!(b.ha_service || "").trim() : !!(b.url || "").trim();
}

// Ce qui manque à un bouton, en une phrase ("" s'il est complet). Un bouton encore
// vierge (juste ajouté, rien de rempli) compte aussi : il ne doit pas disparaître sans rien dire.
function manqueAuBouton(b) {
  const action = b.action || "ha";
  if (!(b.label || "").trim()) return "il manque son texte";
  if (action === "ha" && !(b.ha_service || "").trim()) return "choisis une action Home Assistant (ou retire-le)";
  if (action !== "ha" && !(b.url || "").trim()) return "il manque son adresse";
  if (action === "link") return "";
  if (!jsonCorrect(b.ha_data_json, action === "ha")) return "ses données ne sont pas du JSON correct";
  return manqueAuxQuestions(b.form);
}

// Données au format JSON, ou vide (`objet` : {"clé": valeur} obligatoire, pour Home
// Assistant). Sans ce contrôle, le bot ignore un JSON faux sans rien dire.
function jsonCorrect(texte, objet) {
  const t = (texte || "").trim();
  if (!t) return true;
  try {
    const v = JSON.parse(t);
    return !objet || (!!v && typeof v === "object" && !Array.isArray(v));
  } catch { return false; }
}

// Vérifie les boutons avant d'enregistrer ou de tester. Affiche le premier souci,
// montre le bouton concerné et renvoie false.
function boutonsPrets(list, container) {
  for (const [i, b] of (list || []).entries()) {
    const manque = manqueAuBouton(b);
    if (!manque) continue;
    toast(`Bouton ${i + 1}${(b.label || "").trim() ? ` « ${b.label.trim()} »` : ""} : ${manque}.`, "error");
    const row = container && container.querySelector(`[data-bidx="${i}"]`);
    if (row) row.scrollIntoView({ behavior: "smooth", block: "center" });
    return false;
  }
  return true;
}

// Nettoie un bouton avant envoi a l'API (champs vides -> null, champs inutiles retires).
function cleanHaButton(b) {
  const action = b.action || "ha";
  const out = {
    label: b.label.trim(),
    style: b.style || "primary",
    emoji: (b.emoji || "").trim() || null,
    action,
    url: null, ha_service: null, ha_entity_id: null, ha_data_json: null,
    confirm: action !== "link" && !!b.confirm,
  };
  if (action === "ha") {
    out.ha_service = b.ha_service.trim();
    out.ha_entity_id = (b.ha_entity_id || "").trim() || null;
    out.ha_data_json = (b.ha_data_json || "").trim() || null;
  } else {
    out.url = b.url.trim();
    if (action === "webhook") out.ha_data_json = (b.ha_data_json || "").trim() || null;
  }
  if (action !== "link" && (b.form || []).length) {
    out.form = nettoyerQuestions(b.form);
    out.confirm = false;                        // « Envoyer » ou « Annuler » : la question est déjà posée
  }
  return out;
}

// `deNotif` : notifications seulement. L'id (0 = bouton nouveau) garde les clics des messages
// déjà envoyés, même si les boutons sont réordonnés ou retirés ; et la place dans le menu.
function cleanHaButtons(list, deNotif) {
  return (list || []).filter(isButtonComplete).map(b => (deNotif ? {
    ...cleanHaButton(b), id: b.id || 0, menu: !!b.menu,
    menu_group: (b.menu_group || "").trim() || null, description: (b.description || "").trim() || null,
  } : cleanHaButton(b)));
}

// ============================================================
// Pages liste : regroupement repliable (notifications, commandes, monitoring)
// ============================================================
// Affiche tout de suite la dernière liste connue, puis la fraîche (API.voir).
// Serveur injoignable : la liste déjà affichée reste, avec un message.
async function chargerListe(root, chemin, dessiner) {
  try {
    await API.voir(chemin, dessiner);
  } catch (e) {
    if (root.querySelector(".group-card, .empty-title")) { toast(e.message, "error"); return; }
    root.innerHTML = `<div class="card"><div class="empty-state">${esc(e.message)}
      <div class="empty-cta"><button type="button" class="btn btn-secondary btn-small" data-reessayer>Réessayer</button></div></div></div>`;
    root.querySelector("[data-reessayer]").addEventListener("click", () => location.reload());
  }
}

// Retour d'un éditeur (/notifications#r-12) : on revient sur la ligne, sans chercher où on était.
// Refait si la liste fraîche remplace la liste gardée dans les secondes qui suivent.
const ligneVoulue = /^#r-\d+$/.test(location.hash) ? { id: location.hash.slice(1), fin: Date.now() + 2500 } : null;
function montrerLigne(root) {
  if (!ligneVoulue || Date.now() > ligneVoulue.fin) return;
  const ligne = root.querySelector(`#${ligneVoulue.id}`);
  if (!ligne) return;
  const groupe = ligne.closest("details");
  if (groupe) groupe.open = true;
  ligne.scrollIntoView({ block: "center" });
  if (window.Anim) Anim.reflet(ligne);
  if (location.hash) history.replaceState(history.state, "", location.pathname + location.search);
}

function lireGroupes(cle) {
  try { return new Set(JSON.parse(localStorage.getItem(cle) || "[]")); } catch { return new Set(); }
}

function renderGroupedList(root, items, groupOf, rowHtml, storageKey) {
  const byGroup = new Map();
  for (const it of items) {
    const key = (groupOf(it) || "").trim();
    if (!byGroup.has(key)) byGroup.set(key, []);
    byGroup.get(key).push(it);
  }
  const names = [...byGroup.keys()].sort((a, b) => {
    if (a === "" && b !== "") return 1;
    if (b === "" && a !== "") return -1;
    return a.localeCompare(b, "fr", { sensitivity: "base", numeric: true });
  });
  const closed = lireGroupes(storageKey);

  root.innerHTML = names.map(name => {
    const list = byGroup.get(name);
    return `
      <details class="card group-card" data-group="${esc(name)}" ${closed.has(name) ? "" : "open"}>
        <summary>
          <span class="group-arrow">&#9656;</span>
          <span class="group-name">${esc(name || "Sans groupe")}</span>
          <span class="group-count">${list.length}</span>
        </summary>
        <div class="group-list">${list.map(rowHtml).join("")}</div>
      </details>`;
  }).join("");

  montrerLigne(root);
  root.querySelectorAll("details.group-card").forEach(d => {
    d.addEventListener("toggle", () => {
      if (root.classList.contains("bp-recherche")) return;  // ouvert par la recherche (ux.js)
      const set = lireGroupes(storageKey);
      if (d.open) set.delete(d.dataset.group); else set.add(d.dataset.group);
      try { localStorage.setItem(storageKey, JSON.stringify([...set])); } catch { /* ignore */ }
    });
  });
}

// Remplit un <datalist> avec des valeurs uniques triees.
function fillDatalist(dl, values) {
  if (!dl) return;
  dl.innerHTML = [...new Set(values.filter(Boolean))].sort()
    .map(v => `<option value="${esc(v)}">`).join("");
}
