"""Nouvelles versions des trois dépôts Zenodo (données, rapport santé mentale, rapport santé), par l'API de Zenodo et la
clé d'accès personnelle (tutoriel 07).

    python outils\\zenodo.py cle          saisit la clé d'accès, la teste et la range dans le gestionnaire
                                         d'identifiants de Windows (jamais dans un fichier ni dans le dépôt)
    python outils\\zenodo.py verifier     connexion et état des trois dépôts, sans rien modifier
    python outils\\zenodo.py preparer     prépare un brouillon de nouvelle version de chaque dépôt avec les fichiers
                                         de la dernière version (option --version AAAA-MM-JJ), sans le publier
    python outils\\zenodo.py publier      publie les trois brouillons après confirmation (une publication est
                                         définitive)
    python outils\\zenodo.py abandonner   supprime les brouillons préparés, rien n'est publié
    python outils\\zenodo.py annoter      ajoute une mention en tête de la description d'une version déjà publiée
                                         (par exemple pour renvoyer vers la version qui la corrige), après
                                         confirmation
    python outils\\zenodo.py constater    lit la dernière version publiée de chaque dépôt et met à jour la version
                                         archivée citée par le site (codes de sortie 0 rien de nouveau, 10 nouvelle
                                         version archivée, 20 vérification impossible) ; refait aussi le relevé des
                                         versions de la page « Citer et réutiliser »
    python outils\\zenodo.py versions     refait seul ce relevé public (sans clé), donnees/zenodo_versions.json
    python outils\\zenodo.py rappel       rappel trimestriel pour la tâche planifiée (code 10 quand il est temps
                                         d'archiver une version, au plus une fois par semaine)

API dite « héritée » de Zenodo (https://developers.zenodo.org/, relue le 10 octobre 2026), points d'entrée
/api/deposit/depositions, action newversion, envoi des fichiers dans le « bucket » du brouillon, action publish. Zenodo
annonce qu'elle sera remplacée un jour sans date ni point d'entrée de remplacement. Si elle change, le script s'arrête
avec la réponse de Zenodo et rien n'est publié. Droits de la clé, deposit:write et deposit:actions.

Le dossier donnees\\zenodo\\AAAA-MM-JJ\\ garde les fichiers déposés. L'état est dans donnees\\zenodo.json, dont la
version archivée est lue par config.VERSION_ZENODO.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import hashlib
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
from pipeline import config  # noqa: E402
from outils import identifiants  # noqa: E402

API = "https://zenodo.org/api"
CIBLE_CLE = "Ubi Cura, Zenodo"            # nom de la clé dans le gestionnaire d'identifiants de Windows
ETAT = config.DONNEES / "zenodo.json"
DOSSIER = config.DONNEES / "zenodo"
DEPOTS = {"donnees": config.DOI_DONNEES, **config.DOI_RAPPORTS}
JOURS_RAPPEL = 91                         # une version archivée par trimestre (choix du 10 octobre 2026)
NOMS = {"donnees": "données", "sante-mentale": "rapport santé mentale", "sante": "rapport santé"}


class Arret(Exception):
    """Arrêt propre, avec un message pour l'auteur."""


# ---------------------------------------------------------------- gestionnaire d'identifiants de Windows
def lire_cle() -> str | None:
    return identifiants.lire(CIBLE_CLE)


def ecrire_cle(cle: str) -> None:
    erreur = identifiants.ecrire(CIBLE_CLE, cle, "zenodo.org", "Clé d'accès personnelle à l'API de Zenodo, tutoriel 07")
    if erreur:
        raise Arret(f"la clé n'a pas pu être rangée dans le gestionnaire d'identifiants (erreur Windows {erreur})")


# ---------------------------------------------------------------- appels à l'API
class Zenodo:
    def __init__(self, cle: str):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {cle}"

    def appel(self, methode: str, url: str, attendu=(200, 201, 202, 204), **kw) -> requests.Response:
        url = url if url.startswith("http") else API + url
        # délai lu une fois : retiré de kw au premier essai, il retombait à 120 s aux suivants
        delai = kw.pop("timeout", 120)
        for essai in range(4):
            try:
                r = self.s.request(methode, url, timeout=delai, **kw)
            except requests.RequestException as e:
                if essai == 3:
                    raise Arret(f"Zenodo ne répond pas ({e.__class__.__name__}). Réessayer plus tard.") from e
                time.sleep(15)
                continue
            if r.status_code in (429, 500, 502, 503, 504) and essai < 3:
                time.sleep(30 if r.status_code == 429 else 15)
                continue
            if r.status_code in (401, 403):
                raise Arret("Zenodo refuse la clé d'accès (code %d). Elle est peut-être expirée ou révoquée, ou il lui "
                            "manque les droits deposit:write et deposit:actions. En créer une nouvelle (tutoriel 07, "
                            "partie A) puis lancer python outils\\zenodo.py cle." % r.status_code)
            if r.status_code not in attendu:
                raise Arret(f"réponse inattendue de Zenodo à {methode} {url.replace(API, '')} (code {r.status_code}), "
                            f"{r.text[:400]}")
            return r
        raise Arret("Zenodo ne répond pas. Réessayer plus tard.")

    def depots(self) -> list[dict]:
        """Toutes les versions de tous les dépôts du compte, publiées ou en brouillon."""
        tout, page = [], 1
        while True:
            lot = self.appel("GET", "/deposit/depositions",
                             params={"all_versions": "true", "size": 25, "page": page}).json()
            tout += lot
            if len(lot) < 25:
                return tout
            page += 1


