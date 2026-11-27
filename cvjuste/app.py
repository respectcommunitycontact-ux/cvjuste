"""Point d'entrée de l'application."""
from __future__ import annotations

import sys
import traceback


def _crash_log_path():
    try:
        from .core.config import app_dir

        return app_dir() / "erreur.log"
    except Exception:
        import tempfile
        from pathlib import Path

        return Path(tempfile.gettempdir()) / "cvjuste_erreur.log"


def _report_crash(exc_text: str) -> None:
    """Écrit l'erreur dans un fichier et l'affiche, même si Qt n'a pas pu démarrer."""
    path = _crash_log_path()
    try:
        path.write_text(exc_text, encoding="utf-8")
    except Exception:
        pass
    msg = f"CV Juste n'a pas pu démarrer.\n\nLe détail est enregistré dans :\n{path}\n\n{exc_text[-1500:]}"
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, msg, "CV Juste : erreur", 0x10)
            return
        except Exception:
            pass
    print(msg, file=sys.stderr)


def main() -> int:
    selftest = "--selftest" in sys.argv
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        from .core.config import APP_NAME
        from .ui.main_window import MainWindow
        from .ui.widgets import init_fonts, stylesheet

        app = QApplication(sys.argv)
        app.setApplicationName(APP_NAME)
        app.setOrganizationName("CVJuste")
        app.setStyle("Fusion")
        init_fonts()
        app.setStyleSheet(stylesheet())
        win = MainWindow()
        win.show()
        if selftest:
            # utilisé par la compilation automatique : vérifie que l'exécutable démarre vraiment
            import reportlab, pdfplumber, docx  # noqa: F401,E401

            def done():
                print("SELFTEST OK", flush=True)
                (_crash_log_path().parent / "selftest_ok.txt").write_text("ok", encoding="utf-8")
                app.quit()

            QTimer.singleShot(1500, done)
        return app.exec()
    except Exception:
        _report_crash(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
