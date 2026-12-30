"""Configuration centrale. Tout ce qui peut changer côté producteurs de données est ici."""
import os
from pathlib import Path

# OFFRE_SOINS_RACINE permet de travailler dans un autre dossier (tests, plusieurs jeux de données)
RACINE = Path(os.environ.get("OFFRE_SOINS_RACINE") or Path(__file__).resolve().parent.parent)
DONNEES = RACINE / "donnees"
BRUT = DONNEES / "brut"            # fichiers téléchargés, tels quels
INTER = DONNEES / "intermediaire"  # tables nettoyées (parquet)
RESULTATS = RACINE / "resultats"   # sorties datées + historique
# version qui attend sa publication : le site la construit et la tâche planifiée passe son tour (18 décembre 2026)
VERSION_EN_ATTENTE = DONNEES / "version_en_attente.json"

USER_AGENT = "offre-soins-pipeline/1.0 (recherche, contact via data.gouv)"
DATAGOUV_API = "https://www.data.gouv.fr/api/1/datasets/{}/"

# Durée pendant laquelle un fichier téléchargé est réutilisé sans être retéléchargé (jours)
CACHE_JOURS = {"rpps": 7, "finess": 30, "insee": 90, "ref": 90, "contours": 365, "complements": 30, "ameli": 30, "odisse": 30,
               "acces_route": 90, "apl": 90, "drees_isd": 30, "sae": 30,
               "drees_demographie": 30, "ald": 30, "caf": 30, "insee_estimations": 90, "ror": 7,
               # annuaire de la DILA, tenu à jour chaque jour, relu chaque semaine (lot SSMSI, 18 décembre 2026)
               "dila": 7}

# familles d'offre (voir la section Professions plus bas)
SANTE_MENTALE, SANTE = "Santé mentale", "Santé"

# ---------------------------------------------------------------- RPPS
RPPS_DATASET = ("annuaire-sante-extractions-des-donnees-en-libre-acces-des-"
                "professionnels-intervenant-dans-le-systeme-de-sante-rpps")
# Motifs recherchés dans le titre, l'URL ou le nom de fichier de chaque ressource.
# Si aucun ne correspond, repli sur l'ordre de taille (activité > diplômes > savoir-faire).
RPPS_RESSOURCES = {
    "activite": r"personne.?activit",
    "diplomes": r"dipl",
    "savoirfaire": r"savoir.?faire",
}

# ---------------------------------------------------------------- FINESS
# Le flux historique est gelé depuis mai 2026, Finess+ le remplace.
FINESS_NOUVEAU = "finess-structures-1"
# Activités de soins autorisées et exercées par établissement géographique, flux FINESS+ « FINESS - Activités » de
# l'ANS, https://www.data.gouv.fr/datasets/finess-activites-1 (lu par l'API de data.gouv.fr le 16 novembre 2026,
# Licence Ouverte 2.0, fichier quotidien et instantané mensuel) ; module pipeline/sources/finess_activites.py
FINESS_ACTIVITES = "finess-activites-1"
FINESS_HISTORIQUE = "53699569a3a729239d2046eb"
# Colonnes du flux historique (fichier sans en-tête, section "structureet")
FINESS_COLONNES_HISTO = [
    "section", "nofinesset", "nofinessej", "rs", "rslongue", "complrs", "compldistrib",
    "numvoie", "typvoie", "voie", "compvoie", "lieuditbp", "commune", "departement",
    "libdepartement", "ligneacheminement", "telephone", "telecopie", "categetab",
    "libcategetab", "categagretab", "libcategagretab", "siret", "codeape", "codemft",
    "libmft", "codesph", "libsph", "dateouv", "dateautor", "maj", "numuai",
]

# ---------------------------------------------------------------- Référentiel géographique
# Version publiée du paquet, résolue par le registre npm (dernière version et date de publication), puis figée
# dans l'adresse des fichiers pour que la version lue soit toujours consignée (vérifié le 5 octobre 2026,
# version 6.0.0 du 9 mars 2026, populations municipales 2023).
REF_REGISTRE = "https://registry.npmjs.org/@etalab%2fdecoupage-administratif"
REF_BASE = "https://cdn.jsdelivr.net/npm/@etalab/decoupage-administratif@{version}/data/{nom}.json"
REF_FICHIERS = ["communes", "epci", "departements", "regions"]
DEPS_DROM = {"971", "972", "973", "974", "976"}

# ---------------------------------------------------------------- INSEE
INSEE_PAGE_DOSSIER = "https://www.insee.fr/fr/statistiques/5359146"
# Depuis 2026 l'INSEE publie le dossier complet au format long (une ligne par territoire, tableau,
# mesure et année). Chaque variable est désignée par son tableau (ID_TAB) et un motif sur le code
# de mesure (TAB_MEASURE). Plusieurs mesures correspondant au motif sont additionnées. L'année la
# plus récente est retenue. Codes relevés dans le fichier du 3 octobre 2026 (recensement 2023,
# revenus 2023).
INSEE_MESURES = {
    "pop": ("POP_T1", r"^POP$"),
    "pop0014": ("POP_T1", r"^POP_AGE_Y_LT15$"),
    "pop1524": ("POP_T1", r"^POP_AGE_Y15T24$"),
    "pop6579": ("POP_T1", r"^POP_AGE_Y65T79$"),
    "pop80p": ("POP_T1", r"^POP_AGE_Y_GE80$"),
    "superf": ("POP_T2", r"^SUP$"),
    # femmes de 15 à 39 ans, public des maternités (population concernée, 9 novembre 2026) ; le dossier complet publie
    # les femmes par tranches 15-24, 25-39, 40-54 ans, pas 15-49 ans
    "f1524": ("POP_T4", r"^POP_SEX_F_AGE_Y15T24$"),
    "f2539": ("POP_T4", r"^POP_SEX_F_AGE_Y25T39$"),
    # naissances cumulées entre les deux derniers recensements, au domicile de la mère : public des maternités et de la
    # PMI (relecture indépendante du 9 novembre 2026, meilleur public disponible à la commune)
    "naissances": ("POP_T3", r"^BRTH$"),
    "med": ("REV_T1", r"^MED_SL$"),
    "tp60": ("REV_T1", r"^PR_MD60$"),
    "chom": ("EMP_T4", r"^POP_EMPSTA_ENQ_2_AGE_Y15T64$"),
    "act": ("EMP_T4", r"^POP_EMPSTA_ENQ_1T2_AGE_Y15T64$"),
    "pop15p": ("POP_T7", r"^POP_AGE_Y_GE15$"),
    "cs3": ("POP_T7", r"^POP_AGE_Y_GE15_PCS_3$"),
    "cs6": ("POP_T7", r"^POP_AGE_Y_GE15_PCS_6$"),
    "fam": ("FAM_T3", r"^NBFAM$"),
    "fammono": ("FAM_T3", r"^NBFAM_TFN_1$"),
    "pseul": ("FAM_G2", r"^ONEPERS_AGE_.*_NOC_P1$"),
    "popmen15p": ("FAM_G2", r"^DWELLINGS_POPSIZE_AGE_"),
}
# Vulnérabilité psychosociale (chantier 5, demande du 4 octobre 2026). Mêmes règles de lecture,
# codes relevés le 4 octobre 2026. Ces indicateurs entrent dans les croisements mais pas dans le modèle de
# l'effectif attendu (sans accord).
INSEE_MESURES.update({
    "pop1564": ("EMP_T1", r"^POP_AGE_Y15T64$"),
    "occupes1564": ("EMP_T1", r"^POP_EMPSTA_ENQ_1_AGE_Y15T64$"),
    "salaire": ("SAL_T1", r"^SALAIRE_NET_EQTP_MENSUEL_MOYENNE$"),
    "sans_diplome": ("FOR_T3", r"^POP_EDUC_001T100_RP$"),
    "non_scolarises": ("FOR_T3", r"^POP$"),
    "emplois_precaires": ("ACT_T2", r"^POP_SEX_[MF]_AGE_Y_GE15_EMPFORM_22T27_EMPSTA_ENQ_1$"),
    "actifs_occupes": ("ACT_T2", r"^POP_SEX_[MF]_AGE_Y_GE15_EMPSTA_ENQ_1$"),
    "suroccupes": ("LOG_T7", r"^DWELLINGS_OCC_IND_\w+_OVER_OCC$"),
    "logements_occupation": ("LOG_T7", r"^DWELLINGS_OCC_IND_"),
    "seuls80": ("FAM_G2", r"^ONEPERS_AGE_Y_GE80_NOC_P1$"),
    "menages80": ("FAM_G2", r"^DWELLINGS_POPSIZE_AGE_Y_GE80$"),
    "locataires_hlm": ("LOG_T10", r"^DWELLINGS_OCS_DW_MAIN_TSH_221$"),
    "residences_principales": ("LOG_T10", r"^DWELLINGS_OCS_DW_MAIN_TSH_(100|200|300)$"),
    "minima_sociaux": ("REV_T2", r"^S_SOC_BEN_DI_MIN_SOC$"),
})
CONTEXTE_VULNERABILITE = [
    ("taux_emploi", "Taux d'emploi des 15-64 ans", "%", "occupes1564", "pop1564"),
    # salaire au lieu de travail, salariés du privé, depuis le millésime 2023 (INSEE, page 9035813, relue le 16 décembre
    # 2026) : il décrit les emplois situés dans le territoire, pas ses habitants (audit du 16 décembre 2026, D1)
    ("salaire_moyen", "Salaire net mensuel moyen des emplois privés du territoire", "€", "salaire", None),
    ("part_sans_diplome", "Part des personnes sans diplôme", "%", "sans_diplome", "non_scolarises"),
    ("part_emplois_precaires", "Part des emplois à durée limitée", "%", "emplois_precaires", "actifs_occupes"),
    ("part_logements_suroccupes", "Part des logements suroccupés", "%", "suroccupes", "logements_occupation"),
    ("part_80p_seuls", "Part des 80 ans et plus vivant seuls", "%", "seuls80", "menages80"),
    ("part_logement_social", "Part des ménages locataires d'un logement social", "%", "locataires_hlm",
     "residences_principales"),
    ("part_minima_sociaux", "Part des minima sociaux dans le revenu disponible", "%", "minima_sociaux", None),
]
GROUPE_VULNERABILITE = "Vulnérabilité psychosociale"

# Ancien format large (archives datées de la même page), utilisé en repli. Expressions régulières
# sur les noms de colonnes, millésime le plus récent retenu.
INSEE_VARIABLES = {
    "pop": r"^P(\d\d)_POP$",
    "pop0014": r"^P(\d\d)_POP0014$",
    "pop1524": r"^P(\d\d)_POP1524$",
    "pop80p": r"^P(\d\d)_POP80P$",
    "superf": r"^SUPERF$",
    "med": r"^MED(\d\d)$",
    "tp60": r"^TP60(\d\d)$",
    "chom": r"^P(\d\d)_CHOM1564$",
    "act": r"^P(\d\d)_ACT1564$",
    "pop15p": r"^C(\d\d)_POP15P$",
    "cs3": r"^C(\d\d)_POP15P_CS3$",
    "cs6": r"^C(\d\d)_POP15P_CS6$",
    "fam": r"^C(\d\d)_FAM$",
    "fammono": r"^C(\d\d)_FAMMONO$",
    "pseul": r"^P(\d\d)_POP15P_PSEUL$",
    "popmen15p": r"^P(\d\d)_POP15P$",
}
# Indicateurs de contexte dérivés (id, libellé, unité, numérateur, dénominateur ou None si lu directement)
CONTEXTE = [
    ("densite_pop", "Densité de population", "hab./km²", "pop", "superf"),
    ("part_0_14", "Part des moins de 15 ans", "%", "pop0014", "pop"),
    ("part_15_24", "Part des 15-24 ans", "%", "pop1524", "pop"),
    ("part_65_79", "Part des 65-79 ans", "%", "pop6579", "pop"),
    ("part_80p", "Part des 80 ans et plus", "%", "pop80p", "pop"),
    ("revenu_median", "Niveau de vie médian", "€", "med", None),
    ("taux_pauvrete", "Taux de pauvreté", "%", "tp60", None),
    ("taux_chomage", "Taux de chômage des 15-64 ans", "%", "chom", "act"),
    ("part_cadres", "Part des cadres parmi les 15 ans et plus", "%", "cs3", "pop15p"),
    ("part_ouvriers", "Part des ouvriers parmi les 15 ans et plus", "%", "cs6", "pop15p"),
    ("part_monoparentales", "Part des familles monoparentales", "%", "fammono", "fam"),
    ("part_seuls", "Part des 15 ans et plus vivant seuls", "%", "pseul", "popmen15p"),
]

# ---------------------------------------------------------------- Assurance Maladie, cartographie des pathologies
# Jeu data.gouv et API data.ameli.fr vérifiés le 3 octobre 2026 (CNAM, licence ODbL, mise à jour du
# 6 juillet 2026, années 2015 à 2024, 5,8 millions de lignes). Seules les lignes utiles sont demandées
# à l'API (filtre sur le code « top »). Licence ODbL, partage à l'identique, les indicateurs qui en
# dérivent sont écrits dans des fichiers à part.
AMELI_DATAGOUV = "effectif-de-patients-par-pathologie-sexe-classe-dage-et-territoire-departement-region"
AMELI_API = "https://data.ameli.fr/api/explore/v2.1/catalog/datasets/effectifs"
AMELI_LICENCE = "ODbL"
# code top, identifiant, libellé d'affichage, explication. Libellé officiel conservé dans les fichiers. La prévalence
# rapporte les patients à la population de la cartographie (champ npop), bénéficiaires de tous régimes qui ont eu au
# moins une prestation remboursée ou un séjour dans l'année, pas aux habitants (fiche du jeu « effectifs » relue le
# 16 décembre 2026 ; audit du 16 décembre 2026, D4 : 70 % des habitants en Guyane, 86 % en Moselle).
AMELI_INDICATEURS = [
    ("PSY_CAT_CAT", "pec_troubles_psy", "Personnes prises en charge pour troubles psychiques",
     "Part des personnes prises en charge par l'Assurance Maladie pour un trouble psychique repéré (hospitalisation, "
     "affection de longue durée ou traitement caractéristique), tous troubles confondus, parmi celles qui ont eu au "
     "moins un soin remboursé ou un séjour à l'hôpital dans l'année, tous régimes (population de la cartographie de "
     "l'Assurance Maladie, plus petite que la population recensée, nettement en Guyane ou près des frontières)."),
    ("PSY_PSC_IND", "pec_psychotiques", "Personnes prises en charge pour troubles psychotiques",
     "Dont troubles psychotiques (schizophrénie et troubles apparentés)."),
    ("PSY_TNH_CAT", "pec_humeur", "Personnes prises en charge pour troubles névrotiques et de l'humeur",
     "Dont troubles de l'humeur (dépression, troubles bipolaires) et troubles anxieux."),
    ("PSY_DME_IND", "pec_deficience", "Personnes prises en charge pour déficience intellectuelle",
     "Dont déficience intellectuelle."),
    ("PSY_ADD_CAT", "pec_addictions", "Personnes prises en charge pour troubles addictifs",
     "Dont troubles liés à l'alcool, au tabac, au cannabis ou à d'autres substances."),
    ("PSY_ENF_IND", "pec_enfance", "Personnes prises en charge pour troubles débutant dans l'enfance",
     "Dont troubles psychiques apparus dans l'enfance (troubles du neurodéveloppement notamment)."),
    ("PSY_AUT_IND", "pec_autres_psy", "Personnes prises en charge pour d'autres troubles psychiques",
     "Dont autres troubles psychiques repérés."),
    ("TPS_CAT_EXC", "psychotropes", "Personnes sous traitement psychotrope sans trouble psychique repéré",
     "Part des personnes qui reçoivent régulièrement des médicaments psychotropes sans qu'un trouble psychique "
     "soit repéré par ailleurs, parmi celles qui ont eu au moins un soin remboursé ou un séjour à l'hôpital dans "
     "l'année, tous régimes (population de la cartographie de l'Assurance Maladie)."),
    ("TPS_ADR_EXC", "antidepresseurs", "Personnes sous antidépresseurs ou thymorégulateurs, sans trouble repéré",
     "Dont antidépresseurs ou thymorégulateurs."),
    ("TPS_ANX_EXC", "anxiolytiques", "Personnes sous anxiolytiques, sans trouble repéré", "Dont anxiolytiques."),
    ("TPS_HYP_EXC", "hypnotiques", "Personnes sous hypnotiques, sans trouble repéré", "Dont hypnotiques."),
    ("TPS_NLE_EXC", "neuroleptiques", "Personnes sous neuroleptiques, sans trouble repéré", "Dont neuroleptiques."),
]
AMELI_COUVERTURE_MIN = .95   # part des patients présente dans les cases d'âge pour standardiser
AMELI_DEPARTEMENTS_EXCLUS = ["976"]   # Mayotte, régime distinct et couverture très partielle
AMELI_REGIONS_EXCLUES = ["06"]        # Mayotte comme région
# Départements écartés de tous les croisements entre départements (corrélations, loi inverse des soins, concordance
# des besoins). Mayotte, faute de recensement exhaustif la population de référence y est incertaine, et les données
# de l'Assurance Maladie et de la CAF y sont absentes ou partielles. Règle écrite dans les rapports et l'atlas.
DEPARTEMENTS_EXCLUS_CROISEMENTS = ["976"]
# Territoires d'un seul tenant pour les distances au plus proche (structure ou professionnel). Une commune ne cherche
# que sur son territoire, l'Hexagone, la Corse ou chaque département d'outre-mer, jamais par-dessus la mer (Mayotte
# vers La Réunion jusqu'à 1 450 km, Guyane vers les Antilles, outre-mer vers l'Hexagone jusqu'à 9 000 km, note
# docs/note_valeurs_aberrantes_2026-10-28.md, 28 octobre 2026). Les îles proches des côtes restent avec leur
# territoire (Belle-Île, Marie-Galante). Sans structure de ce type sur le territoire, la distance reste vide. La Corse
# à part, confirmé le 28 octobre 2026.
ZONES_TERRESTRES = {"2A": "corse", "2B": "corse", "971": "971", "972": "972", "973": "973", "974": "974",
                    "976": "976"}
# Carte bivariée offre et besoin (audit 4.2), 3 tiers de l'offre (indigo) sur 3 tiers de l'indicateur (corail), les
# couleurs du fond clair des jetons --bv0 à --bv8 de style.css (le bleu et rouge de Joshua Stevens jusqu'au 5 novembre
# 2026). Indice offre x 3 + indicateur, du plus bas au plus haut.
BIVARIEE = ["#ACAAAC", "#B78A7E", "#AA614B", "#8688AF", "#8E6E7F", "#844D4C", "#595BA0", "#5F4975", "#583346"]  # indigo et corail, jetons --bv0 à --bv8 de style.css (8 décembre 2026)

# ---------------------------------------------------------------- Assurance Maladie, accès financier et médecin traitant
GROUPE_ACCES = "Accès financier et médecin traitant"
# Jeux data.ameli.fr vérifiés le 4 octobre 2026 (ODbL). Effectifs de libéraux par secteur conventionnel (1, 2 avec
# Optam, 2 sans Optam, non conventionnés), par spécialité, département et région, 2010 à 2024, mis à jour en février
# 2026. Part des patients en affection longue durée sans médecin traitant, par département et région, 2018 à 2025.
AMELI_SECTEURS_API = "https://data.ameli.fr/api/explore/v2.1/catalog/datasets/demographie-secteurs-conventionnels"
AMELI_ALD_API = "https://data.ameli.fr/api/explore/v2.1/catalog/datasets/patients-longueduree-annuelle"
# Montants des honoraires des libéraux par profession et territoire (département, région), ODbL, vérifié sur l'API le
# 28 octobre 2026 (« Professionnels de santé libéraux : montants des honoraires par territoire », mis à jour le
# 12 octobre 2026, années 2010 à 2025, mêmes libellés de profession que les secteurs conventionnels). Le taux de
# dépassement des libéraux de secteur 2 est repris tel que publié, même quand les montants sont « NS » ; il n'est pas
# publié sous AMELI_SECTEURS_EFFECTIF_MIN libéraux de secteur 2 (audit du 16 décembre 2026, D5).
AMELI_HONORAIRES_API = "https://data.ameli.fr/api/explore/v2.1/catalog/datasets/honoraires"
# spécialité dans le jeu (libellé exact), identifiant, libellé d'affichage, famille
AMELI_SECTEURS_PROFESSIONS = [
    ("Psychiatres", "psychiatre", "Psychiatres", SANTE_MENTALE),
    ("Pédiatres", "pediatre", "Pédiatres", SANTE),
    ("Médecins généralistes (hors médecins à expertise particulière - MEP)", "medecin_generaliste",
     "Médecins généralistes", SANTE),
    ("Gynécologues médicaux et obstétriciens", "gynecologue", "Gynécologues", SANTE),
    ("Ophtalmologues", "ophtalmologue", "Ophtalmologues", SANTE),
]
AMELI_SECTEURS_EFFECTIF_MIN = 5   # en dessous, la part n'est pas calculée pour le département (trop instable)
# Patientèle des libéraux par territoire, jeu « patientele » de data.ameli.fr, vérifié le 10 novembre 2026 par l'API
# (ODbL, données labellisées par l'Autorité de la statistique publique, années 2016 à 2025, mise à jour du 12 octobre
# 2026). File active moyenne, nombre moyen de patients différents vus dans l'année par un libéral dont le cabinet
# principal est dans le territoire ; patientèle « médecin traitant » moyenne des généralistes et des pédiatres. Méthode
# lue le 10 novembre 2026 sur https://data.ameli.fr/pages/data-professionnels-sante-liberaux-methode/
AMELI_PATIENTELE_API = "https://data.ameli.fr/api/explore/v2.1/catalog/datasets/patientele"
AMELI_PATIENTELE_PROFESSIONS = [
    ("Psychiatres", "psychiatre", "Psychiatres", SANTE_MENTALE),
    ("Médecins généralistes (hors médecins à expertise particulière - MEP)", "medecin_generaliste",
     "Médecins généralistes", SANTE),
    ("Pédiatres", "pediatre", "Pédiatres", SANTE),
    ("Gynécologues médicaux et obstétriciens", "gynecologue", "Gynécologues", SANTE),
    ("Ophtalmologues", "ophtalmologue", "Ophtalmologues", SANTE),
    ("Infirmiers", "infirmier", "Infirmiers", SANTE),
    ("Masseurs-kinésithérapeutes", "masseur_kinesitherapeute", "Masseurs-kinésithérapeutes", SANTE),
    ("Orthophonistes", "orthophoniste", "Orthophonistes", SANTE),
    ("Sages-femmes", "sage_femme", "Sages-femmes", SANTE),
    ("Ensemble des chirurgiens-dentistes", "chirurgien_dentiste", "Chirurgiens-dentistes", SANTE),
]

# ---------------------------------------------------------------- DREES, SAE, psychiatrie hospitalière
# Bases statistiques de la SAE, jeu 708 du portail de la DREES, vérifié le 4 octobre 2026 (Licence Ouverte, une
# archive 7z par millésime, SAE 2024 publiée le 17 décembre 2025, SAE 2025 en ligne le 4 novembre 2026, lue le 12 décembre
# 2026 : elle n'a plus la colonne CAP_HAD). Variables du bordereau PSY vérifiées dans le
# dictionnaire officiel (SAE2024_Dictionnaire des variables par bordereaux.xlsx). La discipline TOT est la somme de
# GEN, INF et PEN, on n'utilise que TOT pour les totaux.
SAE_API = "https://data.drees.solidarites-sante.gouv.fr/api/explore/v2.1/catalog/datasets/708_bases-statistiques-sae"
# les archives 2024 et 2025 s'appellent « ..._csv7z », sans le tiret bas (pièces jointes lues le 12 décembre 2026)
SAE_MOTIF = r"sae_(\d{4})_bases_statistiques_formats_sas_csv_?7z$"
GROUPE_HOPITAL_PSY = "Psychiatrie à l'hôpital (SAE)"
SAE_DEPARTEMENTS_OUTRE_MER = {"9A": "971", "9B": "972", "9C": "973", "9D": "974", "9F": "976"}
# une ligne de discipline de la SAE dont les ETP de psychologues dépassent 20 fois ceux des infirmiers et des psychiatres
# salariés de la même ligne, plus un, est une erreur de saisie (relecture du 11 décembre 2026 : 1 973 ETP à Digne pour
# 32 ETP d'infirmiers, 1 277 à Limoges pour moins d'un) ; la ligne suivante de la SAE 2023 est à 5,7, la médiane à 0,14
SAE_SEUIL_ETP_PSY = 20
# lits hors du temps plein déclarés sans activité (relecture du 14 décembre 2026 : Paul Guiraud, 31 lits
# d'appartement thérapeutique pour 10 journées dans l'année). Une ligne occupée à moins de SAE_OCCUPATION_MIN
# (journées / (lits x 365)) reste comptée, comme la source la déclare, mais un département dont plus de
# SAE_PART_SANS_ACTIVITE des lits d'une forme viennent de telles lignes porte le signal « ! » et sa limite.
# Occupation nationale en 2025 : 55 % en accueil familial, 58 % en appartement thérapeutique, 74 % en postcure, 84 % en
# centre de crise.
SAE_OCCUPATION_MIN = 0.05
SAE_PART_SANS_ACTIVITE = 0.30
# identifiant, discipline, variables additionnées, libellé, unité, dénominateur (tous ou moins15), explication
# population de l'INSEE (référentiel géographique), dénominateur des taux que le site calcule lui-même ; chaque module
# source qui divise par elle le dit dans la définition de l'indicateur (champ population), que le catalogue reprend
# (ligne de sources des repères de l'accueil, décision du 10 décembre 2026)
POPULATION_INSEE = "INSEE, population"
SAE_INDICATEURS = [
    ("sae_lits_psy", "TOT", ["CAP_HTP"], "Lits d'hospitalisation à temps plein en psychiatrie", "pour 100 000 habitants",
     "tous", "Lits installés au 31 décembre dans les établissements autorisés en psychiatrie, adultes et enfants, "
     "milieu pénitentiaire compris."),
    ("sae_places_jour_psy", "TOT", ["CAP_HDJ", "CAP_HDN"], "Places d'hospitalisation de jour ou de nuit en psychiatrie",
     "pour 100 000 habitants", "tous", "Places installées au 31 décembre en hôpital de jour ou de nuit, adultes et "
     "enfants, milieu pénitentiaire compris ; le tableau des soins hors du temps plein ne compte que les adultes et "
     "les enfants."),
    ("sae_cmp", "TOT", ["NB_CMP_SEUL"], "Centres médico-psychologiques (CMP)", "pour 100 000 habitants", "tous",
     "Nombre de CMP déclarés par les établissements, adultes et enfants."),
    # depuis la SAE 2022, les ETP sont des équivalents temps plein travaillés, en moyenne sur l'année, des seuls
    # salariés ; les libéraux ne sont comptés qu'en personnes (guide du bordereau PSY 2024, relu le 16 décembre 2026 ;
    # audit du 16 décembre 2026, R5)
    ("sae_etp_psychiatres", "TOT", ["ETPSAL_PKT"],
     "Psychiatres salariés en psychiatrie hospitalière, en équivalents temps plein",
     "ETP pour 100 000 habitants", "tous", "Équivalents temps plein travaillés, en moyenne sur l'année, des "
     "psychiatres salariés (hors internes) qui concourent à l'activité de psychiatrie de l'établissement. Les "
     "psychiatres libéraux qui y exercent ne sont pas comptés."),
    ("sae_etp_psychologues", "TOT", ["ETP_PSY"],
     "Psychologues salariés en psychiatrie hospitalière, en équivalents temps plein",
     "ETP pour 100 000 habitants", "tous", "Équivalents temps plein travaillés, en moyenne sur l'année, des "
     "psychologues salariés qui concourent à l'activité de psychiatrie de l'établissement. Les psychologues "
     "libéraux qui y exercent ne sont pas comptés."),
    ("sae_file_active", "TOT", ["FIL_TOT"], "Patients suivis en psychiatrie hospitalière (file active)",
     "pour 1 000 habitants", "tous", "Patients vus au moins une fois dans l'année par les services de psychiatrie, "
     "comptés une fois par établissement. Un patient suivi par deux établissements compte deux fois."),
    ("sae_infanto", "INF", ["CAP_HTP", "CAP_HDJ", "CAP_HDN"], "Lits et places en psychiatrie de l'enfant et de l'adolescent",
     # la psychiatrie de l'enfant et de l'adolescent suit les jeunes de 16 ans au plus (guide du bordereau PSY 2024) ;
     # le dossier complet de l'INSEE donne les moins de 15 ans, puis les 15 à 24 ans (audit du 16 décembre 2026, R6)
     "pour 100 000 moins de 15 ans", "moins15", "Lits d'hospitalisation à temps plein et places d'hôpital de jour ou "
     "de nuit installés en psychiatrie de l'enfant et de l'adolescent, additionnés, rapportés aux moins de 15 ans. "
     "Ces services suivent les jeunes jusqu'à 16 ans inclus, mais le dossier complet de l'INSEE utilisé ici donne "
     "les moins de 15 ans, puis les 15 à 24 ans : le taux est donc un peu plus haut que s'il était rapporté aux "
     "jeunes réellement suivis."),
]
# Soins de psychiatrie hors de l'hospitalisation à temps plein (maquette validée le 12 décembre 2026,
# prototypes/sae_2026-12-12/) : identifiant, variable, libellé de la ligne du tableau, libellé de l'indicateur, groupe
# du tableau (ce que la variable compte : lits, places ou actes). Lignes de la psychiatrie générale et de l'enfant et de l'adolescent (GEN et INF) : la ligne
# du milieu pénitentiaire porte dans la colonne des actes à domicile des actes faits en détention. Libellés et unités du
# guide de remplissage du bordereau PSY de la DREES (PSY_AR_2024.pdf, lu le 12 décembre 2026,
# https://www.sae.drees-faq.sante.gouv.fr/sites/sae.drees-faq.sante.gouv.fr/files/2025-01/PSY_AR_2024.pdf) : colonnes A
# à E des lignes 6 à 9 en lits, G et H en places ; actes en CMP (N), en unité de consultation (O), en CATTP (E), à
# domicile ou en institution substitutive (F), en établissement social ou médico-social (G), en unité somatique et aux
# urgences psychiatriques (H), en établissement médico-éducatif, PMI ou milieu scolaire (I). Un département sans
# déclaration est « non déclaré à la SAE », jamais 0 : la forme peut exister sous un autre nom.
SAE_DISCIPLINES_FORMES = ("GEN", "INF")
SAE_FORMES = [
    ("sae_accueil_familial", "CAP_PFT", "Accueil familial thérapeutique",
     "Lits d'accueil familial thérapeutique en psychiatrie", "lits"),
    ("sae_appartements_therapeutiques", "CAP_AAT", "Appartements thérapeutiques",
     "Lits en appartement thérapeutique, psychiatrie", "lits"),
    ("sae_postcure", "CAP_ACP", "Centres de postcure", "Lits en centre de postcure psychiatrique", "lits"),
    ("sae_centres_crise", "CAP_CCU", "Centres de crise", "Lits en centre de crise psychiatrique", "lits"),
    ("sae_hopital_jour", "CAP_HDJ", "Hospitalisation de jour", "Places d'hôpital de jour en psychiatrie", "places"),
    ("sae_hopital_nuit", "CAP_HDN", "Hospitalisation de nuit", "Places d'hôpital de nuit en psychiatrie", "places"),
    ("sae_had_psy", "CAP_HAD", "Hospitalisation à domicile", "Places d'hospitalisation à domicile en psychiatrie",
     "places"),
    ("sae_actes_cmp", "ACT_CMP_SEUL", "En centre médico-psychologique (CMP)", "Actes de psychiatrie en CMP", "actes"),
    ("sae_actes_consultation", "ACT_CONSULT_SEUL", "En unité de consultation",
     "Actes de psychiatrie en unité de consultation", "actes"),
    ("sae_actes_cattp", "ACT_CATTP", "En centre d’accueil thérapeutique à temps partiel (CATTP)",
     "Actes de psychiatrie en CATTP", "actes"),
    ("sae_actes_domicile", "ACT_AD", "À domicile ou en institution qui en tient lieu",
     "Actes de psychiatrie à domicile ou en institution qui en tient lieu", "actes"),
    ("sae_actes_medico_social", "ACT_EMS", "En établissement social ou médico-social",
     "Actes de psychiatrie en établissement social ou médico-social", "actes"),
    ("sae_actes_liaison", "ACT_UHS", "Dans les services de soins somatiques et aux urgences",
     "Actes de psychiatrie dans les services de soins somatiques et aux urgences", "actes"),
    ("sae_actes_medico_educatif", "ACT_EME", "En établissement médico-éducatif, en PMI ou à l’école",
     "Actes de psychiatrie en établissement médico-éducatif, en PMI ou à l'école", "actes"),
]
# groupes du tableau, dans l'ordre, avec leur unité de taux
SAE_FORMES_GROUPES = [("lits", "Lits, accueil à temps complet hors de l’hôpital", "pour 100 000 habitants"),
                      ("places", "Places, hospitalisation à temps partiel", "pour 100 000 habitants"),
                      ("actes", "Actes, selon le lieu", "pour 1 000 habitants")]
