"""Les ménages sans voiture et le temps de route jusqu'aux structures de soins psychiques (maquette validée le
12 décembre 2026, prototypes/menages_sans_voiture_2026-12-12/ ; docs/archives/audits/audit_inedits_ensemble_2026-12-11.md, proposition
3.3).

Pour chaque type de structure, les communes sont rangées en tranches selon le temps de route médian de leurs habitants
jusqu'à la structure la plus proche (pipeline/trajets.py, publié dans temps_route_communes.csv), et l'on donne, par
tranche, la part des ménages qui ne disposent d'aucune voiture (INSEE, dossier complet, recensement de 2023, tableaux
LOG_T10 et LOG_T12) et la part des habitants de 80 ans et plus (POP_T1). Une figure, une variante par type, et
menages_sans_voiture_temps_route.csv. Rien de plus fin que la commune : la figure rapproche deux mesures de la
commune, elle ne dit pas où vivent les ménages sans voiture dans la commune.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config
from .lecture import nombre, pct
from .util import JOURNAL, log

ANNEE = "2023"
# types de structures, dans l'ordre des boutons ; le premier est celui que commente le texte
TYPES = [("lieu_cmp_adultes", "CMP pour adultes", "d’un CMP pour adultes", "jusqu’au CMP pour adultes le plus proche"),
         ("lieu_cmp_enfants", "CMP pour enfants et adolescents", "d’un CMP pour enfants et adolescents",
          "jusqu’au CMP pour enfants et adolescents le plus proche"),
         ("lieu_urgences", "Services d’urgences", "d’un service d’urgences", "jusqu’au service d’urgences le plus proche"),
         ("lieu_hdj_psy_adultes", "Hôpitaux de jour pour adultes", "d’un hôpital de jour en psychiatrie pour adultes",
          "jusqu’à l’hôpital de jour en psychiatrie pour adultes le plus proche")]
# la médiane des temps de route est plafonnée à 45 minutes (trajets.mediane_tranches) : une commune dont plus de la
# moitié des habitants est au-delà n'a pas de médiane et va dans la dernière tranche (relecture du 12 décembre 2026)
TRANCHES = [(0, 10, "10 minutes ou moins"), (10, 15, "De 10 à 15 minutes"), (15, 20, "De 15 à 20 minutes"),
            (20, 30, "De 20 à 30 minutes"), (30, None, "Plus de 30 minutes")]
# une même mesure (POP, POP_AGE_Y_GE80) paraît dans plusieurs tableaux du dossier complet : on filtre le tableau et
# l'on refuse tout doublon (relecture du 12 décembre 2026, part des 80 ans et plus comptée trois fois)
MESURES = {("LOG_T10", "DWELLINGS_OCS_DW_MAIN_TSH_100"), ("LOG_T10", "DWELLINGS_OCS_DW_MAIN_TSH_200"),
           ("LOG_T10", "DWELLINGS_OCS_DW_MAIN_TSH_300"), ("LOG_T12", "DWELLINGS_OCS_DW_MAIN_CARS_C_GE1"),
           ("POP_T1", "POP"), ("POP_T1", "POP_AGE_Y_GE80")}
FICHIER = "menages_sans_voiture_temps_route.csv"


def mesures_communes(parquet: Path | None = None) -> pd.DataFrame:
    """Une ligne par (commune, tableau, mesure) du dossier complet, pour les mesures retenues, sans doublon."""
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    d = ds.dataset(parquet or config.BRUT / "insee_dossier_complet.parquet")
    t = d.to_table(columns=["GEO", "ID_TAB", "TAB_MEASURE", "OBS_VALUE"],
                   filter=(pc.field("GEO_OBJECT") == "COM") & (pc.field("TIME_PERIOD") == ANNEE)
                   & pc.field("ID_TAB").isin(sorted({a for a, _ in MESURES}))
                   & pc.field("TAB_MEASURE").isin(sorted({b for _, b in MESURES}))).to_pandas()
    return t[[(a, b) in MESURES for a, b in zip(t["ID_TAB"], t["TAB_MEASURE"])]]


def communes(parquet: Path | None = None) -> pd.DataFrame:
    """Ménages, ménages sans voiture, habitants et habitants de 80 ans et plus, par commune."""
    t = mesures_communes(parquet)
    if t.duplicated(["GEO", "TAB_MEASURE"]).any():
        raise ValueError("dossier complet : une mesure paraît deux fois pour une même commune")
    w = t.pivot(index="GEO", columns="TAB_MEASURE", values="OBS_VALUE")
    # ménages = résidences principales (un ménage par résidence principale) ; le parc social (221) est déjà dans 200
    w["men"] = w[["DWELLINGS_OCS_DW_MAIN_TSH_100", "DWELLINGS_OCS_DW_MAIN_TSH_200",
                  "DWELLINGS_OCS_DW_MAIN_TSH_300"]].sum(axis=1)
    w["sans"] = w["men"] - w["DWELLINGS_OCS_DW_MAIN_CARS_C_GE1"]
    w = w.rename(columns={"POP": "pop", "POP_AGE_Y_GE80": "p80"})[["men", "sans", "pop", "p80"]]
    if not (w["sans"] > -0.01).all():
        raise ValueError("dossier complet : plus de ménages avec voiture que de ménages dans une commune")
    return w


def calculer(out: Path, parquet: Path | None = None) -> dict | None:
    """Tranches par type de structure, et le fichier de la figure dans la version (out). None si les temps de route
    ne sont pas publiés dans cette version."""
    f = Path(out) / "temps_route_communes.csv"
    if not f.exists():
        JOURNAL.note("Ménages sans voiture et temps de route", "ignoré", "temps de route non publiés dans cette version")
        return None
    try:
        w = communes(parquet)
    except Exception as e:  # noqa: BLE001
        log.warning("ménages sans voiture : %s", e)
        JOURNAL.note("Ménages sans voiture et temps de route", "erreur", str(e)[:300])
        return None
    r = pd.read_csv(f, sep=";", dtype={"code": str}, decimal=",", encoding="utf-8-sig")
    out_ = {"france": {"men": w["men"].sum(), "sans": w["sans"].sum(), "p80": w["p80"].sum() / w["pop"].sum()},
            "types": {}}
    lignes_csv = []
    for tid, lab, de, jusqua in TYPES:
        x = r[r["type"] == tid].set_index("code")[["temps_route_median_min", "part_route_plus_30_min",
                                                   "part_route_plus_45_min"]]
        if x.empty:
            continue
        j = w.join(x, how="inner")
        m = j["temps_route_median_min"]
        # sans médiane : plus de la moitié des habitants au-delà du plafond de 45 minutes, jamais une autre raison
        if not (j.loc[m.isna(), "part_route_plus_45_min"] >= .5).all():
            raise ValueError(f"{tid} : une commune sans temps médian n'a pas la moitié de ses habitants au-delà de 45 minutes")
        lignes = []
        for a, b, nom in TRANCHES:
            s = j[(m > a if a else m >= 0) & (m <= b)] if b else j[(m > a) | m.isna()]
            lignes.append({"tranche": nom, "communes": len(s), "men": s["men"].sum(), "sans": s["sans"].sum(),
                           "part": s["sans"].sum() / s["men"].sum(), "p80": s["p80"].sum() / s["pop"].sum(),
                           "moy": s["men"].sum() / len(s)})
            lignes_csv.append({"type": tid, "structure": lab, "tranche": nom, "communes": len(s),
                               "menages": round(s["men"].sum()), "menages_sans_voiture": round(s["sans"].sum()),
                               "part_sans_voiture": round(s["sans"].sum() / s["men"].sum(), 4),
                               "part_80_ans_et_plus": round(s["p80"].sum() / s["pop"].sum(), 4)})
        if sum(l["communes"] for l in lignes) != len(j):
            raise ValueError(f"{tid} : des communes manquent aux tranches")
        loin = j[j["part_route_plus_30_min"] > .5]
        gy = loin[loin.index.str.startswith("973")]
        hg = loin[~loin.index.str.startswith("973")]
        ecartees = w.loc[w.index.difference(j.index)]
        out_["types"][tid] = {"lab": lab, "de": de, "jusqua": jusqua, "lignes": lignes, "communes": len(j),
                              "ecartees": {"communes": len(ecartees), "men": ecartees["men"].sum()},
                              "loin": {"communes": len(loin), "sans": loin["sans"].sum(), "men": loin["men"].sum(),
                                       "p80": loin["p80"].sum() / loin["pop"].sum(), "guyane_sans": gy["sans"].sum(),
                                       "hors_guyane": hg["sans"].sum() / hg["men"].sum()}}
    if not out_["types"]:
        return None
    pd.DataFrame(lignes_csv).to_csv(Path(out) / FICHIER, sep=";", decimal=",", index=False, encoding="utf-8-sig")
    t0 = out_["types"].get(TYPES[0][0])
    if t0:
        JOURNAL.controle("Ménages sans voiture, communes rapprochées des temps de route vers un CMP pour adultes",
                         f"{nombre(t0['communes'])} communes, {nombre(round(out_['france']['men']))} ménages, dont "
                         f"{nombre(round(out_['france']['sans']))} sans voiture")
    return out_


def gros(n: float) -> str:
    """Effectif lisible : 4,97 millions, 295 000, 43 070."""
    if n >= 1e6:
        return nombre(n / 1e6, 2 if n < 1e7 else 1) + " million" + ("s" if n >= 2e6 else "")
    if n >= 1e5:
        return nombre(round(n, -3))
    return nombre(round(n, -2) if n >= 1e4 else round(n))


def textes(C: dict) -> dict:
    """Phrase de résultat, Comment lire et À savoir, sur le premier type (CMP pour adultes)."""
    T0 = C["types"][TYPES[0][0]]
    L, lo = T0["lignes"], T0["loin"]
    bas = min(L[1:], key=lambda l: l["part"])
    # « plus peuplées » : ménages par commune décroissants d'une tranche à l'autre, sinon la phrase ne le dit pas
    peuplees = all(a["moy"] > b["moy"] for a, b in zip(L, L[1:]))
    forme_u = L[0]["part"] > max(l["part"] for l in L[1:]) and L[-1]["part"] > bas["part"]
    resultat = (f"Dans les {nombre(lo['communes'])} communes où plus de la moitié des habitants vivent à plus de 30 "
                f"minutes de route {T0['de']}, {nombre(round(lo['sans'], -1))} ménages n’ont pas de voiture, "
                f"{pct(lo['sans'] / lo['men'])} des ménages de ces communes.")
    if forme_u:
        resultat += (f" La part des ménages sans voiture est la plus forte dans les communes les plus proches"
                     f"{', qui sont aussi les plus peuplées' if peuplees else ''} ({pct(L[0]['part'])} à 10 minutes ou "
                     f"moins), puis elle remonte avec l’éloignement, de {pct(bas['part'])} à {pct(L[-1]['part'])} au-delà "
                     f"de 30 minutes.")
    lire = ("Les communes sont rangées selon le temps de route médian de leurs habitants jusqu’à la structure la plus "
            "proche : la moitié des habitants de la commune vit plus près, l’autre moitié plus loin. Ce temps n’est pas "
            "calculé au-delà de 45 minutes, les communes concernées sont comptées dans la dernière tranche. Chaque barre "
            "donne, pour les communes d’une tranche, la part des ménages qui ne disposent d’aucune voiture, et leur "
            "nombre est écrit au-dessus. Le trait en tirets donne la part dans l’ensemble des communes. La figure "
            "rapproche deux mesures de la commune : elle ne dit pas si les ménages sans voiture habitent la partie la "
            "plus éloignée de la commune, ni pourquoi ils n’ont pas de voiture. Les autres types de structures sont "
            "proposés par les boutons.")
    # communes du recensement sans temps de route : sans ménage, ce sont des villages sans habitants (relecture du
    # 14 décembre 2026, cinq villages de la Meuse), sinon des communes rétablies depuis
    e = T0["ecartees"]
    ecartees = (f"{nombre(e['communes'])} communes du recensement, sans habitants, ne sont pas rapprochées des temps de "
                "route." if not e["men"] else
                f"{nombre(e['communes'])} communes du recensement, {nombre(round(e['men'], -2))} ménages en tout, ne "
                "sont pas rapprochées des temps de route : communes rétablies depuis, dont les habitants sont comptés "
                "avec ceux de leur ancienne commune nouvelle, et communes sans habitants.")
    savoir = ("Sans voiture ne veut pas dire sans moyen de se déplacer : transport à la demande, proches, taxi ou "
              f"transport sanitaire. Dans les communes à plus de 30 minutes {T0['de']}, "
              f"{nombre(round(lo['guyane_sans'], -1))} des {nombre(round(lo['sans'], -1))} ménages sans voiture vivent "
              f"en Guyane ; hors Guyane, la part est de {pct(lo['hors_guyane'])}. Le temps de route est celui d’un trajet "
              "en voiture aux heures creuses, à l’échelle de l’INSEE, depuis les carreaux habités de 200 m de la commune, "
              f"avec la population de 2019 ; les ménages viennent du recensement de {ANNEE}. La part des 80 ans et plus, "
              "donnée dans le tableau, compte aussi les personnes qui vivent en établissement, que les ménages ne comptent "
              f"pas. Mayotte n’est pas couverte par le recensement de {ANNEE}. " + ecartees)
    return {"resultat": resultat, "lire": lire, "savoir": savoir}
