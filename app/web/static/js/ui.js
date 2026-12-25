// Outils des pages : messages, dates, boutons occupés, autocomplétion

function toast(message, kind = "ok") {
  // Messages du design « encre » (posés au-dessus de la barre flottante).
  const go = () => window.Encre && Encre.toast(String(message ?? ""), { erreur: kind === "error" });
  if (window.Encre) go(); else document.addEventListener("DOMContentLoaded", go, { once: true });
}

// Va à une autre page tout de suite, le message s'affiche à l'arrivée.
function allerAvec(message, adresse) {
  try { sessionStorage.setItem("bp-message", message); } catch { /* stockage coupé */ }
  window.location.href = adresse;
}
document.addEventListener("DOMContentLoaded", () => {
  let m = null;
  try { m = sessionStorage.getItem("bp-message"); sessionStorage.removeItem("bp-message"); } catch { /* idem */ }
  if (m) toast(m);
});

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

// Les icônes communes : la même adresse que dans les pages (empreinte comprise), donc un seul fichier chargé.
const SPRITE = document.documentElement.dataset.encreSprite || "/commun/v1/icones.svg";
const icone = (nom, classes = "") => `<svg class="i ${classes}" aria-hidden="true"><use href="${SPRITE}#i-${nom}"/></svg>`;
// Pour les états vides
const ICONS = {
  bell: icone("bell"),
  slash: icone("hash"),
  pulse: icone("signal"),
  clock: icone("clock")
};

// Construit un état vide illustré (icône + titre + sous-texte + éventuel CTA)
function emptyBox(icon, title, sub, cta) {
  return `<div class="empty-state">
    <div class="empty-ico">${icon || ICONS.bell}</div>
    <div class="empty-title">${esc(title)}</div>
    ${sub ? `<div class="empty-sub">${sub}</div>` : ""}
    ${cta ? `<div class="empty-cta">${cta}</div>` : ""}
  </div>`;
}

// Lance `action` en bloquant le bouton jusqu'à la fin : un double-clic n'envoie pas
// deux fois, et on voit que ça travaille. Les erreurs s'affichent toutes seules.
// Renvoie ce que rend `action`, ou undefined si elle a échoué.
async function occupe(bouton, action) {
  if (!bouton) return action();
  if (bouton.getAttribute("aria-busy") === "true") return undefined;
  bouton.setAttribute("aria-busy", "true");
  bouton.classList.add("bp-occupe");
  try {
    return await action();
  } catch (e) {
    toast(e && e.message ? e.message : String(e), "error");
    return undefined;
  } finally {
    bouton.removeAttribute("aria-busy");
    bouton.classList.remove("bp-occupe");
  }
}

// Relance `fn` toutes les `ms`, seulement quand la page est visible, et dès qu'on y revient.
function quandVisible(fn, ms) {
  let dernier = Date.now();
  const passer = () => { dernier = Date.now(); fn(); };
  setInterval(() => { if (!document.hidden) passer(); }, ms);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && Date.now() - dernier > ms / 2) passer();
  });
}

// Copie dans le presse-papier. Renvoie true si c'est fait.
async function copierTexte(texte) {
  try {
    await navigator.clipboard.writeText(texte);
    return true;
  } catch { /* pas de https (adresse locale) ou refus : ancienne méthode */ }
  const ta = document.createElement("textarea");
  ta.value = texte;
  // Dans la feuille ouverte s'il y en a une : sinon elle reprend le curseur et rien n'est copié.
  (document.querySelector(".feuille") || document.body).appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { /* ignore */ }
  ta.remove();
  return ok;
}

// ---------- Dates ----------
// Les dates de l'API sont en UTC (« 2026-12-24 13:05:12 ») : on les montre à l'heure d'ici.
function dateDe(s) {
  if (!s) return null;
  const iso = String(s).replace(" ", "T");
  const d = new Date(/Z$|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");
  return isNaN(d) ? null : d;
}
function memeJour(a, b) { return a.toDateString() === b.toDateString(); }
function heureDe(d) { return d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }); }
// « Aujourd'hui », « Hier », sinon « lundi 22 décembre » (avec l'année si ce n'est pas celle-ci).
function jourDe(d) {
  const la = new Date(), hier = new Date();
  hier.setDate(la.getDate() - 1);
  if (memeJour(d, la)) return "Aujourd'hui";
  if (memeJour(d, hier)) return "Hier";
  const o = { weekday: "long", day: "numeric", month: "long" };
  if (d.getFullYear() !== la.getFullYear()) o.year = "numeric";
  return d.toLocaleDateString("fr-FR", o);
}
// Date courte pour une liste : « 14:05 », « hier 09:12 », « 22/12 09:12 ».
function dateCourte(s) {
  const d = dateDe(s);
  if (!d) return "";
  const jour = jourDe(d);
  if (jour === "Aujourd'hui") return heureDe(d);
  if (jour === "Hier") return `hier ${heureDe(d)}`;
  const o = { day: "2-digit", month: "2-digit" };
  if (d.getFullYear() !== new Date().getFullYear()) o.year = "2-digit";
  return `${d.toLocaleDateString("fr-FR", o)} ${heureDe(d)}`;
}
function dateLongue(s) {
  const d = dateDe(s);
  return d ? d.toLocaleString("fr-FR", { dateStyle: "full", timeStyle: "medium" }) : "";
}

