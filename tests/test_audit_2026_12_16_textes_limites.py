"""Tests des corrections de l'audit des chiffres du 16 décembre 2026 (textes_limites).

Chaque test vérifie que le texte lu par le public dit ce que mesure la source (libellé, unité, définition ou limite),
d'après la documentation officielle relue le 16 décembre 2026, et qu'il ne dit plus l'ancienne formulation fausse.
Les tests qui lisent une donnée le font sur les fichiers en cache, jamais sur des données factices."""
from __future__ import annotations

import re


def _limite(ident: str) -> dict:
    """Limite rattachée à un indicateur, par la même règle que le site (limites.cle)."""
    from pipeline import config, limites
    k = limites.cle(ident)
    return (config.LIMITES.get(k) or {}) | {"cle": k}


def _ctx(ident: str) -> tuple:
    from pipeline import config
    return next(c for c in config.CONTEXTE + config.CONTEXTE_VULNERABILITE if c[0] == ident)


def _isd(ident: str) -> tuple:
    from pipeline import config
    return next(c for c in config.DREES_ISD if c[2] == ident)


def test_audit1216_salaire_au_lieu_de_travail():
    """Défaut D1 (social) : depuis le millésime 2023, l'INSEE publie un salaire net mensuel moyen en EQTP au lieu de
    travail, salariés du privé (Base Tous salariés, fichier Postes, page https://www.insee.fr/fr/statistiques/9035813,
    relue le 16 décembre 2026). Le site écrivait « salariés qui habitent le territoire »."""
    from pipeline import lecture
    lab = _ctx("salaire_moyen")[1]
    assert "privé" in lab and ("emplois" in lab or "lieu de travail" in lab), lab
    e = lecture.EXPLICATIONS_CONTEXTE["salaire_moyen"]
    assert "habitent" not in e and "lieu de travail" in e and "privé" in e, e
    L = _limite("salaire_moyen")
    assert L["cle"] == "salaire_moyen", L["cle"]
    assert "lieu de travail" in L["texte"] and "habitants" in L["texte"]
    assert any("9035813" in u for _t, u in L["sources"])
    # la limite remplace « Décrit les habitants du territoire » du catalogue : sa phrase courte dit le lieu de travail
    assert "lieu de travail" in (L.get("court") or L["texte"].split(". ")[0])


def test_audit1216_compensation_handicap_moins_de_60_ans():
    """Défaut D2 (social) : le taux PCH + ACTP des moins de 60 ans est rapporté aux habitants de moins de 60 ans. En
    Creuse, 2024, la DREES publie 10,61 tous âges, 11,99 moins de 60 ans et 8,58 pour les 60 ans et plus (API des
    ISD, jeu 627) : 11,99 et 8,58 encadrent 10,61, ils ne s'additionnent pas, chacun a donc sa propre population."""
    import pandas as pd
    from pipeline import config
    i = _isd("handicap_compensation")
    assert i[4] == "pour 1 000 habitants de moins de 60 ans", i[4]
    assert "moins de 60 ans" in i[7]
    f = config.BRUT / "drees_isd_627.csv"
    if f.exists():
        d = pd.read_csv(f, sep=";", dtype=str)
        v = d[(d["id_indicateur"] == "ph_tx_benef_pch_actp_1000hab_m60") & (d["code_dep"] == "23")
              & (d["annee"] == "2024")]["value"].astype(float)
        assert len(v) and abs(v.iloc[0] - 11.99) < .005


def test_audit1216_vivre_seul_population_des_menages():
    """Défaut D3 (social) : les parts de personnes seules (FAM_G2) portent sur la population des ménages, hors EHPAD,
    foyers et autres établissements. L'explication et la limite le disent."""
    from pipeline import config, lecture
    assert config.INSEE_MESURES["seuls80"][0] == config.INSEE_MESURES["menages80"][0] == "FAM_G2"
    for ident in ("part_seuls", "part_80p_seuls"):
        e = lecture.EXPLICATIONS_CONTEXTE[ident]
        assert "ménage" in e or "logement ordinaire" in e, e
        L = _limite(ident)
        assert L["cle"] == ident and "établissement" in L["texte"] and "EHPAD" in L["texte"], ident


def test_audit1216_logements_suroccupes_studios():
    """Défaut D5 (social) : par construction de la norme, un logement d'une pièce est toujours suroccupé (INSEE,
    https://www.insee.fr/fr/statistiques/4962864, relue le 16 décembre 2026)."""
    L = _limite("part_logements_suroccupes")
    assert L["cle"] == "part_logements_suroccupes"
    assert "une pièce" in L["texte"] and "toujours" in L["texte"]
    assert any("4962864" in u for _t, u in L["sources"])


