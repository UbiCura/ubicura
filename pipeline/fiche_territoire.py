"""Fiche d'un territoire en tableau de bord (présentation du 30 octobre 2026, maquette b-territoire validée).

Une page par région, département et intercommunalité, à adresse propre (territoire/<niveau>/<code>.html), imprimable.
Toutes les valeurs, leur repère, leur position, leur couleur et leur statut viennent de la règle d'affichage unique
(pipeline/affichage.py), la même pour le comparateur, Croiser et les fiches des indicateurs : aucun calcul ici. Un
indicateur publié seulement par département se lit, pour une intercommunalité, sur son département comparé aux
départements, avec le statut « donnée du département ».

En tête, la santé mentale puis l'offre de soins en santé ; autour, les domaines du modèle qui ont une base (pipeline/domaines.py),
chacun avec une phrase qui compte les indicateurs nettement écartés du repère (moins de 0,8 fois ou plus de 1,25 fois,
le seuil des couleurs et des cartes), sans score ni classement, cinq indicateurs phares et les autres à un clic. Les domaines sans base intégrée n'y paraissent pas (2 décembre 2026).
"""
import csv
import hashlib
import json
import re
from pathlib import Path

from . import affichage as AF, config, domaines as D, libelles as L
from . import fourchette as FP
from . import lieux as LX
from .affichage import FINE, decimales, nombre, par_habitants

NIVEAUX = ("reg", "dep", "epci")
NOM_NIVEAU = {"reg": "Région", "dep": "Département", "epci": "Intercommunalité"}
NIV_PLURIEL = {"reg": "régions", "dep": "départements", "epci": "intercommunalités"}

# toutes les professions de la fiche, la santé mentale d'abord, puis la santé, jamais additionnées (prototype de
# l'étape 2, demande du porteur du 30 octobre 2026 : rares, absentes et petits effectifs compris)
PROFS_SM = [("psychiatre", "Psychiatres"), ("pedopsychiatre", "Pédopsychiatres"),
            ("q_psychiatrie_enfant", "Psychiatres qualifiés pour l'enfant et l'adolescent (toutes voies)"), ("psychologue", "Psychologues"),
            ("psychotherapeute", "Psychothérapeutes"), ("q_addictologie", "Médecins qualifiés en addictologie")]
PROFS_SANTE = [("medecin_generaliste", "Médecins généralistes"), ("infirmier", "Infirmiers"),
               ("masseur_kinesitherapeute", "Masseurs-kinésithérapeutes"), ("chirurgien_dentiste", "Chirurgiens-dentistes"),
               ("pediatre", "Pédiatres"), ("sage_femme", "Sages-femmes"), ("orthophoniste", "Orthophonistes"),
               ("psychomotricien", "Psychomotriciens"), ("pharmacien", "Pharmaciens"),
               # comptés par le répertoire et suivis par la DREES depuis 2016 : leur ligne du répertoire porte l'évolution
               # (audit du 6 novembre 2026, la fiche les disait « suivis seulement par la DREES »)
               ("gynecologue", "Gynécologues"), ("ophtalmologue", "Ophtalmologues")]
AVEC_LIBERAUX = {"psychologue", "psychiatre", "medecin_generaliste"}
QUALIFICATIONS = {
    "q_psychiatrie_enfant": "Psychiatres qualifiés pour l'enfant et l'adolescent, comptés à part : non ajoutés aux "
                            "psychiatres ni aux pédopsychiatres.",
    "q_addictologie": "Médecins qualifiés en addictologie, quelle que soit leur spécialité, comptés à part : non ajoutés "
                      "aux médecins ni aux psychiatres.",
}
DIST_SM = [("lieu_cmp_adultes", "CMP pour adultes"), ("lieu_cmp_enfants", "CMP pour enfants"),
           ("lieu_cmp", "CMP, tous publics"), ("lieu_cmpp", "CMPP"), ("lieu_csapa", "CSAPA, addictologie")]
DIST_SANTE = [("lieu_urgences", "Service d'urgences"), ("lieu_msp", "Maison de santé pluriprofessionnelle")]
STRUCT_SM = [("lieu_cmp_adultes", "CMP pour adultes"), ("lieu_cmp_enfants", "CMP pour enfants"),
             ("lieu_cmp", "CMP, tous publics"), ("lieu_cattp", "CATTP"), ("lieu_hdj_psy_adultes", "Hôpitaux de jour pour adultes"),
             ("lieu_hdj_psy_enfants", "Hôpitaux de jour pour enfants"),
             ("lieu_hc_psy_adultes", "Hospitalisation complète en psychiatrie, adultes"), ("lieu_cmpp", "CMPP"), ("lieu_camsp", "CAMSP"),
             ("lieu_csapa", "CSAPA, addictologie"), ("lieu_caarud", "CAARUD, réduction des risques")]
TYPES_ENFANTS = {"lieu_cmp_enfants", "lieu_hdj_psy_enfants", "lieu_cmpp", "lieu_camsp"}


def _types_par_public() -> set:
    """Types qui comptent par public des structures déjà comptées dans leur type parent (CMP pour adultes et pour
    enfants, compris dans « CMP, tous publics »). Ils restent des lignes du tableau mais n'entrent pas dans les totaux :
    chaque structure y compte une fois (relecture du 21 novembre 2026, « 109 des 156 » comptait deux fois les CMP)."""
    from . import config
    return {t[0] for t in config.LIEUX_TYPES if t[4].get("parent")}
# « Moins de 18 ans hospitalisés » sous la ligne de tous les âges (maquette validée le 13 décembre 2026,
# prototypes/gestes_jeunes_2026-12-13/), avec son évolution en précision (gestes_jeunes.precision_dossier)
RECOURS_DEP = [("suicides", "Décès par suicide"), ("hospit_gestes_auto_infliges", "Hospitalisations pour geste auto-infligé"),
               ("hospit_gestes_auto_infliges_moins18", "Moins de 18 ans hospitalisés"),
               ("ald_23", "Affection de longue durée, troubles psychiatriques")]
DEJA_EN_TETE = ({"suicides", "hospit_gestes_auto_infliges", "hospit_gestes_auto_infliges_moins18", "ald_23"} | {"dist_" + t for t, _ in DIST_SM + DIST_SANTE}
                | {"distp_" + t for t, _ in DIST_SM + DIST_SANTE})


def libelle_public(lib: str) -> str:
    """« Même distance, depuis le domicile des mères (enfants nés de 2017 à 2022) », tiré du libellé d'une distance du public (population concernée)."""
    m = re.search(r", ((?:pour les|selon le domicile des|depuis le domicile des) [^,]+)", lib or "")
    # « Même distance, » : au téléphone, la sous-ligne se lit seule, sous sa ligne mère sans retrait
    return "Même distance, " + m.group(1) if m else lib


def courte(ind: dict, lv: str) -> str | None:
    """Définition courte d'une sous-ligne, au niveau de la fiche (la part des territoires à distances égales n'est pas
    la même pour les intercommunalités et les départements, relecture du 10 novembre 2026)."""
    return (ind.get("explication_courte_niveaux") or {}).get(lv) or ind.get("explication_courte")


def preciser_sous_ligne(r: dict, mere: dict | None, lib_complet: str, defn: str | None = None) -> dict:
    """Une sous-ligne de distance du public : son libellé court à l'écran, son titre complet pour la citation et le nom
    accessible de son menu (cinq « Même distance, pour les moins de 15 ans » sur une fiche se confondaient), sa
    définition, et « comme pour tous les habitants » quand elle répète sa ligne (relecture du 10 novembre 2026)."""
    r["sous"], r["lib"], r["titre"] = True, libelle_public(lib_complet), lib_complet
    # sous sa ligne mère, la définition courte (décision du 10 novembre 2026, la longue se répétait sous chaque
    # sous-ligne) ; elle redit « à vol d'oiseau » et « pas un temps de trajet », que la mère ne porte pas toujours
    court = r.pop("defn_court", None)
    if defn or court:
        r["defn"] = defn or court
    # une note propre à la valeur (« type présent dans la commune… » d'un 0 km) passe avant : un 0 n'est jamais seul ;
    # elle porte sur le public de la sous-ligne, pas sur tous les habitants
    if r.get("note"):
        qui = ("ces mères" if "des mères" in (lib_complet or "") else "ces enfants" if "enfants" in (lib_complet or "")
               else "ces personnes")
        r["note"] = r["note"].replace("dans la commune d'au moins la moitié des habitants",
                                      f"dans la commune de domicile d'au moins la moitié de {qui}")
    # égalité vraie, et non au dixième affiché (10,51 et 10,47 km s'écrivent tous deux 10,5 ; relecture du 10 novembre)
    v, vm = r.get("v"), (mere or {}).get("v")
    if v is not None and vm is not None and abs(float(v) - float(vm)) < 1e-6 and r.get("txt") and not r.get("note"):
        # la médiane tombe dans la même commune (toujours dans un territoire d'une seule commune, comme Paris) : la
        # note le dit, sinon l'égalité semblait un résultat (relecture du 10 novembre 2026)
        r["note"] = "comme pour tous les habitants : même commune médiane"
    return r


def accrocher_sous_lignes(rows: list) -> list:
    """La distance du public que sert la structure (« distp_ ») juste sous la distance de tous les habitants, en
    sous-ligne, jamais à sa place (population concernée, 9 novembre 2026). Sans ligne mère, elle reste entière."""
    for r in [r for r in rows if r.get("id", "").startswith("distp_")]:
        if not any(x.get("id") == "dist_" + r["id"][6:] for x in rows):
            continue
        rows.remove(r)
        i = next(i for i, x in enumerate(rows) if x.get("id") == "dist_" + r["id"][6:])
        preciser_sous_ligne(r, rows[i], r["lib"])
        rows.insert(i + 1, r)
    return rows


def _f(v, d=1):
    return None if v is None else float(v)


def _nombre_csv(x) -> float | None:
    try:
        return float(str(x).replace(",", ".")) if x not in (None, "") else None
    except ValueError:
        return None


class Donnees:
    """Accès aux résultats d'une version, partagé par toutes les fiches."""

    def __init__(self, site_data: dict, dossier: Path):
        self.sd = site_data
        self.dossier = Path(dossier)
        self.niv = site_data["niveaux"]
        self.ctx = {c["id"]: (k, c) for k, c in enumerate(site_data["contexte"])}
        self.pos = {lv: {u["c"]: k for k, u in enumerate(self.niv[lv]["units"])} for lv in NIVEAUX}
        self.noms = {lv: {u["c"]: u["nm"] for u in self.niv[lv]["units"]} for lv in NIVEAUX}
        self.limites = site_data.get("limites", {})
        self.alias = site_data.get("limites_alias") or config.LIMITES_ALIAS
        self.T = AF.Affichage(site_data, dossier)
        self.evol = self._csv("evolution_offre_resume.csv")
        lieux = site_data.get("lieux", {})
        self.types = [t["id"] for t in lieux.get("types", [])]
        self.classes_conf = [c.get("classe") for c in lieux.get("confirmations", [])]
        ch = lieux.get("champs", [])
        self.ip = {c: ch.index(c) for c in ch}
        self.pts = lieux.get("pts", [])
        self.concordance = self._concordance()
        self._cat = None
        self._ic = None

    def catalogue(self) -> list[dict]:
        """Le catalogue unique des indicateurs (affichage.catalogue), lu une fois pour toutes les fiches."""
        if self._cat is None:
            self._cat = AF.catalogue(self.sd, self.dossier)
        return self._cat

    def intervalles(self) -> dict:
        """Intervalles de confiance publiés par Santé publique France (portail Odissé), tels que le fichier publié de la
        version les donne (sante_mentale_sante_publique_france.csv) : {(niveau, code, indicateur): (valeur, bas, haut)}."""
        if self._ic is None:
            self._ic = {}
            for l in self._csv("sante_mentale_sante_publique_france.csv"):
                v, lo, hi = (_nombre_csv(l.get(c)) for c in ("valeur", "ic_bas", "ic_haut"))
                if None not in (v, lo, hi):
                    self._ic[(l.get("niveau"), l.get("code"), l.get("indicateur"))] = (v, lo, hi)
        return self._ic

    # -- valeurs élémentaires, lues dans la règle d'affichage (pipeline/affichage.py) --------------------------------
    def unite(self, lv, code):
        return self.niv[lv]["units"][self.pos[lv][code]]

    def densite(self, lv, code, prof, mode="all"):
        """Cellule d'une profession (densité dans l'unité de la profession, effectif, repère, position...) ou None."""
        return self.T.cellule(f"prof:{prof}:{mode}", lv, code)

    def contexte(self, lv, code, ind, echelle=None):
        """Cellule d'un indicateur du catalogue, ou None si le territoire n'a ni valeur ni statut."""
        c = self.T.cellule(ind, lv, code, echelle)
        return c if c and (c["v"] is not None or c["statut"]) else None

    def distance(self, lv, code, typ):
        return self.contexte(lv, code, "dist_" + typ)

    def structures(self, lv, code, typ):
        """Nombre de structures inscrites, et leurs classes de confirmation lues point par point."""
        serie = (self.niv[lv].get("lieux") or {}).get(typ)
        n = serie[self.pos[lv][code]] if serie else None
        conf = {"confirmee": 0, "recoupee": 0, "verifier": 0, "non_confirmee": 0, "objet": 0, "meme_lieu": 0}
        if typ in self.types and lv in self.ip:
            t, il, ic, isg = self.types.index(typ), self.ip[lv], self.ip.get("confirmation"), self.ip.get("signaux")
            for p in self.pts:
                if p[0] == t and p[il] == code:
                    if isg is not None and isinstance(p[isg], int) and p[isg] & 2:
                        conf["meme_lieu"] += 1
                    c = p[ic] if ic is not None else None
                    cl = self.classes_conf[c] if isinstance(c, int) and c < len(self.classes_conf) else None
                    conf[{"confirmee": "confirmee", "recoupee": "recoupee", "a_verifier": "verifier",
                          "non_confirmee": "non_confirmee"}.get(cl, "objet")] += 1
        return n, conf

    def limite(self, cle, lv=None, code=None):
        """Texte court d'une limite et, s'il existe, la phrase propre au territoire. La clé se lit aussi par ses alias
        (« caf_aah » sur « caf », « sae_lits_psy » sur « sae »), et la phrase courte de config.LIMITES_COURT passe avant
        celle des résultats, pour qu'une phrase ajoutée serve sans refaire les calculs."""
        k = cle if cle in self.limites else next((v for d, v in self.alias.items() if cle.startswith(d)), None)
        lim = self.limites.get(k) if k else None
        if not lim:
            return None
        terr = lim.get("territoires") or {}
        propre = terr.get(code) or terr.get(f"{lv}:{code}") or (terr.get(f"reg:{code}") if lv == "reg" else None)
        court = (config.LIMITES_COURT.get(k) or lim.get("court") or (lim.get("texte") or "").split(". ")[0].rstrip(".")
                 or lim.get("nom"))
        return {"cle": k, "court": court.rstrip(".") + ".", "territoire": propre}

    def departements_epci(self) -> dict:
        """Intercommunalités qui s'étendent sur plusieurs départements : pour chacune, ses départements et la part de ses
        habitants dans chacun (populations municipales de l'INSEE, accessibilite_communes.csv), du plus peuplé au moins
        peuplé. 89 intercommunalités en octobre 2026 (relecture des fiches B+, défaut M5)."""
        if getattr(self, "_deps_epci", None) is None:
            par, vus = {}, set()
            for l in self._csv("accessibilite_communes.csv"):
                if l["code"] in vus or not l.get("epci") or not l.get("dep"):
                    continue
                vus.add(l["code"])
                try:
                    p = float((l.get("population") or "0").replace(",", "."))
                except ValueError:
                    p = 0.0
                d = par.setdefault(l["epci"], {})
                d[l["dep"]] = d.get(l["dep"], 0.0) + p
            self._deps_epci = {e: sorted(((k, v / sum(d.values())) for k, v in d.items()), key=lambda x: -x[1])
                               for e, d in par.items() if len(d) > 1 and sum(d.values())}
        return self._deps_epci

    def attendu(self, lv, code, prof):
        """Effectif attendu selon le profil de la population (niveaux[lv]["attendu"], densité pour 10 000 habitants)
        et effectif observé, ou None. Une comparaison avec des territoires semblables, jamais un besoin de soins."""
        a = (self.niv[lv].get("attendu") or {}).get(prof)
        d = self.densite(lv, code, prof)
        if not a or d is None or d["n"] is None:
            return None
        v = a[self.pos[lv][code]]
        return None if v is None else (v * self.unite(lv, code)["pop"] / 1e4, d["n"])

    def _csv(self, nom):
        """Lignes d'un fichier de résultats, lues une seule fois par construction et partagées par toutes les fiches,
        qui ne les modifient pas : les repères des secteurs relisaient deux fichiers pour chaque fiche, environ 25 des
        36 minutes de la construction des pages (mesure du 6 décembre 2026)."""
        cache = self.__dict__.setdefault("_lus", {})
        if nom not in cache:
            f = self.dossier / nom
            if not f.exists():
                return []
            with f.open(encoding="utf-8-sig") as fh:
                cache[nom] = list(csv.DictReader(fh, delimiter=";"))
        return cache[nom]

    def _concordance(self):
        f = self.dossier / "concordance_effectifs_dep.csv"
        sortie = {}
        if f.exists():
            with f.open(encoding="utf-8-sig") as fh:
                for l in csv.DictReader(fh, delimiter=";"):
                    if l.get("mode") == "all" and l.get("rang_spearman"):
                        sortie[l["libelle"]] = float(l["rang_spearman"].replace(",", "."))
        return sortie


