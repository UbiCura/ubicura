// « Effectifs ou population : d'où vient l'évolution de la densité » (maquette validée le 12 décembre 2026,
// prototypes/evolution_densite_2026-12-12/). Le nuage, sa clé, la phrase, le « Comment lire » et le « À savoir » sont
// préparés par la construction (pipeline/decomposition.py, données DD) ; ce fichier choisit la profession et le
// territoire, et dessine la courbe du territoire en base 100, le calcul de decomposition.points_courbe.
const D_COUL = {baisse: "var(--d1, #B4380A)", hausse: "var(--d6, #3B32A8)", stable: "var(--d3, #ACAEB2)"};
const D_DISCRET = "var(--muted, #5B6275)", D_LIGNE = "var(--line, #E6E8EE)";
const dEsc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const dNombre = (v, d) => fr.format(`,.${d || 0}f`)(v);
// indice base 100 : une décimale près de 100 (la couleur s'y joue à 1 % près), l'entier ailleurs
const dValeur = v => dNombre(v, v >= 98 && v <= 102 ? 1 : 0);
const dPas = v => { const e = 10 ** Math.floor(Math.log10(v)), m = v / e; return e * (m > 7 ? 10 : m > 3.5 ? 5 : m > 1.5 ? 2 : 1); };
const dNom = c => c === "FR" ? "France" : `${DD.noms[c]} (${c})`;

function dPoints(serie) {
  const [, e0, p0] = serie[0];
  return {e: serie.map(([a, e]) => [a, 100 * e / e0]), p: serie.map(([a, , q]) => [a, 100 * q / p0]),
          d: serie.map(([a, e, q]) => [a, 100 * (e / q) / (e0 / p0)])};
}

