"""Tests des corrections de l'audit des chiffres du 16 décembre 2026 (sae_structures).

Défauts de docs/audit_indicateurs_2026-12-16_structures.md : D1 (SAE rattachée au département de l'entité qui répond
au lieu de celui de l'activité), D2 (EHPAD qui n'en sont pas), D3 (France et régions calculées avec les départements que
le site ne publie pas), R3 (un même manque écrit 0 ou « non déclaré à la SAE »)."""
from __future__ import annotations


def _ignore(msg):
    """Lève l'exception Ignore de la suite (test_unitaires), sous son nom de module ou lancée directement."""
    import sys
    for nom in ("test_unitaires", "__main__"):
        m = sys.modules.get(nom)
        if m is not None and hasattr(m, "Ignore"):
            raise m.Ignore(msg)
    raise RuntimeError(msg)


def _sae_brut():
    import pandas as pd
    from pipeline import config
    f = config.BRUT / "sae" / "psy.csv"
    if not f.exists() or not f.with_name("id.csv").exists():
        _ignore("SAE non téléchargée")
    p = pd.read_csv(f, sep=";", encoding="latin-1", low_memory=False, dtype={"FI": str})
    ident = pd.read_csv(f.with_name("id.csv"), sep=";", encoding="latin-1", low_memory=False, dtype=str)
    return p, ident


def test_sae_departement_du_lieu_de_l_activite():
    """D1. Documentation des bases statistiques de la SAE 2025 (DREES, page 8) : les établissements privés qui ne font
    que de la psychiatrie répondent par leur entité juridique, parfois située dans un autre département ; REG et DEP sont
    ceux de l'entité qui répond, REG_DIFF et DEP_DIFF ceux du lieu réel de l'activité. Chaque ligne du bordereau prend
    DEP_DIFF : la Fondation Saint-Jean-de-Dieu (Côtes-d'Armor, déclarée à Paris), la Clinique du Dauphiné (Isère,
    déclarée dans les Hauts-de-Seine), l'UGECAM Alsace (Haut-Rhin, déclarée dans le Bas-Rhin) et le Groupe SOS Santé
    (Meurthe-et-Moselle, déclaré en Moselle). Contrôle permanent : tous les établissements du fichier."""
    from pipeline import config
    from pipeline.sources import sae
    p, ident = _sae_brut()
    i = ident.rename(columns=str.lower)
    if "dep_diff" not in i:
        _ignore("millésime sans DEP_DIFF")
    dep = sae.departement_des_lignes(p, ident)
    attendu = (p["FI"].map(i.drop_duplicates("fi").set_index("fi")["dep_diff"].str.strip())
               .replace(config.SAE_DEPARTEMENTS_OUTRE_MER))
    assert (dep.fillna("") == attendu.fillna("")).all(), p.loc[dep != attendu, "FI"].unique()[:10]
    if (p["AN"].astype(str) == "2025").all():
        d = dict(zip(p["FI"], dep))
        assert d["750052037"] == "22" and d["920039674"] == "38", d
        assert d["670013754"] == "68" and d["570010181"] == "54", d
        assert d["980500011"] == "976"


