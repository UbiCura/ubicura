"""Site statique (chantier 6). Pages générées avec Jinja2 à partir des résultats de chaque exécution.

site/index.html                      accueil, chiffres clés et « En bref »
site/index.html                      atlas, première page du site (atlas.html y renvoie)
site/rapports.html                   liste des versions
site/rapports/AAAA-MM-JJ/            sante-mentale.html, sante.html et leurs PDF
site/territoires/                    rapports par région et par département (dernière version seulement)
site/methode.html                    sources, contrôles, indicateurs, libellés, licences, fichiers
site/donnees/AAAA-MM-JJ/             CSV à télécharger et dictionnaire des colonnes
site/publications.html               page réservée (chantier 9)
site/a-propos.html                   présentation, indépendance, citation, contact (texte dans contenus/a_propos.md)

Chaque version datée de resultats/ devient une version des rapports. Les PDF sont imprimés par un
navigateur sans fenêtre (Edge sous Windows, Chromium ou Chrome sous Linux). Usage seul,
python -m pipeline.site"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import config, dictionnaire, limites, mises_a_jour, suivre
from .lecture import nombre, date_longue
from .util import JOURNAL, controles_publics, date_version, lire_meta, log

SITE = Path(os.environ["OFFRE_SOINS_SITE"]) if os.environ.get("OFFRE_SOINS_SITE") else config.RACINE / "site"

# Réglage unique de la présentation (30 octobre 2026). Les choix actuels sont le défaut, texte justifié avec
# césures et fond clair (validation du 31 octobre 2026, fond sombre au choix). Les options de l'audit esthétique se basculent ici, une seule fois pour tout le site.
#   texte  "justifie" (règle 8 du registre) ou "gauche" (audit, en drapeau sur 68 caractères)
#   fond   "light" (défaut du site depuis le 31 octobre 2026), "dark" ou "chaud" (audit, blanc cassé chaud) ; le
#          bouton du site passe au fond sombre, puis revient au fond clair choisi par fond_clair
#   accueil "portail" (nouvel accueil, recherche, domaines et fiches) ou "atlas" (l'atlas en première page, décision
#          du 28 octobre 2026, à reconfirmer en voyant le nouvel accueil)
PRESENTATION = {"texte": "justifie", "fond": "light", "fond_clair": "light", "accueil": "portail",
                # « moyenne » (règle actuelle) ou « position » (variante B2 de l'audit de contrôle du 30 octobre 2026,
                # en attente : repère nommé « Ensemble », position du territoire, couleur par quart)
                "repere": "moyenne"}
GABARITS = config.RACINE / "gabarits"
RAPPORTS = {"sante-mentale": ("rapport_sante_mentale.md", "Rapport santé mentale"),
            "sante": ("rapport_sante.md", "Rapport santé")}


# ---------------------------------------------------------------- Markdown vers HTML
# données de chaque figure, par début de nom de figure (fichier CSV de la version, lien sous la figure)
DONNEES_FIGURES = [("jeunes_courbe_sm", "gestes_jeunes_france.csv"), ("jeunes_carte_sm", "gestes_jeunes_departements.csv"),
                   ("statut_lits_sm", "psychiatrie_hopital.csv"), ("carte_prive_lucratif_sm", "psychiatrie_hopital.csv"),
                   ("formes_sm", "psychiatrie_hopital.csv"), ("addicto_regions", "sante_mentale_sante_publique_france.csv"), ("lorenz_", "lorenz.csv"), ("effet_ville_", "correlations_contexte.csv"),
                   ("escalier_", "escalier_social.csv"), ("entonnoir_", "entonnoir.csv"), ("porte_", "porte_offre.csv"),
                   ("distance_", "accessibilite_communes.csv"), ("parcours_", "parcours_activites.csv"),
                   ("quadrants_", "quadrants.csv"), ("bivariee_", "contexte_dep.csv"), ("gwr_", "gwr_coefficients.csv"),
                   ("carte_dep_", "effectifs_dep_all.csv"), ("tuiles_dep_", "effectifs_dep_all.csv"),
                   ("multiples_", "effectifs_dep_all.csv"), ("unites_", "temps_acces.csv"),
                   ("_position", "effectifs_dep_all.csv"), ("_carte", "effectifs_epci_all.csv"),
                   ("_trajet", "temps_acces_communes.csv"), ("_unites", "temps_acces.csv"),
                   ("eloignement_", "escalier_distance_lieux.csv"), ("voiture_", "menages_sans_voiture_temps_route.csv"), ("_distlieux", "distances_lieux_communes.csv"),
                   ("_sm_secteurs", "secteurs_psychiatrie.csv")]
# figures où l'on zoome et où l'on clique sur un point ou une zone pour lire son nom
ZOOMABLES = ("entonnoir_", "quadrants_", "carte_dep_", "multiples_", "bivariee_", "gwr_", "_carte", "_trajet",
             "_position", "tuiles_dep_", "_distlieux", "_secteurs")


def md_html(texte: str, graphiques: Path | None, imprimer=False, donnees: dict | None = None):
    """Convertit un rapport Markdown en HTML. Les volets « Pour aller plus loin » restent repliés à
    l'écran et sont ouverts à l'impression. Les marqueurs de graphiques sont remplacés par les figures.
    Renvoie (titre, corps, sommaire)."""
    lignes = texte.split("\n")
    titre = lignes[0].lstrip("# ").strip() if lignes and lignes[0].startswith("# ") else ""
    corps_md = "\n".join(lignes[1:] if titre else lignes)
    corps_md = corps_md.replace("<details>", '<details markdown="1" open>' if imprimer else '<details markdown="1">')
    md = markdown.Markdown(extensions=["tables", "md_in_html", "sane_lists", "toc"],
                           extension_configs={"toc": {"toc_depth": "2-4", "slugify": _ancre}})
    corps = md.convert(corps_md)
    if imprimer:
        corps = _parties_imprimees(corps)
        # un tableau de plus de 15 lignes peut se couper entre deux lignes, son en-tête est répété (style.css)
        corps = re.sub(r"<table>(.*?)</table>", lambda m: ('<table class="longue">' if m.group(1).count("<tr") > 16
                                                            else "<table>") + m.group(1) + "</table>", corps, flags=re.S)
        # un petit titre suivi d'un tableau court forme un bloc insécable, sinon le titre peut rester seul en bas de
        # page (rapport santé du 13 octobre 2026, « Handicap, adultes »). Court veut dire dix lignes au plus : un tableau
        # plus long partait entier à la page suivante en laissant une demi-page vide (relecture des PDF du 9 décembre
        # 2026, « Spécialités chirurgicales ») ; son titre reste alors avec ses premières lignes (style.css, h4+*)
        corps = re.sub(r"(<h([4-6])[^>]*>(?:(?!</h\2>).)*</h\2>\s*)(<table>(?:(?!</table>).)*</table>)",
                       lambda m: (f'<div class="ensemble">{m.group(1)}{m.group(3)}</div>' if m.group(3).count("<tr") <= 11
                                  else m.group(0)), corps, flags=re.S)

    def figure(m):
        nom = m.group(1)
        f = graphiques / f"{nom}.svg" if graphiques else None
        # un tableau posé comme une figure (graphiques.tableau_formes, 12 décembre 2026) : fichier HTML, titre dans
        # data-titre, même cadre, même titre et même « Citer et exporter » que les figures
        if f is not None and not f.exists() and (graphiques / f"{nom}.html").exists():
            f = graphiques / f"{nom}.html"
        if not f or not f.exists():
            return ""
        svg = f.read_text(encoding="utf-8")
        legende = (re.search(r'data-titre="(.*?)"', svg) if f.suffix == ".html" else
                   re.search(r"<title>(.*?)</title>", svg))
        # autres professions de la même figure, proposées par des boutons (pas à l'impression)
        from .graphiques import VARIANTES
        from .menages_voiture import TYPES as TYPES_VOITURE
        # professions, puis structures dans l'ordre des boutons validé (ménages sans voiture, 12 décembre 2026)
        ordre = [q for l in VARIANTES.values() for q in l] + ["q_psychiatrie_enfant"] + [t[0] for t in TYPES_VOITURE]
        variantes = [] if imprimer else sorted(
            graphiques.glob(f"{nom}__*.svg"),
            key=lambda v: ordre.index(v.stem.split("__", 1)[1]) if v.stem.split("__", 1)[1] in ordre else 99)
        choix, contenu = "", svg
        if variantes:
            svgs = [svg] + [v.read_text(encoding="utf-8") for v in variantes]
            noms = [(re.search(r'data-variante="([^"]*)"', x) or [None, f"Choix {i + 1}"])[1] for i, x in enumerate(svgs)]
            quoi = "Structure affichée" if variantes[0].stem.split("__", 1)[1].startswith("lieu_") else "Profession affichée"
            choix = (f'<div class="choix-variante" role="group" aria-label="{quoi}">'
                     + "".join(f'<button type="button" aria-pressed="{"true" if i == 0 else "false"}">{n}</button>'
                               for i, n in enumerate(noms)) + "</div>")
            contenu = "".join(f'<div class="variante"{"" if i == 0 else " hidden"}>{x}</div>' for i, x in enumerate(svgs))
        zoom = any(z in nom for z in ZOOMABLES) and not imprimer
        # à l'impression, une figure en hauteur (cartes nationales) prend la largeur de la colonne au lieu d'être bridée à
        # 115 mm de haut, où ses légendes tombaient à 3 ou 4 points (relecture des PDF du 9 décembre 2026, style.css)
        vb = re.search(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"', svg)
        portrait = imprimer and vb is not None and float(vb.group(2)) >= float(vb.group(1))
        # données de la figure, proposées par « Citer et exporter » (gabarits/figures.js)
        attr = ""
        if donnees:
            csv = next((c for k, c in DONNEES_FIGURES if (nom.startswith(k) if k.endswith("_") else k in nom)), None)
            src = donnees["dossier"] / csv if csv else None
            if src is not None and src.exists():
                fichier = csv + (".zip" if src.stat().st_size > 2_000_000 else "")
                attr = f' data-donnees="{donnees["prefixe"]}{fichier}" data-donnees-nom="{fichier}"'
        # clé en HTML après la figure, et figure entière (avec sa légende) pour « Citer et exporter » (gabarits/figures.js),
        # quand la figure est montrée sans sa légende (maquette de la SAE validée le 12 décembre 2026)
        cle, entiere = f.with_name(f"{nom}.cle.html"), f.parent / "export" / f"{nom}.svg"
        avec_cle = f.suffix == ".svg" and not variantes and cle.exists()
        if avec_cle:
            contenu = (f'<div class="fig-seule">{contenu}</div>{cle.read_text(encoding="utf-8")}'
                       + (f'<template class="export-figure">{entiere.read_text(encoding="utf-8")}</template>'
                          if entiere.exists() and not imprimer else ""))
        # titre au-dessus de la figure, comme dans l'atlas, puis la figure elle-même
        return (f'<figure class="graphique{" zoomable" if zoom else ""}{" portrait" if portrait else ""}'
                f'{" avec-cle" if avec_cle else ""}"{attr}>'
                # titre sans numéro, comme les tableaux (22 octobre et 1er novembre 2026)
                + (f'<figcaption class="small muted"><span class="leg">'
                   f'{legende.group(1)}</span>.</figcaption>' if legende else "")
                + f'<div class="fig-corps">{choix}{contenu}</div></figure>')
    corps = re.sub(r"<!--GRAPHIQUE (\S+)-->", figure, corps)
    # les paragraphes « Comment lire » en encadré, comme dans l'atlas
    # « Comment lire le tableau. », « … la carte. », « … les courbes. » aussi (lisibilité, point 3, 13 décembre 2026)
    corps = re.sub(r"<p>(?=<strong>Comment lire(?: (?:le|la|les) [^<.]{1,30})?\.</strong>)", '<p class="comment-lire">', corps)
    corps = corps.replace("<p><strong>À savoir.</strong>", '<p class="a-savoir"><strong>À savoir.</strong>')
    # paragraphes de références (« Sources, … », « Source, … ») : bibliographie, jamais justifiée, comme les citations
    # (règle 8, 7 novembre 2026)
    corps = re.sub(r"<p>(?=Sources?[ ,:]|Ce document contient des informations issues)", '<p class="references">', corps)
    # définitions des indicateurs de contexte (« Part des… (%). Définition. Source, … ») : un glossaire, donc une liste,
    # alignée à gauche comme toutes les listes (7 novembre 2026)
    corps = re.sub(r'(<h3 id="indicateurs-de-contexte">.*?</h3>)(.*?)(?=<h[1-6]|\Z)',
                   lambda m: m.group(1) + m.group(2).replace("<p><strong>", '<p class="glossaire"><strong>'), corps, flags=re.S)
    corps = colonnes_de_texte(tableaux_larges(corps))
    if imprimer:
        corps = tableaux_etroits(coupures_fichiers(annexe_technique(a_savoir_une_fois(corps))))
        # un encadré long peut se couper entre deux pages, sinon il part entier et laisse une demi-page vide (relecture
        # des PDF du 9 décembre 2026, style.css)
        corps = re.sub(r'<p class="(comment-lire|a-savoir)">(.*?)</p>', lambda m: (f'<p class="{m.group(1)} long">' if len(
            _sans_balises(m.group(2))) > 400 else m.group(0)[:m.group(0).index(">") + 1]) + m.group(2) + "</p>", corps, flags=re.S)
    return titre, corps, md.toc


# Colonnes de texte des tableaux des rapports (relecture des PDF du 9 décembre 2026) : la feuille de style aligne à droite
# toutes les colonnes sauf la première, pour les nombres ; une colonne de texte (« Indicateur », « Source ») y prenait un
# bord gauche en drapeau. Elle porte la classe « t », alignée à gauche. Une cellule qui commence par un nombre, un
# intervalle (« de 0,63 à 0,69 ») ou un mot de statut (« aucun », « non calculée ») compte comme un nombre.
# Mots de statut en minuscules seulement (« Non comptées parmi les CMP » est un texte) ; « moins de » et « plus de »
# suivis d'un pourcentage (« moins de 15 ans » est un texte). Relecture indépendante du 9 décembre 2026.
_STATUTS = re.compile(r"(?:aucune?|non|oui|sans objet|n\.d\.|non diffusée?|non calculée?|non recensée?)(?:\s|$)|[–—-]$|"
                      r"(?:moins|plus) de [−-]?\d+(?:[,.]\d+)?\s*%")
_NOMBRE = re.compile(r"[−+×≈~<>≤≥-]?\s*\d|de [−-]?\d")


def colonne_de_texte(cellules: list[str]) -> bool:
    """Vrai si au moins la moitié des cellules non vides d'une colonne sont du texte, ni nombre ni statut."""
    from html import unescape   # « &lt; 0,001 » est un nombre
    vues = [c for c in (unescape(_sans_balises(x)).replace(" ", " ").replace(" ", " ").strip()
                        for x in cellules) if c]
    if not vues:
        return False
    # un statut (« aucune », « non diffusé ») ne compte ni pour le texte ni pour les nombres : dix « aucune » et neuf
    # « exercice surtout salarié » font une colonne de texte (relecture indépendante du 9 décembre 2026)
    nombres = sum(1 for c in vues if _NOMBRE.match(c) and not _STATUTS.match(c))
    texte = sum(1 for c in vues if not (_NOMBRE.match(c) or _STATUTS.match(c)))
    return texte > 0 and texte >= nombres


def colonnes_de_texte(corps: str) -> str:
    """Pose la classe « t » sur les cellules des colonnes de texte de chaque tableau, première colonne exceptée."""
    from html import unescape

    def tableau(m):
        t = m.group(0)
        lignes = re.findall(r"<tr>(.*?)</tr>", t, flags=re.S)
        cols: dict = {}
        for l in lignes:
            if "<td" in l:
                for j, c in enumerate(re.findall(r"<td[^>]*>(.*?)</td>", l, flags=re.S)):
                    cols.setdefault(j, []).append(c)
        texte = {j for j, cs in cols.items() if j > 0 and colonne_de_texte(cs)}

        def ligne(ml):
            j = -1

            def cellule(mc):
                nonlocal j
                j += 1
                balise, attr, contenu = mc.group(1), mc.group(2) or "", mc.group(3)
                if "class=" in attr:
                    return mc.group(0)
                if j in texte:
                    classe = "t"
                # un nombre ou un intervalle court (« de 0,63 à 0,69 ») ne se coupe pas sur deux lignes
                elif j > 0 and balise == "td" and len(unescape(_sans_balises(contenu))) <= 18:
                    classe = "court"
                else:
                    return mc.group(0)
                # une cellule qui porte déjà des attributs (alignement d'un tableau Markdown) les garde, la classe s'ajoute
                return f'<{balise}{attr} class="{classe}">{contenu}</{balise}>'
            return "<tr>" + re.sub(r"<(t[hd])(\s[^>]*)?>(.*?)</\1>", cellule, ml.group(1), flags=re.S) + "</tr>"
        return re.sub(r"<tr>(.*?)</tr>", ligne, t, flags=re.S)
    return re.sub(r"<table[^>]*>.*?</table>", tableau, corps, flags=re.S)


# ---------------------------------------------------------------- PDF des rapports (harmonisation, lot 5, 22 octobre 2026)
# Décisions du 22 octobre 2026, les volets « Pour aller plus loin » réunis dans une annexe technique à la fin
# du PDF avec un renvoi à leur place, texte justifié sans trous, un même « À savoir » imprimé une seule fois.

