"""DREES, Statistique annuelle des établissements de santé (SAE), bordereau psychiatrie (Licence Ouverte).

Les bases statistiques sont publiées chaque année en pièces jointes du jeu 708 du portail de la DREES, dans une
archive 7z (formats SAS et CSV). Le programme prend le millésime le plus récent, n'extrait que le bordereau PSY
(lits, places, CMP, file active, personnels de psychiatrie, par établissement et par discipline) et la table
d'identification (département de l'établissement), puis supprime l'archive. La date de modification de
l'archive côté producteur est consignée (maj_source).

Le RPPS compte des personnes, la SAE des équivalents temps plein salariés et des capacités. Les deux se lisent
côte à côte. Un établissement est rattaché au département de son activité (DEP_DIFF du fichier d'identification) :
un établissement privé qui ne fait que de la psychiatrie répond par son entité juridique, parfois située dans un autre
département (documentation des bases statistiques de la SAE 2025, DREES, page 8, audit du 16 décembre 2026). Certaines
structures d'un établissement (CMP, hôpitaux de jour) peuvent rester situées dans un département voisin."""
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
            # sans le bordereau de psychiatrie, l'ancien psy.csv resterait sous le nouveau millésime (12 décembre 2026)
            if not any(re.search(r"/PSY_", n, re.I) for n in cibles):
                raise IOError(f"bordereau PSY_{annee} introuvable dans l'archive SAE {annee}")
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


def _dep_fi(ident: pd.DataFrame) -> pd.Series:
    """Département de l'activité de chaque établissement qui répond (FI) du fichier d'identification ; la SAE code les
    départements d'outre-mer 9A à 9F. Documentation des bases statistiques de la SAE 2025 (DREES, page 8,
    config.SAE_API, pièce « SAE 2025 Bases statistiques - Documentation ») : les établissements privés qui ne font que
    de la psychiatrie, tous dans un même département, répondent par leur entité juridique, qui peut être située dans un
    autre département ou une autre région ; DEP et REG sont alors ceux de l'entité qui répond, DEP_DIFF et REG_DIFF ceux
    du lieu réel de l'activité (depuis 2016). DEP_DIFF prime, DEP sert à défaut (millésime sans DEP_DIFF, case vide).
    Jusqu'au 16 décembre 2026, DEP seul rangeait la Fondation Saint-Jean-de-Dieu (Côtes-d'Armor) à Paris."""
    i = ident.rename(columns=str.lower).drop_duplicates("fi").set_index("fi")
    dep = i["dep"].astype("string").str.strip()
    if "dep_diff" in i:
        diff = i["dep_diff"].astype("string").str.strip()
        dep = diff.where(diff.fillna("") != "", dep)
    return dep.replace(config.SAE_DEPARTEMENTS_OUTRE_MER)


def ecarts_entite_activite(ident: pd.DataFrame) -> pd.DataFrame:
    """Établissements dont l'entité qui répond (DEP) n'est pas dans le département de l'activité (DEP_DIFF) : FI,
    raison sociale, l'un et l'autre département, pour le journal."""
    i = ident.rename(columns=str.lower).drop_duplicates("fi")
    if "dep_diff" not in i:
        return pd.DataFrame(columns=["fi", "rs", "dep", "dep_diff"])
    d, dd = i["dep"].astype("string").str.strip(), i["dep_diff"].astype("string").str.strip()
    m = dd.fillna("").ne("") & dd.ne(d)
    return i.loc[m, ["fi", "rs", "dep", "dep_diff"]].reset_index(drop=True)


def departement_des_lignes(p: pd.DataFrame, ident: pd.DataFrame) -> pd.Series:
    """Département de chaque ligne du bordereau de psychiatrie."""
    return p["FI"].map(_dep_fi(ident))


