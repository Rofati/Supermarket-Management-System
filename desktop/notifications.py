from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
)


class NotificationDialog(QDialog):

    CONFIG = {
        "success": {
            "icon": "✓",
            "subtitle": "Operation completed",
            "accent": "#059669",
            "accent_hover": "#047857",
            "badge_bg": "#DCFCE7",
            "badge_border": "#BBF7D0",
        },
        "error": {
            "icon": "×",
            "subtitle": "Something went wrong",
            "accent": "#DC2626",
            "accent_hover": "#B91C1C",
            "badge_bg": "#FEE2E2",
            "badge_border": "#FECACA",
        },
        "warning": {
            "icon": "!",
            "subtitle": "Attention required",
            "accent": "#D97706",
            "accent_hover": "#B45309",
            "badge_bg": "#FEF3C7",
            "badge_border": "#FDE68A",
        },
        "information": {
            "icon": "i",
            "subtitle": "Information",
            "accent": "#2563EB",
            "accent_hover": "#1D4ED8",
            "badge_bg": "#EFF6FF",
            "badge_border": "#DBEAFE",
        },
        "question": {
            "icon": "?",
            "subtitle": "Please confirm",
            "accent": "#2563EB",
            "accent_hover": "#1D4ED8",
            "badge_bg": "#EFF6FF",
            "badge_border": "#DBEAFE",
        },
    }

    BUTTON_DEFINITIONS = (
        (QMessageBox.StandardButton.Cancel, "Cancel", "notificationSecondary"),
        (QMessageBox.StandardButton.Ignore, "Ignore", "notificationSecondary"),
        (QMessageBox.StandardButton.No, "No", "notificationSecondary"),
        (QMessageBox.StandardButton.Retry, "Retry", "notificationPrimary"),
        (QMessageBox.StandardButton.Yes, "Yes", "notificationPrimary"),
        (QMessageBox.StandardButton.Ok, "Continue", "notificationPrimary"),
    )

    ESCAPE_PRIORITY = (
        QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.Ok,
    )

    def __init__(
        self,
        parent,
        title,
        message,
        kind="information",
        buttons=None,
        default_button=None,
    ):
        super().__init__(parent)

        self.kind = kind
        self.config = self.CONFIG.get(kind, self.CONFIG["information"])
        self.result_button = QMessageBox.StandardButton.NoButton
        self._drag_offset = None
        self.buttons = (
            QMessageBox.StandardButton.Ok if buttons is None else buttons
        )

        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setMinimumWidth(380)
        self.setMaximumWidth(540)
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Minimum,
        )

        self.setup_ui(title, message, default_button)
        self.apply_styles()
        self.adjustSize()
        self.center_dialog()

    def setup_ui(self, title, message, default_button):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(0)

        card = QFrame()
        card.setObjectName("notificationCard")

        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(15, 23, 42, 48))
        card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 22, 24, 20)
        card_layout.setSpacing(15)

        header = QHBoxLayout()
        header.setSpacing(14)

        icon_label = QLabel(self.config["icon"])
        icon_label.setObjectName("notificationIcon")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setFixedSize(46, 46)

        heading_layout = QVBoxLayout()
        heading_layout.setSpacing(3)

        title_label = QLabel(str(title))
        title_label.setObjectName("notificationTitle")
        title_label.setWordWrap(True)

        status_label = QLabel(self.config["subtitle"])
        status_label.setObjectName("notificationSubtitle")

        heading_layout.addWidget(title_label)
        heading_layout.addWidget(status_label)

        header.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(heading_layout, 1)
        card_layout.addLayout(header)

        message_text = str(message)
        message_label = QLabel(message_text)
        message_label.setObjectName("notificationMessage")
        message_label.setWordWrap(True)
        message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        if len(message_text) > 320 or message_text.count("\n") > 7:
            scroll = QScrollArea()
            scroll.setObjectName("messageScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setMaximumHeight(220)
            scroll.setWidget(message_label)
            card_layout.addWidget(scroll)
        else:
            card_layout.addWidget(message_label)

        divider = QFrame()
        divider.setObjectName("notificationDivider")
        divider.setFixedHeight(1)
        card_layout.addWidget(divider)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        button_layout.addStretch()

        self.button_widgets = []

        for button_value, button_text, object_name in self.BUTTON_DEFINITIONS:
            if not (self.buttons & button_value):
                continue

            button = QPushButton(button_text)
            button.setObjectName(object_name)
            button.setMinimumWidth(96)
            button.setMinimumHeight(38)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda checked=False, value=button_value: self.finish(value)
            )

            button_layout.addWidget(button)
            self.button_widgets.append((button_value, button))

        card_layout.addLayout(button_layout)
        main_layout.addWidget(card)

        target_button = next(
            (btn for val, btn in self.button_widgets if val == default_button),
            self.button_widgets[-1][1] if self.button_widgets else None,
        )
        if target_button is not None:
            target_button.setDefault(True)
            target_button.setFocus()

    def finish(self, button):
        self.result_button = button
        self.accept()

    def reject(self):
        for candidate in self.ESCAPE_PRIORITY:
            if self.buttons & candidate:
                self.result_button = candidate
                break
        super().reject()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def center_dialog(self):
        parent = self.parentWidget()
        target_window = parent.window() if parent is not None else None

        if target_window is not None and target_window.isVisible():
            center = target_window.frameGeometry().center()
        else:
            screen = QApplication.primaryScreen()
            if screen is None:
                return
            center = screen.availableGeometry().center()

        x = center.x() - self.width() // 2
        y = center.y() - self.height() // 2

        screen = QApplication.screenAt(center) or QApplication.primaryScreen()
        if screen is not None:
            geometry = screen.availableGeometry()
            x = max(geometry.left(), min(x, geometry.right() - self.width()))
            y = max(geometry.top(), min(y, geometry.bottom() - self.height()))

        self.move(x, y)

    def apply_styles(self):
        accent = self.config["accent"]
        accent_hover = self.config["accent_hover"]
        badge_bg = self.config["badge_bg"]
        badge_border = self.config["badge_border"]

        self.setStyleSheet(f"""
            QDialog {{
                background-color: transparent;
            }}

            QFrame#notificationCard {{
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
            }}

            QLabel#notificationIcon {{
                background-color: {badge_bg};
                color: {accent};
                border: 1px solid {badge_border};
                border-radius: 23px;
                font-size: 22px;
                font-weight: 700;
            }}

            QLabel#notificationTitle {{
                color: #172033;
                font-size: 17px;
                font-weight: 700;
            }}

            QLabel#notificationSubtitle {{
                color: #64748B;
                font-size: 11px;
                font-weight: 600;
            }}

            QLabel#notificationMessage {{
                color: #334155;
                font-size: 13px;
                padding: 2px 0;
            }}

            QScrollArea#messageScroll,
            QScrollArea#messageScroll > QWidget > QWidget {{
                background-color: transparent;
                border: none;
            }}

            QFrame#notificationDivider {{
                background-color: #E2E8F0;
                border: none;
            }}

            QPushButton#notificationPrimary {{
                background-color: {accent};
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: 700;
            }}

            QPushButton#notificationPrimary:hover {{
                background-color: {accent_hover};
            }}

            QPushButton#notificationSecondary {{
                background-color: #E8EDF5;
                color: #334155;
                border: none;
                border-radius: 7px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: 700;
            }}

            QPushButton#notificationSecondary:hover {{
                background-color: #DCE4EF;
            }}
        """)


class Notification:

    @staticmethod
    def _show(
        parent,
        title,
        message,
        kind,
        buttons=None,
        default_button=None,
    ):
        dialog = NotificationDialog(
            parent,
            title,
            message,
            kind,
            buttons,
            default_button,
        )
        dialog.exec()
        return dialog.result_button

    @staticmethod
    def success(parent, message, title="Success"):
        return Notification._show(parent, title, message, "success")

    @staticmethod
    def information(parent, title, message):
        return Notification._show(parent, title, message, "information")

    @staticmethod
    def warning(parent, title, message):
        return Notification._show(parent, title, message, "warning")

    @staticmethod
    def error(parent, title, message):
        return Notification._show(parent, title, message, "error")

    @staticmethod
    def critical(parent, title, message):
        return Notification._show(parent, title, message, "error")

    @staticmethod
    def question(
        parent,
        title,
        message,
        buttons=(
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        ),
        defaultButton=QMessageBox.StandardButton.No,
    ):
        return Notification._show(
            parent,
            title,
            message,
            "question",
            buttons,
            defaultButton,
        )