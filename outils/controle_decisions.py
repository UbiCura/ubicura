"""Contrôle du site construit face aux décisions (docs/decisions_a_verifier.md), sur toutes les pages et tous
les rapports, et non sur un échantillon (demande du 6 novembre 2026 : les audits trouvaient chaque fois
d'autres défauts, la machine les cherche désormais partout à chaque construction).

    python outils/controle_decisions.py            # dernier site construit, code de sortie 1 s'il reste un défaut
    python outils/controle_decisions.py --memoire  # entre deux publications : pages inchangées gardent leur verdict

La mémoire des verdicts (décision du 6 décembre 2026, outils/memoire_verdicts.py) ne sert que si elle est
demandée : une page inchangée à l'octet près garde le verdict des contrôles qui ne lisent qu'elle (verdicts_page),
sous le même contexte et les mêmes fichiers lus ; les contrôles qui croisent les pages tournent toujours en entier.
Sans elle, toutes les pages sont recontrôlées : c'est la règle avant toute publication (publier.ps1) et avant de
montrer un travail fini.

Chaque contrôle dit « ok » ou le nombre de défauts, avec trois exemples. Les versions archivées (rapports et
territoires d'avant la dernière date) restent telles qu'elles ont été publiées et ne sont pas jugées. Le contrôle lit
le site, les rapports Markdown et le texte des deux PDF nationaux ; il ne recalcule aucun chiffre depuis les sources
(c'est le rôle de outils/controle_independant.py)."""
from __future__ import annotations

import collections
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "outils"))
# mémoire des verdicts (6 décembre 2026) : le relevé des fichiers lus commence avant les imports du projet, pour
# compter aussi ceux qu'ils lisent en se chargeant ; il s'arrête après les contrôles page par page
import memoire_verdicts as MV  # noqa: E402
MV.RELEVE.commencer()
from pipeline import config  # noqa: E402
from pipeline import dossier_domaines as DD  # noqa: E402
from pipeline.affichage import nombre, unite_prof  # noqa: E402
from pipeline.libelles import sans_raisons_sociales, termes_proscrits  # noqa: E402

SITE = RACINE / "site"
# un groupe de mots repris aussitôt après une virgule ; le groupe ne commence pas au milieu d'un nom composé
# (« Fleurieux-sur-l'Arbresle, L'Arbresle » est une liste de communes, 26 novembre 2026)
RX_REPETE = re.compile(r"(?<![-‑\w])(\w+(?:['’ ]\w+){1,4}), (\1)\b", re.I)
# menu à sept entrées depuis le 8 novembre 2026 (Explorer entre Comparer et Croiser, version A validée sur captures)
MENU = ["Offre de soins", "Domaines", "Territoires", "Comparer", "Explorer", "Croiser", "Méthode et données"]
# entrée du menu allumée selon la page (gabarits/nav.html)
MENU_ATTENDU = {"comparer.html": "Comparer", "croiser.html": "Croiser", "liens.html": "Croiser", "explorer.html": "Explorer",
                "domaines.html": "Domaines", "methode.html": "Méthode et données", "domaine/offre-de-soins.html": "Offre de soins",
                # les deux pages centre (santé mentale, santé) relèvent de l'offre de soins (pipeline/pages_domaine.py)
                "domaine/sante-mentale.html": "Offre de soins", "domaine/sante.html": "Offre de soins",
                # l'atlas allume Territoires ; À venir, Journal et Publications, Méthode et données (26 novembre 2026)
                "atlas.html": "Territoires", "territoires/index.html": "Territoires", "a-venir.html": "Méthode et données",
                "journal.html": "Méthode et données", "publications.html": "Méthode et données"}
ESP = "[\\s  ]"


def nombre_coupe(a: str, b: str) -> bool:
    """Deux lignes de suite d'un PDF : la première finit par un groupe de chiffres et la suivante commence par trois
    chiffres, comme un nombre coupé entre ses groupes (« 81 » / « 914 »). Une liste de codes (« 95 / 971 972 973 ») n'en
    est pas un, ni deux lignes faites chacune d'un seul nombre, graduations d'un axe vertical (« 50 » / « 100 »,
    contrôle complet du 14 décembre 2026)."""
    a, b = a.strip(), b.strip()
    if re.fullmatch(r"\d+", a) and re.fullmatch(r"\d+", b):
        return False
    return bool(re.search(r"(?<![\d,])\d{1,3}$", a) and re.match(r"\d{3}\b", b) and not re.match(r"\d{3} \d{3}\b", b))


defauts: dict[str, list] = collections.OrderedDict()
# chronométrage de chaque contrôle (point 2, 6 décembre 2026) : posé par controler(), absent quand un test importe le module
CHRONO = None


def note(controle: str, liste: list, tour: bool = True):
    defauts[controle] = liste
    if CHRONO is not None and tour:
        CHRONO.tour(controle)   # le temps écoulé depuis la note précédente est celui de ce contrôle


class _Texte(HTMLParser):
    """Texte lu par le lecteur, comme le navigateur le découpe (le contenu des scripts et des styles n'en fait pas
    partie, même quand il contient des balises entre guillemets)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.morceaux, self.cache = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template"):
            self.cache += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template") and self.cache:
            self.cache -= 1

    def handle_data(self, data):
        if not self.cache:
            self.morceaux.append(data)


def texte(s: str) -> str:
    # les scripts sont retirés avant la lecture : leurs chaînes contiennent des balises (« <title> ») que l'analyseur
    # prendrait pour du texte
    s = re.sub(r"<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>", " ", s, flags=re.S | re.I)
    t = _Texte()
    t.feed(s)
    return re.sub(r"\s+", " ", " ".join(t.morceaux)).replace("­", "")


def cellules(ligne: str) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("­", "").replace(" ", " ").replace(" ", " ").strip()
            for c in re.findall(r"<t[hd][^>]*>.*?</t[hd]>", ligne, flags=re.S)]


def liens_absents(sources: dict, site: Path = SITE) -> list:
    """Liens internes (href, src) vers un fichier absent, (page relative, lien) ; chaque chemin cible n'est cherché sur
    le disque qu'une fois (6 décembre 2026 : 113 s, les fiches se renvoient les unes aux autres par milliers)."""
    casses, vus = [], {}
    for p, s in sources.items():
        # le code d'un script n'est pas lu, mais sa balise l'est : un script absent est un lien cassé (10 décembre 2026)
        for h in set(re.findall(r'(?:href|src)="([^"]+)"', re.sub(r"(<script\b[^>]*>).*?</script>", r"\1", s, flags=re.S))):
            h = html.unescape(h)
            if re.match(r"(https?:|mailto:|data:|javascript:|tel:|sms:|#|//)", h) or "${" in h or "{{" in h:
                continue
            chemin = unquote(urlsplit(h).path)
            if not chemin:
                continue
            # un lien qui part de la racine du site (« /index.html », page 404.html, 25 novembre 2026)
            base = site if chemin.startswith("/") else p.parent
            cible = os.path.normpath(os.path.join(base, chemin.lstrip("/")))
            if cible not in vus:
                vus[cible] = os.path.exists(cible)
            if not vus[cible]:
                casses.append((p.relative_to(site).as_posix(), h))
    return casses


# un guillemet sans insécable dans le texte lu suppose, dans la source, « suivi d'une espace ou d'une balise (lue comme
# une espace), ou » précédé d'une espace ou d'une balise : les pages qui n'en ont pas sont écartées sans être découpées
_GUILLEMET_POSSIBLE = re.compile(r"«[ <]|[ >]»")


def guillemets_sans_insecable(s: str) -> str:
    """Premier guillemet français suivi ou précédé d'une espace ordinaire dans le texte lu de la page, avec son
    contexte ; chaîne vide s'il n'y en a pas."""
    if not _GUILLEMET_POSSIBLE.search(s):
        return ""
    from pipeline.typographie import _PROTEGES
    morceaux = _PROTEGES.split(s)
    lu = " ".join(morceaux[i] for i in range(0, len(morceaux), 3))
    m = re.search(r".{0,30}(« | »).{0,30}", lu)
    return m.group(0).strip() if m else ""


def derniers_resultats() -> Path:
    return sorted(p for p in (RACINE / "resultats").glob("20*") if (p / "site_data.json").exists())[-1]


def pages_publiques(date: str) -> list[Path]:
    out = []
    for p in SITE.rglob("*.html"):
        rel = p.relative_to(SITE).as_posix()
        top = rel.split("/")[0]
        # un dossier ou une page qui commence par « _ » est un brouillon : publier.ps1 ne le copie pas
        if top.startswith(("prototype", "_")) or top == "maquettes" or p.name.startswith("_"):
            continue
        # versions archivées, publiées telles quelles
        m = re.match(r"(rapports|territoires)/(\d{4}-\d{2}-\d{2})/", rel)
        if m and m.group(2) != date:
            continue
        out.append(p)
    return sorted(out)