// ---------- Historique ----------
// Nom et couleur de chaque type d'événement (accueil et historique).
const EVENEMENTS = {
  send:       { nom: "Envoi",       cls: "tag-purple", couleur: "var(--prog)" },
  button:     { nom: "Bouton",      cls: "tag-yellow", couleur: "var(--accent)" },
  snooze:     { nom: "Snooze",      cls: "tag-orange", couleur: "var(--warn)" },
  delete:     { nom: "Suppression", cls: "tag-muted",  couleur: "var(--muted)" },
  command:    { nom: "Commande",    cls: "tag-yellow", couleur: "var(--accent)" },
  monitoring: { nom: "Monitoring",  cls: "tag-green",  couleur: "var(--ok)" },
  refus:      { nom: "Refusé",      cls: "tag-red",    couleur: "var(--danger)" },
};
function evenement(kind) {
  return EVENEMENTS[kind] || { nom: kind || "?", cls: "tag-muted", couleur: "var(--muted)" };
}

// Groupe d'une notification sur le site. Sans groupe choisi : le nom du fil ou du post,
// sauf si le post n'a que le nom de cette notification.
function groupeDe(n) {
  return (n.list_group || (n.group_name === n.title ? "" : n.group_name) || "").trim();
}

// La vie d'une notification, en une ligne (essais non comptés).
function vieHtml(v) {
  if (!v) return "";
  const nb = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;
  const morceaux = [v.envois
    ? `<span title="${esc(dateLongue(v.dernier_envoi))}">Dernier envoi ${dateCourte(v.dernier_envoi)}</span>, ${nb(v.envois, "envoi")}`
    : "Aucun envoi noté"];
  if (v.clics) morceaux.push(nb(v.clics, "clic"));
  if (v.echecs) morceaux.push(`<span class="bp-souci" title="Dernier échec ${esc(dateLongue(v.dernier_echec))}">${nb(v.echecs, "échec")}</span>`);
  return morceaux.join(" &middot; ");
}

// Suggestions sous un champ, depuis /api/ha/* (entités, services).
// La liste (parfois des milliers d'entités) n'est demandée qu'au premier clic
// dans le champ, et une seule fois pour toute la page.
function attachAutocomplete(inputEl, fetchUrl, formatLabel, getValue) {
  attacherSuggestions(inputEl, () => API.uneFois(fetchUrl), { texte: formatLabel, valeur: getValue, note: getValue });
}

// Le champ garde ce qu'on y tape ; `charger()` donne les suggestions.
//   texte(i)  : ce qu'on lit (et cherche)      valeur(i) : ce qui est écrit dans le champ
//   note(i)   : petit texte à la suite         tout      : montre toute la liste à l'ouverture,
//                                                          même si le champ est déjà rempli
function attacherSuggestions(inputEl, charger, { texte, valeur, note, tout = false }) {
  const wrapper = document.createElement("div");
  wrapper.className = "autocomplete";
  inputEl.parentNode.insertBefore(wrapper, inputEl);
  wrapper.appendChild(inputEl);

  const results = document.createElement("div");
  results.className = "autocomplete-results";
  wrapper.appendChild(results);
  inputEl.setAttribute("autocomplete", "off");

  let items = [];

  function render(filter) {
    const q = norm(filter);
    const matches = [];
    for (const i of items) {
      if (!q || norm(texte(i)).includes(q) || valeur(i).toLowerCase().includes(q)) matches.push(i);
      if (matches.length === 40) break;
    }
    results.innerHTML = matches.map(i =>
      `<div class="autocomplete-item" data-value="${esc(valeur(i))}">
         ${esc(texte(i))}<span class="eid">${esc(note(i))}</span>
       </div>`
    ).join("");
    results.classList.toggle("open", matches.length > 0);
  }

  inputEl.addEventListener("focus", async () => {
    try {
      items = await charger();
    } catch (e) {
      console.warn("Suggestions indisponibles :", e);
      return;
    }
    if (document.activeElement === inputEl) render(tout ? "" : inputEl.value);
  });
  inputEl.addEventListener("keydown", (e) => {
    if (!results.classList.contains("open") || !["Enter", "Escape"].includes(e.key)) return;
    e.preventDefault();                 // referme la liste, sans enregistrer le formulaire
    results.classList.remove("open");
  });
  inputEl.addEventListener("input", () => { if (document.activeElement === inputEl) render(inputEl.value); });
  inputEl.addEventListener("blur", () => {
    setTimeout(() => results.classList.remove("open"), 150);
  });
  // Le champ garde le curseur pendant le choix (sinon la liste se ferme avant le clic).
  results.addEventListener("mousedown", (e) => e.preventDefault());
  results.addEventListener("click", (e) => {
    const item = e.target.closest(".autocomplete-item");
    if (!item) return;
    inputEl.value = item.dataset.value;
    results.classList.remove("open");
    inputEl.dispatchEvent(new Event("change", { bubbles: true }));
  });
}
