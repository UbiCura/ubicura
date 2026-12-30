"""Rapport en Markdown, lisible sans formation statistique. Trois parties, la santé mentale d'abord,
puis la santé, puis un court croisement des deux. Chaque partie s'ouvre sur un « En bref » généré à
partir des résultats, chaque tableau est suivi d'un « Comment lire » avec un exemple tiré des
données, et les détails techniques sont repliés dans « Pour aller plus loin ».
Le texte décrit, il n'interprète pas."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

import re

from . import affichage as AF
from . import config, indicateurs, libelles, limites, rapport_bases, regle_lien
from .analyses import CLASSES_DENSITE, moyenne_territoires, tables, temps_montres
from .lecture import (DEFINITIONS, GLOSSAIRE, date_longue, de, fois, force, minuscule, noms_classes, nombre, pct,
                      phrase_correlation, phrase_gini, pluriel, un_pour)
from .util import JOURNAL, controles_publics

# vrai signe moins (U+2212) devant un nombre négatif écrit dans le texte, les tableaux et les phrases du rapport (audit
# du 6 novembre 2026, « -0,13 » s'écrivait avec un trait d'union) ; un trait d'union entre deux chiffres (« 15-64 ans »,
# « 2016-2024 ») ou dans un mot n'est pas touché
_MOINS = re.compile(r"(?:(?<=[\s(\[|=«])|^)-(?=\d)", re.M)


def signe_moins(texte: str) -> str:
    return _MOINS.sub("−", texte)


def _aucune(v) -> str:
    """Un compte de territoires nul écrit en mots, jamais « 0 » seul (règle du projet, partie 4)."""
    return "aucune" if v == 0 else nombre(v)


def _aucun_accorde(libelle) -> str:
    """« aucune » pour des places, des journées ou des venues, « aucun » sinon (lits, CMP, séjours)."""
    m = str(libelle).split(" ", 1)[0].lower()
    return "aucune" if m in ("places", "place", "journées", "venues", "entrées", "consultations", "hospitalisations",
                             "admissions", "structures") else "aucun"


def compte_effectif(n, libelle) -> str:
    """« compte 3 psychologues », ou « ne compte aucun psychologue » quand l'effectif est nul, jamais « 0 » seul
    (relecture du 21 novembre 2026)."""
    lab = minuscule(str(libelle))   # garde les sigles en capitales
    if n == 0:
        return f"ne compte {'aucune' if lab.startswith('sage-femme') else 'aucun'} {lab}"
    return f"compte {nombre(n)} {pluriel(libelle) if n != 1 else lab}"


def _aucun_habitant(v) -> str:
    """Une part d'habitants exactement nulle écrite en mots, « aucun habitant », jamais « 0 % » seul ; une part
    infime mais non nulle reste un pourcentage (lecture.pct écrit « moins de 0,1 % »)."""
    return "aucun habitant" if v == 0 else pct(v)


def entete_densite(C, profs) -> str:
    """En-tête d'une colonne de densités de plusieurs professions, dans l'unité de chacune (comme le tableau de l'atlas)."""
    # espaces fines insécables dans les nombres, « 100 000 » ne se coupe jamais en fin de ligne (audit du 6 novembre 2026)
    return (f"Pour 10{AF.FINE}000 habitants, pour 100{AF.FINE}000 pour les professions rares"
            if any(C.fac(p) == 100000 for p in profs) else f"Pour 10{AF.FINE}000 habitants")

SM, SANTE = config.SANTE_MENTALE, config.SANTE
from . import questions as _QQ  # noqa: E402
PRINCIPALES = {
    SM: ["psychologue", "psychiatre", "pedopsychiatre", "psychotherapeute"],
    SANTE: ["medecin_generaliste", "infirmier", "masseur_kinesitherapeute", "orthophoniste", "psychomotricien",
            "pharmacien", "chirurgien_dentiste", "sage_femme", "pediatre"],
}
# les tuiles et la phrase de synthèse citent des professions qui ont leur tableau (relecture du 17 novembre 2026 :
# masseurs-kinésithérapeutes dans la tuile, sans tableau)
RETRAIT = {SM: ["psychologue", "psychiatre"], SANTE: ["medecin_generaliste", "masseur_kinesitherapeute", "orthophoniste"]}
# professions des tuiles « sous la moitié de l'attendu », dont le nombre est aussi écrit dans le texte de la partie
CLES_RETRAIT = {SM: ["psychologue", "psychiatre"], SANTE: ["medecin_generaliste", "masseur_kinesitherapeute"]}
POP_MIN_RETRAIT = 20000


# ---------------------------------------------------------------- outils
# une case qui s'écrit zéro (« 0 », « 0,0 », « 0,00 », « 0 % »), à écrire en mots
_ZERO_ECRIT = re.compile(r"0([,.]0+)?([\s  ]?%)?")


def _tableau(df, colonnes, entetes, fmt=None, vide="", zero=None):
    """Tableau Markdown. `vide` est le texte d'une case sans valeur, pour qu'aucune case ne reste blanche sans raison.
    `zero` {colonne: mots} écrit en mots une case qui s'écrirait zéro (« aucun », « aucun inscrit », « aucun
    habitant »), jamais un 0 seul (règle du projet, partie 4, audit du 6 novembre 2026)."""
    fmt, zero = fmt or {}, zero or {}
    l = ["| " + " | ".join(entetes) + " |", "|" + "---|" * len(entetes)]
    for _, r in df.iterrows():
        cells = []
        for c in colonnes:
            v = r[c]
            f = fmt.get(c)
            t = f(v) if f and pd.notna(v) else (vide if pd.isna(v) else str(v))
            z = zero.get(c)
            cells.append((z(r) if callable(z) else z) if z and _ZERO_ECRIT.fullmatch(t.strip()) else t)
        l.append("| " + " | ".join(cells) + " |")
    return "\n".join(l)


def _comment_lire(*phrases, titre: str = "Comment lire."):
    """Paragraphe « Comment lire », suivi des limites connues des données dans un paragraphe « À savoir » à part. Le
    titre peut nommer l'élément expliqué (« Comment lire le tableau. »), quand une section en explique plusieurs, chacun
    sous le sien (lisibilité, point 3, validée le 13 décembre 2026)."""
    phrases = [p.strip() for p in phrases if p and p.strip()]
    lire = [p for p in phrases if not p.startswith(limites.A_SAVOIR)]
    savoir = [p[len(limites.A_SAVOIR):] for p in phrases if p.startswith(limites.A_SAVOIR)]
    L = [f"**{titre}** " + " ".join(lire), ""] if lire else []
    return L + (["**À savoir.** " + " ".join(savoir), ""] if savoir else [])


def cle_alphabetique(s: pd.Series) -> pd.Series:
    """Clé de tri des noms par ordre alphabétique, sans accents ni casse : « Alpes-de-Haute-Provence » avant
    « Alpes-Maritimes » (la clé sur la seule forme NFD rangeait les majuscules d'abord, audit du 16 décembre 2026)."""
    return s.str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii").str.lower()


def _plus_loin(lignes):
    corps = []
    for l in [x for x in lignes if x]:
        if corps and not (l.startswith(("- ", "|")) and corps[-1].startswith(("- ", "|"))):
            corps.append("")
        corps.append(l)
    return ["<details>", "<summary>Pour aller plus loin</summary>", ""] + corps + ["", "</details>", ""]


def _groupe(titre, intro, *sections, abaisser=True, cles=None):
    """Grande partie d'un rapport. Les sections gardent leur ordre, leurs titres descendent d'un niveau. cles, les
    chiffres clés affichés sous l'introduction (_cles)."""
    L = []
    for s in sections:
        L += [("#" + l if abaisser and l.startswith("###") else l) for l in s]
    if not L:
        return []
    return [f"### {titre}", ""] + ([intro, ""] if intro else []) + (cles or []) + L


# ---------------------------------------------------------------- chiffres clés en tête de partie
# Audit du 22 octobre 2026, lot 2, décision. Trois ou quatre chiffres repris des analyses de la partie, mêmes
# calculs que le texte, chacun avec son unité, aucun nom de territoire ni classement.

def _cles(*items):
    items = [i for i in items if i and i[0]][:4]
    if len(items) < 2:
        return []
    from html import escape
    return ['<div class="cles">' + "".join(f'<div><div class="v">{escape(v, quote=False)}</div><div class="l">{escape(l, quote=False)}</div></div>'
                                          for v, l in items) + "</div>", ""]


def _cle_effectif(C, p):
    if not C.present(p):
        return None
    return nombre(C.nat[p]), f"{pluriel(C.lab[p]).lower()}, {un_pour(C.densite(p))}"


def _cle_structures(C, tid, libelle):
    x = (getattr(C.agg, "lieux", None) or {}).get("lieux")
    if not isinstance(x, pd.DataFrame):
        return None
    n = int((x["type"] == tid).sum())
    return (nombre(n), libelle) if n else None


def _cle_evolution(C, prof):
    ev = C.R.get("evolution_offre_resume")
    if not isinstance(ev, pd.DataFrame) or ev.empty or prof not in set(ev["prof"]):
        return None
    fr = ev[(ev["niveau"] == "FR") & (ev["prof"] == prof)].iloc[0]
    v = float(fr["evolution_densite"])
    # le champ de la série de la DREES reste écrit (« y compris psychiatres de l'enfant ») : la tuile voisine des
    # psychiatres les exclut (audit du 16 décembre 2026, D5)
    nom_, _, champ = fr["libelle"].partition(", ")
    return ((("+" if v > 0 else "") + pct(v).replace("-", "−")),
            f"{nom_.lower()} {C.unite(prof)}" + (f", {champ}" if champ else "")
            + f", de {int(fr['annee_debut'])} à {int(fr['annee_fin'])}")


def _cle_gini(C, p):
    g = C.ineg["gini"].get(p, np.nan) if hasattr(C, "ineg") else np.nan
    return (nombre(g, 2), f"indice de Gini des {pluriel(C.lab[p]).lower()} entre intercommunalités") if np.isfinite(g) else None


def _cle_sans(C, p):
    if p not in C.n_epci:
        return None
    v = C.sans(p)
    return (pct(v), f"des habitants sans {C.lab[p].lower()} dans leur intercommunalité") if np.isfinite(v) else None


def _cle_gradient(C, p):
    cd = C.R.get("classes_densite")
    if not isinstance(cd, pd.DataFrame) or not len(cd):
        return None
    t = cd[(cd["niveau"] == "epci") & (cd["prof"] == p)].set_index("classe")["densite_agregee"]
    a, b = CLASSES_DENSITE[-1][2], CLASSES_DENSITE[0][2]
    if a not in t or b not in t or not t[b]:
        return None
    return (f"× {nombre(t[a] / t[b], 1)}", f"{pluriel(C.lab[p]).lower()} par habitant, intercommunalités denses "
                                           f"comparées aux très peu denses")


def _cle_acces(C, equipement, quoi):
    ta = C.R.get("temps_acces")
    if not isinstance(ta, pd.DataFrame) or ta.empty:
        return None
    fr = ta[(ta["niveau"] == "FR") & (ta["equipement"] == equipement)]
    if fr.empty:
        return None
    return pct(float(fr["part_population_a_plus_de_20_min"].iloc[0])), f"des habitants à plus de 20 minutes par la route {quoi}"


def _cle_retrait(C, p):
    ea = C.R.get("ecarts_attendu")
    if not isinstance(ea, pd.DataFrame) or not len(ea):
        return None
    e = ea[(ea["prof"] == p) & (ea["effectif_attendu"] >= 5) & (ea["rapport"] < .5)]
    if not len(e):
        return None
    return (nombre(len(e)), f"intercommunalités sous la moitié des {pluriel(C.lab[p]).lower()} attendus d'après leur "
                            f"profil, {pct(e['pop'].sum() / C.pop_epci.sum())} des habitants")


def _cles_addicto(C):
    from . import lieux as _lm  # noqa: F401
    lignes = offre_addicto((getattr(C.agg, "lieux", None) or {}).get("lieux"), C.nat.get("q_addictologie"))
    garder = {"CSAPA, établissements principaux de FINESS": "CSAPA, établissements principaux de FINESS", "CAARUD, réduction des risques": "CAARUD, réduction des risques",
              "Médecins qualifiés en addictologie": "médecins qualifiés en addictologie"}
    return _cles(*[(nombre(r["n"]), garder[r["objet"]]) for r in lignes if r["objet"] in garder])


def minuscule_pluriel(lib):
    return pluriel(lib)


def _liste(noms):
    noms = list(noms)
    if not noms:
        return ""
    return noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1]


class Contexte:
    """Données communes aux sections du rapport."""

    def __init__(self, agg, ref, professions, R):
        self.agg, self.ref, self.R = agg, ref, R
        self.prof = professions.set_index("id")
        self.lab = self.prof["libelle"].to_dict()
        self.pop_fr = float(ref.communes["pop"].sum())
        nat = agg.national[agg.national["mode"] == "all"].set_index("prof")["n"]
        self.nat = nat
        ineg = R.get("inegalites")
        self.ineg = (ineg[(ineg["niveau"] == "epci") & (ineg["mode"] == "all")].set_index("prof")
                     if isinstance(ineg, pd.DataFrame) and len(ineg) else pd.DataFrame())
        self.n_epci, self.d_epci, self.pop_epci = tables(agg, ref, "epci", "all")
        self.nom_epci = ref.epci.set_index("code")["nom"]
        self.elargi_personnes = professions.attrs.get("elargi_personnes")
        self.inscrits = professions.attrs.get("inscrits")
        self._moyennes = {}

    def densite(self, p):
        """Densité de la France entière, chaque personne comptée une fois, toutes activités. Chiffre national."""
        return self.nat.get(p, 0) / self.pop_fr * 1e4

    # unité des densités d'une profession, la même que les fiches, l'atlas et Explorer (affichage.unite_prof : pour
    # 100 000 habitants quand la densité de la France est sous 1 pour 10 000). Les calculs restent pour 10 000, seul
    # l'affichage passe par ces fonctions (audit du 6 novembre 2026).
    def fac(self, p) -> int:
        n = self.nat.get(p) if p in self.nat.index else None
        return AF.unite_prof(None if n is None else float(n), self.pop_fr)

    def unite(self, p) -> str:
        return AF.txt_unite(self.fac(p))

    def dens(self, p, v):
        """Densité calculée pour 10 000 habitants, ramenée à l'unité d'affichage de la profession."""
        return None if v is None or not np.isfinite(v) else v * self.fac(p) / 1e4

    def dens_txt(self, p, v) -> str:
        return AF.nombre(self.dens(p, v), "taux")

    def lib_u(self, p, lib=None) -> str:
        """Libellé d'une ligne de tableau, « (pour 100 000) » sous le nom d'une profession rare, comme dans l'atlas."""
        lib = lib if isinstance(lib, str) else self.lab.get(p, p)
        return lib + (" (pour 100 000)" if self.fac(p) == 100000 else "")

    def moyenne(self, p, niveau, mode="all"):
        """Densité de référence pour comparer des territoires d'un niveau (com, piece, epci, dep, reg), calculée
        comme eux. Somme des effectifs des territoires rapportée à la population, donc sans les activités sans lieu
        ni les activités non rattachées à un territoire, et une personne compte dans chaque territoire où elle exerce
        (décision du 5 octobre 2026). C'est la moyenne des territoires pondérée par leur population."""
        cle = (p, niveau, mode)
        if cle not in self._moyennes:
            self._moyennes[cle] = moyenne_territoires(self.agg.effectifs.get(niveau), p, self.pop_fr, mode)
        return self._moyennes[cle]

    def present(self, p):
        return p in self.nat.index and self.nat[p] > 0

    def cmp_epci(self) -> pd.Series:
        """CMP par intercommunalité, FINESS et ROR réunis (build.cmp_et_psychiatres), vide sans ces bases."""
        c = getattr(self.agg, "cmp", None)
        if not isinstance(c, pd.DataFrame) or c.empty:
            return pd.Series(dtype=float)
        return c.groupby("epci")["cmp"].sum()

    def phrase_cmp(self, codes=None, total=True) -> str:
        """Phrase qui nuance « aucun psychiatre ne déclare exercer » par les CMP (FINESS et ROR), pour toutes les
        intercommunalités ou pour celles d'un territoire (codes)."""
        cmp_ = self.cmp_epci()
        if cmp_.empty or "psychiatre" not in self.n_epci:
            return ""
        zero = self.n_epci.index[self.n_epci["psychiatre"] == 0]
        if codes is not None:
            zero = zero[zero.isin(codes)]
        if not len(zero):
            return ""
        avec = [c for c in zero if cmp_.get(c, 0) > 0]
        if not avec:
            return ("D'après FINESS et le ROR réunis, aucune de ces intercommunalités n'accueille de centre médico-psychologique (CMP)."
                    if len(zero) > 1 else "D'après FINESS et le ROR réunis, elle n'accueille pas de centre médico-psychologique (CMP).")
        if len(zero) == 1:
            return (f"D'après FINESS et le ROR réunis, elle accueille pourtant {nombre(int(cmp_[avec[0]]))} centre"
                    f"{'s' if cmp_[avec[0]] > 1 else ''} médico-psychologique{'s' if cmp_[avec[0]] > 1 else ''} (CMP), "
                    f"où des psychiatres peuvent consulter sans y être déclarés.")
        c = getattr(self.agg, "cmp", None)
        partage = (f" {nombre(c.attrs['avec_partage'])} autres partagent le numéro FINESS de leur établissement, où des "
                   f"psychiatres sont déclarés sans qu'on sache lesquels consultent au CMP."
                   if c is not None and c.attrs.get("avec_partage") else "")
        total = (f" Seuls {nombre(c.attrs['avec'])} des {nombre(c.attrs['total'])} CMP recensés ont au moins "
                 f"un psychiatre déclaré sous leur propre numéro FINESS.{partage}"
                 if total and codes is None and c is not None and "total" in c.attrs else "")
        return (f"D'après FINESS et le ROR réunis, {nombre(len(avec))} de ces {nombre(len(zero))} intercommunalités "
                f"{'accueille' if len(avec) == 1 else 'accueillent'} pourtant "
                f"au moins un centre médico-psychologique (CMP), où des psychiatres peuvent consulter sans y être "
                f"déclarés." + total)

    def ids(self, famille, nature="profession"):
        t = self.prof[(self.prof["famille"] == famille) & (self.prof["nature"] == nature)]
        return [p for p in t.index if self.present(p)]

    def sans(self, *profs):
        """Part de la population qui vit dans une intercommunalité sans aucun professionnel des
        professions données (aucune des professions citées)."""
        cols = [p for p in profs if p in self.n_epci]
        if not cols:
            return np.nan
        zero = (self.n_epci[cols] == 0).all(axis=1)
        return self.pop_epci[zero].sum() / self.pop_epci.sum()


def _indice(v) -> str:
    """Indice d'un groupe de territoires (100 = ensemble) : « aucun » quand le groupe n'a aucun professionnel, « moins de
    1 » plutôt qu'un 0 seul (audit du 6 novembre 2026)."""
    if v == 0:
        return "aucun"
    return "moins de 1" if 0 < v < .5 else nombre(v)


# ---------------------------------------------------------------- sections
def phrase_tete_professions(C: Contexte, t: pd.DataFrame) -> str:
    """Phrase de tête de la question « Combien de professionnels, et où exercent-ils ? » (lisibilité, point 3, validée
    le 13 décembre 2026) : la profession la plus nombreuse, avec son effectif et sa densité, puis la plus inégalement
    répartie entre intercommunalités, avec son indice de Gini et la part des habitants dont l'intercommunalité n'en
    compte aucun. Chaque chiffre est lu dans les lignes du tableau qu'elle précède, écrit comme lui ; aucun nom de
    territoire (registre, règle 13)."""
    t = t.dropna(subset=["effectif", "gini"])
    if t.empty:
        return ""
    r = t.sort_values("effectif", ascending=False).iloc[0]
    g = t.sort_values(["gini", "effectif"], ascending=[False, False]).iloc[0]
    # l'unité écrite comme l'en-tête du tableau (entete_densite), « 10 000 » tenu par l'espace fine insécable
    unite = C.unite(r["prof"]).replace(" 000", f"{AF.FINE}000")
    s = (f"En France, les {pluriel(r['libelle'])} sont les plus nombreux : {nombre(r['effectif'])}, soit "
         f"{C.dens_txt(r['prof'], r['densite'])} {unite}.")
    if g["prof"] == r["prof"]:
        return s + f" Ils sont aussi les plus inégalement répartis entre intercommunalités (indice de Gini {nombre(g['gini'], 2)})."
    s += (f" Les {pluriel(g['libelle'])} sont les plus inégalement répartis entre intercommunalités (indice de Gini "
          f"{nombre(g['gini'], 2)})")
    sans = g.get("sans")
    if sans is not None and np.isfinite(sans) and sans > 0:
        s += f" : {pct(sans)} des habitants vivent dans une intercommunalité qui n'en compte aucun"
    return s + "."


def _panorama(C: Contexte, famille):
    L = []
    profs = [p for p in C.ids(famille) if p in C.ineg.index]
    # en santé, les spécialités médicales ont leur propre partie (version 2), le tableau général garde le repère
    # « médecins spécialistes, ensemble »
    specialites = []
    if famille == SANTE:
        grp = C.prof["groupe"]
        specialites = [p for p in profs if grp.get(p) in config.GROUPES_SPECIALITES]
        profs = [p for p in profs if p not in specialites] + [p for p in C.ids(famille, "ensemble") if p in C.ineg.index]
    t = pd.DataFrame({"prof": profs})
    t["libelle"] = t["prof"].map(C.lab)
    t["effectif"] = t["prof"].map(C.nat)
    t["densite"] = t["prof"].map(C.densite)
    # « 840 habitants » d'un seul tenant : la colonne étroite le coupait en deux lignes (audit du 13 novembre 2026)
    t["un_pour"] = t["densite"].map(lambda d: un_pour(d).replace("un pour ", "").replace(" habitants", " habitants"))
    t["gini"] = t["prof"].map(C.ineg["gini"])
    t["sans"] = t["prof"].map(C.ineg["part_population_sans_professionnel"])
    t = t.sort_values("effectif", ascending=False)
    if famille == SANTE:
        t = t[t["effectif"] >= 1000]
    # densité dans l'unité de chaque profession, « (pour 100 000) » sous le nom des professions rares
    t["libelle_u"] = [C.lib_u(p, lib) for p, lib in zip(t["prof"], t["libelle"])]
    t["densite_u"] = [C.dens_txt(p, v) for p, v in zip(t["prof"], t["densite"])]
    titre = "Les professions de santé mentale" if famille == SM else "Les professions de santé"
    # le résultat en une phrase, avant le tableau, tirée des mêmes lignes que lui (lisibilité, point 3, validée le
    # 13 décembre 2026) ; chaque « Comment lire » sous l'élément qu'il explique : le tableau, la carte, les courbes
    from .pages_domaine import MARQUE_TETE
    tete = phrase_tete_professions(C, t)
    L += [f"### {titre}", ""] + ([MARQUE_TETE, "", tete, ""] if tete else []) + [
          _tableau(t, ["libelle_u", "effectif", "densite_u", "un_pour", "gini", "sans"],
                   ["Profession", "Effectif en France", entete_densite(C, t["prof"]), "Soit un pour", "Inégalité (Gini)",
                    "Habitants sans ce professionnel dans leur intercommunalité"],
                   {"effectif": nombre, "gini": lambda v: nombre(v, 2), "sans": pct}, zero={"sans": "aucun habitant"}), ""]
    cle = "sm" if famille == SM else "sante"
    if len(t):
        r = t.iloc[0]
        L += _comment_lire(
            f"L'effectif compte chaque personne une seule fois pour la France entière. "
            f"Par exemple, {nombre(r['effectif'])} {pluriel(r['libelle'])} pour {nombre(C.pop_fr)} habitants donnent "
            f"une densité de {C.dens_txt(r['prof'], r['densite'])} {C.unite(r['prof'])}, soit {un_pour(r['densite'])}.",
            f"L'indice de Gini mesure l'inégalité de répartition entre intercommunalités, de 0 (répartition "
            f"proportionnelle à la population) à 1 (tous dans un seul territoire). À {nombre(r['gini'], 2)}, la "
            f"répartition des {pluriel(r['libelle'])} est {phrase_gini(r['gini'])}.",
            "La dernière colonne donne la part des habitants dont l'intercommunalité ne compte aucun professionnel "
            "de la catégorie. Cela ne veut pas dire qu'ils n'y ont pas accès, le plus proche peut exercer juste à "
            "côté.", titre="Comment lire le tableau.")
    L += graphique(f"carte_dep_{cle}")
    if len(t):
        L += _comment_lire(
            "Sur les cartes, un département reste en gris quand sa densité est entre 0,8 et 1,25 fois l'ensemble des "
            "départements, ou quand l'écart peut tenir au hasard : moins de 5 professionnels, ou un effectif que le "
            "hasard donnerait encore 95 fois sur 100 avec la densité de l'ensemble, comme sur les fiches. "
            "Un rond ocre marqué « ! » signale une donnée fragile, sans changer la couleur du "
            "territoire.", limites.phrase_md(["mayotte"] + (["prof:pedopsychiatre"] if famille == SM else [])),
            titre="Comment lire la carte.")
    L += graphique(f"tuiles_dep_{cle}") + graphique(f"multiples_{cle}")
    L += graphique("lorenz_" + cle)
    if len(t):
        # la lecture des courbes décrit le calcul d'analyses.lorenz : intercommunalités rangées par densité
        # croissante, parts cumulées des habitants en abscisse et des professionnels en ordonnée
        L += _comment_lire(
            "Chaque courbe range les intercommunalités de la moins dotée à la mieux dotée et cumule leurs parts "
            "d'habitants et de professionnels : plus elle s'éloigne de la diagonale « répartition égale », plus la "
            "répartition est inégale. L'indice de Gini, écrit à côté de chaque courbe et défini sous le tableau, "
            "mesure cet écart.", titre="Comment lire les courbes.")
    L += faire_varier("iFenConcentration", famille, "pour une autre profession, par département ou par mode d'exercice")
    if famille == SM:
        L += _qualifications(C) + _elargi(C)
    if specialites:
        L += _specialites(C, specialites)
    L += _hors_soins(C, famille)
    return L


def _specialites(C: Contexte, profs) -> list[str]:
    """Les spécialités médicales, un tableau par groupe (version 2, 11 octobre 2026), avec la part des médecins qui
    exercent en libéral et les précisions qui s'imposent (exercice surtout salarié, prévention)."""
    nat = C.agg.national.pivot_table(index="prof", columns="mode", values="n", aggfunc="sum")
    t = pd.DataFrame({"prof": profs})
    t["libelle"] = t["prof"].map(C.lab)
    t["groupe"] = t["prof"].map(C.prof["groupe"])
    t["effectif"] = t["prof"].map(C.nat)
    t["densite"] = t["prof"].map(C.densite)
    t["liberal"] = [nat.at[p, "lib"] / nat.at[p, "all"] if p in nat.index and "lib" in nat.columns and nat.at[p, "all"]
                    else None for p in t["prof"]]
    t["gini"] = t["prof"].map(C.ineg["gini"])
    t["sans"] = t["prof"].map(C.ineg["part_population_sans_professionnel"])
    t["precision"] = ["exercice surtout salarié" if f"prof:{p}" in config.LIMITES and
                      config.LIMITES[f"prof:{p}"]["risque"] == "exercice surtout salarié" else
                      "pas de soins à la population" if f"prof:{p}" in config.LIMITES and
                      config.LIMITES[f"prof:{p}"]["risque"] == "pas de soins à la population" else "aucune"
                      for p in t["prof"]]
    ens = [p for p in C.ids(SANTE, "ensemble") if p in C.nat.index]
    total = nombre(C.nat[ens[0]]) if ens else nombre(t["effectif"].sum())
    # les tableaux ne montrent pas toutes les spécialités du total : la phrase dit lesquelles manquent et combien
    # (relecture du 17 novembre 2026, 147 081 annoncés, 130 015 dans les tableaux)
    montres = t.loc[t["groupe"].isin(config.GROUPES_SPECIALITES), "effectif"].sum()
    hors = [p for p in ("psychiatre", "pedopsychiatre", config.MEDECIN_AUTRE[0]) if p in C.nat.index]
    reste = ""
    if ens and hors:
        n_psy = sum(C.nat.get(p, 0) for p in ("psychiatre", "pedopsychiatre"))
        n_autre = C.nat.get(config.MEDECIN_AUTRE[0], 0)
        reste = (f" Les tableaux en montrent {nombre(montres)} : les {nombre(n_psy)} psychiatres et pédopsychiatres sont "
                 f"présentés dans le rapport sur la santé mentale, et {nombre(n_autre)} médecins ont une autre spécialité.")
    L = ["### Les spécialités médicales", "",
         f"Les {total} médecins spécialistes, hors généralistes, sont rangés en spécialités médicales, chirurgicales et "
         "médico-techniques, plus la prévention et la santé publique. Chaque médecin est compté dans la spécialité de "
         f"son inscription à l'Ordre, une seule fois.{reste}", ""]
    t["libelle_u"] = [C.lib_u(p, lib) for p, lib in zip(t["prof"], t["libelle"])]
    t["densite_u"] = [C.dens_txt(p, v) for p, v in zip(t["prof"], t["densite"])]
    for g in config.GROUPES_SPECIALITES:
        tg = t[t["groupe"] == g].sort_values("effectif", ascending=False)
        if tg.empty:
            continue
        L += [f"#### {g}", "",
              _tableau(tg, ["libelle_u", "effectif", "densite_u", "liberal", "gini", "sans", "precision"],
                       ["Spécialité", "Effectif en France", entete_densite(C, tg["prof"]), "Part en libéral",
                        "Inégalité (Gini)", "Habitants sans ce spécialiste dans leur intercommunalité", "Précision"],
                       {"effectif": nombre, "liberal": pct, "gini": lambda v: nombre(v, 2), "sans": pct},
                       vide="aucune"), ""]
    cles = [f"prof:{p}" for p in t.sort_values("effectif", ascending=False)["prof"] if f"prof:{p}" in config.LIMITES]
    L += _comment_lire(
        "La part en libéral est celle des médecins de la spécialité qui déclarent au moins une activité libérale, en "
        "cabinet, en centre (par exemple un centre d'imagerie) ou en clinique. Une partie d'entre eux exerce aussi à "
        "l'hôpital, la part ne veut donc pas dire qu'ils n'exercent qu'en libéral. "
        "Quand elle est faible, les médecins exercent surtout à l'hôpital ou dans d'autres structures, et leur densité "
        "dit où se trouvent ces établissements plutôt que l'accès des habitants. Les spécialités hospitalières se "
        "lisent mieux par département ou par région que par intercommunalité.",
        "", limites.phrase_specialites_md(cles))
    return L


