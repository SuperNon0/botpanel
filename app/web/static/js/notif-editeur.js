/* Éditeur d'une notification (/notifications/new et /notifications/<id>).
   - l'essentiel d'abord : où, titre, message, couleur, importance ; le reste est replié
   - une nouvelle notification reprend les réglages de la dernière, son identifiant
     vient du titre
   - une seule mise en page en blocs (champs, textes, images, traits, boutons) ;
     envoyée en classique (colonnes) quand elle le permet, sinon en « enrichi »
   Briques communes aux éditeurs : editor.js. */
const form = document.getElementById("notif-form");
const NOTIF_ID = +form.dataset.id || null;
const $ = (id) => document.getElementById(id);
const builder = $("btn-builder");
const montrer = (id, oui) => { $(id).hidden = !oui; };

// ============================================================
// Texte : Markdown, emoji, entité, variable
// ============================================================
function wrapSelection(textarea, wrap) {
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const before = textarea.value.slice(0, start);
  const sel = textarea.value.slice(start, end) || "texte";
  const after = textarea.value.slice(end);
  textarea.value = before + wrap + sel + wrap + after;
  textarea.focus();
  textarea.selectionStart = start + wrap.length;
  textarea.selectionEnd = start + wrap.length + sel.length;
  textarea.dispatchEvent(new Event("input", { bubbles: true }));
}

document.querySelectorAll(".md-toolbar .md-btn[data-wrap]").forEach(btn => {
  btn.addEventListener("click", () => {
    wrapSelection($("f-message"), btn.dataset.wrap);
  });
});

$("msg-insert-emoji").addEventListener("click", () => {
  openEmojiPicker((e) => insertAtCursor($("f-message"), e));
});

$("msg-insert-entity").addEventListener("click", () =>
  pickEntityInto($("f-message")));