def test_audit1216_ase_mesures_et_accueil():
    """Défaut D6 (social) : la DREES compte des mesures (405 500 fin 2024 pour 392 600 enfants et jeunes, Dossier de la
    DREES n° 138), et l'accueil comprend toute mesure d'accueil hors du milieu de vie habituel."""
    from pipeline import config
    e = _isd("ase_mesures")[7]
    assert e.startswith("Mesures") and "plusieurs mesures" in e, e
    lab, e = _isd("ase_placements")[3], _isd("ase_placements")[7]
    assert "placés directement par le juge" in e and "milieu de vie" in e, e
    assert "accueil" in lab.lower(), lab
    from pipeline import rapport
    import inspect
    src = inspect.getsource(rapport)
    assert "la part des jeunes de 0 à 20 ans suivis par l'aide sociale" not in src
    assert config.DREES_ISD


def test_audit1216_aeeh_enfants():
    """Défaut D7 (social) : le champ indben_aeeh compte des personnes bénéficiaires, distinctes des foyers (indfoy_aeeh,
    API de data.caf.fr, relue le 16 décembre 2026) : les enfants pour lesquels l'allocation est versée."""
    from pipeline import config
    c = next(x for x in config.CAF_INDICATEURS if x[0] == "caf_aeeh")
    assert "enfant" in c[2].lower(), c[2]
    assert "aux parents" not in c[6] and "pour lesquels" in c[6], c[6]


def test_audit1216_ald_sans_medecin_traitant():
    """Défaut D3 et D8 (Assurance Maladie) : la limite « régime général seulement » des tableaux ALD de data.gouv était
    rattachée par l'alias ald_ ; le rapport disait « tous âges confondus » ; la date des données était celle du champ
    « modified » (28 janvier 2025) pour des données de l'année 2025 (data_processed du 11 juin 2026)."""
    L = _limite("ald_sans_medecin_traitant")
    assert L["cle"] == "ald_sans_medecin_traitant", L["cle"]
    assert "régime général" not in L["texte"] and "hypertension" not in L["texte"].lower()
    assert "déclar" in L["texte"]
    from pipeline import rapport
    import inspect
    assert "tous âges confondus" not in inspect.getsource(rapport)
    from pipeline.sources import ameli_acces as A
    # une date antérieure à la fin de l'année des données n'est jamais donnée comme date des données
    assert A.date_donnees({"maj_source": "2025-01-28T15:25:55+00:00"}, "2025") == ""
    assert A.date_donnees({"maj_source": "2025-01-28T15:25:55+00:00",
                           "donnees_traitees": "2026-06-11T08:34:29+00:00"}, "2025") == "2026-06-11"
    assert A.date_donnees({"maj_source": "2026-10-12T00:00:00+00:00"}, "2025") == "2026-10-12"
    # sur le cache : la date de la note du journal ne précède jamais l'année des données
    from pipeline import config
    meta = config.BRUT / "ameli_ald_sans_medecin_traitant.csv.meta.json"
    if meta.exists():
        import json
        m = json.loads(meta.read_text(encoding="utf-8"))
        an = re.search(r"annee='(\d{4})'", m.get("where", ""))
        if an:
            d = A.date_donnees(m, an.group(1))
            assert d == "" or d > f"{an.group(1)}-12-31", d


def test_audit1216_cartographie_population():
    """Défaut D4 (Assurance Maladie) : la prévalence de la cartographie rapporte les patients à la population de la
    cartographie, bénéficiaires qui ont eu au moins une prestation remboursée ou un séjour dans l'année (fiche du jeu
    « effectifs » de data.ameli.fr, relue le 16 décembre 2026), pas aux habitants."""
    from pipeline import config
    for _t, iid, _lab, expl in config.AMELI_INDICATEURS:
        assert "habitants" not in expl, iid
    tete = [x for x in config.AMELI_INDICATEURS if not x[3].startswith("Dont")]
    assert tete and all("au moins un soin remboursé" in x[3] for x in tete)


