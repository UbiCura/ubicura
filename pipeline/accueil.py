"""Données de l'accueil A+B et des ouvertures de Territoires (maquettes validées le 7 décembre 2026,
prototypes/clarte_2026-12-06/, point 2 ter de la feuille de route).

Rien n'est recalculé ici : chaque valeur, repère, écart, position et statut est celui qu'écrivent les fiches
(affichage.Affichage), chaque classe de couleur celle des cartes du site (cartes.classe, avec la règle de couleur des
fiches : écart hors de 0,8 à 1,25 fois l'ensemble et au-delà du hasard). La liste vient du catalogue unique
(affichage.catalogue) : un indicateur ajouté y prend place de lui-même, sous son domaine.

Fichiers écrits dans site/presentation/accueil/ :
- catalogue.json, la liste des indicateurs de la carte, les territoires et les classes de couleur ;
- dep/<fichier>.json, epci/<fichier>.json et reg/<fichier>.json, un fichier par indicateur et par niveau, chargé
  seulement quand on le choisit (l'accueil reste léger) ;
- carte_dep.svg, carte_epci.svg et carte_reg.svg, les fonds des trois cartes ;
- questions.json et croiser.json, les données de « Ce que montrent les données » et du nuage de « Croiser ».

Le niveau des régions de la carte et l'accès aux fiches et aux rapports de chaque région et de chaque département
(acces_territoires) suivent la maquette validée le 15 décembre 2026 (prototypes/acces_territoires_2026-12-15/, variante
A).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import affichage as AF
from . import cartes as CA

NIVEAUX = ("dep", "epci", "reg")
# en deçà, la carte resterait presque vide : 50 départements sur 101, 200 intercommunalités sur 1 257 (maquette)
MIN_DEP = 50
MIN_EPCI = 200
# une région au moins : un indicateur sans aucune valeur par région garde la carte des départements, et la page le dit
# (maquette du 15 décembre 2026 : 35 indicateurs sur 244 ne sont pas publiés par région)
MIN_REG = 1
OUTRE_MER = ("971", "972", "973", "974", "976")


def courbe(t):
    """Apostrophe courbe des pages (« l’ensemble »), sur un texte ; le reste passe tel quel."""
    return t.replace("'", "’") if isinstance(t, str) else t


# choix de la maquette validée (accueil A+B, 7 décembre 2026), identifiants du catalogue unique, contrôlés par
# test_accueil_choix_du_catalogue : l'indicateur et le département de départ de la carte ; les tuiles des repères de
# l'édition ; les six repères d'un département (réponse de la recherche, « Ses autres repères ») ; les quatre
# départements de départ de « Comparer des territoires » (ni premiers ni derniers d'un classement ; ses professions :
# professions_comparer) ; la paire de
# départ de « Croiser deux indicateurs » ; le nom court d'une tuile dont le catalogue n'a que le nom long
CHOIX = {
    "carte": "prof:psychiatre:all", "dep": "12",
    "tuiles": ["prof:psychiatre:all", "prof:pedopsychiatre:all", "prof:psychologue:all", "prof:medecin_generaliste:all",
               "lieux_lieu_cmp_adultes", "dist_lieu_cmp_adultes", "ald_23", "sae_lits_psy"],
    "six": ["prof:psychiatre:all", "prof:pedopsychiatre:all", "prof:psychologue:all", "prof:medecin_generaliste:all",
            "prof:infirmier:all", "dist_lieu_cmp_adultes"],
    "comparer_dep": ["12", "81", "48", "15"],
    "croiser": ["prof:psychologue", "part_cadres"],
    "noms": {"dist_lieu_cmp_adultes": "Distance au CMP pour adultes le plus proche"},
}


def professions_comparer() -> list[str]:
    """Professions de la figure « Comparer » de l'accueil : celles de « En bref » des fiches, comme la page Comparer
    (portail.phares_professions). Une seule liste (relecture du 8 décembre 2026 : six à l'accueil, cinq sur Comparer)."""
    from .portail import phares_professions
    return [p + ":all" for p in phares_professions()]


def _couverts(S) -> int:
    return 0 if S is None else sum(v is not None for v in S.v)


def fichier(ident: str) -> str:
    """Nom du fichier de données d'un indicateur, celui de sa page (fiche_indicateur.slug)."""
    from .fiche_indicateur import slug
    return slug(ident)


def _nom_affiche(e: dict) -> tuple[str, str | None]:
    """Nom long et nom court affichés : une profession au pluriel (« Psychiatres, pour 10 000 habitants »)."""
    if e["id"].startswith("prof:"):
        from .lecture import pluriel
        pl = pluriel(e["nom_court"])
        court = pl[:1].upper() + pl[1:]
        return f"{court}, {e['unite']}", court
    return e["nom_long"], None


def _profession(ident: str) -> str | None:
    return ident.removeprefix("prof:").removesuffix(":all") if ident.startswith("prof:") else None


def _page(fiches: dict | None, ident: str) -> str | None:
    """Adresse de la page d'un indicateur (fiche_indicateur.construire : identifiant du fichier des thèmes → nom)."""
    from .themes import cle
    s = (fiches or {}).get(cle(ident))
    return f"indicateur/{s}.html" if s else None


def avec_page(cat: list[dict], fiches: dict | None) -> list[dict]:
    """Les indicateurs du catalogue qui ont leur page, ceux que compte la page Indicateurs (page_indicateurs.donnees)."""
    return [e for e in cat if fiches is None or _page(fiches, e["id"])]


def indicateurs_carte(site_data: dict, dernier: Path, fiches: dict | None = None) -> list[dict]:
    """Indicateurs de la carte, dans l'ordre du catalogue unique. fiches : chemin de la page de chaque indicateur
    (fiche_indicateur.construire), pour le lien « Voir l'indicateur »."""
    from . import aide
    from .atelier import DEF_PROFESSION
    from .fiche_courte import france_professions
    T = AF.Affichage(site_data, dernier)
    expl = {c["id"]: c.get("explication") or "" for c in site_data.get("contexte", [])}
    fr = france_professions(dernier, site_data)
    out = []
    for e in AF.catalogue(site_data, dernier):
        if _couverts(T.serie(e["id"], "dep")) < MIN_DEP:
            continue
        niv = (["dep"] + (["epci"] if _couverts(T.serie(e["id"], "epci")) >= MIN_EPCI else [])
               + (["reg"] if _couverts(T.serie(e["id"], "reg")) >= MIN_REG else []))
        nom, court = _nom_affiche(e)
        prof = e["id"].startswith("prof:")
        out.append({"id": e["id"], "nom": courbe(nom), "court": courbe(court), "domaine": e["domaine"],
                    "sous": e.get("sous_theme"), "themes": e.get("themes") or [], "unite": courbe(e["unite"]),
                    "def": courbe(DEF_PROFESSION if prof else expl.get(e["id"], "")), "source": courbe(e.get("source")),
                    "source_courte": e.get("source_courte"), "population": e.get("population"),
                    "annees": e.get("annees") or [], "licence": e.get("licence"), "limite": courbe(e.get("limite")),
                    "sensible": bool(e.get("sensible")), "page": _page(fiches, e["id"]),
                    "niveaux": niv, "fichier": fichier(e["id"]),
                    # la ligne des numéros d'aide suit tout indicateur de la famille du suicide (pipeline/aide.py)
                    "aide": e["id"] in aide.FAMILLE,
                    # et la ligne des violences, les victimes enregistrées et les lieux d'aide (18 décembre 2026)
                    "aide_v": aide.de_la_famille_victimes(e["id"]),
                    # couleur d'écart (offre) plutôt que gris d'encre : la règle de valeurs() (cl présent)
                    "ecart": bool((S := T.serie(e["id"], "dep")).kind in ("prof", "lieux") and S.ref),
                    # le chiffre de la France d'une profession, celui des fiches (chaque personne une fois)
                    "fr_txt": AF.nombre(fr[p]["dens"]) if (p := _profession(e["id"])) in fr else None})
    return out


def valeurs(T: AF.Affichage, cid: str, niveau: str) -> dict:
    """Ce que la carte écrit pour chaque territoire du niveau, dans l'ordre de site_data["niveaux"][niveau]["units"] :
    valeur (v, vt), position (pos), écart (e), statut (st), note d'un zéro (note), classe de couleur (cl, seulement
    pour l'offre, professions et structures), repère (ref, ref_txt, ref_lib)."""
    S = T.serie(cid, niveau)
    codes = [u["c"] for u in T.niv[niveau]["units"]]
    cells = [T.cellule(cid, niveau, c) for c in codes]
    o = {"v": [None if x is None else float(f"{x:.6g}") for x in S.v],
         "vt": [courbe(c["v_txt"]) if c else "" for c in cells],
         "pos": [courbe(c["pos_txt"]) if c else "" for c in cells],
         "e": [courbe(c["e_mots"]) if c else "" for c in cells],
         "st": [courbe(c["statut_txt"]) if c else "" for c in cells],
         "note": [courbe(c["note"]) if c else "" for c in cells],
         "ref": None if S.ref is None else float(f"{S.ref:.6g}"), "ref_txt": AF.nombre(S.ref, S.genre),
         "ref_lib": courbe(S.ref_lib()), "ref_type": S.ref_type, "cl": None, "type": "contexte",
         # la phrase du « mais » des fiches, quand l'écart (ou la valeur) et la position vont en sens contraire ; jamais
         # sous un statut, ni pour un repère qui est la médiane des territoires (constats._sens)
         # (le sens, « haut », « bas », « pres » ou « loin » ; la phrase est écrite une fois, dans catalogue.json)
         "ct": [AF.contraire(c["e"], bool(c["e_mots"]), c["v_txt"], c["ref_txt"], c["pos_txt"]) or ""
                if c and not c["statut_txt"] and S.ref_type != "mediane_territoires" else "" for c in cells]}
    if niveau == "reg":
        # un zéro jamais seul : la carte des régions écrit « aucun inscrit » ou « aucune structure » comme la fiche
        # (fiche_territoire, valeur des cartes au survol), là où ni statut ni note ne le disent (Mayotte, maquette du
        # 15 décembre 2026)
        o["z"] = [(AF.STATUTS["aucun"] if c["kind"] == "prof" else AF.AUCUNE_STRUCTURE)
                  if c and c["va"] == 0 and not c["statut_txt"] and c["kind"] in ("prof", "lieux") else ""
                  for c in cells]
    if S.kind in ("prof", "lieux") and S.ref:
        # classe de la carte du site, grise quand la règle des fiches ne colore pas (marge, hasard, petit effectif)
        o["cl"] = [None if (v is None or (c or {}).get("statut") in ("non_publie", "non_recense", "non_diffuse"))
                   else CA.classe(v / S.ref, gris=(c or {}).get("couleur") not in ("haut", "bas"))
                   for v, c in zip(S.v, cells)]
        o["type"] = "ecart"
    return o


def classes_couleur() -> list[list[str]]:
    """Couleur et libellé de chaque classe, dans l'ordre de cartes.CLASSES (l'indice est la classe cl)."""
    return [[c, courbe(lab)] for (_b, c, _l), lab in zip(CA.CLASSES, CA.libelles_classes(hasard=True))]


def sans_legende(svg: str) -> str | None:
    """Carte des départements du rapport, arrêtée au-dessus de sa légende (premier carré de classe, x = 8), comme la
    carte de l'accueil précédent (portail.carte_accueil)."""
    import re
    ys = [int(y) for y in re.findall(r'<rect x="8" y="(\d+)" width="14" height="12"', svg)]
    if not ys:
        return None
    return re.sub(r'viewBox="0 0 (\d+) (\d+)"', lambda m: f'viewBox="0 0 {m.group(1)} {min(ys) - 4}"', svg, count=1)


def carte_epci(site_data: dict, fond: Path) -> str:
    """Fond des intercommunalités, celui de l'atlas (donnees/intermediaire/fond_atlas.topojson.json), dessiné comme la
    carte des départements du site : Hexagone et Corse, outre-mer en médaillons, frontières des départements."""
    from shapely.geometry import MultiPolygon, Polygon
    units = site_data["niveaux"]["epci"]["units"]
    dep_de = {u["c"]: u["p"] for u in units}
    t = json.loads(fond.read_text(encoding="utf-8"))
    (kx, ky), (tx, ty) = t["transform"]["scale"], t["transform"]["translate"]
    anneaux = []
    for a in t["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x += dx
            y += dy
            pts.append((tx + x * kx, ty + y * ky))
        anneaux.append(pts)

    def geom(g):
        polys = []
        for p in g["arcs"]:
            rs = [anneaux[r[0]] for r in p]
            if len(rs[0]) >= 4:
                polys.append(Polygon(rs[0], [r for r in rs[1:] if len(r) >= 4]))
        return MultiPolygon(polys) if polys else None

    epci = {g["properties"]["epci"]: geom(g) for g in t["objects"]["epci"]["geometries"]}
    dep = {g["properties"]["dep"]: geom(g) for g in t["objects"]["dep"]["geometries"]}
    epci = {k: g for k, g in epci.items() if g is not None and k in dep_de}
    S2 = 2   # coordonnées doublées : les petites intercommunalités gardent leur forme
    L = 560 * S2
    el, frontieres, txt = [], [], []

    def dessine(gs, x0, y0, w, h, deps=None):
        xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in gs.values()))
        bx0, bx1, by0, by1 = min(xs0), max(xs1), min(ys0), max(ys1)
        k = math.cos(math.radians((by0 + by1) / 2))
        s = min(w / ((bx1 - bx0) * k or 1e-6), h / ((by1 - by0) or 1e-6))
        P = lambda x, y: (x0 + (x - bx0) * k * s, y0 + (by1 - y) * s)  # noqa: E731
        for code, g in gs.items():
            d = CA._trace_relatif(CA._anneaux(g), P)
            if d:
                el.append(f'<path data-code="{code}" d="{d}" fill-rule="evenodd" stroke="var(--contour, #FFFFFF)" '
                          f'stroke-width=".7"/>')
        for _code, g in (deps or {}).items():
            d = CA._trace_relatif(CA._anneaux(g), P)
            if d:
                frontieres.append(f'<path d="{d}" fill="none" stroke="var(--bg, #FFFFFF)" stroke-width="2" '
                                  f'stroke-linejoin="round" pointer-events="none"/>')

    dessine({k: g for k, g in epci.items() if dep_de[k] not in OUTRE_MER}, 8 * S2, 8 * S2, L - 16 * S2, L - 40 * S2,
            {k: g for k, g in dep.items() if k not in OUTRE_MER and g is not None})
    y = L - 20 * S2
    w = (L - 16 * S2) / len(OUTRE_MER)
    for i, d_ in enumerate(OUTRE_MER):
        gs = {k: g for k, g in epci.items() if dep_de[k] == d_}
        if gs:
            dessine(gs, 8 * S2 + i * w + 6 * S2, y, w - 12 * S2, 70 * S2)
            txt.append(f'<text x="{8 * S2 + i * w + w / 2:.0f}" y="{y + 84 * S2}" text-anchor="middle" '
                       f'font-size="{8.3 * S2}" fill="var(--muted, #5B6275)">{d_}</text>')
    H = y + 90 * S2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L} {H:.0f}" role="img" '
            f'font-family="Work Sans, system-ui, sans-serif">' + "".join(el) + "".join(frontieres) + "".join(txt)
            + "</svg>")