def _sans_balises(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()


def annexe_technique(corps: str) -> str:
    """Volets « Pour aller plus loin » déplacés dans une annexe numérotée (A1, A2...), un renvoi à leur place, avec le
    titre de la section où ils se trouvaient."""
    entrees = []

    def deplace(m):
        avant = corps[:m.start()]
        titres = re.findall(r"<h[2-5][^>]*>(.*?)</h[2-5]>", avant, flags=re.S)
        section = _sans_balises(titres[-1]) if titres else ""
        contenu = re.sub(r"<summary>.*?</summary>", "", m.group(1), count=1, flags=re.S).strip()
        n = len(entrees) + 1
        entrees.append(f'<section class="annexe-entree"><h4 id="annexe-a{n}">A{n}. {section}</h4>{contenu}</section>')
        return f'<p class="renvoi-annexe">Pour aller plus loin, annexe technique A{n}.</p>'
    corps2 = re.sub(r"<details[^>]*>(.*?)</details>", deplace, corps, flags=re.S)
    if not entrees:
        return corps
    # le renvoi reste sur la page du paragraphe qui le précède : seul en haut d'une page, il la laissait presque vide
    # (rapport santé du 9 novembre 2026, page 46). Le paragraphe et le renvoi forment un bloc insécable.
    corps2 = re.sub(r'(<p(?: [^>]*)?>(?:(?!</?p[ >]).)*?</p>)\s*(<p class="renvoi-annexe">.*?</p>)',
                    r'<div class="garde-renvoi">\1\2</div>', corps2, flags=re.S)
    return (corps2 + '<h2 class="annexe" id="annexe-technique">Annexe technique</h2><p>Les détails de méthode, les '
            "contrôles de solidité et les listes complètes de chaque analyse, dans l'ordre du rapport. Chaque section y "
            "renvoie par son numéro.</p>" + "".join(entrees))


def a_savoir_une_fois(corps: str) -> str:
    """Les encadrés « À savoir » mettent bout à bout les limites de config.LIMITES. À l'impression, une limite déjà
    donnée plus haut est retirée et remplacée par un renvoi à la section de sa première mention, un encadré qui
    n'apporte plus rien de nouveau devient ce seul renvoi."""
    from html import escape as _esc
    textes = [l["texte"] for l in config.LIMITES.values() if isinstance(l, dict) and l.get("texte")]
    vus = {}

    def un(m):
        box = m.group(0)
        titres = re.findall(r"<h[2-5][^>]*>(.*?)</h[2-5]>", corps[:m.start()], flags=re.S)
        section = _sans_balises(titres[-1]) if titres else ""
        renvois = []
        for tx in textes:
            forme = next((f for f in (tx, _esc(tx, quote=False)) if f in box), None)
            if forme is None:
                continue
            if tx in vus:
                box = box.replace(forme + " ", "", 1) if forme + " " in box else box.replace(forme, "", 1)
                if vus[tx] not in renvois:
                    renvois.append(vus[tx])
            else:
                vus[tx] = section
        if not renvois:
            return box
        noms = [f"« {r} »" for r in renvois]
        ou = (f"dans la section {noms[0]}" if len(noms) == 1
              else f"dans les sections {', '.join(noms[:-1])} et {noms[-1]}")
        reste = re.sub(r"\s*Sources?, .*$", "", _sans_balises(box), flags=re.S).replace("À savoir.", "").strip()
        if not reste:
            return f'<p class="a-savoir renvoi"><strong>À savoir.</strong> Même précaution que {ou}.</p>'
        return box.replace("<strong>À savoir.</strong>", f"<strong>À savoir.</strong> Voir aussi la précaution donnée {ou}.", 1)
    return re.sub(r'<p class="a-savoir">.*?</p>', un, corps, flags=re.S)


def coupures_fichiers(corps: str) -> str:
    """Points de coupure après les tirets bas des noms de fichiers du texte (jamais dans les balises), pour qu'un nom
    long passe à la ligne au lieu de creuser des blancs dans une ligne justifiée."""
    morceaux = re.split(r"(<[^>]+>)", corps)
    for i in range(0, len(morceaux), 2):
        morceaux[i] = re.sub(r"\b[\w-]+(?:_[\w-]+)+(?:\.(?:csv|md|json|zip))?",
                             lambda m: m.group(0).replace("_", "_<wbr>"), morceaux[i])
    return "".join(morceaux)


def sans_coupure_fichiers(page: str) -> str:
    """Aucun point de coupure dans le tableau des fichiers à télécharger : Edge coupait les noms à leurs <wbr> malgré
    white-space: nowrap (audit du 13 novembre 2026, R3). Au téléphone, le tableau glisse plutôt que de couper un nom."""
    return re.sub(r'<table class="[^"]*\bfichiers\b[^"]*">.*?</table>', lambda m: m.group(0).replace("<wbr>", ""),
                  page, flags=re.S)


def tableaux_etroits(corps: str) -> str:
    """Tableau de trois colonnes ou moins, à sa largeur naturelle à l'impression au lieu d'être étiré."""
    def classe(m):
        entete = re.search(r"<tr>.*?</tr>", m.group(0), re.S)
        n = len(re.findall(r"<t[hd][ >]", entete.group(0))) if entete else 0
        return re.sub(r"<table( class=\"([^\"]*)\")?>", lambda t: f'<table class="{(t.group(2) or "") + " etroite"}">'.replace('" ', '"'),
                      m.group(0), count=1) if n and n <= 3 else m.group(0)
    return re.sub(r"<table[^>]*>.*?</table>", classe, corps, flags=re.S)


CESURES = re.compile(r"(Psycho|psycho|Pédo|pédo|Kinési|kinési|Ortho|ortho|Gynéco|gynéco|Ophtalmo)(?=\w)")


def _confirmation(dossier, lire, nb):
    """Niveaux de confirmation des structures, une colonne par type confronté aux listes indépendantes (page
    méthode). Les CMP pour adultes et pour enfants suivent leur CMP « tous publics », ils ne sont pas répétés."""
    f = dossier / "lieux_soins.csv"
    if not f.exists():
        return None
    import pandas as pd
    from . import config
    x = pd.read_csv(f, sep=";", dtype=str, usecols=lambda c: c in ("type", "confirmation"))
    if "confirmation" not in x:
        return None
    from .confirmation import NIVEAUX
    # le libellé court ne garde que ce qui précède la virgule : les types dont seul le public les distingue ont le leur
    # (deux colonnes « Hospitalisation complète en psychiatrie », relecture du 11 décembre 2026)
    court = {"lieu_hdj_psy_adultes": "Hôpitaux de jour, adultes", "lieu_hdj_psy_enfants": "Hôpitaux de jour, enfants",
             "lieu_hc_psy_adultes": "Hospitalisation complète en psychiatrie, adultes",
             "lieu_hc_psy_enfants": "Hospitalisation complète en psychiatrie, enfants"}
    lib = {t[0]: court.get(t[0], t[1].split(",")[0]) for t in config.LIEUX_TYPES}
    from .confirmation import TYPES_ETABLIS
    types = [t for t in TYPES_ETABLIS if x.loc[x["type"] == t, "confirmation"].notna().any()]
    if not types:
        return None
    # libellés datés des structures non confirmées (« … trouvée au 18 novembre 2026 ») réunis sous leur niveau
    for k in ("cherchee", "demande"):
        tete = NIVEAUX[k].split(",")[0] + ", " + NIVEAUX[k].split(", ")[1].split(" ")[0]
        x.loc[x["confirmation"].fillna("").str.startswith(tete), "confirmation"] = NIVEAUX[k]
    n = {t: x.loc[x["type"] == t, "confirmation"].value_counts() for t in types}
    rows = [{"niveau": niv[0].upper() + niv[1:], "n": [nb(int(n[t].get(niv, 0))) for t in types]}
            for niv in NIVEAUX.values() if any(n[t].get(niv, 0) for t in types)]
    rows.append({"niveau": "Total", "n": [nb(int(n[t].sum())) for t in types]})
    fs = dossier / "sirene_sans_correspondant.csv"
    ns = nc = 0
    for r in (lire(fs) if fs.exists() else []):
        ns += 1
        nc += r.get("type") == "lieu_cmp"
    resume = (f"Sirene compte en outre {nb(ns)} établissements actifs sous une enseigne de l'un de ces types sans "
              f"structure correspondante, dont {nb(nc)} sous une enseigne de CMP, vérifiés établissement par "
              f"établissement. Les autres restent à vérifier. Tous sont listés dans sirene_sans_correspondant.csv.")
    return {"types": [lib.get(t, t) for t in types], "niveaux": rows, "resume": resume}


def _liste_verifiee(dossier, lire, nb):
    """Établissements dont la liste des structures a été vérifiée sur leurs propres sources (page méthode)."""
    fe, fn = dossier / "etablissements_verifies.csv", dossier / "structures_non_retenues.csv"
    if not fe.exists():
        return None
    from . import config
    court = {t[0]: t[1].split(",")[0] for t in config.LIEUX_TYPES}
    # libellé court, sauf quand deux types le partagent (hôpitaux de jour pour adultes et pour enfants, audit du
    # 22 novembre 2026, « Hôpitaux de jour en psychiatrie, Hôpitaux de jour en psychiatrie »)
    lib = {t[0]: (t[1] if list(court.values()).count(court[t[0]]) > 1 else court[t[0]]) for t in config.LIEUX_TYPES}
    # département d'un établissement vérifié pour toute la France : ceux de ses structures vérifiées
    deps = {}
    fl = dossier / "lieux_soins.csv"
    if fl.exists():
        import pandas as pd
        ls = pd.read_csv(fl, sep=";", dtype=str, usecols=lambda c: c in ("entite_juridique", "dep", "verification"))
        ls = ls[ls["verification"].fillna("").str.startswith("confirmée")].dropna(subset=["entite_juridique", "dep"])
        deps = ls.groupby("entite_juridique")["dep"].agg(lambda s: sorted(set(s))).to_dict()

    def _dep(r):
        if r["departement"]:
            return r["departement"]
        d = deps.get(r["ej"], [])
        return ", ".join(d) if len(d) <= 4 else f"{nb(len(d))} départements"
    non = {}
    for r in (lire(fn) if fn.exists() else []):
        non[(r["ej"], r["etablissement"])] = non.get((r["ej"], r["etablissement"]), 0) + 1
    rows = []
    for r in lire(fe):
        rows.append({"etablissement": r["etablissement"], "departement": _dep(r),
                     "types": ", ".join(lib.get(t.strip(), t) for t in r["types"].split(",")),
                     "etab": nb(r.get("structures_etablissement", 0)), "publique": nb(r.get("structures_source_publique", 0)),
                     "bases": nb(r.get("structures_bases", 0)),
                     "non_retenues": nb(non.get((r["ej"], r["etablissement"]), 0)), "sources": r["sources"],
                     "date": r["date"], "a_reverifier": r.get("a_reverifier") in ("True", "true", "1")})
    if not rows:
        return None
    n = len(rows)
    ng = len({r["ej"] for r in lire(fe)})
    resume = (f"{nb(n)} établissement{'s' if n > 1 else ''} vérifié{'s' if n > 1 else ''} à ce jour, sous "
              f"{nb(ng)} gestionnaire{'s' if ng > 1 else ''} (un gestionnaire peut compter un établissement par "
              f"département). La vérification de tous les établissements qui gèrent des CMP est en cours.")
    return {"etablissements": rows, "resume": resume, "nb": nb(n)}


def _parties_imprimees(corps: str) -> str:
    """À l'impression, chaque grande partie d'un rapport national (titre de niveau 3 sous « Santé mentale » ou « Santé »,
    hors « En bref ») commence une nouvelle page, pour qu'aucun titre de partie ne reste en bas de page avec son
    introduction (demande du 10 octobre 2026)."""
    famille = [False]

    def marque(m):
        balise, attrs = m.group(1), m.group(2) or ""
        if balise == "h2":
            famille[0] = bool(re.search(r'id="sante(-mentale)?"', attrs))
            return m.group(0)
        if famille[0] and 'id="en-bref' not in attrs:
            return f'<h3 class="partie"{attrs}>'
        return m.group(0)
    return re.sub(r"<(h2|h3)(\s[^>]*)?>", marque, corps)


def tableaux_larges(corps: str) -> str:
    """Césures possibles dans les en-têtes (noms de professions longs) et classe « large » pour les tableaux
    de dix colonnes ou plus, imprimés en plus petit pour tenir dans la largeur de la page."""
    corps = re.sub(r"<th([^>]*)>(.*?)</th>", lambda m: f"<th{m.group(1)}>{CESURES.sub(lambda c: c.group(1) + "&shy;", m.group(2))}</th>",
                   corps, flags=re.S)

    def classe(m):
        entete = re.search(r"<thead>.*?</thead>", m.group(0), re.S)
        n = len(re.findall(r"<th[ >]", entete.group(0))) if entete else 0
        # sept colonnes ou plus : petite taille de l'échelle à l'écran, pour tenir dans la colonne sans défiler
        # (contrôle de mise en page du 7 novembre 2026) ; dix ou plus : imprimé en plus petit, et à l'écran il défile
        # dans son cadre, aucun mot ne se coupant dans un tableau (règle 8)
        if n >= 10:
            return m.group(0).replace("<table>", '<table class="large">', 1)
        return m.group(0).replace("<table>", '<table class="serre">', 1) if n >= 7 else m.group(0)
    return re.sub(r"<table>.*?</table>", classe, corps, flags=re.S)


def _ancre(texte, sep):
    # le texte d'un intertitre arrive échappé : « d&#39;Azur » donnait l'ancre « cote-d-39-azur » (audit d'un regard neuf
    # du 1er décembre 2026)
    import html as _html
    from .util import norm
    return norm(_html.unescape(texte)).replace(" ", sep)[:60]


# Une seule mise en page pour les pages de texte (harmonisation, 22 octobre 2026). Le titre et le chapeau prennent la
# largeur du cadre, puis viennent le sommaire à gauche, tiré des intertitres, et la colonne de texte, au même endroit que
# dans les rapports et la page méthode. Une page sans au moins deux intertitres n'a ni sommaire ni marge vide, son
# contenu s'aligne sur le titre. Mise en page choisie page par page (demande du 22 octobre 2026), la page des
# rapports nationaux, faite de cartes, et la page des publications, courte, gardent la leur.
EN_COLONNE = {"page.html", "donnees_sources.html", "journal.html", "territoires.html"}


def en_colonne(page: str) -> str:
    m = re.search(r'<div class="(?:corps )?etroit">', page)
    if not m:
        return page
    prof, fin = 1, None
    for t in re.finditer(r"<div\b|</div>", page[m.end():]):
        prof += 1 if t.group() == "<div" else -1
        if prof == 0:
            fin = m.end() + t.start()
            break
    if fin is None:
        return page
    dedans = page[m.end():fin]
    # le paragraphe « Suivre » du Journal reste sous le chapeau, sur toute la largeur (proposition E, 11 décembre 2026)
    h = re.match(r'\s*(<h1\b.*?</h1>)\s*(<p class="chapeau[^"]*">.*?</p>)?(\s*<div class="suivre-journal"[^>]*>.*?</div>)?',
                 dedans, re.S)
    tete = (h.group(1) + "\n" + (h.group(2) or "") + (h.group(3) or "")) if h else ""
    reste = dedans[h.end():] if h else dedans
    lignes = []

    def ancre(mm):
        attrs, texte = mm.group(1), mm.group(2)
        brut = re.sub(r"<[^>]+>", "", texte).strip()
        idm = re.search(r'id="([^"]+)"', attrs)
        ident = idm.group(1) if idm else _ancre(brut, "-")
        lignes.append((ident, brut))
        return f'<h2{attrs}>{texte}</h2>' if idm else f'<h2{attrs} id="{ident}">{texte}</h2>'
    reste = re.sub(r"<h2([^>]*)>(.*?)</h2>", ancre, reste, flags=re.S)
    # un tableau trop large pour un téléphone défile dans son cadre au lieu d'élargir la page
    reste = re.sub(r'(?<!<div class="defile">)(<table\b.*?</table>)', r'<div class="defile">\1</div>', reste, flags=re.S)
    if len(lignes) < 2:
        # sans sommaire, pas de colonne vide à gauche, le contenu s'aligne sur le titre (remarque du 22 octobre)
        return page[:m.start()] + tete + f'\n<div class="corps etroit">{reste}</div>' + page[fin + len("</div>"):]
    aside = ('<aside class="sommaire" aria-label="Sommaire de la page"><ul>'
             + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in lignes) + "</ul></aside>")
    return (page[:m.start()] + tete + f'\n<div class="rapport colonne">{aside}<div class="corps">{reste}</div></div>'
            + page[fin + len("</div>"):])


def rendre(env, nom: str, *args, **kw) -> str:
    from .typographie import insecables
    # espaces insécables du français dans le texte lu (direction visuelle du 30 octobre 2026)
    html = insecables(env.get_template(nom).render(*args, **kw))
    return en_colonne(html) if nom in EN_COLONNE else html


def en_bref(texte: str) -> list[str]:
    """Phrases de la première liste « En bref » d'un rapport Markdown."""
    i = texte.find("### En bref")
    if i < 0:
        return []
    out = []
    for l in texte[i:].split("\n")[2:]:
        if l.startswith("- "):
            out.append(l[2:].strip())
        elif out:
            break
    return out


def _part_liberal_methode(site_data) -> dict | None:
    """Règle de la part de l'exercice libéral (indicateur calculé dans l'atlas), pour la page « Indicateurs »."""
    pl = (site_data.get("meta") or {}).get("part_liberal")
    if not pl:
        return None
    lab = {p["id"]: p["libelle"] for p in site_data.get("professions", [])}
    return {"minimum": pl["minimum"], "professions": [lab.get(p, p) for p in pl["professions"]]}


def _suivi_methode(jusqu_au: str | None = None) -> dict:
    """Photographies des comptes gardées, une par extraction du RPPS (pipeline/photographies.py), jusqu'à la version
    jusqu_au comprise, selon la date de l'extraction (« date_rpps ») : une photographie recalculée plus tard depuis
    l'archive (champ « execution » postérieur, 18 décembre 2026) reste celle d'une extraction antérieure à la version
    (relecture du 19 décembre 2026)."""
    f = config.RESULTATS / "historique" / "photographies" / "index.json"
    idx = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    idx = [i for i in idx if jusqu_au is None or str(i.get("date_rpps", "")) <= jusqu_au]
    from .lecture import date_longue
    # semaines sans photographie entre la première et la dernière, dites au lecteur (6 novembre 2026, semaine du
    # 19 octobre manquée, qui ne se rattrape pas : le répertoire ne publie que sa dernière extraction)
    import datetime as _dt
    dates = sorted(_dt.date.fromisoformat(i["date_rpps"]) for i in idx if i.get("date_rpps"))
    vues = {d.isocalendar()[:2] for d in dates}
    trous, d = [], (dates[0] - _dt.timedelta(days=dates[0].weekday())) if dates else None
    while d and d <= dates[-1]:
        if d.isocalendar()[:2] not in vues:
            trous.append(date_longue(d.isoformat()))
        d += _dt.timedelta(days=7)
    return {"n": len(idx), "premiere": date_longue(idx[0]["date_rpps"]) if idx else None,
            "derniere": date_longue(idx[-1]["date_rpps"]) if idx else None, "trous": trous}


# ---------------------------------------------------------------- PDF
def navigateur() -> str | None:
    for nom in ("msedge", "chromium", "chromium-browser", "google-chrome", "chrome"):
        p = shutil.which(nom)
        if p:
            return p
    for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"]:
        if Path(p).exists():
            return p
    # Depuis octobre 2026, Edge s'installe dans EdgeCore\<version>\msedge.exe
    for base in (r"C:\Program Files (x86)\Microsoft\EdgeCore", r"C:\Program Files\Microsoft\EdgeCore"):
        exes = sorted(Path(base).glob("*/msedge.exe"),
                      key=lambda x: [int(n) if n.isdigit() else 0 for n in x.parent.name.split(".")])
        if exes:
            return str(exes[-1])
    return None