def annee_indicateur(ind: dict, site_data: dict):
    """Année d'un indicateur quand une source datée la donne (millésimes de l'INSEE, journal des sources), sinon None."""
    src = ind.get("source", "") or ""
    mil = (site_data.get("meta") or {}).get("millesimes_insee") or {}
    if src.startswith("INSEE, dossier complet"):
        return mil.get("salaire") if ind["id"] == "salaire_moyen" else mil.get("pop")
    if "Statistique annuelle des établissements" in src:
        return annee_source(site_data, "SAE")
    return None


def libelle(ind: dict, site_data: dict) -> str:
    """Libellé, unité et année d'un indicateur, l'année seulement quand une source datée la donne (comme à l'INSEE).
    Le catalogue portera un millésime pour chaque indicateur, d'ici là l'année vient des millésimes de l'INSEE et du
    journal des sources de la version."""
    an = annee_indicateur(ind, site_data)
    return ", ".join(str(x) for x in (ind.get("label"), ind.get("unite"), an) if x)


def annee_source(site_data: dict, mot: str):
    """Année lue dans le détail du journal des sources (« année 2024, ... »), pour la source dont le nom contient mot."""
    import re
    for s in ((site_data.get("meta") or {}).get("journal") or {}).get("sources", []):
        if mot in s.get("source", ""):
            m = re.search(r"année (\d{4})", s.get("detail", ""))
            if m:
                return int(m.group(1))
    return None


def _ligne(libelle, cel, couleur=True, limite=None, sous=False, ident=None, T=None):
    """Ligne d'un tableau de fiche, à partir d'une cellule de la règle d'affichage (ou None, sans donnée). ident,
    l'identifiant de l'indicateur, écrit dans la page (data-ind) pour le contrôle de cohérence entre les pages. T, la
    règle d'affichage, pose la réglette de la ligne (affichage.Affichage.reglette)."""
    if cel is None:
        return {"id": ident, "lib": libelle, "v": None, "e": None, "n": None, "limite": limite, "sous": sous, "couleur": None,
                "offre": couleur, "statut": "", "txt": "", "n_txt": "", "ref_txt": "", "ref_lib": "", "pos_txt": "",
                "e_txt": "", "e_mots": "", "reg": None, "med_txt": "", "kind": None}
    reg = T.reglette(cel["id"], cel["lv"], cel["code"], cel) if T else None
    if reg and not couleur:
        reg["classe"] = reg["classe"] if reg["classe"] in ("sans", "petit") else ""
    return {"id": cel["id"], "lv": cel["lv"], "code": cel["code"], "lib": libelle, "v": cel["v"], "n": cel["n"], "txt": cel["v_txt"], "n_txt": cel["n_txt"],
            "ref": cel["ref"], "ref_txt": cel["ref_txt"], "ref_lib": cel["ref_lib"], "e": cel["e"], "e_txt": cel["e_txt"], "e_mots": cel["e_mots"],
            "pos_txt": cel["pos_txt"], "statut": cel["statut_txt"], "note": cel["note"], "code": cel["statut"],
            "couleur": cel["couleur"] if couleur else None, "offre": couleur, "limite": limite, "sous": sous,
            "reg": reg, "med_txt": cel["med_txt"], "med_lib": cel["med_lib"], "ref_type": cel["ref_type"], "kind": cel["kind"],
            "ancre": "l-" + "".join(ch if ch.isalnum() else "-" for ch in cel["id"].lower()).strip("-"),
            "fac": cel["fac"], "zero": _part_aucun(T, cel) if T else None,
            "pos_pc": cel["pos_txt"].split(" des ")[0] if cel["pos_txt"] else "", "med_mots": cel["med_mots"]}


def _fourchette(c: dict | None) -> dict | None:
    """Fourchette à 95 % d'une ligne ou d'une cellule de profession (pipeline.fourchette, décision du 10 décembre
    2026). Les habitants se déduisent du taux, n / v × facteur, le taux étant n / habitants × facteur."""
    if not c or c.get("kind") != "prof" or not c.get("n") or not c.get("v"):
        return None
    txt = c.get("txt") if "txt" in c else c.get("v_txt")
    return FP.fourchette(c["n"], c["n"] * c["fac"] / c["v"], c["fac"], txt, c.get("ref"), c.get("ref_txt"))


def _part_aucun(T, cel) -> str | None:
    """« 83 % », part des territoires du niveau sans aucun inscrit, pour écrire « aucun inscrit, comme dans 83 % des
    intercommunalités » plutôt qu'un 0 seul."""
    if cel["statut"] != "aucun":
        return None
    # mêmes territoires et même arrondi que la réglette de la ligne (« aucun : 49 % »), qui ne compte que les territoires
    # dont la valeur est publiée : 54 % ici et 49 % sur la réglette se contredisaient (audit du 6 novembre 2026)
    S = T.serie(cel["id"], cel["lv"])
    vals = [v for v in (S.v if S else []) if v is not None]
    if not vals:
        return None
    part = 100 * sum(1 for v in vals if v == 0) / len(vals)
    # « comme dans 0 % des intercommunalités » laissait un 0 trompeur (Île-de-Sein, seule sans infirmier) : moins
    # d'un territoire sur deux cents s'écrit « moins de 1 % » (relecture indépendante du 9 novembre 2026)
    if 0 < part < 0.5:
        return f"moins de 1{FINE}%"
    return f"{nombre(part, 'entier')}{FINE}%"


def avec_article(nom: str) -> str:
    """« la communauté de communes Vierzon-Sologne-Berry » pour « CC Vierzon-Sologne-Berry » (audit de contrôle du
    30 octobre 2026, point F16)."""
    for sigle, long in (("CC ", "la communauté de communes "), ("CA ", "la communauté d'agglomération "),
                        ("CU ", "la communauté urbaine "), ("Métropole ", "la métropole "), ("Métropole d'", "la métropole d'"),
                        ("Communauté de communes ", "la communauté de communes "),
                        ("Communauté d'agglomération ", "la communauté d'agglomération "), ("Eurométropole ", "l'eurométropole ")):
        if nom.startswith(sigle):
            reste = nom[len(sigle):]
            # « CA GrandSoissons Agglomération » : le nom porte déjà sa nature, « la communauté d'agglomération
            # GrandSoissons Agglomération » la dirait deux fois (relecture de clarté du 31 octobre 2026)
            nature = long.split()[-1].split("'")[-1]
            if nature and nature in reste.lower():
                return "l'intercommunalité " + reste
            return long + reste
    return nom


def nom_article(lv: str, code: str, nom: str) -> str:
    """Le territoire sujet des phrases de la fiche (constats._sujet), avec son article : « la communauté de communes
    Vierzon-Sologne-Berry » ; une commune hors intercommunalité, dont le code commence par C, devient « la commune
    d'Ouessant », pour que « n'est inscrit dans {territoire} » ne donne plus « inscrit dans Ouessant » (contre-audit de
    la recherche, 8 novembre 2026). Elle touche les quatre îles sans intercommunalité (Bréhat, Sein, Ouessant, Yeu)."""
    if lv != "epci":
        return nom
    if code.startswith("C"):
        # « la commune de l'Île-de-Sein », comme ses mairies (relecture indépendante du 9 novembre 2026)
        if nom.startswith(("L'", "L’", "Île-de-")):
            return "la commune de l'" + (nom[2:] if nom.startswith(("L'", "L’")) else nom)
        return ("la commune d'" if nom[:1].lower() in "aeiouyhâàéèêëîïôûùœ" else "la commune de ") + nom
    return avec_article(nom)


_LIAISON: dict = {}


def de_nom(lv: str, code: str, nom: str) -> str:
    """« de l'Aveyron », « des Yvelines », « du Gard » : la préposition et l'article du nom d'un département ou d'une
    région, d'après le type de liaison de l'INSEE (typeLiaison du référentiel, audit du 6 novembre 2026, « Fiche de
    Aveyron »). Une intercommunalité garde « de » suivi de son nom."""
    if lv in ("dep", "reg") and not _LIAISON:
        for niv, f in (("dep", "ref_departements.json"), ("reg", "ref_regions.json")):
            chemin = config.BRUT / f
            if chemin.exists():
                _LIAISON.update({(niv, r["code"]): r.get("typeLiaison") for r in json.loads(chemin.read_text(encoding="utf-8"))})
    t = _LIAISON.get((lv, code))
    if lv not in ("dep", "reg") or t is None:
        # intercommunalité : « de la communauté de communes … », « d’Orléans Métropole », « de l’Île-d’Yeu »
        # (contre-audit du 6 novembre 2026)
        n = avec_article(nom) if lv == "epci" else nom
        for art, de_art in (("Le ", "du "), ("Les ", "des "), ("La ", "de la "), ("L'", "de l’"), ("L’", "de l’")):
            if n.startswith(art):
                return de_art + n[len(art):]
        return ("d’" if n[:1].lower() in "aeiouyhâàéèêëîïôûùœ" else "de ") + n
    if nom.startswith(("La ", "Le ", "Les ", "L'", "L’")):
        return "de " + nom
    return {0: "de ", 1: "d’", 2: "du ", 3: "de la ", 4: "des ", 5: "de l’", 6: "des "}.get(t, "de ") + nom


def fiche(dn: Donnees, lv: str, code: str, version: str) -> dict:
    """Valeurs de la fiche d'un territoire, prêtes pour le gabarit fiche_territoire.html."""
    u = dn.unite(lv, code)
    dep = u.get("p") if lv == "epci" else (code if lv == "dep" else None)
    parent_nom = None
    if lv == "epci" and dep in dn.pos["dep"]:
        parent_nom = dn.noms["dep"][dep]
    elif lv == "dep":
        parent_nom = u.get("p")
    f = {"niveau": lv, "code": code, "nom": u["nm"], "nom_niveau": NOM_NIVEAU[lv], "parent": parent_nom,
         "population": u["pop"], "niv_pluriel": NIV_PLURIEL[lv], "nom_article": nom_article(lv, code, u["nm"]), "de_nom": de_nom(lv, code, u["nm"]), "nb_territoires": len(dn.niv[lv]["units"]), "version": version}
    # une intercommunalité sur plusieurs départements les nomme tous, avec la part de ses habitants dans chacun ; les
    # chiffres publiés au département sont ceux de son département de rattachement (défaut M5)
    f["deps"], f["parents_txt"] = [], parent_nom
    if lv == "epci" and code in dn.departements_epci():
        # une part non nulle ne s'écrit jamais « 0 % » ni « 100 % » (CC de Millau Grands Causses, « Lozère (0 % des
        # habitants) » pour 126 habitants, audit d'un regard neuf du 1er décembre 2026)
        def part_dep(x):
            if 0 < x < .005:
                return "moins de 1" + FINE + "%"
            if .995 <= x < 1:
                return "plus de 99" + FINE + "%"
            return nombre(100 * x, "entier") + FINE + "%"
        f["deps"] = [{"code": d, "nom": dn.noms["dep"].get(d, d), "part": part_dep(x),
                      "rattachement": d == dep} for d, x in dn.departements_epci()[code]]
        noms = [x["nom"] for x in f["deps"]]
        f["parents_txt"] = ", ".join(noms[:-1]) + " et " + noms[-1]

    def profs(liste):
        lignes = []
        for p, lib in liste:
            lim = dn.limite("prof:" + p, lv, code)
            if p in QUALIFICATIONS:
                # une phrase propre à chaque qualification : sous le même texte, la seconde ne gardait que son « ! »
                # (une limite déjà écrite dans le tableau n'est pas répétée), relecture de clarté du 31 octobre 2026
                lim = {"cle": "qualification", "court": QUALIFICATIONS[p], "territoire": None}
            # profession rare, pour 100 000 habitants (affichage.par_habitants, F17)
            fac = par_habitants(dn.sd, p)
            lb = lib
            lignes.append(_ligne(lb, dn.densite(lv, code, p), limite=lim, ident=f"prof:{p}:all", T=dn.T))
            if p in AVEC_LIBERAUX:
                lignes.append(_ligne("dont libéraux", dn.densite(lv, code, p, "lib"), sous=True, ident=f"prof:{p}:lib", T=dn.T))
        for l in lignes:
            l["fp"] = _fourchette(l)
        return lignes

    def dists(liste):
        out = []
        for t, lib in liste:
            dv = dn.distance(lv, code, t)
            lim = dn.limite("manque_sae", lv, code) if t in ("lieu_cmp_adultes", "lieu_cmp_enfants") else None
            sans = dv is None or dv["v"] is None
            out.append(_ligne(lib, dv, couleur=False, limite=lim if sans and lim and lim.get("territoire") else None,
                              ident="dist_" + t, T=dn.T))
            # population concernée, en sous-ligne (brouillon tant que l'auteur n'a pas validé la présentation)
            dp = dn.contexte(lv, code, "distp_" + t)
            if dp is not None and ("distp_" + t) in dn.ctx:
                ind = dn.ctx["distp_" + t][1]
                sl = _ligne("", dp, couleur=False, ident="distp_" + t, T=dn.T, sous=True)
                out.append(preciser_sous_ligne(sl, out[-1], ind.get("label") or "",
                                               courte(ind, lv) or ind.get("explication")))
        return out

    f["sm_pro"] = profs(PROFS_SM)
    f["sm_dist"] = dists(DIST_SM)
    f["sante_pro"] = profs(PROFS_SANTE)
    f["sante_dist"] = dists(DIST_SANTE)
    # recours, lus au département pour une intercommunalité
    lv_r, code_r = ("dep", dep) if lv == "epci" else (lv, code)
    f["recours_niveau"] = None
    if code_r in dn.pos.get(lv_r, {}):
        f["recours_niveau"] = (dn.noms[lv_r][code_r], NIV_PLURIEL[lv_r])
        f["sm_recours"] = [_ligne(lib, dn.contexte(lv_r, code_r, i, "dep" if lv == "epci" else None), couleur=False,
                                  limite=_limite_recours(dn, i, lv_r, code_r), ident=i, T=dn.T) for i, lib in RECOURS_DEP]
        if lv_r == "dep":
            from . import gestes_jeunes as GJ
            for l in f["sm_recours"]:
                if l.get("id") == "hospit_gestes_auto_infliges_moins18":
                    l["precision"] = GJ.precision_dossier(dn._csv(GJ.FICHIER_DEPARTEMENTS), code_r)
    else:
        f["sm_recours"] = []
    # structures de soins psychiques
    sts, tot, confirmees = [], 0, 0
    for t, lib in STRUCT_SM:
        n, conf = dn.structures(lv, code, t)
        taux = dn.contexte(lv, code, "lieux_" + t)
        sans = taux is None or taux["v"] is None
        unite = (dn.ctx.get("lieux_" + t, (None, {}))[1].get("unite") or "").replace(" hab.", " habitants")
        st = {"id": "lieux_" + t, "lib": lib, "n": n, "conf": conf, "taux": taux, "enfants": t in TYPES_ENFANTS, "unite": unite,
              "limite": dn.limite("manque_sae", lv, code) if t in ("lieu_cmp_adultes", "lieu_cmp_enfants") and sans and n else None}
        # à Mayotte, une structure rapportée à un public d'un âge n'a pas de taux (répartition par âge inconnue) : sa
        # ligne « non publié » porte la limite de Mayotte et son « ! » (contrôle complet du 15 décembre 2026)
        if not st["limite"] and sans and (dep == "976" or (lv, code) == ("reg", "06")) and LX.public_du_type(t):
            st["limite"] = dn.limite("mayotte", lv, code)
        # ligne type du tableau des structures : taux pour le public, nombre et confirmation en clair, réglette
        st["ligne"] = _ligne(lib, taux, ident="lieux_" + t, T=dn.T, limite=st["limite"])
        if not st["ligne"]["txt"] and not st["ligne"]["statut"] and n:
            st["ligne"]["statut"] = AF.STATUTS["non_publie"]
            st["raison"] = "public mixte, adultes et enfants" if t == "lieu_cmp" else ""
        dist = dn.distance(lv, code, t)
        st["dist"] = dist["v_txt"] if dist and dist["v"] is not None else ""
        m = conf.get("meme_lieu", 0)
        if t == "lieu_cattp" and m:
            st["ligne"]["precision"] = (f"{m} au même lieu qu'un CMP, compté{'s' if m > 1 else ''} à part comme "
                                        f"lieu{'x' if m > 1 else ''} d'activité déclaré{'s' if m > 1 else ''}")
        sts.append(st)
        if t not in _types_par_public():
            tot += n or 0
            confirmees += conf["confirmee"]
    f["structures"], f["structures_total"], f["structures_confirmees"] = sts, tot, confirmees
    # réserves des structures, sous leur tableau (inventaire des limites du 31 octobre 2026, A1, A2, A3, D7, D12) :
    # chaque phrase reprend le texte des limites « lieux » et « confirmation » (config.LIMITES)
    f["reserves_structures"] = [x for x in (
        (dn.limite("lieux") or {}).get("court"),
        "Une structure n'est pas une capacité : une antenne peut n'ouvrir que quelques demi-journées. Les structures ne "
        "s'ajoutent pas aux professionnels.",
        "Quand un CMP annonce un CATTP dans son nom et que son gestionnaire n'en a pas d'autre dans la commune, un CATTP "
        "est compté au même lieu, à part.",
        "« Recoupée » : la statistique annuelle des établissements (SAE) confirme le nombre de structures de l'hôpital, "
        "pas leur adresse.",
        (dn.limite("confirmation") or {}).get("court"),
        "Les structures pour enfants sont rapportées aux moins de 15 ans, le recensement ne publiant pas les moins de "
        "18 ans.") if x]
    # quatre chiffres clés en tête, l'effectif écrit en clair (audit de contrôle du 30 octobre 2026, point I8)
    # Chaque chiffre clé porte côte à côte l'écart à l'ensemble et la position, reliés par « mais » quand ils vont en
    # sens contraire (« 17 % sous l'ensemble, mais plus haut que 71 % des intercommunalités ») : seule, la position
    # se lisait à contresens (relecture de clarté du 31 octobre 2026, défaut 1)
    cles = []
    for p, un, plus in (("psychologue", "psychologue", "psychologues"), ("psychiatre", "psychiatre", "psychiatres")):
        d = dn.densite(lv, code, p)
        if d and d["v"] is not None:
            ecart = d["e_mots"] if d["statut"] not in ("aucun", "petit") else ""
            # « mais » sur l'écart écrit, ou, sans écart (petit effectif), sur la valeur et l'ensemble affichés
            sens = AF.contraire(d["e"], bool(ecart), d["v_txt"], d["ref_txt"], d["pos_txt"])
            lien = ", mais " if sens else ", "
            # sans écart écrit, le « mais » s'appuie sur le sens de la valeur, dit en mots (audit du 6 novembre 2026)
            sans_ecart = AF.avant_position("", False, bool(sens), d["ref_txt"], "prof", d["v_txt"]) if sens else ""
            rep = (f"{ecart} ({d['ref_lib'].lower()} : {d['ref_txt']}){lien}{d['pos_txt']}" if ecart
                   else f"{sans_ecart.split(' (')[0].replace('ensemble', d['ref_lib'].lower())} ({d['ref_txt']}){lien}{d['pos_txt']}"
                   if sans_ecart.endswith(")") else f"{d['ref_lib'].lower()} : {d['ref_txt']}{lien}{d['pos_txt']}")
            if d["statut"] == "aucun" or not d["n"]:
                # jamais un 0 seul en tête de fiche (relecture du 31 octobre 2026, 509 fiches) : « aucun psychiatre
                # inscrit », avec le repère, sans densité nulle ni position
                cles.append({"id": f"prof:{p}:all", "n": "aucun", "texte": f"{un} inscrit au répertoire",
                             "rep": f"{d['ref_lib'].lower()} : {d['ref_txt']} {AF.txt_unite(d['fac'])}",
                             "ecart": "", "position": "", "contraire": False, "couleur": None})
                continue
            cles.append({"id": f"prof:{p}:all", "n": nombre(d["n"], "entier"),
                         "texte": f"{un if d['n'] == 1 else plus}, soit {d['v_txt']} {AF.txt_unite(d['fac'])}",
                         "rep": rep, "ecart": ecart, "position": d["pos_txt"], "contraire": bool(sens), "sens": sens,
                         "couleur": d["couleur"], "fp": _fourchette(d)})
    dd = dn.distance(lv, code, "lieu_cmp_adultes")
    if dd and dd["v"] is not None:
        sens_d = AF.contraire(None, False, dd["v_txt"], dd["ref_txt"], dd["pos_txt"])
        lien_d = ", mais " if sens_d else ", "
        # une médiane qui s'arrondit à 0 : jamais « 0 km » seul (relecture v2, Nord Basse-Terre et Montluçon)
        nul = AF.distance_nulle(dd["v_txt"])
        cles.append({"id": "dist_lieu_cmp_adultes", "n": "sur place" if nul else f"{dd['v_txt']} km", "mot": nul,
                     "texte": "un CMP pour adultes dans la commune d'au moins la moitié des habitants" if nul
                     else "la moitié des habitants vit plus près d'un CMP pour adultes",
                     "rep": (f"{AF.avant_position('', False, True, dd['ref_txt'], 'dist', dd['v_txt']).split(' (')[0].replace('ensemble', dd['ref_lib'].lower())} "
                             f"({dd['ref_txt']} km){lien_d}{dd['pos_txt']}" if sens_d
                             else f"{dd['ref_lib'].lower()} : {dd['ref_txt']} km{lien_d}{dd['pos_txt']}"), "position": dd["pos_txt"],
                     "sens": sens_d})
    if tot:
        # « 6 des 10 structures sont confirmées » : écrit « 6 … sur 10 », le chiffre se lisait comme une proportion
        if tot == 1:
            n_c, t_c = 1, "structure de soins psychiques, " + ("confirmée" if confirmees else "pas encore confirmée")
        elif confirmees:
            n_c, t_c = confirmees, f"des {tot} structures de soins psychiques {'sont confirmées' if confirmees > 1 else 'est confirmée'}"
        else:
            n_c, t_c = "aucune", f"des {tot} structures de soins psychiques n'est encore confirmée"
        cles.append({"id": "structures", "n": n_c, "texte": t_c,
                     "rep": "par la liste de l'établissement ou une source indépendante"})
    # la même tournure dans le bloc Confiance : « 6 des 10 structures … sont confirmées »
    f["confiance_structures"] = "" if not tot else (
        f"{n_c[:1].upper() + n_c[1:] if isinstance(n_c, str) else n_c} {t_c}" if tot > 1
        else "La structure de soins psychiques " + ("est confirmée" if confirmees else "n'est pas encore confirmée"))
    f["cles"] = cles
    f["concordance"] = {"psychologues": dn.concordance.get("Psychologues"),
                        "psychiatres": next((v for k, v in dn.concordance.items() if k.startswith("Psychiatres")), None)}
    # limites propres au territoire, écrites en tête de fiche (Mayotte partout, structures incomplètes outre-mer)
    f["limites_territoire"] = []
    mayotte = code == "976" or (lv == "epci" and dep == "976") or (lv == "reg" and code == "06")
    if mayotte and dn.limites.get("mayotte"):
        f["limites_territoire"].append(dn.limite("mayotte")["court"])
    lieux = dn.limite("lieux", lv, code) or {}
    if not lieux.get("territoire") and lv == "epci" and dep:
        lieux = dn.limite("lieux", "dep", dep) or {}
    if lieux.get("territoire"):
        f["limites_territoire"].append(lieux["territoire"])
    f["phrases"] = phrases_tableaux(f, lv)
    # la clé en mots sous un tableau, le même texte que dans les constats (affichage.CLE_CONTRAIRE)
    f["contraire"] = {k: AF.cle_contraire(ecart_contraire(lignes), lv) for k, lignes in
                      (("sm_pro", f["sm_pro"]), ("sante_pro", f["sante_pro"]),
                       ("structures", [s["ligne"] for s in f["structures"]]))}
    # la même clé, toujours écrite dans « Lire une réglette » et en tête des constats : l'ensemble tiré par les
    # territoires peuplés se comprend avant de lire le premier chiffre (relecture de clarté du 31 octobre 2026)
    f["cle_ensemble"] = AF.cle_contraire("haut", lv)
    # sous les tuiles, la clé du « mais » qu'elles montrent (une distance plus loin que l'ensemble et pourtant plus près
    # que la plupart, Ardennes, Chinon), la clé générale sinon (relecture v2 des fiches construites, mineur 4)
    sens_t = list(dict.fromkeys(t["sens"] for t in f["cles"] if t.get("sens")))
    f["cle_tuiles"] = AF.cle_contraire_plusieurs(sens_t, lv) if sens_t else f["cle_ensemble"]
    f["source_recours"] = _source_recours(dn)
    f["autour"] = _domaines(dn, lv, code, dep)
    f["sae"] = _sae(dn, lv, code, dep)
    f["evolution"] = _evolution(dn, lv, code, dep)
    f["exercice"] = _exercice(dn, lv, code, dep)
    f["parcours"] = _parcours(dn)
    f["secteurs_psy"] = _secteurs_psy(dn, lv, code, dep)
    f["sm_autres"] = _sante_mentale_autres(dn, lv, code, dep)
    f["sm_autres_n"] = sum(1 for x in f["sm_autres"] for r in x["rows"] if not r.get("sous"))
    f["region_seule"] = _region_seule(dn, lv, code)
    return f


