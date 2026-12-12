"""DREES, Statistique annuelle des établissements de santé (SAE), bordereau psychiatrie (Licence Ouverte).

Les bases statistiques sont publiées chaque année en pièces jointes du jeu 708 du portail de la DREES, dans une
archive 7z (formats SAS et CSV). Le programme prend le millésime le plus récent, n'extrait que le bordereau PSY
(lits, places, CMP, file active, personnels de psychiatrie, par établissement et par discipline) et la table
d'identification (département de l'établissement), puis supprime l'archive. La date de modification de
l'archive côté producteur est consignée (maj_source).

Le RPPS compte des personnes, la SAE des équivalents temps plein salariés et des capacités. Les deux se lisent
côte à côte. Un établissement est rattaché au département où il est enregistré, même si certaines de ses
structures (CMP, hôpitaux de jour) sont situées dans un département voisin."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime

import pandas as pd

from .. import config
from ..util import JOURNAL, get_json, lire_meta, log, meta_path, telecharger

DOSSIER = config.BRUT / "sae"
PAGE = "https://data.drees.solidarites-sante.gouv.fr/explore/dataset/708_bases-statistiques-sae/"
SOURCE = "DREES, Statistique annuelle des établissements de santé (SAE), bordereau psychiatrie"


def _archive():
    """Adresse et millésime de l'archive CSV la plus récente."""
    att = get_json(config.SAE_API + "/attachments").get("attachments", [])
    cands = []
    for a in att:
        m = re.search(config.SAE_MOTIF, a.get("href", ""))
        if m:
            cands.append((int(m.group(1)), a["href"]))
    if not cands:
        raise IOError("aucune archive des bases statistiques SAE au format CSV")
    return max(cands)


def _telecharger(hors_ligne, rafraichir):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    psy, ident = DOSSIER / "psy.csv", DOSSIER / "id.csv"
    meta = lire_meta(psy)
    if hors_ligne:
        if not psy.exists():
            raise FileNotFoundError(psy)
        return psy, ident, meta
    # en ligne, le millésime et la date de l'archive chez le producteur décident, pas l'âge du cache
    annee, url = _archive()
    import requests
    maj = requests.head(url, timeout=60, allow_redirects=True).headers.get("Last-Modified", "")
    if psy.exists() and meta.get("annee") == annee and meta.get("maj_source") == maj and not rafraichir:
        psy.touch()
        return psy, ident, meta
    import py7zr
    tmp = DOSSIER / f"sae_{annee}.7z"
    telecharger(url, tmp, "sae", rafraichir=True, taille_min=1_000_000)
    try:
        with py7zr.SevenZipFile(tmp) as z:
            noms = z.getnames()
            cibles = {n for n in noms if re.search(rf"/(PSY|ID)_{annee}r?\.csv$", n, re.I)}
            z.extract(path=DOSSIER / "tmp", targets=list(cibles))
        for n in cibles:
            dest = psy if re.search(r"/PSY_", n, re.I) else ident
            shutil.move(str(DOSSIER / "tmp" / n), dest)
    finally:
        tmp.unlink(missing_ok=True)
        meta_path(tmp).unlink(missing_ok=True)
        shutil.rmtree(DOSSIER / "tmp", ignore_errors=True)
    meta = {"url": url, "annee": annee, "maj_source": maj, "telecharge_le": datetime.now().isoformat(timespec="seconds")}
    meta_path(psy).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("SAE %s, bordereau psychiatrie extrait", annee)
    return psy, ident, meta


def declarations_aberrantes(p: pd.DataFrame) -> pd.DataFrame:
    """Lignes de discipline (hors total) dont les ETP de psychologues dépassent config.SAE_SEUIL_ETP_PSY fois ceux des
    infirmiers et des psychiatres salariés de la même ligne, plus un : une erreur de saisie, jamais un vrai effectif
    (relecture du 11 décembre 2026). Renvoie FI, RS, DIS et ETP_PSY de ces lignes."""
    x = p[p["DIS"] != "TOT"].copy()
    num = {c: pd.to_numeric(x.get(c), errors="coerce") for c in ("ETP_PSY", "ETP_INF", "ETPSAL_PKT")}
    autres = num["ETP_INF"].fillna(0) + num["ETPSAL_PKT"].fillna(0) + 1
    garde = num["ETP_PSY"] > config.SAE_SEUIL_ETP_PSY * autres
    return x.loc[garde, [c for c in ("FI", "RS", "DIS", "ETP_PSY") if c in x]].reset_index(drop=True)


