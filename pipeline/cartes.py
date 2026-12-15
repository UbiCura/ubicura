"""Cartes SVG des rapports territoriaux. Les contours des communes (le fichier qui sert déjà au voisinage et
aux distances) sont réunis par morceau d'intercommunalité situé dans un département, et par département.
Les contours simplifiés sont gardés en cache dans donnees/intermediaire/, et refaits si le fichier des
contours ou le découpage des communes change."""
from __future__ import annotations

import json
import math
from html import escape

from . import affichage as AF, config
from .graphiques import CHASSE, CORAIL, DISCRET, ENCRE, LIGNE, VIOLET, VIOLET_PALE, taille_role
from .lecture import nombre
from .util import JOURNAL, log

CACHE = config.INTER / "fonds_territoires.json"
CACHE_COMMUNES = config.INTER / "fonds_communes.json"
# noms des territoires par code (départements, intercommunalités, morceaux, communes), pour les info-bulles
NOMS: dict = {}
# signaux « donnée fragile ici » (9 octobre 2026), symbole ocre marqué « ! », la couleur du territoire ne change pas
FRAGILE = "var(--signal, #8A5A0E)"
SIGNAL_MAYOTTE = "Mayotte, données incomplètes, densités surestimées d'environ un quart (population de 2017)"
SIGNAL_SUICIDE = "Île-de-France, décès par suicide nettement sous-déclarés"
MAYOTTE: set = {"976"}   # jamais « 06 », qui est aussi le code des Alpes-Maritimes


def symbole_fragile(x, y, info, r=5.5) -> str:
    return (f'<g><title>{escape(info)}</title><circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{FRAGILE}" '
            f'stroke="var(--bg, #FFFFFF)" stroke-width="1"/><text x="{x:.1f}" y="{y + r * .55:.1f}" text-anchor="middle" '
            f'font-size="{r * 1.5:.0f}" font-weight="700" fill="var(--bg, #FFFFFF)">!</text></g>')


def signaux(codes, suicide=False) -> dict:
    """Signal de chaque territoire concerné, Mayotte toujours, l'Île-de-France sur les figures du suicide.
    Codes de départements, d'intercommunalités ou de communes seulement, jamais de régions (« 06 » et « 11 » sont
    aussi les Alpes-Maritimes et l'Aude)."""
    out = {}
    for c in codes:
        c = str(c)
        if c in MAYOTTE or c.startswith("976"):
            out[c] = SIGNAL_MAYOTTE
        elif suicide and c in config.DEPS_ILE_DE_FRANCE:
            out[c] = SIGNAL_SUICIDE
    return out


def lignes_signal(lab, largeur=560, x=8) -> list[str]:
    """Libellé coupé en lignes qui tiennent dans la figure, quelle que soit la police (6,2 px par signe à 11 px)."""
    import math
    import textwrap
    maxi = max(20, int((largeur - x - 30) / (taille_role("petit", largeur) * CHASSE)))
    n = math.ceil(len(lab) / maxi)
    # lignes de longueur voisine, pour ne jamais laisser un mot seul sur la dernière ligne
    return textwrap.wrap(lab, min(maxi, math.ceil(len(lab) / n) + 8))


def legende_signaux(el, x, y, libelles, largeur=560) -> float:
    fs = taille_role("petit", largeur)
    for lab in sorted(set(libelles)):
        el.append(symbole_fragile(x + 7, y + 6, lab))
        lignes = lignes_signal(lab, largeur, x)
        el.append(f'<text x="{x + 20}" y="{y + 10}" font-size="{fs}" fill="{DISCRET}">'
                  + "".join(f'<tspan x="{x + 20}" dy="{0 if i == 0 else round(fs * 1.35, 1)}">{escape(t)}</tspan>'
                            for i, t in enumerate(lignes)) + '</text>')
        y += 20 + fs * 1.35 * (len(lignes) - 1)
    return y


def retenir_noms(ref, extra: dict | None = None):
    """Noms affichés au survol et au clic des cartes et des points."""
    NOMS.update(ref.deps.set_index("code")["nom"].to_dict())
    NOMS.update(ref.epci.set_index("code")["nom"].to_dict())
    NOMS.update(ref.communes.set_index("code")["nom"].to_dict())
    NOMS.update(extra or {})
    com = ref.communes
    MAYOTTE.update(com.loc[com["dep"] == "976", "epci"].dropna().astype(str))
    MAYOTTE.update(com.loc[com["dep"] == "976", "code"].astype(str))


def nom(code) -> str:
    return str(NOMS.get(code, code))
TOLERANCE_COMMUNES = .004   # simplification forte des communes (environ 300 à 400 m), pour des rapports légers
TOLERANCE = .002        # simplification des contours des rapports, en degrés (environ 150 à 200 m)
TOLERANCE_ATLAS = .006  # simplification plus forte pour l'atlas, qui affiche toute la France
FOND_ATLAS = config.INTER / "fond_atlas.topojson.json"

# classes de densité rapportée à l'ensemble des territoires du même niveau (décision du 5 octobre 2026),
# de la plus faible à la plus forte. Palette divergente,
# corail en dessous de l'ensemble, indigo au-dessus, et un gris neutre pour les territoires proches de l'ensemble,
# pour que la couleur soit réservée aux vrais écarts (révision du 4 octobre 2026).
CLASSES = [(None, "var(--d0, #6B1F02)", "aucun professionnel"),
           (.5, "var(--d1, #B4380A)", "moins de la moitié de l'ensemble"),
           (.8, "var(--d2, #F99356)", "de la moitié à 0,8 fois l'ensemble"),
           (1.25, "var(--d3, #ACAEB2)", "proche de l'ensemble (0,8 à 1,25 fois)"),
           (2, "var(--d4, #888DEC)", "de 1,25 à 2 fois l'ensemble"),
           (math.inf, "var(--d6, #3B32A8)", "plus de 2 fois l'ensemble")]


def _simplifier(d: dict, tol: float) -> dict:
    """Simplifie un ensemble de territoires jointifs en gardant des frontières communes entre voisins."""
    import numpy as np
    import shapely
    cles = list(d)
    try:
        geoms = shapely.coverage_simplify(np.array([d[k] for k in cles], dtype=object), tol)
    except Exception as e:  # noqa: BLE001
        log.warning("simplification par couverture impossible (%s), simplification séparée", e)
        geoms = [d[k].simplify(tol, preserve_topology=True) for k in cles]
    return {k: g for k, g in zip(cles, geoms) if g is not None and not g.is_empty}