SAE_NON_DECLARE = "non déclaré à la SAE"
# part des lits d'hospitalisation à temps plein (ligne totale) dans les établissements privés à but lucratif, statut
# juridique du fichier d'identification de la SAE (1 public, 2 privé à but lucratif, 3 privé à but non lucratif) ; l'unité
# ne s'agrège pas (le repère est le département médian), les lits n'étant pas rapportés aux habitants
SAE_PART_PRIVE_LUCRATIF = "sae_part_prive_lucratif"
SAE_STATUTS = {"1": "public", "2": "prive_lucratif", "3": "prive_non_lucratif"}
# classes de la carte de la part du privé à but lucratif, une carte de niveau (indigo), jamais d'écart
CLASSES_PRIVE_LUCRATIF = [(0, "0 %"), (20, "moins de 20 %"), (35, "20 à 35 %"), (50, "35 à 50 %"),
                          (float("inf"), "plus de 50 %")]
# garde-fou des déclarations : une valeur départementale au-delà de dix fois la médiane des départements est à revoir ;
# trois formes déclarées par peu d'établissements ont un écart vérifié le 12 décembre 2026, établissement par
# établissement, plafond relevé pour elles seules, sans rien changer aux chiffres
SAE_ECART_MEDIANE_MAX = 10
SAE_ECART_MEDIANE_VERIFIE = {
    "sae_accueil_familial": (40, "colonies familiales du centre hospitalier d'Ainay-le-Château (259 lits en 2025, 285 en "
                                 "2023) et du CH George Sand de Bourges (159 lits, 179 en 2023), accueil familial "
                                 "thérapeutique historique ; 31 fois la médiane en 2025"),
    "sae_actes_medico_social": (15, "CH de Vichy, 22 150 actes en établissement social ou médico-social en 2025 (14 108 en "
                                    "2023) pour une file active ambulatoire de 2 151 patients ; 14 fois la médiane"),
    # SAE 2025 vérifiée le 13 décembre 2026 : le Cantal (1 317 actes en 2023) ne déclare plus ces actes, l'Orne est en tête
    "sae_actes_medico_educatif": (15, "Orne, Centre psychothérapique de l'Orne, 1 044 actes de psychiatrie de l'enfant en "
                                      "établissement médico-éducatif, PMI ou milieu scolaire en 2025 pour 2 612 enfants "
                                      "suivis en ambulatoire ; 10,1 fois la médiane (Cantal en 2023, 1 317 actes)"),
    # SAE 2025, 13 décembre 2026 : mêmes places qu'en 2023 (9,4 fois la médiane), la médiane des départements a baissé
    "sae_appartements_therapeutiques": (15, "Hautes-Alpes, 22 places au CH Buëch Durance de Laragne (18) et au CH des "
                                            "Escartons de Briançon (4), occupées 4 449 et 979 journées en 2025, pour un "
                                            "département de 140 000 habitants ; 10,9 fois la médiane"),
}

# ---------------------------------------------------------------- DREES, indicateurs sociaux départementaux (ISD)
# Jeux du portail de la DREES vérifiés le 4 octobre 2026 (Licence Ouverte, mis à jour le 3 septembre 2026), format
# long (année, département, indicateur, valeur). Les totaux régionaux portent le code département « 1000 ».
DREES_API = "https://data.drees.solidarites-sante.gouv.fr/api/explore/v2.1/catalog/datasets/"
GROUPE_ENFANCE_HANDICAP = "Protection de l'enfance et handicap"
# jeu, identifiant DREES, identifiant ici, libellé, unité, facteur (proportion en %), famille, explication
DREES_ISD = [
    ("596_enfance-et-jeunesse-en-danger", "ase_tx_mesures_0_20", "ase_mesures", "Mesures d'aide sociale à l'enfance",
     "mesures pour 100 jeunes de 0 à 20 ans", 100, SANTE_MENTALE,
     # la DREES compte des mesures, pas des enfants : 405 500 mesures pour 392 600 enfants et jeunes fin 2024 (Les
     # Dossiers de la DREES n° 138, juin 2026, relu le 16 décembre 2026 ; audit du 16 décembre 2026, D6)
     "Mesures de l'aide sociale à l'enfance (accueil hors du milieu de vie ou action éducative) en cours au "
     "31 décembre, rapportées aux jeunes de 0 à 20 ans. Un même jeune peut faire l'objet de plusieurs mesures : le "
     "taux compte des mesures, un peu plus nombreuses que les jeunes concernés. Repère de situations de "
     "vulnérabilité, à rapprocher de l'offre en psychiatrie de l'enfant."),
    ("596_enfance-et-jeunesse-en-danger", "ase_tx_mesures_placement_0_20", "ase_placements",
     "Mesures d'accueil de l'aide sociale à l'enfance", "mesures pour 100 jeunes de 0 à 20 ans", 100, SANTE_MENTALE,
     # libellé de la DREES (« taux de mesures de placement ») : accueil en dehors du milieu de vie habituel, placements
     # décidés par le juge compris (documentation des ISD ; audit du 16 décembre 2026, D6)
     "Mesures d'accueil d'enfants et de jeunes de 0 à 20 ans en dehors de leur milieu de vie habituel (en "
     "établissement, en famille d'accueil ou chez un tiers), qu'ils soient confiés à l'aide sociale à l'enfance ou "
     "placés directement par le juge, rapportées aux jeunes de 0 à 20 ans."),
    ("627_personnes-en-situation-de-handicap", "ph_tx_benef_pch_actp_1000hab_m60", "handicap_compensation",
     # taux rapporté aux habitants de moins de 60 ans : en Creuse, 2024, la DREES publie 10,61 tous âges, 11,99 avant 60
     # ans et 8,58 après, qui encadrent le taux global au lieu de s'y additionner (API des ISD, relue le 16 décembre
     # 2026 ; audit du 16 décembre 2026, D2)
     "Bénéficiaires d'une prestation de compensation du handicap, moins de 60 ans",
     "pour 1 000 habitants de moins de 60 ans", 1, SANTE,
     "Personnes de moins de 60 ans bénéficiaires de la prestation de compensation du handicap ou de l'allocation "
     "compensatrice pour tierce personne, pour 1 000 habitants de moins de 60 ans."),
    ("627_personnes-en-situation-de-handicap", "ph_enfants_tx_equip_etab_1000_m20", "handicap_places_enfants",
     "Places en établissement pour enfants en situation de handicap", "pour 1 000 moins de 20 ans", 1, SANTE,
     "Places en établissement médico-social pour enfants et adolescents en situation de handicap (IME, ITEP...)."),
    ("627_personnes-en-situation-de-handicap", "ph_enfants_tx_equip_sessad_1000_m20", "handicap_places_sessad",
     "Places en SESSAD", "pour 1 000 moins de 20 ans", 1, SANTE,
     "Places en service d'éducation spéciale et de soins à domicile (SESSAD), qui accompagne l'enfant dans son "
     "milieu de vie."),
    ("627_personnes-en-situation-de-handicap", "ph_enfants_part_eleves_handicap_1_2_deg_1000", "eleves_handicap",
     "Élèves en situation de handicap", "pour 1 000 élèves", 1, SANTE,
     "Élèves en situation de handicap scolarisés en milieu ordinaire ou en établissement, pour 1 000 élèves."),
]

# ---------------------------------------------------------------- Santé publique France, portail Odissé
# Portail Opendatasoft de Santé publique France, Licence Ouverte 2.0. Jeux vérifiés le 3 octobre 2026
# (champs, années, niveaux géographiques). Pour chaque indicateur, l'année la plus récente disponible est
# retenue. Un indicateur régional n'est jamais attribué aux départements.
ODISSE_API = "https://odisse.santepubliquefrance.fr/api/explore/v2.1/catalog/datasets/"
ODISSE_SOURCE = "Santé publique France, portail Odissé"
ODISSE = [
    {"dataset": "suicides-deces-departement", "niveau": "dep", "code": "num_departement",
     "where": 'classe_d_age="Tous" and sexe="Hommes et Femmes"', "valeur": "taux_standardise",
     "id": "suicides", "libelle": "Décès par suicide", "unite": "pour 100 000 hab., standardisé sur l'âge",
     "source": ODISSE_SOURCE + ", d'après le CépiDc (Inserm)",
     "explication": "Nombre de décès par suicide rapporté à la population, à structure d'âge égale. Les décès "
                    "d'intention indéterminée ne sont pas comptés, le chiffre est donc probablement sous-estimé. "
                    "C'est l'indicateur qui dépend le moins de l'offre de soins."},
    {"dataset": "gestes-auto-infliges-patients-hospitalises-departement", "niveau": "dep", "code": "num_departement",
     "where": 'classe_d_age="Tous" and sexe="Hommes et Femmes"', "valeur": "taux_standardise",
     "id": "hospit_gestes_auto_infliges", "libelle": "Personnes hospitalisées pour geste auto-infligé",
     "unite": "pour 100 000 hab., standardisé sur l'âge", "source": ODISSE_SOURCE + ", d'après le PMSI-MCO",
     "explication": "Personnes hospitalisées au moins une fois dans l'année pour une tentative de suicide ou une "
                    "automutilation, en hôpital général. Les hospitalisations en établissement psychiatrique ne sont "
                    "pas comptées."},
    # moins de 18 ans, taux brut (question des jeunes validée le 13 décembre 2026,
    # prototypes/gestes_jeunes_2026-12-13/) ; pas de taux quand l'effectif peut être inférieur à 5 (« masque »,
    # odisse.effectif_petit, la même règle que la question des jeunes, gestes_jeunes.petit)
    {"dataset": "gestes-auto-infliges-patients-hospitalises-departement", "niveau": "dep", "code": "num_departement",
     "where": 'classe_d_age="00-17 ans" and sexe="Hommes et Femmes"', "valeur": "taux_brut",
     "masque": "nombre_de_patients",
     "id": "hospit_gestes_auto_infliges_moins18", "libelle": "Moins de 18 ans hospitalisés pour geste auto-infligé",
     "unite": "pour 100 000 moins de 18 ans", "source": ODISSE_SOURCE + ", d'après le PMSI-MCO",
     "explication": "Personnes de moins de 18 ans hospitalisées au moins une fois dans l'année pour une tentative de "
                    "suicide ou une automutilation, en hôpital général, rapportées au nombre de moins de 18 ans qui "
                    "vivent dans le département (taux brut, sans standardisation sur l'âge). Les hospitalisations en "
                    "établissement psychiatrique ne sont pas comptées."},
    {"dataset": "gestes-auto-infliges-passages-aux-urgences-departement", "niveau": "dep", "code": "new_dpt",
     "where": 'classe_d_age="Tous" and sexe="Hommes et Femmes"', "valeur": "part_activite",
     "id": "urgences_gestes_auto_infliges", "libelle": "Passages aux urgences pour geste auto-infligé",
     "unite": "pour 100 000 passages aux urgences", "source": ODISSE_SOURCE + ", d'après le réseau OSCOUR",
     # définition de Santé publique France (fiche du jeu sur Odissé, lue par l'API le 24 novembre 2026) : passages pour
     # geste auto-infligé rapportés aux passages dont au moins un diagnostic médical est renseigné, pas à tous
     "explication": "Part des passages aux urgences motivés par une tentative de suicide, une automutilation ou une "
                    "intoxication médicamenteuse volontaire, parmi les passages dont au moins un diagnostic est "
                    "renseigné. Ce n'est pas un taux rapporté à la population, il dépend aussi de l'usage des urgences "
                    "et du codage des diagnostics dans le département. Le territoire est le département des urgences "
                    "fréquentées, pas celui du domicile des patients."},
    # Baromètre 2024 (jeux vérifiés par l'API d'Odissé le 12 novembre 2026, modifiés le 11 décembre 2025, Licence
    # Ouverte 2.0, 18 à 79 ans, France hexagonale et quatre DROM, hors Mayotte ; libellés validés le
    # 12 novembre 2026, docs/chantier_spf_sante_mentale.md). L'épisode dépressif passe à la série 2024, qui remplace
    # l'ancienne (accord du même jour).
    {"dataset": "episodes-depressifs-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region",
     "niveau": "reg", "code": "nouvelles_regions",
     "where": 'indicateur="Episode dépressif caractérisé" and sexe="Tous" and classe_d_age="Tous"',
     "valeur": "estimation", "ic_bas": "ic_inf", "ic_haut": "ic_sup",
     "id": "episode_depressif_declare", "libelle": "Adultes déclarant un épisode dépressif dans l'année",
     "unite": "% des adultes", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Part des adultes de 18 à 79 ans dont les réponses correspondent à un épisode dépressif "
                    "caractérisé au cours des 12 derniers mois. Mesure déclarée par les personnes elles-mêmes, "
                    "indépendante du recours aux soins. Disponible seulement par région, hors Mayotte."},
    {"dataset": "trouble-anxieux-generalise-indicateurs-du-barometre-2024", "niveau": "reg",
     "code": "nouvelles_regions", "code_par_nom": True,
     "where": ('indicateur="Trouble anxieux généralisé" and sexe="Tous" and classe_d_age="Tous" and pcs="Tous" '
               'and diplome="Tous" and type_de_menage="Tous" and situation_professionnelle="Tous" '
               'and situation_financiere_percue="Tous"'),
     "valeur": "estimation", "ic_bas": "ic_inf", "ic_haut": "ic_sup",
     "id": "trouble_anxieux_generalise", "libelle": "Adultes présentant un trouble anxieux généralisé, d'après leurs réponses",
     "unite": "% des adultes", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Part des adultes de 18 à 79 ans dont les réponses au questionnaire correspondent à un trouble "
                    "anxieux généralisé au cours des 12 derniers mois. Ce n'est pas un diagnostic posé par un "
                    "médecin. Mesure déclarée, indépendante du recours aux soins. Disponible seulement par région, "
                    "hors Mayotte."},
    # échelle lue dans le rapport « Baromètre de Santé publique France : résultats de l'édition 2024 », partie
    # Bien-être, p. 94 (santepubliquefrance.fr, spf00006371.pdf, lu le 12 novembre 2026) : échelle de Cantril, « Sur une
    # échelle allant de 0 à 10, où 0 représente la pire vie possible et 10 la meilleure vie possible »
    {"dataset": "bien-etre-indicateurs-du-barometre-2024", "niveau": "reg",
     "code": "nouvelles_regions", "code_par_nom": True,
     "where": ('indicateur="Score moyen de satisfaction de vie actuelle" and sexe="Tous" and classe_d_age="Tous" '
               'and pcs="Tous" and diplome="Tous" and type_de_menage="Tous" and situation_professionnelle="Tous" '
               'and situation_financiere_percue="Tous"'),
     "valeur": "estimation", "ic_bas": "ic_inf", "ic_haut": "ic_sup",
     "id": "satisfaction_vie", "libelle": "Satisfaction de la vie actuelle, score moyen",
     # libellé validé le 12 novembre 2026 ; l'unité se lit après un nombre (« entre 7,1 et 7,2 sur 10 »)
     # et après le libellé sans répéter « score » (audit du 13 novembre 2026, R6)
     "unite": "sur 10", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Note moyenne que les adultes de 18 à 79 ans donnent à leur vie actuelle, de 0, la pire vie "
                    "possible, à 10, la meilleure. Plus le score est haut, plus la satisfaction déclarée est grande. "
                    "Disponible seulement par région, hors Mayotte."},
    # périnatalité, jeu vérifié par l'API d'Odissé le 12 novembre 2026 (modifié le 20 juillet 2026, SNDS, domicile des
    # femmes, taux bruts, publié à partir de 2023, non calculé pour Mayotte)
    {"dataset": "perinatalite-post-partum-departement", "niveau": "dep", "code": "dep",
     "where": "tx_epnp is not null", "valeur": "tx_epnp",
     "id": "entretien_postnatal_precoce", "libelle": "Femmes ayant eu un entretien postnatal précoce",
     "unite": "% des femmes ayant accouché", "source": ODISSE_SOURCE + ", d'après le SNDS",
     "explication": "Part des femmes ayant accouché en maternité qui ont eu au moins un entretien postnatal précoce "
                    "dans les 8 mois suivant l'accouchement, selon leur domicile. Cet entretien sert notamment à "
                    "repérer une dépression du post-partum. C'est un recours aux soins, qui "
                    "dépend aussi de l'offre de sages-femmes et de médecins. Non calculé pour Mayotte."},
    {"dataset": "conduites-suicidaires-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region",
     "niveau": "reg", "code": "nouvelles_regions",
     "where": 'indicateur="Pensées suicidaires au cours des 12 derniers mois" and classe_d_age="Tous" and sexe="Tous"',
     "valeur": "estimation", "ic_bas": "ic_inf", "ic_haut": "ic_sup",
     "id": "pensees_suicidaires_declarees", "libelle": "Adultes déclarant des pensées suicidaires dans l'année",
     "unite": "% des adultes", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Part des adultes de 18 à 79 ans qui déclarent avoir pensé au suicide au cours des 12 derniers "
                    "mois. Mesure déclarée, indépendante du recours aux soins. Disponible seulement par région, "
                    "hors Mayotte."},
    {"dataset": "conduites-suicidaires-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region",
     "niveau": "reg", "code": "nouvelles_regions",
     "where": 'indicateur="Tentative de suicide au cours de la vie" and classe_d_age="Tous" and sexe="Tous"',
     "valeur": "estimation", "ic_bas": "ic_inf", "ic_haut": "ic_sup",
     "id": "tentative_suicide_vie_declaree", "libelle": "Adultes déclarant une tentative de suicide au cours de la vie",
     "unite": "% des adultes", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Part des adultes de 18 à 79 ans qui déclarent avoir fait une tentative de suicide au cours de "
                    "leur vie. Mesure déclarée, indépendante du recours aux soins. Disponible seulement par région, "
                    "hors Mayotte."},
    # addictions (jeux Odissé vérifiés par l'API le 22 octobre 2026, Licence Ouverte 2.0, régions seulement, note
    # docs/note_statistiques_addictologie_2026-10-22.md, accord du 22 octobre 2026)
    {"dataset": "alcool-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region",
     "niveau": "reg", "code": "nouvelles_regions",
     "where": ('indicateur="Dépassement des repères de consommation d\'alcool" and sexe="Tous" and classe_d_age="Tous" '
               'and diplome="Tous" and pcs="Tous" and situation_financiere_percue="Tous" '
               'and depassement_des_reperes_de_consommation_d_alcool="Tous"'),
     "valeur": "estimation", "ic_bas": "ic_inf", "ic_haut": "ic_sup", "groupe": "Addictions",
     "id": "alcool_depassement_reperes", "libelle": "Adultes qui dépassent les repères de consommation d'alcool",
     "phrase": "de {min} à {max} % des adultes dépassent les repères de consommation d'alcool ({annee})",
     "unite": "% des adultes", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Part des adultes de 18 à 79 ans qui déclarent boire plus que les repères de consommation à "
                    "moindre risque (au plus dix verres par semaine, deux par jour, et pas tous les jours). Mesure "
                    "déclarée. Disponible seulement par région, hors Mayotte."},
    {"dataset": "tabac-consommation-quotidienne_reg", "niveau": "reg", "code": "reg",
     "where": 'sexe="Hommes et Femmes"', "valeur": "tab_quo_v", "ic_bas": "tab_quo_icb", "ic_haut": "tab_quo_ich",
     "groupe": "Addictions", "id": "tabac_quotidien", "libelle": "Adultes qui fument chaque jour",
     "phrase": "de {min} à {max} % des adultes fument chaque jour ({annee})",
     # taux standardisé sur la structure croisée sexe par âge de l'Enquête Emploi (fiche du jeu sur Odissé, relue le
     # 16 décembre 2026 ; audit du 16 décembre 2026, D12)
     "unite": "% des adultes, standardisé sur le sexe et l'âge", "source": ODISSE_SOURCE + ", Baromètre de Santé publique France",
     "explication": "Part des adultes de 18 à 75 ans qui déclarent fumer tous les jours, taux standardisé sur le sexe "
                    "et l'âge pour comparer des régions de structures différentes. Mesure déclarée, disponible "
                    "seulement par région."},
    {"dataset": "tabac-deces-attribuables-au-tabac_reg", "niveau": "reg", "code": "reg",
     "where": 'sexe="Hommes et Femmes"', "valeur": "taux_std", "ic_bas": "taux_std_inf", "ic_haut": "taux_std_sup",
     "groupe": "Addictions", "id": "deces_attribuables_tabac", "libelle": "Décès attribuables au tabac",
     "phrase": "et l'on estime de {min} à {max} décès dus au tabac pour 100 000 habitants, à structure d'âge égale ({annee})",
     "unite": "pour 100 000 hab., standardisé sur l'âge", "source": ODISSE_SOURCE + ", d'après le CépiDc (Inserm)",
     "explication": "Nombre estimé de décès dus au tabac, rapporté à la population à structure d'âge égale. C'est une "
                    "estimation, tirée de la mortalité par cause et de la part de fumeurs, avec sa fourchette. "
                    "Disponible seulement par région."},
]

# ---------------------------------------------------------------- INSEE, temps d'accès par la route
# « Données sur la localisation et l'accès de la population aux équipements », jeu data.gouv vérifié le
# 4 octobre 2026 (identifiant 67fe0fe2423db9c4a05d8ced, Licence Ouverte, millésimes 2024 et 2025). Un fichier
# parquet par région, carreaux de 200 m, durée en voiture vers l'équipement le plus proche de chaque type de
# la base permanente des équipements (BPE). Chaque fichier régional (16 Go par millésime au total) est
# téléchargé, résumé par commune puis supprimé, seul le résumé reste en cache. Les professionnels de la BPE sont ceux qui
# exercent à titre libéral. Codes et libellés vérifiés dans le fichier des gammes BPE 2025 de l'INSEE.
ACCES_ROUTE_DATAGOUV = "67fe0fe2423db9c4a05d8ced"
ACCES_ROUTE_MOTIF = r"donnees_(\d{4})_reg(\d{2})\.parquet"
ACCES_ROUTE_SEUILS = (15, 20, 30)     # minutes
# contrôle du temps vers la psychiatrie ambulatoire face à notre distance au CMP (lieux.controle_route_cmp). Un temps
# est contredit quand il dépasse ROUTE_CMP_PENTE minutes par km à vol d'oiseau plus ROUTE_CMP_MARGE minutes : la route
# allonge le trajet d'un tiers à la moitié et l'on roule à 30 km/h au moins, soit 3 minutes par km au plus, la marge
# couvrant l'étendue de la commune. Témoin, la même règle appliquée aux urgences, où l'INSEE et nos structures
# concordent, retient 0,13 % des habitants, contre 9,1 % pour la psychiatrie ambulatoire (mesure du 30 octobre 2026,
# règle qui remplace « plus de 30 minutes avec un CMP à moins de 8 km », trop étroite, audit externe du même jour).
ROUTE_CMP_PENTE, ROUTE_CMP_MARGE = 3, 10
# part des habitants d'un territoire vivant dans une commune où ce temps contredit la distance au CMP au-delà de laquelle
# le temps du territoire n'est plus publié, gardé dans temps_acces.csv avec sa fiabilité (audit externe du 30 octobre
# 2026, en attendant un temps de route calculé vers nos propres structures)
ROUTE_CMP_PART_MAX = 0.01
ACCES_ROUTE = [  # code BPE, identifiant, libellé d'affichage, famille, profession RPPS comparable
    ("D250", "psychologue_liberal", "Psychologue libéral", SANTE_MENTALE, "psychologue"),
    ("D269", "psychiatre_liberal", "Psychiatre libéral", SANTE_MENTALE, "psychiatre"),
    ("D109", "psychiatrie_ambulatoire", "Structure de psychiatrie ambulatoire, dont les centres médico-psychologiques (CMP)",
     SANTE_MENTALE, None),
    ("D104", "etablissement_psychiatrie", "Établissement spécialisé en psychiatrie", SANTE_MENTALE, None),
    ("D114", "addictions", "Service de prise en charge des addictions", SANTE_MENTALE, None),
    ("D265", "generaliste_liberal", "Médecin généraliste libéral", SANTE, "medecin_generaliste"),
    ("D272", "pediatre_liberal", "Pédiatre libéral", SANTE, "pediatre"),
    ("D282", "orthophoniste_liberal", "Orthophoniste libéral", SANTE, "orthophoniste"),
    ("D248", "psychomotricien_liberal", "Psychomotricien libéral", SANTE, "psychomotricien"),
    ("D281", "infirmier_liberal", "Infirmier libéral", SANTE, "infirmier"),
    ("D106", "urgences", "Service d'urgences", SANTE, None),
]

# ---------------------------------------------------------------- Assurance Maladie, affections de longue durée
# Jeu data.gouv « Bénéficiaires du dispositif des affections de longue durée (ALD) », vérifié le 7 octobre 2026
# (Cnam, Licence Ouverte, et non ODbL comme la cartographie des pathologies). Un classeur .xls par année, tableau VII
# (effectifs arrondis à la dizaine) et tableau VIII (taux standardisé sur l'âge pour 100 000 personnes protégées),
# les 30 affections par département, régime général seulement. Les 30 affections sont écrites dans
# ald_departements.csv. Seules les affections fréquentes deviennent des indicateurs (taux plus stables).
ALD_DATAGOUV = "55095017c751df68c9882844"
ALD_MOTIF = r"par departement en (\d{4})"
GROUPE_ALD = "Maladies chroniques (ALD)"
# numéro, libellé d'affichage, famille
ALD_INDICATEURS = [
    (23, "Affections psychiatriques de longue durée", SANTE_MENTALE),
    (15, "Maladie d'Alzheimer et autres démences", SANTE_MENTALE),
    (8, "Diabète", SANTE),
    (30, "Cancers (tumeurs malignes)", SANTE),
    (5, "Maladies cardiaques graves", SANTE),   # nom officiel complet dans l'explication de l'indicateur
    (13, "Maladie coronaire", SANTE),
    (1, "Accident vasculaire cérébral invalidant", SANTE),
    (14, "Insuffisance respiratoire chronique grave", SANTE),
    (16, "Maladie de Parkinson", SANTE),
]

# ---------------------------------------------------------------- CAF, allocataires par prestation
# Portail Opendatasoft de la CNAF, vérifié le 7 octobre 2026 (Licence Ouverte). s_ben_epci_f, une ligne par
# intercommunalité et par mois de décembre depuis 2020, effectifs arrondis à 5. s_ben_dep, une ligne par département
# et par mois depuis 2016. Le même mois de décembre est retenu aux deux niveaux, les régions sont la somme des
# départements. Les allocataires du régime agricole (MSA) ne sont pas comptés.
CAF_API = "https://data.caf.fr/api/explore/v2.1/catalog/datasets/"
CAF_PAGE = "https://data.caf.fr/explore/dataset/{}/"
CAF_JEUX = {"epci": ("s_ben_epci_f", "numepci"), "dep": ("s_ben_dep", "numdep")}
# identifiant ici, champ CAF, libellé, unité, facteur (pour 1 000 ou %), groupe, explication
CAF_INDICATEURS = [
    ("caf_aah", "indben_aah", "Bénéficiaires de l'AAH", "pour 1 000 habitants", 1000, "Protection de l'enfance et handicap",
     "Personnes qui perçoivent l'AAH, l'allocation versée par la CAF aux adultes en situation de handicap, en "
     "décembre, rapportées à la population. Repère de la place du handicap reconnu chez les adultes."),
    # indben_aeeh compte des personnes bénéficiaires, distinctes des foyers (indfoy_aeeh) et plus nombreuses qu'eux :
    # les enfants pour lesquels l'allocation est versée (API de data.caf.fr relue le 16 décembre 2026 ; audit du
    # 16 décembre 2026, D7)
    ("caf_aeeh", "indben_aeeh", "Enfants bénéficiaires de l'AEEH", "pour 1 000 habitants", 1000,
     "Protection de l'enfance et handicap",
     "Enfants en situation de handicap pour lesquels la CAF verse l'AEEH (allocation d'éducation de l'enfant) à "
     "leur famille, en décembre, rapportés à la population. Une famille peut la recevoir pour plusieurs enfants."),
    ("caf_rsa", "indnbp_rsa", "Population couverte par le RSA", "%", 100, "Vulnérabilité psychosociale",
     "Allocataires du revenu de solidarité active (RSA) versé par la CAF, avec leur conjoint et leurs enfants à "
     "charge, rapportés à la population."),
]

# ---------------------------------------------------------------- SSMSI, victimes enregistrées ; DILA, lieux d'aide
# Lot SSMSI (maquette validée le 18 décembre 2026, prototypes/ssmsi_2026-12-18/ ; audits
# docs/audit_ssmsi_2026-12-17_grille.md et docs/audit_ssmsi_2026-12-17_inedits.md). Jeu data.gouv.fr du SSMSI, « Bases
# statistiques communale, départementale et régionale de la délinquance enregistrée par la police et la gendarmerie
# nationales », lu par son API le 17 et le 18 décembre 2026 (Licence Ouverte 2.0, couverture 2016 à 2025, ressources
# trouvées par leur titre, jamais par une adresse écrite ici). Page du jeu vérifiée le 18 décembre 2026.
SSMSI_JEU = "621df2954fa5a3b5a023e23c"
SSMSI_PAGE = ("https://www.data.gouv.fr/datasets/bases-statistiques-communale-departementale-et-regionale-de-la-"
              "delinquance-enregistree-par-la-police-et-la-gendarmerie-nationales")
# documentation du SSMSI jointe au jeu (PDF de juillet 2026), trouvée par l'API de data.gouv.fr le 18 décembre 2026
SSMSI_DOC = ("https://static.data.gouv.fr/resources/bases-statistiques-communale-departementale-et-regionale-de-la-"
             "delinquance-enregistree-par-la-police-et-la-gendarmerie-nationales/20260709-120136/fichier-metadonnees-"
             "data-gouv-geographie-delinquance-juillet2026.pdf")
# motifs sur le titre des ressources (util.choisir_ressource), lus le 18 décembre 2026 : « DEP - Base statistique
# départementale… », « REG - Base statistique régionale… », « COM - Base statistique communale… (fichier parquet) »
# part des victimes d'une intercommunalité prêtée aux communes que le SSMSI ne diffuse pas, au-delà de laquelle sa valeur
# n'est pas montrée (décision du 18 décembre 2026, sur la maquette)
VICTIMES_SEUIL_ESTIME = 0.25
SSMSI_RESSOURCES = {"dep": (r"^dep base statistique departementale", {"csv"}),
                    "reg": (r"^reg base statistique regionale", {"csv"}),
                    "com": (r"^com base statistique communale.*parquet", {"parquet"})}
# Annuaire de l'administration, base de données locales de la DILA (Licence Ouverte 1.0, « fr-lo » sur data.gouv.fr), jeu
# 53699fe4a3a729239d206227 lu le 17 et le 18 décembre 2026 (page donnée par l'API de data.gouv.fr le 18 décembre), et
# son API citée par la page du jeu, ouverte les mêmes jours
DILA_JEU = "53699fe4a3a729239d206227"
DILA_PAGE = "https://www.data.gouv.fr/datasets/service-public-gouv-fr-annuaire-de-ladministration-base-de-donnees-locales"
DILA_API = ("https://api-lannuaire.service-public.gouv.fr/api/explore/v2.1/catalog/datasets/"
            "api-lannuaire-administration/records")