def _ecartes(lignes: list) -> tuple[list, list]:
    """Noms des lignes dont l'écart est coloré par la règle d'affichage, au-dessus puis en dessous de l'ensemble."""
    haut, bas, parent = [], [], ""
    for l in lignes:
        nom = l["lib"].split(",")[0].lower()
        if l.get("sous"):
            nom = f"{parent} libéraux"   # « dont libéraux » sous les psychologues : « psychologues libéraux »
        else:
            parent = nom
        (haut if l.get("couleur") == "haut" else bas if l.get("couleur") == "bas" else []).append(nom)
    return haut, bas


def _liste(mots: list) -> str:
    return mots[0] if len(mots) == 1 else ", ".join(mots[:-1]) + " et " + mots[-1]


def ecart_contraire(lignes: list) -> str | None:
    """« haut » quand une ligne du tableau est sous l'ensemble et pourtant plus haute que la plupart des territoires
    (l'ensemble, pesé par les habitants, est tiré vers le haut par les territoires peuplés), « bas » dans l'autre sens,
    None sinon : la clé en mots sous le tableau ne paraît que dans ces cas (31 octobre 2026)."""
    for l in lignes:
        if l.get("code") == "aucun" or not l.get("pos_txt"):
            continue
        ecrit = l.get("kind") in ("prof", "lieux") and bool(l.get("e_mots")) and l.get("code") != "petit"
        sens = AF.contraire(l.get("e"), ecrit, l.get("txt"), l.get("ref_txt"), l["pos_txt"])
        if sens:
            return sens
    return None


def phrase_professions(noms: list, sens: str, ens: str) -> str:
    """« Les psychologues sont nettement en dessous de l'ensemble des départements. » ; au-delà de deux lignes, la liste
    sans nombre ni article répété : « Nettement en dessous de l'ensemble des départements : médecins généralistes, … et
    pédiatres. » Sans nombre, parce qu'une ligne « libéraux » n'est pas une profession de plus (décision du 31 octobre
    2026, voie A : la phrase-liste reste à gauche, phrase_liste)."""
    if len(noms) <= 2:
        return f"{_liste(['les ' + n for n in noms])} sont nettement {sens} {ens}."
    return f"nettement {sens} {ens} : {_liste(noms)}."


def phrase_liste(haut: list, bas: list) -> bool:
    """Une phrase de tête qui énumère plus de deux lignes du tableau se lit comme une liste et reste à gauche : la
    direction visuelle ne justifie jamais une liste (lignes lâches de « masseurs-kinésithérapeutes, chirurgiens-dentistes,
    … », 31 octobre 2026)."""
    return len(haut) + len(bas) > 2


def phrases_tableaux(f: dict, lv: str) -> dict:
    """Phrase de lecture en tête de chaque tableau de la fiche, descriptive, sans cause ni classement : ce qui s'écarte
    nettement de l'ensemble (règle des couleurs), sinon que rien ne s'en écarte."""
    niv = NIV_PLURIEL[lv]
    out = {}
    for cle, quoi in (("sm_pro", "professions de la santé mentale"), ("sante_pro", "professions de santé")):
        haut, bas = _ecartes([l for l in f[cle] if l.get("txt")])
        lignes = [l for l in f[cle] if not l.get("sous") and l.get("txt")]
        if not haut and not bas:
            out[cle] = (f"Aucune des {len(lignes)} {quoi} ne s'écarte nettement de l'ensemble des {niv}, compte tenu "
                        f"du hasard.") if lignes else ""
        else:
            # chaque ligne nomme une profession au pluriel : « les psychologues libéraux », en phrases séparées
            # (remarque du 31 octobre 2026)
            m, ens = [], f"de l'ensemble des {niv}"
            for noms, sens in ((bas, "en dessous"), (haut, "au-dessus")):
                if noms:
                    m.append(phrase_professions(noms, sens, ens))
                    ens = "de l'ensemble"
            reste = [l for l in lignes if l["lib"].split(",")[0].lower() not in haut + bas]
            if reste:
                qui = "les autres professions" if len(reste) > 1 else "l'autre profession"
                m.append(f"Pour {qui}, l'écart à l'ensemble reste dans la marge de 0,8 à 1,25 fois ou dans ce que le "
                         f"hasard explique.")
            out[cle] = " ".join(p[:1].upper() + p[1:] for p in m)
            if phrase_liste(haut, bas):
                out[cle + "_liste"] = True
    tot, conf = f.get("structures_total") or 0, f.get("structures_confirmees") or 0
    types = sum(1 for s in f.get("structures", []) if s.get("n") and s["id"][len("lieux_"):] not in _types_par_public())
    out["structures"] = (f"{tot} structure{'s' if tot > 1 else ''} de soins psychiques {'sont inscrites' if tot > 1 else 'est inscrite'}, "
                         f"de {types} type{'s' if types > 1 else ''}, dont {conf} confirmée{'s' if conf > 1 else ''}."
                         if tot else "Aucune structure de soins psychiques n'est inscrite dans le territoire ; la distance à la plus proche est donnée plus bas.")
    for cle in ("sm_dist", "sante_dist"):
        l = next((x for x in f[cle] if x.get("txt")), None)
        if not l:
            out[cle] = ""
            continue
        nom = l['lib'][0].lower() + l['lib'][1:] if not l['lib'].startswith('CMP') else l['lib']
        out[cle] = (f"Un {nom} se trouve {AF.DANS_COMMUNE}, face à {l['ref_txt']} km pour l'ensemble des {niv}."
                    if AF.distance_nulle(l["txt"]) else
                    f"La moitié des habitants vit à moins de {l['txt']} km d'un {nom}, face à {l['ref_txt']} km pour l'ensemble des {niv}.")
    if f.get("sm_recours"):
        n = f.get("recours_niveau") or ("", "départements")
        if not any(l.get("txt") for l in f["sm_recours"]):
            out["recours"] = (f"Ces taux ne sont pas publiés pour les {n[1]} ; ils se lisent sur la fiche de chaque "
                              f"département.")
        else:
            out["recours"] = (f"Ces taux ne sont publiés que par département : ils sont ceux de son département, situé parmi les {n[1]}."
                              if lv == "epci" else f"Ces taux sont situés parmi les {n[1]}, à âge égal.")
    return out


def _valeur_fine(dn, lv, code, dep, ind_id):
    """Valeur au niveau du territoire, ou à son département pour une intercommunalité."""
    r = dn.contexte(lv, code, ind_id)
    if r is None and lv == "epci" and dep in dn.pos["dep"]:
        return dn.contexte("dep", dep, ind_id, "dep"), "dep"
    return r, None


def _sante_mentale_autres(dn, lv, code, dep):
    """Les autres indicateurs de santé mentale, de tous les domaines, rangés par domaine, sous la bande du haut."""
    par = {}
    for ind_id, (_, ind) in dn.ctx.items():
        if ind_id in DEJA_EN_TETE or ind_id.startswith(("lieux_", "sae_")) or not D.sante_mentale(ind):
            continue
        r, echelle = _valeur_fine(dn, lv, code, dep, ind_id)
        if r is None:
            continue
        ligne = _ligne(libelle(ind, dn.sd), r, couleur=False,
                       limite=dn.limite(ind_id, lv, code), ident=ind_id, T=dn.T)
        ligne["id"], ligne["echelle"], ligne["defn"] = ind_id, echelle, ind.get("explication")
        if courte(ind, lv):
            ligne["defn_court"] = courte(ind, lv)
        # fourchette publiée par Santé publique France, sur la fiche du niveau qui la porte (une région ; maquette
        # validée le 23 novembre 2026, prototypes/intervalle_barometre/)
        if echelle is None:
            avec_fourchette(dn, ligne, lv, code, ind_id)
        par.setdefault(D.classer(ind)[0], []).append(ligne)
    cat = {e["id"]: e for e in dn.catalogue()}
    out = []
    for d in D.DOMAINES:
        if d["id"] not in par:
            continue
        rows = accrocher_sous_lignes(par[d["id"]])
        avec_ic = [l for l in rows if l.get("ic")]
        out.append({"nom": d["nom"], "rows": rows,
                    "lire_plus": phrases_fourchette(avec_ic, cat, toutes=len(avec_ic) == len(rows)) if avec_ic else ""})
    return out


# -- indicateurs publiés seulement par région, sur la fiche d'un département (maquette validée le 14 novembre
# 2026, prototypes/entrees/v2_fiche/) ----------------------------------------------------------------------------------
# « dans la marge d'incertitude » quand l'intervalle publié contient la région médiane : proposé le 14 novembre 2026
# (relecture, C2), validé le 23 novembre 2026 sur maquette (prototypes/intervalle_barometre/). Sur la fiche d'un
# département, la mention suit la ligne « Région médiane : 15,5 » ; sur celle d'une région, elle a sa ligne.
MARGE_INCERTITUDE = True
MARGE_TEXTE = ", écart dans la marge d'incertitude"
MARGE_LIGNE = "écart à la médiane dans la marge d'incertitude"
LIRE_MARGE = ("Quand elle contient la valeur de la région médiane, l'écart à la médiane n'est pas assez grand, au regard "
              "de la précision de la mesure, pour être tenu pour établi : la mention « dans la marge d'incertitude » le "
              "dit sous la position.")
# la région nommée dans les phrases : la Corse et les régions d'outre-mer par leur nom et son article, les autres
# « la région Auvergne-Rhône-Alpes »
REGION_DITE = {"94": "la Corse", "01": "la Guadeloupe", "02": "la Martinique", "03": "la Guyane", "04": "La Réunion",
               "06": "Mayotte"}
NOMBRE_MOTS = {1: "Une", 2: "Deux", 3: "Trois", 4: "Quatre", 5: "Cinq", 6: "Six", 7: "Sept", 8: "Huit", 9: "Neuf",
               10: "Dix"}


def seulement_region(dn: Donnees) -> list[str]:
    """Les indicateurs de santé mentale que le catalogue ne publie que par région, dans l'ordre du catalogue, jamais un
    indicateur marqué sensible : une base régionale ajoutée au catalogue y prend place d'elle-même."""
    return [e["id"] for e in dn.catalogue() if e.get("niveaux") == ["reg"] and not e.get("sensible")
            and e["id"] in dn.ctx and D.sante_mentale(dn.ctx[e["id"]][1])]


def bornes_intervalle(v_txt: str, bas: float, haut: float) -> tuple[str, str]:
    """Bornes de l'intervalle de confiance écrites au nombre de décimales de la valeur affichée, avec une décimale de
    plus quand l'intervalle est plus étroit que dix unités de sa dernière décimale : la satisfaction de la vie, 7,12 à
    7,26, arrondie à 7,1 et 7,3, semblait contenir la région médiane 7,1 (relecture du 14 novembre 2026, R2)."""
    n = len(v_txt.split(",")[1]) if "," in v_txt else 0
    k = n + 1 if haut - bas < 10 * 10 ** -n - 1e-12 else n

    def ecrire(x):
        r = AF._arr(x, k)
        return ("−" if r < 0 else "") + f"{abs(r):,.{k}f}".replace(",", FINE).replace(".", ",")
    return ecrire(bas), ecrire(haut)


