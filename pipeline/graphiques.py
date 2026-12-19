"""Graphiques des rapports, en SVG, dans le style de l'atlas. Les couleurs passent par les variables CSS du
site (avec une valeur par défaut, pour qu'un fichier SVG ouvert seul reste lisible). Un graphique par
analyse, comme le veut le format commun du chantier 4. Les figures sont écrites dans
resultats/AAAA-MM-JJ/graphiques/ et insérées dans les pages du site à la place des marqueurs
<!--GRAPHIQUE nom--> du rapport."""
from __future__ import annotations

import math
import re
from html import escape

import numpy as np
import pandas as pd

from . import affichage as AF
from . import config, lieux_profil
from .lecture import nombre as _nombre_brut
from .util import log


def nombre(x, d=0) -> str:
    """Nombre des figures, vrai signe moins (U+2212) pour une valeur négative (audit du 6 novembre 2026)."""
    s = _nombre_brut(x, d)
    return "−" + s[1:] if s.startswith("-") else s


# unité des densités de chaque profession dans les figures, la même que les fiches, l'atlas et Explorer : pour 100 000
# habitants pour une profession rare (affichage.unite_prof), posée par ecrire() d'après les effectifs de la France ;
# les valeurs restent calculées pour 10 000, seules les valeurs affichées sont ramenées à l'unité
_UNITES: dict = {}


def fac(p) -> int:
    return _UNITES.get(p, 10000)


def k_unite(p) -> float:
    """Multiplicateur d'une densité pour 10 000 vers l'unité d'affichage de la profession."""
    return fac(p) / 1e4


def unite(p) -> str:
    return AF.txt_unite(fac(p))


def dens_txt(p, v) -> str:
    """Densité pour 10 000 écrite dans l'unité de la profession, arrondis des fiches (affichage.nombre)."""
    return AF.nombre(None if v is None or not np.isfinite(v) else v * k_unite(p), "taux")


def poser_unites(agg, ref) -> None:
    nat = agg.national[agg.national["mode"] == "all"].set_index("prof")["n"]
    pop = float(ref.communes["pop"].sum())
    _UNITES.clear()
    _UNITES.update({p: AF.unite_prof(float(n), pop) for p, n in nat.items()})

ENCRE, DISCRET, LIGNE = "var(--ink, #0F1424)", "var(--muted, #5B6275)", "var(--line, #E6E8EE)"
# rampe des données (bleu d'encre depuis le 23 octobre 2026, le nom VIOLET est gardé pour ne pas toucher aux appels),
# REPERE (encre) pour les repères (ensemble des territoires, France), CORAIL pour un territoire sous l'ensemble ;
# l'ocre est réservé au signal « ! » (direction visuelle du 31 octobre 2026, étape 4 du 5 novembre)
VIOLET = ["var(--r5, #1F1A5A)", "var(--r4, #3B32A8)", "var(--r3, #3A3392)", "var(--r2, #4B46AE)"]
REPERE, OCRE_PALE, VIOLET_PALE = ENCRE, "var(--d1, #B4380A)", "var(--r1, #5D5DBF)"
CORAIL = "var(--d0, #6B1F02)"
PRINCIPALE = {"sm": "psychologue", "sante": "medecin_generaliste"}
# Échelle typographique commune des figures (harmonisation, 22 octobre 2026). Trois tailles, telles qu'on les voit à
# l'écran dans la colonne des rapports (LARGEUR_ECRAN pixels), titre, texte (étiquettes, légendes, valeurs) et petit
# (graduations, unités, notes), jamais moins de 11,5 pixels. Une figure dont le viewBox est plus étroit ou plus large que
# la colonne reçoit des tailles converties, pour que le texte ait la même taille à l'écran dans toutes les figures.
LARGEUR_ECRAN = 774
TYPO = {"titre": 14, "texte": 12.5, "petit": 11.5}
CHASSE = .56   # largeur moyenne d'un caractère de Work Sans, en fraction de la taille


def taille_role(role, largeur: float) -> float:
    """Taille en unités du viewBox d'une figure de cette largeur, pour un rôle de TYPO (un nombre est gardé tel quel)."""
    return round(TYPO[role] * largeur / LARGEUR_ECRAN, 1) if isinstance(role, str) else role


def largeur_texte(t, fs: float) -> float:
    return len(str(t)) * fs * CHASSE


def couleur_bivariee(i: int) -> str:
    """Couleur de la case i des cartes en tiers, par le jeton du thème (--bv0 à --bv8 de style.css, plus claires sur le
    fond sombre), avec la couleur du fond clair en repli pour les exports (contrôle de mise en page du 7 novembre 2026 :
    trois cases presque de la couleur du fond sombre)."""
    return f"var(--bv{i}, {config.BIVARIEE[i]})"


def legende(el, x, y, items, largeur, fs, x0=None) -> float:
    """Légende en ligne, qui passe à la ligne avant le bord droit de la figure au lieu d'y couper ou d'y chevaucher un
    texte. items, (marque, couleur, texte), marque parmi point, carre, aire, trait ou « trait:5 3 » (tirets). y est la
    ligne de base du premier rang, la fonction renvoie celle du rang suivant."""
    x0 = x if x0 is None else x0
    pas = fs * 1.6
    for marque, c, t in items:
        w = fs * 1.7 + largeur_texte(t, fs) + fs * 1.4
        if x > x0 and x + w > largeur:
            x, y = x0, y + pas
        cy = y - fs * .35
        if marque == "point":
            el.append(f'<circle cx="{x + fs * .45:.1f}" cy="{cy:.1f}" r="{fs * .38:.1f}" fill="{c}"/>')
        elif marque.startswith("trait"):
            tirets = marque.split(":", 1)[1] if ":" in marque else None
            el.append(f'<line x1="{x:.1f}" y1="{cy:.1f}" x2="{x + fs * 1.3:.1f}" y2="{cy:.1f}" stroke="{c}" '
                      f'stroke-width="1.5"' + (f' stroke-dasharray="{tirets}"' if tirets else "") + "/>")
        else:
            el.append(f'<rect x="{x:.1f}" y="{cy - fs * .4:.1f}" width="{fs * 1.1:.1f}" height="{fs * .8:.1f}" '
                      f'fill="{c}"' + (' opacity=".3"' if marque == "aire" else f' stroke="{LIGNE}" stroke-width=".5"')
                      + "/>")
        el.append(f'<text x="{x + fs * 1.7:.1f}" y="{y:.1f}" font-size="{fs}" fill="{DISCRET}">{escape(str(t))}</text>')
        x += w
    return y + pas


LORENZ = {"sm": ["psychologue", "psychiatre", "psychotherapeute", "pedopsychiatre"],
          "sante": ["medecin_generaliste", "infirmier", "masseur_kinesitherapeute", "pediatre"]}


class Figure:
    """Petit outil de tracé, échelles linéaires ou logarithmiques et éléments SVG."""

    def __init__(self, w=640, h=380, marges=(48, 16, 16, 46)):
        self.w, self.h = w, h
        self.g, self.d, self.hh, self.b = marges   # gauche, droite, haut, bas
        self.el = []

    def echelles(self, x0, x1, y0, y1, xlog=False):
        self.x0, self.x1, self.y0, self.y1, self.xlog = x0, x1, y0, y1, xlog

    def X(self, v):
        if self.xlog:
            v, a, b = math.log10(max(v, 1e-9)), math.log10(self.x0), math.log10(self.x1)
        else:
            a, b = self.x0, self.x1
        return self.g + (v - a) / ((b - a) or 1) * (self.w - self.g - self.d)

    def Y(self, v):
        v = min(max(v, self.y0), self.y1)
        return self.h - self.b - (v - self.y0) / ((self.y1 - self.y0) or 1) * (self.h - self.hh - self.b)

    def ajout(self, s):
        self.el.append(s)

    def ligne(self, x1, y1, x2, y2, c=LIGNE, w=1, tirets=None):
        self.ajout(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{c}" stroke-width="{w}"'
                   + (f' stroke-dasharray="{tirets}"' if tirets else "") + "/>")

    def fs(self, role) -> float:
        return taille_role(role, self.w)

    def texte(self, x, y, t, ancre="start", c=DISCRET, taille=None, gras=False):
        """taille, un rôle de TYPO, par défaut « texte » pour l'encre principale et « petit » pour l'encre discrète."""
        fs = self.fs(taille or ("texte" if c == ENCRE else "petit"))
        self.ajout(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancre}" fill="{c}" font-size="{fs}"'
                   + (' font-weight="600"' if gras else "") + f">{escape(str(t))}</text>")

    def chemin(self, pts, c, w=1.5, remplir=None, tirets=None):
        d = "M" + "L".join(f"{self.X(x):.1f},{self.Y(y):.1f}" for x, y in pts)
        self.ajout(f'<path d="{d}" fill="{remplir or "none"}" stroke="{c}" stroke-width="{w}"'
                   + (f' stroke-dasharray="{tirets}"' if tirets else "") + "/>")

    def axes(self, xt, yt, fx=str, fy=str, titre_x="", titre_y=""):
        for v in yt:
            y = self.Y(v)
            self.ligne(self.g, y, self.w - self.d, y)
            self.texte(self.g - 6, y + 4, fy(v), "end")
        for v in xt:
            # graduation à l'origine calée à droite de l'axe, pour ne pas toucher celle de l'axe vertical
            self.texte(self.X(v), self.h - self.b + 16, fx(v), "start" if abs(self.X(v) - self.g) < 1 and yt else "middle")
        self.ligne(self.g, self.h - self.b, self.w - self.d, self.h - self.b, DISCRET)
        if titre_x:
            self.texte(self.w - self.d, self.h - 6, titre_x, "end")
        if titre_y:
            # marge haute agrandie (ligne de signal au-dessus), le titre s'éloigne des points posés en haut du cadre
            self.texte(self.g, self.hh - 12 if self.hh >= 40 else self.hh - 4 if self.hh > 14 else 11, titre_y)

    def svg(self, titre):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" role="img" '
                f'aria-label="{escape(titre)}" font-family="Work Sans, system-ui, sans-serif">'
                f"<title>{escape(titre)}</title>" + "".join(self.el) + "</svg>")


def pas_rond(v):
    """Pas de graduation lisible (1, 2 ou 5 fois une puissance de 10) proche de v."""
    e = 10 ** math.floor(math.log10(v))
    m = v / e
    return e * (10 if m > 7 else 5 if m > 3.5 else 2 if m > 1.5 else 1)


def _pct(v):
    return f"{nombre(v * 100)} %"


def graduations(vmax, n=4, v0=0.0):
    """Graduations rondes de v0 à vmax (pas de 1, 2 ou 5 fois une puissance de 10)."""
    pas = pas_rond((vmax - v0) / n)
    debut = math.ceil(v0 / pas) * pas
    return [round(debut + k * pas, 10) for k in range(int((vmax - debut) / pas) + 1)], pas


TRAITS = [None, None, "7 4", "2 3"]   # profession principale en trait plein épais, les autres différenciées


