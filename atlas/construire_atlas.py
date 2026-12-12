"""Assemble atlas.html, page autonome (bibliothèques, fond de carte et données intégrés).
Usage  python atlas/construire_atlas.py [site_data.json]
Sans argument, prend le site_data.json de la dernière exécution (resultats/AAAA-MM-JJ/).
L'atlas ne contient que des données réelles produites par run.py. Le site (pipeline/site.py) appelle
construire() avec une barre de navigation."""
import json
import os
import re
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
from pipeline import config  # noqa: E402


def dernier_site_data() -> Path:
    dates = sorted(p for p in config.RESULTATS.glob("20*") if (p / "site_data.json").exists())
    if not dates:
        raise FileNotFoundError("Aucun site_data.json trouvé. Lancez d'abord python run.py.")
    return dates[-1] / "site_data.json"


# Mention de la licence ISC de d3 et de topojson-client, à reproduire dans toute copie
ISC = ("/* Copyright {} Mike Bostock\n"
       "Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee is "
       "hereby granted, provided that the above copyright notice and this permission notice appear in all copies.\n"
       "THE SOFTWARE IS PROVIDED \"AS IS\" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE "
       "INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR "
       "ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, "
       "DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN "
       "CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE. */\n")


# Leaflet 1.9.4 (plan IGN de l'encadré des structures d'un territoire, 28 octobre 2026), fichiers dist pris sur unpkg
# et contrôlés le 28 octobre 2026 contre les empreintes publiées par cdnjs (sha512 de leaflet.js et leaflet.css
# identiques), licence BSD à deux clauses reproduite dans la page et dans vendor/LICENSE-leaflet.txt
LEAFLET_EMPREINTES = {
    "leaflet.js": "BwHfrr4c9kmRkLw6iXFdzcdWV/PGkVgiIyIWLLlTSXzWQzxuSg4DiQUCpauz/EWjgk5TYQqX/kvn9pG1NpYfqg==",
    "leaflet.css": "Zcn6bjR/8RZbLEpLIeOwNtzREBAJnUKESxces60Mpoj+2okopSAcSUIUOseddDm0cxnGQzxIR7vJgsLZbdLE3w==",
}


def _leaflet(nom: str) -> str:
    """Fichier de Leaflet, refusé si son empreinte n'est pas celle qui a été contrôlée, précédé de sa licence."""
    import base64
    import hashlib
    brut = (ICI / "vendor" / nom).read_bytes()
    if base64.b64encode(hashlib.sha512(brut).digest()).decode() != LEAFLET_EMPREINTES[nom]:
        raise ValueError(f"Empreinte inattendue pour atlas/vendor/{nom}")
    licence = (ICI / "vendor" / "LICENSE-leaflet.txt").read_text(encoding="utf-8").replace("*/", "* /")
    return "/*\n" + licence + "*/\n" + brut.decode("utf-8")


def _fond() -> Path:
    """Fond de carte fabriqué par python run.py à partir des contours de l'IGN (pipeline.cartes)."""
    sys.path.insert(0, str(ICI.parent))
    from pipeline import cartes
    if not cartes.FOND_ATLAS.exists():
        raise FileNotFoundError("Fond de carte absent. Lancez d'abord python run.py.")
    return cartes.FOND_ATLAS


def _tuiles() -> dict | None:
    """Position de chaque département sur la grille de la carte en tuiles, la même que dans les rapports."""
    try:
        from pipeline import cartes
        from pipeline.sources import referentiel
        f = cartes.fonds(referentiel.charger(True, False))
        return {k: list(v) for k, v in cartes.grille_tuiles(f["dep"]).items()} if f else None
    except Exception:  # noqa: BLE001, la carte classique suffit si les contours manquent
        return None


def _polices() -> str:
    """Polices Newsreader et Work Sans (licence OFL) intégrées à l'atlas, pour ne rien charger chez un tiers."""
    import base64
    dossier = ICI.parent / "gabarits" / "polices"
    css = (dossier / "polices.css").read_text(encoding="utf-8")
    return re.sub(r"url\(([\w.-]+\.woff2)\)", lambda m: "url(data:font/woff2;base64,"
                  + base64.b64encode((dossier / m.group(1)).read_bytes()).decode() + ")", css)


# moteur de l'atlas en modules (découpage du 29 octobre 2026, docs/note_atlas_2026-10-29.md), dans l'ordre où ils sont
# réunis : chacun ne s'appuie que sur ceux qui le précèdent, sauf ce que la page qui les charge fournit (render, syncBar)
MODULES = ("noyau", "carte", "structures", "croisements", "atlas")
# modules repris par Explorer pour « Croiser deux indicateurs » (lot 2 du 29 octobre 2026), avec son adaptateur
# gabarits/explorer_croisements.js qui fournit render() et syncBar()
MODULES_EXPLORER = ("noyau", "carte", "nuage")


