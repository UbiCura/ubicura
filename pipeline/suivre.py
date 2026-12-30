"""Suivre les mises à jour (proposition E, validée sur captures le 11 décembre 2026).

La lettre d'information et la page LinkedIn sont en pause ; à leur place, un flux Atom du journal des mises à jour
(journal.xml, RFC 4287), lu sans inscription ni adresse à donner, et le compte Bluesky du projet. Ce module écrit en
un seul endroit les textes de la proposition (pied de page de toutes les pages, paragraphe du Journal, phrase de
« Citer et réutiliser ») et fabrique le flux depuis contenus/journal_resume.csv. Rien n'est chargé chez un tiers :
le flux est un fichier du site, Bluesky un simple lien.
"""
from __future__ import annotations

import csv
import re
import shutil
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from markupsafe import Markup

from . import aide, config

FLUX = "journal.xml"
SUIVRE = "journal.html#suivre"
BLUESKY = "https://bsky.app/profile/ubicura.fr"   # identifiant @ubicura.fr, prouvé par /.well-known/atproto-did
TITRE = "Suivre les mises à jour"
TITRE_FLUX = "Journal des mises à jour · Ubi Cura"
ENTREES_MAX = 30
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
_BSKY = f'<a href="{BLUESKY}" aria-label="Ubi Cura sur Bluesky">Bluesky</a>'


def pied(racine: str = "") -> Markup:
    """Bloc du pied de page, posé avant la liste des liens (pied-liens)."""
    return Markup(f'<div class="pied-suivre"><span class="titre">{TITRE}</span>'
                  f'<p class="liens"><a href="{racine}{SUIVRE}">Flux du journal</a> {_BSKY}</p></div>')


def decouverte(racine: str = "") -> Markup:
    """Lien de découverte du flux dans l'en-tête de chaque page."""
    return Markup(f'<link rel="alternate" type="application/atom+xml" title="{TITRE_FLUX}" href="{racine}{FLUX}">')


def journal(racine: str = "") -> Markup:
    """Paragraphe de la page Journal, sous le chapeau, ancre #suivre."""
    return Markup(
        '<div class="suivre-journal" id="suivre"><p>Le journal se suit sans inscription ni adresse à donner. Chaque '
        'mise à jour paraît dans son flux, à l’adresse '
        f'<a href="{racine}{FLUX}" type="application/atom+xml" data-goatcounter-click="flux-journal" '
        f'data-goatcounter-title="Adresse du flux du journal">{config.ADRESSE_SITE.rstrip("/")}/{FLUX}</a> (format '
        'Atom, lu par les lecteurs RSS) : ajoutez-la à un lecteur de flux ou à une messagerie qui lit les flux. Les '
        f'éditions sont aussi annoncées sur {_BSKY}.</p></div>')


def citer(racine: str = "") -> Markup:
    """Phrase de « Citer et réutiliser », section « Éditions et versions archivées »."""
    return Markup(f'Les mises à jour se suivent par le <a href="{racine}{SUIVRE}">flux du journal</a> et sur {_BSKY}.')


# ---------------------------------------------------------------- flux Atom
def ancre(jour: str) -> str:
    """Ancre d'un jour dans la page Journal (« j-2026-12-11 »), la même pour le flux et pour la page."""
    return f"j-{jour}"


def titre_jour(jour: str) -> str:
    """« Mise à jour du 11 décembre 2026 », « 1er » pour le premier du mois."""
    a, m, j = (int(x) for x in jour.split("-"))
    return f"Mise à jour du {'1er' if j == 1 else j} {MOIS[m - 1]} {a}"


def horodatage(jour: str) -> str:
    """Midi, heure de Paris, le jour de la mise à jour (heure d'été comprise)."""
    return datetime.fromisoformat(jour).replace(hour=12, tzinfo=ZoneInfo("Europe/Paris")).isoformat()


def jours(f_resume: Path | None = None) -> "OrderedDict[str, list[str]]":
    """Lignes du résumé du journal par jour, du plus récent au plus ancien, dans l'ordre du fichier pour un jour."""
    f_resume = f_resume or config.RACINE / "contenus" / "journal_resume.csv"
    out: OrderedDict[str, list[str]] = OrderedDict()
    if not f_resume.exists():
        return out
    with open(f_resume, encoding="utf-8") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    for r in sorted(lignes, key=lambda r: r["date"], reverse=True):
        out.setdefault(r["date"], []).append(r["texte"])
    return out


