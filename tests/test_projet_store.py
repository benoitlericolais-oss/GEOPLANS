import os, stat, pytest
from geoplans5.domain.model import (Projet, Exploitant, Reponse, StatutReponse, ClassePrecision,
    Page, TypePage, Calage, PointHomologue, MethodeCalage, TypeSource)
from geoplans5.io import projet_store as store

def projet_exemple():
    p = Projet(nom="Projet exemple", numero_affaire="AFFAIRE-TEST-0001",
               numero_consultation="CONSULTATION-TEST-0001", commune="VILLEURBANNE", code_insee="69266",
               emprise=[(846850.0, 6520850.0), (846950.0, 6520850.0), (846950.0, 6520950.0)])
    grdf = Exploitant("GRDF", "GAZ", sensible=True)
    p.exploitants.append(grdf)
    p.reponses.append(Reponse(grdf.id, StatutReponse.RECUE, "2026-10-20", ClassePrecision.B, 200))
    p.reponses.append(Reponse(grdf.id))
    pg = Page("src1", 0, TypePage.PLAN, recadrage=(10.0, 20.0, 300.0, 400.0))
    p.pages.append(pg)
    p.calages.append(Calage(pg.id, MethodeCalage.AFFINE,
                            [PointHomologue((1.0, 2.0), (846851.0, 6520852.0))], residus_m={"a": 0.2}))
    return p

def test_aller_retour_identique(tmp_path):
    p = projet_exemple()
    store.creer(tmp_path / "proj", p)
    q = store.ouvrir(tmp_path / "proj")
    assert q == p
    assert isinstance(q.calages[0].points[0].page_xy, tuple)
    assert q.reponses[0].classe is ClassePrecision.B

def test_dossiers_crees_et_pas_d_ecrasement(tmp_path):
    store.creer(tmp_path / "proj", Projet("x"))
    assert all((tmp_path / "proj" / d).is_dir() for d in store.SOUS_DOSSIERS)
    with pytest.raises(FileExistsError):
        store.creer(tmp_path / "proj", Projet("y"))

def test_version_inconnue_refusee(tmp_path):
    store.creer(tmp_path / "p", Projet("x"))
    f = tmp_path / "p" / store.NOM_FICHIER
    f.write_text(f.read_text(encoding="utf-8").replace('"schema_version": 1', '"schema_version": 99'), encoding="utf-8")
    with pytest.raises(store.ProjetIllisible):
        store.ouvrir(tmp_path / "p")

def test_fichier_corrompu(tmp_path):
    store.creer(tmp_path / "p", Projet("x"))
    (tmp_path / "p" / store.NOM_FICHIER).write_text("{pas du json", encoding="utf-8")
    with pytest.raises(store.ProjetIllisible):
        store.ouvrir(tmp_path / "p")

def test_import_source_copie_lecture_seule_et_dedoublonnage(tmp_path):
    p = Projet("x"); store.creer(tmp_path / "p", p)
    src = tmp_path / "GRDF reponse.pdf"; src.write_bytes(b"%PDF-1.4 test")
    s1 = store.importer_source(tmp_path / "p", p, src)
    s2 = store.importer_source(tmp_path / "p", p, src)
    assert s1 is s2 and len(p.sources) == 1
    assert s1.type is TypeSource.PDF
    copie = tmp_path / "p" / s1.chemin_relatif
    assert copie.read_bytes() == src.read_bytes()
    assert not os.access(copie, os.W_OK) or os.geteuid() == 0
    assert not (copie.stat().st_mode & stat.S_IWUSR)
    assert store.verifier_sources(tmp_path / "p", p) == []

def test_source_modifiee_detectee(tmp_path):
    p = Projet("x"); store.creer(tmp_path / "p", p)
    src = tmp_path / "a.pdf"; src.write_bytes(b"v1")
    s = store.importer_source(tmp_path / "p", p, src)
    copie = tmp_path / "p" / s.chemin_relatif
    copie.chmod(stat.S_IWUSR | stat.S_IRUSR); copie.write_bytes(b"v2")
    assert "modifié" in store.verifier_sources(tmp_path / "p", p)[0]
    copie.unlink()
    assert "absent" in store.verifier_sources(tmp_path / "p", p)[0]

def test_reponses_manquantes():
    p = projet_exemple()
    assert len(p.reponses_manquantes()) == 1
