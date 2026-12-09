"""Contrôle de la mise en page des rapports PDF, titres restés seuls en bas de page, pages presque vides et texte
qui se copie abîmé (césures invisibles ou mots coupés par une espace).

    python outils\\controle_pdf.py [dossier de la version, par défaut la plus récente de site\\rapports]

Pour chaque PDF, les titres (h1 à h4) de la page HTML correspondante sont cherchés dans le texte de chaque page. Un titre
parmi les dernières lignes d'une page est signalé, comme une page qui ne porte que quelques lignes. Le texte extrait du
PDF est aussi comparé aux mots de la page HTML : une césure invisible (U+00AD) ou un mot coupé en deux par une espace
(« rap port ») est signalé, c'est ce que copierait un lecteur (audit externe du 30 octobre 2026). Code de sortie 0 si
tout va bien, 10 sinon. Le rendu des pages est aussi contrôlé (pypdfium2) : un texte imprimé sous 6 points et
une page remplie à moins de moitié au milieu d'une partie sont signalés (9 décembre 2026).
"""
from __future__ import annotations

import re
import sys
from html import unescape
from pathlib import Path

from pypdf import PdfReader

RACINE = Path(__file__).resolve().parent.parent


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", t))).strip().lower()


def titres(html: str) -> list[str]:
    return [norm(m) for m in re.findall(r"<h[1-4][^>]*>(.*?)</h[1-4]>", html, flags=re.S) if norm(m)]


MOT = re.compile(r"[a-zà-öø-ÿœæ]+", re.I)


def mots_coupes(texte: str, vocabulaire: set[str]) -> list[str]:
    """Mots du texte extrait coupés par une césure invisible ou par une espace. Un morceau absent du vocabulaire de la
    page HTML qui, collé au suivant, redonne un mot de ce vocabulaire est un mot coupé (« rap port »). Une coupure en
    fin de ligne avec son tiret (« médico-psychologique ») n'est pas comptée, c'est une vraie coupure de mise en page."""
    out = [m.group(0) for m in re.finditer(r"\w+­\s*\w+", texte)]
    # paires de mots qui se chevauchent (« Ce rap », « rap port »), d'où l'anticipation
    for m in re.finditer(r"(?<![\wà-öø-ÿœæ])(?=([a-zà-öø-ÿœæ]{2,}) ([a-zà-öø-ÿœæ]{2,})(?![\wà-öø-ÿœæ]))", texte,
                         flags=re.I):
        a, b = m.group(1).lower(), m.group(2).lower()
        if (a + b) in vocabulaire and (a not in vocabulaire or b not in vocabulaire):
            out.append(f"{m.group(1)} {m.group(2)}")
    return out


def controle_texte(pdf: Path, html: Path, exemples: int = 5) -> list[str]:
    """Texte copié depuis le PDF, mots coupés comptés sur tout le document."""
    vocab = {w.lower() for w in MOT.findall(norm(html.read_text(encoding="utf-8")))}
    texte = "\n".join(p.extract_text() or "" for p in PdfReader(pdf).pages)
    c = mots_coupes(texte, vocab)
    if not c:
        return []
    return [f"{pdf.name}, {len(c)} mot(s) coupé(s) dans le texte copié, par exemple "
            + ", ".join(f"« {x} »" for x in list(dict.fromkeys(c))[:exemples])]


def controle(pdf: Path, html: Path) -> list[str]:
    ts = [t[:45] for t in titres(html.read_text(encoding="utf-8")) if len(t) > 3]
    pb = []
    pages = PdfReader(pdf).pages
    for k, page in enumerate(pages, 1):
        lignes = [norm(x) for x in (page.extract_text() or "").split("\n") if norm(x)]
        # numéro de page ou pied éventuel ignorés
        while lignes and re.fullmatch(r"\d+( / \d+)?", lignes[-1]):
            lignes.pop()
        if not lignes:
            continue
        # la dernière ligne, ou l'avant-dernière quand la dernière est aussi un titre (un mot de fin de cellule de
        # tableau, « handicap », n'est pas un titre, faux signal du 13 octobre 2026)
        est_titre = lambda l: any(t[:30] and l.startswith(t[:30]) and len(l) <= len(t) + 3 for t in ts)  # noqa: E731
        fin = lignes[-2:] if len(lignes) >= 2 and est_titre(lignes[-1]) else lignes[-1:]
        for t in ts:
            # la ligne doit être le titre lui-même, pas une phrase qui commence par les mêmes mots
            if any(t[:30] and l.startswith(t[:30]) and len(l) <= len(t) + 3 for l in fin):
                pb.append(f"{pdf.name}, page {k}, titre en bas de page, « {t[:60]} »")
                break
        # la page presque vide, comptée ici en lignes jusqu'au 9 décembre 2026, est mesurée par controle_rendu, qui sait
        # ce qui ouvre la page suivante (une partie, une carte pleine page)
    return pb


