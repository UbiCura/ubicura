"""La ligne des numéros d'aide, posée près de tout indicateur de suicide ou de geste auto-infligé (décision du
2 décembre 2026, sur la maquette prototypes/presentation_2026-12-02/, d'après les audits d'un regard neuf des 30 novembre
et 1er décembre 2026 et les recommandations de l'OMS et du programme Papageno que la page méthode cite).

Une seule source pour tout le site : les pages construites (indicateurs, page Santé mentale, rapports, dossiers complets)
la posent par aide.html(), les scripts (recherche, Croiser, Explorer, atlas) la lisent dans les données de la page
(aide.donnees_js()). La première phrase est celle de la ligne du 3114 de la recherche, validée le 23 novembre 2026.

Numéros vérifiés le 2 décembre 2026 : 3114.fr (« accessible 24h/24 et 7j/7, gratuitement, en France entière ») ;
service-public.gouv.fr, fiche F33954 (15 Samu, 112 numéro d'urgence européen, appels gratuits joignables 24 heures sur
24 ; 114 par SMS pour les personnes sourdes, malentendantes, aphasiques et celles qui ne peuvent pas parler).
"""
from __future__ import annotations

import json
import re

# les indicateurs de la famille : décès par suicide, pensées et tentatives déclarées, gestes auto-infligés
FAMILLE = ("suicides", "pensees_suicidaires_declarees", "tentative_suicide_vie_declaree",
           "urgences_gestes_auto_infliges", "hospit_gestes_auto_infliges", "hospit_gestes_auto_infliges_moins18")

PHRASE_3114 = ("Si vous pensez au suicide, ou si un proche vous inquiète, le {3114} répond jour et nuit, gratuitement.")
PHRASE_URGENCE = ("En cas d’urgence, appelez le {15} ou le {112}, ou envoyez un SMS au {114} si vous ne pouvez pas "
                  "parler au téléphone.")
LIENS = {"3114": "tel:3114", "15": "tel:15", "112": "tel:112", "114": "sms:114"}

# les libellés publiés des indicateurs de la famille, tels que les rapports les écrivent : un chiffre écrit dans la même
# ligne de tableau ou la même phrase que l'un d'eux est un chiffre de la famille. « crise suicidaire » (nom d'un hôpital
# de jour) ou « Conduites suicidaires » (titre d'une source) n'en sont pas (audit du 2 décembre 2026).
LIBELLES = re.compile(r"décès par suicide|taux de suicide|suicides? pour 100|gestes? auto-inflig|pensées suicidaires|"
                      r"tentatives? de suicide", re.I)
# les parties qui citent la famille sans montrer ses chiffres
HORS = re.compile(r"^\s*(Sources|Précautions|Glossaire|Indicateurs de contexte)", re.I)


def _remplir(phrase: str, liens: dict) -> str:
    for k, v in liens.items():
        phrase = phrase.replace("{" + k + "}", v)
    return phrase


def texte() -> str:
    """La ligne en texte simple (PDF, lecteurs d'écran, contrôles)."""
    return " ".join(_remplir(p, {k: k for k in LIENS}) for p in (PHRASE_3114, PHRASE_URGENCE))


def html() -> str:
    """La ligne, chaque numéro en lien d'appel ou de SMS."""
    liens = {k: f'<a href="{v}">{k}</a>' for k, v in LIENS.items()}
    corps = " ".join(_remplir(p, liens) for p in (PHRASE_3114, PHRASE_URGENCE))
    return f'<p class="aide-numeros" role="note">{corps}</p>'


# la ligne des violences (maquette du lot SSMSI validée le 18 décembre 2026, prototypes/ssmsi_2026-12-18/), sous chaque
# figure des victimes de violences enregistrées et des lieux d'aide aux victimes : 3919 (Violences Femmes Info), 119
# (enfance en danger), 116 006 (aide aux victimes), 17 (police secours), 112, 114 par SMS ; numéros gratuits
PREFIXES_VICTIMES = ("vict_", "aide_victimes_")
PHRASES_VICTIMES = ("Victime ou témoin de violences. Le {3919} écoute les femmes victimes de violences et leur entourage, "
                    "le {119} répond pour un enfant en danger, le {116006} oriente toute victime vers une association "
                    "d’aide.",
                    "En cas d’urgence, appelez le {17} ou le {112}, ou, si vous ne pouvez pas parler, écrivez au {114} "
                    "par SMS. Numéros gratuits.")
LIENS_VICTIMES = {"3919": ("tel:3919", "3919"), "119": ("tel:119", "119"), "116006": ("tel:116006", "116\u202f006"),
                  "17": ("tel:17", "17"), "112": ("tel:112", "112"), "114": ("sms:114", "114")}


def texte_victimes() -> str:
    """La ligne des violences en texte simple."""
    return " ".join(_remplir(p, {k: v[1] for k, v in LIENS_VICTIMES.items()}) for p in PHRASES_VICTIMES)