def fonds(ref) -> dict | None:
    """Renvoie {"piece": {dep_epci: géométrie}, "dep": {code: géométrie}} pour les rapports territoriaux, et
    {"atlas_epci", "atlas_dep"} plus simplifiés pour l'atlas, ou None sans contours."""
    try:
        import shapely
        from shapely.geometry import shape
    except ImportError:
        return None
    from .sources import contours
    src = contours.FICHIER
    if not src.exists():
        return None
    cle = {"source": src.stat().st_mtime, "communes": int(len(ref.communes)), "tolerance": TOLERANCE,
           "tolerance_atlas": TOLERANCE_ATLAS, "epci": int(ref.communes["epci"].nunique()), "version": 2}
    if CACHE.exists():
        try:
            c = json.loads(CACHE.read_text(encoding="utf-8"))
            if c.get("cle") == cle:
                return {niv: {k: shapely.from_wkt(v) for k, v in d.items()} for niv, d in c["fonds"].items()}
        except Exception as e:  # noqa: BLE001
            log.warning("cache des fonds de carte illisible (%s), il est refait", e)
    gj = json.loads(src.read_text(encoding="utf-8"))
    actuels = set(ref.communes["code"])
    rat = ref.communes.set_index("code")[["dep", "epci"]]
    par_piece = {}
    for f in gj["features"]:
        c = f["properties"].get("code")
        c = c if c in actuels else ref.anciens.get(c)
        if not c:
            continue
        g = shape(f["geometry"])
        g = g if g.is_valid else g.buffer(0)
        par_piece.setdefault(f"{rat.at[c, 'dep']}_{rat.at[c, 'epci']}", []).append(g)
    piece = {k: shapely.union_all(v) for k, v in par_piece.items()}
    par_dep, par_epci = {}, {}
    for k, g in piece.items():
        d, e = k.split("_", 1)
        par_dep.setdefault(d, []).append(g)
        par_epci.setdefault(e, []).append(g)
    dep = {k: shapely.union_all(v) for k, v in par_dep.items()}
    epci = {k: shapely.union_all(v) for k, v in par_epci.items()}
    out = {"piece": _simplifier(piece, TOLERANCE), "dep": _simplifier(dep, TOLERANCE),
           "atlas_epci": _simplifier(epci, TOLERANCE_ATLAS), "atlas_dep": _simplifier(dep, TOLERANCE_ATLAS)}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"cle": cle, "fonds": {n: {k: g.wkt for k, g in d.items()} for n, d in out.items()}}),
                     encoding="utf-8")
    JOURNAL.controle("Fonds de carte (contours IGN réunis)",
                     f"{len(piece)} morceaux d'intercommunalité, {len(epci)} intercommunalités, {len(dep)} départements")
    return out


def fonds_communes(ref) -> dict | None:
    """Contours simplifiés des communes, regroupés par département, {dep: {commune: géométrie}}, pour les cartes des
    temps de trajet des rapports départementaux (audit 4.6). Cache dans donnees/intermediaire."""
    try:
        import shapely
        from shapely.geometry import shape
    except ImportError:
        return None
    from .sources import contours
    src = contours.FICHIER
    if not src.exists():
        return None
    cle = {"source": src.stat().st_mtime, "communes": int(len(ref.communes)), "tolerance": TOLERANCE_COMMUNES,
           "version": 1}
    if CACHE_COMMUNES.exists():
        try:
            c = json.loads(CACHE_COMMUNES.read_text(encoding="utf-8"))
            if c.get("cle") == cle:
                return {d: {k: shapely.from_wkt(v) for k, v in m.items()} for d, m in c["fonds"].items()}
        except Exception as e:  # noqa: BLE001
            log.warning("cache des contours des communes illisible (%s), il est refait", e)
    gj = json.loads(src.read_text(encoding="utf-8"))
    actuels = set(ref.communes["code"])
    dep = ref.communes.set_index("code")["dep"]
    par_com = {}
    for f in gj["features"]:
        c = f["properties"].get("code")
        c = c if c in actuels else ref.anciens.get(c)
        if not c:
            continue
        g = shape(f["geometry"])
        par_com.setdefault(c, []).append(g if g.is_valid else g.buffer(0))
    com = {k: shapely.union_all(v) for k, v in par_com.items()}
    simple = _simplifier(com, TOLERANCE_COMMUNES)
    out = {}
    for k, g in simple.items():
        out.setdefault(dep[k], {})[k] = g
    CACHE_COMMUNES.parent.mkdir(parents=True, exist_ok=True)
    CACHE_COMMUNES.write_text(json.dumps({"cle": cle, "fonds": {d: {k: shapely.to_wkt(g, rounding_precision=4)
                                                                     for k, g in m.items()} for d, m in out.items()}}),
                              encoding="utf-8")
    return out


def topojson(objets: dict, q=100_000) -> dict:
    """TopoJSON minimal (un arc par anneau, coordonnées quantifiées et codées en écarts). objets associe un
    nom de couche à (nom de la propriété, {code: géométrie})."""
    from shapely.geometry.polygon import orient
    geoms = [g for _p, d in objets.values() for g in d.values()]
    b = [g.bounds for g in geoms]
    x0, y0 = min(x[0] for x in b), min(x[1] for x in b)
    x1, y1 = max(x[2] for x in b), max(x[3] for x in b)
    kx, ky = (x1 - x0) / (q - 1), (y1 - y0) / (q - 1)
    arcs, out = [], {}
    for nom, (prop, d) in objets.items():
        gs = []
        for code, g in d.items():
            polys = []
            for p in getattr(g, "geoms", [g]):
                if p.is_empty or not hasattr(p, "exterior"):
                    continue
                p = orient(p, sign=-1.0)   # anneau extérieur dans le sens des aiguilles, convention de d3
                anneaux = []
                for r in [p.exterior] + list(p.interiors):
                    pts, prec = [], None
                    for x, y, *_ in r.coords:
                        c = (round((x - x0) / kx), round((y - y0) / ky))
                        if c != prec:
                            pts.append(c)
                            prec = c
                    if len(pts) < 4:
                        continue
                    delta = [list(pts[0])] + [[pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]]
                                              for i in range(1, len(pts))]
                    arcs.append(delta)
                    anneaux.append([len(arcs) - 1])
                if anneaux:
                    polys.append(anneaux)
            if polys:
                gs.append({"type": "MultiPolygon", "arcs": polys, "properties": {prop: code}})
        out[nom] = {"type": "GeometryCollection", "geometries": gs}
    return {"type": "Topology", "transform": {"scale": [kx, ky], "translate": [x0, y0]}, "objects": out, "arcs": arcs}


def ecrire_fond_atlas(ref) -> bool:
    """Fond de carte de l'atlas (intercommunalités, départements et régions), fabriqué à partir des contours de
    l'IGN. Les régions sont la réunion de leurs départements simplifiés, leurs frontières suivent donc exactement
    celles des départements."""
    import shapely
    f = fonds(ref)
    if not f:
        return False
    region = ref.deps.set_index("code")["reg"]
    par_reg = {}
    for d, g in f["atlas_dep"].items():
        if d in region.index:
            par_reg.setdefault(region[d], []).append(g)
    reg = {k: shapely.union_all(v) for k, v in par_reg.items()}
    topo = topojson({"epci": ("epci", f["atlas_epci"]), "dep": ("dep", f["atlas_dep"]), "reg": ("reg", reg)})
    FOND_ATLAS.write_text(json.dumps(topo, separators=(",", ":")), encoding="utf-8")
    log.info("fond de carte de l'atlas écrit (%.1f Mo)", FOND_ATLAS.stat().st_size / 1e6)
    return True


def classe(rapport, gris=False):
    """Indice de la classe d'une densité rapportée à la moyenne des territoires du même niveau (rapport = densité /
    moyenne). gris, l'écart reste dans la marge ou peut tenir au hasard (au_hasard) : classe du milieu."""
    if gris:
        return GRIS
    if rapport is None or not math.isfinite(rapport) or rapport <= 0:
        return 0
    return next(i for i, (borne, _c, _l) in enumerate(CLASSES) if borne is not None and rapport < borne)