def dans_marge(ic: tuple | None, ref: float | None) -> bool:
    """L'intervalle publié (valeur, bas, haut) contient le repère des régions, sur leurs valeurs non arrondies."""
    return ic is not None and ref is not None and ic[1] <= ref <= ic[2]


def _decimales(txt: str) -> int:
    return len(txt.split(",")[1]) if "," in txt else 0


def _ecrire_dec(x: float, k: int) -> str:
    r = AF._arr(x, k)
    return ("−" if r < 0 else "") + f"{abs(r):,.{k}f}".replace(",", FINE).replace(".", ",")


def decimales_fourchette(dn, ind: str) -> int:
    """Le plus grand nombre de décimales des bornes écrites d'un indicateur, toutes régions comprises (0 sans fourchette) :
    la médiane s'écrit ainsi partout où une fourchette l'accompagne."""
    cache = dn.__dict__.setdefault("_dec_ic", {})
    if ind not in cache:
        k = 0
        for (lv, code, i), x in dn.intervalles().items():
            if lv != "reg" or i != ind:
                continue
            cel = dn.contexte("reg", code, ind)
            if cel and cel.get("v_txt"):
                k = max(k, _decimales(bornes_intervalle(cel["v_txt"], x[1], x[2])[0]))
        cache[ind] = k
    return cache[ind]


def avec_fourchette(dn, l: dict, lv: str, code: str, ind: str) -> bool:
    """Pose sur une ligne de fiche la fourchette publiée par Santé publique France (l["ic"]) et, quand elle contient la
    région médiane, la mention (l["marge"]). Quand les bornes ont une décimale de plus que la valeur, la médiane de la
    ligne (« Région médiane », réglette) est écrite avec ces décimales : « entre 7,12 et 7,26 » et « médiane 7,1 » se
    contredisaient, la médiane exacte étant 7,14, et « entre 6,98 et 7,13 » semblait contenir 7,1 sans contenir 7,14
    (relectures de la maquette du 23 novembre 2026)."""
    l.setdefault("ic", None)
    l.setdefault("marge", "")
    x = dn.intervalles().get((lv, code, ind))
    v = l.get("v")
    # l'intervalle n'est écrit que s'il accompagne la valeur publiée elle-même
    if not (l.get("txt") and x and v is not None and abs(x[0] - v) <= 1e-6 * max(1.0, abs(x[0]))):
        return False
    l["ic"] = bornes_intervalle(l["txt"], x[1], x[2])
    # décimales de la médiane choisies par indicateur, les mêmes sur toutes les fiches et dans la figure des pages
    # d'indicateur (relecture indépendante du 23 novembre 2026 : choisies ligne par ligne, deux fiches pouvaient écrire
    # 7,1 et 7,14)
    k = decimales_fourchette(dn, ind)
    ref = l.get("ref")
    if k > _decimales(l["txt"]) and ref is not None and l.get("ref_type") == "mediane_territoires":
        ancien, m = l.get("ref_txt") or "", _ecrire_dec(ref, k)
        l["ref_txt"] = m
        if l.get("reg"):
            if ancien:
                l["reg"]["aria"] = l["reg"]["aria"].replace(f"{(l.get('ref_lib') or '').lower()} {ancien}",
                                                            f"{(l.get('ref_lib') or '').lower()} {m}")
            if l["reg"].get("h") and l["reg"]["h"].get("med_txt") is not None:
                l["reg"]["h"]["med_txt"] = m
    if MARGE_INCERTITUDE and dans_marge(x, ref):
        l["marge"] = MARGE_TEXTE
    return True


def phrases_fourchette(lignes: list[dict], cat: dict, toutes: bool = True) -> str:
    """Le « Comment lire » des fourchettes : d'où elles viennent (enquête ou estimation, d'après la source du catalogue)
    et ce que dit la mention. toutes, chaque ligne du groupe a sa fourchette."""
    enquete = {_enquete(cat.get(l["id"])) for l in lignes}
    debut = ("Sous la valeur, la fourchette publiée par Santé publique France (intervalle de confiance)" if toutes else
             "Sous la valeur des mesures de Santé publique France, la fourchette qu'elle publie (intervalle de confiance)")
    if enquete == {True}:
        p = debut + " : l'enquête interroge un échantillon d'adultes, et la valeur pour l'ensemble des adultes de la " \
                    "région se trouve probablement dans cette fourchette."
    elif enquete == {False}:
        p = debut + " : ce sont des estimations, et la valeur vraie pour la région se trouve probablement dans cette " \
                    "fourchette."
    else:
        p = debut + ". Les mesures d'enquête sont calculées sur un échantillon d'adultes, les autres sont des " \
                    "estimations : la valeur vraie pour la région se trouve probablement dans cette fourchette."
    return p + (" " + LIRE_MARGE if MARGE_INCERTITUDE else "")


def _qui_publie(e: dict | None) -> tuple[str, bool]:
    """Qui ne donne pas la mesure, dit d'après la source du catalogue : « Le portail Odissé de Santé publique France »
    (relecture du 14 novembre 2026, C1 : ce qui se vérifie dans le fichier, et non « Santé publique France ne publie
    pas »). Rend aussi si la source est le portail Odissé."""
    src = (e or {}).get("source") or ""
    if "portail Odissé" in src:
        return "Le portail Odissé de Santé publique France", True
    return f"La source, {src.split(',')[0]}," if src else "La source", False


def _enquete(e: dict | None) -> bool:
    """Une mesure d'enquête (le Baromètre de Santé publique France), et non une estimation, d'après la source du
    catalogue."""
    return "Baromètre" in ((e or {}).get("source") or "")


def _region_seule(dn: Donnees, lv: str, code: str) -> dict | None:
    """Sur la fiche d'un département, les indicateurs publiés seulement par région, avec la valeur de sa région : la
    même ligne que la fiche de la région (même cellule de la règle d'affichage, même réglette, même position, même
    repère, même définition et même limite), l'intervalle de confiance publié quand il existe, et le nom vers la page
    de l'indicateur. Une mesure absente pour la région le dit, jamais un 0 ni une case vide."""
    if lv != "dep":
        return None
    ids = seulement_region(dn)
    nom_r = dn.unite("dep", code).get("p")
    rc = next((u["c"] for u in dn.niv["reg"]["units"] if u["nm"] == nom_r), None)
    if not ids or rc is None:
        return None
    from .fiche_indicateur import slug
    pr = REGION_DITE.get(rc, f"la région {nom_r}")
    cat = {e["id"]: e for e in dn.catalogue()}
    lignes = []
    for i in ids:
        ind = dn.ctx[i][1]
        cel = dn.contexte("reg", rc, i)
        l = _ligne(libelle(ind, dn.sd), cel, couleur=False, limite=dn.limite(i, "reg", rc), ident=i, T=dn.T)
        l.update({"id": i, "defn": ind.get("explication"), "page": f"indicateur/{slug(i)}.html", "niv": f"reg:{rc}",
                  "ancre": "l-reg-" + "".join(ch if ch.isalnum() else "-" for ch in i.lower()).strip("-"),
                  "ic": None, "marge": "", "pourquoi": "", "odisse": _qui_publie(cat.get(i))[1]})
        if l["txt"]:
            avec_fourchette(dn, l, "reg", rc, i)
        else:
            l["pourquoi"] = f"{_qui_publie(cat.get(i))[0]} ne donne pas cette mesure pour {pr}."
        lignes.append(l)
    publies = sum(1 for l in lignes if l["txt"])
    manque = len(lignes) - publies
    odisse = all(l["odisse"] for l in lignes if not l["txt"])
    # sources du catalogue, chacune avec ses années, puis la licence (par source si elles diffèrent)
    par_src: dict = {}
    for i in ids:
        e = cat.get(i) or {}
        s = par_src.setdefault(e.get("source") or "", {"annees": set(), "lic": []})
        s["annees"].update(str(a) for a in e.get("annees") or [])
        if e.get("licence") and e["licence"] not in s["lic"]:
            s["lic"].append(e["licence"])
    lics = list(dict.fromkeys(x for s in par_src.values() for x in s["lic"]))
    morceaux = [s + (f" ({', '.join(sorted(v['annees']))})" if v["annees"] else "")
                + (f", {', '.join(v['lic'])}" if len(lics) > 1 and v["lic"] else "") for s, v in par_src.items() if s]
    source = "Sources : " + " ; ".join(morceaux) + "." + (f" {lics[0]}." if len(lics) == 1 else "")
    if publies:
        refs = {l["ref_lib"] for l in lignes if l["txt"]}
        avec = "avec la région médiane" if refs == {AF.MEDIANE["reg"]} else "avec leur repère"
        p = [f"Ces mesures ne sont publiées que par région. Chaque ligne donne la valeur de {pr}, à laquelle appartient "
             f"le département, et non celle du département. Elle la situe parmi les régions, {avec}."]
        avec_ic = [l for l in lignes if l["ic"]]
        if avec_ic:
            # enquête (Baromètre) ou estimation (décès attribuables) : la phrase dit d'où vient la fourchette de chacune
            # (relecture indépendante du 14 novembre 2026, défaut 2), et garde les deux mots du site (C3)
            p.append(phrases_fourchette(avec_ic, cat))
        if manque:
            p.append(f"{NOMBRE_MOTS.get(manque, manque)} mesure{'s' if manque > 1 else ''} "
                     f"n'{'ont' if manque > 1 else 'a'} pas de valeur{' sur le portail Odissé' if odisse else ' dans sa source'} "
                     f"pour {pr}.")
        lire = " ".join(p)
        titre = f"Connus seulement pour {pr}"
    else:
        qui = "Le portail Odissé de Santé publique France n'en donne" if odisse else "Leurs sources n'en donnent"
        # Mayotte : le Baromètre de 2024 ne la couvre pas (maquette validée le 14 novembre 2026). La raison n'est dite
        # que des mesures de 2024 du Baromètre, pas des autres (relecture indépendante du 14 novembre 2026, défaut 3).
        n24 = sum(1 for l in lignes if _enquete(cat.get(l["id"])) and "2024" in
                  {str(a) for a in (cat.get(l["id"]) or {}).get("annees") or []})
        pourquoi = (f" ; {'les ' + NOMBRE_MOTS.get(n24, str(n24)).lower() if n24 > 1 else 'la'} mesure"
                    f"{'s' if n24 > 1 else ''} de 2024 du Baromètre de Santé publique France "
                    f"port{'ent' if n24 > 1 else 'e'} sur la France hexagonale et quatre départements et régions "
                    f"d'outre-mer, sans Mayotte") if rc == "06" and n24 else ""
        lire = (f"Ces {len(lignes)} mesures ne sont publiées que par région. {qui} aucune pour {pr}{pourquoi}. Chaque nom "
                f"mène à la page de l'indicateur, sa définition et ses limites.")
        titre = f"Publiés seulement par région, absents pour {pr}"
    return {"titre": titre, "lire": lire, "source": source, "code": rc, "nom": nom_r, "pr": pr, "lignes": lignes,
            "publies": publies, "manque": manque}


def _domaines(dn: Donnees, lv, code, dep):
    """Sept domaines repliés : indicateurs hors santé mentale de chaque domaine, au niveau le plus fin publié."""
    lignes = {}
    for ind_id, (_, ind) in dn.ctx.items():
        if ind_id in DEJA_EN_TETE:
            continue
        dom, sous = D.classer(ind)
        if dom == "offre" or D.sante_mentale(ind):
            continue
        r, echelle = _valeur_fine(dn, lv, code, dep, ind_id)
        if r is None:
            continue
        ligne = _ligne(libelle(ind, dn.sd), r, couleur=False, limite=dn.limite(ind_id, lv, code), ident=ind_id, T=dn.T)
        ligne["id"], ligne["echelle"], ligne["defn"] = ind_id, echelle, ind.get("explication")
        if courte(ind, lv):
            ligne["defn_court"] = courte(ind, lv)
        lignes.setdefault(dom, []).append(ligne)
    for rows in lignes.values():
        accrocher_sous_lignes(rows)
    sortie = []
    for d in D.DOMAINES:
        if d.get("centre"):
            continue
        rows = lignes.get(d["id"], [])
        phares = [r for i in d.get("phares", []) for r in rows if r["id"] == i]
        # une sous-ligne suit sa ligne parmi les phares (population concernée)
        phares = [x for p in phares for x in [p] + [r for r in rows if r.get("sous") and r["id"].startswith("distp_")
                                                     and r["id"][6:] == p["id"][5:]]]
        autres = [r for r in rows if r not in phares]
        # une sous-ligne (population concernée) n'est pas un indicateur de plus : ni dans le compte, ni dans la marge
        # (relecture du 10 novembre 2026, 8 indicateurs annoncés pour 5 dans les Distances de l'Aveyron)
        meres = [r for r in rows if not r.get("sous")]
        # seuls les indicateurs qui portent un écart à leur repère comptent (une distance n'en porte pas) :
        # « Sur les 8 indicateurs du domaine, aucun ne sort de la marge » se lisait sous des distances bien
        # plus courtes que l'ensemble (relecture du 28 novembre 2026)
        avec_e = [r for r in meres if r["e"] is not None]
        haut = sum(1 for r in avec_e if r["e"] + 1 > AF.PROCHE[1])
        bas = sum(1 for r in avec_e if r["e"] + 1 < AF.PROCHE[0])
        reperes = {r.get("ref_type") == "mediane_territoires" for r in avec_e}
        sortie.append({"id": d["id"], "nom": d["nom"], "rows": rows, "phares": phares or rows[:5],
                       "autres": autres if phares else rows[5:],
                       "synthese": synthese(len(meres), haut, bas, len(avec_e), reperes),
                       "haut": haut, "bas": bas,
                       "croiser": d.get("croiser"), "lire": _lire_domaine(d, rows, bool(avec_e))})
    return sortie


def _lire_domaine(d, rows, compte: bool = True) -> str:
    """« Comment lire » d'un domaine du contexte (rapports territoriaux, repris le 31 octobre 2026) : ce que le domaine
    éclaire, puis ce que disent les allocations et la protection de l'enfance quand le domaine les montre."""
    ids = {r["id"] for r in rows}
    # « besoin de soins » n'est dit qu'une fois par domaine : l'état de santé et le recours le disent dans leur propre
    # phrase (domaines.py), et ne décrivent pas des « conditions de vie » (audit du 27 novembre 2026)
    p = [d["pourquoi"]]
    if d["id"] == "violences":
        # victimes enregistrées et lieux d'aide (maquette du 18 décembre 2026) : ni conditions de vie ni besoin de soins
        p.append("Ces indicateurs comptent des victimes enregistrées par la police et la gendarmerie, pas les violences "
                 "subies, et la distance aux lieux d'aide recensés.")
    elif "besoin de soins" not in d["pourquoi"]:
        p.append("Ces indicateurs décrivent les habitants et leurs conditions de vie, ils ne mesurent pas un besoin de "
                 "soins.")
    # seulement quand le domaine a un comptage en tête : les distances n'en ont plus (audit du 30 novembre 2026, la
    # phrase restait sous 2 752 sections Distances et mobilité)
    if compte:
        p.append("Le comptage en tête du domaine suit la seule marge de 0,8 à 1,25 fois le repère, sans test du hasard, "
                 "et aucune couleur ne marque ces écarts.")
    if any(i.startswith("caf_") for i in ids):
        p.append("L'AAH, l'AEEH et le RSA signalent un handicap reconnu ou une situation de pauvreté.")
    if any("enfance" in i or i.startswith(("ase_", "aide_sociale")) for i in ids):
        p.append("Les chiffres de la protection de l'enfance décrivent l'activité du département.")
    return " ".join(p)


def _reunir(sources: list) -> str:
    """« Santé publique France, portail Odissé, d'après le CépiDc et d'après le PMSI-MCO » : le début commun de deux
    sources n'est écrit qu'une fois (coupé à la dernière virgule commune)."""
    if len(sources) < 2:
        return sources[0] if sources else ""
    import os
    pref = os.path.commonprefix(sources)
    pref = pref[:pref.rfind(", ") + 2] if ", " in pref else ""
    return pref + " et ".join(x[len(pref):] for x in sources)


def _source_recours(dn) -> str:
    """Sources du tableau des recours, chacune avec la licence que lui donne le catalogue, la même que sur la carte
    du constat : le tableau disait « Licence Ouverte 2.0 » pour les ALD, que le catalogue donne sous Licence Ouverte
    1.0 (relecture de clarté du 31 octobre 2026, défaut 5). La rediffusion des données de l'Assurance Maladie par le
    site, sous ODbL, est dite à part."""
    par_licence: dict = {}
    for i, _ in RECOURS_DEP:
        ind = (dn.ctx.get(i) or (None, {}))[1]
        if ind.get("source"):
            par_licence.setdefault(ind.get("licence") or "licence non précisée", []).append(ind["source"])
    morceaux = [f"{_reunir(list(dict.fromkeys(s)))}, {lic}" for lic, s in par_licence.items()]
    texte = "Sources : " + " ; ".join(morceaux) + "."
    if any("Assurance Maladie" in s for v in par_licence.values() for s in v):
        texte += " Le site rediffuse les données de l'Assurance Maladie sous ODbL, dans les fichiers suffixés _odbl."
    return texte


def _limite_recours(dn, i, lv, code):
    """Limite d'un indicateur de recours ; pour les ALD, la phrase courte et le champ du texte (régime général,
    reconnaissance à la demande du médecin)."""
    lim = dn.limite(i, lv, code)
    if lim and lim.get("cle") == "ald":
        lim = dict(lim, court=lim["court"] + " Elles sont reconnues à la demande du médecin et ne couvrent que le "
                                             "régime général.")
    return lim