def _region_de(site_data: dict) -> dict[str, str | None]:
    """Code de la région de chaque département : le parent d'un département est le nom de sa région, ramené au code
    (le code passe tel quel)."""
    regs = site_data["niveaux"]["reg"]["units"]
    code = {u["nm"]: u["c"] for u in regs}
    code.update({u["c"]: u["c"] for u in regs})
    return {u["c"]: code.get(u.get("p")) for u in site_data["niveaux"]["dep"]["units"]}


def carte_reg(site_data: dict, fond: Path) -> str:
    """Fond des régions de la carte de l'accueil (maquette du 15 décembre 2026) : la réunion des départements du fond de
    l'atlas, dessinée comme le fond des intercommunalités (carte_epci), Hexagone et Corse, outre-mer en médaillons
    nommés par le code de leur département."""
    from shapely.geometry import MultiPolygon, Polygon
    from shapely.ops import unary_union
    reg_de = _region_de(site_data)
    inconnus = sorted(d for d, r in reg_de.items() if r is None)
    if inconnus:
        raise ValueError(f"départements sans région reconnue : {inconnus}")
    t = json.loads(fond.read_text(encoding="utf-8"))
    (kx, ky), (tx, ty) = t["transform"]["scale"], t["transform"]["translate"]
    anneaux = []
    for a in t["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in a:
            x += dx
            y += dy
            pts.append((tx + x * kx, ty + y * ky))
        anneaux.append(pts)

    def geom(g):
        polys = []
        for p in g["arcs"]:
            rs = [anneaux[r[0]] for r in p]
            if len(rs[0]) >= 4:
                polys.append(Polygon(rs[0], [r for r in rs[1:] if len(r) >= 4]))
        return MultiPolygon(polys) if polys else None

    dep = {g["properties"]["dep"]: geom(g) for g in t["objects"]["dep"]["geometries"]}
    parts: dict[str, list] = {}
    for d, g in dep.items():
        if g is not None and d in reg_de:
            parts.setdefault(reg_de[d], []).append(g.buffer(0))
    regs = {r: unary_union(gs) for r, gs in parts.items()}
    # la région d'outre-mer de chaque département d'outre-mer, dans l'ordre des médaillons de la carte des départements
    om = [(reg_de[d], d) for d in OUTRE_MER if reg_de.get(d) in regs]
    L = 560
    el, txt = [], []

    def dessine(gs, x0, y0, w, h):
        xs0, ys0, xs1, ys1 = zip(*(g.bounds for g in gs.values()))
        bx0, bx1, by0, by1 = min(xs0), max(xs1), min(ys0), max(ys1)
        k = math.cos(math.radians((by0 + by1) / 2))
        s = min(w / ((bx1 - bx0) * k or 1e-6), h / ((by1 - by0) or 1e-6))
        P = lambda x, y: (x0 + (x - bx0) * k * s, y0 + (by1 - y) * s)  # noqa: E731
        for code, g in gs.items():
            d = CA._trace_relatif(CA._anneaux(g), P)
            if d:
                el.append(f'<path data-code="{code}" d="{d}" fill-rule="evenodd" stroke="var(--contour, #FFFFFF)" '
                          f'stroke-width="1.2" stroke-linejoin="round"/>')

    dessine({k: g for k, g in regs.items() if k not in {r for r, _ in om}}, 8, 8, L - 16, L - 40)
    y = L - 20
    w = (L - 16) / len(OUTRE_MER)
    for i, (r, d_) in enumerate(om):
        dessine({r: regs[r]}, 8 + i * w + 6, y, w - 12, 70)
        txt.append(f'<text x="{8 + i * w + w / 2:.0f}" y="{y + 84}" text-anchor="middle" font-size="8.3" '
                   f'fill="var(--muted, #5B6275)">{d_}</text>')
    H = y + 90
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L} {H:.0f}" role="img" '
            f'font-family="Work Sans, system-ui, sans-serif">' + "".join(el) + "".join(txt) + "</svg>")


