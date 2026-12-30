"""Victimes enregistrées par la police et la gendarmerie, bases territoriales du SSMSI (lot SSMSI, maquette validée le
18 décembre 2026, prototypes/ssmsi_2026-12-18/ ; audits docs/audit_ssmsi_2026-12-17_grille.md et
docs/audit_ssmsi_2026-12-17_inedits.md).

Trois ressources du jeu config.SSMSI_JEU, trouvées par leur titre sur l'API de data.gouv.fr (config.SSMSI_RESSOURCES),
téléchargées par util.telecharger avec la date de la ressource (maj_source) : la base départementale et la base
régionale (CSV, une ligne par territoire, année et indicateur) et la base communale (Parquet), qui ne sert qu'à
l'estimation par intercommunalité (pipeline/victimes.py) : aucune valeur communale n'est jamais montrée.

Seuls les trois indicateurs de violences contre les personnes du premier lot sont gardés (INDICATEURS). Les colonnes se
trouvent par motifs (le SSMSI les a renommées en janvier 2025 ; « CODGEO_2026 » change chaque été).
"""
from __future__ import annotations

import pandas as pd

from .. import config
from ..util import JOURNAL, choisir_ressource, lire_meta, ressources_datagouv, telecharger, trouver_colonne

SOURCE = "SSMSI, bases de la délinquance enregistrée par la police et la gendarmerie nationales"
DOSSIER = "ssmsi"
FICHIERS = {"dep": "base_departementale.csv", "reg": "base_regionale.csv", "com": "base_communale.parquet"}
# libellé du SSMSI, clé courte du site
INDICATEURS = {"Violences physiques intrafamiliales": "intra", "Violences physiques hors cadre familial": "hors",
               "Violences sexuelles": "sex"}


def _chemin(niv: str):
    return config.BRUT / DOSSIER / FICHIERS[niv]


def _recuperer(niv: str, hors_ligne: bool, rafraichir: bool, ressources: list | None):
    dest = _chemin(niv)
    if hors_ligne:
        if not dest.exists():
            raise FileNotFoundError(dest)
        return dest
    motif, formats = config.SSMSI_RESSOURCES[niv]
    r = choisir_ressource(ressources, motif, formats)
    if r is None:
        raise RuntimeError(f"aucune ressource « {motif} » dans le jeu {config.SSMSI_JEU}")
    telecharger(r["url"], dest, "complements", rafraichir, taille_min=10000,
                extra_meta={"maj_source": r["maj"], "titre": r["titre"], "jeu_datagouv": config.SSMSI_JEU})
    return dest


def _long(df: pd.DataFrame, niv: str) -> pd.DataFrame:
    """Lignes des trois indicateurs : code, annee, cle, nombre, pop (population de la base, celle de ses taux)."""
    cols = list(df.columns)
    c_code = trouver_colonne(cols, [r"^code dep", r"^code reg", r"^codgeo"] if niv != "com" else [r"^codgeo"], nom="code")
    c_ind = trouver_colonne(cols, [r"^indicateur$"], nom="indicateur")
    c_an = trouver_colonne(cols, [r"^annee$"], nom="annee")
    c_n = trouver_colonne(cols, [r"^nombre$"], nom="nombre")
    c_pop = trouver_colonne(cols, [r"^insee pop$"], nom="insee_pop")
    d = df[df[c_ind].astype(str).isin(INDICATEURS)]
    out = pd.DataFrame({"code": d[c_code].astype(str).str.strip(), "annee": pd.to_numeric(d[c_an]).astype(int),
                        "cle": d[c_ind].astype(str).map(INDICATEURS),
                        "nombre": pd.to_numeric(d[c_n], errors="coerce"),
                        "pop": pd.to_numeric(d[c_pop], errors="coerce")})
    if niv == "com":
        c_diff = trouver_colonne(cols, [r"^est diffuse$"], nom="est_diffuse")
        c_comp = trouver_colonne(cols, [r"^complement info nombre$"], nom="complement_info_nombre")
        out["diffuse"] = d[c_diff].astype(str).eq("diff").to_numpy()
        out["moyenne_non_diffusees"] = pd.to_numeric(d[c_comp], errors="coerce").to_numpy()
    if niv == "dep":   # « 01 », « 2A », « 971 » : deux caractères au moins, jamais « 1 »
        out["code"] = out["code"].where(out["code"].str.len() != 1, out["code"].str.zfill(2))
    if niv == "reg":
        out["code"] = out["code"].str.zfill(2)
    return out.reset_index(drop=True)


def lire_communes(annee: int, chemin=None) -> pd.DataFrame:
    """Base communale d'une seule année (lecture filtrée du Parquet, quelques dizaines de Mo en mémoire)."""
    f = chemin or _chemin("com")
    d = pd.read_parquet(f, filters=[("annee", "==", annee)])
    return _long(d, "com")


def charger(hors_ligne=False, rafraichir=False) -> dict | None:
    """{"dep": DataFrame, "reg": DataFrame, "fichier_communes": Path, "dates": {...}} ou None si une base manque."""
    try:
        res = None if hors_ligne else ressources_datagouv(config.SSMSI_JEU)
        chemins = {niv: _recuperer(niv, hors_ligne, rafraichir, res) for niv in FICHIERS}
        out = {}
        for niv in ("dep", "reg"):
            df = pd.read_csv(chemins[niv], sep=None, engine="python", dtype=str, encoding="utf-8-sig")
            out[niv] = _long(df, niv)
        meta = lire_meta(chemins["dep"])
        out["fichier_communes"] = chemins["com"]
        out["dates"] = {niv: (lire_meta(chemins[niv]).get("maj_source") or "")[:10] for niv in FICHIERS}
        d = out["dep"]
        JOURNAL.note(SOURCE, "ok", f"{int(d['annee'].min())} à {int(d['annee'].max())}, {d['code'].nunique()} "
                     f"départements, {out['reg']['code'].nunique()} régions, trois indicateurs de violences",
                     url=meta.get("url", ""), page=config.SSMSI_PAGE, date_donnees=out["dates"]["dep"], lignes=len(d))
        return out
    except Exception as e:  # noqa: BLE001
        JOURNAL.note(SOURCE, "erreur", str(e)[:300], page=config.SSMSI_PAGE)
        return None
