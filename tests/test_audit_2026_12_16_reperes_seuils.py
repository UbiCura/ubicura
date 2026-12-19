"""Tests des corrections de l'audit des chiffres du 16 décembre 2026 (reperes_seuils).

Repères « Ensemble des … » des indicateurs qui sont des rapports (rapport des sommes du numérateur et du dénominateur,
jamais une moyenne des parts pondérée par les habitants), taux de dépassement publiés sous secret, petits effectifs de
Santé publique France, parts des 60 ans et plus sur moins de 10 professionnels, chiffre de la France de l'AAH,
territoires réellement comptés dans le repère. Tous sur les vraies données en cache (donnees/brut, dernier dossier de
resultats/)."""
from __future__ import annotations

import sys
from functools import lru_cache


def _ignore(msg: str):
    """Lève l'exception « test ignoré » de tests/test_unitaires.py (importé sous son nom ou lancé comme programme)."""
    for nom in ("test_unitaires", "__main__"):
        m = sys.modules.get(nom)
        if m is not None and hasattr(m, "Ignore"):
            raise m.Ignore(msg)
    raise RuntimeError(msg)


@lru_cache(None)
def _ref():
    from pipeline.sources import referentiel
    return referentiel.charger(True, False)


@lru_cache(None)
def _acces():
    from pipeline.sources import ameli_acces
    acc = ameli_acces.charger(_ref(), hors_ligne=True)
    if not acc or acc.get("secteurs") is None or acc.get("honoraires") is None:
        _ignore("jeux des secteurs ou des honoraires de l'Assurance Maladie absents du cache")
    return acc


@lru_cache(None)
def _ages():
    from pipeline.sources import drees_demographie
    a = drees_demographie.ages({})
    if not a:
        _ignore("classeurs de la DREES absents du cache")
    return a


@lru_cache(None)
def _caf():
    from pipeline.sources import caf
    c = caf.charger(_ref(), hors_ligne=True)
    if not c:
        _ignore("jeux de la CAF absents du cache")
    return c


def _sd():
    """site_data.json du dernier dossier de résultats, avec le champ « ensemble » des indicateurs des modules corrigés,
    passé par le catalogue (indicateurs.liste) comme le fait export._site."""
    import json
    from pathlib import Path

    from pipeline import affichage as AF
    from pipeline import config, indicateurs
    ds = sorted((d for d in Path(config.RESULTATS).glob("20*") if (d / "site_data.json").exists()),
                key=lambda d: d.name)
    if not ds:
        _ignore("aucun site_data.json dans resultats/")
    r = ds[-1]
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    defs = _acces()["defs"] + _ages()["defs"] + _caf()["defs"]
    cat = {d["id"]: d for d in indicateurs.liste({"contexte": {}, "indicateurs": defs})}
    for c in sd["contexte"]:
        e = (cat.get(c["id"]) or {}).get("ensemble")
        if e:
            c["ensemble"] = e
    return AF, sd, r, cat


# -- 1. repère des indicateurs qui sont des rapports ------------------------------------------------------------------
def test_repere_depassements_rapport_des_sommes():
    """Part des libéraux en secteur 2 : l'ensemble d'un niveau est la somme des libéraux de secteur 2 et non
    conventionnés rapportée à la somme des libéraux de ses territoires (Mayotte écartée comme ses valeurs), égale au
    chiffre de la France de l'Assurance Maladie ; taux de dépassement : le taux de la France publié par la source (les
    montants du seul secteur 2 ne sont pas publiés). Psychiatres : 50,8 % et 56,6 %, publiés 43,1 et 42,8."""
    from pipeline import config
    acc = _acces()
    defs = {d["id"]: d for d in acc["defs"]}
    t, h = acc["secteurs"], acc["honoraires"]
    ref = _ref()
    connus = {"dep": set(ref.deps["code"]), "reg": set(ref.regs["code"])}
    exclus = {"dep": set(config.AMELI_DEPARTEMENTS_EXCLUS), "reg": set(config.AMELI_REGIONS_EXCLUES)}
    for _p, iid, *_ in config.AMELI_SECTEURS_PROFESSIONS:
        x = t[t["prof"] == iid]
        fr = x[x["niveau"] == "FR"].iloc[0]
        for niv in ("dep", "reg"):
            y = x[(x["niveau"] == niv) & x["code"].isin(connus[niv] - exclus[niv])]
            att = (y["secteur_2"] + y["non_conventionnes"]).sum() / y["liberaux"].sum() * 100
            e = defs[f"depassements_{iid}"].get("ensemble", {}).get(niv)
            assert e is not None, f"depassements_{iid} {niv} : pas d'ensemble"
            assert abs(e["valeur"] - att) < 1e-9, (iid, niv, e["valeur"], att)
            assert set(e["hors"]) == exclus[niv] & connus[niv], (iid, niv, e["hors"])
            # même chiffre que la France de la source, à Mayotte près (un gynécologue de secteur 2)
            assert abs(e["valeur"] - fr["part_depassements"] * 100) < .05, (iid, niv)
            tf = h[(h["niveau"] == "FR") & (h["prof"] == iid)]["taux_depassement_s2"].iloc[0] * 100
            e2 = defs[f"taux_depassement_{iid}"].get("ensemble", {}).get(niv)
            assert e2 is not None and abs(e2["valeur"] - tf) < 1e-9, (iid, niv, e2, tf)
    assert round(defs["depassements_psychiatre"]["ensemble"]["dep"]["valeur"], 1) == 50.8
    assert round(defs["taux_depassement_psychiatre"]["ensemble"]["dep"]["valeur"], 1) == 56.6


