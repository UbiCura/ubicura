"""Pages par domaine (présentation du 30 octobre 2026, maquette a-sante-mentale validée).

Au centre, l'offre de soins, en deux pages qui ne s'additionnent jamais : santé mentale et santé. Chacune est faite de
questions, chaque question reprend la section du rapport national qui y répond, déjà vérifiée : le résultat d'abord, la
figure avec ses variantes par profession (« Faire varier »), le lien qui la règle dans Explorer ou l'atlas, le « Comment
lire », puis les chiffres détaillés et la méthode repliés. Aucun chiffre n'est calculé ici, tout est relu dans les
rapports de la version (rapport_sante_mentale.md, rapport_sante.md) et leurs figures (graphiques/).

Autour, une page pour chacun des domaines : pourquoi il compte pour l'accès aux soins, la répartition des
territoires pour ses indicateurs phares (une figure, une variante par indicateur, comme les fiches des indicateurs), la
question préparée de l'atelier « Croiser », tous ses indicateurs avec leur fiche et les bases à venir.
"""
import re
from pathlib import Path

from . import domaines as D
from .fiche_indicateur import NOMS, de, repartition
from .typographie import insecables  # espaces insécables du français, comme les autres pages (10 novembre 2026)

# questions du centre : titre de la question, intertitre du rapport, figures reprises de la section, autre page utile,
# lus dans la table unique des questions (pipeline/questions.py, « un seul lieu par question », 26 novembre 2026), que
# lisent aussi Offre de soins, l'accueil, les thèmes, la recherche et Explorer
from . import questions as QQ

QUESTIONS = {cle: [(QQ.sans_coupure(q["titre"]), q["intertitre"], q["figures"], q["autre"]) for q in L] for cle, L in QQ.FAMILLES.items()}
PAGES_CENTRE = {"sm": ("sante-mentale", "Santé mentale", "rapport_sante_mentale.md", "sante-mentale",
                       "Psychologues, psychiatres et structures de soins psychiques, rapportés aux habitants et croisés avec leur profil. Les professions de santé générale sont sur la page Santé, jamais additionnées à celles-ci."),
                "sante": ("sante", "Santé", "rapport_sante.md", "sante",
                          "Médecins, autres professions de santé et structures de soins, rapportés aux habitants et croisés avec leur profil. Les professions de santé mentale ont leur propre page, jamais additionnées à celles-ci.")}


def sections(md: str) -> dict[str, list[str]]:
    """Lignes de chaque section du rapport, de son intertitre au suivant, quel que soit son niveau."""
    out, titre, lignes = {}, None, []
    for l in md.split("\n"):
        if l.startswith("#"):
            if titre and titre not in out:
                out[titre] = lignes
            titre, lignes = l.lstrip("#").strip(), []
        else:
            lignes.append(l)
    if titre and titre not in out:
        out[titre] = lignes
    return out


def decouper_savoir(bloc: str) -> list[str]:
    """Un « À savoir » qui mêle plusieurs sujets devient un encadré par sujet, Mayotte à part, les sources en note
    (audit de contrôle du 30 octobre 2026, F10)."""
    import re as _re
    texte = bloc.replace("**À savoir.**", "").strip()
    phrases = [x.strip() for x in _re.split(r"(?<=[.])\s+(?=[A-ZÀÂÉÈÊÎÔÛÇ0-9])", texte) if x.strip()]
    # les phrases de la limite Mayotte restent ensemble, même celles qui ne disent pas « Mayotte » (« Le recensement
    # exhaustif mené fin 2025 en compte 323 153… » passait seul dans l'autre encadré), et les sources ne paraissent qu'en
    # note (relecture indépendante du 11 novembre 2026, 2.1)
    from . import config as _config
    lim = (_config.LIMITES.get("mayotte") or {}).get("texte") or ""
    de_mayotte = {x.strip() for x in _re.split(r"(?<=[.])\s+(?=[A-ZÀÂÉÈÊÎÔÛÇ0-9])", lim) if x.strip()}
    sources = [x for x in phrases if x.startswith("Sources")]
    mayotte = [x for x in phrases if x not in sources and ("Mayotte" in x or x in de_mayotte)]
    reste = [x for x in phrases if x not in mayotte and x not in sources]
    out = []
    if reste:
        out.append("**À savoir.** " + " ".join(reste))
    if mayotte:
        out.append("**À savoir, Mayotte.** " + " ".join(mayotte))
    if sources:
        out.append('<div class="sources-note" markdown="1">\n\n' + " ".join(sources) + "\n\n</div>")
    return out or [bloc]


