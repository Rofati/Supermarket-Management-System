import sys
from pathlib import Path

from PySide6.QtCore import Qt


def resource_path(relative_path: str) -> str:
    base_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base_path / relative_path)


APP_STYLESHEET = """
QMainWindow, QWidget {
    font-family: "Segoe UI";
    font-size: 13px;
    color: #172033;
}

QWidget#pageRoot {
    background-color: #F3F6FB;
}

QDialog {
    background-color: #F3F6FB;
    color: #172033;
    font-family: "Segoe UI";
}

QFrame#card,
QFrame#panel,
QFrame#toolbarCard,
QFrame#tableCard,
QFrame#statCard,
QFrame#summaryCard,
QFrame#chartCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
}

QFrame#statCard[clickable="true"]:hover {
    background-color: #F8FAFC;
    border: 1px solid #93C5FD;
}

QFrame#balanceCard {
    background-color: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 10px;
}

QFrame#changeDueCard {
    background-color: #ECFDF5;
    border: 1px solid #A7F3D0;
    border-radius: 10px;
}

QFrame#paginationBar {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}

QFrame#emptyStateOverlay {
    background-color: rgba(255, 255, 255, 235);
    border: none;
    border-radius: 8px;
}

QLabel {
    color: #334155;
    background: transparent;
}

QLabel#statTitle,
QLabel#statCardTitle {
    color: #64748B;
    font-size: 11px;
    font-weight: 700;
}

QLabel#statValue,
QLabel#statCardValue {
    color: #172033;
    font-size: 24px;
    font-weight: 700;
}

QLabel#statDescription,
QLabel#statCardSubtitle,
QLabel#muted,
QLabel#statusLabel,
QLabel#paginationSummary {
    color: #64748B;
    font-size: 12px;
}

QLabel#paginationPage {
    color: #334155;
    font-size: 12px;
    font-weight: 600;
}

QLabel#emptyStateTitle {
    color: #334155;
    font-size: 14px;
    font-weight: 700;
}

QLabel#emptyStateSubtitle {
    color: #64748B;
    font-size: 12px;
}

QLabel#changeDueTitle {
    color: #047857;
    font-size: 11px;
    font-weight: 700;
}

QLabel#changeDueValue {
    color: #065F46;
    font-size: 20px;
    font-weight: 700;
}

QLabel#statusPill {
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#connectionDot {
    min-width: 9px;
    max-width: 9px;
    min-height: 9px;
    max-height: 9px;
    border-radius: 4px;
    background-color: #94A3B8;
}

QLabel#connectionDot[online="true"] {
    background-color: #10B981;
}

QLabel#connectionDot[online="false"] {
    background-color: #EF4444;
}

QLabel#connectionLabel {
    color: #64748B;
    font-size: 11px;
    font-weight: 600;
}

QLabel#connectionLabel[online="false"] {
    color: #DC2626;
}

QLabel#sectionTitle {
    color: #172033;
    font-size: 15px;
    font-weight: 700;
}

QLabel#dialogHeading,
QLabel#dialogTitle,
QLabel#checkoutHeading {
    color: #172033;
    font-size: 20px;
    font-weight: 700;
}

QLabel#dialogSubtitle {
    color: #64748B;
    font-size: 12px;
}

QLabel#imagePreview {
    background-color: #F8FAFC;
    border: 1px dashed #CBD5E1;
    border-radius: 8px;
    color: #64748B;
    font-size: 12px;
}

QLineEdit,
QTextEdit,
QComboBox,
QSpinBox,
QDoubleSpinBox,
QDateEdit {
    background-color: #F8FAFC;
    color: #172033;
    border: 1px solid #CBD5E1;
    border-radius: 7px;
    padding: 8px 12px;
    font-size: 13px;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}

QLineEdit:focus,
QTextEdit:focus,
QComboBox:focus,
QSpinBox:focus,
QDoubleSpinBox:focus,
QDateEdit:focus {
    background-color: #FFFFFF;
    border: 1px solid #2563EB;
}

QLineEdit:disabled,
QTextEdit:disabled,
QComboBox:disabled,
QSpinBox:disabled,
QDoubleSpinBox:disabled,
QDateEdit:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #172033;
    border: 1px solid #CBD5E1;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
}

QPushButton {
    background-color: #E8EDF5;
    color: #334155;
    border: none;
    border-radius: 7px;
    padding: 9px 15px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #DCE4EF;
}

QPushButton:disabled {
    background-color: #E2E8F0;
    color: #94A3B8;
}

QPushButton#paginationButton {
    background-color: #F1F5F9;
    color: #334155;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#paginationButton:hover {
    background-color: #E2E8F0;
}

QPushButton#paginationButton:disabled {
    background-color: #F8FAFC;
    border-color: #E2E8F0;
    color: #94A3B8;
}

QPushButton#primaryButton {
    background-color: #2563EB;
    color: #FFFFFF;
}

QPushButton#primaryButton:hover {
    background-color: #1D4ED8;
}

QPushButton#primaryButton:disabled {
    background-color: #93C5FD;
    color: #FFFFFF;
}

QPushButton#successButton {
    background-color: #059669;
    color: #FFFFFF;
}

QPushButton#successButton:hover {
    background-color: #047857;
}

QPushButton#successButton:disabled {
    background-color: #6EE7B7;
    color: #FFFFFF;
}

QPushButton#warningButton {
    background-color: #D97706;
    color: #FFFFFF;
}

QPushButton#warningButton:hover {
    background-color: #B45309;
}

QPushButton#warningButton:disabled {
    background-color: #FCD34D;
    color: #FFFFFF;
}

QPushButton#dangerButton {
    background-color: #DC2626;
    color: #FFFFFF;
}

QPushButton#dangerButton:hover {
    background-color: #B91C1C;
}

QPushButton#dangerButton:disabled {
    background-color: #FCA5A5;
    color: #FFFFFF;
}

QPushButton#dangerSoftButton {
    background-color: #FEE2E2;
    color: #B91C1C;
}

QPushButton#dangerSoftButton:hover {
    background-color: #FECACA;
}

QPushButton#quantityButton {
    background-color: #E2E8F0;
    color: #1E293B;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#quantityButton:hover {
    background-color: #CBD5E1;
}

QTabWidget::pane {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 10px;
    padding: 8px;
}

QTabBar::tab {
    background-color: #E8EDF5;
    color: #475569;
    padding: 10px 18px;
    margin-right: 4px;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    font-weight: 600;
}

QTabBar::tab:hover {
    background-color: #DCE4EF;
}

QTabBar::tab:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    color: #172033;
    gridline-color: #E2E8F0;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    selection-background-color: #DBEAFE;
    selection-color: #1E3A8A;
    font-size: 12px;
    outline: none;
}

QTableWidget::item {
    padding: 7px;
    border-bottom: 1px solid #E8EDF4;
}

QHeaderView::section {
    background-color: #F1F5F9;
    color: #475569;
    padding: 11px 8px;
    border: none;
    border-right: 1px solid #E2E8F0;
    border-bottom: 1px solid #CBD5E1;
    font-size: 11px;
    font-weight: 700;
}

QCheckBox {
    color: #334155;
    spacing: 8px;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border: 1px solid #94A3B8;
    border-radius: 4px;
    background-color: #FFFFFF;
}

QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #2563EB;
}

QScrollBar:vertical {
    background: #F1F5F9;
    width: 9px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 25px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}

QScrollBar:horizontal {
    background: #F1F5F9;
    height: 9px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal {
    background: #CBD5E1;
    min-width: 25px;
    border-radius: 4px;
}

QScrollBar::add-line, QScrollBar::sub-line {
    width: 0;
    height: 0;
}

QMessageBox {
    background-color: #FFFFFF;
    color: #172033;
}

QMessageBox QLabel {
    color: #334155;
    padding: 8px;
    min-width: 220px;
}

QMessageBox QPushButton {
    background-color: #2563EB;
    color: #FFFFFF;
    min-width: 75px;
}
"""


class FullScreenMixin:

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self._sync_fullscreen_button()

    def _sync_fullscreen_button(self):
        btn = getattr(self, "fullscreen_button", None)
        if btn is not None:
            btn.setText("Windowed (F11)" if self.isFullScreen() else "Full Screen (F11)")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.showNormal()
            self._sync_fullscreen_button()
        else:
            super().keyPressEvent(event)