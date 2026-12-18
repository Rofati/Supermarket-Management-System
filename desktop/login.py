import keyring
import requests
from keyring.errors import KeyringError, PasswordDeleteError

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QHBoxLayout, QCheckBox, QGraphicsDropShadowEffect,
    QToolButton
)
from PySide6.QtCore import Qt, Signal, QByteArray, QSettings, QSize, QRectF
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter, QPen, QPainterPath
from PySide6.QtSvg import QSvgRenderer

from notifications import Notification
from theme import resource_path


API_URL = "http://127.0.0.1:8000/api/auth/login/"
KEYRING_SERVICE = "RA_Supermarket_Desktop"


class TickCheckBox(QCheckBox):
    """Custom checkbox that always draws a crisp white tick when checked."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._box_size = 18
        self._spacing = 8
        self._hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):
        fm = self.fontMetrics()
        text_width = fm.horizontalAdvance(self.text())
        height = max(self._box_size, fm.height()) + 6
        width = self._box_size + self._spacing + text_width + 6
        return QSize(width, height)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        box_y = (self.height() - self._box_size) / 2.0
        box_rect = QRectF(1.0, box_y, self._box_size, self._box_size)

        if self.isChecked():
            fill = QColor("#1D4ED8") if self._hovered else QColor("#2563EB")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(box_rect, 4.0, 4.0)

            tick_path = QPainterPath()
            tick_path.moveTo(box_rect.left() + 4.3, box_rect.top() + 9.3)
            tick_path.lineTo(box_rect.left() + 7.6, box_rect.top() + 12.6)
            tick_path.lineTo(box_rect.left() + 13.8, box_rect.top() + 5.8)

            tick_pen = QPen(
                QColor("#FFFFFF"),
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(tick_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(tick_path)
        else:
            border_color = QColor("#2563EB") if self._hovered else QColor("#94A3B8")
            painter.setPen(QPen(border_color, 1.5))
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawRoundedRect(
                box_rect.adjusted(0.75, 0.75, -0.75, -0.75), 4.0, 4.0
            )

        text_rect = QRectF(
            box_rect.right() + self._spacing,
            0.0,
            self.width() - (box_rect.right() + self._spacing),
            float(self.height()),
        )
        painter.setPen(QColor("#334155"))
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )
        painter.end()


class LoginWindow(QWidget):

    login_successful = Signal(dict)

    EYE_OPEN_SVG = """
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"
            fill="none" stroke="#64748B" stroke-width="1.8"
            stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="12" cy="12" r="3"
              fill="none" stroke="#64748B" stroke-width="1.8"/>
    </svg>
    """

    EYE_OFF_SVG = """
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
      <path d="M17.9 17.9A10.7 10.7 0 0 1 12 19c-6.5 0-10-7-10-7a17.6 17.6 0 0 1 4.1-4.9"
            fill="none" stroke="#64748B" stroke-width="1.8"
            stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M9.9 5.2A9.8 9.8 0 0 1 12 5c6.5 0 10 7 10 7a17.6 17.6 0 0 1-2.5 3.4"
            fill="none" stroke="#64748B" stroke-width="1.8"
            stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M14.1 14.1a3 3 0 0 1-4.2-4.2"
            fill="none" stroke="#64748B" stroke-width="1.8"
            stroke-linecap="round" stroke-linejoin="round"/>
      <line x1="3" y1="3" x2="21" y2="21"
            stroke="#64748B" stroke-width="1.8"
            stroke-linecap="round"/>
    </svg>
    """

    def __init__(self):
        super().__init__()

        self.token = None
        self.username = None
        self.user_data = None
        self.password_visible = False

        self.settings = QSettings("RA Technologies", "RA Supermarket")
        self.eye_open_icon = self.create_svg_icon(self.EYE_OPEN_SVG)
        self.eye_off_icon = self.create_svg_icon(self.EYE_OFF_SVG)

        self.setObjectName("pageRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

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
            QLineEdit#passwordInput QToolButton {
                background: transparent;
                border: none;
                padding: 0 6px;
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
        self.load_saved_credentials()

    def create_svg_icon(self, svg_data, size=18):
        renderer = QSvgRenderer(QByteArray(svg_data.strip().encode("utf-8")))
        ratio = 2
        pixmap = QPixmap(size * ratio, size * ratio)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()

        pixmap.setDevicePixelRatio(ratio)
        return QIcon(pixmap)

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
        card_layout.setContentsMargins(34, 30, 34, 28)
        card_layout.setSpacing(12)

        logo_path = resource_path("assets/logo.png")
        logo_pixmap = QPixmap(logo_path)
        if not logo_pixmap.isNull():
            logo_label = QLabel()
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo_label.setPixmap(
                logo_pixmap.scaled(
                    76,
                    76,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            card_layout.addWidget(logo_label)
            card_layout.addSpacing(4)
        else:
            print(f"[Logo Warning] Could not load login logo: {logo_path}")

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
        card_layout.addSpacing(18)

        username_label = QLabel("Username")
        username_label.setObjectName("fieldLabel")
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter your username")
        self.username_input.setMinimumHeight(46)

        password_label = QLabel("Password")
        password_label.setObjectName("fieldLabel")
        self.password_input = QLineEdit()
        self.password_input.setObjectName("passwordInput")
        self.password_input.setPlaceholderText("Enter your password")
        self.password_input.setMinimumHeight(46)
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        # Inline eye toggle inside the right edge of the password field
        self.toggle_password_action = self.password_input.addAction(
            self.eye_open_icon, QLineEdit.ActionPosition.TrailingPosition
        )
        self.toggle_password_action.setToolTip("Show password")
        self.toggle_password_action.triggered.connect(self.toggle_password)

        eye_button = self.password_input.findChild(QToolButton)
        if eye_button is not None:
            eye_button.setCursor(Qt.CursorShape.PointingHandCursor)

        self.username_input.returnPressed.connect(self.password_input.setFocus)
        self.password_input.returnPressed.connect(self.login)

        self.remember_me = TickCheckBox("Remember me")

        remember_row = QHBoxLayout()
        remember_row.setContentsMargins(0, 2, 0, 2)
        remember_row.addStretch()
        remember_row.addWidget(self.remember_me)
        remember_row.addStretch()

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
        card_layout.addLayout(remember_row)
        card_layout.addSpacing(10)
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

    def set_password_visible(self, visible):
        self.password_visible = visible
        if visible:
            self.password_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_password_action.setIcon(self.eye_off_icon)
            self.toggle_password_action.setToolTip("Hide password")
        else:
            self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_password_action.setIcon(self.eye_open_icon)
            self.toggle_password_action.setToolTip("Show password")

    def toggle_password(self):
        self.set_password_visible(not self.password_visible)

    def keyPressEvent(self, event):
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and self.focusWidget() is self.login_button
            and self.login_button.isEnabled()
        ):
            self.login()
            return
        super().keyPressEvent(event)

    def load_saved_credentials(self):
        remember = str(self.settings.value("auth/remember_me", "0")).lower() in ("1", "true")
        username = str(self.settings.value("auth/username", "") or "")

        if remember and username:
            try:
                password = keyring.get_password(KEYRING_SERVICE, username)
            except KeyringError as err:
                print(f"[Keyring Load Error] {err}")
                password = None

            if password:
                self.username_input.setText(username)
                self.password_input.setText(password)
                self.remember_me.setChecked(True)
                self.login_button.setFocus()

    def save_credentials(self, username, password):
        prev_username = str(self.settings.value("auth/username", "") or "")

        if prev_username and (
            not self.remember_me.isChecked() or prev_username != username
        ):
            try:
                keyring.delete_password(KEYRING_SERVICE, prev_username)
            except (PasswordDeleteError, KeyringError):
                pass

        if self.remember_me.isChecked():
            try:
                keyring.set_password(KEYRING_SERVICE, username, password)
                self.settings.setValue("auth/username", username)
                self.settings.setValue("auth/remember_me", "1")
                self.settings.sync()
            except KeyringError as err:
                print(f"[Keyring Save Error] {err}")
                Notification.warning(
                    self,
                    "Save Failed",
                    f"Could not save password to Windows Credential Manager:\n{err}"
                )
                self.settings.setValue("auth/remember_me", "0")
                self.settings.sync()
        else:
            self.settings.remove("auth/username")
            self.settings.setValue("auth/remember_me", "0")
            self.settings.sync()

    def clear_saved_credentials(self):
        prev_username = str(self.settings.value("auth/username", "") or "")
        if prev_username:
            try:
                keyring.delete_password(KEYRING_SERVICE, prev_username)
            except (PasswordDeleteError, KeyringError):
                pass
        self.settings.remove("auth/username")
        self.settings.setValue("auth/remember_me", "0")
        self.settings.sync()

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
        data = None

        try:
            response = requests.post(
                API_URL,
                json={"username": username, "password": password},
                timeout=10,
            )

            if response.status_code == 200:
                payload = response.json()
                self.token = payload["token"]
                self.username = payload["username"]
                self.user_data = payload
                data = payload
            else:
                try:
                    error_message = response.json().get(
                        "error", "Invalid username or password."
                    )
                except ValueError:
                    error_message = f"Login failed (HTTP {response.status_code})."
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
        except (ValueError, KeyError, AttributeError) as error:
            print(f"[Login Parse Error] {error}")
            Notification.error(
                self, "Authentication Error",
                "The server returned an invalid login response."
            )
        finally:
            self.login_button.setEnabled(True)
            self.login_button.setText("LOGIN")

        if data is not None:
            self.save_credentials(username, password)
            self.login_successful.emit(data)

    def reset_form(self):
        self.token = None
        self.username = None
        self.user_data = None

        self.username_input.clear()
        self.password_input.clear()
        self.set_password_visible(False)
        self.remember_me.setChecked(False)

        self.load_saved_credentials()
        if not self.username_input.text():
            self.username_input.setFocus()