def capacites_sans_activite(p: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque forme de lits hors du temps plein (config.SAE_FORMES, groupe « lits ») et chaque département : les
    lits déclarés, ceux des lignes occupées à moins de config.SAE_OCCUPATION_MIN (journées de la même forme rapportées
    aux lits x 365, journées absentes comptées 0) et leur part. Lignes adultes et enfants (SAE_DISCIPLINES_FORMES)."""
    q = p[p["DIS"].isin(config.SAE_DISCIPLINES_FORMES)]
    out = []
    for iid, col, _l, _lab, groupe in config.SAE_FORMES:
        jou = col.replace("CAP_", "JOU_")
        if groupe != "lits" or col not in q or jou not in q:
            continue
        c = pd.to_numeric(q[col], errors="coerce")
        j = pd.to_numeric(q[jou], errors="coerce").fillna(0)
        m = c > 0
        sans = m & (j < config.SAE_OCCUPATION_MIN * c * 365)
        d = pd.DataFrame({"dep": q["dep"], "lits": c.where(m, 0), "sans": c.where(sans, 0)})[m]
        g = d.groupby("dep")[["lits", "sans"]].sum()
        out.append(pd.DataFrame({"indicateur": iid, "dep": g.index, "lits": g["lits"].to_numpy(),
                                 "lits_sans_activite": g["sans"].to_numpy(),
                                 "part": (g["sans"] / g["lits"]).to_numpy()}))
    return (pd.concat(out, ignore_index=True) if out else
            pd.DataFrame(columns=["indicateur", "dep", "lits", "lits_sans_activite", "part"]))


def limites_sans_activite(s: pd.DataFrame) -> dict:
    """Limites des formes de lits dont des départements dépassent config.SAE_PART_SANS_ACTIVITE : {indicateur: limite},
    le signal « ! » posé sur ces départements, aucun lit retiré."""
    pc = lambda x: f"{x:.0%}".replace("%", "\u202f%")  # noqa: E731
    out = {}
    for iid, g in s[s["part"] > config.SAE_PART_SANS_ACTIVITE].groupby("indicateur"):
        def nb(v):
            return f"{v:,.0f}".replace(",", "\u202f")
        terr = {r.dep: (f"Dans ce département, {nb(r.lits_sans_activite)} des {nb(r.lits)} lits déclarés le sont par des "
                        "établissements qui n'y comptent aucune ou presque aucune journée dans l'année (occupation de moins de "
                        f"{pc(config.SAE_OCCUPATION_MIN)}) ; la source ne dit pas s'il s'agit d'une erreur de saisie, et "
                        "ces lits restent comptés.")
                for r in g.itertuples()}
        out[iid] = {"risque": "capacité sans activité",
                    "texte": (LIMITE_SAE + " Certains établissements déclarent des lits sans aucune ou presque aucune journée dans "
                              f"l'année (occupation de moins de {pc(config.SAE_OCCUPATION_MIN)}). Ils restent comptés, "
                              "comme la source les déclare ; un département dont plus de "
                              f"{pc(config.SAE_PART_SANS_ACTIVITE)} des lits viennent de tels établissements porte le "
                              "signal « ! »."),
                    "sources": config.LIMITES["sae"]["sources"], "territoires": terr}
    return out


def charge_par_discipline(q: pd.DataFrame, deps) -> tuple[pd.DataFrame, dict]:
    """File active ambulatoire (FIL_AMB, patients suivis seulement en ambulatoire dans l'année), CMP déclarés et
    psychiatres salariés en temps plein, par département et discipline, sur les seules lignes (établissement et
    discipline) qui déclarent à la fois au moins un CMP et une file active non nulle, dans le référentiel des
    départements : numérateur et dénominateur portent sur les mêmes établissements (audit du 16 décembre 2026, le
    rapport de toutes les files actives à tous les CMP donnait 910 au lieu de 881 pour les adultes). Renvoie aussi le
    nombre de CMP écartés faute de file active déclarée, par discipline."""
    q = q[q["dep"].isin(set(deps))]
    garde = (q["NB_CMP_SEUL"] > 0) & (q["FIL_AMB"] > 0)
    ecartes = {d: float(q.loc[~garde & (q["DIS"] == d) & (q["NB_CMP_SEUL"] > 0), "NB_CMP_SEUL"].sum())
               for d in ("GEN", "INF")}
    charge = (q[garde].groupby(["dep", "DIS"])[["FIL_AMB", "NB_CMP_SEUL", "ETPSAL_PKT"]].sum(min_count=1)
              .reset_index())
    return charge, ecartes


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
    dep_fi = _dep_fi(i)
    p["dep"] = departement_des_lignes(p, i)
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
                     (f"{len(ab)} ligne{'s' if len(ab) > 1 else ''}" if len(ab) else "aucune ligne")
                     + f", départements non diffusés : {', '.join(sorted(deps_ab)) or 'aucun'}")
    JOURNAL.controle("SAE, établissements de psychiatrie rattachés à un département du référentiel",
                     f"{p['dep'].isin(ref.deps['code']).mean():.1%}")
    # entité qui répond dans un autre département que l'activité : rangés au lieu de l'activité (audit du 16 décembre 2026)
    ecarts = ecarts_entite_activite(i)
    ecarts = ecarts[ecarts["fi"].isin(set(p["FI"]))]
    JOURNAL.controle("SAE, établissements de psychiatrie dont l'entité qui répond est dans un autre département que "
                     "l'activité, rangés au département de l'activité",
                     f"{len(ecarts)} : " + "; ".join(f"{str(r.rs).strip().title()} {r.dep} vers {r.dep_diff}"
                                                     for r in ecarts.itertuples()) if len(ecarts) else "aucun")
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
        # un département sans déclaration n'a pas de valeur, sa raison est écrite (« non déclaré à la SAE »), jamais un
        # 0 : la même règle que les formes de soins (_formes_et_statut). Mayotte publiait 0 place de jour et de nuit et
        # « non déclaré à la SAE » pour l'hôpital de jour (audit du 16 décembre 2026)
        somme = somme.reindex(pop_dep.index)
        somme = somme.where(somme > 0)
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
        s_reg = somme.groupby(dep_reg).sum(min_count=1)
        s_reg = s_reg.where(s_reg > 0).reindex(den_reg.index)
        v_reg = s_reg / den_reg * fac
        ctx["dep"][iid], ctx["reg"][iid] = v_dep, v_reg
        for niv, v, n in [("dep", v_dep, somme), ("reg", v_reg, s_reg)]:
            n = n.reindex(v.index).where(v.notna())
            lignes.append(pd.DataFrame({"niveau": niv, "code": v.index, "indicateur": iid, "valeur": v.to_numpy(),
                                        "nombre": n.to_numpy()}))
        lignes.append(pd.DataFrame({"niveau": ["FR"], "code": ["FR"], "indicateur": [iid],
                                    "valeur": [somme.sum() / den_dep.sum() * fac], "nombre": [somme.sum()]}))
        # département dont une déclaration est écartée : « non diffusé » sur sa fiche, avec la raison, jamais effacé ;
        # département ou région sans déclaration : « non déclaré à la SAE »
        ecarte = {d: "non diffusé, déclaration de psychologues écartée (erreur de saisie)"
                  for d in sorted(deps_ab)} if "ETP_PSY" in cols and deps_ab else {}
        non = {"dep": {**{c: config.SAE_NON_DECLARE for c in somme.index[somme.isna()]}, **ecarte},
               "reg": {c: config.SAE_NON_DECLARE for c in v_reg.index[v_reg.isna()]}}
        np_ = {"non_publies": {k: x for k, x in non.items() if x}} if any(non.values()) else {}
        defs.append({**np_, "id": iid, "libelle": lab, "unite": unite, "explication": expl + f" Année {meta.get('annee', '')}.",
                     "source": SOURCE, "famille": config.SANTE_MENTALE, "licence": "Licence Ouverte 2.0",
                     "population": config.POPULATION_INSEE,
                     "niveau_origine": "dep", "annee": meta.get("annee"), "groupe": config.GROUPE_HOPITAL_PSY})
    # soins hors de l'hospitalisation à temps plein et statut des lits (maquette validée le 12 décembre 2026)
    statut = _formes_et_statut(p, i, pop_dep, pop_reg, dep_reg, meta, ctx, defs, lignes)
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
    # dans le référentiel des départements seulement, comme les indicateurs : Saint-Pierre-et-Miquelon (9E) faisait
    # écrire 2 913 CMP dans la confrontation et 2 912 dans « Psychiatrie à l'hôpital » (audit du 16 décembre 2026)
    q = p[p["DIS"].isin(["GEN", "INF"]) & p["dep"].isin(ref.deps["code"])].copy()
    q["NB_CMP_SEUL"] = pd.to_numeric(q["NB_CMP_SEUL"], errors="coerce")
    cmp_dis = q.groupby(["dep", "DIS"])["NB_CMP_SEUL"].sum().unstack(fill_value=0)
    # CATTP déclarés de la même façon, pour confronter les CATTP recensés ici (16 octobre 2026)
    q["NB_CATTP"] = pd.to_numeric(q["NB_CATTP"], errors="coerce")
    cattp_dis = q.groupby(["dep", "DIS"])["NB_CATTP"].sum().unstack(fill_value=0)
    # file active ambulatoire et psychiatres salariés par discipline et département, pour la charge par CMP
    # (pipeline/structures_analyses.py, 15 octobre 2026)
    for col in ("FIL_AMB", "ETPSAL_PKT"):
        q[col] = pd.to_numeric(q[col], errors="coerce")
    charge, sans_file = charge_par_discipline(q, ref.deps["code"])
    JOURNAL.controle("Charge par CMP, CMP déclarés à la SAE écartés faute de file active ambulatoire déclarée par "
                     "leur établissement", f"adultes {sans_file['GEN']:.0f}, enfants {sans_file['INF']:.0f}")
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
    # département de l'activité de chaque établissement qui répond, la seule règle de rattachement de la SAE pour les
    # structures (lieux.departement_sae, audit du 16 décembre 2026 : le numéro FINESS donnait 75 pour Saint-Jean-de-Dieu)
    dep_sites = {str(fi).strip().zfill(9): d for fi, d in dep_fi.dropna().items()}
    # sites qui déclarent des lits d'hospitalisation à temps plein, par discipline, pour recouper l'hospitalisation
    # complète du ROR de la même façon (23 novembre 2026)
    q["CAP_HTP"] = pd.to_numeric(q["CAP_HTP"], errors="coerce")
    htp_sites = {d: set(q.loc[(q["DIS"] == d) & (q["CAP_HTP"] > 0), "FI"].astype(str).str.strip().str.zfill(9))
                 for d in ("GEN", "INF")}
    # psychiatres salariés en temps plein par établissement géographique, ligne totale (somme exacte des disciplines
    # GEN, INF et PEN) et milieu pénitentiaire, pour les rapprocher du répertoire RPPS établissement par établissement
    # (structures_analyses.equipes_etablissements, maquette validée le 11 décembre 2026)
    e = p[p["DIS"].isin(["TOT", "PEN"])].copy()
    e["ETPSAL_PKT"] = pd.to_numeric(e["ETPSAL_PKT"], errors="coerce")
    e["FI"] = e["FI"].astype(str).str.strip().str.zfill(9)
    etp_fi = e.pivot_table(index="FI", columns="DIS", values="ETPSAL_PKT", aggfunc="sum").reindex(columns=["TOT", "PEN"])
    etp_fi.columns = ["etp_psychiatres", "etp_psychiatres_penitentiaire"]
    une_e = e.drop_duplicates("FI").set_index("FI")
    etp_fi["ej_sae"] = une_e["FI_EJ"].astype(str).str.strip().str.zfill(9).reindex(etp_fi.index)
    etp_fi["nom_sae"] = une_e["RS"].reindex(etp_fi.index) if "RS" in une_e else None
    etp_fi["dep_siege"] = une_e["dep"].reindex(etp_fi.index)
    # le même champ que les indicateurs : les établissements d'un territoire hors du référentiel (Saint-Pierre-et-
    # Miquelon, code 9E de la SAE) ne sont comptés ni ici ni dans psychiatrie_hopital.csv (relecture du 14 décembre 2026)
    hors = ~etp_fi["dep_siege"].isin(ref.deps["code"])
    JOURNAL.controle("SAE, établissements de psychiatrie hors du référentiel des départements, écartés des équipes comme "
                     "des indicateurs", f"{int(hors.sum())} ({', '.join(sorted(set(etp_fi.loc[hors, 'dep_siege'].astype(str)))) or 'aucun'})")
    etp_fi = etp_fi[~hors]
    etp_fi.index.name = "fi"
    table = pd.concat(lignes, ignore_index=True)
    # garde-fou : une valeur départementale au-delà de dix fois la médiane des départements signale une déclaration
    # à revoir (la plus haute, après correction, est à 3,9 fois ; relecture du 11 décembre 2026). Trois formes de soins
    # déclarées par peu d'établissements ont un plafond relevé, leur écart vérifié établissement par établissement
    # (config.SAE_ECART_MEDIANE_VERIFIE, 12 décembre 2026) ; la part du privé lucratif, souvent nulle, n'a pas de médiane
    # qui s'y prête
    td = table[(table["niveau"] == "dep") & (table["indicateur"] != config.SAE_PART_PRIVE_LUCRATIF)].dropna(subset=["valeur"])
    rapport = td.groupby("indicateur")["valeur"].agg(lambda v: v.max() / v.median() if v.median() else float("nan"))
    plafond = pd.Series({iid: plafond_ecart(iid) for iid in rapport.index})
    depasse = rapport[rapport > plafond]
    noms = {d["id"]: d["libelle"] for d in defs}
    JOURNAL.controle("SAE, plus haute valeur départementale rapportée à la médiane des départements (au plus "
                     f"{config.SAE_ECART_MEDIANE_MAX}, plafond vérifié pour {len(config.SAE_ECART_MEDIANE_VERIFIE)} formes)",
                     (f"à revoir : {', '.join(noms.get(x, x).lower() for x in depasse.index)}" if len(depasse) else
                      f"{(rapport / plafond).max():.0%} du plafond au plus "
                      f"({noms.get((rapport / plafond).idxmax(), 'indicateur de la SAE').split(',')[0].lower()})"))
    return {"contexte": {niv: pd.DataFrame(v) for niv, v in ctx.items()}, "defs": defs,
            "table": table, "annee": meta.get("annee"), "cmp_disciplines": cmp_dis, "cattp_disciplines": cattp_dis, "charge_disciplines": charge,
            "etablissements": ej, "hdj_sites": hdj_sites, "dep_sites": dep_sites,
            "htp_sites": htp_sites, "etp_psychiatres_sites": etp_fi, "statut_lits": statut}


def plafond_ecart(iid: str) -> float:
    """Plafond du garde-fou des déclarations pour un indicateur de la SAE, en fois la médiane des départements."""
    return (config.SAE_ECART_MEDIANE_VERIFIE.get(iid) or (config.SAE_ECART_MEDIANE_MAX,))[0]


def _formes_et_statut(p, ident, pop_dep, pop_reg, dep_reg, meta, ctx, defs, lignes) -> pd.DataFrame:
    """Soins de psychiatrie hors de l'hospitalisation à temps plein (config.SAE_FORMES, lignes adultes et enfants) et
    part des lits à temps plein dans le privé à but lucratif. Ajoute leurs valeurs, leurs lignes et leurs définitions,
    et renvoie les lits à temps plein par statut et par département. Un département sans déclaration d'une forme n'a
    pas de valeur et sa raison est écrite (« non déclaré à la SAE »), jamais un 0."""
    annee = meta.get("annee", "")
    q = p[p["DIS"].isin(config.SAE_DISCIPLINES_FORMES)].copy()
    unites = {g: u for g, _l, u in config.SAE_FORMES_GROUPES}
    expl_groupe = {
        "lits": "Lits installés au 31 décembre, en psychiatrie des adultes et de l'enfant et de l'adolescent.",
        "places": "Places installées au 31 décembre, en psychiatrie des adultes et de l'enfant et de l'adolescent.",
        "actes": "Actes de psychiatrie des adultes et de l'enfant et de l'adolescent déclarés dans l'année. Un acte "
                 "n'est pas un patient."}
    noms_formes = {iid: lab for iid, _c, _l, lab, _g in config.SAE_FORMES}
    for iid, col, _ligne, lab, groupe in config.SAE_FORMES:
        # une colonne absente d'un millésime (CAP_HAD n'est plus dans la SAE 2025) : la forme est écartée et notée,
        # jamais montrée à 0 (12 décembre 2026)
        if col not in q.columns:
            JOURNAL.note("DREES, SAE psychiatrie", "ignoré",
                         f"« {lab} » ne sont plus dans le bordereau de psychiatrie de la SAE {annee}, non calculées pour ce "
                         "millésime")
            continue
        q[col] = pd.to_numeric(q[col], errors="coerce")
        somme = q.groupby("dep")[col].sum(min_count=1).reindex(pop_dep.index)
        somme = somme.where(somme > 0)
        fac = 1e3 if "1 000" in unites[groupe] else 1e5
        v_dep = somme / pop_dep * fac
        s_reg = somme.groupby(dep_reg).sum(min_count=1)
        s_reg = s_reg.where(s_reg > 0).reindex(pop_reg.index)
        v_reg = s_reg / pop_reg * fac
        ctx["dep"][iid], ctx["reg"][iid] = v_dep, v_reg
        for niv, v, n in [("dep", v_dep, somme), ("reg", v_reg, s_reg)]:
            lignes.append(pd.DataFrame({"niveau": niv, "code": v.index, "indicateur": iid, "valeur": v.to_numpy(),
                                        "nombre": n.reindex(v.index).to_numpy()}))
        lignes.append(pd.DataFrame({"niveau": ["FR"], "code": ["FR"], "indicateur": [iid],
                                    "valeur": [somme.sum() / pop_dep.sum() * fac], "nombre": [somme.sum()]}))
        non = {niv: {c: config.SAE_NON_DECLARE for c in v.index[v.isna()]} for niv, v in (("dep", v_dep), ("reg", v_reg))}
        defs.append({"non_publies": {k: x for k, x in non.items() if x}, "id": iid, "libelle": lab,
                     "unite": unites[groupe], "explication": expl_groupe[groupe] + f" Année {annee}.",
                     "source": SOURCE, "famille": config.SANTE_MENTALE, "licence": "Licence Ouverte 2.0",
                     "population": config.POPULATION_INSEE, "niveau_origine": "dep", "annee": annee,
                     "groupe": config.GROUPE_HOPITAL_PSY})
    # lits déclarés sans activité : comptés, signalés (relecture du 14 décembre 2026)
    sa = capacites_sans_activite(p)
    for iid, lim in limites_sans_activite(sa).items():
        config.LIMITES[iid] = dict(lim, nom=f"{noms_formes.get(iid, iid)}, lits sans activité (SAE)")
        config.LIMITES_COURT[iid] = ("Des lits sont déclarés sans aucune ou presque aucune journée dans l'année ; ils restent "
                                     "comptés, et le département concerné porte le signal « ! ».")
    sig = sa[sa["part"] > config.SAE_PART_SANS_ACTIVITE]
    pc = lambda x: f"{x:.0%}".replace("%", " %")  # noqa: E731
    JOURNAL.controle(f"SAE, départements dont plus de {pc(config.SAE_PART_SANS_ACTIVITE)} des lits d'une forme viennent "
                     f"de lignes occupées à moins de {pc(config.SAE_OCCUPATION_MIN)} (comptés, signalés)",
                     f"{len(sig)} : " + ", ".join(f"{noms_formes.get(r.indicateur, r.indicateur).lower()} {r.dep}"
                                                   for r in sig.itertuples()) if len(sig) else "aucun")
    JOURNAL.controle("SAE, actes en détention (ligne du milieu pénitentiaire) écartés des actes à domicile",
                     f"{pd.to_numeric(p.loc[p['DIS'] == 'PEN', 'ACT_AD'], errors='coerce').sum():,.0f}".replace(",", " "))
    # lits à temps plein selon le statut juridique de l'établissement (ligne totale)
    stjr = ident.drop_duplicates("fi").set_index("fi")["stjr"].str.strip()
    t = p[p["DIS"] == "TOT"].copy()
    t["CAP_HTP"] = pd.to_numeric(t["CAP_HTP"], errors="coerce")
    t["statut"] = t["FI"].map(stjr).map(config.SAE_STATUTS)
    JOURNAL.controle("SAE, lits à temps plein dont le statut de l'établissement est connu",
                     f"{t.loc[t['statut'].notna(), 'CAP_HTP'].sum() / t['CAP_HTP'].sum():.1%}")
    st = (t.groupby(["dep", "statut"])["CAP_HTP"].sum().unstack(fill_value=0)
          .reindex(index=pop_dep.index, columns=list(config.SAE_STATUTS.values()), fill_value=0))
    iid = config.SAE_PART_PRIVE_LUCRATIF
    for niv, s in (("dep", st), ("reg", st.groupby(dep_reg).sum().reindex(pop_reg.index, fill_value=0))):
        tot = s.sum(axis=1)
        v = (s["prive_lucratif"] / tot.where(tot > 0) * 100)
        ctx[niv][iid] = v
        lignes.append(pd.DataFrame({"niveau": niv, "code": v.index, "indicateur": iid, "valeur": v.to_numpy(),
                                    "nombre": s["prive_lucratif"].where(tot > 0).to_numpy()}))
    lignes.append(pd.DataFrame({"niveau": ["FR"], "code": ["FR"], "indicateur": [iid],
                                "valeur": [st["prive_lucratif"].sum() / st.to_numpy().sum() * 100],
                                "nombre": [st["prive_lucratif"].sum()]}))
    defs.append({"id": iid, "libelle": "Part des lits de psychiatrie à temps plein dans le privé à but lucratif",
                 "unite": "% des lits à temps plein",
                 "explication": "Lits d'hospitalisation à temps plein en psychiatrie (adultes, enfants et adolescents, "
                                "milieu pénitentiaire) des établissements privés à but lucratif, rapportés à tous les lits "
                                "à temps plein du territoire. Une clinique accueille aussi des patients d'autres "
                                f"départements. Année {annee}.",
                 "source": SOURCE, "famille": config.SANTE_MENTALE, "licence": "Licence Ouverte 2.0",
                 "niveau_origine": "dep", "annee": annee, "groupe": config.GROUPE_HOPITAL_PSY})
    return st