def test_affichage_repere_rapport_balaye_catalogue():
    """Tout indicateur du catalogue dont la source donne l'ensemble (rapport des sommes) a ce repère, à chaque niveau,
    sur les pages, le comparateur et Croiser (Affichage) ; le champ passe par le catalogue et site_data
    (indicateurs.CHAMPS_DESCRIPTEURS, transmis par export._site). Chaque part ou taux des modules qui connaissent
    numérateur et dénominateur (Assurance Maladie, accès financier ; DREES, âges ; CAF) le donne. Les autres parts
    gardent la moyenne pondérée par les habitants, dite telle quelle (NATURE_REPERE)."""
    import re

    from pipeline import indicateurs
    from pipeline.sources import ameli_acces, caf, drees_demographie
    AF, sd, r, cat = _sd()
    assert "ensemble" in indicateurs.CHAMPS_DESCRIPTEURS
    assert "rapport" in AF.NATURE_REPERE and "Moyenne" not in AF.NATURE_REPERE["rapport"]
    sources = (ameli_acces.SOURCE_SECTEURS, ameli_acces.SOURCE_HONORAIRES, drees_demographie.SOURCE, caf.SOURCE)
    rapports = [d for d in cat.values() if d["source"] in sources
                and (d["unite"] == "%" or re.search(r"pour 1[0 ]*000 hab", d["unite"]))]
    assert len(rapports) >= 33, len(rapports)
    for d in rapports:
        assert d.get("ensemble"), f"{d['id']} : part ou taux sans ensemble calculé par sa source"
    T = AF.Affichage(sd, r)
    vus = 0
    for c in sd["contexte"]:
        for lv, e in (c.get("ensemble") or {}).items():
            S = T.serie(c["id"], lv)
            if S is None:
                continue
            assert S.ref_type == "rapport" and S.ref == e["valeur"], (c["id"], lv, S.ref_type, S.ref, e)
            assert T.meta(c["id"])["repere"] == "rapport"
            vus += 1
        if not c.get("ensemble") and c.get("source") in sources:
            raise AssertionError(f"{c['id']} : indicateur d'une source qui connaît ses numérateurs, sans ensemble")
    assert vus >= 40, vus
    cel = T.cellule("taux_depassement_psychiatre", "dep", "75")
    assert cel["ref_txt"] == "56,6" and cel["ref_lib"] == "Ensemble des départements", cel["ref_txt"]
    assert T.cellule("depassements_psychiatre", "reg", "11")["ref_txt"] == "50,8"
    # publication pour les pages en JavaScript : même repère, même type
    pub = T.publier("depassements_psychiatre", "dep", [0])
    assert pub["t"] == "rapport" and pub["r"] == AF.arrondi(cat["depassements_psychiatre"]["ensemble"]["dep"]["valeur"], "part")