def test_sae_indicateurs_au_departement_de_l_activite():
    """D1, effet sur les chiffres : chaque nombre départemental des indicateurs de la SAE, la confrontation des CMP et
    des CATTP, la charge par CMP, le statut des lits et les établissements suivent le département de l'activité. Les
    Côtes-d'Armor comptent les 186 lits de Saint-Jean-de-Dieu, Paris ne les compte plus."""
    import pandas as pd
    from pipeline import config
    from pipeline.sources import referentiel, sae
    p, ident = _sae_brut()
    ref = referentiel.charger(hors_ligne=True)
    hop = sae.charger(ref, hors_ligne=True)
    if not hop:
        _ignore("SAE absente")
    i = ident.rename(columns=str.lower).drop_duplicates("fi").set_index("fi")
    dd = i["dep_diff"].str.strip().replace(config.SAE_DEPARTEMENTS_OUTRE_MER)
    p = p.assign(dep=p["FI"].map(dd))
    t = hop["table"]
    deps = set(ref.deps["code"])
    # toutes les lignes, tous les indicateurs « TOT » de config.SAE_INDICATEURS (balayage complet)
    for iid, dis, cols, *_r in config.SAE_INDICATEURS:
        if iid == "sae_etp_psychologues":
            continue      # déclarations écartées traitées par test_sae_declarations_aberrantes_ecartees
        x = p[p["DIS"] == dis]
        n = x[cols].apply(pd.to_numeric, errors="coerce").groupby(x["dep"]).sum(min_count=1).sum(axis=1, min_count=1)
        pub = t[(t["indicateur"] == iid) & (t["niveau"] == "dep")].set_index("code")["nombre"]
        if pub.empty:
            continue      # sae_infanto, calculé seulement avec la part des moins de 15 ans
        for d in sorted(deps):
            a, b = n.get(d, float("nan")), pub.get(d, float("nan"))
            a = float("nan") if pd.isna(a) or a == 0 else a
            assert (pd.isna(a) and pd.isna(b)) or abs(a - b) < 1e-6, (iid, d, a, b)
    if (p["AN"].astype(str) == "2025").all():
        lits = t[(t["indicateur"] == "sae_lits_psy") & (t["niveau"] == "dep")].set_index("code")["nombre"]
        assert lits["22"] == 636 and lits["75"] == 1590, lits[["22", "75"]]
        cmp_ = hop["cmp_disciplines"].sum(axis=1)
        assert cmp_["22"] == 24, cmp_["22"]
        assert hop["etablissements"].at["750052037", "dep_siege"] == "22"
        assert hop["etp_psychiatres_sites"].at["750052037", "dep_siege"] == "22"
        assert hop["statut_lits"].loc["22"].sum() == 636
        # la charge par CMP suit (pipeline/sources/sae.py, charge_par_discipline)
        ch = hop["charge_disciplines"]
        assert (ch.loc[ch["dep"] == "22", "NB_CMP_SEUL"].sum()) >= 24 - 1
    # sites qui déclarent des places d'hôpital de jour, rangés au département de leur activité
    assert hop["dep_sites"].get("750052037") == "22"


def test_sae_un_manque_s_ecrit_non_declare():
    """R3. Mayotte et sa région ne déclarent aucune place d'hôpital de jour ni de nuit : « Places de jour et de nuit »
    publiait 0 et « Hôpital de jour » écrivait « non déclaré à la SAE » pour la même absence. Une seule règle : un
    département ou une région sans déclaration n'a pas de valeur et porte « non déclaré à la SAE ». Balayage : aucune
    valeur 0 dans les indicateurs de la SAE (la part du privé lucratif, vraie proportion, mise à part)."""
    from pipeline import config
    from pipeline.sources import referentiel, sae
    ref = referentiel.charger(hors_ligne=True)
    hop = sae.charger(ref, hors_ligne=True)
    if not hop:
        _ignore("SAE absente")
    t = hop["table"]
    zero = t[(t["indicateur"] != config.SAE_PART_PRIVE_LUCRATIF) & (t["valeur"] == 0)]
    assert zero.empty, zero.head(10)
    defs = {d["id"]: d for d in hop["defs"]}
    v = t[(t["indicateur"] == "sae_places_jour_psy") & (((t["niveau"] == "dep") & (t["code"] == "976"))
                                                      | ((t["niveau"] == "reg") & (t["code"] == "06")))]
    if len(v):
        assert v["valeur"].isna().all() and v["nombre"].isna().all(), v
        npub = defs["sae_places_jour_psy"].get("non_publies") or {}
        assert npub.get("dep", {}).get("976") == config.SAE_NON_DECLARE, npub
        assert npub.get("reg", {}).get("06") == config.SAE_NON_DECLARE, npub
    # chaque valeur vide d'un indicateur de la SAE a sa raison écrite
    for iid, d in defs.items():
        for niv in ("dep", "reg"):
            vides = set(t.loc[(t["indicateur"] == iid) & (t["niveau"] == niv) & t["valeur"].isna(), "code"])
            assert vides <= set((d.get("non_publies") or {}).get(niv, {})), (iid, niv, vides)


def test_manques_sae_departement_de_la_sae():
    """D1, structures : le masquage des types que la SAE recoupe lisait le département dans le numéro FINESS de
    l'établissement qui répond (75 pour Saint-Jean-de-Dieu, dont les hôpitaux de jour sont dans les Côtes-d'Armor),
    une seconde règle de rattachement à côté de celle de la SAE. Une seule règle : le département de l'activité déclaré
    à la SAE, le numéro FINESS seulement à défaut."""
    from pipeline import lieux
    sae = {"dep_sites": {"750052037": "22", "980500011": "976"}}
    assert lieux.departement_sae(["750052037", "980500011", "130000001"], sae) == ["22", "976", "13"]
    assert lieux.departement_sae(["750052037"], {}) == ["75"]