def moteur(modules=MODULES) -> str:
    """Code des modules réunis, à placer dans une seule fonction (ils en partagent les noms)."""
    return "\n".join((ICI / "moteur" / f"{m}.js").read_text(encoding="utf-8").rstrip("\n") for m in modules)


def source() -> str:
    """Gabarit de l'atlas avec son moteur, tel qu'il part dans la page (sans bibliothèques ni données), pour les tests."""
    return (ICI / "atlas_template.html").read_text(encoding="utf-8").replace("/*MOTEUR*/", moteur(), 1)


def _sans_outils_explorer(data: dict) -> None:
    """Retire de l'atlas les données des seuls outils passés dans Explorer (inégalités et typologie, lots 2 et 3 de la
    note docs/note_explorer_atlas_2026-10-28.md), qui les reçoit par pipeline/explorer.py. L'atlas garde ce que sa
    carte et ses fiches lisent encore, l'indice de Gini de la fiche nationale (inegalites), le statut de chaque
    territoire dans l'entonnoir (niveaux.*.entonnoir) et la distance médiane de la France (lieux.fr). Les questions préparées entre
    bases (croisements_bases) suivent « Croiser deux indicateurs » dans Explorer (lot 2 du 29 octobre 2026), l'addictologie
    (addicto) sa question d'Explorer (29 octobre 2026)."""
    for cle in ("typologie", "acp", "revenu", "entonnoir", "croisements_bases", "addicto"):
        data.pop(cle, None)
    for cle in ("acp", "classe"):
        (data.get("niveaux", {}).get("epci") or {}).pop(cle, None)
    for cle in ("escalier", "classes", "concentration", "tests", "typologie"):
        (data.get("lieux") or {}).pop(cle, None)


def completer(data: dict) -> dict:
    """Citation, limites des données et glossaire de « Comment lire », relus dans config et pipeline/lecture.py, communs
    à l'atlas et aux outils d'Explorer qui reprennent son moteur (pipeline/explorer.py)."""
    # citation de l'atlas et de ses graphiques, DOI repris dès qu'il est renseigné dans config
    # DOI propre à la version archivée quand il est relevé (pipeline.site.doi_cite), sinon le DOI général
    # état de la version (archivée telle quelle, ou version de travail postérieure à l'archive, pipeline.site.mention_version)
    from pipeline.site import doi_cite, mention_version
    version = (data.get("meta") or {}).get("genere_le") or config.VERSION_ZENODO
    m = mention_version(version)
    data["citation"] = {"projet": config.NOM_PROJET, "auteur_court": config.CITATION_AUTEUR, "doi": doi_cite("donnees"),
                        "doi_general": config.DOI_DONNEES, "adresse": config.ADRESSE_SITE,
                        "titre_donnees": config.TITRES_DEPOTS["donnees"], "version_zenodo": config.VERSION_ZENODO,
                        "archivee": m["archivee"], "posterieure": m["posterieure"], "mention": m["texte"]}
    # limites des données relues dans config, pour qu'une précision ajoutée paraisse sans attendre la prochaine exécution
    # (les limites calculées à l'exécution, comme celles des spécialités surtout salariées, sont gardées, et le texte des
    # limites refaites par un calcul, limites.CALCULEES, est d'abord repris de site_data)
    # unité de chaque profession, 10 000 ou 100 000 habitants pour une profession rare, la même règle que les autres pages
    # (pipeline/affichage.py, par_habitants ; C4 de la relecture du 5 novembre 2026)
    from pipeline import affichage as _af
    data["unites"] = {p["id"]: _af.par_habitants(data, p["id"]) for p in data.get("professions", [])}
    from pipeline import limites as _limites
    _limites.completer(data.get("limites"))
    data["limites"] = {**(data.get("limites") or {}),
                       **{k: {"risque": L["risque"], "texte": L["texte"], "sources": L["sources"],
                              "territoires": L.get("territoires", {}),
                              "court": config.LIMITES_COURT.get(k, "")} for k, L in config.LIMITES.items()}}
    # alias relus dans config, ceux calculés à l'exécution (structures déclarées à la SAE et absentes des bases) gardés,
    # sans quoi un site refait seul perdait la limite propre à chaque territoire (audit du 30 octobre 2026)
    data["limites_alias"] = {**(data.get("limites_alias") or {}), **config.LIMITES_ALIAS}
    # glossaire relu de même dans pipeline/lecture.py, pour qu'une définition ajoutée paraisse dans « Comment lire »
    if isinstance(data.get("meta"), dict):
        from pipeline.lecture import GLOSSAIRE
        data["meta"]["glossaire"] = [{"id": g[0], "terme": g[1], "definition": g[2], "famille": g[3]} for g in GLOSSAIRE]
    return data


