
import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from login import LoginWindow


def apply_global_styles(app):
    """
    Global application styling.
    Centralises the appearance of standard Qt notification dialogs.
    """

    app.setFont(QFont("Segoe UI", 10))

    app.setStyleSheet("""
        /* GLOBAL MESSAGE BOX */

        QMessageBox {
            background-color: #FFFFFF;
            color: #172033;
            font-family: "Segoe UI";
            font-size: 13px;
        }

        QMessageBox QLabel {
            color: #334155;
            font-size: 13px;
            padding: 8px;
            min-width: 220px;
        }

        QMessageBox QPushButton {
            background-color: #2563EB;
            color: #FFFFFF;
            border: none;
            border-radius: 7px;
            padding: 9px 20px;
            min-width: 75px;
            min-height: 18px;
            font-size: 12px;
            font-weight: 600;
        }

        QMessageBox QPushButton:hover {
            background-color: #1D4ED8;
        }

        QMessageBox QPushButton:pressed {
            background-color: #1E40AF;
        }

        QMessageBox QPushButton:focus {
            border: 2px solid #93C5FD;
        }

        /* DEFAULT APPLICATION DIALOGS */

        QDialog {
            font-family: "Segoe UI";
        }
    """)


def main():
    app = QApplication(sys.argv)

    app.setApplicationName("RA Supermarket")
    app.setOrganizationName("RA Technologies")

    apply_global_styles(app)

    window = LoginWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
