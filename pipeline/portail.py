"""Accueil, page du modèle des domaines, données de la recherche et du glossaire (présentation du 30 octobre 2026).

L'accueil part de la recherche d'un territoire (commune, code postal, intercommunalité, département, région) ou d'un
indicateur, puis la santé mentale, les domaines autour de l'offre (ceux qui ont une base) et les derniers ajouts. Chaque chiffre est relu
dans les résultats de la version, aucun n'est écrit à la main.
"""
import csv
import json
import shutil
from pathlib import Path

from . import config, domaines as D
from . import questions as QQ
from . import themes as TH
from .fiche_territoire import FINE, annee_source, nombre

NIVEAUX = ("reg", "dep", "epci")


def _lire(f: Path) -> list[dict]:
    if not f.exists():
        return []
    with f.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def _nb(s):
    return float(str(s).replace(",", ".")) if s not in (None, "") else None


def catalogue(site_data: dict) -> list[dict]:
    """Indicateurs du site, professions comprises, avec leur domaine, leur sous-thème et leur drapeau santé mentale."""
    from .atelier import profession_croisable
    sortie = []
    for p in site_data.get("professions", []):
        # une profession présente dans moins de 10 territoires à chaque niveau n'entre ni dans Croiser ni dans le
        # compte des indicateurs (même règle, atelier.profession_croisable)
        if site_data.get("niveaux") and not profession_croisable(site_data, p["id"]):
            continue
        ind = {"id": "prof:" + p["id"], "label": p.get("libelle") or p["id"], "famille": p.get("famille", "")}
        dom, sous = D.classer(ind)
        sortie.append({**ind, "domaine": dom, "sous": sous, "sm": D.sante_mentale(ind)})
    for c in site_data.get("contexte", []):
        dom, sous = D.classer(c)
        sortie.append({"id": c["id"], "label": c.get("label"), "famille": c.get("famille", ""), "unite": c.get("unite"),
                       "domaine": dom, "sous": sous, "sm": D.sante_mentale(c), "source": c.get("source")})
    return sortie


def recherche(site_data: dict, dernier: Path, brut: Path, fiches: dict | None = None) -> dict:
    """Données de la recherche : territoires, communes (avec leur intercommunalité) et indicateurs, chacun avec le
    chemin de sa fiche quand elle existe (fiches, identifiant du catalogue vers le nom de la page)."""
    niv = site_data["niveaux"]
    noms_dep = {u["c"]: u["nm"] for u in niv["dep"]["units"]}
    terr = {lv: [[u["c"], u["nm"], u["pop"], noms_dep.get(u.get("p"), u.get("p", "")) if lv == "epci" else u.get("p", "")]
                 for u in niv[lv]["units"]] for lv in NIVEAUX}
    epci_de = {}
    for l in _lire(dernier / "accessibilite_communes.csv"):
        epci_de.setdefault(l["code"], l["epci"])
    communes, arrondissements = [], []
    ref = brut / "ref_communes.json"
    if ref.exists():
        lus = json.loads(ref.read_text(encoding="utf-8"))
        for c in lus:
            if c.get("type") != "commune-actuelle" or not epci_de.get(c["code"]):
                continue
            cps = c.get("codesPostaux") or []
            communes.append([c["code"], c["nom"], " ".join(cps), int(c.get("population") or 0), epci_de[c["code"]]])
        # les 45 arrondissements municipaux de Paris, Lyon et Marseille (type « arrondissement-municipal » du
        # référentiel, avec le code de leur commune) : « Paris 15e » ou « psychiatres Lyon 3e » ne trouvaient rien
        # (contre-audit de la recherche, 8 novembre 2026). Ils mènent à la fiche de leur commune, comme elle : [code, nom,
        # codes postaux, habitants, intercommunalité de la commune, code de la commune]. À part des communes, pour que
        # la recherche de l'accueil (recherche.js) reste telle quelle.
        for c in lus:
            if c.get("type") == "arrondissement-municipal" and epci_de.get(c.get("commune")):
                arrondissements.append([c["code"], c["nom"], " ".join(c.get("codesPostaux") or []),
                                        int(c.get("population") or 0), epci_de[c["commune"]], c["commune"]])
    inds = [[i["id"], i["label"], D.PAR_ID[i["domaine"]]["nom"], i["domaine"], (fiches or {}).get(i["id"], "")]
            for i in catalogue(site_data) if i.get("label")]
    return {"territoires": terr, "communes": communes, "arrondissements": arrondissements, "indicateurs": inds}


def catalogue_recherche(site: Path) -> list[dict]:
    """Le catalogue publié du site (presentation/catalogue.json), avec le domaine de chaque indicateur."""
    cat = json.loads((site / "presentation" / "catalogue.json").read_text(encoding="utf-8"))
    return [{"domaine": i.get("domaine_id")} for i in cat]