# dossiers et pages que publier.ps1 ne copie pas (robocopy /XD prototype prototype2 prototype3 prototype4 maquettes _*
# /XF _*.html)
DOSSIERS_NON_PUBLIES = re.compile(r"^(prototype\d*|maquettes|_.*)$")


def poids_publie(site: Path = SITE) -> tuple[int, dict]:
    """Poids en octets des fichiers que publier.ps1 envoie, et poids par dossier de premier niveau."""
    total, par = 0, collections.Counter()
    for p in site.rglob("*"):
        if not p.is_file():
            continue
        parts = p.relative_to(site).parts
        if any(DOSSIERS_NON_PUBLIES.match(d) for d in parts[:-1]) or (p.name.startswith("_") and p.suffix == ".html"):
            continue
        s = p.stat().st_size
        total += s
        par[parts[0] if len(parts) > 1 else "(racine)"] += s
    return total, dict(par)


def pages_territoire_orphelines(site: Path = SITE) -> list:
    """Une page de territoire (fiche courte ou dossier complet) dont le territoire n'a pas de données, et qui n'est pas
    une page de renvoi d'une intercommunalité disparue : une copie de travail oubliée partirait en ligne et dans le plan
    du site (relecture indépendante du plan B, 10 décembre 2026). Les pages de travail commencent par « _ »."""
    out = []
    for f in sorted((site / "territoire").glob("*/*.html")):
        code = f.stem.removesuffix("-complet")
        if f.name.startswith("_") or (f.parent / f"{code}.json").exists():
            continue
        if 'http-equiv="refresh"' not in DD.lire(f)[:2000]:
            out.append(f.relative_to(site).as_posix())
    return out


def contours_absents(sources: dict, site: Path = SITE) -> list:
    """Chaque contour qu'une fiche cite dans le fichier partagé de son niveau (territoire/<niveau>/formes.svg, second
    temps du poids du site, 9 décembre 2026) y est : sinon la carte perd ce territoire sans rien dire."""
    defauts, connus = [], {}
    for page, texte in sources.items():
        r = Path(page).relative_to(site).as_posix()
        if not re.match(r"territoire/(dep|reg|epci)/[^/]+\.html$", r):
            continue
        cites = set(re.findall(r'<use href="formes\.svg\?v=[^"#]*#([^"]+)"', texte))
        if not cites:
            continue
        niv = Path(page).parent
        if niv not in connus:
            f = niv / "formes.svg"
            connus[niv] = set(re.findall(r'<path id="([^"]+)"', f.read_text(encoding="utf-8"))) if f.exists() else set()
        defauts += [(r, f"contour {i} absent de formes.svg") for i in sorted(cites - connus[niv])]
    return defauts


def poids_trop_lourd(site: Path = SITE, plafond_mo: float | None = None) -> list:
    """Le site publié ne dépasse pas le plafond de config.POIDS_SITE_PLAFOND_MO (GitHub Pages refuse plus de 1 Go)."""
    plafond = config.POIDS_SITE_PLAFOND_MO if plafond_mo is None else plafond_mo
    total, par = poids_publie(site)
    if total <= plafond * 1e6:
        return []
    detail = ", ".join(f"{k} {v / 1e6:.0f} Mo" for k, v in sorted(par.items(), key=lambda x: -x[1])[:4])
    return [("site", f"{total / 1e6:.0f} Mo publiés, plafond {plafond} Mo ({detail})")]


# un seul nom pour l'intervalle de confiance à 95 % (audit du 27 novembre 2026, « fourchette plausible » dans Explorer)
NOM_IC_REFUSE = re.compile(r"fourchettes?\s+plausibles?", re.I)


def fourchettes_plausibles(date: str, site: Path = SITE, rapports=()) -> list:
    """« fourchette plausible » refusée dans tout le site : pages, scripts et données (versions archivées et brouillons
    exceptés, comme pages_publiques), et dans les rapports Markdown de la version (rapports)."""
    out = []
    fichiers = [p for p in site.rglob("*") if p.suffix.lower() in (".html", ".js", ".json", ".md", ".txt") and p.is_file()]
    for p in fichiers + [Path(x) for x in rapports]:
        try:
            rel = p.relative_to(site).as_posix()
        except ValueError:
            rel = p.name
        else:
            top = rel.split("/")[0]
            if top.startswith(("prototype", "_")) or top == "maquettes" or p.name.startswith("_"):
                continue
            m = re.match(r"(rapports|territoires)/(\d{4}-\d{2}-\d{2})/", rel)
            if m and m.group(2) != date:
                continue
        t = DD.lire(p)
        m = NOM_IC_REFUSE.search(t)
        if m:
            out.append((rel, t[max(0, m.start() - 50):m.end() + 30].replace(chr(10), " ")))
    return out


# typologie des intercommunalités (audit d'un regard neuf du 30 novembre 2026, A10) : « nettement » est réservé à la
# règle des couleurs, la typologie range chaque intercommunalité dans un groupe et ne peut dire qu'elle n'en classe
# aucune, et ses noms de groupes se forment en un seul endroit (lecture.noms_typologie), jamais dans le JavaScript
RX_TYPO_RESERVE = re.compile(r"nettement|ne\s+class\w*\s+aucun\w*\s+territoire", re.I)
RX_TYPO_NOM_JS = re.compile(r"[\"'`]Territoires (?:moins|mieux|plutôt|proches)")


def textes_typologie(sd: dict, site: Path = SITE, rapports=()) -> list:
    """Défauts des textes de la typologie : noms des groupes (site_data.json et données d'Explorer), section
    « Profils d'offre » d'Explorer, script d'Explorer et parties « Profils d'offre » des rapports Markdown."""
    out = []
    noms = (sd.get("meta") or {}).get("noms_classes") or {}
    for k, v in noms.items():
        if RX_TYPO_RESERVE.search(v):
            out.append(("site_data.json", f"{k} : {v}"))
    par_fam = collections.defaultdict(list)
    for k, v in noms.items():
        par_fam[k.split("|")[0]].append(v)
    out += [("site_data.json", f"{f} : deux groupes du même nom") for f, L in par_fam.items() if len(L) != len(set(L))]
    d_outils = site / "explorer" / "donnees_outils.js"
    if d_outils.exists():
        m = re.search(r'"typo":.*?"noms":\s*(\{[^{}]*\})', d_outils.read_text(encoding="utf-8"), flags=re.S)
        for v in (json.loads(m.group(1)).values() if m else ()):
            if RX_TYPO_RESERVE.search(v):
                out.append(("explorer/donnees_outils.js", v))
    page = site / "explorer.html"
    if page.exists():
        m = re.search(r'<section class="question" id="qTypologie".*?</section>', page.read_text(encoding="utf-8"), flags=re.S)
        x = texte(m.group(0)) if m else ""
        if (r := RX_TYPO_RESERVE.search(x)):
            out.append(("explorer.html", x[max(0, r.start() - 50):r.end() + 20]))
    js = site / "explorer" / "explorer_typologie.js"
    if js.exists():
        s = js.read_text(encoding="utf-8")
        if (r := RX_TYPO_NOM_JS.search(s)) or (r := RX_TYPO_RESERVE.search(s)):
            out.append(("explorer/explorer_typologie.js", s[max(0, r.start() - 30):r.end() + 30]))
    for f in rapports:
        f = Path(f)
        for part in re.findall(r"^### Profils d'offre.*?(?=^##)", f.read_text(encoding="utf-8") + "\n##", flags=re.S | re.M):
            if (r := RX_TYPO_RESERVE.search(part)):
                out.append((f.name, part[max(0, r.start() - 50):r.end() + 30].replace(chr(10), " ")))
    return out


def renvoi(s: str) -> bool:
    """Page de renvoi d'une fiche disparue du référentiel (site.rediriger_fiches_disparues, 27 novembre 2026)."""
    return 'http-equiv="refresh"' in s and 'name="robots" content="noindex"' in s


