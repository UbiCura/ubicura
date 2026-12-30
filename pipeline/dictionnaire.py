"""Dictionnaire des colonnes. Décrit chaque fichier CSV produit et chacune de ses colonnes, à partir
des fichiers réellement écrits. Une colonne sans description est signalée comme telle, ce qui
permet de repérer un oubli quand le programme évolue."""
from __future__ import annotations

import re
from pathlib import Path

from . import config, lieux_profil
from .trajets import mention_ign

NIVEAUX = {"com": "commune", "epci": "intercommunalité", "dep": "département", "reg": "région"}
MODES = {"all": "tous modes d'exercice", "lib": "exercice libéral", "sal": "exercice salarié"}

# (motif sur le nom de fichier, description du fichier)
FICHIERS = [
    (r"^liste_indicateurs\.csv$", lambda m: "Liste des indicateurs du site, une ligne par indicateur qui a sa page, tirée "
     "du catalogue des indicateurs (page « Étendue des données »). Séparateur point-virgule, UTF-8 avec BOM."),
    (r"^sensibilite_confirmation\.csv$", lambda m: "Résultats clés sur les structures de soins recalculés avec les seules "
     "structures confirmées par une source indépendante de FINESS et du ROR (sources de l'établissement, autre source "
     "publique, certification de la HAS, Sirene), pour dire si la conclusion tient sans les structures non confirmées."),
    (r"^double_eloignement\.csv$", lambda m: "Part des habitants qui vivent dans une intercommunalité sans professionnel "
     "déclaré du champ et à plus de 20 km à vol d'oiseau d'une structure du même champ, France, régions et départements."),
    (r"^charge_cmp_sae\.csv$", lambda m: "File active ambulatoire (patients suivis seulement en ambulatoire dans "
     "l'année, sans prise en charge à temps complet ni à temps partiel) et psychiatres salariés en temps plein rapportés "
     "aux CMP déclarés à la statistique annuelle des établissements de santé (SAE), par discipline, sur les seuls "
     "établissements qui déclarent à la fois des CMP et cette file active. "
     "Département où l'établissement exerce son activité, d'après la SAE. La file active ambulatoire compte aussi les patients vus hors CMP "
     "(CATTP, consultations, liaison)."),
    (r"^rpps_equipes_structures\.csv$", lambda m: "Équipes des structures de psychiatrie dans le répertoire RPPS, par "
     "type de structure, en France et par département : structures où le répertoire permet la mesure (numéro FINESS "
     "propre, seule sous ce numéro dans sa commune) et, parmi elles, celles qui ont au moins un psychiatre, un "
     "psychologue ou un infirmier déclaré à leur adresse. Même extraction du répertoire que lieux_soins.csv. Beaucoup "
     "d'infirmiers salariés ne sont pas encore inscrits au RPPS : leur colonne est sous-estimée."),
    (r"^rpps_equipes_etablissements\.csv$", lambda m: "Psychiatres salariés que le répertoire RPPS rattache à chaque "
     "établissement gestionnaire (entité juridique actuelle de FINESS), par le numéro de ses sites, face aux "
     "psychiatres salariés en temps plein qu'il déclare à la SAE (hors internes, activité de psychiatrie seule, "
     "milieu pénitentiaire compris). Une ligne France, puis une ligne par établissement. Les deux sources n'ont pas "
     "la même date, et le répertoire compte aussi les psychiatres qui exercent dans un autre service."),
    (r"^zones_eloignement\.csv$", lambda m: "Zones où l'éloignement des habitants à une structure de soins se concentre, "
     "Moran local des distances médianes par intercommunalité, avec correction de Benjamini-Hochberg."),
    (r"^lieux_soins\.csv$", lambda m: "Structures de soins réunies de FINESS et du Répertoire opérationnel des ressources (ROR), "
                                       "sans double compte. Une ligne par structure et par type, avec son emplacement, sa "
                                       "provenance et les professionnels déclarés sous son numéro FINESS quand elle est "
                                       "seule à le porter dans sa commune."),
    (r"^declares_etablissements\.csv$", lambda m: "Professionnels déclarés au répertoire dans un établissement dont plusieurs "
                                                   "structures de la même commune partagent le numéro FINESS, une ligne par "
                                                   "établissement. Cet effectif n'est attribué à aucune de ces structures."),
    (r"^lieux_soins_(epci|dep|reg)\.csv$", lambda m: f"Nombre de structures de soins de chaque type par {NIVEAUX[m.group(1)]}, "
                                                    "et pour 100 000 personnes de leur public (enfants, personnes âgées) "
                                                    "ou pour 100 000 habitants, mêmes taux que le site, non publiés là "
                                                    "où les bases inscrivent moins de la moitié des structures de la SAE."),
    (r"^temps_route_communes\.csv$", lambda m: "Temps de route en voiture des habitants de chaque commune vers la "
                                                "structure la plus proche de chaque type, à l'échelle du distancier de "
                                                "l'INSEE, et avec le moteur prudent de la Géoplateforme de l'IGN. " + mention_ign() + "."),
    (r"^menages_sans_voiture_temps_route\.csv$", lambda m: "Ménages sans voiture selon le temps de route médian de la "
                                                          "commune jusqu'à la structure la plus proche, par type de "
                                                          "structure et tranche de temps : communes rapprochées des temps "
                                                          "de route, ménages (résidences principales) et ménages sans "
                                                          "voiture du recensement de 2023 (INSEE, dossier complet), part "
                                                          "des 80 ans et plus. " + mention_ign() + "."),
    (r"^gestes_jeunes_france\.csv$", lambda m: "Personnes hospitalisées au moins une fois dans l'année en hôpital "
                                               "général pour un geste auto-infligé, France, par année depuis 2012 et par "
                                               "classe d'âge, filles et garçons réunis, et taux pour 100 000 habitants du "
                                               "même âge (DREES)."),
    (r"^gestes_jeunes_departements\.csv$", lambda m: "Moins de 18 ans hospitalisés en hôpital général pour un geste "
                                                     "auto-infligé, par département, en 2019 et la dernière année, taux "
                                                     "brut pour 100 000 moins de 18 ans, évolution et lecture au regard du "
                                                     "hasard (Santé publique France, Odissé). Un effectif qui peut être "
                                                     "inférieur à 5 est laissé vide, avec son taux ; un effectif en ,5 "
                                                     "contient l'effectif masqué d'un sexe, de 1 à 4."),
    (r"^gestes_jeunes_distances\.csv$", lambda m: "Corrélations de rang entre départements du taux de moins de 18 ans "
                                                  "hospitalisés et des distances médianes aux lieux de soins pour enfants, "
                                                  "brutes et à densité de population égale, avec la règle de lien du site."),
    # victimes enregistrées et lieux d'aide aux victimes (lot SSMSI, maquette validée le 18 décembre 2026)
    (r"^victimes_enregistrees\.csv$", lambda m: "Victimes de violences physiques intrafamiliales, hors cadre familial et "
     "sexuelles enregistrées par la police et la gendarmerie (SSMSI), par région et département depuis 2016, pour la "
     "France en somme des départements, et part des violences intrafamiliales parmi les violences physiques ; par "
     "intercommunalité pour la dernière année, estimées : aux communes que le SSMSI ne diffuse pas, la moyenne publiée "
     "des communes non diffusées de leur département. La valeur d'une intercommunalité n'est donnée que si la part "
     "estimée ne dépasse pas le seuil de la méthode ; aucune valeur communale n'est publiée. Faits enregistrés, pas violences "
     "subies, comptés au lieu des faits."),
    (r"^lieux_aide_victimes\.csv$", lambda m: "Lieux d'aide aux victimes recensés par l'annuaire de l'administration "
     "(DILA) : bureaux d'aide aux victimes des tribunaux judiciaires, lieux de CIDFF et associations d'aide aux victimes, "
     "placés dans leur commune, sans doublon. L'annuaire recense mal les associations et ignore les permanences."),
    (r"^distances_aide_victimes\.csv$", lambda m: "Distance à vol d'oiseau des habitants au lieu d'aide aux victimes "
     "recensé le plus proche, depuis le centre de population de leur commune jusqu'à la commune du lieu, par "
     "intercommunalité, département, région et pour la France."),
    (r"^temps_route_territoires\.csv$", lambda m: "Temps de route en voiture des habitants vers la structure la plus "
                                                   "proche de chaque type, par intercommunalité, département, région et "
                                                   "pour la France, aux deux échelles. " + mention_ign() + "."),
    (r"^distances_lieux_(epci|dep|reg|france)\.csv$",
     lambda m: "Distance à vol d'oiseau des habitants à la structure de soins la plus proche de chaque type, "
               + (f"par {NIVEAUX[m.group(1)]}." if m.group(1) in NIVEAUX else "France entière.")),
    (r"^distances_lieux_classes_densite\.csv$", lambda m: "Distance des habitants à la structure de soins la plus proche selon "
                                                            "le type de territoire (classes de densité des "
                                                            "intercommunalités), avec le test de l'écart entre classes."),
    (r"^concentration_distance_lieux\.csv$", lambda m: "Indice de concentration de la distance aux structures de soins selon "
                                                         "le niveau de vie des intercommunalités, avec sa fourchette."),
    (r"^concordance_cmp_sae\.csv$", lambda m: "CMP recensés par FINESS et le ROR confrontés aux CMP que les "
                                               "établissements déclarent à la SAE de la DREES, par département et région."),
    (r"^exercice_structures\.csv$", lambda m: "Professionnels qui déclarent exercer dans une structure de santé "
                                                "mentale enregistrée sous son propre numéro FINESS (CMP, CATTP, CMPP, "
                                                "CAMSP, CSAPA, CAARUD), par type, en France, par région et par "
                                                "département, en personnes distinctes."),
    (r"^concordance_cattp_sae\.csv$", lambda m: "CATTP recensés par FINESS et le ROR confrontés aux CATTP que les "
                                                 "établissements déclarent à la SAE de la DREES, par département et "
                                                 "région."),
    (r"^sirene_sans_correspondant\.csv$", lambda m: "Établissements actifs du répertoire Sirene, sous une enseigne "
                                                     "de CMP ou d'une autre structure de santé mentale (CATTP, hôpital "
                                                     "de jour, CMPP, CAMSP, CSAPA, CAARUD), sans structure "
                                                     "correspondante dans FINESS ou le ROR, à vérifier."),
    (r"^verdicts_sans_structure\.csv$", lambda m: "Verdicts de la vérification à la main qui ne retrouvent plus leur structure "
     "(clé changée par une mise à jour des bases ou structure déjà réunie à une autre), à revoir."),
    (r"^etablissements_verifies\.csv$", lambda m: "Établissements dont les structures ont été reprises une à une sur "
                                                    "leurs propres sources (liste vérifiée)."),
    (r"^structures_non_retenues\.csv$", lambda m: "Inscriptions de FINESS ou du ROR laissées de côté, chacune avec "
                                                  "sa raison (doublon, fermée, autre type, absente d'une liste "
                                                  "complète et actuelle de l'établissement)."),
    (r"^structures_gardees_a_verifier\.csv$", lambda m: "Inscriptions de FINESS ou du ROR absentes de la liste "
                                                        "vérifiée de leur établissement, gardées en attendant une "
                                                        "vérification à la main (confirmées par la certification HAS "
                                                        "ou Sirene, ou sans raison écrite de les laisser de côté). "
                                                        "La colonne devenir dit ce qui en est finalement compté."),
    (r"^concordance_cmp_etablissements\.csv$", lambda m: "CMP et CATTP confrontés hôpital par hôpital (entité juridique) "
                                                         "aux déclarations de la SAE, pour repérer les établissements à "
                                                         "vérifier."),
    (r"^relecture_structures\.csv$", lambda m: "Relecture de FINESS et du ROR, chaque correction apportée avec le nombre "
                                                 "de structures concernées."),
    (r"^cmp_par_public\.csv$", lambda m: "Centres médico-psychologiques par public, pour adultes, pour enfants et "
                                          "adolescents, accueillant les deux, au public non précisé, par territoire."),
    (r"^typologie_lieux\.csv$", lambda m: "Structures de soins et distances décrites dans chaque groupe de la typologie, à "
                                           "titre descriptif (ils ne servent pas à former les groupes)."),
    (r"^escalier_distance_lieux\.csv$", lambda m: "Distance des habitants à la structure de soins la plus proche selon le niveau "
                                                    "de vie de leur intercommunalité, par dixième de la population."),
    (r"^distances_lieux_communes\.csv$", lambda m: "Distance à vol d'oiseau du centre de chaque commune à la structure de soins la "
                                                     "plus proche de chaque type recensé presque partout."),
    (r"^concordance_finess_ror\.csv$", lambda m: "Provenance des structures de soins par département et par type, dans les "
                                                  "deux bases, dans FINESS seul ou dans le ROR seul."),
    (r"^lieux_couverture\.csv$", lambda m: "Part des départements où chaque type de lieu est recensé. Sous 90 %, le type "
                                            "est listé mais pas comparé entre territoires."),
    (r"^lieux_references\.csv$", lambda m: "Nombre de lieux rapproché des chiffres publiés par la DREES."),
    (r"^effectifs_(com|epci|dep|reg)_(all|lib|sal)\.csv$",
     lambda m: f"Effectifs et densités par {NIVEAUX[m.group(1)]}, {MODES[m.group(2)]}. Une ligne par territoire, "
               "une paire de colonnes par profession."),
    (r"^effectifs_france\.csv$", lambda m: "Effectifs nationaux par profession et mode d'exercice, en personnes "
                                           "distinctes, activités sans lieu d'exercice comprises."),
    (r"^professions\.csv$", lambda m: "Liste des professions, qualifications et comptages du périmètre élargi."),
    (r"^secteurs\.csv$", lambda m: "Effectifs par secteur d'activité déclaré au RPPS, France et départements."),
    (r"^secteurs_psychiatrie\.csv$", lambda m: "Sectorisation psychiatrique d'après les arrêtés des agences régionales de "
     "santé reçus (Hauts-de-France, arrêté du 26 décembre 2023), une ligne par commune, type de secteur et secteur, avec "
     "l'établissement responsable. Documents administratifs communiqués, réutilisables sans altération avec leur source et "
     "leur date (code des relations entre le public et l'administration, articles L321-1 et L322-1). Les autres régions "
     "n'y figurent pas, leur arrêté n'étant pas encore reçu."),
    (r"^categories_etablissements\.csv$", lambda m: "Effectifs salariés par catégorie d'établissement FINESS, "
                                                    "France et départements."),
    (r"^structures_principales\.csv$", lambda m: "Principales structures d'exercice salarié par profession, "
                                                 "France et départements (raisons sociales d'établissements ; une "
                                                 "société d'exercice, un cabinet, une officine au nom d'une personne "
                                                 "ou une structure qui porte le nom d'un professionnel du "
                                                 "département n'est pas nommé)."),
    (r"^controle_appariement_finess\.csv$", lambda m: "Contrôle de l'appariement entre le RPPS et FINESS."),
    (r"^contexte_(com|epci|dep|reg)\.csv$", lambda m: f"Indicateurs de contexte INSEE par {NIVEAUX[m.group(1)]}."),
    (r"^inegalites\.csv$", lambda m: "Indicateurs d'inégalité de répartition par profession, niveau et mode."),
    (r"^lorenz\.csv$", lambda m: "Points des courbes de Lorenz (21 points par profession et niveau)."),
    (r"^correlations_contexte\.csv$", lambda m: "Corrélations entre densité de chaque profession et indicateurs "
                                                "de contexte."),
    (r"^correlations_professions_(epci|dep)\.csv$",
     lambda m: f"Matrice des corrélations de rang entre densités de professions, par {NIVEAUX[m.group(1)]}."),
    (r"^classes_densite\.csv$", lambda m: "Densités de professionnels par classe de densité de population."),
    (r"^tests_classes_densite\.csv$", lambda m: "Tests de différence entre classes de densité de population."),
    (r"^modeles_coefficients\.csv$", lambda m: "Coefficients des régressions de Poisson (effectif attendu)."),
    (r"^modeles_qualite\.csv$", lambda m: "Qualité d'ajustement des régressions de Poisson."),
    (r"^ecarts_attendu\.csv$", lambda m: "Effectif observé et attendu par intercommunalité et profession."),
    (r"^typologie_affectation\.csv$", lambda m: "Groupe de chaque intercommunalité dans les trois typologies (santé "
                                                 "mentale, santé, ensemble) et sa position sur les deux premiers axes "
                                                 "de l'analyse en composantes principales."),
    (r"^typologie_profils\.csv$", lambda m: "Profil de chaque groupe de la typologie (indice 100 = France)."),
    (r"^typologie_qualite\.csv$", lambda m: "Qualité de chaque typologie, nombre de groupes, silhouette et part des "
                                             "différences entre intercommunalités résumée par les groupes et les axes."),
    (r"^acp_inertie\.csv$", lambda m: "Valeur propre et part des différences entre intercommunalités résumée par chaque "
                                       "axe de l'analyse en composantes principales."),
    (r"^acp_charges\.csv$", lambda m: "Corrélation de chaque profession avec les premiers axes de l'analyse en "
                                       "composantes principales."),
    (r"^spatial\.csv$", lambda m: "Indices de Moran (ressemblance entre territoires voisins)."),
    (r"^tension\.csv$", lambda m: "Offres d'emploi France Travail rapportées aux professionnels."),
    (r"^diplomes_psychologues\.csv$", lambda m: "Diplômes déclarés par les psychologues."),
    (r"^concentration_revenu\.csv$", lambda m: "Indice de concentration des professionnels selon le niveau de vie "
                                               "des territoires, avec intervalle de confiance."),
    (r"^escalier_social\.csv$", lambda m: "Densité de professionnels par dixième de la population, territoires "
                                          "classés par niveau de vie croissant."),
    (r"^entonnoir\.csv$", lambda m: "Position de chaque territoire dans le diagramme en entonnoir."),
    (r"^entonnoir_resume\.csv$", lambda m: "Part des territoires et des habitants hors des limites de l'entonnoir."),
    (r"^entonnoir_limites\.csv$", lambda m: "Limites de l'entonnoir selon la population (pour tracer le graphique)."),
    (r"^public_cible\.csv$", lambda m: "Densité de certaines professions rapportée à leur public (moins de 15 ans, "
                                       "65 ans et plus), comparée à la densité par habitant."),
    (r"^public_cible_territoires\.csv$", lambda m: "Densité rapportée au public concerné, par territoire."),
    (r"^combinaisons\.csv$", lambda m: "Combinaisons de présence du médecin généraliste, du psychologue et du "
                                       "psychiatre, par commune et par intercommunalité."),
    (r"^composition_sante_mentale\.csv$", lambda m: "Psychologues et psychiatres par territoire, et nombre de "
                                                    "psychologues pour un psychiatre."),
    (r"^decomposition_theil\.csv$", lambda m: "Décomposition de l'indice de Theil entre et dans les départements, "
                                              "et entre et dans les classes de densité."),
    (r"^substitution\.csv$", lambda m: "Corrélations entre densités de paires de professions, brutes et à densité "
                                       "de population égale."),
    (r"^robustesse_gini\.csv$", lambda m: "Indice de Gini avec intervalle de confiance, et selon l'échelle "
                                          "géographique."),
    (r"^variance_niveaux\.csv$", lambda m: "Part de la variation de densité entre intercommunalités due aux "
                                           "départements."),
    (r"^moran_residus\.csv$", lambda m: "Indice de Moran des écarts à l'attendu des régressions de Poisson."),
    (r"^outre_mer\.csv$", lambda m: "Densités des départements d'outre-mer comparées à l'Hexagone."),
    (r"^accessibilite\.csv$", lambda m: "Distance au professionnel le plus proche, résumée par profession (part des "
                                        "habitants à plus de 5, 10, 20 et 30 km)."),
    (r"^accessibilite_communes\.csv$", lambda m: "Distance au professionnel le plus proche et accessibilité potentielle "
                                                 "à deux étapes, par commune."),
    (r"^accessibilite_epci\.csv$", lambda m: "Distance moyenne et accessibilité moyenne des habitants, par "
                                             "intercommunalité."),
    (r"^ombre_urbaine\.csv$", lambda m: "Intercommunalités peu dotées, distinguées selon leur accessibilité (ombre "
                                        "d'un pôle voisin ou désert)."),
    (r"^lisa\.csv$", lambda m: "Zones de désert et de concentration (indice de Moran local) par intercommunalité."),
    (r"^porte_offre\.csv$", lambda m: "Répartition des professionnels par grand secteur d'exercice selon la densité "
                                      "de population."),
    (r"^secteurs_conventionnels\.csv$", lambda m: "Libéraux par secteur conventionnel (secteur 1, secteur 2 avec ou "
                                                  "sans Optam, non conventionnés), par spécialité, en France, par "
                                                  "région et par département (Assurance Maladie)."),
    (r"^honoraires\.csv$", lambda m: "Honoraires des libéraux et dépassements réellement facturés, par spécialité, en "
                                     "France, par région et par département (Assurance Maladie, dernière année)."),
    (r"^age_professionnels\.csv$", lambda m: "Part des professionnels de 60 ans et plus, par profession, en France et "
                                             "par département, première et dernière année des séries de la DREES. Dans un département de moins de 10 "
                                             "professionnels, la part des 60 ans et plus est laissée vide."),
    (r"^psychiatrie_hopital\.csv$", lambda m: "Psychiatrie à l'hôpital d'après la SAE de la DREES (lits, places, CMP, "
                                              "temps plein de psychiatres et psychologues, file active), par "
                                              "département, région et pour la France."),
    (r"^activites_particulieres\.csv$", lambda m: "Professionnels qui déclarent des activités sans soins à la "
                                                  "population (retirées des densités) ou pour un public particulier "
                                                  "(gardées), en France."),
    (r"^activites_particulieres_(\w+)\.csv$", lambda m: "Professionnels qui déclarent des activités sans soins "
                                                        "à la population (retirées des densités) ou pour un public "
                                                        f"particulier (gardées), par {NIVEAUX.get(m.group(1), m.group(1))}."),
    (r"^exercice_multisites\.csv$", lambda m: "Part des professionnels qui exercent dans plusieurs communes ou "
                                              "intercommunalités."),
    (r"^liens_entre_intercommunalites\.csv$", lambda m: "Nombre de professionnels exerçant à la fois dans deux "
                                                        "intercommunalités (au moins 3)."),
    (r"^feminisation\.csv$", lambda m: "Part de femmes (civilité déclarée) par profession, en France et par "
                                       "département."),
    (r"^concordance_besoins\.csv$", lambda m: "Corrélation de rang entre deux indicateurs d'état de santé ou de recours "
                                               "aux soins en santé mentale, entre départements. Montre si ces "
                                               "indicateurs classent les départements dans le même ordre."),
    (r"^croisements\.csv$", lambda m: "Croisements départementaux entre une mesure de l'offre et un indicateur du "
                                       "profil des habitants ou de santé mentale, corrélation de rang brute et à densité "
                                       "de population égale, avec intervalles de confiance par bootstrap."),
    (r"^loi_inverse\.csv$", lambda m: "Indice de concentration des professionnels entre départements classés de la "
                                       "valeur la plus faible à la plus forte d'un indicateur de santé mentale (suicides, "
                                       "hospitalisations pour geste auto-infligé, personnes prises en charge). "
                                       "Négatif, "
                                       "l'offre est plus présente là où l'indicateur est faible."),
    (r"^sensibilite_accessibilite\.csv$", lambda m: "Sensibilité de l'accessibilité à deux étapes à la portée retenue, "
                                                     "comparée au calcul de référence à 20 km."),
    (r"^croisements_indicateurs\.csv$", lambda m: "Corrélation de rang entre chaque paire d'indicateurs de santé mentale, "
                                                   "de recours aux soins et de vulnérabilité, par département, avec "
                                                   "intervalle de confiance, correction de Benjamini-Hochberg et valeur "
                                                   "sans l'Île-de-France."),
    (r"^regressions_indicateurs\.csv$", lambda m: "Régression linéaire multiple de quelques indicateurs de santé mentale "
                                                   "sur des indicateurs sociaux, départements de l'Hexagone, avec et sans "
                                                   "l'Île-de-France, coefficients standardisés."),
    (r"^ald_departements\.csv$", lambda m: "Personnes en affection de longue durée (ALD) par département, pour les "
                                            "30 affections de la liste, d'après l'Assurance Maladie (régime général, "
                                            "Licence Ouverte). Effectifs arrondis à la dizaine et taux standardisés "
                                            "sur l'âge. Une ALD mesure une maladie reconnue, pas toutes les personnes "
                                            "malades."),
    (r"^allocataires_caf\.csv$", lambda m: "Bénéficiaires de l'AAH et de l'AEEH, et population couverte par le RSA, "
                                            "d'après la CAF (décembre), par intercommunalité, département et région, "
                                            "avec l'effectif, la population du territoire et la valeur rapportée. Les "
                                            "allocataires du régime agricole (MSA) ne sont pas comptés."),
    (r"^evolution_offre\.csv$", lambda m: "Effectif et densité de chaque année, par profession, pour la France, les "
                                           "régions et les départements, d'après les séries de démographie de la DREES "
                                           "(un professionnel compté une fois, dans le département de son activité "
                                           "principale) et les estimations de population de l'INSEE au 1er janvier."),
    (r"^evolution_explorer\.csv$", lambda m: "Effectif et population de chaque année depuis 2016, par département, pour "
                                              "toutes les séries de démographie de la DREES (colonne source, RPPS, ADELI "
                                              "jusqu'en 2024, SNDS pour les infirmiers libéraux, base Tous salariés pour "
                                              "les infirmiers salariés), données des trajectoires de la page Explorer."),
    (r"^evolution_offre_resume\.csv$", lambda m: "Évolution de la densité entre la première et la dernière année de "
                                                  "la période, par profession et territoire."),
    (r"^sensibilite_ile_de_france\.csv$", lambda m: "Corrélation de rang entre l'offre de soins en santé mentale "
                                                     "et les indicateurs de santé mentale, avec tous les départements et "
                                                     "sans ceux d'Île-de-France, où les suicides sont nettement sous-déclarés."),
    (r"^quadrants\.csv$", lambda m: "Position de chaque département selon sa densité de professionnels et un "
                                    "indicateur de santé mentale, chacun comparé à sa médiane."),
    (r"^temps_acces_communes\.csv$", lambda m: "Temps de trajet médian en voiture des habitants de chaque commune "
                                              "jusqu'à la structure de psychiatrie ambulatoire (CMP) et au service "
                                              "d'urgences les plus proches, données des cartes des rapports "
                                              "départementaux (INSEE, distancier, Licence Ouverte)."),
    (r"^temps_acces\.csv$", lambda m: "Temps de trajet en voiture vers l'équipement ou le professionnel libéral le "
                                      "plus proche (INSEE), par France, région, département et intercommunalité."),
    (r"^comparaison_route\.csv$", lambda m: "Ressemblance, commune par commune, entre la distance à vol d'oiseau "
                                            "calculée ici et le temps de trajet de l'INSEE."),
    (r"^offre_besoin_lisa\.csv$", lambda m: "Moran local bivarié par département, indicateur de santé mentale du "
                                             "département et densité moyenne de ses voisins, pour les principales professions de "
                                             "santé mentale, 999 permutations, correction de Benjamini-Hochberg."),
    (r"^gwr_coefficients\.csv$", lambda m: "Régression géographiquement pondérée, coefficients locaux par "
                                            "intercommunalité de l'Hexagone (psychologues, psychiatres, généralistes)."),
    (r"^gwr_resume\.csv$", lambda m: "Régression géographiquement pondérée, résumé par profession (voisines, AICc, "
                                      "répartition des coefficients locaux, test de variation spatiale)."),
    (r"^parcours_activites\.csv$", lambda m: "Du répertoire aux densités. Pour chaque profession, personnes inscrites "
                                               "(quand la profession correspond à un libellé du RPPS), personnes avec une "
                                               "activité déclarée, sans lieu d'exercice, avec un lieu, n'exerçant qu'en "
                                               "téléconsultation ou sans soins à la population, et comptées dans les "
                                               "densités des territoires."),
    # fiches de profession, partie « Selon la source, l'année et le mode d'exercice » (17 décembre 2026)
    (r"^series_drees_professions\.csv$", lambda m: "Séries nationales de la DREES (démographie des professionnels de "
     "santé), de la première à la dernière année publiée, par série et par mode d'exercice, « Ensemble » compris. "
     "Chaque personne est rangée dans un seul mode, et les modes s'additionnent à l'ensemble. Le champ de chaque série "
     "est celui de la DREES (ADELI : actifs de moins de 62 ans ; RPPS : actifs inscrits à l'ordre)."),
    (r"^combinaisons_modes\.csv$", lambda m: "Personnes par combinaison des modes d'exercice déclarés au RPPS dans "
     "toutes leurs activités en métropole et dans les DROM, par profession. Les combinaisons d'une profession "
     "s'additionnent à son effectif national (effectifs_france.csv)."),
    (r"^parcours_etapes\.csv$", lambda m: "Du répertoire aux densités, une ligne par profession et par étape, dans "
     "l'ordre des figures du site : inscrits (quand la profession a un libellé propre au RPPS), avec une activité, "
     "en métropole ou dans les DROM (l'effectif national), avec une activité dans une commune, comptés dans les "
     "densités. Chaque ligne dit combien de personnes sont écartées à cette étape, et pourquoi."),
    (r"^part_liberale_dep\.csv$", lambda m: "Part des professionnels de chaque département qui y déclarent au moins "
     "une activité libérale, par profession. Une personne qui exerce dans deux départements compte dans chacun. Pas "
     f"de part sous {config.PART_LIBERAL_EFFECTIF_MIN} professionnels dans le département."),
    (r"^references_publiees\.csv$", lambda m: "Chiffres publiés par d'autres (rapports, organisations de la "
     "profession), rapprochés des comptes du site sur les fiches de profession. Une ligne par repère, avec sa valeur "
     "relue sur le document, son champ, sa source, sa page, son adresse et sa date de lecture. Ces chiffres n'ont pas "
     "le même champ que ceux du site et ne s'additionnent jamais à eux."),
    (r"^inscrits_sans_activite\.csv$", lambda m: "Personnes inscrites au RPPS (hors étudiants) et personnes ayant au "
                                                 "moins une activité déclarée, par profession. Sans activité déclarée ne "
                                                 "veut pas dire sans exercice, le fichier ne dit rien de ces inscrits."),
    (r"^concordance_effectifs\.csv$", lambda m: "Effectifs nationaux rapprochés des séries publiées par la DREES "
                                                "(démographie des professionnels de santé), avec le champ de chaque source "
                                                "et l'explication de l'écart."),
    (r"^concordance_effectifs_dep\.csv$", lambda m: "Effectifs par département rapprochés de ceux de la DREES, "
                                                    "ressemblance du classement et rapport entre les deux effectifs."),
    (r"^comparaison_apl\.csv$", lambda m: "Ressemblance entre l'accessibilité calculée ici et "
                                          "l'accessibilité potentielle localisée (APL) de la DREES."),
    (r"^sante_mentale_sante_publique_france\.csv$",
     lambda m: "Indicateurs de Santé publique France (portail Odissé), décès par suicide, gestes auto-infligés, "
               "Baromètre de Santé publique France, par département ou par région selon l'indicateur."),
    (r"^sante_mentale_assurance_maladie\.csv$",
     lambda m: "Personnes prises en charge pour troubles psychiques ou sous psychotropes, par département et région "
               "(Assurance Maladie, cartographie des pathologies). Mesure le recours aux soins, pas le besoin."),
]