def pages_recherche(site: Path) -> list[list[str]]:
    """Pages, outils, thèmes et questions que la recherche de l'en-tête propose (navigation, étape 2, 8 novembre 2026) :
    [titre, adresse depuis la racine, genre, précision]. Les questions d'Explorer sont lues sur sa page construite, celles
    des pages de l'offre sur pages_domaine.QUESTIONS, les thèmes sur themes.THEMES : rien n'est recopié à la main."""
    import re
    from . import pages_domaine as PD, themes as TH
    out = [["Autour d’un lieu", "zone.html", "outil", "les habitants et les structures de soins dans un rayon autour d’une commune"],
           ["Comparer des territoires", "comparer.html", "outil", "deux à quatre territoires côte à côte"],
           ["Croiser deux indicateurs", "croiser.html", "outil", "tout indicateur contre tout autre"],
           ["Explorer", "explorer.html", "outil", "les questions des rapports en figures réglables"],
           ["Atlas", "atlas.html", "outil", "la carte de chaque profession et le profil de chaque territoire"],
           ["Indicateurs", "indicateurs.html", "page", "tous les indicateurs, avec la recherche et les filtres"],
           ["Territoires", "territoires/index.html", "page", "les fiches et les rapports de chaque territoire"],
           # la liste région par région de la page Territoires (accès aux fiches et aux rapports, 15 décembre 2026)
           ["Rapports par région et par département", "territoires/index.html#toutes", "page",
            "la fiche et les deux rapports de chaque région et de chaque département"],
           ["Rapports nationaux", "rapports.html", "page", "santé mentale et santé, archivés avec leur DOI"],
           ["Télécharger les données", "methode-fichiers.html", "page", "les fichiers, leur dictionnaire et leur licence"],
           ["Sources des données", "donnees-sources.html", "page", "chaque jeu de données, son producteur et sa date"],
           ["Méthode et données", "methode.html", "page", "d’où viennent les chiffres et ce qu’ils ne disent pas"],
           # page « Étendue des données » (portes d'entrée, étape 6, 24 novembre 2026)
           ["Étendue des données", "methode-etendue.html", "page", "les indicateurs par niveau, les sources, les années et les contrôles"],
           # page « Citer et réutiliser » (maquette validée le 24 novembre 2026)
           ["Citer et réutiliser", "methode-citer.html", "page", "les citations, les DOI de chaque version, les licences et les versions archivées"]]
    # le journal, les ajouts prévus et la page de chaque domaine, que la table des mots du lecteur désigne (« nouveautés »,
    # « violences » ; étape 4 des portes d'entrée, table validée le 23 novembre 2026)
    out += [["Journal des mises à jour", "journal.html", "page", "les changements de chaque version"],
            ["À venir", "a-venir.html", "page", "les ajouts prévus"]]
    from . import domaines as D
    vides = D.vides(catalogue_recherche(site)) if (site / "presentation" / "catalogue.json").exists() else set()
    for d in D.DOMAINES:
        page = f"domaine/{'offre-de-soins' if d['id'] == 'offre' else d['id']}.html"
        if d["id"] in vides:
            continue    # domaine sans contenu, hors de la recherche jusqu'à sa première base (2 décembre 2026)
        if (site / page).exists() or not (site / "domaine").exists():
            out.append([d["nom"], page, "page", "domaine, ses indicateurs et ses questions"])
    for th in TH.THEMES:
        if not th.get("a_venir"):
            out.append([th["nom"], th.get("page") or f"theme/{TH.slug(th['id'])}.html", "thème", "indicateurs de plusieurs domaines"])
    ex = site / "explorer.html"
    if ex.exists():
        # chaque question d'Explorer, avec l'ancre de sa section ou, à défaut, celle de sa première fenêtre (« Les
        # départements modestes rattrapent-ils leur retard depuis 2016 ? », les trajectoires, n'avait pas d'ancre)
        for sec in re.findall(r"<section[^>]*class=\"question\"[\s\S]*?(?=<section[^>]*class=\"question\"|$)", ex.read_text(encoding="utf-8")):
            h2 = re.search(r"<h2[^>]*>(.*?)</h2>", sec, flags=re.S)
            ancre = re.search(r'<section[^>]*id="([^"]+)"', sec) or re.search(r'<article[^>]*id="([^"]+)"', sec)
            if h2 and ancre:
                out.append([re.sub(r"<[^>]+>", "", h2.group(1)).strip(), f"explorer.html#{ancre.group(1)}", "question",
                            "Explorer, figure réglable"])
    for cle, page in (("sm", "domaine/sante-mentale.html"), ("sante", "domaine/sante.html")):
        for k, q in enumerate(PD.QUESTIONS[cle]):
            out.append([q[0].replace("\u2060", ""), f"{page}#{QQ.ancre(cle, k)}", "question",
                        "santé mentale" if cle == "sm" else "santé"])
    return out


