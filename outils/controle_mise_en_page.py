"""Contrôle de mise en page du site construit, page type par page type (méthode de travail, 6 novembre 2026).

Chaque type de page est ouvert dans Edge sans fenêtre, à 1 280, 1 024, 883 et 375 px, puis tel qu'il s'imprime pour les pages
qui ont un PDF (rapports nationaux, rapports par territoire, fiches). Le contrôle de finition (outils/controle_finition.js)
y relève les chevauchements, y compris dans les figures, les textes coupés, les pages qui défilent en largeur, le texte
qui ne va pas jusqu'au bord droit de la figure de sa colonne, les couleurs trop proches du fond, les réglettes illisibles.
En papier, les rapports n'ont que deux tailles de texte courant (10,5 et 9 points, 6 novembre 2026).

    .\\.venv\\Scripts\\python.exe outils\\controle_mise_en_page.py          # code de sortie 1 s'il reste un défaut

Une vue en défaut est refaite seule ; un défaut que la remesure efface est écrit dans le journal des mesures instables
(donnees/journaux/mesures_instables.csv), et une vue qui y revient dans trois des dix derniers passages devient un défaut.

Le contrôle des chiffres et des textes est outils/controle_decisions.py ; les deux passent avant toute mise en ligne."""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "outils"))
import controle_finition as CF  # noqa: E402
from pipeline import config  # noqa: E402

SITE = RACINE / "site"
# quatre largeurs, celles du contrôle de finition : 1 024 et 883 px ajoutés le 10 novembre 2026 (« Fond sombre » à la
# ligne entre 1 000 et 1 100 px, sous-titre de l'accueil justifié dans 523 px, vus hors des deux largeurs contrôlées)
LARGEURS = dict(CF.LARGEURS)
TAILLES_PAPIER_MAX = 2      # texte courant et tableaux, dans les rapports imprimés
FILS = 3                    # navigateurs ouverts à la fois


def pages_types(date: str) -> list[tuple[str, bool]]:
    """Un exemplaire de chaque type de page, et s'il s'imprime en PDF. Les exemples sont choisis pour couvrir les cas
    difficiles : département d'outre-mer, région, intercommunalité de deux départements."""
    def premier(motif: str) -> str | None:
        f = sorted(SITE.glob(motif))
        return f[0].relative_to(SITE).as_posix() if f else None
    pages = [("index.html", False), ("atlas.html", False), ("atlas.html#?fam=tout&prof=ens_medecin_specialiste&niv=epci", False),
             # mesure lue dans l'adresse, gardée et suivie par le panneau de la France entière (audit du 25 novembre 2026)
             ("atlas.html#?fam=sm&prof=psychiatre&niv=dep&mesure=evol", False),
             # page d'erreur servie à toute adresse inconnue (audit du 25 novembre 2026)
             ("404.html", False),
             ("explorer.html", False), ("croiser.html", False),
             ("comparer.html", False), ("comparer.html#t=dep:12,dep:81,epci:241200187", False),
             # Comparer et Croiser de la structure validée le 26 novembre 2026 : deux intercommunalités sur la même
             # réglette, et un couple hors des familles de tests publiées
             ("comparer.html#t=epci:243500139,epci:200059889", False), ("croiser.html#x=taux_pauvrete&y=taux_chomage&lv=epci", False), ("domaines.html", False), ("liens.html", False), ("methode.html", False),
             # page « Étendue des données » et page Indicateurs, avec la liste des indicateurs en CSV (étape 6 des portes d'entrée)
             ("methode-etendue.html", False), ("indicateurs.html", False),
             # page « Citer et réutiliser » (maquette validée le 24 novembre 2026)
             ("methode-citer.html", False),
             # fichiers à télécharger rangés par thème (structure du site validée le 26 novembre 2026)
             ("methode-fichiers.html", False),
             ("zone.html", False), ("zone.html#lieu=12202&rayon=20", False), ("rapports.html", False), ("journal.html", False), ("donnees-sources.html", False),
             ("territoires/index.html", False), ("domaine/offre-de-soins.html", False),
             ("domaine/sante-mentale.html", False), ("domaine/sante.html", False),
             (premier("domaine/[a-r]*.html") or "", False), (premier("indicateur/prof-psychiatre*.html") or "", False),
             (premier("indicateur/lieux-*.html") or "", False),
             ("territoire/dep/12.html", True), ("territoire/dep/971.html", True), ("territoire/reg/76.html", True),
             ("territoire/epci/200018653.html", True),
             # fiche sectorisée dont la couche « Secteurs » a un pied court : sa colonne de gauche finissait 123 px avant
             # l'autre (Rennes Métropole, 25 novembre 2026)
             ("territoire/epci/243500139.html", False),
             # dossier complet, la fiche entière à sa propre adresse, la fiche courte restant à l'adresse de chaque fiche
             # (structure validée le 26 novembre 2026, pipeline/fiche_courte.py)
             ("territoire/dep/12-complet.html", True), ("territoire/reg/76-complet.html", True),
             ("territoire/epci/243500139-complet.html", False),
             (f"rapports/{date}/sante-mentale.html", True), (f"rapports/{date}/sante.html", True),
             (f"territoires/{date}/dep-12-sante-mentale.html", True), (f"territoires/{date}/reg-76-sante.html", True)]
    vus, out = set(), []
    for p, papier in pages:
        if p and p not in vus and (SITE / p.partition("#")[0]).exists():
            vus.add(p)
            out.append((p, papier))
    return out


