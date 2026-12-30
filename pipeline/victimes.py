"""Victimes de violences enregistrées par la police et la gendarmerie, et lieux d'aide aux victimes (lot SSMSI,
maquette validée le 18 décembre 2026 sur captures, prototypes/ssmsi_2026-12-18/ : calculs.py, epci.py, lieux_aide.py ;
audits docs/audit_ssmsi_2026-12-17_grille.md et docs/audit_ssmsi_2026-12-17_inedits.md).

Ce module calcule une fois tout ce que montrent le catalogue, la page de domaine, la page de thème Victimologie et le
dossier complet :
- région et département, 2016 à la dernière année : valeurs publiées par le SSMSI, taux = victimes / population de la
  base du SSMSI (la même que ses taux), pour 1 000 habitants ;
- part des victimes de violences physiques intrafamiliales parmi les victimes de violences physiques (même unité de
  compte, la victime ; la somme des deux est le total des violences physiques d'après la documentation du SSMSI) ;
- intercommunalité, dernière année, estimation (décisions de l'auteur du 18 décembre 2026) : somme des communes
  diffusées et, pour chaque commune non diffusée, la moyenne publiée des communes non diffusées de son département ; la
  valeur n'est montrée que si la part estimée ne dépasse pas SEUIL_ESTIME, repère et position calculés sur les seules
  intercommunalités montrées ; la somme des communes d'un département égale sa valeur publiée (contrôle exact) ; aucune
  valeur communale n'est jamais montrée ni écrite ;
- distance au lieu d'aide aux victimes recensé le plus proche (annuaire de la DILA), chaque lieu placé au centre de
  population de sa commune, par la fonction des structures de soins (lieux.distances, lieux.resumer_distances).

Mayotte reste hors des positions (taux surestimés, population de 2017) et des croisements
(config.DEPARTEMENTS_EXCLUS_CROISEMENTS), mais comptée dans l'ensemble des départements. Les indicateurs sont marqués
sensibles au catalogue (pipeline/themes_indicateurs.csv) : jamais proposés d'office avec la santé mentale.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .lecture import date_longue, nombre
from .util import JOURNAL

SEUIL_ESTIME = config.VICTIMES_SEUIL_ESTIME   # au-delà, une intercommunalité n'est pas montrée (décision du 18 décembre 2026)
AN0 = 2016
CLES = ("intra", "hors", "sex")
IDS = {"intra": "vict_violences_intrafamiliales", "hors": "vict_violences_hors_famille", "sex": "vict_violences_sexuelles"}
PART = "vict_part_intrafamiliales"
AIDE = {"part_plus_20_km": "aide_victimes_plus_20_km", "part_plus_30_km": "aide_victimes_plus_30_km"}
MAYOTTE = {"dep": "976", "reg": "06"}
ARTICLES = {"Guadeloupe": "la ", "Martinique": "la ", "Guyane": "la ", "La Réunion": "", "Mayotte": ""}
UNITE = "pour 1 000 habitants"
LIBELLES = {
    "intra": "Victimes de violences physiques intrafamiliales enregistrées",
    "hors": "Victimes de violences physiques hors cadre familial enregistrées",
    "sex": "Victimes de violences sexuelles enregistrées",
    "part": "Part des victimes de violences intrafamiliales parmi les victimes de violences physiques enregistrées",
    "part_plus_20_km": "Part des habitants à plus de 20 km d’un lieu d’aide aux victimes recensé",
    "part_plus_30_km": "Part des habitants à plus de 30 km d’un lieu d’aide aux victimes recensé",
}
EXPLICATIONS = {
    "intra": ("Personnes victimes de violences physiques commises au sein de la famille (conjoint, ancien conjoint, "
              "parent, enfant, autre membre de la famille), enregistrées par la police et la gendarmerie dans "
              "l’année, rapportées aux habitants, au lieu où les faits ont été commis."),
    "hors": ("Personnes victimes de violences physiques commises hors du cadre familial, enregistrées par la police et la "
             "gendarmerie dans l’année, rapportées aux habitants, au lieu où les faits ont été commis."),
    "sex": ("Personnes victimes de violences sexuelles (viols, tentatives, autres agressions et atteintes sexuelles), "
            "enregistrées par la police et la gendarmerie dans l’année, rapportées aux habitants, au lieu où les faits "
            "ont été commis."),
    "part": ("Victimes de violences physiques intrafamiliales rapportées à l’ensemble des victimes de violences "
             "physiques enregistrées, intrafamiliales et hors cadre familial, qui ont la même unité de compte."),
    "part_plus_20_km": ("Habitants dont la commune est à plus de 20 km, à vol d’oiseau, de la commune du lieu d’aide aux "
                        "victimes le plus proche recensé par l’annuaire de l’administration : bureau d’aide aux victimes "
                        "d’un tribunal judiciaire, CIDFF ou association d’aide aux victimes."),
    "part_plus_30_km": ("Habitants dont la commune est à plus de 30 km, à vol d’oiseau, de la commune du lieu d’aide aux "
                        "victimes le plus proche recensé par l’annuaire de l’administration : bureau d’aide aux victimes "
                        "d’un tribunal judiciaire, CIDFF ou association d’aide aux victimes."),
}
GROUPES = {"vict": "Violences enregistrées", "aide": "Aide aux victimes"}
# noms des sources au journal, les mêmes que les modules qui les lisent (une seule date par source)
from .sources.aide_victimes import SOURCE as SOURCE_DILA  # noqa: E402
from .sources.ssmsi import SOURCE as SOURCE_SSMSI  # noqa: E402
# texte de la valeur d'une intercommunalité qui n'est pas montrée (maquette du 18 décembre 2026, dossier d'Issoudun)
RAISON_ESTIME = (f"non diffusé\u202f: estimation trop large, plus de {int(SEUIL_ESTIME * 100)}\u202f% des victimes dans des "
                 "communes que le SSMSI ne diffuse pas")
RAISON_HORS_EPCI = "non diffusé\u202f: commune sans intercommunalité"
FICHIER_VICTIMES = "victimes_enregistrees.csv"
FICHIER_LIEUX = "lieux_aide_victimes.csv"
FICHIER_DISTANCES = "distances_aide_victimes.csv"
# arrondissements municipaux rapportés à leur commune (annuaire) ; écartés de la base communale, où leur commune figure
ARR = {"751": "75056", "693": "69123", "132": "13055"}


def taux(n, pop):
    return 1000 * n / pop


# ---------------------------------------------------------------- départements et régions
def series(src: dict) -> pd.DataFrame:
    """Région et département, toutes les années : niveau, code, annee, cle, nombre, pop, taux ; plus la part des
    violences intrafamiliales (cle « part », en %), même année, même territoire."""
    out = []
    for niv in ("dep", "reg"):
        d = src[niv].copy()
        if d.duplicated(["code", "annee", "cle"]).any():
            raise ValueError(f"SSMSI {niv} : deux lignes pour un même territoire, une même année et un même indicateur")
        d["taux"] = taux(d["nombre"], d["pop"])
        w = d.pivot_table(index=["code", "annee"], columns="cle", values="nombre", aggfunc="first")
        p = (100 * w["intra"] / (w["intra"] + w["hors"])).rename("taux").reset_index()
        p = p.assign(cle="part", nombre=w["intra"].to_numpy(), pop=(w["intra"] + w["hors"]).to_numpy())
        out.append(pd.concat([d, p], ignore_index=True).assign(niveau=niv))
    return pd.concat(out, ignore_index=True)[["niveau", "code", "annee", "cle", "nombre", "pop", "taux"]]


def france(S: pd.DataFrame) -> pd.DataFrame:
    """Somme des départements par année (jamais un repère, partie 5 des règles du projet) : annee, cle, nombre, pop,
    taux ; la part sur les sommes des deux violences physiques."""
    d = S[(S["niveau"] == "dep") & (S["cle"] != "part")]
    f = d.groupby(["annee", "cle"])[["nombre", "pop"]].sum().reset_index()
    f["taux"] = taux(f["nombre"], f["pop"])
    w = f.pivot(index="annee", columns="cle", values="nombre")
    p = pd.DataFrame({"annee": w.index, "cle": "part", "nombre": w["intra"].to_numpy(),
                      "pop": (w["intra"] + w["hors"]).to_numpy()})
    p["taux"] = 100 * p["nombre"] / p["pop"]
    return pd.concat([f, p], ignore_index=True)


def ensemble(S: pd.DataFrame, niv: str, cle: str, an: int) -> float:
    """Ensemble des territoires du niveau, calculé comme eux (total des victimes sur total des habitants ; pour la
    part, total des intrafamiliales sur total des violences physiques), Mayotte comprise."""
    d = S[(S["niveau"] == niv) & (S["annee"] == an) & (S["cle"] == cle)]
    return float((100 if cle == "part" else 1000) * d["nombre"].sum() / d["pop"].sum())


# ---------------------------------------------------------------- intercommunalités, estimation
def _arrondissement(c: pd.Series) -> pd.Series:
    """Arrondissements municipaux de Paris, Lyon et Marseille : leur commune figure déjà dans la base communale."""
    return ((c.str.startswith("751") & (c != "75056")) | c.str.match(r"^6938\d$")
            | c.str[:5].between("13201", "13216"))


def estimer_epci(com: pd.DataFrame, ref, dep_publie: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Estimation par intercommunalité d'une année de la base communale (ssmsi.lire_communes). Renvoie (table : epci,
    cle, n, n_est, pop, taux, part_estimee, montre ; contrôle des départements). dep_publie : la base départementale
    de la même année (code, cle, nombre)."""
    d = com[~_arrondissement(com["code"])].copy()
    d["n"] = d["nombre"].where(d["diffuse"], d["moyenne_non_diffusees"]).fillna(0.0)
    d["n_est"] = d["n"].where(~d["diffuse"], 0.0)
    rat = ref.communes.set_index("code")
    code = d["code"].where(d["code"].isin(rat.index), d["code"].map(ref.anciens))
    d["epci"], d["dep"] = code.map(rat["epci"]), code.map(rat["dep"])
    sans = sorted(d.loc[d["epci"].isna(), "code"].unique())
    une = d.drop_duplicates("code")
    pop_epci = une.groupby("epci")["pop"].sum()
    g = d.groupby(["epci", "cle"])[["n", "n_est"]].sum().reset_index()
    g["pop"] = g["epci"].map(pop_epci).astype(float)
    g = g[g["pop"] > 0].copy()
    g["taux"] = taux(g["n"], g["pop"])
    g["part_estimee"] = np.where(g["n"] > 0, g["n_est"] / g["n"].where(g["n"] > 0, 1), 0.0)
    g["montre"] = g["part_estimee"] <= SEUIL_ESTIME
    # contrôle exact : la somme des communes d'un département, estimations comprises, égale sa valeur publiée
    somme = d.groupby(["dep", "cle"])["n"].sum()
    pub = dep_publie.set_index(["code", "cle"])["nombre"]
    k = somme.index.intersection(pub.index)
    ecart = (somme.reindex(k) - pub.reindex(k)).abs()
    # écart de l'ordre du cent-millième de victime : la moyenne des communes non diffusées est publiée arrondie ; la
    # somme, arrondie à l'unité, doit retrouver chaque valeur publiée
    egaux = bool((somme.reindex(k).round() == pub.reindex(k)).all())
    ctl = {"ecart_max": float(ecart.max()) if len(ecart) else None, "paires": int(len(k)),
           "departements": int(k.get_level_values(0).nunique()), "egaux": egaux,
           "manquants": sorted({x for x in pub.index if x not in somme.index}), "communes_sans_epci": sans}
    return g.reset_index(drop=True), ctl