def _parcours(C: Contexte, famille):
    """Du répertoire aux densités, une phrase et le schéma des étapes pour la profession principale de la famille."""
    from .export import _parcours as table_parcours
    p0 = PRINC[famille]
    t = table_parcours(C.agg, C.inscrits, C.lab)
    if t is None or p0 not in set(t["prof"]):
        return []
    q = t.set_index("prof").loc[p0]
    ins = q.get("inscrits")
    ins = None if ins is None or pd.isna(ins) else int(ins)
    pl = pluriel(C.lab[p0])
    # les étapes de la figure (config.ETAPES_PARCOURS) : les personnes qui n'exercent que hors du champ sont écartées
    # avant celles sans commune, et l'effectif national est l'étape « en métropole ou dans les DROM » (relecture du
    # 17 décembre 2026, la phrase disait 3 251 sans lieu fixe quand la figure en montre 3 237)
    hc = int(q.get("hors_champ_seulement", 0) or 0)
    france = int(q["avec_activite"]) - hc
    debut = (f"Sur {nombre(ins)} {pl} inscrits au répertoire, {nombre(q['avec_activite'])} déclarent une activité"
             if ins else f"Sur {nombre(q['avec_activite'])} {pl} qui déclarent une activité")
    dist, sans = int(q["a_distance_seulement"]), int(q["sans_soins_seulement"])
    # des phrases simples, une par groupe écarté (audit de contrôle du 30 octobre 2026, F9)
    phrases = [debut + (f", dont {nombre(france)} en métropole ou dans les DROM" if hc else "")
               + f". {nombre(q['avec_lieu'])} ont au moins une activité dans une commune et {nombre(q['dans_densites'])} "
               "sont comptés dans les densités des territoires."]
    if hc:
        phrases.append(f"{nombre(hc)} n'exerce{'nt' if hc > 1 else ''} que dans une collectivité d'outre-mer hors du "
                       "champ du site (Saint-Pierre-et-Miquelon, Saint-Barthélemy, Saint-Martin, Pacifique).")
    phrases.append(f"{nombre(france - int(q['avec_lieu']))} n'ont aucune commune d'exercice (remplacements, exercice "
                   "sans site fixe, commune non reconnue).")
    if dist:
        phrases.append(f"{nombre(dist)} n'exerce{'nt' if dist > 1 else ''} qu'en téléconsultation. Ces soins à distance "
                       "sont déclarés au siège de la société et ne sont pas rattachés au territoire des patients.")
    if sans:
        phrases.append(f"{nombre(sans)} n'exerce{'nt' if sans > 1 else ''} qu'à des activités sans soins à la population.")
    phrases.append(f"L'effectif national compte les {nombre(france)} {pl} qui exercent en métropole ou dans les DROM.")
    return ["#### Du répertoire aux densités", "",
            " ".join(phrases), "", *graphique(f"parcours_{'sm' if famille == SM else 'sante'}"),
            *_comment_lire("Chaque barre compte des personnes, une seule fois. Le pointillé montre ce qui est écarté à "
                           "chaque étape, avec sa raison. Seule la dernière barre entre dans les densités et les cartes.",
                           "", "Toutes les professions dans parcours_activites.csv.")]


def _sieges(C: Contexte, famille):
    """Départements où les activités non rattachées à un territoire (téléconsultation, activités sans soins à la
    population) pèsent le plus (effet des sièges), pour la profession de la famille où cet effet est le plus fort.
    Rien n'est montré si l'effet reste faible (moins de 5 pour 100)."""
    ap = (C.agg.particulieres or {}).get("dep")
    if not isinstance(ap, pd.DataFrame) or ap.empty:
        return []
    e = C.agg.effectifs["dep"]
    noms = C.ref.deps.set_index("code")["nom"]
    choix = None
    for p in [p for p in PRINCIPALES[famille] if C.present(p)]:
        x = ap[ap["categorie"].isin(config.CATEGORIES_HORS_DENSITES) & (ap["prof"] == p)]
        x = x.pivot_table(index="code", columns="categorie", values="n", aggfunc="sum", fill_value=0)
        x = x.reindex(columns=list(config.CATEGORIES_HORS_DENSITES), fill_value=0)
        d = x.sum(axis=1)
        d = d[d >= config.SECRET_MIN]
        if len(d) < 3:
            continue
        ep = e[(e["prof"].astype(str) == p) & (e["mode"] == "all")].set_index("code")["n"]
        top = d.sort_values(ascending=False).head(5)
        t = pd.DataFrame({"code": top.index, "nom": top.index.map(noms), "dist": x.loc[top.index, "a_distance"].values,
                          "sans": x.loc[top.index, "sans_soins"].values,
                          "comptes": ep.reindex(top.index).fillna(0).astype(int).values})
        t["pour100"] = top.values / t["comptes"].where(t["comptes"] > 0) * 100
        if choix is None or t["pour100"].max() > choix[1]["pour100"].max():
            choix = (p, t)
    if choix is None or choix[1]["pour100"].max() < 5:
        return []
    p0, t = choix
    pl = pluriel(C.lab[p0])
    return [f"Ces activités se concentrent dans quelques départements, là où se trouvent les sièges. Le tableau "
            f"donne, pour les {pl}, les cinq départements où elles sont les plus nombreuses, téléconsultation et "
            f"activités sans soins réunies, rapportées aux {pl} comptés dans la densité du département.", "",
            _tableau(t, ["nom", "dist", "sans", "comptes", "pour100"],
                     ["Département", "Téléconsultation déclarée ici", "Activités sans soins à la population déclarées ici",
                      f"{pl[:1].upper() + pl[1:]} comptés dans la densité", "Pour 100 comptés"],
                     {"dist": nombre, "sans": nombre, "comptes": nombre, "pour100": lambda v: nombre(v, 1)},
                     zero={"dist": "aucune", "sans": "aucune", "pour100": "aucune"}), ""]


def _hors_soins(C: Contexte, famille):
    """Soins à distance (téléconsultation) et activités sans soins à la population, retirés des densités, et
    activités pour un public particulier, gardées."""
    ap = C.agg.particulieres
    if not ap:
        return []
    fam = set(C.ids(famille)) | set(C.ids(famille, "qualification"))
    fr = ap["france"]

    def bloc(cat, titre, sujet, colonne):
        t = fr[(fr["categorie"] == cat) & fr["prof"].isin(fam) & (fr["personnes"] >= 50)].copy()
        if t.empty:
            return []
        t["libelle"] = t["prof"].map(C.lab)
        r = t.set_index("prof").loc[PRINC[famille]] if PRINC[famille] in set(t["prof"]) else t.iloc[0]
        return [f"#### {titre}", "",
                f"{nombre(r['personnes'])} {pluriel(r['libelle'])} déclarent au moins {sujet}, soit "
                f"{pct(r['part_profession'])} de la profession. "
                + (f"{nombre(r['sans_autre_lieu_de_soins'])} d'entre eux n'ont pas d'autre activité avec un lieu "
                   f"d'exercice et ne sont comptés dans aucune densité"
                   + (", y compris ceux qui exercent aussi à distance." if cat != "a_distance" else ".")
                   if r["sans_autre_lieu_de_soins"] else
                   "Tous ont aussi une activité comptée dans les densités."), "",
                _tableau(t, ["libelle", "personnes", "sans_autre_lieu_de_soins", "part_profession"],
                         ["Profession", colonne, "Comptés dans aucune densité", "Part de la profession"],
                         {"personnes": nombre, "sans_autre_lieu_de_soins": nombre, "part_profession": pct}), ""]

    dist = bloc("a_distance", "Soins à distance (téléconsultation)",
                "une activité pour une société de téléconsultation", "Activité de téléconsultation")
    sans = bloc("sans_soins", "Activités sans soins à la population",
                "une activité sans soins à la population", "Activité sans soins à la population")
    if not dist and not sans:
        return []
    L = _parcours(C, famille) + dist + sans
    pp = fr[(fr["categorie"] == "public_particulier") & fr["prof"].isin(fam)].set_index("prof")
    ex = ""
    p0 = PRINC[famille]
    if p0 in pp.index:
        ex = (f"Les activités pour un public particulier (médecine du travail, santé scolaire, services de l'État, "
              f"pompiers, hôpitaux militaires...) restent comptées. Elles concernent "
              f"{nombre(pp.at[p0, 'personnes'])} {pluriel(C.lab[p0])}, soit {pct(pp.at[p0, 'part_profession'])} de la "
              f"profession.")
    L += _sieges(C, famille)
    L += _comment_lire(
        "La téléconsultation est bien une activité de soins. Mais elle est déclarée à l'adresse du siège de la "
        "société, presque toujours à Paris, et non là où vivent les patients, qui peuvent résider partout en France. "
        "Le répertoire ne dit ni combien de consultations ces professionnels assurent, ni où vivent leurs patients. "
        "Ces soins à distance ne peuvent donc pas être rattachés à un territoire.",
        "Les activités sans soins à la population (contrôle médical de l'Assurance Maladie, industrie du médicament, "
        "recherche, administration, sièges d'organismes) ne soignent pas les habitants d'un territoire et sont elles "
        "aussi souvent déclarées au siège. Les deux sont retirées des densités et des cartes, et comptées à part pour "
        "chaque territoire. Les personnes restent dans l'effectif national, une seule fois.", ex,
        "Détail dans activites_particulieres.csv (France) et activites_particulieres_dep.csv (par département), "
        "secteurs et catégories dans secteurs.csv.")
    return L


def _qualifications(C: Contexte):
    qs = [p for p in C.ids(SM, "qualification")]
    if not qs:
        return []
    t = pd.DataFrame({"prof": qs})
    t["libelle"] = t["prof"].map(C.lab)
    t["effectif"] = t["prof"].map(C.nat)
    t["densite"] = t["prof"].map(C.densite)
    t["libelle_u"] = [C.lib_u(p, lib) for p, lib in zip(t["prof"], t["libelle"])]
    t["densite_u"] = [C.dens_txt(p, v) for p, v in zip(t["prof"], t["densite"])]
    L = ["#### Qualifications complémentaires des médecins", "",
         _tableau(t, ["libelle_u", "effectif", "densite_u"], ["Qualification", "Médecins en France", entete_densite(C, t["prof"])],
                  {"effectif": nombre}), ""]
    ex = []
    if "q_psychiatrie_enfant" in qs and C.present("pedopsychiatre"):
        ex.append(f"Par exemple, {nombre(C.nat['pedopsychiatre'])} médecins sont inscrits à l'Ordre comme "
                  f"pédopsychiatres, mais {nombre(C.nat['q_psychiatrie_enfant'])} psychiatres ont une qualification "
                  f"pour l'enfant et l'adolescent, toutes voies confondues.")
    L += _comment_lire(DEFINITIONS["qualification"], *ex)
    return L


def _elargi(C: Contexte):
    es = [p for p in C.ids(SM, "perimetre_elargi")]
    if not es:
        return []
    t = pd.DataFrame({"prof": es})
    t["base"] = t["prof"].map(C.prof["base"])
    t["libelle"] = t["base"].map(C.lab)
    t["effectif"] = t["prof"].map(C.nat)
    # le périmètre élargi réunit sous « autre spécialité » les spécialités ajoutées en version 2 (build.py) : la part
    # se rapporte à ces mêmes médecins (relecture du 17 novembre 2026, 265 sur 581 donnait 45,6 % au lieu de 0,3 %)
    denom = t["base"].map(C.nat).astype(float)
    autre = t["base"] == config.MEDECIN_AUTRE[0]
    if autre.any():
        denom[autre] = C.nat.get(config.MEDECIN_AUTRE[0], 0) + sum(C.nat.get(s, 0) for s in config.SPECIALITES_AJOUTEES)
        t.loc[autre, "libelle"] = "Médecin d'une autre spécialité"
    t["part"] = t["effectif"] / denom
    t = t.sort_values("effectif", ascending=False)
    L = ["#### Périmètre élargi, salariés des établissements psychiatriques", "",
         _tableau(t, ["libelle", "effectif", "part"],
                  ["Profession", "Salariés d'un établissement psychiatrique", "Part de la profession"],
                  {"effectif": nombre, "part": pct}), ""]
    r = t.iloc[0]
    cats = ", ".join(libelles.affichage(v, "FINESS catégorie", k).split(" (")[0]
                     for k, v in list(config.FINESS_SANTE_MENTALE.items())[:6])
    L += _comment_lire(
        f"Ce tableau compte les personnes salariées d'un établissement psychiatrique ou médico-psychologique "
        f"({cats}...). Par exemple, {nombre(r['effectif'])} {pluriel(r['libelle'])} y travaillent, soit "
        f"{pct(r['part'])} de leur profession.",
        "Ce périmètre se lit à côté du tableau précédent et ne s'y ajoute pas. Les psychologues et psychiatres "
        "qui y figurent sont aussi comptés plus haut. Les services de psychiatrie des hôpitaux généraux n'y "
        "figurent pas, faute de pouvoir les repérer dans les données. Une personne inscrite sous deux professions "
        "compte dans chacune : les lignes ne s'additionnent pas"
        + (f", et le total des personnes distinctes est de {nombre(C.elargi_personnes)}."
           if C.elargi_personnes else "."))
    return L


def _recours(C: Contexte, insee, ctxlab):
    """Recours aux soins en santé mentale (Assurance Maladie), indicateurs indirects du besoin."""
    am = (insee or {}).get("ameli")
    if not am:
        return []
    t = am["table"]
    d = t[t["niveau"] == "dep"].copy()
    noms = C.ref.deps.set_index("code")["nom"]
    lignes = []
    for _top, iid, lab, _e in config.AMELI_INDICATEURS:
        x = d[d["indicateur"] == iid]
        if x.empty:
            continue
        s = x.set_index("code")["prevalence_standardisee_pct"].dropna()
        fr = x["patients"].sum() / x["population"].sum() * 100
        lignes.append({"libelle": lab, "france": fr, "patients": x["patients"].sum(), "mediane": s.median(),
                       "vmin": s.min() if len(s) else np.nan, "vmax": s.max() if len(s) else np.nan,
                       "min": f"{nombre(s.min(), 2)} % ({noms.get(s.idxmin(), s.idxmin())})" if len(s) else "",
                       "max": f"{nombre(s.max(), 2)} % ({noms.get(s.idxmax(), s.idxmax())})" if len(s) else ""})
    if not lignes:
        return []
    T = pd.DataFrame(lignes)
    r0 = T.iloc[0]
    L = ["### État de santé mentale et recours aux soins", "",
         "Aucune donnée ne mesure directement le besoin de soins en santé mentale. Le rapport en réunit plusieurs "
         "approches, présentées côte à côte et jamais combinées en un score.", "",
         "#### Personnes prises en charge par l'Assurance Maladie", "",
         f"En {am.get('annee', '')}, {nombre(r0['patients'])} personnes, soit {nombre(r0['france'], 2)} % des "
         f"assurés, sont prises en charge par l'Assurance Maladie pour un trouble psychique. Une fois l'âge de la "
         f"population pris en compte, cette part va de {nombre(r0['vmin'], 2)} % à {nombre(r0['vmax'], 2)} % selon les "
         f"départements.", "",
         _tableau(T, ["libelle", "patients", "france", "mediane", "min", "max"],
                  ["Indicateur", "Personnes en France", "Part des assurés", "Médiane des départements, à âge égal",
                   "Département le plus bas", "Département le plus haut"],
                  {"patients": nombre, "france": lambda v: nombre(v, 2) + " %", "mediane": lambda v: nombre(v, 2) + " %"}),
         ""]
    L += _comment_lire(
        "Ces chiffres comptent les personnes repérées par l'Assurance Maladie, à partir de leurs hospitalisations, "
        "de leurs affections de longue durée ou de leurs traitements. Ils mesurent le recours aux soins, pas le "
        "besoin. Ils dépendent eux-mêmes de l'offre, car un territoire bien doté repère et soigne davantage. Les "
        "lignes « sans trouble repéré » concernent des personnes qui reçoivent des psychotropes sans qu'un trouble "
        "psychique soit enregistré par ailleurs.",
        "Les comparaisons entre départements se font « à âge égal » (prévalence standardisée), pour qu'un "
        "département plus âgé ne paraisse pas plus touché du seul fait de son âge. Les valeurs basses des "
        "départements d'outre-mer peuvent tenir en partie à des différences d'accès aux soins et d'enregistrement. "
        "Ces indicateurs sont présentés côte à côte et ne sont jamais réunis en un score de besoin.")
    # lien avec l'offre, au niveau des départements (lien circulaire, à lire avec prudence)
    cc = C.R.get("correlations_contexte")
    if isinstance(cc, pd.DataFrame) and len(cc):
        f = cc[(cc["niveau"] == "dep") & (cc["mode"] == "all") & (cc["variable"] == "pec_troubles_psy")
               & cc["prof"].isin(["psychologue", "psychiatre", "medecin_generaliste"])].set_index("prof")
        if len(f):
            phr = []
            for p in ["psychiatre", "psychologue", "medecin_generaliste"]:
                if p in f.index:
                    r = f.loc[p]
                    phr.append(f"{nombre(r['rho_spearman'], 2)} pour les {pluriel(C.lab[p])}"
                               + (f" ({nombre(r['rho_partiel_densite'], 2)} à densité de population égale)"
                                  if pd.notna(r.get("rho_partiel_densite")) else ""))
            L += [f"Entre départements, la corrélation de rang entre la part des personnes prises en charge pour un "
                  f"trouble psychique et la densité de professionnels vaut {_liste(phr)}. Quand un lien existe, il "
                  f"peut aller dans les deux sens. Les besoins attirent l'offre, et l'offre augmente aussi le nombre "
                  f"de personnes repérées et soignées. Ces chiffres ne permettent donc pas de dire si l'offre répond "
                  f"au besoin.", ""]
    L += _plus_loin([
        f"Source, Assurance Maladie, cartographie des pathologies et des dépenses (data.ameli.fr), année "
        f"{am.get('annee', '')}, tous régimes, tous sexes. Prévalence standardisée par la méthode directe sur les "
        f"classes d'âge quinquennales, population de référence France entière. Les cases d'âge masquées par le "
        f"secret statistique comptent pour zéro, la valeur standardisée n'est pas calculée si elles représentent "
        f"plus de {nombre((1 - config.AMELI_COUVERTURE_MIN) * 100)} % des patients du département. Mayotte est "
        f"exclue, son régime de sécurité sociale étant très partiellement couvert par ces données. Données sous "
        f"licence ODbL, isolées dans les fichiers suffixés _odbl."])
    return L


def offre_addicto(x, n_add) -> list:
    """Lignes du tableau de l'offre en addictologie (rapport et atlas, même calcul)."""
    if not isinstance(x, pd.DataFrame) or x.empty:
        return []
    from . import lieux as lieux_mod
    c = lieux_mod.comptes_csapa(x)
    n = lambda tid: int((x["type"] == tid).sum())  # noqa: E731
    hop = x[x["type"] == "lieu_addicto_hosp"]
    eq = int((hop["role_structure"] == "equipe").sum()) if "role_structure" in hop else 0
    lignes = [{"objet": "CSAPA, lieux d'accueil", "n": c.get("lieux"), "note": "antennes et lieux d'hébergement compris"},
              {"objet": "CSAPA, établissements de FINESS", "n": c.get("etablissements"), "note": "numéros FINESS distincts"},
              {"objet": "CSAPA, établissements principaux de FINESS", "n": c.get("principaux"),
               "note": f"sans les antennes, permanences et consultations jeunes consommateurs désignées par leur nom, à "
                       f"rapprocher des {nombre(config.OFDT_CSAPA[0])} CSAPA du bilan de l'OFDT pour {config.OFDT_CSAPA[1]}"},
              {"objet": "CAARUD, réduction des risques", "n": n("lieu_caarud"), "note": ""},
              {"objet": "Unités d'addictologie à l'hôpital", "n": len(hop),
               "note": f"dont {nombre(eq)} équipes de liaison sans lieu propre"},
              {"objet": "Médecins qualifiés en addictologie", "n": None if n_add is None else int(n_add),
               "note": "personnes, répertoire RPPS"}]
    return [r for r in lignes if r["n"] is not None]


def _addictologie(C: Contexte, insee, ctxlab):
    """Partie « Addictologie » du rapport santé mentale (accord du 22 octobre 2026), offre, recours et
    consommations au même endroit, puis le croisement d'addictologie. Une seule place pour chaque contenu, les lignes
    CSAPA et CAARUD du tableau général des structures y renvoient."""
    L = getattr(C.agg, "lieux", None) or {}
    out = []
    lignes = offre_addicto(L.get("lieux"), C.nat.get("q_addictologie"))
    if lignes:
        t = pd.DataFrame(lignes)
        out += ["### L'offre en addictologie", "",
                "L'offre en addictologie réunit des structures médico-sociales (CSAPA, CAARUD), des unités hospitalières "
                "et des médecins qualifiés. Les trois comptes des CSAPA ne s'additionnent pas, ils décrivent la même "
                "offre à trois niveaux. Leur confirmation et leur distance sont dans le tableau général des structures.",
                "", _tableau(t, ["objet", "n", "note"], ["Offre", "Nombre", "Précision"], {"n": nombre}), ""]
    spf = (insee or {}).get("odisse")
    if spf and isinstance(spf.get("table"), pd.DataFrame):
        tt = spf["table"]
        defs = {d["id"]: d for d in spf.get("defs", [])}
        od = {i["id"]: i for i in config.ODISSE}
        phrases = []
        for i in config.ADDICTO_ODISSE:
            v = tt.loc[tt["indicateur"] == i, "valeur"]
            if len(v) and od.get(i, {}).get("phrase"):
                phrases.append(od[i]["phrase"].format(min=nombre(v.min(), 1), max=nombre(v.max(), 1),
                                                      annee=defs.get(i, {}).get("annee", "")))
        if phrases:
            out += ["### Consommations d'alcool et de tabac, par région", "",
                    "Selon les régions, " + ", ".join(phrases) + ". Ces mesures ne sont publiées que par région, elles "
                    "ne sont pas rapportées aux départements.", "", "<!--GRAPHIQUE addicto_regions-->", "",
                    limites.phrase_md(["addictions"]), ""]
    out += _croisements(C, ctxlab, SM, "###", THEMES_ADDICTO)
    return out


def _besoins_spf(C: Contexte, insee):
    """Indicateurs de Santé publique France, moins dépendants de l'offre que les patients pris en charge."""
    spf = (insee or {}).get("odisse")
    if not spf:
        return []
    t = spf["table"]
    noms = {"dep": C.ref.deps.set_index("code")["nom"], "reg": C.ref.regs.set_index("code")["nom"]}
    defs = {d["id"]: d for d in spf["defs"]}
    lignes = []
    for ind in config.ODISSE:
        if ind["id"] in config.ADDICTO_ODISSE:
            continue   # présentés dans la partie « Addictologie »
        x = t[t["indicateur"] == ind["id"]]
        niv = ind["niveau"]
        x = x[x["code"].isin(noms[niv].index)].set_index("code")
        if x.empty:
            continue
        # Mayotte, aux données moins complètes, n'est pas retenue pour désigner les extrêmes
        v = x["valeur"].drop([c for c in config.AMELI_DEPARTEMENTS_EXCLUS + config.AMELI_REGIONS_EXCLUES
                              if c in x.index and niv == ("dep" if len(c) == 3 else "reg")], errors="ignore")
        fmt = lambda c: (f"{nombre(v[c], 1)} ({noms[niv].get(c, c)}"  # noqa: E731
                         + (f", de {nombre(x.at[c, 'ic_bas'], 1)} à {nombre(x.at[c, 'ic_haut'], 1)}"
                            if pd.notna(x.at[c, "ic_bas"]) else "") + ")")
        lignes.append({"libelle": ind["libelle"], "unite": ind["unite"], "annee": defs[ind["id"]]["annee"],
                       # la médiane compte Mayotte, comme le « département médian » des fiches (audit du 3 décembre
                       # 2026) ; seuls les extrêmes la laissent de côté
                       "niveau": "départements" if niv == "dep" else "régions", "mediane": x["valeur"].median(),
                       "min": fmt(v.idxmin()), "max": fmt(v.idxmax()), "vmin": v.min(), "vmax": v.max(),
                       "source": ind["source"]})
    if not lignes:
        return []
    T = pd.DataFrame(lignes)
    s = next((l for l in lignes if l["libelle"].startswith("Décès par suicide")), lignes[0])
    baro = [l["libelle"] for l in lignes if "Baromètre" in l["source"]]
    L = ["#### Suicide, gestes auto-infligés et santé déclarée", "",
         f"En {s['annee']}, à structure d'âge égale, le taux de décès par suicide va de {nombre(s['vmin'], 1)} à "
         f"{nombre(s['vmax'], 1)} pour 100 000 habitants selon les départements, hors Mayotte, avec une médiane de "
         f"{nombre(s['mediane'], 1)}.", "",
         _tableau(T, ["libelle", "unite", "annee", "niveau", "mediane", "min", "max", "source"],
                  # Mayotte écartée des extrêmes, dite dans l'en-tête : les pages, qui la comptent, ne contredisent
                  # plus le rapport (audit du 16 décembre 2026, D2)
                  ["Indicateur", "Unité", "Année", "Comparaison entre", "Médiane", "Le plus bas, hors Mayotte",
                   "Le plus haut, hors Mayotte", "Source"],
                  {"mediane": lambda v: nombre(v, 1)}), ""]
    L += _comment_lire(
        "Le nombre de personnes soignées pour un trouble psychique peut dépendre en partie du nombre de soignants. Là où ils "
        "sont plus nombreux, plus de personnes sont repérées et suivies. Les décès par suicide, les gestes "
        "auto-infligés et les réponses à une enquête dépendent beaucoup moins du nombre de soignants. Ils donnent donc "
        "un second regard, à lire avec le premier. Les passages aux urgences sont une part de l'activité des urgences et non un taux rapporté à la population. "
        "Mayotte, dont les données sont moins complètes, n'est pas retenue pour désigner les valeurs extrêmes.",
        # les lignes du Baromètre sont nommées d'après leur source, jamais « les trois dernières » (audit du 13 novembre
        # 2026, C3 : l'entretien postnatal, par département, s'y trouvait compté)
        (f"{'La ligne' if len(baro) == 1 else 'Les lignes'} {_liste('« ' + b + ' »' for b in baro)} "
         f"{'vient' if len(baro) == 1 else 'viennent'} d'une enquête, le Baromètre de Santé publique France. "
         f"{'Elle mesure' if len(baro) == 1 else 'Elles mesurent'} ce que les personnes déclarent, avec une marge "
         f"d'incertitude (intervalle de confiance à 95 %) donnée entre parenthèses, et "
         f"{"n'existe" if len(baro) == 1 else "n'existent"} que par région, sans jamais être "
         f"{'attribuée' if len(baro) == 1 else 'attribuées'} aux départements.") if baro else "",
        limites.phrase_md(["suicides", "hospit_gestes_auto_infliges", "urgences_gestes_auto_infliges"]))
    cc = C.R.get("correlations_contexte")
    if isinstance(cc, pd.DataFrame) and len(cc):
        f = cc[(cc["niveau"] == "dep") & (cc["mode"] == "all") & (cc["variable"] == "suicides")
               & cc["prof"].isin(["psychiatre", "psychologue"])].set_index("prof")
        if len(f):
            profs = [p for p in ["psychiatre", "psychologue"] if p in f.index]
            # un lien n'est présenté comme établi que s'il passe la règle unique du site (regle_lien)
            incertains = {p for p in profs if not regle_lien.est_lien(f.at[p, "rho_spearman"], f.at[p, "q_bh"])}
            phr = [f"{nombre(f.at[p, 'rho_spearman'], 2)} pour les {pluriel(C.lab[p])} (intervalle de confiance à 95 % de "
                   f"{nombre(f.at[p, 'ic95_bas'], 2)} à {nombre(f.at[p, 'ic95_haut'], 2)})" for p in profs]
            texte = (f"Entre départements, la corrélation de rang entre le taux de décès par suicide et la densité de "
                     f"professionnels vaut {_liste(phr)}.")
            nets = [p for p in profs if p not in incertains]
            for sens in ("moins", "mieux"):
                g = [p for p in nets if (f.at[p, "rho_spearman"] < 0) == (sens == "moins")]
                if g:
                    texte += (f" Pour les {_liste(pluriel(C.lab[p]) for p in g)}, les départements où l'on meurt "
                              f"davantage par suicide sont plutôt {sens} dotés.")
            if incertains:
                texte += (f" Pour les {_liste(pluriel(C.lab[p]) for p in profs if p in incertains)}, il n'apparaît pas "
                          f"de lien au-delà du seuil retenu. {regle_lien.phrase_seuil()}")
            if nets:
                texte += (" Un lien ne dit pas que l'offre protège du suicide, d'autres facteurs comme la ruralité, l'âge "
                          "ou l'isolement jouent sur les deux.")
            L += [texte, ""]
            L += _sensibilite_idf(C, incertains)
    return L


def _sensibilite_idf(C, incertains=frozenset()):
    """Corrélation avec et sans l'Île-de-France, où les suicides sont nettement sous-déclarés."""
    t = C.R.get("sensibilite_ile_de_france")
    if not isinstance(t, pd.DataFrame) or t.empty:
        return []
    x = t[(t["variable"] == "suicides") & t["prof"].isin(["psychiatre", "psychologue"])].set_index("prof")
    if x.empty:
        return []
    profs = [p for p in ["psychiatre", "psychologue"] if p in x.index]
    phr = [f"de {nombre(x.at[p, 'rho_tous'], 2)} à {nombre(x.at[p, 'rho_sans_ile_de_france'], 2)} pour les {pluriel(C.lab[p])}"
           for p in profs]
    # la conclusion dépend des chiffres, même sens et même force, ou lien qui change de catégorie
    # lien déjà trop incertain avec tous les départements, on dit seulement si le retrait de l'Île-de-France y change
    toujours = [p for p in profs if p in incertains and abs(x.at[p, "rho_sans_ile_de_france"]) <= abs(x.at[p, "rho_tous"])]
    renforces = [p for p in profs if p in incertains and p not in toujours]
    profs_nets = [p for p in profs if p not in incertains]
    stables = [p for p in profs_nets if np.sign(x.at[p, "rho_tous"]) == np.sign(x.at[p, "rho_sans_ile_de_france"])
               and force(x.at[p, "rho_tous"]) == force(x.at[p, "rho_sans_ile_de_france"])
               and abs(x.at[p, "rho_tous"] - x.at[p, "rho_sans_ile_de_france"]) < .05]
    autres = [p for p in profs_nets if p not in stables]
    fin = []
    if stables:
        fin.append(f"Pour les {_liste(pluriel(C.lab[p]) for p in stables)}, le sens et la force du lien ne changent pas.")
    if autres:
        fin.append(f"Pour les {_liste(pluriel(C.lab[p]) for p in autres)}, le lien change nettement, une partie tient donc "
                   f"à cette région et il est à lire avec plus de prudence.")
    if toujours:
        fin.append(f"Pour les {_liste(pluriel(C.lab[p]) for p in toujours)}, il n'apparaît toujours pas de lien au-delà "
                   f"du seuil retenu.")
    if renforces:
        fin.append(f"Pour les {_liste(pluriel(C.lab[p]) for p in renforces)}, la corrélation se renforce sans cette "
                   f"région, ce qui reste à lire avec prudence.")
    return [f"Sans les départements d'Île-de-France, où les suicides sont nettement sous-déclarés, cette corrélation "
            f"passe {_liste(phr)}. " + " ".join(fin), ""]


PUBLIC = {SM: ["q_psychiatrie_enfant", "pedopsychiatre"],
          SANTE: ["pediatre", "geriatre"]}


def _public_cible(C: Contexte, famille):
    """Densité rapportée au public concerné (point 13)."""
    rs = C.R.get("public_cible")
    if not isinstance(rs, pd.DataFrame) or rs.empty:
        return []
    t = rs[(rs["niveau"] == "epci") & rs["prof"].isin(PUBLIC[famille])].set_index("prof").reindex(PUBLIC[famille])
    t = t.dropna(subset=["public"]).reset_index()
    if t.empty:
        return []
    t["libelle"] = t["prof"].map(C.lab)
    # densité par personne du public dans l'unité de la profession (pour 100 000 pour une profession rare)
    t["libelle_u"] = [C.lib_u(p, lib) for p, lib in zip(t["prof"], t["libelle"])]
    t["densite_u"] = [C.dens_txt(p, v) for p, v in zip(t["prof"], t["densite_nationale_cible"])]
    r = t.iloc[0]
    L = ["### L'offre rapportée au public concerné", "",
         f"Rapportés aux habitants de {r['public']}, on compte {r['densite_u']} "
         f"{pluriel(r['libelle'])} pour {'100 000' if C.fac(r['prof']) == 100000 else '10 000'}. "
         # la part est celle du public, pas des professionnels (relecture du 17 novembre 2026)
         f"{pct(r['part_public_sans_professionnel']).capitalize()} des habitants de {r['public']} "
         f"vivent dans une intercommunalité qui n'en compte aucun."
         + (" Pour ces professions, rapporter la densité au public concerné change peu le classement des territoires."
            if t["rho_classements"].min() >= .95 else
            " Rapporter la densité au public concerné modifie sensiblement le classement des territoires pour "
            + _liste(pluriel(x) for x in t.loc[t["rho_classements"] < .95, "libelle"]) + "."), "",
         _tableau(t, ["libelle_u", "public", "densite_u", "gini_population", "gini_public",
                      "part_public_sans_professionnel", "rho_classements"],
                  ["Profession", "Public concerné",
                   f"Pour 10{AF.FINE}000 personnes du public, pour 100{AF.FINE}000 pour les professions rares"
                   if any(C.fac(p) == 100000 for p in t["prof"]) else f"Pour 10{AF.FINE}000 personnes du public",
                   "Inégalité, par habitant",
                   "Inégalité, par personne du public", "Public sans ce professionnel dans son intercommunalité",
                   "Ressemblance des classements"],
                  {"gini_population": lambda v: nombre(v, 2),
                   "gini_public": lambda v: nombre(v, 2), "part_public_sans_professionnel": pct,
                   "rho_classements": lambda v: nombre(v, 2)}), ""]
    L += _comment_lire(
        "Une densité rapportée à toute la population peut tromper. Un territoire qui compte peu de personnes de "
        f"{r['public']} peut sembler bien doté en {pluriel(r['libelle'])} pour cette seule raison. Ici chaque "
        "profession est rapportée au public qu'elle soigne surtout.",
        "Les deux colonnes d'inégalité comparent l'indice de Gini calculé par habitant et par personne du public. La "
        "dernière colonne indique si les territoires se classent de la même façon dans les deux cas, 1 voulant dire "
        "un classement identique.")
    L += _plus_loin(["Publics tirés du recensement 2023. Le recensement publie les moins de 15 ans et non les moins de "
                     "18 ans, ce qui sous-estime le public des professions de l'enfance. Ressemblance des classements, "
                     "corrélation de rang de Spearman entre densité par habitant et densité par personne du public, "
                     "sur les intercommunalités. Détails dans public_cible.csv et public_cible_territoires.csv."])
    return L


