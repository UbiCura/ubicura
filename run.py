"""Point d'entrée.  python run.py            exécution complète
                   python run.py --hors-ligne   réutilise les fichiers déjà téléchargés
                   python run.py --rafraichir   force le retéléchargement
                   python run.py --inspecter    affiche les colonnes des fichiers téléchargés
                   python run.py --sans-spatial saute le calcul des voisinages (plus rapide)
                   python run.py --verifier     demande à chaque producteur si une nouvelle version existe, sans rien
                                                télécharger (code de sortie 0 à jour, 10 à mettre à jour, 20 incomplet)"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

from pipeline import analyses, build, concordance, config, evolution, export, lieux, mises_a_jour, site
from pipeline.sources import (acces_route, ameli, ameli_acces, ameli_ald, apl, caf, drees_demographie, drees_isd, sae, complements,
                              has_certification, has_essms, sirene, finess, insee, gestes_jeunes, insee_estimations, odisse, optionnels,
                              referentiel, ror, rpps)
from pipeline.util import JOURNAL, detecter_separateur, premiere_ligne


def inspecter():
    for p in sorted(config.BRUT.glob("*")):
        if p.suffix in (".txt", ".csv"):
            enc = "latin-1" if "historique" in p.name else "utf-8-sig"
            l = premiere_ligne(p, enc)
            print(f"\n{p.name}  ({p.stat().st_size / 1e6:.0f} Mo, séparateur « {detecter_separateur(l)} »)")
            for c in l.split(detecter_separateur(l)):
                print("   ", c)


def main(argv=None):
    a = argparse.ArgumentParser(description="Collecte et analyse de l'offre de soins en France")
    a.add_argument("--hors-ligne", action="store_true")
    a.add_argument("--rafraichir", action="store_true")
    a.add_argument("--inspecter", action="store_true")
    a.add_argument("--sans-spatial", action="store_true")
    a.add_argument("--date", help="date à utiliser pour le dossier de résultats (AAAA-MM-JJ)")
    a.add_argument("--sans-pdf", action="store_true", help="ne pas imprimer les rapports en PDF")
    a.add_argument("--verifier", action="store_true",
                   help="vérifier auprès des producteurs si une source a changé, sans rien télécharger")
    a.add_argument("--brouillons", action="store_true",
                   help="exécution locale de contrôle avec les descripteurs en brouillon, résultats dans "
                        "resultats/brouillons/, sans site ni journal des mises à jour, jamais publiée")
    args = a.parse_args(argv)
    if args.brouillons:
        # un brouillon ne doit jamais atteindre une version publiable (décision du 29 octobre 2026), d'où un dossier
        # de résultats à part, que la publication et le site ne lisent pas
        import os
        from pipeline import photographies
        os.environ["OFFRE_SOINS_BROUILLONS"] = "1"
        config.RESULTATS = config.RESULTATS / "brouillons"
        photographies.DOSSIER = config.RESULTATS / "historique" / "photographies"
    for d in (config.BRUT, config.INTER, config.RESULTATS):
        d.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s",
                        handlers=[logging.StreamHandler(sys.stdout),
                                  logging.FileHandler(config.DONNEES / "execution.log", encoding="utf-8")])
    if args.inspecter:
        inspecter()
        return
    if args.verifier:
        from pipeline import verification
        sys.exit(verification.afficher(verification.verifier()))
    with verrou_execution():
        executer(args)


def verrou_execution():
    """Une seule exécution à la fois. Deux exécutions simultanées (tâche planifiée et exécution lancée à la main, le
    29 octobre 2026) écrivent dans le même dossier de résultats et l'une peut lire une source que l'autre est en train
    de remplacer. Le verrou d'une exécution arrêtée net (processus disparu) est repris."""
    import contextlib
    import os
    from pipeline import util
    f = config.DONNEES / "execution.verrou"

    @contextlib.contextmanager
    def tenir():
        autre = util.execution_en_cours(exclure_pid=os.getpid())
        if autre:
            logging.error("Une autre exécution est en cours (processus %s, verrou %s). Attendre qu'elle se "
                          "termine, puis relancer.", autre, f)
            sys.exit(3)
        f.write_text(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%S')}", encoding="utf-8")
        try:
            yield
        finally:
            f.unlink(missing_ok=True)
    return tenir()


def executer(args):
    t0 = time.time()
    hl, rf = args.hors_ligne, args.rafraichir
    # chronométrage de chaque étape (point 2, 6 décembre 2026) : un tour après chacune, sans rien déplacer
    from pipeline.chrono import Chrono
    chrono = Chrono("calcul")

    ref = referentiel.charger(hl, rf)
    chrono.tour("référentiel")
    fichiers = rpps.telecharger_tout(hl, rf)
    act, professions = rpps.lire_activites(fichiers, ref)
    act.to_parquet(config.INTER / "rpps_activites.parquet", index=False)
    ids_psy = set(act.loc[act["prof"] == "psychologue", "id"])
    diplomes = rpps.diplomes_psychologues(fichiers, ids_psy)
    chrono.tour("RPPS")
    fin = finess.charger(hl, rf)
    chrono.tour("FINESS")
    ins = insee.charger(ref, hl, rf)
    chrono.tour("INSEE")
    # bases complémentaires (descripteurs versionnés dans complements/) et Assurance Maladie ; les descripteurs de la
    # voie légère rangent leurs séries, repères nationaux, dérivés et questions préparées dans extras (30 octobre 2026)
    extras = {}
    ctx, indicateurs = complements.charger(ref, ins["contexte"] if ins else None, hl, rf, extras=extras)
    chrono.tour("bases complémentaires")
    am = ameli.charger(ref, hl, rf)
    chrono.tour("Assurance Maladie")
    spf = odisse.charger(hl, rf, ref)
    jeunes = gestes_jeunes.charger(hl, rf)
    chrono.tour("Santé publique France")
    acc = ameli_acces.charger(ref, hl, rf)
    chrono.tour("Assurance Maladie, accès aux soins")
    isd = drees_isd.charger(hl, rf)
    chrono.tour("DREES, indicateurs de santé")
    hop = sae.charger(ref, ctx.get("dep"), hl, rf)
    chrono.tour("SAE")
    ald = ameli_ald.charger(hl, rf)
    chrono.tour("affections de longue durée")
    allo = caf.charger(ref, hl, rf)
    chrono.tour("CAF")
    # victimes de violences enregistrées (SSMSI) et lieux d'aide aux victimes (DILA), maquette validée le 18 décembre
    # 2026 : départements et régions, intercommunalités estimées, distance au lieu d'aide le plus proche
    from pipeline import victimes, zone
    from pipeline.sources import aide_victimes, ssmsi
    try:
        vict = victimes.calculer(ssmsi.charger(hl, rf), aide_victimes.charger(hl, rf), ref,
                                 zone.centres(config.BRUT, config.INTER))
    except Exception as e:  # noqa: BLE001
        vict = None
        JOURNAL.note("Victimes de violences enregistrées et lieux d'aide", "erreur", str(e)[:300])
    chrono.tour("SSMSI et lieux d'aide aux victimes")
    # séries de la DREES (tableau de concordance, évolution), lues avant les analyses, et part des 60 ans et plus des
    # professionnels par département tirée des mêmes classeurs (28 octobre 2026)
    series = drees_demographie.charger(hl, rf)
    age = drees_demographie.ages(dict(zip(professions["id"], professions["famille"])))
    chrono.tour("séries de la DREES")
    for src in (am, spf, acc, isd, hop, ald, allo, age, vict):
        if src:
            for niv, t in src["contexte"].items():
                ctx[niv] = ctx[niv].join(t, how="left") if niv in ctx else t
            indicateurs += src["defs"]
    contexte = {"contexte": ctx, "millesimes": ins["millesimes"] if ins else {}, "indicateurs": indicateurs,
                "ameli": am, "odisse": spf, "ameli_acces": acc, "drees_isd": isd, "sae": hop, "ald": ald, "caf": allo,
                "age": age, "complements": extras, "gestes_jeunes": jeunes, "victimes": vict} if (ins or indicateurs) else None
    # temps de trajet par la route (INSEE) et accessibilité officielle (DREES), pour situer nos distances
    externes = {"acces_route": acces_route.charger(ref, hl, rf), "apl": apl.charger(ref, hl, rf)}
    if contexte:
        contexte.update(externes)
    voisins = None if args.sans_spatial else optionnels.voisinages(ref, hl, rf)
    offres = optionnels.offres_france_travail(ref, hl)
    chrono.tour("accès, voisinages, offres d'emploi")
    # lieux de soins, FINESS et ROR réunis sans double compte (version 2, 12 octobre 2026)
    lieux_res = lieux.calculer(ror.charger(hl, rf), fin, act, ref, voisins, hl,
                               has_certification.charger(hl, rf), sirene.charger(hl, rf), has_essms.charger(hl, rf))
    chrono.tour("structures de soins")
    # types recoupés par la SAE, territoires où les bases en inscrivent moins de la moitié, distances et taux retirés
    # avec leur limite (audit des chiffres du 30 octobre 2026)
    if lieux_res:
        lieux_res["manques_sae"] = lieux.manques_sae(lieux_res, hop, ref)
        _manques = lieux.masquer_manques(lieux_res, ref)
        if _manques:
            from pipeline import limites as _lim
            _lim.completer(_manques["limites"])
            config.LIMITES_ALIAS.update(_manques["alias"])
            config.LIMITES_COURT.update({k: L["court"] for k, L in _manques["limites"].items() if L.get("court")})
    if lieux_res and ins and ins.get("publics") is not None:
        # population concernée (chantier du 9 novembre 2026), avant les indicateurs des structures, qui en reprennent les distances
        try:
            lieux_res["millesime_naissances"] = (ins.get("millesimes") or {}).get("naissances")
            lieux_res["periode_naissances"] = (ins.get("periodes") or {}).get("naissances")
            lieux_res["millesimes_insee"] = ins.get("millesimes") or {}
            lieux_res["population_concernee"] = lieux.population_concernee(lieux_res, ref, ins["publics"])
        except Exception as e:  # noqa: BLE001
            logging.exception("population concernée")
            JOURNAL.note("Population concernée", "erreur", str(e)[:300])
    # lieux pour 100 000 habitants et distances, ajoutés aux indicateurs de contexte pour être croisés
    src_lieux = lieux.indicateurs(lieux_res, ref, ctx) if contexte else None
    if src_lieux:
        for niv, t in src_lieux["contexte"].items():
            ctx[niv] = ctx[niv].join(t, how="left") if niv in ctx else t
        indicateurs += src_lieux["defs"]
    # indicateurs dérivés des descripteurs, une fois toutes les sources réunies, et limites des descripteurs versées à
    # côté de config.LIMITES pour être montrées avec la donnée
    if extras.get("derives"):
        indicateurs += complements.deriver(ctx, extras["derives"], indicateurs)
    _lim_c, _court_c = complements.limites(indicateurs)
    if _lim_c:
        from pipeline import limites as _lim
        _lim.completer(_lim_c)
        config.LIMITES_COURT.update({k: v for k, v in _court_c.items() if k not in config.LIMITES_COURT})
    if lieux_res and "epci" in ctx and "revenu_median" in ctx["epci"]:
        lieux_res["escalier"] = lieux.escalier_distances(lieux_res, ref, ctx["epci"]["revenu_median"])
        lieux_res["inegalites"] = lieux.inegalites_distances(lieux_res, ref, ctx["epci"],
                                                             np.random.default_rng(config.GRAINE))
    if lieux_res:
        # sensibilité au niveau de confirmation, charge par CMP (SAE), zones d'éloignement (15 octobre 2026)
        from pipeline import structures_analyses
        structures_analyses.appliquer_tout(lieux_res, ref, (voisins or {}).get("centres"), ctx if contexte else None,
                                           voisins, hop, np.random.default_rng(config.GRAINE))
        lieux_res["concordance_sae"] = lieux.concordance_sae(lieux_res, hop, ref)
        lieux_res["concordance_etablissements"] = lieux.concordance_etablissements(lieux_res, hop, fin)
        # psychiatres salariés du répertoire rapprochés de la SAE établissement par établissement, sur la même
        # extraction que les colonnes declares_* (validé le 11 décembre 2026)
        try:
            lieux_res["equipes_etablissements"] = structures_analyses.equipes_etablissements(lieux_res, act, hop, fin)
        except Exception as e:  # noqa: BLE001
            logging.exception("équipes des établissements")
            JOURNAL.note("Structures de soins, équipes des établissements", "erreur", str(e)[:300])
        from pipeline import confirmation
        lieux_res["lieux"] = confirmation.confirmer_par_sae(lieux_res["lieux"], lieux_res["concordance_etablissements"],
                                                            hop)
        # à confirmer (pas encore cherchée) ou non confirmée (cherchée sans source, demande envoyée), après la SAE pour
        # qu'un recoupement l'emporte (décision du 18 novembre 2026)
        import pandas as pd
        f_dem = config.RACINE / "contenus" / "demandes_confirmation.csv"
        lieux_res["lieux"] = confirmation.non_confirmer(
            lieux_res["lieux"], pd.read_csv(f_dem, sep=";", dtype=str).fillna("") if f_dem.exists() else None)
        lieux_res["concordance_cattp"] = lieux.concordance_cattp(lieux_res, hop, ref)
        lieux.controle_route_cmp(externes.get("acces_route"), lieux_res, ref)
        # sectorisation psychiatrique des arrêtés des ARS reçus, CMP confrontés aux secteurs (29 octobre 2026)
        try:
            from pipeline import sectorisation as secto
            lieux_res["sectorisation"] = secto.appliquer(ref, lieux_res["lieux"])
        except Exception as e:  # noqa: BLE001
            logging.exception("sectorisation")
            JOURNAL.note("Sectorisation psychiatrique", "erreur", str(e)[:300])

    chrono.tour("analyses des structures")
    act, professions = build.perimetre_elargi(act, fin, professions)
    agg = build.agreger(act, ref, fin, lieux_res)
    if lieux_res:
        # double éloignement, sans professionnel déclaré et loin d'une structure (besoin des effectifs agrégés)
        try:
            lieux_res["double_eloignement"] = structures_analyses.double_eloignement(agg, lieux_res, ref)
        except Exception as e:  # noqa: BLE001
            logging.exception("double éloignement")
            JOURNAL.note("Structures de soins, double éloignement", "erreur", str(e)[:300])
    # précisions des spécialités surtout salariées, calculées sur cette exécution (version 2, 11 octobre 2026)
    from pipeline import limites as _limites
    _spec = _limites.specialites_salariees(agg.national, professions)
    _limites.completer(_spec)
    JOURNAL.controle("Spécialités médicales dont moins d'un tiers des médecins exercent en libéral",
                     ", ".join(L["nom"].split(",")[0] for L in _spec.values()) or "aucune")
    chrono.tour("agrégation")
    R = analyses.tout(agg, ref, ctx if contexte else None, voisins, offres, externes,
                      questions=extras.get("questions", []),
                      libelles=dict(zip(professions["id"], professions["libelle"])))
    chrono.tour("analyses")
    # effectifs rapprochés des séries publiées par la DREES (tableau de concordance, séries lues plus haut)
    R.update(concordance.calculer(agg, series))
    chrono.tour("concordance")
    # évolution de l'offre sur dix ans, séries de la DREES et populations annuelles de l'INSEE
    R.update(evolution.calculer(series, insee_estimations.charger(hl, rf), ref))
    chrono.tour("évolution")
    # ce qui a changé depuis l'exécution précédente (jeux de données, effectifs, site), avant l'écriture du journal
    # (pas pour une exécution de contrôle des brouillons, qui ne doit rien laisser dans l'historique publié)
    journal_avant = mises_a_jour.lire()
    try:
        if not args.brouillons:
            mises_a_jour.consigner(args.date or date.today().isoformat(), agg.national,
                                   dict(zip(professions["id"], professions["libelle"])))
    except Exception as e:  # noqa: BLE001
        logging.exception("journal des mises à jour")
        JOURNAL.note("Journal des mises à jour", "erreur", str(e)[:300])
    if lieux_res:
        # distances des communes des départements sans mesure, retirées une fois faites les analyses nationales
        lieux.masquer_distances_communes(lieux_res, ref)
    try:
        out = export.ecrire(agg, ref, professions, contexte, R, diplomes, jour=args.date)
    except BaseException:
        # une exécution arrêtée avant d'avoir écrit sa version ne laisse pas d'entrée dans le journal des
        # mises à jour (calcul complet arrêté le 3 décembre 2026)
        if not args.brouillons:
            mises_a_jour.restaurer(journal_avant)
        raise
    chrono.tour("écriture des résultats")
    # professions selon la source, l'année et le mode d'exercice (partie de fiche validée le 17 décembre 2026) : séries
    # de la DREES par mode, combinaisons des modes du RPPS, parcours dans l'ordre des figures, part de libéraux par
    # département et table des références publiées, écrits après les résultats dont ils sont tirés, puis décrits
    try:
        from pipeline import dictionnaire
        if config.PARTIE_PROFESSIONS:
            from pipeline import modes_exercice
            modes_exercice.ecrire(Path(out), act=act, hors_ligne=args.hors_ligne)
        dictionnaire.completer(Path(out))
        # les contrôles de cette étape rejoignent le journal de la version, écrit avec les résultats
        import json
        (Path(out) / "journal.json").write_text(json.dumps(JOURNAL.to_dict(), ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        logging.exception("modes d'exercice")
        JOURNAL.note("Modes d'exercice des professions", "erreur", str(e)[:300])
    # en brouillon tant que l'auteur n'a pas validé la présentation (config.POPULATION_CONCERNEE_PUBLIEE)
    pc_ = (lieux_res or {}).get("population_concernee")
    if pc_ is not None and not pc_.empty and (args.brouillons or config.POPULATION_CONCERNEE_PUBLIEE):
        pc_.to_csv(Path(out) / "population_concernee.csv", sep=";", decimal=",", index=False, encoding="utf-8-sig")
        # écrit après le dictionnaire des colonnes : sa section y est ajoutée, pour l'archive comme pour le site
        from pipeline import dictionnaire
        dictionnaire.completer(Path(out))
    try:
        if args.brouillons:
            logging.info("Exécution de contrôle des brouillons, site non construit, résultats dans %s", out)
        else:
            dossier_site = site.construire(pdf=not args.sans_pdf)
            logging.info("Site écrit dans %s, ouvrez %s", dossier_site, dossier_site / "index.html")
    except Exception as e:  # noqa: BLE001
        logging.exception("site")
        JOURNAL.note("Site statique", "erreur", str(e)[:300])
    chrono.tour("site")
    logging.info("Terminé en %.0f s. Ouvrez %s", time.time() - t0, out / "rapport.md")
    erreurs = [e for e in JOURNAL.entrees if e.statut == "erreur"]
    if erreurs:
        logging.warning("%d source(s) en erreur, voir le rapport : %s", len(erreurs), ", ".join(e.source for e in erreurs))


if __name__ == "__main__":
    main()
