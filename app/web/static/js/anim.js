/* BotPanel — squelettes de chargement.
   Remplit tout conteneur `data-skeleton="N"` avec N lignes « skeleton » dès le
   chargement (synchrone). Le script propre de la page remplace ensuite le
   contenu quand les données arrivent. Si rien ne remplace (JS de page en échec),
   le squelette reste — jamais une page blanche. */
(function () {
  try {
    var nodes = document.querySelectorAll("[data-skeleton]");
    for (var k = 0; k < nodes.length; k++) {
      var el = nodes[k];
      if (el.children.length) continue; // ne pas écraser un contenu déjà présent
      var n = parseInt(el.getAttribute("data-skeleton"), 10) || 3;
      var html = '<div class="skel-list" aria-hidden="true">';
      for (var i = 0; i < n; i++) {
        html += '<div class="skel-row">'
          + '<div class="skel-main">'
          + '<span class="skeleton skel-line" style="width:' + (32 + (i % 3) * 8) + '%"></span>'
          + '<span class="skeleton skel-line skel-sub" style="width:' + (58 + (i % 2) * 10) + '%"></span>'
          + '</div><span class="skeleton skel-pill"></span></div>';
      }
      html += "</div>";
      el.innerHTML = html;
    }
  } catch (e) { /* ne jamais bloquer le rendu */ }
})();

/* BotPanel — outils d'animation communs aux pages (window.BPAnim).
   Tout passe par l'API Web Animations : rien ne reste caché si une animation
   ne tourne pas, et rien ne bouge si l'appareil demande moins d'animations. */
window.BPAnim = (function () {
  var EASE = "cubic-bezier(.2,.8,.2,1)";
  function calme() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }
  function anime(el, images, opts) {
    if (calme() || !el || !el.animate) return null;
    try { return el.animate(images, Object.assign({ duration: 240, easing: EASE }, opts)); } catch (e) { return null; }
  }

  /* Les enfants de `zone` glissent de leur ancienne place à la nouvelle quand
     `changer()` les range autrement (ou redessine la zone). `cle(el)` relie un
     élément d'avant à celui d'après (le même objet de données). Un élément
     nouveau apparaît en douceur ; `sauf` n'est pas animé (le bloc tenu au doigt). */
  function glisser(zone, cle, changer, opts) {
    opts = opts || {};
    if (calme() || !zone || !document.body.animate) { changer(); return; }
    var avant = new Map();
    Array.prototype.forEach.call(zone.children, function (el) {
      var k = cle(el);
      if (k != null) avant.set(k, el.getBoundingClientRect());
    });
    changer();
    Array.prototype.forEach.call(zone.children, function (el) {
      if (el === opts.sauf) return;
      var k = cle(el), r0 = k != null ? avant.get(k) : null;
      if (!r0) {
        if (avant.size && k != null) anime(el, [{ opacity: 0, transform: "scale(.97)" }, { opacity: 1, transform: "none" }], { duration: 220 });
        return;
      }
      var r1 = el.getBoundingClientRect();
      var dx = r0.left - r1.left, dy = r0.top - r1.top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
      anime(el, [{ transform: "translate(" + dx + "px," + dy + "px)" }, { transform: "none" }], { duration: 260 });
    });
  }

  /* Un nombre monte jusqu'à sa nouvelle valeur (tableau de bord). */
  function compter(el, n) {
    if (!el) return;
    var fin = Number(n) || 0;
    var depart = parseInt(el.textContent, 10);
    if (isNaN(depart)) depart = 0;
    if (el._bpCompte) cancelAnimationFrame(el._bpCompte);
    if (calme() || depart === fin) { el.textContent = fin; return; }
    var t0 = performance.now(), duree = 600;
    (function pas(t) {
      var p = Math.min((t - t0) / duree, 1);
      p = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(depart + (fin - depart) * p);
      if (p < 1) el._bpCompte = requestAnimationFrame(pas); else el._bpCompte = 0;
    })(t0);
  }

  return { EASE: EASE, calme: calme, anime: anime, glisser: glisser, compter: compter };
})();

/* BotPanel — animations d'entrée (progressive enhancement).
   Pose la classe .bp-in (fondu + glissement) sur les blocs principaux, en
   décalé. Ne cache jamais rien : les keyframes finissent à opacity:1, et si
   JS ne tourne pas, la page s'affiche normalement. Très court (la page doit
   paraître immédiate), absent sur « Retour » et si l'appareil demande moins
   d'animations.
   Les listes remplies plus tard (squelette remplacé par les données, graphique
   du tableau de bord) apparaissent aussi en cascade, une seule fois : un
   rafraîchissement ou un filtre ne refait pas l'animation. */
(function () {
  try {
    if (BPAnim.calme()) return;
    var nav = performance.getEntriesByType && performance.getEntriesByType("navigation")[0];
    if (nav && nav.type === "back_forward") return;

    function cascade(els, classe, pas, max) {
      var i = 0;
      Array.prototype.forEach.call(els, function (el) {
        if (el.dataset.bpIn) return;      // évite le double passage
        el.dataset.bpIn = "1";
        el.style.animationDelay = Math.min(i * pas, max) + "ms";
        el.classList.add(classe);
        i++;
      });
    }

    var ARRIVEES = [
      ["[data-skeleton]", ".group-card > summary, .card-row, .bp-jour, .empty-state", "bp-in"],
      ["#recent-list", ".gf-table-row, .empty-state", "bp-in"],
      [".gf-chart", ".gf-bar-wrap", "bp-pousse"],
    ];

    function guetter(conteneur, items, classe) {
      var obs = new MutationObserver(function () {
        if (conteneur.querySelector(".skeleton")) return;   // encore le squelette
        var els = conteneur.querySelectorAll(items);
        if (!els.length) return;
        obs.disconnect();
        cascade(els, classe, 35, 420);
      });
      obs.observe(conteneur, { childList: true, subtree: true });
      // Arrêt au bout de quelques secondes : seules les premières données s'animent.
      setTimeout(function () { obs.disconnect(); }, 8000);
    }

    function reveal() {
      cascade(document.querySelectorAll("main > .page-header, main > .gf-topbar, main .card, main .fl-card, main > section, main .gf-panel"), "bp-in", 30, 240);
      ARRIVEES.forEach(function (a) {
        document.querySelectorAll(a[0]).forEach(function (c) { guetter(c, a[1], a[2]); });
      });
    }

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", reveal);
    } else {
      reveal();
    }
  } catch (e) { /* jamais bloquer le rendu pour une animation */ }
})();
