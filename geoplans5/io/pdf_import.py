"""Lecture des PDF de réponses DT-DICT (PyMuPDF) : rendu, texte, type de page.

La détection est faite par règles simples (mots-clés, quantité de dessin) ;
elle propose, l'utilisateur confirme.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from geoplans5.domain.model import TypePage

RENDU_DPI = 150

# Mots-clés -> type de page (texte normalisé, sans accents, en minuscules).
MOTS_CLES: list[tuple[TypePage, tuple[str, ...]]] = [
    (TypePage.RECEPISSE, ("recepisse", "cerfa", "n° 14435", "14435", "14434", "declaration de projet de travaux",
                          "declaration d'intention de commencement")),
    (TypePage.RECOMMANDATIONS, ("recommandations", "consignes de securite", "prescriptions", "mesures de prevention")),
    (TypePage.LEGENDE, ("legende",)),
]

EXPLOITANTS_CONNUS: dict[str, str] = {
    # motif (normalisé) -> (nom affiché) ; le réseau est déduit à part
    "grdf": "GRDF", "grtgaz": "GRTGAZ", "grt gaz": "GRTGAZ", "enedis": "ENEDIS", "rte": "RTE",
    "orange": "ORANGE", "sfr": "SFR", "free": "FREE", "bouygues": "BOUYGUES TELECOM",
    "covage": "COVAGE", "axione": "AXIONE", "veolia": "VEOLIA", "suez": "SUEZ", "saur": "SAUR",
    "eau du grand lyon": "EAU DU GRAND LYON", "metropole de lyon": "METROPOLE DE LYON",
    "grand lyon": "GRAND LYON", "syder": "SYDER", "sigerly": "SIGERLY", "elm": "ELM",
}
RESEAU_PAR_MOT: list[tuple[str, tuple[str, ...]]] = [
    ("GAZ", ("gaz", "grdf", "grtgaz", "hydrocarbure")),
    ("ELECTRICITE", ("enedis", "rte", "electricite", "eclairage", "syder", "sigerly", "htai", "hta ")),
    ("TELECOM", ("orange", "sfr", "free", "bouygues", "telecom", "fibre", "covage", "axione")),
    ("EAU_POTABLE", ("eau potable", "adduction", "eau du grand lyon", "veolia", "saur")),
    ("ASSAINISSEMENT", ("assainissement", "eaux usees", "eaux pluviales", "pluvial")),
    ("CHALEUR", ("chauffage urbain", "reseau de chaleur", "elm", "froid urbain")),
]


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", texte)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t.lower())


@dataclass
class InfoPage:
    numero: int
    largeur_pt: float
    hauteur_pt: float
    texte: str
    nb_dessins: int
    type_propose: TypePage
    vectorielle: bool


def proposer_type(texte_norm: str, nb_dessins: int, nb_images: int) -> TypePage:
    for type_, mots in MOTS_CLES:
        if any(m in texte_norm for m in mots):
            # Un plan contient souvent une légende : on garde « plan » si beaucoup de dessin.
            if type_ is TypePage.LEGENDE and nb_dessins > 300:
                return TypePage.PLAN
            return type_
    if nb_dessins > 50 or (nb_images > 0 and len(texte_norm) < 1500):
        return TypePage.PLAN
    return TypePage.AUTRE


def proposer_exploitant(texte: str) -> tuple[str | None, str | None]:
    t = normaliser(texte)
    nom = next((v for k, v in EXPLOITANTS_CONNUS.items() if re.search(rf"\b{re.escape(k)}\b", t)), None)
    cherche = normaliser(nom) if nom else t
    reseau = next((r for r, mots in RESEAU_PAR_MOT if any(m in cherche for m in mots)), None)
    if reseau is None and nom:
        reseau = next((r for r, mots in RESEAU_PAR_MOT if any(m in t for m in mots)), None)
    return nom, reseau


def analyser(chemin: Path) -> list[InfoPage]:
    infos = []
    with pymupdf.open(chemin) as doc:
        for i, page in enumerate(doc):
            texte = page.get_text()
            nb_dessins = len(page.get_drawings())
            nb_images = len(page.get_images())
            tn = normaliser(texte)
            infos.append(InfoPage(i, page.rect.width, page.rect.height, texte, nb_dessins,
                                  proposer_type(tn, nb_dessins, nb_images), nb_dessins > 50))
    return infos


def rendre_page(chemin: Path, numero: int, sortie: Path, dpi: int = RENDU_DPI) -> Path:
    """Rendu PNG mis en cache : régénéré seulement s'il manque."""
    if not sortie.exists():
        sortie.parent.mkdir(parents=True, exist_ok=True)
        with pymupdf.open(chemin) as doc:
            pix = doc[numero].get_pixmap(dpi=dpi, alpha=False)
            pix.save(sortie)
    return sortie
