"""Suivre les mises à jour (proposition E, validée sur captures le 11 décembre 2026).

La lettre d'information et la page LinkedIn sont en pause ; à leur place, un flux Atom du journal des mises à jour
(journal.xml, RFC 4287), lu sans inscription ni adresse à donner, et le compte Bluesky du projet. Ce module écrit en
un seul endroit les textes de la proposition (pied de page de toutes les pages, paragraphe du Journal, phrase de
« Citer et réutiliser ») et fabrique le flux depuis contenus/journal_resume.csv. Rien n'est chargé chez un tiers :
le flux est un fichier du site, Bluesky un simple lien.
"""
from __future__ import annotations

import csv
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from markupsafe import Markup

from . import config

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


def flux(f_resume: Path | None = None) -> str:
    """Flux Atom du journal : une entrée par jour, au plus ENTREES_MAX, identifiants tag: qui ne changent jamais ;
    le même résumé produit toujours le même fichier, octet pour octet."""
    from .site import liens   # même mise en forme que la page (adresses et DOI cliquables)
    adr = config.ADRESSE_SITE.rstrip("/")
    entrees = []
    js = jours(f_resume)
    for d, textes in list(js.items())[:ENTREES_MAX]:
        corps = "".join(f"<p>{liens(x)}</p>" for x in textes)
        entrees.append(
            "  <entry>\n"
            f"    <id>tag:ubicura.fr,2026:journal/{d}</id>\n"
            f"    <title>{escape(titre_jour(d))}</title>\n"
            f"    <published>{horodatage(d)}</published>\n"
            f"    <updated>{horodatage(d)}</updated>\n"
            f'    <link rel="alternate" type="text/html" href="{adr}/journal.html#{ancre(d)}"/>\n'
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
    """Écrit journal.xml à la racine du site (fins de ligne Unix)."""
    dest = site / FLUX
    dest.write_bytes(flux().encode("utf-8"))
    return dest