def test_ehpad_categorie_finess_seule():
    """D2. Le type EHPAD prenait aussi des unités du ROR rattachées à d'autres établissements (accueils de jour,
    résidences autonomie, USLD, EHPA) : 7 950 « EHPAD » pour 7 411 établissements ouverts de la catégorie 500 de FINESS.
    Une unité du ROR n'est un EHPAD que si son numéro FINESS est de la catégorie des EHPAD."""
    import pandas as pd
    from pipeline import lieux
    fin = pd.DataFrame({"nofinesset": ["E1", "J1", "R1"], "nofinessej": ["EJ1", "EJ2", "EJ3"],
                        "categetab": ["500", "207", "202"], "com": ["01001", "01002", "01003"],
                        "adresse": ["a", "b", "c"], "rs": ["EHPAD A", "Accueil de jour B", "Résidence C"]})
    u = pd.DataFrame({"cle": ["u1", "u2", "u3", "u4"], "commune": ["01001", "01002", "01003", "01004"],
                      "structure": ["s1", "s2", "s3", "s4"], "finess_ror": ["E1", "J1", "R1", None],
                      "voie": ["a", "b", "c", "d"], "nom": ["EHPAD A", "Accueil de jour B", "Résidence C", "EHPAD D"],
                      "lat": [46.0] * 4, "lon": [5.0] * 4, "categorie": ["21"] * 4, "age_min": [60.0] * 4,
                      "age_max": [120.0] * 4, "lits": [0] * 4, "maj": ["2026"] * 4, "structure_nom": ["x"] * 4,
                      "origine_commune": ["unite"] * 4})
    classes = pd.DataFrame({"cle": ["u1", "u2", "u3", "u4"], "type": ["lieu_ehpad"] * 4})
    x = lieux._lieux_ror(u, classes, fin)
    assert list(x["finess"]) == ["E1"], x[["lieu", "finess"]]
    # un type qui n'est pas défini par sa catégorie FINESS garde ses unités rattachées ailleurs
    classes2 = classes.assign(type="lieu_alzheimer")
    assert len(lieux._lieux_ror(u, classes2, fin)) == 4


def test_ehpad_vraies_donnees_categorie_500():
    """D2 sur les vraies bases en cache : toutes les unités du ROR rangées parmi les EHPAD relèvent d'un établissement de
    la catégorie 500 de FINESS (balayage complet)."""
    from pipeline import config, lieux
    from pipeline.sources import finess, referentiel, ror
    if not (config.BRUT / "ror").exists():
        _ignore("ROR non téléchargé")
    ref = referentiel.charger(hors_ligne=True)
    fin = finess.charger(True)
    r = ror.charger(True)
    if fin is None or not r:
        _ignore("FINESS ou ROR absents")
    u = lieux._unites_retenues(r, ref, fin)
    lr = lieux._lieux_ror(u, lieux.classer_unites(u), fin)
    cat = fin.set_index("nofinesset")["categetab"]
    e = lr[lr["type"] == "lieu_ehpad"]
    assert len(e) > 5000 and e["finess"].map(cat).eq("500").all(), e.loc[~e["finess"].map(cat).eq("500"),
                                                                         ["nom", "finess"]].head()


def _ref_jouet():
    import pandas as pd
    from types import SimpleNamespace
    com = pd.DataFrame({"code": ["a1", "a2", "b1", "b2", "c1"], "dep": ["A", "A", "B", "B", "C"],
                        "reg": ["R", "R", "R", "R", "S"], "epci": ["E1", "E1", "E2", "E2", "E3"],
                        "pop": [100, 100, 300, 300, 100]})
    deps = pd.DataFrame({"code": ["A", "B", "C"], "reg": ["R", "R", "S"], "pop": [200, 600, 100], "nom": list("ABC")})
    regs = pd.DataFrame({"code": ["R", "S"], "pop": [800, 100], "nom": ["R", "S"]})
    return SimpleNamespace(communes=com, deps=deps, regs=regs, epci=pd.DataFrame({"code": ["E1", "E2", "E3"],
                                                                                    "dep": ["A", "B", "C"]}))