def _limite_aberrantes(ab: pd.DataFrame, dep_fi: pd.Series, noms_dep: pd.Series) -> dict:
    """Limite de l'indicateur des psychologues quand des déclarations sont écartées, dite là où il est montré."""
    disc = {"GEN": "en psychiatrie générale", "INF": "en psychiatrie de l'enfant et de l'adolescent",
            "PEN": "en milieu pénitentiaire"}

    def nombre(v):
        return f"{float(v):,.0f}".replace(",", "\u202f")
    def nom(rs):      # raison sociale de la SAE, en capitales, remise en casse de phrase sans toucher aux mots
        petits = {"De", "Du", "Des", "La", "Le", "Les", "Et", "En", "Sur", "Sous", "Aux", "Au", "Hospitalier",
                  "Hospitaliere", "Hospitalière", "Specialise", "Spécialisé", "Universitaire", "Intercommunal"}
        return " ".join(m.lower() if i and m in petits else m for i, m in enumerate(str(rs).strip().title().split()))
    etabs = " ; ".join(f"{nom(r.RS)}, {nombre(r.ETP_PSY)} ETP {disc.get(r.DIS, '')}".strip()
                       for r in ab.itertuples())
    deps = sorted({dep_fi.get(fi) for fi in ab["FI"] if dep_fi.get(fi)})
    noms = [f"{d} ({noms_dep.get(d, d)})" for d in deps]
    lettres = {1: "une", 2: "deux", 3: "trois", 4: "quatre", 5: "cinq"}
    texte = (LIMITE_SAE + f" Dans la SAE, {lettres.get(len(ab), len(ab))} déclaration{'s' if len(ab) > 1 else ''} de psychologues "
             f"{'sont' if len(ab) > 1 else 'est'} sans rapport avec les autres personnels de l'établissement, sans doute "
             f"une erreur de saisie ({etabs}). {'Elles sont écartées' if len(ab) > 1 else 'Elle est écartée'}, les autres lignes de ces établissements restent comptées : la valeur n'est pas diffusée pour "
             + ("les départements " if len(deps) > 1 else "le département ")
             + " et ".join([", ".join(noms[:-1])] + noms[-1:] if len(noms) > 1 else noms)
             + ", et leur région comme la France sont calculées sans ces déclarations.")
    terr = {d: "Valeur non diffusée : la déclaration de psychologues d'un établissement du département, sans rapport "
               "avec ses autres personnels, est écartée." for d in deps}
    return {"risque": "déclaration écartée", "texte": texte, "sources": config.LIMITES["sae"]["sources"],
            "territoires": terr, "nom": "Psychologues à l'hôpital, déclarations écartées (SAE)"}


LIMITE_SAE = config.LIMITES["sae"]["texte"]


