"""Client Géoplateforme IGN (data.geopf.fr), repris de GEO-PLANS V4 sans Tkinter.

- géocodage direct et inverse (/geocodage/search, /geocodage/reverse)
- tuiles WMTS (Plan IGN v2, orthophotos) en Web Mercator (TILEMATRIXSET=PM)
- parcelles cadastrales en WFS (Parcellaire Express), dans le CRS demandé

Toutes les requêtes passent par http_get : cache disque, nouvelles tentatives,
et réutilisation d'une réponse périmée si le réseau est indisponible.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from geoplans5 import __version__

log = logging.getLogger("geoplans5.geoplateforme")

USER_AGENT = f"GEO-PLANS/{__version__} (outil de bureau)"
GEOCODE_URL = "https://data.geopf.fr/geocodage/search"
REVERSE_URL = "https://data.geopf.fr/geocodage/reverse"
WMTS_URL = "https://data.geopf.fr/wmts"
WFS_URL = "https://data.geopf.fr/wfs/ows"
TILE_SIZE = 256


@dataclass(frozen=True)
class FondWMTS:
    nom: str
    couche: str
    format: str
    zoom_max: int
    attribution: str


PLAN_IGN = FondWMTS("Plan IGN", "GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "image/png", 19, "© IGN - Plan IGN")
ORTHO = FondWMTS("Orthophoto", "ORTHOIMAGERY.ORTHOPHOTOS", "image/jpeg", 20, "© IGN - BD ORTHO")


# --- HTTP + cache ----------------------------------------------------------
def dossier_cache() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "GEO-PLANS" / "cache" / "http"


Fetcher = Callable[[str, float], bytes]


def _fetch_urllib(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as rep:
        return rep.read()


class ClientHTTP:
    def __init__(self, cache_dir: Path | None = None, fetcher: Fetcher | None = None,
                 timeout: float = 20.0, essais: int = 3, pause: float = 1.0):
        self.cache_dir = Path(cache_dir) if cache_dir else dossier_cache()
        self.fetcher = fetcher or _fetch_urllib
        self.timeout, self.essais, self.pause = timeout, essais, pause

    def _chemin(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".bin")

    def get(self, url: str, ttl: float | None = None) -> bytes:
        """ttl en secondes ; None = pas de cache. Réponse périmée réutilisée en cas d'échec."""
        chemin = self._chemin(url) if ttl is not None else None
        if chemin and chemin.exists() and time.time() - chemin.stat().st_mtime < ttl:
            return chemin.read_bytes()
        derniere: Exception | None = None
        for i in range(self.essais):
            try:
                data = self.fetcher(url, self.timeout)
                if chemin:
                    chemin.parent.mkdir(parents=True, exist_ok=True)
                    tmp = chemin.with_suffix(".tmp")
                    tmp.write_bytes(data)
                    os.replace(tmp, chemin)
                return data
            except urllib.error.HTTPError as exc:
                derniere = exc
                if exc.code not in (429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                derniere = exc
            if i + 1 < self.essais:
                time.sleep(self.pause * (2 ** i))
        if chemin and chemin.exists():
            log.warning("Réseau indisponible, réponse en cache réutilisée : %s", url)
            return chemin.read_bytes()
        raise ConnectionError(f"Échec de la requête réseau : {derniere}") from derniere

    def taille_cache(self) -> int:
        if not self.cache_dir.exists():
            return 0
        return sum(p.stat().st_size for p in self.cache_dir.glob("*.bin"))

    def vider_cache(self) -> None:
        for p in self.cache_dir.glob("*.bin"):
            p.unlink(missing_ok=True)


# --- géocodage --------------------------------------------------------------
@dataclass(frozen=True)
class Adresse:
    libelle: str
    lon: float
    lat: float
    score: float
    commune: str
    code_insee: str
    contexte: str


def _adresses(data: bytes) -> list[Adresse]:
    try:
        features = json.loads(data)["features"]
    except (ValueError, KeyError) as exc:
        raise ValueError("Réponse illisible du service de géocodage.") from exc
    res = []
    for f in features:
        p, (lon, lat) = f["properties"], f["geometry"]["coordinates"]
        res.append(Adresse(p.get("label", ""), lon, lat, float(p.get("score", 0)),
                           p.get("city", ""), p.get("citycode", ""), p.get("context", "")))
    return res


def geocoder(client: ClientHTTP, texte: str, limite: int = 5) -> list[Adresse]:
    texte = texte.strip()
    if len(texte) < 3:
        raise ValueError("L'adresse saisie est trop courte (3 caractères minimum).")
    q = urllib.parse.urlencode({"q": texte, "limit": limite, "index": "address"})
    return _adresses(client.get(f"{GEOCODE_URL}?{q}", ttl=30 * 86400))


def geocoder_inverse(client: ClientHTTP, lon: float, lat: float) -> Adresse | None:
    """Corrige le défaut de V4 : la commune suit le point quand on l'affine."""
    q = urllib.parse.urlencode({"lon": f"{lon:.7f}", "lat": f"{lat:.7f}", "limit": 1, "index": "address"})
    res = _adresses(client.get(f"{REVERSE_URL}?{q}", ttl=30 * 86400))
    return res[0] if res else None


# --- tuiles WMTS (Web Mercator) ---------------------------------------------
def lonlat_vers_tuile(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(lat)
    y = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n
    return x, y


def tuile_vers_lonlat(x: float, y: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lon, lat


def url_tuile(fond: FondWMTS, z: int, x: int, y: int) -> str:
    q = urllib.parse.urlencode({
        "SERVICE": "WMTS", "REQUEST": "GetTile", "VERSION": "1.0.0", "LAYER": fond.couche,
        "STYLE": "normal", "FORMAT": fond.format, "TILEMATRIXSET": "PM",
        "TILEMATRIX": z, "TILEROW": y, "TILECOL": x,
    })
    return f"{WMTS_URL}?{q}"


def tuile(client: ClientHTTP, fond: FondWMTS, z: int, x: int, y: int) -> bytes:
    if not 0 <= z <= fond.zoom_max:
        raise ValueError(f"Zoom {z} hors limites pour {fond.nom} (0 à {fond.zoom_max}).")
    return client.get(url_tuile(fond, z, x, y), ttl=60 * 86400)


# --- cadastre WFS -----------------------------------------------------------
def url_parcelles(bbox: tuple[float, float, float, float], epsg: int, couche: str = "parcelle") -> str:
    xmin, ymin, xmax, ymax = bbox
    q = urllib.parse.urlencode({
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
        "typeNames": f"CADASTRALPARCELS.PARCELLAIRE_EXPRESS:{couche}",
        "srsName": f"EPSG:{epsg}", "outputFormat": "application/json",
        "bbox": f"{xmin},{ymin},{xmax},{ymax},EPSG:{epsg}",
    })
    return f"{WFS_URL}?{q}"


def parcelles(client: ClientHTTP, bbox, epsg: int = 2154) -> list[dict]:
    """Parcelles (GeoJSON) intersectant l'emprise, coordonnées dans epsg."""
    data = client.get(url_parcelles(bbox, epsg), ttl=7 * 86400)
    try:
        return json.loads(data)["features"]
    except (ValueError, KeyError) as exc:
        raise ValueError("Réponse illisible du service cadastral.") from exc