def acces_territoires(site_data: dict, dernier: Path) -> dict:
    """Accès aux fiches et aux rapports de chaque région et de chaque département (maquette validée le 15 décembre
    2026, prototypes/acces_territoires_2026-12-15/) : la ligne « Fiches et rapports par territoire » de l'accueil, la
    recherche (panneau « Chercher » et champ de l'accueil), la barre d'outils des fiches et la carte des régions.

    docs : pour chaque territoire, [fiche, dossier complet, rapport santé mentale, rapport santé], adresses depuis la
    racine du site ; les rapports à leur adresse stable (site._territoires), lus dans l'index des rapports de la
    version, None quand le rapport n'existe pas. Une région d'un seul département (l'outre-mer) a pour rapports ceux de
    son département, comme sur la page Territoires.
    regions : chaque région, rangée par nom, avec ses départements ([code, nom], dans l'ordre des codes) ; seul, vrai
    pour une région d'un seul département."""
    from .fiche_courte import adresse_complet
    from .util import norm
    niv = site_data["niveaux"]
    reg_de = _region_de(site_data)
    deps: dict[str, list] = {}
    for u in niv["dep"]["units"]:
        deps.setdefault(reg_de.get(u["c"]), []).append([u["c"], courbe(u["nm"])])
    f = dernier / "territoires" / "index.json"
    index = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    fichiers = {(t["niveau"], t["code"]): t.get("fichiers") or {} for t in index}

    def rapports(lv, c):
        if lv == "reg" and not fichiers.get((lv, c)) and len(deps.get(c, [])) == 1:
            lv, c = "dep", deps[c][0][0]
        fi = fichiers.get((lv, c)) or {}
        return [f"territoires/{lv}-{c}-{k}.html" if k in fi else None for k in ("sante-mentale", "sante")]

    docs = {lv: {u["c"]: [f"territoire/{lv}/{u['c']}.html", f"territoire/{lv}/{adresse_complet(u['c'])}",
                          *rapports(lv, u["c"])] for u in niv[lv]["units"]} for lv in ("reg", "dep")}
    regions = sorted(({"c": u["c"], "nm": courbe(u["nm"]), "deps": deps.get(u["c"], []),
                       "seul": len(deps.get(u["c"], [])) == 1} for u in niv["reg"]["units"]),
                     key=lambda r: norm(r["nm"]))
    return {"docs": docs, "regions": regions}