# Thème de chaque fichier sur la page « Fichiers à télécharger » (structure du site validée le 26 novembre 2026,
# planche_7_telecharger) : (thème, ce qu'il réunit, motif sur le nom du fichier). Un fichier ajouté prend place de
# lui-même ; la règle se lit dans cet ordre : les références, puis les contrôles (hors fichiers _odbl), puis les thèmes
# ci-dessous, le premier dont le motif convient ; les analyses réunissent le reste.
THEME_REFERENCES = ("Références", "libellés, liste des indicateurs, professions, chiffres publiés",
                    r"^(libelles|liste_indicateurs|professions|references_publiees)\.")
THEME_CONTROLES = ("Contrôles, concordances et sensibilité", "ce qui vérifie les chiffres publiés",
                   r"^(concordance|controle|sensibilite|robustesse|relecture|verdicts|sirene_sans|structures_non_retenues|"
                   r"structures_gardees|etablissements_verifies|comparaison_|declares_|rpps_equipes|charge_cmp|inscrits_sans|"
                   r"lieux_couverture|lieux_references|outre_mer|tests_)")
THEMES_FICHIERS = [
    ("Professionnels", "effectifs, densités, âge, modes et lieux d’exercice, évolution",
     r"^(effectifs|professions|age_prof|feminisation|activites_part|exercice|parcours|diplomes|secteurs\.|evolution|"
     r"composition|porte_offre|series_drees|combinaisons_modes|part_liberale)"),
    ("Structures de soins", "lieux où les patients sont reçus, catégories, public, psychiatrie à l’hôpital",
     r"^(lieux_soins|structures_princ|categories|cmp_par|public_cible|psychiatrie_hopital|typologie_lieux|secteurs_psy)"),
    ("Distances et temps d’accès", "distance à vol d’oiseau, temps par la route, accessibilité",
     r"^(distances|temps_|accessibilite|double_elo|zones_elo|concentration_distance|escalier_distance|ombre|"
     r"menages_sans_voiture)"),
    ("Profil des habitants", "population, revenus, santé, allocations",
     r"^(contexte_(com|dep|epci|reg)\.|allocataires|ald_|population_conc|sante_mentale_sante|classes_densite|"
     r"gestes_jeunes|victimes_enregistrees|lieux_aide_victimes)"),
    ("Assurance Maladie, sous licence ODbL", "fichiers suffixés _odbl, partage à l’identique", r"_odbl"),
    ("Analyses des rapports, d’Explorer et de Croiser", "inégalités, écarts, typologie, croisements, modèles", r"."),
]
# ordre des thèmes sur la page
ORDRE_THEMES = ["Professionnels", "Structures de soins", "Distances et temps d’accès", "Profil des habitants",
                "Analyses des rapports, d’Explorer et de Croiser", "Références", "Contrôles, concordances et sensibilité",
                "Assurance Maladie, sous licence ODbL"]
