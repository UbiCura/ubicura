"""Analyses complémentaires des structures de soins (accord du 15 octobre 2026), réglées par type dans config
pour servir aussi aux structures vérifiées plus tard.

1. Sensibilité au niveau de confirmation. Les résultats clés (nombre, distance des habitants, comparaison des
   départements, inégalités selon le niveau de vie) sont recalculés avec les seules structures confirmées par une
   source indépendante de FINESS et du ROR, et l'on dit si la conclusion change.
2. Double éloignement. Part des habitants qui vivent dans une intercommunalité sans professionnel déclaré et à plus de
   config.DOUBLE_ELOIGNEMENT_KM d'une structure du même champ (config.DOUBLE_ELOIGNEMENT_CHAMPS).
3. Charge par CMP d'après la SAE. File active ambulatoire et psychiatres salariés en temps plein rapportés aux CMP que
   les établissements déclarent, par département et discipline, une seule source pour le numérateur et le dénominateur.
4. Zones d'éloignement contiguës. Moran local des distances médianes par intercommunalité, correction de
   Benjamini-Hochberg (types du registre portant « zones »).
5. Les psychiatres salariés du répertoire RPPS rapprochés, établissement par établissement, des temps plein déclarés à
   la SAE (maquette « Les équipes des structures dans le répertoire RPPS », validée le 11 décembre 2026).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, lieux_profil
from .util import JOURNAL, entier_fr, log

# niveaux de confirmation indépendants de FINESS et du ROR (pipeline/confirmation.py). « examinee » (vérification à la
# main sans source officielle) n'en fait pas partie, par prudence.
CONFIRMES = {"etablissement", "source_publique", "has_sirene", "has", "sirene", "principal"}


def _confirmees(lieux: pd.DataFrame) -> pd.DataFrame:
    """Structures gardées pour l'analyse de sensibilité, celles des types qui ont un niveau de confirmation seulement si
    elles sont confirmées, toutes les autres telles quelles."""
    if "confirmation" not in lieux:
        return lieux
    a_niveau = set(lieux.loc[lieux["confirmation"].notna(), "type"])
    garde = ~lieux["type"].isin(a_niveau) | lieux["confirmation"].isin(CONFIRMES)
    return lieux[garde]


def _mediane(x, w):
    if w.sum() <= 0:
        return np.nan
    from .analyses import mediane_ponderee
    return mediane_ponderee(x, w)


def sensibilite(L: dict, ref, centres: dict | None, ctx_epci: pd.DataFrame | None, rng) -> pd.DataFrame | None:
    """Résultats clés avec toutes les structures et avec les seules structures confirmées (types de
    registre, analyse « sensibilite »). Une ligne par mesure, avec la conclusion de chaque version."""
    if not L or not centres:
        return None
    from scipy import stats
    from . import lieux as lieux_mod
    x = L["lieux"]
    types = [t for t in lieux_profil.types_avec("sensibilite") if t in set(x["type"])]
    if not types or "confirmation" not in x:
        return None
    sous = _confirmees(x)
    d_tout = L["distances_communes"]
    d_conf = lieux_mod.distances(sous[sous["type"].isin(types)], ref, centres)
    com = ref.communes.set_index("code")
    pop = com["pop"].astype(float).reindex(d_tout.index).fillna(0).to_numpy()
    dep_c = com["dep"].reindex(d_tout.index)
    pop_dep = ref.deps.set_index("code")["pop"].astype(float)
    lignes = []
    lib = {t[0]: t[1] for t in config.LIEUX_TYPES}
    for t in types:
        n_t, n_c = int((x["type"] == t).sum()), int((sous["type"] == t).sum())
        lignes.append({"type": t, "mesure": "Nombre de structures, France", "toutes": n_t, "confirmees": n_c,
                       "conclusion_identique": True})
        a, b = d_tout[t].to_numpy(), d_conf[t].reindex(d_tout.index).to_numpy()
        ma, mb = _mediane(a, pop), _mediane(b, pop)
        pa, pb = float(pop[a > 20].sum() / pop.sum()), float(pop[b > 20].sum() / pop.sum())
        lignes.append({"type": t, "mesure": "Distance médiane des habitants (km), France", "toutes": ma,
                       "confirmees": mb, "conclusion_identique": abs(mb - ma) < 1})
        lignes.append({"type": t, "mesure": "Part des habitants à plus de 20 km", "toutes": pa, "confirmees": pb,
                       "conclusion_identique": abs(pb - pa) < .02})
        # rang des départements, structures pour 100 000 habitants et distance médiane
        c_t = x[x["type"] == t].groupby("dep").size().reindex(pop_dep.index).fillna(0) / pop_dep * 1e5
        c_c = sous[sous["type"] == t].groupby("dep").size().reindex(pop_dep.index).fillna(0) / pop_dep * 1e5
        rho = stats.spearmanr(c_t, c_c, nan_policy="omit")[0]
        lignes.append({"type": t, "mesure": "Classement des départements, structures pour 100 000 habitants "
                       "(corrélation de rang entre les deux versions)", "toutes": 1.0, "confirmees": float(rho),
                       "conclusion_identique": rho >= .9})
        md_t = pd.Series({d: _mediane(a[(dep_c == d).to_numpy()], pop[(dep_c == d).to_numpy()]) for d in pop_dep.index})
        md_c = pd.Series({d: _mediane(b[(dep_c == d).to_numpy()], pop[(dep_c == d).to_numpy()]) for d in pop_dep.index})
        rho_d = stats.spearmanr(md_t, md_c, nan_policy="omit")[0]
        lignes.append({"type": t, "mesure": "Classement des départements, distance médiane des habitants "
                       "(corrélation de rang entre les deux versions)", "toutes": 1.0, "confirmees": float(rho_d),
                       "conclusion_identique": rho_d >= .9})
    # inégalités selon le niveau de vie, indice de concentration des habitants-kilomètres
    if ctx_epci is not None and "revenu_median" in ctx_epci:
        L_conf = dict(L, lieux=sous, distances_communes=d_tout.assign(**{t: d_conf[t].reindex(d_tout.index) for t in types}))
        i_t = (L.get("inegalites") or {}).get("concentration")
        i_c = (lieux_mod.inegalites_distances(L_conf, ref, ctx_epci, rng, cle="confirmees") or {}).get("concentration")
        if isinstance(i_t, pd.DataFrame) and isinstance(i_c, pd.DataFrame) and len(i_t) and len(i_c):
            for t in types:
                a_, b_ = i_t[i_t["type"] == t], i_c[i_c["type"] == t]
                if a_.empty or b_.empty:
                    continue
                a_, b_ = a_.iloc[0], b_.iloc[0]
                sens = lambda r: "net" if (r["ic95_bas"] > 0 or r["ic95_haut"] < 0) else "pas net"  # noqa: E731
                lignes.append({"type": t, "mesure": "Éloignement selon le niveau de vie (indice de concentration)",
                               "toutes": float(a_["indice_concentration"]), "confirmees": float(b_["indice_concentration"]),
                               "conclusion_identique": sens(a_) == sens(b_)
                               and np.sign(a_["indice_concentration"]) == np.sign(b_["indice_concentration"])})
    out = pd.DataFrame(lignes)
    out.insert(1, "libelle_type", out["type"].map(lib))
    diff = out[~out["conclusion_identique"]]
    JOURNAL.controle("Sensibilité des résultats au niveau de confirmation des structures",
                     f"{len(out) - len(diff)} résultats sur {len(out)} gardent la même conclusion avec les seules "
                     f"structures confirmées" + (", à signaler, " + "; ".join(
                         # libellé entier (adultes ou enfants) et mesure entière, sans la parenthèse de méthode :
                         # « CATTP classement des départements » écrit deux fois ne se lisait pas (relecture du 21
                         # novembre 2026)
                         f"{lib[r.type]} : {r.mesure.split(' (corrélation')[0][0].lower()}"
                         f"{r.mesure.split(' (corrélation')[0][1:]}" for r in diff.itertuples())
                         if len(diff) else ""))
    return out


def double_eloignement(agg, L: dict, ref) -> pd.DataFrame | None:
    """Pour chaque champ du double éloignement (lieux_profil.champs_double_eloignement), part des habitants dont
    l'intercommunalité ne compte aucun de ces professionnels déclarés et dont la commune est à plus de
    config.DOUBLE_ELOIGNEMENT_KM de la plus proche de ces structures. France, régions et départements."""
    if not L or agg is None:
        return None
    from .analyses import tables
    dist = L["distances_communes"]
    n, _dens, _pop = tables(agg, ref, "epci", "all")
    com = ref.communes.set_index("code").reindex(dist.index)
    pop = com["pop"].astype(float).fillna(0)
    lignes = []
    for cle_, (profs, types, lib) in lieux_profil.champs_double_eloignement().items():
        profs = [p for p in profs if p in n]
        types = [t for t in types if t in dist]
        if not profs or not types:
            continue
        sans = (n[profs].sum(axis=1) == 0)
        sans_c = com["epci"].map(sans).fillna(False).astype(bool)
        loin_c = dist[types].min(axis=1) > config.DOUBLE_ELOIGNEMENT_KM
        for niv in ("fr", "reg", "dep"):
            grp = pd.Series("FR", index=dist.index) if niv == "fr" else com[niv]
            for code, idx in grp.groupby(grp).groups.items():
                w = pop.loc[idx]
                if w.sum() <= 0:
                    continue
                s_, l_ = sans_c.loc[idx], loin_c.loc[idx]
                lignes.append({"champ": cle_, "libelle": lib, "niveau": niv, "code": code, "population": w.sum(),
                               "part_sans_professionnel": float(w[s_].sum() / w.sum()),
                               "part_loin_structure": float(w[l_].sum() / w.sum()),
                               "part_double_eloignement": float(w[s_ & l_].sum() / w.sum()),
                               "habitants_double_eloignement": float(w[s_ & l_].sum())})
    out = pd.DataFrame(lignes)
    if len(out):
        noms = {"reg": ref.regs.set_index("code")["nom"], "dep": ref.deps.set_index("code")["nom"]}             if "nom" in ref.regs and "nom" in ref.deps else {}
        out["nom"] = [noms[n].get(c, c) if n in noms else "France" for n, c in zip(out["niveau"], out["code"])]
        fr = out[out["niveau"] == "fr"]
        JOURNAL.controle("Double éloignement (aucun professionnel déclaré dans l'intercommunalité et structure à plus "
                         f"de {config.DOUBLE_ELOIGNEMENT_KM} km)",
                         ", ".join(f"{r.libelle} {r.part_double_eloignement:.1%}".replace(".", ",")
                                   for r in fr.itertuples()))
    return out


def charge_cmp(sae: dict | None, ref) -> pd.DataFrame | None:
    """File active ambulatoire et psychiatres salariés en temps plein par CMP déclaré à la SAE, par département (de
    l'activité de l'établissement, DEP_DIFF de la SAE), région et France, adultes (psychiatrie générale) et enfants (infanto-juvénile)."""
    if not sae or not isinstance(sae.get("charge_disciplines"), pd.DataFrame):
        return None
    c = sae["charge_disciplines"].copy()
    dep_reg = ref.deps.set_index("code")["reg"]
    c["reg"] = c["dep"].map(dep_reg)
    lignes = []
    for niv in ("fr", "reg", "dep"):
        g = c.assign(code="FR" if niv == "fr" else c[niv])
        s = g.groupby(["code", "DIS"])[["FIL_AMB", "NB_CMP_SEUL", "ETPSAL_PKT"]].sum(min_count=1).reset_index()
        for r in s.itertuples():
            ncmp = r.NB_CMP_SEUL
            lignes.append({"niveau": niv, "code": r.code, "public": {"GEN": "adultes", "INF": "enfants"}.get(r.DIS, r.DIS),
                           "cmp_sae": ncmp, "file_active_ambulatoire": r.FIL_AMB, "etp_psychiatres": r.ETPSAL_PKT,
                           "patients_par_cmp": r.FIL_AMB / ncmp if ncmp and ncmp > 0 else np.nan,
                           "etp_psychiatres_par_cmp": r.ETPSAL_PKT / ncmp if ncmp and ncmp > 0 else np.nan})
    out = pd.DataFrame(lignes)
    fr = out[out["niveau"] == "fr"]
    JOURNAL.controle("Charge par CMP déclaré à la SAE (file active ambulatoire, psychiatres en équivalents temps plein)",
                     # arrondi à la dizaine, comme le texte du rapport : 910 et 911 se lisaient dans le même document
                     # (audit du 16 décembre 2026)
                     ", ".join(f"{r.public} {round(r.patients_par_cmp, -1):,.0f} patients et {r.etp_psychiatres_par_cmp:.1f} ETP "
                               f"de psychiatres par CMP".replace(",", " ").replace(".", ",") for r in fr.itertuples()))
    return out


def zones_eloignement(ctx_epci: pd.DataFrame | None, voisins: dict | None, rng=None) -> pd.DataFrame | None:
    """Zones où l'éloignement se concentre. Moran global et local des distances médianes des habitants à la structure
    la plus proche, par intercommunalité (types du registre portant « zones »), Benjamini-Hochberg par type."""
    if ctx_epci is None or not voisins or "epci" not in voisins:
        return None
    from .analyses import benjamini_hochberg, moran, moran_local, tirage
    out = []
    for t in lieux_profil.types_avec("zones"):
        col = f"dist_{t}"
        if col not in ctx_epci:
            continue
        v = np.log1p(ctx_epci[col].dropna())
        r = moran_local(v, voisins["epci"])
        if r.empty:
            continue
        I, p = moran(v, voisins["epci"], rng=tirage("zones_eloignement", t))
        r["q_bh"] = benjamini_hochberg(r["p"])
        r["zone"] = np.where(r["q_bh"] < .05, r["type"].map({"HH": "eloignement_groupe", "LL": "proximite_groupee",
                                                           "HL": "eloigne_isole", "LH": "proche_isole"}),
                             "non_significatif")
        r.insert(0, "type_structure", t)
        r["distance_mediane_km"] = r["code"].map(ctx_epci[col])
        r["moran_global"], r["p_moran_global"] = I, p
        out.append(r)
    if not out:
        return None
    z = pd.concat(out, ignore_index=True)
    lib = {x[0]: x[1] for x in config.LIEUX_TYPES}
    JOURNAL.controle("Zones d'éloignement contiguës (Moran local des distances, Benjamini-Hochberg)",
                     ", ".join(f"{lib[t].split(',')[0]} {int((g['zone'] == 'eloignement_groupe').sum())} "
                               f"intercommunalités, Moran global {g['moran_global'].iloc[0]:.2f}".replace(".", ",")
                               for t, g in z.groupby("type_structure")))
    return z


# types dont un numéro FINESS propre désigne une consultation ou un soin de jour, pour dire sous quel numéro les
# psychiatres salariés sont déclarés
TYPES_AMBULATOIRES = ("lieu_cmp", "lieu_cmp_adultes", "lieu_cmp_enfants", "lieu_cattp", "lieu_hdj_psy_adultes",
                      "lieu_hdj_psy_enfants")
PSYCHIATRES = ("psychiatre", "pedopsychiatre")
LIEUX_ACTIVITE = {"site_hospitalier_sae": "sous le numéro d'un site hospitalier déclaré à la SAE",
                  "numero_propre_structure": "sous le numéro propre d'un CMP, d'un CATTP ou d'un hôpital de jour",
                  "numero_partage_structure": "sous un numéro que plusieurs CMP, CATTP ou hôpitaux de jour partagent",
                  "autre_site": "sous un autre numéro"}


# types montrés dans le tableau de la page méthode, dans cet ordre
TYPES_EQUIPES = ("lieu_cmp_adultes", "lieu_cmp_enfants", "lieu_cattp", "lieu_hdj_psy_adultes", "lieu_hdj_psy_enfants",
                 "lieu_hc_psy_adultes", "lieu_hc_psy_enfants")


def equipes_structures(lieux_soins: pd.DataFrame) -> pd.DataFrame:
    """Par type de structure, en France et par département : structures recensées, structures où le répertoire permet
    la mesure (numéro FINESS propre, seule sous ce numéro dans sa commune, colonnes declares_* renseignées), et parmi
    elles celles qui ont au moins un psychiatre (spécialité ordinale de psychiatrie ou de pédopsychiatrie), un
    psychologue, un infirmier déclaré à leur adresse, ou aucun des trois. Lit lieux_soins.csv tel qu'il est écrit."""
    t = lieux_soins[lieux_soins["type"].isin(TYPES_EQUIPES)]
    num = {c: pd.to_numeric(t[c], errors="coerce") if c in t else pd.Series(np.nan, index=t.index)
           for c in ("declares_psychiatre", "declares_pedopsychiatre", "declares_psychologue", "declares_infirmier")}
    mes = num["declares_psychiatre"].notna()
    psy = (num["declares_psychiatre"].fillna(0) + num["declares_pedopsychiatre"].fillna(0)) > 0
    pso, inf = num["declares_psychologue"].fillna(0) > 0, num["declares_infirmier"].fillna(0) > 0
    d = pd.DataFrame({"type": t["type"], "dep": t["dep"].astype(str), "mesurable": mes, "psy": mes & psy,
                      "pso": mes & pso, "inf": mes & inf, "aucun": mes & ~psy & ~pso & ~inf})
    lignes = []
    for niv, g in (("fr", d.assign(code="FR")), ("dep", d.assign(code=d["dep"]))):
        s = g.groupby(["code", "type"]).agg(structures=("mesurable", "size"), mesurables=("mesurable", "sum"),
                                            avec_psychiatre=("psy", "sum"), sans_aucun_des_trois=("aucun", "sum"),
                                            avec_psychologue=("pso", "sum"), avec_infirmier=("inf", "sum"))
        lignes.append(s.reset_index().assign(niveau=niv))
    out = pd.concat(lignes, ignore_index=True)
    out["ordre"] = out["type"].map({k: i for i, k in enumerate(TYPES_EQUIPES)})
    out = out.sort_values(["niveau", "code", "ordre"], key=lambda c: c.map({"fr": 0, "dep": 1}) if c.name == "niveau"
                          else c).drop(columns="ordre")
    cols = ["niveau", "code", "type", "structures", "mesurables", "avec_psychiatre", "sans_aucun_des_trois",
            "avec_psychologue", "avec_infirmier"]
    out = out[cols].reset_index(drop=True)
    fr = out[(out["niveau"] == "fr") & (out["type"] == "lieu_cmp_adultes")]
    if len(fr):
        r = fr.iloc[0]
        JOURNAL.controle("Équipes des structures dans le répertoire RPPS, CMP pour adultes",
                         f"{entier_fr(r.mesurables)} mesurables sur {entier_fr(r.structures)}, "
                         f"{entier_fr(r.avec_psychiatre)} avec au moins un psychiatre déclaré, "
                         f"{entier_fr(r.sans_aucun_des_trois)} sans psychiatre, psychologue ni infirmier déclaré")
    return out


