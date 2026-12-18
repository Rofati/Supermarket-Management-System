import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget
from PySide6.QtGui import QFont

from login import LoginWindow
from dashboard import DashboardWindow
from theme import APP_STYLESHEET


class AppWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("RA Technologies | Supermarket Login")
        self.setMinimumSize(1024, 680)
        self.resize(1360, 820)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.login_page = LoginWindow()
        self.login_page.login_successful.connect(self.open_dashboard)
        self.stack.addWidget(self.login_page)

        self.dashboard_page = None

    def open_dashboard(self, user_data):
        if self.dashboard_page is not None:
            self.stack.removeWidget(self.dashboard_page)
            self.dashboard_page.deleteLater()

        self.dashboard_page = DashboardWindow(user_data)
        self.dashboard_page.logout_requested.connect(self.handle_logout)

        self.stack.addWidget(self.dashboard_page)
        self.stack.setCurrentWidget(self.dashboard_page)
        self.setWindowTitle("RA Supermarket Management System")

    def handle_logout(self):
        self.stack.setCurrentWidget(self.login_page)
        self.setWindowTitle("RA Technologies | Supermarket Login")

        if self.dashboard_page is not None:
            self.stack.removeWidget(self.dashboard_page)
            self.dashboard_page.deleteLater()
            self.dashboard_page = None

        self.login_page.reset_form()


def main():
    app = QApplication(sys.argv)

    app.setApplicationName("RA Supermarket")
    app.setOrganizationName("RA Technologies")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(APP_STYLESHEET)

    window = AppWindow()
    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()