# fichiers mis en avant en tête de la page, après l'archive complète
FICHIERS_PRINCIPAUX = ["effectifs_epci_all.csv", "contexte_epci.csv", "lieux_soins.csv"]
NIVEAUX_FICHIERS = [(r"_reg[._]", "Région"), (r"_dep[._]", "Département"), (r"_epci[._]", "Intercommunalité"),
                    (r"_com(munes)?[._]", "Commune"), (r"_france[._]", "France")]
ORDRE_NIVEAUX = ["France", "Région", "Département", "Intercommunalité", "Commune", "Plusieurs ou aucun"]


def theme_fichier(nom: str) -> str:
    """Thème d'un fichier de données, d'après son nom (sans « .zip »)."""
    if re.search(THEME_REFERENCES[2], nom):
        return THEME_REFERENCES[0]
    if re.search(THEME_CONTROLES[2], nom) and "_odbl" not in nom:
        return THEME_CONTROLES[0]
    return next(t for t, _, m in THEMES_FICHIERS if re.search(m, nom))


def description_theme(theme: str) -> str:
    return {t: d for t, d, _ in THEMES_FICHIERS + [THEME_REFERENCES, THEME_CONTROLES]}[theme]


def niveau_fichier(nom: str) -> str:
    """Niveau géographique d'un fichier, d'après son nom ; « Plusieurs ou aucun » quand le nom n'en dit pas."""
    return next((n for m, n in NIVEAUX_FICHIERS if re.search(m, nom)), "Plusieurs ou aucun")


