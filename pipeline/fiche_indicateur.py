"""Fiche de chaque indicateur (présentation du 30 octobre 2026, maquette e-indicateur validée).

Une page par indicateur du catalogue (profil des territoires, et chaque profession avec ses trois modes d'exercice) :
la réponse en une phrase, la répartition des territoires autour du repère de leur niveau, la définition, la source, la
licence, les niveaux, l'année, les limites, et pour une profession les différents totaux des fichiers et celui qu'il faut
citer. Valeurs relues dans les données de l'atelier (pipeline/atelier.py), elles-mêmes relues dans site_data.json, et
dans les fichiers publiés de la version. Aucun calcul statistique nouveau, seulement des quartiles et des sommes.
Repère, médiane et répartition viennent de la règle d'affichage unique (pipeline/affichage.py), les mêmes que la fiche
d'un territoire, le comparateur et Croiser, sur tous les territoires du niveau qui ont une valeur (Mayotte comprise,
sauf quand elle n'en a pas : population concernée, Assurance Maladie).
"""
import csv
import html as _html
import json
import re
from functools import lru_cache
from pathlib import Path

from . import config
from . import affichage as AF
from .affichage import FINE, nombre
from .lecture import pluriel
from .affichage import par_habitants
from .typographie import insecables  # espaces insécables du français, comme les autres pages (10 novembre 2026)

NOMS = {"reg": ("région", "régions"), "dep": ("département", "départements"), "epci": ("intercommunalité", "intercommunalités")}
ORDRE = ("epci", "dep", "reg")
# au-delà, les territoires hors du repère se disent par leur nombre, plus par leurs noms
HORS_REPERE_NOMMES = 6
# limite de Mayotte sous un taux de Santé publique France (config.DEPARTEMENTS_EXCLUS_CROISEMENTS)
MAYOTTE_TAUX_SPF = "Mayotte est écartée des croisements entre départements."
MAYOTTE_CROISEMENTS = "Mayotte est écartée des croisements entre départements et entre intercommunalités."


def phrase_repere_champ(T, ident: str, lv: str, hors_mayotte: str | None = None, public: bool = False) -> str:
    """Phrase du repère qui dit quels territoires du niveau il compte : ceux que Affichage.hors_repere laisse hors du
    repère, pas seulement Mayotte (audit du 16 décembre 2026 : « Mayotte comprise » pour le taux de pauvreté, sans valeur
    en Guadeloupe, en Martinique et en Guyane). Mayotte seule garde sa raison (hors_mayotte) ; une longue liste se dit
    par son nombre. La distance d'un public garde Mayotte hors champ, faute de recensement."""
    noms = T.hors_repere(ident, lv)
    if public and hors_mayotte and not noms:
        noms = ["Mayotte"]
    if len(noms) > HORS_REPERE_NOMMES:
        # les communes sans intercommunalité (codes « C… ») ne sont pas des intercommunalités (relecture du
        # 19 décembre 2026 : « sauf 1 028 intercommunalités » pour 1 024 et 4 communes)
        S = T.serie(ident, lv)
        nc = 0
        if lv == "epci" and S is not None:
            dedans = set(noms)
            nc = sum(1 for u in T.niv[lv]["units"] if u["c"].startswith("C") and u["nm"] in dedans)
        com = (f" et {nombre(nc, 'entier')} commune{'s' if nc > 1 else ''} sans intercommunalité" if nc else "")
        return (f"Tous les territoires du niveau sont comptés, sauf {nombre(len(noms) - nc, 'entier')} "
                f"{AF.NIV_PLURIEL[lv]}{com} sans valeur publiée pour cet indicateur.")
    return AF.phrase_hors_repere(noms, (hors_mayotte or "") if noms == ["Mayotte"] else
                                 "sans valeur publiée pour cet indicateur" if noms else "")