# contrôles qui ne lisent qu'une page : leur verdict est gardé page par page par la mémoire des verdicts (décision du
# 6 décembre 2026) ; tous les autres croisent les pages ou lisent d'autres fichiers et tournent toujours en entier
CONTROLES_PAR_PAGE = (
    "Menu à sept entrées et entrée allumée",
    "Mots du programme ou code HTML visibles (undefined, NaN, None, balises)",
    "Aucun intitulé sans texte (« Comment lire. » vide)",
    "Guillemets français tenus par une espace insécable",
    "Limites des sous-lignes de population concernée dites dans leur tableau",
    "Chaque fiche de territoire garde sa carte",
    "Carte des structures : légende et phrase justes quand seules des structures voisines sont dessinées",
    "Ce que compte la position suit ses mots (plus haut, plus bas, plus loin, plus près)",
    "Le « Comment lire » nomme le niveau où les lignes sont situées",
    "Signe moins, et non trait d'union, devant un pourcentage négatif",
    "Phrase de tête des domaines juste (indicateurs comparés à leur repère)",
    "Classes de confirmation des structures définies une seule fois par page",
    "Limite Mayotte d'un seul tenant, sources une seule fois",
    "Aucun article devant l'article élidé (« de la l'ensemble »)",
    "Petite France annoncée seulement si elle est dessinée",
    "Chaque limite de la page Méthode a un nom lisible",
    "Un lien au titre d'une partie de la page mène à cette partie",
    "Séparateur des milliers : l'espace fine insécable seulement",
    "DOI cliquables et nommés selon la version",
    "Vocabulaire (termes proscrits, Figure N., « moyenne » des territoires)",
    "Professions rares pour 100 000 habitants",
    "Arrondis des densités (une décimale à partir de 1)",
    "Aucun 0 laissé seul",
    "Temps de route publiés jamais dits « à venir »",
    "Titre d'onglet des intercommunalités avec leur département",
    "Noms des fichiers à télécharger jamais coupés",
    "Aucun tableau avec deux colonnes au même titre",
    "Aucun groupe de mots répété deux fois de suite",
    "« 1er », jamais « 1e »",
    "Mention de l'IGN des temps de route avec le service et le millésime du réseau",
    "Titres des fiches avec l'article du territoire",
    "Valeurs des figures lisibles au survol",
    "Navigation : liens entre niveaux, « Autour d'un lieu », pied de page",
    "Aucune unité répétée dans un titre",
    "Aucune unité écrite deux fois de suite",
    "Un seul lieu par question (titres, table de l'Offre de soins, accueil)",
    "Aucune trace de programme (constante, message d'exécution, valeur vide, page inachevée)",
)
RX_TRACE = re.compile(r"\b(?:config\.)?(?!TRE_R\d+\b|JDV_J\d+\b)[A-Z][A-Z0-9]{1,}_[A-Z0-9_]{2,}\b|déjà gardée|fichier lu"
                      r"|Traceback|\bdéfinir [A-Z]|\bNone\b|\bnan\b|en préparation|indiquée à la mise en ligne"
                      r"|sera publié avec")
_MOTIFS_RARES: dict = {}


def _motif_rares(rares) -> re.Pattern | None:
    cle = frozenset(rares)
    if cle not in _MOTIFS_RARES:
        _MOTIFS_RARES[cle] = re.compile(r"\b(" + "|".join(sorted((re.escape(x) for x in rares), key=len, reverse=True))
                                        + r")\b") if rares else None
    return _MOTIFS_RARES[cle]


