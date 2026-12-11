"""Affichage d'une page rendue : zoom à la molette, déplacement à la souris."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene, QGraphicsView


class Visionneuse(QGraphicsView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._item: QGraphicsPixmapItem | None = None
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)

    def afficher(self, chemin_png: str | None, rotation: float = 0.0):
        self._scene.clear()
        self._item = None
        if not chemin_png:
            return
        pm = QPixmap(chemin_png)
        self._item = self._scene.addPixmap(pm)
        self._item.setTransformOriginPoint(pm.rect().center())
        self._item.setRotation(rotation)
        self._scene.setSceneRect(self._item.sceneBoundingRect())
        self.ajuster()

    def ajuster(self):
        if self._item:
            self.fitInView(self._item, Qt.KeepAspectRatio)

    def wheelEvent(self, e):
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        self.scale(f, f)