def test_distances_france_regions_sans_departements_retires():
    """D3. Un département où les bases inscrivent moins de la moitié des structures que la SAE déclare n'a ni distance
    ni densité pour ce type, mais sa région et la France gardaient ses communes (CATTP, France 2,99 km au lieu de
    2,60 km ; Corse 41,4 km du seul fait de la Haute-Corse). Même champ à tous les niveaux : la région et la France sont
    calculées sans ses communes, pour ce type seulement."""
    import numpy as np
    import pandas as pd
    from pipeline import lieux
    ref = _ref_jouet()
    dist = pd.DataFrame({"t": [1.0, 2.0, 50.0, 60.0, 3.0], "u": [1.0, 2.0, 50.0, 60.0, 3.0]},
                        index=["a1", "a2", "b1", "b2", "c1"])
    exclus = {"t": {"B"}}
    r = lieux.resumer_distances(dist, ref, exclus=exclus)
    fr = r["fr"].set_index("type")
    reg = r["reg"].set_index(["code", "type"])
    # type t : B retiré, la région R se réduit à A, la France à A et C
    assert reg.at[("R", "t"), "distance_mediane_km"] <= 2 and reg.at[("R", "t"), "part_plus_20_km"] == 0
    assert fr.at["t", "distance_mediane_km"] <= 3 and fr.at["t", "part_plus_20_km"] == 0
    # type u : rien retiré, B pèse
    assert reg.at[("R", "u"), "part_plus_20_km"] == 0.75 and fr.at["u", "distance_mediane_km"] >= 50
    # les départements et intercommunalités ne changent pas (leur masquage est celui de masquer_manques)
    d = r["dep"].set_index(["code", "type"])
    assert d.at[("B", "t"), "distance_mediane_km"] >= 50
    # une région dont tous les départements sont retirés n'a pas de valeur, jamais une valeur faite d'autres territoires
    r2 = lieux.resumer_distances(dist, ref, exclus={"t": {"C"}})
    s = r2["reg"].set_index(["code", "type"])
    assert np.isnan(s.at[("S", "t"), "distance_mediane_km"]) and np.isnan(s.at[("S", "t"), "part_plus_20_km"])


def test_masquer_manques_recalcule_france_et_regions():
    """D3, de bout en bout dans masquer_manques : les distances de la région et de la France sont refaites sans le
    département retiré, et la limite dit que la région et la France sont calculées sans lui."""
    import pandas as pd
    from pipeline import lieux
    ref = _ref_jouet()
    dist = pd.DataFrame({"lieu_cattp": [1.0, 2.0, 50.0, 60.0, 3.0]}, index=["a1", "a2", "b1", "b2", "c1"])
    L = {"distances_communes": dist, "distances": lieux.resumer_distances(dist, ref),
         "manques_sae": pd.DataFrame({"code": ["B", "R"], "type": ["lieu_cattp"] * 2, "niveau": ["dep", "reg"],
                                      "inscrites": [0.0, 2.0], "declarees": [6.0, 8.0], "manque": [True, False]})}
    out = lieux.masquer_manques(L, ref)
    fr = L["distances"]["fr"].set_index("type")
    assert fr.at["lieu_cattp", "distance_mediane_km"] <= 3, fr
    reg = L["distances"]["reg"].set_index(["code", "type"])
    assert reg.at[("R", "lieu_cattp"), "distance_mediane_km"] <= 2
    lim = out["limites"]["manque_sae"]
    assert "région et la France" in lim["texte"] and "siège" not in lim["texte"], lim["texte"]
    assert "reg:R" in lim["territoires"] and "B" in lim["territoires"]["reg:R"], lim["territoires"]


def test_taux_regions_sans_departements_retires():
    """D3, densités : la région se calcule sur ses seuls départements publiés pour le type (nombre et public), la même
    règle pour le site, les fichiers et les rapports (lieux.taux_publics, argument champ)."""
    import numpy as np
    import pandas as pd
    from pipeline import lieux
    ref = _ref_jouet()
    mq = pd.DataFrame({"code": ["B"], "type": ["lieu_cattp"], "niveau": ["dep"], "inscrites": [0.0],
                       "declarees": [6.0], "manque": [True]})
    L = {"comptes": {"dep": pd.DataFrame({"code": ["A", "B", "C"], "type": ["lieu_cattp"] * 3, "n": [2, 0, 1]})},
         "manques_sae": mq}
    champ = lieux.champ_departements(L, ref, None)
    c = pd.DataFrame({"lieu_cattp": [2.0, 1.0]}, index=["R", "S"])
    pop = pd.Series([800, 100], index=["R", "S"])
    t, _ = lieux.taux_publics(c, pop, None, mq, "reg", champ=champ)
    assert abs(t.at["R", "lieu_cattp"] - 2 / 200 * 1e5) < 1e-9, t
    assert abs(t.at["S", "lieu_cattp"] - 1 / 100 * 1e5) < 1e-9
    # sans champ (ou sans département retiré), la règle d'avant
    t0, _ = lieux.taux_publics(c, pop, None, mq, "reg")
    assert abs(t0.at["R", "lieu_cattp"] - 2 / 800 * 1e5) < 1e-9
    # une région dont tous les départements sont retirés n'a pas de densité
    mq2 = mq.assign(code="C")
    L2 = dict(L, manques_sae=mq2)
    t2, _ = lieux.taux_publics(c, pop, None, mq2, "reg", champ=lieux.champ_departements(L2, ref, None))
    assert np.isnan(t2.at["S", "lieu_cattp"])