# ---------------------------------------------------------------- lieux d'aide aux victimes
def placer_lieux(L: pd.DataFrame, ref, centres: dict) -> tuple[pd.DataFrame, list, list]:
    """Lieux de l'annuaire placés au centre de population de leur commune. Renvoie (lieux placés : id, sous_type, nom,
    com, dep, lon, lat ; doublons ; non placés). Un même lieu inscrit deux fois (même type, même nom, même commune)
    n'est compté qu'une fois ; un arrondissement municipal est rapporté à sa commune."""
    codes = set(ref.communes["code"])
    dep = ref.communes.set_index("code")["dep"]
    vus, doublons, lignes, perdus = set(), [], [], []
    for x in L.itertuples(index=False):
        k = (x.type, str(x.nom).strip().lower(), x.code_insee_commune)
        if k in vus:
            doublons.append((x.type, x.nom))
            continue
        vus.add(k)
        c = str(x.code_insee_commune or "")
        if c and c not in codes and c[:3] in ARR and ARR[c[:3]] in codes:
            c = ARR[c[:3]]
        if not c or c not in codes or c not in centres:
            perdus.append((x.type, c))
            continue
        lignes.append({"id": x.id, "type": "aide_victimes", "sous_type": x.type, "nom": x.nom, "com": c,
                       "dep": dep[c], "lon": centres[c][0], "lat": centres[c][1]})
    return pd.DataFrame(lignes), doublons, perdus


