/* =========================================================================
   Interface commune v1 — début de commun.js (lu dans l'en-tête, avant l'affichage).

   Une page de site n'a que deux lignes dans son <head> :
     <link rel="stylesheet" href="/commun/v1/commun.css">
     <script src="/commun/v1/commun.js"></script>
   (sans « defer » : ce début pose la couleur et le thème avant l'affichage, rien ne clignote).

   Ici : les attributs qu'Encre lit sur <html> (domaine partagé, icônes, accent par défaut),
   l'apparence choisie (cookie partagé par tous les sites), et les balises que la page n'a pas
   mises (écran, couleur de barre, manifeste, icônes, appli iPhone). Le reste (Encre, dessin
   commun, démarrage) suit dans le même fichier.
   ========================================================================= */
(function () {
  "use strict";
  var h = document.documentElement, d = h.dataset;
  // Domaine partagé (essai.super-nono.cc → super-nono.cc) : le choix d'apparence vaut pour tous les sites.
  if (!d.encrePartage) {
    var morceaux = location.hostname.split(".");
    if (morceaux.length > 2 && !/^[0-9.]+$/.test(location.hostname)) d.encrePartage = morceaux.slice(-2).join(".");
  }
  if (!d.encreSprite) d.encreSprite = "/commun/v1/icones.svg";
  if (!d.accentDefaut) d.accentDefaut = "lavande";
  if (!h.lang) h.lang = "fr";
  try {
    var p = JSON.parse(localStorage.getItem("encre-apparence") || "{}") || {}, k,
        m = document.cookie.match(/(?:^|;\s*)encre-apparence=([^;]*)/);
    if (m) { var c = JSON.parse(decodeURIComponent(m[1])) || {}; if ((c.t || 0) >= (p.t || 0)) for (k in c) p[k] = c[k]; }
    d.accent = p.accent === "menthe" ? "rose" : (p.accent || d.accentDefaut);
    if (p.theme === "sombre") d.theme = "dark";
    else if (p.theme === "clair") d.theme = "light";
    else { d.theme = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"; d.encreAuto = ""; }
    if (/^(grande|plus-grande|tres-grande)$/.test(p.taille)) d.taille = p.taille;
    if (p.contraste === "renforce") d.contraste = "renforce";
    if (p.mouvement === "reduit") d.mouvement = "reduit";
  } catch (e) { /* stockage coupé : valeurs par défaut */ }

  // Balises d'en-tête manquantes (règle PWA de la charte). Une balise écrite par la page gagne.
  var tete = document.head || document.getElementsByTagName("head")[0];
  function poser(sel, tag, attrs) {
    if (!tete || tete.querySelector(sel)) return;
    var el = document.createElement(tag);
    for (var a in attrs) el.setAttribute(a, attrs[a]);
    tete.appendChild(el);
  }
  poser('meta[name="viewport"]', "meta", { name: "viewport", content: "width=device-width, initial-scale=1, viewport-fit=cover" });
  poser('meta[name="color-scheme"]', "meta", { name: "color-scheme", content: "dark light" });
  poser('meta[name="theme-color"]', "meta", { name: "theme-color", content: "#0b0f17", media: "(prefers-color-scheme: dark)" });
  if (!tete.querySelector('meta[name="theme-color"][media*="light"]'))
    poser('meta[name="theme-color"][media*="light"]', "meta", { name: "theme-color", content: "#f5f3ee", media: "(prefers-color-scheme: light)" });
  poser('link[rel="manifest"]', "link", { rel: "manifest", href: "/manifest.webmanifest" });
  poser('link[rel="icon"]', "link", { rel: "icon", href: "/icone-192.png", type: "image/png" });
  poser('link[rel="apple-touch-icon"]', "link", { rel: "apple-touch-icon", href: "/apple-touch-icon.png" });
  poser('meta[name="apple-mobile-web-app-capable"]', "meta", { name: "apple-mobile-web-app-capable", content: "yes" });
  poser('meta[name="mobile-web-app-capable"]', "meta", { name: "mobile-web-app-capable", content: "yes" });
  poser('meta[name="apple-mobile-web-app-status-bar-style"]', "meta", { name: "apple-mobile-web-app-status-bar-style", content: "black-translucent" });
  poser('meta[name="robots"]', "meta", { name: "robots", content: "noindex, nofollow" });
  poser('link[href$="archivo-latin.woff2"]', "link", { rel: "preload", href: "/commun/v1/polices/archivo-latin.woff2", as: "font", type: "font/woff2", crossorigin: "" });
})();

;
/* =========================================================================
   encre.js — les comportements du design « encre » (sans dépendance).

   Reprise de cinéthèque (v29), rendue indépendante du site :
   - Apparence : couleur d'accent + thème auto / clair / sombre, enregistrés
     sur l'appareil (et sur le compte si le site fournit Encre.apparence.sauver).
   - Confort (1.5) : taille du texte (4 crans), contraste renforcé, moins
     d'animations, partagés de la même façon que la couleur.
   - Navigation : onglet actif de la barre flottante et du menu de gauche,
     feuille « Plus », ombre de la barre du haut quand on défile.
   - Couches : le bouton retour du téléphone referme d'abord la feuille,
     le menu ou la fenêtre ouverte, au lieu de quitter le site.
   - Feuilles du bas (téléphone) / fenêtres centrées (ordinateur), menus,
     confirmations et questions intégrées : jamais d'alert(), confirm(),
     prompt() du navigateur.
   - Recherche rapide (Ctrl K, ⌘ K ou « / ») sur les raccourcis du site.
   - Messages avec « Annuler » pendant 5 s, bouton « occupé » (pas de
     double envoi), bulles « ? », copier, apparition en cascade, appui long.

   Tout passe par l'objet global Encre ; rien d'autre n'est ajouté à window.
   À charger avec <script defer src="encre.js"></script>. Mode d'emploi :
   LISEZMOI.md, section « Le comportement ».
   ========================================================================= */
(() => {
  "use strict";

  const Encre = (window.Encre = window.Encre || {});
  const h = document.documentElement;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const ecranOrdi = () => matchMedia("(min-width: 1000px)").matches;
  const ecranLarge = () => matchMedia("(min-width: 760px)").matches;
  const pointeurFin = () => matchMedia("(hover: hover) and (pointer: fine)").matches;
  const appareilClair = () => matchMedia("(prefers-color-scheme: light)").matches;

  /* Icône du jeu dessiné (icones.svg). Encre.sprite = "" si le fichier est
     collé dans la page, ou son adresse (data-encre-sprite sur <html>). */
  const ic = (nom, cls = "") =>
    `<svg class="i${cls ? " " + cls : ""}" aria-hidden="true"><use href="${Encre.sprite || ""}#i-${nom}"/></svg>`;

  const esc = (str) => String(str ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  function vibrer(ms = 8) {
    try { if (navigator.vibrate) navigator.vibrate(ms); } catch (_) { /* refusé */ }
  }

  /* ================================================================ apparence */
  const ACCENTS = ["or", "ambre", "corail", "rose", "lavande"];
  /* 1.4 : la menthe (un vert) est devenue le rose. Un ancien choix est converti. */
  const ANCIENS = { menthe: "rose" };
  const accentValide = (a) => (ACCENTS.includes(ANCIENS[a] || a) ? ANCIENS[a] || a : null);
  const THEMES = ["auto", "clair", "sombre"];
  const STYLES = ["encre"];   // le style « Verre » a été retiré en 1.2 : il n'en reste qu'un
  /* Confort (1.5) : taille du texte (4 crans), contraste, animations. Mêmes valeurs
     côté hub (modules/apparence). La première valeur de chaque liste est le défaut. */
  const CONFORT = {
    taille: ["normale", "grande", "plus-grande", "tres-grande"],
    contraste: ["normal", "renforce"],
    mouvement: ["normal", "reduit"],
  };
  const CHOIX = { accent: ACCENTS, theme: THEMES, ...CONFORT };
  const confortValide = (cle, v) => (CONFORT[cle].includes(v) ? v : null);
  const CLE = "encre-apparence";
  /* = --bg de chaque thème, pour la barre du téléphone (meta theme-color). */
  const FONDS = {
    encre: { sombre: "#0b0f17", clair: "#f5f3ee" },
  };

  /* Apparence partagée entre tous les sites d'un même domaine (1.4).
     data-encre-partage="super-nono.cc" sur <html> : le choix est aussi écrit
     dans un cookie posé sur tout le domaine, que chaque sous-domaine relit.
     Changer la couleur sur un site la change donc sur tous les autres. */
  function domainePartage() {
    const d = (h.dataset.encrePartage || "").trim().replace(/^\./, "").toLowerCase();
    const ici = location.hostname.toLowerCase();
    return d && (ici === d || ici.endsWith("." + d)) ? d : "";
  }
  function lireCookie() {
    const m = document.cookie.match(/(?:^|;\s*)encre-apparence=([^;]*)/);
    if (!m) return null;
    try { return JSON.parse(decodeURIComponent(m[1])) || null; } catch (_) { return null; }
  }
  function ecrireCookie(p) {
    const d = domainePartage();
    if (!d) return;
    const v = encodeURIComponent(JSON.stringify({ accent: p.accent, theme: p.theme, taille: p.taille,
      contraste: p.contraste, mouvement: p.mouvement, t: p.t || 0 }));
    document.cookie = `${CLE}=${v}; Domain=${d}; Path=/; Max-Age=63072000; SameSite=Lax`
      + (location.protocol === "https:" ? "; Secure" : "");
  }
  /* Le choix le plus récent entre cet appareil (localStorage) et le domaine (cookie). */
  function lireLocal() {
    let p = {};
    try { p = JSON.parse(localStorage.getItem(CLE) || "{}") || {}; } catch (_) { p = {}; }
    if (domainePartage()) {
      const c = lireCookie();
      if (c && (c.t || 0) >= (p.t || 0)) p = { ...p, ...c };
    }
    if (p.accent) p.accent = accentValide(p.accent) || undefined;
    return p;
  }
  function ecrireLocal(p) {
    try { localStorage.setItem(CLE, JSON.stringify(p)); } catch (_) { /* privé, quota */ }
    ecrireCookie(p);
  }

  const Apparence = {
    ACCENTS, THEMES, STYLES, CONFORT, CHOIX,
    /* Accent par défaut du site : data-accent-defaut sur <html> (lavande sinon). */
    defaut: { accent: ACCENTS.includes(h.dataset.accentDefaut) ? h.dataset.accentDefaut : "lavande", theme: "auto",
      style: STYLES.includes(h.dataset.styleDefaut) ? h.dataset.styleDefaut : "encre",
      taille: "normale", contraste: "normal", mouvement: "normal" },
    prefs: null,
    /* Optionnel : async (prefs, changement) => { … } pour enregistrer sur le
       compte (côté serveur). Une erreur annule le changement et l'affiche. */
    sauver: null,

    /* Ce que la page a posé sur <html> (le serveur, ou le petit script de
       <head> qui relit l'appareil), sinon ce que l'appareil a gardé. */
    lire() {
      const local = lireLocal();
      const serveur = "encrePrefs" in h.dataset;   // data-encre-prefs : le serveur décide
      const accent = accentValide(h.dataset.accent)
        || (!serveur && accentValide(local.accent)) || this.defaut.accent;
      let theme = "encreAuto" in h.dataset ? "auto"
        : h.dataset.theme === "dark" ? "sombre" : h.dataset.theme === "light" ? "clair" : null;
      if (!theme) theme = !serveur && THEMES.includes(local.theme) ? local.theme : this.defaut.theme;
      const style = STYLES.includes(h.dataset.style) ? h.dataset.style
        : (!serveur && STYLES.includes(local.style) ? local.style : this.defaut.style);
      const confort = {};
      Object.keys(CONFORT).forEach((cle) => {
        confort[cle] = confortValide(cle, h.dataset[cle])
          || (!serveur && confortValide(cle, local[cle])) || this.defaut[cle];
      });
      return { accent, theme, style, ...confort, t: serveur ? 0 : local.t || 0 };
    },

    appliquer(p = this.prefs) {
      h.dataset.accent = p.accent;
      // Confort : aucun attribut sur <html> pour la valeur par défaut.
      Object.keys(CONFORT).forEach((cle) => {
        if (p[cle] && p[cle] !== CONFORT[cle][0]) h.dataset[cle] = p[cle];
        else h.removeAttribute("data-" + cle);
      });
      /* Un seul style depuis la 1.2 : on efface un ancien « verre » gardé sur l'appareil. */
      p.style = "encre";
      h.removeAttribute("data-style");
      /* Automatique : data-theme suit quand même l'appareil (avec data-encre-auto),
         pour que des jetons sans requête média (tokens.css compilé) suivent aussi. */
      if (p.theme === "auto") {
        h.dataset.theme = appareilClair() ? "light" : "dark";
        h.dataset.encreAuto = "";
      } else {
        h.dataset.theme = p.theme === "clair" ? "light" : "dark";
        delete h.dataset.encreAuto;
      }
      // Couleur de la barre du téléphone : le fond du thème affiché.
      $$('meta[name="theme-color"]').forEach((m) => m.remove());
      const meta = (content, media) => {
        const m = document.createElement("meta");
        m.name = "theme-color";
        m.content = content;
        if (media) m.media = media;
        document.head.append(m);
      };
      const FOND = FONDS[p.style] || FONDS.encre;
      if (p.theme === "auto") {
        meta(FOND.sombre, "(prefers-color-scheme: dark)");
        meta(FOND.clair, "(prefers-color-scheme: light)");
      } else meta(FOND[p.theme]);
      this.marquer();
    },

    /* Change l'accent et/ou le thème :
       Encre.apparence.choisir({ accent: "or" }), choisir({ theme: "sombre" }). */
    async choisir(changement, { message = "Enregistré" } = {}) {
      const avant = { ...this.prefs };
      this.prefs = { ...this.prefs, ...changement, t: Date.now() };
      this.appliquer();
      ecrireLocal(this.prefs);
      try {
        if (typeof this.sauver === "function") await this.sauver({ ...this.prefs }, changement);
        if (message) toast(message);
        document.dispatchEvent(new CustomEvent("encre:apparence", { detail: { ...this.prefs } }));
      } catch (e) {
        this.prefs = avant;
        this.appliquer();
        ecrireLocal(avant);
        toastErr(e);
      }
    },

    /* Applique un choix venu d'ailleurs (compte gardé par le hub, autre site)
       sans le renvoyer : p = { accent, theme, t }. */
    recevoir(p) {
      if (!p) return false;
      const accent = accentValide(p.accent) || this.prefs.accent;
      const theme = THEMES.includes(p.theme) ? p.theme : this.prefs.theme;
      const confort = {};
      Object.keys(CONFORT).forEach((cle) => { confort[cle] = confortValide(cle, p[cle]) || this.prefs[cle]; });
      if (accent === this.prefs.accent && theme === this.prefs.theme
        && Object.keys(CONFORT).every((cle) => confort[cle] === this.prefs[cle])) {
        this.prefs.t = Math.max(this.prefs.t || 0, p.t || 0);
        ecrireLocal(this.prefs);
        return false;
      }
      this.prefs = { ...this.prefs, accent, theme, ...confort, t: p.t || Date.now() };
      this.appliquer();
      ecrireLocal(this.prefs);
      document.dispatchEvent(new CustomEvent("encre:apparence", { detail: { ...this.prefs } }));
      return true;
    },

    /* Allume la bonne pastille ([data-encre-accent]), le bon segment
       ([data-encre-theme]) et la bonne carte de style ([data-encre-style]). */
    marquer(racine = document) {
      if (!this.prefs) return;
      $$("[data-encre-accent] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.accent;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", on ? "true" : "false");
        b.tabIndex = on ? 0 : -1;
      });
      $$("[data-encre-theme] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.theme;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      $$("[data-encre-style] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.style;
        b.classList.toggle("on", on);
        b.setAttribute("aria-checked", on ? "true" : "false");
      });
      $$("[data-encre-taille] [data-v]", racine).forEach((b) => {
        const on = b.dataset.v === this.prefs.taille;
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      // Interrupteurs : <input type="checkbox" data-encre-interrupteur="contraste" data-oui="renforce">
      $$("[data-encre-interrupteur]", racine).forEach((c) => {
        c.checked = this.prefs[c.dataset.encreInterrupteur] === c.dataset.oui;
      });
    },

    brancher() {
      // Apparence partagée : en revenant sur l'onglet, reprendre un choix fait
      // entre-temps sur un autre site du domaine.
      const reprendre = () => {
        if (document.visibilityState !== "visible" || !domainePartage() || "encrePrefs" in h.dataset) return;
        const c = lireCookie();
        if (c && (c.t || 0) > (this.prefs.t || 0)) this.recevoir(c);
      };
      document.addEventListener("visibilitychange", reprendre);
      window.addEventListener("pageshow", reprendre);
      // Automatique : suit l'appareil s'il change pendant la visite (le soir…).
      try {
        matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
          if (this.prefs && this.prefs.theme === "auto") this.appliquer();
        });
      } catch (_) { /* très vieux navigateur : au prochain chargement */ }
      document.addEventListener("click", (e) => {
        const b = e.target.closest("[data-encre-accent] [data-v], [data-encre-theme] [data-v], [data-encre-style] [data-v], [data-encre-taille] [data-v]");
        if (!b) return;
        const cle = b.closest("[data-encre-accent]") ? "accent" : b.closest("[data-encre-style]") ? "style"
          : b.closest("[data-encre-taille]") ? "taille" : "theme";
        if (b.dataset.v !== this.prefs[cle]) this.choisir({ [cle]: b.dataset.v });
      });
      document.addEventListener("change", (e) => {
        const c = e.target.closest && e.target.closest("[data-encre-interrupteur]");
        if (!c || !CONFORT[c.dataset.encreInterrupteur]) return;
        const cle = c.dataset.encreInterrupteur;
        this.choisir({ [cle]: c.checked ? c.dataset.oui : (c.dataset.non || CONFORT[cle][0]) });
      });
      // Flèches du clavier dans les pastilles d'accent (groupe radio).
      document.addEventListener("keydown", (e) => {
        const groupe = e.target.closest && e.target.closest("[data-encre-accent]");
        if (!groupe || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) return;
        e.preventDefault();
        const bts = $$("[data-v]", groupe);
        const i = bts.findIndex((b) => b.dataset.v === this.prefs.accent);
        const j = (i + (e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1) + bts.length) % bts.length;
        bts[j].focus();
        bts[j].click();
      });
    },
  };

  /* ==================================== couches et bouton retour du téléphone */
  /* Chaque feuille, menu ou fenêtre ouverte ajoute une entrée à l'historique :
     le bouton retour du téléphone la referme au lieu de quitter le site.
     Fermer depuis l'écran (croix, voile, Échap) recule d'autant.
     data-encre-sans-retour sur <html> : pas d'historique (site qui a déjà
     son propre routeur, Next.js par exemple) ; les couches se ferment sur place. */
  const Couches = {
    pile: [],
    actif: false,
    _attente: [],
    _differes: [],
    apresPop: null,

    init() {
      if (this.actif || "encreSansRetour" in h.dataset) return;
      this.actif = true;
      const st = history.state && typeof history.state === "object" ? history.state : {};
      history.replaceState({ ...st, n: 0 }, "", location.href);
      addEventListener("popstate", (e) => this._pop(e));
    },
    get ouvertes() { return this.pile.length; },
    _niveau() { return (history.state && history.state.n) || 0; },

    /* vue : sous-page qui ne bloque pas le défilement et ne cache pas la barre. */
    /* croixSeule : fenêtre qui ne se ferme que par sa croix, ses boutons ou le
       bouton retour du téléphone, jamais par Échap ni un clic à côté (règle de Noë). */
    ouvrir(fermer, { url = null, el = null, vue = false, croixSeule = false } = {}) {
      const c = { n: null, fermer, url, el, vue, croixSeule, annule: false };
      this.pile.push(c);
      if (this.actif) {
        const pousser = () => {
          if (c.annule) return;
          c.n = this._niveau() + 1;
          history.pushState({ n: c.n }, "", c.url || location.href);
        };
        if (this._attente.length) this._differes.push(pousser); else pousser();
      }
      this._maj();
      return c;
    },

    /* Ferme une couche (et celles au-dessus) ; se résout une fois fermée. */
    fermer(c = this.pile[this.pile.length - 1]) {
      if (!c || !this.pile.includes(c)) return Promise.resolve();
      if (this._attente.length) {
        return new Promise((res) => this._differes.push(() => this.fermer(c).then(res)));
      }
      if (c.n === null) {
        c.annule = true;
        this._retirer(this.pile.indexOf(c));
        return Promise.resolve();
      }
      const pas = this._niveau() - c.n + 1;
      if (pas <= 0) {
        this._retirer(this.pile.indexOf(c));
        return Promise.resolve();
      }
      return new Promise((res) => { this._attente.push(res); history.go(-pas); });
    },
    fermerTout() { return this.pile.length ? this.fermer(this.pile[0]) : Promise.resolve(); },

    _retirer(i) {
      const parties = this.pile.splice(i);
      for (let k = parties.length - 1; k >= 0; k--) parties[k].fermer();
      this._maj();
    },
    _pop(e) {
      const n = (e.state && e.state.n) || 0;
      for (let i = this.pile.length - 1; i >= 0; i--) {
        const c = this.pile[i];
        if (c.n !== null && c.n > n) { this.pile.splice(i, 1); c.fermer(); }
      }
      this._maj();
      this._attente.splice(0).forEach((r) => r());
      this._differes.splice(0).forEach((f) => f());
      if (this.apresPop) this.apresPop(e);
    },
    _maj() {
      const ouvert = this.pile.some((c) => !c.vue);
      document.body.classList.toggle("overlay-ouvert", ouvert);
      document.body.classList.toggle("verrou", ouvert);
    },
  };

  /* ========================================== feuilles du bas, fenêtres */
  /* Sur téléphone, une feuille qui monte du bas ; à partir de 760 px, une
     fenêtre centrée. titre est du HTML : échappe-le (Encre.esc) s'il vient
     d'une saisie. Renvoie {el, corps, fermer()}.
     Règle de Noë (charte A7) : elle ne se ferme que par sa croix, ses boutons,
     en la tirant vers le bas par sa poignée, ou par le bouton retour du
     téléphone ; jamais par un clic à côté ni par Échap. */
  function feuille({ titre = "", html = "", large = false, classe = "", surFermer = null } = {}) {
    const voile = document.createElement("div");
    voile.className = "voile";
    const el = document.createElement("div");
    el.className = "feuille" + (large ? " large" : "") + (classe ? " " + classe : "");
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.tabIndex = -1;
    el.innerHTML = `<div class="grab" aria-hidden="true"></div><div class="feuille-t"><span class="tt">${titre}</span><span class="esp"></span>
        <button type="button" class="ib" data-fermer aria-label="Fermer">${ic("x")}</button></div>
      <div class="feuille-c">${html}</div>`;
    if (titre) el.setAttribute("aria-label", el.querySelector(".tt").textContent);
    const avant = document.activeElement;
    document.body.append(voile, el);
    let ferme = false;
    const retirer = () => {
      if (ferme) return;
      ferme = true;
      voile.classList.add("sort");
      el.classList.add("sort");
      setTimeout(() => { voile.remove(); el.remove(); }, 230);
      if (avant && avant.focus && document.contains(avant)) avant.focus({ preventScroll: true });
      if (surFermer) surFermer();
    };
    const couche = Couches.ouvrir(retirer, { el, croixSeule: true });
    const f = {
      el, corps: el.querySelector(".feuille-c"),
      fermer: () => (ferme ? Promise.resolve() : Couches.fermer(couche)),
      get ferme() { return ferme; },
    };
    el.addEventListener("click", (e) => { if (e.target.closest("[data-fermer]")) f.fermer(); });
    glisserPourFermer(el, () => f.fermer());
    setTimeout(() => {
      const cible = el.querySelector("[autofocus]") || (ecranLarge() ? el.querySelector("input:not([type=checkbox]), textarea") : null);
      (cible || el).focus({ preventScroll: true });
    }, 60);
    return f;
  }

  /* Tirer la feuille vers le bas (par sa poignée ou son titre) la referme. */
  function glisserPourFermer(el, fermer) {
    let y0 = null, dy = 0;
    el.addEventListener("pointerdown", (e) => {
      if (ecranLarge() || !e.target.closest(".grab, .feuille-t")) return;
      if (e.target.closest("button")) return;
      y0 = e.clientY; dy = 0;
      el.style.transition = "none";
    });
    el.addEventListener("pointermove", (e) => {
      if (y0 === null) return;
      dy = Math.max(0, e.clientY - y0);
      el.style.transform = `translateY(${dy}px)`;
    });
    const fin = () => {
      if (y0 === null) return;
      y0 = null;
      el.style.transition = "";
      el.style.transform = "";
      if (dy > 90) fermer();
    };
    el.addEventListener("pointerup", fin);
    el.addEventListener("pointercancel", fin);
  }

  /* Confirmation intégrée : jamais de confirm() du navigateur (il grise
     l'écran des apps installées sur iPhone). Se résout à true / false. */
  function confirmer(message, { ok = "Confirmer", danger = false, titre = "", detail = "" } = {}) {
    return new Promise((resolve) => {
      let rep = false;
      const f = feuille({
        titre: titre ? esc(titre) : "",
        html: `<div class="conf"><p class="msg"></p>${detail ? `<p class="muted petit det"></p>` : ""}
          <div class="bts"><button type="button" class="btn" data-non>Annuler</button>
          <button type="button" class="btn ${danger ? "dn plein" : "pri"}" data-oui></button></div></div>`,
        surFermer: () => resolve(rep),
      });
      f.el.querySelector(".msg").textContent = message;
      if (detail) f.el.querySelector(".det").textContent = detail;
      f.el.querySelector("[data-oui]").textContent = ok;
      f.el.addEventListener("click", (e) => {
        if (e.target.closest("[data-oui]")) { rep = true; f.fermer(); }
        else if (e.target.closest("[data-non]")) f.fermer();
      });
    });
  }

  /* Remplace prompt() : un champ dans une feuille. Se résout au texte, ou null. */
  function demander(titre, { label = "", valeur = "", placeholder = "", ok = "Valider" } = {}) {
    return new Promise((resolve) => {
      let rep = null;
      const f = feuille({
        titre: esc(titre),
        html: `<form class="form"><label class="lbl" for="encre-champ"></label>
          <input class="input" id="encre-champ" autocomplete="off" autofocus>
          <div class="conf"><div class="bts"><button type="button" class="btn" data-non>Annuler</button>
          <button type="submit" class="btn pri" data-oui></button></div></div></form>`,
        surFermer: () => resolve(rep),
      });
      const champ = f.el.querySelector("#encre-champ");
      f.el.querySelector(".lbl").textContent = label;
      if (!label) f.el.querySelector(".lbl").remove();
      champ.value = valeur;
      champ.placeholder = placeholder;
      f.el.querySelector("[data-oui]").textContent = ok;
      f.el.querySelector("form").addEventListener("submit", (e) => {
        e.preventDefault();
        const v = champ.value.trim();
        if (!v) { champ.focus(); return; }
        rep = v;
        f.fermer();
      });
      f.el.querySelector("[data-non]").addEventListener("click", () => f.fermer());
    });
  }

  /* Menu d'actions : menu flottant à côté du bouton sur ordinateur (souris),
     feuille du bas sur téléphone. elements = [{icone, texte, touche, danger,
     action}] ; null = séparateur. */
  let popOuverte = null;
  function menu(ancre, elements, { titre = "" } = {}) {
    if (popOuverte) popOuverte.fermer();
    const items = elements.filter(Boolean);
    const lancer = async (i, fermer) => {
      await fermer();
      const it = items[i];
      if (it && typeof it.action === "function") it.action();
    };
    if (!(ecranLarge() && pointeurFin())) {
      const f = feuille({
        titre: titre ? esc(titre) : "",
        html: elements.map((it) => it === null ? "" : `<button type="button" class="q-ext${it.danger ? " dn" : ""}" data-i="${items.indexOf(it)}">${ic(it.icone || "dot")}<span>${esc(it.texte)}</span></button>`).join(""),
      });
      f.el.addEventListener("click", (e) => {
        const b = e.target.closest("[data-i]");
        if (b) lancer(Number(b.dataset.i), f.fermer);
      });
      return f;
    }
    const el = document.createElement("div");
    el.className = "pop";
    el.setAttribute("role", "menu");
    if (titre) el.setAttribute("aria-label", titre);
    el.innerHTML = (titre ? `<div class="pop-t">${esc(titre)}</div>` : "") + elements.map((it) => it === null ? '<div class="msep"></div>'
      : `<button type="button" class="mi${it.danger ? " dn" : ""}" role="menuitem" data-i="${items.indexOf(it)}">${ic(it.icone || "dot")}<span>${esc(it.texte)}</span>${it.touche ? `<span class="k">${esc(it.touche)}</span>` : ""}</button>`).join("");
    document.body.append(el);
    const r = ancre.getBoundingClientRect();
    const x = r.right - el.offsetWidth, y = r.bottom + 6;
    el.style.left = `${Math.max(8, Math.min(x, innerWidth - el.offsetWidth - 8))}px`;
    el.style.top = `${Math.max(8, y + el.offsetHeight > innerHeight - 8 ? r.top - el.offsetHeight - 6 : y)}px`;
    const avant = document.activeElement;
    let ferme = false;
    const dehors = (e) => { if (!el.contains(e.target)) p.fermer(); };
    const retirer = () => {
      if (ferme) return;
      ferme = true;
      el.remove();
      document.removeEventListener("pointerdown", dehors, true);
      if (popOuverte === p) popOuverte = null;
      if (avant && avant.focus && document.contains(avant)) avant.focus({ preventScroll: true });
    };
    const couche = Couches.ouvrir(retirer, { el });
    const p = { el, fermer: () => (ferme ? Promise.resolve() : Couches.fermer(couche)) };
    popOuverte = p;
    setTimeout(() => document.addEventListener("pointerdown", dehors, true), 0);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-i]");
      if (b) lancer(Number(b.dataset.i), p.fermer);
    });
    el.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault();
      const bts = $$(".mi", el);
      const i = bts.indexOf(document.activeElement);
      bts[(i + (e.key === "ArrowDown" ? 1 : -1) + bts.length) % bts.length].focus();
    });
    setTimeout(() => { const b = el.querySelector(".mi"); if (b) b.focus({ preventScroll: true }); }, 0);
    return p;
  }

  /* ========================================= messages avec « Annuler » */
  /* toast(texte, {annuler: async () => {…}, apres, erreur, duree}) :
     « Annuler » reste 5 s avec une petite barre qui se vide ; il appelle
     annuler(), puis apres() pour remettre l'écran à jour. */
  function zoneToasts() {
    let z = $("#toasts");
    if (!z) {
      z = document.createElement("div");
      z.className = "toasts";
      z.id = "toasts";
      z.setAttribute("aria-live", "polite");
      document.body.append(z);
    }
    return z;
  }
  /* action = { texte: "Recharger", faire: () => … } : un bouton d'action (1.4) ;
     duree = Infinity le garde jusqu'au clic. */
  function toast(message, { annuler = null, erreur = false, apres = null, duree = 0, action = null } = {}) {
    const zone = zoneToasts();
    const el = document.createElement("div");
    el.className = "toast" + (erreur ? " err" : "");
    el.setAttribute("role", erreur ? "alert" : "status");
    el.innerHTML = `${ic(erreur ? "alert" : "check")}<span class="tx"></span>`;
    el.querySelector(".tx").textContent = message;
    let fini = false;
    const fermer = () => {
      if (fini) return;
      fini = true;
      el.classList.add("sort");
      setTimeout(() => el.remove(), 220);
    };
    if (typeof annuler === "function") {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "a";
      b.textContent = "Annuler";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          await annuler();
          fermer();
          toast("Annulé");
          if (apres) apres();
        } catch (e) { fermer(); toastErr(e); }
      });
      el.append(b);
      el.insertAdjacentHTML("beforeend", `<span class="tm"><i></i></span>`);
    }
    if (action && typeof action.faire === "function") {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "a";
      b.textContent = action.texte || "OK";
      b.addEventListener("click", () => { fermer(); action.faire(); });
      el.append(b);
    }
    while (zone.children.length >= 3) zone.firstElementChild.remove();
    zone.append(el);
    if (duree !== Infinity) setTimeout(fermer, duree || (annuler ? 5000 : erreur ? 4500 : 2600));
    return { fermer };
  }
  const toastErr = (e) => toast(e && e.message ? e.message : String(e), { erreur: true });

  /* Un bouton à la fois : grisé + roue qui tourne jusqu'à la réponse ; un
     double appui ne renvoie pas la requête. occupe(bouton, async () => …). */
  async function occupe(btn, fn) {
    if (btn && btn.dataset.occupe) return undefined;
    if (btn) {
      btn.dataset.occupe = "1";
      btn.classList.add("occupe");
      btn.setAttribute("aria-busy", "true");
    }
    try { return await fn(); }
    finally {
      if (btn) {
        delete btn.dataset.occupe;
        btn.classList.remove("occupe");
        btn.removeAttribute("aria-busy");
      }
    }
  }

  /* ========================================================= bulles « ? » */
  /* <button type="button" class="q" data-t="Titre" data-d="Explication">?</button>
     ou data-q="cle" avec Encre.bulles.cle = {t, d, pre, k, ex} (data-pre et data-k marchent aussi en attributs).
     Charte A6 : sur ordinateur, une bulle sous le « ? » qui suit la page quand
     elle défile ; sur téléphone, une feuille qui monte du bas. Elle ne se ferme
     que par sa croix ou en retouchant le « ? » (ouvrir un autre « ? » la ferme). */
  const BULLES = {};
  let bulleOuverte = null;
  function fermerBulle() {
    if (!bulleOuverte) return;
    const b = bulleOuverte;
    bulleOuverte = null;
    b.q.setAttribute("aria-expanded", "false");
    if (b.feuille) b.feuille.fermer(); else b.el.remove();
  }
  function contenuBulle(info) {
    return (info.d ? `<div>${esc(info.d)}</div>` : "")
      + (info.pre ? `<div class="k">${esc(info.k || "Le calcul")}</div><pre>${esc(info.pre)}</pre>` : "")
      + (info.ex ? `<div class="k">Exemple</div><div>${esc(info.ex)}</div>` : "");
  }
  function placerBulle() {
    if (!bulleOuverte || bulleOuverte.feuille) return;
    const { el, q } = bulleOuverte;
    const r = q.getBoundingClientRect();
    const w = el.offsetWidth, ht = el.offsetHeight;
    const x = Math.min(Math.max(12, r.left + r.width / 2 - w / 2), innerWidth - w - 12);
    let y = r.bottom + 8;
    if (y + ht > innerHeight - 12) y = Math.max(12, r.top - ht - 8);
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
  }
  function ouvrirBulle(q) {
    const deja = bulleOuverte && bulleOuverte.q === q;
    fermerBulle();
    if (deja) return;
    const info = BULLES[q.dataset.q] || { t: q.dataset.t || "", d: q.dataset.d || "", ex: q.dataset.ex || "",
      pre: q.dataset.pre || "", k: q.dataset.k || "" };
    q.setAttribute("aria-expanded", "true");
    if (!ecranLarge()) {
      const b = { q, feuille: null };
      bulleOuverte = b;
      b.feuille = feuille({ titre: esc(info.t || "Aide"), html: `<div class="bulle-f">${contenuBulle(info)}</div>`,
        surFermer: () => { if (bulleOuverte === b) { bulleOuverte = null; q.setAttribute("aria-expanded", "false"); } } });
      return;
    }
    const el = document.createElement("div");
    el.className = "bulle";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", info.t || "Aide");
    el.innerHTML = `<button type="button" class="ib bulle-x" aria-label="Fermer">${ic("x", "s16")}</button>`
      + (info.t ? `<b>${esc(info.t)}</b>` : "") + contenuBulle(info);
    el.querySelector(".bulle-x").addEventListener("click", fermerBulle);
    document.body.append(el);
    bulleOuverte = { el, q };
    placerBulle();
  }

  /* ========================================= saisie pas enregistrée (A11) */
  /* Encre.saisie.suivre(form, { enregistrer }) sur toute page qui modifie quelque chose :
     - dès qu'un champ change, la barre .barre-enreg (Annuler / Enregistrer) apparaît ;
     - Ctrl+S (⌘ S) enregistre ;
     - quitter la page avec des changements demande confirmation au navigateur ;
     - la page n'est jamais rechargée toute seule tant que c'est pas enregistré.
     enregistrer : async () => { … } ; après succès, la saisie redevient « propre ».
     Encre.saisie.propre(form) après un enregistrement fait autrement. */
  const Saisie = {
    forms: new Map(),
    suivre(form, { enregistrer = null, barre = null } = {}) {
      if (!form || this.forms.has(form)) return;
      const etat = { sale: false, enregistrer, barre: barre || form.querySelector(".barre-enreg") };
      this.forms.set(form, etat);
      const marquer = () => { etat.sale = true; this._maj(form); };
      form.addEventListener("input", marquer);
      form.addEventListener("change", marquer);
      if (enregistrer) form.addEventListener("submit", (e) => { e.preventDefault(); this.enregistrer(form); });
      form.addEventListener("reset", () => setTimeout(() => this.propre(form), 0));
      this._maj(form);
    },
    async enregistrer(form) {
      const etat = this.forms.get(form);
      if (!etat || !etat.enregistrer) return;
      const bouton = etat.barre && etat.barre.querySelector("[data-enregistrer], [type=submit]");
      const faire = async () => { await etat.enregistrer(); this.propre(form); };
      try { if (bouton) await occupe(bouton, faire); else await faire(); }
      catch (err) { toastErr(err); }
    },
    propre(form) { const etat = this.forms.get(form); if (etat) { etat.sale = false; this._maj(form); } },
    modifiee() { for (const e of this.forms.values()) if (e.sale) return true; return false; },
    _maj(form) {
      const etat = this.forms.get(form);
      if (etat.barre) etat.barre.hidden = !etat.sale;
      document.body.classList.toggle("saisie-en-cours", this.modifiee());
    },
  };
  addEventListener("beforeunload", (e) => { if (Saisie.modifiee()) { e.preventDefault(); e.returnValue = ""; } });
  addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== "s") return;
    const form = [...Saisie.forms.keys()].find((f) => Saisie.forms.get(f).sale && document.contains(f));
    if (!form) return;
    e.preventDefault();
    Saisie.enregistrer(form);
  });

  /* ================================================================ divers */
  async function copier(texte, btn) {
    try {
      await navigator.clipboard.writeText(texte);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = texte;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;opacity:0;top:0;left:0";
      document.body.append(ta);
      ta.select();
      try { document.execCommand("copy"); } catch (__) { /* rien de plus à faire */ }
      ta.remove();
    }
    if (btn) {
      const avant = btn.innerHTML;
      btn.innerHTML = `${ic("check", "s16")}Copié`;
      setTimeout(() => { btn.innerHTML = avant; }, 1800);
    }
  }

  /* Rejoue l'apparition en cascade des enfants d'un conteneur. */
  function animerEntree(el) {
    if (!el) return;
    el.classList.remove("anim-in");
    void el.offsetWidth;
    el.classList.add("anim-in");
  }

  /* Appui long (doigt ou stylet) : surAppui(el) après ~0,5 s sans bouger ;
     le clic qui suit est avalé. À la souris : clic droit ou bouton « ⋯ ». */
  let dernierPointeur = "mouse";
  addEventListener("pointerdown", (e) => { dernierPointeur = e.pointerType || "mouse"; }, true);
  function appuiLong(racine, selecteur, surAppui, { delai = 480 } = {}) {
    let t = null, x0 = 0, y0 = 0, declenche = false;
    const annuler = () => { clearTimeout(t); t = null; };
    racine.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.pointerType === "mouse") return;
      const el = e.target.closest(selecteur);
      if (!el || !racine.contains(el) || e.target.closest("button, a, input, .ck")) return;
      x0 = e.clientX; y0 = e.clientY; declenche = false;
      annuler();
      t = setTimeout(() => { t = null; declenche = true; vibrer(12); surAppui(el, e); }, delai);
    });
    racine.addEventListener("pointermove", (e) => {
      if (t && (Math.abs(e.clientX - x0) > 9 || Math.abs(e.clientY - y0) > 9)) annuler();
    }, { passive: true });
    racine.addEventListener("pointerup", annuler);
    racine.addEventListener("pointercancel", annuler);
    racine.addEventListener("scroll", annuler, { passive: true, capture: true });
    racine.addEventListener("click", (e) => {
      if (declenche) { e.preventDefault(); e.stopPropagation(); declenche = false; }
    }, true);
    racine.addEventListener("contextmenu", (e) => {
      if (dernierPointeur === "touch" && e.target.closest(selecteur)) e.preventDefault();
    });
  }

  /* ================================================ recherche rapide (Ctrl K) */
  /* Ctrl K (⌘ K), « / » ou un bouton [data-encre-recherche] l'ouvrent.
     Encre.recherche.raccourcis = [{ titre, sous, icone, mots, href | action }] :
       pages et actions du site, filtrées pendant la frappe.
     Encre.recherche.chercher = async (texte, { signal }) =>
       [{ groupe, titre, sous, icone, href | action }] : résultats du site (facultatif). */
  const sansAccents = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const enSaisie = (el) => !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));

  const Recherche = {
    raccourcis: [],
    chercher: null,
    placeholder: "Une page, un réglage…",
    ouverte: null,
    get active() { return this.raccourcis.length > 0 || typeof this.chercher === "function"; },

    ouvrir(texte = "") {
      if (this.ouverte) { this.ouverte.champ.focus(); return this.ouverte; }
      const voile = document.createElement("div");
      voile.className = "voile flou";
      const el = document.createElement("div");
      el.className = "palette";
      el.setAttribute("role", "dialog");
      el.setAttribute("aria-modal", "true");
      el.setAttribute("aria-label", "Rechercher");
      el.innerHTML = `<label class="champ">${ic("search", "s18")}
          <input type="search" autocomplete="off" enterkeyhint="search" aria-label="Rechercher"
            aria-controls="encre-res" aria-autocomplete="list">
          <button type="button" class="kbd" data-fermer>${pointeurFin() ? "Échap" : "Annuler"}</button></label>
        <div class="res-p" id="encre-res" role="listbox"></div>
        <div class="pal-pied"><span><span class="kbd">↑</span> <span class="kbd">↓</span> choisir</span>
          <span><span class="kbd">Entrée</span> ouvrir</span><span><span class="kbd">Échap</span> fermer</span></div>`;
      document.body.append(voile, el);
      const champ = el.querySelector("input");
      const res = el.querySelector(".res-p");
      champ.placeholder = this.placeholder;
      const avant = document.activeElement;
      let items = [], sel = 0, seq = 0, ctrl = null, minuteur = null, ferme = false;
      const retirer = () => {
        if (ferme) return;
        ferme = true;
        if (ctrl) ctrl.abort();
        clearTimeout(minuteur);
        voile.remove();
        el.remove();
        this.ouverte = null;
        if (avant && avant.focus && document.contains(avant)) avant.focus({ preventScroll: true });
      };
      const couche = Couches.ouvrir(retirer, { el });
      const fermer = () => (ferme ? Promise.resolve() : Couches.fermer(couche));
      voile.addEventListener("click", fermer);
      el.querySelector("[data-fermer]").addEventListener("click", fermer);

      const rendre = (groupes) => {
        items = [];
        let html = "";
        for (const g of groupes) {
          if (!g.items.length) continue;
          html += `<div class="pal-g">${ic(g.icone || "dot", "s16")}${esc(g.titre)}</div>`;
          for (const it of g.items) {
            const i = items.push(it) - 1;
            html += `<button type="button" class="pal-it${i === sel ? " on" : ""}" role="option" data-i="${i}">
              <span class="ico">${ic(it.icone || "arrow", "s18")}</span>
              <span class="tx"><b>${esc(it.titre)}</b>${it.sous ? `<span>${esc(it.sous)}</span>` : ""}</span></button>`;
          }
        }
        if (sel >= items.length) sel = 0;
        const q = champ.value.trim();
        res.innerHTML = html || (q ? `<p class="muted petit" style="padding: 12px 10px">Rien trouvé pour « ${esc(q)} ».</p>` : "");
      };
      const majSel = () => {
        $$(".pal-it", res).forEach((b) => b.classList.toggle("on", Number(b.dataset.i) === sel));
        const b = res.querySelector(`.pal-it[data-i="${sel}"]`);
        if (b) b.scrollIntoView({ block: "nearest" });
      };
      const chercher = async () => {
        const q = champ.value.trim();
        const nq = sansAccents(q);
        const mien = ++seq;
        if (ctrl) ctrl.abort();
        const rac = this.raccourcis.filter((r) => !nq || sansAccents(`${r.titre} ${r.sous || ""} ${r.mots || ""}`).includes(nq))
          .slice(0, nq ? 6 : 8);
        const groupes = [{ titre: "Raccourcis", icone: "zap", items: rac }];
        sel = 0;
        rendre(groupes);
        if (!q || typeof this.chercher !== "function") return;
        ctrl = new AbortController();
        try {
          const trouves = (await this.chercher(q, { signal: ctrl.signal })) || [];
          if (mien !== seq || ferme) return;
          const parGroupe = new Map();
          for (const t of trouves) {
            const nom = t.groupe || "Résultats";
            if (!parGroupe.has(nom)) parGroupe.set(nom, { titre: nom, icone: t.iconeGroupe || "search", items: [] });
            parGroupe.get(nom).items.push(t);
          }
          rendre([...parGroupe.values(), ...groupes]);
        } catch (e) {
          if (e.name !== "AbortError" && mien === seq) toastErr(e);
        }
      };
      const lancer = async (i) => {
        const it = items[i];
        if (!it) return;
        await fermer();
        if (typeof it.action === "function") it.action();
        else if (it.href && it.href.startsWith("#")) Nav.aller(it.href);
        else if (it.href) location.href = it.href;
      };
      res.addEventListener("click", (e) => {
        const b = e.target.closest(".pal-it");
        if (b) lancer(Number(b.dataset.i));
      });
      res.addEventListener("pointermove", (e) => {
        const b = e.target.closest(".pal-it");
        if (b && Number(b.dataset.i) !== sel) { sel = Number(b.dataset.i); majSel(); }
      });
      champ.addEventListener("input", () => { clearTimeout(minuteur); minuteur = setTimeout(chercher, 180); });
      champ.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          if (!items.length) return;
          sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
          majSel();
        } else if (e.key === "Enter") {
          e.preventDefault();
          lancer(sel);
        }
      });
      champ.value = texte;
      chercher();
      setTimeout(() => champ.focus(), 30);
      this.ouverte = { el, champ, fermer };
      return this.ouverte;
    },
  };

  /* ============================================================ navigation */
  const Nav = {
    /* Page courante : data-page sur <body> (site à plusieurs pages), sinon
       le début de l'adresse après # (#reglages/compte → « reglages »). */
    page() {
      return document.body.dataset.page || decodeURIComponent(location.hash.slice(1).split("/")[0] || "");
    },
    /* Allume l'onglet et l'entrée du menu de gauche de la page courante.
       « Plus » s'allume pour une page qui n'a pas d'onglet à elle. */
    marquer(page = this.page()) {
      $$(".tab[data-page], .side-it[data-page]").forEach((a) => {
        const on = a.dataset.page === page;
        a.classList.toggle("on", on);
        if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
      });
      const plus = $(".tab[data-encre-plus]");
      if (plus) plus.classList.toggle("on", !!page && !$$(".tab[data-page]").some((a) => a.dataset.page === page));
    },
    /* Va vers #cible après avoir refermé feuilles et menus ouverts. */
    aller(cible) {
      return Couches.fermerTout().then(() => { location.hash = String(cible).replace(/^#/, ""); });
    },
    /* Feuille « Plus » : contenu du <template> nommé par data-encre-plus. */
    plus(btn) {
      const tpl = document.getElementById(btn.dataset.encrePlus || "encre-plus");
      if (!tpl) return null;
      return feuille({ titre: esc(btn.dataset.titre || "Plus"), html: tpl.innerHTML });
    },
  };

  /* ============================================================ démarrage */
  /* ======================================== page Paramètres commune (1.4) */
  /* <div class="reglages" data-encre-parametres> : la liste des sections à
     gauche (liens #section), les panneaux .reg-panneau[data-panneau] à droite.
     Sur téléphone, la liste puis le panneau ouvert en plein écran. L'adresse
     #section ouvre directement un panneau. Un bouton [data-encre-installer]
     installe le site comme appli quand le navigateur le propose, et
     [data-encre-installer-etat] dit où on en est. */
  const Parametres = {
    brancher(reg = $("[data-encre-parametres]")) {
      if (!reg || reg._encre) return;
      reg._encre = true;
      const panneaux = $$(".reg-panneau", reg).map((s) => s.dataset.panneau);
      const montrer = () => {
        const sous = decodeURIComponent(location.hash.slice(1));
        const choisi = panneaux.includes(sous) ? sous : null;
        reg.classList.toggle("detail", !!choisi);
        const montre = choisi || panneaux[0];
        $$(".reg-panneau", reg).forEach((s) => { s.hidden = s.dataset.panneau !== montre; });
        $$("[data-reg]", reg).forEach((a) => a.classList.toggle("on", a.dataset.reg === montre));
        if (choisi) scrollTo({ top: 0 });
      };
      addEventListener("hashchange", montrer);
      montrer();
      const retour = $(".reg-retour", reg);
      if (retour) retour.addEventListener("click", (e) => {
        e.preventDefault();
        history.replaceState(null, "", location.pathname + location.search);
        montrer();
      });
      // Recherche dans les paramètres : filtre les lignes de la liste.
      const champ = $("[data-encre-parametres-filtre]", reg);
      if (champ) champ.addEventListener("input", () => {
        const q = champ.value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
        $$(".reg-liste .li", reg).forEach((li) => {
          const t = li.textContent.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
          li.hidden = !!q && !t.includes(q);
        });
      });
      this.installation(reg);
    },

    installation(racine = document) {
      const bouton = $("[data-encre-installer]", racine);
      const etat = $("[data-encre-installer-etat]", racine);
      const nom = (bouton && bouton.dataset.encreInstaller) || "Le site";
      const dire = (t) => { if (etat) etat.textContent = t; };
      const installe = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
      const ios = /iphone|ipad|ipod/i.test(navigator.userAgent)
        || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      if (installe) dire(`${nom} est installé sur cet appareil.`);
      else if (ios) dire("Sur iPhone et iPad, l'installation se fait depuis Safari : touche Partager, puis « Sur l'écran d'accueil ».");
      let invite = Parametres._invite;
      const proposer = () => { if (bouton) bouton.hidden = false; dire(`Ton navigateur peut installer ${nom} : touche « Installer ».`); };
      if (invite) proposer();
      addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); invite = Parametres._invite = e; proposer(); });
      addEventListener("appinstalled", () => {
        invite = Parametres._invite = null;
        if (bouton) bouton.hidden = true;
        dire(`C'est installé : ${nom} a maintenant son icône.`);
      });
      if (bouton) bouton.addEventListener("click", async () => {
        if (!invite) return;
        invite.prompt();
        const choix = await invite.userChoice;
        invite = Parametres._invite = null;
        bouton.hidden = true;
        if (choix && choix.outcome === "accepted") dire(`C'est installé : ${nom} a maintenant son icône.`);
      });
    },
  };
  // Le navigateur peut proposer l'installation avant que la page soit prête.
  addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); Parametres._invite = e; });

  function demarrer() {
    if (Encre._demarre) return;
    Encre._demarre = true;
    Couches.init();
    Apparence.prefs = Apparence.lire();
    Apparence.appliquer();
    Apparence.brancher();
    Parametres.brancher();
    Nav.marquer();
    addEventListener("hashchange", () => Nav.marquer());

    // Barre du haut : un trait apparaît dès qu'on défile.
    const top = $(".top");
    if (top) {
      const maj = () => top.classList.toggle("ombre", scrollY > 4);
      addEventListener("scroll", maj, { passive: true });
      maj();
    }

    document.addEventListener("click", (e) => {
      // Bulles « ? » (avant tout le reste).
      const q = e.target.closest(".q");
      if (q) { e.preventDefault(); ouvrirBulle(q); return; }
      // Bouton de recherche (menu de gauche, barre du haut…).
      const r = e.target.closest("[data-encre-recherche]");
      if (r && Recherche.active) { e.preventDefault(); Recherche.ouvrir(); return; }
      // Onglet « Plus ».
      const plus = e.target.closest("[data-encre-plus]");
      if (plus) { e.preventDefault(); Nav.plus(plus); return; }
      // Un lien touché dans une feuille ouverte : on referme d'abord, pour que
      // le bouton retour ne rouvre pas la feuille (#page, ou autre page du site).
      const a = e.target.closest("a[href]");
      if (!a || !Couches.ouvertes || e.defaultPrevented || a.target || a.hasAttribute("download")
        || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const href = a.getAttribute("href");
      if (href.startsWith("#")) {
        if (href.length > 1) { e.preventDefault(); Nav.aller(href); }
      } else if (a.origin === location.origin) {
        e.preventDefault();
        Couches.fermerTout().then(() => { location.href = a.href; });
      }
    });
    addEventListener("scroll", placerBulle, { passive: true, capture: true });
    addEventListener("resize", placerBulle);

    // Ctrl K (⌘ K) ouvre ou ferme la recherche ; « / » l'ouvre hors d'un champ.
    addEventListener("keydown", (e) => {
      if (!Recherche.active) return;
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (Recherche.ouverte) Recherche.ouverte.fermer(); else Recherche.ouvrir();
      } else if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !enSaisie(document.activeElement)
        && !Couches.pile.some((c) => !c.vue)) {
        e.preventDefault();
        Recherche.ouvrir();
      }
    });

    // Échap ferme la bulle, sinon la couche du dessus.
    addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const dessus = Couches.pile[Couches.pile.length - 1];
      if (dessus && !dessus.croixSeule && !e.defaultPrevented) { e.preventDefault(); Couches.fermer(); }
    });
  }

  Object.assign(Encre, {
    version: "1.5",
    sprite: Encre.sprite ?? (h.dataset.encreSprite || ""),
    $, $$, ic, esc, vibrer, ecranOrdi, ecranLarge, pointeurFin,
    apparence: Apparence, parametres: Parametres, nav: Nav, recherche: Recherche, Couches, saisie: Saisie,
    feuille, confirmer, demander, menu, toast, toastErr, occupe,
    bulles: BULLES, ouvrirBulle, fermerBulle,
    copier, animerEntree, appuiLong, demarrer,
  });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();

