"""RPPS, extraction en libre accès de l'Annuaire Santé (Agence du numérique en santé).
Trois fichiers, l'activité (une ligne par situation d'exercice), les savoir-faire, les diplômes."""
from __future__ import annotations

import csv
import re
from pathlib import Path

import pandas as pd

from .. import config
from ..util import (JOURNAL, entier_fr, choisir_ressource, date_version, detecter_separateur, lire_meta, log, norm,
                    premiere_ligne, ressources_datagouv, telecharger, trouver_colonne)

FICHIERS = {k: config.BRUT / f"rpps_{k}.txt" for k in config.RPPS_RESSOURCES}


def telecharger_tout(hors_ligne=False, rafraichir=False) -> dict[str, Path]:
    fichiers = _telecharger_tout(hors_ligne, rafraichir)
    # archive hebdomadaire de l'extraction brute (12 décembre 2026, mensuelle avant), sur le PC seulement, pour recalculer
    # une date passée (26 octobre 2026)
    try:
        from ..photographies import archiver_rpps
        archiver_rpps(fichiers)
    except Exception as e:  # noqa: BLE001
        JOURNAL.note("Archive hebdomadaire du RPPS", f"non faite ({e.__class__.__name__}: {e})")
    return fichiers


def _telecharger_tout(hors_ligne=False, rafraichir=False) -> dict[str, Path]:
    if hors_ligne:
        manquants = [str(p) for p in FICHIERS.values() if not p.exists()]
        if manquants:
            raise FileNotFoundError("Fichiers RPPS absents : " + ", ".join(manquants))
        return dict(FICHIERS)
    res = ressources_datagouv(config.RPPS_DATASET)
    choisis = {k: choisir_ressource(res, m) for k, m in config.RPPS_RESSOURCES.items()}
    if not all(choisis.values()):
        # Repli : les titres ne permettent pas d'identifier les fichiers, on se fie aux tailles.
        txt = sorted([r for r in res if r["format"] in ("txt", "csv", "")], key=lambda r: -(r["taille"] or 0))
        if len(txt) < 3:
            raise RuntimeError("Jeu RPPS sur data.gouv : moins de trois fichiers trouvés, structure inattendue.")
        log.warning("Ressources RPPS identifiées par taille (titres non reconnus).")
        choisis = {"activite": txt[0], "diplomes": txt[1], "savoirfaire": txt[2]}
    for k, r in choisis.items():
        telecharger(r["url"], FICHIERS[k], "rpps", rafraichir, taille_min=10_000_000 if k == "activite" else 100_000,
                    extra_meta={"titre": r["titre"], "maj_source": r["maj"]})
    return dict(FICHIERS)


def _lecteur(chemin: Path, colonnes: list[str], sep: str, taille=400_000):
    return pd.read_csv(chemin, sep=sep, dtype=str, usecols=colonnes, quoting=csv.QUOTE_NONE,
                       encoding="utf-8-sig", encoding_errors="replace", keep_default_na=False,
                       chunksize=taille, on_bad_lines="warn", engine="c", index_col=False)


def _entete(chemin: Path):
    ligne = premiere_ligne(chemin)
    sep = detecter_separateur(ligne)
    cols = [c for c in ligne.split(sep)]
    return sep, cols


def _mode(serie: pd.Series) -> pd.Series:
    n = serie.map(norm)
    return n.map(lambda s: "lib" if s.startswith("lib") else ("sal" if s.startswith("sal") else "aut"))


# ---------------------------------------------------------------- classement des professions
def classer_profession(libelle: str):
    n = norm(libelle)
    for motif, pid, lab, grp, fam in config.PROFESSIONS:
        if re.search(motif, n):
            return pid, lab, grp, fam
    if re.search(r"\bmedecin\b", n):
        return None  # traité via les savoir-faire
    lab = (libelle or "Profession non renseignée").strip() or "Profession non renseignée"
    return (norm(lab).replace(" ", "_") or "inconnue", lab) + config.GROUPE_AUTRES


def classer_medecin(savoirs: str):
    n = norm(savoirs)
    if not n:
        return config.MEDECIN_INCONNU
    for motif, pid, lab, grp, fam in config.SPECIALITES_MEDECINS:
        if re.search(motif, n):
            return pid, lab, grp, fam
    return config.MEDECIN_AUTRE