def _modes(C: Contexte, famille):
    """Libéral ou salarié, d'où viennent les inégalités (point 16)."""
    ineg = C.R.get("inegalites")
    co = C.R.get("concentration_revenu")
    if not isinstance(ineg, pd.DataFrame) or ineg.empty:
        return []
    profs = [p for p in PRINCIPALES[famille] if C.present(p)]
    g = ineg[(ineg["niveau"] == "epci")].pivot_table(index="prof", columns="mode", values="gini")
    nat = C.agg.national.pivot_table(index="prof", columns="mode", values="n", fill_value=0)
    lignes = []
    for p in profs:
        if p not in g.index or "lib" not in g or "sal" not in g:
            continue
        ci = {}
        if isinstance(co, pd.DataFrame) and "mode" in co:
            x = co[(co["niveau"] == "epci") & (co["prof"] == p)].set_index("mode")["indice_concentration"]
            ci = x.to_dict()
        lignes.append({"libelle": C.lab[p], "part_lib": nat.at[p, "lib"] / max(nat.at[p, "all"], 1),
                       "gini_lib": g.at[p, "lib"], "gini_sal": g.at[p, "sal"],
                       "ci_lib": ci.get("lib"), "ci_sal": ci.get("sal")})
    if not lignes:
        return []
    T = pd.DataFrame(lignes)
    r = T.iloc[0]
    plus = "libéral" if r["gini_lib"] > r["gini_sal"] else "salarié"
    tete = (f"Pour les {pluriel(r['libelle'])}, l'exercice {plus} est un peu plus inégalement réparti entre "
            f"intercommunalités (indice de Gini {nombre(r['gini_lib'], 2)} en libéral, {nombre(r['gini_sal'], 2)} en "
            f"salarié)." if abs(r["gini_lib"] - r["gini_sal"]) < .05 else
            f"Pour les {pluriel(r['libelle'])}, l'exercice {plus} est nettement plus inégalement réparti entre "
            f"intercommunalités (indice de Gini {nombre(r['gini_lib'], 2)} en libéral, {nombre(r['gini_sal'], 2)} en "
            f"salarié).")
    if pd.notna(r["ci_lib"]) and pd.notna(r["ci_sal"]) and abs(r["ci_lib"] - r["ci_sal"]) >= .05:
        aise = "libéral" if r["ci_lib"] > r["ci_sal"] else "salarié"
        autre = "salarié" if aise == "libéral" else "libéral"
        tete += (f" Surtout, l'exercice {aise} est davantage présent dans les territoires aisés (indice de "
                 f"concentration {nombre(max(r['ci_lib'], r['ci_sal']), 2)}) que l'exercice {autre} "
                 f"({nombre(min(r['ci_lib'], r['ci_sal']), 2)}).")
    L = ["### Libéral ou salarié", "", tete, "",
         _tableau(T, ["libelle", "part_lib", "gini_lib", "gini_sal", "ci_lib", "ci_sal"],
                  ["Profession", "Part exerçant en libéral", "Inégalité, libéral", "Inégalité, salarié",
                   "Concentration selon le niveau de vie, libéral", "Concentration selon le niveau de vie, salarié"],
                  {"part_lib": pct, "gini_lib": lambda v: nombre(v, 2), "gini_sal": lambda v: nombre(v, 2),
                   "ci_lib": lambda v: nombre(v, 2), "ci_sal": lambda v: nombre(v, 2)}, vide="non calculée"), ""]
    L += _comment_lire(
        "Les professionnels libéraux choisissent leur lieu d'installation, les salariés travaillent là où se "
        "trouvent les hôpitaux, centres et établissements. Comparer les deux montre d'où viennent les inégalités.",
        "Une concentration positive signifie une présence plus forte dans les territoires aisés, négative dans les "
        "territoires modestes. Une même personne peut exercer dans les deux modes et compte alors dans chacun.")
    L += _plus_loin(["Indices de Gini entre intercommunalités par mode d'exercice, indices de concentration selon le "
                     "niveau de vie médian avec leurs intervalles de confiance dans concentration_revenu.csv (colonne "
                     "mode)."])
    return L


def _composition(C: Contexte):
    """Combinaisons d'offre (point 14) et psychologues par psychiatre (point 15)."""
    cb, comp = C.R.get("combinaisons"), C.R.get("composition_sante_mentale")
    if not isinstance(cb, pd.DataFrame) or cb.empty:
        return []
    t = cb[cb["niveau"] == "epci"].copy()
    oui = lambda b: "oui" if b else "non"  # noqa: E731
    for c in ["medecin_generaliste", "psychologue", "psychiatre"]:
        t[c] = t[c].map(oui)
    t = t.sort_values("population", ascending=False)
    g_sans = cb[(cb["niveau"] == "epci") & cb["medecin_generaliste"] & ~cb["psychologue"] & ~cb["psychiatre"]]
    p_sans = cb[(cb["niveau"] == "epci") & cb["psychologue"] & ~cb["psychiatre"]]
    L = ["### Quelles professions sont présentes ensemble", "",
         f"{pct(p_sans['part_population'].sum()).capitalize()} des habitants vivent dans une intercommunalité qui "
         f"compte au moins un psychologue mais aucun psychiatre, et {pct(g_sans['part_population'].sum())} dans une "
         f"intercommunalité qui a un médecin généraliste mais ni psychologue ni psychiatre.", "",
         *graphique("combinaisons_sm"),
         '<p class="pas-imprime faire-varier"><a href="../../explorer.html#paires">Faire varier cette figure</a>, avec '
         "d'autres paires de professions et selon le niveau de vie, dans Explorer.</p>", "",
         _tableau(t, ["medecin_generaliste", "psychologue", "psychiatre", "territoires", "population", "part_population"],
                  ["Médecin généraliste", "Psychologue", "Psychiatre", "Intercommunalités", "Habitants", "Part des habitants"],
                  {"territoires": nombre, "population": nombre, "part_population": pct}), ""]
    # toutes les intercommunalités sans psychiatre, avec ou sans psychologue (la phrase des CMP qui suit compte les
    # mêmes) ; p_sans ne garde que celles qui ont un psychologue (relecture du 17 novembre 2026 : « 492 sur 1 259,
    # 12,4 % » au lieu de 509 et 12,7 %, le chiffre du tableau des densités)
    sans_psy = cb[(cb["niveau"] == "epci") & ~cb["psychiatre"]]
    n_sans, n_tot = int(sans_psy["territoires"].sum()), int(cb.loc[cb["niveau"] == "epci", "territoires"].sum())
    L += _comment_lire("Chaque ligne est une combinaison de présence ou d'absence des trois professions dans "
                       "l'intercommunalité. Absence ne veut pas dire absence d'accès, le professionnel le plus "
                       "proche peut exercer dans l'intercommunalité voisine.",
                       f"Sur la carte, les intercommunalités sans psychiatre déclaré couvrent une grande surface, "
                       f"{nombre(n_sans)} sur {nombre(n_tot)}, mais elles sont peu peuplées et ne réunissent que "
                       f"{pct(sans_psy['part_population'].sum())} des habitants. La carte montre l'Hexagone et la Corse, "
                       f"l'outre-mer est compté dans le tableau.", C.phrase_cmp(),
                       limites.phrase_md(["prof:psychiatre"]))
    if isinstance(comp, pd.DataFrame) and not comp.empty:
        d = comp[comp["niveau"] == "dep"].dropna(subset=["psychologues_par_psychiatre"]).copy()
        if len(d):
            ratio_fr = C.nat.get("psychologue", 0) / max(C.nat.get("psychiatre", 1), 1)
            lo, hi = d.loc[d["psychologues_par_psychiatre"].idxmin()], d.loc[d["psychologues_par_psychiatre"].idxmax()]
            L += ["#### Psychologues pour un psychiatre", "",
                  f"En France, on compte {nombre(ratio_fr, 1)} psychologues pour un psychiatre. Selon les "
                  f"départements, ce rapport va de {nombre(lo['psychologues_par_psychiatre'], 1)} à "
                  f"{nombre(hi['psychologues_par_psychiatre'], 1)}, avec une médiane de "
                  f"{nombre(d['psychologues_par_psychiatre'].median(), 1)}.", ""]
            L += _comment_lire("Ce rapport décrit la composition de l'offre en santé mentale, pas sa quantité. Un "
                               "rapport élevé signale une offre qui repose surtout sur les psychologues. Les deux "
                               "professions ne sont pas interchangeables, ce rapport se lit à côté des densités et "
                               "ne forme pas un score.")
    L += _composition_densite(C)
    L += _plus_loin(["Combinaisons aussi calculées par commune dans combinaisons.csv. Rapport par département et par "
                     "intercommunalité dans composition_sante_mentale.csv, vide quand le territoire ne compte aucun "
                     "psychiatre."])
    return L


def _composition_densite(C: Contexte):
    """Psychologues pour un psychiatre selon la classe de densité de population des intercommunalités (demande de
    l'auteur du 23 octobre 2026), rapport des densités agrégées de chaque classe, jamais une somme des professions."""
    cd = C.R.get("classes_densite")
    if not isinstance(cd, pd.DataFrame) or cd.empty:
        return []
    t = cd[(cd["niveau"] == "epci") & cd["prof"].isin(["psychologue", "psychiatre"])]
    piv = t.pivot_table(index="classe", columns="prof", values="densite_agregee")
    classes = [c[2] for c in CLASSES_DENSITE if c[2] in piv.index]
    if len(classes) < 2 or not {"psychologue", "psychiatre"} <= set(piv.columns):
        return []
    piv = piv.loc[classes].reset_index()
    piv["ratio"] = piv["psychologue"] / piv["psychiatre"].replace(0, np.nan)
    piv["psychologue_u"] = [C.dens_txt("psychologue", v) for v in piv["psychologue"]]
    piv["psychiatre_u"] = [C.dens_txt("psychiatre", v) for v in piv["psychiatre"]]
    a, b = piv.iloc[0], piv.iloc[-1]
    L = ["#### Selon la densité de population", "",
         f"Plus l'intercommunalité est dense, moins on compte de psychologues pour un psychiatre, "
         f"{nombre(a['ratio'], 1)} dans les intercommunalités très peu denses contre {nombre(b['ratio'], 1)} dans les "
         f"denses.", "",
         _tableau(piv, ["classe", "psychologue_u", "psychiatre_u", "ratio"],
                  ["Densité de population de l'intercommunalité", f"Psychologues {C.unite('psychologue')}",
                   f"Psychiatres {C.unite('psychiatre')}", "Psychologues pour un psychiatre"],
                  {"ratio": lambda v: nombre(v, 1)}), ""]
    L += _comment_lire("Chaque ligne réunit les intercommunalités d'une même classe de densité de population. Les "
                       "densités sont celles de la classe entière, somme des professionnels rapportée à la somme des "
                       "habitants. Le rapport compare deux professions qui ne sont pas interchangeables, il ne les "
                       "additionne pas.")
    return L


def _cle_combinaison(C):
    cb = C.R.get("combinaisons")
    if not isinstance(cb, pd.DataFrame) or cb.empty:
        return None
    x = cb[(cb["niveau"] == "epci") & cb["psychologue"] & ~cb["psychiatre"]]
    return (pct(x["part_population"].sum()), "des habitants ont un psychologue mais aucun psychiatre déclaré dans "
                                            "leur intercommunalité") if len(x) else None


PRINC = {SM: "psychologue", SANTE: "medecin_generaliste"}


def _zones(C: Contexte, famille):
    """Zones de désert et de concentration, Moran local (point 4)."""
    li = C.R.get("lisa")
    if not isinstance(li, pd.DataFrame) or li.empty:
        return []
    profs = [p for p in PRINCIPALES[famille] if p in set(li["prof"])]
    lignes = []
    for p in profs:
        x = li[li["prof"] == p]
        d, c = x[x["zone"] == "desert"], x[x["zone"] == "concentration"]
        lignes.append({"libelle": C.lab[p], "desert_n": len(d), "desert_pop": d["population"].sum() / C.pop_epci.sum(),
                       "conc_n": len(c), "conc_pop": c["population"].sum() / C.pop_epci.sum()})
    T = pd.DataFrame(lignes)
    p0 = PRINC[famille]
    x0 = li[(li["prof"] == p0) & (li["zone"] == "desert")].sort_values("population", ascending=False)
    dep_epci = C.ref.epci.set_index("code")["dep"]
    om = x0["code"].map(dep_epci).isin(config.DEPS_DROM)
    drom = x0[om]
    exemples = f" {nombre(len(drom))} de ces intercommunalités sont outre-mer." if len(drom) else ""
    L = ["### Zones de désert et de concentration", "",
         f"Pour les {pluriel(C.lab[p0])}, {len(x0)} intercommunalités, où vivent {pct(x0['population'].sum() / C.pop_epci.sum())} "
         f"des habitants, forment des zones peu dotées entourées de territoires eux aussi peu dotés." + exemples, "",
         _tableau(T, ["libelle", "desert_n", "desert_pop", "conc_n", "conc_pop"],
                  ["Profession", "Intercommunalités en zone peu dotée", "Habitants concernés",
                   "Intercommunalités en zone de concentration", "Habitants concernés"],
                  {"desert_n": _aucune, "desert_pop": _aucun_habitant, "conc_n": _aucune, "conc_pop": _aucun_habitant}), ""]
    # « aucune » zone peu dotée ne veut pas dire aucun territoire sans professionnel : les territoires qui n'en ont
    # pas peuvent être dispersés (psychiatres, audit d'un regard neuf du 1er décembre 2026)
    vs = C.R.get("lisa_voisins_sans") or {}
    for p in profs:
        r = vs.get(p)
        if r and not (li[(li["prof"] == p) & (li["zone"] == "desert")]).shape[0]:
            L += [f"Aucune zone peu dotée ne ressort pour les {pluriel(C.lab[p])}, alors que des intercommunalités n'en "
                  f"comptent aucun : elles sont dispersées. Autour d'une intercommunalité sans {C.lab[p]}, "
                  f"{pct(r['autour_sans'])} des voisines n'en comptent pas non plus, contre {pct(r['autour_dotes'])} "
                  f"autour d'une intercommunalité qui en compte.", ""]
    L += _comment_lire(
        "Un territoire peu doté n'est pas forcément un désert. S'il est entouré de territoires bien dotés, ses "
        "habitants peuvent consulter à côté. Une zone peu dotée réunit au contraire un territoire en dessous de "
        "l'ensemble des intercommunalités et des voisins eux aussi en dessous en moyenne, plus souvent que le hasard "
        "ne le produirait, ce qui rend le recours de proximité plus difficile. Une zone de concentration est "
        "l'inverse. Des territoires sans professionnel mais dispersés, entourés de territoires dotés, ne forment pas "
        "de zone. La carte de ces zones se trouve dans l'atlas (affichage « Zones »).")
    L += _plus_loin(["Indice de Moran local (LISA) sur le logarithme de la densité, voisinage par contiguïté, poids "
                     "normalisés par ligne, p-valeur par approximation normale sous randomisation (Anselin, 1995), "
                     "correction de Benjamini-Hochberg par profession (q < 0,05). Les p-valeurs par permutations "
                     "ont un plancher (1 sur le nombre de permutations) qui empêche la correction d'aboutir sur plus "
                     "d'un millier de territoires. Les territoires qui contrastent avec leurs voisins "
                     "(bien doté entouré de peu dotés, et inversement) sont dans lisa.csv."])
    return L


# formes utilisées dans les phrases de tête, par identifiant d'équipement (config.ACCES_ROUTE)
EQ_PHRASE = {"psychologue_liberal": "d'un psychologue libéral", "psychiatre_liberal": "d'un psychiatre libéral",
             "psychiatrie_ambulatoire": "d'une structure de psychiatrie ambulatoire comme un CMP",
             "generaliste_liberal": "d'un médecin généraliste libéral", "urgences": "d'un service d'urgences",
             "orthophoniste_liberal": "d'un orthophoniste libéral", "pediatre_liberal": "d'un pédiatre libéral"}
# la psychiatrie ambulatoire de l'INSEE reste dans le tableau avec sa limite, pas en tête (note du 28 octobre 2026)
EQ_TETE = {SM: ["psychologue_liberal", "psychiatre_liberal"],
           SANTE: ["generaliste_liberal", "pediatre_liberal", "urgences"]}


def _route(C: Contexte, famille):
    """Temps de trajet par la route (INSEE), et comparaison de nos indicateurs avec ceux de l'INSEE et de la DREES."""
    ta, ar = C.R.get("temps_acces"), C.externes.get("acces_route")
    if not isinstance(ta, pd.DataFrame) or ta.empty or not ar:
        return []
    fam = {d["id"]: d["famille"] for d in ar["defs"]}
    t = temps_montres(ta[(ta["niveau"] == "FR") & ta["equipement"].map(fam).eq(famille)])
    ordre = [d["id"] for d in ar["defs"]]
    t = t.set_index("equipement").reindex([i for i in ordre if i in set(t["equipement"])]).reset_index()
    if t.empty:
        return []
    v = t.set_index("equipement")
    tete = [e for e in EQ_TETE[famille] if e in v.index and pd.notna(v.at[e, "temps_median_min"])]
    phr = []
    if tete:
        e0 = tete[0]
        # la médiane à une décimale : arrondie à l'unité, 2,3 minutes devenait « moins de 2 minutes », ce qui est faux
        # (relecture indépendante du 8 novembre 2026)
        phr.append(f"Par la route, la moitié des habitants vit à moins de {nombre(v.at[e0, 'temps_median_min'], 1)} "
                   f"minutes {EQ_PHRASE[e0]}.")
        reste = [f"{pct(v.at[e, 'part_population_a_plus_de_20_min'])} à plus de 20 minutes {EQ_PHRASE[e]}"
                 for e in tete[1:]]
        if reste:
            phr.append(f"Ils sont {_liste(reste)}.")
    L = ["#### Temps de trajet par la route", "", " ".join(phr), ""] + graphique(
        "unites_" + ("sm" if famille == SM else "sante")) + [
         _tableau(t, ["libelle", "temps_median_min", "temps_moyen_min", "part_population_a_plus_de_15_min",
                      "part_population_a_plus_de_20_min", "part_population_a_plus_de_30_min"],
                  ["Équipement ou professionnel le plus proche", "Temps médian (min)", "Temps moyen (min)",
                   "À plus de 15 min", "À plus de 20 min", "À plus de 30 min"],
                  # médiane à une décimale, comme la phrase (relecture du 17 novembre 2026) ; un équipement non montré
                  # le dit dans chaque case
                  {"temps_median_min": lambda x: nombre(x, 1) or "non montré",
                   "temps_moyen_min": lambda x: nombre(x, 0) or "non montré",
                   "part_population_a_plus_de_15_min": lambda x: pct(x) or "non montré",
                   "part_population_a_plus_de_20_min": lambda x: pct(x) or "non montré",
                   "part_population_a_plus_de_30_min": lambda x: pct(x) or "non montré"},
                  vide="non montré, voir ci-dessous"), ""]
    inc = (getattr(C.agg, "lieux", None) or {}).get("incoherence_route_cmp")
    if "psychiatrie_ambulatoire" in v.index:
        L += [(f"Dans {nombre(inc['communes'])} communes, où vivent {nombre(inc['habitants'])} habitants dans "
               f"{nombre(inc['departements'])} départements, le temps de l'INSEE jusqu'à une structure de psychiatrie "
               f"ambulatoire dépasse {config.ROUTE_CMP_PENTE} minutes par kilomètre jusqu'au CMP le plus proche, plus "
               f"{config.ROUTE_CMP_MARGE} minutes, ce qu'aucune route ne justifie. "
               + (f"La même règle appliquée aux urgences retient {pct(inc['part_habitants_temoin'], 2)} des habitants. "
                  if "part_habitants_temoin" in inc else "") if inc and inc["communes"] else
               # la limite écrite dit la même chose en mots : seulement quand le calcul manque (relecture du
               # 17 novembre 2026, paragraphe en double)
               limites.phrase_md(["route:psychiatrie_ambulatoire"])), ""]
    L += _comment_lire(
        "Ces durées sont celles d'un trajet en voiture, aux heures creuses, depuis le lieu de résidence vers "
        "l'équipement le plus proche, même s'il se trouve dans un autre département. Pour les personnes sans "
        "voiture, le trajet est souvent plus long. Les professionnels sont ceux qui exercent en libéral. Ceux qui "
        + ("sont salariés d'un hôpital ou d'un CMP sont pris en compte à travers les structures." if famille == SM else
           "sont salariés d'un hôpital sont pris en compte à travers les structures, comme les services d'urgences."),
        "Le plus proche n'est pas toujours disponible. Un professionnel peut ne plus accepter de nouveaux patients, "
        "avoir des délais longs ou pratiquer des dépassements d'honoraires. Ce tableau mesure une proximité, pas un "
        "accès effectif.",
        "Le lien entre ces temps de trajet et le taux de suicide est décrit plus bas, dans la partie sur l'état de "
        "santé mentale et le recours aux soins "
        "(section [« Croisements entre bases »](#croisements-entre-bases))." if famille == SM else "")
    cr, ca = C.R.get("comparaison_route"), C.R.get("comparaison_apl")
    plus = [f"Source, INSEE, données sur la localisation et l'accès de la population aux "
            f"équipements, millésime {ar['annee']} de la base permanente des équipements, distancier Metric-OSRM "
            f"(© les contributeurs d'OpenStreetMap et du projet OSRM), Licence Ouverte. Durées calculées pour chaque "
            f"carreau habité de 200 m, pondérées par sa population (source Filosofi). La Guadeloupe, la Guyane et "
            f"Mayotte ne sont pas couvertes. Médiane estimée à partir des durées regroupées par minute. Valeurs par "
            f"région, département et intercommunalité dans temps_acces.csv."]
    if isinstance(cr, pd.DataFrame) and len(cr):
        cr = cr[cr["prof"].isin(PRINCIPALES[famille])]
        if len(cr):
            proche = "de façon très proche" if cr["rho_spearman"].min() >= .8 else "de façon assez proche"                 if cr["rho_spearman"].min() >= .6 else "de façon seulement en partie semblable"
            plus.append("Commune par commune, la distance à vol d'oiseau utilisée plus haut et le temps de trajet de "
                        f"l'INSEE se classent {proche} (corrélation de rang "
                        + _liste([f"{nombre(r['rho_spearman'], 2)} pour les {pluriel(C.lab[r['prof']])}"
                                  for _, r in cr.iterrows()])
                        + "), alors même que la distance compte tous les professionnels et le temps de trajet les "
                          "seuls libéraux.")
    if isinstance(ca, pd.DataFrame) and len(ca):
        ca = ca.sort_values("rho_epci", ascending=False)
        faible = ca[ca["rho_epci"] < .5]
        txt = ("La DREES publie l'accessibilité potentielle localisée (APL) pour cinq professions. Calculée avec les "
               f"seuls libéraux, comme l'APL ({int(ca['annee_apl'].max())}), l'accessibilité calculée ici classe les "
               "intercommunalités de façon " + ("proche" if ca["rho_epci"].min() >= .7 else "inégalement proche")
               + " (corrélation de rang "
               + _liste([f"{nombre(r['rho_epci'], 2)} pour les {pluriel(C.lab[r['prof']])}" for _, r in ca.iterrows()])
               + "). ")
        gain = ca["rho_epci"] - ca["rho_densite_epci"]
        nets = ca.loc[gain >= .1, "prof"]
        txt += ("Par rapport à la simple densité de libéraux, la prise en compte des communes voisines "
                + (f"améliore nettement l'accord pour les {_liste([pluriel(C.lab[p]) for p in nets])} et " if len(nets) else "")
                + ("change peu de chose pour " + ("les autres professions" if len(nets) else "ces professions")
                   + " (de " + nombre(gain[gain < .1].min(), 2) + " à +" + nombre(gain[gain < .1].max(), 2) + "). "
                   if (gain < .1).any() else ". "))
        if len(faible):
            txt += ("Les écarts les plus grands, pour les "
                    + _liste([pluriel(C.lab[p]) for p in faible["prof"]])
                    + ", tiennent sans doute à ce que l'APL pondère chaque professionnel par son activité réelle et "
                      "la population par ses besoins selon l'âge, ce que les données ouvertes ne permettent pas de "
                      "faire ici. ")
        txt += ("L'APL n'existe pas pour les psychologues ni pour les psychiatres. Pour eux, l'accessibilité calculée "
                "ici reste une approximation, à lire avec ces limites, et les temps de trajet de l'INSEE "
                "donnent une mesure de proximité plus robuste. Détail dans comparaison_apl.csv.")
        plus.append(txt)
    L += _plus_loin(plus)
    return L


def _phrase_sensibilite(C):
    se = C.R.get("sensibilite_accessibilite")
    if not isinstance(se, pd.DataFrame) or se.empty:
        return ""
    return (f"Solidité face au choix de la portée (20 km), en la ramenant à 10 km ou en la portant à 30 km, les "
            f"intercommunalités se classent de façon semblable (corrélation de rang de {nombre(se['rho_epci'].min(), 2)} "
            f"à {nombre(se['rho_epci'].max(), 2)} selon la profession), et de {pct(se['quart_bas_conserve'].min(), 0)} à "
            f"{pct(se['quart_bas_conserve'].max(), 0)} des intercommunalités du quart le moins accessible y restent. "
            f"Détail dans sensibilite_accessibilite.csv.")


def _acces(C: Contexte, famille):
    """Accessibilité, distance au plus proche et méthode à deux étapes (points 5 et 18)."""
    ac, ae, om = C.R.get("accessibilite"), C.R.get("accessibilite_epci"), C.R.get("ombre_urbaine")
    if not isinstance(ac, pd.DataFrame) or ac.empty:
        return []
    profs = [p for p in PRINCIPALES[famille] if p in set(ac["prof"])]
    t = ac.set_index("prof").loc[profs].reset_index()
    t["libelle"] = t["prof"].map(C.lab)
    for p in profs:   # ressemblance entre densité et accessibilité, par intercommunalité
        a = ae[ae["prof"] == p].set_index("epci")["accessibilite"].reindex(C.d_epci.index)
        t.loc[t["prof"] == p, "rho"] = stats.spearmanr(C.d_epci[p], a, nan_policy="omit")[0]
    r = t.iloc[0]
    rare = t.loc[t["part_population_a_plus_de_10_km"].idxmax()]
    L = ["### Distance et accessibilité", "",
         f"{pct(r['part_population_dans_la_commune']).capitalize()} des habitants ont au moins un "
         f"{C.lab[r['prof']].lower()} dans leur commune, et {pct(r['part_population_a_plus_de_10_km'])} vivent à plus "
         f"de 10 km à vol d'oiseau du plus proche."
         + (f" Pour les {pluriel(rare['libelle'])}, c'est {pct(rare['part_population_a_plus_de_10_km'])} des habitants "
            f"qui vivent à plus de 10 km." if rare["prof"] != r["prof"] else ""), "",
         _tableau(t, ["libelle", "part_population_dans_la_commune", "part_population_a_plus_de_5_km",
                      "part_population_a_plus_de_10_km", "part_population_a_plus_de_20_km",
                      "part_population_a_plus_de_30_km", "rho"],
                  ["Profession", "Habitants avec ce professionnel dans leur commune", "À plus de 5 km", "À plus de 10 km",
                   "À plus de 20 km", "À plus de 30 km", "Ressemblance densité et accessibilité"],
                  {"part_population_dans_la_commune": pct, "part_population_a_plus_de_5_km": pct,
                   "part_population_a_plus_de_10_km": pct, "part_population_a_plus_de_20_km": pct,
                   "part_population_a_plus_de_30_km": pct, "rho": lambda v: nombre(v, 2)}), ""]
    L += graphique("distance_" + ("sm" if famille == SM else "sante"))
    L += _comment_lire(
        "La distance est mesurée à vol d'oiseau entre le centre de la commune de résidence et le centre de la "
        "commune la plus proche où exerce au moins un professionnel. Elle est nulle quand un professionnel exerce "
        "dans la commune. Les trajets réels sont plus longs.",
        "L'accessibilité tient compte à la fois de la distance et de la concurrence entre habitants pour les mêmes "
        "professionnels, y compris ceux des communes voisines. Elle s'exprime, comme une densité, en professionnels "
        "pour 10 000 habitants, pour 100 000 pour une profession rare. La dernière colonne indique si les intercommunalités se classent de la même façon "
        "selon la densité et selon l'accessibilité, 1 voulant dire un classement identique.")
    if isinstance(om, pd.DataFrame) and not om.empty:
        p0 = PRINC[famille]
        x = om[om["prof"] == p0]
        o, d = x[x["categorie"] == "ombre_urbaine"], x[x["categorie"] == "desert"]
        if len(x):
            dep_epci = C.ref.epci.set_index("code")["dep"]
            d = d.sort_values("population", ascending=False)
            om = d["code"].map(dep_epci).isin(config.DEPS_DROM)
            ex = f" {nombre(int(om.sum()))} de ces intercommunalités sont outre-mer." if om.any() else ""
            L += [f"Parmi les intercommunalités du quart le moins bien doté en {pluriel(C.lab[p0])}, {len(o)} gardent une "
                  f"accessibilité au-dessus de la médiane, parce que des professionnels exercent juste à côté. Elles "
                  f"relèvent plutôt de l'ombre d'un pôle voisin. À l'inverse, {len(d)}, où vivent "
                  f"{nombre(d['population'].sum())} habitants, restent aussi dans le quart le moins accessible." + ex, ""]
    L += _plus_loin([
        "Accessibilité potentielle à deux étapes (méthode 2SFCA avec décroissance par paliers), inspirée de "
        "l'accessibilité potentielle localisée (APL) de la DREES, avec deux différences importantes. Les distances "
        "sont à vol d'oiseau et non en temps de trajet, avec des paliers de poids 1 jusqu'à 10 km, 0,66 de 10 à "
        "15 km, 0,33 de 15 à 20 km et 0 au-delà. L'offre est un nombre de personnes et non un volume d'activité, et "
        "la demande n'est pas pondérée par l'âge. La DREES ne publie l'APL que pour les médecins généralistes, "
        "infirmiers, masseurs-kinésithérapeutes, sages-femmes et chirurgiens-dentistes. Pour les psychologues et "
        "les psychiatres, cet indicateur est une première approche. Centres des communes calculés à partir des "
        "contours communaux (point intérieur du plus grand morceau). Valeurs par commune dans "
        "accessibilite_communes.csv, par intercommunalité dans accessibilite_epci.csv.", _phrase_sensibilite(C)])
    return L + _route(C, famille)


FINANCIER = {SM: ["psychiatre"], SANTE: ["pediatre", "gynecologue", "ophtalmologue", "medecin_generaliste"]}