# Page d'accueil du site allégée (demande du 29 octobre 2026, index.html de 15 Mo qu'un réseau d'entreprise
# n'ouvrait pas). Avec externes=True, les blocs lourds partent dans des fichiers à empreinte appelés au même endroit
# par <script src>, ce qui garde l'ordre d'exécution (bibliothèques, fond, données, moteur, puis figures.js avant
# DOMContentLoaded) tout en laissant le navigateur afficher la page pendant leur téléchargement et les garder en cache.
# Sans externes, la page reste autonome (atlas/atlas.html, dépôt sur Zenodo).
EXTERNES = {"/*D3*/": "d3", "/*TOPO*/": "topojson", "/*LEAFLET*/": "leaflet", "/*CESURE*/": "cesure",
            "/*TOPOLOGY*/": "fond", "/*DONNEES*/": "donnees"}
CHARGEMENT = ('<p class="atlas-chargement" id="atlasChargement" role="status" style="margin:0;padding:10px 16px 0;'
              'color:var(--muted);font-size:14px">Chargement des données de l’atlas…</p>')
ECHEC = ("Les données de l’atlas n’ont pas pu être chargées. Un réseau lent ou un pare-feu peut les bloquer. "
         "Les rapports, la méthode et les données restent accessibles par le menu.")


def _fichier_externe(dossier: Path, nom: str, contenu: str) -> str:
    """Écrit un bloc de la page dans atlas_<nom>.<empreinte>.js, rend son nom. L'empreinte change avec le contenu, un
    navigateur garde donc le fichier en cache tant qu'il ne change pas."""
    import hashlib
    octets = contenu.encode("utf-8")
    f = f"atlas_{nom}.{hashlib.sha256(octets).hexdigest()[:10]}.js"
    (dossier / f).write_bytes(octets)
    return f


def jetons_du_site() -> str:
    """Section « 1. jetons » de gabarits/style.css (couleurs des deux fonds, tailles, grille), reprise telle quelle dans
    l'atlas, qui avait gardé sa palette bleue (étape 4, 5 novembre 2026). Une seule source des couleurs du site."""
    css = (ICI.parent / "gabarits" / "style.css").read_text(encoding="utf-8")
    debut = css.index("/* ---------------------------------------------------------------- 1. jetons")
    fin = css.index("/* ---------------------------------------------------------------- 2. base")
    return css[debut:fin]


