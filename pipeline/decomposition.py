"""« Effectifs ou population : d'où vient l'évolution de la densité », fenêtre d'Explorer (maquette validée le
12 décembre 2026, « Oui je trouve ça bien » pour le nuage, « oui j'aime bien la courbe » pour la courbe,
prototypes/evolution_densite_2026-12-12/ ; audit docs/archives/audits/audit_figures_inedites_2026-12-10.md, proposition 1.3).

Nuage des départements, évolution des habitants en abscisse et des professionnels en ordonnée, échelles logarithmiques,
diagonale d'égale densité, zone ombrée des professionnels en hausse moins vite que les habitants ; règle « en baisse » du
site (config.SEUIL_BAISSE_DENSITE) ; Mayotte écartée des points, comptée dans le repère France. Sous le nuage, la courbe
du territoire choisi, en base 100 la première année (dessinée par gabarits/explorer_evolution.js, d'après
points_courbe). Tout le texte et tous les comptes sont faits ici, une seule fois ; la page ne fait que les montrer.

Données : evolution_offre.csv de la version (séries de la DREES, estimations de population de l'INSEE).
"""
from __future__ import annotations

import math
import re
from html import escape
from pathlib import Path

import pandas as pd

from . import affichage as AF, config
from .graphiques import DISCRET, ENCRE, LIGNE, Figure
from .lecture import nombre

NB = " "
SEUIL_PETIT = 20   # moins de 20 professionnels la première année : cercle vide, quelques personnes font l'évolution
CORAIL, GRIS, INDIGO = "var(--d1, #B4380A)", "var(--d3, #ACAEB2)", "var(--d6, #3B32A8)"
PROFS = [("psychiatre", "Psychiatres"), ("medecin_generaliste", "Médecins généralistes"), ("pediatre", "Pédiatres"),
         ("gynecologue", "Gynécologues"), ("ophtalmologue", "Ophtalmologues"), ("chirurgien_dentiste", "Chirurgiens-dentistes"),
         ("pharmacien", "Pharmaciens"), ("sage_femme", "Sages-femmes"), ("masseur_kinesitherapeute", "Masseurs-kinésithérapeutes")]
FICHIER = "evolution_offre.csv"
QUESTION = "L’évolution de la densité depuis 2016 tient-elle aux professionnels ou aux habitants ?"
TITRE = "Effectifs ou population : d’où vient l’évolution de la densité"


def signe(x, dec=1) -> str:
    """Évolution en pourcentage, arrondie avant de choisir le signe (jamais « +0,0 % » ni « −0,0 % »)."""
    v = round(100 * x, dec)
    return ("+" if v > 0 else "") + nombre(v if v else 0.0, dec) + NB + "%"


def de(mot: str) -> str:
    return ("d’" if mot[:1].lower() in "aeiouyéèêh" else "de ") + mot


def departements(n: int) -> str:
    return f"{n} département" + ("s" if n > 1 else "")


def lire_series(dossier: Path) -> pd.DataFrame | None:
    f = Path(dossier) / FICHIER
    if not f.exists():
        return None
    return pd.read_csv(f, sep=";", dtype={"code": str}, encoding="utf-8-sig", decimal=",")