def _financier(C: Contexte, famille):
    """Accès financier aux spécialistes libéraux (secteur conventionnel) et accès au médecin traitant."""
    ac = C.externes.get("ameli_acces")
    if not ac or ac.get("secteurs") is None:
        return []
    t = ac["secteurs"]
    lab = {i: l for _p, i, l, _f in config.AMELI_SECTEURS_PROFESSIONS}
    fr = t[(t["niveau"] == "FR") & t["prof"].isin(FINANCIER[famille])].set_index("prof").reindex(FINANCIER[famille]).dropna(how="all")
    if fr.empty:
        return []
    dep = t[(t["niveau"] == "dep") & ~t["code"].isin(config.AMELI_DEPARTEMENTS_EXCLUS)]
    fr["libelle"] = fr.index.map(lab)
    fr["autres"] = fr["secteur_2_sans_optam"] + fr["non_conventionnes"]
    fr["mediane"] = [dep.loc[dep["prof"] == p, "part_depassements"].median() for p in fr.index]
    p0 = fr.index[0]
    d0 = dep.loc[dep["prof"] == p0, "part_depassements"].dropna()
    L = ["### Accès financier", "",
         f"En {fr['annee'].iloc[0]}, {pct(fr.at[p0, 'part_depassements'])} des {fr.at[p0, 'libelle'].lower()} libéraux "
         f"peuvent pratiquer des dépassements d'honoraires, dont {pct(fr.at[p0, 'part_depassements_libres'])} sans "
         f"l'encadrement de l'Optam. Selon les départements, cette part va de {pct(d0.min())} à {pct(d0.max())}.", "",
         _tableau(fr.reset_index(), ["libelle", "liberaux", "secteur_1", "secteur_2_optam", "autres", "part_depassements",
                                     "mediane"],
                  ["Profession", "Libéraux conventionnés ou non", "Secteur 1", "Secteur 2 avec Optam",
                   "Secteur 2 sans Optam ou non conventionnés", "Pouvant pratiquer des dépassements",
                   "Milieu des départements"],
                  {"liberaux": nombre, "secteur_1": nombre, "secteur_2_optam": nombre, "autres": nombre,
                   "part_depassements": pct, "mediane": pct}), ""]
    L += _comment_lire(
        "En secteur 1, le médecin applique le tarif de la Sécurité sociale. En secteur 2, il peut le dépasser. "
        "L'Optam est un engagement à limiter ces dépassements. Un médecin non conventionné fixe librement ses "
        "honoraires, presque sans remboursement. Ces chiffres mesurent un obstacle financier possible, pas les "
        "dépassements réellement facturés, et ne concernent que les libéraux."
        + (" Les CMP ne facturent pas de dépassement." if famille == SM else ""))
    plus = [f"Source, Assurance Maladie, effectifs de libéraux par secteur conventionnel, année {fr['annee'].iloc[0]}, "
            f"licence ODbL. Part non calculée pour un département qui compte moins de "
            f"{config.AMELI_SECTEURS_EFFECTIF_MIN} libéraux de la profession. Mayotte est exclue. Valeurs par "
            f"département dans contexte_dep_odbl.csv."]
    # dépassements réellement facturés par les libéraux de secteur 2 (montants des honoraires, 28 octobre 2026)
    h = ac.get("honoraires")
    if h is not None and not h.empty:
        hf = h[(h["niveau"] == "FR") & h["prof"].isin(FINANCIER[famille])].set_index("prof").reindex(FINANCIER[famille]).dropna(how="all")
        hd = h[(h["niveau"] == "dep") & ~h["code"].isin(config.AMELI_DEPARTEMENTS_EXCLUS)]
        if not hf.empty and hf["taux_depassement_s2"].notna().any():
            hf["libelle"] = hf.index.map(lab)
            hf["mediane"] = [hd.loc[hd["prof"] == q, "taux_depassement_s2"].median() for q in hf.index]
            hf["publies"] = [int(hd.loc[hd["prof"] == q, "taux_depassement_s2"].notna().sum()) for q in hf.index]
            q0 = hf.index[0]
            v0 = hd.loc[hd["prof"] == q0, "taux_depassement_s2"].dropna()
            L += ["#### Dépassements réellement facturés", "",
                  f"En {h['annee'].iloc[0]}, les dépassements facturés par les {hf.at[q0, 'libelle'].lower()} libéraux de "
                  f"secteur 2 représentent {pct(hf.at[q0, 'taux_depassement_s2'])} de leurs honoraires sans dépassement. "
                  # un taux publié à 0 recouvre des dépassements minuscules mais réels (arrondi du jeu), jamais un 0 seul
                  f"Selon les départements, ce taux va de {pct(v0.min()) if v0.min() > 0 else 'moins de 0,1 %'} à "
                  f"{pct(v0.max())}, avec une médiane de "
                  f"{pct(v0.median())}.", "",
                  _tableau(hf.reset_index(), ["libelle", "taux_depassement_s2", "mediane", "publies"],
                           ["Profession", "Dépassements rapportés aux honoraires sans dépassement, France", "Milieu des départements",
                            "Départements où le taux est publié"],
                           {"taux_depassement_s2": pct, "mediane": pct, "publies": nombre}), ""]
            L += _comment_lire(
                "Le taux rapporte les dépassements facturés par les libéraux de secteur 2 à leurs honoraires sans "
                "dépassement, tel que le publie l'Assurance Maladie. Un taux de 50 % veut dire que, pour 100 euros "
                "au tarif de la Sécurité sociale, ces médecins facturent en moyenne 50 euros de plus. C'est une "
                "moyenne sur l'ensemble de leurs actes, pas ce que paie chaque patient.",
                limites.phrase_md(["taux_depassement"]))
            plus.append(f"Source, Assurance Maladie, montants des honoraires des libéraux par territoire, année "
                        f"{h['annee'].iloc[0]}, licence ODbL. Valeurs par département dans contexte_dep_odbl.csv et "
                        f"honoraires_odbl.csv.")
    ald = ac.get("ald")
    if famille == SANTE and ald is not None and not ald.empty:
        a = ald[(ald["niveau"] == "dep") & ~ald["code"].isin(config.AMELI_DEPARTEMENTS_EXCLUS)].set_index("code")["valeur"].dropna()
        v_fr = ald.loc[ald["niveau"] == "FR", "valeur"]
        n, d, _pop = tables(C.agg, C.ref, "dep", "all")
        lien = ""
        if "medecin_generaliste" in d and len(a) > 20:
            j = pd.concat([a.rename("ald"), d["medecin_generaliste"].rename("dens")], axis=1).dropna()
            rho = stats.spearmanr(j["ald"], j["dens"])[0]
            lien = (f" Entre départements, cette part et la densité de médecins généralistes ont un lien "
                    f"{force(rho)} (rho = {nombre(rho, 2)}), "
                    + ("les départements mieux dotés ayant moins de patients sans médecin traitant." if rho < -.3 else
                       "ce qui montre que la densité seule ne dit pas tout de l'accès au médecin traitant."))
        L += ["#### Patients sans médecin traitant", "",
              f"En {ald['annee'].iloc[0]}, {nombre(v_fr.iloc[0], 1) if len(v_fr) else ''} % des patients en affection "
              f"longue durée n'ont pas déclaré de médecin traitant. Selon les départements, cette part va de "
              f"{nombre(a.min(), 1)} % à {nombre(a.max(), 1)} %, avec une médiane de {nombre(a.median(), 1)} %." + lien, ""]
        L += _comment_lire("Une affection longue durée est une maladie chronique grave (diabète, cancer, trouble "
                           "psychiatrique de longue durée...). Ces patients ont particulièrement besoin d'un médecin "
                           "traitant. Ne pas en avoir peut traduire une difficulté à en trouver un, mais aussi un "
                           "suivi organisé autrement.")
        plus.append(f"Source, Assurance Maladie, part des patients en affection longue durée sans médecin traitant, "
                    f"année {ald['annee'].iloc[0]}, licence ODbL.")
    if "#### Patients sans médecin traitant" in L:
        L[0] = "### Accès financier et médecin traitant"
    L += _plus_loin(plus)
    return L


AGE = {SM: ["psychiatre"], SANTE: ["medecin_generaliste", "pediatre", "gynecologue", "ophtalmologue", "chirurgien_dentiste",
                                    "masseur_kinesitherapeute", "sage_femme", "pharmacien", "infirmier_liberal"]}


def _age(C: Contexte, famille):
    """Part des professionnels de 60 ans et plus, d'après les séries de la DREES (28 octobre 2026)."""
    ag = C.externes.get("age")
    if not ag or ag.get("table") is None:
        return []
    t = ag["table"]
    ids = [f"age60_{p}" for p in AGE[famille]]
    fr = t[(t["niveau"] == "france") & t["indicateur"].isin(ids)]
    if fr.empty:
        return []
    dep = t[(t["niveau"] == "dep") & ~t["code"].isin(config.DEPARTEMENTS_EXCLUS_CROISEMENTS)]
    lignes = []
    for i in ids:
        x = fr[fr["indicateur"] == i].sort_values("annee")
        if len(x) < 1:
            continue
        a0, a1 = x.iloc[0], x.iloc[-1]
        d = dep[(dep["indicateur"] == i) & (dep["annee"] == a1["annee"])]["part_60"]
        lignes.append({"libelle": a1["libelle"], "annee0": int(a0["annee"]), "part0": a0["part_60"], "annee1": int(a1["annee"]),
                       "part1": a1["part_60"], "mediane": d.median(), "min": d.min(), "max": d.max()})
    if not lignes:
        return []
    T = pd.DataFrame(lignes)
    r = T.iloc[0]
    # « Psychiatres, dont psychiatres de l'enfant » devient « psychiatres (psychiatres de l'enfant compris) » dans la phrase
    nom, _, dont = minuscule(r["libelle"]).partition(", dont ")
    nom = nom + (f" ({dont} compris)" if dont else "")
    T["libelle"] = T["libelle"].map(lambda v: v.replace(", dont psychiatres de l'enfant", ", y compris psychiatres de l'enfant"))
    L = ["### Âge des professionnels", "",
         f"Au 1er janvier {r['annee1']}, {pct(r['part1'])} des {nom} ont 60 ans ou plus, contre "
         f"{pct(r['part0'])} en {r['annee0']}. Selon les départements, cette part va de {pct(r['min'])} à "
         f"{pct(r['max'])}." + (" L'âge des psychologues n'est pas publié de façon utilisable." if famille == SM else ""), "",
         _tableau(T, ["libelle", "annee0", "part0", "annee1", "part1", "mediane"],
                  ["Profession", "Première année", "60 ans et plus", "Dernière année", "60 ans et plus",
                   "Milieu des départements"],
                  {"annee0": str, "annee1": str, "part0": pct, "part1": pct, "mediane": pct}), ""]
    L += _comment_lire(
        "La part des 60 ans et plus est un repère du renouvellement à venir de la profession dans le territoire. Elle "
        "ne prévoit pas les départs, qui dépendent aussi de l'âge de cessation d'activité et des installations.",
        limites.phrase_md(["age_drees"]))
    return L


def _manques_sae_phrase(C: Contexte, L: dict, x: pd.DataFrame) -> str:
    """Limite écrite à côté du tableau des distances : départements où FINESS et le ROR inscrivent moins de la moitié
    des structures que les hôpitaux déclarent à la SAE (lieux.manques_sae). Leur distance et leur nombre pour 100 000 ne
    sont pas publiés, et la distance de la France du tableau est calculée sans eux pour ce type (lieux.masquer_manques,
    audit du 16 décembre 2026 ; relecture du 17 novembre 2026, Puy-de-Dôme et Haut-Rhin pour les CMP pour adultes)."""
    m = L.get("manques_sae")
    if not isinstance(m, pd.DataFrame) or m.empty:
        return ""
    m = m[(m["niveau"] == "dep") & m["manque"] & m["type"].isin(set(x["type"]))]
    if m.empty:
        return ""
    noms = C.ref.deps.set_index("code")["nom"]
    lab = {t[0]: t[1] for t in config.LIEUX_TYPES}
    parts = []
    for tid, g in m.groupby("type", sort=False):
        deps = [noms.get(c, c) for c in sorted(g["code"])]
        parts.append(f"{lab.get(tid, tid)} : {_liste(deps) if len(deps) <= 4 else f'{len(deps)} départements'}")
    n = m["code"].nunique()
    return (f"Dans {n} {'département' if n == 1 else 'départements'}, FINESS et le ROR inscrivent moins de la moitié des "
            f"structures que les hôpitaux déclarent à la SAE pour un type ({' ; '.join(parts)}). La distance et le nombre "
            "pour 100 000 habitants n'y sont pas publiés pour ce type, et la distance de la France, dans ce tableau, est "
            "calculée sans eux pour ce type.")


def _lieux(C: Contexte, famille):
    """Structures de soins de la famille, FINESS et ROR réunis sans double compte (pipeline/lieux.py), avec leur provenance,
    la distance des habitants au plus proche et, en santé, la confrontation aux chiffres publiés."""
    from . import lieux as lieux_mod
    L = getattr(C.agg, "lieux", None)
    if not L:
        return []
    x = L["lieux"]
    x = x[x["famille"] == famille]
    if x.empty:
        return []
    couv = L["couverture"].set_index("type")
    dfr = (L.get("distances") or {}).get("fr")
    dfr = dfr.set_index("type") if isinstance(dfr, pd.DataFrame) else pd.DataFrame()
    lignes = []
    for tid, lib, fam, groupe, _r in config.LIEUX_TYPES:
        if fam != famille:
            continue
        g = x[x["type"] == tid]
        if g.empty:
            continue
        complet = bool(couv.at[tid, "complet"]) if tid in couv.index else False
        # trois classes de confirmation montrées au lecteur (décision du 21 octobre 2026), la provenance
        # (FINESS, ROR, les deux) et le détail par source restent dans la page méthode et lieux_soins.csv
        from . import confirmation as conf_mod
        etabli = "confirmation" in g and g["confirmation"].notna().any()
        k = conf_mod.compter_classes(g["confirmation"]) if etabli else {}
        lignes.append({"groupe": groupe, "libelle": lib, "n": len(g), "complet": complet,
                       "part": couv.at[tid, "part_departements"] if tid in couv.index else None,
                       "conf": k.get("confirmee") if etabli else None,
                       "rec": (k.get("recoupee") if tid in conf_mod.TYPES_RECOUPES else "sans objet") if etabli else None,
                       # à confirmer et non confirmées réunies dans une colonne (décision du 18 novembre 2026)
                       "abv": k.get("a_verifier", 0) + k.get("non_confirmee", 0) if etabli else None,
                       "dist": dfr.at[tid, "distance_mediane_km"] if complet and tid in dfr.index else None,
                       "p30": dfr.at[tid, "part_plus_30_km"] if complet and tid in dfr.index else None})
    t = pd.DataFrame(lignes)
    n = lambda tid: int((x["type"] == tid).sum())  # noqa: E731
    if famille == SM:
        tete = (f"FINESS et le Répertoire opérationnel des ressources (ROR), réunis sans double compte, recensent "
                f"{nombre(n('lieu_cmp'))} centres médico-psychologiques (CMP) distincts. "
                + lieux_mod.phrase_publics_cmp(lieux_mod.repartition_cmp(L["lieux"], "fr").iloc[0])
                + _phrase_cmpp_camsp(x))
    else:
        tete = (f"FINESS et le Répertoire opérationnel des ressources (ROR), réunis sans double compte, recensent "
                f"{nombre(n('lieu_urgences'))} services d'urgences, {nombre(n('lieu_maternite'))} maternités et "
                f"{nombre(n('lieu_ehpad'))} EHPAD, parmi {nombre(len(x))} structures de santé de tous types.")
    f1 = lambda v: nombre(v, 1)  # noqa: E731
    L_ = ["### Structures de soins, FINESS et ROR réunis", "", tete, ""]
    if t["conf"].notna().any():
        L_ += ["Pour les types confrontés à des listes indépendantes de FINESS et du ROR, chaque structure est classée "
               "selon ce qui la confirme. Confirmée, elle est nommée par une autre source (son établissement, la Haute "
               "Autorité de santé, le répertoire Sirene, son site principal ou une vérification à la main). Recoupée par "
               "la statistique des hôpitaux, c'est le nombre de CATTP de son hôpital, ou les places d'hôpital de jour "
               "ou les lits à temps plein de "
               "son site, qui concorde avec la statistique annuelle des établissements de santé (SAE), que chaque hôpital "
               "remplit pour la DREES, pas l'adresse. Ce recoupement n'existe que pour les CATTP, les hôpitaux de jour et l'hospitalisation complète "
               "(« sans objet » pour les autres types). Non confirmée, elle n'est inscrite que dans FINESS ou le ROR : "
               "soit à confirmer, pas encore vérifiée une à une, soit cherchée sur les sources de son établissement sans "
               "source officielle de moins de trois ans, ce qui ne veut pas dire qu'elle est fermée. Les trois colonnes refont le "
               "nombre de structures, et portent « non établi » pour les types dont le niveau n'est pas établi. Le détail par "
               "source et la provenance de chaque inscription sont dans la page "
               "« Méthode, données et limites » et dans lieux_soins.csv.", ""]
    for g in t["groupe"].drop_duplicates():
        tg = t[(t["groupe"] == g) & t["complet"]]
        inc = t[(t["groupe"] == g) & ~t["complet"]]
        L_ += [f"#### {g}", ""]
        if len(tg):
            avec = tg["conf"].notna().any()
            cols = ["libelle", "n"] + (["conf", "rec", "abv"] if avec else []) + ["dist", "p30"]
            tetes = (["Type de structure", "Structures"] + (["Confirmées", "Recoupées par la statistique des hôpitaux", "Non confirmées"] if avec
                                                            else []) + ["Distance médiane des habitants (km)",
                                                                        "Habitants à plus de 30 km"])
            L_ += [_tableau(tg, cols, tetes, {"n": nombre, "conf": nombre, "abv": nombre, "dist": f1,
                                              "rec": lambda v: v if isinstance(v, str) else nombre(v),
                                              "p30": pct}, vide="non établi",
                            zero={"conf": "aucune", "rec": "aucune", "abv": "aucune"}), ""]
        if g == config.G_ADD and famille == SM:
            L_ += ["Les trois comptes des CSAPA, le recours aux soins et les consommations d'alcool et de tabac sont "
                   "réunis dans la partie « Addictologie ».", ""]
        if len(inc):
            L_ += [("Recensés dans une partie des départements seulement, ces types sont listés sans être comparés "
                    "entre territoires." if len(tg) else "Recensés dans une partie des départements seulement."), "",
                   _tableau(inc, ["libelle", "n", "part"], ["Type de structure", "Structures", "Part des départements"],
                            {"n": nombre, "part": pct}), ""]
    if famille == SM:
        tx = tableau_exercice(L.get("exercice"), "fr", "FR", C.lab)
        if tx:
            L_ += ["#### Où exercent les professionnels de ces structures", ""] + tx
    refs = L.get("references")
    if famille == SANTE and isinstance(refs, pd.DataFrame) and len(refs):
        r = refs.assign(libelle=refs["type"].map({tp[0]: tp[1] for tp in config.LIEUX_TYPES}))
        L_ += ["Ces comptes se rapprochent des chiffres publiés par la DREES, avec un écart de quelques pour cent qui "
               "tient aux dates (2023 pour la DREES, la dernière version du ROR ici) et à ce que chaque source compte.", "",
               _tableau(r, ["libelle", "lieux", "reference", "date_reference", "source"],
                        ["Type de structure", "Structures recensées ici", "Chiffre publié", "Date", "Source"],
                        {"lieux": nombre, "reference": nombre}), ""]
    prec = x["precision"].value_counts(normalize=True)
    L_ += _comment_lire(
        "Une structure est un établissement ou un service recensé par FINESS ou par le ROR, à une adresse. Deux structures "
        "distinctes à la même adresse comptent pour deux, sauf deux CMP du même public, qui ne font qu'un lieu. Une même "
        "structure décrite par les deux bases ou inscrite deux fois ne compte qu'une fois. Les deux bases sont rapprochées "
        "par le numéro FINESS de l'établissement, par l'entité juridique et la commune, puis par le nom, pour qu'une même "
        "structure ne compte qu'une fois. La distance médiane est celle qui "
        "sépare la moitié des habitants de la structure la plus proche, à vol d'oiseau depuis le centre de leur commune.",
        _manques_sae_phrase(C, L, x),
        "Une structure n'est pas une capacité. Les structures ne s'ajoutent pas aux professionnels, elles se lisent à côté. Les "
        "unités hospitalières (hôpitaux de jour, hospitalisation, urgences, maternités...) ne sont décrites que dans le "
        "ROR, FINESS ne les distinguant pas : leur confirmation par une autre source n'est pas établie"
        + (", d'où la mention « non établi »." if famille == SM else "."),
        "Détail dans lieux_soins.csv (une structure par ligne, avec son emplacement et sa provenance), lieux_soins_dep.csv, "
        "distances_lieux_dep.csv et concordance_finess_ror.csv.",
        limites.phrase_md(["lieux"]))
    L_ += _plus_loin([
        "Emplacement des structures, " + ", ".join(f"{lieux_mod.PRECISIONS[k]} {pct(v)}" for k, v in prec.items()
                                              if k in lieux_mod.PRECISIONS) + ".",
        "Les unités du ROR sont classées par leur catégorie, leur champ d'activité, leur mode de prise en charge et l'âge "
        "de leurs patients (nomenclatures de l'Agence du numérique en santé). Une unité est réservée aux enfants et aux "
        "adolescents quand l'âge maximal de ses patients ne dépasse pas 21 ans ou quand son nom le dit. Ne sont pas "
        "comptées parmi les CMP, même quand le ROR les y range, les équipes mobiles, la psychiatrie de liaison, les "
        "urgences psychiatriques, les consultations non sectorisées, les consultations d'un hôpital ou d'une clinique désignées seulement comme consultations de psychiatrie, les consultations spécialisées (psychotraumatisme, addictologie, diagnostic de "
        "l'autisme), les maisons des adolescents, les hôpitaux de jour, la réhabilitation, la thérapie familiale, "
        "les groupes de psychoéducation des proches, les centres de diagnostic ou d'évaluation et d'orientation, "
        "les unités d'hospitalisation et les CATTP, les consultations externes, de pathologie du travail ou pour "
        "étudiants, "
        "l'accueil familial thérapeutique, les soins en milieu pénitentiaire et les "
        "consultations de ville nominatives, sauf quand leur nom dit aussi CMP."]
        + _phrase_relecture(L) + _phrase_confirmation(L) + _phrase_sae(L, famille))
    L_ += _eloignement(C, L, famille)
    if famille == SM:
        L_ += _menages_voiture(C)
        L_ += _complements_cmp(C, L)
    return L_


INTERTITRE_VOITURE = "Les ménages sans voiture et le temps de route"


def _menages_voiture(C):
    """Ménages sans voiture selon le temps de route jusqu'aux structures (maquette validée le 12 décembre 2026),
    repris sous la question des distances de la page Santé mentale (questions.FAMILLES, « suite »)."""
    from . import menages_voiture as MV
    M = C.R.get("menages_voiture")
    if not M or MV.TYPES[0][0] not in M["types"]:
        return []
    T = MV.textes(M)
    fr = M["france"]
    plus = []
    for t in M["types"].values():
        lo = t["loin"]
        plus += [f"**{t['lab']}.** {nombre(lo['communes'])} communes où plus de la moitié des habitants sont à plus de "
                 f"30 minutes : {nombre(round(lo['sans'], -1))} ménages sans voiture, {pct(lo['sans'] / lo['men'])} de "
                 f"leurs ménages ({pct(lo['hors_guyane'])} hors Guyane), et {pct(lo['p80'])} d'habitants de 80 ans et "
                 f"plus, contre {pct(fr['p80'])} dans l'ensemble des communes.",
                 _tableau(pd.DataFrame(t["lignes"]), ["tranche", "communes", "men", "sans", "part", "p80"],
                          ["Temps de route médian de la commune", "Communes", "Ménages", "Ménages sans voiture",
                           "Part sans voiture", "Part des 80 ans et plus"],
                          {"communes": nombre, "men": lambda v: nombre(round(v)), "sans": lambda v: nombre(round(v)),
                           "part": pct, "p80": pct})]
    plus.append(f"Valeurs pour chaque type dans {MV.FICHIER}.")
    return (["### " + INTERTITRE_VOITURE, "", T["resultat"], ""] + graphique("voiture_sm")
            + _comment_lire(T["lire"], limites.A_SAVOIR + T["savoir"]) + _plus_loin(plus))


INTERTITRE_JEUNES = "Les hospitalisations des jeunes pour geste auto-infligé"


def _gestes_jeunes(C):
    """Les hospitalisations des jeunes pour geste auto-infligé (maquette validée le 13 décembre 2026,
    prototypes/gestes_jeunes_2026-12-13/), question #q12 de la page Santé mentale. Chaque « Comment lire » suit sa
    figure ; les phrases sur les distances et le repère de la psychiatrie restent visibles sur la page (MARQUE_VISIBLE),
    les tableaux vont dans les chiffres repliés."""
    from . import gestes_jeunes as GJ
    from . import regle_lien as RL
    from .pages_domaine import MARQUE_VISIBLE
    from .sources.gestes_jeunes import PAGES, SOURCE_DREES, SOURCE_ODISSE
    J = C.R.get("gestes_jeunes")
    if not J:
        return []
    T = GJ.textes(J)
    a1, dep, cr = J["a1"], J["dep"], J["cr"]
    sens = {"hausse": "hausse au-delà du hasard", "baisse": "baisse au-delà du hasard", "gris": "peut tenir au hasard"}

    # Mayotte : un taux très bas, hors mesure, ne reste pas seul (relecture du 14 décembre 2026)
    may = dep.loc[dep.index == "976"] if "976" in dep.index else dep.iloc[0:0]

    def lecture(r):
        if r.name == "976":
            return "non mesurée, taux très bas, voir sous le tableau"
        if r["sens"] != "nd":
            return sens[r["sens"]]
        return (f"non mesurée, effectif de {a1} qui peut être inférieur à 5" if r["n0"] >= GJ.SEUIL
                else f"non mesurée, moins de {GJ.SEUIL} jeunes en {GJ.A0}")

    def valeur(n, t):
        # la règle unique des taux de Santé publique France (odisse.effectif_petit), la même que les pages
        return "non publié, moins de 5 possible" if GJ.petit(pd.Series([n])).iloc[0] else nombre(t, 1)

    d = dep.sort_values("nom", key=cle_alphabetique)
    d = pd.DataFrame({"nom": d["nom"],
                      "v0": [nombre(r.t0, 1) if r.sens != "nd" else (valeur(r.n0, r.t0) if r.n0 >= GJ.SEUIL or GJ.petit(pd.Series([r.n0])).iloc[0]
                                                                     else f"moins de {GJ.SEUIL} jeunes")
                             for r in d.itertuples()],
                      "v1": [valeur(r.n1, r.t1) for r in d.itertuples()],
                      "ev": [GJ.signe(r.evol) if r.sens != "nd" else "non mesurée" for r in d.itertuples()],
                      "lec": [lecture(r) for _, r in d.iterrows()]})
    t_dep = _tableau(d, ["nom", "v0", "v1", "ev", "lec"],
                     ["Département", f"{GJ.A0}, pour 100 000", f"{a1}, pour 100 000", "Évolution", "Lecture"])
    c = pd.DataFrame({"lab": cr["lab"], "n": cr["n"], "rho": cr["rho"].map(GJ.rho_txt), "v": cr["v"],
                      "rho_p": cr["rho_p"].map(GJ.rho_txt), "v_p": cr["v_p"]})
    t_cr = _tableau(c, ["lab", "n", "rho", "v", "rho_p", "v_p"],
                    ["Distance médiane au lieu le plus proche", "Départements", "Corrélation de rang", "Lecture",
                     "À densité de population égale", "Lecture"], {"n": nombre})
    note = (f"{RL.phrase_seuil()} La correction porte sur les {GJ.NOMBRES[len(cr)]} distances, fixées avant le calcul ; "
            "les maisons des adolescents n’en font pas partie, leur recensement étant incomplet. Mayotte n’est pas "
            "comprise dans les croisements entre départements. Avec la densité de population seule, la corrélation est "
            f"de {GJ.rho_txt(J['rho_dens'][0])}.")
    if len(may) and pd.notna(may["t1"].iloc[0]) and not GJ.petit(may["n1"]).iloc[0]:
        note += (f" À Mayotte, le taux de {a1} repose sur {nombre(may['n1'].iloc[0])} jeunes hospitalisés, très en dessous "
                 "des autres départements ; la source n’en donne pas la raison, la population de Mayotte est estimée "
                 "(voir ses limites) et son évolution n’est pas mesurée.")
    sources = (f"Sources, [{SOURCE_DREES}]({PAGES['drees']}), [{SOURCE_ODISSE}]({PAGES['odisse']}), "
               f"[DREES, Études et résultats n°{GJ.NB}1300]({PAGES['er1300']}), distances calculées par le site. "
               f"Valeurs dans {GJ.FICHIER_FRANCE}, {GJ.FICHIER_DEPARTEMENTS} et {GJ.FICHIER_DISTANCES}.")
    return (["#### " + INTERTITRE_JEUNES, "", T["resultat"], ""]
            + graphique("jeunes_courbe_sm") + ["**Comment lire.** " + T["lire_c"], ""]
            + graphique("jeunes_carte_sm") + ["**Comment lire.** " + T["lire_m"], ""]
            + [MARQUE_VISIBLE, "", T["distance"], "", MARQUE_VISIBLE, "", T["repere"], ""]
            + ["**À savoir.** " + T["savoir"], ""]
            + _plus_loin(["**Évolution par département, par ordre alphabétique.**", t_dep,
                          "**Taux des moins de 18 ans et distances, toutes les corrélations.**", t_cr, note, sources]))


