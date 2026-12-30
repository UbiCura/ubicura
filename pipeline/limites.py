"""Limites connues des données (config.LIMITES), mises en forme pour les rapports, la page méthode et le site.
Chaque limite est dite là où la donnée est montrée, avec un lien vers la source qui l'établit."""
from __future__ import annotations

from . import config


def cle(identifiant: str) -> str | None:
    """Clé de config.LIMITES pour un indicateur, une profession (« prof:psychologue ») ou « route »."""
    if identifiant in config.LIMITES:
        return identifiant
    for debut, k in config.LIMITES_ALIAS.items():
        if identifiant.startswith(debut):
            return k
    return None


def sources_md(L: dict) -> str:
    return ", ".join(f"[{t}]({u})" for t, u in L["sources"])


A_SAVOIR = "**À savoir.** "


def phrase_md(identifiants, code: str | None = None) -> str:
    """Texte Markdown des limites des indicateurs donnés, chacune suivie de ses sources, sans doublon."""
    vues, textes, sources = set(), [], {}
    for i in identifiants:
        k = cle(i)
        if not k or k in vues:
            continue
        vues.add(k)
        L = config.LIMITES[k]
        t = L["texte"]
        if code and code in L.get("territoires", {}):
            t += " " + L["territoires"][code]
        textes.append(t)
        for titre, url in L["sources"]:
            sources.setdefault(url, titre)
    if not textes:
        return ""
    return A_SAVOIR + " ".join(textes) + (" Sources, " if len(sources) > 1 else " Source, ") + \
        ", ".join(f"[{t}]({u})" for u, t in sources.items()) + "."


# nom lisible de chaque limite, pour la page méthode
NOMS = {"age_drees": "Âge des professionnels", "taux_depassement": "Dépassements d'honoraires facturés",
        "suicides": "Décès par suicide", "hospit_gestes_auto_infliges": "Hospitalisations pour geste auto-infligé",
        "hospit_gestes_auto_infliges_moins18": "Hospitalisations pour geste auto-infligé, moins de 18 ans",
        "urgences_gestes_auto_infliges": "Passages aux urgences pour geste auto-infligé",
        "prof:infirmier": "Infirmiers", "perimetre_elargi": "Santé mentale, périmètre élargi",
        "prof:esm_infirmier": "Infirmiers des établissements psychiatriques (périmètre élargi)", "prof:psychiatre": "Psychiatres, lieu d'exercice", "prof:pedopsychiatre": "Pédopsychiatres, définition",
        "prof:psychologue": "Psychologues", "route": "Temps de trajet par la route",
        "sae": "Psychiatrie à l'hôpital (SAE)", "ald": "Affections de longue durée",
        "sae_etp_psychologues": "Psychologues à l'hôpital, déclarations écartées (SAE)",
        "caf": "Allocations de la CAF", "ase": "Aide sociale à l'enfance, mesures comptées", "evolution": "Évolution depuis 2016 (séries de la DREES)",
        "mayotte": "Mayotte", "prof:medecin_travail": "Médecins du travail",
        "prof:medecin_sante_publique": "Médecins de santé publique", "prof:orthophoniste": "Orthophonistes, tous les âges",
        "prof:psychomotricien": "Psychomotriciens, tous les âges",
        "lieux": "Structures de soins, FINESS et ROR réunis",
        # noms qui manquaient : la page Méthode montrait « file_active », « addictions », « confirmation » (audit du
        # 12 novembre 2026)
        "file_active": "Patientèle des libéraux (file active)", "addictions": "Addictologie",
        "confirmation": "Confirmation des structures de soins",
        "route_psychiatrie_ambulatoire": "Temps de route vers la psychiatrie ambulatoire",
        # Santé publique France, santé mentale (12 novembre 2026)
        "episode_depressif_declare": "Épisode dépressif déclaré (Baromètre 2024)",
        "trouble_anxieux_generalise": "Trouble anxieux généralisé (Baromètre 2024)",
        "satisfaction_vie": "Satisfaction de la vie actuelle (Baromètre 2024)",
        "pensees_suicidaires_declarees": "Pensées suicidaires déclarées (Baromètre 2024)",
        "tentative_suicide_vie_declaree": "Tentative de suicide déclarée (Baromètre 2024)",
        "alcool_depassement_reperes": "Dépassement des repères d'alcool (Baromètre 2024)",
        "tabac_quotidien": "Tabac quotidien (Baromètre 2021)",
        "deces_attribuables_tabac": "Décès attribuables au tabac",
        "entretien_postnatal_precoce": "Entretien postnatal précoce",
        # lot SSMSI et DILA (relecture du 19 décembre 2026, la page Méthode montrait « victimes », « aide_victimes »)
        "victimes": "Victimes de violences enregistrées (SSMSI)",
        "aide_victimes": "Lieux d'aide aux victimes (annuaire de la DILA)"}