def glossaire(site_data: dict, sigles: Path) -> dict:
    g = {l["sigle"]: l["definition"] for l in _lire(sigles)}
    for e in (site_data.get("meta") or {}).get("glossaire", []):
        if e.get("terme") and e.get("definition"):
            g.setdefault(e["terme"], e["definition"])
    return g


def chiffres_nationaux(site_data: dict, dernier: Path) -> list[dict]:
    """Trois chiffres datés et sourcés de l'accueil, relus dans les résultats."""
    out = []
    fr = site_data.get("france", {})
    n = (fr.get("n") or {}).get("psychologue")
    if n and fr.get("pop"):
        out.append({"n": nombre(n[-1], "entier"), "texte": f"psychologues, soit {nombre(n[-1] / fr['pop'] * 1e4, 'distance')} pour 10{FINE}000 habitants.",
                    "source": "RPPS, Agence du numérique en santé"})
    d = next((l for l in _lire(dernier / "distances_lieux_france.csv") if l["type"] == "lieu_cmp_adultes"), None)
    if d:
        out.append({"n": f"{nombre(_nb(d['distance_mediane_km']), 'distance')}{FINE}km",
                    "texte": "séparent la moitié des habitants du CMP pour adultes le plus proche, à vol d'oiseau.",
                    "source": "FINESS et ROR réunis, INSEE"})
    s = next((l for l in _lire(dernier / "concordance_cmp_sae.csv") if l["niveau"] == "fr"), None)
    if s:
        an = annee_source(site_data, "SAE")
        out.append({"n": nombre(_nb(s["cmp"]), "entier"),
                    "texte": f"CMP inscrits dans les bases, pour {nombre(_nb(s['sae_cmp']), 'entier')} déclarés par les hôpitaux à la SAE{(' de ' + str(an)) if an else ''}.",
                    "source": "FINESS, ROR, SAE de la DREES"})
    return out


def deux_totaux(T) -> dict | None:
    """Phrase des deux totaux de l'accueil (structure du site validée le 26 novembre 2026, planche_5_deux_totaux) : le
    repère des fiches, l'ensemble des intercommunalités, pour les psychologues de la première tuile, calculé une seule
    fois (affichage.Affichage, le même que les fiches)."""
    from . import affichage as AF
    S = T.serie("prof:psychologue", "epci")
    if S is None or S.ref is None:
        return None
    return {"ensemble": AF.nombre(S.ref, S.genre), "lien": "indicateur/prof-psychologue.html#t-tot",
            "titre_lien": "Pourquoi plusieurs totaux, et lequel citer"}


def carte_accueil(site_data: dict, dernier: Path, T, citation: str) -> dict | None:
    """Carte des psychiatres par département, la figure de la page Santé mentale (question 1), à la place de l'atlas
    intégré (structure du site validée le 26 novembre 2026, planche_2_accueil_carte). La légende du dessin, en texte de
    8 unités, illisible au téléphone, devient une légende de page, titrée de la valeur de l'ensemble des départements ;
    son « Comment lire » reprend la page Santé mentale et la définition du repère. Rien n'est recalculé : la figure est
    celle du rapport, les classes celles de pipeline/cartes.py, le repère et l'indice de Gini ceux de la version."""
    import re
    from . import affichage as AF, cartes as CA
    from .lecture import nombre as nombre_l
    from .pages_domaine import QUESTIONS, morceaux, sections
    from .site import md_html
    graphiques = dernier / "graphiques"
    if not (graphiques / "carte_dep_sm.svg").exists():
        return None
    fig = md_html("<!--GRAPHIQUE carte_dep_sm-->", graphiques,
                  donnees={"prefixe": f"donnees/{dernier.name}/", "dossier": dernier})[1]
    # le dessin s'arrête au-dessus de sa légende (premier carré de classe, x = 8)
    ys = [int(y) for y in re.findall(r'<rect x="8" y="(\d+)" width="14" height="12"', fig)]
    if not ys:
        return None
    fig = re.sub(r'viewBox="0 0 (\d+) (\d+)"', lambda m: f'viewBox="0 0 {m.group(1)} {min(ys) - 4}"', fig, count=1)
    S = T.serie("prof:psychiatre", "dep")
    if S is None or S.ref is None:
        return None
    ens = AF.nombre(S.ref, S.genre)
    classes = [{"couleur": c, "texte": lab} for c, lab in
               zip([c for _b, c, _l in CA.CLASSES], CA.libelles_classes(hasard=True))]
    # phrase des cartes du « Comment lire » de la question 1 de la page Santé mentale, reprise telle quelle
    cartes_txt = ""
    f = dernier / "rapport_sante_mentale.md"
    if f.exists():
        q1 = QUESTIONS["sm"][0]
        m = morceaux(sections(f.read_text(encoding="utf-8")).get(q1[1], []), q1[2])
        lire = re.sub(r"\*\*[^*]+\*\*\s*", "", m["lire"] or "")
        if "Sur les cartes" in lire:
            cartes_txt = lire[lire.index("Sur les cartes"):].strip()
    gini = {r["prof"]: r["gini"] for r in site_data.get("inegalites", [])
            if r["niv"] == "epci" and r["mode"] == "all" and r["prof"] in ("psychiatre", "psychologue")}
    # typographie des pages : apostrophe courbe et espaces insécables du français (« hasard : », « ! »)
    from .typographie import texte as typo
    courbe = lambda t: typo(t.replace("'", "’"))  # noqa: E731
    classes = [dict(c, texte=courbe(c["texte"])) for c in classes]
    return {"figure": fig, "ensemble": ens, "classes": classes, "mayotte": courbe(CA.SIGNAL_MAYOTTE), "cartes": courbe(cartes_txt),
            "citation": citation,
            "gini": ({"psychiatre": nombre_l(gini["psychiatre"], 2), "psychologue": nombre_l(gini["psychologue"], 2)}
                     if len(gini) == 2 else None)}