def test_taux_regions_meme_champ_partout():
    """D3, un même chiffre partout : les fichiers lieux_soins_reg.csv (pipeline/export.py) et la fiche de structures
    du rapport de région (pipeline/rapport_territoire.py) calculent la densité de la région avec le même champ que le
    site, en passant champ=lieux.champ_departements(...) à lieux.taux_publics."""
    from pipeline import config
    for f in ("export.py", "rapport_territoire.py"):
        src = (config.RACINE / "pipeline" / f).read_text(encoding="utf-8")
        assert "champ_departements(" in src, f"{f} : taux_publics appelé sans le champ des départements publiés"


def test_population_concernee_sans_departements_retires():
    """D3, distance du public (population_concernee) : même champ que la distance de tous les habitants, la région et
    la France sans les communes des départements où la distance n'est pas publiée, pour ce type seulement."""
    import pandas as pd
    from pipeline import lieux
    ref = _ref_jouet()
    idx = ["a1", "a2", "b1", "b2", "c1"]
    dist = pd.DataFrame({"lieu_cmp_enfants": [1.0, 2.0, 50.0, 60.0, 3.0]}, index=idx)
    publics = pd.DataFrame({"pop": [100, 100, 300, 300, 100], "moins_15": [20, 20, 60, 60, 20]}, index=idx)
    mq = pd.DataFrame({"code": ["B"], "type": ["lieu_cmp_enfants"], "niveau": ["dep"], "inscrites": [0.0],
                       "declarees": [6.0], "manque": [True]})
    L = {"distances_communes": dist, "manques_sae": mq,
         "couverture": pd.DataFrame({"type": ["lieu_cmp_enfants"], "complet": [True]})}
    L["distances"] = lieux.resumer_distances(dist, ref, exclus=lieux.departements_retires(mq))
    pc = lieux.population_concernee(L, ref, publics).set_index(["niveau", "code"])
    assert pc.at[("fr", "FR"), "distance_mediane_km_public"] <= 3, pc
    assert pc.at[("reg", "R"), "distance_mediane_km_public"] <= 2 and pc.at[("reg", "R"), "population"] == 200
    assert pc.at[("dep", "B"), "distance_mediane_km_public"] >= 50


# -- intégration des restes (16 décembre 2026) -------------------------------------------------------------------------
def test_textes_sae_departement_de_l_activite():
    """D1, textes : depuis que la SAE est rangée au département de l'activité (DEP_DIFF), aucun texte lu par le public
    ne dit plus que la SAE range un établissement ou ses CMP au département de son siège, ni que l'entité qui répond
    l'emporte (limite « sae », dictionnaire des fichiers, rapports, bande de la fiche, page méthode)."""
    import re

    from pipeline import config
    textes = [config.LIMITES["sae"]["texte"], config.LIMITES_COURT["sae"]]
    for f in ("pipeline/rapport.py", "pipeline/rapport_territoire.py", "pipeline/bandes_fiche.py",
              "pipeline/dictionnaire.py", "gabarits/methode.html"):
        textes.append((config.RACINE / f).read_text(encoding="utf-8"))
    tout = "\n".join(textes)
    for motif in (r"département de son siège", r"dont le siège est dans le", r"Département du siège",
                  r"région du siège de l'établissement", r"au siège de leur\s+\"?\s*\"?établissement",
                  r"département de l'entité qui répond"):
        assert not re.search(motif, tout), motif
    assert "département où l'établissement exerce son activité" in config.LIMITES["sae"]["texte"]