def verdicts_page(p: Path, s: str, ctx: dict) -> dict[str, list]:
    """Défauts d'une page pour chaque contrôle qui ne lit qu'elle, {contrôle: [(page, détail), …]}, dans l'ordre où le
    contrôle les trouvait quand il parcourait toutes les pages. s : la page sans ses scripts ; ctx : rares (noms des
    professions rares), v_site (version des rapports du site), route_publie (temps de route publiés)."""
    from pipeline.affichage import ZERO as _Z
    v: dict[str, list] = {}

    def pose(nom, entree):
        v.setdefault(nom, []).append(entree)
    r = p.relative_to(SITE).as_posix()
    t = texte(s)

    # 2. menu à sept entrées identique, la bonne entrée allumée
    n = "Menu à sept entrées et entrée allumée"
    m = re.search(r'<nav class="site".*?</nav>', s, flags=re.S)
    if not m:
        if 'http-equiv="refresh"' not in s and not r.startswith(("atlas_", "explorer/")):
            pose(n, (r, "pas de menu"))
    else:
        ent = [html.unescape(re.sub("<[^>]+>", "", x)).strip() for x in re.findall(r'<a class="l[^"]*"[^>]*>.*?</a>', m.group(0), flags=re.S)]
        if ent != MENU:
            pose(n, (r, ent))
        on = [html.unescape(x).strip() for x in re.findall(r'<a class="l on"[^>]*>([^<]*)</a>', m.group(0))]
        att = MENU_ATTENDU.get(r) or ("Territoires" if r.startswith(("territoire/", "territoires/")) else
                                      "Domaines" if r.startswith(("domaine/", "indicateur/")) else None)
        if att and on != [att]:
            pose(n, (r, f"allumé {on}, attendu {att}"))

    # 3. mots de programme visibles et code HTML brut affiché au lecteur
    n = "Mots du programme ou code HTML visibles (undefined, NaN, None, balises)"
    for w in re.findall(r"\b(undefined|NaN|None|nan|null|\[object Object\])\b", t):
        pose(n, (r, w))
    # un objet Python écrit tel quel (« <built-in method pop of dict object at 0x… », page Violences, 18 décembre 2026)
    for m in re.finditer(r"<(?:built-in method|bound method|function|method)\b[^>]{0,80}|\bobject at 0x[0-9A-Fa-f]+", t):
        pose(n, (r, m.group(0)[:100]))
    for a in re.findall(r'(?:title|aria-label)="([^"]*)"', s):
        if re.search(r"\b(undefined|NaN|None|nan)\b", a):
            pose(n, (r, a[:100]))
    for m in re.finditer(r"<title>([^<]*)</title>", s):
        if re.search(r"\b(undefined|NaN|None|nan)\b", m.group(1)):
            pose(n, (r, m.group(1)[:100]))
    if re.search(r"<(a|span|div|p|strong|b|i)[\s>]|</(a|span|div|p)>|&lt;|&gt;", t):
        m = re.search(r".{0,50}(<(a|span|div|p|strong|b|i)[\s>]|</(a|span|div|p)>|&lt;|&gt;).{0,50}", t)
        pose(n, (r, "code HTML visible : " + m.group(0)))

    # 3 bis. intitulé laissé sans texte (« Comment lire. » vide dans les groupes d'indicateurs phares des fiches,
    # vu le 10 novembre 2026 sur les captures de la population concernée)
    for m in re.finditer(r"<b>([^<]{2,40}\.)</b>(?:\s|&nbsp;)*</(p|span|div|li)>", s):
        pose("Aucun intitulé sans texte (« Comment lire. » vide)", (r, m.group(1)))

    # 3 ter. guillemets français tenus par une espace insécable dans le texte lu (relecture du 10 novembre 2026)
    if (g := guillemets_sans_insecable(s)):
        pose("Guillemets français tenus par une espace insécable", (r, g))

    # 3 quater. une sous-ligne de population concernée garde ses limites là où elle se lit : son tableau dit « à vol
    # d'oiseau » et « pas un temps de trajet » (relecture du 10 novembre 2026)
    for x in re.findall(r"<table\b.*?</table>", s, flags=re.S):
        if 'data-ind="distp_' in x and not (re.search(r"vol d(?:'|&#39;|’)oiseau", x) and "temps de trajet" in x):
            pose("Limites des sous-lignes de population concernée dites dans leur tableau",
                 (r, "tableau avec une sous-ligne de population concernée sans ses limites"))

    # 3 quinquies. chaque fiche de territoire garde sa carte (ne rien perdre, règle 18) ; une fiche disparue du
    # référentiel n'est plus qu'une page de renvoi (27 novembre 2026)
    if (re.match(r"territoire/(dep|reg|epci)/[^/_][^/]*\.html$", r) and not renvoi(s)
            and not re.search(r'class="carte-svg plan\b', s)):
        pose("Chaque fiche de territoire garde sa carte", (r, "fiche sans sa carte"))
    # relecture du 28 novembre 2026 : carte dite vide alors qu'elle dessine les structures des territoires voisins
    if re.match(r"territoire/(dep|reg|epci)/", r) and not renvoi(s):
        n = "Carte des structures : légende et phrase justes quand seules des structures voisines sont dessinées"
        m = re.search(r'<svg[^>]*class="carte-svg plan\b.*?</svg>', s, flags=re.S)
        points_voisins = bool(m and re.search(r'class="hors"', m.group(0)))
        if points_voisins and re.search(r"n(?:'|&#39;|’)est placée sur cette carte", s):
            pose(n, (r, "carte dite vide alors qu'elle dessine des structures voisines"))
        if points_voisins and 'class="pt hors"' not in s:
            pose(n, (r, "structures voisines dessinées sans légende"))
    # relecture du 28 novembre 2026 : ce que compte la position suit ses mots, dans « Pourquoi on le dit »
    if re.match(r"territoire/", r):
        n = "Ce que compte la position suit ses mots (plus haut, plus bas, plus loin, plus près)"
        sens = {"plus haut que": "dont la valeur est plus basse", "plus bas que": "dont la valeur est plus haute",
                "plus loin que": "dont la distance est plus courte", "plus près que": "dont la distance est plus longue"}
        if "La position compte les" in t:
            pose(n, (r, "ancienne phrase « La position compte les … », sans le sens de la position"))
        for m in re.finditer(r"La position, « (plus \w+ que)[^»]*», compte les \S+ (dont la \w+ est plus \w+)", t):
            if sens.get(m.group(1)) != m.group(2):
                pose(n, (r, m.group(0)[:120]))
        # relecture du 28 novembre 2026 : « position parmi les intercommunalités » au-dessus de lignes situées parmi
        # les départements
        debuts = [m.start() for m in re.finditer(r'<div class="groupe"', s)] + [len(s)]
        for a, b in zip(debuts, debuts[1:]):
            tg = texte(s[a:b])
            m = re.search(r"position (parmi les [^,]+?(?:, ou parmi les [^,]+?)?)(?: pour les valeurs publiées à leur niveau)?, sans couleur", tg)
            if not m:
                continue
            dits = set(re.findall(r"(régions|départements|intercommunalités)", m.group(1)))
            vus = set(re.findall(r"(?:plus (?:haut|bas|loin|près) que [^ ]+ ?% des|tou(?:s|tes) les autres) "
                                 r"(régions|départements|intercommunalités)", tg))
            if vus - dits:
                pose("Le « Comment lire » nomme le niveau où les lignes sont situées",
                     (r, f"« {m.group(1)[:60]} » pour des lignes situées parmi les {', '.join(sorted(vus - dits))}"))
    # relecture du 28 novembre 2026 : un pourcentage négatif s'écrit avec le signe moins
    for m in re.finditer(r"(?<![\w−-])-\d+(?:,\d+)?\s?%", t):
        pose("Signe moins, et non trait d'union, devant un pourcentage négatif", (r, m.group(0)))

    # 3 quinquies bis. phrase de tête des domaines (relecture du 28 novembre 2026) : la part de chaque page ; la
    # comparaison entre fiche courte et dossier complet croise deux pages et reste dans controler()
    if re.match(r"territoire/(dep|reg|epci)/[^/_][^/]*\.html$", r) and not renvoi(s):
        n = "Phrase de tête des domaines juste (indicateurs comparés à leur repère)"
        debuts = [m.start() for m in re.finditer(r'<section\b[^>]*\bid="d-[a-z-]+"', s)] + [len(s)]
        for a, b in zip(debuts, debuts[1:]):
            sec = s[a:b]
            dom = re.search(r'id="d-([a-z-]+)"', sec).group(1)
            m = re.search(r'<p class="compte">(.*?)</p>', sec, flags=re.S)
            ph = texte(m.group(1)).strip() if m else ""
            # le « Comment lire » ne parle d'un comptage en tête que si le domaine en a un (audit du 30 novembre 2026)
            if not ph and "Le comptage en tête du domaine" in texte(sec):
                pose(n, (r, f"{dom} : « Comment lire » parle d'un comptage absent"))
            # seule la phrase des domaines du contexte compte « les indicateurs du domaine »
            if not r.endswith("-complet.html") or not re.match(r"Sur (les \d+ |l'|le seul )indicateurs? du domaine", ph):
                continue
            lignes = [x for x in re.findall(r'<tr\b[^>]*data-ind="([^"]+)"[^>]*>(.*?)</tr>', sec, flags=re.S)
                      if not x[0].startswith("distp_")]
            dist = [i for i, x in lignes if re.search(r"plus (?:près|loin) que", x)]
            k = re.match(r"Sur (?:les (\d+)|l'indicateur|le seul)", ph.replace("&#39;", "'"))
            k = int(k.group(1)) if k and k.group(1) else 1
            if "comparé" in ph:
                if k >= len(lignes):
                    pose(n, (r, f"{dom} : {k} comparés sur {len(lignes)} indicateurs"))
            elif dist or k != len(lignes):
                pose(n, (r, f"{dom} : « {ph[:60]} » pour {len(lignes)} indicateurs dont {len(dist)} distances"))
    # audit du 30 novembre 2026 : les classes de confirmation des structures définies une seule fois
    if (k := t.count("« à confirmer » quand")) > 1:
        pose("Classes de confirmation des structures définies une seule fois par page", (r, k))

    # 3 sexies. relecture du 11 novembre 2026 : la limite Mayotte d'un seul tenant et ses sources une seule fois ;
    # « la l'ensemble » ; la petite France annoncée seulement si elle est dessinée
    n = "Limite Mayotte d'un seul tenant, sources une seule fois"
    for b in re.findall(r"<(?:p|div)\b[^>]*>(.*?)</(?:p|div)>", s, flags=re.S):
        if "recensement exhaustif mené fin 2025" in b and "À Mayotte" not in b:
            pose(n, (r, "phrase de la limite Mayotte séparée de son sujet"))
    if r.startswith("domaine/"):
        vus = set()
        for x in [texte(x).strip() for x in re.findall(r"<p\b[^>]*>\s*(Sources\b.*?)</p>", s, flags=re.S)]:
            if x and x in vus:
                pose(n, (r, "paragraphe de sources écrit deux fois : " + x[:60]))
            vus.add(x)
    for m in re.finditer(r"\b(?:[Dd]e la|[Ll]a|[Ll]e|[Dd]u) l['’][a-zàâçéèêëîïôûùüÿœæ]", t):
        pose("Aucun article devant l'article élidé (« de la l'ensemble »)", (r, t[max(0, m.start() - 30):m.end() + 20]))
    if re.match(r"territoire/", r) and "La petite France situe la carte" in t and 'class="situer"' not in s:
        pose("Petite France annoncée seulement si elle est dessinée", (r, "petite France annoncée, absente"))

    # 3 octies. audit du 12 novembre 2026 : chaque limite de la page Méthode a un nom lisible ; un seul séparateur des
    # milliers, l'espace fine insécable, dans tout le texte lu
    for x in re.findall(r'<table class="simple limites">(.*?)</table>', s, flags=re.S):
        for c in re.findall(r"<tr><td>(.*?)</td>", x, flags=re.S):
            c = texte(c).strip()
            if "_" in c or not c[:1].isupper():
                pose("Chaque limite de la page Méthode a un nom lisible", (r, c))
    # un lien qui porte le titre d'une partie de la page mais mène ailleurs (audit du 12 novembre 2026, point 22)
    m = re.search(r"<main\b.*?</main>", s, flags=re.S)
    corps = m.group(0) if m else ""
    titres = {texte(x).strip() for x in re.findall(r"<h[23]\b[^>]*>(.*?)</h[23]>", corps, flags=re.S)
              if "<a " not in x}   # un titre qui est lui-même un lien n'a pas d'homonyme
    for h, x in re.findall(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', corps, flags=re.S):
        x = texte(x).strip()
        if x in titres and len(x) >= 12 and not h.startswith("#") and h.split("#")[0] != p.name:
            pose("Un lien au titre d'une partie de la page mène à cette partie", (r, x[:60]))
    # sur le texte brut : texte() ramène toute espace (fine comprise) à l'espace ordinaire (faux défaut sur 1 635
    # pages le 12 novembre 2026) ; une balise devient \x00 pour ne pas souder deux cellules voisines ; rapports des
    # versions passées archivés tels qu'ils ont été publiés
    if not (re.match(r"rapports/(\d{4}-\d{2}-\d{2})/", r) and r.split("/")[1] != ctx["v_site"]):
        brut = html.unescape(re.sub(r"<[^>]+>", "\x00", re.sub(
            r"<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>", "\x00", s, flags=re.S | re.I)))
        k = len(re.findall(r"\d[ \u00a0]\d{3}(?!\d)", brut))
        if k:
            pose("Séparateur des milliers : l'espace fine insécable seulement", (r, f"{k} nombre(s) à espace ordinaire ou large"))

    # 4. DOI écrit sans lien, DOI général présenté comme celui d'une version archivée
    n = "DOI cliquables et nommés selon la version"
    for d in set(re.findall(r"10\.5281/zenodo\.\d+", t)):
        if not re.search(r'href="[^"]*' + re.escape(d) + '"', s):
            pose(n, (r, d))
    for m in re.finditer(r"version archivée[^<]{0,30}<a href=\"https://doi.org/([^\"]+)\"", s):
        if m.group(1) == config.DOI_DONNEES:
            pose(n, (r, "DOI de toutes les versions dit « version archivée »"))
    if f'data-doi="{config.DOI_DONNEES}"' in s and "data-doi-general" in s:
        pose(n, (r, "data-doi porte le DOI de toutes les versions"))

    # 5. textes : termes proscrits, « Figure N. », « moyenne » comme repère
    n = "Vocabulaire (termes proscrits, Figure N., « moyenne » des territoires)"
    # raisons sociales marquées comme telles (noms propres gardés tels quels, 6 novembre 2026) : non lues ici
    tv = texte(sans_raisons_sociales(s)) if 'class="raison-sociale"' in s else t
    for x in termes_proscrits(tv):
        pose(n, (r, x[:140]))
    # infobulles portées par un attribut, que le texte de la page ne contient pas (relecture finale du point 2,
    # 7 décembre 2026)
    sr = sans_raisons_sociales(s) if 'class="raison-sociale"' in s else s
    infos = " | ".join(html.unescape(a) for a in re.findall(r'\s(?:data-tip|data-info|title|aria-label)="([^"]*)"', sr))
    for x in termes_proscrits(infos):
        pose(n, (r, "infobulle : " + x[:130]))
    for m in re.finditer(r"\b(Figure|Tableau|Carte|Graphique)\s+\d+\s*[.:]", t):
        pose(n, (r, t[max(0, m.start() - 30):m.end() + 30]))
    for m in re.finditer(r"\b[Mm]oyenne des (intercommunalités|départements|régions|territoires)\b", t):
        pose(n, (r, t[max(0, m.start() - 40):m.end() + 20]))

    # 6. une profession rare jamais lue pour 10 000 (infobulles, lignes de tableau, phrases courtes)
    motif_r = _motif_rares(ctx["rares"])
    morceaux = re.findall(r"<title>([^<]*)</title>", s) + [" ".join(cellules(l)) for l in re.findall(r"<tr.*?</tr>", s, flags=re.S)]
    for x in morceaux:
        x = html.unescape(x).replace("\u202f", " ").replace("\u00a0", " ")
        if motif_r and motif_r.search(x.lower()) and re.search(r"pour 10 000 hab", x) and "100 000" not in x:
            if not re.search(r"(et|,) [^,]*pour 10 000", x):        # deux nombres, chacun son unité
                pose("Professions rares pour 100 000 habitants", (r, x[:140]))

    # 7. arrondis de la règle unique : une densité de 1 ou plus a une décimale
    for x in [t] + re.findall(r"<title>([^<]*)</title>", s):
        x = html.unescape(x).replace("\u202f", " ").replace("\u00a0", " ")
        for m in re.finditer(r"(?<![\d,])[1-9]\d{0,2},\d{2}(?![\d%])\s(pour 10 000|pour 100 000)", x):
            pose("Arrondis des densités (une décimale à partir de 1)", (r, x[max(0, m.start() - 50):m.end()]))

    # 8. aucun 0 seul : infobulles « 0 pour … », « 0,0 fois », cellules ; les tableaux des rapports Markdown sont
    #    lus dans controler()
    n = "Aucun 0 laissé seul"
    zero = list(_Z.values())
    for x in re.findall(r"<title>([^<]*)</title>", s) + re.findall(r'(?:data-tip|data-info|title)="([^"]*)"', s):
        x = html.unescape(x).replace("\u202f", " ").replace("\u00a0", " ")
        # un 0 suivi de la note qui dit ce qu'il signifie (affichage.ZERO) n'est pas seul
        if re.search(r"(^|[ :]|, )0([,.]0+)? (pour 1|fois l)|, 0([,.]0+)?$", x) and not any(
                x.endswith(", " + z) for z in zero):
            pose(n, (r, x[:120]))
    for l in re.findall(r"<tr.*?</tr>", s, flags=re.S):
        c = cellules(l)
        if re.match(r"(rapports|territoires)/", r) and any(re.fullmatch(r"0", x) for x in c[1:]):
            pose(n, (r, " | ".join(c)[:120]))
        # toutes les pages : une cellule « 0 » porte son infobulle, ou la ligne son signe ou son abréviation
        # (13 novembre 2026)
        elif "<abbr" not in l and 'class="sig' not in l:
            for attrs, x in re.findall(r"<td\b([^>]*)>(.*?)</td>", l, flags=re.S):
                if "title=" not in attrs and html.unescape(re.sub(r"<[^>]+>", "", x)).strip() == "0":
                    pose(n, (r, " | ".join(c)[:120]))
                    break
    # part d'une intercommunalité dans un département : jamais « 0 % » ni « 100 % » quand elle s'étend sur plusieurs
    # départements (audit d'un regard neuf du 1er décembre 2026)
    for m in re.finditer(r'<p class="groupe-note note-deps">(.*?)</p>', s, flags=re.S):
        x = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).replace(" ", " ")
        if re.search(r"\((0|100) % des habitants\)", x):
            pose(n, (r, x[:120]))

    # temps de route publiés : aucune page ne les dit « à venir » (audits des 30 novembre et 1er décembre 2026)
    if ctx["route_publie"]:
        rx_route = re.compile(r"[Tt]emps de route[^.]{0,80}?(est |sont )?à venir")
        for par in re.findall(r"<(?:p|li)\b[^>]*>(.*?)</(?:p|li)>", s, flags=re.S):
            x = html.unescape(re.sub(r"<[^>]+>", "", par))
            m = rx_route.search(x)
            if m:
                pose("Temps de route publiés jamais dits « à venir »", (r, x[max(0, m.start() - 30):m.end() + 10]))

    # titre d'onglet d'une intercommunalité avec son département (homonymes, audit du 30 novembre 2026, A16)
    if r.startswith("territoire/epci/") and 'http-equiv="refresh"' not in s:   # renvois des fusions exclus
        m = re.search(r"<title>([^<]*)</title>", s)
        # le nom peut porter une virgule (« CC de Vitry, Champagne et Der ») : on lit la fin du titre
        if m and not re.search(r"\([^()]+\), (offre de soins et santé mentale|dossier complet)", html.unescape(m.group(1))):
            pose("Titre d'onglet des intercommunalités avec leur département", (r, m.group(1)[:80]))

    # noms des fichiers à télécharger sur une ligne (audit du 13 novembre 2026, R3)
    for x in re.findall(r'<table class="[^"]*\bfichiers\b[^"]*">.*?</table>', s, flags=re.S):
        if "<wbr" in x:
            pose("Noms des fichiers à télécharger jamais coupés", (r, str(x.count("<wbr"))))

    # deux colonnes d'un même tableau au même titre (« Hospitalisation complète en psychiatrie » deux fois, sans le
    # public, relecture du 11 décembre 2026)
    for tete in re.findall(r"<thead\b[^>]*>(.*?)</thead>", s, flags=re.S):
        for ligne in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tete, flags=re.S):
            titres_col = [texte(x).strip() for x in re.findall(r"<th\b[^>]*>(.*?)</th>", ligne, flags=re.S)]
            # un titre répété est permis quand il qualifie chaque fois une colonne différente qui le précède
            # (« Psychologues, Pour 10 000 habitants, Psychiatres, Pour 10 000 habitants »)
            def qualifie(x):
                pos = [i for i, y in enumerate(titres_col) if y == x]
                avant = [titres_col[i - 1] for i in pos if i > 0]
                return len(avant) == len(pos) and len(set(avant)) == len(avant) and x not in avant
            doubles = sorted({x for x in titres_col if x and titres_col.count(x) > 1 and not qualifie(x)})
            if doubles:
                pose("Aucun tableau avec deux colonnes au même titre", (r, doubles[0][:60]))

    # un groupe de mots répété aussitôt après une virgule (audit du 13 novembre 2026, R5), dans les paragraphes
    for par in re.findall(r"<p\b[^>]*>(.*?)</p>", s, flags=re.S):
        x = html.unescape(re.sub(r"<[^>]+>", "", par))
        for m in RX_REPETE.finditer(x):
            if m.group(2)[0].isupper() and m.group(1)[0].islower():
                pose("Aucun groupe de mots répété deux fois de suite", (r, x[max(0, m.start() - 40):m.end() + 20]))

    # « 1er », jamais « 1e » (audit du 13 novembre 2026, R8) ; une raison sociale reste telle quelle
    for x in [t] + re.findall(r"<title>([^<]*)</title>", s) + re.findall(r'(?:title|aria-label)="([^"]*)"', s):
        if re.search(r"(?<![\w,])1e (?:dixième|décile|quart|quartile|centile|tranche|groupe|rang|classe)", html.unescape(x)):
            pose("« 1er », jamais « 1e »", (r, x[:120]))
            break

    # mention de l'IGN des temps de route avec le service et le millésime du réseau (2 décembre 2026)
    m = re.search(r"© IGN – BD TOPO(?!, service d.isochrone de la Géoplateforme, réseau d)", t)
    if m:
        pose("Mention de l'IGN des temps de route avec le service et le millésime du réseau", (r, t[m.start():m.start() + 90]))

    # 10. titres de fiches avec l'article et l'élision (« Fiche de l'Aveyron », « d'Orléans Métropole »)
    for m in re.finditer(r'data-titre="Fiche (de|du|des|d’|de la|de l’) ?([^"]*)"', s):
        if m.group(1) == "de" and re.match(r"[AEIOUYÉÈÊÎÏÔÂH]", m.group(2)):
            pose("Titres des fiches avec l'article du territoire", (r, m.group(0)))

    # 12. tout chiffre d'une figure se lit aussi au survol (règle du 6 novembre 2026)
    for m in re.finditer(r'<svg\b([^>]*role="img"[^>]*)>(.*?)</svg>', s, flags=re.S):
        att, g = m.group(1), m.group(2)
        if 'aria-hidden="true"' in att or "Schéma" in att:
            continue
        g = re.sub(r"<defs>.*?</defs>", "", g, flags=re.S)
        marques = [x for x in re.findall(r"<(?:rect|circle|use)\b[^>]*>", g)
                   # les territoires de contexte, sans valeur à lire (fond gris « nodata »), ne sont pas comptés
                   if 'fill="none"' not in x and "choisi" not in x and "--nodata" not in x and 'class="nd"' not in x
                   and not re.search(r'width="(16|92|12|0)"', x)]
        if len(marques) < 5 or "<g><title>" in g:
            continue
        if g.count("<title>") < .3 * len(marques):
            lab = re.search(r'aria-label="([^"]*)"', att)
            pose("Valeurs des figures lisibles au survol", (r, html.unescape(lab.group(1))[:90] if lab else "figure sans nom"))

    # 15. navigation (audit du 8 novembre 2026, étape 1 validée)
    n = "Navigation : liens entre niveaux, « Autour d'un lieu », pied de page"
    m = re.match(r"territoire/(reg|dep|epci)/([^/]+)\.html$", r)
    if m and not renvoi(s):
        lv = m.group(1)
        tete = re.search(r'<p class="tete-l2">(.*?)</p>', s, flags=re.S)
        tete = tete.group(1) if tete else ""
        if lv in ("dep", "epci") and 'href="../reg/' not in tete:
            pose(n, (r, "pas de lien vers la région"))
        if lv == "epci" and 'href="../dep/' not in tete:
            pose(n, (r, "pas de lien vers le département"))
        if lv in ("reg", "dep") and 'id="territoires-inclus"' not in s:
            pose(n, (r, "pas de liste des territoires contenus"))
        if "zone.html" not in (re.search(r'<p class="tete-outils.*?</p>', s, flags=re.S) or [""])[0]:
            pose(n, (r, "pas d'« Autour d'un lieu » en tête de fiche"))
    pied = re.search(r'<p class="pied-liens">.*?</p>', s, flags=re.S)
    if pied and not ("zone.html" in pied.group(0) and "methode-fichiers.html" in pied.group(0)):
        pose(n, (r, "pied de page sans « Autour d'un lieu » ou « Télécharger les données »"))
    # « Citer et réutiliser » à côté de « Télécharger les données » (décision du 24 novembre 2026)
    if pied and 'methode-citer.html">Citer et réutiliser</a>' not in pied.group(0):
        pose(n, (r, "pied de page sans « Citer et réutiliser »"))
    if "Données sources" in t:
        pose(n, (r, "ancien nom « Données sources »"))

    # 16. une unité n'est jamais répétée dans un titre (relecture du 8 novembre 2026)
    for h in re.findall(r"<h1[^>]*>(.*?)</h1>", s, flags=re.S):
        x = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h)).replace("\u202f", " ").replace("\u00a0", " "))
        if len(re.findall(r"pour 1[0 ]*0 hab", x)) > 1 or x.count("%") > 1:
            pose("Aucune unité répétée dans un titre", (r, x))

    # 16 bis. une unité jamais écrite deux fois de suite dans tout texte lu (audit du 8 novembre 2026) ; le catalogue
    #     est lu dans controler()
    if (m := re.search(r"(pour [^,;.]{6,}), \1\b", t)):
        pose("Aucune unité écrite deux fois de suite", (r, m.group(0)[:80]))

    # 17 bis. un seul lieu par question (26 novembre 2026) : aucune page ne garde un ancien titre de question
    #     d'Explorer ; la table de l'Offre de soins et l'accueil sont lus dans controler()
    for a in ("Les territoires modestes sont-ils moins bien dotés", "À quelle distance des structures de soins vit-on",
              "L'addictologie, de l'offre aux consommations", "L’addictologie, de l’offre aux consommations"):
        if a in t.replace("⁠", ""):
            pose("Un seul lieu par question (titres, table de l'Offre de soins, accueil)", (r, f"ancien titre « {a} »"))

    # 22. aucune trace de programme (audit externe du 30 octobre 2026) : nom de constante ou de variable, message
    #     d'exécution, valeur vide de Python, page annoncée inachevée ; sur toutes les pages depuis le 6 décembre 2026
    #     (un test ne lisait qu'un échantillon). Ni les adresses, ni les nomenclatures officielles de l'ANS (« TRE_R244 »,
    #     « JDV_J34 »), citées par le dictionnaire des données, ne sont des traces.
    x = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", s)
    # adresses, avec ou sans protocole ; <wbr> (coupure permise dans une adresse longue) ne la sépare pas en morceaux
    x = re.sub(r"https?://\S+|\b[\w-]+(?:\.[\w-]+)+/\S*", " ", re.sub(r"<[^>]+>", " ", x.replace("<wbr>", "")))
    for m in RX_TRACE.finditer(x):
        pose("Aucune trace de programme (constante, message d'exécution, valeur vide, page inachevée)", (r, m.group(0)))
    return v