# ---------------------------------------------------------------- INSEE, estimations de population
# Interface Melodi de l'INSEE, jeu DS_ESTIMATION_POPULATION vérifié le 7 octobre 2026 (Licence Ouverte), population
# au 1er janvier par département depuis 1975 (Mayotte depuis 2014), provisoire pour les trois dernières années. Sert
# seulement aux densités de l'évolution de l'offre.
INSEE_ESTIMATIONS_API = "https://api.insee.fr/melodi/data/DS_ESTIMATION_POPULATION"
INSEE_ESTIMATIONS_PAGE = "https://catalogue-donnees.insee.fr/fr/catalogue/recherche/DS_ESTIMATION_POPULATION"
# évolution de l'offre sur dix ans, d'après les séries de la DREES tirées du RPPS (les séries ADELI sont interrompues)
EVOLUTION_DEBUT, EVOLUTION_FIN = 2016, 2026
# un département n'est compté « en baisse » que si sa densité recule de plus de 1 % : la Lozère, 13 psychiatres en 2016
# comme en 2026, l'était pour −0,03 % (relecture de la série Bluesky, 11 décembre 2026)
SEUIL_BAISSE_DENSITE = -.01
EVOLUTION_SERIES = [  # motif DREES, spécialité, profession ici, libellé
    (r"^medecins rpps", r"medecine generale", "medecin_generaliste", "Médecins généralistes"),
    (r"^medecins rpps", r"psychiatrie", "psychiatre", "Psychiatres, y compris psychiatres de l'enfant"),
    (r"^medecins rpps", r"pediatrie", "pediatre", "Pédiatres"),
    (r"^medecins rpps", r"gynecologie", "gynecologue", "Gynécologues"),
    (r"^medecins rpps", r"ophtalmologie", "ophtalmologue", "Ophtalmologues"),
    (r"^chirurgiens dentistes rpps", None, "chirurgien_dentiste", "Chirurgiens-dentistes"),
    (r"^kinesitherapeutes rpps", None, "masseur_kinesitherapeute", "Masseurs-kinésithérapeutes"),
    (r"^sages femmes rpps", None, "sage_femme", "Sages-femmes"),
    (r"^pharmaciens rpps", None, "pharmacien", "Pharmaciens"),
]

# ---------------------------------------------------------------- DREES, accessibilité potentielle localisée
# Jeu 530 du portail de la DREES (Opendatasoft), vérifié le 4 octobre 2026, Licence Ouverte. Un classeur par
# profession, une feuille par millésime (2022 à 2024), une ligne par commune. Sert à vérifier que notre
# accessibilité à deux étapes classe les territoires comme l'indicateur officiel, pour les professions où il
# existe. Les pièces jointes sont listées par l'API, aucune adresse de fichier n'est écrite en dur.
APL_API = ("https://data.drees.solidarites-sante.gouv.fr/api/explore/v2.1/catalog/datasets/"
           "530_l-accessibilite-potentielle-localisee-apl")
APL_PROFESSIONS = [  # motif sur le titre de la pièce jointe (sans accents), profession RPPS
    (r"apl aux medecins generalistes", "medecin_generaliste"),
    (r"apl aux infirmi", "infirmier"),
    (r"apl aux kinesitherapeutes", "masseur_kinesitherapeute"),
    (r"apl aux sages femmes", "sage_femme"),
    (r"apl aux chirurgiens dentistes", "chirurgien_dentiste"),
]

# ---------------------------------------------------------------- DREES, démographie des professionnels de santé
# Séries publiées par la DREES (RPPS, Adeli jusqu'en 2024, SNDS et base Tous salariés pour les infirmières).
# Elles ne servent pas aux résultats, seulement au tableau de concordance qui vérifie nos effectifs
# (pipeline/concordance.py). Jeu et pièces jointes vérifiés par l'API le 5 octobre 2026, Licence Ouverte.
DREES_DEMOGRAPHIE_API = ("https://data.drees.solidarites-sante.gouv.fr/api/explore/v2.1/catalog/datasets/"
                         "la-demographie-des-professionnels-de-sante-depuis-2012")
DREES_DEMOGRAPHIE_PAGE = ("https://data.drees.solidarites-sante.gouv.fr/explore/dataset/"
                          "la-demographie-des-professionnels-de-sante-depuis-2012/information/")
# (motif sur le titre de la pièce jointe sans accents, motif sur la spécialité DREES ou None, mode du programme,
#  professions du programme, libellé, champ de la DREES). « medecins » désigne toutes les spécialités de médecins.
_RPPS = "actifs au 1er janvier, inscrits à l'ordre, toutes activités en France"
_ADELI = "inscrits au répertoire ADELI, actifs occupés au 1er janvier, âgés de moins de 62 ans"
DREES_DEMOGRAPHIE = [
    (r"^medecins rpps", None, "all", ["medecins"], "Médecins, toutes spécialités", _RPPS),
    (r"^medecins rpps", r"medecine generale", "all", ["medecin_generaliste"], "Médecins généralistes", _RPPS),
    (r"^medecins rpps", r"psychiatrie", "all", ["psychiatre", "pedopsychiatre"],
     "Psychiatres, dont psychiatres de l'enfant", _RPPS),
    (r"^medecins rpps", r"pediatrie", "all", ["pediatre"], "Pédiatres",
     _RPPS + ", la DREES range aussi la génétique médicale avec la pédiatrie"),
    (r"^medecins rpps", r"gynecologie", "all", ["gynecologue"], "Gynécologues", _RPPS),
    (r"^medecins rpps", r"ophtalmologie", "all", ["ophtalmologue"], "Ophtalmologues", _RPPS),
    (r"^medecins rpps", r"cardiologie", "all", ["cardiologue"], "Cardiologues", _RPPS),
    (r"^medecins rpps", r"dermatologie", "all", ["dermatologue"], "Dermatologues", _RPPS),
    # version 2, spécialités ajoutées le 11 octobre 2026, regroupements publiés par la DREES dans le même classeur
    # (colonnes « spécialités » et « spécialités agrégées », lues le 11 octobre 2026)
    (r"^medecins rpps", r"agr:autres specialites", "all", ["ens_medecin_specialiste"],
     "Médecins spécialistes, hors généralistes", _RPPS),
    (r"^medecins rpps", r"anesthesie", "all", ["anesthesiste", "reanimateur"],
     "Anesthésistes-réanimateurs et médecins réanimateurs", _RPPS + ", la DREES range la médecine intensive-réanimation avec l'anesthésie"),
    (r"^medecins rpps", r"oto rhino", "all", ["orl"], "Oto-rhino-laryngologistes", _RPPS),
    (r"^medecins rpps", r"gastro", "all", ["gastro_enterologue"], "Gastro-entérologues", _RPPS),
    (r"^medecins rpps", r"pneumolog", "all", ["pneumologue"], "Pneumologues", _RPPS),
    (r"^medecins rpps", r"^chirurgie$", "all",
     ["chirurgien_orthopediste", "chirurgien_general", "urologue", "chirurgien_visceral", "chirurgien_plasticien",
      "chirurgien_maxillo_facial", "chirurgien_vasculaire", "neurochirurgien", "chirurgien_thoracique",
      "chirurgien_pediatrique"], "Chirurgiens (hors ORL, ophtalmologie et gynécologie)",
     _RPPS + ", regroupement « chirurgie » de la DREES, dont la composition exacte peut différer un peu"),
    (r"^chirurgiens dentistes rpps", None, "all", ["chirurgien_dentiste"], "Chirurgiens-dentistes", _RPPS),
    (r"^kinesitherapeutes rpps", None, "all", ["masseur_kinesitherapeute"], "Masseurs-kinésithérapeutes", _RPPS),
    (r"^sages femmes rpps", None, "all", ["sage_femme"], "Sages-femmes", _RPPS),
    (r"^pharmaciens rpps", None, "all", ["pharmacien"], "Pharmaciens", _RPPS),
    (r"^pedicures podologues rpps", None, "all", ["pedicure_podologue"], "Pédicures-podologues", _RPPS),
    (r"^psychologues adeli", None, "all", ["psychologue"], "Psychologues", _ADELI),
    (r"^psychomotriciens adeli", None, "all", ["psychomotricien"], "Psychomotriciens", _ADELI),
    (r"^orthophonistes adeli", None, "all", ["orthophoniste"], "Orthophonistes", _ADELI),
    (r"^orthoptistes adeli", None, "all", ["orthoptiste"], "Orthoptistes", _ADELI),
    (r"^ergotherapeutes adeli", None, "all", ["ergotherapeute"], "Ergothérapeutes", _ADELI),
    (r"^dieteticiens adeli", None, "all", ["dieteticien"], "Diététiciens", _ADELI),
    (r"^audioprothesistes adeli", None, "all", ["audioprothesiste"], "Audioprothésistes", _ADELI),
    (r"^manipulateurs erm adeli", None, "all", ["manipulateur_erm"], "Manipulateurs en électroradiologie", _ADELI),
    (r"^opticiens lunetiers adeli", None, "all", ["opticien_lunetier"], "Opticiens-lunetiers", _ADELI),
    (r"^techniciens de laboratoire adeli", None, "all", ["technicien_labo"], "Techniciens de laboratoire", _ADELI),
    (r"^infirmieres liberales snds", None, "lib", ["infirmier"], "Infirmiers libéraux",
     "infirmières libérales ayant eu une activité remboursée dans l'année (SNDS), hors Mayotte"),
    (r"^infirmieres salariees bts", None, "sal", ["infirmier"], "Infirmiers salariés",
     "personnes en poste principal d'infirmière salariée au 31 décembre (base Tous salariés de l'INSEE), "
     "hors Mayotte"),
]
# Modes d'exercice des classeurs de la DREES (colonne « exercice »), libellé sans son numéro et sans accents : (clé,
# libellé affiché, définition). Libellés de la maquette validée le 17 décembre 2026 ; les classeurs du
# répertoire ADELI ont trois modes, ceux du RPPS quatre. Un mode absent de cette table écarte la série
# (drees_demographie.modes), il n'est jamais nommé au hasard.
MODES_DREES = {
    "ensemble": ("ensemble", "Ensemble", "toutes les personnes de la série, quel que soit leur mode d'exercice"),
    "liberaux ou mixtes": ("liberal_ou_mixte", "Libéraux ou mixtes",
                           "au moins une activité libérale, avec ou sans activité salariée"),
    "salaries hospitaliers": ("salarie_hopital", "Salariés de l'hôpital seulement",
                              "toutes leurs activités sont salariées dans un établissement de santé"),
    "autres salaries": ("autre_salarie", "Salariés hors de l'hôpital seulement",
                        "toutes leurs activités sont salariées, ailleurs qu'à l'hôpital"),
    "liberal": ("liberal", "Libéraux seulement", "toutes leurs activités sont libérales"),
    "mixte": ("mixte", "Libéraux et salariés", "au moins une activité libérale et une salariée"),
    "salarie hospitalier": ("salarie_hopital", "Salariés de l'hôpital seulement",
                            "toutes leurs activités sont salariées à l'hôpital"),
    "autre salarie": ("autre_salarie", "Autres salariés", "toutes leurs activités sont salariées, pas seulement à "
                      "l'hôpital"),
}
ORDRE_MODES_DREES = ["ensemble", "liberal_ou_mixte", "liberal", "mixte", "salarie_hopital", "autre_salarie"]

# ---------------------------------------------------------------- Contours (analyse spatiale, optionnelle)
# IGN, ADMIN EXPRESS COG CARTO PE (petite échelle), Licence Ouverte 2.0, lu par le service WFS de la
# Géoplateforme. Vérifié le 4 octobre 2026 (34 877 communes, COG en vigueur, Hexagone et DROM, GeoJSON en WGS84,
# pages de 5 000 objets). Remplace le dépôt tiers france-geojson (IGN 2018). Date de mise à jour côté producteur,
# champ last_update du jeu ADMIN EXPRESS sur data.gouv.
CONTOURS_WFS = "https://data.geopf.fr/wfs/ows"
CONTOURS_COUCHE = "ADMINEXPRESS-COG-CARTO-PE.LATEST:commune"
CONTOURS_PAGE = 5000
CONTOURS_DATAGOUV = "5808de39c751df1e0679df72"
CONTOURS_PAGE_PRODUCTEUR = ("https://www.data.gouv.fr/datasets/admin-express-admin-express-cog-admin-express-cog-carto-"
                            "admin-express-cog-carto-pe-admin-express-cog-carto-plus-pe")

# INSEE, données carroyées à 200 m de Filosofi 2019 (parues le 12 octobre 2023), Hexagone, Corse, Martinique et La
# Réunion, point de départ des distances au centre de la population de chaque commune (demande du 29 octobre
# 2026). Adresse relevée le 29 octobre 2026 sur la page de l'INSEE, archive zip contenant un 7z de trois CSV.
INSEE_CARREAUX_PAGE = "https://www.insee.fr/fr/statistiques/7655475"
INSEE_CARREAUX_URL = "https://www.insee.fr/fr/statistiques/fichier/7655475/Filosofi2019_carreaux_200m_csv.zip"
INSEE_CARREAUX_DATE = "2023-10-12"

# ---------------------------------------------------------------- producteurs et licences des sources
# Repris par le journal (util.JOURNAL.note) pour la page « Méthode et données » et la fin des rapports. Licences
# vérifiées le 4 octobre 2026 sur l'API de data.gouv (champ license), les métadonnées des portails Opendatasoft
# (Assurance Maladie, Santé publique France, DREES) et les pages des producteurs. Motif sur le nom de la source
# dans le journal, producteur, licence, page de présentation du jeu de données.
# HAS, certification des établissements de santé, sites rattachés à chaque démarche (jeux data.gouv vérifiés par
# l'API le 13 octobre 2026), slug, motif du titre du fichier des sites, motif du fichier des démarches, clé locale
HAS_CERTIFICATION = [
    ("certification-des-etablissements-de-sante-pour-la-qualite-des-soins-referentiel-deploye-2021-2025",
     r"etablissement-geo", r"demarche", "has_2021_2025"),
    ("certification-des-etablissements-de-sante-pour-la-qualite-des-soins-6eme-cycle",
     r"etablissement_geo", r"demarche", "has_6e_cycle"),
]
HAS_PAGE = ("https://www.data.gouv.fr/datasets/certification-des-etablissements-de-sante-pour-la-qualite-des-soins-"
            "referentiel-deploye-2021-2025")
# INSEE, base Sirene des entreprises et de leurs établissements (jeu data.gouv vérifié par l'API le 13 octobre 2026)
SIRENE_JEU = "base-sirene-des-entreprises-et-de-leurs-etablissements-siren-siret"
SIRENE_PAGE = "https://www.data.gouv.fr/datasets/" + SIRENE_JEU
SIRENE_TYPES_VOIE = {"AV": "avenue", "BD": "boulevard", "PL": "place", "CHE": "chemin", "RTE": "route", "ALL": "allée",
                     "IMP": "impasse", "QUA": "quai", "CRS": "cours", "R": "rue", "SQ": "square", "PROM": "promenade",
                     "LD": "lieu-dit", "RES": "résidence", "CITE": "cité", "FG": "faubourg", "PASS": "passage"}
# Types de structures confirmés par des listes indépendantes de FINESS et du ROR (pipeline/confirmation.py), avec le
# motif du nom qui désigne le type, cherché dans l'enseigne Sirene et dans le nom des sites de certification HAS. CMP
# d'abord (13 octobre 2026), puis CATTP, hôpitaux de jour, CMPP, CAMSP et addictologie (accord du
# 16 octobre 2026). Un hôpital de jour d'une autre discipline ne confirme pas un hôpital de jour en psychiatrie.
_HDJ_AUTRE = (r"GERIAT|G[EÉ]RONTO|P[EÉ]DIATR|ONCOLOG|CANCER|DIAB[EÈ]T|N[EÉ]PHRO|CHIRUR|M[EÉ]DECINE|R[EÉ][EÉ]DUC|"
              r"R[EÉ]ADAPT|\bSSR\b|\bSMR\b|ALLERG|DIALY|DOULEUR|ADDICT|NUTRI|RHUMAT|DERMAT|H[EÉ]MATO|CARDIO|NEURO|"
              r"PNEUMO|GASTRO|ENDOCRIN|INFECTI|MATERNIT|OBST[EÉ]T|AMBULATOIRE")
_HDJ = r"^(?!.*(?:" + _HDJ_AUTRE + r")).*(?:H[OÔ]PITAL DE JOUR|\bH\.?\s?D\.?\s?J\b)"
SIRENE_ENSEIGNES = {
    "lieu_cmp": r"\bC\s?\.?\s?M\s?\.?\s?P\b(?!\s?\.?\s?P)|M[EÉ]DICO.?PSYCHOLOG|\bCMPEA\b|\bCMPI\b|\bCMPPA\b",
    "lieu_cattp": r"\bC\.?\s?A\.?\s?T\.?\s?T\.?\s?P\b|ACCUEIL TH[EÉ]RAPEUTIQUE",
    "lieu_hdj_psy_adultes": _HDJ,
    "lieu_hdj_psy_enfants": _HDJ,
    "lieu_cmpp": r"\bC\.?\s?M\.?\s?P\.?\s?P\b(?!\s?\.?\s?A)|PSYCHO.?P[EÉ]DAGOG",
    "lieu_camsp": r"\bC\.?\s?A\.?\s?M\.?\s?S\.?\s?P\b|ACTION M[EÉ]DICO.?SOCIALE PR[EÉ]COCE",
    "lieu_csapa": r"\bC\.?\s?S\.?\s?A\.?\s?P\.?\s?A\b|\bC\.?\s?J\.?\s?C\b|JEUNES CONSOMMATEURS",
    "lieu_caarud": r"\bC\.?\s?A\.?\s?A\.?\s?R\.?\s?U\.?\s?D\b|R[EÉ]DUCTION DES RISQUES",
}
# Nom d'un établissement Sirene ou d'un site HAS qui désigne un public d'enfants ou d'adolescents
NOM_PUBLIC_ENFANTS = r"ENFAN|INFANT|\bADO|P[EÉ]DO|JEUN|JUV[EÉ]N|\bIJ\b|PETITE ENFANCE"
NOM_PUBLIC_ADULTES = r"ADULT"
# HAS, résultats d'évaluation des établissements et services sociaux et médico-sociaux (jeu data.gouv vérifié par
# l'API le 16 octobre 2026, Licence Ouverte 2.0, mis à jour en continu), fichier de l'échelle de qualité (parquet)
HAS_ESSMS_JEU = "resultats-devaluation-des-etablissements-et-services-sociaux-et-medico-sociaux-essms"
HAS_ESSMS_MOTIF = "open_data_echelle_qualite"
HAS_ESSMS_PAGE = "https://www.data.gouv.fr/datasets/" + HAS_ESSMS_JEU

# Producteur, licence, page du jeu et rythme de publication annoncé par le producteur (motif, producteur, licence, page,
# rythme). Le rythme est lu dans les métadonnées du producteur, le 24 novembre 2026 : champ « frequency » de l'API de
# data.gouv.fr, champs « update_frequency », « frequence-de-mise-a-jour » ou « periodicite » des portails Opendatasoft
# (DREES, Assurance Maladie, CAF, Odissé), champ « accrualPeriodicity » du catalogue Melodi de l'INSEE. Un producteur qui
# n'annonce aucun rythme donne « non indiqué », jamais une estimation (page « Étendue des données », 24 novembre 2026).
NON_INDIQUE = "non indiqué"
SOURCES_INFO = [
    # data.gouv.fr, frequency « daily »
    (r"^RPPS", "Agence du numérique en santé (ANS)", "Licence Ouverte 2.0",
     "https://www.data.gouv.fr/datasets/annuaire-sante-extractions-des-donnees-en-libre-acces-des-professionnels-intervenant-dans-le-systeme-de-sante-rpps",
     "quotidienne"),
    # data.gouv.fr, frequency « daily »
    (r"^FINESS - Activités", "Agence du numérique en santé (ANS)", "Licence Ouverte 2.0",
     "https://www.data.gouv.fr/datasets/finess-activites-1", "quotidienne"),
    # le fichier lu est l'extraction mensuelle du jeu (titre publié « finess-structures-mensuel-AAAAMM.json.gz »), le
    # jeu lui-même est annoncé « daily » sur data.gouv.fr
    (r"^FINESS \(Finess\+\)", "Agence du numérique en santé (ANS)", "Licence Ouverte 2.0",
     "https://www.data.gouv.fr/datasets/finess-structures-1", "mensuelle"),
    # data.gouv.fr, frequency « bimonthly »
    (r"^FINESS", "Ministère chargé de la santé", "Licence Ouverte 2.0",
     "https://www.data.gouv.fr/datasets/finess-extraction-du-fichier-des-etablissements", "tous les deux mois"),
    # page de l'INSEE, aucun rythme annoncé
    (r"^INSEE dossier", "INSEE", "Licence Ouverte 2.0", INSEE_PAGE_DOSSIER, NON_INDIQUE),
    # data.gouv.fr, frequency « annual »
    (r"^INSEE, temps", "INSEE", "Licence Ouverte 2.0 (distancier fondé sur OpenStreetMap, © ses contributeurs)",
     "https://www.data.gouv.fr/datasets/donnees-sur-la-localisation-et-lacces-de-la-population-aux-equipements",
     "annuelle"),
    # data.ameli.fr, aucun rythme annoncé
    (r"^Assurance Maladie, pathologies", "Caisse nationale de l'Assurance Maladie (Cnam)",
     "ODbL 1.0 (partage à l'identique)", "https://data.ameli.fr/explore/dataset/effectifs/", NON_INDIQUE),
    # Licence Ouverte 1.0 (et non 2.0) d'après l'API de data.gouv, champ license « fr-lo », lu le 28 octobre 2026 ;
    # data.gouv.fr, frequency « annual »
    (r"^Assurance Maladie, affections de longue durée", "Caisse nationale de l'Assurance Maladie (Cnam)",
     "Licence Ouverte 1.0", "https://www.data.gouv.fr/datasets/beneficiaires-du-dispositif-des-affections-de-longue-duree-ald",
     "annuelle"),
    # data.caf.fr, s_ben_dep « Mensuelle » (accrualperiodicity « monthly »), s_ben_epci_f « Annuelle »
    (r"^CAF", "Caisse nationale des allocations familiales (CNAF)", "Licence Ouverte 2.0", None,   # page notée par le module
     "mensuelle par département, annuelle par intercommunalité"),
    # data.gouv.fr, frequency « annual » (lu le 18 décembre 2026)
    (r"^SSMSI", "Service statistique ministériel de la sécurité intérieure (SSMSI)", "Licence Ouverte 2.0", SSMSI_PAGE,
     "annuelle"),
    # data.gouv.fr, frequency « punctual », license « fr-lo », Licence Ouverte 1.0 (lus le 18 décembre 2026) ; l'API de
    # l'annuaire est tenue à jour en continu, le site la relit chaque semaine
    (r"^DILA", "Direction de l'information légale et administrative (DILA)", "Licence Ouverte 1.0", DILA_PAGE,
     NON_INDIQUE),
    # catalogue Melodi de l'INSEE, DS_ESTIMATION_POPULATION, accrualPeriodicity « Annuel »
    (r"^INSEE, estimations", "INSEE", "Licence Ouverte 2.0", INSEE_ESTIMATIONS_PAGE, "annuelle"),
    # data.ameli.fr (secteurs conventionnels, honoraires, patientèle, patients en affection de longue durée), aucun
    # rythme annoncé
    (r"^Assurance Maladie", "Caisse nationale de l'Assurance Maladie (Cnam)", "ODbL 1.0 (partage à l'identique)",
     None, NON_INDIQUE),   # page notée par le module
    # Odissé, un rythme par jeu : « ANNUAL » pour les décès par suicide, les gestes auto-infligés et la périnatalité,
    # « BIENNIAL » et « IRREG » pour le tabac, aucun pour les indicateurs du Baromètre
    (r"^Santé publique France", "Santé publique France", "Licence Ouverte 2.0", None,   # page déduite de l'adresse
     "selon l'indicateur : annuelle, tous les deux ans, irrégulière ou non indiquée"),
    # data.drees, aucun rythme annoncé
    (r"^DREES, démographie", "DREES", "Licence Ouverte 2.0", DREES_DEMOGRAPHIE_PAGE, NON_INDIQUE),
    # data.drees, update_frequency « ANNUAL »
    (r"^DREES, accessibilité", "DREES", "Licence Ouverte 2.0",
     "https://data.drees.solidarites-sante.gouv.fr/explore/dataset/530_l-accessibilite-potentielle-localisee-apl/",
     "annuelle"),
    # data.drees, 708_bases-statistiques-sae, frequence-de-mise-a-jour « Annuelle »
    (r"^DREES, (SAE|Statistique annuelle)", "DREES", "Licence Ouverte 2.0", None, "annuelle"),   # page notée par le module
    # data.drees (indicateurs sociaux départementaux), aucun rythme annoncé
    (r"^DREES", "DREES", "Licence Ouverte 2.0", None, NON_INDIQUE),   # page notée par le module
    # dépôt GitHub d'Etalab, aucun rythme annoncé
    (r"^Référentiel", "Etalab, d'après le Code officiel géographique et les populations légales de l'INSEE",
     "Licence Ouverte 2.0", "https://github.com/etalab/decoupage-administratif", NON_INDIQUE),
    # data.gouv.fr, frequency « monthly »
    (r"^Contours", "IGN, ADMIN EXPRESS COG CARTO PE", "Licence Ouverte 2.0", CONTOURS_PAGE_PRODUCTEUR, "mensuelle"),
    # data.gouv.fr, frequency « never », démenti par les versions constatées : aucun rythme retenu
    (r"^HAS, certification", "Haute Autorité de santé (HAS)", "Licence Ouverte 2.0", HAS_PAGE, NON_INDIQUE),
    # data.gouv.fr, frequency « daily »
    (r"^HAS, évaluation", "Haute Autorité de santé (HAS)", "Licence Ouverte 2.0", HAS_ESSMS_PAGE, "quotidienne"),
    # data.gouv.fr, frequency « monthly »
    (r"^INSEE, répertoire Sirene", "Institut national de la statistique et des études économiques (INSEE)",
     "Licence Ouverte 2.0", SIRENE_PAGE, "mensuelle"),
    # data.gouv.fr, frequency « weekly »
    (r"^ANS, offres de santé", "Agence du numérique en santé (ANS), Répertoire opérationnel des ressources",
     "Licence Ouverte 2.0", "https://www.data.gouv.fr/datasets/offres-de-sante-sanitaire-medico-social-et-de-ville-en-"
     "france-metropolitaine-et-drom-1", "hebdomadaire"),
    # service interrogé à la demande, sans version publiée
    (r"^IGN, géocodage", "IGN, service de géocodage de la Géoplateforme (Base Adresse Nationale)", "Licence Ouverte 2.0",
     "https://geoservices.ign.fr/documentation/services/services-geoplateforme/geocodage", NON_INDIQUE),
    # page de l'INSEE, aucun rythme annoncé
    (r"^INSEE, données carroyées", "Institut national de la statistique et des études économiques (INSEE)",
     "Licence Ouverte 2.0", INSEE_CARREAUX_PAGE, NON_INDIQUE),
]
# un rythme qui n'est pas celui que le producteur annonce pour le jeu, dit sous le tableau des sources de la page
# « Étendue des données » (relecture indépendante du 24 novembre 2026)
RYTHME_NOTES = {
    r"^FINESS \(Finess\+\)": "FINESS : data.gouv.fr annonce une mise à jour quotidienne du jeu ; les données de ce "
                               "site proviennent de l’extraction mensuelle qu’il publie, d’où « mensuelle »",
}

# ---------------------------------------------------------------- France Travail (optionnel)
FT_TOKEN = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
FT_OFFRES = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
FT_SCOPE = "api_offresdemploiv2 o2dsoffre"
# Codes ROME et profession correspondante (à vérifier si France Travail fait évoluer le ROME)
FT_ROME = {
    "K1104": "psychologue",
    "J1102": "medecin_generaliste",
    "J1506": "infirmier",
    "J1404": "masseur_kinesitherapeute",
    "J1406": "orthophoniste",
}

# ---------------------------------------------------------------- Professions
# Chaque entrée associe un motif (sur le libellé normalisé) à un identifiant, un libellé, un groupe
# et une famille. La famille sépare l'offre en santé mentale du reste de l'offre de soins. Pour
# changer le classement d'une profession, il suffit de modifier sa famille ici.
# Classement validé avec l'auteur le 3 octobre 2026. Psychomotriciens, orthophonistes, ergothérapeutes
# et infirmiers restent en « Santé » au sens strict. Ceux qui travaillent dans un établissement
# psychiatrique sont repris dans le périmètre élargi (voir FINESS_SANTE_MENTALE).
FAMILLES = [SANTE_MENTALE, SANTE]
# partie « Selon la source, l'année et le mode d'exercice » des fiches de profession, et ses figures au format
# d'une revue (FIGURES_REVUE) : réservée pour une édition suivante (17 décembre 2026) ; son code n'est pas encore
# dans ce dépôt, et rien n'en paraît tant que PARTIE_PROFESSIONS est faux (test_partie_professions_retenue...)
FIGURES_REVUE = ["psychologue"]
PARTIE_PROFESSIONS = False
# du répertoire aux personnes comptées : colonne de parcours_activites.csv, intitulé de l'étape, raison de l'écart
# avec l'étape précédente ; mêmes intitulés et même ordre dans la figure du parcours et dans les rapports
ETAPES_PARCOURS = [("inscrits", "Inscrits au RPPS, hors étudiants", ""),
                   ("avec_activite", "Avec au moins une activité déclarée", "sans activité déclarée"),
                   ("france", "Exerçant en métropole ou dans les DROM",
                    "n'exercent que dans une collectivité d'outre-mer, hors du champ"),
                   ("avec_lieu", "Avec au moins une activité dans une commune",
                    "sans commune d'exercice (remplacements, exercice sans site fixe, commune non reconnue)"),
                   ("dans_densites", "Comptés dans les densités des territoires",
                    "sans soins aux patients ou en téléconsultation seulement")]
PROFESSIONS = [
    (r"psychologue", "psychologue", "Psychologue", "Psychologie et psychothérapie", SANTE_MENTALE),
    (r"psychotherapeute", "psychotherapeute", "Psychothérapeute", "Psychologie et psychothérapie", SANTE_MENTALE),
    (r"psychomotricien", "psychomotricien", "Psychomotricien", "Rééducation", SANTE),
    (r"orthophoniste", "orthophoniste", "Orthophoniste", "Rééducation", SANTE),
    (r"orthoptiste", "orthoptiste", "Orthoptiste", "Rééducation", SANTE),
    (r"ergotherapeute", "ergotherapeute", "Ergothérapeute", "Rééducation", SANTE),
    (r"kinesitherapeute", "masseur_kinesitherapeute", "Masseur-kinésithérapeute", "Rééducation", SANTE),
    (r"pedicure|podologue", "pedicure_podologue", "Pédicure-podologue", "Rééducation", SANTE),
    (r"dieteticien", "dieteticien", "Diététicien", "Rééducation", SANTE),
    (r"infirmier", "infirmier", "Infirmier", "Premier recours", SANTE),
    (r"sage.?femme", "sage_femme", "Sage-femme", "Premier recours", SANTE),
    (r"chirurgien.?dentiste", "chirurgien_dentiste", "Chirurgien-dentiste", "Premier recours", SANTE),
    (r"pharmacien", "pharmacien", "Pharmacien", "Premier recours", SANTE),
    (r"audio.?prothesiste", "audioprothesiste", "Audioprothésiste", "Appareillage", SANTE),
    (r"opticien", "opticien_lunetier", "Opticien-lunetier", "Appareillage", SANTE),
    (r"orthopediste|orthesiste|orthoprothesiste|podo.?orthesiste|ocularis|epithesiste", "appareilleur", "Appareilleur",
     "Appareillage", SANTE),
    (r"manipulateur", "manipulateur_erm", "Manipulateur en électroradiologie", "Médico-technique", SANTE),
    (r"technicien de laboratoire", "technicien_labo", "Technicien de laboratoire", "Médico-technique", SANTE),
    (r"physicien medical", "physicien_medical", "Physicien médical", "Médico-technique", SANTE),
    (r"assistant dentaire", "assistant_dentaire", "Assistant dentaire", "Premier recours", SANTE),
    (r"osteopathe", "osteopathe", "Ostéopathe", "Rééducation", SANTE),
    (r"chiropracteur", "chiropracteur", "Chiropracteur", "Rééducation", SANTE),
]
# Spécialités des médecins (libellé normalisé de la spécialité ordinale), par ordre de priorité.
# Chaque médecin reçoit une seule spécialité, celle de son inscription à l'Ordre. Groupes des spécialités (version 2,
# validés le 11 octobre 2026), d'après le partage des diplômes d'études spécialisées entre spécialités
# médicales, chirurgicales et médico-techniques, plus la prévention et la santé publique, qui ne sont pas des soins
# à la population.
G_MED, G_CHIR, G_TECH, G_PREV = ("Spécialités médicales", "Spécialités chirurgicales", "Spécialités médico-techniques",
                                 "Prévention et santé publique")