GRIS = 3   # classe « proche de l'ensemble », gris du milieu
GRIS_HASARD = "proche de l'ensemble, ou écart qui peut tenir au hasard"


def au_hasard(rapports: dict, effectifs: dict, bases: dict, reference) -> set:
    """Territoires laissés en gris parce que l'écart à l'ensemble ne dépasse pas ce que le hasard explique, ou parce
    que l'effectif est petit (moins de 5) : la règle des fiches et de l'atlas (affichage.couleur, décision du
    30 octobre 2026, audit du 6 novembre : une intercommunalité à 1 psychiatre pour 1,3 attendu était colorée).
    rapports {code: densité / reference}, effectifs {code: professionnels}, bases {code: habitants}, reference la
    densité de l'ensemble pour 10 000 habitants."""
    if not reference:
        return set()
    out = set()
    for code, r_ in rapports.items():
        if r_ is None or not math.isfinite(r_):
            continue
        n, b = effectifs.get(code), bases.get(code)
        if n is None or not b or AF.couleur(n, r_ * reference, reference, b, 1e4) is None:
            out.add(code)
    return out


def _anneaux(g):
    polys = getattr(g, "geoms", [g])
    for p in polys:
        if p.is_empty or not hasattr(p, "exterior"):
            continue
        yield list(p.exterior.coords)
        for i in p.interiors:
            yield list(i.coords)


MARQUE_CMP = "aucun psychiatre déclaré, mais au moins un CMP selon FINESS"


def libelles_classes(reference=None, unite=None, fac=10000, hasard=False):
    """Libellés de la légende des classes. Avec une valeur de référence (pour 10 000 habitants), chaque classe donne
    aussi ses bornes en valeurs réelles (remarque du 12 octobre 2026, la légende ne parlait qu'en fois la
    moyenne), dans l'unité de la profession (fac, 100 000 pour une profession rare) et avec les arrondis des pages.
    hasard, la classe du milieu dit aussi qu'elle reçoit les écarts qui peuvent tenir au hasard."""
    unite = unite or ("pour 100 000 hab." if fac == 100000 else "pour 10 000 hab.")
    milieu = lambda i, lab: GRIS_HASARD if hasard and i == GRIS else lab  # noqa: E731
    if not reference:
        return [milieu(i, lab) for i, (_b, _c, lab) in enumerate(CLASSES)]
    v = lambda r: AF.nombre(r * reference * fac / 1e4, "taux")  # noqa: E731
    bornes = [b for b, _c, _l in CLASSES]
    out = []
    for i, (b, _c, lab) in enumerate(CLASSES):
        if b is None:
            out.append(lab)
        elif i == 1:
            out.append(f"moins de {v(b)} {unite}, {lab}")
        elif b == math.inf:
            out.append(f"plus de {v(bornes[i - 1])} {unite}, {lab}")
        else:
            out.append(f"de {v(bornes[i - 1])} à {v(b)} {unite}, "
                       + ("ou écart qui peut tenir au hasard" if hasard and i == GRIS else lab))
    return out


def info_territoire(code, r_, reference=None, fac=10000):
    """Texte de l'infobulle d'un territoire, sa valeur et son écart à l'ensemble des territoires du même niveau. La
    densité s'écrit dans l'unité de la profession (fac) avec les arrondis des pages (affichage.nombre), comme le
    tableau sous la carte ; aucun professionnel s'écrit en mots (audit du 6 novembre 2026, « 0,8 » sur la carte et
    « 0,75 » dans le tableau, « 0,0 pour 10 000 habitants, 0,0 fois l'ensemble »)."""
    if r_ is None or not math.isfinite(r_):
        return nom(code)
    if r_ == 0:
        return f"{nom(code)}, {AF.STATUTS['aucun']}"
    if reference:
        return (f"{nom(code)}, {AF.nombre(r_ * reference * fac / 1e4, 'taux')} {AF.txt_unite(fac)}, "
                f"{AF.ecart_mots(r_ - 1)}")
    return f"{nom(code)}, indice {nombre(r_ * 100)} (ensemble = 100)"


def carte(geoms: dict, rapports: dict, etiquettes: dict, titre: str, largeur=560, hauteur_max=520, legende=True,
          marques=None, legende_marque=MARQUE_CMP, reference=None, moyenne="", note_etiquettes="", fac=10000,
          effectifs=None, bases=None) -> str:
    """Carte choroplèthe. geoms {code: géométrie}, rapports {code: densité / densité de référence},
    etiquettes {code: texte court posé sur le territoire}. reference est la densité de référence (pour 10 000
    habitants), moyenne son nom (« ensemble des intercommunalités »), note_etiquettes dit à quoi renvoient
    les étiquettes posées sur la carte. fac, l'unité d'affichage de la profession (100 000 pour une profession rare).
    Avec effectifs et bases (habitants), un écart qui peut tenir au hasard reste en gris (au_hasard)."""
    geoms = {k: g for k, g in geoms.items() if g is not None and not g.is_empty}
    if not geoms:
        return ""
    xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in geoms.values()))
    x0, x1, y0, y1 = min(xs0), max(xs1), min(ys0), max(ys1)
    k = math.cos(math.radians((y0 + y1) / 2))
    lw, lh = (x1 - x0) * k or 1e-6, (y1 - y0) or 1e-6
    marques = [c for c in (marques or []) if c in geoms]
    fs_t, fs_p = taille_role("texte", largeur), taille_role("petit", largeur)
    entete = ([f"{moyenne[0].upper() + moyenne[1:]}, {AF.nombre(reference * fac / 1e4, 'taux')} {AF.txt_unite(fac)}"]
              if reference and moyenne else []) + ([note_etiquettes] if note_etiquettes and etiquettes else [])
    hasard = effectifs is not None and bases is not None
    gris = au_hasard(rapports, effectifs, bases, reference) if hasard else set()
    # légende des seules classes possibles : avec la règle du hasard, un territoire sans professionnel (petit effectif)
    # reste en gris, la classe « aucun professionnel » n'est gardée que si un territoire la prend
    utilisees = {classe(rapports.get(c), c in gris) for c in geoms}
    entrees = [(c_, lab) for i, ((_b, c_, _l), lab) in enumerate(zip(CLASSES, libelles_classes(reference, fac=fac,
                                                                                                hasard=hasard)))
               if not (hasard and i == 0 and 0 not in utilisees)]
    nb_cl = len(entrees)
    marge, leg = 8, (22 * (nb_cl + len(entete) + (1 if marques else 0)) + 12) if legende else 0
    s = min((largeur - 2 * marge) / lw, (hauteur_max - 2 * marge) / lh)
    h = lh * s + 2 * marge
    P = lambda x, y: (marge + (x - x0) * k * s, marge + (y1 - y) * s)  # noqa: E731
    el = []
    for code, g in geoms.items():
        c = CLASSES[classe(rapports.get(code), code in gris)][1]
        d = _trace_relatif(_anneaux(g), P)
        info = info_territoire(code, rapports.get(code), reference, fac)
        el.append(f'<path d="{d}" fill="{c}" fill-rule="evenodd" stroke="var(--contour, #FFFFFF)" stroke-width=".6">'
                  f'<title>{escape(info)}</title></path>')
    for code, t in etiquettes.items():
        if code in geoms:
            px, py = P(*geoms[code].representative_point().coords[0])
            el.append(f'<text x="{px:.1f}" y="{py + 4:.1f}" text-anchor="middle" font-size="{fs_p}" font-weight="600" '
                      f'fill="{ENCRE}" stroke="var(--bg, #FFFFFF)" stroke-width="3" paint-order="stroke">{escape(str(t))}</text>')
    # signal d'une limite des données posé sur le territoire, sans changer sa couleur (demande du 9 octobre)
    fragiles = signaux(geoms)
    for lab in sorted(set(fragiles.values())):
        el.append(symbole_fragile(largeur - 10, 10, lab))
    if legende and fragiles:
        leg += sum(22 + 14 * (len(lignes_signal(lab, largeur, marge)) - 1) for lab in set(fragiles.values()))
    for code in marques:
        px, py = P(*geoms[code].representative_point().coords[0])
        el.append(f'<circle cx="{px + 13:.1f}" cy="{py - 9:.1f}" r="4.5" fill="var(--bg, #FFFFFF)" stroke="{ENCRE}" '
                  f'stroke-width="1.6"><title>{escape(nom(code))}, {escape(legende_marque)}</title></circle>')
    if legende:
        for j, txt in enumerate(entete):
            gras = ' font-weight="600"' if j == 0 and reference and moyenne else ""
            el.append(f'<text x="{marge}" y="{h + 19 + 22 * j:.1f}" font-size="{fs_t}" fill="{ENCRE if gras else DISCRET}"'
                      f'{gras}>{escape(txt)}</text>')
    h0 = h + 22 * len(entete) if legende else h
    for i, (c, lab) in enumerate(entrees if legende else []):
        y = h0 + 8 + 22 * i
        el.append(f'<rect x="{marge}" y="{y:.1f}" width="16" height="14" fill="{c}" stroke="{LIGNE}"/>')
        el.append(f'<text x="{marge + 24}" y="{y + 11:.1f}" font-size="{fs_t}" fill="{DISCRET}">{escape(lab)}</text>')
    if legende and fragiles:
        legende_signaux(el, marge, h0 + 8 + 22 * (nb_cl + (1 if marques else 0)), fragiles.values(), largeur)
    if legende and marques:
        y = h0 + 8 + 22 * nb_cl
        el.append(f'<circle cx="{marge + 8}" cy="{y + 7:.1f}" r="4.5" fill="var(--bg, #FFFFFF)" stroke="{ENCRE}" '
                  f'stroke-width="1.6"/>')
        el.append(f'<text x="{marge + 24}" y="{y + 11:.1f}" font-size="{fs_t}" fill="{DISCRET}">{escape(legende_marque)}</text>')
    H = h + leg
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur} {H:.0f}" role="img" '
            f'aria-label="{escape(titre)}" font-family="Work Sans, system-ui, sans-serif">'
            f"<title>{escape(titre)}</title>" + "".join(el) + "</svg>")