def _json(f: Path, o) -> Path:
    f.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return f


def ecrire_carte(site_data: dict, dernier: Path, site: Path, fiches: dict | None = None,
                 fond: Path | None = None) -> list[Path]:
    """Écrit les données et les fonds des cartes de l'accueil et de Territoires (voir l'en-tête du module)."""
    from . import config
    dossier = site / "presentation" / "accueil"
    for lv in NIVEAUX:
        (dossier / lv).mkdir(parents=True, exist_ok=True)
        for f in (dossier / lv).glob("*.json"):
            f.unlink()
    T = AF.Affichage(site_data, dernier)
    L = indicateurs_carte(site_data, dernier, fiches)
    ecrits = []
    # un fichier par indicateur et par niveau : la carte des départements ne charge pas les 1 257 intercommunalités
    for i in L:
        for lv in i["niveaux"]:
            ecrits.append(_json(dossier / lv / f"{i['fichier']}.json", valeurs(T, i["id"], lv)))
    niv = {lv: {"codes": [u["c"] for u in site_data["niveaux"][lv]["units"]],
                "noms": [courbe(u["nm"]) for u in site_data["niveaux"][lv]["units"]],
                "parent": [u.get("p") for u in site_data["niveaux"][lv]["units"]]} for lv in NIVEAUX}
    from . import domaines as D
    ecrits.append(_json(dossier / "catalogue.json", {
        "indicateurs": L, "niveaux": niv, "classes": classes_couleur(), "choix": dict(CHOIX, comparer=professions_comparer()),
        "domaines": {d["id"]: d["nom"] for d in D.DOMAINES},
        # signal de Mayotte, toujours posé sur la carte des départements et dans sa légende (cartes.signaux)
        "signal_mayotte": courbe(CA.SIGNAL_MAYOTTE),
        # la phrase du « mais » de chaque sens, à chaque niveau (affichage.cle_contraire)
        "contraire": {lv: {s: courbe(AF.cle_contraire(s, lv)) for s in AF.CLE_CONTRAIRE} for lv in NIVEAUX},
        # la fiche, le dossier complet et les deux rapports de chaque région et de chaque département (15 décembre 2026)
        "acces": acces_territoires(site_data, dernier),
        "total": len(avec_page(AF.catalogue(site_data, dernier), fiches))}))
    svg = dernier / "graphiques" / "carte_dep_sm.svg"
    if svg.exists():
        d = sans_legende(svg.read_text(encoding="utf-8"))
        if d:
            (dossier / "carte_dep.svg").write_text(d, encoding="utf-8")
            ecrits.append(dossier / "carte_dep.svg")
    fond = fond or (config.DONNEES / "intermediaire" / "fond_atlas.topojson.json")
    if fond.exists():
        (dossier / "carte_epci.svg").write_text(carte_epci(site_data, fond), encoding="utf-8")
        ecrits.append(dossier / "carte_epci.svg")
        # fond des régions, réunion des départements du même fond (maquette du 15 décembre 2026)
        (dossier / "carte_reg.svg").write_text(carte_reg(site_data, fond), encoding="utf-8")
        ecrits.append(dossier / "carte_reg.svg")
    return ecrits