def calculs(t: pd.DataFrame, prof: str, noms: dict) -> dict:
    """Comptes du nuage pour une profession : points des départements (Mayotte écartée), repère France, règle du site."""
    t = t[t["prof"] == prof]
    a0 = int(t[t["niveau"] == "FR"]["annee"].min())
    a1 = int(t["annee"].max())
    lignes = []
    for niv in ("dep", "FR"):
        g = t[t["niveau"] == niv]
        a, b = g[g["annee"] == a0].set_index("code"), g[g["annee"] == a1].set_index("code")
        for code in a.index.intersection(b.index):
            if code in config.DEPARTEMENTS_EXCLUS_CROISEMENTS:
                continue
            e0, e1, p0, p1 = a.at[code, "effectif"], b.at[code, "effectif"], a.at[code, "population"], b.at[code, "population"]
            lignes.append({"niveau": niv, "code": code, "nom": "France" if niv == "FR" else noms.get(code, code),
                           "e0": int(e0), "e1": int(e1), "ee": e1 / e0 - 1, "ep": p1 / p0 - 1,
                           "ed": (e1 / p1) / (e0 / p0) - 1})
    d = pd.DataFrame(lignes)
    dep, fr = d[d["niveau"] == "dep"], d[d["niveau"] == "FR"].iloc[0]
    s = config.SEUIL_BAISSE_DENSITE
    bas, haut = dep["ed"] < s, dep["ed"] > -s
    moins, egal, plus = dep["e1"] < dep["e0"], dep["e1"] == dep["e0"], dep["e1"] > dep["e0"]
    der = t[(t["niveau"] == "FR") & (t["annee"] == a1)]
    return {"a0": a0, "a1": a1, "dep": dep, "fr": fr, "n": len(dep),
            "libelle": re.sub(r", (y compris .+)$", r" (\1)", t["libelle"].iloc[0]).replace("'", "’"),
            "fac": AF.unite_prof(float(der["effectif"].sum()), float(der["population"].sum())),
            "baisse": int(bas.sum()), "baisse_moins": int((bas & moins).sum()), "baisse_egal": int((bas & egal).sum()),
            "baisse_plus": int((bas & plus).sum()), "hausse": int(haut.sum()), "hausse_plus": int((haut & plus).sum()),
            "hausse_egal": int((haut & egal).sum()), "hausse_moins": int((haut & moins).sum()),
            "stable": int((~bas & ~haut).sum()), "petits": int((dep["e0"] < SEUIL_PETIT).sum())}


def sens(ed: float) -> str:
    """« baisse », « stable » ou « hausse », la règle du site (config.SEUIL_BAISSE_DENSITE)."""
    s = config.SEUIL_BAISSE_DENSITE
    return "baisse" if ed < s else "hausse" if ed > -s else "stable"


def couleur(ed: float) -> str:
    return {"baisse": CORAIL, "hausse": INDIGO, "stable": GRIS}[sens(ed)]


def graduations(lo: float, hi: float) -> list[float]:
    """Graduations en pourcentage d'évolution, lisibles et pas trop serrées, entre deux évolutions."""
    cands = [-.5, -.4, -.3, -.2, -.1, -.05, 0, .05, .1, .2, .3, .5, 1, 1.5, 2, 3]
    g = [v for v in cands if lo <= v <= hi]
    while len(g) > 8:
        g = [v for k, v in enumerate(g) if v == 0 or k % 2 == 0]
    return g


