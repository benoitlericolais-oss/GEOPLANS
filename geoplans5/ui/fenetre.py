"""Fenêtre principale de GEO-PLANS 5."""
from __future__ import annotations

import logging
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThreadPool, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox, QPushButton, QSpinBox, QTabWidget,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from geoplans5 import __version__
from geoplans5.domain.model import (
    ClassePrecision, Exploitant, Page, Projet, Reponse, StatutReponse, TypePage, TypeSource,
)
from geoplans5.domain.symbologie import RESEAUX, couleur_reseau
from geoplans5.geo import crs
from geoplans5.io import geoplateforme as gp
from geoplans5.io import pdf_import
from geoplans5.io import projet_store as store
from geoplans5.services import import_service
from geoplans5.ui.carte import Carte
from geoplans5.ui.visionneuse import Visionneuse

log = logging.getLogger("geoplans5")
AVERTISSEMENT = ("Cette synthèse ne remplace pas les plans des exploitants : "
                 "la précision reste celle de la classe déclarée.")


class _Signaux(QObject):
    fini = Signal(object)
    erreur = Signal(str)


class _Tache(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn, self.s = fn, _Signaux()

    def run(self):
        try:
            self.s.fini.emit(self.fn())
        except Exception as exc:
            log.error("Tâche en échec : %s", traceback.format_exc())
            self.s.erreur.emit(str(exc))


class DialogueProjet(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouveau projet")
        f = QFormLayout(self)
        self.nom = QLineEdit()
        self.affaire = QLineEdit()
        self.consultation = QLineEdit()
        self.crs = QComboBox()
        for epsg in crs.SYSTEMES_PROJET:
            self.crs.addItem(crs.libelle(epsg), epsg)
        self.dossier = QLineEdit()
        b = QPushButton("Choisir…")
        b.clicked.connect(self._choisir)
        ligne = QHBoxLayout()
        ligne.addWidget(self.dossier)
        ligne.addWidget(b)
        f.addRow("Nom du projet", self.nom)
        f.addRow("N° d'affaire Enedis", self.affaire)
        f.addRow("N° de consultation DT", self.consultation)
        f.addRow("Système de coordonnées", self.crs)
        f.addRow("Dossier parent", ligne)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._valider)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.dossier.setText(QSettings().value("dernier_dossier", str(Path.home())))

    def _choisir(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier parent", self.dossier.text())
        if d:
            self.dossier.setText(d)

    def _valider(self):
        if not self.nom.text().strip() or not Path(self.dossier.text()).is_dir():
            QMessageBox.warning(self, "Nouveau projet", "Indiquez un nom et un dossier parent existant.")
            return
        self.accept()


class Fenetre(QMainWindow):
    def __init__(self):
        super().__init__()
        self.client = gp.ClientHTTP()
        self.pool = QThreadPool.globalInstance()
        self._taches: list[_Tache] = []
        self.projet: Projet | None = None
        self.dossier: Path | None = None
        self.modifie = False
        self._page_courante: Page | None = None

        self.setWindowTitle(f"GEO-PLANS {__version__}")
        self.resize(1400, 860)
        self._construire()
        self._etat_actions()

    # --- construction ------------------------------------------------------
    def _construire(self):
        tb = self.addToolBar("Projet")
        tb.setMovable(False)
        self.a_nouveau = self._action(tb, "Nouveau projet", self.nouveau, QKeySequence.New)
        self.a_ouvrir = self._action(tb, "Ouvrir…", self.ouvrir, QKeySequence.Open)
        self.a_enreg = self._action(tb, "Enregistrer", self.enregistrer, QKeySequence.Save)
        tb.addSeparator()
        self.a_import = self._action(tb, "Importer des fichiers (PDF, images, DXF, ZIP)…", self.importer_fichiers)
        self.a_import_dos = self._action(tb, "Importer un dossier…", self.importer_dossier)
        self.a_attendue = self._action(tb, "Ajouter une réponse attendue", self.ajouter_attendue)
        tb.addSeparator()
        self._action(tb, "Vider le cache carte", self.vider_cache)

        # Centre : carte + page
        self.onglets = QTabWidget()
        carte_w = QWidget()
        v = QVBoxLayout(carte_w)
        v.setContentsMargins(0, 0, 0, 0)
        barre = QHBoxLayout()
        self.adresse = QLineEdit()
        self.adresse.setPlaceholderText("Adresse du chantier, ex. 1 place de la Mairie, Villeurbanne")
        self.adresse.returnPressed.connect(self.rechercher)
        b = QPushButton("Rechercher")
        b.clicked.connect(self.rechercher)
        self.fond = QComboBox()
        self.fond.addItem("Plan IGN", gp.PLAN_IGN)
        self.fond.addItem("Orthophoto", gp.ORTHO)
        self.fond.currentIndexChanged.connect(lambda _: self.carte.changer_fond(self.fond.currentData()))
        barre.addWidget(self.adresse, 1)
        barre.addWidget(b)
        barre.addWidget(QLabel("Fond :"))
        barre.addWidget(self.fond)
        v.addLayout(barre)
        self.carte = Carte(self.client)
        self.carte.curseur.connect(self._coords)
        v.addWidget(self.carte, 1)
        self.onglets.addTab(carte_w, "Carte")
        self.visionneuse = Visionneuse()
        self.onglets.addTab(self.visionneuse, "Page")
        self.setCentralWidget(self.onglets)

        # Gauche : réponses et pages
        self.arbre = QTreeWidget()
        self.arbre.setHeaderLabels(["Réponse / page", "État"])
        self.arbre.setColumnWidth(0, 230)
        self.arbre.itemSelectionChanged.connect(self._selection)
        self._dock("Réponses DT-DICT", self.arbre, Qt.LeftDockWidgetArea)

        # Droite : fiche
        fiche = QWidget()
        f = QFormLayout(fiche)
        self.f_exploitant = QLineEdit()
        self.f_reseau = QComboBox()
        for k, (lib, _) in RESEAUX.items():
            self.f_reseau.addItem(lib, k)
        self.f_classe = QComboBox()
        for c in ClassePrecision:
            self.f_classe.addItem(c.value, c.value)
        self.f_statut = QComboBox()
        for s in StatutReponse:
            self.f_statut.addItem(s.value, s.value)
        self.f_date = QLineEdit()
        self.f_date.setPlaceholderText("AAAA-MM-JJ")
        self.f_echelle = QSpinBox()
        self.f_echelle.setRange(0, 100000)
        self.f_echelle.setPrefix("1:")
        self.f_echelle.setSpecialValueText("inconnue")
        self.f_type = QComboBox()
        for t in TypePage:
            self.f_type.addItem(t.value, t.value)
        self.f_appliquer = QPushButton("Appliquer")
        self.f_appliquer.clicked.connect(self.appliquer_fiche)
        f.addRow(QLabel("<b>Réponse</b>"))
        f.addRow("Exploitant", self.f_exploitant)
        f.addRow("Réseau", self.f_reseau)
        f.addRow("Classe", self.f_classe)
        f.addRow("Statut", self.f_statut)
        f.addRow("Date de réponse", self.f_date)
        f.addRow("Échelle", self.f_echelle)
        f.addRow(QLabel("<b>Page</b>"))
        f.addRow("Type", self.f_type)
        f.addRow(self.f_appliquer)
        self.manquantes = QListWidget()
        f.addRow(QLabel("<b>Réponses manquantes</b>"))
        f.addRow(self.manquantes)
        note = QLabel(AVERTISSEMENT)
        note.setWordWrap(True)
        note.setStyleSheet("color:#5F6F82")
        f.addRow(note)
        self.fiche = fiche
        self._dock("Fiche", fiche, Qt.RightDockWidgetArea)

        self.lbl_coords = QLabel("")
        self.statusBar().addPermanentWidget(self.lbl_coords)

    def _action(self, tb, texte, slot, raccourci=None):
        a = QAction(texte, self)
        a.triggered.connect(slot)
        if raccourci:
            a.setShortcut(raccourci)
        tb.addAction(a)
        return a

    def _dock(self, titre, widget, zone):
        d = QDockWidget(titre, self)
        d.setWidget(widget)
        d.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        self.addDockWidget(zone, d)

    def _etat_actions(self):
        ouvert = self.projet is not None
        for a in (self.a_enreg, self.a_import, self.a_import_dos, self.a_attendue):
            a.setEnabled(ouvert)
        self.fiche.setEnabled(ouvert)
        titre = f"GEO-PLANS {__version__}"
        if ouvert:
            titre += f" — {self.projet.nom}{' *' if self.modifie else ''} — {crs.libelle(self.projet.epsg)}"
        self.setWindowTitle(titre)

    def _marquer(self):
        self.modifie = True
        self._etat_actions()

    # --- tâches de fond ----------------------------------------------------
    def _lancer(self, fn, fini, message):
        self.statusBar().showMessage(message)
        t = _Tache(fn)
        self._taches.append(t)

        def _ok(r):
            self._taches.remove(t)
            self.statusBar().clearMessage()
            fini(r)

        def _ko(err):
            self._taches.remove(t)
            self.statusBar().clearMessage()
            QMessageBox.warning(self, "GEO-PLANS", err)

        t.s.fini.connect(_ok)
        t.s.erreur.connect(_ko)
        self.pool.start(t)

    # --- projet ------------------------------------------------------------
    def _peut_fermer(self) -> bool:
        if not (self.projet and self.modifie):
            return True
        r = QMessageBox.question(self, "GEO-PLANS", "Enregistrer les modifications du projet ?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            self.enregistrer()
            return True
        return r == QMessageBox.Discard

    def nouveau(self):
        if not self._peut_fermer():
            return
        d = DialogueProjet(self)
        if d.exec() != QDialog.Accepted:
            return
        nom = d.nom.text().strip()
        p = Projet(nom, epsg=d.crs.currentData(), numero_affaire=d.affaire.text().strip(),
                   numero_consultation=d.consultation.text().strip())
        dossier = Path(d.dossier.text()) / store.safe_nom(nom)
        try:
            store.creer(dossier, p)
        except Exception as exc:
            QMessageBox.warning(self, "Nouveau projet", str(exc))
            return
        QSettings().setValue("dernier_dossier", d.dossier.text())
        self._charger(dossier, p)

    def ouvrir(self):
        if not self._peut_fermer():
            return
        f, _ = QFileDialog.getOpenFileName(self, "Ouvrir un projet", QSettings().value("dernier_dossier", ""),
                                           f"Projet GEO-PLANS ({store.NOM_FICHIER})")
        if f:
            self.ouvrir_dossier(Path(f).parent)

    def ouvrir_dossier(self, dossier: Path):
        try:
            p = store.ouvrir(dossier)
        except Exception as exc:
            QMessageBox.warning(self, "Ouvrir", str(exc))
            return
        self._charger(dossier, p)
        problemes = store.verifier_sources(dossier, p)
        if problemes:
            QMessageBox.warning(self, "Sources", "Sources à vérifier :\n" + "\n".join(problemes))

    def _charger(self, dossier: Path, p: Projet):
        self.projet, self.dossier, self.modifie = p, Path(dossier), False
        self.carte.epsg = p.epsg
        self._rafraichir()
        self._etat_actions()
        if p.emprise:
            lon, lat = crs.convertir(*p.emprise[0], p.epsg, crs.WGS84)
            self.carte.centrer(lon, lat, 17)

    def enregistrer(self):
        if not self.projet:
            return
        store.enregistrer(self.dossier, self.projet)
        self.modifie = False
        self._etat_actions()
        self.statusBar().showMessage("Projet enregistré.", 3000)

    def closeEvent(self, e):
        if self._peut_fermer():
            self.carte.arreter()
            e.accept()
        else:
            e.ignore()

    # --- import ------------------------------------------------------------
    def importer_fichiers(self):
        fs, _ = QFileDialog.getOpenFileNames(
            self, "Importer des réponses", "",
            "Réponses (*.pdf *.zip *.png *.jpg *.jpeg *.tif *.tiff *.dxf *.dwg);;Tous les fichiers (*)")
        if fs:
            self._importer([Path(f) for f in fs])

    def importer_dossier(self):
        d = QFileDialog.getExistingDirectory(self, "Importer un dossier de réponses")
        if d:
            self._importer([Path(d)])

    def _importer(self, chemins):
        p, dossier = self.projet, self.dossier
        self._lancer(lambda: import_service.importer(dossier, p, chemins), self._import_fini,
                     "Import et analyse des fichiers…")

    def _import_fini(self, bilan: import_service.Bilan):
        self._marquer()
        self._rafraichir()
        lignes = [f"{len(bilan.importes)} fichier(s) importé(s)."]
        if bilan.deja_presents:
            lignes.append(f"Déjà présents : {', '.join(bilan.deja_presents)}")
        if bilan.ignores:
            lignes.append(f"Ignorés (format non pris en charge) : {', '.join(bilan.ignores)}")
        if bilan.erreurs:
            lignes.append("Erreurs :\n" + "\n".join(bilan.erreurs))
        lignes.append("\nVérifiez l'exploitant et le type proposés pour chaque page.")
        QMessageBox.information(self, "Import", "\n".join(lignes))

    def ajouter_attendue(self):
        ex = Exploitant("NOUVEL EXPLOITANT", "AUTRE")
        self.projet.exploitants.append(ex)
        self.projet.reponses.append(Reponse(ex.id))
        self._marquer()
        self._rafraichir()

    # --- arbre et fiche ----------------------------------------------------
    def _rafraichir(self):
        self.arbre.clear()
        p = self.projet
        if not p:
            return
        pages = {pg.id: pg for pg in p.pages}
        for rep in p.reponses:
            ex = p.exploitant(rep.exploitant_id)
            it = QTreeWidgetItem([f"{ex.nom} · {RESEAUX.get(ex.type_reseau, RESEAUX['AUTRE'])[0]}",
                                  f"{rep.statut.value} · classe {rep.classe.value}"])
            it.setData(0, Qt.UserRole, ("rep", rep.id))
            it.setForeground(0, Qt.black)
            it.setData(0, Qt.DecorationRole, _pastille(couleur_reseau(ex.type_reseau, ex.couleur)))
            self.arbre.addTopLevelItem(it)
            for pid in rep.page_ids:
                pg = pages[pid]
                src = next(s for s in p.sources if s.id == pg.source_id)
                f = QTreeWidgetItem([f"{src.nom_origine} · p.{pg.numero + 1}",
                                     pg.type.value + ("" if pg.type_confirme else " ?")])
                f.setData(0, Qt.UserRole, ("page", pg.id))
                it.addChild(f)
            it.setExpanded(True)
        self.manquantes.clear()
        for rep in p.reponses_manquantes():
            self.manquantes.addItem(p.exploitant(rep.exploitant_id).nom)

    def _selection(self):
        items = self.arbre.selectedItems()
        if not items or not self.projet:
            return
        genre, ident = items[0].data(0, Qt.UserRole)
        p = self.projet
        if genre == "page":
            self._page_courante = next(pg for pg in p.pages if pg.id == ident)
            rep = import_service.reponse_de_page(p, ident)
            self._afficher_page(self._page_courante)
        else:
            self._page_courante = None
            rep = next(r for r in p.reponses if r.id == ident)
        self._rep_courante = rep
        ex = p.exploitant(rep.exploitant_id)
        self.f_exploitant.setText(ex.nom)
        self.f_reseau.setCurrentIndex(max(0, self.f_reseau.findData(ex.type_reseau)))
        self.f_classe.setCurrentIndex(self.f_classe.findData(rep.classe.value))
        self.f_statut.setCurrentIndex(self.f_statut.findData(rep.statut.value))
        self.f_date.setText(rep.date_reponse or "")
        self.f_echelle.setValue(rep.echelle or 0)
        self.f_type.setEnabled(self._page_courante is not None)
        if self._page_courante:
            self.f_type.setCurrentIndex(self.f_type.findData(self._page_courante.type.value))

    def _afficher_page(self, pg: Page):
        src = next(s for s in self.projet.sources if s.id == pg.source_id)
        chemin = self.dossier / src.chemin_relatif
        if src.type is TypeSource.PDF:
            png = self.dossier / "cache" / f"page_{pg.id}.png"
            self._lancer(lambda: str(pdf_import.rendre_page(chemin, pg.numero, png)),
                         lambda r: self._montrer(r, pg), "Rendu de la page…")
        elif src.type is TypeSource.IMAGE:
            self._montrer(str(chemin), pg)
        else:
            self.statusBar().showMessage("Aperçu DXF/DWG prévu à l'étape suivante.", 4000)

    def _montrer(self, png, pg):
        self.visionneuse.afficher(png, pg.rotation_deg)
        self.onglets.setCurrentWidget(self.visionneuse)

    def appliquer_fiche(self):
        p = self.projet
        rep = getattr(self, "_rep_courante", None)
        if not p or rep is None:
            return
        nom = self.f_exploitant.text().strip().upper() or "À IDENTIFIER"
        reseau = self.f_reseau.currentData()
        ex = p.exploitant(rep.exploitant_id)
        autre = next((e for e in p.exploitants if e.nom == nom and e.id != ex.id), None)
        if autre:  # rattacher à un exploitant existant
            rep.exploitant_id = autre.id
            ex = autre
        ex.nom, ex.type_reseau = nom, reseau
        rep.classe = ClassePrecision(self.f_classe.currentData())
        rep.statut = StatutReponse(self.f_statut.currentData())
        rep.date_reponse = self.f_date.text().strip() or None
        rep.echelle = self.f_echelle.value() or None
        if self._page_courante:
            self._page_courante.type = TypePage(self.f_type.currentData())
            self._page_courante.type_confirme = True
        self._marquer()
        self._rafraichir()

    # --- carte -------------------------------------------------------------
    def rechercher(self):
        texte = self.adresse.text()
        self._lancer(lambda: gp.geocoder(self.client, texte), self._adresse_trouvee, "Recherche de l'adresse…")

    def _adresse_trouvee(self, res):
        if not res:
            QMessageBox.information(self, "Adresse", "Aucune adresse trouvée. Précisez la voie et la commune.")
            return
        a = res[0]
        self.carte.centrer(a.lon, a.lat, 18)
        self.onglets.setCurrentIndex(0)
        if self.projet:
            if not self.projet.commune:
                self.projet.commune, self.projet.code_insee = a.commune, a.code_insee
            x, y = crs.convertir(a.lon, a.lat, crs.WGS84, self.projet.epsg)
            if not self.projet.emprise:
                self.projet.emprise = [(x, y)]
            self._marquer()
        x, y = crs.convertir(a.lon, a.lat, crs.WGS84, self.carte.epsg)
        self.statusBar().showMessage(f"{a.libelle}  ·  X {x:,.2f}  Y {y:,.2f}".replace(",", " "), 10000)

    def _coords(self, lon, lat, x, y):
        self.lbl_coords.setText(
            f"{crs.SYSTEMES_PROJET.get(self.carte.epsg, '')}  X {x:,.2f}  Y {y:,.2f}   ·   "
            f"WGS84 {lat:.6f}, {lon:.6f}".replace(",", " "))

    def vider_cache(self):
        taille = self.client.taille_cache() / 1e6
        self.client.vider_cache()
        self.statusBar().showMessage(f"Cache carte vidé ({taille:.1f} Mo).", 4000)


def _pastille(couleur: str):
    from PySide6.QtGui import QColor, QPixmap
    pm = QPixmap(12, 12)
    pm.fill(QColor(couleur))
    return pm