def test_taux_depassement_publies_sous_secret():
    """Le jeu des honoraires publie le taux de dépassement même quand les montants sont « NS » ; un taux de 0 n'y
    paraît que sans libéral de secteur 2 (au plus 2 dans le cache de 2025). Ophtalmologues de la Charente (45,9 %, 9
    en secteur 2), de la Nièvre (61,7 %) et de l'Yonne (47,5 %), psychiatres de l'Ardèche (16,1 %), écartés à tort
    comme « secret statistique »."""
    acc = _acces()
    ctx = acc["contexte"]["dep"]
    for col, code, v in (("taux_depassement_ophtalmologue", "16", 45.9), ("taux_depassement_ophtalmologue", "58", 61.7),
                         ("taux_depassement_ophtalmologue", "89", 47.5), ("taux_depassement_psychiatre", "07", 16.1)):
        assert abs(ctx.at[code, col] - v) < 1e-6, (col, code, ctx.at[code, col])
    h = acc["honoraires"]
    assert not (h["taux_depassement_s2"] == 0).any(), "un taux de 0 publié"
    assert (h.loc[h["taux_depassement_s2"].isna(), "n_secteur_2"] < 5).all(), "taux non publié avec 5 libéraux de secteur 2"
    for d in acc["defs"]:
        if d["id"].startswith("taux_depassement_"):
            for niv, raisons in (d.get("non_publies") or {}).items():
                assert not any("secret" in t for t in raisons.values()), (d["id"], niv)


# -- 3. petits effectifs de Santé publique France ----------------------------------------------------------------------
def test_spf_effectif_petit_regle_unique():
    """Une seule règle pour tous les taux de Santé publique France qui ont un effectif : pas de taux quand l'effectif
    peut être inférieur à 5. Santé publique France remplace un effectif de 1 à 4 par 2,5, et le total « hommes et
    femmes » est la somme des deux sexes : 12,5 décès en Haute-Corse en 2024 (10 hommes, 1 à 4 femmes) fait 11 à 14,
    2,5 à Mayotte fait 1 à 4."""
    from pipeline.sources import odisse
    f = odisse.bornes_effectif
    assert f(2.5) == (1, 4) and f(12.5) == (11, 14) and f(5.0) == (2, 8) and f(17.0) == (17, 17)
    assert [odisse.effectif_petit(x) for x in (0, 2.5, 3.5, 4, 5.0, 6.5, 11.5, 12.5, 347.5)] == \
           [True, True, True, True, True, False, False, False, False]
    # chaque indicateur départemental de Santé publique France qui publie un effectif est soumis à la règle
    from pipeline import config
    for ind in config.ODISSE:
        if ind["dataset"] in odisse.EFFECTIFS or ind.get("masque"):
            assert odisse.champ_effectif(ind), ind["id"]
    for ident in ("suicides", "hospit_gestes_auto_infliges", "hospit_gestes_auto_infliges_moins18"):
        assert odisse.champ_effectif(next(i for i in config.ODISSE if i["id"] == ident)), ident


def test_spf_suicides_mayotte_non_publie():
    """Décès par suicide 2024 : Mayotte (1,3 pour 100 000 sur 1 à 4 décès) n'est plus publiée, avec sa raison ; la
    Haute-Corse (7,9, 11 à 14 décès) et la Lozère (13,2) le restent ; le plus bas des départements est le même sur les
    pages et dans le rapport (5,1)."""
    from pipeline.sources import odisse
    spf = odisse.charger(True, False, _ref())
    if not spf or "suicides" not in spf["contexte"].get("dep", {}):
        _ignore("décès par suicide absents du cache")
    s = spf["contexte"]["dep"]["suicides"].dropna()
    assert "976" not in s.index, s.get("976")
    assert abs(s["2B"] - 7.9) < 1e-9 and abs(s["48"] - 13.2) < 1e-9
    d = next(x for x in spf["defs"] if x["id"] == "suicides")
    assert d["non_publies"]["dep"]["976"] == "non publié, de 1 à 4 décès", d.get("non_publies")
    t = spf["table"]
    assert "976" not in set(t.loc[t["indicateur"] == "suicides", "code"])
    assert round(s.min(), 1) == 5.1, s.min()