def lorenz(R, lab, cle):
    lz = R.get("lorenz")
    if not isinstance(lz, pd.DataFrame) or lz.empty:
        return None
    profs = [p for p in LORENZ[cle] if p in set(lz["prof"])]
    ineg = R.get("inegalites")
    gini = {}
    if isinstance(ineg, pd.DataFrame) and not ineg.empty:
        g0 = ineg[(ineg["niveau"] == "epci") & (ineg["mode"] == "all")]
        gini = dict(zip(g0["prof"], g0["gini"]))
    f = Figure(marges=(48, 200, 24, 46))
    f.echelles(0, 1, 0, 1)
    f.axes([0, .25, .5, .75, 1], [0, .25, .5, .75, 1], _pct, _pct, "Part cumulée des habitants", "Part cumulée des professionnels")
    for k, p in enumerate(profs):
        t = lz[(lz["niveau"] == "epci") & (lz["prof"] == p)].sort_values("x")
        pts = list(zip(t["x"], t["y"]))
        if k == 0:
            # aire entre la diagonale et la courbe, celle que mesure l'indice de Gini
            f.chemin([(0, 0)] + pts + [(1, 1), (0, 0)], "none", 0, remplir=VIOLET_PALE)
            f.el[-1] = f.el[-1].replace('fill="', 'fill-opacity=".35" fill="', 1)
        f.chemin(pts, VIOLET[k], 2.8 if k == 0 else 1.8, tirets=TRAITS[k])
        y = f.hh + 16 + 34 * k
        f.ligne(f.w - f.d + 12, y - 4, f.w - f.d + 40, y - 4, VIOLET[k], 2.8 if k == 0 else 1.8, TRAITS[k])
        f.texte(f.w - f.d + 48, y, lab.get(p, p), c=ENCRE, gras=k == 0)
        if p in gini:
            f.texte(f.w - f.d + 48, y + 14, f"indice de Gini {nombre(gini[p], 2)}")
    f.chemin([(0, 0), (1, 1)], DISCRET, 1, tirets="3 3")
    f.texte(f.X(.42), f.Y(.47), "répartition égale", c=DISCRET)
    return f.svg("Courbes de Lorenz, répartition des professionnels entre intercommunalités")


def effet_ville(R, lab, ctxlab, cle, p=None):
    cc = R.get("correlations_contexte")
    p = p or PRINCIPALE[cle]
    if not isinstance(cc, pd.DataFrame) or "rho_partiel_densite" not in cc:
        return None
    t = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["prof"] == p) & (cc["variable"] != "densite_pop")
           & cc["variable"].isin(ctxlab)].copy()
    t = t[t["variable"].isin([c[0] for c in config.CONTEXTE])].sort_values("rho_spearman", key=abs, ascending=False)
    if t.empty:
        return None
    bh = 11
    f = Figure(h=56 + len(t) * (2 * bh + 9), marges=(250, 20, 40, 28))
    f.echelles(-.8, .8, 0, 1)
    for v in [-.6, -.3, 0, .3, .6]:
        f.ligne(f.X(v), f.hh, f.X(v), f.h - f.b, DISCRET if v == 0 else LIGNE, 1, None if v == 0 else "3 3")
        f.texte(f.X(v), f.h - 8, nombre(v, 1), "middle")
    for k, (_, r) in enumerate(t.iterrows()):
        y0 = f.hh + k * (2 * bh + 9)
        f.texte(f.g - 8, y0 + bh + 3, ctxlab[r["variable"]], "end", ENCRE)
        for j, (v, c, quoi) in enumerate([(r["rho_spearman"], DISCRET, "tous territoires"),
                                          (r["rho_partiel_densite"], VIOLET[2], "à densité de population égale")]):
            if pd.notna(v):
                x0, x1 = sorted([f.X(0), f.X(max(min(v, .8), -.8))])
                # la valeur au survol de chaque barre (remarque du 6 novembre 2026, aucun chiffre ne
                # s'affichait), corrélation de rang à deux décimales comme dans le tableau
                f.ajout(f'<rect x="{x0:.1f}" y="{y0 + j * bh:.1f}" width="{x1 - x0:.1f}" height="{bh - 2}" fill="{c}">'
                        f'<title>{escape(ctxlab[r["variable"]])}, {quoi}, corrélation de rang '
                        f'{nombre(v, 2)}</title></rect>')
    f.texte(8, 14, lab.get(p, p), c=ENCRE, taille="titre", gras=True)
    legende(f.el, 8, 32, [("carre", DISCRET, "tous territoires"), ("carre", VIOLET[2], "à densité de population égale")],
            f.w, f.fs("petit"))
    return f.svg(f"Liens entre la densité {_de_pl(lab, p)} et le profil des habitants, avant et après "
                 f"retrait de l'effet ville")


def escalier(R, lab, cle, densite_nationale, p=None):
    """densite_nationale est la moyenne des intercommunalités, calculée comme les barres (somme des effectifs des
    intercommunalités rapportée à la population)."""
    es = R.get("escalier_social")
    p = p or PRINCIPALE[cle]
    if not isinstance(es, pd.DataFrame) or es.empty:
        return None
    t = es[(es["niveau"] == "epci") & (es["prof"] == p)].sort_values("decile")
    if t.empty:
        return None
    # barres et repère dans l'unité de la profession (pour 100 000 habitants pour une profession rare)
    kk = k_unite(p)
    t = t.assign(densite=t["densite"] * kk)
    densite_nationale = densite_nationale * kk
    vmax = max(t["densite"].max(), densite_nationale) * 1.15
    f = Figure(marges=(48, 84, 16, 46))
    f.echelles(.5, 10.5, 0, vmax)
    pas = pas_rond(vmax / 4)
    f.axes(range(1, 11), np.arange(0, vmax, pas), lambda v: str(v), lambda v: nombre(v, 1 if pas < 1 else 0),
           "Dixième de la population, du plus modeste au plus aisé", f"{pluriel_simple(lab.get(p, p))} {unite(p)}")
    largeur = (f.X(2) - f.X(1)) * .7
    for _, r in t.iterrows():
        x = f.X(r["decile"]) - largeur / 2
        c = OCRE_PALE if r["densite"] < densite_nationale else VIOLET[2]
        f.ajout(f'<rect x="{x:.1f}" y="{f.Y(r["densite"]):.1f}" width="{largeur:.1f}" '
                f'height="{f.Y(0) - f.Y(r["densite"]):.1f}" fill="{c}" rx="2">'
                f'<title>{"1er" if int(r["decile"]) == 1 else str(int(r["decile"])) + "e"} dixième de la population, {AF.nombre(r["densite"], "taux")} {unite(p)}, '
                f'ensemble {AF.nombre(densite_nationale, "taux")}</title></rect>')
        # la valeur au-dessus de sa barre, sauf si le pointillé « Ensemble » la barrerait (règle 17, « 12,2 » barré dans
        # l'escalier de santé mentale, relevé le 8 novembre 2026) : elle passe alors dans la barre, ou au-dessus du trait
        y_val, y_rep, fs = f.Y(r["densite"]) - 5, f.Y(densite_nationale), f.fs("petit")
        if y_val - fs - 2 <= y_rep <= y_val + 3:
            if f.Y(0) - f.Y(r["densite"]) > 2 * fs + 6:
                f.texte(x + largeur / 2, f.Y(r["densite"]) + fs + 3, AF.nombre(r["densite"], "taux"), "middle",
                        ENCRE if c == OCRE_PALE else "#FFFFFF", "petit")
                continue
            y_val = y_rep - 4
        f.texte(x + largeur / 2, y_val, AF.nombre(r["densite"], "taux"), "middle", ENCRE, "petit")
    f.ligne(f.g, f.Y(densite_nationale), f.w - f.d, f.Y(densite_nationale), REPERE, 1.5, "5 3")
    f.texte(f.w - f.d + 6, f.Y(densite_nationale) - 3, "Ensemble", "start", REPERE)
    f.texte(f.w - f.d + 6, f.Y(densite_nationale) + f.fs("petit") + 1, AF.nombre(densite_nationale, "taux"), "start", REPERE)
    return f.svg(f"Densité {_de_pl(lab, p)} selon le niveau de vie des territoires")


# lieux montrés par l'escalier de la distance (registre, analyse « eloignement »), le premier est commenté par le rapport


def eloignement(L, tid):
    """Distance médiane des habitants à la structure la plus proche, par dixième de la population classé selon le niveau de
    vie de l'intercommunalité, avec la distance médiane de la France entière."""
    es = (L or {}).get("escalier")
    dfr = ((L or {}).get("distances") or {}).get("fr")
    if not isinstance(es, pd.DataFrame) or es.empty or not isinstance(dfr, pd.DataFrame):
        return None
    t = es[es["type"] == tid].sort_values("decile")
    fr = dfr.loc[dfr["type"] == tid, "distance_mediane_km"]
    if len(t) < 10 or fr.empty:
        return None
    fr = float(fr.iloc[0])
    lib = {x[0]: x[1] for x in config.LIEUX_TYPES}.get(tid, tid)
    vmax = max(t["distance_mediane_km"].max(), fr) * 1.15
    f = Figure(marges=(48, 84, 16, 46))
    f.echelles(.5, 10.5, 0, vmax)
    pas = pas_rond(vmax / 4)
    f.axes(range(1, 11), np.arange(0, vmax, pas), lambda v: str(v), lambda v: nombre(v, 1 if pas < 1 else 0),
           "Dixième de la population, du plus modeste au plus aisé", "Distance médiane, en km à vol d'oiseau")
    largeur = (f.X(2) - f.X(1)) * .7
    for _, r in t.iterrows():
        x = f.X(r["decile"]) - largeur / 2
        # une distance n'a ni écart ni couleur de jugement (bandes_fiche) : une seule couleur pour toutes les barres,
        # la France en pointillés sert de repère (relecture des PDF du 9 décembre 2026)
        c = VIOLET[2]
        f.ajout(f'<rect x="{x:.1f}" y="{f.Y(r["distance_mediane_km"]):.1f}" width="{largeur:.1f}" '
                f'height="{f.Y(0) - f.Y(r["distance_mediane_km"]):.1f}" fill="{c}" rx="2">'
                f'<title>{"1er" if int(r["decile"]) == 1 else str(int(r["decile"])) + "e"} dixième de la population, distance médiane '
                f'{nombre(r["distance_mediane_km"], 1)} km, France {nombre(fr, 1)} km</title></rect>')
        # une valeur n'est jamais barrée par le repère de la France (règle 17, relecture du 17 novembre 2026) : dans
        # la barre si elle est assez haute, au-dessus du repère sinon, comme l'escalier des densités
        v_, fs = r["distance_mediane_km"], f.fs("petit")
        y_val, y_rep = f.Y(v_) - 5, f.Y(fr)
        if y_val - fs - 2 <= y_rep <= y_val + 3:
            if f.Y(0) - f.Y(v_) > 2 * fs + 6:
                f.texte(x + largeur / 2, f.Y(v_) + fs + 3, nombre(v_, 1), "middle",
                        "#FFFFFF", "petit")
                continue
            y_val = y_rep - 4
        f.texte(x + largeur / 2, y_val, nombre(v_, 1), "middle", ENCRE, "petit")
    f.ligne(f.g, f.Y(fr), f.w - f.d, f.Y(fr), REPERE, 1.5, "5 3")
    f.texte(f.w - f.d + 6, f.Y(fr) - 3, "France", "start", REPERE)
    f.texte(f.w - f.d + 6, f.Y(fr) + f.fs("petit") + 1, f"{nombre(fr, 1)} km", "start", REPERE)
    return f.svg(f"Distance des habitants à la structure la plus proche ({lib if lib[1:2].isupper() else lib[0].lower() + lib[1:]}) selon le niveau de vie "
                 f"des territoires")


