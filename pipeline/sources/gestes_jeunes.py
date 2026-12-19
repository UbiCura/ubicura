"""Séries des hospitalisations pour geste auto-infligé, pour la question des jeunes (maquette validée le
13 décembre 2026, prototypes/gestes_jeunes_2026-12-13/ ; audit docs/archives/audits/audit_inedits_lot1_2026-12-12.md).

Deux jeux, lus par les API officielles (Opendatasoft), Licence Ouverte 2.0 :
- DREES, « Patients hospitalisés pour gestes auto-infligés depuis 2012 » : France, par année, champ (hôpital général,
  mco ; psychiatrie, psy), unité (patients, séjours), sexe (F, M) et âge, avec la population de chaque âge ;
- Santé publique France, portail Odissé, « Gestes auto-infligés, patients hospitalisés, département » : moins de 18 ans,
  filles et garçons, chaque année, effectif et taux brut. Santé publique France remplace un effectif de 1 à 4 par 2,5 :
  ces valeurs, et toute somme qui en contient, ne sont jamais utilisées (gestes_jeunes.cinq).

Adresses lues par la maquette le 13 décembre 2026 et ouvertes par sa relecture (pages des jeux ci-dessous, API
config.DREES_API et config.ODISSE_API).
"""
from __future__ import annotations

from urllib.parse import quote

import pandas as pd

from .. import config
from ..util import JOURNAL, get_json, lire_meta, telecharger

DREES_JEU = "patients_hospitalises_pour_gestes_auto_infliges_depuis_2012"
ODISSE_JEU = "gestes-auto-infliges-patients-hospitalises-departement"
PAGES = {"drees": "https://data.drees.solidarites-sante.gouv.fr/explore/dataset/" + DREES_JEU + "/",
         "odisse": "https://odisse.santepubliquefrance.fr/explore/dataset/" + ODISSE_JEU + "/",
         "er1300": "https://drees.solidarites-sante.gouv.fr/sites/default/files/2024-05/ER1300.pdf"}
SOURCE_DREES = "DREES, patients hospitalisés pour geste auto-infligé depuis 2012"
SOURCE_ODISSE = "Santé publique France, Odissé, personnes hospitalisées pour geste auto-infligé par département"
COLLECTIVITES = {"975", "977", "978"}


def _jeu(api: str, jeu: str, dest_nom: str, hors_ligne: bool, rafraichir: bool, where: str = "", select: str = ""):
    dest = config.BRUT / dest_nom
    if hors_ligne:
        if not dest.exists():
            raise FileNotFoundError(dest)
        return dest
    meta = get_json(api + jeu)
    maj = (meta.get("metas", {}).get("default", {}) or {}).get("modified", "")
    url = (api + jeu + "/exports/csv?delimiter=%3B" + (f"&select={quote(select)}" if select else "")
           + (f"&where={quote(where)}" if where else ""))
    ancien = lire_meta(dest).get("maj_source")
    telecharger(url, dest, "odisse", rafraichir or (bool(ancien) and ancien != maj), taille_min=200,
                extra_meta={"maj_source": maj, "jeu": jeu})
    return dest


def charger(hors_ligne=False, rafraichir=False) -> dict | None:
    """{"drees": DataFrame, "odisse": DataFrame, "dates": {...}} ou None si un des deux jeux manque."""
    out, dates = {}, {}
    try:
        f = _jeu(config.DREES_API, DREES_JEU, "drees_gestes_auto_infliges_age.csv", hors_ligne, rafraichir)
        d = pd.read_csv(f, sep=";", encoding="utf-8-sig")
        for c in ("annee", "age", "nombre", "population"):
            d[c] = pd.to_numeric(d[c], errors="coerce")
        out["drees"] = d
        dates["drees"] = (lire_meta(f).get("maj_source") or "")[:10]
        JOURNAL.note(SOURCE_DREES, "ok", f"{int(d['annee'].min())} à {int(d['annee'].max())}, {len(d)} lignes",
                     url=PAGES["drees"], date_donnees=dates["drees"], lignes=len(d))
        f = _jeu(config.ODISSE_API, ODISSE_JEU, "odisse_gestes_auto_infliges_moins18_series.csv", hors_ligne, rafraichir,
                 where='classe_d_age="00-17 ans" and sexe="Hommes et Femmes"',
                 select="annee,num_departement,nombre_de_patients,taux_brut")
        p = pd.read_csv(f, sep=";", encoding="utf-8-sig", dtype={"num_departement": str})
        for c in ("annee", "nombre_de_patients", "taux_brut"):
            p[c] = pd.to_numeric(p[c].astype(str).str.replace(",", "."), errors="coerce")
        out["odisse"] = p
        dates["odisse"] = (lire_meta(f).get("maj_source") or "")[:10]
        # Saint-Pierre-et-Miquelon, Saint-Barthélemy et Saint-Martin (975, 977, 978) sont des collectivités, pas des
        # départements : comptées à part (contrôle des départements plausibles, 14 décembre 2026)
        codes = set(p["num_departement"].dropna().str.strip().str.lstrip("0"))
        com = codes & COLLECTIVITES
        JOURNAL.note(SOURCE_ODISSE + ", moins de 18 ans", "ok",
                     f"{int(p['annee'].min())} à {int(p['annee'].max())}, {len(codes - com)} départements"
                     + (f" et {len(com)} collectivités d'outre-mer" if len(com) > 1 else
                        " et une collectivité d'outre-mer" if com else ""),
                     url=PAGES["odisse"], date_donnees=dates["odisse"], lignes=len(p))
    except Exception as e:  # noqa: BLE001
        JOURNAL.note("Hospitalisations des jeunes pour geste auto-infligé", "erreur", str(e)[:300])
        return None
    out["dates"] = dates
    return out