# ---------------------------------------------------------------- flux enrichi
# Flux validé le 14 décembre 2026 (prototypes/flux_2026-12-14/) : un jour de contenus/journal_flux.csv a un titre qui
# dit ce qui change, une accroche, ses figures titrées et sourcées, ses nouveautés en liste avec un lien vers leur page,
# ses fichiers de données et la ligne des numéros d'aide près du suicide et des gestes auto-infligés. Les figures d'un
# jour sont figées dans contenus/journal_flux/<jour>/ et servies par le site dans flux/<jour>/.
F_ENRICHI = "journal_flux.csv"
DOSSIER_FIGURES = "flux"


def enrichies(f_flux: Path | None = None) -> dict:
    """{jour: {titre, etiquettes, accroche, figures, parties, donnees}}, dans l'ordre du fichier pour un jour ; les
    parties gardent l'ordre de leur première ligne."""
    f_flux = f_flux or config.RACINE / "contenus" / F_ENRICHI
    out: dict = {}
    if not f_flux.exists():
        return out
    with open(f_flux, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            x = out.setdefault(r["date"], {"titre": "", "etiquettes": [], "accroche": "", "figures": [],
                                           "parties": {}, "donnees": []})
            ty, texte, lien, lib = r["type"], r["texte"].strip(), (r["lien"] or "").strip(), (r["libelle"] or "").strip()
            if ty == "titre":
                x["titre"] = texte
            elif ty == "etiquette":
                x["etiquettes"].append(texte)
            elif ty == "accroche":
                x["accroche"] = texte
            elif ty == "figure":
                x["figures"].append({"titre": texte, "fichier": lien, "legende": lib})
            elif ty == "item":
                x["parties"].setdefault(r["partie"].strip(), []).append({"texte": texte, "lien": lien, "mot": lib})
            elif ty == "donnees":
                x["donnees"].append({"nom": texte, "lien": lien})
            else:
                raise ValueError(f"{f_flux.name} : type de ligne inconnu « {ty} » ({r['date']})")
    return out


def sensible(texte: str) -> bool:
    """Un texte parle-t-il du suicide ou des gestes auto-infligés ? La ligne des numéros d'aide le suit alors."""
    return bool(aide.LIBELLES.search(texte) or re.search(r"suicid|auto-.?inflig", texte, re.I))


def _corps_enrichi(jour: str, x: dict) -> str:
    """Corps HTML d'une entrée enrichie. La ligne des numéros d'aide suit la première figure ou la première partie qui
    parle du suicide ou des gestes auto-infligés (relecture du 14 décembre 2026 : jamais loin de la donnée)."""
    adr = config.ADRESSE_SITE.rstrip("/")
    h = escape
    aide_posee = False

    def aide_apres(texte: str) -> str:
        nonlocal aide_posee
        if aide_posee or not sensible(texte):
            return ""
        aide_posee = True
        return aide.html()

    corps = f"<p><strong>{h(x['accroche'])}</strong></p>"
    for f in x["figures"]:
        src = f"{adr}/{DOSSIER_FIGURES}/{jour}/{f['fichier']}"
        corps += (f"<p><strong>{h(f['titre'])}</strong></p>"
                  f'<p><img src="{src}" width="600" alt="{h(f["titre"], {chr(34): "&quot;"})}"/></p>'
                  f"<p><small>{h(f['legende'])}</small></p>") + aide_apres(f["titre"] + " " + f["legende"])
    for nom, items in x["parties"].items():
        lis = "".join(f"<li>{h(i['texte'])}"
                      + (f' <a href="{adr}/{i["lien"]}">{h(i["mot"] or "Voir")}</a>' if i["lien"] else "")
                      + "</li>" for i in items)
        corps += f"<h3>{h(nom)}</h3><ul>{lis}</ul>" + aide_apres(" ".join(i["texte"] for i in items))
    corps += aide_apres(x["accroche"])
    if x["donnees"]:
        corps += ("<p><small>Données de la version (CSV) : "
                  + " · ".join(f'<a href="{lien_donnees(d["lien"])}">{h(d["nom"])}</a>' for d in x["donnees"])
                  + "</small></p>")
    corps += (f'<p><a href="{adr}/journal.html#{ancre(jour)}">Lire sur le site</a> · '
              f'<a href="{adr}/methode.html">Méthode et sources</a></p>')
    return corps


def titre_entree(jour: str) -> str:
    """Titre de l'entrée d'un jour : celui du flux enrichi s'il existe, sinon « Mise à jour du … »."""
    return enrichies().get(jour, {}).get("titre") or titre_jour(jour)


def lien_donnees(lien: str) -> str:
    """Adresse des données d'un jour du flux : le site ne garde que celles de la version actuelle (5 décembre 2026),
    les données d'une version archivée sur Zenodo mènent à son DOI (relecture du 19 décembre 2026)."""
    import json
    adr = config.ADRESSE_SITE.rstrip("/")
    m = re.match(r"donnees/(\d{4}-\d{2}-\d{2})/", lien)
    f = config.DONNEES / "zenodo.json"
    if m and f.exists():
        doi = ((json.loads(f.read_text(encoding="utf-8")).get("doi_versions") or {}).get(m.group(1)) or {}).get("donnees")
        if doi:
            return f"https://doi.org/{doi}"
    return f"{adr}/{lien}"


def flux(f_resume: Path | None = None) -> str:
    """Flux Atom du journal : une entrée par jour, au plus ENTREES_MAX, identifiants tag: qui ne changent jamais ;
    le même résumé produit toujours le même fichier, octet pour octet."""
    from .site import liens   # même mise en forme que la page (adresses et DOI cliquables)
    adr = config.ADRESSE_SITE.rstrip("/")
    entrees = []
    js = jours(f_resume)
    enr = enrichies()
    for d, textes in list(js.items())[:ENTREES_MAX]:
        x = enr.get(d)
        corps = (_corps_enrichi(d, x) if x else
                 "".join(f"<p>{liens(t)}</p>" for t in textes) + (aide.html() if sensible(" ".join(textes)) else ""))
        cats = "".join(f'    <category term="{escape(e, {chr(34): "&quot;"})}"/>\n' for e in (x or {}).get("etiquettes", []))
        entrees.append(
            "  <entry>\n"
            f"    <id>tag:ubicura.fr,2026:journal/{d}</id>\n"
            f"    <title>{escape((x or {}).get('titre') or titre_jour(d))}</title>\n"
            f"    <published>{horodatage(d)}</published>\n"
            f"    <updated>{horodatage(d)}</updated>\n"
            f'    <link rel="alternate" type="text/html" href="{adr}/journal.html#{ancre(d)}"/>\n'
            + cats +
            f'    <content type="html">{escape(corps)}</content>\n'
            "  </entry>")
    maj = horodatage(next(iter(js))) if js else horodatage("2026-10-08")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="fr">\n'
            f'  <title>{escape(config.NOM_PROJET)}, journal des mises à jour</title>\n'
            '  <subtitle>L’offre de soins en France, territoire par territoire</subtitle>\n'
            '  <id>tag:ubicura.fr,2026:journal</id>\n'
            f'  <link rel="self" type="application/atom+xml" href="{adr}/{FLUX}"/>\n'
            f'  <link rel="alternate" type="text/html" href="{adr}/journal.html"/>\n'
            f'  <updated>{maj}</updated>\n'
            f'  <author><name>{escape(config.NOM_PROJET)}</name><uri>{adr}/</uri></author>\n'
            '  <rights>Licence Ouverte 2.0</rights>\n'
            + "\n".join(entrees) + "\n</feed>\n")


def ecrire_flux(site: Path) -> Path:
    """Écrit journal.xml à la racine du site (fins de ligne Unix), avec les figures du flux enrichi (flux/<jour>/)."""
    src = config.RACINE / "contenus" / "journal_flux"
    if src.is_dir():
        shutil.copytree(src, site / DOSSIER_FIGURES, dirs_exist_ok=True)
    dest = site / FLUX
    dest.write_bytes(flux().encode("utf-8"))
    return dest