// trois courbes : professionnels et habitants (tirets) en encre discrète, la densité seule en couleur, celle de la règle
// du nuage ; valeur puis nom au bout de chaque courbe ; « ! » ocre sur 2024 (extraction de septembre reconstituée)
function dCourbe(serie, lab, nom, sens) {
  const pts = dPoints(serie), a0 = serie[0][0], aN = serie.at(-1)[0];
  const vals = [...pts.e, ...pts.p, ...pts.d].map(q => q[1]).concat([100]);
  const pas = dPas((Math.max(...vals) - Math.min(...vals)) / 4 || 1);
  let lo = Math.floor(Math.min(...vals) / pas) * pas, hi = Math.ceil(Math.max(...vals) / pas) * pas;
  if (lo === 100) lo -= pas; if (hi === 100) hi += pas;
  const c = D_COUL[sens] || D_COUL.stable, fs = Math.round(12.5 * 640 / 774 * 10) / 10;
  const st = {e: [D_DISCRET, 1.3, null, lab, D_DISCRET], p: [D_DISCRET, 1.1, "4 3", "Habitants", D_DISCRET],
              d: [c, 2.6, null, "Densité", sens === "stable" ? D_DISCRET : c]};
  const etiq = Object.fromEntries(Object.keys(pts).map(k => [k, `${dValeur(pts[k].at(-1)[1])}  ${st[k][3]}`]));
  const W = 640, H = 260, g = 44, hh = 30, b = 40, d = Math.round(Math.max(96, Math.max(...Object.values(etiq).map(t => t.length)) * fs * .56 + 12));
  const X = a => g + (a - a0) / ((aN - a0) || 1) * (W - g - d);
  const Y = v => { v = Math.min(Math.max(v, lo), hi); return H - b - (v - lo) / ((hi - lo) || 1) * (H - hh - b); };
  const el = [];
  for (let v = lo; v <= hi + 1e-9; v += pas) {
    const cent = Math.abs(v - 100) < 1e-9;
    el.push(`<line x1="${g}" y1="${Y(v).toFixed(1)}" x2="${W - d}" y2="${Y(v).toFixed(1)}" stroke="${cent ? D_DISCRET : D_LIGNE}" stroke-width="${cent ? .8 : .6}"/>`,
            `<text x="${g - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end" fill="${D_DISCRET}" font-size="${Math.round(11.5 * 640 / 774 * 10) / 10}">${dNombre(v)}</text>`);
  }
  const annees = serie.map(q => q[0]);
  const marques = [...new Set([a0, aN, ...annees.filter(a => (a - a0) % 2 === 0 && aN - a >= 2)])].sort();
  marques.forEach(a => el.push(`<text x="${X(a).toFixed(1)}" y="${H - b + 20}" text-anchor="${a === a0 ? "start" : a === aN ? "end" : "middle"}" fill="${D_DISCRET}" font-size="${Math.round(11.5 * 640 / 774 * 10) / 10}">${a}</text>`));
  if (annees.includes(2024))
    el.push(`<text x="${X(2024).toFixed(1)}" y="${H - b + 34}" text-anchor="middle" font-size="${fs}" font-weight="700" fill="var(--signal, #8A5A0E)"><title>En 2024, la DREES a reconstitué la situation au 1er janvier à partir d’une extraction du répertoire de septembre.</title>!</text>`);
  el.push(`<text x="${g}" y="${hh - 12}" fill="${D_DISCRET}" font-size="${Math.round(11.5 * 640 / 774 * 10) / 10}">Base 100 en ${a0}</text>`);
  for (const k of ["p", "e", "d"]) {
    const [col, w, tir] = st[k];
    el.push(`<path d="M${pts[k].map(([a, v]) => `${X(a).toFixed(1)},${Y(v).toFixed(1)}`).join("L")}" fill="none" stroke="${col}" stroke-width="${w}"${tir ? ` stroke-dasharray="${tir}"` : ""}/>`);
  }
  // étiquettes écartées d'au moins une ligne, tenues entre le haut et le bas du cadre
  const ecart = fs + 3, bouts = Object.keys(pts).map(k => [Y(pts[k].at(-1)[1]), k]).sort((x, y) => x[0] - y[0]);
  for (let i = 1; i < 3; i++) bouts[i][0] = Math.max(bouts[i][0], bouts[i - 1][0] + ecart);
  bouts[2][0] = Math.min(bouts[2][0], H - b - 2);
  for (const i of [1, 0]) bouts[i][0] = Math.min(bouts[i][0], bouts[i + 1][0] - ecart);
  bouts[0][0] = Math.max(bouts[0][0], hh);
  bouts.forEach(([y, k]) => el.push(`<text x="${(W - d + 8).toFixed(1)}" y="${(y + 4).toFixed(1)}" font-size="${fs}" fill="${st[k][4]}"${k === "d" ? ' font-weight="600"' : ""}>${dEsc(etiq[k])}</text>`));
  // une cible par année, posée sur la densité, pour l'infobulle de la page
  serie.forEach(([a, e, q], i) => el.push(`<circle class="d-an" data-i="${i}" cx="${X(a).toFixed(1)}" cy="${Y(pts.d[i][1]).toFixed(1)}" r="7" fill="transparent"/>`));
  const titre = `${lab}, habitants et densité, base 100 en ${a0}, ${nom}`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${dEsc(titre)}" font-family="Work Sans, system-ui, sans-serif"><title>${dEsc(titre)}</title>${el.join("")}</svg>`;
}

// territoire choisi repéré sur le nuage : cercle en tirets et nom, posé au-dessus des autres points
function dMarquer(nuage, c) {
  nuage.querySelectorAll(".marque-choix").forEach(e => e.remove());
  const e = c === "FR" ? null : nuage.querySelector(`circle[data-code="${c}"]`); if (!e) return;
  const x = +e.getAttribute("cx"), y = +e.getAttribute("cy"), ns = "http://www.w3.org/2000/svg", g = document.createElementNS(ns, "g");
  g.setAttribute("class", "marque-choix");
  g.innerHTML = `<circle cx="${x}" cy="${y}" r="8" fill="none" stroke="var(--bg)" stroke-width="5"/><circle cx="${x}" cy="${y}" r="8" fill="none" stroke="var(--ink)" stroke-width="1.6" stroke-dasharray="3 2"/>`;
  const t = document.createElementNS(ns, "text"), droite = x < nuage.viewBox.baseVal.width * .7;
  [["x", droite ? x + 12 : x - 12], ["y", y - 9], ["text-anchor", droite ? "start" : "end"], ["font-size", "13"], ["font-weight", "600"],
   ["fill", "var(--ink)"], ["stroke", "var(--bg)"], ["stroke-width", "3.5"], ["paint-order", "stroke"]].forEach(([k, v]) => t.setAttribute(k, v));
  t.textContent = dNom(c); g.appendChild(t);
  e.parentNode.appendChild(e); nuage.appendChild(g);
}