# ---------------------------------------------------------------- diagrammes de l'audit du 4 octobre 2026
def _legende(el, x, y, largeur, hasard=False):
    """Légende des classes, sur une ou deux lignes selon la largeur. hasard, la classe du milieu reçoit aussi les
    écarts qui peuvent tenir au hasard (au_hasard)."""
    fs = taille_role("petit", largeur + 16)
    libs = [GRIS_HASARD if hasard and i == GRIS else lab for i, (_b, _c, lab) in enumerate(CLASSES)]
    # autant de colonnes que la largeur en laisse au plus long libellé, jamais un libellé qui chevauche le suivant
    # (remarque du 6 novembre 2026 sur les PDF, « … peut tenir au hasard » sous la classe voisine)
    colonnes = 2 if largeur < 700 else 3
    while colonnes > 1 and 20 + max(len(t) for t in libs) * fs * .56 + 12 > largeur / colonnes:
        colonnes -= 1
    pas = largeur / colonnes
    for i, (_b, c, _lab) in enumerate(CLASSES):
        lab = libs[i]
        xx, yy = x + (i % colonnes) * pas, y + (i // colonnes) * 20
        el.append(f'<rect x="{xx:.0f}" y="{yy}" width="14" height="12" fill="{c}" stroke="{LIGNE}"/>')
        el.append(f'<text x="{xx + 20:.0f}" y="{yy + 10}" font-size="{fs}" fill="{DISCRET}">{escape(lab)}</text>')
    return y + 20 * ((len(CLASSES) + colonnes - 1) // colonnes)


# Secteurs de psychiatrie (29 octobre 2026). Chaque secteur porte son code en clair, la couleur ne sert qu'à séparer
# deux secteurs voisins (coloriage glouton du graphe des secteurs qui se touchent), d'où des teintes claires, sans le
# corail des écarts ni l'ocre réservé aux limites. Codes écrits à l'encre sombre, lisibles sur chaque teinte.
TEINTES_SECTEURS = ["#cde2fb", "#c4ecdc", "#ddd8f7", "#d9ebc8", "#f6d5e2", "#e3e2dc", "#bfe0ea", "#efe3c9"]


def teintes_secteurs(geoms: dict, secteurs: dict) -> tuple[dict, dict, dict]:
    """Contour de chaque secteur (communes d'un seul secteur), sa teinte (indice dans TEINTES_SECTEURS) et ses voisins.
    Deux secteurs se touchent à un kilomètre près (les contours simplifiés laissent des jours), une ville partagée
    comptant dans chacun de ses secteurs (les secteurs qui se rejoignent dans Amiens sont voisins). Coloriage glouton,
    les secteurs qui ont le plus de voisins d'abord."""
    import shapely
    seuls, avec_partagees = {}, {}
    for c, g in geoms.items():
        s = secteurs.get(c) or []
        if len(s) == 1:
            seuls.setdefault(s[0], []).append(g)
        for x in s:
            avec_partagees.setdefault(x, []).append(g)
    poly = {s: shapely.union_all(v) for s, v in seuls.items()}
    etendu = {s: shapely.union_all(v) for s, v in avec_partagees.items() if s in poly}
    codes = sorted(poly)
    voisins = {s: set() for s in codes}
    for i, a in enumerate(codes):
        ga = etendu[a].buffer(0.01)
        for b in codes[i + 1:]:
            if ga.intersects(etendu[b]):
                voisins[a].add(b)
                voisins[b].add(a)
    teinte = {}
    for s in sorted(codes, key=lambda x: (-len(voisins[x]), x)):
        prises = {teinte[v] for v in voisins[s] if v in teinte}
        teinte[s] = next(i for i in range(len(TEINTES_SECTEURS) + 1) if i not in prises) % len(TEINTES_SECTEURS)
    return poly, teinte, voisins


# structures posées sur la carte des secteurs, remplissage et contour selon la classe de confirmation (mots de
# pipeline.confirmation.CLASSES), pleines, grises ou creuses comme sur le plan de l'atlas
CLASSES_CONFIRMATION = {"confirmee": "confirmé", "recoupee": "recoupé par la statistique des hôpitaux",
                        "a_verifier": "à confirmer", "non_confirmee": "non confirmé"}
ROND_CONFIRMATION = {"confirmee": ("#0F1424", "#ffffff"), "recoupee": ("#8D93A3", "#ffffff"),
                     "a_verifier": ("#ffffff", "#0F1424"), "non_confirmee": ("#ffffff", "#0F1424")}
# trait tireté du rond « non confirmé » (cherché sans source, décision du 18 novembre 2026), creux comme « à confirmer »
TIRETE_CONFIRMATION = {"non_confirmee": ' stroke-dasharray="2.2 1.6"'}


def carte_secteurs(geoms: dict, secteurs: dict, porteurs: dict, titre: str, largeur=560, hauteur_max=520,
                   points=None, nom_points="") -> str:
    """Carte des secteurs de psychiatrie d'un département. geoms associe chaque commune à sa géométrie, secteurs chaque
    commune à la liste de ses secteurs (plusieurs pour une ville découpée entre secteurs, hachurée), porteurs chaque
    secteur au nom de son établissement porteur. Secteurs voisins de teintes différentes, frontières des secteurs
    marquées, code du secteur posé dans le secteur, légende des établissements sous la carte. points, structures posées
    par-dessus (dictionnaires lon, lat, classe de confirmation, info), pleines si confirmées, grises si recoupées par la
    statistique des hôpitaux, creuses à confirmer, creuses en tireté non confirmées, comme sur le plan de l'atlas ; nom_points les nomme dans la légende."""
    geoms = {k: g for k, g in geoms.items() if g is not None and not g.is_empty}
    if not geoms or not any(secteurs.get(k) for k in geoms):
        return ""
    poly, teinte, _voisins = teintes_secteurs(geoms, secteurs)
    codes = sorted(poly)
    xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in geoms.values()))
    x0, x1, y0, y1 = min(xs0), max(xs1), min(ys0), max(ys1)
    k = math.cos(math.radians((y0 + y1) / 2))
    lw, lh = (x1 - x0) * k or 1e-6, (y1 - y0) or 1e-6
    marge = 8
    s_ = min((largeur - 2 * marge) / lw, (hauteur_max - 2 * marge) / lh)
    h = lh * s_ + 2 * marge
    P = lambda x, y: (marge + (x - x0) * k * s_, marge + (y1 - y) * s_)  # noqa: E731
    el = ['<defs><pattern id="hachure-secteurs" width="5" height="5" patternUnits="userSpaceOnUse" '
          'patternTransform="rotate(45)"><rect width="5" height="5" fill="#ffffff"/>'
          '<line x1="0" y1="0" x2="0" y2="5" stroke="#6b7280" stroke-width="1.6"/></pattern></defs>',
          '<g fill-rule="evenodd" stroke="#ffffff" stroke-width=".35">']
    for code, g in geoms.items():
        sc = secteurs.get(code) or []
        fill = ("#E9E8EC" if not sc else "url(#hachure-secteurs)" if len(sc) > 1
                else TEINTES_SECTEURS[teinte[sc[0]]])
        d = _trace_relatif(_anneaux(g), P)
        if d:
            info = nom(code) + (", aucun secteur dans l'arrêté" if not sc else ", secteur " + " et ".join(sc)
                                if len(sc) == 1 else ", partagée entre les secteurs " + ", ".join(sc))
            el.append(f'<path d="{d}" fill="{fill}"><title>{escape(info)}</title></path>')
    el.append("</g>")
    el.append('<g fill="none" stroke="#0F1424" stroke-width="1.1" stroke-linejoin="round">')
    for s in codes:
        d = _trace_relatif(_anneaux(poly[s]), P)
        if d:
            el.append(f'<path d="{d}"/>')
    el.append("</g>")
    pts = [q for q in (points or []) if q.get("lon") is not None and x0 <= q["lon"] <= x1 and y0 <= q["lat"] <= y1]
    if pts:
        el.append('<g stroke-width="1.2">')
        for q in pts:
            x, y = P(q["lon"], q["lat"])
            f, c = ROND_CONFIRMATION.get(q.get("classe"), ROND_CONFIRMATION["a_verifier"])
            el.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{f}" stroke="{c}"'
                      f'{TIRETE_CONFIRMATION.get(q.get("classe"), "")}>'
                      f'<title>{escape(q.get("info", ""))}</title></circle>')
        el.append("</g>")
    taille = taille_role("petit", largeur)
    # codes posés du plus grand secteur au plus petit, un code qui en chevaucherait un autre n'est pas écrit (petits
    # secteurs d'une métropole), le secteur reste dans la légende et dans l'infobulle de ses communes
    poses = []
    for s in sorted(codes, key=lambda c: -poly[c].area):
        p = poly[s].representative_point()
        x, y = P(p.x, p.y)
        lw_, lh_ = len(s) * float(taille) * .62 + 4, float(taille) + 4
        boite = (x - lw_ / 2, y - lh_ / 2, x + lw_ / 2, y + lh_ / 2)
        if any(not (boite[2] < b[0] or boite[0] > b[2] or boite[3] < b[1] or boite[1] > b[3]) for b in poses):
            continue
        poses.append(boite)
        el.append(f'<text x="{x:.0f}" y="{y + 4:.0f}" text-anchor="middle" font-size="{taille}" font-weight="600" '
                  f'fill="#0F1424" paint-order="stroke" stroke="#ffffff" stroke-width="2.5">{escape(s)}</text>')
    # légende, un secteur par ligne avec son établissement porteur, sur deux colonnes
    lignes = [(s, porteurs.get(s, "")) for s in codes]
    if any(len(v) > 1 for v in secteurs.values()):
        lignes.append((None, "commune partagée entre secteurs (ville découpée par quartiers)"))
    classes = {q.get("classe") if q.get("classe") in ROND_CONFIRMATION else "a_verifier" for q in pts}
    lignes += [("•" + k, f"{nom_points}, {v}") for k, v in CLASSES_CONFIRMATION.items() if k in classes]
    col, pas = largeur / 2, 18
    for i, (s, txt) in enumerate(lignes):
        xx, yy = marge + (i % 2) * col, h + 8 + pas * (i // 2)
        if s and s.startswith("•"):
            f, c = ROND_CONFIRMATION[s[1:]]
            el.append(f'<circle cx="{xx + 7:.0f}" cy="{yy + 6:.0f}" r="3.4" fill="{f}" stroke="{c}" stroke-width="1.2"'
                      f'{TIRETE_CONFIRMATION.get(s[1:], "")}/>')
            el.append(f'<text x="{xx + 20:.0f}" y="{yy + 10:.0f}" font-size="{taille}" fill="{DISCRET}">{escape(txt)}</text>')
            continue
        fill = "url(#hachure-secteurs)" if s is None else TEINTES_SECTEURS[teinte[s]]
        el.append(f'<rect x="{xx:.0f}" y="{yy:.0f}" width="14" height="12" fill="{fill}" stroke="{LIGNE}"/>')
        lab = (f"{s}, {txt}" if s else txt)
        el.append(f'<text x="{xx + 20:.0f}" y="{yy + 10:.0f}" font-size="{taille}" fill="{DISCRET}">'
                  f'{escape(lab)}</text>')
    return _svg(largeur, h + 8 + pas * math.ceil(len(lignes) / 2) + 4, titre, el)


def _svg(largeur, hauteur, titre, el):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur} {hauteur:.0f}" role="img" '
            f'aria-label="{escape(titre)}" font-family="Work Sans, system-ui, sans-serif">'
            f"<title>{escape(titre)}</title>" + "".join(el) + "</svg>")


