// Recherche de l'en-tête (navigation, étape 2, validée le 8 novembre 2026, prototypes/nav_etape2/) : un bouton
// « Chercher » sur toutes les pages ouvre un champ qui trouve territoires, communes, indicateurs, questions, thèmes et
// outils, sans tenir compte des accents, des pluriels, de quelques sigles d'usage et d'une faute de frappe. « indicateur +
// lieu » (« psychiatres rodez ») reçoit une réponse directe : les chiffres de la fiche du territoire (règle d'affichage
// unique, territoire/<niveau>/<code>.json écrit par pipeline/reponses.py), une commune répondant par son intercommunalité.
(function () {
  var bouton = document.getElementById("bouton-chercher"), panneau = document.getElementById("panneau-chercher");
  var champ = document.getElementById("q-tete"), sortie = document.getElementById("res-tete"), etat = document.getElementById("etat-tete");
  var racine = document.documentElement.getAttribute("data-racine") || "";
  var D = null, idx = null, epci = {}, comNom = {}, comPop = {}, enCours = null, minuterie = null, demande = 0, META = null;
  var NIV = { reg: "région", dep: "département", epci: "intercommunalité" };
  // mots d'usage ramenés au vocabulaire du site : des variantes séparées par « | », chacune de un ou plusieurs mots, tous
  // exigés (« hlm » vaut « logement social », jamais « logement » seul)
  var SYN = { psy: "psychiatre|psychologue", pedopsy: "pedopsychiatre", hlm: "logement social", kine: "kinesitherapeute",
    dentiste: "dentiste", toubib: "medecin generaliste", infirmiere: "infirmier", sagefemme: "sage femme",
    pauvre: "pauvrete", riche: "niveau vie", revenu: "revenu|niveau vie", chomeur: "chomage", vieux: "80 ans", agee: "80 ans",
    age: "80 ans|65 79", addiction: "addictologie|addictif", drogue: "addictologie|csapa|caarud", cigarette: "tabac", zone: "autour lieu|rayon", rayon: "autour lieu", perimetre: "autour lieu", cpts: "autour lieu" };
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[c]; }); }
  function base(s) { return (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[’'\-]/g, " "); }
  function mot(m) { return m.length > 3 ? m.replace(/(s|x)$/, "") : m; }
  // mots vides retirés de la recherche : « psychiatres à Rodez » cherchait « a » au début de « ans » ou « adolescent »
  // (audit indépendant du 8 novembre 2026)
  // et les mots d'une question posée en phrase (« combien de psychiatres à Rodez », audit du 25 novembre 2026)
  var VIDES = { a: 1, au: 1, aux: 1, en: 1, de: 1, du: 1, des: 1, d: 1, l: 1, le: 1, la: 1, les: 1, dans: 1, pour: 1, et: 1, ou: 1, sur: 1, par: 1, un: 1, une: 1,
    avec: 1, chez: 1, il: 1, sont: 1, ce: 1, ces: 1, cette: 1, quel: 1, quelle: 1, quels: 1, quelles: 1, combien: 1, qui: 1, que: 1, qu: 1, mon: 1, ma: 1, mes: 1 };
  function mots(s) { return base(s).split(/[^a-z0-9]+/).filter(Boolean).map(mot); }
  // les mots vides sont retirés avant la coupe du pluriel : « dans » devenait « dan » et n'était plus reconnu (contrôle du
  // 8 novembre 2026, « psychologues dans l'Aveyron »)
  function motsCherches(s) { return base(s).split(/[^a-z0-9]+/).filter(function (m) { return m && !VIDES[m]; }).map(mot); }
  function proche(a, b) {   // une faute de frappe au plus sur un mot d'au moins cinq lettres
    if (a.length < 5 || Math.abs(a.length - b.length) > 1) return false;
    // deux lettres voisines inversées comptent pour une seule faute (« dpression » pour « depression », 23 novembre 2026)
    if (a.length === b.length) { var d = []; for (var t = 0; t < a.length && d.length < 3; t++) if (a[t] !== b[t]) d.push(t);
      if (d.length === 2 && d[1] === d[0] + 1 && a[d[0]] === b[d[1]] && a[d[1]] === b[d[0]]) return true; }
    var i = 0, j = 0, e = 0;
    while (i < a.length && j < b.length) { if (a[i] === b[j]) { i++; j++; continue; } if (++e > 1) return false;
      if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; } }
    return e + (a.length - i) + (b.length - j) <= 1;
  }

  // mots du lecteur (étape 4 des portes d'entrée, table validée le 23 novembre 2026, contenus/mots_du_lecteur.csv) : des
  // mots d'usage vers des indicateurs, des pages et des parties de fiche, en tête de leur groupe (pipeline/mots_lecteur.py)
  var LEX = null;
  function cle(s) { return motsCherches(s).join(" "); }
  function lexique() {
    if (LEX) return LEX; LEX = { ph: {}, pa: {} };
    ((D.mots || {}).lignes || []).forEach(function (l) { l.mots.forEach(function (p) { var k = cle(p); if (!k) return;
      // « violences » et « violence » donnent la même clé : chaque cible une seule fois
      var T = l.cible.indexOf("partie:") === 0 ? LEX.pa : LEX.ph, c = l.cible.indexOf("partie:") === 0 ? l.cible.slice(7) : l.cible;
      T[k] = T[k] || []; if (T[k].indexOf(c) < 0) T[k].push(c); }); });
    return LEX;
  }
  // un lieu nommé en entier, ou un département par son code (« 69 », « 2a »)
  function lieuExact(b) {
    var lieu = base(b).trim().replace(/\s+/g, " ").replace(/^(a|au|aux|en|dans|de|du|des|d|pour|sur) /, ""), lieux = [lieu, lieu.replace(/^(la|le|les|l) /, "")];
    if (lieu.length < 3 && !/^(\d\d|2[ab])$/.test(lieu)) return null;
    var best = null, bn = 99;
    trouver(b).terr.forEach(function (e) { var f = formes(e.nm).concat(e.t === "dep" ? [e.c.toLowerCase()] : []);
      for (var z = 0; z < f.length; z++) if (lieux.indexOf(f[z]) >= 0) { if (z < bn) { bn = z; best = e; } break; } });
    return best;
  }
  function partie(t, p) {
    var P = ((D.mots || {}).parties || {})[p], lv = t.t === "com" ? "epci" : t.t;
    var u = t.t === "com" ? lienCommune(t) : racine + "territoire/" + t.t + "/" + t.c + ".html";
    if (!P || !u) return null;
    var ep = t.t === "com" ? epci[t.epci] : null;
    return { g: "partie", nm: t.nm + " : " + P[1].toLowerCase(), url: u.slice(racine.length) + "#" + p,
      // la fiche courte n'est plus numérotée : la partie se dit par son nom (structure validée le 26 novembre 2026)
      prec: (ep ? "fiche de " + ep[1] : NIV[lv]) + ", partie " + P[1].toLowerCase() + " de la fiche" };
  }
  // une clé de la table retrouvée malgré une faute ou une inversion par mot (« dpéression »), comme le reste de la recherche
  function cles(T, k) {
    if (T[k]) return T[k];
    // un nom de lieu exact n'appelle pas une cible approchée de la table (« Fumel » n'est pas « tabac », relecture
    // indépendante du 23 novembre 2026)
    if (idx.some(function (e) { return e.g === "terr" && motsCherches(e.nm).join(" ") === k; })) return [];
    var w = k.split(" "), out = [];
    Object.keys(T).forEach(function (c) { var v = c.split(" ");
      if (v.length === w.length && v.every(function (x, i) { return x === w[i] || proche(w[i], x); }))
        T[c].forEach(function (x) { if (out.indexOf(x) < 0) out.push(x); }); });
    return out;
  }
  function lecteur(q) {
    var X = lexique(), k = cle(q), o = { ind: [], page: [], q: [], partie: [], aide: false };
    cles(X.ph, k).forEach(function (c) {
      if (((D.mots || {}).aide || []).indexOf(c) >= 0) o.aide = true;
      if (c.indexOf("page:") === 0) { var u = c.slice(5), e = idx.filter(function (x) { return (x.g === "page" || x.g === "q") && x.url === u; })[0];
        if (e) (e.g === "q" ? o.q : o.page).push(e); }
      else { var e2 = idx.filter(function (x) { return x.g === "ind" && x.c === c; })[0]; if (e2) o.ind.push(e2); }
    });
    var ms = q.trim().split(/\s+/);
    for (var n = 1; n < ms.length && !o.partie.length; n++) {
      [[ms.slice(0, n), ms.slice(n)], [ms.slice(ms.length - n), ms.slice(0, ms.length - n)]].forEach(function (x) {
        // une partie de fiche se demande par ses mots exacts : « psychiatres 69 » n'est pas « psychiatrie 69 », il appelle la
        // réponse directe (contrôle du 23 novembre 2026)
        var th = X.pa[cle(x[0].join(" "))] || []; if (!th.length || o.partie.length) return;
        var t = lieuExact(x[1].join(" ")); if (t) th.forEach(function (p) { var e = partie(t, p); if (e) o.partie.push(e);
          // un département : la même partie de la fiche de sa région, quand des indicateurs n'y sont publiés que par région
          var nr = ((D.mots || {}).reg_seul || {})[p] || 0, rg = t.t === "dep" ? idx.filter(function (z) { return z.t === "reg" && z.nm === t.p; })[0] : null;
          if (nr && rg) { var e3 = partie(rg, p); if (e3) { e3.prec = "région, partie " + D.mots.parties[p][1].toLowerCase() + " : " + nr + " indicateur" + (nr > 1 ? "s" : "") + " publié" + (nr > 1 ? "s" : "") + " seulement par région"; o.partie.push(e3); } } });
      });
    }
    return o;
  }
  function fusion(r, L) {
    ["ind", "page", "q"].forEach(function (g) { if (!L[g].length) return;
      r[g] = L[g].concat(r[g].filter(function (e) { return L[g].indexOf(e) < 0 && !L[g].some(function (f) { return f.url && f.url === e.url; }); })); });
  }
  function charger() {
    if (!enCours) enCours = fetch(racine + "presentation/recherche.json").then(function (r) { return r.json(); }).then(function (d) {
      D = d; idx = [];
      ["reg", "dep", "epci"].forEach(function (lv) { d.territoires[lv].forEach(function (u) {
        idx.push({ g: "terr", t: lv, c: u[0], nm: u[1], m: mots(u[1] + (lv === "dep" ? " " + u[0] : "")), pop: u[2], p: u[3] }); if (lv === "epci") epci[u[0]] = u; }); });
      d.communes.forEach(function (k) { idx.push({ g: "terr", t: "com", c: k[0], nm: k[1], m: mots(k[1]), cp: k[2], pop: k[3], epci: k[4] }); comNom[k[0]] = k[1]; comPop[k[0]] = k[3]; });
      // les arrondissements de Paris, Lyon et Marseille, trouvés comme une commune (« Paris 15e », « Lyon 3 »,
      // « Marseille 8ème »), qui mènent à la fiche de leur commune (contre-audit du 8 novembre 2026) ; « arrondissement »
      // en minuscule, comme on l'écrit (« Paris 15e arrondissement »)
      (d.arrondissements || []).forEach(function (k) { var nm = k[1].replace(/ Arrondissement$/, " arrondissement");
        idx.push({ g: "terr", t: "com", c: k[0], nm: nm, m: mots(nm + " " + rangs(nm).join(" ")), cp: k[2], pop: k[3], epci: k[4], pc: k[5] }); });
      d.indicateurs.forEach(function (i, k) { idx.push({ g: "ind", c: i[0], nm: i[1], m: mots(i[1] + " " + i[2]), mn: motsCherches(i[1].split(", pour ")[0].replace("à la structure la plus proche,", "")), rang: k, dom: i[2], fiche: i[4] || "" }); });
      (d.pages || []).forEach(function (p) { idx.push({ g: p[2] === "question" ? "q" : "page", nm: p[0], url: p[1], genre: p[2], prec: p[3], m: mots(p[0] + " " + p[3]) }); });
    });
    return enCours;
  }
  function etendre(q) {
    // pour chaque mot cherché, ses variantes ; chaque variante est une liste de mots tous exigés
    return motsCherches(q).map(function (m) { return SYN[m] ? SYN[m].split("|").map(mots) : [[m]]; });
  }
  // score d'une entrée : chaque mot cherché doit s'y retrouver (début de mot, ou une faute) ; les mots d'un nom de lieu
  // comptent à part pour reconnaître « indicateur + lieu »
  function present(v, e) { return e.m.some(function (w) { return v.length < 3 ? w === v : (w.indexOf(v) === 0 || proche(v, w)); }); }
  function couvre(e, groupes) {
    return groupes.every(function (vs) { return vs.some(function (alt) { return alt.every(function (v) { return present(v, e); }); }); });
  }
  // pour la réponse directe, plus strict que la liste : un mot court (sigle) se retrouve en entier (« cmp » n'est pas
  // « cmpp »), seul le nom de l'indicateur compte (pas son domaine), et l'indicateur retenu est celui dont la recherche
  // couvre la plus grande part du nom, sans faute de frappe, au moins 40 % ; à égalité, le premier du catalogue.
  // « logement Rennes » ou « emploi Lyon » ne répondent plus par un indicateur pris au hasard (contre-audit du 8 novembre
  // 2026) : la liste les propose.
  function exact(v, w) { return v.length < 4 ? w === v : w.indexOf(v) === 0; }
  function part(e, groupes) {
    var vus = {};
    groupes.forEach(function (vs) { vs.forEach(function (alt) { alt.forEach(function (v) {
      e.mn.forEach(function (w, k) { if (exact(v, w)) vus[k] = 1; }); }); }); });
    return e.mn.length ? Object.keys(vus).length / e.mn.length : 0;
  }
  function indicateurs(q) {
    var V = etendre(q);
    if (!V.length || !idx) return [];
    return idx.filter(function (e) { return e.g === "ind" && couvre(e, V); })
      .map(function (e) { return { e: e, p: part(e, V) }; })
      .filter(function (x) { return x.p >= 0.4; })
      .sort(function (a, b) { return b.p - a.p || a.e.rang - b.e.rang; })
      .map(function (x) { return x.e; });
  }
  // un nom de lieu et ses formes d'usage : sans son article (« Réunion », « Havre »), sans le sigle d'une
  // intercommunalité (« Rodez Agglomération », « Grand Paris »)
  function formes(nm) {
    var n = base(nm).replace(/\s+/g, " ").trim(), s = n.replace(/^(la|le|les|l) /, "");
    var r = rangs(nm), v = /^(.+) \d+(er|e) arrondissement$/.exec(n);
    // un arrondissement : « paris 15 », « paris 15e », « paris 15eme », avec ou sans « arrondissement »
    var arr = v ? r.reduce(function (a, x) { return a.concat([v[1] + " " + x, v[1] + " " + x + " arrondissement"]); }, []) : [];
    return [n, s, s.replace(/^(ca|cc|cu|ct|ept|cte|cs|metropole|communaute (de communes|d agglomeration|urbaine))( (du|de la|de|des|d))? /, "")].concat(arr);
  }
  // le rang d'un arrondissement sous ses formes d'usage : « 15 », « 15e », « 15eme », et « 1er », « 1ere » pour le premier
  function rangs(nm) {
    var v = /(\d+)(er|e) [Aa]rrondissement$/.exec(nm); if (!v) return [];
    return [v[1], v[1] + "e", v[1] + "eme"].concat(v[1] === "1" ? ["1er", "1ere"] : []);
  }
  // les règles de la recherche (normalisation, pluriels, mots vides, sigles d'usage, fautes de frappe, noms de lieux) sont
  // reprises telles quelles par presentation/recherche.js (champ de l'accueil, Territoires, Comparer, Autour d'un lieu) :
  // un seul jeu de règles pour les deux moteurs. Publié avant la sortie ci-dessous, pour les pages sans panneau.
  window.UbiRegles = { mots: mots, motsCherches: motsCherches, etendre: etendre, couvre: couvre, formes: formes, proche: proche };
  if (!bouton || !panneau) return;
  function trouver(q) {
    var V = etendre(q), res = { terr: [], ind: [], q: [], page: [] };
    if (!V.length || !idx) return res;
    var cp = /^\d{5}$/.test(q.trim());
    idx.forEach(function (e) {
      if (cp) { if (e.t === "com" && e.cp.split(" ").indexOf(q.trim()) >= 0) res.terr.push(e); return; }
      if (couvre(e, V)) res[e.g].push(e);
    });
    var RANG = { dep: 0, reg: 1, epci: 2, com: 3 };
    // le nom exact d'abord, puis les noms dont chaque mot cherché est un début de mot, puis les noms approchés (une
    // faute ou une inversion) ; la population ensuite (relecture indépendante du 23 novembre 2026 : « Omissy » ouvrait
    // Moissy-Cramayel)
    var qn = base(q).trim().replace(/\s+/g, " "), qm = motsCherches(q);
    function juste(e) { return base(e.nm) === qn ? 0 : qm.every(function (v) { return e.m.some(function (w) { return v.length < 3 ? w === v : w.indexOf(v) === 0; }); }) ? 1 : 2; }
    res.terr.forEach(function (e) { e._j = juste(e); });
    res.terr.sort(function (a, b) { return a._j - b._j || (b.pop || 0) - (a.pop || 0) || RANG[a.t] - RANG[b.t]; });
    // « 75015 » : l'arrondissement dont c'est le code postal avant la commune de Paris (relecture du 9 novembre 2026)
    if (cp) res.terr.sort(function (a, b) { return (b.pc ? 1 : 0) - (a.pc ? 1 : 0); });
    // l'indicateur dont le nom commence par la recherche d'abord, puis le plus court (« Psychiatre » avant « Psychiatre,
    // en établissement psychiatrique »)
    var qb = motsCherches(q).join(" ");
    res.ind.sort(function (a, b) { var x = mots(a.nm).join(" ").indexOf(qb) === 0 ? 0 : 1, y = mots(b.nm).join(" ").indexOf(qb) === 0 ? 0 : 1;
      return x - y || a.nm.length - b.nm.length; });
    return res;
  }
  // « indicateur + lieu » : le plus long découpage dont la fin est un lieu et le début un indicateur
  function analyser(q) {
    var ms = q.trim().split(/\s+/);
    for (var k = 1; k < ms.length; k++) {
      var a = ms.slice(0, k).join(" "), b = ms.slice(k).join(" ");
      var essais = [[a, b], [b, a]];
      for (var i = 0; i < 2; i++) {
        var ri = indicateurs(essais[i][0]); if (!ri.length) continue;
        // un nombre du nom de l'indicateur n'est pas un code de département : « affections psychiatriques ALD 23 » ne
        // répond pas pour la Creuse, « EHPAD 80 » pour la Somme (relecture indépendante du 23 novembre 2026)
        if (/^\s*(\d{2,3}|2[ab])\s*$/i.test(essais[i][1]) && mots(ri[0].nm + " " + essais[i][0]).indexOf(base(essais[i][1]).trim()) >= 0) continue;
        var rt = trouver(essais[i][1]).terr;
        // un lieu n'est reconnu que si son nom correspond en entier, avec ou sans article ou sigle (« Lille » pour
        // « Lille », jamais « de vie » pour « Croix-de-Vie »)
        var lieu = base(essais[i][1]).trim().replace(/\s+/g, " ").replace(/^(a|au|aux|en|dans|de|du|des|d|pour|sur) /, "");
        var lieux = [lieu, lieu.replace(/^(la|le|les|l) /, "")];
        // le nom entier d'abord, puis sans article, puis sans sigle : « Lyon » est la commune, pas la Métropole de Lyon ;
        // -1 quand aucune forme ne va (un arrondissement a plus de neuf formes, « lyon 1er » est la dixième)
        function niveau(e) { var f = formes(e.nm).concat(e.t === "dep" ? [e.c.toLowerCase()] : []); for (var z = 0; z < f.length; z++) if (lieux.indexOf(f[z]) >= 0) return z; return -1; }
        var ok = (lieu.length < 3 && !/^(\d\d|2[ab])$/.test(lieu)) ? [] : rt.map(function (e, z) { return { e: e, n: /^\d{5}$/.test(lieu) ? 0 : niveau(e), z: z }; })
          .filter(function (x) { return x.n >= 0; }).sort(function (x, y) { return x.n - y.n || x.z - y.z; }).map(function (x) { return x.e; });
        var t = ok[0];
        if (!t) continue;
        // Paris par son code postal répond comme « Paris » : le département, dont la commune porte le nom et le code ;
        // un arrondissement de Paris aussi, et la réponse le nomme (« à Paris, dont Paris 15e arrondissement fait partie »)
        if (t.t === "com") { var nc = t.pc ? comNom[t.pc] || t.nm : t.nm, cc = t.pc || t.c;
          var dp = idx.filter(function (e) { return e.t === "dep" && cc.indexOf(e.c) === 0 && base(e.nm) === base(nc); })[0];
          // la commune reste connue (com), pour le lien « Autour de Paris » de la réponse
          if (dp) t = { g: dp.g, t: dp.t, c: dp.c, nm: dp.nm, m: dp.m, pop: dp.pop, p: dp.p, via: t.pc ? t.nm : null, com: t }; }
        return { ind: ri, terr: t, homonymes: ok.filter(function (e) { return e !== t && e.nm === t.nm && e.pop !== t.pop; }) };
      }
    }
    return null;
  }
  // sans réponse directe, l'indicateur et le lieu reconnus chacun de leur côté (« psychiatres auvergne »)
  function separer(q) {
    var ms = q.trim().split(/\s+/), best = null;
    for (var k = 1; k < ms.length; k++) {
      var a = ms.slice(0, k).join(" "), b = ms.slice(k).join(" ");
      [[a, b], [b, a]].forEach(function (x) {
        var ri = trouver(x[0]).ind, rt = trouver(x[1]).terr;
        if (ri.length && rt.length && (!best || ri.length + rt.length < best.ind.length + best.terr.length)) best = { ind: ri, terr: rt };
      });
    }
    return best;
  }
  // une phrase dont tous les mots ne se retrouvent pas ensemble (« densité des psychiatres », « temps d'attente
  // urgences », audit du 25 novembre 2026) : plutôt que rien, des résultats approchants. Les mots sans aucune
  // correspondance sont d'abord laissés de côté, et le reste de la phrase est cherché comme d'habitude, réponse directe
  // comprise ; sinon, les entrées qui retrouvent le plus de mots, puis les mots les plus longs, donc les plus précis.
  // Un nom de lieu ne compte que s'il est écrit en entier. Une phrase dont aucun mot n'est connu ne trouve rien.
  function approche(q) {
    var V = q.split(/[^\p{L}\p{N}]+/u).filter(function (o) { var b = base(o).replace(/[^a-z0-9]/g, ""); return b && !VIDES[b]; })
      .map(function (o) { var k = mot(base(o).replace(/[^a-z0-9]/g, "")); return { o: o, k: k, alts: SYN[k] ? SYN[k].split("|").map(mots) : [[k]] }; })
      .filter(function (x) { return x.k.length >= 3; });
    if (!V.length) return null;
    function va(e, x) { return x.alts.some(function (alt) { return alt.every(function (v) { return e.g === "terr" ? e.m.indexOf(v) >= 0 : present(v, e); }); }); }
    var connus = V.filter(function (x) { return idx.some(function (e) { return va(e, x); }); });
    if (!connus.length) return null;
    var res = { ind: [], q: [], page: [], terr: [], mots: [], a: null, sans: [] };
    if (connus.length < V.length) {
      var q2 = connus.map(function (x) { return x.o; }).join(" "), r2 = trouver(q2), a2 = analyser(q2);
      if (a2 || r2.ind.length || r2.q.length || r2.page.length || r2.terr.length) {
        res.ind = r2.ind; res.q = r2.q; res.page = r2.page; res.terr = r2.terr; res.a = a2;
        res.mots = connus.map(function (x) { return x.o; });
        res.sans = V.filter(function (x) { return connus.indexOf(x) < 0; }).map(function (x) { return x.o; });
        return res;
      }
    }
    var best = [], bn = 0, bw = 0;
    idx.forEach(function (e) {
      var n = 0, w = 0, vus = [];
      connus.forEach(function (x) { if (va(e, x)) { n++; w += x.k.length; vus.push(x); } });
      if (!n) return;
      if (n > bn || (n === bn && w > bw)) { bn = n; bw = w; best = []; }
      if (n === bn && w === bw) best.push({ e: e, v: vus });
    });
    best.forEach(function (b) { res[b.e.g].push(b.e); b.v.forEach(function (x) { if (res.mots.indexOf(x.o) < 0) res.mots.push(x.o); }); });
    // l'indicateur dont le nom commence par un mot retrouvé d'abord, puis le plus court, comme pour une recherche entière
    var ks = connus.map(function (x) { return x.k; }), tete = function (e) { var m0 = mots(e.nm)[0] || ""; return ks.some(function (k) { return m0.indexOf(k) === 0; }) ? 0 : 1; };
    res.ind.sort(function (a, b) { return tete(a) - tete(b) || a.nm.length - b.nm.length || a.rang - b.rang; });
    res.terr.sort(function (a, b) { return (b.pop || 0) - (a.pop || 0); });
    return res;
  }
  // « Autour d'Avignon », « Autour du Havre », « Autour des Abymes », « Autour de Rodez »
  function autour(nm) {
    if (/^Le /.test(nm)) return "Autour du " + nm.slice(3);
    if (/^Les /.test(nm)) return "Autour des " + nm.slice(4);
    return /^[AEIOUYÉÈÊÎÔÂH]/i.test(nm) ? "Autour d'" + nm : "Autour de " + nm;
  }
  // une commune hors intercommunalité (code en C : Ouessant, Sein, Bréhat, Yeu) a sa propre fiche, qu'elle ne « fait
  // pas partie » d'elle-même (contre-audit du 8 novembre 2026, « à Ouessant, dont Ouessant fait partie »)
  function seule(e) { return e.t === "com" && /^C/.test(e.epci || ""); }
  // une commune ou un arrondissement (relecture indépendante du 9 novembre 2026) : Paris, commune et département à la
  // fois, mène à la fiche du département comme la réponse directe ; un arrondissement de Lyon ou de Marseille, à
  // l'intercommunalité avec sa commune et son nom (« Lyon 3e arrondissement est dans la commune de Lyon ») ; une
  // commune de plus de 100 000 habitants n'y est pas dite « trop petite »
  function lienCommune(e) {
    var cc = e.pc || e.c, ep = epci[e.epci];
    if (cc === "75056") return racine + "territoire/dep/75.html";
    if (!ep) return null;
    if (seule(e)) return racine + "territoire/epci/" + ep[0] + ".html";
    return racine + "territoire/epci/" + ep[0] + ".html?commune=" + cc + "&nom=" + encodeURIComponent(e.pc ? comNom[e.pc] || e.nm : e.nm) +
      (e.pc ? "&arr=" + encodeURIComponent(e.nm) : "") + ((comPop[cc] || e.pop || 0) > 100000 ? "&grande=1" : "");
  }
  // accès aux fiches et aux rapports d'une région ou d'un département (maquette validée le 15 décembre 2026) : les
  // adresses viennent de recherche.json (acces, écrit par pipeline/accueil.acces_territoires), jamais refaites ici
  function docsTerr(t, c) {
    var d = (((D || {}).acces || {}).docs || {})[t]; d = d && d[c];
    if (!d) return "";
    return '<span class="docs"><a href="' + esc(racine + d[1]) + '">dossier complet</a>' +
      (d[2] ? '<a href="' + esc(racine + d[2]) + '">rapport santé mentale</a>' : "") +
      (d[3] ? '<a href="' + esc(racine + d[3]) + '">rapport santé</a>' : "") + "</span>";
  }
  function ligneTerr(t, c, nm, parent) {
    return '<li><a href="' + esc(racine + "territoire/" + t + "/" + c + ".html") + '">' + esc(nm).replace(/(\w)-(\w)/g, "$1‑$2") + "</a><span>" +
      (t === "reg" ? "région" : "département, " + esc(parent || "")) + "</span>" + docsTerr(t, c) + "</li>";
  }
  // « rapport Nord », « rapports Hauts-de-France », « rapport du Nord », « fiche 59 », « dossier complet Bretagne »,
  // « rapport » seul ; « rapportés » n'en est pas un (la fin de mot est exigée)
  var PREF = /^(rapports?|fiches?|dossiers?(\s+complets?)?)(\s+(regional|regionaux|regionale|departemental|departementaux|departementale|territorial|territoriaux|par territoire|par region|par departement)s?)?(\s+(de la|de l|du|de|des|d|pour|sur|en|dans|la|le|les|l))*\b/;
  function net(s) { return base(s).replace(/\s+/g, " ").trim(); }
  function lireAcces(q) {
    var A = D && D.acces; if (!A) return null;
    var n = net(q), m = PREF.exec(n); if (!m) return null;
    var reste = n.slice(m[0].length).trim(), t = null, sans = function (s) { return s.replace(/^(la|le|les|l) /, ""); };
    if (reste) {
      var r = A.regions.filter(function (x) { var b = net(x.nm); return b === reste || sans(b) === reste; })[0];
      // l'outre-mer : la région et son seul département ne font qu'un, le département répond
      if (r) t = r.seul ? { t: "dep", c: r.deps[0][0], nm: r.deps[0][1], r: r } : { t: "reg", c: r.c, nm: r.nm, r: r };
      else A.regions.forEach(function (x) { x.deps.forEach(function (d) { var b = net(d[1]);
        if (!t && (b === reste || sans(b) === reste || d[0].toLowerCase() === reste)) t = { t: "dep", c: d[0], nm: d[1], r: x }; }); });
    }
    return { pref: m[1], reste: reste, t: t };
  }
  // la réponse : le territoire nommé et ses quatre pages, dans l'ordre du mot tapé, puis sa région ou ses départements ;
  // « rapport » seul, les pages des rapports, sans les indicateurs de dépassements « rapportés » ; un début de nom, les
  // régions et les départements qui commencent ainsi, sinon « Aucune région ni aucun département ne porte ce nom. »
  function accesDirect(a) {
    var A = D.acces, h = "";
    if (a.t) {
      var d = A.docs[a.t.t][a.t.c] || [], nomLieu = a.t.t === "reg" ? a.t.nm + ", région" : a.t.nm + " (" + a.t.c + "), département";
      var L = [["Rapport santé mentale", d[2]], ["Rapport santé", d[3]], ["La fiche", d[0]], ["Le dossier complet", d[1]]];
      if (/^fiche/.test(a.pref)) L = [L[2], L[3], L[0], L[1]]; else if (/^dossier/.test(a.pref)) L = [L[3], L[2], L[0], L[1]];
      h += '<div class="reponse rep-terr"><span class="t">' + esc(nomLieu) + '</span><span class="l">' +
        L.filter(function (x) { return x[1]; }).map(function (x) { return '<a href="' + esc(racine + x[1]) + '">' + x[0] + "</a>"; }).join("") + "</span>" +
        '<span class="s">Les rapports s\'enregistrent en PDF depuis leur page. Édition du ' + esc(A.edition || "") + ".</span></div>";
      var autres = a.t.t === "reg" ? a.t.r.deps.map(function (x) { return ligneTerr("dep", x[0], x[1], a.t.r.nm); }).join("")
        : ligneTerr("reg", a.t.r.c, a.t.r.nm);
      h += '<div class="groupes"><div><h3>' + (a.t.t === "reg" ? "Ses départements" : "Sa région") + "</h3><ul>" + autres + "</ul></div></div>";
    } else if (!a.reste) {
      var pages = ["territoires/index.html#toutes", "rapports.html", "explorer.html"].map(function (u) {
        return idx.filter(function (e) { return e.g === "page" && e.url === u; })[0]; }).filter(Boolean);
      h += '<div class="groupes">' + groupe("Pages et outils", pages, 3) + "</div>" +
        '<p class="vide">Avec un lieu, les rapports de ce territoire : « rapport Bretagne », « rapport 59 ».</p>';
    } else {
      var debut = function (nm) { var b = net(nm); return b.indexOf(a.reste) === 0 || b.split(" ").some(function (w) { return w.indexOf(a.reste) === 0; }); };
      var T = [];
      A.regions.forEach(function (x) { if (!x.seul && debut(x.nm)) T.push(ligneTerr("reg", x.c, x.nm)); });
      A.regions.forEach(function (x) { x.deps.forEach(function (dp) { if (debut(dp[1])) T.push(ligneTerr("dep", dp[0], dp[1], x.nm)); }); });
      h = T.length ? '<div class="groupes"><div><h3>Territoires</h3><ul>' + T.slice(0, 5).join("") + "</ul></div></div>"
        : '<p class="vide">Aucune région ni aucun département ne porte ce nom.</p>';
    }
    // une seule apostrophe dans tout le panneau, la droite
    return h.replace(/’/g, "'");
  }
  function adresse(e) {
    if (e.t === "com") return lienCommune(e);
    if (e.g === "terr") return racine + "territoire/" + e.t + "/" + e.c + ".html";
    if (e.g === "ind") return e.fiche ? racine + "indicateur/" + e.fiche + ".html" : racine + "indicateurs.html";
    return racine + e.url;
  }
  function ligne(e) {
    var s = "";
    // « 75015, à Paris » pour un arrondissement ; « commune sans intercommunalité » pour Ouessant ou l'Île-d'Yeu
    if (e.t === "com" && e.pc) s = e.cp.split(" ")[0] + ", à " + (comNom[e.pc] || "");
    else if (e.t === "com") { var ep = epci[e.epci]; s = seule(e) ? "commune sans intercommunalité" : "commune" + (ep ? ", dans " + ep[1] : ""); }
    else if (e.g === "terr") s = (e.t === "epci" && /^C/.test(e.c) ? "commune sans intercommunalité" : NIV[e.t]) + (e.p ? ", " + e.p : "");
    else if (e.g === "ind") s = "indicateur, " + e.dom.toLowerCase();
    else s = e.prec;
    var a = adresse(e);
    // sous une région ou un département, son dossier complet et ses deux rapports (15 décembre 2026)
    var dc = e.g === "terr" && (e.t === "reg" || e.t === "dep") ? docsTerr(e.t, e.c) : "";
    return "<li>" + (a ? '<a href="' + esc(a) + '">' + esc(e.nm).replace(/(\w)-(\w)/g, "$1‑$2") + "</a>" : esc(e.nm)) + "<span>" + esc(s) + "</span>" + dc + "</li>";
  }
  function groupe(titre, l, n) { return l.length ? "<div><h3>" + titre + "</h3><ul>" + l.slice(0, n).map(ligne).join("") + "</ul></div>" : ""; }
  function lire(lv, code) { return fetch(racine + "territoire/" + lv + "/" + code + ".json").then(function (r) { return r.ok ? r.json() : null; }); }
  function reponse(a, numero) {
    var t = a.terr, lv = t.t === "com" ? "epci" : t.t, code = t.t === "com" ? t.epci : t.c, ind = a.ind[0];
    if (!code || !ind) return;
    var meta = META ? Promise.resolve(META) : fetch(racine + "presentation/reponses.json").then(function (r) { return r.json(); }).then(function (m) { META = m; return m; });
    Promise.all([lire(lv, code), meta]).then(function (x) {
      var j = x[0];
      // un indicateur publié seulement au département répond au département de rattachement, comme la fiche ; publié
      // seulement par région, à la région de ce département (contre-audit du 8 novembre 2026)
      function region(d) { return d && d.reg ? lire("reg", d.reg).then(function (r) { return r && r.ind[ind.c] ? [r, "reg", d.reg] : null; }) : Promise.resolve(null); }
      if (!j || j.ind[ind.c]) return [j, x[1], null];
      if (j.dep) return lire("dep", j.dep).then(function (d) {
        if (d && d.ind[ind.c]) return [j, x[1], [d, "dep", j.dep]];
        return region(d).then(function (r) { return [j, x[1], r]; });
      });
      if (lv === "dep") return region(j).then(function (r) { return [j, x[1], r]; });
      return [j, x[1], null];
    }).then(function (x) {
      var j = x[0], M = x[1][ind.c] || [ind.nm.toLowerCase(), ""], R = x[2], jd = R ? R[0] : null;
      if (numero !== demande || !j) return;
      var lieu = (j.dans || "dans " + j.nom) + (t.t === "com" && !seule(t) ? ", dont " + t.nm + " fait partie" : t.via ? ", dont " + t.via + " fait partie" : "");
      var src = jd || j, v = src.ind[ind.c];
      var bloc = document.createElement("div"); bloc.className = "reponse";
      var ou = !jd ? lieu : (jd.dans || "dans " + jd.nom) + (R[1] === "dep" ? ", département de rattachement " : ", région ") +
        (j.de || "de " + j.nom) + (R[1] === "dep" ? " (indicateur publié par département)" : " (indicateur publié par région)");
      // sans valeur, ce que la fiche écrit (« non diffusé », « non publié »), jamais une unité seule (contre-audit)
      if (!v || (v[0] !== "aucun" && !v[1])) {
        bloc.innerHTML = '<span class="n">–</span><span class="t">' + esc(ind.nm.split(", pour ")[0]) + " : " + esc(v && v[6] ? v[6] : "pas de valeur publiée") + " " + esc(ou) + ".</span>" +
          (v && v[3] ? '<span class="r"><b class="sig">!</b> ' + esc(v[3]) + "</span>" : "");
      }
      else {
        var prof = v[7] === "prof" || v[7] === "lieux", gros, phrase;
        // « Pédopsychiatre : aucun inscrit dans … », « CAARUD : aucune structure dans … », jamais un 0 seul
        if (v[0] === "aucun") { gros = v[7] === "lieux" ? "aucune" : "aucun"; phrase = esc(ind.nm.split(", pour ")[0]) + " : " + esc(v[6] || "aucun") + " " + esc(ou); }
        else {
          gros = prof && v[0] ? v[0] : (v[1] || "–");
          // la phrase de la tuile de la fiche : « psychiatres dans la CA Rodez Agglomération, soit 4,8 pour 10 000 habitants »
          // au singulier pour un seul inscrit (M[2]) ; un type de lieu s'écrit comme la ligne de la fiche, « Maternités : 1 dans … »
          // un nom qui porte une virgule se referme par une autre : « psychiatres, en établissement psychiatrique, dans … »
          var nomP = v[0] === "1" && M[2] ? M[2] : M[0]; if (nomP.indexOf(", ") > 0) nomP += ",";
          phrase = v[7] === "prof" && v[0] ? esc(nomP) + " " + esc(ou) + ", soit " + esc(v[1]) + " " + esc(M[1])
            : v[7] === "lieux" && v[0] ? esc(M[0]) + " : " + esc(v[0]) + " " + esc(ou) + ", soit " + esc(v[1]) + " " + esc(M[1])
            : esc(ind.nm) + " : " + esc(v[1]) + (M[1] && M[1] !== "%" ? " " + esc(M[1]) : (M[1] === "%" ? "\u202f%" : "")) + " " + esc(ou);
          if (v[6]) phrase += " (" + esc(v[6]) + ")";
        }
        // le repère d'une distance ou d'un temps avec son unité, comme la fiche (« 6,3 km »)
        var uRef = M[1] === "km" || M[1] === "min" ? " " + M[1] : "";
        bloc.innerHTML = '<span class="n">' + esc(gros) + "</span>" + '<span class="t">' + phrase + "</span>" +
          // la limite dans la même ligne de notes, à la ligne : la grille de la réponse garde quatre lignes
          '<span class="r">' + esc(v[2]) + (v[4] ? (v[2] ? ". " : "") + esc(v[4]) + " : " + esc(v[5]) + esc(uRef) : "") +
          (v[3] ? '<br><b class="sig">!</b> ' + esc(v[3]) : "") + "</span>" +
          '<span class="s">Chiffres calculés comme ceux des fiches, ' + esc(((jd || j).pop || 0).toLocaleString("fr-FR")) + " habitants.</span>";
      }
      var fl = jd ? R[1] : lv, fc = jd ? R[2] : code, fj = jd || j;
      var tc = t.t === "com" ? t : t.com || null;
      var l = document.createElement("span"); l.className = "l";
      l.innerHTML = '<a href="' + esc(racine + "territoire/" + fl + "/" + fc + ".html") + '">Fiche ' + esc(fj.de || "de " + fj.nom) + "</a>" +
        '<a href="' + esc(adresse(ind)) + '">' + esc(ind.nm) + " : carte et définition</a>" +
        // autour d'un arrondissement : autour de sa commune, la seule que connaît la page « Autour d'un lieu »
        (tc ? '<a href="' + esc(racine + "zone.html#lieu=" + (tc.pc || tc.c) + "&rayon=10") + '">' + esc(autour(tc.pc ? comNom[tc.pc] || tc.nm : tc.nm)) + "</a>" : "");
      bloc.appendChild(l);
      // une seule apostrophe dans la réponse et ses liens, la droite, comme le reste du texte des fiches
      bloc.innerHTML = bloc.innerHTML.replace(/’/g, "'");
      // sous la phrase qui dit que la recherche a été approchée, quand elle l'a été
      var ap = sortie.querySelector(":scope > p.approche") || sortie.querySelector(":scope > p.aide-numeros");   // sous la ligne d'aide
      sortie.insertBefore(bloc, ap ? ap.nextSibling : sortie.firstChild);
      // les autres lieux du même nom, proposés sous la réponse (« Saint-Denis » : La Réunion et la Seine-Saint-Denis)
      if (a.homonymes && a.homonymes.length) {
        var g = document.createElement("div"); g.className = "groupes";
        g.innerHTML = groupe("Autres lieux de ce nom", a.homonymes, 8).replace(/’/g, "'");
        bloc.parentNode.insertBefore(g, bloc.nextSibling);
      }
      annoncer();
    }).catch(function () {});
  }
  function montrer() {
    var q = champ.value, numero = ++demande;
    if (!q.trim()) { sortie.innerHTML = ""; return; }
    if (!idx) { charger().then(montrer); return; }
    // « rapport », « fiche » ou « dossier », seuls ou suivis d'un lieu (maquette validée le 15 décembre 2026)
    var ac = lireAcces(q), hA = ac ? accesDirect(ac) : null;
    if (hA) { sortie.innerHTML = hA; annoncer(); return; }
    var r = trouver(q), a = analyser(q), L = lecteur(q); fusion(r, L);
    var s = (a || L.partie.length || r.terr.length || r.ind.length || r.q.length || r.page.length) ? null : separer(q);
    // une page désignée par la table (« nouveautés », le journal) passe avant les territoires et les indicateurs
    var dab = L.page.length && !L.ind.length;
    var h = groupe("Sur la fiche", L.partie, 3) + (dab ? groupe("Pages et outils", r.page, 4) + groupe("Questions", r.q, 4) + groupe("Territoires", r.terr, 5) + groupe("Indicateurs", r.ind, 5)
      : groupe("Territoires", r.terr, 5) + groupe("Indicateurs", r.ind, 6) + groupe("Questions", r.q, 4) + groupe("Pages et outils", r.page, 4));
    // sans réponse directe ni résultat pour toute la phrase, l'indicateur et le lieu proposés chacun de leur côté
    var avant = s ? '<p class="vide">Pas de réponse directe pour cette recherche : choisissez l\'indicateur, puis le territoire.</p>' : "";
    if (s) h = groupe("Indicateurs", s.ind, 5) + groupe("Territoires", s.terr, 5);
    // une seule apostrophe dans tout le panneau, la droite (contre-audit du 8 novembre 2026)
    // une recherche qui mène aux indicateurs du suicide : la ligne du 3114 au-dessus des résultats (décision du
    // 23 novembre 2026)
    // rien pour toute la phrase : des résultats approchants, en le disant, plutôt que rien
    var x = !h && !a ? approche(q) : null;
    if (x) {
      var cite = function (l) { return "« " + l.map(esc).join(" », « ") + " »"; };
      h = groupe("Indicateurs", x.ind, 6) + groupe("Questions", x.q, 4) + groupe("Pages et outils", x.page, 4) + groupe("Territoires", x.terr, 5);
      avant = '<p class="vide approche">' + (x.sans.length ? "Résultats pour " + cite(x.mots) + ", sans " + cite(x.sans) + ", qui ne correspond" + (x.sans.length > 1 ? "ent" : "") + " à rien sur le site."
        : "Rien ne répond à toute la phrase. Résultats approchants, pour " + cite(x.mots) + ".") + "</p>";
      a = x.a;
      // la ligne du 3114 suit les indicateurs du suicide, même trouvés de façon approchée (décision du 23 novembre 2026)
      if (x.ind.some(function (e) { return ((D.mots || {}).aide || []).indexOf(e.c) >= 0; })) L.aide = true;
    }
    // la ligne des numéros d'aide, une seule source (pipeline/aide.py, window.UC_AIDE), validée le 2 décembre 2026 :
    // dès qu'un indicateur de la famille est montré (liste, réponse directe, recherche séparée), ou que la recherche
    // nomme le 3114 ou l'automutilation (audit du 3 décembre 2026 : « suicides Lozère » répondait sans elle)
    var AH = (window.UC_AIDE || {}).html || (D.mots || {}).aide_html, AI = (window.UC_AIDE || {}).ids || (D.mots || {}).aide || [];
    var deLaFamille = function (l) { return (l || []).some(function (e) { return e && AI.indexOf(e.c) >= 0; }); };
    if (deLaFamille(r.ind.slice(0, 6)) || deLaFamille(L.ind) || (s && deLaFamille(s.ind.slice(0, 5))) || (a && deLaFamille(a.ind.slice(0, 1)))
        || /3114|automutil|suicid/.test(base(q))) L.aide = true;
    if (L.aide && AH) avant = AH + avant;
    // la ligne des violences dès qu'un indicateur des victimes ou des lieux d'aide est montré (18 décembre 2026)
    var AV = (window.UC_AIDE || {}).victimes || {};
    var deV = function (l) { return (l || []).some(function (e) { return e && (AV.prefixes || []).some(function (p) { return String(e.c || "").indexOf(p) === 0; }); }); };
    if (AV.html && (deV(r.ind.slice(0, 6)) || deV(L.ind) || (s && deV(s.ind.slice(0, 5))) || (a && deV(a.ind.slice(0, 1))))) avant = AV.html + avant;
    sortie.innerHTML = h || x ? avant + (h ? '<div class="groupes">' + h.replace(/’/g, "'") + "</div>" : "") : (a ? (L.aide && AH ? AH : "") : (L.aide && AH) ? AH :'<p class="vide">Rien ne porte ce nom. Essayez le début d\'un nom de commune, un code postal, ou un mot comme « CMP », « revenu » ou « logement ».</p>');
    annoncer();
    if (a) reponse(a, numero);
  }
  // le compte des résultats lu par les lecteurs d'écran, plutôt que toute la liste à chaque frappe
  function annoncer() {
    var n = sortie.querySelectorAll(".groupes li").length, r = sortie.querySelector(".reponse");
    if (etat) etat.textContent = !champ.value.trim() ? "" : r ? "Une réponse directe" + (n ? ", puis " + n + " résultat" + (n > 1 ? "s" : "") : "") + "."
      : (n ? n + " résultat" + (n > 1 ? "s" : "") : "Aucun résultat") + ".";
  }
  function ouvrir(o) {
    panneau.hidden = !o; bouton.setAttribute("aria-expanded", String(o));
    if (o) { charger(); champ.focus(); } else bouton.focus();
  }
  bouton.addEventListener("click", function () { ouvrir(panneau.hidden); });
  champ.addEventListener("input", function () { clearTimeout(minuterie); minuterie = setTimeout(montrer, 120); });
  // Échap ferme le panneau d'où que soit le focus ; les flèches passent d'un lien à l'autre ; Entrée dans le champ suit
  // la fiche de la réponse directe quand elle est là, sinon le premier résultat
  panneau.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") { ev.preventDefault(); ouvrir(false); return; }
    if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") return;
    var liens = [].slice.call(sortie.querySelectorAll("a")); if (!liens.length) return;
    var k = liens.indexOf(document.activeElement);
    ev.preventDefault();
    if (ev.key === "ArrowDown") (k < 0 ? liens[0] : liens[Math.min(liens.length - 1, k + 1)]).focus();
    else if (k <= 0) champ.focus(); else liens[k - 1].focus();
  });
  champ.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") { var a = sortie.querySelector(".reponse .l a") || sortie.querySelector("a"); if (a) location.href = a.href; }
  });
  // fonctions reprises par le contrôle de la recherche (outils/controle_recherche.py), qui l'essaie dans le navigateur
  window.UbiChercher = { charger: charger, analyser: analyser, chercher: function (q) { champ.value = q; montrer(); } };
})();