def distances_aide(P: pd.DataFrame, ref, centres: dict) -> dict:
    """{niveau: DataFrame code, distance_mediane_km, part_plus_20_km, part_plus_30_km} pour epci, dep, reg et fr."""
    from . import lieux
    dist = lieux.distances(P, ref, centres)
    res = lieux.resumer_distances(dist, ref)
    return {niv: df.drop(columns="type").set_index("code") for niv, df in res.items()}


# ---------------------------------------------------------------- tout
def calculer(ssmsi: dict | None, aide: dict | None, ref, centres: dict | None = None) -> dict | None:
    """Indicateurs du catalogue (contexte par niveau et définitions) et tables des pages. None si le SSMSI manque ;
    sans l'annuaire, les indicateurs de victimes restent, sans les distances."""
    if not ssmsi:
        return None
    from .sources import ssmsi as SS
    S = series(ssmsi)
    an = int(S["annee"].max())
    F = france(S)
    ctx = {niv: pd.DataFrame(index=pd.Index(base["code"], name="code"))
           for niv, base in (("epci", ref.epci), ("dep", ref.deps), ("reg", ref.regs))}
    defs, ensembles, hors_pos, non_publies, notes = [], {}, {}, {}, {}
    # -- région et département
    for niv in ("dep", "reg"):
        d = S[(S["niveau"] == niv) & (S["annee"] == an)].set_index("code")
        for cle in CLES + ("part",):
            ident = IDS.get(cle, PART)
            v = d[d["cle"] == cle]["taux"]
            ctx[niv][ident] = v.reindex(ctx[niv].index)
            ensembles.setdefault(ident, {})[niv] = {"valeur": ensemble(S, niv, cle, an), "hors": []}
            hors_pos.setdefault(ident, {})[niv] = [MAYOTTE[niv]]
    # -- intercommunalités, estimation
    controle = None
    try:
        com = SS.lire_communes(an, ssmsi.get("fichier_communes"))
        E, controle = estimer_epci(com, ref, ssmsi["dep"][ssmsi["dep"]["annee"] == an])
        del com
    except Exception as e:  # noqa: BLE001
        E = None
        JOURNAL.note(SOURCE_SSMSI + ", base communale", "erreur", str(e)[:300])
    if E is not None and controle and (not controle["egaux"] or controle["ecart_max"] is None
                                        or controle["ecart_max"] > 0.01 or controle["manquants"]):
        JOURNAL.note(SOURCE_SSMSI + ", estimation par intercommunalité", "erreur",
                     f"somme des communes différente de la valeur publiée du département (écart maximal "
                     f"{controle['ecart_max']}, départements sans commune {controle['manquants'][:5]}) : aucune valeur "
                     "par intercommunalité")
        E = None
    epci_dep = ref.epci.set_index("code")["dep"] if "dep" in ref.epci else pd.Series(dtype=str)
    if E is not None:
        connus = set(ctx["epci"].index)
        for cle in CLES:
            ident = IDS[cle]
            e = E[(E["cle"] == cle) & E["epci"].isin(connus)].set_index("epci")
            hors_epci = [c for c in e.index if str(c).startswith("C")]
            vu = e["montre"] & ~e.index.isin(hors_epci)
            ctx["epci"][ident] = e["taux"].where(vu).reindex(ctx["epci"].index)
            ok = e[vu]
            ensembles[ident]["epci"] = {"valeur": float(taux(ok["n"].sum(), ok["pop"].sum())),
                                        "hors": sorted(set(ctx["epci"].index) - set(ok.index))}
            non_publies.setdefault(ident, {})["epci"] = {c: (RAISON_HORS_EPCI if c in hors_epci else RAISON_ESTIME)
                                                         for c in e.index[~vu]}
            notes.setdefault(ident, {})["epci"] = {c: f"dont {nombre(100 * p, 0)}\u202f% estimés"
                                                   for c, p in ok["part_estimee"].items()}
            hors_pos[ident]["epci"] = sorted(c for c in ok.index if epci_dep.get(c) == MAYOTTE["dep"])
        n_m = {c: int(((E["cle"] == c) & E["montre"] & ~E["epci"].astype(str).str.startswith("C")).sum()) for c in CLES}
        JOURNAL.controle("SSMSI, victimes par intercommunalité, somme des communes égale à la valeur publiée de chaque "
                         "département", f"les {len(CLES)} indicateurs dans chacun des {controle['departements']} "
                         f"départements, écart maximal {controle['ecart_max']:.6f} victime ; "
                         + (f"{nombre(len(controle['communes_sans_epci']))} commune"
                            f"{'s' if len(controle['communes_sans_epci']) > 1 else ''} sans intercommunalité"
                            if controle['communes_sans_epci'] else "chaque commune rattachée à une intercommunalité"))
        JOURNAL.controle(f"SSMSI, intercommunalités montrées (part estimée d'au plus {int(SEUIL_ESTIME * 100)} %), {an}",
                         ", ".join(f"{n_m[c]} pour les {LIBELLES[c][len('Victimes de '):].replace(' enregistrées', '')}"
                                   for c in CLES))
    # -- lieux d'aide aux victimes
    P, resume, doublons, perdus = None, None, [], []
    if aide and centres:
        P, doublons, perdus = placer_lieux(aide["lieux"], ref, centres)
        resume = distances_aide(P, ref, centres)
        fr = resume["fr"].loc["FR"]
        for col, ident in AIDE.items():
            for niv in ("epci", "dep", "reg"):
                ctx[niv][ident] = (100 * resume[niv][col]).reindex(ctx[niv].index)
                # repère : tous les habitants réunis, calculé comme chaque territoire (le même à chaque niveau)
                ensembles.setdefault(ident, {})[niv] = {"valeur": float(100 * fr[col]), "hors": []}
            hors_pos[ident] = {"epci": sorted(c for c in ctx["epci"].index if str(c).startswith("C"))}
        JOURNAL.controle("DILA, lieux d'aide aux victimes placés au centre de population de leur commune",
                         f"{len(P)} placés sur {len(aide['lieux'])} fiches, {len(doublons)} en double, {len(perdus)} "
                         f"hors du référentiel (collectivités d'outre-mer) ; France, {nombre(100 * fr['part_plus_20_km'], 1)}\u202f% "
                         f"des habitants à plus de 20 km")
    # -- définitions du catalogue
    date_ssmsi = (ssmsi.get("dates") or {}).get("dep", "")
    for cle in CLES + ("part",):
        ident = IDS.get(cle, PART)
        defs.append(_definition(ident, LIBELLES[cle], "%" if cle == "part" else UNITE,
                                EXPLICATIONS[cle] + f" Année {an}.", SOURCE_SSMSI, GROUPES["vict"], an, date_ssmsi,
                                ensembles[ident], hors_pos.get(ident), non_publies.get(ident), notes.get(ident)))
    if resume is not None:
        for col, ident in AIDE.items():
            defs.append(_definition(ident, LIBELLES[col], "%", EXPLICATIONS[col] + f" Annuaire lu le {date_longue(aide['date'])}.",
                                    SOURCE_DILA, GROUPES["aide"], aide["date"][:4], aide["date"], ensembles[ident],
                                    hors_pos.get(ident), None, None))
    JOURNAL.controle(f"SSMSI, victimes enregistrées, France (somme des départements), {AN0} et {an}",
                     " ; ".join(f"{LIBELLES[c][0].lower() + LIBELLES[c][1:]} : {nombre(_n(F, AN0, c))} puis "
                                f"{nombre(_n(F, an, c))}" for c in CLES))
    return {"contexte": ctx, "defs": defs, "series": S, "france": F, "an": an, "epci": E, "controle_epci": controle,
            "lieux": P, "distances": resume, "doublons": doublons, "non_places": perdus,
            "dates": {"ssmsi": date_ssmsi, "dila": (aide or {}).get("date", "")}}