GROUPES_SPECIALITES = [G_MED, G_CHIR, G_TECH, G_PREV]
SPECIALITES_MEDECINS = [
    (r"psychiatr.*(enfant|adolescent)|pedopsychiatr", "pedopsychiatre", "Pédopsychiatre", "Psychiatrie", SANTE_MENTALE),
    (r"psychiatr", "psychiatre", "Psychiatre", "Psychiatrie", SANTE_MENTALE),
    (r"medecine generale", "medecin_generaliste", "Médecin généraliste", "Premier recours", SANTE),
    # « pédiatrie » seulement, pas la chirurgie pédiatrique ni la réanimation pédiatrique (vérifié le 5 octobre 2026)
    (r"\bpediatrie\b", "pediatre", "Pédiatre", G_MED, SANTE),
    (r"neurolog", "neurologue", "Neurologue", G_MED, SANTE),
    (r"geriatr", "geriatre", "Gériatre", G_MED, SANTE),
    # « gyneco » couvre aussi le DES de 2017 « Gynéco-obstétrique et Gynéco médicale option... »
    (r"gyneco", "gynecologue", "Gynécologue", G_CHIR, SANTE),
    (r"ophtalmolog", "ophtalmologue", "Ophtalmologue", G_CHIR, SANTE),
    # « Méd cardiovasculaire opt... » est le DES de cardiologie depuis 2017, la chirurgie cardio-vasculaire est exclue
    (r"cardiolog|\bmed\w* cardiovasculaire", "cardiologue", "Cardiologue", G_MED, SANTE),
    (r"dermatolog", "dermatologue", "Dermatologue", G_MED, SANTE),
    # Spécialités ajoutées le 11 octobre 2026 (version 2), placées après les précédentes pour que les médecins déjà
    # classés le restent. Libellés anciens et diplômes de la réforme de 2017 réunis (inventaire du fichier
    # savoir-faire du RPPS du 10 octobre 2026). L'ordre compte, la radiothérapie avant la radiologie et l'oncologie,
    # l'anesthésie avant la réanimation, la chirurgie pédiatrique avant l'orthopédie.
    (r"radiotherap|radio therap", "radiotherapeute", "Radiothérapeute", G_TECH, SANTE),
    (r"anesthes", "anesthesiste", "Anesthésiste-réanimateur", G_TECH, SANTE),
    (r"^oncologie", "oncologue", "Oncologue médical", G_MED, SANTE),
    (r"hematolog", "hematologue", "Hématologue", G_MED, SANTE),
    (r"chirurgie infantile|chirurgie pediatrique", "chirurgien_pediatrique", "Chirurgien pédiatrique", G_CHIR, SANTE),
    (r"gastro entero", "gastro_enterologue", "Gastro-entérologue", G_MED, SANTE),
    (r"pneumolog", "pneumologue", "Pneumologue", G_MED, SANTE),
    (r"medecine interne", "interniste", "Médecin interniste", G_MED, SANTE),
    (r"medecine d urgence", "urgentiste", "Médecin urgentiste", G_MED, SANTE),
    (r"medecine physique|readaptation", "medecin_mpr", "Médecin de médecine physique et de réadaptation", G_MED, SANTE),
    (r"rhumatolog", "rhumatologue", "Rhumatologue", G_MED, SANTE),
    (r"endocrinolog|diabetolog", "endocrinologue", "Endocrinologue", G_MED, SANTE),
    (r"nephrolog", "nephrologue", "Néphrologue", G_MED, SANTE),
    (r"medecine vasculaire", "medecin_vasculaire", "Médecin vasculaire", G_MED, SANTE),
    (r"medecine intensive|reanimation", "reanimateur", "Médecin réanimateur", G_MED, SANTE),
    (r"maladies infectieuses", "infectiologue", "Infectiologue", G_MED, SANTE),
    (r"allergolog", "allergologue", "Allergologue", G_MED, SANTE),
    (r"orthoped", "chirurgien_orthopediste", "Chirurgien orthopédiste", G_CHIR, SANTE),
    (r"\bo r l\b|\borl\b|oto rhino", "orl", "Oto-rhino-laryngologiste (ORL)", G_CHIR, SANTE),
    (r"urolog", "urologue", "Urologue", G_CHIR, SANTE),
    (r"viscerale", "chirurgien_visceral", "Chirurgien viscéral et digestif", G_CHIR, SANTE),
    (r"plastique", "chirurgien_plasticien", "Chirurgien plasticien", G_CHIR, SANTE),
    (r"maxillo|stomatolog|chirurgie orale", "chirurgien_maxillo_facial", "Chirurgien maxillo-facial et stomatologue",
     G_CHIR, SANTE),
    (r"chirurgie vasculaire", "chirurgien_vasculaire", "Chirurgien vasculaire", G_CHIR, SANTE),
    (r"neuro ?chirurg", "neurochirurgien", "Neurochirurgien", G_CHIR, SANTE),
    (r"thoracique", "chirurgien_thoracique", "Chirurgien thoracique et cardiovasculaire", G_CHIR, SANTE),
    (r"chirurgie generale", "chirurgien_general", "Chirurgien général", G_CHIR, SANTE),
    (r"radiolog|radio diagnostic|imagerie medicale", "radiologue", "Radiologue", G_TECH, SANTE),
    (r"biologie medicale", "biologiste", "Biologiste médical", G_TECH, SANTE),
    (r"anatomie", "anatomopathologiste", "Anatomopathologiste", G_TECH, SANTE),
    (r"medecine nucleaire", "medecin_nucleaire", "Médecin nucléaire", G_TECH, SANTE),
    (r"medecine du travail", "medecin_travail", "Médecin du travail", G_PREV, SANTE),
    (r"sante publique", "medecin_sante_publique", "Médecin de santé publique", G_PREV, SANTE),
]
# spécialités ajoutées en version 2, regroupées sous « autre spécialité » dans le périmètre élargi de la santé
# mentale, où elles sont trop peu nombreuses une à une (build.perimetre_elargi)
SPECIALITES_AJOUTEES = [e[1] for e in SPECIALITES_MEDECINS[[e[1] for e in SPECIALITES_MEDECINS].index("dermatologue") + 1:]]
MEDECIN_AUTRE = ("medecin_autre", "Médecin, autre spécialité", "Autres médecins", SANTE)
MEDECIN_INCONNU = ("medecin_non_precise", "Médecin, spécialité non renseignée", "Autres médecins", SANTE)
# Repère « médecins spécialistes, ensemble » (version 2, 11 octobre 2026), chaque médecin spécialiste compté une fois
# quelle que soit sa spécialité, hors généralistes, comme dans les séries de la DREES. Il réunit les spécialités et ne
# s'y ajoute pas (nature « ensemble », préfixe écarté des sommes comme les qualifications).
PREFIXE_ENSEMBLE = "ens_"
ENSEMBLE_SPECIALISTES = ("ens_medecin_specialiste", "Médecin spécialiste (toutes spécialités)", "Médecins spécialistes, ensemble",
                         SANTE, "ensemble")
# Précision « exercice surtout salarié », écrite pour toute spécialité dont moins d'un tiers des médecins exercent en
# libéral (calculée à chaque exécution, build.limites_specialites), validée le 11 octobre 2026
SEUIL_LIBERAL_SPECIALITE = 1 / 3
GROUPE_AUTRES = ("Autres", SANTE)   # libellés RPPS non reconnus par les motifs ci-dessus
# Libellés RPPS qui ne désignent pas une profession de soin et sont écartés des comptages.
# « Acteur du système de santé caractérisé par un rôle » regroupe environ 65 000 personnes
# (personnels administratifs et d'appui) dans l'extraction du 3 octobre 2026.
PROFESSIONS_EXCLUES = [r"caracterise par un role"]

# Qualifications complémentaires des médecins. Elles ne remplacent pas la spécialité, elles
# s'y ajoutent. Un médecin peut donc être compté à la fois comme psychiatre et dans
# « psychiatrie de l'enfant, toutes voies ». Ces comptages ne doivent jamais être additionnés
# aux professions. Motif sur le libellé du savoir-faire, tous types confondus (spécialité,
# compétence, capacité, DESC, FST, droit d'exercice complémentaire).
QUALIFICATIONS_MEDECINS = [
    (r"psychiatr.*(enfant|adolescent)|pedopsychiatr", "q_psychiatrie_enfant",
     "Psychiatre qualifié pour l'enfant et l'adolescent (toutes voies)", SANTE_MENTALE),
    (r"addictolog", "q_addictologie", "Médecin qualifié en addictologie", SANTE_MENTALE),
]
GROUPE_QUALIFICATIONS = "Qualifications complémentaires"

# ---------------------------------------------------------------- Santé mentale, périmètre élargi
# Catégories FINESS d'établissements psychiatriques ou médico-psychologiques. Tout professionnel
# salarié d'un de ces établissements entre dans le périmètre élargi, quelle que soit sa profession.
# L'hôpital de jour psychiatrique n'a pas de catégorie propre, il est enregistré sous le CHS ou le
# CMP dont il dépend. Les services de psychiatrie des hôpitaux généraux (catégorie 355) ne sont pas
# repérables et restent hors périmètre. Codes vérifiés dans le flux FINESS du 4 mai 2026 et Finess+
# de septembre 2026 (le 3 octobre 2026).
FINESS_SANTE_MENTALE = {
    "292": "Centre hospitalier spécialisé en psychiatrie (CHS, EPSM)",
    "156": "Centre médico-psychologique (CMP)",
    "425": "Centre d'accueil thérapeutique à temps partiel (CATTP)",
    "161": "Maison de santé spécialisée en psychiatrie",
    "444": "Centre de crise et d'accueil permanent en psychiatrie",
    "430": "Centre de postcure psychiatrique",
    "412": "Appartement thérapeutique",
    "366": "Atelier thérapeutique",
    "415": "Service médico-psychologique régional (SMPR, prison)",
    "189": "Centre médico-psycho-pédagogique (CMPP)",
    "221": "Bureau d'aide psychologique universitaire (BAPU)",
    "197": "Centre de soins, d'accompagnement et de prévention en addictologie (CSAPA)",
}
PREFIXE_ELARGI = "esm_"
GROUPE_ELARGI = "Salariés des établissements psychiatriques (périmètre élargi)"
ELARGI_EFFECTIF_MIN = 100   # en dessous, la profession n'est pas présentée dans le périmètre élargi

# Professions retenues pour les analyses les plus coûteuses (modèles, typologie, spatial)
PROFESSIONS_PRINCIPALES = [
    "psychologue", "psychiatre", "pedopsychiatre", "medecin_generaliste", "infirmier",
    "masseur_kinesitherapeute", "orthophoniste", "psychomotricien", "pharmacien",
    "chirurgien_dentiste", "sage_femme", "pediatre", "ens_medecin_specialiste",
]

# Public concerné par une profession, pour la densité rapportée à ce public (indicateurs de part de
# config.CONTEXTE additionnés). Le recensement publie les moins de 15 ans, pas les moins de 18 ans.
PUBLICS_CIBLES = {
    "pedopsychiatre": (["part_0_14"], "moins de 15 ans"),
    "q_psychiatrie_enfant": (["part_0_14"], "moins de 15 ans"),
    "pediatre": (["part_0_14"], "moins de 15 ans"),
    # orthophonistes et psychomotriciens retirés le 12 octobre 2026 (remarque), ils soignent tous les âges
    # (LIMITES["prof:orthophoniste"] et ["prof:psychomotricien"])
    "geriatre": (["part_65_79", "part_80p"], "65 ans et plus"),
}

# Population concernée (remarque du 9 novembre 2026, chantier accepté le même jour) : une structure ou une
# profession qui sert un public précis se mesure aussi sur ce public. « Pour la moitié des habitants, la maternité la
# plus proche est à moins de 5,5 km » compte tous les habitants, alors que les femmes en âge d'avoir un enfant vivent
# plus souvent en ville. Publics lus dans le dossier complet de l'INSEE (communes), additionnés par tranche d'âge.
PUBLICS_CONCERNES = {
    "naissances": (["naissances"], "enfants nés entre les deux derniers recensements"),
    "femmes_15_39": (["f1524", "f2539"], "femmes de 15 à 39 ans"),
    "moins_15": (["pop0014"], "moins de 15 ans"),
    "plus_65": (["pop6579", "pop80p"], "65 ans et plus"),
    "plus_80": (["pop80p"], "80 ans et plus"),
}
# Une seule définition du public d'un type (un chiffre calculé en un seul endroit, relecture indépendante du 9 novembre 2026) : un type
# qui a déjà un dénominateur au registre des structures (config.LIEUX_PROFIL, densités publiées) garde ce public, lu par
# lieux_profil ; PUBLIC_DES_LIEUX ne nomme que les types qui n'en ont pas. Les naissances récentes (cumulées entre les
# deux derniers recensements, au domicile de la mère) servent pour la naissance et la petite enfance : la médiane des
# femmes de 15 à 39 ans comptait les étudiantes, plus urbaines, et les moins de 15 ans éloignaient la PMI de 2 km.
PUBLIC_DES_LIEUX = {
    "lieu_maternite": "naissances", "lieu_neonatalogie": "naissances", "lieu_perinatal_proximite": "naissances",
    "lieu_pmi": "naissances", "lieu_hc_psy_enfants": "moins_15", "lieu_itep": "moins_15",
    "lieu_polyhandicap_enfants": "moins_15", "lieu_tnd": "moins_15", "lieu_geriatrie": "plus_65",
    "lieu_alzheimer": "plus_65",
}
# parts de contexte du registre (lieux_profil.denominateur) et public de même définition, communes de l'INSEE
PUBLIC_DU_DENOMINATEUR = {("part_0_14",): "moins_15", ("part_80p",): "plus_80", ("part_65_79", "part_80p"): "plus_65"}
# types écartés, avec la raison : les résidents d'un EHPAD sont comptés dans la commune de l'EHPAD, la distance des
# 80 ans et plus y serait en partie produite par la mesure elle-même (9,9 % de 80 ans et plus dans les communes de 500
# à 3 000 habitants qui ont un EHPAD, 5,1 % dans les autres, relecture du 9 novembre 2026)
PUBLIC_EXCLUS = {"lieu_ehpad": "résidents comptés dans la commune de l'établissement"}
# chiffres de la population concernée : écrits en brouillon seulement jusqu'à la validation de leur
# présentation sur maquette, donnée le 10 novembre 2026 (« Oui, je valide la maquette », captures de
# prototypes/population_concernee/) ; publiés à partir de l'édition suivante, mise en ligne
POPULATION_CONCERNEE_PUBLIEE = True

# Professions croisées avec les indicateurs de besoin en santé mentale (quadrants offre et besoin)
PROFESSIONS_QUADRANTS = ["psychiatre", "psychologue", "q_psychiatrie_enfant", "medecin_generaliste"]
# régression géographiquement pondérée du lien avec le niveau de vie : professions présentes dans au moins une
# intercommunalité sur deux (décision du 23 octobre 2026, au-delà des trois professions d'origine)
GWR_PRESENCE_MIN = 0.5
# part de l'exercice libéral par territoire, indicateur de « Croiser deux indicateurs » (demande du 23 octobre
# 2026). Calculée seulement quand le territoire compte au moins PART_LIBERAL_EFFECTIF_MIN professionnels de la
# profession (en dessous, une ou deux personnes font passer la part de 0 à 100 %), pour les professions principales où
# libéraux et salariés pèsent tous deux en France et qui atteignent ce minimum dans au moins un département sur deux
PART_LIBERAL_EFFECTIF_MIN = 10
PART_LIBERAL_BORNES = (0.10, 0.90)
PART_LIBERAL_PRESENCE_MIN = 0.5

# Paires de professions testées pour la substitution ou le cumul (point 8 du chantier 4)
PAIRES_SUBSTITUTION = [("medecin_generaliste", "psychologue"), ("medecin_generaliste", "psychiatre"),
                       ("psychologue", "psychiatre"), ("psychiatre", "pedopsychiatre"),
                       ("orthophoniste", "psychomotricien"), ("pediatre", "medecin_generaliste"),
                       ("infirmier", "medecin_generaliste")]

# Effectif minimal publié dans les croisements très fins (liens entre territoires)
SECRET_MIN = 3

# Regroupement des secteurs d'activité du RPPS pour « qui porte l'offre » (libellés officiels, motifs normalisés)
SECTEURS_GROUPES = [
    (r"cabinet|exercice en societe|maison de sante|pole de sante", "Libéral (cabinet, société, maison de santé)"),
    (r"etablissement public de sante|hopitaux militaires", "Hôpital public"),
    (r"prive", "Établissement de santé privé"),
    (r"handicap|personnes agees|protection enfance|hebergt readaptation|aide a la famille", "Médico-social"),
    (r"centres? de sante", "Centre de santé"),
]
SECTEUR_AUTRE = "Autre ou non renseigné"

# Catégorie de chaque secteur d'activité du RPPS (décision du 4 octobre 2026, voir
# docs/note_secteurs_hors_soins.md). Motif sur le libellé normalisé (util.norm), professions concernées (None pour
# toutes), catégorie. La première ligne qui correspond l'emporte, un secteur absent de la liste relève des soins.
#   soins                 soins à la population, chiffres principaux (densités, cartes, comparaisons)
#   public_particulier    soins ou prévention pour un public particulier, gardés dans les chiffres principaux
#                         et repérables dans les fichiers
#   a_distance            soins à distance pour une société de téléconsultation, déclarés à l'adresse de son siège,
#                         donc impossibles à rattacher au territoire des patients. Ce sont bien des soins (remarque
#                         du 12 octobre 2026), retirés des densités et comptés à part.
#   sans_soins            activités sans soins à la population, souvent déclarées au siège d'un organisme, retirées
#                         des densités et comptées à part, territoire par territoire. Les personnes restent dans
#                         l'effectif national.
SECTEUR_TELECONSULTATION = r"teleconsultation"
MEDECINS = ({x[1] for x in SPECIALITES_MEDECINS} | {MEDECIN_AUTRE[0], MEDECIN_INCONNU[0]}
            | {x[1] for x in QUALIFICATIONS_MEDECINS})
SECTEURS_CATEGORIES = [
    (SECTEUR_TELECONSULTATION, None, "a_distance"),
    (r"^organisme de securite sociale$", None, "sans_soins"),          # contrôle médical
    (r"^autres structures du ssa$", None, "sans_soins"),              # un seul établissement, « SSA Paris »
    (r"^assurances privees$", None, "sans_soins"),
    (r"^fab exploit import med dm$|^repart distrib medicament", None, "sans_soins"),
    (r"^com marketing consulting media$", None, "sans_soins"),
    (r"^recrutement gestion rh$", None, "sans_soins"),
    (r"^ordre de professionnels de sante$", None, "sans_soins"),
    (r"^siege social d es", None, "sans_soins"),
    (r"^recherche$", None, "sans_soins"),
    (r"^entreprise d interim$", None, "sans_soins"),                 # déclarée à l'adresse de l'agence
    # Services de l'État et des départements. Pour les médecins, surtout de l'administration (ARS, préfectures,
    # ministères, MDPH, OFII). Pour les autres professions, surtout des soins pour un public particulier
    # (psychologues et infirmiers de l'Éducation nationale, infirmiers de PMI, services sociaux des départements).
    (r"^ministere serv deconcentres$", MEDECINS, "sans_soins"),
    (r"^ministere serv deconcentres$", None, "public_particulier"),
    (r"^prev et soins en entreprise$|^services de prevention et de sante au travail$"
     r"|^entreprises industrielles et tertiaires", None, "public_particulier"),
    (r"^etablissement scolaire universitaire$|^etab d enseignement$", None, "public_particulier"),
    (r"^collectivites territoriales$", None, "public_particulier"),
    (r"^incendies et secours$|^services departementaux d incendie", None, "public_particulier"),
    (r"^hopitaux militaires$", None, "public_particulier"),
    (r"^centre de transfusion sanguine$", None, "public_particulier"),
]
CATEGORIES_SECTEURS = {"soins": "Soins à la population", "public_particulier": "Public particulier",
                       "a_distance": "Soins à distance (téléconsultation)",
                       "sans_soins": "Sans soins à la population"}
# catégories retirées des densités, comptées à part dans chaque territoire où elles sont déclarées
CATEGORIES_HORS_DENSITES = ("a_distance", "sans_soins")

# Loi inverse des soins (Tudor Hart), indicateurs de besoin qui classent les départements et professions testées
# ---------------------------------------------------------------- limites connues des données
# Demande du 5 octobre 2026. Chaque fois qu'une donnée risque d'être sous-déclarée ou incomplète, le dire
# là où elle est montrée et renvoyer vers la source qui l'établit. Sources lues et vérifiées le 5 octobre 2026
# (note docs/note_suicide_ile_de_france_2026-10-05.md). Clés, identifiant d'indicateur, « prof:<profession> » ou
# « route ». « territoires », précision propre à certains départements.
SRC_SPF_IDF_2024 = ("Santé publique France, Conduites suicidaires en Île-de-France, bilan 2024",
                    "https://www.santepubliquefrance.fr/regions-et-territoires/ile-de-france/bulletin-regional/conduites-suicidaires-en-ile-de-france-bilan-2024")
SRC_ONS_FICHE14 = ("Observatoire national du suicide, 5e rapport, fiche 14 (DREES)",
                   "https://drees.solidarites-sante.gouv.fr/sites/default/files/2022-09/Fiche%2014%20-%20Donn%C3%A9es%20%C3%A9pid%C3%A9miologiques%20sur%20les%20d%C3%A9c%C3%A8s%20par%20suicide%20en%20France%20en%202017.pdf")
SRC_DREES_INFIRMIERES = ("DREES, démographie des infirmières et des aides-soignantes, données détaillées (mars 2025)",
                         "https://drees.solidarites-sante.gouv.fr/communique-de-presse-jeux-de-donnees/jeux-de-donnees/250325_DATA_d%C3%A9mographie-infirmieres-aides-soignantes-donnees")
SRC_ANS_BASCULE = ("Agence du numérique en santé, bascule des professionnels ADELI dans le RPPS",
                   "https://esante.gouv.fr/offres-services/annuaire-sante/bascule-des-professionnels-adeli-dans-le-rpps")
SRC_INSEE_ROUTE = ("INSEE, données sur la localisation et l'accès de la population aux équipements",
                   "https://www.data.gouv.fr/datasets/donnees-sur-la-localisation-et-lacces-de-la-population-aux-equipements")
SRC_DREES_SAE = ("DREES, bases statistiques de la SAE", "https://data.drees.solidarites-sante.gouv.fr/explore/dataset/708_bases-statistiques-sae/")
DEPS_ILE_DE_FRANCE = ["75", "77", "78", "91", "92", "93", "94", "95"]
DEPS_PACA_CORSE = ["04", "05", "06", "13", "83", "84", "2A", "2B"]
SRC_ALD = ("Assurance Maladie, bénéficiaires du dispositif des ALD (data.gouv)",
           "https://www.data.gouv.fr/datasets/beneficiaires-du-dispositif-des-affections-de-longue-duree-ald")
SRC_ALD_DEMANDE = ("ameli.fr, demande de prise en charge en ALD",
                   "https://www.ameli.fr/assure/droits-demarches/maladie-accident-hospitalisation/affection-longue-duree-ald/demande-prise-en-charge-en-ald")
SRC_ALD_HTA = ("Décret n° 2011-726 du 24 juin 2011 (Légifrance)", "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000024249276/")
SRC_CAF_MSA = ("Mon parcours handicap, la Caf et la MSA",
               "https://www.monparcourshandicap.gouv.fr/principaux-interlocuteurs/la-caf-et-la-msa")
SRC_FINESS = ("FINESS, établissements sanitaires et médico-sociaux (Finess+, data.gouv)",
              "https://www.data.gouv.fr/datasets/finess-structures-1")
SRC_ROR = ("Agence du numérique en santé, offres de santé du Répertoire opérationnel des ressources (data.gouv)",
           "https://www.data.gouv.fr/datasets/offres-de-sante-sanitaire-medico-social-et-de-ville-en-france-metropolitaine-et-drom-1")
SRC_ARS_MARTINIQUE = ("ARS Martinique, offre de soins en psychiatrie (document de 2018)",
                      "https://www.martinique.ars.sante.fr/media/9531/download")
SRC_RPPS = ("Annuaire santé, extractions en libre accès du RPPS (data.gouv)",
            "https://www.data.gouv.fr/datasets/annuaire-sante-extractions-des-donnees-en-libre-acces-des-professionnels-intervenant-dans-le-systeme-de-sante-rpps")
FINESS_CMP = "156"   # catégorie FINESS des centres médico-psychologiques

# ---------------------------------------------------------------- lieux de soins, ROR et FINESS réunis
# Extraction « Offres de santé » du Répertoire opérationnel des ressources (ROR), Agence du numérique en santé, un zip
# par région, mis à jour chaque semaine, Licence Ouverte (vérifié le 12 octobre 2026 sur l'API de data.gouv).
ROR_JEU = "offres-de-sante-sanitaire-medico-social-et-de-ville-en-france-metropolitaine-et-drom-1"
ROR_PAGE = "https://www.data.gouv.fr/datasets/" + ROR_JEU
# identifiants des structures dans le fichier IHE CSD (numéro FINESS, catégorie d'établissement FINESS)
ROR_OID_FINESS = "1.2.250.1.213.3.2"
ROR_OID_IDNST = "1.2.250.1.71.4.2.2"   # identifiant national de structure, 1 suivi du numéro FINESS
ROR_OID_CATEGORIE_FINESS = "1.2.250.1.213.1.6.1.8"
# Nomenclatures de l'ANS (NOS) dont les codes sont repris ici, vérifiées le 12 octobre 2026 sur mos.esante.gouv.fr,
# catégorie d'organisation (TRE_R244), champ d'activité (TRE_R227), mode de prise en charge (TRE_R213)
ROR_NOMENCLATURE = "https://mos.esante.gouv.fr/NOS/TRE_R244-CategorieOrganisation/"
ROR_CHAMP_VILLE = "05"   # consultations de ville, déclarées seulement en Île-de-France, écartées
# Géocodage des adresses sans coordonnées dans FINESS, service de l'IGN sur la Géoplateforme qui remplace l'API Adresse
# de data.gouv depuis janvier 2026 (vérifié le 12 octobre 2026), Base Adresse Nationale, Licence Ouverte
GEOCODAGE_CSV = "https://data.geopf.fr/geocodage/search/csv"
GEOCODAGE_PAGE = "https://geoservices.ign.fr/documentation/services/services-geoplateforme/geocodage"
GEOCODAGE_SCORE_MIN = 0.5
# point d'une commune dans la Base Adresse Nationale (résultat de type commune, le chef-lieu), même service, recherche
# simple, vérifié le 29 octobre 2026 (Saint-Laurent-du-Maroni, 5,488 N, 53,999 O, en ville)
GEOCODAGE_RECHERCHE = "https://data.geopf.fr/geocodage/search"
# modes de prise en charge (TRE_R213) regroupés
MODES_CONSULTATION = {"02", "20", "32", "54", "57"}
MODES_HC = {"28", "34"}
MODES_TEMPS_PARTIEL = {"29", "30", "42", "47"}
CHAMP_PSY = "03"
# Une unité est réservée aux enfants et aux adolescents quand l'âge maximal de ses patients ne dépasse pas cette
# limite (des CMP pour enfants et adolescents déclarent 21 ans, constat du 12 octobre 2026 dans le Haut-Rhin), ou
# quand son nom le dit
AGE_MAX_ENFANTS = 21
# « CMP ENFANCE ET SURDITE » (constat C8 du 16 novembre 2026)
# « CMP EA » en deux mots, enfants et adolescents (« CMP EA LANGUEDOC GRAULHET », FINESS seul, compté sans public,
# relecture du 22 novembre 2026)
# « CMPE » : CMP pour enfants du CH de Plaisir (relecture de l'édition du 11 décembre 2026)
NOM_ENFANTS = r"enfant|enfance|adolescen|\bados?\b|pedo|infanto|juvenil|bebe|perinat|cmpea|cmpi\b|\bcmpe\b|\bcmp e ?a\b|\bcmp i ?j\b"
# décision 1 du chantier des structures, acceptée le 16 novembre 2026 : un territoire dont cette part au moins des CMP
# du public relève d'établissements vérifiés n'est pas masqué par la règle des 50 % de la SAE (lieux.manques_sae) ; seuls
# comptent les établissements dont toutes les sources ont moins de VERIFICATION_SOURCE_ANS ans (une page actuelle non
# datée compte comme récente), et un lieu de CMP est une adresse et un public (lieux.un_lieu_par_adresse_cmp)
MASQUAGE_PAR_VERIFICATION = True
PART_VERIFIEE_MIN = 0.9
VERIFICATION_SOURCE_ANS = 3
CMP_UN_LIEU_PAR_ADRESSE = True
# même rue sans numéro d'un côté : même lieu à moins de cette distance, même gestionnaire ou même code de secteur (17 novembre 2026)
CMP_MEME_RUE_M = 150
# décision 2, acceptée le 16 novembre 2026 : types écrits « non recensé » partout malgré leur présence dans presque tous
# les départements, parce qu'une référence indépendante montre qu'une grande part manque : les PMI, 1 152 dans la liste
# pour 4 616 points fixes de consultation déclarés à la DREES en 2024 (enquête Aide sociale, volet PMI)
LIEUX_NON_RECENSES: set = {"lieu_pmi"}
# types d'activité qui ne se tiennent qu'à l'hôpital : une unité de ces types sans adresse propre est à son site FINESS
# (lieux.localiser, constat C3 du 16 novembre 2026)
TYPES_INTERNES_HOPITAL = {"lieu_maternite", "lieu_neonatalogie", "lieu_urgences", "lieu_soins_non_programmes",
                          "lieu_reanimation", "lieu_chirurgie", "lieu_medecine", "lieu_cardiologie", "lieu_neurologie",
                          "lieu_pediatrie", "lieu_geriatrie", "lieu_cancerologie", "lieu_soins_palliatifs", "lieu_usld"}
# (ni la réadaptation, ni la dialyse, ni l'hospitalisation en psychiatrie, qui ont souvent un autre site du même numéro)
# nom d'une unité interne à l'hôpital, quelle que soit sa catégorie (« Bloc obstétrical - Salles de césarienne »)
NOM_UNITE_INTERNE = r"\bbloc\b|\bsalles? de (?:cesarienne|pretravail|travail|naissance|reveil)"
# Mots qui ne désignent jamais une commune quand on cherche la commune d'une unité dans son nom (beaucoup d'unités de
# psychiatrie du ROR n'ont pas de commune propre, constat du 12 octobre 2026)
MOTS_NON_COMMUNES = {"centre", "pavillon", "secteur", "adulte", "adultes", "enfant", "enfants", "psy", "maison",
                     "hopital", "clinique", "consultation", "consultations", "cmp", "cattp", "cattg", "unite", "pole",
                     "service", "soins", "accueil", "jour", "nuit", "equipe", "mobile", "site", "antenne",
                     "intersecteur", "ado", "ados", "age", "avance", "sud", "nord", "est", "ouest", "ville", "val",
                     "plaine", "bourg", "village",
                     # prénom dans un nom d'unité (CMP Marie-Béatrice de Menton, pas la commune de Marie)
                     "marie"}