def qualifications_medecin(savoirs: str) -> list[str]:
    """Identifiants des qualifications complémentaires repérées dans l'ensemble des savoir-faire."""
    n = norm(savoirs)
    return [qid for motif, qid, _lab, _fam in config.QUALIFICATIONS_MEDECINS if re.search(motif, n)]


def specialites_medecins(chemin: Path | None, ids: set) -> tuple[dict, dict]:
    """Deux dictionnaires identifiant -> libellés concaténés, l'un pour la spécialité ordinale,
    l'autre pour tous les savoir-faire (qualifications complémentaires)."""
    if chemin is None or not chemin.exists():
        return {}, {}
    sep, cols = _entete(chemin)
    c_id = trouver_colonne(cols, [r"^identification nationale pp$", r"^identifiant pp$"], nom="identifiant")
    c_type = trouver_colonne(cols, [r"^libelle type savoir faire$", r"^code type savoir faire$"], False)
    c_lib = trouver_colonne(cols, [r"^libelle savoir faire$"], nom="libellé savoir-faire")
    usecols = [c for c in [c_id, c_type, c_lib] if c]
    morceaux, tous = [], []
    for ch in _lecteur(chemin, usecols, sep):
        ch = ch[ch[c_id].isin(ids)]
        tous.append(ch[[c_id, c_lib]])
        if c_type:
            t = ch[c_type].map(norm)
            # La spécialité est la spécialité ordinale (S). À défaut, la compétence exclusive (CEX, environ
            # 750 gynécologues médicaux sans spécialité ordinale) puis la qualification PAC, comme le fait la
            # DREES (vérifié le 5 octobre 2026). Les autres types servent aux qualifications complémentaires.
            rang = pd.Series(9, index=ch.index)
            rang[t.str.contains("qualification pac") | (t == "pac")] = 2
            rang[t.str.contains("competence exclusive") | (t == "cex")] = 1
            rang[t.str.contains("specialite ordinale") | (t == "s")] = 0
            ch = ch.assign(_rang=rang)[rang < 9]
            ch = ch[ch["_rang"] == ch.groupby(c_id)["_rang"].transform("min")]
        else:
            ch = ch.assign(_rang=0)
        morceaux.append(ch[[c_id, c_lib, "_rang"]])
    if not morceaux:
        return {}, {}

    def joindre(parts, par_rang=False):
        sf = pd.concat(parts)
        if par_rang:   # un même médecin peut figurer dans deux morceaux du fichier
            sf = sf[sf["_rang"] == sf.groupby(c_id)["_rang"].transform("min")]
        return sf.groupby(c_id)[c_lib].agg(lambda s: " ; ".join(sorted(set(s)))).to_dict()
    return joindre(morceaux, par_rang=True), joindre(tous)


# ---------------------------------------------------------------- activités
def _inscrits(ins, act):
    """Par libellé de profession du RPPS, personnes inscrites (hors étudiants) et personnes ayant au moins une
    activité déclarée. Le fichier ne dit rien des inscrits sans activité (ni lieu, ni âge, ni date), on ne peut donc
    pas dire qu'ils n'exercent pas (retraite, autre métier, congé ou activité non déclarée). Demande du
    5 octobre 2026, publié comme tableau de contrôle."""
    exclus = ins["prof_lib"].map(norm).str.contains("|".join(config.PROFESSIONS_EXCLUES))         if config.PROFESSIONS_EXCLUES else pd.Series(False, index=ins.index)
    ins = ins[~exclus & (ins["prof_lib"] != "")]
    t = pd.DataFrame({"inscrits": ins.groupby("prof_lib")["id"].nunique(),
                      "avec_activite": act.groupby("prof_lib")["id"].nunique()}).fillna(0).astype(int)
    t = t[t["inscrits"] > 0]
    t["sans_activite_declaree"] = t["inscrits"] - t["avec_activite"]
    t["part_sans_activite_declaree"] = t["sans_activite_declaree"] / t["inscrits"]
    t = t.rename_axis("libelle_rpps").reset_index().sort_values("inscrits", ascending=False)
    psy = t[t["libelle_rpps"].map(norm) == "psychologue"]
    if len(psy):
        JOURNAL.controle("Psychologues inscrits au RPPS sans activité déclarée",
                         f"{int(psy['sans_activite_declaree'].iloc[0])} sur {int(psy['inscrits'].iloc[0])} inscrits")
    return t