def entonnoir(R, lab, cle, p=None):
    en, lim = R.get("entonnoir"), R.get("entonnoir_limites")
    p = p or PRINCIPALE[cle]
    if not isinstance(en, pd.DataFrame) or en.empty:
        return None
    t = en[(en["niveau"] == "epci") & (en["prof"] == p) & (en["population"] > 0)]
    g = lim[(lim["niveau"] == "epci") & (lim["prof"] == p)].sort_values("population")
    if t.empty or g.empty:
        return None
    # points, limites et repère dans l'unité de la profession (pour 100 000 habitants pour une profession rare)
    kk = k_unite(p)
    dens = t["effectif"] / t["population"] * 1e4 * kk
    g = g.assign(**{c: g[c] * kk for c in ("haut_95", "bas_95", "haut_998", "bas_998") if c in g})
    ymax = max(np.quantile(dens, .98), g["haut_95"].iloc[len(g) // 3]) * 1.1
    yt, pas = graduations(ymax)
    ymax = yt[-1] + pas * .5
    f = Figure(h=420, marges=(48, 16, 58, 46))
    f.echelles(t["population"].min(), t["population"].max(), 0, ymax, xlog=True)
    xt = [v for v in [1e3, 1e4, 1e5, 1e6, 1e7] if f.x0 <= v <= f.x1]
    f.axes(xt, yt, lambda v: nombre(v), lambda v: nombre(v, 0 if pas >= 1 else 1),
           "Habitants (échelle logarithmique)", f"{pluriel_simple(lab.get(p, p))} {unite(p)}")
    haut = [(r["population"], r["haut_95"]) for _, r in g.iterrows()]
    bas = [(r["population"], r["bas_95"]) for _, r in g.iterrows()][::-1]
    d = "M" + "L".join(f"{f.X(x):.1f},{f.Y(y):.1f}" for x, y in haut + bas) + "Z"
    f.ajout(f'<path d="{d}" fill="{VIOLET_PALE}" opacity=".3"/>')
    for k in ("bas_998", "haut_998"):
        f.chemin(list(zip(g["population"], g[k])), DISCRET, 1, tirets="3 3")
    taux = t["effectif"].sum() / t["population"].sum() * 1e4 * kk
    f.ligne(f.g, f.Y(taux), f.w - f.d, f.Y(taux), REPERE, 1.5)
    couleurs = {-2: "var(--d0, #6B1F02)", -1: OCRE_PALE, 0: DISCRET, 1: VIOLET[2], 2: VIOLET[0]}
    from .cartes import MAYOTTE, SIGNAL_MAYOTTE, nom, symbole_fragile
    for (_, r), v in zip(t.iterrows(), dens):
        cx, c = f.X(r["population"]), couleurs[int(r["statut"])]
        # un territoire sans professionnel s'écrit « aucun inscrit », jamais « 0 pour 10 000 » (contrôle des décisions,
        # 6 novembre 2026)
        val = f'{AF.nombre(v, "taux")} {unite(p)}' if v else AF.STATUTS["aucun"]
        if str(r["code"]) in MAYOTTE and v <= ymax:
            # le signal porte aussi la valeur, lisible au survol comme celle des autres points (7 novembre 2026)
            f.ajout(symbole_fragile(cx, f.Y(v), f'{nom(r["code"])}, {val}, {nombre(r["population"])} habitants, '
                                                f'{SIGNAL_MAYOTTE}', 4.5))
            continue
        info = (f'<title>{escape(nom(r["code"]))}, {val}, '
                f'{nombre(r["population"])} habitants</title>')
        if v > ymax:   # territoire au-delà du cadre, signalé par un petit triangle en haut
            f.ajout(f'<path d="M{cx - 3:.1f},{f.hh + 5:.1f}L{cx + 3:.1f},{f.hh + 5:.1f}L{cx:.1f},{f.hh:.1f}Z" '
                    f'fill="{c}">{info}</path>')
        else:
            # territoires proches de l'ensemble en retrait, les écarts au hasard en avant
            f.ajout(f'<circle cx="{cx:.1f}" cy="{f.Y(v):.1f}" r="2.2" fill="{c}" '
                    f'fill-opacity="{.35 if int(r["statut"]) == 0 else .9}">{info}</circle>')
    leg = [(-2, "nettement en dessous"), (-1, "en dessous"), (0, "proche de l'ensemble"), (1, "au-dessus"),
           (2, "nettement au-dessus")]
    fs = f.fs("petit")
    y = legende(f.el, f.g, 14, [("point", couleurs[k], l) for k, l in leg], f.w, fs)
    legende(f.el, f.g, y, [("aire", VIOLET_PALE, "limites à 95 %"), ("trait:3 3", DISCRET, "limites à 99,8 %"),
                           ("trait", REPERE, "ensemble des intercommunalités")], f.w, fs)
    return f.svg(f"Diagramme en entonnoir, {pluriel_simple(lab.get(p, p)).lower()} par intercommunalité")


def annee_catalogue(d: dict) -> str:
    """Année d'un indicateur du catalogue : celle de son descripteur quand elle est écrite en chiffres, sinon celle de sa
    définition (« Année 2024. », que la lecture de Santé publique France ajoute à l'explication). Vide si aucune."""
    import re
    for texte, motif in ((str(d.get("annee") or ""), r"^(\d{4}(?: à \d{4})?)"),
                         (d.get("explication") or "", r"\bAnnées? (\d{4}(?: à \d{4})?)")):
        m = re.search(motif, texte)
        if m:
            return m.group(1)
    return ""


def titre_axe_indicateur(nom_var: str, unite_var: str = "", annee: str = "") -> str:
    """Titre d'un axe qui porte un indicateur du catalogue, avec son unité et son année (audit d'un regard neuf du
    30 novembre 2026, point A17 : « Décès par suicide » sans unité ni année). « hab. » s'écrit en toutes lettres."""
    import re
    u = re.sub(r"\bhab\.(?=,|$)", "habitants", (unite_var or "").strip())
    return f"{nom_var}{' ' + u if u else ''}{', ' + annee if annee else ''}"


def quadrants(R, lab, ctxlab, p="psychiatre", ctxunite=None, ctxannee=None):
    qd = R.get("quadrants")
    if not isinstance(qd, pd.DataFrame) or qd.empty:
        return None
    var = "suicides" if "suicides" in set(qd["variable"]) else qd["variable"].iloc[0]
    t = qd[(qd["prof"] == p) & (qd["variable"] == var)].dropna(subset=["quadrant"])
    if t.empty:
        return None
    # densités dans l'unité de la profession (pour 100 000 habitants pour une profession rare)
    kk = k_unite(p)
    t = t.assign(densite=t["densite"] * kk, mediane_densite=t["mediane_densite"] * kk)
    xt, _px = graduations(t["valeur"].max() * 1.05, 5)
    yt, py = graduations(t["densite"].quantile(.98) * 1.1)
    # le cadre s'arrête un peu au-dessus du 98e centile des densités : les départements plus denses (Paris, quelques
    # métropoles) sont posés en haut du cadre et marqués d'un triangle, dont la légende dit le nombre (audit d'un regard
    # neuf du 30 novembre 2026, point A17 : Paris à 10,5 posé sans marque sur le bord, à 3,4)
    y_haut = yt[-1] + py * .4
    au_dela = t[t["densite"] > y_haut]
    # marge du haut agrandie pour la ligne du signal, posée au-dessus du titre de l'axe et non dans le nuage, et pour la
    # légende des triangles
    f = Figure(marges=(48, 16, 44 if var == "suicides" or len(au_dela) else 24, 46))
    # aucun point au-delà du bord droit, même quand la dernière graduation tombe sous la valeur la plus haute
    f.echelles(0, max(xt[-1] + _px * .3, t["valeur"].max() * 1.02), 0, y_haut)
    # chaque nombre avec son unité, l'indicateur dans la sienne (taux de suicide pour 100 000 habitants) et la densité
    # dans celle de la profession (audit du 6 novembre 2026, « 9,4 et 1,3 pour 10 000 habitants »)
    u_complet = (ctxunite or {}).get(var) or ""
    u_var = u_complet.split(",")[0].strip()
    u_var = u_var[:-4] + "habitants" if u_var.endswith(" hab.") else u_var
    nom_var = ctxlab.get(var, var)
    titre_y = f"{pluriel_simple(lab.get(p, p))} {unite(p)}"
    f.axes(xt, yt, lambda v: nombre(v, 0), lambda v: nombre(v, 1),
           titre_axe_indicateur(nom_var, u_complet, (ctxannee or {}).get(var, "")), titre_y)
    mx, my = t["mediane_indicateur"].iloc[0], t["mediane_densite"].iloc[0]
    f.ligne(f.X(mx), f.hh, f.X(mx), f.h - f.b, REPERE, 1.2, "4 3")
    f.ligne(f.g, f.Y(my), f.w - f.d, f.Y(my), REPERE, 1.2, "4 3")
    f.texte(f.w - f.d - 4, f.h - f.b - 6, "indicateur élevé, offre faible", "end", REPERE)
    if var == "suicides":
        from .cartes import symbole_fragile as _sf, SIGNAL_SUICIDE
        f.ajout(_sf(f.g + 6, 12, SIGNAL_SUICIDE, 5))
        f.texte(f.g + 16, 16, SIGNAL_SUICIDE)
    from .cartes import nom, signaux, symbole_fragile
    sig = signaux(t["code"], suicide=var == "suicides")

    def info_q(r):
        v_txt = AF.nombre(r["valeur"], "taux") + (f" {u_var}" if u_var else "")
        d_txt = (AF.STATUTS["aucun"] if r["densite"] == 0 else f'{AF.nombre(r["densite"], "taux")} {unite(p)}')
        return f'{nom(r["code"])}, {nom_var.lower()} {v_txt}, {pluriel_simple(lab.get(p, p)).lower()} {d_txt}'

    # un territoire signalé garde son point et ses valeurs au survol ; le signal « ! » se pose à côté du point, une seule
    # fois quand plusieurs points signalés se touchent (contrôle de mise en page du 7 novembre 2026 : les signaux de
    # l'Île-de-France se recouvraient, sans les valeurs des départements)
    def triangle(x, y_pointe, cote, c, titre=""):
        """Triangle pointé vers le haut, la pointe en y_pointe : un département au-delà du haut du cadre."""
        h = cote * .87
        return (f'<path class="au-dela-du-cadre" d="M{x - cote / 2:.1f},{y_pointe + h:.1f}L{x + cote / 2:.1f},'
                f'{y_pointe + h:.1f}L{x:.1f},{y_pointe:.1f}Z" fill="{c}"' + (f' fill-opacity=".8"><title>{escape(titre)}'
                                                                           f'</title></path>' if titre else "/>"))

    poses = []
    for _, r in t.iterrows():
        cx, cy = f.X(r["valeur"]), f.Y(min(r["densite"], f.y1))
        c = "var(--d0, #6B1F02)" if r["quadrant"] == "besoin+offre-" else VIOLET[2]
        info = info_q(r) + (f", {sig[r['code']]}" if r["code"] in sig else "")
        if r["densite"] > f.y1:
            # au-delà du cadre : triangle posé sur le bord haut, la valeur vraie dans l'infobulle
            f.ajout(triangle(cx, cy - 3, 8, c, info + ", au-dessus du cadre"))
        else:
            f.ajout(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.2" fill="{c}" fill-opacity=".8">'
                    f'<title>{escape(info)}</title></circle>')
        if r["code"] in sig:
            # au-dessus du point, ou en dessous près du haut de la figure, où le titre de l'axe l'aurait touché
            sx, sy = cx + 7, (cy - 7 if cy - 7 > f.hh + 22 else cy + 7)
            if all((sx - a) ** 2 + (sy - b) ** 2 >= 100 for a, b in poses):
                poses.append((sx, sy))
                f.ajout(symbole_fragile(sx, sy, f'{nom(r["code"])}, {sig[r["code"]]}', 4.5))
    if len(au_dela):
        # légende des triangles, calée à droite sur la ligne du titre de l'axe vertical, ou sur la ligne du dessus
        # quand elle toucherait ce titre (le signal « ! » y est à gauche)
        n = len(au_dela)
        s = "s" if n > 1 else ""
        # le seuil écrit avec toutes ses décimales (0,54 et non 0,5, qui laisserait croire un département à 0,52 marqué)
        dec = 0 if py * .4 >= 1 else math.ceil(-math.log10(py * .4) - 1e-9)
        leg = f"{n} département{s} au-dessus de {nombre(round(f.y1, dec), dec)}, posé{s} en haut du cadre"
        fs = f.fs("petit")
        lg = largeur_texte(leg, fs) + fs * 1.5
        x0 = f.w - f.d - lg
        y_leg = f.hh - 12
        if x0 < f.g + largeur_texte(titre_y, fs) + 2 * fs:
            y_leg = 16
        f.ajout(triangle(x0 + fs * .45, y_leg - fs * .8, fs * .85, DISCRET))
        f.texte(x0 + fs * 1.5, y_leg, leg)
    return f.svg(f"Départements selon l'indicateur « {ctxlab.get(var, var).lower()} » et la densité "
                 f"{'de ' if pluriel_simple(lab.get(p, p))[0] not in 'AEIOUÉ' else 'd’'}"
                 f"{pluriel_simple(lab.get(p, p)).lower()}")


def porte(R, lab, cle, p=None):
    """Barres empilées, répartition par grand secteur selon la classe de densité de population."""
    from .analyses import CLASSES_DENSITE
    po = R.get("porte_offre")
    p = p or PRINCIPALE[cle]
    if not isinstance(po, pd.DataFrame) or po.empty or p not in set(po["prof"]):
        return None
    t = po[po["prof"] == p].pivot_table(index="classe", columns="groupe", values="part", fill_value=0)
    classes = [c[2] for c in CLASSES_DENSITE if c[2] in t.index]
    groupes = [g for _m, g in config.SECTEURS_GROUPES if g in t.columns] + \
              ([config.SECTEUR_AUTRE] if config.SECTEUR_AUTRE in t.columns else [])
    couleurs = [VIOLET[0], VIOLET[2], VIOLET_PALE, "var(--c3, #998E3B)", "var(--d2, #F99356)", "var(--nodata, #EEF0F4)"]
    bh, h = 30, 70 + len(classes) * 44
    f = Figure(h=h, marges=(250, 20, 56, 20))
    f.echelles(0, 1, 0, 1)
    for k, c in enumerate(classes):
        y = f.hh + k * 44
        f.texte(f.g - 8, y + bh / 2 + 4, c, "end", ENCRE)
        x0 = 0.0
        for j, g in enumerate(groupes):
            v = float(t.at[c, g])
            if v > 0:
                f.ajout(f'<rect x="{f.X(x0):.1f}" y="{y}" width="{f.X(x0 + v) - f.X(x0):.1f}" height="{bh}" '
                        f'fill="{couleurs[j % len(couleurs)]}"><title>{escape(g)}, {nombre(v * 100)} %</title></rect>')
                if v >= .08:
                    # texte foncé sur les segments pâles ou neutres, clair sur les segments colorés
                    f.texte(f.X(x0) + 4, y + bh / 2 + 4, f"{nombre(v * 100)} %",
                            c=ENCRE if j % len(couleurs) in (2, 4, 5) else "var(--bg, #FFFFFF)", taille="petit")
            x0 += v
    legende(f.el, 8, 14, [("carre", couleurs[j % len(couleurs)], g.split(" (")[0]) for j, g in enumerate(groupes)],
            f.w, f.fs("petit"))
    return f.svg(f"Secteurs d'exercice des {pluriel_simple(lab.get(p, p)).lower()} selon la densité de population")


def notes_regions_manquantes(presentes: dict, noms: dict, cle=str) -> list:
    """Phrases qui disent quelles régions n'ont pas de mesure publiée, d'abord pour toutes les mesures, puis mesure
    par mesure. presentes associe le libellé d'une mesure aux codes qui en ont une."""
    manques = {lib: {c for c in noms if c not in codes} for lib, codes in presentes.items()}
    commun = set.intersection(*manques.values()) if manques else set()
    trier = lambda cs: ", ".join(sorted((noms[c] for c in cs), key=cle))  # noqa: E731
    out = [f"Aucune mesure publiée pour {trier(commun)}."] if commun else []
    out += [f"« {lib} », pas de mesure publiée pour {trier(m - commun)}." for lib, m in manques.items() if m - commun]
    return out


def regions_intervalles(spf, ref, ids):
    """Valeur de chaque région et sa fourchette (intervalle de confiance), un panneau par indicateur d'Odissé, régions
    rangées par ordre alphabétique et non par valeur (pas de palmarès). Médiane des régions en trait discret."""
    if not spf or not isinstance(spf.get("table"), pd.DataFrame):
        return None
    t = spf["table"]
    defs = {d["id"]: d for d in spf.get("defs", [])}
    ids = [i for i in ids if (t["indicateur"] == i).any()]
    if not ids:
        return None
    noms = ref.regs.set_index("code")["nom"]
    import unicodedata
    sans_accent = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()  # noqa: E731
    regs = sorted(set(t.loc[t["indicateur"].isin(ids), "code"]) & set(noms.index), key=lambda c: sans_accent(noms[c]))
    gauche, pas = 178, 21
    largeur = (640 - gauche - 12) / len(ids)
    fs_t, fs_p = taille_role("texte", 640), taille_role("petit", 640)
    n_car = max(14, int((largeur - 16) / (fs_t * CHASSE)))

    def couper(texte):
        lignes, cur = [], ""
        for m in str(texte).split():
            if cur and len(cur) + 1 + len(m) > n_car:
                lignes.append(cur)
                cur = m
            else:
                cur = (cur + " " + m).strip()
        return lignes + ([cur] if cur else [])
    entetes = {i: (couper(defs.get(i, {}).get("libelle", i)),
                   couper(f"{defs.get(i, {}).get('unite', '')}, {defs.get(i, {}).get('annee', '')}")) for i in ids}
    haut = max(fs_t * 1.3 * len(a) + fs_p * 1.3 * len(b) for a, b in entetes.values()) + 16
    notes = notes_regions_manquantes(
        {defs.get(i, {}).get("libelle", i): set(t.loc[t["indicateur"] == i, "code"]) for i in ids},
        {c: noms[c] for c in noms.index}, sans_accent)
    h = haut + pas * len(regs) + 30 + fs_p * 1.4 * len(notes)
    f = Figure(640, h, (gauche, 12, haut, 30 + fs_p * 1.4 * len(notes)))
    bas = h - fs_p * 1.4 * len(notes)
    for k, c in enumerate(regs):
        y = haut + pas * k + pas / 2
        f.texte(gauche - 8, y + 4, noms[c], "end", ENCRE)
        if k % 2 == 0:
            f.ajout(f'<rect x="{gauche}" y="{y - pas / 2:.1f}" width="{640 - gauche - 12}" height="{pas}" '
                    f'fill="var(--panel, #FFFFFF)" opacity=".5"/>')
    for j, i in enumerate(ids):
        x = t[(t["indicateur"] == i) & t["code"].isin(regs)].set_index("code")
        x0 = gauche + j * largeur + 10
        x1 = x0 + largeur - 24
        vmax = float(np.nanmax(x[["valeur", "ic_haut"]].to_numpy(dtype=float))) * 1.05
        ticks, pas_t = graduations(vmax)
        vmax = math.ceil(vmax / pas_t) * pas_t
        X = lambda v, a=x0, b=x1, m=vmax: a + v / m * (b - a)  # noqa: E731
        titre, unite = entetes[i]
        for l, ligne in enumerate(titre):
            f.texte((x0 + x1) / 2, fs_t * 1.1 + fs_t * 1.3 * l, ligne, "middle", ENCRE, "texte", True)
        for l, ligne in enumerate(unite):
            f.texte((x0 + x1) / 2, fs_t * 1.1 + fs_t * 1.3 * len(titre) + fs_p * 1.3 * l, ligne, "middle", DISCRET)
        for v in graduations(vmax)[0]:
            f.ligne(X(v), haut, X(v), bas - 30, LIGNE, 1)
            f.texte(X(v), bas - 17, nombre(v, 0), "middle", DISCRET)
        med = x["valeur"].median()
        f.ligne(X(med), haut, X(med), bas - 30, DISCRET, 1, "3 3")
        for k, c in enumerate(regs):
            if c not in x.index:
                continue
            y = haut + pas * k + pas / 2
            r = x.loc[c]
            if pd.notna(r["ic_bas"]) and pd.notna(r["ic_haut"]):
                f.ligne(X(r["ic_bas"]), y, X(r["ic_haut"]), y, VIOLET[2], 2)
            f.ajout(f'<circle cx="{X(r["valeur"]):.1f}" cy="{y:.1f}" r="4" fill="{VIOLET[0]}"><title>'
                    f'{escape(noms[c])}, {nombre(r["valeur"], 1)}</title></circle>')
    f.texte(12, bas - 2, "Point, valeur de la région. Trait, fourchette (intervalle de confiance à 95 %). "
            "Pointillé, médiane des régions.", "start", DISCRET)
    for k, n in enumerate(notes):
        f.texte(12, bas - 2 + fs_p * 1.4 * (k + 1), n, "start", DISCRET)
    return f.svg("Consommations d'alcool et de tabac et décès attribuables au tabac, par région, avec leur fourchette")


def distances(R, lab, cle):
    """Part de la population à moins de x km du professionnel le plus proche, courbes cumulées."""
    tc = R.get("accessibilite_communes")
    if not isinstance(tc, pd.DataFrame) or tc.empty:
        return None
    profs = [p for p in LORENZ[cle] if p in set(tc["prof"])][:4]
    f = Figure(marges=(48, 190, 24, 46))
    xmax = 40
    f.echelles(0, xmax, 0, 1)
    f.axes([0, 5, 10, 20, 30, 40], [0, .25, .5, .75, 1], lambda v: f"{int(v)} km", _pct,
           "Distance à vol d'oiseau du professionnel le plus proche", "Part des habitants")
    for v in (5, 10, 20, 30):
        f.ligne(f.X(v), f.hh, f.X(v), f.h - f.b, LIGNE, 1, "3 3")
    xs = np.linspace(0, xmax, 161)
    for k, p in enumerate(profs):
        t = tc[tc["prof"] == p]
        # vide quand le territoire n'a aucun de ces professionnels, compté au-delà de l'axe
        dk = np.nan_to_num(t["distance_km"].to_numpy(float), nan=1e9)
        o = np.argsort(dk)
        d, w = dk[o], t["population"].to_numpy()[o]
        cum = np.cumsum(w) / w.sum()
        ys = np.interp(xs, d, cum, left=cum[0] if len(cum) else 0)
        f.chemin(list(zip(xs, ys)), VIOLET[k], 2.8 if k == 0 else 1.8, tirets=TRAITS[k])
        y = f.hh + 16 + 24 * k
        f.ligne(f.w - f.d + 10, y - 4, f.w - f.d + 34, y - 4, VIOLET[k], 2.8 if k == 0 else 1.8, TRAITS[k])
        f.texte(f.w - f.d + 40, y, lab.get(p, p), c=ENCRE, gras=k == 0)
    return f.svg("Part des habitants selon la distance au professionnel le plus proche")


CARTE_PRINCIPALE = {"sm": "psychiatre", "sante": "medecin_generaliste"}
# professions proposées sous les figures qui n'en montrent qu'une (boutons de la version en ligne)
VARIANTES = {"sm": ["psychologue", "psychiatre", "pedopsychiatre", "psychotherapeute"],
             "sante": ["medecin_generaliste", "infirmier", "masseur_kinesitherapeute", "orthophoniste",
                       "chirurgien_dentiste", "sage_femme", "pediatre"]}


def marquer(svg: str, libelle: str) -> str:
    """Nom de la variante porté par la figure (attribut data-variante de l'élément svg), lu par le site."""
    return svg.replace("<svg ", f'<svg data-variante="{escape(libelle)}" ', 1)
# petits multiples (audit 4.7), professions principales de chaque famille, mêmes classes de couleur
MULTIPLES = {"sm": ["psychologue", "psychiatre", "psychotherapeute", "q_psychiatrie_enfant"],
             "sante": ["medecin_generaliste", "infirmier", "masseur_kinesitherapeute", "orthophoniste",
                       "chirurgien_dentiste", "sage_femme"]}
UNITES = {"sm": ("psychiatre_liberal", "d'un psychiatre libéral"), "sante": ("urgences", "d'un service d'urgences")}


def cartes_nationales(agg, ref, lab, R):
    """Carte classique et carte en tuiles des départements pour la profession principale de chaque famille,
    et graphique en unités des habitants éloignés de plus de 20 minutes par la route."""
    from . import cartes
    from .analyses import tables
    out = {}
    try:
        f = cartes.fonds(ref)
    except Exception:  # noqa: BLE001
        f = None
    n, d, pop = tables(agg, ref, "dep", "all")
    if f:
        pos = cartes.grille_tuiles(f["dep"])
        for cle, p in CARTE_PRINCIPALE.items():
            if p not in d:
                continue
            fr = n[p].sum() / pop.sum() * 1e4
            rap = (d[p] / fr).to_dict()
            # la couleur ne marque un écart qu'au-delà du hasard, la règle des fiches (décision du 30 octobre)
            gris = cartes.au_hasard(rap, n[p].to_dict(), pop.to_dict(), fr)
            nom = pluriel_simple(lab.get(p, p))
            out[f"carte_dep_{cle}"] = cartes.carte_france(f["atlas_dep"], rap, f"{nom} {unite(p)}, par département, "
                                                                         f"comparés à l'ensemble des départements",
                                                          gris=gris)
            out[f"tuiles_dep_{cle}"] = cartes.carte_tuiles(pos, rap, "Même carte en tuiles, un carré par département",
                                                           gris=gris)
        for cle, profs in MULTIPLES.items():
            courts = {"q_psychiatrie_enfant": "Psychiatres qualifiés pour l'enfant et l'adolescent (toutes voies)"}
            series = []
            for p in profs:
                if p in d and n[p].sum() > 0:
                    fr_p = n[p].sum() / pop.sum() * 1e4
                    rap_p = (d[p] / fr_p).to_dict()
                    series.append((courts.get(p) or pluriel_simple(lab.get(p, p)), rap_p,
                                   cartes.au_hasard(rap_p, n[p].to_dict(), pop.to_dict(), fr_p)))
            if len(series) > 1:
                out[f"multiples_{cle}"] = cartes.petits_multiples(
                    f["atlas_dep"], series, "Professions principales côte à côte, densité par département comparée à "
                    "l'ensemble des départements, mêmes classes de couleur", colonnes=2 if len(series) <= 4 else 3)
    ta = R.get("temps_acces")
    if isinstance(ta, pd.DataFrame) and not ta.empty:
        fr = ta[ta["niveau"] == "FR"].set_index("equipement")
        for cle, (e, quoi) in UNITES.items():
            if e in fr.index:
                v = fr.at[e, "part_population_a_plus_de_20_min"]
                out[f"unites_{cle}"] = cartes.unites(v, "Habitants à plus de 20 minutes par la route",
                                                     f"Sur 100 habitants, {round(v * 100)} vivent à plus de 20 minutes {quoi}")
    return out


def pluriel_simple(lib):
    from .lecture import pluriel
    return pluriel(lib).capitalize()


def _de_pl(lab, p) -> str:
    """« de médecins généralistes », « d'infirmiers » : complément au pluriel d'une profession (audit du 6 novembre
    2026, « Densité de médecin généralistes »)."""
    from .lecture import de, pluriel
    return de(pluriel(lab.get(p, p)))


# colonne, intitulé de l'étape, raison de l'écart avec l'étape précédente : les étapes de la figure de la fiche de
# profession, mêmes intitulés et même ordre (17 décembre 2026)
ETAPES_PARCOURS = config.ETAPES_PARCOURS


def detail_non_rattaches(dist, sans):
    """« , dont 4 226 en téléconsultation (soins à distance) et 120 sans soins à la population »."""
    parts = ([f"{nombre(dist)} en téléconsultation (soins à distance)"] if dist else []) + (
        [f"{nombre(sans)} sans soins à la population"] if sans else [])
    return ", dont " + " et ".join(parts) if parts else ""


def parcours(agg, lab, prof):
    """Du répertoire aux densités, une barre par étape et, sous chacune, ce qui est écarté et pourquoi."""
    t = agg.parcours
    if not isinstance(t, pd.DataFrame) or prof not in set(t["prof"]):
        return None
    r = t.set_index("prof").loc[prof]
    ins = getattr(agg, "inscrits_par_prof", {}).get(prof)
    vals = {"inscrits": ins, **{c: int(r[c]) for c in ("avec_activite", "avec_lieu", "dans_densites")}}
    # les personnes qui n'exercent que hors du champ sont écartées avant celles sans commune, comme dans la figure de
    # la fiche de profession (config.ETAPES_PARCOURS) : 3 237 psychologues sans commune, et non 3 251 (relecture du
    # 17 décembre 2026)
    vals["france"] = vals["avec_activite"] - int(r.get("hors_champ_seulement", 0) or 0)
    etapes = [e for e in ETAPES_PARCOURS if vals.get(e[0])]
    total = vals[etapes[0][0]]
    import textwrap
    fs_p = taille_role("petit", 640)
    details, prec = [], None
    for col, _titre, raison in etapes:
        v = vals[col]
        d = ""
        if prec is not None and prec > v:
            d = f"− {nombre(prec - v)} {raison}"
            if col == "dans_densites":
                d = f"− {nombre(prec - v)} seulement des activités non rattachées à un territoire" + \
                    detail_non_rattaches(int(r["a_distance_seulement"]), int(r["sans_soins_seulement"]))
        details.append(textwrap.wrap(d, int(632 / (fs_p * CHASSE))) if d else [])
        prec = v
    hauteurs = [36 + fs_p * 1.4 * max(1, len(d)) for d in details]
    # barres fines, libellé au-dessus et valeur à droite, comme dans l'atlas (9 octobre 2026)
    f = Figure(w=640, h=12 + sum(hauteurs), marges=(0, 0, 6, 6))
    f.echelles(0, total, 0, 1)
    prec = None
    for k, (col, titre, raison) in enumerate(etapes):
        y, v = f.hh + sum(hauteurs[:k]), vals[col]
        der = col == "dans_densites"
        f.texte(0, y + 13, titre, c=ENCRE, gras=der)
        f.texte(f.w, y + 13, nombre(v), "end", ENCRE, gras=der)
        f.ajout(f'<rect x="0" y="{y + 19}" width="{f.w}" height="7" rx="1.5" fill="var(--nodata, #EEF0F4)"/>')
        f.ajout(f'<rect x="0" y="{y + 19}" width="{max(f.X(v), 1):.1f}" height="7" rx="1.5" '
                f'fill="{VIOLET[1] if der else VIOLET[2]}"><title>{escape(titre)}, {nombre(v)}</title></rect>')
        if prec is not None and prec > v:
            f.ajout(f'<rect x="{f.X(v):.1f}" y="{y + 19}" width="{f.X(prec) - f.X(v):.1f}" height="7" '
                    f'fill="none" stroke="{OCRE_PALE}" stroke-dasharray="3 2"/>')
            for j, ligne in enumerate(details[k]):
                f.texte(0, y + 42 + fs_p * 1.4 * j, ligne)
        prec = v
    return f.svg(f"Du répertoire aux densités, {pluriel_simple(lab.get(prof, prof)).lower()}")


def tiers(v: pd.Series) -> pd.Series:
    """Tiers d'une série (0, 1, 2), bornes aux quantiles 1/3 et 2/3 des valeurs connues."""
    a, b = v.quantile(1 / 3), v.quantile(2 / 3)
    return pd.Series(np.where(v.isna(), np.nan, np.where(v > b, 2, np.where(v > a, 1, 0))), index=v.index)


def classes_bivariees(dens: pd.Series, ind: pd.Series) -> pd.Series:
    """Indice de couleur de la carte bivariée, offre (tiers) x 3 + indicateur (tiers), Mayotte écartée."""
    d = pd.DataFrame({"o": dens, "b": ind}).drop(index=config.DEPARTEMENTS_EXCLUS_CROISEMENTS, errors="ignore").dropna()
    return (tiers(d["o"]) * 3 + tiers(d["b"])).astype(int)


def _legende_bivariee(nom_offre, nom_ind):
    def f(el, x, y, largeur):
        c, fs = 18, taille_role("petit", largeur)
        y0 = y + fs + 6
        el.append(f'<text x="{x}" y="{y + fs:.1f}" font-size="{fs}" fill="{DISCRET}">{escape(nom_ind)} ↑</text>')
        for o in range(3):
            for b in range(3):
                el.append(f'<rect x="{x + o * c}" y="{y0 + (2 - b) * c:.1f}" width="{c}" height="{c}" '
                          f'fill="{couleur_bivariee(o * 3 + b)}"/>')
        el.append(f'<text x="{x}" y="{y0 + 3 * c + fs + 4:.1f}" font-size="{fs}" fill="{DISCRET}">'
                  f'{escape(nom_offre)} →</text>')
        el.append(f'<rect x="{x + 3 * c + 24}" y="{y0 + 2:.1f}" width="12" height="12" fill="{couleur_bivariee(2)}"/>')
        el.append(f'<text x="{x + 3 * c + 42}" y="{y0 + 12:.1f}" font-size="{fs}" fill="{DISCRET}">indicateur dans le '
                  f'tiers le plus haut, offre dans le tiers le plus bas</text>')
        return y0 + 3 * c + fs + 14
    return f


def bivariee(ref, ctx, agg, lab, ctxlab, prof="psychiatre", var="suicides"):
    """Carte bivariée des départements, offre (densité) et indicateur, chacun en tiers."""
    from . import cartes
    from .analyses import tables
    if ctx is None or "dep" not in ctx or var not in ctx["dep"]:
        return None
    f = cartes.fonds(ref)
    _n, d, _pop = tables(agg, ref, "dep", "all")
    if not f or prof not in d:
        return None
    cl = classes_bivariees(d[prof], ctx["dep"][var].reindex(d.index))
    couleurs = {c: couleur_bivariee(i) for c, i in cl.items()}
    nom = pluriel_simple(lab.get(prof, prof))
    return cartes.carte_france(f["atlas_dep"], {}, f"{nom} et {ctxlab.get(var, var).lower()}, par département, en tiers",
                               couleurs=couleurs, legende_fn=_legende_bivariee(nom.lower(), ctxlab.get(var, var).lower()),
                               suicide=var == "suicides")


GWR_COULEURS = [("negatif_fort", "var(--d0, #6B1F02)", "lien négatif net, fort"),
                ("negatif", "var(--d1, #B4380A)", "lien négatif net"),
                ("non_net", "var(--d3, #ACAEB2)", "pas de lien net"),
                ("positif", "var(--r3, #3A3392)", "lien positif net"),
                ("positif_fort", "var(--r5, #1F1A5A)", "lien positif net, fort")]


def classe_gwr(coef, net):
    """Classe d'un coefficient local, fort au-delà de 0,3 écart-type."""
    if not net:
        return "non_net"
    return ("positif" if coef > 0 else "negatif") + ("_fort" if abs(coef) >= .3 else "")


def gwr_carte(ref, R, lab, prof="psychologue"):
    """Carte des intercommunalités de l'Hexagone, coefficient local du niveau de vie (régression pondérée)."""
    from . import cartes
    co = R.get("gwr_coefficients")
    if not isinstance(co, pd.DataFrame) or prof not in set(co["prof"]):
        return None
    f = cartes.fonds(ref)
    if not f or "atlas_epci" not in f:
        return None
    g = co[co["prof"] == prof]
    coul = dict(GWR_COULEURS[i][:2] for i in range(len(GWR_COULEURS)))
    couleurs = {c: coul[classe_gwr(b, n)] for c, b, n in zip(g["code"], g["coef_niveau_de_vie"], g["net"])}
    geoms = {c: f["atlas_epci"][c] for c in couleurs if c in f["atlas_epci"]}

    def leg(el, x, y, largeur):
        fs = taille_role("petit", largeur)
        return legende(el, x, y + fs, [("carre", c, t) for _k, c, t in GWR_COULEURS], largeur, fs, x) + 4
    return cartes.carte_france(geoms, {}, f"Lien local entre niveau de vie et densité de {pluriel_simple(lab.get(prof, prof)).lower()}, "
                                          "à densité de population égale", couleurs=couleurs, legende_fn=leg)


COMBINAISON_COULEURS = {"trois": "var(--d3, #ACAEB2)", "sans_psychiatre": "var(--d1, #B4380A)",
                        "generaliste_seul": "var(--d0, #6B1F02)", "sans_psychologue": "var(--r3, #3A3392)",
                        "autre": "var(--nodata, #EEF0F4)"}


def combinaisons_carte(agg, ref):
    """Carte des intercommunalités selon la présence d'un généraliste, d'un psychologue et d'un psychiatre (demande de
    l'auteur du 23 octobre 2026), un aplat par intercommunalité, légende limitée aux combinaisons présentes."""
    from . import cartes
    from .analyses import COMBINAISON_CLASSES, combinaison_par_territoire
    f = cartes.fonds(ref)
    if not f or "atlas_epci" not in f:
        return None
    cl = combinaison_par_territoire(agg, ref, "epci")
    # Hexagone et Corse seulement, comme la carte du lien local avec le niveau de vie (l'outre-mer reste dans le
    # tableau, la carte des départements ne sait placer en médaillon que des départements)
    dep = ref.epci.set_index("code")["dep"]
    cl = cl[~cl.index.map(dep).astype(str).str.startswith("97")]
    couleurs = {c: COMBINAISON_COULEURS[k] for c, k in cl.items()}
    geoms = {c: f["atlas_epci"][c] for c in couleurs if c in f["atlas_epci"]}
    presentes = [(k, lib) for k, lib in COMBINAISON_CLASSES if (cl == k).any()]

    def leg(el, x, y, largeur):
        fs = taille_role("petit", largeur)
        return legende(el, x, y + fs, [("carre", COMBINAISON_COULEURS[k], lib) for k, lib in presentes], largeur, fs, x) + 4
    return cartes.carte_france(geoms, {}, "Professions présentes dans chaque intercommunalité de l'Hexagone et de Corse, "
                                          "médecin généraliste, psychologue et psychiatre", couleurs=couleurs, legende_fn=leg)


# Psychiatrie à l'hôpital, statut des lits et soins hors du temps plein (maquette validée le 12 décembre 2026,
# prototypes/sae_2026-12-12/). Public en --r3 comme l'hôpital public de « Qui porte l'offre ? », privé à but lucratif le
# plus foncé, comme les départements où il pèse le plus sur la carte.
STATUTS_LITS = [("public", "Public", "var(--r3, #3A3392)"),
                ("prive_non_lucratif", "Privé à but non lucratif", "var(--r1, #5D5DBF)"),
                ("prive_lucratif", "Privé à but lucratif", "var(--r5, #1F1A5A)")]
COULEURS_PRIVE_LUCRATIF = ["var(--nodata, #EEF0F4)", "var(--r0, #797DCD)", "var(--r2, #4B46AE)", "var(--r3, #3A3392)",
                           "var(--r5, #1F1A5A)"]


def _pct_fig(v, d=1) -> str:
    return f"{nombre(v, d)} %"


def _statut_france(sae):
    st = (sae or {}).get("statut_lits")
    if not isinstance(st, pd.DataFrame) or st.empty or not float(st.to_numpy().sum()):
        return None
    tot = float(st.to_numpy().sum())
    return [(cle, lab, c, float(st[cle].sum()), 100 * float(st[cle].sum()) / tot) for cle, lab, c in STATUTS_LITS]


def statut_lits(sae, avec_legende=True) -> str | None:
    """Barre des lits de psychiatrie à temps plein de la France selon le statut de l'établissement. À l'écran, la clé
    est en HTML (cle_statut_lits, maquette validée), la barre seule ; la figure exportée porte sa clé (avec_legende)."""
    S = _statut_france(sae)
    if not S:
        return None
    f = Figure(640, 34, (0, 0, 0, 0))
    x, fs = 0.0, f.fs("texte")
    for _cle, lab, c, v, pc in S:
        w = pc / 100 * 640
        f.ajout(f'<rect x="{x:.1f}" y="4" width="{w:.1f}" height="26" fill="{c}"><title>{escape(lab)}, '
                f'{nombre(v)} lits, {_pct_fig(pc)}</title></rect>')
        x += w
    if avec_legende:
        y = 30 + fs * 1.9
        for _cle, lab, c, v, pc in S:
            f.ajout(f'<rect x="0" y="{y - fs * .8:.1f}" width="{fs * 1.1:.1f}" height="{fs * .9:.1f}" fill="{c}"/>'
                    f'<text x="{fs * 1.7:.1f}" y="{y:.1f}" font-size="{fs}" fill="{ENCRE}">{escape(lab)} '
                    f'<tspan font-weight="600">{_pct_fig(pc)}</tspan> <tspan fill="{DISCRET}">{nombre(v)} lits</tspan></text>')
            y += fs * 1.6
        f.h = round(y - fs * .6 + 4)
    return f.svg("Lits de psychiatrie à temps plein selon le statut de l'établissement, France entière")


def cle_statut_lits(sae) -> str | None:
    """Clé de la barre des statuts, en HTML, sur une ligne à l'écran et empilée au téléphone (style.css, cles-statut)."""
    S = _statut_france(sae)
    if not S:
        return None
    return ('<ul class="cles-statut">' + "".join(
        f'<li{" class=\"fort\"" if cle == "prive_lucratif" else ""}><i style="background:{c}"></i>'
        f'<span>{escape(lab)}</span> <b>{_pct_fig(pc)}</b> <span class="muted">{nombre(v)}\u202flits</span></li>'
        for cle, lab, c, v, pc in S) + "</ul>")


def classe_prive_lucratif(v) -> int | None:
    """Indice de la classe de la carte (config.CLASSES_PRIVE_LUCRATIF), 0 pour aucun lit privé à but lucratif."""
    if v is None or not math.isfinite(v):
        return None
    if v == 0:
        return 0
    return next(k for k, (borne, _l) in enumerate(config.CLASSES_PRIVE_LUCRATIF) if k and v < borne)


def _part_prive_lucratif(sae) -> pd.Series | None:
    t = (sae or {}).get("table")
    if not isinstance(t, pd.DataFrame):
        return None
    v = t[(t["niveau"] == "dep") & (t["indicateur"] == config.SAE_PART_PRIVE_LUCRATIF)].set_index("code")["valeur"]
    return v if len(v.dropna()) else None


def _effectifs_classes(v: pd.Series) -> list[int]:
    n = [0] * len(config.CLASSES_PRIVE_LUCRATIF)
    for x in v:
        k = classe_prive_lucratif(x)
        if k is not None:
            n[k] += 1
    return n


def carte_prive_lucratif(sae, ref, avec_legende=True) -> str | None:
    """Carte de niveau des départements, part des lits à temps plein dans le privé à but lucratif, en classes. À
    l'écran, la légende est en HTML à côté de la carte (cle_prive_lucratif) ; la carte exportée porte la sienne."""
    from . import cartes
    st = (sae or {}).get("statut_lits")
    v = _part_prive_lucratif(sae)
    if v is None or not isinstance(st, pd.DataFrame):
        return None
    try:
        f = cartes.fonds(ref)
    except Exception:  # noqa: BLE001
        f = None
    if not f:
        return None
    couleurs, infos = {}, {}
    noms = ref.deps.set_index("code")["nom"].to_dict()
    for code, x in v.items():
        k = classe_prive_lucratif(x)
        if k is None:
            continue
        couleurs[code] = COULEURS_PRIVE_LUCRATIF[k]
        tot = float(st.loc[code].sum()) if code in st.index else 0
        infos[code] = (f"{noms.get(code, code)}, {_pct_fig(x, 0 if x == 0 else 1)} des lits à temps plein dans le privé "
                       f"à but lucratif ({nombre(st.at[code, 'prive_lucratif'])} sur {nombre(tot)})")
    n = _effectifs_classes(v)

    def leg(el, x, y, largeur):
        fs = taille_role("petit", 560)
        return legende(el, x, y + fs, [("carre", COULEURS_PRIVE_LUCRATIF[k], f"{lab} ({n[k]})")
                                       for k, (_b, lab) in enumerate(config.CLASSES_PRIVE_LUCRATIF)],
                       largeur, fs) - fs * .4
    return cartes.carte_france(f["atlas_dep"], {}, "Part des lits de psychiatrie à temps plein dans le privé à but "
                               "lucratif, par département", couleurs=couleurs, legende_fn=leg if avec_legende else None,
                               legende=avec_legende, infos=infos, sans_signal=True)


def cle_prive_lucratif(sae) -> str | None:
    """Légende de la carte, en HTML à côté d'elle (sous elle au téléphone), avec le nombre de départements de chaque
    classe et leur répartition hors Mayotte, comme sur la maquette validée."""
    v = _part_prive_lucratif(sae)
    if v is None:
        return None
    n = _effectifs_classes(v)
    rep = repartition_hors_mayotte(v)
    return ('<div class="cle-carte"><ul class="classes-carte">' + "".join(
        f'<li><i style="background:{COULEURS_PRIVE_LUCRATIF[k]}"></i>{escape(lab).replace(" %", "\u202f%")} '
        f'<span class="muted">({n[k]})</span></li>' for k, (_b, lab) in enumerate(config.CLASSES_PRIVE_LUCRATIF))
        + f'</ul><p>Répartition des départements, hors Mayotte\u00a0: la part est sous {_pct_fig(rep.median())} dans '
          f'la moitié d’entre eux et dépasse {_pct_fig(rep.quantile(.75))} dans un quart.</p></div>')


# hospitalisations des jeunes pour geste auto-infligé (maquette validée le 13 décembre 2026,
# prototypes/gestes_jeunes_2026-12-13/) : hausse en indigo, baisse en corail, hasard en gris, non diffusé hachuré
JEUNES_TEINTES = {"hausse": "var(--d6, #3B32A8)", "baisse": "var(--d1, #B4380A)", "gris": "var(--d3, #ACAEB2)",
                  "nd": "url(#hachure-jeunes)"}
JEUNES_HACHURE = ('<defs><pattern id="hachure-jeunes" width="5" height="5" patternUnits="userSpaceOnUse" '
                  'patternTransform="rotate(45)"><rect width="5" height="5" fill="var(--nodata, #EEF0F4)"/>'
                  '<line x1="0" y1="0" x2="0" y2="5" stroke="var(--muted, #5B6275)" stroke-width="1.1"/></pattern></defs>')


def courbe_jeunes(C) -> str | None:
    """Taux pour 100 000 par classe d'âge, de 2012 à la dernière année (DREES) ; les 6 à 17 ans en couleur, les autres
    en encre discrète, valeur et nom au bout de chaque courbe, une infobulle par année sur la courbe des jeunes."""
    from . import gestes_jeunes as GJ
    if not C:
        return None
    S = C["serie"]
    jeunes = GJ.CLASSES[0][2]
    annees = [a for a, _, _ in S[jeunes]]
    hi = math.ceil(max(v for l in S for _, v, _ in S[l]) / 50) * 50
    fs = taille_role("texte", 640)
    etiq = {l: (nombre(S[l][-1][1]), l) for l in S}
    dr = max(120, max(len(v) + 2 + len(l) for v, l in etiq.values()) * fs * CHASSE + 12)
    f = Figure(640, 300, (44, round(dr), 30, 40))
    f.echelles(annees[0], annees[-1], 0, hi)
    for v in range(0, hi + 1, 50):
        f.ligne(f.g, f.Y(v), f.w - f.d, f.Y(v), DISCRET if v == 0 else LIGNE, .8 if v == 0 else .6)
        f.texte(f.g - 6, f.Y(v) + 4, nombre(v), "end")
    for a in annees:
        if a in (annees[0], annees[-1]) or (a - annees[0]) % 3 == 0 and annees[-1] - a >= 2:
            f.texte(f.X(a), f.h - f.b + 20, str(a), "start" if a == annees[0] else "end" if a == annees[-1] else "middle")
    f.texte(f.g, f.hh - 12, "Pour 100 000 habitants de chaque âge")
    for l in reversed(list(S)):
        f.chemin([(a, v) for a, v, _ in S[l]], JEUNES_TEINTES["hausse"] if l == jeunes else DISCRET,
                 2.6 if l == jeunes else 1.2)
    # étiquettes au bout des courbes, écartées pour ne jamais se toucher
    haut, bas, ecart = f.hh, f.h - f.b - 2, fs + 3
    bouts = sorted([[f.Y(S[l][-1][1]), l] for l in S])
    for i in range(1, len(bouts)):
        bouts[i][0] = max(bouts[i][0], bouts[i - 1][0] + ecart)
    bouts[-1][0] = min(bouts[-1][0], bas)
    for i in range(len(bouts) - 2, -1, -1):
        bouts[i][0] = min(bouts[i][0], bouts[i + 1][0] - ecart)
    bouts[0][0] = max(bouts[0][0], haut)
    for y, l in bouts:
        v, nm = etiq[l]
        c = JEUNES_TEINTES["hausse"] if l == jeunes else DISCRET
        f.ajout(f'<text x="{f.w - f.d + 8:.1f}" y="{y + 4:.1f}" font-size="{fs}" fill="{c}"'
                + (' font-weight="600"' if l == jeunes else "") + f'><tspan font-weight="700">{v}</tspan> {escape(nm)}</text>')
    for a, v, n in S[jeunes]:
        f.ajout(f'<circle cx="{f.X(a):.1f}" cy="{f.Y(v):.1f}" r="7" fill="transparent"><title>{a}, de 6 à 17 ans : '
                f'{nombre(n)} personnes hospitalisées, {nombre(v)} pour 100 000</title></circle>')
    return f.svg(f"Personnes hospitalisées en hôpital général pour un geste auto-infligé, pour 100 000 habitants de "
                 f"chaque âge, par classe d'âge, de {annees[0]} à {annees[-1]}, France (DREES)")


def _jeunes_cles(C) -> list[tuple[str, str, int]]:
    from . import gestes_jeunes as GJ
    n = C["dep"]["sens"].value_counts()
    items = [("hausse", "en hausse, au-delà du hasard"), ("gris", "écart qui peut tenir au hasard"),
             ("baisse", "en baisse, au-delà du hasard"),
             ("nd", f"non diffusé : moins de {GJ.SEUIL} jeunes en {GJ.A0}, ou effectif qui peut être inférieur à 5")]
    return [(k, t, int(n.get(k, 0))) for k, t in items if n.get(k, 0) or k == "baisse"]


def carte_jeunes(C, ref, avec_legende=True) -> str | None:
    """Évolution, par département, du taux de moins de 18 ans hospitalisés (Santé publique France). À l'écran la
    légende est en HTML à côté de la carte (cle_jeunes) ; la carte exportée porte la sienne."""
    from . import cartes
    from . import gestes_jeunes as GJ
    if not C:
        return None
    geoms = cartes.fonds(ref)["dep"]
    dep, a1 = C["dep"], C["a1"]
    couleurs, infos = {}, {}
    for code in geoms:
        if code not in dep.index:
            couleurs[code], infos[code] = JEUNES_TEINTES["nd"], f"{cartes.nom(code)} : non mesuré"
            continue
        r = dep.loc[code]
        couleurs[code] = JEUNES_TEINTES[r["sens"]]
        if r["sens"] == "nd":
            pourquoi = (f"effectif de {a1} qui peut être inférieur à 5" if r["n0"] >= GJ.SEUIL
                        else f"moins de {GJ.SEUIL} jeunes hospitalisés en {GJ.A0}")
            infos[code] = f"{r['nom']} : non diffusé, {pourquoi}"
        else:
            infos[code] = (f"{r['nom']} : {nombre(r['t0'])} pour 100 000 en {GJ.A0} ({GJ.effectif_txt(r['n0'])} jeunes), "
                           f"{nombre(r['t1'])} en {a1} ({GJ.effectif_txt(r['n1'])}), évolution {GJ.signe(r['evol'])}"
                           + ("" if r["sens"] != "gris" else ", écart qui peut tenir au hasard"))

    def leg(el, x, y, largeur):
        fs = taille_role("petit", 560)
        return legende(el, x, y + fs, [("carre", JEUNES_TEINTES[k], f"{t} ({n})") for k, t, n in _jeunes_cles(C)],
                       largeur, fs) - fs * .4
    svg = cartes.carte_france(geoms, {}, f"Évolution de {GJ.A0} à {a1} du taux de moins de 18 ans hospitalisés en "
                              f"hôpital général pour un geste auto-infligé, par département (Santé publique France)",
                              largeur=560, legende=avec_legende, legende_fn=leg if avec_legende else None,
                              couleurs=couleurs, infos=infos, sans_signal=True)
    # deux variantes de la carte (avec et sans légende) sont posées dans la même page : un identifiant de motif par
    # variante, pour qu'il reste unique dans le document (relecture du 14 décembre 2026)
    svg = re.sub(r"(<svg[^>]*>)", lambda m: m.group(1) + JEUNES_HACHURE, svg, count=1)
    return svg.replace("hachure-jeunes", "hachure-jeunes-" + ("l" if avec_legende else "c"))


def cle_jeunes(C) -> str | None:
    """Légende de la carte des jeunes, en HTML à côté d'elle, avec le nombre de départements de chaque classe."""
    if not C:
        return None
    style = {"hausse": f"background:{JEUNES_TEINTES['hausse']}",
             "gris": f"background:{JEUNES_TEINTES['gris']};box-shadow:inset 0 0 0 1px var(--muted)",
             "baisse": f"background:{JEUNES_TEINTES['baisse']}",
             "nd": "background:repeating-linear-gradient(45deg,var(--nodata) 0 3px,var(--muted) 3px 4px)"}
    return ('<div class="cle-carte"><ul class="cles-statut">' + "".join(
        f'<li><i style="{style[k]}"></i><span>{escape(t)} <span class="muted">({n})</span></span></li>'
        for k, t, n in _jeunes_cles(C)) + "</ul></div>")


def repartition_hors_mayotte(v: pd.Series) -> pd.Series:
    """Valeurs des départements pour les quartiles d'un tableau, sans les départements exclus des croisements."""
    return v.drop(index=list(config.DEPARTEMENTS_EXCLUS_CROISEMENTS), errors="ignore").dropna()


def lignes_formes(sae) -> list[dict]:
    """Lignes du tableau des soins hors de l'hospitalisation à temps plein, France entière : nombre, taux, départements
    qui en déclarent sur ceux du référentiel, et quartiles des départements qui en déclarent (hors Mayotte)."""
    t = (sae or {}).get("table")
    if not isinstance(t, pd.DataFrame):
        return []
    out = []
    for iid, col, ligne, _lab, groupe in config.SAE_FORMES:
        x = t[t["indicateur"] == iid]
        fr, dep = x[x["niveau"] == "FR"], x[x["niveau"] == "dep"].set_index("code")["valeur"]
        if fr.empty:
            continue
        q = repartition_hors_mayotte(dep)
        out.append({"id": iid, "col": col, "ligne": ligne, "groupe": groupe, "france": float(fr["nombre"].iloc[0]),
                    "taux": float(fr["valeur"].iloc[0]), "declarent": int(dep.notna().sum()), "sur": int(len(dep)),
                    "q1": float(q.quantile(.25)), "q3": float(q.quantile(.75))})
    return out


def tableau_formes(sae) -> str | None:
    """Tableau des soins hors de l'hospitalisation à temps plein, en HTML, posé comme une figure (md_html le reconnaît
    à son extension .html) : trois groupes, lits, places et actes, chacun avec son unité de taux. Au téléphone, chaque
    ligne s'empile, le taux suivi de son unité (style.css, table.formes)."""
    L = lignes_formes(sae)
    if not L:
        return None
    rangs = []
    for groupe, titre, unite in config.SAE_FORMES_GROUPES:
        lg = [r for r in L if r["groupe"] == groupe]
        if not lg:
            continue
        u = unite.replace("100 000", "100 000").replace("1 000", "1 000")
        rangs.append(f'<tr class="groupe"><th colspan="4" scope="colgroup">{escape(titre)}, {u}</th></tr>')
        for r in lg:
            rangs.append(
                f'<tr><td>{escape(r["ligne"])}</td><td class="court" data-l="France">{nombre(r["france"])}</td>'
                f'<td class="court" data-l="Taux">{nombre(r["taux"], 1)}<span class="u-tel"> {u.replace("habitants", "hab.")}</span></td>'
                f'<td class="court" data-l="Départements">{r["declarent"]} sur {r["sur"]} <span class="muted">· la moitié entre '
                f'{nombre(r["q1"], 1)} et {nombre(r["q3"], 1)}</span></td></tr>')
    titre = "Soins de psychiatrie hors de l’hospitalisation à temps plein, France entière"
    return (f'<div class="tableau-figure" data-titre="{escape(titre)}"><table class="formes">'
            '<thead><tr><th scope="col">Forme de soins</th><th scope="col">France</th><th scope="col">Taux</th>'
            '<th scope="col">Départements qui en déclarent</th></tr></thead><tbody>' + "".join(rangs)
            + "</tbody></table></div>")


def voiture(M: dict | None, tid: str) -> str | None:
    """Part des ménages sans voiture selon le temps de route médian de la commune jusqu'à la structure la plus proche
    (maquette validée le 12 décembre 2026) : cinq barres sur une largeur étroite, libellés au-dessus des barres, lisible
    au téléphone sans agrandir."""
    import re as _re
    from . import menages_voiture as MV
    if not M or tid not in M.get("types", {}):
        return None
    T, fr = M["types"][tid], M["france"]
    ref = fr["sans"] / fr["men"]
    L = T["lignes"]
    pct = lambda v, d=1: _nombre_brut(100 * v, d) + "\u202f%"  # noqa: E731
    pas = 54
    f = Figure(460, 34 + pas * len(L) + 24, (8, 52, 34, 24))
    vmax = max(.3, max(l["part"] for l in L) + .02)
    f.echelles(0, vmax, 0, 1)
    fs = f.fs("texte")

    def deux(x, y, corps, attr=""):
        """Le texte deux fois : d'abord son halo de la couleur du fond, puis le texte, pour que le halo d'un mot ne
        ronge jamais la lettre qui le précède (« moins, » devenait « moin, »)."""
        h = _re.sub(r'fill="[^"]*"', 'fill="var(--bg, #fff)"', corps)
        f.ajout(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{fs}" {attr} fill="var(--bg, #fff)" stroke="var(--bg, #fff)" '
                f'stroke-width="4" stroke-linejoin="round" aria-hidden="true">{h}</text>')
        f.ajout(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{fs}" {attr} fill="{ENCRE}">{corps}</text>')
    for v in (0, .1, .2, .3):
        if v <= vmax:
            f.ligne(f.X(v), f.hh - 6, f.X(v), f.h - f.b, DISCRET if v == 0 else LIGNE, .8 if v == 0 else .6)
            f.texte(f.X(v), f.h - f.b + 16, pct(v, 0), "start" if v == 0 else "middle")
    # trait de l'ensemble, continu, sous les étiquettes qui portent un halo du fond
    x = f.X(ref)
    f.ligne(x, f.hh - 6, x, f.h - f.b, ENCRE, 1.2, "4 3")
    deux(x, f.hh - 12, f"Ensemble des communes, {pct(ref)}", 'text-anchor="middle"')
    for i, l in enumerate(L):
        y = f.hh + pas * i
        etiq = f"{MV.gros(l['sans'])}{' de' if l['sans'] >= 1e6 else ''} ménages sans voiture"
        deux(f.X(0), y + 14, f'{escape(l["tranche"])}<tspan fill="{DISCRET}">, {etiq}</tspan>')
        f.ajout(f'<rect x="{f.X(0):.1f}" y="{y + 22:.1f}" width="{f.X(l["part"]) - f.X(0):.1f}" height="20" '
                f'fill="var(--r3, #3A3392)"><title>{escape(l["tranche"])} : {_nombre_brut(l["communes"])} communes, '
                f'{MV.gros(l["men"])}{" de" if l["men"] >= 1e6 else ""} ménages, dont {MV.gros(l["sans"])} sans voiture ({pct(l["part"])}) ; 80 ans et '
                f'plus, {pct(l["p80"])} des habitants</title></rect>')
        deux(f.X(l["part"]) + 6, y + 37, pct(l["part"]), 'font-weight="600"')
    return f.svg(f"Part des ménages sans voiture selon le temps de route médian de la commune {T['jusqua']}, "
                 f"recensement de {MV.ANNEE} (INSEE)")


def ecrire(out, agg, ref, professions, contexte, R):
    """Écrit les figures dans out/graphiques/ et renvoie la liste des noms produits."""
    from . import indicateurs
    dossier = out / "graphiques"
    dossier.mkdir(exist_ok=True)
    lab = dict(zip(professions["id"], professions["libelle"]))
    ctxlab = indicateurs.libelles(contexte)
    from .cartes import retenir_noms
    retenir_noms(ref)
    # inscrits au répertoire par profession, quand la profession correspond à un libellé du RPPS
    from .export import _parcours
    pc = _parcours(agg, professions.attrs.get("inscrits"), lab)
    agg.inscrits_par_prof = ({} if pc is None or "inscrits" not in pc else
                             {p: int(v) for p, v in zip(pc["prof"], pc["inscrits"]) if pd.notna(v)})
    from .analyses import tables
    n_epci, _d, pop_epci = tables(agg, ref, "epci", "all")
    moy_epci = n_epci.sum() / pop_epci.sum() * 1e4
    poser_unites(agg, ref)
    figures = {}

    def variantes(nom, fn, profs, defaut):
        """Figure par défaut (celle que commente le texte) et une variante par autre profession."""
        for q in [defaut] + [x for x in profs if x != defaut]:
            try:
                svg = fn(q)
            except Exception as e:  # noqa: BLE001
                log.warning("figure %s pour %s impossible (%s)", nom, q, e)
                svg = None
            if svg:
                figures[nom if q == defaut else f"{nom}__{q}"] = marquer(svg, pluriel_simple(lab.get(q, q)))
            elif q == defaut:
                return

    ctxunite = {d["id"]: d["unite"] for d in indicateurs.liste(contexte)}
    # année de chaque indicateur, lue dans le catalogue (point A17 de l'audit d'un regard neuf du 30 novembre 2026)
    ctxannee = {d["id"]: annee_catalogue(d) for d in indicateurs.liste(contexte)}
    variantes("quadrants_sm", lambda q: quadrants(R, lab, ctxlab, q, ctxunite, ctxannee), ["psychiatre", "psychologue",
                                                                               "q_psychiatrie_enfant"],
              "psychiatre")
    for cle in ("sm", "sante"):
        pr = VARIANTES[cle]
        figures[f"lorenz_{cle}"] = lorenz(R, lab, cle)
        variantes(f"effet_ville_{cle}", lambda q, c=cle: effet_ville(R, lab, ctxlab, c, q), pr, PRINCIPALE[cle])
        variantes(f"escalier_{cle}", lambda q, c=cle: escalier(R, lab, c, moy_epci.get(q, 0), q), pr, PRINCIPALE[cle])
        variantes(f"entonnoir_{cle}", lambda q, c=cle: entonnoir(R, lab, c, q), pr, PRINCIPALE[cle])
        variantes(f"porte_{cle}", lambda q, c=cle: porte(R, lab, c, q), pr, PRINCIPALE[cle])
        figures[f"distance_{cle}"] = distances(R, lab, cle)
        variantes(f"parcours_{cle}", lambda q: parcours(agg, lab, q), pr, PRINCIPALE[cle])
    # addictologie, consommations régionales (22 octobre 2026)
    try:
        figures["addicto_regions"] = regions_intervalles((contexte or {}).get("odisse"), ref, config.ADDICTO_ODISSE)
    except Exception as e:  # noqa: BLE001
        log.warning("figure addicto_regions impossible (%s)", e)
    L = getattr(agg, "lieux", None)
    for cle, types in lieux_profil.types_eloignement().items():
        for tid in types:
            svg = eloignement(L, tid)
            if not svg:
                continue
            lib = {x[0]: x[1] for x in config.LIEUX_TYPES}.get(tid, tid)
            court = lib.replace("Centres médico-psychologiques (CMP)", "CMP").split(",")[0]
            figures[f"eloignement_{cle}" if tid == types[0] else f"eloignement_{cle}__{tid}"] = marquer(svg, court)
    figures.update(cartes_nationales(agg, ref, lab, R))
    # ménages sans voiture et temps de route, une variante par type de structure (maquette du 12 décembre 2026)
    from . import menages_voiture as MV
    for i, (tid, court, _de, _j) in enumerate(MV.TYPES):
        try:
            svg = voiture(R.get("menages_voiture"), tid)
        except Exception as e:  # noqa: BLE001
            log.warning("figure voiture_sm pour %s impossible (%s)", tid, e)
            svg = None
        if svg:
            figures["voiture_sm" if i == 0 else f"voiture_sm__{tid}"] = marquer(svg, court)
        elif i == 0:
            break
    ctx = contexte["contexte"] if contexte else None
    variantes("bivariee_sm", lambda q: bivariee(ref, ctx, agg, lab, ctxlab, q), ["psychiatre", "psychologue"], "psychiatre")
    variantes("gwr_sm", lambda q: gwr_carte(ref, R, lab, q), ["psychologue", "psychiatre"], "psychologue")
    try:
        figures["combinaisons_sm"] = combinaisons_carte(agg, ref)
    except Exception as e:  # noqa: BLE001
        log.warning("figure combinaisons_sm impossible (%s)", e)
    # psychiatrie à l'hôpital, statut des lits et soins hors du temps plein (maquette validée le 12 décembre 2026)
    sae = (contexte or {}).get("sae")
    # à l'écran la figure sans sa légende, suivie de sa clé en HTML (nom.cle.html) ; à l'export, la figure entière
    # (export/nom.svg, repris par « Citer et exporter »), maquette validée le 12 décembre 2026
    jeunes = (R or {}).get("gestes_jeunes")
    try:
        figures["jeunes_courbe_sm"] = courbe_jeunes(jeunes)
    except Exception as e:  # noqa: BLE001
        log.warning("figure jeunes_courbe_sm impossible (%s)", e)
    for nom, fn, cle in (("statut_lits_sm", lambda lg: statut_lits(sae, lg), lambda: cle_statut_lits(sae)),
                         ("carte_prive_lucratif_sm", lambda lg: carte_prive_lucratif(sae, ref, lg), lambda: cle_prive_lucratif(sae)),
                         ("jeunes_carte_sm", lambda lg: carte_jeunes(jeunes, ref, lg), lambda: cle_jeunes(jeunes))):
        try:
            figures[nom], entiere, html = fn(False), fn(True), cle()
        except Exception as e:  # noqa: BLE001
            log.warning("figure %s impossible (%s)", nom, e)
            continue
        if figures[nom] and entiere and html:
            (dossier / "export").mkdir(exist_ok=True)
            (dossier / "export" / f"{nom}.svg").write_text(entiere, encoding="utf-8")
            (dossier / f"{nom}.cle.html").write_text(html, encoding="utf-8")
    faites = []
    for nom, svg in figures.items():
        if svg:
            (dossier / f"{nom}.svg").write_text(svg, encoding="utf-8")
            faites.append(nom)
    # un tableau posé comme une figure s'écrit en HTML (md_html le reprend sous son titre, avec « Citer et exporter »)
    try:
        tab = tableau_formes(sae)
    except Exception as e:  # noqa: BLE001
        log.warning("tableau formes_sm impossible (%s)", e)
        tab = None
    if tab:
        (dossier / "formes_sm.html").write_text(tab, encoding="utf-8")
        faites.append("formes_sm")
    return faites