def concept(doi: str) -> str:
    """Identifiant Zenodo du DOI général (10.5281/zenodo.23264933 donne 23264933)."""
    return doi.rsplit(".", 1)[1]


def etat_depots(z: Zenodo) -> dict:
    """Pour chaque dépôt, sa dernière version publiée et son brouillon de nouvelle version s'il en a un."""
    tous = z.depots()
    sortie = {}
    for cle, doi in DEPOTS.items():
        lies = [d for d in tous if str(d.get("conceptrecid")) == concept(doi)]
        publiees = sorted((d for d in lies if d.get("submitted")), key=lambda d: d["id"])
        brouillons = [d for d in lies if not d.get("submitted")]
        if not publiees:
            raise Arret(f"aucune version publiée trouvée pour le dépôt {NOMS[cle]} (DOI {doi}) sur ce compte Zenodo")
        # un brouillon créé par l'interface récente de Zenodo n'est pas toujours dans la liste de l'ancienne : on le
        # retrouve par le numéro noté à la préparation (donnees/zenodo.json, 21 novembre 2026)
        if not brouillons:
            bid = ((lire_etat().get("brouillons") or {}).get(cle) or {}).get("id")
            if bid:
                try:
                    d = z.appel("GET", f"/deposit/depositions/{bid}").json()
                    if not d.get("submitted") and str(d.get("conceptrecid")) == concept(doi):
                        brouillons = [d]
                except Arret:
                    pass
        sortie[cle] = {"derniere": publiees[-1], "brouillon": brouillons[0] if brouillons else None}
    return sortie


def nouvelle_version(z: "Zenodo", derniere: dict) -> dict:
    """Brouillon de nouvelle version. L'ancienne interface (actions/newversion) répond depuis le 21 novembre 2026
    « Please remove all files first » sans brouillon existant : on passe alors par l'interface récente
    (POST /records/{id}/versions), dont le brouillon se lit ensuite par l'ancienne, DOI réservé compris."""
    try:
        r = z.appel("POST", f"/deposit/depositions/{derniere['id']}/actions/newversion").json()
        return z.appel("GET", r["links"]["latest_draft"]).json()
    except Arret as err:
        if "remove all files" not in str(err):
            raise
    n = z.appel("POST", f"/records/{derniere['id']}/versions").json()
    d = z.appel("GET", f"/deposit/depositions/{n['id']}").json()
    if not (d["metadata"].get("prereserve_doi") or {}).get("doi"):
        # DOI réservé par l'interface récente, s'il ne l'est pas d'office
        z.appel("POST", f"/records/{n['id']}/draft/pids/doi")
        d = z.appel("GET", f"/deposit/depositions/{n['id']}").json()
    return d


def lire_etat() -> dict:
    e = config.DONNEES / "zenodo.json"          # relu à chaque appel (les tests changent config.DONNEES)
    return json.loads(e.read_text(encoding="utf-8")) if e.exists() else {}


def ecrire_etat(etat: dict) -> None:
    (config.DONNEES / "zenodo.json").write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding="utf-8")


