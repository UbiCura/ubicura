"""Fourchette à 95 % du taux d'une profession sur une fiche de territoire (décision du 10 décembre 2026, maquette
du point 7, `prototypes/fiche_2026-12-10/`).

Intervalle exact de la loi de Poisson (Garwood) sur l'effectif, rapporté aux habitants et au facteur de la ligne (pour
10 000 ou 100 000 habitants). Tous les inscrits sont comptés : la fourchette ne mesure pas une erreur de comptage, mais
l'aléa des installations et des départs. Elle n'est pas donnée sous 5 inscrits, seuil sous lequel la fiche ne calcule
pas d'écart (affichage.PETIT_EFFECTIF).

Écriture : les bornes prennent les décimales de `fiche_territoire.bornes_intervalle`, puis une de plus (trois au plus)
tant qu'une borne s'écrit 0 sans l'être, ou que les bornes écrites et l'ensemble affiché ne disent pas la même chose
que le calcul (l'ensemble dans la fourchette ou hors d'elle). Quand l'arrondi de l'ensemble lui-même le ferait changer
de côté, l'ensemble est ajouté à la précision des bornes (« fourchette 1,09 à 2,82, ensemble 1,05 » pour un ensemble
affiché 1,1). Quand l'ensemble tombe sur une borne même à trois décimales, pas de fourchette. Vérifié sur toutes les
fiches publiées du 9 décembre 2026 (relecture indépendante du 10 décembre).
"""
from scipy import stats

from . import affichage as AF

INS = "\xa0"
FINE = " "
MIN_INSCRITS = AF.PETIT_EFFECTIF
DECIMALES_MAX = 3


def garwood(n: float) -> tuple[float, float]:
    """Bornes exactes à 95 % d'un effectif de Poisson."""
    bas = stats.chi2.ppf(.025, 2 * n) / 2 if n > 0 else 0.0
    return float(bas), float(stats.chi2.ppf(.975, 2 * n + 2) / 2)


def _ecrire(x: float, k: int) -> str:
    return f"{AF._arr(x, k):,.{k}f}".replace(",", FINE).replace(".", ",")


def _nombre(txt: str) -> float:
    return float(txt.replace(INS, "").replace(FINE, "").replace(" ", "").replace(",", "."))


def fourchette(n: float | None, pop: float, fac: float, v_txt: str, ens: float, ens_txt: str) -> dict | None:
    """Fourchette du taux n / pop × fac, écrite face à l'ensemble `ens` (valeur pleine) affiché `ens_txt`. Rend
    {"bas", "haut", "ensemble" (texte ou None), "texte", "contient"} ou None."""
    from .fiche_territoire import bornes_intervalle
    if n is None or n < MIN_INSCRITS or not pop or ens is None or not v_txt:
        return None
    lo, hi = (x / pop * fac for x in garwood(n))
    vrai = lo <= ens <= hi
    e_aff = _nombre(ens_txt) if ens_txt else None
    debut = bornes_intervalle(v_txt, lo, hi)[0]
    k0 = len(debut.split(",")[1]) if "," in debut else 0

    def faux(k, e):
        b, h = float(AF._arr(lo, k)), float(AF._arr(hi, k))
        return (lo > 0 and b == 0) or (e is not None and (b <= e <= h) != vrai)

    k, ajout = k0, None
    while k < DECIMALES_MAX and faux(k, e_aff):
        k += 1
    if faux(k, e_aff):
        k = k0
        while k < DECIMALES_MAX and faux(k, float(AF._arr(ens, k))):
            k += 1
        if faux(k, float(AF._arr(ens, k))):
            return None
        ajout = _ecrire(ens, k)
    bas, haut = _ecrire(lo, k), _ecrire(hi, k)
    # la ligne peut se couper après « fourchette », jamais entre les bornes (colonne étroite du tableau)
    texte = f"fourchette {bas}{INS}à{INS}{haut}" + (f", ensemble{INS}{ajout}" if ajout else "")
    return {"bas": bas, "haut": haut, "ensemble": ajout, "texte": texte, "contient": vrai}
