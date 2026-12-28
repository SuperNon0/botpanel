// Confort d'utilisation (design « encre ») :
//  - confirmBox()      : fenêtre de confirmation au style du site
//  - menu « ⋯ »        : rowMenuHtml(id) puis menuDeLigne() au clic sur [data-menu]
//  - recherche         : <div class="list-search"><input data-search="#groups-root"></div>
//  - Ctrl/Cmd+S        : enregistre le formulaire d'édition de la page
//  - modifs non enregistrées : <form data-dirty-guard>, prévient avant de quitter
//    (appeler markSaved() après un enregistrement réussi, markDirty() après un
//    remplissage par l'utilisateur hors du formulaire).

// ---------- Confirmation ----------
// Remplace confirm() : renvoie une Promise<boolean>. Utilise la confirmation
// intégrée du design « encre » (feuille du bas sur téléphone, fenêtre au centre
// sur ordinateur ; le bouton retour du téléphone la referme).
// opts : { title, ok, cancel, danger }
function confirmBox(message, opts = {}) {
  const danger = opts.danger ?? /supprim|régénér|regener|désactiv|remplac|réinitialis|reinitialis/i.test(message);
  return Encre.confirmer(message, {
    titre: opts.title || (danger ? "Tu confirmes ?" : "Confirmer"),
    ok: opts.ok || (danger ? "Oui, continuer" : "OK"),
    danger,
  });
}

// Confirmation avec une case à cocher (cochée au départ). Renvoie null si la personne
// annule, sinon { coche: true/false }.
function confirmerAvecCase(message, texteCase, { ok = "Oui, continuer", danger = false } = {}) {
  return new Promise((resolve) => {
    let rep = null;
    const f = Encre.feuille({
      titre: "Tu confirmes ?",
      html: `<div class="conf"><p>${esc(message)}</p>
        <label class="form-checkbox bp-case"><input type="checkbox" checked> ${esc(texteCase)}</label>
        <div class="bts"><button type="button" class="btn" data-non>Annuler</button>
        <button type="button" class="btn ${danger ? "dn plein" : "pri"}" data-oui>${esc(ok)}</button></div></div>`,
      surFermer: () => resolve(rep),
    });
    f.el.addEventListener("click", (e) => {
      if (e.target.closest("[data-oui]")) { rep = { coche: f.el.querySelector(".bp-case input").checked }; f.fermer(); }
      else if (e.target.closest("[data-non]")) f.fermer();
    });
  });
}

// Bloc de monitoring arrêté ou supprimé alors que son message est encore sur Discord.
const effacerAussiLeMessage = (message, opts) =>
  confirmerAvecCase(message, "Effacer aussi son message sur Discord", opts);

// ---------- Menu « ⋯ » d'une ligne (Encre.menu : menu sur ordinateur, feuille du bas sur téléphone) ----------
function rowMenuHtml(id) {
  return `<button type="button" class="btn btn-secondary btn-small bp-plus" data-menu="${id}" aria-haspopup="true" title="Plus d'actions" aria-label="Plus d'actions">⋯</button>`;
}
const menuDeLigne = (bouton, titre, cloner, supprimer) => Encre.menu(bouton, [
  { icone: "copy", texte: "Cloner", action: () => occupe(bouton, cloner) },
  { icone: "trash", texte: "Supprimer", danger: true, action: () => occupe(bouton, supprimer) },
], { titre });

// ---------- Recherche dans les listes ----------
function norm(s) {
  return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}