# (motif sur le nom de colonne, description)
COLONNES = [
    (r"^mesure$", "Résultat recalculé (nombre, distance médiane, part à plus de 20 km, classement des départements, "
                  "éloignement selon le niveau de vie)."),
    (r"^toutes$", "Valeur avec toutes les structures recensées."),
    (r"^confirmees$", "Valeur avec les seules structures confirmées par une source indépendante de FINESS et du ROR."),
    (r"^conclusion_identique$", "Vrai quand la conclusion ne change pas (écart de moins d'un kilomètre ou de deux points, "
                                "corrélation de rang d'au moins 0,9, même sens et même netteté du lien)."),
    (r"^champ$", "Champ du double éloignement (adultes, enfants)."),
    (r"^part_sans_professionnel$", "Part des habitants dont l'intercommunalité ne compte aucun professionnel déclaré du champ."),
    (r"^part_loin_structure$", "Part des habitants à plus de 20 km de la structure du champ la plus proche."),
    (r"^part_double_eloignement$", "Part des habitants dans les deux situations à la fois."),
    (r"^habitants_double_eloignement$", "Nombre d'habitants dans les deux situations à la fois."),
    (r"^public$", "Public de la discipline, adultes (psychiatrie générale) ou enfants (psychiatrie infanto-juvénile)."),
    (r"^cmp_sae$", "CMP déclarés à la SAE par les établissements de la discipline."),
    (r"^file_active_ambulatoire$", "Patients vus au moins une fois dans l'année en ambulatoire, déclarés à la SAE."),
    (r"^etp_psychiatres$", "Psychiatres salariés en équivalents temps plein, déclarés à la SAE."),
    (r"^patients_par_cmp$", "File active ambulatoire (patients suivis seulement en ambulatoire) rapportée au nombre de CMP déclarés par les mêmes établissements."),
    (r"^etp_psychiatres_par_cmp$", "Psychiatres salariés en temps plein rapportés au nombre de CMP déclarés."),
    (r"^type_structure$", "Type de structure dont la distance est étudiée."),
    (r"^zone$", "Zone d'éloignement groupé (intercommunalité éloignée entourée d'intercommunalités éloignées), de "
                "proximité groupée, intercommunalité éloignée ou proche isolée, ou non significatif après correction."),
    (r"^(moran_global|p_moran_global)$", "Indice de Moran global des distances et sa p-valeur par permutations."),
    (r"^sae_(cmp|adultes|enfants)$", "CMP déclarés à la SAE (bordereau psychiatrie), en tout, en psychiatrie générale "
                                     "(adultes) ou infanto-juvénile (enfants et adolescents), dans le département ou la "
                                     "région de l'activité de l'établissement."),
    (r"^unites_ror$", "Unités déclarées comme CMP dans le ROR, avant leur réunion en lieux (plusieurs unités d'un même "
                      "CMP, ou des CMP déclarés à l'adresse de leur hôpital, ne font qu'une structure)."),
    (r"^ecart_relatif$", "Écart relatif entre les structures recensées ici (CMP ou CATTP selon le fichier) et celles "
                         "déclarées à la SAE."),
    (r"^classe_confirmation$", "Classe de confirmation montrée au lecteur, confirmée (nommée par une source "
                               "indépendante de FINESS et du ROR), recoupée par la statistique des hôpitaux (SAE, nombre de CATTP de "
                               "l'établissement ou places d'hôpital de jour ou lits à temps plein du site, l'adresse n'est pas confirmée), à "
                               "confirmer (inscrite dans FINESS ou le ROR seulement, pas encore vérifiée une à une) ou non "
                               "confirmée (cherchée sur les sources de son établissement sans source officielle de moins de "
                               "trois ans). Vide quand le niveau n'est pas établi "
                               "pour ce type. Détail par source dans la colonne confirmation."),
    (r"^confirmation$", "Niveau de confirmation de la structure (vérifiée sur les sources de l'établissement, sur une "
                        "autre source publique, confirmée par la HAS (certification de l'hôpital ou évaluation de la "
                        "structure médico-sociale) ou par Sirene, concordante avec la SAE (nombre de CATTP de son établissement, "
                        "places d'hôpital de jour ou lits à temps plein de son site), examinée à la main et maintenue, à confirmer, ou non confirmée avec la date "
                        "de la recherche et, le cas échéant, de la demande envoyée à l'établissement). Vide pour les types qui ne sont pas "
                        "encore confrontés à ces listes."),
    (r"^meme_adresse_que$", "Structure du même type d'un autre gestionnaire, attestée par sa liste vérifiée, à la même "
                            "adresse (ou dans la même rue quand un numéro manque) : peut-être la même structure, gardée "
                            "dans le doute. Vide quand il n'y en a pas, ou quand les sources disent les deux distinctes."),
    (r"^role$", "Pour les CMPP, CAMSP, CSAPA et CAARUD, structure principale, antenne (établissement rattaché à un "
                "principal par la relation de budget de FINESS, ou désigné comme antenne par son nom) ou site "
                "supplémentaire (lieu du ROR au numéro d'une autre structure). En addictologie aussi consultation jeunes "
                "consommateurs, hébergement, milieu pénitentiaire, ou équipe de liaison sans lieu propre. Chaque ligne "
                "est un site d'accueil, compté pour les distances et la carte, sauf le milieu pénitentiaire et les "
                "équipes de liaison."),
    (r"^site_certification_has$", "Vrai quand un numéro FINESS de la structure est un site de la dernière "
                                  "certification HAS de son établissement dont le nom désigne son type, ou une "
                                  "structure médico-sociale évaluée par la HAS sous la catégorie de son type."),
    (r"^siret_sirene$", "Numéro SIRET de l'établissement Sirene correspondant."),
    (r"^enseigne_sirene$", "Enseigne de cet établissement dans Sirene."),
    (r"^adresse_sirene$", "Adresse de cet établissement dans Sirene."),
    (r"^verdict$", "Résultat de la vérification à la main d'une structure inscrite seulement dans les bases ou absente "
                   "de la liste de son établissement (existe, ou pas_un_cmp pour une unité rangée dans son type réel). "
                   "Vide sans vérification à la main."),
    (r"^examen$", "Constat et source de cette vérification à la main (site de l'établissement, Sirene, fiche "
                  "Santé.fr, appel téléphonique...)."),
    (r"^siret$", "Numéro SIRET de l'établissement Sirene."),
    (r"^enseigne$", "Enseigne de l'établissement dans Sirene."),
    (r"^date_creation$", "Date de création de l'établissement dans Sirene."),
    (r"^verification$", "Statut de la structure dans la liste vérifiée (confirmée par l'établissement, par une autre "
                        "source publique, ou seulement inscrite dans les bases), vide hors liste vérifiée."),
    (r"^source_verification$", "Source qui confirme la structure."),
    (r"^adresse_source_verification$", "Adresse de la page de cette source."),
    (r"^source_adresse_verifiee$", "Page de l'établissement ou autre source publique où l'adresse de la structure a été "
                                   "lue, quand FINESS et le ROR ne la donnaient pas utilisable (contenus/"
                                   "adresses_verifiees.csv)."),
    (r"^date_adresse_verifiee$", "Date de lecture de cette source."),
    (r"^date_verification$", "Date de la vérification."),
    (r"^types$", "Types de structures vérifiés pour cet établissement."),
    (r"^sources$", "Sources consultées."),
    (r"^structures_etablissement$", "Structures confirmées par l'établissement."),
    (r"^structures_source_publique$", "Structures confirmées par une autre source publique."),
    (r"^structures_bases$", "Structures seulement inscrites dans FINESS ou le ROR."),
    (r"^a_reverifier$", "Vrai quand les inscriptions des bases ont changé depuis la vérification, qu'elle a plus d'un an, "
                        "ou qu'une structure de sa liste a été fermée depuis dans FINESS."),
    (r"^id_structure$", "Clé persistante de la structure, la même d'une version à l'autre même quand son numéro FINESS, son "
                        "nom ou son inscription au ROR changent, jamais réutilisée (règle dans pipeline/cles_structures.py)."),
    (r"^raison_reverification$", "Pourquoi l'établissement est à revérifier (inscriptions de FINESS ou du ROR modifiées, "
                                 "vérification de plus d'un an, structure de sa liste fermée depuis dans FINESS), vide sinon."),
    (r"^situation$", "Ce qu'est devenue l'inscription d'un verdict sans structure, d'après le numéro FINESS de sa clé "
                     "(numéro fermé dans FINESS, renommée sous le même numéro, même nom mais autre commune ou "
                     "autre gestionnaire, disparue des bases)."),
    (r"^structure_actuelle$", "Nom de la structure qui porte aujourd'hui le même numéro FINESS, quand l'inscription a été "
                              "renommée. Le verdict ne lui est pas reporté."),
    (r"^raison$", "Raison pour laquelle l'inscription n'est pas retenue, ou pour laquelle elle est gardée."),
    (r"^devenir$", "Ce qui est finalement compté : la structure avec sa classe de confirmation, la structure rangée dans "
                   "son type réel ou sous un autre type, retirée par une vérification à la main, ou réunie à une "
                   "structure du même type de la commune."),
    (r"^ej$", "Numéro FINESS de l'entité juridique (l'hôpital ou l'association gestionnaire)."),
    (r"^dep_siege$", "Département où l'établissement exerce son activité, d'après la SAE."),
    (r"^ici_(cmp|adultes|enfants|cattp)$", "CMP (tous, pour adultes, pour enfants) ou CATTP recensés ici et rattachés à "
                                          "l'établissement."),
    (r"^sae_cattp$", "CATTP déclarés à la SAE, par l'établissement ou dans le territoire (département ou région de "
                     "l'activité de l'établissement)."),
    (r"^sae_cattp_(adultes|enfants)$", "CATTP déclarés à la SAE en psychiatrie générale (adultes) ou "
                                       "infanto-juvénile (enfants et adolescents)."),
    (r"^personnes$", "Personnes distinctes."),
    (r"^cattp$", "CATTP recensés ici (FINESS et ROR réunis)."),
    (r"^statut_cattp$", "Pour les CATTP, concorde (écart d'au plus 20 % ou d'un CATTP), moins ici, plus ici, ou "
                        "aucun CATTP déclaré à la SAE (l'hôpital y figure sans CATTP, ou n'y figure pas). Vide quand l'hôpital "
                        "n'a de CATTP ni ici ni à la SAE."),
    (r"^ecart$", "CMP recensés ici moins CMP déclarés à la SAE."),
    (r"^statut$", "Concorde (écart d'au plus 20 % ou d'un CMP), moins ici, plus ici, ou établissement absent de la SAE."),
    (r"^concordance$", "Niveau de concordance des sources, d'après l'écart avec la SAE (20 % et 40 %)."),
    (r"^base$", "Base relue (FINESS, ROR, ou les deux)."),
    (r"^constat$", "Ce qui a été constaté dans la base."),
    (r"^traitement$", "Ce qui en a été fait."),
    (r"^libelle_type$", "Libellé du type de structure de soins."),
    (r"^groupe$", "Groupe du type de lieu ou de la profession."),
    (r"^unite_ror$", "Nom de l'unité dans le ROR (vide pour une structure présente dans FINESS seul)."),
    (r"^secteur_psychiatrie$", "Code du secteur de psychiatrie dans l'arrêté de l'ARS (59G22, G pour la psychiatrie "
                               "générale des adultes, I pour la psychiatrie infanto-juvénile)."),
    (r"^type_secteur$", "Type de secteur de psychiatrie, générale (adultes) ou infanto-juvénile."),
    (r"^etablissement_responsable$", "Établissement de santé responsable du secteur, tel que l'arrêté le nomme."),
    (r"^finess_entite_juridique$", "Numéro FINESS de l'entité juridique de l'établissement responsable."),
    (r"^partie$", "Partie de commune quand une ville est découpée entre plusieurs secteurs (« LILLE NORD »), vide sinon."),
    (r"^code_arrete$", "Code de commune écrit dans l'arrêté, avant rattachement à la commune actuelle."),
    (r"^nom_arrete$", "Nom de commune écrit dans l'arrêté."),
    (r"^rattachement$", "Façon dont la commune actuelle a été retrouvée, par son code, par l'ancien code d'une commune "
                        "fusionnée, ou par son nom quand le code a changé depuis l'arrêté."),
    (r"^document$", "Document source, arrêté de l'agence régionale de santé."),
    (r"^date_document$", "Date du document source."),
    (r"^secteur$", "Code du secteur de psychiatrie quand le nom de la structure le cite (93G16, 31I01, G pour la psychiatrie générale, I pour la psychiatrie infanto-juvénile, Z pour un intersecteur), vide sinon. Il ne dit pas quelles communes le secteur dessert."),
    (r"^finess_rapproche$", "Numéro FINESS d'un CMP de FINESS rapproché de la structure du ROR par l'entité juridique et la commune."),
    (r"^finess_rapproche$", "Numéro FINESS d'un CMP de FINESS rapproché de la structure du ROR par l'entité juridique et la "
                            "commune."),
    (r"^entite_juridique$", "Numéro FINESS de l'entité juridique gestionnaire."),
    (r"^nom_commune$", "Nom de la commune."),
    (r"^commune_inscription$", "Commune d'inscription de la structure dans FINESS ou le ROR, quand son adresse se trouve "
                               "dans une commune voisine du même code postal, où elle est comptée (règle du 29 octobre "
                               "2026). Vide sinon."),
    (r"^adresse$", "Adresse de la structure (voie), quand elle est connue."),
    (r"^(latitude|longitude)$", "Coordonnées de la structure, en degrés (WGS 84)."),
    (r"^emplacement$", "Précision de l'emplacement, coordonnées de FINESS, du ROR, adresse géocodée (numéro, rue ou "
                       "lieu-dit), établissement de rattachement ou centre de la commune."),
    (r"^provenance$", "FINESS et ROR, FINESS seul ou ROR seul."),
    (r"^ferme_dans_finess$", "Date de fermeture de l'établissement dans FINESS (« oui » sans date), vide s'il est "
                             "ouvert. La structure reste comptée dans le doute : une réorganisation ferme souvent un "
                             "numéro sans fermer le service. Les EHPAD font exception : seuls les établissements "
                             "ouverts de leur catégorie sont comptés."),
    (r"^categories_ror$", "Codes des catégories du ROR des unités réunies dans le lieu (nomenclature TRE_R244 de l'ANS)."),
    (r"^categorie_finess$", "Code de catégorie FINESS de l'établissement, quand le lieu y est présent."),
    (r"^age_(min|max)$", "Âge minimal ou maximal des patients déclaré dans le ROR, en années."),
    (r"^lits_ror$", "Lits déclarés dans le ROR pour les unités de la structure."),
    (r"^unites_ror$", "Nombre d'unités du ROR réunies dans le lieu."),
    (r"^declares_partage_par$", "Nombre de structures de la commune, tous types confondus, qui partagent le numéro FINESS "
                                "de celle-ci. Le répertoire rattache une activité à l'établissement, pas à la structure, l'effectif de l'établissement "
                                "n'est alors attribué à aucune d'elles et figure une seule fois dans "
                                "declares_etablissements.csv. Vide quand la structure est seule sous son numéro."),
    (r"^structures_partageant$", "Nombre de structures de la commune, tous types confondus, qui partagent ce "
                                 "numéro FINESS."),
    (r"^declares_(.+)$", "Personnes déclarant au répertoire une activité sous le numéro FINESS de la structure et dans sa "
                         "commune, pour cette profession, quand la structure est seule sous ce numéro dans la commune. Vide "
                         "pour une structure sans numéro FINESS propre, et pour une structure qui partage son numéro avec "
                         "d'autres (voir declares_partage_par), l'effectif étant alors celui de l'établissement. Une "
                         "personne déclarée dans deux structures compte dans chacune, ces effectifs ne s'additionnent pas."),
    (r"^n_lieu_.+$", "Nombre de structures de ce type dans le territoire."),
    *[(rf"^pour_100000_{tp}$", f"Nombre de structures de ce type pour 100 000 "
       f"{'enfants' if pub.startswith('moins') else 'personnes'} de {pub}, même règle que le site. Vide là où les bases "
       "inscrivent moins de la moitié des structures que la SAE déclare (colonne taux_non_publies).")
      for tp, pub in ((tp, lieux_profil.denominateur(tp)[1]) for tp in config.LIEUX_PROFIL) if pub],
    (r"^pour_100000_lieu_.+$", "Nombre de structures de ce type pour 100 000 habitants, même règle que le site. Vide là où les "
                               "bases inscrivent moins de la moitié des structures que la SAE déclare (colonne "
                               "taux_non_publies)."),
    (r"^temps_route_median_min$", "Temps de route médian des habitants, en minutes, à l'échelle du distancier de l'INSEE "
                            "(seuils des isochrones de la Géoplateforme de l'IGN calés sur la part des habitants que l'INSEE "
                            "publie vers les urgences), interpolé dans sa tranche de temps."),
    (r"^temps_route_median_min_prudent$", "Temps de route médian des habitants, en minutes, avec le moteur de la Géoplateforme "
                                    "de l'IGN tel quel, plus prudent, borne haute de la fourchette."),
    (r"^part_route_plus_(\d+)_min$", "Part des habitants à plus de {0} minutes de route, à l'échelle du distancier de l'INSEE."),
    (r"^part_route_plus_(\d+)_min_prudent$", "Part des habitants à plus de {0} minutes de route avec le moteur prudent de la "
                                        "Géoplateforme de l'IGN, borne haute de la fourchette."),
    (r"^taux_non_publies$", "Types dont le taux n'est pas publié dans ce territoire, avec la raison : moins de la moitié "
                            "des structures que les établissements déclarent à la SAE sont inscrites dans FINESS et le "
                            "ROR. Les nombres de structures inscrites restent publiés."),
    (r"^lieux_lieu_.+$", "Nombre de structures de ce type pour 100 000 habitants (FINESS et ROR réunis)."),
    (r"^dist_lieu_.+$", "Distance médiane des habitants à la structure la plus proche de ce type, en km, à vol d'oiseau."),
    (r"^finess_absorbes$", "Autres numéros FINESS du même lieu, enregistré plusieurs fois (sous deux entités juridiques "
                           "ou deux catégories) et compté une seule fois."),
    (r"^cmp$", "Centres médico-psychologiques distincts, tous publics (FINESS et ROR réunis)."),
    (r"^(adultes|enfants)$", "CMP qui accueillent les adultes, ou les enfants et adolescents (un CMP qui accueille les "
                             "deux compte dans les deux colonnes)."),
    (r"^les_deux$", "CMP qui accueillent à la fois les adultes et les enfants."),
    (r"^non_precise$", "CMP dont aucune source ne précise le public (ni âges déclarés, ni indice dans le nom, ni public donné par la source de l'établissement)."),
    (r"^antennes$", "CMP dont le nom dit qu'il s'agit d'une antenne ou d'une permanence (en mairie, en CCAS, en maison "
                    "de santé), comptés parmi les CMP et signalés comme tels."),
    (r"^lieux_pour_100000$", "Nombre de structures de soins de ce type pour 100 000 habitants."),
    (r"^distance_mediane_km$", "Distance médiane des habitants à la structure la plus proche, en km, à vol d'oiseau, cherchée sur le même territoire (Hexagone, Corse ou département d'outre-mer), vide quand ce territoire n'en compte aucune ou que le territoire est retiré pour ce type (distance_non_publiee)."),
    (r"^distance_non_publiee$", "Raison d'une distance vide : territoire retiré pour ce type parce que moins de la moitié des structures que la SAE y déclare sont inscrites dans FINESS et le ROR. Vide sinon."),
    (r"^part_plus_(20|30)_km$", "Part des habitants à plus de 20 ou 30 km de la structure la plus proche."),
    (r"^recensement_complet$", "Vrai quand ce type de structure est recensé dans au moins 90 % des départements. Faux, "
                               "les distances sont trop longues, la structure existant souvent sans être inscrite sous "
                               "ce type dans FINESS ou le ROR."),
    (r"^lieux_(les_deux|finess|ror)$", "Lieux présents dans les deux bases, dans FINESS seul ou dans le ROR seul."),
    (r"^part_departements$", "Part des départements (Mayotte écartée) où au moins une structure de ce type est recensée."),
    (r"^complet$", "Vrai quand le type est recensé dans au moins 90 % des départements et comparé entre territoires."),
    (r"^(lieux|reference|date_reference|objet|ecart)$", "Lieux recensés ici, chiffre publié, sa date, ce qu'il compte, "
                                                        "écart relatif."),
    (r"^ald$", "Numéro de l'affection dans la liste des ALD (1 à 30)."),
    (r"^resultat$", "Indicateur étudié par la régression."),
    (r"^champ$", "Départements retenus, Hexagone avec ou sans l'Île-de-France."),
    (r"^coef_standardise$", "Variation de l'indicateur étudié, en écarts-types, pour un écart-type de plus de l'indicateur "
                            "explicatif, les autres restant égaux."),
    (r"^vif$", "Facteur d'inflation de la variance, au-delà de 5 les indicateurs explicatifs se recouvrent trop."),
    (r"^r2$|^r2_ajuste$", "Part des écarts entre départements résumée par le modèle (ajustée du nombre d'indicateurs)."),
    (r"^variable_[ab]$", "Identifiant de l'indicateur comparé (voir les indicateurs de contexte)."),
    (r"^theme$", "Thème du croisement."),
    (r"^mesure$", "Mesure de l'offre croisée (« dens: » densité toutes activités, « dens_lib: » densité libérale, "
                  "« ctx: » indicateur de contexte), suivie de l'identifiant."),
    (r"^effectif_attendu_nb$", "Effectif attendu selon le modèle binomial négatif, qui tolère une variabilité plus forte "
                               "que le modèle de Poisson."),
    (r"^rapport_nb$", "Effectif observé rapporté à l'effectif attendu du modèle binomial négatif."),
    (r"^aic_(poisson|nb)$", "Critère d'information d'Akaike du modèle ({0}), plus bas pour un meilleur ajustement."),
    (r"^alpha_nb$", "Paramètre de surdispersion du modèle binomial négatif (0 pour un modèle de Poisson)."),
    (r"^retrait_(poisson|nb)$", "Nombre de territoires dont l'effectif est inférieur à la moitié de l'attendu, avec au "
                                "moins 5 professionnels attendus, selon le modèle ({0})."),
    (r"^retrait_communs$", "Territoires repérés en retrait par les deux modèles à la fois."),
    (r"^rho_rapports_poisson_nb$", "Corrélation de rang entre les rapports observé sur attendu des deux modèles."),
    (r"^portee_km$", "Portée de l'accessibilité à deux étapes, en kilomètres."),
    (r"^quart_bas_conserve$", "Part des intercommunalités du quart le moins accessible à 20 km qui y restent avec "
                              "cette portée."),
    (r"^rho_tous$", "Corrélation de rang avec tous les départements."),
    (r"^rho_sans_ile_de_france$", "Corrélation de rang sans les huit départements d'Île-de-France."),
    (r"^libelle_officiel$", "Libellé officiel de l'affection dans la liste des ALD."),
    # « secret » de ald_departements.csv ; celui de la patientèle (seuil de 5) est décrit dans section (SECRET_PATIENTELE)
    (r"^secret$", "Vrai si l'effectif est inférieur à 10 et n'est pas publié par l'Assurance Maladie."),
    (r"^taux_standardise$", "Personnes en ALD pour 100 000 personnes protégées du régime général, taux standardisé sur "
                            "l'âge et le sexe."),
    (r"^mois$", "Mois de référence des données de la CAF (décembre)."),
    (r"^annee_debut$|^annee_fin$", "Première et dernière année de la période d'évolution."),
    (r"^effectif_debut$|^effectif_fin$", "Effectif de la profession au 1er janvier de la première et de la dernière année (DREES)."),
    (r"^densite_debut$|^densite_fin$", "Professionnels pour 10 000 habitants au 1er janvier de la première et de la dernière année."),
    (r"^evolution_densite$", "Variation relative de la densité entre les deux années (0,10 pour une hausse de 10 %)."),
    (r"^code$", "Code officiel du territoire (COG pour communes et départements, SIREN pour les EPCI). Un code "
                "commençant par C désigne une commune qui n'appartient à aucune intercommunalité."),
    (r"^nom$", "Nom du territoire."),
    (r"^population$|^pop$", "Population du territoire (référentiel Etalab, population municipale)."),
    (r"^n_(.+)$", "Nombre de personnes distinctes de la profession « {0} » qui déclarent exercer dans le territoire."),
    (r"^densite_(?!pop$|nationale$|mediane$|agregee$)(.+)$", "Nombre de professionnels « {0} » pour 10 000 habitants."),
    (r"^prof$", "Identifiant de la profession (voir professions.csv)."),
    (r"^libelle$", "Libellé de la profession."),
    (r"^professions$", "Identifiants des professions additionnées ici pour la comparaison avec la DREES."),
    (r"^libelle_rpps$", "Libellé de la profession dans le RPPS."),
    (r"^inscrits$", "Personnes inscrites au RPPS pour cette profession, hors étudiants."),
    (r"^avec_activite$", "Personnes ayant au moins une activité déclarée (effectif national publié ici)."),
    (r"^sans_activite_declaree$", "Personnes inscrites sans aucune activité déclarée. Le fichier ne donne ni lieu, "
                                  "ni âge, ni date pour elles, on ne sait donc pas si elles exercent."),
    (r"^part_sans_activite_declaree$", "Part des inscrits sans activité déclarée."),
    (r"^sans_lieu$", "Personnes dont aucune activité n'a de commune d'exercice (remplacements, exercice sans site "
                     "fixe). Comptées dans l'effectif national, pas dans les territoires."),
    (r"^avec_lieu$", "Personnes ayant au moins une activité avec une commune d'exercice."),
    (r"^a_distance_seulement$", "Personnes dont aucune activité localisée n'entre dans les densités et qui ont au "
                                "moins une activité pour une société de téléconsultation (soins à distance, déclarés "
                                "au siège de la société). Retirées des densités, comptées dans l'effectif national."),
    (r"^sans_soins_seulement$", "Personnes dont toutes les activités localisées sont sans soins à la population "
                                "(sièges, contrôle médical, industrie, recherche...), sans téléconsultation. Retirées "
                                "des densités, comptées dans l'effectif national."),
    (r"^hors_champ_seulement$", "Personnes qui n'exercent que dans une collectivité d'outre-mer hors du référentiel "
                                "(Saint-Pierre-et-Miquelon, Saint-Barthélemy, Saint-Martin, Pacifique). Comptées parmi "
                                "les personnes sans lieu, écartées de l'effectif national."),
    (r"^dans_densites$", "Personnes ayant au moins une activité localisée de soins ou pour un public particulier, "
                         "comptées dans la densité d'au moins un territoire."),
    (r"^nous$", "Effectif calculé ici, personnes ayant au moins une activité dans l'extraction du RPPS."),
    (r"^date_rpps$", "Date de mise à jour de l'extraction du RPPS utilisée."),
    (r"^drees$", "Effectif publié par la DREES pour la dernière année disponible."),
    (r"^annee_drees$", "Année de l'effectif publié par la DREES."),
    (r"^champ_drees$", "Qui la DREES compte dans cette série (répertoire, date, âge, activité)."),
    (r"^ecart$", "Écart relatif entre l'effectif calculé ici et celui de la DREES (0,03 pour 3 % de plus)."),
    (r"^croissance_annuelle_drees$", "Croissance de l'effectif entre les deux dernières années publiées par la DREES."),
    (r"^attendu_a_la_date$", "Effectif de la DREES prolongé jusqu'à la date de l'extraction du RPPS, à croissance "
                             "constante. Comparaison pertinente seulement quand la DREES utilise aussi le RPPS."),
    (r"^ecart_a_l_attendu$", "Écart relatif entre l'effectif calculé ici et l'effectif prolongé."),
    (r"^explication$", "Explication de l'écart par la différence de champ ou de date."),
    (r"^fichier_drees$", "Nom du classeur de la DREES lu."),
    (r"^source$", "Page du jeu de données chez le producteur."),
    (r"^departements$", "Nombre de départements comparés."),
    (r"^rang_spearman$", "Corrélation de rang de Spearman entre les effectifs départementaux calculés ici et ceux de "
                         "la DREES (1 pour un classement identique)."),
    (r"^rapport_(median|p10|p90|min|max)$", "Rapport entre l'effectif calculé ici et celui de la DREES, par "
                                            "département ({0})."),
    (r"^dep_(min|max)$", "Code du département où le rapport est le plus bas (min) ou le plus haut (max)."),
    (r"^note$", "Différence de définition entre les deux comptages départementaux."),
    (r"^mode$", "Mode d'exercice, all (tous), lib (libéral), sal (salarié), aut (autre, bénévole)."),
    (r"^n$", "Nombre de personnes distinctes."),
    (r"^id$", "Identifiant de la profession."),
    (r"^groupe$", "Groupe de professions, niveau de détail sous la famille."),
    (r"^famille$", "Famille, « Santé mentale » ou « Santé » (dans les fichiers de la typologie, sm, sante ou tout)."),
    (r"^axe([12])$", "Coordonnée de l'intercommunalité sur l'axe {0} de l'analyse en composantes principales."),
    (r"^axe$", "Numéro de l'axe de l'analyse en composantes principales."),
    (r"^valeur_propre$", "Valeur propre de l'axe (variance qu'il résume, sur des données centrées et réduites)."),
    (r"^part_inertie$", "Part des différences entre intercommunalités résumée par l'axe."),
    (r"^correlation$", "Corrélation de la profession avec l'axe, de -1 à +1."),
    (r"^classes$", "Nombre de groupes retenu."),
    (r"^silhouette$", "Silhouette moyenne de la partition, de -1 à 1, sous 0,25 les groupes sont peu séparés."),
    (r"^part_inertie_classes$", "Part des différences entre intercommunalités expliquée par les groupes."),
    (r"^part_inertie_axes_1_2$", "Part des différences résumée par les deux premiers axes."),
    (r"^variables$", "Nombre de professions utilisées."),
    (r"^nature$", "profession (chaque personne y figure une fois), qualification (qualification complémentaire "
                  "d'un médecin, non additive) ou perimetre_elargi (salariés d'un établissement psychiatrique, "
                  "non additif)."),
    (r"^base$", "Pour le périmètre élargi, profession d'origine."),
    (r"^niveau$", "Niveau géographique (FR, com, epci, dep, reg)."),
    (r"^secteur$", "Secteur d'activité, libellé d'affichage."),
    (r"^secteur_libelle_officiel$", "Secteur d'activité, libellé officiel de la nomenclature RPPS."),
    (r"^secteur_1$", "Libéraux conventionnés en secteur 1 (tarif de la Sécurité sociale)."),
    (r"^secteur_2$", "Libéraux conventionnés en secteur 2 (dépassements possibles), avec ou sans Optam."),
    (r"^secteur_2_optam$", "Libéraux en secteur 2 ayant adhéré à l'Optam (dépassements encadrés)."),
    (r"^secteur_2_sans_optam$", "Libéraux en secteur 2 sans Optam."),
    (r"^non_conventionnes$", "Libéraux non conventionnés."),
    (r"^liberaux$", "Total des libéraux, conventionnés ou non."),
    (r"^part_depassements$", "Part des libéraux pouvant pratiquer des dépassements d'honoraires (secteur 2 et non "
                             "conventionnés), non calculée sous 5 libéraux."),
    (r"^part_depassements_libres$", "Part des libéraux en secteur 2 sans Optam ou non conventionnés."),
    (r"^profession_sante$", "Spécialité, libellé de l'Assurance Maladie."),
    (r"^hono_sans_depassement_totaux$", "Honoraires sans dépassement des libéraux de la spécialité, en euros."),
    (r"^depassements_totaux$", "Dépassements d'honoraires facturés par les libéraux de la spécialité, en euros, vide "
                               "sous secret statistique."),
    (r"^depassements_moyens$", "Dépassements moyens par libéral de la spécialité, en euros, vide sous secret statistique."),
    (r"^taux_depassement_s2$", "Dépassements des libéraux de secteur 2 en part de leurs honoraires sans dépassement, "
                               "tel que publié, vide sous secret statistique ou sans libéral de secteur 2."),
    (r"^file_active$", "File active moyenne, nombre moyen de patients différents vus dans l'année par un libéral de la "
                       "profession dont le cabinet principal est dans le territoire (Assurance Maladie), vide sous "
                       "secret statistique (moins de 5 libéraux) ou sans libéral."),
    (r"^patients_mt$", "Nombre moyen de patients qui ont déclaré le libéral comme médecin traitant (généralistes et "
                       "pédiatres seulement), vide sinon."),
    (r"^aucun$", "Vrai quand le territoire ne compte aucun libéral de la profession."),
    (r"^plus_60$", "Professionnels de 60 ans et plus (DREES)."),
    (r"^somme_tranches$", "Somme des tranches d'âge, contrôle face à l'effectif publié."),
    (r"^part_60$", "Part des professionnels de 60 ans et plus, vide dans un département de moins de 10 professionnels."),
    (r"^nombre$", "Nombre brut (lits, places, CMP, équivalents temps plein ou patients selon l'indicateur)."),
    (r"^categorie$", "Catégorie d'établissement, libellé d'affichage."),
    (r"^categorie_libelle_officiel$", "Catégorie d'établissement, libellé officiel de la nomenclature FINESS."),
    (r"^agregat$", "Agrégat de catégories, libellé d'affichage."),
    (r"^agregat_libelle_officiel$", "Agrégat de catégories, libellé officiel de la nomenclature FINESS."),
    (r"^rs$", "Raison sociale de l'établissement."),
    (r"^commune$", "Commune de l'établissement."),
    (r"^activites_avec_finess$", "Activités salariées portant un numéro FINESS."),
    (r"^appariees$", "Activités dont le numéro FINESS est retrouvé dans FINESS."),
    (r"^taux$", "Part des activités appariées."),
    (r"^effectif$", "Effectif (personnes distinctes, somme sur les territoires pour inegalites.csv)."),
    (r"^effectif_attendu$", "Effectif attendu compte tenu du profil sociodémographique (régression de Poisson). "
                            "Ce n'est pas une mesure du besoin."),
    (r"^densite_nationale$", "Somme des effectifs des territoires du niveau rapportée à la population, pour 10 000 habitants. "
                             "Un professionnel qui exerce dans plusieurs territoires y compte une fois par territoire, "
                             "c'est l'ensemble des territoires, calculé comme eux, et non la densité de la France, dont "
                             "l'effectif (chaque personne une fois) est dans effectifs_france.csv."),
    (r"^moyenne$|^mediane$|^p10$|^p90$", "Statistique de la densité pour 10 000 habitants entre territoires."),
    (r"^rapport_p90_p10$", "Rapport entre le 9e et le 1er décile des densités."),
    (r"^gini$", "Indice de Gini de la répartition rapportée à la population (0 égalité, 1 concentration totale)."),
    (r"^theil$", "Indice de Theil de la répartition rapportée à la population."),
    (r"^territoires_sans_professionnel$", "Nombre de territoires sans aucun professionnel."),
    (r"^part_population_sans_professionnel$", "Part de la population vivant dans un territoire sans professionnel."),
    (r"^x$|^y$", "Coordonnées de la courbe de Lorenz (part cumulée de la population, part cumulée des professionnels)."),
    (r"^variable$", "Indicateur de contexte ou variable du modèle."),
    (r"^rho_spearman$", "Corrélation de rang de Spearman."),
    (r"^ic95_bas$|^ic95_haut$", "Bornes de l'intervalle de confiance à 95 % (bootstrap)."),
    (r"^p$", "p-valeur (indicative, les données sont un recensement)."),
    (r"^q_bh$", "q-valeur après correction de Benjamini-Hochberg."),
    (r"^r_pearson_pondere_log$", "Corrélation de Pearson pondérée par la population, sur le logarithme de la densité."),
    (r"^force$", "Force du lien (négligeable, faible, modérée, forte)."),
    (r"^classe$", "Classe de densité de population ou groupe de la typologie."),
    (r"^territoires$", "Nombre de territoires."),
    (r"^densite_mediane$", "Densité médiane des territoires de la classe."),
    (r"^densite_agregee$", "Effectif total de la classe rapporté à sa population, pour 10 000 habitants."),
    (r"^kruskal_H$", "Statistique du test de Kruskal-Wallis."),
    (r"^epsilon2$", "Taille d'effet epsilon² du test de Kruskal-Wallis."),
    (r"^biserial_extremes$", "Corrélation bisériale de rang entre classes extrêmes."),
    (r"^p_mann_whitney_extremes$", "p-valeur du test de Mann-Whitney entre classes extrêmes."),
    (r"^coef$", "Coefficient (logarithme du rapport de taux pour une variable standardisée)."),
    (r"^rapport_de_taux$", "Rapport de taux, exponentielle du coefficient."),
    (r"^erreur_std$", "Erreur standard robuste."),
    (r"^z$|^t$", "Statistique de test."),
    (r"^vif$", "Facteur d'inflation de la variance."),
    (r"^pseudo_r2$", "Part de la déviance expliquée par le modèle."),
    (r"^dispersion$", "Paramètre de dispersion de Pearson (1 si la variance suit le modèle de Poisson)."),
    (r"^observe$", "Densité observée pour 10 000 habitants."),
    (r"^attendu$", "Densité attendue pour 10 000 habitants."),
    (r"^manque$", "Effectif attendu moins effectif observé."),
    (r"^rapport$", "Effectif observé divisé par l'effectif attendu (1 conforme au profil, 0,5 deux fois moins)."),
    (r"^indice_vs_national$", "Indice de densité, 100 pour toutes les intercommunalités réunies."),
    (r"^moran_I$", "Indice de Moran."),
    (r"^p_permutation$", "p-valeur par permutations."),
    (r"^diplome$", "Libellé du diplôme."),
    (r"^annee$", "Année des données (pour le fichier des diplômes, année d'obtention, non disponible dans l'extraction publique actuelle)."),
    (r"^psychologues$", "Nombre de psychologues."),
    (r"^dep$", "Code du département."),
    (r"^code_actuel$", "Code officiel de la commune dans le découpage en vigueur (après fusions de communes)."),
    (r"^epci$", "Code SIREN de l'intercommunalité."),
    (r"^reg$", "Code de la région."),
    (r"^indicateur$", "Identifiant de l'indicateur (voir les indicateurs de contexte)."),
    (r"^top$", "Code de la catégorie dans la cartographie des pathologies de l'Assurance Maladie."),
    (r"^libelle_officiel$", "Libellé officiel de la nomenclature de l'Assurance Maladie."),
    (r"^patients$", "Nombre de personnes prises en charge (tous âges, tous sexes)."),
    (r"^prevalence_brute_pct$", "Patients rapportés à la population couverte, en %."),
    (r"^prevalence_standardisee_pct$", "Prévalence standardisée sur la structure d'âge de la France (méthode "
                                       "directe), en %. Vide si le secret statistique masque trop de cases d'âge."),
    (r"^groupes$", "Découpage utilisé pour la décomposition (départements ou classes de densité)."),
    (r"^entre$|^dans$", "Part de l'indice de Theil entre les groupes ou dans les groupes."),
    (r"^part_entre$", "Part de l'inégalité qui tient aux écarts entre groupes."),
    (r"^prof_(a|b)$", "Identifiant de chacune des deux professions comparées."),
    (r"^rho$", "Corrélation de rang de Spearman."),
    (r"^gini_(com|epci|dep|reg)$", "Indice de Gini calculé à l'échelle indiquée."),
    (r"^part_entre_departements$", "Part de la variation du logarithme de la densité expliquée par le département."),
    (r"^moran_residus$", "Indice de Moran des écarts à l'attendu."),
    (r"^hexagone$", "Densité pour 10 000 habitants dans l'Hexagone."),
    (r"^(97\d)$", "Densité pour 10 000 habitants dans le département d'outre-mer {0}."),
    (r"^distance_km$", "Distance à vol d'oiseau (km) entre le centre de la commune et celui de la commune la plus "
                       "proche où exerce au moins un professionnel, sur le même territoire (Hexagone, Corse ou département d'outre-mer), "
                       "vide quand ce territoire n'en compte aucun."),
    (r"^part_population_dans_la_commune$", "Part des habitants qui ont au moins un professionnel dans leur commune."),
    (r"^distance_(mediane|moyenne)_km$", "Distance médiane ou moyenne des habitants au professionnel le plus proche (km), sans "
     "traverser la mer, la moyenne sur les seuls habitants dont le territoire compte au moins un de ces professionnels."),
    (r"^part_population_a_plus_de_(\d+)_km$", "Part des habitants à plus de {0} km du professionnel le plus proche."),
    (r"^accessibilite$", "Accessibilité potentielle à deux étapes, en professionnels pour 10 000 habitants."),
    (r"^accessibilite_liberale$", "Accessibilité potentielle à deux étapes calculée avec les seuls professionnels libéraux, "
                                   "pour comparer avec l'APL de la DREES (cinq professions seulement)."),
    (r"^equipement$", "Type d'équipement ou de professionnel libéral de la base permanente des équipements (INSEE)."),
    (r"^temps_(moyen|median)_min$", "Temps de trajet {0} en voiture (minutes) vers l'équipement le plus proche, "
                                    "pondéré par la population, à tous les niveaux."),
    (r"^part_population_a_plus_de_(\d+)_min$", "Part des habitants à plus de {0} minutes de route de l'équipement le "
                                               "plus proche."),
    (r"^part_population_non_calculee$", "Part des habitants pour lesquels l'INSEE ne calcule pas de temps de trajet."),
    (r"^part_population_temps_contredit$", "Psychiatrie ambulatoire seulement. Part des habitants qui vivent dans une "
     "commune où le temps de l'INSEE dépasse 30 minutes alors qu'un CMP est à moins de 8 km à vol d'oiseau."),
    (r"^fiable$", "Vrai quand le temps de trajet est montré. Faux pour la psychiatrie ambulatoire quand plus de 1 % des "
     "habitants vivent dans une commune où il contredit la distance au CMP, le temps n'est alors pas montré sur le site "
     "ni dans les rapports."),
    (r"^rho_communes$", "Corrélation de rang entre les deux indicateurs, calculée sur les communes."),
    (r"^rho_epci$", "Corrélation de rang entre les deux indicateurs, calculée sur les intercommunalités."),
    (r"^rho_densite_epci$", "Corrélation de rang entre la densité simple et l'APL, sur les intercommunalités."),
    (r"^annee_apl$", "Millésime de l'APL publiée par la DREES."),
    (r"^intercommunalites$", "Nombre d'intercommunalités comparées."),
    (r"^communes$", "Nombre de communes comparées."),
    (r"^categorie$", "ombre_urbaine (peu doté mais bonne accessibilité), desert (peu doté et faible accessibilité), "
                     "intermediaire ou hors_quart_bas."),
    (r"^z$", "Statistique centrée réduite de l'indice de Moran local."),
    (r"^I$", "Indice de Moran local du territoire."),
    (r"^type$", "Première lettre, valeur du territoire haute (H) ou basse (L), seconde lettre, valeur de ses voisins. Dans "
                "lisa.csv, la même densité. Dans offre_besoin_lisa.csv, l'indicateur du département puis l'offre des voisins."),
    (r"^q$", "q-valeur après correction de Benjamini-Hochberg."),
    (r"^zone$", "Zone repérée au-delà du hasard (q < 0,05). Dans lisa.csv, desert, concentration, isole_haut ou "
                "isole_bas. Dans offre_besoin_lisa.csv, le type (HL, indicateur élevé et offre faible alentour, HH, LL, LH). "
                "non_significatif sinon."),
    (r"^coef_niveau_de_vie$", "Coefficient local du niveau de vie médian, en écarts-types de la densité (en logarithme) "
                              "pour un écart-type de niveau de vie, à densité de population égale."),
    (r"^coef_densite_pop$", "Coefficient local de la densité de population (en logarithme)."),
    (r"^net$", "Vrai si le coefficient local dépasse le seuil ajusté des tests locaux (da Silva et Fotheringham 2016)."),
    (r"^r2_local$", "Part des écarts expliquée par la régression locale, pondérée par les poids des voisines."),
    (r"^t$", "Rapport du coefficient local à son erreur standard."),
    (r"^voisines$", "Nombre d'intercommunalités voisines retenues par le noyau, choisi par le critère AICc."),
    (r"^parametres_effectifs$", "Nombre effectif de paramètres de la régression géographiquement pondérée."),
    (r"^aicc_gwr$|^aicc_ols$", "Critère AICc de la régression pondérée et de la régression ordinaire, plus bas est meilleur."),
    (r"^r2_gwr$", "Part des écarts entre intercommunalités résumée par la régression pondérée."),
    (r"^coef_global_niveau_de_vie$", "Coefficient du niveau de vie dans la régression ordinaire sur toute l'Hexagone."),
    (r"^coef_local_(q1|mediane|q3)$", "Premier quartile, médiane et troisième quartile des coefficients locaux."),
    (r"^part_(positif|negatif)_net$", "Part des intercommunalités où le coefficient local est positif (négatif) et net."),
    (r"^seuil_t_ajuste$", "Seuil des tests locaux, ajusté au nombre effectif de paramètres."),
    (r"^p_variation_(niveau_de_vie|densite_pop)$", "Test de variation spatiale du coefficient, par 49 permutations des "
                                                   "positions. Faible, le lien change vraiment d'une région à l'autre."),
    (r"^groupe$", "Grand secteur d'exercice."),
    (r"^part$", "Part dans la classe de territoires."),
    (r"^personnes$", "Nombre de personnes distinctes."),
    (r"^categorie$", "Catégorie du secteur d'activité, soins (soins à la population), public_particulier (soins ou "
                     "prévention pour un public particulier, gardés dans les densités), a_distance (téléconsultation, "
                     "soins à distance déclarés au siège de la société, retirés des densités et comptés à part) ou "
                     "sans_soins (sans soins à la population, retirés des densités et comptés à part). Liste dans "
                     "config.SECTEURS_CATEGORIES."),
    (r"^categorie_libelle$", "Libellé de la catégorie."),
    (r"^sans_autre_lieu_de_soins$", "Personnes comptées dans aucune densité, car toutes leurs activités avec un lieu d'exercice sont de cette catégorie (même définition que a_distance_seulement et sans_soins_seulement de parcours_activites.csv)."),
    (r"^part_profession$", "Part de la profession en France."),
    (r"^plusieurs_(communes|epci)$", "Personnes exerçant dans au moins deux communes ou intercommunalités."),
    (r"^part_plusieurs_(communes|epci)$", "Part de ces personnes."),
    (r"^communes_moyennes$", "Nombre moyen de communes d'exercice par personne."),
    (r"^epci_(a|b)$", "Code des deux intercommunalités reliées."),
    (r"^nom_(a|b)$", "Nom des deux intercommunalités reliées."),
    (r"^femmes$", "Nombre de femmes (civilité déclarée « Madame »)."),
    (r"^part_femmes$", "Part de femmes."),
    (r"^public$", "Public concerné par la profession."),
    (r"^densite_nationale_cible$", "Professionnels en France pour 10 000 personnes du public concerné."),
    (r"^gini_(population|public)$", "Indice de Gini, rapporté à la population entière ou au public concerné."),
    (r"^rho_classements$", "Corrélation de rang entre densité par habitant et densité par personne du public."),
    (r"^part_public_sans_professionnel$", "Part du public vivant dans un territoire sans ce professionnel."),
    (r"^population_cible$", "Nombre de personnes du public concerné dans le territoire."),
    (r"^densite_cible$", "Professionnels pour 10 000 personnes du public concerné."),
    (r"^(medecin_generaliste|psychologue|psychiatre)$", "Présence (True) ou absence (False) de la profession."),
    (r"^part_population$", "Part de la population."),
    (r"^psychiatres$", "Nombre de psychiatres."),
    (r"^psychologues_par_psychiatre$", "Nombre de psychologues pour un psychiatre (vide sans psychiatre)."),
    (r"^quadrant$", "Position du département : besoin+offre-, indicateur de santé mentale au-dessus de sa médiane et "
                    "densité au-dessous ; besoin+offre+, les deux au-dessus ; besoin-offre-, les deux au-dessous ; "
                    "besoin-offre+, indicateur au-dessous et densité au-dessus. Le mot « besoin » du code désigne "
                    "l'indicateur, qui ne mesure pas un besoin de soins."),
    (r"^mediane_(densite|indicateur)$", "Médiane des départements utilisée comme seuil."),
    (r"^valeur$", "Valeur de l'indicateur, dans l'unité indiquée par le dictionnaire des indicateurs."),
    (r"^ic_(bas|haut)$", "Borne de l'intervalle de confiance à 95 % (indicateurs d'enquête)."),
    (r"^couverture_ages$", "Part des patients retrouvée dans les cases d'âge (contrôle du secret statistique)."),
    (r"^offres$", "Nombre d'offres d'emploi en cours."),
    (r"^professionnels$", "Nombre de professionnels en exercice."),
    (r"^offres_pour_100_professionnels$", "Offres pour 100 professionnels."),
    (r"^rho_partiel_densite$", "Corrélation partielle de rang à densité de population égale (effet ville retiré)."),
    (r"^ic95_(bas|haut)_partiel$", "Borne de l'intervalle de confiance à 95 % de la corrélation partielle."),
    (r"^p_partiel$", "p-valeur de la corrélation partielle (test t)."),
    (r"^q_bh_partiel$", "q-valeur de la corrélation partielle après correction de Benjamini-Hochberg."),
    (r"^indice_concentration$", "Indice de concentration selon le niveau de vie (0 égalité, positif en faveur des "
                                "territoires aisés)."),
    (r"^decile$", "Dixième de la population, de 1 (territoires les plus modestes) à 10 (les plus aisés)."),
    (r"^niveau_de_vie_(min|max)$", "Niveau de vie médian le plus bas ou le plus haut des territoires de la tranche (€)."),
    (r"^part_plus_grand$", "Part des habitants de la tranche qui vivent dans son territoire le plus peuplé."),
    (r"^dispersion_(bas|haut)$", "Dispersion selon les territoires de la densité de la tranche : bornes à 95 % du "
                                 "rééchantillonnage des territoires (bootstrap) ; vide sous 10 territoires ou quand un "
                                 "territoire réunit plus de la moitié des habitants de la tranche."),
    (r"^densite$", "Professionnels pour 10 000 habitants."),
    (r"^statut$", "Position dans l'entonnoir, -2 nettement en dessous, -1 en dessous, 0 proche de l'ensemble, 1 au-dessus, "
                  "2 nettement au-dessus."),
    (r"^effectif_au_taux_national$", "Effectif qu'aurait le territoire avec la densité nationale."),
    (r"^part_hors_95$", "Part des territoires hors des limites à 95 %."),
    (r"^part_nettement_en_dessous$", "Part des territoires sous la limite basse à 99,8 %."),
    (r"^part_population_nettement_en_dessous$", "Part des habitants vivant dans ces territoires."),
    (r"^(bas|haut)_(95|998)$", "Limite de l'entonnoir en densité pour 10 000 habitants (95 % ou 99,8 %)."),
]