def _complements_cmp(C, L):
    """Ce qu'on peut dire des CMP au-delà de leur nombre (pipeline/structures_analyses.py, 15 octobre 2026), double
    éloignement, charge par CMP d'après la SAE, zones d'éloignement contiguës, et sensibilité des résultats au niveau
    de confirmation des structures. Phrases descriptives, aucun nom de territoire en tête."""
    de, ch, ze, sb = (L.get(k) for k in ("double_eloignement", "charge_cmp", "zones_eloignement", "sensibilite"))
    if not any(isinstance(v, pd.DataFrame) and len(v) for v in (de, ch, ze, sb)):
        return []
    f1 = lambda v: nombre(v, 1)  # noqa: E731
    L_ = ["### Les CMP au-delà de leur nombre", ""]
    tete, loin = [], []
    if isinstance(de, pd.DataFrame) and len(de):
        fr = de[de["niveau"] == "fr"].set_index("champ")
        if "adultes" in fr.index:
            a = fr.loc["adultes"]
            tete.append(f"{pct(a['part_double_eloignement'])} des habitants, soit {nombre(round(a['habitants_double_eloignement'], -3))}, "
                        f"vivent dans une intercommunalité où aucun psychiatre ne déclare exercer et à plus de "
                        f"{config.DOUBLE_ELOIGNEMENT_KM} km d'un CMP pour adultes.")
        if "enfants" in fr.index:
            e = fr.loc["enfants"]
            tete.append(f"Pour les enfants, {pct(e['part_double_eloignement'])} des habitants vivent dans une "
                        f"intercommunalité sans psychiatre qualifié pour l'enfant et l'adolescent, et à plus de {config.DOUBLE_ELOIGNEMENT_KM} km "
                        f"d'un CMP pour enfants, d'un CMPP ou d'un CAMSP.")
    if isinstance(ch, pd.DataFrame) and len(ch):
        fr = ch[ch["niveau"] == "fr"].set_index("public")
        dep = ch[ch["niveau"] == "dep"]
        if "adultes" in fr.index:
            a = fr.loc["adultes"]
            da = dep[dep["public"] == "adultes"]["patients_par_cmp"].dropna()
            tete.append(f"D'après la statistique annuelle des établissements de santé, un CMP pour adultes déclaré "
                        f"correspond en moyenne à {nombre(round(a['patients_par_cmp'], -1))} patients suivis seulement "
                        f"en ambulatoire dans l'année, sans prise en charge à temps complet ni à temps partiel, et à {f1(a['etp_psychiatres_par_cmp'])} "
                        f"{'psychiatre' if a['etp_psychiatres_par_cmp'] < 2 else 'psychiatres'} en temps plein, "
                        f"de {nombre(round(da.quantile(.1), -1))} à {nombre(round(da.quantile(.9), -1))} patients selon "
                        f"les départements (un sur dix en dessous, un sur dix au-dessus).")
        if "enfants" in fr.index:
            e = fr.loc["enfants"]
            tete.append(f"Pour un CMP pour enfants, {nombre(round(e['patients_par_cmp'], -1))} patients suivis seulement en ambulatoire et "
                        f"{f1(e['etp_psychiatres_par_cmp'])} {'psychiatre' if e['etp_psychiatres_par_cmp'] < 2 else 'psychiatres'} "
                        f"en temps plein.")
    if isinstance(ze, pd.DataFrame) and len(ze):
        za = ze[ze["type_structure"] == "lieu_cmp_adultes"]
        if len(za):
            n_hh = int((za["zone"] == "eloignement_groupe").sum())
            tete.append(f"L'éloignement d'un CMP pour adultes se regroupe dans l'espace, {nombre(n_hh)} intercommunalités "
                        f"éloignées sont entourées d'intercommunalités elles aussi éloignées (indice de Moran "
                        f"{nombre(za['moran_global'].iloc[0], 2)}).")
            loin.append("Zones d'éloignement, Moran local des distances médianes (en logarithme) par intercommunalité, "
                        "voisines par la frontière, p-valeurs analytiques corrigées par Benjamini-Hochberg pour chaque type. "
                        "Liste des intercommunalités et des autres types dans zones_eloignement.csv.")
    L_ += [" ".join(tete), ""]
    if isinstance(de, pd.DataFrame) and len(de):
        rg = de[(de["niveau"] == "reg") & (de["champ"] == "adultes")].sort_values("nom")
        if len(rg):
            L_ += [_tableau(rg, ["nom", "population", "part_sans_professionnel", "part_loin_structure",
                                 "part_double_eloignement"],
                            ["Région", "Habitants", "Sans psychiatre déclaré dans l'intercommunalité",
                             "À plus de 20 km d'un CMP pour adultes", "Les deux à la fois"],
                            {"population": nombre, "part_sans_professionnel": _aucun_habitant,
                             "part_loin_structure": _aucun_habitant, "part_double_eloignement": _aucun_habitant}), ""]
    if isinstance(sb, pd.DataFrame) and len(sb):
        from .lecture import minuscule
        diff = sb[~sb["conclusion_identique"]]
        n_conf = sb[sb["mesure"].str.startswith("Nombre")]
        from .lieux import _court
        # libellé avec son public (deux lignes « Hôpitaux de jour » sinon) ; « confirmées par une source officielle » :
        # sans les examens à la main non sourcés, que le premier tableau compte (relecture du 17 novembre 2026)
        tab_conf = _tableau(n_conf.assign(t=[_court(l_, t_) for l_, t_ in zip(n_conf["libelle_type"], n_conf["type"])]),
                            ["t", "toutes", "confirmees"],
                            ["Type de structure", "Toutes les structures", "Confirmées par une source officielle"],
                            {"toutes": lambda v: nombre(int(v)), "confirmees": lambda v: nombre(int(v))})

        def ecart(r):
            # libellé entier, public compris, entre guillemets : « d'un hôpitaux de jour » et deux lignes semblables
            # pour les adultes et pour les enfants (relecture du 17 novembre 2026)
            quoi = f"« {minuscule(r.libelle_type)} »"
            if r.mesure.startswith("Part"):
                return (f"la part des habitants à plus de 20 km de la structure la plus proche du type {quoi} "
                        f"({pct(r.toutes)} avec toutes les structures, {pct(r.confirmees)} avec les seules confirmées)")
            if r.mesure.startswith("Classement"):
                objet = "le nombre de structures" if "structures pour" in r.mesure else "la distance aux structures"
                return (f"le classement des départements selon {objet} du type {quoi} (corrélation de rang de "
                        f"{nombre(r.confirmees, 2)} entre les deux versions)")
            # valeurs des deux versions, comme les autres puces (relecture du 17 novembre 2026)
            if r.mesure.startswith("Distance"):
                return (f"la distance médiane des habitants à la structure la plus proche du type {quoi} "
                        f"({nombre(r.toutes, 1)} km avec toutes les structures, {nombre(r.confirmees, 1)} km avec les "
                        f"seules confirmées)")
            if "concentration" in r.mesure:
                return (f"l'éloignement selon le niveau de vie pour le type {quoi} (indice de concentration de "
                        f"{nombre(r.toutes, 2)} avec toutes les structures, {nombre(r.confirmees, 2)} avec les seules "
                        f"confirmées)")
            return (f"{r.mesure.split(',')[0].lower()} pour le type {quoi} ({nombre(r.toutes, 2)} avec toutes les "
                    f"structures, {nombre(r.confirmees, 2)} avec les seules confirmées)")
        if diff.empty:
            L_ += ["Ces résultats tiennent avec les seules structures confirmées par une source officielle indépendante "
                   "de FINESS et du ROR (sans les examens à la main non sourcés), les conclusions ne changent pas.", "",
                   tab_conf, ""]
        else:
            L_ += [f"Avec les seules structures confirmées par une source officielle indépendante de FINESS et du ROR "
                   f"(sans les examens à la main non sourcés), "
                   f"{nombre(len(sb) - len(diff))} résultats sur {nombre(len(sb))} gardent la même conclusion.", "",
                   tab_conf, "",
                   f"{'Le résultat qui change, à lire avec prudence' if len(diff) == 1 else 'Les résultats qui changent, à lire avec prudence'}.",
                   ""] + [f"- {ecart(r)[0].upper()}{ecart(r)[1:]}." for r in diff.itertuples()] + [""]
        loin.append("Sensibilité, chaque résultat est recalculé sans les structures inscrites seulement dans FINESS ou le ROR "
                    "et sans celles examinées à la main sans source officielle. Détail dans sensibilite_confirmation.csv.")
    L_ += _comment_lire(
        "Le double éloignement réunit deux constats sur les mêmes habitants, aucun psychiatre ne déclare exercer dans leur "
        "intercommunalité et la structure la plus proche est à plus de 20 km à vol d'oiseau du centre de leur commune. La "
        "charge par CMP rapporte aux CMP déclarés à la SAE les patients suivis seulement en ambulatoire et les psychiatres "
        "salariés que les mêmes établissements déclarent, une seule source pour les deux, sur les seuls établissements "
        "qui déclarent à la fois des CMP et cette file active.",
        limites.A_SAVOIR + "Un psychiatre peut consulter dans une intercommunalité sans y être déclaré, et un CMP peut tenir "
        "des permanences plus près. La file active ambulatoire de la SAE ne compte que les patients qui n'ont eu dans "
        "l'année aucune prise en charge à temps complet (hospitalisation, accueil familial, appartement, postcure, "
        "centre de crise) ni à temps partiel (hôpital de jour ou de nuit, atelier thérapeutique) ; elle compte aussi ceux vus hors CMP (CATTP, "
        "consultations, liaison), et la SAE range les CMP d'un établissement dans le département de son activité. Ces "
        "repères ne disent ni le délai d'attente ni le besoin." + _sans_cmp(L, C.ref.deps.set_index("code")["nom"]),
        "Détail dans double_eloignement.csv et charge_cmp_sae.csv.")
    if loin:
        L_ += _plus_loin(loin)
    return L_


def _sans_cmp(L, noms) -> str:
    """Départements où aucun CMP pour adultes n'est inscrit dans FINESS ni dans le ROR (Mayotte le 15 octobre 2026)."""
    x = L.get("lieux")
    if not isinstance(x, pd.DataFrame) or "dep" not in x:
        return ""
    tous = set(x["dep"].dropna())
    avec = set(x.loc[x["type"] == "lieu_cmp_adultes", "dep"].dropna())
    manque = sorted(tous - avec)
    if not manque:
        return ""
    return (" Aucun CMP pour adultes n'est inscrit dans FINESS ni dans le ROR pour " + ", ".join(
        noms.get(d, d) for d in manque) + ", où les consultations de psychiatrie de l'hôpital sont "
        "comptées à part, d'où une part d'habitants éloignés qui n'y signifie pas l'absence de soins.")


EXERCICE_COURTS = {"lieu_cmp": "CMP", "lieu_cattp": "CATTP", "lieu_cmpp": "CMPP", "lieu_camsp": "CAMSP",
                    "lieu_csapa": "CSAPA", "lieu_caarud": "CAARUD", "ensemble": "Au moins une de ces structures"}


def tableau_exercice(E, niveau: str, code: str, lab: dict) -> list:
    """Personnes de chaque profession qui déclarent exercer dans une structure de santé mentale à numéro FINESS propre
    (lieux.exercice_structures), une colonne par type, pour la France ou un territoire. Rien si le territoire n'en a pas."""
    if not isinstance(E, pd.DataFrame) or E.empty:
        return []
    e = E[(E["niveau"] == niveau) & (E["code"] == code)]
    if e.empty:
        return []
    t = e.pivot_table(index="prof", columns="type", values="personnes", aggfunc="sum", fill_value=0)
    types = [k for k in config.LIEUX_EXERCICE_TYPES if k in t.columns] + ["ensemble"]
    profs = [p for p in config.LIEUX_EXERCICE_PROFESSIONS if p in t.index and t.loc[p, "ensemble"] > 0]
    if not profs:
        return []
    t = t.reindex(index=profs, columns=types, fill_value=0).reset_index()
    t["libelle"] = t["prof"].map(lambda p: lab.get(p, p))
    return ["Professionnels qui déclarent exercer dans une structure de santé mentale enregistrée sous son propre numéro "
            "FINESS, en personnes distinctes. Une personne qui exerce dans deux types de structures compte dans chacun, "
            "et une seule fois dans la dernière colonne. Beaucoup de soignants des CMP et des CATTP déclarent leur "
            "hôpital de rattachement plutôt que la structure, ces nombres sont donc des minimums. Les hôpitaux de jour "
            "et l'hospitalisation, qui partagent le numéro FINESS de leur hôpital, ne sont pas comptés ici.", "",
            _tableau(t, ["libelle"] + types, ["Profession"] + [EXERCICE_COURTS[k] for k in types],
                     {k: (lambda v: "aucun" if v == 0 else nombre(v)) for k in types}), "",
            "Détail par territoire dans exercice_structures.csv.", ""]


def _phrase_cmpp_camsp(x) -> str:
    """CMPP et CAMSP comptés en sites d'accueil, avec les structures principales (décision du 16 octobre
    2026, une antenne n'est pas une structure de plus)."""
    from . import lieux as lieux_mod
    parts = []
    for tid, sigle in (("lieu_cmpp", "CMPP"), ("lieu_camsp", "CAMSP")):
        g = x[x["type"] == tid]
        if g.empty:
            continue
        s = f"{nombre(len(g))} sites de {sigle}"
        if "role_structure" in g and g["role_structure"].notna().any():
            s += f", dont {nombre(int((g['role_structure'] == 'structure').sum()))} structures principales"
        parts.append(s)
    out = (" On compte aussi " + " et ".join(parts) + ", les autres étant des antennes ou des sites "
           "rattachés.") if parts else ""
    c = lieux_mod.comptes_csapa(x)
    if c:
        n_ofdt, an, _src, _url = config.OFDT_CSAPA
        out += (f" En addictologie, {nombre(c['lieux'])} lieux de CSAPA correspondent à {nombre(c['etablissements'])} "
                f"établissements de FINESS, et à {nombre(c['principaux'])} en retirant ceux que leur nom désigne comme "
                f"antenne, permanence ou consultation jeunes consommateurs, à rapprocher des {nombre(n_ofdt)} CSAPA du "
                f"[bilan RECAP {an} de l'OFDT]({_url}), dont le mode de compte n'est pas publié.")
    hop = x[x["type"] == "lieu_addicto_hosp"]
    if "role_structure" in hop and (hop["role_structure"] == "equipe").any():
        out += (f" Parmi les {nombre(len(hop))} unités d'addictologie à l'hôpital, "
                f"{nombre(int((hop['role_structure'] == 'equipe').sum()))} sont des équipes de liaison, sans lieu "
                f"propre, qui n'entrent pas dans les distances.")
    return out


def _phrase_confirmation(L):
    """Confirmation des CMP par la certification HAS, Sirene et les vérifications (pour aller plus loin)."""
    x = L.get("lieux")
    if not isinstance(x, pd.DataFrame) or "confirmation" not in x:
        return []
    if not x.loc[x["type"] == "lieu_cmp", "confirmation"].notna().any():
        return []
    out = ["Les classes de confirmation du tableau des structures réunissent plusieurs sources. Le détail par source "
           "(établissement, autre source publique, Haute Autorité de santé, Sirene, site principal, vérification à la "
           "main) est donné dans la page « Méthode, données et limites » et dans la colonne confirmation de "
           "lieux_soins.csv. Les établissements Sirene sans structure correspondante sont dans "
           "sirene_sans_correspondant.csv."]
    return out


def _phrase_relecture(L):
    """Relecture de FINESS et du ROR, chaque correction avec le nombre de structures concernées (même tableau que la
    page méthode et relecture_structures.csv)."""
    r = L.get("relecture")
    if not isinstance(r, pd.DataFrame) or r.empty:
        return []
    return ["Relecture des deux bases, chaque correction est appliquée par une règle, la même pour toute la France. "
            "Détail dans relecture_structures.csv.", "",
            _tableau(r, ["base", "constat", "nombre", "traitement"], ["Base", "Ce qui est relevé", "Structures", "Traitement"],
                     {"nombre": nombre})]


def _phrase_sae(L, famille):
    """Confrontation des CMP à la SAE, pour le volet « Pour aller plus loin » de la santé mentale."""
    cs = L.get("concordance_sae")
    if famille != SM or not isinstance(cs, pd.DataFrame) or cs.empty:
        return []
    fr = cs[cs["niveau"] == "fr"].iloc[0]
    d = cs[(cs["niveau"] == "dep") & cs["ecart_relatif"].notna()]
    r = cs[(cs["niveau"] == "reg") & cs["ecart_relatif"].notna()]
    return [f"Les CMP recensés ici sont confrontés à ceux que les établissements déclarent à la SAE de la DREES, "
            f"{nombre(fr['cmp'])} ici contre {nombre(fr['sae_cmp'])} à la SAE ({nombre(fr['sae_adultes'])} en psychiatrie "
            f"générale, {nombre(fr['sae_enfants'])} en psychiatrie infanto-juvénile). La SAE range tous les CMP d'un "
            f"établissement dans le département de son activité, l'écart est donc plus parlant par région, où "
            f"{nombre((r['ecart_relatif'].abs() <= .2).sum())} régions sur {nombre(len(r))} sont à 20 % près (et "
            f"{nombre((d['ecart_relatif'].abs() <= .2).sum())} départements sur {nombre(len(d))}). Détail dans "
            f"concordance_cmp_sae.csv et sur la page « Méthode, données et limites »."]


def _eloignement(C, L, famille):
    """Inégalités de distance aux structures de soins, selon le niveau de vie (escalier et indice de concentration) et selon
    le type de territoire (classes de densité), phrases descriptives, figure, tableau et lecture."""
    from .lieux_profil import types_eloignement
    es, dfr = L.get("escalier"), (L.get("distances") or {}).get("fr")
    tid = types_eloignement()["sm" if famille == SM else "sante"][0]
    if not isinstance(es, pd.DataFrame) or not isinstance(dfr, pd.DataFrame):
        return []
    t = es[es["type"] == tid].set_index("decile")
    if len(t) < 10:
        return []
    quoi = "un CMP pour adultes" if famille == SM else "un service d'urgences"
    f1 = lambda v: nombre(v, 1)  # noqa: E731
    f2 = lambda v: nombre(v, 2)  # noqa: E731
    bas, haut = t.loc[1], t.loc[10]
    ext = t["distance_mediane_km"]
    tete = (f"La moitié des habitants du dixième de la population le plus modeste vit à moins de "
            f"{f1(bas['distance_mediane_km'])} km d'{quoi}, contre {f1(haut['distance_mediane_km'])} km pour le dixième le "
            f"plus aisé. Selon les dixièmes, cette distance médiane va de {f1(ext.min())} à {f1(ext.max())} km, et la part "
            f"des habitants à plus de 20 km va de {pct(t['part_plus_20_km'].min())} à {pct(t['part_plus_20_km'].max())}.")
    ig = L.get("inegalites") or {}
    co, cl, te = ig.get("concentration"), ig.get("classes"), ig.get("tests")
    loin = []
    if isinstance(co, pd.DataFrame) and tid in set(co["type"]):
        r = co.set_index("type").loc[tid]
        b3 = lambda v: nombre(v, 3) if abs(v) < .005 else f2(v)  # noqa: E731
        fourchette = f"intervalle de confiance à 95 % de {b3(r['ic95_bas'])} à {b3(r['ic95_haut'])}"
        if r["ic95_bas"] <= 0 <= r["ic95_haut"]:
            tete += (f" L'indice de concentration de cet éloignement selon le niveau de vie vaut {f2(r['indice_concentration'])} "
                     f"({fourchette}), sans lien net avec le niveau de vie.")
        else:
            sens = "modestes" if r["indice_concentration"] < 0 else "aisés"
            un_peu = "un peu " if abs(r["indice_concentration"]) < .15 else ""
            tete += (f" L'éloignement pèse {un_peu}davantage sur les territoires {sens}, avec un indice de concentration de "
                     f"{f2(r['indice_concentration'])} ({fourchette}).")
        loin.append("L'indice de concentration porte sur les habitants-kilomètres (population de chaque commune fois sa "
                    "distance à la structure la plus proche), intercommunalités classées de la plus modeste à la plus aisée. Il "
                    "vaut 0 quand l'éloignement suit la population, il est négatif quand il pèse surtout sur les "
                    f"territoires modestes. Fourchette à 95 % par {config.BOOTSTRAP} tirages des intercommunalités. "
                    "Valeurs pour chaque type dans concentration_distance_lieux.csv.")
    L_ = ["### Distance aux structures de soins selon le niveau de vie et le type de territoire", "", tete, ""]
    L_ += graphique("eloignement_" + ("sm" if famille == SM else "sante"))
    if isinstance(cl, pd.DataFrame) and tid in set(cl["type"]):
        c = cl[cl["type"] == tid]
        cmin, cmax = c.loc[c["distance_mediane_km"].idxmin()], c.loc[c["distance_mediane_km"].idxmax()]
        L_ += [f"Selon le type de territoire, la distance médiane d'{quoi} va de {f1(cmin['distance_mediane_km'])} km "
               f"({cmin['classe'].split(' (')[0].lower()}) à {f1(cmax['distance_mediane_km'])} km "
               f"({cmax['classe'].split(' (')[0].lower()}).", "",
               _tableau(c, ["classe", "population", "distance_mediane_km", "part_plus_20_km"],
                        ["Type de territoire (densité de l'intercommunalité)", "Habitants",
                         "Distance médiane (km)", "Habitants à plus de 20 km"],
                        {"population": nombre, "distance_mediane_km": f1, "part_plus_20_km": pct}), ""]
        if isinstance(te, pd.DataFrame) and tid in set(te["type"]):
            r = te.set_index("type").loc[tid]
            loin.append(f"Écart entre types de territoire, test de Kruskal-Wallis sur les distances médianes des "
                        f"intercommunalités, epsilon carré {f2(r['epsilon2'])} (part des écarts entre intercommunalités "
                        f"qui tient au type de territoire), q-valeur de Benjamini-Hochberg sur l'ensemble des types "
                        f"{'inférieure à 0,001' if r['q_bh'] < .001 else f2(r['q_bh'])}. Détail dans "
                        f"distances_lieux_classes_densite.csv.")
    L_ += _comment_lire(
        "Pour la figure, les intercommunalités sont classées de la plus modeste à la plus aisée selon le niveau de vie "
        "médian de leurs habitants, puis réparties en dix groupes qui réunissent chacun environ un dixième de la "
        "population. Chaque barre donne la distance à vol d'oiseau en deçà de laquelle vit la moitié des habitants du "
        "groupe, depuis le centre de leur commune jusqu'à la structure la plus proche. La distance médiane de l’ensemble des "
        "habitants est tracée en pointillés. Les dixièmes modestes réunissent à la fois des villes et des "
        "campagnes, la distance suit donc surtout le caractère urbain ou rural des territoires, que le tableau montre à "
        "part. Ni la figure ni le tableau ne disent pourquoi. " + _grande_epci(C),
        "Les autres types de structures sont proposés par les boutons au-dessus de la figure. Les intercommunalités sans niveau "
        "de vie publié (Guadeloupe, Martinique, Guyane, Mayotte) sont écartées de la figure. Détail dans "
        "escalier_distance_lieux.csv.")
    if loin:
        L_ += _plus_loin(loin)
    return L_


def _hopital(C: Contexte):
    """Psychiatrie à l'hôpital, d'après la SAE (lits, places, CMP, temps plein de psychiatres et psychologues)."""
    sae = C.externes.get("sae")
    if not sae:
        return []
    t = sae["table"]
    # les indicateurs de la SAE de ce tableau ; les formes de soins et le statut des lits ont leurs sections
    # (_statut_lits, _hors_temps_plein, 12 décembre 2026)
    defs = {d["id"]: d for d in sae["defs"] if d["id"] in {i[0] for i in config.SAE_INDICATEURS}}
    lignes = []
    for iid, d in defs.items():
        fr = t[(t["niveau"] == "FR") & (t["indicateur"] == iid)]
        x = t[(t["niveau"] == "dep") & (t["indicateur"] == iid)]["valeur"].dropna()
        if fr.empty:
            continue
        lignes.append({"id": iid, "libelle": d["libelle"], "unite": d["unite"], "nombre": fr["nombre"].iloc[0],
                       "france": fr["valeur"].iloc[0], "mediane": x.median(), "vmin": x.min(), "vmax": x.max()})
    if not lignes:
        return []
    T = pd.DataFrame(lignes).set_index("id")
    f = lambda v: nombre(v, 1)  # noqa: E731
    tete = []
    if "sae_lits_psy" in T.index:
        tete.append(f"{nombre(T.at['sae_lits_psy', 'nombre'])} lits d'hospitalisation à temps plein")
    if "sae_cmp" in T.index:
        tete.append(f"{nombre(T.at['sae_cmp', 'nombre'])} centres médico-psychologiques")
    if "sae_etp_psychiatres" in T.index:
        tete.append(f"l'équivalent de {nombre(T.at['sae_etp_psychiatres', 'nombre'])} psychiatres salariés à temps plein")
    lx = (getattr(C.agg, "lieux", None) or {}).get("lieux")
    n_cmp = int((lx["type"] == "lieu_cmp").sum()) if isinstance(lx, pd.DataFrame) and "type" in lx else 0
    L = ["### Psychiatrie à l'hôpital", "",
         f"En {sae.get('annee', '')}, les établissements autorisés en psychiatrie déclarent {_liste(tete)}."
         # la SAE réunit psychiatrie générale, infanto-juvénile et pénitentiaire : pédopsychiatres compris (relecture
         # du 17 novembre 2026) ; écart avec les CMP de FINESS et du ROR, qui comptent des lieux et non des unités
         + (f" Le répertoire compte {nombre(C.nat['psychiatre'] + C.nat.get('pedopsychiatre', 0))} psychiatres, "
            f"pédopsychiatres compris, tous modes d'exercice confondus." if C.present("psychiatre") else "")
         + (f" FINESS et le ROR recensent {nombre(n_cmp)} lieux de CMP distincts : la SAE compte des unités de "
            f"secteur, l'écart est expliqué dans la partie sur les structures."
            if "sae_cmp" in T.index and n_cmp else ""), "",
         _tableau(T.reset_index(), ["libelle", "nombre", "france", "unite", "mediane", "vmin", "vmax"],
                  ["Indicateur", "Total en France", "Taux en France", "Unité", "Médiane des départements", "Le plus bas",
                   "Le plus haut"],
                  {"nombre": nombre, "france": f, "mediane": f, "vmin": f, "vmax": f},
                  zero={c: lambda r: _aucun_accorde(r["libelle"]) for c in ("nombre", "france", "mediane", "vmin", "vmax")}),
         ""]
    L += _comment_lire(
        "La SAE décrit les établissements, alors que le répertoire décrit les personnes. Elle compte des équivalents "
        "temps plein, ce qui corrige en partie une limite du répertoire, qui ne dit rien du temps de travail. Les deux "
        "se lisent côte à côte.",
        "Chaque établissement est rattaché au département où il est enregistré, même si certains de ses CMP ou "
        "hôpitaux de jour sont situés dans un département voisin. Un département sans établissement de psychiatrie "
        "affiche zéro, ses habitants étant suivis par un établissement voisin.")
    L += _plus_loin([f"Source, DREES, Statistique annuelle des établissements de santé {sae.get('annee', '')}, bases "
                     "statistiques (données corrigées de la non-réponse), bordereau psychiatrie, total des "
                     "disciplines générale, infanto-juvénile et pénitentiaire. Licence Ouverte. La file active compte "
                     "un patient une fois par établissement, un patient suivi par deux établissements compte deux fois. "
                     "Valeurs par département dans contexte_dep.csv."])
    return L


def _enfance_handicap(C: Contexte, famille):
    """Indicateurs sociaux départementaux de la DREES, protection de l'enfance (santé mentale) et handicap (santé)."""
    isd = C.externes.get("drees_isd")
    if not isd:
        return []
    defs = [d for d in isd["defs"] if d["famille"] == famille]
    t = isd["table"]
    lignes = []
    for d in defs:
        x = t[(t["niveau"] == "dep") & (t["indicateur"] == d["id"])].set_index("code")["valeur"]
        x = x[x.index.isin(C.ref.deps["code"])].dropna()
        if len(x):
            lignes.append({"id": d["id"], "libelle": d["libelle"], "unite": d["unite"], "annee": d.get("annee", ""),
                           "mediane": x.median(), "vmin": x.min(), "vmax": x.max()})
    if not lignes:
        return []
    T = pd.DataFrame(lignes)
    f = lambda v: nombre(v, 1 if abs(v) >= 1 else 2)  # noqa: E731
    r = T.iloc[0]
    if famille == SM:
        titre = "#### Protection de l'enfance"
        # la DREES compte des mesures, pas des jeunes (audit du 16 décembre 2026, D6)
        tete = (f"En {r['annee']}, les mesures d'aide sociale à l'enfance en cours représentent de {f(r['vmin'])} à "
                f"{f(r['vmax'])} pour 100 jeunes de 0 à 20 ans selon les départements, avec une médiane de "
                f"{f(r['mediane'])} ; un même jeune peut faire l'objet de plusieurs mesures.")
        lire = ("Les enfants suivis par l'aide sociale à l'enfance vivent plus souvent des situations qui pèsent sur "
                "leur santé mentale. Ces chiffres décrivent l'activité de protection de l'enfance des départements, "
                "pas un besoin de soins, et dépendent aussi des pratiques de chaque département.")
    else:
        titre = "### Handicap"
        e = T.set_index("id")
        tete = (f"Selon les départements, le nombre de places en établissement pour enfants en situation de handicap "
                f"va de {f(e.at['handicap_places_enfants', 'vmin'])} à {f(e.at['handicap_places_enfants', 'vmax'])} pour "
                f"1 000 jeunes de moins de 20 ans." if "handicap_places_enfants" in e.index else "")
        lire = ("Ces indicateurs décrivent les prestations versées aux personnes en situation de handicap et l'offre "
                "médico-sociale pour les enfants. Ils se lisent à côté de l'offre en orthophonie, psychomotricité et "
                "pédiatrie, dont ces enfants ont souvent besoin.")
    L = [titre, "", tete, "",
         _tableau(T, ["libelle", "unite", "annee", "mediane", "vmin", "vmax"],
                  ["Indicateur", "Unité", "Année", "Médiane des départements", "Le plus bas", "Le plus haut"],
                  {"mediane": f, "vmin": f, "vmax": f}), ""]
    L += _comment_lire(lire)
    L += _plus_loin(["Source, DREES, indicateurs sociaux départementaux, Licence Ouverte. Valeurs par département dans "
                     "contexte_dep.csv. Ces indicateurs ne servent pas au calcul de l'effectif attendu."])
    return L


def _porte(C: Contexte, famille):
    """Qui porte l'offre, par grand secteur et classe de densité (point 9)."""
    po = C.R.get("porte_offre")
    p0 = PRINC[famille]
    if not isinstance(po, pd.DataFrame) or po.empty or p0 not in set(po["prof"]):
        return []
    t = po[po["prof"] == p0].pivot_table(index="groupe", columns="classe", values="part", fill_value=0)
    ordre = [c[2] for c in CLASSES_DENSITE if c[2] in t.columns] + (["Ensemble"] if "Ensemble" in t.columns else [])
    t = t[ordre].sort_values("Ensemble" if "Ensemble" in ordre else ordre[-1], ascending=False)
    lib = config.SECTEURS_GROUPES[0][1]
    phr = ""
    if lib in t.index and len(ordre) >= 2:
        a, b = t.at[lib, ordre[0]], t.at[lib, [o for o in ordre if o != "Ensemble"][-1]]
        phr = (f"Dans les intercommunalités très peu denses, {pct(a)} des lieux d'exercice des {pluriel(C.lab[p0])} sont "
               f"libéraux, contre {pct(b)} dans les intercommunalités denses.")
    L = ["### Qui porte l'offre", "", phr, "",
         "| Secteur | " + " | ".join(ordre) + " |", "|" + "---|" * (len(ordre) + 1)]
    for g, r in t.iterrows():
        L.append(f"| {g} | " + " | ".join(pct(v) for v in r) + " |")
    L.append("")
    L += graphique("porte_" + ("sm" if famille == SM else "sante"))
    L += _comment_lire(
        f"Chaque colonne répartit les {pluriel(C.lab[p0])} d'une classe de territoires selon le secteur où ils "
        "exercent. Une personne qui exerce dans plusieurs secteurs compte dans chacun. Le secteur est celui que le "
        "répertoire attribue à la structure d'exercice.")
    L += _plus_loin(["Secteurs d'activité du RPPS regroupés en grands secteurs (libéral, hôpital public, établissement privé, "
                     "médico-social, centre de santé), par "
                     "intercommunalité, classes de densité de population retenues ici. Détails dans porte_offre.csv."])
    return L


def _statut_lits(C: Contexte):
    """Qui porte l'hospitalisation à temps plein : lits de psychiatrie selon le statut de l'établissement, et part du
    privé à but lucratif par département (maquette validée le 12 décembre 2026, prototypes/sae_2026-12-12/)."""
    from .graphiques import STATUTS_LITS
    sae = C.externes.get("sae")
    st = (sae or {}).get("statut_lits")
    if not isinstance(st, pd.DataFrame) or st.empty:
        return []
    t = sae["table"]
    v = t[(t["niveau"] == "dep") & (t["indicateur"] == config.SAE_PART_PRIVE_LUCRATIF)].set_index("code")["valeur"]
    tot = float(st.to_numpy().sum())
    part = lambda x: f"{nombre(x, 1)} %"  # noqa: E731
    fr = {k: float(st[k].sum()) for k in st.columns}
    an = sae.get("annee", "")
    L = ["### Qui porte l'hospitalisation à temps plein", "",
         f"{part(100 * fr['prive_lucratif'] / tot)} des lits d'hospitalisation à temps plein en psychiatrie sont dans "
         f"des établissements privés à but lucratif. Dans {int((v == 0).sum())} départements"
         + (", Mayotte comprise," if v.get("976") == 0 else ",") + " aucun lit ne l'est ; "
         f"dans {int((v > 50).sum())}, plus de la moitié.", ""]
    L += graphique("statut_lits_sm") + graphique("carte_prive_lucratif_sm")
    L += _comment_lire(
        f"Lits d'hospitalisation à temps plein en psychiatrie déclarés à la statistique annuelle des établissements de "
        f"santé (SAE, {an}), en psychiatrie des adultes, des enfants et adolescents et en milieu pénitentiaire, selon le "
        "statut juridique de l'établissement. Une clinique accueille aussi des patients d'autres départements. Les "
        "cliniques privées n'ont en général ni secteur ni centre médico-psychologique : la part dit qui porte "
        "l'hospitalisation, pas l'offre de soins dans son ensemble. La carte donne un niveau, pas un écart.")
    lignes = pd.DataFrame([{"statut": lab, "lits": fr[k], "part": 100 * fr[k] / tot}
                           for k, lab, _c in STATUTS_LITS])
    L += [_tableau(lignes, ["statut", "lits", "part"], ["Statut de l'établissement", "Lits à temps plein", "Part"],
                   {"lits": nombre, "part": part}), ""]
    L += _plus_loin([f"Source, DREES, Statistique annuelle des établissements de santé {an}, bordereau psychiatrie, "
                     "lits d'hospitalisation à temps plein des lignes « total », statut juridique "
                     "du fichier d'identification (public, privé à but lucratif, privé à but non lucratif). Licence "
                     "Ouverte. Valeurs par département dans psychiatrie_hopital.csv (indicateur "
                     f"{config.SAE_PART_PRIVE_LUCRATIF})."])
    return L