function applyListSearch(input) {
  const root = document.querySelector(input.dataset.search);
  if (!root) return;
  const q = norm(input.value.trim());
  let shown = 0;
  // Pendant une recherche, les groupes trouvés s'ouvrent sans toucher au choix de la
  // personne (renderGroupedList ne note rien) ; recherche effacée, ils reviennent comme avant.
  root.classList.toggle("bp-recherche", !!q);
  root.querySelectorAll(".group-card").forEach(g => {
    if (q && g.dataset.avant === undefined) g.dataset.avant = g.open ? "1" : "";
    else if (!q && g.dataset.avant !== undefined) { g.open = !!g.dataset.avant; delete g.dataset.avant; }
    let n = 0;
    g.querySelectorAll(".card-row").forEach(r => {
      const ok = !q || norm(r.textContent).includes(q);
      r.classList.toggle("row-hidden", !ok);
      if (ok) n++;
    });
    g.classList.toggle("group-hidden", n === 0);
    if (q && n) g.open = true;
    shown += n;
  });
  let empty = root.parentNode.querySelector(".search-empty");
  if (q && shown === 0) {
    if (!empty) {
      empty = document.createElement("div");
      empty.className = "search-empty";
      root.after(empty);
    }
    empty.textContent = `Rien ne correspond à « ${input.value.trim()} ».`;
  } else if (empty) {
    empty.remove();
  }
}
document.querySelectorAll("input[data-search]").forEach(input => {
  input.addEventListener("input", () => applyListSearch(input));
  // la liste se recharge (activation, suppression…) : on réapplique le filtre
  const root = document.querySelector(input.dataset.search);
  if (root) new MutationObserver(() => { if (input.value) applyListSearch(input); })
    .observe(root, { childList: true });
});
// « / » place le curseur dans la recherche (hors champ de saisie)
document.addEventListener("keydown", (e) => {
  if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.closest("input, textarea, select, [contenteditable]")) return;
  const s = document.querySelector("input[data-search]");
  // Sur une liste, « / » va dans sa recherche (sinon : recherche rapide « encre »).
  if (s) { e.preventDefault(); e.stopPropagation(); s.focus(); }
});

// ---------- Ctrl/Cmd+S + modifications non enregistrées ----------
const editForm = document.querySelector("main form[data-dirty-guard]");
let formDirty = false;
function markSaved() {
  formDirty = false;
  if (editForm) editForm.classList.remove("is-dirty");
}
// Formulaire rempli par une action de l'utilisateur hors du formulaire (ex. collage).
function markDirty() {
  if (!editForm) return;
  formDirty = true;
  editForm.classList.add("is-dirty");
}
// Le logiciel Multi-outils (Electron) n'a pas la fenêtre « Quitter la page ? » des
// navigateurs : il annulait le départ sans rien dire, et BotPanel semblait figé.
// Dans le logiciel, c'est donc la page qui pose la question.
let depart = null, questionPosee = false;
if (window.passerelleHote && window.navigation) {
  navigation.addEventListener("navigate", (e) => {
    if (!e.destination.sameDocument) depart = e.navigationType === "reload" ? "" : e.destination.url;
  });
}
async function demanderAvantDePartir() {
  if (!window.passerelleHote || questionPosee) return;
  questionPosee = true;
  await new Promise(f => setTimeout(f));        // une fois le départ annulé
  const oui = await confirmBox("Tes changements ne sont pas enregistrés.",
    { title: "Quitter sans enregistrer ?", ok: "Quitter", danger: true });
  questionPosee = false;
  if (!oui) return;
  markSaved();
  if (depart) location.href = depart; else location.reload();
}

if (editForm) {
  // Les champs sont remplis par script au chargement : on ne compte les
  // changements qu'après une vraie action de l'utilisateur dans le formulaire.
  let touched = false;
  const touch = (e) => { if (e.isTrusted) touched = true; };
  editForm.addEventListener("pointerdown", touch, true);
  editForm.addEventListener("keydown", touch, true);
  const onChange = () => {
    if (!touched) return;
    formDirty = true;
    editForm.classList.add("is-dirty");
  };
  editForm.addEventListener("input", onChange);
  editForm.addEventListener("change", onChange);
  window.addEventListener("beforeunload", (e) => {
    if (!formDirty) return;
    e.preventDefault();
    e.returnValue = "";
    demanderAvantDePartir();
  });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "s") {
      e.preventDefault();
      if (document.querySelector(".feuille, .palette, .ent-modal.open")) return;
      editForm.requestSubmit();
    }
  });
}