# ligne posée par le rapport devant un paragraphe à garder visible sur la page de domaine (rapport.visible)
MARQUE_VISIBLE = "<!--VISIBLE-->"
# ligne posée par le rapport devant la phrase de tête d'une section qui s'ouvre sur un tableau (rapport.MARQUE_TETE) :
# la phrase devient le résultat, le tableau qui la suit reste visible sous elle (lisibilité, point 3, 13 décembre 2026)
MARQUE_TETE = "<!--TETE-->"
# « Comment lire. », ou « Comment lire le tableau. » quand une section explique plusieurs éléments, chacun sous le sien
# (lisibilité, point 3, validée le 13 décembre 2026)
RX_LIRE = re.compile(r"\*\*Comment lire[^*]*\.\*\*")
RX_LIRE_HTML = re.compile(r"<p><strong>(Comment lire [^<]*\.)</strong>")


def morceaux(lignes: list[str], figures: list[str]) -> dict:
    """Le résultat (premier paragraphe), les figures retenues, le lien « Faire varier », le « Comment lire » et le reste,
    replié sous la figure. Les « À savoir » restent visibles, ce sont les limites. Les autres figures de la section ne
    sont pas reprises, le rapport les garde."""
    blocs, cur = [], []
    for l in lignes + [""]:
        if l.strip() == "" and cur and not (cur[0].startswith("<details") and not any(x.startswith("</details") for x in cur)):
            blocs.append("\n".join(cur))
            cur = []
        elif l.strip() or cur:
            cur.append(l)
    resultat, varier, lire, savoir, reste, vu_figure, tableau, tete = None, [], None, [], [], False, None, False
    # chaque « Comment lire » sous ce qu'il explique (lisibilité, point 3, et question des jeunes, validées le
    # 13 décembre 2026) : sous la figure retenue ou le tableau de tête qui le précède ; le paragraphe qui suit une
    # ligne <!--VISIBLE--> reste visible, sous les figures, au lieu d'aller dans les chiffres repliés
    lires, sous, visibles, dernier, marque = [], {}, [], None, False
    for b in blocs:
        b0 = b.lstrip()
        if b0.strip() == MARQUE_VISIBLE:
            marque = True
            continue
        if marque:
            visibles.append(b0)
            marque = False
            continue
        m = re.match(r"<!--GRAPHIQUE (\S+)-->", b0)
        if m:
            vu_figure = True
            dernier = m.group(1) if m.group(1) in figures else None
            continue
        # une section qui s'ouvre sur un tableau (effectifs des professions) le garde comme résultat ; précédé de sa
        # phrase de tête (lisibilité, point 3, 13 décembre 2026), il reste visible sous elle, avec sa lecture
        if b0.strip() == MARQUE_TETE:
            tete = True
            continue
        if resultat is None and not vu_figure and b0.startswith("|"):
            resultat = b0
            dernier = "<tableau>"
            continue
        if tete and resultat is not None and tableau is None and not vu_figure and b0.startswith("|"):
            tableau = b0
            dernier = "<tableau>"
            continue
        if "faire-varier" in b0:
            varier.append(b0)
        elif RX_LIRE.match(b0):
            lires.append(b0)
            if dernier and dernier not in sous:
                sous[dernier] = b0
            lire = lire or b0
        elif b0.startswith("**À savoir.**"):
            savoir.append(b0)
        elif resultat is None and not b0.startswith(("<", "|", "!", "*", "-")):
            resultat = b0
        else:
            reste.append(b0)
    retenues = [f for f in figures if any(f"GRAPHIQUE {f}-->" in x for x in lignes)]
    m = {"resultat": resultat or "", "figures": retenues, "varier": varier, "lire": lire, "tableau": tableau,
         "savoir": [x for b in savoir for x in decouper_savoir(b)], "reste": reste, "visibles": visibles}
    # plusieurs « Comment lire » : la tête de la question les place chacun sous son élément, aucun n'est replié
    if len(lires) > 1 or visibles or tableau:
        haut = [m["resultat"]] + ([tableau] if tableau else []) + ([sous["<tableau>"]] if "<tableau>" in sous else [])
        for f in retenues:
            haut += [f"<!--GRAPHIQUE {f}-->"] + ([sous[f]] if f in sous else [])
        haut += varier + [x for x in lires if x not in sous.values()] + visibles + m["savoir"]
        m["haut"] = haut
    return m