def _decrire_colonne(col, ctx):
    if col in ctx:
        return ctx[col]
    for motif, desc in COLONNES:
        m = re.match(motif, col)
        if m:
            return desc.format(*m.groups()) if m.groups() else desc
    return "Description manquante, à compléter dans pipeline/dictionnaire.py."


# colonnes de la liste des indicateurs (pipeline/etendue.py, étape 6 des portes d'entrée, 24 novembre 2026)
COLONNES_LISTE = {
    "identifiant": "Identifiant de l'indicateur dans le catalogue (« prof:psychiatre » pour une profession).",
    "nom": "Nom de l'indicateur, avec son unité, tel qu'il paraît sur sa page.",
    "unite": "Unité de la valeur.",
    "domaine": "Domaine où l'indicateur est rangé.",
    "themes": "Thèmes transversaux de l'indicateur, séparés par des virgules (vide s'il n'en a pas).",
    "niveaux": "Niveaux géographiques où l'indicateur est publié (France, région, département, intercommunalité).",
    "annees": "Millésime des données : date de l'extraction, année, ou période d'une série annuelle.",
    "source": "Source de l'indicateur, producteur compris.",
    "licence": "Licence de la source.",
    "limite": "Limite principale de l'indicateur, en une phrase.",
    "adresse": "Adresse de la page de l'indicateur sur le site.",
}


