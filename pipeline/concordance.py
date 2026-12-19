"""Tableau de concordance des effectifs avec les séries publiées par la DREES.

Pour chaque profession comparable, l'effectif national du programme (personnes ayant au moins une activité dans
l'extraction du RPPS) est rapproché de la dernière valeur publiée par la DREES, avec le champ de chaque source et
l'écart attendu du seul fait de la date (croissance annuelle observée par la DREES). Par département, on compare le
classement des départements (corrélation de rang) et le rapport entre les deux effectifs. Les écarts de champ ne
sont pas corrigés, ils sont décrits, pour que chaque chiffre publié puisse être rapproché d'une source officielle."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from . import config
from .util import JOURNAL, lire_meta

MEDECINS = [x[1] for x in config.SPECIALITES_MEDECINS] + [config.MEDECIN_AUTRE[0], config.MEDECIN_INCONNU[0]]
NOTE_DEP = ("La DREES place chaque professionnel dans le département de son activité la plus récente. Ici, une "
            "personne compte dans chaque département où elle a une activité de soins avec un lieu, les activités sans "
            "soins à la population et les activités sans lieu (remplacements) sont exclues.")


def _pct(v) -> str:
    """Pourcentage signé écrit à la française, signe moins et espace insécable (« −2,8 % », relecture du
    28 novembre 2026 : « -2,8% » s'affichait sur la page Contrôles et concordance)."""
    return f"{v:+.1%}".replace("-", "−").replace(".", ",").replace("%", " %")


def _date_rpps():
    from .sources import rpps
    m = rpps.META_LUE or lire_meta(config.BRUT / "rpps_activite.txt")
    d = pd.to_datetime(m.get("maj_source") or m.get("telecharge_le"), errors="coerce", utc=True)
    return None if pd.isna(d) else d.date()


def _date_reference(motif, annee):
    """Date à laquelle la DREES mesure l'effectif de l'année indiquée."""
    if "salariees" in motif:
        return date(annee, 12, 31)       # postes au 31 décembre
    if "liberales" in motif:
        return date(annee, 7, 1)         # activité au cours de l'année, milieu d'année par convention
    return date(annee, 1, 1)


def _profs(profs):
    return MEDECINS if profs == ["medecins"] else profs


def _explication(motif, annee, jour, attendu, champ=""):
    """Phrase qui explique l'écart, complétée par la précision de champ propre à la ligne s'il y en a une."""
    base = _explication_base(motif, annee, jour, attendu)
    # la précision est ce qui suit le champ commun des séries tirées du RPPS (config._RPPS)
    precision = champ[len(config._RPPS):].lstrip(", ") if champ.startswith(config._RPPS) else ""
    return base + (f" Écart de définition, {precision}." if precision else "")


def _explication_base(motif, annee, jour, attendu):
    if "adeli" in motif:
        return (f"Champs différents. La DREES compte les inscrits au répertoire ADELI, actifs de moins de 62 ans, au "
                f"1er janvier {annee}, dernière année publiée avant le passage au RPPS. Ici, toutes les personnes ayant "
                f"au moins une activité au RPPS le {jour:%d/%m/%Y}, sans limite d'âge.")
    if "liberales" in motif:
        return ("Champs différents. La DREES compte les infirmières libérales ayant eu une activité remboursée dans "
                "l'année. Ici, toutes les personnes ayant au moins une activité libérale déclarée au RPPS, active ou "
                "non, remplaçantes comprises.")
    if "salariees" in motif:
        return ("Champs différents. La DREES compte les postes principaux d'infirmière salariée déclarés par les "
                "employeurs. Le RPPS sous-enregistre les infirmières salariées, en particulier à l'hôpital, la DREES "
                "juge d'ailleurs ce répertoire encore insuffisant pour décrire les infirmières.")
    n = f"{attendu:,.0f}".replace(",", "\u00a0")
    return (f"Même répertoire. La DREES compte les actifs au 1er janvier {annee}, l'extraction utilisée ici date du "
            f"{jour:%d/%m/%Y}. À la croissance annuelle observée par la DREES, on attendrait environ {n} à cette date.")


def limite_psychologues(t: pd.DataFrame) -> None:
    """Texte de la limite des psychologues écrit avec les écarts calculés (concordance_effectifs.csv), au dernier chiffre
    de la DREES et à sa tendance prolongée, pour qu'il suive d'une année à l'autre sans être recopié (demande du 30
    octobre 2026, audit externe, la note disait « un peu en dessous » d'un chiffre que l'on dépassait de 5,4 %)."""
    from .lecture import nombre
    x = t[t["professions"].str.split(" + ", regex=False).apply(lambda p: p == ["psychologue"])] if len(t) else t
    if x.empty:
        return
    x = x.iloc[0]

    def sens(e, court=False):
        """« supérieur de 5,4 % » (suivi de « au ») ou « 5,4 % au-dessus de » (forme courte)."""
        if pd.isna(e):
            return None
        if abs(e) < .0005:
            return "égal à" if court else "égal"
        v = f"{nombre(abs(e) * 100, 1)} %"
        if court:
            return f"{v} {'au-dessus' if e > 0 else 'en dessous'} de"
        return f"{'supérieur' if e > 0 else 'inférieur'} de {v}"

    a, e, t_ = x["annee_drees"], sens(x["ecart"]), sens(x["ecart_a_l_attendu"])
    champ = str(x.get("champ_drees") or "").replace("Adeli", "ADELI")
    # date de la bascule relue sur la page de l'Agence du numérique en santé le 17 décembre 2026 (config.SRC_ANS_BASCULE)
    config.LIMITES["prof:psychologue"] = dict(config.LIMITES["prof:psychologue"], texte=(
        "Les psychologues inscrits au répertoire ADELI sont passés au RPPS le 3 juin 2024 (Agence du numérique en "
        "santé, « Bascule des professionnels ADELI dans le RPPS »). Leur nombre est "
        f"{e} au dernier chiffre publié par la DREES ({a}{', ' + champ if champ else ''})"
        + (f" et {t_} à sa tendance prolongée jusqu'à la date de l'extraction" if t_ else "")
        + ". Les deux comptages ne portent pas sur le même champ, l'écart est détaillé dans la page méthode."))
    ec, tc = sens(x["ecart"], True), sens(x["ecart_a_l_attendu"], True)
    config.LIMITES_COURT["prof:psychologue"] = (
        f"Les psychologues sont passés d'ADELI au RPPS le 3 juin 2024, leur nombre est {ec} celui de la DREES "
        f"({a})" + (f" et {tc} sa tendance prolongée" if tc else "") + ".")


def calculer(agg, drees):
    """Renvoie {"concordance_effectifs": ..., "concordance_effectifs_dep": ...} (tables vides sans la source)."""
    if drees is None or drees.empty:
        return {}
    jour = _date_rpps() or date.today()
    nat = agg.national
    dep = agg.effectifs["dep"]
    lignes, lignes_dep = [], []
    for motif, spec, mode, profs, libelle, champ in config.DREES_DEMOGRAPHIE:
        d = drees[(drees["motif"] == motif) & (drees["spec"] == (spec or "")) & drees["effectif"].notna()]
        fr = d[d["niveau"] == "france"].sort_values("annee")
        if fr.empty:
            continue
        p = _profs(profs)
        nous = int(nat.loc[nat["prof"].isin(p) & (nat["mode"] == mode), "n"].sum())
        a, v = int(fr["annee"].iloc[-1]), float(fr["effectif"].iloc[-1])
        croissance = fr["effectif"].iloc[-1] / fr["effectif"].iloc[-2] - 1 if len(fr) >= 2 else np.nan
        ans = (jour - _date_reference(motif, a)).days / 365.25
        attendu = v * (1 + croissance) ** ans if pd.notna(croissance) else np.nan
        lignes.append({"libelle": libelle, "professions": " + ".join(profs), "mode": mode, "nous": nous,
                       "date_rpps": jour.isoformat(), "drees": int(v), "annee_drees": a, "champ_drees": champ,
                       "ecart": nous / v - 1, "croissance_annuelle_drees": croissance,
                       "attendu_a_la_date": attendu, "ecart_a_l_attendu": nous / attendu - 1 if attendu else np.nan,
                       "explication": _explication(motif, a, jour, attendu, champ),
                       "fichier_drees": fr["titre"].iloc[-1], "source": config.DREES_DEMOGRAPHIE_PAGE})
        # départements, dernière année publiée
        dd = d[(d["niveau"] == "dep") & (d["annee"] == a)].set_index("code")["effectif"]
        nd = dep[dep["prof"].isin(p) & (dep["mode"] == mode)].groupby("code")["n"].sum()
        j = pd.concat([dd.rename("drees"), nd.rename("nous")], axis=1, join="inner").dropna()
        j = j[j["drees"] > 0]
        if len(j) >= 10:
            r = j["nous"] / j["drees"]
            lignes_dep.append({"libelle": libelle, "mode": mode, "annee_drees": a, "departements": len(j),
                               "rang_spearman": spearmanr(j["nous"], j["drees"]).statistic,
                               "rapport_median": r.median(), "rapport_p10": r.quantile(.1),
                               "rapport_p90": r.quantile(.9), "rapport_min": r.min(), "dep_min": r.idxmin(),
                               "rapport_max": r.max(), "dep_max": r.idxmax(), "note": NOTE_DEP})
    t = pd.DataFrame(lignes)
    td = pd.DataFrame(lignes_dep)
    limite_psychologues(t)
    for _, x in t.iterrows():
        dd = td[td["libelle"] == x["libelle"]]
        rang = f", rang des départements {dd['rang_spearman'].iloc[0]:.3f}" if len(dd) else ""
        attendu = (f", écart à la tendance {_pct(x['ecart_a_l_attendu'])}"
                   if "rpps" in x["fichier_drees"].lower() and pd.notna(x["ecart_a_l_attendu"]) else "")
        JOURNAL.controle(f"Concordance avec la DREES, {x['libelle'].lower()}",
                         f"{x['nous']} ici, {x['drees']} pour la DREES ({x['annee_drees']}), écart {_pct(x['ecart'])}"
                         f"{attendu}{rang}")
    return {"concordance_effectifs": t, "concordance_effectifs_dep": td}