# -- 4. parts des 60 ans et plus ---------------------------------------------------------------------------------------
def test_age60_seuil_et_repere():
    """Part des 60 ans et plus : pas de part sur moins de 10 professionnels (même seuil que la part de l'exercice
    libéral, config.PART_LIBERAL_EFFECTIF_MIN), raison écrite ; l'ensemble des départements est la somme des 60 ans et
    plus rapportée à la somme des effectifs (anesthésistes 19,6 %, publié 21,9)."""
    from pipeline import config
    from pipeline.sources import drees_demographie as DD
    a = _ages()
    tab, ctx = a["table"], a["contexte"]["dep"]
    assert DD.AGE_EFFECTIF_MIN == config.PART_LIBERAL_EFFECTIF_MIN == 10
    defs = {d["id"]: d for d in a["defs"]}
    for ident, d in defs.items():
        x = tab[(tab["indicateur"] == ident) & (tab["niveau"] == "dep")]
        x = x[x["annee"] == x["annee"].max()].set_index("code")
        petits = x.index[x["effectif"] < 10]
        assert ctx.loc[ctx.index.intersection(petits), ident].isna().all(), ident
        grands = x.index[x["effectif"] >= 10]
        assert ctx.loc[grands, ident].notna().all(), ident
        assert set((d.get("non_publies") or {}).get("dep", {})) == set(petits), ident
        e = d["ensemble"]["dep"]
        assert abs(e["valeur"] - x["plus_60"].sum() / x["effectif"].sum() * 100) < 1e-9, ident
    ana = defs["age60_anesthesiste"]["ensemble"]["dep"]["valeur"]
    assert round(ana, 1) == 19.6, ana
    assert defs["age60_dermatologue"]["non_publies"]["dep"]["55"].startswith("non publié, 1 professionnel")


# -- 5. AAH, chiffre de la France --------------------------------------------------------------------------------------
def test_caf_aah_france_un_seul_calcul():
    """Les allocataires non localisés (code « XX ») ne sont dans aucun territoire : le chiffre de l'ensemble des
    départements, celui des pages comme celui du rapport, est 1 354 382 personnes sur 68 094 280 habitants,
    19,9 pour 1 000 (le rapport écrivait 20,0 en comptant les non localisés)."""
    c = _caf()
    t = c["table"]
    ref = _ref()
    assert set(t.loc[t["niveau"] == "dep", "code"]) <= set(ref.deps["code"])
    d = next(x for x in c["defs"] if x["id"] == "caf_aah")
    e = d["ensemble"]["dep"]["valeur"]
    dep = t[(t["niveau"] == "dep") & (t["indicateur"] == "caf_aah")]
    assert abs(e - dep["effectif"].sum() / dep["population"].sum() * 1000) < 1e-9
    assert round(e, 1) == 19.9 and int(dep["effectif"].sum()) == 1354382, (e, dep["effectif"].sum())
    # le rapport écrit le même chiffre
    from types import SimpleNamespace

    from pipeline import rapport_bases
    from pipeline.lecture import nombre
    C = SimpleNamespace(externes={"caf": c}, ref=ref, lab={}, R={})
    try:
        L = rapport_bases.allocations(C, rapport_bases.SM)
    except (AttributeError, KeyError) as ex:   # contexte réduit, la phrase de tête est écrite avant
        _ignore(f"rapport_bases.allocations demande un contexte complet ({ex})")
    tete = next(l for l in L if l.startswith("En décembre"))
    assert f"soit {nombre(e, 1)} pour 1 000" in tete and nombre(1354382) in tete, tete


# -- 6. territoires comptés dans le repère -----------------------------------------------------------------------------
def test_hors_repere_territoires_reels():
    """La phrase du repère nomme les territoires réellement hors du repère, pas seulement Mayotte : Guadeloupe,
    Martinique, Guyane et Mayotte pour le taux de pauvreté ; Corse-du-Sud, Haute-Corse et Mayotte pour la PCH ; les deux
    départements corses pour l'ASE ; Mayotte seule pour la part de secteur 2 des psychiatres, dont les territoires sous 5
    libéraux comptent dans la somme."""
    AF, sd, r, _cat = _sd()
    T = AF.Affichage(sd, r)
    assert T.hors_repere("taux_pauvrete", "dep") == ["Guadeloupe", "Martinique", "Guyane", "Mayotte"]
    assert T.hors_repere("handicap_compensation", "dep") == ["Corse-du-Sud", "Haute-Corse", "Mayotte"]
    assert T.hors_repere("ase_mesures", "dep") == ["Corse-du-Sud", "Haute-Corse"]
    assert T.hors_repere("depassements_psychiatre", "dep") == ["Mayotte"]
    assert T.hors_repere("ase_mesures", "reg") == []
    assert AF.phrase_hors_repere([]) == "Tous les territoires du niveau sont comptés."
    assert AF.phrase_hors_repere(["Mayotte"]) == "Tous les territoires du niveau sont comptés, sauf Mayotte."
    assert AF.phrase_hors_repere(["Corse-du-Sud", "Haute-Corse", "Mayotte"]) == \
        "Tous les territoires du niveau sont comptés, sauf Corse-du-Sud, Haute-Corse et Mayotte."