# colonnes des deux fichiers des équipes des structures (maquette validée le 11 décembre 2026)
COLONNES_EQUIPES = {
    "niveau": "Niveau : fr pour la France, dep pour un département.",
    "code": "Code du département, FR pour la France.",
    "nom": "Nom du territoire.",
    "type": "Identifiant du type de structure.",
    "structures": "Structures de ce type recensées (FINESS et ROR réunis).",
    "mesurables": "Structures où le répertoire permet la mesure : numéro FINESS propre, seule sous ce numéro dans sa "
                  "commune (colonnes declares_* renseignées dans lieux_soins.csv).",
    "avec_psychiatre": "Structures mesurables avec au moins un psychiatre déclaré à leur adresse (spécialité ordinale "
                       "de psychiatrie ou de psychiatrie de l'enfant et de l'adolescent).",
    "sans_aucun_des_trois": "Structures mesurables sans psychiatre, psychologue ni infirmier déclaré à leur adresse.",
    "avec_psychologue": "Structures mesurables avec au moins un psychologue déclaré à leur adresse.",
    "avec_infirmier": "Structures mesurables avec au moins un infirmier déclaré à leur adresse (sous-estimé, inscription "
                      "incomplète des infirmiers au RPPS).",
}
# colonnes du fichier des ménages sans voiture (maquette validée le 12 décembre 2026)
COLONNES_JEUNES = {
    "annee": "Année.",
    "classe_age": "Classe d'âge.",
    "personnes": "Personnes hospitalisées au moins une fois dans l'année, comptées une fois.",
    "taux_pour_100000": "Personnes hospitalisées pour 100 000 habitants du même âge.",
    "jeunes_2019": "Moins de 18 ans hospitalisés en 2019 ; vide quand Santé publique France masque l'effectif (1 à 4).",
    "taux_2019": "Taux brut pour 100 000 moins de 18 ans en 2019.",
    "evolution": "Évolution du taux de 2019 à la dernière année, en fraction (0,5 pour une hausse de 50 %) ; vide si non mesurée.",
    "q_bh": "Probabilité de l'écart au hasard (test binomial), corrigée par Benjamini-Hochberg sur les départements mesurés.",
    "lecture": "hausse ou baisse au-delà du hasard, gris quand l'écart peut tenir au hasard, nd quand l'évolution ne se mesure pas.",
    "lab": "Lieu de soins dont la distance médiane est croisée.",
    "n": "Départements comptés.",
    "rho": "Corrélation de rang (Spearman).",
    "q": "Probabilité corrigée par Benjamini-Hochberg sur les cinq distances.",
    "v": "Lecture selon la règle de lien du site.",
    "rho_p": "Corrélation de rang à densité de population égale.",
    "q_p": "Probabilité corrigée, à densité de population égale.",
    "v_p": "Lecture à densité de population égale.",
}
COLONNES_VICTIMES = {
    "niveau": "Niveau géographique (fr France, reg région, dep département, epci intercommunalité).",
    "code": "Code officiel du territoire (FR pour la France).",
    "nom": "Nom du territoire.",
    "annee": "Année d'enregistrement des faits.",
    "indicateur": "Identifiant de l'indicateur du catalogue (victimes de violences physiques intrafamiliales, hors cadre "
                  "familial, sexuelles, part des violences intrafamiliales).",
    "victimes": "Victimes enregistrées dans l'année (estimées en partie pour une intercommunalité, au dixième) ; pour la "
                "part, victimes de violences physiques intrafamiliales. Vide quand la valeur n'est pas montrée.",
    "denominateur": "Habitants d'après la base du SSMSI (population municipale de l'INSEE, de 2023 pour 2023 à 2025, "
                    "de 2017 pour Mayotte) ; pour la part, victimes de violences physiques, intrafamiliales et hors "
                    "cadre familial.",
    "valeur": "Victimes pour 1 000 habitants, ou part en %. Vide quand la valeur d'une intercommunalité n'est pas "
              "montrée.",
    "part_estimee": "Part des victimes de l'intercommunalité prêtée aux communes que le SSMSI ne diffuse pas (de 0 à 1).",
    "type": "Type de lieu d'aide (bav bureau d'aide aux victimes, cidf lieu de CIDFF, aav association d'aide aux "
            "victimes).",
    "code_commune": "Code de la commune du lieu (arrondissement ramené à sa commune).",
    "commune": "Nom de la commune du lieu.",
    "dep": "Code du département de la commune.",
    "date_annuaire": "Date de lecture de l'annuaire de l'administration.",
    "distance_mediane_km": "Distance médiane à vol d'oiseau des habitants au lieu d'aide le plus proche, en km.",
    "part_plus_20_km": "Part des habitants à plus de 20 km du lieu d'aide le plus proche (de 0 à 1).",
    "part_plus_30_km": "Part des habitants à plus de 30 km du lieu d'aide le plus proche (de 0 à 1).",
}