OUTRE_MER = ["971", "972", "973", "974", "976"]


def carte_france(geoms: dict, rapports: dict, titre: str, largeur=560, legende=True, couleurs=None,
                 legende_fn=None, suicide=False, reduction=1.0, gris=None, infos=None, sans_signal=False) -> str:
    """Carte classique des départements, Hexagone et Corse, avec l'outre-mer en médaillons sous la carte. gris, les
    départements dont l'écart peut tenir au hasard (au_hasard), laissés en gris ; None, sans cette règle. infos, le
    texte de l'infobulle de chaque département, à la place de l'indice d'une carte d'écart (carte de niveau).
    sans_signal, sans le signal de Mayotte, qui porte sur ses densités : une part n'est pas une densité."""
    metro = {k: g for k, g in geoms.items() if k not in OUTRE_MER and g is not None}
    if not metro:
        return ""
    el, marques = [], []
    sig = {} if sans_signal else signaux(geoms, suicide)
    groupes: dict = {}   # (libellé du signal, médaillon) -> géométries et projection, un contour et un symbole par groupe

    def dessine(gs, x0, y0, w, h):
        xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in gs.values()))
        bx0, bx1, by0, by1 = min(xs0), max(xs1), min(ys0), max(ys1)
        k = math.cos(math.radians((by0 + by1) / 2))
        s = min(w / ((bx1 - bx0) * k or 1e-6), h / ((by1 - by0) or 1e-6))
        for code, g in gs.items():
            c = ((couleurs.get(code) or "var(--nodata, #EEF0F4)") if couleurs is not None
                 else CLASSES[classe(rapports.get(code), code in (gris or ()))][1])
            d = _trace_relatif(_anneaux(g), lambda x, y: (x0 + (x - bx0) * k * s, y0 + (by1 - y) * s))
            r_ = rapports.get(code) if rapports else None
            info = (infos or {}).get(code) or nom(code) + (
                f", indice {nombre(r_ * 100)} (ensemble = 100)" if r_ is not None and isinstance(r_, (int, float))
                and math.isfinite(r_) else "")
            el.append(f'<path data-code="{escape(code)}" d="{d}" fill="{c}" fill-rule="evenodd" stroke="var(--contour, #FFFFFF)" '
                      f'stroke-width=".6"><title>{escape(info)}</title></path>')
            if code in sig:
                proj = (x0, y0, bx0, by1, k, s)
                groupes.setdefault((sig[code], proj), []).append(g)
    dessine(metro, 8, 8, largeur - 16, largeur - 40)
    y = largeur - 20
    w = (largeur - 16) / len(OUTRE_MER)
    for i, code in enumerate(OUTRE_MER):
        if geoms.get(code) is not None:
            dessine({code: geoms[code]}, 8 + i * w + 6, y, w - 12, 70)
            el.append(f'<text x="{8 + i * w + w / 2:.0f}" y="{y + 84}" text-anchor="middle" '
                      f'font-size="{taille_role("petit", largeur) * reduction:.1f}" '
                      f'fill="{DISCRET}">{code}</text>')
    om = any(geoms.get(c) is not None for c in OUTRE_MER)
    debut = y + 96 if om else largeur - 4   # sans médaillons d'outre-mer, la légende suit l'Hexagone
    fin = (legende_fn(el, 8, debut, largeur - 16) if legende_fn else
           _legende(el, 8, debut, largeur - 16, gris is not None) if legende else debut - 6)
    # contour ocre du groupe de territoires concernés et symbole en son centre, la couleur des territoires ne change pas
    from shapely.ops import unary_union
    for (lab, (x0, y0, bx0, by1, k, s)), gs in groupes.items():
        u = unary_union(gs)
        tr = lambda x, y: (x0 + (x - bx0) * k * s, y0 + (by1 - y) * s)  # noqa: E731
        marques.append(f'<path d="{_trace_relatif(_anneaux(u), tr)}" fill="none" stroke="{FRAGILE}" stroke-width="1.6" '
                       f'stroke-linejoin="round" pointer-events="none"/>')
        px, py, *_ = u.representative_point().coords[0]
        marques.append(symbole_fragile(*tr(px, py), lab))
    el += marques
    if legende and marques:
        fin = legende_signaux(el, 8, fin + 4, sorted({lab for lab, _ in groupes}), largeur)
    return _svg(largeur, fin + 6, titre, el)


