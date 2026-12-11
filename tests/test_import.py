import zipfile
import pymupdf
from geoplans5.domain.model import Projet, TypePage, StatutReponse
from geoplans5.io import projet_store as store, pdf_import
from geoplans5.services import import_service

def pdf(chemin, pages):
    doc = pymupdf.open()
    for texte, traits in pages:
        pg = doc.new_page()
        pg.insert_text((50, 50), texte)
        for i in range(traits):
            pg.draw_line((10, 100 + i), (500, 100 + i))
    doc.save(chemin)

def test_detection_type_et_exploitant():
    assert pdf_import.proposer_type(pdf_import.normaliser("Récépissé de DT"), 0, 0) is TypePage.RECEPISSE
    assert pdf_import.proposer_type("", 200, 0) is TypePage.PLAN
    assert pdf_import.proposer_exploitant("GRDF - réseau de distribution")[0:2] == ("GRDF", "GAZ")
    assert pdf_import.proposer_exploitant("Orange UPR Sud-Est") == ("ORANGE", "TELECOM")

def test_import_pdf_zip_et_dossier(tmp_path):
    p = Projet("x"); store.creer(tmp_path / "proj", p)
    rep = tmp_path / "reponses"; rep.mkdir()
    pdf(rep / "GRDF.pdf", [("Récépissé de DT - GRDF", 0), ("Plan GRDF", 120)])
    pdf(tmp_path / "orange.pdf", [("Orange plan réseau", 80)])
    with zipfile.ZipFile(tmp_path / "lot.zip", "w") as z:
        z.write(tmp_path / "orange.pdf", "orange.pdf")
        z.writestr("../evasion.pdf", b"x")
    (rep / "notes.txt").write_text("x")
    b = import_service.importer(tmp_path / "proj", p, [rep, tmp_path / "lot.zip"])
    assert sorted(b.importes) == ["GRDF.pdf", "orange.pdf"]
    assert b.ignores == ["notes.txt"] and not b.erreurs
    noms = {e.nom: e for e in p.exploitants}
    assert set(noms) == {"GRDF", "ORANGE"}
    grdf = next(r for r in p.reponses if r.exploitant_id == noms["GRDF"].id)
    types = [pg.type for pg in p.pages if pg.id in grdf.page_ids]
    assert types == [TypePage.RECEPISSE, TypePage.PLAN]
    assert grdf.statut is StatutReponse.RECUE
    b2 = import_service.importer(tmp_path / "proj", p, [rep / "GRDF.pdf"])
    assert b2.deja_presents == ["GRDF.pdf"]
    png = pdf_import.rendre_page(tmp_path / "proj" / p.sources[0].chemin_relatif, 1, tmp_path / "c" / "p.png")
    assert png.stat().st_size > 1000