# -- intégration des restes (16 décembre 2026) -------------------------------------------------------------------------
def test_constats_sens_contraire_repere_rapport():
    """Le repère « rapport » (somme des numérateurs sur la somme des dénominateurs) est un ensemble de tous les
    territoires, comme la somme ou la moyenne pondérée : un écart sous l'ensemble à côté d'une position « plus haut
    que » se dit avec « mais » dans les constats, sinon la phrase disparaît pour les parts et taux de ce repère."""
    from pipeline import constats
    assert "rapport" in constats.REPERES_ENSEMBLE
    assert constats._sens({"ref_type": "rapport", "e": -.17, "pos_txt": "plus haut que 71 %"}) == "haut"
    assert constats._sens({"ref_type": "mediane", "e": -.17, "pos_txt": "plus haut que 71 %"}) is None


def test_fiche_indicateur_phrase_du_repere():
    """La page d'un indicateur nomme les territoires réellement hors du repère (Affichage.hors_repere), pas seulement
    Mayotte ; Mayotte seule garde sa raison ; une longue liste se dit par son nombre. Le gabarit écrit cette phrase et
    plus « Mayotte comprise » d'office."""
    from pipeline import config, fiche_indicateur as FI
    AF, sd, r, _cat = _sd()
    T = AF.Affichage(sd, r)
    p = FI.phrase_repere_champ(T, "taux_pauvrete", "dep")
    assert p.endswith("sauf Guadeloupe, Martinique, Guyane et Mayotte, sans valeur publiée pour cet indicateur."), p
    raison = "dont le régime d'assurance maladie n'est pas comparable"
    assert FI.phrase_repere_champ(T, "depassements_psychiatre", "dep", raison) == \
        f"Tous les territoires du niveau sont comptés, sauf Mayotte, {raison}."
    longs = [(c["id"], lv) for c in sd["contexte"] for lv in ("epci", "dep")
             if len(T.hors_repere(c["id"], lv)) > FI.HORS_REPERE_NOMMES]
    if longs:
        i, lv = longs[0]
        p = FI.phrase_repere_champ(T, i, lv)
        assert AF.NIV_PLURIEL[lv] in p and "," not in p.split("sauf")[1].split(AF.NIV_PLURIEL[lv])[0], p
    g = (config.RACINE / "gabarits" / "fiche_indicateur.html").read_text(encoding="utf-8")
    assert "Mayotte comprise" not in g and "f.phrase_champ" in g


def test_rapport_territoire_fourchettes_meme_calcul_que_les_fiches():
    """Les fourchettes à 95 % des rapports de territoire suivent le calcul et le seuil des fiches (fourchette.garwood,
    fourchette.MIN_INSCRITS = 5) : la Lozère écrivait « Pédopsychiatre, de 0,03 à 7,3 pour 100 000 » sur un inscrit, une
    fourchette que la fiche ne donne pas."""
    import inspect

    from pipeline import fourchette, rapport_territoire as RT
    lo, hi = RT.ic_poisson(10, 1e4)
    g = fourchette.garwood(10)
    assert abs(lo - g[0]) < 1e-12 and abs(hi - g[1]) < 1e-12
    src = inspect.getsource(RT)
    assert "MIN_INSCRITS" in src and "stats.chi2" not in inspect.getsource(RT.ic_poisson)
    assert "à partir de 5 inscrits" in src


def test_rapport_bases_allocations_lit_l_ensemble_de_la_caf():
    """Un seul calcul du chiffre de la France des allocations de la CAF : le rapport lit l'ensemble des départements
    calculé par caf.charger (champ « ensemble »), celui des pages, au lieu de refaire la division."""
    import inspect

    from pipeline import rapport_bases
    src = inspect.getsource(rapport_bases.allocations)
    assert '"ensemble"' in src and 'dep["population"].sum()' not in src