GRAS = 1.06   # un texte en gras est un peu plus large que la chasse moyenne de Work Sans


def lignes_titre_case(nom: str, largeur: float, fs: float) -> list[str]:
    """Le titre d'une case des petites cartes, coupé entre les mots avant le bord de la case (relecture indépendante
    du 9 décembre 2026 : un nom long sortait de la figure)."""
    lignes, cur = [], ""
    for m in nom.split():
        t = f"{cur} {m}" if cur else m
        if cur and len(t) * fs * CHASSE * GRAS > largeur:
            lignes.append(cur)
            cur = m
        else:
            cur = t
    return lignes + [cur]


def petits_multiples(geoms: dict, series: list, titre: str, colonnes=2, largeur=760) -> str:
    """Même carte des départements pour plusieurs professions (audit 4.7), mêmes classes de couleur, une seule
    légende. series, liste de (nom, {code: rapport à la moyenne}) ou (nom, rapports, gris) avec les départements
    dont l'écart peut tenir au hasard (au_hasard)."""
    import re as _re
    if not series:
        return ""
    w = largeur / colonnes
    el, y, hmax = [], 0.0, 0.0
    hasard = any(len(s_) > 2 for s_ in series)
    fs = taille_role("texte", largeur)
    titres = [lignes_titre_case(s_[0], w - 12, fs) for s_ in series]
    dy = round(fs * 1.25, 1)
    for i, (nom, rap, *g_) in enumerate(series):
        col = i % colonnes
        if col == 0 and i:
            y += hmax + 34 + extra
            hmax = 0.0
        if col == 0:
            # les cartes d'une même rangée commencent à la même hauteur, sous le titre le plus long de la rangée
            extra = (max(len(t) for t in titres[i:i + colonnes]) - 1) * dy
        # la carte est réduite à w - 12 dans une figure de largeur unités, son texte est agrandi d'autant
        svg = carte_france(geoms, rap, nom, largeur=560, legende=False, reduction=largeur / (w - 12),
                           gris=g_[0] if g_ else None)
        if not svg:
            continue
        vb = _re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        lw, lh = float(vb.group(1)), float(vb.group(2))
        ech = (w - 12) / lw
        h = lh * ech
        hmax = max(hmax, h)
        x0 = col * w
        el.append(f'<text x="{x0 + 6:.0f}" y="{y + 16:.0f}" font-size="{fs}" font-weight="600" fill="{ENCRE}">'
                  + "".join(f'<tspan x="{x0 + 6:.0f}" dy="{dy if k else 0}">{escape(l)}</tspan>'
                            for k, l in enumerate(titres[i])) + "</text>")
        interieur = _re.sub(r"^<svg[^>]*>", "", svg).rsplit("</svg>", 1)[0]
        interieur = _re.sub(r"<title>.*?</title>", "", interieur, count=1)
        el.append(f'<svg x="{x0 + 6:.0f}" y="{y + 24 + extra:.0f}" width="{w - 12:.0f}" height="{h:.0f}" '
                  f'viewBox="0 0 {lw:.0f} {lh:.0f}">{interieur}</svg>')
    fin = _legende(el, 8, y + hmax + 40 + extra, largeur - 16, hasard)
    sig = signaux(geoms)
    if sig:
        fin = legende_signaux(el, 8, fin + 4, sig.values(), largeur)
    return _svg(largeur, fin + 6, titre, el)