def nuage(C: dict, lab: str) -> str:
    """Nuage des départements, échelles logarithmiques, l'axe vertical réglé sur les évolutions de la profession."""
    dep, fr = C["dep"], C["fr"]
    L = math.log
    x0, x1 = L(1 + min(-.08, dep["ep"].min() - .01)), L(1 + max(.14, dep["ep"].max() + .01))
    y0, y1 = L(1 + min(x0 - .02, dep["ee"].min() - .03, -.05)), L(1 + max(.15, dep["ee"].max() + .05))
    y0, y1 = min(y0, x0 - .02), max(y1, x1 + .02)
    f = Figure(640, 380, (58, 16, 40, 44))
    f.echelles(x0, x1, y0, y1)
    # zone ombrée : professionnels en hausse, moins vite que les habitants (entre l'horizontale 0 et la diagonale, x > 0)
    f.ajout('<path d="M' + "L".join(f"{f.X(x):.1f},{f.Y(y):.1f}" for x, y in [(0, 0), (x1, 0), (x1, x1)])
            + 'Z" fill="var(--zone, #E3E5EC)"/>')
    for v in graduations(math.exp(y0) - 1, math.exp(y1) - 1):
        y = f.Y(L(1 + v))
        f.ligne(f.g, y, f.w - f.d, y, DISCRET if v == 0 else LIGNE, .8 if v == 0 else .6)
        f.texte(f.g - 6, y + 4, signe(v, 0), "end")
    for v in (-.05, 0, .05, .1):
        if x0 <= L(1 + v) <= x1:
            f.ligne(f.X(L(1 + v)), f.hh, f.X(L(1 + v)), f.h - f.b, DISCRET if v == 0 else LIGNE, .8 if v == 0 else .6)
            f.texte(f.X(L(1 + v)), f.h - f.b + 16, signe(v, 0), "middle")
    a, b = max(x0, y0), min(x1, y1)
    f.ligne(f.X(a), f.Y(a), f.X(b), f.Y(b), ENCRE, 1.2)
    f.texte(f.g, f.hh - 14, f"{lab}, évolution {C['a0']}-{C['a1']}")
    f.texte(f.w - f.d, f.h - 6, f"Habitants, évolution {C['a0']}-{C['a1']}", "end")
    for _, r in dep.sort_values("e0", ascending=False).iterrows():
        c = couleur(r["ed"])
        vide = r["e0"] < SEUIL_PETIT
        trait = "var(--muted, #5B6275)" if c == GRIS else "var(--bg, #fff)"
        titre = (f"{r['nom']} : {lab.lower()} {nombre(r['e0'])} en {C['a0']}, {nombre(r['e1'])} en {C['a1']} "
                 f"({signe(r['ee'])}), habitants {signe(r['ep'])}, densité {signe(r['ed'])}")
        f.ajout(f'<circle data-code="{r["code"]}" cx="{f.X(L(1 + r["ep"])):.1f}" cy="{f.Y(L(1 + r["ee"])):.1f}" r="4.2" '
                + (f'fill="var(--bg, #fff)" stroke="{c if c != GRIS else trait}" stroke-width="1.4"' if vide
                   else f'fill="{c}" stroke="{trait}" stroke-width="{1 if c == GRIS else .6}"')
                + f'><title>{escape(titre)}</title></circle>')
    fx, fy = f.X(L(1 + fr["ep"])), f.Y(L(1 + fr["ee"]))
    f.ajout(f'<circle data-code="FR" cx="{fx:.1f}" cy="{fy:.1f}" r="7.5" fill="none" stroke="{ENCRE}" stroke-width="1.8"><title>'
            f'France, Mayotte comprise : {lab.lower()} {signe(fr["ee"])}, habitants {signe(fr["ep"])}, densité '
            f'{signe(fr["ed"])}</title></circle>')
    return f.svg(f"{C['libelle']} et habitants, évolution de {C['a0']} à {C['a1']} par département, d'après les séries "
                 "de la DREES et les estimations de population de l'INSEE")


def cle(C: dict) -> str:
    """Clé en HTML, comme celle de la SAE (style.css, cles-statut), reprise par la figure agrandie au téléphone."""
    rond = 'style="background:{};border-radius:50%"'
    items = [(rond.format(CORAIL), f"densité en baisse de plus de 1{NB}%", C["baisse"]),
             ('style="background:var(--d3, #ACAEB2);border-radius:50%;box-shadow:inset 0 0 0 1px var(--muted)"',
              f"stable, à 1{NB}% près", C["stable"]),
             (rond.format(INDIGO), f"en hausse de plus de 1{NB}%", C["hausse"]),
             ('style="background:none;border-radius:50%;box-shadow:inset 0 0 0 1.5px var(--muted)"',
              f"cercle vide : moins de {SEUIL_PETIT} professionnels en {C['a0']}", C["petits"] or None),
             (f'style="background:none;border-radius:50%;box-shadow:inset 0 0 0 2px {ENCRE}"', "France", None),
             (f'style="background:{ENCRE};height:2px;width:18px"', "diagonale : densité inchangée", None),
             ('style="background:var(--zone, #E3E5EC);width:18px;box-shadow:inset 0 0 0 1px var(--line-fort)"',
              "zone ombrée : professionnels en hausse, moins vite que les habitants", None)]
    return ('<ul class="cles-statut">' + "".join(
        f'<li><i {s}></i><span>{escape(t)}' + (f' <span class="muted">({n})</span>' if n is not None else "") + "</span></li>"
        for s, t, n in items if not (t.startswith("cercle vide") and n is None)) + "</ul>")