def _n(F, an, cle):
    return int(F[(F["annee"] == an) & (F["cle"] == cle)]["nombre"].iloc[0])


def _definition(ident, lib, unite, expl, source, groupe, annee, date, ens, hors_pos, non_publies, notes) -> dict:
    # Licence Ouverte 1.0 pour l'annuaire de la DILA (« fr-lo » sur data.gouv.fr, lu le 18 décembre 2026)
    d = {"id": ident, "libelle": lib, "unite": unite, "explication": expl, "source": source, "famille": "",
         "licence": "Licence Ouverte 1.0" if source == SOURCE_DILA else "Licence Ouverte 2.0", "niveau_origine": "epci" if ident in AIDE.values() else "dep",
         "annee": str(annee), "groupe": groupe, "date_source": date, "ensemble": ens}
    if hors_pos:
        d["hors_positions"] = {k: v for k, v in hors_pos.items() if v}
    if non_publies:
        d["non_publies"] = {k: v for k, v in non_publies.items() if v}
    if notes:
        d["notes"] = notes
        d["positions_parmi"] = {"epci": "montrées"}
    return d


# ---------------------------------------------------------------- fichiers publiés
def ecrire(V: dict | None, ref, out: Path) -> None:
    """Fichiers de la version : victimes par territoire (région et département de 2016 à la dernière année, France en
    somme des départements, intercommunalités de la dernière année avec leur part estimée, valeur vide quand elle n'est
    pas montrée ; jamais une commune), lieux d'aide placés et distances."""
    if not V:
        return
    S, an = V["series"], V["an"]
    noms = {"dep": ref.deps.set_index("code")["nom"], "reg": ref.regs.set_index("code")["nom"],
            "epci": ref.epci.set_index("code")["nom"]}
    lignes = []
    for x in S.itertuples(index=False):
        lignes.append({"niveau": x.niveau, "code": x.code, "nom": noms[x.niveau].get(x.code, ""), "annee": x.annee,
                       "indicateur": IDS.get(x.cle, PART), "victimes": x.nombre, "denominateur": x.pop,
                       "valeur": round(float(x.taux), 4), "part_estimee": None})
    for x in V["france"].itertuples(index=False):
        lignes.append({"niveau": "fr", "code": "FR", "nom": "France, somme des départements", "annee": x.annee,
                       "indicateur": IDS.get(x.cle, PART), "victimes": x.nombre, "denominateur": x.pop,
                       "valeur": round(float(x.taux), 4), "part_estimee": None})
    E = V.get("epci")
    if E is not None:
        for x in E.itertuples(index=False):
            vu = bool(x.montre) and not str(x.epci).startswith("C")
            lignes.append({"niveau": "epci", "code": x.epci, "nom": noms["epci"].get(x.epci, ""), "annee": an,
                           "indicateur": IDS[x.cle], "victimes": round(float(x.n), 1) if vu else None,
                           "denominateur": x.pop, "valeur": round(float(x.taux), 4) if vu else None,
                           "part_estimee": round(float(x.part_estimee), 4)})
    pd.DataFrame(lignes).to_csv(out / FICHIER_VICTIMES, sep=";", index=False, decimal=",", encoding="utf-8-sig")
    P = V.get("lieux")
    if P is not None and len(P):
        nc = ref.communes.set_index("code")["nom"]
        P.assign(commune=P["com"].map(nc), date_annuaire=V["dates"]["dila"])[
            ["sous_type", "nom", "com", "commune", "dep", "date_annuaire"]].rename(
            columns={"sous_type": "type", "com": "code_commune"}).to_csv(
            out / FICHIER_LIEUX, sep=";", index=False, encoding="utf-8-sig")
    R = V.get("distances")
    if R:
        t = pd.concat([df.reset_index().assign(niveau=niv) for niv, df in R.items()], ignore_index=True)
        t[["niveau", "code", "distance_mediane_km", "part_plus_20_km", "part_plus_30_km"]].round(4).to_csv(
            out / FICHIER_DISTANCES, sep=";", index=False, decimal=",", encoding="utf-8-sig")