def test_audit1216_depassements_limites():
    """Défauts D5, D7, D10 (Assurance Maladie) : la règle appliquée est « moins de 5 libéraux de secteur 2 », pas
    « aucun » ; la part de secteur 2 décrit des médecins, pas des habitants ; les généralistes de ces jeux sont hors
    médecins à expertise particulière (MEP)."""
    from pipeline import affichage, config
    t = config.LIMITES["taux_depassement"]["texte"]
    assert "aucun libéral" not in t and f"moins de {config.AMELI_SECTEURS_EFFECTIF_MIN}" in t, t
    for p in ("psychiatre", "medecin_generaliste"):
        L = _limite(f"depassements_{p}")
        assert L["cle"] == "depassements", L["cle"]
        assert L["texte"] != affichage.LIMITE_NATURE["ctx"] and "habitants du territoire" not in L["texte"]
    assert "MEP" in config.LIMITES["depassements"]["texte"]
    from pipeline.sources import ameli_acces as A
    out = A.charger(None, hors_ligne=True)
    if out is None:
        return
    defs = {d["id"]: d for d in out["defs"]}
    for k in ("depassements_medecin_generaliste", "taux_depassement_medecin_generaliste", "file_active_medecin_generaliste",
              "patients_mt_medecin_generaliste"):
        if k in defs:
            assert "hors MEP" in defs[k]["libelle"], defs[k]["libelle"]
            assert "expertise particulière" in defs[k]["explication"], k
    for k in ("depassements_psychiatre", "file_active_pediatre"):
        if k in defs:
            assert "MEP" not in defs[k]["libelle"]
    if "ald_sans_medecin_traitant" in defs:
        assert "SNDS" in defs["ald_sans_medecin_traitant"]["explication"]


def test_audit1216_patientele_pediatres_2016():
    """Défaut D9 (Assurance Maladie) : la patientèle « médecin traitant » des pédiatres vaut 7 en France en 2016 et 100
    en 2017 (jeu « patientele » en cache) ; la limite le dit au lieu de laisser ce chiffre seul."""
    import pandas as pd
    from pipeline import config
    L = _limite("patients_mt_pediatre")
    assert L["cle"] == "patients_mt_pediatre", L["cle"]
    assert "2016" in L["texte"] and "moins de 16 ans" in L["texte"]
    assert config.LIMITES["file_active"]["texte"] in L["texte"]
    f = config.BRUT / "ameli_patientele.csv"
    if f.exists():
        d = pd.read_csv(f, sep=";", dtype=str)
        x = d[(d["profession_sante"] == "Pédiatres") & (d["region"] == "99") & (d["departement"] == "999")]
        s = x.set_index(x["annee"].str[:4])["nombre_patients_medecin_traitant"].astype(float)
        assert s["2016"] < s["2017"] / 5, s.to_dict()


def test_audit1216_standardisation_age_et_sexe():
    """Défaut D12 (Assurance Maladie, Santé publique France) : le tableau VIII des ALD est standardisé sur l'âge et le
    sexe (note du classeur en cache), le tabac quotidien sur la structure croisée sexe par âge (fiche Odissé)."""
    from pipeline import config
    from pipeline.sources import ameli_ald
    assert "âge et le sexe" in ameli_ald.UNITE, ameli_ald.UNITE
    tabac = next(o for o in config.ODISSE if o["id"] == "tabac_quotidien")
    assert "standardis" in tabac["unite"] and "sexe" in tabac["unite"], tabac["unite"]
    assert "standardis" in tabac["explication"]


def test_audit1216_urgences_lieu_des_urgences():
    """Défaut D13 (Santé publique France) : la zone géographique est le département de recours aux urgences, pas celui
    de résidence (fiche Odissé du jeu des passages aux urgences, relue le 16 décembre 2026)."""
    from pipeline import config
    u = next(o for o in config.ODISSE if o["id"] == "urgences_gestes_auto_infliges")
    assert "domicile" in u["explication"] and "département des urgences" in u["explication"], u["explication"]