# métadonnées de l'extraction effectivement lue, notées avant la lecture : la tâche planifiée peut remplacer le fichier
# pendant une exécution, et la date relue à la fin serait celle d'une autre extraction (incident du 29 octobre 2026)
META_LUE: dict = {}


SIEGE_MIN = 100      # personnes d'une même profession déclarées par une structure sans numéro FINESS...
SIEGE_PART = 0.2     # ... et plus d'une pour cinq habitants de la commune
# sièges reconnus, (commune, profession) et un mot de la raison sociale : seuls ceux-là sortent des territoires. Un
# autre candidat reste dans sa commune et est signalé, à regarder avant d'être ajouté ici : des hôpitaux déclarent
# aussi des soignants sans FINESS (relecture indépendante du 9 novembre 2026, CH de la région de Saint-Omer)
SIEGES_ATTENDUS = {("79057", "infirmier"): "ASALEE"}
SOINS = re.compile(r"\b(?:CH|CHU|CHR|CHS|CHI|HOPITAL|HÔPITAL|HOSPITALI\w*|CLINIQUE|CENTRE HOSPITALIER|EPSM|GHU|GHT)\b", re.I)


def sieges(act: pd.DataFrame, ref) -> pd.DataFrame:
    """Sièges déclarants : une structure sans numéro FINESS qui déclare dans une commune au moins SIEGE_MIN personnes
    d'une même profession, plus d'une pour cinq habitants. Remarque du 9 novembre 2026 (« Rodez, un nombre
    d'infirmiers très au-dessus, peut-être ailleurs ») : l'association ASALEE déclare 1 409 infirmiers à son siège de
    Brioux-sur-Boutonne (1 440 habitants), alors qu'ils exercent dans des cabinets de médecine générale de toute la
    France, et la CC Mellois en Poitou comptait 336 infirmiers pour 10 000 habitants, la plus forte densité du pays. Les
    hôpitaux et cliniques (raison sociale) n'en sont jamais. Renvoie (com, rs, prof, n, population, attendu)."""
    a = act[act["com"].notna()]
    fin = a["finess"].astype(str).str.strip() if "finess" in a else pd.Series("", index=a.index)
    a = a[fin.isin(["", "nan", "None", "<NA>"])]
    g = a.groupby([a["com"].astype(str), a["rs"].astype(str), a["prof"].astype(str)])["id"].nunique()
    g = g[g >= SIEGE_MIN].rename("n").reset_index()
    pop = ref.communes.set_index("code")["pop"].astype(float)
    g["population"] = g["com"].map(pop)
    g = g[(g["n"] > SIEGE_PART * g["population"].fillna(0)) & ~g["rs"].str.contains(SOINS)].reset_index(drop=True)
    g["attendu"] = [mot.upper() in rs.upper() if (mot := SIEGES_ATTENDUS.get((c, pr))) else False
                    for c, rs, pr in zip(g["com"], g["rs"], g["prof"])]
    return g


def retirer_sieges(act: pd.DataFrame, ref) -> pd.DataFrame:
    """Les activités déclarées à un siège (sieges) n'ont pas de lieu d'exercice connu : elles restent dans l'effectif
    national, jamais dans un territoire, comme les activités sans lieu fixe (build.parcours, « sans_lieu »)."""
    s = sieges(act, ref)
    for r in s[~s["attendu"]].itertuples():
        JOURNAL.note("Répertoire RPPS", f"siège déclarant possible, laissé dans sa commune, à regarder : {r.rs}, "
                     f"{r.prof}, {entier_fr(int(r.n))} personnes déclarées à {nom_commune(ref, r.com)}")
    s = s[s["attendu"]]
    if s.empty:
        JOURNAL.controle("Sièges déclarants retirés des territoires (structure sans FINESS, au moins 100 personnes d'une "
                         "profession, plus d'une pour cinq habitants)", "aucun")
        return act
    cle = set(zip(s["com"], s["rs"], s["prof"]))
    fin = act["finess"].astype(str).str.strip() if "finess" in act else pd.Series("", index=act.index)
    m = pd.Series([k in cle for k in zip(act["com"].astype(str), act["rs"].astype(str), act["prof"].astype(str))],
                  index=act.index) & fin.isin(["", "nan", "None", "<NA>"])
    act = act.copy()
    act["com"] = act["com"].astype(object).where(~m, None)
    JOURNAL.controle("Sièges déclarants retirés des territoires (structure sans FINESS, au moins 100 personnes d'une "
                     "profession, plus d'une pour cinq habitants), comptés au national seulement",
                     "; ".join(f"{r.rs}, {r.prof}, {entier_fr(int(r.n))} personnes déclarées à {nom_commune(ref, r.com)}"
                               for r in s.itertuples()))
    return act