def specialites_salariees(national, professions) -> dict:
    """Précision « exercice surtout salarié » pour chaque spécialité médicale dont moins d'un tiers des médecins exercent
    en libéral (config.SEUIL_LIBERAL_SPECIALITE, validé le 11 octobre 2026), calculée sur l'effectif
    national de l'exécution. Ajoutée à config.LIMITES, elle suit le chiffre partout où il est montré. Pour une
    spécialité comptée sur la seule spécialité ordinale (config.SPECIALITE_ORDINALE_SEULE, gériatre et urgentiste), le
    texte de la spécialité ordinale suit, puisque cette limite masque toute autre écrite plus tard (audit du 16 décembre
    2026)."""
    if national is None or professions is None or not len(national):
        return {}
    t = national.pivot_table(index="prof", columns="mode", values="n", aggfunc="sum")
    groupes = set(config.GROUPES_SPECIALITES) - {config.G_PREV}
    sortie = {}
    for _, r in professions[professions["groupe"].isin(groupes)].iterrows():
        p = r["id"]
        if p not in t.index or not t.at[p, "all"]:
            continue
        part = (t.at[p, "lib"] if "lib" in t.columns and t.at[p, "lib"] == t.at[p, "lib"] else 0) / t.at[p, "all"]
        if part < config.SEUIL_LIBERAL_SPECIALITE:
            sortie[f"prof:{p}"] = {
                "risque": "exercice surtout salarié",
                "texte": (f"Pour cette spécialité ({r['libelle'].lower()}), {round(part * 100)} % seulement des médecins "
                          "exercent en libéral. La plupart sont salariés, le plus souvent à l'hôpital, si bien que leur "
                          "densité par territoire montre surtout où se trouvent les établissements, pas l'accès des "
                          "habitants, qui consultent souvent dans un territoire voisin.")
                         + (" " + config.SPECIALITE_ORDINALE_SEULE[p] if p in config.SPECIALITE_ORDINALE_SEULE else ""),
                "sources": [config.SRC_RPPS], "nom": f"{r['libelle']}, exercice surtout salarié"}
    # spécialité ordinale seule sans exercice surtout salarié ni limite écrite : sa limite propre
    libs = professions.drop_duplicates("id").set_index("id")["libelle"]
    for p, texte in config.SPECIALITE_ORDINALE_SEULE.items():
        if f"prof:{p}" not in sortie and f"prof:{p}" not in config.LIMITES and p in libs.index:
            sortie[f"prof:{p}"] = {"risque": "champ limité", "texte": texte, "sources": [config.SRC_RPPS],
                                   "nom": f"{libs[p]}, spécialité ordinale seule"}
    return sortie


def phrase_specialites_md(cles) -> str:
    """Les limites des spécialités, réunies en un seul paragraphe « À savoir », une phrase pour toutes les spécialités
    surtout salariées (avec leur part en libéral) plutôt qu'une phrase répétée par spécialité, puis les autres."""
    import re
    sal, autres = [], []
    for k in cles:
        L = config.LIMITES.get(k)
        if not L:
            continue
        m = re.search(r"\(([^)]+)\), (\d+) %", L["texte"]) if L["risque"] == "exercice surtout salarié" else None
        (sal if m else autres).append((k, m))
    texte = ""
    if sal:
        liste = ", ".join(f"{m.group(1)} {m.group(2)} %" for _k, m in sal)
        texte = (f"Pour certaines spécialités, moins d'un tiers des médecins exercent en libéral ({liste}). La plupart "
                 "sont salariés, le plus souvent à l'hôpital, si bien que leur densité par territoire montre surtout où "
                 "se trouvent les établissements, pas l'accès des habitants, qui consultent souvent dans un territoire "
                 f"voisin. Source, [{config.SRC_RPPS[0]}]({config.SRC_RPPS[1]}).")
    reste = phrase_md([k for k, _m in autres])
    if reste:
        texte = (texte + " " + reste[len(A_SAVOIR):]) if texte else reste[len(A_SAVOIR):]
    return A_SAVOIR + texte if texte else ""


# limites dont le texte est refait à chaque exécution à partir d'un calcul (écarts aux séries de la DREES,
# concordance.limite_psychologues), relu depuis site_data.json quand le site est refait seul
CALCULEES = {"prof:psychologue"}


def completer(extra: dict | None) -> None:
    """Ajoute à config.LIMITES les limites calculées à l'exécution (spécialités surtout salariées), relues depuis
    site_data.json quand le site est reconstruit seul, et reprend le texte des limites refaites par un calcul."""
    for k in CALCULEES & set(extra or {}):
        if k in config.LIMITES and extra[k].get("texte"):
            config.LIMITES[k] = dict(config.LIMITES[k], texte=extra[k]["texte"])
            if extra[k].get("court"):
                config.LIMITES_COURT[k] = extra[k]["court"]
    for k, L in (extra or {}).items():
        if k not in config.LIMITES:
            config.LIMITES[k] = {c: L[c] for c in ("risque", "texte", "sources", "nom") if c in L and L[c] != k} | (
                {"territoires": L["territoires"]} if L.get("territoires") else {})


def nom(k: str) -> str:
    """Nom lisible d'une limite : celui de NOMS, sinon celui qu'elle porte (limites posées à l'exécution, lits sans
    activité de la SAE, 15 décembre 2026), sinon sa clé."""
    return NOMS.get(k) or (config.LIMITES.get(k) or {}).get("nom") or k


def tableau() -> list[dict]:
    """Une ligne par limite, pour la page méthode."""
    return [{"cle": nom(k), "risque": L["risque"], "texte": L["texte"],
             "sources": [{"titre": t, "url": u} for t, u in L["sources"]]} for k, L in config.LIMITES.items()]
