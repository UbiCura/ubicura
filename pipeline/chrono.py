"""Chronométrage du calcul, de la construction et du contrôle complet (point 2 de la feuille de route, conception du
6 décembre 2026, docs/superpowers/specs/2026-12-06-calcul-par-etapes-design.md).

Une ligne par bloc mesuré, écrite aussitôt dans donnees/journaux/chrono_<partie>_<AAAA-MM-JJ_HHMMSS>.csv :
partie;nom;debut;duree_s;memoire_libre_go. Ces fichiers ne sont jamais publiés."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ENTETE = "partie;nom;debut;duree_s;memoire_libre_go\n"


def memoire_libre_go() -> float:
    """Mémoire disponible de la machine, en Go (Gio, comme le Gestionnaire des tâches), à une décimale. Seule mesure du
    projet, pour le contrôle complet comme pour le relevé du RPPS (relecture du 6 décembre 2026)."""
    import psutil
    return round(psutil.virtual_memory().available / 1024 ** 3, 1)


class Chrono:
    def __init__(self, partie: str, dossier: Path | None = None):
        if dossier is None:
            from . import config
            dossier = config.DONNEES / "journaux"
        dossier = Path(dossier)
        self.partie = partie
        self.fichier = dossier / f"chrono_{partie}_{datetime.now():%Y-%m-%d_%H%M%S}.csv"
        self._verrou = threading.Lock()
        self._dernier = time.perf_counter()
        try:
            dossier.mkdir(parents=True, exist_ok=True)
            self.fichier.write_text(ENTETE, encoding="utf-8")
        except OSError:   # la mesure n'arrête jamais ce qu'elle mesure (relecture du 6 décembre 2026)
            pass

    def _ecrire(self, nom: str, debut: float, duree: float) -> None:
        nom = str(nom).replace(";", ",").replace("\n", " ")
        try:
            memoire = memoire_libre_go()
        except Exception:  # noqa: BLE001 (la mesure ne doit jamais arrêter ce qu'elle mesure)
            memoire = 0.0
        ligne = (f"{self.partie};{nom};{datetime.fromtimestamp(debut):%Y-%m-%dT%H:%M:%S};"
                 f"{duree:.2f};{memoire}\n")
        try:
            with self._verrou, self.fichier.open("a", encoding="utf-8") as fh:
                fh.write(ligne)
        except OSError:   # fichier ouvert dans un tableur, disque plein : la mesure se perd, le travail continue
            pass

    @contextmanager
    def bloc(self, nom: str):
        """Mesure le bloc ; la ligne est écrite même si le bloc lève une exception, qui remonte inchangée."""
        debut, t0 = time.time(), time.perf_counter()
        try:
            yield
        finally:
            self._ecrire(nom, debut, time.perf_counter() - t0)

    def tour(self, nom: str) -> float:
        """Écrit et renvoie le temps écoulé depuis le tour précédent (ou la création)."""
        with self._verrou:
            maintenant = time.perf_counter()
            duree, self._dernier = maintenant - self._dernier, maintenant
        self._ecrire(nom, time.time() - duree, duree)
        return duree
