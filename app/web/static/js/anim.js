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

/* Quand les données remplacent le squelette, elles arrivent avec la cascade du hub
   (docs/animations.md de SuperNon0/site), une seule fois : ni un rafraîchissement ni un
   filtre ne la rejouent, et « Retour » rend la page telle quelle. BotPanel n'écrit aucune
   animation : s'il en manque une, elle se demande au projet Hub. */
(function () {
  var nav = performance.getEntriesByType && performance.getEntriesByType("navigation")[0];
  if (nav && nav.type === "back_forward") return;
  document.querySelectorAll("[data-skeleton]").forEach(function (zone) {
    var obs = new MutationObserver(function () {
      if (zone.querySelector(".skeleton")) return;
      obs.disconnect();
      if (window.Encre && Encre.animerEntree) Encre.animerEntree(zone);
    });
    obs.observe(zone, { childList: true });
  });
})();
