"""Systèmes de coordonnées pris en charge et conversions (pyproj).

Lambert 93 (EPSG:2154) et coniques conformes CC42 à CC50 (EPSG:3942 à 3950),
toutes sur RGF93, en mètres. WGS84 (EPSG:4326) sert aux échanges avec le web.
"""
from __future__ import annotations

from functools import lru_cache

from pyproj import CRS, Transformer

WGS84 = 4326
LAMBERT93 = 2154
CC = {f"CC{z}": 3900 + z for z in range(42, 51)}  # CC42 -> 3942 ... CC50 -> 3950

SYSTEMES_PROJET: dict[int, str] = {LAMBERT93: "Lambert 93"} | {v: k for k, v in CC.items()}

# Emprise large de la France métropolitaine, Corse incluse (WGS84).
LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = -5.5, 10.0, 41.0, 51.5


def libelle(epsg: int) -> str:
    return f"{SYSTEMES_PROJET.get(epsg, CRS.from_epsg(epsg).name)} (EPSG:{epsg})"


def verifier_epsg_projet(epsg: int) -> None:
    if epsg not in SYSTEMES_PROJET:
        raise ValueError(
            f"EPSG:{epsg} n'est pas un système projet pris en charge "
            f"(Lambert 93 ou CC42 à CC50)."
        )


@lru_cache(maxsize=64)
def _transformer(src: int, dst: int) -> Transformer:
    return Transformer.from_crs(src, dst, always_xy=True)


def convertir(x: float, y: float, src: int, dst: int) -> tuple[float, float]:
    """Convertit un point. Ordre toujours (x, y) = (lon, lat) pour WGS84."""
    if src == dst:
        return x, y
    return _transformer(src, dst).transform(x, y)


def convertir_points(points, src: int, dst: int) -> list[tuple[float, float]]:
    if src == dst:
        return [tuple(p) for p in points]
    t = _transformer(src, dst)
    xs, ys = t.transform([p[0] for p in points], [p[1] for p in points])
    return list(zip(xs, ys))


def zone_cc_conseillee(lat: float) -> int:
    """Zone CC dont le parallèle d'origine est le plus proche (42 à 50)."""
    return 3900 + min(50, max(42, round(lat)))


def en_metropole(lon: float, lat: float) -> bool:
    return LON_MIN <= lon <= LON_MAX and LAT_MIN <= lat <= LAT_MAX