def liens_du_domaine(L: dict, dom: str) -> dict:
    """Liens des indicateurs d'un domaine avec les professions, par intercommunalité à densité de population égale,
    ou par département quand l'indicateur n'existe pas par intercommunalité, selon la règle unique du lien."""
    from .regle_lien import est_lien
    lignes = [l for l in L["lignes"] if l["dom"] == dom]
    sortie, testes, niveaux = [], 0, set()
    for l in lignes:
        for niv in ("epci", "dep"):
            cases = [(c, L["cases"][niv].get(f"{c['id']}|{l['id']}")) for fam in ("sm", "sante") for c in L["colonnes"][fam]]
            cases = [(c, x) for c, x in cases if x]
            if not cases:
                continue
            testes += 1
            niveaux.add(niv)
            ok = sorted([(c, x) for c, x in cases if est_lien(x[4], x[7])], key=lambda cx: -abs(cx[1][4]))
            if ok:
                sortie.append({"l": l, "niv": niv, "liens": [{"lab": c["lab"], "court": c.get("court") or c["lab"], "r": x[4]} for c, x in ok[:6]],
                               "n": len(ok)})
            break
    sortie.sort(key=lambda o: -abs(o["liens"][0]["r"]))
    # le niveau dit dans la phrase est celui des tests réellement faits : la page Recours disait « par
    # intercommunalité » alors qu'aucun de ses indicateurs n'y est publié (relecture du 28 novembre 2026)
    par = {frozenset({"epci"}): "Par intercommunalité",
           frozenset({"dep"}): "Par département",
           frozenset({"epci", "dep"}): "Par intercommunalité, ou par département pour ceux qui ne sont pas publiés "
                                       "par intercommunalité,"}.get(frozenset(niveaux), "")
    # la ligne des numéros d'aide sous la liste, si un indicateur du suicide y figure (audit du 2 décembre 2026)
    from . import aide
    return {"lignes": sortie, "testes": testes, "fort": sortie[0] if sortie else None, "par": par,
            "aide": any(aide.de_la_famille(o["l"].get("id")) for o in sortie)}


def carte_un_ecran(html: str) -> str:
    """La carte des départements de la question 1 (carte_dep_sm, carte_dep_sante) dans un écran, sa légende à côté en
    texte courant sur ordinateur, dessous au téléphone (lisibilité, point 4, validée le 13 décembre 2026). Le dessin
    n'est pas changé : la carte montrée s'arrête au-dessus de sa légende dessinée, reprise en HTML, mot pour mot et
    couleur pour couleur ; la figure entière, légende comprise, reste dans un modèle (template.export-figure) que « Citer
    et exporter » exporte en PNG et en SVG (gabarits/figures.js). Les autres pages qui reprennent cette carte (accueil,
    rapports) gardent le dessin entier."""
    def une(m):
        fig = m.group(0)
        if "avec-cle" in fig:
            return fig
        sv = re.search(r"<svg\b.*?</svg>", fig, flags=re.S)
        vb = sv and re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', sv.group(0))
        if not vb:
            return fig
        svg = sv.group(0)
        cases = [(float(y), c) for y, c in re.findall(r'<rect x="8" y="([\d.]+)" width="14" height="12" fill="([^"]+)"', svg)]
        if len(cases) < 3:
            return fig
        textes = [(float(y), re.sub(r"<[^>]+>", "", t)) for y, t in
                  re.findall(r'<text x="28" y="([\d.]+)"[^>]*>(.*?)</text>', svg, flags=re.S)]

        def lab(y):
            return next((t for yy, t in textes if abs(yy - y) < 12), "")
        y0 = min(y for y, _c in cases)
        lignes = [f'<li><i style="background:{c}"></i>{lab(y + 10)}</li>' for y, c in cases]
        # le signal « ! » de la légende (sous le premier carré), pas celui posé sur le territoire
        for cy in re.findall(r'<circle cx="[\d.]+" cy="([\d.]+)" r="5.5"', svg):
            if float(cy) > y0:
                lignes.append(f'<li class="signal"><i aria-hidden="true">!</i>{lab(float(cy) + 4)}</li>')
        cle = '<div class="cle-carte cle-domaine"><ul class="classes-carte">' + "".join(lignes) + "</ul></div>"
        ecran = svg.replace(vb.group(0), f'viewBox="0 0 {vb.group(1)} {y0 - 4:g}" preserveAspectRatio="xMidYMin meet"', 1)
        corps = (f'<div class="fig-seule">{ecran}</div>{cle}<template class="export-figure">{svg}</template>')
        fig = fig.replace(svg, corps, 1)
        return fig.replace('<figure class="graphique', '<figure class="graphique avec-cle carte-domaine', 1)
    return re.sub(r'<figure class="graphique[^"]*"[^>]*data-donnees-nom="effectifs_dep_all\.csv"[^>]*>.*?</figure>', une,
                  html, flags=re.S)