JOURNAL_INSTABLES = config.DONNEES / "journaux" / "mesures_instables.csv"
FENETRE_INSTABLES = 10      # derniers passages du contrôle regardés
SEUIL_INSTABLES = 3         # passages où une vue a eu un défaut effacé par la remesure


COLONNES_INSTABLES = ["passage", "vue", "empreinte", "defaut"]


def instables(journal: Path, passage: str, effaces: dict[str, list[str]], empreintes: dict[str, str] | None = None,
              fenetre: int = FENETRE_INSTABLES, seuil: int = SEUIL_INSTABLES) -> list[str]:
    """Écrit dans le journal des mesures instables le passage et chaque défaut effacé par la remesure (vue, empreinte de
    la vue, défaut), et rend un défaut pour chaque vue qui y revient, sous son empreinte actuelle, dans seuil des fenetre
    derniers passages : une mesure instable qui se répète est à corriger (point 2, étape 5, proposition 11 de l'audit du
    6 décembre 2026). L'empreinte (la page et le code du contrôle) fait repartir le compte quand l'une ou l'autre change,
    sans retoucher le journal (relecture finale du point 2, 7 décembre 2026)."""
    import csv
    empreintes = empreintes or {}
    journal.parent.mkdir(parents=True, exist_ok=True)
    lignes: list[dict] = []
    if journal.exists():
        with journal.open(encoding="utf-8", newline="") as f:
            lignes = list(csv.DictReader(f, delimiter=";"))
    nouvelles = [{"passage": passage, "vue": "", "empreinte": "", "defaut": ""}]
    nouvelles += [{"passage": passage, "vue": vue, "empreinte": empreintes.get(vue, ""), "defaut": d}
                  for vue, ds in effaces.items() for d in ds]
    # un journal d'avant les empreintes est récrit avec la colonne vide : ses lignes ne comptent plus
    entete = journal.exists() and journal.open(encoding="utf-8").readline().strip().split(";")
    with journal.open("a" if entete == COLONNES_INSTABLES else "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLONNES_INSTABLES, delimiter=";", restval="", extrasaction="ignore")
        if entete != COLONNES_INSTABLES:
            w.writeheader()
            w.writerows(lignes)
        w.writerows(nouvelles)
    lignes += nouvelles
    passages = list(dict.fromkeys(x["passage"] for x in lignes if not x["vue"]))[-fenetre:]
    vus: dict[str, set[str]] = {}
    for x in lignes:
        if x["vue"] and x["passage"] in passages and (x.get("empreinte") or "") == empreintes.get(x["vue"], ""):
            vus.setdefault(x["vue"], set()).add(x["passage"])
    return [f"{vue} : défaut effacé par la remesure dans {len(p)} des {len(passages)} derniers passages (trois ou plus : "
            f"mesure instable à corriger, journal {journal.name})" for vue, p in vus.items() if len(p) >= seuil]


def controler() -> int:
    from pipeline.util import marquer_seance
    marquer_seance()
    date = sorted(p.name for p in config.RESULTATS.glob("20*") if (p / "site_data.json").exists())[-1]
    pages = pages_types(date)
    exe = CF._navigateur()
    serveur = CF._serveur(SITE)
    taches = [(p, nom, l, h, None) for p, _ in pages for nom, (l, h) in LARGEURS.items()]
    taches += [(p, "papier", *CF.PAPIER, "papier") for p, papier in pages if papier]
    defauts: list[str] = [f"style.css : {d}" for d in CF.palettes()]

    from pipeline.chrono import Chrono
    chrono = Chrono("mise_en_page")   # durée de chaque vue (point 2, 6 décembre 2026)

    def une(t, remesure=False):
        page, nom, l, h, theme = t
        with chrono.bloc(f"{'remesure ' if remesure else ''}{page} {nom}"):
            return t, CF.controler(SITE, page, exe, serveur, l, h, theme, suffixe=f"_{nom}")
    try:
        with ThreadPoolExecutor(FILS) as ex:
            resultats = list(ex.map(une, taches))
        # une vue en défaut est refaite seule : sous la charge de trois navigateurs, la page la plus lourde (Explorer) ne
        # finissait pas toujours sa composition à temps, et ses paragraphes paraissaient justifiés sur téléphone
        # (7 novembre 2026). Un défaut de mise en page vrai se retrouve à la seconde mesure, faite sans charge.
        premiers = dict(resultats)
        resultats = [(t, une(t, remesure=True)[1]) if (r.get("defauts") or "erreur" in r) else (t, r) for t, r in resultats]
    finally:
        serveur.shutdown()
    # défauts de la première mesure effacés par la remesure : écrits au journal des mesures instables
    effaces: dict[str, list[str]] = {}
    for t, r in resultats:
        p = premiers[t]
        avant = p.get("defauts", []) + ([p["erreur"]] if "erreur" in p else [])
        apres = set(r.get("defauts", []) + ([r["erreur"]] if "erreur" in r else []))
        if [d for d in avant if d not in apres]:
            effaces[f"{t[0]}, {t[1]}"] = [d for d in avant if d not in apres]
    import datetime
    import hashlib
    code = b"".join((RACINE / "outils" / n).read_bytes() for n in ("controle_finition.js", "controle_finition.py",
                                                                       "controle_mise_en_page.py"))
    # le dossier complet compte son fichier des domaines (point 7, plan B)
    from pipeline import dossier_domaines as DD
    def octets(p):
        gz = p.with_name(p.name.removesuffix("-complet.html") + DD.SUFFIXE)
        return p.read_bytes() + (gz.read_bytes() if p.name.endswith("-complet.html") and gz.exists() else b"")
    empreintes = {f"{t[0]}, {t[1]}": hashlib.blake2b(octets(SITE / t[0].partition("#")[0]) + code,
                                                       digest_size=16).hexdigest() for t, _ in resultats}
    defauts += instables(JOURNAL_INSTABLES, datetime.datetime.now().isoformat(timespec="seconds"), effaces, empreintes)
    for (page, nom, l, h, theme), r in resultats:
        if "erreur" in r:
            defauts.append(f"{page}, {nom} : {r['erreur']}")
            continue
        d = r["defauts"] + (r["couleurs"] + CF.defilements_ordinateur(r, nom) + r.get("reglettes", []) if theme is None else [])
        if theme is None and len(r["tailles"]) > CF.TAILLES_MAX:
            d.append(f"{len(r['tailles'])} tailles de texte : " + ", ".join(f"{t['px']} px" for t in r["tailles"]))
        if theme == "papier" and page.startswith(("rapports/", "territoires/")):
            tt = r.get("tailles_texte", [])
            if len(tt) > TAILLES_PAPIER_MAX:
                d.append(f"{len(tt)} tailles de texte courant à l'impression (deux au plus) : "
                         + ", ".join(f"{t['px']} px ({t['exemple'][:50]})" for t in tt))
        defauts += [f"{page}, {nom} : {x}" for x in d]
    for page, _ in pages:
        defauts += [f"{page} : {x}" for x in CF.liseres(DD.lire(SITE / page.partition("#")[0]))]
    defauts = list(dict.fromkeys(defauts))
    print(f"Contrôle de mise en page ({date}), {len(pages)} types de page, {len(taches)} vues")
    for x in defauts:
        print("  DÉFAUT", x)
    print("Aucun défaut." if not defauts else f"{len(defauts)} défaut(s).")
    return 1 if defauts else 0


if __name__ == "__main__":
    sys.exit(controler())
