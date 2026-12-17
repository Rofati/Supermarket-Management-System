
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QWidget, QSizePolicy, QApplication,
    QGraphicsDropShadowEffect, QFrame, QMessageBox
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor


class NotificationDialog(QDialog):

    CONFIG = {
        "success": {
            "icon": "✓",
            "title_color": "#15803D",
            "accent": "#16A34A",
            "background": "#F0FDF4",
            "button": "#16A34A",
        },
        "error": {
            "icon": "×",
            "title_color": "#B91C1C",
            "accent": "#DC2626",
            "background": "#FEF2F2",
            "button": "#DC2626",
        },
        "warning": {
            "icon": "!",
            "title_color": "#B45309",
            "accent": "#D97706",
            "background": "#FFFBEB",
            "button": "#D97706",
        },
        "information": {
            "icon": "i",
            "title_color": "#1D4ED8",
            "accent": "#2563EB",
            "background": "#EFF6FF",
            "button": "#2563EB",
        },
        "question": {
            "icon": "?",
            "title_color": "#1D4ED8",
            "accent": "#2563EB",
            "background": "#EFF6FF",
            "button": "#2563EB",
        },
    }

    def __init__(
        self,
        parent,
        title,
        message,
        kind="information",
        buttons=None,
        default_button=None
    ):
        super().__init__(parent)

        self.kind = kind
        self.config = self.CONFIG.get(
            kind, self.CONFIG["information"]
        )

        self.result_button = QMessageBox.StandardButton.NoButton

        if buttons is None:
            buttons = QMessageBox.StandardButton.Ok

        self.buttons = buttons

        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowSystemMenuHint
        )
        self.setModal(True)
        self.setMinimumWidth(340)
        self.setMaximumWidth(520)
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Minimum
        )

        self.setup_ui(title, message, default_button)
        self.apply_styles()
        self.adjustSize()
        self.center_dialog()

    def setup_ui(self, title, message, default_button):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # MAIN CARD
        card = QFrame()
        card.setObjectName("notificationCard")

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 22)
        card_layout.setSpacing(16)

        # HEADER
        header = QHBoxLayout()
        header.setSpacing(13)

        icon_label = QLabel(self.config["icon"])
        icon_label.setObjectName("notificationIcon")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setFixedSize(46, 46)

        icon_label.setStyleSheet(
            f"""
            background-color: {self.config['background']};
            color: {self.config['accent']};
            border-radius: 23px;
            font-size: 25px;
            font-weight: bold;
            """
        )

        heading_layout = QVBoxLayout()
        heading_layout.setSpacing(4)

        title_label = QLabel(title)
        title_label.setObjectName("notificationTitle")
        title_label.setWordWrap(True)

        status_label = QLabel(
            {
                "success": "Operation completed",
                "error": "Something went wrong",
                "warning": "Attention required",
                "information": "Information",
                "question": "Please confirm",
            }.get(self.kind, "Notification")
        )
        status_label.setObjectName("notificationSubtitle")

        heading_layout.addWidget(title_label)
        heading_layout.addWidget(status_label)

        header.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(heading_layout, 1)

        card_layout.addLayout(header)

        # MESSAGE
        message_label = QLabel(str(message))
        message_label.setObjectName("notificationMessage")
        message_label.setWordWrap(True)
        message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        card_layout.addWidget(message_label)

        # DIVIDER
        divider = QFrame()
        divider.setObjectName("notificationDivider")
        divider.setFixedHeight(1)

        card_layout.addWidget(divider)

        # BUTTONS
        button_layout = QHBoxLayout()
        button_layout.setSpacing(9)
        button_layout.addStretch()

        button_definitions = [
            (
                QMessageBox.StandardButton.Yes,
                "Yes",
                "primary"
            ),
            (
                QMessageBox.StandardButton.No,
                "No",
                "secondary"
            ),
            (
                QMessageBox.StandardButton.Ok,
                "Continue",
                "primary"
            ),
            (
                QMessageBox.StandardButton.Cancel,
                "Cancel",
                "secondary"
            ),
            (
                QMessageBox.StandardButton.Retry,
                "Retry",
                "primary"
            ),
            (
                QMessageBox.StandardButton.Ignore,
                "Ignore",
                "secondary"
            ),
        ]

        self.button_widgets = []

        for button_value, button_text, button_type in button_definitions:
            if self.buttons & button_value:
                button = QPushButton(button_text)

                button.setObjectName(
                    "primaryButton"
                    if button_type == "primary"
                    else "secondaryButton"
                )

                button.setMinimumWidth(90)
                button.setMinimumHeight(38)
                button.setCursor(
                    Qt.CursorShape.PointingHandCursor
                )

                button.clicked.connect(
                    lambda checked=False, value=button_value:
                    self.finish(value)
                )

                button_layout.addWidget(button)
                self.button_widgets.append(
                    (button_value, button)
                )

        card_layout.addLayout(button_layout)
        main_layout.addWidget(card)

        # DEFAULT BUTTON
        if default_button:
            for value, button in self.button_widgets:
                if value == default_button:
                    button.setDefault(True)
                    button.setFocus()
                    break
        elif self.button_widgets:
            self.button_widgets[0][1].setDefault(True)

    def finish(self, button):
        self.result_button = button
        self.accept()

    def center_dialog(self):
        parent = self.parentWidget()

        if parent:
            parent_center = parent.mapToGlobal(
                parent.rect().center()
            )
            x = parent_center.x() - self.width() // 2
            y = parent_center.y() - self.height() // 2
        else:
            screen = QApplication.primaryScreen()

            if screen:
                geometry = screen.availableGeometry()
                x = geometry.center().x() - self.width() // 2
                y = geometry.center().y() - self.height() // 2
            else:
                return

        screen = QApplication.screenAt(
            parent_center if parent else
            self.rect().center()
        ) if QApplication.primaryScreen() else None

        if screen:
            geometry = screen.availableGeometry()
            x = max(geometry.left(), min(x, geometry.right() - self.width()))
            y = max(geometry.top(), min(y, geometry.bottom() - self.height()))

        self.move(x, y)

    def apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: transparent;
                font-family: "Segoe UI";
            }

            QFrame#notificationCard {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 14px;
            }

            QLabel#notificationTitle {
                color: #172033;
                font-size: 17px;
                font-weight: 700;
                background: transparent;
            }

            QLabel#notificationSubtitle {
                color: #94A3B8;
                font-size: 11px;
                background: transparent;
            }

            QLabel#notificationMessage {
                color: #475569;
                font-size: 13px;
                background: transparent;
                padding: 3px 0;
            }

            QFrame#notificationDivider {
                background-color: #EAEFF5;
                border: none;
            }

            QPushButton {
                border-radius: 7px;
                padding: 8px 15px;
                font-size: 12px;
                font-weight: 600;
            }

            QPushButton#primaryButton {
                background-color: #2563EB;
                color: white;
                border: none;
            }

            QPushButton#primaryButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#secondaryButton {
                background-color: #F1F5F9;
                color: #475569;
                border: 1px solid #E2E8F0;
            }

            QPushButton#secondaryButton:hover {
                background-color: #E2E8F0;
            }
        """)


class Notification:

    @staticmethod
    def _show(
        parent,
        title,
        message,
        kind,
        buttons=None,
        default_button=None
    ):
        dialog = NotificationDialog(
            parent,
            title,
            message,
            kind,
            buttons,
            default_button
        )

        dialog.exec()
        return dialog.result_button

    @staticmethod
    def success(parent, message, title="Success"):
        return Notification._show(
            parent, title, message, "success"
        )

    @staticmethod
    def information(parent, title, message):
        return Notification._show(
            parent, title, message, "information"
        )

    @staticmethod
    def warning(parent, title, message):
        return Notification._show(
            parent, title, message, "warning"
        )

    @staticmethod
    def error(parent, title, message):
        return Notification._show(
            parent, title, message, "error"
        )

    @staticmethod
    def critical(parent, title, message):
        return Notification._show(
            parent, title, message, "error"
        )

    @staticmethod
    def question(
        parent,
        title,
        message,
        buttons=(
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No
        ),
        defaultButton=QMessageBox.StandardButton.No
    ):
        return Notification._show(
            parent,
            title,
            message,
            "question",
            buttons,
            defaultButton
        )