def construire(src: Path, dest: Path, nav: str = "", accueil: str = "", titre: str = "", externes: bool = False) -> Path:
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    data.setdefault("tuiles", _tuiles())
    _sans_outils_explorer(data)
    completer(data)
    # rapports par territoire publiés à côté de l'atlas, pour y renvoyer depuis la fiche d'un territoire
    # l'atlas autonome (atlas/atlas.html) renvoie aux rapports publiés dans site/territoires
    dossier = Path(dest).parent / "territoires"
    if not dossier.exists():
        dossier = config.RACINE / "site" / "territoires"
    data["rapports_territoires"] = sorted(f.stem for f in dossier.glob("*-*-*.html"))
    data["rapports_dossier"] = os.path.relpath(dossier, Path(dest).parent).replace("\\", "/")
    # dossier du site, pour renvoyer chaque indicateur à la fiche de son jeu de données
    data["site_dossier"] = os.path.relpath(dossier.parent, Path(dest).parent).replace("\\", "/")
    html = source()
    remplacements = {
        "/*D3*/": ISC.format("2010-2023") + (ICI / "vendor" / "d3.min.js").read_text(encoding="utf-8"),
        "/*TOPO*/": ISC.format("2012-2019") + (ICI / "vendor" / "topojson-client.min.js").read_text(encoding="utf-8"),
        "/*LEAFLET*/": _leaflet("leaflet.js"),
        "/*LEAFLET_CSS*/": _leaflet("leaflet.css"),
        # césure française du texte justifié, module hyphen (licence ISC) et règles du français, puis le réglage du site
        "/*CESURE*/": "\n".join((d / f).read_text(encoding="utf-8") for d, f in
                                ((ICI / "vendor", "hyphen.js"), (ICI / "vendor", "hyphen-fr.js"),
                                 (ICI.parent / "gabarits" / "cesure", "cesure.js"))),
        "/*TOPOLOGY*/": "window.TOPO=" + _fond().read_text(encoding="utf-8") + ";",
        "/*DONNEES*/": "window.DONNEES=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";",
        "/*POLICES*/": _polices(),
        "/*JETONS*/": jetons_du_site(),
    }
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if externes:
        ecrits = set()
        for k, nom in EXTERNES.items():
            f = _fichier_externe(dest.parent, nom, remplacements.pop(k))
            ecrits.add(f)
            html = html.replace(f"<script>{k}</script>", f'<script src="{f}"></script>', 1)
        # anciennes versions des mêmes fichiers retirées, le site ne garde que celles de la page
        for vieux in dest.parent.glob("atlas_*.*.js"):
            if re.fullmatch(r"atlas_[a-z0-9]+\.[0-9a-f]{10}\.js", vieux.name) and vieux.name not in ecrits:
                vieux.unlink()
        # polices du site (fichiers woff2 à côté des pages) au lieu du base64, en cache d'une page à l'autre
        import posixpath
        polices = posixpath.normpath(data["site_dossier"] + "/polices")
        css = (ICI.parent / "gabarits" / "polices" / "polices.css").read_text(encoding="utf-8")
        remplacements["/*POLICES*/"] = re.sub(r"url\(([\w.-]+\.woff2)\)", lambda m: f"url({polices}/{m.group(1)})", css)
        # message pendant le téléchargement, puis moteur lancé seulement si les données sont arrivées
        html = html.replace('<svg class="map" id="map"', CHARGEMENT + '<svg class="map" id="map"', 1)
        if html.count("<script>\n(function(){\n") != 1:
            raise ValueError("Gabarit de l'atlas inattendu, le moteur n'est pas trouvé une seule fois.")
        html = html.replace("<script>\n(function(){\n", "<script>\nif(window.DONNEES&&window.TOPO)(function(){\n", 1)
        fin = ('<script>(function(){var c=document.getElementById("atlasChargement");if(!c)return;'
               'if(window.DONNEES&&window.TOPO)c.remove();else c.textContent=' + json.dumps(ECHEC, ensure_ascii=False)
               + "})();</script>\n")
        i = html.index("</body>")
        html = html[:i] + fin + html[i:]
    for k, v in remplacements.items():
        html = html.replace(k, v.replace("</script", "<\\/script"), 1)
    html = html.replace("<!--NAV-->", nav, 1)
    # « Publications » au pied de page dès qu'une publication est recensée (2 décembre 2026, config.PUBLICATIONS)
    html = html.replace("<!--PUBLICATIONS-->", ' <a href="publications.html">Publications</a>' if config.PUBLICATIONS else "", 1)
    # suivre les mises à jour, flux du journal et Bluesky, comme le pied des autres pages (11 décembre 2026)
    from pipeline import suivre
    html = html.replace("<!--SUIVRE-->", str(suivre.pied()), 1).replace("<!--DECOUVERTE-->", str(suivre.decouverte()), 1)
    # première page du site (décision du 28 octobre 2026), l'atlas lui-même avec un bandeau d'accueil à la place
    # de son en-tête, la carte juste en dessous
    if accueil:
        i, j = html.index('<header class="top">'), html.index("</header>") + len("</header>")
        html = html[:i] + accueil + html[j:]
    if titre:
        html = html.replace("<title>Atlas de l’offre de soins</title>", f"<title>{titre}</title>", 1)
    # graphiques interactifs, même module que les rapports du site (gabarits/figures.js)
    fig = (ICI.parent / "gabarits" / "figures.js").read_text(encoding="utf-8")
    reglage = ('window.FIGURES={zoom:"#cbPlot,#funnel,#acpPlan,#lorenz,#escalier",'
               'bulle:"#cbPlot,#indPlot,#regPlot,#lorenz,#escalier,#funnel,#acpPlan,#effetVille"};')
    html = html.replace("</body>", "<script>" + reglage + fig + "</script>\n</body>", 1)
    dest.parent.mkdir(parents=True, exist_ok=True)
    # espaces insécables du français, comme les pages du site (contre-relecture du 10 novembre 2026)
    from pipeline.typographie import insecables
    dest.write_text(insecables(html), encoding="utf-8")
    return dest


if __name__ == "__main__":
    try:
        src = Path(sys.argv[1]) if len(sys.argv) > 1 else dernier_site_data()
    except FileNotFoundError as e:
        sys.exit(str(e))
    d = construire(src, ICI / "atlas.html")
    print(f"atlas.html écrit ({d.stat().st_size / 1e6:.1f} Mo) à partir de {src}")