def _niveau_dep(lv, code, dep):
    """Niveau et code où se lisent les données publiées par département : le département lui-même, celui d'une
    intercommunalité, ou la région."""
    return ("dep", dep) if lv == "epci" else (lv, code)


def _sae(dn, lv, code, dep):
    """Psychiatrie à l'hôpital (SAE), au département pour une intercommunalité, en lignes types avec la limite."""
    lv_d, code_d = _niveau_dep(lv, code, dep)
    rows = []
    for ind_id, (_, ind) in dn.ctx.items():
        if not ind_id.startswith("sae_"):
            continue
        r = dn.contexte(lv_d, code_d, ind_id, "dep" if lv == "epci" else None)
        if r is None:
            continue
        l = _ligne(libelle(ind, dn.sd), r, couleur=False, limite=dn.limite(ind_id, lv_d, code_d), ident=ind_id, T=dn.T)
        l["id"], l["defn"], l["bloc_dep"] = ind_id, ind.get("explication"), lv == "epci"   # le titre le dit déjà
        rows.append(l)
    return rows


def _signe(v):
    """Évolution en pour cent signé, écrite comme dans les rapports territoriaux (rapport_bases._signe), pour qu'un
    même chiffre soit identique sur les deux pages."""
    from .rapport_bases import _signe as signe
    return signe(v).replace("-", "−")


def _evolution(dn, lv, code, dep):
    """Évolution des densités depuis 2016 (séries de la DREES, evolution_offre_resume.csv), au département pour une
    intercommunalité, avec sa région et la France, comme dans les rapports territoriaux."""
    from .rapport_bases import EVOLUTION_FAMILLE
    SM, SANTE = config.SANTE_MENTALE, config.SANTE
    lv_d, code_d = _niveau_dep(lv, code, dep)
    reg = None
    if lv_d == "dep" and code_d in dn.pos["dep"]:
        nom_reg = dn.unite("dep", code_d).get("p")
        reg = next((u["c"] for u in dn.niv["reg"]["units"] if u["nm"] == nom_reg), None)
    idx = {(r["niveau"], r["code"], r["prof"]): r for r in dn.evol}
    out = {}
    for fam, cle in ((SM, "sm"), (SANTE, "sante")):
        lignes = []
        for p in EVOLUTION_FAMILLE[fam]:
            x, fr = idx.get((lv_d, code_d, p)), idx.get(("FR", "FR", p))
            if not x or not x.get("evolution_densite") or not fr:
                continue
            v = lambda r, c: float(r[c].replace(",", "."))   # noqa: E731
            rg = idx.get(("reg", reg, p)) if reg else None
            # densités de la DREES (pour 10 000) dans l'unité de la ligne de la profession, pour 100 000 pour une
            # profession rare comme les ophtalmologues (audit du 6 novembre 2026)
            k = par_habitants(dn.T.sd, p) / 1e4 if p in dn.T.profs else 1
            lignes.append({"lib": x["libelle"], "periode": f"{x['annee_debut']} à {x['annee_fin']}",
                           # arrondis de la règle unique (affichage.nombre), « de 3,7 à 3,9 » et non « de 3,73 à 3,92 »
                           "debut": nombre(v(x, "densite_debut") * k, "taux"), "fin": nombre(v(x, "densite_fin") * k, "taux"),
                           "ici": _signe(v(x, "evolution_densite")),
                           "region": _signe(v(rg, "evolution_densite")) if rg and rg.get("evolution_densite") else "",
                           "france": _signe(v(fr, "evolution_densite"))})
        out[cle] = lignes
    out["ou"] = dn.noms[lv_d].get(code_d, "") if lv == "epci" else ""
    out["region"] = bool(reg)
    return out


# professions dont la fiche montre où elles exercent (secteurs, structures de santé mentale, catégories FINESS,
# établissements), comme le bas de la page Carte de l'atlas, au département (31 octobre 2026)
EXERCICE_PROFS = {"sm": ["psychiatre", "psychologue"], "sante": ["medecin_generaliste"]}


def _barres(rows, total, k=None):
    rows = rows[:k] if k else rows
    m = max((n for _, n in rows), default=0) or 1
    return [{"lib": l, "n": nombre(n, "entier"), "pc": f"{round(n / total * 100)}{FINE}%" if total else "",
             "l": f"{n / m * 100:.1f}%"} for l, n in rows]


def _exercice(dn, lv, code, dep):
    """Où exercent les professionnels du département : secteur d'activité du RPPS, structures de santé mentale à numéro
    FINESS propre, catégorie FINESS des établissements et établissements qui en réunissent le plus. Données
    départementales (export._exercice_atlas et voisins) ; rien pour une région."""
    lv_d, code_d = _niveau_dep(lv, code, dep)
    if lv_d != "dep":
        return {}
    sd, out = dn.sd, {}
    for fam, profs in EXERCICE_PROFS.items():
        bloc = []
        for p in profs:
            # libellés d'affichage de la table unique (pipeline/libelles.csv), repassés ici pour que les formes
            # développées ajoutées à la table servent sans refaire les calculs
            sec = [(L.affichage(sd["secteurs"]["lib"][i], "RPPS secteur"), n) for i, n in (sd.get("secteurs", {}).get("v", {}).get(p, {}).get(code_d) or [])]
            ex = [(sd["exercice"]["lib"][i], n) for i, n in (sd.get("exercice", {}).get("v", {}).get(p, {}).get(code_d) or [])]
            cat = [(L.affichage(sd["categories"]["lib"][i]), n) for i, n in (sd.get("categories", {}).get("v", {}).get(p, {}).get(code_d) or [])]
            etab = sd.get("structures", {}).get(p, {}).get(code_d) or []
            if not sec and not cat:
                continue
            tc = sum(n for _, n in cat)
            bloc.append({"prof": p, "lib": dict(PROFS_SM + PROFS_SANTE).get(p, p), "secteurs": _barres(sec, sum(n for _, n in sec)),
                         "ex": _barres(ex, 0), "cat": _barres(cat, tc, 10), "cat_reste": len(cat) - 10 if len(cat) > 10 else 0,
                         "cat_reste_n": nombre(sum(n for _, n in cat[10:]), "entier") if len(cat) > 10 else "",
                         "etab": [{"rs": rs, "commune": c, "n": nombre(n, "entier")} for rs, c, n in etab]})
        out[fam] = bloc
    out["ou"] = dn.noms["dep"].get(code_d, "")
    out["intercommunalite"] = lv == "epci"
    return out


# du répertoire aux densités (France entière), étapes de l'atlas (atlas/moteur/atlas.js, ETAPES)
ETAPES = [(0, "Inscrits au répertoire", ""), (1, "Avec une activité déclarée", "sans activité déclarée"),
          (3, "Avec un lieu d'exercice", "sans lieu fixe (remplacements, exercice sans site)"),
          (6, "Comptés dans les densités", "seulement des activités non rattachées à un territoire")]


def _parcours(dn):
    """Du répertoire aux densités, pour les professions dont la fiche montre où elles exercent (France entière)."""
    out = {}
    for fam, profs in EXERCICE_PROFS.items():
        bloc = []
        for p in profs:
            v = (dn.sd.get("parcours") or {}).get(p)
            if not v:
                continue
            et = [e for e in ETAPES if v[e[0]]]
            tot, pr, etapes = v[et[0][0]], None, []
            for i, titre, raison in et:
                n = v[i]
                det = ""
                if pr is not None and pr > n:
                    det = f"− {nombre(pr - n, 'entier')} {raison}"
                    if i == 6:
                        d = [x for x in ((v[5], "en téléconsultation (soins à distance)"), (v[4], "sans soins à la population")) if x[0]]
                        if d:
                            det += ", dont " + " et ".join(f"{nombre(a, 'entier')} {b}" for a, b in d)
                etapes.append({"titre": titre, "n": nombre(n, "entier"), "l": f"{n / tot * 100:.1f}%", "det": det, "der": i == 6})
                pr = n
            bloc.append({"lib": dict(PROFS_SM + PROFS_SANTE).get(p, p), "etapes": etapes})
        out[fam] = bloc
    return out


SIGLES_ETABLISSEMENT = {"EPSM": "établissement public de santé mentale", "CHS": "centre hospitalier spécialisé",
                        "CHU": "centre hospitalier universitaire", "CH": "centre hospitalier"}


def reperes_secteurs(dn, code: str, pop_communes: dict | None = None, lv: str = "epci") -> dict:
    """Repères de la santé mentale d'une intercommunalité, là où la sectorisation est publiée
    (secteurs_psychiatrie.csv) : secteurs adultes (G) et infanto-juvéniles (I) qui couvrent ses communes, avec leur
    part des habitants (centres de population de l'INSEE, à défaut le nombre de communes), et l'établissement de
    rattachement. Un établissement est regroupé par son FINESS juridique et ne porte qu'un nom, le plus employé dans
    les arrêtés, avec la forme développée de son sigle : « EPSM Aisne » et « EPSMDA » désignaient le même
    établissement sous deux noms (relecture de clarté du 31 octobre 2026, défaut 2)."""
    toutes = dn._csv("secteurs_psychiatrie.csv")
    if lv == "epci":
        epci_de = {l["code"]: l["epci"] for l in dn._csv("accessibilite_communes.csv")}
        lignes = [l for l in toutes if epci_de.get(l["commune"]) == code]
    else:   # un département ou une région : toutes ses communes
        lignes = [l for l in toutes if l.get(lv) == code]
    out = {"publie": bool(lignes), "G": [], "I": [], "etabs": [], "source": ""}
    if not lignes:
        return out
    pop = pop_communes
    if pop is None:
        f = config.DONNEES / "intermediaire" / "centres_population_communes.parquet"
        try:
            import pandas as pd
            x = pd.read_parquet(f, columns=["code", "pop"])
            pop = dict(zip(x["code"].astype(str), x["pop"].astype(float)))
        except Exception:  # noqa: BLE001 (sans le fichier, la part des habitants n'est pas écrite)
            pop = {}
    noms: dict = {}
    fjs = {l["finess_entite_juridique"] for l in lignes}
    for l in toutes:   # le nom le plus employé dans tous les arrêtés, pas seulement pour ce territoire
        if l["finess_entite_juridique"] in fjs:
            noms.setdefault(l["finess_entite_juridique"], []).append(l["etablissement_responsable"])
    nom_de = {fj: max(sorted(set(n)), key=n.count) for fj, n in noms.items()}   # à égalité, le premier par ordre alphabétique
    tot = sum(pop.get(c, 0) for c in {l["commune"] for l in lignes})
    for t in ("G", "I"):
        sec: dict = {}
        for l in lignes:
            if l["type"] == t:
                sec.setdefault(l["secteur_psychiatrie"], {"fj": l["finess_entite_juridique"], "communes": set()})["communes"].add(l["commune"])
        # une commune partagée entre plusieurs secteurs (Lille, 3 secteurs adultes) n'est comptée dans la part d'aucun :
        # comptée en entier dans chacun, les parts dépassaient 100 % (relecture du 31 octobre 2026, M6). Sa population
        # n'est pas découpée par secteur dans les sources, on le dit sans pourcentage.
        nb_sec: dict = {}
        for x in sec.values():
            for c in x["communes"]:
                nb_sec[c] = nb_sec.get(c, 0) + 1
        partagees = {c for c, k in nb_sec.items() if k > 1}
        rangs = sorted(sec.items(), key=lambda kv: (-sum(pop.get(c, 0) for c in kv[1]["communes"] - partagees), kv[0]))
        for s, x in rangs:
            nb = len(x["communes"])
            seules, sh = x["communes"] - partagees, len(x["communes"] & partagees)
            p = sum(pop.get(c, 0) for c in seules) / tot if tot and seules else None
            part = "" if p is None else (f"moins de 1{FINE}%" if p < .01 else f"{round(100 * p)}{FINE}%")
            if sh:
                bout = f"une partie de {sh} commune{'s' if sh > 1 else ''} partagée{'s' if sh > 1 else ''} avec d'autres secteurs"
                part = f"{part}, et {bout}" if part else bout
            out[t].append({"code": s, "etab": nom_de[x["fj"]], "finess": x["fj"], "communes": f"{nb} commune{'s' if nb > 1 else ''}",
                           "part": part})
    for fj, nom in nom_de.items():
        types = [lib for t, lib in (("G", "adulte"), ("I", "infanto-juvénile")) if any(s["finess"] == fj for s in out[t])]
        sigle = nom.split()[0].rstrip(",")
        long = next((v for k, v in SIGLES_ETABLISSEMENT.items() if sigle == k or sigle.startswith(k) and k == "EPSM"), "")
        if sigle.startswith("EPSMD"):
            # EPSMD : établissement public de santé mentale départemental, du département de ses secteurs ; l'article
            # n'est écrit que devant une voyelle (« de l'Aisne »), sûr sans connaître le genre du nom
            deps = [l["dep"] for l in toutes if l["finess_entite_juridique"] == fj]
            nd = dn.noms["dep"].get(max(set(deps), key=deps.count), "") if deps else ""
            long = "établissement public de santé mentale départemental" + (
                f" de l'{nd}" if nd[:1].lower() in "aeiouyéèh" else f", {nd}" if nd else "")
        out["etabs"].append({"nom": nom, "long": long, "finess": fj, "types": " et ".join(types),
                             "secteurs": [s["code"] for t in ("G", "I") for s in out[t] if s["finess"] == fj]})
    l0 = lignes[0]
    doc, date = l0.get("document") or "", AF.date_longue(l0.get("date_document")) if l0.get("date_document") else ""
    # la date n'est ajoutée que si le titre de l'arrêté ne la porte pas déjà
    out["source"] = doc + (f", {date}" if date and date not in doc else "")
    return out


def series_courtes(resultats: Path) -> dict:
    """Effectifs de chaque profession, par territoire, aux dates des versions publiées (donnees/publication.json),
    lus dans effectifs_<niveau>_all.csv de chaque version : {(niveau, code, profession): [(date, effectif), ...]}."""
    pub = config.RACINE / "donnees" / "publication.json"
    dates = (json.loads(pub.read_text(encoding="utf-8-sig")).get("versions_publiees") or []) if pub.exists() else []
    profs = {p for p, _ in PROFS_SM + PROFS_SANTE}
    out: dict = {}
    for d in dates:
        for lv in NIVEAUX:
            f = resultats / d / f"effectifs_{lv}_all.csv"
            if not f.exists():
                continue
            with f.open(encoding="utf-8-sig") as fh:
                for l in csv.DictReader(fh, delimiter=";"):
                    for p in profs:
                        x = l.get("n_" + p)
                        if x not in (None, ""):
                            out.setdefault((lv, l["code"], p), []).append((d, int(float(x))))
    return out


def bornes_legende(bo: list, g: str) -> list[str]:
    """Bornes d'une légende de classes écrites selon la règle d'affichage ; si l'arrondi en rend deux identiques
    (« 2,2 » et « 2,2 »), toutes prennent une décimale de plus, pour que chaque classe se lise."""
    txt = [nombre(b, g) for b in bo]
    if len(set(txt)) == len(txt):
        return txt
    d = max(decimales(b, g) for b in bo) + 1
    return [f"{b:,.{d}f}".replace(",", FINE).replace(".", ",") for b in bo]


def serie_courte(pts: list | None) -> dict | None:
    """Petite courbe d'encre des effectifs aux versions publiées, échelle d'au moins 10 % de la valeur (direction
    visuelle, série courte) ; « plat » quand l'effectif bouge de moins de 2 % : la page n'écrit alors que la phrase."""
    if not pts or len(pts) < 2:
        return None
    lo, hi = min(n for _, n in pts), max(n for _, n in pts)
    marge = max(0.0, (0.10 * hi - (hi - lo)) / 2)
    lo2, hi2 = lo - marge, hi + marge
    ech = (lambda n: 21 - 18 * (n - lo2) / (hi2 - lo2)) if hi2 > lo2 else (lambda n: 12)  # noqa: E731
    xs = [4 + 88 * j / (len(pts) - 1) for j in range(len(pts))]
    return {"pts": " ".join(f"{x:.1f},{ech(n):.1f}" for x, (_, n) in zip(xs, pts)),
            "debut": (AF.date_longue(pts[0][0]), pts[0][1]), "fin": (AF.date_longue(pts[-1][0]), pts[-1][1]),
            "nb": len(pts), "fin_xy": (round(xs[-1], 1), round(ech(pts[-1][1]), 1)), "plat": hi - lo <= .02 * hi}


TEMPS_BORNES = [10, 15, 20, 30]   # minutes, nombres ronds, seuils de l'INSEE (config.ACCES_ROUTE_SEUILS) compris