def poids_mo(site: Path) -> float:
    """Poids des données de l'accueil, en mégaoctets (écrit au journal de la construction)."""
    d = site / "presentation" / "accueil"
    return sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1e6 if d.exists() else 0.0


# ---------------------------------------------------------------------------------------------------------------------
# « Ce que montrent les données » : six questions, chacune avec les données de la figure d'Explorer qu'elle reprend
# ---------------------------------------------------------------------------------------------------------------------
# professions de l'escalier et de « Croiser deux indicateurs » de l'accueil (la maquette validée), santé mentale d'abord
PROFS_ESCALIER = ("psychiatre", "psychologue", "pedopsychiatre", "medecin_generaliste", "infirmier", "orthophoniste",
                  "psychotherapeute", "q_addictologie")
PROFS_CROISER = ("psychiatre", "psychologue", "pedopsychiatre", "medecin_generaliste", "infirmier", "orthophoniste")
TYPES_DISTANCE = ("lieu_cmp_adultes", "lieu_cmp_enfants", "lieu_cattp", "lieu_hdj_psy_adultes", "lieu_hdj_psy_enfants",
                  "lieu_hc_psy_adultes", "lieu_cmpp", "lieu_camsp", "lieu_csapa", "lieu_urgences")
PAIRE_DEFAUT = ("psychologue", "psychiatre")   # « une profession sans l'autre », comme Explorer


