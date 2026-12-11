"""Journal des opérations et pile d'annulation, indépendants de Qt.

Chaque commande sait s'appliquer et s'annuler. Le journal du projet garde
la trace de toutes les commandes exécutées, y compris celles annulées.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from geoplans5.domain.model import Operation, Projet


@dataclass
class Commande:
    nom: str
    faire: Callable[[], None]
    defaire: Callable[[], None]
    parametres: dict = field(default_factory=dict)


class Historique:
    def __init__(self, projet: Projet):
        self.projet = projet
        self._faits: list[Commande] = []
        self._defaits: list[Commande] = []

    def executer(self, cmd: Commande) -> None:
        cmd.faire()
        self._faits.append(cmd)
        self._defaits.clear()
        self.projet.journal.append(Operation(cmd.nom, dict(cmd.parametres)))

    def annuler(self) -> bool:
        if not self._faits:
            return False
        cmd = self._faits.pop()
        cmd.defaire()
        self._defaits.append(cmd)
        self.projet.journal.append(Operation(f"annuler:{cmd.nom}", dict(cmd.parametres), annulable=False))
        return True

    def refaire(self) -> bool:
        if not self._defaits:
            return False
        cmd = self._defaits.pop()
        cmd.faire()
        self._faits.append(cmd)
        self.projet.journal.append(Operation(f"refaire:{cmd.nom}", dict(cmd.parametres), annulable=False))
        return True

    @property
    def peut_annuler(self) -> bool:
        return bool(self._faits)

    @property
    def peut_refaire(self) -> bool:
        return bool(self._defaits)