def md5(f: Path) -> str:
    h = hashlib.md5()
    with open(f, "rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def connexion() -> Zenodo:
    cle = lire_cle()
    if not cle:
        raise Arret("aucune clé d'accès Zenodo dans le gestionnaire d'identifiants de Windows. Suivre le tutoriel 07, "
                    "parties A et B.")
    return Zenodo(cle)


def date_version(etiquette: str) -> str:
    """Date ISO d'une étiquette de version Zenodo. Une version corrective publiée le jour même d'une autre porte
    l'étiquette « AAAA-MM-JJ (version corrigée) » (30 octobre 2026), elle reste la version de ce jour pour le site."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})", etiquette or "")
    return m.group(1) if m else etiquette


def version_du_depot(d: dict) -> str:
    """Champ Version du dépôt, sinon sa date de publication (champ Version laissé vide sur les premières versions du
    9 octobre 2026)."""
    m = d.get("metadata") or {}
    return m.get("version") or m.get("publication_date") or "sans numéro"


def _ligne(texte: str) -> str:
    """Texte échappé, adresses DOI rendues cliquables."""
    corps = html.escape(texte.strip(), quote=False)
    return re.sub(r"(https://doi\.org/[^\s<]*[^\s<.,;)])", r'<a href="\1">\1</a>', corps)


def paragraphe(titre: str, texte: str) -> str:
    """Paragraphe de description Zenodo, titre en gras. Sur plusieurs lignes, la première suit le titre, une ligne
    qui commence par « - » est un point de liste, les autres lignes sont des intertitres en italique : la liste des
    corrections d'une version se lit d'un coup d'œil (demande du 17 novembre 2026)."""
    lignes = [l for l in texte.splitlines() if l.strip()]
    if not lignes:
        return f"<p><strong>{titre}.</strong></p>"
    morceaux, liste = [f"<p><strong>{titre}.</strong> {_ligne(lignes[0])}</p>"], []
    for l in lignes[1:] + [None]:
        if l is not None and l.lstrip().startswith("- "):
            liste.append(f"<li>{_ligne(l.lstrip()[2:])}</li>")
            continue
        if liste:
            morceaux.append("<ul>" + "".join(liste) + "</ul>")
            liste = []
        if l is not None:
            morceaux.append(f"<p><em>{_ligne(l)}</em></p>")
    return "\n".join(morceaux)


def sans_paragraphe(description: str, titre: str) -> str:
    """Retire le paragraphe « titre » avec ses listes et ses intertitres en italique."""
    return re.sub(rf"<p>\s*<strong>{re.escape(titre)}\.</strong>.*?</p>\s*(?:(?:<ul>.*?</ul>|<p>\s*<em>.*?</p>)\s*)*",
                  "", description or "", flags=re.S)


def avec_paragraphe(description: str, titre: str, texte: str) -> str:
    """Description avec le paragraphe « titre » en tête, à la place d'un paragraphe de même titre déjà présent."""
    return paragraphe(titre, texte) + "\n" + sans_paragraphe(description, titre)


def lien_donnees(meta: dict, doi: str) -> list:
    """Liens de la version d'un rapport (related_identifiers de Zenodo) : le rapport est tiré de la version des données
    déposée avec lui (relation DataCite « isDerivedFrom »), qui remplace le lien d'une version précédente. Les autres
    liens sont gardés (rapport Zenodo du 30 octobre 2026, partie 3.3)."""
    autres = [r for r in (meta.get("related_identifiers") or []) if r.get("relation") != "isDerivedFrom"]
    return autres + [{"identifier": doi, "relation": "isDerivedFrom", "resource_type": "dataset", "scheme": "doi"}]


def doi_donnees_remplace(description: str, ids_donnees: set[str], doi: str) -> str:
    """Le lien « Les données de cette version sont archivées à part » d'un rapport pointe vers la version des données
    déposée avec lui (il pointait vers la première version, celle du 9 octobre 2026, jusqu'au 29 octobre 2026)."""
    return re.sub(r"10\.5281/zenodo\.(\d+)", lambda m: doi if m.group(1) in ids_donnees else m.group(0),
                  description or "")


# ---------------------------------------------------------------- commandes
def cmd_cle(_args) -> int:
    print("Colle la clé d'accès créée sur Zenodo, puis appuie sur Entrée. Rien ne s'affiche pendant la saisie, c'est "
          "normal.")
    cle = getpass.getpass("Clé d'accès Zenodo : ").strip()
    if len(cle) < 20:
        raise Arret("la clé saisie est trop courte. Recommencer en collant la clé entière (clic droit dans la fenêtre "
                    "PowerShell pour coller).")
    etat_depots(Zenodo(cle))   # teste la clé et la présence des trois dépôts avant de la ranger
    ecrire_cle(cle)
    print(f"Clé acceptée par Zenodo et rangée dans le gestionnaire d'identifiants de Windows, sous « {CIBLE_CLE} ».")
    return 0


def cmd_verifier(_args) -> int:
    e = etat_depots(connexion())
    print("Connexion à Zenodo réussie.")
    for cle, x in e.items():
        ligne = f"- {NOMS[cle]}, dernière version publiée {version_du_depot(x['derniere'])}"
        if x["brouillon"]:
            ligne += f", brouillon en cours ({x['brouillon']['links'].get('html') or 'https://zenodo.org/deposit/' + str(x['brouillon']['id'])})"
        print(ligne)
    print(f"Version archivée citée par le site, {config.VERSION_ZENODO}.")
    return 0


def derniere_version() -> str:
    dates = sorted(p.name for p in config.RESULTATS.glob("20*") if (p / "rapport_sante_mentale.md").exists())
    if not dates:
        raise Arret("aucun résultat complet dans le dossier resultats")
    return dates[-1]


def cmd_preparer(args) -> int:
    version = args.version or derniere_version()
    # version corrective du jour même (une version Zenodo est désignée par sa date) : même dossier de résultats, étiquette
    # distincte, pour que les deux versions du même jour ne se confondent ni sur Zenodo ni dans ce script
    etiquette = f"{version} ({args.correctif})" if getattr(args, "correctif", None) else version
    # une note encore en chantier ne part pas
    texte_note = (Path(args.note_fichier).read_text(encoding="utf-8") if getattr(args, "note_fichier", None)
                  else args.note or "")
    if getattr(args, "notes_dossier", None):
        # une note par dépôt, toutes présentes et non vides, aucun autre fichier : une version corrective ne part
        # jamais sans la liste de ses corrections (relecture du 23 novembre 2026)
        d = Path(args.notes_dossier)
        attendus = {f"{k}.txt" for k in DEPOTS}
        presents = {f.name for f in d.glob("*.txt")} if d.is_dir() else set()
        vides = {n for n in presents & attendus if not (d / n).read_text(encoding="utf-8-sig").strip()}
        if presents != attendus or vides:
            print(f"Notes de version incomplètes dans {d} : attendus {sorted(attendus)}, trouvés {sorted(presents)}"
                  + (f", vides {sorted(vides)}" if vides else "") + ". Rien n'est envoyé.")
            return 1
        texte_note += "".join((d / n).read_text(encoding="utf-8-sig") for n in sorted(attendus))
    if re.search(r"À COMPLÉTER|A COMPLETER|TODO|\[\.\.\.\]|XXX", texte_note, re.IGNORECASE):
        print("La note de version contient un passage à compléter, rien n'est envoyé.")
        return 1
    z = connexion()
    e = etat_depots(z)
    if all(version_du_depot(x["derniere"]) == etiquette for x in e.values()):
        print(f"La version {etiquette} est déjà publiée sur Zenodo pour les trois dépôts, rien à préparer.")
        return 0
    # la version attend désormais sa publication : la tâche planifiée passe son tour et le site la construit, même si
    # un calcul plus récent paraît (18 décembre 2026) ; outils/publier.ps1 retire la marque une fois le site en ligne
    config.VERSION_EN_ATTENTE.write_text(json.dumps({"version": version, "depuis": dt.datetime.now().isoformat(
        "T", "seconds")}, ensure_ascii=False), encoding="utf-8")
    etat = lire_etat()
    etat.update({"en_preparation": version, "brouillons": {}, "date_preparation": dt.datetime.now().isoformat("T", "seconds"),
                 "remplace": getattr(args, "remplace", None)})
    # 1. les brouillons d'abord, pour connaître leurs DOI réservés : les rapports déposés citent ainsi leur propre
    # version, et le site se construit une seule fois avec ces DOI, avant la publication (6 novembre 2026)
    brouillons = {}
    for cle, x in e.items():
        if version_du_depot(x["derniere"]) == etiquette:
            etat["brouillons"][cle] = {"doi": x["derniere"]["metadata"].get("doi"), "publie": True}
            continue
        # le brouillon de nouvelle version, repris s'il existe déjà, sinon créé à partir de la dernière version publiée
        if x["brouillon"]:
            brouillon = z.appel("GET", f"/deposit/depositions/{x['brouillon']['id']}").json()
        else:
            brouillon = nouvelle_version(z, x["derniere"])
        if brouillon.get("submitted"):
            raise Arret(f"Zenodo n'a pas créé de brouillon pour le dépôt {NOMS[cle]}, rien n'a été modifié")
        doi = (brouillon["metadata"].get("prereserve_doi") or {}).get("doi")
        if not doi:
            raise Arret(f"Zenodo n'a pas réservé de DOI pour le brouillon du dépôt {NOMS[cle]}. Lancer "
                        "python outils\\zenodo.py abandonner, puis recommencer.")
        brouillons[cle] = brouillon
        etat["brouillons"][cle] = {"id": brouillon["id"], "doi": doi}
    ecrire_etat(etat)
    # 2. les fichiers, qui citent ces DOI
    print(f"Fichiers de la version {version}, archive des données et rapports en PDF (quelques minutes).")
    from pipeline import site
    fichiers = site.fichiers_zenodo(version, DOSSIER / version)
    # 3. l'envoi
    ids_donnees = {str(d["id"]) for d in z.depots() if str(d.get("conceptrecid")) == concept(DEPOTS["donnees"])}
    doi_donnees = etat["brouillons"]["donnees"]["doi"]   # DOI de la version des données, cité par les deux rapports
    for cle in e:                # les données d'abord (ordre de DEPOTS)
        if cle not in brouillons:
            print(f"- {NOMS[cle]}, version {etiquette} déjà publiée, laissé tel quel.")
            continue
        brouillon = brouillons[cle]
        bid = brouillon["id"]
        # les fichiers repris de la version précédente sont retirés, puis les nouveaux sont envoyés
        for f in z.appel("GET", f"/deposit/depositions/{bid}/files").json():
            z.appel("DELETE", f"/deposit/depositions/{bid}/files/{f['id']}")
        for f in fichiers[cle]:
            # trois essais : Zenodo a reçu des fichiers tronqués le 21 novembre 2026 (4,9 Mo envoyés, 0,25 Mo reçus) ;
            # le fichier incomplet est effacé avant de renvoyer
            for essai in range(3):
                # le contenu entier, et non le fichier ouvert : une reprise de appel() après une erreur 5xx renvoyait
                # un fichier déjà lu, d'où les envois vides ou tronqués du 21 novembre 2026
                rep = z.appel("PUT", f"{brouillon['links']['bucket']}/{f.name}", data=f.read_bytes(),
                              timeout=1800).json()
                if rep.get("checksum", "").removeprefix("md5:") == md5(f):
                    break
                for g in z.appel("GET", f"/deposit/depositions/{bid}/files").json():
                    if g.get("filename") == f.name:
                        z.appel("DELETE", f"/deposit/depositions/{bid}/files/{g['id']}")
                if essai < 2:
                    print(f"  {f.name} reçu incomplet par Zenodo, nouvel envoi ({essai + 2} sur 3)")
            else:
                raise Arret(f"le fichier {f.name} reçu par Zenodo ne correspond pas au fichier envoyé. Lancer "
                            "python outils\\zenodo.py abandonner, puis recommencer.")
        meta = brouillon["metadata"]
        meta.update({"version": etiquette, "publication_date": version})
        if cle == "donnees":
            pass
        elif doi_donnees:
            meta["description"] = doi_donnees_remplace(meta.get("description"), ids_donnees, doi_donnees)
            meta["related_identifiers"] = lien_donnees(meta, doi_donnees)
        else:
            raise Arret("DOI de la version des données introuvable, les rapports ne peuvent pas la citer. Lancer "
                        "python outils\\zenodo.py abandonner, puis recommencer.")
        # la note de la version précédente ne vaut pas pour celle-ci
        meta["description"] = sans_paragraphe(meta.get("description"), "Note de version")
        note = args.note
        if getattr(args, "note_fichier", None):
            note = Path(args.note_fichier).read_text(encoding="utf-8-sig")
        # une note par dépôt (décision du 22 novembre 2026) : <dossier>/<clé du dépôt>.txt, sinon la note commune
        propre = Path(args.notes_dossier) / f"{cle}.txt" if getattr(args, "notes_dossier", None) else None
        if propre is not None:
            note = propre.read_text(encoding="utf-8-sig")
        if note:
            meta["description"] = avec_paragraphe(meta["description"], "Note de version", note)
        z.appel("PUT", f"/deposit/depositions/{bid}", json={"metadata": meta})
        # adresse donnée par Zenodo lui-même (le brouillon n'est visible que du titulaire du compte, connecté)
        lien = brouillon["links"].get("latest_draft_html") or brouillon["links"].get("html") or f"https://zenodo.org/deposit/{bid}"
        etat["brouillons"][cle] = {"id": bid, "doi": etat["brouillons"][cle]["doi"], "lien": lien,
                                   "fichiers": sorted(f.name for f in fichiers[cle]),
                                   "md5": {f.name: md5(f) for f in fichiers[cle]}}
        print(f"- {NOMS[cle]}, brouillon prêt, " + ", ".join(f"{f.name} ({f.stat().st_size / 1e6:.1f} Mo)"
                                                               for f in fichiers[cle]) + f", {lien}")
    ecrire_etat(etat)
    print("\nRien n'est publié. Relire chaque brouillon sur Zenodo (bouton Preview), puis publier, soit sur Zenodo "
          "(bouton Publish), soit par python outils\\zenodo.py publier.")
    return 0


def cmd_publier(args) -> int:
    etat = lire_etat()
    brouillons = etat.get("brouillons") or {}
    if not brouillons:
        raise Arret("aucun brouillon préparé. Lancer d'abord python outils\\zenodo.py preparer.")
    z = connexion()
    a_publier = []
    for cle, b in brouillons.items():
        if b.get("publie"):
            print(f"- {NOMS[cle]}, déjà publié.")
            continue
        d = z.appel("GET", f"/deposit/depositions/{b['id']}").json()
        if d.get("submitted"):
            print(f"- {NOMS[cle]}, déjà publié.")
            continue
        noms = sorted(f["filename"] for f in z.appel("GET", f"/deposit/depositions/{b['id']}/files").json())
        attendus = b.get("fichiers") or ([b["fichier"]] if b.get("fichier") else None)
        if not attendus:
            raise Arret(f"le brouillon du dépôt {NOMS[cle]} n'a pas reçu ses fichiers (préparation interrompue). "
                        "Relancer python outils\\zenodo.py preparer. Rien n'a été publié.")
        if noms != attendus:
            raise Arret(f"le brouillon du dépôt {NOMS[cle]} ne contient pas exactement les fichiers attendus "
                        f"({', '.join(attendus)}), mais {', '.join(noms) or 'aucun fichier'}. Rien n'a été publié.")
        a_publier.append((cle, b))
    if a_publier:
        print(f"Publication de la version {etat['en_preparation']} pour "
              + ", ".join(NOMS[c] for c, _ in a_publier) + ". Une version publiée ne peut plus être retirée.")
        if not args.oui and input("Écris oui puis Entrée pour publier : ").strip().lower() != "oui":
            print("Rien n'a été publié.")
            return 0
        for cle, b in a_publier:
            z.appel("POST", f"/deposit/depositions/{b['id']}/actions/publish")
            print(f"- {NOMS[cle]}, publié.")
        # version corrective : la version qu'elle remplace reçoit la mention qui renvoie vers elle (règle du
        # 7 novembre 2026), dans le même geste que la publication
        if etat.get("remplace"):
            annoter_remplacee(etat["remplace"], etat["en_preparation"])
    return cmd_constater(args)


TEXTE_REMPLACEE = "Cette version est remplacée par la version du {date}, qui la corrige : {{doi}}."


def annoter_remplacee(ancienne: str, nouvelle: str, essais: int = 6) -> None:
    """Mention « Version remplacée » sur la version ancienne des trois dépôts, avec le DOI de la nouvelle. Zenodo met
    parfois quelques secondes à compter la version publiée comme la dernière : nouvel essai toutes les 10 secondes."""
    from pipeline.lecture import date_longue
    texte = TEXTE_REMPLACEE.format(date=date_longue(nouvelle))
    ns = argparse.Namespace(version=ancienne, texte=texte, titre="Version remplacée", oui=True)
    for k in range(essais):
        try:
            cmd_annoter(ns)
            return
        except Arret as e:
            if "encore la dernière" not in str(e) or k == essais - 1:
                print(f"La publication est faite, mais la mention « Version remplacée » n'a pas pu être ajoutée à la "
                      f"version {ancienne} ({e}). La lancer à part : python outils\\zenodo.py annoter --version "
                      f"{ancienne} --texte \"{texte}\" --oui")
                return
            time.sleep(10)


def cmd_annoter(args) -> int:
    """Mention en tête de la description de la version publiée args.version de chaque dépôt. {doi} dans le texte est
    remplacé par le DOI de la dernière version publiée du même dépôt. Zenodo permet de corriger la description d'une
    version publiée (actions edit puis publish), ses fichiers restent inchangés."""
    z = connexion()
    tous = z.depots()
    e = etat_depots(z)
    cibles = []
    for cle, doi in DEPOTS.items():
        lies = [d for d in tous if str(d.get("conceptrecid")) == concept(doi) and d.get("submitted")
                and version_du_depot(d) == args.version]
        if len(lies) != 1:
            raise Arret(f"{len(lies)} version(s) publiée(s) {args.version} pour le dépôt {NOMS[cle]}, une seule "
                        "attendue. Rien n'a été modifié.")
        derniere = e[cle]["derniere"]
        if derniere["id"] == lies[0]["id"] and "{doi}" in args.texte:
            raise Arret(f"la version {args.version} est encore la dernière du dépôt {NOMS[cle]}, publier d'abord la "
                        "suivante. Rien n'a été modifié.")
        texte = args.texte.replace("{doi}", "https://doi.org/" + derniere["metadata"]["doi"])
        cibles.append((cle, lies[0], texte))
    for cle, d, texte in cibles:
        print(f"- {NOMS[cle]}, version {args.version} ({d['metadata']['doi']}), mention ajoutée en tête,\n  {texte}")
    print("La description corrigée sera visible de tous sur Zenodo. Les fichiers ne changent pas.")
    if not args.oui and input("Écris oui puis Entrée pour corriger les descriptions : ").strip().lower() != "oui":
        print("Rien n'a été modifié.")
        return 0
    for cle, d, texte in cibles:
        bid = d["id"]
        z.appel("POST", f"/deposit/depositions/{bid}/actions/edit")
        try:
            meta = z.appel("GET", f"/deposit/depositions/{bid}").json()["metadata"]
            meta["description"] = avec_paragraphe(meta.get("description"), args.titre, texte)
            z.appel("PUT", f"/deposit/depositions/{bid}", json={"metadata": meta})
            z.appel("POST", f"/deposit/depositions/{bid}/actions/publish")
        except Arret:
            z.appel("POST", f"/deposit/depositions/{bid}/actions/discard", attendu=(200, 201, 202, 204, 400))
            raise
        print(f"- {NOMS[cle]}, description corrigée.")
    # la tête des descriptions a changé : relevé des versions à refaire pour la page « Citer et réutiliser »
    releve_versions()
    return 0


def cmd_abandonner(_args) -> int:
    etat = lire_etat()
    z = connexion()
    for cle, x in etat_depots(z).items():
        if x["brouillon"]:
            z.appel("DELETE", f"/deposit/depositions/{x['brouillon']['id']}", attendu=(201, 204))
            print(f"- {NOMS[cle]}, brouillon supprimé.")
    etat.pop("brouillons", None)
    etat.pop("en_preparation", None)
    ecrire_etat(etat)
    print("Aucun brouillon ne reste, rien n'a été publié.")
    return 0


def releve_versions(discret: bool = False) -> int:
    """Relevé public des versions des trois dépôts (sans clé), gardé dans donnees/zenodo_versions.json pour la page
    « Citer et réutiliser » : la construction du site ne lit jamais le réseau. La copie gardée n'est remplacée que par
    un relevé validé."""
    from pipeline import citer
    try:
        msg = citer.enregistrer_historique()
    except Exception as x:  # noqa: BLE001
        print(f"Relevé des versions de Zenodo non refait ({x.__class__.__name__} : {str(x)[:160]}), la copie gardée reste.")
        return 1
    if not discret:
        print(msg + ".")
    return 0


def cmd_versions(args) -> int:
    return releve_versions()


def cmd_constater(args) -> int:
    """Version archivée = dernière version publiée, quand elle est la même pour les trois dépôts. Refait aussi le relevé
    public des versions pour la page « Citer et réutiliser »."""
    releve_versions(discret=getattr(args, "discret", False))
    try:
        e = etat_depots(connexion())
    except Arret as x:
        if getattr(args, "discret", False):
            print(f"Zenodo non vérifié, {x}")
            return 20
        raise
    versions = {cle: version_du_depot(x["derniere"]) for cle, x in e.items()}
    etat = lire_etat()
    if len(set(versions.values())) != 1:
        print("Les trois dépôts n'ont pas la même dernière version publiée ("
              + ", ".join(f"{NOMS[c]} {v}" for c, v in versions.items()) + "). La version citée par le site reste "
              f"{config.VERSION_ZENODO}.")
        return 0
    # une version corrective du jour (« 2026-10-30 (version corrigée) ») reste la version de ce jour pour le site
    v = date_version(versions["donnees"])
    # DOI propre à cette version pour chaque dépôt, que le site cite à la place du DOI général (audit externe du 30
    # octobre 2026), relevé même quand la version était déjà notée
    dois = {cle: x["derniere"]["metadata"].get("doi") for cle, x in e.items()}
    if all(dois.values()) and (etat.get("doi_versions") or {}).get(v) != dois:
        # des DOI qui changent pour une version déjà citée (version corrective du même jour) : le site est à refaire
        if (etat.get("doi_versions") or {}).get(v):
            etat["site_a_refaire"] = True
        etat.setdefault("doi_versions", {})[v] = dois
        ecrire_etat(etat)
        print(f"DOI de la version {v} relevés, " + ", ".join(f"{NOMS[c]} {d}" for c, d in dois.items()) + ".")
    if not (config.RESULTATS / v).is_dir():
        print(f"La dernière version publiée sur Zenodo ({v}) ne correspond à aucun dossier de résultats, rien n'est "
              "changé.")
        return 0
    if v == etat.get("version_archivee", config.VERSION_ZENODO):
        # version corrective du même jour, maintenant publiée : ses brouillons ne sont plus en attente, et un site
        # construit avec ses DOI réservés la cite déjà (édition corrective du 11 décembre 2026)
        if etat.get("en_preparation") == v and etat.get("brouillons") and all(dois.values()) \
                and {c: b.get("doi") for c, b in etat["brouillons"].items()} == dois:
            etat.pop("en_preparation", None)
            etat.pop("brouillons", None)
            if site_cite(v, dois):
                etat["site_a_refaire"] = False
            ecrire_etat(etat)
        # version déjà notée, mais le site n'a peut-être pas encore été refait pour la citer (par exemple quand
        # « publier » l'a notée juste avant la mise à jour)
        if etat.get("site_a_refaire"):
            print(f"La version {v} est archivée sur Zenodo, le site doit encore être refait pour la citer.")
            return 10
        if not getattr(args, "discret", False):
            print(f"Version archivée citée par le site, {v}, déjà à jour.")
        return 0
    # un site construit avec les DOI réservés de cette version les cite déjà : il n'est pas à refaire
    deja = site_cite(v, dois)
    etat.update({"version_archivee": v, "date_constat": dt.datetime.now().isoformat("T", "seconds"),
                 "site_a_refaire": not deja})
    if etat.get("en_preparation") == v:
        etat.pop("en_preparation", None)
        etat.pop("brouillons", None)
    ecrire_etat(etat)
    if deja:
        print(f"La version {v} est archivée sur Zenodo pour les trois dépôts. Le site construit la cite déjà par ses "
              "DOI, il peut être publié tel quel.")
        return 0
    print(f"La version {v} est archivée sur Zenodo pour les trois dépôts. Le site la citera par son DOI après sa "
          "prochaine reconstruction (python -m pipeline.site, puis publication).")
    return 10


def citation_du_site() -> dict:
    """Version et DOI que cite le site construit (donnees/site_citation.json, écrit par pipeline.site)."""
    try:
        return json.loads((config.DONNEES / "site_citation.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def site_cite(version: str, dois: dict) -> bool:
    c = citation_du_site()
    return c.get("version") == version and c.get("dois") == dois and not c.get("melange")


def cmd_pret_site(_args) -> int:
    """Avant la mise en ligne (publier.ps1) : 1 quand le site cite des DOI réservés que Zenodo n'a pas encore publiés,
    ou des citations de deux versions, ou une autre version que la dernière archivée. Sans connexion à Zenodo."""
    c, etat = citation_du_site(), lire_etat()
    if not c:
        print("La version citée par le site n'est pas notée. Le reconstruire : python -m pipeline.site")
        return 1
    if c.get("melange"):
        print("Le site cite deux versions de Zenodo (reconstruction partielle après un changement de version). Le "
              "reconstruire en entier : python -m pipeline.site")
        return 1
    if c.get("reservee") and etat.get("en_preparation") == c.get("version"):
        from pipeline.lecture import date_longue
        print(f"Le site cite les DOI réservés de la version du {date_longue(c['version'])}, que Zenodo n'a pas encore "
              "publiée. Publier "
              "d'abord Zenodo : python outils\\zenodo.py publier")
        return 1
    archivee = etat.get("version_archivee", config.VERSION_ZENODO)
    publies = (etat.get("doi_versions") or {}).get(archivee)
    if c.get("version") != archivee or (publies and c.get("dois") != publies):
        from pipeline.lecture import date_longue
        print(f"Le site cite la version du {date_longue(c.get('version') or archivee)} de Zenodo, la dernière archivée "
              f"est celle du {date_longue(archivee)}. "
              "Le reconstruire : python -m pipeline.site")
        return 1
    from pipeline.lecture import date_longue
    print(f"Le site cite la version archivée du {date_longue(archivee)}, avec ses DOI.")
    return 0


def cmd_site_refait(_args) -> int:
    """Appelé par mise_a_jour.ps1 une fois le site refait (et publié avec -Publier) pour la version archivée."""
    etat = lire_etat()
    if etat.pop("site_a_refaire", None):
        ecrire_etat(etat)
    return 0


def cmd_rappel(args) -> int:
    """Rappel trimestriel d'archivage (choix du 10 octobre 2026, une version par trimestre). Code 10 quand la
    dernière version archivée a au moins JOURS_RAPPEL jours, qu'une version plus récente existe, et que le dernier
    rappel date d'au moins une semaine. La tâche planifiée affiche alors une fenêtre (mise_a_jour.ps1)."""
    etat = lire_etat()
    archivee = dt.date.fromisoformat(etat.get("version_archivee", config.VERSION_ZENODO))
    recente = derniere_version()
    age = (dt.date.today() - archivee).days
    if recente <= archivee.isoformat() or age < args.jours:
        return 0
    if etat.get("en_preparation"):
        texte = (f"Les brouillons de la version {etat['en_preparation']} attendent sur Zenodo. Il reste à les relire et "
                 "à les publier (tutoriel 07, partie C, étapes 2 à 6).")
    else:
        texte = (f"La dernière version archivée sur Zenodo date du {archivee:%d/%m/%Y}, il y a {age} jour{'s' if age > 1 else ''}. "
                 f"Il est temps d'archiver la version du {dt.date.fromisoformat(recente):%d/%m/%Y} (tutoriel 07, "
                 "partie C, une dizaine de minutes).")
    dernier = etat.get("dernier_rappel")
    if dernier and (dt.date.today() - dt.date.fromisoformat(dernier)).days < 7 and not args.forcer:
        return 0
    etat["dernier_rappel"] = dt.date.today().isoformat()
    ecrire_etat(etat)
    print(texte + " Ce rappel reviendra dans une semaine tant que ce n'est pas fait.")
    return 10


def main() -> int:
    ap = argparse.ArgumentParser(description="Nouvelles versions des dépôts Zenodo (tutoriel 07).")
    sous = ap.add_subparsers(dest="commande", required=True)
    sous.add_parser("cle")
    sous.add_parser("verifier")
    p = sous.add_parser("preparer")
    p.add_argument("--version", help="date de la version à archiver (par défaut la plus récente)")
    p.add_argument("--note", help="paragraphe « Note de version » en tête de la description (ce que la version "
                                  "corrige ou ajoute)")
    p.add_argument("--note-fichier", help="fichier texte de la note de version, à la place de --note : la première "
                                          "ligne suit le titre, les lignes « - ... » forment une liste")
    p.add_argument("--notes-dossier", help="dossier d'une note par dépôt, donnees.txt, sante-mentale.txt, sante.txt "
                                           "(même forme que --note-fichier), à la place de la note commune")
    p.add_argument("--correctif", help="étiquette d'une version corrective publiée le jour même d'une autre, par "
                                       "exemple « version corrigée » (version 2026-10-30 (version corrigée))")
    p.add_argument("--remplace", help="date de la version publiée que celle-ci corrige ; à la publication, elle reçoit "
                                      "la mention « Version remplacée » qui renvoie vers la nouvelle")
    p = sous.add_parser("annoter")
    p.add_argument("--version", required=True, help="date de la version publiée à annoter")
    p.add_argument("--texte", required=True, help="mention à ajouter, {doi} donne le DOI de la dernière version")
    p.add_argument("--titre", default="Version remplacée", help="titre en gras de la mention")
    p.add_argument("--oui", action="store_true", help="ne pas demander de confirmation")
    p = sous.add_parser("publier")
    p.add_argument("--oui", action="store_true", help="ne pas demander de confirmation")
    sous.add_parser("abandonner")
    p = sous.add_parser("constater")
    p.add_argument("--discret", action="store_true", help="pour la tâche planifiée, code 20 sans erreur si Zenodo "
                                                          "n'est pas joignable ou si aucune clé n'est rangée")
    sous.add_parser("site-refait")
    sous.add_parser("versions")
    sous.add_parser("pret-site")
    p = sous.add_parser("rappel")
    p.add_argument("--jours", type=int, default=JOURS_RAPPEL, help="âge de la dernière version archivée qui déclenche "
                                                                    "le rappel")
    p.add_argument("--forcer", action="store_true", help="ignorer le délai d'une semaine entre deux rappels")
    args = ap.parse_args()
    try:
        return {"cle": cmd_cle, "verifier": cmd_verifier, "preparer": cmd_preparer, "publier": cmd_publier,
                "abandonner": cmd_abandonner, "annoter": cmd_annoter, "constater": cmd_constater,
                "rappel": cmd_rappel, "site-refait": cmd_site_refait, "pret-site": cmd_pret_site,
                "versions": cmd_versions}[args.commande](args)
    except Arret as e:
        print(f"Arrêt, {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