def ordre_js(d: dict) -> list:
    """Ordre de Object.keys en JavaScript : les clés entières canoniques d'abord, par valeur croissante, puis les autres
    dans l'ordre d'insertion. Explorer trie ensuite par valeur avec un tri stable : cet ordre départage les ex aequo."""
    import re
    ent = [k for k in d if re.fullmatch(r"0|[1-9]\d*", k) and int(k) < 2**32 - 1]
    return sorted(ent, key=int) + [k for k in d if k not in set(ent)]


def _correlations(dernier: Path):
    import pandas as pd
    f = dernier / "correlations_contexte.csv"
    if not f.exists():
        return None
    return pd.read_csv(f, sep=";", decimal=",", encoding="utf-8-sig")


def _paires(dernier: Path, codes_epci: list[str]) -> dict | None:
    """Une profession sans l'autre (explorer.js, paires) : effectifs par intercommunalité dans l'ordre de la carte, et
    les dixièmes de la paire par défaut, refaits comme Explorer (pour la vignette et le contrôle)."""
    from . import explorer as EX
    D = EX.donnees_paires(dernier)
    if not D or set(D["epci"]) != set(codes_epci):
        return None
    I = {p: i + 2 for i, p in enumerate(D["ordre"])}
    A, B = PAIRE_DEFAUT

    def classe(c):
        r = D["epci"][c]
        ha, hb = r[I[A]] > 0, r[I[B]] > 0
        return "deux" if ha and hb else "a" if ha else "b" if hb else "aucun"
    vals = D["vars"]["revenu_median"]["valeurs"]
    tri = sorted([c for c in ordre_js(D["epci"]) if vals.get(c) is not None], key=lambda c: vals[c])
    dec = []
    for i in range(10):
        g = [c for j, c in enumerate(tri) if math.floor(j * 10 / len(tri)) == i]
        t = {k: 0 for k in ("deux", "a", "b", "aucun")}
        p = 0
        for c in g:
            t[classe(c)] += D["epci"][c][1]
            p += D["epci"][c][1]
        dec.append({"n": len(g), "p": p, "parts": {k: round(v / p, 6) for k, v in t.items()}})
    PP = [p for p in D["ordre"] if D["profs"][p]["famille"] == "Santé mentale"] + ["medecin_generaliste"]
    return {"profs": {p: courbe(D["profs"][p]["lib"]) for p in PP}, "ordre": PP, "defaut": list(PAIRE_DEFAUT),
            "epci": [[D["epci"][c][1]] + [D["epci"][c][I[p]] for p in PP] for c in codes_epci],
            "rv": [vals.get(c) for c in codes_epci], "ordre_js": [codes_epci.index(c) for c in ordre_js(D["epci"])],
            "sens": D["vars"]["revenu_median"]["sens"], "article": D["vars"]["revenu_median"]["article"], "dec": dec}