def test_audit1216_titres_et_formations_rpps():
    """Défauts D1 et D2 (professionnels) : psychothérapeutes et ostéopathes ont souvent une autre profession au RPPS ;
    allergologue, gériatre et urgentiste ne comptent que la spécialité ordinale. Les parts écrites sont vérifiées sur
    les activités du RPPS en cache, deux colonnes lues (identifiant, profession)."""
    from pipeline import config
    L = _limite("prof:psychotherapeute")
    assert L["cle"] == "prof:psychotherapeute" and "psychologues" in L["texte"] and "neuf sur dix" in L["texte"]
    assert any("JORFTEXT000022244482" in u for _t, u in L["sources"])
    L = _limite("prof:esm_psychotherapeute")
    assert L["cle"] == "prof:esm_psychotherapeute" and "psychologues" in L["texte"]
    assert config.LIMITES["perimetre_elargi"]["texte"] in L["texte"]
    L = _limite("prof:osteopathe")
    assert L["cle"] == "prof:osteopathe" and "ostéopathe sur quatre" in L["texte"] and "kinésithérapeute" in L["texte"]
    for p in ("allergologue", "geriatre", "urgentiste"):
        assert p in config.SPECIALITE_ORDINALE_SEULE and "spécialité ordinale" in config.SPECIALITE_ORDINALE_SEULE[p]
    assert "spécialité ordinale" in _limite("prof:allergologue")["texte"]
    f = config.RACINE / "donnees" / "intermediaire" / "rpps_activites.parquet"
    if f.exists():
        import pyarrow.parquet as pq
        t = pq.read_table(f, columns=["id", "prof"]).to_pandas().drop_duplicates()

        def part(p):
            ids = set(t.loc[t["prof"] == p, "id"])
            return t[t["id"].isin(ids) & (t["prof"] != p)]["id"].nunique() / len(ids)
        assert part("psychotherapeute") >= .85      # « près de neuf sur dix »
        assert .25 <= part("osteopathe") < .34      # « plus d'un sur quatre »


def test_audit1216_ages_lieu_de_l_activite():
    """Défaut D4c (professionnels) : il n'y a pas de notion d'activité principale dans le RPPS (feuille « Lisez-moi »
    des classeurs de la DREES) ; les infirmières libérales du SNDS sont situées à leur cabinet principal, actives si
    elles ont facturé un soin dans l'année."""
    import inspect
    from pipeline.sources import drees_demographie as D
    src = inspect.getsource(D)
    assert "département de son activité principale" not in src
    L = _limite("age60_infirmier_liberal")
    assert L["cle"] == "age60_infirmier_liberal" and "cabinet principal" in L["texte"] and "factur" in L["texte"]
    assert "activité la plus récente" not in L["texte"]


def test_audit1216_evolution_psychiatres_champ():
    """Défaut D5 (professionnels) : la tuile de l'évolution des psychiatres porte sur la série « psychiatrie » de la
    DREES, pédopsychiatres compris, alors que la tuile voisine les exclut. Le libellé garde ce champ."""
    import pandas as pd
    from pipeline import rapport

    class C:
        R = {"evolution_offre_resume": pd.DataFrame([{
            "niveau": "FR", "prof": "psychiatre", "libelle": "Psychiatres, y compris psychiatres de l'enfant",
            "annee_debut": 2016, "annee_fin": 2026, "evolution_densite": .0317557}])}

        @staticmethod
        def unite(_p):
            return "pour 10 000 habitants"
    v, lab = rapport._cle_evolution(C, "psychiatre")
    assert "psychiatres de l'enfant" in lab and "2016" in lab, lab


def test_audit1216_explorer_adeli():
    """Défaut D6 (professionnels) : les effectifs du RPPS de 2026 dépassent ceux d'ADELI 2024 pour 9 professions sur 10
    (concordance_effectifs.csv) ; la phrase « effectifs plus élevés que le RPPS » est fausse."""
    from pipeline import config
    js = (config.RACINE / "gabarits" / "explorer.js").read_text(encoding="utf-8")
    ligne = next(l for l in js.splitlines() if l.startswith("const SOURCES = {ADELI"))
    assert "plus élevés que le RPPS" not in ligne and "62 ans" in ligne


def test_audit1216_comptage_multisite_glossaire():
    """Défaut D3 (professionnels) : une personne compte dans chaque territoire où elle exerce ; le glossaire de la
    densité le dit, avec l'effet sur les spécialités souvent exercées sur plusieurs sites."""
    from pipeline import lecture
    d = lecture.DEFINITIONS["densite"]
    assert "plusieurs" in d and "compte dans chacun" in d, d