COLONNES_VOITURE = {
    "type": "Identifiant du type de structure.",
    "structure": "Type de structure.",
    "tranche": "Tranche du temps de route médian des habitants de la commune jusqu'à la structure la plus proche ; la "
               "dernière compte aussi les communes dont plus de la moitié des habitants est au-delà de 45 minutes.",
    "communes": "Communes de la tranche.",
    "menages": "Ménages (résidences principales) des communes de la tranche, recensement de 2023.",
    "menages_sans_voiture": "Ménages qui ne disposent d'aucune voiture.",
    "part_sans_voiture": "Part des ménages sans voiture, entre 0 et 1.",
    "part_80_ans_et_plus": "Part des habitants de 80 ans et plus, personnes vivant en établissement comprises, entre 0 et 1.",
}
COLONNES_PROFESSIONS = {   # fichiers des modes d'exercice (pipeline/modes_exercice.py, 17 décembre 2026)
    "series_drees_professions.csv": {
        "libelle": "Nom de la série de la DREES.",
        "professions": "Profession ou professions du site que la série couvre (« psychiatre + pedopsychiatre » : la "
                       "DREES compte la psychiatrie, psychiatres de l'enfant compris).",
        "mode": "Clé du mode d'exercice (ensemble, liberal_ou_mixte, liberal, mixte, salarie_hopital, autre_salarie).",
        "mode_drees": "Mode d'exercice tel que la DREES le nomme.",
        "libelle_mode": "Mode d'exercice tel que le site le nomme.",
        "definition": "Ce que le mode recouvre.",
        "annee": "Année ; les effectifs sont ceux du 1er janvier.",
        "effectif": "Personnes, d'après la DREES.",
        "champ": "Champ de la série de la DREES.",
        "fichier_drees": "Titre du classeur de la DREES.",
        "maj_source": "Date de mise à jour du classeur, d'après le site de la DREES.",
        "source": "Adresse du jeu de données de la DREES."},
    "combinaisons_modes.csv": {
        "prof": "Identifiant de la profession.",
        "combinaison": "Clé de la combinaison des modes déclarés (salarie_seul, liberal_seul, benevole_seul, "
                       "liberal_et_salarie, benevole_et_liberal, benevole_et_salarie, les_trois).",
        "libelle_combinaison": "Combinaison des modes déclarés, en clair ; « bénévole » est le mode « autre » du RPPS.",
        "plusieurs_modes": "Vrai quand la combinaison réunit plusieurs modes.",
        "personnes": "Personnes distinctes dont les activités en métropole et dans les DROM déclarent cette "
                     "combinaison de modes."},
    "parcours_etapes.csv": {
        "prof": "Identifiant de la profession.", "libelle": "Nom de la profession.",
        "ordre": "Rang de l'étape.",
        "etape": "Clé de l'étape (inscrits, avec_activite, france, avec_lieu, dans_densites).",
        "libelle_etape": "Étape, en clair.",
        "personnes": "Personnes distinctes à cette étape.",
        "ecartees": "Personnes écartées entre l'étape précédente et celle-ci (vide pour la première).",
        "raison": "Raison de l'écart."},
    "part_liberale_dep.csv": {
        "prof": "Identifiant de la profession.", "code": "Code du département.", "nom": "Nom du département.",
        "personnes": "Professionnels qui exercent dans le département (effectifs_dep_all.csv).",
        "dont_liberal": "Dont ceux qui y déclarent au moins une activité libérale (effectifs_dep_lib.csv).",
        "part_liberale": "Part des professionnels qui déclarent une activité libérale, entre 0 et 1 ; vide sous "
                         f"{config.PART_LIBERAL_EFFECTIF_MIN} professionnels."},
    "references_publiees.csv": {
        "prof": "Identifiant de la profession.",
        "serie": "Clé de la série (adeli_giredep, drees_tous_ages, estimation).",
        "libelle_serie": "Nom de la série, tel que la figure le montre.",
        "annee": "Année du chiffre.",
        "date_dans_l_annee": "Date dans l'année quand le document la donne, sinon « non précisée » (le point est "
                             "alors placé au milieu de l'année).",
        "valeur": "Chiffre publié, relu sur le document.",
        "champ": "Ce que le chiffre compte.",
        "organisme": "Organisme ou document qui publie le chiffre, en bref.",
        "annee_document": "Année de publication du document.",
        "source": "Document qui publie le chiffre.",
        "page": "Page du document.",
        "adresse": "Adresse du document.",
        "lu_le": "Date à laquelle le chiffre a été relu sur le document.",
        "reserve": "Réserve sur le chiffre, d'après le document ou la relecture."},
}
COLONNES_EQUIPES_ETAB = {
    "niveau": "Niveau : fr pour la ligne France, etablissement pour un établissement gestionnaire.",
    "ej": "Numéro FINESS de l'entité juridique actuelle de l'établissement, FR pour la France.",
    "nom": "Raison sociale de l'établissement d'après la SAE.",
    "annee_sae": "Année de la SAE (ligne France).",
    "etp_psychiatres": "Psychiatres salariés en équivalents temps plein déclarés à la SAE, ligne totale (psychiatrie "
                       "générale, infanto-juvénile et en milieu pénitentiaire), hors internes.",
    "etp_psychiatres_penitentiaire": "Dont psychiatrie en milieu pénitentiaire.",
    "psychiatres_rpps": "Psychiatres salariés distincts que le répertoire rattache à l'établissement par le numéro d'un "
                        "de ses sites (FINESS ou SAE) ; ligne France, chaque personne comptée une fois.",
    "psychiatres_dans_deux_etablissements_ou_plus": "Ligne France : personnes rattachées à deux établissements ou plus.",
    "personnes_par_temps_plein": "Psychiatres du répertoire rapportés aux temps plein de la SAE ; ligne France, valeur "
                                 "de l'établissement médian.",
    "personnes_par_temps_plein_q1": "Ligne France : premier quartile du rapport entre établissements.",
    "personnes_par_temps_plein_q3": "Ligne France : troisième quartile du rapport entre établissements.",
    "etablissements": "Ligne France : établissements qui déclarent des psychiatres salariés à la SAE.",
    "etablissements_sans_psychiatre_rpps": "Ligne France : établissements auxquels le répertoire ne rattache aucun "
                                           "psychiatre salarié.",
    "etp_etablissements_sans_psychiatre_rpps": "Ligne France : temps plein que ces établissements déclarent à la SAE.",
    "activites_site_hospitalier_sae": "Activités de ces psychiatres déclarées sous le numéro d'un site hospitalier "
                                      "déclaré à la SAE.",
    "activites_numero_propre_structure": "Activités déclarées sous le numéro propre d'un CMP, d'un CATTP ou d'un "
                                         "hôpital de jour.",
    "activites_numero_partage_structure": "Activités déclarées sous un numéro que plusieurs CMP, CATTP ou hôpitaux de "
                                          "jour partagent dans la même commune.",
    "activites_autre_site": "Activités déclarées sous un autre numéro.",
    "dep_siege": "Département où l'établissement exerce son activité, d'après la SAE.",
}


