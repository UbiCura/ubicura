"""Relève hebdomadaire du RPPS : une photographie des comptes chaque semaine, sans exécution complète (constat du
1er novembre 2026 : trois photographies seulement en octobre, une par exécution complète, alors que la mémoire du
répertoire est promise chaque semaine). Lancée par la relève du courrier du matin (messagerie.py relever), dans un
processus à part pour ne pas la retarder.

Elle ne fait rien si une photographie a moins de six jours, si moins de 6 Go de mémoire sont libres (règle des
exécutions lourdes), ou si une autre exécution tient le verrou. Sinon elle télécharge l'extraction du RPPS (archive
mensuelle sans les noms comprise), compte les professionnels comme l'exécution complète (mêmes fonctions : lecture des
activités, périmètre élargi, agrégats) et écrit la photographie. Rien n'est publié. Une semaine manquante est signalée
par `controle`.

    python outils\\releve_rpps.py photographier [--forcer]   photographie si elle est due
    python outils\\releve_rpps.py controle                    semaines sans photographie depuis la première
    python outils\\releve_rpps.py recalculer --date AAAA-MM-JJ  refait la photographie d'une extraction archivée avec
                                                             les règles du jour (--toutes : chaque archive)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

INTERVALLE_JOURS = 6        # une photographie par semaine, avec un jour de marge
from pipeline import config as _config  # noqa: E402
from pipeline.chrono import memoire_libre_go  # noqa: E402,F401 (seule mesure du projet, 6 décembre 2026)

MEMOIRE_MIN_GO = _config.MEMOIRE_LIBRE_MIN_GO   # règles du projet, partie 2 : un seul seuil pour tout le projet


def derniere_photographie() -> dt.date | None:
    from pipeline import config
    f = config.RESULTATS / "historique" / "photographies" / "index.json"
    if not f.exists():
        return None
    dates = [i.get("date_rpps") for i in json.loads(f.read_text(encoding="utf-8"))]
    return max((dt.date.fromisoformat(d) for d in dates if d), default=None)


def due(derniere: dt.date | None, aujourd_hui: dt.date, memoire_go: float, forcer: bool = False) -> tuple[bool, str]:
    """Faut-il photographier aujourd'hui ? Renvoie la décision et sa raison, écrite telle quelle dans la relève."""
    if memoire_go < MEMOIRE_MIN_GO:
        return False, f"mémoire libre {memoire_go:.1f} Go, il en faut {MEMOIRE_MIN_GO:.0f} ; reportée à demain"
    if forcer or derniere is None:
        return True, "première photographie" if derniere is None else "forcée"
    ecart = (aujourd_hui - derniere).days
    if ecart < INTERVALLE_JOURS:
        return False, f"dernière photographie il y a {ecart} jour{'s' if ecart > 1 else ''}"
    return True, f"dernière photographie il y a {ecart} jours"


def semaines_manquantes(dates: list[dt.date], aujourd_hui: dt.date) -> list[dt.date]:
    """Lundis des semaines, depuis la première photographie, qui n'en ont aucune (la semaine en cours exceptée)."""
    if not dates:
        return []
    lundis = {d - dt.timedelta(days=d.weekday()) for d in dates}
    l, fin, manque = min(lundis), aujourd_hui - dt.timedelta(days=aujourd_hui.weekday()), []
    while l < fin:
        if l not in lundis:
            manque.append(l)
        l += dt.timedelta(days=7)
    return manque


def photographier(forcer: bool = False) -> str:
    """Photographie due ou raison de ne pas la prendre, en une ligne."""
    ok, raison = due(derniere_photographie(), dt.date.today(), memoire_libre_go(), forcer)
    if not ok:
        return f"Relève du RPPS : rien à faire ({raison})."
    import run
    # finess et referentiel sont dans pipeline.sources : l'import d'origine (1er novembre 2026) échouait à chaque relève,
    # et aucune photographie hebdomadaire n'a été prise par cette voie (constat du 12 novembre 2026)
    from pipeline import build, photographies
    from pipeline.sources import finess, referentiel, rpps
    with run.verrou_execution():
        ref = referentiel.charger(True, False)
        fichiers = rpps.telecharger_tout(False, False)
        act, professions = rpps.lire_activites(fichiers, ref)
        fin = finess.charger(True, False)
        act, professions = build.perimetre_elargi(act, fin, professions)
        agg = build.agreger(act, ref, fin, None)
        entree = photographies.ecrire(agg, dt.date.today().isoformat())
    if not entree:
        return "Relève du RPPS : photographie non écrite (date de l'extraction inconnue)."
    return f"Relève du RPPS : photographie de l'extraction du {entree['date_rpps']} ({entree['lignes']} lignes, {raison})."


def membres_archive(archive: Path) -> dict[str, str]:
    """Fichiers du RPPS (activite, diplomes, savoirfaire) que contient une archive hebdomadaire."""
    import zipfile
    from pipeline import config
    with zipfile.ZipFile(archive) as z:
        noms = set(z.namelist())
    return {k: f"rpps_{k}.txt" for k in config.RPPS_RESSOURCES if f"rpps_{k}.txt" in noms}


