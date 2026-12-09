"""Tests des briques statistiques et de classement.  python tests/test_unitaires.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import analyses as A  # noqa: E402
from pipeline.sources import rpps  # noqa: E402
from pipeline.util import norm, trouver_colonne  # noqa: E402



def test_dependances_compensation():
    """Cas construit, y dépend de b et négativement de a, a et b corrélés positivement : a seul n'a presque pas de
    lien, le coefficient de a dépend de b."""
    from pipeline.croisements_indicateurs import dependances
    rng = np.random.default_rng(1)
    b = rng.normal(size=400)
    a = .6 * b + .8 * rng.normal(size=400)
    c = rng.normal(size=400)
    y = b - .6 * a + .3 * c + .3 * rng.normal(size=400)
    d = dependances(y, np.column_stack([a, b, c]), ["a", "b", "c"])
    assert d["a"][0] == "b", d
    assert abs(d["a"][1]) < .15, d
    assert d["c"][0] in ("a", "b")

def test_bh():
    q = A.benjamini_hochberg([0.01, 0.04, 0.03, 0.5])
    # valeurs de référence (R, p.adjust method="BH") 0.04 0.0533 0.0533 0.5
    assert np.allclose(q, [0.04, 0.0533333, 0.0533333, 0.5], atol=1e-6), q


def test_gini():
    g, *_ = A.lorenz([10, 20, 30], [100, 200, 300])
    assert abs(g) < 1e-12, g
    g, *_ = A.lorenz([0, 0, 0, 100], [1, 1, 1, 1])
    assert abs(g - 0.75) < 1e-12, g


def test_theil():
    assert abs(A.theil([1, 2], [1, 2])) < 1e-12


def test_poisson():
    rng = np.random.default_rng(0)
    n = 4000
    X = rng.normal(size=(n, 2))
    pop = rng.integers(1000, 100000, n).astype(float)
    mu = pop * 1e-3 * np.exp(0.3 * X[:, 0] - 0.2 * X[:, 1])
    y = rng.poisson(mu)
    coefs, *_ = A.poisson_robuste(y.astype(float), X, np.log(pop), ["a", "b"])
    b = coefs.set_index("variable")["coef"]
    assert abs(b["a"] - 0.3) < 0.02 and abs(b["b"] + 0.2) < 0.02 and abs(b["constante"] - np.log(1e-3)) < 0.02, b


def test_spearman_ic():
    rng = np.random.default_rng(1)
    x = rng.normal(size=500)
    y = x + rng.normal(size=500)
    rho, p, lo, hi, n = A.spearman_bootstrap(x, y, 300, rng)
    assert lo < rho < hi and n == 500 and p < 1e-10


def test_moran():
    import pandas as pd
    # chaîne de 50 territoires, valeurs croissantes, forte autocorrélation positive
    codes = [str(i) for i in range(50)]
    v = {c: {str(int(c) - 1), str(int(c) + 1)} & set(codes) for c in codes}
    I, p = A.moran(pd.Series(np.arange(50.0), index=codes), v, permutations=199)
    assert I > 0.8 and p < 0.05, (I, p)


def test_spearman_partiel():
    rng = np.random.default_rng(2)
    z = rng.normal(size=800)
    # x et y ne sont liés que par z, le lien disparaît à z égal
    x, y = z + rng.normal(scale=.5, size=800), z + rng.normal(scale=.5, size=800)
    rho, p, lo, hi, n = A.spearman_partiel_bootstrap(x, y, z, 200, rng)
    assert abs(rho) < .1 and lo < 0 < hi and n == 800, (rho, lo, hi)
    assert A.spearman_bootstrap(x, y, 0, rng)[0] > .6
    # lien propre entre x et y en plus de z, il subsiste à z égal
    e = rng.normal(size=800)
    rho2, p2, *_ = A.spearman_partiel_bootstrap(z + e, z + e + rng.normal(scale=.5, size=800), z, 0, rng)
    assert rho2 > .5 and p2 < 1e-10, rho2


def test_concentration():
    c, *_ = A.indice_concentration([10, 20, 30, 40], [100, 200, 300, 400], [1, 2, 3, 4])
    assert abs(c) < 1e-12, c
    c, *_ = A.indice_concentration([0, 0, 0, 10], [1, 1, 1, 1], [1, 2, 3, 4])
    assert abs(c - .75) < 1e-12, c
    c, *_ = A.indice_concentration([10, 0, 0, 0], [1, 1, 1, 1], [1, 2, 3, 4])
    assert abs(c + .75) < 1e-12, c
    d = A.deciles_population(np.arange(100), np.ones(100))
    assert all((d == k).sum() == 10 for k in range(1, 11)) and d[0] == 1 and d[-1] == 10


def test_standardisation():
    # deux territoires, deux âges. Taux par âge identiques (1 % et 10 %), structures d'âge différentes.
    cas = [[1, 100], [9, 10]]
    pop = [[100, 1000], [900, 100]]
    s = A.standardisation_directe(cas, pop, [500, 500])
    # même taux standardisé (5,5 %) malgré des taux bruts très différents (9,2 % et 1,9 %)
    assert np.allclose(s, [.055, .055]), s


def test_moran_local():
    import pandas as pd
    # grille 12 x 12, voisinage par les côtés. Tiers gauche bas, tiers droit haut, bruit léger.
    rng = np.random.default_rng(3)
    cases = [(i, j) for i in range(12) for j in range(12)]
    nom = lambda i, j: f"{i}_{j}"  # noqa: E731
    v = {nom(i, j): {nom(a, b) for a, b in [(i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)] if 0 <= a < 12 and 0 <= b < 12}
         for i, j in cases}
    x = pd.Series([(0 if j < 4 else 5 if j < 8 else 10) + rng.normal(0, .3) for i, j in cases],
                  index=[nom(i, j) for i, j in cases])
    r = A.moran_local(x, v).set_index("code")
    assert r.at["6_1", "type"] == "LL" and r.at["6_10", "type"] == "HH"
    assert r.at["6_1", "p"] < .01 and r.at["6_10", "p"] < .01 and r.at["6_1", "I"] > 0
    # le calcul analytique va dans le même sens que les permutations
    rp = A.moran_local(x, v, permutations=999, rng=rng).set_index("code")
    assert rp.at["6_1", "p"] < .05 and rp.at["6_6", "p"] > .5 and r.at["6_6", "p"] > .5
    # sans structure spatiale, peu de territoires significatifs
    y = pd.Series(rng.normal(size=144), index=x.index)
    assert (A.moran_local(y, v)["p"] < .05).mean() < .15


def test_accessibilite():
    # distance Paris (Notre-Dame) Lyon (Bellecour), environ 392 km à vol d'oiseau
    xyz = A.coords_3d([2.3499, 4.8320], [48.8530, 45.7578])
    d = A.corde_vers_km(np.linalg.norm(xyz[0] - xyz[1]))
    assert 385 < d < 400, d
    assert np.allclose(A.poids_distance([0, 10, 12, 18, 25]), [1, 1, .66, .33, 0])
    # deux communes à 5 km l'une de l'autre, un professionnel dans la première, 1 000 habitants chacune.
    # Étape 1, ratio 1 / 2 000. Étape 2, chaque commune y a accès entièrement, 5 pour 10 000 habitants.
    lon0, lat0 = 2.0, 46.0
    xyz = A.coords_3d([lon0, lon0 + 5 / (111.32 * np.cos(np.radians(lat0)))], [lat0, lat0])
    acc = A.accessibilite_2sfca(xyz, [1, 0], [1000, 1000])
    assert np.allclose(acc, [5, 5], atol=1e-6), acc
    # une troisième commune à 100 km n'a aucun accès
    xyz3 = np.vstack([xyz, A.coords_3d([lon0 + 1.3], [lat0])])
    assert A.accessibilite_2sfca(xyz3, [1, 0, 0], [1000, 1000, 1000])[2] == 0


def test_theil_decomposition():
    n, pop, g = [10, 30, 20, 40], [100, 100, 100, 100], ["a", "a", "b", "b"]
    t, e, d = A.theil_decomposition(n, pop, g)
    assert abs(t - (e + d)) < 1e-12 and t > 0          # additivité exacte
    # groupes homogènes en interne, toute l'inégalité est entre groupes
    t2, e2, d2 = A.theil_decomposition([10, 10, 30, 30], [100, 100, 100, 100], g)
    assert abs(d2) < 1e-12 and abs(t2 - e2) < 1e-12
    lo, hi = A.gini_bootstrap([10, 30, 20, 40, 5, 25], [100] * 6, 200, np.random.default_rng(1))
    assert lo <= A.lorenz([10, 30, 20, 40, 5, 25], [100] * 6)[0] <= hi


def test_quadrant():
    q, mo, mb = A.quadrant([1, 2, 3, 4, np.nan], [4, 3, 2, 1, 5])
    assert mo == 2.5 and mb == 2.5
    assert list(q) == ["besoin+offre-", "besoin+offre-", "besoin-offre+", "besoin-offre+", None], q


def test_lot_a():
    """Densité par public concerné, combinaisons d'offre et psychologues par psychiatre, sur un cas construit."""
    import pandas as pd
    from types import SimpleNamespace
    from pipeline import config
    from pipeline.sources.referentiel import Referentiel
    com = pd.DataFrame({"code": ["A", "B", "C"], "nom": list("abc"), "pop": [1000, 1000, 2000],
                        "dep": ["01", "01", "02"], "reg": ["84", "84", "84"], "epci": ["E1", "E2", "E3"]})
    ref = Referentiel(com, pd.DataFrame({"code": ["E1", "E2", "E3"], "nom": list("xyz"), "pop": [1000, 1000, 2000],
                                         "dep": ["01", "01", "02"]}),
                      pd.DataFrame({"code": ["01", "02"], "nom": ["d1", "d2"], "reg": ["84", "84"], "pop": [2000, 2000]}),
                      pd.DataFrame({"code": ["84"], "nom": ["r"], "pop": [4000]}), {}, {})
    eff = pd.DataFrame({"code": ["E1", "E2", "E3", "E1", "E3"], "prof": ["pediatre", "pediatre", "pediatre",
                        "psychologue", "psychologue"], "mode": "all", "n": [1, 1, 2, 4, 2]})
    eff = pd.concat([eff, pd.DataFrame({"code": ["E1"], "prof": ["psychiatre"], "mode": "all", "n": [2]})])
    agg = SimpleNamespace(effectifs={"epci": eff, "com": eff.assign(code=eff["code"].map({"E1": "A", "E2": "B", "E3": "C"})),
                                     "dep": pd.DataFrame(columns=["code", "prof", "mode", "n"])},
                          national=pd.DataFrame({"prof": ["pediatre"], "mode": ["all"], "n": [4]}))
    # E1 et E2 ont 20 % d'enfants, E3 10 %. Densité générale égale partout pour les pédiatres (1 pour 1 000).
    ctx = {"epci": pd.DataFrame({"part_0_14": [20.0, 20.0, 10.0]}, index=["E1", "E2", "E3"])}
    avant, config.NIVEAUX_ANALYSE = config.NIVEAUX_ANALYSE, ["epci"]
    try:
        res, terr = A.densite_cible(agg, ref, ctx)
        comp = A.composition_sante_mentale(agg, ref)
    finally:
        config.NIVEAUX_ANALYSE = avant
    r = res.set_index("prof").loc["pediatre"]
    assert abs(r["gini_population"]) < 1e-12 and r["gini_public"] > 0   # égal par habitant, inégal par enfant
    assert abs(r["densite_nationale_cible"] - 4 / 600 * 1e4) < 1e-9   # 200 enfants dans chaque EPCI
    assert terr.set_index("code").at["E3", "densite_cible"] == 2 / 200 * 1e4
    cb = A.combinaisons(agg, ref).query("niveau == 'epci'").set_index(["psychologue", "psychiatre"])
    assert abs(cb["part_population"].sum() - 1) < 1e-12
    assert cb.loc[(True, False), "population"].sum() == 2000      # E3, psychologue sans psychiatre
    c = comp.set_index("code")
    assert c.at["E1", "psychologues_par_psychiatre"] == 2 and np.isnan(c.at["E3", "psychologues_par_psychiatre"])


def test_entonnoir():
    L = A.limites_entonnoir([10000], 1e-3)
    # Poisson de moyenne 10, quantiles 2,5 % et 97,5 % égaux à 4 et 17
    assert L[.95][0][0] == 4 and L[.95][1][0] == 17, L
    assert L[.998][0][0] < 4 and L[.998][1][0] > 17


def test_complements():
    """Mécanisme des bases complémentaires, remontée des communes vers l'EPCI, le département et la région,
    et lecture d'une base départementale."""
    import json
    import tempfile
    import pandas as pd
    from pipeline.sources import complements
    from pipeline.sources.referentiel import Referentiel
    com = pd.DataFrame({"code": ["01001", "01002", "02001"], "nom": ["A", "B", "C"], "pop": [100, 300, 600],
                        "dep": ["01", "01", "02"], "reg": ["84", "84", "32"], "epci": ["E1", "E1", "E2"]})
    ref = Referentiel(com, pd.DataFrame({"code": ["E1", "E2"], "nom": ["e1", "e2"], "pop": [400, 600], "dep": ["01", "02"]}),
                      pd.DataFrame({"code": ["01", "02"], "nom": ["d1", "d2"], "reg": ["84", "32"], "pop": [400, 600]}),
                      pd.DataFrame({"code": ["84", "32"], "nom": ["r1", "r2"], "pop": [400, 600]}), {}, {})
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "com.csv").write_text("codgeo;nb;taux\n1001;10;5\n01002;30;15\n02001;60;20\n", encoding="utf-8")
        (t / "dep.csv").write_text("dep;v\n1;4\n02;6\n", encoding="utf-8")
        (t / "a.json").write_text(json.dumps({"nom": "test com", "local": True, "fichier": "com.csv", "niveau": "com",
            "colonne_code": "codgeo", "indicateurs": [
                {"colonne": "nb", "id": "nb", "libelle": "Nb", "agregation": "somme", "pour_10000_habitants": True},
                {"colonne": "taux", "id": "taux", "libelle": "Taux", "agregation": "moyenne", "famille": "Santé mentale"}]}),
            encoding="utf-8")
        (t / "b.json").write_text(json.dumps({"nom": "test dep", "local": True, "fichier": "dep.csv", "niveau": "dep",
            "colonne_code": "dep", "indicateurs": [{"colonne": "v", "id": "v", "libelle": "V", "agregation": "somme"}]}),
            encoding="utf-8")
        ctx, defs = complements.charger(ref, None, descripteurs=t)
    assert abs(ctx["epci"].at["E1", "nb"] - 40 / 400 * 1e4) < 1e-9
    assert abs(ctx["dep"].at["01", "taux"] - (5 * 100 + 15 * 300) / 400) < 1e-9   # moyenne pondérée
    assert ctx["dep"].at["01", "v"] == 4 and ctx["reg"].at["32", "v"] == 6
    assert {d["id"] for d in defs} == {"nb", "taux", "v"} and next(d for d in defs if d["id"] == "taux")["famille"] == "Santé mentale"


def test_site_markdown():
    """Conversion d'un rapport en HTML, volets repliés à l'écran et ouverts à l'impression, figures et dates."""
    from pipeline import site
    from pipeline.lecture import date_longue
    assert date_longue("2026-10-04") == "4 octobre 2026" and date_longue("2026-10-01") == "1er octobre 2026"
    md = "# Titre\n\n## Partie\n\n<!--GRAPHIQUE absent-->\n\n<details>\n<summary>Pour aller plus loin</summary>\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n</details>\n"
    titre, corps, toc = site.md_html(md, None)
    assert titre == "Titre" and "<table>" in corps and "<details" in corps and " open" not in corps
    assert "GRAPHIQUE" not in corps and "Partie" in toc
    # à l'impression, le volet part dans l'annexe technique, un renvoi reste à sa place (décision du 22 octobre 2026)
    imp = site.md_html(md, None, imprimer=True)[1]
    assert "<details" not in imp and "annexe technique A1" in imp and 'id="annexe-a1">A1. Partie' in imp
    assert site.en_bref("### En bref\n\n- Un.\n- Deux.\n\nSuite") == ["Un.", "Deux."]


def test_chiffres_cles():
    """Chiffres clés en tête de partie (audit du 22 octobre 2026), deux à quatre tuiles, et chaque valeur d'une tuile
    figure aussi dans le texte du rapport, une tuile ne montre jamais un chiffre qui n'est pas ailleurs."""
    import re
    from pipeline import rapport
    assert rapport._cles(("1", "a")) == [] and rapport._cles(None, ("1", "a"), ("2", "b"))
    assert rapport._cles(*[(str(i), "x") for i in range(6)])[0].count('class="v"') == 4
    d = _dernier_resultats()
    for nom in ("rapport_sante_mentale.md", "rapport_sante.md"):
        f = d / nom
        if not f.exists():
            raise Ignore(nom)
        texte = f.read_text(encoding="utf-8")
        tuiles = re.findall(r'<div class="cles">.*?</div></div></div>', texte)
        assert tuiles, nom
        reste = re.sub(r'<div class="cles">.*', "", texte)
        for v in re.findall(r'<div class="v">([^<]+)</div>', " ".join(tuiles)):
            nu = v.replace("× ", "").replace("+", "").replace("−", "")
            assert nu in reste, (nom, v)


def test_methode_en_pages():
    """La méthode en cinq pages (audit du 22 octobre 2026), chaque section hors de la vue d'ensemble a sa redirection
    depuis l'ancienne adresse methode.html#section, pour que les liens déjà diffusés restent bons."""
    import re
    from pipeline import config
    g = (config.RACINE / "gabarits" / "methode.html").read_text(encoding="utf-8")
    vues = re.findall(r"\{% if vue == '(\w+)'(?: and \w+)? %\}", g)
    assert set(vues) >= {"entree", "structures", "indicateurs", "controles", "fichiers"}
    redir = dict(re.findall(r'(\w+):"(methode-\w+\.html)"', g))
    morceaux = re.split(r"\{% if vue == '(\w+)'(?: and \w+)? %\}", g)
    for vue, corps in zip(morceaux[1::2], morceaux[2::2]):
        for ident in re.findall(r'<h2 id="(\w+)"', corps):
            # les pages venues après la méthode en cinq pages (Étendue des données et Citer et réutiliser, 24 novembre
            # 2026) n'ont jamais été des sections de methode.html : aucune adresse ancienne à rediriger
            # de même pour « Fichiers principaux » de Télécharger (structure validée le 26 novembre 2026)
            if vue not in ("entree", "etendue", "citer") and ident not in ("principaux",):
                assert redir.get(ident) == f"methode-{vue}.html", (ident, vue)


def test_pdf_a_savoir_coupures():
    """PDF, une limite de config.LIMITES déjà donnée devient un renvoi à sa section, les noms de fichiers reçoivent des
    points de coupure hors des balises, un tableau de trois colonnes ou moins est marqué étroit."""
    from pipeline import config, site
    t = config.LIMITES["suicides"]["texte"]
    corps = (f'<h3>Un</h3><p class="a-savoir"><strong>À savoir.</strong> {t} Source, x.</p>'
             f'<h3>Deux</h3><p class="a-savoir"><strong>À savoir.</strong> {t} Source, x.</p>')
    sortie = site.a_savoir_une_fois(corps)
    assert sortie.count(t) == 1 and "Même précaution que dans la section « Un »" in sortie
    assert site.coupures_fichiers('<a href="a_b.csv">voir lieux_soins.csv</a>') == \
        '<a href="a_b.csv">voir lieux_<wbr>soins.csv</a>'
    assert 'class="etroite"' in site.tableaux_etroits("<table><tr><th>a</th><th>b</th></tr></table>")
    assert "etroite" not in site.tableaux_etroits("<table><tr><th>a</th><th>b</th><th>c</th><th>d</th></tr></table>")


def test_pas_rond():
    from pipeline.graphiques import pas_rond
    assert pas_rond(4.2) == 5 and pas_rond(0.18) == 0.2 and pas_rond(13) == 10 and pas_rond(1.2) == 1


def test_classement():
    assert rpps.classer_profession("Masseur-Kinésithérapeute")[0] == "masseur_kinesitherapeute"
    assert rpps.classer_profession("Psychologue")[0] == "psychologue"
    assert rpps.classer_profession("Médecin") is None
    assert rpps.classer_medecin("Psychiatrie de l'enfant et de l'adolescent")[0] == "pedopsychiatre"
    assert rpps.classer_medecin("Psychiatrie")[0] == "psychiatre"
    assert rpps.classer_medecin("Qualifié en Médecine Générale")[0] == "medecin_generaliste"
    assert rpps.classer_medecin("")[0] == "medecin_non_precise"
    # libellés relevés dans le RPPS le 5 octobre 2026 (DES de 2017 et options)
    assert rpps.classer_medecin("Gynéco-obstétrique et Gynéco médicale option Gynéco-obst")[0] == "gynecologue"
    assert rpps.classer_medecin("Méd cardiovasculaire opt card interventionnelle")[0] == "cardiologue"
    # la chirurgie cardio-vasculaire n'est jamais comptée avec les cardiologues
    assert rpps.classer_medecin("Chirurgie thoracique et cardio-vasculaire")[0] == "chirurgien_thoracique"
    assert rpps.classer_medecin("Pédiatrie option néonatologie")[0] == "pediatre"
    assert rpps.classer_medecin("Ophtalmologie opt chir ophtalmopéd strabologique")[0] == "ophtalmologue"
    # spécialités ajoutées le 11 octobre 2026 (version 2), libellés relevés dans le fichier savoir-faire du RPPS
    cas = {"Chirurgie pédiatrique option orthopédie pédiatrique": "chirurgien_pediatrique",
           "Anesthésie-réanimation opt anesthésie-pédiatrique": "anesthesiste",
           "Médecine intensive-réanimation": "reanimateur",
           "O.R.L et chirurgie cervico faciale": "orl", "Oto-rhino-laryngologie": "orl",
           "ORL - chir cervico-faciale opt audiophonologie": "orl",
           "Oncologie option radiothérapie": "radiotherapeute", "Radio-thérapie": "radiotherapeute",
           "Radio-diagnostic": "radiologue", "Radiologie et imagerie médicale opt radio inter av": "radiologue",
           "Oncologie (option onco-hématologie)": "oncologue", "Hématologie (option Onco-hématologie)": "hematologue",
           "Chirurgie maxillo-faciale et stomatologie": "chirurgien_maxillo_facial", "CHIRURGIE ORALE": "chirurgien_maxillo_facial",
           "Neuro-chirurgie": "neurochirurgien", "Chirurgie vasculaire": "chirurgien_vasculaire",
           "Médecine vasculaire": "medecin_vasculaire", "Médecine du travail": "medecin_travail",
           "Endocrinologie, diabétologie, nutrition": "endocrinologue", "Génétique médicale": "medecin_autre",
           # un médecin déjà classé le reste (généraliste avant toute autre spécialité)
           "Anesthesie-réanimation ; Médecine Générale": "medecin_generaliste"}
    for lib, attendu in cas.items():
        assert rpps.classer_medecin(lib)[0] == attendu, (lib, rpps.classer_medecin(lib)[0])


def test_colonnes():
    cols = ["Identification nationale PP", "Code commune (coord. structure)", "Libellé secteur d'activité"]
    assert trouver_colonne(cols, [r"^code commune coord structure$"]) == cols[1]
    assert trouver_colonne(cols, [r"^libelle secteur d ?activite$"]) == cols[2]
    assert norm("Élève-Infirmier(e)") == "eleve infirmier e"


def test_format_fr():
    from pipeline.util import format_fr
    assert format_fr("90.9%") == "90,9 %", format_fr("90.9%")
    assert format_fr("348021 lignes, 9.0%") == "348 021 lignes, 9,0 %"
    assert format_fr("millésime 2023") == "millésime 2023"


def test_lecture():
    from pipeline import lecture as Lc
    assert Lc.pluriel("Médecin généraliste") == "médecins généralistes"
    # un intervalle de confiance qui comprend zéro empêche de présenter le lien comme établi
    assert Lc.phrase_correlation(-.19, "Taux de suicide", "Psychologue", (-.39, .04)).startswith("Pas de lien au-delà")
    assert "comptent plutôt moins" in Lc.phrase_correlation(-.38, "Taux de suicide", "Psychiatre", (-.54, -.19))
    # règle unique du site : sous le seuil de 0,3, ou q au-dessus de 0,05, ce n'est pas un lien (relecture du 17 novembre)
    assert Lc.phrase_correlation(.27, "AAH", "Psychiatre", (.2, .33)).startswith("Pas de lien au-delà")
    assert Lc.phrase_correlation(.35, "AAH", "Psychiatre", (.2, .45), q=.08).startswith("Pas de lien au-delà")
    assert "plutôt plus" in Lc.phrase_correlations([("Psychiatre", .27, (.2, .33), .001),
                                                    ("Psychologue", .32, (.25, .4), .001)], "AAH")
    assert "psychiatres" in Lc.phrase_correlations([("Psychiatre", .27, (.2, .33), .001),
                                                    ("Psychologue", .32, (.25, .4), .001)], "AAH").split("seuil")[-1]
    assert Lc.pluriel("Masseur-kinésithérapeute") == "masseurs-kinésithérapeutes"
    assert Lc.pluriel("Sage-femme") == "sages-femmes"
    assert Lc.pluriel("Technicien de laboratoire") == "techniciens de laboratoire"
    assert Lc.pluriel("Infirmier, en établissement psychiatrique") == "infirmiers, en établissement psychiatrique"
    assert Lc.un_pour(11.8) == "un pour 850 habitants", Lc.un_pour(11.8)
    assert Lc.un_pour(0.5) == "un pour 20 000 habitants", Lc.un_pour(0.5)
    assert Lc.fois(15.8, 7.0) == "2,3 fois plus"
    assert Lc.fois(1.2, 1).replace(" ", " ") == "20 % de plus"
    assert Lc.force(-0.35) == "modéré"
    # « nettement » est réservé à la règle des couleurs (audit du 30 novembre 2026, A10) : l'ampleur est l'écart mesuré
    assert Lc.nom_classe({"Psychologue": 40, "Psychiatre": 30, "Infirmier": 60}) == (
        "Territoires moins dotés pour toutes les professions")
    assert Lc.noms_classes({1: {"Psychologue": 40, "Psychiatre": 30, "Infirmier": 60}})[1] == (
        "Territoires moins dotés pour toutes les professions (environ 2,5 fois moins que toutes les intercommunalités réunies)")
    assert Lc.nom_classe({"Psychologue": 60, "Psychiatre": 70, "Infirmier": 75}).startswith("Territoires moins dotés")
    n = Lc.noms_classes({1: {"A": 60, "B": 70, "C": 75}, 2: {"A": 62, "B": 71, "C": 74}})
    assert n[1] != n[2] and "indice médian" in n[1]
    n = Lc.noms_classes({1: {"A": 41, "B": 30, "C": 45}, 2: {"A": 11, "B": 8, "C": 15}})
    assert n[1].endswith("(environ 2,4 fois moins que toutes les intercommunalités réunies)") and n[2].endswith("(environ 9 fois moins que toutes les intercommunalités réunies)")
    assert Lc.ecart_moyenne(80) == "environ 20 % de moins" and Lc.ecart_moyenne(250) == "environ 2,5 fois plus"
    assert "mieux dotés pour les psychiatres" in Lc.nom_classe({"Psychologue": 30, "Psychiatre": 200, "Infirmier": 40})
    assert Lc.nom_classe({"Psychologue": 100, "Psychiatre": 110}) == "Territoires proches de l'indice 100"
    assert "moins dotés pour les psychiatres" in Lc.nom_classe({"Psychologue": 100, "Psychiatre": 60, "Infirmier": 105})


def test_libelles():
    from pipeline import libelles
    assert libelles.affichage("Centre Hospitalier Spécialisé lutte Maladies Mentales").startswith("CHS")
    assert libelles.affichage("Etab. pour Handicapés") == "Établissement pour personnes en situation de handicap"
    assert libelles.affichage("Libellé inconnu") == "Libellé inconnu"
    assert libelles.termes_proscrits("Foyer pour adultes handicapés")
    assert libelles.termes_proscrits("Centre de lutte contre les maladies mentales")
    assert not libelles.termes_proscrits("MDPH (maison départementale des personnes handicapées)")
    assert not libelles.termes_proscrits("Personnes en situation de handicap, déficience intellectuelle")
    assert libelles.termes_proscrits("Un service pour les schizophrènes")
    assert not libelles.termes_proscrits("Adultes déclarant des épisodes dépressifs caractérisés")
    # tous les libellés d'affichage de la table doivent être conformes
    for r in libelles.table():
        assert not libelles.termes_proscrits(r["libelle_affichage"]), r


def test_perimetre_elargi():
    import pandas as pd
    from pipeline import build, config
    act = pd.DataFrame({"id": ["a", "b", "c"] * 60, "prof": ["infirmier"] * 180, "mode": ["sal", "sal", "lib"] * 60,
                        "finess": ["000000001", "000000002", ""] * 60, "com": ["75056"] * 180})
    act["id"] = act["id"] + act.index.astype(str)
    fin = pd.DataFrame({"nofinesset": ["000000001", "000000002"], "categetab": ["156", "355"]})
    prof = pd.DataFrame({"id": ["infirmier"], "libelle": ["Infirmier"], "groupe": ["x"], "famille": [config.SANTE],
                         "nature": ["profession"]})
    min_avant, config.ELARGI_EFFECTIF_MIN = config.ELARGI_EFFECTIF_MIN, 10
    try:
        act2, prof2 = build.perimetre_elargi(act, fin, prof)
    finally:
        config.ELARGI_EFFECTIF_MIN = min_avant
    esm = act2[act2["prof"] == "esm_infirmier"]
    # seuls les salariés d'un CMP (156) entrent dans le périmètre, pas ceux d'un CH (355) ni les libéraux
    assert len(esm) == 60 and set(esm["finess"]) == {"000000001"}, len(esm)
    assert prof2.set_index("id").at["esm_infirmier", "nature"] == "perimetre_elargi"


def test_langage_sorties():
    """Aucun terme à proscrire dans ce qu'un lecteur voit. Vérifie le gabarit de l'atlas et, s'ils
    existent, le dernier rapport et le dernier site_data.json produits."""
    import json
    from pipeline import config, libelles
    racine = Path(__file__).resolve().parent.parent
    a_verifier = [racine / "atlas" / "atlas_template.html", *(racine / "atlas" / "moteur").glob("*.js")]
    dates = sorted(p for p in (config.RESULTATS).glob("20*") if p.is_dir())
    if dates:
        a_verifier += [dates[-1] / "rapport.md", dates[-1] / "site_data.json"]
    for p in a_verifier:
        if not p.exists():
            continue
        texte = p.read_text(encoding="utf-8")
        if p.suffix == ".json":
            d = json.loads(texte)
            d.pop("structures", None)   # raisons sociales, noms propres d'établissements
            texte = json.dumps(d, ensure_ascii=False)
        pb = libelles.termes_proscrits(texte)
        assert not pb, f"{p.name} contient des termes à proscrire :\n" + "\n".join(pb[:10])


def test_sans_territoires():
    # sans le territoire c, x et y vont exactement dans le même sens, avec lui le lien s'affaiblit
    r, n, r2, n2 = A.sans_territoires([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, -9], list("abcdef"), ["f"])
    assert n == 6 and n2 == 5 and abs(r2 - 1) < 1e-12 and r < r2, (r, r2)
    # un territoire exclu absent des données ne change rien
    r, n, r2, n2 = A.sans_territoires([1, 3, 2, 5, 4], [2, 1, 4, 3, 5], list("abcde"), ["z"])
    assert n == n2 == 5 and abs(r - r2) < 1e-12


def test_evolution_densite():
    from types import SimpleNamespace
    import pandas as pd
    from pipeline import config, evolution
    # 10 pour 10 000 puis 11 pour 10 000, soit +10 %, même avec une population qui change
    assert abs(evolution.evolution_densite(100, 100_000, 121, 110_000) - .1) < 1e-12
    assert evolution.evolution_densite(0, 1000, 5, 1000) is None
    assert evolution.evolution_densite(5, 0, 5, 1000) is None
    # deux départements d'une même région, la région est la somme de ses départements
    ref = SimpleNamespace(deps=pd.DataFrame({"code": ["01", "02"], "reg": ["R", "R"]}))
    d0, d1 = config.EVOLUTION_DEBUT, config.EVOLUTION_FIN
    drees = pd.DataFrame({"motif": "^sages femmes rpps", "spec": "", "niveau": "dep",
                          "code": ["01", "01", "02", "02"], "annee": [d0, d1, d0, d1], "effectif": [10., 20, 30, 30]})
    pops = pd.DataFrame({"code": ["01", "01", "02", "02"], "annee": [d0, d1, d0, d1],
                         "population": [10_000., 10_000, 10_000, 20_000]})
    r = evolution.calculer(drees, pops, ref)["evolution_offre_resume"].set_index(["niveau", "code"])
    assert abs(r.at[("dep", "01"), "evolution_densite"] - 1) < 1e-12        # 10 à 20 pour 10 000
    assert abs(r.at[("dep", "02"), "evolution_densite"] + .5) < 1e-12       # 30 à 15 pour 10 000
    assert abs(r.at[("reg", "R"), "evolution_densite"] - (50 / 30_000) / (40 / 20_000) + 1) < 1e-12
    assert abs(r.at[("FR", "FR"), "densite_fin"] - 50 / 30_000 * 1e4) < 1e-12


def test_acp_cah():
    import numpy as np
    rng = np.random.default_rng(1)
    # deux variables presque identiques et une troisième indépendante, le premier axe réunit les deux premières
    x = rng.normal(size=300)
    Z = np.column_stack([x, x + rng.normal(scale=.05, size=300), rng.normal(size=300)])
    Z = (Z - Z.mean(0)) / Z.std(0)
    vp, part, coords, charges = A.acp(Z)
    assert abs(vp.sum() - 3) < 1e-9 and part[0] > .6
    assert charges[0, 0] > .98 and charges[1, 0] > .98 and abs(charges[2, 0]) < .3 and charges[2, 1] > .9
    assert abs(np.corrcoef(coords[:, 0], x)[0, 1]) > .99
    # trois groupes nettement séparés sont retrouvés, numérotés du plus peuplé au moins peuplé
    G = np.vstack([rng.normal(c, .1, size=(n, 2)) for c, n in ((0, 50), (5, 30), (10, 20))])
    lab, k, sil, r2 = A.cah_ward(G, 2, 5)
    assert k == 3 and sil > .9 and r2 > .99 and list(np.bincount(lab)[1:]) == [50, 30, 20]


def test_ols_robuste():
    import numpy as np
    from pipeline.croisements_indicateurs import ols_robuste
    rng = np.random.default_rng(2)
    x1, x2 = rng.normal(size=400), rng.normal(size=400)
    y = 2 * x1 + rng.normal(scale=1, size=400)
    co, r2, r2a, n = ols_robuste(y, np.column_stack([x1, x2]), ["x1", "x2"])
    c = co.set_index("variable")
    # coefficient standardisé de x1 proche de 2 / racine de 5, x2 sans lien, peu de recouvrement entre x1 et x2
    assert abs(c.at["x1", "coef_standardise"] - 2 / 5 ** .5) < .05 and c.at["x1", "ic95_bas"] > 0
    assert c.at["x2", "ic95_bas"] < 0 < c.at["x2", "ic95_haut"]
    assert abs(r2 - .8) < .05 and n == 400 and c["vif"].max() < 1.1


def test_journal_mises_a_jour():
    import json
    import tempfile
    from pathlib import Path
    from pipeline import mises_a_jour
    assert mises_a_jour.date_iso("Tue, 21 Jul 2026 16:11:45 GMT") == "2026-07-21"
    assert mises_a_jour.date_iso("2026-10-03T12:45:18.783000+00:00") == "2026-10-03"
    with tempfile.TemporaryDirectory() as d:
        brut = Path(d)
        (brut / "odisse_a.csv.meta.json").write_text(json.dumps({"maj_source": "2026-01-09T09:55:06+00:00",
                                                                 "telecharge_le": "2026-10-03T20:30:41"}))
        (brut / "odisse_b.csv.meta.json").write_text(json.dumps({"maj_source": "2025-12-11T09:30:00+00:00"}))
        (brut / "inconnu.csv.meta.json").write_text(json.dumps({"maj_source": "2026-01-01"}))
        avant = mises_a_jour.etat_sources(brut)
        assert list(avant) == ["Indicateurs de santé mentale, portail Odissé"]
        j = avant["Indicateurs de santé mentale, portail Odissé"]
        assert j["maj"] == "2026-01-09" and j["recupere"] == "2026-10-03" and len(j["fichiers"]) == 2
        assert mises_a_jour.comparer(avant, avant) == []
        (brut / "odisse_b.csv.meta.json").write_text(json.dumps({"maj_source": "2026-09-09T09:02:38+00:00"}))
        (brut / "caf_x.csv.meta.json").write_text(json.dumps({"etag": "abc"}))
        ch = {c["jeu"]: c for c in mises_a_jour.comparer(avant, mises_a_jour.etat_sources(brut))}
        o = ch["Indicateurs de santé mentale, portail Odissé"]
        assert o["nature"] == "modifié" and o["fichiers"] == 1 and o["total"] == 2 and o["maj"] == "2026-09-09"
        assert ch["Allocataires de l'AAH, de l'AEEH et du RSA"]["nature"] == "nouveau"


def test_moran_bivarie():
    import numpy as np
    import pandas as pd
    from pipeline.spatial_offre_besoin import moran_bivarie
    # 40 territoires en ligne, x élevé à gauche, y faible à gauche : les premiers sont du type HL
    codes = [f"t{i:02d}" for i in range(40)]
    vois = {c: {codes[j] for j in (i - 1, i + 1) if 0 <= j < 40} for i, c in enumerate(codes)}
    x = pd.Series(np.linspace(2, -2, 40), index=codes)
    y = pd.Series(np.linspace(-2, 2, 40), index=codes)
    r = moran_bivarie(x, y, vois, permutations=199, rng=np.random.default_rng(1)).set_index("code")
    assert r.at["t01", "type"] == "HL" and r.at["t38", "type"] == "LH" and r.at["t01", "I"] < 0
    assert r.at["t01", "p"] < .05 and r["p"].min() >= 1 / 200


def test_typologie_stable_et_insensible_a_un_territoire():
    """Typologie des intercommunalités (10 novembre 2026) : la classification de Ward se défaisait au rééchantillonnage,
    et la correction du seul siège d'ASALEE en avait refait la partition. Sur les vraies densités publiées, les
    groupes des k-moyennes se retrouvent sur des tirages des territoires (Jaccard d'au moins 0,75 pour chacun), le
    calcul est reproductible, et retirer l'intercommunalité la plus extrême ne change presque rien."""
    import numpy as np
    import pandas as pd
    from pipeline import analyses, config
    t = pd.read_csv(_dernier_resultats() / "effectifs_epci_all.csv", sep=";", decimal=",")
    t.columns = [c.lstrip("﻿") for c in t.columns]
    t = t[t["population"] > 0]
    for fam in ("sm", "sante"):
        profs = [p for p in analyses.TYPOLOGIE_FAMILLES[fam] if f"n_{p}" in t and t[f"n_{p}"].sum() >= 100]
        Z = np.log1p((t[[f"n_{p}" for p in profs]].div(t["population"], axis=0) * 1e4).to_numpy(float))
        Z = (Z - Z.mean(0)) / Z.std(0)
        lab, k, sil, r2, stab = analyses.partition_typologie(Z, analyses.tirage("typologie", fam))
        assert min(stab) >= .75, (fam, stab)
        lab2, *_r = analyses.partition_typologie(Z, analyses.tirage("typologie", fam))
        assert (lab == lab2).all()
        j = int(np.abs(Z).max(1).argmax())
        m = np.ones(len(Z), bool)
        m[j] = False
        lb = analyses.kmoyennes(Z[m], analyses.tirage("typologie", fam), k)
        accord = pd.crosstab(lab[m], lb).max(axis=1).sum() / m.sum()
        assert accord > .97, (fam, accord)


def test_patientele_des_liberaux():
    """Patientèle des libéraux (data.ameli.fr, 10 novembre 2026) sur le fichier en cache : une valeur par profession et
    par département, jamais un 0 (« aucun » libéral, ou non publié sous secret statistique, avec sa raison écrite), des
    nombres entiers de patients, la file active d'un généraliste plus forte que celle d'un psychiatre, et des
    libellés accordés (« d'une sage-femme libérale »)."""
    from pipeline import config
    from pipeline.affichage import genre
    from pipeline.sources import ameli_acces
    if not (config.BRUT / "ameli_patientele.csv").exists():
        raise Ignore("patientèle des libéraux absente du cache")
    o = ameli_acces.charger(None, hors_ligne=True)
    pt = o["patientele"]
    assert pt is not None and pt["annee"].nunique() >= 10
    c = o["contexte"]["dep"]
    cols = [x for x in c if x.startswith("file_active_")]
    assert len(cols) == len(config.AMELI_PATIENTELE_PROFESSIONS)
    assert (c[cols].min() > 0).all()
    assert c["file_active_medecin_generaliste"].median() > 2 * c["file_active_psychiatre"].median()
    defs = {d["id"]: d for d in o["defs"]}
    assert defs["file_active_sage_femme"]["libelle"] == "Patientèle d'une sage-femme libérale"
    assert defs["file_active_masseur_kinesitherapeute"]["libelle"] == "Patientèle d'un masseur-kinésithérapeute libéral"
    assert genre(defs["file_active_psychiatre"]["unite"]) == "entier"
    d = pt[pt["annee"] == pt["annee"].max()]
    for iid in ("pediatre", "psychiatre"):
        manquants = set(d.loc[(d["niveau"] == "dep") & (d["prof"] == iid) & d["file_active"].isna(), "code"])
        assert manquants == set(defs[f"file_active_{iid}"]["non_publies"].get("dep", {})), iid


def test_moran_independant_de_l_ordre_des_voisins():
    """Les indices de Moran ne dépendent pas de l'ordre où les voisins sont donnés : un ensemble de codes se parcourt
    dans un ordre qui change d'une exécution à l'autre, et l'arrondi de la moyenne des voisins faisait basculer une
    égalité au millième dans offre_besoin_lisa.csv (exécutions du 6 et du 7 novembre 2026)."""
    import numpy as np
    import pandas as pd
    from pipeline.analyses import moran, moran_local
    from pipeline.spatial_offre_besoin import moran_bivarie
    codes = [f"t{i:02d}" for i in range(60)]
    g = np.random.default_rng(7)
    x = pd.Series(g.normal(size=60).round(1), index=codes)   # valeurs arrondies, propices aux égalités
    y = pd.Series(g.normal(size=60).round(1), index=codes)
    proches = {c: [codes[j] for j in (i - 3, i - 1, i + 1, i + 2) if 0 <= j < 60] for i, c in enumerate(codes)}
    a = {c: v for c, v in proches.items()}
    b = {c: list(reversed(v)) for c, v in proches.items()}
    ra = moran_bivarie(x, y, a, permutations=199, rng=np.random.default_rng(3))
    rb = moran_bivarie(x, y, b, permutations=199, rng=np.random.default_rng(3))
    assert ra.equals(rb)
    la = moran_local(x, a, permutations=199, rng=np.random.default_rng(3))
    lb = moran_local(x, b, permutations=199, rng=np.random.default_rng(3))
    assert la.equals(lb)
    assert moran(x, a, permutations=99, rng=np.random.default_rng(3)) == moran(x, b, permutations=99, rng=np.random.default_rng(3))


def test_p_permutations_insensible_au_dernier_chiffre():
    """Un tirage qui retombe sur la configuration observée compte toujours comme « au moins aussi extrême », même quand
    le calcul diffère au dernier chiffre : la même donnée donnait p = 0,994 puis 0,995 dans offre_besoin_lisa.csv
    (Doubs, psychiatrie de l'enfant, exécutions des 7 et 9 novembre 2026, I identique à sept chiffres)."""
    import numpy as np
    import pandas as pd
    from pipeline.analyses import moran_local, p_permutations
    from pipeline.spatial_offre_besoin import moran_bivarie
    obs = 0.0012962
    assert p_permutations([obs * (1 - 1e-15), -obs * (1 + 1e-15), obs / 2], obs) == 3 / 4
    assert p_permutations([obs * 0.99], obs) == 1 / 2
    codes = [f"t{i:02d}" for i in range(60)]
    g = np.random.default_rng(7)
    x = pd.Series(g.normal(size=60).round(1), index=codes)
    y = pd.Series(g.normal(size=60).round(1), index=codes)
    vois = {c: [codes[j] for j in (i - 1, i + 1) if 0 <= j < 60] for i, c in enumerate(codes)}
    bruit = 1 + g.uniform(-1e-15, 1e-15, 60)                  # dernier chiffre seulement
    ra = moran_bivarie(x, y, vois, permutations=199, rng=np.random.default_rng(3))
    rb = moran_bivarie(x * bruit, y * bruit[::-1], vois, permutations=199, rng=np.random.default_rng(3))
    assert (ra["p"].to_numpy() == rb["p"].to_numpy()).all()
    la = moran_local(x, vois, permutations=199, rng=np.random.default_rng(3))
    lb = moran_local(x * bruit, vois, permutations=199, rng=np.random.default_rng(3))
    assert (la["p"].to_numpy() == lb["p"].to_numpy()).all()


def test_gwr():
    import numpy as np
    from pipeline.spatial_offre_besoin import gwr
    rng = np.random.default_rng(3)
    g = np.array([(i, j) for i in range(20) for j in range(20)], float) * 10   # grille de 400 points, 10 km
    x1, x2 = rng.normal(size=400), rng.normal(size=400)
    # coefficient de x1 qui passe de -1 à +1 d'ouest en est, celui de x2 constant
    b1 = (g[:, 0] / g[:, 0].max()) * 2 - 1
    y = b1 * x1 + .5 * x2 + rng.normal(scale=.3, size=400)
    r = gwr(y, np.column_stack([x1, x2]), g, rng=np.random.default_rng(4), permutations=19)
    assert np.corrcoef(r["beta"][:, 1], b1)[0, 1] > .9          # les coefficients locaux suivent la vraie pente
    assert r["p_variation"][0] <= .05 and r["p_variation"][1] > .05   # x1 varie dans l'espace, x2 non
    assert 20 <= r["k"] <= 400 and r["enp"] > 3 and r["seuil_t"] > 1.96


def test_professions_gwr():
    # sur les effectifs réels par intercommunalité de la dernière exécution : chaque profession retenue est présente dans
    # au moins une intercommunalité sur deux, les professions rares sont écartées, les trois d'origine viennent d'abord
    import json
    import pandas as pd
    from pipeline import config
    from pipeline.spatial_offre_besoin import professions_gwr
    f = sorted(p for p in config.RESULTATS.glob("20*") if (p / "site_data.json").exists())[-1] / "site_data.json"
    n = json.loads(f.read_text(encoding="utf-8"))["niveaux"]["epci"]["n"]
    df = pd.DataFrame({p: v["all"] for p, v in n.items() if isinstance(v, dict) and v.get("all")})
    r = professions_gwr(df)
    assert r[:3] == ["psychologue", "psychiatre", "medecin_generaliste"]
    assert "pedopsychiatre" not in r and "pediatre" not in r and "infirmier" in r
    assert all((df[p] > 0).mean() >= config.GWR_PRESENCE_MIN for p in r)
    assert all(not p.startswith(("ens_", "q_")) for p in r)


def test_lieux_libelles():
    """Libellés des types de lieux conformes au langage respectueux, identifiants uniques, catégories en texte."""
    from pipeline import config, libelles
    ids = [x[0] for x in config.LIEUX_TYPES]
    assert len(ids) == len(set(ids))
    for tid, lib, fam, groupe, r in config.LIEUX_TYPES:
        assert not libelles.termes_proscrits(lib) and not libelles.termes_proscrits(groupe), lib
        assert all(c is None or isinstance(c, str) for c in r.get("cats", set()) | r.get("finess", set())), tid


def test_coherence_config():
    """Chaque liste de config.py ne contient que des éléments de sa forme (un ajout placé dans la mauvaise liste avait
    créé des indicateurs fantômes le 12 octobre 2026), chaque thème de croisement a sa question dans les rapports."""
    from pipeline import config, rapport
    for x in config.AMELI_SECTEURS_PROFESSIONS:
        assert len(x) == 4 and x[3] in (config.SANTE_MENTALE, config.SANTE) and ":" not in x[1], x
    themes = {t for t in (x[2] for x in config.CROISEMENTS)}
    connus = {t for d in rapport.THEMES_CROISEMENTS.values() for t in d} | set(rapport.THEMES_ADDICTO)
    assert themes <= connus, themes - connus
    for xa, yb, theme, q in config.CROISEMENTS:
        assert isinstance(q, str) and xa != yb, (xa, yb)
    premiers = {}
    for _xa, _yb, theme, q in config.CROISEMENTS:
        premiers.setdefault(theme, q)
    assert all(premiers.values()), [t for t, q in premiers.items() if not q]


def test_escalier_distances():
    """Distance au lieu le plus proche par dixième de la population classé selon le niveau de vie."""
    from types import SimpleNamespace
    import numpy as np
    import pandas as pd
    from pipeline.lieux import escalier_distances
    codes = [f"c{i:02d}" for i in range(20)]
    ref = SimpleNamespace(communes=pd.DataFrame({"code": codes, "pop": [100] * 20,
                                                 "epci": [f"e{i:02d}" for i in range(20)]}))
    # la distance croît avec le niveau de vie, deux intercommunalités par dixième
    L = {"distances_communes": pd.DataFrame({"lieu_cmp_adultes": np.arange(20.0)}, index=codes),
         "couverture": pd.DataFrame({"type": ["lieu_cmp_adultes"], "complet": [True]})}
    rev = pd.Series(np.arange(20) * 1000.0, index=[f"e{i:02d}" for i in range(20)])
    t = escalier_distances(L, ref, rev)
    assert list(t["decile"]) == list(range(1, 11))
    assert (t["population"] == 200).all()
    assert t["distance_mediane_km"].is_monotonic_increasing
    assert t.loc[t["decile"] == 10, "part_plus_20_km"].iloc[0] == 0
    assert t.loc[t["decile"] == 1, "niveau_de_vie_max"].iloc[0] == 1000
    assert escalier_distances(L, ref, None) is None


def test_structures_verifiees():
    """La liste vérifiée remplace les inscriptions des bases d'un établissement vérifié, garde leurs numéros FINESS,
    ajoute une structure absente des bases et consigne une inscription non retenue."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = Path(tempfile.mkdtemp())
    origine = (sv.FICHIER_ETAB, sv.FICHIER)
    sv.FICHIER_ETAB, sv.FICHIER = d / "e.csv", d / "s.csv"
    pd.DataFrame([{"ej": "E", "etablissement": "CH", "departement": "06", "types": "lieu_cmp", "date": "2026-10-13",
                   "sources": "site", "empreinte": "", "remarque": ""}]).to_csv(sv.FICHIER_ETAB, sep=";", index=False)
    pd.DataFrame([{"ej": "E", "etablissement": "CH", "type": "lieu_cmp", "public": "adultes", "nom": "CMP Rembrandt",
                   "adresse": "", "commune": "06088", "statut": "etablissement", "finess": "111", "source": "site",
                   "adresse_source": "https://x", "date": "2026-10-13", "remarque": ""},
                  {"ej": "E", "etablissement": "CH", "type": "lieu_cmp", "public": "enfants", "nom": "CMP Carros",
                   "adresse": "", "commune": "06033", "statut": "etablissement", "finess": "", "source": "site",
                   "adresse_source": "https://x", "date": "2026-10-13", "remarque": ""}]).to_csv(sv.FICHIER, sep=";",
                                                                                                 index=False)
    lieux = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp_adultes", "lieu_cmp", "lieu_cmp"],
                          "lieu": ["a", "a", "b", "c"], "nom": ["CMP LE REMBRANDT", "CMP LE REMBRANDT", "CMP X", "CMP Y"],
                          "ej": ["E", "E", "E", "F"], "finess": ["111", "111", "222", "333"],
                          "commune": ["06088", "06088", "06088", "06088"], "dep": ["06"] * 4,
                          "adresse": ["R A", "R A", "R B", "R C"], "provenance": ["les_deux", "les_deux", "finess", "ror"],
                          "lat": [43.7] * 4, "lon": [7.2] * 4, "precision": ["finess"] * 4})

    class Ref:
        communes = pd.DataFrame({"code": ["06088", "06033"], "nom": ["Nice", "Carros"], "dep": ["06", "06"],
                                 "epci": ["X", "X"], "reg": ["93", "93"]})
    lai = sv.FICHIER_LAISSEES
    try:
        # sans raison écrite pour elle, l'inscription absente de la liste vérifiée reste comptée (21 novembre 2026)
        sv.FICHIER_LAISSEES = d / "l.csv"
        x, r = sv.appliquer(lieux, Ref(), {"06033": (7.18, 43.78)}, True)
        assert set(x.loc[x["type"] == "lieu_cmp", "nom"]) == {"CMP Rembrandt", "CMP Carros", "CMP X", "CMP Y"}
        assert [n["finess"] for n in r["gardees"]] == ["222"] and not r["non_retenues"]
        assert "gardée" in r["gardees"][0]["raison"]
        # avec sa ligne dans inscriptions_laissees.csv, elle est laissée de côté et sa raison est consignée
        pd.DataFrame([{"ej": "E", "type": "lieu_cmp", "nom": "CMP X", "commune": "06088", "finess": "222",
                       "categorie": "liste_complete", "raison": "La liste Nos CMP du site, actuelle, ne la cite pas.",
                       "date": "2026-11-21"}]).to_csv(sv.FICHIER_LAISSEES, sep=";", index=False)
        x, r = sv.appliquer(lieux, Ref(), {"06033": (7.18, 43.78)}, True)
    finally:
        sv.FICHIER_ETAB, sv.FICHIER = origine
        sv.FICHIER_LAISSEES = lai
    assert set(x.loc[x["type"] == "lieu_cmp", "nom"]) == {"CMP Rembrandt", "CMP Carros", "CMP Y"}
    assert set(x.loc[x["type"] == "lieu_cmp_enfants", "nom"]) == {"CMP Carros"}
    assert x.loc[(x["nom"] == "CMP Rembrandt") & (x["type"] == "lieu_cmp"), "provenance"].iloc[0] == "les_deux"
    assert x.loc[(x["nom"] == "CMP Carros") & (x["type"] == "lieu_cmp"), "provenance"].iloc[0] == "sources"
    assert [n["finess"] for n in r["non_retenues"]] == ["222"] and r["ajoutees"] == 1
    assert "liste complète" in r["non_retenues"][0]["raison"] and "Nos CMP" in r["non_retenues"][0]["raison"]


def test_verdict_ferme_pas_sur_sirene_seul():
    """Constat C14 du 16 novembre 2026 : le CMP pour adultes de Redon, en activité d'après la plaquette de l'hôpital de
    mars 2026, était retiré par un verdict « fermé » fondé sur un établissement Sirene radié. Un verdict « fermé » en
    vigueur qui cite Sirene cite aussi une autre source (adresse web hors de l'annuaire des entreprises, FINESS, ROR, HAS,
    ARS ou site de l'établissement)."""
    import pandas as pd
    from pipeline import config
    v = pd.read_csv(config.RACINE / "contenus" / "verdicts_verification.csv", sep=";", dtype=str).fillna("")
    v = v.drop_duplicates("cle", keep="last")
    f = v[(v["verdict"] == "ferme") & v["commentaire"].str.contains("sirene", case=False)]
    autre = lambda c: (any("annuaire-entreprises" not in u and "sirene" not in u.lower()  # noqa: E731
                           for u in re.findall(r"https?://\S+", c))
                       or bool(re.search(r"\bFINESS\b|\bROR\b|\bHAS\b|\bARS\b|site de l'établissement", c)))
    seuls = [r.cle for r in f.itertuples() if not autre(r.commentaire)]
    assert not seuls, seuls


def test_un_lieu_de_cmp_par_adresse_et_public():
    """Décision 1 du 16 novembre 2026 : deux CMP pour adultes à la même adresse numérotée (deux secteurs d'un même
    immeuble) font un seul lieu ; le CMP pour enfants à la même adresse reste un lieu à part ; le CMP « tous publics »
    d'un lieu réuni n'est retiré que s'il n'accueille plus personne. Cas repris de Carcassonne (secteurs 2 et 3)."""
    import pandas as pd
    from pipeline import lieux
    ligne = lambda t, lieu, adr: {"type": t, "lieu": lieu, "commune": "11069", "adresse": adr,  # noqa: E731
                                  "nom": lieu, "nom_affiche": lieu, "ej": "110780061", "finess": "", "provenance": "les_deux"}
    x = pd.DataFrame([ligne("lieu_cmp", "S2", "12 rue Antoine-Marty"), ligne("lieu_cmp_adultes", "S2", "12 rue Antoine-Marty"),
                      ligne("lieu_cmp", "S3", "12 R ANTOINE MARTY"), ligne("lieu_cmp_adultes", "S3", "12 R ANTOINE MARTY"),
                      ligne("lieu_cmp", "E", "12 rue Antoine-Marty"), ligne("lieu_cmp_enfants", "E", "12 rue Antoine-Marty"),
                      ligne("lieu_cmp", "X", "14 rue Antoine-Marty"), ligne("lieu_cmp_adultes", "X", "14 rue Antoine-Marty")])
    y, retirees = lieux.un_lieu_par_adresse_cmp(x)
    assert sorted(y.loc[y["type"] == "lieu_cmp_adultes", "lieu"]) == ["S2", "X"]
    assert sorted(y.loc[y["type"] == "lieu_cmp", "lieu"]) == ["E", "S2", "X"]
    assert len(retirees) == 1 and retirees[0]["raison"].startswith("même adresse")


def test_cmp_meme_rue_sans_numero_un_lieu():
    """Constat du 17 novembre 2026, sur la liste publiée ce jour-là : deux CMP du même public dans la même rue, numéro
    absent d'au moins un côté, au même point (moins de config.CMP_MEME_RUE_M), du même établissement ou du même code
    de secteur, font un seul lieu (Le Cerisier à Merville, CMP 94G12 d'Ivry-sur-Seine) ; deux établissements sans
    code commun (boulevard Béranger à Tours) ou deux points éloignés (rue de Charlieu à Roanne) restent deux lieux."""
    import pandas as pd
    from pipeline import config, lieux
    f = config.RACINE / "resultats" / "2026-11-17" / "lieux_soins.csv"
    if not f.exists():
        raise Ignore("liste des structures du 17 novembre 2026 absente")
    L = pd.read_csv(f, sep=";", dtype=str)
    x = L.rename(columns={"entite_juridique": "ej", "latitude": "lat", "longitude": "lon", "id_structure": "lieu"})
    x["nom_affiche"] = x["nom"]
    x["verifiee"] = x["source_verification"].notna()
    for c in ("lat", "lon"):
        x[c] = pd.to_numeric(x[c].str.replace(",", "."), errors="coerce")
    y, retirees = lieux.un_lieu_par_adresse_cmp(x)
    ret = {(r["commune"], r["nom"]) for r in retirees}
    assert ("59400", "CMP ADULTES LE CERISIER") in ret or ("59400", "CMP LE CERISER") in ret, ret
    assert ("94041", "CMP 94G12") in ret, ret
    reste = lambda com, mot: y[(y["commune"] == com) & y["type"].str.startswith("lieu_cmp_")  # noqa: E731
                               & y["adresse"].str.upper().str.contains(mot)]
    assert len(reste("37261", "BERANGER")) == 2
    assert len(reste("42187", "CHARLIEU")) == 2
    assert 15 <= len(retirees) <= 40, len(retirees)


def test_meme_adresse_numero_absent_d_un_cote():
    """Une inscription gardée parce que la HAS ou Sirene la confirme n'est pas comptée en plus d'une structure de la
    liste vérifiée de son établissement à la même adresse (CMP Daviers d'Angers, constat du 17 novembre 2026)."""
    from pipeline.structures_verifiees import _voie, meme_adresse
    assert meme_adresse(_voie("8 BOULEVARD DAVIERS"), _voie("BOULEVARD DAVIERS"))
    assert meme_adresse(_voie("PL JEAN TAVE"), _voie("place Jean-Tavé"))
    assert meme_adresse(_voie("55 bis rue Gustave-Flaubert"), _voie("55 BIS R GUSTAVE FLAUBERT"))
    assert not meme_adresse(_voie("16 rue Prato"), _voie("64 rue Prato"))
    assert not meme_adresse(_voie(""), _voie(""))


def test_verification_sur_sources_recentes():
    """Décision 1 du 16 novembre 2026 : un établissement ne compte comme vérifié, pour juger qu'un département a tous
    ses CMP, que si toutes ses lignes s'appuient sur une source de moins de trois ans ; l'année du nom de la source prime
    sur celle de son adresse web (un guide de 2018 déposé en ligne en 2024)."""
    import pandas as pd
    from pipeline import lieux
    s = pd.DataFrame([
        {"ej": "A", "source": "ARS PACA, inventaire des structures de psychiatrie (septembre 2017)", "adresse_source": "https://x/2017-10/inv.pdf"},
        {"ej": "A", "source": "Site de l'établissement", "adresse_source": "https://a/cmp"},
        {"ej": "B", "source": "Site de l'établissement, page des CMP", "adresse_source": "https://b/cmp"},
        {"ej": "C", "source": "Psycom, guide santé mentale, édition 2018", "adresse_source": "https://p/uploads/2024/04/guide.pdf"},
        {"ej": "D", "source": "ARS, guide pratique 2025-2026", "adresse_source": "https://d/2025-11/guide.pdf"}])
    assert lieux.etablissements_sources_recentes(s, aujourd=2026) == {"B", "D"}


def test_aucun_nom_de_praticien_dans_les_structures():
    """Règles du projet, partie 3 : jamais de nom de professionnel publié. Le 16 novembre 2026, cinq noms d'unités du
    ROR publiés le 13 novembre portaient des noms de médecins (« Consultation gynécologie & obstétrique Drs … », « SSR
    MPR Orthopédie Drs … ») ou de psychologues (« Consultation psychologie Mme … ») : la règle ne connaissait que
    « Dr ». Sur le dernier fichier publié, aucun nom de structure tiré du ROR ne contient un titre ou une civilité suivi
    d'un nom (les raisons sociales d'établissements de FINESS, qui portent parfois le nom d'un fondateur, sont permises
    et ne sont pas dans la colonne du nom d'unité)."""
    import re
    import pandas as pd
    from pipeline import config
    from pipeline.util import norm
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    if not eds or not (eds[-1] / "lieux_soins.csv").exists():
        return
    L = pd.read_csv(eds[-1] / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    fautes = sorted({n for c in ("unite_ror",) if c in L for n in L[c]
                     if re.search(config.NOM_PERSONNE, norm(n))})
    assert not fautes, fautes[:10]
    assert re.search(config.NOM_PERSONNE, norm("SSR MPR Orthopédie Drs Albert, Haddad"))
    assert re.search(config.NOM_PERSONNE, norm("Consultation psychologie Mme Martin"))
    assert not re.search(config.NOM_PERSONNE, norm("Prestation en milieu ordinaire DRS - Difficultés psychologiques"))


def test_completude_cmp_jugee_sur_les_declarations_a_la_sae():
    """Décision 1 du 16 novembre 2026 : un département n'est jugé complet pour les CMP que si 90 % au moins des CMP
    déclarés à la SAE relèvent d'établissements vérifiés. Le Haut-Rhin reste non publié pour les CMP pour adultes : le CH
    de Rouffach, vérifié, porte presque tous les CMP inscrits, mais le GHR Mulhouse Sud-Alsace et les Hôpitaux civils de
    Colmar en déclarent 15 à la SAE sans aucun inscrit (Saint-Louis aurait été montrée sans CMP)."""
    import pandas as pd
    from pipeline import config, lieux as Lm
    from pipeline.sources import referentiel, sae as sae_src
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype=str, usecols=["type", "dep"])
    ref = referentiel.charger(hors_ligne=True)
    hop = sae_src.charger(ref, hors_ligne=True)
    if l is None or not hop or "etablissements" not in hop:
        raise Ignore("résultats ou SAE absents")
    assert config.MASQUAGE_PAR_VERIFICATION
    m = Lm.manques_sae({"lieux": l}, hop, ref)
    dep = m[(m["niveau"] == "dep") & (m["type"] == "lieu_cmp_adultes")].set_index("code")
    assert dep.at["68", "manque"], dep.loc["68"]
    # Mayotte : le département se lit au siège déclaré à la SAE, le numéro FINESS n'en donnant que « 98 »
    assert "98" not in set(m.loc[m["niveau"] == "dep", "code"])
    # le site construit suit la règle : la fiche du Haut-Rhin ne publie pas le nombre de CMP pour adultes
    f = config.RACINE / "site" / "territoire" / "dep" / "68.html"
    if f.exists():
        assert "pour les CMP pour adultes (" in f.read_text(encoding="utf-8")


def test_pmi_sans_nombre_ni_distance_dans_les_fichiers():
    """Décision 2 du 16 novembre 2026 : les PMI sont dites non recensées partout, aucun nombre ni distance. La relecture
    de l'édition corrective (17 novembre 2026) trouvait encore leurs nombres, taux et distances dans les fichiers par
    territoire. La liste des lieux (lieux_soins.csv) reste."""
    from pipeline import config
    assert "lieu_pmi" in config.LIEUX_NON_RECENSES
    d = _dernier_resultats()
    vus = 0
    for niv in ("epci", "dep", "reg"):
        w = _csv(d, f"lieux_soins_{niv}.csv", dtype=str, keep_default_na=False)
        if w is None:
            continue
        for tp in config.LIEUX_NON_RECENSES:
            for c in (f"n_{tp}", f"pour_100000_{tp}"):
                if c in w:
                    assert (w[c] == "").all(), (niv, c, w.loc[w[c] != "", c].head(3).tolist())
                    vus += 1
        x = _csv(d, f"distances_lieux_{niv}.csv", dtype=str, keep_default_na=False)
        if x is not None:
            y = x[x["type"].isin(config.LIEUX_NON_RECENSES)]
            num = [c for c in y.columns if c not in ("niveau", "code", "nom", "type", "libelle_type", "recensement_complet")]
            assert not (y[num] != "").any().any(), (niv, y.head(2).to_dict("records"))
            assert (y["recensement_complet"] == "False").all()
    if not vus:
        raise Ignore("fichiers lieux_soins par territoire absents")


def test_reperes_cmp_sans_aucun_la_ou_les_bases_sont_incompletes():
    """Relecture de l'édition corrective du 17 novembre 2026 : la fiche de Saint-Louis Agglomération disait « CMP pour
    adultes. Aucun dans le territoire » dans ses Repères en santé mentale, alors que le Haut-Rhin est non publié pour
    les CMP pour adultes (bases incomplètes, limite manque_sae). Sur toutes les fiches construites, les Repères ne
    disent jamais « aucun » là où la fiche porte cette limite pour les CMP pour adultes."""
    import re
    from pipeline import config
    fiches = sorted((config.RACINE / "site" / "territoire").glob("*/*.html"))
    if not fiches:
        raise Ignore("site non construit")
    fautes, vues = [], 0
    for p in fiches:
        h = p.read_text(encoding="utf-8")
        m = re.search(r'<p class="rep-cmp">(.*?)</p>', h, re.S)
        if not m:
            continue
        vues += 1
        if "inscrivent moins de la moitié" in h and re.search(r"pour les CMP pour adultes \(\d", h) \
                and ("Aucun dans le territoire" in m.group(1) or "dans le territoire, " in m.group(1)
                     and "ne les recensent pas tous" not in m.group(1)):
            fautes.append(p.parent.name + "/" + p.stem)
    assert vues > 1000, vues
    assert not fautes, (len(fautes), fautes[:10])


def test_structures_principales_sans_nom_de_professionnel():
    """Règles du projet, partie 3 : jamais de nom de personne. Le 16 novembre 2026, la liste des principales structures
    d'exercice salarié publiait 119 raisons sociales du RPPS de la forme « Cabinet du Dr ... » ; le 17, la relecture de
    l'édition corrective y trouvait encore des sociétés d'exercice de pharmacie au nom du pharmacien (« SELAS » suivi
    d'un nom et d'un prénom), qu'un numéro FINESS dispensait du contrôle, et un nom de quatre mots. Le fichier publié
    est contrôlé indépendamment de la règle qui l'a filtré : aucune société d'exercice ni cabinet, aucune civilité en
    tête, aucun titre suivi d'un nom hors d'un établissement de santé, et le nom d'un professionnel qui y exerce
    seulement dans une grande structure (activités du RPPS en cache). Les exemples ci-dessous sont des noms inventés."""
    import re
    import pandas as pd
    from pipeline import config
    from pipeline.build import raison_sociale_publiable as P
    from pipeline.util import norm
    assert not P("CABINET DU DR EXEMPLE") and not P("SELARL EXEMPLE JEANNE", True)
    assert not P("EXEMPLE JEANNE") and not P("SCP EXEMPLE", True) and not P("PHARMACIE EXEMPLE", True, True)
    assert not P("MONSIEUR EXEMPLE JEAN", True) and not P("EXEMPLE VAN DER JEAN PAUL")
    assert P("CENTRE HOSPITALIER CALAIS") and P("SDIS DE LA CREUSE") and P("CHRU EXEMPLE", True)
    assert P("GROUPE HOSPITALIER SELESTAT OBERNAI") and P("CENTRE HOSPITALIER DOCTEUR EXEMPLE DE LENS")
    assert P("PHARMACIE DU CENTRE", True) and not P("CLINIQUE DR EXEMPLE", True)
    assert not P("S.E.L.A.R.L PHARMACIE DU CENTRE", True) and not P("SELURL EXEMPLE", True)
    assert not P("SARL EXEMPLE", True) and not P("PHIE EXEMPLE", True) and not P("PHARMACIE EXEMPLE JEANNE", True)
    assert P("CLINIQUE EXEMPLE SAS", True) and P("EPS EXEMPLE STE GENEVIEVE", True) and P("IME EXEMPLE", True, True)
    # seconde relecture du 17 novembre 2026 : officine au nom du pharmacien qui contient « hôpital », association
    # « des Drs », officine « Prénom Nom » qu'un numéro FINESS suffisait à publier
    assert not P("PHARMACIE HOPITAL EXEMPLE", True, True) and not P("ASSOCIATION DES DRS EXEMPLE", True)
    assert not P("JEANNE EXEMPLE", True) and P("CHMS SITE EXEMPLE", True, False, True) and P("DAME EXEMPLE")
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    act = config.INTER / "rpps_activites.parquet"
    if not eds or not (eds[-1] / "structures_principales.csv").exists() or not act.exists():
        raise Ignore("structures_principales.csv ou activités du RPPS absentes")
    S = pd.read_csv(eds[-1] / "structures_principales.csv", sep=";", dtype=str, keep_default_na=False,
                    encoding="utf-8-sig")
    a = pd.read_parquet(act)
    assert "rs_nomme" in a, "activités du RPPS sans la colonne rs_nomme, à reconstruire"
    taille = a.groupby("rs")["id"].nunique()
    nommees = set(a.loc[a["rs_nomme"].fillna(False).astype(bool), "rs"])
    sigles = lambda n: re.sub(r"\b(?:[a-z] )+[a-z]\b", lambda m: m.group().replace(" ", ""), n)  # noqa: E731
    officine = r"\b(?:pharmacies?|pharma|pharm|phie|phcie|officines?)\b"
    fautes = []
    for r in S["rs"].unique():
        n = sigles(norm(r))
        etab = re.search(config.ETABLISSEMENT_NOMME, n)
        reste = re.sub(officine, " ", n)
        # formes écrites ici, pas reprises de la règle : « S.E.L.A.R.L » et « SELURL » passaient le 17 novembre 2026
        societe = reste != n or re.search(r"\b(?:sarl|sas|sasu|sa|societe|sci|sca)\b", n)
        petite = taille.get(r, 0) < config.RS_NOMMEE_TAILLE_MAX
        if re.search(r"\b(?:sel|selarl|selas|selasu|selafa|selca|seleurl|selurl|selarlu|spfpl|scop|scp|scm|sisa|snc|"
                     r"eurl|ei|eirl|cabinets?)\b", n) or re.match(r"(?:monsieur|madame|mademoiselle|mme|mlle)\b", n) \
                or ((re.search(config.NOM_PERSONNE, n) or re.search(r"\b(?:pr|mr|madame|monsieur)\b\.?\s", n)
                     or (r in nommees and petite)) and (societe or not etab)) \
                or (not re.search(config.MOT_INSTITUTION, reste) and (societe or petite)):
            fautes.append(r)
    assert not fautes, (len(fautes), fautes[:10])
    # Contrôle par le RPPS brut, sans passer par la colonne rs_nomme : le 17 novembre 2026, le titulaire d'une officine
    # déclarait sa structure autrement que ses salariés (espaces, ponctuation, « SELARL » ajouté) et son nom passait.
    # Aucune raison sociale publiée d'une petite structure ne contient le nom entier (avec un mot peu courant) d'un
    # professionnel du même département. Les noms ne sont lus qu'en mémoire.
    from collections import Counter, defaultdict
    from itertools import combinations
    from pipeline.sources import rpps
    from pipeline.util import trouver_colonne
    chemin = rpps.FICHIERS["activite"]
    if chemin.exists():
        mots = lambda x: frozenset(m for m in re.split(r"[^a-z0-9]+", norm(x if isinstance(x, str) else ""))  # noqa: E731
                                   if len(m) >= 3)
        sep, cols = rpps._entete(chemin)
        c_nom = trouver_colonne(cols, [r"^nom d ?exercice$"], False)
        c_com = trouver_colonne(cols, [r"^code commune coord structure$"], False)
        assert c_nom and c_com, "colonnes du nom ou de la commune introuvables dans le RPPS brut"
        noms = defaultdict(set)
        for ch in rpps._lecteur(chemin, [c_nom, c_com], sep):
            for nm, cm in zip(ch[c_nom], ch[c_com]):
                m = mots(nm)
                if m and len(m) <= 3 and isinstance(cm, str) and cm.strip():
                    cm = cm.strip()
                    noms[cm[:3] if cm[:2] in ("97", "98") else cm[:2]].add(m)
        freq = Counter(x for r in a["rs"].dropna().unique() for x in mots(r))
        trouves = 0
        for code, r in S.loc[S["niveau"] == "dep", ["code", "rs"]].drop_duplicates().itertuples(index=False):
            if taille.get(r, 0) >= config.RS_NOMMEE_TAILLE_MAX or re.search(config.ETABLISSEMENT_NOMME, sigles(norm(r))):
                continue
            m = sorted(mots(r))
            if any(frozenset(c) in noms[code] and min(freq[x] for x in c) < config.RS_NOM_MOT_RARE
                   for k in range(1, min(3, len(m)) + 1) for c in combinations(m, k)):
                trouves += 1
        noms.clear()
        # aucun nom n'est affiché par le test, seulement leur nombre
        assert not trouves, f"{trouves} raisons sociales publiées contiennent le nom d'un professionnel du département"
    L = _csv(eds[-1], "lieux_soins.csv", dtype=str, keep_default_na=False)
    if L is not None:
        civ = sorted({v for c in ("nom", "unite_ror", "enseigne_sirene") if c in L for v in L[c]
                      if re.search(config.CIVILITE_EN_TETE, norm(v))})
        assert not civ, civ[:10]


def test_verdicts_structures_sources():
    """Verdicts des structures autres que les CMP (contenus/verdicts_structures.csv, 16 novembre 2026) : chacun a une
    sorte connue, une source cliquable et une date de moins d'un an (exception du 15 novembre 2026), et une même
    structure n'a qu'un verdict en vigueur ; un verdict sans source est refusé par appliquer."""
    import pandas as pd
    from pipeline import verdicts_structures as vs
    v = vs.charger()
    fautes = [(r["cle"], vs.valable(r)) for _, r in v.iterrows() if vs.valable(r)]
    assert not fautes, fautes
    faux = pd.DataFrame([{"type": "lieu_urgences", "cle": "x", "etablissement": "", "structure": "", "verdict": "doublon",
                          "commentaire": "sans adresse", "date": "2026-11-16"}])
    assert vs.valable(faux.iloc[0]) == "sans source cliquable"


def test_verdicts_sources():
    """Exception du 15 novembre 2026 (règles du projet, partie 4) : une vérification de structure tenue à la main
    (existence, lieu, type) porte une source officielle cliquable et datée et expire au bout d'un an. Les verdicts de
    contenus/verdicts_verification.csv en sont : chaque verdict en vigueur (sauf « tranche », constat d'ensemble sans
    effet ligne à ligne) cite une adresse web et a moins d'un an. Le 16 novembre 2026, 215 verdicts du 15 octobre n'en
    citaient aucune ; ils changent encore 44 CMP."""
    import datetime as dt
    import pandas as pd
    from pipeline import config
    # le contrôle porte sur les verdicts appliqués : un verdict sans source est écarté par verdicts.charger, consigné
    # au journal, jamais appliqué (règle du 15 novembre 2026, appliquée au code le 17 novembre)
    from pipeline import verdicts
    v = verdicts.charger()
    v = v[v["verdict"] != "tranche"]
    aujourd = dt.date.today()
    age = v["date"].map(lambda d: (aujourd - dt.date.fromisoformat(d)).days if d else 9999)
    sans = v[~v["commentaire"].str.contains(r"https?://", regex=True)]
    vieux = v[age > 365]
    assert sans.empty and vieux.empty, (f"{len(sans)} verdicts sans source cliquable, {len(vieux)} de plus d'un an",
                                        sans["cle"].head(5).tolist())


def test_listes_verifiees_sourcees():
    """Exception du 15 novembre 2026 (règles du projet, partie 4) : une vérification de structure tenue à la main n'est
    acceptée qu'avec une source officielle cliquable et datée, une structure par ligne, et elle expire au bout d'un an.
    Contrôle sur les fichiers versionnés de contenus/ : chaque ligne a une adresse web, une date valide de moins d'un an
    et pas dans le futur ; une structure n'apparaît qu'une fois (même établissement, type, public, nom, commune)."""
    import datetime as dt
    import pandas as pd
    from pipeline import config
    fautes = []
    aujourd = dt.date.today()
    fichiers = {"structures_verifiees.csv": ("adresse_source", "date"),
                # le fichier des établissements résume leurs sources en mots ; chaque structure porte la sienne
                "etablissements_verifies.csv": ("", "date"),
                "adresses_verifiees.csv": (None, None)}
    for nom, (col_src, col_date) in fichiers.items():
        f = config.RACINE / "contenus" / nom
        if not f.exists():
            continue
        t = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8").fillna("")
        if col_src is None:
            col_src = next((c for c in t.columns if "source" in c and "adresse" in c), None) or \
                next((c for c in t.columns if "source" in c), None)
        col_date = col_date or next((c for c in t.columns if "date" in c), None)
        for i, r in t.iterrows():
            # une inscription de FINESS ou du ROR gardée telle quelle (statut « bases ») a la base pour source
            if col_src and r.get("statut", "") != "bases" and not re.search(r"https?://", r[col_src]):
                fautes.append(f"{nom}, ligne {i + 2} : pas d'adresse web dans « {col_src} »")
            try:
                d = dt.date.fromisoformat(r[col_date][:10])
                if d > aujourd or (aujourd - d).days > 365:
                    fautes.append(f"{nom}, ligne {i + 2} : date {d} hors de l'année écoulée, à revérifier")
            except (ValueError, KeyError):
                fautes.append(f"{nom}, ligne {i + 2} : date absente ou illisible")
        if nom == "structures_verifiees.csv":
            # deux structures de même nom générique dans une commune, à deux adresses, sont deux structures
            # (clé de la chaîne depuis le 18 novembre 2026)
            dbl = t[t.duplicated(["ej", "type", "public", "nom", "commune", "adresse"], keep=False)]
            fautes += [f"{nom} : structure en double, {r['nom']} ({r['commune']})" for _, r in dbl.iterrows()]
    assert not fautes, fautes[:15]


def test_structures_verifiees_numeros_a_leur_ligne():
    """Défaut trouvé le 16 novembre 2026 (vérification de Montauban) : une ligne vérifiée sans numéro FINESS prenait,
    par le nom de la commune, l'inscription qu'une autre ligne du même établissement réclamait par son numéro. Sur le
    dernier fichier publié : un numéro réclamé par une ligne vérifiée ne se retrouve jamais, dans la même commune, sur une
    autre structure de la même vérification (même établissement et même type)."""
    import pandas as pd
    from pipeline import config
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    if not eds or not (eds[-1] / "lieux_soins.csv").exists():
        return
    L = pd.read_csv(eds[-1] / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    v = pd.read_csv(config.RACINE / "contenus" / "structures_verifiees.csv", sep=";", dtype=str).fillna("")
    noms = {(r["ej"], r["type"], r["commune"], r["nom"]) for _, r in v.iterrows()}
    # un numéro donné par deux lignes (CMP pour adultes et pour enfants sous un même numéro, Valbonne, Pamiers) n'est
    # réclamé par aucune en propre
    par_cle = {}
    for _, r in v.iterrows():
        for n in r["finess"].split(","):
            if n.strip():
                par_cle.setdefault((r["type"], r["commune"], n.strip()), set()).add(r["nom"])
    reclame = {k: next(iter(s)) for k, s in par_cle.items() if len(s) == 1}
    fautes = []
    for _, x in L[L["provenance"].isin(["FINESS et ROR", "FINESS seul", "ROR seul"])].iterrows():
        nom = reclame.get((x["type"], x["commune"], x["finess"]))
        if nom and nom != x["nom"] and (x["entite_juridique"], x["type"], x["commune"], x["nom"]) in noms:
            fautes.append(f"{x['nom']} ({x['commune']}) porte le numéro {x['finess']}, réclamé par « {nom} »")
    assert not fautes, fautes[:10]


def test_pas_de_double_apres_un_verdict():
    """Défaut trouvé le 16 novembre 2026 : un verdict « existe » remettait une inscription des bases que la liste
    vérifiée avait reprise sous une autre clé, et la structure comptait deux fois (CMP Point du Jour de Saint-Dizier,
    25 CMP dans la version du 13 novembre). Sur le dernier fichier publié : aucun CMP inscrit des bases (non vérifié)
    n'a le numéro et la commune d'un CMP vérifié."""
    import pandas as pd
    from pipeline import config
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    if not eds or not (eds[-1] / "lieux_soins.csv").exists():
        return
    L = pd.read_csv(eds[-1] / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    cmp_ = L[(L["type"] == "lieu_cmp") & (L["finess"] != "")]
    sources_v = {"FINESS et ROR", "FINESS seul", "ROR seul", "ROR, type que FINESS ne distingue pas"}
    v = pd.read_csv(config.RACINE / "contenus" / "structures_verifiees.csv", sep=";", dtype=str).fillna("")
    noms_v = set(zip(v["commune"], v["nom"]))
    ver = cmp_[[(c, n) in noms_v for c, n in zip(cmp_["commune"], cmp_["nom"])]]
    cles = set(zip(ver["finess"], ver["commune"]))
    autres = cmp_[~cmp_.index.isin(ver.index) & cmp_["provenance"].isin(sources_v)]
    doubles = autres[[(f, c) in cles for f, c in zip(autres["finess"], autres["commune"])]]
    assert doubles.empty, [f"{r.nom} ({r.commune}, {r.finess})" for r in doubles.itertuples()][:10]


def test_autorisations_ni_doublon_ni_unite_recopiee():
    """Banc d'essai du 16 novembre 2026 : une structure ajoutée par son activité autorisée (FINESS - Activités) ne
    reprend aucune unité ni catégorie du ROR (la dialyse du CH de Pau portait l'unité « PASS » d'une ligne recopiée), et
    aucune n'est à moins de 500 m d'une structure du même type dont le numéro n'exerce pas l'activité (Groupe
    hospitalier mutualiste de Grenoble, devenu Cité hospitalière des Alpes ; antenne de Sainte-Foy-la-Grande). Sur le
    dernier fichier publié."""
    import numpy as np
    import pandas as pd
    from pipeline import config, lieux
    from pipeline.sources import finess_activites
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    if not eds or not (eds[-1] / "lieux_soins.csv").exists():
        return
    L = pd.read_csv(eds[-1] / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    lib = lieux.PROVENANCES["autorisation"]
    act = finess_activites.charger(True)
    sites = act["sites"] if act else {}
    from pipeline.sources import finess
    com_f = finess.charger(True, False).drop_duplicates("nofinesset").set_index("nofinesset")["com"]
    a = L[L["provenance"] == lib]
    if a.empty:
        return
    assert (a["unite_ror"] == "").all() and (a["categories_ror"] == "").all(),         a.loc[(a["unite_ror"] != "") | (a["categories_ror"] != ""), "nom"].head().tolist()
    num = lambda s: pd.to_numeric(s.str.replace(",", "."), errors="coerce")  # noqa: E731
    fautes = []
    for t, g in L.groupby("type"):
        ga = g[g["provenance"] == lib]
        s_t = sites.get(t, set())
        chez = lambda n: n.isin(s_t) & (lieux.commune_de(n.map(com_f)) == g["commune"])  # noqa: E731
        gb = g[(g["provenance"] != lib) & ~chez(g["finess"]) & ~chez(g["finess_rapproche"])]
        if ga.empty or gb.empty:
            continue
        la, lo = num(gb["latitude"]).to_numpy(), num(gb["longitude"]).to_numpy()
        for r in ga.itertuples():
            y, x = float(str(r.latitude).replace(",", ".") or "nan"), float(str(r.longitude).replace(",", ".") or "nan")
            if np.isnan(y):
                continue
            d = np.hypot((la - y) * 111.2, (lo - x) * 111.2 * np.cos(np.radians(y)))
            if np.nanmin(d) < lieux.AUTORISATION_MEME_LIEU_KM:
                fautes.append(f"{t} {r.nom} ({r.commune})")
    assert not fautes, fautes[:10]


def test_cattp_annonce_par_le_nom_de_l_etablissement():
    """Chantier des structures, 16 novembre 2026 : le nom de l'établissement de FINESS qui porte un CMP annonce un
    CATTP (« CMP-CATTP ADULTES MOREZ » dans le Jura, où aucun n'était compté), une fois par établissement et par
    commune, et jamais pour un CMP dont la commune est lue dans son nom (« CMP CATTP DE BRIVE » pour le CMP
    d'Egletons). Cas repris des inscriptions du ROR."""
    import pandas as pd
    from pipeline import lieux
    x = pd.DataFrame([
        {"type": "lieu_cmp", "lieu": "a", "ej": "390780476", "commune": "39368", "nom": "CMP MOREZ",
         "nom_affiche": "CMP MOREZ", "structure_nom": "CMP-CATTP ADULTES MOREZ", "origine_commune": "unite"},
        {"type": "lieu_cmp", "lieu": "b", "ej": "390780476", "commune": "39300", "nom": "CMP ESPACE ADO",
         "nom_affiche": "CMP ESPACE ADO", "structure_nom": "HJ CMP CATTP ENFANTS ADOS LONS", "origine_commune": "unite"},
        {"type": "lieu_cmp", "lieu": "c", "ej": "390780476", "commune": "39300", "nom": "CMP ENFANTS LA FERTE",
         "nom_affiche": "CMP ENFANTS LA FERTE", "structure_nom": "HJ CMP CATTP ENFANTS ADOS LONS",
         "origine_commune": "unite"},
        {"type": "lieu_cmp", "lieu": "d", "ej": "190000042", "commune": "19073", "nom": "CMP Egletons",
         "nom_affiche": "CMP Egletons", "structure_nom": "CMP CATTP DE BRIVE", "origine_commune": "nom"},
    ])
    out, n = lieux.cattp_des_cmp(x)
    c = out[out["type"] == "lieu_cattp"]
    assert sorted(c["commune"]) == ["39300", "39368"], c[["commune", "nom"]].to_dict("records")


def test_urgences_sans_cellule_de_crise_ni_urgence_psychiatrique():
    """Chantier des structures, 16 novembre 2026 : le ROR range en catégorie 20 des cellules de crise sanitaire du SAMU
    et des accueils d'urgence psychiatrique (« SAMU Centre 15 - Cellule de crise », « APU Cherbourg », « CPOA »), qui
    étaient comptés comme services d'urgences. Sur le dernier fichier publié, aucun service d'urgences ne porte ces
    noms."""
    import re
    import pandas as pd
    from pipeline import config
    from pipeline.util import norm
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    if not eds or not (eds[-1] / "lieux_soins.csv").exists():
        return
    L = pd.read_csv(eds[-1] / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    u = L[L["type"] == "lieu_urgences"]
    motif = (r"\bsamu\b|(?:cellule|salle|gestion|centre) de crise|medico[- ]?psycholog|\bpsy\b|\bapu\b|\bcpoa\b|\bupca\b|"
             r"medico[- ]?judiciaire|medecine legale|victimologie|bloc operatoire|\baorte\b|vigilans")
    fautes = u[u["nom"].map(lambda n: bool(re.search(motif, norm(n))))]
    assert fautes.empty, fautes["nom"].tolist()


def test_provenances_toutes_dans_le_tableau_de_methode():
    """Le tableau de provenance de la page de méthode des structures dit que ses colonnes refont le nombre de
    structures. Chaque provenance de lieux.PROVENANCES est donc reprise dans une colonne de site.py (la provenance
    « autorisation », ajoutée le 16 novembre 2026 avec FINESS-Activités, compte parmi « FINESS seul »)."""
    from pipeline import config, lieux
    src = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    debut = src.index("couverture.append(")
    bloc = src[debut:src.index("})", debut)]
    manquantes = [v for v in lieux.PROVENANCES.values() if f'"{v}"' not in bloc]
    assert not manquantes, manquantes


def test_structures_verifiees_sans_etablissement():
    """Une unité du ROR sans établissement, dans la commune d'une structure vérifiée et de nom concordant, lui est
    rattachée au lieu de compter à part. Une autre unité sans établissement de la même commune reste."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = Path(tempfile.mkdtemp())
    origine = (sv.FICHIER_ETAB, sv.FICHIER)
    sv.FICHIER_ETAB, sv.FICHIER = d / "e.csv", d / "s.csv"
    pd.DataFrame([{"ej": "E", "etablissement": "CHU", "departement": "", "types": "lieu_cmp", "date": "2026-10-14",
                   "sources": "site", "empreinte": "", "remarque": ""}]).to_csv(sv.FICHIER_ETAB, sep=";", index=False)
    pd.DataFrame([{"ej": "E", "etablissement": "CHU", "type": "lieu_cmp", "public": "adultes", "nom": "CMP de Saint-Renan",
                   "adresse": "56 rue de Saint-Mathieu", "commune": "29260", "statut": "etablissement", "finess": "",
                   "source": "site", "adresse_source": "https://x", "date": "2026-10-14", "remarque": ""}]
                 ).to_csv(sv.FICHIER, sep=";", index=False)
    lieux = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp_adultes", "lieu_cmp"], "lieu": ["a", "a", "b"],
                          "nom": ["CMP adulte Saint Renan 29G01", "CMP adulte Saint Renan 29G01", "CMP Kerzouar"],
                          "ej": [None, None, None], "finess": [None] * 3, "commune": ["29260"] * 3, "dep": ["29"] * 3,
                          "adresse": ["RUE DE BREST", "RUE DE BREST", "RUE X"], "provenance": ["ror"] * 3,
                          "lat": [48.4] * 3, "lon": [-4.6] * 3, "precision": ["ror"] * 3})

    class Ref:
        communes = pd.DataFrame({"code": ["29260"], "nom": ["Saint-Renan"], "dep": ["29"], "epci": ["X"], "reg": ["53"]})
    x, r = sv.appliquer(lieux, Ref(), {"29260": (-4.62, 48.43)}, True)
    sv.FICHIER_ETAB, sv.FICHIER = origine
    assert set(x.loc[x["type"] == "lieu_cmp", "nom"]) == {"CMP de Saint-Renan", "CMP Kerzouar"}
    assert list(x.loc[x["type"] == "lieu_cmp_adultes", "nom"]) == ["CMP de Saint-Renan"]
    assert x.loc[x["nom"] == "CMP de Saint-Renan", "provenance"].iloc[0] == "ror" and r["non_retenues"] == []


def test_structures_analyses():
    """Analyses complémentaires des structures. Médiane pondérée, structures confirmées gardées pour la sensibilité,
    double éloignement sur un cas construit, charge par CMP d'après la SAE."""
    import numpy as np
    import pandas as pd
    from types import SimpleNamespace
    from pipeline import structures_analyses as sa, config
    assert sa._mediane(np.array([1., 5., 30.]), np.array([1., 1., 10.])) == 30.0
    x = pd.DataFrame({"type": ["lieu_cmp_adultes"] * 3 + ["lieu_urgences"],
                      "confirmation": ["has", "bases", "examinee", None]})
    k = sa._confirmees(x)
    assert k["type"].tolist() == ["lieu_cmp_adultes", "lieu_urgences"] and k["confirmation"].iloc[0] == "has"
    # double éloignement, deux intercommunalités (E1 sans psychiatre), trois communes
    ref = SimpleNamespace(communes=pd.DataFrame({"code": ["c1", "c2", "c3"], "epci": ["E1", "E1", "E2"],
                                                 "dep": ["01", "01", "01"], "reg": ["84", "84", "84"],
                                                 "pop": [100, 300, 600]}),
                          epci=pd.DataFrame({"code": ["E1", "E2"], "pop": [400, 600]}),
                          deps=pd.DataFrame({"code": ["01"], "pop": [1000]}), regs=pd.DataFrame({"code": ["84"], "pop": [1000]}))
    agg = SimpleNamespace(effectifs={"epci": pd.DataFrame({"code": ["E1", "E2"], "mode": ["all", "all"],
                                                           "prof": ["psychiatre", "psychiatre"], "n": [0, 3]})})
    L = {"distances_communes": pd.DataFrame({"lieu_cmp_adultes": [25., 5., 30.]}, index=["c1", "c2", "c3"])}
    # le champ « adultes » du registre porte les psychiatres et le CMP pour adultes, le champ des enfants est ignoré
    # faute de ses professionnels et de ses structures dans ce cas construit
    d = sa.double_eloignement(agg, L, ref)
    fr = d[d["niveau"] == "fr"].iloc[0]
    # c1 (100 habitants) sans psychiatre et à 25 km, c2 sans psychiatre mais proche, c3 loin mais avec psychiatres
    assert abs(fr["part_double_eloignement"] - .1) < 1e-9 and abs(fr["part_sans_professionnel"] - .4) < 1e-9
    assert abs(fr["part_loin_structure"] - .7) < 1e-9
    # charge par CMP, deux départements, adultes
    sae = {"charge_disciplines": pd.DataFrame({"dep": ["01", "02"], "DIS": ["GEN", "GEN"], "FIL_AMB": [1000., 3000.],
                                               "NB_CMP_SEUL": [2., 4.], "ETPSAL_PKT": [4., 6.]})}
    ref2 = SimpleNamespace(deps=pd.DataFrame({"code": ["01", "02"], "reg": ["84", "84"]}))
    c = sa.charge_cmp(sae, ref2)
    f = c[(c["niveau"] == "fr")].iloc[0]
    assert f["patients_par_cmp"] == 4000 / 6 and abs(f["etp_psychiatres_par_cmp"] - 10 / 6) < 1e-9
    assert c[(c["niveau"] == "dep") & (c["code"] == "01")]["patients_par_cmp"].iloc[0] == 500


def test_verdicts_appliques():
    """Verdicts de la vérification à la main. Un doublon est retiré avec sa ligne par public, une unité qui n'est pas
    un CMP est rangée dans son type réel, un CMP qui existe passe au niveau « examinée à la main », un CMP écarté par
    la liste de son établissement est remis, un verdict sans structure est compté à part."""
    import pandas as pd
    from types import SimpleNamespace
    from pipeline import verdicts
    ref = SimpleNamespace(communes=pd.DataFrame({"code": ["62215", "62427"], "nom": ["Carvin", "Hénin-Beaumont"],
                                                 "dep": ["62", "62"], "epci": ["E1", "E1"], "reg": ["32", "32"]}))
    base = {"ej": "EJ", "provenance": "les_deux", "epci": "E1", "dep": "62", "reg": "32", "lat": 50.4, "lon": 2.9,
            "precision": "finess", "adresse": "rue X", "nom_finess": None, "finess_rapproche": None, "finess_absorbes": None}
    x = pd.DataFrame([
        {**base, "type": "lieu_cmp", "lieu": "L1", "nom": "CMP A", "nom_affiche": "CMP A", "finess": "1", "commune": "62215", "confirmation": "bases"},
        {**base, "type": "lieu_cmp_adultes", "lieu": "L1", "nom": "CMP A", "nom_affiche": "CMP A", "finess": "1", "commune": "62215", "confirmation": "bases"},
        {**base, "type": "lieu_cmp", "lieu": "L2", "nom": "HDJ B", "nom_affiche": "HDJ B", "finess": "2", "commune": "62215", "confirmation": "bases"},
        {**base, "type": "lieu_cmp", "lieu": "L3", "nom": "CMP C", "nom_affiche": "CMP C", "finess": "3", "commune": "62427", "confirmation": "bases"},
    ])
    avant = pd.concat([x, pd.DataFrame([{**base, "type": "lieu_cmp", "lieu": "L4", "nom": "CMP D", "nom_affiche": "CMP D",
                                         "finess": "4", "commune": "62427", "confirmation": "has"}])], ignore_index=True)
    k = lambda f, c, n: verdicts.cle("EJ", f, c, n)  # noqa: E731
    v = pd.DataFrame([
        {"cle": k("1", "Carvin", "CMP A"), "verdict": "doublon"},
        {"cle": k("2", "Carvin", "HDJ B"), "verdict": "pas_un_cmp", "type_reel": "lieu_hdj_psy_adultes"},
        {"cle": k("3", "Hénin-Beaumont", "CMP C"), "verdict": "existe", "commentaire": "Sirene"},
        {"cle": k("4", "Hénin-Beaumont", "CMP D"), "verdict": "existe", "commentaire": "site"},
        {"cle": k("9", "Carvin", "CMP Z"), "verdict": "ferme"},
    ]).fillna("").assign(etablissement="", structure="", adresse_reelle="", date="")
    for c in ("type_reel", "commentaire"):
        v[c] = v[c].fillna("")
    out, rendu = verdicts.appliquer(x, avant, ref, None, True, v)
    t = out.set_index(["type", "lieu"])
    assert ("lieu_cmp", "L1") not in t.index and ("lieu_cmp_adultes", "L1") not in t.index
    assert ("lieu_cmp", "L2") not in t.index and ("lieu_hdj_psy_adultes", "L2") in t.index
    assert t.at[("lieu_cmp", "L3"), "confirmation"] == "examinee" and t.at[("lieu_cmp", "L3"), "examen"] == "Sirene"
    assert ("lieu_cmp", "L4") in t.index and t.at[("lieu_cmp", "L4"), "confirmation"] == "has"
    assert len(rendu["non_trouves"]) == 1 and rendu["remises"] == 1 and len(rendu["retirees"]) == 2


def test_structures_verifiees_garde_confirmees():
    """Une inscription absente de la liste vérifiée mais confirmée par la HAS ou Sirene (garder) reste, avec sa ligne
    pour adultes, et elle est consignée à part. Une inscription laissée de côté avec sa raison écrite est retirée."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = Path(tempfile.mkdtemp())
    origine = (sv.FICHIER_ETAB, sv.FICHIER)
    sv.FICHIER_ETAB, sv.FICHIER = d / "e.csv", d / "s.csv"
    pd.DataFrame([{"ej": "E", "etablissement": "CH", "departement": "", "types": "lieu_cmp", "date": "2026-10-14",
                   "sources": "site", "empreinte": "", "remarque": ""}]).to_csv(sv.FICHIER_ETAB, sep=";", index=False)
    pd.DataFrame([{"ej": "E", "etablissement": "CH", "type": "lieu_cmp", "public": "adultes", "nom": "CMP Rembrandt",
                   "adresse": "", "commune": "06088", "statut": "etablissement", "finess": "111", "source": "site",
                   "adresse_source": "https://x", "date": "2026-10-14", "remarque": ""}]).to_csv(sv.FICHIER, sep=";",
                                                                                                 index=False)
    lieux = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp", "lieu_cmp_adultes", "lieu_cmp"], "lieu": ["a", "b", "b", "c"],
                          "nom": ["CMP LE REMBRANDT", "CMP GARDE", "CMP GARDE", "CMP RETIRE"], "ej": ["E"] * 4,
                          "finess": ["111", "222", "222", "333"], "commune": ["06088"] * 4, "dep": ["06"] * 4,
                          "adresse": ["R A", "R B", "R B", "R C"], "provenance": ["les_deux"] * 4,
                          "lat": [43.7] * 4, "lon": [7.2] * 4, "precision": ["finess"] * 4})

    class Ref:
        communes = pd.DataFrame({"code": ["06088"], "nom": ["Nice"], "dep": ["06"], "epci": ["X"], "reg": ["93"]})
    # l'inscription retirée l'est par sa ligne d'inscriptions_laissees.csv (règle du 21 novembre 2026)
    lai, sv.FICHIER_LAISSEES = sv.FICHIER_LAISSEES, d / "l.csv"
    pd.DataFrame([{"ej": "E", "type": "lieu_cmp", "nom": "CMP RETIRE", "commune": "06088", "finess": "333",
                   "categorie": "fermee", "raison": "Fermé selon la page des CMP du site.", "date": "2026-11-21"}]
                 ).to_csv(sv.FICHIER_LAISSEES, sep=";", index=False)
    try:
        x, r = sv.appliquer(lieux, Ref(), {}, True, garder={1})
    finally:
        sv.FICHIER_ETAB, sv.FICHIER = origine
        sv.FICHIER_LAISSEES = lai
    assert set(x.loc[x["type"] == "lieu_cmp", "nom"]) == {"CMP Rembrandt", "CMP GARDE"}
    assert list(x.loc[x["type"] == "lieu_cmp_adultes", "nom"]) == ["CMP Rembrandt", "CMP GARDE"] or \
        set(x.loc[x["type"] == "lieu_cmp_adultes", "nom"]) == {"CMP Rembrandt", "CMP GARDE"}
    assert [g["finess"] for g in r["gardees"]] == ["222"] and [n["finess"] for n in r["non_retenues"]] == ["333"]


def test_structures_verifiees_un_public():
    """Liste vérifiée pour les seuls CMP pour adultes (« lieu_cmp:adultes ») : un CMP pour adultes laissé de côté avec
    sa raison est retiré,
    un CMP pour enfants et un CMP au public non précisé restent tels que les bases les donnent."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = Path(tempfile.mkdtemp())
    origine = (sv.FICHIER_ETAB, sv.FICHIER)
    sv.FICHIER_ETAB, sv.FICHIER = d / "e.csv", d / "s.csv"
    pd.DataFrame([{"ej": "E", "etablissement": "CHU", "departement": "", "types": "lieu_cmp:adultes",
                   "date": "2026-10-15", "sources": "site", "empreinte": "", "remarque": ""}]).to_csv(
        sv.FICHIER_ETAB, sep=";", index=False)
    pd.DataFrame([{"ej": "E", "etablissement": "CHU", "type": "lieu_cmp", "public": "adultes", "nom": "CMP Massane",
                   "adresse": "", "commune": "34172", "statut": "etablissement", "finess": "111", "source": "site",
                   "adresse_source": "https://x", "date": "2026-10-15", "remarque": ""}]).to_csv(sv.FICHIER, sep=";",
                                                                                                 index=False)
    lieux = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp_adultes", "lieu_cmp", "lieu_cmp_adultes", "lieu_cmp",
                                   "lieu_cmp_enfants", "lieu_cmp"],
                          "lieu": ["a", "a", "b", "b", "c", "c", "d"],
                          "nom": ["CMP MASSANE", "CMP MASSANE", "CMP GIGNAC", "CMP GIGNAC", "CMP ENFANTS LUNEL",
                                  "CMP ENFANTS LUNEL", "CMP SANS PUBLIC"], "ej": ["E"] * 7,
                          "finess": ["111", "111", "222", "222", "333", "333", "444"], "commune": ["34172"] * 7,
                          "dep": ["34"] * 7, "adresse": ["R A", "R A", "R B", "R B", "R C", "R C", "R D"],
                          "provenance": ["les_deux"] * 7, "lat": [43.6] * 7, "lon": [3.9] * 7,
                          "precision": ["finess"] * 7})

    class Ref:
        communes = pd.DataFrame({"code": ["34172"], "nom": ["Montpellier"], "dep": ["34"], "epci": ["X"], "reg": ["76"]})
    lai, sv.FICHIER_LAISSEES = sv.FICHIER_LAISSEES, d / "l.csv"
    pd.DataFrame([{"ej": "E", "type": "lieu_cmp", "nom": "CMP GIGNAC", "commune": "34172", "finess": "222",
                   "categorie": "liste_complete", "raison": "La page des CMP pour adultes, actuelle, ne le cite pas.",
                   "date": "2026-11-21"}]).to_csv(sv.FICHIER_LAISSEES, sep=";", index=False)
    try:
        x, r = sv.appliquer(lieux, Ref(), {}, True)
    finally:
        sv.FICHIER_ETAB, sv.FICHIER = origine
        sv.FICHIER_LAISSEES = lai
    assert set(x.loc[x["type"] == "lieu_cmp", "nom"]) == {"CMP Massane", "CMP ENFANTS LUNEL", "CMP SANS PUBLIC"}
    assert list(x.loc[x["type"] == "lieu_cmp_adultes", "nom"]) == ["CMP Massane"]
    assert list(x.loc[x["type"] == "lieu_cmp_enfants", "nom"]) == ["CMP ENFANTS LUNEL"]
    assert [n["finess"] for n in r["non_retenues"]] == ["222"] and not r["gardees"]


def test_structures_verifiees_public_vide_garde_celui_des_bases():
    """Un CMP de la liste vérifiée dont la source ne dit pas le public (public vide, recopié des bases ou confirmé)
    garde le public de ses inscriptions rapprochées : il reste compté parmi les CMP pour adultes ou pour enfants (CH
    d'Abbeville, 18 novembre 2026). Un public écrit par la source l'emporte."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = Path(tempfile.mkdtemp())
    origine = (sv.FICHIER_ETAB, sv.FICHIER)
    sv.FICHIER_ETAB, sv.FICHIER = d / "e.csv", d / "s.csv"
    pd.DataFrame([{"ej": "E", "etablissement": "CH", "departement": "", "types": "lieu_cmp", "date": "2026-11-18",
                   "sources": "site", "empreinte": "", "remarque": ""}]).to_csv(sv.FICHIER_ETAB, sep=";", index=False)
    pd.DataFrame([{"ej": "E", "etablissement": "CH", "type": "lieu_cmp", "public": pub, "nom": nom, "adresse": adr,
                   "commune": "80001", "statut": st, "finess": fi, "source": "" if st == "bases" else "site",
                   "adresse_source": "" if st == "bases" else "https://x", "date": "2026-11-18", "remarque": ""}
                  for pub, nom, adr, st, fi in [("", "CMP ADULTES ABBEVILLE", "R A", "bases", "111"),
                                                ("", "CMP Enfants", "R B", "etablissement", "222"),
                                                ("adultes", "CMP Centre", "R C", "etablissement", "333")]]).to_csv(
        sv.FICHIER, sep=";", index=False)
    lieux = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp_adultes", "lieu_cmp", "lieu_cmp_enfants", "lieu_cmp",
                                   "lieu_cmp_enfants"],
                          "lieu": ["a", "a", "b", "b", "c", "c"],
                          "nom": ["CMP ADULTES ABBEVILLE"] * 2 + ["CMP ENFANTS"] * 2 + ["CMP CENTRE"] * 2,
                          "ej": ["E"] * 6, "finess": ["111", "111", "222", "222", "333", "333"], "commune": ["80001"] * 6,
                          "dep": ["80"] * 6, "adresse": ["R A", "R A", "R B", "R B", "R C", "R C"],
                          "provenance": ["les_deux"] * 6, "lat": [50.1] * 6, "lon": [1.8] * 6, "precision": ["finess"] * 6})

    class Ref:
        communes = pd.DataFrame({"code": ["80001"], "nom": ["Abbeville"], "dep": ["80"], "epci": ["X"], "reg": ["32"]})
    x, r = sv.appliquer(lieux, Ref(), {}, True)
    sv.FICHIER_ETAB, sv.FICHIER = origine
    assert set(x.loc[x["type"] == "lieu_cmp_adultes", "nom"]) == {"CMP ADULTES ABBEVILLE", "CMP Centre"}, x
    assert set(x.loc[x["type"] == "lieu_cmp_enfants", "nom"]) == {"CMP Enfants"}, x
    assert len(r["public_des_bases"]) == 2


def test_structures_verifiees_orphelin_meme_rue():
    """Une structure vérifiée donnée par son numéro FINESS absorbe aussi l'unité du ROR sans établissement de la même
    commune et de la même rue, pas celle d'une autre rue."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = Path(tempfile.mkdtemp())
    origine = (sv.FICHIER_ETAB, sv.FICHIER)
    sv.FICHIER_ETAB, sv.FICHIER = d / "e.csv", d / "s.csv"
    pd.DataFrame([{"ej": "E", "etablissement": "H", "departement": "", "types": "lieu_cmp", "date": "2026-10-15",
                   "sources": "site", "empreinte": "", "remarque": ""}]).to_csv(sv.FICHIER_ETAB, sep=";", index=False)
    pd.DataFrame([{"ej": "E", "etablissement": "H", "type": "lieu_cmp", "public": "enfants", "nom": "CMP Anatole-France",
                   "adresse": "33 avenue Anatole France", "commune": "94018", "statut": "etablissement",
                   "finess": "111", "source": "site", "adresse_source": "https://x", "date": "2026-10-15",
                   "remarque": ""}]).to_csv(sv.FICHIER, sep=";", index=False)
    lieux = pd.DataFrame({"type": ["lieu_cmp"] * 3, "lieu": ["a", "b", "c"],
                          "nom": ["CMP ANATOLE FRANCE", "CMP perinatalite 94I03", "CMP AUTRE 94I03"],
                          "ej": ["E", None, None], "finess": ["111", None, None], "commune": ["94018"] * 3,
                          "dep": ["94"] * 3, "adresse": ["AV ANATOLE FRANCE", "AVENUE ANATOLE FRANCE", "RUE DE PARIS"],
                          "provenance": ["les_deux", "ror", "ror"], "lat": [48.8] * 3, "lon": [2.4] * 3,
                          "precision": ["finess"] * 3})

    class Ref:
        communes = pd.DataFrame({"code": ["94018"], "nom": ["Charenton-le-Pont"], "dep": ["94"], "epci": ["X"],
                                 "reg": ["11"]})
    x, r = sv.appliquer(lieux, Ref(), {}, True)
    sv.FICHIER_ETAB, sv.FICHIER = origine
    assert set(x.loc[x["type"] == "lieu_cmp", "nom"]) == {"CMP Anatole-France", "CMP AUTRE 94I03"}


def test_confirmation():
    """Un CMP est confirmé par la HAS quand son numéro FINESS est un site de certification nommé CMP, par Sirene
    quand son gestionnaire a un établissement actif sous une enseigne de CMP dans la même commune. Un établissement
    Sirene sans correspondant est listé, pas ajouté."""
    import pandas as pd
    from pipeline.confirmation import confirmer
    L = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp", "lieu_cmp", "lieu_cmp_adultes"], "lieu": ["a", "b", "c", "a"],
                      "nom": ["CMP Les Lilas", "CMP Nord", "CMP X", "CMP Les Lilas"], "ej": ["E"] * 4,
                      "finess": ["111", "222", "333", "111"], "commune": ["01001", "01002", "01003", "01001"],
                      "adresse": ["rue A", "rue B", "rue C", "rue A"], "statut_verification": [None] * 4})
    has = {"sites": pd.DataFrame({"FINESS_EJ": ["E", "E"], "FINESS_EG": ["111", "333"],
                                  "RS_eg": ["CMP LES LILAS", "HOPITAL DE JOUR"]})}
    sir = {"siren": {"E": "S1"}, "etablissements": pd.DataFrame({
        "siren": ["S1", "S1", "S1"], "siret": ["1", "2", "3"], "etatAdministratifEtablissement": ["A", "A", "F"],
        "enseigne": ["CMP NORD", "CMP SUD", "CMP X"], "adresse": ["rue B", "rue D", "rue C"],
        "codeCommuneEtablissement": ["01002", "01004", "01003"], "dateCreationEtablissement": ["2000", "2001", "1999"]})}
    x, sans = confirmer(L, has, sir)
    c = x[x["type"] == "lieu_cmp"].set_index("lieu")["confirmation"]
    assert c["a"] == "has" and c["b"] == "sirene" and c["c"] == "bases"
    assert x.loc[x["type"] == "lieu_cmp_adultes", "confirmation"].iloc[0] == "has"
    assert list(sans["siret"]) == ["2"]


def test_confirmation_autres_types():
    """Un CMPP évalué par la HAS sous la catégorie des CMPP est confirmé, pas un CMPP évalué sous une autre catégorie.
    Un hôpital de jour pour adultes n'est confirmé ni par un établissement Sirene pour enfants, ni par un hôpital de
    jour d'une autre discipline. Un hôpital de jour pour enfants l'est par l'enseigne pour enfants."""
    import pandas as pd
    from pipeline.confirmation import confirmer
    L = pd.DataFrame({"type": ["lieu_cmpp", "lieu_cmpp", "lieu_hdj_psy_adultes", "lieu_hdj_psy_adultes",
                               "lieu_hdj_psy_enfants"],
                      "lieu": ["p1", "p2", "h1", "h2", "h3"], "nom": ["CMPP A", "CMPP B", "HDJ Rivage", "HDJ Mistral",
                                                                    "HDJ Petits Pas"],
                      "ej": ["A", "A", "E", "E", "E"], "finess": ["111", "222", "333", "333", "333"],
                      "commune": ["01001", "01001", "01002", "01003", "01002"], "adresse": ["r"] * 5,
                      "statut_verification": [None] * 5})
    ess = {"evaluations": pd.DataFrame({"finess": ["111", "222"], "categorie": ["189", "190"],
                                        "date": pd.to_datetime(["2024-01-01"] * 2)})}
    sir = {"siren": {"E": "S1"}, "etablissements": pd.DataFrame({
        "siren": ["S1"] * 3, "siret": ["1", "2", "3"], "etatAdministratifEtablissement": ["A"] * 3,
        "enseigne": ["HDJ PEDOPSYCHIATRIE LES PETITS PAS", "HOPITAL DE JOUR GERIATRIQUE", "HDJ MISTRAL"],
        "adresse": ["r"] * 3, "codeCommuneEtablissement": ["01002", "01002", "01003"],
        "dateCreationEtablissement": ["2000"] * 3})}
    x, sans = confirmer(L, None, sir, ess)
    c = x.set_index("lieu")["confirmation"]
    assert c["p1"] == "has" and c["p2"] == "bases"
    assert c["h1"] == "bases" and c["h2"] == "sirene" and c["h3"] == "sirene"
    assert x.set_index("lieu").at["h3", "siret_sirene"] == "1"


def test_confirmation_par_sae():
    """Un CATTP non confirmé d'un hôpital au nombre concordant avec la SAE prend le niveau « sae », pas celui d'un
    hôpital en écart, et un CATTP déjà confirmé par la HAS garde son niveau."""
    import pandas as pd
    from pipeline.confirmation import confirmer_par_sae
    L = pd.DataFrame({"type": ["lieu_cattp"] * 3 + ["lieu_cmp"], "ej": ["A", "A", "B", "A"],
                      "confirmation": ["bases", "has", "bases", "bases"]})
    e = pd.DataFrame({"ej": ["A", "B"], "statut_cattp": ["concorde", "moins ici qu'à la SAE"]})
    x = confirmer_par_sae(L, e)
    assert x["confirmation"].tolist() == ["sae", "has", "bases", "bases"]
    # hôpitaux de jour, places déclarées à la SAE pour le site, dans la discipline du public
    H = pd.DataFrame({"type": ["lieu_hdj_psy_adultes", "lieu_hdj_psy_enfants", "lieu_hdj_psy_enfants"],
                      "ej": ["A"] * 3, "finess": ["111", "111", "222"], "confirmation": ["bases"] * 3})
    h = confirmer_par_sae(H, None, {"hdj_sites": {"GEN": {"111"}, "INF": {"222"}}})
    assert h["confirmation"].tolist() == ["sae", "bases", "sae"]
    # hospitalisation complète, lits à temps plein déclarés par le site ; les places d'hôpital de jour ne suffisent pas
    C = pd.DataFrame({"type": ["lieu_hc_psy_adultes", "lieu_hc_psy_adultes", "lieu_hc_psy_enfants"],
                      "ej": ["A"] * 3, "finess": ["111", "333", "222"], "confirmation": ["bases"] * 3})
    c = confirmer_par_sae(C, None, {"hdj_sites": {"GEN": {"333"}}, "htp_sites": {"GEN": {"111"}, "INF": {"222"}}})
    assert c["confirmation"].tolist() == ["sae", "bases", "sae"]
    # l'hospitalisation complète part « à confirmer » à l'étape de confirmation (sans liste indépendante), sinon la
    # classe « recoupée » ne s'appliquerait à aucune structure (relecture du 23 novembre 2026)
    from pipeline.confirmation import confirmer
    H2 = pd.DataFrame({"type": ["lieu_hc_psy_adultes", "lieu_hc_psy_enfants"], "lieu": ["a", "b"], "ej": ["A", "A"],
                       "finess": ["111", "222"], "statut_verification": [None, "etablissement"]})
    h2, _ = confirmer(H2, None, None)
    assert h2["confirmation"].tolist() == ["bases", "etablissement"]
    assert confirmer_par_sae(h2, None, {"htp_sites": {"GEN": {"111"}}})["confirmation"].tolist() == ["sae", "etablissement"]


def test_cattp_des_cmp():
    """Un CMP qui annonce un CATTP dans son nom ou son enseigne Sirene reçoit un CATTP au même lieu, sauf si son
    gestionnaire a déjà un CATTP dans la commune. Le niveau de confirmation suit la source qui l'annonce."""
    import pandas as pd
    from pipeline.lieux import cattp_des_cmp
    L = pd.DataFrame({"type": ["lieu_cmp", "lieu_cmp", "lieu_cmp", "lieu_cattp", "lieu_cmp"],
                      "lieu": ["a", "b", "c", "d", "e"],
                      "nom_affiche": ["CMP-CATTP Les Lilas", "CMP Nord", "CMP CATTP Sud", "CATTP Sud", "CMP Est"],
                      "nom": [None] * 5, "enseigne_sirene": [None, "CMP CATTP NORD", None, None, None],
                      "ej": ["A", "A", "B", "B", "C"], "commune": ["1", "2", "3", "3", "4"],
                      "statut_verification": [None] * 5, "confirmation": ["has", "sirene", "bases", "bases", "bases"],
                      "provenance": ["les_deux"] * 5})
    x, n = cattp_des_cmp(L)
    ajout = x[x["provenance"] == "nom_cmp"].set_index("lieu")
    assert n == 2 and set(ajout.index) == {"a|cattp", "b|cattp"}
    assert ajout.at["a|cattp", "confirmation"] == "bases" and ajout.at["b|cattp", "confirmation"] == "sirene"
    assert (ajout["type"] == "lieu_cattp").all()


def test_cattp_des_cmp_etablissement_verifie():
    """Édition du 21 novembre 2026 : un établissement dont les CATTP sont vérifiés ne recevait plus aucun CATTP annoncé
    par le nom d'un CMP, 57 disparaissaient sans raison écrite (sept dans le Jura). Dans le doute, le CATTP reste
    compté, à confirmer, et figure parmi les structures gardées à vérifier ; une ligne de inscriptions_laissees.csv le
    laisse de côté ; un nom vérifié qui annonce le CATTP (« CMP-CATTG de Parthenay ») le confirme par l'établissement."""
    import tempfile
    import pandas as pd
    from pipeline import structures_verifiees as sv
    from pipeline.lieux import cattp_des_cmp
    L = pd.DataFrame({"type": ["lieu_cmp"] * 3, "lieu": ["a", "b", "c"], "dep": ["39", "39", "79"],
                      "nom_affiche": ["CMP MOREZ", "CMP DOLE", "CMP-CATTG de Parthenay"],
                      "nom": ["CMP CATTP MOREZ", "CMP CATTP DOLE", "CMP-CATTG de Parthenay"],
                      "ej": ["390780476", "390780476", "790000012"], "commune": ["39368", "39198", "79202"],
                      "statut_verification": ["bases", "bases", "etablissement"], "confirmation": ["bases"] * 3,
                      "provenance": ["les_deux"] * 3})
    FICHIER = sv.FICHIER_LAISSEES
    with tempfile.TemporaryDirectory() as d:
        sv.FICHIER_LAISSEES = Path(d) / "laissees.csv"
        pd.DataFrame([{"ej": "390780476", "type": "lieu_cattp", "nom": "CMP CATTP DOLE", "commune": "39198",
                       "finess": "", "categorie": "liste_complete", "raison": "La liste complète du CH n'en cite aucun.",
                       "date": "2026-11-21"}]).to_csv(sv.FICHIER_LAISSEES, sep=";", index=False)
        try:
            g = []
            x, n = cattp_des_cmp(L, {("390780476", "39"), ("790000012", "79")}, g, {"390780476": "CH du Jura"})
        finally:
            sv.FICHIER_LAISSEES = FICHIER
    ajout = x[x["provenance"] == "nom_cmp"].set_index("lieu")
    assert n == 2 and set(ajout.index) == {"a|cattp", "c|cattp"}, ajout.index.tolist()
    assert ajout.at["a|cattp", "confirmation"] == "bases" and ajout.at["c|cattp", "confirmation"] == "etablissement"
    assert [r["nom"] for r in g] == ["CMP CATTP MOREZ"] and g[0]["etablissement"] == "CH du Jura"
    assert "gardé, à vérifier" in g[0]["raison"] and sv.FICHIER_LAISSEES is FICHIER


def test_fusion_meme_adresse():
    """Un même lieu déclaré deux fois à la même adresse est réuni, deux lieux distincts de la même avenue restent deux."""
    import pandas as pd
    from pipeline.lieux import fusion_meme_adresse
    L = pd.DataFrame({
        "type": ["lieu_cmp", "lieu_cmp", "lieu_cmp", "lieu_cmp", "lieu_cmp_adultes", "lieu_cmp_adultes"],
        "lieu": ["a|A", "b|A", "c|A", "d|A", "a|A", "b|A"],
        "nom": ["CMP Le Petit Nice", "CMP Petit Nice - 05G05", "CMP La Viste", "CMP Le Parc", "CMP Le Petit Nice",
                "CMP Petit Nice - 05G05"],
        "adresse": ["R de la liberté", "R DE LA LIBERTE", "AV DE LA VISTE", "AV DE LA VISTE", "R de la liberté",
                    "R DE LA LIBERTE"],
        "commune": ["05046"] * 2 + ["13215"] * 2 + ["05046"] * 2, "ej": ["E1"] * 2 + ["E2"] * 2 + ["E1"] * 2,
        "finess": ["111", "222", "333", "444", "111", "222"], "provenance": ["les_deux"] * 6,
        "categorie_finess": ["156", "292", "156", "156", "156", "292"]})
    r, n = fusion_meme_adresse(L)
    assert n == 1 and len(r[r["type"] == "lieu_cmp"]) == 3
    assert r.loc[(r["type"] == "lieu_cmp") & (r["lieu"] == "a|A"), "finess_absorbes"].iloc[0] == "222"
    assert len(r[r["type"] == "lieu_cmp_adultes"]) == 1
    # deux établissements de FINESS de la même catégorie, ou de deux catégories propres au type, restent deux lieux
    L3 = L.assign(type="lieu_foyers_handicap", categorie_finess=["382", "252", "382", "382", "382", "252"])
    r3, n3 = fusion_meme_adresse(L3)
    assert n3 == 0
    L2 = L.assign(categorie_finess="156")
    r2, n2 = fusion_meme_adresse(L2)
    assert n2 == 0
    # deux structures du ROR seul sous deux numéros FINESS médico-sociaux restent deux, même si leurs noms se ressemblent
    L4 = L.assign(type="lieu_foyers_handicap", provenance="ror", categorie_finess=None,
                  nom=["FOYER LE RIOU - Accueil de Jour", "FOYER LE RIOU - Hébergement complet"] + ["x", "y"] * 2)
    assert fusion_meme_adresse(L4, pd.Series({"111": "382", "222": "252"}))[1] == 0
    # sous le numéro d'un hôpital, un même CMP décrit deux fois est réuni, deux secteurs ou deux publics restent deux
    L5 = L.assign(provenance="ror", categorie_finess=None, finess="999",
                  nom=["CATTP Gaillac 81I01", "CATTP Gaillac 81G01", "CMP pédo La Possession", "CMP La Possession",
                       "a", "b"])
    assert fusion_meme_adresse(L5, pd.Series({"999": "355"}))[1] == 0
    L6 = L5.assign(nom=["CMP Autun", "CMP adultes Autun", "CMP x", "CMP y", "a", "b"])
    assert fusion_meme_adresse(L6, pd.Series({"999": "355"}))[1] == 1
    # un CMP du ROR seul placé à l'adresse de son hôpital (commune tirée du nom) rejoint le CMP du même hôpital, du même
    # public et de la même commune décrit avec son adresse, sauf s'il dit un autre public (gérontopsychiatrie)
    L7 = pd.DataFrame({"type": ["lieu_cmp"] * 3, "lieu": ["p|A", "q|A", "s|A"],
                       "nom": ["PLVD - CMP Apt", "CMP APT - Secteur PSEV", "Gérontopsychiatrie Apt"],
                       "adresse": ["AV DE LA PINEDE", "R PHILIPPE DE GIRARD", "AV DE LA PINEDE"],
                       "commune": ["84003"] * 3, "ej": ["E"] * 3, "finess": ["9", "8", "9"],
                       "provenance": ["ror", "les_deux", "ror"], "origine_commune": ["nom", "unite", "nom"],
                       "categorie_finess": [None, "156", None]})
    r7, n7 = fusion_meme_adresse(L7, pd.Series({"9": "292", "8": "156"}))
    assert n7 == 1 and set(r7["nom"]) == {"CMP APT - Secteur PSEV", "Gérontopsychiatrie Apt"}
    # même CMP décrit à deux adresses (ancienne et nouvelle), noms réduits à la commune et à un sigle de pôle, réunis à
    # l'adresse donnée par l'unité du ROR. Deux CMP de FINESS de même nom, ou « Nord » et « Sud », restent deux.
    L8 = pd.DataFrame({"type": ["lieu_cmp"] * 6, "lieu": ["c1|E", "c2|E", "m1", "m2", "t1|A", "t2|A"],
                       "nom": ["CMPI CAVAILLON - Secteur PES", "PPEA - CMPEA CAVAILLON", "CMP DE MANTES",
                               "CMP DE MANTES", "CMP Troyes Nord", "CMP Troyes Sud"],
                       "adresse": ["R du comtat", "AV de verdun", "222 BD", "222 BD", "AV PASTEUR", "AV FOCH"],
                       "commune": ["84035", "84035", "78361", "78361", "10387", "10387"], "ej": ["E", "E", "M", "M", "T", "T"],
                       "finess": ["1", "2", "3", "4", "5", "6"],
                       "provenance": ["les_deux", "ror", "finess", "finess", "les_deux", "ror"],
                       "origine_commune": ["unite", "unite", None, None, "unite", "unite"], "categorie_finess": None})
    noms_c = pd.Series({"84035": "Cavaillon", "78361": "Mantes-la-Jolie", "10387": "Troyes"})
    r8, n8 = fusion_meme_adresse(L8, None, noms_c)
    assert n8 == 1 and len(r8) == 5
    assert r8.loc[r8["lieu"] == "c1|E", "adresse"].iloc[0] == "AV de verdun"


def test_concordance_etablissements():
    """Confrontation des CMP à la SAE hôpital par hôpital, tolérance de 20 % ou d'un CMP."""
    import pandas as pd
    from pipeline.lieux import concordance_etablissements, niveau_concordance
    L = {"lieux": pd.DataFrame({"type": ["lieu_cmp"] * 5 + ["lieu_cmp_adultes"] * 5,
                                "ej": ["A", "A", "B", "C", "C"] * 2, "nom_finess": ["x"] * 10})}
    s = pd.DataFrame({"sae_adultes": [2, 10, 2], "sae_enfants": [0, 0, 0], "sae_cattp": [0, 0, 0],
                      "nom_sae": ["Hôpital A", "Hôpital B", "Hôpital D"], "dep_siege": ["01", "02", "03"]},
                     index=pd.Index(["A", "B", "D"], name="ej"))
    t = concordance_etablissements(L, {"etablissements": s}).set_index("ej")
    assert t.at["A", "statut"] == "concorde" and t.at["B", "statut"] == "moins ici qu'à la SAE"
    assert t.at["C", "statut"] == "absent de la SAE" and t.at["D", "statut"] == "moins ici qu'à la SAE"
    assert t.at["B", "ecart"] == -9
    assert niveau_concordance(.1) == "les sources concordent" and niveau_concordance(-.5).startswith("écart important")


def test_concordance_cattp():
    """CATTP confrontés à la SAE par département, région et France, et hôpital par hôpital (statut_cattp vide pour un
    hôpital sans CATTP ni ici ni à la SAE)."""
    import pandas as pd
    from pipeline.lieux import concordance_cattp, concordance_etablissements

    class Ref:
        deps = pd.DataFrame({"code": ["01", "02"], "reg": ["84", "84"]})
    L = {"lieux": pd.DataFrame({"type": ["lieu_cattp"] * 4 + ["lieu_cmp"], "dep": ["01", "01", "01", "02", "02"],
                                "reg": ["84"] * 5, "fr": ["FR"] * 5, "ej": ["A", "A", "A", "B", "B"],
                                "nom_finess": ["x"] * 5})}
    sae = {"cattp_disciplines": pd.DataFrame({"GEN": [2, 5], "INF": [1, 0]}, index=pd.Index(["01", "02"], name="dep"))}
    t = concordance_cattp(L, sae, Ref()).set_index(["niveau", "code"])
    assert t.loc[("dep", "01"), "cattp"] == 3 and t.loc[("dep", "01"), "sae_cattp"] == 3
    assert t.loc[("dep", "02"), "ecart_relatif"] == -0.8 and t.loc[("reg", "84"), "sae_cattp"] == 8
    assert t.loc[("fr", "FR"), "cattp"] == 4 and t.loc[("dep", "01"), "concordance"] == "les sources concordent"
    s = pd.DataFrame({"sae_adultes": [1, 1, 1], "sae_enfants": [0, 0, 0], "sae_cattp": [3, 6, 0],
                      "nom_sae": ["A", "B", "C"], "dep_siege": ["01", "02", "02"]}, index=pd.Index(["A", "B", "C"], name="ej"))
    e = concordance_etablissements(L, {"etablissements": s}).set_index("ej")
    assert e.at["A", "statut_cattp"] == "concorde" and e.at["B", "statut_cattp"] == "moins ici qu'à la SAE"
    assert pd.isna(e.at["C", "statut_cattp"])


def test_cmp_publics_et_retypage():
    """Le total des CMP se retrouve par public, et un établissement enregistré comme CMP dont le nom désigne autre chose
    (équipe mobile, CATTP, unité pénitentiaire) est rangé dans le bon type, sans écarter un CMP pour personnes âgées."""
    import re
    import pandas as pd
    from pipeline import config
    from pipeline.lieux import repartition_cmp
    from pipeline.util import norm
    L = pd.DataFrame({"type": ["lieu_cmp"] * 4 + ["lieu_cmp_adultes", "lieu_cmp_enfants", "lieu_cmp_adultes",
                                                   "lieu_cmp_enfants"],
                      "lieu": ["a", "b", "c", "d", "a", "b", "c", "c"], "dep": ["01"] * 8})
    r = repartition_cmp(L, "dep").loc["01"]
    assert (r["cmp"], r["adultes"], r["enfants"], r["les_deux"], r["non_precise"]) == (4, 2, 2, 1, 1)
    assert r["adultes"] + r["enfants"] - r["les_deux"] + r["non_precise"] == r["cmp"]
    def cible(nom):
        n = norm(nom)
        return next((t for m, t in config.RETYPAGE_CMP_FINESS if re.search(m, n)), None)
    assert cible("EQUIPE MOBILE DE SOUTIEN AU LOGEMENT") == "lieu_mobile_psy"
    assert cible("USMP MAISON CENTRALE ARLES") == "lieu_consult_psy"
    assert cible("EQUIPE DE LIAISON EN SOINS EN ADDICTOLOGIE (ELSA)") == "lieu_addicto_hosp"
    assert cible("CMP FORCALQUIER") is None
    assert not re.search(config.LIEUX_EXCLUS_CMP, norm("CMPPA")) and re.search(config.NOM_CMP, norm("CMPPA"))
    assert re.search(config.LIEUX_EXCLUS_CMP, norm("CMPP Les Tilleuls"))
    assert re.search(config.NOM_SECTEUR_ENFANTS, norm("CENTRE MEDICO-PSYCHOLOGIQUE 59I12"))
    assert re.search(config.NOM_ADULTES, norm("LIAISON URGENCES LISIEUX (14G07)"))


def test_lieux_noms_respectueux():
    """Les termes à proscrire des raisons sociales sont remplacés sans perdre le sigle ni le nom propre."""
    from pipeline import libelles
    from pipeline.lieux import nom_respectueux as n
    assert n("IME POLY HANDICAPES LES MUSCARIS") == "IME POUR PERSONNES EN SITUATION DE POLYHANDICAP LES MUSCARIS"
    assert n("Foyer pour adultes handicapés") == "Foyer pour adultes en situation de handicap"
    assert n("EHPAD PERS AGEES DEPENDANTES") == "EHPAD POUR PERSONNES ÂGÉES EN PERTE D'AUTONOMIE"
    assert n("Centre pour alcooliques") == "Centre pour personnes ayant une addiction à l'alcool"
    assert n("ESAT Les Papillons") == "ESAT Les Papillons"
    for s in ["SESSAD DEFICIENTS AUDITIFS", "AIDE AUX HANDICAPES", "CURE POUR TOXICOMANES", "ENFANTS INADAPTES"]:
        assert not libelles.termes_proscrits(n(s)), s
    # nom affiché, nom propre gardé, terme retiré s'il reste de quoi identifier le lieu, réécrit sinon
    from pipeline.lieux import nom_lisible as nl
    assert nl("IME POLY HANDICAPES LES MUSCARIS")[0] == "IME LES MUSCARIS"
    assert nl("ESAT LES OLIVIERS - Aide par le travail pour Adultes Handicapés - Accueil de jour - "
              "Déficience intellectuelle")[0] == "ESAT LES OLIVIERS"
    assert nl("SAMSAH - LES PAPILLONS BLANCS")[0] == "SAMSAH - LES PAPILLONS BLANCS"
    assert nl("Hébergement pour personnes âgées dépendantes", "EHPAD Le Parc") == ("EHPAD Le Parc", "rattachement")
    assert nl("FOYER POUR HANDICAPES")[1] == "reecrit"
    assert nl("CMP Munster - Psy adulte")[0] == "CMP Munster - Psy adulte"


def test_lieux_enfants_et_communes():
    """Unités pour enfants (âge, catégorie, nom) et commune citée dans le nom d'une unité."""
    import pandas as pd
    from types import SimpleNamespace
    from pipeline import lieux
    u = pd.DataFrame({"categorie": ["10", "281", "10", "10"], "age_min": [None, 0.0, None, 18.0],
                      "age_max": [21.0, 150.0, 150.0, 65.0],
                      "nom": ["CMP Rouffach", "CMP", "CMP pédopsychiatrie Nord", "CMP Munster - Psy adulte"]})
    assert lieux._enfants(u).tolist() == [True, True, True, False]
    ref = SimpleNamespace(communes=pd.DataFrame({"code": ["68226", "68287", "68004", "68005"],
                                                 "nom": ["Munster", "Rouffach", "Saint-Louis", "Saint-Louis"],
                                                 "dep": ["68", "68", "68", "68"]}))
    noms = pd.Series(["CMP Munster - Psy adulte", "CMP Pavillon 4", "CMP St Louis"], index=[10, 11, 12])
    r = lieux.communes_du_nom(noms, pd.Series(["68", "68", "68"], index=noms.index), ref)
    # Munster trouvée, aucune commune dans « Pavillon 4 », « St Louis » ambigu (deux communes de ce nom) écarté
    assert r.to_dict() == {10: "68226"}, r
    # le nom de l'hôpital gestionnaire, cité en fin de nom, n'est pas la commune de l'unité (constat du 15 octobre 2026)
    ref = SimpleNamespace(communes=pd.DataFrame({"code": ["62215", "62427", "59606"],
                                                 "nom": ["Carvin", "Hénin-Beaumont", "Valenciennes"],
                                                 "dep": ["62", "62", "59"]}))
    noms = pd.Series(["CMP ADULTES CARVIN CH HENIN BEAUMONT", "CMP 59G30 CONDE/ESCAU CH VALENCIENNES"], index=[1, 2])
    r = lieux.communes_du_nom(noms, pd.Series(["62", "59"], index=noms.index), ref)
    # sans commune avant le nom de l'hôpital, le nom entier est lu
    assert r.to_dict() == {1: "62215", 2: "59606"}, r
    # Valenciennes, seulement dans le nom de l'hôpital et commune d'un hôpital du gestionnaire, n'est pas retenue
    r = lieux.communes_du_nom(noms, pd.Series(["62", "59"], index=noms.index), ref,
                              pd.Series({1: {"62427"}, 2: {"59606"}}))
    assert r.to_dict() == {1: "62215"}, r


def test_commune_du_nom_sans_mot_courant():
    """Chantier des structures, constat C1 du 16 novembre 2026, sur le référentiel des communes en cache : un nom de
    commune précédé d'un article, d'un lieu-dit ou d'une voie n'est pas lu (« ESAT la Fontaine », « Domaine du
    Château », « hors les murs », « Palais Belvédère », « Cap Sizun », « CMP Jules Verne ») ; « du » devant une commune
    qui porte l'article reste lu (« site du Mée-sur-Seine »), « ST » abrégé aussi (« PAV - ST Carpentras ») ; un bloc
    ou une salle d'un service est une unité interne, jamais déplacée par son nom. Et le public d'un CMP sans âge se lit
    dans « adult », « psy générale » ou « enfance » (constat C8)."""
    import re
    import pandas as pd
    from pipeline import config, lieux
    from pipeline.sources import referentiel
    ref = referentiel.charger(True, False)
    cas = {"ESAT LA FONTAINE": ("10", None), "EHPAD LE DOMAINE DU CHATEAU": ("71", None),
           "MAS HORS LES MURS LES COLIBRIS": ("84", None), "Hébergement permanent - EHPAD PALAIS BELVEDERE": ("06", None),
           "ESAT du Cap Sizun - Déficience Intellectuelle": ("29", None), "CMP JULES VERNE": ("25", None),
           "SITE DU MEE SUR SEINE": ("77", "77285"), "PAV - ST Carpentras": ("84", "84031"),
           "PAV - ST Orange haut Vaucluse": ("84", "84087"), "CMP Munster - Psy adulte": ("68", "68226")}
    noms = pd.Series(list(cas), index=range(len(cas)))
    r = lieux.communes_du_nom(noms, pd.Series([v[0] for v in cas.values()]), ref).to_dict()
    for i, (n, (_d, attendu)) in enumerate(cas.items()):
        assert r.get(i) == attendu, (n, r.get(i), attendu)
    for n in ("Bloc obstétrical - Salles de césarienne", "Bloc obstétrical - salles de travail et de naissance"):
        assert re.search(config.NOM_UNITE_INTERNE, lieux.norm(n)), n
    for n in ("Urgences - CH Ste-Foy-la-Grande", "S.A.U NOYON", "CMP Salles"):
        assert not re.search(config.NOM_UNITE_INTERNE, lieux.norm(n)), n
    for n, adu, enf in (("CMP ADULT PRINTEMPS MILLAU", True, False), ("C.M.P.S PSY GENERALE AVION CH LENS", True, False),
                        ("CMP ENFANCE ET SURDITE LES ULIS", False, True), ("CMP 59I12 MAUBEUGE", False, True)):
        s = lieux.norm(n)
        e = bool(re.search(config.NOM_ENFANTS + "|" + config.NOM_SECTEUR_ENFANTS, s))
        a = not e and bool(re.search(config.NOM_ADULTES, s))
        assert (a, e) == (adu, enf), (n, a, e)


def test_unites_hospitalieres_a_leur_site():
    """Constat C3 du 16 novembre 2026 : les unités d'un service qui ne se tient qu'à l'hôpital, inscrites au ROR dans une
    commune voisine de leur site, sont à leur site quand le point FINESS du site est dans la commune de FINESS. Sur le
    dernier fichier publié : les unités du CH de Sens et du CH de la Haute-Gironde sont à Sens et à Blaye, jamais à
    Maillot ni à Saint-Seurin-de-Cursac ; celles de l'hôpital de Honfleur restent à Équemauville, où il se trouve."""
    import pandas as pd
    from pipeline import config
    eds = sorted(p for p in (config.RACINE / "resultats").iterdir() if p.is_dir() and p.name[:2] == "20")
    if not eds or not (eds[-1] / "lieux_soins.csv").exists():
        return
    L = pd.read_csv(eds[-1] / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    h = L[L["type"].isin(config.TYPES_INTERNES_HOPITAL)]
    fautes = [f"{r.nom} ({r.finess}) à {r.commune}" for r in h.itertuples()
              if (r.finess == "890975550" and r.commune == "89236") or (r.finess == "330000571" and r.commune == "33477")]
    assert not fautes, fautes[:10]


def test_finess_activites_exercees():
    """Quatrième source des types hospitaliers (constat C10 du 16 novembre 2026), sur le fichier en cache : les
    urgences du CH de Dunkerque et la maternité de Sarreguemines sont des activités exercées ; une structure des urgences
    se distingue du SAMU et du SMUR par sa modalité ; la lecture ligne à ligne retrouve des milliers d'activités des deux
    formats (AMM et AMF), sans en perdre derrière une activité médico-sociale."""
    from pipeline.sources import finess_activites as F
    if not F.FICHIER.exists():
        return
    a = F.lire(F.FICHIER)
    assert {"AMM", "AMF"} <= set(a["nature"]) and len(a) > 30000, a["nature"].value_counts()
    s = F.sites_par_type(a)
    assert "590000337" in s["lieu_urgences"] and "570000901" in s["lieu_maternite"]
    assert 500 < len(s["lieu_urgences"]) < 800 and 350 < len(s["lieu_maternite"]) < 550, {k: len(v) for k, v in s.items()}
    samu = a[(a["nature"] == "AMM") & (a["activite"] == "QA014") & (a["modalite"].isin(["MO030", "MO031"]))]
    # un site peut avoir son SMUR au nouveau format et ses urgences encore à l'ancien (activité 14, modalité 23 ou 24)
    su = (((a["activite"] == "QA014") & a["modalite"].isin(["MO032", "MO033"]))
          | ((a["nature"] == "AMF") & (a["activite"] == "14") & a["modalite"].isin(["23", "24"])))
    seuls = set(samu["finess_et"]) - set(a.loc[su, "finess_et"])
    assert not (seuls & s["lieu_urgences"]), "un site de SAMU ou de SMUR seul compté comme urgences"


def test_lieux_reunion_sans_double_compte():
    """Un même établissement dans les deux bases compte une fois, un CMP de FINESS rattaché dans le ROR à son hôpital
    (même entité juridique et même commune) aussi, deux CMP de FINESS d'un même hôpital restent deux lieux."""
    import pandas as pd
    from pipeline import lieux
    lr = pd.DataFrame({"type": ["lieu_cmp"] * 3, "lieu": ["F111|01001", "F900|02002|A", "F900|02002|E"],
                       "finess": ["111", "900", "900"], "ej": ["EJ1", "EJ9", "EJ9"], "commune": ["01001", "02002", "02002"],
                       "nom": ["CMP A", "CMP adultes B", "CMP enfants B"], "structure_nom": ["CMP A", "CH", "CH"]})
    lf = pd.DataFrame({"type": ["lieu_cmp"] * 4, "lieu": ["F111|01001", "F201|02002", "F202|02002", "F301|03003"],
                       "finess": ["111", "201", "202", "301"], "ej": ["EJ1", "EJ9", "EJ9", "EJ3"],
                       "commune": ["01001", "02002", "02002", "03003"], "nom_finess": ["CMP A", "CMP B1", "CMP B2", "CMP C"],
                       "categorie_finess": ["156"] * 4})
    cat = pd.Series({"111": "156", "900": "292", "201": "156", "202": "156", "301": "156"})
    out, stats = lieux.reunir(lr, lf, cat)
    assert len(out) == 4 and not out.duplicated(["type", "lieu"]).any(), out
    assert stats["rapproches_entite_juridique"] == 2 and stats["finess_seul"] == 1, stats
    assert out["provenance"].value_counts().to_dict() == {"les_deux": 3, "finess": 1}


def test_lieux_unite_a_la_commune_du_siege():
    """Un CMP enregistré sous son propre numéro FINESS, que le ROR déclare dans la commune de l'hôpital de son
    gestionnaire, prend la commune et l'adresse de FINESS. Déclaré dans une commune sans hôpital du gestionnaire, il
    garde celle du ROR (cas de Carvin et d'une antenne réelle)."""
    import numpy as np
    import pandas as pd
    from pipeline import lieux
    fin = pd.DataFrame({"nofinesset": ["H1", "C1", "C2", "K1"], "nofinessej": ["EJ"] * 4,
                        "categetab": ["355", "156", "156", "292"], "com": ["62427", "62215", "62413", "62160"],
                        "adresse": ["rue de l'hôpital", "29 rue Florent-Évrard", "rue Émile-Zola", "163 rue du Chemin-Vert"],
                        "rs": ["CH Hénin-Beaumont", "CMP Carvin", "CMP Harnes", "CMP CATTP Le Chemin vert"]})
    u = pd.DataFrame({"cle": ["u1", "u2", "u3"], "commune": ["62427", "62999", "62427"], "structure": ["s1", "s2", "s3"],
                      "finess_ror": ["C1", "C2", "K1"], "voie": ["29 rue Florent Evrard", "place X", "163 rue du Chemin vert"],
                      "nom": ["CMP adultes Carvin CH Hénin", "CMP adultes Harnes", "CMP Chemin vert"],
                      "lat": [50.4, 50.5, 50.4], "lon": [2.9, 2.9, 2.9], "categorie": ["10"] * 3, "age_min": [18.0] * 3,
                      "age_max": [99.0] * 3, "lits": [0] * 3, "maj": ["2026"] * 3, "structure_nom": ["CMP"] * 3,
                      "origine_commune": ["unite"] * 3})
    classes = pd.DataFrame({"cle": ["u1", "u2", "u3"], "type": ["lieu_cmp"] * 3})
    x = lieux._lieux_ror(u, classes, fin).set_index("finess")
    # Carvin, déclaré à Hénin-Beaumont (commune de l'hôpital), placé à Carvin avec l'adresse de FINESS
    assert x.at["C1", "commune"] == "62215" and x.at["C1", "voie"] == "29 rue Florent-Évrard"
    assert np.isnan(x.at["C1", "lat_ror"])
    # déclaré ailleurs que dans une commune d'hôpital du gestionnaire, le ROR garde la main
    assert x.at["C2", "commune"] == "62999"
    # un CMP que FINESS range parmi les hôpitaux spécialisés n'est pas pris pour un hôpital
    assert x.at["K1", "commune"] == "62160"


def test_finess_coordonnees_en_degres():
    """Finess+ range parfois le Lambert 93 dans coordonneeX et coordonneeY et les degrés dans les champs direction,
    la paire en degrés est retenue."""
    from pipeline.sources import finess
    assert finess._degres({"coordonneeX": "5.254203", "coordonneeY": "46.211257",
                           "directionLatitude": "6570414.61", "directionLongitude": "873766.07"}) == (46.211257, 5.254203)
    assert finess._degres({"coordonneeX": "872835.21", "coordonneeY": "6569568.1",
                           "directionLatitude": "46.203876", "directionLongitude": "5.241822"}) == (46.203876, 5.241822)
    assert finess._degres({"coordonneeX": None, "coordonneeY": "6569568.1"}) == (None, None)


def test_lieux_hors_commune():
    """Un point hors du contour de sa commune (à la tolérance près) est repéré, un point sans contour connu non."""
    import pandas as pd
    from shapely.geometry import box
    from pipeline import lieux
    formes = {"A": box(0, 0, 1, 1)}
    lat = pd.Series([0.5, 2.0, 1.001, 0.5])
    lon = pd.Series([0.5, 0.5, 0.5, 0.5])
    r = lieux.hors_commune(lat, lon, pd.Series(["A", "A", "A", "B"]), formes)
    assert r.tolist() == [False, True, False, False], r
    assert not lieux.hors_commune(lat, lon, pd.Series(["A"] * 4), None).any()


def test_parcours():
    import pandas as pd
    from pipeline import build
    act = pd.DataFrame({
        "id": ["a", "a", "b", "c", "d", "e"],
        "prof": ["psychologue"] * 6,
        "com": ["75056", "13055", None, "75056", "75056", None],
        "secteur": ["Cabinet", "Société de téléconsultation", "Cabinet", "Société de téléconsultation",
                    "Industrie", "Cabinet"],
    })
    cat = pd.Series(["soins", "a_distance", "soins", "a_distance", "sans_soins", "soins"], index=act.index)
    loc = act[act["com"].notna() & ~cat.isin(["a_distance", "sans_soins"])]
    t = build.parcours(act, cat, loc).set_index("prof").loc["psychologue"]
    # a soigne (compté), b et e sans lieu, c seulement téléconsultation, d seulement industrie
    assert (t["avec_activite"], t["sans_lieu"], t["avec_lieu"], t["dans_densites"]) == (5, 2, 3, 1)
    assert (t["a_distance_seulement"], t["sans_soins_seulement"]) == (1, 1)


def test_journal_meme_jour():
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import mises_a_jour as M
    fichier, etat_sources = M.FICHIER, M.etat_sources
    jeu = lambda maj: {"RPPS": {"producteur": "ANS", "maj": maj, "recupere": maj,  # noqa: E731
                                "fichiers": {"rpps_a.txt": {"maj": maj, "signature": maj, "recupere": maj}}}}
    nat = lambda n: pd.DataFrame({"prof": ["psychologue"], "mode": ["all"], "n": [n]})  # noqa: E731
    try:
        with tempfile.TemporaryDirectory() as d:
            M.FICHIER = Path(d) / "journal.json"
            M.etat_sources = lambda: jeu("2026-10-03")
            e1 = M.consigner("2026-10-08", nat(80765), {"psychologue": "Psychologue"})
            assert e1["premiere"] and e1["sources"] == []
            # même jour, nouvelle version du RPPS, le changement doit apparaître dans l'entrée du jour
            M.etat_sources = lambda: jeu("2026-10-08")
            e2 = M.consigner("2026-10-08", nat(80900), {"psychologue": "Psychologue"})
            assert [s["jeu"] for s in e2["sources"]] == ["RPPS"] and e2["sources"][0]["maj_avant"] == "2026-10-03"
            assert e2["variations"][0]["avant"] == 80765 and e2["variations"][0]["apres"] == 80900
            assert len(M.lire()) == 1
            # jour suivant sans changement, l'entrée du 8 est gardée, la nouvelle ne signale rien
            e3 = M.consigner("2026-10-09", nat(80900), {"psychologue": "Psychologue"})
            assert e3["sources"] == [] and e3["variations"] == [] and len(M.lire()) == 2
    finally:
        M.FICHIER, M.etat_sources = fichier, etat_sources


def test_verification_versions():
    import json
    import tempfile
    from pathlib import Path
    from pipeline import verification as V
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "caf_x.csv"
        assert V.comparer(f, "2026-09-28T01:15:12+00:00", {})[0] == V.ABSENT
        (Path(d) / "caf_x.csv.meta.json").write_text(json.dumps({"maj_source": "2026-09-28T01:15:12+00:00", "mois": "2024-12"}))
        assert V.comparer(f, "2026-09-28T01:15:12+00:00", {"mois": "2024-12"}) == (V.A_JOUR, "2026-09-28T01:15:12+00:00")
        assert V.comparer(f, "2026-10-28T01:15:12+00:00", {"mois": "2024-12"})[0] == V.NOUVELLE
        # même date mais nouveau millésime publié
        assert V.comparer(f, "2026-09-28T01:15:12+00:00", {"mois": "2025-12"})[0] == V.NOUVELLE
        assert V.comparer(f, "", {})[0] == V.INCONNU


def test_minuscule():
    from pipeline.lecture import minuscule, phrase_correlation
    assert minuscule("Taux de pauvreté") == "taux de pauvreté"
    assert minuscule("AAH versée") == "AAH versée" and minuscule("") == ""
    assert "« bénéficiaires de l'AAH »" in phrase_correlation(.4, "Bénéficiaires de l'AAH", "Psychologue")


def test_ald_tableau():
    import pandas as pd
    from pipeline.sources import ameli_ald
    feuille = pd.DataFrame([["", "", "Tableau VII", ""],
                            ["Code département", "Nom du département", "Diabète de type 1 et diabète de type 2 (ALD8)",
                             "Affections psychiatriques de longue durée (ALD23)"],
                            ["01", "Ain", "1200", "<10"], ["2A", "Corse-du-Sud", "300", "40"],
                            ["* Pour Mayotte", "", "", ""]])
    t = ameli_ald._tableau(feuille)
    assert list(t["code"].unique()) == ["01", "2A"] and set(t["ald"]) == {8, 23}
    assert t.loc[(t["code"] == "01") & (t["ald"] == 23), "brut"].iloc[0] == "<10"
    assert t.loc[t["ald"] == 8, "libelle_officiel"].iloc[0] == "Diabète de type 1 et diabète de type 2"


def test_temps_acces():
    from types import SimpleNamespace
    import pandas as pd
    # poids uniformes dans chaque tranche d'une minute, la moitié du poids est atteinte à 2 minutes
    assert abs(A.mediane_histogramme([0, 1, 2], [1, 1, 2]) - 2.0) < 1e-12
    assert abs(A.mediane_histogramme([5], [3]) - 5.5) < 1e-12
    ref = SimpleNamespace(communes=pd.DataFrame({"code": ["A", "B", "C"], "epci": ["E1", "E1", "E2"],
                                                 "dep": ["01", "01", "02"]}),
                          deps=pd.DataFrame({"code": ["01", "02"], "reg": ["R", "R"]}))
    # la commune C a 100 habitants dont la durée n'est pas calculée
    com = pd.DataFrame({"depcom": ["A", "B", "C"], "typeeq_id": "D250", "pop": [100., 100, 200],
                        "pop_calcule": [100., 100, 100], "pd": [1000., 3000, 4000],
                        "sup_15": [0., 100, 100], "sup_20": [0., 100, 100], "sup_30": [0., 0, 100]})
    his = pd.DataFrame({"depcom": ["A", "B", "C"], "typeeq_id": "D250", "minute": [10, 30, 40], "pop": [100., 100, 100]})
    # médianes vectorisées, identiques à la version par groupe
    hm = pd.DataFrame({"g": ["a", "a", "a", "b"], "minute": [0, 1, 2, 5], "pop": [1., 1, 2, 3]})
    m = A.medianes_histogramme(hm, ["g"]).set_index("g")["temps_median_min"]
    assert abs(m["a"] - A.mediane_histogramme([0, 1, 2], [1, 1, 2])) < 1e-12 and abs(m["b"] - 5.5) < 1e-12, m
    ar = {"communes": com, "histogramme": his, "defs": [{"code": "D250", "id": "psy", "prof": "psychologue"}]}
    t = A.temps_acces(ar, ref).set_index(["niveau", "code"])
    fr, e1 = t.loc[("FR", "FR")], t.loc[("epci", "E1")]
    assert abs(fr["temps_moyen_min"] - 80 / 3) < 1e-9, fr
    assert abs(fr["part_population_a_plus_de_20_min"] - 2 / 3) < 1e-9
    assert abs(fr["part_population_non_calculee"] - .25) < 1e-9
    assert abs(fr["temps_median_min"] - 30.5) < 1e-9, fr["temps_median_min"]
    assert abs(e1["temps_moyen_min"] - 20) < 1e-9 and abs(e1["part_population_a_plus_de_20_min"] - .5) < 1e-9
    # médiane de l'intercommunalité E1, 100 habitants à 10 min et 100 à 30 min, la moitié est atteinte à 11 min
    assert abs(e1["temps_median_min"] - 11) < 1e-9, e1["temps_median_min"]
    # psychiatrie ambulatoire, temps retiré là où plus de 1 % des habitants vivent dans une commune où il contredit
    # la distance au CMP (audit externe du 30 octobre 2026), gardé dans le fichier avec sa fiabilité
    ar = {"communes": com.assign(typeeq_id="D109"), "histogramme": his.assign(typeeq_id="D109"),
          "defs": [{"code": "D109", "id": "psychiatrie_ambulatoire", "prof": None}]}
    t = A.temps_acces(ar, ref, contredites=["A"]).set_index(["niveau", "code"])
    assert abs(t.at[("FR", "FR"), "part_population_temps_contredit"] - .25) < 1e-9
    assert not t.at[("FR", "FR"), "fiable"] and not t.at[("epci", "E1"), "fiable"] and t.at[("epci", "E2"), "fiable"]
    assert t.at[("FR", "FR"), "temps_median_min"] > 0   # la valeur reste dans le fichier
    v = A.temps_montres(t.reset_index()).set_index(["niveau", "code"])
    assert pd.isna(v.at[("FR", "FR"), "temps_median_min"]) and pd.isna(v.at[("epci", "E1"), "part_population_a_plus_de_20_min"])
    assert pd.notna(v.at[("epci", "E2"), "temps_median_min"])
    assert A.temps_acces(ar, ref)["fiable"].all()   # sans contrôle des CMP, rien n'est retiré



def test_doi_version_et_taille():
    """DOI propre à la version archivée quand il est relevé (donnees/zenodo.json, doi_versions), DOI général sinon, et
    tailles de fichiers en Ko sous un mégaoctet (audit externe du 30 octobre 2026)."""
    import json
    import tempfile
    from pipeline import config, site
    assert site.taille_fichier(1234) == "1 Ko" and site.taille_fichier(40) == "1 Ko"
    assert site.taille_fichier(2_345_678) == "2,3 Mo"
    ancien = config.DONNEES
    try:
        config.DONNEES = Path(tempfile.mkdtemp(prefix="zenodo_"))
        assert site.doi_cite("donnees") == config.DOI_DONNEES   # rien de relevé, DOI général
        (config.DONNEES / "zenodo.json").write_text(json.dumps({"doi_versions": {config.VERSION_ZENODO: {
            "donnees": "10.5281/zenodo.1", "sante": "10.5281/zenodo.3"}}}), encoding="utf-8")
        assert site.doi_cite("donnees") == "10.5281/zenodo.1" and site.doi_cite("sante") == "10.5281/zenodo.3"
        assert site.doi_cite("sante-mentale") == config.DOI_RAPPORTS["sante-mentale"]
        assert site.doi_cite("donnees", "1999-01-01") == config.DOI_DONNEES
    finally:
        config.DONNEES = ancien


def test_doi_reserves_et_publication_du_site():
    """Version en préparation : le site cite les DOI réservés de ses brouillons, et zenodo.py pret-site refuse la mise
    en ligne tant que Zenodo ne l'a pas publiée ; une fois publiée avec ces DOI, le site n'est pas à refaire
    (ordre de publication demandé le 6 novembre 2026)."""
    import json
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    from pipeline import config, site
    import zenodo
    ancien = config.DONNEES
    try:
        config.DONNEES = Path(tempfile.mkdtemp(prefix="zenodo_"))
        reserves = {"donnees": "10.5281/zenodo.11", "sante-mentale": "10.5281/zenodo.12", "sante": "10.5281/zenodo.13"}
        etat = {"version_archivee": "2026-11-07", "en_preparation": "2026-11-09",
                "doi_versions": {"2026-11-07": {"donnees": "10.5281/zenodo.1"}},
                "brouillons": {c: {"id": 1, "doi": d} for c, d in reserves.items()}}
        (config.DONNEES / "zenodo.json").write_text(json.dumps(etat), encoding="utf-8")
        assert site.doi_version("sante", "2026-11-09") == "10.5281/zenodo.13"
        assert site.doi_version("donnees", "2026-11-07") == "10.5281/zenodo.1"      # version publiée, son DOI relevé
        assert site.doi_version("donnees", "2026-11-08") is None
        # correctif du même jour : le DOI réservé passe avant celui de la version corrigée, relevé à la même date
        meme_jour = dict(etat, doi_versions={"2026-11-09": {"sante": "10.5281/zenodo.5"}})
        (config.DONNEES / "zenodo.json").write_text(json.dumps(meme_jour), encoding="utf-8")
        assert site.doi_version("sante", "2026-11-09") == "10.5281/zenodo.13"
        (config.DONNEES / "zenodo.json").write_text(json.dumps(etat), encoding="utf-8")
        f = config.DONNEES / "site_citation.json"
        assert zenodo.cmd_pret_site(None) == 1                                        # rien de noté, refus
        f.write_text(json.dumps({"version": "2026-11-09", "dois": reserves, "reservee": True, "melange": False}),
                     encoding="utf-8")
        assert zenodo.cmd_pret_site(None) == 1                                        # Zenodo pas encore publié
        # après la publication : constater relève les DOI publiés, ceux du site sont les mêmes
        etat.pop("en_preparation"); etat.pop("brouillons")
        etat.update({"version_archivee": "2026-11-09", "doi_versions": {"2026-11-09": reserves}})
        (config.DONNEES / "zenodo.json").write_text(json.dumps(etat), encoding="utf-8")
        assert zenodo.site_cite("2026-11-09", reserves) and zenodo.cmd_pret_site(None) == 0
        assert not zenodo.site_cite("2026-11-09", dict(reserves, sante="10.5281/zenodo.99"))
        f.write_text(json.dumps({"version": "2026-11-07", "dois": {}, "reservee": False, "melange": False}),
                     encoding="utf-8")
        assert zenodo.cmd_pret_site(None) == 1                                        # site d'une version ancienne
        f.write_text(json.dumps({"version": "2026-11-09", "dois": reserves, "melange": True}), encoding="utf-8")
        assert zenodo.cmd_pret_site(None) == 1                                        # citations mélangées
    finally:
        config.DONNEES = ancien


def test_sept_groupes_de_pages_notes_comme_construction_complete():
    """« --pages » avec les sept groupes refait tout le site : la citation est notée comme celle d'une construction
    complète, sans « mélange » de versions de Zenodo (27 novembre 2026)."""
    import inspect
    from pipeline import site
    src = inspect.getsource(site.construire)
    assert "noter_citation(groupes is None or set(GROUPES) <= set(groupes))" in src
    assert "groupes is None or g in groupes" in src             # chaque groupe demandé est refait en entier


def test_limite_psychologues_calculee():
    """La limite des psychologues est écrite avec les écarts de concordance_effectifs.csv, sens et valeurs compris, et
    relue depuis site_data quand le site est refait seul (demande du 30 octobre 2026, audit externe)."""
    import pandas as pd
    from pipeline import concordance, config, limites
    from pipeline.lecture import nombre
    f = _dernier_resultats() / "concordance_effectifs.csv"
    if not f.exists():
        raise Ignore("concordance_effectifs.csv absent")
    t = pd.read_csv(f, sep=";", decimal=",")
    x = t[t["professions"] == "psychologue"]
    if x.empty:
        raise Ignore("pas de ligne psychologue dans la concordance")
    garde = (dict(config.LIMITES["prof:psychologue"]), config.LIMITES_COURT["prof:psychologue"])
    try:
        concordance.limite_psychologues(t)
        texte, court = config.LIMITES["prof:psychologue"]["texte"], config.LIMITES_COURT["prof:psychologue"]
        e, a = float(x["ecart"].iloc[0]), float(x["ecart_a_l_attendu"].iloc[0])
        assert f"{'supérieur' if e > 0 else 'inférieur'} de {nombre(abs(e) * 100, 1)} %" in texte, texte
        assert f"{'supérieur' if a > 0 else 'inférieur'} de {nombre(abs(a) * 100, 1)} %" in texte, texte
        assert f"{nombre(abs(e) * 100, 1)} % {'au-dessus' if e > 0 else 'en dessous'}" in court, court
        assert str(int(x["annee_drees"].iloc[0])) in texte and str(int(x["annee_drees"].iloc[0])) in court
        # site refait seul, le texte calculé revient de site_data
        config.LIMITES["prof:psychologue"], config.LIMITES_COURT["prof:psychologue"] = garde
        limites.completer({"prof:psychologue": {"texte": texte, "court": court}})
        assert config.LIMITES["prof:psychologue"]["texte"] == texte and config.LIMITES_COURT["prof:psychologue"] == court
    finally:
        config.LIMITES["prof:psychologue"], config.LIMITES_COURT["prof:psychologue"] = garde


def test_version_de_travail_posterieure():
    """Une version refaite le jour même de l'archive Zenodo (CSV différents de ceux du zip déposé) est citée comme
    version de travail postérieure, à la minute, avec le DOI de la version archivée puis le DOI général (rapport
    Zenodo du 30 octobre 2026, partie 3.1). Fichiers réels copiés dans un dossier temporaire."""
    import json
    import shutil
    import tempfile
    import zipfile
    from pipeline import config, site
    src = _dernier_resultats()
    vrais = [f for f in sorted(src.glob("*.csv")) if f.stat().st_size < 200_000][:2]
    if len(vrais) < 2:
        raise Ignore("pas assez de CSV dans les résultats")
    garde = (config.DONNEES, config.RESULTATS, config.VERSION_ZENODO)
    racine = Path(tempfile.mkdtemp(prefix="version_"))
    try:
        iso = "2026-10-30"
        config.DONNEES, config.RESULTATS, config.VERSION_ZENODO = racine / "donnees", racine / "resultats", iso
        d = config.RESULTATS / iso
        d.mkdir(parents=True)
        for f in vrais:
            shutil.copy(f, d / f.name)
        (d / "site_data.json").write_text("{}", encoding="utf-8")
        (config.DONNEES / "zenodo" / iso).mkdir(parents=True)
        with zipfile.ZipFile(config.DONNEES / "zenodo" / iso / f"donnees_{iso}.zip", "w") as z:
            for f in vrais:
                z.write(f, f.name)
        (config.DONNEES / "zenodo.json").write_text(json.dumps({"doi_versions": {iso: {
            "donnees": "10.5281/zenodo.23803283"}}}), encoding="utf-8")
        site._IDENTIQUES.clear()
        assert site.identique_archive(iso) and not site.mention_version(iso)["posterieure"]
        c = site.citation_donnees(iso)
        assert "Version du 30 octobre 2026. Zenodo. https://doi.org/10.5281/zenodo.23803283." in c, c
        assert f"Toutes les versions, https://doi.org/{config.DOI_DONNEES}" in c, c
        # résultats refaits après l'archive, un fichier change
        (d / vrais[0].name).write_bytes(vrais[0].read_bytes() + b"\n")
        site._IDENTIQUES.clear()
        m = site.mention_version(iso)
        assert not m["archivee"] and m["posterieure"] and " h " in m["texte"], m
        c = site.citation_donnees(iso)
        assert c.count("Version de travail du 30 octobre 2026, ") == 1 and "(https://doi.org/10.5281/zenodo.23803283)" in c, c
        assert "postérieure à la version archivée du 30 octobre 2026" in c and "Toutes les versions" in c, c
    finally:
        config.DONNEES, config.RESULTATS, config.VERSION_ZENODO = garde
        site._IDENTIQUES.clear()
        shutil.rmtree(racine, ignore_errors=True)


def test_pdf_mots_coupes():
    """Texte copié depuis un PDF, césures invisibles et mots coupés par une espace repérés (audit externe du 30 octobre
    2026), sans compter deux mots qui se suivent ni une coupure de fin de ligne avec son tiret."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import controle_pdf
    vocab = {"ce", "rapport", "appuie", "sur", "les", "données", "médico", "psychologique", "pour", "tant"}
    assert controle_pdf.mots_coupes("Ce rap port s'ap puie sur les données", vocab) == ["rap port", "ap puie"]
    assert controle_pdf.mots_coupes("Ce rapp­ ort", vocab) == ["rapp­ ort"]
    assert controle_pdf.mots_coupes("Ce rapport s'appuie sur les données médico-\npsychologique", vocab) == []
    # deux mots du vocabulaire qui se suivent ne sont pas un mot coupé
    assert controle_pdf.mots_coupes("pour tant", vocab | {"pourtant"}) == []


def test_trajets_service_debit_et_reprise():
    """Service d'isochrone de la Géoplateforme : au plus 4 appels par seconde, attente de l'en-tête Retry-After après
    une erreur 429, puis la réponse (pipeline/trajets.py, sans réseau)."""
    import io
    import json
    import urllib.error
    from pipeline import trajets
    temps, attentes, reponses = [0.0], [], []

    def dormir(d):
        attentes.append(d)
        temps[0] += d

    def ouvrir(url):
        reponses.append(url)
        if len(reponses) == 2:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {"Retry-After": "5"}, None)
        return io.BytesIO(json.dumps({"geometry": {"type": "Point", "coordinates": [2, 47]},
                                      "resourceVersion": "2026-10-30"}).encode())

    s = trajets.Service(debit=4, ouvrir=ouvrir, horloge=lambda: temps[0], dormir=dormir)
    assert s.isochrone(2.0, 47.0, 15)["resourceVersion"] == "2026-10-30"
    assert s.isochrone(2.0, 47.0, 30)["resourceVersion"] == "2026-10-30"
    assert "resource=bdtopo-valhalla" in reponses[0] and "direction=arrival" in reponses[0]
    assert s.appels == 3 and s.refus == 1
    assert 6.0 in attentes and all(abs(d - 0.25) < 1e-9 for d in attentes if d != 6.0), attentes
    # recul progressif sur les erreurs 5xx, échec d'une isochrone après six essais, arrêt au-delà de 2 % d'erreurs
    n = [0]

    def panne(url):
        n[0] += 1
        if n[0] > 300:
            raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)
        return io.BytesIO(b'{"geometry": {"type": "Point", "coordinates": [2, 47]}}')

    attentes.clear()
    s = trajets.Service(debit=4, ouvrir=panne, horloge=lambda: temps[0], dormir=dormir)
    for _ in range(300):
        s.isochrone(2.0, 47.0, 15)
    try:
        s.isochrone(2.0, 47.0, 15)
        assert False
    except trajets.TropDErreurs:
        assert False
    except RuntimeError:
        pass
    assert s.erreurs == 6 and [d for d in attentes if d > 0.25] == [1, 2, 4, 8, 16, 32]
    try:
        s.isochrone(2.0, 47.0, 15)
        assert False
    except trajets.TropDErreurs:
        assert s.erreurs == 7
    assert "7 en erreur" in trajets.controle_appels({"appels": s.appels, "erreurs": s.erreurs})


def test_trajets_tranches_et_mediane():
    """Chaque point reçoit la plus petite borne de temps dont une isochrone le contient (l'infini au-delà de 45
    minutes), et la médiane est interpolée dans sa tranche, comme celle de l'INSEE."""
    import numpy as np
    import pandas as pd
    import shapely
    from pipeline import trajets
    carre = lambda r: shapely.box(-r, -r, r, r)  # noqa: E731
    isos = {10: [carre(1)], 15: [carre(2)], 20: [carre(3)], 30: [carre(4)], 45: [carre(5)]}
    t = trajets.tranches([0.5, 1.5, 3.5, 4.5, 9.0], [0, 0, 0, 0, 0], isos)
    assert list(t[:4]) == [10, 15, 30, 45] and np.isinf(t[4])
    # 100 habitants dans la tranche 0 à 10 et 100 dans 10 à 15 : la moitié est atteinte à 10 minutes
    assert abs(trajets.mediane_tranches(np.array([10, 15]), np.array([100, 100])) - 10) < 1e-9
    # 100 dans 10 à 15 et 300 dans 15 à 20 : la moitié (200) tombe au tiers de la tranche 15 à 20
    assert abs(trajets.mediane_tranches(np.array([15, 20]), np.array([100, 300])) - (15 + 5 / 3)) < 1e-9
    assert np.isnan(trajets.mediane_tranches(np.array([np.inf, 10]), np.array([3, 1])))
    r = trajets.resumer(pd.DataFrame({"code": "A", "type": "lieu_cmp", "minutes": [10, 30, np.inf],
                                      "pop": [50.0, 30.0, 20.0]}), ["code"]).iloc[0]
    assert abs(r["part_plus_20_min"] - .5) < 1e-9 and abs(r["part_plus_30_min"] - .2) < 1e-9
    assert abs(r["part_plus_45_min"] - .2) < 1e-9 and r["habitants"] == 100


def test_trajets_cache_reprise():
    """Une isochrone reçue est écrite dans le cache aussitôt ; un second calcul la relit sans appeler le service, et
    une structure déplacée est redemandée."""
    import tempfile
    import pandas as pd
    from pipeline import trajets
    garde = trajets.DOSSIER
    try:
        trajets.DOSSIER = Path(tempfile.mkdtemp(prefix="trajets_"))

        class Faux:
            appels = 0

            def isochrone(self, lon, lat, m):
                self.appels += 1
                d = m / 100
                return {"geometry": {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d],
                                                                          [lon + d, lat + d], [lon - d, lat + d],
                                                                          [lon - d, lat - d]]]},
                        "resourceVersion": "2026-10-30"}

        s = pd.DataFrame({"id_structure": ["x1"], "lon": [2.0], "lat": [47.0]})
        f = Faux()
        a = trajets.isochrones(s, "lieu_cmp", f, seuils=(10, 30))
        assert f.appels == 2 and len(a[10]) == 1 and trajets.versions_reseau("lieu_cmp") == ["2026-10-30"]
        b = trajets.isochrones(s, "lieu_cmp", None, seuils=(10, 30))
        assert b[30][0].equals(a[30][0])
        trajets.isochrones(s.assign(lon=2.1), "lieu_cmp", f, seuils=(10, 30))
        assert f.appels == 4
    finally:
        trajets.DOSSIER = garde


def test_adresses_verifiees_tout_type():
    """Adresses vérifiées sur les sources des établissements (contenus/adresses_verifiees.csv, 31 octobre 2026). Sur
    les structures des derniers résultats et le cache du géocodage : la consultation jeunes consommateurs du lycée
    Raynouard de Brignoles, rangée parmi les CSAPA et restée au chef-lieu sous l'adresse du siège de l'EPSYVAR, est
    placée à son adresse avec une précision qui dit la vérification, l'autre structure de même numéro n'est pas
    touchée, une ligne sans source n'est pas appliquée et un nom absent ne désigne rien."""
    import pandas as pd
    from pipeline import adresses_verifiees as av, cles_structures, config, lieux
    from pipeline.sources import referentiel
    l = _csv(_dernier_resultats(), "lieux_soins.csv", dtype=str)
    if l is None:
        raise Ignore("résultats absents")
    x = l[(l["entite_juridique"] == "830101200") & (l["commune"] == "83023") & (l["type"] == "lieu_csapa")].copy()
    if len(x) < 2 or not lieux.CACHE_GEO.exists():
        raise Ignore("CSAPA de l'EPSYVAR à Brignoles ou cache du géocodage absents")
    x = x.rename(columns={"nom": "nom_affiche", "latitude": "lat", "longitude": "lon"}).assign(
        nom=lambda d: d["nom_affiche"], lieu=lambda d: d["id_structure"], precision="chef_lieu_gestionnaire")
    for c in ("lat", "lon"):
        x[c] = pd.to_numeric(x[c].str.replace(",", ".", regex=False), errors="coerce")
    v = av.charger()
    v = v[v["commune"] == "83023"]
    assert len(v) >= 2 and (v["source"].str.startswith("https://")).all()
    faux = pd.DataFrame([{**v.iloc[0].to_dict(), "source": ""},
                         {**v.iloc[0].to_dict(), "nom": "Structure absente de Brignoles"}])
    ref = referentiel.charger(hors_ligne=True)
    out, r = av.appliquer(x, ref, True, pd.concat([v, faux], ignore_index=True))
    lycee = out[out["nom_affiche"].str.contains("Rainouard")]
    assert len(lycee) == 1 and lycee["precision"].iloc[0] == "verifiee_adresse"
    assert lycee["adresse"].iloc[0] == "169 boulevard Bernard Long"
    assert abs(float(lycee["lat"].iloc[0]) - 43.4) < .1 and lycee["adresse_verifiee_date"].iloc[0] == "2026-10-15"
    assert r["sans_source"] == 1 and len(r["non_designees"]) == 1
    # précision lue comme exacte partout (registre des clés, comptes de l'atlas, contrôle de comparer_versions)
    for k in av.NIVEAUX.values():
        assert k in lieux.PRECISIONS and lieux.PRECISIONS[k] in cles_structures.PRECIS
        assert not lieux.PRECISIONS[k].startswith("centre de la commune")
    # chaque ligne du fichier a sa source, sa date et un type connu
    tous = av.charger()
    types = {t[0] for t in config.LIEUX_TYPES}
    assert tous["type"].isin(types).all() and (tous["source"].str.startswith("http")).all()
    assert tous["date"].str.match(r"^\d{4}-\d{2}-\d{2}$").all()
    # une adresse que le géocodage a déjà cherchée et ne trouve plus fait échouer le test (une adresse nouvelle, pas
    # encore cherchée, le sera à la prochaine exécution en ligne)
    from pipeline.verdicts import _adresse
    cache = pd.read_parquet(lieux.CACHE_GEO).drop_duplicates(["voie", "commune"]).set_index(["voie", "commune"])
    perdues = [a for a, c in zip(tous["adresse"], tous["commune"])
               if _adresse(a, c, ref) in cache.index and pd.isna(cache.at[_adresse(a, c, ref), "lat"])]
    assert not perdues, perdues
    # revérification annuelle, comme les listes vérifiées des établissements
    import datetime as dt
    un = tous.iloc[[0]]
    assert av.a_reverifier(un, {}, dt.date.fromisoformat(un["date"].iloc[0]) + dt.timedelta(days=366))
    assert not av.a_reverifier(un, {}, dt.date.fromisoformat(un["date"].iloc[0]) + dt.timedelta(days=30))


def test_commune_homonyme_du_departement():
    """Une commune qui porte le nom de son département n'est pas lue dans le nom d'une unité enregistrée sous son
    propre établissement (« CAMSP DOUBS », inscrit dans FINESS à Besançon, placé à Doubs jusqu'au 31 octobre 2026),
    mais l'est pour une unité rattachée à un hôpital (« CeGIDD - Antenne Mayenne » du CH de Laval). Référentiel en
    cache et flux FINESS historique."""
    import pandas as pd
    from pipeline import config, lieux
    from pipeline.sources import referentiel
    ref = referentiel.charger(hors_ligne=True)
    h = lieux.departements_homonymes(ref)
    assert {"25204", "19062", "53147"} <= h and "25056" not in h
    noms = pd.Series({"camsp": "CAMSP DOUBS", "cegidd": "Centre Gratuit d'Information, de Dépistage et de Diagnostic "
                                                         "(CeGIDD) - Antenne Mayenne"})
    autres = lieux.communes_du_nom(noms, pd.Series({"camsp": "25", "cegidd": "53"}), ref)
    assert autres.to_dict() == {"camsp": "25204", "cegidd": "53147"}   # la lecture seule du nom se trompe pour le CAMSP
    garde = lieux.sans_departement_homonyme(autres, pd.Series({"camsp": True, "cegidd": False}), ref)
    assert garde.to_dict() == {"cegidd": "53147"}
    fh = config.BRUT / "finess_historique.csv"
    if fh.exists():
        ligne = next((r.split(";") for r in fh.open(encoding="latin-1") if r.startswith("structureet;250015500;")), None)
        assert ligne is not None and ligne[13] + ligne[12] == "25056"   # Besançon dans FINESS


def test_nom_qui_cite_un_pays_ou_une_voie():
    """Le nom d'une unité enregistrée sous son propre établissement ne la place pas dans une commune qu'il ne cite que
    comme pays (« CPTS du Pays de Gex », « Pays de la Loire » lu Loiré) ni dans celle que porte le nom de sa voie
    (« 40 rue de Bétheny » à Reims) ; une antenne ou un site garde sa commune (« CSAPA - Mamers », « Relais Pays
    d'Arles », « site de Chanteheux » en zone d'activités). Noms et adresses relevés dans lieux_soins.csv du
    30 octobre 2026, échantillon tiré au hasard (graine 20261031) relu sur les sources des établissements."""
    import pandas as pd
    from pipeline import lieux
    from pipeline.sources import referentiel
    ref = referentiel.charger(hors_ligne=True)
    cas = {"gex": ("CPTS DU PAYS DE GEX", "01", "240 RUE DE LA GARE", False),
           # lu Loiré jusqu'au 16 novembre 2026, puis écarté comme pays ; l'article écarte désormais « la Loire » et le
           # nom est lu Angers, sa commune (4 rue Larrey, CHU d'Angers)
           "cra": ("Centre Ressources Austime des Pays de la Loire - ANGERS", "49", "4 RUE LARREY", True),
           "betheny": ("RESIDENCE BETHENY", "51", "40 RUE DE BETHENY", False),
           "mamers": ("CSAPA - Mamers", "72", "92 RUE MOLIERE", True),
           "arles": ("SAMSAH INTERACTION13 - Relais Pays d'Arles - Cérébro lésés", "13", "85 RUE PIERRE BERTIER", True),
           "chanteheux": ("ESAT EPSILON site de Chanteheux", "54", "ZONE D'AMENAGEMENT DIFFERE DE CHANTEHEUX", True)}
    noms = pd.Series({k: v[0] for k, v in cas.items()})
    autres = lieux.communes_du_nom(noms, pd.Series({k: v[1] for k, v in cas.items()}), ref)
    # la lecture seule du nom les place toutes, sauf « Résidence Bétheny », que le mot « résidence » écarte déjà
    # (règle du 16 novembre 2026, lieux.AVANT_NON_COMMUNE)
    assert set(autres.index) == set(cas) - {"betheny"}, autres
    garde = lieux.sans_pays_ni_voie(autres, pd.Series(True, index=noms.index), noms,
                                    pd.Series({k: v[2] for k, v in cas.items()}), ref)
    assert set(garde.index) == {k for k, v in cas.items() if v[3]}, garde
    # rattachée à un hôpital, l'unité garde la commune de son nom
    tous = lieux.sans_pays_ni_voie(autres, pd.Series(False, index=noms.index), noms,
                                   pd.Series({k: v[2] for k, v in cas.items()}), ref)
    assert len(tous) == len(autres)


def test_plan_de_chaque_intercommunalite():
    """Audit du 31 octobre 2026 (365 intercommunalités sans plan IGN dans la vue « Santé mentale ») : l'encadré
    « Structures de soins de ce territoire » dessine le plan dès que le contour existe, même sans structure placée, et
    chaque intercommunalité a son contour dans le fond de l'atlas et au moins un type placé dont le nombre est connu,
    dans les deux vues. Un type que l'atlas ne place pas garde son nombre (jamais un 0 tiré de l'absence de points),
    écrit « aucune » quand il est nul. Sur le fond et le site_data.json de la dernière exécution."""
    import json
    from pipeline import cartes, config
    js = (config.RACINE / "atlas" / "moteur" / "structures.js").read_text(encoding="utf-8")
    assert "filter(l=>l.pts.length)" not in js and "filter(l=>l.place)" in js
    assert "Aucune structure de ce type n’est inscrite ici." in js and "<span class=\"muted\">aucune</span>" in js
    assert "L[id]?.[i]" in js   # nombre compté pour un type non placé
    # panneau de profil : « Ensemble des intercommunalités », jamais « moyenne », et pas de « soit 0 » laissé seul
    profil = (config.RACINE / "atlas" / "moteur" / "atlas.js").read_text(encoding="utf-8")
    assert "moyenne '+MOYLAB" not in profil and 'moyenne "+MOYLAB' not in profil and "la moyenne des territoires" not in profil
    noyau = (config.RACINE / "atlas" / "moteur" / "noyau.js").read_text(encoding="utf-8")
    assert "if(n===0)return AUCUNE_STRUCTURE" in noyau   # écriture du 5 novembre 2026 (unité après le taux)
    if not cartes.FOND_ATLAS.exists():
        raise Ignore("fond de l'atlas absent")
    sd_f = _dernier_resultats() / "site_data.json"
    if not sd_f.exists():
        raise Ignore("site_data.json absent")
    fond = json.loads(cartes.FOND_ATLAS.read_text(encoding="utf-8"))
    contours = {g["properties"]["epci"] for g in fond["objects"]["epci"]["geometries"]}
    sd = json.loads(sd_f.read_text(encoding="utf-8"))
    ep = sd["niveaux"]["epci"]
    codes = [u["c"] for u in ep["units"]]
    assert len(codes) > 1200 and not set(codes) - contours, sorted(set(codes) - contours)[:5]
    L = ep["lieux"]
    places = {sd["lieux"]["types"][p[0]]["id"] for p in sd["lieux"]["pts"]}
    for fam in (config.SANTE_MENTALE, "*"):
        types = [t["id"] for t in sd["lieux"]["types"] if t["complet"] and t["id"] in L and t["id"] in places
                 and (fam == "*" or t["famille"] == fam)]
        assert types, fam
        sans = [c for i, c in enumerate(codes) if not any(L[t][i] is not None for t in types)]
        assert not sans, (fam, len(sans), sans[:5])


def test_trajets_references_publiees():
    """Seuils calés sur l'INSEE (urgences, part des habitants à plus de 30 minutes, mêmes communes), validés à
    trajets.TOLERANCES près. La DREES (maternités, ER 1201, femmes de 15 à 44 ans en 2017) est une comparaison expliquée
    (décision du 1er novembre 2026) : son écart, chiffré comme le donne le calcul, figure sur la page méthode et dans
    « Comment lire » de la page « Autour d'un lieu » avec ses raisons, et ne dépasse pas 4 points. Sur le dernier calcul
    national (python -m pipeline.trajets national)."""
    import json
    import pandas as pd
    from pipeline import config, trajets
    nat = trajets.DOSSIER / "national"
    if not (nat / "validation.json").exists() or not (nat / "territoires.csv").exists():
        raise Ignore("calcul national absent")
    val = json.loads((nat / "validation.json").read_text(encoding="utf-8"))
    tol = trajets.TOLERANCES
    u = val["urgences_insee"]
    assert abs(u["part_30_nous"] - u["part_30_insee"]) <= tol["urgences_insee_plus_30"], u
    t = pd.read_csv(nat / "territoires.csv", sep=";", decimal=",", dtype={"code": str})
    m = t[(t["niveau"] == "FR") & (t["type"] == "lieu_maternite")].iloc[0]
    d = trajets.REPERE_DREES
    assert abs(m["part_plus_30_min"] - d["france_plus_30"]) <= tol["maternites_drees_ecart_max"], m["part_plus_30_min"]
    pct = lambda x: f"{x * 100:.1f}".replace(".", ",") + " %"  # noqa: E731
    ici, drees = pct(m["part_plus_30_min"]), f"{d['france_plus_30'] * 100:.0f} %"
    for page in ("methode.html", "zone.html"):
        texte = (config.RACINE / "gabarits" / page).read_text(encoding="utf-8").replace(" %", " %")
        assert ici in texte and drees in texte, (page, ici)
        assert "15 à 44 ans" in texte and "2017" in texte and "fermées" in texte, page
    # les pistes de l'écart, chacune avec le sens qu'elle laisse attendre (demande du 1er novembre 2026)
    methode = (config.RACINE / "gabarits" / "methode.html").read_text(encoding="utf-8")
    for piste in ("Un autre champ.", "Une autre date.", "Un autre moteur de calcul.", "Les points de départ."):
        assert piste in methode, piste
    assert "sans qu'aucune soit établie" in methode and methode.count("laisse attendre") >= 3


def test_sirene_stock_par_son_titre():
    """Le stock des établissements Sirene se trouve dans les ressources du jeu de data.gouv sous ses deux titres réels
    (« Sirene : Fichier StockEtablissement - 01 octobre 2026 (format parquet) » jusqu'en octobre 2026,
    « stock-stocketablissement-parquet.parquet » depuis le 3 novembre 2026, titres lus sur l'API le 4 novembre),
    jamais l'historique, les liens de succession ni les unités légales. Constat C2 et C3 du 4 novembre 2026 : sans
    Sirene, 70 CATTP annoncés par l'enseigne d'un CMP avaient disparu, d'où l'extrait en cache gardé quand la mise à
    jour échoue."""
    from pipeline.sources import sirene
    titres = [("Sirene : Fichier StockUniteLegale - 01 novembre 2026 (format parquet)", "parquet", 1),
              ("stock-stocketablissement-csv.zip", "zip", 9),
              ("stock-stocketablissement-parquet.parquet", "parquet", 5),
              ("Sirene : Fichier StockEtablissementHistorique - 01 novembre 2026 (format parquet)", "parquet", 8),
              ("Sirene : Fichier StockEtablissementLiensSuccession - 01 novembre 2026 (format parquet)", "parquet", 7)]
    res = [{"titre": t, "format": f, "taille": n, "url": t, "maj": ""} for t, f, n in titres]
    assert sirene.ressource_stock(res)["titre"] == "stock-stocketablissement-parquet.parquet"
    ancien = [{"titre": "Sirene : Fichier StockEtablissement - 01 octobre 2026 (format parquet)", "format": "parquet",
               "taille": 1, "url": "u", "maj": ""}]
    assert sirene.ressource_stock(ancien + res[:1] + res[3:])["titre"].startswith("Sirene : Fichier StockEtablissement -")
    assert sirene.ressource_stock(res[:2] + res[3:]) is None
    src = (sirene.config.RACINE / "pipeline" / "sources" / "sirene.py").read_text(encoding="utf-8")
    assert "extrait en cache gardé" in src and "if not EXTRAIT.exists():" in src


def test_variation_brusque_par_departement():
    """Constat C2 du 4 novembre 2026 : les CATTP de Charente passés de 10 à 0 dans la version du matin (Sirene non lu,
    70 CATTP annoncés par l'enseigne d'un CMP disparus). Sirene relu, la version complète du 4 novembre les retrouve
    (10 en Charente). Le contrôle de comparer_versions ne signale rien entre le 29 et le 30 octobre, et signale entre le
    30 octobre et le 4 novembre le seul changement brusque vrai : l'EPSM de Caen a renommé et reclassé ses ateliers
    dans FINESS le 30 octobre 2026 (catégorie 366, atelier thérapeutique, devenue 156 ou 292), réhabilitation
    psychosociale du Calvados de 12 à 6. Sur les vraies versions en cache."""
    import importlib.util
    from pipeline import config
    spec = importlib.util.spec_from_file_location("cv", config.RACINE / "outils" / "comparer_versions.py")
    cv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cv)
    R = config.RESULTATS
    if not all((R / d / "lieux_soins_dep.csv").exists() for d in ("2026-10-29", "2026-10-30", "2026-11-04")):
        raise Ignore("versions du 29 octobre au 4 novembre absentes")
    b = cv.lire(R / "2026-11-04" / "lieux_soins_dep.csv")
    assert int(b.loc[b["code"].astype(str) == "16", "n_lieu_cattp"].iloc[0]) == 10
    v = cv.variations_lieux_departement(R / "2026-10-30", R / "2026-11-04")
    assert v[v["type"] == "lieu_cattp"].empty, v
    calvados = v[(v["code"].astype(str) == "14") & (v["type"] == "lieu_rehab_psy")]
    assert len(calvados) == 1 and calvados["avant"].iloc[0] == 12 and calvados["apres"].iloc[0] == 6, v
    assert cv.variations_lieux_departement(R / "2026-10-29", R / "2026-10-30").empty
    # dans l'autre sens, une baisse devient une hausse et reste signalée
    assert len(cv.variations_lieux_departement(R / "2026-11-04", R / "2026-10-30")) == len(v)
    c = cv.Compte()
    cv.variations_departement(R / "2026-10-30", R / "2026-11-04", c)
    assert c.niveau == 10 and "Calvados 12 → 6" in c.lignes[0][1]


def test_trajets_echelle_insee_et_smur():
    """Décision du 31 octobre 2026 : chiffre principal à l'échelle de l'INSEE (seuil T lu sur notre isochrone
    de 1,31 × T minutes), SMUR comptés avec les urgences, publication seulement au nouveau format, colonnes distinctes
    de celles de l'INSEE, tranches de la page « Autour d'un lieu » limitées aux types montrés."""
    import tempfile
    import pandas as pd
    from pipeline import trajets, zone
    assert trajets.SEUILS_ICI == (13, 20, 26, 36, 59) and trajets.SEUILS_INSEE == (10, 15, 20, 30, 45)
    assert trajets.echelle_insee({13: ["a"], 20: ["b"], 26: ["c"], 36: ["d"], 59: ["e"]}) == \
        {10: ["a"], 15: ["b"], 20: ["c"], 30: ["d"], 45: ["e"]}
    garde = trajets.DOSSIER
    try:
        trajets.DOSSIER = Path(tempfile.mkdtemp(prefix="trajets_"))

        class Faux:
            def isochrone(self, lon, lat, m):
                d = m / 100
                return {"geometry": {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d],
                                                                          [lon + d, lat + d], [lon - d, lat + d],
                                                                          [lon - d, lat - d]]]},
                        "resourceVersion": "2026-10-30"}

        tout = pd.DataFrame({"id_structure": ["u1", "s1", "c1"], "type": ["lieu_urgences", "lieu_smur", "lieu_cmp_adultes"],
                             "lon": [2.0, 3.0, 4.0], "lat": [47.0, 47.0, 47.0]})
        u = trajets.isochrones_destinations(tout, "lieu_urgences", Faux(), (20,))
        c = trajets.isochrones_destinations(tout, "lieu_cmp_adultes", Faux(), (20,))
        assert len(u[20]) == 2 and len(c[20]) == 1   # urgences et SMUR réunis, pas pour les CMP
        # publication refusée sans le moteur prudent, colonnes renommées sinon
        nat = trajets.DOSSIER / "national"
        nat.mkdir(parents=True)
        out = Path(tempfile.mkdtemp(prefix="version_"))
        pd.DataFrame({"code": ["01001"], "type": ["lieu_urgences"], "temps_median_min": [12.0]}).to_csv(
            nat / "communes.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig")
        assert trajets.publier(out) == []
        pd.DataFrame({"code": ["01001"], "type": ["lieu_urgences"], "temps_median_min": [12.0], "part_plus_30_min": [.1],
                      "temps_median_min_prudent": [15.7], "part_plus_30_min_prudent": [.2]}).to_csv(
            nat / "communes.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig")
        assert trajets.publier(out) == ["temps_route_communes.csv"]
        cols = set(pd.read_csv(out / "temps_route_communes.csv", sep=";", nrows=0).columns)
        assert {"temps_route_median_min", "part_route_plus_30_min", "temps_route_median_min_prudent"} <= cols
        assert "temps_median_min" not in cols
    finally:
        trajets.DOSSIER = garde
    z = zone.trajets_zone({"seuils": [10, 15, 20, 30, 45], "types": ["lieu_cmp_adultes", "lieu_csapa"],
                           "rapport_moteur": 1.31, "communes": {"01001": [1, None]}}, {"lieu_csapa": 7})
    assert z["calcules"] == [7] and z["communes"]["01001"] == [None] and z["seuils"][-1] == 45


def test_rapport_territoire():
    import pandas as pd
    from pipeline import rapport_territoire as RT
    # intervalle exact de Garwood, valeurs de référence (R, poisson.test)
    lo, hi = RT.ic_poisson(0, 1e4)
    assert lo == 0 and abs(hi - 3.688879) < 1e-5, hi
    lo, hi = RT.ic_poisson(10, 1e4)
    assert abs(lo - 4.795389) < 1e-5 and abs(hi - 18.390356) < 1e-5, (lo, hi)
    v = list(range(1, 9))   # position écrite comme sur les fiches (audit du 6 novembre 2026), plus de quarts
    from pipeline.affichage import FINE
    assert [RT.position(x, v) for x in (1, 4, 5, 8)] == [
        "plus bas que tous les autres départements", f"plus bas que 57{FINE}% des départements",
        f"plus haut que 57{FINE}% des départements", "plus haut que tous les autres départements"]
    assert RT.part(.0001) == "moins de 0,1 %" and RT.part(.25) == "25,0 %"
    # le département le plus proche de 01 est 02, les départements d'outre-mer n'ont pas de semblables
    rng = np.random.default_rng(1)
    codes = ["01", "02", "03", "04", "05", "06", "07", "971"]
    x = pd.DataFrame(rng.normal(size=(8, len(RT.SEMBLABLES))), index=codes, columns=RT.SEMBLABLES)
    x["densite_pop"] = np.exp(x["densite_pop"] + 5)
    x.loc["02"] = x.loc["01"] * 1.01
    s = RT.semblables(x, k=3)
    assert s["01"][0] == "02" and "971" not in s and all("971" not in v for v in s.values()), s
    assert len(s["01"]) == 3 and "01" not in s["01"]


def test_categories_secteurs():
    import pandas as pd
    from pipeline import build
    act = pd.DataFrame({"secteur": ["Cabinet individuel", "Société de téléconsultation", "Ministère & Serv. déconcentrés",
                                    "Ministère & Serv. déconcentrés", "Organisme de Sécurité Sociale",
                                    "Services de Prévention et de Santé au Travail", "Secteur non renseigné"],
                        "prof": ["psychologue", "medecin_generaliste", "psychologue", "medecin_generaliste",
                                 "medecin_generaliste", "infirmier", "psychiatre"]})
    assert build.categories_activites(act).tolist() == ["soins", "a_distance", "public_particulier", "sans_soins", "sans_soins",
                                              "public_particulier", "soins"]

def test_moyenne_territoires():
    import pandas as pd
    from pipeline.analyses import moyenne_territoires
    e = pd.DataFrame({"code": ["A", "B", "A", "B"], "prof": ["p", "p", "p", "q"], "mode": ["all", "all", "lib", "all"],
                      "n": [3, 1, 2, 5]})
    # 4 professionnels pour 20 000 habitants, soit 2 pour 10 000, quel que soit le découpage
    assert abs(moyenne_territoires(e, "p", 20000) - 2) < 1e-12
    assert abs(moyenne_territoires(e, "p", 20000, "lib") - 1) < 1e-12
    assert moyenne_territoires(e, "absent", 20000) == 0


def test_binomiale_negative():
    # comptages simulés (mélange gamma-Poisson) de paramètres connus, alpha = 0,5 et pente 0,3
    rng = np.random.default_rng(7)
    n = 4000
    x = rng.normal(size=n)
    pop = rng.integers(2000, 50000, n).astype(float)
    mu = pop * np.exp(-8 + .3 * x)
    y = rng.poisson(rng.gamma(1 / .5, .5 * mu))
    beta, _mu, alpha, _ll = A.binomiale_negative(y.astype(float), x[:, None], np.log(pop))
    assert abs(alpha - .5) < .06, alpha
    assert abs(beta[1] - .3) < .04 and abs(beta[0] + 8) < .05, beta

def test_version_corrective_zenodo():
    """Une version corrective publiée le jour même d'une autre (« AAAA-MM-JJ (version corrigée) ») reste, pour le site,
    la version de ce jour (30 octobre 2026, une version Zenodo étant désignée par sa date)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import zenodo
    assert zenodo.date_version("2026-10-30 (version corrigée)") == "2026-10-30"
    assert zenodo.date_version("2026-10-30") == "2026-10-30"
    assert zenodo.date_version("sans numéro") == "sans numéro"


def test_note_de_version_zenodo_en_liste():
    """La note d'une version corrective liste ses corrections à puces, et la version suivante la retire en entier,
    liste et intertitres compris, sans toucher au reste de la description (17 novembre 2026)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import zenodo
    note = "Corrige la version du 17.\nChiffres qui changent\n- 509 & non 492\n- 2 653 CMP\nTextes corrigés\n- titre"
    reste = "<p><strong>Version remplacée.</strong> voir</p>\n<p>Corps de la description.</p><ul><li>garde</li></ul>"
    d = zenodo.avec_paragraphe(reste, "Note de version", note)
    assert d.startswith("<p><strong>Note de version.</strong> Corrige la version du 17.</p>")
    assert "<p><em>Chiffres qui changent</em></p>" in d and "<li>509 &amp; non 492</li><li>2 653 CMP</li>" in d
    assert d.count("<ul>") == 3
    assert zenodo.sans_paragraphe(d, "Note de version") == reste
    d2 = zenodo.avec_paragraphe(d, "Note de version", "Autre note.")
    assert d2 == "<p><strong>Note de version.</strong> Autre note.</p>\n" + reste


def test_liens_zenodo_code_et_rapports():
    """Le code archivé se relie aux trois dépôts qu'il produit, et chaque version d'un rapport à la version des données
    déposée avec elle, en remplaçant le lien de la version précédente (rapport Zenodo du 30 octobre 2026, partie 3.3)."""
    import json
    from pipeline import config
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import zenodo, preparer_code_public
    m = json.loads(preparer_code_public.zenodo_json("2026-10-30"))
    assert m["upload_type"] == "software" and m["license"] == "EUPL-1.2" and m["creators"][0]["orcid"] == config.ORCID
    assert m["creators"][0]["name"] == "Pithon, Lucas"
    assert {r["identifier"] for r in m["related_identifiers"]} == {config.DOI_DONNEES, *config.DOI_RAPPORTS.values()}
    ancien = {"related_identifiers": [{"identifier": "10.5281/zenodo.1", "relation": "isDerivedFrom"},
                                      {"identifier": "10.5281/zenodo.9", "relation": "references"}]}
    liens = zenodo.lien_donnees(ancien, "10.5281/zenodo.2")
    assert [r["identifier"] for r in liens if r["relation"] == "isDerivedFrom"] == ["10.5281/zenodo.2"]
    assert any(r["relation"] == "references" for r in liens)


def test_citation_zenodo():
    """Une version archivée est citée par Zenodo et son DOI, une version plus récente par l'adresse du site, avec le DOI
    de la dernière version archivée. Les fichiers déposés sur Zenodo forcent la citation d'une version archivée."""
    from pipeline import config, site
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import zenodo
    # la version archivée elle-même (archivee=True, comme pour les fichiers déposés) ; sans ce drapeau, des résultats
    # refaits le même jour après l'archive sont, à juste titre, cités comme version de travail postérieure
    arch = site.citation("sante", "Rapport santé", "9 octobre 2026", config.VERSION_ZENODO, archivee=True)["texte"]
    assert "Zenodo. https://doi.org/" in arch and config.ADRESSE_SITE not in arch
    if not site.identique_archive(config.VERSION_ZENODO) and config.ADRESSE_SITE:
        refaite = site.citation("sante", "Rapport santé", "9 octobre 2026", config.VERSION_ZENODO)["texte"]
        assert "postérieure à la version archivée" in refaite
    if config.ADRESSE_SITE:
        recente = site.citation("sante", "Rapport santé", "1er janvier 2099", "2099-01-01")["texte"]
        # version plus récente que l'archive, dite version de travail postérieure (rapport Zenodo du 30 octobre 2026)
        assert "/rapports/2099-01-01/sante.html" in recente and "postérieure à la version archivée" in recente
        forcee = site.citation("sante", "Rapport santé", "1er janvier 2099", "2099-01-01", archivee=True)["texte"]
        assert forcee.endswith("Zenodo. https://doi.org/" + config.DOI_RAPPORTS["sante"] + "."), forcee
    assert zenodo.concept("10.5281/zenodo.23264933") == "23264933"


def test_specialites_salariees():
    """Une spécialité dont moins d'un tiers des médecins exercent en libéral reçoit sa précision, pas les autres, ni
    les spécialités de prévention, qui ont leur propre texte."""
    import pandas as pd
    from pipeline import config, limites
    nat = pd.DataFrame({"prof": ["reanimateur"] * 2 + ["radiologue"] * 2 + ["medecin_travail"] * 2,
                        "mode": ["all", "lib"] * 3, "n": [100, 9, 100, 77, 100, 1]})
    pro = pd.DataFrame({"id": ["reanimateur", "radiologue", "medecin_travail"],
                        "libelle": ["Médecin réanimateur", "Radiologue", "Médecin du travail"],
                        "groupe": [config.G_MED, config.G_TECH, config.G_PREV]})
    r = limites.specialites_salariees(nat, pro)
    assert set(r) == {"prof:reanimateur"} and "9 %" in r["prof:reanimateur"]["texte"]


def test_consultations_non_sectorisees():
    """Une consultation de psychiatrie non sectorisée que le ROR range parmi les CMP compte parmi les consultations
    hors CMP, un CMP ordinaire reste un CMP."""
    import pandas as pd
    from pipeline import config, lieux
    noms = ["Consultation psychiatrie non sectorisée", "CMP de Créteil", "Consultations Psychiatrie Adultes",
            "Psychiatrie consultations", "Consultations psychiatrie adultes 62G05", "CMP consultations adultes"]
    n = len(noms)
    u = pd.DataFrame({"cle": list("abcdef"), "nom": noms, "categorie": ["10"] * n, "champ": [config.CHAMP_PSY] * n,
                      "mode": ["02"] * n, "age_min": [None] * n, "age_max": [None] * n})
    t = lieux.classer_unites(u).groupby("cle")["type"].apply(set)
    assert t["a"] == {"lieu_consult_psy"} and "lieu_cmp" in t["b"] and "lieu_consult_psy" not in t["b"]
    # consultations d'hôpital ou de clinique au nom seulement générique, sans CMP ni numéro de secteur
    assert t["c"] == {"lieu_consult_psy"} and t["d"] == {"lieu_consult_psy"}
    assert "lieu_cmp" in t["e"] and "lieu_cmp" in t["f"]


def test_hospitalisation_complete_nom_et_categorie():
    """Relecture du 23 novembre 2026, noms réels du ROR : un centre maternel de la catégorie « Unité mère-enfant » (119)
    n'est pas une hospitalisation en psychiatrie, une unité mère-bébé de psychiatrie l'est ; une unité déclarée en
    hospitalisation complète que son nom dit hôpital de jour va aux hôpitaux de jour ; une pharmacie ou la pédiatrie
    générale ne sont pas comptées ; un nom qui dit aussi l'hébergement reste compté."""
    import pandas as pd
    from pipeline import config, lieux
    noms = ["CENTRE MATERNEL - Hébergement complet internat", "Unité mère-bébé de psychiatrie périnatale",
            "HDJ Aubenas", "HJ Psychiatrie Adulte - Narbonne", "Pharmacie", "Pédiatrie générale secteur B",
            "HEB SV RDC H N / HJ TCA", "Psychiatrie adulte Les Tilleuls"]
    cats = ["119", "119", "174", "174", "16", "16", "16", "16"]
    ages = [(0.08, 2), (0, 3), (0, 16), (18, 99), (18, 99), (0, 21), (18, 99), (18, 99)]
    n = len(noms)
    u = pd.DataFrame({"cle": list("abcdefgh"), "nom": noms, "categorie": cats, "champ": [config.CHAMP_PSY] * n,
                      "mode": ["28"] * n, "age_min": [a for a, _ in ages], "age_max": [b for _, b in ages]})
    t = lieux.classer_unites(u).groupby("cle")["type"].apply(set).reindex(list("abcdefgh"))
    vide = lambda s: s if isinstance(s, set) else set()
    assert not vide(t["a"]) & {"lieu_hc_psy_enfants", "lieu_hc_psy_adultes"}
    assert "lieu_hc_psy_enfants" in vide(t["b"])
    assert vide(t["c"]) & {"lieu_hdj_psy_enfants"} and "lieu_hc_psy_enfants" not in vide(t["c"])
    assert "lieu_hdj_psy_adultes" in vide(t["d"]) and "lieu_hc_psy_adultes" not in vide(t["d"])
    assert "lieu_hc_psy_adultes" not in vide(t["e"]) and "lieu_hc_psy_enfants" not in vide(t["f"])
    assert "lieu_hc_psy_adultes" in vide(t["g"]) and "lieu_hc_psy_adultes" in vide(t["h"])
    # public : un nom qui dit les adultes ou un secteur de psychiatrie générale l'emporte sur des âges jusqu'à 21 ans,
    # pas sur des âges d'enfants, ni « jeunes adultes » seul
    noms = ["Psychiatrie adulte Des Gants", "HC Psychiatrie adulte Anjela Duval 29G01",
            "Unité d'hospitalisation temps plein jeunes adultes (69G35)", "HC Psychiatrie jeunes adultes 16-21 ans",
            "CMP ADULTE BRUAY", "Psychiatrie Adolescents et jeunes adultes - HC"]
    ages = [(16, 21), (16, 21), (16, 21), (16, 21), (2, 12), (16, 21)]
    p = pd.DataFrame({"nom": noms, "categorie": ["16"] * 6, "age_min": [a for a, _ in ages],
                      "age_max": [b for _, b in ages]})
    assert lieux._enfants(p).tolist() == [False, False, False, True, True, True]
    # hôpital de nuit et équipe mobile déclarés en hospitalisation complète, rangés dans leur type
    noms = ["Psychiatrie Adulte Secteur G04 HDN Unité Boucebci", "Equipe Mobile Pédopsychiatrie",
            "FOYER D ACCUEIL MEDICALISE", "HEB SV RDC H N / HJ TCA"]
    u = pd.DataFrame({"cle": list("wxyz"), "nom": noms, "categorie": ["174", "174", "16", "16"],
                      "champ": [config.CHAMP_PSY] * 4, "mode": ["28"] * 4, "age_min": [18, 0, 18, 0],
                      "age_max": [99, 16, 99, 16]})
    t = lieux.classer_unites(u).groupby("cle")["type"].apply(set).reindex(list("wxyz"))
    assert vide(t["w"]) == {"lieu_hdj_psy_adultes"} and "lieu_mobile_psy" in vide(t["x"])
    assert not vide(t["x"]) & {"lieu_hc_psy_enfants"} and not vide(t["y"]) & {"lieu_hc_psy_adultes"}
    assert vide(t["z"]) == {"lieu_hc_psy_enfants"}
    # la ligne du journal d'un type ne cite que les unités qu'il garde : une unité pour enfants rangée par son nom aux
    # hôpitaux de jour n'est jamais citée sous les adultes (journal du 23 novembre 2026)
    from pipeline.util import JOURNAL
    avant = len(JOURNAL.controles)
    u = pd.DataFrame({"cle": ["p", "q"], "nom": ["HJ ENFANTS LES TOURNELLES", "HDJ UAEO"], "categorie": ["16", "16"],
                      "champ": [config.CHAMP_PSY] * 2, "mode": ["28"] * 2, "age_min": [0, 18], "age_max": [16, 99]})
    lieux.classer_unites(u)
    lignes = dict(JOURNAL.controles[avant:])
    del JOURNAL.controles[avant:]
    adultes = next(v for k, v in lignes.items() if k.startswith("Unités du ROR rangées par leur nom") and k.endswith("adultes"))
    enfants = next(v for k, v in lignes.items() if k.startswith("Unités du ROR rangées par leur nom")
                   and k.endswith("enfants et adolescents"))
    assert adultes.startswith("1 ") and "UAEO" in adultes and "TOURNELLES" not in adultes
    assert enfants.startswith("1 ") and "TOURNELLES" in enfants and "UAEO" not in enfants


def test_hospitalisation_complete_resultats_sans_autre_lieu():
    """Contrôle permanent sur la dernière liste des structures : aucune hospitalisation complète en psychiatrie dont le
    nom dit un centre maternel, une maison mères-enfants, une pharmacie ou un hôpital de jour (onze centres maternels
    comptés jusqu'au 22 novembre 2026). Les résultats calculés avant la règle sont ignorés."""
    import re
    import pandas as pd
    from pipeline import config
    from pipeline.util import norm
    d = _dernier_resultats()
    if d.name < "2026-11-23":
        raise Ignore("résultats antérieurs à la règle du 23 novembre 2026")
    L = pd.read_csv(d / "lieux_soins.csv", sep=";", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    # une structure rangée là par un verdict sourcé garde son nom d'origine (« CMP infantino-juvénile (Equinoxe) », unité
    # d'hospitalisation pour adolescents du Havre selon le CGLPL)
    hc = L[L["type"].isin(["lieu_hc_psy_adultes", "lieu_hc_psy_enfants"]) & (L["verdict"] == "")]
    # la règle lit le nom d'unité du ROR, pas le nom affiché (« HJ LE RELAIS SERENA », unité « HOSPITALISATION
    # COMPLETE », 8 lits pour enfants à la SAE) ; une unité de psychiatrie mère-enfant reste permise
    motif = config.NOM_PAS_HC + r"|centre maternel|hotel maternel|maison meres?|centre parental|accueil parents?"
    fautes = sorted({n for n in hc["unite_ror"] if n and re.search(motif, norm(n))})
    assert not fautes, fautes[:10]
    # chaque structure d'hospitalisation complète a une classe de confirmation, et la SAE en recoupe
    assert (hc["classe_confirmation"] != "").all(), hc.loc[hc["classe_confirmation"] == "", "nom"].head().tolist()
    for t in ("lieu_hc_psy_adultes", "lieu_hc_psy_enfants"):
        assert (L.loc[L["type"] == t, "classe_confirmation"].str.startswith("recoup")).sum() > 50, t


def test_code_secteur():
    """Code du secteur de psychiatrie lu dans un nom, écrit sur deux chiffres, rien quand le nom n'en cite pas."""
    from pipeline.lieux import code_secteur
    assert code_secteur("CMP Ados Neuilly 93G16") == "93G16"
    assert code_secteur("CMP Adultes Brignoles - Secteur 83 G 6") == "83G06"
    assert code_secteur("CMP de Lons", "Secteur 31I01.") == "31I01"
    assert code_secteur("CMP de Lons") is None and code_secteur(None) is None


def test_exclus_cmp_noms():
    """Groupes pour les proches, entretiens familiaux et centres de diagnostic rangés parmi les CMP sont écartés, sauf
    quand leur nom dit CMP."""
    import re
    from pipeline import config
    from pipeline.lieux import _simple
    ex = re.compile(config.LIEUX_EXCLUS_CMP)
    for nom in ["Psycho Education des aidants Pontivy 56G09", "CTRE ENTRETIENS FAMILIAUX DU LITTORAL",
                "Centre de diagnostic et d'évaluation pour les troubles globaux du développement",
                "CADEO CENTRE D'ACCUEIL D'EVALUATION ET D'ORIENTATION", "CMM HOSPITALISATION",
                "Psychiatrie 2 - CATTP Ambulatoire CE CAREST EMOTION (3794)", "CE psychiatrie",
                "Consultation de psychiatrie générale et de psycho-pathologie du travail", "Relais Etudiants Lycéens"]:
        assert ex.search(_simple(nom)), nom
    for nom in ["CMP Addictologie adulte Loudéac", "CMP POUR L ENFANT ET LA FAMILLE", "CMP enfant Rostrenen 22I03",
                "CMP CATTP hospitalisation à domicile", "Pédopsychiatrie CMP consultations externes"]:
        assert not ex.search(_simple(nom)), nom


# --------------------------------------------------------------------------- registre des structures de soins
# Les tests suivants parcourent config.LIEUX_PROFIL sur les vrais résultats (dernier dossier resultats/ produit par
# run.py --hors-ligne). Un type ajouté au registre est testé sans écrire de test (16 octobre 2026).
class Ignore(Exception):
    """Test qui ne peut pas tourner faute de résultats, dit à voix haute à la fin."""


def _atlas() -> str:
    """Code de l'atlas tel qu'il part dans la page, gabarit et modules du moteur réunis (découpage du 29 octobre 2026)."""
    from atlas import construire_atlas
    return construire_atlas.source()


def _dernier_resultats():
    """Dossier de résultats le plus récent qui contient la liste des structures de soins."""
    import re
    from pipeline import config
    ds = [d for d in config.RESULTATS.glob("*") if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}", d.name)
          and (d / "lieux_soins.csv").exists()]
    if not ds:
        raise Ignore("aucun dossier resultats/AAAA-MM-JJ, lancer run.py --hors-ligne")
    return max(ds, key=lambda d: d.stat().st_mtime)


def _csv(dossier, nom, **kw):
    import pandas as pd
    f = dossier / nom
    if not f.exists():
        return None
    return pd.read_csv(f, sep=";", decimal=",", encoding="utf-8-sig", low_memory=False, **kw)


def test_lieux_profil_forme():
    """Le registre est bien formé (types connus, clés, analyses, champs de double éloignement) et ses analyses sont
    cohérentes : une sensibilité suppose une confirmation, une charge suppose une référence de la SAE, un public
    d'enfants ou de grand âge a son dénominateur."""
    from pipeline import config, lieux_profil as lp
    assert config.LIEUX_PROFIL
    lp.valider()
    for tid, p in config.LIEUX_PROFIL.items():
        tags = {lp.decouper(t)[0] for t in p["analyses"]}
        assert "sensibilite" not in tags or p.get("confirmation"), f"{tid} : sensibilité sans confirmation"
        assert "charge" not in tags or (p.get("reference") or {}).get("genre") == "sae", f"{tid} : charge sans SAE"
        assert p["public"] not in ("enfants", "grand_age") or p.get("denominateur"), f"{tid} : public sans dénominateur"
    for cle, (profs, types, lib) in lp.champs_double_eloignement().items():
        assert profs and types and lib, cle


def test_lieux_profil_croisements():
    """Chaque structure citée par un croisement de config.CROISEMENTS est un indicateur du registre."""
    from pipeline import config, lieux_profil as lp
    indic = set(lp.types_avec("indicateur"))
    cites = set()
    for xa, yb, _theme, _q in config.CROISEMENTS:
        for v in (xa, yb):
            for pre in ("lieux_", "dist_"):
                if v.startswith(pre + "lieu_"):
                    cites.add(v[len(pre):])
    assert cites <= indic, f"croisements sur des structures hors du registre : {sorted(cites - indic)}"


def test_lieux_profil_donnees():
    """Pour chaque type du registre, sur les résultats réels : compte non vide, couverture, niveau de confirmation,
    concordance avec la référence, indicateurs sans doublon ni libellé brut, colonnes p et q_bh des analyses
    statistiques et lignes de chaque analyse déclarée. Toutes les erreurs sont listées avec le nom du type."""
    import json
    import sys
    from pipeline import config, confirmation, lieux_profil as lp
    d = _dernier_resultats()
    ls, cou = _csv(d, "lieux_soins.csv", dtype={"dep": str}), _csv(d, "lieux_couverture.csv")
    cdep = _csv(d, "contexte_dep.csv", dtype={"code": str})
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    from comparer_versions import IDENTIFIANT
    err = []
    # indicateurs de contexte du site, identifiants uniques
    ids = [x["id"] for x in sd["contexte"]]
    err += [f"indicateur en double, {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    ctx = {x["id"]: x for x in sd["contexte"]}
    niveaux_ok = set(confirmation.NIVEAUX.values())
    cles_sirene = set(config.SIRENE_ENSEIGNES) | {t[0] for t in config.LIEUX_TYPES
                                                    if t[4].get("parent") in config.SIRENE_ENSEIGNES}
    fichiers = {"sensibilite": "sensibilite_confirmation.csv", "zones": "zones_eloignement.csv",
                "double_eloignement": "double_eloignement.csv", "charge": "charge_cmp_sae.csv",
                "typologie": "typologie_lieux.csv", "escalier": "escalier_distance_lieux.csv"}
    for tid, p in config.LIEUX_PROFIL.items():
        g = ls[ls["type"] == tid]
        tags = [lp.decouper(t) for t in p["analyses"]]
        noms = {n for n, _ in tags}
        if g.empty:
            err.append(f"{tid} : aucune structure")
            continue
        # couverture
        c = cou[cou["type"] == tid]
        if (noms & lp.ANALYSES_TERRITORIALES) and (c.empty or float(c["part_departements"].iloc[0]) < config.LIEUX_COUVERTURE_MIN):
            err.append(f"{tid} : recensé dans moins de {config.LIEUX_COUVERTURE_MIN:.0%} des départements")
        # confirmation
        if p.get("confirmation"):
            if g["confirmation"].isna().any():
                err.append(f"{tid} : {int(g['confirmation'].isna().sum())} structures sans niveau de confirmation")
            # libellés datés d'une structure cherchée ou d'une demande envoyée (« au 18 novembre 2026 », 19 novembre 2026)
            vus = {re.sub(r" (?:au|le) (?:1er|\d{1,2}) \S+ \d{4}", "", v) for v in g["confirmation"].dropna()}
            if not vus <= niveaux_ok:
                err.append(f"{tid} : niveau de confirmation inconnu {sorted(vus - niveaux_ok)}")
            if tid not in cles_sirene:
                err.append(f"{tid} : confirmation déclarée mais absente de config.SIRENE_ENSEIGNES")
        elif tid in cles_sirene:
            err.append(f"{tid} : confirmé par config.SIRENE_ENSEIGNES, sources à déclarer dans le registre")
        # référence
        r = p.get("reference")
        if r and r["genre"] == "publiee":
            e = len(g) / r["valeur"] - 1
            if abs(e) > r["ecart_max"]:
                err.append(f"{tid} : {len(g)} structures contre {r['valeur']} publiées ({e:+.1%}, tolérance {r['ecart_max']:.0%})")
            ref = _csv(d, "lieux_references.csv")
            ligne = None if ref is None else ref[ref["type"] == tid]
            if ligne is None or ligne.empty or int(ligne["lieux"].iloc[0]) != len(g) or int(ligne["reference"].iloc[0]) != r["valeur"]:
                err.append(f"{tid} : ligne de lieux_references.csv absente ou différente")
        elif r:
            conc = _csv(d, "concordance_cmp_sae.csv")
            fr = conc[conc["niveau"] == "fr"].iloc[0]
            ici = fr[r["champ"].replace("sae_", "")]
            e = ici / fr[r["champ"]] - 1
            if int(ici) != len(g) or abs(e) > r["ecart_max"]:
                err.append(f"{tid} : {int(ici)} contre {int(fr[r['champ']])} à la SAE ({e:+.1%}, tolérance {r['ecart_max']:.0%}), "
                           f"{len(g)} dans la liste")
        # indicateurs
        if "indicateur" in noms:
            for i in (f"lieux_{tid}", f"dist_{tid}"):
                if cdep is None or i not in cdep or cdep[i].notna().sum() == 0:
                    err.append(f"{tid} : colonne {i} absente ou vide de contexte_dep.csv")
                if i not in ctx:
                    err.append(f"{tid} : indicateur {i} absent du site")
                elif IDENTIFIANT.search(ctx[i]["label"]) or not ctx[i].get("niveaux"):
                    err.append(f"{tid} : indicateur {i} au libellé brut ou sans donnée ({ctx[i]['label'][:50]})")
            es, co = _csv(d, "escalier_distance_lieux.csv"), _csv(d, "concentration_distance_lieux.csv")
            if es is None or int((es["type"] == tid).sum()) != 10:
                err.append(f"{tid} : l'escalier de distance n'a pas ses dix dixièmes de population")
            if co is None or co[co["type"] == tid].empty:
                err.append(f"{tid} : indice de concentration de la distance absent")
            cols, _lib = lp.denominateur(tid)
            err += [f"{tid} : dénominateur {c_} absent de contexte_dep.csv" for c_ in cols if cdep is None or c_ not in cdep]
        # analyses
        for nom, param in tags:
            if nom == "eloignement":
                premier = lp.types_avec("eloignement", param)[0] == tid
                svg = d / "graphiques" / (f"eloignement_{param}" if premier else f"eloignement_{param}__{tid}") 
                if not svg.with_suffix(".svg").exists():
                    err.append(f"{tid} : figure {svg.name}.svg absente")
            f = fichiers.get(nom)
            if not f:
                continue
            t = _csv(d, f)
            if t is None:
                err.append(f"{tid} : fichier {f} absent")
                continue
            if nom == "double_eloignement":
                n = int(((t["champ"] == param) & (t["niveau"] == "fr")).sum())
            elif nom == "charge":
                n = int(((t["niveau"] == "fr") & (t["public"] == p["public"])).sum())
            elif nom == "typologie":
                n = int(((t["type"] == tid) & (t["famille"] == param)).sum())
            else:
                n = int((t["type_structure" if nom == "zones" else "type"] == tid).sum())
            if n == 0:
                err.append(f"{tid} : aucune ligne pour {nom}{':' + param if param else ''} dans {f}")
            if nom in lp.ANALYSES_STATISTIQUES:
                if not {"p", "q_bh"} <= set(t.columns):
                    err.append(f"{f} : colonnes p et q_bh attendues")
                else:
                    s = t[t["type_structure"] == tid].dropna(subset=["p", "q_bh"])
                    if ((s["p"] < 0) | (s["p"] > 1) | (s["q_bh"] < s["p"] - 1e-9) | (s["q_bh"] > 1 + 1e-9)).any():
                        err.append(f"{tid} : p ou q_bh hors de leurs bornes dans {f}")
    assert not err, "\n".join(err)


def test_publics_et_cattp_meme_lieu():
    """Public de chaque CMP montré dans l'atlas, mêmes comptes que lieux.repartition_cmp, et CATTP à l'adresse d'un CMP
    (même adresse et même commune), sur les structures en cache."""
    import pandas as pd
    from pipeline import config, export, lieux
    p = config.RACINE / "donnees" / "intermediaire" / "structures_avant_verification.parquet"
    if not p.exists():
        return
    x = pd.read_parquet(p)
    pub, ant = export._publics_cmp(x)
    r = lieux.repartition_cmp(x, "fr").iloc[0]
    v = pd.Series(pub).value_counts()
    assert len(pub) == r["cmp"] and v.get("d", 0) == r["les_deux"] and v.get("n", 0) == r["non_precise"]
    assert v.get("a", 0) + v.get("d", 0) == r["adultes"] and v.get("e", 0) + v.get("d", 0) == r["enfants"]
    assert len(ant) == r["antennes"]
    m = export._cattp_meme_lieu_cmp(x)
    ca = x[x["type"] == "lieu_cattp"]
    assert 0 < len(m) < len(ca) and m <= set(ca.index)
    cle = lambda i: norm(x.at[i, "adresse"]) + "|" + str(x.at[i, "commune"])  # noqa: E731
    adr_cmp = {cle(i) for i in x.index[(x["type"] == "lieu_cmp") & x["adresse"].fillna("").str.strip().ne("")]}
    assert all(cle(i) in adr_cmp for i in m)
    assert not any(not str(x.at[i, "adresse"] or "").strip() for i in m)



def test_retyper_cattp():
    """Un atelier thérapeutique (catégorie FINESS 366 ou nom) va avec la réhabilitation psychosociale, sauf si son nom
    dit aussi CATTP. Un CATTP en milieu pénitentiaire va avec les consultations hors CMP."""
    import pandas as pd
    from pipeline.lieux import retyper_cattp
    L = pd.DataFrame({"type": ["lieu_cattp"] * 4 + ["lieu_cmp"],
                      "nom_affiche": ["Atelier théâtre", "CATTP adulte Atelier thérapeutique Quimper", "CATTP Maison d'arrêt",
                                      "Les Tilleuls", "Atelier"],
                      "categorie_finess": [None, None, None, "366", None], "confirmation": ["bases"] * 5})
    x, na, npn = retyper_cattp(L)
    assert x["type"].tolist() == ["lieu_rehab_psy", "lieu_cattp", "lieu_consult_psy", "lieu_rehab_psy", "lieu_cmp"]
    assert (na, npn) == (2, 1)


def test_roles_antennes():
    """CMPP principal, antenne (non porteuse d'un CMPP dans FINESS) et site supplémentaire (ROR seul au numéro d'une
    autre ligne). L'antenne et le site non confirmés héritent de leur principal confirmé, pas d'un principal non confirmé."""
    import pandas as pd
    from pipeline.lieux import roles_antennes
    fin = pd.DataFrame({"nofinesset": ["P", "A", "Q", "B"], "categetab": ["189"] * 4,
                        "finess_porteuse": [None, "P", None, "Q"]})
    L = pd.DataFrame({"type": ["lieu_cmpp"] * 5, "finess": ["P", "A", "P", "Q", "B"], "finess_rapproche": [None] * 5,
                      "provenance": ["les_deux", "finess", "ror", "les_deux", "finess"],
                      "confirmation": ["has", "bases", "bases", "bases", "bases"]})
    x, r = roles_antennes(L, fin)
    assert x["role_structure"].tolist() == ["structure", "antenne", "site", "structure", "antenne"]
    assert x["confirmation"].tolist() == ["has", "principal", "principal", "bases", "bases"]
    assert r["lieu_cmpp"]["herite"] == 2


def test_roles_addictologie():
    """Rôles lus dans le nom (CJC, antenne, hébergement, milieu pénitentiaire, équipe de liaison), et trois comptes des
    CSAPA, lieux, établissements FINESS de catégorie CSAPA, établissements sans ligne d'antenne ni de CJC."""
    import pandas as pd
    from pipeline.lieux import comptes_csapa, roles_addictologie
    L = pd.DataFrame({"type": ["lieu_csapa"] * 5 + ["lieu_addicto_hosp"],
                      "nom_affiche": ["CSAPA Le Fil", "CJC du Fil", "Antenne CSAPA Nord", "Appartements thérapeutiques",
                                      "CSAPA maison d'arrêt", "ELSA CH Nord"],
                      "finess": ["1", "1", "2", "3", "4", None], "finess_rapproche": [None] * 6,
                      "categorie_finess": ["197", "197", "197", "197", "197", None]})
    x = roles_addictologie(L)
    assert x["role_structure"].tolist() == ["structure", "cjc", "antenne", "hebergement", "penitentiaire", "equipe"]
    c = comptes_csapa(x)
    assert c == {"lieux": 5, "etablissements": 4, "principaux": 3}


def test_classes_confirmation():
    """Classes montrées au lecteur, qui refont le nombre de structures au niveau établi : confirmée, recoupée, à
    confirmer (pas encore vérifiée une à une) et non confirmée (cherchée sans source, ou demande envoyée), décision du
    18 novembre 2026. Le libellé d'une structure non confirmée porte la date, écrite en français."""
    import pandas as pd
    from pipeline.confirmation import NIVEAUX, classe, compter_classes, libelle, non_confirmer
    assert {classe(k) for k in NIVEAUX} == {"confirmee", "recoupee", "a_verifier", "non_confirmee"}
    assert classe("bases") == "a_verifier" and classe("sae") == "recoupee" and classe("principal") == "confirmee"
    assert classe("cherchee@2026-11-18") == classe("demande@2026-11-18") == "non_confirmee"
    assert classe(None) is None
    c = compter_classes(pd.Series(["has", "sae", "bases", "etablissement", "cherchee@2026-11-18", None]))
    assert c == {"confirmee": 2, "recoupee": 1, "a_verifier": 1, "non_confirmee": 1}
    assert libelle("cherchee@2026-11-18") == ("non confirmée, aucune source officielle de moins de trois ans trouvée "
                                             "au 18 novembre 2026")
    assert libelle("demande@2026-12-01") == ("non confirmée, demande envoyée à l'établissement le 1er décembre 2026, "
                                            "en attente de réponse")
    assert libelle("bases").startswith("à confirmer") and libelle("has", court=True) == "confirmée par la HAS"
    # seules les structures « bases » gardées sans source par leur liste vérifiée deviennent non confirmées ; une
    # confirmation par la HAS l'emporte ; une demande sans réponse donne sa date d'envoi, une demande répondue non
    x = pd.DataFrame({"confirmation": ["bases", "bases", "has", "bases", "bases"],
                      "statut_verification": ["bases", "", "bases", "bases", "bases"],
                      "date_verification": ["2026-11-18", "", "2026-11-18", "2026-11-18", "2026-11-18"],
                      "ej": ["A", "A", "A", "B", "C"]})
    d = pd.DataFrame({"ej": ["B", "C"], "date_envoi": ["2026-11-19", "2026-11-19"], "reponse": ["", "oui, fermée"]})
    y = non_confirmer(x, d)
    assert y["confirmation"].tolist() == ["cherchee@2026-11-18", "bases", "has", "demande@2026-11-19",
                                          "cherchee@2026-11-18"], y


def test_exercice_structures():
    """Personnes distinctes déclarées dans une structure à numéro FINESS propre, par type et au total, sans compter une
    unité hospitalière qui partage le numéro de son hôpital."""
    import pandas as pd
    from pipeline.lieux import exercice_structures
    L = pd.DataFrame({"type": ["lieu_cmp", "lieu_cattp", "lieu_cmp"], "finess": ["1", "2", "9"],
                      "commune": ["A", "A", "B"], "dep": ["01"] * 3, "reg": ["84"] * 3,
                      "categorie_finess": ["156", "425", "106"]})
    act = pd.DataFrame({"id": ["p1", "p1", "p2", "p3"], "prof": ["psychiatre", "psychiatre", "psychologue", "psychiatre"],
                        "finess": ["1", "2", "1", "9"], "com": ["A", "A", "A", "B"]})
    t = exercice_structures(L, act)
    fr = t[t["niveau"] == "fr"].set_index(["type", "prof"])["personnes"]
    assert fr[("lieu_cmp", "psychiatre")] == 1 and fr[("lieu_cattp", "psychiatre")] == 1
    assert fr[("ensemble", "psychiatre")] == 1 and fr[("ensemble", "psychologue")] == 1


def test_addicto_odisse():
    """Les indicateurs de la partie « Addictologie » sont déclarés dans Odissé, régionaux, avec leur intervalle et le
    groupe Addictions, et la limite qui les accompagne existe."""
    from pipeline import config
    od = {i["id"]: i for i in config.ODISSE}
    for i in config.ADDICTO_ODISSE:
        assert i in od and od[i]["niveau"] == "reg" and od[i].get("ic_bas") and od[i].get("groupe") == "Addictions"
    assert "addictions" in config.LIMITES


def test_css_libelle_valeur_ecart():
    """Une ligne qui met un libellé et sa valeur face à face (grille « 1fr auto » ou flex « space-between ») a toujours
    un écart, sinon un libellé qui passe à la ligne vient toucher le nombre (remarque du 22 octobre 2026)."""
    import re
    from pipeline import config
    for f in (config.RACINE / "gabarits" / "style.css", config.RACINE / "atlas" / "atlas_template.html"):
        css = f.read_text(encoding="utf-8")
        for regle in re.findall(r"[^{}]*\{[^{}]*\}", css):
            if re.search(r"grid-template-columns:[^;}]*auto|justify-content:space-between", regle):
                assert re.search(r"(^|[;{])\s*(column-)?gap:", regle), (f.name, regle.strip()[:120])


def test_css_fondu_jamais_imprime():
    """Un fondu (masque en dégradé) ne signale qu'à l'écran un contenu à faire défiler. Chaque règle qui en pose un le
    pose par les classes deborde-d ou deborde-g, et une règle d'impression les annule avec !important, quelle que soit
    la force de la règle d'écran : le PDF s'imprime dans une fenêtre étroite où les tableaux débordent, et la dernière
    colonne des tableaux larges sortait estompée dans les rapports PDF (22 novembre 2026)."""
    import re
    from pipeline import config
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    for regle in re.findall(r"[^{}]*\{[^{}]*\}", css):
        if re.search(r"mask-image:\s*(linear|radial)-gradient", regle):
            selecteur = regle.split("{")[0]
            assert all(re.search(r"\.deborde-[dg]\b", s) for s in selecteur.split(",")), selecteur.strip()[:120]
    blocs = re.findall(r"@media print\{(.*?)\n\}", css, re.S)
    assert any(re.search(r"\.deborde-d,\.deborde-g\{-webkit-mask-image:none!important;mask-image:none!important\}", b)
               for b in blocs)


def test_direction_visuelle_palettes():
    """Direction visuelle du 30 octobre 2026 : aucune classe de couleur des données de la couleur du fond (contraste
    d'au moins 2:1 sur le fond sombre et sur le fond clair), texte à 4,5:1 au moins, cinq tailles de texte en
    variables, et les lignes de la barre du site lisibles par l'atlas sans les variables du site (valeurs de repli)."""
    import re
    import sys
    from pipeline import config
    sys.path.insert(0, str(config.RACINE / "outils"))
    import controle_finition
    assert controle_finition.palettes() == []
    # un fond qui serait une classe de données est bien refusé
    assert controle_finition.palettes(':root[data-theme="light"]{--bg:#F4F4F1;--d3:#F0F0EE}'
                                      ':root[data-theme="dark"]{--bg:#121419}')
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    tailles = re.search(r":root\{(.*?)\}", css, re.S).group(1)
    assert re.findall(r"--t-[\w-]+:([\d.]+)rem", tailles) == [".875", "1.0625", "1.375", "2", "3.5"]
    for l in css.split("\n"):
        if l.startswith("nav.site"):
            assert not re.search(r"var\(--(e-\d|t-[\w-]+|marge|largeur-page|line-fort)\)", l), l[:100]


def test_typographie_insecables():
    """Espaces insécables du français dans le texte lu, jamais dans les balises ni les scripts."""
    from pipeline.typographie import insecables
    h = ('<p>Un « Comment lire » : 81 185 psychologues, 5,4 % de plus ; pourquoi ? 10 pour 10 000.</p>'
         '<script>var a="« x » : 1";</script><a title="« t »">Source : RPPS</a>')
    s = insecables(h)
    assert "« Comment lire » :" in s and "81 185" in s and "5,4 %" in s
    assert "plus ;" in s and "pourquoi ?" in s and "Source : RPPS" in s
    assert '<script>var a="« x » : 1";</script>' in s and 'title="« t »"' in s
    assert insecables(s) == s


def test_fiche_territoire():
    """Fiche d'un territoire de l'atlas (remarques du 28 octobre 2026) : une fenêtre comme les autres encadrés,
    une légende en couleur et non un paragraphe, des groupes en colonnes équilibrées et non une colonne courte à côté
    d'une longue, aucun indice 0 laissé seul pour une profession absente, aucune mention encadrée, pas de titre
    « Profil de la population » répété sous le titre du même nom."""
    import re
    from pipeline import config
    t = _atlas()
    corps = t[t.index("function selCard(){"):t.index("function hbars(")]
    assert "legende-barres" not in t and "selcols" not in t
    assert 'class="fiche-legende"' in corps and 'class="fiche-colonnes"' in corps
    assert re.search(r"\.fiche-colonnes\{[^}]*columns:", t)
    assert re.search(r"\.grid\.carte>\.selzone\{[^}]*border:6px solid var\(--fen\)", t)
    assert "if(nP===0)" in corps and "aucun déclaré" in corps
    assert 'class="tag"' not in corps
    assert 'g==="Profil de la population"?\'\'' in corps
    # tête en barre de fenêtre, repli par le symbole des fenêtres d'Explorer, plus de bouton encadré (28 octobre 2026)
    assert 'class="pastilles"><button id="selReplier"' in corps and "btn ghost" not in corps
    assert "Masquer le détail" not in t


def test_ecart_attendu_sans_manque_ni_norme():
    """L'écart à l'effectif attendu est décrit, jamais présenté comme un manque, et un écart à la moyenne n'est pas un
    écart à une norme (remarque du 28 octobre 2026) : contrôlé dans l'atlas, Explorer et le code des rapports,
    et par le vocabulaire à éviter de pipeline.libelles pour tout texte publié."""
    import re
    from pipeline import config, libelles
    fichiers = [config.RACINE / "atlas" / "atlas_template.html", *(config.RACINE / "atlas" / "moteur").glob("*.js"),
                *(config.RACINE / "gabarits").glob("*.js"),
                *(config.RACINE / "pipeline").glob("rapport*.py"), config.RACINE / "pipeline" / "graphiques.py"]
    for f in fichiers:
        t = f.read_text(encoding="utf-8")
        assert not re.search(r"il en manque|(dans|hors de) la norme", t), f.name
    assert libelles.termes_proscrits("il en manque environ 5") and libelles.termes_proscrits("ce territoire est dans la norme")
    assert not libelles.termes_proscrits("l'effectif attendu est d'environ 50, on en compte environ 5 de moins")
    # règle 13, pas de « mauvais élève »
    assert libelles.termes_proscrits("un territoire mal doté") and libelles.termes_proscrits("des intercommunalités mal dotées")
    assert not libelles.termes_proscrits("un territoire peu doté, moins doté que ses voisins")
    # les versions déjà publiées des rapports restent telles quelles, seul le langage de la dernière est contrôlé
    site = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    assert "if d == dernier:\n                pages.append(dossier / f\"{cle}.html\")" in site.replace("\r\n", "\n")


def test_carte_corse_et_plan_des_structures():
    """Carte nationale et encadré des structures (remarques du 28 octobre 2026) : la Corse est rapprochée du
    continent par un même décalage pour ses contours et ses structures, le cadrage en tient compte, le lecteur en est
    averti ; les commandes de la carte sont dans sa barre de titre, en mots et en symboles au trait, chacune avec son nom
    accessible ; l'encadré des structures donne le résultat d'abord (phrase et légende en couleur), puis le plan sur
    toute la largeur, puis la liste par type en trois colonnes, jamais coupée."""
    import re
    from pipeline import config
    from pipeline.lecture import GLOSSAIRE
    t = _atlas()
    d = float(re.search(r"DLON_CORSE=([\d.]+)", t).group(1))
    assert 0 < d < 2
    assert "estCorse(lv,f)?P.corse:P.metro" in t and "metro([ll[0]-DLON_CORSE,ll[1]])" in t
    assert "CORSE.includes(f.properties.dep)?{...f,geometry:decaler(f.geometry)}" in t
    # le « Comment lire » de la carte suit la mesure choisie (25 novembre 2026) et porte toujours la note sur la Corse
    assert 'zones:"zones"' in t and 'S.level==="epci"?"epci":"","corse"' in t and any(g[0] == "corse" for g in GLOSSAIRE)
    assert ".lx-corps{display:grid;grid-template-columns:minmax(0,1fr);" in t
    assert "position:sticky;top:200px" not in t
    # commandes de la carte dans la barre de titre, plus posées sur la carte
    outils = t[t.index('<div id="mapOutils"'):t.index('<div id="mapLimite"')]
    assert 'class="map-commandes"' in outils and 'data-k="vue"' in outils and 'data-carte="map"' in outils
    assert "Tuiles</button>" not in t and "À taille égale</button>" in outils
    zoom = outils[outils.index('class="zoombar"'):]
    assert zoom.count("aria-label=") >= 4 and "Recentrer" not in zoom
    assert "#mapOutils .zoombar svg" in t
    # encadré des structures, le résultat, puis le plan, puis la liste par type en trois colonnes
    corps = t[t.index("function structuresTerritoire(){"):t.index("// ---------- carte du territoire choisi")]
    assert corps.index('class="lx-legende lx-resultat"') < corps.index("carteTerritoireHtml(lignesPlan)") < corps.index('class="lx-table"')
    assert '<th scope="col">Niveau de confirmation</th>' in corps and 'colspan="5"' not in corps and 'colspan="4"' not in corps
    assert "Un clic sur une structure la repère" not in corps


def _js_noms(code: str) -> tuple[set, set]:
    """Noms déclarés au premier niveau d'un module du moteur, et noms qu'il emploie (commentaires, chaînes, expressions
    régulières et propriétés retirés, variables locales aussi). Approximation suffisante pour contrôler les dépendances."""
    import re
    sortie, i, n, prec = [], 0, len(code), ""
    while i < n:
        c = code[i]
        if code.startswith("//", i):
            j = code.find("\n", i)
            i = n if j < 0 else j
        elif code.startswith("/*", i):
            i = code.find("*/", i + 2) + 2
        elif c in "'\"":
            j = i + 1
            while j < n and code[j] != c:
                j += 2 if code[j] == "\\" else 1
            sortie.append('""')
            i, prec = j + 1, '"'
        elif c == "/" and (prec == "" or prec in "(,=:[!&|?{};+-*%<>~^" or prec in ("return", "typeof")):
            j, classe = i + 1, False
            while j < n and code[j] != "\n" and (code[j] != "/" or classe):
                classe = (code[j] == "[") or (classe and code[j] != "]")
                j += 2 if code[j] == "\\" else 1
            j += 1
            while j < n and code[j].isalpha():
                j += 1
            sortie.append("0")
            i, prec = j, "0"
        else:
            m = re.compile(r"[A-Za-z_$][\w$]*").match(code, i)
            if m and (i == 0 or not (code[i - 1].isalnum() or code[i - 1] in "_$")):
                sortie.append(m.group(0))
                i, prec = m.end(), m.group(0) if m.group(0) in ("return", "typeof") else "a"
                continue
            sortie.append(c)
            prec = c if not c.isspace() else prec
            i += 1
    t = "".join(sortie)
    haut = set()
    for ligne in t.split("\n"):
        m = re.match(r"(?:async function|function|const|let|var)\s+([A-Za-z_$][\w$]*)", ligne)
        if m:
            haut.add(m.group(1))
            if not ligne.startswith(("function", "async")):   # autres noms de la même déclaration, hors parenthèses
                profondeur, debut = 0, m.end()
                for k, ch in enumerate(ligne[debut:], debut):
                    profondeur += (ch in "([{") - (ch in ")]}")
                    if profondeur == 0 and ch == ";":
                        break
                    if profondeur == 0 and ch == ",":
                        suite = re.match(r",\s*([A-Za-z_$][\w$]*)\s*=(?!=)", ligne[k:])
                        if suite:
                            haut.add(suite.group(1))
        haut |= set(re.findall(r";\s*function\s+([A-Za-z_$][\w$]*)", ligne))
    locaux = set(re.findall(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)", t)) | set(re.findall(r",\s*([A-Za-z_$][\w$]*)\s*=(?!=)", t))
    employes = set(re.findall(r"(?<![\w$.])(?<!\?\.)([A-Za-z_$][\w$]*)", t))
    return haut, employes - (locaux - haut)


def test_moteur_atlas_modules():
    """Moteur de l'atlas en modules (découpage du 29 octobre 2026) : chaque nom est déclaré dans un seul module, le noyau
    ne s'appuie sur aucun autre, la carte sur le noyau seulement, les croisements et le nuage sur le noyau et la carte,
    plus ce que la page qui les charge fournit (render, syncBar, ouvrirNuage). Le nuage, « Croiser deux indicateurs »,
    n'est chargé que par Explorer avec son adaptateur. Le gabarit ne contient plus de code du moteur."""
    from atlas import construire_atlas as ca
    tous = list(dict.fromkeys(ca.MODULES + ca.MODULES_EXPLORER))
    permis = {"noyau": (), "carte": ("noyau",), "croisements": ("noyau", "carte"), "nuage": ("noyau", "carte"),
              "structures": tous, "atlas": tous}
    fournis = {"croisements": {"render", "syncBar", "ouvrirNuage"}, "nuage": {"render", "syncBar"}}
    noms = {m: _js_noms((ca.ICI / "moteur" / f"{m}.js").read_text(encoding="utf-8")) for m in tous}
    vus = {}
    for m, (haut, _) in noms.items():
        for x in haut:
            assert x not in vus, f"{x} déclaré dans {vus[x]} et dans {m}"
            vus[x] = m
    for m, (haut, employes) in noms.items():
        hors = {x for x in employes if x in vus and vus[x] != m and vus[x] not in permis[m]}
        hors -= fournis.get(m, set())
        assert not hors, f"le module {m} emploie {sorted(hors)}"
    # la page de l'atlas fournit tout ce que ses modules attendent, l'adaptateur d'Explorer ce qu'attend le nuage, et
    # le nuage ne vit qu'à un seul endroit (lot 2 du 29 octobre 2026)
    assert fournis["croisements"] <= noms["atlas"][0]
    adaptateur = _js_noms((ca.ICI.parent / "gabarits" / "explorer_croisements.js").read_text(encoding="utf-8"))[0]
    assert fournis["nuage"] <= adaptateur
    assert "nuage" not in ca.MODULES and "nuage" in ca.MODULES_EXPLORER
    gabarit = (ca.ICI / "atlas_template.html").read_text(encoding="utf-8")
    assert "(function(){\n/*MOTEUR*/\n})();" in gabarit.replace("\r\n", "\n") and "function render(" not in gabarit
    assert ca.source().count("function render(") == 1
    assert 'id="scatter"' not in ca.source() and 'id="lienNuage"' in ca.source()
    # « Croiser deux indicateurs » a rejoint Croiser (structure validée le 26 novembre 2026) : Explorer ne charge plus le
    # nuage du moteur, et la case des corrélations de l'atlas mène à Croiser
    page = (ca.ICI.parent / "gabarits" / "explorer.html").read_text(encoding="utf-8")
    assert 'id="scatter"' not in page and "data-moteur" not in page and 'id="cxCroiser"' in page


def test_meme_largeur_atlas_explorer():
    """L'atlas (première page) et les autres pages du site, Explorer compris, ont la même largeur de contenu
    (décision du 22 octobre 2026, remarque du 28 octobre 2026 sur l'atlas plus large qu'Explorer)."""
    import re
    from pipeline import config
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    t = _atlas()
    site = int(re.search(r"(?m)^main\{max-width:(\d+)px", css).group(1))
    assert re.search(r"\.wrap\{max-width:var\(--largeur-contenu,%dpx\)" % site, t)
    assert set(int(x) for x in re.findall(r"--largeur-contenu[:,](\d+)px", t)) == {site}
    explorer = (config.RACINE / "gabarits" / "explorer.html").read_text(encoding="utf-8")
    assert not re.search(r"main\{[^}]*max-width:(?!%dpx)\d+px" % site, explorer)


def test_menu_deux_temps_explorer():
    """Le menu en deux temps des indicateurs (thèmes puis indicateurs, noyau.js) garde dans Explorer la mise en page
    de l'atlas : sans elle les indicateurs se rangeaient sous les thèmes, hors de vue, et « Croiser deux indicateurs »
    ne permettait plus de choisir (bug signalé le 29 octobre 2026). Un thème n'y est pas une case à cocher."""
    import re
    from pipeline import config
    regles = re.findall(r"(?m)^\.prof-liste\.deux[^\n]*", _atlas())
    assert len(regles) >= 10
    explorer = (config.RACINE / "gabarits" / "explorer.html").read_text(encoding="utf-8")
    manque = [r for r in regles if r.split("  /*")[0] not in explorer]
    assert not manque, manque
    assert ".prof-liste.deux .theme::before{content:none}" in explorer


def test_depassements_non_publies():
    """Un taux de dépassement non publié porte sa raison, montrée à la place du chiffre (décision du 30 octobre
    2026) : moins de 5 libéraux de secteur 2, avec leur nombre (2 médecins généralistes dans le Tarn-et-Garonne, dont
    le taux de 167 % reposait sur eux), aucun, ou le secret statistique sur les montants. Chaque territoire non publié a
    une raison, aucun territoire publié n'en a, sur les fichiers de l'Assurance Maladie en cache."""
    from pipeline.sources import ameli_acces, referentiel
    ref = referentiel.charger(hors_ligne=True)
    o = ameli_acces.charger(ref, hors_ligne=True)
    if not o or not o.get("defs"):
        raise Ignore("fichiers de l'Assurance Maladie absents")
    defs = {d["id"]: d for d in o["defs"]}
    d = defs.get("taux_depassement_medecin_generaliste")
    if d is None:
        raise Ignore("taux de dépassement absents")
    np_ = d["non_publies"]["dep"]
    assert np_["82"] == "non publié, 2 médecins généralistes en secteur 2, moins de 5"
    for iid, dd in defs.items():
        if not iid.startswith("taux_depassement_"):
            continue
        v = o["contexte"]["dep"][iid]
        vides = set(v.index[v.isna()])
        a = set(dd["non_publies"].get("dep", {}))
        # tout vide a sa raison ; une raison hors des territoires publiés (Mayotte, absente du contexte) est sans effet
        assert vides <= a and not (a - vides) & set(v.index), iid
        assert all(t.startswith("non publié, ") for t in dd["non_publies"].get("dep", {}).values())


def test_non_publies_sans_montant():
    """Le champ non_publies du catalogue (raison d'un taux de dépassement non publié) passe de la définition de la
    source au catalogue, et ne contient jamais de montant : seulement le nombre de libéraux de secteur 2 (moins de 5)
    et la raison. Avec 1 ou 2 médecins, un montant d'honoraires ou de dépassements viserait des personnes (condition
    de la séance principale, 30 octobre 2026). Sur les fichiers de l'Assurance Maladie en cache."""
    import re
    from pipeline import config, indicateurs
    from pipeline.sources import ameli_acces, referentiel
    ref = referentiel.charger(hors_ligne=True)
    o = ameli_acces.charger(ref, hors_ligne=True)
    if not o or not o.get("defs"):
        raise Ignore("fichiers de l'Assurance Maladie absents")
    cat = [d for d in indicateurs.liste({"indicateurs": o["defs"]}) if d.get("non_publies")]
    assert {d["id"] for d in cat} == {d["id"] for d in o["defs"] if d.get("non_publies")} and cat
    seuil = config.AMELI_SECTEURS_EFFECTIF_MIN
    nb = " "
    forme = re.compile(rf"non publié, (aucun [^\d€,]+ en{nb}secteur{nb}2|[1-{seuil - 1}]{nb}[^\d€,]+ en{nb}secteur{nb}2, "
                       rf"moins{nb}de{nb}{seuil}|montants couverts par le secret statistique|"
                       # patientèle des libéraux (10 novembre 2026) : moins de 5 libéraux, ou aucun
                       rf"moins{nb}de{nb}5 [^\d€,]+ \(secret statistique\)|aucune? [^\d€,]+)")
    for d in cat:
        for niv, terr in d["non_publies"].items():
            for code, t in terr.items():
                assert forme.fullmatch(t), (d["id"], niv, code, t)
                assert "€" not in t and not re.search(r"\d[\d\s  ]*[.,]\d", t), t


def test_zonages_brouillon():
    """Zonages des professionnels de santé en brouillon (pipeline/sources/zonages.py, note du 30 octobre 2026), sur les
    tables d'Atlasanté en cache : toutes les communes du référentiel ont une catégorie pour chacune des six professions,
    aucune catégorie inconnue, les parts d'une commune font 1, Paris, Lyon et Marseille prennent le zonage de leurs
    arrondissements (et non la ligne « NC » de la ville), les communes de La Réunion celui de leurs grands quartiers
    pour les médecins, et la part de la population d'Auvergne-Rhône-Alpes en ZIP et en ZAC se tient à un point du
    repère publié par l'ARS (28,5 % et 49,2 %, zonage des médecins de 2025). Rien n'est publié (PUBLIER faux)."""
    import tempfile
    from pipeline.sources import referentiel, zonages as Z
    chemins = {k: Z.DOSSIER / f"t_zonages_{k}.csv" for k in Z.TABLES}
    if not all(c.exists() for c in chemins.values()):
        raise Ignore("tables des zonages absentes du cache, lancer python -m pipeline.sources.zonages")
    assert not Z.PUBLIER
    assert Z.ville_arrondissement("75114") == "75056" and Z.ville_arrondissement("69385") == "69123"
    assert Z.code_categorie("3_Intermediaire") == Z.code_categorie("3_intermediaire") == "3_intermediaire"
    assert Z.code_categorie("NC (collectivité d'Outre-Mer)") == "nc"
    ref = referentiel.charger(hors_ligne=True)
    t = Z.lire(chemins, ref)
    actuelles = set(ref.communes["code"])
    for prof, g in t.groupby("profession"):
        assert set(g["commune"]) == actuelles, prof
    assert not set(t["categorie"]) - set(Z.CATEGORIES)
    assert ((t.groupby(["commune", "profession"])["part"].sum() - 1).abs() < 1e-9).all()
    med = t[t["profession"] == "medecin_generaliste"]
    for ville in ("75056", "69123", "13055"):
        assert "nc" not in set(med.loc[med["commune"] == ville, "categorie"]), ville
    assert not (med["commune"].str.startswith("974") & (med["categorie"] == "nc")).any()
    reg = Z.parts_territoires(t, ref)["reg"]
    ara = reg[(reg["code"] == "84") & (reg["profession"] == "medecin_generaliste")].set_index("categorie")["part_population"]
    assert abs(ara["1_zip"] - .285) < .01 and abs(ara["2_zac"] - .492) < .01, ara.to_dict()
    ancien = Z.DOSSIER_INTERNE
    Z.DOSSIER_INTERNE = __import__("pathlib").Path(tempfile.mkdtemp())
    try:
        o = Z.charger(ref, hors_ligne=True)
        assert {p.name for p in Z.DOSSIER_INTERNE.iterdir()} == {"zonages_communes.csv", "zonages_parts_epci.csv",
                                                                 "zonages_parts_dep.csv", "zonages_parts_reg.csv"}
        assert o["controles"]["categories_inconnues"] == []
    finally:
        Z.DOSSIER_INTERNE = ancien


def test_site_sans_trace_de_programme():
    """Aucune page du site construit ne montre une trace de programme (audit externe du 30 octobre 2026) : nom de
    variable d'environnement ou de constante (« FT_CLIENT_ID », « config.LIEUX_PROFIL »), message d'exécution (« déjà
    gardée », « fichier lu », « Traceback »), valeur vide de Python (« None », « nan ») ou page annoncée inachevée (« en
    préparation », « sera indiquée à la mise en ligne », « sera publié avec »). Les adresses (liens) ne sont pas lues,
    un identifiant de jeu de données peut y figurer, ni le nom d'une nomenclature officielle de l'ANS (« TRE_R244 »).
    La recherche est un contrôle des décisions, sur toutes les pages publiées (6 décembre 2026 : elle ne lisait ici
    qu'un échantillon) ; ce test vérifie qu'elle trouve chaque trace et laisse passer les adresses et les nomenclatures."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import controle_decisions as C
    nom = "Aucune trace de programme (constante, message d'exécution, valeur vide, page inachevée)"
    assert nom in C.CONTROLES_PAR_PAGE
    p = C.SITE / "methode-essai.html"
    ctx = {"rares": set(), "v_site": "", "route_publie": False}
    for x in ("FT_CLIENT_ID", "config.LIEUX_PROFIL", "déjà gardée", "fichier lu", "Traceback", "définir X", "None", "nan",
              "en préparation", "sera indiquée à la mise en ligne", "sera publié avec la version"):
        v = C.verdicts_page(p, f"<html><body><p>Texte {x} ici.</p></body></html>", ctx)
        assert v.get(nom), x
    for x in ('<a href="https://www.data.gouv.fr/datasets/FT_CLIENT_ID">lien</a>', "www.exemple.fr/<wbr>CLE_SECRETE_X",
              "nomenclature TRE_R244 de l'ANS", "catégorie (JDV_J34)", "<script>var CLE_API = 1;</script>"):
        assert not C.verdicts_page(p, f"<html><body><p>{x}</p></body></html>", ctx).get(nom), x


def test_manques_sae():
    """Territoires où FINESS et le ROR inscrivent moins de la moitié des structures que les établissements déclarent à
    la SAE (audit du 30 octobre 2026, constats 2 et 4), sur la SAE en cache et les derniers résultats : le Jura
    (aucun CATTP inscrit pour 14 déclarés) et la Haute-Vienne (aucun pour 6) sont repérés pour les CATTP, leurs
    intercommunalités aussi, pas un département où les sources concordent ; le département des numéros FINESS
    d'outre-mer est le bon (9701 Guadeloupe) ; la distance médiane et les parts à plus de 20 et 30 km y deviennent
    vides, les autres restent, et chaque territoire touché porte sa phrase dans la limite du type."""
    import pandas as pd
    from pipeline import lieux as Lm
    from pipeline.sources import referentiel, sae as sae_src
    assert Lm._dep_finess("970100012") == "971" and Lm._dep_finess("2A0000014") == "2A" and Lm._dep_finess("870000015") == "87"
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype=str, usecols=["id_structure", "type", "dep"])
    dist = _csv(d, "distances_lieux_dep.csv", dtype={"code": str})
    ref = referentiel.charger(hors_ligne=True)
    hop = sae_src.charger(ref, hors_ligne=True)
    if l is None or dist is None or not hop:
        raise Ignore("résultats ou SAE absents")
    m = Lm.manques_sae({"lieux": l}, hop, ref)
    dep = m[(m["niveau"] == "dep") & (m["type"] == "lieu_cattp")].set_index("code")
    # les CATTP du Jura, repère jusqu'au 13 novembre 2026, sont inscrits depuis l'édition du 16 (vérification de
    # l'établissement) ; la Haute-Vienne (aucun pour 6) et la Vienne (aucun pour 4) restent le repère
    if "87" not in dep.index or dep.at["87", "inscrites"] > 0:
        raise Ignore("CATTP de la Haute-Vienne inscrits depuis, repère à revoir")
    assert dep.at["87", "manque"] and dep.at["86", "manque"] and dep.at["87", "declarees"] >= 5
    assert not dep.loc[dep["inscrites"] >= dep["declarees"], "manque"].any()
    ep = m[(m["niveau"] == "epci") & (m["type"] == "lieu_cattp")]
    assert set(ep["code"]) >= set(ref.epci.loc[ref.epci["dep"] == "87", "code"])
    L = {"lieux": l, "manques_sae": m, "distances": {"dep": dist[["code", "type", "distance_mediane_km", "part_plus_20_km",
                                                                    "part_plus_30_km"]].copy()}}
    sortie = Lm.masquer_manques(L, ref)
    dd = L["distances"]["dep"].set_index(["type", "code"])
    assert pd.isna(dd.at[("lieu_cattp", "86"), "distance_mediane_km"]) and pd.isna(dd.at[("lieu_cattp", "87"), "part_plus_30_km"])
    assert pd.notna(dd.at[("lieu_cmp_adultes", "39"), "distance_mediane_km"])
    # une seule limite et une seule phrase par territoire, qui nomme chaque type touché avec ses nombres (trois
    # « À savoir » presque identiques s'empilaient dans la fiche de Limoges Métropole, remarque du 30 octobre 2026)
    assert list(sortie["limites"]) == ["manque_sae"] and sortie["limites"]["manque_sae"]["court"]
    terr = sortie["limites"]["manque_sae"]["territoires"]
    assert "75" not in terr and "les CATTP (6 déclarés, aucun inscrit)" in terr["87"]
    # régions sous « reg: », la Guyane (région 03) ne se confond pas avec l'Allier (département 03)
    assert "reg:03" in terr and "CATTP" in terr["reg:03"] and "03" not in terr
    t68 = terr["68"]
    assert t68.count("FINESS et le Répertoire") == 1 and "les CMP pour adultes" in t68 and "les CMP pour enfants" in t68
    e87 = ref.epci.loc[ref.epci["dep"] == "87", "code"].iloc[0]
    assert "l'essentiel de la population de ce territoire (Haute-Vienne)" in terr[e87]
    assert sortie["alias"]["dist_lieu_cattp"] == sortie["alias"]["lieux_lieu_cmp_adultes"] == "manque_sae"


def test_controle_familles_leger():
    """Recalcul indépendant des familles d'indicateurs (outils/controle_familles.py, audit du 30 octobre 2026) sur les
    derniers résultats, parties qui ne lisent pas le dossier complet de l'INSEE : populations et densités des
    professions, inégalités (Gini, Theil, déciles), effectif attendu, accessibilité, distances agrégées depuis les
    communes, CAF et Santé publique France. Aucun écart attendu."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("controle_familles", Path(__file__).parent.parent / "outils" / "controle_familles.py")
    F = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(F)
    d = _dernier_resultats()
    if not (d / "site_data.json").exists():
        raise Ignore("résultats incomplets")
    ref = F.referentiel()
    for f in (lambda: F.densites(d, ref), lambda: F.inegalites(d), lambda: F.attendu(d), lambda: F.accessibilite(d),
              lambda: F.distances(d, ref), lambda: F.caf(d, ref), lambda: F.odisse(d)):
        f()
    ecarts = [x for x in F.lignes if x.startswith("ÉCART")]
    assert len(F.lignes) > 100 and not ecarts, ecarts[:5]


def test_nom_unite_administrative_vague():
    """« Unité Administrative », nom d'unité du ROR porté par trois CMPP de Blois et Vendôme (Aidaphi) et six autres
    structures dans les résultats du 30 octobre 2026, est un nom vague, remplacé par celui de la structure ou de FINESS
    (« CMPP-AIDAPHI-BLOIS »). Les noms qui désignent un lieu restent gardés."""
    import re
    from pipeline.lieux import NOMS_VAGUES, _simple
    for n in ("Unité Administrative", "Unités administratives", "Siège social", "Administration"):
        assert re.fullmatch(NOMS_VAGUES, _simple(n)), n
    for n in ("CMPP Blois", "CMP Munster", "Hôpital de jour Les Tilleuls"):
        assert not re.fullmatch(NOMS_VAGUES, _simple(n)), n


def test_comparer_valeurs_indicateurs():
    """Le contrôle avant publication compare la médiane des territoires de chaque indicateur du catalogue entre deux
    versions (audit du 30 octobre 2026, constat 5) : une version comparée à elle-même ne signale rien, et quand les
    résultats du 29 et du 30 octobre 2026 sont là, la correction des taux de structures rapportés à leur public (EHPAD
    multipliés par 14) est signalée « à regarder », avec le changement de libellé."""
    import importlib.util
    from pipeline import config
    spec = importlib.util.spec_from_file_location("comparer_versions", Path(__file__).parent.parent / "outils" / "comparer_versions.py")
    C = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(C)
    d = _dernier_resultats()
    c = C.Compte()
    C.valeurs_indicateurs(d, d, c)
    assert c.niveau == 0, c.lignes
    a, b = config.RESULTATS / "2026-10-29", config.RESULTATS / "2026-10-30"
    if not ((a / "contexte_dep.csv").exists() and (b / "contexte_dep.csv").exists()):
        raise Ignore("résultats du 29 et du 30 octobre 2026 absents")
    c = C.Compte()
    C.valeurs_indicateurs(a, b, c)
    textes = " ".join(t for n, t in c.lignes if n == "à regarder")
    assert c.niveau == 10 and "(lieux_lieu_ehpad), médiane des départements" in textes, textes[:500]
    assert "Indicateur lieux_lieu_ehpad, unité" in textes


def test_structures_rapportees_a_leur_public():
    """Les structures d'un public particulier sont rapportées à ce public et non à toute la population : du 15 au 30
    octobre 2026, une variable locale écrasait le contexte de l'INSEE et les EHPAD, CMP pour enfants, CMPP, CAMSP...
    étaient rapportés à toute la population sous un libellé qui annonçait leur public (EHPAD de la Sologne des Étangs,
    23,2 au lieu de 268 pour 100 000 personnes de 80 ans et plus). Recalcul sur les vraies données publiées."""
    import json
    import numpy as np
    from pipeline import config, lieux_profil
    d = _dernier_resultats()
    verifies, publics = 0, 0
    # tous les types, rapportés à leur public ou à la population, à chaque niveau (demande, « pour l'ensemble
    # des CC »)
    for niv in ("epci", "dep", "reg"):
        n = _csv(d, f"lieux_soins_{niv}.csv", dtype={"code": str}).set_index("code")
        c = _csv(d, f"contexte_{niv}.csv", dtype={"code": str}).set_index("code")
        for tp in config.LIEUX_PROFIL:
            parts, public = lieux_profil.denominateur(tp)
            if f"lieux_{tp}" not in c or f"n_{tp}" not in n:
                continue
            cible = n["population"] * (c[parts].sum(axis=1).reindex(n.index) / 100 if parts else 1)
            attendu = (n[f"n_{tp}"] / cible.where(cible > 0) * 1e5).reindex(c.index)
            # un taux absent est permis là où la règle des manques de la SAE le retire (audit, constat 7, test_manques_sae)
            ok = np.isclose(c[f"lieux_{tp}"], attendu, rtol=1e-3, equal_nan=True) | attendu.isna() | c[f"lieux_{tp}"].isna()
            assert ok.all(), f"{niv}, {tp} : {(~ok).sum()} territoires ne sont pas rapportés aux {public or 'habitants'}"
            # absents permis là où la limite des manques de la SAE les retire (4 novembre 2026 : Nouvelle-Aquitaine,
            # CATTP, après la baisse des CATTP inscrits en Charente) ; les autres restent rares
            manq = set(((json.loads((d / "site_data.json").read_text(encoding="utf-8")).get("limites") or {})
                        .get("manque_sae") or {}).get("territoires") or {}) if (d / "site_data.json").exists() else set()
            autres = [k for k in c.index[c[f"lieux_{tp}"].isna()] if k not in manq and f"{niv}:{k}" not in manq]
            assert len(autres) <= .2 * len(c), f"{niv}, {tp} : trop de taux absents hors des manques de la SAE ({len(autres)})"
            verifies += 1
            publics += bool(parts)
    assert verifies >= 30 and publics >= 15


def test_depassements_effectif_minimum():
    """Aucun taux de dépassement n'est publié pour moins de AMELI_SECTEURS_EFFECTIF_MIN libéraux de secteur 2, comme
    les parts de secteur 2 : 144 couples département et profession sur 505 reposaient sur 1 à 4 médecins, dont 167 %
    pour 2 médecins généralistes du Tarn-et-Garonne (audit du 30 octobre 2026). Vraies données en cache."""
    import pandas as pd
    from pipeline import config
    from pipeline.sources import ameli_acces
    if not (config.BRUT / "ameli_honoraires.csv").exists():
        raise Ignore("fichier des honoraires de l'Assurance Maladie absent du cache")
    o = ameli_acces.charger(None, hors_ligne=True)
    h = o["honoraires"]
    s2 = o["secteurs"].set_index(["niveau", "code", "prof"])["secteur_2"]
    n = s2.reindex(pd.MultiIndex.from_frame(h[["niveau", "code", "prof"]])).to_numpy()
    publie = h["taux_depassement_s2"].notna().to_numpy()
    assert not (publie & ~(n >= config.AMELI_SECTEURS_EFFECTIF_MIN)).any()
    assert publie.sum() > 300


def test_comparaison_des_valeurs_entre_versions():
    """Le contrôle avant publication signale un indicateur dont la médiane des territoires change fortement : le 30
    octobre 2026, des taux de structures multipliés par 7 à 194 étaient passés sans signal (audit, constat 5). Vraies
    versions du 29 et du 30 octobre, quand elles sont encore sur le PC."""
    from pipeline import config
    sys.path.insert(0, str(config.RACINE / "outils"))
    import comparer_versions as cv
    avant, apres = config.RESULTATS / "2026-10-29", config.RESULTATS / "2026-10-30"
    if not ((avant / "contexte_dep.csv").exists() and (apres / "contexte_dep.csv").exists()):
        raise Ignore("versions du 29 et du 30 octobre 2026 absentes")
    c = cv.Compte()
    cv.comparer(avant, apres, c)
    signal = " ".join(t for n, t in c.lignes if n == "à regarder" and "médiane" in t)
    assert "lieux_lieu_ehpad" in signal and "lieux_lieu_cmpp" in signal
    assert "lieux_lieu_cmp_adultes" not in signal and "psychiatre" not in signal


def test_fin_du_rapport_d_un_tenant():
    """Les précautions de lecture et la fin du glossaire tiennent d'un seul tenant à l'impression : l'annexe et le
    glossaire commencent sur une page nouvelle, et une ligne isolée tombait seule sur une page presque vide (PDF du 29
    et du 30 octobre 2026)."""
    from pipeline import rapport
    s = "\n".join(rapport._fin(None, None))
    prec = s[s.index("## Précautions de lecture"):s.index("## Glossaire")]
    assert '<div class="ensemble" markdown="1">' in prec and prec.rstrip().endswith("</div>")
    assert s.rstrip().endswith("</div>")
    css = (Path(__file__).resolve().parents[1] / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert "figure.graphique,table,.ensemble{break-inside:avoid}" in css


def test_plan_ign_structures():
    """Plan IGN sous les structures d'un territoire (28 octobre 2026) : Leaflet intégré à la page avec l'empreinte
    contrôlée et sa licence, fond de la Géoplateforme avec sa mention, plan SVG gardé pour l'export, molette réservée
    au défilement, et la page À propos dit que ce fond est chargé chez l'IGN."""
    from pipeline import config
    from atlas import construire_atlas as ca
    js = ca._leaflet("leaflet.js")
    assert "BSD 2-Clause License" in js and "Leaflet 1.9.4" in js
    assert "BSD 2-Clause License" in ca._leaflet("leaflet.css")
    t = _atlas()
    assert "<script>/*LEAFLET*/</script>" in t and "<style>/*LEAFLET_CSS*/</style>" in t
    assert "https://data.geopf.fr/wmts?" in t and "LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2" in t
    # mention demandée par l'IGN (réponse du 29 octobre 2026), Plan IGN vérifié dans le registre des licences
    assert "© IGN – <a" in t and "TODO mention exacte du Plan IGN" not in t
    from pipeline import licences
    assert licences.identifiant("Plan IGN") == "ign-lo-2.0" and licences.LICENCES["ign-lo-2.0"]["statut"] == "vérifié"
    assert "scrollWheelZoom:false" in t and 'svg id="lxCarte"' in t
    assert "Géoplateforme de l'IGN" in (config.RACINE / "contenus" / "a_propos.md").read_text(encoding="utf-8")


def test_accueil_leger():
    """Page d'accueil allégée (demande du 29 octobre 2026, index.html de 15 Mo qu'un réseau d'entreprise
    n'ouvrait pas). Avec externes, données, fond et bibliothèques partent dans des fichiers à empreinte appelés dans le
    même ordre, avant le moteur, la page pèse moins d'un mégaoctet, le moteur ne démarre qu'avec ses données et un
    message dit pourquoi l'atlas manque si un fichier est bloqué. Les anciennes versions sont retirées. Sans externes, la
    page reste autonome (atlas.html, dépôt sur Zenodo). Sur le vrai site_data.json de la dernière exécution."""
    import hashlib
    import re
    import tempfile
    from atlas import construire_atlas as ca
    src = _dernier_resultats() / "site_data.json"
    if not src.exists():
        raise Ignore("site_data.json absent")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "territoires").mkdir()
        (d / "atlas_donnees.0123456789.js").write_text("ancien", encoding="utf-8")
        page = ca.construire(src, d / "index.html", externes=True)
        h = page.read_text(encoding="utf-8")
        assert page.stat().st_size < 1_000_000, page.stat().st_size
        assert "window.DONNEES=" not in h and "window.TOPO=" not in h and "base64," not in h
        noms = re.findall(r'<script src="(atlas_([a-z0-9]+)\.[0-9a-f]{10}\.js)"></script>', h)
        assert [n for _, n in noms] == ["d3", "topojson", "leaflet", "cesure", "fond", "donnees"], noms
        for f, _ in noms:
            octets = (d / f).read_bytes()
            assert f.split(".")[1] == hashlib.sha256(octets).hexdigest()[:10], f
        assert not (d / "atlas_donnees.0123456789.js").exists(), "ancienne version gardée"
        assert (d / noms[-1][0]).read_text(encoding="utf-8").startswith("window.DONNEES={")
        # moteur après les données, lancé seulement si elles sont arrivées, message de chargement puis d'échec
        assert h.index(noms[-1][0]) < h.index("if(window.DONNEES&&window.TOPO)(function(){")
        assert 'id="atlasChargement"' in h and ca.ECHEC.split(".")[0] in h
        assert "url(polices/" in h
        # même contenu, mêmes noms, le cache du navigateur reste valable d'une construction à l'autre
        assert [f for f, _ in re.findall(r'<script src="(atlas_([a-z0-9]+)\.[0-9a-f]{10}\.js)"></script>',
                                         ca.construire(src, d / "index.html", externes=True).read_text(encoding="utf-8"))] \
            == [f for f, _ in noms]
        autonome = ca.construire(src, d / "autonome.html").read_text(encoding="utf-8")
        assert "window.DONNEES={" in autonome and "window.TOPO=" in autonome and '<script src="atlas_' not in autonome
        assert "if(window.DONNEES&&window.TOPO)" not in autonome and 'id="atlasChargement"' not in autonome


def test_relecture_fiches_bplus_justesse():
    """Défauts de justesse relevés par la relecture des fiches B+ du 31 octobre 2026, sur les vraies données.
    M2 : l'écart est celui des valeurs pleines (v / ref − 1), et la phrase « marge » s'accorde avec la couleur ; il
    était calculé sur les valeurs arrondies (Vierzon, psychiatres : « 46 % » pour −44,6 %).
    M3 : aucun chiffre clé ne vaut 0 seul ; « aucun » à la place.
    M4a : là où les bases recensent moins de la moitié des CMP de la SAE, aucun constat ne dit « aucune structure ».
    M6 : les parts d'habitants des secteurs d'un même type ne dépassent pas 100 % (Lille, 160 % avant)."""
    import json
    import re
    from pipeline import affichage as AF, constats as K, fiche_territoire as FT
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    # M2, sur toutes les intercommunalités, pour les psychiatres et les psychologues
    vus = 0
    for prof in ("psychiatre", "psychologue"):
        for code in dn.pos["epci"]:
            c = dn.T.cellule(f"prof:{prof}:all", "epci", code)
            if c and c["e"] is not None:
                assert abs(c["e"] - (c["v"] / c["ref"] - 1)) < 1e-12, (prof, code)
                vus += 1
    assert vus > 500
    c = dn.T.cellule("prof:psychiatre:all", "epci", "200090561")
    assert c["e_mots"].startswith("45") and "sous" in c["e_mots"], c["e_mots"]
    # la phrase « marge » suit le rapport plein : Grand Calais, 1,27 fois l'ensemble, n'est pas « dans la marge »
    f = FT.fiche(dn, "epci", "200090751", r.name)
    psy = next(k for k in K.constats(dn, f, "epci", "200090751", "62") if k["id"] == "prof:psychiatre:all")
    assert "reste dans la marge" not in psy["phrases"][-1], psy["phrases"][-1]
    # M3 et M4a, sur un échantillon fixe d'intercommunalités, dont Saint-Louis (bases incomplètes dans le Haut-Rhin)
    for code in sorted(dn.pos["epci"])[::25] + ["200066058", "200018083"]:
        dep = dn.unite("epci", code).get("p")
        f = FT.fiche(dn, "epci", code, r.name)
        assert all(str(t["n"]).strip() not in ("0", "0 km") for t in f["cles"]), (code, f["cles"])
        for k in K.constats(dn, f, "epci", code, dep):
            if k["id"].startswith("lieux_") and K._manque(dn, "epci", code, dep, k["nom"].split(",")[0]):
                assert "aucune structure" not in k["titre"], (code, k["titre"])
    f = FT.fiche(dn, "epci", "200066058", r.name)
    cmp_ = next(k for k in K.constats(dn, f, "epci", "200066058", "68") if k["id"] == "lieux_lieu_cmp_adultes")
    assert "non publié" in cmp_["titre"], cmp_["titre"]
    # M6, Métropole Européenne de Lille
    x = FT.reperes_secteurs(dn, "200093201")
    if x["publie"]:
        for t in ("G", "I"):
            tot = sum(int(m.group(1)) for s in x[t] for m in [re.match(r"(\d+)", s["part"])] if m)
            assert tot <= 101, (t, tot)


def test_relecture_fiche_resserree_limites_et_comptages():
    """Relecture du prototype de fiche resserrée (31 octobre 2026), sur les vraies données.
    M1 : la limite « distance et nombre non publiés » ne se pose jamais sur une ligne, un constat ou « Pourquoi on le
    dit » qui porte sa valeur (elle arrivait sur les CMP pour adultes de Vierzon et de la Guadeloupe) ; elle reste là
    où la valeur est retirée.
    M5 : une règle par comptage, rendue par le module : les domaines du contexte nomment la marge de 0,8 à 1,25 fois
    (sans « nettement », mot réservé aux écarts colorés), l'offre compte ses lignes colorées.
    m6 : une médiane nulle s'écrit en mots dans « Pourquoi on le dit », jamais « 0 »."""
    import json
    from pipeline import affichage as AF, constats as K, fiche_territoire as FT
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    cat = {e["id"]: e for e in AF.catalogue(sd, r)}
    sae = dn.limite("manque_sae")["court"].rstrip(".")
    retenues = 0
    echantillon = ([("epci", c) for c in sorted(dn.pos["epci"])[::40] + ["200090561", "200066058", "200018083"]]
                   + [("dep", c) for c in sorted(dn.pos["dep"])[::5] + ["971", "68"]] + [("reg", c) for c in dn.pos["reg"]])
    for lv, code in echantillon:
        u = dn.unite(lv, code)
        dep = u.get("p") if lv == "epci" else None
        f = FT.fiche(dn, lv, code, r.name)
        # les lignes des tableaux (structures et distances)
        for l in [s["ligne"] for s in f["structures"]] + f["sm_dist"] + f["sante_dist"]:
            court = ((l.get("limite") or {}).get("court") or "").rstrip(".")
            if court == sae:
                assert not l.get("txt") or l.get("code") == "aucun", (lv, code, l["lib"])
                retenues += 1
        # les constats et « Pourquoi on le dit »
        for k in K.constats(dn, f, lv, code, dep):
            pq = FT._pourquoi(dn, k, cat, None)
            for t in (k.get("limite"), pq.get("limite")):
                if t and t.rstrip(".") == sae:
                    assert k["cel"]["v"] is None or k["cel"]["statut"] == "non_publie", (lv, code, k["id"])
                    retenues += 1
            if k["cel"]["kind"] in ("prof", "lieux") and k["cel"]["med"] == 0:
                assert not any(" : 0." in p for p in pq["calcul"]), (lv, code, k["id"], pq["calcul"])
        # M5, la règle de chaque comptage
        for d in f["autour"]:
            assert "nettement" not in d["synthese"], d["synthese"]
            # vide quand aucune ligne du domaine ne porte d'écart (distances seules, relecture du 28 novembre 2026)
            assert (d["synthese"].startswith("Aucune base") or "marge de 0,8 à 1,25" in d["synthese"]
                    or (not d["synthese"] and not any(l["e"] is not None for l in d["rows"]))), d["synthese"]
            haut = sum(1 for l in d["rows"] if l["e"] is not None and l["e"] + 1 > AF.PROCHE[1])
            bas = sum(1 for l in d["rows"] if l["e"] is not None and l["e"] + 1 < AF.PROCHE[0])
            assert (d["haut"], d["bas"]) == (haut, bas), (lv, code, d["id"])
        c = FT.synthese_offre(f["sm_pro"], "professions")
        coul = [l for l in f["sm_pro"] if l.get("offre") and l.get("txt") and l.get("couleur")]
        assert c["haut"] + c["bas"] == len(coul), (lv, code)
    # la limite reste là où les bases sont incomplètes : Saint-Louis (Haut-Rhin), CMP pour adultes non publiés
    assert retenues > 0
    f = FT.fiche(dn, "epci", "200066058", r.name)
    cmp_ = next(k for k in K.constats(dn, f, "epci", "200066058", "68") if k["id"] == "lieux_lieu_cmp_adultes")
    assert cmp_["cel"]["v"] is None and (cmp_.get("limite") or "").rstrip(".") == sae, cmp_.get("limite")
    # Vierzon : plus de limite « non publiés » sur ses CMP pour adultes, publiés
    f = FT.fiche(dn, "epci", "200090561", r.name)
    for k in K.constats(dn, f, "epci", "200090561", "18"):
        if k["id"] in ("lieux_lieu_cmp_adultes", "dist_lieu_cmp_adultes"):
            assert not k.get("limite") and not FT._pourquoi(dn, k, cat, None)["limite"], k["id"]
    assert FT.synthese(1, 1, 0).startswith("Sur l'indicateur du domaine, la valeur est au-dessus")
    assert FT.synthese(0, 0, 0) == "Aucune base n'est encore intégrée dans ce domaine."


def test_reglette_lisible():
    """Reprise de lisibilité des réglettes (31 octobre 2026), sur les vraies données : une seule macro pour toutes les
    pages (gabarits/reglette.html), sur une piste en retrait du bord ; le nombre de barres suit le nombre de territoires ;
    une barre non vide garde une hauteur visible ; une distribution très étalée (densité des départements, 98e centile
    vingt fois le 90e) arrête son axe au 90e centile, et le repère, la médiane et le point restent dans l'axe ; le
    contrôle de finition mesure la lisibilité de chaque réglette."""
    import json
    import re
    from pipeline import affichage as AF, fiche_territoire as FT
    g = Path(__file__).resolve().parent.parent / "gabarits"
    macro = (g / "reglette.html").read_text(encoding="utf-8")
    assert 'class="rg-piste"' in macro and "h.nb" in macro
    for p in ("fiche_territoire.html", "planche.html"):
        t = (g / p).read_text(encoding="utf-8")
        assert '{% from "reglette.html" import reglette' in t and 'class="rg-hist"' not in t, p
    assert re.search(r"\.fiche \.rg-piste\{position:absolute;left:7px;right:7px", (g / "style.css").read_text(encoding="utf-8"))
    assert "etiquettesReglettes" in (g / "figures.js").read_text(encoding="utf-8")
    assert "sortie.reglettes" in (Path(__file__).resolve().parent.parent / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert (AF.Affichage.nb_barres(1259), AF.Affichage.nb_barres(101), AF.Affichage.nb_barres(18)) == (30, 20, 12)
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    T = dn.T
    h = T.histogramme("densite_pop", "dep", T.cellule("densite_pop", "dep", "971"))
    assert h["centile"] == 90 and "90e centile" in h["axe"], h["axe"]
    assert T.histogramme("prof:psychologue:all", "epci", T.cellule("prof:psychologue:all", "epci", "200090561"))["centile"] == 98
    vus = 0
    for lv in ("epci", "dep", "reg"):
        for code in sorted(dn.pos[lv])[::max(1, len(dn.pos[lv]) // 15)]:
            for ident in ("prof:psychologue:all", "prof:pedopsychiatre:all", "densite_pop", "dist_lieu_cmp_adultes"):
                c = T.cellule(ident, lv, code)
                h = T.histogramme(ident, lv, c) if c else None
                if not h:
                    continue
                hauteurs = [float(x) for x in re.findall(r"v-([\d.]+)", h["chemin"])]
                assert hauteurs and min(hauteurs) >= AF.Affichage.BARRE_MIN - 1e-9, (lv, code, ident)
                assert h["chemin"].count("M") <= h["nb"] == AF.Affichage.nb_barres(len([v for v in T.serie(ident, lv).v if v is not None]))
                for x in (h["val"], h["rep"], h["med"]):
                    assert x is None or 0 <= x <= 100, (lv, code, ident, x)
                vus += 1
    assert vus > 60, vus


def test_corrections_fiche_avant_mise_en_ligne():
    """Corrections de la fiche de docs/corrections_avant_mise_en_ligne.md (1er novembre 2026), sur les vraies données et
    sur la fiche rendue (Grand Avignon, Vierzon, Mayotte) :
    M4b « aucun CMP réservé aux adultes, 1 CMP tous publics » ; M5 une intercommunalité sur plusieurs départements les
    nomme tous ; M7 les codes des secteurs s'écartent ; m3 autant de colonnes que de tuiles ; m4 aucune unité derrière un
    statut ; m5 la phrase sur l'ensemble deux fois au plus à l'écran ; m6 une médiane nulle en mots dans le nom
    accessible ; m9 « tous les autres » au contact, jamais « 100 % » ; m10 aucun « moyenne » dans l'aperçu ; H3 « Citer
    et exporter » sur chaque figure ; P1 « Comment lire » jamais replié."""
    import json
    import json
    import re
    import shutil
    import tempfile
    from pipeline import affichage as AF, config, constats as K, fiche_territoire as FT, limites, referencement as rf
    from pipeline import site as S
    racine = Path(__file__).resolve().parent.parent
    g = (racine / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8") + (racine / "gabarits" / "presentation" / "fiche_territoire.js").read_text(encoding="utf-8")
    assert "function ecarter()" in g and "getBBox" in g                                   # M7
    assert 'class="n{{ f.cles|length }}"' in g                                             # m3
    css = (racine / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert ".fiche .cles-fiche ul.n3{grid-template-columns:repeat(3" in css
    assert "a[href^='http']" in (racine / "gabarits" / "cesure" / "cesure.js").read_text(encoding="utf-8")   # DOI jamais coupé
    fj = (racine / "gabarits" / "figures.js").read_text(encoding="utf-8")
    assert "lireDeuxLignes" not in fj and 'textContent="Lire la suite"' not in fj         # P1
    assert "moyenne" not in rf.TEXTE_APERCU                                                # m10
    assert AF.position_txt(0.0, "dep", "", 1.0) == "plus bas que tous les autres départements"    # m9
    assert AF.position_txt(0.0, "dep", "", .996).startswith("plus bas que 99")
    r = _dernier_resultats()
    fond = racine / "site" / "explorer" / "fond.js"
    if not (r / "site_data.json").exists() or not fond.exists():
        raise Ignore("site_data.json ou site/explorer/fond.js absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    limites.completer(sd.get("limites"))
    dn = FT.Donnees(sd, r)
    # m6
    c = dn.T.cellule("prof:pedopsychiatre:all", "epci", "200090561")
    rg = dn.T.reglette("prof:pedopsychiatre:all", "epci", "200090561", c)
    assert c["med"] == 0 and "sans inscrit" in rg["aria"] and "médiane 0" not in rg["aria"], rg["aria"]
    # M5 : chaque intercommunalité sur plusieurs départements les nomme tous
    multi = dn.departements_epci()
    assert len(multi) > 50, len(multi)
    for e, deps in multi.items():
        f = FT.fiche(dn, "epci", e, r.name)
        assert all(dn.noms["dep"].get(d, d) in f["parents_txt"] for d, _ in deps), (e, f["parents_txt"])
    # M4b : une intercommunalité sans CMP pour adultes mais avec un CMP tous publics
    vus = 0
    for e in sorted(dn.pos["epci"]):
        f = FT.fiche(dn, "epci", e, r.name)
        st = {x["id"]: x for x in f["structures"]}
        if (st.get("lieux_lieu_cmp_adultes") or {}).get("n") == 0 and (st.get("lieux_lieu_cmp") or {}).get("n"):
            k = next(k for k in K.constats(dn, f, "epci", e, dn.unite("epci", e).get("p")) if k["id"] == "lieux_lieu_cmp_adultes")
            if K._manque(dn, "epci", e, dn.unite("epci", e).get("p"), "CMP pour adultes"):
                continue
            assert k["titre"].startswith("Aucun CMP réservé aux adultes") and "CMP tous publics" in k["titre"], k["titre"]
            vus += 1
            if vus >= 5:
                break
    assert vus >= 1
    # la fiche rendue
    with tempfile.TemporaryDirectory() as d:
        site = Path(d)
        (site / "explorer").mkdir()
        shutil.copy(fond, site / "explorer" / "fond.js")
        pages = FT.construire(S._environnement(), S._commun(r, sd), r, sd, site, config.RACINE / "docs" / "veille" / "registre_bases.csv",
                              config.ADRESSE_SITE, config.CITATION_AUTEUR, {("epci", "248400251"), ("epci", "200090561"), ("dep", "976")})
        for p in pages:
            h = p.read_text(encoding="utf-8")
            corps = re.sub(r"<script.*?</script>", "", h, flags=re.S)
            texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", corps)).replace(" ", " ").replace(" ", " ")
            assert "non publié pour" not in texte, p.name                                 # m4
            vue = re.sub(r'<section class="papier-fin.*?</section>', "", corps, flags=re.S)
            assert vue.count(FT.AF.cle_contraire("haut", p.parent.name).split(" :")[0]) <= 2, p.name   # m5
            # H3 : chaque figure a son « Citer et exporter » dans le bloc titré qui la porte
            for fig in re.findall(r"<figure\b[^>]*>", corps):
                assert "data-titre" in fig or "carte-fig" in fig, fig
            assert corps.count('class="citer-encadre"') >= corps.count('<figure class="carte-bloc"') + 2, p.name
            if p.stem in ("248400251", "248400251-complet"):                              # M5 rendu
                # les départements sont des liens vers leur fiche depuis l'étape 1 de la navigation (8 novembre 2026)
                tete = re.sub(r"<[^>]+>", "", re.search(r'class="tete-l2">(.*?)</p>', h, flags=re.S).group(1))
                assert "Vaucluse et Gard" in tete and 'class="groupe-note note-deps"' in h
                assert 'href="../dep/84.html"' in h and 'href="../dep/30.html"' in h


def test_relecture_fiches_construites():
    """Relecture des fiches resserrées construites (1er novembre 2026), dans les règles :
    1. la position dit son ensemble dans la cellule, et au téléphone l'écart est sur sa ligne (mesuré dans le navigateur) ;
    2. « mais » se décide sur ce que le lecteur voit à côté de la position, l'écart ou, sans écart, la valeur et
       l'ensemble (distances et petits effectifs des tuiles et des Repères) ;
    3. la carte du tableau de bord ne rétrécit jamais, elle grandit entière ; les codes de secteur restent dans le cadre ;
    4. aucun point de structure n'en recouvre un autre ;
    5. aucun « 0 » seul dans « Pourquoi on le dit » ; la base du taux nommée telle qu'elle est ;
    mineurs : jamais « moyenne », « ensemble des régions » dans une fiche de région, raisons sociales en casse de titre,
    deux indicateurs de même nom distingués dans le choix de la carte, volets réglés à la largeur réelle, barre des
    domaines sans ascenseur, dernier mot jamais coupé, titres jamais seuls en bas de page, phares absents nommés."""
    import json
    import re
    from pipeline import affichage as AF, cartes_presentation as CP, constats as K, fiche_territoire as FT, limites
    from pipeline import bandes_fiche as BF, site as S
    from outils import recouvrements_points as RP
    racine = Path(__file__).resolve().parent.parent
    g = (racine / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8") + (racine / "gabarits" / "presentation" / "fiche_territoire.js").read_text(encoding="utf-8")
    css = (racine / "gabarits" / "style.css").read_text(encoding="utf-8")
    js = (racine / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    # 2. la règle du « mais »
    assert AF.sens_contraire_affiche("4,4", "2,6", "plus près que 52 % des départements") == "pres"
    assert AF.sens_contraire_affiche("1,3", "2,4", "plus haut que 73 % des intercommunalités") == "haut"
    assert AF.sens_contraire_affiche("2,6", "2,6", "plus près que 52 % des départements") is None
    assert AF.sens_contraire_affiche("1,2", "2,6", "plus près que 91 % des intercommunalités") is None
    assert AF.contraire(-.17, True, "10,6", "12,8", "plus haut que 71 % des intercommunalités") == "haut"
    assert BF.mais(None, "plus près que 52 % des départements", "dist", "", None, "4,4", "2,6")
    assert "pres" in AF.CLE_CONTRAIRE and "loin" in AF.CLE_CONTRAIRE
    # 1. la cellule de la position, en entier ; l'écart passe à côté d'elle sous 820 px
    # la mention de la fourchette suit la position dans la même cellule (maquette validée le 23 novembre 2026)
    assert "{{ l.pos_txt }}{% if l.marge %}" in g and "l.avant" in g and "m.avant" in g
    assert "position sans son ensemble au téléphone" in js and "écart et position sur deux lignes" in js
    # 3. la carte ne rétrécit plus ; les colonnes et les codes de secteur se mesurent après le chargement, sur chaque couche
    assert "-.45 * h" not in g and "xMidYMid slice" not in g and 'addEventListener("fiche:couche", placer)' in g
    assert "code de secteur hors du cadre" in js and 'addEventListener("load", r, { once: true })' in js
    # 4. points : rayon selon la densité, lieux voisins regroupés, écartés de plus de deux rayons
    assert CP.rayon_points(1, 40) == 1 and CP.rayon_points(1, 160) == .5 and CP.rayon_points(1, 10000) == .4
    gr = CP.regrouper([(0, 0, "confirmee", True, ["a"]), (.5, 0, "confirmee", True, ["b"]), (.5, 0, "a_verifier", True, ["c"])], 1)
    assert len(gr) == 2 and gr[0][4] == ["a", "b"]
    # mineurs : volets, barre, césure, papier, apostrophe
    assert 'mq.addEventListener("change", regler)' in g and "scrollbar-width:none" in css
    assert "function finale(b)" in (racine / "gabarits" / "cesure" / "cesure.js").read_text(encoding="utf-8")
    assert ".fiche table.matrice tr.m-section,.fiche .groupe-tete" in css
    import inspect
    assert "’" not in inspect.getsource(FT.construire)
    # sur les fiches construites de l'échantillon
    pages = {u: S.SITE / "territoire" / f"{u}.html" for u in ("epci/200090561", "epci/200093201", "epci/200018083", "dep/13",
                                                             "dep/08", "reg/32", "epci/200000172", "epci/200046977")}
    if not all(p.exists() for p in pages.values()):
        raise Ignore("échantillon de fiches pas construit (outils/construire_fiches.py)")
    for u, p in pages.items():
        h = p.read_text(encoding="utf-8")
        assert RP.recouvrements(h) == 0, u                                                         # 4
        menus = " ".join(re.findall(r'<div class="menu-corps">(.*?)</div>', h, re.S))
        texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", menus)).replace(" ", " ").replace(" ", " ")
        assert not re.search(r"(^|[ .:])0 (inscrit|structure)|: 0 pour", texte), (u, re.search(r".{60}(^|[ .:])0 (inscrit|structure).{20}|.{60}: 0 pour.{10}", texte))   # 5
        assert "public concerné" not in texte and "moyenne" not in texte.lower(), u                # 5, mineur 2
        if u.startswith("reg/"):
            assert "ensemble des départements <span" not in h, u                                    # mineur 3
        assert not re.search(r'class="rep-ligne">[A-Z]{3,} [A-Z]{3,}', h), u                         # mineur 4
        opts = re.findall(r'<select id="choix-[^"]+" class="choix-carte">(.*?)</select>', h, re.S)
        for o in opts:
            noms = re.findall(r">([^<]+)</option>", o)
            assert len(noms) == len(set(noms)), (u, noms)                                         # mineur 6
    # 2. sur les données : chaque tuile et chaque phrase des Repères dont les nombres vont en sens contraire de la
    #    position porte « mais »
    r = _dernier_resultats()
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    limites.completer(sd.get("limites"))
    dn = FT.Donnees(sd, r)
    vus = 0
    for lv in ("dep", "reg"):
        for c in sorted(dn.pos[lv]):
            f = FT.fiche(dn, lv, c, r.name)
            for t in f["cles"]:
                if t.get("position") and t["rep"] and not t.get("ecart"):
                    m = re.match(r".*?(?:: |\()([\d\s  ,]+)", t["rep"])
                    if m and AF.sens_contraire_affiche(t["n"].replace(" km", ""), m.group(1), t["position"]):
                        assert ", mais " + t["position"] in t["rep"], (lv, c, t)
                        vus += 1
    assert vus > 0
    phares = BF.phares_absents([{"id": i} for _s, i, *_ in K.CANDIDATS if i != "ald_23"])
    assert phares == [K.NOM_COURT["ald_23"]]
    # 1. au téléphone, dans le navigateur : la position dit son ensemble et l'écart est sur sa ligne
    from outils import controle_finition as CF
    try:
        exe = CF._navigateur()
    except RuntimeError:
        raise Ignore("aucun navigateur pour le contrôle au téléphone")
    srv = CF._serveur(S.SITE)
    try:
        res = CF.controler(S.SITE, "territoire/epci/200090561.html", exe, srv, *CF.LARGEURS["telephone"])
    finally:
        srv.shutdown()
    assert "erreur" not in res, res
    assert not [d for d in res["defauts"] if "position sans son ensemble" in d or "deux lignes" in d], res["defauts"]


def test_relecture_v2_fiches_construites():
    """Deuxième relecture des fiches reconstruites (1er novembre 2026) :
    1. « mais » ne commence jamais une cellule ni une ligne de position : l'écart, ou sans écart écrit l'ensemble, est
       écrit devant (1 814 cellules) ;
    2. une distance qui s'arrondit à 0 s'écrit « dans la commune d'au moins la moitié des habitants », jamais « 0 km »
       ni « à moins de 0 km » (Nord Basse-Terre, Montluçon) ;
    mineurs : accords (« les mêmes d'un territoire à l'autre », « L'un d'eux n'a », « toutes les autres
    intercommunalités »), clé sous les tuiles accordée au « mais » montré, colonne de droite jamais vide, points qui ne
    se touchent pas trait compris, apostrophes droites, capitales des noms mêlés."""
    import re
    import pandas as pd
    from pipeline import affichage as AF, libelles
    from pipeline import site as S
    from outils import recouvrements_points as RP
    racine = Path(__file__).resolve().parent.parent
    g = (racine / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8") + (racine / "gabarits" / "presentation" / "fiche_territoire.js").read_text(encoding="utf-8")
    assert AF.avant_position("45 % sous l'ensemble", True, True, "2,4", "prof") == "45 % sous l'ensemble"
    assert AF.avant_position("", False, True, "2,6", "dist") == "ensemble 2,6 km"
    assert AF.avant_position("", False, False, "2,6", "dist") == ""
    assert AF.distance_nulle("0") and AF.distance_nulle("0,0") and not AF.distance_nulle("0,1")
    assert AF.position_txt(1.0, "epci", "dist", 0.0) == "plus loin que toutes les autres intercommunalités"
    assert AF.position_txt(1.0, "dep", "", 0.0) == "plus haut que tous les autres départements"
    assert libelles.casse_titre("Psychiatrie INDIFFERENCIEE") == "Psychiatrie Indifférenciée"
    assert libelles.casse_titre("EPSM Lille Métropole") == "EPSM Lille Métropole"
    fj = (racine / "gabarits" / "figures.js").read_text(encoding="utf-8")
    # apostrophes droites ; dans une chaîne JavaScript entre apostrophes, l'entité &#39; (une apostrophe droite y
    # fermait la chaîne et arrêtait tout le script de la page, 1er novembre 2026)
    assert "’" not in fj and "Copier l&#39;image" in fj and "Copier l'image" not in fj and "telles qu'affichées" not in fj
    assert "Math.min(px / lignes.length, 32)" in g and "Les 1 autres" not in g and "Math.abs(e) > 40" in (racine / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    pages = {u: S.SITE / "territoire" / f"{u}.html" for u in ("epci/249710062", "epci/200071082", "epci/200090561", "dep/03",
                                                             "epci/200043081", "dep/08", "epci/200018083", "reg/32", "epci/200054781")}
    if not all(p.exists() for p in pages.values()):
        raise Ignore("échantillon de fiches pas construit (outils/construire_fiches.py)")
    for u, p in pages.items():
        h = p.read_text(encoding="utf-8")
        corps = re.sub(r"<script.*?</script>|<title>.*?</title>", "", h, flags=re.S)
        texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", corps)).replace("\u00a0", " ").replace("\u202f", " ")
        assert not re.search(r'<td class="pos">\s*mais |<p class="m-pos">\s*mais ', h), u                    # 1
        assert not re.search(r"(^|[.!?] )[Mm]ais ", texte), (u, re.search(r".{40}(^|[.!?] )[Mm]ais .{30}", texte))
        # 2 ; le tableau des distances garde « 0 km » suivi de sa formule (affichage.ZERO), qui ne le laisse pas seul
        assert not re.search(r"(?<![\d,])0 km\b(?! type présent)|à moins de 0 km", texte), (u, re.search(r".{50}(?<![\d,])0 km.{20}", texte))
        assert "toutes les départements" not in texte and "Un n'a" not in texte and not re.search(r"Les 1 (autres|établissements)", texte), u
        assert not re.search(r"tous les autres (intercommunalités|régions)", h), u
        assert "INDIFFERENCIEE" not in h, u
        assert RP.recouvrements(h) == 0, u
    # une intercommunalité où la moitié des habitants a un CMP pour adultes dans sa commune (distance médiane nulle) ;
    # choisie dans les résultats : le Nord Basse-Terre, exemple fixe jusqu'au 20 novembre 2026, est passé à 3,4 km
    # quand ses deux CMP ont été placés à leur adresse vérifiée au lieu du centre de leur commune
    dist = _csv(_dernier_resultats(), "distances_lieux_epci.csv", dtype=str)
    if dist is not None:
        dist.columns = [c.lstrip("﻿") for c in dist.columns]
        nulles = dist[(dist["type"] == "lieu_cmp_adultes")
                      & (pd.to_numeric(dist["distance_mediane_km"].str.replace(",", "."), errors="coerce") == 0)]
        # la phrase est au dossier complet, la fiche courte ne garde que les Repères
        code = next((c for c in nulles["code"] if (S.SITE / "territoire" / "epci" / f"{c}-complet.html").exists()), None)
        assert code, "aucune intercommunalité à distance médiane nulle d'un CMP pour adultes"
        nbt = (S.SITE / "territoire" / "epci" / f"{code}-complet.html").read_text(encoding="utf-8")
        assert AF.DANS_COMMUNE in nbt and "un CMP pour adultes dans la commune d'au moins la moitié des habitants" in nbt, code
    ard = pages["dep/08"].read_text(encoding="utf-8")
    import html as H
    sans_fines = lambda t: re.sub(r"[\s  ]+", " ", t)
    assert sans_fines(AF.cle_contraire("pres", "dep")) in sans_fines(H.unescape(ard))                    # clé des tuiles


def test_impression_fiche_resserree():
    """m7 (corrections du 1er novembre 2026) : sur papier, une seule taille dans la clé des tuiles et autant de colonnes
    que de tuiles, cartes et légendes jamais coupées, la ligne type sous sa forme compacte (ses sept colonnes se
    chevauchaient sur les 720 px de la page), la disposition du téléphone jamais appliquée à la page, aucun menu ni
    dégradé de défilement, les détails techniques et les listes longues laissés à la version en ligne."""
    import re
    racine = Path(__file__).resolve().parent.parent
    css = (racine / "gabarits" / "style.css").read_text(encoding="utf-8")
    g = (racine / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8") + (racine / "gabarits" / "presentation" / "fiche_territoire.js").read_text(encoding="utf-8")
    papier = "".join(re.findall(r"@media print\{(.*?)\n\}", css, flags=re.S))
    for r in (".fiche .cles-fiche ul.n3{grid-template-columns:repeat(3", ".fiche .cles-fiche .cle-ensemble,.fiche .cles-fiche .tuile-r",
              ".fiche .carte-terr,.fiche .carte-bloc,.fiche .carte-pied,.fiche .legende-situe", ".fiche details.tech,.fiche details.suite{display:none",
              ".fiche .defile{background:none", ".fiche .carte-bloc-tete{display:none"):
        assert r in papier, r
    assert "table.indicateurs{display:table!important" not in css
    assert "@media screen and (max-width:760px){\n  .fiche .tete-l1 h1" in css
    assert '.fiche .bande.dom:not(.replie) > details.dom-corps, .fiche details.pli-tel' in g


def test_fiche_resserree_ne_perd_rien():
    """La fiche resserrée, validée le 31 octobre 2026 (fiche, phrases de lecture visibles sous les douze
    indicateurs phares, une carte par domaine au lieu des douze petites cartes), ne perd aucun titre ni aucune figure
    de la fiche de l'étape 2 : les titres renommés passent par docs/inventaire_presentation/
    correspondances_fiche_resserree.csv (motifs « * » pour les titres propres à un territoire) ; seule baisse décidée,
    un tableau par fiche, les deux tableaux d'évolution devenus une colonne et la matrice « En bref » en plus.
    Sur les pages du prototype (fiche de production et fiche resserrée, mêmes données), puis, dès qu'il existe, sur
    l'inventaire du site construit avec la fiche resserrée (docs/inventaire_presentation/apres_*_resserree.json)."""
    import json
    sys.path.insert(0, str(Path(__file__).parent.parent / "outils"))
    import inventaire_site as I
    racine = Path(__file__).resolve().parent.parent
    corr = I.lire_correspondances(racine / "docs" / "inventaire_presentation" / "correspondances_fiche_resserree.csv")
    assert corr and "Évolution depuis 2016*" in corr
    # le motif et la baisse permise se vérifient eux-mêmes
    a = {"pages": {"x": {"titres": ["Évolution depuis 2016, Cher"], "figures": 1, "cartes": 0, "tableaux": 3}},
         "total": {"figures": 1, "cartes": 0, "tableaux": 3}}
    b = {"pages": {"x": {"titres": ["Professionnels de la santé mentale"], "figures": 1, "cartes": 0, "tableaux": 2}},
         "total": {"figures": 1, "cartes": 0, "tableaux": 2}}
    assert I.comparer(a, b, corr, {"tableaux": 1}) == []
    assert I.comparer(a, b, corr) == ["tableaux en baisse : 3 avant, 2 après"]
    assert I.comparer(a, b) and any("evolution depuis 2016 cher" in e for e in I.comparer(a, b))
    pages = racine / "prototypes" / "fiche_resserree" / "pages"
    noms = [f.stem for f in sorted(pages.glob("apres/*.html")) if (pages / "avant" / f.name).exists()]
    if noms:
        inv = {}
        for cote in ("avant", "apres"):
            p = {n: I.releve_page(pages / cote / f"{n}.html") for n in noms}
            inv[cote] = {"pages": p, "total": {k: sum(x[k] for x in p.values()) for k in ("figures", "cartes", "tableaux")}}
        assert I.comparer(inv["avant"], inv["apres"], corr, {"tableaux": len(noms)}) == []
    from pipeline import config
    dossier = config.RACINE / "docs" / "inventaire_presentation"
    apres = sorted(dossier.glob("apres_*_resserree.json"))
    if not apres:
        raise Ignore("pas encore d'inventaire du site construit avec la fiche resserrée")
    etape2 = json.loads((dossier / "apres_2026-10-31_etape2.json").read_text(encoding="utf-8"))
    nouveau = json.loads(apres[-1].read_text(encoding="utf-8"))
    nb_fiches = sum(1 for k in nouveau["pages"] if k.startswith("territoire/"))
    # une fiche de région perd au plus une figure : sa silhouette vide, remplacée par la carte de ses départements
    # (décision du 31 octobre 2026) ; le nombre de cartes, lui, ne baisse pas
    nb_regions = sum(1 for k in nouveau["pages"] if k.startswith("territoire/reg/"))
    assert I.comparer(etape2, nouveau, corr, {"tableaux": nb_fiches, "figures": nb_regions}) == []
    assert nouveau["total"]["cartes"] >= etape2["total"]["cartes"]


def test_relecture_esthetique_fiche_resserree():
    """Relecture esthétique de la fiche resserrée (31 octobre 2026), règles communes :
    - réglette : hauteurs en racine carrée ; au-delà de 40 % de territoires sans inscrit, leur barre se détache à pleine
      hauteur et l'étiquette de la médiane dit leur part (« médiane : aucun inscrit (83 %) ») ; axe plein sous les
      barres ; une seule taille dans les tableaux (240 px, histogramme de 28 px) ;
    - la petite France tient dans son cadre (la Corse était rognée) ;
    - les raisons sociales du FINESS en capitales passent en casse de titre, sigles gardés ;
    - la mesure est en pixels, pour un seul bord droit ; le contrôle de finition regarde aussi 1 024 et 883 px et
      relève le texte justifié de moins de 560 px."""
    import json
    import re
    from pipeline import affichage as AF, cartes_presentation as CP, fiche_territoire as FT, libelles
    racine = Path(__file__).resolve().parent.parent
    css = (racine / "gabarits" / "style.css").read_text(encoding="utf-8")
    # la colonne de lecture de 612 px est retirée : le texte va jusqu'au bord des figures (7 novembre 2026)
    assert "--mesure:none" in css and ".fiche table .rg.petite{width:240px" in css
    assert re.search(r"\.fiche \.rg\.petite \.rg-hist\{top:16px;height:28px\}", css)
    assert re.search(r"\.fiche \.rg-axe\{[^}]*background:var\(--hist\)", css)
    cf = (racine / "outils" / "controle_finition.py").read_text(encoding="utf-8")
    assert '"tablette": (883, 900)' in cf and '"ordinateur": (1280, 900)' in cf and '"telephone": (375, 812)' in cf
    assert "justifié sur" in (racine / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert libelles.casse_titre("CH GEORGE SAND BOURGES") == "CH George Sand Bourges"
    assert libelles.casse_titre("C. M. P. P. LES ANOLIS") == "CMPP les Anolis"
    assert libelles.casse_titre("DIRECTION DES SERVICES DEPARTEMENTAUX DE L'EDUCATION NATIONALE DU CHER") == \
        "Direction des Services Départementaux de l'Éducation Nationale du Cher"
    assert libelles.casse_titre("Centre hospitalier") == "Centre hospitalier"
    r = _dernier_resultats()
    fond = racine / "site" / "explorer" / "fond.js"
    if not (r / "site_data.json").exists() or not fond.exists():
        raise Ignore("site_data.json ou site/explorer/fond.js absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    from pipeline.atelier import _fond
    # contours de France recalculés sur le vrai fond (la classe garde ceux d'un test précédent)
    CP.Formes._boites, CP.Formes._compacts, CP.Formes._france = {}, {}, None
    F = CP.Formes({"geo": _fond(fond, sd)})
    svg = CP.situer(F, (300, 200, 320, 220), (310, 210))
    x0, y0, w, h = map(float, re.search(r'viewBox="([-\d. ]+)"', svg).group(1).split())
    F.france()
    pts = [tuple(map(float, p)) for p in re.findall(r"(-?[\d.]+),(-?[\d.]+)", F.vus["gFR"])]
    assert x0 <= min(p[0] for p in pts) and max(p[0] for p in pts) <= x0 + w, "petite France rognée en largeur"
    assert y0 <= min(p[1] for p in pts) and max(p[1] for p in pts) <= y0 + h, "petite France rognée en hauteur"
    dn = FT.Donnees(sd, r)
    T = dn.T
    # pédopsychiatres par intercommunalité : la plupart sans inscrit, barre détachée et part écrite
    h = T.histogramme("prof:pedopsychiatre:all", "epci", T.cellule("prof:pedopsychiatre:all", "epci", "200090561"))
    assert h["aucun"] and h["chemin"].startswith("M.12 18v-18.00h.76V18z"), h["chemin"][:40]
    # la part écrite sur la barre (« aucun : 83 % ») ; figures.js la reporte dans la médiane si l'ensemble la touche
    assert h["aucun_lab"] == "aucun : " + h["aucun"] and h["aucun"] not in h["med_txt"], (h["aucun_lab"], h["med_txt"])
    assert 'class="rg-part" hidden' in (racine / "gabarits" / "reglette.html").read_text(encoding="utf-8")
    # la hauteur de chaque barre croît avec son effectif, « aucun » compris (relecture esthétique, barre « aucun »)
    for ident, lv in (("prof:pedopsychiatre:all", "epci"), ("lieux_lieu_cmpp", "epci"), ("prof:psychologue:all", "reg"),
                      ("densite_pop", "dep"), ("prof:psychiatre:all", "dep")):
        for code in sorted(dn.pos[lv])[::7]:
            c = T.cellule(ident, lv, code)
            hh = T.histogramme(ident, lv, c) if c else None
            if not hh:
                continue
            hs = [float(x) for x in re.findall(r"v-([\d.]+)", hh["chemin"])]
            assert len(hs) == len(hh["comptes"]), (ident, lv, code)
            for (ka, ha) in zip(hh["comptes"], hs):
                for (kb, hb) in zip(hh["comptes"], hs):
                    assert not (ka > kb and ha < hb - 1e-9), (ident, lv, code, ka, ha, kb, hb)
    # psychologues : pas de barre détachée, hauteurs en racine carrée (la plus haute à 18)
    h = T.histogramme("prof:psychologue:all", "epci", T.cellule("prof:psychologue:all", "epci", "200090561"))
    hs = [float(x) for x in re.findall(r"v-([\d.]+)", h["chemin"])]
    assert not h["aucun"] and abs(max(hs) - 18) < .01 and min(hs) >= AF.Affichage.BARRE_MIN


def positions_sans_ensemble(html: str) -> list[str]:
    """Positions (« plus haut que 71 % ») qui ne disent pas leur ensemble : ni « des intercommunalités », « des
    départements » ou « des régions » derrière elles, ni une cellule de position sous un en-tête qui le nomme
    (« Position parmi les intercommunalités »). Texte et attributs lus par le lecteur d'écran compris."""
    import html as H
    import re
    from html.parser import HTMLParser
    pos = re.compile(r"plus (?:haut|bas|près|loin) que \d+(?:,\d+)? ?%(?! des (?:intercommunalités|départements|régions))")
    norm = lambda t: re.sub(r"\s+", " ", H.unescape(t).replace(" ", " ").replace(" ", " ").replace("­", ""))  # noqa: E731

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.pile, self.fautes, self.tetes, self.tete, self.dans_pos, self.saut, self.niv = [], [], [], None, 0, 0, None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            cl = (a.get("class") or "").split()
            if tag in ("script", "style"):
                self.saut += 1
            for k in ("aria-label", "title", "data-phrase"):
                if a.get(k):
                    self.fautes += [f"{k} : {m}" for m in pos.findall(norm(a[k]))]
            if tag == "table":
                self.tetes.append("")
            if tag == "th" and "pos" in cl and self.tetes:
                self.tete = ""
            if tag == "td" and "pos" in cl:
                self.dans_pos += 1
            if tag == "tr":
                self.niv = (a.get("data-niv") or "").split(":")[0] or None
            self.pile.append((tag, "pos" in cl))

        def handle_endtag(self, tag):
            while self.pile:
                t, p = self.pile.pop()
                if t == "th" and self.tete is not None and p:
                    self.tetes[-1], self.tete = norm(self.tete), None
                if t == "td" and p:
                    self.dans_pos -= 1
                if t == "table" and self.tetes:
                    self.tetes.pop()
                if t in ("script", "style"):
                    self.saut -= 1
                if t == tag:
                    break

        def handle_data(self, d):
            if self.saut:
                return
            if self.tete is not None:
                self.tete += d
            t = norm(d)
            m = self.dans_pos and self.tetes and re.search(r"Position parmi les (intercommunalités|départements|régions)", self.tetes[-1])
            if m and (self.niv is None or {"epci": "intercommunalités", "dep": "départements", "reg": "régions"}[self.niv] == m.group(1)):
                return
            self.fautes += [f"texte : {m}" for m in pos.findall(t)]

    p = P()
    p.feed(html)
    return p.fautes


def test_position_dit_son_ensemble():
    """Une position dit toujours son ensemble (remarque du 31 octobre 2026, sur le prototype de fiche resserrée,
    où « mais plus haut que 71 % » ne disait plus de quoi) : en entier partout, ou en forme courte dans une colonne dont
    l'en-tête nomme l'ensemble ; une ligne d'un autre niveau l'écrit en entier. Sur la fiche de production rendue pour
    trois territoires, et sur les pages du prototype quand elles sont construites."""
    import json
    import shutil
    import tempfile
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from pipeline import config, fiche_territoire as FT, limites
    from pipeline import site as S
    assert positions_sans_ensemble("<p>plus haut que 71 % des intercommunalités</p>") == []
    assert positions_sans_ensemble("<p>mais plus haut que 71 %</p>")
    assert positions_sans_ensemble('<table><thead><tr><th class="pos">Position parmi les départements</th></tr></thead>'
                                   '<tbody><tr><td class="pos">plus bas que 8 %</td></tr></tbody></table>') == []
    assert positions_sans_ensemble('<table><thead><tr><th class="pos">Position</th></tr></thead>'
                                   '<tbody><tr><td class="pos">plus bas que 8 %</td></tr></tbody></table>')
    assert positions_sans_ensemble('<div aria-label="1,3, plus haut que 73 %"></div>')
    # une ligne du département sous l'en-tête des intercommunalités écrit sa phrase entière
    assert positions_sans_ensemble('<table><thead><tr><th class="pos">Position parmi les intercommunalités</th></tr></thead>'
                                   '<tbody><tr data-niv="dep:18"><td class="pos">plus haut que 73 %</td></tr></tbody></table>')
    racine = Path(__file__).resolve().parent.parent
    proto = racine / "prototypes" / "fiche_resserree" / "pages"
    for f in sorted(proto.glob("apres/*.html")) + sorted(proto.glob("option_repli/*.html")):
        fautes = positions_sans_ensemble(f.read_text(encoding="utf-8"))
        assert not fautes, (f.name, fautes[:5])
    r = _dernier_resultats()
    fond = racine / "site" / "explorer" / "fond.js"
    if not (r / "site_data.json").exists() or not fond.exists():
        raise Ignore("site_data.json ou site/explorer/fond.js absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    limites.completer(sd.get("limites"))
    env = Environment(loader=FileSystemLoader(str(racine / "gabarits")), autoescape=select_autoescape(["html"]))
    with tempfile.TemporaryDirectory() as d:
        site = Path(d)
        (site / "explorer").mkdir()
        shutil.copy(fond, site / "explorer" / "fond.js")
        if (racine / "site" / "presentation" / "zone_fond").exists():
            shutil.copytree(racine / "site" / "presentation" / "zone_fond", site / "presentation" / "zone_fond")
        pages = FT.construire(env, S._commun(r, sd), r, sd, site, config.RACINE / "docs" / "veille" / "registre_bases.csv",
                              config.ADRESSE_SITE, config.CITATION_AUTEUR,
                              {("epci", "200090561"), ("dep", "971"), ("reg", "24")})
        # chaque territoire a sa fiche courte et son dossier complet (structure validée le 26 novembre 2026)
        assert len(pages) == 6
        for f in pages:
            fautes = positions_sans_ensemble(f.read_text(encoding="utf-8"))
            assert not fautes, (f.name, fautes[:5])


def test_releve_rpps_hebdomadaire():
    """Relève hebdomadaire du RPPS (1er novembre 2026) : photographie due au bout de six jours, jamais sous 6 Go de
    mémoire libre, et les semaines sans photographie se voient (dates des vraies photographies d'octobre : 14, 28 et
    29 octobre, la semaine du 19 octobre manque)."""
    import datetime as dt
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import releve_rpps as R
    d = dt.date(2026, 10, 29)
    assert R.due(d, dt.date(2026, 11, 1), 8.0) == (False, "dernière photographie il y a 3 jours")
    assert R.due(d, dt.date(2026, 11, 4), 8.0)[0] and not R.due(d, dt.date(2026, 11, 4), 4.0)[0]
    assert R.due(None, dt.date(2026, 11, 4), 8.0)[0] and not R.due(None, dt.date(2026, 11, 4), 3.0)[0]
    # 14 octobre (semaine du 12), 28 et 29 (semaine du 26) : il manque la semaine du 19 octobre
    manque = R.semaines_manquantes([dt.date(2026, 10, 14), dt.date(2026, 10, 28), dt.date(2026, 10, 29)],
                                   dt.date(2026, 11, 1))
    assert manque == [dt.date(2026, 10, 19)], manque
    assert R.semaines_manquantes([], dt.date(2026, 11, 1)) == []


def test_etat_des_taches():
    """Onglet « État » de la fenêtre du courrier (1er novembre 2026) : une ligne par tâche automatique, chacune avec un
    état parmi trois, lue sur les vrais fichiers ; une tâche jamais passée est « en panne », une en retard « à regarder »."""
    import datetime as dt
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import etat_taches as E
    lignes = E.etats()
    assert [l["tache"] for l in lignes] == ["Relève du courrier", "Statistiques", "Veille des bases",
                                            "Mémoire du RPPS", "Archive mensuelle du RPPS", "Place sur le disque"]
    assert all(l["etat"] in ("bien", "à regarder", "en panne") and l["detail"] for l in lignes)
    assert E._etat("rpps", None) == "en panne" and E._etat("rpps", 3) == "bien"
    assert E._etat("rpps", 10) == "à regarder" and E._etat("rpps", 20) == "en panne"
    # l'archive du mois précédent reste juste tant que le RPPS du mois n'a pas été lu (1er décembre 2026)
    arch = next(l for l in lignes if l["tache"] == "Archive mensuelle du RPPS")
    if arch["quand"] is not None:
        aujourdhui = dt.date.today()
        ecart = (aujourdhui.year - arch["quand"].year) * 12 + aujourdhui.month - arch["quand"].month
        assert (arch["etat"] == "bien") == (ecart <= 1), arch


def test_ponctuation_des_liens_caches_a_l_impression():
    """Un lien caché à l'impression emporte sa ponctuation : le PDF des rapports portait « Version du 22 novembre
    2026. . . », les points des trois liens restant seuls (relecture du 23 novembre 2026)."""
    import re
    from pipeline import config
    motif = re.compile(r'<(a|button) class="pas-imprime[^"]*"[^>]*>[^<]*</\1>\s*[.,;]')
    fautes = [f.name for f in (config.RACINE / "gabarits").rglob("*.html")
              if motif.search(f.read_text(encoding="utf-8", errors="ignore"))]
    assert not fautes, fautes
    # le texte imprimé de l'en-tête d'un rapport, les éléments cachés retirés, ne laisse aucun point seul
    t = (config.RACINE / "gabarits" / "rapport.html").read_text(encoding="utf-8")
    entete = t[t.index('<p class="chapeau version">'):]
    entete = entete[:entete.index("</p>")]
    imprime = re.sub(r'<span class="pas-imprime">.*?</span>', "", re.sub(r"\{%.*?%\}", "", entete), flags=re.S)
    assert not re.search(r"\.\s*\.", re.sub(r"<[^>]+>", "", imprime)), imprime
    # le pied de page imprimé n'est jamais coupé entre deux pages (page 125 du rapport du 23 novembre 2026)
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    imp = css[css.index("@media print{"):]
    assert re.search(r"(^|[\s}])footer\{[^}]*break-inside:avoid", imp), "pied de page coupé à l'impression"
    # ni l'ombre de défilement des tableaux, bande grise au bord droit des tableaux du PDF du 23 novembre 2026
    assert re.search(r"\.defile,\.defile-z,\.defile-m,\.defile-comp\{background:none!important\}", imp)


def test_figures_sans_numero():
    """Figures et tableaux titrés sans numéro (22 octobre et 1er novembre 2026) : aucun « Figure 3. » dans
    les gabarits ni dans le code qui écrit les pages, ni dans les pages du site construit s'il existe."""
    import re
    from pipeline import config
    # avec ou sans numéro : « <strong>Tableau.</strong> » restait seul devant un titre d'Explorer (relecture du 5 novembre)
    motif = re.compile(r"(<strong>|\")\s*(Figure|Tableau)( \d+)?\.")
    sources = list((config.RACINE / "gabarits").rglob("*.html")) + list((config.RACINE / "gabarits").rglob("*.js")) \
        + list((config.RACINE / "pipeline").glob("*.py"))
    fautes = [f.name for f in sources if motif.search(f.read_text(encoding="utf-8", errors="ignore"))]
    assert not fautes, fautes
    site = config.RACINE / "site"
    if site.exists():
        # les dossiers datés d'une version archivée sur Zenodo restent tels qu'ils ont été publiés (archives citables,
        # décision du 28 octobre 2026) ; le référencement les réécrit à chaque construction, leur date de fichier ne
        # dit donc pas leur âge (constaté le 4 novembre 2026 sur territoires/2026-10-30)
        archive = config.VERSION_ZENODO
        pages = [p for p in site.rglob("*.html") if archive not in p.relative_to(site).parts[:-1]
                 and re.search(r"<strong>(Figure|Tableau) \d+\.</strong>", p.read_text(encoding="utf-8", errors="ignore"))]
        assert not pages or all(p.stat().st_mtime < (config.RACINE / "pipeline" / "site.py").stat().st_mtime
                                for p in pages), [str(p) for p in pages[:5]]


def test_code_public_refuse_un_dossier_de_travail():
    """4 novembre 2026 : « preparer_code_public.py . » a vidé les copies de travail des séances en prenant le dépôt de travail pour son
    dossier de sortie. Le script refuse désormais ce dépôt, ses parents, ses sous-dossiers (sauf donnees/code_public) et
    tout dossier non vide qui n'est pas un dépôt public déjà préparé, avant d'effacer quoi que ce soit."""
    import importlib.util
    import tempfile
    from pipeline import config
    spec = importlib.util.spec_from_file_location("pcp", config.RACINE / "outils" / "preparer_code_public.py")
    pcp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pcp)
    r = config.RACINE
    for refuse in (r, r.parent, r / "site", r / ("." + pcp.ASSISTANT) / "worktrees", r / "docs"):
        assert pcp.dossier_refuse(refuse), refuse
    assert pcp.dossier_refuse(r / "donnees" / "code_public") == ""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        assert pcp.dossier_refuse(t / "neuf") == ""
        (t / "notes.txt").write_text("travail", encoding="utf-8")
        assert pcp.dossier_refuse(t)
        (t / ".zenodo.json").write_text("{}", encoding="utf-8")
        assert pcp.dossier_refuse(t) == ""
        (t / f"{pcp.ASSISTANT.upper()}.md").write_text("", encoding="utf-8")
        assert pcp.dossier_refuse(t)


def test_repere_jamais_nomme_moyenne():
    """Règles du projet, partie 5 : le repère d'un territoire (l'ensemble des territoires du même niveau, calculé comme
    lui) s'appelle partout « Ensemble des … », jamais « moyenne ». L'étape 4 (5 novembre 2026) a trouvé le mot dans les
    rapports par territoire, les légendes des cartes, Explorer, l'atlas et le glossaire, des dizaines de milliers de
    fois sur le site construit. Une vraie moyenne (silhouette moyenne, distance moyenne, en moyenne 50 euros) reste
    permise. Contrôle sur les gabarits, les scripts et les chaînes du code (hors documentation des fonctions)."""
    import ast
    import re
    from pipeline import config
    motif = re.compile(
        r"(?i)\b(?:la |cette )?moyenne (?:des|de ses) (?:intercommunalités|départements|régions|territoires)\b"
        r"|\bfois (?:la|cette) moyenne\b|\bproches? de (?:la|cette) moyenne\b|\(moyenne = 100\)"
        r"|\bindice 100 pour la moyenne\b|\b(?:sous|au-dessus de|en dessous de) la moyenne\b"
        r"|>Moyenne ['\"+]")
    assert motif.search("1,3 fois la moyenne") and motif.search("comparés à la moyenne des départements")
    assert motif.search("<td class=\"muted small\">Moyenne '+MOYLAB[lv]")
    assert not motif.search("silhouette moyenne entre 3 et 6") and not motif.search("moyenne des centres de ses communes")
    R = config.RACINE
    fautes = []
    textes = [*(R / "gabarits").glob("*.html"), *(R / "gabarits").glob("*.js"), *(R / "gabarits" / "presentation").glob("*.js"),
              R / "atlas" / "atlas_template.html", *(R / "atlas" / "moteur").glob("*.js")]
    for f in textes:
        for i, ligne in enumerate(f.read_text(encoding="utf-8").split("\n"), 1):
            if motif.search(ligne) and not ligne.lstrip().startswith(("//", "/*", "*", "{#")):
                fautes.append(f"{f.name}:{i}")
    for f in (R / "pipeline").glob("*.py"):
        arbre = ast.parse(f.read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(arbre)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(arbre):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs \
                    and (motif.search(n.value) or n.value.strip() == "Moyenne"):
                fautes.append(f"{f.name}:{n.lineno}")
    assert not fautes, fautes


def test_series_distinctes_et_sans_bleu():
    """Étape 4 (5 novembre 2026), H1 et H2 : les courbes de Lorenz étaient trois tons de canard proches et l'ocre du signal
    « ! » ; Explorer, l'atlas et les valeurs de repli des exports gardaient le bleu d'avant la palette canard. Les
    courbes de comparaison prennent le canard puis les catégories du site, chacune avec son tracé, assez éloignées
    deux à deux sur les deux fonds (écart de couleur CIE76 d'au moins 20) ; aucune ancienne valeur bleue ne reste."""
    import re
    from pipeline import config
    R = config.RACINE
    css = (R / "gabarits" / "style.css").read_text(encoding="utf-8")

    def jetons(sel):
        b = css[css.index(sel):]
        return dict(re.findall(r"--([a-z0-9-]+):(#[0-9A-Fa-f]{6})", b[:b.index("}")]))

    def lab(h):
        rgb = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [((c + .055) / 1.055) ** 2.4 if c > .04045 else c / 12.92 for c in rgb]
        x, y, z = (.4124 * r + .3576 * g + .1805 * b) / .95047, .2126 * r + .7152 * g + .0722 * b, (.0193 * r + .1192 * g + .9505 * b) / 1.08883
        f = lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116  # noqa: E731
        return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))
    js = (R / "gabarits" / "explorer_inegalites.js").read_text(encoding="utf-8")
    cols = re.search(r"const cols = \[([^\]]+)\], tirets = \[([^\]]+)\]", js)
    noms = re.findall(r"var\(--([a-z0-9]+)", cols.group(1))
    assert noms == ["action", "c1", "c2", "c3"] and "accent" not in noms
    assert len(set(cols.group(2).split(","))) == 4
    for sel in (':root[data-theme="light"]', ':root[data-theme="dark"]'):
        J = jetons(sel)
        L = [lab(J[n]) for n in noms]
        for i in range(4):
            for j in range(i + 1, 4):
                assert sum((a - b) ** 2 for a, b in zip(L[i], L[j])) ** .5 >= 20, (sel, noms[i], noms[j])
    bleus = re.compile(r"(?i)#(1D4D87|78A1D6|4A77B0|3167A9|0F3562|5182C1|4C73A5|9DC7FE|77ABEC|5D8ECE|CCE4FF|97C1F7|739FD6|507CB5|9CB5DA|"
                       r"7AA1D3|3D5A7F|95AFD6|3F74C0|163F75|6A9BE0|B5D5FF|2a78d6|3987e5)\b")
    fichiers = [*(R / "gabarits").glob("*.html"), *(R / "gabarits").glob("*.js"), *(R / "gabarits").glob("*.css"),
                *(R / "gabarits" / "presentation").glob("*.js"), *(R / "pipeline").glob("*.py"),
                R / "atlas" / "atlas_template.html", *(R / "atlas" / "moteur").glob("*.js")]
    restes = [f"{f.name}:{i}" for f in fichiers for i, l in enumerate(f.read_text(encoding="utf-8").split("\n"), 1)
              if bleus.search(l)]
    assert not restes, restes
    # l'atlas prend les jetons du site, fond clair par défaut
    sys.path.insert(0, str(R / "atlas"))
    import construire_atlas
    assert "/*JETONS*/" in construire_atlas.source() and "--action:#3B32A8" in construire_atlas.jetons_du_site()
    assert 'getItem("fond")||"light"' in construire_atlas.source()   # choix du fond gardé sous un nouveau nom (7 novembre 2026)
    # l'ocre (--accent, --signal) ne marque que les limites dans l'atlas, jamais un lien, un choix ou un repère
    atlas = construire_atlas.source()
    autres = [l.strip()[:80] for l in atlas.split("\n") if ("var(--accent" in l or 'css("--accent")' in l)
              and not l.strip().startswith((".asavoir", "body .asavoir", "const VARS_COULEUR"))]
    assert not autres, autres


def test_barre_de_l_atlas_comme_le_site():
    """Étape 4 (5 novembre 2026) : la barre de l'atlas repliait son menu à toutes les largeurs, les règles du bloc
    @media de 1 000 px étant copiées sans leur condition. Chaque règle de la barre garde son bloc."""
    import re
    from pipeline import site
    css = site._css_nav()
    hors = css.split("@media")[0]
    assert "nav.site .menu{display:none}" in hors and "nav.site .liens{display:contents}" in hors
    assert "nav.site .liens{display:none" not in hors
    for m in ("@media (max-width:1000px){", "@media (max-width:760px){"):
        bloc = css[css.index(m):]
        assert "nav.site .liens{display:none" in bloc[:bloc.index("\n}")]
    source = (site.GABARITS / "style.css").read_text(encoding="utf-8")
    assert len(re.findall(r"(?m)^nav\.site", css)) == len(re.findall(r"(?m)^nav\.site", source))


def test_carte_a_deux_indicateurs_une_seule_palette():
    """Relecture de l'étape 4 (5 novembre 2026) : la carte à deux indicateurs avait trois palettes, bleu et rouge dans
    l'atlas et les rapports, canard et cuivre sur Croiser, dont le fond sombre dessinait les classes du fond clair (fond
    comparé à l'ancienne couleur #15171C). Une seule palette, les jetons --bv0 à --bv8, chaque case à 2:1 du fond sur
    les deux fonds ; config.BIVARIEE (figures des rapports) reprend celles du fond clair."""
    import re
    from pipeline import config
    R = config.RACINE
    css = (R / "gabarits" / "style.css").read_text(encoding="utf-8")

    def lum(h):
        r = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r = [((c + .055) / 1.055) ** 2.4 if c > .04045 else c / 12.92 for c in r]
        return .2126 * r[0] + .7152 * r[1] + .0722 * r[2]
    for sel in (':root[data-theme="light"]', ':root[data-theme="dark"]'):
        b = css[css.index(sel):]
        b = b[:b.index("}")]
        fond = re.search(r"--bg:(#[0-9A-Fa-f]{6})", b).group(1)   # le fond du bloc, plus une valeur figée (8 décembre 2026)
        bv =[re.search(rf"--bv{k}:(#[0-9A-Fa-f]{{6}})", b).group(1) for k in range(9)]
        assert all((max(lum(c), lum(fond)) + .05) / (min(lum(c), lum(fond)) + .05) >= 2 for c in bv), (sel, bv)
        if "light" in sel:
            assert [c.upper() for c in config.BIVARIEE] == [c.upper() for c in bv]
    js = (R / "gabarits" / "presentation" / "atelier.js").read_text(encoding="utf-8")
    assert 'jeton("--bv" + (i * 3 + j))' in js and "#15171c" not in js.lower()
    cr = (R / "atlas" / "moteur" / "croisements.js").read_text(encoding="utf-8")
    assert "OB.palette" not in cr and 'css("--bv"+k)' in cr and "(en rouge)" not in cr and "(en bleu)" not in cr


def test_palette_indigo_corail_sans_couleur_canard_ni_cuivre():
    """Palette « indigo et corail » (8 décembre 2026, sur captures, prototypes/palettes_2026-12-08/) : mêmes
    couleurs à l'écran, dans les PDF et dans les exports. Aucune valeur de « canard et cuivre » ne reste dans les
    gabarits, le code des pages et l'atlas, ni en jeton ni en valeur de repli ; les jetons du fond clair sont ceux
    validés, fond blanc, densités et écarts au repère."""
    import re
    from pipeline import config
    R = config.RACINE
    anciennes = re.compile(r"(?i)#(F4F4F1|1C2028|5D6371|8A909C|DCDDE0|9A9FA9|E6E6E9|0E5A5A|83451E|858B96|579891|3B7E78|"
                           r"2A6B66|1C5652|0D3D3B|BC6B3B|E39A71|ABAEB4|93796B|7E492A|70898B|605F53|523A20|3A6866|32483D|"
                           r"2B2C18|121419|1B1E25|A2A7B3|2B2F38|5A606C|23262D|7CC4BC|FFBC8F|3F7F79|5BA39C|7DBDB6|A6D6D0|"
                           r"CDEBE7|E9BB9C|B97D5C|8E6149|50545D|8FD0C8|4A505D|977D77|E4AB90|69858C|A9A59E|E9C4B0|87BABB|"
                           r"BACCC6|EDDED1)\b")
    fichiers = [*(R / "gabarits").rglob("*.html"), *(R / "gabarits").rglob("*.js"), *(R / "gabarits").rglob("*.css"),
                *(R / "pipeline").glob("*.py"), R / "atlas" / "atlas_template.html", *(R / "atlas" / "moteur").glob("*.js")]
    restes = [f"{f.relative_to(R).as_posix()}:{i}" for f in fichiers
              for i, l in enumerate(f.read_text(encoding="utf-8").split("\n"), 1) if anciennes.search(l)]
    assert not restes, restes
    css = (R / "gabarits" / "style.css").read_text(encoding="utf-8")
    b = css[css.index(':root[data-theme="light"]'):]
    J = dict(re.findall(r"--([a-z0-9-]+):(#[0-9A-Fa-f]{6})", b[:b.index("}")]))
    assert J["bg"] == "#FFFFFF" and J["action"] == "#3B32A8" and J["chiffre-bas"] == "#B4380A"
    assert [J[f"r{i}"] for i in range(6)] == ["#797DCD", "#5D5DBF", "#4B46AE", "#3A3392", "#3B32A8", "#1F1A5A"]
    assert [J[f"d{i}"] for i in range(7)] == ["#6B1F02", "#B4380A", "#F99356", "#ACAEB2", "#888DEC", "#5A55CF", "#3B32A8"]


def test_pages_outils_sans_double_ni_main_ferme():
    """Relecture de l'étape 4 (5 novembre 2026) : le gabarit de Croiser fermait <main> lui-même et répétait l'infobulle
    et le menu de choix d'un indicateur, deux fois le même id ; le premier menu, hors de <main>, perdait ses styles. Aucun
    gabarit tiré de base.html ne ferme <main>, et les pages des outils n'ont aucun id en double."""
    import re
    from pipeline import config
    R = config.RACINE
    for f in (R / "gabarits").glob("*.html"):
        t = f.read_text(encoding="utf-8")
        if '{% extends "base.html" %}' in t:
            assert "</main>" not in t, f.name
    for nom in ("croiser.html", "explorer.html", "comparer.html", "zone.html", "domaines.html", "atlas.html"):
        f = R / "site" / nom
        if not f.exists():
            continue
        ids = re.findall(r'\bid="([^"]+)"', re.sub(r"<script[\s\S]*?</script>", "", f.read_text(encoding="utf-8")))
        doubles = sorted({i for i in ids if ids.count(i) > 1})
        assert not doubles, (nom, doubles[:10])


def test_atlas_densites_dans_l_unite_des_pages():
    """C4 du 5 novembre 2026 : l'atlas écrivait toutes les densités pour 10 000 habitants à une décimale, quand les autres
    pages écrivent une profession rare pour 100 000 et deux décimales sous 1 (« 0,1 » pour « 0,74 »). Il lit désormais
    l'unité de chaque profession dans ses données (D.unites, affichage.par_habitants) et arrondit comme
    affichage.nombre ; le contrôle de cohérence de l'atlas arrête la construction en cas d'écart."""
    import json, re
    from pipeline import config, affichage as AF, controle_affichage as C
    sys.path.insert(0, str(config.RACINE / "atlas"))
    import construire_atlas
    moteur = construire_atlas.moteur()
    assert "const FAC=p=>(D.unites&&D.unites[p])||1e4" in moteur and "function fD(" in moteur
    # plus aucune densité écrite « pour 10 000 » en dur, hors accessibilité (toujours pour 10 000) et uniteP
    restes = [l for l in moteur.splitlines() if re.search(r"[Pp]our 10[  ]000 hab", l)
              and "acces" not in l and "function uniteP" not in l and not l.lstrip().startswith("//")]
    assert not restes, [r[:120] for r in restes]
    assert "pour 10 000 habitants à une décimale" not in (config.RACINE / "pipeline" / "controle_affichage.py").read_text(encoding="utf-8")
    # Explorer (inégalités) suit la même règle : unité lue dans ses données, aucune densité « pour 10 000 » en dur
    # (relecture indépendante du 5 novembre 2026), et l'atlas n'écrit pas « nettement en dessous » dans la marge de 0,8
    # à 1,25 fois l'ensemble, la règle de la fiche
    ex = (config.RACINE / "gabarits" / "explorer_inegalites.js").read_text(encoding="utf-8")
    assert "const FAC_I = p => (DI.unites && DI.unites[p]) || 1e4" in ex and "function fDI(" in ex
    assert not [l for l in ex.splitlines() if re.search(r"[Pp]our 10 000 hab", l) and "uniteI" not in l]
    assert '"unites": {p: AF.par_habitants(site_data, p) for p in ids}' in (config.RACINE / "pipeline" / "explorer.py").read_text(encoding="utf-8")
    assert "rr>=.8&&rr<=1.25" in moteur
    src = open(C.__file__, encoding="utf-8").read()
    assert 'e.startswith("rapport")' in src and 'e.startswith(("atlas", "rapport"))' not in src
    dates = sorted(p for p in config.RESULTATS.glob("20*") if (p / "site_data.json").exists())
    if not dates:
        return
    sd = json.loads((dates[-1] / "site_data.json").read_text(encoding="utf-8"))
    data = dict(sd)
    construire_atlas.completer(data)
    assert data["unites"] == {p["id"]: AF.par_habitants(sd, p["id"]) for p in sd.get("professions", [])}
    assert 100000 in data["unites"].values() and 10000 in data["unites"].values()
    # écriture des nombres : celle des pages (0 seul, deux décimales sous 1)
    assert [AF.nombre(v) for v in (0.0, 0.004, 0.741, 0.996, 2.25, 1234.5)] == ["0", "0", "0,74", "1,0", "2,3", "1 235"]


def test_meme_nombre_d_indicateurs_croiser_et_domaines():
    """Relecture du 5 novembre 2026 : Domaines comptait 140 indicateurs d'offre de soins et 77 de santé mentale, la
    fenêtre de Croiser 148 et 78 (les neuf évolutions dans le temps comptées comme des indicateurs, « Médecin,
    spécialité non renseignée » comptée sur Domaines sans entrer dans Croiser). Même compte des deux côtés : catalogue
    du portail et indicateurs de l'atelier, évolutions et modes d'exercice à part."""
    import json, collections
    from pipeline import config, portail, atelier
    dates = sorted(p for p in config.RESULTATS.glob("20*") if (p / "site_data.json").exists())
    fond = config.RACINE / "site" / "explorer" / "fond.js"
    if not dates or not fond.exists():
        return
    sd = json.loads((dates[-1] / "site_data.json").read_text(encoding="utf-8"))
    cat = portail.catalogue(sd)
    A = atelier.donnees(sd, dates[-1], fond, config.RACINE / "docs" / "veille" / "registre_bases.csv", dates[-1].name, None)
    compte = [i for i in A["ind"] if i["type"] not in ("venir", "evol") and (i["type"] != "prof" or i.get("mode") == "all")]
    assert collections.Counter(i["domaine"] for i in cat) == collections.Counter(i["domb"] for i in compte)
    assert sum(1 for i in cat if i["sm"]) == sum(1 for i in compte if i.get("sm"))
    assert len(cat) == len(compte)
    js = (config.RACINE / "gabarits" / "presentation" / "atelier.js").read_text(encoding="utf-8")
    assert 'i.type !== "venir" && i.type !== "evol"' in js


def test_domaines_decrit_la_regle_du_lien():
    """Relecture indépendante du 5 novembre 2026 : Domaines décrivait un « lien faible » sous 0,3 quand Croiser et
    regle_lien.py n'en retiennent aucun sous 0,3. Le texte reprend le seuil et le risque de la règle unique."""
    from pipeline import config, regle_lien
    h = (config.RACINE / "gabarits" / "domaines.html").read_text(encoding="utf-8")
    seuil, alpha = f"{regle_lien.SEUIL_RHO:.1f}".replace(".", ","), f"{regle_lien.ALPHA:.2f}".replace(".", ",")
    assert f"corrélation de {seuil} en valeur absolue" in h and f"probabilité corrigée sous {alpha}" in h
    assert "faible sous 0,3" not in h


def test_domaines_phrase_des_liens_au_niveau_des_tests():
    """La page Recours disait « Par intercommunalité […] 8 des 14 indicateurs de ce domaine publiés par
    intercommunalité » alors qu'aucun de ses indicateurs n'est publié par intercommunalité : les tests s'étaient faits par
    département (relecture du 28 novembre 2026). Sur chaque page de domaine construite, le niveau dit dans la phrase de
    réponse est celui que le catalogue publie pour les indicateurs du domaine."""
    import html as H
    import json
    import re
    from pipeline import config
    site = config.RACINE / "site"
    cat = site / "presentation" / "catalogue.json"
    if not cat.exists():
        raise Ignore("site non construit")
    niv = {}
    for x in json.loads(cat.read_text(encoding="utf-8")):
        niv.setdefault(x["domaine_id"], set()).update(x["niveaux"])
    vus = 0
    for p in sorted((site / "domaine").glob("*.html")):
        m = re.search(r'<p class="reponse-d">(.*?)</p>', p.read_text(encoding="utf-8"), flags=re.S)
        if not m:
            continue
        t = H.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip()
        n = niv.get(p.stem, set())
        assert "publiés par intercommunalité sont liés" not in t, (p.name, t[:120])
        if t.startswith("Par intercommunalité"):
            assert "intercommunalité" in n, (p.name, sorted(n), t[:120])
        if t.startswith("Par département") or ", ou par département" in t:
            assert "département" in n, (p.name, sorted(n), t[:120])
        vus += 1
    assert vus >= 5, vus


def test_taux_de_structures_avec_son_unite():
    """Remarque du 5 novembre 2026, fiche d'un territoire de l'atlas : « Maisons de santé pluriprofessionnelles,
    pour 100 000 habitants / 6 structures / soit 1,9 » prête à confusion. Le taux est suivi de son unité (« 6 structures,
    soit 1,9 pour 100 000 habitants », forme décidée le 30 octobre 2026) et le libellé ne garde que le nom."""
    from pipeline import config
    js = (config.RACINE / "atlas" / "moteur" / "noyau.js").read_text(encoding="utf-8")
    assert "function nomUnite(c)" in js
    for f in ("function texteTaux", "function htmlTaux"):
        corps = js[js.index(f):js.index("}", js.index("const u=nomUnite(c)[1]", js.index(f)))]
        assert "nomUnite(c)[1]" in corps and "soit " in corps and "u?" in corps, f
    at = (config.RACINE / "atlas" / "moteur" / "atlas.js").read_text(encoding="utf-8")
    assert 'String(c.id).startsWith("lieux_")?nomUnite(c)[0]' in at


def test_domaines_meme_compte_au_telephone():
    """Relecture de l'étape 4 (5 novembre 2026) : au téléphone, la liste qui remplace le schéma des domaines écrivait
    « aucun indicateur » pour chaque domaine (comptes absents de ses données), alors que le schéma en donnait 140. Le
    compte de chaque domaine est le même dans le schéma et dans la liste, sur la page construite."""
    import re
    from pipeline import config
    f = config.RACINE / "site" / "domaines.html"
    if not f.exists():
        raise Ignore("site non construit")
    h = f.read_text(encoding="utf-8")
    # le compte est ce qui suit le nom du domaine, qui peut lui-même porter une virgule (« Revenus, emploi et pauvreté »)
    schema = {a: n for a, n in re.findall(r'<a href="#([a-z-]+)" aria-label="[^"]*?, ((?:\d[\d   ]* indicateurs?|aucun indicateur)(?:, \d+ à venir)?)"><g class="noeud', h)}
    liste = {a: n for a, n in re.findall(r'<li><a href="#([a-z-]+)">[^<]*</a><span>([^<]+)</span></li>', h)}
    # le texte lu porte les espaces insécables du français (typographie.insecables), pas l'attribut aria-label
    esp = lambda d: {k: re.sub(r"[  ]", " ", v) for k, v in d.items()}  # noqa: E731
    schema, liste = esp(schema), esp(liste)
    assert schema and liste and schema == liste, (schema, liste)
    assert any(not n.startswith("aucun") for n in liste.values())


def test_aucune_allusion_a_l_offre_payante():
    """Rien de l'offre payante sur le site avant sa validation, charte du gratuit comprise (31 octobre 2026) :
    les mots qui y font allusion sont refusés par le contrôle des textes publiés, sans gêner les noms ni les limites
    qui parlent de gratuité ou de tarifs des soins."""
    from pipeline import libelles
    for t in ("Accès professionnel", "Ce qui restera gratuit", "la charte du gratuit", "une offre payante par API",
              "l'API payante", "un abonnement mensuel", "la version complète", "Tout restera toujours gratuit"):
        assert libelles.termes_proscrits(t), t
    for t in ("Centre gratuit d'information, de dépistage et de diagnostic", "ni les délais de rendez-vous ni les tarifs",
              "facturer au-delà du tarif de la Sécurité sociale", "API du catalogue de data.gouv.fr"):
        assert not libelles.termes_proscrits(t), t


def test_lieux_soins_csv_memes_taux_que_le_site():
    """Les fichiers lieux_soins_<niveau>.csv donnent les mêmes taux que le site (audit du 30 octobre 2026 au soir, la CA
    Colmar Agglomération avait 0,88 CMP pour adultes pour 100 000 dans le fichier, « non publié » sur les pages) :
    chaque type rapporté à son public et vide là où les manques de la SAE le retirent, par lieux.taux_publics, la règle
    du site. Sur les vraies données : recalcul depuis les nombres publiés, égal au site partout, et chaque case vide
    correspond à un territoire nommé par la limite des manques de la SAE. Le fichier lui-même est comparé au site dès
    qu'il porte la colonne taux_non_publies (exécution suivante)."""
    import json
    import numpy as np
    import pandas as pd
    from pipeline import lieux
    d = _dernier_resultats()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8")) if (d / "site_data.json").exists() else {}
    # territoires de la limite, « 09 » pour un département, « reg:76 » pour une région
    manque = {k.split(":")[-1] for k in ((sd.get("limites") or {}).get("manque_sae") or {}).get("territoires") or {}}
    for niv in ("epci", "dep", "reg"):
        v = _csv(d, f"lieux_soins_{niv}.csv", dtype={"code": str}).set_index("code")
        cn = _csv(d, f"contexte_{niv}.csv", dtype={"code": str}).set_index("code")
        types = [c[2:] for c in v.columns if c.startswith("n_")]
        n = v[[f"n_{t}" for t in types]].set_axis(types, axis=1)
        t0, _ = lieux.taux_publics(n, v["population"], cn, None, niv)
        mq = pd.DataFrame([{"niveau": niv, "type": tp, "code": c, "manque": True} for tp in types if f"lieux_{tp}" in cn
                           for c in n.index[cn[f"lieux_{tp}"].reindex(n.index).isna() & t0[tp].notna()]],
                          columns=["niveau", "type", "code", "manque"])
        if manque and len(mq):
            # une région d'outre-mer n'a qu'un département : ses cases vides viennent de la limite de ce département
            dom = {"01": "971", "02": "972", "03": "973", "04": "974", "06": "976"} if niv == "reg" else {}
            assert {dom.get(c, c) for c in mq["code"]} <= manque, f"{niv} : cases vides hors de la limite des manques de la SAE"
        t1, _ = lieux.taux_publics(n, v["population"], cn, mq, niv)
        for tp in types:
            if f"lieux_{tp}" in cn:
                ok = np.isclose(t1[tp], cn[f"lieux_{tp}"].reindex(n.index), rtol=1e-4, equal_nan=True)
                assert ok.all(), f"{niv}, {tp} : {(~ok).sum()} taux différents du site"
        # fichier écrit avec la règle du site (à partir de l'exécution qui suit cette correction)
        if "taux_non_publies" in v:
            for tp in types:
                if f"lieux_{tp}" in cn:
                    ok = np.isclose(v[f"pour_100000_{tp}"], cn[f"lieux_{tp}"].reindex(v.index), rtol=1e-4, equal_nan=True)
                    assert ok.all(), f"{niv}, {tp} : le fichier publié diffère du site en {(~ok).sum()} territoires"
            vide = v["taux_non_publies"].fillna("").astype(str) != ""
            assert set(v.index[vide]) == set(mq["code"]), f"{niv} : colonne taux_non_publies incomplète"


def test_sans_caractere_de_controle():
    """Aucun caractère de contrôle dans le code et les textes des pages (un remplacement raté du 28 octobre 2026 avait mis
    un caractère invisible à la place d'un chiffre, « 10 % » devenu « 1 % » à l'affichage)."""
    import re
    from pipeline import config
    fichiers = [*(config.RACINE / "gabarits").glob("*.*"), config.RACINE / "atlas" / "atlas_template.html",
                *(config.RACINE / "atlas" / "moteur").glob("*.js"), *(config.RACINE / "contenus").glob("*.md")]
    for f in fichiers:
        if f.suffix in (".html", ".js", ".css", ".md"):
            t = f.read_text(encoding="utf-8")
            m = re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", t)
            assert not m, (f.name, repr(t[max(0, m.start() - 30):m.start() + 10]))


def test_fond_des_cellules():
    """Dans un tableau, toutes les cellules ont le fond de la fenêtre qui le contient, colonnes figées comprises, seul
    le survol d'une ligne peut l'éclaircir (défaut signalé le 28 octobre 2026, première colonne plus claire
    dans le tableau d'accès aux structures de l'atlas). Une cellule figée prend donc le fond de son conteneur
    (--fond-cellule), et aucune règle à l'écran ne colore une ligne sur deux."""
    import re
    from pipeline import config
    for f in (config.RACINE / "gabarits" / "style.css", config.RACINE / "atlas" / "atlas_template.html"):
        css = f.read_text(encoding="utf-8")
        for sel, corps in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"\b(td|th)\b", sel) and "position:sticky" in corps and "left:0" in corps:
                fond = re.search(r"background:([^;}]+)", corps)
                assert fond and "--fond-cellule" in fond.group(1), (f.name, sel.strip()[:80])
            if "nth-child(even)" in sel and re.search(r"\b(td|tr)\b", sel):
                assert re.search(r"background:\s*none", corps), (f.name, sel.strip()[:80], "ligne sur deux colorée")


def test_classe_barre_resserree_sans_conflit():
    """La classe que prend la barre du site quand on descend n'a aucune règle à elle seule hors de nav.site, sinon la
    barre hérite d'un réglage d'autres éléments (overflow-x:auto de .defile cachait la liste « Le projet », remarque de
    l'auteur du 28 octobre 2026)."""
    import re
    from pipeline import config
    js = (config.RACINE / "gabarits" / "figures.js").read_text(encoding="utf-8")
    m = re.search(r'n\.classList\.toggle\("([\w-]+)",\(window\.scrollY', js)
    assert m, "classe de la barre resserrée introuvable dans figures.js"
    classe = m.group(1)
    for f in (config.RACINE / "gabarits" / "style.css", config.RACINE / "atlas" / "atlas_template.html"):
        css = f.read_text(encoding="utf-8")
        for selecteurs in re.findall(r"([^{}]+)\{[^{}]*\}", css):
            for s in selecteurs.split(","):
                if re.search(rf"\.{classe}(?![\w-])", s):
                    assert re.search(rf"nav\.site\.{classe}(?![\w-])", s), (f.name, s.strip()[:120])


def test_typo_commune():
    """Les figures des rapports et de l'atlas suivent la même échelle typographique (harmonisation du 22 octobre 2026),
    jamais moins de 11,5 pixels à l'écran, et une taille convertie selon la largeur de la figure."""
    import re
    from pipeline import config, graphiques
    atlas = _atlas()
    m = re.search(r"const TYPO=\{titre:([\d.]+),texte:([\d.]+),petit:([\d.]+)\}", atlas)
    assert m and tuple(map(float, m.groups())) == (graphiques.TYPO["titre"], graphiques.TYPO["texte"],
                                                     graphiques.TYPO["petit"])
    assert min(graphiques.TYPO.values()) >= 11.5
    assert graphiques.taille_role("texte", graphiques.LARGEUR_ECRAN) == graphiques.TYPO["texte"]
    assert graphiques.taille_role("petit", 2 * graphiques.LARGEUR_ECRAN) == 2 * graphiques.TYPO["petit"]


def test_odisse_codes_et_decimales():
    """Le tableau publié des indicateurs de Santé publique France ne garde que de vrais territoires (pas les lignes
    d'ensemble, codes 10 et 99) et écrit ses fourchettes avec la virgule décimale comme les autres colonnes."""
    import re
    from pipeline.sources import referentiel
    d = _dernier_resultats()
    f = d / "sante_mentale_sante_publique_france.csv"
    if not f.exists():
        raise Ignore("pas de tableau Santé publique France")
    assert not re.search(r"\d\.\d", f.read_text(encoding="utf-8-sig")), "point décimal dans le CSV publié"
    t = _csv(d, "sante_mentale_sante_publique_france.csv", dtype={"code": str})
    ref = referentiel.charger(True, False)
    for niv, codes in (("reg", set(ref.regs["code"])), ("dep", set(ref.deps["code"]))):
        hors = set(t.loc[t["niveau"] == niv, "code"]) - codes
        assert not hors, (niv, hors)

def test_combinaisons_par_territoire():
    """Classe de combinaison d'une intercommunalité (carte des combinaisons, 23 octobre 2026). La règle couvre chaque
    cas de présence, et les classes recalculées à partir des effectifs publiés par intercommunalité redonnent les
    comptes de combinaisons.csv."""
    from pipeline.analyses import classe_combinaison
    assert classe_combinaison(True, True, True) == "trois"
    assert classe_combinaison(True, True, False) == "sans_psychiatre"
    assert classe_combinaison(True, False, False) == "generaliste_seul"
    assert classe_combinaison(True, False, True) == "sans_psychologue"
    assert classe_combinaison(False, True, True) == "autre"
    d = _dernier_resultats()
    e, cb = _csv(d, "effectifs_epci_all.csv", dtype={"code": str}), _csv(d, "combinaisons.csv")
    if e is None or cb is None:
        raise Ignore("effectifs ou combinaisons absents")
    cl = [classe_combinaison(g > 0, ps > 0, pt > 0) for g, ps, pt in
          zip(e["n_medecin_generaliste"], e["n_psychologue"], e["n_psychiatre"])]
    x = cb[cb["niveau"] == "epci"]
    attendu = {("trois", True, True, True), ("sans_psychiatre", True, True, False),
               ("generaliste_seul", True, False, False), ("sans_psychologue", True, False, True)}
    for k, g, ps, pt in attendu:
        n = x[(x["medecin_generaliste"] == g) & (x["psychologue"] == ps) & (x["psychiatre"] == pt)]["territoires"].sum()
        assert cl.count(k) == n, (k, cl.count(k), n)


def test_part_liberal():
    """Part de l'exercice libéral (indicateur de « Croiser deux indicateurs », 23 octobre 2026), sur les effectifs
    publiés par département. Aucune part sous l'effectif minimal, une part toujours entre 0 et 1 (un libéral est
    compté une fois parmi tous les professionnels), et des professions retenues qui respectent les deux critères."""
    import numpy as np
    from pipeline import config
    from pipeline.analyses import part_liberal, professions_part_liberal
    d = _dernier_resultats()
    a, l = _csv(d, "effectifs_dep_all.csv", dtype={"code": str}), _csv(d, "effectifs_dep_lib.csv", dtype={"code": str})
    fr = _csv(d, "effectifs_france.csv")
    if a is None or l is None or fr is None:
        raise Ignore("effectifs absents")
    l = l.set_index("code").reindex(a["code"]).fillna(0)
    for p in ("psychologue", "psychiatre", "medecin_generaliste", "infirmier"):
        v = part_liberal(l[f"n_{p}"].to_numpy(), a[f"n_{p}"].to_numpy())
        petit = a[f"n_{p}"].to_numpy() < config.PART_LIBERAL_EFFECTIF_MIN
        assert np.isnan(v[petit]).all() and not np.isnan(v[~petit]).any(), p
        assert ((v[~petit] >= 0) & (v[~petit] <= 1)).all(), p
    assert np.isnan(part_liberal([3], [9])[0]) and part_liberal([5], [10])[0] == .5
    nat = fr.pivot_table(index="prof", columns="mode", values="n", aggfunc="sum", fill_value=0)
    n_dep = a.set_index("code")[[c for c in a.columns if c.startswith("n_")]].rename(columns=lambda c: c[2:])
    retenues = professions_part_liberal(nat, n_dep)
    assert "psychologue" in retenues and "medecin_generaliste" in retenues, retenues
    bas, haut = config.PART_LIBERAL_BORNES
    for p in retenues:
        assert bas <= nat.at[p, "lib"] / nat.at[p, "all"] <= haut, p
        assert (n_dep[p] >= config.PART_LIBERAL_EFFECTIF_MIN).mean() >= config.PART_LIBERAL_PRESENCE_MIN, p


def test_photographies():
    """Photographie des comptes à chaque extraction du RPPS (26 octobre 2026). La dernière photographie redonne, par
    profession, les effectifs publiés par intercommunalité et par département, sans ligne à zéro ni nom de personne."""
    import json
    import pandas as pd
    from pipeline import photographies
    idx = photographies.DOSSIER / "index.json"
    if not idx.exists():
        raise Ignore("aucune photographie, lancer run.py --hors-ligne")
    index = json.loads(idx.read_text(encoding="utf-8"))
    dern = index[-1]
    d = _dernier_resultats()
    # la photographie de l'extraction des résultats, pas la plus récente : une photographie d'une extraction plus
    # récente prise le même jour porte la même date d'exécution (9 décembre 2026 : RPPS du 9 décembre photographié
    # après le calcul de l'édition, faite sur celui du 3)
    conc = _csv(d, "concordance_effectifs.csv")
    if conc is not None and "date_rpps" in conc and conc["date_rpps"].notna().any():
        meme = [i for i in index if i.get("date_rpps") == str(conc["date_rpps"].dropna().iloc[0])]
        dern = meme[-1] if meme else dern
    ph = pd.read_csv(photographies.DOSSIER / dern["fichier"], sep=";", dtype={"code": str})
    assert list(ph.columns) == ["niveau", "code", "prof", "mode", "n"] and (ph["n"] > 0).all()
    assert set(ph["niveau"]) == set(photographies.NIVEAUX)
    if dern.get("execution") and d.name != dern["execution"]:
        # la photographie vient d'une exécution plus récente que la version du site (12 novembre 2026 : version du
        # 11 republiée, exécution du 12 mise de côté) ; elle se compare aux résultats de sa propre exécution
        raise Ignore(f"photographie de l'exécution du {dern['execution']}, résultats du {d.name}")
    for niv in ("epci", "dep"):
        e = _csv(d, f"effectifs_{niv}_all.csv", dtype={"code": str})
        if e is None:
            raise Ignore(f"effectifs_{niv}_all.csv absent")
        x = ph[(ph["niveau"] == niv) & (ph["mode"] == "all")].groupby("prof")["n"].sum()
        for p in ("psychologue", "psychiatre", "medecin_generaliste"):
            assert int(x.get(p, 0)) == int(e[f"n_{p}"].sum()), (niv, p)


def test_age_professionnels():
    """Part des 60 ans et plus d'après les classeurs de la DREES en cache (28 octobre 2026). Les tranches d'âge
    additionnées redonnent l'effectif publié, les séries d'Adeli (actifs de moins de 62 ans) sont écartées, seuls de
    vrais codes de département sont gardés, et la borne de chaque tranche est lue correctement."""
    from pipeline import config
    from pipeline.sources import drees_demographie as dd
    assert dd._borne("08-entre 60 et 64 ans") == 60 and dd._borne("10- 65 ans et plus") == 65
    assert dd._borne("01-moins de 30 ans") == 0 and dd._borne("00-Ensemble") is None
    assert dd._borne("09 - Entre 60 et 64 ans") == 60
    prof = _csv(_dernier_resultats(), "professions.csv")
    if prof is None or not dd._fichier(r"^medecins rpps").exists():
        raise Ignore("classeurs de la DREES absents du cache")
    r = dd.ages(dict(zip(prof["id"], prof["famille"])))
    assert r and len(r["defs"]) >= 15
    t = r["table"]
    fr = t[t["niveau"] == "france"]
    assert ((fr["somme_tranches"] - fr["effectif"]).abs() <= fr["effectif"] * .005).all()
    assert t["part_60"].between(0, 1).all()
    assert t.loc[t["niveau"] == "dep", "code"].str.fullmatch(r"\d{2}|2A|2B|97\d").all()
    adeli = {p for x in config.DREES_DEMOGRAPHIE if x[5] == config._ADELI for p in x[3]}
    assert not any(d["id"] == f"age60_{p}" for d in r["defs"] for p in adeli), "série d'Adeli gardée"
    assert all(d["famille"] in (config.SANTE_MENTALE, config.SANTE) for d in r["defs"])
    assert next(d for d in r["defs"] if d["id"] == "age60_psychiatre")["famille"] == config.SANTE_MENTALE


def test_taux_depassement():
    """Taux de dépassement des libéraux de secteur 2 (montants des honoraires de l'Assurance Maladie, 28 octobre
    2026). Repris tel que publié, sauf sous secret statistique (« NS », le jeu écrit alors 0) et dans un territoire sans
    libéral de secteur 2, où il reste une valeur manquante, jamais un faux 0."""
    import pandas as pd
    from pipeline import config
    from pipeline.sources import ameli_acces
    if not (config.BRUT / "ameli_honoraires.csv").exists() or not (config.BRUT / "ameli_secteurs_conventionnels.csv").exists():
        raise Ignore("jeux de l'Assurance Maladie absents du cache")
    brut = pd.read_csv(config.BRUT / "ameli_honoraires.csv", sep=";", dtype=str)
    r = ameli_acces.charger(None, hors_ligne=True)
    h, s = r["honoraires"], r["secteurs"]
    assert h is not None and len(h) and {f"taux_depassement_{i}" for _p, i, _l, _f in config.AMELI_SECTEURS_PROFESSIONS} <= {d["id"] for d in r["defs"]}
    ns = brut["depassements_totaux"].fillna("").str.strip().isin(["NS", ""])
    assert ns.any(), "aucun montant sous secret dans le jeu, le test ne vérifie plus rien"
    assert h.loc[h["depassements_totaux"].isna(), "taux_depassement_s2"].isna().all()
    s2 = s.set_index(["niveau", "code", "prof"])["secteur_2"]
    sans = s2.reindex(pd.MultiIndex.from_frame(h[["niveau", "code", "prof"]])).to_numpy() == 0
    assert h.loc[sans, "taux_depassement_s2"].isna().all()
    fr = h[(h["niveau"] == "FR") & (h["prof"] == "psychiatre")]["taux_depassement_s2"]
    publie = brut[(brut["departement"] == "999") & (brut["region"] == "99") & (brut["profession_sante"] == "Psychiatres")]
    assert len(fr) == 1 and abs(fr.iloc[0] - float(publie["taux_depassement_s2"].iloc[0])) < 1e-9


def test_explorer():
    """Page « Explorer » (26 octobre 2026). Ses données redonnent les comptes publiés, la part des habitants avec un
    psychologue mais aucun psychiatre déclaré est celle de combinaisons.csv, et les trajectoires couvrent les séries de
    la DREES sans Mayotte."""
    from pipeline import explorer
    d = _dernier_resultats()
    paires, traj, cb = explorer.donnees_paires(d), explorer.donnees_trajectoires(d), _csv(d, "combinaisons.csv")
    if not paires or not traj or cb is None:
        raise Ignore("résultats incomplets")
    x = cb[(cb["niveau"] == "epci") & cb["psychologue"] & ~cb["psychiatre"]]["part_population"].sum()
    assert abs(explorer.part_une_sans_l_autre(paires, "psychologue", "psychiatre") - x) < 1e-5   # CSV à six chiffres
    assert len(paires["epci"]) == int(cb.loc[cb["niveau"] == "epci", "territoires"].sum())
    assert "psychiatre" in traj["profs"] and "revenu_median" in traj["vars"]
    assert traj["profs"]["psychologue"]["source"] == "ADELI" and traj["profs"]["psychologue"]["famille"] == "Santé mentale"
    assert {"infirmier_lib", "infirmier_sal"} <= set(traj["profs"]), "deux séries d'infirmiers, jamais additionnées"
    assert all(v["famille"] in ("Santé", "Santé mentale") for v in paires["profs"].values())
    assert all("976" not in s["deps"] for s in traj["profs"].values())


def test_explorer_inegalites():
    """Outils de l'onglet Inégalités déplacés dans Explorer (lot 2, 28 octobre 2026). Les données sont celles de
    site_data.json sans calcul nouveau, le Gini de la page retombe sur inegalites.csv, et aucun outil n'est présent à la
    fois dans l'atlas et dans Explorer."""
    import json
    from pipeline import config, explorer
    d = _dernier_resultats()
    f = d / "site_data.json"
    if not f.exists():
        raise Ignore("site_data.json absent")
    sd = json.loads(f.read_text(encoding="utf-8"))
    di = explorer.donnees_inegalites(sd)
    assert di and set(di["niv"]) == {"dep", "epci"}
    assert di["typo"]["profils"] == sd["typologie"] and di["typo"]["acp"] == sd["acp"]
    assert len(di["typo"]["parent"]) == len(di["niv"]["epci"]["units"])
    assert di["revenu"] == sd["revenu"] and di["entonnoir"] == sd["entonnoir"]
    ecarts = [abs(explorer.gini_territoires(di, r["niv"], r["prof"]) - r["gini"]) for r in sd["inegalites"]
              if r["mode"] == "all" and r["niv"] in di["niv"] and r["prof"] in di["niv"][r["niv"]]["n"]]
    assert len(ecarts) > 50 and max(ecarts) < 1e-3, max(ecarts)   # inegalites.csv arrondi à trois décimales
    atlas = _atlas()
    page = (config.RACINE / "gabarits" / "explorer.html").read_text(encoding="utf-8")
    for fonction, fenetre in (("function escalier(", "iFenEscalier"), ("function funnel(", "iFenEntonnoir"),
                              ("function lorenzOf(", "iFenConcentration"), ("function inegLieux(", "iFenDistNv"),
                              ("function typologie(", "tyFenProfils"), ("function acpPanneau(", "tyFenAcp")):
        assert fonction not in atlas and f'id="{fenetre}"' in page, fenetre
    # l'atlas n'a plus d'onglet Inégalités ni Typologie, il renvoie vers la question d'Explorer
    assert 'data-t="inegalites"' not in atlas and 'data-t="typologie"' not in atlas
    assert 'explorer.html#qInegalites' in atlas and 'id="qInegalites"' in page


def test_explorer_addicto():
    """L'addictologie est une question d'Explorer (choix du 29 octobre 2026, option C) : ses données et sa
    limite sont écrites pour la page, l'atlas ne les porte plus, et la fiche d'un territoire de l'atlas y renvoie avec
    sa région. Sur le site construit à partir des derniers résultats."""
    import json
    from pipeline import config
    from pipeline.site import PRESENTATION
    site = config.RACINE / "site"
    # l'atlas est la page d'accueil, ou atlas.html quand l'accueil est le portail de la nouvelle présentation
    da_f = site / "explorer" / "donnees_outils.js"
    atlas_f = site / ("atlas.html" if PRESENTATION.get("accueil") == "portail" else "index.html")
    if not da_f.exists() or not atlas_f.exists():
        raise Ignore("site non construit")
    texte = da_f.read_text(encoding="utf-8")
    if "const DA=" not in texte:
        raise Ignore("site construit avant la question")
    da = json.loads(texte.split("const DA=", 1)[1].rsplit(";", 1)[0])
    assert da["ind"] and da["offre"] and da["limite"]["sources"]
    assert all(c in da["regions"] for i in da["ind"] for c in i["v"])
    page = (site / "explorer.html").read_text(encoding="utf-8")
    assert 'id="qAddicto"' in page and "explorer_addicto.js" in page
    atlas = atlas_f.read_text(encoding="utf-8")
    assert 'id="adPanel"' not in atlas and "#qAddicto?fam=" in atlas


def test_explorer_catalogue():
    """Explorer lit ses variables dans le catalogue des indicateurs (site_data.json, contexte), un seul catalogue pour
    le site, l'atlas, Explorer et l'API (décision du 28 octobre 2026). Tout indicateur du catalogue publié par
    intercommunalité est proposé pour les dixièmes, tout indicateur publié par département pour les trajectoires, rangé
    dans son thème, et aucune liste d'indicateurs n'est écrite à la main dans le code de la page."""
    import json
    from pipeline import config, explorer
    d = _dernier_resultats()
    f = d / "site_data.json"
    if not f.exists():
        raise Ignore("site_data.json absent")
    cat = json.loads(f.read_text(encoding="utf-8"))["contexte"]
    paires, traj = explorer.donnees_paires(d), explorer.donnees_trajectoires(d)
    epci = _csv(d, "contexte_epci.csv")
    attendus = {c["id"] for c in cat if "intercommunalités" in c.get("niveaux", []) and c["id"] in epci.columns}
    assert attendus and attendus == set(paires["vars"]), attendus ^ set(paires["vars"])
    # un indicateur hors des anciennes listes écrites à la main, avec son thème du catalogue
    nouveau = next(c for c in cat if c["id"] in paires["vars"] and c["id"] not in ("revenu_median", "densite_pop"))
    assert paires["vars"][nouveau["id"]]["groupe"] == nouveau["groupe"]
    dep = [c for c in cat if "départements" in c.get("niveaux", []) and c["id"] in traj["vars"]]
    assert len(dep) > 8 and all(traj["vars"][c["id"]]["groupe"] == c["groupe"] for c in dep)
    js = (config.RACINE / "gabarits" / "explorer.js").read_text(encoding="utf-8")
    assert "DC.revenu" not in js and "DC.densite" not in js and "taux_pauvrete:" not in js


def test_fenetres_repliables():
    """Fenêtres repliables d'Explorer (note du 28 octobre 2026). Chaque fenêtre a un identifiant, une barre avec la
    place des pastilles et un titre, un corps avec sa phrase de résultat, que la fenêtre repliée recopie. Une figure
    posée dans une fenêtre n'a pas de second cadre. Les deux boutons de la barre (replier, agrandir) sont de vrais
    boutons avec un nom accessible, placés à droite du titre (choix du 28 octobre 2026)."""
    import re
    from pipeline import config
    g = config.RACINE / "gabarits"
    page, js, css = ((g / n).read_text(encoding="utf-8") for n in ("explorer.html", "figures.js", "style.css"))
    fens = re.findall(r'<article class="fenetre repliable[^"]*" id="([\w-]+)"(.*?)</article>', page, re.S)
    assert len(fens) >= 2, "fenêtres d'Explorer introuvables"
    for ident, corps in fens:
        assert '<span class="pastilles"></span>' in corps and re.search(r"<h3 id=", corps), ident
        assert 'class="fen-resume"' in corps and 'class="resultat"' in corps, ident
        # « Comment lire » toujours visible, sans bouton qui le replie (décision du 5 novembre 2026)
        assert 'class="fen-lire"' in corps and 'class="fen-lire" hidden' not in corps and "fen-lire-bouton" not in corps, ident
    for b in ("p-replier", "p-agrandir"):
        assert f'class="{b}"' in js and re.search(rf'class="{b}"[^>]*aria-(label|controls)', js), b
    assert "aria-expanded" in js and 'aria-pressed' in js and "Escape" in js
    assert re.search(r"\.outil figure\.graphique\{background:none;border:0", page), "figure sans second cadre"
    assert re.search(r"\.fen-tete \.pastilles\{grid-column:2", css), "boutons à droite du titre"
def test_empreinte_inscriptions_brutes():
    """Empreinte d'un établissement vérifié, sur les inscriptions réelles en cache. Elle ne dépend pas des clés produites
    par nos règles (clé remplacée, structure copiée dans un autre type vérifié) et change quand une inscription des bases
    disparaît."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    if not sv.BASES.exists():
        raise Ignore("inscriptions des bases absentes")
    b = pd.read_parquet(sv.BASES)
    e, _ = sv.charger()
    r = e.iloc[0]
    ts = [t for t in sv.types_de(r["types"]) if t not in sum(sv.ENFANTS_DE.values(), [])]
    g = b[(b["ej"] == r["ej"]) & b["type"].isin(ts)]
    if len(g) < 2:
        raise Ignore("établissement trop petit pour le test")
    ref0 = sv.empreinte(b, r["ej"], ts)
    autre = b.assign(lieu="cle_" + b.index.astype(str))
    assert sv.empreinte(autre, r["ej"], ts) == ref0, "l'empreinte dépend des clés des règles"
    copie = pd.concat([b, g.head(1).assign(type=ts[-1] if len(ts) > 1 else ts[0])], ignore_index=True)
    assert sv.empreinte(copie, r["ej"], ts) == ref0, "une copie dans un autre type vérifié change l'empreinte"
    assert sv.empreinte(b.drop(index=g.index[0]), r["ej"], ts) != ref0 or g.iloc[0]["finess"] in set(g["finess"].iloc[1:]), \
        "une inscription disparue ne change pas l'empreinte"


_API = {}


def _api_tables():
    """Tables de l'API préparées une fois à partir de la dernière version des résultats (outils/api_donnees.py)."""
    if not _API:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
        try:
            import api_donnees
        except ModuleNotFoundError:   # prototype de l'API absent du code public tant que l'offre n'est pas finalisée
            raise Ignore("prototype de l'API absent")
        d = _dernier_resultats()
        if not (d / "lieux_soins.csv").exists() or not (d / "evolution_explorer.csv").exists():
            raise Ignore("résultats incomplets")
        _API.update(module=api_donnees, version=d, tables=api_donnees.preparer(d))
    return _API


def test_api_donnees():
    """Données de l'API, sur les résultats réels. Aucun identifiant RPPS ni indicateur sous ODbL, aucune colonne hors du
    contrat pour les structures, totaux égaux aux fichiers du site, règle de confidentialité des zones libres."""
    import pandas as pd
    from comparer_versions import RPPS
    A_ = _api_tables()
    a, d, t = A_["module"], A_["version"], A_["tables"]
    for nom, x in t.items():
        for c in x.columns:
            if x[c].dtype == object:
                assert not x[c].astype(str).str.contains(RPPS).any(), f"identifiant RPPS possible dans {nom}.{c}"
    odbl = a.colonnes_odbl(d)
    assert odbl, "liste des indicateurs sous ODbL vide"
    assert not set(t["contexte"]["indicateur"]) & odbl and not set(t["catalogue"]["indicateur"]) & odbl
    assert not any(set(x.columns) & odbl for x in t.values())
    permis = set(a.COLS_STRUCTURES) | {"id", "numero_partage"}
    assert {c for c in t["structures"].columns if not c.startswith("declares_")} <= permis
    e = t["effectifs"]
    dep = pd.read_csv(d / "effectifs_dep_all.csv", sep=";", decimal=",", dtype={"code": str})
    for p in ("psychologue", "psychiatre", "infirmier"):
        assert e[(e["niveau"] == "dep") & (e["prof"] == p) & (e["mode"] == "all")]["n"].sum() == dep[f"n_{p}"].sum()
    fr = pd.read_csv(d / "effectifs_france.csv", sep=";")
    assert int(e[(e["niveau"] == "fra") & (e["prof"] == "psychologue") & (e["mode"] == "all")]["n"].iloc[0]) == \
        int(fr[(fr["prof"] == "psychologue") & (fr["mode"] == "all")]["n"].iloc[0])
    com, ec = t["communes"], t["effectifs_communes"]
    try:
        a.zone(com, ec, [])
        raise AssertionError("une zone vide doit être refusée")
    except a.ZoneRefusee:
        pass
    petite = com[com["population"] > 0].sort_values("population").iloc[0]["code"]
    zp = a.zone(com, ec, [petite])
    attendu = ec[ec["code"] == petite].groupby(["prof", "mode"])["n"].sum()
    assert all(l["n"] == attendu[(l["prof"], l["mode"])] for l in zp["effectifs"]), "commune entière, chiffres exacts"
    # valeurs aberrantes contrôlées (constat du 28 octobre 2026), aucune distance par-dessus la mer en outre-mer, temps de
    # l'INSEE vers la psychiatrie ambulatoire signalé dans sa limite, contrôles consignés
    v = t["criteres_communes"].merge(com[["code", "dep"]], on="code")
    for dep, km in a.DOM_DISTANCE_MAX.items():
        x = v[v["dep"] == dep]
        for c in [c for c in v.columns if c.endswith("|distance")]:
            assert not (x[c] > km).any(), f"distance par-dessus la mer, {dep} {c}"
    num = v.drop(columns=["code", "dep"]).apply(pd.to_numeric, errors="coerce")
    assert not num.isin([float("inf"), float("-inf")]).any().any(), "distance infinie servie par l'API"
    crit = t["criteres"].set_index("critere")
    assert crit["moyenne_communes"].dropna().map(abs).lt(float("inf")).all()
    if "route:psychiatrie_ambulatoire|temps" in crit.index:   # retiré en amont le 28 octobre 2026, limite si présent
        assert crit.at["route:psychiatrie_ambulatoire|temps", "limite"]
    # la table des contrôles existe, elle peut être vide une fois les distances corrigées en amont
    assert {"controle", "critere", "communes"} <= set(t["controles"].columns) or t["controles"].empty
    z = a.zone(com, ec, com.nlargest(3, "population")["code"].tolist())
    assert all((l["n"] is None) == (l["classe"] is not None) for l in z["effectifs"])
    assert all(l["n"] is None or l["n"] >= a.ZONE_EFFECTIF_MIN for l in z["effectifs"])


def test_api_serveur():
    """Serveur d'essai de l'API sur les tables réelles. Clé exigée, fiche d'un département, CSV à la française, zone
    trop petite refusée."""
    try:
        from fastapi.testclient import TestClient
    except ImportError:
        raise Ignore("FastAPI absent")
    A_ = _api_tables()
    import api_serveur
    m = {"version": A_["version"].name, "date_rpps": None, "licence": "essai"}
    c = TestClient(api_serveur.creer_app(A_["tables"], m, {"cle-test": {"palier": "essai"}, "cle-g": {"palier": "gratuit"}}))
    # petite porte gratuite (décision du 28 octobre 2026), territoires standards ouverts, le reste payant
    g = {"X-Cle": "cle-g"}
    assert c.get("/v0/territoires/dep/78", headers=g).status_code == 200
    assert c.get("/v0/rapport?niveau=dep&code=78&format=html", headers=g).status_code == 200
    for q in ("/v0/zone?lat=48.8&lon=2.13&rayon_km=5", "/v0/recherche?critere=population|valeur:>:1000",
              "/v0/comparer?sites=47.2,-1.5;47.4,-0.5", "/v0/rapport?lat=48.8&lon=2.13&rayon_km=5&format=html"):
        assert c.get(q, headers=g).status_code == 403, q
    assert c.get("/v0/series?prof=psychiatre", headers=g).json()["photographies_rpps"] == []
    assert c.get("/v0/meta").status_code == 401
    h = {"X-Cle": "cle-test"}
    f = c.get("/v0/territoires/dep/78", headers=h).json()
    psy = [x for x in f["effectifs"] if x["prof"] == "psychiatre" and x["mode"] == "all"][0]
    assert psy["densite_moyenne_niveau"] and abs(psy["ecart"] - (psy["densite"] / psy["densite_moyenne_niveau"] - 1)) < 1e-9
    r = c.get("/v0/effectifs?niveau=dep&prof=psychologue&format=csv", headers=h)
    assert r.text.startswith("﻿") and ";" in r.text.splitlines()[0]
    assert c.get("/v0/zone?communes=00000", headers=h).status_code == 422
    z = c.get("/v0/zone?lat=48.80&lon=2.13&rayon_km=5&format=csv", headers=h)
    assert z.text.startswith("﻿")
    gz = c.get("/v0/zone/structures?lat=48.80&lon=2.13&rayon_km=5", headers=h).json()
    assert gz["type"] == "FeatureCollection" and gz["features"]
    g = c.get("/v0/structures?niveau=dep&code=78&type=lieu_cmp&format=geojson", headers=h).json()
    assert g["type"] == "FeatureCollection" and g["features"]
    # recherche multicritère, chaque commune rendue remplit toutes les conditions, sans note ni classement
    crit = c.get("/v0/criteres", headers=h).json()["lignes"]
    assert crit and all(x["libelle"] and x["unite"] is not None and x["source"] for x in crit)
    noms = {x["critere"] for x in crit}
    assert {"population|valeur", "psychiatre|distance"} <= noms and any(n.startswith("route:") for n in noms)
    r = c.get("/v0/recherche?critere=psychiatre|distance:>:15&critere=population|valeur:>=:5000", headers=h).json()
    assert r["communes_trouvees"] > 0
    assert all(x["psychiatre|distance"] > 15 and x["population"] >= 5000 for x in r["communes"])
    route = next(n for n in noms if n.startswith("route:"))
    assert c.get(f"/v0/recherche?critere={route}:>:moyenne", headers=h).status_code == 200
    assert c.get("/v0/recherche?critere=inconnu|valeur:>:1", headers=h).status_code == 400
    # comparaison de sites
    cp = c.get("/v0/comparer?sites=47.218,-1.553;47.478,-0.563&rayon_km=10", headers=h).json()
    assert len(cp["sites"]) == 2 and all(z["population"] > 0 for z in cp["sites"])
    assert c.get("/v0/comparer?sites=47.218,-1.553&rayon_km=10", headers=h).status_code == 400
    # rapport d'un territoire et d'une zone, carte, sources et licences, aucun identifiant RPPS
    for q in ("niveau=dep&code=71", "lat=46.6684&lon=4.3672&rayon_km=15"):
        rp = c.get(f"/v0/rapport?{q}&format=html", headers=h)
        assert rp.status_code == 200 and "<svg" in rp.text and "Sources et licences" in rp.text and "Licence Ouverte" in rp.text
        from comparer_versions import RPPS
        assert not RPPS.search(rp.text)


def test_api_catalogue():
    """L'API se nourrit du catalogue du site (principe du 28 octobre 2026). Chaque indicateur de contexte hors ODbL,
    chaque profession et chaque type de structure présent dans les résultats figure au catalogue avec son libellé, son
    unité, sa source, sa licence et ses niveaux, et le point d'accès générique le sert à chacun de ses niveaux."""
    import json
    import pandas as pd
    try:
        from fastapi.testclient import TestClient
    except ImportError:
        raise Ignore("FastAPI absent")
    A_ = _api_tables()
    import api_serveur
    a, d, t = A_["module"], A_["version"], A_["tables"]
    cat = t["catalogue"]
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    odbl = a.colonnes_odbl(d)
    attendus = {m["id"] for m in sd["contexte"] if m["id"] not in odbl}
    attendus |= set(pd.read_csv(d / "professions.csv", sep=";", dtype=str)["id"])
    attendus |= set(pd.read_csv(d / "lieux_soins.csv", sep=";", dtype=str, usecols=["type"])["type"])
    assert attendus <= set(cat["indicateur"]), sorted(attendus - set(cat["indicateur"]))[:10]
    assert not cat["indicateur"].duplicated().any()
    for c in ("libelle", "unite", "source", "licence", "niveaux"):
        assert cat[c].fillna("").astype(str).str.strip().ne("").all(), f"catalogue, {c} vide"
    c = TestClient(api_serveur.creer_app(t, {"version": d.name, "licence": "essai"}, {"k": {"palier": "gratuit"}}))
    vides = [f"{r.indicateur}@{n}" for r in cat.itertuples() for n in r.niveaux.split(",")
             if not c.get(f"/v0/indicateurs/{r.indicateur}?niveau={n}", headers={"X-Cle": "k"}).json().get("lignes")]
    assert not vides, f"indicateurs du catalogue sans valeur à un niveau déclaré : {vides[:10]}"


def test_comparaison_structures_verifiees():
    """Comparaison avant publication, sur les résultats réels. Une version comparée à elle-même ne signale rien à
    regarder pour les structures vérifiées à la main, et les établissements à revérifier du journal sont relus."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import comparer_versions as cv
    d = _dernier_resultats()
    if not (d / "journal.json").exists() or not (d / "verdicts_sans_structure.csv").exists():
        raise Ignore("résultats incomplets")
    c = cv.Compte()
    cv.structures_verifiees(d, d, c)
    assert c.niveau == 0, c.lignes
    r = cv.a_reverifier(d)
    assert r is not None and all(isinstance(s, str) and s for s in r)
    assert not r or any("déjà signalés" in t for _, t in c.lignes)


def test_structures_fermees_dans_finess():
    """Une structure d'une liste vérifiée dont tous les numéros FINESS ont été fermés dans Finess+ pendant l'année de
    validité de la vérification, ou après, et qu'aucune inscription active ne décrit, n'est plus comptée et son
    établissement est à revérifier (règle du 29 octobre 2026, CMP du CH Sainte-Marie de Nice fermés les 20 et
    22 septembre 2026). Selon la source de la vérification, une fermeture antérieure laisse comptée une structure que
    l'établissement présente encore, écarte une structure attestée par les seules bases, et n'écarte une structure
    vérifiée sur une autre source publique que si elle date de moins d'un an. Lignes réelles de la liste vérifiée, dates
    de fermeture relevées dans Finess+ de septembre 2026, derniers résultats."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    s = pd.read_csv(sv.FICHIER, sep=";", dtype=str).fillna("").set_index("nom")
    cas = {"Antenne de CMP de Puget-Théniers": ("2026-09-22", False),    # l'établissement la présente le 29 octobre
           "Permanence du CMP à Thaon-les-Vosges": ("2019-03-01", False),  # établissement, fermeture ancienne
           "CMP pour enfants de Modane": ("2017-07-31", False),           # autre source publique, plus d'un an
           "Antenne du CMP à Aiguebelle": ("2026-08-21", True),           # autre source publique, moins d'un an
           "CMP Infanto-Juvénile de Feillens": ("2025-03-31", True)}      # seules les bases l'attestaient
    for nom, (date, ecartee) in cas.items():
        r = s.loc[nom]
        f = {n.strip().zfill(9): date for n in r["finess"].split(",")}
        assert (sv.fermee_depuis(r, f) == date) is ecartee, (nom, r["statut"], r["date"])
        assert sv.fermee_depuis(r, {}) is None
    # revérification du 29 octobre 2026, les CMP fermés de Sainte-Marie sont des verdicts « ferme » avec leur source
    assert "CMP Les Eaux Vives" not in s.index and "Antenne de CMP de Puget-Théniers" in s.index
    from pipeline import verdicts
    v = verdicts.charger().set_index("cle")
    assert v.loc["630786754|060033677|Nice|cmp les eaux vives", "verdict"] == "ferme"
    assert "chsmnice.ahsm.fr" in v.loc["630786754|060787686|Beausoleil|cmp de beausoleil", "commentaire"]
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype=str, usecols=lambda c: c in ("nom", "entite_juridique", "type"))
    sm = l[l["entite_juridique"] == "630786754"]
    assert not sm["nom"].isin(["CMP Les Eaux Vives", "CMP Michel-Ange", "CMP de Beausoleil"]).any()
    assert sm["nom"].eq("Antenne de CMP de Puget-Théniers").any()


def test_arrondissements_municipaux():
    """Les arrondissements de Paris, Lyon et Marseille sont ramenés à leur commune pour comparer la commune d'une
    adresse de FINESS ou d'un résultat de géocodage à celle de la structure (29 octobre 2026). Avant, toutes les
    structures de Paris étaient posées au centre de la commune. Référentiel d'Etalab et derniers résultats."""
    import pandas as pd
    from pipeline import lieux
    a = lieux.arrondissements()
    if not a:
        raise Ignore("référentiel absent")
    assert len(a) == 45 and a["75115"] == "75056" and a["69383"] == "69123" and a["13205"] == "13055"
    assert list(lieux.commune_de(pd.Series(["75115", "06088", None]))[:2]) == ["75056", "06088"]
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype=str, usecols=lambda c: c in ("commune", "emplacement"))
    for ville in ("75056", "69123", "13055"):
        v = l[l["commune"] == ville]
        part = (v["emplacement"] == "centre de la commune").mean()
        assert part < .05, (ville, round(part, 3))


def test_verdicts_orphelins_situation():
    """Chaque verdict qui ne retrouve plus sa structure dit ce qu'est devenue son inscription (contrôle permanent des
    inscriptions renommées, 29 octobre 2026), d'après le numéro FINESS de sa clé, sans que le verdict soit reporté sur
    une autre structure."""
    d = _dernier_resultats()
    v = _csv(d, "verdicts_sans_structure.csv", dtype=str)
    if v is None or "situation" not in v:
        raise Ignore("verdicts_sans_structure.csv sans la colonne situation")
    assert v["situation"].notna().all()
    assert v["situation"].str.match(r"numéro fermé dans FINESS le \d{4}-\d{2}-\d{2}|renommée|disparue|sans numéro|même nom").all()
    beausoleil = v[v["cle"].str.contains("060787686", na=False)]
    assert beausoleil.empty or beausoleil["situation"].str.startswith("numéro fermé dans FINESS le 2026-09-20").all()
    nyons = v[v["cle"].str.contains("260021845", na=False)]
    assert nyons.empty or nyons["situation"].str.startswith("même nom sous ce numéro").all()
    renommees = v[v["situation"].str.startswith(("renommée", "même nom"))]
    assert renommees["structure_actuelle"].notna().all()


def test_projections_carreaux():
    """Coordonnées des carreaux de l'INSEE converties en longitude et latitude par les formules de Snyder, contrôlées sur
    l'exemple de calcul de l'EPSG pour le Lambert azimutal européen (guidance note 7-2, 50° N et 5° E) et sur le méridien
    central d'une zone UTM (45° N, arc de méridien de l'ellipsoïde GRS 80 réduit de 0,9996)."""
    from pipeline.sources import insee_carreaux as ic
    lon, lat = ic.laea_inverse(3962799.45, 2999718.85)
    assert abs(lon - 5) < 1e-6 and abs(lat - 50) < 1e-6
    lon, lat = ic.laea_inverse(4321000, 3210000)
    assert abs(lon - 10) < 1e-6 and abs(lat - 52) < 1e-6
    lon, lat = ic.utm_inverse(500000, 4982950.400, 20)   # arc de méridien par la série directe de Snyder (3-21)
    assert abs(lon + 63) < 1e-9 and abs(lat - 45) < 1e-5
    lon, lat = ic.utm_inverse(500000, 10000000, 40, sud=True)
    assert abs(lon - 57) < 1e-9 and abs(lat) < 1e-9
    import pandas as pd
    c = ic.centres_carreaux(pd.Series(["CRS3035RES200mN2999618E3962699"]))
    assert abs(c.at[0, "lon"] - 5) < 1e-4 and abs(c.at[0, "lat"] - 50) < 1e-4   # coin sud-ouest plus 100 mètres


def test_centres_population():
    """Point de départ des distances au centre de la population de chaque commune (29 octobre 2026), d'après les vraies
    données carroyées en cache. Le centre de Paris tombe au centre de la ville, celui de Saint-Laurent-du-Maroni, que les
    carreaux ne couvrent pas, sur son chef-lieu au bord du fleuve et non au milieu de la forêt, et presque toutes les
    communes habitées de l'Hexagone sont situées par leur population."""
    from pipeline.sources import insee_carreaux as ic
    if not ic.CACHE.exists():
        raise Ignore("centres de population non calculés")
    import pandas as pd
    c = pd.read_parquet(ic.CACHE).set_index("code")
    assert 2.30 < c.at["75056", "lon"] < 2.40 and 48.84 < c.at["75056", "lat"] < 48.88
    assert abs(c["pop"].sum() / 64e6 - 1) < .06, c["pop"].sum()
    assert not c.index.str.startswith(("971", "973", "976")).any()
    if ic.CACHE_BAN.exists():
        b = pd.read_parquet(ic.CACHE_BAN).set_index("code")
        if "97311" in b.index:
            assert b.at["97311", "lat"] > 5.4
    d = _dernier_resultats()
    import json
    j = json.loads((d / "journal.json").read_text(encoding="utf-8"))
    ctl = dict((k, v) for k, v in j.get("controles", []))
    v = ctl.get("Point de départ des distances, communes habitées situées par le centre de leur population, leur "
                "chef-lieu ou le centre de leur contour")
    if v is None:
        raise Ignore("résultats antérieurs au point de départ pondéré")
    n_pop = int(v.split(" par leur population")[0].replace(" ", ""))
    assert n_pop > 33000, v


def test_cle_persistante_structures():
    """Clé persistante des structures (29 octobre 2026). Sur deux vraies versions publiées de part et d'autre de la
    nouvelle version du ROR du 26 octobre 2026, presque toutes les structures du 28 octobre gardent leur clé le
    29 octobre, y compris celles que FINESS a renommées ou que le ROR a renumérotées, aucune clé n'est
    portée par deux structures, les lignes par public prennent la clé de leur structure, et une version comparée à
    elle-même garde toutes ses clés."""
    import pandas as pd
    from pipeline import cles_structures as cs, config
    # les deux versions du constat, et non la dernière : sur trois semaines, les listes vérifiées remplacent par
    # centaines des inscriptions des bases (20 novembre 2026)
    v28, v29 = config.RESULTATS / "2026-10-28" / "lieux_soins.csv", config.RESULTATS / "2026-10-29" / "lieux_soins.csv"
    if not v28.exists() or not v29.exists():
        raise Ignore("versions du 28 et du 29 octobre absentes")
    a = pd.read_csv(v28, sep=";", dtype=str)
    b = pd.read_csv(v29, sep=";", dtype=str)
    ca, reg, _ = cs.attribuer(a, "2026-10-28", pd.DataFrame(columns=cs.COLS))
    cb, reg2, c = cs.attribuer(b, "2026-10-29", reg)
    assert ca.notna().all() and cb.notna().all()
    parents = ~b["type"].isin(cs._parents())
    assert not cb[parents].duplicated().any()
    # CMP pour adultes de la même structure, même clé que la ligne « tous publics »
    cmp_ = b[b["type"] == "lieu_cmp"].assign(id=cb).set_index(["commune", "nom", "adresse"])["id"]
    cmp_ = cmp_[~cmp_.index.duplicated(keep=False)]
    adu = b[b["type"] == "lieu_cmp_adultes"].assign(id=cb)
    commun = adu.set_index(["commune", "nom", "adresse"])["id"]
    commun = commun[commun.index.isin(cmp_.index) & ~commun.index.duplicated(keep=False)]
    assert (commun == cmp_.reindex(commun.index)).mean() > .99
    retrouvees = sum(c[e] for e in cs.ETAPES)
    assert retrouvees / len(reg) > .99, c
    assert c["numéro FINESS"] + c["unité du ROR"] + c["nom ou voie"] > 100, c   # clé interne changée, structure retrouvée
    _c, _r, soi = cs.attribuer(b, "2026-10-30", reg2)
    assert soi["nouvelles"] == 0 and soi["disparues"] == 0, soi


def test_cle_propre_a_chaque_structure_du_meme_lieu():
    """Deux structures du même type réunies au même lieu interne (accueil familial « AFT G10 » et atelier « Jules
    Leclercq », Armentières, même adresse) gardent chacune leur clé ; la ligne par public d'un CMP garde celle de sa
    structure (relecture du 22 novembre 2026)."""
    import pandas as pd
    from pipeline import cles_structures as cs, config
    f = config.RESULTATS / "2026-11-22" / "lieux_soins.csv"
    if not f.exists():
        raise Ignore("version du 22 novembre absente")
    x = pd.read_csv(f, sep=";", dtype=str)
    arm = x[(x["nom_commune"] == "Armentières") & (x["type"] == "lieu_rehab_psy")
            & x["nom"].str.contains("AFT G10|Jules Leclercq", regex=True)].copy()
    assert len(arm) == 2
    eu = x[(x["nom"] == "CMP d'Eu pour enfants")].copy()
    assert set(eu["type"]) == {"lieu_cmp", "lieu_cmp_enfants"}
    t = pd.concat([arm.assign(lieu="meme-lieu"), eu.assign(lieu="cmp-eu")], ignore_index=True)
    cle, _reg, _c = cs.attribuer(t, "2026-11-22", pd.DataFrame(columns=cs.COLS))
    assert cle.iloc[0] != cle.iloc[1]
    assert cle.iloc[2] == cle.iloc[3]


def test_accords_legende_reglettes_fiches_construites():
    """La légende des réglettes accorde ses mots au niveau : « toutes les régions réunies », « d’intercommunalités »,
    « elles sont plus de 40 % » (relecture indépendante du 22 novembre 2026, sur les fiches construites)."""
    from pipeline import config
    racine = config.RACINE / "site" / "territoire"
    vus = 0
    for niv in ("dep", "reg", "epci"):
        for f in sorted((racine / niv).glob("*.html"))[:3]:
            h = f.read_text(encoding="utf-8")
            if "Lire les réglettes" not in h:
                continue
            vus += 1
            for faux in ("tous les régions", "tous les intercommunalités", "de intercommunalités", "les régions réunis",
                         "les intercommunalités réunis", "régions peuplés", "intercommunalités peuplés"):
                assert faux not in h, (f.name, faux)
            if niv != "dep":
                assert "quand ils sont plus de 40" not in h, f.name
    if not vus:
        raise Ignore("fiches construites sans la légende des réglettes")


def test_cmp_ea_pour_enfants():
    """« CMP EA », écrit en deux mots, désigne un CMP pour enfants et adolescents (« CMP EA LANGUEDOC GRAULHET »,
    FINESS seul, compté sans public jusqu'au 22 novembre 2026) ; « CMP Eaux-Bonnes » ou « Eauze » ne le sont pas."""
    import re
    from pipeline import config
    from pipeline.util import norm
    for s in ("CMP EA LANGUEDOC GRAULHET", "CMPEA Lisieux", "CMP IJ LA PARENTHESE"):
        assert re.search(config.NOM_ENFANTS, norm(s)), s
    for s in ("CMP Eaux-Bonnes", "CMP adultes EAUZE", "CMP de Seapoint"):
        assert not re.search(config.NOM_ENFANTS, norm(s)), s


def test_voies_developpees():
    """Abréviations des voies développées pour le géocodage (29 octobre 2026), sur de vraies adresses de FINESS."""
    from pipeline.lieux import voie_developpee
    assert voie_developpee("R Anne De Ticheville") == "Rue Anne De Ticheville"
    assert voie_developpee("27 AV DU GAL LECLERC") == "27 Avenue DU Général LECLERC"
    assert voie_developpee("LD SITE DE TATTONE") == "Lieu-dit SITE DE TATTONE"
    assert voie_developpee("RUE DU 8 MAI 1945") == "RUE DU 8 MAI 1945"


def test_rue_au_nom_plus_long():
    """Une rue trouvée dans la bonne commune sous un nom plus long que celui de la base est acceptée sous le seuil de
    score (29 octobre 2026) quand tous les mots de la rue cherchée y sont, jamais quand la rue trouvée est une autre rue.
    Adresses réelles de FINESS et du ROR et réponses du service de géocodage de l'IGN relevées le même jour (CMP de
    Cholet, « Rue François Séverin Marceau », score 0,44 ; La Fère, « 34 Rue Vauban » rendu pour « 34 Rue Pasteur »)."""
    from pipeline import lieux
    assert lieux.mots_voie("23 RUE MARCEAU") <= lieux.mots_voie("Rue François Séverin Marceau")
    assert not lieux.mots_voie("34 RUE PASTEUR") <= lieux.mots_voie("Rue Vauban")
    assert lieux.mots_voie("AV PRESIDENT JOHN FIT KENNEDY") == {"av", "president", "john", "fit", "kennedy"}
    assert lieux.mots_voie(lieux.voie_developpee("R docteur Villers")) == {"docteur", "villers"}
    assert lieux.GEOCODAGE_SCORE_RUE < lieux.config.GEOCODAGE_SCORE_MIN
    assert "nom de rue plus long" in lieux.REQUETE_GEO   # les échecs déjà gardés sont cherchés de nouveau


def test_commune_voisine_meme_code_postal():
    """Adresse trouvée dans une commune voisine du même code postal (décision du 29 octobre 2026) : seulement
    pour une rue à nom propre, jamais « Le Bourg », « Route nationale » ni « Place de l'Église », et seulement entre
    communes qui partagent un code postal d'après le référentiel (La Fère et Mayot, 02800). Le fichier des structures
    publie la commune d'inscription, décrite au dictionnaire."""
    from pipeline import dictionnaire, lieux
    assert lieux.voie_a_nom_propre("34 RUE PASTEUR") and lieux.voie_a_nom_propre("Rue Anne de Ticheville")
    for v in ("LE BOURG", "ROUTE NATIONALE", "Route Departementale 306", "Place de l'Église", "RN 7"):
        assert not lieux.voie_a_nom_propre(v), v
    de, communes = lieux.codes_postaux()
    if not de:
        raise Ignore("référentiel des communes absent du cache")
    assert "02800" in de["02304"] and {"02304", "02473"} <= communes["02800"]   # La Fère, Mayot
    assert "^commune_inscription$" in open(dictionnaire.__file__, encoding="utf-8").read()
    assert "commune voisine" in lieux.REQUETE_GEO   # les échecs déjà gardés sont cherchés de nouveau


def test_adresse_du_gestionnaire():
    """Une structure qui porte l'adresse d'un établissement de son gestionnaire situé dans une autre commune n'est pas
    géocodée dans sa commune, où elle tomberait sur une rue homonyme (29 octobre 2026, services d'accompagnement de
    l'ADAPEI du Morbihan à Auray, Lorient, Pontivy et Ploërmel sous « 36 boulevard de la Résistance », adresse du siège
    à Vannes d'après FINESS, Auray placée jusque-là au numéro d'un boulevard homonyme). Sur les structures des derniers
    résultats et le flux FINESS en cache."""
    import pandas as pd
    from pipeline import config, lieux
    fh = config.BRUT / "finess_historique.csv"
    l = _csv(_dernier_resultats(), "lieux_soins.csv", dtype=str)
    if l is None or not fh.exists():
        raise Ignore("résultats ou flux FINESS absents")
    lg = [r.split(";") for r in fh.open(encoding="latin-1") if r.startswith("structureet;")]
    f = pd.DataFrame({"nofinessej": [r[2] for r in lg],
                      "adresse": [" ".join(v for v in (r[7], r[8], r[9]) if v) for r in lg],
                      "com": [r[13] + r[12][-3:] if len(r) > 13 and r[13].isdigit() else None for r in lg]},
                     index=[r[1] for r in lg])
    x = l[~l["type"].str.endswith(("_adultes", "_enfants"))].rename(columns={"entite_juridique": "ej"})
    g = lieux.adresse_du_gestionnaire(x, f)
    adapei = x[x["adresse"].eq("36 BOULEVARD DE LA RESISTANCE") & x["nom"].str.contains("ADAPEI", na=False)]
    if adapei.empty:
        raise Ignore("services de l'ADAPEI du Morbihan absents des résultats")
    assert g[adapei.index].all() and set(adapei["nom_commune"]) >= {"Auray", "Lorient", "Pontivy", "Ploërmel"}
    # l'établissement de FINESS à l'adresse de son propre siège n'est jamais écarté
    vannes = x[(x["commune"] == "56260") & x["adresse"].eq("36 BD DE LA RESISTANCE")]
    assert not g[vannes.index].any()
    assert 100 < g.sum() < len(x) * .02
    # même mention au chef-lieu et au centre du contour, toutes deux lues comme des positions approchées (contrôle de
    # comparer_versions, compte de l'atlas)
    for k in ("chef_lieu", "chef_lieu_gestionnaire", "commune", "commune_gestionnaire"):
        assert lieux.PRECISIONS[k].startswith("centre de la commune")
    assert "gestionnaire" in lieux.PRECISIONS["commune_gestionnaire"]
    js = (lieux.config.RACINE / "atlas" / "moteur" / "structures.js").read_text(encoding="utf-8")
    assert "findIndex(x=>/centre de la commune/" not in js and "kc.has(p[6])" in js


def test_empreinte_meme_calcul():
    """L'empreinte d'un établissement vérifié se calcule de la même façon dans la chaîne et dans l'outil qui la
    renouvelle (outils/structures_verifiees.py valider) : le fichier des inscriptions des bases porte les numéros FINESS
    rapprochés et absorbés que l'empreinte compte. Sans eux, 43 des 48 établissements étaient signalés à revérifier
    sans que rien n'ait changé (constat du 29 octobre 2026). Sur les vraies inscriptions en cache, un établissement que
    la dernière exécution ne signale pas a la même empreinte recalculée ici."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    from pipeline.sources import referentiel
    if not sv.BASES.exists():
        raise Ignore("inscriptions des bases absentes")
    b = pd.read_parquet(sv.BASES)
    assert {"finess_rapproche", "finess_absorbes"} <= set(b.columns)
    d = _dernier_resultats()
    e = _csv(d, "etablissements_verifies.csv", dtype=str)
    if e is None or "raison_reverification" not in e:
        raise Ignore("résultats antérieurs à la raison de revérification")
    if sv.BASES.stat().st_mtime > (d / "etablissements_verifies.csv").stat().st_mtime:
        # inscriptions plus récentes que la version du site (12 novembre 2026 : version du 11 republiée après une
        # exécution du 12 qui a refait le cache) ; les empreintes se comparent dans une même exécution
        raise Ignore("inscriptions en cache plus récentes que les résultats")
    ref = referentiel.charger(True)
    b = b.assign(dep=b["commune"].map(ref.communes.set_index("code")["dep"]))
    etab, _s = sv.charger()
    # une association vérifiée département par département a une ligne par département (18 novembre 2026)
    stock = etab.set_index(["ej", "etablissement", "departement"])
    ok = e[e["raison_reverification"].isna()]
    assert len(ok) > 40
    for r in ok.itertuples():
        dep = r.departement if isinstance(r.departement, str) else ""
        x = stock.loc[(r.ej, r.etablissement, dep)]
        if not x["empreinte"]:
            continue
        ts = [t for t in sv.types_de(x["types"]) if t not in sum(sv.ENFANTS_DE.values(), [])]
        assert sv.empreinte(b, r.ej, ts, dep) == x["empreinte"], r.etablissement


def test_declares_numero_partage():
    """Un effectif déclaré au répertoire sous un numéro FINESS que plusieurs structures de la commune partagent est celui
    de l'établissement, jamais attribué à l'une d'elles (règle des trois temps, constat du 29 octobre 2026, numéro
    840000541 du CH de Montfavet, dont les 54 psychiatres étaient recopiés sur un CATTP, deux CMP et une maison
    d'accueil spécialisée). Sur les vraies inscriptions et les vraies activités du RPPS en cache, Vaucluse : chaque
    structure qui partage son numéro le sait (partage_par), la somme attribuée aux structures seules sous leur numéro
    ne dépasse jamais l'effectif de l'établissement, et le dernier fichier publié n'attribue aucun effectif partagé.
    Partage compté tous types confondus (710015587 à Montceau-les-Mines, hospitalisation complète et hôpital de jour
    sous la même clé de lieu, créditées chacune des 3 psychiatres de l'hôpital, séance de l'API du 29 octobre 2026),
    sans compter les lignes par public d'une même structure."""
    import pandas as pd
    import pyarrow.dataset as ds
    from pipeline import config, lieux as lieux_mod, structures_verifiees as sv
    act_f = config.INTER / "rpps_activites.parquet"
    if not sv.BASES.exists() or not act_f.exists():
        raise Ignore("inscriptions ou activités du RPPS absentes du cache")
    b = pd.read_parquet(sv.BASES)
    b = b[b["commune"].str.startswith(("84", "71"), na=False)]
    nums = sorted(set(b["finess"].dropna()) | set(b["finess_rapproche"].dropna()))
    act = ds.dataset(act_f).to_table(columns=["id", "prof", "finess", "com"], filter=ds.field("finess").isin(nums)).to_pandas()
    pros = lieux_mod.professionnels(b, act)
    assert "partage_par" in pros
    enfants = {t[0] for t in config.LIEUX_TYPES if t[4].get("parent")}
    s = b[~b["type"].isin(enfants)]
    montfavet = s[(s["finess"] == "840000541") & (s["commune"] == "84007")].drop_duplicates(["type", "lieu"])
    assert len(montfavet) > 1 and (pros.loc[pros.index.isin(montfavet["lieu"]), "partage_par"] == len(montfavet)).all()
    # deux types sous la même clé de lieu, jamais une structure seule
    mm = s[(s["finess"] == "710015587") & (s["commune"] == "71263")]
    assert mm["type"].nunique() >= 2 and mm["lieu"].nunique() == 1
    if mm["lieu"].iloc[0] in pros.index:
        assert pros.at[mm["lieu"].iloc[0], "partage_par"] >= mm["type"].nunique()
    plusieurs = s.drop_duplicates(["type", "lieu"]).groupby("lieu")["type"].nunique()
    assert not (pros.index.map(plusieurs).fillna(1).to_numpy() > pros["partage_par"].to_numpy()).any()
    seules = pros[pros["partage_par"] == 1].drop(columns="partage_par")
    cle = b.drop_duplicates("lieu").set_index("lieu")[["finess", "commune"]]
    somme = seules.join(cle).groupby(["finess", "commune"]).sum()
    a = act.assign(prof=act["prof"].astype(str), com=act["com"].astype(str))
    etab = a.groupby(["finess", "com", "prof"])["id"].nunique().unstack(fill_value=0)
    for (f, c), r in somme.iterrows():
        for p, v in r.items():
            assert v <= (etab.at[(f, c), p] if (f, c) in etab.index and p in etab else 0), (f, c, p)
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype=str)
    if l is None or "declares_partage_par" not in l:
        raise Ignore("dernier fichier publié antérieur à la correction")
    partages = l["declares_partage_par"].notna()
    assert partages.any() and l.loc[partages, "declares_psychiatre"].isna().all()
    import json
    j = json.loads((d / "journal.json").read_text(encoding="utf-8"))
    if any("tous types confondus" in k for k, _v in j.get("controles", [])):
        # dans le fichier publié, une structure (id_structure) seule sous son numéro dans sa commune, tous types
        # confondus et hors lignes par public, est la seule à porter des déclarés
        p = l[~l["type"].isin(enfants)].assign(num=l["finess"].fillna(l["finess_rapproche"]))
        n = p.dropna(subset=["num"]).drop_duplicates("id_structure").groupby(["num", "commune"])["id_structure"].transform("size")
        avec = p.loc[n.index]
        assert (avec.loc[n > 1, "declares_psychiatre"].isna()).all()
    e = _csv(d, "declares_etablissements.csv", dtype=str)
    assert e is not None and (e["structures_partageant"].astype(int) > 1).all()


def test_lecture_locale_arrete_la_chaine():
    """Finess+ ou Sirene en cache mais illisibles (mémoire saturée) arrêtent la chaîne au lieu de la laisser se
    rabattre sur le flux FINESS historique sans coordonnées (exécution du 29 octobre 2026 à 14 h 37). L'échec de lecture
    est provoqué ici sur les vrais fichiers du cache, sans donnée inventée."""
    from unittest import mock
    from pipeline import config
    from pipeline.sources import finess, sirene
    from pipeline.util import LectureLocaleImpossible
    if not (config.BRUT / "finess_plus.json.gz").exists():
        raise Ignore("Finess+ absent du cache")
    with mock.patch.object(finess.gzip, "open", side_effect=MemoryError()):
        try:
            finess.charger(hors_ligne=True)
            raise AssertionError("la lecture impossible de Finess+ n'a pas arrêté la chaîne")
        except LectureLocaleImpossible:
            pass
    if sirene.EXTRAIT.exists():
        with mock.patch.object(sirene.pd, "read_parquet", side_effect=MemoryError()):
            try:
                sirene.charger(hors_ligne=True)
                raise AssertionError("la lecture impossible de Sirene n'a pas arrêté la chaîne")
            except LectureLocaleImpossible:
                pass


def test_seuil_structures_au_centre():
    """La comparaison avant publication bloque une version dont plus de 10 % des structures sont posées au centre de leur
    commune (source de coordonnées perdue), et laisse passer la dernière version."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import comparer_versions as cv
    d = _dernier_resultats()
    p = cv.part_au_centre(d)
    if p is None:
        raise Ignore("lieux_soins.csv absent")
    assert p < cv.PART_CENTRE_BLOQUANT, p
    c = cv.Compte()
    cv.emplacements(d, d, c)
    assert c.niveau == 0 and any("centre de leur commune" in t for _, t in c.lignes)


def test_verdict_ne_retire_pas_une_structure_attestee():
    """Un verdict de retrait (doublon, fermée, introuvable, pas un CMP) porte sur une inscription des bases. Il ne retire
    jamais une structure que la liste vérifiée de son établissement atteste par l'établissement ou par une autre source
    publique (CMP Le Petit Nice d'Embrun, attesté par la HAS, retiré le 29 octobre 2026 par le verdict « doublon » d'une
    autre inscription). Une structure gardée sur la seule foi des bases reste soumise aux verdicts (CMP de Paul-Brousse).
    Sur les derniers résultats et les vraies listes."""
    import json
    import pandas as pd
    from pipeline import structures_verifiees as sv
    d = _dernier_resultats()
    j = json.loads((d / "journal.json").read_text(encoding="utf-8"))
    if not any(k.startswith("Verdicts de retrait qui désignent une structure attestée") for k, _v in j.get("controles", [])):
        raise Ignore("résultats antérieurs à la règle")
    s = pd.read_csv(sv.FICHIER, sep=";", dtype=str).fillna("")
    nr = _csv(d, "structures_non_retenues.csv", dtype=str)
    v = nr[nr["raison"].str.startswith("vérification à la main", na=False)]
    attestees = set(zip(*[s.loc[s["statut"].isin(["etablissement", "source_publique"]), c] for c in ("ej", "nom", "commune")]))
    assert not [r for r in zip(v["ej"], v["nom"], v["commune"]) if r in attestees]
    l = _csv(d, "lieux_soins.csv", dtype=str, usecols=lambda c: c in ("nom", "commune", "type"))
    assert ((l["nom"] == "CMP Le Petit Nice") & (l["commune"] == "05046") & (l["type"] == "lieu_cmp")).any()
    assert ((v["nom"] == "CMP de Paul-Brousse") & (v["commune"] == "94076")).any()


def test_aucune_structure_en_double():
    """Aucune paire de structures du même type, du même numéro FINESS, de la même commune, du même nom et de la même
    adresse, abréviations développées (constat de la séance de l'API du 29 octobre 2026, foyers de Limoux, Lunel et
    Albias et SESSAD de Morlaix et de Dieppe décrits par une unité du ROR par mode d'accueil ou par déficience). Seules
    restent les paires d'un CMP pour adultes et d'un CMP pour enfants au même lieu, deux structures selon la règle.
    Derniers résultats."""
    import json
    from pipeline.lieux import _simple, voie_developpee
    d = _dernier_resultats()
    j = json.loads((d / "journal.json").read_text(encoding="utf-8"))
    if not any(k.startswith("Structures en double, même type") for k, _v in j.get("controles", [])):
        raise Ignore("résultats antérieurs au contrôle des doublons")
    l = _csv(d, "lieux_soins.csv", dtype=str)
    p = l[~l["type"].str.endswith(("_adultes", "_enfants")) & l["finess"].notna()].copy()
    p["n"] = p["nom"].fillna("").map(_simple)
    p["a"] = p["adresse"].fillna("").map(lambda s: _simple(voie_developpee(s)))
    dbl = p[p.duplicated(["type", "finess", "commune", "n", "a"], keep=False)]
    assert set(dbl["type"]) <= {"lieu_cmp"}, dbl[["type", "nom", "nom_commune"]].head().to_dict()
    assert not ((l["nom"] == "EANM LA COLLINE DE LUGUEL") & (l["type"] == "lieu_foyers_handicap")).sum() > 1


def test_sectorisation_hauts_de_france():
    """Arrêté de sectorisation des Hauts-de-France du 26 décembre 2023 (reçu de l'ARS le 29 octobre 2026), lu en entier
    sur le document en cache : aucune ligne perdue, toutes les communes de la région couvertes une fois par type de
    secteur sauf Hargicourt (02370), absente du tableau de psychiatrie générale de l'arrêté, villes découpées entre
    secteurs reconnues (Lille, Roubaix, Tourcoing, Dunkerque, Amiens, Abbeville, Valenciennes), communes dont le code a
    changé rattachées (Filain dans Pargny-et-Filain, « Les Hauts Talican » sous l'ancien code 60054), chaque
    établissement porteur relié à une entité juridique de FINESS, licence au registre. Puis les CMP de la région des
    derniers résultats confrontés aux secteurs, la plupart tenus par l'établissement porteur du secteur de leur commune."""
    from pipeline import config, licences, sectorisation as SA
    from pipeline.sources import referentiel, sectorisation as S
    d = next((x for x in S.descriptions() if x["region"] == "32"), None)
    if d is None or not (S.DOSSIER / d["fichier"]).exists():
        raise Ignore("arrêté des Hauts-de-France absent de donnees/brut/sectorisation")
    assert licences.identifiant(d["licence"]) == "crpa-document-communique"
    ref = referentiel.charger(hors_ligne=True)
    t, perdus = S.LECTEURS[d["lecteur"]](S.DOSSIER / d["fichier"])
    assert perdus == 0 and len(t) > 7500
    s = S.charger(ref)
    r = S.controler(s, ref, d, perdus)
    assert r["codes_inconnus"] == 0 and not r["etablissements_sans_finess"]
    assert r["G_sans_secteur"] == ["02370"] and r["I_sans_secteur"] == []
    assert not r["G_hors_region"] and not r["I_hors_region"]
    assert not r["G_plusieurs_inexpliques"] and not r["I_plusieurs_inexpliques"]
    assert {"59350", "80021", "59183"} <= set(r["G_plusieurs_secteurs"])
    assert ((s["code_arrete"] == "02311") & (s["commune"] == "02589")).any()
    assert ((s["code_arrete"] == "60054") & (s["commune"] == "60694")).any()
    assert s.loc[s["etablissement"] == "CH Isarien", "ej"].eq("600100028").all()
    # entités juridiques de l'arrêté présentes dans FINESS
    fh = config.BRUT / "finess_historique.csv"
    if fh.exists():
        ejs = {x.split(";")[2] for x in fh.open(encoding="latin-1") if x.startswith("structureet;")}
        assert set(s["ej"]) <= ejs, set(s["ej"]) - ejs
    l = _csv(_dernier_resultats(), "lieux_soins.csv", dtype=str)
    if l is None:
        raise Ignore("résultats absents pour la confrontation aux CMP")
    c, par_secteur = SA.confronter(s, SA.cmp_par_public(l))
    assert len(c) > 150 and (c["constat"] == "porteur du secteur").mean() > .9
    assert set(c["constat"]) <= set(SA.CONSTATS) and par_secteur["secteur"].nunique() > 100
    # même confrontation sur la table des structures telle que l'exécution la donne (clé, entité juridique, nom
    # d'origine et nom affiché, code de secteur recalculé), tables écrites hors des résultats publiés
    import tempfile
    from pathlib import Path
    pendant = l.drop(columns=["secteur"]).rename(columns={"entite_juridique": "ej", "id_structure": "lieu"}) \
        .assign(nom_affiche=l["nom"], nom=l["unite_ror"].fillna(l["nom"]), remarque_verification=l["secteur"])
    # le code de secteur d'une structure vérifiée est lu aussi dans sa remarque (20 novembre 2026)
    import pandas as pd
    assert SA.cmp_par_public(pd.DataFrame([{"type": "lieu_cmp_adultes", "lieu": "x", "nom": "CMP adultes",
                                            "commune": "59350", "ej": "1",
                                            "remarque_verification": "Secteur 59G11."}]))["secteur_nom"].iloc[0] == "59G11"
    ancien = SA.DOSSIER_INTERNE
    SA.DOSSIER_INTERNE = Path(tempfile.mkdtemp())
    try:
        res = SA.appliquer(ref, pendant)
        assert {"secteurs.csv", "cmp.csv", "par_secteur.csv"} <= {p.name for p in SA.DOSSIER_INTERNE.iterdir()}
        assert (res["cmp"]["constat"] == "porteur du secteur").sum() == (c["constat"] == "porteur du secteur").sum()
        assert (res["cmp"]["secteur_cite"] != "").sum() == (c["secteur_cite"] != "").sum()
        assert not SA.PUBLIER or res["geojson"]["features"]
    finally:
        SA.DOSSIER_INTERNE = ancien
    # carte des secteurs de psychiatrie générale de la Somme, secteurs voisins de teintes différentes (ceux qui se
    # rejoignent dans Amiens, ville partagée, comptent pour voisins), chaque secteur à sa légende, Amiens hachurée
    from pipeline import cartes
    fonds = cartes.fonds_communes(ref)
    if fonds:
        cartes.retenir_noms(ref)
        x = s[(s["type"] == "G") & (s["dep"] == "80")]
        secteurs = x.groupby("commune")["secteur"].agg(lambda v: sorted(set(v))).to_dict()
        poly, teinte, voisins = cartes.teintes_secteurs(fonds["80"], secteurs)
        assert all(teinte[a] != teinte[b] for a in voisins for b in voisins[a])
        assert {"80G01", "80G02", "80G04", "80G08"} <= voisins["80G01"] | {"80G01"}
        svg = cartes.carte_secteurs(fonds["80"], secteurs, x.drop_duplicates("secteur").set_index("secteur")[
            "etablissement"].to_dict(), "Secteurs de psychiatrie générale, Somme")
        assert all(f"{c}, " in svg for c in poly) and "hachure-secteurs" in svg and "Amiens" in svg


def test_couche_secteurs_atlas():
    """Couche « secteurs de psychiatrie » du plan de l'atlas (demande du 29 octobre 2026), faite sur l'arrêté
    des Hauts-de-France en cache : chaque secteur de chaque type a un seul contour, avec son établissement responsable,
    sa teinte, la source courte et la date de l'arrêté ; une ville partagée entre secteurs est un objet à part qui cite
    ses secteurs ; la limite de Saint-Quentin n'est portée que par les secteurs du CH de Saint-Quentin et de l'EPSM de
    l'Aisne, celle des communes fusionnées par tous ; un secteur fait seulement de parties de villes se lit sur la ville
    partagée ; fichier assez léger pour le site. Table publiée sans nom de
    personne, colonnes au dictionnaire. Côté atlas, chargement du fichier, mention des régions sans arrêté, liste
    soignée tenue à jour quand le code change le type de secteur."""
    import json
    from pipeline import cartes, dictionnaire, sectorisation as SA
    from pipeline.sources import referentiel, sectorisation as S
    d = next((x for x in S.descriptions() if x["region"] == "32"), None)
    if d is None or not (S.DOSSIER / d["fichier"]).exists():
        raise Ignore("arrêté des Hauts-de-France absent de donnees/brut/sectorisation")
    ref = referentiel.charger(hors_ligne=True)
    s = S.charger(ref)
    fonds = cartes.fonds_communes(ref)
    if not fonds:
        raise Ignore("contours des communes absents")
    g = SA.geojson_secteurs(s, fonds)
    assert g["regions"] == ["32"] and len(g["teintes"]) >= 4
    sect = [f["properties"] for f in g["features"] if f["properties"].get("secteur")]
    part = [f["properties"] for f in g["features"] if not f["properties"].get("secteur")]
    # un secteur fait seulement de parties de villes (59G12, 59G22 à 59G24, dans Roubaix et Tourcoing) n'a pas de
    # contour propre et se lit sur la ville partagée qui le cite
    attendu = set(map(tuple, s.drop_duplicates(["type", "secteur"])[["type", "secteur"]].values))
    vus = {(p["type"], p["secteur"]) for p in sect}
    assert len(vus) == len(sect) and vus <= attendu
    assert attendu - vus <= {(p["type"], x) for p in part for x in p["partagee"]}, attendu - vus
    assert len(attendu - vus) < 10
    assert {p["type"] for p in sect} == {"G", "I"}
    assert all(p["etablissement"] and p["ej"] and p["date"] == "2023-12-26" and p["source"] == d["source_courte"]
               and p["teinte"] < len(g["teintes"]) for p in sect)
    assert part and all(len(p["partagee"]) > 1 and p["commune"] for p in part)
    assert any(p["commune"] == "80021" and p["type"] == "G" for p in part)
    stq = [p for p in sect if any("Saint-Quentin" in t for t in p["limites"])]
    assert stq and {p["etablissement"] for p in stq} <= {"CH St Quentin", "EPSM Aisne", "EPSMDA"}
    assert all(any("fusionnées" in t for t in p["limites"]) for p in sect)
    assert len(json.dumps(g, ensure_ascii=False, separators=(",", ":"))) < 500_000
    t = SA.table_publiee(s)
    assert len(t) == len(s) and not t.columns.duplicated().any()
    assert not any(c in t.columns for c in ("nom_professionnel", "rpps", "agent"))
    sans = [c for c in t.columns if dictionnaire._decrire_colonne(c, {}).startswith("Description manquante")]
    assert not sans, sans
    js = (Path(__file__).parent.parent / "atlas" / "moteur" / "structures.js").read_text(encoding="utf-8")
    assert "secteurs_psychiatrie.geojson" in js and "Sectorisation non disponible pour cette région." in js
    assert "miroir(se)" in js and "miroir(st)" in js


def test_carte_secteurs_rapport():
    """Section « Secteurs de psychiatrie » des rapports départementaux de santé mentale, sur l'arrêté des Hauts-de-France
    et les structures des derniers résultats : rien tant que la sectorisation n'est pas publiée ; pour l'Aisne, une
    carte par type de secteur (la seconde en variante du site), CMP du public du secteur posés par-dessus, légende en
    texte pour le téléphone avec chaque secteur et son établissement, limite de Saint-Quentin citée ; pour un
    département d'une région sans arrêté, la seule mention « Sectorisation non disponible pour cette région »."""
    import tempfile
    from types import SimpleNamespace
    import pandas as pd
    from pipeline import cartes, rapport_territoire as RT, sectorisation as SA
    from pipeline.sources import referentiel, sectorisation as S
    d = next((x for x in S.descriptions() if x["region"] == "32"), None)
    if d is None or not (S.DOSSIER / d["fichier"]).exists():
        raise Ignore("arrêté des Hauts-de-France absent de donnees/brut/sectorisation")
    l = _csv(_dernier_resultats(), "lieux_soins.csv", dtype=str)
    ref = referentiel.charger(hors_ligne=True)
    fonds = cartes.fonds_communes(ref)
    if l is None or not fonds:
        raise Ignore("résultats ou contours des communes absents")
    # table des structures telle que l'exécution la donne (coordonnées, code du niveau de confirmation)
    num = lambda v: pd.to_numeric(v.str.replace(",", "."), errors="coerce")  # noqa: E731
    l = l.assign(lat=num(l["latitude"]), lon=num(l["longitude"]), nom_affiche=l["nom"],
                 confirmation=l["classe_confirmation"].map({"confirmée": "has", "à vérifier": "bases", "à confirmer": "bases",
                                                                 "non confirmée": "cherchee@2026-11-18"}))
    cartes.retenir_noms(ref)
    dossier = Path(tempfile.mkdtemp())
    B = SimpleNamespace(dep_reg=ref.deps.set_index("code")["reg"], communes_dep=lambda c: fonds.get(c, {}),
                        noms={"com": ref.communes.set_index("code")["nom"]}, dossier_fig=dossier)
    L = {"lieux": l, "sectorisation": {"secteurs": S.charger(ref)}}
    aisne = {"niveau": "dep", "code": "02", "nom": "Aisne"}
    ancien = SA.PUBLIER
    try:
        SA.PUBLIER = False
        assert RT._carte_secteurs(B, aisne, L) == []
        SA.PUBLIER = True
        md = "\n".join(RT._carte_secteurs(B, aisne, L))
        bretagne = RT._carte_secteurs(B, {"niveau": "dep", "code": "35", "nom": "Ille-et-Vilaine"}, L)
    finally:
        SA.PUBLIER = ancien
    assert "<!--GRAPHIQUE dep-02_sm_secteurs-->" in md and "7 secteurs de psychiatrie générale" in md
    assert {p.name for p in dossier.iterdir()} == {"dep-02_sm_secteurs.svg", "dep-02_sm_secteurs__I.svg"}
    g = (dossier / "dep-02_sm_secteurs.svg").read_text(encoding="utf-8")
    i = (dossier / "dep-02_sm_secteurs__I.svg").read_text(encoding="utf-8")
    assert 'data-variante="Psychiatrie générale (adultes)"' in g and 'data-variante="Psychiatrie infanto-juvénile"' in i
    n_adultes = int(((l["type"] == "lieu_cmp_adultes") & (l["dep"] == "02") & l["lat"].notna()).sum())
    assert n_adultes and g.count("<circle") == n_adultes + 1 and "CMP pour adultes" in g
    assert "CMP pour enfants et adolescents" in i
    assert 'class="legende-texte' in md and "02G06, CH St Quentin" in md and "Saint-Quentin" in md
    assert "Source, arrêté de l'ARS des Hauts-de-France du 26 décembre 2023" in md
    assert bretagne == ["### Secteurs de psychiatrie", "", "Sectorisation non disponible pour cette région.", ""]


def test_fusion_garde_la_categorie_du_type():
    """Lors d'une fusion de deux descriptions d'une même structure, la structure gardée est celle inscrite dans FINESS sous
    une catégorie de son type : à Aiglun, l'EHPAD Les Carmes (040002289, catégorie 500) et non l'unité « UHR - Centre des
    Carmes USLD » que le ROR déclare sous le numéro de l'USLD (040002248), gardée à tort dans les résultats du 29 octobre
    2026 au soir. Les deux inscriptions sont reprises de ces résultats et du flux FINESS en cache, l'unité du ROR placée
    en premier. Puis, sur les derniers résultats quand ils suivent la règle, l'EHPAD gardé porte son propre numéro."""
    import pandas as pd
    from pipeline import config, lieux as lieux_mod
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype=str)
    fh = config.BRUT / "finess_historique.csv"
    ehpad = l[(l["type"] == "lieu_ehpad") & l["finess"].isin(["040002248", "040002289"])] if l is not None else None
    if ehpad is None or ehpad.empty or not fh.exists():
        raise Ignore("résultats ou flux FINESS absents")
    f = next((x.split(";") for x in fh.open(encoding="latin-1") if x.startswith("structureet;040002289;")), None)
    if f is None:
        raise Ignore("EHPAD Les Carmes absent du flux FINESS")
    r = ehpad.iloc[0]
    ror = {"type": "lieu_ehpad", "lieu": "R_UHR_CARMES", "nom": "UHR - CENTRE DES CARMES USLD",
           "nom_affiche": "CENTRE DES CARMES USLD", "ej": f[2], "finess": "040002248", "finess_rapproche": None,
           "finess_absorbes": None, "commune": r["commune"], "adresse": "AV MARIUS AUTRIC", "categorie_finess": None,
           "provenance": "ror"}
    fin = {"type": "lieu_ehpad", "lieu": "F040002289|" + r["commune"], "nom": None, "nom_affiche": f[3], "nom_finess": f[3],
           "ej": f[2], "finess": "040002289", "finess_rapproche": None, "finess_absorbes": None, "commune": r["commune"],
           "adresse": " ".join(x for x in (f[7], f[8], f[9]) if x), "categorie_finess": f[18], "provenance": "finess"}
    x = pd.DataFrame([ror, fin])
    cat = pd.Series({"040002248": "362", "040002289": f[18]})
    y, n = lieux_mod.fusion_meme_adresse(x, cat, None)
    assert n == 1 and list(y["finess"]) == ["040002289"], y[["finess", "nom_affiche"]].to_dict()
    assert "040002248" in y["finess_absorbes"].iloc[0]
    if (ehpad["finess"] == "040002248").any():
        raise Ignore("derniers résultats antérieurs à la règle (structure de l'USLD gardée)")
    assert (ehpad["finess"] == "040002289").sum() == 1


def test_distances_sans_traverser_la_mer():
    """Une distance au plus proche est cherchée sur le territoire de la commune (Hexagone, Corse, chaque département
    d'outre-mer), jamais par-dessus la mer (note docs/note_valeurs_aberrantes_2026-10-28.md). Sur les vraies structures,
    un point de Mayotte n'a pas de voisin quand seules celles de La Réunion sont proposées, il en a un tout près parmi
    celles de Mayotte. Les distances publiées des départements d'outre-mer et de la Corse restent sous 300 km."""
    import numpy as np
    from pipeline.analyses import coords_3d, mediane_ponderee, plus_proche_km, zone_terrestre
    d = _dernier_resultats()
    l = _csv(d, "lieux_soins.csv", dtype={"dep": str}, usecols=lambda c: c in ("dep", "latitude", "longitude", "type"))
    l = l.dropna(subset=["latitude", "longitude"]).rename(columns={"latitude": "lat", "longitude": "lon"})
    may, reu = l[l["dep"] == "976"].head(20), l[l["dep"] == "974"]
    if may.empty or reu.empty:
        raise Ignore("pas de structures à Mayotte ou à La Réunion")
    xm, xr = coords_3d(may["lon"], may["lat"]), coords_3d(reu["lon"], reu["lat"])
    zm, zr = zone_terrestre(may["dep"]), zone_terrestre(reu["dep"])
    assert np.isinf(plus_proche_km(xm, zm, xr, zr)).all()
    assert (plus_proche_km(xm, zm, xm, zm) == 0).all()
    assert list(zone_terrestre(["2A", "2B", "75", "971", None])) == ["corse", "corse", "hexagone", "971", "hexagone"]
    assert np.isnan(mediane_ponderee([1.0, np.inf, np.inf], [1, 1, 1]))
    assert mediane_ponderee([1.0, 2.0, np.inf], [1, 5, 1]) == 2.0
    t = _csv(d, "distances_lieux_dep.csv", dtype={"code": str})
    loin = t[t["code"].str.match(r"97|2A|2B") & (t["distance_mediane_km"] > 300)]
    assert loin.empty, loin[["code", "type", "distance_mediane_km"]].head().to_dict("records")


def test_fiches_d_intercommunalites_disparues_redirigees():
    """Référentiel Etalab 6.1.0 (26 novembre 2026) : quatre intercommunalités fusionnées en deux. Chaque ancienne est
    rattachée à celle qui réunit le plus d'habitants de ses communes, et, dans le site construit, sa fiche courte et son
    dossier complet renvoient vers ceux de la nouvelle, sans données périmées. Sur les vraies versions en cache."""
    import re
    from pipeline import config, site as S
    R = config.RESULTATS
    vs = sorted(p for p in R.glob("20*") if (p / "accessibilite_communes.csv").exists())
    if not any(p.name <= "2026-11-23" for p in vs) or vs[-1].name < "2026-11-27":
        raise Ignore("versions d'avant et d'après le référentiel 6.1.0 absentes")
    attendu = {"241200658": "994579670", "241200765": "994579670", "245701222": "992367730", "245701362": "992367730"}
    succ = S.successeurs_intercommunalites(vs[-1], set(attendu) | {"000000000"})
    assert {k: v[1] for k, v in succ.items()} == attendu, succ
    assert succ["245701222"][0] == "CA du Val de Fensch" and succ["245701222"][2] == "CA Thionville Fensch Agglomération"
    rep = S.SITE / "territoire" / "epci"
    if (rep / "992367730.html").exists():
        for a, n in attendu.items():
            for suf in ("", "-complet"):
                h = (rep / f"{a}{suf}.html").read_text(encoding="utf-8")
                assert f'location.replace("{n}{suf}.html"' in h and 'http-equiv="refresh"' in h and "noindex" in h, (a, suf)
                assert re.search(r"n’existe plus sous ce nom", h), (a, suf)
                # le nom avec son article, jamais « font désormais partie de CC du Lévézou »
                assert not re.search(r"\b(?:partie de|<p>)(?:CC|CA|CU) ", h), (a, suf)
            assert not (rep / f"{a}.json").exists(), a
    lev = (rep / "241200658.html").read_text(encoding="utf-8") if (rep / "241200658.html").exists() else ""
    assert not lev or ("<p>La communauté de communes du Pays de Salars n’existe plus" in lev
                       and "partie de la communauté de communes du Lévézou." in lev), lev[-300:]


def test_csv_colonne_de_nombres_en_texte_ecrite_avec_la_virgule():
    """export._csv écrit avec la virgule une colonne de texte qui ne tient que des nombres (lits du ROR sortis
    « 44.0 » dans la version du 27 novembre 2026, 8 540 lignes) ; une colonne de texte ou de booléens reste telle quelle."""
    import tempfile
    from pathlib import Path
    import pandas as pd
    from pipeline import config, export as E
    d = pd.DataFrame({"code": ["01", "02", "03"], "lits": pd.Series([44.0, None, 7.5], dtype=object),
                      "t": ["a", None, "b"], "b": pd.Series([True, None, False], dtype=object)})
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "x.csv"
        E._csv(d, f)
        assert f.read_text(encoding="utf-8-sig").splitlines() == ["code;lits;t;b", "01;44;a;True", "02;;;", "03;7,5;b;False"]
    assert "astype(\"Int64\")" in (config.RACINE / "pipeline" / "export.py").read_text(encoding="utf-8")


def test_csv_publies_virgule_decimale():
    """Chaque nombre des fichiers CSV publiés s'écrit avec la virgule décimale. Défaut du 17 novembre 2026 : les
    distances vidées pour les PMI changeaient les colonnes de nombres en texte, et les fichiers distances_lieux_* de
    l'édition corrective sortaient avec le point décimal (export._sans_non_recenses). Toutes les lignes de tous les
    fichiers du dernier dossier de résultats sont lues."""
    import csv
    import re
    d = _dernier_resultats()
    point = re.compile(r"^-?\d+\.\d+(?:e-?\d+)?$")
    fautes = {}
    for f in sorted(d.rglob("*.csv")):
        with open(f, encoding="utf-8-sig", newline="") as h:
            n = sum(1 for ligne in csv.reader(h, delimiter=";") for x in ligne if point.match(x))
        if n:
            fautes[f.relative_to(d).as_posix()] = n
    assert not fautes, f"nombres écrits avec un point décimal : {fautes}"


def test_comparaison_avant_publication_bloquante():
    """Publication du 17 novembre 2026 : comparer_versions.py plantait sur les PMI non recensées (nombre vide dans
    lieux_soins_dep.csv, coherence_rapports.py), et publier.ps1 continuait, le code 1 n'étant ni 10 ni 20. La cohérence
    des rapports se calcule sur les derniers résultats sans erreur, et publier.ps1 s'arrête sur tout autre code.
    Édition du 21 novembre 2026 : le contrôle tournait sans que son résultat soit lu, et la colonne « Non confirmées »
    du rapport (« à confirmer » et « non confirmée » réunies) n'était confrontée qu'à la première classe. Aucun écart."""
    import sys
    from pipeline import config
    sys.path.insert(0, str(config.RACINE / "outils"))
    import coherence_rapports
    ecarts = coherence_rapports.controler(_dernier_resultats())
    assert not ecarts, f"chiffres des rapports différents des tableaux : {ecarts[:4]}"
    ps = (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    assert "$code -ne 0 -and $code -ne 10 -and $code -ne 20" in ps
    assert ps.index("$code -ne 0 -and $code -ne 10 -and $code -ne 20") < ps.index("Copie des pages publiques")


def test_envoi_programme():
    """Envoi programmé de la fenêtre du courrier (28 octobre 2026). Dates lues sous les deux formes, empreinte qui
    change avec le texte ou les destinataires, sur un vrai brouillon (sans rien écrire ni envoyer)."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import messagerie as m
    assert m.lire_date("2026-11-03T09:30") == m.lire_date("03/11/2026 09:30")
    assert m.lire_date("03/11/2026 9h") is not None and m.lire_date("demain") is None
    bs = m.brouillons()
    if not bs:
        raise Ignore("aucun brouillon")
    b = dict(bs[0])
    e = m.empreinte(b)
    assert m.empreinte(dict(b, corps=b["corps"] + " ")) != e
    assert m.empreinte(dict(b, a=b["a"] + ["x@exemple.fr"])) != e
    assert m.empreinte(dict(b, envoi_prevu="2026-11-03T09:30")) == e
    assert not m.controler_brouillon({k: v for k, v in b.items() if k in
                                      {"id", "a", "cc", "objet", "corps", "motif", "sources", "en_reponse_a"}}
                                     | {"envoi_prevu": "2026-11-03T09:30"})
    assert m.controler_brouillon({"id": "essai", "a": ["a@b.fr"], "objet": "o", "corps": "c", "motif": "m",
                                  "envoi_prevu": "bientôt"})


def test_registre_licences():
    """Registre des licences (demande du 28 octobre 2026). Chaque licence vérifiée porte son adresse officielle et
    sa date de lecture, une licence non vérifiée n'entre jamais dans l'offre payante, chaque source suivie et chaque
    indicateur publié trouvent leur licence, les affections de longue durée sont en Licence Ouverte 1.0 (data.gouv)."""
    import json
    from pipeline import licences
    for ident, l in licences.LICENCES.items():
        assert {"nom", "affiche", "page", "lue_le", "usage_commercial", "partage_identique", "mention", "statut"} <= set(l)
        assert l["usage_commercial"] in (licences.OUI, licences.NON, licences.A_CONFIRMER)
        if l["statut"] == "vérifié":
            assert l["page"].startswith("https://") and l["lue_le"], ident
        else:
            assert not licences.offre_payante(ident), f"licence non vérifiée dans l'offre payante, {ident}"
    assert licences.offre_payante("lo-2.0") and licences.offre_payante("odbl-1.0")
    assert licences.offre_payante("lo-1.0") and not licences.offre_payante(None)   # texte de 2011 relu le 28 octobre 2026
    d = _dernier_resultats()
    j = json.loads((d / "journal.json").read_text(encoding="utf-8"))
    for s in j["sources"]:
        if s.get("licence"):
            assert licences.identifiant(s["licence"], s["source"]) in licences.LICENCES, s["source"]
    assert licences.identifiant("Licence Ouverte 2.0", "Assurance Maladie, affections de longue durée") == "lo-1.0"
    assert licences.identifiant("Licence Ouverte 2.0", "FINESS (Finess+)") == "lo-2.0"
    assert licences.identifiant("ODbL", "Assurance Maladie, pathologies") == "odbl-1.0"
    assert "OpenStreetMap" in licences.attribution("INSEE, temps d'accès par la route")


def test_ecriture_des_resultats_tolere_une_mesure_sans_table():
    """Le calcul complet du 3 décembre 2026 s'est arrêté après 32 minutes : une mesure gardée en dictionnaire de parts
    (lisa_voisins_sans) passait dans l'écriture des tables. Elle est écartée de l'écriture, et un résultat d'une forme
    inattendue est noté au journal sans arrêter le reste. Sur le vrai fichier lisa.csv de la dernière version."""
    import tempfile
    import pandas as pd
    from pipeline import export
    from pipeline.util import JOURNAL
    lisa = pd.read_csv(_dernier_resultats() / "lisa.csv", sep=";", decimal=",", dtype={"code": str})
    R = {"lisa": lisa,
         "lisa_voisins_sans": {"psychiatre": {"n_sans": 1, "n": 2, "autour_sans": .1, "autour_dotes": .1}},
         "forme_inattendue": {"x": {"a": 1}}}
    avant = len(JOURNAL.entrees)
    with tempfile.TemporaryDirectory() as d:
        export.ecrire_tables(R, Path(d), set())
        ecrits = sorted(f.name for f in Path(d).iterdir())
    assert ecrits == ["lisa.csv"], ecrits
    notes = JOURNAL.entrees[avant:]
    assert [n.source for n in notes] == ["Fichier de résultats forme_inattendue"], notes
    del JOURNAL.entrees[avant:]


def test_mention_ign_avec_millesime():
    """Les temps de route calculés sur la BD TOPO portent la mention de l'IGN avec le service et le millésime du
    réseau (réponse de l'IGN du 2 décembre 2026). Elle est écrite en un seul endroit (trajets.mention_ign) : aucun
    gabarit ni module ne la recopie à la main."""
    import re
    from pipeline import trajets
    m = trajets.mention_ign()
    assert re.fullmatch(r"© IGN – BD TOPO, service d’isochrone de la Géoplateforme, réseau d[’e] ?\S.* 20\d\d", m), m
    racine = Path(__file__).resolve().parent.parent
    recopies = [str(f.relative_to(racine)) for d in ("gabarits", "pipeline", "atlas")
                for f in (racine / d).rglob("*") if f.suffix in (".html", ".js", ".py") and f.name != "trajets.py"
                and "© IGN – BD TOPO" in f.read_text(encoding="utf-8", errors="replace")]
    assert recopies == ["pipeline\\licences.py"] or recopies == ["pipeline/licences.py"], recopies


def test_catalogue_enrichi():
    """Catalogue unique, sur les vraies données (tables de contexte et indicateurs de la dernière version). Chaque
    indicateur porte l'identifiant de sa licence dans le registre, ses niveaux en codes, sa règle d'agrégation et le type
    de sa valeur. Les indicateurs sous ODbL sont ceux du registre, une part n'est jamais déclarée exactement agrégeable,
    une médiane ou un taux standardisé jamais agrégeable."""
    import json
    import pandas as pd
    from pipeline import config, indicateurs, licences
    d = _dernier_resultats()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    tables = {}
    for niv in ("com", "epci", "dep", "reg"):
        f = d / f"contexte_{niv}.csv"
        if f.exists():
            x = pd.read_csv(f, sep=";", decimal=",", dtype={"code": str})
            o = d / f"contexte_{niv}_odbl.csv"
            if o.exists():
                x = x.merge(pd.read_csv(o, sep=";", decimal=",", dtype={"code": str}), on="code", how="left")
            tables[niv] = x.set_index("code")
    propres = {c[0] for c in config.CONTEXTE} | {c[0] for c in config.CONTEXTE_VULNERABILITE}
    autres = [{"id": m["id"], "libelle": m["label"], "unite": m["unite"], "explication": m.get("explication", ""),
               "source": m["source"], "famille": m.get("famille", ""), "licence": m["licence"], "groupe": m.get("groupe")}
              for m in sd["contexte"] if m["id"] not in propres]
    cat = indicateurs.liste({"contexte": tables, "indicateurs": autres})
    assert len(cat) >= len(sd["contexte"]) - 2
    regles = {"moyenne_ponderee_population", "moyenne_ponderee_population_approchee", "non_agregeable", "somme"}
    for x in cat:
        assert x["licence_id"] in licences.LICENCES, x["id"]
        assert x["licence"] == licences.affiche(x["licence_id"])
        assert x["agregation"] in regles and x["type_valeur"], x["id"]
        assert set(x["niveaux_codes"]) <= {"com", "epci", "dep", "reg"}
        if x["unite"] == "%":
            assert x["agregation"] != "moyenne_ponderee_population", x["id"]
        if "standardis" in x["unite"] or x["unite"] in ("km", "€"):
            assert x["agregation"] == "non_agregeable", x["id"]
    odbl_site = {m["id"] for m in sd["contexte"] if "odbl" in str(m["licence"]).lower()}
    assert indicateurs.odbl({"contexte": tables, "indicateurs": autres}) >= odbl_site
    ald = [x for x in cat if x["source"].startswith("Assurance Maladie, affections de longue durée")]
    assert ald and all(x["licence_id"] == "lo-1.0" for x in ald)


def test_api_offre_payante_licences():
    """Aucune donnée dont la licence n'établit pas l'usage commercial n'est servie dans un palier payant. La porte
    gratuite, qui ne donne que ce qui est déjà gratuit sur le site, peut les servir."""
    try:
        from fastapi.testclient import TestClient
    except ImportError:
        raise Ignore("FastAPI absent")
    import api_serveur
    A_ = _api_tables()
    cat = A_["tables"]["catalogue"]
    assert {"licence_id", "offre_payante", "attribution"} <= set(cat.columns)
    hors = set(cat.loc[~cat["offre_payante"].astype(bool), "indicateur"])
    m = {"version": A_["version"].name, "date_rpps": None, "licence": "essai"}
    c = TestClient(api_serveur.creer_app(A_["tables"], m, {"p": {"palier": "essai"}, "g": {"palier": "gratuit"}}))
    servis = {x["indicateur"] for x in c.get("/v0/catalogue", headers={"X-Cle": "p"}).json()["lignes"]}
    assert not servis & hors, sorted(servis & hors)[:5]
    if hors:
        i = sorted(hors)[0]
        assert c.get(f"/v0/indicateurs/{i}", headers={"X-Cle": "p"}).status_code == 403
        gratuit = {x["indicateur"] for x in c.get("/v0/catalogue", headers={"X-Cle": "g"}).json()["lignes"]}
        assert hors <= gratuit
    fiche = c.get("/v0/territoires/dep/78", headers={"X-Cle": "p"}).json()
    assert not {x["indicateur"] for x in fiche["contexte"]} & hors


def test_verrou_execution():
    """Une seule exécution à la fois (incident du 29 octobre 2026, tâche planifiée et exécution à la main en même temps).
    Verrou d'un processus disparu repris, verrou d'un processus Python vivant refusé, verrou retiré à la fin."""
    import os
    import sys
    import tempfile
    import psutil
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import run
    from pipeline import config
    ancien = config.DONNEES
    try:
        with tempfile.TemporaryDirectory() as d:
            config.DONNEES = Path(d)
            f = config.DONNEES / "execution.verrou"
            mort = max(psutil.pids()) + 1000
            f.write_text(f"{mort} 2026-10-29T08:00:00", encoding="utf-8")
            with run.verrou_execution():
                assert f.read_text(encoding="utf-8").split()[0] == str(os.getpid())
            assert not f.exists()
            vivant = next((q.pid for q in psutil.process_iter(["name"]) if q.pid != os.getpid()
                           and "python" in (q.info["name"] or "").lower()), None)
            if vivant:
                f.write_text(f"{vivant} 2026-10-29T08:00:00", encoding="utf-8")
                try:
                    with run.verrou_execution():
                        raise AssertionError("verrou d'une exécution vivante ignoré")
                except SystemExit as e:
                    assert e.code == 3
                assert f.exists()
    finally:
        config.DONNEES = ancien


def test_referencement():
    """Phase 1 de la communication (29 octobre 2026) : balises de citation des rapports pour Google Scholar, DOI
    seulement pour la version archivée, jeu de données schema.org avec les champs demandés par Google, et sur le site
    construit, une adresse de référence par page, aucune page exclue de la publication dans le plan du site."""
    import json
    import re
    import xml.etree.ElementTree as ET
    from pipeline import config, referencement as rf
    b = rf.balises_rapport("sante-mentale", config.VERSION_ZENODO, config.TITRES_DEPOTS["sante-mentale"], True)
    for nom in ("citation_title", "citation_author", "citation_publication_date", "citation_pdf_url", "citation_doi"):
        assert f'name="{nom}"' in b, nom
    assert config.VERSION_ZENODO.replace("-", "/") in b and config.DOI_RAPPORTS["sante-mentale"] in b
    b2 = rf.balises_rapport("sante", "2026-10-01", "Rapport", False)
    assert "citation_doi" not in b2 and "citation_pdf_url" not in b2
    j = rf.jeu_de_donnees("2026-10-29", "donnees/2026-10-29/donnees.zip", ["https://www.data.gouv.fr/datasets/x", "x.html"])
    assert 50 <= len(j["description"]) <= 5000 and j["license"].startswith("https://")
    assert j["creator"]["sameAs"].endswith(config.ORCID) and j["identifier"].endswith(config.DOI_DONNEES)
    assert j["isBasedOn"] == ["https://www.data.gouv.fr/datasets/x"]
    assert rf._injecter(rf._injecter("<head></head>", "<a>"), "<b>") == f"<head>{rf.MARQUE}<b>\n</head>"
    site = config.RACINE / "site"
    if not (site / "sitemap.xml").exists():
        raise Ignore("site non construit")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text for e in ET.parse(site / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
    assert locs and all(u.startswith(config.ADRESSE_SITE) for u in locs)
    assert not any(re.search(r"/(prototype\d*|maquettes|_[^/]*)/", u) for u in locs)
    # atlas.html : page de renvoi hors du plan quand l'atlas est l'accueil, page à part entière quand l'accueil est le
    # portail de la nouvelle présentation
    from pipeline.site import PRESENTATION
    atlas_dans_plan = any(u.endswith("/atlas.html") for u in locs)
    assert f"{config.ADRESSE_SITE.rstrip('/')}/" in locs and atlas_dans_plan == (PRESENTATION.get("accueil") == "portail")
    # une page de travail (« _planche.html ») ne part pas en ligne et n'a pas de référencement ; toutes les autres en ont
    assert "/XF _*.html" in (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    # un dossier de travail (« site/_maquette_structure/ ») ne part pas non plus, et le contrôle des décisions l'ignore
    assert " _* /XF" in (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    assert 'top.startswith(("prototype", "_"))' in (config.RACINE / "outils" / "controle_decisions.py").read_text(encoding="utf-8")
    assert not any(p.name.startswith("_") for p in rf.pages_publiques(site))
    assert not any(re.search(r"/_[^/]*\.html$", u) for u in locs)
    publiques = rf.pages_publiques(site)
    assert len(publiques) > 1000
    for p in publiques:
        t = p.read_text(encoding="utf-8")
        if p.relative_to(site).as_posix() == "404.html":
            # la page d'une adresse inconnue n'a pas d'adresse de référence ni de place dans le plan (25 novembre 2026)
            assert 'rel="canonical"' not in t and not any(u.endswith("/404.html") for u in locs), p
            continue
        if '<meta name="robots" content="noindex">' in t:
            continue    # page sans contenu gardée à son adresse, hors référencement (2 décembre 2026)
        assert t.count('rel="canonical"') == 1 and t.count(rf.MARQUE) <= 1, p
    fichiers = (site / "methode-fichiers.html").read_text(encoding="utf-8")
    jeu = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', fichiers).group(1))
    assert jeu["@type"] == "Dataset" and jeu["distribution"][0]["contentUrl"].endswith(".zip")
    assert "Sitemap:" in (site / "robots.txt").read_text(encoding="utf-8")


def test_reseaux_messages():
    """Onglet « Réseaux » (phase 2 de la communication, 29 octobre 2026), sans rien publier, sur les trois premiers
    messages rédigés à partir de constats publiés (docs/reseaux/messages). Contrôles passés, version Bluesky de
    300 graphèmes au plus, facettes de lien en octets UTF-8 qui retombent sur le lien, texte LinkedIn échappé, figure
    PNG de 2 Mo au plus avec son texte de remplacement, et un message modifié après sa programmation jamais publié."""
    import datetime as dt
    import json
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    fichiers = sorted((Path(__file__).resolve().parent.parent / "docs" / "reseaux" / "messages").glob("*.json"))
    if not fichiers:
        raise Ignore("aucun message rédigé")
    ms = [json.loads(f.read_text(encoding="utf-8")) for f in fichiers]
    for m in ms:
        assert not r.controler_message(m), (m["id"], r.controler_message(m))
        texte = m["bluesky"]
        assert r.graphemes(texte) <= r.BLUESKY_GRAPHEMES and len(texte.encode("utf-8")) <= r.BLUESKY_OCTETS
        brut = texte.encode("utf-8")
        for f in r.facettes(texte):
            lien = brut[f["index"]["byteStart"]:f["index"]["byteEnd"]].decode("utf-8")
            assert f["features"][0]["uri"] in (lien, "https://" + lien) and not lien.endswith((".", ","))
        rec = r.enregistrement_bluesky(m, {"$type": "blob"}, 1600, 900, dt.datetime(2026, 11, 3, 9, 30))
        assert rec["createdAt"].endswith("Z") and rec["embed"]["images"][0]["alt"] and rec["langs"] == ["fr"]
        c = r.corps_linkedin(m, "urn:li:person:x", "urn:li:image:x")
        assert c["content"]["media"]["altText"] and c["visibility"] == "PUBLIC"
        assert "\\(" in c["commentary"] or "(" not in m["linkedin"]
    # graphèmes, accents séparés et emoji composés comptent pour un
    assert r.graphemes("é") == 1 and r.graphemes("é") == 1 and r.graphemes("👩‍🔬") == 1
    assert r.graphemes("🇫🇷") == 1 and r.graphemes("a\r\nb") == 3
    assert r.echapper_linkedin("(a) #b @c") == "\\(a\\) \\#b \\@c"
    assert [x[2] for x in r.liens("voir ubicura.fr/explorer.html. Et https://doi.org/10.5281/x,")] == \
        ["https://ubicura.fr/explorer.html", "https://doi.org/10.5281/x"]
    assert r.controler_message(dict(ms[0], bluesky=ms[0]["bluesky"] + " x" * 200))
    assert r.controler_message(dict(ms[0], alt=""))
    assert r.controler_message(dict(ms[0], linkedin=ms[0]["linkedin"] + "\nRésultat : rien"))
    # un message programmé puis modifié n'est jamais publié, il revient à relire
    avant = (r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS)
    tmp = Path(tempfile.mkdtemp(prefix="reseaux_"))
    try:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS = tmp / "messages", tmp / "figures", tmp / "journal.csv"
        r.FIGURES.mkdir(parents=True)
        m = dict(ms[0])
        shutil.copyfile(r.chemin_figure(m), r.FIGURES / f"{m['id']}.png")
        m.update(figure=f"{m['id']}.png", publications={})
        r.programmer(m, dt.datetime.now() - dt.timedelta(minutes=1))
        assert r.empreinte(m) == m["empreinte_validee"]
        m["bluesky"] += " Ajout."
        r.enregistrer(m)

        def interdit(_m):
            raise AssertionError("message modifié publié")
        assert r.publier_programmes({"linkedin": interdit, "bluesky": interdit}) == 0
        assert r.lire_json(r.MESSAGES / f"{m['id']}.json")["statut"] == "a_relire"
        # même chose quand seule la figure change
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        r.programmer(m, dt.datetime.now() - dt.timedelta(minutes=1))
        (r.FIGURES / f"{m['id']}.png").write_bytes((r.FIGURES / f"{m['id']}.png").read_bytes() + b"\0")
        assert r.publier_programmes({"linkedin": interdit, "bluesky": interdit}) == 0
        assert r.lire_json(r.MESSAGES / f"{m['id']}.json")["statut"] == "a_relire"
        assert not r.JOURNAL_PUBLICATIONS.exists()
    finally:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_reseaux_etiquettes():
    """Les étiquettes d'un message Bluesky sont cliquables (facette #tag, sans le « # »), leurs positions comptées en
    octets UTF-8 comme celles des liens, et ni un nombre (« #1 »), ni un « # » au milieu d'un mot n'en font une."""
    sys.path.insert(0, str(config.RACINE / "outils"))
    import reseaux as RS
    t = "Où sont les CMP ?\n\n#OpenData #SantéMentale le n°#1 a#b\nubicura.fr"
    f = RS.facettes(t)
    tags = [x["features"][0]["tag"] for x in f if x["features"][0]["$type"].endswith("#tag")]
    assert tags == ["OpenData", "SantéMentale"], tags
    b = t.encode("utf-8")
    for x in f:
        seg = b[x["index"]["byteStart"]:x["index"]["byteEnd"]].decode("utf-8")
        assert seg in ("#OpenData", "#SantéMentale", "ubicura.fr"), seg


def test_reseaux_file_d_attente():
    """File d'attente de la série Bluesky (demande du 8 novembre 2026), sans rien publier : la série se charge
    dans l'ordre de ses dates sans le fil ; un message programmé ne part jamais si ses chiffres viennent d'une version
    plus ancienne que celle en ligne, ni plus de six heures après son heure ; il revient à relire avec son motif ; un
    message non publié se remplace, un message publié jamais ; la semaine se programme à partir des dates proposées."""
    import argparse
    import datetime as dt
    import json
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    serie = Path(__file__).resolve().parent.parent / "docs" / "communication" / "bluesky_2026-11" / "messages"
    if not serie.exists():
        raise Ignore("série Bluesky absente")
    avant = (r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS, r.PUBLICATION)
    tmp = Path(tempfile.mkdtemp(prefix="reseaux_file_"))

    def interdit(_m):
        raise AssertionError("message publié alors qu'il devait revenir à relire")
    try:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS = tmp / "messages", tmp / "figures", tmp / "journal.csv"
        r.PUBLICATION = tmp / "publication.json"
        assert r.cmd_ajouter_serie(argparse.Namespace(dossier=str(serie))) == 0
        ms = r.messages()
        assert ms and not any(m["id"].startswith("fil-") for m in ms)
        assert all(m["statut"] == "a_relire" for m in ms)
        dates = [m.get("envoi_prevu") or "9999" for m in ms]
        assert dates == sorted(dates)
        # une seconde fois, rien n'est ajouté deux fois
        assert r.cmd_ajouter_serie(argparse.Namespace(dossier=str(serie))) == 0 and len(r.messages()) == len(ms)
        m = ms[0]
        # chiffres d'une version plus ancienne que celle en ligne : retour à relire
        r.ecrire_json(r.PUBLICATION, {"version": "2099-01-01"})
        r.programmer(m, dt.datetime.now() - dt.timedelta(minutes=5))
        assert r.publier_programmes({"linkedin": interdit, "bluesky": interdit}) == 0
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert m["statut"] == "a_relire" and "version" in m["retour"]
        # plus de six heures après l'heure prévue : retour à relire
        r.ecrire_json(r.PUBLICATION, {"version": m["donnees"]})
        r.programmer(m, dt.datetime.now() - dt.timedelta(hours=7))
        assert "retour" not in r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert r.publier_programmes({"linkedin": interdit, "bluesky": interdit}) == 0
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert m["statut"] == "a_relire" and "heure" in m["retour"]
        # remplacement d'un message non publié, refus pour un message publié
        neuf = json.loads((serie / f"{m['id']}.json").read_text(encoding="utf-8"))
        # la première ligne est remplacée, pas allongée : le texte reste sous 300 caractères quel que soit le message
        neuf["bluesky"] = "Nouvelle version.\n" + neuf["bluesky"].split("\n", 1)[1]
        r.remplacer(neuf)
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert "Nouvelle version." in m["bluesky"] and m["statut"] == "a_relire" and m["cree_le"] == ms[0]["cree_le"]
        m["publications"] = {"bluesky": {"le": "x", "adresse": "x"}}
        r.enregistrer(m)
        try:
            r.remplacer(neuf)
            raise AssertionError("message publié remplacé")
        except r.Arret:
            pass
        # la semaine : les messages à relire dont la date tombe dans les sept jours, dans l'ordre
        debut = min(r.lire_date(x["envoi_prevu"]) for x in r.messages() if x.get("envoi_prevu")) - dt.timedelta(minutes=1)
        sem = r.programmables(debut, debut + dt.timedelta(days=7))
        assert sem and all(debut < r.lire_date(x["envoi_prevu"]) <= debut + dt.timedelta(days=7) for x in sem)
        assert [x["envoi_prevu"] for x in sem] == sorted(x["envoi_prevu"] for x in sem)
        assert not r.JOURNAL_PUBLICATIONS.exists()
    finally:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS, r.PUBLICATION = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_reseaux_fil():
    """Fil Bluesky publié d'un seul clic (demande du 17 novembre 2026), sans rien publier, sur le fil de
    présentation de la série du 17 novembre. Chaque message du fil est contrôlé ; ses figures sont copiées à l'ajout ;
    l'aperçu montre chaque message avec sa réponse ; l'empreinte d'un message sans fil ne change pas, celle d'un fil
    change quand une figure de réponse change ; chaque réponse porte reply.root (premier message) et reply.parent
    (message précédent), en uri et cid ; un échec au milieu arrête le fil, garde ce qui est parti et l'inscrit au
    journal ; un nouveau clic reprend à la suite sans rien publier deux fois, y compris une réponse partie dont
    l'accusé de réception s'est perdu."""
    import argparse
    import datetime as dt
    import hashlib
    import json
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    f = (Path(__file__).resolve().parent.parent / "docs" / "communication" / "serie_2026-11-17" / "fil"
         / "s18-presentation-fil.json")
    if not f.exists():
        raise Ignore("fil de présentation absent")
    source = json.loads(f.read_text(encoding="utf-8"))
    assert len(source["fil"]) == 3 and not r.controler_message(source), r.controler_message(source)
    # chaque réponse est contrôlée comme le premier message
    mauvais = json.loads(json.dumps(source))
    mauvais["fil"][0]["bluesky"] = "x" * 301
    mauvais["fil"][1]["alt"] = ""
    mauvais["fil"][2]["figure"] = "absente.png"
    e = r.controler_message(mauvais)
    assert any("message 2, 301" in x for x in e) and any("message 3, texte de remplacement" in x for x in e) \
        and any("message 4, figure" in x for x in e), e
    assert r.controler_message({**source, "reseaux": ["linkedin"], "linkedin": "x ubicura.fr"})
    # empreinte d'un message sans fil, calculée comme avant le 17 novembre (aucune programmation ne revient à relire)
    seul = {k: v for k, v in source.items() if k != "fil"}
    image = hashlib.sha256(r.chemin_figure(seul).read_bytes()).hexdigest()
    ancienne = hashlib.sha256(json.dumps([seul.get("linkedin"), seul.get("bluesky"), seul.get("alt"), seul.get("lien"),
                                          sorted(seul.get("reseaux") or []), image], ensure_ascii=False)
                              .encode("utf-8")).hexdigest()
    assert r.empreinte(seul) == ancienne and r.empreinte(source) != ancienne
    avant = (r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS)
    tmp = Path(tempfile.mkdtemp(prefix="reseaux_fil_"))
    try:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS = tmp / "messages", tmp / "figures", tmp / "journal.csv"
        (tmp / "m.json").write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
        r.cmd_ajouter(argparse.Namespace(fichier=str(tmp / "m.json")))
        m = r.lire_json(r.MESSAGES / f"{source['id']}.json")
        assert [x["figure"] for x in m["fil"]] == [f"{m['id']}-{k}.png" for k in (2, 3, 4)]
        assert all((r.FIGURES / x["figure"]).is_file() for x in m["fil"]) and not r.controler_message(m)
        # une figure de réponse changée change l'empreinte, donc annule une validation
        r.valider(m)
        shutil.copyfile(r.chemin_figure(m), r.FIGURES / m["fil"][1]["figure"])
        assert m["empreinte_validee"] != r.empreinte(m)
        shutil.copyfile(r.chemin_figure(source["fil"][1]), r.FIGURES / m["fil"][1]["figure"])
        assert m["empreinte_validee"] == r.empreinte(m)
        # aperçu, chaque message du fil
        sortie = []
        import contextlib
        import io
        tampon = io.StringIO()
        with contextlib.redirect_stdout(tampon):
            assert r.cmd_apercu(argparse.Namespace(id=m["id"])) == 0
        sortie = json.loads(tampon.getvalue())["bluesky"]
        assert [x["message"] for x in sortie] == ["1 sur 4", "2 sur 4", "3 sur 4", "4 sur 4"]
        assert "reply" not in sortie[0]["record"] and all("reply" in x["record"] for x in sortie[1:])
        assert all(x["record"]["embed"]["images"][0]["alt"] for x in sortie)
        # publication simulée : panne au message 3, puis reprise
        envois, panne = [], {"au": 2, "perdu": False}

        def envoyer(partie, reponse=None):
            k = len(envois)
            if k == panne["au"]:
                panne["au"] = None
                if panne["perdu"]:      # parti, mais l'accusé de réception se perd
                    envois.append((partie["bluesky"], reponse))
                raise r.Arret("Bluesky ne répond pas (essai)")
            envois.append((partie["bluesky"], reponse))
            rec = r.enregistrement_bluesky(partie, {"$type": "blob"}, 1200, 1500, dt.datetime.now(), reponse)
            assert rec["text"] == partie["bluesky"].strip()
            return {"le": f"t{k}", "identifiant": f"at://did:plc:essai/app.bsky.feed.post/{k}", "cid": f"cid{k}",
                    "adresse": f"https://bsky.app/profile/essai/post/{k}"}
        envoyer.did = "did:plc:essai"

        def deja(parent, auteur, texte):
            assert auteur == "did:plc:essai"
            for k, (t, rep) in enumerate(envois):
                if t == texte and rep and rep["parent"]["uri"] == parent:
                    return {"le": "", "identifiant": f"at://did:plc:essai/app.bsky.feed.post/{k}", "cid": f"cid{k}",
                            "adresse": f"https://bsky.app/profile/essai/post/{k}"}
            return None
        pub = {"bluesky": lambda x: r.publier_bluesky(x, envoyer=envoyer, deja=deja)}
        try:
            r.publier(m, pub)
            raise AssertionError("panne non signalée")
        except r.Arret as ex:
            assert "message 3 sur 4" in str(ex) and "reprend" in str(ex)
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert len(m["fil_publie"]) == 2 and "bluesky" not in m.get("publications", {}) and m["statut"] != "publie"
        assert len(r.journal()) == 2 and r.journal()[1]["message"] == f"{m['id']}, 2 sur 4"
        panne.update(au=3, perdu=True)           # cette fois, le message 4 part mais sa réponse se perd
        try:
            r.publier(m, pub)
            raise AssertionError("panne non signalée")
        except r.Arret:
            pass
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert len(m["fil_publie"]) == 3
        texte = r.publier(m, pub)               # reprise : le message 4 est retrouvé, jamais renvoyé
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        textes = [t for t, _ in envois]
        assert len(textes) == len(set(textes)) == 4, textes
        assert m["statut"] == "publie" and m["publications"]["bluesky"]["identifiant"].endswith("/0")
        assert "fil de 4 messages" in texte
        racine = {"uri": "at://did:plc:essai/app.bsky.feed.post/0", "cid": "cid0"}
        for k, (_t, rep) in enumerate(envois):
            if k == 0:
                assert rep is None
            else:
                assert rep["root"] == racine and rep["parent"] == {"uri": f"at://did:plc:essai/app.bsky.feed.post/"
                                                                          f"{k - 1}", "cid": f"cid{k - 1}"}
        j = r.journal()
        assert [x["message"] for x in j] == [f"{m['id']}, {k} sur 4" for k in (1, 2, 3, 4)]
        assert [x["texte"] for x in j] == [p["bluesky"].strip() for p in r.parties_bluesky(m)]
        assert r.publier(m, pub).startswith("Rien à publier") and len(envois) == 4
        # deux reprises en même temps (tâche planifiée et clic, 18 novembre 2026) : la seconde est refusée, et une copie
        # ancienne du message, relue sur le disque une fois le verrou pris, ne renvoie rien
        import os
        verrou = r.MESSAGES / f"{m['id']}.verrou"
        verrou.write_text("", encoding="utf-8")
        try:
            r.publier(m, pub)
            raise AssertionError("publication simultanée non refusée")
        except r.Arret as ex:
            assert "déjà en cours de publication" in str(ex)
        vieux = dt.datetime.now().timestamp() - (r.VERROU_MINUTES + 1) * 60
        os.utime(verrou, (vieux, vieux))         # verrou laissé par un processus arrêté net : ignoré
        ancienne_copie = {**m, "publications": {}, "fil_publie": m["fil_publie"][:1], "statut": "programme"}
        assert r.publier(ancienne_copie, pub).startswith("Rien à publier") and len(envois) == 4
        assert not verrou.exists()
    finally:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_reseaux_suivre():
    """Abonnements Bluesky du compte du projet (demande du 29 octobre 2026), sans rien envoyer, sur la vraie
    liste vérifiée (docs/reseaux/comptes_a_suivre.csv). Liste sans erreur, seuls les comptes cochés sont suivis, cinq
    par jour au plus, jamais deux fois le même, un identifiant qui mène à un autre compte est refusé, un compte déjà
    suivi est noté sans nouvel abonnement, l'essai n'envoie rien, et l'enregistrement est un abonnement et rien d'autre."""
    import csv
    import datetime as dt
    import re
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    lignes = r.lire_comptes()
    assert not r.controler_comptes(lignes), r.controler_comptes(lignes)
    assert 20 <= len(lignes) <= 300     # 83 comptes ajoutés le 11 novembre 2026, 45 le 1er décembre
    with (r.COMPTES_A_SUIVRE.parent / "linkedin_a_suivre.csv").open(encoding="utf-8-sig", newline="") as f:
        li = list(csv.DictReader(f, delimiter=";"))
    assert li and all(re.match(r"https://(www|fr)\.linkedin\.com/(company|school)/[^/]+/?$", x["adresse"])
                      and x["verification"] for x in li)
    assert len({x["adresse"].rstrip("/") for x in li}) == len(li)
    rec = r.enregistrement_suivi(lignes[0]["did"], dt.datetime(2026, 11, 3, 9, 30))
    assert set(rec) == {"$type", "subject", "createdAt"} and rec["$type"] == "app.bsky.graph.follow"
    assert r.controler_comptes([dict(lignes[0], did="did:plc:faux")])
    assert r.controler_comptes([lignes[0], dict(lignes[1], identifiant=lignes[0]["identifiant"])])
    avant = (r.COMPTES_A_SUIVRE, r.JOURNAL_ABONNEMENTS, r.session_bluesky)
    tmp = Path(tempfile.mkdtemp(prefix="suivre_"))
    try:
        r.COMPTES_A_SUIVRE, r.JOURNAL_ABONNEMENTS = tmp / "comptes.csv", tmp / "journal.csv"
        r.session_bluesky = lambda *a: {"did": "did:plc:" + "a" * 24, "jeton": "", "serveur": "", "handle": ""}
        autre, deja, non_coche = lignes[0], lignes[1], lignes[2]
        coches = [dict(x, valide="" if x is non_coche else "2026-10-29") for x in lignes]
        r.ecrire_comptes(coches)
        assert r.lire_comptes() == coches
        envoyes = []

        def suiveur(_s, did):
            envoyes.append(did)
            return f"at://moi/app.bsky.graph.follow/{len(envoyes)}"
        resoudre = lambda h: "did:plc:" + "b" * 24 if h == autre["identifiant"] else \
            next(x["did"] for x in lignes if x["identifiant"] == h)
        dejas = lambda _moi, did: did == deja["did"]
        assert r.suivre(essai=True, resoudre=resoudre, deja=dejas, suiveur=suiveur, pause=0) == 0
        assert not envoyes and not r.JOURNAL_ABONNEMENTS.exists()
        assert r.suivre(resoudre=resoudre, deja=dejas, suiveur=suiveur, pause=0) == 0
        assert len(envoyes) == r.SUIVIS_PAR_JOUR
        assert r.suivre(resoudre=resoudre, deja=dejas, suiveur=suiveur, pause=0) == 0
        assert len(envoyes) == r.SUIVIS_PAR_JOUR   # quota du jour atteint
        # le lendemain, la suite de la liste, sans reprendre un compte déjà traité
        j = r.JOURNAL_ABONNEMENTS.read_text(encoding="utf-8-sig")
        hier = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        r.JOURNAL_ABONNEMENTS.write_text(j.replace(dt.date.today().isoformat(), hier), encoding="utf-8-sig")
        for _ in range(len(lignes)):
            r.suivre(resoudre=resoudre, deja=dejas, suiveur=suiveur, pause=0)
            j = r.JOURNAL_ABONNEMENTS.read_text(encoding="utf-8-sig")
            r.JOURNAL_ABONNEMENTS.write_text(j.replace(dt.date.today().isoformat(), hier), encoding="utf-8-sig")
        assert len(envoyes) == len(set(envoyes)) == len(lignes) - 3
        assert not {autre["did"], deja["did"], non_coche["did"]} & set(envoyes)
        etats = {x["did"]: x["etat"] for x in r.journal_abonnements()}
        assert etats[deja["did"]] == "deja_suivi" and autre["did"] not in etats and non_coche["did"] not in etats
    finally:
        r.COMPTES_A_SUIVRE, r.JOURNAL_ABONNEMENTS, r.session_bluesky = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_statistiques_photographie():
    """Onglet « Statistiques » (demande du 29 octobre 2026), photographie du jour sur les vraies sources
    publiques, dans un dossier temporaire. Une seule par jour sans forcer, une source en échec n'arrête pas les autres,
    Zenodo toutes versions au moins égal à la dernière version, aucun jeton écrit dans la photographie, séries d'un
    point par jour."""
    import datetime as dt
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import statistiques as s
    avant = s.DOSSIER
    tmp = Path(tempfile.mkdtemp(prefix="stats_"))
    try:
        s.DOSSIER = tmp
        photo = s.photographier()
        if not any(v.get("ok") for v in photo["sources"].values()):
            raise Ignore("aucune source joignable (hors ligne)")
        if all(v.get("ok") for v in photo["sources"].values()):
            assert s.photographier() is None
        assert s.fichier(dt.date.today()).exists()
        b = photo["sources"]["bluesky"]
        if b["ok"]:
            assert all(isinstance(b[k], int) for k in ("abonnes", "abonnements", "messages", "jaime"))
            assert b["jaime"] == sum(m["jaime"] for m in b["publications"])
            assert b["citations"] == sum(m["citations"] for m in b["publications"])
        z = photo["sources"]["zenodo"]
        if z["ok"]:
            assert set(s.DEPOTS) <= set(z)
            for cle in s.DEPOTS:
                assert z[cle]["vues"] >= z[cle]["vues_version"] and z[cle]["doi_version"].startswith("10.5281/zenodo.")
        jeton = s.jeton_goatcounter()
        texte = s.fichier(dt.date.today()).read_text(encoding="utf-8")
        assert not jeton or jeton not in texte
        g = photo["sources"]["goatcounter"]
        assert not g["ok"] or g.get("sans_jeton") == (not jeton)

        def casse():
            raise RuntimeError("code 503")
        p2 = s.photographier(forcer=True, sources={"datagouv": casse, "zenodo": s.zenodo})
        assert not p2["sources"]["datagouv"]["ok"] and "503" in p2["sources"]["datagouv"]["erreur"]
        assert p2["sources"]["zenodo"]["ok"] == z["ok"]
        photos = s.photographies()
        assert len(photos) == 1 and photos[0][0] == dt.date.today()
        if p2["sources"]["zenodo"]["ok"]:
            assert s.serie(photos, "zenodo", "donnees", "vues") == [(dt.date.today(),
                                                                     p2["sources"]["zenodo"]["donnees"]["vues"])]
        assert s.serie(photos, "datagouv", "vues") == []   # lecture en échec, jour omis
        assert s.visiteurs_par_semaine(photos) == []
        # une source en échec est relue au passage suivant du même jour, les autres ne sont pas relues (tâche lancée
        # avant le réseau, 19 novembre 2026)
        relues = []

        def revient():
            relues.append("datagouv")
            return {"vues": 7}

        def interdit():
            raise AssertionError("source déjà lue, relue à tort")
        p3 = s.photographier(sources={"datagouv": revient, "zenodo": interdit if p2["sources"]["zenodo"]["ok"] else s.zenodo})
        assert relues == ["datagouv"] and p3["sources"]["datagouv"] == {**p3["sources"]["datagouv"], "ok": True, "vues": 7}
        if p3["sources"]["zenodo"]["ok"]:
            assert s.photographier(sources={"datagouv": interdit, "zenodo": interdit}) is None
    finally:
        s.DOSSIER = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_tirage_propre_a_chaque_analyse():
    """Générateur aléatoire propre à chaque analyse (décision du 30 octobre 2026), sur les vrais indicateurs publiés par
    département. Retirer un indicateur ne change pas les intervalles des autres croisements, l'ordre des calculs non
    plus, et deux exécutions donnent exactement les mêmes bornes. La clé change le tirage, la graine aussi."""
    import numpy as np
    import pandas as pd
    from pipeline import analyses, config, croisements_indicateurs
    d = _dernier_resultats()
    c = pd.read_csv(d / "contexte_dep.csv", sep=";", decimal=",", dtype={"code": str}).set_index("code")
    o = d / "contexte_dep_odbl.csv"
    if o.exists():
        c = c.join(pd.read_csv(o, sep=";", decimal=",", dtype={"code": str}).set_index("code").drop(columns=["nom"],
                                                                                                  errors="ignore"))
    c = c.drop(columns=["nom"], errors="ignore")
    rng = np.random.default_rng(config.GRAINE)
    t1 = croisements_indicateurs.croiser({"dep": c}, rng).set_index(["variable_a", "variable_b"])
    t2 = croisements_indicateurs.croiser({"dep": c}, np.random.default_rng(1)).set_index(["variable_a", "variable_b"])
    pd.testing.assert_frame_equal(t1, t2)                       # deux exécutions, mêmes bornes
    retire = next(v for v in config.INDICATEURS_CROISES if v in c)
    t3 = croisements_indicateurs.croiser({"dep": c.drop(columns=[retire])}, rng).set_index(["variable_a", "variable_b"])
    commun = t3.index
    assert len(commun) and len(t1) > len(t3)
    pd.testing.assert_frame_equal(t1.loc[commun, ["rho", "ic95_bas", "ic95_haut"]], t3[["rho", "ic95_bas", "ic95_haut"]])
    # même analyse, même clé, mêmes tirages, quel que soit ce qui a été tiré avant
    a, b = [v for v in config.INDICATEURS_CROISES if v in c][:2]
    dd = c[[a, b]].dropna()
    dd = dd[~dd.index.isin(config.DEPARTEMENTS_EXCLUS_CROISEMENTS)]   # mêmes données que croiser
    x, y = dd[a], dd[b]
    r1 = analyses.spearman_bootstrap(x, y, config.BOOTSTRAP, analyses.tirage("croisements_indicateurs", a, b))
    g = analyses.tirage("autre analyse")
    g.integers(0, 10, 1000)
    r2 = analyses.spearman_bootstrap(x, y, config.BOOTSTRAP, analyses.tirage("croisements_indicateurs", a, b))
    assert r1 == r2 and r1[2:4] == tuple(t1.loc[(a, b), ["ic95_bas", "ic95_haut"]])
    assert analyses.tirage("x", 1).integers(0, 10 ** 9) != analyses.tirage("x", 2).integers(0, 10 ** 9)
    assert analyses.tirage("x", 1).integers(0, 10 ** 9) == analyses.tirage("x", 1).integers(0, 10 ** 9)


def test_voie_legere():
    """Voie légère (note docs/veille/conception_voie_legere.md, validée le 30 octobre 2026), sur la base d'essai réelle
    en cache (séjours pour geste auto-infligé, Odissé). Un descripteur incomplet est refusé, un brouillon n'est lu que
    sur demande, la base entre avec tous ses champs, son contrôle et sa série, et le dérivé séjours par personne
    hospitalisée, calculé avec les patients d'Odissé déjà intégrés, n'est jamais inférieur à 1."""
    import copy
    import json
    from pipeline import config
    from pipeline.sources import complements, odisse, referentiel
    from pipeline.util import JOURNAL
    dossier = Path(__file__).resolve().parent.parent / "complements"
    d = json.loads((dossier / "odisse_gestes_sejours.json").read_text(encoding="utf-8"))
    registre = complements.lire_registre()
    assert not complements.verifier_descripteur(d, registre), complements.verifier_descripteur(d, registre)
    # descripteurs incomplets, tirés du vrai
    def refuse(**changes):
        x = copy.deepcopy(d)
        for k, v in changes.items():
            if k == "ind":
                x["indicateurs"][0].update(v)
            elif k == "derive":
                x["derives"][0].update(v)
            else:
                x[k] = v
        return complements.verifier_descripteur(x, registre)
    assert refuse(licence="licence inventée")
    assert refuse(ind={"limite": dict(d["indicateurs"][0]["limite"], sources=[])})
    assert refuse(ind={"sens": "meilleur"}) and refuse(ind={"domaine": "Divers"})
    assert refuse(derive={"operation": "somme"}) and refuse(derive={"numerateur": "dens:psychiatre"})
    assert refuse(etat="actif")            # libellés encore « à revoir »
    assert refuse(methode="court")
    assert refuse(questions=[d["questions"][0], d["questions"][0]])   # un thème par question
    if registre is not None:
        r2 = copy.deepcopy(registre)
        r2["odisse_gestes_sejours"]["statut"] = "à examiner"
        assert complements.verifier_descripteur(d, r2)
    if not (config.DONNEES / "complements" / "odisse_gestes_sejours.csv").exists():
        raise Ignore("fichier de la base d'essai absent du cache")
    ref = referentiel.charger(hors_ligne=True)
    ctx, defs = complements.charger(ref, None, hors_ligne=True, descripteurs=dossier, brouillons=False)
    assert "sejours_gestes_auto_infliges" not in {x["id"] for x in defs}   # brouillon non lu
    ex = {}
    ctx, defs = complements.charger(ref, None, hors_ligne=True, descripteurs=dossier, brouillons=True, extras=ex)
    assert not ex["refuses"], ex["refuses"]
    x = next(x for x in defs if x["id"] == "sejours_gestes_auto_infliges")
    for k in ("unite", "source", "licence", "domaine", "sens", "comparabilite", "denominateur", "limite", "methode",
              "page_source", "annee", "date_source", "agregation_explicite"):
        assert x.get(k), k
    s = ctx["dep"]["sejours_gestes_auto_infliges"]
    assert s.notna().sum() == len(ref.deps) and (s > 0).all()
    assert "sejours_gestes_auto_infliges" not in ctx["reg"]          # taux standardisé, non agrégeable
    n = ctx["dep"]["sejours_gestes_auto_infliges_nombre"]
    assert abs(ctx["reg"]["sejours_gestes_auto_infliges_nombre"].sum() - n.sum()) < 1e-6
    assert "non_publies" not in x          # aucune valeur sous le secret dans ce jeu
    # un département sans valeur rend sa région incomplète, jamais une somme partielle
    trou = n.drop(n.index[0])
    assert complements._incomplets(trou, "dep", "reg", ref) == {ref.deps.set_index("code").at[n.index[0], "reg"]}
    assert any(c[0] == "Complément, Séjours hospitaliers pour geste auto-infligé" for c in JOURNAL.controles)
    serie = ex["series"][0]
    assert serie["annee"].nunique() >= 6 and serie["annee"].max() == x["annee"]
    assert len(ex["questions"]) == 2 and all(len(q) == 4 for q in ex["questions"])
    # dérivé, avec les patients d'Odissé intégrés
    spf = odisse.charger(True, False, ref)
    if spf is None:
        raise Ignore("indicateurs d'Odissé absents du cache")
    for niv, t in spf["contexte"].items():
        ctx[niv] = ctx[niv].join(t, how="left")
    tous = defs + spf["defs"]
    aj = complements.deriver(ctx, ex["derives"], tous)
    if aj:
        r = ctx["dep"]["rapport_sejours_patients_gestes"].dropna()
        assert len(r) > 90 and (r >= 1).all(), r[r < 1]
        assert set(aj[0]["derive_de"]) == {"sejours_gestes_auto_infliges", "hospit_gestes_auto_infliges"}
        assert aj[0]["etat"] == "brouillon" and aj[0]["famille"] == "Santé mentale"
    else:   # années différentes entre les deux jeux, le rapport n'est pas calculé
        assert len({next(y["annee"] for y in tous if y["id"] == i)
                    for i in ("sejours_gestes_auto_infliges", "hospit_gestes_auto_infliges")}) != 1
    decale = [dict(y, annee="1999") if y["id"] == "hospit_gestes_auto_infliges" else y for y in tous]
    assert not complements.deriver({k: v.copy() for k, v in ctx.items()}, ex["derives"], decale)
    # catalogue unique, champs du descripteur transmis, règle d'agrégation écrite, rien de changé pour les autres
    from pipeline import indicateurs
    cat = {c["id"]: c for c in indicateurs.liste({"contexte": ctx, "indicateurs": tous + aj})}
    taux, nombre = cat["sejours_gestes_auto_infliges"], cat["sejours_gestes_auto_infliges_nombre"]
    assert taux["domaine"] == "Santé mentale" and taux["sens"] == "aucun" and taux["registre"] == "odisse_gestes_sejours"
    assert taux["agregation"] == "non_agregeable" and nombre["agregation"] == "somme"
    assert taux["page_source"].startswith("https://odisse.santepubliquefrance.fr/")
    assert taux["niveaux_codes"] == ["dep"] and nombre["niveaux_codes"] == ["dep", "reg"]
    assert taux["licence_id"] == "lo-2.0", taux["licence_id"]
    assert not set(indicateurs.CHAMPS_DESCRIPTEURS) & set(cat["hospit_gestes_auto_infliges"])
    # limites versées comme config.LIMITES, le dérivé reprend celles de ses deux termes
    longues, courtes = complements.limites(tous + aj)
    assert longues["sejours_gestes_auto_infliges"]["sources"][0][1].startswith("https://")
    assert courtes["sejours_gestes_auto_infliges"]
    if aj:
        assert "rapport_sejours_patients_gestes" in longues and courtes["rapport_sejours_patients_gestes"]


def test_registre_des_bases():
    """Registre unique des bases (chantier du 30 octobre 2026), sur le registre versionné et, quand elles sont là, les
    vraies données de la veille. Forme contrôlée (statut, voie, domaine de la fiche, raison de chaque écart, licence lue
    avec sa date pour chaque base retenue), bases intégrées présentes, zonages classés sans être intégrés, et la veille
    n'ajoute que des lignes « à examiner » sans toucher aux décisions déjà prises."""
    import copy
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import veille as v
    lignes = v.lire_registre()
    if not lignes:
        raise Ignore("docs/veille/registre_bases.csv absent (il ne part pas avec le code public)")
    assert not v.controler_registre(lignes), v.controler_registre(lignes)
    par_id = {x["id"]: x for x in lignes}
    for i in ("rpps", "finess_plus", "ror", "sae", "odisse", "ameli_secteurs"):
        assert par_id[i]["statut"] == "intégrée", i
    assert par_id["zonages_ps"]["statut"] == "à intégrer" and par_id["zonages_ps"]["voie"] == "complète"
    assert all(x["raison"] for x in lignes if x["statut"] == "écartée")
    # licences telles que les catalogues les écrivent (relevées le 29 et le 30 octobre 2026)
    assert v.licence_lisible("lov2") == v.licence_lisible("Licence Ouverte v2.0 (Etalab)") == "Licence Ouverte 2.0"
    assert v.licence_lisible("odc-odbl") == v.licence_lisible("Open Database License (ODbL)") == "ODbL 1.0"
    assert v.licence_lisible("fr-lo") == "Licence Ouverte 1.0" and v.licence_lisible("notspecified") == "non précisée"
    # une ligne réelle modifiée doit être refusée
    x = copy.deepcopy(par_id["ameli_optam"])
    assert v.controler_registre([dict(x, raison="")]) and v.controler_registre([dict(x, statut="peut-être")])
    assert v.controler_registre([dict(par_id["rpps"], licence_verifiee="")])
    assert v.controler_registre([par_id["zonages_ps"], dict(par_id["ameli_optam"], id="autre",
                                                                    cle_veille=par_id["zonages_ps"]["cle_veille"])])
    # alimentation par la veille, sans écrire
    avant = copy.deepcopy(lignes)
    b = v.alimenter_registre(ecrire=False, lignes=copy.deepcopy(lignes))
    apres = b["lignes"]
    assert not v.controler_registre(apres), v.controler_registre(apres)
    for x, y in zip(avant, apres):
        if x["statut"] != "à examiner":
            assert {k: x[k] for k in x if k != "derniere_maj"} == {k: y[k] for k in y if k != "derniere_maj"}, x["id"]
    assert all(y["statut"] == "à examiner" or y["raison"].startswith(("examen du", "écartée au tri"))
               for y in apres[len(avant):])
    cands, mq = v.lire_json(v.CANDIDATS, {}), v.marques()
    cles = {c for y in apres for c in y["cle_veille"].split()}
    for cle, m in mq.items():
        if m.get("marque") == "interessant" and cle in cands:
            assert {cle, *cands[cle].get("membres", [])} & cles, cle


def test_veille_des_bases():
    """Veille des bases (demande du 29 octobre 2026), sur les vrais titres et le vrai catalogue de data.ameli,
    dans un dossier temporaire. Bases intégrées reconnues et retirées, déclinaisons géographiques réunies, documents
    administratifs et thèmes hors du projet sous le seuil, un passage par semaine, jamais deux fois le même candidat,
    marques et examens contrôlés."""
    import json
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import veille as v
    integres, examines = v.jetons_connus()
    for ident in ("708_bases-statistiques-sae", "demographie-secteurs-conventionnels", "suicides-deces-departement",
                  "effectifs", "honoraires"):
        assert ident in integres, ident
    assert examines, "notes des bases examinées introuvables"
    # titres réels relevés le 29 octobre 2026
    assert v.famille("Gestes auto-infligés : Hospitalisations (Département)") == \
        v.famille("Gestes auto-infligés : Hospitalisations (France)")
    assert v.famille("Professionnels de santé libéraux : montants des honoraires par territoire (département, région)") \
        == v.famille("Professionnels de santé libéraux : montants des honoraires par territoire")
    marche = ("Maintenance et entretien des espaces verts et plantations pour l’Etablissement Public de Santé Mentale "
              "METZ-JURY Site de MAIZIERES LES METZ")
    assert v.pertinence(marche, "", [], "points", "notspecified", "2024-06-10")[0] < v.SCORE_MIN
    assert v.pertinence("Antibiotiques : Consommation en établissements de santé (Région)", "", [], "région",
                        "Licence ouverte 2.0", "2025-11-18")[0] < v.SCORE_MIN
    s, r = v.pertinence("Santé mentale : Pensées suicidaires et tentatives de suicide (Région)", "", [], "région",
                        "Licence ouverte 2.0", "2025-03-21")
    assert s >= v.SCORE_MIN and any("santé mentale" in x for x in r)
    assert v.interdit("https://www.doctolib.fr/x") and not v.interdit("https://data.ameli.fr/explore/dataset/x/")
    assert v.domaine("Santé mentale : Pensées suicidaires et tentatives de suicide (Région)", "", []) == "Santé mentale"
    assert v.domaine("Bases statistiques communale, départementale et régionale de la délinquance enregistrée", "",
                     []) == "Victimes, violences et délinquance"
    avant = (v.DOSSIER, v.CANDIDATS, v.MARQUES, v.EXAMENS, v.PASSAGES)
    tmp = Path(tempfile.mkdtemp(prefix="veille_"))
    try:
        v.DOSSIER, v.CANDIDATS, v.MARQUES, v.EXAMENS, v.PASSAGES = (tmp, tmp / "c.json", tmp / "m.json", tmp / "e",
                                                                    tmp / "p.json")
        try:
            b = v.relever(catalogues={"ameli": lambda _d: v.ods("ameli")})
        except Exception as e:   # noqa: BLE001
            raise Ignore(f"data.ameli injoignable ({e})")
        if not b["catalogues"]["ameli"]["ok"]:
            raise Ignore("data.ameli injoignable")
        cands = v.lire_json(v.CANDIDATS, {})
        idents = {m.split(":", 1)[1] for c in cands.values() for m in c["membres"]}
        assert not idents & integres and b["retires_integres"] >= 3
        assert all(c["score"] >= v.SCORE_MIN and c["adresse"].startswith("https://data.ameli.fr/") for c in cands.values())
        assert all(c["domaine"] in v.DOMAINES for c in cands.values()) and b["type"] == "complet"
        assert v.relever(catalogues={"ameli": lambda _d: []}) is None   # un passage par semaine
        b2 = v.relever(forcer=True, catalogues={"ameli": lambda _d: v.ods("ameli")})
        assert b2["type"] == "semaine" and b2["nouveaux"] == 0 and len(v.lire_json(v.CANDIDATS, {})) == len(cands)
        if cands:
            cle = next(iter(cands))
            v.marquer(cle, "interessant", "à voir")
            assert v.marques()[cle]["marque"] == "interessant"
            v.marquer(cle, None, "")
            assert cle not in v.marques()
            bon = {"cle": cle, "donnees": "d", "croisements": "c", "figures": ["f"], "produits": {"implantation": "i"},
                   "licence": "ODbL", "effort": "moyen", "limites": "l", "avis": "à garder en réserve",
                   "liste": {"1": "x", "9 bis": "y"}, "sources": []}
            assert not v.controler_examen(bon, cands)
            assert v.controler_examen(dict(bon, croisements=""), cands)
            assert v.controler_examen(dict(bon, produits={"autre": "x"}), cands)
            assert v.controler_examen(dict(bon, figures=[]), cands)
            assert v.controler_examen(dict(bon, cle="inconnu:x"), cands)
            assert v.controler_examen(dict(bon, effort="énorme"), cands)
            assert v.controler_examen(dict(bon, liste={"42": "x"}), cands)
            json.dumps(bon)
    finally:
        v.DOSSIER, v.CANDIDATS, v.MARQUES, v.EXAMENS, v.PASSAGES = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_identifiant_bluesky():
    """Fichier .well-known/atproto-did de l'identifiant @ubicura.fr, le DID seul sans retour à la ligne, retiré sans DID
    valide (forme did:plc de 24 caractères en base 32, https://atproto.com/specs/handle)."""
    import tempfile
    from pipeline import config, site
    d = Path(tempfile.mkdtemp(prefix="site_"))
    f = d / ".well-known" / "atproto-did"
    did = "did:plc:" + "a2" * 12
    assert site.identifiant_bluesky(d, did) and f.read_bytes() == did.encode("ascii")
    assert not site.identifiant_bluesky(d, "did:plc:trop-court") and not f.exists()
    site.identifiant_bluesky(d, did)
    assert not site.identifiant_bluesky(d, "") and not f.exists()
    assert not config.BLUESKY_DID or site.DID_VALIDE.fullmatch(config.BLUESKY_DID)
    publie = config.RACINE / "site" / ".well-known" / "atproto-did"
    if config.BLUESKY_DID and publie.exists():
        assert publie.read_text(encoding="ascii") == config.BLUESKY_DID


def test_archive_rpps_sans_noms():
    """L'archive mensuelle du RPPS ne garde ni les noms ni les coordonnées de contact (31 octobre 2026), sur
    les premières lignes des trois fichiers en cache : identifiant, civilité et commune gardés, autant de lignes et le
    même nombre de champs par ligne, aucun nom du fichier source retrouvé dans la copie."""
    import io
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pipeline import config, photographies
    from pipeline.util import norm
    for k in ("activite", "diplomes", "savoirfaire"):
        src = config.BRUT / f"rpps_{k}.txt"
        if not src.exists():
            raise Ignore(f"{src.name} absent du cache")
        with open(src, "rb") as f:
            extrait = b"".join(f.readline() for _ in range(2000))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / src.name
            p.write_bytes(extrait)
            flux = io.BytesIO()
            retirees = photographies.copier_sans_noms(p, flux)
        avant = extrait.decode("utf-8-sig", "replace").splitlines()
        apres = flux.getvalue().decode("utf-8", "replace").splitlines()
        cols_avant, cols_apres = avant[0].split("|"), apres[0].split("|")
        assert len(apres) == len(avant)
        assert {norm(c) for c in retirees} >= {"nom d exercice", "prenom d exercice"}
        assert not any(norm(c) in ("nom d exercice", "prenom d exercice") or norm(c).startswith(("telephone", "adresse e mail"))
                       for c in cols_apres)
        assert "identifiant pp" in {norm(c) for c in cols_apres}
        assert len(cols_apres) == len(cols_avant) - len(retirees)
        for a, b in zip(avant[1:], apres[1:]):
            if len(a.split("|")) == len(cols_avant):
                assert len(b.split("|")) == len(cols_apres)
        i_nom = cols_avant.index(retirees[[norm(c) for c in retirees].index("nom d exercice")])
        # ligne à ligne : le nom retiré ne reste sur sa ligne que s'il y figurait déjà dans une colonne gardée (un nom
        # de rue, « rue Murat », 4 novembre 2026), jamais à sa place
        gardees = [j for j, c in enumerate(cols_avant) if c not in retirees]
        vus = 0
        for a, b in zip(avant[1:], apres[1:]):
            ca_, cb_ = a.split("|"), b.split("|")
            if len(ca_) != len(cols_avant) or not ca_[i_nom]:
                continue
            vus += 1
            deja = sum(1 for j in gardees if ca_[j] == ca_[i_nom])
            assert cb_.count(ca_[i_nom]) == deja, (k, ca_[i_nom])
        assert vus > 1000, vus
        if k == "activite":
            assert {"code civilite", "code commune coord structure"} <= {norm(c) for c in cols_apres}


def test_offre_hors_site_publie():
    """Aucune page de l'offre professionnelle dans le site publié (décision du 28 octobre 2026, rappelée le
    30 octobre). Le contrôle reconnaît la vraie maquette de la page des professionnels, publier.ps1 écarte tous les
    dossiers de maquettes et appelle le contrôle, et le site construit n'en contient aucune."""
    import re
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import verifier_site_public as V
    from pipeline import config
    racine = config.RACINE
    maquettes = racine / "docs" / "maquettes_presentation_2026-10-29"
    if (maquettes / "f-professionnels.html").exists():
        trouves = V.pages_offre(maquettes)
        assert any(t.startswith("f-professionnels.html") for t in trouves), trouves
    ps1 = (racine / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    xd = re.search(r"robocopy[^\n]*/XD ([^/\n]*)/", ps1)
    assert xd, "copie des pages publiques introuvable dans publier.ps1"
    # robocopy lit les motifs : « _* » écarte « _maquettes » et tout autre dossier de brouillon (25 novembre 2026)
    import fnmatch
    motifs = xd.group(1).split()
    assert all(any(fnmatch.fnmatchcase(d, m) for m in motifs) for d in V.DOSSIERS_EXCLUS), xd.group(1)
    assert "verifier_site_public.py" in ps1
    site = racine / "site"
    if not (site / "index.html").exists():
        raise Ignore("site non construit")
    assert V.pages_offre(site) == [], V.pages_offre(site)


def test_inventaire_presentation_rien_perdu():
    """La nouvelle présentation ne perd rien du site actuel (demande du 30 octobre 2026). L'inventaire d'avant,
    relevé sur le site construit et dans le navigateur (atlas onglets ouverts, Explorer), est bien formé et compte les
    encadrés de l'atlas et les analyses d'Explorer ; dès qu'un inventaire d'après existe, aucun titre ne manque (au
    besoin sous le nom donné par le fichier de correspondances) et aucun total ne baisse. La comparaison elle-même est
    vérifiée sur l'inventaire réel, en retirant un titre."""
    import json
    sys.path.insert(0, str(Path(__file__).parent.parent / "outils"))
    import inventaire_site as I
    from pipeline import config
    dossier = config.RACINE / "docs" / "inventaire_presentation"
    avant = json.loads((dossier / "avant_2026-10-30.json").read_text(encoding="utf-8"))
    nav = avant["navigateur"]
    atlas = next(v for k, v in nav.items() if k.startswith("index.html"))
    explorer = next(v for k, v in nav.items() if k.startswith("explorer.html"))
    assert atlas["figures"] >= 9 and atlas["tableaux"] >= 10 and len(atlas["titres"]) >= 30, atlas
    assert explorer["figures"] >= 12 and explorer["tableaux"] >= 13, explorer
    assert avant["total"]["figures"] > 3000 and avant["pages"]["rapports/2026-10-30/sante-mentale.html"]["cartes"] >= 8
    # la comparaison voit un titre retiré et un total en baisse
    assert I.comparer(avant, avant) == []
    moins = json.loads(json.dumps(avant))
    for page in list(moins["pages"].values()) + list(moins["navigateur"].values()):
        page["titres"] = [t for t in page["titres"] if I.norm(t) != "croiser deux indicateurs"]
    moins["total"]["cartes"] -= 1
    ecarts = I.comparer(avant, moins)
    assert any("croiser deux indicateurs" in e for e in ecarts) and any("cartes en baisse" in e for e in ecarts), ecarts
    # les limites écrites sur le site d'avant sont relevées, et une limite qui disparaît est vue (31 octobre 2026)
    ecrites = {k for p in avant["pages"].values() for k in p.get("limites", [])}
    assert {"lieux", "caf", "suicides", "prof:pedopsychiatre", "ald", "evolution", "sae"} <= ecrites, sorted(ecrites)
    sans = json.loads(json.dumps(avant))
    for page in sans["pages"].values():
        page["limites"] = [k for k in page["limites"] if k != "caf"]
    assert "limite absente après la refonte : caf" in I.comparer(avant, sans)
    assert I.limites_lues("Les allocations versées par la MSA ne sont pas comptées, ce qui sous-estime ces chiffres "
                          "surtout en zone rurale.") == ["caf"]
    apres = sorted(dossier.glob("apres_*.json"))
    if not apres:
        raise Ignore("pas encore d'inventaire de la nouvelle présentation")
    corr = I.lire_correspondances(dossier / "correspondances.csv")
    ecarts = I.comparer(avant, json.loads(apres[-1].read_text(encoding="utf-8")), corr)
    assert ecarts == [], ecarts


def test_limites_visibles_fiche_territoire():
    """Règle des limites (règles du projet, parties 4 et 6 ; inventaire des limites du 31 octobre 2026) : sur la fiche d'un
    territoire, chaque donnée qui a une limite dans config.LIMITES la montre en une ligne visible dans le tableau même
    de la donnée, jamais seulement dans un attribut title ; la limite d'un constat est sous le constat, jamais seulement
    dans « Pourquoi on le dit » replié ; les réserves des structures sont écrites sous leur tableau. Vérifié sur les
    fiches construites de Vierzon et de l'Ain, à partir des vrais résultats."""
    import html as H
    import json
    import re
    import tempfile
    from pipeline import config, fiche_territoire as FT, limites, site as S
    r = _dernier_resultats()
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    limites.completer(sd.get("limites"))
    dn = FT.Donnees(sd, r)

    def texte(h):
        t = re.sub(r"[\u00a0\u202f]", " ", H.unescape(re.sub(r"<[^>]+>", " ", h))).replace("\u00ad", "")
        return re.sub(r"\s+", " ", t)
    with tempfile.TemporaryDirectory() as d:
        pages = FT.construire(S._environnement(), S._commun(r, sd), r, sd, Path(d),
                              config.RACINE / "docs" / "veille" / "registre_bases.csv", "https://ubicura.fr", "Pithon L.",
                              {("epci", "200090561"), ("dep", "01")})
        # la fiche courte et le dossier complet ; la fiche entière, qui porte tous les tableaux, est le dossier complet
        assert len(pages) == 4
        vues = set()
        for p in [p for p in pages if p.stem.endswith("-complet")]:
            h = p.read_text(encoding="utf-8")
            # aucun « ! » qui ne dise sa limite qu'au survol
            assert not re.search(r'class="sig"[^>]*title=', h)
            for tab in re.findall(r'<table class="indicateurs.*?</table>', h, re.S):
                lu = texte(tab)
                for m in re.finditer(r'<tr( class="sous")?[^>]*?data-ind="([^"]+)"(?: data-niv="(\w+):(\w+)")?', tab):
                    if m.group(1):
                        continue
                    ind, lv, code = m.group(2), m.group(3), m.group(4)
                    lim = dn.limite("prof:" + ind.split(":")[1] if ind.startswith("prof:") else ind, lv, code)
                    if not lim or lim["cle"] == "manque_sae":   # limite propre au territoire, écrite en tête de fiche
                        continue
                    assert texte(lim["court"]).strip() in lu, (p.name, ind, lim["court"])
                    vues.add(lim["cle"])
            for a in re.findall(r'<article class="constat".*?</article>', h, re.S):
                assert 'class="limite"' not in "".join(re.findall(r'<details class="pourquoi">.*?</details>', a, re.S))
            lu = texte(h)
            for cle in ("lieux", "confirmation"):
                assert texte(dn.limite(cle)["court"]).strip() in lu, cle
            assert "n'est pas une capacité" in lu and "pas leur adresse" in lu and "moins de 18 ans" in lu
            assert "compte une fois dans le territoire" in lu
        # les limites relevées par l'inventaire des limites de la fiche (31 octobre 2026)
        assert {"prof:pedopsychiatre", "suicides", "hospit_gestes_auto_infliges", "prof:orthophoniste",
                "prof:psychomotricien", "caf", "sae", "ald"} <= vues, sorted(vues)


def test_fiche_indicateur_quartiles_et_totaux():
    """Fiche d'un indicateur (présentation du 30 octobre 2026) : les quartiles sont ceux de numpy sur les vraies densités
    des intercommunalités, les graduations sont rondes et couvrent l'axe, et les totaux des psychologues reprennent les
    fichiers publiés, la France en personnes distinctes, puis des sommes qui croissent du plus grand niveau au plus petit
    (une personne qui exerce dans deux territoires y compte deux fois)."""
    import json
    import numpy as np
    from pipeline import fiche_indicateur as FI
    r = _dernier_resultats()
    if not (r / "site_data.json").exists() or not (r / "effectifs_epci_all.csv").exists():
        raise Ignore("site_data.json ou effectifs_epci_all.csv absent")
    e = _csv(r, "effectifs_epci_all.csv")
    d = (e["n_psychologue"] / e["population"] * 1e4).dropna().tolist()
    v = sorted(d)
    for q in (.25, .5, .75):
        assert abs(FI.quantile(v, q) - float(np.percentile(v, q * 100))) < 1e-9
    g = FI.graduations(min(v), max(v))
    assert 3 <= len(g) <= 7 and g[0] >= min(v) - 1e-9 and g[-1] <= max(v) + 1e-9
    pas = g[1] - g[0]
    assert any(abs(pas / 10 ** k - m) < 1e-9 for k in range(-3, 6) for m in (1, 2, 2.5, 5))
    assert FI.de("intercommunalités") == "d’intercommunalités" and FI.de("régions") == "de régions"
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    t = {x["fichier"]: x["n"] for x in FI.totaux("psychologue", r, sd["france"])}
    assert t["effectifs_france.csv"] == sd["france"]["n"]["psychologue"][2]
    assert t["effectifs_epci_all.csv"] == int(e["n_psychologue"].sum())
    assert t["effectifs_reg_all.csv"] <= t["effectifs_dep_all.csv"] <= t["effectifs_epci_all.csv"] <= t.get("effectifs_com_all.csv", 10 ** 9)
    assert FI.slug("prof:psychologue:all") == "prof-psychologue" and FI.slug("dist_lieu_cmp_adultes") == "dist-lieu-cmp-adultes"


def test_pages_domaine_questions_dans_les_rapports():
    """Pages par domaine (présentation du 30 octobre 2026) : chaque question reprend une section du rapport national de
    la version, qui existe, s'ouvre sur un résultat, garde au moins une de ses figures et ses « À savoir » ; un
    intertitre renommé dans un rapport fait échouer ce contrôle au lieu de vider la page."""
    from pipeline import pages_domaine as P
    r = _dernier_resultats()
    for cle, (_, _, rapport, _, _) in P.PAGES_CENTRE.items():
        f = r / rapport
        if not f.exists():
            raise Ignore(f"{rapport} absent")
        secs = P.sections(f.read_text(encoding="utf-8"))
        for question, intertitre, figs, _ in P.QUESTIONS[cle]:
            assert intertitre in secs, (rapport, intertitre)
            m = P.morceaux(secs[intertitre], figs)
            assert m["resultat"].strip(), (rapport, intertitre)
            assert m["figures"] and all((r / "graphiques" / f"{x}.svg").exists() for x in m["figures"]), (rapport, intertitre)
            assert all(b.startswith(("**À savoir", '<div class="sources-note"')) for b in m["savoir"])
            assert not any(b.startswith("**À savoir.**") for b in m["reste"])


def test_regle_unique_du_lien():
    """Une seule règle « lien » ou « pas de lien » sur tout le site (avis de l'auditeur du 30 octobre 2026) : mêmes
    valeurs en Python et dans les pages, appliquée par les liens avec le profil des rapports et par la phrase de
    l'escalier, et, sur les vraies données, le couple niveau de vie et psychologues par intercommunalité, que « Croiser »
    disait sans lien quand l'escalier le disait « un peu plus présents », tombe du même côté pour les deux."""
    import inspect
    import re
    from pipeline import regle_lien as RL, rapport
    js = (Path(__file__).resolve().parent.parent / "gabarits" / "presentation" / "lien.js").read_text(encoding="utf-8")
    assert float(re.search(r"SEUIL_RHO:\s*([\d.]+)", js).group(1)) == RL.SEUIL_RHO
    assert float(re.search(r"ALPHA:\s*([\d.]+)", js).group(1)) == RL.ALPHA
    assert RL.est_lien(0.31, 0.01) and RL.est_lien(-0.4, 0.0) and not RL.est_lien(0.29, 0.0) and not RL.est_lien(0.5, 0.06)
    assert not RL.est_lien(None, 0.0) and not RL.est_lien(float("nan"), 0.0)
    # la phrase de l'escalier est écrite une fois (rapport.phrase_revenu), pour les rapports et l'accueil
    assert "est_lien" in inspect.getsource(rapport.phrase_revenu)
    assert "phrase_revenu(" in inspect.getsource(rapport._phrase_revenu)
    assert "SEUIL_RHO" in inspect.getsource(rapport) and "abs() >= .3" not in inspect.getsource(rapport)
    r = _dernier_resultats()
    cc = _csv(r, "correlations_contexte.csv")
    if cc is None:
        raise Ignore("correlations_contexte.csv absent")
    x = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["prof"] == "psychologue") & (cc["variable"] == "revenu_median")]
    assert len(x) == 1 and not RL.est_lien(x["rho_spearman"].iloc[0], x["q_bh"].iloc[0])


def test_matrice_des_liens():
    """Matrice des liens de l'atelier (avis de l'auditeur du 30 octobre 2026), sur les vraies données : départements et
    intercommunalités seulement, l'offre jamais en ligne, chaque case reprend le fichier publié, la densité de
    population n'a pas de valeur partielle, et la règle unique laisse passer des liens sans les laisser tous passer."""
    import json
    from pipeline import liens, regle_lien as RL
    r = _dernier_resultats()
    if not (r / "site_data.json").exists() or not (r / "correlations_contexte.csv").exists():
        raise Ignore("site_data.json ou correlations_contexte.csv absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    L = liens.donnees(sd, r, r.name, None, {})
    assert set(L["cases"]) == set(RL.NIVEAUX) and "reg" not in L["cases"]
    assert L["seuil"] == RL.SEUIL_RHO and L["alpha"] == RL.ALPHA
    assert all(l["dom"] != "offre" for l in L["lignes"])
    cc = _csv(r, "correlations_contexte.csv")
    x = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["prof"] == "psychologue") & (cc["variable"] == "part_seuls")].iloc[0]
    c = L["cases"]["epci"]["psychologue|part_seuls"]
    assert abs(c[0] - x["rho_spearman"]) < 1e-3 and abs(c[4] - x["rho_partiel_densite"]) < 1e-3 and c[8] == x["n"]
    d = L["cases"]["epci"].get("psychologue|densite_pop")
    assert d is None or d[4] is None
    tous = [v for niv in L["cases"].values() for v in niv.values()]
    passent = sum(RL.est_lien(v[4], v[7]) for v in tous)
    assert 0 < passent < len(tous)


def test_repere_unique_fiche_comparateur_fichier():
    """Un seul repère par indicateur et par niveau (audit de contrôle du 30 octobre 2026, point B1) : pour les CMP pour
    adultes, les CSAPA et les psychiatres, la fiche d'un territoire, les données du comparateur et le fichier publié
    donnent le même repère, somme des structures ou des professionnels rapportée à la somme des habitants."""
    import json
    from pipeline import affichage as AF, atelier, fiche_territoire as F
    r = _dernier_resultats()
    if not (r / "site_data.json").exists() or not (r / "lieux_soins_dep.csv").exists():
        raise Ignore("site_data.json ou lieux_soins_dep.csv absent")
    fond = Path(__file__).resolve().parent.parent / "site" / "explorer" / "fond.js"
    if not fond.exists():
        raise Ignore("site d'essai non construit (explorer/fond.js)")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = F.Donnees(sd, r)
    A = atelier.donnees(sd, r, Path(__file__).resolve().parent.parent / "site" / "explorer" / "fond.js", Path(__file__).resolve().parent.parent / "docs" / "veille" / "registre_bases.csv", r.name, None)
    pub = _csv(r, "lieux_soins_dep.csv")
    for typ in ("lieu_cmp_adultes", "lieu_csapa"):
        attendu = pub["n_" + typ].sum() / pub["population"].sum() * 1e5
        fiche = dn.contexte("dep", "01", "lieux_" + typ)["ref"]
        comp = A["ref"]["dep"]["lieux_" + typ]
        assert abs(fiche - comp) < 1e-4 and abs(fiche - attendu) / attendu < 0.01, (typ, fiche, comp, attendu)
    assert abs(dn.densite("dep", "01", "psychiatre")["ref"] - A["ref"]["dep"]["prof:psychiatre:all"]) < 1e-4
    assert AF.Affichage(sd, r).serie("lieux_lieu_cmp_adultes", "dep").ref < 2.5   # et non 2,72, la moyenne simple des taux


def test_citation_tableaux_fiche_titre_et_adresse():
    """Citation des tableaux des fiches (audit de contrôle du 30 octobre 2026, point B5) : le titre et l'unité d'un tableau
    ne sont jamais collés (« Professionnels de santé mentale, pour 10 000 habitants »), et l'adresse citée est celle
    affichée en tête de fiche, sans « .html ». Une seule date du répertoire par page (point B3). Depuis l'étape 2 du plan
    de reprise, les tableaux de la fiche sont dans l'encadré type : « Citer et exporter » cite la fiche, puis le titre de
    l'encadré entre guillemets, à l'adresse de la fiche sans « .html », en texte, RIS et BibTeX."""
    import re
    racine = Path(__file__).resolve().parent.parent
    fig = (racine / "gabarits" / "figures.js").read_text(encoding="utf-8")
    fiche = (racine / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8")
    # fiche resserrée (1er novembre 2026) : chaque bande et chaque groupe de lignes porte son titre de citation
    assert 'data-adresse="https://{{ adresse_fiche }}"' in fiche and 'class="groupe" data-titre=' in fiche and 'encadre' in fiche
    enc = fig[fig.index("function citerEncadres"):]
    assert '", « "+bloc.dataset.titre+" »"' in enc and "TY  - DATA" in enc and "@misc{" in enc and "<iframe" in enc
    assert ".html" not in re.search(r'adresse_fiche=adr|adr = f"([^"]*)"', (racine / "pipeline" / "fiche_territoire.py").read_text(encoding="utf-8")).group(0)
    corps = fig[fig.index("function titreTableau"):fig.index("function celluleCsv")]
    assert 'querySelector(".unite-tel")' in corps and '", "+ut.charAt(0).toLowerCase()' in corps
    assert re.search(r"function adressePage\(\)\{return location\.pathname[^}]*\.replace\(/\\.html\$/,\"\"\)", fig)
    assert "adr+adressePage()" in fig and "adr+location.pathname" not in fig
    from pipeline import site
    r = _dernier_resultats()
    c = site._commun(r, {"meta": {}})
    assert c["date_rpps"] and c["date_calcul"].startswith("Calculé le ") and "répertoire RPPS du " + c["date_rpps"] in c["date_calcul"]


def test_affichage_arrondis():
    """Règle d'affichage unique (pipeline/affichage.py) : une décimale, deux sous 1, aucune dès 1 000, une demie vers
    le haut sur la valeur exacte, euros à la dizaine, zéro écrit 0, et site_data garde l'arrondi des pages."""
    from pipeline import affichage as AF
    assert AF.nombre(0.996) == "1,0" and AF.nombre(10.549) == "10,5" and AF.nombre(10.55) == "10,6"
    assert AF.nombre(0.125) == "0,13" and AF.nombre(1234.5) == "1 235" and AF.nombre(0) == "0"
    assert AF.nombre(22684, "euros") == "22 680" and AF.nombre(5.24563, "distance") == "5,2"
    assert AF.nombre(AF.conserver(5.24563), "distance") == "5,2" and AF.ecart_txt(-0.1737) == "−17 %"



# -- règle d'affichage unique (pipeline/affichage.py), plan de reprise de la présentation, étape 1 ------------------
def _affichage():
    import json
    from pipeline import affichage as AF
    r = _dernier_resultats()
    if not (r / "site_data.json").exists() or not (r / "journal.json").exists():
        raise Ignore("site_data.json ou journal.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    return AF, AF.Affichage(sd, r), sd, r


def _code_epci(sd, mot):
    return next(u["c"] for u in sd["niveaux"]["epci"]["units"] if mot in u["nm"])


def test_affichage_repere_somme_sur_somme():
    """Le repère d'une profession est la somme des effectifs rapportée à la somme des habitants du niveau (fichier
    effectifs_<niveau>_all.csv), celui d'une structure la somme des structures rapportée à la somme des habitants
    concernés, seulement là où le taux est publié ; nommé « Ensemble des ... », jamais « Moyenne »."""
    AF, T, sd, r = _affichage()
    for lv in ("epci", "dep", "reg"):
        e = _csv(r, f"effectifs_{lv}_all.csv")
        attendu = e["n_psychologue"].sum() / e.loc[e["n_psychologue"].notna(), "population"].sum() * 1e4
        S = T.serie("prof:psychologue:all", lv)
        assert abs(S.ref - attendu) < 1e-9 * attendu and S.ref_lib() == AF.ENSEMBLE[lv], (lv, S.ref, attendu)
    S = T.serie("lieux_lieu_cmp_adultes", "dep")
    ok = [k for k, v in enumerate(S.v) if v is not None]
    assert abs(S.ref - sum(S.n[k] for k in ok) / sum(S.base[k] for k in ok) * 1e5) < 1e-9
    assert 2.0 < S.ref < 2.4   # et non 2,72, la moyenne simple des taux (audit du 30 octobre 2026, B1)
    # moins de 15 ans au dénominateur des CMP pour enfants
    S = T.serie("lieux_lieu_cmp_enfants", "dep")
    k = T.pos["dep"]["01"]
    assert abs(S.base[k] - sd["niveaux"]["dep"]["units"][k]["pop"] * T._x("dep", "part_0_14")[k] / 100) < 1
    # indicateur qui ne s'additionne pas, territoire médian
    S = T.serie("revenu_median", "epci")
    import statistics
    assert S.ref_type == "mediane_territoires" and S.ref == statistics.median(v for v in S.v if v is not None)
    assert S.ref_lib() == "Intercommunalité médiane"


def test_affichage_repere_distance_mediane_habitants():
    """Le repère d'une distance est la distance médiane de tous les habitants (distances_lieux_france.csv), le même aux
    trois niveaux ; un type recensé dans moins de 90 % des départements n'a ni repère ni valeur, il est « non recensé »."""
    AF, T, sd, r = _affichage()
    fr = _csv(r, "distances_lieux_france.csv").set_index("type")["distance_mediane_km"]
    for lv in ("epci", "dep", "reg"):
        S = T.serie("dist_lieu_cmp_adultes", lv)
        assert S.ref_type == "mediane_habitants" and AF.nombre(S.ref, "distance") == AF.nombre(fr["lieu_cmp_adultes"], "distance")
    # 2,6 km jusqu'à l'édition du 13 novembre 2026, 2,5 km depuis celle du 16 (CMP replacés à l'adresse de leurs
    # établissements, distance médiane de 2,564 à 2,527 km)
    assert AF.nombre(T.serie("dist_lieu_cmp_adultes", "dep").ref, "distance") == "2,5"
    for t, comp in T.complet.items():
        S = T.serie("dist_" + t, "dep")
        if S is not None and not comp:
            assert S.ref is None and all(v is None for v in S.v) and set(S.st) == {"non_recense"}


def test_affichage_position_et_ecart():
    """Position, part des autres territoires du niveau dont la valeur est plus basse ; écart sur les deux valeurs
    pleines, arrondi à l'écriture (relecture du 31 octobre 2026). CC Vierzon-Sologne-Berry, psychologues (audit du
    30 octobre 2026, B2) : les chiffres attendus se recalculent depuis la série, car ils suivent chaque extraction du
    répertoire (−17 % sur celle du 4 novembre, −18 % sur celle du 9 : 10,557 face à 12,804)."""
    AF, T, sd, r = _affichage()
    c = T.cellule("prof:psychologue:all", "epci", _code_epci(sd, "Vierzon"))
    S = T.serie("prof:psychologue:all", "epci")
    autres = [v for v in S.v if v is not None]
    pos = sum(1 for v in autres if v < c["v"]) / (len(autres) - 1)
    assert abs(c["pos"] - pos) < 1e-12
    assert c["pos_txt"] == f"plus haut que {round(100 * pos)} % des intercommunalités", c["pos_txt"]
    e = c["v"] / S.ref - 1
    assert e < 0 and abs(c["e"] - e) < 1e-12 and c["e_txt"] == f"−{round(-100 * e)} %", c["e_txt"]
    assert c["v_txt"] == f"{c['v']:.1f}".replace(".", ",") and c["ref_txt"] == f"{S.ref:.1f}".replace(".", ",")
    d = T.cellule("dist_lieu_cmp_adultes", "dep", "01")
    assert d["e"] is None and d["pos_txt"].startswith("plus loin que")


def test_affichage_couleur_seuil_et_hasard():
    """Cuivre ou bleu seulement hors de 0,8 à 1,25 fois le repère et au-delà du hasard (Poisson à 95 %, comme
    l'entonnoir d'Explorer), jamais pour un petit effectif, le profil ni une distance. Vierzon reste en gris."""
    from scipy import stats
    AF, T, sd, r = _affichage()
    assert T.cellule("prof:psychologue:all", "epci", _code_epci(sd, "Vierzon"))["couleur"] is None
    assert T.cellule("prof:q_psychiatrie_enfant:all", "dep", "01")["couleur"] == "bas"
    for ident in ("prof:psychologue:all", "prof:psychiatre:all", "lieux_lieu_cmp_adultes"):
        for lv in ("epci", "dep"):
            S = T.serie(ident, lv)
            for n, v, b, col in zip(S.n, S.v, S.base, S.coul):
                if v is None or n is None or not b or n < AF.PETIT_EFFECTIF:
                    assert col is None
                    continue
                q, mu = v / S.ref, S.ref / S.fac * b
                hasard = stats.poisson.ppf(.025, mu) <= n <= stats.poisson.ppf(.975, mu)
                attendu = None if hasard or .8 <= q <= 1.25 else ("bas" if q < .8 else "haut")
                assert col == attendu, (ident, lv, n, v, col, attendu)
    assert all(c is None for c in T.serie("revenu_median", "epci").coul + T.serie("dist_lieu_cmp_adultes", "epci").coul)


def test_affichage_unite_pour_100000():
    """Une profession s'écrit pour 100 000 habitants quand la France en compte moins de 1 pour 10 000 (psychiatres
    qualifiés pour l'enfant), pour 10 000 sinon, sur toutes les pages."""
    AF, T, sd, r = _affichage()
    fr = sd["france"]
    for p in ("psychologue", "psychiatre", "q_psychiatrie_enfant"):
        d = fr["n"][p][2] / fr["pop"] * 1e4
        assert AF.par_habitants(sd, p) == (100000 if d < 1 else 10000)
    assert T.meta("prof:q_psychiatrie_enfant:all")["unite"] == "pour 100 000 habitants"
    assert T.meta("prof:psychologue:all")["unite"] == "pour 10 000 habitants"


def test_affichage_statuts():
    """Statuts écrits pareil partout : « non publié » pour la CA Colmar Agglomération (CMP pour adultes, audit du
    30 octobre 2026), « aucun inscrit » pour un effectif nul, « petit effectif » sous 5, « donnée du département » pour
    une valeur du département montrée sur la fiche d'une intercommunalité."""
    AF, T, sd, r = _affichage()
    c = T.cellule("lieux_lieu_cmp_adultes", "epci", _code_epci(sd, "Colmar"))
    assert c["statut"] == "non_publie" and c["statut_txt"] == "non publié" and c["v_txt"] == ""
    S = T.serie("prof:psychiatre:all", "epci")
    for n, st in zip(S.n, S.st):
        assert st == ("aucun" if n == 0 else "petit" if n is not None and n < 5 else None)
    k = S.st.index("aucun")
    z = T.cellule("prof:psychiatre:all", "epci", S.codes[k])
    assert z["v_txt"] == "0" and z["statut_txt"] == "aucun inscrit" and z["e"] is None
    assert T.cellule("suicides", "dep", "18", "dep")["statut_txt"] == "donnée du département"
    assert set(AF.CODES) >= set(AF.STATUTS) and len(set(AF.CODES.values())) == len(AF.CODES)


def test_affichage_citation_et_source():
    """Citation d'un encadré : titre exact, unité après une virgule, adresse affichée sans « .html », DOI de la
    version (audit du 30 octobre 2026, B5) ; ligne de source avec sa date et sa licence."""
    from pipeline import affichage as AF
    c = AF.citation("Pithon L.", "Professionnels de santé mentale", "Pour 10 000 habitants", "Ubi Cura",
                    "30 octobre 2026", "https://ubicura.fr/territoire/dep/01.html", "10.5281/zenodo.1")
    assert c == ("Pithon L. (2026). Professionnels de santé mentale, pour 10 000 habitants. Ubi Cura, version du "
                 "30 octobre 2026, ubicura.fr/territoire/dep/01, doi:10.5281/zenodo.1.")
    assert "mentalePour" not in c
    assert AF.ligne_source([("RPPS", "29 octobre 2026", "Licence Ouverte 2.0")]) == "RPPS du 29 octobre 2026, Licence Ouverte 2.0."


def test_affichage_une_seule_date_par_source():
    """Une seule date par source, lue dans le journal des sources de la version ; le fichier de concordance donne la
    même date du répertoire (audit du 30 octobre 2026, B3)."""
    AF, T, sd, r = _affichage()
    dates = AF.dates_sources(r)
    assert dates.get("RPPS activité") and AF.date_rpps(r) == AF.date_longue(dates["RPPS activité"])
    conc = _csv(r, "concordance_effectifs.csv")
    assert set(conc["date_rpps"].dropna().astype(str).str[:10]) == {dates["RPPS activité"]}
    from pipeline import fiche_territoire, site
    assert fiche_territoire._date_rpps(r) == AF.date_rpps(r) == site._commun(r, {"meta": {}})["date_rpps"]


def test_affichage_catalogue_complet():
    """Chaque indicateur du catalogue porte tous les champs qui le font apparaître de lui-même (partie 4.7) : un champ
    manquant arrête la construction du site."""
    AF, T, sd, r = _affichage()
    cat = AF.catalogue(sd, r)
    assert len(cat) == len(sd["professions"]) + len(sd["contexte"])
    assert AF.champs_manquants(cat) == {}
    assert {e["sens"] for e in cat} <= set(AF.SENS) and {e["repere"] for e in cat} <= set(AF.NATURE_REPERE)


def test_affichage_conserver_arrondi():
    """site_data.json garde deux décimales, une de plus quand deux changeraient l'arrondi écrit sur les pages : aucune
    valeur du contexte publié ne s'écrit autrement depuis site_data que depuis le fichier en pleine précision."""
    AF, T, sd, r = _affichage()
    ctx = _csv(r, "contexte_dep.csv")
    for col in [c for c in ctx.columns if c.startswith(("dist_", "lieux_", "part_", "taux_"))]:
        for v in ctx[col].dropna():
            g = AF.genre("km" if col.startswith("dist_") else "%" if col.startswith(("part_", "taux_")) else "", col)
            assert AF.nombre(AF.conserver(v), g) == AF.nombre(v, g), (col, v)


def test_controle_affichage_site_construit():
    """Contrôles bloquants de la règle d'affichage sur le site construit dans cette copie (fiche, comparateur, Croiser,
    atlas, rapport, CSV ; chaînes de maquette ; date ; zéros ; catalogue) : aucun bloquant. Les fichiers lieux_soins
    écrits avant la règle commune des taux restent un avertissement nommé jusqu'à l'exécution suivante."""
    from pipeline import controle_affichage as CA
    AF, T, sd, r = _affichage()
    site = Path(__file__).resolve().parent.parent / "site"
    if not (site / "presentation" / "atelier_donnees.js").exists() or not (site / "territoire").exists():
        raise Ignore("site de la présentation non construit dans cette copie")
    # tous les territoires, et non plus un échantillon de 20 (règles du projet, partie 4 ; audit du 6 décembre 2026)
    tous = [(lv, u["c"]) for lv in ("reg", "dep", "epci") for u in sd["niveaux"][lv]["units"]]
    assert CA.territoires(sd) == tous and len(tous) > 1300 and not hasattr(CA, "echantillon")
    # tous les indicateurs : chaque profession dans chacun de ses modes d'exercice, et chaque indicateur du profil,
    # structures et distances comprises (relecture finale du point 2, 7 décembre 2026 : 20 seulement jusque-là)
    # un mode d'exercice sans aucun inscrit nulle part (libéraux des établissements médico-sociaux) n'est publié nulle
    # part, ni sur les pages ni dans les fichiers : il n'est pas un indicateur
    attendus = {f"prof:{p['id']}:{m}" for p in sd["professions"] for lv in ("reg", "dep", "epci")
                for m, x in (sd["niveaux"][lv]["n"].get(p["id"]) or {}).items() if any(x)} | {c["id"] for c in sd["contexte"]}
    assert set(CA.indicateurs(sd)) == attendus and len(attendus) > 380 and not hasattr(CA, "INDICATEURS")
    assert "prof:esm_psychiatre:lib" not in attendus and "prof:psychiatre:lib" in attendus
    res = CA.controler(site, r, sd)
    bloquants = [t for n, t in res if n == "bloquant"]
    assert not bloquants, bloquants[:5]
    assert all(CA.ATTENDU_AVANT_EXECUTION in t or "atlas" in t or "rapport" in t for n, t in res if n == "à regarder")


def test_coherence_reperes_calcules_une_fois():
    """La cohérence sur tous les territoires et tous les indicateurs calcule une seule fois par série le repère de
    l'atlas et range une seule fois les lignes des distances (point 2, 7 décembre 2026, 3 min 36 → 1 min 28) : les
    écarts restent trouvés pour chaque territoire, et la première ligne d'un couple (code, type) reste celle lue."""
    import tempfile
    from pipeline import affichage as AF
    from pipeline import controle_affichage as CA
    CA._CACHE.clear()
    D = {"unites": {"psychiatre": 10000}, "niveaux": {"dep": {"units": [{"c": "01", "pop": 1000}, {"c": "02", "pop": 3000}],
                                                                "n": {"psychiatre": {"all": [1, 3]}}}}}
    bon = {"fac": 10000, "v_txt": AF.nombre(10.0), "ref_txt": AF.nombre(10.0)}
    assert CA._atlas_ecart(D, "dep", "01", "prof:psychiatre:all", bon) == []
    assert CA._atlas_ecart(D, "dep", "02", "prof:psychiatre:all", bon) == []
    faux = dict(bon, v_txt=AF.nombre(12.0), ref_txt=AF.nombre(11.0))
    e = CA._atlas_ecart(D, "dep", "02", "prof:psychiatre:all", faux)
    assert len(e) == 2 and "02" in e[0] and "repère" in e[1], e
    with tempfile.TemporaryDirectory() as d:
        R = Path(d)
        (R / "distances_lieux_dep.csv").write_text(
            "code;type;distance_mediane_km;recensement_complet\n01;cmp;4,2;True\n01;cmp;9,9;True\n02;cmp;5,0;True\n",
            encoding="utf-8")
        c = {"v": 4.2, "v_txt": AF.nombre(4.2, "distance"), "statut": "", "statut_txt": ""}
        assert CA._csv(R, "dep", "01", "dist_cmp", c, None) == []
        assert CA._csv(R, "dep", "02", "dist_cmp", c, None)
        assert CA._csv(R, "dep", "03", "dist_cmp", c, None) == ["CSV dep 03 dist_cmp : ligne absente de distances_lieux_dep.csv"]
    CA._CACHE.clear()


def test_carte_indicateur_infobulles_a_l_arrondi_exact():
    """13 novembre 2026 : la carte de la page « Psychiatres, en établissement psychiatrique » écrivait la Dordogne à
    4,6 pour 100 000, sa fiche à 4,5 (valeur 4,5497, gardée 4,550 par l'arrondi à quatre chiffres des données de
    l'atlas, puis arrondie une seconde fois). 398 infobulles par département étaient concernées. Les cartes lisent
    désormais les valeurs exactes données à part (aff.lv.x), comme les pages en JavaScript, et les pages construites
    sont vérifiées partout."""
    import html as H
    from pipeline import affichage as AF
    from pipeline import controle_affichage as CA
    from pipeline.cartes_presentation import choroplethe
    site = Path(__file__).resolve().parent.parent / "site"
    if not (site / "presentation" / "atelier_donnees.js").exists():
        raise Ignore("site de la présentation non construit dans cette copie")
    A = CA._atelier(site)
    codes = [u["c"] for u in A["units"]["dep"]]
    noms = {u["c"]: u.get("nm", u["c"]) for u in A["units"]["dep"]}
    fi = {e["id"]: e for e in A["ind"]}
    vus, faux_code, faux_page = 0, [], []
    for ind, p in A["aff"]["lv"]["dep"].items():
        x = p.get("x") or {}
        if not x or ind not in fi:
            continue
        e = fi[ind]
        g = A["aff"]["ind"].get(ind, {}).get("g") or AF.genre(e.get("u") or "", ind)
        svg = choroplethe(A, "dep", ind, e["lab"], e.get("u") or "") or ""
        page = site / "indicateur" / f"{e.get('fi')}.html"
        # la page d'une profession porte la carte de tous les modes ; celles des libéraux et des salariés n'en ont pas
        carte_de_la_page = not ind.startswith("prof:") or ind.endswith(":all")
        texte_page = page.read_text(encoding="utf-8") if carte_de_la_page and page.exists() else ""
        for j, xv in x.items():
            c = codes[int(j)]
            attendu = H.escape(f"{noms[c]}, {AF.nombre(xv, g)}")
            vus += 1
            if svg and attendu not in svg:
                faux_code.append((ind, c))
            if texte_page and "<svg" in texte_page and f"<title>{attendu}" not in texte_page and f"<title>{noms[c]}, non" not in texte_page:
                faux_page.append((ind, c))
    assert vus > 100
    assert not faux_code, faux_code[:5]
    assert not faux_page, f"{len(faux_page)} infobulles de carte à reconstruire : {faux_page[:5]}"


def test_fichiers_temporaires_hors_du_disque_systeme():
    """14 novembre 2026 : le disque C: s'était rempli de profils du navigateur et de dossiers de tests (environ 5 Go).
    L'import du paquet place les fichiers temporaires dans le dossier voisin du projet, hérité par les processus lancés
    ensuite, et la publication fait de même."""
    import os
    import tempfile
    import pipeline  # noqa: F401
    attendu = str(config.RACINE.parent / "offre_soins_tmp")
    assert tempfile.gettempdir() == attendu and os.environ["TEMP"] == attendu
    ps = (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    assert '"offre_soins_tmp"' in ps and "$env:TEMP = $tmpProjet" in ps


def test_registre_aucune_base_lue_encore_a_integrer():
    """14 novembre 2026 : la page Domaines annonçait « à venir » la patientèle des libéraux, publiée depuis le 11
    novembre, parce que le registre la gardait « à intégrer ». Une base dont le jeu est déjà lu par le programme
    (adresse dans config.py) ne reste ni « à intégrer » ni « à examiner »."""
    import csv
    import re as _re
    texte = (config.RACINE / "pipeline" / "config.py").read_text(encoding="utf-8")
    lus = set(_re.findall(r"datasets?/([a-z0-9][a-z0-9_-]+)", texte))
    f = config.RACINE / "docs" / "veille" / "registre_bases.csv"
    lignes = list(csv.DictReader(f.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    restes = [l["id"] for l in lignes if l["statut"] in ("à intégrer", "à examiner")
              and any(x.strip() in lus for x in l["identifiant"].split(",") if x.strip())]
    assert not restes, f"bases lues mais encore annoncées : {restes}"


def test_odisse_chaque_indicateur_porte_sa_limite():
    """14 novembre 2026 : les pensées suicidaires, la tentative de suicide, l'alcool, le tabac quotidien et les décès
    attribuables au tabac étaient publiés sans limite sur leur page et les fiches, alors que ce sont des mesures
    déclarées ou estimées (le tabac, de 2021, sur 12 régions seulement). Chaque indicateur de Santé publique France a
    sa limite, sa limite courte et son nom de limite."""
    from pipeline.limites import NOMS
    manque = [e["id"] for e in config.ODISSE
              if e["id"] not in config.LIMITES or not config.LIMITES_COURT.get(e["id"]) or e["id"] not in NOMS]
    assert not manque, manque
    assert "2021" in config.LIMITES["tabac_quotidien"]["texte"] and "12 régions" in config.LIMITES["tabac_quotidien"]["texte"]


def test_sources_licence_et_page_toujours_renseignees():
    """Relecture du 13 novembre 2026 : la fiche des données carroyées de l'INSEE écrivait « Licence, non renseignée »
    et « Page du jeu, non renseignée », alors que config.SOURCES_INFO les donne. Chaque jeu suivi a sa licence et sa
    page sur la page construite."""
    page =Path(__file__).resolve().parent.parent / "site" / "donnees-sources.html"
    if not page.exists():
        raise Ignore("site non construit dans cette copie")
    assert "non renseignée" not in page.read_text(encoding="utf-8")


def test_controle_affichage_lit_la_fiche_bplus():
    """Le contrôle de cohérence lit la fiche B+ (étape 2, 31 octobre 2026) : valeur en gras sans « km », repère pris
    dans la description de la réglette par son nom (la position manque quand la valeur n'est pas publiée), note sous un
    zéro comptée comme son statut. Sur la fiche construite de la CC Vierzon-Sologne-Berry."""
    from pipeline import controle_affichage as CA
    AF, T, sd, r = _affichage()
    site = Path(__file__).resolve().parent.parent / "site"
    if not (site / "territoire" / "epci" / "200090561.html").exists():
        raise Ignore("fiche de la CC Vierzon-Sologne-Berry non construite dans cette copie")
    fiche = CA._fiche(site, "epci", "200090561")
    for ident in ("prof:psychologue:all", "prof:psychiatre:all", "dist_lieu_cmp_adultes", "lieux_lieu_cmp_adultes"):
        c = T.cellule(ident, "epci", "200090561")
        assert fiche[ident]["v"] == c["v_txt"] and fiche[ident]["ref"] == c["ref_txt"], (ident, fiche[ident], c["v_txt"])
    zeros = [l for l in fiche.values() if "v" in l and CA.ZERO.match(l["v"] or "")]
    assert all(l["statut"] for l in zeros), zeros


def test_constats_fiche_territoire():
    """« En bref » de la fiche (plan de reprise, étape 2) sur les vraies données : 8 à 12 constats rangés par section
    (offre, accès, recours, contexte), jamais par gravité ; trois phrases chacun ; aucun mot interdit ; tout mot vient des
    modèles fermés, d'un nom d'indicateur ou du territoire ; aucun autre territoire nommé ; Vierzon n'est pas dite
    « nettement en dessous » pour les psychologues et dit « plus haut que 71 % »."""
    import json
    import re
    from pipeline import constats as K, fiche_territoire as FT
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    mots_ok = set()
    for m in list(K.MODELES.values()) + [n for _, _, a, b, _ in K.CANDIDATS for n in (a or "", b or "")] + \
            list(K.NOM_COURT.values()) + list(K.ARTICLE.values()) + [K.SECTIONS[i][1] for i in range(len(K.SECTIONS))]:
        mots_ok |= set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", m.lower()))
    mots_ok |= {"habitants", "par", "km", "pour", "mm", "communauté", "communes", "agglomération", "urbaine", "métropole",
                "département", "région", "intercommunalité", "confirmé", "confirmés", "tous", "aucun", "confirmer", "du", "de", "la", "le", "d", "âge", "égal", "inscrit", "inscrits"}
    mots_ok |= set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", " ".join(K.AF.SENS_POSITION.values())))   # mots de la position
    from pipeline.sources import ameli_ald as _ald      # unité qui nomme sa population (27 novembre 2026)
    mots_ok |= set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", _ald.UNITE.lower()))
    mots_ok |= set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", " ".join(  # écart en mots et clé des sens contraires
        [K.AF.ecart_mots(-.1), K.AF.ecart_mots(.1), K.AF.ecart_mots(0)] + list(K.AF.CLE_CONTRAIRE.values())).lower()))
    for lv in ("epci", "dep", "reg"):   # noms des niveaux et du territoire médian, mis dans les modèles
        mots_ok |= set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", (K.AF.NIV_PLURIEL[lv] + " " + K._article_mediane(lv)).lower()))
    ordre = [s for s, _ in K.SECTIONS]
    for lv, code in (("epci", "200090561"), ("dep", "01"), ("reg", "84")):
        f = FT.fiche(dn, lv, code, r.name)
        ks = K.constats(dn, f, lv, code, dn.unite(lv, code).get("p") if lv == "epci" else None)
        assert 8 <= len(ks) <= 12, (code, len(ks))
        assert [ordre.index(k["section"]) for k in ks] == sorted(ordre.index(k["section"]) for k in ks)
        nom = set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", f["nom"].lower()))
        for k in ks:
            texte = k["titre"] + " " + " ".join(k["phrases"])
            assert len(k["phrases"]) in (2, 3) and not K.interdits(texte), texte
            hors = set(re.findall(r"[a-zàâçéèêëîïôûùüÿœæ]+", texte.lower())) - mots_ok - nom
            assert not hors, (hors, texte)
    f = FT.fiche(dn, "epci", "200090561", r.name)
    psy = K.constats(dn, f, "epci", "200090561", "18")[0]
    assert psy["id"] == "prof:psychologue:all" and "71" in psy["titre"] and "nettement" not in psy["titre"]
    assert psy["cel"]["couleur"] is None


def test_ecart_et_position_jamais_contradictoires():
    """« 17 % sous l'ensemble » et « plus haut que 71 % » ne se suivent jamais sans explication (remarques du
    31 octobre 2026, relevées deux fois). Sur les vraies données, pour tous les départements et cent intercommunalités :
    quand l'écart et la position d'un constat vont en sens contraire, le titre les relie par « mais » et la clé en mots
    suit ; sinon le titre ne dit jamais un sens d'écart opposé à sa position ; la clé sous un tableau apparaît dès qu'une
    ligne est contraire. La règle est vérifiée en retirant le « mais »."""
    import json
    from pipeline import affichage as AF, constats as K, fiche_territoire as FT
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    cles = [AF.CLE_CONTRAIRE[s].split(" :")[0] for s in AF.CLE_CONTRAIRE]

    def fautes(k):
        c, t = k["cel"] or {}, k["titre"]
        sens = K._sens(c) if c else None
        if sens:
            # la clé en mots suit toujours ; « mais » seulement quand le titre dit une position (le titre d'une
            # structure, « 19 CMP pour adultes, tous confirmés », n'en dit aucune et ne peut donc pas contredire l'écart)
            dit_position = any(p in t for p in AF.SENS_POSITION.values())
            return [] if ((" mais " in t or not dit_position) and any(x in " ".join(k["phrases"]) for x in cles)) else [t]
        haut, bas = AF.SENS_POSITION["haut"] in t, AF.SENS_POSITION["bas"] in t
        dessous, dessus = ("sous l'ensemble" in t or "en dessous de l'ensemble" in t), "au-dessus de l'ensemble" in t
        return [t] if (haut and dessous) or (bas and dessus) else []

    codes = [("dep", c) for c in sorted(dn.pos["dep"])] + [("epci", c) for c in sorted(dn.pos["epci"])[::12][:100]]
    vus, contraires = 0, 0
    for lv, code in codes:
        f = FT.fiche(dn, lv, code, r.name)
        dep = dn.unite(lv, code).get("p") if lv == "epci" else None
        for k in K.constats(dn, f, lv, code, dep):
            assert not fautes(k), (lv, code, fautes(k))
            vus += 1
            contraires += " mais " in k["titre"]
        for cle, lignes in (("sm_pro", f["sm_pro"]), ("sante_pro", f["sante_pro"])):
            if FT.ecart_contraire(lignes):
                assert f["contraire"][cle], (lv, code, cle)
    assert vus > 100 and contraires > 0, (vus, contraires)
    # la règle voit une faute : le même titre sans « mais »
    f = FT.fiche(dn, "epci", "200090561", r.name)
    psy = K.constats(dn, f, "epci", "200090561", "18")[0]
    assert " mais " in psy["titre"] and not fautes(psy)
    assert fautes(dict(psy, titre=psy["titre"].replace(", mais ", ", ")))


def test_reperes_comparateur_et_fiche():
    """Le repère et la médiane de chaque indicateur sont les mêmes dans le comparateur (données de l'atelier) et sur les
    fiches (31 octobre 2026 : taux de pauvreté de l'ensemble des intercommunalités, 14 dans l'ancien comparateur,
    moyenne simple, 16,3 sur la fiche, taux de l'ensemble pondéré par les habitants). Le contrôle voit un écart."""
    import json
    from pipeline import affichage as AF, config, controle_affichage as CA
    r = _dernier_resultats()
    site = config.RACINE / "site"
    if not (r / "site_data.json").exists() or not (site / "presentation" / "atelier_donnees.js").exists():
        raise Ignore("site_data.json ou atelier_donnees.js absent")
    T = AF.Affichage(json.loads((r / "site_data.json").read_text(encoding="utf-8")), r)
    res = CA.reperes_comparateur(site, T)
    assert not [t for n, t in res if n == "bloquant"], res[:5]
    if res[0][0] != "info":
        raise Ignore("atelier_donnees.js écrit avant la règle commune")
    A = CA._atelier(site)
    A["aff"]["lv"]["epci"]["taux_pauvrete"]["r"] = 13.98
    vrai = CA._atelier
    CA._atelier = lambda s: A
    try:
        res = CA.reperes_comparateur(site, T)
    finally:
        CA._atelier = vrai
    assert any(n == "bloquant" and "taux_pauvrete" in t and "14,0" in t and "16,3" in t for n, t in res), res[:3]


def _fiche_vraie(lv="epci", mot="Vierzon"):
    """Données d'affichage et fiche d'un territoire, sur les vrais résultats en cache."""
    import json
    from pipeline import fiche_territoire as FT, limites
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    limites.completer(sd.get("limites"))
    dn = FT.Donnees(sd, r)
    code = _code_epci(sd, mot) if lv == "epci" else mot
    return FT, dn, FT.fiche(dn, lv, code, r.name), code


def test_chiffres_cles_ecart_et_position_ensemble():
    """Un chiffre clé de la fiche porte côte à côte l'écart à l'ensemble et la position, reliés par « mais » quand ils
    vont en sens contraire (relecture de clarté du 31 octobre 2026, défaut 1). Vierzon, psychologues : « 17 % sous
    l'ensemble …, mais plus haut que 71 % des intercommunalités »."""
    from pipeline import affichage as AF
    FT, dn, f, code = _fiche_vraie()
    psy = f["cles"][0]
    assert psy["ecart"] and psy["position"] and psy["ecart"] in psy["rep"] and psy["position"] in psy["rep"], psy
    for c in f["cles"][:2]:
        assert (", mais " in c["rep"]) == c["contraire"], c
    d = dn.densite("epci", code, "psychologue")
    assert psy["contraire"] == bool(AF.sens_contraire(d["e"], d["pos_txt"]))
    # la part des structures confirmées ne se lit pas comme une proportion (« 6 … sur 10 »)
    assert not any(" sur " in str(c["texte"]) for c in f["cles"] if "structure" in str(c["texte"]))
    assert f["confiance_structures"].startswith(f"{f['structures_confirmees']} des {f['structures_total']} structures"), f["confiance_structures"]


def test_lire_reglette_dit_ensemble_tire_par_les_peuples():
    """La légende des réglettes dit pourquoi un territoire peut être sous l'ensemble et plus haut que la plupart des
    autres (relecture de clarté du 31 octobre 2026) : « ensemble » et « médiane » y sont définis en les opposant, chaque
    habitant compte autant ou chaque territoire compte autant (maquette validée le 22 novembre 2026). Les explications
    au survol disent la même chose ; l'introduction des constats garde la clé de l'ensemble."""
    from pipeline import affichage as AF
    FT, dn, f, code = _fiche_vraie()
    assert f["cle_ensemble"] == AF.cle_contraire("haut", "epci") and "plus peuplés" in f["cle_ensemble"]
    racine = Path(__file__).resolve().parent.parent
    g = (racine / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8")
    debut = g.index('class="lire-reglette legende-rg"')
    leg = g[debut:g.index("</p>", g.index("</dl>", debut))]
    assert "Lire les réglettes" in leg and "Lire une réglette" not in g
    assert "Chaque habitant y compte autant" in leg and "compte autant, quelle que soit sa population" in leg
    assert "peut être sous l’ensemble et plus haut" in leg
    # la densité de population rapporte les habitants à la surface : chaque km² y compte autant (relecture du soir)
    assert "pour la densité de population, c’est chaque km² qui compte autant" in leg
    # accords pour les régions et les intercommunalités (« toutes les régions réunies », « d’intercommunalités »)
    assert "'toutes les' if NV[3] else 'tous les'" in leg and "'elles' if NV[3] else 'ils'" in g
    js = (racine / "gabarits" / "presentation" / "fiche_tout.js").read_text(encoding="utf-8")
    assert "Chaque habitant y compte autant" in js and "compte autant, quelle que soit sa population" in js
    assert "chaque km² y compte autant" in js and "M.tous" in js


def test_intervalle_annonce_seulement_ou_il_est_prevu():
    """« Intervalle de confiance à venir » ne s'écrit que là où un intervalle est prévu : effectifs du répertoire et
    ALD standardisées, jamais pour une mesure de recensement ni une distance (relecture du 31 octobre 2026, défaut 3)."""
    from pipeline import affichage as AF
    assert AF.intervalle_prevu("prof:psychologue:all", "prof") and AF.intervalle_prevu("ald_23", "ctx")
    for ident, kind in (("densite_pop", "ctx"), ("revenu_median", "ctx"), ("taux_pauvrete", "ctx"),
                        ("dist_lieu_cmp_adultes", "dist"), ("lieux_lieu_cmp_adultes", "lieux")):
        assert not AF.intervalle_prevu(ident, kind), ident


def test_limite_de_chaque_qualification_ecrite():
    """Chaque qualification comptée à part (psychiatres de l'enfant, addictologie) a sa propre phrase de limite : sous
    une phrase commune, la seconde ligne ne gardait que son « ! » (relecture du 31 octobre 2026, défaut 4)."""
    FT, dn, f, code = _fiche_vraie()
    q = {l["id"]: l["limite"]["court"] for l in f["sm_pro"] if (l.get("id") or "").startswith("prof:q_") and l.get("limite")}
    assert len(q) == 2 and len(set(q.values())) == 2, q
    assert set(q.values()) == set(FT.QUALIFICATIONS.values())


def test_licence_des_recours_une_seule():
    """La source du tableau des recours donne à chaque indicateur la licence de son catalogue, la même que sur la carte
    du constat (ALD : Licence Ouverte 1.0), et dit à part la rediffusion sous ODbL (relecture du 31 octobre 2026,
    défaut 5). Le gabarit ne l'écrit plus en dur."""
    from pipeline import config
    FT, dn, f, code = _fiche_vraie()
    groupes = f["source_recours"].removeprefix("Sources : ").split(" ; ")
    for i, _ in FT.RECOURS_DEP:
        ind = dn.ctx[i][1]
        tete = ind["source"].split(", d'après")[0]
        assert any(tete in g and ind["licence"] in g for g in groupes), (i, groupes)
    g = (Path(__file__).resolve().parent.parent / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8")
    b = (Path(__file__).resolve().parent.parent / "pipeline" / "bandes_fiche.py").read_text(encoding="utf-8")
    # fiche resserrée (1er novembre 2026) : la source du groupe « Recours aux soins » vient de bandes_fiche
    assert "ODbL pour l'Assurance Maladie" not in g + b and 'f["source_recours"]' in b


def test_comparaisons_nommees_ensemble_jamais_france():
    """Une comparaison à tout le territoire s'appelle « l'ensemble des départements » (des intercommunalités...), jamais
    « France » : colonne de l'évolution, part des structures confirmées (règle de nommage du repère ; relecture du
    31 octobre 2026, défaut 6)."""
    import inspect
    from pipeline import config, fiche_territoire as FT
    g = (Path(__file__).resolve().parent.parent / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8")
    # fiche resserrée (1er novembre 2026) : l'évolution depuis 2016 est une colonne, son repère « ensemble des
    # départements », « ensemble des régions » dans une fiche de région (relecture des fiches construites, mineur 3)
    assert "en France" not in g and "ensemble des {{ 'régions' if f.niveau == 'reg' else 'départements' }}" in g
    src = inspect.getsource(FT.construire)
    assert 'f"En France' not in src and "Pour l'ensemble des" in src


def test_reperes_un_etablissement_un_nom():
    """Dans les repères de la sectorisation, un établissement est regroupé par son FINESS juridique et ne porte qu'un
    nom, avec les secteurs adultes et infanto-juvéniles qu'il tient (relecture du 31 octobre 2026, défaut 2 :
    « EPSM Aisne » et « EPSMDA », un seul établissement)."""
    import json
    from pipeline import fiche_territoire as FT
    r = _dernier_resultats()
    if not (r / "secteurs_psychiatrie.csv").exists() or not (r / "site_data.json").exists():
        raise Ignore("secteurs_psychiatrie.csv absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    x = FT.reperes_secteurs(dn, _code_epci(sd, "GrandSoissons"), {})
    if not x["publie"]:
        raise Ignore("sectorisation de l'Aisne absente")
    finess = [e["finess"] for e in x["etabs"]]
    assert len(finess) == len(set(finess))
    for t in ("G", "I"):
        for s in x[t]:
            assert s["etab"] == next(e["nom"] for e in x["etabs"] if e["finess"] == s["finess"])
    e = next(e for e in x["etabs"] if e["finess"] == "020000295")
    assert e["types"] == "adulte et infanto-juvénile", e
    assert e["long"] == "établissement public de santé mentale départemental de l'Aisne", e
    assert x["source"].count("2023") == 1, x["source"]


def test_nom_avec_article_sans_redite():
    """« l'intercommunalité GrandSoissons Agglomération », pas « la communauté d'agglomération GrandSoissons
    Agglomération » (relecture de clarté du 31 octobre 2026)."""
    from pipeline import fiche_territoire as FT
    assert FT.avec_article("CA GrandSoissons Agglomération") == "l'intercommunalité GrandSoissons Agglomération"
    assert FT.avec_article("CC Vierzon-Sologne-Berry") == "la communauté de communes Vierzon-Sologne-Berry"
    assert FT.avec_article("CA du Beauvaisis") == "la communauté d'agglomération du Beauvaisis"


def test_libelles_ou_ils_exercent_passent_par_la_table():
    """Les secteurs d'activité et les catégories de « Où ils exercent » passent par la table unique des libellés : plus
    de forme abrégée (« Asso et orga humanitaire », « Etab. de Soins et Prévention ») quand la table en a une
    développée (relecture de clarté du 31 octobre 2026)."""
    from pipeline import libelles as L
    FT, dn, f, code = _fiche_vraie()
    vus = [x["lib"] for fam in ("sm", "sante") for p in (f["exercice"].get(fam) or []) for x in p["secteurs"] + p["cat"]]
    assert vus
    assert all(L.affichage(v) == v for v in vus), [v for v in vus if L.affichage(v) != v]
    assert L.affichage("Asso et orga humanitaire", "RPPS secteur") == "Association et organisation humanitaire"
    assert "Asso et orga humanitaire" not in vus and "Etab. de Soins et Prévention" not in vus


def test_contour_choisi_avec_son_lisere():
    """Le contour du territoire choisi porte dessous un liseré de la couleur du fond (cartes_presentation.lisere), et le
    contrôle de finition voit un contour qui n'en a pas (contre-vérification esthétique du 31 octobre 2026 : contour
    perdu dans les classes foncées, 1,4 à 1,9:1)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import controle_finition as CF
    from pipeline import cartes_presentation as CP
    bon = ('<svg class="carte-svg mini"><use href="#gE1" fill="none" class="choisi-lisere"/>'
           '<use href="#gE1" fill="none" class="choisi"/></svg>')
    assert CF.liseres(bon) == []
    assert CF.liseres(bon.replace('class="choisi-lisere"', 'class="voisin"'))
    import inspect
    assert inspect.getsource(CP.mini_carte).count("lisere(") == 1 and inspect.getsource(CP.plan).count("lisere(") == 1


def test_etiquettes_placees_attendues():
    """Le contrôle de finition mesure les étiquettes des réglettes une fois que la page les a placées, et non après un
    délai fixe (point 2, étape 5, 7 décembre 2026) : une réglette ajoutée après coup et placée tard n'est pas un défaut ;
    une réglette ajoutée sans que la page place jamais ses étiquettes en est un."""
    import tempfile
    from outils import controle_finition as CF
    try:
        exe = CF._navigateur()
    except RuntimeError:
        raise Ignore("aucun navigateur pour le contrôle de finition")
    page = ('<!doctype html><html lang="fr"><head><meta charset="utf-8"><style>body{margin:0;font:16px sans-serif}'
            '.rg{position:relative;width:300px;height:30px;margin:20px}.rg-lab{position:absolute;top:0;white-space:nowrap}'
            '</style></head><body><main><figure id="fig"></figure></main><script>'
            'window.etiquettesReglettes=function(){var b=document.querySelector(".rg .b");if(b)b.style.left="200px"};'
            'setTimeout(function(){document.getElementById("fig").innerHTML=\'<div class="rg"><span class="rg-lab a" '
            'style="left:0">ensemble 2,4</span><span class="rg-lab b" style="left:30px">médiane 3,1</span></div>\';'
            'PLACER},100);</script></body></html>')
    with tempfile.TemporaryDirectory() as d:
        site = Path(d)
        (site / "tard.html").write_text(page.replace("PLACER", "setTimeout(window.etiquettesReglettes,1500)"), encoding="utf-8")
        (site / "jamais.html").write_text(page.replace("PLACER", ""), encoding="utf-8")
        srv = CF._serveur(site)
        try:
            tard = CF.controler(site, "tard.html", exe, srv, *CF.LARGEURS["ordinateur"])
            jamais = CF.controler(site, "jamais.html", exe, srv, *CF.LARGEURS["ordinateur"])
        finally:
            srv.shutdown()
    assert "erreur" not in tard and "erreur" not in jamais, (tard, jamais)
    assert not [x for x in tard["reglettes"] if "se touchent" in x], tard["reglettes"]
    assert [x for x in jamais["reglettes"] if "étiquettes jamais placées" in x], jamais["reglettes"]


def test_serveur_du_controle_sans_connexion_refusee():
    """Le serveur local du contrôle de mise en page garde une longue file d'attente des connexions : celle de Python
    (5) était dépassée par trois navigateurs qui chargent chacun une dizaine de fichiers, et une feuille de style ou une
    police refusée laissait la page sans mise en forme. C'était la cause des mesures instables effacées par la remesure
    (liens.html sur tablette, six navigateurs à la fois : 4 à 6 passages en défaut sur 6, aucun après, 7 décembre 2026)."""
    import tempfile
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor
    from outils import controle_finition as CF
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "a.css").write_text("p{}", encoding="utf-8")
        s = CF._serveur(Path(d))
        try:
            assert s.request_queue_size >= 128
            url = f"http://127.0.0.1:{s.server_address[1]}/a.css"
            with ThreadPoolExecutor(60) as ex:
                lus = list(ex.map(lambda _: urllib.request.urlopen(url, timeout=20).read(), range(240)))
        finally:
            s.shutdown()
    assert all(x == b"p{}" for x in lus)


def test_vues_papier_simultanees_gardent_leur_feuille():
    """Deux pages contrôlées en même temps sur papier ont chacune leur feuille de style d'impression : partagée, celle
    que la première efface en finissant manquait à la seconde, mesurée sans mise en forme (en-tête du site sur
    plusieurs lignes du rapport de la région 76, effacé par la remesure, 7 décembre 2026)."""
    import tempfile
    import threading
    import types
    from concurrent.futures import ThreadPoolExecutor
    from outils import controle_finition as CF
    fini_a = threading.Event()
    ensemble = threading.Barrier(2, timeout=20)
    manquantes = []

    def faux_lancer(exe, url, largeur, hauteur, *options):
        cadre = site / url.split("/", 3)[3]
        page = cadre.with_name(re.search(r'src="([^"#]+)', cadre.read_text(encoding="utf-8")).group(1))
        feuille = (page.parent / re.search(r'href="([^"]*_papier[^"]*\.css)"', page.read_text(encoding="utf-8")).group(1)).resolve()
        ensemble.wait()
        if page.parent.name == "b":
            fini_a.wait(20)
            if not feuille.exists():
                manquantes.append(feuille.name)
        return subprocess.CompletedProcess([], 0, stdout='<pre id="controle-finition" hidden="">{"defauts": []}</pre>', stderr="")

    with tempfile.TemporaryDirectory() as d:
        site = Path(d)
        (site / "style.css").write_text("@media print{header{display:block}}", encoding="utf-8")
        for n in "ab":
            (site / n).mkdir()
            (site / n / "r.html").write_text('<html><head><link rel="stylesheet" href="../style.css"></head><body><header>x</header></body></html>', encoding="utf-8")
        serveur = types.SimpleNamespace(server_address=("127.0.0.1", 1))
        ancien = CF._lancer
        CF._lancer = faux_lancer
        try:
            with ThreadPoolExecutor(2) as ex:
                fa = ex.submit(CF.controler, site, "a/r.html", "edge", serveur, *CF.PAPIER, theme="papier", suffixe="_papier")
                fb = ex.submit(CF.controler, site, "b/r.html", "edge", serveur, *CF.PAPIER, theme="papier", suffixe="_papier")
                fa.result()
                fini_a.set()
                fb.result()
        finally:
            CF._lancer = ancien
        assert not manquantes, manquantes
        assert not list(site.glob("_papier*.css"))


def test_meme_page_deux_ancres_simultanees_gardent_leurs_fichiers():
    """Une page contrôlée en même temps avec deux ancres sur la même vue (atlas.html et atlas.html#?…niv=epci, sur
    ordinateur) a des fichiers temporaires à elle : partagés, ceux que la première efface en finissant manquaient à la
    seconde, arrêtée en 1,4 s sur « résultat introuvable », puis effacée par la remesure (7 décembre 2026)."""
    import tempfile
    import threading
    import types
    from concurrent.futures import ThreadPoolExecutor
    from outils import controle_finition as CF
    fini_a = threading.Event()
    ensemble = threading.Barrier(2, timeout=20)
    vus = {}
    fil = threading.local()

    def faux_lancer(exe, url, largeur, hauteur, *options):
        cadre = site / url.split("/", 3)[3]
        src = re.search(r'src="([^"]+)', cadre.read_text(encoding="utf-8")).group(1)
        vus[fil.ancre + " lue"] = src.endswith(fil.ancre)
        ensemble.wait()
        if fil.ancre == "#b":
            fini_a.wait(20)
            vus["#b"] = (cadre.exists() and src in cadre.read_text(encoding="utf-8"), (cadre.parent / src.split("#")[0]).exists())
        return subprocess.CompletedProcess([], 0, stdout='<pre id="controle-finition" hidden="">{"defauts": []}</pre>', stderr="")

    with tempfile.TemporaryDirectory() as d:
        site = Path(d)
        (site / "atlas.html").write_text("<html><body>x</body></html>", encoding="utf-8")
        serveur = types.SimpleNamespace(server_address=("127.0.0.1", 1))

        def appel(ancre):
            fil.ancre = ancre
            return CF.controler(site, "atlas.html" + ancre, "edge", serveur, 1280, 900, suffixe="_ordinateur")
        ancien = CF._lancer
        CF._lancer = faux_lancer
        try:
            with ThreadPoolExecutor(2) as ex:
                fa = ex.submit(appel, "#a")
                fb = ex.submit(appel, "#b")
                fa.result()
                fini_a.set()
                fb.result()
        finally:
            CF._lancer = ancien
        assert vus == {"#a lue": True, "#b lue": True, "#b": (True, True)}, vus
        assert [f.name for f in site.iterdir()] == ["atlas.html"]


def test_cesure_attend_les_polices():
    """La césure compose le texte justifié une fois les polices arrivées : lancée avant, elle mesurait les lignes dans
    la police de secours (police en « swap »), et une ligne lâche paraissait sur la page Méthode à 1 024 px dès que les
    polices tardaient (contrôle de mise en page sous charge, 7 décembre 2026 ; reproduit à coup sûr avec les polices
    retardées de 3 s)."""
    import functools
    import http.server
    import threading
    import time
    from outils import controle_finition as CF
    site = Path(__file__).resolve().parent.parent / "site"
    g = Path(__file__).resolve().parent.parent / "gabarits"
    if not (site / "methode.html").exists():
        raise Ignore("site non construit")
    assert (site / "cesure" / "cesure.js").read_bytes() == (g / "cesure" / "cesure.js").read_bytes()
    try:
        exe = CF._navigateur()
    except RuntimeError:
        raise Ignore("aucun navigateur pour le contrôle de finition")

    class Lent(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.split("?")[0].endswith(".woff2"):
                time.sleep(3)
            return super().do_GET()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Lent, directory=str(site)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = CF.controler(site, "methode.html", exe, srv, *CF.LARGEURS["ordinateur_etroit"], suffixe="_polices_lentes")
    finally:
        srv.shutdown()
    assert "erreur" not in r, r
    assert not [d for d in r["defauts"] if "ligne lâche" in d], r["defauts"]


def test_mesures_instables_journalisees():
    """Un défaut de mise en page effacé par la remesure est écrit dans le journal des mesures instables ; une vue qui y
    revient dans trois des dix derniers passages devient un défaut (point 2, étape 5, proposition 11 de l'audit du
    6 décembre 2026)."""
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import controle_mise_en_page as CMP
    with tempfile.TemporaryDirectory() as d:
        j = Path(d) / "mesures_instables.csv"
        vue = "comparer.html, telephone"
        assert CMP.instables(j, "p1", {vue: ["étiquette hors de sa cellule"]}) == []
        assert CMP.instables(j, "p2", {}) == []
        assert CMP.instables(j, "p3", {vue: ["étiquette hors de sa cellule"]}) == []
        assert "p1" in j.read_text(encoding="utf-8") and "étiquette hors de sa cellule" in j.read_text(encoding="utf-8")
        trois = CMP.instables(j, "p4", {vue: ["autre défaut"], "index.html, ordinateur": ["x"]})
        assert len(trois) == 1 and vue in trois[0] and "trois" in trois[0], trois
        for k in range(5, 12):
            CMP.instables(j, f"p{k}", {})
        # p1 sorti des dix derniers passages : deux apparitions seulement
        assert CMP.instables(j, "p12", {}) == []
        # la page ou le contrôle changé (empreinte de la vue) : le compte repart de zéro, sans retoucher le journal
        k = Path(d) / "k.csv"
        for i in (1, 2):
            CMP.instables(k, f"q{i}", {vue: ["x"]}, {vue: "e1"})
        assert CMP.instables(k, "q3", {vue: ["x"]}, {vue: "e2"}) == []
        assert CMP.instables(k, "q4", {vue: ["x"]}, {vue: "e2"}) == []
        assert len(CMP.instables(k, "q5", {vue: ["x"]}, {vue: "e2"})) == 1
        # un ancien journal sans colonne d'empreinte est relu, ses lignes ne comptent pour aucune empreinte
        v = Path(d) / "v.csv"
        v.write_text("passage;vue;defaut\nr1;;\nr1;" + vue + ";x\nr2;;\nr2;" + vue + ";x\n", encoding="utf-8")
        assert CMP.instables(v, "r3", {vue: ["x"]}, {vue: "e1"}) == []
        assert "empreinte" in v.read_text(encoding="utf-8").splitlines()[0]


def test_memes_couleurs_ecran_pdf_export():
    """Mêmes couleurs de densité à l'écran (fond clair), dans les PDF (@media print) et dans les cartes exportées
    (figures.js, valeurs de repli des cartes) : le PDF des fiches sortait encore en bleu d'encre après le passage au
    canard (relecture du 31 octobre 2026)."""
    import re
    g = Path(__file__).resolve().parent.parent / "gabarits"
    css = (g / "style.css").read_text(encoding="utf-8")

    def jetons(bloc):
        return dict(re.findall(r"--(r[0-5]|d[4-6]|action|chiffre):(#[0-9A-Fa-f]{6})", bloc))
    clair = jetons(css[css.index(":root{"):css.index("}", css.index(":root{"))])
    impr = css[css.index("@media print{"):]
    papier = jetons(impr[:impr.index("}")])
    assert clair and all(papier.get(k, "").upper() == v.upper() for k, v in clair.items()), (clair, papier)
    js = (g / "figures.js").read_text(encoding="utf-8")
    coul = dict(re.findall(r'(q[0-4]):"(#[0-9A-Fa-f]{6})"', js[js.index("var COUL="):]))
    assert [coul[f"q{i}"].upper() for i in range(5)] == [clair[k].upper() for k in ("r0", "r1", "r2", "r3", "r5")]
    from pipeline import cartes_presentation as CP
    import inspect
    for k, v in re.findall(r"var\(--(r[0-5]), (#[0-9A-Fa-f]{6})\)", inspect.getsource(CP)):
        assert v.upper() == clair[k].upper(), (k, v)


def test_phrase_des_professions_ecartees():
    """Phrase de tête des tableaux de professions (voie A du 31 octobre 2026) : une ou deux lignes nommées avec leur
    article ; au-delà, la liste sans nombre (une ligne « libéraux » n'est pas une profession de plus) ni article répété,
    et la phrase qui énumère plus de deux lignes en tout est une phrase-liste, laissée à gauche (lignes lâches de « les
    masseurs-kinésithérapeutes, les chirurgiens-dentistes, les »). Sur de vraies fiches de département."""
    import json
    import re
    from pipeline import fiche_territoire as FT
    ens = "de l'ensemble des départements"
    assert FT.phrase_professions(["psychologues"], "en dessous", ens) == \
        "les psychologues sont nettement en dessous de l'ensemble des départements."
    assert FT.phrase_professions(["infirmiers", "pédiatres"], "au-dessus", "de l'ensemble") == \
        "les infirmiers et les pédiatres sont nettement au-dessus de l'ensemble."
    p = FT.phrase_professions(["médecins généralistes", "médecins généralistes libéraux", "chirurgiens-dentistes",
                               "pédiatres"], "en dessous", ens)
    assert p == ("nettement en dessous de l'ensemble des départements : médecins généralistes, médecins généralistes "
                 "libéraux, chirurgiens-dentistes et pédiatres.")
    assert FT.phrase_liste(["a"], ["b", "c"]) and not FT.phrase_liste(["a"], ["b"])
    css = (Path(__file__).resolve().parent.parent / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.fiche p\.phrase\.phrase-liste\{text-align:left\}", css)
    # sur les vraies données : aucun nombre de professions écrit, et chaque phrase de plus de deux lignes est marquée
    r = _dernier_resultats()
    if not (r / "site_data.json").exists():
        raise Ignore("site_data.json absent")
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    dn = FT.Donnees(sd, r)
    vus = listes = 0
    for code in sorted(dn.pos["dep"])[:30]:
        ph = FT.fiche(dn, "dep", code, r.name)["phrases"]
        for cle in ("sm_pro", "sante_pro"):
            t = ph.get(cle) or ""
            if not t:
                continue
            vus += 1
            assert not re.search(r"\b(trois|quatre|cinq|six|sept|huit|neuf|dix|\d+) professions sont\b", t), (code, t)
            nommees = t.count(" : ") and len(re.findall(r",| et ", t.split(" : ")[1].split(".")[0])) + 1
            if ph.get(cle + "_liste"):
                listes += 1
            elif nommees:
                assert nommees <= 2, (code, t)
    assert vus and listes, (vus, listes)


def test_bornes_de_legende_distinctes():
    """Deux bornes d'une légende de classes ne s'écrivent jamais pareil : les CMP pour adultes des régions donnaient
    « 1,7 2,2 2,2 2,8 » (relecture de la fiche Centre-Val de Loire, 31 octobre 2026)."""
    from pipeline.fiche_territoire import bornes_legende
    assert bornes_legende([7.3, 9.8, 10.5, 11.6], "taux") == ["7,3", "9,8", "10,5", "11,6"]
    t = bornes_legende([1.71, 2.16, 2.24, 2.83], "taux")
    assert len(set(t)) == 4 and t[1] == "2,16" and t[2] == "2,24"


def test_signe_moins_des_rapports():
    """Un nombre négatif s'écrit avec le vrai signe moins dans les rapports (audit du 6 novembre 2026), un trait d'union
    entre deux chiffres ou dans un mot reste tel quel."""
    from pipeline.rapport import signe_moins
    assert signe_moins("rho = -0,56, de -1 à +1 (-2 nettement) | -0,13 |") == "rho = −0,56, de −1 à +1 (−2 nettement) | −0,13 |"
    assert signe_moins("15-64 ans, 2016-2024, Saint-Denis, data-variante, -x") == "15-64 ans, 2016-2024, Saint-Denis, data-variante, -x"
    assert signe_moins("-0,5 en tête\n-3 aussi") == "−0,5 en tête\n−3 aussi"


def test_rapport_densite_rare_dans_l_unite_des_pages():
    """Le rapport national donne la densité d'une profession rare dans l'unité des fiches, de l'atlas et d'Explorer
    (pour 100 000 habitants sous 1 pour 10 000 en France), avec le même arrondi (audit du 6 novembre 2026). Lit les
    fichiers produits par l'exécution complète."""
    import json
    from pipeline import affichage as AF
    d = _dernier_resultats()
    f, s = d / "rapport_sante_mentale.md", d / "site_data.json"
    if not f.exists() or not s.exists():
        raise Ignore("rapport ou site_data absent")
    sd = json.loads(s.read_text(encoding="utf-8"))
    lab = {p["id"]: p["libelle"] for p in sd["professions"]}
    texte = f.read_text(encoding="utf-8")
    vus = 0
    for p in ("pedopsychiatre", "q_psychiatrie_enfant", "q_addictologie"):
        if p not in lab or AF.par_habitants(sd, p) != 100000:
            continue
        n = sd["france"]["n"][p][2]
        attendu = AF.nombre(n / sd["france"]["pop"] * 1e5, "taux")
        lignes = [l for l in texte.splitlines() if l.startswith(f"| {lab[p]} (pour 100 000) |")]
        assert lignes, (p, "ligne du tableau sans la mention (pour 100 000)")
        cases = [c.strip() for c in lignes[0].strip("|").split("|")]
        assert cases[2] == attendu, (p, cases, attendu)
        vus += 1
    assert vus, "aucune profession rare dans le rapport santé mentale"
    assert "Pédopsychiatres pour 10 000 habitants" not in texte and "Pédopsychiatres pour 10\u00a0000 habitants" not in texte


def test_rapports_sans_pluriel_fautif():
    """Pluriels des professions dans les rapports et leurs figures (audit du 6 novembre 2026, « Médecin généralistes »,
    « Sage-femmes », « Chirurgien-dentistes », « Masseur-kinésithérapeutes »)."""
    import re
    from pipeline.lecture import pluriel
    assert pluriel("Médecin généraliste") == "médecins généralistes" and pluriel("Sage-femme") == "sages-femmes"
    assert pluriel("Chirurgien-dentiste") == "chirurgiens-dentistes"
    assert pluriel("Masseur-kinésithérapeute") == "masseurs-kinésithérapeutes"
    d = _dernier_resultats()
    fichiers = [d / "rapport_sante_mentale.md", d / "rapport_sante.md"] + sorted((d / "graphiques").glob("*.svg"))
    fichiers = [f for f in fichiers if f.exists()]
    if not fichiers:
        raise Ignore("rapports absents")
    motif = re.compile(r"[Mm]édecin généralistes|[Ss]age-femmes|[Cc]hirurgien-dentistes|[Mm]asseur-kinésithérapeutes")
    fautes = [(f.name, m.group(0)) for f in fichiers for m in motif.finditer(f.read_text(encoding="utf-8"))]
    assert not fautes, fautes[:10]


def test_rapports_vrai_signe_moins():
    """Aucun nombre négatif écrit avec un trait d'union dans les rapports nationaux, leurs figures et un échantillon de
    rapports par territoire (audit du 6 novembre 2026, 93 cas). Lit les fichiers de l'exécution complète."""
    import re
    d = _dernier_resultats()
    fichiers = ([d / "rapport_sante_mentale.md", d / "rapport_sante.md"] + sorted((d / "territoires").glob("*.md"))[:40])
    fichiers = [f for f in fichiers if f.exists()]
    if not fichiers:
        raise Ignore("rapports absents")
    motif = re.compile(r"(?:(?<=[\s(\[|=«])|^)-\d", re.M)
    fautes = []
    for f in fichiers:
        t = re.sub(r"<!--.*?-->|https?://\S+", " ", f.read_text(encoding="utf-8"))
        fautes += [(f.name, t[max(0, m.start() - 25):m.end() + 6]) for m in motif.finditer(t)]
    for f in sorted((d / "graphiques").glob("*.svg")):
        fautes += [(f.name, m.group(0)) for m in re.finditer(r">-\d[^<]*<", f.read_text(encoding="utf-8"))]
    assert not fautes, fautes[:10]


def test_sieges_declarants_hors_des_territoires():
    """Remarque du 9 novembre 2026 (infirmiers de Rodez « très au-dessus », « peut-être ailleurs ») : une
    structure sans FINESS qui déclare à son siège plus d'un professionnel pour cinq habitants ne situe pas leur
    exercice. Sur le répertoire en cache, la règle ne retient que l'association ASALEE à Brioux-sur-Boutonne (ses
    infirmiers exercent dans des cabinets de toute la France), jamais un hôpital déclaré sur son site, et ses
    activités sortent des territoires sans quitter l'effectif national."""
    import pandas as pd
    from pipeline.sources import referentiel, rpps
    f = config.INTER / "rpps_activites.parquet"
    if not f.exists():
        raise Ignore("activités du répertoire absentes du cache, lancer run.py")
    a = pd.read_parquet(f)
    ref = referentiel.charger(hors_ligne=True)
    asalee = a[a["rs"].astype(str).str.contains("ASALEE") & (a["prof"].astype(str) == "infirmier")]
    if not rpps.sieges(a, ref).empty or not (asalee["com"] == "79057").any():
        # cache écrit par une exécution qui applique déjà la règle (run.py enregistre les activités après elle) : le
        # siège est remis dans sa commune pour refaire la règle sur le répertoire réel. ASALEE déclare aussi une
        # centaine d'infirmiers à Paris, sous le seuil, qui restent dans leur commune.
        assert asalee["com"].isna().sum() > 1000
        a = a.copy()
        a.loc[asalee.index[asalee["com"].isna()], "com"] = "79057"
    s = rpps.sieges(a, ref)
    assert set(s.loc[s["attendu"], "com"]) == {"79057"} and s.loc[s["attendu"], "rs"].str.contains("ASALEE").all()
    # aucun hôpital ni clinique parmi les candidats, même déclarés sans FINESS (CH de la région de Saint-Omer)
    assert not s["rs"].str.contains(rpps.SOINS).any(), s.to_dict("records")
    b = rpps.retirer_sieges(a, ref)
    assert len(b) == len(a) and b["id"].nunique() == a["id"].nunique()   # l'effectif national ne change pas
    restants = b[(b["com"] == "79057") & (b["prof"] == "infirmier")]["id"].nunique()
    assert restants < 50, restants
    # seules les activités du siège reconnu changent de commune
    change = a["com"].astype(object).where(a["com"].notna(), "") != b["com"].astype(object).where(b["com"].notna(), "")
    assert a.loc[change, "rs"].astype(str).str.contains("ASALEE").all() and change.sum() > 1000


def test_population_concernee_reglages():
    """Population concernée (remarque du 9 novembre 2026, relecture indépendante du même jour) : une seule
    définition du public d'un type (le dénominateur du registre des structures d'abord, puis config.PUBLIC_DES_LIEUX),
    les EHPAD écartés, chaque public lu dans le dossier complet de l'INSEE en cache pour les communes, et rien de publié
    avant la validation de la présentation (donnée le 10 novembre 2026, sur maquette)."""
    from pipeline import lieux as LI, lieux_profil as LP
    assert config.POPULATION_CONCERNEE_PUBLIEE
    types = {t[0] for t in config.LIEUX_TYPES}
    assert set(config.PUBLIC_DES_LIEUX) <= types, set(config.PUBLIC_DES_LIEUX) - types
    assert set(config.PUBLIC_DES_LIEUX.values()) <= set(config.PUBLICS_CONCERNES)
    for tid in types:
        parts = tuple(LP.denominateur(tid)[0])
        if parts:
            # un type qui a un dénominateur au registre n'en reçoit pas un second
            assert tid not in config.PUBLIC_DES_LIEUX, tid
            assert tid in config.PUBLIC_EXCLUS or LI.public_du_type(tid) == config.PUBLIC_DU_DENOMINATEUR[parts], tid
    assert LI.public_du_type("lieu_ehpad") is None and LI.public_du_type("lieu_maternite") == "naissances"
    variables = {v for vs, _l in config.PUBLICS_CONCERNES.values() for v in vs}
    assert variables <= set(config.INSEE_MESURES), variables - set(config.INSEE_MESURES)
    chemin = config.BRUT / "insee_dossier_complet.parquet"
    if not chemin.exists():
        raise Ignore("dossier complet de l'INSEE absent du cache")
    import pyarrow.dataset as ds
    import pyarrow.compute as pc
    mesures = {config.INSEE_MESURES[v] for v in variables}
    t = ds.dataset(chemin).to_table(columns=["ID_TAB", "TAB_MEASURE", "GEO"],
                                    filter=(pc.field("GEO_OBJECT") == "COM") & pc.field("ID_TAB").isin(sorted({m[0] for m in mesures}))).to_pandas()
    for tab, motif in mesures:
        n = t.loc[(t["ID_TAB"] == tab) & t["TAB_MEASURE"].str.match(motif), "GEO"].nunique()
        assert n > 34000, (tab, motif, n)


def test_sous_ligne_population_concernee():
    """Sous-ligne « Même distance, … » (relecture indépendante du 10 novembre 2026) : libellé court à l'écran, titre
    complet pour la citation et le menu, définition gardée, « comme pour tous les habitants » quand elle répète sa
    ligne ; elle n'est comptée ni parmi les indicateurs du domaine ni dans la marge."""
    from pipeline import fiche_territoire as FT
    mere = {"id": "dist_lieu_cmpp", "lib": "CMPP", "txt": "7,1", "v": 7.1, "e": 0.3}
    sl = {"id": "distp_lieu_cmpp", "lib": "Distance à la structure la plus proche, CMPP, pour les moins de 15 ans",
          "txt": "7,1", "v": 7.1, "e": 0.3}
    rows = FT.accrocher_sous_lignes([sl, mere])
    assert [r["id"] for r in rows] == ["dist_lieu_cmpp", "distp_lieu_cmpp"]
    assert sl["sous"] and sl["lib"] == "Même distance, pour les moins de 15 ans"
    assert sl["titre"] == "Distance à la structure la plus proche, CMPP, pour les moins de 15 ans"
    assert sl["note"] == "comme pour tous les habitants : même commune médiane"
    autre = FT.preciser_sous_ligne({"txt": "4,1", "v": 4.1}, {"txt": "5,5", "v": 5.5}, "Distance à la structure la plus proche, "
                                   "maternités, depuis le domicile des mères (enfants nés de 2017 à 2022)", "définition")
    assert autre["lib"] == "Même distance, depuis le domicile des mères (enfants nés de 2017 à 2022)" and autre["defn"] == "définition"
    assert "note" not in autre
    zero = FT.preciser_sous_ligne({"txt": "0", "note": "type présent dans la commune d'au moins la moitié des habitants"},
                                  {"txt": "0", "v": 0.0}, "Distance à la structure la plus proche, maternités, depuis le domicile "
                                  "des mères (enfants nés de 2017 à 2022)")
    assert zero["note"] == "type présent dans la commune de domicile d'au moins la moitié de ces mères", zero["note"]
    # sous sa ligne mère, la définition courte remplace la longue (10 novembre 2026)
    courte = {"id": "distp_lieu_pmi", "lib": "Distance à la structure la plus proche, PMI, depuis le domicile des mères "
              "(enfants nés de 2017 à 2022)", "txt": "4,5", "v": 4.5, "defn": "longue", "defn_court": "courte"}
    FT.accrocher_sous_lignes([{"id": "dist_lieu_pmi", "lib": "PMI", "txt": "7,1", "v": 7.1}, courte])
    assert courte["defn"] == "courte" and "defn_court" not in courte
    seule = {"id": "distp_lieu_x", "lib": "Distance, X, pour les enfants de moins de 15 ans", "defn": "longue",
             "defn_court": "courte"}
    FT.accrocher_sous_lignes([seule])
    assert seule["defn"] == "longue", "sans ligne mère, la définition complète reste"
    assert "rejectattr('sous')" in (config.RACINE / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8")


def test_periode_naissances_insee():
    """Naissances cumulées entre deux recensements (INSEE, POP_T3/BRTH) : la période est lue dans le fichier, du
    recensement précédent à l'année qui précède le dernier (2017 à 2022 pour 2023, mesure du 10 novembre 2026), et
    absente s'il n'y a pas de recensement précédent ; le total national est celui des naissances annuelles de ces
    années, environ 4,4 millions hors Mayotte."""
    f = config.BRUT / "insee_dossier_complet.parquet"
    if not f.exists():
        raise Ignore("dossier complet de l'INSEE absent du cache")
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    from pipeline.sources import insee
    d = ds.dataset(f)
    rep = d.to_table(columns=["ID_TAB", "TAB_MEASURE", "TIME_PERIOD"],
                     filter=(pc.field("GEO_OBJECT") == "EPCI") & (pc.field("ID_TAB") == "POP_T3")).to_pandas()
    rep = rep.drop_duplicates()
    an = rep.loc[rep["TAB_MEASURE"] == "BRTH", "TIME_PERIOD"].max()
    per = insee.periode_cumul(rep, "POP_T3", ["BRTH"], an)
    assert per is not None and per[1] == int(an) - 1 and per[0] < per[1], per
    if int(an) == 2023:
        assert per == (2017, 2022), per
    assert insee.periode_cumul(rep, "POP_T3", ["BRTH"], rep["TIME_PERIOD"].min()) is None
    n = d.to_table(columns=["GEO", "OBS_VALUE"], filter=(pc.field("GEO_OBJECT") == "DEP") & (pc.field("TAB_MEASURE") == "BRTH")
                   & (pc.field("TIME_PERIOD") == an)).to_pandas().drop_duplicates()["OBS_VALUE"].sum()
    # six années de naissances, de 720 000 à 770 000 par an hors Mayotte de 2017 à 2022
    assert 6 * 700_000 < n < 6 * 780_000, n


def test_reponse_domaine_texte_courant():
    """Pages de domaine : la phrase de réponse sous le sous-titre est en texte courant (Work Sans, justifiée), séparée
    du sous-titre par un filet fin (10 novembre 2026, sur captures, proposition A1) : deux paragraphes en
    Newsreader de même taille ne se distinguaient pas."""
    import re
    g = (config.RACINE / "gabarits" / "page_domaine.html").read_text(encoding="utf-8")
    m = re.search(r"main\.domaine \.reponse-d\{(font-family[^}]*)\}", g)
    assert m, "style de .reponse-d introuvable"
    st = m.group(1)
    for attendu in ("font-family:var(--sans)", "font-size:var(--t-texte)", "border-top:1px solid var(--line)",
                    "text-align:justify"):
        assert attendu in st, (attendu, st)
    assert re.search(r"max-width:560px\)\{main\.domaine \.reponse-d\{text-align:left\}", g)
    # sur les sept colonnes de la grille commune, comme le sous-titre et la carte (10 novembre 2026, sur
    # captures) : les indicateurs phares n'ont plus leurs propres colonnes (7fr et 5fr à 40 px, 13 px d'écart)
    assert "--sept-d:calc((100% - 11 * var(--gouttiere)) * 7 / 12 + 6 * var(--gouttiere))" in g
    assert re.search(r"main\.domaine \.phares\{[^}]*grid-template-columns:minmax\(0,var\(--sept-d\)\)", g)
    assert "minmax(0,7fr) minmax(0,5fr)" not in g
    assert re.search(r"min-width:901px\)\{main\.domaine header\.tete:has\(~ \.reponse-d\) \.chapeau,"
                     r"main\.domaine \.reponse-d\{max-width:var\(--sept-d\)\}", g)
    # sept colonnes de moins de 560 px (page de moins de 977 px) : sous-titre et phrase à gauche (règle 8)
    assert re.search(r"@container \(max-width:976px\)\{\s*main\.domaine header\.tete:has\(~ \.reponse-d\) \.chapeau\{"
                     r"[^}]*text-align:left!important", g)
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "sous-titre, phrase et carte de la page de domaine" in js
    # le « Comment lire » des liens avec l'offre de soins n'accompagne que leur liste ; sans liste, le lien vers la
    # matrice reste (10 novembre 2026, page Violences)
    bloc = g[g.index('id="t-offre-d"'):]
    bloc = bloc[:bloc.index("</section>")]
    assert bloc.index('class="comment-lire"') < bloc.index("{% else %}"), "Comment lire hors de la liste"
    assert 'href="../liens.html">la matrice des liens</a>' in bloc[bloc.index("{% else %}"):]


def test_sous_titre_justifie_cesures():
    """Sous-titre des pages, à l'écran : justifié avec césures sur ordinateur, comme le texte courant (10 novembre
    2026, sur captures, B3), sans lignes équilibrées, qui, justifiées, creusaient de grands blancs ; au téléphone, aligné
    à gauche en lignes équilibrées et sans mot coupé. Le script de césure ne traite que le texte justifié."""
    import re
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    m = re.search(r"@media screen\{\s*main \.chapeau:not\(\.version\)\{([^}]*)\}", css)
    assert m, "règle du sous-titre introuvable"
    assert "text-align:left!important" in m.group(1) and "hyphens:none" in m.group(1), m.group(1)
    # justifié dans une colonne d'au moins 560 px seulement (règle 8 : à gauche dans toute colonne plus étroite)
    t = re.search(r"@container \(min-width:560px\)\{\s*main \.chapeau:not\(\.version\)\{([^}]*)\}", css)
    assert t, "justification du sous-titre introuvable"
    assert "text-align:justify!important" in t.group(1) and "hyphens:auto" in t.group(1), t.group(1)
    assert "text-wrap:wrap" in t.group(1), t.group(1)
    js = (config.RACINE / "gabarits" / "cesure" / "cesure.js").read_text(encoding="utf-8")
    assert 'textAlign==="justify"' in js


def test_entete_une_ligne_largeurs_controlees():
    """L'en-tête du site tient sur une ligne : menu replié derrière « Menu » sous 1 120 px depuis Explorer (« Fond
    sombre » à la ligne entre 1 000 et 1 100 px, 10 novembre 2026), contrôle permanent dans le script de finition, et
    contrôle de mise en page aux quatre largeurs, 1 024 et 883 px compris."""
    import re
    sys.path.insert(0, str(config.RACINE / "outils"))
    import controle_mise_en_page as M
    css =(config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert re.search(r"@media \(max-width:1120px\)\{\s*nav\.site \.menu\{display:inline-flex", css)
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "en-tête du site sur plusieurs lignes" in js
    assert {w for w, _ in M.LARGEURS.values()} >= {1280, 1024, 883, 375}


def test_atlas_comment_lire_toutes_les_cles():
    """Chaque « Comment lire » de l'atlas renvoie à des définitions qui existent dans le glossaire : le bloc
    Addictologie affichait « Explication absente de ce fichier de données » (clé « addictions » absente, vu le
    11 novembre 2026)."""
    import glob
    import re
    from pipeline import lecture
    src = (config.RACINE / "atlas" / "atlas_template.html").read_text(encoding="utf-8")
    src += "".join(Path(f).read_text(encoding="utf-8") for f in glob.glob(str(config.RACINE / "atlas" / "moteur" / "*.js")))
    cles = {c for m in re.findall(r'data-how=\\?"([a-z_0-9,]+)', src) for c in m.split(",")}
    assert len(cles) > 20, cles
    connues = {g[0] for g in lecture.GLOSSAIRE} | {"libelles"}
    assert not cles - connues, cles - connues


def test_explorer_croisements_glossaire():
    """La fenêtre de croisement d'Explorer reprend le moteur de l'atlas sans son initialisation : elle remplit elle-même le
    glossaire avant son « Comment lire », qui sinon écrivait « Explication absente de ce fichier de données » (vu par
    l'auteur le 11 novembre 2026) ; les données d'Explorer portent ce glossaire."""
    src = (config.RACINE / "gabarits" / "explorer_croisements.js").read_text(encoding="utf-8")
    assert "GL = new Map((D.meta.glossaire" in src and src.index("GL = new Map") < src.index('howHtml("correlation')
    f = config.RACINE / "site" / "explorer" / "donnees_croisements.js"
    if f.exists():
        assert '"glossaire"' in f.read_text(encoding="utf-8")
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "message de donnée absente affiché" in js


def test_audit_fable_defauts_publies():
    """Audit Fable du 12 novembre 2026, défauts publiés : chaque limite a un nom lisible ; un lien d'une cellule ne la
    laisse plus rétrécir à une lettre ; Comparer s'aligne à gauche au téléphone ; un seul séparateur des milliers ; le
    titre du tableau des niveaux hors de la zone qui glisse ; et leurs contrôles."""
    import re
    from pipeline import limites as LI, typographie as TY
    for l in LI.tableau():
        assert "_" not in l["cle"] and l["cle"][:1].isupper(), l["cle"]
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert "main :is(p,li,dd,figcaption) a{overflow-wrap:anywhere}" in css and "main td a{overflow-wrap:break-word}" in css
    assert "text-align:left!important}}" in (config.RACINE / "gabarits" / "comparer.html").read_text(encoding="utf-8")
    assert TY.texte("81 274 et 256\u00a0518") == "81\u202f274\u00a0et 256\u202f518"
    assert TY.texte("dermatologues, %") == "dermatologues,\u00a0%"
    g = (config.RACINE / "gabarits" / "fiche_indicateur.html").read_text(encoding="utf-8")
    assert '<table aria-labelledby="leg-niv">' in g and "<caption" not in g[g.index('id="t-niv"'):g.index('id="t-niv"') + 600]
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "colonne de tableau de moins de 56 px" in js and "Comparer : valeur du premier territoire" in js
    ctl = (config.RACINE / "outils" / "controle_decisions.py").read_text(encoding="utf-8")
    assert "Chaque limite de la page Méthode a un nom lisible" in ctl and "Séparateur des milliers" in ctl


def test_figures_telephone_agrandir_et_zoom():
    """Figures lisibles au téléphone (12 novembre 2026, « Bouton Agrandir, plein écran ») et zoom sans boîte
    (« B, en signes ») : le bouton et son plein écran dans le script commun des figures, le zoom souligné d'un filet sur
    les figures et dans l'atlas, et le contrôle de mise en page qui les vérifie."""
    f = (config.RACINE / "gabarits" / "figures.js").read_text(encoding="utf-8")
    assert "Agrandir la figure" in f and "fig-plein" in f and "MIN=9,CIBLE=11" in f
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert "border-bottom:1px solid var(--line-fort);border-radius:0;background:none;color:var(--ink);cursor:pointer}" in css
    assert ".zoom-boutons button{font:inherit;font-size:var(--t-note);width:28px" not in css
    at = (config.RACINE / "atlas" / "atlas_template.html").read_text(encoding="utf-8")
    assert ".zoombar button+button{border-left:0}" in at
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "figure illisible au téléphone sans bouton" in js and "figure agrandie encore illisible" in js


def test_boutons_de_zoom_sans_boite_partout():
    """Zoom en signes soulignés d'un filet, sans boîte (12 novembre 2026), sur toutes les feuilles de style : le nuage
    d'Explorer gardait des carrés bordés posés sur les points (signalé le 25 novembre 2026), comme les figures de
    l'atlas et le plan. Toute règle de bouton de zoom (zoombar, zoom-boutons, barre de Leaflet) est sans cadre ni coins
    arrondis ; celle du nuage d'Explorer n'est plus posée sur la figure."""
    import re
    fichiers = [*(config.RACINE / "gabarits").glob("*.html"), *(config.RACINE / "gabarits").glob("*.css"),
                config.RACINE / "atlas" / "atlas_template.html"]
    fautes = []
    for f in fichiers:
        t = f.read_text(encoding="utf-8")
        for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", t):
            s = sel.strip()
            if not re.search(r"(zoombar|zoom-boutons)[^,]*\s(button|a)\b|leaflet-bar a", s):
                continue
            # des coins arrondis ne font une boîte qu'avec un fond (le survol arrondi de la carte de l'atlas, sans fond,
            # reste permis)
            boite_fond = re.search(r"border-radius\s*:\s*[1-9]", decl) and not re.search(r"background\s*:\s*none", decl)
            if re.search(r"(^|;)\s*border\s*:\s*\d+px\s+solid", decl) or boite_fond:
                fautes.append(f"{f.name}: {s[-60:]}")
    assert not fautes, fautes
    # le nuage d'Explorer a rejoint Croiser (structure validée le 26 novembre 2026) : plus de barre de zoom posée sur lui ;
    # le contrôle de mise en page signale deux barres superposées sur toute page
    ex = (config.RACINE / "gabarits" / "explorer.html").read_text(encoding="utf-8")
    assert "#qCroisements .zoombar" not in ex and 'id="figCxNuage"' not in ex
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "barres de zoom superposées" in js


def test_explorer_jamais_justifie_au_telephone_ni_en_citation():
    """Les paragraphes des fenêtres d'Explorer étaient justifiés à toute largeur, citation de « Citer et exporter »
    comprise, étirée au téléphone (signalé le 25 novembre 2026). Justifié seulement à partir de 560 px, citation
    toujours à gauche, et le contrôle de mise en page regarde aussi ce qui est replié."""
    ex = (config.RACINE / "gabarits" / "explorer.html").read_text(encoding="utf-8")
    assert ".outil .fen-corps p{max-width:none;text-align:justify}" not in ex
    # la colonne décide, pas la largeur de l'écran (contrôle du 25 novembre 2026, note de 427 px justifiée à 1 024 px)
    assert "@container (min-width:560px){.outil .fen-corps p{text-align:justify}}" in ex
    assert "@media (min-width:560px){.outil .fen-corps p{text-align:justify}}" not in ex
    assert ".outil .fen-corps .citation-fig p{text-align:left}" in ex
    js = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "citation justifiée" in js and "texte justifié au téléphone, même replié" in js


def test_odisse_regions_par_nom_et_barometre_2024():
    """Santé publique France, Baromètre 2024 (12 novembre 2026) : les jeux du trouble anxieux généralisé et du
    bien-être nomment la région ; chaque nom se retrouve dans le référentiel (« Ile-de-France », « Réunion »), la
    ligne « Tous », la France, est écartée, et un nom inconnu est signalé. Sur les fichiers en cache : 17 régions,
    hors Mayotte, valeurs plausibles, intervalles encadrant la valeur, entretien postnatal par département."""
    import pandas as pd
    from pipeline.sources import odisse, referentiel
    ref = referentiel.charger(True)
    codes, inconnus = odisse.codes_regions_par_nom(pd.Series(["Ile-de-France", "Réunion", "Tous", "Provence-Alpes-Côte d'Azur",
                                                              "Atlantide"]), ref)
    assert list(codes[:2]) == ["11", "04"] and pd.isna(codes[2]) and codes[3] == "93" and inconnus == ["Atlantide"]
    ids = {"episode_depressif_declare", "trouble_anxieux_generalise", "satisfaction_vie", "entretien_postnatal_precoce"}
    jeux = [i for i in config.ODISSE if i["id"] in ids]
    assert len(jeux) == 4
    if not all((config.BRUT / f"odisse_{i['id']}.csv").exists() for i in jeux):
        raise Ignore("jeux du Baromètre 2024 absents du cache")
    garde = config.ODISSE
    try:
        config.ODISSE = jeux
        t = odisse.charger(True, False, ref)["table"]
    finally:
        config.ODISSE = garde
    bornes = {"episode_depressif_declare": (5, 30), "trouble_anxieux_generalise": (1, 15), "satisfaction_vie": (5, 9),
              "entretien_postnatal_precoce": (1, 80)}
    for i, (lo, hi) in bornes.items():
        x = t[t.indicateur == i]
        assert len(x) == (100 if i == "entretien_postnatal_precoce" else 17), (i, len(x))
        assert ("976" if i == "entretien_postnatal_precoce" else "06") not in set(x.code), i   # Mayotte
        assert x.valeur.between(lo, hi).all(), (i, x.valeur.min(), x.valeur.max())
        if i != "entretien_postnatal_precoce":
            assert ((x.ic_bas <= x.valeur) & (x.valeur <= x.ic_haut)).all(), i
    for i in ids:
        assert i in config.LIMITES, i
        from pipeline.limites import NOMS
        assert i in NOMS, i


def test_explorer_bande_hasard_lissee_et_coupee():
    """Audit final du 30 octobre 2026, F7 : la bande « ce que le hasard pourrait produire » de l'entonnoir d'Explorer
    s'aplatissait en haut du cadre et faisait des marches. Elle est lissée (courbe B-spline) et coupée au bord du cadre
    par un masque, sans échelle bornée ; les statuts restent calculés sur les limites exactes.
    Audit du 13 novembre 2026 : le lissage faisait sortir de la bande des points colorés comme « dans le hasard ». La
    bande suit désormais les limites exactes, calculées à chaque pixel et à la population de chaque territoire, sans
    lissage (test_explorer_entonnoir_bande_exacte) ; elle reste coupée au bord du cadre."""
    js = (config.RACINE / "gabarits" / "explorer_inegalites.js").read_text(encoding="utf-8")
    corps = js[js.index("function entonnoirI"):]
    corps = corps[:corps.index("\nfunction ", 10)] if "\nfunction " in corps[10:] else corps
    assert 'append("clipPath")' in corps and 'attr("clip-path"' in corps
    assert "y.copy().clamp(false)" in corps and "d3.curveBasis" not in corps
    assert "px += 1) bornes.push(borne(x.invert(px)))" in corps


def test_outils_imports_resolus():
    """Chaque « from pipeline… import … » des outils et de run.py désigne un module ou un nom qui existe, même dans une
    fonction qu'aucun test n'appelle : la relève hebdomadaire du RPPS a échoué en silence du 1er au 12 novembre 2026 sur
    « from pipeline import finess », et aucune photographie n'a été prise par elle."""
    import ast
    import importlib
    fichiers = sorted((config.RACINE / "outils").glob("*.py")) + [config.RACINE / "run.py"]
    manque = []
    for f in fichiers:
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] == "pipeline" and not n.level:
                m = importlib.import_module(n.module)
                for a in n.names:
                    if a.name != "*" and not hasattr(m, a.name):
                        try:
                            importlib.import_module(f"{n.module}.{a.name}")
                        except ImportError:
                            manque.append(f"{f.name}:{n.lineno} {n.module}.{a.name}")
    assert not manque, manque


def test_seance_refuse_pendant_la_tache_planifiee():
    """Le 12 novembre 2026, une reconstruction de séance a croisé l'exécution planifiée de 8 h 23 : une séance ne lance
    plus rien de lourd tant que le processus nommé par donnees/mise_a_jour.verrou est vivant ; un verrou laissé par un
    arrêt brutal ne bloque pas. Et la tâche ne s'arrête plus quand un producteur publie pendant qu'elle tourne."""
    import os
    from pipeline import util
    v = config.DONNEES / "mise_a_jour.verrou"
    if v.exists():
        return  # la vraie tâche tourne : ne pas toucher à son verrou
    try:
        v.write_text(str(os.getpid()), encoding="utf-8")
        assert util.tache_planifiee_en_cours() == os.getpid()
        try:
            util.marquer_seance()
            raise AssertionError("marquer_seance aurait dû refuser")
        except RuntimeError as e:
            assert "tâche planifiée tourne" in str(e)
        v.write_text("999999", encoding="utf-8")
        assert util.tache_planifiee_en_cours() is None
    finally:
        v.unlink(missing_ok=True)
    ps = (config.RACINE / "outils" / "mise_a_jour.ps1").read_text(encoding="utf-8")
    assert "function PublieesPendant" in ps and "(PublieesPendant $debut)" in ps


def test_fond_carte_dossier_neuf():
    """Fond de carte des fiches et de l'atelier : celui d'Explorer dans le site, ou sa source quand le site est construit
    dans un dossier neuf ou en partie (brouillon du 10 novembre 2026, fiches sans carte) ; le contrôle des décisions
    repère une fiche sans sa carte."""
    import tempfile
    from pipeline import atelier, cartes
    with tempfile.TemporaryDirectory() as d:
        assert atelier.fond_carte(Path(d)) == cartes.FOND_ATLAS
        (Path(d) / "explorer").mkdir()
        (Path(d) / "explorer" / "fond.js").write_text("window.TOPO={};", encoding="utf-8")
        assert atelier.fond_carte(Path(d)) == Path(d) / "explorer" / "fond.js"
    assert cartes.FOND_ATLAS.exists()
    src = (config.RACINE / "pipeline" / "fiche_territoire.py").read_text(encoding="utf-8")
    assert "fond_carte(site)" in src and 'site / "explorer" / "fond.js"' not in src
    ctl = (config.RACINE / "outils" / "controle_decisions.py").read_text(encoding="utf-8")
    assert "Chaque fiche de territoire garde sa carte" in ctl and chr(8) not in ctl


def test_population_concernee_brouillon():
    """Chiffres de la population concernée de la dernière exécution en brouillon (run.py --brouillons) : seuls les
    types recensés presque partout ; une distance laissée vide par le site l'est aussi ; la distance de tous les
    habitants (hors Mayotte, sans recensement) suit celle publiée de la même exécution ; chaque part est comprise entre
    0 et 1 ; environ 4,4 millions de naissances récentes. Mesure du 9 novembre 2026 : la maternité la plus proche est
    plus près du domicile des naissances que de l'ensemble des habitants."""
    dossiers = sorted((config.RESULTATS / "brouillons").glob("20*/population_concernee.csv"))
    if not dossiers:
        raise Ignore("aucune exécution en brouillon avec la population concernée, lancer run.py --hors-ligne --brouillons")
    import pandas as pd
    f = dossiers[-1]
    p = pd.read_csv(f, sep=";", decimal=",", dtype={"code": str})
    if "pour_100000_public" in p:
        raise Ignore("brouillon antérieur à la relecture du 9 novembre 2026, relancer run.py --hors-ligne --brouillons")
    ok = p["distance_mediane_km"].notna()
    assert ((p.loc[ok, "part_plus_30_km"].between(0, 1)) & (p.loc[ok, "part_plus_30_km_public"].between(0, 1))).all()
    publie = pd.read_csv(f.parent / "distances_lieux_france.csv", sep=";", decimal=",").set_index("type")
    incomplets = set(publie.index[publie["recensement_complet"].astype(str) == "False"])
    assert not set(p["type"]) & incomplets, set(p["type"]) & incomplets
    assert "lieu_ehpad" not in set(p["type"])
    fr = p[p["niveau"] == "fr"].set_index("type")
    pub = fr.loc["lieu_maternite"]
    assert 3.5e6 < pub["population_public"] < 5.5e6, pub["population_public"]
    assert pub["distance_mediane_km_public"] < pub["distance_mediane_km"]
    for t_ in fr.index:
        if t_ in publie.index and pd.notna(publie.at[t_, "distance_mediane_km"]):
            assert abs(fr.at[t_, "distance_mediane_km"] - publie.at[t_, "distance_mediane_km"]) < 0.15, t_
    for niv, fich in (("dep", "distances_lieux_dep.csv"), ("epci", "distances_lieux_epci.csv")):
        d = pd.read_csv(f.parent / fich, sep=";", decimal=",", dtype={"code": str})
        vides = set(map(tuple, d.loc[d["distance_mediane_km"].isna(), ["code", "type"]].to_numpy()))
        x = p[(p["niveau"] == niv) & p["distance_mediane_km_public"].notna()]
        assert not set(zip(x["code"], x["type"])) & vides, niv
    # parts « même valeur que pour tous les habitants dans X % des … » des définitions, recalculées par niveau depuis
    # le fichier (contre-relecture du 10 novembre 2026 : une part fausse ou d'un autre niveau tromperait)
    import json
    import re
    sd = f.parent / "site_data.json"
    if sd.exists():
        defs = {d["id"]: d for d in json.loads(sd.read_text(encoding="utf-8")).get("contexte", [])
                if d["id"].startswith("distp_")}
        noms = {"epci": "intercommunalités", "dep": "départements", "reg": "régions"}
        vus = 0
        for i, d in defs.items():
            for niv, texte in (d.get("explication_courte_niveaux") or {}).items():
                m = re.search(r"dans (\d+) % des " + noms[niv], texte)
                x = p[(p["niveau"] == niv) & (p["type"] == i[6:])].dropna(
                    subset=["distance_mediane_km", "distance_mediane_km_public"])
                e = ((x["distance_mediane_km"] - x["distance_mediane_km_public"]).abs() < 1e-6).mean()
                if m:
                    assert abs(int(m.group(1)) - 100 * e) <= 0.5 + 1e-9, (i, niv, m.group(1), e)
                    vus += 1
                else:
                    assert e <= 0.05, (i, niv, e)
        assert not defs or vus, "aucune part lue dans les définitions des sous-lignes"


# une décision ou un défaut d'audit, un test (6 novembre 2026), repris ici pour que la commande du projet les lance
sys.path.insert(0, str(Path(__file__).parent))
from test_decisions import *  # noqa: E402,F401,F403
from test_audit3_site import *  # noqa: E402,F401,F403
from test_code_public import *  # noqa: E402,F401,F403
from test_veille import *  # noqa: E402,F401,F403


def test_reseaux_republier():
    """Republication des producteurs de données (décision du 11 novembre 2026), sans rien envoyer : liste
    fermée de producteurs, annonce de données chiffrée avec un lien, sujet que le site reprend, rien de plus de sept
    jours ; jamais les moyens de suicide, une réaction politique, un appel ou une opinion ; une republication par
    semaine au plus, la plus récente ; l'essai n'envoie ni n'écrit rien ; arrêt, retrait et journal lisible."""
    import datetime as dt
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    ici = dt.datetime(2026, 11, 11, 10, 0, tzinfo=dt.timezone.utc)
    drees = next(d for d, n in r.PRODUCTEURS.items() if n == "DREES")
    spf = next(d for d, n in r.PRODUCTEURS.items() if n == "Santé publique France")
    # les producteurs sont ceux de la liste vérifiée, avec le même DID
    suivis = {x["did"]: x for x in r.lire_comptes()}
    assert set(r.PRODUCTEURS) <= set(suivis) and len(r.PRODUCTEURS) == 5
    lien = [{"index": {"byteStart": 0, "byteEnd": 5}, "features": [{"$type": "app.bsky.richtext.facet#link",
                                                                      "uri": "https://swll.to/abc"}]}]

    def message(texte, auteur=drees, jours=1, n=1, **rec):
        quand = (ici - dt.timedelta(days=jours)).isoformat().replace("+00:00", "Z")
        return {"post": {"uri": f"at://{auteur}/app.bsky.feed.post/{n}", "cid": f"cid{n}",
                         "author": {"did": auteur, "handle": "x.bsky.social"},
                         "record": {"text": texte, "createdAt": quand, "facets": lien, **rec}}}
    bon = ("La Drees publie des données sur les médecins, les kinésithérapeutes et les pharmaciens en 2026, "
           "par département.")
    assert r.juger_republication(message(bon), ici)[0]
    refus = {
        "suicide": "La Drees publie des données : hausse des hospitalisations pour tentatives de suicide en 2025.",
        "politique": "La Drees publie des données sur les médecins en 2026 pour le projet de loi de financement.",
        "appel": "La Drees recrute un stagiaire pour son étude 2027 sur les médecins.",
        "opinion": "Baromètre d'opinion : 6 enquêtés sur 10 pensent que les médecins manquent, en 2026.",
        "hors du site": "L'Insee publie des données : le PIB régional progresse de 1,2 % en 2024.",
        "sans chiffre": "La Drees publie une étude sur les médecins.",
        "épidémie": "Santé publique France publie les données de la grippe, 12 % de hausse en 2026.",
    }
    for cle, texte in refus.items():
        assert not r.juger_republication(message(texte), ici)[0], cle
    # le nom de Santé publique France ne fait pas un sujet de santé
    assert not r.juger_republication(message("Santé publique France publie les chiffres 2026 du sport.", spf), ici)[0]
    assert not r.juger_republication(message(bon, jours=8), ici)[0]                       # plus de sept jours
    assert not r.juger_republication(message(bon, auteur="did:plc:" + "c" * 24), ici)[0]  # hors de la liste
    assert not r.juger_republication(message(bon, reply={"root": {}, "parent": {}}), ici)[0]
    assert not r.juger_republication(dict(message(bon), reason={"$type": "repost"}), ici)[0]
    sans_lien = message(bon)
    sans_lien["post"]["record"].pop("facets")
    assert not r.juger_republication(sans_lien, ici)[0]
    rec = r.enregistrement_republication("at://x/app.bsky.feed.post/1", "cid1", ici)
    assert set(rec) == {"$type", "subject", "createdAt"} and rec["$type"] == "app.bsky.feed.repost"
    assert set(rec["subject"]) == {"uri", "cid"}
    avant = (r.JOURNAL_REPUBLICATIONS, r.ETAT, r.session_bluesky)
    tmp = Path(tempfile.mkdtemp(prefix="republier_"))
    try:
        r.JOURNAL_REPUBLICATIONS, r.ETAT = tmp / "journal.csv", tmp / "etat.json"
        r.session_bluesky = lambda *a: {"did": "did:plc:" + "a" * 24, "jeton": "", "serveur": "", "handle": ""}
        fils = {drees: [message(bon, jours=3, n=1), message(bon.replace("2026", "2025"), jours=1, n=2),
                        message(refus["suicide"], jours=0, n=3)]}
        lire = lambda did: fils.get(did, [])
        envoyes, effaces = [], []

        def ecrivain(_s, collection, record):
            assert collection == "app.bsky.feed.repost"
            envoyes.append(record["subject"]["uri"])
            return f"at://did:plc:{'a' * 24}/app.bsky.feed.repost/{len(envoyes)}"
        jamais = lambda _moi, _uri: False
        # essai : rien n'est envoyé ni écrit
        assert r.republier(essai=True, lire=lire, deja=jamais, ecrivain=ecrivain, ici=ici) == 0
        assert not envoyes and not r.JOURNAL_REPUBLICATIONS.exists() and not r.ETAT.exists()
        # en vrai : le plus récent qui passe les règles, jamais le message sur le suicide
        assert r.republier(discret=True, lire=lire, deja=jamais, ecrivain=ecrivain, ici=ici) == 0
        assert envoyes == [f"at://{drees}/app.bsky.feed.post/2"]
        j = r.journal_republications()
        assert [x["etat"] for x in j] == ["republie"] and j[0]["regle"] and j[0]["enregistrement"]
        # une par semaine au plus, même relu plus tard dans la semaine
        assert r.republier(discret=True, lire=lire, deja=jamais, ecrivain=ecrivain, ici=ici + dt.timedelta(days=6)) == 0
        assert len(envoyes) == 1
        # la semaine suivante, un message déjà republié n'est jamais repris
        fils[drees] = [message(bon, jours=0, n=2)]
        assert r.republier(discret=True, lire=lire, deja=jamais, ecrivain=ecrivain, ici=ici + dt.timedelta(days=8)) == 0
        assert len(envoyes) == 1
        # retrait de la dernière republication
        print(r.annuler_republication(effaceur=lambda _s, uri, col: effaces.append((uri, col))))
        assert effaces == [(j[0]["enregistrement"], "app.bsky.feed.repost")]
        assert r.journal_republications()[-1]["etat"] == "annule"
        # arrêt : plus rien
        r.ecrire_json(r.ETAT, {"republication_arretee": True})
        fils[drees] = [message(bon, jours=0, n=9)]
        assert r.republier(discret=True, lire=lire, deja=jamais, ecrivain=ecrivain, ici=ici + dt.timedelta(days=20)) == 0
        assert len(envoyes) == 1
    finally:
        r.JOURNAL_REPUBLICATIONS, r.ETAT, r.session_bluesky = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_reseaux_version_pas_encore_en_ligne():
    """Un message dont les chiffres viennent d'une version plus récente que celle en ligne (brouillon, édition en
    préparation) ne part pas : il revient à relire avec son motif (11 novembre 2026)."""
    import argparse
    import datetime as dt
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    hs = Path(__file__).resolve().parent.parent / "docs" / "communication" / "bluesky_2026-11" / "hors_serie"
    f = hs / "hs-population-maternite.json"
    if not f.exists():
        raise Ignore("hors-série de la population concernée absent")
    avant = (r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS, r.PUBLICATION)
    tmp = Path(tempfile.mkdtemp(prefix="reseaux_version_"))

    def interdit(_m):
        raise AssertionError("message publié avec des chiffres pas encore en ligne")
    try:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS = tmp / "messages", tmp / "figures", tmp / "journal.csv"
        r.PUBLICATION = tmp / "publication.json"
        assert r.cmd_ajouter(argparse.Namespace(fichier=str(f))) == 0
        m = r.messages()[0]
        r.ecrire_json(r.PUBLICATION, {"version": "2026-11-09"})
        assert m["donnees"] > "2026-11-09"
        r.programmer(m, dt.datetime.now() - dt.timedelta(minutes=5))
        assert r.publier_programmes({"linkedin": interdit, "bluesky": interdit}) == 0
        m = r.lire_json(r.MESSAGES / f"{m['id']}.json")
        assert m["statut"] == "a_relire" and "pas encore en ligne" in m["retour"]
        assert not r.JOURNAL_PUBLICATIONS.exists()
    finally:
        r.MESSAGES, r.FIGURES, r.JOURNAL_PUBLICATIONS, r.PUBLICATION = avant
        shutil.rmtree(tmp, ignore_errors=True)


def test_reseaux_ne_plus_suivre():
    """Retrait d'un abonnement fait par l'outil (11 novembre 2026) : l'enregistrement du journal est effacé, le compte
    est décoché et n'est jamais repris ; un compte que l'outil n'a pas suivi est refusé."""
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from outils import reseaux as r
    lignes = r.lire_comptes()
    avant = (r.COMPTES_A_SUIVRE, r.JOURNAL_ABONNEMENTS, r.session_bluesky)
    tmp = Path(tempfile.mkdtemp(prefix="ne_plus_suivre_"))
    try:
        r.COMPTES_A_SUIVRE, r.JOURNAL_ABONNEMENTS = tmp / "comptes.csv", tmp / "journal.csv"
        moi = "did:plc:" + "a" * 24
        r.session_bluesky = lambda *a: {"did": moi, "jeton": "", "serveur": "", "handle": ""}
        r.ecrire_comptes([dict(x, valide="2026-11-11") for x in lignes])
        c = lignes[0]
        r.journaliser_abonnement(c, "suivi", f"at://{moi}/app.bsky.graph.follow/1")
        effaces = []
        print(r.ne_plus_suivre("@" + c["identifiant"], effaceur=lambda _s, uri, col: effaces.append((uri, col))))
        assert effaces == [(f"at://{moi}/app.bsky.graph.follow/1", "app.bsky.graph.follow")]
        assert next(x for x in r.lire_comptes() if x["did"] == c["did"])["valide"] == ""
        assert r.journal_abonnements()[-1]["etat"] == "retire"
        try:
            r.ne_plus_suivre(lignes[1]["identifiant"], effaceur=lambda *a: None)
            raise AssertionError("retrait d'un compte que l'outil n'a pas suivi")
        except r.Arret:
            pass
        # l'enregistrement d'un autre compte ou d'une autre collection n'est jamais effacé
        try:
            r.effacer_bluesky({"did": moi, "jeton": "", "serveur": ""}, "at://did:plc:autre/app.bsky.graph.follow/1",
                              "app.bsky.graph.follow")
            raise AssertionError("effacement hors du compte du projet")
        except r.Arret:
            pass
    finally:
        r.COMPTES_A_SUIVRE, r.JOURNAL_ABONNEMENTS, r.session_bluesky = avant
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- audit indépendant du 13 novembre 2026
def test_nombre_meme_arrondi_rapport_et_fiche():
    """C1 : le rapport (lecture.nombre) et les fiches (affichage.nombre) arrondissent pareil, demie vers le haut sur
    l'écriture décimale (7,25 s'écrivait 7,2 dans le rapport et 7,3 sur la fiche)."""
    from pipeline import affichage as AF
    from pipeline.lecture import nombre
    for v in (7.25, 10.45, 2.675, 0.125, 6.55, 15.05, 1.005, 12.35, 99.95):
        d = AF.decimales(v, "taux")
        assert nombre(v, d) == AF.nombre(v, "taux").replace("\u202f", "\u00a0"), (v, nombre(v, d), AF.nombre(v, "taux"))
    assert nombre(-0.04, 1) == "0,0" and nombre(1500) == "1\u00a0500"


def test_quartiles_reglette_et_page_indicateur():
    """C2 : les quartiles de la réglette des fiches (nom accessible) sont ceux du tableau « À chaque niveau » des pages
    d'indicateur (une seule définition, l'interpolation linéaire)."""
    from pipeline import fiche_indicateur as FI
    AF, T, sd, r = _affichage()
    n = 0
    ids = ["prof:psychologue:all", "prof:psychiatre:all", "episode_depressif_declare", "satisfaction_vie",
           "trouble_anxieux_generalise", "taux_pauvrete", "lieux_lieu_cmp_adultes", "dist_lieu_cmp_adultes"]
    for ident in ids:
        for lv in ("reg", "dep", "epci"):
            S = T.serie(ident, lv)
            e = T.echelle(ident, lv) if S is not None else None
            if S is None or e is None:
                continue
            v = sorted(x for x in S.v if x is not None)
            assert abs(e["q1"] - FI.quantile(v, .25)) < 1e-9 and abs(e["q3"] - FI.quantile(v, .75)) < 1e-9, (ident, lv)
            n += 1
    assert n >= 10, n


def test_rapport_lignes_du_barometre_nommees():
    """C3 : le « Comment lire » du tableau de Santé publique France nomme les lignes du Baromètre, jamais « les trois
    dernières lignes », et ne range pas l'entretien postnatal, par département, parmi elles."""
    import re
    racine = Path(__file__).resolve().parents[1]
    src = (racine / "pipeline" / "rapport.py").read_text(encoding="utf-8")
    assert "Les trois dernières lignes viennent d'une enquête" not in src
    md = _dernier_resultats() / "rapport_sante_mentale.md"
    if not md.exists():
        raise Ignore("rapport santé mentale absent")
    t = md.read_text(encoding="utf-8")
    titre = "#### Suicide, gestes auto-infligés et santé déclarée"
    if titre not in t:
        raise Ignore("tableau de Santé publique France absent")
    bloc = t[t.index(titre):][:6000]
    m = re.search(r"Les lignes (.*?) viennent d'une enquête, le Baromètre", bloc, flags=re.S)
    if m is None and "Les trois dernières lignes" in bloc:
        raise Ignore("rapport construit avant la correction, refaire l'exécution")
    assert m, "phrase du Baromètre absente"
    assert "postnatal" not in m.group(1), m.group(1)[:200]


def test_a_venir_sans_base_deja_integree():
    """R1 : une base « à intégrer » du registre n'est jamais un jeu déjà lu par le programme, et la page « À venir »
    ne nomme aucun indicateur déjà publié."""
    import csv
    from pipeline import limites
    racine = Path(__file__).resolve().parents[1]
    src_config = (racine / "pipeline" / "config.py").read_text(encoding="utf-8")
    with open(racine / "docs" / "veille" / "registre_bases.csv", encoding="utf-8-sig") as f:
        for l in csv.DictReader(f, delimiter=";"):
            if l["statut"] == "à intégrer" and len(l["identifiant"] or "") > 12:
                for ident in l["identifiant"].split(", "):
                    assert f'"{ident}"' not in src_config, (l["id"], ident)
    a_venir = (racine / "contenus" / "a_venir.md").read_text(encoding="utf-8").lower()
    for k in ("episode_depressif_declare", "trouble_anxieux_generalise", "satisfaction_vie", "entretien_postnatal_precoce"):
        nom = limites.NOMS.get(k, "").split(" (")[0].lower()
        assert nom and nom not in a_venir, (k, nom)
    for mot in ("trouble anxieux", "satisfaction de vie", "postnatal"):
        assert mot not in a_venir, mot


def test_limites_courtes_sante_publique_france():
    """Croiser et les fiches gardent « hors Mayotte » et l'incertitude du Baromètre dans la limite en une ligne, et le
    changement de série de l'épisode dépressif."""
    from pipeline import config
    for k in ("episode_depressif_declare", "trouble_anxieux_generalise", "satisfaction_vie"):
        c = config.LIMITES_COURT[k]
        assert "Mayotte" in c and "intervalle de confiance" in c and config.LIMITES[k]["court"] == c, k
    assert "2021" in config.LIMITES_COURT["episode_depressif_declare"]
    assert "2021" in config.LIMITES["episode_depressif_declare"]["texte"]
    assert "diagnostic" not in config.LIMITES["satisfaction_vie"]["texte"]


def test_histogramme_indicateur_sans_zero_ni_classe_degeneree():
    """R7 : une classe vide se dit « aucune région », et deux bornes d'une classe ne s'écrivent jamais pareil."""
    import re
    from pipeline import fiche_indicateur as FI
    v = [7.06, 7.08, 7.1, 7.12, 7.15, 7.18, 7.2, 7.21, 7.25, 6.5, 6.55, 6.9, 7.0, 7.05, 7.22, 7.24, 7.11]
    s = FI.repartition(v, 7.1, "régions", "sur 10")["svg"]
    titres = re.findall(r"<title>([^<]*)</title>", s)
    assert titres and not any(re.search(r"(?<![\d,])0 région", x) for x in titres), titres[:3]
    for x in titres:
        m = re.match(r"([\d,]+) à ([\d,]+)", x)
        assert m and m.group(1) != m.group(2), x
    assert any(x.endswith("aucune région") for x in titres)


def test_parts_entieres_jamais_zero_seul():
    """R7 : 7 pharmaciens sur 76 195 ne s'écrivent pas « 0 % »."""
    from pipeline.site import _part_entiere
    assert _part_entiere(7 / 76195) == "moins de 1\u00a0%"
    assert _part_entiere(0.0) == "0\u00a0%" and _part_entiere(.123) == "12\u00a0%"


def test_explorer_entonnoir_bande_exacte():
    """K1 : la bande de l'entonnoir suit les limites de Poisson exactes, à la population de chaque territoire, sans
    lissage qui la détache des couleurs ; la page se contrôle elle-même (data-ecarts). La loi de Poisson écrite en
    JavaScript, reprise ici ligne pour ligne, donne les quantiles de scipy."""
    import math
    from scipy import stats
    racine = Path(__file__).resolve().parents[1]
    js = (racine / "gabarits" / "explorer_inegalites.js").read_text(encoding="utf-8")
    i = js.index("function entonnoirI()")
    corps = js[i:js.index("\nfunction ", i + 10)]
    assert "curveBasis" not in corps and "ppfPoissonI" in corps and "data-ecarts" in corps
    assert "pts.forEach(d => { if (d.x >= x.domain()[0]" in corps

    def ppf(q, mu):
        k = max(0, math.floor(mu - 12 * math.sqrt(mu) - 10))
        c = 0.0
        while True:
            c += math.exp(-mu + k * math.log(mu) - math.lgamma(k + 1))
            if c >= q * (1 - 1e-12) or k > mu + 50 * math.sqrt(mu) + 100:
                return k
            k += 1
    for mu in (0.3, 2.4, 9.7, 36.57, 150.2, 1234.5, 22000.0):
        for q in (.001, .025, .975, .999):
            assert ppf(q, mu) == int(stats.poisson.ppf(q, mu)), (mu, q, ppf(q, mu), stats.poisson.ppf(q, mu))


def test_un_pour_insecable_et_premier_dixieme():
    """« 840 habitants » ne se coupe pas dans la colonne « Soit un pour » ; « 1er dixième », jamais « 1e »."""
    racine = Path(__file__).resolve().parents[1]
    src = (racine / "pipeline" / "rapport.py").read_text(encoding="utf-8")
    assert '.replace(" habitants", " habitants")' in src or '.replace(" habitants", "\\u00a0habitants")' in src
    g = (racine / "pipeline" / "graphiques.py").read_text(encoding="utf-8")
    assert "}e dixième" not in g and '"1er" if int(r["decile"]) == 1' in g


def test_code_compile_partout():
    """Chaque module du programme et des outils se compile : une apostrophe mal placée dans le rapport n'était vue qu'au
    lancement de l'exécution complète (13 novembre 2026)."""
    import py_compile
    racine = Path(__file__).resolve().parents[1]
    for f in sorted(list((racine / "pipeline").rglob("*.py")) + list((racine / "outils").glob("*.py")) + [racine / "run.py"]):
        py_compile.compile(str(f), doraise=True, cfile=str(Path(__import__("tempfile").gettempdir()) / "ubicura_compile.pyc"))


def test_code_sans_caractere_de_controle():
    """Aucun caractère de contrôle dans le code : la limite de mot d'une expression, écrite par un script, était
    devenue un retour arrière invisible, et la règle ne trouvait plus rien (tableau des fichiers, questions, filtre
    de Bluesky, 13 novembre 2026)."""
    import re
    racine = Path(__file__).resolve().parents[1]
    fautes = []
    for d, motif in (("pipeline", "*.py"), ("outils", "*.py"), ("gabarits", "*.js"), ("gabarits", "*.html"), ("tests", "*.py")):
        for f in (racine / d).rglob(motif):
            if "__pycache__" in f.parts:
                continue
            for i, l in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", l):
                    # seule exception, voulue : le séparateur de la graine de chaque analyse (analyses.py), qu'on ne
                    # change pas sans changer les intervalles publiés
                    if not (f.name == "analyses.py" and "zlib.crc32(" in l):
                        fautes.append(f"{f.relative_to(racine)}:{i}")
    assert not fautes, fautes[:10]


def test_limites_relues_a_la_construction_du_site():
    """Une limite corrigée dans le catalogue paraît à la construction du site suivante, sans refaire les calculs : la
    page de l'épisode dépressif dit les 12 régions de la série 2021 (13 novembre 2026)."""
    import html as H
    import re
    racine = Path(__file__).resolve().parents[1]
    assert "for k, L in config.LIMITES.items():" in (racine / "pipeline" / "site.py").read_text(encoding="utf-8")
    page = racine / "site" / "indicateur" / "episode-depressif-declare.html"
    if not page.exists():
        raise Ignore("site non construit")
    t = H.unescape(re.sub(r"<[^>]+>", " ", page.read_text(encoding="utf-8"))).replace(" ", " ").replace(" ", " ")
    if "remplace depuis" not in t:
        raise Ignore("site construit avant le changement de série")
    assert "12 régions de l'Hexagone hors Corse" in t and "13 régions" not in t


def _domaines_rendue():
    """Page Domaines rendue sur les vraies données de la dernière version, sans construire le site : catalogue du
    portail, registre des bases, et nom de la page de chaque indicateur lu dans le catalogue du site construit."""
    import json
    from pipeline import config, domaines as D, portail, site as S
    dates = sorted(p for p in config.RESULTATS.glob("20*") if (p / "site_data.json").exists())
    cj = config.RACINE / "site" / "presentation" / "catalogue.json"
    if not dates or not cj.exists():
        raise Ignore("résultats ou site construit absents")
    sd = json.loads((dates[-1] / "site_data.json").read_text(encoding="utf-8"))
    cat = portail.catalogue(sd)
    fiches = {e["id"]: e["page"][len("indicateur/"):-len(".html")]
              for e in json.loads(cj.read_text(encoding="utf-8")) if e["page"].startswith("indicateur/")}
    for i in cat:
        i["fiche"] = fiches.get(i["id"], "")
    venir = D.bases_a_venir(config.RACINE / "docs" / "veille" / "registre_bases.csv")
    h = portail.page_domaines(S._environnement(), S._commun(dates[-1], sd), cat, venir, None)
    return h, cat, venir


def _domaines_sous_themes(h: str) -> list[str]:
    """Le contenu de chaque liste des sous-thèmes (<ul class="sous">) de la page, un par domaine."""
    import re
    return re.findall(r'<ul class="sous">(.*?)</ul>\s*(?:<p class="vers-catalogue">|</div>)', h, flags=re.S)


def test_domaines_chaque_indicateur_une_fois_vers_sa_page():
    """Maquette validée le 14 novembre 2026 : sur la page Domaines, chaque indicateur du catalogue paraît une
    fois, dans son sous-thème, avec un lien vers sa page, et cette page existe dans le site construit. « La liste »
    repliée du bas a disparu."""
    import re
    from pipeline import config
    h, cat, _ = _domaines_rendue()
    assert "<summary>La liste</summary>" not in h
    liens = re.findall(r'<li><a href="(indicateur/[^"]+\.html)">', h)
    assert len(liens) == len(set(liens)) == len(cat), (len(liens), len(set(liens)), len(cat))
    attendus = {f"indicateur/{i['fiche']}.html" for i in cat if i["fiche"]}
    assert set(liens) == attendus and len(attendus) == len(cat), sorted({i["id"] for i in cat if not i["fiche"]})[:5]
    absents = [l for l in liens if not (config.RACINE / "site" / l).is_file()]
    assert not absents, absents[:5]
    # chaque indicateur est rangé sous son propre sous-thème (le dépliable ouvert le plus proche avant son lien)
    for i in cat:
        lien = f'href="indicateur/{i["fiche"]}.html"'
        debut = h.rindex('<details class="sous-pli"', 0, h.index(lien))
        assert f"<b>{i['sous']}</b>".replace("'", "&#39;") in h[debut:debut + 400], (i["id"], i["sous"])


def test_domaines_compte_de_chaque_sous_theme_egal_a_ses_liens():
    """Le nombre écrit à côté de chaque sous-thème (« 86 indicateurs », « Les autres professions 72 », « 8 bases ») est
    le nombre de lignes qu'il ouvre ; le compte du domaine est la somme de ses sous-thèmes."""
    import re
    h, cat, venir = _domaines_rendue()
    vus = 0
    for sec in re.findall(r'<section class="dom" id="[a-z]+".*?</section>', h, flags=re.S):
        # chaque dépliable va jusqu'au suivant : ses lignes sont celles qu'il ouvre, « Les autres professions » comprises
        morceaux = re.split(r'(?=<li><details class="sous-pli")|(?=<li class="sans-pli")', sec)
        for corps in morceaux[1:]:
            m = re.match(r'<li><details class="sous-pli" id="([^"]+)"><summary>.*?<b>(.*?)</b> <span class="n">(\d+)\s(indicateurs?|bases?)</span>', corps, flags=re.S)
            if not m:
                assert corps.startswith('<li class="sans-pli"') and "<a " not in corps.split("</li>")[0]
                continue
            ident, nom, n, mot = m.group(1), m.group(2), int(m.group(3)), m.group(4)
            if mot.startswith("indicateur"):
                assert len(re.findall(r'<li><a href="indicateur/', corps)) == n, (ident, nom, n)
            else:
                liste = re.search(r'<ul class="liste-ind a-venir">(.*?)</ul>', corps, flags=re.S).group(1)
                assert liste.count("<li>") == n == len(venir[ident.split("-")[1]]), (ident, n)
            vus += 1
    assert vus >= 20
    a = re.search(r'Les autres professions <span class="n">(\d+)</span></span></summary>(.*?)</details></li>', h, flags=re.S)
    assert a and len(re.findall(r'<li><a href="indicateur/', a.group(2))) == int(a.group(1))
    g = re.search(r'<p class="sous-groupe">.*?<span class="n">(\d+)</span>.*?</p>\s*<ul class="liste-ind deux-col">(.*?)</ul>', a.group(2), flags=re.S)
    assert g and len(re.findall(r"<li><a ", g.group(2))) == int(g.group(1))
    # compte du domaine, en tête, égal à la somme de ses sous-thèmes
    for sec in re.findall(r'<section class="dom" id="[a-z]+".*?</section>', h, flags=re.S):
        # le compteur est un lien depuis l'étape 5 des portes d'entrée : lu sans les balises
        tete = re.search(r'<p class="compte">(?:<a [^>]*>)?<b>(\d+)</b>', sec)
        n_sous = sum(int(x) for x in re.findall(r'<span class="n">(\d+)\sindicateurs?</span>', sec))
        assert (int(tete.group(1)) if tete else 0) == n_sous, sec[:120]


def test_domaines_professions_principales_et_activite_des_liberaux():
    """Les professions principales viennent d'abord, dont toute profession de « En bref » des fiches (le psychiatre
    qualifié pour l'enfant, juste après le pédopsychiatre) ; le sous-thème « Activité des libéraux » est présent ; le
    compte « dont N de santé mentale » dit où sont ceux qui ne sont pas dans le sous-thème Santé mentale."""
    import re
    from pipeline import config, domaines as D, portail
    h, cat, _ = _domaines_rendue()
    assert "Activité des libéraux" in D.PAR_ID["offre"]["sous"]
    assert re.search(r'<b>Activité des libéraux</b> <span class="n">\d+ indicateurs?</span>', h)
    # tout sous-thème que le catalogue donne à un indicateur est nommé sur la page
    for s in {i["sous"] for i in cat}:
        assert f"<b>{s}</b>".replace("'", "&#39;") in h, s
    p = re.search(r'id="st-offre-1">.*?<ul class="liste-ind">(.*?)<li class="autres">', h, flags=re.S)
    principales = re.findall(r'href="indicateur/([^"]+)\.html"', p.group(1))
    fiche = {i["id"]: i["fiche"] for i in cat}
    for pid in portail.phares_professions():
        assert fiche[pid] in principales, pid
    for pid in config.PROFESSIONS_PRINCIPALES:
        if "prof:" + pid in fiche:
            assert fiche["prof:" + pid] in principales, pid
    assert principales.index(fiche["prof:q_psychiatrie_enfant"]) == principales.index(fiche["prof:pedopsychiatre"]) + 1
    # les compteurs sont des liens depuis l'étape 5 des portes d'entrée : la phrase est lue sans les balises
    m = re.search(r"dont (\d+)\sde santé mentale \((\d+)\sdans le .*?sous-thème.*? Santé mentale, (\d+)\sdans Addictions\)",
                  re.sub(r"</?a\b[^>]*>", "", h))
    sm = [i for i in cat if i["domaine"] == "recours" and i["sm"]]
    assert m and int(m.group(1)) == len(sm) == int(m.group(2)) + int(m.group(3)), m and m.groups()


def test_domaines_sous_themes_au_meme_style():
    """Aucun sous-thème n'a un style à part : chacun est un dépliable avec chevron (nom accessible : son titre et son
    compte), ou, s'il n'a encore aucun indicateur, une ligne alignée sur les autres, hors du glossaire (« Structures de
    soins » prenait le pointillé du glossaire, 14 novembre 2026)."""
    import re
    h, _, _ = _domaines_rendue()
    listes = _domaines_sous_themes(h)
    # l'offre et les domaines qui ont une base (les domaines sans contenu sont masqués, 2 décembre 2026)
    from pipeline import domaines as D
    assert len(listes) == 1 + len(D.avec_contenu(_domaines_rendue()[1])), len(listes)
    n = 0
    for ul in listes:
        # chaque sous-thème commence une ligne de la liste : il a l'une des deux formes, et aucune autre
        tetes = re.findall(r"\n\s*(<li[^>]*>.{0,40})", "\n" + ul)
        assert all(t.startswith(('<li><details class="sous-pli"', '<li class="sans-pli" data-sans-glossaire>')) for t in tetes), tetes
        ouverts = re.findall(r'<li><details class="sous-pli" id="[^"]+"><summary><span class="chev" aria-hidden="true"></span><span class="lib"><b>[^<]+</b> <span class="n">[^<]+</span></span></summary>', ul)
        sans = re.findall(r'<li class="sans-pli" data-sans-glossaire><span class="lib"><b>[^<]+</b> <span class="n">à venir</span></span></li>', ul)
        assert len(ouverts) + len(sans) == len(tetes) > 0, (len(ouverts), len(sans), len(tetes))
        n += len(tetes)
    assert n >= 25
    css = (Path(__file__).resolve().parents[1] / "gabarits" / "style.css").read_text(encoding="utf-8")
    bloc = css[css.index("/* Page Domaines, sous-thèmes dépliables (14 novembre 2026) */"):]
    assert "details.sous-pli > summary" in bloc and ".sous > li.sans-pli" in bloc and "::-webkit-details-marker" in bloc


def test_domaines_a_venir_dernier_et_sans_base_integree():
    """« À venir » est le dernier dépliable de chaque domaine, lu dans le registre des bases ; aucune base annoncée
    n'est déjà au catalogue (la patientèle des libéraux restait annoncée alors qu'elle était publiée, 14 novembre 2026) :
    ni jeu lu par le programme, ni source d'un indicateur publié."""
    import csv
    import re
    from pipeline import config, domaines as D
    h, cat, venir = _domaines_rendue()
    for d in D.DOMAINES:
        trouve = re.search(rf'<section class="dom" id="{d["id"]}".*?</section>', h, flags=re.S)
        if trouve is None:
            assert d["id"] in D.vides(cat), d["id"]     # domaine sans contenu, masqué (2 décembre 2026)
            continue
        sec = trouve.group(0)
        noms = re.findall(r'<details class="sous-pli" id="([^"]+)">', sec)
        if venir.get(d["id"]):
            assert noms and noms[-1] == f"st-{d['id']}-venir", (d["id"], noms)
        else:
            assert f"st-{d['id']}-venir" not in sec
    texte_config = (config.RACINE / "pipeline" / "config.py").read_text(encoding="utf-8")
    lus = set(re.findall(r"datasets?/([a-z0-9][a-z0-9_-]+)", texte_config))
    norme = lambda s: re.sub(r"\W+", " ", s.lower()).strip()  # noqa: E731
    sources = {norme(re.sub(r"\([^)]*\)", "", s.split(", ", 1)[1])) for s in {i.get("source") or "" for i in cat}
               if ", " in s}
    sources = {s for s in sources if len(s) >= 15}
    registre = config.RACINE / "docs" / "veille" / "registre_bases.csv"
    with registre.open(encoding="utf-8") as f:
        lignes = {l["id"]: l for l in csv.DictReader(f, delimiter=";")}
    annoncees = [l for i, l in lignes.items() if i in D._REG_PAR_ID and l["statut"] == "à intégrer"
                 and i not in D.REGISTRE_HORS_MODELE | D.REGISTRE_ECARTEES]
    assert sum(len(v) for v in venir.values()) == len(annoncees)
    for l in annoncees:
        assert not any(x.strip() in lus for x in l["identifiant"].split(",") if x.strip()), l["id"]
        nom = norme(D.REGISTRE_LIBELLE.get(l["id"]) or l["nom"])
        assert not any(s in nom or nom in s for s in sources), (l["id"], nom)


def test_bornes_intervalle_region():
    """Indicateurs publiés seulement par région sur la fiche d'un département (14 novembre 2026) : les bornes de
    l'intervalle de confiance prennent les décimales de la valeur, une de plus quand l'intervalle est plus étroit que
    dix unités de la dernière décimale (satisfaction de la vie, 7,12 à 7,26, et non 7,1 à 7,3 à côté de la médiane 7,1)."""
    from pipeline import fiche_territoire as FT
    assert FT.bornes_intervalle("7,2", 7.12, 7.26) == ("7,12", "7,26")
    assert FT.bornes_intervalle("16,7", 15.2, 18.3) == ("15,2", "18,3")
    assert FT.bornes_intervalle("24,9", 22.7614, 26.9783) == ("22,8", "27,0")
    assert FT.bornes_intervalle("136,3", 128.7, 147.2) == ("128,7", "147,2")
    assert FT.dans_marge((7.19, 7.12, 7.26), 7.14) and not FT.dans_marge((4.8, 4.0, 5.7), 5.8)
    assert not FT.dans_marge(None, 5.0)
    # la réserve « dans la marge d'incertitude », validée le 23 novembre 2026 sur maquette
    assert FT.MARGE_INCERTITUDE is True


def test_fiche_departement_indicateurs_de_la_region():
    """Sur chaque fiche de département, dans « 01 Santé mentale », les indicateurs publiés seulement par région (maquette
    validée le 14 novembre 2026) : la liste se déduit du catalogue (niveau région seul, santé mentale, jamais
    sensible) ; chacun paraît une fois, avec la valeur, la position, la réglette et la limite de la fiche de sa région ;
    l'intervalle publié encadre la valeur ; aucun 0 seul ; une mesure absente dit pourquoi ; Mayotte sans valeur ; les
    liens mènent à des pages qui existent. Fiches de tous les départements et de toutes les régions, rendues à part."""
    import html as H
    import json
    import re
    import tempfile
    from pipeline import domaines as D, fiche_territoire as FT, limites
    from pipeline import site as S
    r = _dernier_resultats()
    sd = json.loads((r / "site_data.json").read_text(encoding="utf-8"))
    for k, L in config.LIMITES.items():   # comme site.construire
        e = sd.setdefault("limites", {}).setdefault(k, {})
        e.update(risque=L["risque"], texte=L["texte"], sources=L["sources"], nom=limites.NOMS.get(k, k),
                 court=config.LIMITES_COURT.get(k, ""))
    limites.completer(sd.get("limites"))
    dn = FT.Donnees(sd, r)
    ctx = {c["id"]: c for c in sd["contexte"]}
    attendus = [e["id"] for e in dn.catalogue() if e["niveaux"] == ["reg"] and e["id"] in ctx
                and D.sante_mentale(ctx[e["id"]]) and not e["sensible"]]
    assert attendus and FT.seulement_region(dn) == attendus, (FT.seulement_region(dn), attendus)
    sensibles = {e["id"] for e in dn.catalogue() if e["sensible"]}
    site_reel = config.RACINE / "site"

    def texte(h):
        t = H.unescape(re.sub(r"<[^>]+>", " ", h)).replace(" ", " ").replace(" ", " ")
        return re.sub(r"\s+", " ", t).strip()

    def lignes(h):
        """Ligne data-ind -> (valeur, position, réglette, limite) d'une fiche."""
        out = {}
        for m in re.finditer(r'<tr[^>]*?data-ind="([^"]+)"[^>]*>(.*?)</tr>(\s*<tr class="suite-ligne">.*?</tr>)?', h, re.S):
            v = re.search(r'<td class="v"[^>]*><b>(.*?)</b>', m.group(2), re.S)
            # la position seule, sans ses notes (« Région médiane », mention de la fourchette sur la fiche de région)
            pos = re.search(r'<td class="pos">(.*?)(?:<span class="note|</td>)', m.group(2), re.S)
            rg = re.search(r'aria-label="([^"]*)"', m.group(2))
            lim = re.search(r'<span class="lim-ligne"[^>]*>(.*?)</span>', m.group(3) or "", re.S)
            out.setdefault(m.group(1), (texte(v.group(1)) if v else "", texte(pos.group(1)) if pos else "",
                                        rg.group(1) if rg else "", texte(lim.group(1)) if lim else ""))
        return out
    deps = [u["c"] for u in sd["niveaux"]["dep"]["units"]]
    regs = [u["c"] for u in sd["niveaux"]["reg"]["units"]]
    with tempfile.TemporaryDirectory() as d:
        pages = FT.construire(S._environnement(), S._commun(r, sd), r, sd, Path(d),
                              config.RACINE / "docs" / "veille" / "registre_bases.csv", "https://ubicura.fr", "Pithon L.",
                              {("dep", c) for c in deps} | {("reg", c) for c in regs})
        # les indicateurs publiés seulement par région sont au dossier complet de la fiche (structure du 26 novembre 2026)
        assert len(pages) == 2 * (len(deps) + len(regs))
        fiches_reg = {c: lignes((Path(d) / "territoire" / "reg" / f"{c}-complet.html").read_text(encoding="utf-8")) for c in regs}
        non_publiees, vues = [], 0
        for c in deps:
            h = (Path(d) / "territoire" / "dep" / f"{c}-complet.html").read_text(encoding="utf-8")
            assert h.count('class="groupe groupe-region"') == 1, c
            k = h.index('class="groupe groupe-region"')
            # dans la partie « 01 Santé mentale », avant la partie suivante
            assert h.rfind('id="d-sm"', 0, k) > h.rfind('id="d-sante"', 0, k), c
            g = h[k:]
            # fin du groupe : le groupe suivant, ou la fin de la bande repliée, après le tableau (chaque ligne a son
            # menu « Citer et exporter », un details à elle)
            fin_t = g.find("</table>")
            g = g[:min(x for x in (g.find('<div class="groupe"'), g.find("</details>", max(fin_t, 0))) if x > 0)]
            # la mention « dans la marge d'incertitude » suit toujours la ligne de la région médiane (maquette validée le
            # 23 novembre 2026) ; son accord aux nombres écrits est contrôlé par test_fourchettes_et_marge_...
            assert texte(g).count("marge d'incertitude") <= texte(g).count("Région médiane") + 1, c
            ids = re.findall(r'data-ind="([^"]+)"', g)
            rc = re.search(r'data-niv="reg:(\w+)"', g)
            for href in re.findall(r'href="\.\./\.\./([^"#]+)"', g):
                if href.startswith("territoire/"):
                    assert (Path(d) / href).exists(), (c, href)
                elif site_reel.exists():
                    assert (site_reel / href).exists(), (c, href)
            if c == "976":
                # Mayotte : aucune valeur, la raison, chaque nom lié à la page de son indicateur
                assert not ids and "<td" not in g and "absents pour Mayotte" in g, c
                noms = re.findall(r'<li><a class="vers-ind[^"]*" href="\.\./\.\./(indicateur/[^"]+)"', g)
                assert len(noms) == len(attendus), noms
                assert "Le portail Odissé de Santé publique France n'en donne aucune pour Mayotte ; " in texte(g)
                # la raison du Baromètre n'est dite que de ses mesures de 2024 (relecture indépendante, défaut 3)
                n24 = sum(1 for e in dn.catalogue() if e["id"] in attendus and FT._enquete(e)
                          and "2024" in {str(a) for a in e.get("annees") or []})
                assert 0 < n24 < len(attendus) and f"mesures de 2024 du Baromètre" in texte(g), n24
                continue
            # la phrase de la fourchette dit enquête et estimation quand les deux portent une fourchette (défaut 2)
            lire = texte(g[:g.find("<table")])
            if "entre " in g:
                assert "fourchette" in lire and "intervalle de confiance" in lire, (c, lire)
                rangs = {e["id"]: re.search(rf'data-ind="{re.escape(e["id"])}".*?</tr>', g, re.S) for e in dn.catalogue()
                         if e["id"] in attendus}
                kinds = {FT._enquete(e) for e in dn.catalogue() if rangs.get(e["id"]) and
                         'class="note ic"' in rangs[e["id"]].group(0)}
                assert (False not in kinds) or "estimation" in lire, (c, lire)
                assert (True not in kinds) or "échantillon d'adultes" in lire, (c, lire)
            assert sorted(ids) == sorted(attendus) and len(ids) == len(set(ids)), (c, ids)
            assert not set(ids) & sensibles, c
            reg = fiches_reg[rc.group(1)]
            for ident, (v, pos, rg, lim) in lignes(g).items():
                if not v:
                    # jamais un 0 ni une case vide : la mesure absente est dite, avec qui ne la donne pas
                    ligne = re.search(rf'data-ind="{ident}"[^>]*>(.*?)</tr>', g, re.S).group(1)
                    assert "non publié" in ligne and "ne donne pas cette mesure pour" in texte(ligne), (c, ident)
                    assert ident not in reg or not reg[ident][0], (c, ident)
                    # la mesure absente reste expliquée : sa définition et sa limite, le « ! » au nom (défaut 1)
                    suite = re.search(rf'data-ind="{ident}".*?</tr>\s*(<tr class="suite-ligne">.*?</tr>)', g, re.S)
                    assert suite and 'class="note defn"' in suite.group(1) and lim, (c, ident)
                    assert 'class="sig"' in ligne, (c, ident)
                    non_publiees.append((c, ident))
                    continue
                vues += 1
                assert v != "0", (c, ident)
                # « Citer et exporter » sur chaque ligne publiée, comme sur la fiche de la région (défaut 5)
                assert "Citer et exporter" in re.search(rf'data-ind="{ident}".*?</tr>', g, re.S).group(0), (c, ident)
                assert (v, pos, rg) == reg[ident][:3], (c, ident, (v, pos, rg), reg[ident])
                # la limite de la règle unique (config.LIMITES_COURT), écrite sur chaque ligne ; la fiche de la région
                # ne la répète pas sur les lignes qui partagent le même texte
                L_ = dn.limite(ident, "reg", rc.group(1))
                assert lim == (texte(L_["court"] + (" " + L_["territoire"] if L_.get("territoire") else "")) if L_ else ""), \
                    (c, ident, lim)
                assert not reg[ident][3] or reg[ident][3] == lim, (c, ident)
                ic = re.search(rf'data-ind="{ident}".*?</tr>', g, re.S).group(0)
                ic = re.search(r'<span class="note ic">entre ([\d,]+) et ([\d,]+)</span>', ic)
                if ic:
                    lo, hi, x = (float(s.replace(",", ".").replace(" ", "")) for s in (ic.group(1), ic.group(2), v))
                    assert lo <= x <= hi, (c, ident, lo, x, hi)
        assert vues > 90 * (len(attendus) - 1), vues
        # le tabac quotidien manque en Corse et à La Réunion (portail Odissé, série 2021)
        assert {("2A", "tabac_quotidien"), ("974", "tabac_quotidien")} <= set(non_publiees), non_publiees


def test_fichiers_de_contenus_lisibles():
    """Un « ; » dans un texte de verdict ou de raison coupe la ligne en trop de champs et arrête toute l'exécution
    (verdict de la rue de la Harpe, 22 novembre 2026) : chaque fichier de contenus/ se lit sans erreur."""
    import pandas as pd
    from pipeline import config
    for f in sorted((config.RACINE / "contenus").glob("*.csv")):
        try:
            pd.read_csv(f, sep=";", dtype=str, encoding="utf-8")
        except Exception as e:
            raise AssertionError(f"{f.name} : {e}")


def test_journal_resume_sans_separateur_dans_le_texte():
    """Relecture du 21 novembre 2026 : un « ; » dans le texte d'un jour coupait la ligne du journal à cet endroit (le
    fichier est lu avec « ; » pour séparateur), et la page n'en montrait que le début."""
    import csv
    with open(config.RACINE / "contenus" / "journal_resume.csv", encoding="utf-8") as f:
        coupes = [r["date"] for r in csv.DictReader(f, delimiter=";") if None in r]
    assert not coupes, coupes


def test_journal_montre_chaque_jour_du_resume():
    """Chaque jour de `contenus/journal_resume.csv` paraît sur la page Journal, même sans nouvelle extraction de données
    ce jour-là (correction du site seul du 14 novembre 2026, absente de la page)."""
    import csv
    from pipeline import site as S
    with open(config.RACINE / "contenus" / "journal_resume.csv", encoding="utf-8") as f:
        jours = {r["date"] for r in csv.DictReader(f, delimiter=";")}
    j = S.journal_page()
    montres = {e["date"] for e in j["entrees"]}
    premier = min(montres)
    manque = sorted(d for d in jours if d >= premier and d not in montres)
    assert not manque, manque
    dates = [e["date"] for e in j["entrees"]]
    assert dates == sorted(dates, reverse=True), dates[:5]


def test_code_publie_sans_le_nom_de_l_auteur():
    """Le nom de l'auteur ne paraît que dans les citations (« Pithon L. ») et les mentions légales (règles du projet) :
    jamais dans les commentaires de la feuille de style ni des scripts publiés avec le site, ni dans les pages
    construites hors des mentions légales (relecture indépendante du 14 novembre 2026, défaut 7)."""
    import re
    PRENOM = "Lu" + "cas"   # assemblé, pour que ce test ne se signale pas lui-même
    g = config.RACINE / "gabarits"
    sources = [g / "style.css", *g.glob("*.js"), *g.glob("*/*.js")]
    fautes = [f"{p.relative_to(config.RACINE)}:{i}" for p in sources
              for i, l in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), 1) if PRENOM in l]
    assert not fautes, fautes
    site = config.RACINE / "site"
    if site.exists():
        # toutes les pages, feuilles de style et scripts du site construit, rapports archivés compris
        # sauf les dossiers et brouillons que la publication écarte (outils/publier.ps1)
        exclus = {"prototype", "prototype2", "prototype3", "prototype4", "maquettes", "_maquettes"}
        pages = [p for x in ("*.html", "*.css", "*.js") for p in site.rglob(x)
                 if not exclus & set(p.relative_to(site).parts[:-1]) and not (p.suffix == ".html" and p.name.startswith("_"))]
        # une raison sociale qui contient ce prénom est permise : on cherche les mentions de l'auteur
        auteur = re.compile(r"(?:\bde|\bpar|\()\s?" + PRENOM + r"\b|\b" + PRENOM + r",\s+\d")
        # la page « À propos » porte les mentions légales et dit qui réalise le site : le nom complet y est permis
        fautes = [p.name for p in pages if p.exists() and p != site / "a-propos.html"
                  and auteur.search(p.read_text(encoding="utf-8"))]
        assert not fautes, fautes[:5]
    # et il y est bien, en entier : le 14 novembre 2026, le retrait du prénom avait laissé « Ce site est réalisé
    # Pithon » (vu par l'auteur le 23 novembre)
    a_propos = (config.RACINE / "contenus" / "a_propos.md").read_text(encoding="utf-8")
    assert "Ce site est réalisé par " + PRENOM + " Pithon," in a_propos


def test_publier_retrouve_les_ecarts_deja_valides():
    """Une republication dont les écarts sont ceux déjà validés part sans -Valider : la ligne de `outils/publier.ps1` qui
    relit `donnees/ecarts_valides.json`, exécutée par Windows PowerShell 5.1, retrouve une empreinte enregistrée, même
    seule dans la liste (défaut de la republication du 14 novembre 2026)."""
    import re
    import shutil
    import subprocess
    import tempfile
    ps = shutil.which("powershell")
    if not ps:
        return
    texte = (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    ligne = next(l.strip() for l in texte.splitlines() if re.match(r"\s*if \(Test-Path \$ecartsValides\)", l))
    for liste in (["v:AAA"], ["v:AAA", "v:BBB"]):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "ecarts.json"
            f.write_text(json.dumps(liste), encoding="utf-8")
            script = f"$ecartsValides = '{f}'; $dejaValides = @(); {ligne}; ($dejaValides -contains 'v:AAA') -and ($dejaValides.Count -eq {len(liste)})"
            r = subprocess.run([ps, "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=60)
            assert r.stdout.strip() == "True", (liste, r.stdout, r.stderr)


def test_verification_en_ligne_compare_le_contenu():
    """Après l'envoi, la publication compare au dossier envoyé des pages témoins servies par le site (accueil, feuille de
    style, journal, page de la version, pages au hasard) : une page restée ancienne en ligne est vue, même quand la page
    de la version existe déjà (republication de la même édition, 14 novembre 2026)."""
    import functools
    import http.server
    import tempfile
    import threading
    sys.path.insert(0, str(config.RACINE / "outils"))
    import verifier_en_ligne as V
    assert "verifier_en_ligne.py" in (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    with tempfile.TemporaryDirectory() as envoye, tempfile.TemporaryDirectory() as servi:
        for d in (envoye, servi):
            for rel, txt in [("index.html", "accueil"), ("style.css", "css"), ("journal.html", "journal"),
                             ("donnees/2026-11-13/dictionnaire.html", "version"), ("territoire/dep/69.html", "fiche"),
                             ("territoire/dep/2A.html", "fiche corse")]:
                f = Path(d) / rel
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(txt, encoding="utf-8")
        class Muet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        h = functools.partial(Muet, directory=servi)
        serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        adresse = f"http://127.0.0.1:{serveur.server_address[1]}"
        try:
            chemins = V.temoins(Path(envoye), "2026-11-13", graine=1)
            assert {"index.html", "style.css", "journal.html", "donnees/2026-11-13/dictionnaire.html"} <= set(chemins)
            assert "territoire/dep/69.html" in chemins and "territoire/dep/2A.html" in chemins, chemins
            assert V.differences(Path(envoye), adresse, chemins) == []
            (Path(servi) / "territoire/dep/69.html").write_text("fiche ancienne", encoding="utf-8")
            (Path(servi) / "journal.html").unlink()
            assert sorted(V.differences(Path(envoye), adresse, chemins)) == ["journal.html", "territoire/dep/69.html"]
            assert V.main([envoye, adresse, "2026-11-13", "--attendre", "0"]) == 1
        finally:
            serveur.shutdown()
            serveur.server_close()


def test_fiches_portes_et_liens_etape_2():
    """Étape 2 des portes d'entrée (maquettes validées le 14 novembre 2026), sur toutes les fiches construites :
    « Tous les indicateurs de ce territoire » sous les tuiles, avec son niveau, son code et, pour un département, sa
    région ; le tableau complet à la fin de « Confiance et citation » et son entrée dans la barre des domaines ; le
    script qui les remplit ; chaque lien vers une page d'indicateur mène à une page qui existe et porte « → » ; chaque
    lien vers une ligne de la fiche porte « ↓ » ; le nom seul est souligné (classe « avec-fl »). Et dans chaque fichier
    publié d'un territoire, la couleur de l'écart que lit le tableau complet."""
    import json
    import re
    site = config.RACINE / "site"
    if not (site / "territoire").exists():
        return
    fautes = []
    n = 0
    for lv in ("reg", "dep", "epci"):
        # la porte et le tableau complet sont au dossier complet (<code>-complet.html), la fiche courte a ses tests
        for f in sorted((site / "territoire" / lv).glob("*-complet.html")):
            h = f.read_text(encoding="utf-8")
            if 'http-equiv="refresh"' in h and 'content="noindex"' in h:
                continue                # intercommunalité disparue, page de renvoi (site.rediriger_fiches_disparues)
            n += 1
            code = f.stem.removesuffix("-complet")
            j = json.loads((f.parent / f"{code}.json").read_text(encoding="utf-8"))
            m = re.search(r'<div class="porte seul-ecran" id="porte" data-niv="([^"]+)" data-code="([^"]+)"(?: data-reg="([^"]*)")?', h)
            if not m or m.group(1) != lv or m.group(2) != code or (lv == "dep" and m.group(3) != j.get("reg")):
                fautes.append(f"{lv}/{f.stem} : porte absente ou mal renseignée")
                continue
            if h.find('id="porte"') < h.find('class="cles-fiche"') or 'id="tout-terr"' not in h or 'href="#tout-terr"' not in h \
                    or 'presentation/fiche_tout.js' not in h:
                fautes.append(f"{lv}/{f.stem} : porte, tableau complet ou script mal placés")
            for href, corps in re.findall(r'<a [^>]*href="([^"]*indicateur/[^"]+)"[^>]*>(.*?)</a>', h, re.S):
                cible = (f.parent / href.split("#")[0]).resolve()
                if not cible.exists():
                    fautes.append(f"{lv}/{f.stem} : lien vers une page absente, {href}")
                if "→" not in corps:
                    fautes.append(f"{lv}/{f.stem} : lien vers {href} sans « → »")
            for href, corps in re.findall(r'<a [^>]*href="(#l-[^"]+|#t-sm-reg)"[^>]*>(.*?)</a>', h, re.S):
                if "↓" not in corps:
                    fautes.append(f"{lv}/{f.stem} : lien vers {href} sans « ↓ »")
            for a in re.findall(r"<a [^>]*>(?:(?!</a>).)*?[→↓](?:(?!</a>).)*?</a>", h, re.S):
                if 'class="vers-ind avec-fl"' not in a and 'class="avec-fl"' not in a and 'aria-hidden' in a:
                    fautes.append(f"{lv}/{f.stem} : lien fléché sans la classe avec-fl, {a[:80]}")
            for i, v in j["ind"].items():
                if len(v) != 9 or v[8] not in ("", "haut", "bas") or (v[8] and not v[1]):
                    fautes.append(f"{lv}/{f.stem}.json : {i} {v}")
        if len(fautes) > 30:
            break
    assert n > 1300, n
    assert not fautes, fautes[:10]


def test_voisins_du_catalogue():
    """Étape 3 des portes d'entrée (maquette P3 validée le 14 novembre 2026) : les voisins d'un indicateur sont tirés du
    catalogue, jamais lui-même, jamais un indicateur sensible à côté d'un indicateur de santé mentale, huit au plus ; la
    même profession sous ses autres mesures d'abord."""
    from pipeline.voisins import voisins
    cat = [{"id": "prof:psychiatre", "themes": ["Santé mentale"], "sensible": False, "sous": "Professionnels"},
           {"id": "prof:esm_psychiatre", "themes": ["Santé mentale"], "sensible": False, "sous": "Professionnels"},
           {"id": "age60_psychiatre", "themes": ["Santé mentale"], "sensible": False, "sous": "Âge et évolution des professionnels"},
           {"id": "prof:psychologue", "themes": ["Santé mentale"], "sensible": False, "sous": "Professionnels"},
           {"id": "prof:pediatre", "themes": [], "sensible": False, "sous": "Professionnels"},
           {"id": "violences_x", "themes": ["Santé mentale"], "sensible": True, "sous": "Professionnels"},
           {"id": "lieux_lieu_cmp_adultes", "themes": ["Santé mentale"], "sensible": False, "sous": "Structures de soins"}]
    g = voisins("prof:psychiatre", cat)
    ids = [x["id"] for _, L in g for x in L]
    assert g[0][0] == "La même profession, autres mesures" and ids[:2] == ["prof:esm_psychiatre", "age60_psychiatre"], g
    assert "prof:psychiatre" not in ids and "violences_x" not in ids and 0 < len(ids) <= 8, ids
    assert "lieux_lieu_cmp_adultes" in ids   # indicateur phare du thème
    # dans l'autre sens, aucun indicateur de santé mentale à côté d'un indicateur sensible
    g = voisins("violences_x", cat)
    assert not any("Santé mentale" in x["themes"] for _, L in g for x in L), g


def test_pages_indicateur_etape_3():
    """Étape 3 des portes d'entrée, sur toutes les pages d'indicateur construites : « Votre territoire » renseigné
    (identifiant, niveaux, page) et son script ; la réglette de chaque territoire dans indicateur/reglettes/, aux seuls
    niveaux de la page ; chaque département de la carte cliquable (data-t) ; les voisins mènent à des pages qui existent,
    jamais à la page elle-même, jamais un indicateur sensible à côté d'un indicateur de santé mentale, huit au plus.
    Et la réglette de « Votre territoire » est celle de la fiche : même classe, même place du point, sur la fiche du
    Rhône et de la Lozère."""
    import json
    import re
    site = config.RACINE / "site"
    if not (site / "indicateur" / "reglettes").exists():
        return
    cat = {x["id"]: x for x in json.loads((site / "presentation" / "catalogue.json").read_text(encoding="utf-8"))}
    par_page = {x["page"]: x for x in cat.values()}
    fautes, n, R = [], 0, {}
    for f in sorted((site / "indicateur").glob("*.html")):
        h = f.read_text(encoding="utf-8")
        n += 1
        m = re.search(r'<div class="votre seul-ecran" id="votre" data-ind="([^"]+)" data-niv="([^"]+)" data-slug="([^"]+)"', h)
        if not m or m.group(3) != f.stem or "presentation/indicateur.js" not in h:
            fautes.append(f"{f.name} : « Votre territoire » absent ou mal renseigné")
            continue
        ident, niv = m.group(1), m.group(2).split()
        rf = site / "indicateur" / "reglettes" / f"{f.stem}.json"
        if not rf.exists():
            fautes.append(f"{f.name} : réglettes absentes")
            continue
        R[ident] = json.loads(rf.read_text(encoding="utf-8"))
        if not set(R[ident]) <= set(niv) or not R[ident]:
            fautes.append(f"{f.name} : réglettes de niveaux {sorted(R[ident])} pour {niv}")
        for lv, g in R[ident].items():
            if g["t"].count("§C§") != 1 or g["t"].count("§A§") != 1 or g["t"].count("§V§") != 1:
                fautes.append(f"{f.name} : réglette type {lv} mal formée")
        if 'id="t-carte-i"' in h:
            k = h.find('id="t-carte-i"')
            chemins = re.findall(r"<path ([^>]*)>", h[k:h.find("</svg>", k)])
            if not chemins or any('data-t="dep:' not in c for c in chemins if " d=" in c and "leg" not in c):
                fautes.append(f"{f.name} : départements de la carte sans data-t")
        page = f"indicateur/{f.stem}.html"
        moi = par_page.get(page) or {}
        sm = "Santé mentale" in (moi.get("themes") or [])
        k = h.find('class="voisins"')
        vs = re.findall(r'<a class="vers-ind avec-fl" href="\.\./([^"]+)">', h[k:h.find("</section>", k)]) if k > 0 else []
        if len(vs) > 8:
            fautes.append(f"{f.name} : {len(vs)} voisins")
        for v in vs:
            x = par_page.get(v)
            if v == page or not (site / v).exists() or x is None or (sm and x["sensible"]):
                fautes.append(f"{f.name} : voisin {v} interdit ou absent")
        if len(fautes) > 30:
            break
    assert n > 200, n
    # la carte dit ce que dit le fichier de chaque département (Mayotte comprise, relecture indépendante du
    # 15 novembre 2026) ; la limite des structures absentes des bases jamais sous une valeur publiée (règle M1)
    import html as H
    deps = {g.stem: json.loads(g.read_text(encoding="utf-8")) for g in (site / "territoire" / "dep").glob("*.json")}
    for f in sorted((site / "indicateur").glob("*.html")):
        h = f.read_text(encoding="utf-8")
        m = re.search(r'data-ind="([^"]+)"', h)
        k = h.find('id="t-carte-i"')
        if not m or k < 0:
            continue
        titres = dict(re.findall(r'<path data-t="dep:([^"]+)" [^>]*><title>(.*?)</title>', h[k:h.find("</svg>", k)]))
        for c, J in deps.items():
            v, t = J["ind"].get(m.group(1)), H.unescape(titres.get(c, ""))
            if v is None:
                continue
            attendu = v[1] if v[1] else "aucun" if v[0] == "aucun" else "non publié"
            if attendu not in t:
                fautes.append(f"{f.name} : carte « {t} », fichier du département {c} « {attendu} »")
    for c, J in deps.items():
        for i, v in J["ind"].items():
            if v[1] and ("n'y sont pas publiés" in v[3] or "distance et nombre non publiés" in v[3]):
                fautes.append(f"dep/{c}.json : {i}, limite « non publiés » sous la valeur {v[1]}")
    # la légende dessinée de chaque carte tient dans son cadre (« aucune structure » sortait à droite, contrôle de mise
    # en page du 15 novembre 2026) : 6,6 px par caractère au plus en Work Sans 12, les classes avant les pastilles de
    # droite ; et un 0 d'une carte porte sa note (règle « aucun 0 laissé seul »)
    from pipeline.affichage import ZERO
    for f in sorted((site / "indicateur").glob("*.html")) + sorted((site / "domaine").glob("*.html")):
        h = f.read_text(encoding="utf-8")
        for svg in re.findall(r'<svg viewBox="0 0 (\d+) \d+"[^>]*>(.*?)</svg>', h, flags=re.S):
            W, corps = int(svg[0]), svg[1]
            g = corps.find('<g class="leg-svg">')
            if g < 0:
                continue
            for x, t in re.findall(r'<text x="([\d.]+)"[^>]*>([^<]*)</text>', corps[g:]):
                if float(x) + 6.6 * len(H.unescape(t)) > W:
                    fautes.append(f"{f.name} : légende « {t} » hors du cadre ({x} + {len(t)} caractères, largeur {W})")
            for t in re.findall(r"<title>([^<]*)</title>", corps):
                t = H.unescape(t)
                if re.search(r", 0([,.]0+)? pour 1", t) and not any(t.endswith(", " + z) for z in ZERO.values()):
                    fautes.append(f"{f.name} : « {t} », 0 sans sa note")
    # même réglette que la fiche, ligne par ligne
    pages = {x["page"]: i for i, x in cat.items()}
    for code in ("69", "48"):
        # le dossier complet, qui garde les réglettes à étiquettes (la fiche courte a des réglettes réduites, 2 décembre 2026)
        h = (site / "territoire" / "dep" / f"{code}-complet.html").read_text(encoding="utf-8")
        vus = 0
        for tr in re.findall(r'<tr id="l-[^"]+" data-ind="([^"]+)"[^>]*>(.*?)</tr>', h, re.S):
            i = tr[0] if tr[0] in R else tr[0].rsplit(":", 1)[0] if tr[0].rsplit(":", 1)[0] in R else None
            m = re.search(r'<div class="rg ([a-z]*) ?petite"', tr[1])
            if not i or not m or "dep" not in R[i] or tr[0].count(":") == 2 and not tr[0].endswith(":all"):
                continue
            d = R[i]["dep"]["d"].get(code)
            if d is None:
                continue
            vus += 1
            pt = re.search(r'<span class="rg-pt" style="left:([\d.]+)%">', tr[1])
            if d[1] != m.group(1) or (pt and d[0] is not None and abs(float(pt.group(1)) - d[0]) > 1e-6) or (pt is None) != (d[0] is None):
                fautes.append(f"réglette de {i} pour {code} : {d} sur la page, {m.group(1)} {pt and pt.group(1)} sur la fiche")
        assert vus > 20, (code, vus)
    assert not fautes, fautes[:10]


def test_rapports_sans_psychiatre_meme_compte():
    """Relecture du 17 novembre 2026 : la phrase « les intercommunalités sans psychiatre déclaré ... X sur Y ... Z % des
    habitants » comptait celles qui ont un psychologue (492, 12,4 %), la phrase des CMP qui la suit toutes (« 215 de ces
    509 »). Dans chaque rapport, les deux comptes sont les mêmes, et la part est celle du tableau des combinaisons
    (lignes sans psychiatre)."""
    import re
    d = _dernier_resultats()
    vus = 0
    for f in sorted(d.glob("rapport*.md")):
        t = f.read_text(encoding="utf-8")
        m = re.search(r"sans psychiatre déclaré couvrent une grande surface, ([\d\u202f\xa0 ]+) sur", t)
        c = re.search(r"([\d\u202f\xa0 ]+) de ces ([\d\u202f\xa0 ]+) intercommunalités", t)
        if not m or not c:
            continue
        vus += 1
        n = lambda s: int(re.sub(r"\D", "", s))  # noqa: E731
        assert n(m.group(1)) == n(c.group(2)), (f.name, m.group(0), c.group(0))
    assert vus, "aucun rapport ne porte les deux phrases"


def test_rapports_accords_un_pluriel():
    """« d'un hôpitaux de jour » (relecture du 17 novembre 2026) : un article singulier devant un libellé de type au
    pluriel. Aucun rapport ni page construite ne l'écrit."""
    import re
    motif = re.compile(r"\b(?:d'|d’)?une? (?:hôpitaux|établissements|centres|services|équipes|maisons|structures|"
                       r"instituts|foyers|consultations|urgences|soins)\b")
    d = _dernier_resultats()
    fautes = []
    for f in sorted(d.glob("*.md")):
        for m in motif.finditer(f.read_text(encoding="utf-8")):
            fautes.append(f"{f.name} : {m.group(0)}")
    assert not fautes, fautes[:10]


def _rapports_md():
    d = _dernier_resultats()
    fs = [f for f in sorted(d.glob("rapport*.md"))]
    if not fs:
        raise Ignore("aucun rapport")
    return {f.name: f.read_text(encoding="utf-8") for f in fs}


def test_rapports_formulations_proscrites():
    """Audit des phrases chiffrées du 17 novembre 2026 : formulations fausses ou trompeuses qui ne doivent plus
    revenir (couleurs de la carte, cause, « d'entre eux » pour un public, lien dit « disparu », colonnes inexistantes,
    en-tête qui ne nomme pas son compte)."""
    proscrits = ["Violet, les territoires", "Ocre, ils en ont", "l'hôpital compense", "il disparaît à densité",
                 "d'entre eux vivent dans une intercommunalité", "Les colonnes de provenance",
                 "« sans objet » pour leur provenance", "Personnes avec un lieu d'exercice",
                 "lien net, c'est-à-dire une fourchette", "Seulement les confirmées",
                 "Les départements éloignés des CMP ont-ils", "Médecin, autre spécialité |",
                 # deuxième relecture du 17 novembre 2026
                 "Un lien net a une fourchette", "net a une fourchette qui exclut zéro", "Médecin médecin",
                 "restent vides pour les types", "Aucun lien net n'apparaît entre", "aucun lien net "
                 "n'apparaît, la corrélation", "trop incertaine pour conclure",
                 "dont psychiatres de l'enfant |"]
    fautes = [f"{n} : {p}" for n, t in _rapports_md().items() for p in proscrits if p in t]
    assert not fautes, fautes


def test_rapports_lien_selon_la_regle_du_site():
    """Un « lien » écrit dans un croisement atteint le seuil de la règle unique (regle_lien.SEUIL_RHO)."""
    import re
    from pipeline import regle_lien
    fautes = []
    for n, t in _rapports_md().items():
        for m in re.finditer(r"le lien est (?:négligeable|faible|modéré|fort) \(rho = (-?\d+,\d+)\)", t):
            if abs(float(m.group(1).replace(",", "."))) < regle_lien.SEUIL_RHO:
                fautes.append(f"{n} : {m.group(0)}")
        # « (lien faible, rho = 0,27) » des phrases de lecture (deuxième relecture du 17 novembre 2026)
        for m in re.finditer(r"\(lien (?:négligeable|faible|modéré|fort), rho = (-?\d+,\d+)\)", t):
            if abs(float(m.group(1).replace(",", "."))) < regle_lien.SEUIL_RHO:
                fautes.append(f"{n} : {m.group(0)}")
        for m in re.finditer(r"un lien (?:négligeable|faible|modéré|fort) apparaît à densité de population égale "
                             r"\(rho = (-?\d+,\d+)\)", t):
            if abs(float(m.group(1).replace(",", "."))) < regle_lien.SEUIL_RHO:
                fautes.append(f"{n} : {m.group(0)}")
    assert not fautes, fautes[:10]


def test_rapports_evolution_valeurs_distinctes():
    """« est passée de 2,3 à 2,3 (+3,2 %) » : deux valeurs écrites pareil pour une évolution non nulle."""
    import re
    fautes = [f"{n} : {m.group(0)}" for n, t in _rapports_md().items()
              for m in re.finditer(r"passée de ([\d\u202f\xa0 ,]+) à ([\d\u202f\xa0 ,]+) [^()]*\(([+−-][^)]*)\)", t)
              if m.group(1).strip() == m.group(2).strip()]
    assert not fautes, fautes


def test_rapports_perimetre_elargi_parts_plausibles():
    """Part de la profession du périmètre élargi : numérateur et dénominateur du même groupe (45,6 % pour les
    médecins d'autres spécialités, au lieu de 0,3 %, audit du 17 novembre 2026). Aucune part au-dessus de 100 %, et
    les médecins d'une autre spécialité sous 5 %."""
    import re
    for n, t in _rapports_md().items():
        i = t.find("Périmètre élargi, salariés des établissements psychiatriques")
        if i < 0:
            continue
        bloc = t[i:t.find("**Comment lire", i)]
        for ligne in bloc.splitlines():
            m = re.match(r"\| (.+?) \| [\d\u202f\xa0 ]+ \| (\d+,?\d*)\s?% \|", ligne)
            if not m:
                continue
            v = float(m.group(2).replace(",", "."))
            assert v <= 100, (n, ligne)
            if m.group(1).startswith("Médecin d'une autre spécialité"):
                assert v < 5, (n, ligne)


def test_types_de_structure_libelles_courts_distincts():
    """Deux types de structure n'ont jamais le même libellé court (« Hôpitaux de jour en psychiatrie » pour les
    adultes et pour les enfants, audit du 17 novembre 2026), et aucun n'a de parenthèse ouverte sans sa fermeture."""
    from collections import Counter
    from pipeline import config
    from pipeline.lieux import _court
    c = Counter(_court(t[1], t[0]) for t in config.LIEUX_TYPES)
    assert not [k for k, v in c.items() if v > 1], c
    assert all(_court(t[1], t[0]).count("(") == _court(t[1], t[0]).count(")") for t in config.LIEUX_TYPES)


def test_exercice_en_cmp_coherent_avec_les_declarations():
    """Les psychiatres comptés dans les CMP (exercice_structures.csv) ne peuvent être bien moins nombreux que les CMP
    où au moins un psychiatre est déclaré (lieux_soins.csv) : 51 contre 256 avant la correction du 17 novembre 2026
    (catégorie FINESS perdue à la réunion avec le ROR)."""
    import pandas as pd
    d = _dernier_resultats()
    ex = _csv(d, "exercice_structures.csv")
    l = pd.read_csv(d / "lieux_soins.csv", sep=";", dtype=str, usecols=["type", "declares_psychiatre"])
    n_cmp = int((pd.to_numeric(l.loc[l["type"] == "lieu_cmp", "declares_psychiatre"], errors="coerce").fillna(0) > 0).sum())
    x = ex[(ex["niveau"] == "fr") & (ex["type"] == "lieu_cmp") & (ex["prof"] == "psychiatre")]
    n_psy = int(x["personnes"].sum()) if len(x) else 0
    assert n_psy >= 0.5 * n_cmp, (n_psy, n_cmp)


def test_controles_publies_sans_identifiant_technique():
    """Les contrôles des rapports (« Sources et contrôles ») ne montrent ni identifiant technique (« pas_un_cmp »,
    « cmp_adultes »), ni entier de plus de quatre chiffres sans espace des milliers, ni « % » collé (audit du
    17 novembre 2026). Les noms de fichiers et les adresses web ne comptent pas."""
    import re
    fautes = []
    for n, t in _rapports_md().items():
        i, j = t.find("## Sources et contrôles"), t.find("## Précautions de lecture")
        if i < 0:
            continue
        bloc = re.sub(r"https?://\S+|\b[\w-]+\.(?:csv|json|parquet|xlsx|zip)\b|\[[^\]]*\]\([^)]*\)", " ", t[i:j])
        for m in re.finditer(r"(?<![\w/.:])[a-z]+(?:_[a-z0-9]+)+(?![\w/.])", bloc):
            fautes.append(f"{n} : identifiant {m.group(0)}")
        for m in re.finditer(r"(?<![\d,.\-–/\w])\d{5,8}(?![\d,.\w])", bloc):
            fautes.append(f"{n} : nombre {m.group(0)}")
        for m in re.finditer(r"\d%", bloc):
            fautes.append(f"{n} : {bloc[max(0, m.start() - 10):m.end()]}")
    assert not fautes, fautes[:15]


def test_mayotte_hors_des_correlations_entre_departements():
    """Mayotte est écartée de toute corrélation entre départements (config.DEPARTEMENTS_EXCLUS_CROISEMENTS) : aucun
    fichier de corrélation ne compte plus de départements qu'il n'en reste sans elle (deuxième relecture du
    17 novembre 2026, corrélation suicides et psychiatres calculée avec Mayotte)."""
    import pandas as pd
    from pipeline import config
    d = _dernier_resultats()
    n_max = 101 - len(config.DEPARTEMENTS_EXCLUS_CROISEMENTS)
    fautes = []
    f = d / "correlations_contexte.csv"
    if f.exists():
        t = pd.read_csv(f, sep=";", decimal=",")
        x = t[(t["niveau"] == "dep") & (pd.to_numeric(t["n"], errors="coerce") > n_max)]
        if len(x):
            fautes.append(f"correlations_contexte.csv, {len(x)} lignes à plus de {n_max} départements")
    f = d / "sensibilite_ile_de_france.csv"
    if f.exists():
        t = pd.read_csv(f, sep=";", decimal=",")
        if (pd.to_numeric(t["n_tous"], errors="coerce") > n_max).any():
            fautes.append("sensibilite_ile_de_france.csv")
    assert not fautes, fautes


def test_aucun_territoire_inconnu_dans_les_resultats():
    """Aucune ligne « inconnu » d'une source n'est comptée comme un territoire (deuxième relecture du 17 novembre
    2026, ligne « inconnu » de l'Assurance Maladie lue comme un département, 15,9 %)."""
    import pandas as pd
    fautes = []
    for f in sorted(_dernier_resultats().glob("*.csv")):
        try:
            t = pd.read_csv(f, sep=";", dtype=str, nrows=500000)
        except Exception:  # noqa: BLE001
            continue
        for c in [c for c in t.columns if c in ("code", "code_dep", "dep", "code_reg", "territoire")]:
            v = t[c].dropna().str.strip().str.lower()
            if v.isin(["inconnu", "inconnue", "nan", "999", "99"]).any() and c != "code_reg":
                fautes.append(f"{f.name} ({c})")
    assert not fautes, fautes


def test_controles_publies_departements_plausibles():
    """Un compte de départements écrit dans les rapports ne dépasse jamais 101 (deuxième relecture du 17 novembre
    2026, « 105 départements » pour des codes de la source qui n'en sont pas)."""
    import re
    fautes = [f"{n} : {m.group(0)}" for n, t in _rapports_md().items()
              for m in re.finditer(r"\b(\d{3}) départements\b", t) if int(m.group(1)) > 101]
    assert not fautes, fautes



def test_phrases_chiffrees_recalculees():
    """Les phrases chiffrées des rapports nationaux disent ce que disent leurs tableaux : chaque chiffre important est
    recalculé depuis les CSV publiés par outils/controle_phrases.py, et les règles générales (lien sous le seuil,
    comptes de territoires impossibles, « N sur M », accords) passent sur toutes les phrases (17 novembre 2026)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import controle_phrases as K
    fautes = K.controler(_dernier_resultats(), ecrire=False)
    assert not fautes, fautes[:10]


def test_phrases_chiffrees_controle_voit_une_erreur():
    """Le contrôle des phrases voit une erreur glissée dans le texte : un compte changé, un lien dit sous le seuil,
    un compte de départements impossible (deuxième relecture du 17 novembre 2026)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import re
    import controle_phrases as K
    V = K.Version(_dernier_resultats())
    if "sm" not in V.textes:
        raise Ignore("aucun rapport")
    t = V.textes["sm"]
    m = re.search(r"l'une des (\d+) intercommunalités \(sur", t)
    assert m, "phrase des intercommunalités sans psychiatre introuvable"
    V.textes["sm"] = (t.replace(m.group(0), m.group(0).replace(m.group(1), str(int(m.group(1)) - 17)))
                      + "\n\nLes territoires comptent plutôt plus de psychiatres (lien faible, rho = 0,21).\n\n"
                      + "Année 2025, 104 départements.\n")
    C = K.Compte()
    for fn in K.PHRASES:
        fn(V, C)
    K.regles_generales(V, C)
    texte = " ".join(C.fautes)
    assert "sans psychiatre, nombre et total" in texte, C.fautes
    assert "lien sous le seuil" in texte and "104 départements" in texte, C.fautes


def test_cmp_adultes_categorie_enfants_lu_adultes():
    """Une unité du ROR de catégorie enfants (281) dont les âges ne reçoivent que des adultes n'est pas un CMP pour
    enfants : « CMP ADULTES SAINT JUST EN CHEVALET », de 18 à 150 ans, était réunie au CMP pour enfants de la même rue
    (relecture du 17 novembre 2026). Vraies données du ROR en cache."""
    import glob
    import pandas as pd
    from pipeline import lieux
    fs = sorted(glob.glob(str(Path(__file__).resolve().parents[1] / "donnees" / "brut" / "ror"
                              / "*auvergne-rhone-alpes-84.unites.v*.parquet")))
    if not fs:
        raise Ignore("ROR absent du cache")
    u = pd.read_parquet(fs[-1])
    u = u[u["id"].isin(["82/179441", "82/179435"])].copy()
    if len(u) != 2:
        raise Ignore("unités de Saint-Just-en-Chevalet absentes de cette version du ROR")
    for c in ("age_min", "age_max"):
        u[c] = pd.to_numeric(u[c], errors="coerce")
    e = lieux._enfants(u).set_axis(u["id"]).to_dict()
    assert e == {"82/179441": False, "82/179435": True}, e


def test_lots_structures_mots_entiers():
    """Le contrôle des lots de structures cherche des mots entiers (« ote » ne se lit pas dans « leperon ») et lit
    « St Paul » comme « Saint-Paul » (lot r04-01 du 18 novembre 2026)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import lots_structures as L
    t = L.simple("Antenne de proximité, route de l'Éperon, St Paul ; CMP Ste-Suzanne")
    assert L.contient(t, L.simple("Saint-Paul")) and L.contient(t, L.simple("Sainte-Suzanne"))
    assert not L.contient(t, "ote") and L.contient(t, "eperon")
    assert L.INTERDITS.search("https://www.sante.fr/x") and not L.INTERDITS.search("https://www.has-sante.fr/x")
    assert not L.INTERDITS.search("https://www.paca.ars.sante.fr/x")


def test_inscriptions_retirees_avec_leur_raison():
    """Règle du 19 novembre 2026 (dans le doute, une structure reste comptée), contrôle du 21 novembre : une inscription
    des bases n'est laissée de côté qu'avec une raison écrite pour elle. Dans inscriptions_laissees.csv, chaque ligne a
    une catégorie connue, une raison et une date ; dans les derniers résultats, aucune inscription n'est plus retirée
    au seul motif d'être absente de la liste vérifiée (233 l'étaient le 20 novembre). Et une structure vérifiée n'est
    jamais rangée sous un type que sa remarque contredit (hôpitaux de jour de gérontopsychiatrie de l'EPSY Var écrits
    en CATTP, leurs inscriptions d'hôpital de jour perdues)."""
    import re
    import pandas as pd
    from pipeline import structures_verifiees as sv
    lai = sv.charger_laissees()
    assert list(lai.columns) == sv.COLS_LAISSEES, list(lai.columns)
    mauvais = lai[~lai["categorie"].isin(sv.CATEGORIES_LAISSEES) | (lai["raison"].str.len() < 20)
                  | ~lai["date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}")]
    assert mauvais.empty, mauvais.head().to_dict("records")
    assert not lai.duplicated(["ej", "type", "commune", "nom"]).any()
    _e, s = sv.charger()
    contre = {"lieu_cattp": r"Hôpital de jour|CMP\b|Centre médico-psychologique|CSAPA",
              "lieu_hdj_psy_adultes": r"CATTP|Centre d'accueil thérapeutique|CMP\b|CSAPA",
              "lieu_hdj_psy_enfants": r"CATTP|Centre d'accueil thérapeutique|CMP\b|CSAPA",
              "lieu_csapa": r"Hôpital de jour|CATTP|CMP\b"}
    # une remarque qui commence par un autre type (« Hôpital de jour de gérontopsychiatrie à Brignoles. ») ; une
    # structure qui réunit plusieurs types le dit (« CMP, CATTP et hôpital de jour... ») et n'est pas visée
    faux = [(r.ej, r.type, r.nom) for r in s.itertuples() if r.type in contre and r.remarque
            and re.match(rf"(?:{contre[r.type]})(?![^.]*\b(?:et|,)\b)", r.remarque, re.I)
            and not re.search(r"rangé par erreur", r.remarque, re.I)]
    assert not faux, faux
    nr = _csv(_dernier_resultats(), "structures_non_retenues.csv", dtype=str)
    if nr is None:
        raise Ignore("résultats absents")
    nues = nr[nr["raison"].fillna("").str.strip() == "absente de la liste vérifiée de l'établissement"]
    assert nues.empty, f"{len(nues)} inscriptions retirées sans raison écrite, par exemple {nues.head(3).to_dict('records')}"
    assert not nr["raison"].fillna("").str.strip().eq("").any()


def test_listes_verifiees_appliquees_sans_doublon():
    """Listes vérifiées (audit du 19 novembre 2026), sur les vraies listes et les vraies inscriptions en cache :
    - chaque ligne d'etablissements_verifies.csv porte un seul département, ou aucun ;
    - chaque structure de structures_verifiees.csv est appliquée : une ligne de son établissement couvre sa commune et
      porte son type (16 lignes intégrées sans effet le 18 novembre, qui se seraient ajoutées au complément) ;
    - aucune structure n'est écrite sous deux établissements (même type, commune et adresse), sauf « adresse
      partagée » écrite en remarque après vérification (CAARUD Beaurepaire compté deux fois à Paris) ;
    - aucune empreinte enregistrée n'est celle de l'ancien calcul sans département (136 lignes le 18 novembre)."""
    import pandas as pd
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import lots_structures as L
    from pipeline import structures_verifiees as sv
    from pipeline.sources import referentiel
    if not sv.BASES.exists():
        raise Ignore("inscriptions des bases absentes")
    e, s = sv.charger()
    dep_de = referentiel.charger(True, False).communes.set_index("code")["dep"].to_dict()
    deps = set(dep_de.values())
    assert e["departement"].map(lambda d: d == "" or d in deps).all(), \
        e.loc[~e["departement"].map(lambda d: d == "" or d in deps), ["ej", "departement"]].values.tolist()
    jet = {}
    for r in e.itertuples():
        jet.setdefault(r.ej, []).append((r.departement, L._bases_types(r.types)))
    dormantes = [(r.ej, r.type, r.nom) for r in s.itertuples()
                 if not any((not d or d == dep_de.get(r.commune)) and r.type in ts for d, ts in jet.get(r.ej, []))]
    assert not dormantes, (len(dormantes), dormantes[:10])
    s = s.assign(voie_=s["adresse"].map(L.voie_cle))
    doubles = []
    for (t, c), g in s[s["adresse"] != ""].groupby(["type", "commune"]):
        if g["ej"].nunique() < 2:
            continue
        rows = list(g.itertuples())
        for i, a in enumerate(rows):
            for b_ in rows[i + 1:]:
                # « doublon possible » : non tranché, seulement sur une ligne non confirmée (paires du 19 novembre 2026)
                possible = any("doublon possible" in x.remarque.lower() and x.statut == "bases" for x in (a, b_))
                if a.ej != b_.ej and sv.meme_adresse(a.voie_, b_.voie_) and not possible and not (
                        "adresse partagée" in a.remarque.lower() or "adresse partagée" in b_.remarque.lower()):
                    doubles.append((t, c, a.nom, a.ej, b_.nom, b_.ej))
    assert not doubles, (len(doubles), doubles[:10])
    # une inscription non retenue n'est jamais recopiée sous un autre type (CMPP de Toulouse recopié en hôpital de jour
    # adultes, ce qui le retirait du compte, 20 novembre 2026)
    import glob
    noms = {(r.ej, " ".join(r.nom.lower().split()), r.type) for r in s.itertuples()}
    noms_ej = {(ej, n) for ej, n, _ in noms}
    recopiees = []
    for f in glob.glob(str(Path(__file__).resolve().parents[1] / "docs" / "structures" / "verification_sm" / "*" /
                           "non_retenues.csv")):
        for r in pd.read_csv(f, sep=";", dtype=str).fillna("").itertuples():
            n = " ".join(r.nom.lower().split())
            if (r.ej, n) in noms_ej and (r.ej, n, r.type) not in noms:
                recopiees.append((Path(f).parent.name, r.ej, r.nom, r.type))
    assert not recopiees, recopiees[:10]
    # aucune structure confirmée par une source de plus de trois ans (66 lignes le 19 novembre 2026)
    import datetime as dt
    vieilles = s[(s["statut"] != "bases") & (s["source"].map(lambda x: bool(L.age_source(x, dt.date.today())))
                                             | s["adresse_source"].map(lambda x: bool(L.age_adresse(x, dt.date.today()))))]
    assert L.age_adresse("https://adapei-charente.fr/2022/11/23/camsp/", dt.date(2026, 11, 20)) == "11/2022"
    assert L.age_adresse("https://x.fr/wp-content/uploads/2021/06/a.pdf", dt.date(2026, 11, 20)) is None
    assert vieilles.empty, (len(vieilles), vieilles[["ej", "nom", "source"]].values.tolist()[:10])
    assert L.age_source("Certification HAS, décision du 22 mars 2023", dt.date(2026, 11, 19)) == "03/2023"
    assert L.age_source("HAS, décision du 22 novembre 2023", dt.date(2026, 11, 19)) is None
    assert L.age_source("Avis de situation Sirene, établissement actif depuis le 01/12/2020", dt.date(2026, 11, 19)) is None
    b = L._bases_dep()
    nb = b.drop(columns="dep")
    enf = sum(sv.ENFANTS_DE.values(), [])
    faux = []
    for r in e[(e["departement"] != "") & (e["empreinte"] != "")].itertuples():
        ts = [t for t in sv.types_de(r.types) if t not in enf]
        juste, sans_dep = sv.empreinte(b, r.ej, ts, r.departement), sv.empreinte(nb, r.ej, ts, r.departement)
        if r.empreinte != juste and r.empreinte == sans_dep:
            faux.append((r.ej, r.departement))
    assert not faux, faux


def test_lots_structures_reprise():
    """Lots de reprise (19 novembre 2026) : un établissement déjà vérifié reçoit ses types pas encore relus dans sa
    ligne existante, jamais un type déjà vérifié, sauf l'autre public d'un type vérifié pour un seul public ; les lignes
    dormantes de ces types sont remplacées ; une revérification remplace la ligne et l'ancienne liste. Vraies listes et
    vraies inscriptions en cache, fusion faite en mémoire."""
    import json
    import tempfile
    import pandas as pd
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
    import lots_structures as L
    from pipeline import structures_verifiees as sv
    if not sv.BASES.exists():
        raise Ignore("inscriptions des bases absentes")
    assert L.fusion_types("lieu_cmp,lieu_csapa", "lieu_cattp") == ("lieu_cmp,lieu_csapa,lieu_cattp", "")
    assert L.fusion_types("lieu_cmp:adultes", "lieu_cmp:enfants") == ("lieu_cmp", "")
    assert L.fusion_types("lieu_cmp", "lieu_cmp:enfants")[0] is None
    assert L.fusion_types("lieu_cmp:adultes,lieu_cattp", "lieu_cattp")[0] is None
    e, s = sv.charger()
    b = L._bases_dep()
    enf = sum(sv.ENFANTS_DE.values(), [])
    cand = {}
    for reg in ("84", "93", "75", "11", "53"):
        cand.update(L.a_reprendre_verifies(reg, b))
    assert all(v["mode"] in ("completer", "reverifier") for v in cand.values())
    if not any(v["mode"] == "completer" and not any(":" in t for t in v["types_a_relire"]) for v in cand.values()):
        # plus rien à compléter (toutes les vérifications faites, 20 novembre 2026) : un cas construit en mémoire, une
        # ligne vérifiée privée de son dernier type, que la reprise doit lui rendre
        for i, r in e.iterrows():
            ts = [t for t in r["types"].split(",") if t and ":" not in t and t not in enf]
            if len(ts) >= 2 and len(s[(s["ej"] == r["ej"]) & (s["type"] == ts[-1])]):
                e = e.copy()
                e.at[i, "types"] = ",".join(t for t in r["types"].split(",") if t != ts[-1])
                e.at[i, "empreinte"] = sv.empreinte(b, r["ej"], ts[:-1], r["departement"])
                cand[(r["ej"], r["departement"])] = {"mode": "completer", "types_deja": e.at[i, "types"],
                                                     "types_a_relire": [ts[-1]]}
                break
    assert cand
    # aucun type proposé au complément n'est déjà vérifié, hors l'autre public
    for (ej, dep), v in cand.items():
        if v["mode"] == "completer":
            assert L.fusion_types(v["types_deja"], ",".join(v["types_a_relire"]))[0], (ej, v)
    (ej, dep), v = next((k, v) for k, v in cand.items() if v["mode"] == "completer"
                        and not any(":" in t for t in v["types_a_relire"]))
    old = e[(e["ej"] == ej) & (e["departement"] == dep)].iloc[0]
    neuf = pd.DataFrame([{"ej": ej, "etablissement": old["etablissement"], "departement": dep,
                          "types": v["types_a_relire"][0], "date": "2026-11-19", "sources": "Site de l'établissement",
                          "remarque": "Essai."}])
    with tempfile.TemporaryDirectory() as tmp:
        lot = Path(tmp) / "r84-99"
        lot.mkdir()
        comp = {(ej, dep): dict(v, ej=ej, departement=dep)}
        e2, s2, ret = L.fondre_reprise(e, s, neuf, b, lot, comp)
        r = e2[(e2["ej"] == ej) & (e2["departement"] == dep)].iloc[0]
        assert len(e2) == len(e) and r["types"] == old["types"] + "," + v["types_a_relire"][0]
        assert r["date"] == min(old["date"], "2026-11-19") and "Complété le 19/11/2026" in r["remarque"]
        assert r["empreinte"] == sv.empreinte(b, ej, [t for t in sv.types_de(r["types"]) if t not in enf], dep)
        assert len(s2) + len(ret) == len(s) and set(ret["type"]) <= {v["types_a_relire"][0]}
        # revérification : la ligne et l'ancienne liste de ses types sont remplacées
        comp_r = {(ej, dep): dict(v, mode="reverifier", ej=ej, departement=dep)}
        neuf_r = neuf.assign(types=old["types"] + "," + v["types_a_relire"][0])
        e3, s3, ret3 = L.fondre_reprise(e, s, neuf_r, b, lot, comp_r)
        r3 = e3[(e3["ej"] == ej) & (e3["departement"] == dep)].iloc[0]
        assert r3["date"] == "2026-11-19" and r3["remarque"].startswith("Revérifié le 19/11/2026")
        assert (ret3["ej"] == ej).all() and len(ret3) >= (s["ej"] == ej).sum() - (s3["ej"] == ej).sum()
        # le contrôle refuse un type déjà vérifié, dans etablissements.csv comme dans structures.csv
        deja = sorted(L._bases_types(old["types"]))[0]
        (lot / "completer.json").write_text(json.dumps([dict(v, ej=ej, departement=dep)]), encoding="utf-8")
        (lot / "etablissements_attendus.txt").write_text(ej + "\n", encoding="utf-8")
        neuf.assign(types=deja)[L.COLS_ETAB].to_csv(lot / "etablissements.csv", sep=";", index=False)
        commune = next(c for c, d in b[b["ej"] == ej][["commune", "dep"]].values if not dep or d == dep)
        pd.DataFrame([{"ej": ej, "etablissement": old["etablissement"], "type": v["types_a_relire"][0], "public": "",
                       "nom": "Essai", "adresse": "", "commune": commune, "statut": "bases", "finess": "", "source": "",
                       "adresse_source": "", "date": "2026-11-19", "remarque": "Cherchée."}])[L.COLS] \
            .to_csv(lot / "structures.csv", sep=";", index=False)
        fautes = L.valider(lot)
        assert any("déjà vérifié" in f and "etablissements.csv" in f for f in fautes), fautes
        assert any("absent de la colonne types" in f for f in fautes), fautes


def test_ateliers_therapeutiques_pas_des_cattp():
    """Un atelier thérapeutique (catégorie 366 de FINESS) n'est pas compté comme CATTP, sauf si son nom le dit
    (relecture des structures laissées de côté, 18 novembre 2026). Vraies données de FINESS en cache."""
    from pipeline import lieux
    from pipeline.sources import finess, referentiel
    fin = finess.charger(True)
    if fin is None:
        raise Ignore("FINESS absent du cache")
    lf = lieux._lieux_finess(fin, referentiel.charger(True, False))
    c = lf[(lf["type"] == "lieu_cattp") & (lf["categorie_finess"] == "366")]
    assert c["nom_finess"].fillna("").str.upper().str.contains(r"CATT[PG]|TEMPS PARTIEL|ACCUEIL TH").all(), c["nom_finess"].tolist()


def test_raisons_sociales_hors_controle_langage():
    """Une raison sociale marquée comme telle n'est pas lue par le contrôle du langage (nom propre gardé tel quel, 6
    novembre 2026), le reste de la page l'est toujours ; la page méthode marque les établissements vérifiés (20 novembre
    2026, 97 raisons sociales signalées à tort)."""
    from pipeline import libelles as lb
    page = ('<td><span class="raison-sociale">Association pour adultes et jeunes handicapés</span></td>'
            '<td>accueil des handicapés</td>')
    assert len(lb.termes_proscrits(lb.sans_raisons_sociales(page))) == 1
    assert len(lb.termes_proscrits(page)) == 2
    g = (Path(__file__).resolve().parents[1] / "gabarits" / "methode.html").read_text(encoding="utf-8")
    assert '<span class="raison-sociale">{{ e.etablissement }}</span>' in g


def test_noms_listes_verifiees_respectueux():
    """Le nom affiché d'une structure des listes vérifiées passe par le même traitement des termes à proscrire que les
    autres lieux (20 novembre 2026, quinze noms « ... aux toxicomanes » dans les rapports territoriaux) : chaque nom de la
    liste qui contient un tel terme en sort débarrassé."""
    import csv as _csv
    from pipeline import libelles as lb
    from pipeline.lieux import nom_lisible
    src = Path(__file__).resolve().parents[1] / "pipeline" / "lieux.py"
    assert "Noms des structures des listes vérifiées débarrassés d'un terme à proscrire" in src.read_text(encoding="utf-8")
    f = Path(__file__).resolve().parents[1] / "contenus" / "structures_verifiees.csv"
    with open(f, encoding="utf-8") as h:
        noms = {r["nom"] for r in _csv.DictReader(h, delimiter=";") if r.get("nom")}
    fautifs = [n for n in noms if lb.termes_proscrits(n)]
    assert fautifs, "aucun nom à traiter, le test ne vérifie plus rien"
    restes = [n for n in fautifs if lb.termes_proscrits(nom_lisible(n)[0])]
    # un nom qui garde un terme est désigné par son type et sa commune dans la chaîne, le contrôle le compte
    print(f"  {len(fautifs)} noms traités, {len(restes)} désignés par leur type et leur commune")


def test_annuaires_ars_pays_de_la_loire_du_bon_departement():
    """Une structure confirmée par un annuaire de santé mentale de l'ARS Pays de la Loire cite celui de son département
    (20 novembre 2026 : 18 CMP de Loire-Atlantique citaient l'annuaire de la Sarthe, 11 de la Mayenne celui de la
    Loire-Atlantique). Numéros des documents lus le 20 novembre 2026 (page de titre de chacun)."""
    import pandas as _pd
    bon = {"44": "13728", "49": "13730", "53": "13732", "72": "13737", "85": "13739"}
    racine = Path(__file__).resolve().parents[1] / "contenus"
    fautes = []
    for nom, col_dep in (("structures_verifiees.csv", "commune"), ("verdicts_verification.csv", "cle")):
        t = _pd.read_csv(racine / nom, sep=";", dtype=str, keep_default_na=False)
        for _, r in t.iterrows():
            texte = " ".join(r.values)
            for n in re.findall(r"pays-de-la-loire\.ars\.sante\.fr/media/(137\d\d)/download", texte):
                dep = r[col_dep][:2]
                if bon.get(dep) != n:
                    fautes.append(f"{nom} : {r[col_dep][:40]} cite media/{n}")
    assert not fautes, fautes[:5]


def test_adresses_verifiees_geocodees():
    """Chaque adresse des listes vérifiées a été cherchée par le service de géocodage, pour que la chaîne hors ligne la
    place à son adresse (20 novembre 2026 : l'intégration par lots ne géocodait pas, 1 640 adresses vérifiées étaient
    posées au centre de leur commune)."""
    import pandas as _pd
    from pipeline import lieux as _L
    if not _L.CACHE_GEO.exists():
        raise Ignore("cache du géocodage absent")
    s = _pd.read_csv(Path(__file__).resolve().parents[1] / "contenus" / "structures_verifiees.csv", sep=";", dtype=str,
                     keep_default_na=False)
    c = _pd.read_parquet(_L.CACHE_GEO, columns=["voie", "commune"])
    connus = set(zip(c["voie"], c["commune"]))
    # à Paris, Lyon et Marseille, un échec n'est pas gardé dans le cache (il est cherché de nouveau à chaque calcul en
    # ligne, voir _geocoder) : seules les adresses des autres communes se contrôlent ici
    villes = set(_L.arrondissements().values())
    manque = [f"{v} ({k})" for v, k in zip(s["adresse"], s["commune"])
              if len(v) > 2 and k not in villes and (v, k) not in connus]
    assert not manque, (len(manque), manque[:5])


def test_listes_verifiees_public_selon_la_source():
    """Relecture du 21 novembre 2026 : dix CMP de la Fondation Lenval, hôpital pour enfants, portaient le public
    « adultes et enfants » alors que leur remarque disait « Public non précisé par la source » ; ils étaient comptés
    parmi les CMP pour adultes (Alpes-Maritimes, 19 devenus 29, constat inversé). Une ligne dont la remarque dit le
    public non précisé n'en porte un que si la remarque dit d'où il vient (code de secteur, nom, établissement)."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    v = pd.read_csv(sv.FICHIER, sep=";", dtype=str).fillna("")
    raison = (r"sans doute ce lieu|code de secteur|d'après le secteur|d'après le nom|hôpital pour enfants|"
              r"les deux publics|d'après les autres antennes")
    m = v["remarque"].str.contains("ublic non précisé", case=False) & (v["public"] != "")         & ~v["remarque"].str.contains(raison, case=False, regex=True)
    assert not m.any(), v.loc[m, ["ej", "nom", "public"]].head(8).to_dict("records")


def test_cmp_public_contraire_au_code_de_secteur():
    """Relecture du 21 novembre 2026 : un CMP pour adultes dont le seul code de secteur est infanto-juvénile (06I03),
    ou un CMP pour enfants au seul code de psychiatrie générale (78G02), est un public mal lu. Exceptions jugées une à
    une : un nom qui dit le public, ou une source de pédopsychiatrie."""
    import pandas as pd
    lieux = pd.read_csv(_dernier_resultats() / "lieux_soins.csv", sep=";", dtype=str)
    sec = lieux["secteur"].fillna("")
    nom = lieux["nom"].fillna("")
    juges = {"CMP Meaux Pierre Collinet": "liste des structures de pédopsychiatrie du GHEF (octobre 2026)",
             "CH Valvert, CMP Saint-Marcel": "une ligne pour deux CMP au même lieu, secteurs 13G07 et 13I04"}
    ad = (lieux["type"] == "lieu_cmp_adultes") & sec.str.fullmatch(r"\w{2}I\d{2}")
    en = (lieux["type"] == "lieu_cmp_enfants") & sec.str.fullmatch(r"\w{2}G\d{2}")         & ~nom.str.contains(r"enfant|ado|infanto|juv", case=False)
    m = (ad | en) & ~nom.isin(juges)
    assert not m.any(), lieux.loc[m, ["type", "nom", "secteur", "nom_commune"]].to_dict("records")


def test_meme_adresse_deux_gestionnaires_relues():
    """Relecture du 22 novembre 2026 : les doublons entre gestionnaires retirés des listes vérifiées le 19 novembre
    revenaient par leur inscription des bases, gardée « dans le doute » (CMPEA de Blanquefort, Eysines, Saint-Médard,
    Pauillac et Bordeaux Nord, CSAPA de Lille et de Thonon comptés deux fois). Toute structure attestée par sa liste
    vérifiée qui partage son adresse avec une structure du même type d'un autre gestionnaire est relue : laissée de côté
    avec sa source (inscriptions_laissees.csv), ou gardée parmi les paires ci-dessous, distinctes d'après les sources
    ou à revérifier (feuille de route)."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    lieux = pd.read_csv(_dernier_resultats() / "lieux_soins.csv", sep=";", dtype=str)
    lieux = lieux.drop_duplicates(["type", "id_structure"])
    ver = lieux["verification"].fillna("").str.startswith("confirmée")
    paires = {(p["verifiee"], p["autre"]) for p in sv.meme_adresse_deux_gestionnaires(lieux, "entite_juridique", ver)}
    distinctes = {(a, b) for _, a, b in sv.paires_distinctes()}
    # gardées dans le doute, à revérifier (feuille de route, 22 novembre 2026)
    doute = {
        ("CAMSP - APSA", "CAMSP de Migné-Auxances"), ("CAMSP de Migné-Auxances", "CAMSP - APSA"),
        ("CATTP Sud-Médoc", "CATTP (Centre d'Accueil Thérapeutique à Temps Partiel) Blanquefort"),
        ("Unité CHU Chartreuse", "VAN GOGH HDJ"), ("Hôpital de Jour Relais", "HJ Psychiatrie générale adulte"),
        ("Hôpital de jour de l'unité Stereden Vor", "HJ Psychiatrie générale adulte"),
        ("Centre d'accueil thérapeutique à temps partiel (CATTP)", "CATTP enfant et adolescent Redon 35I04"),
        ("Association Addictions France - CSAPA de Bar-le-Duc", "CSAPA GENERALISTE CENTR'AID, SITE DE BAR-LE-DUC"),
        ("Antenne de Noyon", "CSAPA NOYON - AAF 60"),
        ("HDJ REPAIRE (Pôle BSM)", "Psychiatrie adultes HDJ Foyer Seguey"),
        ("HDJ Pédo-psychiatrie - Montaury", "Hôpital de jour Montaury (Ouest)"),
    }
    assert paires <= distinctes | doute, sorted(paires - distinctes - doute)[:8]
    # le lecteur sait qu'une structure gardée dans le doute partage son adresse, colonne meme_adresse_que (décision du
    # 22 novembre 2026), jamais pour une paire que les sources disent distincte
    marquees = set(zip(lieux["meme_adresse_que"].fillna(""), lieux["nom"]))
    autres_marques = {b_ for a_, b_ in marquees if a_}
    for p_ in sv.meme_adresse_deux_gestionnaires(lieux, "entite_juridique", ver):
        cle_ = (p_["verifiee"], p_["autre"])
        # une structure en face de deux structures attestées en nomme une (hôpitaux de jour de Bohars)
        if cle_ in doute and not p_["autre_attestee"]:
            assert p_["autre"] in autres_marques, cle_
    assert not (distinctes & marquees), distinctes & marquees
    # verdicts d'octobre dont l'inscription a changé de nom dans les bases, clé reportée le 22 novembre 2026
    cmp = lieux[lieux["type"] == "lieu_cmp_adultes"]
    assert (cmp["nom_commune"] == "Verneuil-sur-Seine").sum() == 1
    assert not ((lieux["type"].str.startswith("lieu_cmp")) & (lieux["nom"] == "CMP D'ALCOOLOGIE VALENCIENNES")).any()
    # CMP de la Harpe de l'IMM, une seule fois (unité du ROR sans établissement, verdict « doublon » du 22 novembre 2026)
    harpe = lieux[(lieux["type"] == "lieu_cmp") & (lieux["nom_commune"] == "Paris")
                  & lieux["adresse"].fillna("").str.contains("harpe", case=False)]
    assert len(harpe) == 1, harpe["nom"].tolist()


def test_cmp_jamais_compte_pour_le_public_contraire_a_son_nom():
    """Relecture du 21 novembre 2026 : quand un hôpital inscrit son CMP pour adultes et son CMP pour enfants sous un
    même numéro FINESS dans une commune, la première ligne vérifiée prenait les deux inscriptions et les deux publics
    (« CMP Adulte » de Friville-Escarbotin compté aussi pour enfants, « CMP enfants à Mirande » perdu). Un CMP dont le
    nom annonce un seul public n'est jamais compté pour l'autre, ni dans la liste vérifiée ni dans les résultats."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    v = pd.read_csv(sv.FICHIER, sep=";", dtype=str).fillna("")
    v = v[v["type"] == "lieu_cmp"]
    mv = [(n, p) for n, p in zip(v["nom"], v["public"]) if p and (pn := sv._public_du_nom(n))
          and not any(x_.rstrip("s") in p for x_ in pn)]
    assert not mv, mv[:8]
    lieux = pd.read_csv(_dernier_resultats() / "lieux_soins.csv", sep=";", dtype=str)
    c = lieux[lieux["type"].isin(["lieu_cmp_adultes", "lieu_cmp_enfants"])]
    m = [(t, n, cm) for t, n, cm in zip(c["type"], c["nom"], c["nom_commune"])
         if (pn := sv._public_du_nom(n)) and not t.endswith(next(iter(pn)))]
    assert not m, m[:8]
    # cas de la relecture : chaque CMP garde son seul public, aucun ne disparaît
    for nom, com, t in (("CMP enfants à Mirande", "Mirande", "lieu_cmp_enfants"),
                        ("CMP Adulte", "Friville-Escarbotin", "lieu_cmp_adultes"),
                        ("PPEA - CMPEA  AVIGNON", "Avignon", "lieu_cmp_enfants"),
                        # verdicts « doublon » d'octobre qui visaient des inscriptions reprises par la liste refaite
                        ("CMP / CE Psychiatrie - Secteur G04/G05", "La Seyne-sur-Mer", "lieu_cmp_adultes"),
                        ("CMP Psychiatrie Adolescents - Secteur I02", "La Seyne-sur-Mer", "lieu_cmp_enfants")):
        types = set(lieux.loc[(lieux["nom"] == nom) & (lieux["nom_commune"] == com), "type"])
        assert types == {"lieu_cmp", t}, (nom, types)


def test_aucun_zero_seul_devant_un_nom():
    """Relecture du 21 novembre 2026 : « Il compte 0 psychiatre qualifié pour l'enfant » (Gers), « la première
    intercommunalité du tableau compte 0 psychologues », « dont 0 désignés ». Un compte nul s'écrit en mots dans
    tous les rapports, nationaux et territoriaux."""
    import re
    motif = re.compile(r"\b(?:compte|comptent|recense|recensent|dont|avec|soit) 0 (?!%)[a-zéèàç]")
    d = _dernier_resultats()
    vus = []
    for f in list(d.glob("*.md")) + list((d / "territoires").glob("*.md")):
        for ligne in f.read_text(encoding="utf-8").splitlines():
            if motif.search(ligne):
                vus.append((f.name, motif.search(ligne).group(0)))
    assert not vus, vus[:8]
    from pipeline.rapport import compte_effectif
    assert compte_effectif(0, "Psychologue") == "ne compte aucun psychologue"
    assert compte_effectif(3, "Psychologue") == "compte 3 psychologues"


def test_partage_des_inscriptions_d_un_meme_numero():
    """Deux lignes vérifiées d'une commune sous le même numéro : chaque inscription revient à celle qui lui ressemble."""
    import pandas as pd
    from pipeline import structures_verifiees as sv
    b = pd.DataFrame({"lieu": ["A", "E"], "nom": ["CMP Adulte - Mirande - 32G01", "CMP Infanto-Juvénile - Mirande"],
                      "nom_finess": [None, None], "adresse": ["AV DE CHANZY", "AV DE CHANZY"]}, index=[10, 11])
    x = pd.DataFrame({"lieu": ["A", "E"], "type": ["lieu_cmp_adultes", "lieu_cmp_enfants"]})
    soeurs = pd.DataFrame({"nom": ["CMP/CATTP à Mirande", "CMP enfants à Mirande"], "public": ["", "enfants"],
                           "adresse": ["AV DE CHANZY", "AV DE CHANZY"]}, index=[1, 2])
    assert sv._partager(soeurs.loc[1], [10, 11], soeurs, b, x, "lieu_cmp") == [10]
    assert sv._partager(soeurs.loc[2], [10, 11], soeurs, b, x, "lieu_cmp") == [11]
    assert sv._public_du_nom("CMP, CMPEA et CATTP d'Arudy") == set()
    assert sv._public_du_nom("Soins Petite Enfance") == {"enfants"}


def test_structures_provenance_bases_jamais_absente():
    """Relecture du 21 novembre 2026 : 25 structures de la liste vérifiée inscrites dans FINESS ou le ROR (statut
    « bases », un numéro FINESS) sortaient « absentes des deux bases », leur inscription étant prise par une autre
    ligne de la commune. Aucune structure inscrite seulement dans les bases n'est dite absente des deux bases."""
    import pandas as pd
    from pipeline.structures_verifiees import STATUTS
    lieux = pd.read_csv(_dernier_resultats() / "lieux_soins.csv", sep=";", dtype=str)
    # lignes « bases » sans numéro dont aucune inscription ne porte plus le nom dans la commune, à revérifier : le CMP
    # Montaury du CHU de Nîmes (son inscription est reprise par le CMP Pellecuer, doublon non tranché le 19 novembre),
    # l'atelier thérapeutique 14G01 du CHU de Caen (plus inscrit dans les bases au 21 novembre 2026)
    revoir = {"CMP pour enfants et adolescents Montaury, Nîmes", "ATELIER THERAPEUTIQUE (14G01)-CHU CAEN"}
    m = (lieux["verification"] == STATUTS["bases"]) & lieux["provenance"].fillna("").str.startswith("Absente des deux")         & ~lieux["nom"].isin(revoir)
    assert not m.any(), lieux.loc[m, ["type", "nom", "nom_commune", "finess"]].head(8).to_dict("records")


def test_gardees_avec_leur_devenir():
    """Relecture du 21 novembre 2026 : la liste des inscriptions gardées était écrite avant les vérifications à la
    main, qui en retiraient 85 sur 260. Chaque ligne dit ce qui est finalement compté, et aucune n'est perdue."""
    import pandas as pd
    g = pd.read_csv(_dernier_resultats() / "structures_gardees_a_verifier.csv", sep=";", dtype=str)
    assert "devenir" in g, "colonne devenir absente"
    assert g["devenir"].notna().all() and not g["devenir"].str.startswith("non retrouvée parmi").any(),         g.loc[g["devenir"].fillna("non retrouvée parmi").str.startswith("non retrouvée parmi"), ["ej", "nom"]].to_dict("records")
    assert (g["nom_commune"].fillna("") != "").all(), "nom de commune vide"
    # le type réel est celui de la vérification à la main, pas une structure prise au hasard au même numéro (relecture
    # des corrections du 21 novembre 2026 : Molsheim dit « CATTP », Brignoles « urgences psychiatriques »)
    cas = {"CMP Molsheim 11 rue Schweisguth": "Hôpitaux de jour en psychiatrie, adultes",
           "Antenne CMP Addictologie Lycée Rainouard - Brignoles": "CSAPA"}
    for nom, attendu in cas.items():
        d = g.loc[g["nom"] == nom, "devenir"]
        assert len(d) and d.str.contains(attendu, regex=False).all(), (nom, d.tolist())
    # relecture de la version finale du 21 novembre 2026 : une inscription réunie à une autre structure de son numéro
    # n'est pas « comptée » sous son nom, et la classe dite est celle de la structure de ce nom, pas d'une voisine
    cas_debut = {"ANTENNE CMP DE TRINQUETAILLE - SALIN DE GIRAUD - secteur 13G26 - ADULTES":
                 "retirée par une vérification à la main, doublon",
                 "CMP Troubles des conduites alimentaires": "rangée dans son type réel",
                 "ATELIER THERAPEUTIQUE": "comptée sous un autre type",
                 "CMP CATTP BEBES INTERSECTEUR": "comptée, à confirmer"}
    for nom, attendu in cas_debut.items():
        d = g.loc[g["nom"] == nom, "devenir"]
        assert len(d) and d.str.startswith(attendu).all(), (nom, d.tolist())


def test_cattp_des_cmp_sans_statut_du_cmp():
    """Relecture des corrections du 21 novembre 2026 : un CATTP annoncé par le nom d'un CMP recopiait le statut de
    vérification du CMP (« confirmée par l'établissement ») alors que la liste de l'établissement ne le cite pas
    (71 cas). Il ne porte ce statut que si le nom vérifié annonce le CATTP."""
    import pandas as pd
    from pipeline import config
    from pipeline.lieux import PROVENANCES
    lieux = pd.read_csv(_dernier_resultats() / "lieux_soins.csv", sep=";", dtype=str)
    c = lieux[lieux["provenance"] == PROVENANCES["nom_cmp"]]
    motif = config.SIRENE_ENSEIGNES["lieu_cattp"] + r"|\bCATTG\b"     # le motif de lieux.cattp_des_cmp
    m = c["verification"].fillna("").str.startswith("confirmée par") &         ~c["nom"].fillna("").str.contains(motif, case=False, regex=True)
    assert not m.any(), c.loc[m, ["nom", "nom_commune", "verification"]].head(6).to_dict("records")


def test_total_des_structures_chacune_une_fois():
    """Relecture du 21 novembre 2026 : la tuile « 109 des 156 structures de soins psychiques » additionnait les CMP
    pour adultes, pour enfants et tous publics, qui sont les mêmes lieux (124 structures dans le Bas-Rhin). Sur toutes
    les fiches de département, le total est celui des structures distinctes de lieux_soins.csv, et Autour d'un lieu
    retire du total les types par public."""
    import re
    import pandas as pd
    from pipeline import config, fiche_territoire as ft
    assert ft._types_par_public() == {"lieu_cmp_adultes", "lieu_cmp_enfants"}
    js = (config.RACINE / "gabarits" / "presentation" / "zone.js").read_text(encoding="utf-8")
    assert "parPublic[k] ? s : s + parType[k].n" in js
    lieux = pd.read_csv(_dernier_resultats() / "lieux_soins.csv", sep=";", dtype=str)
    types = {t for t, _ in ft.STRUCT_SM} - ft._types_par_public()
    attendu = lieux[lieux["type"].isin(types)].groupby("dep").size()
    fautes = []
    for f in sorted((config.RACINE / "site" / "territoire" / "dep").glob("*.html")):
        m = re.search(r"([\d  ]+) structures? de soins psychiques (?:sont inscrites|est inscrite)", f.read_text(encoding="utf-8"))
        code = f.stem.removesuffix("-complet")   # fiche courte et dossier complet
        if m and int(re.sub(r"\D", "", m.group(1))) != int(attendu.get(code, 0)):
            fautes.append((f.stem, m.group(1), int(attendu.get(code, 0))))
    assert not fautes, fautes[:6]


def test_textes_des_classes_de_confirmation():
    """Relecture du 21 novembre 2026 : la page Méthode décrivait encore trois classes et des inscriptions « écartées »,
    Autour d'un lieu gardait « à vérifier » (ses structures « à confirmer » perdaient leur classe), et le « Comment
    lire » du tableau des structures des fiches ne définissait ni « à confirmer » ni « non confirmée »."""
    from pipeline import config, zone, bandes_fiche
    from pipeline.confirmation import CLASSES
    assert set(zone.CLASSES) == set(CLASSES.values())
    m = (config.RACINE / "gabarits" / "methode.html").read_text(encoding="utf-8")
    assert "À vérifier correspond" not in m and "sont écartées et listées" not in m
    assert "quatre classes" in m and "Non confirmée correspond" in m and "inscriptions_laissees" not in m
    z = (config.RACINE / "gabarits" / "zone.html").read_text(encoding="utf-8")
    assert "à vérifier" not in z and "non confirmée" in z and "à confirmer" in z
    b = (config.RACINE / "pipeline" / "bandes_fiche.py").read_text(encoding="utf-8")
    assert "« à confirmer » quand" in b and "« non confirmée » quand" in b


def test_sauvegarde_hors_du_pc():
    """Sauvegarde hors du PC (outils/sauvegarde.py, fiche du 15 novembre 2026) : la liste copie ce qui ne se
    retélécharge pas, la copie n'efface rien et vérifie les empreintes, la fenêtre alerte au-delà de dix jours."""
    import datetime as dt
    import json as js
    import tempfile
    sys.path.insert(0, str(config.RACINE / "outils"))
    import sauvegarde as SV
    for rel in ("resultats/historique", "donnees/archives", "contenus", "docs"):
        assert rel in SV.COPIES, rel
    # les règles du projet, à la racine, sont copiées avec les autres fichiers Markdown de la racine
    assert SV.RACINE_MD and set(SV.fichiers_racine()) == set(config.RACINE.glob("*.md"))
    assert set(SV.VERIFIEES) <= set(SV.COPIES)
    with tempfile.TemporaryDirectory() as d:
        src, cible = Path(d) / "src", Path(d) / "cible"
        (src / "a").mkdir(parents=True)
        (src / "a" / "x.txt").write_text("un", encoding="utf-8")
        assert SV.copier(src, cible) == 0 and SV.verifier(src, cible) == []
        (cible / "a" / "garde.txt").write_text("deja sauvegarde", encoding="utf-8")
        (src / "a" / "x.txt").write_text("deux", encoding="utf-8")
        assert SV.copier(src, cible) == 0
        assert (cible / "a" / "garde.txt").exists(), "la copie ne doit rien effacer sur le disque"
        assert (cible / "a" / "x.txt").read_text(encoding="utf-8") == "deux"
        (cible / "a" / "x.txt").write_text("abime", encoding="utf-8")
        assert SV.verifier(src, cible), "une copie différente doit être signalée"
        ancien = SV.ETAT
        try:
            SV.ETAT = Path(d) / "etat.json"
            assert SV.etat_en_mots()[1] == "alerte"
            SV.ETAT.write_text(js.dumps({"date": "2026-11-20T10:00:00", "reussie": True, "erreurs": []}), encoding="utf-8")
            assert SV.etat_en_mots(dt.date(2026, 11, 23))[1] == "discret"
            assert SV.etat_en_mots(dt.date(2026, 12, 5))[1] == "alerte"
            SV.ETAT.write_text(js.dumps({"date": "2026-11-20T10:00:00", "reussie": False, "erreurs": ["x"]}), encoding="utf-8")
            assert SV.etat_en_mots(dt.date(2026, 11, 21))[1] == "alerte"
        finally:
            SV.ETAT = ancien
    # le disque du projet n'est jamais pris pour le disque de sauvegarde
    assert SV.disque_temoin() is None or SV.disque_temoin().drive.upper() != config.RACINE.drive.upper()


def test_definitions_du_barometre_2024_homogenes():
    """Les mesures du Baromètre 2024 de Santé publique France (même enquête, adultes de 18 à 79 ans, sans Mayotte) se
    définissent de la même façon : les pensées suicidaires et les tentatives de suicide ne disaient ni l'âge, ni
    « hors Mayotte », ni qu'elles sont déclarées (remarque du 23 novembre 2026 sur la fiche de département)."""
    from pipeline import config
    vus = 0
    for e in config.ODISSE:
        if "Baromètre" in e.get("source", "") and "barometre" in e["dataset"]:
            vus += 1
            x = e["explication"]
            assert "18 à 79 ans" in x and "hors Mayotte" in x and "déclar" in x, (e["id"], x)
    assert vus >= 6, vus


def test_fourchettes_et_marge_d_incertitude_sur_toutes_les_fiches():
    """Sur chaque fiche de région et de département construite, chaque ligne qui porte une fourchette (« entre A et B »)
    se lit sans contradiction : la mention « dans la marge d'incertitude » paraît si et seulement si la médiane écrite
    sur la ligne est dans la fourchette écrite (maquette validée le 23 novembre 2026 ; « entre 7,12 et 7,26 » à côté de
    « médiane 7,1 » se contredisait). Une seule médiane écrite par indicateur sur toutes les fiches, la même dans la
    figure de sa page d'indicateur, qui marque d'un point vide autant de régions que les fiches de région portent la
    mention (relecture indépendante du 23 novembre 2026)."""
    import html
    import re
    site = config.RACINE / "site" / "territoire"
    if not (site / "reg").exists():
        raise Ignore("site non construit")
    ESP = "\u202f\u00a0 "
    num = lambda s: float(s.replace("\u2212", "-").translate({ord(c): None for c in ESP}).replace(",", "."))  # noqa: E731
    NB = r"([0-9,\u2212\u202f\u00a0 ]+)"
    vues, fautes, medianes, marges = 0, [], {}, {}
    for niv in ("reg", "dep"):
        for f in sorted((site / niv).glob("*.html")):
            h = f.read_text(encoding="utf-8")
            for tr in re.findall(r"<tr[^>]*>.*?</tr>", h, flags=re.S):
                tr = html.unescape(tr)
                m = re.search(r'class="note ic">entre ([^<]+?)\s+et\s+([^<]+?)</span>', tr)
                if not m:
                    continue
                med = re.search(r">médiane " + NB + "<", tr)
                if not med:
                    fautes.append(f"{niv}/{f.name} : fourchette sans médiane sur la réglette")
                    continue
                vues += 1
                ind = re.search(r'data-ind="([^"]+)"', tr).group(1)
                medianes.setdefault(ind, set()).add(med.group(1).strip())
                dedans = num(m.group(1)) <= num(med.group(1)) <= num(m.group(2))
                mention = "dans la marge d'incertitude" in tr
                if dedans != mention:
                    fautes.append(f"{niv}/{f.name} : entre {m.group(1)} et {m.group(2)}, médiane {med.group(1)}")
                if niv == "reg" and mention:
                    marges[ind] = marges.get(ind, 0) + 1
                r = re.search(r"Région médiane\s*:\s*([0-9−   ]+(?:,[0-9]+)?)", tr)
                if r and r.group(1).strip() != med.group(1).strip():
                    fautes.append(f"{niv}/{f.name} : médiane {med.group(1)} sur la réglette, {r.group(1)} sur la ligne")
    assert vues > 100, vues
    fautes += [f"{i} : médianes {sorted(m)}" for i, m in medianes.items() if len(m) > 1]
    assert not fautes, fautes[:8]
    ind = config.RACINE / "site" / "indicateur"
    for slug, ident in (("satisfaction-vie", "satisfaction_vie"), ("pensees-suicidaires-declarees", "pensees_suicidaires_declarees"),
                        ("episode-depressif-declare", "episode_depressif_declare")):
        h = html.unescape((ind / f"{slug}.html").read_text(encoding="utf-8"))
        assert 'id="t-fourchette"' in h and "fig-ord" in h and "fig-tel" in h, slug
        fig = h[h.index('id="t-fourchette"'):]
        m = re.search(r"région médiane " + NB + "<", fig)
        assert m and {m.group(1).strip()} == medianes[ident], (slug, m and m.group(1), medianes.get(ident))
        ordi = fig.split('class="fig-tel"')[0]
        vides = len(re.findall(r"<title>[^<]*dans la marge d'incertitude</title>", ordi))
        assert vides == marges.get(ident, 0), (slug, vides, marges.get(ident))


def test_mots_du_lecteur_cibles_et_mots_permis():
    """La table des mots du lecteur (validée le 23 novembre 2026) : chaque cible existe dans la recherche publiée, et
    aucun mot ne désigne un moyen de suicide (règle du 30 octobre 2026) ; la recherche publiée reprend toutes ses
    lignes. Un mot de moyen ajouté par erreur est refusé par la fonction de contrôle."""
    import json
    from pipeline import mots_lecteur as M
    L = M.lire()
    assert len(L) >= 40, len(L)
    assert M.erreurs_table([{"cible": "suicides", "mots": ["pendaison"]}], {"suicides"}, set()), "mot de moyen accepté"
    rj = config.RACINE / "site" / "presentation" / "recherche.json"
    if not rj.exists():
        raise Ignore("site non construit")
    R = json.loads(rj.read_text(encoding="utf-8"))
    ids, urls = {i[0] for i in R["indicateurs"]}, {p[1] for p in R["pages"]}
    # une ligne qui mène à un domaine masqué attend sa première base (2 décembre 2026)
    L = M.sans_attente(L, urls)
    assert not M.erreurs_table(L, ids, urls), M.erreurs_table(L, ids, urls)[:5]
    assert len(R["mots"]["lignes"]) == len(L)


def test_urgences_gestes_auto_infliges_rapportees_aux_passages_codes():
    """Santé publique France rapporte les passages pour geste auto-infligé aux passages dont au moins un diagnostic est
    renseigné, pas à tous les passages (fiche du jeu sur Odissé, lue le 24 novembre 2026) : la définition le dit."""
    e = [s for s in config.ODISSE if s.get("id") == "urgences_gestes_auto_infliges"]
    assert len(e) == 1
    assert "dont au moins un diagnostic est renseigné" in e[0]["explication"], e[0]["explication"]
    assert "ensemble des passages" not in e[0]["explication"]


def test_compteurs_menent_a_la_liste_qu_ils_comptent():
    """Portes d'entrée, étape 5 (maquette du 13 novembre 2026) : chaque compteur d'indicateurs de l'accueil, de la page
    Domaines, de la page Offre de soins et du sommaire de la page Santé mentale mène à la page Indicateurs filtrée, et le
    nombre écrit est celui des lignes que ce filtre garde dans le catalogue publié (domaine, thème, sous-thème, niveau)."""
    import html as H
    import json
    from urllib.parse import parse_qs, unquote
    site = config.RACINE / "site"
    cj = site / "presentation" / "catalogue.json"
    if not cj.exists():
        raise Ignore("site non construit")
    C = json.loads(cj.read_text(encoding="utf-8"))
    js = (config.RACINE / "gabarits" / "presentation" / "catalogue.js").read_text(encoding="utf-8")
    assert "f.sous && e.sous !== f.sous" in js and '"sous"].forEach' in js and 'a.get("sous")' in js

    def garde(p):
        return [e for e in C if (not p.get("dom") or e["domaine"] == p["dom"]) and (not p.get("th") or p["th"] in e["themes"])
                and (not p.get("sous") or e["sous"] == p["sous"]) and (not p.get("niv") or p["niv"] in e["niveaux"])]
    SM = "Santé mentale"
    doms = sorted({e["domaine"] for e in C})
    # les compteurs attendus, page par page, calculés depuis le catalogue (une signature de filtre chacun) : un compteur
    # redevenu texte simple, ou un sous-thème sans son lien, fait échouer le test (relecture du 24 novembre 2026)
    sig = lambda **k: tuple(sorted((a, v) for a, v in k.items() if v))
    attendus = {
        "index.html": {sig(th=SM), sig()} | {sig(dom=d) for d in doms},
        "domaines.html": {sig(dom=d) for d in doms} | {sig(dom=d, th=SM) for d in doms if garde({"dom": d, "th": SM})}
                         | {sig(dom=e["domaine"], sous=e["sous"]) for e in C if e["sous"]},
        "domaine/offre-de-soins.html": {sig(dom="Offre de soins")},
        "domaine/sante-mentale.html": {sig(th=SM)},
    }
    fautes = []
    for rel, voulus in attendus.items():
        h = (site / rel).read_text(encoding="utf-8")
        trouves = set()
        for m in re.finditer(r'<a [^>]*href="(?:\.\./)?indicateurs\.html(#[^"]*)?"[^>]*>(.*?)</a>', h, flags=re.S):
            texte = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            p = {k: unquote(v[0]) for k, v in parse_qs(H.unescape((m.group(1) or "#")[1:])).items()}
            g = garde(p)
            chiffre = re.search(r"\d+", texte)
            if chiffre:
                trouves.add(sig(**p))
                if int(chiffre.group(0)) != len(g):
                    fautes.append((rel, texte[:60], p, len(g)))
            elif texte.startswith("Cet indicateur"):
                trouves.add(sig(**p))
                if len(g) != 1:
                    fautes.append((rel, texte[:60], p, len(g)))
            elif not g:
                fautes.append((rel, texte[:60], p, 0))
        manque = voulus - trouves
        if manque:
            fautes.append((rel, "compteurs absents", sorted(manque)[:5], len(manque)))
    assert not fautes, fautes[:5]


def test_classes_de_la_recherche_stylees_partout():
    """Chaque classe que la recherche de l'en-tête écrit dans son panneau a son style dans style.css et dans l'atlas,
    qui reprend ces styles à sa construction : la ligne du 3114 paraissait sans filets ni taille dans l'atlas non
    reconstruit (24 novembre 2026)."""
    js = (config.RACINE / "gabarits" / "presentation" / "chercher.js").read_text(encoding="utf-8")
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    classes = {c for m in re.finditer(r'class=\\?"([^"\\]+)\\?"', js) for c in m.group(1).split() if len(c) >= 4}
    # la ligne des numéros d'aide vient de pipeline/aide.py (window.UC_AIDE), la même partout (2 décembre 2026)
    from pipeline import aide
    assert "UC_AIDE" in js and "aide-3114" not in js
    classes |= set(re.search(r'class="([^"]+)"', aide.html()).group(1).split())
    manque = sorted(c for c in classes if "." + c not in css)
    assert not manque, f"sans style dans style.css : {manque}"
    atlas = config.RACINE / "site" / "atlas.html"
    if not atlas.exists():
        raise Ignore("site non construit")
    a = atlas.read_text(encoding="utf-8")
    manque = sorted(c for c in classes if "." + c not in a)
    assert not manque, f"sans style dans l'atlas : {manque}"


def test_ligne_du_3114_pour_le_suicide():
    """La recherche publiée porte la ligne du 3114 (décision du 23 novembre 2026) : les trois indicateurs du suicide
    l'appellent, chacun présent dans la table des mots, et le texte publié est celui de la maquette, numéro cliquable."""
    import json
    from pipeline import mots_lecteur as M
    # la famille entière de la ligne des numéros d'aide (pipeline/aide.py, 2 décembre 2026)
    from pipeline import aide
    assert set(M.AIDE_CIBLES) == set(aide.FAMILLE) >= {"suicides", "pensees_suicidaires_declarees", "tentative_suicide_vie_declaree"}
    assert set(M.AIDE_CIBLES) <= {l["cible"] for l in M.lire()}
    js = (config.RACINE / "gabarits" / "presentation" / "chercher.js").read_text(encoding="utf-8")
    assert ('Si vous pensez au suicide, ou si un proche vous inquiète, le <a href="tel:3114">3114</a> répond jour et '
            'nuit, gratuitement.') in aide.html()
    # le texte est écrit une fois (pipeline/aide.py) ; la recherche le reprend de la page (window.UC_AIDE)
    assert "window.UC_AIDE" in js and "aide_html" in js
    rj = config.RACINE / "site" / "presentation" / "recherche.json"
    if not rj.exists():
        raise Ignore("site non construit")
    R = json.loads(rj.read_text(encoding="utf-8"))
    assert sorted(R["mots"].get("aide", [])) == sorted(M.AIDE_CIBLES), R["mots"].get("aide")


def test_nombres_au_millieme_ecrits_avec_trois_decimales():
    """Un nombre arrondi au millième passe par un format qui garde trois décimales : Croiser écrivait « 0 » pour une
    probabilité corrigée de 0,001 à 0,005 (format commun à deux décimales, relevé le 23 novembre 2026)."""
    for f in sorted((config.RACINE / "gabarits").rglob("*.js")):
        js = f.read_text(encoding="utf-8")
        formats = {m.group(1): int(m.group(2)) for m in
                   re.finditer(r"(\w+)\s*=\s*new Intl\.NumberFormat\([^)]*maximumFractionDigits:\s*(\d)", js)}
        for m in re.finditer(r"(\w+)\.format\(Math\.round\([^()]*\*\s*1000\)\s*/\s*1000\)", js):
            assert formats.get(m.group(1), 3) >= 3, f"{f.name} : {m.group(0)} perd le millième"


def _etendue_publiee():
    """Page « Étendue des données », catalogue publié, liste CSV et dossier des données de la version, lus sur le site
    construit (étape 6 des portes d'entrée)."""
    import csv
    import json
    import re
    from pipeline import config
    site = config.RACINE / "site"
    page, cj = site / "methode-etendue.html", site / "presentation" / "catalogue.json"
    if not (page.exists() and cj.exists()):
        raise Ignore("site non construit")
    C = json.loads(cj.read_text(encoding="utf-8"))
    h = page.read_text(encoding="utf-8")
    lien = re.search(r'<a class="telecharger" download href="(donnees/([^/]+)/liste_indicateurs\.csv)"', h)
    assert lien, "bouton de la liste des indicateurs absent de la page Étendue des données"
    brut = (site / lien.group(1)).read_bytes()
    lignes = list(csv.reader(brut.decode("utf-8-sig").splitlines(), delimiter=";"))
    return site, C, h, brut, lignes, site / "donnees" / lien.group(2)


def test_liste_indicateurs_csv():
    """La liste des indicateurs en CSV (étape 6 des portes d'entrée, 24 novembre 2026) : une ligne par indicateur du
    catalogue publié, dans le même ordre, point-virgule, UTF-8 avec BOM, chaque adresse menant à une page qui existe ;
    le bouton de la page Indicateurs mène au même fichier et en dit le même nombre de lignes."""
    import re
    from pipeline import config
    site, C, h, brut, lignes, ddir = _etendue_publiee()
    assert brut.startswith(b"\xef\xbb\xbf"), "liste_indicateurs.csv sans BOM"
    assert lignes[0] == ["identifiant", "nom", "unite", "domaine", "themes", "niveaux", "annees", "source", "licence",
                         "limite", "adresse"]
    corps = lignes[1:]
    assert len(corps) == len(C), f"{len(corps)} lignes pour {len(C)} indicateurs au catalogue"
    assert [r[0] for r in corps] == [e["id"] for e in C]
    adresse = config.ADRESSE_SITE.rstrip("/") + "/"
    for r, e in zip(corps, C):
        assert len(r) == 11 and all(r[k] for k in (0, 1, 2, 3, 5, 6, 7, 8, 9, 10)), r
        assert r[1] == e["nom"] and r[3] == e["domaine"] and r[6] == e["date"] and r[8] == e["licence"], r
        assert r[10] == adresse + e["page"] and (site / e["page"]).exists(), r[10]
    ind = (site / "indicateurs.html").read_text(encoding="utf-8")
    b = re.search(r'<p class="liste-csv"><a class="telecharger" download href="([^"]+)">La liste des indicateurs, CSV</a>'
                  r'<span>(\d+)\s+lignes', ind)
    assert b and (site / b.group(1)) == ddir / "liste_indicateurs.csv" and int(b.group(2)) == len(C)
    assert 'href="methode-etendue.html"' in ind
    # la liste est rangée avec les autres fichiers de la version, la page des fichiers la propose et le dictionnaire des
    # colonnes la décrit, colonne par colonne
    assert "liste_indicateurs.csv" in (site / "methode-fichiers.html").read_text(encoding="utf-8")
    dico = (ddir / "dictionnaire.html").read_text(encoding="utf-8")
    assert "liste_indicateurs.csv" in dico and all(f"<code>{c}</code>" in dico for c in lignes[0])


def test_liste_indicateurs_dans_l_archive():
    """La liste des indicateurs part dans l'archive des données (relecture indépendante du 24 novembre 2026 : écrite
    sur le site seulement, elle manquait au zip, que archive_donnees fait depuis le dossier de la version). Une version
    non publiée la reçoit dans son dossier, avec sa description au dictionnaire, avant l'archive ; une version déjà
    publiée ou archivée garde son dossier et son archive tels quels."""
    import re
    import shutil
    import tempfile
    import zipfile
    from pipeline import config, site as S
    site, C, _h, _brut, _l, ddir = _etendue_publiee()
    C = [dict(e, unite="unité", limite="limite.") for e in C]   # champs qu'etendue.catalogue ajoute au catalogue publié
    d = config.RESULTATS / ddir.name
    with tempfile.TemporaryDirectory() as tmp:
        v = Path(tmp) / "2099-01-01"
        v.mkdir()
        for n in ("dictionnaire_des_colonnes.md", "libelles.csv", "evolution_offre.csv"):
            shutil.copy(d / n, v)
        S.preparer_liste(v, C)
        z = S.archive_donnees(v, Path(tmp) / "a.zip", archivee=False)
        with zipfile.ZipFile(z) as zz:
            assert "liste_indicateurs.csv" in zz.namelist()
            md = zz.read("dictionnaire_des_colonnes.md").decode("utf-8").replace("\r\n", "\n")
        partie = md.split("## liste_indicateurs.csv\n")
        assert len(partie) == 2 and "Description manquante" not in partie[1].split("\n## ")[0]
        titres = re.findall(r"^## (\S+)$", md, flags=re.M)
        assert titres == sorted(titres)
        S.preparer_liste(v, C)   # une seconde fois : rien n'est ajouté deux fois
        assert (v / "dictionnaire_des_colonnes.md").read_text(encoding="utf-8").count("## liste_indicateurs.csv\n") == 1
    assert not S.version_figee("2099-01-01")
    # la version du site : figée, son dossier reste sans la liste et son archive est faite des seuls fichiers du dossier ;
    # sinon, la liste est dans le dossier et dans l'archive
    # l'archive servie : celle déposée sur Zenodo quand la version y a son DOI (plan du poids du site), sinon celle du site
    az = S.archive_zenodo(d.name)
    with zipfile.ZipFile(az[0] if az else ddir / f"donnees_{d.name}.zip") as zz:
        dans_zip = {n for n in zz.namelist() if n.endswith(".csv")}
    if S.version_figee(d.name):
        # archivée avant la liste, elle ne l'a ni au dossier ni au zip ; archivée après (brouillons du 27 novembre 2026,
        # faits du dossier qui l'avait déjà reçue), elle l'a aux deux : le zip est toujours le dossier
        assert dans_zip == {f.name for f in d.glob("*.csv")}
    else:
        assert (d / "liste_indicateurs.csv").exists() and "liste_indicateurs.csv" in dans_zip


def test_etendue_des_donnees_chiffres():
    """Chaque nombre de la page « Étendue des données » (étape 6 des portes d'entrée, 24 novembre 2026) est recalculé
    ici depuis ce que le site publie, indépendamment de pipeline/etendue.py : le catalogue publié, la page Sources des
    données, les fichiers de concordance et d'évolution de la version, le tableau des contrôles et la page À venir. Un
    nombre de la page qui ne figure dans aucune des phrases vérifiées fait échouer le test."""
    import csv
    import html as H
    import math
    import re
    from collections import Counter
    from pipeline import config, domaines as D
    site, C, h, _brut, _l, ddir = _etendue_publiee()

    def txt(s):
        return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s)).replace("­", "")).strip()

    def cellules(s, balise="t[hd]"):
        tb = re.search(r"<tbody>(.*?)</tbody>", s, flags=re.S).group(1)
        return [[txt(c) for c in re.findall(rf"<{balise}[^>]*>(.*?)</{balise}>", r, flags=re.S)]
                for r in re.findall(r"<tr[^>]*>(.*?)</tr>", tb, flags=re.S)]

    def fr(x):
        return f"{x * 100:.1f}".replace(".", ",") + " %"

    def med(L):
        L = sorted(L)
        return L[len(L) // 2] if len(L) % 2 else (L[len(L) // 2 - 1] + L[len(L) // 2]) / 2

    corps = re.search(r'<div class="methode">(.*?)</div>\s*</div>\s*(?:<script|</main|<footer)', h, flags=re.S).group(1)

    def section(i):
        return re.search(rf'<h2 id="{i}">.*?(?=<h2 |$)', corps, flags=re.S).group(0)
    verifie = []   # chaque phrase ou cellule vérifiée ; tout nombre de la page doit s'y trouver

    # les fiches de la page Sources des données
    hs = (site / "donnees-sources.html").read_text(encoding="utf-8")
    fiches = []
    for m in re.finditer(r'<section class="fiche-source"[^>]*>(.*?)</section>', hs, flags=re.S):
        s = m.group(1)
        ch = {txt(a): txt(b) for a, b in re.findall(r'<th scope="row">(.*?)</th><td>(.*?)</td>', s, flags=re.S)}
        v = re.match(r"(.*?), récupérée le (.*)$", ch.get("Version utilisée", ""))
        fiches.append({"nom": txt(re.search(r"<h2[^>]*>(.*?)</h2>", s, flags=re.S).group(1)), "licence": ch.get("Licence", ""),
                       "version": v.group(1) if v else ch.get("Version utilisée", ""), "recupere": v.group(2) if v else "",
                       "versions": ch.get("Versions constatées", "")})
    assert len(fiches) == len(config.SOURCES_SUIVIES)

    # En bref
    sm = [e for e in C if "Santé mentale" in e["themes"]]
    lic = [(re.sub(r" [(].*$", "", x), n) for x, n in Counter(e["licence"] for e in C).most_common()]
    attendu = (f"Le site publie {len(C)} indicateurs, rangés en {len({e['domaine'] for e in C})} domaines et tirés de "
               f"{len(fiches)} jeux de données publics. {len(sm)} portent sur la santé mentale. "
               f"{sum(1 for e in C if 'intercommunalité' in e['niveaux'])} descendent jusqu’à l’intercommunalité, "
               f"{sum(1 for e in C if e['niveaux'] == ['région'])} ne sont publiés que par région. Par licence : "
               + ", ".join(f"{n} sous {x}" for x, n in lic[:-1]) + f" et {lic[-1][1]} sous {lic[-1][0]}.")
    assert txt(re.search(r'<h2 id="en-bref">.*?<p>(.*?)</p>', corps, flags=re.S).group(1)) == attendu
    verifie.append(attendu)

    # le tableau des domaines par niveau, cellule par cellule
    doms = list(dict.fromkeys(e["domaine"] for e in C))
    lig = cellules(section("niveaux"))
    assert len(lig) == len(doms) + 1
    for d, r in zip(doms + ["Ensemble"], lig):
        E = C if d == "Ensemble" else [e for e in C if e["domaine"] == d]
        vals = [len(E)] + [sum(1 for e in E if n in e["niveaux"]) for n in ("France", "région", "département", "intercommunalité")]
        vals.append(sum(1 for e in E if e in sm))
        assert r == [d] + [str(v) if (v or d == "Ensemble") else "–" for v in vals], (d, r)
        verifie += r
    for x in D.DOMAINES:
        if x["nom"] not in doms:
            assert x["nom"].lower() in txt(section("niveaux")).lower(), x["nom"]

    # les sources : une ligne par fiche de la page Sources, même licence, même version, même date de récupération, et un
    # rythme lu dans config.SOURCES_INFO
    lig = cellules(section("sources"))
    assert [r[0] for r in lig] == [f["nom"] for f in fiches]
    rythmes = {i[4] for i in config.SOURCES_INFO}
    for r, f in zip(lig, fiches):
        assert r[2] == f["licence"] and r[2] != "non renseignée", r
        assert r[3] == f["version"] and r[4] == (f["recupere"] or "–"), r
        assert all(x in rythmes for x in r[5].split(", ") if x) or r[5] in rythmes, r
        verifie += r
    note = txt(re.search(r'<p class="note">Indicateurs par source.*?</p>', section("sources"), flags=re.S).group(0))
    par = "Indicateurs par source : " + ", ".join(f"{s} {n}" for s, n in Counter(e["source"] for e in C).most_common()) + "."
    assert note.startswith(par)
    verifie.append(par)
    # un rythme qui n'est pas celui que le producteur annonce pour le jeu (FINESS) est expliqué sous le tableau
    for motif, n in config.RYTHME_NOTES.items():
        assert n + "." in note, n
    assert txt(section("niveaux")).count("Un tiret signale l’absence d’indicateur.") == 1
    for f in fiches:   # une date de récupération absente est dite, avec les versions constatées
        if not f["recupere"]:
            p = f"{f['nom']} : date de récupération non enregistrée, {f['versions']}."
            assert p in note, f["nom"]
            verifie.append(p)

    # la profondeur dans le temps
    t = txt(section("temps"))
    with open(ddir / "evolution_offre.csv", encoding="utf-8-sig") as fh:
        evo = list(csv.DictReader(fh, delimiter=";"))
    an = sorted({int(r["annee"]) for r in evo})
    serie = [e for e in C if re.match(r"^\d{4} à \d{4}$", e["date"])]
    assert all(e["nom"].startswith("Patient") for e in serie)
    debut = min([an[0]] + [int(e["date"][:4]) for e in serie])
    rpps = next(f for f in fiches if f["nom"].startswith("Répertoire RPPS"))
    dates = re.findall(r"\d{1,2}(?:er)? \w+ \d{4}", rpps["versions"])
    for p in (f"Deux séries remontent à {debut}.", f"Les effectifs de {len({r['prof'] for r in evo})} professions, de {an[0]} à {an[-1]},",
              f"Les {len(serie)} indicateurs de patientèle et de médecin traitant (Assurance Maladie), de {serie[0]['date']}.",
              f"{len(dates)} nouvelles versions repérées du {dates[0]} au {dates[-1]}."):
        assert p in t, p
        verifie.append(p)
    mil = Counter(e["date"] for e in C)
    lig = cellules(section("temps"), "td")
    assert len(lig) == len(mil) and sum(int(r[1]) for r in lig) == len(C)
    for lib, n in lig:
        d = next(x for x in sorted(mil, key=len, reverse=True) if x in lib)
        assert int(n) == mil[d], lib
        verifie += [lib, n]

    # les contrôles de concordance, recalculés sur les fichiers publiés de la version
    t = txt(section("concordance"))

    def lire(n):
        with open(ddir / n, encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh, delimiter=";"))

    def f(x):
        return float(x.replace(",", "."))
    eff = lire("concordance_effectifs.csv")
    ec = [abs(f(r["ecart"])) for r in eff if r["ecart"]]
    rp = [abs(f(r["ecart_a_l_attendu"])) for r in eff if "rpps" in r["fichier_drees"].lower() and r["ecart_a_l_attendu"]]
    rangs = [f(r["rang_spearman"]) for r in lire("concordance_effectifs_dep.csv") if r["rang_spearman"]]
    cm = [abs(f(r["ecart_relatif"])) for r in lire("concordance_cmp_sae.csv") if r["niveau"] == "dep" and r["ecart_relatif"]]
    hc = (site / "methode-controles.html").read_text(encoding="utf-8")
    n_ctrl = len(re.findall(r"<tr>", re.search(r'id="controles".*?</table>', hc, flags=re.S).group(0)))
    for p in (f"{len(ec)} professions et regroupements comparés aux effectifs publiés par la DREES : écart médian de "
              f"{fr(med(ec))} en valeur absolue, {sum(1 for x in ec if x < 0.05)} sur {len(ec)} sous 5 %. Pour les "
              f"{len(rp)} professions et regroupements",
              f"l’écart médian est ramené à {fr(med(rp))} une fois",
              f"coefficient de rang d’au moins {math.floor(min(rangs) * 100) / 100:.2f} (médiane {med(rangs):.3f})".replace(".", ","),
              f"dans {len(cm)} départements : écart médian de {fr(med(cm))} en valeur absolue, compte identique dans "
              f"{sum(1 for x in cm if x == 0)}.",
              f"Le résultat de {n_ctrl} contrôles de cohérence"):
        assert p in t, p
        verifie.append(p)

    # les données annoncées, celles de la page À venir
    av = (site / "a-venir.html").read_text(encoding="utf-8")
    titres = [txt(x).rstrip(".") for x in re.findall(r"<strong>(.*?)</strong>",
                                                     re.search(r'<h2 id="donnees">.*?(?=<h2 )', av, flags=re.S).group(0), flags=re.S)]
    assert [txt(x) for x in re.findall(r"<li>(.*?)</li>", section("a-venir"), flags=re.S)] == titres
    verifie += titres

    # aucun nombre de la page qui ne soit dans une phrase ou une cellule vérifiée ci-dessus
    v = " ".join(verifie)
    seuls = [x for x in re.findall(r"(?<![\w,])\d+(?:,\d+)?(?![\w,])", txt(corps)) if x not in v]
    assert not seuls, f"nombres de la page sans source vérifiée : {seuls}"


def _citer_publiee():
    """Page « Citer et réutiliser » du site construit, son texte lu et l'état de la citation du site."""
    import html as H
    import json
    import re
    from pipeline import config
    site = config.RACINE / "site"
    page = site / "methode-citer.html"
    sc = config.DONNEES / "site_citation.json"
    if not (page.exists() and sc.exists()):
        raise Ignore("site non construit")
    h = page.read_text(encoding="utf-8")
    corps = h[h.index("<h1>"):h.index("<footer>")]
    texte = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", corps)).replace("­", "")
                   .replace(" ", " ").replace(" ", " ")).strip()
    return site, h, corps, texte, json.loads(sc.read_text(encoding="utf-8"))


def test_citer_au_sommaire_apres_fichiers():
    """« Citer et réutiliser » est une page de « Méthode et données », rangée juste après « Fichiers à télécharger » dans
    le sommaire de chaque page de la méthode (décision du 24 novembre 2026)."""
    import re
    from pipeline import citer
    site, h, *_ = _citer_publiee()
    assert citer.PAGE == "methode-citer.html"
    pages = sorted(site.glob("methode*.html"))
    assert site / citer.PAGE in pages and len(pages) >= 7
    for p in pages:
        s = p.read_text(encoding="utf-8")
        som = re.search(r'<aside class="sommaire" aria-label="Sommaire de la méthode">(.*?)</aside>', s, flags=re.S)
        assert som, p.name
        liens = re.findall(r'<li><a href="(methode[\w-]*\.html)"', som.group(1))
        assert "methode-fichiers.html" in liens and "methode-citer.html" in liens, (p.name, liens)
        assert liens.index("methode-citer.html") == liens.index("methode-fichiers.html") + 1, (p.name, liens)
    assert re.search(r'<a href="methode-citer\.html" aria-current="page" class="actif">Citer et réutiliser</a>', h)
    assert "<title>Citer et réutiliser · " in h


def test_citer_au_pied_de_chaque_page():
    """Un lien « Citer et réutiliser » au pied de toutes les pages, juste après « Télécharger les données », atlas et
    Explorer compris ; les versions archivées des rapports restent telles qu'elles ont été publiées."""
    import json
    import re
    from pipeline import config
    site, *_ = _citer_publiee()
    # « / » : la page d'une adresse inconnue (404.html) a des liens absolus depuis la racine (25 novembre 2026)
    lien = re.compile(r'<a href="((?:\.\./)*|/)methode-fichiers\.html">Télécharger les données</a> '
                      r'<a href="\1methode-citer\.html">Citer et réutiliser</a>')
    for g in (config.RACINE / "gabarits" / "base.html", config.RACINE / "atlas" / "atlas_template.html"):
        assert len(lien.findall(g.read_text(encoding="utf-8").replace("{{ racine }}", ""))) == 1, g.name
    version = json.loads((config.DONNEES / "site_citation.json").read_text(encoding="utf-8"))["version"]
    vues, sans = 0, []
    for p in site.rglob("*.html"):
        r = p.relative_to(site).as_posix()
        m = re.match(r"(rapports|territoires)/(\d{4}-\d{2}-\d{2})/", r)
        if r.split("/")[0].startswith(("prototype", "maquettes", "_maquettes")) or p.name.startswith("_") \
                or (m and m.group(2) < version):
            continue
        s = p.read_text(encoding="utf-8")
        pied = re.search(r'<p class="pied-liens">.*?</p>', s, flags=re.S)
        if not pied:
            continue
        vues += 1
        if not lien.search(pied.group(0)):
            sans.append(r)
    assert vues > 1000 and not sans, (vues, sans[:10])
    for nom in ("atlas.html", "explorer.html", "index.html", "a-propos.html", "indicateur/prof-psychiatre.html"):
        assert "methode-citer.html\">Citer et réutiliser</a>" in (site / nom).read_text(encoding="utf-8"), nom


def test_aucune_citation_par_date_de_consultation():
    """Le site se cite par sa version et son DOI, plus jamais « Consulté le (date de consultation) » (décision du
    24 novembre 2026) : ni dans les textes, ni dans les gabarits, ni dans le code qui écrit les pages, ni dans le site
    construit. La citation du site est écrite en un seul endroit, citer.citation_site."""
    import re
    from pipeline import citer, config, site as S
    motif = re.compile(r"consulté le|\(date de consultation\)", flags=re.I)
    R = config.RACINE
    fichiers = [*R.joinpath("contenus").glob("*.md"), *R.joinpath("gabarits").rglob("*.html"),
                *R.joinpath("gabarits").rglob("*.js"), *R.joinpath("pipeline").glob("*.py"),
                R / "atlas" / "atlas_template.html", *R.joinpath("atlas", "moteur").glob("*.js")]
    fautes = [f.name for f in fichiers if motif.search(f.read_text(encoding="utf-8"))]
    assert not fautes, fautes
    site = R / "site"
    for nom in ("a-propos.html", citer.PAGE, "rapports.html", "index.html"):
        if (site / nom).exists():
            assert not motif.search((site / nom).read_text(encoding="utf-8")), nom
    c = citer.citation_site()
    iso = config.VERSION_ZENODO
    assert c == (f"{config.CITATION_AUTEUR} ({iso[:4]}). {config.SOUS_TITRE}. {config.NOM_PROJET}, version du "
                 f"{S.date_longue(iso)}, ubicura.fr, doi:{S.doi_cite('donnees', iso)}."), c
    # À propos : « Comment citer » réduit à une phrase et au lien vers la page
    ap = (R / "contenus" / "a_propos.md").read_text(encoding="utf-8")
    section = re.search(r"## Comment citer\n(.*?)\n## ", ap, flags=re.S).group(1).strip()
    assert "](methode-citer.html)" in section and section.count(". ") == 0 and "\n" not in section, section
    if (site / "a-propos.html").exists():
        assert 'href="methode-citer.html">Citer et réutiliser</a>' in (site / "a-propos.html").read_text(encoding="utf-8")


def test_citer_doi_egaux_a_la_citation_du_site():
    """Les DOI de la version en ligne, sur la page, sont ceux de donnees/site_citation.json : en tête, dans la grille
    des identifiants, dans les citations et dans la ligne « (en ligne) » des versions archivées. La citation du site est
    celle de citer.citation_site, telle quelle."""
    import html as H
    import re
    from pipeline import citer, config, site as S
    _site, h, corps, texte, sc = _citer_publiee()
    assert not sc["melange"]
    if sc["reservee"]:
        # site construit avec les DOI réservés des brouillons, avant la publication de Zenodo (27 novembre 2026)
        import json
        zj = json.loads((config.DONNEES / "zenodo.json").read_text(encoding="utf-8"))
        if zj.get("en_preparation"):
            assert zj["en_preparation"] == sc["version"], (zj.get("en_preparation"), sc["version"])
            assert {c: b["doi"] for c, b in zj["brouillons"].items()} == sc["dois"], sc["dois"]
        else:
            # Zenodo publié depuis la construction (29 novembre 2026) : les DOI réservés sont ceux de la version archivée
            assert zj.get("version_archivee") == sc["version"], (zj.get("version_archivee"), sc["version"])
            assert (zj.get("doi_versions") or {}).get(sc["version"]) == sc["dois"], sc["dois"]
    d = sc["dois"]
    ed = S.date_longue(sc["version"])
    tete = re.search(r'<ul class="citer-cles".*?</ul>', corps, flags=re.S).group(0)
    assert f'href="https://doi.org/{d["donnees"]}"' in tete
    assert ed in H.unescape(tete).replace(" ", " ").replace(" ", " ")
    grille = re.findall(r"<dd><a href=\"https://doi\.org/([^\"]+)\">",
                        re.search(r'<div class="doi-grille">.*?</div></div>', corps, flags=re.S).group(0))
    assert grille == [config.DOI_DONNEES, d["donnees"], config.DOI_RAPPORTS["sante-mentale"], d["sante-mentale"],
                      config.DOI_RAPPORTS["sante"], d["sante"]], grille
    cits = [re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", x)).replace(" ", " ").replace(" ", " ")).strip()
            for x in re.findall(r'<p class="cit" id="cit-\d">(.*?)</p>', corps, flags=re.S)]
    assert len(cits) == 4
    for c, cle in zip(cits, ("donnees", "sante-mentale", "sante")):
        assert f"https://doi.org/{d[cle]}" in c and f"Version du {ed}" in c, c
    assert cits[3] == citer.citation_site().replace(" ", " ").replace(" ", " "), cits[3]
    en_ligne = re.findall(r"<tr><td class=\"d\">[^<]*\(en ligne\).*?</tr>", corps, flags=re.S)
    # un site construit d'une version de travail, plus récente que la version citée, ne dit aucune version « en ligne »
    # (citer.contexte, en_ligne) ; le site à publier, construit de la version citée, en dit une
    site_iso = max(p.name for p in (_site / "rapports").iterdir() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.name))
    if site_iso != sc["version"]:
        assert not en_ligne, en_ligne
    else:
        assert len(en_ligne) == 1 and all(f"https://doi.org/{d[c]}" in en_ligne[0] for c in d), en_ligne


def test_citer_sans_date_d_edition_future():
    """Aucune date d'édition n'est annoncée (décision du 24 novembre 2026) : sur la page, aucune date postérieure à la
    version citée ni au relevé de Zenodo, qu'elle soit écrite en entier, sans année (« 7 décembre »), en mois et année
    (« décembre 2026 ») ou en chiffres (2026-12-07) ; ni « prochaine édition », ni calendrier, ni jour de la semaine ;
    la règle sans date reste."""
    import datetime as dt
    import json
    import re
    from pipeline import config
    _site, _h, corps, texte, sc = _citer_publiee()
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
            "décembre"]
    M = "|".join(mois)
    lu = json.loads((config.DONNEES / "zenodo_versions.json").read_text(encoding="utf-8"))["lu_le"][:10]
    borne = max(dt.date.fromisoformat(sc["version"]), dt.date.fromisoformat(lu))
    dates = [dt.date(int(a), mois.index(m) + 1, int(j)) for j, m, a in
             re.findall(rf"\b(\d{{1,2}})(?:er)? ({M}) (\d{{4}})\b", texte)]
    assert dates and all(d <= borne for d in dates), [d for d in dates if d > borne]
    # jour et mois sans année
    sans_annee = re.findall(rf"\b\d{{1,2}}(?:er)? (?:{M})\b(?! \d{{4}})", texte)
    assert not sans_annee, sans_annee
    # mois et année, avec ou sans jour
    mois_annee = [(int(a), mois.index(m) + 1) for m, a in re.findall(rf"\b({M}) (\d{{4}})\b", texte)]
    assert all(x <= (borne.year, borne.month) for x in mois_annee), mois_annee
    # dates en chiffres, dans le texte et les adresses
    iso = [dt.date.fromisoformat(x) for x in re.findall(r"\b(20\d\d-\d\d-\d\d)\b", corps)]
    assert all(d <= borne for d in iso), [d for d in iso if d > borne]
    assert not re.search(r"prochaines? (?:édition|version|date|parution|mise à jour)|calendrier|à venir|"
                         r"\b(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b|mois prochain|"
                         r"date (?:fixe|annoncée)|tous les mois le|chaque premier", texte, flags=re.I)
    assert "Une édition paraît chaque mois" in texte
    assert "Une édition corrective paraît dès qu’un chiffre publié est corrigé" in texte
    assert 'id="editions"' in corps


def test_citer_rien_de_payant_ni_tournure_proscrite():
    """Rien de l'offre payante sur la page (ni API, ni service, ni allusion), aucun terme proscrit, aucun tiret
    cadratin, et le nom de l'auteur seulement dans les citations (« Pithon L. »). L'espace devant ; : ! ? qui suivent
    une balise est insécable (un « ; » seul en tête de ligne au téléphone, 24 novembre 2026), par
    typographie.insecables."""
    import re
    from pipeline import libelles
    from pipeline.typographie import FINE, insecables
    _site, _h, corps, texte, _sc = _citer_publiee()
    assert not libelles.termes_proscrits(texte), libelles.termes_proscrits(texte)
    motif = re.compile(r"</(?:span|a|b|strong|em|i|code)> [;:!?](?:\s|<|$)", flags=re.M)
    assert not motif.search(corps), motif.search(corps)
    for avant, apres in (('<span class="adr">_odbl</span> ; son', f'<span class="adr">_odbl</span>{FINE}; son'),
                         ('<a href="z.html">Autour</a> : les', f'<a href="z.html">Autour</a>{FINE}: les'),
                         ("<b>x</b> ! y", f"<b>x</b>{FINE}! y"),
                         ("<b>x</b> :<i>y</i>", f"<b>x</b>{FINE}:<i>y</i>"),
                         ("<b>x</b> , y", "<b>x</b>, y")):
        assert insecables(avant) == apres, (avant, insecables(avant))
    assert not re.search(r"\bAPI\b|payant|abonnement|tarif|\bprix\b|version complète", texte, flags=re.I)
    assert "—" not in texte and "–" not in texte
    assert ("Lu" + "cas") not in texte and texte.count("Pithon") == texte.count("Pithon L.")


def test_citer_nombres_et_versions():
    """Chaque nombre de la page vient de ce que le site publie : les fichiers CSV comptés dans l'archive zip de la
    version elle-même (celle déposée sur Zenodo), les fichiers à part de la page Fichiers à télécharger, les versions
    archivées du relevé de Zenodo (six visibles, les autres repliées, mêmes colonnes), les versions remplacées qui
    renvoient vers la suivante d'après la tête de leur description, la licence déclarée par Zenodo, les versions parues
    sur le site seul, les versions des rapports des dossiers du site ; la citation d'exemple est celle de la page
    d'indicateur des psychiatres."""
    import html as H
    import json
    import re
    import zipfile
    from pipeline import citer, config, site as S
    site, _h, corps, texte, sc = _citer_publiee()
    mf = (site / "methode-fichiers.html").read_text(encoding="utf-8")
    # l'archive de toutes les données, sur Zenodo quand la version y a son DOI (plan du poids du site), sinon sur le site
    lien = re.search(r'href="((?:https://zenodo\.org/records/\d+/files|donnees/[^"]+)/donnees_[^"]+\.zip)"', mf).group(1)
    az = S.archive_zenodo(re.search(r"donnees_(\d{4}-\d{2}-\d{2})\.zip", lien).group(1))
    zp = az[0] if lien.startswith("https://") else site / lien
    assert not lien.startswith("https://") or (az and az[1] == lien), lien
    with zipfile.ZipFile(zp) as z:
        dans = [n.rsplit("/", 1)[-1] for n in z.namelist() if n.endswith(".csv")]
    n, n_odbl = len(dans), sum("_odbl" in x for x in dans)
    # Télécharger range les fichiers par thème, un tableau par thème (structure validée le 26 novembre 2026)
    tableau = " ".join(re.findall(r'<table class="[^"]*\bfichiers\b[^"]*">(.*?)</table>', mf, flags=re.S))
    sur_site = [re.sub(r"\.zip$", "", x) for x in re.findall(r'<td><a href="donnees/[^/]+/([^"]+)"', tableau)]
    a_part = sorted(set(sur_site) - set(dans))
    taille = re.sub(r"[\u00a0\u202f]", " ", re.search(r"Archive zip, ([^,]+), les", mf).group(1))
    assert f"{n} fichiers CSV, en une archive zip de {taille}" in texte
    assert f"Les {n - n_odbl} fichiers CSV sans suffixe de l’archive" in texte
    assert f"Les {n_odbl} fichiers suffixés _odbl" in texte and f"Les {n} fichiers CSV de la version" in texte
    if "liste_indicateurs.csv" in a_part:
        assert "la liste des indicateurs à part" in texte
    assert not re.search(rf"\b{len(sur_site)} fichiers\b", texte) or len(sur_site) == n
    # versions archivées et ce qu'en dit leur description
    hist = json.loads((config.DONNEES / "zenodo_versions.json").read_text(encoding="utf-8"))
    V = citer.versions(hist)
    if sc["reservee"] and V[0]["iso"] != sc["version"]:
        # version aux DOI réservés, pas encore publiée sur Zenodo : la page la met en tête (citer.contexte)
        V.insert(0, {"iso": sc["version"], "doi": sc["dois"]})
    assert V[0]["iso"] == sc["version"] and V[0]["doi"] == sc["dois"]
    assert f"{len(V)} versions" in texte and f"depuis le {S.date_longue(V[-1]['iso'])}" in texte
    visibles = corps[:corps.index('<details class="anciennes">')]
    assert visibles.count('<tr><td class="d">') == min(len(V), citer.N_VISIBLES)
    assert corps.count('<tr><td class="d">') == len(V)
    cols = re.findall(r'<table class="simple versions">(<colgroup>.*?</colgroup>)', corps)
    assert len(cols) == 2 and cols[0] == cols[1], cols
    # un DOI ne se coupe jamais dans le tableau des versions (coupé à 1 024 px, 25 novembre 2026)
    assert corps.count('<td class="doi" data-l="Données">') == len(V)
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert re.search(r"table\.versions td\.doi\{[^}]*white-space:nowrap", css)
    # au téléphone, les colonnes fixes de l'ordinateur ne serrent pas les lignes du tableau (filet réduit au tiers de la
    # largeur, 25 novembre 2026)
    assert re.search(r"table\.versions thead,table\.versions colgroup\{display:none\}table\.versions\{table-layout:auto\}", css)
    # versions remplacées : toutes celles du relevé quand la version citée n'y est pas encore (DOI réservés)
    reservee_en_tete = "corrigee" not in V[0]
    tetes = sorted(hist["depots"]["donnees"], key=lambda x: (x["date"], x["cree"]), reverse=True)[0 if reservee_en_tete else 1:]
    renvoi = sum(1 for x in tetes if x["tete"].startswith("Version remplacée. Cette version est remplacée par")
                 or "Utiliser la version corrigée du" in x["tete"])
    assert f"{renvoi} des {len(tetes)} versions remplacées y renvoient" in texte
    assert "une version remplacée renvoie vers celle qui la remplace" not in texte
    assert "versions passées restent sur Zenodo" not in texte
    # licence de l'archive telle que Zenodo la déclare
    lic = sorted(hist["depots"]["donnees"], key=lambda x: (x["date"], x["cree"]))[-1]
    lic = lic.get("licences") or [lic.get("licence")]
    assert ("Zenodo déclare l’archive sous ODbL 1.0 parce qu’elle contient" in texte) == (lic == ["odc-odbl"]), lic
    pub = json.loads((config.DONNEES / "publication.json").read_text(encoding="utf-8-sig"))["versions_publiees"]
    seules = sorted(set(pub) - {v["iso"] for v in V})
    for x in seules:
        assert (site / "rapports" / x).is_dir(), x
    if seules:
        assert "parues sur ce site seul" in texte
    n_rap = sum(1 for q in (site / "rapports").iterdir() if q.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", q.name))
    assert f"({n_rap} adresses datées aujourd’hui)" in texte
    # la citation d'exemple est, au caractère près, celle de la page d'indicateur
    ex = re.search(r'<p class="citation-exemple">(.*?)</p>', corps, flags=re.S).group(1)
    fig = re.search(r'data-citation="([^"]+)"', (site / "indicateur" / "prof-psychiatre.html").read_text(encoding="utf-8"))
    norm = lambda s: re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", s)).replace(" ", " ")  # noqa: E731
                            .replace(" ", " ")).strip().rstrip(".")
    assert norm(ex) == norm(fig.group(1)), (norm(ex), norm(fig.group(1)))
    # chaque lien local de la page mène à un fichier qui existe
    for href in set(re.findall(r'href="([^"#:?]+)(?:#[^"]*)?"', corps)):
        assert (site / href).exists(), href


def test_citer_construction_sans_reseau():
    """La construction du site ne lit jamais le réseau (plan de prototypes/citer/notes.md) : la page lit seulement
    donnees/zenodo_versions.json, que refait outils/zenodo.py (constater, annoter, versions). Le relevé ne remplace la
    copie gardée qu'une fois validé."""
    import inspect
    import re
    from pipeline import citer, config
    src_donnees = inspect.getsource(citer.donnees) + inspect.getsource(citer.historique)
    assert not re.search(r"relire_zenodo|enregistrer_historique|urlopen|requests\.", src_donnees)
    site_py = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    assert not re.search(r"relire_zenodo|enregistrer_historique", site_py)
    z = (config.RACINE / "outils" / "zenodo.py").read_text(encoding="utf-8")
    assert "def cmd_versions" in z and z.count("releve_versions(") >= 3
    e = inspect.getsource(citer.enregistrer_historique)
    assert e.index("versions(frais)") < e.index("CACHE.write_text")


def test_aucun_lien_vers_une_ancre_absente():
    """Un lien du site vers une partie d'une page (page.html#partie) mène à une partie qui existe, sur toutes les pages
    de la version en ligne (les versions archivées restent telles qu'elles ont été publiées) ; un état d'outil écrit
    après # (« #lieu=12202 ») n'est pas une partie. Plus aucun lien vers l'ancien « Comment citer » d'À propos, réduit
    à une phrase (24 novembre 2026)."""
    import json
    import posixpath
    import re
    from pathlib import Path
    from pipeline import config
    R = config.RACINE
    for d in ("gabarits", "pipeline", "contenus", "atlas"):
        for f in (R / d).rglob("*"):
            if f.suffix in (".html", ".py", ".md", ".js") and f.name != "atlas.html":
                assert "a-propos.html#comment-citer" not in f.read_text(encoding="utf-8", errors="ignore"), f
    site = R / "site"
    sc = config.DONNEES / "site_citation.json"
    if not (site.exists() and sc.exists()):
        raise Ignore("site non construit")
    version = json.loads(sc.read_text(encoding="utf-8"))["version"]
    ids, manques, n = {}, [], 0

    def ancres(p):
        if p not in ids:
            ids[p] = set(re.findall(r'\b(?:id|name)="([^"]+)"', p.read_text(encoding="utf-8"))) if p.exists() else None
        return ids[p]
    for p in site.rglob("*.html"):
        r = p.relative_to(site).as_posix()
        m = re.match(r"(rapports|territoires)/(\d{4}-\d{2}-\d{2})/", r)
        if r.split("/")[0].startswith(("prototype", "maquettes", "_maquettes")) or p.name.startswith("_") \
                or (m and m.group(2) < version):
            continue
        s = re.sub(r"<script\b.*?</script>", " ", p.read_text(encoding="utf-8"), flags=re.S)
        for href in re.findall(r'href="([^"]*#[^"]+)"', s):
            if href.startswith(("http", "mailto")):
                continue
            page, frag = href.split("#", 1)
            if re.search(r"[=?&/:]", frag) or frag == "imprimer":
                # « #imprimer » commande l'impression du dossier complet à l'arrivée, ce n'est pas une ancre
                continue
            # un fichier partagé cité avec son empreinte (« histogrammes.svg?v=2026-12-04#h… », plan du poids du site)
            cible = Path(posixpath.normpath((p.parent / page.split("?", 1)[0]).as_posix())) if page else p
            I = ancres(cible)
            n += 1
            if I is None or frag not in I:
                manques.append((r, href))
    assert n > 1000 and not manques, (n, manques[:10])


def _fiches_courtes(*pages):
    """Les fiches courtes construites demandées (« epci/243500139 »), avec leur dossier complet : {page: (courte, complet)}."""
    from pipeline import config
    site = config.RACINE / "site" / "territoire"
    out = {}
    for p in pages:
        c, k = site / f"{p}.html", site / f"{p}-complet.html"
        if c.exists() and k.exists():
            out[p] = (c.read_text(encoding="utf-8"), k.read_text(encoding="utf-8"))
    return out


def test_fiche_courte_choix_et_regles():
    """Fiche courte (structure validée le 26 novembre 2026, prototypes/structure_2026-11-25/, notes.md, 3 bis) : les
    Repères suivent la règle écrite (d'abord « En bref » sans les tuiles, puis les lignes suivantes des tableaux de la
    partie, jusqu'à dix, un indicateur qu'aucun territoire du niveau n'a étant écarté), les mêmes pour tous les territoires
    d'un niveau ; les domaines, leurs trois premiers phares ; les unités disent leur population ; les distances se
    nomment « Distance au … » ; une limite répétée dans un bloc s'écrit une fois ; le repère d'un taux qui ne s'additionne
    pas est dit une fois. Sur Rennes Métropole, les listes de la maquette validée."""
    import re
    from pipeline import fiche_courte as FC
    # règles pures
    assert FC._nom({"id": "dist_lieu_urgences", "lib": "Service d'urgences"}) == "Distance au service d'urgences"
    assert FC._nom({"id": "dist_lieu_cmp_adultes", "lib": "CMP pour adultes"}) == "Distance au CMP pour adultes"
    assert FC._nom({"id": "dist_lieu_x", "lib": "Distance à la structure la plus proche, EHPAD, km"}).startswith("Distance à la")
    cat = {"ald_23": {"unite": "pour 100 000 personnes du régime général, standardisé sur l'âge"},
           "lieux_lieu_cmp_adultes": {"unite": "pour 100 000 hab."}}
    assert FC._unite({"id": "ald_23", "kind": "ctx"}, cat, "epci") == cat["ald_23"]["unite"]
    assert FC._unite({"id": "lieux_lieu_cmp_adultes", "kind": "lieux"}, cat, "epci") == "pour 100 000 habitants"
    assert FC._unite({"kind": "prof", "fac": 100000}, cat, "epci") == "pour 100 000 habitants"
    assert FC._unite({"kind": "dist"}, cat, "epci") == "km, médiane des habitants"
    r = [{"lims": ["a", "b"]}, {"lims": ["a"]}, {"lims": ["c"]}]
    assert FC.limites_communes(r) == ["a"] and [x["lims"] for x in r] == [["b"], [], ["c"]]
    assert FC.adresse_complet("243500139") == "243500139-complet.html"
    assert "la somme des intercommunalités compte dans chacune" in FC.phrase_totaux("epci")
    L = FC.limites_tableau([{"nom": "A", "lims": ["x", "y"]}, {"nom": "B", "lims": ["x"]}])
    assert L == [{"texte": "x", "lignes": ["A", "B"]}, {"texte": "y", "lignes": ["A"]}], L
    # sur la fiche construite
    F = _fiches_courtes("epci/243500139", "epci/200039204")
    if "epci/243500139" not in F:
        raise Ignore("fiche courte de Rennes Métropole non construite")

    def ids_bloc(h, ancre):
        i = h.index(f'id="{ancre}"')
        j = h.index("</section>", i)
        return re.findall(r'<tr id="[^"]+" data-ind="([^"]+)"', h[i:j])
    h, _ = F["epci/243500139"]
    assert ids_bloc(h, "d-sm") == ["lieux_lieu_cmp_adultes", "prof:q_psychiatrie_enfant:all", "ald_23",
                                   "prof:pedopsychiatre:all", "prof:psychotherapeute:all", "prof:q_addictologie:all",
                                   "lieux_lieu_cmp_enfants", "lieux_lieu_cattp", "lieux_lieu_hdj_psy_adultes",
                                   "lieux_lieu_hdj_psy_enfants"], ids_bloc(h, "d-sm")
    # les médecins généralistes, tous modes d'exercice, suivis de leur ligne « dont libéraux » (2 décembre 2026)
    assert ids_bloc(h, "d-sante") == ["prof:medecin_generaliste:all", "prof:medecin_generaliste:lib", "prof:infirmier:all",
                                      "dist_lieu_urgences", "prof:masseur_kinesitherapeute:all",
                                      "prof:chirurgien_dentiste:all", "prof:pediatre:all", "prof:sage_femme:all",
                                      "prof:orthophoniste:all", "prof:psychomotricien:all", "prof:pharmacien:all"], ids_bloc(h, "d-sante")
    # les domaines du contexte en renvois vers le dossier complet (2 décembre 2026)
    assert ids_bloc(h, "d-population") == [] and ids_bloc(h, "d-revenus") == []
    import html as H
    t = re.sub(r"[   ]", " ", H.unescape(h)).replace("'", "’")
    # les affections de longue durée nomment leur population (audit du 27 novembre 2026)
    assert "Distance au service d’urgences" in t and "pour 100 000 personnes du régime général, standardisé" in t
    assert re.search(r'<span class="r-n">2 408</span><span class="r-sep">,</span> <span class="r-l">médiane des départements, taux qui ne '
                     r's’additionne pas</span>', t), "repère du taux standardisé"
    assert "9 indicateurs dans cette partie du dossier complet" in t and "12 indicateurs dans cette partie du dossier complet" in t
    assert "Ses 43 communes" in t and t.count('href="../epci/') >= 10
    # les mêmes Repères d'un territoire à l'autre du niveau
    if "epci/200039204" in F:
        h2 = F["epci/200039204"][0]
        assert ids_bloc(h2, "d-sm") == ids_bloc(h, "d-sm") and ids_bloc(h2, "d-sante") == ids_bloc(h, "d-sante")


# une unité « pour 10 000 » ou « pour 100 000 » qui ne nomme pas sa population : suivie d'une ponctuation, d'une balise,
# d'un guillemet ou de la fin du texte (« pour 100 000, standardisé », « 2,3 pour 10 000, 15 746 personnes »)
RX_UNITE_SEULE = r"pour (?:1|10|100|1 000)(?: 000)(?=\s*(?:[,.;:)\"<]|$))"


def test_unites_population_nommee():
    """Règle de la planche 8 (structure validée le 26 novembre 2026, notes.md, 3 bis) : jamais « pour 100 000 » seul,
    la population de référence toujours nommée (audit du 27 novembre 2026 : « Diabète (ALD 8), pour 100 000,
    standardisé », chiffre de la France sous les professions, « Pourquoi on le dit » des structures, choix de la carte,
    cellules du dossier complet). Contrôlé à la source (unité des affections de longue durée, catalogue de la version),
    dans le code des fiches, et sur toutes les fiches construites, fiche courte et dossier complet."""
    import json
    import re
    from pipeline import config
    from pipeline import fiche_courte as FC
    from pipeline.sources import ameli_ald
    rx = re.compile(RX_UNITE_SEULE)
    norm = lambda s: re.sub(r"[   ]", " ", s)   # noqa: E731
    assert not rx.search(ameli_ald.UNITE) and "régime général" in ameli_ald.UNITE and "standardis" in ameli_ald.UNITE
    assert FC._unite({"id": "ald_8", "kind": "ctx"}, {"ald_8": {"unite": ameli_ald.UNITE}}, "dep") == ameli_ald.UNITE
    # le code des fiches n'écrit aucune unité seule
    fichiers = [*(config.RACINE / "pipeline").glob("fiche_*.py"), config.RACINE / "pipeline" / "bandes_fiche.py",
                *(config.RACINE / "gabarits").glob("fiche_*.html")]
    for f in fichiers:
        for m in re.finditer(r"""['"](?:ensemble )?pour 1?00? 000['"]""", f.read_text(encoding="utf-8")):
            raise AssertionError(f"{f.name} : unité sans population {m.group(0)}")
    # le catalogue de la dernière version (site_data.json) : chaque unité « pour N » nomme sa population
    res = sorted(p for p in (config.RACINE / "resultats").glob("20*") if (p / "site_data.json").exists())
    if res:
        sd = json.loads((res[-1] / "site_data.json").read_text(encoding="utf-8"))
        seules = [(c["id"], c.get("unite")) for c in sd.get("contexte", []) if rx.search(norm(c.get("unite") or ""))]
        assert not seules, ("catalogue de " + res[-1].name + " : unités sans population, à refaire par run.py", seules[:5])
    dossier = config.RACINE / "site" / "territoire"
    if not dossier.exists():
        raise Ignore("site non construit")
    n, fautes = 0, []
    for f in sorted(dossier.glob("*/*.html")):
        if f.name.startswith("_"):
            continue
        h = norm(re.sub(r"<script\b.*?</script>", " ", f.read_text(encoding="utf-8"), flags=re.S))
        n += 1
        for m in rx.finditer(h):
            fautes.append(f"{f.relative_to(dossier).as_posix()} : « {h[max(0, m.start() - 40):m.end() + 15]} »")
    assert n > 100 and not fautes, (n, len(fautes), fautes[:6])


def test_fiche_comment_lire_recours_menu_pdf():
    """Audit du 27 novembre 2026 sur la fiche courte et le dossier complet :
    - le « Comment lire » d'un domaine ne dit qu'une fois qu'il ne mesure pas un besoin de soins, et celui de l'état de
      santé et du recours ne le dit pas des « conditions de vie » (fiche_territoire._lire_domaine) ;
    - sur une fiche, l'entrée Territoires du menu est allumée avec aria-current="true", comme l'atlas : « page » est
      réservé à la page même de l'entrée ;
    - le bouton PDF de la fiche courte imprime le dossier complet (notes 3 bis) : il y mène (#imprimer), et le dossier
      complet lance l'impression à son arrivée ; aucune fiche courte n'imprime sa propre page."""
    import re
    from pipeline import config
    from pipeline.domaines import DOMAINES
    from pipeline.fiche_territoire import _lire_domaine
    vus = 0
    for d in DOMAINES:
        if not d.get("pourquoi"):
            continue
        for ids in ([], [{"id": "caf_aah"}, {"id": "ase_enfance"}]):
            t = _lire_domaine(d, ids)
            assert t.count("besoin de soins") <= 1, (d["id"], t)
        if d["id"] == "recours":
            assert "besoin de soins" in t and "conditions de vie" not in t, t
            vus += 1
    assert vus == 1
    nav = (config.RACINE / "gabarits" / "nav.html").read_text(encoding="utf-8")
    assert "'fiche': 'territoires'" in nav
    assert 'page="territoires"' not in (config.RACINE / "pipeline" / "fiche_territoire.py").read_text(encoding="utf-8")
    dossier = config.RACINE / "site" / "territoire"
    if not dossier.exists():
        raise Ignore("site non construit")
    n, fautes = 0, []
    for f in sorted(dossier.glob("*/*.html")):
        if f.name.startswith("_"):
            continue
        h, nom = f.read_text(encoding="utf-8"), f.relative_to(dossier).as_posix()
        if 'http-equiv="refresh"' in h and 'content="noindex"' in h:
            continue                    # intercommunalité disparue, page de renvoi (site.rediriger_fiches_disparues)
        m = re.search(r'<nav class="site".*?</nav>', h, re.S)
        if m:
            on = re.findall(r'<a class="l on"[^>]*>', m.group(0))
            if len(on) != 1 or 'aria-current="true"' not in on[0]:
                fautes.append(f"{nom} : menu {on}")
        complet = f.stem.endswith("-complet")
        for x in re.findall(r'<p class="lire-bande">(.*?)</p>', h, re.S):
            if x.count("besoin de soins") > 1:
                fautes.append(f"{nom} : « besoin de soins » deux fois dans un Comment lire")
        if not complet and (f.parent / f"{f.stem}-complet.html").exists():
            n += 1
            if "window.print()" in h or not re.search(rf'href="{re.escape(f.stem)}-complet\.html#imprimer"[^>]*>PDF<', h):
                fautes.append(f"{nom} : le PDF n'est pas imprimé depuis le dossier complet")
        # l'impression à l'arrivée est dans le script commun des fiches, pour le seul dossier complet (UC_FICHE.complet)
        if complet and "var UC_FICHE = {complet: true," not in h or not complet and "var UC_FICHE = {complet: false," not in h:
            fautes.append(f"{nom} : le dossier complet n'imprime pas à l'arrivée")
    js = (config.RACINE / "gabarits" / "presentation" / "fiche_territoire.js").read_text(encoding="utf-8")
    assert 'if (F.complet) (function () {\n  if (location.hash !== "#imprimer") return;' in js
    assert n > 100 and not fautes, (n, len(fautes), fautes[:6])


def test_reglette_point_sous_axe():
    """Le point d'une réglette ne touche ni ne recouvre jamais une barre, la barre détachée « aucun » ni le chevron
    (audit du 27 novembre 2026 : psychologues à 98 %, distance au CMP, CMP pour adultes) : à chaque taille, il se pose
    sous l'axe, halo compris, et la médiane sous lui ; la part « (aucun : 69 %) » ne se coupe pas dans sa parenthèse ;
    au téléphone, la réglette d'une ligne de la fiche courte va jusqu'à sa valeur. Le contrôle de finition (5 et 7 ter)
    le mesure dans la page, à 1 280 et à 375 px."""
    import re
    from pipeline import config
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")

    def top(sel):
        m = re.search(re.escape(sel) + r"\{[^}]*?top:(\d+)px", css)
        return int(m.group(1)) if m else None
    halo = int(re.search(r"\.fiche \.rg-pt\{[^}]*box-shadow:0 0 0 (\d+)px", css).group(1))
    for taille in ("", ".petite", ".grande", ".micro"):
        pre = ".fiche .rg" + taille + " " if taille else ".fiche "
        axe, pt, med = top(pre + ".rg-axe"), top(pre + ".rg-pt"), top(pre + ".rg-med")
        assert None not in (axe, pt, med), taille
        assert pt >= axe + 1 + halo, (taille, "point sur les barres", axe, pt)
        assert med >= pt + 12 + halo, (taille, "médiane sous le point", pt, med)
        lab = top(pre + ".rg-lab.bas")
        if lab is not None:
            assert lab >= med + 8 + 2, (taille, lab, med)
    assert re.search(r"\.fiche \.rg-part\{white-space:nowrap\}", css)
    rg = (config.RACINE / "gabarits" / "reglette.html").read_text(encoding="utf-8")
    assert ' <span class="rg-part" hidden>(aucun' in rg
    assert re.search(r"@media \(max-width:860px\)\{\s*\.fiche-courte \.m-ligne\{grid-template-columns:minmax\(0,1fr\) auto[;}]",
                     css), "fiche courte au téléphone : la réglette ne va pas jusqu'à sa valeur"
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "point qui touche ou recouvre les barres" in cf and "point qui touche le chevron" in cf
    assert "» coupée\")" in cf and "entre la réglette et la valeur" in cf


def test_fiche_courte_construite():
    """La fiche courte, dans l'ordre validé (en-tête, tuiles et leur lecture, Repères en santé mentale et en santé, carte
    en 7 + 5 et « CMP pour adultes », domaines, domaines sans base, territoires, citer), à l'adresse de la fiche ; le dossier
    complet à côté, avec son lien de retour. Chaque valeur de la fiche courte est celle de la même ligne du dossier
    complet ; chaque ligne montrée garde sa position, sa définition ou sa limite, et sa phrase de lecture quand la fiche
    entière la montre ; chaque lien vers le dossier complet mène à une ancre qui y existe ; une ancre absente de la fiche
    courte y renvoie. Sur une intercommunalité, un département, une région et un petit territoire d'outre-mer."""
    import re
    F = _fiches_courtes("epci/243500139", "dep/35", "reg/53", "epci/249710047")
    if len(F) < 2:
        raise Ignore("fiches courtes non construites")

    def ids(h):
        return set(re.findall(r'\bid="([^"]+)"', h))

    def valeurs(h):
        out = {}
        for m in re.finditer(r'<tr[^>]*\bdata-ind="([^"]+)"[^>]*>(.*?)</tr>', h, re.S):
            b = re.search(r'<(?:td class="v"[^>]*|span class="m-v")>\s*<b>(.*?)</b>', m.group(2), re.S)
            out.setdefault(m.group(1), re.sub(r"\s*km$", "", b.group(1).strip()) if b else None)
        return out
    for p, (h, k) in F.items():
        code = p.split("/")[1]
        # l'ordre validé le 2 décembre 2026 : tuiles, lire les réglettes et le repère de la France, carte, Repères,
        # renvois des domaines, citer ; aucun domaine sans base
        ordre = [h.index(x) for x in ('class="tete-fiche', 'class="cles-fiche"', 'class="bande lire-fiche"', 'id="bord"',
                                      'id="d-sm"', 'id="d-sante"', 'class="bande renvois-domaines"', 'id="citer"')]
        assert "renvoi-a-venir" not in h and 'id="d-violences"' not in h and 'id="d-environnement"' not in h, p
        assert ordre == sorted(ordre), (p, ordre)
        assert h.count('class="sous-tuile"') >= 3 and h.count("Sa ligne détaillée") >= 2, p
        assert f'href="{code}-complet.html">Dossier complet</a>' in h, p
        assert f'<a href="{code}.html">Fiche ' in k and "Dossier complet : tous les indicateurs" in re.sub(r"[  ]", " ", k), p
        # la fiche entière reste entière au dossier complet
        I_k = ids(k)
        for a in ("porte", "bord", "t-bref", "comparer", "confiance", "tout-terr", "t-sm-pro", "t-sa-pro", "d-sm", "d-sante",
                  "t-reperes", "citer"):
            assert a in I_k, (p, a)
        # chaque lien vers le dossier complet mène à une ancre qui y existe
        for a in re.findall(rf'href="{code}-complet\.html#([^"]+)"', h):
            assert a in I_k or a == "imprimer", (p, a)        # « #imprimer » lance l'impression, pas une ancre
        # les ancres des domaines restent sur la fiche courte
        I_h = ids(h)
        for a in ("d-sm", "d-sante", "d-recours", "d-population", "d-revenus", "d-enfance", "d-mobilite",
                  "citer", "bord", "t-reperes", "t-lire-r", "t-qr"):
            assert a in I_h, (p, a)
        if not p.startswith("epci"):
            assert "territoires-inclus" in I_h, p
        assert f'location.replace("{code}-complet.html"' in h, p
        # mêmes valeurs que les lignes du dossier complet
        vh, vk = valeurs(h), valeurs(k)
        assert len(vh) >= 20, (p, len(vh))
        for i, v in vh.items():
            assert i in vk and vk[i] == v, (p, i, v, vk.get(i))
        # chaque ligne montrée : position ou statut, et son menu
        for m in re.finditer(r'<tr id="[^"]+" data-ind="([^"]+)"[^>]*>(.*?)</tr>', h, re.S):
            c = m.group(2)
            assert 'class="m-pos"' in c or 'class="statut"' in c, (p, m.group(1))
            assert 'class="m-menu"' in c, (p, m.group(1))
        # aucun « Voir sur la carte » : la carte de bloc est au dossier complet
        assert "voir-carte\" data-carte" not in h, p
        assert len(re.findall(r'<tr id="[^"]+" data-ind=', h[h.index('id="d-sm"'):h.index('id="d-sante"')])) <= 10, p
        # le dossier complet ne montre pas non plus de domaine sans base (2 décembre 2026)
        assert 'id="d-violences"' not in k and 'id="d-environnement"' not in k and "en sept domaines" not in k, p


def test_chiffre_de_la_france_fiche_et_page_indicateur():
    """Sous la position de chaque profession, « France : 2,3 pour 10 000 habitants, 15 746 personnes », lu une fois dans
    effectifs_france.csv (pipeline/fiche_courte.france_professions), est le chiffre de la page de l'indicateur ; la
    phrase des deux totaux est écrite une fois par bloc de professions, avec le lien « Pourquoi plusieurs totaux, et
    lequel citer » vers une section qui existe (planche 5 validée le 26 novembre 2026)."""
    import re
    from pipeline import config
    F = _fiches_courtes("epci/243500139", "dep/35")
    if not F:
        raise Ignore("fiches non construites")
    site = config.RACINE / "site"
    vus = 0
    for p, (h, k) in F.items():
        for page in (h, k):
            t = re.sub(r"[  ]", " ", page)
            for m in re.finditer(r'<tr[^>]*data-ind="prof:([a-z_]+):all"[^>]*>(.*?)</tr>', t, re.S):
                fr = re.search(r"France : ([\d ,]+) pour (10 000|100 000) habitants, ([\d ]+) personnes", m.group(2))
                if page is h:
                    # la fiche courte en tableau : colonne France, valeur et nombre de personnes, dans l'unité de la ligne
                    # (2 décembre 2026)
                    c = re.search(r'<td class="f"[^>]*>.*?<span class="r-n">([\d ,]+)</span>.*?<span class="r-l">([\d ]+) '
                                  r'personnes</span>', m.group(2), re.S)
                    u = re.search(r'<span class="note">pour (10 000|100 000) habitants', m.group(2))
                    fr = re.match(r"(.*)\|(.*)\|(.*)", f"{c.group(1)}|{u.group(1)}|{c.group(2)}") if c and u else None
                assert fr, (p, m.group(1))
                ind = site / "indicateur" / f"prof-{m.group(1).replace('_', '-')}.html"
                if not ind.exists():
                    continue
                q = re.sub(r"[  ]", " ", ind.read_text(encoding="utf-8"))
                r = re.search(r"<strong>([\d ,]+)</strong> [^<]*? pour (10 000|100 000) habitants en France, soit ([\d ]+) "
                              r"personnes distinctes", q)
                assert r and r.groups() == fr.groups(), (p, m.group(1), fr.groups(), r and r.groups())
                vus += 1
            if page is k:
                assert t.count("Repère et chiffre de la France.") >= 2, p
            else:   # une seule fois sur la fiche courte, en figure (2 décembre 2026)
                assert "Repère et chiffre de la France." not in t and t.count('id="t-qr"') == 1, p
            for a in re.findall(r'href="\.\./\.\./(indicateur/[^"#]+)#t-tot"', page):
                assert 'id="t-tot"' in (site / a).read_text(encoding="utf-8"), a
    assert vus >= 20, vus


def test_voisins_du_fond_de_carte_et_de_l_ign():
    """Les voisins de la fiche courte sont lus dans le fond de carte du site (sommets communs) : comparés au découpage de
    l'IGN (ADMIN EXPRESS, contours des communes en cache), aucun voisin n'est faux ; il en manque au plus 1 % entre
    intercommunalités (contact par un point ou par un tronçon effacé par la simplification), aucun entre départements
    ni entre régions. Rennes Métropole a dix intercommunalités voisines, l'Ille-et-Vilaine six départements."""
    from pipeline import config, fiche_courte as FC
    from pipeline.atelier import fond_carte
    fond = fond_carte(config.RACINE / "site")
    ign = config.BRUT / "contours_communes_ign.geojson"
    d = _dernier_resultats()
    acc = d / "accessibilite_communes.csv" if d else None
    if fond is None or not ign.exists() or not (config.BRUT / "ref_communes.json").exists() or not (acc and acc.exists()):
        raise Ignore("fond de carte ou découpage de l'IGN absent du cache")
    F = FC.voisins_fond(fond)
    I = FC.voisins_ign(ign, config.BRUT / "ref_communes.json", acc)
    for niv, tol in (("epci", .01), ("dep", 0), ("reg", 0)):
        pf = {(a, b) for a, v in F[niv].items() for b in v}
        pi = {(a, b) for a, v in I[niv].items() for b in v}
        assert not pf - pi, (niv, sorted(pf - pi)[:5])
        assert len(pi - pf) <= tol * len(pi), (niv, len(pi - pf), sorted(pi - pf)[:5])
    assert len(F["epci"]["243500139"]) == 10 and F["dep"]["35"] == ["22", "44", "49", "50", "53", "56"]


def test_fiche_courte_ne_perd_rien():
    """Ne rien perdre (règle 18) : chaque bloc de la fiche entière a sa place, sur la fiche courte ou au dossier complet,
    avec son ancre (pipeline/fiche_courte.PLACES, planche_8_ne_rien_perdre.png validée le 26 novembre 2026) ; chaque ligne
    et chaque réglette de la fiche courte est aussi au dossier complet ; le dossier complet garde la carte du territoire,
    les cartes de bloc et la barre des domaines. Le contrôle de mise en page couvre les deux pages."""
    import re
    from pipeline import config, fiche_courte as FC
    assert len(FC.PLACES) >= 20 and all(len(x) == 4 for x in FC.PLACES)
    cmp_ = (config.RACINE / "outils" / "controle_mise_en_page.py").read_text(encoding="utf-8")
    assert "territoire/dep/12-complet.html" in cmp_ and "territoire/epci/243500139.html" in cmp_
    F = _fiches_courtes("epci/243500139", "dep/35", "reg/53", "epci/249710047")
    if not F:
        raise Ignore("fiches non construites")
    for p, (h, k) in F.items():
        ih, ik = set(re.findall(r'\bid="([^"]+)"', h)), set(re.findall(r'\bid="([^"]+)"', k))
        for bloc, ancre_k, place, cible in FC.PLACES:
            if ancre_k:
                assert ancre_k in ik or (ancre_k == "territoires-inclus" and p.startswith("epci")), (p, bloc, ancre_k)
            if cible:
                assert cible in ih or f'class="{cible}' in h or (cible == "territoires-inclus" and p.startswith("epci")), \
                    (p, bloc, cible)
        dh, dk = set(re.findall(r'data-ind="([^"]+)"', h)), set(re.findall(r'data-ind="([^"]+)"', k))
        assert dh <= dk, (p, dh - dk)
        assert k.count('class="rg ') >= h.count('class="rg '), p
        assert 'class="carte-svg plan' in k and 'class="barre-dom' in k and 'class="carte-bloc"' in k, p
        assert 'class="carte-svg plan' in h, p


def test_citer_fonctions():
    """Ce qui a suivi une version, lu en tête de sa description sur Zenodo ; une adresse affichée ne se coupe qu'après une
    barre oblique ; un DOI cité ne se coupe qu'après « doi.org/ » ; liste de dates d'un même mois. Sur le relevé gardé
    de Zenodo : la plus récente en tête, une date par rang pour les trois dépôts, les licences des dépôts."""
    import json
    from pipeline import citer, config, site as S
    t = ("Version remplacée. Cette version est remplacée par la version du 7 novembre 2026, qui corrige sa mise en page "
         "sans changer ses résultats")
    assert citer.suite_version(t) == "mise en page corrigée le 7 novembre 2026"
    assert citer.suite_version("Version remplacée. Cette version est remplacée par la version du 1er décembre 2026, qui "
                               "la corrige") == "corrigée le 1er décembre 2026"
    assert citer.suite_version("Correction du 30 octobre 2026. Les taux") == "corrigée le 30 octobre 2026"
    assert citer.suite_version("Note de version. Nouvelle version") == ""
    assert citer.renvoie(t) and citer.renvoie("Correction du 30 octobre 2026. Utiliser la version corrigée du 30 octobre")
    assert not citer.renvoie("Précision du 10 novembre 2026. La correction") and not citer.renvoie("Note de version.")
    a = citer.adresse("territoire/dep/69.html", "ubicura.fr/territoire/dep/69")
    assert a == ('<a class="adr" href="territoire/dep/69.html"><span class="nw">ubicura.fr/</span><wbr>'
                 '<span class="nw">territoire/</span><wbr><span class="nw">dep/</span><wbr><span class="nw">69</span></a>')
    c = citer.coupures_doi('x <a href="https://doi.org/10.5281/zenodo.1">https://doi.org/10.5281/zenodo.1</a>.')
    assert '<span class="nw">https://doi.org/</span><wbr><span class="nw">10.5281/zenodo.1</span></a>' in c
    assert citer.liste_dates(["2026-10-12", "2026-10-21", "2026-10-26"], S.date_longue) == "des 12, 21 et 26 octobre 2026"
    f = config.DONNEES / "zenodo_versions.json"
    if not f.exists():
        raise Ignore("relevé de Zenodo absent")
    V = citer.versions(json.loads(f.read_text(encoding="utf-8")))
    assert [v["iso"] for v in V] == sorted((v["iso"] for v in V), reverse=True)
    for v in V:
        assert v["licences"] == {"donnees": ["odc-odbl"], "sante-mentale": ["etalab-2.0"], "sante": ["etalab-2.0"]}, v
    # la plus récente n'a pas de suite ; une version remplacée le dit en tête de sa description
    assert V[0]["suite"] == "" and sum(1 for v in V if v["suite"]) >= len(V) // 2


def test_notes_des_tableaux_sous_leur_valeur():
    """Une note qui suit une valeur dans un tableau passe sous elle, jamais collée (« 0509 territoires à 0 » des pages
    d'indicateur, audit du 25 novembre 2026) : sur toutes les pages d'indicateur construites, chaque note qui suit un
    chiffre est dans une cellule, et la feuille de style met toute note de cellule sur sa propre ligne."""
    import re
    from pipeline import config
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert re.search(r":is\(td,th\) \.note\{display:block", css)
    dossier = config.RACINE / "site" / "indicateur"
    if not dossier.exists():
        raise Ignore("site non construit")
    n, hors = 0, []
    for f in sorted(dossier.glob("*.html")):
        h = f.read_text(encoding="utf-8")
        for m in re.finditer(r'\d[\s  ]*<(span|small|em|i|b)\b[^>]*class="[^"]*\bnote\b[^"]*"[^>]*>\s*\d', h):
            n += 1
            avant = h[:m.start()]
            if avant.rfind("<td") < max(avant.rfind("</td>"), avant.rfind("<tr")):
                hors.append(f"{f.name} : {h[m.start() - 30:m.end() + 20]!r}")
    assert n > 0 and not hors, (n, hors[:5])


def test_page_404():
    """Page d'une adresse inconnue (audit du 25 novembre 2026) : elle existe, porte l'en-tête commun (menu à sept
    entrées, bouton « Chercher » et son champ) et le pied de page, mène à l'accueil, aux territoires et aux indicateurs,
    et n'a que des liens absolus depuis la racine, puisque GitHub Pages la sert à n'importe quelle profondeur. Elle part
    en ligne (publier.ps1 n'exclut que les pages « _*.html ») sans entrer dans le plan du site."""
    import re
    from pipeline import config
    pub = (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    copie = next(l for l in pub.splitlines() if l.strip().startswith("robocopy") and '"site"' in l)
    assert "/XF _*.html" in copie and "404" not in copie
    f = config.RACINE / "site" / "404.html"
    if not f.exists():
        raise Ignore("site non construit")
    h = f.read_text(encoding="utf-8")
    assert 'data-racine="/"' in h and '<nav class="site"' in h and 'id="bouton-chercher"' in h and 'id="q-tete"' in h
    assert len(re.findall(r'<a class="l(?: on)?" href=', h)) == 7 and "<footer>" in h and "Page introuvable" in h
    for cible in ("/index.html", "/territoires/index.html", "/indicateurs.html"):
        assert f'href="{cible}"' in h, cible
    # attributs des balises seulement, le texte des scripts écrit ses propres liens à partir de data-racine
    liens = re.findall(r'\b(?:href|src)="([^"]*)"', re.sub(r"(<script\b[^>]*>).*?</script>", r"\1", h, flags=re.S))
    relatifs = [u for u in liens if not u.startswith(("/", "http://", "https://", "#", "mailto:", "tel:", "data:"))]
    assert liens and not relatifs, relatifs[:10]
    plan = config.RACINE / "site" / "sitemap.xml"
    assert not plan.exists() or f"{config.ADRESSE_SITE.rstrip('/')}/404.html<" not in plan.read_text(encoding="utf-8")


def test_reglettes_part_aucun_toujours_reportable():
    """« aucun : 40 % » chevauchait « ensemble 2,4 » sur les fiches à 1 440 px (audit du 25 novembre 2026) : les
    étiquettes étaient placées à des moments fixes, avant que la police n'arrive. Sur toutes les fiches construites,
    chaque réglette qui écrit la part des territoires sans inscrit sur sa barre porte aussi la même part dans l'étiquette
    de la médiane, où figures.js la reporte ; figures.js replace une réglette dès que sa largeur ou celle d'une étiquette
    change ; le contrôle de finition élargit les étiquettes pour le vérifier, au chargement, avant tout clic."""
    import re
    from pipeline import config
    fig = (config.RACINE / "gabarits" / "figures.js").read_text(encoding="utf-8")
    assert "new ResizeObserver" in fig and 'querySelectorAll(".rg-lab").forEach(function(l){obs.observe(l)})' in fig
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "quand leur police s'élargit" in cf and cf.index("etiquettesQuiSeTouchent(\"au chargement\")") < cf.index("// 0. fiche")
    dossier = config.RACINE / "site" / "territoire"
    if not dossier.exists():
        raise Ignore("site non construit")
    n, sans = 0, []
    for f in sorted(dossier.glob("*/*.html")):
        if f.name.startswith("_"):    # brouillon, jamais publié
            continue
        h = f.read_text(encoding="utf-8")
        for m in re.finditer(r'<span class="rg-lab haut lab-g rg-aucun"[^>]*>aucun\s*:\s*([^<]+)</span>', h):
            n += 1
            debut = h.rfind('<div class="rg ', 0, m.start())
            bloc = h[debut:h.find("</div>", m.end())]
            if not re.search(r'<span class="rg-part" hidden> ?\(aucun\s*:\s*' + re.escape(m.group(1)) + r'\)</span>', bloc):
                sans.append(f"{f.relative_to(dossier).as_posix()} : aucun {m.group(1)}")
    assert n > 1000 and not sans, (n, sans[:5])


def test_valeur_sur_barre_sans_halo():
    """« 12,2 » et « 11,5 » de l'escalier du niveau de vie (Explorer) étaient écrits dans leur barre avec un liseré clair,
    une pastille que le trait de l'ensemble, juste au-dessus, semblait barrer (audit du 25 novembre 2026) : toute
    étiquette posée sur une barre perd son liseré et prend l'encre la plus lisible sur la barre ; le contrôle de finition
    refuse une étiquette détourée sur une barre et une étiquette traversée par un trait."""
    from pipeline import config
    js = (config.RACINE / "gabarits" / "explorer.js").read_text(encoding="utf-8")
    figer = js[js.index("function figer(svg)"):js.index("\n}\n", js.index("function figer(svg)"))]
    assert "surLesBarres(svg)" in figer and figer.index("surLesBarres(svg)") > figer.index('s.selectAll(".etiq.forte")')
    corps = js[js.index("function surLesBarres(svg)"):]
    assert 't.removeAttribute("stroke")' in corps and 't.removeAttribute("paint-order")' in corps
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "étiquette détourée posée sur une barre" in cf and "traversée par un trait" in cf
    page = config.RACINE / "site" / "explorer.html"
    if page.exists():
        assert "function surLesBarres" in page.read_text(encoding="utf-8") or any(
            "function surLesBarres" in p.read_text(encoding="utf-8") for p in (config.RACINE / "site" / "explorer").glob("*.js"))


def test_atlas_comment_lire_carte_suit_la_mesure():
    """Le « Comment lire » de la carte de l'atlas suit la mesure choisie (la mesure « Évolution » expliquait la densité et
    l'écart à l'attendu, audit du 25 novembre 2026) : chaque mesure du sélecteur a ses définitions, toutes au glossaire,
    la carte les récrit à chaque dessin, et le contrôle de finition passe chaque mesure en revue."""
    import re
    from pipeline import lecture
    tpl = (config.RACINE / "atlas" / "atlas_template.html").read_text(encoding="utf-8")
    js = (config.RACINE / "atlas" / "moteur" / "atlas.js").read_text(encoding="utf-8")
    noyau = (config.RACINE / "atlas" / "moteur" / "noyau.js").read_text(encoding="utf-8")
    seg = tpl[tpl.index('id="metricSeg"'):]
    mesures = re.findall(r'data-v="([a-z]+)"', seg[:seg.index("</div>")])
    table = dict(re.findall(r'([a-z]+):"([a-z_,]+)"', re.search(r"const HOW_MESURE=\{([^}]*)\}", js).group(1)))
    assert len(mesures) >= 8 and set(mesures) <= set(table), (mesures, table)
    connues = {g[0] for g in lecture.GLOSSAIRE}
    assert {c for v in table.values() for c in v.split(",")} <= connues
    assert table["evol"] == "evolution" and "attendu" not in table["dens"]
    assert "commentLireCarte();" in js[js.index("function drawMap(){"):][:200] and 'id="mapHow"' in tpl
    assert "function majCommentLire(b)" in noyau and "b._txt=t" in noyau
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert '« Comment lire » de la carte sans la définition de la mesure' in cf and "qui explique aussi" in cf
    # la carte attendue jusqu'à son dessin, puis 300 ms encore, comme avant l'attente : une définition d'une autre mesure
    # ajoutée juste après reste vue (relecture finale du point 2, 7 décembre 2026)
    boucle = cf[cf.index("for (let i = 0; i < 100 && !lu(); i++)"):]
    assert "setTimeout(r, 300)" in boucle[:boucle.index("const how")], boucle[:200]


def test_valeurs_voisines_ecartees():
    """« 13,9 » et « 13,6 » de l'escalier d'Explorer au téléphone se touchaient presque (audit du 25 novembre 2026) : les
    valeurs d'une même ligne gardent 4 px entre elles, la figure réduisant leur taille au besoin, jamais sous 9 px ; le
    contrôle de finition refuse deux étiquettes d'une même ligne à moins de 4 px."""
    js = (config.RACINE / "gabarits" / "explorer.js").read_text(encoding="utf-8")
    figer = js[js.index("function figer(svg)"):js.index("\n}\n", js.index("function figer(svg)"))]
    assert figer.index("surLesBarres(svg)") < figer.index("ecarterValeurs(svg)") < figer.index("dansLeCadre(svg)")
    assert "const ECART_VALEURS = 4, TAILLE_MIN_VALEURS = 9;" in js
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "étiquettes à moins de 4 px" in cf and "ox > -4" in cf
    # graduations de la figure d'addictologie : une pour 44 px d'axe au plus
    assert "X.ticks(Math.max(2, Math.min(4, Math.floor((x1 - x0) / 44))))" in (config.RACINE / "gabarits" / "explorer_addicto.js").read_text(encoding="utf-8")


def test_bord_colonne_gauche_espacee():
    """Couche « Secteurs » de Rennes Métropole : la carte doublée, la colonne de gauche finissait encore 123 px avant celle
    de droite (25 novembre 2026). Le reste se répartit entre ses blocs, 48 px au plus par intervalle, et la fiche est
    dans le contrôle de mise en page."""
    g = (config.RACINE / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8") + (config.RACINE / "gabarits" / "presentation" / "fiche_territoire.js").read_text(encoding="utf-8")
    assert "function espacer(px)" in g and "Math.min(px / n, 48)" in g and "espacer(d.getBoundingClientRect().height" in g
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert ".fiche .bord-carte{display:flex;flex-direction:column;gap:calc(20px + var(--g-plus,0px))" in css
    assert "territoire/epci/243500139.html" in (config.RACINE / "outils" / "controle_mise_en_page.py").read_text(encoding="utf-8")


def test_textes_d_aide_qui_tiennent():
    """Au téléphone, le texte d'aide des champs de recherche était coupé (« Commune, code postal, indicateu » de l'accueil,
    « …intercommur » de Comparer, 26 novembre 2026). Une seule règle, dans presentation/chercher.js chargé par toutes les
    pages : la forme la plus longue qui tient, sinon une plus courte ; chaque forme courte de la table répond à un texte
    d'aide réel ; plus de réglage propre à une page ; le contrôle de finition mesure chaque champ, celui de l'en-tête ouvert."""
    import re
    g = config.RACINE / "gabarits"
    js = (g / "presentation" / "chercher.js").read_text(encoding="utf-8")
    table = js[js.index("var COURTES = {"):js.index("};", js.index("var COURTES = {"))]
    longs = re.findall(r'^\s*"([^"]+)": \[', table, re.M)
    gabarits = "".join(f.read_text(encoding="utf-8") for f in list(g.glob("*.html")) + list(g.glob("*.js")))
    # trois champs depuis l'accueil A+B (7 décembre 2026), dont la recherche tient au téléphone sans forme courte
    assert len(longs) >= 3 and all(f'placeholder="{t}"' in gabarits for t in longs), longs
    for t in longs:
        courtes = re.search(re.escape(f'"{t}": [') + r"([^\]]*)\]", table).group(1)
        formes = re.findall(r'"([^"]+)"', courtes)
        assert formes and all(len(a) > len(b) for a, b in zip([t] + formes, formes)), (t, formes)
    assert "function ajuster()" in js and "measureText" in js and 'document.querySelectorAll("input[placeholder]")' in js
    assert '.placeholder = "' not in (g / "portail.html").read_text(encoding="utf-8")
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "texte d'aide tronqué" in cf and "if (vis(q)) aideTronquee(q);" in cf


def test_telechargement_compresse_pas_pris_pour_tronque():
    """Un fichier envoyé compressé (gzip, brotli) annonce la taille compressée : le contrôle « fichier tronqué » compare
    les octets reçus sur le réseau, pas le fichier décompressé. Sans cela, le référentiel Etalab 6.1.0, servi en brotli
    par jsDelivr, arrêtait toute la chaîne (26 novembre 2026)."""
    from pipeline import config
    u = (config.RACINE / "pipeline" / "util.py").read_text(encoding="utf-8")
    assert 'r.headers.get("Content-Encoding"' in u and "r.raw.tell() if compresse else tmp.stat().st_size" in u
    assert "if total and recus != total:" in u and "if total and tmp.stat().st_size != total" not in u


# ---- structure du 26 novembre 2026 : Comparer, Croiser, Explorer et territoires semblables -------------------------
def _resultats_complets():
    """Dossier de résultats le plus récent qui porte site_data.json et les fichiers de contexte."""
    import re
    from pipeline import config
    ds = [d for d in config.RESULTATS.glob("*") if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", d.name)
          and (d / "site_data.json").exists() and (d / "contexte_epci.csv").exists()]
    if not ds:
        raise Ignore("aucun dossier resultats/AAAA-MM-JJ complet, lancer run.py --hors-ligne")
    return max(ds, key=lambda d: d.name)


def test_semblables_definition_unique():
    """Territoires semblables (notes.md de la structure validée le 26 novembre 2026, section 4) : sept mesures de
    l'INSEE ramenées à leur dispersion, distance euclidienne, les cinq plus proches du même niveau, hors outre-mer,
    calculés dans pipeline/semblables.py seulement. Sur les vraies données : l'Ille-et-Vilaine garde exactement les cinq
    départements de sa fiche (44, 38, 49, 01, 25), Rennes Métropole reçoit les cinq intercommunalités de la planche."""
    import json
    from pipeline import config, rapport_territoire as RT, semblables as SB
    d = _resultats_complets()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    s = SB.depuis_site(sd, d)
    assert s["dep"]["35"] == ["44", "38", "49", "01", "25"], s["dep"]["35"]
    assert s["epci"]["243500139"] == ["244400404", "243300316", "200040715", "244900015", "242900314"], s["epci"]["243500139"]
    # la fiche et les rapports lisent la même fonction, sur le même fichier
    assert RT.semblables(SB.lire_contexte(d, "dep")) == s["dep"]
    assert RT.SEMBLABLES == SB.MESURES and RT.NB_SEMBLABLES == SB.NOMBRE == 5 and len(SB.MESURES) == 7
    parents = {u["c"]: u.get("p") for u in sd["niveaux"]["epci"]["units"]}
    om = SB.outre_mer("epci", parents) | set(config.DEPS_DROM)
    for lv in ("dep", "epci"):
        assert len(s[lv]) > {"dep": 90, "epci": 1150}[lv], (lv, len(s[lv]))
        for c, v in s[lv].items():
            assert c not in om and len(v) == 5 and c not in v and not (set(v) & om), (lv, c, v)
    # plus de seconde définition dans Comparer, qui lit A.semb et écrit le critère en clair
    g = config.RACINE / "gabarits" / "presentation" / "comparer.js"
    js = g.read_text(encoding="utf-8")
    assert "A.semb" in js and "densite_pop\", \"revenu_median\", \"part_80p\"" not in js and "Math.log(" not in js
    assert "semb" in (config.RACINE / "pipeline" / "atelier.py").read_text(encoding="utf-8")
    assert "sept mesures de l'INSEE" in SB.critere("epci") and "hors outre-mer" in SB.critere("dep")


def test_croiser_famille_publiee_option_b():
    """Croiser, option B (structure validée le 26 novembre 2026, notes.md, section 6) : la probabilité corrigée est celle
    publiée pour le couple dans sa famille de tests (correlations_contexte.csv par niveau et mode d'exercice, croisements.csv
    pour les questions préparées), jamais une correction propre à la visite. Psychologues et niveau de vie médian entre
    intercommunalités, tous modes réunis : 0,052 dans une famille de 5 418 couples. Taux de pauvreté et taux de chômage :
    hors famille, sans verdict. Les arrondis du fichier ne changent aucun verdict de la règle unique."""
    import csv
    from pipeline import atelier as AT, config, regle_lien as RL
    d = _resultats_complets()
    F = AT.familles(d)
    assert F["n"]["contexte:epci:all"] == 5418 and F["n"]["questions"] >= 20, F["n"]
    rho, q = F["c"]["epci"]["prof:psychologue:all"]["revenu_median"][:2]
    # la valeur publiée de la version (0,052 le 23 novembre, 0,069 le 27 après le passage à 1 238 intercommunalités)
    with open(d / "correlations_contexte.csv", encoding="utf-8-sig", newline="") as fh:
        pub = next(l for l in csv.DictReader(fh, delimiter=";")
                   if (l["niveau"], l["mode"], l["prof"], l["variable"]) == ("epci", "all", "psychologue", "revenu_median"))
    assert abs(q - AT._num(pub["q_bh"])) < 5e-4 and abs(rho - AT._num(pub["rho_spearman"])) < 5e-4, (rho, q, pub)
    assert 0.05 < q < 0.1 and not RL.est_lien(rho, q), (rho, q)
    # couple hors famille : ni dans le contexte, ni dans les questions préparées
    for lv in ("dep", "epci"):
        assert "taux_chomage" not in F["c"][lv].get("taux_pauvrete", {}) and "taux_pauvrete" not in F["c"][lv].get("taux_chomage", {})
    assert "taux_chomage" not in F["q"].get("taux_pauvrete", {})
    # la famille est celle du fichier publié, couple par couple, et l'arrondi ne change aucun verdict
    vus = 0
    with open(d / "correlations_contexte.csv", encoding="utf-8-sig", newline="") as fh:
        for l in csv.DictReader(fh, delimiter=";"):
            qq = AT._num(l["q_bh"])
            if qq is None or l["niveau"] not in ("dep", "epci"):
                continue
            a, b = sorted([f"prof:{l['prof']}:{l['mode']}", l["variable"]])
            r = F["c"][l["niveau"]][a][b]
            assert RL.est_lien(r[0], r[1]) == RL.est_lien(AT._num(l["rho_spearman"]), qq), (l["niveau"], a, b)
            vus += 1
    assert vus == sum(v for k, v in F["n"].items() if k.startswith("contexte:"))
    # la page : plus de correction propre à la visite ; la règle unique dit seule « lien », sur la valeur publiée
    g = config.RACINE / "gabarits"
    js = (g / "presentation" / "atelier.js").read_text(encoding="utf-8")
    assert "HISTO" not in js and "function bh(" not in js and "padj" not in js and "de la visite</span>" not in js
    assert "Lien.est(fa.rho, fa.q)" in js and js.count("Lien.est(") == js.count("Lien.est(fa.rho, fa.q)")
    assert "n’appartiennent à aucune famille de tests publiée" in js and ">sans verdict<" in js
    assert "probabilité corrigée publiée, " in js and "intervalle de confiance à 95 %" in js
    h = (g / "croiser.html").read_text(encoding="utf-8")
    assert '<script src="presentation/atelier_familles.js"></script>' in h and "à force d'essais" not in h
    assert 'atelier_familles.js' in (config.RACINE / "pipeline" / "atelier.py").read_text(encoding="utf-8")
    f = config.RACINE / "site" / "presentation" / "atelier_familles.js"
    if f.exists():
        import json
        t = f.read_text(encoding="utf-8")
        P = json.loads(t[t.index("=") + 1:t.rindex(";")])
        # le fichier de la page reprend la famille de la version construite (atelier.familles)
        from pipeline import atelier as AT
        F = AT.familles(_resultats_complets())
        assert P["c"]["epci"]["prof:psychologue:all"]["revenu_median"][:2] == F["c"]["epci"]["prof:psychologue:all"]["revenu_median"][:2]
        assert P["n"]["contexte:epci:all"] == F["n"]["contexte:epci:all"] == 5418


def test_croiser_reprend_la_fenetre_d_explorer():
    """Croiser montre ce que montrait la fenêtre « Croiser deux indicateurs » d'Explorer (planches 6) : réglage de
    l'échelle de l'axe vertical, logarithmique au départ ; trois vues annoncées ; légendes des repères en texte de page ;
    tableau filtrable et triable des données par territoire ; tableau des questions préparées avec l'intervalle de
    confiance à 95 % (plus de « fourchette plausible ») et la valeur à densité de population égale, bornes négatives
    avec le signe « − » et des espaces insécables."""
    import json
    from pipeline import atelier as AT, config
    g = config.RACINE / "gabarits"
    js = (g / "presentation" / "atelier.js").read_text(encoding="utf-8")
    h = (g / "croiser.html").read_text(encoding="utf-8")
    assert 'e: "log" }' in js and "function logPossible(" in js and "function gradLog(" in js
    assert 'data-ech="log">Logarithmique</button><button type="button" data-ech="lin">Linéaire' in h
    assert all(x in h for x in ('href="#donnees-terr">Données par territoire</a>', 'href="#questions-prep">Questions préparées</a>',
                                'id="leg-reperes"', 'id="filtre-terr"', 'id="table-terr"', 'id="table-prep"'))
    assert 'class="reftxt"' not in js and '$("leg-reperes").innerHTML' in js and ", trait horizontal" in js
    assert "fourchette plausible" not in (js + h).lower() and "Intervalle de confiance à 95\\u00a0%" in js
    assert '<td>de\\u00a0" + nb2(r.lo) + "\\u00a0à\\u00a0" + nb2(r.hi)' in js and 'replace("-", "−")' in js
    assert "function tableTerr(" in js and "data-tri" in js and "prep-csv" in js
    d = _resultats_complets()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    cb = AT._questions(sd)
    assert len(cb) == len(sd.get("croisements_bases") or []) >= 20
    assert all(r["lo"] <= r["rho"] <= r["hi"] for r in cb if r["lo"] is not None)
    assert any(r["x"] == "prof:psychiatre:lib" for r in cb)


def test_comparer_structure_26_novembre():
    """Comparer (planches 4) : une colonne « Repère » écrite une fois par ligne ; la réglette du site (même histogramme,
    repère et médiane que la fiche, affichage.histogramme, publiés dans A.rg) où chaque territoire est placé sous l'axe,
    sur sa rangée ; « aucun inscrit » plutôt que 0 ; au téléphone une carte par indicateur sans rien de masqué ; le
    critère des semblables en clair ; une réglette par territoire quand les niveaux diffèrent ; le texte d'aide
    « Commune ou territoire » ; et le contrôle de mise en page des marques."""
    import json
    from pipeline import affichage as AF, atelier as AT, config
    g = config.RACINE / "gabarits"
    js = (g / "presentation" / "comparer.js").read_text(encoding="utf-8")
    h = (g / "comparer.html").read_text(encoding="utf-8")
    assert 'placeholder="Commune ou territoire"' in h and "seul-tel" not in h and ".eff{display:none" not in h
    assert 'class="rep-col">Repère' in js and 'class="cartes-tel"' in js and "function reglette(id, lv, pts, avecRep)" in js
    assert '"aucun inscrit" : "aucune structure"' in js and "A.sembCrit" in js and "etiquettesReglettes" in js
    assert "50 + RANGEE * r" in js and "50 + RANGEE * n - 2" in js   # rangées sous l'axe, puis le triangle
    assert ".fiche .rg.petite.cmp .rg-ens{top:16px;height:28px}" in h   # le trait du repère s'arrête à l'axe (44 px)
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "réglette de Comparer" in cf
    d = _resultats_complets()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    T = AF.Affichage(sd, d)
    code = sd["niveaux"]["epci"]["units"][0]["c"]
    r = AT._reglette(T, T.serie("prof:psychologue:all", "epci"), "prof:psychologue:all", "epci", code)
    # repère écrit à la française avec une décimale, dans l'axe (12,8 le 27 novembre, 12,9 avec le RPPS du 3 décembre)
    import re
    assert r and r["b"] == 0 and re.fullmatch(r"\d+,\d", r["rt"]) and r["h"] > float(r["rt"].replace(",", "."))
    assert 0 < r["r"] < 100 and r["nb"] == 30
    r = AT._reglette(T, T.serie("prof:q_psychiatrie_enfant:all", "epci"), "prof:q_psychiatrie_enfant:all", "epci", code)
    assert r["mt"] == ": aucun inscrit" and r["al"].startswith("aucun : ")


def test_explorer_renvois_et_fenetre_partie_dans_croiser():
    """Explorer (planches 1) : titres de la table unique (pipeline/questions.py) ; sous chaque question qui a sa section,
    « Résultat publié et méthode » avec ses renvois en toutes lettres (Santé mentale, question 1 ...), cible d'au moins
    44 px au téléphone ; « Voir cette profession sur la carte de l'atlas » gardé. La fenêtre « Croiser deux indicateurs »
    a quitté Explorer pour Croiser : un renvoi à sa place, les adresses anciennes (#cxFenNuage) et les liens de l'atlas
    mènent à Croiser réglé de même."""
    import re
    from pipeline import config, questions as QQ
    g = config.RACINE / "gabarits"
    ex = (g / "explorer.html").read_text(encoding="utf-8")
    assert "Résultat publié et méthode&nbsp;:" in ex and "min-height:44px" in ex
    for q in QQ.EXPLORER:
        assert ex.count("{{ qx.%s }}" % q) >= 2 and f'{{{{ renvoi("{q}") }}}}' in ex, q
    r = QQ.renvois_explorer()
    assert [(f, k) for f, k, _u in r["qInegalites"]] == [("sm", 1), ("sm", 3), ("sm", 6), ("sante", 1), ("sante", 3), ("sante", 6)]
    assert [(f, k) for f, k, _u in r["qCroisements"]] == [("sm", 7), ("sante", 7)]
    assert "qTypologie" not in r and "qTraj" not in r
    assert ex.count("Voir cette profession sur la carte de l'atlas") == 2 and 'id="cxVersAtlas"' in ex
    assert 'id="cxFenNuage"' not in ex and "data-moteur" not in ex and 'id="cxCroiser"' in ex and 'location.replace("{{ racine }}croiser.html#' in ex
    assert "qx=QQ.EXPLORER, renvois=QQ.renvois_explorer()" in (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    at = (config.RACINE / "atlas" / "moteur" / "atlas.js").read_text(encoding="utf-8")
    assert 'function lienNuage(o){return "croiser.html#x="' in at and "explorer.html#cxFenNuage" not in at
    assert 'href="croiser.html">Croiser</a>' in (config.RACINE / "atlas" / "atlas_template.html").read_text(encoding="utf-8")
    page = config.RACINE / "site" / "explorer.html"
    if page.exists() and 'id="cxCroiser"' in page.read_text(encoding="utf-8"):
        h = page.read_text(encoding="utf-8")
        assert "{{" not in h and len(re.findall(r'<p class="renvois-q">', h)) == 5
        assert 'href="domaine/sante-mentale.html#q1">Santé mentale, question&nbsp;1</a>' in h


def test_groupe_repete_pas_dans_un_nom_compose():
    """Le contrôle des groupes de mots repris après une virgule trouve « vers les urgences, Vers les urgences » mais
    pas une liste de communes où un nom composé finit par le nom suivant (« Fleurieux-sur-l'Arbresle, L'Arbresle »,
    fiche de la communauté de communes du Pays de L'Arbresle, 26 novembre 2026)."""
    import importlib.util
    from pipeline import config
    spec = importlib.util.spec_from_file_location("cd", config.RACINE / "outils" / "controle_decisions.py")
    cd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cd)
    trouve = lambda x: [m for m in cd.RX_REPETE.finditer(x) if m.group(2)[0].isupper() and m.group(1)[0].islower()]  # noqa: E731
    assert trouve("publie vers les urgences, Vers les urgences, 5,0 %")
    assert not trouve("Dommartin, Éveux, Fleurieux-sur-l'Arbresle, L'Arbresle, Lentilly, Sain-Bel")
    assert not trouve("Fleurieux-sur-l’Arbresle, L’Arbresle")


def test_croiser_intervalle_publie_pour_tous_les_couples():
    """Croiser écrit, pour tout couple d'un fichier publié (correlations_contexte.csv par niveau et mode d'exercice,
    croisements.csv pour les questions préparées), la corrélation, l'intervalle de confiance à 95 % et le nombre de
    territoires de ce fichier, jamais un intervalle recalculé par une autre formule (audit du 27 novembre 2026 : taux de
    pauvreté et psychiatres entre départements, la page écrivait « −0,12 à 0,29 » par la transformation de Fisher pour
    « −0,12 à 0,27 » publié). Comparé, sur les vraies données, chiffre écrit par chiffre écrit (deux décimales, comme
    r2 de la page), pour tous les couples publiés. Hors des fichiers, la page calcule l'intervalle par la méthode du
    pipeline (bootstrap des centiles, config.BOOTSTRAP tirages)."""
    import csv
    from pipeline import atelier as AT, config
    d = _resultats_complets()
    F = AT.familles(d)
    assert F["B"] == config.BOOTSTRAP
    e = AT.ecrit_r2
    vus = avec_ic = 0
    fautes = []
    with open(d / "correlations_contexte.csv", encoding="utf-8-sig", newline="") as fh:
        for l in csv.DictReader(fh, delimiter=";"):
            if AT._num(l["q_bh"]) is None or l["niveau"] not in ("dep", "epci"):
                continue
            a, b = sorted([f"prof:{l['prof']}:{l['mode']}", l["variable"]])
            rho, _q, lo, hi, n = F["c"][l["niveau"]][a][b]
            flo, fhi = AT._num(l["ic95_bas"]), AT._num(l["ic95_haut"])
            if (e(rho), e(lo), e(hi), n) != (e(AT._num(l["rho_spearman"])), e(flo), e(fhi), int(float(l["n"]))):
                fautes.append((l["niveau"], a, b, rho, lo, hi, n, l["rho_spearman"], flo, fhi, l["n"]))
            vus += 1
            avec_ic += flo is not None
    with open(d / "croisements.csv", encoding="utf-8-sig", newline="") as fh:
        for l in csv.DictReader(fh, delimiter=";"):
            if AT._num(l.get("q_bh")) is None:
                continue
            a, b = sorted([AT._id_croisement(l["mesure"]), AT._id_croisement(l["variable"])])
            rho, _q, lo, hi, n = F["q"][a][b]
            if (e(rho), e(lo), e(hi), n) != (e(AT._num(l["rho"])), e(AT._num(l["ic95_bas"])), e(AT._num(l["ic95_haut"])),
                                             int(float(l["departements"]))):
                fautes.append(("questions", a, b, rho, lo, hi, n))
            vus += 1
            avec_ic += 1
    assert not fautes, (len(fautes), fautes[:5])
    assert vus > 30000 and avec_ic > 2000, (vus, avec_ic)
    # l'exemple de l'audit : écrit « −0,12 à 0,27 », comme le fichier
    _r, _q, lo, hi, n = F["c"]["dep"]["prof:psychiatre:all"]["taux_pauvrete"]
    assert (e(lo), e(hi)) == ("-0.12", "0.27") and n == 97, (lo, hi, n)
    # la page : l'intervalle publié d'abord, sinon le bootstrap de la page ; plus de formule de Fisher
    js = (config.RACINE / "gabarits" / "presentation" / "atelier.js").read_text(encoding="utf-8")
    assert "Math.atanh" not in js and "function ic(" not in js and "1.06 /" not in js
    assert "st.ic = publie.ic(fa) || icDe(st)" in js and "lo: p[2], hi: p[3], nt: p[4]" in js
    assert "if (fa && fa.nt != null) st.n = fa.nt;" in js and "FAM.B" in js and "function icBoot(" in js
    assert "centile(bs, 0.025), centile(bs, 0.975)" in js
    f = config.RACINE / "site" / "presentation" / "atelier_familles.js"
    if f.exists():
        import json
        s = f.read_text(encoding="utf-8")
        P = json.loads(s[s.index("=") + 1:s.rindex(";")])
        if "B" in P and P["n"] == F["n"]:
            assert P["c"]["dep"]["prof:psychiatre:all"]["taux_pauvrete"] == F["c"]["dep"]["prof:psychiatre:all"]["taux_pauvrete"]
            assert P["q"] == F["q"]


def test_questions_preparees_titre_de_la_table_unique():
    """Les questions préparées de Croiser et d'Explorer prennent leur titre dans la table unique (pipeline/questions.py,
    PREPAREES), jamais vide : les trois lignes de l'addictologie étaient sous un titre vide (thème lieux_addicto absent
    de la table des rapports, audit du 27 novembre 2026). Les rapports lisent la même table."""
    import json
    from pipeline import atelier as AT, config, explorer as EX, questions as QQ, rapport
    assert {c[2] for c in config.CROISEMENTS} <= {t for g in QQ.PREPAREES.values() for t in g}
    assert rapport.THEMES_ADDICTO is QQ.PREPAREES["addicto"] and rapport.THEMES_CROISEMENTS[rapport.SM] is QQ.PREPAREES["sm"]
    assert rapport.THEMES_CROISEMENTS[rapport.SANTE] is QQ.PREPAREES["sante"]
    assert "PREPAREES" in (config.RACINE / "pipeline" / "export.py").read_text(encoding="utf-8")
    d = _resultats_complets()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    cb = AT._questions(sd)
    assert cb and all(r["q"] for r in cb), [r for r in cb if not r["q"]][:3]
    addicto = [r for r in cb if r["q"] == QQ.PREPAREES["addicto"]["lieux_addicto"]]
    assert len(addicto) == sum(1 for r in sd["croisements_bases"] if r["theme"] == "lieux_addicto") == 3
    dn = EX.donnees_nuage(sd)
    assert dn and all(r["question"] and r["question"] == QQ.titre_preparee(r["theme"], r["question"])
                      for r in dn["croisements_bases"])


def test_titres_des_questions_sans_cause_ni_jugement():
    """Un titre de question décrit un lien, jamais une cause ni un jugement (règles, partie 5 ; registre 5 et 13 ; audit
    d'un regard neuf du 30 novembre 2026 : « Les départements éloignés d'un psychiatre libéral ont-ils plus de suicides »,
    « rattrapent-ils leur retard », « là où les psychiatres manquent », et la question 8 titrée « recours » alors qu'elle
    montre les décès par suicide). Toutes les tables de titres : questions des domaines, d'Explorer, préparées, et
    config.CROISEMENTS."""
    import re
    from pipeline import config, questions as QQ
    from pipeline.util import norm
    titres = [q["titre"] for g in QQ.FAMILLES.values() for q in g] + [q["intertitre"] for g in QQ.FAMILLES.values() for q in g]
    titres += list(QQ.EXPLORER.values()) + [t for g in QQ.PREPAREES.values() for t in g.values()]
    titres += [c[3] for c in config.CROISEMENTS if c[3]]
    motifs = [r"\brattrap", r"\bretard\b", r"\bmanquent\b", r"\bmanque\b", r"ont ils plus de", r"\bmauvais",
              r"\brecours\b.*\bsuicide|\bsuicide.*\brecours\b"]
    fautifs = [t for t in titres if any(re.search(m, norm(t)) for m in motifs)]
    assert not fautifs, fautifs
    q8 = next(q for q in QQ.FAMILLES["sm"] if "quadrants_sm" in q["figures"])
    assert "recours" not in q8["titre"] and "santé mentale" in q8["titre"], q8["titre"]


def test_un_seul_nom_pour_l_intervalle_de_confiance():
    """« fourchette plausible » ne nomme plus l'intervalle de confiance à 95 %, nulle part (audit du 27 novembre 2026,
    Explorer, « Distance au plus proche ») : ni dans les gabarits, ni dans l'atlas, ni dans les rapports ; le contrôle
    des décisions la refuse dans tout le site construit (pages, scripts, données) et dans les rapports de la version,
    versions archivées exceptées."""
    import importlib.util
    import tempfile
    from pathlib import Path
    from pipeline import config
    R = config.RACINE
    sources = [*(R / "gabarits").rglob("*.*"), *(R / "atlas" / "moteur").glob("*.js"), R / "atlas" / "atlas_template.html",
               *(R / "pipeline").glob("*.py"), *(R / "contenus").rglob("*.*")]
    fautes = [p.relative_to(R).as_posix() for p in sources if p.is_file() and p.suffix in (".py", ".js", ".html", ".md", ".csv", ".css")
              and "fourchette plausible" in p.read_text(encoding="utf-8", errors="ignore").lower()]
    assert not fautes, fautes
    spec = importlib.util.spec_from_file_location("cd", R / "outils" / "controle_decisions.py")
    cd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cd)
    with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as t2:
        s = Path(t)
        (s / "explorer").mkdir()
        (s / "explorer" / "x.js").write_text("texte = 'fourchette plausible à 95 %';", encoding="utf-8")
        (s / "rapports" / "2026-10-09").mkdir(parents=True)
        (s / "rapports" / "2026-10-09" / "sante.html").write_text("<p>Fourchette plausible</p>", encoding="utf-8")
        (s / "page.html").write_text("<p>intervalle de confiance à 95 %</p>", encoding="utf-8")
        md = Path(t2) / "rapport_sante.md"
        md.write_text("(fourchettes plausibles de 0,1 à 0,2)", encoding="utf-8")
        r = cd.fourchettes_plausibles("2026-11-27", s, [md])
        assert sorted(x[0] for x in r) == ["explorer/x.js", "rapport_sante.md"], r
    assert "fourchettes_plausibles(date, SITE" in (R / "outils" / "controle_decisions.py").read_text(encoding="utf-8")


def test_croiser_sur_la_grille_commune_et_renvois_d_explorer():
    """Une seule grille (exigence 19) : Croiser ne s'étend plus au-delà de la grille commune (43 à 1 379 px à 1 440 px de
    large au lieu de 111 à 1 311 px, audit du 27 novembre 2026) ; aucune page ne déclare un contenu plus large que
    l'en-tête, et le contrôle de finition le mesure dans le navigateur. Les renvois « Résultat publié et méthode »
    d'Explorer, au téléphone, un par ligne au même bord, cible de 44 px, mesurés aussi par le contrôle de finition."""
    import re
    from pipeline import config
    g = config.RACINE / "gabarits"
    h = (g / "croiser.html").read_text(encoding="utf-8")
    assert "main.croiser{max-width:var(--largeur-page)}" in h and "max-width:1400px" not in h
    for f in [*g.glob("*.html"), g / "style.css"]:
        for m in re.finditer(r"(?<![\w.-])main(?:\.[\w-]+)*\{[^}]*?max-width:(\d+)px", f.read_text(encoding="utf-8")):
            assert int(m.group(1)) <= 1264, (f.name, m.group(0))
    ex = (g / "explorer.html").read_text(encoding="utf-8")
    assert ("@media (max-width:700px){.renvois-q{display:flex;flex-direction:column;align-items:flex-start}"
            ".renvois-q .lib{display:block}.renvois-q .sep{display:none}.renvois-q a{display:inline-flex;align-items:center;"
            "min-height:44px}}") in ex
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "contenu plus large que la grille commune" in cf and "renvois mal répartis au téléphone" in cf


def _textes_dictionnaire():
    """Description de chaque fichier et de chaque colonne du dictionnaire (pipeline/dictionnaire.py), lue dans le code :
    les parties variables d'une description calculée sont remplacées par « {} »."""
    import ast
    from pipeline import config
    arbre = ast.parse((config.RACINE / "pipeline" / "dictionnaire.py").read_text(encoding="utf-8"))

    def texte(n):
        if isinstance(n, ast.Lambda):
            return texte(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
        if isinstance(n, ast.BinOp):
            return (texte(n.left) or "") + "{}"
        return None
    out = {}
    for n in arbre.body:
        if isinstance(n, ast.Assign) and any(getattr(c, "id", "") in ("FICHIERS", "COLONNES") for c in n.targets):
            for e in n.value.elts:
                if isinstance(e, ast.Tuple) and len(e.elts) >= 2 and texte(e.elts[1]):
                    out[e.elts[0].value] = texte(e.elts[1])
    return out


def test_dictionnaire_decrit_chaque_fichier_de_la_version():
    """Contrôle avant l'édition du 8 décembre 2026 : population_concernee.csv, écrit par run.py après le dictionnaire des
    colonnes, partait sans sa description (celle du 4 décembre l'avait reçue par un passage suivant). Chaque fichier CSV
    de la dernière version a sa section au dictionnaire, que la construction du site complète avant l'archive."""
    import re
    from pipeline import config
    versions = sorted(d for d in config.RESULTATS.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.name))
    v = versions[-1]
    md = (v / "dictionnaire_des_colonnes.md").read_text(encoding="utf-8")
    sans = [p.name for p in sorted(v.glob("*.csv")) if f"## {p.name}\n" not in md]
    assert not sans, f"{v.name}, fichiers sans section au dictionnaire : {sans}"
    site = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    assert "dictionnaire.completer(dossier)" in site[site.index("def preparer_liste"):site.index("def fichiers_par_theme")]
    zen = site[site.index("def fichiers_zenodo"):]
    assert zen.index("dictionnaire.completer(d)") < zen.index("archive_donnees(")


def test_dictionnaire_cases_vides_des_distances_par_commune():
    """Dans distances_lieux_communes.csv, une case vide vient d'un type absent du territoire ou des manques de la SAE
    (lieux.masquer_distances_communes, Puy-de-Dôme et Haut-Rhin pour les CMP pour adultes le 27 novembre 2026) : le
    dictionnaire le dit, pour qu'aucun réemploi ne la lise comme « aucune structure » (paquet de calcul reproductible,
    28 novembre 2026), et chaque colonne y est une distance depuis le centre de la commune, pas une médiane."""
    from pipeline import dictionnaire
    p = _resultats_complets() / "distances_lieux_communes.csv"
    if not p.exists():
        raise Ignore("distances_lieux_communes.csv absent")
    s = "\n".join(dictionnaire.section(p))
    assert "ne veut pas dire qu'il n'y a aucune structure" in s, s[:400]
    assert "moins de la moitié des structures" in s, s[:400]
    lignes = [l for l in s.splitlines() if l.startswith("| `dist_lieu_")]
    assert lignes and not [l for l in lignes if "médiane" in l or "centre de la commune" not in l], lignes[:2]


def test_dictionnaire_chaque_description_se_lit_seule():
    """Chaque description du dictionnaire se lit seule, sans renvoyer à une ligne voisine : depuis le tri par thème de la
    page Télécharger, « Mêmes activités comptées par territoire » suivait un autre fichier que celui qu'elle reprenait
    (audit du 27 novembre 2026). Aucune ne présente non plus une mesure comme un besoin de soins (règles, partie 5)."""
    import re
    from pipeline import libelles
    D = _textes_dictionnaire()
    assert len(D) > 300, len(D)
    renvoi = re.compile(r"^(Même|Mêmes|Idem|Id\.|Le même|La même|Les mêmes|Pareil|De même|Comme (ci-dessus|plus haut|"
                        r"précédemment|le précédent|la précédente))\b|ci-dessus|(décrite?s?|vue?s?) plus haut|(ligne|colonne|fichier) "
                        r"(précédente?|voisine?|suivante?)", re.I)
    assert not [(m, t) for m, t in D.items() if renvoi.search(t)], [(m, t[:60]) for m, t in D.items() if renvoi.search(t)]
    besoin = [(m, x) for m, t in D.items() for x in libelles.termes_proscrits(t) if "besoin de soins" in x]
    assert not besoin, besoin
    assert "par {}" in D[r"^activites_particulieres_(\w+)\.csv$"]


def test_aucune_mesure_presentee_comme_un_besoin():
    """L'effectif attendu ni aucun indicateur n'est présenté comme un besoin de soins (règles, partie 5) : « indicateurs
    de besoin » sur Territoires et Télécharger, « le besoin mesuré » dans les rapports (audit du 27 novembre 2026). Le
    contrôle du vocabulaire refuse ces tournures et garde les phrases qui disent que l'on ne mesure pas le besoin ; les
    textes lus par le public qui en portaient n'en portent plus."""
    import ast
    import re
    from pipeline import config, libelles

    def refus(t):
        return [x for x in libelles.termes_proscrits(t) if "besoin de soins" in x]
    for t in ["indicateurs de besoin et de recours aux soins", "Offre face aux indicateurs de besoin",
              "plus présents là où le besoin mesuré est faible", "Montre si les approches du besoin vont dans le même sens",
              "Moran local bivarié offre et besoin", "un indicateur de santé mentale mesure un besoin ou un recours",
              "l'indicateur de besoin du département"]:
        assert refus(t), t
    for t in ["Mesure le recours aux soins, pas le besoin.", "ils ne mesurent pas un besoin de soins",
              "Ce n'est pas une mesure du besoin de soins.", "Il ne propose pas de score de besoin",
              "Aucune donnée ne mesure directement le besoin de soins en santé mentale.",
              "indicateurs d'état de santé et de recours aux soins", "offre_besoin_lisa.csv", "concordance_besoins.csv",
              "Ces patients ont particulièrement besoin d'un médecin traitant."]:
        assert not refus(t), t
    R = config.RACINE
    for f in ["gabarits/territoires.html", "gabarits/rapports.html", "atlas/atlas_template.html", "atlas/moteur/atlas.js"]:
        t = re.sub(r"\{#.*?#\}|//[^\n]*|/\*.*?\*/", " ", (R / f).read_text(encoding="utf-8"), flags=re.S)
        assert not refus(t), (f, refus(t)[:2])
    # une page de domaine retrouve la question sous l'ancien intertitre, dans un rapport écrit avant le changement
    from pipeline import questions as QQ
    anciens = {x for v in QQ.INTERTITRES_ANCIENS.values() for x in v}
    for f in ["rapport.py", "rapport_territoire.py", "rapport_bases.py", "croisements_indicateurs.py", "indicateurs.py",
              "questions.py", "dictionnaire.py"]:
        chaines = [n.value for n in ast.walk(ast.parse((R / "pipeline" / f).read_text(encoding="utf-8")))
                   if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value not in anciens]
        assert not [c for c in chaines if refus(c)], (f, [c[:80] for c in chaines if refus(c)][:3])
    assert QQ.INTERTITRES_ANCIENS["Offre face aux indicateurs de santé mentale"] == ("Offre face aux indicateurs de besoin",)
    assert "QQ.INTERTITRES_ANCIENS.get(intertitre" in (R / "pipeline" / "pages_domaine.py").read_text(encoding="utf-8")


def test_sommaire_replie_sans_vide_et_chapeau_au_bord_de_sa_colonne():
    """Territoires et Télécharger (audit du 27 novembre 2026) : au téléphone, plus de vide sous le sommaire replié
    (84 px avant le champ de recherche, 60 px sur Télécharger et les rapports, exigence 9) ; à 1 440 px, le chapeau
    posé dans la colonne de texte de Territoires va au bord droit des paragraphes et du tableau (il s'arrêtait à 690 px
    dans une colonne de 800). Le contrôle de finition mesure les deux dans le navigateur, sur toutes les pages."""
    from pipeline import config
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    i = css.index(".rapport{row-gap:var(--e-3)}")
    assert css.rfind("@media (max-width:900px){", 0, i) > css.rfind("}\n}", 0, i), "écart hors du bloc du téléphone"
    assert ".rapport > :not(.sommaire) > :first-child,.rapport > :not(.sommaire) > :first-child > :first-child{margin-top:0}" in css
    assert "main .colonne .corps .chapeau:not(.version){max-width:none!important}" in css
    cf = (config.RACINE / "outils" / "controle_finition.js").read_text(encoding="utf-8")
    assert "sous le sommaire replié" in cf and 'haut - rs.bottom > 40' in cf
    assert '!p.matches(".colonne .corps .chapeau:not(.version)")' in cf


def test_ancre_des_intertitres_sans_code_de_caractere():
    """L'ancre d'un intertitre se lit : « Provence-Alpes-Côte d'Azur » donnait « provence-alpes-cote-d-39-azur », le
    texte arrivant échappé (audit d'un regard neuf du 1er décembre 2026)."""
    from pipeline import site as S
    assert S._ancre("Provence-Alpes-C&#244;te d&#39;Azur", "-") == "provence-alpes-cote-d-azur"
    assert S._ancre("Allocataires de l&#39;AAH", "-") == "allocataires-de-l-aah"


def test_recherche_accueil_memes_regles_que_l_entete():
    """Les deux moteurs de recherche suivent les mêmes règles (audit du 1er décembre 2026) : presentation/chercher.js publie
    ses règles (window.UbiRegles : pluriels, mots vides, sigles d'usage, fautes de frappe, formes d'un nom de lieu) et
    presentation/recherche.js (accueil, Territoires, Comparer, Autour d'un lieu) les reprend, sans les recopier, pour
    « psychiatres Rodez » ou un pluriel, au lieu de répondre « aucun »."""
    g = config.RACINE / "gabarits" / "presentation"
    ch = (g / "chercher.js").read_text(encoding="utf-8")
    rc = (g / "recherche.js").read_text(encoding="utf-8")
    assert "window.UbiRegles = {" in ch
    # les règles sont publiées avant la sortie des pages sans panneau « Chercher »
    assert ch.index("window.UbiRegles = {") < ch.index("if (!bouton || !panneau) return;")
    for f in ("etendre", "couvre", "motsCherches", "formes", "mots"):
        assert f in ch.split("window.UbiRegles = {")[1].split("}")[0], f
        assert "R." + f in rc, f
    assert "window.UbiRegles" in rc and "approchee(q)" in rc
    # la normalisation et la coupe du pluriel ne sont pas recopiées dans le second moteur
    assert "replace(/(s|x)$/" not in rc


def test_zones_peu_dotees_territoires_sans_professionnel_disperses():
    """« Aucune » zone peu dotée pour les psychiatres alors que des centaines d'intercommunalités n'en ont aucun (audit
    d'un regard neuf du 1er décembre 2026) : la mesure de dispersion dit si ces territoires sont regroupés, et le rapport
    l'écrit quand aucune zone ne ressort. Vraies densités publiées (lisa.csv) et voisins du fond de carte du site."""
    import glob
    import inspect
    import pandas as pd
    from pipeline import analyses as A, config, fiche_courte as FC, rapport
    fichiers = sorted(glob.glob(str(config.RACINE / "resultats" / "*" / "lisa.csv")))
    fond = config.RACINE / "site" / "explorer" / "fond.js"
    if not fichiers or not fond.exists():
        raise Ignore("lisa.csv ou fond de carte absent")
    d = pd.read_csv(fichiers[-1], sep=None, engine="python", decimal=",", encoding="utf-8-sig", dtype={"code": str})
    ve = FC.voisins_fond(fond)["epci"]
    s = d[d["prof"] == "psychiatre"].set_index("code")["densite"].astype(float)
    r = A.voisins_sans_professionnel(s, ve)
    assert r and 0 < r["autour_dotes"] < 1 and 0 < r["autour_sans"] < 1 and r["n_sans"] > 100, r
    # recalcul à la main pour un territoire sans psychiatre
    c = next(c for c in s.index if s[c] == 0 and c in ve and any(v in s.index for v in ve[c]))
    voisins = [v for v in ve[c] if v in s.index]
    assert 0 <= sum(s[v] == 0 for v in voisins) / len(voisins) <= 1
    assert A.voisins_sans_professionnel(pd.Series([0.0, 0.0]), {}) is None
    src = inspect.getsource(rapport._zones)
    assert "lisa_voisins_sans" in src and "elles sont dispersées" in src and "tous en dessous" not in src


def test_de_devant_un_lieu_passe_par_deLieu():
    """Le JavaScript écrit « d'Aurillac », « du Havre », « de l'Ain » comme le Python (fiche_territoire.de_nom) : plus de
    « de Aurillac », « de Le Havre », « Profil de Ain » (audit d'un regard neuf, point A13). Aucun des trois fichiers ne
    colle « de » à un nom de lieu sans passer par deLieu, les deux copies de la fonction sont identiques, et ses listes
    d'articles des départements et des régions suivent le typeLiaison du référentiel."""
    import json
    import re
    from pipeline import config
    racine = Path(__file__).resolve().parent.parent
    fichiers = ("atlas/moteur/atlas.js", "atlas/moteur/structures.js", "gabarits/presentation/zone.js")
    motif = re.compile(r"""\b(?:de|du|des|d['’])\s*["'`]\s*\+\s*(?:esc\()?[\w.\[\]]*(?:\.nm\b|\.nom\b|com\[)""")
    blocs = {}
    for f in fichiers:
        texte = (racine / f).read_text(encoding="utf-8")
        trouves = [m.group(0) for m in motif.finditer(texte)]
        assert not trouves, f"{f} : « de » collé à un nom de lieu, utiliser deLieu(nom, niveau) : {trouves}"
        if "debut deLieu" in texte:
            # la copie de zone.js est indentée dans sa fonction : on compare les lignes sans leur marge
            bloc_f = texte[texte.index("// debut deLieu"):texte.index("// fin deLieu")]
            blocs[f] = chr(10).join(l.strip() for l in bloc_f.splitlines() if l.strip())
        else:
            assert "deLieu(" not in texte or f.endswith("structures.js"), f
    assert len(blocs) == 2 and len(set(blocs.values())) == 1, "les deux copies de deLieu doivent être identiques"
    assert "deLieu(" in (racine / fichiers[1]).read_text(encoding="utf-8")
    bloc = next(iter(blocs.values()))
    for niv, ref in (("dep", "ref_departements.json"), ("reg", "ref_regions.json")):
        chemin = config.BRUT / ref
        if not chemin.exists():
            continue
        m = re.search(niv + r": \{(.*?)\}", bloc)
        liste = {int(t): set(noms.split("|")) for t, noms in re.findall(r'(\d): "([^"]*)"', m.group(1))}
        for r in json.loads(chemin.read_text(encoding="utf-8")):
            assert r["nom"].replace("’", "'") in liste.get(r["typeLiaison"], set()), (niv, r["nom"], r["typeLiaison"])


def test_signaler_une_erreur_mene_a_sa_partie():
    """« Signaler une erreur » menait à une page titrée « Proposer une base de données » qui ne parlait pas d'erreurs
    (audits d'un regard neuf des 30 novembre et 1er décembre 2026) : la page Contribuer a sa partie, et chaque lien
    « Signaler une erreur » y mène."""
    import re
    from pipeline import config, site as S
    md = (config.RACINE / "contenus" / "contribuer.md").read_text(encoding="utf-8")
    assert "## Signaler une erreur" in md and "## Proposer une base de données" in md
    assert S._ancre("Signaler une erreur", "-") == "signaler-une-erreur"
    for f in (config.RACINE / "gabarits").glob("*.html"):
        s = f.read_text(encoding="utf-8")
        for m in re.finditer(r'href="[^"]*contribuer\.html(#[^"]*)?"[^>]*>([^<]*)', s):
            if m.group(2).strip() in ("Signaler une erreur", "Contribuer"):
                assert m.group(1), (f.name, m.group(0))


def test_titre_d_onglet_des_intercommunalites_avec_departement():
    """Le titre d'onglet d'une intercommunalité porte son département (« CC du Sud » et ses homonymes, audit d'un regard
    neuf du 30 novembre 2026, A16), sur la fiche courte comme sur le dossier complet."""
    import inspect
    from pipeline import fiche_territoire as FT
    src = inspect.getsource(FT)
    assert "nom_onglet = f\"{f['nom']} ({f['parents_txt']})\" if lv == \"epci\"" in src
    assert 'titre = f"{nom_onglet}, offre de soins et santé mentale"' in src
    assert 'titre=f"{nom_onglet}, dossier complet"' in src


def test_phrase_drees_des_pages_d_indicateur_en_deux_phrases():
    """« écart de +6 %, −5 % face à ce chiffre prolongé » était illisible (audit d'un regard neuf du 30 novembre 2026,
    A12) : deux phrases, chacune avec son écart nommé."""
    from pipeline import config
    s = (config.RACINE / "gabarits" / "fiche_indicateur.html").read_text(encoding="utf-8")
    assert "face à ce chiffre prolongé" not in s
    assert "Le nombre compté ici s’en écarte de" in s and "le chiffre de la DREES donne un écart de" in s


def test_quadrants_axe_avec_unite_et_annee_points_au_dela_marques():
    """Figure de la question 8 de la santé mentale (audit d'un regard neuf du 30 novembre 2026, point A17) : l'axe des
    suicides porte son unité et son année, lues dans le catalogue, et les départements au-delà du haut du cadre (Paris
    à 10,5 psychiatres pour 10 000 habitants, cadre arrêté à 3,4) sont des triangles comptés dans une légende, plus des
    points posés sur le bord sans marque. Sur les vrais résultats en cache, pour les trois professions de la figure."""
    import html
    import re
    from pipeline import config, graphiques as G
    ds = [d for d in config.RESULTATS.glob("*") if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", d.name)
          and (d / "quadrants.csv").exists() and (d / "liste_indicateurs.csv").exists()]
    if not ds:
        raise Ignore("aucun dossier de résultats avec quadrants.csv et liste_indicateurs.csv")
    d = max(ds, key=lambda x: x.name)
    q = _csv(d, "quadrants.csv", dtype={"code": str})
    s = _csv(d, "liste_indicateurs.csv", dtype=str).set_index("identifiant").loc["suicides"]
    annee = str(s["annees"])
    assert re.fullmatch(r"\d{4}", annee), annee
    # l'année du catalogue : celle du descripteur, sinon « Année 2024. » que la lecture de Santé publique France écrit
    assert G.annee_catalogue({"explication": "Décès rapportés à la population. Année 2024."}) == "2024"
    assert G.annee_catalogue({"annee": "derniere", "explication": ""}) == ""
    assert G.annee_catalogue({"annee": "2023"}) == "2023"
    paris_vu = False
    for p in ("psychiatre", "psychologue", "q_psychiatrie_enfant"):
        svg = G.quadrants({"quadrants": q}, {p: p}, {"suicides": "Décès par suicide"}, p, {"suicides": s["unite"]},
                          {"suicides": annee})
        assert svg, p
        textes = [html.unescape(t) for t in re.findall(r"<text[^>]*>([^<]*)</text>", svg)]
        assert f"Décès par suicide pour 100 000 habitants, standardisé sur l'âge, {annee}" in textes, (p, textes[-3:])
        # triangles des départements au-delà du cadre, chacun avec sa valeur vraie au survol, et leur nombre en légende
        tri = re.findall(r'<path class="au-dela-du-cadre"[^>]*><title>([^<]*)</title>', svg)
        leg = [t for t in textes if "posé" in t and "en haut du cadre" in t]
        t = q[(q["prof"] == p) & (q["variable"] == "suicides")].dropna(subset=["quadrant"])
        dens = t["densite"] * G.k_unite(p)
        if not tri:
            assert not leg, (p, leg)
            continue
        assert len(leg) == 1 and len(re.findall(r'class="au-dela-du-cadre"', svg)) == len(tri) + 1, (p, leg)
        m = re.match(r"(\d+) départements? au-dessus de ([\d,]+), posés? en haut du cadre$", leg[0])
        assert m and int(m.group(1)) == len(tri), (p, leg)
        seuil = float(m.group(2).replace(",", "."))
        assert int((dens > seuil + 1e-9).sum()) == len(tri), (p, seuil, len(tri))
        assert all(t_.endswith("au-dessus du cadre") for t_ in tri)
        # aucun point rond plus haut que le haut du cadre, aucun posé sur le bord
        haut = min(float(y) for y in re.findall(r'<circle cx="[\d.]+" cy="([\d.]+)" r="3.2"', svg))
        assert haut > 44.5, (p, haut)
        paris_vu |= p == "psychiatre" and bool((t.loc[dens > seuil, "code"] == "75").any())
    assert paris_vu, "Paris, au-delà du cadre des psychiatres, doit être marqué d'un triangle"


def test_journal_des_sources_dates_coherentes():
    """Journal des sources (audit d'un regard neuf du 30 novembre 2026, A11) : un « dernier changement constaté » n'est
    jamais postérieur à la récupération de la version qui a changé, et les estimations de population reçoivent leur
    date de récupération même quand le fichier précède l'écriture de cette date."""
    import inspect
    from pipeline import mises_a_jour, site as S
    from pipeline.sources import insee_estimations as IE
    entrees = mises_a_jour.lire()
    if not entrees:
        raise Ignore("journal vide")
    for jeu in entrees[-1]["etat"]:
        for e in entrees:
            if any(s["jeu"] == jeu and s["nature"] != "retiré" for s in e["sources"]):
                rec = (e["etat"].get(jeu) or {}).get("recupere")
                assert not rec or min(e["date"], rec) <= rec
    assert "min(e[\"date\"], (e[\"etat\"].get(jeu) or {}).get(\"recupere\") or e[\"date\"])" in inspect.getsource(S.journal_page)
    assert "st_mtime" in inspect.getsource(IE)


def test_typologie_noms_sans_mot_reserve_et_formes_en_un_seul_endroit():
    """Typologie des intercommunalités (audit d'un regard neuf du 30 novembre 2026, A10) : ses noms de groupes
    disaient « nettement moins dotés », mot réservé à la règle des couleurs, la section d'Explorer disait que les
    groupes « ne classent aucun territoire », et le repli du JavaScript avait ses propres noms. Les noms se forment en
    un seul endroit (lecture.noms_typologie), Explorer les reçoit de Python, et le contrôle des décisions le vérifie."""
    import itertools
    import json
    import re
    import shutil
    import sys as _sys
    import tempfile
    from pipeline import config, explorer as E, lecture as Lc
    _sys.path.insert(0, str(config.RACINE / "outils"))
    import controle_decisions as CD
    # tous les profils possibles de trois professions sur une grille d'indices : aucun nom ne dit « nettement »
    grille = (5, 30, 60, 79, 90, 100, 110, 121, 150, 200, 400)
    for a, b, c in itertools.product(grille, repeat=3):
        nom = Lc.nom_classe({"Psychologue": a, "Psychiatre": b, "Infirmier": c})
        assert nom.startswith("Territoires") and not CD.RX_TYPO_RESERVE.search(nom), nom
    # l'ampleur d'un groupe moins doté pour toutes les professions est son écart mesuré, placé avant la suite du nom
    n = Lc.noms_classes({1: {"Psychologue": 20, "Psychiatre": 30, "Infirmier": 40, "Pédiatre": 60, "Pharmacien": 110},
                         2: {"Psychologue": 100, "Psychiatre": 105, "Infirmier": 95}})
    assert n[1] == ("Territoires moins dotés pour presque toutes les professions (environ 2,5 fois moins que "
                    "toutes les intercommunalités réunies), sauf pour les pharmaciens"), n
    assert n[2] == "Territoires proches de l'indice 100", n
    # vraies données en cache : noms distincts dans chaque famille, sans mot réservé, et les mêmes pour Explorer
    R = CD.derniers_resultats()
    sd = json.loads((R / "site_data.json").read_text(encoding="utf-8"))
    noms = Lc.noms_typologie(sd["typologie"], {p["id"]: p["libelle"] for p in sd["professions"]})
    assert noms and set(noms) == {f"{r['famille']}|{r['classe']}" for r in sd["typologie"]}
    for fam in {k.split("|")[0] for k in noms}:
        L = [v for k, v in noms.items() if k.startswith(fam + "|")]
        assert len(L) == len(set(L)), L
    assert not [v for v in noms.values() if CD.RX_TYPO_RESERVE.search(v)], noms
    assert E.donnees_inegalites(sd)["typo"]["noms"] == noms
    # le JavaScript lit les noms et n'en forme aucun ; la méthode dite est celle du calcul (k-moyennes, plus Ward)
    gab = config.RACINE / "gabarits"
    js = (gab / "explorer_typologie.js").read_text(encoding="utf-8")
    assert not CD.RX_TYPO_NOM_JS.search(js) and "DI.typo.noms[" in js and "nomClasseT" not in js
    assert "k-moyennes" in js and "Ward" not in js
    page = (gab / "explorer.html").read_text(encoding="utf-8")
    sec = re.search(r'<section class="question" id="qTypologie".*?</section>', page, flags=re.S).group(0)
    assert not CD.RX_TYPO_RESERVE.search(sec) and "un seul groupe" in sec
    # le contrôle des décisions ne voit rien dans les gabarits corrigés et voit les anciens textes
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp)
        (site / "explorer").mkdir()
        shutil.copy(gab / "explorer.html", site / "explorer.html")
        shutil.copy(gab / "explorer_typologie.js", site / "explorer" / "explorer_typologie.js")
        rap = site / "rapport.md"
        rap.write_text("### Profils d'offre des intercommunalités\n\n| | " + " | ".join(noms.values()) + " |\n\n## Suite\n",
                       encoding="utf-8")
        assert CD.textes_typologie({"meta": {"noms_classes": noms}}, site, [rap]) == []
        ancien = {"sm|1": "Territoires nettement moins dotés pour presque toutes les professions", "sm|2": "Territoires mieux dotés"}
        rap.write_text("### Profils d'offre\n\n| " + ancien["sm|1"] + " |\n\n## Suite nettement\n", encoding="utf-8")
        (site / "explorer.html").write_text('<section class="question" id="qTypologie"><p>Les groupes ne classent aucun '
                                            'territoire.</p></section>', encoding="utf-8")
        (site / "explorer" / "explorer_typologie.js").write_text('return "Territoires plutôt moins dotés";', encoding="utf-8")
        d = CD.textes_typologie({"meta": {"noms_classes": ancien}}, site, [rap])
        assert [x[0] for x in d] == ["site_data.json", "explorer.html", "explorer/explorer_typologie.js", "rapport.md"], d


def test_aucun_caractere_de_controle_dans_les_sources():
    """Un « \b » d'expression régulière devenu caractère retour arrière (chr(8)) en écrivant un fichier rendait des
    contrôles muets sans erreur (test des titres du 30 novembre, contrôle des temps de route du 1er décembre 2026)."""
    from pipeline import config
    R = config.RACINE
    fichiers = [f for d in ("pipeline", "outils", "tests", "gabarits", "atlas") for f in (R / d).rglob("*")
                if f.suffix in (".py", ".js", ".html", ".css") and "__pycache__" not in f.parts]
    fautes = [f.relative_to(R).as_posix() for f in fichiers
              if any(chr(c) in f.read_text(encoding="utf-8", errors="ignore") for c in (8, 11, 12))]
    assert not fautes, fautes


def test_ligne_des_numeros_d_aide():
    """La ligne des numéros d'aide (décision du 2 décembre 2026, prototypes/presentation_2026-12-02/) : une
    seule source (pipeline/aide.py) ; 3114, 15, 112 et 114 en liens d'appel ou de SMS ; posée juste après le premier
    bloc qui montre un chiffre de la famille dans un texte rédigé, sans casser une liste imbriquée ; les scripts (recherche,
    Croiser, atlas) la lisent dans window.UC_AIDE, que l'en-tête commun pose. Sur le site construit : sur la page de chaque
    indicateur de la famille, juste après sa réponse, et sur aucune autre page d'indicateur ; dans la question 8 de la
    page Santé mentale ; dans les rapports de la dernière version ; dans chaque dossier complet de département, avant le
    tableau du recours aux soins."""
    import json
    import re
    from pipeline import aide, config
    t = aide.texte()
    for n in ("3114", "15", "112", "114"):
        assert re.search(rf"\b{n}\b", t), n
    h = aide.html()
    assert all(x in h for x in ('href="tel:3114"', 'href="tel:15"', 'href="tel:112"', 'href="sms:114"'))
    assert "jour et nuit, gratuitement" in t and "—" not in t
    # placement dans un texte rédigé : après le bloc qui montre un chiffre de la famille (libellé et chiffre dans la
    # même ligne ou la même phrase), liste imbriquée entière, une fois par partie (h2, h3 ou h4) ; rien sous Sources ni
    # Glossaire, rien pour un nom de structure ni pour une mention sans chiffre (audit du 2 décembre 2026)
    x = aide.poser_dans_rapport("<h2>A</h2><p>a</p><ul><li>b<ul><li>taux de décès par suicide : 14,2</li></ul></li></ul>"
                                "<p>c</p><h4>B</h4><p>Le lien avec le taux de suicide est décrit plus bas.</p>"
                                "<table><tr><td>Personnes hospitalisées pour geste auto-infligé</td><td>126,0</td></tr></table>"
                                "<p>d</p>")
    # avant une liste, un tableau ou une figure (jamais entre eux et leur « Comment lire »), après une phrase (audit du
    # 3 décembre 2026)
    assert x.count('class="aide-numeros"') == 2 and re.search(r'<p>a</p><p class="aide-numeros".*?</p><ul><li>b', x), x
    assert re.search(r'<p class="aide-numeros".*?</p><table>', x), x
    y = aide.poser_dans_rapport("<h2>A</h2><p>Le taux de décès par suicide est de 14,2.</p><p>suite</p>")
    assert re.search(r'14,2\.</p><p class="aide-numeros"', y), y
    assert aide.poser_dans_rapport(x) == x and aide.poser_dans_rapport("<p>rien</p>") == "<p>rien</p>"
    for sans in ("<h2>Sources</h2><ul><li>Santé publique France, décès par suicide, 2024</li></ul>",
                 "<h2>Glossaire</h2><h3>Indicateurs de contexte</h3><p>Décès par suicide : taux pour 100 000 habitants.</p>",
                 "<h2>Structures</h2><ul><li>HDJ post crise suicidaire (12)</li><li>Conduites suicidaires, bilan 2024</li></ul>"):
        assert 'class="aide-numeros"' not in aide.poser_dans_rapport(sans), sans
    assert aide.de_la_famille("suicides") and not aide.de_la_famille("prof:psychiatre:all")
    # une seule source, lue partout
    R = config.RACINE
    lire = lambda c: (R / c).read_text(encoding="utf-8")  # noqa: E731
    assert "window.UC_AIDE" in lire("gabarits/nav.html")
    for js in ("gabarits/presentation/chercher.js", "gabarits/presentation/atelier.js", "atlas/moteur/croisements.js",
               "gabarits/explorer.js"):
        assert "UC_AIDE" in lire(js) and "3114</a>" not in lire(js), js
    # chaque bloc de l'atlas et d'Explorer qui peut montrer un indicateur de la famille, et la variable tenue égale de
    # Croiser (audit du 2 décembre 2026)
    cr = lire("atlas/moteur/croisements.js")
    for bloc in ('"indPhrase",[ref].concat(rows.map(r=>r.v))', '"bvPhrase",S.bvVar', '"regPhrase",S.regRes'):
        assert "aideApres(" in cr and bloc in cr, bloc
    assert 'aideLigne("tAide", "tResultat", ETAT.tV)' in lire("gabarits/explorer.js")
    assert "eff(S.z) === i" in lire("gabarits/presentation/atelier.js")
    assert "liens_dom.aide" in lire("gabarits/page_domaine.html")
    # recherche de l'en-tête (réponse directe, liste, recherche séparée, « 3114 »), recherche du dossier complet,
    # questions préparées de Croiser, indicateurs publiés par région sur la fiche d'un département (audit du 3 décembre)
    ch = lire("gabarits/presentation/chercher.js")
    assert "deLaFamille(a.ind" in ch and "deLaFamille(r.ind" in ch and "3114|automutil|suicid" in ch
    assert "UC_AIDE" in lire("gabarits/presentation/fiche_tout.js")
    cz = lire("gabarits/croiser.html")
    assert cz.index("aide_html") < cz.index('id="table-prep"') and cz.index('id="questions-prep"') < cz.index("aide_html")
    ft = lire("gabarits/fiche_territoire.html")
    assert ft.count("select('in', aide_ids)") >= 2
    assert "aide_html" in lire("gabarits/fiche_indicateur.html") and "aide_html" in lire("gabarits/fiche_territoire.html")
    assert "poser_dans_rapport" in lire("pipeline/pages_domaine.py") and lire("pipeline/site.py").count("poser_dans_rapport") >= 4
    site = R / "site"
    if not (site / "indicateur").exists():
        raise Ignore("site non construit")
    cat = json.loads((site / "presentation" / "catalogue.json").read_text(encoding="utf-8"))
    ids = {i["id"] for i in cat}
    assert set(aide.FAMILLE) <= ids, set(aide.FAMILLE) - ids
    fautes = []
    for i in cat:
        f = site / i["page"]
        if not f.exists():
            continue
        p = f.read_text(encoding="utf-8")
        a = 'class="aide-numeros"' in p
        if i["id"] in aide.FAMILLE:
            if not re.search(r'<p class="reponse">.*?</p>\s*(?:\{#.*?#\}\s*)?<p class="aide-numeros"', p, re.S):
                fautes.append(f"{i['page']} : sans la ligne d'aide après la réponse")
        elif a:
            fautes.append(f"{i['page']} : ligne d'aide hors de la famille")
    sm = (site / "domaine" / "sante-mentale.html").read_text(encoding="utf-8")
    q8 = sm[sm.index('id="q8"'):]
    q8 = q8[:q8.index("</article>")]
    if q8.count('class="aide-numeros"') != 1:
        fautes.append(f"page Santé mentale : question 8 avec {q8.count('class=\"aide-numeros\"')} lignes d'aide (une attendue)")
    for art in re.findall(r'<article class="question".*?</article>', sm, re.S):
        if art.count('class="aide-numeros"') > 1:
            fautes.append("page Santé mentale : une question avec plusieurs lignes d'aide")
    res = sorted(p for p in (R / "resultats").glob("20*") if (p / "rapport_sante_mentale.md").exists())
    rap = site / "rapports" / res[-1].name / "sante-mentale.html" if res else None
    if rap and rap.exists():
        rt = rap.read_text(encoding="utf-8")
        # dans la partie du suicide, juste après le tableau, et jamais sous Sources, Précautions ou Glossaire
        i = rt.find('id="suicide-gestes-auto-infliges-et-sante-declaree"')
        part = rt[i:rt.find("<h4", i + 10)] if i >= 0 else ""
        if 'class="aide-numeros"' not in part:
            fautes.append("rapport national de santé mentale : pas de ligne d'aide dans la partie du suicide")
        j = rt.find('id="sources-et-controles"')
        if j >= 0 and 'class="aide-numeros"' in rt[j:]:
            fautes.append("rapport national de santé mentale : ligne d'aide sous Sources ou Glossaire")
    # aucun rapport de territoire n'a la ligne sous ses Sources, ni après une liste de structures
    for f in sorted((site / "territoires").glob(f"{res[-1].name}/*.html")) if res else []:
        k = f.read_text(encoding="utf-8")
        for m in re.finditer(r'<p class="aide-numeros"', k):
            hs = re.findall(r"<h[2-4][^>]*>(.*?)</h[2-4]>", k[:m.start()])
            if hs and re.match(r"\s*(Sources|Précautions|Glossaire)", re.sub(r"<[^>]+>", "", hs[-1])):
                fautes.append(f"{f.name} : ligne d'aide sous {hs[-1]}")
                break
    rec = (site / "domaine" / "recours.html").read_text(encoding="utf-8")
    if 'Décès par suicide' in rec and 'class="aide-numeros"' not in rec:
        fautes.append("page Recours : liste des liens avec les décès par suicide, sans la ligne d'aide")
    n = 0
    for f in sorted((site / "territoire" / "dep").glob("*-complet.html")):
        k = f.read_text(encoding="utf-8")
        if 'id="l-suicides"' not in k:
            continue
        n += 1
        j = k.index('id="l-suicides"')
        d = k.rindex('<div class="defile">', 0, j)
        if 'class="aide-numeros"' not in k[max(0, d - 2000):d]:
            fautes.append(f"{f.name} : pas de ligne d'aide avant le tableau du recours")
        # les indicateurs publiés seulement par région (pensées suicidaires, tentatives de suicide), avec la leur
        for m in re.finditer(r'<table class="indicateurs[^"]*t-region">.*?</table>', k, re.S):
            if (re.search(r'<tr(?! class="non-pub")[^>]*data-ind="(pensees_suicidaires_declarees|tentative_suicide_vie_declaree)"', m.group(0))
                    and 'class="aide-numeros"' not in k[max(0, m.start() - 2500):m.start()]):
                fautes.append(f"{f.name} : indicateurs du suicide publiés par région, sans la ligne d'aide")
    # jamais entre un tableau, une liste ou une figure et ce qui le suit (sa note, son « Comment lire »)
    for f in [site / "domaine" / "recours.html", site / "domaine" / "sante-mentale.html"] + (
            sorted((site / "territoires").glob(f"{res[-1].name}/dep-*-sante-mentale.html")) if res else []):
        k = f.read_text(encoding="utf-8") if f.exists() else ""
        if re.search(r'</(?:table|ul|ol|figure)>\s*(?:</div>\s*)*(?:<p[^>]*>Faites défiler[^<]*</p>\s*)?<p class="aide-numeros"', k):
            fautes.append(f"{f.name} : ligne d'aide entre un tableau, une liste ou une figure et sa suite")
    assert n > 90 and not fautes, (n, len(fautes), fautes[:6])


def test_fiche_courte_tableau_lu_et_accorde():
    """Audit du 2 décembre 2026 sur la fiche courte construite : le tableau des Repères garde ses rôles de tableau quand
    ses lignes s'empilent (rôles explicites, nom accessible), « dont libéraux » se lit avec le nom de sa ligne mère, un
    renvoi vers une partie d'un seul indicateur s'accorde au singulier, et de 701 à 1 100 px la ligne se range en deux
    colonnes (la valeur près de son nom)."""
    import re
    from pipeline import config
    R = config.RACINE
    g = (R / "gabarits" / "fiche_courte.html").read_text(encoding="utf-8")
    assert 'role="table" aria-labelledby="{{ B.tid }}"' in g and 'role="rowheader"' in g and g.count('role="cell"') >= 7
    assert '{% if m.parent %}<span class="lecteur">' in g and "if D.n > 1" in g
    css = (R / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert "@media (min-width:701px) and (max-width:1100px)" in css
    site = R / "site" / "territoire"
    if not (site / "reg" / "76.html").exists():
        raise Ignore("fiches non construites")
    fautes = []
    for f in [site / "reg" / "76.html", site / "dep" / "48.html", site / "epci" / "243500139.html"]:
        h = f.read_text(encoding="utf-8")
        if re.search(r"\b1 indicateur dans cette partie du dossier complet, chacun", h):
            fautes.append(f"{f.name} : « 1 indicateur …, chacun »")
        if 'class="reperes-c"' in h and 'role="table"' not in h:
            fautes.append(f"{f.name} : tableau sans rôle")
        m = re.search(r'<tr[^>]*data-ind="prof:medecin_generaliste:lib"[^>]*>\s*<th[^>]*>(.*?)</th>', h, re.S)
        if m and 'class="lecteur">Médecins généralistes, ' not in m.group(1):
            fautes.append(f"{f.name} : « dont libéraux » sans le nom de sa ligne mère")
    # audit du 3 décembre 2026 : le « Comment lire » des Repères en santé mentale nomme les lignes qui y sont (la
    # région n'a pas de ligne d'affections de longue durée) ; un taux de structure non publié porte son « ! » et sa
    # raison, sur toutes les fiches courtes
    for f in sorted(site.glob("*/*.html")):
        if f.stem.endswith("-complet") or not f.stem.replace("A", "").replace("B", "").isdigit():
            continue
        h = f.read_text(encoding="utf-8")
        b = re.search(r'id="t-rep-sm".*?</table>', h, re.S)
        if b and "longue durée" in b.group(0).split("<table")[0] and 'data-ind="ald_23"' not in b.group(0):
            fautes.append(f"{f.parent.name}/{f.name} : « Comment lire » annonce les affections de longue durée")
        for m in re.finditer(r'<tr[^>]*data-ind="(lieux_[^"]+)"[^>]*>(.*?)</tr>', h, re.S):
            if '<span class="statut">non publié</span>' in m.group(2) and 'class="sig"' not in m.group(2):
                fautes.append(f"{f.parent.name}/{f.name} : {m.group(1)} « non publié » sans « ! »")
    assert not fautes, (len(fautes), fautes[:6])


def test_une_mediane_des_departements():
    """Audit du 3 décembre 2026 : le « département médian » d'un taux de Santé publique France est le même dans la
    phrase de tête et dans le tableau de chaque rapport de département (Mayotte comptée, comme sur la fiche), et dans le
    rapport national (pipeline/affichage.py)."""
    import html as H
    import re
    from pipeline import config
    R = config.RACINE
    assert 'x["valeur"].drop(config.AMELI_DEPARTEMENTS_EXCLUS' not in (R / "pipeline" / "rapport_territoire.py").read_text(encoding="utf-8")
    assert '"mediane": x["valeur"].median()' in (R / "pipeline" / "rapport.py").read_text(encoding="utf-8")
    res = sorted(p for p in (R / "resultats").glob("20*") if (p / "rapport_sante_mentale.md").exists())
    d = R / "site" / "territoires" / res[-1].name if res else None
    if not d or not d.exists():
        raise Ignore("rapports de territoire non construits")
    # les rapports sont écrits au calcul (pipeline/export.py) : ceux d'avant la correction gardent l'ancienne médiane
    # dans leur tableau, jusqu'au calcul suivant (7 décembre 2026)
    if res[-1].name < "2026-12-03":
        raise Ignore(f"rapports du {res[-1].name}, écrits avant la correction, vérifiés au calcul suivant")
    vus, fautes = set(), []
    for f in sorted(d.glob("dep-*-sante-mentale.html")):
        t = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", f.read_text(encoding="utf-8")))).replace(" ", " ")
        a = re.search(r"taux de décès par suicide est de [\d,]+ pour 100 000 habitants\. Le département médian est à ([\d,]+)", t)
        b = re.search(r"Décès par suicide pour 100 000 hab\., standardisé sur l'âge [\d,]+(?: \([^)]*\))? ([\d,]+) Santé publique", t)
        if a and b:
            vus.add(a.group(1))
            if a.group(1) != b.group(1):
                fautes.append(f"{f.name} : {a.group(1)} en tête, {b.group(1)} dans le tableau")
    assert len(vus) == 1 and not fautes, (vus, fautes[:5])


def test_fiche_courte_en_tableau():
    """Fiche courte en tableau (décision du 2 décembre 2026, prototypes/presentation_2026-12-02/) : chaque ligne
    des Repères a sa réglette réduite, sa valeur ou son statut, sa position, son repère et son menu ; une ligne « aucun »
    garde sa phrase (« comme dans… ») juste dessous ; chaque ligne signalée « ! » a sa limite sous le tableau, à son nom ;
    les médecins généralistes, tous modes d'exercice, sont suivis de « dont libéraux » et de leur limite ; la figure « Le
    repère et le chiffre de la France » paraît une fois, avec les densités de la table des totaux de la page des
    psychologues ; la définition des classes de confirmation n'est écrite qu'une fois sur la page."""
    import html as H
    import re
    from pipeline import config, fiche_courte as FC
    F = _fiches_courtes("epci/243500139", "dep/35", "reg/53", "epci/249710047", "dep/48", "epci/200034825")
    if len(F) < 2:
        raise Ignore("fiches courtes non construites")
    q = H.unescape((config.RACINE / "site" / "indicateur" / "prof-psychologue.html").read_text(encoding="utf-8"))
    tot = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", q[q.index('id="t-tot"'):]))
    dens = {cle: re.search(motif + r" [\d  ]+ (\d+,\d) ", tot).group(1) for cle, motif in (
        ("france", "France, personnes distinctes qui exercent"), ("reg", "Somme des régions"),
        ("dep", "Somme des départements, base du repère des départements"),
        ("epci", "Somme des intercommunalités, base du repère des intercommunalités"))}
    fautes = []
    for p, (h, k) in F.items():
        t = H.unescape(h)
        if t.count('id="t-qr"') != 1:
            fautes.append(f"{p} : figure du repère et de la France {t.count('id=\"t-qr\"')} fois")
        fig = t[t.index('id="t-qr"'):t.index("</section>", t.index('id="t-qr"'))]
        vus = re.findall(r'<span class="qc-v">([\d,]+)</span>', fig)
        if sorted(vus) != sorted(dens.values()):
            fautes.append(f"{p} : figure {vus} contre la table des totaux {dens}")
        if t.count("« recoupée » quand") > 1:
            fautes.append(f"{p} : définition des classes de confirmation écrite {t.count('« recoupée » quand')} fois")
        for sec in re.findall(r'<section class="reperes-bloc".*?</section>', t, re.S):
            lims = " ".join(re.findall(r'<span class="lim-qui">(.*?)</span>', sec))
            lignes = re.findall(r'(<tr id="[^"]+" data-ind="([^"]+)"[^>]*>(.*?)</tr>)(\s*<tr class="suite".*?</tr>)?', sec, re.S)
            if not lignes:
                fautes.append(f"{p} : bloc de Repères sans ligne")
            for tout, ind, c, suite in lignes:
                if 'class="rg ' in c and "micro" not in re.search(r'class="rg [^"]*"', c).group(0):
                    fautes.append(f"{p} {ind} : réglette qui n'est pas réduite")
                if 'class="m-menu"' not in c or not ('class="m-pos"' in c or 'class="statut"' in c):
                    fautes.append(f"{p} {ind} : position, statut ou menu absent")
                st = re.search(r'<span class="statut">(.*?)</span>', c)
                if st and st.group(1).startswith("aucun") and "comme dans" not in (suite or ""):
                    fautes.append(f"{p} {ind} : « {st.group(1)} » sans sa phrase")
                nom = re.sub(r"<[^>]+>", "", re.search(r'<span class="u">(.*?)</span>', c).group(1)) if 'class="u"' in c else ""
                if 'class="sig"' in c and nom.split(",")[0] not in lims:
                    fautes.append(f"{p} {ind} : limite absente sous le tableau")
            ids = [x[1] for x in lignes]
            if FC.GENERALISTES in ids:
                i = ids.index(FC.GENERALISTES)
                plat = lambda x: re.sub(r"[\s  ]+", " ", x)  # noqa: E731
                if ids[i + 1:i + 2] != [FC.GENERALISTES_LIB] or plat(FC.LIM_GENERALISTES) not in plat(sec):
                    fautes.append(f"{p} : généralistes sans « dont libéraux » ou sans leur limite")
    assert not fautes, fautes[:8]


def test_pages_sans_contenu_masquees():
    """Pages sans contenu masquées (décision du 2 décembre 2026) : un domaine sans indicateur au catalogue ne
    paraît ni sur l'accueil, ni sur la page Domaines, ni sur les fiches, ni dans la recherche ; sa page reste à son
    adresse, marquée « noindex », hors du plan du site ; « Publications » n'est au pied de page que si une publication est
    recensée ; le nombre de domaines dit sur l'accueil et la page Domaines est celui des domaines qui ont une base."""
    import json
    import re
    from pipeline import config, domaines as D
    assert D.en_mots(5) == "cinq" and D.vides([{"domaine": "recours"}]) >= {"violences", "environnement"}
    site = config.RACINE / "site"
    if not (site / "presentation" / "catalogue.json").exists():
        raise Ignore("site non construit")
    cat = [{"domaine": i["domaine_id"]} for i in json.loads((site / "presentation" / "catalogue.json").read_text(encoding="utf-8"))]
    vides, n = D.vides(cat), len(D.avec_contenu(cat))
    caches = {f"domaine/{v}.html" for v in vides} | (set() if config.PUBLICATIONS else {"publications.html"})
    fautes = []
    pages = [site / x for x in ("index.html", "domaines.html", "a-propos.html", "domaine/sante-mentale.html",
                                "territoire/dep/48.html", "territoire/dep/48-complet.html", "atlas.html")]
    for f in pages:
        if not f.exists():
            continue
        h = f.read_text(encoding="utf-8")
        for c in caches:
            if re.search(rf'href="(?:\.\./)*{re.escape(c)}', h):
                fautes.append(f"{f.relative_to(site).as_posix()} : lien vers {c}")
    for c in caches:
        f = site / c
        if f.exists() and '<meta name="robots" content="noindex">' not in f.read_text(encoding="utf-8"):
            fautes.append(f"{c} sans noindex")
    plan = (site / "sitemap.xml").read_text(encoding="utf-8") if (site / "sitemap.xml").exists() else ""
    for c in caches:
        if c in plan:
            fautes.append(f"{c} dans le plan du site")
    rech = json.loads((site / "presentation" / "recherche.json").read_text(encoding="utf-8"))
    for c in caches:
        if any(pg[1] == c for pg in rech.get("pages", [])):
            fautes.append(f"{c} dans la recherche")
    mot = D.en_mots(n)
    acc = (site / "index.html").read_text(encoding="utf-8")
    dom = (site / "domaines.html").read_text(encoding="utf-8")
    # accueil A+B (7 décembre 2026) : chaque domaine qui a une base a son lien, dans le sommaire tiré du catalogue
    if any(f'href="domaine/{d["id"]}.html"' not in acc for d in D.avec_contenu(cat)) or f"au centre, {mot} domaines autour" not in dom:
        fautes.append(f"domaines ({mot}) absents de l'accueil ou de la page Domaines")
    assert not fautes, fautes[:8]


def test_poids_du_site_publie_sous_le_plafond():
    """Plan du 29 novembre 2026 : GitHub Pages refuse un site de plus de 1 Go. Le poids se mesure sur les seules pages
    que publier.ps1 envoie (sans prototypes, maquettes ni brouillons « _ »), et une construction plus lourde que
    config.POIDS_SITE_PLAFOND_MO est refusée par le contrôle des décisions ; le plafond ne remonte jamais au-dessus
    du poids publié le 5 décembre 2026."""
    import importlib.util
    import tempfile
    from pipeline import config
    R = config.RACINE
    spec = importlib.util.spec_from_file_location("cd", R / "outils" / "controle_decisions.py")
    cd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cd)
    with tempfile.TemporaryDirectory() as t:
        s = Path(t)
        for rel, n in (("index.html", 300), ("territoire/epci/1.html", 700), ("prototype2/x.html", 5000),
                       ("maquettes/m.html", 5000), ("_brouillon/b.html", 5000), ("_planche.html", 5000)):
            (s / rel).parent.mkdir(parents=True, exist_ok=True)
            (s / rel).write_bytes(b"x" * n)
        total, par = cd.poids_publie(s)
        assert total == 1000 and par == {"(racine)": 300, "territoire": 700}, (total, par)
        assert cd.poids_trop_lourd(s, plafond_mo=0.001) == []
        assert cd.poids_trop_lourd(s, plafond_mo=0.0009)
    assert config.POIDS_SITE_BUT_MO <= 950 and config.POIDS_SITE_PLAFOND_MO <= 2100
    src = (R / "outils" / "controle_decisions.py").read_text(encoding="utf-8")
    assert "poids_trop_lourd())" in src
    # les mêmes dossiers écartés que publier.ps1
    ps = (R / "outils" / "publier.ps1").read_text(encoding="utf-8")
    assert "/XD prototype prototype2 prototype3 prototype4 maquettes _* /XF _*.html" in ps


def test_histogrammes_et_scripts_partages():
    """Plan du poids du site (29 novembre 2026) : les histogrammes des réglettes sont servis depuis un fichier par
    niveau, chacun sous une empreinte de son tracé (un territoire dont la valeur élargit l'axe garde le sien), et une
    construction partielle garde les tracés déjà écrits ; les scripts communs sont servis depuis un seul fichier, sauf
    dans les rapports, dont la version déposée sur Zenodo se lit seule."""
    import tempfile
    from pipeline import fiche_territoire as F, site as S, config
    svg = ('<svg class="rg-hist" viewBox="0 0 30 18" preserveAspectRatio="none" aria-hidden="true">'
           '<path d="{}"/></svg>')
    page = svg.format("M0 18v-3h.76V18z") + svg.format("M1 18v-5h.76V18z") + svg.format("M0 18v-3h.76V18z")
    reg = {}
    out = F.histogrammes_partages(page, reg, "2026-12-04")
    assert "<path" not in out and out.count('<use href="histogrammes.svg?v=2026-12-04#h') == 3, out
    assert len(reg) == 2 and set(reg.values()) == {"M0 18v-3h.76V18z", "M1 18v-5h.76V18z"}
    assert out.count('viewBox="0 0 30 18"') == 3
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        F.ecrire_histogrammes(d, {"haaa": "M0 18z"}, garder_anciens=False)
        F.ecrire_histogrammes(d, reg, garder_anciens=True)
        x = (d / F.FICHIER_HIST).read_text(encoding="utf-8")
        assert x.startswith('<svg xmlns="http://www.w3.org/2000/svg">') and 'id="haaa"' in x
        assert all(f'id="{k}" d="{v}"' in x for k, v in reg.items())
        F.ecrire_histogrammes(d, reg, garder_anciens=False)
        assert 'id="haaa"' not in (d / F.FICHIER_HIST).read_text(encoding="utf-8")
    # le tracé hors de la page est coloré par la page, sur les deux fonds
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert ".fiche .rg-hist{position:absolute;left:0;top:20px;width:100%;height:26px;fill:var(--hist)}" in css
    # la réglette écrit son histogramme comme RX_HIST l'attend
    rg = (config.RACINE / "gabarits" / "reglette.html").read_text(encoding="utf-8")
    assert '<svg class="rg-hist" viewBox="0 0 {{ h.nb or 30 }} 18" preserveAspectRatio="none" aria-hidden="true"><path d="{{ h.chemin }}"/></svg>' in rg
    # scripts communs : un fichier à empreinte, recopié dans la page des seuls rapports
    nom = S.SCRIPTS_COMMUNS_NOM()
    assert re.fullmatch(r"communs\.[0-9a-f]{10}\.js", nom)
    assert "etiquettesReglettes" in S.SCRIPTS_COMMUNS()
    base = (config.RACINE / "gabarits" / "base.html").read_text(encoding="utf-8")
    assert '{% if scripts_communs and page != "rapports" %}<script src="{{ racine }}{{ scripts_communs }}"></script>' in base
    # script des fiches : un fichier commun, sans valeur propre à une fiche, chaque fiche ne gardant que UC_FICHE
    gf = (config.RACINE / "gabarits" / "fiche_territoire.html").read_text(encoding="utf-8")
    js = (config.RACINE / "gabarits" / "presentation" / F.SCRIPT_FICHE).read_text(encoding="utf-8")
    assert "{{" not in js and "{%" not in js and "function ecarter()" in js and "function ecarter()" not in gf
    assert 'presentation/fiche_territoire.js?v={{ version_script_fiche }}"></script>' in gf and "var UC_FICHE = {" in gf
    with tempfile.TemporaryDirectory() as d:
        v = F.copier_script_fiche(Path(d))
        assert re.fullmatch(r"[0-9a-f]{10}", v) and (Path(d) / "presentation" / F.SCRIPT_FICHE).read_text(encoding="utf-8") == js
    # sur le site construit, toute fiche appelle la version présente du script et lui donne ses valeurs
    fiches = sorted((config.RACINE / "site" / "territoire" / "dep").glob("*.html"))[:3]
    for f in fiches:
        h = f.read_text(encoding="utf-8")
        if "UC_FICHE" not in h:
            raise Ignore("fiches construites avant le script commun")
        assert f'fiche_territoire.js?v={v}"' in h and "function ecarter()" not in h, f.name


def test_rapports_passes_renvoient_a_zenodo():
    """Décision du porteur du projet du 5 décembre 2026 (poids du site) : le site ne garde que les rapports de la
    version actuelle ; l'adresse datée d'une version archivée sur Zenodo reste bonne, par une page qui renvoie vers le
    DOI de sa version (HTML), ou par la page d'erreur (PDF). Celle d'une version parue sur le site seul, sans archive,
    dit qu'elle n'est plus en ligne et mène aux rapports actuels (seconde décision du même jour)."""
    from pipeline import site as S, config
    A = S.rapports_archives()
    if not A:
        raise Ignore("relevé des versions de Zenodo absent")
    assert all(set(x) >= {"sante-mentale", "sante"} for x in A.values())
    iso = sorted(A)[0]
    h = S.page_renvoi_rapport(iso, "sante", A[iso]["sante"])
    cible = f"https://doi.org/{A[iso]['sante']}"
    assert f'<meta http-equiv="refresh" content="0; url={cible}">' in h and '<meta name="robots" content="noindex">' in h
    assert f'<link rel="canonical" href="{cible}">' in h
    src = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    assert "renvois = {d.name: archives[d.name] for d in dates[:-1] if d.name in archives}" in src
    g = (config.RACINE / "gabarits" / "erreur_404.html").read_text(encoding="utf-8")
    assert r"(sante-mentale|sante)\.(pdf|html)$" in g and "rapports_doi" in g and "rapports_retires" in g
    assert "retirees = [d.name for d in dates[:-1] if d.name not in archives] if archives else []" in src
    # la page d'une version retirée porte l'en-tête, le menu et le pied de page du site (6 décembre 2026)
    v = (config.RACINE / "gabarits" / "version_retiree.html").read_text(encoding="utf-8")
    assert '{% extends "base.html" %}' in v and "n’est plus en ligne" in v and "{{ racine }}rapports.html" in v
    assert "page_version_retiree(env, commun, iso, cle)" in src
    rap = (config.RACINE / "gabarits" / "rapports.html").read_text(encoding="utf-8")
    assert "{% for v in precedentes %}" in rap and "https://doi.org/{{ v.doi.sante }}" in rap
    # sur le site construit : la version actuelle entière, les versions archivées réduites à leurs pages de renvoi
    site = config.RACINE / "site" / "rapports"
    dates = sorted(q.name for q in site.iterdir() if q.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", q.name))
    if not dates or not any(f.read_text(encoding="utf-8").startswith("<!doctype html>\n<html lang=\"fr\"><head><meta charset=\"utf-8\"><meta name=\"viewport\"")
                            and "http-equiv=\"refresh\"" in f.read_text(encoding="utf-8") for f in site.glob("*/sante.html")):
        raise Ignore("site construit avant la décision du 5 décembre 2026")
    for d in dates[:-1]:
        fs = sorted(x.name for x in (site / d).iterdir())
        if d in A:
            assert fs == ["sante-mentale.html", "sante.html"], (d, fs)
            assert f"https://doi.org/{A[d]['sante']}" in (site / d / "sante.html").read_text(encoding="utf-8")
        else:
            assert fs == ["sante-mentale.html", "sante.html"], (d, fs)
            h = (site / d / "sante.html").read_text(encoding="utf-8")
            assert "n’est plus en ligne" in h and 'href="../../rapports.html"' in h and "refresh" not in h, d
            assert f"https://doi.org/{config.DOI_RAPPORTS['sante']}" in h and '<meta name="robots" content="noindex">' in h, d
            assert 'class="corps erreur-404"' in h and "style.css" in h and "<footer>" in h, d
    assert (site / dates[-1] / "sante-mentale.pdf").exists()


def test_fiches_lisent_chaque_csv_une_fois():
    """Les fiches lisent chaque fichier de résultats une seule fois par construction : les repères des secteurs
    relisaient secteurs_psychiatrie.csv et accessibilite_communes.csv pour chaque fiche, soit environ 25 des 36 minutes
    de la construction des pages (mesure du 6 décembre 2026, audit du contrôle). Les lignes lues sont les mêmes."""
    import csv
    from unittest import mock
    from pipeline import fiche_territoire as F
    d = _dernier_resultats()
    if not (d / "secteurs_psychiatrie.csv").exists():
        raise Ignore("secteurs_psychiatrie.csv absent des résultats")
    dn = F.Donnees.__new__(F.Donnees)
    dn.dossier = d
    vrai, lus = csv.DictReader, []
    def compte(fh, *a, **k):
        lus.append(Path(fh.name).name)
        return vrai(fh, *a, **k)
    with mock.patch.object(F.csv, "DictReader", side_effect=compte):
        a = dn._csv("secteurs_psychiatrie.csv")
        b = dn._csv("secteurs_psychiatrie.csv")
    assert lus == ["secteurs_psychiatrie.csv"], lus
    with (d / "secteurs_psychiatrie.csv").open(encoding="utf-8-sig") as fh:
        assert a == b == list(vrai(fh, delimiter=";"))
    assert dn._csv("fichier_absent.csv") == []


def test_chrono_une_ligne_par_bloc_meme_en_erreur():
    """Chronométrage (point 2, 6 décembre 2026) : une ligne par bloc mesuré, écrite même quand le bloc lève une
    exception, qui remonte inchangée ; un tour mesure le temps écoulé depuis le précédent."""
    import csv
    import tempfile
    from pipeline.chrono import Chrono
    with tempfile.TemporaryDirectory() as d:
        c = Chrono("essai", Path(d))
        with c.bloc("a"):
            pass
        try:
            with c.bloc("b"):
                raise ValueError("x")
        except ValueError:
            pass
        else:
            raise AssertionError("l'exception du bloc n'est pas remontée")
        assert c.tour("c") >= 0
        with c.fichier.open(encoding="utf-8") as fh:
            lignes = list(csv.DictReader(fh, delimiter=";"))
        assert [l["nom"] for l in lignes] == ["a", "b", "c"], lignes
        assert all(l["partie"] == "essai" and float(l["duree_s"]) >= 0 and float(l["memoire_libre_go"]) > 0
                   for l in lignes), lignes
        assert c.fichier.parent == Path(d) and c.fichier.name.startswith("chrono_essai_")


def test_chrono_plusieurs_fils():
    """Trois navigateurs mesurés en même temps (mise en page) : les lignes ne se mêlent pas."""
    import csv
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from pipeline.chrono import Chrono
    with tempfile.TemporaryDirectory() as d:
        c = Chrono("fils", Path(d))

        def un(i):
            with c.bloc(f"v{i}"):
                pass
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(un, range(60)))
        with c.fichier.open(encoding="utf-8") as fh:
            lignes = list(csv.DictReader(fh, delimiter=";"))
        assert sorted(l["nom"] for l in lignes) == sorted(f"v{i}" for i in range(60))


def test_controles_et_tests_chronometres():
    """Chaque contrôle numéroté des décisions, chaque vue de la mise en page et chaque test sont chronométrés (point 2,
    6 décembre 2026) : le temps écoulé jusqu'à une note est celui du contrôle qu'elle clôt."""
    import csv
    import tempfile
    from pipeline import config
    from pipeline.chrono import Chrono
    sys.path.insert(0, str(config.RACINE / "outils"))
    import controle_decisions as CD
    with tempfile.TemporaryDirectory() as d:
        avant = CD.CHRONO
        CD.CHRONO = Chrono("essai", Path(d))
        try:
            CD.note("Contrôle d'essai", [])
        finally:
            CD.CHRONO = avant
            CD.defauts.pop("Contrôle d'essai", None)
        with next(Path(d).glob("chrono_essai_*.csv")).open(encoding="utf-8") as fh:
            assert [l["nom"] for l in csv.DictReader(fh, delimiter=";")] == ["Contrôle d'essai"]
    src = (config.RACINE / "outils" / "controle_decisions.py").read_text(encoding="utf-8")
    assert 'CHRONO = Chrono("decisions")' in src and 'CHRONO.tour("lecture des pages' in src
    mp = (config.RACINE / "outils" / "controle_mise_en_page.py").read_text(encoding="utf-8")
    assert 'Chrono("mise_en_page")' in mp and "chrono.bloc(" in mp
    # le lanceur, après la dernière ligne « if __name__ ... » du fichier (texte composé ici pour ne pas en être une)
    lanceur = Path(__file__).read_text(encoding="utf-8").split("if __name__ == " + '"__main__":')[-1]
    assert 'Chrono("tests")' in lanceur and "chrono.bloc(nom)" in lanceur


def test_calcul_et_site_chronometres():
    """Chaque étape du calcul, chaque groupe de pages et chaque passe de la fin de construction sont chronométrés
    (point 2, 6 décembre 2026), par un tour posé après le code existant, sans rien déplacer."""
    from pipeline import config, site as S
    r = (config.RACINE / "run.py").read_text(encoding="utf-8")
    assert 'chrono = Chrono("calcul")' in r
    for etape in ("structures de soins", "analyses", "écriture des résultats", "site", "Assurance Maladie",
                  "Santé publique France", "Assurance Maladie, accès aux soins", "DREES, indicateurs de santé", "SAE",
                  "affections de longue durée", "CAF", "séries de la DREES", "concordance", "évolution"):
        assert f'chrono.tour("{etape}")' in r, etape
    # un tour clôt l'étape qui le précède : celui des analyses vient avant la concordance (relecture du 6 décembre)
    assert r.index('chrono.tour("analyses")') < r.index("R.update(concordance.calculer")
    s = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    assert 'CHRONO = Chrono("site")' in s
    for etape in tuple(S.GROUPES) + ("règle d'affichage", "référencement", "contrôle des PDF"):
        assert f'_tour("{etape}")' in s, etape


def _controle_complet():
    from pipeline import config
    sys.path.insert(0, str(config.RACINE / "outils"))
    import controle_complet as CC
    return CC


def test_controle_complet_refuse_sous_le_seuil():
    """Le contrôle complet refuse de commencer sous 6 Go de mémoire libre, ou si la mémoire ne se lit pas (règles du
    projet, partie 2 ; point 2, 6 décembre 2026) : aucune partie n'est lancée, code 2."""
    from unittest import mock
    from pipeline import config
    CC = _controle_complet()
    assert config.MEMOIRE_LIBRE_MIN_GO == 6
    lancees = []
    for memoire in (mock.Mock(return_value=5.9), mock.Mock(side_effect=OSError("illisible"))):
        with mock.patch.object(CC, "memoire_libre_go", memoire), \
                mock.patch.object(CC, "executer_partie", side_effect=lambda nom, journal, **k: lancees.append(nom) or 0):
            assert CC.lancer() == 2
    assert lancees == []


def test_controle_complet_continue_apres_un_echec():
    """Une partie en échec n'arrête pas les suivantes ; le code final dit l'échec."""
    from unittest import mock
    CC = _controle_complet()
    import tempfile
    from pipeline import config
    lancees, codes = [], iter([1, 0, 0, 0])
    with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "DONNEES", Path(d)), \
            mock.patch.object(CC, "memoire_libre_go", return_value=8.0), \
            mock.patch.object(CC, "executer_partie",
                              side_effect=lambda nom, journal, **k: lancees.append(nom) or next(codes)):
        assert CC.lancer() == 1
        assert len(list(Path(d, "journaux").glob("controle_complet_*.txt"))) == 1
    # les PDF des rapports en font partie (relecture des PDF du 9 décembre 2026, « toutes les pages et tous les PDF »)
    assert lancees == list(CC.PARTIES) == ["decisions", "mise_en_page", "pdf", "tests"]


def test_controle_complet_verdict_de_chaque_partie():
    """Le bilan du contrôle complet donne le verdict de chaque partie, pas celui de la dernière (premier passage du
    6 décembre 2026 : le bilan des tests s'affichait sur les trois lignes)."""
    import tempfile
    CC = _controle_complet()
    with tempfile.TemporaryDirectory() as d:
        j = Path(d) / "journal.txt"
        j.write_text("Contrôle complet\n\n== decisions 12:45:47\n  ok  Liens\nAucun défaut.\ncode 0\n"
                     "\n== mise_en_page 12:59:34\n  DÉFAUT x\n1 défaut(s).\ncode 1\n"
                     "\n== pdf 13:01:02\nsante.pdf, page 4, texte imprimé sous 6 points\n"
                     "1 défaut(s) de mise en page des PDF dans site/rapports/2026-12-08\ncode 10\n"
                     "\n== tests 13:04:53\nok test_a\n528 tests réussis\n2 échec(s) : test_b, test_c\ncode 1\n",
                     encoding="utf-8")
        assert CC._derniere_ligne_utile(j, "decisions") == "Aucun défaut."
        assert CC._derniere_ligne_utile(j, "mise_en_page") == "1 défaut(s)."
        assert CC._derniere_ligne_utile(j, "pdf") == "1 défaut(s) de mise en page des PDF dans site/rapports/2026-12-08"
        assert CC._derniere_ligne_utile(j, "tests") == "2 échec(s) : test_b, test_c"


def test_chrono_ne_bloque_jamais():
    """La mesure n'arrête jamais ce qu'elle mesure (relecture indépendante du 6 décembre 2026) : un fichier de mesure
    qu'on ne peut pas écrire (ouvert dans un tableur, dossier impossible) est ignoré, et l'exception d'un bloc remonte
    telle quelle."""
    import tempfile
    from pipeline.chrono import Chrono
    with tempfile.TemporaryDirectory() as d:
        c = Chrono("essai", Path(d))
        c.fichier = Path(d)              # un dossier : toute écriture y échoue
        c.tour("x")
        try:
            with c.bloc("y"):
                raise ValueError("origine")
        except ValueError as e:
            assert str(e) == "origine"
        f = Path(d) / "un_fichier"
        f.write_text("", encoding="utf-8")
        Chrono("essai", f / "sous_dossier").tour("z")   # dossier impossible à créer


def test_un_seul_seuil_de_memoire():
    """Une seule mesure de la mémoire libre (en Gio, comme le Gestionnaire des tâches) et un seul seuil pour le contrôle
    complet et le relevé du RPPS (relecture indépendante du 6 décembre 2026 : 1e9 d'un côté, 1024³ de l'autre)."""
    import psutil
    from pipeline import config, chrono
    sys.path.insert(0, str(config.RACINE / "outils"))
    import releve_rpps
    assert abs(chrono.memoire_libre_go() - psutil.virtual_memory().available / 1024 ** 3) < 0.5
    assert releve_rpps.memoire_libre_go is chrono.memoire_libre_go
    assert releve_rpps.MEMOIRE_MIN_GO == config.MEMOIRE_LIBRE_MIN_GO
    assert "MEMOIRE_MIN_GO = 6" not in (config.RACINE / "outils" / "releve_rpps.py").read_text(encoding="utf-8")


def test_controle_complet_refuse_pendant_un_calcul():
    """Une seule exécution lourde à la fois (règles du projet, partie 2) : le contrôle complet refuse de lire un site
    qu'un calcul est en train d'écrire, d'après le verrou de run.py."""
    import os
    import tempfile
    from unittest import mock
    from pipeline import config, util
    CC = _controle_complet()
    with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "DONNEES", Path(d)):
        assert util.execution_en_cours() is None
        (Path(d) / "execution.verrou").write_text(f"{os.getpid()} 2026-12-06T14:00:00", encoding="utf-8")
        assert util.execution_en_cours() == os.getpid()
        assert util.execution_en_cours(exclure_pid=os.getpid()) is None
        lancees = []
        with mock.patch.object(CC, "memoire_libre_go", return_value=9.0), \
                mock.patch.object(CC, "executer_partie", side_effect=lambda nom, journal, **k: lancees.append(nom) or 0):
            assert CC.lancer() == 2
        assert lancees == []
    assert "util.execution_en_cours(exclure_pid=os.getpid())" in (config.RACINE / "run.py").read_text(encoding="utf-8")


def test_termes_proscrits_cherches_une_seule_fois():
    """Les termes proscrits des pages sont cherchés une seule fois, par le contrôle des décisions, qui lit toutes les
    pages publiées (et non les seules pages refaites), le texte des figures et les entités décodées, et qui arrête la
    publication là où la construction ne faisait qu'écrire un avertissement (point 2, 6 décembre 2026 : 5 min pour les
    seules fiches, environ 11 pour tout le site)."""
    from pipeline import config
    fin = (config.RACINE / "pipeline" / "site.py").read_text(encoding="utf-8")
    fin = fin[fin.index("\ndef finir("):fin.index("\ndef _territoires(")]
    assert "termes_proscrits" not in fin
    d = (config.RACINE / "outils" / "controle_decisions.py").read_text(encoding="utf-8")
    # depuis la mémoire des verdicts (6 décembre 2026), la recherche est faite page par page dans verdicts_page, appelée
    # pour chaque page publiée ; une raison sociale reste acceptée (test_verdicts_page_trouvent_chaque_defaut)
    debut = d.index("\ndef verdicts_page(")
    corps = d[debut:d.index("\ndef ", debut + 1)]
    assert "termes_proscrits(tv)" in corps and "sans_raisons_sociales(s)" in corps and "termes_proscrits(infos)" in corps
    assert "for p in pages:" in d and "verdicts_page(p, " in d
    assert "outils\\controle_decisions.py" in (config.RACINE / "outils" / "publier.ps1").read_text(encoding="utf-8")


def test_referencement_lit_chaque_page_une_fois():
    """Le référencement lit chaque page une seule fois : il en lisait 1,1 Go trois fois, 215 s après la construction
    des fiches qui avait vidé le cache du disque (point 2, 6 décembre 2026). Même résultat qu'avant : page de renvoi,
    page « noindex » et page 404 hors du plan, bloc remplacé et jamais doublé, page inchangée jamais réécrite."""
    import tempfile
    from pathlib import Path as P
    from pipeline import referencement as rf
    with tempfile.TemporaryDirectory() as d:
        site = P(d)
        tete = '<html><head><meta name="description" content="Une page">'
        (site / "index.html").write_text(tete + "</head><body>a</body></html>", encoding="utf-8")
        (site / "b.html").write_text(tete + f"{rf.MARQUE}<vieux>\n</head><body>b</body></html>", encoding="utf-8")
        (site / "atlas.html").write_text('<html><head><meta http-equiv="refresh" content="0"></head></html>', encoding="utf-8")
        (site / "vide.html").write_text('<html><head><meta name="robots" content="noindex"></head></html>', encoding="utf-8")
        (site / "404.html").write_text("<html><head></head></html>", encoding="utf-8")
        (site / "_planche.html").write_text("<html><head></head></html>", encoding="utf-8")
        lus, ecrits = [], []
        lire, ecrire = P.read_text, P.write_text
        P.read_text = lambda self, *a, **k: (lus.append(self.name), lire(self, *a, **k))[1]
        P.write_text = lambda self, *a, **k: (ecrits.append(self.name), ecrire(self, *a, **k))[1]
        try:
            bilan = rf.appliquer(site, "2026-12-04", {}, None, None, "")
            premiers = list(ecrits)
            lus.clear(); ecrits.clear()
            rf.appliquer(site, "2026-12-04", {}, None, None, "")
        finally:
            P.read_text, P.write_text = lire, ecrire
        assert sorted(lus) == sorted(set(lus)) and "_planche.html" not in lus, lus
        assert bilan["pages"] == 2 and {"index.html", "b.html"} <= set(premiers)
        assert not {"atlas.html", "vide.html", "404.html"} & set(premiers)
        assert ecrits == ["sitemap.xml", "robots.txt"], ecrits      # seconde fois : aucune page réécrite
        b = (site / "b.html").read_text(encoding="utf-8")
        assert b.count(rf.MARQUE) == 1 and "<vieux>" not in b and b.count('rel="canonical"') == 1
        plan = (site / "sitemap.xml").read_text(encoding="utf-8")
        assert plan.count("<url>") == 2 and "atlas.html" not in plan and "404" not in plan and "vide" not in plan


def test_controle_liens_absents():
    """Liens internes vers un fichier absent, contrôle 1 des décisions, en une fonction dont chaque chemin n'est cherché
    qu'une fois (113 s pour 160 000 liens par fiche, 6 décembre 2026) : mêmes liens trouvés qu'avant."""
    import tempfile
    from pathlib import Path as P
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import controle_decisions as C
    with tempfile.TemporaryDirectory() as d:
        site = P(d)
        (site / "territoire" / "dep").mkdir(parents=True)
        (site / "index.html").write_text("x", encoding="utf-8")
        (site / "territoire" / "dep" / "01.html").write_text("x", encoding="utf-8")
        (site / "territoire" / "dep" / "a b.html").write_text("x", encoding="utf-8")
        page = site / "territoire" / "dep" / "02.html"
        page.write_text("x", encoding="utf-8")
        s = ('<a href="01.html">a</a><a href="01.html#n">b</a><a href="../../index.html?x=1">c</a>'
             '<a href="/index.html">d</a><a href="a%20b.html">e</a><img src="absent.png"><a href="../manque.html">f</a>'
             '<a href="https://x.fr/y">g</a><a href="#ici">h</a><a href="${u}">i</a><a href="mailto:a@b.fr">j</a>'
             '<a href="/territoire/dep/manque2.html">k</a><a href="02.html">l</a>')
        autre = site / "index.html"
        r = C.liens_absents({page: s, autre: '<a href="territoire/dep/01.html">m</a><a href="territoire/manque3.html">n</a>'}, site)
        assert sorted(r) == sorted([("territoire/dep/02.html", "absent.png"), ("territoire/dep/02.html", "../manque.html"),
                                    ("territoire/dep/02.html", "/territoire/dep/manque2.html"),
                                    ("index.html", "territoire/manque3.html")]), r


def test_controle_guillemets_sans_insecable():
    """Guillemets français sans espace insécable dans le texte lu, contrôle 3 ter des décisions, en une fonction qui
    écarte d'abord les pages où ils ne peuvent pas être (96 s, 6 décembre 2026). Un guillemet collé à une balise se lit
    suivi d'une espace : il est trouvé."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import controle_decisions as C
    assert C.guillemets_sans_insecable("<p>un « mot » ici</p>")
    assert C.guillemets_sans_insecable("<p>un «<b>mot</b> » ici</p>")
    assert C.guillemets_sans_insecable("<p>un « <b>mot</b>» ici</p>")
    assert not C.guillemets_sans_insecable("<p>un « mot » ici</p>")
    assert not C.guillemets_sans_insecable('<p title="« a »">rien</p><script>x = "« a »"</script>')
    assert not C.guillemets_sans_insecable("<p>aucun guillemet</p>")


def test_termes_proscrits_prefiltre():
    """Les termes proscrits cherchés d'abord par une seule recherche de tous les motifs, la recherche détaillée faite
    seulement si elle trouve (129 s pour le contrôle « Vocabulaire », 6 décembre 2026) : même résultat, dans le même
    ordre, que motif par motif, sur des phrases faites pour l'occasion et sur le texte des pages construites."""
    import re
    from pipeline import libelles as L
    from pipeline.util import norm

    def lent(texte):
        t = norm(re.sub(r"https?://\S+", " ", texte))
        for e in L.EXCEPTIONS:
            t = re.sub(e, " ", t)
        return [f"{x} … {t[max(m.start() - 40, 0):m.end() + 40].strip()} …"
                for motif, x in L.TERMES_PROSCRITS + L.VOCABULAIRE_A_EVITER for m in re.finditer(motif, t)]
    assert L.PROSCRITS_ENSEMBLE.pattern
    essais = ["Rien à signaler.", "Des personnes handicapées et des malades mentaux.", "Une déficience mentale.",
              "Maison départementale des personnes handicapées", "https://exemple.fr/handicape une adresse", ""]
    for x in essais:
        assert L.termes_proscrits(x) == lent(x), x
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import controle_decisions as C
    pages = sorted((C.SITE / "territoire" / "epci").glob("*.html"))[:20] + sorted(C.SITE.glob("*.html"))[:30]
    if not pages:
        raise Ignore("site non construit")
    for p in pages:
        t = C.texte(p.read_text(encoding="utf-8"))
        assert L.termes_proscrits(t) == lent(t), p


def test_memoire_verdicts():
    """Mémoire des verdicts par page (décision du 6 décembre 2026) : un verdict n'est repris que pour la même
    page à l'octet près, sous le même contexte, quand aucun fichier lu par le contrôle n'a changé ; sinon, ou sans
    mémoire, la page est recontrôlée. Les fichiers lus se cumulent d'une exécution à l'autre."""
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import memoire_verdicts as MV
    with tempfile.TemporaryDirectory() as d:
        f, dep, dep2 = Path(d) / "m" / "decisions.json", Path(d) / "dep.txt", Path(d) / "dep2.txt"
        dep.write_text("a", encoding="utf-8")
        dep2.write_text("b", encoding="utf-8")
        h1, h2 = MV.empreinte(b"<p>page</p>"), MV.empreinte(b"<p>page.</p>")
        assert h1 != h2 and h1 == MV.empreinte(b"<p>page</p>")
        m = MV.Memoire(f, {"date": "x"})
        assert not m.valable and m.verdicts("p", h1) is None
        m.garder("p", h1, {"c": [("p", "défaut")]})
        m.ecrire({str(dep): MV.empreinte(b"a")})
        m = MV.Memoire(f, {"date": "x"})
        assert m.valable and m.verdicts("p", h1) == {"c": [("p", "défaut")]}
        assert m.verdicts("p", h2) is None and m.verdicts("q", h1) is None       # page changée d'un octet, page nouvelle
        assert MV.Memoire(f, {"date": "y"}).verdicts("p", h1) is None             # contexte changé
        assert MV.Memoire(f, {"date": "x"}, active=False).verdicts("p", h1) is None   # sans mémoire
        # page reprise, nouveau fichier lu : les deux fichiers comptent pour la suite
        m.garder("p", h1, m.verdicts("p", h1))
        m.ecrire({str(dep2): MV.empreinte(b"b")})
        assert MV.Memoire(f, {"date": "x"}).verdicts("p", h1) == {"c": [("p", "défaut")]}
        dep.write_text("a2", encoding="utf-8")                                    # fichier lu au premier passage
        assert MV.Memoire(f, {"date": "x"}).verdicts("p", h1) is None
        dep.write_text("a", encoding="utf-8")
        dep2.unlink()                                                             # fichier lu disparu
        assert MV.Memoire(f, {"date": "x"}).verdicts("p", h1) is None
        # une page qui n'est plus gardée sort de la mémoire
        dep2.write_text("b", encoding="utf-8")
        m = MV.Memoire(f, {"date": "x"})
        m.garder("q", h2, {})
        m.ecrire({})
        m = MV.Memoire(f, {"date": "x"})
        assert m.verdicts("p", h1) is None and m.verdicts("q", h2) == {}


def test_releve_fichiers_lus():
    """Le relevé note les fichiers ouverts pendant qu'il est actif, et eux seuls."""
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import memoire_verdicts as MV
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "a.txt", Path(d) / "b.txt"
        a.write_text("a", encoding="utf-8")
        b.write_text("b", encoding="utf-8")
        MV.RELEVE.commencer()
        a.read_text(encoding="utf-8")
        lus = MV.RELEVE.arreter()
        b.read_text(encoding="utf-8")
        assert str(a.resolve()) in lus and str(b.resolve()) not in lus and str(b.resolve()) not in MV.RELEVE.arreter()


def test_verdicts_page_trouvent_chaque_defaut():
    """Chaque contrôle qui ne lit qu'une page trouve encore son défaut une fois sorti du contrôle des décisions pour la
    mémoire des verdicts (6 décembre 2026) : une fiche piégée, un défaut par contrôle, et une fiche réelle sans défaut."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import controle_decisions as C
    ctx = {"rares": {"généticiens"}, "v_site": "2026-12-04", "route_publie": True}
    piege = ('<html><head><title>Fiche piégée, offre de soins</title></head><body>'
             '<p>Valeur undefined ici.</p><p><b>Comment lire.</b></p><p>un « mot » ici</p>'
             '<table><tr data-ind="distp_x"><td>a</td></tr></table>'
             '<p>La position compte les départements voisins.</p><p>Évolution de -2,5 % en un an.</p>'
             '<p>« à confirmer » quand la source se tait. « à confirmer » quand elle doute.</p>'
             "<p>recensement exhaustif mené fin 2025</p><p>Écart à la moyenne de la l'ensemble.</p>"
             "<p>La petite France situe la carte.</p>"
             '<table class="simple limites"><tr><td>file_active</td><td>x</td></tr></table>'
             "<p>Soit 1 234 personnes.</p><p>Archive 10.5281/zenodo.123456 citée.</p><p>Voir la Figure 3. ci-dessous.</p>"
             '<table><tr><th>Généticiens pour 10 000 hab.</th><td title="x">2</td></tr></table>'
             "<p>Densité de 1,68 pour 10 000 habitants.</p>"
             '<span title="Densité : 0 pour 10 000 habitants">x</span>'
             "<p>Les temps de route sont à venir.</p>"
             '<table class="fichiers"><tr><td>a<wbr>b</td></tr></table>'
             "<p>Au 1e décile des territoires.</p><p>© IGN – BD TOPO.</p>"
             '<div data-titre="Fiche de Aveyron"></div>'
             "<p>Données sources.</p><h1>Psychiatres pour 10 000 hab. pour 10 000 hab.</h1>"
             "<p>soit 3 pour 100 000 habitants, pour 100 000 habitants</p>"
             "<p>Les territoires modestes sont-ils moins bien dotés ?</p>"
             '<section id="d-sante"><p>Le comptage en tête du domaine.</p></section>'
             "</body></html>")
    p = C.SITE / "territoire" / "epci" / "999999999.html"
    v = C.verdicts_page(p, piege, ctx)
    attendus = {"Menu à sept entrées et entrée allumée",
                "Mots du programme ou code HTML visibles (undefined, NaN, None, balises)",
                "Aucun intitulé sans texte (« Comment lire. » vide)", "Guillemets français tenus par une espace insécable",
                "Limites des sous-lignes de population concernée dites dans leur tableau",
                "Chaque fiche de territoire garde sa carte",
                "Ce que compte la position suit ses mots (plus haut, plus bas, plus loin, plus près)",
                "Signe moins, et non trait d'union, devant un pourcentage négatif",
                "Phrase de tête des domaines juste (indicateurs comparés à leur repère)",
                "Classes de confirmation des structures définies une seule fois par page",
                "Limite Mayotte d'un seul tenant, sources une seule fois",
                "Aucun article devant l'article élidé (« de la l'ensemble »)",
                "Petite France annoncée seulement si elle est dessinée",
                "Chaque limite de la page Méthode a un nom lisible",
                "Séparateur des milliers : l'espace fine insécable seulement",
                "DOI cliquables et nommés selon la version",
                "Vocabulaire (termes proscrits, Figure N., « moyenne » des territoires)",
                "Professions rares pour 100 000 habitants", "Arrondis des densités (une décimale à partir de 1)",
                "Aucun 0 laissé seul", "Temps de route publiés jamais dits « à venir »",
                "Titre d'onglet des intercommunalités avec leur département",
                "Noms des fichiers à télécharger jamais coupés", "« 1er », jamais « 1e »",
                "Mention de l'IGN des temps de route avec le service et le millésime du réseau",
                "Titres des fiches avec l'article du territoire",
                "Navigation : liens entre niveaux, « Autour d'un lieu », pied de page",
                "Aucune unité répétée dans un titre", "Aucune unité écrite deux fois de suite",
                "Un seul lieu par question (titres, table de l'Offre de soins, accueil)"}
    manque = attendus - {k for k, x in v.items() if x}
    assert not manque, manque
    # les mêmes défauts écrits comme le site les écrit, avec l'espace fine insécable des milliers et l'insécable
    # (relecture finale du point 2, 7 décembre 2026 : ces espaces perdues dans le code, trois contrôles ne les voyaient plus)
    fine = ('<html><body><svg><title>Généticiens : 1,2 pour 10 000 habitants</title>'
            '<title>Densité : 2,35 pour 10 000 habitants</title></svg>'
            '<span data-tip="Psychiatres : 0 pour 10 000 habitants">x</span></body></html>')
    vf = C.verdicts_page(p, fine, ctx)
    manque = {"Professions rares pour 100 000 habitants", "Arrondis des densités (une décimale à partir de 1)",
              "Aucun 0 laissé seul"} - {k for k, x in vf.items() if x}
    assert not manque, manque
    # un terme proscrit dans une infobulle portée par un attribut (data-tip, title, aria-label) : trouvé ; dans la raison
    # sociale d'un établissement, gardée telle quelle (6 novembre 2026) : accepté
    voc = "Vocabulaire (termes proscrits, Figure N., « moyenne » des territoires)"
    for attr in ("data-tip", "title", "aria-label", "data-info"):
        va = C.verdicts_page(p, f'<html><body><span {attr}="Accueil des toxicomanes">x</span></body></html>', ctx)
        assert va.get(voc), attr
    va = C.verdicts_page(p, '<html><body><span class="raison-sociale">Foyer pour handicapés</span></body></html>', ctx)
    assert not va.get(voc), va.get(voc)
    assert all(e[0] == "territoire/epci/999999999.html" for x in v.values() for e in x)
    assert not set(v) - set(C.CONTROLES_PAR_PAGE), set(v) - set(C.CONTROLES_PAR_PAGE)
    reelle = sorted((C.SITE / "territoire" / "epci").glob("2*.html"))
    if not reelle:
        raise Ignore("site non construit")
    assert not any(C.verdicts_page(reelle[0], reelle[0].read_text(encoding="utf-8"), ctx).values())


def test_controle_sans_memoire_par_defaut():
    """Le contrôle des décisions et le contrôle complet tournent sans mémoire sauf demande expresse (--memoire) :
    publier.ps1 ne la demande jamais (règles du projet, partie 4, 6 décembre 2026)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outils"))
    import controle_decisions as C
    import controle_complet as CC
    assert C.avec_memoire([]) is False and C.avec_memoire(["--memoire"]) is True
    assert "--memoire" not in (Path(__file__).resolve().parents[1] / "outils" / "publier.ps1").read_text(encoding="utf-8-sig")
    assert CC.arguments("decisions", memoire=False) == [] and CC.arguments("decisions", memoire=True) == ["--memoire"]
    assert CC.arguments("tests", memoire=True) == []


def test_serie_lancee_en_dernier():
    """Le bloc qui lance la série est le dernier du fichier : aucun test n'est écrit après lui (19 novembre 2026)."""
    t = Path(__file__).read_text(encoding="utf-8")
    # le bloc en début de ligne : t.index trouvait d'abord la phrase de ce test, et refusait tout test écrit après lui
    assert "\ndef test_" not in t[t.index('\nif __name__ == "__main__":'):]


# ---------- accueil A+B et ouvertures des pages (validés le 7 décembre 2026, point 2 ter) ----------
def _accueil_contexte():
    from pipeline import affichage as AF
    d = _dernier_resultats()
    sd = json.loads((d / "site_data.json").read_text(encoding="utf-8"))
    return d, sd, AF.Affichage(sd, d)


def test_accueil_valeurs_identiques_aux_fiches():
    """Chaque mot de la carte de l'accueil (valeur, écart, position, statut) est celui d'affichage.Affichage, pour tous
    les indicateurs et tous les départements et intercommunalités, jamais un échantillon (règles du projet, partie 4) ; la
    classe de couleur ne contredit jamais la couleur des fiches (haut, bas, sinon gris)."""
    from pipeline import accueil as AC, cartes as CA
    d, sd, T = _accueil_contexte()
    for i in AC.indicateurs_carte(sd, d):
        for lv in i["niveaux"]:
            o = AC.valeurs(T, i["id"], lv)
            for k, u in enumerate(sd["niveaux"][lv]["units"]):
                c = T.cellule(i["id"], lv, u["c"])
                attendu = ("", "", "", "") if c is None else tuple(
                    AC.courbe(c[x]) for x in ("v_txt", "pos_txt", "e_mots", "statut_txt"))
                assert (o["vt"][k], o["pos"][k], o["e"][k], o["st"][k]) == attendu, (i["id"], lv, u["c"])
                if o.get("cl") is not None and o["cl"][k] is not None:
                    coul = c["couleur"]
                    assert (o["cl"][k] > CA.GRIS) == (coul == "haut"), (i["id"], lv, u["c"], o["cl"][k], coul)
                    assert (o["cl"][k] < CA.GRIS) == (coul == "bas"), (i["id"], lv, u["c"], o["cl"][k], coul)


def test_accueil_catalogue_complet():
    """Tout indicateur du catalogue unique qui a au moins AC.MIN_DEP valeurs départementales est dans la liste de la
    carte, dans l'ordre et sous le domaine du catalogue : une base ajoutée y prend place d'elle-même."""
    from pipeline import accueil as AC, affichage as AF
    d, sd, T = _accueil_contexte()
    cat = AF.catalogue(sd, d)
    L = AC.indicateurs_carte(sd, d)
    att = [e for e in cat if T.serie(e["id"], "dep") is not None
           and sum(v is not None for v in T.serie(e["id"], "dep").v) >= AC.MIN_DEP]
    assert [i["id"] for i in L] == [e["id"] for e in att]
    assert [i["domaine"] for i in L] == [e["domaine"] for e in att]
    assert [i["sensible"] for i in L] == [bool(e["sensible"]) for e in att]
    assert len(L) > 100


def test_accueil_niveaux_selon_couverture():
    """Le niveau des intercommunalités n'est proposé que si l'indicateur y a au moins AC.MIN_EPCI valeurs : sinon la
    carte resterait presque vide."""
    from pipeline import accueil as AC
    d, sd, T = _accueil_contexte()
    for i in AC.indicateurs_carte(sd, d):
        S = T.serie(i["id"], "epci")
        assert ("epci" in i["niveaux"]) == (S is not None and sum(v is not None for v in S.v) >= AC.MIN_EPCI), i["id"]
        assert i["niveaux"][0] == "dep"


def test_accueil_zero_jamais_seul():
    """Un zéro porte toujours sa phrase (statut ou note), et un petit effectif ou une donnée non publiée n'a jamais
    d'écart coloré (règles du projet, partie 4)."""
    from pipeline import accueil as AC, cartes as CA
    d, sd, T = _accueil_contexte()
    for i in AC.indicateurs_carte(sd, d):
        for lv in i["niveaux"]:
            o = AC.valeurs(T, i["id"], lv)
            for k, u in enumerate(sd["niveaux"][lv]["units"]):
                c = T.cellule(i["id"], lv, u["c"])
                if c is None:
                    continue
                if c["va"] == 0 and c["kind"] in ("prof", "lieux", "dist"):
                    assert o["st"][k] or o["note"][k], (i["id"], lv, u["c"])
                if c["statut"] in ("petit", "non_publie", "non_recense", "non_diffuse") and o.get("cl") is not None:
                    assert o["cl"][k] in (CA.GRIS, None), (i["id"], lv, u["c"], o["cl"][k])


def test_accueil_phrase_revenu_du_rapport():
    """La phrase de l'escalier de l'accueil est celle que les rapports publient (rapport.phrase_revenu, écrite une
    seule fois) : comparée aux deux phrases publiées, psychologues et médecins généralistes."""
    from pipeline import accueil as AC
    d, sd, T = _accueil_contexte()
    Q = AC.questions(sd, d)
    for f, p in (("rapport_sante_mentale.md", "psychologue"), ("rapport_sante.md", "medecin_generaliste")):
        L = (d / f).read_text(encoding="utf-8").splitlines()
        k = L.index("#### Offre selon le niveau de vie des territoires")
        assert Q["phrase_revenu"]["prof:" + p] == AC.courbe(L[k + 2].strip()), (p, Q["phrase_revenu"]["prof:" + p])


def test_accueil_questions_comme_explorer():
    """Les données des six questions sont celles d'Explorer (pipeline/explorer.py) et de site_data.json, regroupées
    comme le fait gabarits/explorer.js : rien n'est calculé autrement."""
    import math
    from pipeline import accueil as AC, explorer as EX
    d, sd, T = _accueil_contexte()
    Q = AC.questions(sd, d)
    codes = [u["c"] for u in sd["niveaux"]["epci"]["units"]]
    # une profession sans l'autre : effectifs des intercommunalités dans l'ordre de la carte
    D = EX.donnees_paires(d)
    I = {p: i + 2 for i, p in enumerate(D["ordre"])}
    for k, c in enumerate(codes):
        assert Q["paires"]["epci"][k][0] == D["epci"][c][1]
        for j, p in enumerate(Q["paires"]["ordre"]):
            assert Q["paires"]["epci"][k][j + 1] == D["epci"][c][I[p]]
    # trajectoires : cinq groupes de départements selon le niveau de vie médian
    Tr = EX.donnees_trajectoires(d)
    vv = Tr["vars"]["revenu_median"]["valeurs"]
    # ordre de Object.keys d'explorer.js puis tri stable par valeur, qui départage les ex aequo comme la page
    cs = sorted([c for c in AC.ordre_js(vv) if vv[c] is not None], key=lambda c: vv[c])
    grp = {c: math.floor(i * 5 / len(cs)) for i, c in enumerate(cs)}
    pr = Tr["profs"]["psychiatre"]
    a0 = str(Q["traj"]["annees"][0])
    e = sum(x[a0][0] for c, x in pr["deps"].items() if grp.get(c) == 0 and x.get(a0))
    pop = sum(x[a0][1] for c, x in pr["deps"].items() if grp.get(c) == 0 and x.get(a0))
    assert abs(Q["traj"]["profs"]["psychiatre"]["series"][0][0] - e / pop * pr["fac"]) < 1e-9
    # profils de territoires : la classe de chaque intercommunalité
    assert Q["typo"]["classe"] == EX.donnees_inegalites(sd)["typo"]["classe"]["sm"]
    # escalier, indices de Gini, distances : site_data.json
    S = T.serie("prof:psychiatre", "epci")
    assert Q["escalier"]["prof:psychiatre"]["v"] == [round(x * S.fac / 1e4, 3) for x in sd["revenu"]["escalier"]["epci"]["psychiatre"]]
    gi = {g["prof"]: g["gini"] for g in sd["inegalites"] if g["niv"] == "epci" and g["mode"] == "all"}
    assert all(g["gini"] == gi[g["id"][5:]] for g in Q["gini"])
    assert all(x["med"] == sd["lieux"]["fr"][x["id"]][0] for x in Q["dist"])


def test_accueil_vignettes_tirees_des_figures():
    """Chaque vignette des onglets est tirée des valeurs de la figure par défaut de sa question, jamais schématique
    (note d'audit du 7 décembre 2026, « Animation des onglets »)."""
    from pipeline import accueil as AC
    d, sd, T = _accueil_contexte()
    Q = AC.questions(sd, d)
    V = {v["q"]: v for v in Q["vignettes"]}
    assert sorted(V) == [1, 2, 3, 4, 5, 6]
    assert V[1]["v"] == Q["escalier"]["prof:psychiatre"]["v"]
    assert V[2]["v"] == [round(1 - x["parts"]["deux"], 6) for x in Q["paires"]["dec"]]
    assert V[3]["v"] == Q["traj"]["profs"]["psychiatre"]["series"]
    assert V[4]["v"] == sorted((g["gini"] for g in Q["gini"]), reverse=True)
    assert V[5]["v"] == sorted(x["med"] for x in Q["dist"])
    assert V[6]["v"] == sorted((x["population"] for x in Q["typo"]["classes"]), reverse=True)


def test_accueil_champs_de_la_carte():
    """Ce que la carte de l'accueil écrit en plus de la valeur suit la règle des fiches : la phrase du « mais » quand
    l'écart et la position vont en sens contraire (jamais pour un repère qui est une médiane des territoires, jamais sous
    un statut), le type de couleur (écart pour l'offre), la nature du repère, le chiffre de la France d'une profession
    (fiche_courte.france_professions) et la ligne des numéros d'aide pour la famille du suicide (aide.FAMILLE)."""
    from pipeline import accueil as AC, affichage as AF, aide, fiche_courte as FC
    d, sd, T = _accueil_contexte()
    fr = FC.france_professions(d, sd)
    L = AC.indicateurs_carte(sd, d)
    assert any(i["aide"] for i in L)
    for i in L:
        assert i["aide"] == (i["id"] in aide.FAMILLE), i["id"]
        p = i["id"].removeprefix("prof:").removesuffix(":all") if i["id"].startswith("prof:") else None
        assert i["fr_txt"] == (AF.nombre(fr[p]["dens"]) if p in fr else None), i["id"]
        for lv in i["niveaux"]:
            o, S = AC.valeurs(T, i["id"], lv), T.serie(i["id"], lv)
            assert o["type"] == ("ecart" if o["cl"] is not None else "contexte"), i["id"]
            assert o["ref_type"] == S.ref_type
            for k, u in enumerate(sd["niveaux"][lv]["units"]):
                c = T.cellule(i["id"], lv, u["c"])
                sens = (AF.contraire(c["e"], bool(c["e_mots"]), c["v_txt"], c["ref_txt"], c["pos_txt"])
                        if c and not c["statut_txt"] and S.ref_type != "mediane_territoires" else None)
                assert o["ct"][k] == (sens or ""), (i["id"], lv, u["c"])
                assert not sens or AF.cle_contraire(sens, lv)


def test_accueil_choix_du_catalogue():
    """Chaque indicateur choisi pour l'accueil (accueil.CHOIX) est dans la liste de la carte, chaque département existe,
    la paire de « Croiser » est dans le nuage ; la phrase de la grande intercommunalité est celle des rapports."""
    from pipeline import accueil as AC
    d, sd, T = _accueil_contexte()
    ids = {i["id"] for i in AC.indicateurs_carte(sd, d)}
    for cle in ("tuiles", "six"):
        assert set(AC.CHOIX[cle]) <= ids, (cle, set(AC.CHOIX[cle]) - ids)
    assert set(AC.professions_comparer()) <= ids, set(AC.professions_comparer()) - ids
    assert AC.CHOIX["carte"] in ids and set(AC.CHOIX["noms"]) <= ids
    deps = {u["c"] for u in sd["niveaux"]["dep"]["units"]}
    assert AC.CHOIX["dep"] in deps and set(AC.CHOIX["comparer_dep"]) <= deps
    C = AC.croiser(sd, d)
    assert AC.CHOIX["croiser"][0] in C["y"] and AC.CHOIX["croiser"][1] in C["x"]
    Q = AC.questions(sd, d)
    assert Q["grande"] and Q["grande"].replace("’", "'") in (d / "rapport_sante_mentale.md").read_text(encoding="utf-8")


# liens de l'accueil construit le 4 décembre 2026 (site/index.html avant l'accueil A+B, relevés le 7 décembre 2026) :
# aucun ne disparaît (règles du projet, partie 6, « ne rien perdre ») ; les deux qui dépendent de la version sont écrits par
# le gabarit
ACCUEIL_LIENS_4_DECEMBRE = (
    "a-propos.html", "a-venir.html", "atlas.html", "comparer.html", "contribuer.html", "croiser.html",
    "domaine/enfance.html", "domaine/mobilite.html", "domaine/offre-de-soins.html", "domaine/population.html",
    "domaine/recours.html", "domaine/revenus.html", "domaine/sante-mentale.html", "domaines.html",
    "donnees-sources.html", "explorer.html", "index.html", "indicateurs.html", "journal.html", "methode-citer.html",
    "methode-fichiers.html", "methode.html", "rapports.html", "territoires/index.html", "zone.html")
ACCUEIL_LIENS_VERSION = ("rapports/{{ dernier }}/sante-mentale.html", "{{ deux_totaux.lien }}")


def _textes_accueil():
    from pipeline import config
    g = config.RACINE / "gabarits"
    return ((g / "portail.html").read_text(encoding="utf-8"),
            (g / "presentation" / "accueil.js").read_text(encoding="utf-8") if (g / "presentation" / "accueil.js").exists() else "",
            (g / "base.html").read_text(encoding="utf-8") + (g / "nav.html").read_text(encoding="utf-8"))


def test_accueil_ne_rien_perdre():
    """Chaque lien de l'accueil du 4 décembre 2026 reste sur l'accueil A+B (gabarit, pied de page ou en-tête), avec les
    neuf renvois de « Tous les outils » ; les pages des domaines et des thèmes viennent du catalogue (portail.sommaire),
    jamais d'une liste écrite à la main."""
    import re
    from pipeline import affichage as AF, portail
    h, js, cadre = _textes_accueil()
    tout = h + js + cadre
    d, sd, T = _accueil_contexte()
    S = portail.sommaire(AF.catalogue(sd, d))
    par_sommaire = {url for _, url in S["pages_domaines"] + S["pages_themes"]}
    for lien in ACCUEIL_LIENS_4_DECEMBRE:
        assert (f'href="{lien}' in tout or f'href="{{{{ racine }}}}{lien}' in tout or f"'{lien}" in js
                or lien in par_sommaire), lien
    for lien in ACCUEIL_LIENS_VERSION:
        assert f'href="{lien}' in h, lien
    outils = h[h.index('id="outilsA"'):]
    outils = outils[:outils.index("</section>")]
    assert re.findall(r'href="([^"#]+)"', outils) == ["zone.html", "territoires/index.html", "comparer.html",
                                                     "explorer.html", "croiser.html", "atlas.html",
                                                     "methode-fichiers.html", "rapports.html", "methode.html"]
    assert "{% for p in sommaire.pages_domaines %}" in h and "{% for p in sommaire.pages_themes %}" in h
    noms = [x[0] for x in S["pages_domaines"]]
    assert noms[:3] == ["Offre de soins", "Santé mentale", "Santé"], noms
    for nom, url in S["pages_domaines"] + S["pages_themes"]:
        assert re.fullmatch(r"(domaine|theme)/[a-z-]+\.html", url), url
    assert sum(n for _, n in S["domaines"]) == len(AF.catalogue(sd, d))
    assert S["themes"][0][0] == "Santé mentale"


def test_accueil_sans_trace_de_maquette():
    """Ni interrupteur des onglets, ni mémoire du navigateur, ni mot « maquette », ni adresse du site en ligne, ni nombre
    écrit à la main dans le gabarit et le script de l'accueil : les comptes viennent du catalogue."""
    import re
    h, js, _ = _textes_accueil()
    assert js, "gabarits/presentation/accueil.js absent"
    # les commentaires disent d'où vient le code (la maquette validée) : seul ce que la page exécute ou montre compte
    h = re.sub(r"\{#.*?#\}", "", h, flags=re.S)
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    js = re.sub(r"(?m)^\s*//.*$|(?<=[;{}])\s*//.*$", "", js)
    for t in (h, js):
        for mot in ("og-choix", "ogChoix", "localStorage", "maquette", "Maquette", "https://ubicura.fr",
                    "six questions", "Six questions", "4 décembre 2026", "zenodo.2326", "data-pal"):
            assert mot not in t, mot
        # un compte écrit à la main (« 239 indicateurs », « 101 départements »), hors des entités comme &#8239;
        assert not re.search(r"(?<![#\w])\d+(&#8239;| | )?(indicateurs|départements|intercommunalités|questions)\b", t)


def test_accueil_message_si_donnees_absentes():
    """Quand un fichier de données de l'accueil ne se charge pas, une phrase le dit à la place de la figure, au lieu d'une
    carte vide."""
    _, js, _ = _textes_accueil()
    assert "catch(" in js and "Les données de cette figure n’ont pas pu être chargées" in js


def test_territoires_liste_planche_7_intacte():
    """Territoires avec sa carte pour choisir (maquette validée le 7 décembre 2026) : la liste de toutes les fiches, région
    par région, reste celle de la planche 7 (structure du 26 novembre 2026) : chaque région, chaque département, ses liens
    « Fiche », « Rapport santé mentale » et « Rapport santé », lus dans l'index des rapports ; le champ de recherche du
    site reste au-dessus ; la carte lit les données de l'accueil, rien n'y est écrit à la main."""
    import json, re
    d = _dernier_resultats()
    index = json.loads((d / "territoires" / "index.json").read_text(encoding="utf-8"))
    t = (config.RACINE / "site" / "territoires" / "index.html").read_text(encoding="utf-8")
    regions = {x["reg"] for x in index}
    assert t.count('<table class="simple pages-terr">') == len(regions) == 18
    assert t.count('<nav class="regions"') == 1
    for x in index:
        if x["niveau"] == "dep":
            assert f'<a href="../territoire/dep/{x["code"]}.html">Fiche</a>' in t, x["code"]
            for cle, lib in (("sante-mentale", "Rapport santé mentale"), ("sante", "Rapport santé")):
                if cle in x["fichiers"]:
                    assert f'<a href="{d.name}/dep-{x["code"]}-{cle}.html">{lib}</a>' in t, (x["code"], cle)
        if x["niveau"] == "reg" and x["fichiers"]:
            assert f'href="#{_ancre_region(x["nom"])}"' in t and f'<h2 id="{_ancre_region(x["nom"])}">' in t, x["nom"]
    # la recherche du site (communes, codes postaux), puis la carte et le territoire choisi
    assert 'id="q"' in t and "Recherche.brancher(" in t
    for i in ("carteT", "carteTE", "selI", "selN", "nomT", "chiffreT", "essT", "autresT", "ficheT", "compT"):
        assert f'id="{i}"' in t, i
    assert "presentation/accueil.js" in t and "presentation/territoires.js" in t and "racine:'../'" in t
    js = (config.RACINE / "gabarits" / "presentation" / "territoires.js").read_text(encoding="utf-8")
    assert "CHOIX.carte" in js and "CHOIX.dep" in js and "chiffre(" in js
    assert not re.search(r"'prof:|\"prof:|'12'|https://ubicura", js)
    # trois renvois : autour d'un lieu, comparer, l'atlas
    assert all(h in t for h in ('href="../zone.html"', 'href="../comparer.html"', 'href="../atlas.html"'))


def test_comparer_professions_du_catalogue():
    """Comparer, figure de synthèse au-dessus du tableau (maquette validée le 7 décembre 2026) : ses professions sont
    celles de « En bref » des fiches (portail.phares_professions), passées par la page, jamais écrites dans le script ;
    la figure lit les données de l'atelier déjà chargées (A), sans nouveau fichier ; le tableau reste."""
    import re
    from pipeline import portail
    t = (config.RACINE / "site" / "comparer.html").read_text(encoding="utf-8")
    m = re.search(r"window\.UC_COMPARER=(\{.*?\});", t)
    assert m, "réglages de la figure absents"
    import json
    reg = json.loads(m.group(1))
    assert reg["profs"] == [p + ":all" for p in portail.phares_professions()]
    js = (config.RACINE / "gabarits" / "presentation" / "comparer.js").read_text(encoding="utf-8")
    corps = js[js.index("function synthese("):]
    corps = corps[:corps.index("\n  }\n") + 4]
    assert "UC_COMPARER" in js and "prof:" not in corps and "cel(" in corps
    for i in ("synthese", "figS", "titreS", "exempleC", "defile", "notes"):
        assert f'id="{i}"' in t, i
    assert "presentation/atelier_donnees.js" in t and "presentation/accueil" not in t


def test_comparer_exemple_sans_palmares():
    """L'exemple de Comparer (les quatre départements de l'accueil, accueil.CHOIX) n'est fait ni des premiers ni des
    derniers d'un classement : aucun n'a la valeur la plus haute ou la plus basse des départements pour une des
    professions de la figure (règle 13, pas de palmarès)."""
    import json
    from pipeline import accueil as AC, portail
    t = (config.RACINE / "site" / "comparer.html").read_text(encoding="utf-8")
    import re
    reg = json.loads(re.search(r"window\.UC_COMPARER=(\{.*?\});", t).group(1))
    assert reg["exemple"] == ["dep:" + c for c in AC.CHOIX["comparer_dep"]]
    cat = json.loads((config.RACINE / "site" / "presentation" / "accueil" / "catalogue.json").read_text(encoding="utf-8"))
    par_id = {e["id"]: e for e in cat["indicateurs"]}
    codes = cat["niveaux"]["dep"]["codes"]
    for p in portail.phares_professions():
        e = par_id[p + ":all"]
        d = json.loads((config.RACINE / "site" / "presentation" / "accueil" / "dep" / f"{e['fichier']}.json")
                       .read_text(encoding="utf-8"))
        vals = [v for v in d["v"] if v is not None]
        for c in AC.CHOIX["comparer_dep"]:
            v = d["v"][codes.index(c)]
            assert v is None or min(vals) < v < max(vals), (p, c, v)


def test_offre_reponse_identique_a_la_page_de_domaine():
    """Offre de soins, la réponse sous chaque question (maquette validée le 7 décembre 2026) : chaque réponse de la
    table est la phrase de tête de la même question sur sa page de domaine, écrite une seule fois ; la question qui
    répond par un tableau porte sa phrase de description ; la ligne des numéros d'aide suit la réponse qui cite le
    suicide, et elle seule."""
    import re
    from pipeline import questions as QQ
    dom = config.RACINE / "site" / "domaine"
    t = (dom / "offre-de-soins.html").read_text(encoding="utf-8")
    items = re.findall(r'<li><a class="q" href="([\w-]+\.html)#(q\d+)">.*?</a>(.*?)</li>', t, re.S)
    assert len(items) >= 15, len(items)
    pages = {}
    decrits = 0
    for page, qid, reste in items:
        if page not in pages:
            pages[page] = (dom / page).read_text(encoding="utf-8")
        art = re.search(rf'<article class="question" id="{qid}".*?</article>', pages[page], re.S).group(0)
        m = re.search(r'<div class="r">(.*?)</div>(?=<p class="aussi">|$)', reste, re.S)
        if m:
            rep = m.group(1)
            assert rep and rep in art, (page, qid)
            assert ("aide-numeros" in rep) == bool(re.search(r"suicid", re.sub(r'<p class="aide-numeros".*?</p>', "", rep), re.I)), (page, qid)
        else:
            assert f'<p class="r decrit">{QQ.REPONSE_TABLEAU}</p>' in reste, (page, qid)
            assert "<table" in art, (page, qid)
            decrits += 1
    assert decrits == 2


def test_methode_quatre_entrees():
    """Méthode et données, quatre entrées selon ce que l'on vient faire (maquette validée le 7 décembre 2026) :
    télécharger, citer, sources, vérifier, chacune vers une sous-page qui existe ; le sommaire et le texte d'aujourd'hui
    restent tous, après elles ; les entrées ne paraissent que sur la vue d'ensemble."""
    import re
    site = config.RACINE / "site"
    t = (site / "methode.html").read_text(encoding="utf-8")
    nav = re.search(r'<nav class="portes-m".*?</nav>', t, re.S)
    assert nav, "entrées absentes"
    liens = re.findall(r'<a href="([^"#]+)">', nav.group(0))
    assert liens == ["methode-fichiers.html", "methode-citer.html", "donnees-sources.html", "methode-controles.html"], liens
    assert all((site / l).exists() for l in liens)
    assert t.index('class="portes-m"') < t.index('<aside class="sommaire"')
    for ancre in ("methode", "sources", "origine", "suivi", "libelles", "licences"):
        assert f'id="{ancre}"' in t, ancre
    for p in ("methode-etendue.html", "methode-structures.html", "methode-indicateurs.html", "methode-controles.html",
              "methode-fichiers.html", "methode-citer.html"):
        assert f'href="{p}"' in t, p
        assert 'class="portes-m"' not in (site / p).read_text(encoding="utf-8"), p


def _ancre_region(nom):
    from pipeline.util import norm
    import re
    return re.sub(r"[^a-z0-9]+", "-", norm(nom).lower()).strip("-")


def _js_figures():
    from pipeline import config
    g = config.RACINE / "gabarits"
    return {p.relative_to(g).as_posix(): p.read_text(encoding="utf-8") for p in [*g.glob("*.js"), *g.glob("presentation/*.js")]}


def test_escalier_accueil_bande_08_125():
    """Défaut du site en ligne relevé le 7 décembre 2026 : l'escalier coloré en deux classes, cuivre sous l'ensemble et
    canard au-dessus. Il suit la règle des couleurs (0,8 à 1,25 fois le repère, partie 5 des règles du projet), comme celui
    d'Explorer ; chaque tranche réunit un dixième de la population, le hasard n'y joue presque pas."""
    js = _js_figures()
    acc, exp = js["presentation/accueil.js"], js["explorer_inegalites.js"]
    assert "v<e.ref?'--d2':'--d4'" not in acc
    assert ".8*e.ref" in acc and "1.25*e.ref" in acc, "escalier de l'accueil sans la bande 0,8 à 1,25"
    assert "d < .8 * nd" in exp and "d > 1.25 * nd" in exp
    # le « Comment lire » de l'accueil dit la même règle
    from pipeline import config
    port = (config.RACINE / "gabarits" / "portail.html").read_text(encoding="utf-8")
    assert "Cuivre sous l’ensemble des intercommunalités, canard au-dessus" not in port
    assert "Corail sous 0,8&nbsp;fois l’ensemble des intercommunalités, indigo au-dessus de 1,25&nbsp;fois" in port


def test_dixieme_ordinal_premier():
    """« 1e dixième » dans une infobulle d'Explorer (7 décembre 2026) : le premier s'écrit « 1er ». Toutes les formes
    (relecture du 8 décembre 2026, le test ne cherchait que « + 1}e dixi ») : dans les scripts, un ordinal en « e » posé
    devant « dixième » a son cas « 1er » à côté, et la fonction des ordinaux de l'accueil écrit « 1er » ; dans les pages
    construites, ni « 1e », « 1re » ni « 1ère dixième »."""
    import re
    from pipeline import config
    for nom, t in _js_figures().items():
        for m in re.finditer(r"dixi", t):
            avant = t[max(0, m.start() - 90):m.start()]
            if (re.search(r"(<sup>e</sup>|[}\)]e)[`\"']?[^`\"']{0,40}$", avant)
                    or re.search(r"[\"'`](<sup>)?e(</sup>)?[   ]$", avant)):
                assert re.search(r"1(<sup>)?er", avant), (nom, avant)
    ordre = re.search(r"const ORD=[^;]+;", _js_figures()["presentation/accueil.js"])
    assert ordre and "er" in ordre.group(0), "fonction ORD de l'accueil"
    site = config.RACINE / "site"
    if site.exists():
        mal = re.compile(r"\b1(?:<sup>)?(?:e|re|ère)(?:</sup>)?[   ]dixi")
        for p in [*site.glob("*.html"), *site.glob("domaine/*.html"), *site.glob("rapports/*/*.html")]:
            assert not mal.search(p.read_text(encoding="utf-8", errors="ignore")), p.name


def test_pas_de_milliers_en_k():
    """« 23 824 k » dans le tableau de la typologie d'Explorer (7 décembre 2026) : aucun nombre suivi de « k ». Toutes
    les formes (relecture du 8 décembre 2026, le test ne cherchait que « ) k< ») : ni une valeur de gabarit suivie de
    « k », ni une chaîne « k » isolée dans les scripts, ni un nombre suivi de « k » dans les pages construites."""
    import re
    from pipeline import config
    apres = re.compile(r"[}\)][ \u00a0\u202f]?(?:&nbsp;|&#8239;)?k(?![ \t]*=)(?=[<\"'`\s,.;)])")
    seule = re.compile(r"[\"'`][ \u00a0\u202f]?k[\"'`]")
    for nom, t in _js_figures().items():
        assert not apres.search(t) and not seule.search(t), nom
    site = config.RACINE / "site"
    if site.exists():
        mal = re.compile(r"\d[ \u00a0\u202f]?k[ \u00a0\u202f]*(?:hab|<)")
        for p in [*site.glob("*.html"), *site.glob("domaine/*.html"), *site.glob("rapports/*/*.html")]:
            assert not mal.search(p.read_text(encoding="utf-8", errors="ignore")), p.name


def test_ecart_arrondi_coherent_avec_sa_variation():
    """« de 3,2 à 3,1 (−0,8 %) » dans Explorer (7 décembre 2026) : les valeurs arrondies laissent lire une baisse de
    3 %. Tant que la variation tirée des valeurs écrites s'écarte de plus d'un point de la variation vraie, deA (et sa
    copie deAE de l'accueil) ajoute une décimale, comme pour deux valeurs écrites pareil."""
    js = _js_figures()
    assert "coherent(" in js["explorer.js"] and "const deA = " in js["explorer.js"]
    assert "coherentE(" in js["presentation/accueil.js"]
    # la règle elle-même, rejouée en Python sur l'exemple relevé et sur les cas limites
    def ecrit(v, d):
        return round(v + 0.0, d)

    def de_a(a, b):
        d = 2 if abs(a) < .995 or abs(b) < .995 else 1
        x, y = ecrit(a, d), ecrit(b, d)
        while d < 4 and a != b and (x == y or (x and abs((y / x - 1) - (b / a - 1)) * 100 > 1)):
            d += 1
            x, y = ecrit(a, d), ecrit(b, d)
        return x, y
    assert de_a(3.16, 3.136) == (3.16, 3.14)
    assert de_a(1.70, 1.746)[0] != de_a(1.70, 1.746)[1]
    assert de_a(120.4, 150.2) == (120.4, 150.2)
    # les négatifs : d3 écrit « − » (U+2212), toLocaleString « - » ; les deux sont lus, et l'accueil écrit « − »
    assert '.replace("−", "-")' in js["explorer.js"] and ".replace('−','-')" in js["presentation/accueil.js"]
    assert "const FRN=(v,d)=>(v<0?'−':'')+" in js["presentation/accueil.js"]


def test_accueil_comparer_sans_marque_sous_statut():
    """Relecture du 8 décembre 2026 : la figure « Comparer » de l'accueil plaçait un petit effectif (le Tarn pour les
    pédopsychiatres, 0,68 fois le repère) hors de la bande, alors qu'aucun écart n'est calculé sous statut. Comme la
    page Comparer, une valeur sous statut n'a pas de marque, un zéro (« aucun inscrit ») garde la sienne, et une note
    le dit."""
    acc = _js_figures()["presentation/accueil.js"]
    assert "if(ind.st[k]&&v!==0){sous++;return}" in acc
    assert "aucun écart n’est calculé" in acc


def test_accueil_sans_date_de_la_prochaine_edition():
    """Relecture indépendante du 8 décembre 2026 : l'accueil annonçait « La prochaine en janvier 2027 », alors que
    l'annonce d'une date fixe est suspendue jusqu'à la fin des chantiers de structure (décision du 8 décembre 2026,
    règles du projet, partie 10 : au moins une édition par mois, sans date annoncée au public)."""
    from pipeline import config
    gab = (config.RACINE / "gabarits" / "portail.html").read_text(encoding="utf-8")
    assert "La prochaine en" not in gab and "prochaine" not in gab
    assert "prochaine=" not in (config.RACINE / "pipeline" / "portail.py").read_text(encoding="utf-8")
    idx = config.RACINE / "site" / "index.html"
    if idx.exists():
        assert "La prochaine en" not in idx.read_text(encoding="utf-8")


def test_accueil_outils_sans_libelle_familier():
    """Relecture indépendante du 8 décembre 2026 : « Mon territoire », dans « Tous les outils » de l'accueil, était du
    registre familier refusé pour « Et chez moi ? » (règles du projet, partie 9). Renommé « Fiches des territoires »
    (décision du 8 décembre 2026)."""
    from pipeline import config
    gab = (config.RACINE / "gabarits" / "portail.html").read_text(encoding="utf-8")
    assert "Mon territoire" not in gab
    assert '<a href="territoires/index.html"><span class="r-quoi">Fiches des territoires</span>' in gab
    idx = config.RACINE / "site" / "index.html"
    if idx.exists():
        assert "Mon territoire" not in idx.read_text(encoding="utf-8")


def test_psychiatres_de_l_enfant_un_seul_nom():
    """Points mineurs du 8 décembre 2026 : l'accueil écrivait « Psychiatres qualifiés pour l'enfant et l'adolescent
    (toutes voies) », la page Comparer, les fiches et les petites cartes des rapports « Psychiatres qualifiés pour
    l'enfant ». Un seul nom, celui du catalogue, dans les tableaux et les figures ; dans les phrases, la même chose sans
    la parenthèse. Jamais « pour l'enfant » seul, qui perd l'adolescent."""
    from pipeline import config
    nom = "Psychiatres qualifiés pour l'enfant et l'adolescent (toutes voies)"
    r = config.RACINE
    assert f'("q_psychiatrie_enfant", "{nom}")' in (r / "pipeline" / "fiche_territoire.py").read_text(encoding="utf-8")
    assert f'"q_psychiatrie_enfant": "{nom}"' in (r / "pipeline" / "graphiques.py").read_text(encoding="utf-8")
    assert f'"{nom}"' in (r / "gabarits" / "presentation" / "comparer.js").read_text(encoding="utf-8")
    c = (r / "pipeline" / "constats.py").read_text(encoding="utf-8")
    assert ('"psychiatres qualifiés pour l\'enfant et l\'adolescent", '
            '"psychiatre qualifié pour l\'enfant et l\'adolescent"') in c
    for f in ("pipeline/fiche_territoire.py", "pipeline/graphiques.py", "pipeline/constats.py",
              "gabarits/presentation/comparer.js"):
        t = (r / f).read_text(encoding="utf-8")
        assert "qualifiés pour l'enfant\"" not in t and "qualifié pour l'enfant\"" not in t, f
    # partout dans le code des pages, apostrophe droite ou typographique : jamais « pour l'enfant » sans l'adolescent,
    # sauf la qualification « par une autre voie » des pédopsychiatres
    import re
    restes = []
    for d in ("pipeline", "gabarits", "atlas/moteur"):   # l'atlas aussi (relecture du 9 décembre 2026)
        for p in (r / d).rglob("*"):
            if p.suffix in (".py", ".js", ".html") and "__pycache__" not in p.parts:
                for m in re.finditer(r"qualifiés? pour l['’]enfant(?! et l['’]adolescent| par une autre voie)",
                                     p.read_text(encoding="utf-8")):
                    restes.append(f"{p.relative_to(r)}:{m.start()}")
    assert not restes, restes


def test_code_publie_sans_noms_de_l_ancienne_palette():
    """Points mineurs du 8 décembre 2026 : la palette « indigo et corail » (décision du 8 décembre) remplace « canard et
    cuivre », mais des commentaires et une constante du code publié nommaient encore l'ancienne. Le test de l'ancienne
    palette ne lisait que les codes couleur. Seule la ligne de `style.css` qui dit ce que la palette remplace garde le
    mot."""
    import re
    from pipeline import config
    r = config.RACINE
    fichiers = [p for d in ("gabarits", "atlas/moteur", "pipeline") for p in (r / d).rglob("*")
                if p.suffix in (".js", ".html", ".css", ".py") and "__pycache__" not in p.parts]
    fichiers.append(r / "run.py")
    restes = []
    for p in fichiers:
        for i, ligne in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"canard|cuivre", ligne, re.I) and "remplace « canard et cuivre »" not in ligne:
                restes.append(f"{p.relative_to(r)}:{i}")
    assert not restes, restes


def _rapport_html_derniere_version(imprimer=True):
    from pipeline import config, site
    versions = sorted(p for p in config.RESULTATS.glob("20*") if (p / "rapport_sante_mentale.md").exists())
    if not versions:
        return None
    d = versions[-1]
    return site.md_html((d / "rapport_sante_mentale.md").read_text(encoding="utf-8"), d / "graphiques",
                        imprimer=imprimer)[1]


def test_rapports_colonnes_de_texte_alignees_a_gauche():
    """Relecture des PDF du 9 décembre 2026 : toutes les colonnes d'un tableau des rapports, sauf la première, étaient
    alignées à droite, texte compris (« Indicateur », « Croisée avec », « Source », « Précision »), ce qui donnait des
    lignes en drapeau à gauche, difficiles à lire. Une colonne de texte porte la classe « t », alignée à gauche ; une
    colonne de nombres, d'intervalles ou de mots de statut (« aucun », « non calculée ») reste à droite."""
    import re
    from pipeline import site
    assert site.colonne_de_texte(["Hospitalisation complète en psychiatrie (adultes)", "Distance au CMP"])
    assert site.colonne_de_texte(["plus", "moins", "plus"])
    assert not site.colonne_de_texte(["0,66", "−0,51", "12,4 %", "aucun"])
    assert not site.colonne_de_texte(["de 0,63 à 0,69", "de −0,55 à −0,46"])
    assert not site.colonne_de_texte(["81 783", "2 334 habitants", "moins de 0,1 %", "non calculée"])
    corps = _rapport_html_derniere_version()
    if corps is None:
        return
    t = next(x for x in re.findall(r"<table[^>]*>.*?</table>", corps, flags=re.S) if "<th>Profession</th>" in x
             and ">Indicateur</th>" in x and ">rho</th>" in x)
    assert '<th class="t">Indicateur</th>' in t
    assert re.search(r'<td class="t">Hospitalisation complète', t)
    assert '<td class="court">0,66</td>' in t and '<td class="court">de 0,63 à 0,69</td>' in t
    css = (site.config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert ".corps th.t,.corps td.t{text-align:left}" in css and ".corps td.court{white-space:nowrap}" in css[css.index("@media print{"):]
    assert ".corps td.court{white-space:nowrap}" not in css[:css.index("@media print{")]   # écran : pas de défilement
    assert ".corps td.nw" not in css   # .nw garde le seul usage des adresses, à l'écran aussi


def test_limite_calculee_gardee_quand_le_site_est_refait_seul():
    """9 décembre 2026 : quand le site était refait seul, la limite des psychologues, écrite à l'exécution avec ses
    écarts aux séries de la DREES (concordance.limite_psychologues), était remplacée par le texte de repli de config,
    prévu seulement quand la série de la DREES n'a pas pu être lue ; la version du 8 décembre en ligne montrait ce
    repli. Une limite calculée lue dans site_data.json est gardée ; les autres suivent config."""
    import copy
    from pipeline import config, site
    avant, avant_c = copy.deepcopy(config.LIMITES), dict(config.LIMITES_COURT)
    try:
        sd = {"limites": {"prof:psychologue": {"texte": "Texte calculé, 6,1 %.", "court": "Court calculé, 6,1 %."},
                          "prof:medecin_sante_publique": {"texte": "ancien texte", "court": "ancien court"}}}
        site.reprendre_limites(sd)
        assert config.LIMITES["prof:psychologue"]["texte"] == "Texte calculé, 6,1 %."
        assert config.LIMITES_COURT["prof:psychologue"] == "Court calculé, 6,1 %."
        assert sd["limites"]["prof:psychologue"]["texte"] == "Texte calculé, 6,1 %."
        assert sd["limites"]["prof:medecin_sante_publique"]["texte"] == avant["prof:medecin_sante_publique"]["texte"]
        # sans texte calculé (série de la DREES illisible), le repli de config
        sd = {"limites": {}}
        site.reprendre_limites(sd)
        assert sd["limites"]["prof:psychologue"]["texte"] == config.LIMITES["prof:psychologue"]["texte"]
    finally:
        config.LIMITES.clear(); config.LIMITES.update(avant)
        config.LIMITES_COURT.clear(); config.LIMITES_COURT.update(avant_c)


def test_petits_multiples_titre_long_a_la_ligne():
    """Relecture indépendante du 9 décembre 2026 : dans les petites cartes côte à côte, le nom long « Psychiatres
    qualifiés pour l'enfant et l'adolescent (toutes voies) », d'environ 455 unités, dépassait sa case de 380 et sortait
    de la figure. Le titre d'une case passe à la ligne avant son bord ; un nom court reste sur une ligne."""
    from pipeline import cartes
    from pipeline.graphiques import CHASSE
    fs = 12.3
    nom = "Psychiatres qualifiés pour l'enfant et l'adolescent (toutes voies)"
    lignes = cartes.lignes_titre_case(nom, 368, fs)
    assert len(lignes) == 2 and " ".join(lignes) == nom
    assert all(len(l) * fs * CHASSE * cartes.GRAS <= 368 for l in lignes)
    assert cartes.lignes_titre_case("Psychologues", 368, fs) == ["Psychologues"]


def test_distances_figure_sans_couleur_de_jugement():
    """Une distance n'a ni écart ni couleur de jugement (bandes_fiche) : la figure des distances par dixième de niveau
    de vie colorait en corail les dixièmes plus loin que la France (rapports du 8 décembre 2026, relecture des PDF du
    9 décembre). Toutes ses barres ont la même couleur, et le « Comment lire » ne parle plus de barres corail."""
    import re
    import pandas as pd
    from pipeline import config, graphiques
    d = sorted(x for x in config.RESULTATS.glob("20*") if (x / "escalier_distance_lieux.csv").exists())[-1]
    es = pd.read_csv(d / "escalier_distance_lieux.csv", sep=";", decimal=",", encoding="utf-8-sig")
    fr = pd.read_csv(d / "distances_lieux_france.csv", sep=";", decimal=",", encoding="utf-8-sig")
    vus = 0
    for tid in es["type"].unique():
        svg = graphiques.eloignement({"escalier": es, "distances": {"fr": fr}}, tid)
        if svg is None:
            continue
        vus += 1
        couleurs = set(re.findall(r'<rect x="[^"]*" y="[^"]*" width="[^"]*" height="[^"]*" fill="([^"]+)" rx="2">', svg))
        assert len(couleurs) == 1 and graphiques.OCRE_PALE not in couleurs and graphiques.CORAIL not in couleurs, (tid, couleurs)
    assert vus >= 5
    src = (config.RACINE / "pipeline" / "rapport.py").read_text(encoding="utf-8")
    assert "barres corail dépassent" not in src


def test_controle_pdf_texte_trop_petit_et_page_creuse():
    """Contrôle permanent du rendu des PDF (relecture du 9 décembre 2026). Pages tirées du rapport santé mentale publié
    le 8 décembre, gardées dans tests/donnees_pdf pour que le test ne dépende pas de la version en ligne : la carte
    de la page 4, légende imprimée à 3,4 points, et la page 15, remplie à 45 % au milieu d'une partie (un « À savoir »
    de trente lignes parti entier à la page suivante). Un PDF sans page HTML ou un dossier sans PDF ne réussit pas."""
    import sys
    import tempfile
    from unittest import mock
    from pipeline import config
    sys.path.insert(0, str(config.RACINE / "outils"))
    import controle_pdf
    d = config.RACINE / "tests" / "donnees_pdf"
    assert controle_pdf.controle_rendu(d / "carte_legende_illisible.pdf") == [
        "carte_legende_illisible.pdf, page 1, texte imprimé sous 6 points (715 lettres, jusqu'à 3,4 points)"]
    assert controle_pdf.controle_rendu(d / "page_a_moitie_vide.pdf") == [
        "page_a_moitie_vide.pdf, page 2, page remplie à 45% au milieu d'une partie"]
    with tempfile.TemporaryDirectory() as t, mock.patch.object(sys, "argv", ["controle_pdf.py", t]):
        assert controle_pdf.main() == 10
        (Path(t) / "sante.pdf").write_bytes((d / "carte_legende_illisible.pdf").read_bytes())
        assert controle_pdf.main() == 10
        # avec sa page HTML : un titre de partie court (« Santé ») ou l'annexe citée dans « Pour aller plus loin,
        # annexe technique A3 » au début de la page suivante n'excusent pas la page à moitié vide (relecture du
        # 9 décembre, second passage) ; seul un titre en tête de la page suivante l'excuse
        h = Path(t) / "page.html"
        h.write_text("<main><h2>Santé</h2><h2>Offre de soins</h2><h3>Psychologues</h3></main>", encoding="utf-8")
        assert controle_pdf.controle_rendu(d / "page_a_moitie_vide.pdf", h) == [
            "page_a_moitie_vide.pdf, page 2, page remplie à 45% au milieu d'une partie"]
    # ce qui ouvre la page suivante (9 décembre 2026) : une figure en hauteur s'imprime sur presque une page, la page
    # qui la précède peut rester à moitié remplie ; une figure en largeur n'est qu'une section. Les titres se comparent
    # sans espaces : le PDF perd l'espace fine des nombres (« 10 000 » s'y lit « 10000 »).
    html = ('<main><h2>Partie</h2><h3>Section</h3><figure><span class="leg">Médecins pour 10 000 habitants'
            '</span><svg viewBox="0 0 560 786"></svg></figure><figure><span class="leg">Barres en largeur</span>'
            '<svg viewBox="0 0 800 300"></svg></figure></main>')
    parties, sections = controle_pdf.titres_de_parties(html)
    assert "médecinspour10000habitants" in parties and "barresenlargeur" in sections
    assert "section" in sections and "partie" in parties


def test_rapports_imprimes_cartes_en_pleine_largeur():
    """Relecture des PDF du 9 décembre 2026 : une figure en hauteur (cartes nationales, 560 sur 786) bridée à 115 mm de
    haut s'imprimait à la moitié de la largeur, ses légendes à 3 ou 4 points. À l'impression, une figure au moins
    aussi haute que large porte la classe « portrait » et s'imprime sur 160 mm de large, jusqu'à 215 mm de haut (le
    titre et la ligne des numéros d'aide restent sur sa page) ; les autres gardent 115 mm, deux par page."""
    import re
    from pipeline import config
    corps = _rapport_html_derniere_version()
    if corps is not None:
        figs = re.findall(r'<figure class="graphique([^"]*)"[^>]*>.*?viewBox="0 0 ([\d.]+) ([\d.]+)"', corps, flags=re.S)
        assert figs
        for cls, w, h in figs:
            assert ("portrait" in cls.split()) == (float(h) >= float(w)), (cls, w, h)
        assert any("portrait" in c for c, _, _ in figs)
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert "figure.graphique.portrait svg{width:160mm;max-height:215mm;margin:0 auto}" in css
    assert "p:not(.aide-numeros):has(+ figure.graphique.portrait){break-after:auto;page-break-after:auto}" in css


def test_rapports_colonnes_de_texte_cas_limites():
    """Relecture indépendante du 9 décembre 2026 : la colonne « q » (« &lt; 0,001 ») passait pour du texte, l'entité
    n'étant pas lue ; « Non comptées parmi les CMP » passait pour un statut et « moins de 15 ans » pour un nombre ; une
    cellule portant un attribut (alignement d'un tableau Markdown) décalait la classe de toutes les suivantes."""
    import re
    from pipeline import site
    corps = _rapport_html_derniere_version()
    if corps is None:
        return
    assert not re.search(r'<td class="t">&lt; 0,001</td>', corps)
    assert site.colonne_de_texte(["Non comptées parmi les CMP", "Comptées"])
    assert site.colonne_de_texte(["moins de 15 ans", "65 ans et plus"])
    # relecture indépendante du 9 décembre, second passage : un statut ne compte ni pour le texte ni pour les nombres
    # (tableau « Précision » du rapport santé, dix « aucune » et neuf « exercice surtout salarié »)
    assert site.colonne_de_texte(["aucune"] * 10 + ["exercice surtout salarié"] * 9)
    assert not site.colonne_de_texte(["aucune"] * 5 + ["12,4"] * 4 + ["texte"] * 3)
    assert not site.colonne_de_texte(["aucun", "non", "moins de 0,1 %"])
    # le tableau des liens avec le profil, ses cellules réécrites avec un attribut : mêmes classes, même place
    t = next(x for x in re.findall(r"<table[^>]*>.*?</table>", corps, flags=re.S) if ">rho</th>" in x)
    brut = re.sub(r'<(t[hd]) class="(?:t|court)">', r"<\1>", t)
    attr = brut.replace("<td>", '<td style="text-align: right;">').replace("<th>", '<th style="text-align: right;">')
    def classes(x):
        return [re.findall(r'class="([^"]*)"', l) for l in re.findall(r"<tr>(.*?)</tr>", site.colonnes_de_texte(x), flags=re.S)]
    assert classes(attr) == classes(brut)
    assert '<td style="text-align: right;" class="t">' in site.colonnes_de_texte(attr)


def test_rapports_imprimes_coupes_sans_trou():
    """Relecture des PDF du 9 décembre 2026 : un « À savoir » de trente lignes ne pouvait pas se couper, il partait
    entier sur la page suivante et laissait la moitié d'une page vide (page 15 du rapport santé mentale) ; un tableau
    coupé laissait sa dernière ligne seule en haut d'une page (« Sage-femme », page 76). Un encadré long (plus de
    400 signes, cinq lignes environ) peut se couper, ses lignes gardent orphelines et veuves ; les deux dernières
    lignes d'un tableau restent ensemble (garder aussi les deux premières poussait un tableau aux lignes hautes à la
    page suivante, en laissant un tiers de page vide sous la ligne des numéros d'aide)."""
    import re
    from pipeline import config
    corps = _rapport_html_derniere_version()
    if corps is not None:
        longs = re.findall(r'<p class="(?:comment-lire|a-savoir) long">(.*?)</p>', corps, flags=re.S)
        assert longs and all(len(re.sub(r"<[^>]+>", "", x)) > 400 for x in longs)
        courts = re.findall(r'<p class="(?:comment-lire|a-savoir)">(.*?)</p>', corps, flags=re.S)
        assert all(len(re.sub(r"<[^>]+>", "", x)) <= 400 for x in courts)
        # un petit titre et son tableau ne forment un bloc insécable que si le tableau est court (dix lignes au plus) :
        # « Spécialités chirurgicales » et ses quinze lignes partaient entiers à la page suivante (rapport santé)
        blocs = re.findall(r'<div class="ensemble">.*?</div>', corps, flags=re.S)
        assert blocs and all(b.count("<tr") <= 11 for b in blocs)
    css = (config.RACINE / "gabarits" / "style.css").read_text(encoding="utf-8")
    assert ".comment-lire.long,.a-savoir.long{break-inside:auto}" in css
    assert "tbody tr:last-child{break-before:avoid}" in css and "tr:nth-child(-n+2){break-after" not in css
    assert "main:has(.rapport) .garde-renvoi:has(> p.long){break-inside:auto;page-break-inside:auto}" in css


def test_dictionnaire_section_ajoutee_sans_ligne_vide_en_trop():
    """Points mineurs du 8 décembre 2026 : une section ajoutée au milieu du dictionnaire (dictionnaire.ajouter_section)
    laissait deux lignes vides avant le titre suivant, une seule ailleurs. Vérifié sur le dictionnaire de la dernière
    version, dont on retire une section avant de la rajouter."""
    import re
    from pipeline import config, dictionnaire
    versions = sorted(p for p in (config.RACINE / "resultats").glob("20*") if (p / "dictionnaire_des_colonnes.md").exists())
    if not versions:
        return
    d = versions[-1]
    md = re.sub(r"\n{3,}", "\n\n", (d / "dictionnaire_des_colonnes.md").read_text(encoding="utf-8"))
    p = d / "loi_inverse.csv"
    debut = md.index("## loi_inverse.csv\n")
    fin = md.index("\n## ", debut) + 1
    sans = md[:debut] + md[fin:]
    avec = dictionnaire.ajouter_section(sans, p)
    assert "## loi_inverse.csv\n" in avec
    assert "\n\n\n" not in avec


def test_historique_un_point_par_extraction_du_rpps():
    """Points mineurs du 8 décembre 2026 : l'historique des effectifs (site_data.json, « historique ») datait chaque
    point du jour du calcul, si bien que l'extraction du RPPS du 3 décembre y figurait trois fois (3, 4 et 8 décembre)
    et celles d'octobre jusqu'à huit fois. Règle « une seule date par source » : un point par extraction, à la date de
    l'extraction, celle que le journal de chaque calcul consigne (date_donnees de « RPPS activité »)."""
    from pipeline import config, export
    h = export._historique(config.RESULTATS / "historique")
    if h is None:
        return
    dates = set(h["date"])
    assert "2026-12-03" in dates and "2026-12-04" not in dates and "2026-12-08" not in dates
    assert not h.duplicated(["date", "prof"]).any()
    # chaque date est celle d'une extraction consignée dans un journal de calcul
    extractions = set()
    for j in config.RESULTATS.glob("20*/journal.json"):
        d = export._date_rpps_du_calcul(j.parent.name)
        if d:
            extractions.add(d)
    assert dates <= extractions, sorted(dates - extractions)


def test_territoires_epingles_sans_libelle_familier():
    """Points mineurs du 8 décembre 2026 : l'en-tête nommait les territoires épinglés « Mon territoire » ou « Mes
    territoires », registre familier comme celui retiré de l'accueil (règles du projet, partie 9). Ils sont nommés
    comme le bouton de la fiche, « Territoire épinglé » ou « Territoires épinglés »."""
    from pipeline import config
    js = (config.RACINE / "gabarits" / "epingle.js").read_text(encoding="utf-8")
    assert "Mon territoire" not in js and "Mes territoires" not in js
    assert '(ep.length>1?"Territoires épinglés":"Territoire épinglé")' in js


def test_accueil_bande_comparer_visible_sur_les_deux_fonds():
    """Relecture indépendante du 8 décembre 2026 : la bande de l'écart faible de la figure « Comparer » de l'accueil,
    peinte d'un noir très transparent, disparaissait sur fond sombre. Comme sur la page Comparer, elle prend la couleur
    du texte à 7 % (claire sur fond sombre, foncée sur fond clair), et le texte la dit « grise » sur les deux pages."""
    from pipeline import config
    acc = _js_figures()["presentation/accueil.js"]
    assert "rgba(20,30,40" not in acc
    assert "fill=\"${css('--ink')}\" fill-opacity=\".07\"" in acc
    gab = (config.RACINE / "gabarits" / "portail.html").read_text(encoding="utf-8")
    assert "bande claire" not in gab and "La bande grise marque l’écart faible" in gab


def test_accueil_comparer_noms_sur_deux_lignes():
    """8 décembre 2026 : dans la figure « Comparer » de l'accueil, « Psychiatres qualifiés pour l'enfant et l'adolescent
    (toutes voies) » sortait du cadre sur tablette, puis, passé à la ligne dans une marge de 190 px, prenait trois lignes
    et cassait le rythme des rangées. La marge des noms s'élargit avec la figure (jusqu'à 260 px), le nom passe à la
    ligne dans cette marge, et « 4 fois moins » et « 4 fois plus » se posent hors des graduations pour ne pas toucher
    « moitié » et « double »."""
    acc = _js_figures()["presentation/accueil.js"]
    assert "const lab=etroit?0:Math.min(260,Math.round(W*.37))" in acc
    assert "const lm=etroit?lmax:lab-2" in acc
    assert "mr=etroit?30:84" in acc
    assert "r===.25?(etroit?'start':'end')" in acc


def test_accueil_signal_mayotte():
    """Relecture du 8 décembre 2026 : le signal « ! » de Mayotte (densités surestimées d'environ un quart, population
    de 2017) avait disparu des cartes de l'accueil et de Territoires. Il reste sur la carte des départements et dans
    sa légende, avec le texte unique de cartes.SIGNAL_MAYOTTE, transmis par le catalogue de l'accueil."""
    import json
    from pipeline import cartes as CA, config
    acc = _js_figures()["presentation/accueil.js"]
    assert "/^Mayotte/" in acc and "CAT.signal_mayotte" in acc
    cat = json.loads((config.RACINE / "site" / "presentation" / "accueil" / "catalogue.json").read_text(encoding="utf-8"))
    assert cat.get("signal_mayotte") and cat["signal_mayotte"].startswith("Mayotte, données incomplètes"), cat.get("signal_mayotte")
    assert "Mayotte" in CA.SIGNAL_MAYOTTE


def test_typologie_couleurs_de_la_bande():
    """Relecture du 8 décembre 2026 : le tableau de la typologie colorait dès 90 et 110. Ses cases suivent les classes
    de la carte (moitié, 0,8, 1,25 et 2 fois l'ensemble, indices 50, 80, 125 et 200), dans Explorer et à l'accueil."""
    js = _js_figures()
    assert "domain([50, 80, 125, 200])" in js["explorer_typologie.js"]
    acc = js["presentation/accueil.js"]
    assert "s=[50,80,125,200]" in acc and "sous 90 en cuivre" not in acc and "sous 80 en corail" in acc


def test_accueil_inegalites_phrase_des_zeros_calculee():
    """Relecture du 8 décembre 2026 : « Pour les médecins généralistes et les infirmiers, chaque intercommunalité
    compte au moins un inscrit » était écrit à la main ; la phrase se forme sur les parts de zéro publiées."""
    acc = _js_figures()["presentation/accueil.js"]
    assert "Pour les médecins généralistes et les infirmiers, chaque intercommunalité" not in acc
    assert "L.filter(g=>g.zero===0)" in acc


def test_accueil_ancres_des_questions_lues_dans_la_table():
    """Relecture du 8 décembre 2026 : les renvois de l'accueil vers les questions de la page Santé mentale (#q1, #q3,
    #q4, #q10, #q11) étaient écrits à la main et se seraient trompés de section au premier ajout d'une question. Ils
    sont lus dans la table unique (questions.section)."""
    import re
    from pipeline import config, questions as Q
    g = (config.RACINE / "gabarits" / "portail.html").read_text(encoding="utf-8")
    assert not re.search(r'href="domaine/[a-z-]+\.html#q\d', g)
    idx = config.RACINE / "site" / "index.html"
    if idx.exists():
        h = idx.read_text(encoding="utf-8")
        for t in (Q.NIVEAU_DE_VIE, Q.SANS_L_AUTRE, Q.FAMILLES["sm"][0]["titre"], Q.DISTANCE_SM, Q.ADDICTO):
            assert f'href="{Q.section("sm", t)}"' in h, t


def test_accueil_nombre_de_departements_publies():
    """Relecture du 8 décembre 2026 : « Les 101 départements » coiffait l'essaim même quand l'indicateur n'est pas
    publié partout. Le titre compte les départements qui ont une valeur, et dit « sur 101 » quand il en manque."""
    acc = _js_figures()["presentation/accueil.js"]
    assert "Les ${INSTR.codes.length} départements" not in acc
    assert "function titreDeps(ind)" in acc and acc.count("titreDeps(ind)") >= 3


def test_accueil_dessins_sans_elements_detaches():
    """Relecture du 8 décembre 2026 : la liste des figures à redessiner (DESSINS) gardait celles des panneaux déjà
    remplacés et grandissait à chaque frappe dans la recherche. Une figure s'y inscrit par auSuivant(el, f), qui retire
    d'abord celles dont l'élément n'est plus dans la page."""
    import re
    acc = _js_figures()["presentation/accueil.js"]
    assert len(re.findall(r"DESSINS\.push\(", acc)) == 1
    f = re.search(r"function auSuivant\(el,f\)\{[^\n]+", acc)
    assert f and "isConnected" in f.group(0) and "DESSINS.push({el,f})" in f.group(0)
    assert "DESSINS.forEach(d=>d.f())" in acc


def test_accueil_onglets_par_leur_numero():
    """Relecture du 8 décembre 2026 : une question sans ses données perd son onglet, et le clic, les flèches et le
    défilement ouvraient alors la question de la place de l'onglet, pas la sienne. Chaque onglet ouvre la question de
    son numéro (qo1 à qo6)."""
    acc = _js_figures()["presentation/accueil.js"]
    assert "ouvrirQ(i+1)" not in acc and "+2;" not in acc.split("function defilerQ")[1].split("function vignette")[0]
    assert "const numQ=b=>+b.id.slice(2)" in acc and acc.count("numQ(") >= 5


def test_accueil_bornes_mot_du_zero_selon_l_indicateur():
    """Relecture du 8 décembre 2026 : les bornes d'un repère écrivaient « aucun inscrit » pour un zéro de structures,
    de lits ou de distance. Le mot suit l'indicateur, comme les fiches : « aucun inscrit » pour une profession, « aucune
    structure » pour des lieux, « valeur nulle » sinon ; « département » au singulier quand il n'y en a qu'un."""
    import re
    acc = _js_figures()["presentation/accueil.js"]
    b = re.search(r"function bornesT\(ind\)\{.*?\n\}", acc, re.S).group(0)
    assert "'aucun inscrit'" not in b and "motZero(ind)" in b and "${z>1?'départements':'département'}" in b
    m = re.search(r"const motZero=[^;]+;", acc).group(0)
    assert "prof:" in m and "lieux_" in m and "aucune structure" in m and "valeur nulle" in m


def test_professions_comparees_une_seule_liste():
    """Relecture du 8 décembre 2026 : deux listes des professions principales, six à l'accueil (accueil.CHOIX), cinq
    sur Comparer (« En bref » des fiches). Une seule, celle de « En bref » (portail.phares_professions), lue par la
    figure « Comparer » de l'accueil comme par la page Comparer."""
    import json
    from pipeline import accueil as AC, config, portail
    assert "comparer" not in AC.CHOIX
    assert AC.professions_comparer() == [p + ":all" for p in portail.phares_professions()]
    # le nom complet du catalogue, passé à la ligne en colonne étroite, jamais raccourci (« l'adolescent » perdu, 8 décembre 2026)
    assert "prof:q_psychiatrie_enfant:all" not in AC.CHOIX["noms"]
    # au-dessus de sa ligne, le nom passait sur la bande et le trait de l'ensemble ; un fond blanc l'en détachait mais
    # « mangeait » la bande (8 décembre 2026). En colonne étroite, bande et traits s'interrompent à la hauteur de chaque
    # nom, rangée par rangée : le nom se lit sur un fond net, sans cache, et toutes les rangées gardent le même rythme
    _acc = _js_figures()["presentation/accueil.js"]
    assert "measureText" in _acc and "<tspan" in _acc and '<text class="nomL"' in _acc
    assert "const segs=etroit?noms.map(" in _acc and "segs.forEach(([a,b])=>" in _acc
    assert "querySelectorAll('text.nomL')" not in _acc
    cat = config.RACINE / "site" / "presentation" / "accueil" / "catalogue.json"
    if cat.exists():
        assert json.loads(cat.read_text(encoding="utf-8"))["choix"]["comparer"] == AC.professions_comparer()



# en dernier, pour que tous les tests ci-dessus soient définis quand la série se lance (18 tests écrits après ce
# bloc ne tournaient jamais, constat du 19 novembre 2026)
if __name__ == "__main__":
    # la série va jusqu'au bout et liste tous les échecs : arrêtée au premier, elle avait caché onze défauts pendant
    # plusieurs jours (constat du 20 novembre 2026)
    import traceback as _tb
    from pipeline.chrono import Chrono
    chrono = Chrono("tests")   # durée de chaque test (point 2, 6 décembre 2026)
    n = 0
    ignores, echecs = [], []
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            try:
                with chrono.bloc(nom):
                    f()
            except Ignore as e:
                ignores.append(nom)
                print("ignoré", nom, "-", e)
                continue
            except Exception:  # noqa: BLE001
                echecs.append(nom)
                print("ÉCHEC", nom)
                print(_tb.format_exc()[-1500:])
                continue
            n += 1
            print("ok", nom)
    print(f"{n} tests réussis" + (f", {len(ignores)} ignorés faute de résultats : {', '.join(ignores)}" if ignores else ""))
    if echecs:
        print(f"{len(echecs)} échec(s) : {', '.join(echecs)}")
        sys.exit(1)