def phrase(C: dict, q: str) -> str:
    """Phrase de tête : baisses, puis ce qu'elles doivent au nombre de professionnels ; hausses de même ; stables. Une
    branche à zéro n'est pas écrite. Aucun nom de territoire."""
    s = [f"De {C['a0']} à {C['a1']}, la densité {de(q)} a baissé de plus de 1{NB}% dans {departements(C['baisse'])} sur {C['n']}"]
    det = [x for x in (f"leur nombre a baissé dans {C['baisse_moins']}" if C["baisse_moins"] else "",
                       f"n’a pas changé dans {C['baisse_egal']}" if C["baisse_egal"] else "",
                       f"a augmenté moins vite que la population dans {C['baisse_plus']}" if C["baisse_plus"] else "") if x]
    if C["baisse"] and det:
        s[0] += " : " + (", ".join(det[:-1]) + " et " + det[-1] if len(det) > 1 else det[0])
    s[0] += "."
    h = f"Elle a augmenté de plus de 1{NB}% dans {departements(C['hausse'])}"
    det = [x for x in (f"avec plus {de(q)} dans {C['hausse_plus']}" if C["hausse_plus"] and (C["hausse_egal"] or C["hausse_moins"]) else "",
                       f"avec autant {de(q)} dans {C['hausse_egal']}" if C["hausse_egal"] else "",
                       f"avec moins {de(q)}, mais une population en baisse plus forte, dans {C['hausse_moins']}" if C["hausse_moins"] else "") if x]
    if C["hausse"]:
        s.append(h + (" : " + (", ".join(det[:-1]) + " et " + det[-1] if len(det) > 1 else det[0]) if det else
                      f", toujours avec plus {de(q)}") + ".")
    if C["stable"]:
        s.append(f"Elle est restée stable, à 1{NB}% près, dans {C['stable']}.")
    return " ".join(s)


def lire(C: dict, q: str) -> str:
    return ("<strong>Comment lire.</strong> Chaque point est un département. En abscisse, l'évolution du nombre "
            f"d'habitants de {C['a0']} à {C['a1']}, en ordonnée celle du nombre {de(q)}, au 1<sup>er</sup> janvier. Sur la "
            "diagonale, les deux ont évolué au même rythme et la densité n'a pas changé : au-dessus, elle a augmenté, "
            "au-dessous, elle a baissé. Les échelles sont logarithmiques : un doublement et une division par deux sont à "
            "la même distance de zéro, et l'écart vertical d'un point à la diagonale mesure l'évolution de la densité, où "
            "que soit le point. La zone ombrée réunit les départements où le nombre de professionnels a augmenté, moins "
            f"vite que la population. Un cercle vide signale moins de {SEUIL_PETIT} professionnels au départ ; sous 100, "
            f"une seule personne de plus ou de moins fait déjà varier la densité de plus de 1{NB}%. Les effectifs comptent "
            "des personnes, pas leur temps de travail, et la population n'est corrigée ni de l'âge ni des besoins. La "
            "figure sépare ce qui tient au nombre de professionnels et ce qui tient au nombre d'habitants ; elle ne dit "
            "pas pourquoi l'un ou l'autre a changé. Sous le nuage, la courbe suit le territoire choisi année par année, "
            f"en base 100 en {C['a0']} : le nombre {de(q)}, celui des habitants (tirets) et la densité, en couleur selon "
            "la règle du nuage (corail, gris, indigo). L'échelle s'adapte au territoire : la valeur écrite au bout de "
            "chaque courbe et la ligne 100 servent de repère, et la légende donne les effectifs.")


