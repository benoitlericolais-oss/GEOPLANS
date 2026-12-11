import json, os, time, urllib.error, pytest
from geoplans5.io import geoplateforme as gp

REPONSE = json.dumps({"features": [{"geometry": {"coordinates": [4.8902, 45.7719]},
    "properties": {"label": "1 Place Exemple 69100 Villeurbanne", "score": 0.97,
                   "city": "Villeurbanne", "citycode": "69266", "context": "69, Rhône"}}]}).encode()

class Faux:
    def __init__(self, reponses): self.reponses, self.urls = list(reponses), []
    def __call__(self, url, timeout):
        self.urls.append(url); r = self.reponses.pop(0)
        if isinstance(r, Exception): raise r
        return r

def client(tmp_path, reponses):
    f = Faux(reponses); return gp.ClientHTTP(tmp_path, f, pause=0), f

def test_geocodage(tmp_path):
    c, f = client(tmp_path, [REPONSE])
    a = gp.geocoder(c, "1 place exemple Villeurbanne")[0]
    assert (a.code_insee, a.commune) == ("69266", "Villeurbanne")
    assert "data.geopf.fr/geocodage/search" in f.urls[0]

def test_adresse_trop_courte(tmp_path):
    c, _ = client(tmp_path, [])
    with pytest.raises(ValueError):
        gp.geocoder(c, "ab")

def test_cache_evite_un_second_appel(tmp_path):
    c, f = client(tmp_path, [REPONSE])
    gp.geocoder(c, "1 place exemple"); gp.geocoder(c, "1 place exemple")
    assert len(f.urls) == 1

def test_reessai_sur_429_puis_succes(tmp_path):
    err = urllib.error.HTTPError("u", 429, "Too Many", {}, None)
    c, f = client(tmp_path, [err, REPONSE])
    assert gp.geocoder(c, "1 place exemple")
    assert len(f.urls) == 2

def test_cache_perime_reutilise_si_reseau_coupe(tmp_path):
    c, f = client(tmp_path, [REPONSE] + [urllib.error.URLError("hors ligne")] * 3)
    gp.geocoder(c, "1 place exemple")
    for p in tmp_path.glob("*.bin"):
        os.utime(p, (time.time() - 90 * 86400,) * 2)
    assert gp.geocoder(c, "1 place exemple")[0].commune == "Villeurbanne"

def test_echec_sans_cache(tmp_path):
    c, _ = client(tmp_path, [urllib.error.URLError("hors ligne")] * 3)
    with pytest.raises(ConnectionError):
        gp.geocoder(c, "1 place exemple")

def test_tuiles_aller_retour():
    x, y = gp.lonlat_vers_tuile(4.8902, 45.7719, 18)
    lon, lat = gp.tuile_vers_lonlat(x, y, 18)
    assert (lon, lat) == pytest.approx((4.8902, 45.7719), abs=1e-9)
    assert gp.lonlat_vers_tuile(0, 0, 0) == pytest.approx((0.5, 0.5))

def test_url_tuile_ortho():
    u = gp.url_tuile(gp.ORTHO, 18, 1, 2)
    assert "ORTHOIMAGERY.ORTHOPHOTOS" in u and "TILEROW=2" in u and "TILECOL=1" in u

def test_url_parcelles_en_l93():
    u = gp.url_parcelles((846850, 6520850, 846950, 6520950), 2154)
    assert "srsName=EPSG%3A2154" in u and "PARCELLAIRE_EXPRESS%3Aparcelle" in u