def questions_sm_accueil() -> list[dict]:
    """Questions de santé mentale de l'accueil, chacune vers sa section publiée (un seul lieu par question, 26 novembre
    2026), titres lus dans la table unique (pipeline/questions.py), avec une étiquette claire."""
    from . import questions as QQ
    out = []
    for titre, etiquette in ((QQ.NIVEAU_DE_VIE, "niveau de vie"), (QQ.DISTANCE_SM, "distances"),
                             (QQ.SANS_L_AUTRE, "présences et absences"), (QQ.ADDICTO, "addictologie")):
        adr = QQ.section("sm", titre)
        if adr:
            out.append({"titre": QQ.sans_coupure(titre), "adresse": adr, "etiquette": etiquette})
    return out


def part_psychologue_sans_psychiatre(dernier: Path):
    """Part des habitants dans une intercommunalité où exerce un psychologue mais aucun psychiatre déclaré."""
    lignes = [l for l in _lire(dernier / "combinaisons.csv") if l["niveau"] == "epci" and l["psychologue"] == "True"
              and l["psychiatre"] == "False"]
    return sum(_nb(l["part_population"]) for l in lignes) if lignes else None


def derniers_ajouts(journal: Path, n=4) -> list[list[str]]:
    from .site import date_longue
    sortie = []
    for l in _lire(journal)[-n:][::-1]:
        # la phrase qui date une ancienne extraction du répertoire n'est pas reprise, l'accueil ne donne qu'une date du
        # RPPS, celle de la version en ligne (audit de contrôle du 30 octobre 2026, point B3)
        phrases = [x for x in l["texte"].split(". ") if "extraction du répertoire" not in x] or l["texte"].split(". ")
        texte = phrases[0].rstrip(".") + "."
        sortie.append([l["date"], date_longue(l["date"]).rsplit(" ", 1)[0], texte])
    return sortie


def contexte_accueil(commun: dict, dernier: Path, site_data: dict, site: Path, gabarits: Path, fiches: dict) -> dict:
    """Écrit les données de l'accueil A+B et rend le contexte de son gabarit (construire, et la reconstruction de
    l'accueil seul)."""
    # accueil A+B (maquette validée le 7 décembre 2026, prototypes/clarte_2026-12-06/accueil_AB.html, point 2 ter
    # de la feuille de route) : les données de ses figures (pipeline/accueil.py), son sommaire tiré du catalogue
    from . import accueil as AC, affichage as AF, regle_lien
    from .pages_domaine import QUESTIONS
    from .site import doi_cite
    AC.ecrire_carte(site_data, dernier, site, fiches)
    AC.ecrire_questions(site_data, dernier, site)
    T_acc = AF.Affichage(site_data, dernier)
    doi = doi_cite("donnees", dernier.name)
    import hashlib
    return dict(commun, racine="", page="accueil", classe_main="accueil-ab", dernier=dernier.name,
                sommaire=sommaire(AC.avec_page(AF.catalogue(site_data, dernier), fiches)), deux_totaux=deux_totaux(T_acc),
                n_dep=len(site_data["niveaux"]["dep"]["units"]), seuil_lien=regle_lien.phrase_seuil(),
                src_rpps=config.SRC_RPPS[0], n_questions_sm=len(QUESTIONS["sm"]), n_questions_sante=len(QUESTIONS["sante"]),
                # renvois vers les sections de la page Santé mentale, lus dans la table unique des questions
                ancres=ancres_accueil(),
                # la ligne « Fiches et rapports par territoire » sous le champ, liste écrite dans la page (maquette
                # validée le 15 décembre 2026, variante A)
                acces=AC.acces_territoires(site_data, dernier),
                # aucune date de l'édition suivante : son annonce est suspendue jusqu'à la fin des chantiers de
                # structure (décision du 8 décembre 2026, au moins une édition par mois sans date annoncée)
                doi=doi,
                ajouts=derniers_ajouts(config.RACINE / "contenus" / "journal_resume.csv"),
                version_accueil=hashlib.sha1((gabarits / "presentation" / "accueil.js").read_bytes()).hexdigest()[:10])