def _rendre(md_html, texte: str, graphiques: Path, donnees: dict, aide: bool = True) -> str:
    """Markdown du rapport en HTML, figures comprises, chaque tableau dans un cadre qui défile sur téléphone."""
    html = md_html(texte, graphiques, donnees=donnees)[1]
    html = re.sub(r"(<table.*?</table>)", r'<div class="defile">\1</div>', html, flags=re.S)
    # « Comment lire le tableau. » en encadré, comme « Comment lire. » (site.md_html ne connaît que ce dernier)
    html = RX_LIRE_HTML.sub(r'<p class="comment-lire"><strong>\1</strong>', html)
    html = carte_un_ecran(html)
    # la ligne des numéros d'aide après le premier bloc qui montre un chiffre du suicide (2 décembre 2026, pipeline/aide.py)
    from . import aide as AIDE
    return AIDE.poser_dans_rapport(html) if aide else html


def construire(env, commun: dict, A: dict, sd: dict, dernier: Path, site: Path, registre: Path, doi: str | None,
               fiches: dict) -> list[Path]:
    from .site import _ancre, md_html
    dossier = site / "domaine"
    dossier.mkdir(parents=True, exist_ok=True)
    graphiques = dernier / "graphiques"
    donnees = {"prefixe": f"../donnees/{dernier.name}/", "dossier": dernier}
    pages = []
    # catalogue publié, lu une fois : compteurs de la page Santé mentale et quatrième porte de l'Offre de soins
    # (portes d'entrée, étape 5, maquette du 13 novembre 2026), les mêmes que la page Indicateurs
    from collections import Counter
    from .page_indicateurs import donnees as catalogue_page
    CAT = catalogue_page(sd, dernier, A, fiches)
    n_ind_sm = sum("Santé mentale" in e["themes"] for e in CAT)
    par_famille, par_parties = {}, {}
    for cle, (nom_page, titre, rapport, page_rapport, chapeau) in PAGES_CENTRE.items():
        f = dernier / rapport
        if not f.exists():
            continue
        secs = sections(f.read_text(encoding="utf-8"))
        qs = []
        for k, (question, intertitre, figs, autre) in enumerate(QUESTIONS[cle]):
            # un intertitre renommé se retrouve aussi sous son ancien nom, dans un rapport écrit avant (27 novembre 2026)
            intertitre = next((x for x in (intertitre, *QQ.INTERTITRES_ANCIENS.get(intertitre, ())) if x in secs), None)
            if intertitre is None:
                continue
            m = morceaux(secs[intertitre], figs)
            haut = "\n\n".join(m.get("haut") or ([m["resultat"]] + [f"<!--GRAPHIQUE {x}-->" for x in m["figures"]]
                                                   + m["varier"] + ([m["lire"]] if m["lire"] else []) + m["savoir"]))
            html = _rendre(md_html, haut, graphiques, donnees)
            # une seule ligne d'aide par question : la preuve repliée n'en reçoit que si le haut n'en a pas
            preuve = (_rendre(md_html, "\n\n".join(m["reste"]), graphiques, donnees, aide='class="aide-numeros"' not in html)
                      if m["reste"] else "")
            # la réponse seule, rendue comme en tête de la page (ligne d'aide comprise), pour la table de l'Offre de
            # soins ; une section qui s'ouvre sur un tableau n'en a pas (questions.REPONSE_TABLEAU la décrit)
            res = m["resultat"]
            reponse = _rendre(md_html, res, graphiques, donnees) if res and not res.lstrip().startswith("|") else None
            # liens du rapport ramenés à la place de la page (figures titrées sans numéro, 1er novembre 2026)
            html, preuve, reponse = (h.replace('href="../../', 'href="../') if h else h for h in (html, preuve, reponse))
            # pronom inversé jamais séparé de son verbe en fin de ligne (« trouve-t-on », « exercent-ils »), par un gluon
            # invisible après chaque trait d'union (contre-audit du 6 novembre 2026)
            question = re.sub(r"-(?!⁠)(?=(?:t-)?(?:ils?|elles?|on)\b|t-)", "-⁠", question)
            # renvoi vers l'outil où la question se règle (table unique des questions, 26 novembre 2026), quand la
            # section du rapport n'a pas déjà son lien « Faire varier cette figure » vers Explorer
            # volets sous la question (questions.FAMILLES, « suites »), chacun avec son titre, son résultat, ses figures,
            # son « Comment lire », ses limites et ses chiffres repliés
            suites = []
            for (s_inter, s_figs, s_id) in QQ.FAMILLES[cle][k].get("suites", []):
                if s_inter not in secs:
                    continue
                ms = morceaux(secs[s_inter], s_figs)
                s_haut = "\n\n".join(ms.get("haut") or ([ms["resultat"]] + [f"<!--GRAPHIQUE {x}-->" for x in ms["figures"]]
                                                         + ([ms["lire"]] if ms["lire"] else []) + ms["savoir"]))
                s_html = _rendre(md_html, s_haut, graphiques, donnees, aide=False)
                s_preuve = _rendre(md_html, "\n\n".join(ms["reste"]), graphiques, donnees, aide=False) if ms["reste"] else ""
                suites.append({"id": s_id, "titre": s_inter, "html": s_html.replace('href="../../', 'href="../'),
                               "preuve": s_preuve.replace('href="../../', 'href="../')})
            rg = QQ.reglage(QQ.FAMILLES[cle][k], cle)
            regler = rg if rg and rg[1] == "Explorer" and "explorer.html" not in html else None
            qs.append({"k": k, "id": QQ.ancre(cle, k), "question": question, "html": html, "preuve": preuve, "autre": autre,
                       "suites": suites,
                       "reponse": reponse,
                       "regler": regler, "reglage": rg, "titre": QQ.FAMILLES[cle][k]["titre"],
                       "section": f"../rapports/{dernier.name}/{page_rapport}.html#{_ancre(intertitre, '-')}"})
        par_famille[cle] = qs
        # parties numérotées (lisibilité, point 2, validée le 13 décembre 2026, questions.PARTIES) : chaque question
        # dans sa partie, dans l'ordre de la partie ; une question qu'aucune partie ne nomme va dans la dernière, pour
        # que rien ne se perde (un test vérifie que les parties couvrent toutes les questions)
        par_k = {q["k"]: q for q in qs}
        parts = [dict(p, questions=[par_k[i] for i in p["indices"] if i in par_k]) for p in QQ.parties(cle)]
        parts = [p for p in parts if p["questions"]]
        places = {q["k"] for p in parts for q in p["questions"]}
        if parts:
            parts[-1]["questions"] += [q for q in qs if q["k"] not in places]
        par_parties[cle] = parts
        # bases à venir de l'offre (et du recours pour la santé mentale), rangées selon qu'elles parlent de santé mentale
        sm_mot = re.compile(r"psy|mentale|secteur|suicid|addict", re.I)
        venir = [n for d, ns in D.bases_a_venir(registre).items() for n in ns
                 if (d == "offre" or (cle == "sm" and d == "recours")) and bool(sm_mot.search(n)) == (cle == "sm")]
        cit = f"{commun['citation_auteur']} ({commun['annee_version']}). {titre}, questions et figures. Ubi Cura, version du {commun['date_longue']}" + (f", doi:{doi}" if doi else "")
        html = env.get_template("page_domaine.html").render(dict(
            commun, racine="../", page="offre_famille", titre=titre, classe_main="domaine", centre=True, cle=cle, chapeau=chapeau,
            questions=qs, parties=parts, venir=venir, citation=cit, rapport=f"../rapports/{dernier.name}/{page_rapport}.html",
            n_ind_sm=n_ind_sm if cle == "sm" else None,
            description=f"{titre}, les questions principales, chacune avec son résultat, sa figure et sa méthode."))
        (dossier / f"{nom_page}.html").write_text(insecables(html), encoding="utf-8")
        pages.append(dossier / f"{nom_page}.html")

    # l'entrée « Offre de soins », qui mène aux deux familles sans jamais les additionner (audit de contrôle du
    # 30 octobre 2026, point I3)
    centre = next(d for d in D.DOMAINES if d.get("centre"))
    # quatrième porte, les indicateurs de l'offre dans le catalogue (portes d'entrée, étape 5, maquette du 13 novembre
    # 2026) : le nombre et le détail par sous-thème sont lus dans le catalogue publié, le même que la page Indicateurs
    # dans l'ordre des sous-thèmes de la page Domaines, celui du catalogue (page_indicateurs.donnees)
    E = [e for e in CAT if e["domaine"] == centre["nom"]]
    detail = ", ".join(f"{s[0].lower() + s[1:]} ({n})" for s, n in Counter(e["sous"] for e in E).items())
    porte_cat = {"n": len(E), "detail": (detail[:1].upper() + detail[1:]).replace("'", "’"), "dom": centre["nom"]}
    # table des questions des deux familles, chacune vers sa section, avec l'outil où elle se règle, et les questions
    # d'Explorer seulement (structure du site validée le 26 novembre 2026, planche_1_offre_de_soins)
    intro = {"sm": "Psychologues, psychiatres, psychothérapeutes, CMP, CATTP, hôpitaux de jour et structures "
                   "d’addictologie. {n} questions en {p} parties, chacune avec sa figure, sa lecture, sa méthode et la "
                   "section du rapport.",
             "sante": "Médecins généralistes et spécialistes, infirmiers, autres professions de santé, urgences, "
                      "maternités, maisons et centres de santé. {n} questions en {p} parties, sur le même modèle."}

    def ligne(q):
        return {"id": q["id"], "titre": QQ.sans_coupure(q["titre"]), "reglage": q["reglage"], "reponse": q["reponse"]}
    # la table reprend les parties des deux pages, chaque intertitre menant à sa partie (lisibilité, point 2)
    familles = [{"cle": cle, "titre": PAGES_CENTRE[cle][1], "page": f"{PAGES_CENTRE[cle][0]}.html",
                 "intro": intro[cle].format(n=len(qs), p=D.en_mots(len(par_parties[cle]))),
                 "questions": [ligne(q) for q in qs],
                 "parties": [dict(p, questions=[ligne(q) for q in p["questions"]]) for p in par_parties[cle]]}
                for cle, qs in par_famille.items() if qs]
    seules = [{"id": qid, "titre": QQ.EXPLORER[qid]} for qid in QQ.EXPLORER_SEULEMENT]
    from .portail import chiffres_nationaux
    html = env.get_template("page_domaine.html").render(dict(
        commun, racine="../", page="offre", titre=centre["nom"], classe_main="domaine", centre=False, porte=True,
        porte_cat=porte_cat, d=centre, chapeau=centre["pourquoi"], citation=None, familles=familles, seules=seules,
        reponse_tableau=QQ.REPONSE_TABLEAU,
        nationaux=chiffres_nationaux(sd, dernier),
        description="L'offre de soins, en santé mentale et en santé, au centre des domaines du site."))
    (dossier / "offre-de-soins.html").write_text(insecables(html), encoding="utf-8")
    pages.append(dossier / "offre-de-soins.html")

    # matrice des liens, une fois pour les sept domaines
    from .cartes_presentation import choroplethe
    from .liens import donnees as donnees_liens
    Lm = donnees_liens(sd, dernier, dernier.name, doi, fiches)

    # les sept domaines autour de l'offre
    inds = {e["id"]: e for e in A["ind"]}
    venir = D.bases_a_venir(registre)
    from .portail import catalogue
    cat = catalogue(sd)
    # repère calculé une seule fois (affichage.Affichage), le même que la fiche, Comparer et l'atlas : ensemble des
    # territoires pondéré par la population, ou territoire médian selon l'indicateur (audit du 6 novembre 2026, une
    # moyenne simple des territoires s'écrivait ici « repère » et différait des autres pages)
    from . import affichage as AF
    T = AF.Affichage(sd, dernier)
    for d in D.DOMAINES:
        if d.get("centre"):
            continue
        variantes = []
        for pid in d.get("phares", []):
            e = inds.get(pid)
            if not e or not e["niv"]:
                continue
            # un domaine peut fixer son niveau (Violences et victimes : le département, maquette du 18 décembre 2026)
            lv = d.get("niveau") if d.get("niveau") in e["niv"] else \
                "epci" if "epci" in e["niv"] else "dep" if "dep" in e["niv"] else "reg"
            S = T.serie(pid, lv)
            if S is None or S.ref is None:
                continue
            # quartiles sur les territoires qui ont une position : Mayotte, hors des positions des victimes, n'y compte pas
            r = repartition([v if p is not None else None for v, p in zip(S.v, S.pos)], S.ref, NOMS[lv][1],
                            e.get("u") or "", S.genre)
            svg = r["svg"].replace("<svg ", f'<svg data-variante="{e["lab"]}" ', 1)
            variantes.append({"svg": svg, "lab": e["lab"], "u": e.get("u") or "", "nom": NOMS[lv][1], "de": de(NOMS[lv][1]),
                              "q1": r["q1"], "q3": r["q3"], "rep": S.ref, "rep_lib": S.ref_lib(), "genre": S.genre,
                              "fiche": fiches.get(pid), "src": e.get("src"), "an": e.get("an")})
        mes = [i for i in cat if i["domaine"] == d["id"]]
        for i in mes:
            i["fiche"] = fiches.get(i["id"], "")
        # gabarit commun (audit de contrôle du 30 octobre 2026, point I4) : phrase de réponse et bloc « Ce domaine et
        # l'offre de soins » tirés de la matrice des liens, carte d'un indicateur phare, indicateurs, bases à venir
        liens_dom = liens_du_domaine(Lm, d["id"])
        carte, carte_ind = None, None
        for pid in d.get("phares", []):
            e = inds.get(pid)
            if e and "dep" in e["niv"]:
                carte = choroplethe(A, "dep", pid, e["lab"], e.get("u") or "", T=T)
                carte_ind = {"lab": e["lab"], "u": e.get("u") or "", "fiche": fiches.get(pid), "id": pid, "an": e.get("an")}
                break
        # domaine sensible (victimes de violences, 18 décembre 2026) : limites et source sous la carte, ligne d'aide des
        # violences, aucun rapprochement d'office avec l'offre de soins
        textes_dom = None
        if d.get("sensible") and d["id"] == "violences":
            from . import victimes
            Lv = victimes.lire(dernier)
            textes_dom = victimes.textes(Lv) if Lv else None
        cit = f"{commun['citation_auteur']} ({commun['annee_version']}). {d['nom']}. Ubi Cura, version du {commun['date_longue']}" + (f", doi:{doi}" if doi else "")
        html = env.get_template("page_domaine.html").render(dict(
            commun, racine="../", page="domaine", titre=d["nom"], classe_main="domaine", centre=False, d=d,
            chapeau=d["pourquoi"], variantes=variantes, croiser=d.get("croiser"), liens_dom=liens_dom, carte=carte,
            carte_ind=carte_ind, n_ind=len(mes), textes_dom=textes_dom,
            par_sous=[(so, [i for i in mes if i["sous"] == so]) for so in d["sous"]], venir=venir.get(d["id"], []),
            citation=cit, description=f"{d['nom']}, ses indicateurs autour de l'offre de soins, leur répartition et les bases à venir.",
            # domaine sans contenu : la page reste à son adresse, hors du plan du site et des moteurs (2 décembre 2026)
            noindex=not mes))
        (dossier / f"{d['id']}.html").write_text(insecables(html), encoding="utf-8")
        pages.append(dossier / f"{d['id']}.html")
    return pages


