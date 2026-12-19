"""Les hospitalisations des jeunes pour geste auto-infligé ont-elles augmenté partout ? (maquette validée le
13 décembre 2026, prototypes/gestes_jeunes_2026-12-13/, après deux relectures indépendantes ; audit
docs/archives/audits/audit_inedits_lot1_2026-12-12.md, parties 3.1 à 3.3).

- France, hôpital général, par classe d'âge, depuis 2012 (DREES) : courbe.
- Départements, moins de 18 ans, de A0 à la dernière année (Santé publique France, Odissé) : évolution mesurée là où le
  département comptait au moins SEUIL jeunes hospitalisés en A0 et où aucun effectif n'est masqué ; hasard jugé par un
  test binomial (à taux égal, les jeunes de la dernière année suivent une loi binomiale parmi ceux des deux années),
  correction de Benjamini-Hochberg sur les départements mesurés. Carte et tableau.
- Croisement de la dernière année avec les distances médianes aux lieux de soins pour enfants, brut et à densité de
  population égale, règle de lien du site (regle_lien) sur une famille de cinq distances fixée avant le calcul ; les
  maisons des adolescents n'en font pas partie, leur recensement étant incomplet. Mayotte hors des croisements.
- Repère de la psychiatrie (DREES), France seulement.

Jamais un nom de territoire dans la tête (règle 13), la ligne des numéros d'aide près de la question (pipeline/aide.py).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from . import analyses as A, config, regle_lien as R
from .lecture import nombre
from .util import JOURNAL

SEUIL = 20          # au moins 20 jeunes hospitalisés en A0 pour mesurer une évolution (audit du lot 1, 3.1)
A0 = 2019
EXCLUS = {"977", "978"}   # Saint-Barthélemy, Saint-Martin, hors du site ; Mayotte écartée des seuls croisements
NB = " "
NOMBRES = {4: "quatre", 5: "cinq", 6: "six"}
DISTANCES = [("lieu_cmpp", "CMPP"), ("lieu_hc_psy_enfants", "Hospitalisation complète en psychiatrie, enfants et adolescents"),
             ("lieu_hdj_psy_enfants", "Hôpital de jour en psychiatrie, enfants et adolescents"),
             ("lieu_cmp_enfants", "CMP pour enfants et adolescents"), ("lieu_urgences", "Services d’urgences")]
CLASSES = [(5, 17, "De 6 à 17 ans"), (17, 24, "De 18 à 24 ans"), (24, 44, "De 25 à 44 ans"), (44, 64, "De 45 à 64 ans"),
           (64, 200, "65 ans et plus")]
FICHIER_FRANCE = "gestes_jeunes_france.csv"
FICHIER_DEPARTEMENTS = "gestes_jeunes_departements.csv"
FICHIER_DISTANCES = "gestes_jeunes_distances.csv"


def cinq(s: pd.Series) -> pd.Series:
    """Valeur masquée (2,5 tient lieu d'un effectif de 1 à 4) ou somme qui en contient une."""
    return (s % 1).round(2) == .5


def petit(s: pd.Series) -> pd.Series:
    """Effectif qui peut être inférieur à 5 (odisse.effectif_petit), la règle unique des taux de Santé publique France,
    la même que les pages (audit du 16 décembre 2026) : ni taux ni évolution. Un effectif masqué en partie (12,5, soit
    11 à 14) garde son taux."""
    from .sources.odisse import effectif_petit
    return s.map(lambda x: bool(pd.notna(x) and effectif_petit(x))).astype(bool)


def effectif_txt(n: float) -> str:
    """Effectif écrit tel qu'il peut être : « 26 », ou « 25 à 28 » quand Santé publique France en masque une part."""
    from .sources.odisse import bornes_effectif
    lo, hi = bornes_effectif(n)
    return nombre(lo) if lo == hi else f"{nombre(lo)} à {nombre(hi)}"


def p_binomial(n1: float, n0: float, q0: float, q1: float) -> float:
    """Probabilité du test binomial, la plus forte sur les effectifs possibles derrière un effectif masqué en partie
    (odisse.bornes_effectif) : une évolution n'est dite au-delà du hasard que si elle l'est quelle que soit la valeur
    masquée."""
    from .sources.odisse import bornes_effectif
    return max(stats.binomtest(a, a + b, q1 / (q0 + q1)).pvalue
               for a in sorted(set(bornes_effectif(n1))) for b in sorted(set(bornes_effectif(n0))))


def signe(x, dec=0) -> str:
    v = round(100 * x, dec)
    # signe moins typographique, jamais le trait d'union (contrôle des décisions, 14 décembre 2026)
    return ("+" if v > 0 else "−" if v < 0 else "") + nombre(abs(v) if v else 0.0, dec) + NB + "%"


def rho_txt(r) -> str:
    """Deux décimales, trois quand l'arrondi tomberait sur le seuil du site (0,299 ne s'écrit pas 0,30)."""
    dec = 3 if abs(round(abs(r), 2) - R.SEUIL_RHO) < 1e-9 and abs(abs(r) - R.SEUIL_RHO) > 1e-9 else 2
    return nombre(r, dec)


def serie_france(d: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Hôpital général, patients, filles et garçons réunis (F + M : l'erreur « H » ne comptait que les filles)."""
    m = d[(d["champ"] == "mco") & (d["unite"] == "patient")]
    if set(m["sexe"]) != {"F", "M"} or m["age"].min() != 6:
        raise ValueError(f"série de la DREES inattendue : sexes {sorted(set(m['sexe']))}, âge minimal {m['age'].min()}")
    m = m.assign(cl=pd.cut(m["age"], [a for a, _, _ in CLASSES] + [200], labels=[l for _, _, l in CLASSES]))
    t = m.groupby(["annee", "cl"], observed=True)[["nombre", "population"]].sum()
    t["taux"] = t["nombre"] / t["population"] * 1e5
    serie = {l: [(int(a), float(t.at[(a, l), "taux"]), int(t.at[(a, l), "nombre"])) for a in sorted(m["annee"].unique())]
             for _, _, l in CLASSES}
    return serie, m


def calculer(src: dict | None, ref, out: Path) -> dict | None:
    """Tout ce que montrent la question et ses fichiers ; None si une source manque."""
    if not src or "drees" not in src or "odisse" not in src:
        return None
    serie, m = serie_france(src["drees"])
    d = src["drees"]
    psy = d[(d["champ"] == "psy") & (d["unite"] == "patient")]
    psy_an = psy.groupby("annee")["nombre"].sum()
    f1317 = psy[(psy["sexe"] == "F") & psy["age"].between(13, 17)].groupby("annee")[["nombre", "population"]].sum()
    f1317_mco = m[(m["sexe"] == "F") & m["age"].between(13, 17)].groupby("annee")[["nombre", "population"]].sum()
    # départements, moins de 18 ans
    p = src["odisse"].copy()
    p["code"] = p["num_departement"].map(lambda c: c[1:] if len(c) == 3 and c.startswith("0") else c)
    j = p[~p["code"].isin(EXCLUS) & p["code"].isin(set(ref.deps["code"]))]
    if j.duplicated(["code", "annee"]).any():
        raise ValueError("Odissé : deux lignes pour un même département et une même année")
    a1 = int(j["annee"].max())
    w = j.pivot(index="code", columns="annee", values=["nombre_de_patients", "taux_brut"])
    n0, n1 = w[("nombre_de_patients", A0)], w[("nombre_de_patients", a1)]
    t0, t1 = w[("taux_brut", A0)], w[("taux_brut", a1)]
    noms = ref.deps.set_index("code")["nom"]
    dep = pd.DataFrame({"nom": [noms.get(c, c) for c in w.index], "n0": n0, "n1": n1, "t0": t0, "t1": t1})
    dep["masque"] = cinq(n0) | cinq(n1)
    dep["mesure"] = (n0 >= SEUIL) & ~petit(n0) & ~petit(n1) & n1.notna()
    dep["pop0"], dep["pop1"] = n0 / t0 * 1e5, n1 / t1 * 1e5
    dep["evol"] = dep["t1"] / dep["t0"] - 1
    dep["p"] = [p_binomial(a, b, q0, q1) if ok else np.nan
                for a, b, q0, q1, ok in zip(dep["n1"], dep["n0"], dep["pop0"], dep["pop1"], dep["mesure"])]
    me = dep[dep["mesure"]]
    dep.loc[me.index, "q"] = A.benjamini_hochberg(me["p"].to_numpy())
    dep["sens"] = np.where(~dep["mesure"], "nd", np.where(dep["q"] < .05, np.where(dep["evol"] > 0, "hausse", "baisse"),
                                                           "gris"))
    me = dep[dep["mesure"]]
    ens0, ens1 = me["n0"].sum() / me["pop0"].sum() * 1e5, me["n1"].sum() / me["pop1"].sum() * 1e5
    # dernière année : tous les départements dont le taux est publié, l'ensemble calculé comme eux
    d1 = dep[~petit(dep["n1"]) & dep["n1"].notna()]
    ens_d1 = d1["n1"].sum() / d1["pop1"].sum() * 1e5
    # croisement avec les distances médianes publiées dans la même version
    dist = pd.read_csv(Path(out) / "distances_lieux_dep.csv", sep=";", decimal=",", dtype={"code": str},
                       encoding="utf-8-sig")
    ctx = pd.read_csv(Path(out) / "contexte_dep.csv", sep=";", decimal=",", dtype={"code": str},
                      encoding="utf-8-sig").set_index("code")
    lignes = []
    for tid, lab in DISTANCES:
        dd = dist[dist["type"] == tid].set_index("code")
        if dd.empty or not dd["recensement_complet"].astype(str).eq("True").all():
            raise ValueError(f"distances {tid} absentes ou recensement incomplet")
        x = dd["distance_mediane_km"].dropna()
        k = d1.index.intersection(x.index).difference(config.DEPARTEMENTS_EXCLUS_CROISEMENTS)
        rho, pv = stats.spearmanr(x[k], d1.loc[k, "t1"])
        rp, pp, *_r, n = A.spearman_partiel_bootstrap(x[k], d1.loc[k, "t1"], ctx["densite_pop"].reindex(k), 0, None)
        lignes.append({"type": tid, "lab": lab, "n": len(k), "rho": rho, "p": pv, "rho_p": rp, "p_p": pp})
    cr = pd.DataFrame(lignes)
    cr["q"], cr["q_p"] = A.benjamini_hochberg(cr["p"].to_numpy()), A.benjamini_hochberg(cr["p_p"].to_numpy())
    cr["v"] = [R.verdict(a, b) for a, b in zip(cr["rho"], cr["q"])]
    cr["v_p"] = [R.verdict(a, b) for a, b in zip(cr["rho_p"], cr["q_p"])]
    k = d1.index.difference(config.DEPARTEMENTS_EXCLUS_CROISEMENTS)
    rho_dens = stats.spearmanr(ctx["densite_pop"].reindex(k), d1.loc[k, "t1"])
    C = {"serie": serie, "psy": psy_an, "f1317": f1317, "f1317_mco": f1317_mco, "dep": dep, "ens0": ens0, "ens1": ens1,
         "ens_d1": ens_d1, "d1": d1, "cr": cr, "rho_dens": rho_dens, "a1": a1, "dates": src.get("dates", {})}
    fichiers(C, Path(out))
    n = dep["sens"].value_counts()
    JOURNAL.controle("Hospitalisations des moins de 18 ans pour geste auto-infligé, départements mesurés",
                     f"{len(me)} mesurés, {int(n.get('hausse', 0))} en hausse et {int(n.get('baisse', 0))} en baisse "
                     f"au-delà du hasard, {int(n.get('gris', 0))} où l'écart peut tenir au hasard, {int(n.get('nd', 0))} "
                     f"non mesurés ; ensemble {nombre(ens0, 1)} puis {nombre(ens1, 1)} pour 100 000")
    return C


def fichiers(C: dict, out: Path) -> None:
    rows = [{"annee": a, "classe_age": l, "personnes": n, "taux_pour_100000": round(v, 1)} for l in C["serie"]
            for a, v, n in C["serie"][l]]
    pd.DataFrame(rows).to_csv(out / FICHIER_FRANCE, sep=";", index=False, decimal=",", encoding="utf-8-sig")
    d, a1 = C["dep"].reset_index().rename(columns={"index": "code"}), C["a1"]
    d = d.assign(**{f"jeunes_{A0}": d["n0"].where(~petit(d["n0"])), f"jeunes_{a1}": d["n1"].where(~petit(d["n1"])),
                    f"taux_{A0}": d["t0"].where(~petit(d["n0"])).round(1), f"taux_{a1}": d["t1"].where(~petit(d["n1"])).round(1),
                    "evolution": d["evol"].where(d["mesure"]).round(4), "q_bh": d["q"].round(4), "lecture": d["sens"]})
    d[["code", "nom", f"jeunes_{A0}", f"taux_{A0}", f"jeunes_{a1}", f"taux_{a1}", "evolution", "q_bh", "lecture"]].to_csv(
        out / FICHIER_DEPARTEMENTS, sep=";", index=False, decimal=",", encoding="utf-8-sig")
    C["cr"][["type", "lab", "n", "rho", "q", "v", "rho_p", "q_p", "v_p"]].round(4).to_csv(
        out / FICHIER_DISTANCES, sep=";", index=False, decimal=",", encoding="utf-8-sig")


def textes(C: dict) -> dict:
    """Textes de la question, tels que validés sur la maquette du 13 décembre 2026."""
    from .sources.gestes_jeunes import PAGES
    S, dep, cr, a1 = C["serie"], C["dep"], C["cr"], C["a1"]
    j = dict((a, v) for a, v, _ in S[CLASSES[0][2]])
    t12, tN = j[2012], j[a1]
    me = dep[dep["mesure"]]
    n = dep["sens"].value_counts()
    # toutes les classes au-delà de 24 ans qui baissent (relecture du 14 décembre 2026 : les 25 à 44 ans baissent aussi)
    baisse = [l for _, _, l in CLASSES[2:] if S[l][-1][1] < S[l][0][1]]
    liens = cr[cr["v"] != "sous le seuil"]
    liens_p = cr[cr["v_p"] != "sous le seuil"]
    ens = C["ens1"] / C["ens0"] - 1
    if baisse == [l for _, _, l in CLASSES[2:]]:
        hausse_ou_baisse = "Il a baissé chez les 25 ans et plus."
    elif baisse == [l for _, _, l in CLASSES[3:]]:
        hausse_ou_baisse = "Il a baissé chez les 45 ans et plus."
    elif baisse:
        noms = [x[0].lower() + x[1:] for x in baisse]
        hausse_ou_baisse = "Il a baissé " + ", ".join(f"chez les {x[3:] if x.startswith('de ') else x}" for x in noms) + "."
    else:
        hausse_ou_baisse = ""
    resultat = (f"En France, le taux de jeunes de 6 à 17 ans hospitalisés en hôpital général pour un geste auto-infligé est "
                f"passé de {nombre(t12)} pour 100 000 en 2012 à {nombre(tN)} en {a1}, surtout depuis 2021. "
                f"{hausse_ou_baisse} Chez les moins de 18 ans, le taux a augmenté entre {A0} et {a1} au‑delà du hasard "
                f"dans {int(n.get('hausse', 0))} des {len(me)} départements où il se mesure et "
                + ("n’a baissé au‑delà du hasard dans aucun" if not n.get("baisse", 0)
                   else f"a baissé au‑delà du hasard dans {int(n.get('baisse'))}")
                + f". Pour l’ensemble de ces départements, il est passé de {nombre(C['ens0'])} à {nombre(C['ens1'])} pour "
                  f"100 000 ({signe(ens)}).").replace("  ", " ")
    if liens.empty:
        distance = (f"En {a1}, ce taux n’est lié à aucune des {NOMBRES[len(cr)]} distances aux lieux de soins pour enfants "
                    f"au-delà du seuil retenu par le site. Le détail est dans les chiffres repliés.")
    else:
        lo, hi = liens["rho"].min(), liens["rho"].max()
        sens = "plus élevé" if hi > 0 else "plus bas"
        noms = {"lieu_cmpp": "d’un centre médico-psycho-pédagogique (CMPP)", "lieu_hc_psy_enfants": "d’un lieu d’hospitalisation complète en psychiatrie pour enfants et adolescents",
                "lieu_hdj_psy_enfants": "d’un hôpital de jour en psychiatrie pour enfants",
                "lieu_cmp_enfants": "d’un CMP pour enfants et adolescents", "lieu_urgences": "d’un service d’urgences"}
        quoi = [noms[t] for t in liens["type"]]
        quoi = quoi[0] if len(quoi) == 1 else ", ".join(quoi[:-1]) + " ou " + quoi[-1]
        egale = ("aucune des " + NOMBRES[len(cr)] + " distances n’atteint le seuil de lien retenu par le site"
                 if liens_p.empty else "restent liées : " + ", ".join(liens_p["lab"]))
        distance = (f"En {a1}, ce taux est {sens} dans les départements dont les habitants vivent plus loin {quoi} "
                    f"(corrélation{'s' if len(liens) > 1 else ''} de rang de "
                    + (f"{rho_txt(lo)} à {rho_txt(hi)}" if len(liens) > 1 else rho_txt(hi))
                    + f"). Ces départements sont aussi les moins densément peuplés : à densité de population égale, {egale}. "
                      "Le détail est dans les chiffres repliés.")
    lire_c = ("Chaque courbe donne, pour une classe d’âge, le nombre de personnes hospitalisées au moins une fois dans "
              "l’année en hôpital général pour un geste auto-infligé, rapporté à 100 000 habitants du même âge. Une "
              "personne hospitalisée plusieurs fois dans l’année est comptée une fois. La courbe en couleur est celle "
              "des 6 à 17 ans ; la valeur de la dernière année est écrite au bout de chaque courbe.")
    lire_m = (f"Chaque département est coloré selon l’évolution, de {A0} à {a1}, du nombre de moins de 18 ans hospitalisés "
              "rapporté au nombre de moins de 18 ans qui y vivent. La couleur marque une évolution plus grande que ce que "
              "le hasard des petits nombres explique, après correction des tests multiples. Un département qui comptait "
              f"moins de {SEUIL} jeunes hospitalisés en {A0}, ou dont l’effectif peut être inférieur à 5, est hachuré. "
              "Ces taux, rapportés à tous les moins de 18 ans, jeunes enfants compris, ne se comparent pas à celui de la "
              f"courbe, rapporté aux 6 à 17 ans : en {a1}, {nombre(C['ens1'])} pour l’ensemble des {len(me)} départements où "
              "elle se mesure, "
              f"{nombre(tN)} pour la France d’après la DREES.")
    p25 = C["psy"].loc[a1]
    f1, f0 = C["f1317"].loc[a1], C["f1317"].loc[2012]
    m1, m0 = C["f1317_mco"].loc[a1], C["f1317_mco"].loc[2012]
    repere = (f"**Repère, la psychiatrie.** {nombre(round(p25, -2))} personnes ont été hospitalisées en psychiatrie pour "
              f"un geste auto-infligé en France en {a1}, dont une partie l’a aussi été en hôpital général. Chez les filles "
              f"de 13 à 17 ans, le taux est passé de {nombre(f0['nombre'] / f0['population'] * 1e5)} pour 100 000 en 2012 "
              f"à {nombre(f1['nombre'] / f1['population'] * 1e5)} en {a1} en psychiatrie, et de "
              f"{nombre(m0['nombre'] / m0['population'] * 1e5)} à {nombre(m1['nombre'] / m1['population'] * 1e5)} en "
              "hôpital général. Une partie de la hausse en psychiatrie tient à un meilleur codage depuis la réforme de son "
              f"financement en 2022 ([DREES, Études et résultats n°{NB}1300, mai 2024]({PAGES['er1300']})).")
    bas = dep[dep["mesure"] & (dep["t0"] < 40)]
    savoir = ("Les chiffres par département ne comptent que l’hôpital général ; la psychiatrie, où une partie des jeunes "
              "sont hospitalisés, n’y figure pas. Une hausse peut tenir aussi à un changement d’organisation des soins ou "
              "du codage, pas seulement à plus de gestes ; le test ne mesure que le hasard des petits nombres, pas ces "
              "changements ni les variations d’une année à l’autre. 2020 est une année à part, les hospitalisations ayant baissé au "
              f"premier confinement. Dans {len(bas)} départements, le taux de {A0} était sous 40 pour 100 000 ; la hausse en "
              "pourcentage y paraît d’autant plus forte. Aucun taux n’est publié quand l’effectif peut être inférieur "
              "à 5, la règle de tous les taux de Santé publique France sur le site. Quand Santé publique France masque "
              "l’effectif d’un des deux sexes (de 1 à 4), l’évolution n’est dite au-delà du hasard que si elle l’est "
              "quelle que soit la valeur masquée.")
    return {"resultat": resultat, "distance": distance, "lire_c": lire_c, "lire_m": lire_m, "repere": repere,
            "savoir": savoir}


def precision_dossier(lignes: list[dict], code: str) -> str | None:
    """Phrase sous la ligne « Moins de 18 ans hospitalisés » du dossier complet (maquette du 13 décembre 2026) : le
    taux de A0, l'évolution du département et celle de l'ensemble des départements où elle se mesure, lus dans le
    fichier publié (FICHIER_DEPARTEMENTS). None si l'évolution ne se mesure pas dans ce département."""
    if not lignes:
        return None
    a1 = max(int(k[len("taux_"):]) for k in lignes[0] if k.startswith("taux_"))
    f = lambda x: float(str(x).replace(",", ".")) if x not in (None, "") else None  # noqa: E731
    r = next((l for l in lignes if l.get("code") == code), None)
    if not r or r.get("lecture") == "nd" or f(r.get("evolution")) is None:
        return None
    me = [l for l in lignes if l.get("lecture") != "nd" and f(l.get("evolution")) is not None]
    n0 = sum(f(l[f"jeunes_{A0}"]) for l in me)
    n1 = sum(f(l[f"jeunes_{a1}"]) for l in me)
    p0 = sum(f(l[f"jeunes_{A0}"]) / f(l[f"taux_{A0}"]) for l in me)
    p1 = sum(f(l[f"jeunes_{a1}"]) / f(l[f"taux_{a1}"]) for l in me)
    duree = a1 - A0
    mots = {5: "cinq", 6: "six", 7: "sept", 8: "huit"}.get(duree, str(duree))
    return (f"{nombre(f(r[f'taux_{A0}']), 1)} en {A0}, {signe(f(r['evolution']))} en {mots} ans, contre "
            f"{signe((n1 / p1) / (n0 / p0) - 1)} pour l’ensemble des départements où l’évolution se mesure")
