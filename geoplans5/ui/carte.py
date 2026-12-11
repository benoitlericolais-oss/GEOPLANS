"""Carte tuilée Géoplateforme (Plan IGN, orthophoto) : déplacement, zoom, coordonnées."""
from __future__ import annotations

import math

from PySide6.QtCore import QObject, QPointF, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from geoplans5.geo import crs
from geoplans5.io import geoplateforme as gp

T = gp.TILE_SIZE


class _Signaux(QObject):
    tuile_prete = Signal(str, int, int, int, bytes)
    tuile_echec = Signal(str, int, int, int)


class _Tache(QRunnable):
    def __init__(self, client, fond, z, x, y, signaux):
        super().__init__()
        self.client, self.fond, self.z, self.x, self.y, self.s = client, fond, z, x, y, signaux

    def run(self):
        try:
            data = gp.tuile(self.client, self.fond, self.z, self.x, self.y)
        except Exception:
            data = None
        try:  # la carte a pu être fermée entre-temps
            if data is None:
                self.s.tuile_echec.emit(self.fond.couche, self.z, self.x, self.y)
            else:
                self.s.tuile_prete.emit(self.fond.couche, self.z, self.x, self.y, data)
        except RuntimeError:
            pass


class Carte(QWidget):
    curseur = Signal(float, float, float, float)  # lon, lat, X, Y (CRS projet)

    def __init__(self, client: gp.ClientHTTP, parent=None):
        super().__init__(parent)
        self.client = client
        self.fond = gp.PLAN_IGN
        self.epsg = crs.LAMBERT93
        self.z = 16
        self.cx, self.cy = gp.lonlat_vers_tuile(4.8357, 45.764, self.z)  # Lyon par défaut
        self.cx *= T
        self.cy *= T
        self.marqueur: tuple[float, float] | None = None
        self._pix: dict[tuple, QPixmap] = {}
        self._en_cours: set[tuple] = set()
        self._echecs: set[tuple] = set()
        self._glisse: QPointF | None = None
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(6)
        self._s = _Signaux()
        self._s.tuile_prete.connect(self._recue)
        self._s.tuile_echec.connect(self._echec)
        self.setMouseTracking(True)
        self.setMinimumSize(300, 300)

    # --- navigation -------------------------------------------------------
    def centrer(self, lon: float, lat: float, z: int | None = None, marqueur: bool = True):
        if z is not None:
            self.z = max(5, min(self.fond.zoom_max, z))
        x, y = gp.lonlat_vers_tuile(lon, lat, self.z)
        self.cx, self.cy = x * T, y * T
        if marqueur:
            self.marqueur = (lon, lat)
        self.update()

    def changer_fond(self, fond: gp.FondWMTS):
        self.fond = fond
        if self.z > fond.zoom_max:
            self._zoomer(fond.zoom_max - self.z, self.rect().center())
        self.update()

    def centre_lonlat(self) -> tuple[float, float]:
        return gp.tuile_vers_lonlat(self.cx / T, self.cy / T, self.z)

    def _ecran_vers_monde(self, p: QPointF) -> tuple[float, float]:
        return self.cx + p.x() - self.width() / 2, self.cy + p.y() - self.height() / 2

    def ecran_vers_lonlat(self, p: QPointF) -> tuple[float, float]:
        wx, wy = self._ecran_vers_monde(p)
        return gp.tuile_vers_lonlat(wx / T, wy / T, self.z)

    def _zoomer(self, dz: int, autour: QPointF):
        nz = max(5, min(self.fond.zoom_max, self.z + dz))
        if nz == self.z:
            return
        lon, lat = self.ecran_vers_lonlat(QPointF(autour))
        f = 2 ** (nz - self.z)
        dx, dy = autour.x() - self.width() / 2, autour.y() - self.height() / 2
        self.z = nz
        wx, wy = gp.lonlat_vers_tuile(lon, lat, nz)
        self.cx, self.cy = wx * T - dx, wy * T - dy
        self.update()

    def wheelEvent(self, e):
        self._zoomer(1 if e.angleDelta().y() > 0 else -1, e.position())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._glisse = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._glisse is not None:
            d = e.position() - self._glisse
            self.cx -= d.x()
            self.cy -= d.y()
            self._glisse = e.position()
            self.update()
        lon, lat = self.ecran_vers_lonlat(e.position())
        x, y = crs.convertir(lon, lat, crs.WGS84, self.epsg)
        self.curseur.emit(lon, lat, x, y)

    def mouseReleaseEvent(self, e):
        self._glisse = None
        self.unsetCursor()

    # --- tuiles -----------------------------------------------------------
    def _recue(self, couche, z, x, y, data):
        cle = (couche, z, x, y)
        self._en_cours.discard(cle)
        pm = QPixmap()
        if pm.loadFromData(data):
            self._pix[cle] = pm
            if len(self._pix) > 1500:
                for k in list(self._pix)[:500]:
                    del self._pix[k]
        else:
            self._echecs.add(cle)
        self.update()

    def _echec(self, couche, z, x, y):
        cle = (couche, z, x, y)
        self._en_cours.discard(cle)
        self._echecs.add(cle)
        self.update()

    def arreter(self):
        self._pool.clear()
        self._pool.waitForDone(3000)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#e7edf2"))
        x0 = self.cx - self.width() / 2
        y0 = self.cy - self.height() / 2
        n = 2 ** self.z
        for ty in range(math.floor(y0 / T), math.floor((y0 + self.height()) / T) + 1):
            if not 0 <= ty < n:
                continue
            for tx in range(math.floor(x0 / T), math.floor((x0 + self.width()) / T) + 1):
                cle = (self.fond.couche, self.z, tx % n, ty)
                pos = QPointF(tx * T - x0, ty * T - y0)
                pm = self._pix.get(cle)
                if pm is not None:
                    p.drawPixmap(pos, pm)
                elif cle not in self._en_cours and cle not in self._echecs:
                    self._en_cours.add(cle)
                    self._pool.start(_Tache(self.client, self.fond, self.z, cle[2], ty, self._s))
        if self.marqueur:
            mx, my = gp.lonlat_vers_tuile(*self.marqueur, self.z)
            c = QPointF(mx * T - x0, my * T - y0)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("#D92332"), 3))
            p.drawEllipse(c, 10, 10)
            p.drawLine(c + QPointF(-16, 0), c + QPointF(16, 0))
            p.drawLine(c + QPointF(0, -16), c + QPointF(0, 16))
        p.setPen(QColor("#333"))
        p.drawText(self.rect().adjusted(6, 0, -6, -4), Qt.AlignBottom | Qt.AlignRight,
                   f"{self.fond.attribution} · zoom {self.z}")
        if self._echecs and not self._pix:
            p.drawText(self.rect(), Qt.AlignCenter,
                       "Fond de carte indisponible : vérifiez la connexion Internet.")
        p.end()