// Texte d'aide des champs, sur toutes les pages : le plus long qui tient dans le champ, sinon une forme plus courte, de
// la plus longue à la plus courte (table ci-dessous, rangée par texte d'aide complet, ou attribut data-aide-courte aux
// formes séparées par « | »). Refait à chaque largeur, quand la police arrive et quand un champ s'ouvre : un texte
// d'aide n'est jamais coupé (« Commune, code postal, indicateu » de l'accueil au téléphone, 26 novembre 2026 ;
// outils/controle_finition.js le vérifie sur toutes les pages contrôlées, ordinateur et téléphone).
(function () {
  var COURTES = {
    "Une commune, un territoire, un indicateur, une question": ["Commune, territoire, indicateur", "Commune ou indicateur"],
    "Commune, code postal ou territoire": ["Commune ou territoire"],
    "un département, par son nom ou son numéro": ["un département, nom ou numéro", "nom ou numéro"]
  };
  var c = document.createElement("canvas").getContext("2d");
  function tient(el, t) {
    var s = getComputedStyle(el);
    c.font = s.fontStyle + " " + s.fontWeight + " " + s.fontSize + " " + s.fontFamily;
    return c.measureText(t).width <= el.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - (parseFloat(s.textIndent) || 0) + 0.5;
  }
  function ajuster() {
    document.querySelectorAll("input[placeholder]").forEach(function (el) {
      if (el.dataset.aide == null) el.dataset.aide = el.getAttribute("placeholder") || "";
      var autres = el.dataset.aideCourte ? el.dataset.aideCourte.split("|") : COURTES[el.dataset.aide];
      if (!autres || !el.clientWidth) return;
      var formes = [el.dataset.aide].concat(autres);
      var t = formes.filter(function (f) { return tient(el, f); })[0] || formes[formes.length - 1];
      if (el.placeholder !== t) el.placeholder = t;
    });
  }
  var attente = 0;
  function bientot() { if (!attente) attente = setTimeout(function () { attente = 0; ajuster(); }, 30); }
  window.UbiAides = ajuster;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ajuster); else ajuster();
  addEventListener("load", ajuster); addEventListener("resize", bientot);
  document.addEventListener("click", bientot); document.addEventListener("focusin", bientot);
  if (document.fonts) document.fonts.ready.then(ajuster);
  // et quand un champ change de largeur sans que la fenêtre change (mise en page qui se règle après le chargement)
  if (window.ResizeObserver) { var o = new ResizeObserver(bientot);
    var suivre = function () { document.querySelectorAll("input[placeholder]").forEach(function (el) { o.observe(el); }); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", suivre); else suivre(); }
})();
