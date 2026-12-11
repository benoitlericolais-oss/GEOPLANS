"""Modèle de données de GEO-PLANS 5 : dataclasses pures, sans Qt ni réseau.

Toutes les coordonnées projet sont exprimées dans le CRS du projet, en mètres.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ClassePrecision(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    INCONNUE = "?"


class StatutReponse(str, Enum):
    ATTENDUE = "attendue"
    RECUE = "reçue"
    SANS_OBJET = "sans objet"


class TypeSource(str, Enum):
    PDF = "pdf"
    IMAGE = "image"
    DXF = "dxf"
    DWG = "dwg"
    AUTRE = "autre"


class TypePage(str, Enum):
    PLAN = "plan"
    RECEPISSE = "récépissé"
    LEGENDE = "légende"
    RECOMMANDATIONS = "recommandations"
    AUTRE = "autre"
    INCONNU = "inconnu"


class MethodeCalage(str, Enum):
    HELMERT = "helmert"
    AFFINE = "affine"
    ECHELLE_ROTATION = "echelle_rotation"


@dataclass
class Exploitant:
    nom: str
    type_reseau: str  # clé de domain.symbologie.RESEAUX, ex. "GAZ"
    couleur: str | None = None  # "#RRGGBB" ; None = couleur normalisée du réseau
    sensible: bool = False
    id: str = field(default_factory=new_id)


@dataclass
class SourceFichier:
    chemin_relatif: str  # relatif au dossier du projet (sources/...)
    sha256: str
    type: TypeSource
    nom_origine: str
    date_import: str = field(default_factory=now_iso)
    id: str = field(default_factory=new_id)


@dataclass
class Page:
    source_id: str
    numero: int  # 0 pour une image ou un DXF
    type: TypePage = TypePage.INCONNU
    type_confirme: bool = False
    vectorielle: bool | None = None
    rotation_deg: float = 0.0
    recadrage: tuple[float, float, float, float] | None = None  # x0, y0, x1, y1 en px de rendu
    traitements: list[str] = field(default_factory=list)
    id: str = field(default_factory=new_id)


@dataclass
class Reponse:
    exploitant_id: str
    statut: StatutReponse = StatutReponse.ATTENDUE
    date_reponse: str | None = None
    classe: ClassePrecision = ClassePrecision.INCONNUE
    echelle: int | None = None  # dénominateur déclaré, ex. 200
    page_ids: list[str] = field(default_factory=list)
    remarques: str = ""
    id: str = field(default_factory=new_id)


@dataclass
class PointHomologue:
    page_xy: tuple[float, float]  # px dans la page rendue
    projet_xy: tuple[float, float]  # m dans le CRS du projet
    actif: bool = True
    id: str = field(default_factory=new_id)


@dataclass
class Calage:
    page_id: str
    methode: MethodeCalage = MethodeCalage.HELMERT
    points: list[PointHomologue] = field(default_factory=list)
    seuil_m: float = 1.0
    # Résultats : recalculés à partir des points, jamais saisis.
    parametres: list[float] | None = None
    residus_m: dict[str, float] = field(default_factory=dict)
    emq_m: float | None = None
    id: str = field(default_factory=new_id)


@dataclass
class Couche:
    reponse_id: str
    page_id: str
    visible: bool = True
    opacite: float = 0.6
    ordre: int = 0
    couleur: str | None = None
    id: str = field(default_factory=new_id)


@dataclass
class Operation:
    commande: str
    parametres: dict = field(default_factory=dict)
    horodatage: str = field(default_factory=now_iso)
    annulable: bool = True


@dataclass
class Projet:
    nom: str
    epsg: int = 2154
    numero_affaire: str = ""
    numero_consultation: str = ""
    commune: str = ""
    code_insee: str = ""
    donneur_ordre: str = ""
    emprise: list[tuple[float, float]] = field(default_factory=list)  # polygone, CRS projet
    exploitants: list[Exploitant] = field(default_factory=list)
    sources: list[SourceFichier] = field(default_factory=list)
    pages: list[Page] = field(default_factory=list)
    reponses: list[Reponse] = field(default_factory=list)
    calages: list[Calage] = field(default_factory=list)
    couches: list[Couche] = field(default_factory=list)
    journal: list[Operation] = field(default_factory=list)
    date_creation: str = field(default_factory=now_iso)

    # --- requêtes simples -------------------------------------------------
    def exploitant(self, exploitant_id: str) -> Exploitant:
        return next(e for e in self.exploitants if e.id == exploitant_id)

    def reponses_manquantes(self) -> list[Reponse]:
        return [r for r in self.reponses if r.statut == StatutReponse.ATTENDUE]