def commande_navigateur(exe: str, *options: str) -> list[str]:
    """Commande du navigateur sans fenêtre. Depuis la version 159, Edge se relance par une couche de compatibilité et
    rend la main avant d'avoir écrit le PDF, la capture ou la page lue : aucun rapport ne s'imprimait plus et la page lue
    restait vide (16 décembre 2026). L'option qui empêche cette relance est ignorée par Chrome et Chromium."""
    return [exe, "--edge-skip-compat-layer-relaunch", "--headless=new", "--disable-gpu", *options]


def proteger_pdf(pdf: Path, titre: str, sujet: str, doi: str | None = None) -> None:
    """Métadonnées (titre, auteur, sujet, DOI) et verrouillage de la modification. L'impression et la copie de texte
    restent permises, pour citer et pour les lecteurs d'écran. Aucun mot de passe n'est demandé à l'ouverture. Ce
    verrou décourage la modification sans l'empêcher absolument, la version de référence reste celle déposée avec son
    DOI."""
    import secrets

    from pypdf import PdfReader, PdfWriter
    from pypdf.constants import UserAccessPermissions as P
    w = PdfWriter(clone_from=PdfReader(pdf))
    w.add_metadata({"/Title": titre, "/Author": config.AUTEUR, "/Subject": sujet, "/Creator": config.NOM_PROJET,
                    **({"/Keywords": f"doi:{doi}"} if doi else {})})
    w.encrypt(user_password="", owner_password=secrets.token_hex(16), algorithm="AES-256",
              permissions_flag=P.PRINT | P.PRINT_TO_REPRESENTATION | P.EXTRACT | P.EXTRACT_TEXT_AND_GRAPHICS)
    tmp = pdf.with_suffix(".tmp.pdf")
    with open(tmp, "wb") as f:
        w.write(f)
    tmp.replace(pdf)


def lisez_moi_donnees(dossier: Path, archivee: bool | None = None) -> str:
    """Notice de l'archive des données (dépôt Zenodo et page Données), sources, licences et citation. La licence ODbL
    demande que la notice accompagne les données qui en dérivent."""
    import json
    from .export import LICENCE_ODBL
    version = dossier.name
    sources, vus = [], set()
    jf = dossier / "journal.json"
    if jf.exists():
        for e in json.loads(jf.read_text(encoding="utf-8")).get("sources", []):
            if e.get("producteur") and e.get("statut") == "ok" and e["source"] not in vus:
                vus.add(e["source"])
                sources.append(f"- {e['source']}, {e['producteur']}, {e.get('licence', '')}"
                               + (f", données du {e['date_donnees']}" if e.get("date_donnees") else "")
                               + (f", {e['page']}" if e.get("page") else ""))
    lignes = [f"# {config.TITRES_DEPOTS['donnees']}", "",
              f"Version du {date_longue(version)}. Auteur, {config.AUTEUR} (ORCID {config.ORCID}). "
              f"Contact, {config.CONTACT}.", "",
              "Effectifs de professionnels de santé et indicateurs de contexte agrégés par territoire (France, régions, "
              "départements, intercommunalités, communes), avec les analyses publiées dans les rapports. Aucun nom ni "
              "identifiant de professionnel. Le fichier dictionnaire_des_colonnes.md décrit chaque fichier et chaque "
              "colonne. Les fichiers CSV sont séparés par des points-virgules, avec la virgule comme séparateur décimal.",
              "", "## Licences", "", LICENCE_ODBL, "",
              "Les fichiers dont le nom finit par _odbl contiennent des données de l'Assurance Maladie (Cnam, "
              "data.ameli.fr) et sont diffusés sous la licence Open Database License (ODbL) 1.0, "
              "https://opendatacommons.org/licenses/odbl/1-0/. Toute base qui en dérive doit être partagée sous la même "
              "licence. Les autres fichiers sont sous Licence Ouverte 2.0 (Etalab), "
              "https://www.etalab.gouv.fr/licence-ouverte-open-licence/.", "",
              "## Comment citer", "",
              citation_donnees(version, archivee), "",
              "## Sources", ""] + sources + [""]
    return "\n".join(lignes)


