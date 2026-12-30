"""Lieux d'aide aux victimes recensés par l'annuaire de l'administration (DILA, base de données locales de
Service-public.gouv.fr, Licence Ouverte 1.0 selon data.gouv.fr), lot SSMSI (maquette validée le 18 décembre 2026,
prototypes/ssmsi_2026-12-18/lieux_aide.py).

Trois types de service local, lus par l'API de l'annuaire (config.DILA_API) : bureaux d'aide aux victimes des tribunaux
judiciaires (« bav »), lieux des centres d'information sur les droits des femmes et des familles (« cidf »), associations
d'aide aux victimes (« aav »). Une fiche est gardée si son champ « pivot » porte bien le type demandé. Seuls l'identifiant,
le type, la raison sociale et le code de la commune sont gardés, dans donnees/brut/dila_aide_victimes.csv, avec la date de
lecture : l'annuaire est tenu à jour chaque jour, c'est cette date qui est écrite (« annuaire du … »).

La DILA demande de citer Service-public.gouv.fr (DILA), l'adresse de téléchargement, le nom et la date du fichier
(page du jeu, config.DILA_PAGE) : la source et la date sont écrites sous chaque figure et dans la page des sources.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode

import pandas as pd

from .. import config
from ..util import JOURNAL, get_json, lire_meta, meta_path

SOURCE = "DILA, annuaire de l'administration, lieux d'aide aux victimes"
TYPES = {"bav": "bureau d’aide aux victimes", "cidf": "CIDFF", "aav": "association d’aide aux victimes"}
# au pluriel, pour le compte des fiches lues écrit dans la page des sources et les rapports (relecture du 19 décembre
# 2026, « 169 bureau d’aide aux victimes »)
TYPES_PLURIEL = {"bav": "bureaux d’aide aux victimes", "cidf": "lieux de CIDFF", "aav": "associations d’aide aux victimes"}
TYPES_SINGULIER = {"bav": "bureau d’aide aux victimes", "cidf": "lieu de CIDFF", "aav": "association d’aide aux victimes"}
FICHIER = "dila_aide_victimes.csv"
PAR_PAGE = 100


def _lire_type(t: str) -> list[dict]:
    out, debut = [], 0
    while True:
        q = urlencode({"where": f'pivot like "{t}"', "limit": PAR_PAGE, "offset": debut,
                       "select": "id,nom,pivot,code_insee_commune"})
        d = get_json(f"{config.DILA_API}?{q}")
        for x in d.get("results", []):
            piv = json.loads(x["pivot"]) if isinstance(x.get("pivot"), str) else x.get("pivot")
            if not any(p.get("type_service_local") == t for p in piv or []):
                continue
            out.append({"id": x["id"], "type": t, "nom": " ".join(str(x.get("nom") or "").split()),
                        "code_insee_commune": str(x.get("code_insee_commune") or "")})
        debut += PAR_PAGE
        if debut >= d.get("total_count", 0):
            return out
        time.sleep(0.3)


def charger(hors_ligne=False, rafraichir=False) -> dict | None:
    """{"lieux": DataFrame (id, type, nom, code_insee_commune), "date": AAAA-MM-JJ} ou None."""
    dest = config.BRUT / FICHIER
    try:
        frais = dest.exists() and (datetime.now() - datetime.fromtimestamp(dest.stat().st_mtime)
                                   < timedelta(days=config.CACHE_JOURS.get("dila", 7)))
        if hors_ligne and not dest.exists():
            raise FileNotFoundError(dest)
        if not hors_ligne and (rafraichir or not frais):
            lignes = [l for t in TYPES for l in _lire_type(t)]
            if len(lignes) < 100:
                raise IOError(f"annuaire de la DILA : {len(lignes)} lieux seulement, lecture incomplète")
            pd.DataFrame(lignes).to_csv(dest, sep=";", index=False, encoding="utf-8-sig")
            jour = datetime.now().date().isoformat()
            meta_path(dest).write_text(json.dumps({"url": config.DILA_API, "telecharge_le": datetime.now().isoformat(
                timespec="seconds"), "maj_source": jour, "jeu_datagouv": config.DILA_JEU, "types": list(TYPES)},
                ensure_ascii=False, indent=1), encoding="utf-8")
        L = pd.read_csv(dest, sep=";", dtype=str, encoding="utf-8-sig").fillna("")
        date = (lire_meta(dest).get("maj_source") or "")[:10]
        n = L["type"].value_counts()
        # fiches lues, avant le retrait des doublons et des collectivités d'outre-mer (les pages comptent les lieux placés)
        JOURNAL.note(SOURCE, "ok", "fiches lues, " + ", ".join(
                         f"{int(n.get(t, 0))} {(TYPES_PLURIEL if int(n.get(t, 0)) > 1 else TYPES_SINGULIER)[t]}"
                         for t in TYPES),
                     url=config.DILA_API, page=config.DILA_PAGE, date_donnees=date, lignes=len(L))
        return {"lieux": L, "date": date}
    except Exception as e:  # noqa: BLE001
        JOURNAL.note(SOURCE, "erreur", str(e)[:300], page=config.DILA_PAGE)
        return None