def densite_en_clair(C: dict, q: str) -> str:
    """Ce que veut dire « Densité » dans la courbe (décision du 12 décembre 2026, à la validation de la courbe)."""
    unite = "100 000" if C["fac"] == 100000 else "10 000"
    return (f"La densité est le nombre {de(q)} pour {unite} habitants ; en base 100, 97 veut dire 3{NB}% de moins "
            f"qu’en {C['a0']}, 105, 5{NB}% de plus.")


def savoir(C: dict, prof: str) -> str:
    return ("<strong>À savoir.</strong> " + config.LIMITES["evolution"]["texte"]
            .replace("L'évolution vient", "Les évolutions viennent").replace("1er janvier", "1<sup>er</sup> janvier")
            .replace("Les populations des trois dernières années sont provisoires.",
                     "Les séries de la DREES sont arrêtées au 1<sup>er</sup> janvier et rapportées aux estimations de "
                     "population de l'INSEE, quand les fiches lisent le répertoire du jour et la population du "
                     f"référentiel du site. Les populations des trois dernières années, dont {C['a1']}, sont provisoires.")
            + " Mayotte, dont la population de référence date de 2017, est exclue des points ; le repère France la compte."
            + (" Les masseurs-kinésithérapeutes ne sont suivis que depuis 2017, année de leur inscription au RPPS."
               if prof == "masseur_kinesitherapeute" else ""))


def points_courbe(serie: list) -> dict:
    """Les trois courbes en base 100 la première année : professionnels (e), habitants (p), densité (d). Référence du
    calcul que refait explorer_evolution.js, et que les tests vérifient."""
    _, e0, p0 = serie[0]
    return {"e": [(a, 100 * e / e0) for a, e, _ in serie], "p": [(a, 100 * q / p0) for a, _, q in serie],
            "d": [(a, 100 * (e / q) / (e0 / p0)) for a, e, q in serie]}


def series(t: pd.DataFrame, prof: str) -> dict:
    """Effectifs et habitants année par année, France et départements (Mayotte écartée)."""
    t = t[(t["prof"] == prof) & t["niveau"].isin(["dep", "FR"]) & ~t["code"].isin(config.DEPARTEMENTS_EXCLUS_CROISEMENTS)]
    return {c: [[int(a), int(e), int(p)] for a, e, p in g.sort_values("annee")[["annee", "effectif", "population"]].values]
            for c, g in t.groupby("code")}


def donnees(dossier: Path, noms: dict) -> dict | None:
    """Tout ce que la fenêtre montre, profession par profession : nuage et clé (SVG et HTML), phrase, « Comment
    lire », « À savoir », définition de la densité, évolution de la densité par territoire (couleur de la courbe), séries
    annuelles. None si le fichier manque."""
    t = lire_series(dossier)
    if t is None:
        return None
    par = {}
    for prof, lab in PROFS:
        if prof not in set(t["prof"]):
            continue
        C = calculs(t, prof, noms)
        q = lab.lower()
        S = series(t, prof)
        ed = {r.code: round(float(r.ed), 6) for r in C["dep"].itertuples()}
        ed["FR"] = round(float(C["fr"]["ed"]), 6)
        par[prof] = {"lab": lab, "libelle": C["libelle"], "a0": C["a0"], "a1": C["a1"], "phrase": phrase(C, q),
                     "lire": lire(C, q), "savoir": savoir(C, prof), "densite": densite_en_clair(C, q),
                     "nuage": nuage(C, lab), "cle": cle(C), "sens": {c: sens(v) for c, v in ed.items()},
                     "series": {c: s for c, s in S.items() if c == "FR" or c in ed}}
    if not par:
        return None
    return {"profs": [[p, l] for p, l in PROFS if p in par], "par": par, "petit": SEUIL_PETIT,
            "noms": {c: n for c, n in noms.items() if c not in config.DEPARTEMENTS_EXCLUS_CROISEMENTS},
            "question": QUESTION, "titre": TITRE}