# Nom de l'établissement gestionnaire cité à la fin du nom d'une unité (« CMP ADULTES CARVIN CH HENIN BEAUMONT »,
# « CMP 59G30 CONDE/ESCAU CH VALENCIENNES », « CMP CATTP LE CHEMIN VERT IDAC CAMIERS »). Ce qui suit ces mots est
# retiré avant de chercher la commune de l'unité dans son nom, sinon la commune de l'hôpital l'emportait (constat du
# 15 octobre 2026, une quarantaine de CMP placés dans la commune de leur hôpital)
NOM_ETABLISSEMENT_GESTIONNAIRE = r"\b(?:ch|chs|chu|chi|chr|chg|chic|chru|epsm|epsmd|eps|idac|ghu|aphp|ap hp|centre hospitalier)\b.*$"
# Unités de la catégorie CMP qui sont en réalité des équipes mobiles, de la liaison ou d'autres activités, écartées du
# comptage des CMP (constat du 12 octobre 2026 en Martinique, voir docs/plan_lieux_de_soins_2026-10-12.md)
# « cmpp » seul, pas « cmppa » (CMP pour personnes âgées de l'Ain, écarté à tort jusqu'au 12 octobre 2026), et les
# consultations spécialisées que des hôpitaux déclarent comme CMP (stimulation magnétique, électroconvulsivothérapie)
LIEUX_EXCLUS_CMP = (r"equipe|liaison|sociotherap|mobile|intervention|pedagogique|\bcmpp\b|\btms\b|stimulation magnetique|"
                    r"sismotherap|electro.?convuls|psycho.?legal|psychiatrie legale|\beapl\b|\breseau\b|"
                    # addictologie, milieu pénitentiaire et soins pénalement ordonnés déclarés comme CMP (Charente,
                    # 12 octobre 2026), ils ont leurs propres types
                    r"\bcsapa\b|maison d.?arret|detention|peniten[ct]|\busmp\b|\bsmpr\b|medico.?psychologique regional|judiciaire|"
                    # urgences psychiatriques et cellule d'urgence médico-psychologique déclarées comme CMP (Moselle,
                    # Doubs, 13 octobre 2026)
                    r"^urgences psychiatriques|cellule d.?urgence|"
                    # unités spécialisées rangées parmi les CMP par le ROR, qui ont leur propre type ou ne sont pas des
                    # CMP (revue de tous les noms qui ne disent pas CMP, 13 octobre 2026)
                    r"tabacolog|\bucsa\b|\buhcd\b|carceral|recidive|\bemopsi\b|appartements? de transition|"
                    r"ssr delocalise|autis[mt]|\bted\b|\bcrtla\b|troubles des apprentissages|"
                    # sauf quand le nom dit aussi CMP (« HJ CMP CATTP », « CMP addictologie », « CMP MDA »)
                    r"^(?!.*(?:\bcmp|\bc m p\b|medico psycho)).*(?:maisons? des ado|\bmda\b|addictolog|alcoolog|"
                    r"\bhj\b|hopital de jour|surdite|clinique (?:de psy|medicale)|psychotraumato|"
                    # équipes et dispositifs qui ne sont pas des CMP (revue des noms restant à vérifier, 14 octobre 2026)
                    r"\bempp\b|perinatal|rehabilitation|therapie familiale|accueil familial|\bsaft\b|"
                    r"groupes au long cours|enfants victimes|psy\w* legal|"
                    # groupes pour les proches, thérapie familiale, diagnostic et orientation (15 octobre 2026)
                    r"psycho ?education|entretiens familiaux|troubles globaux du developpement|"
                    r"accueil d.?evaluation et d.?orientation|"
                    # unités d'hospitalisation et CATTP rangés parmi les CMP (revue du 15 octobre 2026)
                    r"hospitalisation|\bcattp\b)|"
                    # consultations qui ne sont pas celles d'un secteur (voir LIEUX_CONSULT_HORS_CMP)
                    r"non sectoris|transculturel|consultation de psych\w* maternite|avis specialise|"
                    r"consultation regionale|consultation psychologie clinique|"
                    r"pathologie du travail|souffrance au travail|cons ext specialisees|^ce psychiatrie$|relais etudiants|"
                    # unités nommées seulement « Consultation(s) de psychiatrie » (voir CONSULT_GENERIQUE)
                    r"^(?:psychiatrie )?consult\w*(?: (?:de|des|en|psy\w*|pedo ?psy\w*|geronto ?psy\w*|adultes?|"
                    r"generale?s?|ambulatoires?|externes?|medicales?|et|plus|60|ans|psychologie))*$")
# Unités du ROR nommées seulement « Consultation(s) », « Consultations psychiatrie adultes », « Psychiatrie
# consultations », sans CMP ni numéro de secteur. Ce sont les consultations d'un hôpital ou d'une clinique privée (Garches,
# Meudon, Ville-d'Avray, Crosne, Saint-Mandé, Osny, Meaux, Nantes...), pas un CMP de secteur (revue des CMP restant à
# vérifier, 14 octobre 2026). Le CMP d'un hôpital à la même adresse, s'il existe, est inscrit sous son propre nom.
CONSULT_GENERIQUE = (r"^(?:psychiatrie )?consult\w*(?: (?:de|des|en|psy\w*|pedo ?psy\w*|geronto ?psy\w*|adultes?|"
                     r"generale?s?|ambulatoires?|externes?|medicales?|et|plus|60|ans|psychologie))*$")
# Consultations de psychiatrie que le ROR range parmi les CMP mais qui n'en sont pas (un CMP est la consultation d'un
# secteur), comptées parmi les consultations hors CMP (AP-HP, Nancy, Caen, Besançon, revue du 14 octobre 2026)
LIEUX_CONSULT_HORS_CMP = (r"non sectoris|transculturel|consultation de psych\w* maternite|avis specialise|"
                          r"consultation regionale|consultation psychologie clinique|"
                          # consultations externes, du travail et des étudiants (revue du 15 octobre 2026)
                          r"pathologie du travail|souffrance au travail|cons ext specialisees|^ce psychiatrie$|"
                          r"relais etudiants|" + CONSULT_GENERIQUE)
# Nom d'un CMP, pour reconnaître les unités de consultation en psychiatrie qui n'ont pas de catégorie dans le ROR
# (constat du 12 octobre 2026 en Guyane, « Centre médico-psychologique adulte » sans catégorie)
NOM_CMP = r"\bcmp\b|\bcmpea\b|\bcmpi\b|\bcmppa\b|medico.?psy?c?h?ologique|centre de sante mentale"
# Établissements enregistrés dans FINESS comme CMP (catégorie 156) dont le nom dit qu'ils sont autre chose, rangés dans
# le type que leur nom désigne, comme les unités du ROR (constat du 12 octobre 2026, CMP de l'Ain, vérifié
# sur toute la France). Motif sur le nom sans accents ni majuscules, type visé, dans l'ordre, le premier qui convient.
# Un nom qui cite aussi un CMP (« CMP CATTP de Barriol ») reste un CMP pour les CATTP seulement.
RETYPAGE_CMP_FINESS = [
    (r"\belsa\b|liaison.{0,40}addicto|addicto.{0,40}liaison", "lieu_addicto_hosp"),
    (r"equipe|\beq\b|mobile|liaison|intervention|\bempp\b", "lieu_mobile_psy"),
    (r"urgence|\bcrise\b|\bcap \d", "lieu_crise_psy"),
    (r"post.?traumat|psychotrauma|enfants victimes", "lieu_psychotrauma"),
    (r"autis[mt]|neuro.?developpement|\btnd\b", "lieu_tnd"),
    (r"usmp|smpr|medico.?psychologique regional|\bucsa\b|carceral|detention|maison (?:centrale|d.?arret)|peniten[ct]|psycho.?legal|psychiatrie legale|psy\w* legal|judiciaire",
     "lieu_consult_psy"),
    (r"\bcsapa\b", "lieu_csapa"),
    (r"hop(?:ital)? de jour|\bhj\b|\bhdj\b", "hdj"),
    (r"appart|\bappts?\b|rehab|sociotherap|accueil familial|\bsaft\b", "lieu_rehab_psy"),
    (r"plateforme|precarite|\bpass\b|consultations? (?:memoire|externes|avancees)|non sectoris|transculturel|avis specialise|\bcmpp\b|pedagogique|\btms\b|therap\w* famil|entretiens familiaux|psycho ?education|"
     r"troubles globaux du developpement|groupes au long cours",
     "lieu_consult_psy"),
]
RETYPAGE_CATTP = r"cattp|cattg|accueil therapeutique"
# CATTP qui n'en sont pas pour le compte (décisions du 16 octobre 2026). Les ateliers thérapeutiques, que la SAE
# et les chambres régionales des comptes comptent à part des CATTP, vont avec la réhabilitation psychosociale (catégorie
# FINESS 366 ou nom d'atelier, sauf quand le nom dit aussi CATTP). Les CATTP en milieu pénitentiaire sont écartés du
# compte des territoires et rangés comme les CMP en milieu pénitentiaire.
FINESS_ATELIER_THERAPEUTIQUE = "366"
# Types dont les antennes se lisent dans la relation de budget de FINESS (décision du 16 octobre 2026, note
# docs/note_sources_cmpp_camsp_2026-10-16.md). Structure principale, antenne (établissement non porteuse d'un
# établissement de même catégorie), site supplémentaire (lieu du ROR seul au numéro d'une autre structure du type).
# « Où ils exercent » dans les structures de santé mentale (demande du 21 octobre 2026). Seules les structures
# enregistrées sous leur propre numéro FINESS sont retenues, une déclaration au RPPS y désigne bien la structure, alors
# que les unités hospitalières du ROR partagent le numéro de leur hôpital.
LIEUX_EXERCICE_TYPES = ["lieu_cmp", "lieu_cattp", "lieu_cmpp", "lieu_camsp", "lieu_csapa", "lieu_caarud"]
LIEUX_EXERCICE_PROFESSIONS = ["psychiatre", "pedopsychiatre", "q_psychiatrie_enfant", "psychologue", "infirmier",
                              "psychomotricien", "orthophoniste", "ergotherapeute", "medecin_generaliste"]
LIEUX_ANTENNES_FINESS = ["lieu_cmpp", "lieu_camsp", "lieu_csapa", "lieu_caarud"]
NOM_ATELIER_THERAPEUTIQUE = r"atelier|ergotherap|art ?therap|groupe animation|theatre"
NOM_PENITENTIAIRE = (r"usmp|smpr|medico.?psychologique regional|\bucsa\b|carceral|detention|maison (?:centrale|d.?arret)|"
                     r"peniten[ct]")
# Rôles lus dans le nom pour l'addictologie (décision du 16 octobre 2026, note
# docs/note_sources_addictologie_2026-10-16.md), dans cet ordre. Un lieu en milieu pénitentiaire et une équipe de
# liaison (ELSA, sans lieu propre) restent listés et comptés avec leur rôle, mais n'entrent pas dans les distances.
ROLES_ADDICTOLOGIE = {
    "lieu_csapa": [("penitentiaire", NOM_PENITENTIAIRE), ("cjc", r"\bcjc\b|jeunes? consommateurs?"),
                   ("antenne", r"antenne|permanence|consultations? avancees?|annexe|\bsite de\b"),
                   ("hebergement", r"appartement|communaute therap|residentiel|hebergement|post.?cure")],
    "lieu_caarud": [("penitentiaire", NOM_PENITENTIAIRE), ("antenne", r"antenne|permanence|annexe|\bsite de\b")],
    "lieu_addicto_hosp": [("equipe", r"\belsa\b|liaison")],
}
ROLES_SANS_DISTANCE = {"penitentiaire", "equipe"}
# Repère national des CSAPA (OFDT, bilan RECAP 2024, édition 2026, 497 CSAPA dans le champ de l'enquête, adresse vérifiée
# le 16 octobre 2026)
OFDT_CSAPA = (497, "2024", "OFDT, bilan RECAP 2024 (édition 2026)",
              "https://www.ofdt.fr/sites/ofdt/files/2026-08/bilan-recap-2024-ed-2026.pdf")
# Établissements de FINESS dont le nom dit CMP mais enregistrés dans une autre catégorie (centre hospitalier spécialisé,
# centre hospitalier, CHR, CATTP...), environ 490 en France (constat du 13 octobre 2026, « HJ - CMP Loudun » du CH
# Laborit, CMP adultes de l'Allier). Ils sont comptés comme CMP, sauf les services médico-psychologiques régionaux en
# milieu pénitentiaire (415) et les centres de vaccination (645) dont le sigle se ressemble.
FINESS_CMP_PAR_NOM = {"292", "355", "101", "106", "161", "425", "365", "366", "362"}
# Catégories FINESS des hôpitaux (centres hospitaliers régionaux et universitaires, centres hospitaliers, centres
# hospitaliers spécialisés en psychiatrie...), qui servent à reconnaître une unité du ROR déclarée dans la commune d'un
# hôpital de son gestionnaire plutôt qu'à son propre lieu
FINESS_HOPITAUX = {"101", "106", "355", "292", "362", "365", "366"}
# public d'un CMP connu de FINESS seul (sans âges déclarés dans le ROR), déduit de son nom. Codes de secteur de
# psychiatrie, « G » pour la psychiatrie générale (adultes), « I » pour les intersecteurs infanto-juvéniles
NOM_SECTEUR_ENFANTS = r"\b(?:\d{2}|2a|2b)\s?i\s?\d{1,2}\b"
# « CMP ADULT PRINTEMPS MILLAU », « C.M.P.S PSY GENERALE AVION » (constat C8 du 16 novembre 2026)
NOM_ADULTES = r"adulte|\badult\b|\b(?:\d{2}|2a|2b)\s?g\s?\d{1,2}\b|geronto|sujet age|personnes agees|psy(?:chiatrie)? generale"
# Aucun nom de personne n'est publié. Une unité du ROR dont le nom en contient un (consultation nominative) est écartée,
# et un contrôle bloquant le vérifie sur les noms tirés du ROR. Les raisons sociales d'établissements de FINESS, qui
# portent parfois le nom d'un fondateur (« EHPAD Docteur ... »), sont autorisées.
# le pluriel et les civilités aussi : « Consultation gynécologie & obstétrique Drs … », « SSR MPR Orthopédie Drs … »,
# « Consultation psychologie Mme … » étaient publiés (chantier des structures du 16 novembre 2026) ; « DRS - Difficultés
# psychologiques » est un sigle, pas un nom
NOM_PERSONNE = r"\b(?:drs?|docteurs?|professeurs?|mmes?)\b\.?\s(?!difficult)"

# Principales structures d'exercice salarié (structures_principales.csv, atlas) : la raison sociale déclarée au RPPS
# n'est publiée que si elle ne peut pas être le nom d'un professionnel (règles du projet, partie 3), quel que soit son
# numéro FINESS (une officine en a un). Elle doit porter un mot d'institution, et n'est jamais publiée quand elle
# désigne une société d'exercice ou un cabinet, commence par une civilité, ou contient un titre suivi d'un nom ou le nom
# d'un professionnel qui y déclare son activité, sauf pour un établissement de santé public ou associatif nommé
# d'après une personne (« Centre hospitalier Docteur ... »). Le 16 novembre 2026, 119 raisons sociales publiées portaient
# un titre et un nom (« Cabinet du Dr ... ») ; le 17, la relecture de l'édition corrective trouvait encore des sociétés
# d'exercice de pharmacie au nom du pharmacien, qu'un numéro FINESS dispensait du contrôle.
SOCIETE_EXERCICE = (r"\b(?:sel|selarl|selas|selasu|selafa|selca|seleurl|selurl|selarlu|spfpl|scop|scp|scm|sisa|snc|eurl|ei|eirl|"
                    r"cabinets?)\b")
# Une société commerciale ordinaire, une officine ou un laboratoire porte souvent le nom de son titulaire, présent ou
# passé (« SARL Dupont », « Pharmacie Dupont ») : son numéro FINESS ou le seul mot « pharmacie » ne suffit pas, il lui
# faut un autre mot d'institution (« Pharmacie du Centre », « Pharmacie à usage intérieur du CH »), audit du 17 novembre
# 2026.
SOCIETE_COMMERCIALE = r"\b(?:sarl|sas|sasu|sa|societe|sci|sca)\b"
NOM_DE_TITULAIRE = r"\b(?:pharmacies?|pharma|pharm|phie|phcie|officines?)\b"
# titres et civilités au milieu d'une raison sociale (« Association des Drs ... », « Centre Pr ... »), avec NOM_PERSONNE
TITRE_PERSONNE = r"\b(?:pr|mr|madame|monsieur|mademoiselle)\b\.?\s"
# Seconde relecture du 17 novembre 2026 : un numéro FINESS ne suffit plus à une petite structure (une officine au nom
# « Prénom Nom ») ; il ne dispense du mot d'institution qu'une structure d'au moins RS_NOMMEE_TAILLE_MAX professionnels.
# Une officine ou une société n'est jamais excusée par un mot d'établissement (« Pharmacie ... de l'Hôpital ... » au nom
# du pharmacien), ni une association par son seul nom (« Association des Drs ... »).
CIVILITE_EN_TETE = r"^(?:monsieur|madame|mademoiselle|mme|mlle)\b\.?\s"
# au-delà de ce nombre de professionnels déclarés, une structure qui contient le nom de l'un d'eux n'est pas à son nom
# (« CHRU Rennes », « Clinique Louis Pasteur ») ; en deçà, c'est un cabinet, une officine ou une société d'exercice
RS_NOMMEE_TAILLE_MAX = 50
# un nom de professionnel n'est cherché dans les raisons sociales de son département que s'il porte un mot présent dans
# moins de ce nombre de raisons sociales en France (sinon « Centre », « Dame » ou « Parc », qui sont aussi des noms)
RS_NOM_MOT_RARE = 20
ETABLISSEMENT_NOMME = (r"\b(?:centres? hospitali\w*|hopita\w*|groupe hospitalier|chu|chr|chi|chs|ch|chiv|eps|epsm|ehpad|"
                       r"ime|iem|sessad|cmpp|camsp|d?itep|mas|fam|esat|cmp|cattp|"
                       r"fondations?|institut\w*)\b")
MOT_INSTITUTION = (r"\b(?:centres?|ctre|eps|hospitali\w*|hopita\w*|hosp\w*|clini\w*|polycliniques?|chu|chr|chi|chs|ch|chiv|"
                   r"epsm|ght|gcs|gip|gie|institut\w*|fondations?|associations?|ass|assoc|asso|mutual\w*|mutuelles?|"
                   r"communes?|mairie|ville|metropole|eurometropole|communaute|departement\w*|conseil|region\w*|"
                   r"collectivite|academie|rectorat|inspection|education|directions?|services?|sce|sdis|mdph|caisses?|"
                   r"cpam|msa|universite|faculte|ufr|ecoles?|colleges?|lycees?|minister\w*|prefecture|etablissements?|"
                   r"groupements?|groupe|union|federation|agences?|police|gendarmerie|armees?|penitentiaire|ehpad|esat|"
                   r"ime|itep|sessad|camsp|cmpp|cmp|maison|foyer|residences?|office|syndicat|sante|travail|medical\w*|"
                   r"medico\w*|soins|laboratoires?|lbm|pharmacies?|pharma|industrie|france|ccas|hotel|aphp|"
                   r"croix|ordre|reseau|pole|unite|club|ligue|comite|oeuvres?|apajh|adapei\w*|unapei\w*|apf|sauvegarde|thermes|"
                   r"ssti\w*|chru|chd|chic|chg|chm|chp|ghu|gh|ghi|ghsif|ghef|ghre|gher|hop|hp|hia|hnia|hnfc|hus|hfme|"
                   r"clcc|crlcc|cl|cds|cs|csd|cms|cmr|crf|crrf|cmpr|cmrf|mrc|ssr|smr|had|hadar|pmi|cpmi|efs|csapa|ssiad|"
                   r"savs|mas|iem|usld|cpef|cidag|sist|aist|spst|apst|ast|etab|ets|inst|maternite|consult\w*|protection|"
                   r"readapt\w*|reeduc\w*|planning|eps\w*|dame|ditep|dime|samsah|sams|fam|eam|hj|hdj|mecs|esrp|esms|"
                   r"eeap|csp|cpds|csmr|chiva|chsld|polycl\w*|clinea|epdef|mea|eplsms|sessd|ssad|sessad|dispositifs?|"
                   r"placement|aemo|sos|crpa|crcpfc|cesdda|ids|dams|pep|ladapt|apas|asmis|amsn|guidance|cmp\w*|cattp|"
                   r"camsp|pfs|ssr\w*|ehpa|mapad|marpa|uhcd|urgences?|eanm|ies|cdr|impro|diem|bapu|safep|ddame|"
                   r"chrs)\b")

# Types de lieux. Identifiant, libellé, famille, groupe, règle. Règle, catégories du ROR (TRE_R244, None pour les unités
# sans catégorie), champs d'activité, modes de prise en charge, public (enfants ou adultes), motif d'exclusion sur le
# nom, catégories FINESS réunies au ROR sans double compte (pipeline/lieux.py), type dont la provenance est reprise
# (parent), modes ou type de maternité qui suffisent à eux seuls. Un lieu compte une fois par type, sa clé étant son
# numéro FINESS d'établissement et sa commune.
G_PSY, G_PSY_A, G_PSY_E = "Psychiatrie, tous âges", "Psychiatrie, adultes", "Psychiatrie, enfants et adolescents"
G_ENF, G_ADD, G_URG = "Enfance et développement", "Addictions", "Urgences et soins non programmés"
G_PERI, G_HOP, G_SMR = "Périnatalité et santé sexuelle", "Hôpital, médecine et chirurgie", "Réadaptation et domicile"
G_PA, G_HE, G_HA = "Personnes âgées", "Handicap, enfants", "Handicap, adultes"
G_PREC, G_PREM = "Précarité et prévention", "Premier recours organisé"
_C = MODES_CONSULTATION
# Unités déclarées en hospitalisation complète dont le nom dit un autre lieu (relecture du 23 novembre 2026, rapprochement
# avec les lits déclarés à la SAE) : hôpital de jour ou de nuit (« HDJ Aubenas », « HJ Psychiatrie Adulte - Narbonne »,
# « Psychiatrie Adulte Secteur G04 HDN Unité Boucebci »), équipe mobile, CMP, pharmacie, pédiatrie générale, foyer
# d'accueil médicalisé (médico-social). Un nom qui dit aussi l'hébergement ou l'hospitalisation complète reste compté en
# hospitalisation complète, et seulement là (« HEB SV RDC H N / HJ TCA »).
_PAS_HEBERGEMENT = r"^(?!.*(?:\bheb\b|hebergement|hospitalisation complete|\bhc\b))"
NOM_HDJ = r"\bhdj\b|\bhj\b|hopital de jour|\bhdn\b|hopital de nuit|hospitalisation de nuit"
NOM_MOBILE = r"equipe mobile|\bemah?\b"
# une unité déclarée en hospitalisation complète que son nom dit hôpital de jour ou de nuit va aux hôpitaux de jour,
# une équipe mobile aux équipes mobiles (« modes_par_nom », « noms_categories »)
NOM_HDJ_SEUL = _PAS_HEBERGEMENT + r".*(?:" + NOM_HDJ + r")"
NOM_PAS_HC = (_PAS_HEBERGEMENT + r".*(?:" + NOM_HDJ + "|" + NOM_MOBILE
              + r"|\bcmp\b|centre medico psychologique|pharmacie|pediatrie generale|foyer d accueil medicalise)")
# unités mère-bébé de psychiatrie dans la catégorie « Unité mère-enfant » du ROR, qui réunit aussi les centres maternels
NOM_MERE_BEBE_PSY = r"psychiatr|\bpsy\b|perinat|bebe"
# sous ce nombre de structures mesurables, le tableau « Les équipes des structures dans le répertoire RPPS » de la page
# méthode écrit « 8 sur 18 » sans part (relecture de la maquette, 11 décembre 2026)
EQUIPES_PETIT_EFFECTIF = 30