;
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

;
/* =========================================================================
   Interface commune v1 — démarrage sur un site (fin de commun.js).

   - lit le contrat du site (/api/commun/contrat) : nom, version, modules, sections ;
   - dessine la page Paramètres là où la page a mis <div data-commun-parametres></div> ;
   - le logo ouvre « Mes sites » (2.6) ;
   - bandeau de maintenance ;
   - apparence gardée sur le compte (relais du site vers la Passerelle) ;
   - rechargement sans perte (1.2) : quand l'interface commune ou le site changent,
     la page se recharge toute seule si rien n'est en cours, sinon elle propose « Recharger ».
   ========================================================================= */
(() => {
  "use strict";
  const C = window.Commun, E = window.Encre;
  if (!C || !E) return;
  const VERSION_COMMUNE = "v1";
  const CLES = ["accent", "theme", "taille", "contraste", "mouvement"];

  /* ------------------------------------------------ apparence sur le compte */
  async function apparence(k) {
    const A = E.apparence;
    if (!A || !A.prefs || !k.moi || !k.moi.email || !(k.modules.apparence || {}).actif) return;
    const garder = (p) => Object.fromEntries(CLES.filter((x) => p[x]).map((x) => [x, p[x]]));
    let envoye = 0;
    const envoyer = async (p) => {
      if (!p.t || p.t <= envoye) return;
      envoye = p.t;
      try { await C.api("PUT", "/api/commun/apparence", { ...garder(p), t: p.t }); } catch (e) { /* l'appareil garde le choix */ }
    };
    document.addEventListener("encre:apparence", (e) => envoyer(e.detail));
    try {
      const compte = (await C.api("GET", "/api/commun/apparence")).apparence;
      if (compte && (compte.t || 0) > (A.prefs.t || 0)) { envoye = compte.t; A.recevoir(compte); }
      else if ((A.prefs.t || 0) > ((compte && compte.t) || 0)) envoyer(A.prefs);
    } catch (e) { /* Passerelle injoignable : le choix de l'appareil reste */ }
  }

  /* ------------------------------------------------ rechargement sans perte */
  const Veille = {
    empreinte: null, version: null, propose: false,
    /* Quelque chose est en cours : saisie pas enregistrée, fenêtre ouverte, champ actif, envoi. */
    occupe() {
      const a = document.activeElement;
      return (E.saisie && E.saisie.modifiee && E.saisie.modifiee())
        || (E.Couches && E.Couches.pile && E.Couches.pile.length > 0)
        || (a && (a.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) && a.type !== "search")
        || (C.occupe || 0) > 0;
    },
    async lire() {
      let e = null, v = null;
      try {
        const r = await fetch(`/commun/${VERSION_COMMUNE}/manifeste.json`, { cache: "no-store", credentials: "same-origin" });
        if (r.ok) e = (await r.json()).empreinte || null;
      } catch (x) { /* hors ligne */ }
      try {
        const r = await fetch("/api/commun/version", { cache: "no-store", credentials: "same-origin", headers: { Accept: "application/json" } });
        // La version du site, et l'empreinte de ses modules (un module allumé ou coupé recharge aussi la page).
        if (r.ok) { const j = await r.json(); v = j.version ? `${j.version}|${j.etat || ""}` : null; }
      } catch (x) { /* hors ligne */ }
      return { e, v };
    },
    async verifier() {
      if (document.hidden || this.propose) return;
      const { e, v } = await this.lire();
      if (this.empreinte === null) { this.empreinte = e; this.version = v; return; }
      const change = (e && this.empreinte && e !== this.empreinte) || (v && this.version && v !== this.version);
      if (!change) return;
      if (!this.occupe()) { location.reload(); return; }
      this.propose = true;
      C.bandeau("recharger", { ton: "info", html: "<b>Une nouvelle version est prête.</b> Recharge quand tu as fini.",
        action: { texte: "Recharger", fn: () => location.reload() } });
    },
    demarrer() {
      this.verifier();
      setInterval(() => this.verifier(), 15000);
      document.addEventListener("visibilitychange", () => { if (!document.hidden) this.verifier(); });
    },
  };
  C.veille = Veille;

  /* ------------------------------------------------ démarrage */
  /* Le logo de la Passerelle là où la page a mis [data-commun-marque] (marque.json, publié par le hub). */
  async function marque() {
    const zones = E.$$("[data-commun-marque]");
    if (!zones.length) return;
    try {
      const m = await (await fetch(`/commun/${VERSION_COMMUNE}/marque.json`, { credentials: "same-origin" })).json();
      zones.forEach((z) => {
        z.innerHTML = `<span class="marque" aria-hidden="true">${E.esc(m.lettre)}</span><span class="wm">${E.esc(m.mots[0])}${m.mots[1] ? `<b>${E.esc(m.mots[1])}</b>` : ""}</span>`;
        z.setAttribute("aria-label", `${m.nom} : mes sites`);
      });
    } catch (e) { /* le logo reste vide, le lanceur marche quand même */ }
  }

  async function demarrer() {
    marque();
    C.lanceur.brancher(C.sourceSite);
    C.tache.reprendre();   // une mise à jour suivie avant le rechargement : sa pastille revient
    Veille.demarrer();
    if ("serviceWorker" in navigator && location.protocol === "https:") {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
    const zone = document.querySelector("[data-commun-parametres]");
    let k = null;
    try {
      k = zone ? await C.parametres(zone, C.sourceSite) : await C.sourceSite.contrat();
    } catch (e) { /* le site garde son affichage */ }
    if (!k) return;
    C.contrat = k;
    document.documentElement.dataset.communSite = (k.site && k.site.id) || "";
    const mt = k.maintenance || {};
    if (mt.actif && (k.modules.maintenance || {}).actif !== false) {
      C.bandeau("maintenance", { ton: "maintenance",
        html: `<b>Maintenance en cours.</b> ${E.esc(mt.message || "")} Tu vois le site parce que tu es admin ; les autres voient une page d'attente.` });
    }
    apparence(k);
    document.dispatchEvent(new CustomEvent("commun:pret", { detail: k }));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", demarrer);
  else demarrer();
})();
