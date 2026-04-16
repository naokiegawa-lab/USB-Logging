from __future__ import annotations

import sys
import traceback

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QMessageBox

from ui.main_window import MainWindow


def _excepthook(exc_type, exc_value, exc_tb) -> None:
    """未捕捉例外をダイアログで表示する。"""
    msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    print(msg, file=sys.stderr)
    QMessageBox.critical(None, "予期しないエラー", msg)


def main() -> None:
    # Windows 11 の高 DPI スケーリングに対応
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("USB データロガー")
    app.setOrganizationName("usb-logger")

    sys.excepthook = _excepthook

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