def _trajectoires(dernier: Path) -> dict | None:
    """Évolution depuis 2016 (explorer.js, trajectoires) : cinq groupes de départements selon le niveau de vie médian."""
    from . import explorer as EX
    T = EX.donnees_trajectoires(dernier)
    if not T:
        return None
    annees = sorted({int(a) for p in T["profs"].values() for d in p["deps"].values() for a in d})
    v = T["vars"]["revenu_median"]
    vv = v["valeurs"]
    cs = sorted([c for c in ordre_js(vv) if vv[c] is not None], key=lambda c: vv[c])
    grp = {c: math.floor(i * 5 / len(cs)) for i, c in enumerate(cs)}
    out = {"annees": annees, "bas": v["bas"], "haut": v["haut"], "article": v["article"], "profs": {}}
    for p in ("psychiatre", "psychologue"):
        pr = T["profs"][p]
        series = []
        for i in range(5):
            pts = []
            for a in annees:
                e = pop = 0
                for c, d in pr["deps"].items():
                    if grp.get(c) == i and d.get(str(a)):
                        e += d[str(a)][0]
                        pop += d[str(a)][1]
                pts.append(e / pop * pr["fac"] if pop else None)
            series.append(pts)
        out["profs"][p] = {"libelle": courbe(pr["libelle"]), "source": pr["source"], "fac": pr["fac"], "series": series}
    return out


def _typologie(site_data: dict) -> dict | None:
    """Profils de territoires de la santé mentale (explorer_typologie.js) : groupes, noms, indices."""
    from . import explorer as EX
    DI = (EX.donnees_inegalites(site_data) or {}).get("typo")
    if not DI:
        return None
    fam = "sm"
    profils = [r for r in DI["profils"] if not r.get("famille") or r["famille"] == fam]
    lib = {p: v[0] for p, v in DI["libelles"].items()}
    classes = sorted({r["classe"] for r in profils})
    profs_f = list(dict.fromkeys(r["prof"] for r in profils if r.get("dans_typologie") is not False))
    get = {(r["classe"], r["prof"]): r for r in profils}
    return {"classe": DI["classe"][fam],
            "classes": [{"c": c, "nom": courbe(DI["noms"].get(f"{fam}|{c}", f"Groupe {c}")),
                         "territoires": get[(c, profs_f[0])]["territoires"],
                         "population": get[(c, profs_f[0])]["population"]} for c in classes],
            "profs": [[courbe(lib.get(p, p)), [get.get((c, p), {}).get("indice_vs_national") for c in classes]]
                      for p in profs_f],
            "acp": {k: v for k, v in (DI.get("acp", {}).get(fam) or {}).items()
                    if k in ("silhouette", "classes", "inertie_classes")}}


def _nom_prof(T: AF.Affichage, p: str) -> tuple[str, str]:
    from .lecture import pluriel
    pl = pluriel(T.profs[p].get("libelle") or p)
    court = pl[:1].upper() + pl[1:]
    return f"{court}, {AF.txt_unite(T.serie('prof:' + p, 'epci').fac)}", court


def questions(site_data: dict, dernier: Path) -> dict:
    """Données des six questions de l'accueil et de leurs vignettes (voir test_accueil_questions_comme_explorer)."""
    from . import lecture, rapport, regle_lien
    T = AF.Affichage(site_data, dernier)
    codes = [u["c"] for u in site_data["niveaux"]["epci"]["units"]]
    cc = _correlations(dernier)
    rev = site_data.get("revenu") or {}
    esc = (rev.get("escalier") or {}).get("epci") or {}
    conc = {c["prof"]: c for c in rev.get("concentration", []) if c.get("niv") == "epci"}
    escalier, phrases = {}, {}
    for p in PROFS_ESCALIER:
        S = T.serie("prof:" + p, "epci")
        if S is None or p not in esc:
            continue
        nom, court = _nom_prof(T, p)
        co = conc.get(p)
        escalier["prof:" + p] = {"nom": courbe(nom), "court": court, "unite": AF.txt_unite(S.fac),
                                 "conc": [co["c"], co["lo"], co["hi"]] if co else None,
                                 "v": [round(x * S.fac / 1e4, 3) for x in esc[p]], "ref": S.ref,
                                 "ref_txt": AF.nombre(S.ref, "taux")}
        if co:
            r = None
            if cc is not None:
                r = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["prof"] == p) & (cc["variable"] == "revenu_median")]
                r = r.iloc[0] if len(r) else None
            fac = S.fac
            # signe moins du rapport (rapport.signe_moins), appliqué comme au texte des rapports
            phrases["prof:" + p] = courbe(rapport.signe_moins(rapport.phrase_revenu(
                lecture.pluriel(T.profs[p].get("libelle") or p), co["c"], co["lo"], co["hi"],
                None if r is None else r["rho_spearman"], None if r is None else r["q_bh"],
                {i + 1: x for i, x in enumerate(esc[p])}, lambda v, f=fac: AF.nombre(v * f / 1e4, "taux"),
                AF.txt_unite(fac))))
    gini = [{"id": "prof:" + g["prof"], "court": _nom_prof(T, g["prof"])[1], "gini": g["gini"], "zero": g["zero"],
             "phrase": lecture.phrase_gini(g["gini"])}
            for g in site_data.get("inegalites", [])
            if g["niv"] == "epci" and g["mode"] == "all" and g["prof"] in PROFS_ESCALIER]
    types = {t["id"]: t for t in (site_data.get("lieux") or {}).get("types", [])}
    fr = (site_data.get("lieux") or {}).get("fr") or {}
    dist = [{"id": t, "lib": courbe(types[t]["lib"]), "med": fr[t][0], "p20": fr[t][1], "p30": fr[t][2]}
            for t in TYPES_DISTANCE if fr.get(t) and t in types and types[t]["complet"] and not types[t]["nr"]]
    Q = {"bornes": (rev.get("bornes") or {}).get("epci"), "escalier": escalier, "phrase_revenu": phrases,
         "gini": gini, "dist": dist, "paires": _paires(dernier, codes), "traj": _trajectoires(dernier),
         "typo": _typologie(site_data), "seuil": regle_lien.phrase_seuil(),
         # la phrase des rapports sur l'intercommunalité qui remplit presque seule une tranche de l'escalier
         "grande": courbe(rapport.phrase_grande_epci(
             {u["c"]: float(u["pop"]) for u in site_data["niveaux"]["epci"]["units"] if u.get("pop")},
             {u["c"]: u["nm"] for u in site_data["niveaux"]["epci"]["units"]}))}
    Q["vignettes"] = vignettes(Q)
    return Q


