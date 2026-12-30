// Page « Indicateurs » (navigation, étape 2, 8 novembre 2026) : catalogue des indicateurs, recherche sans accents ni
// pluriels (« psychiatres » trouve « Psychiatre »), filtres par domaine, thème, niveau et sous-thème, réglages gardés
// dans l'adresse. Lisibilité, point 5 (validée le 13 décembre 2026, prototypes/lisibilite_2026-12-12/) : un intertitre
// par sous-thème, avec son nombre d'indicateurs, la définition et la source dites une fois quand elles sont communes ;
// des boutons de sous-thème pour le domaine choisi ; les niveaux abrégés F, R, D, I, avec leur clé sous chaque domaine.
(function () {
  var corps = document.getElementById("cat-corps"), n = document.getElementById("cat-n"), q = document.getElementById("qcat");
  if (!corps) return;
  // « sous » : le sous-thème, que les compteurs des pages Domaines et Offre de soins passent aussi dans l'adresse
  var f = { dom: "", th: "", niv: "", sous: "" }, C = [], TOT = {};
  var NIV = { "France": "F", "région": "R", "département": "D", "intercommunalité": "I" };
  var CLE = '<p class="cle-niv">Niveaux : <b>F</b> France, <b>R</b> région, <b>D</b> département, <b>I</b> intercommunalité.</p>';
  var filtres = document.querySelector(".catalogue .filtres"), choixS = document.getElementById("choix-sous");
  function norm(s) {
    return (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[’']/g, " ")
      .split(/[^a-z0-9]+/).filter(Boolean).map(function (m) { return m.length > 3 ? m.replace(/(s|x)$/, "") : m; }).join(" ");
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[c]; }); }
  var tete = '<table class="cat-t"><colgroup><col class="c-nom"><col class="c-def"><col class="c-src"><col class="c-niv"></colgroup>' +
    '<thead><tr><th scope="col">Indicateur</th><th scope="col">Définition</th><th scope="col">Source</th><th scope="col">Niveaux</th></tr></thead><tbody>';
  function ecrireAdresse() {
    var p = []; if (q.value.trim()) p.push("q=" + encodeURIComponent(q.value.trim()));
    ["dom", "th", "niv", "sous"].forEach(function (g) { if (f[g]) p.push(g + "=" + encodeURIComponent(f[g])); });
    history.replaceState(null, "", location.pathname + (p.length ? "#" + p.join("&") : ""));
  }
  // la rangée des sous-thèmes du domaine choisi ; sans domaine, une phrase dit comment la faire paraître
  function boutonsSous() {
    if (!choixS) return;
    if (!f.dom) { choixS.innerHTML = '<span class="aide">Choisissez un domaine pour voir ses sous-thèmes.</span>'; return; }
    var vus = [], h = '<button type="button" data-g="sous" data-v="" aria-pressed="' + (!f.sous) + '">Tous</button>';
    C.forEach(function (e) { if (e.domaine === f.dom && e.sous && vus.indexOf(e.sous) < 0) vus.push(e.sous); });
    vus.forEach(function (s) { h += '<button type="button" data-g="sous" data-v="' + esc(s) + '" aria-pressed="' + (f.sous === s) + '">' + esc(s) + '</button>'; });
    choixS.innerHTML = h;
  }
  function rendre() {
    var mots = norm(q.value).split(" ").filter(Boolean), dom = null, h = "", k = 0, L = [];
    C.forEach(function (e) {
      if (f.dom && e.domaine !== f.dom) return;
      if (f.th && e.themes.indexOf(f.th) < 0) return;
      if (f.niv && e.niveaux.indexOf(f.niv) < 0) return;
      if (f.sous && e.sous !== f.sous) return;
      var t = " " + norm([e.nom, e.definition, e.source, e.sous, e.themes.join(" ")].join(" ")) + " ";
      if (mots.some(function (m) { return t.indexOf(" " + m) < 0; })) return;
      L.push(e);
    });
    // les lignes retenues, par domaine puis par sous-thème (déjà dans cet ordre dans le catalogue)
    var i = 0;
    while (i < L.length) {
      var e = L[i], j = i;
      while (j < L.length && L[j].domaine === e.domaine && L[j].sous === e.sous) j++;
      var g = L.slice(i, j);
      if (e.domaine !== dom) { h += (dom === null ? "" : "</tbody></table></div>") + '<h2 class="cat-dom">' + esc(e.domaine) + '</h2>' + CLE + '<div class="defile">' + tete; dom = e.domaine; }
      var srcs = g.map(function (x) { return x.source + (x.date ? ", " + x.date : ""); });
      var srcCom = g.length > 1 && srcs.every(function (s) { return s === srcs[0]; });
      var defCom = !!e.commune;
      // en recherche ou avec un filtre, l'intertitre dit combien d'indicateurs du sous-thème restent
      var tot = TOT[e.domaine + "|" + e.sous] || g.length;
      var nb = g.length < tot ? g.length + " sur " + tot + " indicateurs" : tot + " indicateur" + (tot > 1 ? "s" : "");
      if (e.sous) h += '<tr class="groupe"><td colspan="4"><h3 class="cat-sous">' + esc(e.sous) + ' <span class="n">' + nb + '</span></h3>' +
        (defCom || srcCom ? '<span class="com">' + (defCom ? esc(e.definition) + " " : "") + (srcCom ? "Source : " + esc(srcs[0]) + "." : "") + '</span>' : "") + '</td></tr>';
      else { defCom = false; srcCom = false; }
      // une cellule vide (définition ou source dite dans l'intertitre) cède sa place à la cellule voisine
      var spanNom = 1 + (defCom ? 1 : 0) + (defCom && srcCom ? 1 : 0), spanDef = !defCom && srcCom ? 2 : 1;
      g.forEach(function (x, m) {
        h += '<tr><td class="nom"' + (spanNom > 1 ? ' colspan="' + spanNom + '"' : "") + '><a href="' + esc(x.page) + '">' + esc(x.nom) + '</a>' +
          (x.themes.length ? '<span class="eti">' + esc(x.themes.join(", ").toLowerCase()) + '</span>' : "") + '</td>' +
          (defCom ? "" : '<td class="def"' + (spanDef > 1 ? ' colspan="2"' : "") + '>' + esc(x.definition) + '</td>') +
          (srcCom ? "" : '<td>' + esc(srcs[m]) + '</td>') + '<td class="niv">' +
          x.niveaux.map(function (v) { return '<abbr title="' + esc(v) + '">' + (NIV[v] || esc(v)) + '</abbr>'; }).join(" ") + '</td></tr>';
      });
      k += g.length; i = j;
    }
    corps.innerHTML = k ? h + "</tbody></table></div>" : '<p>Aucun indicateur ne répond à cette recherche. Essayez un autre mot, ou retirez un filtre.</p>';
    boutonsSous();
    n.textContent = k === C.length ? k + " indicateurs" : k + " indicateur" + (k > 1 ? "s" : "") + " sur " + C.length;
    ecrireAdresse();
  }
  function presser(g, v) {
    document.querySelectorAll('.catalogue .filtres button[data-g="' + g + '"]').forEach(function (x) { x.setAttribute("aria-pressed", String(x.dataset.v === v)); });
  }
  // un seul écouteur pour tous les boutons, ceux des sous-thèmes étant réécrits à chaque tri
  filtres.addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-g]"); if (!b || b.disabled) return;
    var g = b.dataset.g; f[g] = b.dataset.v;
    if (g === "dom") f.sous = "";
    presser(g, f[g]);
    rendre();
    // le bouton choisi garde le focus clavier après le nouveau tri
    if (g === "sous") { var nb = choixS.querySelector('button[data-v="' + CSS.escape(f.sous) + '"]'); if (nb) nb.focus(); }
  });
  q.addEventListener("input", rendre);
  var a = new URLSearchParams(location.hash.slice(1));
  if (a.get("q")) q.value = a.get("q");
  if (a.get("sous")) f.sous = a.get("sous");
  ["dom", "th", "niv", "sous"].forEach(function (g) { var v = a.get(g); if (!v) return; f[g] = v; presser(g, v); });
  fetch("presentation/catalogue.json").then(function (r) { return r.json(); }).then(function (d) {
    C = d;
    C.forEach(function (e) { var c = e.domaine + "|" + e.sous; TOT[c] = (TOT[c] || 0) + 1; });
    // un sous-thème venu d'une autre page choisit aussi son domaine
    if (f.sous && !f.dom) { var e = C.find(function (x) { return x.sous === f.sous; }); if (e) { f.dom = e.domaine; presser("dom", f.dom); } }
    rendre();
  }).catch(function () { corps.innerHTML = '<p>Le catalogue n’a pas pu être chargé. Les indicateurs sont aussi listés sur la page <a href="domaines.html">Domaines</a>.</p>'; });
})();
