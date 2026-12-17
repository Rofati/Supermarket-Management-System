
import requests

from PySide6.QtWidgets import (
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QMessageBox,
    QCheckBox
)

from PySide6.QtCore import Qt

from dashboard import DashboardWindow


API_URL = "http://127.0.0.1:8000/api/auth/login/"


class LoginWindow(QWidget):

    def __init__(self):
        super().__init__()

        self.token = None
        self.username = None
        self.user_data = None
        self.dashboard_window = None

        self.setWindowTitle("RA Supermarket | Login")
        self.setFixedSize(420, 520)

        self.setStyleSheet("""
            QWidget {
                background-color: #f4f6fa;
                font-family: Segoe UI;
            }

            QLabel#title {
                font-size: 26px;
                font-weight: bold;
                color: #172554;
            }

            QLabel#subtitle {
                color: #64748b;
                font-size: 13px;
            }

            QLineEdit {
                background-color: white;
                color: #172554;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 12px;
                font-size: 14px;
                selection-background-color: #2563eb;
                selection-color: white;
            }

            QLineEdit:focus {
                border: 1px solid #2563eb;
            }

            QPushButton#login {
                background-color: #1d4ed8;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 13px;
                font-size: 15px;
                font-weight: bold;
            }

            QPushButton#login:hover {
                background-color: #1e40af;
            }

            QPushButton#login:disabled {
                background-color: #94a3b8;
            }

            QCheckBox {
                color: #475569;
                font-size: 12px;
            }
        """)

        self.build_ui()

    def build_ui(self):

        layout = QVBoxLayout()
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(18)

        layout.addStretch()

        title = QLabel("RA SUPERMARKET")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel("Management & Point of Sale")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Username")
        self.username_input.setMinimumHeight(45)

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setMinimumHeight(45)
        self.password_input.setEchoMode(
            QLineEdit.EchoMode.Password
        )

        self.show_password = QCheckBox("Show password")
        self.show_password.toggled.connect(
            self.toggle_password
        )

        self.login_button = QPushButton("LOGIN")
        self.login_button.setObjectName("login")
        self.login_button.setMinimumHeight(48)
        self.login_button.clicked.connect(self.login)

        self.password_input.returnPressed.connect(self.login)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(25)
        layout.addWidget(self.username_input)
        layout.addWidget(self.password_input)
        layout.addWidget(self.show_password)
        layout.addSpacing(10)
        layout.addWidget(self.login_button)

        layout.addStretch()

        footer = QLabel("Powered by RA LAB SYSTEMS")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setStyleSheet(
            "color: #94a3b8; font-size: 11px;"
        )

        layout.addWidget(footer)

        self.setLayout(layout)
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

    def show_message(self, title, heading, details, icon):

        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setIcon(icon)

        msg.setTextFormat(Qt.TextFormat.PlainText)
        msg.setText(heading)
        msg.setInformativeText(details)

        msg.setStandardButtons(
            QMessageBox.StandardButton.Ok
        )

        msg.setMinimumWidth(420)

        msg.setStyleSheet("""
            QMessageBox {
                background-color: #ffffff;
                min-width: 420px;
            }

            QLabel {
                color: #172554;
                font-family: Segoe UI;
                font-size: 14px;
                min-width: 340px;
            }

            QPushButton {
                background-color: #1d4ed8;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 24px;
                min-width: 80px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #1e40af;
            }
        """)

        msg.exec()

    def login(self):

        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not username or not password:

            self.show_message(
                "Missing Details",
                "LOGIN DETAILS REQUIRED",
                "Please enter your username and password.",
                QMessageBox.Icon.Warning
            )
            return

        self.login_button.setEnabled(False)
        self.login_button.setText("PLEASE WAIT...")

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

                self.show_message(
                    "Login Successful",
                    f"WELCOME, {self.username.upper()}!",
                    "You have successfully logged into "
                    "RA Supermarket.\n\n"
                    "Your authentication has been verified.",
                    QMessageBox.Icon.Information
                )

                self.accept_login(data)

            else:

                try:
                    error_message = response.json().get(
                        "error",
                        "Invalid username or password."
                    )
                except ValueError:
                    error_message = "Unable to process login."

                self.show_message(
                    "Login Failed",
                    "AUTHENTICATION FAILED",
                    error_message,
                    QMessageBox.Icon.Warning
                )

        except requests.exceptions.Timeout:

            self.show_message(
                "Connection Timeout",
                "SERVER NOT RESPONDING",
                "The server took too long to respond. "
                "Please try again.",
                QMessageBox.Icon.Warning
            )

        except requests.exceptions.ConnectionError:

            self.show_message(
                "Connection Error",
                "SERVER CONNECTION FAILED",
                "Cannot connect to the supermarket server.\n\n"
                "Please ensure Django is running.",
                QMessageBox.Icon.Critical
            )

        except requests.exceptions.RequestException as error:

            self.show_message(
                "System Error",
                "UNEXPECTED ERROR",
                str(error),
                QMessageBox.Icon.Critical
            )

        except (ValueError, KeyError):

            self.show_message(
                "Authentication Error",
                "INVALID SERVER RESPONSE",
                "The server returned an invalid login response.",
                QMessageBox.Icon.Critical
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

        self.show()
        self.activateWindow()
        self.username_input.setFocus()