# ---------------------------------------------------------------- textes et questions des pages (maquette validée)
# Textes de la maquette du 18 décembre 2026 (prototypes/ssmsi_2026-12-18/maquette.py), lus sous chaque figure : les
# limites 1, 2 et 4 de la grille d'audit restent visibles, jamais repliées.
NB, NBSP = "\u202f", "\u00a0"
LIMITE_PLAINTE = ("Ces chiffres comptent les victimes enregistrées par la police et la gendarmerie, pas les violences "
                  "subies : ils dépendent du dépôt de plainte, qui varie selon les violences (d’après les enquêtes Cadre "
                  "de vie et sécurité, en moyenne de 2011 à 2018, 12\u202f% des victimes de violences sexuelles hors "
                  "ménage portent plainte). Les faits sont comptés là où ils ont eu lieu, l’année où ils sont "
                  "enregistrés : un territoire qui reçoit beaucoup de visiteurs, ville centre ou lieu touristique, a "
                  "des taux plus hauts que ses seuls habitants ne le feraient.")
POP_NOTE = ("Les taux de 2023 à {an} sont calculés sur la population de 2023 ; ceux de Mayotte, sur sa population de "
            "2017 pour toutes les années, ce qui les surestime.")
REVISION = ("Les deux séries de violences physiques ont été refondues par le SSMSI en juillet 2025, de 2016 à 2024, pour "
            "inclure les mineurs de moins de 15 ans : elles ne se comparent pas aux chiffres publiés avant.")
LIMITE_AIDE = ("Distance à vol d’oiseau depuis le centre de population de chaque commune jusqu’à la commune du lieu "
               "d’aide le plus proche : les habitants de la commune d’un lieu comptent à moins d’un kilomètre. "
               "L’annuaire recense mal les associations d’aide aux victimes et ignore les permanences ; les bureaux "
               "d’aide aux victimes siègent dans les tribunaux judiciaires et suivent la carte judiciaire.")
NOTE_ESTIMATION = ("Les victimes par intercommunalité sont estimées : aux communes que le SSMSI ne diffuse pas, on prête "
                   "la moyenne publiée des communes non diffusées de leur département. La valeur n’est montrée que si "
                   "cette part estimée ne dépasse pas {seuil}\u202f% ; la somme des communes d’un département, estimations "
                   "comprises, égale sa valeur publiée. Le repère et la position portent sur les seules "
                   "intercommunalités montrées, surtout urbaines. Les faits sont comptés là où ils ont eu lieu : une "
                   "ville centre ou un lieu touristique a des taux plus hauts que ses seuls habitants ne le feraient. "
                   "Source : SSMSI, base communale, {mois}.")
TYPES_AIDE = {"bav": ("bureau d’aide aux victimes", "bureaux d’aide aux victimes"), "cidf": ("lieu de CIDFF", "lieux de CIDFF"),
              "aav": ("association d’aide aux victimes", "associations d’aide aux victimes")}


def _mois(iso: str | None) -> str:
    """« juillet 2026 » pour « 2026-07-09 »."""
    from .affichage import MOIS
    if not iso or len(iso) < 7:
        return ""
    return f"{MOIS[int(iso[5:7]) - 1]} {iso[:4]}"


def _f(x, g="taux") -> str:
    from .affichage import nombre as nb
    return nb(x, g)


def lire(dernier: Path) -> dict | None:
    """Les fichiers de la version (écrits par ecrire) relus pour les pages : séries, lieux, distances, dates."""
    from .affichage import dates_sources
    f = Path(dernier) / FICHIER_VICTIMES
    if not f.exists():
        return None
    t = pd.read_csv(f, sep=";", decimal=",", dtype={"code": str}, encoding="utf-8-sig")
    lieux = Path(dernier) / FICHIER_LIEUX
    dist = Path(dernier) / FICHIER_DISTANCES
    ds = dates_sources(Path(dernier))
    return {"t": t, "an": int(t["annee"].max()),
            "lieux": pd.read_csv(lieux, sep=";", dtype=str, encoding="utf-8-sig") if lieux.exists() else None,
            "dist": pd.read_csv(dist, sep=";", decimal=",", dtype={"code": str}, encoding="utf-8-sig") if dist.exists() else None,
            "date_ssmsi": ds.get(SOURCE_SSMSI), "date_dila": ds.get(SOURCE_DILA)}


