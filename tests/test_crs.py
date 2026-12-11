import pytest
from geoplans5.geo import crs

# Points de définition des projections (origines officielles RGF93) : valeurs exactes.
@pytest.mark.parametrize("epsg, lon, lat, x, y", [
    (2154, 3.0, 46.5, 700000.0, 6600000.0),      # Lambert 93
    (3942, 3.0, 42.0, 1700000.0, 1200000.0),     # CC42
    (3946, 3.0, 46.0, 1700000.0, 5200000.0),     # CC46 (Rhône)
    (3950, 3.0, 50.0, 1700000.0, 9200000.0),     # CC50
])
def test_origines_officielles(epsg, lon, lat, x, y):
    gx, gy = crs.convertir(lon, lat, crs.WGS84, epsg)
    assert gx == pytest.approx(x, abs=1e-3)
    assert gy == pytest.approx(y, abs=1e-3)

def test_toutes_les_zones_cc_sont_proposees():
    assert sorted(crs.SYSTEMES_PROJET) == [2154] + list(range(3942, 3951))

def test_aller_retour_l93_cc46_millimetrique():
    x, y = 842315.20, 6519870.45
    cx, cy = crs.convertir(x, y, 2154, 3946)
    bx, by = crs.convertir(cx, cy, 3946, 2154)
    assert (bx, by) == pytest.approx((x, y), abs=1e-3)

def test_conversion_de_liste_identique_au_point_par_point():
    pts = [(4.89, 45.77), (4.80, 45.75)]
    lot = crs.convertir_points(pts, 4326, 2154)
    un = [crs.convertir(*p, 4326, 2154) for p in pts]
    for a, b in zip(lot, un, strict=True):
        assert a == pytest.approx(b)

def test_epsg_refuse():
    with pytest.raises(ValueError):
        crs.verifier_epsg_projet(3857)

def test_zone_cc_conseillee():
    assert crs.zone_cc_conseillee(45.77) == 3946
    assert crs.zone_cc_conseillee(41.4) == 3942
