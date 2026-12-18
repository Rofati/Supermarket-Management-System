import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from login import LoginWindow
from theme import APP_STYLESHEET


def main():
    app = QApplication(sys.argv)

    app.setApplicationName("RA Supermarket")
    app.setOrganizationName("RA Technologies")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(APP_STYLESHEET)

    window = LoginWindow()
    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()