def construire_themes(env, commun: dict, sd: dict, dernier: Path, site: Path, A: dict, fiches: dict,
                      doi: str | None) -> list[Path]:
    """Pages des thèmes transversaux (navigation, étape 2, validée le 8 novembre 2026) : les indicateurs du
    thème, rangés par domaine, et ses questions, reprises des pages santé mentale et santé avec la même figure, le même
    « Comment lire » et le même renvoi au rapport (pages_domaine.QUESTIONS). Les étiquettes viennent du catalogue unique
    (pipeline/themes_indicateurs.csv), si bien qu'une base ajoutée prend place d'elle-même."""
    from . import themes as TH
    from .page_indicateurs import donnees as catalogue_page
    from .site import _ancre, md_html
    C = catalogue_page(sd, dernier, A, fiches)
    dossier = site / "theme"
    dossier.mkdir(parents=True, exist_ok=True)
    graphiques = dernier / "graphiques"
    donnees = {"prefixe": f"../donnees/{dernier.name}/", "dossier": dernier}
    textes = {}
    for cle, (nom_page, titre, rapport, page_rapport, chapeau) in PAGES_CENTRE.items():
        f = dernier / rapport
        if f.exists():
            textes[cle] = (sections(f.read_text(encoding="utf-8")), page_rapport)
    pages = []
    for th in TH.THEMES:
        if th.get("a_venir") or th.get("page"):
            continue
        E = [x for x in C if th["nom"] in x["themes"]]
        groupes = []
        # un groupe par domaine, sous le nom du domaine, dans l'ordre des domaines : autant de groupes que de domaines
        # annoncés (audit indépendant du 8 novembre 2026, « 4 domaines » pour trois groupes aux noms différents)
        for d in D.DOMAINES:
            L = [x for x in E if x["domaine_id"] == d["id"]]
            if L:
                groupes.append({"titre": d["nom"], "indicateurs": L})
        # un thème tout entier dans un seul domaine se range par sous-thème (Victimologie, maquette du 18 décembre 2026 :
        # « Violences enregistrées », « Aide aux victimes »)
        if len(groupes) == 1 and th.get("questions_victimes"):
            d = D.PAR_ID[E[0]["domaine_id"]]
            groupes = [{"titre": so, "indicateurs": [x for x in E if x["sous"] == so]}
                       for so in D.sous_themes(d, [{"sous": x["sous"], "domaine": d["id"]} for x in E])
                       if any(x["sous"] == so for x in E)]
        qs = []
        for k, (cle, intertitre, question) in enumerate(th.get("questions", [])):
            if cle not in textes or intertitre not in textes[cle][0]:
                continue
            secs, page_rapport = textes[cle]
            figs = next((q[2] for q in QUESTIONS[cle] if q[1] == intertitre), [])
            m = morceaux(secs[intertitre], figs)
            haut = "\n\n".join(m.get("haut") or ([m["resultat"]] + [f"<!--GRAPHIQUE {x}-->" for x in m["figures"]]
                                                   + m["varier"] + ([m["lire"]] if m["lire"] else []) + m["savoir"]))
            html = _rendre(md_html, haut, graphiques, donnees).replace('href="../../', 'href="../')
            question = re.sub(r"-(?!\u2060)(?=(?:t-)?(?:ils?|elles?|on)|t-)", "-\u2060", question)
            qs.append({"id": f"q{k + 1}", "question": question, "html": html,
                       "section": f"../rapports/{dernier.name}/{page_rapport}.html#{_ancre(intertitre, '-')}"})
        # questions fabriquées depuis les fichiers de la version (victimes enregistrées et lieux d'aide, maquette validée
        # le 18 décembre 2026) : sans section de rapport, la figure et ses limites sont sur la page
        if th.get("questions_victimes"):
            from . import victimes
            qs += victimes.questions(dernier)
        cit = (f"{commun['citation_auteur']} ({commun['annee_version']}). {th['nom']}, indicateurs et questions. Ubi Cura, "
               f"version du {commun['date_longue']}" + (f", doi:{doi}" if doi else ""))
        html = env.get_template("page_theme.html").render(dict(
            commun, racine="../", page="theme", titre=th["nom"], classe_main="domaine theme", th=th, groupes=groupes,
            n=len(E), n_domaines=len({x["domaine_id"] for x in E}), questions=qs, citation=cit,
            description=f"{th['nom']} : les indicateurs de plusieurs domaines réunis autour d’une même question, et leurs figures."))
        nom = TH.slug(th["id"]) + ".html"
        (dossier / nom).write_text(insecables(html), encoding="utf-8")
        pages.append(dossier / nom)
    return pages