def test_audit1216_sae_textes():
    """Remarques R4 à R6 (SAE) : les ETP sont des équivalents temps plein travaillés des seuls salariés (guide du
    bordereau PSY, SAE 2022 et suivantes) ; la psychiatrie de l'enfant suit les jeunes de 16 ans au plus ; les lits sans
    activité comprennent des lignes sans aucune journée."""
    import inspect

    from pipeline import config
    from pipeline.sources import sae
    I = {x[0]: x for x in config.SAE_INDICATEURS}
    for k in ("sae_etp_psychiatres", "sae_etp_psychologues"):
        assert "en temps plein" not in I[k][3] and "équivalents temps plein" in I[k][3], I[k][3]
        assert "salariés" in I[k][3] and "salariés" in I[k][6], k
    assert "libéraux" in I["sae_etp_psychologues"][6]
    assert "16 ans" in I["sae_infanto"][6] and "ne publie pas les moins de 18 ans" not in I["sae_infanto"][6]
    # rattachement au département de l'activité (DEP_DIFF, sae._dep_fi, test_sae_departement_du_lieu_de_l_activite) :
    # la limite le dit, plus « l'entité qui répond » ni « qui les déclare » (intégration du 16 décembre 2026)
    t, court = config.LIMITES["sae"]["texte"], config.LIMITES_COURT["sae"]
    assert sae.SOURCE and "activité" in t and "activité" in court, (t, court)
    assert "qui les déclare" not in t + court and "comptés dans le département de l'entité" not in t
    assert "aucune ou presque aucune journée" in inspect.getsource(sae)
    assert "presque aucune journée" not in inspect.getsource(sae).replace("aucune ou presque aucune journée", "")


# -- intégration des restes (16 décembre 2026) -------------------------------------------------------------------------
def test_audit1216_limites_seuils_ecrits():
    """Le taux de dépassement est publié par l'Assurance Maladie même quand les montants sont « NS » : sa limite ne dit
    plus « secret statistique », seulement le seuil de 5 libéraux de secteur 2 réellement appliqué. Les parts des 60 ans
    et plus disent leur seuil de 10 professionnels (drees_demographie.AGE_EFFECTIF_MIN)."""
    from pipeline import config
    from pipeline.sources import drees_demographie as DD
    for t in (config.LIMITES["taux_depassement"]["texte"], config.LIMITES_COURT["taux_depassement"]):
        assert "secret" not in t and f"moins de {config.AMELI_SECTEURS_EFFECTIF_MIN}" in t \
            or f"sous {config.AMELI_SECTEURS_EFFECTIF_MIN}" in t, t
        assert "secret" not in t, t
    for k in ("age_drees", "age60_infirmier_liberal"):
        assert f"moins de {DD.AGE_EFFECTIF_MIN} " in config.LIMITES[k]["texte"], k


def test_audit1216_dictionnaire_secret_et_standardisation():
    """Dictionnaire des colonnes : la colonne « secret » de la patientèle (patientele_liberaux_odbl.csv) dit son seuil
    de 5 libéraux, celle des ALD le sien de 10 (le premier motif masquait le second) ; le taux standardisé des ALD
    l'est sur l'âge et le sexe (note du tableau VIII, test_audit1216_standardisation_age_et_sexe)."""
    import tempfile
    from pathlib import Path

    from pipeline import dictionnaire as D
    d = Path(tempfile.mkdtemp())
    (d / "patientele_liberaux_odbl.csv").write_text("annee;code;secret\n", encoding="utf-8")
    (d / "ald_departements.csv").write_text("annee;code;secret;taux_standardise\n", encoding="utf-8")
    pat = "\n".join(D.section(d / "patientele_liberaux_odbl.csv"))
    ald = "\n".join(D.section(d / "ald_departements.csv"))
    assert "moins de 5 libéraux" in pat and "inférieur à 10" not in pat, pat
    assert "inférieur à 10" in ald and "l'âge et le sexe" in ald, ald


def test_audit1216_specialite_ordinale_dans_limite_salariee():
    """Gériatres et urgentistes reçoivent à l'exécution la limite « exercice surtout salarié »
    (limites.specialites_salariees), qui masque toute autre : elle reprend le texte de la spécialité ordinale seule ;
    une spécialité ordinale qui n'est pas surtout salariée garde sa limite propre."""
    import pandas as pd

    from pipeline import config, limites
    nat = pd.DataFrame({"prof": ["geriatre"] * 3 + ["urgentiste"] * 3,
                        "mode": ["all", "lib", "sal"] * 2, "n": [100, 5, 95, 100, 50, 50]})
    g = next(iter(config.GROUPES_SPECIALITES - {config.G_PREV})) if isinstance(config.GROUPES_SPECIALITES, set) \
        else [x for x in config.GROUPES_SPECIALITES if x != config.G_PREV][0]
    prof = pd.DataFrame({"id": ["geriatre", "urgentiste"], "libelle": ["Gériatre", "Urgentiste"], "groupe": [g, g]})
    # une limite calculée laissée dans config.LIMITES par un test précédent (exécution de la suite) ne doit pas changer
    # le résultat : on la retire le temps du test
    gardees = {k: config.LIMITES.pop(k) for k in ("prof:geriatre", "prof:urgentiste") if k in config.LIMITES}
    try:
        out = limites.specialites_salariees(nat, prof)
    finally:
        config.LIMITES.update(gardees)
    assert config.SPECIALITE_ORDINALE_SEULE["geriatre"] in out["prof:geriatre"]["texte"]
    assert "surtout salarié" in out["prof:geriatre"]["nom"]
    assert out["prof:urgentiste"]["texte"] == config.SPECIALITE_ORDINALE_SEULE["urgentiste"]
    assert out["prof:urgentiste"]["nom"] == "Urgentiste, spécialité ordinale seule"


