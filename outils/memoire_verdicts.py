"""Mémoire des verdicts par page (décision du 6 décembre 2026 ; conception
docs/superpowers/specs/2026-12-06-calcul-par-etapes-design.md, étape 3 ; règles du projet, partie 4).

Entre deux publications, une page dont l'empreinte n'a pas changé garde le verdict de chaque contrôle qui ne lit
qu'elle, à trois conditions :
- le contexte est le même (date des résultats, version des rapports, etc.), donné par le contrôle ;
- aucun fichier lu par le contrôle hors des pages n'a changé, y compris son propre code et les modules qu'il importe :
  ces fichiers sont relevés pendant l'exécution par un crochet d'audit (événement « open »), et se cumulent d'une
  exécution à l'autre ;
- la mémoire est demandée expressément. Sans elle, tout est recontrôlé, et c'est toujours le cas avant une
  publication et avant de montrer un travail fini.

Le fichier de mémoire (donnees/verdicts/*.json) n'est jamais publié."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from pathlib import Path


def empreinte(octets: bytes) -> str:
    return hashlib.blake2b(octets, digest_size=20).hexdigest()


def empreinte_fichier(chemin: str | Path) -> str | None:
    """Empreinte du contenu d'un fichier ; None s'il n'existe plus ou ne se lit pas."""
    try:
        return empreinte(Path(chemin).read_bytes())
    except (FileNotFoundError, NotADirectoryError, PermissionError, IsADirectoryError):
        return None


class _Releve:
    """Fichiers ouverts entre commencer() et arreter(). Le crochet d'audit est posé une fois, à l'import de ce module,
    et ne fait rien tant que le relevé n'est pas actif."""

    def __init__(self):
        self._actif = False
        self._lus: set[str] = set()
        self._verrou = threading.Lock()
        sys.addaudithook(self._crochet)

    def _crochet(self, evenement, args):
        if not self._actif or evenement != "open" or not args:
            return
        chemin = args[0]
        if isinstance(chemin, int):          # descripteur déjà ouvert
            return
        mode = args[1] if len(args) > 1 else "r"
        if isinstance(mode, str) and any(c in mode for c in "wax+"):
            return                           # écriture : pas une lecture dont le verdict dépend
        try:
            chemin = os.path.abspath(os.fsdecode(chemin))
        except (TypeError, ValueError):
            return
        with self._verrou:
            self._lus.add(chemin)

    def commencer(self) -> None:
        with self._verrou:
            self._lus = set()
        self._actif = True

    def arreter(self) -> set[str]:
        self._actif = False
        with self._verrou:
            lus, self._lus = self._lus, set()
        return {str(Path(x).resolve()) for x in lus}


RELEVE = _Releve()


class Memoire:
    """Verdicts gardés page par page, sous un contexte et des fichiers lus inchangés."""

    def __init__(self, fichier: Path, contexte: dict, active: bool = True):
        self.fichier = Path(fichier)
        self.contexte = json.loads(json.dumps(contexte, sort_keys=True, default=str))
        self.valable = False
        self._anciennes_dependances: dict[str, str] = {}
        self._pages: dict[str, dict] = {}
        self._garde: dict[str, dict] = {}
        if not active or not self.fichier.exists():
            return
        try:
            d = json.loads(self.fichier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if d.get("contexte") != self.contexte:
            return
        dependances = d.get("dependances") or {}
        if any(empreinte_fichier(c) != h for c, h in dependances.items()):
            return
        self.valable = True
        self._anciennes_dependances = dependances
        self._pages = d.get("pages") or {}

    def verdicts(self, cle: str, empreinte_page: str) -> dict | None:
        """Les verdicts gardés pour cette page à cette empreinte, ou None s'il faut la recontrôler."""
        if not self.valable:
            return None
        e = self._pages.get(cle)
        if not e or e.get("empreinte") != empreinte_page:
            return None
        return {nom: [tuple(x) if isinstance(x, list) else x for x in liste] for nom, liste in e["verdicts"].items()}

    def garder(self, cle: str, empreinte_page: str, verdicts: dict) -> None:
        self._garde[cle] = {"empreinte": empreinte_page, "verdicts": {k: list(v) for k, v in verdicts.items() if v}}

    def ecrire(self, dependances: dict[str, str]) -> None:
        """Écrit les pages gardées dans cette exécution, avec les fichiers lus : ceux de cette exécution et, si la
        mémoire était valable, ceux des précédentes (inchangés, puisqu'elle l'était)."""
        toutes = dict(self._anciennes_dependances)
        toutes.update(dependances)
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        temp = self.fichier.with_suffix(".tmp")
        temp.write_text(json.dumps({"contexte": self.contexte, "dependances": dict(sorted(toutes.items())),
                                    "pages": self._garde}, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self.fichier)


def dependances(lus: set[str], racine: Path, exclus: set[str]) -> dict[str, str]:
    """Empreintes des fichiers lus sous la racine du projet, hors des pages contrôlées (gardées page par page) et des
    fichiers de mémoire eux-mêmes."""
    racine = str(Path(racine).resolve()).lower()
    out = {}
    for c in sorted(lus):
        cl = c.lower()
        if not cl.startswith(racine) or c in exclus or f"{os.sep}verdicts{os.sep}" in cl:
            continue
        h = empreinte_fichier(c)
        if h is not None:
            out[c] = h
    return out
