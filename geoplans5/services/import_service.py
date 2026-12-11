"""Import de fichiers, dossiers et ZIP dans un projet."""
from __future__ import annotations

import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from geoplans5.domain.model import Exploitant, Page, Projet, Reponse, StatutReponse, TypeSource
from geoplans5.io import pdf_import
from geoplans5.io import projet_store as store

EXT_ACCEPTEES = set(store.EXTENSIONS)


@dataclass
class Bilan:
    importes: list[str] = field(default_factory=list)
    deja_presents: list[str] = field(default_factory=list)
    ignores: list[str] = field(default_factory=list)
    erreurs: list[str] = field(default_factory=list)


def lister_fichiers(chemins: list[Path], dossier_tmp: Path) -> list[Path]:
    """Développe dossiers et ZIP en une liste de fichiers."""
    res: list[Path] = []
    for c in map(Path, chemins):
        if c.is_dir():
            res += sorted(p for p in c.rglob("*") if p.is_file())
        elif c.suffix.lower() == ".zip":
            cible = dossier_tmp / c.stem
            with zipfile.ZipFile(c) as z:
                for info in z.infolist():
                    nom = Path(info.filename)
                    if info.is_dir() or nom.is_absolute() or ".." in nom.parts:
                        continue
                    z.extract(info, cible)
            res += lister_fichiers([cible], dossier_tmp)
        else:
            res.append(c)
    return res


def _reponse_pour(projet: Projet, nom: str | None, reseau: str | None) -> Reponse:
    if nom:
        ex = next((e for e in projet.exploitants if e.nom == nom), None)
    else:
        ex = None
    if ex is None:
        ex = Exploitant(nom or "À IDENTIFIER", reseau or "AUTRE")
        projet.exploitants.append(ex)
    rep = next((r for r in projet.reponses if r.exploitant_id == ex.id), None)
    if rep is None:
        rep = Reponse(ex.id)
        projet.reponses.append(rep)
    rep.statut = StatutReponse.RECUE
    return rep


def importer(dossier: Path, projet: Projet, chemins: list[Path]) -> Bilan:
    bilan = Bilan()
    with tempfile.TemporaryDirectory() as tmp:
        for f in lister_fichiers(chemins, Path(tmp)):
            if f.suffix.lower() not in EXT_ACCEPTEES:
                bilan.ignores.append(f.name)
                continue
            try:
                avant = len(projet.sources)
                src = store.importer_source(dossier, projet, f)
                if len(projet.sources) == avant:
                    bilan.deja_presents.append(f.name)
                    continue
                if src.type is TypeSource.PDF:
                    infos = pdf_import.analyser(Path(dossier) / src.chemin_relatif)
                    texte = "\n".join(i.texte for i in infos) + "\n" + f.name
                    nom, reseau = pdf_import.proposer_exploitant(texte)
                    rep = _reponse_pour(projet, nom, reseau)
                    for i in infos:
                        pg = Page(src.id, i.numero, i.type_propose, vectorielle=i.vectorielle)
                        projet.pages.append(pg)
                        rep.page_ids.append(pg.id)
                else:
                    nom, reseau = pdf_import.proposer_exploitant(f.name)
                    rep = _reponse_pour(projet, nom, reseau)
                    pg = Page(src.id, 0)
                    projet.pages.append(pg)
                    rep.page_ids.append(pg.id)
                bilan.importes.append(f.name)
            except Exception as exc:  # un fichier illisible ne bloque pas les autres
                bilan.erreurs.append(f"{f.name} : {exc}")
    return bilan


def reponse_de_page(projet: Projet, page_id: str) -> Reponse | None:
    return next((r for r in projet.reponses if page_id in r.page_ids), None)