$("msg-insert-var").addEventListener("click", async () => {
  const nom = await Encre.demander("Insérer une variable", { label: "Nom", placeholder: "titre", ok: "Insérer" });
  const propre = norm(nom || "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (propre) insertAtCursor($("f-message"), `{var:${propre}}`);
});

// ============================================================
// Mode Proxmox : palette de variables + config à coller + test avec exemple
// ============================================================
const PVE_VARS = [
  ["statut","statut"], ["resume","résumé VMs"], ["vmid","vmid"], ["nom","nom"],
  ["duree","durée"], ["taille","taille"], ["datastore","datastore"], ["date","date"],
  ["severite","gravité"], ["titre","titre"], ["message","message"],
  // Spécifiques PBS (sync) — vides pour un backup PVE :
  ["job_id","job (PBS)"], ["remote","remote (PBS)"], ["remote_store","destination (PBS)"],
];
const PVE_SAMPLE = {
  statut:"✅ OK", vmid:"101", nom:"web-server", duree:"2m 15s", taille:"1,24 Go",
  datastore:"local-store", date:"24/09/2026 03:00", severite:"info",
  titre:"Sync job 'ovh-sync' successful",
  resume:"✅ 108 · Cine · 33s · 1.021 Go\n❌ 109 · FuelLog · 47s · 1.328 Go",
  message:"INFO: Backup job finished successfully\nVM 101 (web-server): ok, 1.24 GiB, 2m 15s",
  job_id:"ovh-sync", remote:"self", remote_store:"ovh-offsite",
};
let proxmoxMode = false;
let lastEditable = $("f-message");

form.addEventListener("focusin", (e) => {
  const t = e.target;
  if (t && (t.tagName === "TEXTAREA" || (t.tagName === "INPUT" && t.type === "text"))) lastEditable = t;
});

function insertVar(name) {
  const el = lastEditable || $("f-message");
  insertAtCursor(el, `{var:${name}}`);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

function renderProxmoxVarsInto(id) {
  const wrap = $(id);
  if (!wrap) return;
  wrap.innerHTML = PVE_VARS.map(([n,l]) => `<button type="button" class="pvar-btn" data-v="${n}">{${esc(l)}}</button>`).join("");
  wrap.querySelectorAll(".pvar-btn").forEach(b => b.addEventListener("click", () => insertVar(b.dataset.v)));
}
function renderProxmoxVars() {
  renderProxmoxVarsInto("proxmox-vars");         // palette sous le message (va dans le dernier champ touché)
}

function buildProxmoxHelp() {
  const origin = window.location.origin;
  const slug = champSlug.value.trim() || "<slug>";
  const url = `${origin}/api/integration/proxmox/${slug}`;
  const header = "Authorization: Bearer <clé de l'appareil « Proxmox »>";
  // NB : on assemble par concaténation pour ne pas écrire la double-accolade
  // ouvrante en clair (Jinja rend cette page et l'interpréterait).
  const OB = "{";
  const body = OB+OB+" severity }}\n" + OB+OB+" title }}\n" + OB+OB+" message }}";
  const cb = (label, val) => `<p class="help-label">${label}</p><div class="code-block">` +
    `<button type="button" class="copy-btn" data-copy="${esc(val)}">Copier</button><pre>${esc(val)}</pre></div>`;
  window.BP_HELP["proxmox"] = {
    title: "Mode Proxmox — comment ça marche",
    html:
      '<p>Proxmox VE / PBS envoie la notification <b>directement</b> à BotPanel (aucun script). Tout se configure dans <b>Datacenter → Notifications</b>.</p>' +
      '<div class="hbox hbox-tip"><b>1.</b> Ajoute une cible <b>Webhook</b> avec l\'URL ci-dessous.<br>' +
      '<b>2.</b> Ajoute l\'en-tête <code>Authorization</code> avec la clé d\'un appareil « Proxmox » (Paramètres → Intégrations → Appareils connectés, droit Home Assistant et Proxmox).<br>' +
      '<b>3.</b> Mets le <b>corps</b> ci-dessous (format 3 lignes, ultra-robuste).<br>' +
      '<b>4.</b> Ajoute un <b>Matcher</b> pour router tes backups / sync vers cette cible.</div>' +
      cb("URL (webhook)", url) + cb("En-tête", header) + cb("Corps (Body)", body) +
      '<p class="help-label">Variables à placer où tu veux</p>' +
      '<p><code>{var:statut}</code> <code>{var:vmid}</code> <code>{var:nom}</code> <code>{var:duree}</code> ' +
      '<code>{var:taille}</code> <code>{var:datastore}</code> <code>{var:message}</code></p>' +
      '<div class="hbox hbox-ok">Couleur <b>rouge</b> automatique si le backup est en erreur, verte/ta couleur si OK.</div>' +
      '<div class="hbox hbox-info">Avant le premier vrai backup, l\'aperçu et <b>Tester</b> utilisent des valeurs d\'exemple.</div>',
  };
}

function setProxmoxMode(on) {
  proxmoxMode = on;
  $("proxmox-panel").style.display = on ? "" : "none";
  $("msg-proxmox").classList.toggle("active", on);
  if (on) { renderProxmoxVars(); buildProxmoxHelp(); }
  updatePreview();
}

$("msg-proxmox").addEventListener("click", () => setProxmoxMode(!proxmoxMode));

function detectProxmox() {
  const hay = [$("f-title").value, $("f-message").value,
    $("f-footer").value, ...champsDe().map(f => (f.name||"")+" "+(f.value_template||""))].join(" ");
  // Un seul {var:nom} ne suffit pas : bien d'autres messages ont un nom ou une durée.
  return new Set(hay.match(/\{var:(statut|vmid|nom|duree|taille|datastore|severite)\}/g)).size > 1;
}

// ============================================================
// Aperçu en direct
// ============================================================
let buttons = [];
// Les champs sont des blocs « Champ » de la mise en page.
const champsDe = () => (blocs || []).filter(b => b.champ)
  .map(b => ({ name: b.nom, value_template: b.text, inline: b.inline !== false }));

const estUneImage = (url) => /^https?:\/\/[^{}\s]+$/i.test(url);
// Une image qu'on ne peut pas montrer garde sa place, avec la raison.
const sansImage = (classe, raison) => `<div class="${classe} bp-image-a-venir">${esc(raison)}</div>`;
function imageHtml(brut, classe) {
  const url = avecValeurs(brut).trim();
  if (!url) return (brut || "").trim() ? sansImage(classe, "Image absente") : "";
  return estUneImage(url) ? `<img class="${classe}" src="${esc(url)}" alt="">` : sansImage(classe, url);
}
$("preview").addEventListener("error", ({ target: img }) => {
  if (img.tagName === "IMG") img.outerHTML = sansImage(img.className, "Cette image ne s'affiche pas");
}, true);

function piedHtml() {
  const f = avecValeurs($("f-footer").value);
  const date = $("f-ts").checked ? formatTsFr(new Date()) : "";
  const pied = [f, date].filter(Boolean).join(" · ");
  return pied ? `<div class="embed-footer-row"><span class="embed-footer">${esc(pied)}</span></div>` : "";
}
function rangeeHtml(liste, menu) {
  const extra = [];
  if ($("f-snz-btn").checked) extra.push($("f-snz-choix").checked ? "Me le rappeler…" : "Snooze");
  if ($("f-del-btn").checked) extra.push("Supprimer");
  const html = previewButtonsHtml(liste, extra, menu);
  return html ? `<div class="embed-buttons">${html}</div>` : "";
}
const titreHtml = () => `<div class="embed-title">${renderDiscordMd(avecValeurs($("f-title").value) || "Titre")}</div>`;
const messageHtml = () => `<div class="embed-desc">${renderDiscordMd(avecValeurs($("f-message").value) || "Message")}</div>`;

function apercuClassique() {
  const champ = (nom, valeur, inline) => `
    <div class="embed-field ${inline ? "inline" : ""}">
      <div class="embed-field-name">${nom ? renderDiscordMd(avecValeurs(nom)) : "&#8203;"}</div>
      <div class="embed-field-val">${valeur ? renderDiscordMd(avecValeurs(valeur)) : "&#8203;"}</div>
    </div>`;
  const champs = blocs.map(b => b.champ ? champ(b.nom, b.text, b.inline !== false)
    : b.type === "text" ? champ("", b.text, false) : "").join("");
  return `<div class="bp-a-cote"><div>${titreHtml()}${messageHtml()}</div>${imageHtml($("f-icon").value, "bp-vignette")}</div>`
    + (champs ? `<div class="embed-fields">${champs}</div>` : "")
    + imageHtml(grandeImage() || "", "bp-grande") + piedHtml() + rangeeHtml(buttons);
}

// Comme app/bot/mise_en_page.py : mêmes blocs, même ordre.
function apercuEnrichi() {
  const places = new Set(blocs.filter(b => b.droite === "bouton").map(b => b.bouton));
  const html = {
    main: () => `<div class="bp-a-cote"><div>${titreHtml()}${messageHtml()}</div>${imageHtml($("f-icon").value, "bp-vignette")}</div>`,
    text: (b) => {
      const cote = b.droite === "image" ? imageHtml(b.image, "bp-vignette")
        : b.droite === "bouton" && b.bouton ? `<div class="embed-buttons">${previewButtonsHtml([b.bouton])}</div>` : "";
      const nom = b.champ ? avecValeurs(b.nom).trim() || "Champ" : "";
      const valeur = avecValeurs(b.text).trim();
      const md = !nom ? avecValeurs(b.text) || "Texte"
        : b.memeLigne && !valeur.includes("\n") ? `**${nom}** ${valeur}` : `**${nom}**\n${valeur}`;
      return `<div class="bp-a-cote"><div class="embed-desc">${renderDiscordMd(md)}</div>${cote}</div>`;
    },
    images: (b) => {
      const vues = adresses(b).map(u => imageHtml(u, "bp-tuile"));
      return vues.length ? `<div class="bp-mosaique" data-n="${vues.length}">${vues.join("")}</div>` : "";
    },
    separator: (b) => `<div class="bp-trait${b.line ? "" : " sans"}${b.large ? " grand" : ""}"></div>`,
    buttons: () => rangeeHtml(buttons.filter(b => !b.menu && !places.has(b)), buttons.filter(b => b.menu)),
  };
  // Les blocs repliés de suite, au même titre, partagent un pli.
  let sortie = "", titre = null;
  const fermer = () => { if (titre !== null) sortie += "</div></details>"; titre = null; };
  blocs.forEach((b, i) => {
    const contenu = (html[b.type] || (() => ""))(b);
    const t = titreDuPli(b);
    if (t !== titre) fermer();
    if (!contenu) return;
    if (t !== null && titre === null) {
      const precision = avecValeurs(b.precision).trim();
      sortie += `<details class="d-pli" data-cle="pli${i}${b.ouvert ? "-ouvert" : ""}" ${b.ouvert ? "open" : ""}>
        <summary><span>${esc(avecValeurs(t))}${precision ? `<small>${esc(precision)}</small>` : ""}</span></summary><div class="d-pli-corps">`;
      titre = t;
    }
    sortie += contenu;
  });
  fermer();
  return sortie + piedHtml();
}

// Remplace l'aperçu ; un menu ou un pli que tu as ouvert le reste pendant que tu écris.
function mettreApercu(zone, html) {
  if (zone.dataset.html === html) return;             // les images ne clignotent pas
  const etats = new Map([...zone.querySelectorAll("[data-cle]")].map(d => [d.dataset.cle, d.open]));
  zone.innerHTML = html;
  zone.dataset.html = html;
  zone.querySelectorAll("[data-cle]").forEach(d => { d.open = etats.get(d.dataset.cle) ?? d.open; });
}

function updatePreview() {
  const snooze = $("f-snz-btn").checked, auChoix = $("f-snz-choix").checked;
  montrer("snooze-demander", snooze);
  montrer("snooze-wrap", snooze && !auChoix);
  montrer("snooze-choix", snooze && auChoix);
  const zone = $("preview");
  zone.style.borderLeftColor = $("f-color").value || "#e8c547";
  const classique = estClassique();
  zone.classList.toggle("bp-enrichi", !classique);
  mettreApercu(zone, classique ? apercuClassique() : apercuEnrichi());
  $("mode-dit").textContent = classique
    ? "Part en classique : vrais champs, ceux « côte à côte » en colonnes."
    : `Part en enrichi (raison : ${raisonEnrichi()}) : pas de colonnes, chaque champ a son nom puis sa valeur.`;
  montrerReglages(classique);
  direPlis();
  direValeurs();
  direTropLong(classique);
}

// ============================================================
// Valeurs du dernier vrai envoi : l'aperçu montre un vrai message, pas des {var:…}
// ============================================================
let dernierEnvoi = { quand: null, valeurs: {} };
let valeursMontrees = true;         // false : tu as demandé à voir les {var:…}
// « de 14:05 », « d'hier 09:12 », « du 22/12 09:12 »
const quandDit = (s) => { const t = dateCourte(s); return t.startsWith("hier") ? `d'${t}` : `${t.includes("/") ? "du" : "de"} ${t}`; };

function direValeurs() {
  const utiles = [...form.querySelectorAll("input, textarea")].some(c => c.value.includes("{var:"));
  const exemple = !dernierEnvoi.quand && proxmoxMode;
  const valeurs = dernierEnvoi.quand ? dernierEnvoi.valeurs : exemple ? PVE_SAMPLE : null;
  const voulues = valeursMontrees ? valeurs : null;
  if (voulues !== _valeursEnvoi) { _valeursEnvoi = voulues; return updatePreview(); }
  montrer("valeurs-envoi", utiles);
  montrer("valeurs-changer", !!valeurs);
  $("valeurs-dit").textContent = !valeurs ? "Se remplira au prochain vrai envoi."
    : !valeursMontrees ? "Les variables sont montrées telles quelles."
    : exemple ? "Rempli avec des valeurs d'exemple."
    : `Rempli avec l'envoi ${quandDit(dernierEnvoi.quand)}.`;
  $("valeurs-changer").textContent = valeursMontrees ? "Voir les variables" : "Remettre les valeurs";
}
$("valeurs-changer").addEventListener("click", () => { valeursMontrees = !valeursMontrees; updatePreview(); });

// Ce que Discord coupera (limites de build_embed et de mise_en_page.py).
function direTropLong(classique) {
  const textes = classique
    ? [["Titre", $("f-title").value, 256], ["Message", $("f-message").value, 4096],
      ...blocs.filter(b => b.type === "text").flatMap(b => [[`Nom « ${b.nom} »`, b.champ ? b.nom : "", 256],
        [b.champ ? `Champ « ${avecValeurs(b.nom)} »` : "Texte", b.text, 1024]])]
    : [["Message entier", ["f-title", "f-message", "f-footer"].map(id => $(id).value)
      .concat(blocs.filter(b => b.type === "text").flatMap(b => [b.champ ? b.nom : "", b.text])).join(""), 4000]];
  const trop = textes.map(([nom, brut, max]) => [nom, [...avecValeurs(brut)].length, max]).filter(([, n, max]) => n > max);
  montrer("apercu-trop-long", trop.length > 0);
  $("apercu-trop-long").textContent = trop
    .map(([nom, n, max]) => `${nom} : ${n} caractères, Discord coupe à ${max}.`).join(" ");
}

// Ce que contient chaque partie repliée, sans l'ouvrir.
function direPlis() {
  const dire = (id, texte) => { $(id).querySelector(".bp-pli-etat").textContent = texte; };
  const n = (nb, mot) => `${nb} ${mot}${nb > 1 ? "s" : ""}`;
  const champs = champsDe().length;
  dire("pli-images", [$("f-icon").value.trim() ? "petite image" : "", $("f-footer").value.trim(), $("f-ts").checked ? "date" : ""]
    .filter(Boolean).join(" · ") || "Rien");
  dire("pli-page", [champs ? n(champs, "champ") : "", estClassique() ? "classique" : "enrichie"].filter(Boolean).join(" · "));
  dire("pli-groupe", $("f-list-group").value.trim() || "Sans groupe");
}

// ============================================================
// Valeurs Home Assistant ({state:…}, {attr:…}, {unit:…}, Jinja).
// ============================================================
const statusEl = $("resolve-status");
let resolus = "";        // textes déjà résolus (inutile de redemander si rien n'a changé)
let resolution = 0;      // numéro de la dernière demande (une réponse en retard est ignorée)

async function refreshResolved(force) {
  const extras = (blocs || []).flatMap(b => [...(b.type === "text" ? [...(b.champ ? [] : [b.text]), b.image] : b.type === "images" ? adresses(b) : []),
    ...(b.plie ? [b.titre, b.precision] : [])])
    .concat(blocs ? buttons.filter(b => b.menu).map(b => b.description) : [])
    .filter(t => hasHaPlaceholder(t));
  const textes = {
    title: $("f-title").value, message: $("f-message").value, footer: $("f-footer").value,
    icon_url: $("f-icon").value, image_url: "",
    fields: champsDe().map(fl => ({ name: fl.name || "", value_template: fl.value_template || "" })),
    extras,
  };
  const { fields: champs, extras: _, ...simples } = textes;
  if (!extras.length && !hasHaPlaceholder(...Object.values(simples), ...champs.flatMap(f => [f.name, f.value_template]))) {
    resolus = ""; resolution++; statusEl.textContent = ""; montrer("btn-refresh-preview", false); updatePreview(); return;
  }
  montrer("btn-refresh-preview", true);
  const demande = JSON.stringify(textes);
  if (demande === resolus && force !== true) return;
  const n = ++resolution;
  setResolveStatus(statusEl, "loading");
  try {
    const r = await API.post("/notifications/resolve-preview", textes);
    if (n !== resolution) return;
    resolus = demande;
    Object.keys(simples).forEach(k => retenirValeurs(simples[k], r[k]));
    champs.forEach((f, i) => {
      const c = (r.fields || [])[i] || {};
      retenirValeurs(f.name, c.name);
      retenirValeurs(f.value_template, c.value_template);
    });
    extras.forEach((t, i) => retenirValeurs(t, (r.extras || [])[i]));
    // ha_ok=false : les valeurs affichées sont des replis, pas du direct.
    setResolveStatus(statusEl, r.ha_ok === false ? "err" : "ok");
  } catch (e) {
    if (n !== resolution) return;
    setResolveStatus(statusEl, "err");
  }
  updatePreview();
}
const scheduleResolve = debounce(refreshResolved, 700);

// ============================================================
// Boutons et champs
// ============================================================
const btnBuilder = createHaButtonsBuilder(builder, () => buttons, () => { if (blocs) dessinerBlocs(); updatePreview(); }, {
  actif: () => true,
  activer() { /* un menu fait partir le message en enrichi, tout seul */ },
});
$("btn-add").addEventListener("click", () => {
  btnBuilder.add();
  const rangee = builder.lastElementChild;
  rangee.scrollIntoView({ behavior: "smooth", block: "nearest" });
  rangee.querySelector('[data-bk="label"]').select();
});

// ============================================================
// Mise en page : la suite des blocs, toujours (jamais null une fois le formulaire prêt)
//   {type, text, champ, nom, inline (champ : nom + valeur dans text), droite: ""|"image"|"bouton", image, bouton, urls (une par ligne), line, large,
//    plie, titre, precision, ouvert}
//   `bouton` est l'objet de `buttons`, pas son numéro : il suit s'il est déplacé.
//   `plie` : replié sous `titre` ; deux blocs de suite au même titre partagent le pli.
// ============================================================
let blocs = null;
const MENU_MAX = 8;         // limite de Discord
const NOMS_BLOCS = {
  main: "Titre et message", fields: "Champs", buttons: "Boutons",
  text: "Texte", images: "Images", separator: "Séparateur",
};
const TRAITS = { trait: "Trait", "grand-trait": "Trait, plus d'espace", espace: "Espace", "grand-espace": "Grand espace" };
const adresses = (b) => b.urls.split("\n").map(u => u.trim()).filter(Boolean).slice(0, 10);

const unBloc = (type, plus = {}) =>
  ({ type, text: "", champ: false, nom: "", inline: true, memeLigne: false, droite: "", image: "", bouton: null, urls: "", line: true, large: false,
    plie: false, titre: "", precision: "", ouvert: false, ...plus });
const titreDuPli = (b) => (b.plie ? b.titre.trim() || "Détail" : null);

// Classique : son ordre fixe (titre, champs, grande image, boutons). Enrichi : ses blocs,
// le bloc « Champs » d'avant devenant un bloc par champ.
function lireBlocs(n) {
  const champs = (n.fields || []).map(f => unBloc("text",
    { champ: true, nom: f.name || "", text: f.value_template || "", inline: f.inline !== false }));
  const image = (n.image_url || "").trim() ? [unBloc("images", { urls: n.image_url.trim() })] : [];
  if (!n.blocks || !n.blocks.length) return [unBloc("main"), ...champs, ...image, unBloc("buttons")];
  const pli = (b) => ({ plie: !!b.fold, titre: b.fold || "", precision: b.fold_hint || "", ouvert: !!b.fold_open });
  const lus = n.blocks.flatMap(b => {
    if (b.type === "fields") return champs.map(c => ({ ...c, ...pli(b) }));
    const bouton = b.button != null ? (n.buttons || [])[b.button] || null : null;
    return [unBloc(b.type, {
      text: b.text || "", champ: !!b.name, nom: b.name || "", memeLigne: !!b.same_line, inline: !!b.inline, image: b.image || "", bouton, urls: (b.urls || []).join("\n"),
      droite: b.image ? "image" : bouton ? "bouton" : "", line: b.line !== false, large: !!b.large, ...pli(b),
    })];
  });
  // Le titre et les boutons ont toujours leur place, même vides : on peut la choisir d'avance.
  if (!lus.some(b => b.type === "main")) lus.unshift(unBloc("main"));
  if (!lus.some(b => b.type === "buttons")) lus.push(unBloc("buttons"));
  const fin = lus.findIndex(b => b.type === "buttons");
  if (!n.blocks.some(b => b.type === "fields")) lus.splice(fin, 0, ...champs);
  if (!lus.some(b => b.type === "images")) lus.splice(lus.findIndex(b => b.type === "buttons"), 0, ...image);
  return lus;
}

// Le format classique de Discord (avec ses colonnes) ne sait faire que : titre, champs,
// une grande image, boutons, dans cet ordre, sans rien de replié, à côté ni de menu.
// Des textes entre les champs y passent aussi, en champs pleine largeur
// (comme en_classique() de app/bot/mise_en_page.py). Un séparateur, non.
function suiteDesBlocs() {
  return (blocs || []).map(b => {
    if (b.type === "text") return b.droite || b.text.length > 1024 ? "x" : b.champ ? "c" : "t";
    if (b.type === "images") return adresses(b).length === 1 ? "i" : "x";
    return { main: "m", buttons: "b" }[b.type] || "x";
  }).join("");
}
function estClassique() {
  if (!blocs || buttons.some(b => b.menu) || blocs.some(b => b.plie)) return false;
  if (blocs.filter(b => b.type === "text").length > 25) return false;
  return /^m[ct]*i?b$/.test(suiteDesBlocs());
}
// Pourquoi le message part en enrichi (pas de colonnes), en mots simples.
function raisonEnrichi() {
  if (buttons.some(b => b.menu)) return "le menu •••";
  if (blocs.some(b => b.plie)) return "un bloc replié";
  if (blocs.some(b => b.type === "separator")) return "un séparateur";
  if (blocs.some(b => b.type === "text" && b.droite)) return "un bouton ou une image à droite";
  if (blocs.some(b => b.type === "images" && adresses(b).length !== 1)) return "plusieurs images";
  if (blocs.some(b => b.type === "text" && b.text.length > 1024)) return "un texte trop long";
  return "l'ordre des blocs (titre en haut, image et boutons en bas)";
}
const grandeImage = () => { const b = (blocs || []).find(x => x.type === "images"); return b ? adresses(b)[0] : null; };

// Ce qui part au serveur : champs + grande image en classique, blocs en enrichi.
function miseEnPageAEnvoyer() {
  // Que des champs : enregistrée comme avant (classique sans blocs). Avec des textes ou
  // des traits : les blocs sont gardés, et BotPanel l'envoie quand même en classique.
  if (estClassique() && /^mc*i?b$/.test(suiteDesBlocs())) {
    return {
      blocks: null, image_url: grandeImage(),
      fields: blocs.filter(b => b.champ).map((b, i) => ({
        position: i, name: b.nom.trim(), value_template: b.text, inline: b.inline !== false })),
    };
  }
  return { blocks: ecrireBlocs(), fields: [], image_url: null };
}

function ecrireBlocs() {
  const gardes = buttons.filter(isButtonComplete);     // comme cleanHaButtons
  return blocs.map(b => {
    const bouton = b.type === "text" && b.droite === "bouton" ? gardes.indexOf(b.bouton) : -1;
    return {
      type: b.type, line: b.line, large: b.large,
      text: b.type === "text" ? b.text : "",
      name: b.type === "text" && b.champ ? b.nom.trim() || "Champ" : "",
      same_line: b.type === "text" && b.champ && b.memeLigne,
      inline: b.type === "text" && b.champ && b.inline !== false,
      image: b.type === "text" && b.droite === "image" ? b.image.trim() || null : null,
      button: bouton >= 0 ? bouton : null,
      urls: b.type === "images" ? adresses(b) : [],
      fold: titreDuPli(b), fold_hint: b.plie ? b.precision.trim() || null : null, fold_open: b.plie && b.ouvert,
    };
  });
}

function corpsDuBloc(b) {
  if (b.type === "text") {
    const choix = [["", "Rien à droite"], ["image", "Petite image à droite"],
      ...buttons.map((x, i) => [`b${i}`, `Bouton « ${x.label || "sans texte"} » à droite`]).filter((_, i) => !buttons[i].menu)];
    const actuel = b.droite === "bouton" ? `b${buttons.indexOf(b.bouton)}` : b.droite;
    const saisie = b.champ
      ? `<div class="bp-cote"><input class="form-input" data-k="nom" value="${esc(b.nom)}" maxlength="256" placeholder="Nom : Température" aria-label="Nom du champ">
          <textarea class="form-textarea bp-bloc-texte bp-champ-val" data-k="text" rows="1" maxlength="1024" placeholder="Valeur : {state:sensor.salon}°C" aria-label="Valeur du champ">${esc(b.text)}</textarea></div>`
      : `<textarea class="form-textarea bp-bloc-texte" data-k="text" maxlength="4000" placeholder="Texte (Markdown accepté)" aria-label="Texte">${esc(b.text)}</textarea>`;
    const reglages = b.champ
      ? `<label class="form-checkbox" data-pour="classique"><input type="checkbox" data-inline ${b.inline !== false ? "checked" : ""}> Côte à côte</label>`
        + `<label class="form-checkbox" data-pour="enrichi"><input type="checkbox" data-meme-ligne ${b.memeLigne ? "checked" : ""}> Valeur à côté du nom</label>`
      : "";
    return `${saisie}
      <div class="bp-cote bp-dessous">
        <button type="button" class="md-btn" data-entite>+ entité</button>${reglages}
        <select class="form-select" data-droite aria-label="À droite du texte">${choix.map(([v, t]) =>
          `<option value="${v}" ${v === actuel ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>
      </div>
      ${b.droite === "image" ? `<input class="form-input bp-dessous" data-k="image" value="${esc(b.image)}" placeholder="https://…" inputmode="url" aria-label="Adresse de la petite image">` : ""}`;
  }
  if (b.type === "images") {
    return `<textarea class="form-textarea bp-bloc-texte" data-k="urls" placeholder="https://…/affiche.jpg" aria-label="Adresses des images" spellcheck="false">${esc(b.urls)}</textarea>
      <div class="form-hint">Une adresse par ligne, 10 au plus.</div>`;
  }
  if (b.type === "separator") {
    const actuel = `${b.large ? "grand-" : ""}${b.line ? "trait" : "espace"}`;
    return `<select class="form-select" data-trait aria-label="Séparateur">${Object.entries(TRAITS).map(([v, t]) =>
      `<option value="${v}" ${v === actuel ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  }
  return "";
}

// « Replié » : à toucher pour voir. Le titre et la petite ligne sont ceux du premier bloc du pli.
function pliDuBloc(b) {
  if (b.type === "main" || (b.type === "separator" && !b.plie)) return "";
  return `<div class="bp-cote bp-dessous">
      <label class="form-checkbox"><input type="checkbox" data-plier ${b.plie ? "checked" : ""}> Replié sous un titre</label>
      <label class="form-checkbox" data-du-premier><input type="checkbox" data-ouvert ${b.ouvert ? "checked" : ""}> Ouvert à l'arrivée</label>
    </div>
    <div class="bp-cote bp-dessous" data-du-pli>
      <input class="form-input" data-k="titre" value="${esc(b.titre)}" maxlength="100" placeholder="Titre : Détail" aria-label="Titre du détail">
      <input class="form-input" data-du-premier data-k="precision" value="${esc(b.precision)}" maxlength="100" placeholder="Petite ligne dessous (facultatif)" aria-label="Petite ligne sous le titre">
    </div>
    <div class="form-hint" data-de-suite>Dans le même détail que le bloc du dessus.</div>`;
}
// Montre les réglages utiles de chaque pli, sans redessiner (le curseur reste où il est).
function accorderPlis() {
  blocs.forEach((b, i) => {
    const suite = b.plie && i > 0 && titreDuPli(blocs[i - 1]) === titreDuPli(b);
    const cacher = (quoi, oui) => $("blocs").querySelectorAll(`[data-i="${i}"] [${quoi}]`).forEach(e => { e.hidden = oui; });
    cacher("data-du-pli", !b.plie);
    cacher("data-du-premier", !b.plie || suite);
    cacher("data-de-suite", !suite);
  });
}

// Seul le réglage de champ utile au format choisi est montré.
function montrerReglages(classique = estClassique()) {
  $("blocs").querySelectorAll("[data-pour]").forEach(l => { l.hidden = (l.dataset.pour === "classique") !== classique; });
}

const rangerBlocs = rangerLignes($("blocs"), "", () => { accorderPlis(); montrerReglages(); });
function dessinerBlocs() {
  if (!blocs) return;
  // Un bouton retiré plus haut, ou passé dans le menu, n'est plus à côté de son texte.
  blocs.forEach(b => {
    if (b.droite === "bouton" && (!buttons.includes(b.bouton) || b.bouton.menu)) { b.droite = ""; b.bouton = null; }
  });
  const vide = {
    buttons: !$("f-del-btn").checked && !$("f-snz-btn").checked && buttons.every(x => !x.menu && blocs.some(b => b.bouton === x)),
  };
  rangerBlocs(blocs, (b, i) => `
    <div class="ha-btn-row" data-i="${i}">
      <div class="bp-bloc-tete">
        <span class="bp-bloc-nom">${b.champ ? "Champ" : NOMS_BLOCS[b.type]}${vide[b.type] ? '<span class="form-hint">rien à afficher</span>' : ""}</span>
        <button type="button" class="md-btn" data-haut ${i === 0 ? "disabled" : ""} title="Monter" aria-label="Monter">↑</button>
        <button type="button" class="md-btn" data-bas ${i === blocs.length - 1 ? "disabled" : ""} title="Descendre" aria-label="Descendre">↓</button>
        ${["text", "images", "separator"].includes(b.type) ? '<button type="button" class="btn btn-danger btn-small" data-retirer>Retirer</button>' : ""}
      </div>${corpsDuBloc(b)}${pliDuBloc(b)}
    </div>`);
}
function blocsChanges() {
  dessinerBlocs();
  updatePreview();
  scheduleResolve();
}

$("blocs").addEventListener("input", (e) => {
  const b = blocs[+e.target.closest("[data-i]").dataset.i];
  if (!e.target.dataset.k) return;
  b[e.target.dataset.k] = e.target.value;
  if (e.target.dataset.k === "titre") accorderPlis();
  updatePreview();
});
$("blocs").addEventListener("change", (e) => {
  const b = blocs[+e.target.closest("[data-i]").dataset.i];
  if (e.target.matches("[data-plier]")) {
    b.plie = e.target.checked;
    accorderPlis();
    updatePreview();
  } else if (e.target.matches("[data-inline]")) {
    b.inline = e.target.checked;
    updatePreview();
  } else if (e.target.matches("[data-meme-ligne]")) {
    b.memeLigne = e.target.checked;
    updatePreview();
  } else if (e.target.matches("[data-ouvert]")) {
    b.ouvert = e.target.checked;
    updatePreview();
  } else if (e.target.matches("[data-trait]")) {
    b.line = e.target.value.endsWith("trait");
    b.large = e.target.value.startsWith("grand");
    updatePreview();
  } else if (e.target.matches("[data-droite]")) {
    const v = e.target.value;
    b.droite = v.startsWith("b") ? "bouton" : v;
    b.bouton = v.startsWith("b") ? buttons[+v.slice(1)] : null;
    // Un bouton n'est qu'à une place.
    if (b.bouton) blocs.forEach(x => { if (x !== b && x.bouton === b.bouton) { x.droite = ""; x.bouton = null; } });
    blocsChanges();
  }
});
// Ranger en restant appuyé sur la tête d'un bloc puis en glissant (doigt ou souris).
// Le bloc tenu suit le doigt, les autres glissent pour lui faire de la place.
// ↑ ↓ restent là pour le clavier.
(() => {
  const zone = $("blocs");
  let attente = null, glisse = null;
  const annuler = () => { clearTimeout(attente); attente = null; };
  // Place du bloc tenu sans son décalage, et décalage qui le met sous le doigt.
  const suivre = (y) => {
    const l = glisse.ligne;
    const haut = l.getBoundingClientRect().top - glisse.dy;
    glisse.dy = y - glisse.prise - haut;
    l.style.transform = `translateY(${glisse.dy}px) scale(1.02)`;
    return haut;
  };
  zone.addEventListener("contextmenu", (e) => { if (e.target.closest(".bp-bloc-tete")) e.preventDefault(); });
  zone.addEventListener("pointerdown", (e) => {
    const tete = e.target.closest(".bp-bloc-tete");
    if (!tete || e.target.closest("button, input, select, textarea") || e.button > 0) return;
    const ligne = tete.closest("[data-i]");
    const x0 = e.clientX, y0 = e.clientY;
    annuler();
    attente = setTimeout(() => {
      attente = null;
      glisse = { ligne, id: e.pointerId, prise: y0 - ligne.getBoundingClientRect().top, dy: 0 };
      ligne.classList.add("bp-glisse");
      zone.classList.add("bp-on-glisse");
      suivre(y0);
      try { tete.setPointerCapture(e.pointerId); } catch (_) { /* rien */ }
      if (navigator.vibrate) navigator.vibrate(15);
    }, e.pointerType === "mouse" ? 180 : 350);
    const bouge = (ev) => { if (attente && Math.hypot(ev.clientX - x0, ev.clientY - y0) > 8) annuler(); };
    tete.addEventListener("pointermove", bouge);
    tete.addEventListener("pointerup", () => { annuler(); tete.removeEventListener("pointermove", bouge); }, { once: true });
  });
  // Le bloc va à la place du doigt ; les autres glissent pour lui laisser la place.
  const placer = (y) => {
    const l = glisse.ligne;
    const haut = suivre(y);
    // Places sans animation (offsetTop) : les blocs qui glissent ne font pas osciller le choix.
    const autres = [...zone.children].filter(x => x !== l);
    const avant = autres.find(x => y < haut + x.offsetTop - l.offsetTop + x.offsetHeight / 2);
    if (avant !== l.nextElementSibling || (!avant && zone.lastElementChild !== l)) {
      const deplacer = () => zone.insertBefore(l, avant || null);
      if (window.Anim) Anim.ranger({ children: autres }, deplacer); else deplacer();   // pas le bloc tenu
      suivre(y);
    }
  };
  // Près du haut ou du bas de l'écran, la page défile toute seule (la liste peut être longue).
  const defiler = () => {
    if (!glisse) return;
    const y = glisse.y, bas = innerHeight - 120;
    const v = y < 80 ? (y - 80) / 4 : y > bas ? (y - bas) / 4 : 0;
    if (v) { scrollBy(0, Math.max(-18, Math.min(18, v))); placer(y); }
    glisse.defile = requestAnimationFrame(defiler);
  };
  // Écouté sur la page : en changeant de place, le bloc tenu perd la capture du pointeur.
  document.addEventListener("pointermove", (e) => {
    if (!glisse || e.pointerId !== glisse.id) return;
    e.preventDefault();
    glisse.y = e.clientY;
    placer(e.clientY);
    if (!glisse.defile) glisse.defile = requestAnimationFrame(defiler);
  });
  const finir = (e) => {
    annuler();
    if (!glisse || e.pointerId !== glisse.id) return;
    const ordre = [...zone.children].map(l => blocs[+l.dataset.i]);
    const l = glisse.ligne;
    cancelAnimationFrame(glisse.defile);
    zone.classList.remove("bp-on-glisse");
    glisse = null;
    if (ordre.some((b, i) => b !== blocs[i])) { blocs = ordre; markDirty(); }
    // Le bloc garde sa place sous le doigt pendant que la liste est redessinée :
    // il s'y pose en glissant (Anim.ranger).
    l.style.transform = l.style.transform.replace(/ scale\([^)]*\)/, "");
    blocsChanges();
  };
  document.addEventListener("pointerup", finir);
  document.addEventListener("pointercancel", finir);
  // Sur téléphone, la page ne défile pas pendant qu'on glisse un bloc.
  document.addEventListener("touchmove", (e) => { if (glisse) e.preventDefault(); }, { passive: false });
})();

$("blocs").addEventListener("click", (e) => {
  const bouton = e.target.closest("button");
  if (!bouton) return;
  const i = +bouton.closest("[data-i]").dataset.i;
  if ("entite" in bouton.dataset) { pickEntityInto(bouton.closest("[data-i]").querySelector("textarea")); return; }
  const [b] = blocs.splice(i, 1);
  if ("haut" in bouton.dataset) blocs.splice(i - 1, 0, b);
  else if ("bas" in bouton.dataset) blocs.splice(i + 1, 0, b);
  markDirty();
  blocsChanges();
});
document.querySelectorAll("[data-bloc]").forEach(btn => btn.addEventListener("click", () => {
  // Avant les boutons : c'est presque toujours là qu'on veut un texte ou une image.
  const fin = blocs.findIndex(b => b.type === "buttons");
  blocs.splice(fin < 0 ? blocs.length : fin, 0, unBloc(btn.dataset.bloc, "replie" in btn.dataset ? { plie: true, titre: "Détail" } : "champ" in btn.dataset ? { champ: true } : {}));
  markDirty();
  blocsChanges();
  const ligne = $("blocs").querySelector(`[data-i="${fin < 0 ? blocs.length - 1 : fin}"]`);
  ligne.scrollIntoView({ behavior: "smooth", block: "nearest" });
  const champ = ligne.querySelector("input[data-k], textarea");
  if (champ) champ.focus({ preventScroll: true });
}));

// ============================================================
// Snooze : une durée fixe, ou des choix proposés au clic (minutes ou heures)
// ============================================================
const SNOOZE_PROPOSES = ["15", "30", "60", "120", "240", "20:00", "09:00"];
const SNOOZE_DEPART = ["15", "60", "20:00", "09:00"];
let snoozeChoix = new Set();
const minutesDe = (c) => (c.includes(":") ? 1e6 + +c.replace(":", "") : +c);     // les durées, puis les heures
const choixTries = (choix) => [...choix].sort((a, b) => minutesDe(a) - minutesDe(b));
function nomDuChoix(c) {
  if (c.includes(":")) return `à ${c.replace(/^0/, "")}`;
  const h = Math.floor(c / 60), m = c % 60;
  return h ? `${h} h${m ? ` ${String(m).padStart(2, "0")}` : ""}` : `${m} min`;
}
function dessinerSnooze() {
  $("snooze-choix").innerHTML = choixTries(new Set([...SNOOZE_PROPOSES, ...snoozeChoix])).map(c =>
    `<button type="button" class="ent-chip${snoozeChoix.has(c) ? " active" : ""}" data-choix="${c}" aria-pressed="${snoozeChoix.has(c)}">${nomDuChoix(c)}</button>`)
    .join("") + '<button type="button" class="ent-chip" data-autre>+ Autre</button>';
}
function mettreSnooze(choix) {
  $("f-snz-choix").checked = choix.length > 0;
  snoozeChoix = new Set(choix.length ? choix : SNOOZE_DEPART);
  dessinerSnooze();
}
// Un nombre seul est une durée (90) ; avec « : » ou « h », c'est une heure (18:30, 9h).
function lireChoixSnooze(texte) {
  const t = texte.trim().toLowerCase().replace(/\s+/g, "").replace(/min$/, "");
  const heure = t.match(/^([01]?\d|2[0-3])[h:]([0-5]\d)?$/);
  if (heure) return `${heure[1].padStart(2, "0")}:${heure[2] || "00"}`;
  return /^\d{1,5}$/.test(t) && +t > 0 ? String(+t) : null;
}
$("snooze-choix").addEventListener("click", async (e) => {
  const bouton = e.target.closest("button");
  if (!bouton) return;
  let c = bouton.dataset.choix;
  if (!c) {
    const dit = await Encre.demander("Un autre choix", { label: "Minutes, ou heure", placeholder: "45 ou 18:30", ok: "Ajouter" });
    if (!dit) return;
    c = lireChoixSnooze(dit);
    if (!c) { toast("Écris un nombre de minutes (45) ou une heure (18:30).", "error"); return; }
    snoozeChoix.add(c);
  } else if (!snoozeChoix.delete(c)) snoozeChoix.add(c);
  markDirty();
  dessinerSnooze();
});

// ============================================================
// Où : un seul menu pour les favoris, les salons et les forums
// ============================================================
const COLLER_ID = "__id__";
const champSalon = $("f-channel-id");
let favoris = [], salons = [], forums = [];
let mode = "none";          // none : dans le salon · thread : dans un fil · forum : dans un post

function dessinerOu() {
  const opt = (v, t) => `<option value="${esc(v)}">${esc(t)}</option>`;
  const salon = (c) => opt(c.id, `#${c.name}${c.category ? ` (${c.category})` : ""}`);
  const groupe = (titre, options) => (options.length ? `<optgroup label="${titre}">${options.join("")}</optgroup>` : "");
  $("ou").innerHTML = opt("", "Choisis un salon…")
    + groupe("Favoris", favoris.map(f => opt(f.channel_id, `★ ${f.name}`)))
    + groupe("Salons", salons.map(salon)) + groupe("Forums", forums.map(salon))
    + groupe("Autre", [opt(NOUVEAU_SALON, "+ Nouveau salon ou forum…"), opt(COLLER_ID, "Coller l'ID d'un salon ou d'un fil…")]);
  montrerOu();
}

let listesLues = false;
function montrerOu(coller = false) {
  const id = champSalon.value.trim();
  const menu = $("ou");
  let connu = id && [...menu.options].some(o => o.value === id);
  // Listes pas encore arrivées de Discord : on montre l'ID, sans croire à un salon inconnu.
  if (id && !connu && !listesLues) { menu.add(new Option(`Salon ${id}`, id), 1); connu = true; }
  menu.value = connu ? id : id || coller ? COLLER_ID : "";
  champSalon.hidden = menu.value !== COLLER_ID;
  montrer("post-ligne", mode === "forum");
  montrer("fil-ligne", mode !== "forum" && !!id);
  $("f-fil").checked = mode === "thread";
  montrer("f-group-thread", mode === "thread");
}

function choisirSalon(id) {
  champSalon.value = id;
  if (forums.some(f => f.id === id)) { mode = "forum"; loadForumPosts(id, champPost.value.trim()); }
  else mode = $("f-fil").checked ? "thread" : "none";
  montrerOu();
}

$("ou").addEventListener("change", async () => {
  const v = $("ou").value;
  if (v === NOUVEAU_SALON) {
    const courant = champSalon.value.trim();
    montrerOu();
    const salon = await ouvrirNouveauSalon({ genres: ["text", "announcement", "forum"], pres: courant });
    if (!salon) return;
    (salon.kind === "forum" ? forums : salons).push({ id: salon.id, name: salon.name, category: salon.category });
    dessinerOu();
    choisirSalon(salon.id);
    markDirty();
  } else if (v === COLLER_ID) {
    champSalon.value = "";
    mode = "none";
    montrerOu(true);
    champSalon.focus();
  } else choisirSalon(v);
});
champSalon.addEventListener("change", () => choisirSalon(champSalon.value.trim()));
$("f-fil").addEventListener("change", (e) => {
  mode = e.target.checked ? "thread" : "none";
  montrerOu();
  if (e.target.checked) $("f-group-thread").focus();
});

function chargerSalons() {
  const lire = (chemin, poser) => API.voir(chemin, (d) => { poser(d); dessinerOu(); });
  dessinerOu();
  return Promise.allSettled([
    lire("/settings/channels", (d) => { favoris = d; }),
    lire("/discord/channels", (d) => { salons = d; }),
    lire("/discord/forum-channels", (d) => { forums = d; }),
  ]).then(() => { listesLues = true; montrerOu(!champSalon.hidden); });
}

// Le post se cherche et s'écrit dans le même champ : un nom connu (même rangé par
// Discord) est repris, un autre crée un post au premier envoi, vide = le titre.
const champPost = $("f-post");
let postsConnus = Promise.resolve([]);   // posts du forum choisi ; null si la lecture a échoué
let demandePosts = 0;

attacherSuggestions(champPost, async () => (await postsConnus) || [], {
  texte: p => p.name, valeur: p => p.name, tout: true,
  note: p => [p.message_count ? `${p.message_count} message${p.message_count > 1 ? "s" : ""}` : "",
    p.archived ? "rangé" : ""].filter(Boolean).join(", "),
});

function loadForumPosts(channelId, nom) {
  champPost.value = nom || "";
  demandePosts++;
  postsConnus = channelId
    ? API.get(`/discord/forum-posts?channel_id=${encodeURIComponent(channelId)}`).catch(() => null)
    : Promise.resolve([]);
  return direPost();
}

function nomDuPost() {
  const titre = $("f-title").value.trim();
  return champPost.value.trim() || (titre && !titre.includes("{") ? titre : champSlug.value).slice(0, 100);
}

async function direPost() {
  const etat = $("post-etat");
  const n = demandePosts;
  const posts = await postsConnus;
  if (n !== demandePosts) return;             // un autre forum a été choisi entre-temps
  const nom = nomDuPost();
  const p = (posts || []).find(x => x.name === nom);
  etat.textContent = !nom ? "Vide : le post prendra le titre."
    : !posts ? "Posts illisibles pour l'instant : ce nom sera repris ou créé à l'envoi."
    : p && p.archived ? "Post rangé par Discord : le prochain envoi le rouvre."
    : p ? `Post existant${champPost.value.trim() ? "" : ` : « ${nom} »`}.`
    : champPost.value.trim() ? "Nouveau post, créé au premier envoi." : `Vide : le post s'appellera « ${nom} ».`;
}
champPost.addEventListener("input", direPost);
champPost.addEventListener("change", direPost);

// Nom du fil ou du post Discord, selon le mode (group_name).
function getGroupName() {
  if (mode === "thread") return $("f-group-thread").value.trim() || null;
  return mode === "forum" ? nomDuPost() || null : null;
}

// ============================================================
// Identifiant (slug) : tiré du titre tant qu'on ne l'a pas choisi
// ============================================================
const champSlug = $("f-slug");
let slugAuto = !NOTIF_ID;
let slugsPris = new Set();

function slugDepuis(titre) {
  const base = norm(titre.replace(/\{[^}]*\}/g, " ")).replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60)
    .replace(/_+$/, "") || "notification";
  let slug = base;
  for (let n = 2; slugsPris.has(slug); n++) slug = `${base}_${n}`;
  return slug;
}
function direSlug() {
  if (slugAuto) champSlug.value = $("f-title").value.trim() ? slugDepuis($("f-title").value) : "";
  $("slug-vu").textContent = champSlug.value || "tiré du titre";
  if (proxmoxMode) buildProxmoxHelp();
}
$("f-title").addEventListener("input", () => { direSlug(); if (mode === "forum" && !champPost.value.trim()) direPost(); });
$("slug-changer").addEventListener("click", () => { champSlug.hidden = false; champSlug.focus(); });
champSlug.addEventListener("input", () => { slugAuto = false; direSlug(); });

// ============================================================
// Importance et mention
// ============================================================
const IMPORTANCES = {
  discret: "Le message arrive sans sonner.",
  normal: "Ça sonne selon les réglages Discord du salon.",
  important: "La personne est mentionnée : ça sonne même si le salon est en sourdine.",
};
function direMention() {
  const type = $("f-mention-type");
  // Important sans choix : BotPanel mentionne le propriétaire du serveur.
  type.querySelector('[value="none"]').textContent = importance.lire() === "important" ? "Moi (propriétaire du serveur)" : "Personne";
  montrer("mention-ligne", importance.lire() === "important" || type.value !== "none");
}
const importance = segments($("importance"), (v) => {
  $("importance-dit").textContent = IMPORTANCES[v];
  direMention();
});
importance.mettre("normal");

$("f-mention-type").addEventListener("change", function() {
  montrer("f-mention-id", ["role", "user"].includes(this.value));
});

function getMentionValue() {
  const type = $("f-mention-type").value;
  const id = $("f-mention-id").value.trim();
  if (type === "none")     return null;
  if (type === "everyone") return "@everyone";
  if (type === "here")     return "@here";
  if (type === "role")     return id ? `<@&${id}>` : null;
  if (type === "user")     return id ? `<@${id}>` : null;
  return null;
}

function restoreMention(mention) {
  const typeEl = $("f-mention-type");
  const idEl   = $("f-mention-id");
  idEl.hidden = true;
  if (!mention) { typeEl.value = "none"; return; }
  if (mention === "@everyone") { typeEl.value = "everyone"; return; }
  if (mention === "@here")     { typeEl.value = "here";     return; }
  if (mention.startsWith("<@&")) {
    typeEl.value = "role";
    idEl.value = mention.replace(/^<@&/, "").replace(/>$/, "");
    idEl.hidden = false;
    return;
  }
  if (mention.startsWith("<@")) {
    typeEl.value = "user";
    idEl.value = mention.replace(/^<@/, "").replace(/>$/, "");
    idEl.hidden = false;
    return;
  }
  typeEl.value = "none";
}

// ============================================================
// Remplir et lire le formulaire
// ============================================================
async function fillForm(n) {
  for (const [key, val] of Object.entries(n)) {
    const el = form.elements[key];
    if (!el || el.type === "file") continue;
    if (el.type === "checkbox") el.checked = !!val;
    else if (key === "color") el.value = "#" + (val & 0xFFFFFF).toString(16).padStart(6, "0");
    else el.value = val ?? "";
  }
  buttons = n.buttons || [];
  blocs = lireBlocs(n);
  mettreSnooze(n.snooze_choices || []);
  btnBuilder.render();
  dessinerBlocs();
  $("f-color").dispatchEvent(new Event("change"));  // aperçu et pastille active
  restoreMention(n.mention || null);
  importance.mettre(n.importance || "normal");

  $("f-list-group").value = groupeDe(n).slice(0, 64);

  mode = n.thread_mode || "none";
  $("f-group-thread").value = mode === "thread" ? n.group_name || "" : "";
  loadForumPosts(mode === "forum" ? n.channel_id : "", mode === "forum" ? n.group_name : "");
  montrerOu();
  direSlug();
  refreshResolved();
}

function buildPayload() {
  const fd = new FormData(form);
  return {
    slug: champSlug.value.trim(),
    channel_id: champSalon.value.trim(),
    title: fd.get("title"),
    message: fd.get("message"),
    color: parseInt(fd.get("color").replace("#", ""), 16),
    icon_url: fd.get("icon_url") || null,
    footer: fd.get("footer") || null,
    show_timestamp: $("f-ts").checked,
    delete_button: $("f-del-btn").checked,
    snooze_button: $("f-snz-btn").checked,
    snooze_minutes: parseInt(fd.get("snooze_minutes") || "15", 10),
    snooze_choices: $("f-snz-choix").checked ? choixTries(snoozeChoix) : [],
    thread_mode: mode,
    group_name: getGroupName(),
    list_group: $("f-list-group").value.trim() || null,
    mention: getMentionValue(),
    importance: importance.lire(),
    buttons: cleanHaButtons(buttons, true).map((b, i) => ({ ...b, position: i })),
    ...miseEnPageAEnvoyer(),
  };
}

// Ce que le formulaire HTML ne sait pas vérifier. Affiche le souci, montre l'endroit, renvoie false.
function pretAEnvoyer() {
  const refuser = (texte, el) => {
    toast(texte, "error");
    const pli = el.closest("details");
    if (pli) pli.open = true;
    el.hidden = false;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.focus({ preventScroll: true });
    return false;
  };
  if (!champSalon.value.trim()) return refuser("Choisis un salon.", $("ou"));
  if (mode === "thread" && !getGroupName()) return refuser("Donne un nom au fil.", $("f-group-thread"));
  if (!/^[a-z0-9_]+$/.test(champSlug.value.trim()))
    return refuser("L'identifiant n'accepte que des minuscules, des chiffres et _.", champSlug);
  if (["role", "user"].includes($("f-mention-type").value) && !/^\d{5,32}$/.test($("f-mention-id").value.trim()))
    return refuser("Colle l'ID à mentionner, ou choisis la première ligne de « Qui est mentionné ».", $("f-mention-id"));
  for (const [i, b] of (blocs || []).entries()) {
    const vide = b.type === "text" ? !b.champ && !b.text.trim() : b.type === "images" && !adresses(b).length;
    if (vide) return refuser(`Mise en page : ${b.type === "text" ? "un texte" : "un bloc d'images"} est vide. Remplis-le ou retire-le.`,
      $("blocs").querySelector(`[data-i="${i}"] textarea`));
  }
  if ($("f-snz-btn").checked && $("f-snz-choix").checked && (snoozeChoix.size < 2 || snoozeChoix.size > 10))
    return refuser("Snooze : garde entre 2 et 10 choix.", $("f-snz-choix"));
  if (buttons.filter(b => b.menu).length > MENU_MAX)
    return refuser(`Le menu ••• accepte ${MENU_MAX} actions au plus.`, builder.querySelector("[data-bmenu]"));
  return boutonsPrets(buttons, builder);
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (!pretAEnvoyer()) return;
  occupe($("btn-save"), async () => {
    const payload = buildPayload();
    const n = NOTIF_ID
      ? await API.put(`/notifications/${NOTIF_ID}`, payload)
      : await API.post("/notifications", payload);
    markSaved();
    allerAvec(NOTIF_ID ? "Notification enregistrée." : `Notification créée. Identifiant : ${n.slug}`,
      `/notifications#r-${NOTIF_ID || n.id}`);
  });
});

$("btn-test-now").addEventListener("click", (e) => {
  if (!form.checkValidity()) { form.reportValidity(); return; }
  if (!pretAEnvoyer()) return;
  const payload = buildPayload();
  payload.valeurs = _valeursEnvoi || {};      // l'essai ressemble à l'aperçu
  const url = NOTIF_ID ? `/notifications/preview?as_id=${NOTIF_ID}` : "/notifications/preview";
  occupe(e.currentTarget, async () => {
    await API.post(url, payload);
    toast(_valeursEnvoi === PVE_SAMPLE ? "Essai envoyé, avec des valeurs d'exemple." : "Essai envoyé sur Discord.");
  });
});

// ============================================================
// Nouvelle notification : on repart des réglages d'une autre
// ============================================================
let toutes = [];
const REPRIS = ["channel_id", "thread_mode", "group_name", "list_group", "color", "footer", "show_timestamp",
  "delete_button", "snooze_button", "snooze_minutes", "snooze_choices"];
const DEPART = { channel_id: "", thread_mode: "none", group_name: null, list_group: null, color: 0xE8C547,
  footer: "Home Assistant", show_timestamp: true, delete_button: false, snooze_button: false, snooze_minutes: 15, snooze_choices: [] };

async function reprendre(n) {
  const repris = Object.fromEntries(REPRIS.map(c => [c, n[c]]));
  // Un post ou un fil à elle seule (nommé comme elle) ne se partage pas : on garde l'endroit, pas le nom.
  const partage = toutes.some(x => x.id !== n.id && x.channel_id === n.channel_id && x.group_name === n.group_name);
  if (n.group_name && !partage) repris.group_name = null;
  await fillForm({ ...buildPayload(), buttons, ...repris });
  $("reprise-nom").textContent = n.id ? `repris de « ${n.title} »` : "de départ";
  montrer("reprise", true);
}

$("reprise-changer").addEventListener("click", () => {
  const f = Encre.feuille({
    titre: "Reprendre les réglages de…",
    html: `<input class="form-input" placeholder="Rechercher une notification" aria-label="Rechercher">
      <div class="bp-resume bp-dessous"></div>`,
  });
  const recherche = f.el.querySelector("input"), liste = f.el.querySelector(".bp-resume");
  const recentes = [...toutes].sort((a, b) => b.id - a.id);
  const dessiner = () => {
    const q = norm(recherche.value.trim());
    const trouvees = recentes.filter(n => norm(`${n.title} ${n.slug} ${groupeDe(n)}`).includes(q)).slice(0, 40);
    liste.innerHTML = (q ? "" : '<button type="button" class="bp-choisir" data-id="0">Aucune (réglages de départ)</button>')
      + trouvees.map(n => `<button type="button" class="bp-choisir" data-id="${n.id}">${esc(n.title)}
          <span>${esc(groupeDe(n) || n.slug)}</span></button>`).join("");
  };
  recherche.addEventListener("input", dessiner);
  liste.addEventListener("click", (e) => {
    const b = e.target.closest("[data-id]");
    if (!b) return;
    f.fermer();
    reprendre(toutes.find(n => n.id === +b.dataset.id) || DEPART);
  });
  dessiner();
});

// Groupes, fils et identifiants déjà pris ; pour une nouvelle, les réglages de la dernière.
let repriseFaite = !!NOTIF_ID;
function chargerAutres() {
  return API.voir("/notifications/liste", (d) => {
    toutes = d;
    fillDatalist($("group-list"), d.map(n => n.list_group));
    fillDatalist($("thread-name-list"), d.filter(n => n.thread_mode === "thread").map(n => n.group_name));
    slugsPris = new Set(d.filter(n => n.id !== NOTIF_ID).map(n => n.slug));
    if (!repriseFaite && d.length && !champSalon.value) {
      repriseFaite = true;
      reprendre(d.reduce((a, b) => (b.id > a.id ? b : a)));
    } else direSlug();
  }).catch(() => { /* de simples suggestions */ });
}

async function loadExisting() {
  try {
    const n = await API.get(`/notifications/${NOTIF_ID}`);
    $("page-title").textContent = n.title || n.slug;
    await fillForm(n);
  } catch (e) {
    // Rien à enregistrer par-dessus une notification qu'on n'a pas pu lire.
    $("page-title").textContent = "Notification illisible";
    $("btn-save").disabled = true;
    $("btn-test-now").disabled = true;
    toast(e.message, "error");
  }
}

// ============================================================
// Coller une configuration complète (format botpanel-notification/1)
// Le serveur lit le texte (POST /notifications/config/lire) et renvoie une
// notification : on remplit le formulaire, rien n'est enregistré avant
// « Enregistrer ».
// ============================================================
async function copierModele() {
  try {
    const m = await API.get("/notifications/config/modele");
    const ok = await copierTexte(m.texte);
    toast(ok ? "Modèle copié : donne-le au site ou à l'assistant." : "Copie impossible.", ok ? undefined : "error");
  } catch (e) { toast(e.message, "error"); }
}

async function copierConfigActuelle() {
  try {
    const cfg = await API.get(`/notifications/${NOTIF_ID}/config`);
    const ok = await copierTexte(JSON.stringify(cfg, null, 2));
    toast(ok ? "Configuration copiée." : "Copie impossible.", ok ? undefined : "error");
  } catch (e) { toast(e.message, "error"); }
}

let feuilleColler = null;

function ouvrirColler() {
  if (!window.Encre) return;
  if (feuilleColler && !feuilleColler.ferme) feuilleColler.fermer();
  const extra = NOTIF_ID
    ? '<button type="button" class="btn btn-secondary btn-small" id="cc-copier-actuelle">Copier la configuration de cette notification</button>'
    : "";
  feuilleColler = Encre.feuille({
    titre: "Coller une configuration",
    classe: "bp-coller",
    html:
      '<p class="hint">Colle le JSON produit par un site ou un assistant : tout le formulaire se remplit.' +
      '<button type="button" class="help-dot" data-help="coller_config">?</button></p>' +
      '<textarea class="form-textarea bp-coller-texte" id="cc-texte" spellcheck="false" ' +
      'placeholder="{ &quot;title&quot;: &quot;…&quot;, &quot;message&quot;: &quot;…&quot; }"></textarea>' +
      '<div class="bp-coller-actions">' +
      '<button type="button" class="btn btn-primary" id="cc-remplir">Remplir le formulaire</button>' +
      '<button type="button" class="btn btn-secondary btn-small" id="cc-modele">Copier le modèle pour un autre site</button>' +
      extra + '</div>' +
      '<div class="bp-coller-avert" id="cc-avert" hidden></div>',
  });
  const brancher = () => {
    const ta = $("cc-texte");
    if (!ta) return setTimeout(brancher, 30);
    ta.focus();
    $("cc-remplir").addEventListener("click", () => appliquerCollage(ta.value));
    $("cc-modele").addEventListener("click", copierModele);
    const a = $("cc-copier-actuelle");
    if (a) a.addEventListener("click", copierConfigActuelle);
  };
  brancher();
}

async function appliquerCollage(texte) {
  if (!(texte || "").trim()) { toast("Colle d'abord une configuration.", "error"); return; }
  let res;
  try {
    res = await API.post("/notifications/config/lire", { texte, notif_id: NOTIF_ID });
  } catch (e) { toast(e.message, "error"); return; }
  const n = res.notification;
  // En modification, on garde le slug : Home Assistant et les sites l'appellent déjà.
  if (NOTIF_ID) n.slug = champSlug.value || n.slug;
  slugAuto = false;
  repriseFaite = true;
  montrer("reprise", false);
  await fillForm(n);
  setProxmoxMode(detectProxmox());
  markDirty();
  form.dispatchEvent(new Event("input", { bubbles: true }));  // relance l'aperçu HA
  const avert = res.avertissements || [];
  if (!avert.length) {
    if (feuilleColler && !feuilleColler.ferme) feuilleColler.fermer();
    toast("Formulaire rempli : relis, puis enregistre.");
    return;
  }
  const box = $("cc-avert");
  if (box) {
    box.hidden = false;
    box.innerHTML = '<p class="help-label">Formulaire rempli, à vérifier :</p><ul>' +
      avert.map(a => `<li>${esc(a)}</li>`).join("") + "</ul>";
  }
  toast(`Formulaire rempli, ${avert.length} point${avert.length > 1 ? "s" : ""} à vérifier`);
}

$("btn-coller-config").addEventListener("click", ouvrirColler);

// ============================================================
// Départ
// ============================================================
async function boot() {
  form.addEventListener("input", () => { updatePreview(); scheduleResolve(); });
  form.addEventListener("change", () => { updatePreview(); scheduleResolve(); });
  ["f-del-btn", "f-snz-btn"].forEach(id => $(id).addEventListener("change", dessinerBlocs));
  $("btn-refresh-preview").addEventListener("click", () => refreshResolved(true));
  bindColorPresets($("f-color"), $("color-swatches"));
  blocs = lireBlocs({});
  btnBuilder.render();
  dessinerBlocs();
  mettreSnooze([]);
  direSlug();
  // Tout part en même temps : la notification s'affiche sans attendre Discord, et le
  // menu des salons se complète quand les listes arrivent.
  chargerSalons();
  if (NOTIF_ID) {
    chargerAutres();
    API.voir("/notifications/stats", (d) => { $("vie").innerHTML = vieHtml(d[NOTIF_ID]); })
      .catch(() => { /* une ligne en moins */ });
    API.get(`/notifications/${NOTIF_ID}/valeurs`).then((d) => { dernierEnvoi = d; updatePreview(); })
      .catch(() => { /* l'aperçu garde les {var:…} */ });
    await loadExisting();
  } else {
    if (matchMedia("(pointer: fine)").matches && location.hash !== "#coller") $("f-title").focus();
    if (location.hash === "#coller") ouvrirColler();  // depuis la liste : « Coller une config »
    await chargerAutres();
    refreshResolved();
  }
  if (detectProxmox()) setProxmoxMode(true);  // mode Proxmox auto si variables présentes
}
boot();