def nom_commune(ref, code: str) -> str:
    n = ref.communes.set_index("code")["nom"].get(code) if "nom" in ref.communes else None
    return f"{n} ({code[:2]})" if n else code


_CACHE_MOTS: dict[str, frozenset] = {}


def _mots(x) -> frozenset:
    """Mots de trois lettres ou plus d'un nom ou d'une raison sociale, sans accents ni ponctuation."""
    x = x if isinstance(x, str) else ""
    if x not in _CACHE_MOTS:
        _CACHE_MOTS[x] = frozenset(m for m in re.split(r"[^a-z0-9]+", norm(x)) if len(m) >= 3)
    return _CACHE_MOTS[x]


def _dep_commune(code) -> str:
    code = code if isinstance(code, str) else ""
    return code[:3] if code[:2] in ("97", "98") else code[:2]


def _rs_nomme(rs: pd.Series, nom: pd.Series) -> pd.Series:
    """Vrai quand la raison sociale de l'activité contient le nom d'exercice du professionnel qui la déclare (tous les
    mots de trois lettres ou plus de son nom) : « SELARL PHARMACIE DUPONT » déclarée par M. Dupont. Le nom n'est ni gardé
    ni écrit, seul ce booléen l'est."""
    return pd.Series([bool(mn) and mn <= _mots(r) for r, mn in zip(rs, map(_mots, nom))], index=rs.index)


def _rs_nommee_dans_dep(rs: pd.Series, com: pd.Series, noms_dep: dict) -> pd.Series:
    """Vrai quand la raison sociale contient le nom entier d'un professionnel qui exerce dans le même département,
    quelle que soit la façon dont lui-même écrit la structure (espaces, ponctuation, « SELARL » ajouté, autre
    structure) : la comparaison de la seule activité qui déclare la raison sociale en laissait passer (audit du 17
    novembre 2026). noms_dep, département -> ensembles des mots des noms, gardé en mémoire le temps de la lecture."""
    from collections import Counter
    from itertools import combinations
    paires = pd.DataFrame({"rs": rs.values, "dep": com.map(_dep_commune).values})
    uniques = paires.drop_duplicates()
    uniques = uniques[uniques["rs"].astype(str).str.strip() != ""]
    # un nom fait de mots courants des raisons sociales (« Centre », « Dame », « Parc », « Martin » de Saint-Martin)
    # n'est pas retenu : il retirerait des centaines d'établissements qui n'ont rien à voir avec la personne
    freq = Counter(m for r in uniques["rs"].drop_duplicates() for m in _mots(r))
    oui = set()
    for r, d in zip(uniques["rs"], uniques["dep"]):
        noms = noms_dep.get(d)
        if not noms:
            continue
        m = sorted(_mots(r))
        if any(frozenset(c) in noms and min(freq[x] for x in c) < config.RS_NOM_MOT_RARE
               for k in range(1, min(3, len(m)) + 1) for c in combinations(m, k)):
            oui.add((r, d))
    return pd.Series([(r, d) in oui for r, d in zip(paires["rs"], paires["dep"])], index=rs.index)


def hors_champ(code_commune: pd.Series) -> pd.Series:
    """Vrai pour une activité déclarée dans une collectivité d'outre-mer que le référentiel ne garde pas
    (Saint-Pierre-et-Miquelon 975, Saint-Barthélemy 977, Saint-Martin 978, collectivités du Pacifique 98x), d'après le
    code commune saisi : la commune y reste vide après ref.resoudre, et la population de la France ne les compte pas
    (audit du 16 décembre 2026)."""
    c = code_commune.fillna("").astype(str).str.strip()
    return (c.str.match(r"^9[78]\d") & ~c.str[:3].isin(config.DEPS_DROM)).astype(bool)