def html_victimes() -> str:
    """La ligne des violences, chaque numéro en lien d'appel ou de SMS ; sa propre classe, à côté de celle des
    numéros d'aide, pour que les contrôles de la ligne du 3114 ne la comptent pas."""
    liens = {k: f'<a href="{v[0]}">{v[1]}</a>' for k, v in LIENS_VICTIMES.items()}
    corps = " ".join(_remplir(p, liens) for p in PHRASES_VICTIMES)
    corps = corps.replace("Victime ou témoin de violences.", "<strong>Victime ou témoin de violences.</strong>", 1)
    return f'<p class="aide-numeros aide-victimes" role="note">{corps}</p>'


def de_la_famille_victimes(ident: str | None) -> bool:
    """Un indicateur des victimes de violences ou des lieux d'aide aux victimes ?"""
    return (ident or "").startswith(PREFIXES_VICTIMES)


def html_pour(ident: str | None) -> str:
    """La ligne d'aide qui suit un indicateur : celle du 3114, celle des violences, ou rien."""
    return html() if de_la_famille(ident) else html_victimes() if de_la_famille_victimes(ident) else ""


def de_la_famille(ident: str | None) -> bool:
    """Un identifiant d'indicateur (« suicides », « prof:… » n'en est jamais) est-il de la famille ?"""
    return (ident or "").split(":")[0] in FAMILLE


def donnees_js() -> str:
    """Les données que lisent les scripts : {"html": …, "ids": […], "victimes": {"html": …, "prefixes": […]}}, à poser
    dans la page (window.UC_AIDE)."""
    return json.dumps({"html": html(), "ids": list(FAMILLE),
                       "victimes": {"html": html_victimes(), "prefixes": list(PREFIXES_VICTIMES)}}, ensure_ascii=False)


def _fin(h: str, i: int, balise: str) -> int:
    """Fin de l'élément ouvert en i, balises de même nom imbriquées comprises."""
    prof = 0
    for m in re.finditer(rf"<{balise}[\s>]|</{balise}>", h[i:]):
        prof += -1 if m.group(0).startswith("</") else 1
        if prof == 0:
            return i + m.end()
    return -1


def _montre(bloc: str) -> bool:
    """Le bloc montre-t-il un chiffre de la famille ? Une ligne de tableau, un élément de liste, une phrase ou un texte de
    figure qui porte à la fois un libellé de la famille et un chiffre ; pour une figure (SVG), son titre et ses chiffres."""
    sans_tags = lambda x: re.sub(r"<[^>]+>", " ", x)
    if re.match(r"<(figure|div)\b", bloc) and "<svg" in bloc:
        t = sans_tags(bloc)
        return bool(LIBELLES.search(t) and re.search(r"\d", t))
    for seg in re.split(r"</tr>|</li>|</p>|(?<=[.;])\s", bloc):
        t = sans_tags(seg)
        if LIBELLES.search(t) and re.search(r"\d", LIBELLES.sub(" ", t)):
            return True
    return False


def poser_dans_rapport(h: str) -> str:
    """Dans un texte rédigé (rapports, questions des pages de domaine) : la ligne près du premier bloc de chaque partie
    qui montre un chiffre de la famille, juste après un paragraphe, juste avant une liste, un tableau, une figure ou un
    cadre. Une partie commence à chaque
    intertitre h2, h3 ou h4 ; les parties Sources, Précautions et Glossaire (et ce qu'elles contiennent) n'en reçoivent
    pas. Rien n'est posé deux fois (audit du 2 décembre 2026 : la ligne juste après le résultat, pas après une source)."""
    if 'class="aide-numeros"' in h:
        return h
    out, hors = [], None          # hors : niveau de l'intertitre d'une partie exclue, tant qu'on y est
    for m in re.split(r"(?=<h[2-4][\s>])", h):
        t = re.match(r"<h([2-4])[^>]*>(.*?)</h[2-4]>", m, re.S)
        if t:
            niv, titre = int(t.group(1)), re.sub(r"<[^>]+>", "", t.group(2))
            if hors is not None and niv <= hors:
                hors = None
            if hors is None and HORS.match(titre):
                hors = niv
        if hors is not None:
            out.append(m)
            continue
        i = 0
        while True:
            o = re.compile(r"<(ul|ol|table|figure|div|p)\b[^>]*>").search(m, i)
            if not o:
                break
            j = _fin(m, o.start(), o.group(1))
            if j < 0:
                break
            if _montre(m[o.start():j]):
                # après une phrase ; avant une liste, un tableau ou une figure, pour ne jamais séparer ceux-ci de leur
                # « Comment lire » (audit du 3 décembre 2026)
                k = j if o.group(1) == "p" else o.start()
                m = m[:k] + html() + m[k:]
                break
            i = j
        out.append(m)
    return "".join(out)