# Rendu des pages (relecture des PDF du 9 décembre 2026) : le texte extrait par pypdf ne dit ni la taille des lettres
# ni la place occupée. pypdfium2 rend chaque page et lit la taille de chaque lettre (en pixels CSS, 14 px = 10,5 pt).
TAILLE_MIN_PT = 6          # en dessous, un texte imprimé ne se lit plus (légendes des cartes réduites, 3 à 4 points)
REMPLISSAGE_MIN = .50      # une page remplie à moins de moitié au milieu d'une partie laisse un trou
REMPLISSAGE_MIN_SECTION = .25   # avant une section (h3, h4) ou une figure dont le premier bloc ne tient pas : un quart


def titres_de_parties(html: str) -> tuple[list[str], list[str]]:
    """Ce qui peut ouvrir la page suivante, en quarante signes sans espaces (_compact) : ce qui ne partage pas sa page (titres h2, grandes parties
    de site._parties_imprimees, annexe technique ajoutée à l'impression, figure en hauteur imprimée sur presque toute
    une page), puis les titres de section (h3, h4) et les autres figures, dont le premier bloc peut ne pas tenir."""
    sys.path.insert(0, str(RACINE))
    from pipeline.site import _parties_imprimees
    corps = _parties_imprimees(html)
    court = lambda t: _compact(norm(t))[:40]  # noqa: E731
    parties = [court(a or b) for a, b in re.findall(r'<h2[^>]*>(.*?)</h2>|<h3 class="partie"[^>]*>(.*?)</h3>', corps,
                                                     flags=re.S) if (a or b).strip()]
    # l'annexe, ajoutée à l'impression, par son titre et sa première phrase : « Pour aller plus loin, annexe technique
    # A3 » ne l'ouvre pas
    parties.append("annexetechniquelesdétailsdeméthode")
    sections = [court(t) for t in re.findall(r"<h[34][^>]*>(.*?)</h[34]>", corps, flags=re.S) if t.strip()]
    for fig in re.findall(r"<figure\b.*?</figure>", corps, flags=re.S):
        # titre et dimensions lus dans la même figure ; même règle que site.md_html : une figure au moins aussi haute
        # que large s'imprime sur presque une page
        leg = re.search(r'<span class="leg">(.*?)</span>', fig, flags=re.S)
        vb = re.search(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"', fig)
        if leg and vb:
            (parties if float(vb.group(2)) >= float(vb.group(1)) else sections).append(court(leg.group(1)))
    return parties, sections


def _compact(t: str) -> str:
    """Texte comparable entre la page HTML et le PDF : sans espaces (le PDF perd l'espace fine des nombres, « 10 000 »
    s'y lit « 10000 »), en minuscules, apostrophe droite."""
    return re.sub(r"\s", "", t).lower().replace("’", "'")


def _texte_sans_pied(texte: str) -> str:
    """Texte d'une page sans son pied (titre du rapport, numéro de page), dans l'ordre de lecture."""
    lignes = [norm(x) for x in texte.replace("\r", "").split("\n")]
    return " ".join(x for x in lignes if x and not x.startswith("ubi cura,") and not re.fullmatch(r"page \d+ sur \d+", x))


def controle_rendu(pdf: Path, html: Path | None = None) -> list[str]:
    """Texte imprimé sous TAILLE_MIN_PT, et page remplie à moins de REMPLISSAGE_MIN au milieu d'une partie (moins de
    REMPLISSAGE_MIN_SECTION avant le titre d'une section) : une page qui précède l'ouverture d'une partie (titres lus
    dans la page HTML) ou une page qu'une grande figure occupe tout entière n'est pas signalée, son reste ne peut pas
    se remplir."""
    import numpy as np
    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    parties, sections = titres_de_parties(html.read_text(encoding="utf-8")) if html else ([], [])
    pb, remplis, debuts = [], [], []
    sys.path.insert(0, str(RACINE))
    from pipeline import aide as _aide
    aide = _compact(_aide.texte())
    doc = pdfium.PdfDocument(str(pdf))
    n = len(doc)
    try:
        for i in range(n):
            page = doc[i]
            tp = page.get_textpage()
            petits = []
            for k in range(tp.count_chars()):
                u = R.FPDFText_GetUnicode(tp, k)
                # le « ! » est écarté : c'est le pictogramme dessiné dans le rond ocre du signal (5 à 7 par figure de
                # petits multiples, vers 4,6 points), pas un texte à lire ; un « ! » de texte courant n'est jamais seul
                if u <= 32 or u == 33:
                    continue
                taille = R.FPDFText_GetFontSize(tp, k) * .75
                if 0 < taille < TAILLE_MIN_PT:      # une taille illisible (0) n'est pas un petit texte
                    petits.append(taille)
            if len(petits) > 5:
                pb.append(f"{pdf.name}, page {i + 1}, texte imprimé sous {TAILLE_MIN_PT} points "
                          f"({len(petits)} lettres, jusqu'à {str(round(min(petits), 1)).replace('.', ',')} points)")
            debut = _compact(_texte_sans_pied(tp.get_text_range()))
            # la ligne des numéros d'aide reste avec la figure ou le tableau qui la suit : le titre vient après elle
            debuts.append((debut[len(aide):] if debut.startswith(aide) else debut)[:200])
            im = page.render(scale=.4, rev_byteorder=True)
            a = np.frombuffer(im.buffer, np.uint8).reshape(im.height, im.stride)[:, :im.width * im.n_channels]
            a = a.reshape(im.height, im.width, im.n_channels)[:, :, :3]
            encre = (a.min(axis=2) < 235).any(axis=1)
            y0, y1 = int(im.height * 16 / 297), int(im.height * 276 / 297)   # pied de page exclu
            lignes = np.where(encre[y0:y1])[0]
            remplis.append((lignes.max() + 1) / (y1 - y0) if len(lignes) else 0)
    finally:
        doc.close()
    for i in range(1, n - 1):
        # seul un titre en tête de la page suivante l'ouvre : un titre court (« Santé ») cité plus loin dans le texte
        # excusait une page sur quatre (relecture indépendante du 9 décembre 2026)
        ouvre = lambda ts: any(t and debuts[i + 1].startswith(t) for t in ts)  # noqa: E731
        seuil = REMPLISSAGE_MIN_SECTION if ouvre(sections) else REMPLISSAGE_MIN
        if remplis[i] < seuil and not ouvre(parties):
            pb.append(f"{pdf.name}, page {i + 1}, page remplie à {remplis[i]:.0%} au milieu d'une partie")
    return pb


def main() -> int:
    dossier = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((RACINE / "site" / "rapports").glob("20*"))[-1]
    pb, vus = [], 0
    for pdf in sorted(dossier.glob("*.pdf")):
        html = dossier / f"{pdf.stem}.html"
        if not html.exists():
            pb.append(f"{pdf.name}, aucune page HTML {html.name} à côté, PDF non contrôlé")
            continue
        vus += 1
        pb += controle(pdf, html) + controle_texte(pdf, html) + controle_rendu(pdf, html)
    if not vus:   # un contrôle qui n'a rien vu ne réussit pas (relecture indépendante du 9 décembre 2026)
        pb.append(f"aucun PDF de rapport contrôlé dans {dossier}")
    for x in pb:
        print(x)
    print(f"{len(pb)} défaut(s) de mise en page des PDF dans {dossier} ({vus} PDF contrôlé(s))")
    return 10 if pb else 0


if __name__ == "__main__":
    sys.exit(main())