def titre_indicateur(lab: str, u: str | None) -> str:
    """Nom de l'indicateur suivi de son unité, sauf si le nom la porte déjà (« pour 100 000 habitants », « % », « km »)."""
    if not u:
        return lab
    n = lambda s: re.sub(r"[\u00a0\u202f\s]+", " ", s).lower()   # noqa: E731
    l_, u_ = n(lab), n(u)
    deja = (re.search(r"pour 1[0 ]*0 hab", u_) and re.search(r"pour 1[0 ]*0 hab", l_)) or \
           (u_.strip().startswith("%") and "%" in l_) or (u_.strip() == "km" and re.search(r"\bkm\b", l_)) or \
           (len(u_.strip()) > 3 and u_.strip() in l_)   # « pour 100 000 enfants de moins de 15 ans » (audit du 8 novembre 2026)
    return lab if deja else f"{lab}, {u}"

def insecable_nombres(t: str | None) -> str:
    """Espaces insécables dans les nombres des titres (« pour 10 000 habitants » ne se coupe pas, F3)."""
    return re.sub(r"(\d) (\d{3})", lambda m: m.group(1) + " " + m.group(2), t or "")


def citation_page(commun: dict, titre: str, doi: str | None) -> str:
    """Citation d'une page d'indicateur, reprise telle quelle en exemple sur la page Citer et réutiliser."""
    return (f"{commun['citation_auteur']} ({commun['annee_version']}). {titre}. {config.NOM_PROJET}, version du "
            f"{commun['date_longue']}" + ((f", toutes les versions doi:{doi}" if doi == config.DOI_DONNEES
                                          else f", doi:{doi}") if doi else ""))


def slug(ind_id: str) -> str:
    return ind_id.replace("prof:", "prof-").replace(":all", "").replace(":", "-").replace("_", "-")


@lru_cache(maxsize=16)
def _lire(f: Path) -> list[dict]:
    """Fichier publié de la version, lu une fois pour toutes les fiches."""
    if not f.exists():
        return []
    with open(f, encoding="utf-8-sig") as h:
        return list(csv.DictReader(h, delimiter=";"))


def _num(s):
    try:
        return float(str(s).replace(",", "."))
    except (TypeError, ValueError):
        return None