LIEUX_TYPES = [
    # santé mentale
    ("lieu_cmp", "CMP, tous publics", SANTE_MENTALE, G_PSY,
     {"cats": {"10", "281"}, "champs": {CHAMP_PSY}, "modes": _C, "hors": LIEUX_EXCLUS_CMP, "finess": {FINESS_CMP},
      "noms_sans_categorie": NOM_CMP}),
    ("lieu_cmp_adultes", "CMP pour adultes", SANTE_MENTALE, G_PSY_A,
     {"cats": {"10"}, "champs": {CHAMP_PSY}, "modes": _C, "public": "adultes", "hors": LIEUX_EXCLUS_CMP,
      "parent": "lieu_cmp", "noms_sans_categorie": NOM_CMP}),
    ("lieu_cmp_enfants", "CMP pour enfants et adolescents", SANTE_MENTALE, G_PSY_E,
     {"cats": {"10", "281"}, "champs": {CHAMP_PSY}, "modes": _C, "public": "enfants", "hors": LIEUX_EXCLUS_CMP,
      "parent": "lieu_cmp", "noms_sans_categorie": NOM_CMP}),
    # consultations de psychiatrie déclarées sans catégorie ou comme unité hospitalière, qui ne se disent pas CMP
    # (consultations de secteur dans un hôpital général, à Thiers, Ambert ou Mayotte par exemple)
    ("lieu_consult_psy", "Consultations de psychiatrie hors CMP", SANTE_MENTALE, G_PSY,
     {"cats": {None, "174", "16", "69", "282"}, "champs": {CHAMP_PSY}, "modes": _C,
      "hors": (r"^(?!.*(?:" + LIEUX_CONSULT_HORS_CMP + r"))(?:.*(?:" + LIEUX_EXCLUS_CMP + "|" + NOM_CMP +
               "|urgence|crise|addicto|csapa|criavs|maison des adolescents))"),
      "noms_categories": ({"10"}, LIEUX_CONSULT_HORS_CMP)}),
    ("lieu_cattp", "CATTP, accueil thérapeutique à temps partiel", SANTE_MENTALE, G_PSY,
     {"cats": {"05", "02"}, "champs": {CHAMP_PSY}, "finess": {"425", "366"}}),
    ("lieu_hdj_psy_adultes", "Hôpitaux de jour en psychiatrie, adultes", SANTE_MENTALE, G_PSY_A,
     {"cats": {"11", "12", "16", "174", None}, "champs": {CHAMP_PSY}, "modes": MODES_TEMPS_PARTIEL, "public": "adultes",
      "modes_par_nom": (MODES_HC, NOM_HDJ_SEUL)}),
    ("lieu_hdj_psy_enfants", "Hôpitaux de jour en psychiatrie, enfants et adolescents", SANTE_MENTALE, G_PSY_E,
     {"cats": {"11", "12", "16", "174", "282", None}, "champs": {CHAMP_PSY}, "modes": MODES_TEMPS_PARTIEL,
      "public": "enfants", "modes_par_nom": (MODES_HC, NOM_HDJ_SEUL)}),
    ("lieu_hc_psy_adultes", "Hospitalisation complète en psychiatrie, adultes", SANTE_MENTALE, G_PSY_A,
     {"cats": {"16", "174", "15", "68", "18", "17", "14", None}, "champs": {CHAMP_PSY}, "modes": MODES_HC,
      "public": "adultes", "hors": NOM_PAS_HC}),
    # la catégorie 119 du ROR, « Unité mère-enfant » (JDV_J34, TRE_R244, vérifié le 23 novembre 2026), réunit les
    # unités mère-bébé de psychiatrie et les centres maternels de la protection de l'enfance : seules celles dont le nom
    # dit la psychiatrie ou la périnatalité sont retenues (onze centres maternels et maisons mères-enfants comptés
    # jusqu'ici, de 0 à 2 ans, Bouches-du-Rhône, Vaucluse, Var, Alpes)
    ("lieu_hc_psy_enfants", "Hospitalisation complète en psychiatrie, enfants et adolescents", SANTE_MENTALE, G_PSY_E,
     {"cats": {"16", "282", "174", None}, "champs": {CHAMP_PSY}, "modes": MODES_HC, "public": "enfants",
      "noms_categories": ({"119"}, NOM_MERE_BEBE_PSY), "hors": NOM_PAS_HC}),
    ("lieu_crise_psy", "Urgences psychiatriques, centres de crise et d'accueil permanent", SANTE_MENTALE, G_PSY,
     {"cats": {"301", "06", "302", "04", "76", "07"}, "finess": {"444"}}),
    ("lieu_mobile_psy", "Équipes mobiles de psychiatrie", SANTE_MENTALE, G_PSY,
     {"cats": {"280", "77", "78", "144", "279", "283", "300", "70"},
      "noms_categories": ({"16", "174", "282"}, NOM_MOBILE)}),
    ("lieu_rehab_psy", "Réhabilitation psychosociale, appartements et accueil familial thérapeutiques", SANTE_MENTALE,
     G_PSY, {"cats": {"113", "01", "13"}, "finess": {"412"}}),
    ("lieu_psychotrauma", "Psychotraumatisme et urgences médico-psychologiques", SANTE_MENTALE, G_PSY,
     {"cats": {"127", "03"}}),
    ("lieu_cmpp", "CMPP, centres médico-psycho-pédagogiques", SANTE_MENTALE, G_ENF, {"cats": {"62"}, "finess": {"189"}}),
    ("lieu_camsp", "CAMSP, centres d'action médico-sociale précoce", SANTE_MENTALE, G_ENF,
     {"cats": {"61"}, "finess": {"190"}}),
    ("lieu_mda", "Maisons des adolescents", SANTE_MENTALE, G_ENF, {"cats": {"134"}}),
    ("lieu_bapu", "BAPU, aide psychologique universitaire", SANTE_MENTALE, G_ENF, {"cats": {"64"}, "finess": {"221"}}),
    ("lieu_tnd", "Repérage et diagnostic des troubles du neurodéveloppement", SANTE_MENTALE, G_ENF, {"cats": {"08", "84"}}),
    ("lieu_csapa", "CSAPA, soins et prévention en addictologie", SANTE_MENTALE, G_ADD, {"cats": {"80"}, "finess": {"197"}}),
    ("lieu_caarud", "CAARUD, réduction des risques", SANTE_MENTALE, G_ADD, {"cats": {"81"}, "finess": {"178"}}),
    ("lieu_addicto_hosp", "Addictologie à l'hôpital", SANTE_MENTALE, G_ADD, {"cats": {"145", "147", "108", "272"}}),
    # santé
    # beaucoup d'unités hospitalières du ROR n'ont pas de catégorie, les urgences sont aussi repérées par leur mode
    # (accueil des urgences), les maternités par leur type de maternité
    # services d'urgences générales ou pédiatriques, comme la DREES, sans les urgences spécialisées ni les salles
    # d'accueil des urgences vitales, qui font partie d'un service compté par ailleurs (constat du 12 octobre 2026), ni
    # les cellules de crise sanitaire du SAMU ni les accueils d'urgence psychiatrique, que le ROR range aussi en
    # catégorie 20 (« SAMU Centre 15 - Cellule de crise », « APU Cherbourg », « CPOA », « Urgences médico-psychologiques
    # CH Pontivy » : douze lignes), ni les unités médico-judiciaires, de victimologie, un bloc opératoire ou les
    # consultations d'un hôpital psychiatrique aux urgences d'un autre (chantier des structures du 16 novembre 2026)
    ("lieu_urgences", "Services d'urgences", SANTE, G_URG,
     {"cats": {"20"}, "modes_seuls": {"33"}, "champs_seuls": {"01"},
      "hors": r"obstetri|gyneco|psychiatr|dentaire|odonto|ophtalm|\bmains?\b|vasculaire|tete et cou|\bsauv\b|"
              r"urgences vitales|maternite|salle de naissance|\bsamu\b|(?:cellule|salle|gestion|centre) de crise|"
              r"\blits? (?:de )?crise\b|"
              r"medico[- ]?psycholog|\bpsy\b|\bapu\b|\bcpoa\b|\bupca\b|medico[- ]?judiciaire|medecine legale|victimologie|"
              r"bloc operatoire|\baorte\b|vigilans|accueil soignant|unite medicale de garde|harmattan|consultations chg"}),
    ("lieu_smur", "SMUR, interventions d'urgence", SANTE, G_URG, {"cats": {"247"}}),
    ("lieu_soins_non_programmes", "Soins non programmés", SANTE, G_URG, {"cats": {"138", "92", "278"}}),
    # le type de maternité est attaché à toutes les unités d'un hôpital qui en a une, il ne compte que pour les unités
    # d'obstétrique, de gynécologie ou de grossesse, ou dont le nom le dit (constat du 12 octobre 2026)
    ("lieu_maternite", "Maternités", SANTE, G_PERI,
     {"cats": {"290"}, "maternite": {"cats": {"288", "293"}, "nom": r"matern|obstetri|accouch|naissance|salle de naissance"}}),
    ("lieu_neonatalogie", "Néonatalogie", SANTE, G_PERI, {"cats": {"289", "286", "287", "288"}}),
    ("lieu_perinatal_proximite", "Centres périnatals de proximité", SANTE, G_PERI, {"cats": {"251"}}),
    ("lieu_pmi", "PMI, protection maternelle et infantile", SANTE, G_PERI, {"cats": {"125"}, "finess": {"223"}}),
    ("lieu_sante_sexuelle", "Centres de santé sexuelle", SANTE, G_PERI, {"cats": {"89", "98"}, "finess": {"228", "649"}}),
    ("lieu_pediatrie", "Pédiatrie à l'hôpital", SANTE, G_HOP, {"cats": {"162", "241"}}),
    ("lieu_medecine", "Médecine polyvalente à l'hôpital", SANTE, G_HOP, {"cats": {"238", "176"}}),
    ("lieu_geriatrie", "Gériatrie à l'hôpital", SANTE, G_HOP, {"cats": {"156"}}),
    ("lieu_cardiologie", "Cardiologie à l'hôpital", SANTE, G_HOP, {"cats": {"149", "262"}}),
    ("lieu_neurologie", "Neurologie à l'hôpital", SANTE, G_HOP, {"cats": {"161", "263"}}),
    ("lieu_cancerologie", "Cancérologie et radiothérapie", SANTE, G_HOP, {"cats": {"171", "117", "118", "116"}}),
    ("lieu_reanimation", "Réanimation et soins intensifs", SANTE, G_HOP,
     {"cats": {"121", "122", "123", "124", "139", "264"}}),
    ("lieu_chirurgie", "Chirurgie à l'hôpital", SANTE, G_HOP,
     {"cats": {"150", "153", "152", "151", "160", "242", "234", "173", "172", "166", "157"}}),
    ("lieu_dialyse", "Dialyse", SANTE, G_HOP, {"cats": {"275", "273", "274", "271"}, "finess": {"141", "146"}}),
    ("lieu_soins_palliatifs", "Soins palliatifs", SANTE, G_HOP, {"cats": {"175", "252", "253"}}),
    ("lieu_douleur", "Structures douleur chronique", SANTE, G_HOP, {"cats": {"126", "265"}}),
    ("lieu_smr", "Soins médicaux et de réadaptation", SANTE, G_SMR,
     {"cats": {"100", "101", "102", "103", "104", "105", "106", "107", "109", "110", "111", "112"}}),
    ("lieu_had", "Hospitalisation à domicile", SANTE, G_SMR, {"cats": {"128", "129", "130", "131"}, "finess": {"127"}}),
    # la réforme des services à domicile fond les SSIAD dans les services autonomie aide et soins (catégorie 209 de
    # FINESS, 823 ouverts en décembre 2026), qui comptent ici ; les services d'aide seule (460) n'y entrent pas
    # (contrôle des lieux du grand âge, 19 décembre 2026)
    ("lieu_ssiad", "Soins infirmiers à domicile (SSIAD et services autonomie aide et soins)", SANTE, G_SMR,
     {"cats": {"28", "75"}, "finess": {"354", "209"}}),
    ("lieu_ehpad", "EHPAD", SANTE, G_PA, {"cats": {"21", "23", "24", "26"}, "finess": {"500"}}),
    ("lieu_residence_autonomie", "Résidences autonomie", SANTE, G_PA, {"cats": {"22", "27"}, "finess": {"202"}}),
    ("lieu_usld", "Soins de longue durée (USLD)", SANTE, G_PA, {"cats": {"249"}, "finess": {"362"}}),
    ("lieu_alzheimer", "Équipes spécialisées Alzheimer, accueil de jour et répit", SANTE, G_PA,
     {"cats": {"29", "38"}, "finess": {"207"}}),
    ("lieu_ime", "Instituts médico-éducatifs (IME)", SANTE, G_HE, {"cats": {"48"}, "finess": {"183"}}),
    ("lieu_itep", "Instituts thérapeutiques, éducatifs et pédagogiques (ITEP)", SANTE, G_HE,
     {"cats": {"50"}, "finess": {"186"}}),
    ("lieu_sessad", "Services d'éducation spéciale et de soins à domicile (SESSAD)", SANTE, G_HE,
     {"cats": {"57", "58", "59", "60"}, "finess": {"182"}}),
    ("lieu_polyhandicap_enfants", "Établissements pour enfants en situation de polyhandicap, de handicap moteur ou sensoriel",
     SANTE, G_HE, {"cats": {"51", "49", "52", "53", "54"}, "finess": {"188", "192", "194", "195", "390", "396"}}),
    ("lieu_mas_fam", "Maisons d'accueil spécialisées et foyers d'accueil médicalisés", SANTE, G_HA,
     {"cats": {"40", "39"}, "finess": {"255", "437"}}),
    ("lieu_foyers_handicap", "Foyers de vie et d'hébergement pour adultes en situation de handicap", SANTE, G_HA,
     {"cats": {"41", "96", "97", "256"}, "finess": {"382", "252", "253", "395"}}),
    ("lieu_esat", "Établissements et services d'accompagnement par le travail (ESAT)", SANTE, G_HA,
     {"cats": {"43"}, "finess": {"246"}}),
    ("lieu_accompagnement_handicap", "Services d'accompagnement à domicile pour adultes en situation de handicap",
     SANTE, G_HA, {"cats": {"31", "32"}, "finess": {"445", "446"}}),
    ("lieu_precarite", "Soins pour personnes en situation de précarité (PASS, LHSS, LAM, ACT)", SANTE, G_PREC,
     {"cats": {"295", "93", "95", "94", "142", "115"}, "finess": {"180", "213", "165", "608"}}),
    ("lieu_depistage", "Dépistage, vaccination et lutte antituberculeuse", SANTE, G_PREC,
     {"cats": {"250", "268", "269", "270"}, "finess": {"638", "645", "646", "143", "637"}}),
    ("lieu_msp", "Maisons de santé pluriprofessionnelles", SANTE, G_PREM, {"cats": {"99"}, "finess": {"603"}}),
    ("lieu_centre_sante", "Centres de santé", SANTE, G_PREM, {"finess": {"124"}}),
    ("lieu_cpts", "Communautés professionnelles territoriales de santé (CPTS)", SANTE, G_PREM, {"cats": {"255"}}),
]
# Un type n'est présenté par territoire (cartes, croisements, comparaisons) que s'il est recensé dans au moins cette
# part des départements. En dessous, il reste dans la liste des lieux avec la mention d'un recensement incomplet.
LIEUX_COUVERTURE_MIN = 0.9
# Chiffre publié auquel un type est confronté (clé « reference » du registre). Vérifié le 12 octobre 2026.
DREES_PANORAMA_ES_2025 = ("DREES, Les établissements de santé en 2023, édition 2025",
                          "https://drees.solidarites-sante.gouv.fr/publications-communique-de-presse-documents-de-reference/"
                          "panoramas-de-la-drees/250522_Panorama_etablissements-de-sante2025")
GROUPE_LIEUX = "Structures de soins (FINESS et ROR)"
# Public de chaque type de structure, pour la rapporter aux habitants concernés plutôt qu'à toute la population (accord
# du 15 octobre 2026, même règle que PUBLICS_CIBLES pour les professions). Le recensement publie les moins de
# 15 ans, pas les moins de 18 ans.
_MOINS_15 = (["part_0_14"], "moins de 15 ans")
_80_PLUS = (["part_80p"], "80 ans et plus")
_SOURCES_CMP = ["etablissement", "source_publique", "has", "sirene"]
_SOURCES_MEDICO_SOCIAL = _SOURCES_CMP + ["has_essms", "principal"]   # CMPP, CAMSP, CSAPA, CAARUD, évalués par la HAS
DOUBLE_ELOIGNEMENT_KM = 20
# Registre des types de structures de soins activés (16 octobre 2026, lu par pipeline/lieux_profil.py). LIEUX_TYPES dit
# ce qu'est un type, ce registre dit ce qu'on en fait. Un type ajouté ici est testé sans écrire de test
# (tests/test_unitaires.py, test_lieux_profil_*) et paraît dans le tableau d'avancement (docs/avancement_structures.md).
#   public          adultes, enfants, tous ou grand_age
#   denominateur    (colonnes de contexte, libellé) du public auquel le type est rapporté, absent pour la population
#   confirmation    sources de confirmation indépendantes de FINESS et du ROR, vide si aucune (confirmation.py)
#   reference       chiffre auquel le type est confronté, genre « sae » (champ de concordance_cmp_sae.csv) ou
#                   « publiee » (valeur, date, objet, source), avec l'écart relatif toléré
#   analyses        voir pipeline/lieux_profil.py, l'ordre du registre fixe l'ordre des colonnes et des figures
#   limite          clé de LIMITES rappelée avec le type
#   a_venir         mot qui annonce le type dans contenus/a_venir.md
LIEUX_PROFIL = {
    "lieu_cmp": {"public": "tous", "confirmation": _SOURCES_CMP, "limite": "lieux", "analyses": [],
                 "reference": {"genre": "sae", "champ": "sae_cmp", "ecart_max": .2}},
    "lieu_cmp_adultes": {
        "public": "adultes", "confirmation": _SOURCES_CMP, "limite": "lieux",
        "reference": {"genre": "sae", "champ": "sae_adultes", "ecart_max": .2},
        "analyses": ["indicateur", "sensibilite", "zones", "double_eloignement:adultes", "charge", "typologie:sm",
                     "typologie:tout", "eloignement:sm"]},
    "lieu_cmp_enfants": {
        "public": "enfants", "denominateur": _MOINS_15, "confirmation": _SOURCES_CMP, "limite": "lieux",
        "reference": {"genre": "sae", "champ": "sae_enfants", "ecart_max": .2},
        "analyses": ["indicateur", "sensibilite", "zones", "double_eloignement:enfants", "charge", "typologie:sm",
                     "typologie:tout", "eloignement:sm"]},
    "lieu_cattp": {"public": "tous", "confirmation": _SOURCES_CMP + ["sae"], "limite": "lieux", "a_venir": "CATTP",
                   "analyses": ["indicateur", "sensibilite", "zones", "typologie:sm"]},
    "lieu_hdj_psy_adultes": {"public": "adultes", "confirmation": _SOURCES_CMP, "limite": "lieux",
                             "a_venir": "hôpitaux de jour",
                             "analyses": ["indicateur", "sensibilite", "zones", "typologie:sm"]},
    "lieu_hdj_psy_enfants": {"public": "enfants", "denominateur": _MOINS_15, "confirmation": _SOURCES_CMP,
                             "limite": "lieux", "a_venir": "hôpitaux de jour",
                             "analyses": ["indicateur", "sensibilite", "typologie:sm"]},
    "lieu_hc_psy_adultes": {"public": "adultes", "limite": "lieux", "analyses": ["indicateur"]},
    "lieu_cmpp": {"public": "enfants", "denominateur": _MOINS_15, "confirmation": _SOURCES_MEDICO_SOCIAL,
                  "limite": "lieux", "a_venir": "CMPP",
                  "analyses": ["indicateur", "sensibilite", "zones", "typologie:sm", "double_eloignement:enfants",
                               "eloignement:sm"]},
    "lieu_camsp": {"public": "enfants", "denominateur": _MOINS_15, "confirmation": _SOURCES_MEDICO_SOCIAL,
                   "limite": "lieux", "a_venir": "CAMSP",
                   "analyses": ["indicateur", "sensibilite", "typologie:sm", "double_eloignement:enfants"]},
    "lieu_csapa": {"public": "tous", "confirmation": _SOURCES_MEDICO_SOCIAL, "limite": "lieux",
                   "a_venir": "addictologie", "analyses": ["indicateur", "sensibilite", "zones", "typologie:sm"]},
    "lieu_caarud": {"public": "tous", "confirmation": _SOURCES_MEDICO_SOCIAL, "limite": "lieux",
                    "a_venir": "addictologie", "analyses": ["indicateur"]},
    "lieu_urgences": {
        "public": "tous", "limite": "lieux",
        "reference": {"genre": "publiee", "valeur": 685, "date": "2023", "ecart_max": .1,
                      "objet": "structures des urgences générales ou pédiatriques", "source": DREES_PANORAMA_ES_2025},
        "analyses": ["indicateur", "zones", "typologie:sante", "typologie:tout", "eloignement:sante"]},
    "lieu_maternite": {
        "public": "tous", "limite": "lieux",
        "reference": {"genre": "publiee", "valeur": 457, "date": "fin 2023", "ecart_max": .1, "objet": "maternités",
                      "source": DREES_PANORAMA_ES_2025},
        "analyses": ["indicateur", "typologie:sante", "typologie:tout", "eloignement:sante"]},
    "lieu_ehpad": {"public": "grand_age", "denominateur": _80_PLUS, "limite": "lieux",
                   "analyses": ["indicateur", "typologie:sante", "eloignement:sante"]},
    "lieu_ime": {"public": "enfants", "denominateur": _MOINS_15, "limite": "lieux", "analyses": ["indicateur"]},
    "lieu_sessad": {"public": "enfants", "denominateur": _MOINS_15, "limite": "lieux", "analyses": ["indicateur"]},
    "lieu_msp": {"public": "tous", "limite": "lieux", "analyses": ["indicateur", "typologie:sante", "typologie:tout"]},
    "lieu_centre_sante": {"public": "tous", "limite": "lieux", "analyses": ["indicateur", "typologie:sante"]},
}
# indicateurs d'Odissé réunis dans la partie « Addictologie » du rapport santé mentale et de l'atlas (22 octobre 2026)
ADDICTO_ODISSE = ["alcool_depassement_reperes", "tabac_quotidien", "deces_attribuables_tabac"]
# Champs du double éloignement (pipeline/structures_analyses.py), professions et libellé. Les structures de chaque champ
# sont celles du registre qui portent « double_eloignement:<champ> ».
DOUBLE_ELOIGNEMENT_CHAMPS = {
    "adultes": (["psychiatre"],
                "Sans psychiatre déclaré dans l'intercommunalité et à plus de 20 km d'un CMP pour adultes"),
    "enfants": (["q_psychiatrie_enfant"],
                "Sans psychiatre qualifié pour l'enfant et l'adolescent dans l'intercommunalité et à plus de 20 km "
                "d'un CMP pour enfants, d'un CMPP ou d'un CAMSP"),
}
GROUPE_DISTANCES = "Distance aux structures de soins"
SOURCE_LIEUX = "ANS, offres de santé (ROR) et FINESS, réunis sans double compte"
# groupes de lieux montrés point par point dans l'atlas (carte et fiche d'un territoire), les autres restent dans les
# fichiers publiés, pour garder l'atlas léger
LIEUX_ATLAS_GROUPES = {G_PSY, G_PSY_A, G_PSY_E, G_ENF, G_ADD, G_URG, G_PERI, G_HE}
SRC_INSEE_MAYOTTE = ("INSEE, au 1er janvier 2026 la population de Mayotte est de 323 153 habitants",
                     "https://www.insee.fr/fr/information/9022279")
SRC_CAF_EPCI = ("CAF, allocataires par prestation et par intercommunalité", "https://data.caf.fr/explore/dataset/s_ben_epci_f/")
_BAROMETRE_TEXTE = ("Mesure déclarée, tirée d'une enquête par internet ou par téléphone auprès de 34 940 adultes de 18 à "
                    "79 ans, ce n'est pas un diagnostic. Elle n'est publiée que par région, hors Mayotte, avec un "
                    "intervalle de confiance à 95 % souvent large dans les petites régions et en outre-mer.")
_ODISSE_JEU = "https://odisse.santepubliquefrance.fr/explore/dataset/"
LIMITES = {
    # Baromètre de Santé publique France 2024, santé mentale (description officielle des jeux d'Odissé, lue par l'API
    # le 12 novembre 2026 : 34 940 répondants, 18-79 ans, hors Mayotte, intervalles à 95 %)
    "episode_depressif_declare": {
        # changement de série dit là où la donnée est montrée (audit du 13 novembre 2026, R2) ; Santé publique France
        # ne publie pas de comparaison des deux éditions, le site n'en fait donc pas
        "risque": "mesure déclarée", "texte": _BAROMETRE_TEXTE + (
            " Cette série, de l'édition 2024 sur 17 régions, remplace depuis le 13 novembre 2026 celle de l'édition "
            "2021, qui ne portait que sur les 12 régions de l'Hexagone hors Corse. Le site ne compare pas les deux éditions. Un écart entre elles "
            "ne se lit pas comme une évolution."),
        "sources": [("Santé publique France, Baromètre 2024, épisodes dépressifs par région", _ODISSE_JEU
                     + "episodes-depressifs-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region/")]},
    "trouble_anxieux_generalise": {
        "risque": "mesure déclarée", "texte": _BAROMETRE_TEXTE,
        "sources": [("Santé publique France, Baromètre 2024, trouble anxieux généralisé", _ODISSE_JEU
                     + "trouble-anxieux-generalise-indicateurs-du-barometre-2024/")]},
    "satisfaction_vie": {
        # une note de satisfaction n'appelle pas « ce n'est pas un diagnostic » (audit du 13 novembre 2026)
        "risque": "mesure déclarée", "texte": _BAROMETRE_TEXTE.replace(
            "Mesure déclarée, tirée", "Note moyenne déclarée, tirée").replace(", ce n'est pas un diagnostic", ""),
        "sources": [("Santé publique France, Baromètre 2024, bien-être", _ODISSE_JEU
                     + "bien-etre-indicateurs-du-barometre-2024/")]},
    # conduites suicidaires, alcool et tabac du Baromètre, publiés sans limite jusqu'au 14 novembre 2026 (relevé en
    # préparant les maquettes des fiches) ; couverture lue dans les fichiers publiés : 17 régions pour les mesures de
    # 2024, 12 régions de l'Hexagone hors Corse pour le tabac quotidien, dont la série date de 2021
    "pensees_suicidaires_declarees": {
        "risque": "mesure déclarée", "texte": _BAROMETRE_TEXTE,
        "sources": [("Santé publique France, Baromètre 2024, conduites suicidaires", _ODISSE_JEU
                     + "conduites-suicidaires-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region/")]},
    "tentative_suicide_vie_declaree": {
        "risque": "mesure déclarée", "texte": _BAROMETRE_TEXTE,
        "sources": [("Santé publique France, Baromètre 2024, conduites suicidaires", _ODISSE_JEU
                     + "conduites-suicidaires-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region/")]},
    "alcool_depassement_reperes": {
        "risque": "mesure déclarée", "texte": _BAROMETRE_TEXTE.replace(", ce n'est pas un diagnostic", ""),
        "sources": [("Santé publique France, Baromètre 2024, alcool", _ODISSE_JEU
                     + "alcool-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region/")]},
    "tabac_quotidien": {
        "risque": "mesure déclarée",
        "texte": ("Mesure déclarée, tirée de l'édition 2021 du Baromètre de Santé publique France, auprès d'adultes de "
                  "18 à 75 ans. Elle n'est publiée que pour les 12 régions de l'Hexagone hors Corse, avec une "
                  "fourchette souvent large dans les petites régions. Elle ne se compare pas aux mesures de 2024."),
        "sources": [("Santé publique France, Baromètre, consommation quotidienne de tabac par région", _ODISSE_JEU
                     + "tabac-consommation-quotidienne_reg/")]},
    "deces_attribuables_tabac": {
        "risque": "estimation",
        "texte": ("Estimation et non compte de décès : elle est tirée de la mortalité par cause et de la part de "
                  "fumeurs, standardisée sur l'âge, avec sa fourchette. Publiée seulement par région, hors Mayotte."),
        "sources": [("Santé publique France, décès attribuables au tabac par région", _ODISSE_JEU
                     + "tabac-deces-attribuables-au-tabac_reg/")]},
    "entretien_postnatal_precoce": {
        "risque": "recours aux soins",
        "texte": ("C'est un recours aux soins, qui dépend aussi de l'offre de sages-femmes et de médecins, et non un "
                  "besoin. Taux bruts, selon le domicile des femmes, parmi celles qui ont accouché en maternité et dont "
                  "l'identifiant est retrouvé dans le SNDS. Publié à partir de 2023, non calculé pour Mayotte."),
        "sources": [("Santé publique France, périnatalité, post-partum par département", _ODISSE_JEU
                     + "perinatalite-post-partum-departement/")]},
    "suicides": {
        "risque": "sous-déclaration",
        "texte": ("Les décès par suicide sont sous-déclarés. Les décès de cause inconnue ou d'intention indéterminée "
                  "ne sont pas comptés, et une partie des conclusions d'autopsie ne remontent pas. Pour les décès de "
                  "2006, la sous-estimation était évaluée à 9,4 % en France métropolitaine, 22 % en Rhône-Alpes et "
                  "46 % en Île-de-France. Santé publique France demande de lire les écarts entre départements avec "
                  "prudence."),
        "sources": [SRC_SPF_IDF_2024, SRC_ONS_FICHE14],
        "territoires": {d: ("En Île-de-France, la sous-déclaration des suicides est nettement plus forte qu'ailleurs, le "
                            "taux affiché est à lire comme un minimum.") for d in DEPS_ILE_DE_FRANCE}},
    "hospit_gestes_auto_infliges": {
        "risque": "champ incomplet",
        "texte": ("Seuls les séjours en hôpital de médecine, chirurgie et obstétrique sont comptés. Les séjours en "
                  "établissement psychiatrique ne le sont pas."),
        "sources": [SRC_SPF_IDF_2024]},
    "hospit_gestes_auto_infliges_moins18": {
        "risque": "champ incomplet",
        "texte": ("Seuls les séjours en hôpital de médecine, chirurgie et obstétrique sont comptés, pas ceux en "
                  "établissement psychiatrique, où une partie des jeunes sont hospitalisés. Taux brut des moins de 18 "
                  "ans : il ne se compare pas au taux de tous les âges, standardisé sur l'âge. Les effectifs de moins "
                  "de 5 que Santé publique France masque ne donnent pas de taux."),
        "sources": [SRC_SPF_IDF_2024]},
    "urgences_gestes_auto_infliges": {
        "risque": "sous-déclaration",
        "texte": ("Seuls les services d'urgences générales qui transmettent leurs données sont comptés, et le geste "
                  "n'est pas toujours identifié à l'accueil, d'où une sous-estimation probable. En Provence-Alpes-Côte "
                  "d'Azur et en Corse, un défaut de logiciel a sous-estimé ces passages de 2022 à avril 2024."),
        "sources": [SRC_SPF_IDF_2024],
        "territoires": {d: ("Dans ce département, un défaut de logiciel a sous-estimé les passages aux urgences pour "
                            "geste auto-infligé jusqu'en avril 2024.") for d in DEPS_PACA_CORSE}},
    "prof:infirmier": {
        "risque": "sous-enregistrement",
        "texte": ("Beaucoup d'infirmiers, surtout salariés, ne sont pas encore inscrits au RPPS malgré l'obligation. "
                  "Leurs effectifs sont donc sous-estimés ici, la DREES les compte à partir d'autres sources."),
        "sources": [SRC_DREES_INFIRMIERES]},
    "mayotte": {
        "risque": "données incomplètes",
        "texte": ("À Mayotte, la population de référence est celle du recensement de 2017 (256 518 habitants). Le "
                  "recensement exhaustif mené fin 2025 en compte 323 153 au 1er janvier 2026, soit environ un quart de "
                  "plus. Les densités de Mayotte sont donc surestimées d'autant. Les données de l'Assurance Maladie y "
                  "sont partielles et celles de la CAF absentes. La répartition par âge de la population n'y est pas "
                  "disponible dans les données de l'INSEE utilisées ici : les structures rapportées aux moins de 15 ans "
                  "ou aux 80 ans et plus n'y ont pas de taux publié. Mayotte est écartée des croisements entre "
                  "départements."),
        "sources": [SRC_INSEE_MAYOTTE]},
    "prof:psychiatre": {
        "risque": "lieu déclaré",
        "texte": ("Le répertoire situe chaque psychiatre à l'adresse de la structure où il déclare exercer. La plupart "
                  "des centres médico-psychologiques (CMP) n'ont aucun psychiatre déclaré à leur adresse, les "
                  "consultations y sont rattachées à l'établissement dont ils dépendent. Un territoire sans "
                  "psychiatre déclaré peut donc accueillir des consultations de psychiatrie. Le nombre de CMP de "
                  "chaque territoire, recensés par FINESS et le ROR réunis sans double compte, est donné à côté."),
        "sources": [SRC_RPPS, SRC_FINESS, SRC_ROR]},
    "prof:pedopsychiatre": {
        "risque": "définition étroite",
        "texte": ("La spécialité « pédopsychiatrie » déclarée au répertoire ne concerne qu'une partie des médecins qui "
                  "soignent des enfants et des adolescents. La plupart sont inscrits comme psychiatres, avec une "
                  "qualification pour l'enfant obtenue par une autre voie. La Cour des comptes comptait 545 "
                  "pédopsychiatres au sens strict en 2021, et environ 2 000 en ajoutant les psychiatres qualifiés pour "
                  "l'enfant. Un territoire sans pédopsychiatre déclaré comme tel peut donc compter des psychiatres qui "
                  "soignent des enfants. Le nombre de psychiatres qualifiés pour l'enfant et l'adolescent, toutes "
                  "voies, est donné à côté. Comme les psychiatres, ils consultent aussi dans des structures où ils ne "
                  "sont pas déclarés, rattachées à un hôpital ou à une association, CMP pour enfants et adolescents, "
                  "centres médico-psycho-pédagogiques (CMPP) ou centres d'action médico-sociale précoce (CAMSP). Un "
                  "territoire sans pédopsychiatre déclaré peut donc accueillir des consultations pour enfants. Ces "
                  "lieux, recensés par FINESS et le ROR réunis sans double compte, sont donnés à côté."),
        "sources": [("Cour des comptes, la pédopsychiatrie, un accès et une offre de soins à réorganiser, mars 2023",
                     "https://www.ccomptes.fr/fr/publications/la-pedopsychiatrie"), SRC_RPPS, SRC_FINESS, SRC_ROR]},
    "lieux": {
        "risque": "recensement incomplet",
        "texte": ("Les structures de soins réunissent FINESS et le Répertoire opérationnel des ressources (ROR), rapprochés "
                  "par le numéro FINESS d'établissement, l'entité juridique gestionnaire et la commune, puis par le nom, "
                  "pour qu'une même structure ne compte qu'une fois. Ni l'une ni l'autre base n'est complète. FINESS "
                  "enregistre souvent un CMP sous le numéro de son hôpital, et le ROR est rempli par les établissements "
                  "eux-mêmes, avec une complétude inégale selon les régions et des catégories parfois approximatives "
                  "(équipes mobiles rangées parmi les CMP, unités sans catégorie). Ces erreurs de classement sont "
                  "corrigées par des règles appliquées à toute la France, décrites et chiffrées dans la page méthode. "
                  "Certaines structures manquent aux deux bases, par exemple deux CMP de Martinique cités par l'ARS en "
                  "2018, ou des CMP listés sur le site de leur hôpital (voir les vérifications sur d'autres sources). Une structure n'est pas une capacité, une antenne peut n'ouvrir "
                  "que quelques demi-journées. Un CATTP est compté comme FINESS et la statistique annuelle des "
                  "établissements de santé le comptent, un lieu où l'hôpital déclare cette activité, souvent tenue "
                  "dans un CMP ou un centre de jour qui porte un autre nom. Quand un CMP annonce un CATTP dans son nom ou son "
                  "enseigne (« CMP-CATTP ») et que son gestionnaire n'en a pas d'autre dans la commune, un CATTP est "
                  "compté au même lieu. Les professionnels déclarés sur place viennent du RPPS, beaucoup "
                  "déclarent leur hôpital de rattachement plutôt que le lieu où ils consultent. Les distances sont "
                  "mesurées à vol d'oiseau depuis le centre de la population de chaque commune, moyenne de ses carreaux "
                  "de 200 mètres habités pondérée par leurs habitants (INSEE, Filosofi 2019), point qui peut tomber entre "
                  "deux bourgs d'une même commune. Les carreaux ne couvrent ni la Guadeloupe, ni la Guyane, ni Mayotte, "
                  "où les distances partent du chef-lieu de la commune dans la Base Adresse Nationale. L'emplacement "
                  "d'une structure sans coordonnées connues est le centre de sa commune. Un type recensé dans moins de 90 % des départements est "
                  "listé, mais pas comparé entre territoires. Les PMI sont dites non recensées partout : la liste en "
                  "compte environ 1 200, pour 4 616 points fixes de consultation que les départements déclarent à la "
                  "DREES en 2024 (enquête Aide sociale, volet PMI). Pour les urgences, les maternités, la dialyse, la "
                  "réadaptation et l'hospitalisation à domicile, FINESS donne aussi les activités autorisées et exercées "
                  "par chaque site : un site qui exerce l'activité sans structure de ce type dans le ROR est ajouté à "
                  "son adresse, sauf à moins de 500 mètres d'une structure du même type. Un lieu de CMP est une adresse "
                  "et un public : deux secteurs pour adultes installés à la même adresse ne comptent qu'une fois. Les "
                  "CMP d'un département sont jugés complets quand 90 % au moins relèvent d'établissements dont la liste "
                  "a été vérifiée sur leurs propres sources récentes, sinon quand ils atteignent la moitié du nombre que "
                  "les établissements déclarent à la statistique annuelle des établissements de santé."),
        "sources": [SRC_ROR, SRC_FINESS, SRC_ARS_MARTINIQUE,
                    ("IGN, service de géocodage de la Géoplateforme", GEOCODAGE_PAGE),
                    ("INSEE, données carroyées à 200 m (Filosofi 2019)", INSEE_CARREAUX_PAGE)],
        "territoires": {"971": "En Guadeloupe, distances depuis le chef-lieu de chaque commune, faute de carreaux de l'INSEE.",
                        "973": "En Guyane, distances depuis le chef-lieu de chaque commune, faute de carreaux de l'INSEE.",
                        "976": "À Mayotte, distances depuis le chef-lieu de chaque commune, faute de carreaux de l'INSEE."}},
    "confirmation": {
        "risque": "confirmation incomplète",
        "texte": ("Chaque CMP, CATTP, hôpital de jour en psychiatrie, CMPP, CAMSP, CSAPA et CAARUD est confronté à "
                  "des listes indépendantes de FINESS et du ROR, les sites que son établissement déclare à sa "
                  "certification par la HAS, les évaluations des établissements médico-sociaux publiées par la HAS, "
                  "et les établissements de son gestionnaire inscrits au répertoire Sirene sous une enseigne de son "
                  "type. La liste de la certification reprend les numéros FINESS déclarés par l'établissement à la "
                  "date de sa certification, parfois ancienne de plusieurs années, sans adresse ni activité réelle. "
                  "Les évaluations des établissements médico-sociaux ont commencé en 2023 et chaque structure est "
                  "évaluée une fois tous les cinq ans, une structure pas encore évaluée n'est donc pas douteuse pour "
                  "autant. Les hôpitaux ferment rarement leurs anciens établissements dans Sirene, un établissement "
                  "encore actif dans Sirene peut avoir cessé son activité. Une structure confirmée par l'une de ces "
                  "listes existe dans les listes officielles de son établissement, une structure confirmée par aucune "
                  "reste à confirmer sur les sources de l'établissement. Les rapports et l'atlas réunissent ces "
                  "sources en classes, confirmée (nommée par une source indépendante des deux bases), "
                  "recoupée par la statistique des hôpitaux (SAE, nombre de CATTP de l'hôpital ou places d'hôpital de jour ou lits à temps plein du site, "
                  "l'adresse n'étant pas confirmée), à confirmer (inscrite dans FINESS ou le ROR seulement, pas encore "
                  "vérifiée une à une) et non confirmée (cherchée sur les sources de son établissement sans source "
                  "officielle de moins de trois ans, la date de la recherche étant donnée, et le cas échéant celle de la "
                  "demande de confirmation envoyée à l'établissement). Les rapports réunissent ces deux dernières "
                  "classes dans une colonne « Non confirmées »."),
        "sources": [("HAS, certification des établissements de santé, données ouvertes", HAS_PAGE),
                    ("HAS, résultats d'évaluation des établissements et services sociaux et médico-sociaux",
                     HAS_ESSMS_PAGE),
                    ("INSEE, base Sirene des entreprises et de leurs établissements", SIRENE_PAGE)]},
    "addictions": {
        "risque": "mesure déclarée ou estimée",
        "texte": ("Les consommations d'alcool et de tabac viennent du Baromètre de Santé publique France, une enquête "
                  "où les personnes déclarent elles-mêmes ce qu'elles consomment, ce qui sous-estime en général les "
                  "consommations. Elles ne sont publiées que par région, avec une fourchette souvent large dans les "
                  "petites régions et en outre-mer. Les décès attribuables au tabac sont une estimation. Les personnes "
                  "prises en charge pour une addiction (Assurance Maladie) mesurent le recours aux soins, qui dépend "
                  "aussi de l'offre, et non le besoin."),
        "sources": [("Santé publique France, Baromètre de Santé publique France 2024, alcool",
                     "https://odisse.santepubliquefrance.fr/explore/dataset/"
                     "alcool-indicateurs-du-barometre-de-sante-publique-france-2024-detail-region/"),
                    ("Santé publique France, consommation quotidienne de tabac par région",
                     "https://odisse.santepubliquefrance.fr/explore/dataset/tabac-consommation-quotidienne_reg/"),
                    ("Santé publique France, décès attribuables au tabac par région",
                     "https://odisse.santepubliquefrance.fr/explore/dataset/tabac-deces-attribuables-au-tabac_reg/")]},
    "prof:orthophoniste": {
        "risque": "tous les âges",
        "texte": ("Les orthophonistes soignent des patients de tous les âges, pas seulement des enfants. Le code de la "
                  "santé publique vise les troubles congénitaux, développementaux ou acquis, ce qui comprend les "
                  "troubles du langage après un accident vasculaire cérébral, les maladies neurodégénératives, la voix "
                  "et la déglutition. Leur densité est donc rapportée à toute la population, et un croisement avec "
                  "l'offre pour les enfants n'en décrit qu'une partie de l'activité."),
        "sources": [("Code de la santé publique, article L4341-1 (Légifrance)",
                     "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000047568519"), SRC_RPPS]},
    "prof:psychomotricien": {
        "risque": "tous les âges",
        "texte": ("Les psychomotriciens interviennent auprès des jeunes enfants et des adolescents, mais aussi des "
                  "adultes et des personnes âgées, en psychiatrie, en gériatrie et en établissement pour personnes "
                  "âgées. Leur densité est donc rapportée à toute la population. Beaucoup sont salariés d'un "
                  "établissement, un croisement avec la seule offre libérale n'en décrit qu'une partie."),
        "sources": [("Onisep, fiche métier psychomotricien ou psychomotricienne",
                     "https://www.onisep.fr/ressources/univers-metier/metiers/psychomotricien-psychomotricienne"),
                    ("Ministère de la Santé, répertoire des métiers de la fonction publique hospitalière, psychomotricien",
                     "http://www.metiers-fonctionpubliquehospitaliere.sante.gouv.fr/spip.php?page=fiche-metier&idmet=13"),
                    SRC_RPPS]},
    "prof:medecin_travail": {
        "risque": "pas de soins à la population",
        "texte": ("Les médecins du travail suivent les salariés de leur entreprise ou de leur service de santé au "
                  "travail. Ils ne soignent pas la population du territoire où ils sont déclarés."),
        "sources": [SRC_RPPS]},
    "prof:medecin_sante_publique": {
        "risque": "pas de soins à la population",
        "texte": ("Les médecins de santé publique exercent surtout dans des administrations, des agences ou des services "
                  "d'épidémiologie et de prévention, rarement en soins à la population."),
        "sources": [SRC_RPPS]},
    "prof:psychologue": {
        "risque": "répertoire récent",
        # texte refait à chaque exécution avec les écarts de concordance_effectifs.csv (concordance.limite_psychologues),
        # celui-ci ne sert que si la série de la DREES n'a pas pu être lue
        # date de la bascule relue sur la page de l'Agence du numérique en santé le 17 décembre 2026 (« La bascule des
        # professionnels ADELI dans le RPPS [...] a eu lieu le 3/06/2024 »)
        "texte": ("Les psychologues inscrits au répertoire ADELI sont passés au RPPS le 3 juin 2024 (Agence du "
                  "numérique en santé, « Bascule des professionnels ADELI dans le RPPS »). Leur nombre diffère des "
                  "séries ADELI de la DREES, qui ne portent pas sur le même champ, l'écart est détaillé dans la page "
                  "méthode."),
        "sources": [SRC_ANS_BASCULE, ("DREES, la démographie des professionnels de santé", DREES_DEMOGRAPHIE_PAGE)]},
    "route": {
        "risque": "champ limité",
        "texte": ("Temps d'un trajet en voiture aux heures creuses vers le professionnel libéral le plus proche. Il ne "
                  "dit rien des délais de rendez-vous, des tarifs ni des transports en commun, et ne couvre que "
                  "l'Hexagone, la Martinique et La Réunion."),
        "sources": [SRC_INSEE_ROUTE]},
    # mesuré à chaque exécution par lieux.controle_route_cmp (note docs/note_valeurs_aberrantes_2026-10-28.md)
    "route_psychiatrie_ambulatoire": {
        "risque": "recensement incomplet",
        "texte": ("Le temps de route de l'INSEE vers la psychiatrie ambulatoire contredit, dans de nombreuses communes, "
                  "la distance au CMP le plus proche (plus de 3 minutes par kilomètre à vol d'oiseau, plus 10 minutes, "
                  "par exemple 22 minutes pour un CMP à un peu plus d'un kilomètre). La même règle appliquée aux "
                  "urgences ne retient presque aucune commune. La base "
                  "permanente des équipements ne compte vraisemblablement que les CMP inscrits sous leur propre "
                  "catégorie dans FINESS, alors qu'un CMP sur trois n'y figure que sous le numéro de son hôpital ou "
                  "seulement dans le ROR. Ce temps n'est donc pas montré pour un territoire dont plus de 1 % des "
                  "habitants vivent dans une telle commune, ni pour la France entière. Le fichier des temps de trajet "
                  "le garde avec une colonne de fiabilité. La distance au CMP le plus proche, tirée de FINESS et du ROR "
                  "réunis, est plus sûre."),
        "sources": [SRC_INSEE_ROUTE, SRC_FINESS, SRC_ROR]},
    # quelques entités juridiques répondent à la SAE pour des établissements d'un autre département ; le site range
    # leurs moyens au département de l'activité (DEP_DIFF du fichier d'identification, sae._dep_fi ; documentation des
    # bases statistiques de la SAE 2025, page 8 ; audit du 16 décembre 2026, D1)
    "sae": {
        "risque": "rattachement",
        "texte": ("Les moyens de la psychiatrie hospitalière sont déclarés par les établissements et rattachés au "
                  "département où l'établissement exerce son activité, pas à celui des patients. Quand une entité "
                  "répond pour un établissement situé dans un autre département, ses moyens sont comptés dans le "
                  "département de l'activité. Les structures d'un établissement (CMP, hôpitaux de jour) situées dans un "
                  "département voisin restent comptées avec lui."),
        "sources": [SRC_DREES_SAE]},
}
# périmètre élargi de la santé mentale, montré sans limite écrite jusqu'au 12 décembre 2026 (relecture de la série
# Bluesky du 11 décembre) ; le champ est celui de FINESS_SANTE_MENTALE
_ELARGI_TEXTE = ("Salariés d'un établissement de catégorie psychiatrique ou médico-psychologique dans FINESS, rattachés "
                 "au département de l'établissement. Les services de psychiatrie des hôpitaux généraux ne sont pas "
                 "repérables et restent hors champ, comme l'exercice libéral. Ce périmètre se lit à côté des effectifs "
                 "des professions, il ne s'y ajoute pas.")
