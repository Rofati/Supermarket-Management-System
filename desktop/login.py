import requests

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QHBoxLayout, QCheckBox, QGraphicsDropShadowEffect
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

        self.setObjectName("pageRoot")
        self.setWindowTitle("RA Technologies | Supermarket Login")
        self.setMinimumSize(520, 620)
        self.resize(1100, 720)

        self.setStyleSheet("""
            QWidget#pageRoot {
                background-color: #F3F6FB;
            }
            QFrame#loginCard {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 16px;
            }
            QLabel#brand {
                color: #2563EB;
                font-size: 12px;
                font-weight: 700;
                letter-spacing: 2px;
            }
            QLabel#title {
                color: #172033;
                font-size: 26px;
                font-weight: 700;
            }
            QLabel#subtitle {
                color: #64748B;
                font-size: 13px;
            }
            QLabel#fieldLabel {
                color: #334155;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#loginBtn {
                background-color: #2563EB;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 14px;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton#loginBtn:hover {
                background-color: #1D4ED8;
            }
            QPushButton#loginBtn:disabled {
                background-color: #93C5FD;
                color: #FFFFFF;
            }
            QLabel#footer {
                color: #94A3B8;
                font-size: 11px;
            }
        """)

        self.build_ui()

    def build_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(24, 24, 24, 24)
        root_layout.setSpacing(0)

        root_layout.addStretch()

        # Centered card container
        center_row = QHBoxLayout()
        center_row.addStretch()

        card_wrapper = QVBoxLayout()
        card_wrapper.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card = QFrame()
        self.card.setObjectName("loginCard")
        self.card.setFixedWidth(420)

        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(35)
        shadow.setXOffset(0)
        shadow.setYOffset(8)
        shadow.setColor(QColor(15, 23, 42, 25))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(34, 36, 34, 30)
        card_layout.setSpacing(12)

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
        card_layout.addSpacing(4)
        card_layout.addWidget(title)
        card_layout.addWidget(subtitle)
        card_layout.addSpacing(22)

        username_label = QLabel("Username")
        username_label.setObjectName("fieldLabel")
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter your username")
        self.username_input.setMinimumHeight(46)

        password_label = QLabel("Password")
        password_label.setObjectName("fieldLabel")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter your password")
        self.password_input.setMinimumHeight(46)
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.username_input.returnPressed.connect(self.password_input.setFocus)
        self.password_input.returnPressed.connect(self.login)

        self.show_password = QCheckBox("Show password")
        self.show_password.toggled.connect(self.toggle_password)

        self.login_button = QPushButton("LOGIN")
        self.login_button.setObjectName("loginBtn")
        self.login_button.setMinimumHeight(48)
        self.login_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_button.clicked.connect(self.login)

        footer = QLabel("SECURE SYSTEM ACCESS")
        footer.setObjectName("footer")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card_layout.addWidget(username_label)
        card_layout.addWidget(self.username_input)
        card_layout.addSpacing(6)
        card_layout.addWidget(password_label)
        card_layout.addWidget(self.password_input)
        card_layout.addWidget(self.show_password)
        card_layout.addSpacing(14)
        card_layout.addWidget(self.login_button)
        card_layout.addSpacing(12)
        card_layout.addWidget(footer)

        company_footer = QLabel("Powered by RA TECHNOLOGIES")
        company_footer.setObjectName("footer")
        company_footer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card_wrapper.addWidget(self.card)
        card_wrapper.addSpacing(14)
        card_wrapper.addWidget(company_footer)

        center_row.addLayout(card_wrapper)
        center_row.addStretch()

        root_layout.addLayout(center_row)
        root_layout.addStretch()

        self.username_input.setFocus()

    def toggle_password(self, checked):
        self.password_input.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )

    def login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not username or not password:
            Notification.warning(
                self, "Missing Details", "Please enter your username and password."
            )
            return

        self.login_button.setEnabled(False)
        self.login_button.setText("AUTHENTICATING...")

        try:
            response = requests.post(
                API_URL,
                json={"username": username, "password": password},
                timeout=10,
            )

            if response.status_code == 200:
                data = response.json()
                self.token = data["token"]
                self.username = data["username"]
                self.user_data = data
                self.accept_login(data)
            else:
                try:
                    error_message = response.json().get(
                        "error", "Invalid username or password."
                    )
                except ValueError:
                    error_message = "Unable to process login."
                Notification.warning(self, "Login Failed", error_message)

        except requests.exceptions.Timeout:
            Notification.warning(
                self, "Connection Timeout",
                "The server took too long to respond. Please try again."
            )
        except requests.exceptions.ConnectionError:
            Notification.error(
                self, "Connection Error",
                "Cannot connect to the supermarket server.\n\nPlease ensure Django is running."
            )
        except requests.exceptions.RequestException as error:
            Notification.error(self, "System Error", str(error))
        except (ValueError, KeyError, AttributeError):
            Notification.error(
                self, "Authentication Error",
                "The server returned an invalid login response."
            )
        finally:
            self.login_button.setEnabled(True)
            self.login_button.setText("LOGIN")

    def accept_login(self, data):
        self.hide()
        self.dashboard_window = DashboardWindow(data)
        self.dashboard_window.logout_requested.connect(self.handle_logout)
        self.dashboard_window.showMaximized()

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

        self.showMaximized()
        self.activateWindow()
        self.username_input.setFocus()