def note_had(an, present: bool) -> str:
    """Note sur l'hospitalisation à domicile en psychiatrie, sortie du bordereau de la SAE à partir de 2024."""
    if present:
        return (f"À partir de la statistique de 2024, l'hospitalisation à domicile n'a plus de colonne dans ce "
                f"bordereau : sa ligne s'arrêtera à {an}.")
    return ("L'hospitalisation à domicile en psychiatrie n'est plus dans ce bordereau depuis la statistique de 2024, "
            "d'après le guide de remplissage de la DREES : elle n'est pas montrée ici.")


def _hors_temps_plein(C: Contexte):
    """Soins de psychiatrie hors de l'hospitalisation à temps plein, France entière (maquette validée le
    12 décembre 2026) : lits d'accueil, places et actes selon le lieu, tableau posé comme une figure."""
    from .graphiques import lignes_formes
    sae = C.externes.get("sae")
    L0 = {r["id"]: r for r in lignes_formes(sae)}
    if not L0:
        return []
    an = sae.get("annee", "")
    cmp_, had, ex = L0.get("sae_actes_cmp"), L0.get("sae_had_psy"), next(iter(L0.values()))
    tete = []
    if cmp_:
        tete.append(f"{nombre(cmp_['france'] / 1e6, 1)} millions d'actes de psychiatrie sont déclarés en centre "
                    f"médico-psychologique, dans {cmp_['declarent']} départements sur {cmp_['sur']}")
    if had:
        tete.append(f"l'hospitalisation à domicile ne l'est que dans {had['declarent']}")
    L = ["### Soins hors de l'hospitalisation à temps plein", "",
         f"En {an}, " + " ; ".join(tete) + ".", ""]
    L += graphique("formes_sm")
    q1, q3 = nombre(ex["q1"], 1), nombre(ex["q3"], 1)
    L += _comment_lire(
        f"Lits, places et actes déclarés par les établissements à la statistique annuelle des établissements de santé "
        f"(SAE, {an}), en psychiatrie des adultes et des enfants et adolescents, rapportés aux habitants du département "
        f"de l'établissement. « La moitié entre {q1} et {q3} » : parmi les départements qui en déclarent, un quart est "
        f"sous {q1} et un quart au-dessus de {q3}. Un département qui n'en déclare pas peut offrir ces soins sous une "
        "autre forme. Un acte n'est pas un patient, et les formes ne s'additionnent pas.")
    L += _plus_loin([f"Source, DREES, Statistique annuelle des établissements de santé {an}, bordereau psychiatrie, "
                     "lignes de la psychiatrie générale et de la psychiatrie de l'enfant et de l'adolescent ; libellés "
                     "et unités du guide de remplissage de la DREES. Licence Ouverte. Les actes « à domicile » "
                     "comprennent les institutions qui en tiennent lieu, appartements protégés et familles d'accueil non "
                     "sanitaires compris. Les actes aux urgences sont comptés avec la liaison dans les services de soins "
                     "somatiques. Les actes de la ligne du milieu pénitentiaire, faits en détention, sont écartés. Les "
                     "quartiles sont calculés sans Mayotte. " + note_had(an, bool(had)) + " Valeurs par "
                     "département dans psychiatrie_hopital.csv, un indicateur par forme de soins."])
    return L


def _exercice(C: Contexte, famille):
    """Exercice sur plusieurs communes (point 10) et féminisation (point 11)."""
    ms, fe = C.agg.multisites, C.agg.feminisation
    if ms is None:
        return []
    profs = [p for p in PRINCIPALES[famille] if p in set(ms["prof"])]
    t = ms.set_index("prof").reindex(profs).reset_index()
    t["libelle"] = t["prof"].map(C.lab)
    if fe is not None:
        f = fe[(fe["niveau"] == "FR") & (fe["mode"] == "all")].set_index("prof")["part_femmes"]
        t["femmes"] = t["prof"].map(f)
    r = t.iloc[0]
    L = ["### Exercice sur plusieurs communes et part des femmes", "",
         f"{pct(r['part_plusieurs_communes']).capitalize()} des {pluriel(r['libelle'])} déclarent exercer dans au "
         f"moins deux communes, et {pct(r['part_plusieurs_epci'])} dans au moins deux intercommunalités."
         + (f" La part des femmes est de {pct(r['femmes'])}." if "femmes" in t and pd.notna(r.get("femmes")) else ""), "",
         _tableau(t, ["libelle", "personnes", "part_plusieurs_communes", "part_plusieurs_epci"]
                  + (["femmes"] if "femmes" in t else []),
                  ["Profession", "Personnes comptées dans les densités", "Dans deux communes ou plus",
                   "Dans deux intercommunalités ou plus"] + (["Part de femmes"] if "femmes" in t else []),
                  {"personnes": nombre, "part_plusieurs_communes": pct, "part_plusieurs_epci": pct, "femmes": pct}), ""]
    ex = []
    if fe is not None:
        d = fe[(fe["niveau"] == "dep") & (fe["mode"] == "all") & (fe["prof"] == PRINC[famille]) & (fe["personnes"] >= 30)]
        if len(d):
            ex.append(f"Selon les départements, la part de femmes parmi les {pluriel(C.lab[PRINC[famille]])} va de "
                      f"{pct(d['part_femmes'].min())} à {pct(d['part_femmes'].max())}.")
    L += _comment_lire(
        "Un professionnel qui exerce dans plusieurs communes compte dans chacune. Cela peut augmenter la densité "
        "apparente des territoires où il ne passe qu'une partie de son temps, car le répertoire ne dit rien du "
        "temps de travail.",
        "La part de femmes repose sur la civilité déclarée au répertoire (Madame ou Monsieur), seule information "
        "disponible.", *ex)
    lp = C.agg.liens
    if lp is not None and len(lp):
        top = lp[lp["prof"] == PRINC[famille]].head(5)
        if len(top):
            L += _plus_loin(["Liens les plus fréquents entre intercommunalités (personnes déclarant exercer dans les "
                             "deux), " + ", ".join(f"{C.nom_epci.get(a, a)} et {C.nom_epci.get(b, b)} ({n} personnes)"
                                                   for a, b, n in zip(top['epci_a'], top['epci_b'], top['n']))
                             + f". Tous les liens d'au moins {config.SECRET_MIN} personnes sont dans "
                             "liens_entre_intercommunalites.csv. Féminisation par département et par mode dans "
                             "feminisation.csv."])
    return L


def _vulnerabilite(C: Contexte, ctxlab):
    """Vulnérabilité psychosociale des territoires et offre de santé mentale (chantier 5)."""
    cc = C.R.get("correlations_contexte")
    ids = [c[0] for c in config.CONTEXTE_VULNERABILITE]
    if not isinstance(cc, pd.DataFrame) or not cc["variable"].isin(ids).any():
        return []
    f = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & cc["variable"].isin(ids)
           & cc["prof"].isin(["psychologue", "psychiatre"])]
    piv = f.pivot_table(index="variable", columns="prof", values=["rho_spearman", "rho_partiel_densite", "ic95_bas_partiel",
                                                                  "ic95_haut_partiel"])
    lignes = []
    for v in ids:
        if v not in piv.index:
            continue
        lignes.append({"var": ctxlab.get(v, v),
                       **{f"{m}_{p}": piv.at[v, (m, p)] if (m, p) in piv.columns else np.nan
                          for m in ["rho_spearman", "rho_partiel_densite", "ic95_bas_partiel", "ic95_haut_partiel"]
                          for p in ["psychologue", "psychiatre"]}})
    if not lignes:
        return []
    T = pd.DataFrame(lignes)
    k = T["rho_partiel_densite_psychologue"].abs().idxmax()
    r = T.loc[k]
    L = ["### Vulnérabilité psychosociale et offre de santé mentale", "",
         phrase_correlation(r["rho_partiel_densite_psychologue"], r["var"], "Psychologue",
                            (r["ic95_bas_partiel_psychologue"], r["ic95_haut_partiel_psychologue"])).replace(
             "Les territoires où", "À densité de population égale, les territoires où"), "",
         _tableau(T, ["var", "rho_spearman_psychologue", "rho_partiel_densite_psychologue", "rho_spearman_psychiatre",
                      "rho_partiel_densite_psychiatre"],
                  ["Indicateur", "Psychologues, tous territoires", "Psychologues, à densité égale",
                   "Psychiatres, tous territoires", "Psychiatres, à densité égale"],
                  {c: (lambda v: nombre(v, 2)) for c in ["rho_spearman_psychologue", "rho_partiel_densite_psychologue",
                                                          "rho_spearman_psychiatre", "rho_partiel_densite_psychiatre"]}), ""]
    L += _comment_lire(
        "Ces indicateurs décrivent des conditions de vie connues pour peser sur la santé mentale (emploi, revenus, "
        "diplôme, logement, isolement). Ils ne mesurent pas le besoin de soins, et ils ne sont pas utilisés pour "
        "calculer l'effectif attendu. Le tableau donne la corrélation de rang entre chaque indicateur et la densité de "
        "professionnels, entre intercommunalités, avant et après retrait de l'effet ville. Un lien négatif signifie "
        "que les territoires les plus exposés sont plutôt moins dotés.")
    L += _plus_loin(["Indicateurs du dossier complet de l'INSEE (recensement 2023, salaires 2024, revenus 2023), "
                     "détaillés dans le glossaire. La part des minima sociaux n'est publiée que par département et "
                     "par région, elle n'apparaît donc pas dans ce tableau par intercommunalité mais dans les "
                     "croisements départementaux. Corrélations complètes, avec intervalles de confiance, dans "
                     "correlations_contexte.csv."])
    return L


def _outre_mer(C: Contexte):
    """Point 19, départements d'outre-mer comparés à l'Hexagone."""
    om = C.R.get("outre_mer")
    if not isinstance(om, pd.DataFrame) or om.empty:
        return []
    noms = C.ref.deps.set_index("code")["nom"]
    deps = [c for c in om.columns if c in config.DEPS_DROM]
    t = om.copy()
    t["libelle"] = t["prof"].map(C.lab)
    r = t.set_index("prof").loc["psychiatre"] if "psychiatre" in set(t["prof"]) else t.iloc[0]
    bas = [d for d in deps if pd.notna(r[d]) and r[d] < r["hexagone"] * .5]
    L = ["### Outre-mer", "",
         f"Pour les psychiatres, {len(bas)} départements d'outre-mer sur {len(deps)} ont une densité inférieure à la "
         f"moitié de celle de l'Hexagone ({C.dens_txt('psychiatre', r['hexagone'])} {C.unite('psychiatre')})." if len(deps) else "", "",
         "| Profession | Hexagone | " + " | ".join(noms.get(d, d) for d in deps) + " |",
         "|" + "---|" * (len(deps) + 2)]
    for _, x in t.iterrows():
        # chaque profession dans son unité, pour 100 000 habitants pour une profession rare (règle des fiches)
        L.append(f"| {C.lib_u(x['prof'], x['libelle'])} | " + " | ".join(
            ("aucun" if x[c] == 0 else C.dens_txt(x['prof'], x[c])) if pd.notna(x[c]) else "" for c in ["hexagone"] + deps) + " |")
    L.append("")
    L += _comment_lire("Professionnels pour 10 000 habitants, pour 100 000 pour les professions rares. Les départements d'outre-mer pèsent peu dans les moyennes "
                       "nationales, ce tableau les montre à part. À Mayotte, la population de référence et plusieurs "
                       "sources (recensement, Assurance Maladie) sont moins complètes, les chiffres y sont plus fragiles.")
    return L


def _chercheurs(C: Contexte):
    """Analyses complémentaires pour les chercheurs (points 7, 8, 12, 17 et 20)."""
    L = ["## Pour aller plus loin, analyses pour les chercheurs", "",
         "Cette partie s'adresse aux lecteurs qui veulent vérifier la solidité des résultats. Chaque section garde "
         "le même format, un constat, un tableau, une explication.", ""]
    L += rapport_bases.profil_egal(C) + _moran(C)
    th = C.R.get("decomposition_theil")
    if isinstance(th, pd.DataFrame) and not th.empty:
        t = th.pivot_table(index="prof", columns="groupes", values="part_entre").reset_index()
        t["libelle"] = t["prof"].map(C.lab)
        cols = [c for c in ["départements", "classes de densité"] if c in t]
        r = t.set_index("prof").loc["psychologue"] if "psychologue" in set(t["prof"]) else t.iloc[0]
        L += ["### D'où viennent les inégalités entre intercommunalités", "",
              f"Pour les psychologues, {pct(r['départements'])} de l'inégalité de répartition entre intercommunalités "
              f"tient aux écarts entre départements, le reste aux écarts à l'intérieur des départements." if "départements" in t else "",
              "", _tableau(t, ["libelle"] + cols, ["Profession"] + [f"Part entre {c}" for c in cols],
                           {c: pct for c in cols}), ""]
        L += _comment_lire("L'indice de Theil mesure l'inégalité de répartition et se décompose exactement en deux parts. "
                           "Une part faible entre départements signifie que les écarts se jouent surtout à l'intérieur de "
                           "chaque département, donc à une échelle plus fine que celle des politiques départementales.")
    su = C.R.get("substitution")
    if isinstance(su, pd.DataFrame) and not su.empty:
        t = su.copy()
        t["paire"] = t["prof_a"].map(C.lab) + " et " + t["prof_b"].map(C.lab).str.lower()
        # même seuil d'intensité que la règle du site, et une fourchette qui exclut zéro (1 259 intercommunalités)
        pos = (t["rho_partiel_densite"] >= regle_lien.SEUIL_RHO) & (t["ic95_bas_partiel"] > 0)
        neg = (t["rho_partiel_densite"] <= -regle_lien.SEUIL_RHO) & (t["ic95_haut_partiel"] < 0)
        t["lecture"] = np.where(pos, "plutôt ensemble",
                                np.where(neg, "plutôt l'une sans l'autre", "pas de lien au-delà du seuil retenu"))
        ens, sub = int(pos.sum()), int(neg.sum())
        L += ["### Professions présentes ensemble ou l'une à la place de l'autre", "",
              f"À densité de population égale, {ens} paires de professions sur {len(t)} sont plutôt présentes ensemble. "
              + ("Aucune n'apparaît comme le substitut de l'autre." if sub == 0 else
                 f"{sub} apparaissent plutôt l'une sans l'autre."), "",
              _tableau(t, ["paire", "rho", "rho_partiel_densite", "lecture"],
                       ["Professions", "rho, tous territoires", "rho, à densité de population égale", "Lecture"],
                       {"rho": lambda v: nombre(v, 2), "rho_partiel_densite": lambda v: nombre(v, 2)}), ""]
        L += _comment_lire("Un lien positif signifie que les territoires bien dotés en l'une sont aussi bien dotés en "
                           "l'autre (cumul). Un lien négatif signifierait que l'une est plus présente là où l'autre l'est moins "
                           "(substitution apparente), sans dire que l'une remplace l'autre. Le calcul à densité de population égale retire l'effet ville. "
                           f"Un lien est retenu à partir de {nombre(regle_lien.SEUIL_RHO, 1)} en valeur absolue, comme sur tout le site. Sur "
                           "1 259 intercommunalités, une corrélation de cette force passe toujours la correction de "
                           "Benjamini-Hochberg des tests multiples.")
    ro, vn = C.R.get("robustesse_gini"), C.R.get("variance_niveaux")
    if isinstance(ro, pd.DataFrame) and not ro.empty:
        t = ro.copy()
        t["libelle"] = t["prof"].map(C.lab)
        t["ic"] = t.apply(lambda r: f"de {nombre(r['ic95_bas'], 2)} à {nombre(r['ic95_haut'], 2)}", axis=1)
        if isinstance(vn, pd.DataFrame) and not vn.empty:
            t["entre_dep"] = t["prof"].map(vn.set_index("prof")["part_entre_departements"])
        L += ["### Solidité des indices d'inégalité et effet de l'échelle", "",
              "L'inégalité mesurée dépend de l'échelle choisie. Elle est toujours plus forte entre communes, où beaucoup "
              "de petites communes n'ont aucun professionnel, et plus faible entre régions.", "",
              _tableau(t, ["libelle", "gini_com", "gini_epci", "ic", "gini_dep", "gini_reg"]
                       + (["entre_dep"] if "entre_dep" in t else []),
                       ["Profession", "Gini, communes", "Gini, intercommunalités", "Fourchette (95 %)", "Gini, départements",
                        "Gini, régions"] + (["Variation entre départements"] if "entre_dep" in t else []),
                       {c: (lambda v: nombre(v, 2)) for c in ["gini_com", "gini_epci", "gini_dep", "gini_reg"]}
                       | {"entre_dep": pct}), ""]
        L += _comment_lire("La fourchette est obtenue en refaisant le calcul sur des tirages au hasard parmi les "
                           "intercommunalités. La dernière colonne donne la part de la variation de densité entre "
                           "intercommunalités qui s'explique par le département où elles se trouvent, une approche "
                           "simple des modèles à plusieurs niveaux.")
    mr = C.R.get("moran_residus")
    if isinstance(mr, pd.DataFrame) and not mr.empty:
        t = mr.assign(libelle=lambda d: d["prof"].map(C.lab))
        L += ["### Structure spatiale non expliquée par les modèles", "",
              f"Après prise en compte du profil des habitants, les écarts à l'attendu restent nettement semblables entre "
              f"voisins (indice de Moran au-dessus de 0,1, p sous 0,05) pour "
              f"{int(((t['moran_residus'] > .1) & (t['p_permutation'] < .05)).sum())} professions sur {len(t)}"
              + (f", et faiblement (p sous 0,05, indice de 0,1 ou moins) pour "
                 f"{int(((t['moran_residus'] <= .1) & (t['p_permutation'] < .05)).sum())} autres"
                 if ((t['moran_residus'] <= .1) & (t['p_permutation'] < .05)).any() else "") + ".", "",
              _tableau(t, ["libelle", "moran_residus", "p_permutation"], ["Profession", "Indice de Moran des écarts", "p"],
                       {"moran_residus": lambda v: nombre(v + 0.0, 2).replace("-0,00", "0,00"),
                        "p_permutation": lambda v: nombre(v, 3)}), ""]
        L += _comment_lire("Un indice nettement positif signifie que des facteurs géographiques non pris en compte par "
                           "le modèle jouent encore. Les incertitudes des modèles sont alors sous-estimées, et un modèle "
                           "qui intègre explicitement le voisinage (modèle spatial autorégressif) serait la suite "
                           "logique.")
    return L if len(L) > 4 else []


def _quadrants(C: Contexte, ctxlab):
    """Offre face aux indicateurs de santé mentale, par département."""
    qd = C.R.get("quadrants")
    if not isinstance(qd, pd.DataFrame) or qd.empty:
        return []
    noms = C.ref.deps.set_index("code")["nom"]
    var = "suicides" if "suicides" in set(qd["variable"]) else qd["variable"].iloc[0]
    L = ["#### Offre face aux indicateurs de santé mentale", ""]
    phrases, tableaux = [], []
    for p in ["psychiatre", "psychologue"]:
        x = qd[(qd["prof"] == p) & (qd["variable"] == var)].dropna(subset=["quadrant"])
        if x.empty:
            continue
        crit = x[x["quadrant"] == "besoin+offre-"].sort_values("valeur", ascending=False)
        if not phrases:
            phrases.append(f"{len(crit)} départements, où vivent {nombre(crit['population'].sum())} habitants, cumulent "
                           + rapport_bases.NOMS_RESULTATS.get(var, f"un indicateur « {ctxlab.get(var, var).lower()} »").replace("le taux", "un taux", 1)
                           + f" au-dessus de la médiane et une densité de "
                           f"{pluriel(C.lab[p])} au-dessous de la médiane.")
        else:
            phrases.append(f"Pour les {pluriel(C.lab[p])}, c'est le cas de {len(crit)} départements, où vivent "
                           f"{nombre(crit['population'].sum())} habitants.")
        crit = crit.assign(nom=crit["code"].map(noms)).sort_values("nom")
        tableaux += ["<details>", f"<summary>{pluriel(C.lab[p]).capitalize()}, liste des {len(crit)} départements, "
                     f"par ordre alphabétique</summary>", "",
                     _tableau(crit, ["nom", "valeur", "densite"],
                              ["Département", ctxlab.get(var, var), f"{pluriel(C.lab[p]).capitalize()} {C.unite(p)}"],
                              {"valeur": lambda v: nombre(v, 1), "densite": lambda v, p=p: C.dens_txt(p, v)}), "", "</details>", ""]
    if not phrases:
        return []
    autres = sorted(set(qd["variable"]) - {var})
    L += [" ".join(phrases), ""] + graphique("quadrants_sm") + tableaux
    L += _comment_lire(
        "Chaque département est situé selon deux critères, sa densité de professionnels et un indicateur de santé mentale, "
        "chacun comparé à sa médiane (la valeur qui partage les départements en deux moitiés). On obtient quatre "
        "groupes. Les listes repliées donnent, par ordre alphabétique, les départements au-dessus de la médiane "
        "pour l'indicateur et au-dessous pour la densité.",
        "Cette position par rapport aux médianes ne dit pas que l'offre y est insuffisante au sens d'une norme. Le "
        "suicide est retenu ici parce qu'il dépend peu de l'offre de soins. Sur la figure, un rond ocre marqué « ! » "
        "signale les départements d'Île-de-France, où les suicides sont nettement sous-déclarés.",
        limites.phrase_md(["suicides"]))
    L += _plus_loin([f"Seuils, médianes des départements (Mayotte exclue des indicateurs de l'Assurance Maladie). Le "
                     f"même classement est calculé pour les {len(autres)} autres indicateurs d'état de santé et de recours aux soins "
                     f"et pour les psychiatres qualifiés pour l'enfant et l'adolescent, et pour les médecins généralistes, dans quadrants.csv "
                     f"et quadrants_odbl.csv. Un département proche d'une médiane peut changer de groupe d'une année "
                     f"à l'autre sans changement réel."])
    return L


REF_TUDOR_HART = ("Tudor Hart J. The inverse care law. The Lancet, 1971. "
                  "[doi.org/10.1016/S0140-6736(71)92410-X](https://doi.org/10.1016/S0140-6736(71)92410-X)")
REF_WAGSTAFF = ("Wagstaff A, Paci P, van Doorslaer E. On the measurement of inequalities in health. Social Science & "
                "Medicine, 1991. [doi.org/10.1016/0277-9536(91)90212-U](https://doi.org/10.1016/0277-9536(91)90212-U)")


def _sens_concentration(lo, hi, variable=""):
    # les personnes prises en charge (Assurance Maladie) mesurent le recours aux soins, pas le besoin (relecture du
    # 17 novembre 2026)
    quoi = "le recours mesuré" if str(variable).startswith("pec_") else "l'indicateur"
    if lo > 0:
        return f"plus présents là où {quoi} est élevé"
    if hi < 0:
        return f"plus présents là où {quoi} est faible"
    return f"ni plus ni moins présents selon {quoi}"


def _loi_inverse(C: Contexte, ctxlab):
    """Loi inverse des soins, indice de concentration de l'offre selon un indicateur de santé mentale (départements)."""
    li = C.R.get("loi_inverse")
    if not isinstance(li, pd.DataFrame) or li.empty:
        return []
    t = li.assign(libelle=li["prof"].map(C.lab), besoin=li["variable"].map(lambda v: ctxlab.get(v, v)))
    t["lecture"] = [_sens_concentration(lo, hi, v) for lo, hi, v in zip(t["ic95_bas"], t["ic95_haut"], t["variable"])]
    t["fourchette"] = [f"de {nombre(lo, 2)} à {nombre(hi, 2)}" for lo, hi in zip(t["ic95_bas"], t["ic95_haut"])]
    r = t[(t["prof"] == "psychiatre") & (t["variable"] == "suicides")]
    tete = ""
    if len(r):
        r = r.iloc[0]
        tete = (f"Quand on classe les départements du taux de suicide le plus faible au plus fort, les psychiatres sont "
                f"{r['lecture']} (indice de concentration {nombre(r['indice_concentration'], 2)}, fourchette {r['fourchette']}).")
    L = ["#### L'offre est-elle plus présente là où les indicateurs de santé mentale sont élevés ?", "", tete, "",
         _tableau(t, ["libelle", "besoin", "indice_concentration", "fourchette", "lecture"],
                  ["Profession", "Départements classés selon", "Indice de concentration", "Fourchette (95 %)", "Lecture"],
                  {"indice_concentration": lambda v: nombre(v, 2)}), ""]
    L += _comment_lire(
        "En 1971, le médecin Julian Tudor Hart a décrit une « loi inverse des soins », selon laquelle l'offre de soins "
        "tend à être plus faible là où les besoins sont les plus forts. L'indice de concentration la mesure. Il vaut "
        "0 si les professionnels suivent la population, il est négatif s'ils sont plus présents dans les départements "
        "où l'indicateur est faible, positif dans l'autre cas.",
        "Les personnes prises en charge par l'Assurance Maladie dépendent elles-mêmes de l'offre, un indice positif "
        "avec cet indicateur est donc attendu et ne prouve pas que l'offre répond au besoin. Le suicide en dépend "
        "beaucoup moins. Ces liens portent sur des départements, pas sur des personnes.")
    L += _plus_loin([f"Indice de concentration (méthode de Wagstaff), départements triés selon l'indicateur, "
                     f"pondérés par leur population, intervalle à 95 % par bootstrap ({config.BOOTSTRAP} tirages). "
                     f"Mayotte est exclue. Détail dans loi_inverse.csv et loi_inverse_odbl.csv. Références, "
                     f"{REF_TUDOR_HART}. {REF_WAGSTAFF}."])
    return L


def _concordance(C: Contexte, ctxlab):
    """Les indicateurs de santé mentale désignent-ils les mêmes départements ?"""
    co = C.R.get("concordance_besoins")
    if not isinstance(co, pd.DataFrame) or co.empty:
        return []
    t = co.assign(a=co["variable_a"].map(lambda v: ctxlab.get(v, v)), b=co["variable_b"].map(lambda v: ctxlab.get(v, v)))
    t = t.sort_values("rho", ascending=False)
    fort = int((t["rho"].abs() >= .5).sum())
    L = ["#### Les indicateurs de santé mentale désignent-ils les mêmes départements ?", "",
         f"Sur {len(t)} paires d'indicateurs, {fort} sont fortement liées (corrélation de rang d'au moins 0,5 en valeur "
         f"absolue), et la médiane des corrélations vaut {nombre(t['rho'].median(), 2)}. Les indicateurs ne désignent "
         f"donc pas tous les mêmes départements, d'où l'intérêt de les lire côte à côte plutôt que d'en retenir un seul.",
         "",
         _tableau(t, ["a", "b", "rho", "departements"], ["Premier indicateur", "Second indicateur", "Corrélation de rang", "Départements"],
                  {"rho": lambda v: nombre(v, 2), "departements": nombre}), ""]
    L += _comment_lire("Une corrélation proche de 1 signifie que les deux indicateurs classent les départements de la "
                       "même façon, proche de 0 qu'ils n'ont pas de lien. Des indicateurs qui divergent mesurent des "
                       "réalités différentes (recours aux soins, décès, gestes auto-infligés, protection de l'enfance).")
    return L


# titres des questions préparées, table unique pipeline/questions.py (PREPAREES)
THEMES_CROISEMENTS = {SM: _QQ.PREPAREES["sm"], SANTE: _QQ.PREPAREES["sante"]}
COMMENT_CROISEMENTS = {
    "hopital_liberal": "Une corrélation négative dirait que l'offre hospitalière est plus forte là où les psychiatres "
                       "libéraux sont moins nombreux, sans dire que l'une compense l'autre, une corrélation positive que "
                       "les deux manquent ou abondent ensemble.",
    "trajet_suicide": "Le temps de trajet est le temps médian par la route des habitants du département jusqu'au "
                      "psychiatre libéral le plus proche. À densité de population égale, la comparaison porte sur des "
                      "départements aussi ruraux l'un que l'autre. Le taux de suicide est sous-déclaré, surtout en "
                      "Île-de-France.",
    "reeducation": "Les places pour enfants en situation de handicap (établissements et SESSAD) sont rapportées aux "
                   "moins de 20 ans. Une corrélation positive voudrait dire que l'offre libérale d'orthophonie et de "
                   "psychomotricité est plus dense là où l'offre médico-sociale l'est aussi. Orthophonistes et "
                   "psychomotriciens soignent aussi des adultes et des personnes âgées, ce croisement ne décrit donc "
                   "qu'une partie de leur activité.",
    "lieux_psy": "Les CMP, CATTP et hôpitaux de jour sont comptés pour 100 000 habitants, FINESS et ROR réunis. Une "
                 "corrélation négative indiquerait qu'ils sont plus nombreux là où les psychiatres sont moins nombreux, sans dire "
                 "que l'un compense l'autre, une structure n'étant pas une capacité.",
    "lieux_addicto": "Les personnes prises en charge pour une addiction (Assurance Maladie) mesurent le recours aux "
                     "soins, pas le besoin, et peuvent dépendre en partie de l'offre elle-même. Les CSAPA et les CAARUD sont "
                     "comptés pour 100 000 habitants, lieux d'accueil compris. Les addictologues sont les médecins "
                     "qualifiés en addictologie déclarés au RPPS.",
    "lieux_enfants": "Les CMP pour enfants, les CMPP et les CAMSP sont comptés pour 100 000 enfants de moins de 15 ans, FINESS et ROR "
                     "réunis, à côté des psychiatres qualifiés pour l'enfant et l'adolescent.",
    "lieux_social": "La distance est celle qui sépare la moitié des habitants du CMP ou du CSAPA le plus proche, à vol "
                    "d'oiseau. "
                    "À densité de population égale, la comparaison porte sur des départements aussi ruraux l'un que "
                    "l'autre.",
    "lieux_urgences": "La distance aux urgences est celle qui sépare la moitié des habitants du service le plus proche, "
                      "à vol d'oiseau. Les passages aux urgences pour geste auto-infligé dépendent aussi de la distance "
                      "elle-même, un lien ne dit donc pas que les gestes y sont plus ou moins fréquents.",
    "lieux_maternite": "Ce croisement décrit la répartition des maternités, souvent regroupées dans les villes, au "
                       "regard de la part des enfants, et ne dit rien du besoin.",
    "charge_liberaux": "La patientèle est le nombre moyen de patients différents vus dans l'année par un libéral, compté "
                       "au département de son cabinet principal, quel que soit le domicile des patients (Assurance "
                       "Maladie). La densité est celle des libéraux du répertoire RPPS. Une corrélation négative dirait "
                       "que chaque libéral voit plus de patients là où ils sont rares, sans dire si ces patients "
                       "sont aussi bien suivis.",
    # le champ d'âge n'est pas écrit dans la fiche du jeu et la part n'est pas publiée par âge : la phrase ne dit plus
    # que tous les âges sont comptés (audit du 16 décembre 2026, D3)
    "medecin_traitant": "La part des patients sans médecin traitant porte sur les personnes en affection de longue "
                        "durée, sans détail par âge : les données ne la donnent pas par âge, ce croisement ne dit donc "
                        "pas si les plus âgés sont plus touchés que les autres.",
}


THEMES_ADDICTO = _QQ.PREPAREES["addicto"]