def lire_activites(fichiers: dict, ref) -> tuple[pd.DataFrame, pd.DataFrame]:
    chemin = fichiers["activite"]
    META_LUE.clear()
    META_LUE.update(lire_meta(chemin))
    sep, cols = _entete(chemin)
    C = {
        "id": trouver_colonne(cols, [r"^identification nationale pp$", r"^identifiant pp$"], nom="identifiant"),
        "prof": trouver_colonne(cols, [r"^libelle profession$"], nom="libellé profession"),
        "cat": trouver_colonne(cols, [r"^libelle categorie professionnelle$"], False),
        "mode": trouver_colonne(cols, [r"^libelle mode (d )?exercice$"], nom="mode d'exercice"),
        "secteur": trouver_colonne(cols, [r"^libelle secteur d ?activite$"], False),
        "finess": trouver_colonne(cols, [r"^numero finess site$"], False),
        "com": trouver_colonne(cols, [r"^code commune coord structure$"], nom="code commune"),
        "cp": trouver_colonne(cols, [r"^code postal coord structure$"], False),
        "rs": trouver_colonne(cols, [r"^raison sociale site$"], False),
        "sf": trouver_colonne(cols, [r"^libelle savoir faire$"], False),
        "struct": trouver_colonne(cols, [r"^identifiant technique de la structure$"], False),
        "civ": trouver_colonne(cols, [r"^code civilite$"], False),
        # lu seulement pour savoir si la raison sociale contient le nom du professionnel (cabinet, société d'exercice,
        # officine à son nom), jamais gardé ni écrit (règles du projet, partie 3)
        "nom": trouver_colonne(cols, [r"^nom d ?exercice$"], False),
    }
    log.info("RPPS activité, colonnes retenues : %s", {k: v for k, v in C.items() if v})
    usecols = sorted({v for v in C.values() if v})
    morceaux, inscrits, n_lu, n_etud, n_sans = [], [], 0, 0, 0
    noms_dep: dict[str, set] = {}
    for ch in _lecteur(chemin, usecols, sep):
        n_lu += len(ch)
        if C["cat"]:
            etud = ch[C["cat"]].map(norm).str.contains("etudiant")
            n_etud += int(etud.sum())
            ch = ch[~etud]
        # tous les inscrits (hors étudiants), pour le tableau des inscrits sans activité déclarée
        inscrits.append(pd.DataFrame({"id": ch[C["id"]].str.strip(), "prof_lib": ch[C["prof"]].str.strip()})
                        .drop_duplicates())
        # Lignes d'inscrits sans aucune situation d'exercice (ni structure, ni mode d'exercice).
        # Ce ne sont pas des activités, elles sont écartées.
        vide = ch[C["mode"]].str.strip() == ""
        vide &= (ch[C["struct"]].str.strip() == "") if C["struct"] else (ch[C["com"]].str.strip() == "")
        n_sans += int(vide.sum())
        ch = ch[~vide]
        out = pd.DataFrame({
            "id": ch[C["id"]].str.strip(),
            "prof_lib": ch[C["prof"]].str.strip(),
            "mode": _mode(ch[C["mode"]]),
            "secteur": ch[C["secteur"]].str.strip() if C["secteur"] else "",
            "finess": ch[C["finess"]].str.strip().str.zfill(9).where(ch[C["finess"]].str.strip() != "", "") if C["finess"] else "",
            "rs": ch[C["rs"]].str.strip() if C["rs"] else "",
            "sf_activite": ch[C["sf"]].str.strip() if C["sf"] else "",
            "avec_structure": (ch[C["struct"]].str.strip() != "") if C["struct"] else True,
            # civilité déclarée (Madame, Monsieur), seule approximation du sexe dans l'extraction publique
            "femme": ch[C["civ"]].map(norm).map({"mme": True, "mlle": True, "m": False}) if C["civ"] else None,
            "com": ref.resoudre(ch[C["com"]], ch[C["cp"]] if C["cp"] else pd.Series("", index=ch.index)),
            "hors_champ": hors_champ(ch[C["com"]]),
            "rs_nomme": (_rs_nomme(ch[C["rs"]], ch[C["nom"]]) if C["rs"] and C["nom"]
                         else pd.Series(False, index=ch.index)),
        })
        if C["nom"]:
            for d, mn in zip(out["com"].map(_dep_commune), ch[C["nom"]].map(_mots)):
                if mn and len(mn) <= 3:
                    noms_dep.setdefault(d, set()).add(mn)
        morceaux.append(out)
        log.info("  RPPS : %s lignes lues", f"{n_lu:,}".replace(",", " "))
    act = pd.concat(morceaux, ignore_index=True)
    if noms_dep:
        act["rs_nomme"] = act["rs_nomme"].astype(bool) | _rs_nommee_dans_dep(act["rs"], act["com"], noms_dep)
    # les noms ne servent qu'à ce booléen : ils ne sont ni gardés ni écrits (règles du projet, partie 3)
    noms_dep.clear()
    _CACHE_MOTS.clear()
    act.loc[act["secteur"] == "", "secteur"] = "Secteur non renseigné"

    exclus = act["prof_lib"].map(norm).str.contains("|".join(config.PROFESSIONS_EXCLUES)) \
        if config.PROFESSIONS_EXCLUES else pd.Series(False, index=act.index)
    if exclus.any():
        JOURNAL.controle("Lignes écartées car ne désignant pas une profession de soin",
                         f"{int(exclus.sum())} ({', '.join(sorted(act.loc[exclus, 'prof_lib'].unique()))})")
        act = act[~exclus].reset_index(drop=True)

    # classement des professions
    libs = act["prof_lib"].drop_duplicates()
    table = {lib: classer_profession(lib) for lib in libs}
    medecins_libs = [lib for lib, v in table.items() if v is None]
    est_med = act["prof_lib"].isin(medecins_libs)
    ids_med = set(act.loc[est_med, "id"])
    spec, savoirs = specialites_medecins(fichiers.get("savoirfaire"), ids_med)
    if not spec and est_med.any():
        log.warning("Aucune spécialité lue dans le fichier savoir-faire, repli sur la colonne du fichier activité.")
        spec = act[est_med].groupby("id")["sf_activite"].agg(lambda s: " ; ".join(sorted(set(s) - {""}))).to_dict()
        savoirs = spec
    cls_med = {i: classer_medecin(s) for i, s in spec.items()}
    pid = act["prof_lib"].map(lambda l: table[l][0] if table[l] else None)
    if est_med.any():
        pid[est_med] = act.loc[est_med, "id"].map(lambda i: cls_med.get(i, config.MEDECIN_INCONNU)[0])
    act["prof"] = pid
    vus = set(pid.dropna().unique())
    defs = [v for v in table.values() if v] + list(cls_med.values()) + [config.MEDECIN_INCONNU]
    professions = pd.DataFrame(defs, columns=["id", "libelle", "groupe", "famille"]).drop_duplicates("id")
    professions["nature"] = "profession"

    table_inscrits = _inscrits(pd.concat(inscrits).drop_duplicates(), act)

    meta = META_LUE
    localisees = act["com"].notna().mean()
    JOURNAL.note("RPPS activité", "ok", f"{n_lu} lignes lues, {n_etud} lignes d'étudiants écartées, "
                 f"{n_sans} lignes d'inscrits sans situation d'exercice écartées, "
                 f"{act['id'].nunique()} professionnels distincts", url=meta.get("url", ""),
                 date_donnees=date_version(meta), lignes=n_lu)
    JOURNAL.controle("Inscrits sans aucune situation d'exercice, écartés", f"{n_sans} lignes")
    JOURNAL.controle("Part des activités localisées dans une commune", f"{localisees:.1%}")
    if C["struct"]:
        s = act["avec_structure"]
        JOURNAL.controle("Part des activités avec lieu d'exercice localisées", f"{act.loc[s, 'com'].notna().mean():.1%}")
        JOURNAL.controle("Activités déclarées sans lieu d'exercice (remplacements, exercice sans site fixe)",
                         f"{int((~s).sum())} lignes, {(~s).mean():.1%}")
    if C["secteur"]:
        JOURNAL.controle("Part des activités avec secteur renseigné",
                         f"{(act['secteur'] != 'Secteur non renseigné').mean():.1%}")
    if est_med.any():
        JOURNAL.controle("Part des médecins avec spécialité identifiée",
                         f"{(act.loc[est_med, 'prof'] != config.MEDECIN_INCONNU[0]).mean():.1%}")

    # Qualifications complémentaires. Les activités des médecins concernés sont dupliquées sous
    # l'identifiant de la qualification, qui se compte ensuite comme une profession à part.
    # Ces comptages ne s'additionnent jamais aux professions (nature = « qualification »).
    quals = {}
    for i, s in savoirs.items():
        for q in qualifications_medecin(s):
            quals.setdefault(q, set()).add(i)
    ajouts, qdefs = [], []
    for _motif, qid, lab, fam in config.QUALIFICATIONS_MEDECINS:
        ids_q = quals.get(qid, set())
        if ids_q:
            ajouts.append(act[est_med & act["id"].isin(ids_q)].assign(prof=qid))
            qdefs.append((qid, lab, config.GROUPE_QUALIFICATIONS, fam, "qualification"))
            vus.add(qid)
        JOURNAL.controle(f"Médecins comptés dans « {lab} »", entier_fr(len(ids_q)))
    # Repère « médecins spécialistes, ensemble » (version 2, 11 octobre 2026), chaque médecin spécialiste compté une
    # fois, hors généralistes et médecins sans spécialité renseignée, comme dans les séries de la DREES. Il réunit les
    # spécialités et ne s'y ajoute pas (nature « ensemble »).
    eid, elab, egrp, efam, enat = config.ENSEMBLE_SPECIALISTES
    specialistes = est_med & ~act["prof"].isin(["medecin_generaliste", config.MEDECIN_INCONNU[0]])
    if specialistes.any():
        ajouts.append(act[specialistes].assign(prof=eid))
        qdefs.append((eid, elab, egrp, efam, enat))
        vus.add(eid)
        JOURNAL.controle("Médecins spécialistes, ensemble (hors généralistes)",
                         entier_fr(act.loc[specialistes, "id"].nunique()))
    if qdefs:
        professions = pd.concat([professions, pd.DataFrame(
            qdefs, columns=["id", "libelle", "groupe", "famille", "nature"])], ignore_index=True)
        act = pd.concat([act] + ajouts, ignore_index=True)
    ordre_famille = {f: i for i, f in enumerate(config.FAMILLES)}
    professions = (professions[professions["id"].isin(vus)]
                   .assign(_o=lambda d: d["famille"].map(ordre_famille))
                   .sort_values(["_o", "nature", "groupe", "libelle"]).drop(columns="_o").reset_index(drop=True))
    act = retirer_sieges(act, ref)
    act = act.drop(columns=["prof_lib", "sf_activite", "avec_structure"])
    for c in ["mode", "secteur", "prof", "com"]:
        act[c] = act[c].astype("category")
    professions.attrs["inscrits"] = table_inscrits
    return act, professions