def avec_memoire(argv: list[str]) -> bool:
    """La mémoire des verdicts seulement si elle est demandée (--memoire) : sans elle par défaut, donc toujours avant
    une publication (publier.ps1 ne la demande pas) et avant de montrer un travail fini (règles du projet, partie 4)."""
    return "--memoire" in argv


def _modules_du_projet() -> set[str]:
    """Code du contrôle et des modules du projet qu'il a importés : leur changement invalide la mémoire."""
    dossiers = (str((RACINE / "pipeline").resolve()).lower(), str((RACINE / "outils").resolve()).lower())
    out = {str(Path(__file__).resolve())}
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if f and str(Path(f).resolve()).lower().startswith(dossiers):
            out.add(str(Path(f).resolve()))
    return out


def controler(memoire: bool = False) -> int:
    global CHRONO
    from pipeline.chrono import Chrono
    from pipeline.util import marquer_seance
    marquer_seance()
    CHRONO = Chrono("decisions")
    R = derniers_resultats()
    date = R.name
    sd = json.loads((R / "site_data.json").read_text(encoding="utf-8"))
    pages = pages_publiques(date)
    # le code des scripts n'est pas lu par le lecteur : ses chaînes (« '<title>' + … ») ne sont jamais jugées ; chaque
    # page est lue une fois, en octets pour son empreinte (mémoire des verdicts), puis comme read_text (fins de ligne)
    sources, empreintes = {}, {}
    # le dossier complet est lu avec ses domaines, servis à part dans un fichier compressé, et son empreinte compte ce
    # fichier (point 7, plan B, 10 décembre 2026)
    from pipeline import dossier_domaines as DD
    for p in pages:
        b = p.read_bytes()
        gz = p.with_name(p.name.removesuffix("-complet.html") + DD.SUFFIXE)
        empreintes[p] = MV.empreinte(b + (gz.read_bytes() if p.name.endswith("-complet.html") and gz.exists() else b""))
        s = (DD.lire(p) if p.name.endswith("-complet.html") else b.decode("utf-8")).replace("\r\n", "\n").replace("\r", "\n")
        sources[p] = re.sub(r"<script\b[^>]*>.*?</script\s*>", " ", s, flags=re.S | re.I)
    rel = lambda p: p.relative_to(SITE).as_posix()   # noqa: E731

    # professions rares (règle unique, affichage.unite_prof) et leurs noms, au singulier et au pluriel
    from pipeline.lecture import pluriel
    pop = sd["france"]["pop"]
    rares, communes = set(), set()
    for pr in sd["professions"]:
        n = (sd["france"]["n"].get(pr["id"]) or [None] * 3)[2]
        if not n:
            continue
        noms = {pr["libelle"].lower(), pluriel(pr["libelle"]).lower()}
        (rares if unite_prof(n, pop) == 100000 else communes).update(noms)
    rares -= communes
    v_site = max((d.name for d in (SITE / "rapports").iterdir() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.name)), default="")
    route = (SITE / "donnees" / date / "temps_route_territoires.csv.zip").exists()
    ctx = {"rares": rares, "v_site": v_site, "route_publie": route}

    CHRONO.tour("lecture des pages et professions rares")

    # contrôles qui ne lisent qu'une page : repris de la mémoire pour une page inchangée à l'octet près, sous le même
    # contexte et les mêmes fichiers lus (décision du 6 décembre 2026) ; sinon recontrôlés
    M = MV.Memoire(config.DONNEES / "verdicts" / "decisions.json",
                   {"date": date, "v_site": v_site, "route_publie": route, "python": sys.version, "format": 1},
                   active=memoire)
    par_page = {k: [] for k in CONTROLES_PAR_PAGE}
    refaites = 0
    for p in pages:
        v = M.verdicts(rel(p), empreintes[p])
        if v is None:
            v = verdicts_page(p, sources[p], ctx)
            refaites += 1
        M.garder(rel(p), empreintes[p], v)
        for k, x in v.items():
            par_page[k].extend(x)
    lus = MV.RELEVE.arreter() | _modules_du_projet()
    M.ecrire(MV.dependances(lus, RACINE, {str(p.resolve()) for p in pages}))
    CHRONO.tour(f"contrôles page par page ({refaites} pages contrôlées, {len(pages) - refaites} reprises)")

    def note_page(controle, limite=None):
        x = par_page[controle]
        note(controle, x[:limite] if limite else x, tour=False)

    # 1. liens internes vers un fichier absent
    note("Liens internes vers un fichier absent", liens_absents(sources))
    note_page("Menu à sept entrées et entrée allumée")
    note_page("Mots du programme ou code HTML visibles (undefined, NaN, None, balises)")
    note_page("Aucun intitulé sans texte (« Comment lire. » vide)")
    note_page("Guillemets français tenus par une espace insécable")
    note_page("Limites des sous-lignes de population concernée dites dans leur tableau")
    note_page("Chaque fiche de territoire garde sa carte")
    note_page("Carte des structures : légende et phrase justes quand seules des structures voisines sont dessinées")
    note_page("Ce que compte la position suit ses mots (plus haut, plus bas, plus loin, plus près)")
    note_page("Le « Comment lire » nomme le niveau où les lignes sont situées", 100)
    note_page("Signe moins, et non trait d'union, devant un pourcentage négatif", 50)

    # 3 quinquies bis. la phrase de tête d'un domaine est la même sur la fiche courte et dans le dossier complet
    phrase_dom = {}
    for p, s in sources.items():
        r = rel(p)
        if not re.match(r"territoire/(dep|reg|epci)/[^/_][^/]*\.html$", r) or renvoi(s):
            continue
        debuts = [m.start() for m in re.finditer(r'<section\b[^>]*\bid="d-[a-z-]+"', s)] + [len(s)]
        for a, b in zip(debuts, debuts[1:]):
            sec = s[a:b]
            dom = re.search(r'id="d-([a-z-]+)"', sec).group(1)
            m = re.search(r'<p class="compte">(.*?)</p>', sec, flags=re.S)
            phrase_dom.setdefault((r.replace("-complet", ""), dom), set()).add(texte(m.group(1)).strip() if m else "")
    note("Phrase de tête des domaines juste (indicateurs comparés à leur repère)",
         par_page["Phrase de tête des domaines juste (indicateurs comparés à leur repère)"]
         + [(f, f"{d} : phrase différente entre fiche courte et dossier complet") for (f, d), x in phrase_dom.items()
            if len(x - {""}) > 1])
    note_page("Classes de confirmation des structures définies une seule fois par page", 50)
    note_page("Limite Mayotte d'un seul tenant, sources une seule fois")
    note_page("Aucun article devant l'article élidé (« de la l'ensemble »)")
    note_page("Petite France annoncée seulement si elle est dessinée")
    note_page("Chaque limite de la page Méthode a un nom lisible")
    note_page("Un lien au titre d'une partie de la page mène à cette partie")
    note_page("Séparateur des milliers : l'espace fine insécable seulement")

    # 3 septies. le repère d'une page d'indicateur dit si Mayotte y est comptée, d'après les valeurs mêmes (relecture du
    # 11 novembre 2026, 2.3 : « Mayotte comprise » sous une patientèle calculée sans elle)
    from pipeline import affichage as AF_, fiche_indicateur as FI_
    T_ = AF_.Affichage(sd, R)
    pages_ind = {rel(p): s for p, s in sources.items() if rel(p).startswith("indicateur/")}
    mayotte_rep = []
    for e in AF_.catalogue(sd, R):
        f = f"indicateur/{FI_.slug(e['id'])}.html"
        s = pages_ind.get(f)
        if not s or "Mayotte" not in s:
            continue
        for lv, code in (("dep", "976"), ("reg", "06")):
            S_ = T_.serie(e["id"], lv)
            if S_ is None or S_.med is None:
                continue
            k = S_.codes.index(code) if code in S_.codes else None
            a_valeur = k is not None and S_.v[k] is not None and S_.v[k] == S_.v[k]
            dit = texte(s)
            if a_valeur and "sauf Mayotte" in dit:
                mayotte_rep.append((f, "dit « sauf Mayotte », qui a une valeur"))
            if not a_valeur and "Mayotte comprise" in dit:
                mayotte_rep.append((f, "dit « Mayotte comprise », qui n'a pas de valeur"))
            break
    note("Repère des pages d'indicateur : Mayotte dite comptée seulement si elle l'est", mayotte_rep)

    note_page("DOI cliquables et nommés selon la version")
    note_page("Vocabulaire (termes proscrits, Figure N., « moyenne » des territoires)")
    note_page("Professions rares pour 100 000 habitants")
    note_page("Arrondis des densités (une décimale à partir de 1)")

    # 8. aucun 0 seul : tableaux des rapports Markdown, puis les pages
    zeros = []
    for f in sorted(R.glob("rapport*.md")) + sorted((R / "territoires").glob("*.md")):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.startswith("|") and re.search(r"\| 0 (?=\|)", l):
                zeros.append((f.name, l[:120]))
    note("Aucun 0 laissé seul", zeros + par_page["Aucun 0 laissé seul"])

    note_page("Temps de route publiés jamais dits « à venir »")
    note_page("Titre d'onglet des intercommunalités avec leur département")
    note_page("Noms des fichiers à télécharger jamais coupés")
    note_page("Aucun tableau avec deux colonnes au même titre")
    note_page("Aucun groupe de mots répété deux fois de suite")
    note_page("« 1er », jamais « 1e »")
    note_page("Mention de l'IGN des temps de route avec le service et le millésime du réseau")

    # 9. un même chiffre sur la fiche et dans le rapport du département (effectif et densité, toutes les professions
    #    des deux tableaux, tous les départements)
    ecarts = []
    for fiche in sorted((SITE / "territoire" / "dep").glob("*.html")):
        c = fiche.stem
        f = DD.lire(fiche)
        fi = {}
        for ligne in re.findall(r'<tr id="l-prof-[a-z-]+-all".*?</tr>', f, flags=re.S):
            th = re.search(r"<th[^>]*>(.*?)</th>", ligne, flags=re.S)
            eff = re.search(r'<td class="eff">(.*?)</td>', ligne, flags=re.S)
            v = re.search(r'<td class="v"[^>]*>(.*?)</td>', ligne, flags=re.S)
            if not (th and eff and v):
                continue
            b = re.search(r"<b>(.*?)</b>", v.group(1), flags=re.S)
            net = lambda x: html.unescape(re.sub(r"<[^>]+>", " ", x)).replace(" ", " ").replace(" ", " ")  # noqa: E731
            e = re.sub(r"\s+", " ", net(eff.group(1))).replace("petit effectif", "").strip()
            e = re.sub(r" inscrits?$", "", e)
            d = re.sub(r"\s+", " ", net(b.group(1) if b else v.group(1))).strip()
            fi[re.sub(r"\s+", " ", net(th.group(1))).strip().lower()] = (e, d)
        for dom in ("sante", "sante-mentale"):
            r = SITE / "territoires" / date / f"dep-{c}-{dom}.html"
            if not r.exists():
                continue
            for t in re.findall(r"<table.*?</table>", r.read_text(encoding="utf-8"), flags=re.S):
                lignes = re.findall(r"<tr.*?</tr>", t, flags=re.S)
                if not lignes or cellules(lignes[0])[:2] != ["Profession", "Effectif"]:
                    continue
                for l in lignes[1:]:
                    x = cellules(l)
                    nom = re.sub(r" \(pour 100 000\)$", "", x[0]).lower()
                    cle = next((k for k in fi if k in (nom, pluriel(nom))), None)
                    if not cle:
                        continue
                    eff_f, dens_f = fi[cle]
                    eff_r = x[1].replace("aucun", "0")
                    dens_r = x[2]
                    if eff_f.replace("aucun", "0") != eff_r or (dens_r not in ("aucun inscrit",) and dens_f != dens_r):
                        ecarts.append((f"dep {c} {cle}", f"fiche {eff_f} / {dens_f}, rapport {eff_r} / {dens_r}"))
                break
    note("Même effectif et même densité sur la fiche et dans le rapport du département", ecarts)
    note_page("Titres des fiches avec l'article du territoire")

    # 11. PDF nationaux : un nombre jamais coupé entre ses groupes de chiffres en fin de ligne
    pdf = []
    try:
        from pypdf import PdfReader
        for f in sorted((SITE / "rapports" / date).glob("*.pdf")):
            for i, pg in enumerate(PdfReader(str(f)).pages, 1):
                lignes = (pg.extract_text() or "").splitlines()
                for a, b in zip(lignes, lignes[1:]):
                    if nombre_coupe(a, b):
                        pdf.append((f"{f.name} p. {i}", f"{a.strip()[-30:]} / {b.strip()[:20]}"))
    except ImportError:
        pdf.append(("pypdf", "absent, contrôle des PDF non fait"))
    note("PDF : nombres jamais coupés en fin de ligne", pdf)
    note_page("Valeurs des figures lisibles au survol")

    # 13. règle d'affichage des chiffres sur tout le site (pipeline/controle_affichage.py) : même valeur, même repère et
    #     même statut sur toutes les pages et dans les CSV. Faite ici aussi, car une reconstruction de quelques pages
    #     (pipeline.site --pages) la laisse au contrôle d'avant publication.
    from pipeline import controle_affichage
    regle = [("règle d'affichage", t[:200]) for n, t in controle_affichage.controler(SITE, R, sd) if n == "bloquant"]
    note("Règle d'affichage des chiffres (même valeur, même repère, même statut partout)", regle)

    # 14. ne rien perdre (registre 18) : une figure que le rapport annonce existe, et aucune figure de la version
    #     précédente ne manque à celle-ci (7 novembre 2026 : la carte bivariée de santé mentale avait disparu sans bruit,
    #     son échec n'était qu'un avertissement du journal et le site retire en silence un emplacement vide)
    perdues = []
    faites = {p.stem for p in (R / "graphiques").glob("*.svg")}
    # un tableau-figure s'écrit en HTML (formes_sm, 13 décembre 2026) : annoncé, il existe s'il a son fichier
    tableaux = {p.stem for p in (R / "graphiques").glob("*.html")}
    for md in sorted(R.glob("rapport*.md")):
        for nom in re.findall(r"<!--GRAPHIQUE (\S+)-->", md.read_text(encoding="utf-8")):
            if nom not in faites | tableaux:
                perdues.append((md.name, nom, "annoncée, absente"))
    avant = [p for p in sorted((RACINE / "resultats").glob("20*")) if p.name < date and (p / "graphiques").is_dir()
             and any((p / "graphiques").glob("*.svg"))]
    if avant:
        for nom in sorted({p.stem for p in (avant[-1] / "graphiques").glob("*.svg")} - faites):
            perdues.append((avant[-1].name, nom, "présente dans la version précédente, absente ici"))
    note("Aucune figure perdue (annoncée par le rapport, présente dans la version précédente)", perdues)
    note_page("Navigation : liens entre niveaux, « Autour d'un lieu », pied de page")
    note_page("Aucune unité répétée dans un titre")

    # 17. catalogue des indicateurs complet (navigation, étape 2) : chaque page d'indicateur y figure, chaque entrée mène
    #     à une page qui existe (8 novembre 2026 : « prof:allergologue:all » perdait son lien, 216 sur 217)
    cat_pb = []
    f_cat = SITE / "presentation" / "catalogue.json"
    if f_cat.exists():
        C = json.loads(f_cat.read_text(encoding="utf-8"))
        dans = {x["page"] for x in C}
        cat_pb += [(p, "page d'indicateur absente du catalogue") for p in sorted(rel(q) for q in (SITE / "indicateur").glob("*.html")) if p not in dans]
        cat_pb += [(x["page"], "entrée du catalogue sans page") for x in C if not (SITE / x["page"]).exists()]
    else:
        cat_pb.append(("presentation/catalogue.json", "absent"))
    note("Catalogue des indicateurs complet", cat_pb)

    # 16 bis. une unité jamais écrite deux fois de suite, dans tout texte lu (page par page) et dans le catalogue
    rep = re.compile(r"(pour [^,;.]{6,}), \1\b")
    deux = list(par_page["Aucune unité écrite deux fois de suite"])
    if f_cat.exists():
        deux += [("presentation/catalogue.json", x["nom"]) for x in json.loads(f_cat.read_text(encoding="utf-8")) if rep.search(x["nom"])]
    note("Aucune unité écrite deux fois de suite", deux)

    # 17 bis. un seul lieu par question (26 novembre 2026) : anciens titres (page par page), table de l'Offre de soins
    #     et accueil
    from pipeline import questions as QQ
    lieux = list(par_page["Un seul lieu par question (titres, table de l'Offre de soins, accueil)"])
    offre = SITE / "domaine" / "offre-de-soins.html"
    if offre in sources:
        so = sources[offre]
        for fam, L in QQ.FAMILLES.items():
            page = QQ.PAGES[fam][0]
            cible = (SITE / "domaine" / f"{page}.html")
            cs = cible.read_text(encoding="utf-8") if cible.exists() else ""
            for k, _q in enumerate(L, 1):
                # l'ancre de chaque question (questions.ancre) : q9a, q9b et q12 ne décalent pas les autres
                a = QQ.ancre(fam, k - 1)
                if f'href="{page}.html#{a}"' not in so or f'id="{a}"' not in cs:
                    lieux.append(("domaine/offre-de-soins.html", f"{page}, question {a} sans lien ou sans section"))
    acc = SITE / "index.html"
    if acc in sources:
        q = re.search(r'<ul class="questions">(.*?)</ul>', sources[acc], flags=re.S)
        if q and "explorer.html" in q.group(1):
            lieux.append(("index.html", "question de santé mentale envoyée vers Explorer"))
    note("Un seul lieu par question (titres, table de l'Offre de soins, accueil)", lieux)
    note_page("Aucune trace de programme (constante, message d'exécution, valeur vide, page inachevée)")

    # 18. recherche de l'en-tête et réponses directes (outils/controle_recherche.py) : articles, « aucun » sans position,
    #     département de rattachement, pluriels, codes postaux, et requêtes types essayées dans le navigateur
    sys.path.insert(0, str(RACINE / "outils"))
    import controle_recherche
    note("Recherche de l'en-tête et réponses directes", controle_recherche.controler())

    # 19. l'intervalle de confiance à 95 % porte ce seul nom partout, jamais « fourchette plausible » (audit du
    #     27 novembre 2026), dans les pages, les scripts, les données et les rapports de la version
    note("Intervalle de confiance à 95 % nommé de même partout (jamais « fourchette plausible »)",
         fourchettes_plausibles(date, SITE, sorted(R.glob("rapport*.md"))))

    # 20. typologie des intercommunalités (audit d'un regard neuf du 30 novembre 2026, A10) : ni « nettement », mot de
    #     la règle des couleurs, ni « ne classe aucun territoire » ; un seul jeu de noms de groupes, jamais recopié
    #     dans le JavaScript
    note("Typologie : noms des groupes formés en un seul endroit, sans « nettement » ni « aucun territoire » classé",
         textes_typologie(sd, SITE, sorted(R.glob("rapport*.md"))))

    # 21. poids du site publié sous le plafond (GitHub Pages refuse plus de 1 Go ; plan du 29 novembre 2026, plafond
    #     abaissé après chaque allègement jusqu'à config.POIDS_SITE_BUT_MO)
    note(f"Poids du site publié sous {config.POIDS_SITE_PLAFOND_MO} Mo ({poids_publie()[0] / 1e6:.0f} Mo, but "
         f"{config.POIDS_SITE_BUT_MO} Mo)", poids_trop_lourd())
    # 21 bis. aucune page de territoire sans territoire (copie de travail oubliée, 10 décembre 2026)
    note("Chaque page de territoire a les données de son territoire ou renvoie vers une autre", pages_territoire_orphelines())
    # 22. contours des cartes des fiches servis par le fichier de leur niveau (9 décembre 2026)
    note("Contours des cartes des fiches présents dans le fichier de leur niveau", contours_absents(sources))

    # compte rendu
    total = 0
    print(f"Contrôle des décisions sur le site construit ({date}), {len(pages)} pages")
    for k, v in defauts.items():
        total += len(v)
        if not v:
            print(f"  ok      {k}")
        else:
            print(f"  {len(v):>5}   {k}")
            for x in v[:3]:
                print(f"            {x}")
    print("Aucun défaut." if not total else f"{total} défaut(s).")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(controler(memoire=avec_memoire(sys.argv[1:])))