SECRET_PATIENTELE = "Vrai quand l'Assurance Maladie ne publie pas la valeur, moins de 5 libéraux (secret statistique)."


def section(p: Path, ctx: dict | None = None) -> list[str]:
    """Lignes du dictionnaire pour un fichier : son titre, sa description et le tableau de ses colonnes."""
    ctx = ctx or {}
    nom = re.sub(r"_odbl\.csv$", ".csv", p.name)
    desc = next((f(re.match(m, nom)) for m, f in FICHIERS if re.match(m, nom)), "Description manquante.")
    if p.name.endswith("_odbl.csv"):
        desc += (" Partie issue de données sous licence ODbL (Assurance Maladie), diffusée sous la même licence "
                 "(partage à l'identique).")
    local = dict(ctx)
    if p.name == "liste_indicateurs.csv":
        local.update(COLONNES_LISTE)
    if p.name == "rpps_equipes_structures.csv":
        local.update(COLONNES_EQUIPES)
    if p.name.startswith("gestes_jeunes_"):
        local.update(COLONNES_JEUNES)
        with open(p, encoding="utf-8-sig") as f:
            for c in f.readline().rstrip("\r\n").split(";"):
                m = re.fullmatch(r"(jeunes|taux)_(\d{4})", c)
                if m and c not in local:
                    local[c] = (f"Moins de 18 ans hospitalisés en {m.group(2)} ; vide quand l'effectif peut être "
                                "inférieur à 5, une valeur en ,5 contenant l'effectif masqué d'un sexe (1 à 4)."
                                if m.group(1) == "jeunes" else
                                f"Taux brut pour 100 000 moins de 18 ans en {m.group(2)} ; vide quand l'effectif peut "
                                "être inférieur à 5.")
    if nom.startswith("patientele_liberaux"):
        # la colonne « secret » de la patientèle a son seuil, 5 libéraux, pas celui des ALD (audit du 16 décembre 2026)
        local["secret"] = SECRET_PATIENTELE
    if p.name == "menages_sans_voiture_temps_route.csv":
        local.update(COLONNES_VOITURE)
    if p.name in ("victimes_enregistrees.csv", "lieux_aide_victimes.csv", "distances_aide_victimes.csv"):
        local.update(COLONNES_VICTIMES)
        if p.name == "lieux_aide_victimes.csv":
            local["nom"] = "Nom du lieu dans l'annuaire de l'administration (service ou association)."
    if p.name == "rpps_equipes_etablissements.csv":
        local.update(COLONNES_EQUIPES_ETAB)
    local.update(COLONNES_PROFESSIONS.get(p.name, {}))
    return _section_suite(p, desc, local)


def ecrire(out: Path, indicateurs=None):
    if indicateurs is None:
        indicateurs = [{"id": c[0], "label": c[1], "unite": c[2], "source": "INSEE"} for c in config.CONTEXTE]
    ctx = {d["id"]: f"{d['label']} ({d['unite']}), source {d['source']}."
           + (f" Publié pour les {', '.join(d['niveaux'])}, vide aux autres niveaux." if d.get("niveaux") else "")
           for d in indicateurs}
    L = ["# Dictionnaire des colonnes", "",
         "Tous les fichiers CSV utilisent le point-virgule comme séparateur et la virgule comme séparateur "
         "décimal, pour s'ouvrir directement dans un tableur.", ""]
    for p in sorted(out.glob("*.csv")):
        L += section(p, ctx)
    (out / "dictionnaire_des_colonnes.md").write_text("\n".join(L), encoding="utf-8")


def remplacer_section(md: str, p: Path) -> str:
    """Le dictionnaire d'une version déjà calculée, avec la section d'un fichier réécrite par la règle actuelle : une
    description corrigée paraît sur le site sans attendre le calcul suivant (distances par commune, 28 novembre 2026)."""
    m = re.search(rf"^## {re.escape(p.name)}\n.*?(?=^## |\Z)", md, flags=re.M | re.S)
    if not m or not p.exists():
        return md
    return md[:m.start()] + "\n".join(section(p)) + "\n\n" + md[m.end():].lstrip("\n")


# sections réécrites à la construction du site, la description du fichier ayant été corrigée après le calcul
SECTIONS_CORRIGEES = ("distances_lieux_communes.csv",)


def completer(dossier: Path) -> None:
    """Le dictionnaire d'une version, complété de la section de chaque fichier CSV qu'il ne décrit pas encore :
    population_concernee.csv, écrit après le dictionnaire, partait sans description (contrôle du 8 décembre 2026).
    Appelé avant toute archive des données, pour le site comme pour Zenodo."""
    md = dossier / "dictionnaire_des_colonnes.md"
    if not md.exists():
        return
    avant = md.read_text(encoding="utf-8")
    texte = avant
    for p in sorted(dossier.glob("*.csv")):
        texte = ajouter_section(texte, p)
    if texte != avant:
        md.write_text(texte, encoding="utf-8")


def ajouter_section(md: str, p: Path) -> str:
    """Le dictionnaire d'une version, complété de la section d'un fichier qu'il ne décrit pas encore, à sa place dans
    l'ordre des fichiers."""
    if f"## {p.name}\n" in md:
        return md
    bloc = "\n".join(section(p)) + "\n"
    titres = [(m.start(), m.group(1)) for m in re.finditer(r"^## (\S+)$", md, flags=re.M)]
    apres = next((pos for pos, nom in titres if nom > p.name), None)
    if apres is None:
        return md.rstrip("\n") + "\n\n" + bloc
    return md[:apres] + bloc + md[apres:]  # bloc finit déjà par une ligne vide


def _section_suite(p: Path, desc: str, local: dict) -> list[str]:
    """Suite de section : colonnes propres à certains fichiers, puis le tableau des colonnes."""
    L = []
    if p.name == "porte_offre.csv":
        local.update({"groupe": "Grand secteur d'exercice (libéral, hôpital public, privé, médico-social...).",
                      "classe": "Classe de densité de population de l'intercommunalité, ou Ensemble."})
    if p.name == "population_concernee.csv":
        desc = ("Distance à la structure de soins la plus proche, pour tous les habitants et pour le public que sert "
                "la structure (mères des enfants nés entre les deux derniers recensements pour la naissance et la "
                "petite enfance, moins de 15 ans pour l'enfance), par intercommunalité, département, région et pour "
                "la France, hors Mayotte, qui n'a pas de recensement.")
        local.update({
            "type": "Type de structure (identifiant du site, lieu_maternite, lieu_cmpp...).",
            "public": "Identifiant du public concerné (naissances, moins_15...).",
            "libelle_public": "Nom du public concerné, avec la période pour les naissances.",
            "distance_mediane_km_public": "Distance médiane à vol d'oiseau du public concerné à la structure la plus "
                                          "proche, en km, depuis le centre de sa commune (INSEE, communes).",
            "part_plus_30_km_public": "Part du public concerné à plus de 30 km de la structure la plus proche.",
            "part_plus_30_km": "Part des habitants à plus de 30 km de la structure la plus proche.",
            "communes": "Nombre de communes du territoire qui comptent des habitants.",
            "population_public": "Effectif du public concerné dans le territoire (INSEE, communes ; naissances "
                                 "cumulées sur la période pour les mères)."})
    if p.name == "distances_lieux_communes.csv":
        # case vide : type absent du territoire, ou distance masquée par les manques de la SAE
        # (lieux.masquer_distances_communes), à ne pas lire comme « aucune structure » (28 novembre 2026)
        desc = ("Distance à vol d'oiseau du centre de chaque commune à la structure de soins la plus proche de chaque "
                "type recensé presque partout. Une case vide ne veut pas dire qu'il n'y a aucune structure : la "
                "distance n'est pas publiée quand le territoire de la commune (Hexagone, Corse ou département "
                "d'outre-mer) n'en compte aucune de ce type, ou quand FINESS et le ROR inscrivent, dans son "
                "département, moins de la moitié des structures de ce type que la SAE déclare.")
        with open(p, encoding="utf-8-sig") as f:
            for c in f.readline().rstrip("\r\n").split(";"):
                if c.startswith("dist_lieu_"):
                    local[c] = ("Distance à vol d'oiseau, en km, du centre de la commune à la structure de ce type la "
                                "plus proche. Vide quand elle n'est pas publiée (type absent du territoire, ou moins "
                                "de la moitié des structures de la SAE inscrites dans FINESS et le ROR du "
                                "département), ce qui ne veut pas dire qu'il n'y a aucune structure.")
    if p.name == "secteurs_psychiatrie.csv":
        local.update({"commune": "Code de la commune actuelle (code officiel géographique) rattachée au secteur.",
                      "type": "Type de secteur dans l'arrêté (G psychiatrie générale, I psychiatrie infanto-juvénile)."})
    if p.name == "libelles.csv":
        desc = "Table de correspondance entre libellés officiels et libellés d'affichage."
        local.update({"source": "Nomenclature d'origine.", "code": "Code dans la nomenclature, s'il existe.",
                      "libelle_origine": "Libellé officiel de la nomenclature.",
                      "libelle_affichage": "Libellé affiché au lecteur.",
                      "statut": "Statut de validation.", "remarque": "Justification ou point de vigilance."})
    with open(p, encoding="utf-8-sig") as f:
        cols = f.readline().rstrip("\r\n").split(";")
    L += [f"## {p.name}", "", desc, "", "| Colonne | Description |", "|---|---|"]
    if p.name.startswith("correlations_professions_"):
        L += [f"| `{cols[0]}` | Identifiant de la profession en ligne. |",
              "| `<profession>` | Corrélation de rang de Spearman entre la densité de la profession en ligne et "
              "celle de la profession en colonne. |", ""]
        return L
    vus = set()
    for c in cols:
        d = _decrire_colonne(c, local)
        cle = re.sub(r"^(n|densite)_.+$", r"\1_*", c) if c not in local and re.match(r"^(n|densite)_(?!pop$|nationale$|mediane$|agregee$)", c) else c
        if cle in vus:
            continue
        vus.add(cle)
        if cle != c:
            c, d = cle.replace("*", "<profession>"), d.replace(f"« {c.split('_', 1)[1]} »", "<profession>")
        L.append(f"| `{c}` | {d} |")
    L.append("")
    return L
