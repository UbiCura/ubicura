"""Contrôle complet en une commande : décisions, mise en page, PDF des rapports, tests (méthode de travail, 6 novembre
2026 ; point 2 de la feuille de route, 6 décembre 2026 ; PDF ajoutés le 9 décembre 2026).

    .\\.venv\\Scripts\\python.exe outils\\controle_complet.py                      # les quatre parties
    .\\.venv\\Scripts\\python.exe outils\\controle_complet.py --parties decisions,tests
    .\\.venv\\Scripts\\python.exe outils\\controle_complet.py --memoire   # entre deux publications seulement

Sans --memoire, le contrôle des décisions recontrôle toutes les pages : c'est la règle avant toute publication et avant
de montrer un travail fini (règles du projet, partie 4).

Refuse de commencer sous config.MEMOIRE_LIBRE_MIN_GO de mémoire libre (règles du projet, partie 2), code 2. Chaque partie tourne
dans son propre processus, comme lancée à la main ; une partie en échec n'arrête pas les suivantes. Sortie complète dans
donnees/journaux/controle_complet_<AAAA-MM-JJ_HHMMSS>.txt, durées dans donnees/journaux/chrono_controle_complet_*.csv.
Code 0 seulement si toutes les parties réussissent."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from pipeline import config  # noqa: E402
from pipeline.chrono import Chrono, memoire_libre_go  # noqa: E402
from pipeline.util import execution_en_cours  # noqa: E402

PARTIES = ("decisions", "mise_en_page", "pdf", "tests")
SCRIPTS = {"decisions": RACINE / "outils" / "controle_decisions.py",
           "mise_en_page": RACINE / "outils" / "controle_mise_en_page.py",
           # les PDF des rapports de la dernière version (relecture des PDF du 9 décembre 2026)
           "pdf": RACINE / "outils" / "controle_pdf.py",
           "tests": RACINE / "tests" / "test_unitaires.py"}


def arguments(nom: str, memoire: bool = False) -> list[str]:
    """Options d'une partie : la mémoire des verdicts, pour le seul contrôle des décisions, et seulement si elle est
    demandée (jamais avant une publication ni avant de montrer un travail fini, règles du projet, partie 4)."""
    return ["--memoire"] if memoire and nom == "decisions" else []


def executer_partie(nom: str, journal: Path, memoire: bool = False) -> int:
    """Lance une partie dans son propre processus, ajoute sa sortie au journal et rend son code de sortie."""
    env = dict(os.environ, PYTHONUTF8="1")
    with journal.open("a", encoding="utf-8") as fh:
        fh.write(f"\n== {nom} {datetime.now():%H:%M:%S}\n")
        fh.flush()
        r = subprocess.run([sys.executable, str(SCRIPTS[nom]), *arguments(nom, memoire)], cwd=RACINE, env=env,
                           stdout=fh, stderr=subprocess.STDOUT)
        fh.write(f"code {r.returncode}\n")
    return r.returncode


def _derniere_ligne_utile(journal: Path, nom: str) -> str:
    """Le verdict de la partie : « Aucun défaut. », « N défaut(s). » ou le bilan des tests."""
    texte = journal.read_text(encoding="utf-8", errors="replace")
    partie = texte.rpartition(f"\n== {nom} ")[2].partition("\n== ")[0]   # jusqu'à la partie suivante
    for ligne in reversed(partie.splitlines()):
        if "défaut" in ligne or "tests réussis" in ligne or "échec(s)" in ligne:
            return ligne.strip()
    return ""


def lancer(parties: list[str] | None = None, memoire: bool = False) -> int:
    parties = list(parties or PARTIES)
    inconnues = [p for p in parties if p not in SCRIPTS]
    if inconnues:
        print(f"Parties inconnues : {', '.join(inconnues)} (possibles : {', '.join(PARTIES)})")
        return 2
    try:
        libre = memoire_libre_go()
    except Exception as e:  # noqa: BLE001 (sans mesure, on ne passe pas outre)
        print(f"Contrôle complet refusé : mémoire libre illisible ({type(e).__name__} {e}).")
        return 2
    if libre < config.MEMOIRE_LIBRE_MIN_GO:
        print(f"Contrôle complet refusé : {libre} Go de mémoire libre, il en faut au moins "
              f"{config.MEMOIRE_LIBRE_MIN_GO} (règles du projet, partie 2). Fermer d'abord les programmes lourds.")
        return 2
    calcul = execution_en_cours()
    if calcul:
        print(f"Contrôle complet refusé : un calcul est en cours (processus {calcul}), il écrit le site que le contrôle "
              "lirait (une seule exécution lourde à la fois, règles du projet, partie 2).")
        return 2
    dossier = config.DONNEES / "journaux"
    dossier.mkdir(parents=True, exist_ok=True)
    journal = dossier / f"controle_complet_{datetime.now():%Y-%m-%d_%H%M%S}.txt"
    journal.write_text(f"Contrôle complet, {', '.join(parties)}{', mémoire des verdicts' if memoire else ''}, {libre} Go libres au départ\n", encoding="utf-8")
    chrono = Chrono("controle_complet")
    bilan = []
    for nom in parties:
        t0 = time.perf_counter()
        with chrono.bloc(nom):
            code = executer_partie(nom, journal, memoire=memoire)
        bilan.append((nom, time.perf_counter() - t0, code))
    print(f"Contrôle complet ({libre} Go libres au départ), sortie complète dans {journal}")
    for nom, duree, code in bilan:
        etat = "réussi" if code == 0 else f"ÉCHEC (code {code})"
        print(f"  {nom:<13} {duree / 60:5.1f} min  {etat}  {_derniere_ligne_utile(journal, nom) if journal.exists() else ''}")
    return 0 if all(code == 0 for _, _, code in bilan) else 1


if __name__ == "__main__":
    choix = None
    if "--parties" in sys.argv:
        choix = sys.argv[sys.argv.index("--parties") + 1].split(",")
    sys.exit(lancer(choix, memoire="--memoire" in sys.argv))