def test_manques_sae_phrase_distance_france_sans_eux():
    """D3, texte du rapport : la distance de la France du tableau des structures est calculée sans les départements
    retirés (lieux.masquer_manques), la phrase ne dit plus qu'elle les compte et peut être surestimée."""
    import pandas as pd
    from types import SimpleNamespace

    from pipeline import rapport
    ref = _ref_jouet()
    C = SimpleNamespace(ref=ref)
    L = {"manques_sae": pd.DataFrame({"code": ["B"], "type": ["lieu_cattp"], "niveau": ["dep"], "inscrites": [0.0],
                                      "declarees": [6.0], "manque": [True]})}
    p = rapport._manques_sae_phrase(C, L, pd.DataFrame({"type": ["lieu_cattp"]}))
    assert "calculée sans eux" in p and "surestim" not in p, p


def test_analyses_nationales_distances_sans_departements_retires():
    """D3, analyses nationales des distances des communes (escalier selon le niveau de vie, inégalités de distance,
    typologie) : les communes d'un département retiré pour un type (moins de la moitié des structures de la SAE
    inscrites) en sortent pour ce type seulement, le champ de la France des distances (resumer_distances, exclus=).
    Avant, elles y restaient jusqu'à masquer_distances_communes, appelé après ces analyses."""
    import numpy as np
    import pandas as pd

    from pipeline import lieux
    ref = _ref_jouet()
    idx = ["a1", "a2", "b1", "b2", "c1"]
    dist = pd.DataFrame({"lieu_cattp": [1.0, 2.0, 50.0, 60.0, 3.0], "lieu_cmp_adultes": [1.0, 2.0, 50.0, 60.0, 3.0]},
                        index=idx)
    mq = pd.DataFrame({"code": ["B"], "type": ["lieu_cattp"], "niveau": ["dep"], "inscrites": [0.0],
                       "declarees": [6.0], "manque": [True]})
    L = {"distances_communes": dist, "manques_sae": mq,
         "couverture": pd.DataFrame({"type": ["lieu_cattp", "lieu_cmp_adultes"], "complet": [True, True]}),
         "comptes": {"epci": pd.DataFrame({"code": ["E1", "E2", "E3"] * 2,
                                           "type": ["lieu_cattp"] * 3 + ["lieu_cmp_adultes"] * 3,
                                           "n": [2, 0, 1, 2, 3, 1]})}}
    g = lieux.communes_gardees(L, ref, dist.index)
    assert list(g) == ["lieu_cattp"] and g["lieu_cattp"].tolist() == [True, True, False, False, True]
    # escalier : un seul groupe de niveau de vie par intercommunalité
    rev = pd.Series([10.0, 20.0, 30.0], index=["E1", "E2", "E3"])
    es = lieux.escalier_distances(L, ref, rev).set_index(["type", "decile"])
    cattp = es.loc["lieu_cattp"]
    assert cattp["distance_mediane_km"].max() <= 3 and (cattp["part_plus_20_km"] == 0).all(), cattp
    assert es.loc["lieu_cmp_adultes"]["distance_mediane_km"].max() >= 50
    # inégalités : habitants-kilomètres et population de l'intercommunalité du département retiré vides pour ce type
    _p, hk, pt = lieux._par_epci(L, ref, ["lieu_cattp", "lieu_cmp_adultes"])
    assert np.isnan(hk.at["E2", "lieu_cattp"]) and pt.at["E2", "lieu_cattp"] == 0
    assert hk.at["E2", "lieu_cmp_adultes"] == 300 * 50 + 300 * 60 and pt.at["E2", "lieu_cmp_adultes"] == 600
    # typologie : nombres, habitants et distances sans le département retiré, pour ce type
    aff = pd.DataFrame({"famille": ["sm"] * 3, "code": ["E1", "E2", "E3"], "classe": [1, 1, 2]})
    import pipeline.lieux_profil as LP
    orig = LP.types_avec
    LP.types_avec = lambda a, f=None: ["lieu_cattp", "lieu_cmp_adultes"]
    try:
        ty = lieux.typologie_lieux(aff, L, ref).set_index(["type", "classe"])
    finally:
        LP.types_avec = orig
    assert abs(ty.at[("lieu_cattp", 1), "lieux_pour_100000"] - 2 / 200 * 1e5) < 1e-9, ty
    assert ty.at[("lieu_cattp", 1), "distance_mediane_km"] <= 2
    assert abs(ty.at[("lieu_cmp_adultes", 1), "lieux_pour_100000"] - 5 / 800 * 1e5) < 1e-9