def textes(L: dict) -> dict:
    """Sources, limites et ligne d'aide, écrites une fois pour la page de domaine, la page Victimologie et le dossier."""
    from . import aide
    from .affichage import date_longue
    src = (f"Sources, SSMSI, bases départementale et régionale de la délinquance enregistrée par la police et la "
           f"gendarmerie nationales, {_mois(L.get('date_ssmsi'))} ; INSEE, population municipale.")
    src_aide = ""
    if L.get("lieux") is not None:
        n = L["lieux"]["type"].value_counts()
        parts = [f"{int(n.get(k, 0))} {v[1] if int(n.get(k, 0)) > 1 else v[0]}" for k, v in TYPES_AIDE.items()]
        src_aide = (f"Sources, annuaire de l’administration (DILA), lu le {date_longue(L.get('date_dila')) or ''} : "
                    f"{parts[0]}, {parts[1]} et {parts[2]}, dans {L['lieux']['code_commune'].nunique()} communes ; "
                    "INSEE, population municipale.")
    return {"source": src, "source_aide": src_aide, "plainte": LIMITE_PLAINTE, "pop": POP_NOTE.format(an=L["an"]),
            "revision": REVISION, "limite_aide": LIMITE_AIDE, "aide": aide.html_victimes(),
            "estimation": NOTE_ESTIMATION.format(seuil=int(SEUIL_ESTIME * 100), mois=_mois(L.get("date_ssmsi"))),
            "mois_ssmsi": _mois(L.get("date_ssmsi")), "date_dila": date_longue(L.get("date_dila")) or ""}


def _limite(t: str) -> str:
    return f'<p class="limite"><b aria-hidden="true">!</b><span>{t}</span></p>'


def _esc(s: str) -> str:
    import html
    return html.escape(s, quote=True)


def _courbes(series, ans, ymin, ymax, pas, titre, larg=1000, haut=360, base100=False, tel=False) -> str:
    """series : (nom, couleur, {an: valeur}, tirets). Le nom à l'extrémité de chaque courbe, comme les trajectoires du
    site."""
    g, d, t, b = (34, 150, 12, 30) if tel else (46, 210, 16, 34)
    W, Hh = larg - g - d, haut - t - b
    X = lambda a: g + W * (a - ans[0]) / (ans[-1] - ans[0])  # noqa: E731
    Y = lambda v: t + Hh * (1 - (v - ymin) / (ymax - ymin))  # noqa: E731
    out = [f'<svg viewBox="0 0 {larg} {haut}" role="img" aria-label="{_esc(titre)}" font-family="Work Sans, sans-serif" '
           f'font-size="13">']
    v = ymin
    while v <= ymax + 1e-9:
        out.append(f'<line x1="{g}" x2="{g + W}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="var(--line)"/>'
                   f'<text x="{g - 8}" y="{Y(v) + 4:.1f}" text-anchor="end" fill="var(--muted)">'
                   f'{_f(v, "entier") if base100 or pas >= 1 else _f(v)}</text>')
        v += pas
    for a in ans:
        if a in (ans[0], ans[-1]) or (a % 2 == 0 and not tel and a != ans[-1] - 1) or (tel and a == 2020):
            out.append(f'<text x="{X(a):.1f}" y="{t + Hh + 22}" text-anchor="middle" fill="var(--muted)">{a}</text>')
    fins = []
    for nom, coul, vals, tir in series:
        dash = f' stroke-dasharray="{tir}"' if tir else ""
        pts = " ".join(f"{X(a):.1f},{Y(vals[a]):.1f}" for a in ans)
        out.append(f'<polyline points="{pts}" fill="none" stroke="{coul}" stroke-width="2.4" stroke-linejoin="round"'
                   f'{dash}/>')
        fins.append([Y(vals[ans[-1]]), nom[1] if tel else nom[0], coul, vals[ans[-1]], dash])
    fins.sort()
    for k in range(1, len(fins)):
        fins[k][0] = max(fins[k][0], fins[k - 1][0] + 15)
    for y, nom, coul, v, dash in fins:
        txt = f"{_f(v, 'entier') if base100 else _f(v)}{NBSP}{NBSP}{nom}"
        out.append(f'<line x1="{g + W + 6}" x2="{g + W + 20}" y1="{y:.1f}" y2="{y:.1f}" stroke="{coul}" '
                   f'stroke-width="2.4"{dash}/><text x="{g + W + 25}" y="{y + 4:.1f}" fill="var(--ink)">{_esc(txt)}</text>')
    out.append("</svg>")
    return "".join(out)


def _traits(rangs, larg, g, d, fs, lo, hi, pas, titre, chiffre="part") -> str:
    """Un trait fin par département, un trait épais pour l'ensemble, une rangée par série. rangs : (libellé, valeurs,
    ensemble, couleur)."""
    haut = 186
    X = lambda v: g + (larg - g - d) * (v - lo) / (hi - lo)  # noqa: E731
    out = [f'<svg viewBox="0 0 {larg} {haut}" role="img" aria-label="{_esc(titre)}" font-family="Work Sans, sans-serif" '
           f'font-size="{fs}">']
    v = lo
    while v <= hi + 1e-9:
        out.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="14" y2="{haut - 30}" stroke="var(--line)"/>'
                   f'<text x="{X(v):.1f}" y="{haut - 12}" text-anchor="middle" fill="var(--muted)">{_f(v, "entier")}{NB}%</text>')
        v += pas
    for (lib, vals, ens, coul), y in zip(rangs, (60, 124)):
        out.append(f'<text x="0" y="{y + 4}" fill="var(--ink)" font-weight="600">{lib}</text>')
        for x in vals:
            out.append(f'<line x1="{X(x):.1f}" x2="{X(x):.1f}" y1="{y - 11}" y2="{y + 11}" stroke="{coul}" '
                       f'stroke-opacity=".55" stroke-width="1.6"/>')
        out.append(f'<line x1="{X(ens):.1f}" x2="{X(ens):.1f}" y1="{y - 18}" y2="{y + 18}" stroke="var(--ink)" '
                   f'stroke-width="2.4"/><text x="{X(ens):.1f}" y="{y - 24}" text-anchor="middle" fill="var(--ink)" '
                   f'font-weight="600">{_f(ens, chiffre)}{NB}%</text>')
    out.append("</svg>")
    return "".join(out)


def _deux(ordi: str, tel: str) -> str:
    """Figure large à l'écran d'ordinateur, étroite au téléphone (texte lisible sans agrandir)."""
    return f'<div class="v-ord">{ordi}</div><div class="v-tel">{tel}</div>'


def _figure(leg: str, svg: str) -> str:
    return (f'<figure class="graphique fig-v"><figcaption class="small muted"><span class="leg">{leg}</span>'
            f'</figcaption>{svg}</figure>')


