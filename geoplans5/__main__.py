"""Point d'entrée : python -m geoplans5 [--selftest]"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _journal():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "GEO-PLANS" / "logs"
    base.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(base / "geoplans5.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.getLogger().addHandler(h)
    logging.getLogger().setLevel(logging.INFO)


def selftest() -> int:
    """Vérifie que les bibliothèques embarquées se chargent (utile pour un .exe)."""
    import pymupdf, pyproj  # noqa: F401
    from PySide6 import QtWidgets  # noqa: F401
    from geoplans5.geo import crs
    x, y = crs.convertir(3.0, 46.5, 4326, 2154)
    assert abs(x - 700000) < 1e-3 and abs(y - 6600000) < 1e-3, (x, y)
    doc = pymupdf.open()
    doc.new_page()
    assert len(doc) == 1
    print("SELFTEST OK")
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    _journal()
    from PySide6.QtWidgets import QApplication
    from geoplans5.ui.fenetre import Fenetre
    app = QApplication(sys.argv)
    app.setOrganizationName("GEO-PLANS")
    app.setApplicationName("GEO-PLANS 5")
    f = Fenetre()
    f.show()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args and Path(args[0]).is_dir():
        f.ouvrir_dossier(Path(args[0]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