# temps de trajet par commune (audit 4.6), du plus court au plus long, gris neutre puis corail de plus en plus foncé
CLASSES_TEMPS = [(10, "var(--d3, #ACAEB2)", "moins de 10 minutes"),
                 (20, "var(--d2, #F99356)", "de 10 à 20 minutes"),
                 (30, "var(--d1, #B4380A)", "de 20 à 30 minutes"),
                 (math.inf, "var(--d0, #6B1F02)", "30 minutes et plus")]


def _trace_relatif(anneaux, P) -> str:
    """Tracé SVG compact, coordonnées entières relatives, points répétés supprimés."""
    morceaux = []
    for r in anneaux:
        pts, prec = [], None
        for x, y, *_ in r:
            q = tuple(round(v) for v in P(x, y))
            if q != prec:
                pts.append(q)
                prec = q
        if len(pts) < 3:
            continue
        d = [f"M{pts[0][0]},{pts[0][1]}l"]
        d += [f"{b[0] - a[0]},{b[1] - a[1]}" for a, b in zip(pts, pts[1:])]
        morceaux.append(d[0] + " ".join(d[1:]) + "z")
    return "".join(morceaux)


CLASSES_DISTANCE = [(5, "var(--d3, #ACAEB2)", "moins de 5 km"),
                    (10, "var(--d2, #F99356)", "de 5 à 10 km"),
                    (20, "var(--d1, #B4380A)", "de 10 à 20 km"),
                    (math.inf, "var(--d0, #6B1F02)", "20 km et plus")]