def quantile(vals: list[float], p: float) -> float:
    i = (len(vals) - 1) * p
    lo, hi = int(i), min(int(i) + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (i - lo)


def graduations(lo: float, hi: float, n: int = 5) -> list[float]:
    """Graduations rondes (1, 2, 2,5 ou 5 fois une puissance de dix) comprises entre lo et hi, n environ."""
    import math
    brut = (hi - lo) / n
    p = 10 ** math.floor(math.log10(brut)) if brut > 0 else 1
    pas = next(m * p for m in (1, 2, 2.5, 5, 10) if m * p >= brut)
    x, out = math.ceil(lo / pas) * pas, []
    while x <= hi + 1e-9:
        out.append(round(x, 10))
        x += pas
    return out


def de(nom: str) -> str:
    """« de régions », « d'intercommunalités »."""
    return ("d’" if nom[:1] in "aeiouyéèh" else "de ") + nom


def repartition(vals: list, repere: float | None, nom_niv: str, unite: str, g: str = "taux") -> dict:
    """Histogramme des territoires (SVG statique, 640 x 250), bornes aux 1er et 99e centiles, valeurs au-delà rangées
    dans les classes extrêmes, repère en pointillé."""
    v = sorted(x for x in vals if x is not None)
    lo, hi = quantile(v, .01), quantile(v, .99)
    if hi <= lo:
        lo, hi = v[0], v[-1] + 1e-9
    nb = 20
    pas = (hi - lo) / nb
    h = [0] * nb
    for x in v:
        h[min(nb - 1, max(0, int((x - lo) / pas)))] += 1
    W, H, ml, mr, mt, mb = 640, 272, 48, 14, 30, 44
    top = max(h) or 1
    sx = lambda x: ml + (x - lo) / (hi - lo) * (W - ml - mr)
    sy = lambda n: H - mb - n / top * (H - mb - mt)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Nombre {de(nom_niv)} par classe de valeur, repère en pointillé">']
    # bornes des classes écrites avec assez de décimales pour se distinguer (« 6,6 à 6,6 » sinon, audit du 13 novembre
    # 2026, R7) ; une classe vide se dit « aucun département », jamais « 0 département »
    ecrire = lambda x: nombre(x, g)  # noqa: E731
    if g not in ("entier", "euros") and any(nombre(lo + k * pas, g) == nombre(lo + (k + 1) * pas, g) for k in range(nb)):
        d = 2 if all(f"{lo + k * pas:.2f}" != f"{lo + (k + 1) * pas:.2f}" for k in range(nb)) else 3
        ecrire = lambda x: f"{x:.{d}f}".replace(".", ",")  # noqa: E731
    sing = nom_niv[:-1]
    aucun = "aucune" if sing.startswith(("région", "intercommunalité")) else "aucun"
    for k, n in enumerate(h):
        x0 = lo + k * pas
        bord = " et moins" if k == 0 and v[0] < lo else " et plus" if k == nb - 1 and v[-1] > hi else ""
        compte = f"{aucun} {sing}" if n == 0 else f"{n} {nom_niv if n > 1 else sing}"
        s.append(f'<rect x="{sx(x0) + 1:.1f}" y="{sy(n):.1f}" width="{max(1, sx(x0 + pas) - sx(x0) - 2):.1f}" '
                 f'height="{H - mb - sy(n):.1f}" fill="var(--r2, #4B46AE)"><title>{ecrire(x0)} à {ecrire(x0 + pas)}{bord}, '
                 f'{compte}</title></rect>')
    for x in graduations(lo, hi):
        s.append(f'<text x="{sx(x):.1f}" y="{H - 22}" text-anchor="middle" font-size="14" fill="var(--muted, #5B6275)" '
                 f'font-family="Work Sans, sans-serif">{nombre(x, 'entier') if x == int(x) else nombre(x)}</text>')
    s.append(f'<text x="{W - mr}" y="{H - 4}" text-anchor="end" font-size="14" fill="var(--muted, #5B6275)" '
             f'font-family="Work Sans, sans-serif">{unite}</text>')
    for n in (0, top):
        s.append(f'<text x="{ml - 8}" y="{sy(n) + 4:.1f}" text-anchor="end" font-size="14" fill="var(--muted, #5B6275)" '
                 f'font-family="Work Sans, sans-serif">{n}</text>')
    s.append(f'<line x1="{ml}" x2="{W - mr}" y1="{H - mb}" y2="{H - mb}" stroke="var(--line, #E6E8EE)"/>')
    if repere is not None and lo <= repere <= hi:
        s.append(f'<line x1="{sx(repere):.1f}" x2="{sx(repere):.1f}" y1="{mt}" y2="{H - mb}" stroke="var(--ink, #0F1424)" '
                 f'stroke-width="1.5"/>')   # repère en encre, trait plein, comme sur la fiche ; l'ocre reste au signal « ! »
        s.append(f'<text x="{sx(repere) + (6 if sx(repere) < W / 2 else -6):.1f}" y="{mt - 10}" '
                 f'text-anchor="{"start" if sx(repere) < W / 2 else "end"}" font-size="14" fill="var(--ink, #0F1424)" '
                 f'font-family="Work Sans, sans-serif">repère {nombre(repere, g)}</text>')
    s.append("</svg>")
    r = {"svg": "".join(s), "n": len(v), "q1": quantile(v, .25), "med": quantile(v, .5), "q3": quantile(v, .75),
         "min": v[0], "max": v[-1], "nzero": sum(1 for x in v if x == 0)}
    r["infobulles"] = infobulles_zero(r, g)
    return r


def valeurs_reparties(S) -> list:
    """Valeurs d'une série dont la page décrit la répartition : sans les territoires que la source laisse hors des
    positions et de la médiane (Mayotte pour les violences enregistrées, communes sans intercommunalité), comme les
    dossiers et les réglettes (relecture du 19 décembre 2026)."""
    hors = getattr(S, "hors", None) or set()
    return [v for v, c in zip(S.v, S.codes) if c not in hors]


def champ_reparti(S, lv: str) -> dict:
    """Territoires d'un niveau que montre la page : « montres » (avec une valeur), sur « total » (les communes sans
    intercommunalité, codes « C… », ne sont pas des intercommunalités), et « hors_lib », ceux qui ont une valeur mais
    que la répartition laisse de côté (vide s'il n'y en a pas). Comptés comme le contrôle du journal (relecture du
    19 décembre 2026)."""
    hors = getattr(S, "hors", None) or set()
    montres = sum(v is not None for v, c in zip(S.v, S.codes) if not c.startswith("C"))
    total = sum(not c.startswith("C") for c in S.codes)
    h = [c for v, c in zip(S.v, S.codes) if c in hors and v is not None]
    if not h:
        lib = ""
    elif all(c.startswith("C") for c in h):
        lib = f"les {len(h)} communes sans intercommunalité" if len(h) > 1 else "la commune sans intercommunalité"
    elif lv in ("dep", "reg"):
        lib = "Mayotte"
    else:
        lib = f"les {len(h)} intercommunalités de Mayotte" if len(h) > 1 else "l’intercommunalité de Mayotte"
    return {"montres": montres, "total": total, "hors_lib": lib, "hors_n": len(h)}


def infobulles_zero(r: dict, g: str) -> dict:
    """Infobulle de chaque valeur du tableau « À chaque niveau » écrite « 0 », jamais un 0 seul (règle des chiffres ;
    13 novembre 2026). Une distance arrondie à 0 a la formule des distances (« dans la commune d'au moins la moitié des
    habitants »), un 0 vrai le nombre de territoires à 0, un petit nombre arrondi le dit."""
    out = {}
    for k in ("q1", "med", "q3", "min", "max"):
        if r[k] is None or nombre(r[k], g) != "0":
            continue
        if g == "distance":
            out[k] = AF.DANS_COMMUNE[0].upper() + AF.DANS_COMMUNE[1:]
        elif r[k] == 0 and r["nzero"]:
            out[k] = f"{nombre(r['nzero'], 'entier')} territoire{'s' if r['nzero'] > 1 else ''} à 0 sur {nombre(r['n'], 'entier')}"
        else:
            out[k] = "Valeur arrondie à 0, plus grande que 0"
    return out


def totaux(pid: str, dernier: Path, france: dict) -> list[dict]:
    """Totaux de la profession dans les fichiers publiés : France en personnes distinctes, rattachées à un territoire,
    puis la somme de chaque niveau, chacun juste pour ce qu'il compte."""
    pop_fr = france["pop"]
    out = []
    n_fr = (france["n"].get(pid) or [None, None, None])[2]
    if n_fr is not None:
        out.append({"quoi": "France, personnes distinctes qui exercent", "n": n_fr, "pop": pop_fr, "fichier": "effectifs_france.csv", "choisi": True})
    for l in _lire(dernier / "parcours_activites.csv"):
        if l["prof"] == pid and _num(l.get("dans_densites")) is not None:
            out.append({"quoi": "Rattachées à un territoire, hors téléconsultation et activités sans soins",
                        "n": int(_num(l["dans_densites"])), "pop": pop_fr, "fichier": "parcours_activites.csv"})
    for lv, quoi in (("reg", "Somme des régions"), ("dep", "Somme des départements, base du repère des départements"),
                     ("epci", "Somme des intercommunalités, base du repère des intercommunalités"), ("com", "Somme des communes")):
        lignes = _lire(dernier / f"effectifs_{lv}_all.csv")
        if not lignes or f"n_{pid}" not in lignes[0]:
            continue
        n = sum(_num(l[f"n_{pid}"]) or 0 for l in lignes)
        p = sum(_num(l["population"]) or 0 for l in lignes if _num(l[f"n_{pid}"]) is not None)
        out.append({"quoi": quoi, "n": int(n), "pop": p, "fichier": f"effectifs_{lv}_all.csv"})
    for o in out:
        o["dens"] = o["n"] / o["pop"] * 1e4 if o["pop"] else None
    return out


def construire(env, commun: dict, A: dict, sd: dict, dernier: Path, site: Path, doi: str | None) -> tuple[list[Path], dict]:
    """Écrit indicateur/<slug>.html et rend les pages et, pour la recherche, le chemin de la fiche de chaque indicateur
    du catalogue (identifiant du catalogue, « prof:psychiatre » pour une profession)."""
    from .atelier import _limite
    dossier = site / "indicateur"
    dossier.mkdir(parents=True, exist_ok=True)
    gabarit = env.get_template("fiche_indicateur.html")
    doms = {d["id"]: d for d in A["domaines"]}
    conc = {(l["professions"], l["mode"]): l for l in _lire(dernier / "concordance_effectifs.csv")}
    ctx = {c["id"]: c for c in sd["contexte"]}
    mayotte = (sd.get("limites") or {}).get("mayotte") or {}
    version = dernier.name
    pages, index, a_ecrire = [], {}, []
    modes ={e["id"]: e for e in A["ind"] if e.get("type") == "prof"}
    T = AF.Affichage(sd, dernier)
    # intervalles de confiance publiés par Santé publique France, lus comme sur les fiches (fiche_territoire.Donnees)
    intervalles = {}
    for l in _lire(dernier / "sante_mentale_sante_publique_france.csv"):
        v, lo, hi = (_num(l.get(c)) for c in ("valeur", "ic_bas", "ic_haut"))
        if None not in (v, lo, hi):
            intervalles[(l.get("niveau"), l.get("code"), l.get("indicateur"))] = (v, lo, hi)
    noms_reg = {u["c"]: u["nm"] for u in sd["niveaux"]["reg"]["units"]}
    if config.PARTIE_PROFESSIONS:
        from . import figures_professions as FP
    from .lecture import pluriel
    pluriels = {p["id"]: pluriel(p["libelle"]) for p in sd.get("professions", [])}
    date_rpps_iso = AF.dates_sources(dernier).get("RPPS activité")
    for e in A["ind"]:
        if e.get("type") == "ctx":
            pass
        elif e.get("type") == "prof" and e.get("mode") == "all":
            pass
        else:
            continue
        niveaux = [lv for lv in ORDRE if lv in e["niv"]]
        if not niveaux:
            continue
        prof = e["type"] == "prof"
        par_niv = []
        for lv in niveaux:
            S = T.serie(e["id"], lv)
            if S is None or S.med is None:
                continue
            # repère et répartition sur une partie des territoires seulement (« intercommunalités montrées » des victimes
            # enregistrées), dite comme dans le dossier, avec combien sur combien (relecture du 19 décembre 2026)
            parmi = ((T.ctx.get(e["id"]) or (0, {}))[1].get("positions_parmi") or {}).get(lv)
            par_niv.append({"lv": lv, "nom": NOMS[lv][1], "rep": S.ref, "de": de(NOMS[lv][1]),
                            "rep_lib": T._parmi(e["id"], lv, S.ref_lib(), fin=False), "parmi": parmi,
                            **{k: v for k, v in champ_reparti(S, lv).items()},
                            **repartition(valeurs_reparties(S), S.ref, NOMS[lv][1], e.get("u") or "", S.genre)})
        if not par_niv:
            continue
        g = T.serie(e["id"], par_niv[0]["lv"]).genre
        nature = AF.NATURE_REPERE[T.serie(e["id"], par_niv[0]["lv"]).ref_type]
        # distance du public que sert la structure (population concernée) : le repère est la médiane de ce public, et
        # Mayotte, sans recensement, est hors champ (contre-relecture du 10 novembre 2026, la page disait l'inverse)
        public = e["id"].startswith("distp_")
        if public:
            nature = "distance médiane de ce même public dans les territoires du niveau"
        # Mayotte comptée ou non dans le repère, lu dans les valeurs du niveau de la fiche : la patientèle des libéraux,
        # sans Mayotte, était dite « Mayotte comprise » (relecture indépendante du 11 novembre 2026, 2.3)
        hors_mayotte = None
        lv0, code_m = next(((lv, c) for lv, c in (("dep", "976"), ("reg", "06"))
                            if any(n["lv"] == lv for n in par_niv)), (None, None))
        if code_m:
            S0 = T.serie(e["id"], lv0)
            k = S0.codes.index(code_m) if code_m in S0.codes else None
            x = S0.v[k] if k is not None else None
            if x is None or x != x:
                hors_mayotte = ("qui n'a pas de recensement" if public else
                                "dont le régime d'assurance maladie n'est pas comparable"
                                if "Assurance Maladie" in (e.get("src") or "") else "sans donnée pour cet indicateur")
        fin = par_niv[0]
        phrase_champ = phrase_repere_champ(T, e["id"], fin["lv"], hors_mayotte, public)
        limites = []
        li = _limite(sd, ("prof:" + e["prof"]) if prof else e["id"])
        if li and (li.get("texte") or li.get("court")):
            limites.append(li.get("texte") or li.get("court"))
        if prof:
            limites.append(AF.LIMITE_NATURE["prof"])
        # la limite de Mayotte (densités surestimées, croisements) n'a pas lieu d'être là où Mayotte n'a aucune valeur
        # (indicateurs de Santé publique France, audit du 13 novembre 2026)
        # ni pour les victimes enregistrées et les lieux d'aide, qui ont leurs propres limites et leur phrase sur
        # Mayotte (la limite générale parlait de densités, d'Assurance Maladie et de CAF ; relecture du 19 décembre 2026)
        if (mayotte.get("texte") and not public and not (hors_mayotte and code_m)
                and not e["id"].startswith(("vict_", "aide_victimes_"))):
            # les taux de Santé publique France ne reposent pas sur la population du recensement de 2017 des densités :
            # seule la phrase des croisements vaut pour eux (audit du 16 décembre 2026, D2)
            limites.append(MAYOTTE_TAUX_SPF if config.ODISSE_SOURCE in (e.get("src") or "") else mayotte["texte"])
        elif e["id"].startswith(("vict_", "aide_victimes_")):
            # leurs limites disent Mayotte ; la phrase des croisements reste (relecture du 19 décembre 2026)
            limites.append(MAYOTTE_CROISEMENTS)
        c = ctx.get(e["id"], {})
        insec = insecable_nombres
        f = {"id": e["id"], "slug": slug(e["id"]), "lab": insec(e["lab"]), "u": insec(e.get("u")), "prof": prof,
             "dom": doms.get(e.get("domb"), {}), "sous": e.get("sous"), "sm": e.get("sm"),
             "exp": e.get("exp") or "", "src": e.get("src") or "", "lic": e.get("lic") or "", "an": e.get("an") or "",
             "niveaux": [NOMS[lv][1] for lv in niveaux], "par_niv": par_niv, "fin": fin, "limites": limites,
             "agregation": c.get("agregation"), "fiche_source": c.get("fiche"), "grp": e.get("grp"), "g": g,
             "nature_repere": nature, "hors_mayotte": hors_mayotte, "phrase_champ": phrase_champ, "temps": None,
             # Croiser ne nomme aucun territoire avec un indicateur sensible (décision du 10 décembre 2026)
             "sens": bool(e.get("sens")), "epci": "epci" in niveaux}
        if prof:
            pid = e["prof"]
            f["n_fr"] = (sd["france"]["n"].get(pid) or [None] * 3)
            fac = par_habitants(sd, pid)
            f["par"] = "100 000" if fac == 100000 else "10 000"
            f["dens_fr"] = f["n_fr"][2] / sd["france"]["pop"] * fac if f["n_fr"][2] else None
            f["totaux"] = totaux(pid, dernier, sd["france"])
            for t in f["totaux"]:
                t["dens"] = t["n"] / t["pop"] * fac if t["pop"] else None
            f["modes"] = [(nm, modes.get(f"prof:{pid}:{m}")) for m, nm in (("lib", "libéraux"), ("sal", "salariés"))]
            # selon la source, l'année et le mode d'exercice (partie validée le 17 décembre 2026), toute
            # profession que couvre une série de la DREES ; la figure du répertoire à l'activité rejoint les totaux, et
            # la ligne des personnes rattachées à un territoire quitte leur tableau, la figure la montrant
            v = (FP.donnees(dernier, pid, pluriels.get(pid, pid), date_rpps_iso, pluriels)
                 if config.PARTIE_PROFESSIONS else None)
            f["temps"] = dict(FP.blocs(v, A), nom=v["nom"]) if v else None
            if f["temps"] and f["temps"]["c"]:
                f["totaux"] = [t for t in f["totaux"] if t["fichier"] != "parcours_activites.csv"]
            k = conc.get((pid, "all"))
            if k and _num(k.get("ecart")) is not None:
                # ADELI en capitales, aussi dans une version calculée avant la correction du 17 décembre 2026
                f["drees"] = {"n": int(_num(k["drees"])), "annee": k["annee_drees"],
                              "champ": str(k["champ_drees"]).replace("Adeli", "ADELI"),
                              "champ_html": re.sub(r"\b1er ", "1<sup>er</sup> ", _html.escape(
                                  str(k["champ_drees"]).replace("Adeli", "ADELI"), quote=False)),
                              "ecart": _num(k["ecart"]), "attendu": _num(k.get("ecart_a_l_attendu")), "source": k.get("source")}
            f["fichiers"] = [(f"effectifs_{lv}_all.csv", NOMS[lv][1]) for lv in niveaux] + [("parcours_activites.csv", "du nombre d'inscrits au nombre compté dans les densités")]
            if f["temps"]:
                f["fichiers"] += [("series_drees_professions.csv", "séries de la DREES par mode d'exercice"),
                                  ("parcours_etapes.csv", "du répertoire aux densités, étape par étape"),
                                  ("combinaisons_modes.csv", "combinaisons des modes d'exercice déclarés"),
                                  ("part_liberale_dep.csv", "part de libéraux par département"),
                                  ("references_publiees.csv", "chiffres publiés par d'autres, avec leur source")]
            f["croiser"] = f"croiser.html#x={e['id']}"
            f["atlas"] = f"atlas.html#?fam={'sm' if e.get('sm') else 'sante'}&prof={pid}"
        else:
            odbl = "ODbL" in (e.get("lic") or "")
            f["fichiers"] = [(f"contexte_{lv}{'_odbl' if odbl else ''}.csv", NOMS[lv][1]) for lv in niveaux]
            f["croiser"] = f"croiser.html#y={e['id']}"
        f["fichiers"] = [x for x in f["fichiers"] if (dernier / x[0]).exists()]
        # chaque région et sa fourchette, pour un indicateur publié par région avec un intervalle de confiance
        # (maquette validée le 23 novembre 2026, pipeline/figure_fourchettes.py)
        f["fourchettes"] = None
        if not prof and "reg" in niveaux:
            from .figure_fourchettes import fourchettes
            f["fourchettes"] = fourchettes(T, e["id"], intervalles, noms_reg, f["u"], f["lab"])
            if f["fourchettes"] and (dernier / "sante_mentale_sante_publique_france.csv").exists():
                f["fourchettes"]["donnees"] = f"../donnees/{version}/sante_mentale_sante_publique_france.csv"
        # petite carte de France, en aplat par département (audit de contrôle du 30 octobre 2026, point I1, règle 15)
        from .cartes_presentation import choroplethe
        f["carte"] = choroplethe(A, "dep", e["id"], f["lab"], f["u"], T=T) if "dep" in niveaux else None
        f["donnees_fig"] = f"../donnees/{version}/{f['fichiers'][0][0]}" if f["fichiers"] else ""
        # titre de la page : le nom et l'unité, sans répéter une unité que le nom porte déjà (« CSAPA, pour 100 000
        # habitants, pour 100 000 hab. » sur dix pages de structures, relevé le 8 novembre 2026)
        f["titre"] = titre_indicateur(f["lab"], f["u"])
        # étape 3 des portes d'entrée (maquette P3 validée le 14 novembre 2026) : l'identifiant des fichiers des
        # territoires, les niveaux où l'indicateur est publié, du plus fin au plus large
        f["cle"] = e["id"].removesuffix(":all")
        f["niv_codes"] = " ".join(niveaux)
        a_ecrire.append(f)
        # suffixe retiré, jamais remplacé : « prof:allergologue:all » devenait « profergologue » (8 novembre 2026)
        index[e["id"].removesuffix(":all")] = f["slug"]
    # les autres comptes d'une profession (en établissement psychiatrique selon le RPPS, temps plein de la SAE) : la
    # fiche de la profession les nomme sous sa figure des sources, et chacun renvoie à elle (17 décembre 2026)
    par_id = {f["id"]: f for f in a_ecrire}
    for f in a_ecrire:
        if not (f["prof"] and f["temps"]):
            continue
        pid, nom = f["id"].split(":")[1], f["temps"]["nom"]
        f["nom_pluriel"] = nom
        f["autres_comptes"] = []
        for ident, quoi_nom, quoi in (
                (f"prof:esm_{pid}:all", f"{nom} en établissement psychiatrique",
                 "salariés d'un établissement psychiatrique ou médico-psychologique, selon le RPPS"),
                (f"sae_etp_{pid}s", f"{nom} en psychiatrie hospitalière, en équivalents temps plein",
                 "temps de travail des salariés déclaré par les établissements à la SAE, et non des personnes")):
            o = par_id.get(ident)
            if o is None:
                continue
            f["autres_comptes"].append({"page": f"{o['slug']}.html", "nom": quoi_nom, "quoi": quoi,
                                        "n": (o.get("n_fr") or [None] * 3)[2] if o["prof"] else None})
            o["renvoi_temps"] = {"page": f"{f['slug']}.html#t-temps", "nom": nom}
    # les voisins se tirent du catalogue, qui ne connaît les pages qu'une fois toutes nommées
    from .page_indicateurs import donnees as catalogue_pages
    from .voisins import voisins
    cat = catalogue_pages(sd, dernier, A, index)
    (dossier / "reglettes").mkdir(exist_ok=True)
    macro = env.from_string('{% from "reglette.html" import reglette %}{{ reglette(r, "petite") }}')
    for f in a_ecrire:
        f["voisins"] = [(t, [{"nom": x["nom"], "page": x["page"], "source": x["source"]} for x in L])
                        for t, L in voisins(f["cle"], cat)]
        (dossier / "reglettes" / f"{f['slug']}.json").write_text(
            json.dumps(reglettes(T, macro, f["id"], f["niv_codes"].split()), ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8")
        cit = citation_page(commun, f["titre"], doi)
        from . import aide
        html = gabarit.render(dict(commun, racine="../", page="indicateur", titre=f["titre"],
                                   classe_main="indicateur", f=f, version=version, doi=doi, citation=cit,
                                   aide_html=aide.html_pour(f.get("id")),
                                   # DOI cliquable dans la citation (règle 11), le lien posé ici et non dans le gabarit,
                                   # qui l'échapperait (contre-audit du 6 novembre 2026)
                                   citation_html=_html.escape(cit, quote=False).replace(
                                       f"doi:{doi}", f'<a href="https://doi.org/{doi}">doi:{doi}</a>') if doi
                                   else _html.escape(cit, quote=False),
                                   description=f"Fiche de l'indicateur {f['lab']}, définition, source, répartition des territoires et limites."))
        (dossier / f"{f['slug']}.html").write_text(insecables(html), encoding="utf-8")
        pages.append(dossier / f"{f['slug']}.html")
    return pages, index


def reglettes(T, macro, ident: str, niveaux: list[str]) -> dict:
    """La réglette de chaque territoire, pour « Votre territoire » (étape 3) : celle de sa fiche, même fonction et même
    gabarit (affichage.Affichage.reglette, gabarits/reglette.html). Pour rester léger, chaque niveau donne une réglette
    type où la classe, le point et la description sont à remplir (§C§, §V§, §A§), puis pour chaque territoire sa classe et
    la place de son point ; un territoire dont la réglette diffère du type (axe élargi pour une valeur au-delà) a la
    sienne entière. La description lue par les lecteurs d'écran commence par la valeur et la position du fichier du
    territoire, suivies de la partie commune (« a »)."""
    out = {}
    for lv in niveaux:
        if T.serie(ident, lv) is None:
            continue
        from collections import Counter
        rendus = {}
        for code in T.pos[lv]:
            r = T.reglette(ident, lv, code)
            if r and r.get("h"):
                rendus[code] = (r, macro.render(r=dict(r, classe="§C§", aria="§A§", h=dict(r["h"], val="§V§"))))
        if not rendus:
            continue
        # la réglette type est la plus fréquente (un territoire au-delà de l'axe en a une à lui)
        tpl = Counter(t for _, t in rendus.values()).most_common(1)[0][0]
        d, x, queue = {}, {}, None
        for code, (r, t) in rendus.items():
            if t != tpl:
                x[code] = macro.render(r=r)
                continue
            d[code] = [r["h"]["val"] if r["h"]["val"] is not None and r["classe"] != "sans" else None, r["classe"]]
            if queue is None:
                # la partie commune de la description : repère et médiane (après la valeur et la position)
                cel = T.cellule(ident, lv, code)
                debut = ", ".join(m for m in (cel["v_txt"] or AF.STATUTS.get(cel["statut"], ""), cel["pos_txt"]) if m)
                queue = r["aria"][len(debut):] if r["aria"].startswith(debut) else ""
        out[lv] = {"t": tpl, "a": queue or "", "d": d, "x": x}
    return out