def recalculer(date_rpps: str, memoire_go: float | None = None) -> str:
    """Photographie de l'extraction archivée du jour date_rpps, recalculée avec les règles du jour (12 décembre 2026),
    pour que la série chronologique se compare à elle-même. L'archive est décompressée dans un dossier temporaire du
    projet, effacé ensuite ; le référentiel et FINESS sont ceux du cache, comme pour la relève."""
    import tempfile
    import zipfile
    from pipeline import config, photographies
    memoire = memoire_libre_go() if memoire_go is None else memoire_go
    if memoire < MEMOIRE_MIN_GO:
        return (f"Recalcul du RPPS refusé, {memoire:.1f} Go de mémoire libre pour {MEMOIRE_MIN_GO} Go demandés "
                "(une seule exécution lourde à la fois).")
    archive = photographies.ARCHIVES_RPPS / f"rpps_{date_rpps}.zip"
    if not archive.exists():
        return f"Recalcul du RPPS impossible : aucune archive de l'extraction du {date_rpps}."
    membres = membres_archive(archive)
    if set(membres) != set(config.RPPS_RESSOURCES):
        return f"Recalcul du RPPS impossible : l'archive {archive.name} n'a pas ses trois fichiers."
    import run
    from pipeline import build
    from pipeline.sources import finess, referentiel, rpps
    with run.verrou_execution(), tempfile.TemporaryDirectory(dir=config.DONNEES, prefix="recalcul_rpps_") as d:
        with zipfile.ZipFile(archive) as z:
            z.extractall(d)
        fichiers = {k: Path(d) / n for k, n in membres.items()}
        ref = referentiel.charger(True, False)
        act, professions = rpps.lire_activites(fichiers, ref)
        fin = finess.charger(True, False)
        act, professions = build.perimetre_elargi(act, fin, professions)
        agg = build.agreger(act, ref, fin, None)
        entree = photographies.ecrire(agg, dt.date.today().isoformat(), depuis_archive=archive.name)
    if not entree or entree["date_rpps"] != date_rpps:
        return f"Recalcul du RPPS : la date lue dans l'archive {archive.name} ne correspond pas, vérifier l'index."
    return f"Photographie de l'extraction du {date_rpps} recalculée avec les règles du jour ({entree['lignes']} lignes)."


def lancer_en_fond() -> None:
    """Pour la relève du courrier : vérifie seulement si la photographie est due, puis la confie à un processus à part
    (le téléchargement et le comptage prennent de longues minutes). N'échoue jamais."""
    try:
        ok, raison = due(derniere_photographie(), dt.date.today(), memoire_libre_go())
    except Exception as e:  # noqa: BLE001
        print(f"Relève du RPPS impossible ({e.__class__.__name__}).")
        return
    if not ok:
        return
    journal = RACINE / "donnees" / "releve_rpps.log"
    try:
        with open(journal, "a", encoding="utf-8") as sortie:
            subprocess.Popen([sys.executable, str(Path(__file__)), "photographier"], cwd=RACINE, stdout=sortie,
                             stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        print(f"Relève du RPPS lancée en fond ({raison}), suivi dans {journal.name}.")
    except OSError as e:
        print(f"Relève du RPPS non lancée ({e}).")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    s = p.add_subparsers(dest="cmd", required=True)
    ph = s.add_parser("photographier")
    ph.add_argument("--forcer", action="store_true")
    s.add_parser("controle")
    rc = s.add_parser("recalculer")
    rc.add_argument("--date", help="date de l'extraction archivée (AAAA-MM-JJ)")
    rc.add_argument("--toutes", action="store_true", help="chaque extraction archivée")
    a = p.parse_args(argv)
    if a.cmd == "photographier":
        print(photographier(a.forcer))
        return 0
    if a.cmd == "recalculer":
        from pipeline import photographies
        dates = ([f.stem.split("_")[1] for f in sorted(photographies.ARCHIVES_RPPS.glob("rpps_*.zip"))] if a.toutes
                 else [a.date] if a.date else [])
        if not dates:
            print("Donner --date AAAA-MM-JJ ou --toutes.")
            return 2
        sorties = [recalculer(d) for d in dates]
        print("\n".join(sorties))
        return 0 if all(s.startswith("Photographie") for s in sorties) else 1
    from pipeline import config
    f = config.RESULTATS / "historique" / "photographies" / "index.json"
    dates = [dt.date.fromisoformat(i["date_rpps"]) for i in json.loads(f.read_text(encoding="utf-8"))] if f.exists() else []
    manque = semaines_manquantes(dates, dt.date.today())
    print("Aucune semaine manquante." if not manque else
          f"{len(manque)} semaine(s) sans photographie du RPPS : " + ", ".join(l.strftime("%d/%m/%Y") for l in manque))
    return 1 if manque else 0


if __name__ == "__main__":
    sys.exit(main())
