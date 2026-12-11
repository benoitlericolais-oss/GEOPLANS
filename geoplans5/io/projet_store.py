"""Sauvegarde et réouverture d'un projet.

Un projet est un dossier :
    projet.geoplans.json   état du projet (schema_version)
    sources/               copies des fichiers importés, jamais réécrites
    cache/                 rendus de pages, images nettoyées (régénérables)
    exports/               DGN, DXF, PDF, rapports
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import stat
import tempfile
import types
import typing
from enum import Enum
from pathlib import Path

from geoplans5.domain.model import Projet, SourceFichier, TypeSource

SCHEMA_VERSION = 1
NOM_FICHIER = "projet.geoplans.json"
SOUS_DOSSIERS = ("sources", "cache", "exports")

EXTENSIONS = {
    ".pdf": TypeSource.PDF,
    ".png": TypeSource.IMAGE, ".jpg": TypeSource.IMAGE, ".jpeg": TypeSource.IMAGE,
    ".tif": TypeSource.IMAGE, ".tiff": TypeSource.IMAGE, ".bmp": TypeSource.IMAGE,
    ".dxf": TypeSource.DXF, ".dwg": TypeSource.DWG,
}


class ProjetIllisible(Exception):
    pass


# --- (dé)sérialisation générique des dataclasses ---------------------------
def _vers_json(obj):
    if dataclasses.is_dataclass(obj):
        return {f.name: _vers_json(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, (list, tuple)):
        return [_vers_json(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _vers_json(v) for k, v in obj.items()}
    return obj


def _depuis_json(tp, data):
    if data is None:
        return None
    origin = typing.get_origin(tp)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return _depuis_json(args[0], data)
    if origin is list:
        (arg,) = typing.get_args(tp)
        return [_depuis_json(arg, x) for x in data]
    if origin is tuple:
        args = typing.get_args(tp)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_depuis_json(args[0], x) for x in data)
        return tuple(_depuis_json(a, x) for a, x in zip(args, data))
    if origin is dict:
        kt, vt = typing.get_args(tp)
        return {k: _depuis_json(vt, v) for k, v in data.items()}
    if isinstance(tp, type) and issubclass(tp, Enum):
        return tp(data)
    if dataclasses.is_dataclass(tp):
        hints = typing.get_type_hints(tp)
        noms = {f.name for f in dataclasses.fields(tp)}
        kwargs = {k: _depuis_json(hints[k], v) for k, v in data.items() if k in noms}
        return tp(**kwargs)
    if tp is float and isinstance(data, int):
        return float(data)
    return data


# --- API --------------------------------------------------------------------
def creer(dossier: Path, projet: Projet) -> Path:
    dossier = Path(dossier)
    if (dossier / NOM_FICHIER).exists():
        raise FileExistsError(f"Un projet existe déjà dans {dossier}")
    dossier.mkdir(parents=True, exist_ok=True)
    for s in SOUS_DOSSIERS:
        (dossier / s).mkdir(exist_ok=True)
    enregistrer(dossier, projet)
    return dossier


def enregistrer(dossier: Path, projet: Projet) -> None:
    """Écriture atomique : un fichier temporaire puis remplacement."""
    dossier = Path(dossier)
    contenu = {"schema_version": SCHEMA_VERSION, "projet": _vers_json(projet)}
    fd, tmp = tempfile.mkstemp(dir=dossier, prefix=".projet-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(contenu, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dossier / NOM_FICHIER)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def ouvrir(dossier: Path) -> Projet:
    chemin = Path(dossier) / NOM_FICHIER
    try:
        contenu = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjetIllisible(f"Impossible de lire {chemin} : {exc}") from exc
    version = contenu.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ProjetIllisible(
            f"Version de projet {version} non prise en charge (attendue : {SCHEMA_VERSION})."
        )
    return _depuis_json(Projet, contenu["projet"])


def sha256_fichier(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def importer_source(dossier: Path, projet: Projet, fichier: Path) -> SourceFichier:
    """Copie le fichier dans sources/, en lecture seule, et l'enregistre avec son empreinte.

    Un fichier déjà importé (même empreinte) n'est pas copié deux fois.
    """
    dossier, fichier = Path(dossier), Path(fichier)
    empreinte = sha256_fichier(fichier)
    for s in projet.sources:
        if s.sha256 == empreinte:
            return s
    type_ = EXTENSIONS.get(fichier.suffix.lower(), TypeSource.AUTRE)
    nom = f"{empreinte[:12]}_{fichier.name}"
    cible = dossier / "sources" / nom
    shutil.copy2(fichier, cible)
    cible.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)
    source = SourceFichier(
        chemin_relatif=f"sources/{nom}", sha256=empreinte, type=type_, nom_origine=fichier.name
    )
    projet.sources.append(source)
    return source


def verifier_sources(dossier: Path, projet: Projet) -> list[str]:
    """Renvoie la liste des sources absentes ou modifiées depuis l'import."""
    problemes = []
    for s in projet.sources:
        chemin = Path(dossier) / s.chemin_relatif
        if not chemin.exists():
            problemes.append(f"{s.nom_origine} : fichier absent")
        elif sha256_fichier(chemin) != s.sha256:
            problemes.append(f"{s.nom_origine} : contenu modifié depuis l'import")
    return problemes


def safe_nom(nom: str) -> str:
    import re
    return re.sub(r'[\\/:*?"<>|]+', "_", nom).strip(" .") or "projet"
