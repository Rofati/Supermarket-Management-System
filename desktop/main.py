import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QStackedWidget,
)

import endpoints
from api_client import api_client
from dashboard import DashboardWindow
from login import LoginWindow
from notifications import Notification
from settings_store import APP_NAME, ORG_NAME, settings_store
from theme import APP_STYLESHEET, resource_path


APP_USER_MODEL_ID = "RATechnologies.RASupermarket.Desktop.1"

LOGIN_TITLE = "RA Technologies Login"
DASHBOARD_TITLE = "RA Supermarket Management System"

LOGO_ASSET = "assets/logo.png"


class AppWindow(QMainWindow):

    def __init__(self, app_icon=None):
        super().__init__()

        self.setWindowTitle(LOGIN_TITLE)

        screen = QApplication.primaryScreen()

        if screen is not None:
            available = screen.availableGeometry()

            minimum_width = min(900, max(640, available.width() - 40))
            minimum_height = min(600, max(480, available.height() - 40))

            initial_width = min(1360, available.width())
            initial_height = min(820, available.height())

            self.setMinimumSize(
                minimum_width,
                minimum_height,
            )

            self.resize(
                initial_width,
                initial_height,
            )
        else:
            self.setMinimumSize(900, 600)
            self.resize(1360, 820)

        if app_icon and not app_icon.isNull():
            self.setWindowIcon(app_icon)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.login_page = LoginWindow()
        self.login_page.login_successful.connect(
            self.open_dashboard
        )

        self.stack.addWidget(self.login_page)

        self.dashboard_page = None
        self._handling_unauthorized = False

        api_client.unauthorized.connect(
            self.handle_session_expired
        )

    def _dashboard_window_title(self):
        store_name = (
            getattr(settings_store, "store_name", "") or ""
        ).strip()

        if store_name:
            return f"{store_name} Management System"

        return DASHBOARD_TITLE

    def refresh_window_title(self):
        if self.dashboard_page is not None:
            self.setWindowTitle(
                self._dashboard_window_title()
            )

    def _clear_dashboard(self):
        if self.dashboard_page is None:
            return

        dashboard = self.dashboard_page
        self.dashboard_page = None

        try:
            dashboard.logout_requested.disconnect()
        except (TypeError, RuntimeError):
            pass

        cancel_owner = (
            getattr(api_client, "cancel_owner", None)
            or getattr(api_client, "cancel_requests_for", None)
        )

        if callable(cancel_owner):
            cancel_owner(dashboard)

        self.stack.removeWidget(dashboard)
        dashboard.deleteLater()

    def open_dashboard(self, user_data):
        self._handling_unauthorized = False

        api_client.set_session(user_data)

        self._clear_dashboard()

        self.dashboard_page = DashboardWindow(user_data)

        self.dashboard_page.logout_requested.connect(
            lambda: self.handle_logout(notify_server=True)
        )

        self.stack.addWidget(self.dashboard_page)
        self.stack.setCurrentWidget(self.dashboard_page)

        self.refresh_window_title()

    def handle_session_expired(self):
        if (
            self.dashboard_page is None
            or self._handling_unauthorized
        ):
            return

        self._handling_unauthorized = True

        self.handle_logout(notify_server=False)

        Notification.warning(
            self,
            "Session Expired",
            "Your session has expired. Please login again.",
        )

    def handle_logout(self, notify_server=True):
        if notify_server and api_client.token:
            api_client.post(
                endpoints.AUTH_LOGOUT,
                auth=True,
                timeout=4,
                track_connection=False,
                on_success=lambda _data: None,
                on_error=lambda _err: None,
            )

        api_client.clear_session()

        self.stack.setCurrentWidget(self.login_page)
        self.setWindowTitle(LOGIN_TITLE)

        self._clear_dashboard()

        self.login_page.reset_form()

    def closeEvent(self, event):
        self._clear_dashboard()

        shutdown = (
            getattr(api_client, "shutdown", None)
            or getattr(api_client, "cancel_all", None)
        )

        if callable(shutdown):
            shutdown()

        super().closeEvent(event)


def _configure_windows_app_id():
    if sys.platform != "win32":
        return

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            APP_USER_MODEL_ID
        )
    except Exception:
        pass


def _load_app_icon():
    logo_path = Path(resource_path(LOGO_ASSET))

    if logo_path.is_file():
        return QIcon(str(logo_path))

    return QIcon()


def main():
    _configure_windows_app_id()

    # Preserve the original high-DPI scaling behaviour.
    # This must be set before QApplication is created.
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)

    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)

    app.setFont(
        QFont("Segoe UI", 10)
    )

    app.setStyleSheet(APP_STYLESHEET)

    app_icon = _load_app_icon()

    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = AppWindow(app_icon=app_icon)

    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()