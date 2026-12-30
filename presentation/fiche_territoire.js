// Scripts des fiches de territoire (fiche courte et dossier complet), communs à toutes les fiches : chaque page ne
// garde que ses propres valeurs dans UC_FICHE (gabarits/fiche_territoire.html), pour le poids du site
// (docs/plan_poids_site_2026-11-29.md, 5 décembre 2026).
(function (F) {
// le bouton PDF de la fiche courte mène ici (#imprimer) : le PDF de la fiche s'imprime depuis le dossier complet (notes de
// la structure validée le 26 novembre 2026, 3 bis), une fois la page, ses polices et ses réglettes en place
if (F.complet) (function () {
  if (location.hash !== "#imprimer") return;
  try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {}
  function imprimer() { setTimeout(function () { window.print(); }, 300); }
  function pret() { if (document.fonts && document.fonts.ready) document.fonts.ready.then(imprimer); else imprimer(); }
  if (document.readyState === "complete") pret(); else addEventListener("load", pret);
})();
(function () {
  // une commune hors intercommunalité (code en C, Ouessant) est elle-même le territoire de la fiche : pas de « fait partie de »
  var m = /[?&]commune=(\w{5})/.exec(location.search); if (!m || F.horsEpci) return;
  var n = /[?&]nom=([^&]+)/.exec(location.search), nm = n ? decodeURIComponent(n[1]).replace(/[<>&"]/g, "") : "Votre commune";
  // un arrondissement de Lyon ou de Marseille est dans sa commune ; une grande commune n'est pas « trop petite »
  // (relecture indépendante du 9 novembre 2026)
  var a = /[?&]arr=([^&]+)/.exec(location.search), arr = a ? decodeURIComponent(a[1]).replace(/[<>&"]/g, "") : "";
  var grande = /[?&]grande=1/.test(location.search);
  document.getElementById("ctx-commune").innerHTML = '<p class="contexte-commune">' + (arr ? "<strong>" + arr + "</strong> est dans la commune de " + nm + ", qui fait" : "<strong>" + nm + "</strong> fait") +
    " partie de " + F.nomArticle + ". Les chiffres sont publiés pour l'intercommunalité" + (grande ? "." : ", la commune seule est trop petite pour la plupart des professions.") + "</p>";
})();
// Au téléphone, les bandes s'ouvrent au toucher, sauf la santé mentale ; titre, comptage et synthèse restent visibles.
// Décidé à la largeur réelle, et refait quand elle franchit 760 px : une page ouverte étroite puis élargie retrouve
// les volets ouverts de l'ordinateur (relecture des fiches construites du 1er novembre 2026, mineur 7).
(function () {
  var mq = matchMedia("(max-width:760px)"),
      ds = [].slice.call(document.querySelectorAll(".fiche .bande.dom:not([data-ouvert-tel]) > details.dom-corps, .fiche details.pli-tel"));
  ds.forEach(function (d) { d.dataset.ouvertOrdi = d.open ? "1" : ""; });
  function regler() { ds.forEach(function (d) { d.open = mq.matches ? false : d.dataset.ouvertOrdi === "1"; }); }
  if (mq.matches) regler();
  if (mq.addEventListener) mq.addEventListener("change", regler);
})();
// Sur papier, la fiche telle qu'elle s'ouvre sur ordinateur (domaines de l'offre et du recours, tableaux), plus ce que le
// lecteur a ouvert ; elle se referme ensuite comme il l'avait laissée. Le reste est en ligne, à l'adresse de chaque page.
(function () { var o = []; var p = function () { return document.querySelectorAll(".fiche .bande.dom:not(.replie) > details.dom-corps, .fiche details.pli-tel"); };
  addEventListener("beforeprint", function () { o = []; p().forEach(function (x) { o.push(x.open); x.open = true; }); });
  addEventListener("afterprint", function () { p().forEach(function (x, k) { x.open = !!o[k]; }); }); })();
// Barre des domaines : le domaine lu est marqué, et la barre défile pour le montrer.
(function () {
  var bar = document.querySelector(".fiche .barre-dom"); if (!bar) return;
  var liens = [].slice.call(bar.querySelectorAll("a")), cibles = liens.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); });
  var dernier = -1;
  function maj() { var k = 0; cibles.forEach(function (c, i) { if (c && c.getBoundingClientRect().top < 120) k = i; });
    if (k === dernier) return; dernier = k;
    liens.forEach(function (a, i) { if (i === k) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
    var a = liens[k], inn = bar.firstElementChild; if (a && inn.scrollWidth > inn.clientWidth) inn.scrollLeft = a.offsetLeft - 16; }
  addEventListener("scroll", maj, { passive: true }); maj();
  // un saut vers une bande fermée l'ouvre
  liens.forEach(function (a) { a.addEventListener("click", function () { var c = document.getElementById(a.getAttribute("href").slice(1));
    var d = c && c.querySelector(":scope > details.dom-corps"); if (d) d.open = true; }); });
})();
// Carte des départements d'une région : le nom et la valeur du département survolé ou atteint au clavier.
(function () {
  var c = document.querySelector(".fiche .region-deps"), p = document.querySelector(".fiche .carte-nom"); if (!c || !p) return;
  var t0 = p.textContent;
  c.querySelectorAll("a").forEach(function (a) {
    var dire = function () { p.textContent = a.getAttribute("aria-label") + "."; };
    a.addEventListener("mouseenter", dire); a.addEventListener("focus", dire);
    a.addEventListener("mouseleave", function () { p.textContent = t0; }); });
})();
// Légende des réglettes : dans la colonne la plus courte du tableau de bord, pour que les deux finissent ensemble ;
// au téléphone, sous l'introduction de « En bref », avant la première réglette (relecture esthétique, M5 et M6).
(function () {
  var fig = document.querySelector(".fiche .bord .lire-reglette"), g = document.querySelector(".fiche .bord-carte"),
      d = document.querySelector(".fiche .en-bref"); if (!fig || !g || !d) return;
  var intro = d.querySelector(":scope > .note"), date = d.querySelector(".date-calc");
  // la carte de gauche comble l'écart qui reste en grandissant (au plus sa propre hauteur), entière : son cadre montre
  // plus de territoire autour, aucun code de secteur ne sort du cadre. Elle ne rétrécit jamais sous sa hauteur
  // naturelle : quand les Repères sont longs, « En bref » finit plus haut (relecture des fiches construites, 1er
  // novembre 2026, Desvres-Samer à 217 px)
  var carte = g.querySelector(".carte-fig svg.carte-svg");
  function etirer(px) {
    if (!carte) return;
    carte.style.height = ""; carte.removeAttribute("preserveAspectRatio");
    if (px <= 0) return;
    // couche « Secteurs », dont le pied est court : la carte peut grandir d'une fois et demie sa hauteur, pour que la
    // colonne de gauche ne finisse pas 195 px avant « En bref », dont les réglettes ont grandi (Rennes Métropole,
    // contrôle du 27 novembre 2026)
    var sect = g.querySelector('.carte-fig[data-couche="secteurs"]');
    var h = carte.getBoundingClientRect().height, plus = Math.min(px, sect ? 1.5 * h : h);
    carte.style.height = (h + plus).toFixed(0) + "px";
    carte.setAttribute("preserveAspectRatio", "xMidYMid meet");
  }
  // quand la colonne de gauche reste la plus haute (longues listes de secteurs), l'écart se répartit dans l'interligne
  // des lignes de la matrice, 32 px au plus par ligne : la colonne de droite n'est jamais vide (direction visuelle,
  // partie 2 ; relecture v2 des fiches construites, 22 fiches sectorisées)
  var lignes = d.querySelectorAll("table.matrice tbody tr:not(.m-section)");
  function aerer(px) { d.style.setProperty("--m-plus", (px > 0 && lignes.length ? Math.min(px / lignes.length, 32) : 0).toFixed(1) + "px"); }
  // la légende des réglettes essayée dans chaque colonne, l'écart compensé à chaque fois (la carte grandit, ou la matrice
  // s'aère) : la place gardée est celle qui laisse le moins d'écart entre les deux colonnes (relecture v2, Lens-Liévin)
  // quand la carte a doublé et que la colonne de droite reste la plus haute (couche « Secteurs », dont le pied est court),
  // le reste se répartit entre les blocs de la colonne de gauche, 48 px au plus par intervalle : elle finissait 123 px
  // avant l'autre (Rennes Métropole, 25 novembre 2026)
  function espacer(px) { var n = [].filter.call(g.children, function (c) { return c.offsetHeight; }).length - 1;
    g.style.setProperty("--g-plus", (px > 0 && n > 0 ? Math.min(px / n, 48) : 0).toFixed(1) + "px"); }
  function essayer(droite) {
    etirer(0); aerer(0); espacer(0);
    if (droite) d.insertBefore(fig, date); else g.appendChild(fig);
    var e = d.getBoundingClientRect().height - g.getBoundingClientRect().height;
    if (e > 0) { etirer(e); espacer(d.getBoundingClientRect().height - g.getBoundingClientRect().height); } else aerer(-e);
    return Math.abs(d.getBoundingClientRect().height - g.getBoundingClientRect().height);
  }
  function placer() {
    etirer(0); aerer(0); espacer(0);
    if (matchMedia("(max-width:1100px)").matches) { if (intro) intro.after(fig); return; }
    var gauche = essayer(false), droite = essayer(true);
    if (gauche <= droite) essayer(false);
    document.documentElement.dataset.bordPlace = "1";
  }
  // refait au chargement complet, aux polices, à la largeur et à chaque couche de la carte (le pied de la couche
  // « Secteurs » est plus court que celui des structures)
  placer(); addEventListener("resize", placer); addEventListener("load", placer); addEventListener("fiche:couche", placer);
  if (document.fonts) document.fonts.ready.then(placer);
})();
// Barre des domaines : un fondu au bord quand elle défile, pour que l'onglet coupé se voie.
(function () {
  var b = document.querySelector(".fiche .barre-dom-in"); if (!b) return;
  function maj() { b.classList.toggle("deborde-d", b.scrollLeft + b.clientWidth < b.scrollWidth - 2);
    b.classList.toggle("deborde-g", b.scrollLeft > 2); }
  b.addEventListener("scroll", maj, { passive: true }); addEventListener("resize", maj); maj();
})();
// Carte de bloc : un seul indicateur à la fois, choisi dans la liste ou par « Voir sur la carte » en bout de ligne.
(function () {
  function montrer(fig, id) { fig.querySelectorAll(".carte-une").forEach(function (c) { c.hidden = c.dataset.carte !== id; });
    var s = fig.querySelector("select"); if (s) { s.value = id; fig.dataset.titre = "Carte, " + s.options[s.selectedIndex].text.toLowerCase(); } }
  document.querySelectorAll(".fiche .carte-bloc").forEach(function (fig) {
    var s = fig.querySelector("select"); if (s) s.addEventListener("change", function () { montrer(fig, s.value); }); });
  document.querySelectorAll(".fiche .voir-carte").forEach(function (b) { b.addEventListener("click", function () {
    var fig = b.closest(".bande").querySelector(".carte-bloc"); if (!fig) return;
    montrer(fig, b.dataset.carte); b.closest("details").open = false;
    var tr = b.closest("tr"), r = fig.querySelector(".retour-ligne");
    if (r && tr && tr.id) { var rb = r.querySelector("button"); r.hidden = false;
      rb.textContent = "Revenir à la ligne « " + tr.dataset.titre + " »";
      rb.onclick = function () { tr.scrollIntoView({ block: "center" }); var m = tr.querySelector("summary"); if (m) m.focus(); }; }
    fig.scrollIntoView({ block: "center" }); }); });
  // le menu en bout de ligne se ferme quand on en ouvre un autre ou qu'on clique ailleurs
  document.addEventListener("click", function (e) { document.querySelectorAll(".fiche details.menu-ligne[open]").forEach(function (d) {
    if (!d.contains(e.target)) d.open = false; }); });
  document.querySelectorAll(".fiche .copier-phrase").forEach(function (b) { b.addEventListener("click", function () {
    navigator.clipboard.writeText(b.dataset.phrase).then(function () { b.textContent = "Phrase copiée"; }, function () { b.textContent = "Copie impossible ici"; }); }); });
})();
// Carte du territoire : communes en fond, temps de route et secteurs, comme la fiche en ligne (gabarits/fiche_territoire.html).
(function () {
  var s = document.querySelector("svg.plan[data-communes]"); if (!s) return;
  var fig = s.closest(".carte-fig"), bloc = s.closest(".carte-terr");
  var g = s.querySelector("g.communes"), gs = s.querySelector("g.c-secteurs:not(.etiquettes)"), ge = s.querySelector("g.etiquettes");
  var vb = s.viewBox.baseVal, x0 = -5.3, y1 = 51.2, cos = 0.6883545756937539, terr = F.code, niveau = F.niveau;
  var BORNES = F.bornes;
  var k = Math.min((600 - 10) / ((9.7 - x0) * cos), (560 - 10) / (y1 - 41.2));
  function pr(lon, lat) { return [((lon - x0) * cos * k + 65).toFixed(2), ((y1 - lat) * k + 5).toFixed(2)]; }
  // infobulle de la couche « Psychologues » : nom, densité et effectif ; sous cinq inscrits, pas de densité jugée
  function texteP(q) {
    if (q[2] === 0) return q[4] + " : aucun psychologue inscrit";
    if (q[2] < 5) return q[4] + " : " + q[2] + " psychologue" + (q[2] > 1 ? "s" : "") + " inscrit" + (q[2] > 1 ? "s" : "") + ", trop peu pour juger la densité";
    return q[4] + " : " + q[0] + " psychologues pour 10\u00a0000 habitants (" + q[2] + " inscrits)";
  }
  function esc(x) { return String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;"); }
  function dans(x, y) { return x >= vb.x && x <= vb.x + vb.width && y >= vb.y && y <= vb.y + vb.height; }
  s.getAttribute("data-communes").split(" ").forEach(function (d) {
    Promise.all([fetch(F.racine + "presentation/zone_fond/" + d + ".json").then(function (r) { return r.json(); }),
                 fetch(F.racine + "presentation/couches/" + d + ".json").then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })])
    .then(function (v) {
      var F = v[0], C = v[1] || {}, E = C.e || {}, T = C.t || {}, P = C.p || {}, ox = F.o[0], oy = F.o[1], h = "";
      // couche « Psychologues » d'un département : chaque commune prend la classe de la partie de son intercommunalité
      // située dans le département (maquette validée le 29 décembre 2026)
      var avecP = niveau === "dep" && d === terr;
      Object.keys(F.c).forEach(function (c) {
        var ch = "", vu = false;
        F.c[c].forEach(function (a) {
          var x = a[0], y = a[1], p = pr(ox + x / 1e4, oy + y / 1e4), pts = [p];
          for (var j = 2; j < a.length; j += 2) { x += a[j]; y += a[j + 1]; pts.push(pr(ox + x / 1e4, oy + y / 1e4)); }
          if (!vu) vu = pts.some(function (q) { return dans(+q[0], +q[1]); });
          ch += "M" + pts.join("L") + "Z";
        });
        if (!vu) return;
        var t = T[c], cl = t === undefined ? "nd" : "t" + BORNES.filter(function (b) { return t >= b; }).length;
        var de = niveau === "epci" ? E[c] === terr : niveau === "dep" && d === terr;
        var q = avecP ? P[E[c]] : null, tt = t === undefined ? "temps non calculé" : String(t).replace(".", ",") + " min";
        var tp = q ? texteP(q) : tt;
        h += '<path d="' + ch + '" class="com ' + cl + (q ? " p" + q[1] : "") + (de ? " dedans" : "") + '" fill="var(--nodata, #EEF0F4)" stroke="var(--bg, #FFFFFF)" stroke-width=".8" vector-effect="non-scaling-stroke" data-tt="' + tt + '" data-tp="' + esc(tp) + '"><title>'
          + esc(fig.dataset.couche === "psy" ? tp : tt) + "</title></path>";
      });
      g.insertAdjacentHTML("beforeend", h);
      if (avecP) {
        // la valeur de chaque partie assez grande pour la porter, écrite à son point intérieur (fiche_territoire.couches_carte)
        var fp = (vb.width / 34).toFixed(2), hp = "";
        // valeur écrite seulement à partir de cinq inscrits, jamais un « 0 » seul (relecture du 29 décembre 2026)
        Object.keys(P).forEach(function (e) { var q = P[e]; if (q.length > 6 && q[2] >= 5 && dans(q[5], q[6]))
          hp += '<text x="' + q[5] + '" y="' + q[6] + '" text-anchor="middle" dominant-baseline="middle" style="font-size:' + fp + 'px;stroke-width:' + (fp * .3).toFixed(2) + 'px"><title>' + esc(texteP(q)) + "</title>" + q[0] + "</text>"; });
        var gp = s.querySelector("g.c-psy");
        if (!gp) { gp = document.createElementNS("http://www.w3.org/2000/svg", "g"); gp.setAttribute("class", "couche c-psy etiquettes-psy"); s.appendChild(gp); }
        gp.insertAdjacentHTML("beforeend", hp);
      }
      var S = C.s || {}, fs = (vb.width / 42).toFixed(2), hs = "", he = "";
      (S.I || []).forEach(function (q) { hs += '<path d="' + q[1] + '" class="sect-i"><title>Secteur infanto-juvénile ' + q[0] + "</title></path>"; });
      (S.G || []).forEach(function (q) { hs += '<path d="' + q[1] + '" class="sect-g"><title>Secteur adulte ' + q[0] + "</title></path>";
        if (dans(q[2], q[3])) he += '<text x="' + q[2] + '" y="' + q[3] + '" text-anchor="middle" style="font-size:' + fs + 'px;stroke-width:' + (fs * .28).toFixed(2) + 'px">' + q[0] + "</text>"; });
      if (gs) gs.insertAdjacentHTML("beforeend", hs);
      if (ge) { ge.insertAdjacentHTML("beforeend", he); ge.dataset.ecarte = ""; if (fig.dataset.couche === "secteurs") ecarter(); }
    }).catch(function () {});
  });
  // refait une fois les polices chargées : un code mesuré avant gardait la largeur de la police de repli
  if (document.fonts) document.fonts.ready.then(function () { if (ge) { ge.dataset.ecarte = ""; if (fig.dataset.couche === "secteurs") ecarter(); } });
  // codes des secteurs : un code qui déborde du cadre y est ramené (59G03 et 62G09 sortaient du cadre à Desvres-Samer,
  // relecture du 1er novembre 2026) ; un code qui en touche un autre se décale d'une ligne, au-dessus ou au-dessous, ou
  // s'efface faute de place (la liste des Repères donne tous les codes) ; mesuré quand la couche est montrée (défaut M7)
  function ecarter() {
    if (!ge || ge.dataset.ecarte === "1") return; ge.dataset.ecarte = "1";
    // marge de 2 px à l'écran, quelle que soit la largeur de la carte (au téléphone, deux codes se touchaient au Nord)
    var pris = [], vb = s.viewBox.baseVal, pad = 2 * vb.width / Math.max(1, s.getBoundingClientRect().width);
    [].slice.call(ge.querySelectorAll("text")).forEach(function (t) {
      var b = t.getBBox(), m = b.height * .2,
          dx = Math.max(0, vb.x + m - b.x) - Math.max(0, b.x + b.width - (vb.x + vb.width - m)),
          dy = Math.max(0, vb.y + m - b.y) - Math.max(0, b.y + b.height - (vb.y + vb.height - m));
      if (dx) t.setAttribute("x", (+t.getAttribute("x") + dx).toFixed(2));
      if (dy) t.setAttribute("y", (+t.getAttribute("y") + dy).toFixed(2));
      b = t.getBBox();
      var y0 = +t.getAttribute("y"), essais = [0, 1, -1, 2, -2], place = false;
      for (var i = 0; i < essais.length && !place; i++) {
        var d = essais[i] * (b.height + 2 * pad), r = { x: b.x - pad - b.height * .2, y: b.y + d - pad, w: b.width + 2 * pad + b.height * .4, h: b.height + 2 * pad };
        if (r.y >= vb.y && r.y + r.h <= vb.y + vb.height &&
            !pris.some(function (p) { return r.x < p.x + p.w && p.x < r.x + r.w && r.y < p.y + p.h && p.y < r.y + r.h; })) {
          if (d) t.setAttribute("y", (y0 + d).toFixed(2)); pris.push(r); place = true; }
      }
      if (!place) t.remove();
    });
  }
  if (!bloc) return;
  [].slice.call(bloc.querySelectorAll("button[data-couche]")).forEach(function (b) {
    b.addEventListener("click", function () {
      var c = b.dataset.couche; fig.dataset.couche = c;
      [].slice.call(g.querySelectorAll("path[data-tp]")).forEach(function (p) { var ti = p.querySelector("title"); if (ti) ti.textContent = c === "psy" ? p.dataset.tp : p.dataset.tt; });
      if (c === "secteurs") setTimeout(ecarter, 0);
      bloc.querySelectorAll("button[data-couche]").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      bloc.querySelectorAll("[data-pour]").forEach(function (x) { x.hidden = x.dataset.pour !== c; });
      dispatchEvent(new Event("fiche:couche"));
    });
  });
})();
})(window.UC_FICHE || {});