def ancres_accueil() -> dict[str, str]:
    """Adresses des sections de la page Santé mentale vers lesquelles renvoient les questions de l'accueil, lues dans la
    table unique des questions (relecture du 8 décembre 2026 : elles étaient écrites à la main)."""
    from . import questions as Q
    titres = {"niveau": Q.NIVEAU_DE_VIE, "sans": Q.SANS_L_AUTRE, "combien": Q.FAMILLES["sm"][0]["titre"],
              "distance": Q.DISTANCE_SM, "addicto": Q.ADDICTO}
    out = {k: Q.section("sm", t) for k, t in titres.items()}
    manque = [k for k, v in out.items() if not v]
    if manque:
        raise ValueError(f"questions de l'accueil absentes de la page Santé mentale : {manque}")
    return out


def construire(env, commun: dict, dernier: Path, site_data: dict, site: Path, gabarits: Path, registre: Path) -> list[Path]:
    """Écrit l'accueil (index.html), la page des domaines, les scripts et les données de la présentation."""
    dossier = site / "presentation"
    dossier.mkdir(parents=True, exist_ok=True)
    for f in (gabarits / "presentation").glob("*.js"):
        shutil.copy(f, dossier / f.name)
    (dossier / "glossaire.json").write_text(json.dumps(glossaire(site_data, config.RACINE / "contenus" / "sigles.csv"),
                                                       ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    cat = catalogue(site_data)
    venir = D.bases_a_venir(registre)
    pages = []
    # atelier « Croiser », tout indicateur contre tout autre (reprend « Croiser deux indicateurs » d'Explorer)
    from . import atelier
    from .site import doi_cite
    A = atelier.construire(site_data, dernier, site, registre, commun["date_longue"], doi_cite("donnees", dernier.name))
    # fiche de chaque indicateur, puis la recherche qui y mène
    from . import fiche_indicateur
    p_ind, fiches = fiche_indicateur.construire(env, commun, A, site_data, dernier, site, doi_cite("donnees", dernier.name))
    pages += p_ind
    donnees_r = recherche(site_data, dernier, config.BRUT, fiches)
    donnees_r["pages"] = pages_recherche(site)
    # mots du lecteur (étape 4 des portes d'entrée, table validée le 23 novembre 2026)
    from . import mots_lecteur
    donnees_r["mots"] = mots_lecteur.donnees({i[0] for i in donnees_r["indicateurs"]}, donnees_r["pages"], A["ind"])
    # la fiche, le dossier complet et les deux rapports de chaque région et de chaque département, et l'édition, pour
    # « rapport », « fiche » ou « dossier » suivis d'un lieu (maquette validée le 15 décembre 2026)
    from . import accueil as AC
    donnees_r["acces"] = dict(AC.acces_territoires(site_data, dernier), edition=commun["date_longue"])
    (dossier / "recherche.json").write_text(json.dumps(donnees_r, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # réponses directes de la recherche de l'en-tête, un fichier par territoire, chiffres de la règle d'affichage unique
    from . import reponses
    reponses.ecrire(site_data, dernier, site)
    for i in cat:
        i["fiche"] = fiches.get(i["id"], "")
    # page « Indicateurs », fabriquée depuis le catalogue unique (navigation, étape 2, 8 novembre 2026)
    from . import page_indicateurs
    pages += page_indicateurs.construire(env, commun, site_data, dernier, site, A, fiches)
    # pages par domaine, la santé mentale et la santé au centre, les sept domaines autour
    from . import pages_domaine
    pages += pages_domaine.construire(env, commun, A, site_data, dernier, site, registre, doi_cite("donnees", dernier.name), fiches)
    # pages des thèmes transversaux (navigation, étape 2, 8 novembre 2026)
    pages += pages_domaine.construire_themes(env, commun, site_data, dernier, site, A, fiches, doi_cite("donnees", dernier.name))
    ctx = contexte_accueil(commun, dernier, site_data, site, gabarits, fiches)
    (site / "index.html").write_text(env.get_template("portail.html").render(ctx, titre="L’offre de soins en France, territoire par territoire"), encoding="utf-8")
    pages.append(site / "index.html")
    (site / "domaines.html").write_text(page_domaines(env, commun, cat, venir, doi_cite("donnees", dernier.name)),
                                        encoding="utf-8")
    pages.append(site / "domaines.html")
    (site / "croiser.html").write_text(env.get_template("croiser.html").render(
        dict(commun, racine="", page="croiser", titre="Croiser librement", classe_main="croiser",
             description="Tout indicateur du site contre tout autre, à chaque niveau géographique, avec la mesure du lien et les limites des sources.")),
        encoding="utf-8")
    pages.append(site / "croiser.html")
    # matrice des liens entre l'offre et les autres domaines, vue d'ensemble de l'atelier
    from . import liens
    liens.construire(site_data, dernier, site, commun["date_longue"], doi_cite("donnees", dernier.name), fiches)
    (site / "liens.html").write_text(env.get_template("liens.html").render(
        dict(commun, racine="", page="croiser", titre="Les liens entre l’offre et les autres domaines", classe_main="liens",
             description="Matrice des liens entre chaque profession et les indicateurs des autres domaines, à densité de population égale, au-delà d'un seuil unique.")),
        encoding="utf-8")
    pages.append(site / "liens.html")
    (site / "comparer.html").write_text(page_comparer(env, commun), encoding="utf-8")
    pages.append(site / "comparer.html")
    # autour d'un lieu, ou sur un périmètre composé commune par commune
    from . import zone
    zone.construire(dernier, site, commun["date_longue"], doi_cite("donnees", dernier.name), site_data)
    (site / "zone.html").write_text(env.get_template("zone.html").render(
        dict(commun, racine="", page="zone", titre="Autour d’un lieu, ou sur un périmètre", classe_main="zone",
             description="Les habitants et les structures de soins dans un rayon autour d'une commune, ou sur un périmètre composé commune par commune.")),
        encoding="utf-8")
    pages.append(site / "zone.html")
    # espaces insécables du français sur les pages écrites ici, comme les autres pages (contre-relecture du 10 novembre
    # 2026 : « psychiatres Rodez » de l'en-tête pouvait laisser un guillemet seul en bout de ligne) ; sans effet sur
    # une page déjà passée
    from .typographie import insecables
    for p in pages:
        if p.suffix == ".html" and p.exists():
            p.write_text(insecables(p.read_text(encoding="utf-8")), encoding="utf-8")
    return pages


def tuiles_domaines(cat: list[dict], venir: dict) -> list[dict]:
    """Chaque domaine avec son nombre d'indicateurs, de bases à venir et de santé mentale (accueil et schéma)."""
    tuiles = []
    for d in D.DOMAINES:
        mes = [i for i in cat if i["domaine"] == d["id"]]
        if not mes and not d.get("centre"):
            continue    # domaine sans contenu, masqué jusqu'à sa première base (2 décembre 2026)
        exemples = []
        for so in d["sous"]:
            e = next((i for i in mes if i["sous"] == so), None)
            if e and len(exemples) < 3:
                exemples.append(e["label"])
        exemples += venir.get(d["id"], [])[:3 - len(exemples)]
        tuiles.append({**d, "n": len(mes), "venir": len(venir.get(d["id"], [])), "exemples": exemples,
                       "sm": sum(1 for i in mes if i["sm"])})
    return tuiles


# ---------------------------------------------------------------- page Domaines
# Sous-thèmes dépliables (maquette validée le 14 novembre 2026, prototypes/entrees/v2_domaines/) : chaque
# sous-thème se déplie là où il est nommé et montre ses indicateurs, chacun lié à sa page ; les professions principales
# d'abord, les autres repliées ; « À venir » en dernier, lu dans le registre des bases. Tout vient du catalogue.

def colle(texte: str):
    """Texte échappé dont chaque mot composé (« masseur-kinésithérapeute ») ne se coupe jamais à son trait d'union."""
    import re
    from markupsafe import Markup, escape
    return Markup(re.sub(r"(\w+(?:-\w+)+)", r'<span class="colle">\1</span>', str(escape(texte))))


def sommaire(cat: list[dict]) -> dict:
    """Le sommaire de l'accueil A+B, tiré du catalogue unique (affichage.catalogue) : le nombre d'indicateurs de chaque
    domaine et de chaque thème, du plus grand au plus petit, la santé mentale en tête des thèmes ; les pages des domaines
    (l'offre de soins, la santé mentale et la santé, puis chaque domaine qui a une base) et des thèmes qui ont leur page.
    Une base ajoutée y prend place d'elle-même."""
    from collections import Counter
    nom_d = {d["id"]: d["nom"] for d in D.DOMAINES}
    nom_t = {t["id"]: t["nom"] for t in TH.THEMES}
    dom = Counter(e["domaine"] for e in cat)
    th = Counter(t for e in cat for t in (e.get("themes") or []))
    themes = sorted(th.items(), key=lambda x: (x[0] != "sante_mentale", -x[1]))
    pages_d = [["Offre de soins", "domaine/offre-de-soins.html"], ["Santé mentale", "domaine/sante-mentale.html"],
               ["Santé", "domaine/sante.html"]]
    pages_d += [[d["nom"], f"domaine/{d['id']}.html"] for d in D.DOMAINES if not d.get("centre") and dom.get(d["id"])]
    pages_t = [[t["nom"], f"theme/{TH.slug(t['id'])}.html"] for t in TH.THEMES
               if not t.get("a_venir") and not t.get("page") and th.get(t["id"])]
    return {"domaines": [[nom_d.get(i, i), n] for i, n in dom.most_common()],
            "themes": [[nom_t.get(i, i), n] for i, n in themes],
            "pages_domaines": pages_d, "pages_themes": pages_t, "total": len(cat)}


def page_comparer(env, commun: dict) -> str:
    """Comparer (comparer.html). Figure de synthèse au-dessus du tableau et exemple à l'arrivée (maquette validée
    le 7 décembre 2026) : les professions de « En bref » des fiches, et les quatre départements de l'exemple de
    l'accueil (accueil.CHOIX), choisis une seule fois, ni premiers ni derniers d'un classement
    (test_comparer_exemple_sans_palmares)."""
    from . import accueil as AC
    reglages = {"profs": AC.professions_comparer(),
                "exemple": ["dep:" + c for c in AC.CHOIX["comparer_dep"]]}
    return env.get_template("comparer.html").render(
        dict(commun, racine="", page="comparer", titre="Comparer des territoires", classe_main="comparer",
             description="Jusqu'à quatre territoires côte à côte, chaque valeur face au repère de son niveau.",
             reglages_comparer=json.dumps(reglages, ensure_ascii=False, separators=(",", ":"))))


def phares_professions() -> list[str]:
    """Les professions de « En bref » des fiches (constats.CANDIDATS), au format du catalogue (« prof:psychiatre »)."""
    from . import constats as K
    return [TH.cle(c[1]) for c in K.CANDIDATS if c[1].startswith("prof:")]


def professions_principales(profs: list[dict], phares: list[str]) -> list[dict]:
    """Les professions principales (config.PROFESSIONS_PRINCIPALES) dans l'ordre de la liste des professions du site,
    plus toute profession de « En bref » qui n'en est pas : aucune n'est cachée parmi les autres (C11 de la relecture du
    14 novembre 2026). Une telle profession suit la principale de même famille qui sert le même public
    (config.PUBLICS_CIBLES : le psychiatre qualifié pour l'enfant et l'adolescent après le pédopsychiatre), sinon la dernière de sa
    famille, sinon elle ferme la liste."""
    public = lambda i: (config.PUBLICS_CIBLES.get(i["id"].removeprefix("prof:")) or (None, None))[1]  # noqa: E731
    base = [i for i in profs if i["id"].removeprefix("prof:") in config.PROFESSIONS_PRINCIPALES]
    par_id = {i["id"]: i for i in profs}
    for pid in phares:
        e = par_id.get(pid)
        if e is None or e in base:
            continue
        fam = [k for k, b in enumerate(base) if b.get("famille") == e.get("famille")]
        pub = [k for k in fam if public(e) and public(base[k]) == public(e)]
        k = (pub or fam or [len(base) - 1])[-1]
        base.insert(k + 1, e)
    return base


def _meta(i: dict) -> str:
    """Unité et source d'un indicateur, comme la liste les écrivait (« % standardisé sur l'âge, Assurance Maladie… »)."""
    if not i.get("unite"):
        return ""
    return i["unite"] + (f", {i['source']}" if i.get("source") else "")


def _lignes(F: list[dict], sm_montree: bool, suffixe: str = "") -> tuple[str, list[dict]]:
    """Lignes d'un sous-thème : libellé (table des libellés), lien vers la page de l'indicateur, étiquette santé mentale
    si le titre ne la dit pas déjà. L'unité et la source, quand elles sont les mêmes pour toutes, sont dites une fois
    sous le titre (R5 de la relecture du 14 novembre 2026)."""
    from . import libelles as L
    metas = {_meta(i) for i in F}
    commune = metas.pop() if len(metas) == 1 else ""
    sortie = []
    for i in F:
        lib = L.affichage(i["label"] or i["id"])
        if suffixe and lib.endswith(suffixe):
            lib = lib[:-len(suffixe)]
        sortie.append({"id": i["id"], "lib": colle(lib), "tri": lib,
                       "href": f"indicateur/{i['fiche']}.html" if i.get("fiche") else "",
                       "sm": sm_montree and bool(i["sm"]), "meta": "" if commune else _meta(i)})
    return commune, sortie


def _compte(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _sans_accent(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()


def donnees_domaines(cat: list[dict], venir: dict, phares: list[str]) -> list[dict]:
    """Chaque domaine de la page Domaines avec ses sous-thèmes dépliables, tirés du catalogue (portail.catalogue, champ
    « fiche » renseigné) et du registre des bases (domaines.bases_a_venir)."""
    doms = []
    for d in D.DOMAINES:
        mes = [i for i in cat if i["domaine"] == d["id"]]
        if not mes and not d.get("centre"):
            continue    # domaine sans contenu, masqué jusqu'à sa première base (2 décembre 2026)
        sous = []
        for k, so in enumerate(D.sous_themes(d, mes)):
            F = [i for i in mes if i["sous"] == so]
            s = {"nom": so, "ancre": f"st-{d['id']}-{k + 1}", "n": len(F), "compte": _compte(len(F), "indicateur"),
                 "meta": "", "lignes": [], "autres": None, "bases": []}
            if F and all(i["id"].startswith("prof:") for i in F):
                # les principales d'abord, puis « Les autres professions » par ordre alphabétique et, à part, les
                # salariés des établissements psychiatriques (C10), dont l'étiquette santé mentale est dite au titre
                P = professions_principales(F, phares)
                A = [i for i in F if i not in P]
                esm = [i for i in A if i["id"].startswith("prof:" + config.PREFIXE_ELARGI)]
                hors = [i for i in A if i not in esm]
                _, s["lignes"] = _lignes(P, so != "Santé mentale")
                _, lh = _lignes(hors, so != "Santé mentale")
                lh.sort(key=lambda x: _sans_accent(x["tri"]))
                groupe = None
                if esm:
                    fins = {(i["label"] or "").rpartition(", ")[2] for i in esm}
                    suffixe = ", " + fins.pop() if len(fins) == 1 else ""
                    sm_tous = all(i["sm"] for i in esm)
                    _, le = _lignes(esm, not sm_tous, suffixe)
                    le.sort(key=lambda x: _sans_accent(x["tri"]))
                    titre = suffixe[2:3].upper() + suffixe[3:] if suffixe else config.GROUPE_ELARGI
                    groupe = {"titre": titre, "n": len(le), "sm": sm_tous, "lignes": le}
                if A:
                    s["autres"] = {"n": len(A), "lignes": lh, "groupe": groupe}
            elif F:
                s["meta"], s["lignes"] = _lignes(F, so != "Santé mentale")
            sous.append(s)
        v = venir.get(d["id"], [])
        if v:
            sous.append({"nom": "À venir", "ancre": f"st-{d['id']}-venir", "n": len(v), "compte": _compte(len(v), "base"),
                         "meta": "", "lignes": [], "autres": None, "bases": [colle(x) for x in v]})
        # « dont 27 de santé mentale » à côté de « Santé mentale 24 indicateurs » : la différence est nommée (C6)
        n_sm = sum(1 for i in mes if i["sm"])
        n_sous_sm = sum(1 for i in mes if i["sous"] == "Santé mentale")
        detail = ""
        if n_sous_sm and n_sous_sm != n_sm:
            autres = {}
            for i in mes:
                if i["sm"] and i["sous"] != "Santé mentale":
                    autres[i["sous"]] = autres.get(i["sous"], 0) + 1
            detail = colle(f"{n_sous_sm} dans le sous-thème Santé mentale, "
                           + ", ".join(f"{n} dans {x}" for x, n in autres.items()))
        # n et venir comme dans le schéma : la liste qui le remplace au téléphone écrivait « aucun indicateur » partout
        # (relecture de l'étape 4, 5 novembre 2026)
        doms.append({**d, "indicateurs": mes, "venir_liste": v, "n": len(mes), "venir": len(v), "n_sm": n_sm,
                     "detail_sm": detail, "sous_themes": sous})
    return doms


def page_domaines(env, commun: dict, cat: list[dict], venir: dict, doi: str | None) -> str:
    """HTML de la page Domaines (domaines.html), le catalogue portant déjà le nom de la page de chaque indicateur."""
    return env.get_template("domaines.html").render(
        dict(commun, racine="", page="domaines",
             titre=f"L’offre de soins au centre, {D.en_mots(len(D.avec_contenu(cat)))} domaines autour",
             n_autour_mot=D.en_mots(len(D.avec_contenu(cat))),
             classe_main="domaines", domaines=donnees_domaines(cat, venir, phares_professions()),
             schema=schema(tuiles_domaines(cat, venir)), n_sm=sum(1 for i in cat if i["sm"]),
             themes=[dict(x, slug=TH.slug(x["id"])) for x in TH.THEMES], doi=doi))


def schema(tuiles: list[dict]) -> dict:
    """Positions du schéma du modèle, l'offre au centre et sept domaines sur une ellipse (viewBox 980 x 520)."""
    import math
    cx, cy = 490, 266
    autour = [t for t in tuiles if not t.get("centre")]
    noeuds = []
    for k, t in enumerate(autour):
        a = -math.pi / 2 + (k + .5) * 2 * math.pi / len(autour)
        # nom long, le même que sur l'accueil et les pages de domaine (référentiel unique de pipeline/domaines.py,
        # audit de contrôle du 30 octobre 2026, point I3), coupé en deux lignes d'au plus 20 caractères environ
        nom, l1, l2 = t["nom"], t["nom"], ""
        if len(nom) > 20:
            mots, l1 = nom.split(" "), ""
            for k, m in enumerate(mots):
                if len((l1 + " " + m).strip()) > 20 and l1:
                    l2 = " ".join(mots[k:])
                    break
                l1 = (l1 + " " + m).strip()
        noeuds.append({**t, "x": round(cx + 400 * math.cos(a), 1), "y": round(cy + 200 * math.sin(a), 1), "l1": l1, "l2": l2})
    centre = next(t for t in tuiles if t.get("centre"))
    return {"cx": cx, "cy": cy, "noeuds": noeuds, "centre": centre}
