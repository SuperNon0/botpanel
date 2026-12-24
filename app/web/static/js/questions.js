/* Les questions qu'un bouton pose au clic (formulaire Discord), dans l'éditeur de boutons.
   Une question : {name, label, type, description, options: [{label, value, description, default}], required}.
   Les choix s'écrivent un par ligne : « * Salon = light.salon | Allumé le soir »
     *           choisi d'avance
     = valeur    ce que reçoit l'action (sinon le texte lui-même)
     | précision petite ligne sous le choix */
const QUESTIONS_MAX = 5, CHOIX_MAX = 10;     // limites de Discord
const TYPES_QUESTION = { choice: "Un seul choix", checks: "Des cases à cocher", text: "Un texte" };

function lireChoix(texte) {
  return texte.split("\n").map(l => l.trim()).filter(l => l && l !== "*").map(ligne => {
    const [gauche, ...droite] = ligne.replace(/^\*\s*/, "").split("|");
    const [label, ...valeur] = gauche.split("=");
    return {
      label: label.trim(), value: valeur.join("=").trim() || label.trim(),
      description: droite.join("|").trim() || null, default: ligne.startsWith("*"),
    };
  });
}
const ecrireChoix = (options) => (options || []).map(o =>
  `${o.default ? "* " : ""}${o.label}${o.value && o.value !== o.label ? ` = ${o.value}` : ""}${o.description ? ` | ${o.description}` : ""}`
).join("\n");

const nomDeVariable = (texte) => norm(texte).replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 32).replace(/_+$/, "");

function questionsHtml(questions) {
  return questions.map((q, i) => `
    <div class="bp-form-question" data-q="${i}">
      <div class="ha-btn-grid">
        <div>
          <label class="form-label">Question</label>
          <input class="form-input" data-qk="label" value="${esc(q.label || "")}" maxlength="45" placeholder="Quelle pièce ?">
        </div>
        <div>
          <label class="form-label">Réponse</label>
          <select class="form-select" data-qk="type">${Object.entries(TYPES_QUESTION).map(([v, t]) =>
            `<option value="${v}" ${v === (q.type || "choice") ? "selected" : ""}>${t}</option>`).join("")}</select>
        </div>
        ${q.type === "text" ? "" : `<div class="ha-btn-wide">
          <label class="form-label">Choix, un par ligne</label>
          <textarea class="form-textarea bp-bloc-texte" data-qk="options" spellcheck="false" placeholder="Salon = light.salon&#10;Cuisine = light.cuisine">${esc(ecrireChoix(q.options))}</textarea>
        </div>`}
      </div>
      <div class="ha-btn-tools">
        <button type="button" class="md-btn bp-question" data-qcopier title="Copier : à mettre dans l'entité, les données ou l'adresse">{var:${esc(q.name || "…")}}</button>
        <label class="form-checkbox"><input type="checkbox" data-qk="required" ${q.required !== false ? "checked" : ""}> Obligatoire</label>
        <button type="button" class="btn btn-danger btn-small" data-qretirer>Retirer</button>
      </div>
    </div>`).join("");
}

// Ce qui manque aux questions, en une phrase ("" si tout va bien).
function manqueAuxQuestions(questions) {
  const noms = new Set();
  for (const q of questions || []) {
    const label = (q.label || "").trim();
    if (!label) return "une de ses questions est vide";
    const choix = q.type === "text" ? [] : q.options || [];
    const minimum = q.type === "text" ? 0 : q.type === "checks" ? 1 : 2;
    if (choix.length < minimum) return `la question « ${label} » demande au moins ${minimum} choix`;
    if (choix.length > CHOIX_MAX) return `la question « ${label} » a plus de ${CHOIX_MAX} choix`;
    if (new Set(choix.map(o => o.value)).size < choix.length) return `la question « ${label} » a deux fois le même choix`;
    if (noms.has(q.name)) return `deux questions remplissent {var:${q.name}} : change le texte de l'une`;
    noms.add(q.name);
  }
  return "";
}

const nettoyerQuestions = (questions) => (questions || []).map(q => ({
  name: q.name, label: q.label.trim(), type: q.type || "choice", description: q.description || null,
  options: q.type === "text" ? [] : q.options || [], required: q.required !== false,
}));

/* Branche les questions d'une liste de boutons. `boutonDe(element)` : le bouton où l'on se trouve. */
function brancherQuestions(conteneur, boutonDe, change) {
  const questionDe = (el) => {
    const ligne = el.closest("[data-q]");
    return ligne && { ligne, bouton: boutonDe(ligne), i: +ligne.dataset.q };
  };
  const dessiner = (zone, bouton) => {
    zone.querySelector("[data-questions]").innerHTML = questionsHtml(bouton.form);
    zone.querySelector("[data-qajouter]").hidden = bouton.form.length >= QUESTIONS_MAX;
    change();
  };

  const saisir = (e) => {
    const cle = e.target.dataset.qk;
    if (!cle) return;
    const { ligne, bouton, i } = questionDe(e.target);
    const q = bouton.form[i];
    if (cle === "required") q.required = e.target.checked;
    else if (cle === "options") q.options = lireChoix(e.target.value);
    else q[cle] = e.target.value;
    if (cle === "label" && q.nouvelle) {        // une question enregistrée garde sa variable : l'action s'en sert
      q.name = nomDeVariable(q.label) || `question_${i + 1}`;
      ligne.querySelector("[data-qcopier]").textContent = `{var:${q.name}}`;
    }
    if (cle === "type") dessiner(ligne.closest("details"), bouton);
    else change();
  };
  conteneur.addEventListener("input", saisir);
  conteneur.addEventListener("change", saisir);

  conteneur.addEventListener("click", async (e) => {
    const ajouter = e.target.closest("[data-qajouter]");
    if (ajouter) {
      const zone = ajouter.closest("details"), bouton = boutonDe(zone);
      bouton.form = [...(bouton.form || []), { name: "", label: "", type: "choice", options: [], required: true, nouvelle: true }];
      bouton.form.at(-1).name = `question_${bouton.form.length}`;
      dessiner(zone, bouton);
      zone.querySelector("[data-q]:last-child [data-qk='label']").focus();
    } else if (e.target.closest("[data-qretirer]")) {
      const { ligne, bouton, i } = questionDe(e.target);
      const zone = ligne.closest("details");
      bouton.form.splice(i, 1);
      dessiner(zone, bouton);
    } else if (e.target.closest("[data-qcopier]")) {
      const texte = e.target.closest("[data-qcopier]").textContent;
      toast(await copierTexte(texte) ? `${texte} copié : colle-le dans l'entité, les données ou l'adresse.` : "Copie impossible.");
    }
  });
}