def _croisements(C: Contexte, ctxlab, famille=SM, niveau="####", themes=None):
    """Croisements entre bases (départements), corrélation brute et à densité de population égale. `themes` limite aux
    thèmes donnés (la partie « Addictologie » montre le sien, la partie générale les autres)."""
    cr = C.R.get("croisements")
    if not isinstance(cr, pd.DataFrame) or cr.empty:
        return []
    themes = themes or THEMES_CROISEMENTS[famille]
    cr = cr[cr["theme"].isin(themes)]
    if cr.empty:
        return []
    ta = C.R.get("temps_acces")
    eq = (ta.drop_duplicates("equipement").set_index("equipement")["libelle"].to_dict()
          if isinstance(ta, pd.DataFrame) and not ta.empty else {})

    def nom(cle):
        if cle.startswith("dens_lib:"):
            return pluriel(C.lab.get(cle[9:], cle[9:])).capitalize() + " libéraux " + C.unite(cle[9:])
        if cle.startswith("dens:"):
            return pluriel(C.lab.get(cle[5:], cle[5:])).capitalize() + " " + C.unite(cle[5:])
        if cle.startswith("route:"):
            return "Temps médian par la route, " + minuscule(eq.get(cle[6:], cle[6:]))
        v = cle[4:] if cle.startswith("ctx:") else cle
        return ctxlab.get(v, v)
    t = cr.assign(x=cr["mesure"].map(nom), y=cr["variable"].map(nom))
    L = [f"{niveau} Croisements entre bases", ""]
    for theme, q in themes.items():
        g = t[t["theme"] == theme]
        if g.empty:
            continue
        phrases = []
        for _, r in g.iterrows():
            # règle unique du site (regle_lien : seuil et correction de Benjamini-Hochberg), et non la seule fourchette
            # qui exclut zéro (relecture du 17 novembre 2026 : « lien faible » à 0,22 ici, « disparu » à 0,27 là)
            net = regle_lien.est_lien(r["rho"], r.get("q_bh", np.nan))
            rp = r.get("rho_partiel_densite", np.nan)
            netp = pd.notna(rp) and regle_lien.est_lien(rp, r.get("q_bh_partiel", np.nan))
            brut = (f"le lien est {force(r['rho'])} (rho = {nombre(r['rho'], 2)})" if net else
                    f"pas de lien au-delà du seuil retenu (rho = {nombre(r['rho'], 2)}, fourchette de "
                    f"{nombre(r['ic95_bas'], 2)} à {nombre(r['ic95_haut'], 2)})")
            fp = (f", fourchette de {nombre(r.get('ic95_bas_partiel'), 2)} à {nombre(r.get('ic95_haut_partiel'), 2)}"
                  if pd.notna(r.get("ic95_bas_partiel", np.nan)) else "")
            if pd.isna(rp):
                dens = ""
            elif net and netp:
                dens = f", et {force(rp)} à densité de population égale (rho = {nombre(rp, 2)})"
            elif net:
                dens = (f", mais il n'atteint plus le seuil à densité de population égale "
                        f"(rho = {nombre(rp, 2)}{fp})")
            elif netp:
                dens = f", mais un lien {force(rp)} apparaît à densité de population égale (rho = {nombre(rp, 2)})"
            else:
                dens = f", ni à densité de population égale (rho = {nombre(rp, 2)}{fp})"
            phrases.append(f"Entre « {minuscule(r['x'])} » et « {minuscule(r['y'])} », {brut}{dens}.")
        L += [f"{niveau}# {q}", "", " ".join(phrases), ""]
        if theme in COMMENT_CROISEMENTS:
            L += [f"*{COMMENT_CROISEMENTS[theme]}*", ""]
    t["ic"] = [f"de {nombre(lo, 2)} à {nombre(hi, 2)}" for lo, hi in zip(t["ic95_bas"], t["ic95_haut"])]
    partiel = "rho_partiel_densite" in t
    cols = ["x", "y", "rho", "ic"] + (["rho_partiel_densite"] if partiel else []) + ["departements"]
    ents = ["Mesure", "Croisée avec", "Corrélation de rang", "Fourchette (95 %)"] + (
        ["À densité de population égale"] if partiel else []) + ["Départements"]
    L += [_tableau(t, cols, ents, {"rho": lambda v: nombre(v, 2), "rho_partiel_densite": lambda v: nombre(v, 2)}), ""]
    L += _comment_lire(
        "Chaque ligne compare deux mesures, département par département. Une corrélation positive signifie que les deux sont "
        "élevées ou basses ensemble, une corrélation négative que l'une est haute là où l'autre est basse. "
        + regle_lien.phrase_seuil() + " La colonne à densité de population égale retire l'effet ville. Ces liens "
        "décrivent des départements et ne disent rien d'une cause.")
    L += _plus_loin(["Corrélations de rang de Spearman entre départements, intervalles à 95 % par bootstrap, corrélation "
                     "partielle de rang à densité de population égale. Sources, RPPS, SAE de la DREES, Assurance "
                     "Maladie (secteurs conventionnels et patients sans médecin traitant, ODbL), indicateurs sociaux "
                     "départementaux de la DREES, INSEE (dossier complet, temps de trajet par la route). Mayotte est "
                     "écartée. Détail dans croisements.csv et croisements_odbl.csv."])
    return L


def _correlations(C: Contexte, famille, ctxlab):
    cc = C.R.get("correlations_contexte")
    if not isinstance(cc, pd.DataFrame) or not len(cc):
        return []
    profs = [p for p in PRINCIPALES[famille] if C.present(p)]
    from .regle_lien import ALPHA, SEUIL_RHO, est_lien
    f = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["rho_spearman"].abs() >= SEUIL_RHO) & (cc["q_bh"] < ALPHA)
           & cc["prof"].isin(profs)].copy().sort_values("rho_spearman", key=abs, ascending=False)
    L = ["### Liens avec le profil des habitants", ""]
    if not len(f):
        return L + ["Aucun lien au moins modéré n'apparaît entre ces professions et le profil des habitants.", ""]
    f["libelle"] = f["prof"].map(C.lab)
    f["var"] = f["variable"].map(ctxlab)
    f["force_lien"] = f["rho_spearman"].map(force)
    f["sens"] = np.where(f["rho_spearman"] > 0, "plus", "moins")
    f["ic"] = f.apply(lambda r: f"de {nombre(r['ic95_bas'], 2)} à {nombre(r['ic95_haut'], 2)}"
                      if pd.notna(r["ic95_bas"]) else "", axis=1)
    partiel = "rho_partiel_densite" in f
    if partiel:
        f["rp"] = f["rho_partiel_densite"]
        g = f[f["variable"] != "densite_pop"]
        qp = g["q_bh_partiel"] if "q_bh_partiel" in g else pd.Series(0.0, index=g.index)
        restent = int(sum(est_lien(x, y) for x, y in zip(g["rp"], qp)))
        L += [f"Sur {len(g)} liens au moins modérés entre ces professions et le profil des habitants, "
              f"{restent} le restent quand on compare des territoires aussi urbains l'un que l'autre. Les autres "
              f"tiennent pour l'essentiel à l'effet ville.", ""]
    cols = ["libelle", "var", "sens", "force_lien", "rho_spearman", "ic"] + (["rp"] if partiel else [])
    ents = ["Profession", "Indicateur", "Quand l'indicateur est élevé, plutôt", "Force du lien", "rho",
            "Fourchette (95 %)"] + (["rho à densité de population égale"] if partiel else [])
    t = f[f["variable"] != "densite_pop"].head(25).copy()
    t["ic"] = t["ic"].replace("", "non calculée")
    if partiel:
        t["rp"] = t["rp"].map(lambda v: "non calculée" if pd.isna(v) else nombre(v, 2))
    L += [_tableau(t, cols, ents, {"rho_spearman": lambda v: nombre(v, 2)}), ""]
    ex = ""
    if partiel:
        h = f[(f["variable"] != "densite_pop") & f["rp"].notna()]
        if len(h):
            h = h.loc[(h["rho_spearman"].abs() - h["rp"].abs()).idxmax()]
            ex = (f"Par exemple, le lien entre les {pluriel(h['libelle'])} et l'indicateur « {h['var'].lower()} » "
                  f"vaut {nombre(h['rho_spearman'], 2)} en tout, mais {nombre(h['rp'], 2)} entre territoires de même "
                  f"densité de population. La différence vient de l'effet ville.")
    L += graphique("effet_ville_" + ("sm" if famille == SM else "sante"))
    L += _comment_lire(
        "Le rho va de −1 à +1. De 0,3 à 0,5 en valeur absolue le lien est modéré, au-delà il est fort. La "
        "fourchette indique la stabilité du résultat. La densité de population elle-même n'est pas dans le tableau, "
        "c'est elle que la dernière colonne retire.",
        DEFINITIONS["effet_ville"], ex, DEFINITIONS["ecologique"])
    L += _plus_loin(["Corrélations de rang de Spearman entre la densité de professionnels et chaque indicateur "
                     "de contexte, sur les intercommunalités, tous modes d'exercice. Intervalles de confiance à 95 % "
                     f"par bootstrap ({config.BOOTSTRAP} rééchantillonnages). Seuls les liens avec |rho| ≥ 0,3 et "
                     "une q-valeur de Benjamini-Hochberg inférieure à 0,05 sont affichés. La corrélation à densité "
                     "égale est une corrélation partielle de rang, les rangs de l'indicateur et de la densité de "
                     "professionnels étant corrigés de leur relation linéaire avec le rang de la densité de "
                     "population, avec son propre intervalle par bootstrap et sa propre correction de "
                     "Benjamini-Hochberg. Le tableau complet, avec les p-valeurs et la corrélation de Pearson pondérée "
                     "sur le logarithme de la densité, est dans correlations_contexte.csv."])
    return L


def phrase_revenu(lab: str, ci: float, lo: float, hi: float, rho, q, densites: dict, dens_txt, unite: str) -> str:
    """Phrase de tête de l'escalier social, fondée sur l'indice de concentration et son intervalle, écrite une seule
    fois pour les rapports et l'accueil (pipeline/accueil.py). lab, la profession au pluriel ; rho et q, la corrélation
    de rang entre intercommunalités avec le niveau de vie et son q de Benjamini-Hochberg (None si absente) ;
    densites, {dixième (1 à 10): densité pour 10 000} ; dens_txt, l'écriture d'une densité dans l'unité de la
    profession ; unite, cette unité en mots."""
    # règle unique du lien (pipeline/regle_lien.py) : l'escalier, pondéré par les habitants, ne dit pas « plus
    # présents » là où la corrélation de rang entre intercommunalités reste sous le seuil, comme « Croiser » sur la
    # même page (avis de l'auditeur externe du 30 octobre 2026)
    from .regle_lien import est_lien
    if rho is not None and not est_lien(rho, q):
        tete = (f"Le niveau de vie des intercommunalités et la présence des {lab} ne sont pas liés au-delà du seuil "
                f"retenu sur tout le site (corrélation de rang {nombre(rho, 2)}). Pondéré par les "
                f"habitants, l'écart entre territoires aisés et modestes reste "
                f"{'à peine marqué' if abs(ci) < .05 else 'faible' if abs(ci) < .15 else 'net'}")
    elif lo <= 0 <= hi:
        tete = f"Les {lab} ne sont ni plus ni moins présents dans les territoires aisés que dans les territoires modestes"
    else:
        ampleur = "à peine" if abs(ci) < .05 else "un peu" if abs(ci) < .15 else "nettement"
        tete = (f"Les {lab} sont {ampleur} plus présents dans les territoires "
                f"{'aisés' if ci > 0 else 'modestes'} que dans les territoires {'modestes' if ci > 0 else 'aisés'}")
    # premier dixième atteignant le maximum, puis le minimum (comme idxmax et idxmin d'une série rangée par dixième)
    ordre = sorted(densites)
    hautd, basd = max(ordre, key=densites.get), min(ordre, key=densites.get)
    return (f"{tete} (indice de concentration {nombre(ci, 2)}). L'écart n'est pas régulier d'une tranche à "
            f"l'autre. La tranche la mieux dotée est la {hautd}e, avec {dens_txt(densites[hautd])} "
            f"{unite}, la moins dotée la {basd}e{'re' if basd == 1 else ''}, avec "
            f"{dens_txt(densites[basd])}."
            ).replace("la 1ere", "la première").replace("la 1e,", "la première,")


def _phrase_revenu(C, cp, densites, p):
    """Phrase de tête de l'escalier social du rapport (phrase_revenu, avec le contexte du rapport)."""
    cc = C.R.get("correlations_contexte")
    r = None
    if isinstance(cc, pd.DataFrame) and len(cc):
        r = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["prof"] == p) & (cc["variable"] == "revenu_median")]
        r = r.iloc[0] if len(r) else None
    return phrase_revenu(pluriel(C.lab[p]), cp["indice_concentration"], cp["ic95_bas"], cp["ic95_haut"],
                         None if r is None else r["rho_spearman"], None if r is None else r["q_bh"],
                         {int(k): float(v) for k, v in densites.items()}, lambda v: C.dens_txt(p, v), C.unite(p))


def phrase_grande_epci(pop: dict, noms: dict) -> str:
    """Signale une intercommunalité assez peuplée pour remplir presque à elle seule une tranche (plus de 6 % des
    habitants) : pop et noms par code. Écrite une seule fois, pour les rapports et l'accueil."""
    tot = sum(v for v in pop.values() if v)
    grandes = [c for c, v in pop.items() if v and v > .06 * tot]
    if not grandes:
        return ""
    from .fiche_territoire import avec_article
    # avec leur article (« comme la métropole du Grand Paris »), relecture du 17 novembre 2026
    liste = _liste(avec_article(noms.get(c) or "") for c in grandes)
    return (f"Une intercommunalité très peuplée comme {liste} remplit à elle seule une grande partie d'une tranche, ce "
            f"qui explique les ruptures dans l'escalier.")


def _grande_epci(C):
    """Signale une intercommunalité assez peuplée pour remplir presque à elle seule une tranche."""
    pop = C.pop_epci
    return phrase_grande_epci({c: float(v) for c, v in pop.items()},
                              C.nom_epci.reindex(pop.index).fillna("").to_dict())


def _revenu(C: Contexte, famille):
    co, es = C.R.get("concentration_revenu"), C.R.get("escalier_social")
    if not isinstance(co, pd.DataFrame) or co.empty:
        return []
    profs = [p for p in PRINCIPALES[famille] if p in set(co["prof"])]
    e = es[(es["niveau"] == "epci") & es["prof"].isin(profs)]
    piv = e.pivot_table(index="decile", columns="prof", values="densite")[profs]
    bornes = e[e["prof"] == profs[0]].set_index("decile")[["niveau_de_vie_min", "niveau_de_vie_max"]]
    c = co[(co["niveau"] == "epci") & (co["mode"] == "all")].set_index("prof")
    p0 = profs[0]
    L = ["### Offre selon le niveau de vie des territoires", "", _phrase_revenu(C, c.loc[p0], piv[p0], p0), ""]
    L += ["| Dixième de la population | Niveau de vie médian du territoire | "
         + " | ".join(C.lib_u(p) for p in profs) + " |", "|" + "---|" * (len(profs) + 2)]
    for d, r in piv.iterrows():
        nom = "1 (plus modestes)" if d == 1 else "10 (plus aisés)" if d == 10 else str(d)
        L.append(f"| {nom} | {nombre(bornes.at[d, 'niveau_de_vie_min'])} à {nombre(bornes.at[d, 'niveau_de_vie_max'])} € | "
                 + " | ".join(C.dens_txt(p, v) for p, v in r.items()) + " |")
    # un indice qui s'écrit 0,00 dit en mots ce qu'il signifie, jamais un 0 seul (audit du 6 novembre 2026)
    ic_txt = lambda v: (nombre(v, 2) + " (suit la population)" if nombre(v, 2).lstrip("−-") == "0,00"  # noqa: E731
                        else nombre(v, 2))
    L.append("| Indice de concentration | | " + " | ".join(ic_txt(c.at[p, "indice_concentration"]) for p in profs) + " |")
    fourchettes = ", ".join(f"{minuscule_pluriel(C.lab[p])} de {nombre(c.at[p, 'ic95_bas'], 2)} à "
                            f"{nombre(c.at[p, 'ic95_haut'], 2)}" for p in profs)
    L.append("")
    cp = c.loc[p0]
    L += graphique("escalier_" + ("sm" if famille == SM else "sante"))
    L += faire_varier("iFenEscalier", famille, "pour une autre profession ou par département")
    L += _comment_lire(
        "Les intercommunalités sont classées de la plus modeste à la plus aisée selon le niveau de vie médian de "
        "leurs habitants, puis regroupées en dix tranches qui réunissent chacune un dixième de la population. "
        "Chaque case donne le nombre de professionnels pour 10 000 habitants dans la tranche"
        + (", pour 100 000 pour les professions rares, signalées sous leur nom." if any(C.fac(p) == 100000 for p in profs)
           else "."),
        f"L'indice de concentration résume ce gradient. Il vaut 0 si les professionnels suivent la population, il "
        f"est positif s'ils sont plus présents dans les territoires aisés, négatif s'ils le sont dans les territoires "
        f"modestes. Pour les {pluriel(C.lab[p0])}, il vaut {nombre(cp['indice_concentration'], 2)}.",
        _grande_epci(C),
        "Le niveau de vie décrit le territoire, pas les personnes qui consultent. Les territoires aisés sont aussi "
        "souvent plus urbains.")
    L += _plus_loin([f"Indice de concentration calculé sur les intercommunalités dont le niveau de vie médian est "
                     f"connu, territoires triés par niveau de vie croissant, pondérés par la population. Il vaut 1 "
                     f"moins deux fois l'aire sous la courbe de concentration. Intervalle de confiance à 95 % par "
                     f"bootstrap sur les territoires ({config.BOOTSTRAP} tirages), {fourchettes}. Détails dans "
                     f"concentration_revenu.csv et escalier_social.csv."])
    return L


def _entonnoir(C: Contexte, famille):
    rs = C.R.get("entonnoir_resume")
    if not isinstance(rs, pd.DataFrame) or rs.empty:
        return []
    profs = [p for p in PRINCIPALES[famille] if p in set(rs["prof"])]
    t = rs[(rs["niveau"] == "epci")].set_index("prof").reindex(profs).reset_index().dropna(subset=["part_hors_95"])
    t["libelle"] = t["prof"].map(C.lab)
    # un 0 n'est jamais laissé seul (règle 6) : pour une profession rare, les limites sont si larges qu'aucun territoire
    # n'en sort vers le bas, la case le dit au lieu d'un « 0 % » (audit du 6 novembre 2026)
    rare = {p: C.fac(p) == 100000 for p in t["prof"]}
    for col in ("part_nettement_en_dessous", "part_population_nettement_en_dessous", "part_hors_95"):
        # accord avec la colonne (relecture du 17 novembre 2026) : des intercommunalités, des habitants
        mot = "aucun habitant" if "population" in col else "aucune"
        t[col + "_txt"] = [f"{mot}, effectifs trop faibles" if rare.get(p) and v == 0 else pct(v)
                           for p, v in zip(t["prof"], t[col])]
    r0 = t.iloc[0]
    hasard = ("Les écarts entre territoires dépassent donc largement ce que le hasard produirait."
              if r0["part_hors_95"] > .1 else "Les écarts restent du même ordre que ce que le hasard produirait.")
    L = ["### Écarts qui dépassent le hasard", "",
         f"{pct(r0['part_population_nettement_en_dessous']).capitalize()} des habitants vivent dans une "
         f"intercommunalité nettement en dessous de l'ensemble des intercommunalités pour les {pluriel(r0['libelle'])}, au-delà "
         f"de ce que le hasard pourrait expliquer.", "",
         _tableau(t, ["libelle", "part_nettement_en_dessous_txt", "part_population_nettement_en_dessous_txt",
                      "part_hors_95_txt"],
                  ["Profession", "Intercommunalités nettement en dessous", "Habitants concernés",
                   "Intercommunalités hors des limites à 95 % (au-dessus ou en dessous)"]), ""]
    L += graphique("entonnoir_" + ("sm" if famille == SM else "sante"))
    L += faire_varier("iFenEntonnoir", famille, "pour une autre profession ou par département")
    L += _comment_lire(
        "Dans un petit territoire, quelques arrivées ou départs suffisent à faire varier fortement la densité. Le "
        "diagramme en entonnoir de l'atlas tient compte de la taille de chaque territoire. Il trace autour de "
        "l'ensemble des intercommunalités deux limites qui se resserrent quand la population augmente. Un territoire sous la "
        "limite la plus large est dit nettement en dessous, ce que le hasard expliquerait au plus deux fois sur "
        "mille.",
        f"Si seul le hasard jouait, environ 5 % des territoires sortiraient des limites à 95 %. Pour les "
        f"{pluriel(r0['libelle'])}, c'est {pct(r0['part_hors_95'])}. {hasard}",
        "Pour une profession rare comme la pédopsychiatrie, les limites sont si larges que presque aucun "
        "territoire n'en sort, et aucun vers le bas : un territoire sans pédopsychiatre reste dans les limites tant "
        "que l'effectif attendu y est faible. Cela ne signifie pas que l'offre est homogène, seulement que les "
        "effectifs sont trop faibles pour conclure." if "pedopsychiatre" in profs else "")
    L += _plus_loin(["Limites de Poisson à 95 % et 99,8 % autour du taux de l'ensemble des intercommunalités (effectif "
                     "total des intercommunalités rapporté à leur population), calculées pour l'effectif attendu à "
                     "ce taux. La forte proportion de territoires hors des limites traduit une surdispersion par "
                     "rapport au modèle de Poisson. Les limites ne sont pas élargies pour en tenir compte, elles "
                     "repèrent donc les écarts au hasard, pas les seuls territoires exceptionnels. Statut de chaque "
                     "territoire dans entonnoir.csv (-2 nettement en dessous, -1 en dessous, 0 proche de l'ensemble, 1 "
                     "au-dessus, 2 nettement au-dessus)."])
    return L


def _gradient(C: Contexte, famille):
    cd, td = C.R.get("classes_densite"), C.R.get("tests_classes_densite")
    if not isinstance(cd, pd.DataFrame) or not len(cd):
        return []
    profs = [p for p in PRINCIPALES[famille] if C.present(p)]
    t = cd[(cd["niveau"] == "epci") & cd["prof"].isin(profs)]
    piv = t.pivot_table(index="prof", columns="classe", values="densite_agregee")
    classes = [c[2] for c in CLASSES_DENSITE if c[2] in piv.columns]
    piv = piv[classes]
    L = ["### Écart entre territoires ruraux et urbains", "",
         "Professionnels pour 10 000 habitants selon la densité de population de l'intercommunalité"
         + (", pour 100 000 pour les professions rares, signalées sous leur nom." if any(C.fac(p) == 100000 for p in profs)
            else "."), "",
         "| Profession | " + " | ".join(classes) + " | Écart |", "|" + "---|" * (len(classes) + 2)]
    ecarts = {}
    for p, r in piv.iterrows():
        e = fois(r[classes[-1]], r[classes[0]])
        ecarts[p] = r[classes[-1]] / r[classes[0]] if r[classes[0]] else np.inf
        L.append(f"| {C.lib_u(p)} | " + " | ".join(C.dens_txt(p, v) if pd.notna(v) else "" for v in r)
                 + f" | {e} |")
    L.append("")
    p0 = profs[0]
    if p0 in piv.index:
        r = piv.loc[p0]
        L += _comment_lire(
            f"La dernière colonne compare les territoires denses aux territoires très peu denses. Par exemple, les "
            f"intercommunalités denses comptent {C.dens_txt(p0, r[classes[-1]])} {pluriel(C.lab[p0])} {C.unite(p0)}, "
            f"contre {C.dens_txt(p0, r[classes[0]])} dans les très peu denses, soit "
            f"{fois(r[classes[-1]], r[classes[0]])}.",
            "Les classes de densité sont définies ici, en attendant la grille communale de densité de "
            "l'INSEE.")
    if isinstance(td, pd.DataFrame) and len(td):
        t2 = td[(td["niveau"] == "epci") & td["prof"].isin(profs)].copy()
        t2["libelle"] = t2["prof"].map(C.lab)
        L += _plus_loin([
            "Test de Kruskal-Wallis entre classes, taille d'effet epsilon², corrélation bisériale de rang entre "
            "les territoires très peu denses et denses, q-valeur de Benjamini-Hochberg.", "",
            _tableau(t2, ["libelle", "epsilon2", "biserial_extremes", "q_bh"],
                     ["Profession", "Epsilon²", "Bisériale (très peu dense, dense)", "q"],
                     {"epsilon2": lambda v: nombre(v, 3), "biserial_extremes": lambda v: nombre(v, 2),
                      "q_bh": lambda v: "< 0,001" if v < .001 else nombre(v, 3)})])
    return L


def _phrase_nb(q):
    """Contrôle de solidité par une régression binomiale négative (surdispersion)."""
    if "rho_rapports_poisson_nb" not in q or q.empty:
        return ""
    r = q.iloc[0]
    return (f"Contrôle de solidité, une régression binomiale négative, qui tient compte de cette dispersion, donne des "
            f"effectifs attendus très proches pour les {pluriel(r['libelle'])} (corrélation de rang des rapports "
            f"observé sur attendu {nombre(r['rho_rapports_poisson_nb'], 2)}). Parmi les {nombre(r['retrait_poisson'])} "
            f"intercommunalités sous la moitié de l'attendu avec le premier modèle, {nombre(r['retrait_communs'])} le "
            f"restent avec le second. Ce dernier s'ajuste mieux aux données (critère d'Akaike "
            f"{nombre(r['aic_nb'])} contre {nombre(r['aic_poisson'])}). Détail dans modeles_qualite.csv."
            if r["aic_nb"] < r["aic_poisson"] else
            f"Contrôle de solidité, une régression binomiale négative donne des effectifs attendus proches (corrélation "
            f"de rang {nombre(r['rho_rapports_poisson_nb'], 2)}). Détail dans modeles_qualite.csv.")


def _retrait(C: Contexte, famille):
    q, ea = C.R.get("modeles_qualite"), C.R.get("ecarts_attendu")
    if not isinstance(ea, pd.DataFrame) or not len(ea):
        return []
    L = ["### Écart à l'effectif attendu compte tenu du profil des territoires", ""]
    exemple = None
    for p in RETRAIT[famille]:
        e = ea[(ea["prof"] == p) & (ea["pop"] >= POP_MIN_RETRAIT)].sort_values(["rapport", "manque"],
                                                                                ascending=[True, False]).head(10)
        if not len(e):
            continue
        e = e.assign(nom=e["code"].map(C.nom_epci))
        exemple = exemple or (p, e.iloc[0])
        L += [f"**{pluriel(C.lab.get(p, p)).capitalize()}**, intercommunalités de plus de "
              f"{nombre(POP_MIN_RETRAIT)} habitants où l'effectif observé est le plus en dessous de l'attendu", "",
              _tableau(e, ["nom", "pop", "effectif", "effectif_attendu", "rapport"],
                       ["Intercommunalité", "Habitants", "Observés", "Attendus d'après le profil", "Rapport"],
                       {"pop": nombre, "effectif": nombre, "effectif_attendu": lambda v: nombre(v, 1),
                        "rapport": lambda v: nombre(v, 2)},
                       zero={"effectif": "aucun", "rapport": "aucun observé"}), ""]
    # le nombre d'intercommunalités sous la moitié de l'attendu, montré en tuile, est aussi écrit dans le texte pour
    # chaque profession (une tuile ne montre jamais un chiffre absent du texte, test_chiffres_cles, 4 novembre 2026)
    phrases = [_phrase_retrait(C, p) for p in CLES_RETRAIT[famille]]
    if any(phrases):
        L += [" ".join(x for x in phrases if x), ""]
    if exemple:
        p, r = exemple
        L += _comment_lire(
            f"Par exemple, la première intercommunalité du tableau {compte_effectif(r['effectif'], C.lab[p])} "
            f"pour {nombre(r['pop'])} habitants. Des intercommunalités de profil comparable (âge, revenus, "
            f"pauvreté, densité de population...) en comptent environ {nombre(r['effectif_attendu'])}. "
            + (f"Le rapport de {nombre(r['rapport'], 2)} se lit « {nombre(r['rapport'] * 100)} % de l'effectif "
               f"attendu »." if r['effectif'] else "Le rapport à l'effectif attendu est donc nul."),
            "Ce n'est pas une mesure du besoin de soins. C'est une comparaison avec des territoires semblables, "
            "qui peuvent eux-mêmes être peu dotés. Ces tableaux décrivent un écart et ne classent pas les "
            "territoires. Sur de petits effectifs, quelques arrivées ou départs suffisent à changer la liste d'une "
            "année à l'autre.")
    if isinstance(q, pd.DataFrame) and len(q):
        q = q[q["prof"].isin(PRINCIPALES[famille])].assign(libelle=lambda d: d["prof"].map(C.lab))
        L += _plus_loin([
            "Régression de Poisson par profession, avec la population en offset et des erreurs standard robustes "
            "(sandwich). Variables explicatives, les indicateurs sociodémographiques de l'INSEE, standardisés, la "
            "densité de population étant prise en logarithme. Une dispersion nettement supérieure à 1 signale une "
            "hétérogénéité que le modèle n'explique pas. Coefficients dans modeles_coefficients.csv.",
            _phrase_nb(q), "",
            _tableau(q, ["libelle", "n", "pseudo_r2", "dispersion"],
                     ["Profession", "Territoires", "Part de la déviance expliquée", "Dispersion"],
                     {"pseudo_r2": lambda v: nombre(v, 2), "n": nombre, "dispersion": lambda v: nombre(v, 1)})])
    return L


# ---------------------------------------------------------------- « En bref »
def _plus_et_moins_inegales(C, famille, effectif_min):
    ps = [p for p in C.ids(famille) if p in C.ineg.index and C.nat.get(p, 0) >= effectif_min]
    if len(ps) < 2:
        return ""
    g = C.ineg.loc[ps, "gini"].sort_values()
    lo, hi = g.index[0], g.index[-1]
    return (f"Parmi les professions qui comptent au moins {nombre(effectif_min)} personnes, les "
            f"{pluriel(C.lab[hi])} sont les plus inégalement répartis entre "
            f"intercommunalités (indice de Gini {nombre(g[hi], 2)}), les {pluriel(C.lab[lo])} les moins "
            f"({nombre(g[lo], 2)}).")


def _phrase_gradient(C, p):
    cd = C.R.get("classes_densite")
    if not isinstance(cd, pd.DataFrame) or not len(cd):
        return ""
    t = cd[(cd["niveau"] == "epci") & (cd["prof"] == p)].set_index("classe")["densite_agregee"]
    a, b = CLASSES_DENSITE[-1][2], CLASSES_DENSITE[0][2]
    if a not in t or b not in t or not t[b]:
        return ""
    return (f"Les intercommunalités denses comptent {fois(t[a], t[b])} {de(pluriel(C.lab[p]))} par habitant que "
            f"les très peu denses ({C.dens_txt(p, t[a])} contre {C.dens_txt(p, t[b])} {C.unite(p)}).")


def _ic(r):
    """Intervalle de confiance à 95 % d'une ligne de corrélations, s'il est publié."""
    return (float(r["ic95_bas"]), float(r["ic95_haut"])) if "ic95_bas" in r.index and "ic95_haut" in r.index else None


def _phrase_lien(C, p, ctxlab):
    cc = C.R.get("correlations_contexte")
    if not isinstance(cc, pd.DataFrame) or not len(cc):
        return ""
    f = cc[(cc["niveau"] == "epci") & (cc["mode"] == "all") & (cc["prof"] == p) & (cc["variable"] != "densite_pop")]
    if "rho_partiel_densite" not in f or not len(f):
        return ""
    f = f[(f["q_bh_partiel"] < .05) & f["rho_partiel_densite"].notna()]
    if not len(f):
        return ""
    r = f.loc[f["rho_partiel_densite"].abs().idxmax()]
    ph = phrase_correlation(r["rho_partiel_densite"], ctxlab.get(r["variable"], r["variable"]), C.lab[p],
                            (r["ic95_bas_partiel"], r["ic95_haut_partiel"]))
    return ("À densité de population égale, l" + ph[1:] + " Ce lien décrit des territoires et ne dit rien d'une cause."
            if ph.startswith("Les territoires") else "")


def _phrase_retrait(C, p):
    ea = C.R.get("ecarts_attendu")
    if not isinstance(ea, pd.DataFrame) or not len(ea):
        return ""
    e = ea[(ea["prof"] == p) & (ea["effectif_attendu"] >= 5) & (ea["rapport"] < .5)]
    if not len(e):
        return ""
    return (f"{nombre(len(e)).capitalize()} intercommunalités, où vivent {pct(e['pop'].sum() / C.pop_epci.sum())} des "
            f"habitants, comptent moins de la moitié des {pluriel(C.lab[p])} observés dans des territoires de profil "
            f"comparable (parmi celles où l'on en attendrait au moins cinq).")


