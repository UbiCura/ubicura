"""Tests des corrections du contrôle des lieux du grand âge du 19 décembre 2026 (docs/audit_grand_age_lieux_2026-12-19.md).

G1 : la catégorie 22 du ROR (« accueil ou hébergement pour personnes âgées autonomes ») faisait entrer des EHPAD, des
EHPA et des accueils de jour parmi les résidences autonomie (2 807 lieux pour 2 384 établissements ouverts de la
catégorie 202 de FINESS). G2 : les services autonomie aide et soins (catégorie 209 de FINESS, 823 ouverts), qui
remplacent les SSIAD depuis la réforme des services à domicile, n'étaient comptés que lorsque le ROR les classait en
SSIAD. G3 : un contrôle permanent compare chaque type du grand âge à sa catégorie FINESS."""
from __future__ import annotations


def _ignore(msg):
    import sys
    for nom in ("test_unitaires", "__main__"):
        m = sys.modules.get(nom)
        if m is not None and hasattr(m, "Ignore"):
            raise m.Ignore(msg)
    raise RuntimeError(msg)


def _unites(finess_ror, categorie="22"):
    import pandas as pd
    n = len(finess_ror)
    cles = [f"u{i}" for i in range(n)]
    return pd.DataFrame({"cle": cles, "commune": [f"0100{i}" for i in range(n)], "structure": [f"s{i}" for i in range(n)],
                         "finess_ror": finess_ror, "voie": list("abcdefgh"[:n]), "nom": [f"Lieu {i}" for i in range(n)],
                         "lat": [46.0] * n, "lon": [5.0] * n, "categorie": [categorie] * n, "age_min": [60.0] * n,
                         "age_max": [120.0] * n, "lits": [0] * n, "maj": ["2026"] * n, "structure_nom": ["x"] * n,
                         "origine_commune": ["unite"] * n})


def test_residence_autonomie_categorie_finess_seule():
    """G1. Une unité du ROR n'est une résidence autonomie que si son établissement FINESS est de la catégorie 202 et
    n'est pas fermé. Un EHPAD (500), un EHPA (502) ou un accueil de jour (207) déclarés en catégorie 22 n'y entrent pas."""
    import pandas as pd
    from pipeline import lieux
    fin = pd.DataFrame({"nofinesset": ["R1", "E1", "H1", "J1", "F1"], "nofinessej": ["J1x", "J2", "J3", "J4", "J5"],
                        "categetab": ["202", "500", "502", "207", "202"],
                        "com": ["01000", "01001", "01002", "01003", "01004"], "adresse": list("abcde"),
                        "rs": ["Résidence", "EHPAD", "EHPA", "Accueil de jour", "Résidence fermée"],
                        "actif": [True, True, True, True, False]})
    u = _unites(["R1", "E1", "H1", "J1", "F1", None])
    classes = pd.DataFrame({"cle": u["cle"], "type": "lieu_residence_autonomie"})
    x = lieux._lieux_ror(u, classes, fin)
    assert list(x["finess"]) == ["R1"], x[["lieu", "finess"]]


def test_ssiad_comprend_services_autonomie_aide_et_soins():
    """G2. Le type des soins infirmiers à domicile prend aussi la catégorie 209 de FINESS (services autonomie aide et
    soins), pas la catégorie 460 (aide seule)."""
    from pipeline import lieux
    p = lieux._categories_propres()["lieu_ssiad"]
    assert {"354", "209"} <= p and "460" not in p


def test_ssiad_libelle_dit_les_services_autonomie():
    """G2. Le libellé du type dit qu'il réunit les SSIAD et les services autonomie aide et soins."""
    from pipeline import config
    lib = {t[0]: t[1] for t in config.LIEUX_TYPES}["lieu_ssiad"]
    assert "SSIAD" in lib and "services autonomie aide et soins" in lib, lib


def test_ecart_type_grand_age_et_categorie_finess():
    """G3. Contrôle permanent : un type du grand âge défini par une catégorie FINESS ne s'écarte pas de plus de 10 % du
    nombre d'établissements ouverts de cette catégorie (lieux_soins.csv publié contre FINESS en cache)."""
    from pipeline import lieux
    from pipeline.sources import finess
    import test_unitaires as T
    x = T._csv(T._dernier_resultats(), "lieux_soins.csv", dtype=str)
    if x is None:
        _ignore("lieux_soins.csv absent")
    fin = finess.charger(True)
    if fin is None:
        _ignore("FINESS absent")
    ecarts = lieux.ecarts_categories_finess(x, fin)
    assert set(ecarts) >= {"lieu_ehpad", "lieu_residence_autonomie", "lieu_ssiad", "lieu_usld"}, ecarts
    trop = {t: e for t, e in ecarts.items() if abs(e["ecart"]) > 0.10}
    assert not trop, trop


def test_ecarts_categories_finess_calcul():
    """G3. Le calcul de l'écart compte les lieux du type et les établissements ouverts de ses catégories FINESS."""
    import pandas as pd
    from pipeline import lieux
    x = pd.DataFrame({"type": ["lieu_usld"] * 11 + ["lieu_cmp"]})
    fin = pd.DataFrame({"nofinesset": [f"N{i}" for i in range(12)], "categetab": ["362"] * 10 + ["362", "156"],
                        "actif": [True] * 10 + [False, True]})
    e = lieux.ecarts_categories_finess(x, fin)
    assert e["lieu_usld"]["lieux"] == 11 and e["lieu_usld"]["finess"] == 10
    assert abs(e["lieu_usld"]["ecart"] - 0.10) < 1e-9 and "lieu_cmp" not in e