def couches_carte(dernier: Path, site: Path) -> int:
    """Couches de la carte du territoire, un fichier par département dans presentation/couches/, chargé par la fiche
    avec les contours des communes (presentation/zone_fond) : l'intercommunalité de chaque commune, le temps de route
    médian de ses habitants vers le psychiatre libéral le plus proche (INSEE, temps_acces_communes.csv), et, là où la
    sectorisation est publiée, les contours des secteurs de psychiatrie (communes réunies, dans la projection des
    cartes) avec le point où écrire leur code."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from . import cartes_presentation as CP
    fond = site / "presentation" / "zone_fond"
    if not fond.exists():
        return 0

    def lire(nom):
        f = dernier / nom
        if not f.exists():
            return []
        with f.open(encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh, delimiter=";"))
    epci = {l["code"]: l["epci"] for l in lire("accessibilite_communes.csv")}
    temps = {l["code"]: round(float(l["temps_median_min"].replace(",", ".")), 1) for l in lire("temps_acces_communes.csv")
             if l.get("equipement") == "psychiatre_liberal" and l.get("temps_median_min")}
    sect: dict = {}
    for l in lire("secteurs_psychiatrie.csv"):
        sect.setdefault(l["dep"], {}).setdefault((l["type"], l["secteur_psychiatrie"]), set()).add(l["commune"])
    proj = CP.projection()
    sortie = site / "presentation" / "couches"
    sortie.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted(fond.glob("*.json")):
        dep = f.stem
        Z = json.loads(f.read_text(encoding="utf-8"))
        coms = list(Z["c"])
        out = {"e": {c: epci[c] for c in coms if c in epci}, "t": {c: temps[c] for c in coms if c in temps}, "s": {}}
        if dep in sect:
            ox, oy = Z["o"]
            poly = {}
            for c, anneaux in Z["c"].items():
                ps = []
                for a in anneaux:
                    x, y = a[0], a[1]
                    pts = [proj(ox + x / 1e4, oy + y / 1e4)]
                    for j in range(2, len(a), 2):
                        x += a[j]
                        y += a[j + 1]
                        pts.append(proj(ox + x / 1e4, oy + y / 1e4))
                    if len(pts) >= 3:
                        ps.append(Polygon(pts).buffer(0))
                poly[c] = ps
            for (t, code), cs in sorted(sect[dep].items()):
                g = unary_union([q for c in cs for q in poly.get(c, [])]).buffer(.15).buffer(-.15)
                if g.is_empty:
                    continue
                g = g.simplify(.2)
                parts = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
                d = "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in q.exterior.coords) + "Z" for q in parts if q.area > .05)
                pt = g.representative_point()
                out["s"].setdefault(t, []).append([code, d, round(pt.x, 1), round(pt.y, 1)])
        (sortie / f"{dep}.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        n += 1
    return n


def _secteurs_psy(dn, lv, code, dep):
    """Les secteurs de psychiatrie ne sont publiés que pour quelques régions (secteurs_psychiatrie.csv) : la fiche dit
    s'ils le sont pour ce territoire (plan des structures de l'atlas, 31 octobre 2026)."""
    deps = {r["dep"] for r in dn._csv("secteurs_psychiatrie.csv")}
    if lv == "reg":
        return any(dn.unite("dep", d).get("p") == dn.noms["reg"][code] for d in deps if d in dn.pos["dep"])
    return (dep if lv == "epci" else code) in deps


def synthese(n, haut, bas, n_e=None, reperes=frozenset({False})):
    """Phrase de tête d'un domaine du contexte, sans score ni classement : combien d'indicateurs sortent de la marge de
    0,8 à 1,25 fois le repère (pipeline/affichage.PROCHE). Ces indicateurs ne portent pas de couleur et le hasard n'y
    est pas testé : la phrase nomme la marge, et non un écart « net », mot réservé à la règle des couleurs de l'offre
    (synthese_offre ; relecture du prototype de fiche resserrée, 31 octobre 2026, M5).
    n, les indicateurs du domaine ; n_e, ceux qui portent un écart à leur repère (une distance n'en porte pas) ;
    reperes, pour ceux-là, vrai quand le repère est le territoire médian (taux qui ne s'additionne pas), faux quand
    c'est l'ensemble (relecture du 28 novembre 2026)."""
    if not n:
        return "Aucune base n'est encore intégrée dans ce domaine."
    n_e = n if n_e is None else n_e
    if not n_e:
        return ""   # aucun écart calculé (distances) : pas de phrase plutôt qu'un « aucun » trompeur
    if n_e < n:
        debut = (f"Sur les {n_e} indicateurs du domaine comparés à leur repère, " if n_e > 1
                 else "Sur le seul indicateur du domaine comparé à son repère, ")
        n = n_e
    else:
        debut = f"Sur les {n} indicateurs du domaine, " if n > 1 else "Sur l'indicateur du domaine, "
    # le mot qui nomme le repère, partout (règles du projet, partie 5)
    if reperes == {True}:
        marge = "la marge de 0,8 à 1,25 fois le territoire médian"
    elif reperes == {False}:
        marge = "la marge de 0,8 à 1,25 fois l'ensemble"
    else:
        marge = "la marge de 0,8 à 1,25 fois leur repère (l'ensemble, ou le territoire médian pour un taux qui ne s'additionne pas)"
    e = haut + bas
    if not e:
        return debut + f"aucun ne sort de {marge}." if n > 1 else debut + f"la valeur reste dans {marge}."
    if haut and bas:
        return debut + f"{e} sortent de {marge}, {haut} au-dessus et {bas} en dessous."
    qui = "la valeur" if n == 1 else "tous" if e == n else str(e)
    return debut + f"{qui} {'sont' if e > 1 else 'est'} {'au-dessus' if haut else 'en dessous'} de {marge}."


def synthese_offre(lignes: list, quoi: str) -> dict:
    """Comptage des écarts nets d'un tableau de l'offre : les lignes que la règle d'affichage colore (hors de 0,8 à
    1,25 fois l'ensemble et au-delà du hasard), parmi celles qui portent une valeur. Rend le nombre de lignes, ceux
    au-dessus et en dessous, et la phrase (« Sur les 18 professions et structures du tableau, 1 est nettement en
    dessous de l'ensemble. »), sans score ni classement."""
    offre = [l for l in lignes if l.get("offre") and l.get("txt")]
    haut, bas = (len(x) for x in _ecartes(offre))
    n, e = len(offre), haut + bas
    debut = f"Sur les {n} {quoi} du tableau, "
    if not n:
        phrase = ""
    elif not e:
        phrase = debut + "aucun ne s'écarte nettement de l'ensemble."
    elif haut and bas:
        phrase = debut + f"{e} s'écartent nettement de l'ensemble, {haut} au-dessus et {bas} en dessous."
    else:
        phrase = debut + f"{e} {'sont' if e > 1 else 'est'} nettement {'au-dessus' if haut else 'en dessous'} de l'ensemble."
    return {"n": n, "haut": haut, "bas": bas, "phrase": phrase}


# -- mise en forme et construction des pages ----------------------------------------------------------------------
# nombres écrits par la règle d'affichage (pipeline/affichage.nombre), anciens genres de ce module conservés
_GENRES = {"densite": "taux", "ctx": "taux", "ctx2": "taux"}


def ecart(e) -> str:
    return AF.ecart_txt(e)


def _nombre_filtre(v, genre="taux"):
    return nombre(v, _GENRES.get(genre, genre))


def confirmation(conf: dict) -> str:
    """Confirmation d'un type de structure, en peu de mots : « confirmée », « toutes confirmées », « dont 3 confirmées,
    1 à confirmer, 1 non confirmée ». « Sans source de confirmation » est expliqué dans « Comment lire »."""
    noms = (("confirmee", "confirmée", "confirmées"), ("recoupee", "recoupée", "recoupées"),
            ("verifier", "à confirmer", "à confirmer"), ("non_confirmee", "non confirmée", "non confirmées"),
            ("objet", "sans source de confirmation", "sans source de confirmation"))
    tot = sum(conf.get(c, 0) for c, _, _ in noms)
    for cle, un, plus in noms:
        if tot and conf.get(cle, 0) == tot:
            return un if tot == 1 else ("toutes " + plus if cle != "objet" else plus)
    morceaux = [f"{conf[c]} {plus if conf[c] > 1 else un}" for c, un, plus in noms if conf.get(c)]
    return ("dont " + ", ".join(morceaux)) if morceaux else "aucune confirmée"


def filtres(env):
    env.filters["nombre"] = _nombre_filtre
    env.filters["entier"] = lambda n: nombre(n, "entier")   # espace des milliers (« 11 179 inscrits »)
    from .lecture import minuscule
    env.filters["minuscule"] = minuscule
    env.filters["ecart"] = ecart
    env.filters["confirmation"] = confirmation
    from .libelles import casse_titre
    env.filters["casse"] = casse_titre


def parmi_les(lignes: list, lv_fiche: str) -> str:
    """« parmi les intercommunalités », ou le niveau où les lignes sont réellement situées : sur la fiche d'une
    intercommunalité, une valeur publiée par département est située parmi les départements, et le « Comment lire »
    disait « parmi les intercommunalités » au-dessus de « plus bas que 99 % des départements » (relecture du
    28 novembre 2026)."""
    # une valeur du département montrée sur une intercommunalité garde parfois le niveau de la fiche (statut
    # « departement », lu dans la clé « code » de la ligne) : elle est située parmi les départements
    niv = {"dep" if l.get("code") == "departement" else l.get("lv")
           for l in lignes if l.get("lv") and not l.get("sous")} or {lv_fiche}
    if len(niv) == 1:
        return f"parmi les {NIV_PLURIEL[niv.pop()]}"
    autres = sorted(niv - {lv_fiche}, key=["epci", "dep", "reg"].index)
    return (f"parmi les {NIV_PLURIEL[lv_fiche]}, ou parmi les "
            + " ou les ".join(NIV_PLURIEL[x] for x in autres) + " pour les valeurs publiées à leur niveau")


def _compte_position(c: dict, niv: str) -> str:
    """Ce que compte la position écrite à côté du chiffre : « plus haut que 71 % » compte les territoires dont la
    valeur est plus basse, « plus bas que 94 % » ceux dont elle est plus haute, et de même pour une distance. La fiche
    disait « compte les départements plus proches » sous « plus près que 94 % » (relecture du 28 novembre 2026)."""
    t = c.get("pos_txt") or ""
    for debut, compte in ((AF.SENS_POSITION["haut"], "dont la valeur est plus basse"),
                          (AF.SENS_POSITION["bas"], "dont la valeur est plus haute"),
                          (AF.SENS_POSITION["loin"], "dont la distance est plus courte"),
                          (AF.SENS_POSITION["pres"], "dont la distance est plus longue")):
        if t.startswith(debut):
            return f"La position, « {t} », compte les {niv} {compte}"
    return "Aucune position n'est donnée pour ce territoire"


def _pourquoi(dn: Donnees, k: dict, cat: dict, date_rpps: str | None) -> dict:
    """Ce que dit « Pourquoi on le dit » d'un constat : le calcul avec ses nombres, le repère, le hasard, la source
    datée avec sa licence, la limite."""
    c, lv = k["cel"], k["lv"]
    niv = NIV_PLURIEL[lv]
    e = cat.get(k["id"]) or {}
    calcul = []
    if c["kind"] in ("prof", "lieux"):
        S = dn.T.serie(k["id"], lv)
        base = S.base[dn.pos[lv][k["code"]]] if S else None
        un = c["n"] is not None and c["n"] < 2   # accord au singulier pour 0 et 1
        if c["kind"] == "prof":
            qui = ("inscrit" if un else "inscrits") + " au répertoire RPPS" + (f" du {date_rpps}" if date_rpps else "")
        else:
            qui = "structure inscrite" if un else "structures inscrites"
        rapporte = ("rapporté" if un else "rapportés") if c["kind"] == "prof" else ("rapportée" if un else "rapportées")
        # la base nommée telle qu'elle est : tous les habitants, ou le public d'une structure à part (moins de 15 ans,
        # 80 ans et plus) ; « public concerné » se lisait pour les CMP pour adultes, rapportés à tous les habitants
        # (relecture des fiches construites du 1er novembre 2026, mineur 5)
        from . import lieux_profil
        lab = lieux_profil.denominateur(k["id"][6:])[1] if c["kind"] == "lieux" else ""
        public = f"habitants de {lab}" if lab else "habitants"
        unite = AF.txt_unite(c['fac']) if c['kind'] == 'prof' else f'pour 100 000 {public}'
        if c["n"] == 0 and base:
            # jamais un 0 seul (règles du projet, partie 4, défaut M3) : « aucun inscrit », sans densité nulle
            calcul.append(f"{'Aucun inscrit au répertoire RPPS' + (f' du {date_rpps}' if date_rpps else '') if c['kind'] == 'prof' else 'Aucune structure inscrite'} "
                          f"pour {nombre(base, 'entier')} {public}.")
        elif c["n"] is not None and base:
            # un taux non publié (trop peu d'inscrits) n'est pas écrit : jamais « 37 843 habitants : pour 100 000. »
            # sans valeur (audit du 27 novembre 2026)
            calcul.append(f"{nombre(c['n'], 'entier')} {qui}, {rapporte} à {nombre(base, 'entier')} {public}"
                          + (f" : {c['v_txt']} {unite}." if c.get("v_txt") else "."))
        calcul.append(f"Le repère, « {c['ref_lib']} », est la {AF.NATURE_REPERE[c['ref_type']]} ({c['ref_txt']}). "
                      f"{_compte_position(c, niv)} ; {c['med_lib'].lower()} : "
                      # jamais un 0 seul (relecture du prototype resserré, m6) : « aucun inscrit », comme la réglette
                      f"{('aucun inscrit' if c['kind'] == 'prof' else 'aucune structure') if c['med'] == 0 else c['med_txt']}.")
        if c["statut"] in ("petit", "aucun"):
            calcul.append(f"Sous {AF.PETIT_EFFECTIF}, aucun écart n'est calculé ni coloré.")
        elif c["ref"] and base:
            a, b = AF._poisson_bornes(c["ref"] / c["fac"] * base)
            calcul.append(f"Si seul le hasard jouait, au taux de l'ensemble, l'effectif se trouverait 95 fois sur 100 entre "
                          f"{nombre(a, 'entier')} et {nombre(b, 'entier')}. Un écart n'est coloré que hors de cet intervalle "
                          f"et hors de 0,8 à 1,25 fois l'ensemble.")
    elif c["kind"] == "dist":
        calcul.append("Distance à vol d'oiseau entre le centre de la commune de chaque habitant et la structure la plus "
                      "proche, médiane des habitants du territoire.")
        calcul.append(f"Le repère, « {c['ref_lib']} », est la {AF.NATURE_REPERE[c['ref_type']]} ({c['ref_txt']} km). "
                      f"{_compte_position(c, niv)}.")
    else:
        calcul.append("Valeur publiée par la source pour le territoire" + (", lue au département" if k["echelle"] else "") + ".")
        calcul.append(f"Le repère, « {c['ref_lib']} », est la {AF.NATURE_REPERE[c['ref_type']]} ({c['ref_txt']}). "
                      f"{_compte_position(c, niv)}.")
    date = AF.date_longue(e.get("date")) if e.get("date") else None
    source = ", ".join(x for x in (e.get("source"), f"données du {date}" if date else None, e.get("licence")) if x)
    from .constats import limite_retenue
    lim = k.get("limite") or e.get("limite")
    return {"calcul": calcul, "source": source, "limite": lim if limite_retenue(dn, lim, c) else None}


# histogramme d'une réglette tel que gabarits/reglette.html l'écrit dans la page
RX_HIST = re.compile(r'(<svg class="rg-hist" viewBox="0 0 (\d+) 18" preserveAspectRatio="none" aria-hidden="true">)'
                     r'<path d="([^"]+)"/>(</svg>)')
FICHIER_HIST = "histogrammes.svg"
SCRIPT_FICHE = "fiche_territoire.js"


def copier_script_fiche(site: Path) -> str:
    """Copie le script commun des fiches dans presentation/ et rend l'empreinte de son contenu (10 caractères), mise
    dans son adresse par chaque fiche."""
    texte = (config.RACINE / "gabarits" / "presentation" / SCRIPT_FICHE).read_bytes()
    (site / "presentation").mkdir(parents=True, exist_ok=True)
    (site / "presentation" / SCRIPT_FICHE).write_bytes(texte)
    return hashlib.sha1(texte).hexdigest()[:10]


def histogrammes_partages(html: str, registre: dict, version: str) -> str:
    """Les histogrammes des réglettes, identiques pour tous les territoires d'un niveau, sont servis depuis un fichier
    par niveau (territoire/<niveau>/histogrammes.svg) que le navigateur garde en cache, au lieu d'être recopiés dans
    chaque fiche : environ 0,13 Go de moins (plan du poids du site, 29 novembre 2026). Chaque tracé y porte une
    empreinte de son contenu, si bien qu'un territoire dont la valeur élargit l'axe garde son propre histogramme ; la
    page garde son cadre (viewBox), le fichier ne donne que le tracé, coloré par la page (style.css, .rg-hist)."""
    def remplacer(m):
        k = "h" + hashlib.sha1(f"{m.group(2)}|{m.group(3)}".encode("utf-8")).hexdigest()[:12]
        registre[k] = m.group(3)
        return f'{m.group(1)}<use href="{FICHIER_HIST}?v={version}#{k}"/>{m.group(4)}'
    return RX_HIST.sub(remplacer, html)


def ecrire_histogrammes(dossier: Path, registre: dict, garder_anciens: bool) -> None:
    """Écrit le fichier des histogrammes d'un niveau ; une construction partielle garde les tracés déjà écrits, que
    les fiches non refaites citent encore."""
    f = dossier / FICHIER_HIST
    tous = {}
    if garder_anciens and f.exists():
        tous.update(re.findall(r'<path id="(h[0-9a-f]+)" d="([^"]+)"/>', f.read_text(encoding="utf-8")))
    tous.update(registre)
    corps = "".join(f'<path id="{k}" d="{d}"/>' for k, d in sorted(tous.items()))
    f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><defs>{corps}</defs></svg>', encoding="utf-8")


FICHIER_FORMES = "formes.svg"
RX_FORMES = re.compile(r'(<svg class="formes"[^>]*><defs>)(.*?)(</defs></svg>)', re.S)
RX_CONTOUR = re.compile(r'<path id="(g[A-Z][^"]*)" d="([^"]+)" vector-effect="non-scaling-stroke"/>')


def formes_partagees(html: str, registre: dict, version: str) -> str:
    """Les contours des cartes d'une fiche (cartes_presentation.Formes.defs), recopiés dans chaque page (139 Mo sur
    2 752 pages), sont servis depuis un fichier par niveau (territoire/<niveau>/formes.svg), comme les histogrammes
    (second temps du poids du site, 9 décembre 2026). Le motif des territoires sans valeur reste dans la page : un
    url(#hachure) ne va pas chercher dans un autre fichier. Seuls les <use> des contours de la page sont repris."""
    m = RX_FORMES.search(html)
    if not m:
        return html
    ids = {}
    reste = RX_CONTOUR.sub(lambda p: ids.__setitem__(p.group(1), p.group(2)) or "", m.group(2))
    registre.update(ids)
    html = html[:m.start(2)] + reste + html[m.end(2):]
    return re.sub(r'<use href="#(g[A-Z][^"]*)"',
                  lambda u: f'<use href="{FICHIER_FORMES}?v={version}#{u.group(1)}"' if u.group(1) in ids else u.group(0),
                  html)


def ecrire_formes(dossier: Path, registre: dict, garder_anciens: bool) -> None:
    """Écrit le fichier des contours d'un niveau ; une construction partielle garde les contours déjà écrits, que les
    fiches non refaites citent encore."""
    f = dossier / FICHIER_FORMES
    tous = {}
    if garder_anciens and f.exists():
        tous.update(RX_CONTOUR.findall(f.read_text(encoding="utf-8")))
    tous.update(registre)
    corps = "".join(f'<path id="{k}" d="{d}" vector-effect="non-scaling-stroke"/>' for k, d in sorted(tous.items()))
    f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg"><defs>{corps}</defs></svg>', encoding="utf-8")


def construire(env, commun: dict, dernier: Path, site_data: dict, site: Path, registre: Path, adresse: str,
               citation_auteur: str, seulement: set | None = None) -> list[Path]:
    """Écrit la fiche de chaque région, département et intercommunalité dans site/territoire/<niveau>/<code>.html.
    seulement, un ensemble de (niveau, code), limite la construction à ces fiches (constructions partielles)."""
    filtres(env)
    dn = Donnees(site_data, dernier)
    from . import cartes_presentation as CP
    from .typographie import insecables
    from . import dossier_domaines as DD
    from . import constats as K
    from . import bandes_fiche as BF
    from .libelles import casse_titre
    from .atelier import ENCARTS, _fond, fond_carte
    # fond de l'atelier et structures de soins psychiques projetées, pour la carte de situation et le plan (métropole ;
    # les départements d'outre-mer sont en encarts à une autre échelle et n'ont que les aplats)
    A, points_dep = None, {}
    f_fond = fond_carte(site)
    if f_fond is None:
        from .util import JOURNAL
        JOURNAL.note("Fiches des territoires", "erreur", "fond de carte de l'atlas introuvable, fiches sans carte de situation ni plan")
    else:
        A = {"geo": _fond(f_fond, site_data), "units": {lv: site_data["niveaux"][lv]["units"] for lv in NIVEAUX}}
        from . import confirmation as conf_mod
        proj, sm = CP.projection(), {t for t, _ in STRUCT_SM}
        ip, noms_types, noms_lieux = dn.ip, dict(STRUCT_SM), (site_data.get("lieux") or {}).get("noms", [])
        ids_conf = [c.get("id") for c in (site_data.get("lieux") or {}).get("confirmations", [])]
        # un CMP figure sous « CMP, tous publics » et sous son public : un seul point, d'après le public de la structure
        # (champ « public » des points : a adultes, e enfants, d les deux, n non précisé), sinon l'infobulle le nommait
        # deux fois (relectures du 22 novembre 2026). Un CMP des deux publics est un seul point, « CMP pour adultes et
        # pour enfants » ; un CMP au public non précisé reste sous « CMP, tous publics ».
        par_public, deux_publics = _types_par_public(), set()
        ipub = ip.get("public")
        for pt in dn.pts:
            typ = dn.types[pt[0]] if pt[0] < len(dn.types) else None
            if typ == "lieu_cmp" and ipub is not None and pt[ipub] == "d":
                deux_publics.add((pt[ip["lon"]], pt[ip["lat"]], pt[ip["nom"]]))
        for pt in dn.pts:
            typ = dn.types[pt[0]] if pt[0] < len(dn.types) else None
            if typ not in sm or pt[ip["dep"]] in ENCARTS or pt[ip["lat"]] is None:
                continue
            x, y = proj(pt[ip["lon"]] / 1e4, pt[ip["lat"]] / 1e4)   # coordonnées au dix-millième de degré
            c = pt[ip["confirmation"]] if "confirmation" in ip else None
            cl = dn.classes_conf[c] if isinstance(c, int) and c < len(dn.classes_conf) else None
            pub = pt[ipub] if ipub is not None else ""
            if typ == "lieu_cmp" and pub in ("a", "e"):
                continue
            if typ in par_public and (pt[ip["lon"]], pt[ip["lat"]], pt[ip["nom"]]) in deux_publics:
                continue
            nom = noms_lieux[pt[ip["nom"]]] if isinstance(pt[ip["nom"]], int) and pt[ip["nom"]] < len(noms_lieux) else ""
            # raisons sociales en casse de titre partout, comme les listes (relecture du 1er novembre 2026, mineur 4) ;
            # une structure d'un autre gestionnaire à la même adresse est nommée, comme dans l'atlas et les fichiers
            meme = conf_mod.meme_adresse(ids_conf[c]) if isinstance(c, int) and c < len(ids_conf) else None
            lib_t = "CMP pour adultes et pour enfants" if typ == "lieu_cmp" and pub == "d" else noms_types[typ]
            titre = (f"{lib_t}, {casse_titre(nom)}" + (f", {meme}" if meme else "")).replace("&", "&amp;").replace("<", "&lt;")
            points_dep.setdefault(pt[ip["dep"]], []).append((round(x, 2), round(y, 2), cl, titre, pt[ip["epci"]]))
    tous_deps = [u["c"] for u in site_data["niveaux"]["dep"]["units"]]
    fonds_communes = {f.stem for f in (site / "presentation" / "zone_fond").glob("*.json")}
    reg_code = {r["nm"]: r["c"] for r in site_data["niveaux"]["reg"]["units"]}
    drom = {"01": "971", "02": "972", "03": "973", "04": "974", "06": "976"}
    deps_de_reg: dict = {}
    for u in site_data["niveaux"]["dep"]["units"]:
        deps_de_reg.setdefault(reg_code.get(u.get("p")), []).append(u["c"])
    epcis_de_dep: dict = {}
    for u in site_data["niveaux"]["epci"]["units"]:
        epcis_de_dep.setdefault(u.get("p"), []).append(u["c"])
    venir = D.bases_a_venir(registre)
    cat = {e["id"]: e for e in dn.catalogue()}
    cat_pages = pages_catalogue(dn)
    gabarit = env.get_template("fiche_territoire.html")
    # le script commun des fiches, servi une fois pour toutes (et non recopié dans chacune), avec l'empreinte de son
    # contenu dans son adresse pour que les navigateurs prennent la nouvelle version (poids du site, 5 décembre 2026)
    version_script_fiche = copier_script_fiche(site)
    version_domaines = DD.copier_script(site)
    gabarit_courte = env.get_template("fiche_courte.html")
    # les deux rapports d'une région ou d'un département dans la barre d'outils de sa fiche (maquette validée le
    # 15 décembre 2026), aux adresses que donnent aussi l'accueil et la recherche
    from .accueil import acces_territoires
    docs_terr = acces_territoires(site_data, dernier)["docs"]
    from . import fiche_courte as FC
    from . import aide as AIDE
    france = FC.france_professions(dernier, site_data)
    # la figure « Le repère et le chiffre de la France », la même sur toutes les fiches courtes (2 décembre 2026)
    reperes_fr = FC.reperes_france(dernier, site_data)
    voisins = FC.voisins_fond(f_fond)
    # part des structures de soins psychiques confirmées en France, sur les mêmes types
    tot = conf = 0
    for t, _ in STRUCT_SM:
        if t in _types_par_public():
            continue
        for code in dn.pos["reg"]:
            n, c = dn.structures("reg", code, t)
            tot += n or 0
            conf += c["confirmee"]
    # part des structures confirmées sur tout le territoire national, nommée comme le repère de chaque niveau
    # (« pour l'ensemble des intercommunalités »), jamais « en France » (règle de nommage du repère ; relecture de clarté du
    # 31 octobre 2026, défaut 6) : chaque structure y compte une fois, la valeur est celle de l'ensemble
    part_conf = round(conf / tot * 100) if tot else None

    def confiance_ensemble(lv):
        return (f"Pour l'ensemble des {NIV_PLURIEL[lv]}, {part_conf}{FINE}% des structures sont confirmées."
                if part_conf is not None else "")
    date_rpps = _date_rpps(dernier)
    # mois de la base du SSMSI, écrit dans la note de l'estimation des victimes par intercommunalité (18 décembre 2026)
    from . import victimes as _VI
    mois_ssmsi = _VI._mois(AF.dates_sources(dernier).get(_VI.SOURCE_SSMSI))
    millesime = (site_data["meta"].get("millesimes_insee") or {}).get("pop")
    sources = (f"répertoire RPPS{(' du ' + date_rpps) if date_rpps else ''}, FINESS et Répertoire "
               f"opérationnel des ressources{(', recensement ' + str(millesime) + " de l'INSEE") if millesime else ''}.")
    from . import config
    from .site import doi_cite
    doi = doi_cite("donnees", dernier.name)
    classes: dict = {}

    def bornes(ident, lv):
        """Valeurs et bornes des cinq classes d'un indicateur à un niveau, pour les petites cartes."""
        if (ident, lv) not in classes:
            S = dn.T.serie(ident, lv)
            b = CP.classes_densite(S.v) if S else None
            classes[(ident, lv)] = (dict(zip(S.codes, S.v)) if S else {}, b, S.genre if S else "taux")
        return classes[(ident, lv)]

    def cadre_local(F, lv, code, dep):
        """Cadre des petites cartes : le département d'une intercommunalité, la région d'un département, la France
        pour une région (outre-mer, son encart), et le contour du territoire qui l'entoure."""
        if lv == "epci":
            if dep in ENCARTS:
                x, y, w, h = ENCARTS[dep]
                return (x, y, x + w, y + h), None
            b = F.boite("dep", dep) or F.boite("epci", code)
            return CP.cadre_autour([b], .04), ("dep", dep) if F.boite("dep", dep) else None
        if lv == "dep":
            if code in ENCARTS:
                x, y, w, h = ENCARTS[code]
                return (x, y, x + w, y + h), None
            r = reg_code.get(dn.unite("dep", code).get("p"))
            b = [F.boite("dep", d) for d in deps_de_reg.get(r, [code]) if F.boite("dep", d)]
            return CP.cadre_autour(b, .04), ("reg", r) if r and F.boite("reg", r) else None
        if code in drom:
            x, y, w, h = ENCARTS[drom[code]]
            return (x, y, x + w, y + h), None
        b = [F.boite("reg", r) for r in reg_code.values() if r not in drom and F.boite("reg", r)]
        return CP.cadre_autour(b, .02), None

    semblables = _semblables(dernier)
    couches_carte(dernier, site)
    series = series_courtes(dernier.parent)
    try:   # part des habitants de chaque secteur (centres de population de l'INSEE)
        import pandas as pd
        x = pd.read_parquet(config.DONNEES / "intermediaire" / "centres_population_communes.parquet", columns=["code", "pop"])
        pop_com = dict(zip(x["code"].astype(str), x["pop"].astype(float)))
    except Exception:  # noqa: BLE001 (sans le fichier, la part des habitants n'est pas écrite)
        pop_com = {}
    pages = []
    for lv in NIVEAUX:
        dossier = site / "territoire" / lv
        dossier.mkdir(parents=True, exist_ok=True)
        hist, contours = {}, {}
        for u in site_data["niveaux"][lv]["units"]:
            if seulement is not None and (lv, u["c"]) not in seulement:
                continue
            f = fiche(dn, lv, u["c"], dernier.name)
            niveaux = liens_niveaux(lv, u, f, dn, reg_code, deps_de_reg, epcis_de_dep)
            lim_sae = dn.limite("manque_sae", lv, u["c"])
            dep = u.get("p") if lv == "epci" else (u["c"] if lv == "dep" else None)
            if lv == "epci" and not (lim_sae and lim_sae.get("territoire")) and dep:
                lim_sae = dn.limite("manque_sae", "dep", dep)
            comp = f"{lv}:{u['c']}"
            comparer = [(f"D'autres {NIV_PLURIEL[lv]} ou territoires", f"../../comparer.html#t={comp}")]
            if lv == "epci" and dep:
                comparer.append(("Son département", f"../../comparer.html#t={comp},dep:{dep}"))
            sem = semblables.get(u["c"], []) if lv == "dep" else []
            if sem:
                comparer.append((f"Départements de profil semblable : {', '.join(dn.noms['dep'].get(s, s) for s in sem)}",
                                 f"../../comparer.html#t={comp}," + ",".join(f"dep:{s}" for s in sem)))
            liens = [("Toutes les cartes de l'atlas", f"../../atlas.html#?niv={lv}&terr={lv}:{u['c']}")]
            if lv in ("dep", "reg"):
                for cle, titre in (("sante-mentale", "Rapport santé mentale du territoire"), ("sante", "Rapport santé du territoire")):
                    if (site / "territoires" / f"{lv}-{u['c']}-{cle}.html").exists():
                        liens.append((titre, f"../../territoires/{dernier.name}/{lv}-{u['c']}-{cle}.html"))
            # constats, petites cartes et réglettes
            ks = K.constats(dn, f, lv, u["c"], dep if lv == "epci" else None)
            F = CP.Formes(A) if A else None
            carte = None
            ecrit_valeur = {}   # écriture de la valeur de chaque indicateur au survol des cartes
            if F:
                for k in ks:
                    vals, bo, g = bornes(k["id"], k["lv"])
                    if not bo or F.boite(k["lv"], k["code"]) is None:
                        continue
                    cad, contour = cadre_local(F, k["lv"], k["code"], dep if k["lv"] == "epci" else None)
                    nom_ind = (cat.get(k["id"]) or {}).get("nom_court") or k["id"]
                    u_info = ((k["cel"]["kind"] == "prof" and AF.txt_unite(k["cel"]["fac"])) or
                              (cat.get(k["id"]) or {}).get("unite") or "").replace(" hab.", " habitants")
                    zero = ("aucun inscrit" if k["cel"]["kind"] == "prof" else AF.AUCUNE_STRUCTURE
                            if k["cel"]["kind"] == "lieux" else None)
                    ecrit_valeur[k["id"]] = (lambda x, g=g, u=u_info, z=zero: z if (x == 0 and z) else
                                             (f"{nombre(x, g)} {u}".strip() if u != "%" else f"{nombre(x, g)}{FINE}%"))
                    k["carte"] = CP.mini_carte(F, k["lv"], k["code"], vals, bo, cad,
                                               f"{nom_ind}, par {NOM_NIVEAU[k['lv']].lower()}, en cinq classes de même "
                                               f"effectif, autour du territoire", contour, valeur=ecrit_valeur[k["id"]])
                    n = len(bo) + 1
                    k["bornes"] = [(t, f"{100 * (j + 1) / n:.2f}%") for j, t in enumerate(bornes_legende(bo, g))]
                    k["cases"] = CP.legende_classes(bo)
                    k["nom_ind"] = k.get("nom") or nom_ind
                    k["unite_leg"] = ((k["cel"]["kind"] == "prof" and AF.txt_unite(k["cel"]["fac"])) or
                                      (cat.get(k["id"]) or {}).get("unite") or "").replace(" hab.", " habitants")
                    bk = F.boite(k["lv"], k["code"])
                    k["situe"] = CP.situer(F, cad, ((bk[0] + bk[2]) / 2, (bk[1] + bk[3]) / 2) if bk else None)
                # carte de situation et plan des structures de soins psychiques
                b = F.boite(lv, u["c"])
                pts, deps_fond, sous, parent = [], [], [], None
                if b:
                    if lv == "epci":
                        cad = CP.cadre_autour([b], .22, 1.75, mini=36)
                        deps_fond = sorted(d for d in F.dans("dep", cad) if d in fonds_communes and d not in ENCARTS)
                        for d in deps_fond:
                            pts += [(x, y, cl, ti, e == u["c"]) for x, y, cl, ti, e in points_dep.get(d, [])]
                        parent = ("dep", dep) if F.boite("dep", dep or "") else None
                    elif lv == "dep":
                        cad = CP.cadre_autour([b], .08, 1.4)
                        pts = [(x, y, cl, ti, True) for x, y, cl, ti, e in points_dep.get(u["c"], [])]
                        deps_fond = [u["c"]] if u["c"] in fonds_communes and u["c"] not in ENCARTS else []
                        sous = [("epci", e) for e in epcis_de_dep.get(u["c"], []) if F.boite("epci", e)]
                    else:
                        cad = CP.cadre_autour([b], .06, 1.1)
                        sous = [("dep", d) for d in deps_de_reg.get(u["c"], []) if F.boite("dep", d)]
                    carte = CP.plan(F, lv, u["c"], sous, pts, deps_fond, cad, parent)
                    f["carte_situe"] = CP.situer(F, cad, ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
                    f["carte_couches"] = bool(deps_fond)
                    f["carte_outremer"] = (dep if lv == "epci" else u["c"]) in ENCARTS or (lv == "reg" and u["c"] in drom)
                    f["carte_points"] = any(p[4] for p in pts)
                    f["carte_points_autour"] = any(not p[4] for p in pts)
                    f["carte_communes"] = bool(deps_fond)
            for k in ks:
                # pas d'intervalle annoncé pour un effectif nul ou un statut (relecture du 31 octobre 2026)
                k["intervalle"] = AF.intervalle_prevu(k["id"], k["cel"]["kind"]) and bool(k["cel"].get("n"))                     and k["cel"].get("statut") not in ("aucun", "non_recense", "non_publie")
                k["unite"] = (AF.txt_unite(k["cel"]["fac"]) if k["cel"]["kind"] == "prof" else "km, médiane des habitants"
                              if k["cel"]["kind"] == "dist" else ((cat.get(k["id"]) or {}).get("unite") or "")).replace(" hab.", " habitants")
                prof = k["id"].split(":")[1] if k["id"].startswith("prof:") else None
                k["serie"] = serie_courte(series.get((k["lv"], k["code"], prof))) if prof else None
                k["attendu"] = _phrase_attendu(dn, k)
                k["pourquoi"] = _pourquoi(dn, k, cat, date_rpps)
                k["reglette"] = dn.T.reglette(k["id"], k["lv"], k["code"], k["cel"])
                if k["reglette"] and k["cel"]["kind"] not in ("prof", "lieux"):
                    k["reglette"]["classe"] = k["reglette"]["classe"] if k["reglette"]["classe"] in ("sans", "petit") else ""
                for x in K.interdits(k["titre"] + " " + " ".join(k["phrases"])):
                    raise ValueError(f"mot interdit « {x} » dans un constat de {f['nom']}")
            f["reperes"] = reperes_secteurs(dn, u["c"], pop_com, lv)
            st_cmp = next((s for s in f["structures"] if s["id"] == "lieux_lieu_cmp_adultes"), None)
            d_cmp = next((l for l in f["sm_dist"] if l.get("id") == "dist_lieu_cmp_adultes"), None)
            conf_cmp = confirmation(st_cmp["conf"]) if st_cmp and st_cmp["n"] else ""
            for a, b2 in (("toutes ", "tous "), ("confirmées", "confirmés"), ("confirmée", "confirmé"), ("recoupées", "recoupés"),
                          ("recoupée", "recoupé")):
                conf_cmp = conf_cmp.replace(a, b2)   # accord au masculin : un CMP
            st_tous = next((s for s in f["structures"] if s["id"] == "lieux_lieu_cmp"), None)
            # bases incomplètes dans le département (limite manque_sae) : « aucun » ne serait pas établi, comme dans
            # les constats (relecture de l'édition corrective, 17 novembre 2026, Saint-Louis Agglomération)
            f["reperes"]["cmp"] = {"n": st_cmp["n"] if st_cmp else None, "conf": conf_cmp,
                                   "masque": K._manque(dn, lv, u["c"], dep if lv == "epci" else None, "CMP pour adultes"),
                                   "tous": (st_tous or {}).get("n") or 0,
                                   "dist": d_cmp["txt"] if d_cmp and d_cmp.get("txt") else "",
                                   "dist_nulle": bool(d_cmp and d_cmp.get("txt") and AF.distance_nulle(d_cmp["txt"])),
                                   "ref": d_cmp["ref_txt"] if d_cmp else "", "pos": d_cmp["pos_txt"] if d_cmp else "",
                                   "mais": bool(d_cmp and AF.contraire(None, False, d_cmp["txt"], d_cmp["ref_txt"], d_cmp["pos_txt"]))}
            f["n_section"] = {sec: sum(1 for k in ks if k["section"] == sec) for sec, _ in K.SECTIONS}
            limites_papier = sorted({f"{l['lib']}, {l['limite']['court']}." for key in ("sm_pro", "sante_pro", "sm_dist", "sm_recours")
                                     for l in f[key] if l.get("limite") and l["limite"].get("court")})
            # fiche resserrée (validée le 31 octobre 2026) : bandes de domaine et « En bref » en matrice, rangés
            # par bandes_fiche à partir de ce qui précède ; effectif attendu des constats de profession ; cartes de bloc
            # d'un département d'outre-mer sur toute la France ; carte des départements d'une région
            extras = {"attendu": {}, "cartes_france": {}, "carte_region": None}
            for k in ks:
                if k["cel"]["kind"] == "prof":
                    a_ = dn.attendu(k["lv"], k["code"], k["id"].split(":")[1])
                    if a_:
                        extras["attendu"][k["id"]] = nombre(round(a_[0]), "entier")
            if F and lv == "dep" and u["c"] in ENCARTS:
                cadre_fr = CP.cadre_autour([F.boite("dep", d) for d in tous_deps if F.boite("dep", d)], .02)
                for k in ks:
                    vals, bo, _g = bornes(k["id"], k["lv"])
                    if bo and F.boite(k["lv"], k["code"]):
                        extras["cartes_france"][k["id"]] = BF.carte_france(
                            F, k["lv"], k["code"], vals, bo, cadre_fr,
                            f"{k.get('nom_ind') or k['id']}, par département, France et départements d'outre-mer, en cinq "
                            f"classes de même effectif", valeur=ecrit_valeur.get(k["id"]))
            if F and lv == "reg":
                deps_r = [d for d in deps_de_reg.get(u["c"], []) if F.boite("dep", d)]
                vals, bo, g_ = bornes("prof:psychologue:all", "dep")
                if deps_r and bo:
                    extras["carte_region"] = BF.carte_region(F, u["c"], deps_r, vals, bo, g_, dn.noms["dep"])
            ctx_b = {"f": f, "constats": ks, "extras": extras, "date_rpps": date_rpps, "venir": venir,
                     "mois_ssmsi": mois_ssmsi, "confiance_france": confiance_ensemble(lv), "limite_sae": (lim_sae or {}).get("territoire")}
            bandes_f, bord_f = BF.bandes(ctx_b), BF.tableau_de_bord(ctx_b)
            # les domaines sans base ne paraissent ni sur la fiche courte ni au dossier complet ; ils reviennent avec leur
            # première base (décision du 2 décembre 2026, pages sans contenu masquées)
            bandes_f = [b for b in bandes_f if not b.get("vide")]
            pages_indicateur(bandes_f, cat_pages)
            # le chiffre de la France sous la position de chaque profession, et la phrase des deux totaux une fois par
            # bloc (planche 5 validée le 26 novembre 2026)
            for b in bandes_f:
                for g in b["groupes"]:
                    if g.get("id") in ("t-sm-pro", "t-sa-pro"):
                        FC.poser_france(g["lignes"], france)
                        g["totaux"] = FC.phrase_totaux(lv)
                        g["page_totaux"] = FC.page_totaux(g["lignes"], cat_pages)
            # la région d'un département, pour le tableau complet (indicateurs publiés seulement par région)
            extras["code_region"] = reg_code.get(u.get("p")) if lv == "dep" else None
            # le département dans le titre de l'onglet d'une intercommunalité : « CC du Sud » et ses homonymes se
            # distinguent dans l'historique et les favoris (audit d'un regard neuf du 30 novembre 2026, A16)
            nom_onglet = f"{f['nom']} ({f['parents_txt']})" if lv == "epci" and f.get("parents_txt") else f["nom"]
            titre = f"{nom_onglet}, offre de soins et santé mentale"
            adr = f"{adresse.replace('https://', '').rstrip('/')}/territoire/{lv}/{u['c']}"
            # la fiche courte à l'adresse de la fiche, le dossier complet (la fiche entière) à côté (structure validée le
            # 26 novembre 2026, pipeline/fiche_courte.py)
            C = FC.donnees(f, bandes_f, ks, dn, cat, cat_pages, niveaux, voisins, BF.LIRE_CONFIRMATION,
                           confiance_ensemble(lv), reperes_fr)
            ctx_page = dict(
                commun, f=f, C=C, adresse_courte=f"{u['c']}.html", adresse_complet=FC.adresse_complet(u["c"]),
                marge_ligne=MARGE_LIGNE, racine="../../", page="fiche", classe_main="fiche",
                carte_situation=carte, constats=ks, bandes=bandes_f, bord=bord_f, extras=extras,
                phares_absents=BF.phares_absents(ks), nb_phares=len(K.CANDIDATS),
                formes=F.defs() if F else "",
                sections=[s for s in K.SECTIONS if any(k["section"] == s[0] for k in ks)],
                liens_fiche=liens, comparer=comparer, confiance_france=confiance_ensemble(lv), sources_fiche=sources,
                zone=f"../../zone.html#epci={u['c']}" if lv == "epci" else None, niveaux=niveaux,
                limite_sae=(lim_sae or {}).get("territoire"), venir=venir, limites_papier=limites_papier,
                rapports_terr=(docs_terr.get(lv) or {}).get(u["c"], [None] * 4)[2:],
                aide_html=AIDE.html(), aide_ids=list(AIDE.FAMILLE),
                doi_donnees=doi, doi_toutes=doi == config.DOI_DONNEES, terr_id=comp, adresse_fiche=adr, menu_six=True,
                temps_bornes=TEMPS_BORNES, version_script_fiche=version_script_fiche, src_route=config.SRC_INSEE_ROUTE[0], lim_route=config.LIMITES_COURT.get("route"),
                lim_route_cmp=config.LIMITES_COURT.get("route_psychiatrie_ambulatoire"),
                doi_general=config.DOI_DONNEES if config.DOI_DONNEES != doi else None,
                citation_fiche=f"{citation_auteur} ({dernier.name[:4]}). Fiche {f['de_nom']}. Ubi Cura, "
                               f"version du {commun['date_longue']}, {adr}"
                               + ((f", toutes les versions doi:{doi}" if doi == config.DOI_DONNEES else f", doi:{doi}") if doi else "") + ".")
            html_complet = gabarit.render(
                ctx_page, vue="complet", titre=f"{nom_onglet}, dossier complet",
                description=f"Dossier complet de la fiche {f['de_nom']} : tous les indicateurs, leurs tableaux et leurs "
                            f"cartes, situés parmi les {f['niv_pluriel']}.")
            html = gabarit_courte.render(
                ctx_page, vue="courte", titre=titre, classe_main="fiche fiche-courte",
                description=f"Fiche {f['de_nom']}, professionnels, structures de soins psychiques et profil des habitants, "
                            f"situés parmi les {f['niv_pluriel']}.")
            # espaces insécables du français, comme les pages rendues par site.rendre
            html = histogrammes_partages(html, hist, dernier.name)
            html_complet = histogrammes_partages(html_complet, hist, dernier.name)
            html = formes_partagees(html, contours, dernier.name)
            html_complet = formes_partagees(html_complet, contours, dernier.name)
            (dossier / f"{u['c']}.html").write_text(insecables(html), encoding="utf-8")
            html_complet = insecables(html_complet)
            # les sept domaines servis à part, compressés, que la page insère au chargement (point 7, plan B) ; la
            # coupe suit les insécables, pour que la page réassemblée soit le dossier écrit, octet pour octet
            if config.DOMAINES_COMPRESSES:
                html_complet, domaines = DD.separer(html_complet, u["c"], version_domaines)
                DD.ecrire(dossier, u["c"], domaines)
            else:
                (dossier / f'{u["c"]}{DD.SUFFIXE}').unlink(missing_ok=True)
            (dossier / FC.adresse_complet(u["c"])).write_text(html_complet, encoding="utf-8")
            pages += [dossier / f"{u['c']}.html", dossier / FC.adresse_complet(u["c"])]
        ecrire_histogrammes(dossier, hist, garder_anciens=seulement is not None)
        ecrire_formes(dossier, contours, garder_anciens=seulement is not None)
    return pages


def pages_catalogue(dn) -> dict:
    """Page de chaque indicateur du catalogue qui en a une, selon la règle de fiche_indicateur.construire (un indicateur
    dont la série a une médiane à un niveau au moins) : identifiant du catalogue -> « indicateur/<slug>.html »."""
    from . import themes as TH
    from .fiche_indicateur import ORDRE, slug
    out = {}
    for e in dn.catalogue():
        k = TH.cle(e["id"])
        for i in dict.fromkeys((e["id"], k + ":all" if k.startswith("prof:") else k)):
            if any((S := dn.T.serie(i, lv)) is not None and S.med is not None for lv in ORDRE):
                out[k] = f"indicateur/{slug(k)}.html"
                break
    return out


def pages_indicateur(bandes: list[dict], cat_pages: dict) -> None:
    """Chaque ligne détaillée d'une bande mène à la page de son indicateur, quand le catalogue la publie : son nom
    porte « → » (maquette validée le 14 novembre 2026, prototypes/entrees/v2_domaines/, captures l1 à l4). Une ligne
    d'une profession (« prof:psychiatre:lib ») mène à la page de la profession."""
    from . import themes as TH
    for b in bandes:
        lignes = [l for g in b.get("groupes") or [] if not g.get("region") for l in g.get("lignes") or []]
        lignes += [l for a in b.get("autres") or [] for l in a.get("rows") or []]
        for l in lignes:
            if l.get("id") and not l.get("page"):
                l["page"] = cat_pages.get(TH.cle(l["id"]))


def _cle_nom(nom: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()


def liens_niveaux(lv: str, u: dict, f: dict, dn, reg_code: dict, deps_de_reg: dict, epcis_de_dep: dict) -> dict:
    """Le territoire qui contient celui-ci, en lien vers sa fiche, et la liste de ceux qu'il contient (étape 1 de l'audit
    de la navigation, validée le 8 novembre 2026 : aucune fiche ne reliait sa région, son département ni ses
    intercommunalités). Une intercommunalité sur plusieurs départements les relie tous, et la région de son département
    de rattachement."""
    from html import escape

    def lien(niv, code, nom):
        return f'<a href="../{niv}/{escape(code)}.html">{escape(nom)}</a>'

    parents, enfants, mot, titre, niv_enf = [], [], "", "", ""
    if lv == "epci":
        deps = [(d["code"], d["nom"]) for d in f.get("deps") or []] or ([(u.get("p"), dn.noms["dep"][u.get("p")])]
                                                                       if u.get("p") in dn.noms["dep"] else [])
        if deps:
            noms = [lien("dep", c, n) for c, n in deps]
            parents.append(", ".join(noms[:-1]) + " et " + noms[-1] if len(noms) > 1 else noms[0])
            # la région de chacun de ses départements, celle du rattachement d'abord (Grand Avignon : Provence-Alpes-
            # Côte d'Azur et Occitanie, audit indépendant du 8 novembre 2026)
            regs = []
            for c, _n in [(u.get("p"), None)] + deps:
                r_nom = dn.unite("dep", c).get("p") if c in dn.pos["dep"] else None
                if r_nom in reg_code and r_nom not in regs:
                    regs.append(r_nom)
            liens_r = [lien("reg", reg_code[r], r) if r not in [n for _, n in deps] else
                       # outre-mer : la région porte le nom de son unique département (« région Guadeloupe »)
                       f'<a href="../reg/{escape(reg_code[r])}.html">région {escape(r)}</a>' for r in regs]
            if liens_r:
                parents.append(", ".join(liens_r[:-1]) + " et " + liens_r[-1] if len(liens_r) > 1 else liens_r[0])
    elif lv == "dep":
        r_nom = u.get("p")
        if r_nom in reg_code:
            # outre-mer : la région porte le nom de son unique département (« région Guadeloupe »)
            parents.append(lien("reg", reg_code[r_nom], r_nom) if r_nom != u["nm"] else
                           f'<a href="../reg/{escape(reg_code[r_nom])}.html">région {escape(r_nom)}</a>')
        # les intercommunalités rattachées au département, et celles qui s'étendent sur lui depuis un autre (la
        # Métropole du Grand Paris pour les Hauts-de-Seine, la Seine-Saint-Denis et le Val-de-Marne)
        codes = set(epcis_de_dep.get(u["c"], [])) | {e for e, ds in dn.departements_epci().items()
                                                     if u["c"] in [d for d, _ in ds]}
        enfants = sorted(((c, dn.noms["epci"][c]) for c in codes if c in dn.noms["epci"]), key=lambda x: _cle_nom(x[1]))
        mot = "intercommunalité" if len(enfants) == 1 else "intercommunalités"
        titre = (f"L’intercommunalité {f['de_nom']}" if len(enfants) == 1 else f"Les intercommunalités {f['de_nom']}")
        niv_enf = "epci"
    else:
        enfants = sorted(((c, dn.noms["dep"][c]) for c in deps_de_reg.get(u["c"], []) if c in dn.noms["dep"]),
                         key=lambda x: _cle_nom(x[1]))
        mot = "département" if len(enfants) == 1 else "départements"
        titre = f"Le département {f['de_nom']}" if len(enfants) == 1 else f"Les départements {f['de_nom']}"
        niv_enf = "dep"
    return {"parents_html": " · ".join(parents), "enfants": enfants, "enfants_mot": mot, "enfants_titre": titre,
            "enfants_niveau": niv_enf}


def _semblables(dernier: Path) -> dict:
    """Départements de profil semblable, calculés comme dans les rapports départementaux (rapport_territoire.semblables,
    indicateurs de l'INSEE seulement, jamais l'offre de soins), sur contexte_dep.csv."""
    import pandas as pd
    from .rapport_territoire import SEMBLABLES, semblables
    f = dernier / "contexte_dep.csv"
    if not f.exists():
        return {}
    x = pd.read_csv(f, sep=";", decimal=",", dtype={"code": str}, encoding="utf-8-sig")
    if "code" not in x:
        return {}
    x = x.set_index("code")
    cols = [c for c in SEMBLABLES if c in x]
    return semblables(x[cols].apply(pd.to_numeric, errors="coerce")) if cols else {}


def _phrase_attendu(dn, k) -> str:
    """Phrase de l'effectif attendu sous un constat de profession (fiche de l'atlas) : comparaison avec des territoires
    semblables, jamais une mesure du besoin."""
    if k["cel"]["kind"] != "prof":
        return ""
    prof = k["id"].split(":")[1]
    a = dn.attendu(k["lv"], k["code"], prof)
    if not a:
        return ""
    e, n = a
    diff = e - n
    suite = (", l'effectif observé y correspond" if abs(diff) < 1 else
             f", on en compte environ {nombre(round(diff), 'entier')} de moins" if diff > 0 else
             f", on en compte environ {nombre(round(-diff), 'entier')} de plus")
    return (f"Compte tenu du profil de sa population, l'effectif attendu est d'environ {nombre(round(e), 'entier')}{suite}. "
            "C'est une comparaison avec des territoires semblables, pas une mesure du besoin.")


def _date_rpps(dernier: Path) -> str | None:
    """Date de l'extraction du répertoire, lue dans le seul fichier qui date les sources (affichage.date_rpps)."""
    return AF.date_rpps(dernier)