LIMITES["perimetre_elargi"] = {"risque": "champ limité", "texte": _ELARGI_TEXTE, "sources": [SRC_RPPS, SRC_FINESS]}
LIMITES["prof:" + PREFIXE_ELARGI + "infirmier"] = {
    "risque": "champ limité",
    "texte": _ELARGI_TEXTE + (" Beaucoup d'infirmiers salariés ne sont pas encore inscrits au RPPS malgré l'obligation : "
                              "leur nombre est sous-estimé."),
    "sources": [SRC_RPPS, SRC_FINESS, SRC_DREES_INFIRMIERES]}
LIMITES["ald"] = {
    "risque": "reconnaissance administrative",
    "texte": ("Une affection de longue durée est reconnue à la demande du médecin, après accord du service médical de "
              "l'Assurance Maladie. Les chiffres comptent les personnes dont la maladie a été reconnue, pas toutes les "
              "personnes malades, et dépendent donc aussi du recours aux soins. Ils ne couvrent que le régime général. "
              "L'hypertension artérielle sévère n'ouvre plus de nouvelle ALD depuis juin 2011."),
    "sources": [SRC_ALD, SRC_ALD_DEMANDE, SRC_ALD_HTA],
    "territoires": {"976": "Pour Mayotte, l'Assurance Maladie indique que les données ne sont pas exhaustives."}}
LIMITES["caf"] = {
    "risque": "champ incomplet",
    "texte": ("Les allocations comptées ici sont celles versées par la CAF. Les personnes qui relèvent du régime "
              "agricole les reçoivent de la MSA et ne sont pas comptées, ce qui sous-estime ces chiffres surtout dans "
              "les territoires ruraux. Par intercommunalité, les effectifs sont arrondis à 5."),
    "sources": [SRC_CAF_MSA, SRC_CAF_EPCI],
    "territoires": {"976": "Mayotte n'apparaît pas dans ces données de la CAF."}}
LIMITES["evolution"] = {
    "risque": "champ différent",
    # lieu de l'activité la plus récente : le RPPS n'a pas de notion d'activité principale ; extraction de 2024 au 30
    # septembre, reconstituée au 1er janvier (feuille « Lisez-moi » des classeurs de la DREES publiés le 2 juillet 2026)
    "texte": ("L'évolution vient des séries de la DREES, qui comptent chaque professionnel une seule fois, dans le "
              "département de son activité la plus récente, alors que les autres chiffres de ce site comptent une "
              "personne dans chaque territoire où elle exerce. En 2024, la DREES a reconstitué la situation au "
              "1er janvier à partir d'une extraction du répertoire de septembre. Les populations des trois dernières "
              "années sont provisoires."),
    "sources": [("DREES, la démographie des professionnels de santé", DREES_DEMOGRAPHIE_PAGE),
                ("INSEE, estimations localisées de population", INSEE_ESTIMATIONS_PAGE)]}
# Phrase courte de chaque limite, montrée seule sous la figure de l'atlas, le texte entier s'ouvrant au clic (chantier
# d'organisation de l'atlas, 22 octobre 2026). Sans phrase courte, la première phrase du texte sert. Chaque phrase
# résume le texte de la limite sans rien y ajouter.
LIMITES_COURT = {
    "mayotte": ("À Mayotte, les densités sont surestimées d'environ un quart (population de 2017), les structures pour "
                "enfants ou pour personnes âgées n'ont pas de taux (répartition par âge non disponible) et Mayotte est "
                "écartée des croisements entre départements."),
    "prof:psychiatre": "Un territoire sans psychiatre déclaré peut accueillir des consultations de psychiatrie, dans les CMP.",
    "perimetre_elargi": ("Établissements psychiatriques de FINESS seulement : les services de psychiatrie des hôpitaux "
                         "généraux et l'exercice libéral sont hors champ."),
    "prof:esm_infirmier": ("Établissements psychiatriques de FINESS seulement, hors services de psychiatrie des hôpitaux "
                           "généraux, et infirmiers salariés pas tous inscrits au RPPS."),
    "prof:psychologue": ("Les psychologues sont passés d'ADELI au RPPS le 3 juin 2024, leur nombre diffère des séries "
                         "de la DREES, sur un champ différent."),
    "lieux": "Ni FINESS ni le ROR ne sont complets, certaines structures manquent aux deux bases ou y sont mal classées.",
    "confirmation": ("Une structure à confirmer ou non confirmée n'est pas douteuse pour autant, les listes qui servent "
                     "à confirmer sont incomplètes ou anciennes et beaucoup d'établissements ne publient pas la liste de "
                     "leurs lieux de consultation."),
    "route": ("Temps en voiture vers le libéral le plus proche, sans les délais de rendez-vous, les tarifs ni les "
              "transports en commun."),
    "route_psychiatrie_ambulatoire": ("Le temps de l'INSEE vers la psychiatrie ambulatoire n'est pas montré là où il "
                                      "contredit la distance au CMP le plus proche, sa base ignorant vraisemblablement "
                                      "un CMP sur trois."),
    "ald": "Les ALD comptent les personnes dont la maladie a été reconnue, pas toutes les personnes malades.",
    "caf": "Les allocations versées par la MSA ne sont pas comptées, ce qui sous-estime ces chiffres surtout en zone rurale.",
    "evolution": ("Les séries de la DREES comptent chaque professionnel une seule fois, dans le département de son "
                  "activité la plus récente."),
    # phrases courtes montrées sous la ligne de la fiche d'un territoire (inventaire des limites, 31 octobre 2026)
    "prof:pedopsychiatre": ("La pédopsychiatrie déclarée ne concerne qu'une partie des médecins qui soignent des enfants, "
                            "la plupart sont psychiatres, qualifiés pour l'enfant par une autre voie."),
    "suicides": ("Suicides sous-déclarés, les décès d'intention indéterminée ne sont pas comptés et une partie des "
                 "conclusions d'autopsie ne remontent pas."),
    "hospit_gestes_auto_infliges": ("Séjours en hôpital de médecine, chirurgie et obstétrique seulement, pas en "
                                    "établissement psychiatrique."),
    "hospit_gestes_auto_infliges_moins18": ("Hôpital général seulement, pas la psychiatrie ; taux brut, qui ne se compare "
                                            "pas au taux de tous les âges, standardisé sur l'âge."),
    "urgences_gestes_auto_infliges": ("Seules les urgences qui transmettent leurs données sont comptées, et le geste n'est "
                                      "pas toujours identifié à l'accueil, d'où une sous-estimation probable."),
    "prof:orthophoniste": ("Les orthophonistes soignent tous les âges, pas seulement des enfants, la densité est "
                           "rapportée à toute la population."),
    "prof:psychomotricien": ("Les psychomotriciens soignent aussi des adultes et des personnes âgées, la densité est "
                             "rapportée à toute la population."),
    "sae": ("Moyens déclarés par les établissements, rattachés au département de leur activité, pas à celui des "
            "patients."),
}
# âge des professionnels (DREES) et dépassements réellement facturés (Assurance Maladie), 28 octobre 2026
LIMITES["age_drees"] = {
    "risque": "définition différente",
    "texte": ("La DREES compte chaque professionnel une fois, dans le département de son activité la plus récente, au "
              "1er janvier, ce qui diffère des comptages par lieu d'exercice du reste du site. Les séries des "
              "professions longtemps inscrites au répertoire ADELI (psychologues, orthophonistes, psychomotriciens, "
              "ergothérapeutes et autres) ne comptent que les actifs de moins de 62 ans, leur âge n'est donc pas "
              "montré. L'extraction ouverte du RPPS ne donne pas l'âge. Une part n'est pas publiée quand le "
              f"département compte moins de {PART_LIBERAL_EFFECTIF_MIN} professionnels."),
    "sources": [("DREES, la démographie des professionnels de santé depuis 2012", DREES_DEMOGRAPHIE_PAGE)]}
LIMITES["taux_depassement"] = {
    "risque": "champ partiel",
    # règle appliquée : moins de AMELI_SECTEURS_EFFECTIF_MIN libéraux de secteur 2 (ameli_acces.charger), pas « aucun »
    # (audit du 16 décembre 2026, D5)
    "texte": ("Le taux ne concerne que les libéraux de secteur 2 et les dépassements facturés à l'Assurance Maladie. "
              f"Il n'est pas publié quand le territoire compte moins de {AMELI_SECTEURS_EFFECTIF_MIN} libéraux de "
              "secteur 2. Les médecins généralistes de ce "
              "jeu excluent les médecins à expertise particulière (MEP), que l'Assurance Maladie compte à part."),
    "sources": [("Assurance Maladie, professionnels de santé libéraux, montants des honoraires par territoire",
                 "https://data.ameli.fr/explore/dataset/honoraires/")]}
LIMITES_COURT["age_drees"] = ("Âge d'après la DREES, au lieu de l'activité la plus récente, psychologues et autres professions "
                              "d'ADELI absents.")
LIMITES_COURT["taux_depassement"] = (f"Libéraux de secteur 2 seulement, taux non publié sous "
                                     f"{AMELI_SECTEURS_EFFECTIF_MIN} libéraux de secteur 2.")
# l'aide sociale à l'enfance compte des mesures, pas des enfants (Les Dossiers de la DREES n° 138, juin 2026 : 405 500
# mesures pour 392 600 enfants et jeunes fin 2024 ; audit du 16 décembre 2026, D6)
LIMITES["ase"] = {
    "risque": "unité de compte",
    "texte": ("Le taux compte des mesures en cours au 31 décembre, pas des enfants : un même jeune peut en avoir "
              "plusieurs, si bien qu'il dépasse un peu la part des jeunes concernés. Les placements décidés directement "
              "par le juge sont compris."),
    "sources": [("DREES, indicateurs sociaux départementaux, enfance et jeunesse en danger",
                 "https://data.drees.solidarites-sante.gouv.fr/explore/dataset/596_enfance-et-jeunesse-en-danger/")]}
LIMITES_COURT["ase"] = "Compte des mesures, pas des enfants : un même jeune peut en avoir plusieurs."
LIMITES["file_active"] = {
    "risque": "champ partiel",
    "texte": ("Moyenne des seuls libéraux, comptés au département de leur cabinet principal, quel que soit le domicile "
              "de leurs patients. Elle dit la charge d'un libéral, pas l'accès des habitants, et ne compte ni l'activité "
              "salariée ni celle des cabinets secondaires. Non publiée sous 5 libéraux (secret statistique). Les "
              "médecins généralistes de ce jeu excluent les médecins à expertise particulière (MEP)."),
    "sources": [("Assurance Maladie, professionnels de santé libéraux, patientèle par territoire",
                 "https://data.ameli.fr/explore/dataset/patientele/"),
                ("Assurance Maladie, méthode des données sur les professionnels de santé libéraux",
                 "https://data.ameli.fr/pages/data-professionnels-sante-liberaux-methode/")]}
LIMITES_COURT["file_active"] = "Libéraux seulement, au cabinet principal, non publiée sous 5 libéraux."
# victimes de violences enregistrées (SSMSI) et lieux d'aide aux victimes (DILA), limites 1 à 7 de
# docs/audit_ssmsi_2026-12-17_grille.md, partie 4, textes de la maquette validée le 18 décembre 2026
LIMITES["victimes"] = {
    "risque": "faits enregistrés, pas subis",
    "texte": ("Ces chiffres comptent les victimes enregistrées par la police et la gendarmerie, pas les violences "
              "subies : ils dépendent du dépôt de plainte, qui varie selon les violences (d’après les enquêtes Cadre de "
              "vie et sécurité, en moyenne de 2011 à 2018, 12\u202f% des victimes de violences sexuelles hors ménage "
              "portent plainte). Les faits sont comptés là où ils ont eu lieu, l’année où ils sont enregistrés, parfois "
              "longtemps après (violences sexuelles subies dans l’enfance) : un territoire qui reçoit beaucoup de "
              "visiteurs, ville centre ou lieu touristique, a des taux plus hauts que ses seuls habitants ne le "
              "feraient. Les deux séries de violences physiques ont été refondues par le SSMSI en juillet 2025, de 2016 "
              "à 2024, pour inclure les mineurs de moins de 15 ans : elles ne se comparent pas aux chiffres publiés avant. Les taux de 2023 "
              "à 2025 sont calculés sur la population de 2023 ; ceux de Mayotte, sur sa population de 2017, ce qui les "
              "surestime : Mayotte est comptée dans l’ensemble des départements, pas dans les positions. Par "
              "intercommunalité, la valeur est estimée : aux communes que le SSMSI ne diffuse pas (une commune n’est "
              "diffusée que si plus de 5 faits y ont été enregistrés pendant trois années successives, ou aucun fait pendant trois années successives), on prête la moyenne publiée des communes non diffusées de leur département ; "
              "elle n’est montrée que si cette part estimée ne dépasse pas 25\u202f%, et la somme des communes d’un "
              "département égale sa valeur publiée."),
    "sources": [("SSMSI, documentation des bases de la délinquance enregistrée, juillet 2026", SSMSI_DOC),
                ("SSMSI, bases statistiques communale, départementale et régionale, data.gouv.fr", SSMSI_PAGE)],
    # Mayotte, son département, sa région et ses cinq intercommunalités (référentiel Etalab, décembre 2026) ; la part des
    # violences intrafamiliales, rapport de deux nombres de victimes, ne dépend pas de la population (relecture du
    # 19 décembre 2026)
    "territoires": {
        "976": ("Les taux pour 1\u202f000 habitants de Mayotte sont surestimés : ils reposent sur sa population de 2017 "
                "pour toutes les années (la part des violences intrafamiliales, qui rapporte deux nombres de victimes, "
                "n’en dépend pas). Mayotte est comptée dans l’ensemble des départements, pas dans les positions."),
        "reg:06": ("Les taux pour 1\u202f000 habitants de Mayotte sont surestimés : ils reposent sur sa population de "
                   "2017 pour toutes les années (la part des violences intrafamiliales, qui rapporte deux nombres de "
                   "victimes, n’en dépend pas). Mayotte est comptée dans l’ensemble des régions, pas dans les positions."),
        **{c: ("Les taux pour 1\u202f000 habitants des intercommunalités de Mayotte sont surestimés : ils reposent sur "
               "la population de 2017 pour toutes les années. Elles ne comptent pas dans les positions.")
           for c in ("200050532", "200059871", "200060457", "200060465", "200060473")}}}
LIMITES_COURT["victimes"] = "Victimes enregistrées, pas violences subies : dépend du dépôt de plainte."
LIMITES["aide_victimes"] = {
    "risque": "recensement partiel",
    "texte": ("Distance à vol d’oiseau depuis le centre de population de chaque commune jusqu’à la commune du lieu "
              "d’aide le plus proche : les habitants de la commune d’un lieu comptent à moins d’un kilomètre. "
              "L’annuaire recense les bureaux d’aide aux victimes des tribunaux judiciaires et les CIDFF, mais mal les "
              "associations d’aide aux victimes, et ignore les permanences ; les bureaux d’aide aux victimes suivent "
              "la carte judiciaire."),
    "sources": [("DILA, annuaire de l’administration, base de données locales, data.gouv.fr", DILA_PAGE)]}
LIMITES_COURT["aide_victimes"] = "Distance à vol d’oiseau ; l’annuaire recense mal les associations et ignore les permanences."
# limites en une ligne des indicateurs de Santé publique France : la première phrase seule perdait « hors Mayotte » et
# l'intervalle de confiance, et pour l'épisode dépressif le changement de série (audit du 13 novembre 2026)
_BAROMETRE_COURT = "Mesure déclarée d'une enquête, par région seulement, hors Mayotte, intervalle de confiance souvent large."
for _k, _c in {"episode_depressif_declare": _BAROMETRE_COURT[:-1] + ", série 2024 qui ne se compare pas à celle de 2021.",
               "trouble_anxieux_generalise": _BAROMETRE_COURT,
               "satisfaction_vie": _BAROMETRE_COURT.replace("Mesure déclarée", "Note déclarée"),
               "pensees_suicidaires_declarees": _BAROMETRE_COURT, "tentative_suicide_vie_declaree": _BAROMETRE_COURT,
               "alcool_depassement_reperes": _BAROMETRE_COURT,
               "tabac_quotidien": "Mesure déclarée de 2021, 12 régions de l'Hexagone hors Corse, fourchette souvent large.",
               "deces_attribuables_tabac": "Estimation et non compte de décès, par région seulement, hors Mayotte.",
               "entretien_postnatal_precoce": "Recours aux soins et non besoin, publié depuis 2023, non calculé pour Mayotte."}.items():
    if _k in LIMITES:
        LIMITES_COURT[_k] = LIMITES[_k]["court"] = _c
# ---- audit de justesse du 16 décembre 2026 : limites des indicateurs dont le texte décrivait mal ce qu'ils mesurent
# Chaque texte s'appuie sur la documentation officielle relue le 16 décembre 2026, citée dans ses sources.
SRC_INSEE_SALAIRES = ("INSEE, salaires et revenus d'activité, champ et définitions (Base Tous salariés)",
                      "https://www.insee.fr/fr/statistiques/9035813?geo=DEP-93")
SRC_INSEE_SUROCCUPATION = ("INSEE, vivre dans un logement suroccupé, définition de la suroccupation",
                           "https://www.insee.fr/fr/statistiques/4962864")
SRC_INSEE_DOSSIER = ("INSEE, dossier complet (recensement de la population)", INSEE_PAGE_DOSSIER)
SRC_AMELI_SECTEURS = ("Assurance Maladie, effectifs des libéraux par secteur conventionnel",
                      "https://data.ameli.fr/explore/dataset/demographie-secteurs-conventionnels/")
SRC_AMELI_ALD_SANS_MT = ("Assurance Maladie, part des patients en affection longue durée sans médecin traitant",
                         "https://data.ameli.fr/explore/dataset/patients-longueduree-annuelle/")
SRC_SANTE_FR_ALD_MT = ("Ministère chargé de la santé, personnes en ALD sans médecin traitant dans mon territoire "
                       "(santé.fr, 9 mai 2023)", "https://www.sante.fr/node/6904111")
SRC_AMELI_MEDECIN_TRAITANT = ("ameli.fr, choisir et déclarer votre médecin traitant",
                              "https://www.ameli.fr/assure/droits-demarches/principes/choisir-et-declarer-votre-medecin-traitant")
SRC_PSYCHOTHERAPEUTE = ("Décret n° 2010-534 du 20 mai 2010 relatif à l'usage du titre de psychothérapeute (Légifrance)",
                        "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000022244482")
# salaire au lieu de travail (D1 de la partie sociale) : remplace « Décrit les habitants du territoire » du catalogue
LIMITES["salaire_moyen"] = {
    "risque": "lieu de travail", "nom": "Salaire moyen, au lieu de travail",
    "texte": ("Le salaire est celui des emplois situés dans le territoire, au lieu de travail, et non celui de ses "
              "habitants : un territoire où se concentrent des emplois qualifiés a un salaire élevé même si ses habitants "
              "travaillent ailleurs. Il ne porte que sur les salariés du secteur privé, hors agriculture et particuliers "
              "employeurs, en équivalent temps plein. Jusqu'au millésime 2022, l'INSEE publiait un salaire horaire au "
              "lieu de résidence : les deux séries ne se comparent pas."),
    "court": "Salaire des emplois privés situés dans le territoire, au lieu de travail, pas le revenu de ses habitants.",
    "sources": [SRC_INSEE_SALAIRES]}
# personnes seules : population des ménages (FAM_G2), hors EHPAD et autres établissements (D3 de la partie sociale)
_MENAGES = ("Ne compte que les personnes qui vivent dans un logement ordinaire (population des ménages du "
            "recensement) : celles qui vivent en EHPAD, en foyer ou dans un autre établissement ne sont ni au numérateur "
            "ni au dénominateur.")
LIMITES["part_80p_seuls"] = {
    "risque": "champ limité", "nom": "Personnes de 80 ans et plus vivant seules, population des ménages",
    "texte": _MENAGES + (" Une part notable des 80 ans et plus vit en établissement, davantage dans les départements où "
                         "l'hébergement des personnes âgées est fréquent : la part ne décrit pas toutes les personnes de "
                         "80 ans et plus du territoire."),
    "court": "Personnes de 80 ans et plus en logement ordinaire seulement, hors EHPAD et autres établissements.",
    "sources": [SRC_INSEE_DOSSIER]}
LIMITES["part_seuls"] = {
    "risque": "champ limité", "nom": "Personnes de 15 ans et plus vivant seules, population des ménages",
    "texte": _MENAGES,
    "court": "Personnes de 15 ans et plus en logement ordinaire seulement, hors EHPAD et autres établissements.",
    "sources": [SRC_INSEE_DOSSIER]}
# suroccupation : un logement d'une pièce est toujours suroccupé par construction de la norme (D5 de la partie sociale)
LIMITES["part_logements_suroccupes"] = {
    "risque": "définition", "nom": "Logements suroccupés, logements d'une pièce",
    "texte": ("Par construction de la norme de l'INSEE (une pièce de séjour pour le ménage, puis des pièces selon sa "
              "composition), un logement d'une seule pièce est toujours compté comme suroccupé, même occupé par une "
              "personne seule. Là où les studios sont nombreux, dans les grandes villes surtout, la part tient en partie "
              "à ces logements, pas seulement au manque de place des familles."),
    "court": "Un logement d'une pièce compte toujours comme suroccupé, même occupé par une personne seule.",
    "sources": [SRC_INSEE_SUROCCUPATION]}
# patients en ALD sans médecin traitant : la limite des tableaux ALD de data.gouv (« régime général ») lui était
# rattachée par l'alias ald_ (D3 de la partie Assurance Maladie)
LIMITES["ald_sans_medecin_traitant"] = {
    "risque": "déclaration administrative", "nom": "Patients en ALD sans médecin traitant",
    "texte": ("La part compte les patients en affection de longue durée qui n'ont déclaré aucun médecin traitant à "
              "l'Assurance Maladie. Un patient peut voir régulièrement un médecin sans l'avoir déclaré comme médecin "
              "traitant : la part mesure l'absence de déclaration, pas l'absence de suivi. Elle n'est pas publiée par "
              "âge."),
    "court": "Absence de médecin traitant déclaré, pas absence de suivi ; part non publiée par âge.",
    "sources": [SRC_AMELI_ALD_SANS_MT, SRC_SANTE_FR_ALD_MT]}
# part des libéraux en secteur 2 : décrit des médecins, pas des habitants (D7 et D10 de la partie Assurance Maladie)
LIMITES["depassements"] = {
    "risque": "champ partiel", "nom": "Libéraux en secteur 2 ou non conventionnés",
    "texte": ("La part décrit les médecins libéraux installés dans le département au 31 décembre, selon leur secteur "
              "conventionnel, pas les habitants, qui peuvent consulter ailleurs. Un médecin de secteur 2 peut pratiquer "
              "des dépassements sans en facturer à chaque acte. La part n'est pas calculée sous "
              f"{AMELI_SECTEURS_EFFECTIF_MIN} libéraux. Les médecins généralistes de ce jeu excluent les médecins à "
              "expertise particulière (MEP), que l'Assurance Maladie compte à part."),
    "court": (f"Décrit les libéraux installés dans le département, pas les habitants ; non calculée sous "
              f"{AMELI_SECTEURS_EFFECTIF_MIN} libéraux."),
    "sources": [SRC_AMELI_SECTEURS]}