def diplomes_psychologues(fichiers: dict, ids: set) -> pd.DataFrame | None:
    """Répartition des diplômes déclarés par les psychologues (libellé et année)."""
    chemin = fichiers.get("diplomes")
    if not chemin or not Path(chemin).exists():
        return None
    sep, cols = _entete(chemin)
    c_id = trouver_colonne(cols, [r"^identification nationale pp$", r"^identifiant pp$"], False)
    c_lib = trouver_colonne(cols, [r"^libelle diplome$", r"libelle.*diplome"], False)
    c_date = trouver_colonne(cols, [r"date.*(obtention|diplome)", r"^annee"], False)
    if not (c_id and c_lib):
        JOURNAL.note("RPPS diplômes", "ignoré", "colonnes identifiant ou libellé introuvables")
        return None
    usecols = [c for c in [c_id, c_lib, c_date] if c]
    morceaux = [ch[ch[c_id].isin(ids)] for ch in _lecteur(chemin, usecols, sep)]
    d = pd.concat(morceaux) if morceaux else pd.DataFrame(columns=usecols)
    d["annee"] = d[c_date].str.extract(r"((?:19|20)\d\d)")[0] if c_date else None
    out = d.groupby([c_lib, "annee"], dropna=False)[c_id].nunique().reset_index()
    out.columns = ["diplome", "annee", "psychologues"]
    JOURNAL.note("RPPS diplômes", "ok", f"{d[c_id].nunique()} psychologues avec au moins un diplôme renseigné",
                 url=lire_meta(chemin).get("url", ""), date_donnees=date_version(lire_meta(chemin)))
    return out.sort_values("psychologues", ascending=False)