def _lire(t: str) -> str:
    return f'<p class="comment-lire"><strong>Comment lire.</strong> {t}</p>'


def questions(dernier: Path, contexte_dep: pd.DataFrame | None = None) -> list[dict]:
    """Les quatre questions de la page Victimologie (maquette du 18 décembre 2026) : résultat d'abord, figure, « Comment
    lire », limites, source et ligne d'aide. Tout vient des fichiers de la version ; Mayotte n'est dans aucun groupe ni
    trait des victimes. contexte_dep : contexte_dep.csv de la version (niveau de vie médian), lu s'il n'est pas donné."""
    from .themes import PAR_ID
    L = lire(dernier)
    if L is None:
        return []
    T, an, X = L["t"], L["an"], textes(L)
    titres = dict(PAR_ID["victimologie"]["questions_victimes"])
    ans = list(range(AN0, an + 1))
    fr = T[T["niveau"] == "fr"]
    dep = T[(T["niveau"] == "dep") & (T["code"] != MAYOTTE["dep"])]
    val = lambda d, i, a: d[(d["indicateur"] == i) & (d["annee"] == a)].set_index("code")["valeur"]  # noqa: E731
    out = []
    pied = lambda: _limite(X["plainte"]) + f'<p class="small muted">{X["source"]}</p>'  # noqa: E731
    # q1, évolution de la France
    coul = {"intra": "var(--r5)", "hors": "var(--r3)", "sex": "var(--r0)"}
    noms = {"intra": ("intrafamiliales", "intrafamiliales"), "hors": ("hors cadre familial", "hors famille"),
            "sex": ("sexuelles", "sexuelles")}
    S = {k: {a: float(val(fr, IDS[k], a).iloc[0]) for a in ans} for k in CLES}
    series = [(noms[k], coul[k], S[k], "7 4" if k == "hors" else "") for k in CLES]
    hi = max(max(s.values()) for s in S.values())
    ymax = float(int(hi) + 1)
    ti = f"Victimes enregistrées pour 1 000 habitants, France, {AN0} à {an}"
    mult = {k: S[k][an] / S[k][AN0] for k in CLES}
    out.append({"id": "q1", "question": titres["evolution"], "html": (
        f"<p>De {AN0} à {an}, le taux de victimes de violences sexuelles enregistrées par la police et la gendarmerie, "
        f"pour 1{NB}000 habitants, a été multiplié par {_f(mult['sex'])}, celui des victimes de violences physiques "
        f"intrafamiliales par {_f(mult['intra'])} et hors cadre familial par {_f(mult['hors'])}.</p>"
        + _figure(f"Victimes enregistrées par la police et la gendarmerie, pour 1{NB}000 habitants, France, {AN0} à {an}",
                  _deux(_courbes(series, ans, 0, ymax, 1, ti), _courbes(series, ans, 0, ymax, 1, ti, 360, 260, tel=True)))
        + _lire("Chaque courbe suit le nombre de victimes enregistrées dans l’année, rapporté aux habitants. Une hausse "
                "peut traduire une hausse des violences comme une plus grande propension à porter plainte et un meilleur "
                f"accueil des plaintes ; les enquêtes de victimation permettent de distinguer les deux. {REVISION} Les "
                f"taux de 2023 à {an} sont calculés sur la population de 2023.")
        + pied() + X["aide"])})
    # q2, hausse des violences sexuelles selon le niveau de vie des départements, cinq groupes
    if contexte_dep is None:
        f = Path(dernier) / "contexte_dep.csv"
        contexte_dep = pd.read_csv(f, sep=";", decimal=",", dtype={"code": str}, encoding="utf-8-sig") if f.exists() else None
    if contexte_dep is not None and "revenu_median" in contexte_dep:
        rv = contexte_dep.set_index("code")["revenu_median"]
        sx = T[(T["niveau"] == "dep") & (T["indicateur"] == IDS["sex"])]
        codes = sorted((c for c in sx["code"].unique() if c != MAYOTTE["dep"] and pd.notna(rv.get(c))), key=lambda c: rv[c])
        manq = sorted(set(sx["code"]) - set(codes) - {MAYOTTE["dep"]})
        grp = [codes[k * len(codes) // 5:(k + 1) * len(codes) // 5] for k in range(5)]
        sxa = sx.set_index(["code", "annee"])
        tg = lambda g, a: (sxa.loc[[(c, a) for c in g], "victimes"].sum() / sxa.loc[[(c, a) for c in g], "denominateur"].sum())  # noqa: E731
        noms5 = [("plus modestes", "modestes"), ("2e groupe", "2e"), ("groupe du milieu", "milieu"), ("4e groupe", "4e"),
                 ("plus aisés", "aisés")]
        a5 = [(nm, f"var(--k{k + 1})", {a: 100 * tg(g, a) / tg(g, AN0) for a in ans}, "") for k, (g, nm) in enumerate(zip(grp, noms5))]
        lo = min(min(x[2].values()) for x in a5)
        hi = max(max(x[2].values()) for x in a5)
        ymin = 50 * int(min(lo, 100) // 50)
        ymax = 50 * (int(hi // 50) + 1)
        m = [x[2][an] / 100 for x in a5]
        ordre = all(m[k] <= m[k + 1] for k in range(4)) or all(m[k] >= m[k + 1] for k in range(4))
        milieu = min(m[1:4]) > max(m[0], m[4])
        phrase = (f"De {AN0} à {an}, le taux de victimes de violences sexuelles enregistrées a été multiplié par "
                  f"{_f(min(m))} à {_f(max(m))} selon le groupe de départements, "
                  + ("dans l’ordre du niveau de vie." if ordre else
                     "sans ordre selon le niveau de vie : la hausse est un peu plus forte dans les trois groupes du "
                     "milieu que dans les deux extrêmes." if milieu else "sans ordre selon le niveau de vie."))
        nm = dict(zip(sx["code"], sx["nom"]))
        nm_m = [nm.get(c, c) for c in manq]
        # « ni la Guadeloupe, ni la Martinique, ni la Guyane » (relecture du 19 décembre 2026)
        sans = ("".join(f", ni {ARTICLES.get(n, '')}{n}" for n in nm_m) + ", sans niveau de vie publié") if nm_m else ""
        ti = "Selon le niveau de vie"
        out.append({"id": "q2", "question": titres["niveau_vie"], "html": (
            f"<p>{phrase}</p>"
            + _figure(f"Taux de victimes de violences sexuelles enregistrées selon le niveau de vie médian, cinq groupes "
                      f"d’environ vingt départements, base 100 en {AN0}",
                      _deux(_courbes(a5, ans, ymin, ymax, 50, ti, 1000, 330, base100=True),
                            _courbes(a5, ans, ymin, ymax, 50, ti, 360, 280, True, tel=True)))
            + _lire("Chaque courbe suit le taux de victimes de violences sexuelles enregistrées d’un groupe de "
                    f"départements, total des victimes sur total des habitants, ramené à 100 en {AN0}. Une courbe plus "
                    "haute dit une hausse plus forte des victimes enregistrées, pas des violences subies : elle peut dire "
                    "une évolution différente de la plainte ou de l’accueil des plaintes. Mayotte n’est dans aucun "
                    f"groupe{sans}. Les taux de 2023 à {an} sont calculés sur la population de 2023. Les taux ne sont pas "
                    "comparés selon la densité\u202f: le lieu des faits gonfle ceux des villes centres, et la comparaison "
                    "dirait d’abord cela.")
            + _limite(X["plainte"]) + f'<p class="small muted">{X["source"]} INSEE, dossier complet (recensement de la '
            f'population, Filosofi), niveau de vie médian.</p>' + X["aide"])})
    # q3, part des violences intrafamiliales, un trait par département, 2016 et dernière année
    p0, p1 = val(dep, PART, AN0).dropna(), val(dep, PART, an).dropna()
    e0, e1 = (float(val(fr, PART, a).iloc[0]) for a in (AN0, an))
    tout = list(p0) + list(p1)
    lo, hi = 10 * int(min(tout) // 10), 10 * (int(max(tout) // 10) + 1)
    rangs = [(str(AN0), list(p0), e0, "var(--hist)"), (str(an), list(p1), e1, "var(--r4)")]
    q = np.percentile(list(p1), [25, 75])
    ti = (f"Part des victimes de violences intrafamiliales parmi les victimes de violences physiques enregistrées, par "
          f"département, {AN0} et {an}")
    out.append({"id": "q3", "question": titres["part_intra"], "html": (
        f"<p>En {an}, {_f(e1, 'part')}{NB}% des victimes de violences physiques enregistrées par la police et la "
        f"gendarmerie le sont pour des violences au sein de la famille, contre {_f(e0, 'part')}{NB}% en {AN0}. La "
        f"moitié des départements se situe entre {_f(q[0], 'part')} et {_f(q[1], 'part')}{NB}%.</p>"
        + _figure(f"Part des victimes de violences intrafamiliales parmi les victimes de violences physiques "
                  f"enregistrées, un trait par département, {AN0} et {an}",
                  _deux(_traits(rangs, 1000, 92, 24, 12, lo, hi, 10, ti), _traits(rangs, 360, 40, 12, 11, lo, hi, 10, ti)))
        + _lire("Chaque trait fin est un département ; le trait épais, l’ensemble des départements. La part rapporte "
                "les victimes de violences physiques intrafamiliales à l’ensemble des victimes de violences physiques "
                "enregistrées, intrafamiliales et hors cadre familial, qui ont la même unité de compte. Les deux "
                "dépendent du dépôt de plainte : la part peut monter parce que ces violences sont plus souvent "
                "signalées. Mayotte n’est pas montrée.")
        + pied() + X["aide"])})
    # q4, distance aux lieux d'aide, un trait par département (pas de question par intercommunalité)
    D = L.get("dist")
    if D is not None:
        dd = D[D["niveau"] == "dep"].set_index("code")
        f20, f30 = (float(D[D["niveau"] == "fr"].iloc[0][c]) * 100 for c in ("part_plus_20_km", "part_plus_30_km"))
        v20, v30 = list(100 * dd["part_plus_20_km"].dropna()), list(100 * dd["part_plus_30_km"].dropna())
        q = np.percentile(v20, [25, 75])
        rangs = [("20 km", v20, f20, "var(--r4)"), ("30 km", v30, f30, "var(--r4)")]
        ti = "Part des habitants à plus de 20 et de 30 km d’un lieu d’aide aux victimes recensé, par département"
        out.append({"id": "q4", "question": titres["distance_aide"], "html": (
            f"<p>En France, {_f(f20, 'part')}{NB}% des habitants vivent à plus de 20{NBSP}km d’un lieu d’aide aux victimes "
            f"recensé, bureau d’aide aux victimes, CIDFF ou association, et {_f(f30, 'part')}{NB}% à plus de 30{NBSP}km. "
            f"La moitié des départements compte entre {_f(q[0], 'part')} et {_f(q[1], 'part')}{NB}% de ses habitants à "
            f"plus de 20{NBSP}km.</p>"
            + _figure(f"Part des habitants à plus de 20 et de 30{NBSP}km d’un lieu d’aide aux victimes recensé, un trait "
                      "par département",
                      _deux(_traits(rangs, 1000, 92, 24, 12, 0, 100, 20, ti), _traits(rangs, 360, 52, 24, 11, 0, 100, 20, ti)))
            + _lire("Chaque trait fin est un département ; le trait épais, l’ensemble des habitants de France. Plus le "
                    "trait est à droite, plus les habitants du département doivent aller loin pour trouver un lieu "
                    "d’aide. La distance ne dit rien des victimes du département : elle se lit à côté de leur nombre, "
                    "dans le dossier de chaque territoire.")
            + _limite(X["limite_aide"]) + f'<p class="small muted">{X["source_aide"]}</p>' + X["aide"])})
    return out