def test_rpps_france_sans_collectivites_hors_referentiel():
    """Le référentiel ne garde que les départements (Saint-Pierre-et-Miquelon 975, Saint-Barthélemy 977, Saint-Martin
    978 et les collectivités du Pacifique en sont absents, comme de la population de la France), mais l'effectif de la
    France comptait toutes les activités, celles de ces collectivités comprises. Une activité y est marquée hors champ
    (rpps.hors_champ, sur le code commune saisi) et build retire ces lignes de l'effectif et des secteurs de la France,
    avec le nombre de personnes écartées consigné."""
    import inspect

    import pandas as pd

    from pipeline import build, config
    from pipeline.sources import referentiel, rpps
    s = pd.Series(["97502", "97701", "97801", "98735", "97105", "97611", "75056", "2A004", "", None, " 97502 "])
    assert rpps.hors_champ(s).tolist() == [True, True, True, True, False, False, False, False, False, False, True]
    ref = referentiel.charger(True, False)
    deps = set(ref.communes["dep"])
    assert not any(d.startswith(("975", "977", "978", "98")) for d in deps) and config.DEPS_DROM <= deps
    src = inspect.getsource(build)
    assert "hors_champ" in src and "collectivités d'outre-mer" in src


def test_gestes_jeunes_meme_regle_que_les_pages():
    """Un même chiffre partout : la question des jeunes publie le taux des moins de 18 ans de la dernière année pour
    les mêmes départements que les pages (odisse.charger, règle odisse.effectif_petit), pas seulement là où aucun sexe
    n'est masqué (Ariège 22,5 jeunes en 2025, soit 21 à 24, a un taux sur les pages et n'en avait pas dans la
    question). Un effectif masqué en partie reste testé, à la plus forte probabilité possible."""
    import pandas as pd

    from pipeline import gestes_jeunes as GJ
    from pipeline.sources import gestes_jeunes as SJ, odisse
    src = SJ.charger(hors_ligne=True)
    spf = odisse.charger(True, False, _ref())
    if not src or not spf or "hospit_gestes_auto_infliges_moins18" not in spf["contexte"].get("dep", {}):
        _ignore("séries des gestes auto-infligés des jeunes absentes du cache")
    assert GJ.petit(pd.Series([2.5, 5.0, 12.5, 22.5, None])).tolist() == [True, True, False, False, False]
    assert GJ.effectif_txt(22.5) == "21 à 24" and GJ.effectif_txt(26.0) == "26"
    p = src["odisse"].copy()
    p["code"] = p["num_departement"].map(lambda c: c[1:] if len(c) == 3 and c.startswith("0") else c)
    a1 = int(p["annee"].max())
    x = p[(p["annee"] == a1) & p["code"].isin(set(_ref().deps["code"]))].set_index("code")
    publies_question = set(x.index[~GJ.petit(x["nombre_de_patients"]) & x["nombre_de_patients"].notna()])
    pages = spf["contexte"]["dep"]["hospit_gestes_auto_infliges_moins18"].dropna()
    an_pages = next((d.get("annee") for d in spf["defs"] if d["id"] == "hospit_gestes_auto_infliges_moins18"), None)
    if str(an_pages) == str(a1):
        assert publies_question == set(pages.index), publies_question ^ set(pages.index)
    assert "09" in publies_question
    # le test d'une évolution masquée en partie retient la plus forte probabilité
    assert GJ.p_binomial(26.5, 25.0, 1.0, 1.0) >= GJ.p_binomial(26.0, 25.0, 1.0, 1.0) - 1e-12


def test_rapport_spf_extremes_hors_mayotte_dit():
    """Le rapport écarte Mayotte des extrêmes des indicateurs de Santé publique France, les pages la comptent (Mayotte
    8,0, le plus bas des hospitalisations pour geste auto-infligé sur la page, Guadeloupe 23,7 dans le rapport) : la
    phrase des bornes et l'en-tête du tableau disent « hors Mayotte ». Sous un taux de Santé publique France, la page
    d'indicateur ne joint plus la limite des densités de Mayotte (population de 2017), seulement celle des croisements."""
    import inspect

    from pipeline import fiche_indicateur as FI, rapport
    src = inspect.getsource(rapport)
    assert "selon les départements, hors Mayotte" in src and "Le plus bas, hors Mayotte" in src
    assert "MAYOTTE_TAUX_SPF" in inspect.getsource(FI) and "densités" not in FI.MAYOTTE_TAUX_SPF
