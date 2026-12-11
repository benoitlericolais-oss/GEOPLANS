import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtWidgets import QApplication
from geoplans5.domain.model import Projet
from geoplans5.io import projet_store as store

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

def test_fenetre_ouvre_un_projet(app, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from geoplans5.ui.fenetre import Fenetre
    from geoplans5.services import import_service
    import pymupdf
    p = Projet("Essai"); store.creer(tmp_path / "proj", p)
    doc = pymupdf.open(); pg = doc.new_page(); pg.insert_text((50, 50), "GRDF plan"); doc.save(tmp_path / "g.pdf")
    import_service.importer(tmp_path / "proj", p, [tmp_path / "g.pdf"]); store.enregistrer(tmp_path / "proj", p)
    f = Fenetre(); f.ouvrir_dossier(tmp_path / "proj")
    assert "Essai" in f.windowTitle()
    assert f.arbre.topLevelItemCount() == 1
    f.arbre.setCurrentItem(f.arbre.topLevelItem(0))
    assert f.f_exploitant.text() == "GRDF"
    f.f_exploitant.setText("grdf sud-est"); f.appliquer_fiche()
    q = f.projet; assert q.exploitants[0].nom == "GRDF SUD-EST" and f.modifie
    from geoplans5.domain.model import StatutReponse; assert q.reponses[0].statut is StatutReponse.RECUE
    f.carte.resize(400, 300); f.carte.grab()  # dessin de la carte sans réseau
    f.modifie = False; f.close()