function decompositionE() {
  if (typeof DD === "undefined" || !DD || !document.getElementById("decomposition")) return;
  if (!DD.par[ETAT.dProf]) ETAT.dProf = DD.profs[0][0];
  const P = DD.par[ETAT.dProf], q = P.lab.toLowerCase();
  // le territoire est gardé au changement de profession, et écrit dans l'adresse
  if (!P.series[ETAT.dTerr]) ETAT.dTerr = "FR";
  const apres = () => { decompositionE(); ecrireAdresse("decomposition"); };
  choix("dProf", DD.profs, p => p === ETAT.dProf, p => { ETAT.dProf = p; }, apres);
  document.getElementById("dLire").innerHTML = P.lire;
  document.getElementById("dResultat").textContent = P.phrase;
  document.getElementById("dLeg").textContent = `${P.libelle} et habitants, évolution de ${P.a0} à ${P.a1} par département, d’après les séries de la DREES et les estimations de population de l’INSEE`;
  const corps = document.getElementById("dNuage"); corps.innerHTML = P.nuage + P.cle;
  const nuage = corps.querySelector("svg");
  // nuage : une ligne par département dans le CSV de « Citer et exporter »
  donneesFigure("figDecomp", `evolution_densite_${ETAT.dProf}.csv`, [["code", "territoire", `professionnels_${P.a0}`, `professionnels_${P.a1}`, `habitants_${P.a0}`, `habitants_${P.a1}`, "evolution_densite", "lecture"],
    ...Object.entries(P.series).map(([c, s]) => { const a = s[0], z = s.at(-1); return [c, dNom(c), a[1], z[1], a[2], z[2], (z[1] / z[2]) / (a[1] / a[2]) - 1, P.sens[c]]; })]);
  const sel = document.getElementById("dTerr");
  const codes = ["FR", ...Object.keys(P.series).filter(c => c !== "FR").sort()];
  sel.innerHTML = codes.map(c => `<option value="${c}">${dEsc(dNom(c))}</option>`).join("");
  sel.value = ETAT.dTerr;
  sel.onchange = () => { ETAT.dTerr = sel.value; montrerC(); ecrireAdresse("decomposition"); };
  nuage.querySelectorAll("circle[data-code]").forEach(e => { e.style.cursor = "pointer";
    e.addEventListener("click", () => { ETAT.dTerr = e.dataset.code; sel.value = ETAT.dTerr; montrerC(); ecrireAdresse("decomposition"); }); });
  document.getElementById("dDensite").textContent = P.densite;
  document.getElementById("dSavoir").innerHTML = P.savoir;
  function montrerC() {
    const c = ETAT.dTerr, s = P.series[c], [a0, e0] = s[0], [a1, e1] = s.at(-1), pts = dPoints(s);
    const fig = document.getElementById("dCourbe");
    fig.innerHTML = dCourbe(s, P.lab, dNom(c), P.sens[c]);
    document.getElementById("dLegC").innerHTML = `${dEsc(P.libelle)}, habitants et densité, année par année, base 100 en ${a0} : <span class="terr">${dEsc(dNom(c))}, ${dNombre(e0)} ${dEsc(q)} en ${a0}, ${dNombre(e1)} en ${a1}</span>, d’après les séries de la DREES et les estimations de population de l’INSEE`;
    document.getElementById("dAlerte").innerHTML = e0 < DD.petit ? `<span class="signal">!</span> Moins de ${DD.petit} professionnels au départ : quelques personnes suffisent à faire varier la courbe.` : "";
    fig.querySelectorAll("circle.d-an").forEach(t => {
      const i = +t.dataset.i, [a, e, h] = s[i];
      t.addEventListener("mousemove", ev => montrer(ev, `<b>${a}</b><div class="l"><span>${dEsc(cap(q))}</span><span>${dNombre(e)}</span></div><div class="l"><span>Habitants</span><span>${dNombre(h)}</span></div><div class="l"><span>Densité, base 100 en ${a0}</span><span>${dValeur(pts.d[i][1])}</span></div>`));
      t.addEventListener("mouseleave", cacher); });
    donneesFigure("figCourbe", `evolution_densite_${ETAT.dProf}_${c}.csv`, [["annee", "professionnels", "habitants", "indice_professionnels", "indice_habitants", "indice_densite"],
      ...s.map(([a, e, h], i) => [String(a), e, h, pts.e[i][1], pts.p[i][1], pts.d[i][1]])]);
    dMarquer(nuage, c);
  }
  montrerC();
  if (window.cesure) window.cesure(document.getElementById("decomposition"));
}
