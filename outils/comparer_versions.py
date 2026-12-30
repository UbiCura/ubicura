"""Comparaison de deux versions des résultats avant publication (demande du 9 octobre 2026).

Compare la version qui va être publiée à la précédente (par défaut la dernière publiée, inscrite dans
donnees/publication.json, sinon l'avant-dernière version de resultats/). Repère ce qui serait incohérent, fichier
disparu, effectif national qui bouge brutalement, département qui perd ou gagne beaucoup de professionnels d'un coup,
indicateur qui se vide, page du site manquante. Écrit un compte rendu lisible dans donnees/journaux/ et rend un code,
0 rien d'anormal, 10 des écarts à regarder (la publication attend la validation), 20 un problème bloquant.

    python outils/comparer_versions.py                    compare la nouvelle version à la dernière publiée
    python outils/comparer_versions.py 2026-10-08 2026-10-09
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
RESULTATS = RACINE / "resultats"
SITE = RACINE / "site"
JOURNAUX = RACINE / "donnees" / "journaux"
PUBLICATION = RACINE / "donnees" / "publication.json"

# seuils, un écart au-delà du premier est à regarder, au-delà du second il bloque la publication
NATIONAL = (.05, .20)          # variation relative d'un effectif national
DEPARTEMENT = (.25, .60)       # variation relative d'un effectif départemental (au moins 30 professionnels)
POPULATION = (.01, .05)        # variation de la population totale
LIGNES = (.20, .50)            # variation du nombre de lignes d'un fichier
VIDES = .05                    # hausse de la part de valeurs manquantes d'un indicateur
LIEUX = (.15, .40)             # variation du nombre de lieux de soins d'un type (FINESS et ROR, mis à jour chaque semaine)
# variation brusque d'un type de structure dans un département (constat C2 du 4 novembre 2026, CATTP de Charente passés
# de 10 à 0 quand Sirene n'a pas été lu) : à regarder dès que l'écart atteint 5 structures et la moitié de l'effectif,
# ou qu'un type compté au moins 3 fois disparaît du département
LIEUX_DEP = (5, .50, 3)
VALEURS = .20                  # variation de la médiane des territoires d'un indicateur du catalogue (audit du 30 octobre
                               # 2026, constat 5, des taux multipliés par 7 à 194 étaient passés sans signal)
# victimes enregistrées et lieux d'aide aux victimes (lot SSMSI, 18 décembre 2026) : le SSMSI révise chaque année toute
# sa série, une même année de la France bouge peu ; le nombre d'intercommunalités montrées suit la diffusion des communes
# par le SSMSI ; l'annuaire de la DILA, relu chaque semaine, bouge peu d'une version à l'autre
VICTIMES_FRANCE = (.05, .20)   # variation relative des victimes d'une même année, France
VICTIMES_EPCI = (.20, .50)     # variation relative du nombre d'intercommunalités montrées
LIEUX_AIDE = (.15, .40)        # variation relative du nombre de lieux d'aide aux victimes
PRINCIPALES = ["psychologue", "psychiatre", "pedopsychiatre", "psychotherapeute", "medecin_generaliste", "infirmier",
               "masseur_kinesitherapeute", "orthophoniste", "psychomotricien", "pharmacien", "chirurgien_dentiste",
               "sage_femme", "pediatre"]
PAGES = ["index.html", "atlas.html", "methode.html", "methode-structures.html", "methode-indicateurs.html",
         "methode-controles.html", "methode-fichiers.html", "rapports.html", "donnees-sources.html", "journal.html",
         "territoires/index.html"]


def lire(f: Path) -> pd.DataFrame | None:
    try:
        return pd.read_csv(f, sep=";", decimal=",", dtype={"code": str}, low_memory=False)
    except Exception:  # noqa: BLE001
        return None


def versions() -> list[Path]:
    return sorted(p for p in RESULTATS.iterdir() if p.is_dir() and p.name[:2] == "20" and (p / "site_data.json").exists())


class Compte:
    def __init__(self):
        self.lignes, self.niveau = [], 0

    def note(self, niveau: int, texte: str):
        self.niveau = max(self.niveau, niveau)
        self.lignes.append(({0: "info", 10: "à regarder", 20: "bloquant"}[niveau], texte))


def comparer(avant: Path, apres: Path, c: Compte):
    # 1. fichiers
    fa, fb = {f.name for f in avant.glob("*.csv")}, {f.name for f in apres.glob("*.csv")}
    for f in sorted(fa - fb):
        c.note(20, f"Fichier disparu, {f}")
    for f in sorted(fb - fa):
        c.note(0, f"Nouveau fichier, {f}")
    for f in sorted(fa & fb):
        na, nb = sum(1 for _ in open(avant / f, encoding="utf-8-sig")), sum(1 for _ in open(apres / f, encoding="utf-8-sig"))
        if na > 50:
            # un fichier qui maigrit est suspect, un fichier qui grossit vient le plus souvent d'une analyse ajoutée
            v = (nb - na) / na
            if v < -LIGNES[0]:
                c.note(20 if v < -LIGNES[1] else 10, f"{f}, {na} lignes avant, {nb} après ({v:+.0%})")
            elif v > LIGNES[1]:
                c.note(0, f"{f}, {na} lignes avant, {nb} après ({v:+.0%})")
    # 2. effectifs nationaux
    a, b = lire(avant / "effectifs_france.csv"), lire(apres / "effectifs_france.csv")
    if a is None or b is None:
        c.note(20, "Effectifs nationaux illisibles")
    else:
        a = a[a["mode"] == "all"].set_index("prof")["n"]
        b = b[b["mode"] == "all"].set_index("prof")["n"]
        for p in PRINCIPALES:
            if p in a and p in b and a[p] > 0:
                v = (b[p] - a[p]) / a[p]
                if abs(v) > NATIONAL[0]:
                    c.note(20 if abs(v) > NATIONAL[1] else 10,
                           f"Effectif national, {p}, {int(a[p])} avant, {int(b[p])} après ({v:+.1%})")
            elif p in a and p not in b:
                c.note(20, f"Effectif national, {p} a disparu")
        c.note(0, "Effectifs nationaux des professions principales, " + ", ".join(
            f"{p} {int(b[p])}" for p in PRINCIPALES if p in b))
    # 3. départements
    a, b = lire(avant / "effectifs_dep_all.csv"), lire(apres / "effectifs_dep_all.csv")
    if a is not None and b is not None:
        a, b = a.set_index("code"), b.set_index("code")
        if len(b) < len(a):
            c.note(20, f"Départements, {len(a)} avant, {len(b)} après")
        pa, pb = a["population"].sum(), b["population"].sum()
        v = (pb - pa) / pa
        if abs(v) > POPULATION[0]:
            c.note(20 if abs(v) > POPULATION[1] else 10, f"Population totale, {pa:,.0f} avant, {pb:,.0f} après ({v:+.1%})")
        for p in PRINCIPALES:
            col = f"n_{p}"
            if col not in a or col not in b:
                continue
            x = pd.DataFrame({"a": a[col], "b": b[col].reindex(a.index)}).dropna()
            x = x[x["a"] >= 30]
            x["v"] = (x["b"] - x["a"]) / x["a"]
            fort = x[x["v"].abs() > DEPARTEMENT[0]]
            if len(fort):
                pire = fort["v"].abs().idxmax()
                c.note(20 if fort["v"].abs().max() > DEPARTEMENT[1] else 10,
                       f"{p}, {len(fort)} département(s) dont l'effectif change de plus de {DEPARTEMENT[0]:.0%}, le plus "
                       f"fort {a.at[pire, 'nom']} ({int(x.at[pire, 'a'])} avant, {int(x.at[pire, 'b'])} après)")
    # 4. indicateurs qui se vident
    for f in ["contexte_dep.csv", "contexte_epci.csv"]:
        a, b = lire(avant / f), lire(apres / f)
        if a is None or b is None:
            continue
        for col in a.columns:
            if col in ("code", "nom") or col not in b or not np.issubdtype(a[col].dtype, np.number):
                continue
            va, vb = a[col].isna().mean(), b[col].isna().mean()
            if vb - va > VIDES:
                c.note(10, f"{f}, l'indicateur {col} a {vb:.0%} de valeurs manquantes contre {va:.0%} avant")
        for col in sorted(set(a.columns) - set(b.columns)):
            c.note(10, f"{f}, l'indicateur {col} a disparu")
    # 4 bis. valeurs de chaque indicateur du catalogue, médiane des territoires de chaque niveau
    valeurs_indicateurs(avant, apres, c)
    # 5. lieux de soins par type, le ROR étant rempli par les établissements, une région peut changer d'un coup
    a, b = lire(avant / "lieux_soins.csv"), lire(apres / "lieux_soins.csv")
    if a is not None and b is not None:
        na, nb = a.groupby("libelle_type").size(), b.groupby("libelle_type").size()
        for k in na.index:
            if na[k] >= 30:
                v = (nb.get(k, 0) - na[k]) / na[k]
                if abs(v) > LIEUX[0]:
                    c.note(20 if abs(v) > LIEUX[1] else 10, f"Lieux de soins, {k}, {int(na[k])} avant, {int(nb.get(k, 0))} après ({v:+.0%})")
    elif a is not None and b is None:
        c.note(20, "Lieux de soins, fichier lieux_soins.csv disparu")
    # 5 ter. un type de structure dans un département
    variations_departement(avant, apres, c)
    # 5 quater. victimes enregistrées et lieux d'aide aux victimes
    victimes(avant, apres, c)
    # 5 bis. structures vérifiées à la main, une nouvelle version d'une base ne doit rien défaire en silence
    structures_verifiees(avant, apres, c)
    emplacements(avant, apres, c)
    # 6. rapports territoriaux
    ta, tb = len(list((avant / "territoires").glob("*.md"))), len(list((apres / "territoires").glob("*.md")))
    if tb < ta:
        c.note(20, f"Rapports territoriaux, {ta} avant, {tb} après")
    # 7. cohérence des indicateurs et des croisements (exigence du 12 octobre 2026, après des indicateurs
    # fantômes nés d'un ajout placé dans la mauvaise liste de config.py)
    coherence(apres, c)


def variations_lieux_departement(avant: Path, apres: Path) -> pd.DataFrame:
    """Types de structure dont le nombre change brusquement dans un département entre deux versions
    (lieux_soins_dep.csv, seuils LIEUX_DEP) : colonnes code, nom, type, avant, apres."""
    a, b = lire(avant / "lieux_soins_dep.csv"), lire(apres / "lieux_soins_dep.csv")
    if a is None or b is None or "code" not in a or "code" not in b:
        return pd.DataFrame(columns=["code", "nom", "type", "avant", "apres"])
    a, b = a.set_index(a["code"].astype(str)), b.set_index(b["code"].astype(str))
    ecart, part, disparu = LIEUX_DEP
    lignes = []
    for col in [c for c in a.columns if c.startswith("n_lieu_") and c in b.columns]:
        va = pd.to_numeric(a[col], errors="coerce").fillna(0)
        vb = pd.to_numeric(b[col], errors="coerce").reindex(va.index).fillna(0)
        d = (vb - va).abs()
        brusque = ((d >= ecart) & (d >= part * va.clip(lower=1))) | ((va >= disparu) & (vb == 0))
        for code in va.index[brusque]:
            lignes.append({"code": code, "nom": a.at[code, "nom"] if "nom" in a else code, "type": col[2:],
                           "avant": int(va[code]), "apres": int(vb[code])})
    return pd.DataFrame(lignes, columns=["code", "nom", "type", "avant", "apres"])


def variations_departement(avant: Path, apres: Path, c: Compte):
    v = variations_lieux_departement(avant, apres)
    if v.empty:
        c.note(0, "Structures par département et par type, aucune variation brusque")
        return
    exemples = "; ".join(f"{r.type} {r.nom} {r.avant} → {r.apres}" for r in
                         v.assign(d=(v["apres"] - v["avant"]).abs()).sort_values("d", ascending=False).head(5).itertuples())
    c.note(10, f"Structures par département et par type, {len(v)} variation(s) brusque(s) (écart d'au moins "
               f"{LIEUX_DEP[0]} et de {LIEUX_DEP[1]:.0%}, ou type disparu), dont {exemples}")


def catalogue(version: Path) -> dict:
    """Indicateurs du catalogue d'une version (site_data.json), par identifiant, avec libellé et unité."""
    try:
        d = json.loads((version / "site_data.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return {x["id"]: x for x in d.get("contexte", [])}


def valeurs_indicateurs(avant: Path, apres: Path, c: Compte):
    """Pour chaque indicateur du catalogue présent dans les deux versions, médiane des territoires de chaque niveau
    (départements, intercommunalités, régions) avant et après, « à regarder » au-delà de VALEURS. Une correction voulue
    passe par -Valider après lecture, une erreur nouvelle ne passe plus en silence. Signale aussi un libellé ou une
    unité qui change, qu'un lecteur doit pouvoir comprendre."""
    ca, cb = catalogue(avant), catalogue(apres)
    for i in sorted(set(ca) & set(cb)):
        for champ in ("unite", "label"):
            if (ca[i].get(champ) or "") != (cb[i].get(champ) or ""):
                c.note(10, f"Indicateur {i}, {'unité' if champ == 'unite' else 'libellé'} « {ca[i].get(champ)} » devenu "
                           f"« {cb[i].get(champ)} »")
    touches = {}
    for niv in ("dep", "epci", "reg"):
        for f in (f"contexte_{niv}.csv", f"contexte_{niv}_odbl.csv"):
            a, b = lire(avant / f), lire(apres / f)
            if a is None or b is None or "code" not in a or "code" not in b:
                continue
            a, b = a.set_index("code"), b.set_index("code")
            for col in a.columns:
                if col not in b or not np.issubdtype(a[col].dtype, np.number) or not np.issubdtype(b[col].dtype, np.number):
                    continue
                x = pd.DataFrame({"a": a[col], "b": b[col].reindex(a.index)}).dropna()
                if len(x) < 5:
                    continue
                ma, mb = float(x["a"].median()), float(x["b"].median())
                # écart relatif de la médiane, et à défaut (médiane nulle) écart rapporté à l'étendue interquartile
                if ma:
                    v = mb / ma - 1
                else:
                    iqr = float(x["a"].quantile(.75) - x["a"].quantile(.25)) or 1.0
                    v = (mb - ma) / iqr
                if abs(v) > VALEURS:
                    touches.setdefault(col, []).append(f"{NIVEAU_NOM[niv]} {ma:.4g} avant, {mb:.4g} après ({v:+.0%})")
    for col, ls in sorted(touches.items()):
        lib = (cb.get(col) or ca.get(col) or {}).get("label") or col
        c.note(10, f"Valeurs de l'indicateur « {lib} » ({col}), médiane des {'; '.join(ls)}")
    if not touches:
        c.note(0, f"Valeurs des indicateurs du catalogue, aucune médiane de territoires qui change de plus de {VALEURS:.0%}")


NIVEAU_NOM = {"dep": "départements", "epci": "intercommunalités", "reg": "régions"}


CONFIRMEE = "confirmée par l'établissement"
REVERIFIER = "Structures de soins, établissements à revérifier"


# part des structures posées au centre de leur commune faute d'adresse (29 octobre 2026), environ 3 % dans une
# exécution saine, 64 % quand Finess+ n'a pas été lu (exécution du 29 octobre à 14 h 37)
PART_CENTRE_BLOQUANT = .10
HAUSSE_CENTRE_A_REGARDER = .02


def part_au_centre(version: Path) -> float | None:
    """Part des structures dont l'emplacement est le centre de leur commune (contour ou chef-lieu), d'après
    lieux_soins.csv."""
    t = lire(version / "lieux_soins.csv")
    if t is None or "emplacement" not in t or t.empty:
        return None
    return float(t["emplacement"].fillna("").str.startswith("centre de la commune").mean())


def emplacements(avant: Path, apres: Path, c: Compte):
    """Une version dont trop de structures sont posées au centre de leur commune a perdu une source de coordonnées
    (Finess+, géocodage), elle n'est pas publiée."""
    pa, pb = part_au_centre(avant), part_au_centre(apres)
    if pb is None:
        return
    texte = f"{pb:.1%}".replace(".", ",")
    if pb > PART_CENTRE_BLOQUANT:
        c.note(20, f"Structures posées au centre de leur commune, {texte}, au-delà de "
                   f"{PART_CENTRE_BLOQUANT:.0%} (source de coordonnées perdue ?)")
    elif pa is not None and pb - pa > HAUSSE_CENTRE_A_REGARDER:
        c.note(10, f"Structures posées au centre de leur commune, {texte}, en hausse de "
                   f"{(pb - pa) * 100:.1f} points".replace(".", ","))
    else:
        c.note(0, f"Structures posées au centre de leur commune, {texte}")


ADRESSES_A_REVERIFIER = "Structures de soins, adresses vérifiées à revérifier"


def _controle(version: Path, debut: str) -> str | None:
    """Valeur du premier contrôle du journal de la version dont le nom commence par debut."""
    try:
        j = json.loads((version / "journal.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((str(v) for n, v in j.get("controles", []) if str(n).startswith(debut)), None)


def a_reverifier(version: Path) -> set[str] | None:
    """Établissements vérifiés à la main que le journal signale à revérifier (empreinte des inscriptions de FINESS et
    du ROR changée, vérification de plus d'un an, structure fermée depuis dans FINESS), d'après la colonne
    raison_reverification de etablissements_verifies.csv (29 octobre 2026), sinon le contrôle du journal, qui n'en cite
    que les dix premiers."""
    e = lire(version / "etablissements_verifies.csv")
    if e is not None and "raison_reverification" in e:
        r = e[e["raison_reverification"].notna()]
        return {f"{n} ({x})" for n, x in zip(r["etablissement"], r["raison_reverification"])}
    try:
        j = json.loads((version / "journal.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for nom, valeur in j.get("controles", []):
        if nom.startswith(REVERIFIER):
            return set() if valeur == "aucun" else {s.strip() for s in valeur.split(";") if s.strip()}
    return None


def structures_verifiees(avant: Path, apres: Path, c: Compte):
    """Ce qui a été vérifié à la main doit survivre à une nouvelle version des bases (demande du
    28 octobre 2026, point sur la tâche planifiée). Moins de structures confirmées par leur établissement, un verdict
    qui ne retrouve plus sa structure ou un établissement nouvellement signalé à revérifier sont à regarder."""
    a, b = lire(avant / "lieux_soins.csv"), lire(apres / "lieux_soins.csv")
    if a is not None and b is not None and "verification" in a and "verification" in b:
        na, nb = int((a["verification"] == CONFIRMEE).sum()), int((b["verification"] == CONFIRMEE).sum())
        if nb < na:
            c.note(10, f"Structures confirmées par leur établissement, {na} avant, {nb} après")
    sa, sb = lire(avant / "verdicts_sans_structure.csv"), lire(apres / "verdicts_sans_structure.csv")
    if sb is not None and "cle" in sb:
        connus = set(sa["cle"]) if sa is not None and "cle" in sa else set()
        nouveaux = sb[~sb["cle"].isin(connus)]
        if len(nouveaux):
            c.note(10, f"Verdicts de la vérification à la main qui ne retrouvent plus leur structure, {len(nouveaux)} "
                       f"nouveaux ({', '.join(nouveaux['structure'].astype(str).head(5))}), voir verdicts_sans_structure.csv")
    # adresses vérifiées sur les sources des établissements (pipeline/adresses_verifiees.py, 31 octobre 2026)
    va, vb = _controle(avant, ADRESSES_A_REVERIFIER), _controle(apres, ADRESSES_A_REVERIFIER)
    if vb and vb != "aucune":
        c.note(10 if vb != va else 0, f"Adresses vérifiées à revérifier, {vb}")
    ra, rb = a_reverifier(avant), a_reverifier(apres)
    if rb:
        nouveaux = rb - (ra or set())
        if nouveaux:
            c.note(10, f"Établissements vérifiés à la main nouvellement signalés à revérifier, {len(nouveaux)}, "
                       + "; ".join(sorted(nouveaux)[:5]))
        if rb - nouveaux:
            c.note(0, f"Établissements vérifiés à la main déjà signalés à revérifier, {len(rb - nouveaux)}")


# libellé qui laisse voir un identifiant du code (« lieux_psy libéraux... »)
IDENTIFIANT = re.compile(r"\b[a-z0-9]+_[a-z0-9_]+\b|\b(?:dens|ctx|route|dens_lib):")


def victimes(avant: Path, apres: Path, c: Compte):
    """Victimes enregistrées (victimes_enregistrees.csv) et lieux d'aide (lieux_aide_victimes.csv) : la France d'une même
    année, le nombre d'intercommunalités montrées et de lieux d'aide d'une version à l'autre ; dans la nouvelle version,
    aucune commune et aucune intercommunalité montrée au-delà du seuil d'estimation (règles du 18 décembre 2026)."""
    sys.path.insert(0, str(RACINE))
    from pipeline import config
    b = lire(apres / "victimes_enregistrees.csv")
    if b is None:
        return
    if b["code"].astype(str).str.fullmatch(r"\d{5}").any():
        c.note(20, "Victimes enregistrées, une valeur communale figure dans victimes_enregistrees.csv")
    e = b[b["niveau"] == "epci"]
    trop = e[(e["part_estimee"] > config.VICTIMES_SEUIL_ESTIME) & e["valeur"].notna()]
    if len(trop):
        c.note(20, f"Victimes enregistrées, {len(trop)} intercommunalité(s) montrée(s) au-delà du seuil d'estimation")
    a = lire(avant / "victimes_enregistrees.csv")
    if a is not None:
        fa = a[a["niveau"] == "fr"].set_index(["annee", "indicateur"])["victimes"]
        fb = b[b["niveau"] == "fr"].set_index(["annee", "indicateur"])["victimes"]
        for k in sorted(set(fa.index) & set(fb.index)):
            if fa[k] > 0:
                v = fb[k] / fa[k] - 1
                if abs(v) > VICTIMES_FRANCE[0]:
                    c.note(20 if abs(v) > VICTIMES_FRANCE[1] else 10, f"Victimes enregistrées, France {k[0]}, {k[1]}, "
                                                                       f"{int(fa[k])} avant, {int(fb[k])} après ({v:+.0%})")
        ma = a[(a["niveau"] == "epci") & a["valeur"].notna()].groupby("indicateur").size()
        mb = e[e["valeur"].notna()].groupby("indicateur").size()
        for k in ma.index:
            v = mb.get(k, 0) / ma[k] - 1
            if abs(v) > VICTIMES_EPCI[0]:
                c.note(20 if abs(v) > VICTIMES_EPCI[1] else 10, f"Victimes enregistrées, {k}, {int(ma[k])} "
                                                                 f"intercommunalités montrées avant, {int(mb.get(k, 0))} après")
    la, lb = lire(avant / "lieux_aide_victimes.csv"), lire(apres / "lieux_aide_victimes.csv")
    if la is not None and lb is not None and len(la):
        v = len(lb) / len(la) - 1
        if abs(v) > LIEUX_AIDE[0]:
            c.note(20 if abs(v) > LIEUX_AIDE[1] else 10, f"Lieux d'aide aux victimes, {len(la)} avant, {len(lb)} après "
                                                          f"({v:+.0%})")
    elif la is not None and lb is None:
        c.note(20, "Lieux d'aide aux victimes, fichier lieux_aide_victimes.csv disparu")


def coherence(version: Path, c: Compte):
    """Chaque indicateur de contexte a un identifiant unique, un libellé lisible et des données à au moins un niveau.
    Chaque question de croisement de config.CROISEMENTS produit un résultat, sinon la source manque ou la question
    est mal écrite."""
    sd = version / "site_data.json"
    if not sd.exists():
        return
    data = json.loads(sd.read_text(encoding="utf-8"))
    ind = data.get("contexte") or []
    ids = [x.get("id") for x in ind]
    doubles = sorted({i for i in ids if ids.count(i) > 1})
    vides = [x["id"] for x in ind if not x.get("niveaux")]
    bruts = [f'{x["id"]} (« {x.get("label", "")[:60]} »)' for x in ind if IDENTIFIANT.search(x.get("label") or "")]
    labs = [x.get("label") for x in ind]
    memes = sorted({l_ for l_ in labs if l_ and labs.count(l_) > 1})
    for titre, ls in (("Indicateurs en double", doubles), ("Indicateurs sans donnée à aucun niveau", vides),
                      ("Indicateurs dont le libellé laisse voir un identifiant du code", bruts),
                      ("Indicateurs différents sous le même libellé", memes)):
        c.note(20 if ls else 0, f"{titre}, " + ("; ".join(ls[:8]) + (" ..." if len(ls) > 8 else "") if ls else "aucun"))
    sys.path.insert(0, str(RACINE))
    from pipeline import config
    faits = {x.get("theme") for x in data.get("croisements_bases") or []}
    attendus = []
    for _xa, _yb, theme, q in config.CROISEMENTS:
        if theme not in attendus:
            attendus.append(theme)
    manquants = [t for t in attendus if t not in faits]
    c.note(10 if manquants else 0, "Questions de croisement sans résultat, "
           + (", ".join(manquants) if manquants else f"aucune sur {len(attendus)}"))
    # chiffres des rapports confrontés aux tableaux publiés (demande du 13 octobre 2026)
    sys.path.insert(0, str(RACINE / "outils"))
    import coherence_rapports
    ecarts = coherence_rapports.controler(version)
    c.note(20 if ecarts else 0, "Chiffres des rapports différents des tableaux, "
           + ("; ".join(ecarts[:6]) + (f" ... ({len(ecarts)} en tout)" if len(ecarts) > 6 else "") if ecarts
              else "aucun"))


RPPS = re.compile(r"(?<![\d.,])10\d{9}(?![\d.,])")   # identifiant RPPS, onze chiffres commençant par 10
# empreintes des figures (« histogrammes.svg#h » suivi de douze caractères hexadécimaux), retirées avant la recherche : une empreinte n'est pas un
# identifiant, et le contrôle garde toute sa force ailleurs (fausse alerte du 19 décembre 2026)
EMPREINTE = re.compile(r"(?:#|id=\")h[0-9a-f]{12}\b")


def cherche_rpps(texte: str):
    """Premier identifiant RPPS possible du texte, hors empreintes de figure, ou None."""
    return RPPS.search(EMPREINTE.sub(" ", texte))


def verifier_site(c: Compte):
    sys.path.insert(0, str(RACINE))
    from pipeline import dossier_domaines as DD
    # aucune donnée personnelle ne doit partir en ligne, ni identifiant RPPS ; le dossier complet lu avec ses domaines,
    # servis à part dans un fichier compressé (point 7, plan B)
    for f in SITE.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".csv", ".json", ".js", ".md", ".txt") and "prototype" not in str(f):
            m = cherche_rpps(DD.lire(f) if f.suffix == ".html" else f.read_text(encoding="utf-8", errors="ignore"))
            if m:
                c.note(20, f"Ce qui ressemble à un identifiant RPPS ({m.group()}) figure dans {f.relative_to(SITE)}")
    for p in PAGES:
        if not (SITE / p).exists():
            c.note(20, f"Page du site absente, {p}")
    for f in SITE.rglob("*.html"):
        # une page de redirection vers l'adresse datée (rapports par territoire, audit du 30 octobre 2026, point I13)
        # est courte par construction ; elle doit seulement mener à une page qui existe
        if f.stat().st_size < 500:
            t = f.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'http-equiv="refresh" content="0; url=([^"]+)"', t)
            if m and (f.parent / m.group(1)).exists():
                continue
            c.note(20, f"Page du site presque vide, {f.relative_to(SITE)}")


def main(args):
    vs = versions()
    if len(args) == 2:
        avant, apres = RESULTATS / args[0], RESULTATS / args[1]
    else:
        apres = vs[-1]
        publiee = json.loads(PUBLICATION.read_text(encoding="utf-8-sig")).get("version") if PUBLICATION.exists() else None
        avant = RESULTATS / publiee if publiee and (RESULTATS / publiee).exists() and publiee != apres.name else (
            vs[-2] if len(vs) > 1 else None)
    c = Compte()
    if avant is None:
        c.note(0, "Première version, rien à comparer")
    else:
        comparer(avant, apres, c)
    verifier_site(c)
    JOURNAUX.mkdir(parents=True, exist_ok=True)
    sortie = JOURNAUX / f"comparaison_{datetime.now():%Y-%m-%d_%H%M}.md"
    verdict = {0: "Rien d'anormal, la publication peut se faire.",
               10: "Des écarts sont à regarder, la publication attend la validation.",
               20: "Problème bloquant, rien n'est publié."}[c.niveau]
    texte = [f"# Comparaison avant publication, {datetime.now():%d/%m/%Y %H:%M}", "",
             f"Version précédente, {avant.name if avant else 'aucune'}. Nouvelle version, {apres.name}.", "",
             f"**{verdict}**", ""]
    for niveau in ("bloquant", "à regarder", "info"):
        ls = [t for n, t in c.lignes if n == niveau]
        if ls:
            texte += [f"## {niveau.capitalize()}", ""] + [f"- {t}" for t in ls] + [""]
    sortie.write_text("\n".join(texte), encoding="utf-8")
    print("\n".join(texte))
    print(f"Compte rendu, {sortie}")
    return c.niveau


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
