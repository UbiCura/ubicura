// Comparateur de deux à quatre territoires (présentation du 30 octobre 2026), tiré de la maquette validée. Données de
// l'atelier (const A), recherche du site. Valeur, repère, position, couleur et statut lus dans A.aff (pipeline/affichage.py).
(function () {
  var $ = function (i) { return document.getElementById(i); };
  // nombres écrits par presentation/chiffres.js, comme sur les fiches (pipeline/affichage.py)
  var fr0 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  var IND = {}; A.ind.forEach(function (i) { IND[i.id] = i; });
  var NIVPL = { reg: "régions", dep: "départements", epci: "intercommunalités" }, NIV1 = { reg: "Région", dep: "Département", epci: "Intercommunalité" };
  var LIGNES = [
    ["Santé mentale", [["prof:psychologue:all", "Psychologues", "pour 10 000 habitants"], ["prof:psychiatre:all", "Psychiatres", "pour 10 000 habitants"], ["prof:q_psychiatrie_enfant:all", "Psychiatres qualifiés pour l'enfant et l'adolescent (toutes voies)", "pour 10 000 habitants"],
      ["lieux_lieu_cmp_adultes", "CMP pour adultes", "pour 100 000 habitants"], ["lieux_lieu_cmp_enfants", "CMP pour enfants", "pour 100 000 moins de 15 ans"], ["lieux_lieu_cattp", "CATTP", "pour 100 000 habitants"], ["lieux_lieu_cmpp", "CMPP", "pour 100 000 moins de 15 ans"], ["lieux_lieu_csapa", "CSAPA", "pour 100 000 habitants"],
      // deux tuiles de l'accueil qui manquaient ici (grille des statistiques du 12 décembre 2026, partie 3.2) ; libellé et
      // unité repris du catalogue
      ["sae_lits_psy", "Lits d'hospitalisation à temps plein en psychiatrie", "pour 100 000 habitants"], ["ald_23", "Affection de longue durée, troubles psychiatriques", "pour 100 000 habitants"],
      ["dist_lieu_cmp_adultes", "Distance au CMP pour adultes", "km, médiane des habitants"]]],
    ["Offre de soins en santé", [["prof:medecin_generaliste:all", "Médecins généralistes", "pour 10 000 habitants"], ["prof:infirmier:all", "Infirmiers", "pour 10 000 habitants"], ["prof:masseur_kinesitherapeute:all", "Masseurs-kinésithérapeutes", "pour 10 000 habitants"], ["prof:sage_femme:all", "Sages-femmes", "pour 10 000 habitants"], ["dist_lieu_urgences", "Distance au service d'urgences", "km, médiane des habitants"]]],
    ["Revenus, emploi et pauvreté", [["revenu_median", "Niveau de vie médian", "euros par an"], ["taux_pauvrete", "Taux de pauvreté", "%"], ["taux_chomage", "Taux de chômage des 15-64 ans", "%"]]],
    ["Enfance, éducation et familles", [["part_monoparentales", "Familles monoparentales", "%"]]],
    ["Population et logement", [["densite_pop", "Densité de population", "habitants par km²"], ["part_0_14", "Moins de 15 ans", "%"], ["part_80p", "80 ans et plus", "%"], ["part_80p_seuls", "80 ans et plus vivant seuls", "%"]]]
  ];
  // libellés et unités du catalogue pour les indicateurs du profil, les mêmes que sur toutes les pages (audit de
  // contrôle du 30 octobre 2026, point I3)
  LIGNES.forEach(function (g) { g[1].forEach(function (l) { var i = IND[l[0]]; if (i && i.type === "ctx" && !/^(lieux_|dist_)/.test(l[0])) { l[1] = i.lab; if (i.u) l[2] = i.u; } else if (i && i.type === "prof" && i.u) l[2] = i.u; }); });
  var S = { t: [] };
  function unite(lv, c) { var us = A.units[lv]; for (var k = 0; k < us.length; k++) if (us[k].c === c) return k; return -1; }
  function valeur(id, lv, k) { var a = A.val[lv][id]; return a ? a[k] : undefined; }
  function compte(id, lv, k) { var cle = id.indexOf("prof:") === 0 ? id.replace(/:all$/, "") : id.replace(/^lieux_/, ""); var a = A.n && A.n[lv] && A.n[lv][cle]; return a ? a[k] : null; }
  // valeur, repère, position, couleur et statut lus dans les données publiées par pipeline/affichage.py (A.aff), écrits
  // par presentation/chiffres.js ; pour une intercommunalité, l'indicateur publié seulement au département se lit sur
  // son département comparé aux départements, avec le statut « donnée du département »
  function cel(id, lv, k) {
    var v = valeur(id, lv, k), lv2 = lv, k2 = k;
    if (v === undefined && lv === "epci" && A.units.epci[k].p) { lv2 = "dep"; k2 = unite("dep", A.units.epci[k].p); v = k2 >= 0 ? valeur(id, "dep", k2) : undefined; }
    if (v === undefined) return null;
    var c = Chiffres.cellule(A, id, lv2, k2, v); if (!c) return null;
    if (lv2 !== lv && !/[aprnd]/.test(c.code)) c.statut = A.aff.statuts.D + (c.statut ? ", " + c.statut : "");
    c.lv = lv2; c.k = k2; return c;
  }
  var MOT_TYPE = { "lieu_cmp_adultes": "CMP pour adultes", "lieu_cmp_enfants": "CMP pour enfants", "lieu_cattp": "CATTP", "lieu_hdj_psy_enfants": "jour en psychiatrie pour enfants", "lieu_hdj_psy_adultes": "jour en psychiatrie pour adultes" };
  function concerne(id, t) { var m = /(?:lieux_|dist_)(lieu_\w+)/.exec(id); if (!m || !MOT_TYPE[m[1]] || !t) return true; return t.indexOf(MOT_TYPE[m[1]]) >= 0; }
  function limTerr(i, lv, u, id) { if (!i || !i.limT) return null; var t = lv === "reg" ? i.limT["reg:" + u.c] : (i.limT[u.c] || (lv === "epci" && u.p ? i.limT[u.p] : null)); return t && concerne(id, t) ? t : null; }
  // territoires semblables, par la définition unique du site (pipeline/semblables.py, publiée dans A.semb) : sept
  // mesures de l'INSEE, les cinq plus proches du même niveau, hors outre-mer ; leur critère en clair dans A.sembCrit
  function semblables(lv, k) {
    var u = A.units[lv][k], l = (A.semb && A.semb[lv] && u && A.semb[lv][u.c]) || [];
    return l.map(function (c) { var j = unite(lv, c); return j >= 0 ? { t: lv, c: c, nm: A.units[lv][j].nm } : null; }).filter(Boolean);
  }
  function etat() { return "t=" + S.t.map(function (x) { return x.t + ":" + x.c; }).join(","); }
  function lire() {
    var h = location.hash.slice(1), m = /(?:^|&)t=([^&]*)/.exec(h);
    // sans territoire demandé, l'exemple (les quatre départements de l'accueil), remplacé au premier territoire ajouté
    if (!m && REG.exemple.length) { m = [null, REG.exemple.join(",")]; S.exemple = true; }
    if (m) S.t = m[1].split(",").map(function (s) { var p = s.split(":"), k = unite(p[0], p[1]); return k >= 0 ? { t: p[0], c: p[1], nm: A.units[p[0]][k].nm } : null; }).filter(Boolean).slice(0, 4);
  }
  // réglette du site (gabarits/reglette.html, même histogramme, même repère et même médiane, publiés par
  // pipeline/atelier.py dans A.rg) où les territoires comparés sont placés sous l'axe, chacun sur sa rangée, dans l'ordre
  // de la légende (rond plein, losange, carré, rond creux), au-dessus du triangle de la médiane : deux valeurs égales
  // restent visibles et aucune marque ne touche les barres, le trait du repère, arrêté à l'axe, ni le triangle.
  // avecRep, le repère écrit sur la réglette (téléphone, niveaux différents) ; sinon il est dans sa colonne.
  var NB = " ", RANGEE = 18;
  function cote(x) { return x < 14 ? "g" : x > 86 ? "d" : "c"; }
  function reglette(id, lv, pts, avecRep) {
    var R = A.rg && A.rg[lv] && A.rg[lv][id]; if (!R) return "";
    var X = function (v) { return +Math.max(0, Math.min(100, (v - R.b) / (R.h - R.b || 1) * 100)).toFixed(2); };
    var marques = pts.filter(function (p) { return p.v != null; }), n = Math.max(1, marques.length);
    var med = 50 + RANGEE * n - 2, lab = med + 10, mots = [];
    var s = '<span class="rg-piste" aria-hidden="true"><svg class="rg-hist" viewBox="0 0 ' + R.nb + ' 18" preserveAspectRatio="none" aria-hidden="true"><path d="' + R.c + '"/></svg><span class="rg-axe"></span>' + (R.k ? '<span class="rg-chev"></span>' : "");
    if (R.r != null) {
      s += '<span class="rg-ens" style="left:' + R.r + '%"></span>' + (avecRep ? '<span class="rg-lab haut lab-' + cote(R.r) + '" style="left:' + R.r + '%">ensemble ' + R.rt + "</span>" : "");
      mots.push(A.aff.ensemble[lv].toLowerCase() + " " + R.rt);
    }
    // la part des territoires sans inscrit, sur sa propre ligne sous l'étiquette de la médiane : elle ne touche jamais
    // l'étiquette du repère, quelle que soit la largeur (contrôle de mise en page du 26 novembre 2026)
    var bas = R.al ? 17 : 0;
    if (R.m != null) {
      s += '<span class="rg-med" style="left:' + R.m + "%;top:" + med + 'px"></span><span class="rg-lab bas lab-' + cote(R.m) + '" style="left:' + R.m + "%;top:" + lab + 'px">médiane ' + R.mt + "</span>" +
        (R.al ? '<span class="rg-lab bas lab-g rg-sans" style="left:0%;top:' + (lab + bas) + 'px">' + R.al + "</span>" : "");
      mots.push("médiane " + R.mt.replace(/^: /, ""));
    }
    marques.forEach(function (p, r) { s += '<span class="rg-pt t' + p.j + '" style="left:' + X(p.v) + "%;top:" + (50 + RANGEE * r) + 'px"></span>'; mots.push(p.nm + " " + p.txt); });
    return '<div class="fiche"><div class="rg petite cmp" style="height:' + (lab + 12 + (bas || 0)) + 'px" role="img" tabindex="0" aria-label="Répartition des ' + NIVPL[lv] + " ; " + esc(mots.join(" ; ")) + " ; " + esc(R.ax) + '">' + s + "</span></div></div>";
  }
  function marque(j) { return '<i class="m t' + j + '" aria-hidden="true"></i>'; }
  // Figure de synthèse au-dessus du tableau (maquette validée le 7 décembre 2026) : chaque profession de
  // « En bref » des fiches (UC_COMPARER.profs, portail.phares_professions), chaque territoire placé selon le rapport de
  // sa valeur au repère de son niveau, celui de la cellule du tableau (Chiffres.cellule), sur une échelle logarithmique.
  // Une valeur sous statut (petit effectif, non diffusée) ou lue sur le département n'a pas de marque : elle n'a pas
  // d'écart. Les formes sont celles de la légende du tableau.
  var REG = window.UC_COMPARER || { profs: [], exemple: [] }, SVGNS = 'xmlns="http://www.w3.org/2000/svg"';
  var NOMBRES = ["", "Une", "Deux", "Trois", "Quatre", "Cinq", "Six", "Sept", "Huit", "Neuf", "Dix"];
  function couleur(v) { return getComputedStyle(document.querySelector("main") || document.body).getPropertyValue(v).trim(); }
  function nomLigne(id) { var n = null; LIGNES.forEach(function (g) { g[1].forEach(function (l) { if (l[0] === id) n = l[1]; }); }); return n || (IND[id] && IND[id].lab) || id; }
  function formeSvg(j, x, y) {
    var ink = couleur("--ink"), bg = couleur("--bg");
    if (j === 1) return '<circle cx="' + x + '" cy="' + y + '" r="5.5" fill="' + ink + '" stroke="' + bg + '" stroke-width="1.5"/>';
    if (j === 2) return '<rect x="' + (x - 4.5) + '" y="' + (y - 4.5) + '" width="9" height="9" fill="' + bg + '" stroke="' + ink + '" stroke-width="2" transform="rotate(45 ' + x + " " + y + ')"/>';
    if (j === 3) return '<rect x="' + (x - 4.8) + '" y="' + (y - 4.8) + '" width="9.6" height="9.6" fill="' + ink + '" stroke="' + bg + '" stroke-width="1.5"/>';
    return '<circle cx="' + x + '" cy="' + y + '" r="5" fill="' + bg + '" stroke="' + ink + '" stroke-width="2"/>';
  }
  function synthese(T) {
    var sec = $("synthese"), el = $("figS");
    sec.hidden = !T.length; if (!T.length) return;
    var W = el.clientWidth; if (!W) return;
    var profs = REG.profs.filter(function (id) { return IND[id]; }), etroit = W < 520;
    var lv = T[0].t, meme = T.every(function (x) { return x.t === lv; });
    $("titreS").textContent = (NOMBRES[profs.length] || profs.length) + " professions rapportées " +
      (meme ? "à l’" + A.aff.ensemble[lv].charAt(0).toLowerCase() + A.aff.ensemble[lv].slice(1) : "au repère du niveau de chaque territoire");
    $("formesS").innerHTML = T.map(function (x) { return "<span>" + marque(x.j) + esc(x.nm) + "</span>"; }).join("");
    var lab = etroit ? 0 : 230, lh = etroit ? 72 : 48, top = 8, ml = lab + 30, mr = 30, n = profs.length;
    // un nom long passe à la ligne, mesuré sur sa police, et sa rangée s'agrandit d'autant (comme la figure « Comparer » de
    // l'accueil ; le nom long du catalogue d'une profession sortait du cadre, contrôle du 9 décembre 2026)
    var cv = document.createElement("canvas").getContext("2d"), lm = (etroit ? W - 16 : lab - 8) * 0.88;   // marge : la police mesurée peut différer de peu de celle du dessin
    cv.font = (etroit ? 13 : 14) + "px " + (getComputedStyle(el).fontFamily || "sans-serif");
    var noms = profs.map(function (id) {
      var out = [], cur = "";
      nomLigne(id).split(" ").forEach(function (m) { var t = cur ? cur + " " + m : m; if (cur && cv.measureText(t).width > lm) { out.push(cur); cur = m; } else cur = t; });
      out.push(cur); return out;
    });
    var y0 = [], bas = top;
    noms.forEach(function (l) { y0.push(bas); bas += lh + (etroit ? l.length - 1 : Math.max(0, l.length - 2)) * 16; });
    var X = function (r) { return ml + (Math.log2(r) + 2) / 4 * (W - ml - mr); }, H = bas + 30, sv = "", absents = 0;
    var ink = couleur("--ink"), ligne = couleur("--line"), muted = couleur("--muted");
    // en colonne étroite, le nom se pose au-dessus de sa rangée : bande et traits s'interrompent à sa hauteur, comme sur
    // la figure de l'accueil (8 décembre 2026)
    var segs = etroit ? noms.map(function (l, j) { return [y0[j] + 21 + (l.length - 1) * 16, j + 1 < n ? y0[j + 1] : bas]; }) : [[top, bas]];
    segs.forEach(function (sg) { sv += '<rect x="' + X(0.8) + '" y="' + sg[0] + '" width="' + (X(1.25) - X(0.8)) + '" height="' + (sg[1] - sg[0]) + '" fill="' + ink + '" fill-opacity=".07"/>'; });
    [[0.25, "4 fois moins"], [0.5, "moitié"], [1, meme ? "ensemble" : "repère"], [2, "double"], [4, "4 fois plus"]].forEach(function (g) {
      var r = g[0];
      segs.forEach(function (sg) { sv += '<line x1="' + X(r) + '" x2="' + X(r) + '" y1="' + sg[0] + '" y2="' + sg[1] + '" stroke="' + (r === 1 ? ink : ligne) + '" stroke-width="' + (r === 1 ? 1.5 : 1) + '"/>'; });
      if (etroit && (r === 0.25 || r === 4)) return;
      sv += '<text x="' + X(r) + '" y="' + (H - 8) + '" text-anchor="' + (r === 4 ? "end" : r === 0.25 ? "start" : "middle") + '" font-size="12" fill="' + (r === 1 ? ink : muted) + '">' + g[1] + "</text>";
    });
    profs.forEach(function (id, j) {
      var l = noms[j], hj = (j + 1 < n ? y0[j + 1] : bas) - y0[j], cy = y0[j] + (etroit ? 44 + (l.length - 1) * 16 : hj / 2);
      var halo = ' stroke="' + couleur("--bg") + '" stroke-width="4" paint-order="stroke"';
      var tsp = function (x) { return l.map(function (t, i) { return '<tspan x="' + x + '" dy="' + (i ? 16 : 0) + '">' + esc(t) + "</tspan>"; }).join(""); };
      sv += '<line x1="' + (ml - 22) + '" x2="' + (W - mr + 22) + '" y1="' + cy + '" y2="' + cy + '" stroke="' + ligne + '" stroke-width="1"/>';
      sv += etroit ? '<text x="' + (ml - 22) + '" y="' + (y0[j] + 15) + '" font-size="13" fill="' + ink + '"' + halo + '>' + tsp(ml - 22) + "</text>"
        : '<text x="' + lab + '" y="' + (cy + 4 - (l.length - 1) * 8) + '" text-anchor="end" font-size="14" fill="' + ink + '"' + halo + '>' + tsp(lab) + "</text>";
      T.forEach(function (x, t) {
        var c = cel(id, x.t, x.k);
        if (!c || c.lv !== x.t || /[prn]/.test(c.code) || (c.code !== "a" && (c.v == null || !c.ref))) { absents++; return; }
        var r = c.code === "a" ? 0 : c.v / c.ref, yy = cy + (t - (T.length - 1) / 2) * (etroit ? 9 : 10), xx, plus = "";   // deux valeurs égales restent visibles
        if (r === 0) { xx = ml - 14; plus = '<text x="' + (xx + 9) + '" y="' + (yy + 4) + '" font-size="11" fill="' + muted + '">aucun</text>'; }
        else if (r < 0.25) { xx = ml - 14; plus = '<text x="' + xx + '" y="' + (yy - 9) + '" text-anchor="middle" font-size="12" fill="' + muted + '">←</text>'; }
        else if (r > 4) { xx = W - mr + 14; plus = '<text x="' + xx + '" y="' + (yy - 9) + '" text-anchor="middle" font-size="12" fill="' + muted + '">→</text>'; }
        else xx = X(r);
        var dit = x.nm + ", " + nomLigne(id) + " : " + (c.code === "a" ? "aucun inscrit" : c.txt + ", repère " + c.ref_txt);
        sv += "<g><title>" + esc(dit) + "</title>" + formeSvg(x.j, +xx.toFixed(1), +yy.toFixed(1)) + plus + "</g>";
      });
    });
    el.innerHTML = "<svg " + SVGNS + ' width="' + W + '" height="' + H + '" role="img" aria-label="' + esc($("titreS").textContent) + '">' + sv + "</svg>";
    $("lireS").textContent = "Chaque ligne est une profession ; chaque forme, un territoire, placé selon le rapport de sa densité au repère de son niveau, " +
      (meme ? "l’" + A.aff.ensemble[lv].charAt(0).toLowerCase() + A.aff.ensemble[lv].slice(1) : "l’ensemble des territoires de ce niveau") +
      ". La bande grise marque l’écart faible, de 0,8 à 1,25 fois ; le trait noir, le repère. « aucun » : aucun professionnel inscrit." +
      (absents ? " Une valeur sous statut (petit effectif, non diffusée) n’a pas de marque : aucun écart n’est calculé." : "");
    var srcs = [], lics = [];
    profs.forEach(function (id) { var i = IND[id]; if (i.src && srcs.indexOf(i.src) < 0) srcs.push(i.src); if (i.lic && lics.indexOf(i.lic) < 0) lics.push(i.lic); });
    $("srcS").textContent = "Source : " + srcs.join(" ; ") + ", version du " + A.version + ". " + lics.join(", ") + ".";
  }
  var attente; addEventListener("resize", function () { clearTimeout(attente); attente = setTimeout(function () { if (S.T) synthese(S.T); }, 120); });
  // contenu d'une cellule : valeur (« aucun inscrit » plutôt que 0), effectif, statut, position ; court, sans le niveau
  function contenu(id, x, c, i, notes, court) {
    var k = unite(x.t, x.c), u = A.units[x.t][k], lim = limTerr(i, x.t, u, id);
    if (!c) return '<span class="np">non publié à ce niveau</span>';
    var n = compte(id, c.lv, c.k), np = i && i.np && i.np[c.lv] && i.np[c.lv][A.units[c.lv][c.k].c];
    if (lim) notes[x.nm + "|" + lim] = [x.nm, lim];
    var sig = lim ? '<b class="sig" title="' + esc(lim) + '" aria-label="Limite, ' + esc(lim) + '">!</b>' : "";
    var txt = c.txt, coul = c.couleur, st = c.statut || (c.txt ? "" : np || "sans donnée");
    // un 0 n'est jamais laissé seul : « aucun inscrit », « aucune structure », comme la fiche (relecture indépendante
    // du 5 novembre 2026, CMPP de l'Ain ; structure validée le 26 novembre 2026)
    var mot = id.indexOf("prof:") === 0 ? "aucun inscrit" : "aucune structure";
    if (c.code === "a" || (n === 0 && c.lv === x.t && /^0([,.]0+)?$/.test(String(txt || "").trim()))) { txt = mot; coul = null; n = null; if (st === mot || c.code === "a") st = ""; }
    var pos = c.pos_txt && !/[aprn]/.test(c.code) ? c.pos_txt : "";
    if (court) pos = pos.replace(/ des (intercommunalités|départements|régions)$/, "");
    return (txt ? '<span class="v' + (coul ? " ecart-" + coul : "") + '">' + txt + "</span>" + sig : "") +
      (n != null && c.lv === x.t ? '<span class="eff">' + fr0.format(n) + (id.indexOf("prof:") === 0 ? " professionnel" + (n > 1 ? "s" : "") : " structure" + (n > 1 ? "s" : "")) + "</span>" : "") +
      (st ? '<span class="np">' + esc(st) + (txt ? "" : sig) + "</span>" : "") + (pos ? '<span class="rep">' + esc(pos) + "</span>" : "");
  }
  function rendre() {
    history.replaceState(null, "", S.exemple ? location.pathname + location.search : "#" + etat());
    $("exempleC").hidden = !S.exemple;
    $("puces").innerHTML = S.t.map(function (x, j) { return '<span class="puce">' + marque(j + 1) + esc(x.nm) + ' <button type="button" data-retirer="' + j + '" aria-label="Retirer ' + esc(x.nm) + '">×</button></span>'; }).join("");
    var p = S.t[0], sb = p ? semblables(p.t, unite(p.t, p.c)) : [];
    $("semblables").innerHTML = sb.length && S.t.length < 4 ? "Territoires semblables à " + esc(p.nm) + NB + ": " + sb.map(function (x) { return '<button type="button" data-ajout="' + x.t + ":" + x.c + '">' + esc(x.nm) + "</button>"; }).join("") +
      '<span class="critere">' + esc((A.sembCrit || {})[p.t] || "") + "</span>" : "";
    // outils cachés tant que le tableau est vide (F11)
    document.querySelector(".outils-c").hidden = !S.t.length;
    if (!S.t.length) { S.T = null; synthese([]); $("defile").innerHTML = '<p class="vide-comp">Ajoutez un premier territoire avec le champ ci-dessus, par exemple votre commune.</p>'; $("leg-comp").textContent = ""; $("notes").innerHTML = ""; return; }
    var notes = {}, T = S.t.map(function (x, j) { var k = unite(x.t, x.c); return { t: x.t, c: x.c, nm: x.nm, k: k, j: j + 1, pop: A.units[x.t][k].pop }; });
    var lv = T[0].t, meme = T.every(function (x) { return x.t === lv; }), ENS = A.aff.ensemble[lv];
    S.T = T; synthese(T);
    $("leg-comp").innerHTML = "Comparaison de " + T.length + " territoire" + (T.length > 1 ? "s" : "") + ", version du " + A.version +
      '<span class="leg-pts">' + T.map(function (x) { return "<span>" + marque(x.j) + esc(x.nm) + "</span>"; }).join("") + "</span>" +
      '<span class="leg-rg">' + (meme ? "Sur chaque réglette, la répartition des " + NIVPL[lv] + ", le trait de l’" + ENS.charAt(0).toLowerCase() + ENS.slice(1) + " et le triangle de la médiane" + NB + "; sous l’axe, chaque territoire sur sa rangée, dans l’ordre de la légende. La position se lit parmi les " + NIVPL[lv] + "."
        : "Les territoires ne sont pas tous du même niveau" + NB + ": chacun est placé sur la réglette de son niveau, avec le repère de ce niveau, et sa position se lit parmi les territoires de ce niveau.") + "</span>";
    var ncol = T.length + 1 + (meme ? 2 : 0);
    var h = '<table class="comp cmp2' + (meme ? "" : " mixte") + " n" + T.length + '" aria-labelledby="leg-comp"><thead><tr><th scope="col">Indicateur</th>' +
      T.map(function (x) { return '<th scope="col" class="terr"><span class="nm">' + marque(x.j) + '<a href="territoire/' + x.t + "/" + encodeURIComponent(x.c) + '.html">' + esc(x.nm) + '</a></span><span class="niv">' + NIV1[x.t] + ", " + fr0.format(x.pop) + " habitants</span></th>"; }).join("") +
      (meme ? '<th scope="col" class="rep-col">Repère<span class="niv">' + esc(ENS) + '</span></th><th scope="col" class="rg-col">Répartition des ' + NIVPL[lv] + "</th>" : "") + "</tr></thead><tbody>";
    var cartes = "";
    LIGNES.forEach(function (g) {
      h += '<tr class="groupe"><th scope="row" colspan="' + ncol + '"><span class="g">' + g[0] + "</span></th></tr>";
      cartes += '<h3 class="carte-g">' + g[0] + "</h3>";
      g[1].forEach(function (l) {
        var id = l[0], i = IND[id], cs = T.map(function (x) { return cel(id, x.t, x.k); });
        var tete = '<th scope="row">' + esc(l[1]) + '<span class="u">' + esc(l[2]) + "</span></th>", titre = '<p class="ci-t">' + esc(l[1]) + ' <span class="u">' + esc(l[2]) + "</span></p>";
        // une réglette commune quand les valeurs se lisent toutes au même niveau (donnée du département comprise)
        var niv = cs.filter(Boolean).map(function (c) { return c.lv; }), lvR = niv.length && niv.every(function (v) { return v === niv[0]; }) ? niv[0] : null;
        var pts = function (js) { return js.map(function (j) { var c = cs[j]; return { v: c ? c.v : null, j: T[j].j, nm: T[j].nm, txt: c ? (c.code === "a" ? "aucun" : c.txt) : "" }; }); };
        if (meme) {
          var c0 = cs.filter(Boolean)[0], tous = T.map(function (x, j) { return j; });
          var rep = c0 && c0.ref_txt ? '<span class="v rep-v">' + c0.ref_txt + "</span>" + (c0.ref_lib !== ENS ? '<span class="rep">' + esc(c0.ref_lib) + "</span>" : "") : "";
          var rg = lvR ? reglette(id, lvR, pts(tous), false) : "";
          h += "<tr>" + tete + cs.map(function (c, j) { return "<td>" + contenu(id, T[j], c, i, notes) + "</td>"; }).join("") + '<td class="rep-col">' + rep + '</td><td class="rg-col">' + rg + "</td></tr>";
          cartes += '<div class="carte-i">' + titre + (lvR ? reglette(id, lvR, pts(tous), true) : "") + (c0 && c0.ref_txt && (!lvR || !(A.rg[lvR] && A.rg[lvR][id] && A.rg[lvR][id].r != null)) ? '<p class="ci-rep">Repère' + NB + ": " + esc(c0.ref_lib.toLowerCase()) + ", " + c0.ref_txt + "</p>" : "") +
            '<div class="ci-v">' + cs.map(function (c, j) { return "<div>" + marque(T[j].j) + contenu(id, T[j], c, i, notes, true) + "</div>"; }).join("") + "</div></div>";
        } else {
          var une = function (c, j) { return c ? reglette(id, c.lv, pts([j]), true) : ""; };
          h += "<tr>" + tete + cs.map(function (c, j) { return "<td>" + contenu(id, T[j], c, i, notes) + une(c, j) + "</td>"; }).join("") + "</tr>";
          cartes += '<div class="carte-i">' + titre + cs.map(function (c, j) { return '<div class="ci-m"><div class="ci-v1">' + marque(T[j].j) + contenu(id, T[j], c, i, notes) + "</div>" + une(c, j) + "</div>"; }).join("") + "</div>";
        }
      });
    });
    $("defile").innerHTML = h + '</tbody></table><div class="cartes-tel">' + cartes + "</div>";
    var ks = Object.keys(notes);
    $("notes").innerHTML = ks.map(function (k) { return '<p class="limite"><b aria-hidden="true">!</b><span><strong>' + esc(notes[k][0]) + "</strong>, " + esc(notes[k][1]) + "</span></p>"; }).join("");
    // étiquettes gardées dans leur réglette, part des territoires sans inscrit placée comme sur la fiche (figures.js)
    if (window.etiquettesReglettes) requestAnimationFrame(window.etiquettesReglettes);
  }
  document.addEventListener("click", function (e) {
    var t = e.target;
    if (t.matches("[data-retirer]")) { S.exemple = false; S.t.splice(+t.getAttribute("data-retirer"), 1); rendre(); }
    if (t.matches("[data-ajout]")) { if (S.exemple) { S.t = []; S.exemple = false; } var p = t.getAttribute("data-ajout").split(":"), k = unite(p[0], p[1]); if (S.t.length < 4) S.t.push({ t: p[0], c: p[1], nm: A.units[p[0]][k].nm }); rendre(); }
  });
  $("copier").addEventListener("click", function () { var u = location.href; try { navigator.clipboard.writeText(u); } catch (e) {} $("lien").textContent = "Lien copié, " + u; });
  $("csv").addEventListener("click", function () {
    var lignes = [["indicateur", "unite"].concat([].concat.apply([], S.t.map(function (x) { return [x.nm, x.nm + ", statut", x.nm + ", repère"]; }))).join(";")];
    LIGNES.forEach(function (g) { g[1].forEach(function (l) { lignes.push([l[1], l[2]].concat([].concat.apply([], S.t.map(function (x) { var c = cel(l[0], x.t, unite(x.t, x.c)); return c ? [c.txt.replace(/ /g, ""), c.statut, c.ref_txt ? c.ref_lib + " " + c.ref_txt.replace(/ /g, "") : ""] : ["", "non publié à ce niveau", ""]; }))).join(";")); }); });
    var b = new Blob(["\ufeff" + lignes.join("\n") + "\n# Source, " + A.citation + ", Ubi Cura, version du " + A.version + (A.doi ? ", doi:" + A.doi : "") + "\n"], { type: "text/csv" });
    var a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "comparaison_ubicura.csv"; a.click();
  });
  Recherche.brancher($("q"), $("sugg"), $("msg"), "", function (cible) {
    if (!cible) { $("msg").textContent = "Cette commune n'a pas d'intercommunalité dans le référentiel."; return; }
    $("q").value = "";
    if (unite(cible.t, cible.c) >= 0 && S.exemple) { S.t = []; S.exemple = false; }   // le premier ajout remplace l'exemple
    if (S.t.some(function (x) { return x.t === cible.t && x.c === cible.c; })) { $("msg").textContent = cible.nm + " est déjà dans la comparaison."; return; }
    if (unite(cible.t, cible.c) < 0) { $("msg").textContent = "Les comparaisons entre territoires écartent " + cible.nm + ", faute de données comparables. Sa fiche reste ouverte."; return; }
    if (S.t.length >= 4) { $("msg").textContent = "Quatre territoires au plus. Retirez-en un pour en ajouter un autre."; return; }
    S.t.push({ t: cible.t, c: cible.c, nm: cible.nm });
    if (cible.commune) $("msg").textContent = cible.commune.nm + " fait partie de " + cible.nm + ", ajoutée à la comparaison" +
      ((cible.commune.pop || 0) > 100000 ? ", les chiffres étant publiés pour l'intercommunalité." : ", la commune seule étant trop petite pour la plupart des professions.");
    rendre();
  });
  lire(); rendre();
})();