def _en_bref_sm(C, ctxlab):
    P = []
    if C.present("psychologue"):
        d = C.densite("psychologue")
        P.append(f"On compte {nombre(C.nat['psychologue'])} psychologues en exercice en France, soit "
                 f"{un_pour(d)}.")
    if C.present("psychiatre"):
        g = C.ineg["gini"].get("psychiatre", np.nan)
        P.append(f"Les psychiatres sont {nombre(C.nat['psychiatre'])}, soit {un_pour(C.densite('psychiatre'))}. "
                 f"Leur répartition est {phrase_gini(g)} (indice de Gini {nombre(g, 2)}).")
    if C.present("pedopsychiatre") and C.present("q_psychiatrie_enfant"):
        P.append(f"{nombre(C.nat['pedopsychiatre'])} médecins sont inscrits comme pédopsychiatres, et "
                 f"{nombre(C.nat['q_psychiatrie_enfant'])} psychiatres ont une qualification pour l'enfant et "
                 f"l'adolescent, toutes voies confondues.")
    s1, s2 = C.sans("psychiatre"), C.sans("psychologue", "psychiatre")
    if np.isfinite(s1):
        # le nombre d'intercommunalités est posé avant la phrase des CMP (« 215 de ces 509 »), relecture du
        # 17 novembre 2026
        n0 = int((C.n_epci["psychiatre"] == 0).sum()) if "psychiatre" in C.n_epci else 0
        P.append(f"{pct(s1).capitalize()} des habitants vivent dans l'une des {nombre(n0)} intercommunalités (sur "
                 f"{nombre(len(C.n_epci))}) où aucun psychiatre ne déclare exercer, et {pct(s2)} dans une "
                 f"intercommunalité sans psychologue ni psychiatre. " + C.phrase_cmp(total=False))
    P += [_phrase_gradient(C, "psychologue"), _phrase_lien(C, "psychologue", ctxlab), _phrase_retrait(C, "psychologue"),
          rapport_bases.phrase_evolution(C, "psychiatre")]
    es = C.ids(SM, "perimetre_elargi")
    if es:
        tot = C.elargi_personnes or sum(C.nat[p] for p in es)
        inf = config.PREFIXE_ELARGI + "infirmier"
        P.append(f"{nombre(tot, 0)} personnes sont salariées d'un établissement psychiatrique ou "
                 f"médico-psychologique" + (f", dont {nombre(C.nat[inf])} infirmiers" if inf in C.nat else "")
                 + ". Ce périmètre élargi se lit à côté des chiffres précédents, il ne s'y ajoute pas.")
    return [p for p in P if p]


def _en_bref_sante(C, ctxlab):
    P = []
    if C.present("medecin_generaliste"):
        P.append(f"On compte {nombre(C.nat['medecin_generaliste'])} médecins généralistes en exercice, soit "
                 f"{un_pour(C.densite('medecin_generaliste'))}.")
    P.append(_plus_et_moins_inegales(C, SANTE, 5000))
    if "pediatre" in C.n_epci:
        P.append(f"{pct(C.sans('pediatre')).capitalize()} des habitants vivent dans une intercommunalité sans "
                 f"pédiatre.")
    P += [_phrase_gradient(C, "medecin_generaliste"), _phrase_lien(C, "medecin_generaliste", ctxlab),
          _phrase_retrait(C, "medecin_generaliste"), rapport_bases.phrase_evolution(C, "medecin_generaliste")]
    return [p for p in P if p]


# ---------------------------------------------------------------- croisement
def _croisement(C: Contexte):
    L = ["## Santé et santé mentale ensemble", ""]
    cp = C.R.get("correlations_professions", {}).get("epci")
    P = []
    if isinstance(cp, pd.DataFrame) and "medecin_generaliste" in cp:
        for p in ["psychologue", "psychiatre"]:
            if p in cp:
                rho = cp.at["medecin_generaliste", p]
                P.append(f"D'une intercommunalité à l'autre, la densité de médecins généralistes et celle de "
                         f"{pluriel(C.lab[p])} varient dans le même sens, avec un lien {force(rho)} "
                         f"(rho = {nombre(rho, 2)}).")
    d, pop = C.d_epci, C.pop_epci
    for p in ["psychologue", "psychiatre"]:
        if p in d and "medecin_generaliste" in d:
            bas = (d[p] <= d[p].quantile(.25)) & (d["medecin_generaliste"] <= d["medecin_generaliste"].quantile(.25))
            P.append(f"{nombre(bas.sum())} intercommunalités, où vivent {nombre(pop[bas].sum())} habitants "
                     f"({pct(pop[bas].sum() / pop.sum())} de la population), font partie du quart le moins bien "
                     f"doté à la fois en médecins généralistes et en {pluriel(C.lab[p])}.")
    if P:
        L += [f"- {x}" for x in P] + [""]
        L += _comment_lire("Le « quart le moins bien doté » regroupe les 25 % d'intercommunalités qui ont la "
                           "densité la plus faible pour la profession. Un territoire peut y figurer pour les deux "
                           "professions sans que l'une explique l'autre.")
    # le croisement ne garde que ce qui rapproche les deux familles, l'outre-mer a sa partie, la ressemblance entre
    # voisins et les coefficients du modèle vont avec les analyses pour les chercheurs
    L += _composition(C) + _typologie(C, "tout")
    om = _outre_mer(C)
    if om:
        L += [l[1:] if l.startswith("###") else l for l in om]   # « ### Outre-mer » devient une partie
    return L


def _typologie(C: Contexte, fam="tout"):
    """Profils d'offre des intercommunalités (k-moyennes), avec le résumé de l'ACP, pour une famille."""
    tp, q, ch, ine = (C.R.get(k) for k in ("typologie_profils", "typologie_qualite", "acp_charges", "acp_inertie"))
    if not isinstance(tp, pd.DataFrame) or not len(tp) or "famille" not in tp:
        return []
    tp = tp[tp["famille"] == fam]
    if tp.empty:
        return []
    piv_tout = tp.pivot_table(index="classe", columns="prof", values="indice_vs_national")
    # professions qui forment les groupes, les spécialités seulement décrites viennent ensuite (version 2)
    formees = (tp.loc[tp["dans_typologie"], "prof"].unique().tolist() if "dans_typologie" in tp
               else list(piv_tout.columns))
    decrites = [x for x in piv_tout.columns if x not in formees]
    piv = piv_tout[[x for x in piv_tout.columns if x in formees]]
    info = tp.drop_duplicates("classe").set_index("classe")
    noms = noms_classes({k: {C.lab.get(p, p): v for p, v in r.items()} for k, r in piv.iterrows()})
    qq = q[q["famille"] == fam].iloc[0]
    part = ine[ine["famille"] == fam].sort_values("axe")["part_inertie"].to_numpy()
    c = ch[(ch["famille"] == fam)].pivot_table(index="prof", columns="axe", values="correlation")
    objet = {"sm": "leur offre de santé mentale", "sante": "leur offre de soins générale",
             "tout": "l'ensemble de leur offre, santé et santé mentale"}[fam]
    tete = (f"Selon {objet}, les intercommunalités se répartissent en {int(qq['classes'])} groupes. "
            f"Le premier axe de l'analyse en composantes principales résume {pct(part[0])} des différences entre "
            f"intercommunalités, et toutes les professions y vont dans le même sens. Il distingue les territoires où "
            f"l'offre est élevée dans l'ensemble de ceux où elle est faible." if (c[1] > 0).all() else
            f"Selon {objet}, les intercommunalités se répartissent en {int(qq['classes'])} groupes.")
    pos = [C.lab.get(p, p) for p in c[2].sort_values(ascending=False).index if c.at[p, 2] >= .3]
    neg = [C.lab.get(p, p) for p in c[2].sort_values().index if c.at[p, 2] <= -.3]
    if pos and neg:
        tete += (f" Le deuxième axe ({pct(part[1])}) oppose, à niveau d'offre égal, les territoires relativement mieux "
                 f"dotés en {_liste(pluriel(x) for x in pos)} à ceux relativement mieux dotés en "
                 f"{_liste(pluriel(x) for x in neg)}.")
    if qq["silhouette"] < .25:
        tete += " Les groupes sont peu séparés, ils découpent un continuum plutôt que des types bien distincts."
    titre = {"sm": "### Profils d'offre de santé mentale des intercommunalités",
             "sante": "### Profils d'offre de soins des intercommunalités",
             "tout": "### Profils d'offre des intercommunalités, santé et santé mentale ensemble"}[fam]
    # groupes en colonnes et professions en lignes, lisible même avec toutes les spécialités (version 2)
    classes = list(piv.index)
    L = [titre, "", tete, "",
         "| | " + " | ".join(noms[k] for k in classes) + " |", "|" + "---|" * (len(classes) + 1),
         "| Intercommunalités | " + " | ".join(nombre(info.at[k, "territoires"]) for k in classes) + " |",
         "| Habitants | " + " | ".join(nombre(info.at[k, "population"]) for k in classes) + " |"]
    for x in piv.columns:
        L.append(f"| {C.lab.get(x, x)} | " + " | ".join(_indice(piv_tout.at[k, x]) for k in classes) + " |")
    groupe = C.prof["groupe"].to_dict()
    for g in [g for g in config.GROUPES_SPECIALITES + [config.MEDECIN_AUTRE[2]] if any(groupe.get(x) == g for x in decrites)]:
        L.append(f"| **{g}, à titre descriptif, sans servir à former les groupes** |" + " |" * len(classes))
        for x in [x for x in decrites if groupe.get(x) == g]:
            nom = "Médecin d'une autre spécialité" if x == config.MEDECIN_AUTRE[0] else C.lab.get(x, x)
            L.append(f"| {nom} | " + " | ".join(_indice(piv_tout.at[k, x]) for k in classes) + " |")
    # lieux de soins décrits dans chaque groupe, sans servir à les former (décision du 12 octobre 2026)
    tl = C.R.get("typologie_lieux")
    tl = tl[tl["famille"] == fam] if isinstance(tl, pd.DataFrame) and len(tl) else None
    if tl is not None and len(tl):
        libl = {x[0]: x[1] for x in config.LIEUX_TYPES}
        types_l = list(dict.fromkeys(tl["type"]))
        ind = tl.pivot_table(index="type", columns="classe", values="indice_vs_national")
        km = tl.pivot_table(index="type", columns="classe", values="distance_mediane_km")
        L.append("| **Structures de soins pour 100 000 habitants, indice 100 pour la France (FINESS et ROR), à titre "
                 "descriptif** |" + " |" * len(classes))
        for x in types_l:
            L.append(f"| {libl.get(x, x)} | " + " | ".join(nombre(ind.at[x, k]) if k in ind else "" for k in classes) + " |")
        L.append("| **Distance médiane des habitants à la structure la plus proche, en km, à titre descriptif** |"
                 + " |" * len(classes))
        for x in types_l:
            L.append(f"| {libl.get(x, x)} | " + " | ".join(nombre(km.at[x, k], 1) if k in km else "" for k in classes)
                     + " |")
    L.append("")
    k0, p0 = piv.index[0], piv.columns[0]
    L += _comment_lire(
        # l'indice de la typologie se rapporte à la densité de toutes les intercommunalités réunies (analyses.typologie),
        # pas au repère « ensemble des intercommunalités » des fiches (audit du 30 novembre 2026, A10)
        "L'indice 100 est la densité de toutes les intercommunalités réunies. Un indice de 150 signifie une densité "
        "supérieure de moitié, un indice de 50 une densité deux fois plus faible.",
        f"Par exemple, dans le groupe « {noms[k0]} », l'indice des {pluriel(C.lab.get(p0, p0))} vaut "
        f"{nombre(piv.at[k0, p0])}. Le nom de chaque groupe résume ses indices, en dessous de 80 le groupe est dit "
        f"moins doté, au-dessus de 125 mieux doté, les bornes de la règle des couleurs. Quand il l'est pour toutes ou "
        "presque toutes les professions, ou quand deux groupes porteraient le même nom, le nom donne aussi l'écart de "
        "l'indice médian du groupe à la densité de toutes les intercommunalités réunies.",
        ("Les structures de soins et les distances, en bas du tableau, décrivent les groupes sans servir à les former, une structure "
         "n'étant pas une capacité. Détail dans typologie_lieux.csv." if tl is not None and len(tl) else ""))
    L += _plus_loin([
        "Analyse en composantes principales sur le logarithme des densités, centrées et réduites, puis k-moyennes "
        "sur les mêmes données (50 départs, graine fixe). Nombre de groupes choisi par la silhouette "
        f"moyenne entre 3 et 6 ({int(qq['classes'])} groupes, silhouette {nombre(qq['silhouette'], 2)}, groupes qui "
        f"réunissent {pct(qq['part_inertie_classes'])} des différences). Une silhouette inférieure à 0,25 signale des "
        "groupes peu séparés. "
        + (f"Stabilité des groupes, calcul refait sur 100 tirages des intercommunalités, indice de Jaccard de "
           f"{nombre(qq['stabilite_min'], 2)} à {nombre(qq['stabilite_max'], 2)} (au-dessus de 0,75, groupe stable, "
           "Hennig, 2007). " if "stabilite_min" in qq and qq["stabilite_min"] == qq["stabilite_min"] else "")
        + "Part des différences résumée par les axes, "
        + ", ".join(f"axe {i + 1} {pct(v)}" for i, v in enumerate(part[:4]))
        + ". Corrélation des professions avec les axes 1 et 2, "
        + ", ".join(f"{C.lab.get(x, x).lower()} {nombre(c.at[x, 1], 2)} et {nombre(c.at[x, 2], 2)}" for x in c.index)
        + ". Affectation de chaque intercommunalité dans typologie_affectation.csv."])
    return L


def _moran(C: Contexte):
    sp = C.R.get("spatial")
    if not isinstance(sp, pd.DataFrame) or not len(sp):
        return []
    t = sp[sp["niveau"] == "epci"].assign(libelle=lambda d: d["prof"].map(C.lab)).sort_values("moran_I", ascending=False)
    bas, haut = t.iloc[-1], t.iloc[0]
    L = ["### Ressemblance entre territoires voisins", "",
         f"L'indice de Moran entre intercommunalités va de {nombre(bas['moran_I'], 2)} pour les "
         f"{pluriel(bas['libelle'])} à {nombre(haut['moran_I'], 2)} pour les {pluriel(haut['libelle'])}."
         + (" Pour toutes les professions, les territoires voisins se ressemblent plus que le hasard ne le ferait."
            if (t["moran_I"] > 0).all() and (t["p_permutation"] < .05).all() else ""), "",
         _tableau(t, ["libelle", "moran_I"], ["Profession", "Indice de Moran (intercommunalités)"],
                  {"moran_I": lambda v: nombre(v, 2)}), ""]
    r = t.iloc[0]
    L += _comment_lire("L'indice de Moran i" + DEFINITIONS["moran"][1:],
                       f"Par exemple, l'indice de {nombre(r['moran_I'], 2)} pour les {pluriel(r['libelle'])} indique "
                       f"que les intercommunalités voisines ont souvent des densités proches.")
    t2 = sp.assign(libelle=lambda d: d["prof"].map(C.lab),
                   niveau=lambda d: d["niveau"].map({"epci": "Intercommunalités", "dep": "Départements"}))
    L += _plus_loin(["Indice de Moran sur le logarithme de la densité, voisinage par contiguïté, pondération "
                     "normalisée par ligne, p-valeur par 999 permutations.", "",
                     _tableau(t2, ["libelle", "niveau", "moran_I", "p_permutation"],
                              ["Profession", "Niveau", "I de Moran", "p"],
                              {"moran_I": lambda v: nombre(v, 2),
                               "p_permutation": lambda v: "< 0,001" if v < .001 else nombre(v, 3)})])
    return L


# ---------------------------------------------------------------- rapport complet
INTRO = ("Ce rapport s'appuie sur les répertoires publics des professionnels de santé et sur d'autres données "
         "publiques (INSEE, Assurance Maladie, Santé publique France). Il décrit l'offre de soins, il ne "
         "conclut pas. Toutes les analyses portent sur des territoires, jamais sur des personnes.")
LECTURE = ("Chaque partie commence par un résumé « En bref ». Chaque tableau est suivi d'un paragraphe « Comment "
           "lire ». Les détails techniques sont repliés sous « Pour aller plus loin ». Un glossaire termine le document.")


def graphique(nom):
    """Emplacement d'un graphique, invisible dans le Markdown, remplacé par la figure dans le site."""
    return [f"<!--GRAPHIQUE {nom}-->", ""]


def faire_varier(fenetre: str, famille: str, texte: str) -> list[str]:
    """Lien « Faire varier cette figure » vers la fenêtre d'Explorer qui refait la figure avec d'autres réglages
    (décision du 26 octobre 2026), réglé sur la famille du rapport, absent des PDF."""
    fam = "sm" if famille == SM else "sante"
    return [f'<p class="pas-imprime faire-varier"><a href="../../explorer.html#{fenetre}?fam={fam}">Faire varier cette '
            f"figure</a>, {texte}, dans Explorer.</p>", ""]


def ecrire(out, agg, ref, professions, insee, R, jour):
    """Écrit rapport.md (complet), rapport_sante_mentale.md et rapport_sante.md. Renvoie le texte des trois,
    pour le contrôle du langage."""
    C = Contexte(agg, ref, professions, R)
    C.externes = insee or {}
    ctxlab = indicateurs.libelles(insee)
    # chaque rapport suit le même ordre, l'offre, sa répartition, l'offre et le profil des habitants, l'offre et les
    # besoins, puis les profils d'intercommunalités (relecture du 8 octobre 2026, demande)
    intro_offre = "Combien de professionnels exercent, comment l'offre évolue et dans quels cadres elle s'exerce."
    intro_repart = "Comment l'offre se répartit entre les territoires, et à quelle distance des habitants."
    intro_profil = ("Ce qui accompagne la présence des professionnels dans les territoires. Ces liens décrivent des "
                    "territoires et ne disent pas ce qui cause la présence ou l'absence de l'offre.")
    partie_sm = (["## Santé mentale", "", "### En bref", ""]
                 + [f"- {p}" for p in _en_bref_sm(C, ctxlab)] + [""]
                 + _groupe("L'offre de soins en santé mentale", intro_offre, _panorama(C, SM), rapport_bases.evolution(C, SM), _age(C, SM),
                           _hopital(C), _lieux(C, SM), _public_cible(C, SM), _modes(C, SM), _porte(C, SM),
                           _statut_lits(C), _hors_temps_plein(C),
                           _exercice(C, SM),
                           cles=_cles(_cle_effectif(C, "psychologue"), _cle_effectif(C, "psychiatre"),
                                      _cle_structures(C, "lieu_cmp", "centres médico-psychologiques (CMP)"),
                                      _cle_evolution(C, "psychiatre")))
                 + _groupe("La répartition de l'offre sur le territoire", intro_repart, _gradient(C, SM), _entonnoir(C, SM),
                           _zones(C, SM), _acces(C, SM), _financier(C, SM),
                           cles=_cles(_cle_gini(C, "psychiatre"), _cle_combinaison(C), _cle_gradient(C, "psychologue"),
                                      _cle_acces(C, "psychiatre_liberal", "d'un psychiatre libéral")))
                 + _groupe("L'offre et le profil des habitants", intro_profil, _correlations(C, SM, ctxlab),
                           _vulnerabilite(C, ctxlab), _revenu(C, SM), rapport_bases.gwr_section(C), _retrait(C, SM),
                           cles=_cles(*(_cle_retrait(C, p) for p in CLES_RETRAIT[SM])))
                 + _recours(C, insee, ctxlab) + rapport_bases.ald(C, SM) + _besoins_spf(C, insee) + _enfance_handicap(C, SM)
                 + rapport_bases.allocations(C, SM) + _quadrants(C, ctxlab) + _gestes_jeunes(C)
                 + rapport_bases.offre_besoin_carte(C, insee, ctxlab)
                 + _loi_inverse(C, ctxlab) + rapport_bases.indicateurs_entre_eux(C, ctxlab) + _croisements(C, ctxlab, SM)
                 + _groupe("Addictologie", "L'offre de soins en addictologie, le recours aux soins et les consommations, "
                           "réunis au même endroit.", _addictologie(C, insee, ctxlab), cles=_cles_addicto(C))
                 + _typologie(C, "sm"))
    partie_sante = (["## Santé", "", "### En bref", ""]
                    + [f"- {p}" for p in _en_bref_sante(C, ctxlab)] + [""]
                    + _groupe("L'offre de soins générale", intro_offre, _panorama(C, SANTE), rapport_bases.evolution(C, SANTE), _age(C, SANTE),
                              _lieux(C, SANTE), _public_cible(C, SANTE), _modes(C, SANTE), _porte(C, SANTE),
                              _exercice(C, SANTE),
                              cles=_cles(_cle_effectif(C, "medecin_generaliste"), _cle_effectif(C, "pharmacien"),
                                         _cle_effectif(C, "masseur_kinesitherapeute"),
                                         _cle_evolution(C, "medecin_generaliste")))
                    + _groupe("La répartition de l'offre sur le territoire", intro_repart, _gradient(C, SANTE),
                              _entonnoir(C, SANTE), _zones(C, SANTE), _acces(C, SANTE), _financier(C, SANTE),
                              cles=_cles(_cle_gini(C, "medecin_generaliste"), _cle_sans(C, "pediatre"),
                                         _cle_gradient(C, "medecin_generaliste"),
                                         _cle_acces(C, "urgences", "d'un service d'urgences")))
                    + _groupe("L'offre et le profil des habitants", intro_profil, _correlations(C, SANTE, ctxlab),
                              _revenu(C, SANTE), _retrait(C, SANTE),
                              cles=_cles(*(_cle_retrait(C, p) for p in CLES_RETRAIT[SANTE])))
                    + _groupe("Maladies chroniques et handicap", "Ces indicateurs décrivent des personnes reconnues "
                              "malades ou en situation de handicap. Ils dépendent aussi du recours aux soins et ne "
                              "mesurent pas à eux seuls un besoin.", rapport_bases.ald(C, SANTE), _enfance_handicap(C, SANTE),
                              _croisements(C, ctxlab, SANTE, "###"))
                    + _typologie(C, "sante"))
    croisement = _croisement(C) + _chercheurs(C)

    versions = {
        "rapport.md": ([f"# {config.NOM_PROJET}, rapport du {date_longue(jour)}", "", INTRO, "",
                        "Il se lit en trois parties. La santé mentale vient d'abord, puis l'offre de soins générale, "
                        "puis un court croisement des deux. " + LECTURE, ""]
                       + partie_sm + partie_sante + croisement, None),
        "rapport_sante_mentale.md": ([f"# Offre de soins en santé mentale, rapport du {date_longue(jour)}", "", INTRO, "",
                                      "Ce rapport porte sur la santé mentale, puis croise brièvement avec l'offre de "
                                      "soins générale. Un rapport distinct porte sur la santé. " + LECTURE, ""]
                                     + partie_sm + croisement, SM),
        "rapport_sante.md": ([f"# Offre de soins en santé, rapport du {date_longue(jour)}", "", INTRO, "",
                              "Ce rapport porte sur l'offre de soins générale, puis croise brièvement avec la santé "
                              "mentale. Un rapport distinct porte sur la santé mentale. " + LECTURE, ""]
                             + partie_sante + croisement, SANTE),
    }
    textes = []
    for nom, (L, famille) in versions.items():
        L = L + _fin(insee, famille)
        texte = signe_moins("\n".join(L))
        (out / nom).write_text(texte, encoding="utf-8")
        textes.append(texte)
    return "\n".join(textes)


MENTION_ODBL = ("Ce document contient des informations issues de bases de l'Assurance Maladie (Cnam, data.ameli.fr, "
                "cartographie des pathologies, secteurs conventionnels, patients sans médecin traitant), mises à "
                "disposition sous "
                "[licence ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Les bases qui en dérivent sont publiées sous la "
                "même licence, dans les fichiers suffixés _odbl.")


def _IDENTIFIANTS() -> dict:
    """Libellé lisible de chaque identifiant technique qui peut paraître dans un contrôle publié."""
    d = {"epci": "intercommunalités", "dep": "départements", "reg": "régions", "had": "hospitalisation à domicile",
         "smr": "soins médicaux et de réadaptation", "maternite": "maternités", "pas_un_cmp": "n'est pas un CMP",
         "ferme": "fermée"}
    for p in config.PROFESSIONS + config.SPECIALITES_MEDECINS:
        d.setdefault(p[1], p[2].lower() if not p[2][:3].isupper() else p[2])
    for t in config.LIEUX_TYPES:
        d.setdefault(t[0].removeprefix("lieu_"), t[1].split(",")[0] if t[1].count("(") == t[1].split(",")[0].count("(")
                     else t[1])
        d.setdefault(t[0], d[t[0].removeprefix("lieu_")])
    d["cmp_adultes"], d["cmp_enfants"] = "CMP pour adultes", "CMP pour enfants et adolescents"
    return d


def _fr_controle(texte) -> str:
    """Nombres d'un contrôle ou d'une note écrits en français (« 2 497 », « 0,7 % »), sans toucher aux identifiants de
    neuf chiffres ou plus (numéros FINESS, SIREN) ni aux années (relecture du 17 novembre 2026)."""
    from .util import entier_fr
    s = str(texte)
    # identifiants techniques remplacés par leurs libellés (« pas_un_cmp », « cmp_adultes », « medecin_generaliste »,
    # « epci »), relecture du 17 novembre 2026
    s = re.sub(r"(?<![\w/.:])[a-z]+(?:_[a-z0-9]+)+(?![\w/.])|(?<![\w/.:])(?:epci|dep|reg|had|smr|maternite)(?![\w/.])",
               lambda m: _IDENTIFIANTS().get(m.group(), m.group()), s)
    # identifiants d'un seul mot écrits sans accent (« pedopsychiatre »), et « ferme » suivi de son nombre
    simples = {p[1]: p[2].lower() for p in config.PROFESSIONS + config.SPECIALITES_MEDECINS
               if "_" not in p[1] and p[1] != p[2].lower()}
    if simples:
        s = re.sub(r"(?<![\w/.])(?<!édecin )(" + "|".join(map(re.escape, simples)) + r")(?![\w/.])",
                   lambda m: simples[m.group()], s)   # « Médecin interniste » reste tel quel
    s = re.sub(r"\bferme (\d)", r"fermée \1", s)
    s = re.sub(r"(?<=\S); ", " ; ", s)   # espace avant le point-virgule (relecture du 19 décembre 2026)
    # accords : « 1 départements », « 0 régions », « 2B 0 pour 1 »
    for sing, plur, aucun in (("département", "départements", "aucun"), ("région", "régions", "aucune"),
                              ("intercommunalité", "intercommunalités", "aucune"), ("commune", "communes", "aucune")):
        s = re.sub(rf"(?<![\d,])\b1 {plur}\b", f"1 {sing}", s)
        s = re.sub(rf"(?<![\d,])\b0 {plur}\b", f"{aucun} {sing}", s)
    s = re.sub(r"(?<![\d,])\b0 pour (\d)", r"aucune pour \1", s)
    s = re.sub(r"(\d)\.(\d+)\s?%", r"\1,\2 %", s)                 # « 97.3% »
    s = re.sub(r"(\d)\s?%", "\\1\u00a0%", s)                      # « 0,7% »
    # entiers de 4 à 8 chiffres, hors décimales, années (1900 à 2099) et identifiants de 9 chiffres ou plus
    def milliers(m):
        n = m.group()
        # un nombre de quatre chiffres suivi d'un nom (« 1944 entités juridiques ») est un compte, pas une année
        suivi = re.match(r"\s+([a-zéèêàç]+)", m.string[m.end():])
        avant = re.search(r"([a-zéèêàç']+)\s+$", m.string[:m.start()])
        annee = avant is not None and avant.group(1) in {"en", "année", "années", "millésime", "de", "depuis", "à",
                                                          "et", "au", "fin", "début", "d'", "l'an", "janvier", "juin",
                                                          "décembre", "mars", "octobre", "novembre", "septembre"}
        compte = (not annee and suivi is not None
                  and suivi.group(1) not in {"et", "à", "ou", "au", "puis", "contre", "sur", "pour", "dans", "en", "par"})
        return n if len(n) == 4 and 1900 <= int(n) <= 2099 and not compte else entier_fr(int(n))
    return re.sub(r"(?<![\d,.\-–/])\d{4,8}(?!\d|[,.]\d|[\-–/]\d)", milliers, s)


def _date(d) -> str:
    """Date longue quand la date est au format AAAA-MM-JJ, sinon telle quelle."""
    import re
    return date_longue(d) if re.match(r"^\d{4}-\d{2}-\d{2}", str(d)) else str(d)


def ligne_source(e) -> str:
    """Référence d'une source du journal, avec lien vers la page du jeu de données, producteur, licence et date."""
    nom = f"[{e.source}]({e.page or e.url})" if (getattr(e, "page", "") or e.url) else e.source
    morceaux = [x for x in (getattr(e, "producteur", ""), getattr(e, "licence", ""),
                            f"données du {_date(e.date_donnees)}" if e.date_donnees else "") if x]
    return f"- {nom}" + (", " + ", ".join(morceaux) if morceaux else "") + "."


def _fin(insee, famille):
    """Sources, précautions et glossaire, filtrés selon la famille du rapport (None pour le rapport complet)."""
    L = ["## Sources et contrôles", "",
          "Les libellés de certaines nomenclatures officielles (FINESS, secteurs du RPPS) sont remplacés à "
          "l'affichage par des formulations respectueuses des personnes, en gardant les sigles d'usage. La table "
          "de correspondance est publiée avec les résultats (libelles.csv), et les fichiers CSV gardent les deux "
          "libellés.", ""]
    for e in [e for e in JOURNAL.entrees if e.statut != "ignoré"]:
        L.append(ligne_source(e) + (f" {_fr_controle(e.detail[0].upper() + e.detail[1:].rstrip('.'))}." if e.detail and e.statut == "ok" else
                                    " Non disponible dans cette version." if e.statut != "ok" else ""))
    L.append("")
    if insee and indicateurs.odbl(insee):
        L += [MENTION_ODBL, ""]
    L += _plus_loin([f"- {nom}, {_fr_controle(res)}" for nom, res in controles_publics(JOURNAL.controles)])

    # les précautions de lecture tiennent d'un seul tenant : le glossaire qui suit commence sur une page nouvelle, et
    # leur dernière ligne pouvait tomber seule sur une page presque vide (PDF du 30 octobre 2026)
    L += ["## Précautions de lecture", "", '<div class="ensemble" markdown="1">', "", DEFINITIONS["rpps"], "",
          "Un professionnel qui exerce dans plusieurs territoires compte dans chacun, mais une seule fois pour la "
          "France entière. Les effectifs attendus comparent des territoires semblables et ne disent rien d'un "
          "besoin de soins. Les psychologues, psychiatres et autres professions sont présentés côte à côte, sans "
          "être additionnés, car ils ne sont pas interchangeables.", "", "</div>", ""]

    garder = lambda fam: famille is None or not fam or fam == famille  # noqa: E731
    L += ["## Glossaire", ""]
    for _id, terme, definition, fam in GLOSSAIRE:
        if garder(fam):
            L += [f"**{terme}.** {definition}", ""]
    L += ["### Indicateurs de contexte", ""]
    defs = [f"**{d['label']}** ({d['unite']}). {d['explication']} Source, {d['source']}."
            for d in indicateurs.liste(insee) if garder(d["famille"])]
    fin = ["Millésimes INSEE, " + ", ".join(sorted({str(v) for v in insee["millesimes"].values() if v})) + "."] if insee else []
    # les deux dernières définitions et les millésimes restent sur une même page : l'annexe commence sur une page
    # nouvelle, et la fin du glossaire pouvait tomber seule sur une page presque vide (PDF du 29 octobre 2026)
    for x in defs[:-2]:
        L += [x, ""]
    L += ['<div class="ensemble" markdown="1">', ""]
    for x in defs[-2:] + fin:
        L += [x, ""]
    L += ["</div>", ""]
    return L