def vignettes(Q: dict) -> list[dict]:
    """La petite forme de chaque onglet, tirée des valeurs de la figure qu'il ouvre (figure par défaut)."""
    V = []
    if "prof:psychiatre" in Q["escalier"]:
        V.append({"q": 1, "forme": "barres", "v": Q["escalier"]["prof:psychiatre"]["v"]})
    if Q.get("paires"):
        V.append({"q": 2, "forme": "barres", "v": [round(1 - x["parts"]["deux"], 6) for x in Q["paires"]["dec"]]})
    if Q.get("traj"):
        V.append({"q": 3, "forme": "lignes", "v": Q["traj"]["profs"]["psychiatre"]["series"]})
    if Q["gini"]:
        V.append({"q": 4, "forme": "points", "v": sorted((g["gini"] for g in Q["gini"]), reverse=True)})
    if Q["dist"]:
        V.append({"q": 5, "forme": "barres_h", "v": sorted(x["med"] for x in Q["dist"])})
    if Q.get("typo"):
        V.append({"q": 6, "forme": "parts", "v": sorted((x["population"] for x in Q["typo"]["classes"]), reverse=True)})
    return V


def croiser(site_data: dict, dernier: Path) -> dict:
    """« Croiser deux indicateurs » de l'accueil : la mesure publiée entre intercommunalités (rho de Spearman, q de
    Benjamini-Hochberg, verdict de la règle unique du lien), pour les professions de PROFS_CROISER et les indicateurs
    du profil que correlations_contexte.csv croise avec elles. Un indicateur sensible garde sa marque : il reste au
    choix du lecteur, jamais proposé d'office."""
    from . import regle_lien, themes as TH
    T = AF.Affichage(site_data, dernier)
    cc = _correlations(dernier)
    cr = {"noms": [courbe(u["nm"]) for u in site_data["niveaux"]["epci"]["units"]],
          "dep": [u["p"] for u in site_data["niveaux"]["epci"]["units"]], "y": {}, "x": {}, "liens": {}}
    if cc is None:
        return cr
    cc = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & cc["prof"].isin(PROFS_CROISER)]
    ctx = [c["id"] for c in site_data.get("contexte", [])]
    noms = {e["id"]: e["nom_long"] for e in AF.catalogue(site_data, dernier)}
    X = [x for x in ctx if x in set(cc["variable"]) and x in noms and T.serie(x, "epci") is not None]
    for p in PROFS_CROISER:
        S = T.serie("prof:" + p, "epci")
        if S is not None:
            cr["y"]["prof:" + p] = {"nom": courbe(_nom_prof(T, p)[0]),
                                    "v": [None if v is None else float(f"{v:.4g}") for v in S.v]}
    for x in X:
        S = T.serie(x, "epci")
        cr["x"][x] = {"nom": courbe(noms[x]), "sensible": TH.sensible(x),
                      "v": [None if v is None else float(f"{v:.4g}") for v in S.v]}
    for r in cc.itertuples():
        if r.variable in cr["x"] and "prof:" + r.prof in cr["y"]:
            cr["liens"][f"prof:{r.prof}|{r.variable}"] = [r.rho_spearman, r.q_bh, int(r.n),
                                                         regle_lien.verdict(r.rho_spearman, r.q_bh), r.force]
    return cr


def ecrire_questions(site_data: dict, dernier: Path, site: Path) -> list[Path]:
    """Écrit questions.json (les six questions) et croiser.json (le nuage, chargé quand on l'atteint)."""
    dossier = site / "presentation" / "accueil"
    dossier.mkdir(parents=True, exist_ok=True)
    return [_json(dossier / "questions.json", questions(site_data, dernier)),
            _json(dossier / "croiser.json", croiser(site_data, dernier))]