def doi_version(cle: str, version: str | None = None) -> str | None:
    """DOI propre à une version archivée sur Zenodo (« donnees », « sante-mentale », « sante »), relevé par
    outils/zenodo.py constater dans donnees/zenodo.json (audit externe du 30 octobre 2026, le DOI général renvoie
    toujours à la dernière version et ne fige pas les chiffres cités). None quand il n'est pas relevé."""
    try:
        e = json.loads((config.DONNEES / "zenodo.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    v = version or config.VERSION_ZENODO
    # version en préparation : DOI réservé de son brouillon (config.VERSION_RESERVEE), avant tout DOI relevé, qui serait
    # celui de la version qu'elle corrige le même jour (--correctif)
    if v == e.get("en_preparation"):
        reserve = ((e.get("brouillons") or {}).get(cle) or {}).get("doi")
        if reserve:
            return reserve
    return ((e.get("doi_versions") or {}).get(v) or {}).get(cle)


def rapports_archives() -> dict[str, dict[str, str]]:
    """{date de version: {dépôt: DOI}} des versions archivées sur Zenodo, d'après le relevé public gardé
    (donnees/zenodo_versions.json) ; pour deux versions du même jour, la plus récente (version corrigée). Vide sans
    relevé lisible, si bien que le site garde alors tous ses rapports."""
    from . import citer
    hist = citer.historique()
    if hist is None:
        return {}
    try:
        V = citer.versions(hist)
    except ValueError:
        return {}
    out = {}
    for v in V:
        out.setdefault(v["iso"], v["doi"])
    return out


def page_renvoi_rapport(iso: str, cle: str, doi: str) -> str:
    """Page laissée à l'adresse datée d'un rapport archivé sur Zenodo : elle renvoie vers le DOI de sa version, pour
    que les liens et les citations déjà diffusés restent bons (le site ne garde que les rapports de la version
    actuelle, décision du porteur du projet du 5 décembre 2026)."""
    import html as H
    titre = f"{RAPPORTS[cle][1]}, version du {date_longue(iso)}"
    cible = f"https://doi.org/{doi}"
    return ('<!doctype html>\n<html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{H.escape(titre)} · {config.NOM_PROJET}</title><meta name="robots" content="noindex">'
            f'<link rel="canonical" href="{cible}"><meta http-equiv="refresh" content="0; url={cible}"></head>'
            f'<body><p>{H.escape(titre)} : cette version est archivée sur Zenodo, '
            f'<a href="{cible}">{cible}</a>.</p></body></html>\n')


def page_version_retiree(env, commun, iso: str, cle: str) -> str:
    """Page laissée à l'adresse datée d'un rapport paru sur le site seul, sans archive sur Zenodo, et retiré du site
    (décision du porteur du projet du 5 décembre 2026, poids du site) : elle le dit et mène aux rapports actuels et à
    leurs versions archivées, pour qu'un lien déjà diffusé ne finisse pas sur une erreur. Rendue avec l'en-tête, le menu
    et le pied de page du site (6 décembre 2026)."""
    titre = f"{RAPPORTS[cle][1]}, version du {date_longue(iso)}"
    ctx = dict(commun, racine="../../", page="rapports", titre=titre, noindex=True,
               description="Cette version, parue sur le site sans archive sur Zenodo, n’est plus en ligne.",
               doi=config.DOI_RAPPORTS[cle])
    return rendre(env, "version_retiree.html", ctx)


def archive_zenodo(iso: str) -> tuple[Path, str] | None:
    """Archive de toutes les données d'une version, servie depuis Zenodo et non depuis le site quand la version y a
    son DOI (réservé ou publié) et que l'archive déposée est sur cette machine : 45 Mo de moins sur le site (plan du
    poids du site, 29 novembre 2026), même fichier que celui que cite le DOI. Adresse des fichiers de Zenodo vérifiée
    le 5 décembre 2026 (https://zenodo.org/records/24826841/files/donnees_2026-12-04.zip, envoyé en pièce jointe)."""
    doi = doi_version("donnees", iso)
    z = config.DONNEES / "zenodo" / iso / f"donnees_{iso}.zip"
    if not doi or not doi.startswith("10.5281/zenodo.") or not z.exists():
        return None
    return z, f"https://zenodo.org/records/{doi.rsplit('.', 1)[-1]}/files/{z.name}"


def lien_archive(iso: str) -> str:
    """Adresse de l'archive de toutes les données de la version, sur Zenodo ou sur le site."""
    az = archive_zenodo(iso)
    return az[1] if az else f"donnees/{iso}/donnees_{iso}.zip"


def doi_cite(cle: str, version: str | None = None) -> str | None:
    """DOI à citer, celui de la version quand il est relevé, sinon le DOI général du dépôt."""
    general = config.DOI_DONNEES if cle == "donnees" else config.DOI_RAPPORTS.get(cle)
    return doi_version(cle, version) or general


# dépôt public du code (branche main de UbiCura/ubicura, publié depuis le 22 octobre 2026)
DEPOT_CODE = "https://github.com/UbiCura/ubicura"


def sources_publiques(sources: list[dict]) -> list[dict]:
    """Sources montrées sur la page Méthode. Une source facultative non activée (« ignoré ») n'est pas une source du
    site et n'est pas listée ; une source absente ou en erreur est dite non disponible, sans le message du programme."""
    out = []
    for s in sources:
        if s.get("statut") == "ignoré":
            continue
        if s.get("statut") != "ok":
            s = dict(s, detail="Non disponible dans cette version.")
        out.append(s)
    return out


def taille_fichier(octets: int) -> str:
    """Taille lisible d'un fichier, en Ko sous un mégaoctet (« 0,0 Mo » relevé par l'audit externe du 30 octobre 2026),
    en Mo au-delà."""
    if octets < 1e6:
        return f"{max(1, round(octets / 1e3))} Ko"
    return f"{octets / 1e6:.1f} Mo".replace(".", ",")


_IDENTIQUES: dict[str, bool] = {}


def identique_archive(iso: str) -> bool:
    """Vrai quand les résultats de la version iso sont ceux déposés sur Zenodo. La version en ligne peut être refaite
    le jour même de l'archive (seconde mise en ligne du 30 octobre 2026 à 12 h 47, archive préparée à 11 h 43) : les CSV
    sont comparés à ceux de l'archive par leur empreinte CRC32, gardée dans le zip (0,3 seconde). Sans archive sur
    cette machine, la date seule fait foi."""
    if iso != config.VERSION_ZENODO:
        return False
    if iso not in _IDENTIQUES:
        import zipfile
        import zlib
        z, d = config.DONNEES / "zenodo" / iso / f"donnees_{iso}.zip", config.RESULTATS / iso
        if not z.exists() or not d.is_dir():
            _IDENTIQUES[iso] = True
        else:
            with zipfile.ZipFile(z) as zz:
                crc = {i.filename: i.CRC for i in zz.infolist() if i.filename.endswith(".csv")}
            _IDENTIQUES[iso] = ({f.name for f in d.glob("*.csv")} == set(crc)
                                and all(zlib.crc32((d / n).read_bytes()) == c for n, c in crc.items()))
    return _IDENTIQUES[iso]


def mention_version(iso: str, archivee: bool | None = None) -> dict:
    """État d'une version pour sa citation (rapport Zenodo du 30 octobre 2026, partie 3.1). archivee, la version est
    celle déposée sur Zenodo ; posterieure, version de travail refaite après la dernière archive, datée à la minute
    quand elle a le même jour que l'archive (heure de calcul des résultats) ; texte, « version du … » ou « version de
    travail du …, postérieure à la version archivée du … »."""
    if archivee is None:
        # une version plus ancienne que la dernière archive, archivée elle aussi sur Zenodo (son DOI est relevé), se cite
        # par son propre DOI, et non par celui de la version suivante (7 novembre 2026 : la version du 6 novembre,
        # gardée sur le site, aurait cité le DOI de celle du 7)
        archivee = identique_archive(iso) or (iso < config.VERSION_ZENODO and bool(doi_version("donnees", iso)))
    posterieure = not archivee and iso >= config.VERSION_ZENODO
    texte = f"version du {date_longue(iso)}"
    if posterieure:
        heure = ""
        sd = config.RESULTATS / iso / "site_data.json"
        if iso == config.VERSION_ZENODO and sd.exists():
            from datetime import datetime
            h = datetime.fromtimestamp(sd.stat().st_mtime)
            heure = f", {h.hour} h {h.minute:02d}"
        texte = (f"version de travail du {date_longue(iso)}{heure}, postérieure à la version archivée du "
                 f"{date_longue(config.VERSION_ZENODO)}")
    return {"archivee": archivee, "posterieure": posterieure, "texte": texte}


def citation_donnees(version: str, archivee: bool | None = None) -> str:
    """Citation des données d'une version. Archivée, par son DOI propre puis le DOI général (toutes les versions) ;
    sinon par l'adresse du site, avec le DOI de la dernière version archivée et le DOI général."""
    m = mention_version(version, archivee)
    doi = doi_cite("donnees", version if m["archivee"] else config.VERSION_ZENODO)
    tout = (f" Toutes les versions, https://doi.org/{config.DOI_DONNEES}."
            if config.DOI_DONNEES and doi and doi != config.DOI_DONNEES else "")
    debut = f"{config.CITATION_AUTEUR} ({version[:4]}). {config.TITRES_DEPOTS['donnees']}"
    if m["archivee"] or not config.ADRESSE_SITE:
        return f"{debut}. Version du {date_longue(version)}. Zenodo." + (f" https://doi.org/{doi}." if doi else "") + tout
    if m["posterieure"]:
        return (f"{debut}. {m['texte'][0].upper()}{m['texte'][1:]}" + (f" (https://doi.org/{doi})" if doi else "")
                + f", {config.ADRESSE_SITE}." + tout)
    return (f"{debut}. Version du {date_longue(version)}, {config.ADRESSE_SITE}."
            + (f" Dernière version archivée, Zenodo, https://doi.org/{doi}." if doi else "") + tout)


def a_propos_variables(version: str) -> dict:
    """Valeurs reprises dans contenus/a_propos.md (citations, DOI, contact), toutes tirées de config."""
    return {"version": date_longue(version), "annee": version[:4], "nom_projet": config.NOM_PROJET,
            "version_zenodo": date_longue(config.VERSION_ZENODO), "annee_zenodo": config.VERSION_ZENODO[:4],
            "sous_titre": config.SOUS_TITRE[0].lower() + config.SOUS_TITRE[1:], "orcid": config.ORCID,
            "contact": config.CONTACT, "doi_donnees": doi_cite("donnees") or "",
            "doi_sm": doi_cite("sante-mentale") or "", "doi_sante": doi_cite("sante") or "",
            "doi_general": config.DOI_DONNEES or "",
            "titre_donnees": config.TITRES_DEPOTS["donnees"], "titre_sm": config.TITRES_DEPOTS["sante-mentale"],
            "titre_sante": config.TITRES_DEPOTS["sante"]}


def citation_territoire(titre: str, date: str, page: str, iso: str | None = None) -> dict:
    """Citation d'un rapport par territoire. Ces rapports ne sont pas archivés sur Zenodo, la citation donne l'adresse
    datée de la page (territoires/AAAA-MM-JJ/, comme les rapports nationaux, audit externe du 30 octobre 2026) et le DOI
    des données."""
    chemin = f"territoires/{iso}/{page}" if iso else f"territoires/{page}"
    adresse = f"{config.ADRESSE_SITE.rstrip('/')}/{chemin}" if config.ADRESSE_SITE else chemin
    titre = re.sub(r",\s*\d{1,2}(er)?\s+\S+\s+\d{4}\s*$", "", titre)   # la date du titre est donnée par la version
    m = mention_version(iso) if iso else {"texte": f"version du {date}"}
    texte = f"{config.CITATION_AUTEUR} ({date[-4:]}). {titre}. {m['texte'][0].upper()}{m['texte'][1:]}. {config.NOM_PROJET}, {adresse}"
    return {"texte": texte, "doi_rapport": None, "doi_donnees": doi_cite("donnees")}


def citation(cle: str, titre: str, date: str, iso: str | None = None, archivee: bool | None = None) -> dict:
    """Citation d'un rapport, avec les DOI quand ils existent. Une version qui n'est pas archivée sur Zenodo est citée par
    son adresse sur le site, avec le DOI général de la dernière version archivée. archivee=True force la citation d'une
    version archivée, pour les fichiers déposés sur Zenodo (outils/zenodo.py)."""
    if iso:
        m = mention_version(iso, archivee)
    else:
        m = {"archivee": True if archivee is None else archivee, "posterieure": False, "texte": ""}
    archivee = m["archivee"]
    # DOI propre à la version citée quand elle est archivée, sinon à la dernière version archivée, puis le DOI général
    doi_r = doi_cite(cle, iso if archivee and iso else config.VERSION_ZENODO) if config.DOI_RAPPORTS.get(cle) else None
    doi_d = doi_cite("donnees", iso if archivee and iso else config.VERSION_ZENODO)
    general = config.DOI_RAPPORTS.get(cle)
    tout = f" Toutes les versions, https://doi.org/{general}." if general and doi_r and doi_r != general else ""
    if doi_r and not archivee and config.ADRESSE_SITE and m["posterieure"]:
        texte = (f"{config.CITATION_AUTEUR} ({date[-4:]}). {config.TITRES_DEPOTS.get(cle, titre)}. "
                 f"{m['texte'][0].upper()}{m['texte'][1:]} (https://doi.org/{doi_r}), "
                 f"{config.ADRESSE_SITE.rstrip('/')}/rapports/{iso}/{cle}.html.{tout}")
    elif doi_r and not archivee and config.ADRESSE_SITE:
        texte = (f"{config.CITATION_AUTEUR} ({date[-4:]}). {config.TITRES_DEPOTS.get(cle, titre)}. Version du {date}, "
                 f"{config.ADRESSE_SITE.rstrip('/')}/rapports/{iso}/{cle}.html. Dernière version archivée, Zenodo, "
                 f"https://doi.org/{doi_r}.{tout}")
    # citation formelle sur le titre du dépôt Zenodo, sans le nom du site
    elif doi_r:
        texte = (f"{config.CITATION_AUTEUR} ({date[-4:]}). {config.TITRES_DEPOTS.get(cle, titre)}. Version du {date}. "
                 f"Zenodo. https://doi.org/{doi_r}.{tout}")
    else:
        texte = (f"{config.CITATION_AUTEUR} ({date[-4:]}). {titre}, version du {date}. {config.NOM_PROJET}."
                 + (f" {config.ADRESSE_SITE}" if config.ADRESSE_SITE else ""))
    return {"texte": texte, "doi_rapport": doi_r, "doi_donnees": doi_d, "archivee": archivee}


def imprimer_pdf(html: Path, pdf: Path, exe: str) -> bool:
    """Impression sans fenêtre. Un profil temporaire est indispensable, sinon un navigateur déjà ouvert sur la session
    reçoit la commande et ne produit aucun fichier (constaté le 8 octobre 2026, aucun PDF depuis le 4 octobre)."""
    import tempfile
    profil = tempfile.mkdtemp(prefix="profil_pdf_")
    cmd = commande_navigateur(exe, f"--user-data-dir={profil}", "--no-first-run", "--no-pdf-header-footer",
                              "--print-to-pdf-no-header", "--virtual-time-budget=8000", f"--print-to-pdf={pdf}",
                              html.resolve().as_uri())
    try:
        subprocess.run(cmd, capture_output=True, timeout=180, check=False)
    except Exception as e:  # noqa: BLE001
        log.warning("impression PDF impossible (%s) : %s", html.name, e)
        return False
    finally:
        shutil.rmtree(profil, ignore_errors=True)
    return pdf.exists() and pdf.stat().st_size > 10_000


# ---------------------------------------------------------------- données sources
def donnees_sources(dernier: Path, site_data: dict) -> list[dict]:
    """Une fiche par jeu de données suivi, producteur, licence, page du jeu, fichiers lus avec leur adresse, version,
    versions constatées, usage et indicateurs qui en dérivent (demande du 5 octobre 2026)."""
    journal = json.loads((dernier / "journal.json").read_text(encoding="utf-8"))
    hist = mises_a_jour.lire(dernier.name)
    etat = hist[-1]["etat"] if hist else mises_a_jour.etat_sources()
    dl = lambda d: date_longue(d) if d else ""  # noqa: E731
    fiches = []
    for _motif, nom, producteur, motif_src, usage in config.SOURCES_SUIVIES:
        ent = [s for s in journal["sources"] if re.search(motif_src, s["source"])]
        e = etat.get(nom, {})
        fichiers = []
        for chemin in sorted(e.get("fichiers") or {}):
            meta = lire_meta(config.BRUT / chemin)
            url = str(meta.get("url") or "")
            fichiers.append({"nom": chemin.rsplit("/", 1)[-1], "url": url if url.startswith("http") else "",
                             "version": dl(date_version(meta)), "titre": meta.get("titre", "")})
        pages = list(dict.fromkeys(s["page"] for s in ent if s.get("page")))
        licences = list(dict.fromkeys(s["licence"] for s in ent if s.get("licence")))
        # un jeu lu sans ligne au journal des sources (données carroyées de l'INSEE) prend sa licence et sa page dans
        # config.SOURCES_INFO, au lieu de « non renseignée » (relecture du 13 novembre 2026)
        info = next((i for i in config.SOURCES_INFO if i[0] == motif_src), None)
        if info and not licences:
            licences = [info[2]]
        if info and not pages and str(info[3]).startswith("http"):
            pages = [info[3]]
        versions = [dl(x["date"]) for x in hist if any(s["jeu"] == nom and s["nature"] != "retiré" for s in x["sources"])]
        inds = [c for c in site_data.get("contexte", []) if mises_a_jour.jeu_de_source(c.get("source") or "") == nom]
        fiches.append({"ancre": mises_a_jour.ancre(nom), "nom": nom, "producteur": ent[0]["producteur"] if ent else producteur,
                       "licences": licences, "pages": pages,
                       "usage": usage, "version": dl(e.get("maj")), "recupere": dl(e.get("recupere")),
                       "suivi_depuis": dl(next((x["date"] for x in hist if nom in x["etat"]), "")),
                       "versions": versions, "fichiers": fichiers, "indicateurs": inds,
                       "lu": [{"source": s["source"], "detail": s.get("detail", ""), "statut": s["statut"]} for s in ent]})
    return fiches


# ---------------------------------------------------------------- journal des mises à jour
def journal_page(jusqu_au: str | None = None) -> dict:
    """Entrées du journal mises en forme pour la page, de la plus récente à la plus ancienne, jusqu'à la version
    jusqu_au comprise."""
    entrees = mises_a_jour.lire(jusqu_au)
    dl = lambda d: date_longue(d) if d else ""
    etat = []
    if entrees:
        for jeu, j in sorted(entrees[-1]["etat"].items()):
            # le changement est constaté à la récupération de la nouvelle version, pas au calcul qui la lit ensuite
            # (« dernier changement constaté » le 27 novembre pour une récupération du 26, audit du 30 novembre 2026, A11)
            vu = [min(e["date"], (e["etat"].get(jeu) or {}).get("recupere") or e["date"]) for e in entrees
                  if any(s["jeu"] == jeu and s["nature"] != "retiré" for s in e["sources"])]
            premiere = next((e["date"] for e in entrees if jeu in e["etat"]), "")
            etat.append({"jeu": jeu, "producteur": j["producteur"], "maj": dl(j["maj"]), "recupere": dl(j["recupere"]),
                         "change": dl(vu[-1]) if vu else f"aucun depuis le {dl(premiere)}"})
    # résumé de l'essentiel par jour (contenus/journal_resume.csv), à la place des lignes « Journal: » des commits,
    # trop détaillées pour le lecteur (point 11 de la version 2, demande du 11 octobre 2026). Le détail reste
    # dans l'historique du dépôt.
    resume = {}
    f_resume = config.RACINE / "contenus" / "journal_resume.csv"
    if f_resume.exists():
        with open(f_resume, encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter=";"):
                resume.setdefault(r["date"], []).append(r["texte"])
    sortie = []
    # un jour du résumé sans entrée de données (une correction du site seul, 14 novembre 2026) a aussi sa place, sans
    # quoi le lecteur ne voit pas la correction ; il prend l'état des sources de l'entrée précédente
    vus = {e["date"] for e in entrees}
    for jour in sorted(d for d in resume if d not in vus and entrees and d > entrees[0]["date"]):
        avant = [e for e in entrees if e["date"] < jour][-1]
        entrees.append({"date": jour, "sources": [], "variations": [], "etat": avant["etat"]})
    entrees.sort(key=lambda e: e["date"])
    for e in reversed(entrees):
        sources = [dict(s, maj=dl(s.get("maj")), maj_avant=dl(s.get("maj_avant"))) for s in e["sources"]]
        variations = [dict(v, avant_txt=nombre(v["avant"]), apres_txt=nombre(v["apres"]),
                           ecart_txt=("+" if v["apres"] > v["avant"] else "−") + nombre(abs(v["apres"] - v["avant"])))
                      for v in e.get("variations", [])]
        site_ = resume.get(e["date"], e.get("site") or [])
        # un jour sans changement de données, d'effectifs ni du site n'apparaît pas (sauf la première entrée)
        if not (e.get("premiere") or sources or variations or site_):
            continue
        sortie.append(dict(e, date_longue=dl(e["date"]), sources=sources, variations=variations, site=site_,
                           n_jeux=len(e["etat"]), ancre=suivre.ancre(e["date"]),
                           aide=suivre.sensible(" ".join(site_))))
    # regroupement par mois, le plus récent ouvert, les autres repliés
    from .lecture import MOIS
    mois = []
    for e in sortie:
        a, m = e["date"][:4], int(e["date"][5:7])
        lib = f"{MOIS[m - 1]} {a}"
        if not mois or mois[-1]["mois"] != lib:
            mois.append({"mois": lib, "entrees": []})
        mois[-1]["entrees"].append(e)
    return {"entrees": sortie, "mois": mois, "etat": etat}


# ---------------------------------------------------------------- briques partagées avec outils/zenodo.py
def liens(texte: str):
    """Texte échappé dont les adresses web (DOI, pages du site) deviennent des liens cliquables. Le point final d'une
    phrase n'entre pas dans le lien."""
    from markupsafe import Markup, escape
    t = re.sub(r"(https?://[^\s<]+?)(?=[.,;)]{0,2}(?:\s|$))", r'<a href="\1">\1</a>', str(escape(texte)))
    # un DOI écrit seul (« DOI 10.5281/zenodo.23812351 ») devient lui aussi un lien (règle 11, 6 novembre 2026)
    t = re.sub(r"(?<![/\w.])(10\.\d{4,9}/[\w.]*\d)", r'<a href="https://doi.org/\1">\1</a>', t)
    return Markup(t)


def _environnement() -> Environment:
    env = Environment(loader=FileSystemLoader(GABARITS), autoescape=select_autoescape(["html"]))
    env.globals.update(nom_projet=config.NOM_PROJET, sous_titre=config.SOUS_TITRE)
    # la ligne des numéros d'aide, lue par les scripts de chaque page dans window.UC_AIDE (2 décembre 2026, pipeline/aide.py)
    from . import aide
    env.globals["aide_js"] = aide.donnees_js()
    env.globals["aide_html"] = aide.html()
    # « Publications » au pied de page dès qu'une publication est recensée (2 décembre 2026)
    env.globals["publications"] = bool(config.PUBLICATIONS)
    # mention de l'IGN des temps de route avec le millésime du réseau (réponse de l'IGN du 2 décembre 2026)
    from . import trajets
    env.globals["mention_ign"] = trajets.mention_ign()
    env.filters["liens"] = liens
    # suivre les mises à jour, flux du journal et Bluesky, au pied de toutes les pages (proposition E, 11 décembre 2026)
    env.globals.update(suivre_pied=suivre.pied, suivre_decouverte=suivre.decouverte, suivre_journal=suivre.journal,
                       suivre_citer=suivre.citer)
    # un compte nul s'écrit en mots dans les tableaux (« aucune structure »), jamais « 0 » seul (règle des chiffres ;
    # contrôle étendu à toutes les pages le 13 novembre 2026)
    env.filters["aucun"] = lambda v, mot="aucune": mot if str(v).strip() == "0" else v
    # filtres des nombres (« nombre », « entier »), déclarés ici pour que chaque groupe de pages les trouve, même quand
    # les fiches ne sont pas refaites (pipeline.site --pages, 7 novembre 2026)
    from .fiche_territoire import filtres
    filtres(env)
    return env


def SCRIPTS_COMMUNS() -> str:
    """Scripts communs à toutes les pages (figures, épingle), servis depuis un seul fichier que le navigateur garde en
    cache au lieu d'être recopiés dans chaque page : 48 Ko de moins par page, environ 0,13 Go sur les fiches (plan du
    poids du site, 29 novembre 2026). Les rapports les gardent dans la page (base.html)."""
    return "\n".join((GABARITS / n).read_text(encoding="utf-8") for n in ("figures.js", "epingle.js"))


def SCRIPTS_COMMUNS_NOM() -> str:
    """Nom du fichier des scripts communs, avec l'empreinte de son contenu pour que les navigateurs prennent la
    nouvelle version après une mise à jour."""
    return f"communs.{hashlib.sha1(SCRIPTS_COMMUNS().encode('utf-8')).hexdigest()[:10]}.js"


def ecrire_scripts_communs() -> None:
    nom = SCRIPTS_COMMUNS_NOM()
    for vieux in SITE.glob("communs.*.js"):
        if vieux.name != nom:
            vieux.unlink()
    (SITE / nom).write_text(SCRIPTS_COMMUNS(), encoding="utf-8")


def _commun(dernier: Path, site_data: dict) -> dict:
    # une seule date d'extraction du répertoire, lue dans un seul fichier de la version (concordance_effectifs.csv,
    # colonne date_rpps, tirée du maj_source du fichier d'activité du RPPS), même formule sur toutes les pages
    from .fiche_territoire import _date_rpps
    rpps = _date_rpps(dernier)
    return {"date_longue": date_longue(dernier.name), "date_rpps": rpps,
            "date_calcul": f"Calculé le {date_longue(dernier.name)}" + (f", répertoire RPPS du {rpps}" if rpps else ""), "licences": site_data["meta"].get("licences", ""),
            "description": "Offre de soins et de santé mentale en France, par territoire, à partir des données publiques.",
            # citation de la page, reprise par « Citer et exporter » des tableaux et figures des pages sans citation propre
            "citation_auteur": config.CITATION_AUTEUR, "annee_version": dernier.name[:4],
            "adresse_site": config.ADRESSE_SITE.rstrip("/"),
            # empreinte de la feuille de style, pour que les navigateurs chargent la nouvelle version après une mise à jour
            "version_css": hashlib.sha1((GABARITS / "style.css").read_bytes()).hexdigest()[:10],
            "scripts_communs": SCRIPTS_COMMUNS_NOM(),
            "compteur": _compteur(), "presentation": PRESENTATION,
            # l'atlas a sa page quand le nouvel accueil occupe la première page (réglage PRESENTATION["accueil"])
            "page_atlas": "atlas.html" if PRESENTATION["accueil"] == "portail" else "index.html"}


def _compteur() -> str:
    """Script de mesure d'audience sans cookie (config.GOATCOUNTER), vide tant qu'aucun compte n'est indiqué. Le
    navigateur qui demande à ne pas être suivi n'est pas compté (option no_onload de GoatCounter)."""
    if not config.GOATCOUNTER:
        return ""
    # chargé seulement sur l'adresse publique du site (H6 de l'étape 4, 5 novembre 2026) : une page ouverte sur le PC,
    # en aperçu local ou par le contrôle de finition, ne demande plus rien au compteur
    hote = json.dumps(config.ADRESSE_SITE.split("//", 1)[-1].split("/")[0])
    return ('<script>(function(){var h=location.hostname,d=' + hote + ';if(h!==d&&h.slice(-d.length-1)!=="."+d)return;'
            'window.goatcounter={no_onload:navigator.doNotTrack==="1"||window.doNotTrack==="1"};'
            'var s=document.createElement("script");s.async=true;s.crossOrigin="anonymous";'
            f's.dataset.goatcounter="https://{config.GOATCOUNTER}.goatcounter.com/count";'
            f's.src="{config.GOATCOUNTER_SCRIPT}";s.integrity="{config.GOATCOUNTER_INTEGRITE}";'
            'document.head.appendChild(s)})()</script>')


def imprimer_rapport(env: Environment, ctx: dict, d: Path, cle: str, cible_pdf: Path, exe: str) -> bool:
    """Imprime le rapport national cle de la version d en PDF (volets ouverts), puis pose métadonnées et verrou. La page
    d'impression est écrite à côté des pages du site, pour que la feuille de style et les polices soient trouvées."""
    fichier, titre = RAPPORTS[cle]
    t, corps_imp, _ = md_html((d / fichier).read_text(encoding="utf-8"), d / "graphiques", imprimer=True)
    # la ligne des numéros d'aide près des chiffres du suicide (2 décembre 2026, pipeline/aide.py)
    from . import aide
    corps_imp = aide.poser_dans_rapport(corps_imp)
    dossier = SITE / "rapports" / d.name
    dossier.mkdir(parents=True, exist_ok=True)
    tmp = dossier / f"{cle}.{cible_pdf.stem}.impression.html"
    # espaces insécables du français, comme les autres pages (« 100 000 » jamais coupé en fin de ligne, audit du
    # 6 novembre 2026)
    from .typographie import insecables
    tmp.write_text(insecables(env.get_template("rapport.html").render(ctx, titre_rapport=t, corps=corps_imp, sommaire="",
                                                                      pdf=None, impression=True)), encoding="utf-8")
    ok = imprimer_pdf(tmp, cible_pdf, exe)
    tmp.unlink(missing_ok=True)
    if ok:
        proteger_pdf(cible_pdf, f"{titre}, {date_longue(d.name)}",
                     config.TITRES_DEPOTS.get(cle, f"{config.NOM_PROJET}, rapport national"), config.DOI_RAPPORTS.get(cle))
    return ok


def archive_donnees(dossier: Path, cible: Path, archivee: bool | None = None) -> Path:
    """Archive zip de tous les fichiers CSV d'une version, avec le dictionnaire des colonnes et la notice LISEZ-MOI.md."""
    import zipfile
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(dossier.glob("*.csv")):
            z.write(f, f.name)
        z.write(dossier / "dictionnaire_des_colonnes.md", "dictionnaire_des_colonnes.md")
        z.writestr("LISEZ-MOI.md", lisez_moi_donnees(dossier, archivee))
    return cible


def archive_figures_revue(dossier: Path, cible: Path) -> Path | None:
    """Archive des figures au format d'une revue (figures_revue/ de la version, pipeline/figures_professions.py), sans
    leurs variantes anonymes, gardées pour une soumission en double aveugle. None sans figure."""
    import zipfile
    fichiers = sorted(f for f in (dossier / "figures_revue").glob("*") if f.is_file() and "_anonyme" not in f.name)
    if not fichiers:
        return None
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in fichiers:
            z.write(f, f.name)
    return cible


def html_autonome(iso: str, cle: str, cible: Path, archivee: bool = True) -> Path:
    """Rapport national en un seul fichier HTML qui s'ouvre sans connexion, feuille de style, polices et figures
    intégrées, pour le dépôt sur Zenodo. Les liens de navigation renvoient vers le site. Les données des figures sont
    dans l'archive des données de la même version, citée en tête du rapport par son DOI."""
    import base64
    d = config.RESULTATS / iso
    fichier, titre = RAPPORTS[cle]
    env = _environnement()
    commun = _commun(d, json.loads((d / "site_data.json").read_text(encoding="utf-8")))
    racine = config.ADRESSE_SITE.rstrip("/") + "/" if config.ADRESSE_SITE else ""
    autre = "sante" if cle == "sante-mentale" else "sante-mentale"
    ctx = dict(commun, date_longue=date_longue(iso), racine=racine, page="rapports",
               citation=citation(cle, titre, date_longue(iso), iso, archivee=archivee),
               titre=f"{titre}, {date_longue(iso)}", autre_lien=f"{racine}rapports/{iso}/{autre}.html",
               autre_titre="Lire le rapport santé" if cle == "sante-mentale" else "Lire le rapport santé mentale")
    t, corps, sommaire = md_html((d / fichier).read_text(encoding="utf-8"), d / "graphiques")
    from . import aide
    corps = aide.poser_dans_rapport(corps)
    html = env.get_template("rapport.html").render(ctx, titre_rapport=t, corps=corps, sommaire=sommaire, pdf=None)
    polices = (GABARITS / "polices" / "polices.css").read_text(encoding="utf-8")
    polices = re.sub(r"url\(([\w.-]+\.woff2)\)", lambda m: "url(data:font/woff2;base64," + base64.b64encode(
        (GABARITS / "polices" / m.group(1)).read_bytes()).decode("ascii") + ")", polices)
    html = re.sub(r'<link rel="stylesheet" href="[^"]*polices/polices\.css">', lambda m: f"<style>{polices}</style>", html)
    html = re.sub(r'<link rel="stylesheet" href="[^"]*style\.css[^"]*">',
                  lambda m: "<style>" + (GABARITS / "style.css").read_text(encoding="utf-8") + "</style>", html)
    if "<link rel=\"stylesheet\"" in html:
        raise RuntimeError("feuille de style non intégrée dans le rapport HTML autonome")
    from .typographie import insecables
    cible.write_text(insecables(html), encoding="utf-8")
    return cible


def fichiers_zenodo(iso: str, cible: Path) -> dict[str, list[Path]]:
    """Les fichiers d'une version à déposer sur Zenodo, l'archive des données, et chaque rapport national en PDF et en
    HTML autonome. Ils portent la citation d'une version archivée (titre du dépôt, Zenodo, DOI général), puisqu'ils seront la
    version archivée. Ceux du site gardent la citation par l'adresse du site tant que Zenodo n'a pas publié la version."""
    d = config.RESULTATS / iso
    if not (d / "rapport_sante_mentale.md").exists():
        raise FileNotFoundError(f"aucun résultat complet pour la version {iso} dans {config.RESULTATS}")
    exe = navigateur()
    if not exe:
        raise RuntimeError("aucun navigateur Edge, Chrome ou Chromium trouvé pour imprimer les rapports en PDF")
    cible.mkdir(parents=True, exist_ok=True)
    env = _environnement()
    commun = _commun(d, json.loads((d / "site_data.json").read_text(encoding="utf-8")))
    from . import dictionnaire, etendue
    # la liste des indicateurs refaite depuis le catalogue publié : une version corrigée refait le dossier d'une version
    # déjà publiée, que la construction du site ne touche plus (version_figee), et l'archive garderait l'ancienne liste
    # (16 décembre 2026)
    cat = etendue.catalogue(SITE, json.loads((d / "site_data.json").read_text(encoding="utf-8")), d)
    if cat is None:
        raise RuntimeError("site non construit : la liste des indicateurs de l'archive ne peut pas être écrite")
    preparer_liste(d, cat)
    dictionnaire.completer(d)   # aucun fichier de l'archive sans sa description
    sortie = {"donnees": [archive_donnees(d, cible / f"donnees_{iso}.zip", archivee=True)]}
    # figures au format d'une revue, déposées avec les données (17 décembre 2026) : écrites ici si la version ne les a
    # pas encore (outils/figures_revue.py les écrit aussi à la demande)
    revue = None
    if config.PARTIE_PROFESSIONS:
        from . import figures_professions
        if not any((d / "figures_revue").glob("*.pdf")):
            figures_professions.ecrire_revue(d, exe=exe)
        revue = archive_figures_revue(d, cible / f"figures_revue_{iso}.zip")
    if revue:
        sortie["donnees"].append(revue)
    for cle, (_fichier, titre) in RAPPORTS.items():
        autre = "sante" if cle == "sante-mentale" else "sante-mentale"
        ctx = dict(commun, date_longue=date_longue(iso), racine="../../", page="rapports",
                   citation=citation(cle, titre, date_longue(iso), iso, archivee=True),
                   titre=f"{titre}, {date_longue(iso)}", autre_lien=f"{autre}.html",
                   autre_titre="Lire le rapport santé" if cle == "sante-mentale" else "Lire le rapport santé mentale")
        pdf = cible / f"{cle}.pdf"
        pdf.unlink(missing_ok=True)
        if not imprimer_rapport(env, ctx, d, cle, pdf, exe):
            raise RuntimeError(f"le rapport {cle} de la version {iso} n'a pas pu être imprimé en PDF")
        sortie[cle] = [pdf, html_autonome(iso, cle, cible / f"{cle}.html")]
    return sortie


# ---------------------------------------------------------------- construction
# groupes de pages que pipeline.site --pages peut refaire seuls (méthode de travail, 6 novembre 2026)
GROUPES = ("rapports", "territoires", "fiches", "methode", "explorer", "atlas", "portail")
# chronométrage de la construction (point 2, 6 décembre 2026) : un tour après chaque groupe de pages et chaque passe
CHRONO = None


def _tour(nom: str) -> None:
    if CHRONO is not None:
        CHRONO.tour(nom)


def reprendre_limites(site_data: dict) -> None:
    """Textes des limites relus dans le catalogue à chaque construction, pour qu'une limite corrigée paraisse sans refaire
    les calculs ; les territoires concernés, calculés à l'exécution, sont gardés (13 novembre 2026). Une limite dont le
    texte est écrit à l'exécution (limites.CALCULEES, écarts aux séries de la DREES) garde ce texte : le site refait
    seul le remplaçait par le repli de config, la version du 8 décembre 2026 en ligne le montrait."""
    from . import limites as _lim
    for k, L in config.LIMITES.items():
        e = site_data.setdefault("limites", {}).setdefault(k, {})
        e.update(risque=L["risque"], sources=L["sources"], nom=_lim.nom(k))
        if not (k in _lim.CALCULEES and e.get("texte")):
            e.update(texte=L["texte"], court=config.LIMITES_COURT.get(k, ""))
    # limites calculées à l'exécution (spécialités surtout salariées), reprises pour la page méthode
    _lim.completer(site_data.get("limites"))


def version_en_attente() -> str | None:
    """Version qui attend sa publication (donnees/version_en_attente.json, écrit par la préparation Zenodo, retiré
    par outils/publier.ps1 une fois le site en ligne), ou None."""
    f = config.VERSION_EN_ATTENTE
    try:
        return json.loads(f.read_text(encoding="utf-8-sig")).get("version") if f.exists() else None
    except (OSError, ValueError):
        return None


def versions_jusqu_a_l_attente(dates: list[Path], attente: str | None) -> list[Path]:
    """Les versions jusqu'à celle qui attend sa publication : un calcul plus récent (tâche planifiée du 18 décembre
    2026) ne prend pas sa place dans le site. Sans calcul de la version attendue, rien n'est retiré."""
    if not attente or not any(d.name == attente for d in dates):
        return dates
    return [d for d in dates if d.name <= attente]


def construire(pdf=True, groupes: set | None = None) -> Path:
    """Construit le site. groupes, les seuls groupes de pages à refaire (GROUPES), par le même chemin que la construction
    complète ; le référencement, la règle d'affichage et les contrôles de la construction sont toujours faits. None, tout."""
    fait = lambda g: groupes is None or g in groupes  # noqa: E731
    global CHRONO
    from .chrono import Chrono
    CHRONO = Chrono("site")
    dates = sorted(p for p in config.RESULTATS.glob("20*") if (p / "rapport_sante_mentale.md").exists())
    dates = versions_jusqu_a_l_attente(dates, version_en_attente())
    # seules les versions depuis la première mise en ligne sont publiées (donnees/publication.json, écrit par
    # outils/publier.ps1), les versions de travail antérieures restent sur le PC
    pub = config.RACINE / "donnees" / "publication.json"
    etat_pub = json.loads(pub.read_text(encoding="utf-8-sig")) if pub.exists() else {}
    premiere = etat_pub.get("premiere_version")
    # versions réellement mises en ligne (ajoutées par publier.ps1), plus la dernière, les versions de travail
    # intermédiaires ne partent pas
    vp = etat_pub.get("versions_publiees") or []
    publiees = {vp} if isinstance(vp, str) else set(vp)
    if premiere:
        dates = [d for d in dates if d.name >= premiere] or dates[-1:]
    if publiees and dates:
        dates = [d for d in dates if d.name in publiees or d == dates[-1]]
    # le site ne garde que les rapports de la version actuelle ; ceux d'une version archivée sur Zenodo laissent à leur
    # adresse datée une page qui renvoie vers son DOI, ceux d'une version parue sur le site seul, sans archive, une page
    # qui dit qu'elle n'est plus en ligne et mène aux rapports actuels (décisions du porteur du projet du 5 décembre
    # 2026, plan du poids du site)
    archives = rapports_archives()
    renvois = {d.name: archives[d.name] for d in dates[:-1] if d.name in archives}
    retirees = [d.name for d in dates[:-1] if d.name not in archives] if archives else []
    dates = [d for d in dates if d.name not in renvois and d.name not in retirees]
    if premiere or publiees:
        gardees = {d.name for d in dates}
        for vieux in (SITE / "rapports").glob("20*"):
            if vieux.name not in gardees:
                shutil.rmtree(vieux, ignore_errors=True)
    for iso, dois in renvois.items():
        (SITE / "rapports" / iso).mkdir(parents=True, exist_ok=True)
        for cle in RAPPORTS:
            if dois.get(cle):
                (SITE / "rapports" / iso / f"{cle}.html").write_text(page_renvoi_rapport(iso, cle, dois[cle]),
                                                                     encoding="utf-8")
    if not dates:
        raise FileNotFoundError("aucun résultat avec rapports séparés, lancez d'abord python run.py")
    dernier = dates[-1]
    SITE.mkdir(exist_ok=True)
    shutil.copy(GABARITS / "style.css", SITE / "style.css")
    ecrire_scripts_communs()
    # polices hébergées sur le site (licence OFL, texte joint), aucune requête vers un service tiers
    shutil.copytree(GABARITS / "polices", SITE / "polices", dirs_exist_ok=True)
    # césure française du texte justifié (module hyphen, licence ISC, texte joint), servie par le site lui-même
    shutil.copytree(GABARITS / "cesure", SITE / "cesure", dirs_exist_ok=True)
    env = _environnement()
    site_data = json.loads((dernier / "site_data.json").read_text(encoding="utf-8"))
    reprendre_limites(site_data)
    commun = _commun(dernier, site_data)
    for iso in retirees:
        (SITE / "rapports" / iso).mkdir(parents=True, exist_ok=True)
        for cle in RAPPORTS:
            (SITE / "rapports" / iso / f"{cle}.html").write_text(page_version_retiree(env, commun, iso, cle),
                                                                 encoding="utf-8")
    exe = navigateur() if pdf else None
    if pdf and not exe:
        JOURNAL.note("Site, PDF des rapports", "ignoré", "aucun navigateur Edge, Chrome ou Chromium trouvé")
    pages = []
    _tour("préparation")

    # rapports, une version par date
    versions = []
    rapports_cites = {}   # balises de citation de chaque version (pipeline/referencement.py)
    for d in reversed(dates):
        dossier = SITE / "rapports" / d.name
        dossier.mkdir(parents=True, exist_ok=True)
        v = {"iso": d.name, "date_longue": date_longue(d.name), "dossier": f"rapports/{d.name}"}
        for cle, (fichier, titre) in RAPPORTS.items():
            texte = (d / fichier).read_text(encoding="utf-8")
            autre = "sante" if cle == "sante-mentale" else "sante-mentale"
            ctx = dict(commun, date_longue=date_longue(d.name), racine="../../", page="rapports",
                       citation=citation(cle, titre, date_longue(d.name), d.name),
                       titre=f"{titre}, {date_longue(d.name)}", autre_lien=f"{autre}.html",
                       autre_titre="Lire le rapport santé" if cle == "sante-mentale" else "Lire le rapport santé mentale")
            cible_pdf = dossier / f"{cle}.pdf"
            if not fait("rapports"):    # rapports gardés tels quels, seule leur citation est relue pour le référencement
                v["pdf_sm" if cle == "sante-mentale" else "pdf_sante"] = cible_pdf.exists()
                rapports_cites[f"rapports/{d.name}/{cle}.html"] = {
                    "cle": cle, "iso": d.name, "titre": config.TITRES_DEPOTS.get(cle, titre), "pdf": cible_pdf.exists()}
                continue
            t, corps, sommaire = md_html(texte, d / "graphiques", donnees=(
                {"prefixe": f"../../donnees/{d.name}/", "dossier": d} if d == dernier else None))
            if d == dernier:    # la ligne des numéros d'aide (2 décembre 2026) ; les versions publiées restent telles quelles
                from . import aide
                corps = aide.poser_dans_rapport(corps)
            refaire = d == dernier or not cible_pdf.exists()
            # une version archivée sur Zenodo garde sur le site le PDF exact qui y est déposé (outils/zenodo.py)
            depose = config.DONNEES / "zenodo" / d.name / f"{cle}.pdf"
            if d.name == config.VERSION_ZENODO and depose.exists() and identique_archive(d.name):
                shutil.copy2(depose, cible_pdf)
                refaire = False
            html = env.get_template("rapport.html").render(ctx, titre_rapport=t, corps=corps, sommaire=sommaire,
                                                           pdf=f"{cle}.pdf" if (cible_pdf.exists() or (exe and refaire)) else None)
            if d == dernier:   # les versions déjà publiées restent telles quelles
                from .typographie import insecables
                html = insecables(html)
            (dossier / f"{cle}.html").write_text(html, encoding="utf-8")
            # le langage n'est contrôlé que sur la dernière version, les versions déjà publiées restent telles quelles
            # (archives citables, décision du 28 octobre 2026)
            if d == dernier:
                pages.append(dossier / f"{cle}.html")
            if exe and refaire:
                if not imprimer_rapport(env, ctx, d, cle, cible_pdf, exe):
                    log.warning("PDF non produit pour %s %s", d.name, cle)
            v["pdf_sm" if cle == "sante-mentale" else "pdf_sante"] = cible_pdf.exists()
            rapports_cites[f"rapports/{d.name}/{cle}.html"] = {
                "cle": cle, "iso": d.name, "titre": config.TITRES_DEPOTS.get(cle, titre), "pdf": cible_pdf.exists()}
        versions.append(v)
    if fait("rapports"):
        ctx = dict(commun, racine="", page="rapports", titre="Rapports nationaux")
        (SITE / "rapports.html").write_text(rendre(env, "rapports.html",
            ctx, versions=versions,
            # versions précédentes : celles restées sur le site, puis celles archivées sur Zenodo, par leur DOI
            precedentes=sorted(versions[1:] + [{"iso": i, "date_longue": date_longue(i), "doi": x}
                                               for i, x in renvois.items()], key=lambda v: v["iso"], reverse=True),
            citation_donnees=citation_donnees(dernier.name),
            citation_sm=citation("sante-mentale", "Rapport santé mentale", date_longue(dernier.name), dernier.name)["texte"],
            citation_sante=citation("sante", "Rapport santé", date_longue(dernier.name), dernier.name)["texte"]), encoding="utf-8")
        pages.append(SITE / "rapports.html")
    _tour("rapports")
    if fait("territoires"):
        pages += _territoires(env, commun, dernier)
    _tour("territoires")
    # fiche de chaque territoire en tableau de bord, à adresse propre (présentation du 30 octobre 2026)
    from . import fiche_territoire
    if fait("fiches"):
        pages += fiche_territoire.construire(env, commun, dernier, site_data, SITE, config.RACINE / "docs" / "veille" / "registre_bases.csv",
                                         config.ADRESSE_SITE, config.CITATION_AUTEUR)
        rediriger_fiches_disparues(dernier)
    _tour("fiches")

    # données à télécharger et dictionnaire des colonnes
    # seule la dernière version des données est publiée (les précédentes iront sur Zenodo). Les fichiers de plus
    # de 2 Mo sont compressés en zip, et une archive réunit tous les fichiers de la version.
    ddir = SITE / "donnees" / dernier.name
    tout = ddir / f"donnees_{dernier.name}.zip"
    fiches_sources = donnees_sources(dernier, site_data)
    _tour("sources des données")
    if fait("explorer"):
        construire_explorer(env, commun, dernier, site_data, pages)
    _tour("explorer")
    if fait("atlas"):
        construire_atlas_site(env, commun, dernier)
    _tour("atlas")
    if PRESENTATION["accueil"] == "portail":
        if fait("portail"):
            # nouvel accueil en première page, recherche, domaines et fiches (présentation du 30 octobre 2026)
            from . import portail
            pages += portail.construire(env, commun, dernier, site_data, SITE, GABARITS,
                                        config.RACINE / "docs" / "veille" / "registre_bases.csv")
            pages.append(construire_404(env, commun))
    else:
        (SITE / "atlas.html").write_text(ATLAS_REDIRECTION, encoding="utf-8")
    _tour("portail")
    # la méthode vient après le portail : la page « Étendue des données » et la liste des indicateurs (étape 6 des
    # portes d'entrée, 24 novembre 2026) lisent le catalogue que la page Indicateurs vient de publier
    if fait("methode"):
        construire_methode(env, commun, dernier, site_data, ddir, pages, fiches_sources)
    _tour("methode")
    finir(env, commun, dernier, site_data, pages, rapports_cites, tout, fiches_sources, exe, fait("rapports"),
          len(versions), rapide=groupes is not None)
    # les sept groupes demandés ensemble refont tout le site, comme une construction complète (27 novembre 2026)
    noter_citation(groupes is None or set(GROUPES) <= set(groupes))
    return SITE


def construire_404(env, commun) -> Path:
    """Page d'une adresse inconnue (audit du 25 novembre 2026 : GitHub Pages servait sa propre page d'erreur, en anglais).
    GitHub Pages sert 404.html à la place de n'importe quelle page, à n'importe quelle profondeur : tous ses liens
    partent de la racine du site (racine « / »)."""
    # le PDF d'un rapport archivé sur Zenodo, qui n'est plus sur le site, mène au DOI de sa version (5 décembre 2026)
    ctx = dict(commun, racine="/", page="erreur", titre="Page introuvable",
               description="Cette adresse ne mène à aucune page du site.",
               rapports_doi={i: {c: d for c, d in x.items() if c in RAPPORTS} for i, x in rapports_archives().items()},
               # le PDF d'une version parue sur le site seul et retirée mène à la page qui le dit, à son adresse datée
               rapports_retires=sorted(d.name for d in (SITE / "rapports").glob("20*")
                                       if (d / "sante.html").exists()
                                       and "n’est plus en ligne" in (d / "sante.html").read_text(encoding="utf-8")))
    (SITE / "404.html").write_text(rendre(env, "erreur_404.html", ctx), encoding="utf-8")
    return SITE / "404.html"


CITATION_SITE = config.DONNEES / "site_citation.json"


def noter_citation(complet: bool) -> None:
    """Version Zenodo et DOI que cite le site construit, relus par zenodo.py pret-site avant toute mise en ligne et par
    zenodo.py constater après la publication de Zenodo (un site construit avec les DOI réservés n'est pas à refaire).
    Une reconstruction partielle ne change que quelques pages : elle note seulement si les citations se mélangent."""
    if SITE != config.RACINE / "site":
        return                               # site d'essai ou de maquette, rien à noter
    dois = {c: doi_version(c, config.VERSION_ZENODO) for c in ("donnees", "sante-mentale", "sante")}
    try:
        avant = json.loads(CITATION_SITE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        avant = {}
    if complet:
        etat = {"version": config.VERSION_ZENODO, "dois": dois, "reservee": bool(config.VERSION_RESERVEE),
                "melange": False}
    else:
        etat = dict(avant, melange=bool(avant.get("melange")) or avant.get("dois") != dois)
    CITATION_SITE.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    if etat.get("melange"):
        log.warning("Le site cite deux versions de Zenodo (reconstruction partielle après un changement de version "
                    "archivée), une construction complète est nécessaire avant la mise en ligne")


def version_figee(iso: str) -> bool:
    """Vrai pour une version déjà mise en ligne (donnees/publication.json) ou archivée sur Zenodo : son dossier de
    résultats, et donc son archive des données, ne change plus."""
    pub = config.RACINE / "donnees" / "publication.json"
    etat = json.loads(pub.read_text(encoding="utf-8-sig")) if pub.exists() else {}
    vp = etat.get("versions_publiees") or []
    publiees = {vp} if isinstance(vp, str) else set(vp)
    return (iso in publiees or iso == config.VERSION_ZENODO
            or (config.DONNEES / "zenodo" / iso / f"donnees_{iso}.zip").exists())


def preparer_liste(dossier: Path, cat: list[dict]) -> Path:
    """La liste des indicateurs dans le dossier d'une version, et sa description au dictionnaire des colonnes, pour
    qu'elles partent dans l'archive des données (archive_donnees lit ce dossier)."""
    from . import dictionnaire, etendue
    liste = etendue.ecrire_liste(cat, dossier)
    md = dossier / "dictionnaire_des_colonnes.md"
    if md.exists():
        md.write_text(dictionnaire.ajouter_section(md.read_text(encoding="utf-8"), liste), encoding="utf-8")
    dictionnaire.completer(dossier)
    return liste


def fichiers_par_theme(fichiers: list[dict]) -> tuple[list[dict], list[dict]]:
    """Fichiers à télécharger rangés par thème, chacun avec son niveau, et les fichiers mis en avant en tête de page
    (structure du site validée le 26 novembre 2026, planche_7_telecharger). Thèmes et niveaux sont lus dans
    pipeline/dictionnaire.py, si bien qu'un fichier ajouté prend place de lui-même."""
    import unicodedata
    DI = dictionnaire
    groupes = {t: [] for t in DI.ORDRE_THEMES}
    for f in fichiers:
        brut = f["lien"].rsplit("/", 1)[-1].removesuffix(".zip")
        f = dict(f, niveau=DI.niveau_fichier(brut), brut=brut)
        groupes[DI.theme_fichier(brut)].append(f)
    themes = []
    for t in DI.ORDRE_THEMES:
        L = sorted(groupes[t], key=lambda f: (DI.ORDRE_NIVEAUX.index(f["niveau"]), f["brut"]))
        if L:
            themes.append({"titre": t, "description": DI.description_theme(t), "fichiers": L,
                           "ancre": "f-" + re.sub(r"[^a-z]+", "-", unicodedata.normalize("NFD", t.lower())
                                                  .encode("ascii", "ignore").decode()).strip("-")})
    par_nom = {f["lien"].rsplit("/", 1)[-1].removesuffix(".zip"): f for f in fichiers}
    principaux = [par_nom[n] for n in DI.FICHIERS_PRINCIPAUX if n in par_nom]
    return themes, principaux


def construire_methode(env, commun, dernier, site_data, ddir, pages, fiches_sources):
    """Données à télécharger, dictionnaire, pages de méthode, à propos, à venir, données sources, journal, publications."""
    if (SITE / "donnees").exists():
        shutil.rmtree(SITE / "donnees")
    ddir.mkdir(parents=True, exist_ok=True)
    import zipfile
    # liste des indicateurs, une ligne par indicateur du catalogue publié (page « Étendue des données »). Elle est écrite
    # dans le dossier de la version, avec sa description au dictionnaire des colonnes, avant l'archive, pour partir dans
    # l'archive des données et sur Zenodo ; une version déjà publiée ou archivée garde son archive telle quelle, la
    # liste n'est alors écrite que sur le site (relecture indépendante du 24 novembre 2026)
    from . import citer, dictionnaire, etendue
    cat_publie = etendue.catalogue(SITE, site_data, dernier)
    if cat_publie is not None and not version_figee(dernier.name):
        preparer_liste(dernier, cat_publie)
    az = archive_zenodo(dernier.name)
    tout = az[0] if az else archive_donnees(dernier, ddir / f"donnees_{dernier.name}.zip")
    fichiers = []
    for f in sorted(dernier.glob("*.csv")):
        cible = ddir / f.name
        if f.stat().st_size > 2_000_000:
            cible = ddir / (f.name + ".zip")
            with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                z.write(f, f.name)
        else:
            shutil.copy(f, cible)
        nom = re.sub(r"_odbl\.csv$", ".csv", f.name)
        desc = next((g(re.match(m, nom)) for m, g in dictionnaire.FICHIERS if re.match(m, nom)), "")
        if f.name == "libelles.csv":
            desc = "Table de correspondance entre libellés officiels et libellés affichés."
        if f.name.endswith("_odbl.csv"):
            desc += " Licence ODbL."
        fichiers.append({"nom": f.name + (" (archive zip)" if cible.suffix == ".zip" else ""),
                         "lien": f"donnees/{dernier.name}/{cible.name}", "description": desc,
                         "taille": taille_fichier(cible.stat().st_size)})
    # figures au format d'une revue (pipeline/figures_professions.py), sans leurs variantes anonymes, à côté des données
    revue = [f for f in sorted((dernier / "figures_revue").glob("*")) if f.is_file() and "_anonyme" not in f.name
             and config.PARTIE_PROFESSIONS]
    if revue:
        (ddir / "figures_revue").mkdir(exist_ok=True)
        for f in revue:
            shutil.copy(f, ddir / "figures_revue" / f.name)
    # version figée : la liste est écrite sur le site seulement
    if cat_publie is not None and not (ddir / etendue.LISTE).exists():
        liste = etendue.ecrire_liste(cat_publie, ddir)
        fichiers.append({"nom": liste.name, "lien": f"donnees/{dernier.name}/{liste.name}",
                         "description": "Liste des indicateurs du site, une ligne par indicateur : identifiant, nom, unité, "
                                        "domaine, thèmes, niveaux, années, source, licence, limite et adresse de sa page.",
                         "taille": taille_fichier(liste.stat().st_size)})
        fichiers.sort(key=lambda f: f["nom"])
    themes_fichiers, principaux = fichiers_par_theme(fichiers)
    md = (dernier / "dictionnaire_des_colonnes.md").read_text(encoding="utf-8")
    for nom in dictionnaire.SECTIONS_CORRIGEES:
        md = dictionnaire.remplacer_section(md, dernier / nom)
    if cat_publie is not None:
        md = dictionnaire.ajouter_section(md, ddir / etendue.LISTE)
    _, corps, _ = md_html(md, None)
    ctx = dict(commun, racine="../../", page="methode", titre="Dictionnaire des colonnes")
    (ddir / "dictionnaire.html").write_text(rendre(env, "page.html",
        ctx, corps="<h1>Dictionnaire des colonnes</h1>" + corps), encoding="utf-8")

    # méthode
    journal = json.loads((dernier / "journal.json").read_text(encoding="utf-8"))
    with open(dernier / "libelles.csv", encoding="utf-8") as fh:
        table_lib = list(csv.DictReader(fh, delimiter=";"))
    concordance = _concordance(dernier)
    inscrits = _inscrits(dernier)
    lieux_m = _lieux_methode(dernier)
    ctx = dict(commun, racine="", page="methode", titre="Méthode, données et limites", limites=limites.tableau(),
               logiciels=logiciels())
    # la méthode en cinq pages (audit du 22 octobre 2026, lot 3), une vue d'ensemble courte et une page par grand
    # ensemble de consultation, sommaire commun
    contenu = dict(sources=sources_publiques(journal["sources"]), controles=controles_publics(journal["controles"]),
                   indicateurs=site_data["contexte"], depot_code=DEPOT_CODE,
                   libelles=table_lib, fichiers=fichiers, themes_fichiers=themes_fichiers, principaux=principaux,
                   concordance=concordance, inscrits=inscrits, lieux=lieux_m,
                   archive={"lien": lien_archive(dernier.name), "taille": f"{tout.stat().st_size / 1e6:.0f} Mo"},
                   lien_dictionnaire=f"donnees/{dernier.name}/dictionnaire.html",
                   lien_libelles=f"donnees/{dernier.name}/libelles.csv",
                   part_liberal=_part_liberal_methode(site_data), suivi=_suivi_methode(dernier.name))
    lim, logi = ctx.get("limites"), ctx.get("logiciels")
    pages_methode = [
        ("entree", "methode.html", "Vue d'ensemble", [("methode", "Comment les chiffres sont établis")]
         + ([("limites", "Limites connues des données")] if lim else []) + [("sources", "Sources"),
            ("origine", "D'où vient chaque chiffre")] + ([("inscrits", "Inscrits sans activité déclarée")] if inscrits else [])
         + [("suivi", "Suivi dans le temps")]
         + ([("logiciels", "Logiciels et reproductibilité")] if logi else [])
         + [("libelles", "Noms des établissements"), ("licences", "Licences et conditions de réutilisation")]),
    ] + ([
        ("etendue", etendue.PAGE, "Étendue des données",
         [("en-bref", "En bref"), ("niveaux", "Par domaine et par niveau"), ("sources", "Les sources"),
          ("temps", "La profondeur dans le temps"), ("concordance", "Les contrôles de concordance"),
          ("a-venir", "Les données annoncées")]),
    ] if cat_publie is not None else []) + [
        ("structures", "methode-structures.html", "Structures de soins", [("lieux", "Structures de soins, FINESS et ROR réunis")]),
        ("indicateurs", "methode-indicateurs.html", "Indicateurs du profil des territoires",
         [("indicateurs", "Indicateurs du profil des territoires")]),
        ("controles", "methode-controles.html", "Contrôles et concordance",
         ([("concordance", "Concordance des effectifs avec les chiffres officiels")] if concordance else [])
         + [("controles", "Contrôles")]),
        ("fichiers", "methode-fichiers.html", "Fichiers à télécharger", [("telecharger", "Données à télécharger")]),
        # page « Citer et réutiliser » (maquette prototypes/citer/, validée le 24 novembre 2026), après les fichiers
        ("citer", citer.PAGE, "Citer et réutiliser",
         [("citer", "Citer"), ("identifiants", "Identifiants et adresses"), ("licences", "Licences"),
          ("editions", "Éditions et versions archivées"), ("reemployer", "Télécharger et réemployer")]),
    ]
    chapeaux = {"entree": "Comment les chiffres sont produits, d'où ils viennent, ce qu'ils ne disent pas, comment les "
                          "vérifier et les réutiliser. Les structures de soins, les indicateurs, les contrôles et les "
                          "fichiers ont chacun leur page.",
                "structures": "Comment les structures de soins de FINESS et du Répertoire opérationnel des ressources "
                              "sont réunies, relues, confirmées et confrontées à la statistique des hôpitaux.",
                "indicateurs": "Chaque indicateur du profil des territoires, son unité, ce qu'il mesure, les niveaux où il "
                               "est disponible et sa source.",
                "controles": "Les effectifs confrontés aux chiffres officiels de la DREES, et les contrôles de cohérence "
                             "de la version.",
                "fichiers": "Toutes les données de la version, en fichiers CSV, avec le dictionnaire des colonnes.",
                "citer": "Les données, les rapports et les figures de ce site se citent, se téléchargent et se "
                         "réemploient librement, en citant la source et la version. Cette page réunit les citations, les "
                         "identifiants permanents, la licence de chaque fichier et les versions archivées.",
                "etendue": "Ce que contient le site : les indicateurs par domaine et par niveau, les sources et leurs "
                           "versions, la profondeur dans le temps et les contrôles qui les rapprochent des chiffres officiels."}
    contenu["citer"] = citer.donnees(SITE, dernier, fichiers, contenu["archive"], tout, commun, site_data)
    if cat_publie is not None:
        contenu["etendue"] = etendue.donnees(cat_publie, dernier, fiches_sources, len(contenu["controles"]),
                                             f"donnees/{dernier.name}/{etendue.LISTE}")
    for cle, fichier, titre_v, _a in pages_methode:
        titre_page = "Méthode, données et limites" if cle == "entree" else titre_v
        (SITE / fichier).write_text(env.get_template("methode.html").render(
            dict(ctx, titre=titre_page), vue=cle, pages_methode=pages_methode, titre_page=titre_page,
            chapeau_page=chapeaux[cle], partie_professions=config.PARTIE_PROFESSIONS, **contenu), encoding="utf-8")
        pages.append(SITE / fichier)
        # espaces insécables du français, comme les autres pages (contre-relecture du 10 novembre 2026)
        from .typographie import insecables
        (SITE / fichier).write_text(sans_coupure_fichiers(insecables((SITE / fichier).read_text(encoding="utf-8"))),
                                    encoding="utf-8")

    # à propos, texte versionné dans contenus/a_propos.md
    src = config.RACINE / "contenus" / "a_propos.md"
    if src.exists():
        texte = src.read_text(encoding="utf-8")
        for cle, val in a_propos_variables(dernier.name).items():
            texte = texte.replace("{" + cle + "}", val)
        _t, corps, _s = md_html(texte, None)
        ctx = dict(commun, racine="", page="apropos", titre="À propos")
        (SITE / "a-propos.html").write_text(rendre(env, "page.html",
            ctx, corps="<h1>À propos</h1>" + corps), encoding="utf-8")
        pages.append(SITE / "a-propos.html")

    # ajouts prévus et propositions de bases (demande du 5 octobre 2026), textes dans contenus/
    for fichier, sortie, titre in (("a_venir.md", "a-venir.html", "À venir"),
                                   ("contribuer.md", "contribuer.html", "Contribuer")):
        src = config.RACINE / "contenus" / fichier
        if src.exists():
            texte = src.read_text(encoding="utf-8").replace("{contact}", config.CONTACT).replace("{depot_code}", DEPOT_CODE)
            _t, corps, _s = md_html(texte, None)
            ctx = dict(commun, racine="", page=sortie[:-5], titre=titre)
            (SITE / sortie).write_text(rendre(env, "page.html",
                ctx, corps=f"<h1>{titre}</h1>" + corps), encoding="utf-8")
            pages.append(SITE / sortie)

    # données sources, une fiche par jeu
    ctx = dict(commun, racine="", page="sources", titre="Sources des données")
    (SITE / "donnees-sources.html").write_text(rendre(env, "donnees_sources.html",
        ctx, fiches=fiches_sources), encoding="utf-8")
    pages.append(SITE / "donnees-sources.html")

    # journal des mises à jour (jeux de données modifiés, effectifs nationaux, nouveautés du site)
    ctx = dict(commun, racine="", page="journal", titre="Journal des mises à jour")
    (SITE / "journal.html").write_text(rendre(env, "journal.html", ctx, **journal_page(dernier.name)), encoding="utf-8")
    pages.append(SITE / "journal.html")
    # flux Atom du journal, fabriqué depuis le même résumé (proposition E, 11 décembre 2026)
    suivre.ecrire_flux(SITE)

    ctx = dict(commun, racine="", page="publications", titre="Publications", contact=config.CONTACT,
               noindex=not config.PUBLICATIONS)
    (SITE / "publications.html").write_text(rendre(env, "publications.html", ctx), encoding="utf-8")



def construire_explorer(env, commun, dernier, site_data, pages):
    """Page Explorer, ses données et ses outils."""
    # explorer les données (décision du 26 octobre 2026), analyses réglées par le lecteur
    from . import explorer
    if explorer.ecrire(dernier, SITE, site_data):
        ctx = dict(commun, racine="", page="explorer", titre="Explorer les données")
        cit = (f"{commun['citation_auteur']} ({commun['annee_version']}). Explorer les données. {config.NOM_PROJET}, "
               f"version du {commun['date_longue']}, {commun['adresse_site'].rstrip('/')}/explorer.html"
               + (f", doi:{doi_cite('donnees', dernier.name)}" if doi_cite("donnees", dernier.name) else ""))
        # empreinte du code et des données de la page, pour que les navigateurs prennent la nouvelle version
        # « Croiser deux indicateurs » compris (code du moteur et données), qui restait sinon en cache après une mise à jour
        fichiers = ("explorer.js", "donnees.js", "donnees_outils.js", "croisements.js", "donnees_croisements.js",
                    *explorer.FICHIERS_OUTILS)
        empreinte = hashlib.sha1(b"".join((SITE / "explorer" / f).read_bytes() for f in fichiers
                                          if (SITE / "explorer" / f).exists())).hexdigest()[:10]
        # titres des questions et renvois vers leur section publiée, lus dans la table unique (26 novembre 2026)
        from . import questions as QQ
        (SITE / "explorer.html").write_text(rendre(env, "explorer.html", ctx, citation=cit, version_explorer=empreinte,
                                                   qx=QQ.EXPLORER, renvois=QQ.renvois_explorer()), encoding="utf-8")
        pages.append(SITE / "explorer.html")


def construire_atlas_site(env, commun, dernier):
    """Atlas, sous l'en-tête commun, et contours des secteurs de psychiatrie."""
    # l'atlas est la première page du site (décisions du 28 octobre 2026, la page d'accueil précédente n'était
    # « pas très pro », puis une seule page plutôt qu'un accueil et un atlas presque identiques), sous un en-tête
    # purement typographique ; atlas.html renvoie vers index.html pour les liens déjà partagés, gabarits/accueil.html
    # n'est plus utilisé
    sys.path.insert(0, str(config.RACINE / "atlas"))
    import construire_atlas  # noqa: E402
    nav = ("<style>" + _css_nav() + "</style>"
           + env.get_template("nav.html").render(racine="", page="atlas", page_atlas=commun["page_atlas"]) + _compteur())
    entete = (f'<header class="bandeau-accueil">'
              f'<h1>L’offre de soins en France, territoire par territoire</h1>'
              f'<p class="lede">Où exercent les professionnels de santé et de santé mentale, et ce qui accompagne leur '
              f'présence dans le profil des habitants. Données publiques, chaque chiffre est sourcé et citable.</p>'
              f'<div class="portes"><a href="explorer.html">Explorer les données</a>'
              f'<a href="rapports/{dernier.name}/sante-mentale.html">Rapport santé mentale</a>'
              f'<a href="rapports/{dernier.name}/sante.html">Rapport santé</a>'
              f'<a href="territoires/index.html">Rapports par territoire</a>'
              f'<a href="methode.html">Méthode, données et limites</a>'
              f'<span class="version">Données du {commun["date_longue"]}, '
              f'<a href="https://doi.org/{doi_cite("donnees")}">doi:{doi_cite("donnees")}</a></span></div></header>')
    # données, fond de carte et bibliothèques dans des fichiers à part, chargés au même endroit (page de 15 Mo qu'un
    # réseau d'entreprise n'ouvrait pas, 29 octobre 2026), l'atlas autonome de Zenodo garde tout dans la page
    construire_atlas.construire(dernier / "site_data.json", SITE / commun["page_atlas"], nav,
                                accueil="" if PRESENTATION["accueil"] == "portail" else entete,
                                titre=(f"Atlas de l’offre de soins, territoire par territoire · {config.NOM_PROJET}"
                                       if PRESENTATION["accueil"] == "portail"
                                       else f"{config.NOM_PROJET}, l’offre de soins en France, territoire par territoire"),
                                externes=True)
    # contours des secteurs de psychiatrie, chargés par le plan de l'atlas à la demande (29 octobre 2026)
    if (dernier / "secteurs_psychiatrie.geojson").exists():
        shutil.copy(dernier / "secteurs_psychiatrie.geojson", SITE / "secteurs_psychiatrie.geojson")


# page qui renvoie l'ancienne adresse de l'atlas vers l'accueil, quand l'atlas est la première page
ATLAS_REDIRECTION = ('<!doctype html>' + chr(10) + '<html lang="fr"><head><meta charset="utf-8">'
                     '<meta name="viewport" content="width=device-width, initial-scale=1">'
                     f'<title>Atlas de l’offre de soins · {config.NOM_PROJET}</title>'
                     '<link rel="canonical" href="index.html"><meta http-equiv="refresh" content="0; url=index.html">'
                     '<script>location.replace("index.html" + location.search + location.hash)</script>'
                     '<style>body{font-family:system-ui,sans-serif;background:#FFFFFF;color:#0F1424;padding:40px}a{color:#3B32A8}</style>'
                     '</head><body><p>L’atlas de l’offre de soins est désormais la première page du site. '
                     '<a href="index.html">Ouvrir l’atlas</a>.</p></body></html>' + chr(10))


def successeurs_intercommunalites(dernier: Path, anciens: set[str]) -> dict[str, tuple[str, str, str]]:
    """Intercommunalité d'aujourd'hui de chaque ancienne intercommunalité (fusion ou partage du référentiel) :
    celle qui réunit le plus d'habitants de ses anciennes communes. Les communes de l'ancienne sont lues dans la
    version de résultats la plus récente qui la connaît (accessibilite_communes.csv), leur intercommunalité actuelle
    dans la dernière version. {ancien code: (nom ancien, code actuel, nom actuel)}."""
    import pandas as pd

    def communes(d: Path):
        f = d / "accessibilite_communes.csv"
        if not f.exists():
            return None
        t = pd.read_csv(f, sep=";", decimal=",", dtype={"code": str, "epci": str}, usecols=["code", "epci", "population"])
        return t.drop_duplicates("code")

    def noms(d: Path) -> dict:
        f = d / "distances_lieux_epci.csv"
        return dict(pd.read_csv(f, sep=";", dtype=str, usecols=["code", "nom"]).drop_duplicates("code").values) \
            if f.exists() else {}

    actuel = communes(dernier)
    if actuel is None or not anciens:
        return {}
    epci_de, noms_act = actuel.set_index("code")["epci"], noms(dernier)
    reste, out = set(anciens), {}
    for d in sorted((p for p in config.RESULTATS.glob("20*") if p.is_dir() and p.name < dernier.name), reverse=True):
        if not reste:
            break
        t = communes(d)
        if t is None:
            continue
        noms_d = noms(d)
        for code in sorted(reste & set(t["epci"].dropna())):
            c = t[t["epci"] == code].assign(nouveau=lambda x: x["code"].map(epci_de)).dropna(subset=["nouveau"])
            if c.empty:
                continue
            nv = c.groupby("nouveau")["population"].sum().idxmax()
            out[code] = (noms_d.get(code, ""), nv, noms_act.get(nv, ""))
            reste.discard(code)
    return out


def rediriger_fiches_disparues(dernier: Path) -> list[str]:
    """Fiche d'une intercommunalité qui n'existe plus (référentiel Etalab 6.1.0, 26 novembre 2026 : quatre
    intercommunalités fusionnées en deux) : sa fiche courte et son dossier complet renvoient vers ceux de
    l'intercommunalité qui réunit ses communes, pour que les liens déjà diffusés restent bons ; ses données, qui ne
    sont plus à jour, sont retirées. Renvoie la liste des anciens codes redirigés."""
    import html as H
    import pandas as pd
    rep, f = SITE / "territoire" / "epci", dernier / "accessibilite_communes.csv"
    if not (rep.is_dir() and f.exists()):
        return []
    actuels = set(pd.read_csv(f, sep=";", dtype=str, usecols=["epci"])["epci"].dropna())
    anciens = {p.stem.removesuffix("-complet") for p in rep.glob("*.html")} - actuels
    succ = successeurs_intercommunalites(dernier, anciens)
    for code in sorted(anciens):
        if code not in succ:
            log.warning("fiche de l'intercommunalité %s : aucune intercommunalité actuelle trouvée", code)
            continue
        nom_a, nv, nom_n = succ[code]
        for suffixe in ("", "-complet"):
            cible = f"{nv}{suffixe}.html"
            # avec leur article, « la communauté de communes du Lévézou » (relecture indépendante du 27 novembre 2026)
            from .fiche_territoire import avec_article
            sujet = H.escape(avec_article(nom_a)) if nom_a else "Cette intercommunalité"
            texte = (f"{sujet[:1].upper() + sujet[1:]} n’existe plus sous ce nom : ses communes font désormais partie "
                     f"de {H.escape(avec_article(nom_n)) if nom_n else 'une autre intercommunalité'}.")
            (rep / f"{code}{suffixe}.html").write_text(
                '<!doctype html>\n<html lang="fr"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{H.escape(nom_n or nom_a)} · {config.NOM_PROJET}</title><meta name="robots" content="noindex">'
                f'<link rel="canonical" href="{cible}"><meta http-equiv="refresh" content="0; url={cible}">'
                f'<script>location.replace("{cible}" + location.search + location.hash)</script>'
                '<style>body{font-family:system-ui,sans-serif;background:#FFFFFF;color:#0F1424;padding:40px}'
                'a{color:#3B32A8}</style></head>'
                f'<body><p>{texte} <a href="{cible}">Ouvrir sa fiche</a>.</p></body></html>\n', encoding="utf-8")
        (rep / f"{code}.json").unlink(missing_ok=True)
        (rep / f"{code}-domaines.gz").unlink(missing_ok=True)
    if succ:
        JOURNAL.controle("Fiches d'intercommunalités disparues du référentiel, redirigées",
                         ", ".join(f"{c} vers {succ[c][1]}" for c in sorted(succ)))
    return sorted(succ)


def finir(env, commun, dernier, site_data, pages, rapports_cites, tout, fiches_sources, exe, rapports_faits,
          nb_versions, rapide=False):
    """Règle d'affichage, référencement, identifiant Bluesky, contrôle des PDF, planche de style :
    toujours faits, que la construction soit complète ou limitée à quelques groupes de pages."""
    # règle d'affichage des chiffres (plan de reprise de la présentation, étape 1, 30 octobre 2026) : même valeur, même
    # repère et même statut sur toutes les pages et dans les CSV, aucune chaîne de maquette, une seule date par source,
    # aucun « 0 » sans statut, catalogue complet. Un écart arrête la construction.
    # une reconstruction de quelques pages la laisse au contrôle complet d'avant publication (outils/controle_decisions.py,
    # qui la refait sur tout le site) : elle prend huit minutes, l'essai d'une correction une ou deux
    if PRESENTATION["accueil"] == "portail" and not rapide:
        from . import controle_affichage
        for niveau, texte in controle_affichage.bloquer(SITE, dernier, site_data):
            if niveau == "à regarder":
                log.warning("Règle d'affichage des chiffres, à regarder : %s", texte[:300])
        JOURNAL.controle("Site, règle d'affichage des chiffres (attendu, aucun écart bloquant)", "aucun écart bloquant")
    _tour("règle d'affichage")

    # référencement, adresse de référence et aperçu des liens sur chaque page, citation des rapports, description du
    # jeu de données, plan du site (feuille de route de la communication, phase 1, 29 octobre 2026)
    from . import referencement
    referencement.appliquer(SITE, dernier.name, rapports_cites,
                            {"page": "methode-fichiers.html", "archive": lien_archive(dernier.name),
                             "sources": [u for f in fiches_sources for u in f["pages"]]},
                            exe, _apercu_carte(dernier))
    # identifiant Bluesky @ubicura.fr, prouvé par un fichier du site (phase 2, tutoriel 11)
    identifiant_bluesky(SITE, config.BLUESKY_DID)
    _tour("référencement")

    # les termes proscrits ne sont plus cherchés ici : le contrôle des décisions (contrôle 5, « Vocabulaire ») les cherche
    # sur toutes les pages publiées, texte des figures compris, et arrête la publication ; la passe d'ici ne lisait que
    # les pages refaites et n'écrivait qu'un avertissement (point 2, 6 décembre 2026 : cinq minutes pour les seules fiches)
    # mise en page des PDF de la dernière version, aucun titre seul en bas de page (outils/controle_pdf.py)
    if exe and rapports_faits:
        sys.path.insert(0, str(config.RACINE / "outils"))
        import controle_pdf  # noqa: E402
        pb_pdf = [x for f in sorted((SITE / "rapports" / dernier.name).glob("*.pdf")) if f.with_suffix(".html").exists()
                  for x in controle_pdf.controle(f, f.with_suffix(".html")) + controle_pdf.controle_rendu(
                      f, f.with_suffix(".html"))]
        for x in pb_pdf:
            log.warning("mise en page PDF : %s", x)
        JOURNAL.controle("Rapports PDF, titres seuls en bas de page, pages à moitié vides, texte imprimé trop petit",
                         "aucun" if not pb_pdf else f"{len(pb_pdf)} cas")
    _tour("contrôle des PDF")
    # planche de style (page de travail _planche.html, jamais publiée) refaite à chaque construction : une
    # reconstruction complète l'effaçait, et l'inventaire « ne rien perdre » la compte (4 novembre 2026)
    try:
        sys.path.insert(0, str(config.RACINE / "outils"))
        import construire_planche  # noqa: E402
        construire_planche.construire(config.RESULTATS, SITE)
    except Exception as e:  # noqa: BLE001
        JOURNAL.note("Planche de style", "erreur", f"{e.__class__.__name__}: {e}"[:200])
    _tour("planche de style")
    nb_pdf = len(list((SITE / "rapports").glob("*/*.pdf")))
    JOURNAL.note("Site statique", "ok", f"{nb_versions} version(s) des rapports, {nb_pdf} PDF, dossier {SITE}")


def _territoires(env, commun, dernier) -> list[Path]:
    """Rapports par région et par département de la dernière version. Chaque page est écrite deux fois, à l'adresse
    stable territoires/dep-18-sante-mentale.html, qui montre toujours la dernière version, et à l'adresse datée
    territoires/AAAA-MM-JJ/dep-18-sante-mentale.html, que donne la citation (audit externe du 30 octobre 2026). Les
    dossiers datés ne sont gardés que pour la dernière version et la version archivée sur Zenodo (config.VERSION_ZENODO),
    pour que le site garde un poids raisonnable (67 Mo par version). Pas de PDF stocké, le lecteur imprime la page s'il
    veut en garder une copie."""
    src = dernier / "territoires"
    dossier = SITE / "territoires"
    gardes = {dernier.name, config.VERSION_ZENODO}
    if dossier.exists():
        for f in dossier.iterdir():
            if f.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", f.name) and f.name in gardes - {dernier.name}:
                continue
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    if not (src / "index.json").exists():
        return []
    date_dossier = dossier / dernier.name
    date_dossier.mkdir(parents=True)
    index = json.loads((src / "index.json").read_text(encoding="utf-8"))
    reg_avec_rapport = {t["code"] for t in index if t["niveau"] == "reg" and t["fichiers"]}
    pages = []
    for t in index:
        for cle, fichier in t["fichiers"].items():
            texte = (src / fichier).read_text(encoding="utf-8")
            autre = "sante" if cle == "sante-mentale" else "sante-mentale"
            base = f"{t['niveau']}-{t['code']}"
            # le corps ne dépend de l'emplacement de la page que par le chemin des données, posé ensuite
            titre_r, corps, sommaire = md_html(texte, src / "graphiques",
                                               donnees={"prefixe": f"@RACINE@donnees/{dernier.name}/", "dossier": dernier})
            # la ligne des numéros d'aide près des chiffres du suicide (2 décembre 2026, pipeline/aide.py)
            from . import aide
            corps = aide.poser_dans_rapport(corps)
            # adresse datée, la seule citée et liée ; l'adresse stable redirige vers la dernière version (audit de
            # contrôle du 30 octobre 2026, point I13)
            (dossier / f"{base}-{cle}.html").write_text(
                f'<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{titre_r}</title>'
                f'<meta http-equiv="refresh" content="0; url={dernier.name}/{base}-{cle}.html">'
                f'<link rel="canonical" href="{dernier.name}/{base}-{cle}.html"><meta name="robots" content="noindex"></head>'
                f'<body><p>La dernière version de ce rapport est à <a href="{dernier.name}/{base}-{cle}.html">cette adresse datée</a>.</p></body></html>',
                encoding="utf-8")
            for cible, racine in ((date_dossier, "../../"),):
                ctx = dict(commun, date_longue=date_longue(dernier.name), racine=racine, page="rapport_territoire",
                           classe_main="territoire", titre=titre_r)
                html = env.get_template("territoire.html").render(
                    ctx, titre_rapport=titre_r, corps=corps.replace("@RACINE@", racine), sommaire=sommaire,
                    autre_lien=f"{base}-{autre}.html" if autre in t["fichiers"] else "index.html",
                    autre_titre="Lire le rapport santé" if cle == "sante-mentale" else "Lire le rapport santé mentale",
                    lien_region=f"reg-{t['reg']}-{cle}.html" if t["niveau"] == "dep" and t["reg"] in reg_avec_rapport
                    else None,
                    lien_national=f"rapports/{dernier.name}/{cle}.html", lien_index=f"{racine}territoires/index.html",
                    citation=citation_territoire(titre_r, date_longue(dernier.name), f"{base}-{cle}.html", dernier.name))
                from .typographie import insecables
                (cible / f"{base}-{cle}.html").write_text(insecables(html), encoding="utf-8")
            pages.append(dossier / f"{base}-{cle}.html")
    pages.append(index_territoires(env, commun, dernier, index))
    return pages


def index_territoires(env, commun, dernier, index) -> Path:
    """Page Territoires (territoires/index.html) : la recherche, la carte pour choisir un territoire (maquette validée
    le 7 décembre 2026, point 2 ter), puis toutes les fiches et tous les rapports, région par région (planche 7
    de la structure du 26 novembre 2026). Écrite seule, sans refaire les rapports, quand seule la page change."""
    import hashlib
    dossier = SITE / "territoires"
    from .util import norm
    lien = lambda t, c: f"{dernier.name}/{t['niveau']}-{t['code']}-{c}.html" if c in t["fichiers"] else None  # noqa: E731
    regions = []
    for r in sorted({t["reg"] for t in index}):
        nr = next((t for t in index if t["niveau"] == "reg" and t["code"] == r), None)
        deps = [t for t in index if t["niveau"] == "dep" and t["reg"] == r]
        nom = nr["nom"] if nr else (deps[0]["nom"] if deps else r)
        # l'ancre de la région, pour la liste des régions en tête de la liste
        regions.append({"nom": nom, "ancre": re.sub(r"[^a-z0-9]+", "-", norm(nom)).strip("-"),
                        "fiche": f"../territoire/reg/{r}.html" if nr else None,
                        "rapport": {"sm": lien(nr, "sante-mentale"), "sante": lien(nr, "sante")} if nr else None,
                        "deps": [{"nom": d["nom"], "code": d["code"], "sm": lien(d, "sante-mentale"),
                                  "sante": lien(d, "sante")} for d in deps]})
    regions.sort(key=lambda r: norm(r["nom"]))
    ctx = dict(commun, racine="../", page="territoires", titre="Territoires, fiches et rapports", classe_main="accueil-ab",
               dernier=dernier.name,
               version_js={n: hashlib.sha1((GABARITS / "presentation" / f"{n}.js").read_bytes()).hexdigest()[:10]
                           for n in ("accueil", "territoires")})
    (dossier / "index.html").write_text(rendre(env, "territoires.html",
        ctx, regions=regions,
        exemple_citation=citation_territoire("Offre de soins en santé mentale, Eure", date_longue(dernier.name),
                                             "dep-27-sante-mentale.html", dernier.name)["texte"]),
                                        encoding="utf-8")
    return dossier / "index.html"


def _css_nav() -> str:
    """Styles de la barre de navigation, repris de style.css pour l'atlas (qui a ses propres styles), chacun dans le bloc
    @media où il se trouve. Seul le bloc du téléphone (760 px) était reconnu : les règles du bloc de 1 000 px passaient
    sans leur condition et l'atlas repliait son menu à toutes les largeurs (étape 4, 5 novembre 2026)."""
    css = (GABARITS / "style.css").read_text(encoding="utf-8")
    simples, blocs, media, prof = [], {}, None, 0
    # la barre et le panneau de la recherche de l'en-tête (navigation, étape 2, 8 novembre 2026)
    # et la ligne des numéros d'aide, que la recherche et la figure des liens entre indicateurs posent (2 décembre 2026)
    pref = ("nav.site", ".panneau-recherche", ".visuel-cache", ".aide-numeros")
    for l in re.sub(r"/\*.*?\*/", "", css, flags=re.S).splitlines():
        s = l.strip()
        if prof == 0 and s.startswith("@media") and s.count("{") == s.count("}") and any(x in s for x in pref):
            simples.append(l)   # bloc @media d'une seule ligne, repris entier
        elif prof == 0 and s.startswith("@media") and s.endswith("{") and s.count("{") == 1:
            media = s
        elif media and l.startswith(pref):
            blocs.setdefault(media, []).append(l)
        elif prof == 0 and l.startswith(pref):
            simples.append(l)
        prof = max(0, prof + s.count("{") - s.count("}"))
        if prof == 0:
            media = None
    sortie = simples + [m + "\n" + "\n".join(r) + "\n}" for m, r in blocs.items()]
    return "\n".join(sortie)


DID_VALIDE = re.compile(r"did:(plc:[a-z2-7]{24}|web:[a-z0-9.-]+)")


def identifiant_bluesky(site: Path, did: str) -> bool:
    """Écrit .well-known/atproto-did, le DID du compte Bluesky du projet seul, sans espace ni retour à la ligne, pour
    l'identifiant @ubicura.fr (https://atproto.com/specs/handle, lu le 29 octobre 2026). Sans DID valide, le fichier est
    retiré. GitHub Pages le sert en application/octet-stream et non en text/plain, toléré par la spécification, qui ne
    demande pas de vérifier le type ; la résolution se vérifie après la mise en ligne (tutoriel 11, partie C)."""
    f = site / ".well-known" / "atproto-did"
    did = (did or "").strip()
    if not did:
        f.unlink(missing_ok=True)
        JOURNAL.controle("Site, identifiant Bluesky (.well-known/atproto-did)", "aucun DID indiqué, pas de fichier")
        return False
    if not DID_VALIDE.fullmatch(did):
        f.unlink(missing_ok=True)
        log.warning("DID Bluesky illisible dans config.BLUESKY_DID, fichier .well-known/atproto-did non écrit")
        JOURNAL.controle("Site, identifiant Bluesky (.well-known/atproto-did)", "DID illisible, pas de fichier")
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(did.encode("ascii"))
    JOURNAL.controle("Site, identifiant Bluesky (.well-known/atproto-did)", f"écrit, {did}")
    return True


def _apercu_carte(dossier: Path) -> str:
    """Carte des psychiatres par département du rapport santé mentale, reprise telle quelle sur l'accueil."""
    f = dossier / "graphiques" / "carte_dep_sm.svg"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def _tuiles(sd) -> list[dict]:
    pop = sd["france"]["pop"]
    n = {p: v[2] for p, v in sd["france"]["n"].items()}
    lab = {p["id"]: p["libelle"] for p in sd["professions"]}
    from .lecture import nombre, pluriel, un_pour
    t = []
    for p in ["psychologue", "psychiatre", "medecin_generaliste"]:
        if n.get(p):
            t.append({"valeur": nombre(n[p]), "libelle": f"{pluriel(lab[p]).lower()} en exercice, {un_pour(n[p] / pop * 1e4)}"})
    z = next((r for r in sd.get("inegalites", []) if r["niv"] == "epci" and r["mode"] == "all" and r["prof"] == "psychiatre"), None)
    if z:
        t.append({"valeur": f"{nombre(z['zero'] * 100, 1)} %",
                  "libelle": "des habitants vivent dans une intercommunalité sans psychiatre"})
    return t


def _fenetres(sd, dossier: Path) -> dict:
    """Données des fenêtres de l'accueil (essai du 23 octobre 2026, d'après reactbits.dev, demande).
    « Professions » : pour chaque profession, l'effectif national et, par département, la classe et l'indice de la
    carte du rapport (densité rapportée à la moyenne des départements, comme analyses.moyenne_territoires : somme des
    effectifs sur somme des populations, puis cartes.classe), pour recolorer la carte de l'accueil sans autre calcul.
    « Version et contrôles » : la date de l'extraction RPPS, les comparaisons aux séries de la DREES, le millésime de
    population et la dernière version archivée, tirés des fichiers de la version."""
    from .cartes import CLASSES, au_hasard, classe
    from .lecture import pluriel, un_pour
    lab = {p["id"]: p["libelle"] for p in sd["professions"]}
    fam = {p["id"]: p["famille"] for p in sd["professions"]}
    dep = sd["niveaux"]["dep"]
    pops = [float(u.get("pop") or 0) for u in dep["units"]]
    profs = []
    for p in ["psychiatre", "pedopsychiatre", "psychologue", "medecin_generaliste", "infirmier", "masseur_kinesitherapeute"]:
        n = (dep["n"].get(p) or {}).get("all")
        nfr = (sd["france"]["n"].get(p) or [None, None, None])[2]
        if not n or not nfr:
            continue
        moy = sum(n) / sum(pops) * 1e4
        # la couleur ne marque un écart qu'au-delà de la marge et du hasard, comme les cartes des rapports (audit du
        # 6 novembre 2026)
        rap = {u["c"]: k / po * 1e4 / moy for u, k, po in zip(dep["units"], n, pops) if po > 0}
        gris = au_hasard(rap, {u["c"]: k for u, k in zip(dep["units"], n)}, {u["c"]: po for u, po in zip(dep["units"], pops)}, moy)
        cl = {c: [classe(r_, c in gris), round(r_ * 100)] for c, r_ in rap.items()}
        profs.append({"id": p, "nom": pluriel(lab[p]), "famille": fam[p], "effectif": nombre(nfr),
                      "densite": un_pour(nfr / sd["france"]["pop"] * 1e4), "classes": cl})
    controles = []
    f = dossier / "concordance_effectifs.csv"
    if f.exists():
        with open(f, encoding="utf-8-sig") as fh:
            lignes = list(csv.DictReader(fh, delimiter=";"))
        if lignes:
            controles.append(f"Répertoire RPPS, extraction du {date_longue(lignes[0]['date_rpps'])}")
            ecarts = sorted(abs(float(r["ecart_a_l_attendu"].replace(",", "."))) for r in lignes if r.get("ecart_a_l_attendu"))
            if ecarts:
                controles.append(f"{len(lignes)} effectifs comparés aux séries de la DREES, écart médian de "
                                 f"{nombre(ecarts[len(ecarts) // 2] * 100, 1)} %")
    mil = (sd.get("meta") or {}).get("millesimes_insee", {}).get("pop")
    if mil:
        controles.append(f"Population de l'INSEE, millésime {mil}, {nombre(sd['france']['pop'])} habitants")
    controles.append(f"Dernière version archivée le {date_longue(config.VERSION_ZENODO)}, DOI {config.DOI_DONNEES}")
    return {"profs": profs, "couleurs": [c for _b, c, _l in CLASSES], "controles": controles}


def _inscrits(dossier):
    """Inscrits au RPPS et inscrits sans activité déclarée, par profession, pour la page méthode."""
    f = dossier / "inscrits_sans_activite.csv"
    if not f.exists():
        return []
    with open(f, encoding="utf-8-sig") as fh:
        lignes = list(csv.DictReader(fh, delimiter=";"))

    def nb(v):
        return f"{int(float(v)):,}".replace(",", "\u00a0")
    return [{"libelle": r["libelle_rpps"], "inscrits": nb(r["inscrits"]), "avec": nb(r["avec_activite"]),
             "sans": nb(r["sans_activite_declaree"]),
             # une part non nulle qui s'arrondit \u00e0 0 % s'\u00e9crit \u00ab moins de 1 % \u00bb (7 pharmaciens sur 76 195, audit du
             # 13 novembre 2026, R7)
             "part": _part_entiere(float(r['part_sans_activite_declaree'].replace(',', '.')))}
            for r in lignes]


def _part_entiere(x: float) -> str:
    """Part en pour cent entier, \u00ab moins de 1 % \u00bb quand elle n'est pas nulle mais s'arrondit \u00e0 0."""
    if 0 < x < .005:
        return "moins de 1\u00a0%"
    return f"{x:.0%}".replace("%", "\u00a0%")


# bibliothèques dont dépendent les calculs, avec leur rôle (versions lues à chaque construction du site)
BIBLIOTHEQUES = [("pandas", "lecture des fichiers, tableaux, agrégation par territoire"),
                 ("numpy", "calcul numérique, indices d'inégalité, rééchantillonnage"),
                 ("scipy", "corrélations de rang, tests, intervalles, typologie"),
                 ("pyarrow", "lecture des fichiers Parquet de l'INSEE et des temps de trajet"),
                 ("shapely", "contours des territoires, voisinages, distances"),
                 ("requests", "interrogation des API des producteurs et téléchargements"),
                 ("openpyxl", "lecture des tableaux Excel de la DREES"),
                 ("py7zr", "lecture des archives de la SAE"),
                 ("jinja2", "pages du site"),
                 ("markdown", "conversion des rapports en pages")]


def logiciels() -> dict:
    """Version de Python et des bibliothèques installées, pour la reproductibilité."""
    from importlib.metadata import PackageNotFoundError, version
    libs = []
    for nom, role in BIBLIOTHEQUES:
        try:
            v = version(nom)
        except PackageNotFoundError:
            v = "non installée"
        libs.append({"nom": nom, "version": v, "role": role})
    return {"python": sys.version.split()[0], "bibliotheques": libs, "graine": config.GRAINE}


def _equipes_methode(dossier, lire, nb, pc) -> dict | None:
    """Sous-partie « Les équipes des structures dans le répertoire RPPS » de la page méthode des structures (maquette
    validée le 11 décembre 2026), lue dans rpps_equipes_structures.csv et rpps_equipes_etablissements.csv,
    écrits sur la même extraction du répertoire."""
    fs, fe = dossier / "rpps_equipes_structures.csv", dossier / "rpps_equipes_etablissements.csv"
    if not fs.exists() or not fe.exists():
        return None
    types = [r for r in lire(fs) if r["niveau"] == "fr"]
    fr = next((r for r in lire(fe) if r["niveau"] == "fr"), None)
    cmp_a = next((r for r in types if r["type"] == "lieu_cmp_adultes"), None)
    if not types or fr is None or cmp_a is None:
        return None
    f = lambda v: float(str(v).replace(",", "."))  # noqa: E731

    def part(n, m):
        return pc(f(n) / f(m)) if f(m) else ""

    def cellule(n, m):
        return (f"{nb(n)} sur {nb(m)}" if f(m) < config.EQUIPES_PETIT_EFFECTIF
                else f"{nb(n)}\u00a0({part(n, m)})")
    lignes = [{"libelle": r["libelle_type"], "mesurables": f"{nb(r['mesurables'])} sur {nb(r['structures'])}",
               "cellules": [cellule(r[k], r["mesurables"]) for k in ("avec_psychiatre", "sans_aucun_des_trois",
                                                                       "avec_psychologue", "avec_infirmier")]}
              for r in types]
    n_act = sum(f(fr[k]) for k in fr if k.startswith("activites_"))
    virg = lambda v: f"{f(v):.2f}".rstrip("0").rstrip(".").replace(".", ",")  # noqa: E731
    return {"lignes": lignes, "petit": config.EQUIPES_PETIT_EFFECTIF, "src_inf": config.SRC_DREES_INFIRMIERES,
            "cmp_mesurables": nb(cmp_a["mesurables"]), "cmp_structures": nb(cmp_a["structures"]),
            "cmp_psy": nb(cmp_a["avec_psychiatre"]), "cmp_psy_part": part(cmp_a["avec_psychiatre"], cmp_a["mesurables"]),
            "cmp_aucun": nb(cmp_a["sans_aucun_des_trois"]),
            "cmp_aucun_part": part(cmp_a["sans_aucun_des_trois"], cmp_a["mesurables"]),
            "annee_sae": str(fr.get("annee_sae", "")).split(".")[0], "etablissements": nb(fr["etablissements"]),
            "etp": nb(fr["etp_psychiatres"]), "etp_pen": nb(fr["etp_psychiatres_penitentiaire"]),
            "etp_sans_pen": nb(f(fr["etp_psychiatres"]) - f(fr["etp_psychiatres_penitentiaire"])),
            "personnes": nb(fr["psychiatres_rpps"]), "deux": nb(fr["psychiatres_dans_deux_etablissements_ou_plus"]),
            "mediane": virg(fr["personnes_par_temps_plein"]), "q1": virg(fr["personnes_par_temps_plein_q1"]),
            "q3": virg(fr["personnes_par_temps_plein_q3"]),
            "sans": nb(fr["etablissements_sans_psychiatre_rpps"]),
            "sans_etp": nb(fr["etp_etablissements_sans_psychiatre_rpps"]),
            "part_site": pc(f(fr["activites_site_hospitalier_sae"]) / n_act) if n_act else "",
            "part_propre": pc(f(fr["activites_numero_propre_structure"]) / n_act) if n_act else ""}


def _lieux_methode(dossier):
    """Tableaux de la page méthode sur les structures de soins, couverture et provenance de chaque type, confrontation aux
    chiffres publiés."""
    fc, fr, fl = dossier / "lieux_couverture.csv", dossier / "lieux_references.csv", dossier / "lieux_soins.csv"
    if not fc.exists() or not fl.exists():
        return None

    def lire(chemin):
        with open(chemin, encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh, delimiter=";"))

    def nb(v):
        return f"{float(str(v).replace(',', '.')):,.0f}".replace(",", "\u00a0") if v not in ("", None) else ""

    def pc(v, signe=False):
        return (f"{float(str(v).replace(',', '.')):{'+' if signe else ''}.0%}".replace("-", "\u2212").replace("%", "\u00a0%")
                if v not in ("", None) else "")
    prov = {}
    for r in lire(fl):
        d = prov.setdefault(r["type"], {"FINESS et ROR": 0, "FINESS seul": 0, "ROR seul": 0,
                                        "ROR, type que FINESS ne distingue pas": 0})
        d[r["provenance"]] = d.get(r["provenance"], 0) + 1
    couverture = []
    for r in lire(fc):
        p = prov.get(r["type"], {})
        n = sum(p.values())
        if not n:
            continue
        seul_ror = p.get("ROR, type que FINESS ne distingue pas", 0) == n
        couverture.append({"libelle": r["libelle_type"], "n": nb(n),
                           "deux": "sans objet" if seul_ror else nb(p.get("FINESS et ROR", 0)),
                           # une activité autorisée et exercée selon FINESS (source FINESS-Activités, 16 novembre 2026) est connue de
                           # FINESS seul, pour que les colonnes refassent le total
                           "finess": "sans objet" if seul_ror else nb(p.get("FINESS seul", 0) + p.get(
                               "Activité autorisée et exercée selon FINESS, sans unité de ce type dans le ROR", 0)),
                           # le ROR seul compte aussi les unités d'un type que FINESS ne distingue pas, pour que les
                           # trois colonnes refassent le total
                           "ror": "sans objet" if seul_ror else nb(p.get("ROR seul", 0)
                                                                   + p.get("ROR, type que FINESS ne distingue pas", 0)),
                           "sources": "sans objet" if seul_ror else nb(
                               p.get("Absente des deux bases, d'après les sources de l'établissement", 0)
                               + p.get("Annoncé par le nom d'un CMP (CMP-CATTP), au même lieu", 0)),
                           "part": pc(r["part_departements"]),
                           "compare": "oui" if r["complet"] in ("True", "true", "1") else "non, listé seulement"})
    refs = [{"libelle": r.get("objet", ""), "nous": nb(r["lieux"]), "pub": nb(r["reference"]),
             "date": r["date_reference"], "ecart": pc(r["ecart"], True), "source": r["source"], "adresse": r["adresse"]}
            for r in lire(fr)] if fr.exists() else []
    # CMP confrontés à la SAE par région (les CMP d'un établissement sont rangés au département de son activité)
    sae, fs = [], dossier / "concordance_cmp_sae.csv"
    if fs.exists():
        rows = lire(fs)
        for r in [x for x in rows if x["niveau"] == "reg"] + [x for x in rows if x["niveau"] == "fr"]:
            sae.append({"nom": r["nom"], "cmp": nb(r["cmp"]), "adultes": nb(r["adultes"]), "enfants": nb(r["enfants"]),
                        "np": nb(r["non_precise"]), "ur": nb(r.get("unites_ror", "")), "sae": nb(r["sae_cmp"]),
                        "sae_a": nb(r["sae_adultes"]),
                        "sae_e": nb(r["sae_enfants"]), "ecart": pc(r["ecart_relatif"], True)})
        dep = [x for x in rows if x["niveau"] == "dep" and x["ecart_relatif"] not in ("", None)]
        proches = sum(abs(float(x["ecart_relatif"].replace(",", "."))) <= .2 for x in dep)
        sae_resume = f"{proches} départements sur {len(dep)}"
    else:
        sae_resume = ""
    # confrontation hôpital par hôpital, établissements en écart (13 octobre 2026)
    etab, etab_resume, fe = [], "", dossier / "concordance_cmp_etablissements.csv"
    if fe.exists():
        rows = lire(fe)
        compte = {}
        for r in rows:
            compte[r["statut"]] = compte.get(r["statut"], 0) + 1
        etab_resume = ", ".join(f"{v} {k}" for k, v in sorted(compte.items(), key=lambda kv: -kv[1]))
        ecarts = [r for r in rows if r["statut"] in ("moins ici qu'à la SAE", "plus ici qu'à la SAE")]
        ecarts.sort(key=lambda r: -abs(float(str(r["ecart"]).replace(",", ".") or 0)))
        etab = [{"nom": r["nom"], "dep": r["dep_siege"], "sae": f"{nb(r['sae_adultes'])} et {nb(r['sae_enfants'])}",
                 "ici": f"{nb(r['ici_adultes'])} et {nb(r['ici_enfants'])}", "ror": nb(r["unites_ror"]),
                 "statut": r["statut"]} for r in ecarts]
    relecture, fr_ = [], dossier / "relecture_structures.csv"
    if fr_.exists():
        relecture = [{"base": r["base"], "constat": r["constat"], "nombre": nb(r["nombre"]), "traitement": r["traitement"]}
                     for r in lire(fr_)]
    from . import verifications_lieux
    verifs = [{"code": r["code"], "etablissement": r["etablissement"], "date": r["date"], "source": r["source"],
               "adresse": r["adresse"], "constat": r["constat"], "a_refaire": bool(r["a_refaire"])}
              for _, r in verifications_lieux.charger().iterrows()]
    return {"couverture": couverture, "references": refs, "sae": sae, "sae_resume": sae_resume, "etab": etab,
            "etab_resume": etab_resume, "verifs": verifs, "relecture": relecture,
            "liste_verifiee": _liste_verifiee(dossier, lire, nb), "confirmation": _confirmation(dossier, lire, nb),
            "equipes": _equipes_methode(dossier, lire, nb, pc)}


def _concordance(dossier):
    """Lignes du tableau de concordance des effectifs avec la DREES, mises en forme pour la page méthode."""
    f, fd = dossier / "concordance_effectifs.csv", dossier / "concordance_effectifs_dep.csv"
    if not f.exists():
        return []

    def lire(chemin):
        with open(chemin, encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh, delimiter=";"))

    def nb(v):
        return f"{float(v.replace(',', '.')):,.0f}".replace(",", "\u00a0") if v else ""

    def pct(v):
        return f"{float(v.replace(',', '.')):+.1%}".replace("-", "−").replace(".", ",").replace("%", "\u00a0%") if v else ""
    dep = {(d["libelle"], d["mode"]): d for d in lire(fd)} if fd.exists() else {}
    out = []
    for r in lire(f):
        d = dep.get((r["libelle"], r["mode"]))
        rpps = "rpps" in r["fichier_drees"].lower()
        out.append({"libelle": r["libelle"], "nous": nb(r["nous"]), "drees": nb(r["drees"]), "annee": r["annee_drees"],
                    "ecart": pct(r["ecart"]), "tendance": pct(r["ecart_a_l_attendu"]) if rpps else "sans objet",
                    "rang": f"{float(d['rang_spearman'].replace(',', '.')):.3f}".replace(".", ",") if d else "",
                    "explication": r["explication"]})
    return out


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s")
    # --pages rapports,fiches : seuls ces groupes de pages sont refaits (GROUPES), en quelques minutes
    groupes = None
    if "--pages" in sys.argv:
        from .util import marquer_seance
        marquer_seance()
        groupes = set(sys.argv[sys.argv.index("--pages") + 1].split(","))
        inconnus = groupes - set(GROUPES)
        if inconnus:
            sys.exit(f"groupes inconnus {sorted(inconnus)}, groupes possibles {', '.join(GROUPES)}")
    print(construire(pdf="--sans-pdf" not in sys.argv, groupes=groupes))
