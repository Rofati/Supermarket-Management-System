import ctypes
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget
from PySide6.QtGui import QFont, QIcon

from api_client import api_client
from dashboard import DashboardWindow
from login import LoginWindow
from notifications import Notification
from theme import APP_STYLESHEET, resource_path


class AppWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("RA Technologies Login")
        self.setMinimumSize(1024, 680)
        self.resize(1360, 820)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.login_page = LoginWindow()
        self.login_page.login_successful.connect(self.open_dashboard)
        self.stack.addWidget(self.login_page)

        self.dashboard_page = None
        self._handling_unauthorized = False

        api_client.unauthorized.connect(self.handle_session_expired)

    def open_dashboard(self, user_data):
        self._handling_unauthorized = False
        api_client.set_session(user_data)

        if self.dashboard_page is not None:
            self.stack.removeWidget(self.dashboard_page)
            self.dashboard_page.deleteLater()

        self.dashboard_page = DashboardWindow(user_data)
        self.dashboard_page.logout_requested.connect(self.handle_logout)

        self.stack.addWidget(self.dashboard_page)
        self.stack.setCurrentWidget(self.dashboard_page)
        self.setWindowTitle("RA Supermarket Management System")

    def handle_session_expired(self):
        if self.dashboard_page is None or self._handling_unauthorized:
            return

        self._handling_unauthorized = True
        api_client.clear_session()
        self.handle_logout()
        Notification.warning(
            self,
            "Session Expired",
            "Your session has expired. Please login again.",
        )

    def handle_logout(self):
        api_client.clear_session()
        self.stack.setCurrentWidget(self.login_page)
        self.setWindowTitle("RA Technologies Login")

        if self.dashboard_page is not None:
            self.stack.removeWidget(self.dashboard_page)
            self.dashboard_page.deleteLater()
            self.dashboard_page = None

        self.login_page.reset_form()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "RATechnologies.RASupermarket.Desktop.1"
            )
        except Exception:
            pass

    app = QApplication(sys.argv)

    app.setApplicationName("RA Supermarket")
    app.setOrganizationName("RA Technologies")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(APP_STYLESHEET)

    logo_path = resource_path("assets/logo.png")
    app_icon = QIcon()
    if Path(logo_path).exists():
        app_icon = QIcon(logo_path)
        app.setWindowIcon(app_icon)
    else:
        print(f"[Logo Warning] File not found: {logo_path}")

    window = AppWindow()
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()