def carte_temps(geoms: dict, minutes: dict, titre: str, largeur=560, hauteur_max=520, classes=None,
                unite="min") -> str:
    """Carte des communes d'un département selon le temps médian de leurs habitants jusqu'à l'équipement le plus
    proche, en quatre classes. Une commune sans valeur reste en gris clair. Avec classes=CLASSES_DISTANCE et
    unite="km", la même carte donne la distance à la structure la plus proche."""
    classes = classes or CLASSES_TEMPS
    geoms = {k: g for k, g in geoms.items() if g is not None and not g.is_empty}
    if not geoms or not any(minutes.get(k) is not None for k in geoms):
        return ""
    xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in geoms.values()))
    x0, x1, y0, y1 = min(xs0), max(xs1), min(ys0), max(ys1)
    k = math.cos(math.radians((y0 + y1) / 2))
    lw, lh = (x1 - x0) * k or 1e-6, (y1 - y0) or 1e-6
    marge = 8
    s = min((largeur - 2 * marge) / lw, (hauteur_max - 2 * marge) / lh)
    h = lh * s + 2 * marge
    P = lambda x, y: (marge + (x - x0) * k * s, marge + (y1 - y) * s)  # noqa: E731
    el = ['<g fill-rule="evenodd" stroke="var(--contour, #FFFFFF)" stroke-width=".3">']
    for code, g in geoms.items():
        m = minutes.get(code)
        c = ("var(--nodata, #EEF0F4)" if m is None or not math.isfinite(m) else
             next(col for borne, col, _l in classes if m < borne))
        d = _trace_relatif(_anneaux(g), P)
        if d:
            info = nom(code) + (f", {nombre(m, 1 if unite == 'km' else 0)} {unite}" if m is not None and math.isfinite(m)
                                else ", non couverte")
            el.append(f'<path d="{d}" fill="{c}"><title>{escape(info)}</title></path>')
    el.append("</g>")
    for i, (_b, c, lab) in enumerate(classes):
        xx, yy = marge + (i % 2) * (largeur / 2), h + 8 + 20 * (i // 2)
        el.append(f'<rect x="{xx:.0f}" y="{yy:.0f}" width="14" height="12" fill="{c}" stroke="{LIGNE}"/>')
        el.append(f'<text x="{xx + 20:.0f}" y="{yy + 10:.0f}" font-size="{taille_role("petit", largeur)}" '
                  f'fill="{DISCRET}">{escape(lab)}</text>')
    return _svg(largeur, h + 8 + 20 * 2 + 4, titre, el)


def grille_tuiles(geoms: dict) -> dict:
    """Place chaque département de l'Hexagone sur une grille régulière, au plus près de sa position réelle
    (affectation optimale par la méthode hongroise). Les départements d'outre-mer forment une ligne à part."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    metro = {k: g for k, g in geoms.items() if k not in OUTRE_MER and g is not None}
    codes = sorted(metro)
    pts = np.array([metro[c].representative_point().coords[0] for c in codes])
    pts[:, 0] *= math.cos(math.radians(46.5))
    colonnes, lignes = 12, 11
    x0, x1, y0, y1 = pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()
    cases = np.array([(x0 + (x1 - x0) * i / (colonnes - 1), y1 - (y1 - y0) * j / (lignes - 1))
                      for j in range(lignes) for i in range(colonnes)])
    cout = ((pts[:, None, :] - cases[None, :, :]) ** 2).sum(-1)
    r, c = linear_sum_assignment(cout)
    pos = {codes[i]: (int(j % colonnes), int(j // colonnes)) for i, j in zip(r, c)}
    for i, code in enumerate(OUTRE_MER):
        pos[code] = (i, lignes + 1)
    return pos


def carte_tuiles(pos: dict, rapports: dict, titre: str, largeur=560, legende=True, gris=None) -> str:
    """Carte en tuiles, un carré de même taille par département, quel que soit son territoire. gris, comme pour
    carte_france."""
    if not pos:
        return ""
    colonnes = max(x for x, _y in pos.values()) + 1
    lignes = max(y for _x, y in pos.values()) + 1
    cote = (largeur - 16) / colonnes
    el = []
    sig = signaux(pos)
    for code, (x, y) in pos.items():
        k_ = classe(rapports.get(code), code in (gris or ()))
        c = CLASSES[k_][1]
        px, py = 8 + x * cote, 8 + y * cote
        el.append(f'<rect data-code="{escape(code)}" x="{px:.1f}" y="{py:.1f}" width="{cote - 2:.1f}" '
                  f'height="{cote - 2:.1f}" rx="3" fill="{c}"><title>{escape(nom(code))}</title></rect>')
        sombre = k_ in (0, len(CLASSES) - 1)
        el.append(f'<text x="{px + (cote - 2) / 2:.1f}" y="{py + (cote - 2) / 2 + 4:.1f}" text-anchor="middle" '
                  f'font-size="{min(taille_role("petit", largeur), cote / 3.2):.1f}" font-weight="600" fill="{"var(--bg, #FFFFFF)" if sombre else ENCRE}">'
                  f'{escape(code)}</text>')
        if code in sig:
            el.append(symbole_fragile(px + cote - 7, py + 5, nom(code) + ", " + sig[code], 4.5))
    el.append(f'<text x="8" y="{8 + (lignes - 1) * cote - 6:.0f}" font-size="{taille_role("petit", largeur)}" '
              f'fill="{DISCRET}">Outre-mer</text>')
    fin = _legende(el, 8, 8 + lignes * cote + 6, largeur - 16, gris is not None) if legende else 8 + lignes * cote
    if legende and sig:
        fin = legende_signaux(el, 8, fin + 4, sig.values(), largeur)
    return _svg(largeur, fin + 6, titre, el)


def _info_point(code, v, fac=None) -> str:
    """Infobulle d'un territoire dans une figure de densités : sa densité dans l'unité de la profession, avec les
    arrondis des pages et l'unité écrite ; aucun professionnel en mots (audit du 6 novembre 2026, « Ain, 0,0 » pour des
    pédopsychiatres que le tableau donne pour 100 000)."""
    if v == 0:
        return f"{nom(code)}, {AF.STATUTS['aucun']}"
    if fac:
        return f"{nom(code)}, {AF.nombre(v * fac / 1e4, 'taux')} {AF.txt_unite(fac)}"
    return f"{nom(code)}, {AF.nombre(v, 'taux')}"


def halteres(lignes: list[dict], titre: str, largeur=640) -> str:
    """Écart d'un territoire à la moyenne des territoires du même niveau, une ligne par indicateur. Chaque dict porte
    libelle, valeur (territoire), reference (moyenne), et facultativement q1 et q3 (moitié centrale des territoires
    comparés) et tous (valeurs des autres territoires, dessinées en petits points, audit 4.3), fac l'unité de la
    profession (valeurs pour 10 000 habitants, écrites pour 100 000 quand fac vaut 100 000). Échelle en indice, 100
    pour la moyenne, logarithmique pour que « deux fois moins » et « deux fois plus » soient à même distance."""
    lignes = [l for l in lignes if l.get("reference") and l.get("valeur") is not None
              and math.isfinite(l["valeur"]) and l["reference"] > 0]
    if not lignes:
        return ""
    g, d, h = 200, 60, 34
    fs_t, fs_p = taille_role("texte", largeur), taille_role("petit", largeur)
    lo, hi = math.log(.25), math.log(4)
    X = lambda v: g + (min(max(math.log(max(v, 1e-6)), lo), hi) - lo) / (hi - lo) * (largeur - g - d)  # noqa: E731
    el = []
    H = 34 + h * len(lignes) + 24
    for v, lab in [(.25, "4 fois moins"), (.5, "2 fois moins"), (1, "Ensemble"), (2, "2 fois plus"), (4, "4 fois plus")]:
        el.append(f'<line x1="{X(v):.1f}" y1="26" x2="{X(v):.1f}" y2="{H - 24}" stroke="{LIGNE}" '
                  f'stroke-width="{2 if v == 1 else 1}"/>')
        el.append(f'<text x="{X(v):.1f}" y="18" text-anchor="middle" font-size="{fs_p}" fill="{DISCRET}">{lab}</text>')
    for i, l in enumerate(lignes):
        y = 34 + h * i + 10
        ind = l["valeur"] / l["reference"]
        el.append(f'<text x="{g - 10}" y="{y + 4}" text-anchor="end" font-size="{fs_t}" fill="{ENCRE}">{escape(l["libelle"])}</text>')
        if l.get("q1") and l.get("q3"):
            a, b = X(l["q1"] / l["reference"]), X(l["q3"] / l["reference"])
            el.append(f'<rect x="{a:.1f}" y="{y - 5}" width="{max(b - a, 1):.1f}" height="10" fill="{VIOLET_PALE}" rx="2"/>')
        # les autres territoires en petits points, décalés en hauteur de façon fixe pour qu'ils ne se recouvrent pas
        tous = sorted(l.get("tous") or [], key=lambda cv: cv[1])
        if tous:
            el.append(f'<g fill="{DISCRET}" fill-opacity=".45">' + "".join(
                f'<circle cx="{X(v / l["reference"]):.0f}" cy="{y + ((k * 7) % 5 - 2) * 2.4:.0f}" r="2">'
                f'<title>{escape(_info_point(c, v, l.get("fac")))}</title></circle>'
                for k, (c, v) in enumerate(tous)) + "</g>")
        c = CORAIL if ind < 1 else VIOLET[0]
        el.append(f'<line x1="{X(1):.1f}" y1="{y}" x2="{X(ind):.1f}" y2="{y}" stroke="{c}" stroke-width="3"/>')
        el.append(f'<circle cx="{X(1):.1f}" cy="{y}" r="4" fill="var(--bg, #FFFFFF)" stroke="{DISCRET}" stroke-width="1.5"/>')
        el.append(f'<circle cx="{X(ind):.1f}" cy="{y}" r="6" fill="{c}"/>')
        el.append(f'<text x="{largeur - d + 6}" y="{y + 4}" font-size="{fs_p}" fill="{ENCRE}">{nombre(ind * 100)}</text>')
    y = H - 10
    el.append(f'<circle cx="{g + 6}" cy="{y - 4}" r="5" fill="{CORAIL}"/><circle cx="{g + 18}" cy="{y - 4}" r="5" fill="{VIOLET[0]}"/>'
              f'<text x="{g + 28}" y="{y}" font-size="{fs_p}" fill="{DISCRET}">ce territoire (indice, ensemble = 100)</text>'
              f'<circle cx="{g + 228}" cy="{y - 4}" r="2.4" fill="{DISCRET}" fill-opacity=".6"/>'
              f'<text x="{g + 236}" y="{y}" font-size="{fs_p}" fill="{DISCRET}">les autres</text>'
              f'<rect x="{g + 300}" y="{y - 9}" width="14" height="9" fill="{VIOLET_PALE}"/>'
              f'<text x="{g + 320}" y="{y}" font-size="{fs_p}" fill="{DISCRET}">moitié centrale</text>')
    return _svg(largeur, H, titre, el)


def unites(part: float, titre: str, phrase: str, largeur=520) -> str:
    """Graphique en unités, 100 personnes dont la part concernée est colorée (part entre 0 et 1)."""
    if part is None or not math.isfinite(part):
        return ""
    k = int(round(part * 100))
    pas, r = 24, 8
    el = [f'<text x="0" y="16" font-size="{taille_role("titre", largeur)}" font-weight="600" fill="{ENCRE}">'
          f'{escape(phrase)}</text>']
    # la phrase se lit aussi au survol de chaque personne (tout chiffre d'une figure en infobulle, 6 novembre 2026)
    el.append(f"<g><title>{escape(phrase)}</title>")
    for i in range(100):
        x, y = 12 + (i % 20) * pas, 40 + (i // 20) * (pas + 8)
        c = VIOLET[1] if i < k else LIGNE  # indigo, l'ocre est réservé au signal « ! »
        el.append(f'<circle cx="{x}" cy="{y}" r="{r * .55:.1f}" fill="{c}"/>'
                  f'<path d="M{x - r},{y + r + 7} Q{x},{y + 2} {x + r},{y + r + 7} Z" fill="{c}"/>')
    el.append("</g>")
    return _svg(largeur, 40 + 5 * (pas + 8) + 4, titre, el)