def equipes_etablissements(L: dict, act: pd.DataFrame | None, sae: dict | None,
                           fin: pd.DataFrame | None) -> pd.DataFrame | None:
    """Psychiatres salariés que le répertoire RPPS rattache à chaque établissement gestionnaire (entité juridique
    actuelle de FINESS), face aux psychiatres salariés en temps plein qu'il déclare à la SAE (ligne totale, hors
    internes). Une personne est rattachée à l'établissement quand son activité salariée est déclarée sous le numéro
    d'un site de cet établissement dans FINESS ou d'un site qu'il déclare à la SAE. Personnes distinctes par
    établissement ; la ligne « fr » compte chaque personne une fois. Les colonnes activites_* disent sous quel numéro
    les activités sont déclarées. La même extraction du répertoire sert aux colonnes declares_* des structures."""
    if act is None or not sae or not isinstance(sae.get("etp_psychiatres_sites"), pd.DataFrame):
        return None
    s = sae["etp_psychiatres_sites"].copy()
    ej_fin = pd.Series(dtype=str)
    if fin is not None and {"nofinesset", "nofinessej"} <= set(fin.columns):
        ej_fin = fin.drop_duplicates("nofinesset").set_index("nofinesset")["nofinessej"]
    # chaque site de la SAE ramené à son entité juridique actuelle dans FINESS, celle de la SAE sinon (fusions)
    s["ej"] = pd.Series(s.index.map(ej_fin), index=s.index).fillna(s["ej_sae"]) if len(ej_fin) else s["ej_sae"]
    etp = s.groupby("ej")[["etp_psychiatres", "etp_psychiatres_penitentiaire"]].sum(min_count=1)
    etp = etp[etp["etp_psychiatres"] > 0]
    site_ej = s.loc[s["ej"].isin(etp.index), "ej"]
    a = act[act["prof"].astype(str).isin(PSYCHIATRES) & (act["mode"].astype(str) == "sal")]
    a = a[["id", "finess"]].assign(finess=a["finess"].astype(str).str.strip())
    ej_a = a["finess"].map(ej_fin) if len(ej_fin) else pd.Series(np.nan, index=a.index)
    ej_a = ej_a.where(ej_a.isin(etp.index), a["finess"].map(site_ej))
    a = a.assign(ej=ej_a)[ej_a.notna()].drop_duplicates(["id", "finess", "ej"])
    lx = L.get("lieux") if L else None
    pros = L.get("pros") if L else None
    propres, partages = set(), set()
    if isinstance(lx, pd.DataFrame) and "finess" in lx:
        amb = lx[lx["type"].isin(TYPES_AMBULATOIRES) & lx["finess"].notna()]
        part = (amb["lieu"].map(pros["partage_par"]) if isinstance(pros, pd.DataFrame) and "partage_par" in pros
                else pd.Series(1, index=amb.index)).fillna(1)
        propres = set(amb.loc[part == 1, "finess"].astype(str))
        partages = set(amb.loc[part > 1, "finess"].astype(str)) - propres
    sites_sae = set(s.index)
    a["lieu_activite"] = np.select([a["finess"].isin(propres), a["finess"].isin(sites_sae), a["finess"].isin(partages)],
                                   ["numero_propre_structure", "site_hospitalier_sae", "numero_partage_structure"],
                                   "autre_site")
    t = etp.join(a.groupby("ej")["id"].nunique().rename("psychiatres_rpps"), how="left")
    t["psychiatres_rpps"] = t["psychiatres_rpps"].fillna(0).astype(int)
    lieux_act = a.groupby(["ej", "lieu_activite"]).size().unstack(fill_value=0).reindex(columns=list(LIEUX_ACTIVITE),
                                                                                         fill_value=0)
    t = t.join(lieux_act.add_prefix("activites_"), how="left").fillna({f"activites_{k}": 0 for k in LIEUX_ACTIVITE})
    t["personnes_par_temps_plein"] = t["psychiatres_rpps"] / t["etp_psychiatres"]
    t["nom"] = s.groupby("ej")["nom_sae"].first().reindex(t.index)
    t["dep_siege"] = s.groupby("ej")["dep_siege"].first().reindex(t.index)
    t.index.name = "ej"
    t = t.reset_index().assign(niveau="etablissement")
    deux = int((a.groupby("id")["ej"].nunique() > 1).sum())
    fr = {"niveau": "fr", "ej": "FR", "nom": "France", "annee_sae": sae.get("annee"),
          "etp_psychiatres": t["etp_psychiatres"].sum(),
          "etp_psychiatres_penitentiaire": t["etp_psychiatres_penitentiaire"].sum(),
          "psychiatres_rpps": int(a["id"].nunique()), "psychiatres_dans_deux_etablissements_ou_plus": deux,
          "personnes_par_temps_plein": t["personnes_par_temps_plein"].median(),
          "personnes_par_temps_plein_q1": t["personnes_par_temps_plein"].quantile(.25),
          "personnes_par_temps_plein_q3": t["personnes_par_temps_plein"].quantile(.75),
          "etablissements": len(t), "etablissements_sans_psychiatre_rpps": int((t["psychiatres_rpps"] == 0).sum()),
          "etp_etablissements_sans_psychiatre_rpps": t.loc[t["psychiatres_rpps"] == 0, "etp_psychiatres"].sum(),
          **{f"activites_{k}": int(t[f"activites_{k}"].sum()) for k in LIEUX_ACTIVITE}}
    out = pd.concat([pd.DataFrame([fr]), t], ignore_index=True)
    for c in ["psychiatres_rpps", "psychiatres_dans_deux_etablissements_ou_plus", "etablissements",
              "etablissements_sans_psychiatre_rpps"] + [f"activites_{k}" for k in LIEUX_ACTIVITE]:
        out[c] = out[c].round().astype("Int64")
    n_act = sum(fr[f"activites_{k}"] for k in LIEUX_ACTIVITE)
    JOURNAL.controle("Psychiatres salariés du répertoire rapprochés des temps plein déclarés à la SAE, établissement par "
                     "établissement",
                     f"{entier_fr(len(t))} établissements, {entier_fr(round(fr['etp_psychiatres']))} temps plein, "
                     f"{entier_fr(fr['psychiatres_rpps'])} personnes distinctes ({entier_fr(deux)} dans deux "
                     f"établissements ou plus), {str(round(fr['personnes_par_temps_plein'], 2)).replace('.', ',')} personne par temps plein pour "
                     f"l'établissement médian, {fr['etablissements_sans_psychiatre_rpps']} établissements sans psychiatre "
                     "rattaché ; activités " + ", ".join(f"{round(100 * fr[f'activites_{k}'] / n_act)} % {v}"
                                                       for k, v in LIEUX_ACTIVITE.items() if n_act))
    return out


def appliquer_tout(L: dict, ref, centres, ctx: dict | None, voisins, sae, rng) -> None:
    """Calcule et range dans L les analyses qui ne dépendent pas des effectifs (sensibilité, charge, zones)."""
    if not L:
        return
    lieux_profil.valider()
    JOURNAL.controle("Registre des structures de soins (config.LIEUX_PROFIL)",
                     f"{len(config.LIEUX_PROFIL)} types activés, "
                     + ", ".join(f"{a} {len(lieux_profil.types_avec(a))}" for a in
                                 ("indicateur", "sensibilite", "zones", "double_eloignement", "typologie", "eloignement")))
    ctx_epci = (ctx or {}).get("epci")
    for cle_, f in (("sensibilite", lambda: sensibilite(L, ref, centres, ctx_epci, rng)),
                    ("charge_cmp", lambda: charge_cmp(sae, ref)),
                    ("zones_eloignement", lambda: zones_eloignement(ctx_epci, voisins, rng))):
        try:
            L[cle_] = f()
        except Exception as e:  # noqa: BLE001
            log.exception("analyse des structures, %s", cle_)
            JOURNAL.note(f"Structures de soins, {cle_}", "erreur", str(e)[:300])
