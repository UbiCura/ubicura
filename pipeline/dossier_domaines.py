"""Les domaines du dossier complet servis à part, compressés (point 7, plan B, décision de construction du 10 décembre
2026, docs/superpowers/specs/2026-12-10-point7-fiche-gabarit-donnees-design.md).

Le dossier complet s'écrit comme avant, puis se coupe en deux. La page garde le haut (tuiles, carte, « En bref ») et le
bas (« Comparer », « Confiance », citation). Les bandes de domaine, de la première à « Comparer », partent dans
<code>-domaines.gz, que la page décompresse et insère à la place réservée (presentation/domaines.js). Le texte
inséré est celui qu'écrit le Python, octet pour octet. Les scripts de la fin de page sont rendus inertes par la coupe
(type="text/x-uc-attente") et rejoués dans leur ordre une fois les domaines insérés : tout le JavaScript de la page
s'exécute une fois, sur le dossier entier, comme avant. Les tests et les contrôles lisent la page réassemblée par lire().
"""
import gzip
import hashlib
import re
from pathlib import Path

DEBUT = '<section class="bande dom'
FIN = '<section class="bande comparer-avec'
SUFFIXE = "-domaines.gz"
SCRIPT = "domaines.js"
ATTENTE = '<script type="text/x-uc-attente"'
_SCRIPT_OUVERT = re.compile(r"<script(?=[\s>])")
# la place réservée, une seule par page ; l'empreinte du contenu est dans l'adresse, pour qu'un navigateur ne garde pas
# l'ancien fichier d'une page neuve (GitHub Pages ignore la requête et garde chaque fichier dix minutes en cache : une
# page encore en cache peut lire un fichier neuf pendant ce temps) ; lire() refuse une page et un fichier désaccordés
_PLACE = re.compile(r'<div id="domaines" data-src="([^"?]+)(?:\?v=([0-9a-f]+))?"[^>]*>.*?</noscript></div>'
                    r'<script src="[^"]*presentation/domaines\.js[^"]*"></script>', re.S)
_NOMBRES = {1: "du domaine", 2: "des deux domaines", 3: "des trois domaines", 4: "des quatre domaines",
            5: "des cinq domaines", 6: "des six domaines", 7: "des sept domaines", 8: "des huit domaines",
            9: "des neuf domaines"}


def empreinte(fragment: str) -> str:
    return hashlib.sha1(fragment.encode("utf-8")).hexdigest()[:10]


def copier_script(site: Path) -> str:
    """Copie le chargeur des domaines dans presentation/ et rend l'empreinte de son contenu, mise dans son adresse."""
    texte = (Path(__file__).resolve().parent.parent / "gabarits" / "presentation" / SCRIPT).read_bytes()
    (site / "presentation").mkdir(parents=True, exist_ok=True)
    (site / "presentation" / SCRIPT).write_bytes(texte)
    return hashlib.sha1(texte).hexdigest()[:10]


def place(code: str, fragment: str, version: str = "") -> str:
    """La place réservée : l'adresse du fichier compressé et, sans JavaScript, le paragraphe de la planche du
    10 décembre 2026 (prototypes/fiche_2026-12-10/dossier_sans_script.html), mot pour mot."""
    n = fragment.count(DEBUT)
    titre = _NOMBRES.get(n, f"des {n} domaines")
    return (f'<div id="domaines" data-src="{code}{SUFFIXE}?v={empreinte(fragment)}">'
            '<noscript><section class="bande encadre" id="sans-script">'
            f'<h2 class="titre-bande">Le détail {titre}</h2>'
            "<p>Le détail des domaines, de la santé mentale aux distances, s’affiche avec JavaScript, désactivé dans ce "
            "navigateur. Les chiffres clés et la carte ci-dessus restent lisibles. L’essentiel se lit dans la "
            f'<a href="{code}.html">fiche courte</a>, et toutes les données se téléchargent depuis la page '
            '<a href="../../methode-fichiers.html">Télécharger les données</a>.</p></section></noscript></div>'
            f'<script src="../../presentation/{SCRIPT}?v={version}"></script>')


def separer(html: str, code: str, version: str = "") -> tuple[str, str]:
    """(page avec la place réservée, fragment des domaines). Le fragment va de la première bande de domaine jusqu'à la
    bande « Comparer avec », exclue ; les scripts qui suivent sont rendus inertes, rejoués par le chargeur."""
    i, j = html.find(DEBUT), html.find(FIN)
    if i < 0 or j < 0 or j < i or html.count(FIN) != 1 or DEBUT in html[j:] or _PLACE.search(html) or ATTENTE in html:
        raise ValueError(f"dossier complet {code} : bandes de domaine introuvables ou mal placées")
    fragment, fin = html[i:j], html[j:]
    # un script des domaines resterait inerte une fois inséré par le navigateur (insertAdjacentHTML)
    if "<script" in fragment:
        raise ValueError(f"dossier complet {code} : un script dans les domaines ne s'exécuterait pas")
    if len(_SCRIPT_OUVERT.findall(fin)) != fin.count("</script>"):
        raise ValueError(f"dossier complet {code} : balises de script illisibles en fin de page")
    return html[:i] + place(code, fragment, version) + _SCRIPT_OUVERT.sub(ATTENTE, fin), fragment


def reassembler(page: str, fragment: str) -> str:
    places = list(_PLACE.finditer(page))
    if len(places) != 1:
        raise ValueError(f"{len(places)} places réservées pour les domaines, une attendue")
    m = places[0]
    return page[:m.start()] + fragment + page[m.end():].replace(ATTENTE, "<script")


def ecrire(dossier: Path, code: str, fragment: str) -> str:
    """Écrit <code>-domaines.gz (gzip niveau 9, sans date : deux constructions donnent les mêmes octets) ; rend
    l'empreinte du fragment."""
    (dossier / f"{code}{SUFFIXE}").write_bytes(gzip.compress(fragment.encode("utf-8"), compresslevel=9, mtime=0))
    return empreinte(fragment)


def lire(chemin: Path) -> str:
    """Le dossier complet tel que le lecteur le voit, domaines insérés. Une page sans place réservée se lit telle
    quelle. Comme le navigateur, un fichier qui ne commence pas par les deux octets de gzip se lit comme du texte."""
    page = Path(chemin).read_text(encoding="utf-8")
    m = _PLACE.search(page)
    if not m:
        return page
    brut = Path(chemin).with_name(m.group(1)).read_bytes()
    fragment = gzip.decompress(brut).decode("utf-8") if brut[:2] == b"\x1f\x8b" else brut.decode("utf-8")
    if m.group(2) and m.group(2) != empreinte(fragment):
        raise ValueError(f"{chemin} : fichier des domaines d'une autre version (empreinte {empreinte(fragment)}, "
                         f"attendue {m.group(2)})")
    return reassembler(page, fragment)