def test_audit1216_limite_nature_prof_multisite():
    """La limite de nature des densités de professionnels dit qu'une personne qui exerce dans plusieurs territoires
    compte dans chacun (D3 des professionnels), et la page d'indicateur reprend ce texte unique."""
    import inspect

    from pipeline import affichage, fiche_indicateur
    assert "compte dans chacun" in affichage.LIMITE_NATURE["prof"]
    assert 'AF.LIMITE_NATURE["prof"]' in inspect.getsource(fiche_indicateur)


def test_audit1216_evolution_champ_dans_les_phrases():
    """Les phrases d'évolution des rapports (rapport_bases) gardent le champ de la série de la DREES : couper le
    libellé à la virgule écrivait « la densité de psychiatres » pour une série qui compte les psychiatres de l'enfant."""
    import inspect

    from pipeline import rapport_bases as RB
    assert RB.nom_serie("Psychiatres, y compris psychiatres de l'enfant") == \
        "psychiatres, y compris psychiatres de l'enfant,"
    assert RB.nom_serie("Médecins généralistes") == "médecins généralistes"
    assert "split(',')[0]" not in inspect.getsource(RB)


def test_audit1216_series_drees_activite_la_plus_recente():
    """Le RPPS n'a pas de notion d'activité principale (feuille « Lisez-moi » des classeurs de la DREES) : les pages en
    JavaScript (Explorer, accueil) écrivent « activité la plus récente », comme la limite « age_drees »."""
    from pipeline import config
    for f in ("gabarits/explorer.js", "gabarits/presentation/accueil.js"):
        js = (config.RACINE / f).read_text(encoding="utf-8")
        assert "activité principale" not in js and "activité la plus récente" in js, f


def test_audit1216_themes_indicateurs_libelles_a_jour():
    """pipeline/themes_indicateurs.csv reprend le libellé de chaque indicateur (suivi de son unité pour certains) : il
    commence par le libellé actuel du catalogue pour les indicateurs définis dans config (balayage des listes du
    contexte, de la CAF, de la SAE et de Santé publique France)."""
    import csv

    from pipeline import config
    lib = {r["id"]: r["libelle"] for r in csv.DictReader(
        (config.RACINE / "pipeline" / "themes_indicateurs.csv").open(encoding="utf-8-sig"), delimiter=";")}
    cfg = {x[0]: x[1] for x in config.CONTEXTE + config.CONTEXTE_VULNERABILITE}
    cfg |= {x[0]: x[2] for x in config.CAF_INDICATEURS} | {x[0]: x[3] for x in config.SAE_INDICATEURS}
    cfg |= {o["id"]: o["libelle"] for o in config.ODISSE}
    faux = {k: (lib[k], v) for k, v in cfg.items() if k in lib and not lib[k].startswith(v)}
    assert not faux, faux


def test_audit1216_annee_lue_dans_la_definition():
    """L'année du catalogue se lit dans la définition de l'indicateur. L'âge des infirmières libérales (SNDS) écrit
    « en 2024, d'après la DREES » et non « au 1er janvier 2024 » : sans année, le catalogue bloquait le site
    (exécution du 16 décembre 2026)."""
    from pipeline import affichage
    assert affichage.annee_dans_texte("Part des infirmières libérales âgées de 60 ans ou plus en 2024, d'après "
                                      "la DREES.") == "2024"
    assert affichage.annee_dans_texte("Part des psychiatres âgés de 60 ans ou plus au 1er janvier 2025, d'après "
                                      "la DREES.") == "2025"
    assert affichage.annee_dans_texte("années 2016 à 2024") == "2016 à 2024"
    assert affichage.annee_dans_texte("ouverte aux moins de 16 ans en 2016 dans la loi") is None