# patientèle « médecin traitant » des pédiatres : 7 patients en moyenne en France en 2016, 100 en 2017 (jeu
# « patientele » en cache, D9 de la partie Assurance Maladie)
LIMITES["patients_mt_pediatre"] = {
    "risque": "série en construction", "nom": "Patientèle « médecin traitant » des pédiatres",
    "texte": LIMITES["file_active"]["texte"] + (
        " La déclaration d'un médecin traitant pour les enfants de moins de 16 ans date de 2016 : la patientèle "
        "« médecin traitant » des pédiatres part de presque rien en 2016 (7 patients en moyenne en France, 100 en "
        "2017). Dans la série téléchargeable, sa hausse depuis tient d'abord à la diffusion de cette déclaration."),
    "court": "Libéraux seulement ; déclaration ouverte aux moins de 16 ans en 2016, série à lire à partir de 2017.",
    "sources": LIMITES["file_active"]["sources"] + [SRC_AMELI_MEDECIN_TRAITANT]}
# infirmières libérales (SNDS) : cabinet principal et activité facturée dans l'année, pas le lieu de l'activité la plus
# récente au 1er janvier (feuille « Lisez-moi » du classeur de la DREES en cache ; D4c de la partie professionnels)
LIMITES["age60_infirmier_liberal"] = {
    "risque": "définition différente", "nom": "Âge des infirmières libérales (SNDS)",
    "texte": ("La DREES compte chaque infirmière libérale une fois, dans le département de son cabinet principal, et la "
              "tient pour active une année si elle a facturé dans l'année un soin remboursé par l'Assurance Maladie "
              "(SNDS). Ce comptage diffère de celui du répertoire RPPS, qui sert au reste du site. Une part n'est pas "
              f"publiée quand le département compte moins de {PART_LIBERAL_EFFECTIF_MIN} infirmières libérales."),
    "court": "Infirmières libérales du SNDS, au cabinet principal, actives si elles ont facturé un soin dans l'année.",
    "sources": [("DREES, la démographie des professionnels de santé depuis 2012", DREES_DEMOGRAPHIE_PAGE)]}
# psychothérapeutes et ostéopathes : un titre souvent porté avec une autre profession (activités du RPPS en cache,
# décembre 2026 : 86,6 % des psychothérapeutes, surtout psychologues, et 27,4 % des ostéopathes, surtout
# masseurs-kinésithérapeutes ; D1 de la partie professionnels). Les parts écrites sont contrôlées par
# test_audit1216_titres_et_formations_rpps.
LIMITES["prof:psychotherapeute"] = {
    "risque": "double inscription", "nom": "Psychothérapeutes, autre profession",
    "texte": ("Le titre de psychothérapeute s'ajoute le plus souvent à une autre profession : près de neuf sur dix des "
              "personnes comptées ici sont aussi inscrites au RPPS sous une autre profession, surtout comme "
              "psychologues, parfois comme psychiatres ou autres médecins. Ce sont donc pour l'essentiel les mêmes "
              "personnes que celles comptées à côté, et leurs densités ne s'additionnent pas. L'usage du titre suppose "
              "l'inscription au registre national des psychothérapeutes, après une formation en psychopathologie "
              "clinique."),
    "court": ("Près de neuf psychothérapeutes sur dix sont aussi inscrits sous une autre profession, surtout "
              "psychologues : les densités ne s'additionnent pas."),
    "sources": [SRC_RPPS, SRC_PSYCHOTHERAPEUTE]}
LIMITES["prof:" + PREFIXE_ELARGI + "psychotherapeute"] = {
    "risque": "champ limité", "nom": "Psychothérapeutes des établissements psychiatriques (périmètre élargi)",
    "texte": _ELARGI_TEXTE + (" La plupart des psychothérapeutes inscrits au RPPS le sont aussi sous une autre "
                              "profession, surtout comme psychologues : leur nombre ne s'ajoute pas à celui des "
                              "psychologues."),
    "court": ("Établissements psychiatriques de FINESS seulement ; la plupart des psychothérapeutes sont aussi "
              "psychologues, les nombres ne s'additionnent pas."),
    "sources": [SRC_RPPS, SRC_FINESS, SRC_PSYCHOTHERAPEUTE]}
LIMITES["prof:osteopathe"] = {
    "risque": "double inscription", "nom": "Ostéopathes, autre profession",
    "texte": ("Plus d'un ostéopathe sur quatre est aussi inscrit au RPPS sous une autre profession, le plus souvent comme "
              "masseur-kinésithérapeute, parfois comme médecin ou infirmier. Ces personnes sont comptées aussi dans "
              "leur autre profession, et les densités ne s'additionnent pas."),
    "court": "Plus d'un ostéopathe sur quatre est aussi kinésithérapeute, médecin ou infirmier.",
    "sources": [SRC_RPPS]}
# spécialités comptées sur la seule spécialité ordinale (rpps.specialites_medecins), alors que beaucoup de médecins les
# exercent avec une capacité, une compétence ou un DESC (fichier des savoir-faire du RPPS du 10 décembre 2026, médecins
# inscrits : allergologie 572 en spécialité ordinale pour 1 859 par une autre voie seulement, gériatrie et gérontologie
# 4 144 pour 4 698, médecine d'urgence 3 425 pour 2 005 ; D2 de la partie professionnels). Texte repris par la limite
# de chaque spécialité. Le gériatre et l'urgentiste reçoivent à l'exécution la limite « exercice surtout salarié »
# (limites.specialites_salariees), qui doit reprendre ce texte : une limite écrite ici pour eux la masquerait
# (limites.completer n'ajoute pas une limite déjà écrite).
_ORDINALE = ("Seuls les médecins inscrits avec la spécialité ordinale de {s} sont comptés. Ceux qui l'exercent avec une "
             "capacité, une compétence ou un diplôme d'études spécialisées complémentaire (DESC) restent comptés dans "
             "leur spécialité d'inscription, le plus souvent la médecine générale ; {ampleur}. La densité sous-estime "
             "donc l'offre de {s}, comme pour la pédopsychiatrie.")
SPECIALITE_ORDINALE_SEULE = {
    "allergologue": _ORDINALE.format(s="l'allergologie",
                                     ampleur="c'est le cas de la plupart des médecins formés à l'allergologie"),
    "geriatre": _ORDINALE.format(s="la gériatrie", ampleur="c'est le cas d'environ la moitié des médecins formés à la "
                                                           "gériatrie ou à la gérontologie"),
    "urgentiste": _ORDINALE.format(s="la médecine d'urgence", ampleur="c'est le cas de plus d'un tiers des médecins "
                                                                       "formés à la médecine d'urgence"),
}
LIMITES["prof:allergologue"] = {
    "risque": "définition étroite", "nom": "Allergologues, spécialité ordinale seulement",
    "texte": SPECIALITE_ORDINALE_SEULE["allergologue"],
    "court": "Spécialité ordinale seulement : la plupart des médecins formés à l'allergologie ne sont pas comptés ici.",
    "sources": [SRC_RPPS]}
for _k, _L in list(LIMITES.items()):
    if _L.get("court") and _k not in LIMITES_COURT:
        LIMITES_COURT[_k] = _L["court"]
LIMITES_ALIAS = {"ase_": "ase", "route:psychiatrie_ambulatoire": "route_psychiatrie_ambulatoire", "prof:" + PREFIXE_ELARGI: "perimetre_elargi",
                 "sae_": "sae", "ald_": "ald", "caf_": "caf", "evol:": "evolution", "lieu_": "lieux", "lieux:": "lieux",
                 "age60_": "age_drees", "taux_depassement_": "taux_depassement", "depassements_": "depassements",
                 "file_active_": "file_active", "patients_mt_": "file_active",
                 # victimes enregistrées et lieux d'aide aux victimes (lot SSMSI, 18 décembre 2026)
                 "vict_": "victimes", "aide_victimes_": "aide_victimes"}

# Les trois listes qui suivent diffèrent à dessein (grille des statistiques du 12 décembre 2026, partie 3.2) : la loi
# inverse et ses cartes ne retiennent pas les passages aux urgences pour geste auto-infligé, sous-estimés là où les
# urgences ne transmettent pas leurs données et faussés en Provence-Alpes-Côte d'Azur et en Corse de 2022 à 2024
# (config.LIMITES) ; la concordance entre indicateurs de besoin ne retient pas les ALD pour troubles psychiatriques,
# qui suivent l'accès aux soins autant que le besoin ; les croisements entre indicateurs, descriptifs, prennent tout.
LOI_INVERSE_BESOINS = ["suicides", "hospit_gestes_auto_infliges", "pec_troubles_psy"]
LOI_INVERSE_PROFESSIONS = ["psychiatre", "psychologue", "q_psychiatrie_enfant", "medecin_generaliste"]
# Concordance entre indicateurs de besoin en santé mentale (départements)
CONCORDANCE_BESOINS = ["suicides", "hospit_gestes_auto_infliges", "urgences_gestes_auto_infliges", "pec_troubles_psy",
                       "pec_humeur", "antidepresseurs", "ase_mesures"]
# Croisement des indicateurs entre eux, par département, sans les professionnels (8 octobre 2026). Indicateurs de santé
# mentale, de recours aux soins et de vulnérabilité. Les indicateurs sous ODbL vont dans les fichiers _odbl.
INDICATEURS_CROISES = ["suicides", "hospit_gestes_auto_infliges", "urgences_gestes_auto_infliges", "ald_23", "ald_15",
                       "pec_troubles_psy", "pec_humeur", "antidepresseurs", "ase_mesures", "ase_placements", "caf_aah",
                       "caf_aeeh", "caf_rsa", "taux_pauvrete", "taux_chomage", "part_seuls", "part_monoparentales",
                       "part_sans_diplome", "part_logements_suroccupes", "part_80p_seuls", "part_minima_sociaux",
                       "densite_pop", "part_80p"]
# Régression multiple, indicateurs de besoin expliqués et petit jeu d'indicateurs sociaux peu redondants (densité en log)
REGRESSION_RESULTATS = ["suicides", "hospit_gestes_auto_infliges", "ald_23"]
REGRESSION_EXPLICATIVES = ["densite_pop", "part_80p", "taux_pauvrete", "part_seuls", "part_sans_diplome"]
# Croisements départementaux, mesure d'offre, indicateur croisé, question posée
CROISEMENTS = [
    ("dens_lib:psychiatre", "sae_etp_psychiatres", "hopital_liberal",
     "L'offre hospitalière est-elle plus forte là où les psychiatres libéraux sont moins nombreux ?"),
    ("dens_lib:psychiatre", "sae_lits_psy", "hopital_liberal", ""),
    ("dens_lib:psychiatre", "sae_cmp", "hopital_liberal", ""),
    ("ctx:revenu_median", "depassements_psychiatre", "secteur2_revenu",
     "Dans les territoires aisés, l'offre de psychiatres est-elle plus chère ?"),
    ("dens:psychiatre", "depassements_psychiatre", "secteur2_revenu", ""),
    ("ctx:ase_mesures", "dens:q_psychiatrie_enfant", "enfance",
     "L'offre en psychiatrie de l'enfant suit-elle l'activité de protection de l'enfance ?"),
    ("ctx:ase_mesures", "sae_infanto", "enfance", ""),
    ("ctx:ase_mesures", "dens:pedopsychiatre", "enfance", ""),
    # audit du 4 octobre 2026, 3.3, 3.5 et 3.6 (temps médian par la route de l'INSEE, préfixe route:)
    # la psychiatrie ambulatoire de l'INSEE (D109) est retirée le 28 octobre 2026, elle ignore un CMP sur trois
    # (LIMITES["route_psychiatrie_ambulatoire"])
    ("route:psychiatre_liberal", "suicides", "trajet_suicide",
     "Le taux de suicide des départements est-il lié au temps de route vers un psychiatre libéral, à ruralité égale ?"),
    ("ctx:handicap_places_enfants", "dens_lib:orthophoniste", "reeducation",
     "L'offre libérale de rééducation suit-elle l'offre médico-sociale pour les enfants ?"),
    ("ctx:handicap_places_enfants", "dens_lib:psychomotricien", "reeducation", ""),
    ("ctx:handicap_places_sessad", "dens_lib:orthophoniste", "reeducation", ""),
    ("dens_lib:medecin_generaliste", "ald_sans_medecin_traitant", "medecin_traitant",
     "Les patients sans médecin traitant sont-ils plus nombreux là où les généralistes libéraux sont moins nombreux ?"),
    ("ctx:part_80p", "ald_sans_medecin_traitant", "medecin_traitant", ""),
    # patientèle des libéraux (Assurance Maladie, 10 novembre 2026) : là où ils sont rares, chacun voit-il plus de
    # patients ? Densité libérale du répertoire, patientèle au cabinet principal
    ("dens_lib:medecin_generaliste", "file_active_medecin_generaliste", "charge_liberaux",
     "Là où les libéraux sont moins nombreux, chacun voit-il plus de patients ?"),
    ("dens_lib:psychiatre", "file_active_psychiatre", "charge_liberaux", ""),
    ("dens_lib:infirmier", "file_active_infirmier", "charge_liberaux", ""),
    ("dens_lib:masseur_kinesitherapeute", "file_active_masseur_kinesitherapeute", "charge_liberaux", ""),
    ("dens_lib:chirurgien_dentiste", "file_active_chirurgien_dentiste", "charge_liberaux", ""),
    # lieux de soins, FINESS et ROR réunis (version 2, 12 octobre 2026)
    ("dens_lib:psychiatre", "lieux_lieu_cmp_adultes", "lieux_psy",
     "Les CMP, CATTP et hôpitaux de jour sont-ils plus nombreux là où les psychiatres sont moins nombreux ?"),
    ("dens:psychiatre", "lieux_lieu_cmp_adultes", "lieux_psy", ""),
    ("dens:psychiatre", "lieux_lieu_cattp", "lieux_psy", ""),
    ("dens:psychiatre", "lieux_lieu_hdj_psy_adultes", "lieux_psy", ""),
    ("dens:q_psychiatrie_enfant", "lieux_lieu_cmp_enfants", "lieux_enfants",
     "Les structures de soins pour enfants suivent-elles l'offre de psychiatres pour l'enfant ?"),
    ("dens:q_psychiatrie_enfant", "lieux_lieu_cmpp", "lieux_enfants", ""),
    ("dens:q_psychiatrie_enfant", "lieux_lieu_camsp", "lieux_enfants", ""),
    ("dens:q_psychiatrie_enfant", "lieux_lieu_hdj_psy_enfants", "lieux_enfants", ""),
    ("ctx:ase_mesures", "lieux_lieu_cmp_enfants", "enfance", ""),
    ("ctx:ase_mesures", "lieux_lieu_cmpp", "enfance", ""),
    ("ctx:taux_pauvrete", "dist_lieu_cmp_adultes", "lieux_social",
     "Les habitants des départements modestes sont-ils plus loin des CMP et des CSAPA ?"),
    ("ctx:taux_pauvrete", "dist_lieu_cmp_enfants", "lieux_social", ""),
    ("ctx:taux_pauvrete", "dist_lieu_csapa", "lieux_social", ""),
    # addictologie (21 octobre 2026, demande de tirer des nouvelles structures tout ce qu'elles permettent)
    ("pec_addictions", "lieux_lieu_csapa", "lieux_addicto",
     "Les structures d'addictologie sont-elles plus nombreuses là où plus de personnes sont prises en charge pour une "
     "addiction ?"),
    ("dens:q_addictologie", "lieux_lieu_csapa", "lieux_addicto", ""),
    ("pec_addictions", "lieux_lieu_caarud", "lieux_addicto", ""),
    ("dist_lieu_urgences", "urgences_gestes_auto_infliges", "lieux_urgences",
     "Les départements éloignés des urgences comptent-ils plus ou moins de passages pour geste auto-infligé ?"),
    ("dist_lieu_maternite", "ctx:part_0_14", "lieux_maternite",
     "Les départements où les maternités sont loin ont-ils moins d'enfants ?"),
]

NIVEAUX = ["com", "epci", "dep", "reg"]
NIVEAUX_ANALYSE = ["epci", "dep"]   # niveaux où les croisements statistiques sont calculés
BOOTSTRAP = 500                      # rééchantillonnages pour les intervalles de confiance
# moustaches de l'escalier du niveau de vie d'Explorer (décision du 10 décembre 2026) : pas de dispersion
# sous 10 territoires dans la tranche, ni quand un territoire y réunit plus de la moitié des habitants
MIN_TERRITOIRES_TRANCHE = 10
PART_DOMINANTE = 0.5
GRAINE = 20261003                    # reproductibilité

# ---------------------------------------------------------------- citation et identifiants pérennes
# Les DOI seront attribués par Zenodo au moment de la publication (chantier 8, accord). Tant qu'ils valent
# None, les rapports, les PDF et l'atlas affichent la citation sans DOI.
# nom du site, choisi le 9 octobre 2026 (« ubi cura », là où est le soin, en latin), et sous-titre descriptif
NOM_PROJET = "Ubi Cura"
SOUS_TITRE = "Offre de soins et santé mentale en France, territoire par territoire"
AUTEUR = "Lucas Pithon"
ORCID = "0000-0003-2400-368X"         # identifiant ORCID (9 octobre 2026)
# travaux recensés qui s'appuient sur les données du site : la page « Publications » paraît au pied de page dès le premier
# (décision du 2 décembre 2026, pages sans contenu masquées)
PUBLICATIONS: list = []
CONTACT = "contact@ubicura.fr"      # adresse de contact du site, chez OVHcloud (9 octobre 2026)
CITATION_AUTEUR = "Pithon L."
# DOI généraux (versions 1 publiées le 9 octobre 2026, rapport santé mentale 10.5281/zenodo.23265074, rapport santé 10.5281/zenodo.23265209). DOI réservés sur Zenodo le 9 octobre 2026 (première version, à publier avant la mise en ligne, tutoriel 05). Après la
# première publication, les remplacer par les DOI généraux, qui renvoient toujours à la dernière version.
# Mesure d'audience sans cookie, pour le seul porteur du projet (demande du 23 octobre 2026). GoatCounter,
# logiciel libre (EUPL 1.2), service hébergé dans l'Union européenne (Hetzner, Finlande et Allemagne), aucun cookie,
# aucune adresse IP conservée, totaux par page seulement. Pages vérifiées le 23 octobre 2026,
# https://www.goatcounter.com/help/start, https://www.goatcounter.com/help/privacy, https://www.goatcounter.com/help/countjs-versions
# (count.v5.js du 9 juin 2025, empreinte ci-dessous, ce fichier versionné ne change jamais). Code du compte créé
# (tutoriel 08) ; vide, aucun script n'est ajouté aux pages.
GOATCOUNTER = "ubicura"   # compte créé le 23 octobre 2026, tableau de bord https://ubicura.goatcounter.com
GOATCOUNTER_SCRIPT = "https://gc.zgo.at/count.v5.js"
GOATCOUNTER_INTEGRITE = "sha384-atnOLvQb9t+jTSipvd75X2yginT4PjVbqDdlJAmxMm+wYElFmeR6EmLP5bYeoRVQ"

# Réseaux (feuille de route de la communication, phase 2, décisions du 29 octobre 2026), messages relus et
# publiés d'un clic depuis l'onglet « Réseaux » de la fenêtre du courrier (outils/reseaux.py, tutoriels 10 et 11).
# Bluesky, compte du projet, identifiant @ubicura.fr prouvé par le fichier https://ubicura.fr/.well-known/atproto-did
# qui contient le DID du compte seul (option « No DNS Panel » de l'application, src/screens/Settings/components/
# ChangeHandleDialog.tsx du dépôt bluesky-social/social-app, et https://atproto.com/specs/handle, lus le 29 octobre 2026),
# sans toucher aux enregistrements du domaine. DID donné (tutoriel 11, partie B) ; vide, aucun fichier.
BLUESKY_DID = "did:plc:afctyaab6pcdw2j7iz2wcg7f"   # compte @ubicura.bsky.social créé le 29 octobre 2026, DID lu sur l'API publique de Bluesky (resolveHandle)
# LinkedIn, version de l'interface (en-tête Linkedin-Version, AAAAMM). Chaque version vit au moins un an, 202610 est la
# plus récente d'après https://learn.microsoft.com/en-us/linkedin/marketing/versioning (lue le 29 octobre 2026, fin de
# vie le 15 octobre 2027). À avancer avant cette date.
LINKEDIN_VERSION = "202610"

DOI_DONNEES = "10.5281/zenodo.23264933"   # DOI général des données (première version publiée le 9 octobre 2026, 10.5281/zenodo.23264934)
DOI_RAPPORTS = {"sante-mentale": "10.5281/zenodo.23265073", "sante": "10.5281/zenodo.23265208"}
# dernière version archivée sur Zenodo (date du dossier de résultats). Une version plus récente du site est citée par son
# adresse, avec le DOI général à côté. À mettre à jour à chaque nouvelle version publiée sur Zenodo (tutoriels 05 et 07).
VERSION_ZENODO = "2026-10-09"
# les versions suivantes sont constatées sur Zenodo par outils/zenodo.py (tutoriel 07), qui l'écrit dans donnees/zenodo.json
# Une version dont les brouillons sont prêts, avec leurs DOI réservés pour les trois dépôts, est citée par ces DOI : le
# site se construit une seule fois avant la publication de Zenodo (ordre de publication demandé le 6 novembre
# 2026). publier.ps1 refuse d'envoyer ce site tant que Zenodo n'a pas publié la version (zenodo.py pret-site).
VERSION_RESERVEE = None
if (DONNEES / "zenodo.json").exists():
    import json as _json
    _etat_zenodo = _json.loads((DONNEES / "zenodo.json").read_text(encoding="utf-8"))
    VERSION_ZENODO = _etat_zenodo.get("version_archivee") or VERSION_ZENODO
    _br = _etat_zenodo.get("brouillons") or {}
    if (_etat_zenodo.get("en_preparation") and _etat_zenodo["en_preparation"] >= VERSION_ZENODO
            and all((_br.get(c) or {}).get("doi") for c in ("donnees", "sante-mentale", "sante"))):
        VERSION_RESERVEE = VERSION_ZENODO = _etat_zenodo["en_preparation"]
# titres des dépôts Zenodo, descriptifs et sans le nom du site (décision du 9 octobre 2026), repris par les
# citations
TITRES_DEPOTS = {"donnees": "Offre de soins et santé mentale en France par territoire, données agrégées",
                 "sante-mentale": "L'offre de soins en santé mentale en France, rapport national",
                 "sante": "L'offre de soins en France, rapport national"}
ADRESSE_SITE = "https://ubicura.fr"   # adresse publique du site, en ligne depuis le 10 octobre 2026 (GitHub Pages)
# poids du site publié (pages que publier.ps1 envoie), en mégaoctets : GitHub Pages refuse les sites de plus de 1 Go
# (« Published GitHub Pages sites may be no larger than 1 GB », docs.github.com, page « GitHub Pages limits », lue le
# 29 novembre 2026). Le but est 950 Mo (docs/plan_poids_site_2026-11-29.md). Le plafond part du poids publié le
# 5 décembre 2026 (2 056 Mo), abaissé à 1 800 Mo après les scripts communs, les histogrammes partagés et l'archive servie
# depuis Zenodo (1 753 Mo mesurés le 5 décembre), puis à 1 500 Mo une fois les rapports des versions archivées
# remplacés par un renvoi vers leur DOI (1 479 Mo mesurés le 5 décembre), puis à 1 450 Mo une fois le script des
# fiches servi depuis un fichier commun (1 432 Mo mesurés le 5 décembre), puis à 1 400 Mo une fois retirées les
# versions d'octobre parues sans archive sur Zenodo (1 373 Mo mesurés le 6 décembre), puis à 1 300 Mo une fois les
# contours des cartes des fiches servis par un fichier par niveau (1 262 Mo mesurés le 9 décembre), puis à 740 Mo une
# fois les domaines du dossier complet servis compressés (710 Mo mesurés le 10 décembre), relevé à 755 Mo avec le domaine « Violences et victimes » (751 Mo mesurés le 19 décembre, 17 Mo de plus que la version du 18 décembre, répartis entre les fiches, les pages d'indicateur, l'atlas, Explorer et les données des victimes), et descend après chaque allègement mesuré : une construction plus lourde est refusée
# par outils/controle_decisions.py, donc par publier.ps1.
POIDS_SITE_BUT_MO = 950
POIDS_SITE_PLAFOND_MO = 755
# les sept domaines du dossier complet servis à part, compressés, insérés par la page au chargement (point 7, plan B,
# 10 décembre 2026) ; à False, le dossier s'écrit entier, comme avant
DOMAINES_COMPRESSES = True

# mémoire libre minimale avant une exécution lourde (règles du projet, partie 2), vérifiée par outils/controle_complet.py
# (point 2 de la feuille de route, 6 décembre 2026 : le contrôle tournait parfois sous ce seuil sans le savoir)
MEMOIRE_LIBRE_MIN_GO = 6

# ---------------------------------------------------------------- journal des mises à jour
# Chaque fichier brut porte sa date côté producteur (maj_source dans le .meta.json). Le journal regroupe les fichiers
# par jeu de données, compare avec l'exécution précédente et dit quels jeux ont changé (pipeline/mises_a_jour.py).
# Motif sur le chemin du fichier dans donnees/brut, nom lu par le public, producteur.
SOURCES_SUIVIES = [
    # motif du fichier, nom du jeu, producteur, motif des noms de source (journal et indicateurs), à quoi sert le jeu
    (r"^rpps_", "Répertoire RPPS des professionnels de santé", "Agence du numérique en santé", r"^RPPS",
     "Effectifs et densités de toutes les professions, lieux et modes d'exercice, secteurs d'activité."),
    (r"^finess_", "FINESS, établissements sanitaires et sociaux", "Ministère chargé de la santé", r"^FINESS",
     "Catégorie des établissements où exercent les salariés, périmètre élargi de la santé mentale ; activités de soins "
     "autorisées et exercées par site (urgences, maternités, dialyse, HAD, réadaptation), qui complètent la liste des "
     "structures (finess_activites, depuis le 16 novembre 2026)."),
    (r"^insee_dossier_complet", "Dossier complet, recensement et revenus", "INSEE", r"^INSEE,? dossier",
     "Profil des territoires (âge, revenus, pauvreté, emploi, diplômes, logement), effectif attendu."),
    (r"^insee_estimations", "Estimations annuelles de population", "INSEE", r"^INSEE, estimations",
     "Populations annuelles depuis 2016, dénominateur des densités dans l'évolution de l'offre."),
    (r"^acces_route/", "Temps de trajet par la route vers les équipements", "INSEE", r"^INSEE, temps",
     "Temps de trajet en voiture vers le professionnel ou la structure le plus proche."),
    (r"^ref_", "Découpage administratif (communes, intercommunalités, départements, régions)", "Etalab",
     r"^Référentiel", "Rattachement des communes aux territoires, populations légales, dénominateur des densités."),
    (r"^contours_communes", "Contours des communes, ADMIN EXPRESS", "IGN", r"^Contours",
     "Fonds de carte de l'atlas et des rapports, distances entre communes."),
    (r"^insee_carreaux_", "Données carroyées à 200 m (Filosofi 2019)", "INSEE", r"^INSEE, données carroyées",
     "Point de départ des distances au centre de la population de chaque commune."),
    (r"^apl_", "Accessibilité potentielle localisée (APL)", "DREES", r"^DREES, (accessibilité|APL)",
     "Comparaison avec l'accessibilité calculée ici."),
    (r"^drees_demographie/", "Démographie des professionnels de santé", "DREES", r"^DREES, démographie",
     "Concordance des effectifs et évolution de l'offre depuis 2016."),
    (r"^drees_isd_", "Indicateurs sociaux départementaux", "DREES",
     r"^DREES, (protection|personnes en situation|indicateurs sociaux)",
     "Protection de l'enfance et handicap, par département."),
    (r"^sae/", "Statistique annuelle des établissements de santé, psychiatrie", "DREES", r"^DREES, (SAE|Statistique annuelle)",
     "Psychiatrie à l'hôpital, lits, places, CMP, temps plein et file active, par département."),
    (r"^ameli_pathologies", "Cartographie des pathologies", "Assurance Maladie", r"^Assurance Maladie, (pathologies|cartographie)",
     "Personnes prises en charge pour troubles psychiques et traitements psychotropes, par département."),
    (r"^ameli_secteurs", "Démographie des libéraux par secteur conventionnel", "Assurance Maladie",
     r"^Assurance Maladie, (secteurs|effectifs de libéraux)", "Part des libéraux pouvant pratiquer des dépassements d'honoraires."),
    (r"^ameli_honoraires", "Montants des honoraires des libéraux par territoire", "Assurance Maladie",
     r"^Assurance Maladie, montants des honoraires", "Dépassements d'honoraires réellement facturés par les libéraux de secteur 2."),
    (r"^ameli_patientele", "Patientèle des libéraux par territoire", "Assurance Maladie",
     r"^Assurance Maladie, patientèle", "Patients vus dans l'année par un libéral, en moyenne, dix professions, depuis 2016."),
    (r"^ameli_ald_sans", "Patients en affection longue durée sans médecin traitant", "Assurance Maladie",
     r"^Assurance Maladie, (affection longue durée sans|patients en affection)",
     "Part des patients en affection longue durée sans médecin traitant, par département."),
    (r"^ald_departements", "Affections de longue durée par département", "Assurance Maladie",
     r"^Assurance Maladie, affections de longue", "Personnes en affection de longue durée, 30 affections, par département."),
    (r"^odisse_", "Indicateurs de santé mentale, portail Odissé", "Santé publique France", r"^Santé publique France",
     "Suicides, gestes auto-infligés, indicateurs du Baromètre de Santé publique France."),
    (r"^caf_", "Allocataires de l'AAH, de l'AEEH et du RSA", "CAF", r"^CAF",
     "Allocations liées au handicap et au revenu de solidarité active, par intercommunalité et département."),
    (r"^ssmsi/", "Bases de la délinquance enregistrée par la police et la gendarmerie", "SSMSI", r"^SSMSI",
     "Victimes de violences physiques intrafamiliales, hors cadre familial et sexuelles, par région et département "
     "depuis 2016, et par intercommunalité estimée d'après la base communale."),
    (r"^dila_aide_victimes", "Annuaire de l'administration, lieux d'aide aux victimes", "DILA", r"^DILA",
     "Bureaux d'aide aux victimes, CIDFF et associations d'aide aux victimes, distance des habitants au plus proche."),
    (r"^has/(?!has_essms)", "Certification des établissements de santé, sites rattachés", "Haute Autorité de santé",
     r"^HAS, certification", "Confirmation des structures inscrites dans FINESS par les sites que chaque établissement "
     "déclare à sa certification."),
    (r"^has/has_essms", "Évaluation des établissements et services sociaux et médico-sociaux", "Haute Autorité de santé",
     r"^HAS, évaluation", "Confirmation des CMPP, CAMSP, CSAPA et CAARUD évalués sous la catégorie de leur type."),
    (r"^sirene/", "Répertoire Sirene des établissements", "INSEE", r"^INSEE, répertoire Sirene",
     "Confirmation des CMP et des autres structures de santé mentale par l'enseigne des établissements de leur "
     "gestionnaire, et leur adresse."),
    (r"^ror/", "Offres de santé, Répertoire opérationnel des ressources (ROR)", "Agence du numérique en santé",
     r"^ANS, offres de santé",
     "Structures de soins (CMP, CATTP, hôpitaux de jour, CMPP, CAMSP, urgences, maternités, établissements médico-sociaux...), "
     "réunies à FINESS sans double compte, distances aux structures les plus proches."),
]
# Professions dont l'effectif national figure dans le journal quand il change
JOURNAL_PROFESSIONS = ["psychologue", "psychiatre", "pedopsychiatre", "medecin_generaliste", "infirmier",
                       "masseur_kinesitherapeute", "orthophoniste", "psychomotricien", "sage_femme", "pediatre"]
# Ligne de message de commit reprise dans le journal comme évolution du site (« Journal: texte pour le lecteur »)
JOURNAL_MOTIF_COMMIT = r"^Journal\s*:\s*(.+)$"
