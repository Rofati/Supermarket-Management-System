
import requests

from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QCheckBox,
    QGraphicsDropShadowEffect
)

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from dashboard import DashboardWindow
from notifications import Notification


API_URL = "http://127.0.0.1:8000/api/auth/login/"


class LoginWindow(QWidget):

    def __init__(self):
        super().__init__()

        self.token = None
        self.username = None
        self.user_data = None
        self.dashboard_window = None

        self.setWindowTitle("RA Technologies | Supermarket Login")
        self.resize(480, 620)
        self.setMinimumSize(440, 580)

        self.setStyleSheet("""
            QWidget {
                font-family: Segoe UI;
            }

            QWidget#mainWindow {
                background-color: #f1f5f9;
            }

            QFrame#loginCard {
                background-color: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 18px;
            }

            QLabel#brand {
                color: #dc2626;
                font-size: 13px;
                font-weight: bold;
                letter-spacing: 2px;
            }

            QLabel#title {
                color: #0f172a;
                font-size: 27px;
                font-weight: bold;
            }

            QLabel#subtitle {
                color: #64748b;
                font-size: 13px;
            }

            QLabel#fieldLabel {
                color: #334155;
                font-size: 13px;
                font-weight: 600;
            }

            QLineEdit {
                background-color: #f8fafc;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 9px;
                padding: 12px 14px;
                font-size: 14px;
                selection-background-color: #dc2626;
                selection-color: white;
            }

            QLineEdit:hover {
                border: 1px solid #94a3b8;
            }

            QLineEdit:focus {
                background-color: white;
                border: 1px solid #dc2626;
            }

            QCheckBox {
                color: #475569;
                font-size: 13px;
                spacing: 9px;
            }

            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 1px solid #94a3b8;
                border-radius: 4px;
                background-color: white;
            }

            QCheckBox::indicator:hover {
                border: 1px solid #dc2626;
            }

            QCheckBox::indicator:checked {
                background-color: #dc2626;
                border: 1px solid #dc2626;
            }

            QPushButton#login {
                background-color: #dc2626;
                color: white;
                border: none;
                border-radius: 9px;
                padding: 14px;
                font-size: 14px;
                font-weight: bold;
            }

            QPushButton#login:hover {
                background-color: #b91c1c;
            }

            QPushButton#login:pressed {
                background-color: #991b1b;
            }

            QPushButton#login:disabled {
                background-color: #fca5a5;
                color: white;
            }

            QLabel#footer {
                color: #94a3b8;
                font-size: 11px;
            }
        """)

        self.build_ui()

    def build_ui(self):

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.setObjectName("mainWindow")

        # Login card
        self.card = QFrame()
        self.card.setObjectName("loginCard")
        self.card.setMaximumWidth(400)

        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(35)
        shadow.setXOffset(0)
        shadow.setYOffset(8)
        shadow.setColor(QColor(15, 23, 42, 25))

        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(32, 35, 32, 30)
        card_layout.setSpacing(12)

        # Branding
        brand = QLabel("RA TECHNOLOGIES")
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("RA SUPERMARKET")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel("Management & Point of Sale")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card_layout.addWidget(brand)
        card_layout.addSpacing(8)
        card_layout.addWidget(title)
        card_layout.addWidget(subtitle)

        card_layout.addSpacing(25)

        # Username
        username_label = QLabel("Username")
        username_label.setObjectName("fieldLabel")

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter your username")
        self.username_input.setMinimumHeight(48)

        # Password
        password_label = QLabel("Password")
        password_label.setObjectName("fieldLabel")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter your password")
        self.password_input.setMinimumHeight(48)
        self.password_input.setEchoMode(
            QLineEdit.EchoMode.Password
        )

        # Show password checkbox
        self.show_password = QCheckBox("Show password")
        self.show_password.setChecked(False)
        self.show_password.toggled.connect(self.toggle_password)

        # Login button
        self.login_button = QPushButton("LOGIN")
        self.login_button.setObjectName("login")
        self.login_button.setMinimumHeight(50)
        self.login_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_button.clicked.connect(self.login)

        # Keyboard support
        self.password_input.returnPressed.connect(self.login)

        card_layout.addWidget(username_label)
        card_layout.addWidget(self.username_input)

        card_layout.addSpacing(8)

        card_layout.addWidget(password_label)
        card_layout.addWidget(self.password_input)

        card_layout.addWidget(self.show_password)

        card_layout.addSpacing(15)

        card_layout.addWidget(self.login_button)

        card_layout.addSpacing(15)

        footer = QLabel("SECURE SYSTEM ACCESS")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setObjectName("footer")

        card_layout.addWidget(footer)

        main_layout.addWidget(self.card)

        # Company footer
        company_footer = QLabel("Powered by RA TECHNOLOGIES")
        company_footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        company_footer.setStyleSheet("""
            color: #94a3b8;
            font-size: 11px;
            margin-top: 15px;
        """)

        main_layout.addWidget(company_footer)

        self.username_input.setFocus()

    def toggle_password(self, checked):

        if checked:
            self.password_input.setEchoMode(
                QLineEdit.EchoMode.Normal
            )
        else:
            self.password_input.setEchoMode(
                QLineEdit.EchoMode.Password
            )

    def login(self):

        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not username or not password:

            Notification.warning(
                self,
                "Missing Details",
                "Please enter your username and password."
            )

            return

        self.login_button.setEnabled(False)
        self.login_button.setText("AUTHENTICATING...")

        try:

            response = requests.post(
                API_URL,
                json={
                    "username": username,
                    "password": password
                },
                timeout=10
            )

            if response.status_code == 200:

                data = response.json()

                self.token = data["token"]
                self.username = data["username"]
                self.user_data = data

                # Proceed directly to dashboard.
                # No welcome notification or Continue button.
                self.accept_login(data)

            else:

                try:
                    error_message = response.json().get(
                        "error",
                        "Invalid username or password."
                    )
                except ValueError:
                    error_message = "Unable to process login."

                Notification.warning(
                    self,
                    "Login Failed",
                    error_message
                )

        except requests.exceptions.Timeout:

            Notification.warning(
                self,
                "Connection Timeout",
                "The server took too long to respond. "
                "Please try again."
            )

        except requests.exceptions.ConnectionError:

            Notification.error(
                self,
                "Connection Error",
                "Cannot connect to the supermarket server.\n\n"
                "Please ensure Django is running."
            )

        except requests.exceptions.RequestException as error:

            Notification.error(
                self,
                "System Error",
                str(error)
            )

        except (ValueError, KeyError, AttributeError):

            Notification.error(
                self,
                "Authentication Error",
                "The server returned an invalid login response."
            )

        finally:

            self.login_button.setEnabled(True)
            self.login_button.setText("LOGIN")

    def accept_login(self, data):

        self.hide()

        self.dashboard_window = DashboardWindow(data)

        self.dashboard_window.logout_requested.connect(
            self.handle_logout
        )

        self.dashboard_window.show()

    def handle_logout(self):

        if self.dashboard_window:
            self.dashboard_window.close()
            self.dashboard_window = None

        self.token = None
        self.username = None
        self.user_data = None

        self.username_input.clear()
        self.password_input.clear()

        self.show_password.setChecked(False)

        self.show()
        self.activateWindow()
        self.username_input.setFocus()