def charger(ref, ctx_dep=None, hors_ligne=False, rafraichir=False):
    """Renvoie {"contexte": {"dep", "reg"}, "defs": [...], "table": DataFrame, "annee"} ou None."""
    try:
        psy, ident, meta = _telecharger(hors_ligne, rafraichir)
        p = pd.read_csv(psy, sep=";", encoding="latin-1", low_memory=False, dtype={"FI": str})
        i = pd.read_csv(ident, sep=";", encoding="latin-1", low_memory=False, dtype=str)
    except Exception as e:  # noqa: BLE001
        JOURNAL.note("DREES, SAE psychiatrie", "erreur", str(e)[:300])
        return None
    i.columns = [c.lower() for c in i.columns]
    # la SAE code les départements d'outre-mer 9A à 9F
    dep_fi = i.drop_duplicates("fi").set_index("fi")["dep"].str.strip().replace(config.SAE_DEPARTEMENTS_OUTRE_MER)
    p["dep"] = p["FI"].map(dep_fi)
    # déclarations de psychologues aberrantes : seule la ligne fautive est écartée, et sa valeur retirée du total de
    # l'établissement (le total est la somme des disciplines) ; les autres lignes du même établissement restent comptées.
    # Le département n'est pas diffusé pour cet indicateur (relecture du 11 décembre 2026)
    ab = declarations_aberrantes(p)
    deps_ab = set(p.loc[p["FI"].isin(ab["FI"]), "dep"].dropna())
    if len(ab):
        p["ETP_PSY"] = pd.to_numeric(p["ETP_PSY"], errors="coerce")
        for r in ab.itertuples():
            p.loc[(p["FI"] == r.FI) & (p["DIS"] == r.DIS), "ETP_PSY"] = float("nan")
            p.loc[(p["FI"] == r.FI) & (p["DIS"] == "TOT"), "ETP_PSY"] -= float(r.ETP_PSY)
        noms_dep = ref.deps.set_index("code")["nom"] if "nom" in ref.deps else pd.Series(dtype=str)
        config.LIMITES["sae_etp_psychologues"] = _limite_aberrantes(ab, dep_fi, noms_dep)
        config.LIMITES_COURT["sae_etp_psychologues"] = (
            "Des déclarations de psychologues sans rapport avec les autres personnels de l'établissement sont écartées ; "
            "le département concerné n'est pas diffusé.")
    JOURNAL.controle("SAE, déclarations de psychologues écartées (plus de "
                     f"{config.SAE_SEUIL_ETP_PSY} fois les infirmiers et les psychiatres de la même ligne)",
                     f"{len(ab)} ligne(s), départements non diffusés : {', '.join(sorted(deps_ab)) or 'aucun'}")
    JOURNAL.controle("SAE, établissements de psychiatrie rattachés à un département du référentiel",
                     f"{p['dep'].isin(ref.deps['code']).mean():.1%}")
    pop_dep = ref.deps.set_index("code")["pop"].astype(float)
    pop_reg = ref.regs.set_index("code")["pop"].astype(float)
    dep_reg = ref.deps.set_index("code")["reg"]
    p0014 = None
    if ctx_dep is not None and "part_0_14" in ctx_dep:
        p0014 = pop_dep * ctx_dep["part_0_14"].reindex(pop_dep.index) / 100
    ctx, defs, lignes = {"dep": {}, "reg": {}}, [], []
    for iid, dis, cols, lab, unite, par, expl in config.SAE_INDICATEURS:
        x = p[p["DIS"] == dis]
        somme = x.groupby("dep")[cols].sum(min_count=1).sum(axis=1, min_count=1)
        somme = somme.reindex(pop_dep.index).fillna(0)
        if par == "moins15":
            if p0014 is None:
                continue
            den_dep, den_reg = p0014, p0014.groupby(dep_reg).sum()
        else:
            den_dep, den_reg = pop_dep, pop_reg
        fac = 1e3 if "1 000" in unite else 1e5
        v_dep = somme / den_dep * fac
        if "ETP_PSY" in cols and deps_ab:
            v_dep = v_dep.copy()
            v_dep.loc[v_dep.index.isin(deps_ab)] = float("nan")
        v_reg = somme.groupby(dep_reg).sum() / den_reg * fac
        ctx["dep"][iid], ctx["reg"][iid] = v_dep, v_reg
        for niv, v, n in [("dep", v_dep, somme), ("reg", v_reg, somme.groupby(dep_reg).sum())]:
            n = n.reindex(v.index).where(v.notna())
            lignes.append(pd.DataFrame({"niveau": niv, "code": v.index, "indicateur": iid, "valeur": v.to_numpy(),
                                        "nombre": n.to_numpy()}))
        lignes.append(pd.DataFrame({"niveau": ["FR"], "code": ["FR"], "indicateur": [iid],
                                    "valeur": [somme.sum() / den_dep.sum() * fac], "nombre": [somme.sum()]}))
        # département dont une déclaration est écartée : « non diffusé » sur sa fiche, avec la raison, jamais effacé
        np_ = ({"non_publies": {"dep": {d: "non diffusé, déclaration de psychologues écartée (erreur de saisie)"
                                         for d in sorted(deps_ab)}}} if "ETP_PSY" in cols and deps_ab else {})
        defs.append({**np_, "id": iid, "libelle": lab, "unite": unite, "explication": expl + f" Année {meta.get('annee', '')}.",
                     "source": SOURCE, "famille": config.SANTE_MENTALE, "licence": "Licence Ouverte 2.0",
                     "population": config.POPULATION_INSEE,
                     "niveau_origine": "dep", "annee": meta.get("annee"), "groupe": config.GROUPE_HOPITAL_PSY})
    try:
        from email.utils import parsedate_to_datetime
        maj = parsedate_to_datetime(meta.get("maj_source", "")).date().isoformat()
    except Exception:  # noqa: BLE001
        maj = ""
    JOURNAL.note("DREES, SAE psychiatrie", "ok",
                 f"année {meta.get('annee', '')}, {p['FI'].nunique()} établissements, {len(defs)} indicateurs",
                 url=PAGE, date_donnees=maj)
    # CMP déclarés par discipline (psychiatrie générale, infanto-juvénile) et par département de l'établissement,
    # pour confronter les CMP recensés par FINESS et le ROR à une source indépendante (12 octobre 2026)
    q = p[p["DIS"].isin(["GEN", "INF"])].copy()
    q["NB_CMP_SEUL"] = pd.to_numeric(q["NB_CMP_SEUL"], errors="coerce")
    cmp_dis = q.groupby(["dep", "DIS"])["NB_CMP_SEUL"].sum().unstack(fill_value=0)
    # CATTP déclarés de la même façon, pour confronter les CATTP recensés ici (16 octobre 2026)
    q["NB_CATTP"] = pd.to_numeric(q["NB_CATTP"], errors="coerce")
    cattp_dis = q.groupby(["dep", "DIS"])["NB_CATTP"].sum().unstack(fill_value=0)
    # file active ambulatoire et psychiatres salariés par discipline et département, pour la charge par CMP
    # (pipeline/structures_analyses.py, 15 octobre 2026)
    for col in ("FIL_AMB", "ETPSAL_PKT"):
        q[col] = pd.to_numeric(q[col], errors="coerce")
    charge = q.groupby(["dep", "DIS"])[["FIL_AMB", "NB_CMP_SEUL", "ETPSAL_PKT"]].sum(min_count=1).reset_index()
    # par entité juridique (hôpital), pour confronter les CMP et CATTP établissement par établissement (13 octobre 2026)
    # par établissement géographique (FI), avec son entité juridique de l'année de la SAE, ramenée ensuite à l'entité
    # actuelle de FINESS (fusions d'hôpitaux depuis la collecte)
    ej = q.groupby(["FI", "DIS"])["NB_CMP_SEUL"].sum().unstack(fill_value=0).rename(
        columns={"GEN": "sae_adultes", "INF": "sae_enfants"})
    for c in ("sae_adultes", "sae_enfants"):
        if c not in ej:
            ej[c] = 0
    ej["sae_cattp"] = q.groupby("FI")["NB_CATTP"].sum()
    une = q.drop_duplicates("FI").set_index("FI")
    ej["ej_sae"] = une["FI_EJ"].reindex(ej.index)
    ej["nom_sae"] = une["RS"].reindex(ej.index)
    ej["dep_siege"] = une["dep"].reindex(ej.index)
    ej.index.name = "fi"
    # sites (établissements géographiques) qui déclarent des places d'hôpital de jour, par discipline, pour confirmer
    # les hôpitaux de jour du ROR (16 octobre 2026)
    q["CAP_HDJ"] = pd.to_numeric(q["CAP_HDJ"], errors="coerce")
    hdj_sites = {d: set(q.loc[(q["DIS"] == d) & (q["CAP_HDJ"] > 0), "FI"].astype(str).str.strip().str.zfill(9))
                 for d in ("GEN", "INF")}
    # sites qui déclarent des lits d'hospitalisation à temps plein, par discipline, pour recouper l'hospitalisation
    # complète du ROR de la même façon (23 novembre 2026)
    q["CAP_HTP"] = pd.to_numeric(q["CAP_HTP"], errors="coerce")
    htp_sites = {d: set(q.loc[(q["DIS"] == d) & (q["CAP_HTP"] > 0), "FI"].astype(str).str.strip().str.zfill(9))
                 for d in ("GEN", "INF")}
    table = pd.concat(lignes, ignore_index=True)
    # garde-fou : une valeur départementale au-delà de dix fois la médiane des départements signale une déclaration
    # à revoir (la plus haute, après correction, est à 3,9 fois ; relecture du 11 décembre 2026)
    td = table[table["niveau"] == "dep"].dropna(subset=["valeur"])
    rapport = td.groupby("indicateur")["valeur"].agg(lambda v: v.max() / v.median() if v.median() else float("nan"))
    noms = {d["id"]: d["libelle"] for d in defs}
    JOURNAL.controle("SAE, plus haute valeur départementale rapportée à la médiane des départements (au plus 10)",
                     f"{rapport.max():.1f} fois ({noms.get(rapport.idxmax(), 'indicateur de la SAE').split(',')[0].lower()})"
                     + ("" if rapport.max() <= 10 else " : à revoir"))
    return {"contexte": {niv: pd.DataFrame(v) for niv, v in ctx.items()}, "defs": defs,
            "table": table, "annee": meta.get("annee"), "cmp_disciplines": cmp_dis, "cattp_disciplines": cattp_dis, "charge_disciplines": charge,
            "etablissements": ej, "hdj_sites": hdj_sites,
            "htp_sites": htp_sites}
