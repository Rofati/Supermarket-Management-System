import requests

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QDialog, QFormLayout, QTextEdit, QAbstractItemView,
    QFrame, QSizePolicy, QMessageBox
)
from PySide6.QtCore import Qt

from notifications import Notification


API_URL = "http://127.0.0.1:8000/api/inventory/suppliers/"


def format_api_error(response):
    try:
        data = response.json()
    except ValueError:
        return response.text or f"Unexpected server error ({response.status_code})."

    if isinstance(data, dict):
        if "error" in data:
            return str(data["error"])
        if "detail" in data:
            return str(data["detail"])

        lines = []
        for field, value in data.items():
            label = str(field).replace("_", " ").title()
            if isinstance(value, list):
                message = ", ".join(str(v) for v in value)
            else:
                message = str(value)
            lines.append(f"{label}: {message}")

        return "\n".join(lines) if lines else str(data)

    if isinstance(data, list):
        return "\n".join(str(item) for item in data)

    return str(data)


class SupplierForm(QDialog):

    def __init__(self, token, supplier=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.supplier = supplier
        self.supplier_id = supplier.get("id") if supplier else None

        self.setWindowTitle(
            "Edit Supplier" if supplier else "Add New Supplier"
        )
        self.setMinimumSize(400, 440)
        self.resize(520, 520)
        self.setSizeGripEnabled(True)
        self.setModal(True)

        self.setup_ui()
        self.apply_styles()

        if supplier:
            self.load_supplier_data()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        heading_box = QVBoxLayout()
        heading_box.setSpacing(3)

        heading = QLabel(
            "Edit Supplier" if self.supplier else "Add New Supplier"
        )
        heading.setObjectName("dialogHeading")

        subtitle = QLabel(
            "Update supplier information."
            if self.supplier
            else "Enter the supplier's details below."
        )
        subtitle.setObjectName("dialogSubtitle")

        heading_box.addWidget(heading)
        heading_box.addWidget(subtitle)
        layout.addLayout(heading_box)

        form = QFormLayout()
        form.setSpacing(13)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        self.txt_name = QLineEdit()
        self.txt_contact = QLineEdit()
        self.txt_phone = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_address = QTextEdit()

        self.txt_name.setMinimumHeight(40)
        self.txt_contact.setMinimumHeight(40)
        self.txt_phone.setMinimumHeight(40)
        self.txt_email.setMinimumHeight(40)
        self.txt_address.setMinimumHeight(85)
        self.txt_address.setMaximumHeight(120)

        self.txt_name.setPlaceholderText("Enter supplier/business name")
        self.txt_contact.setPlaceholderText("Contact person's name")
        self.txt_phone.setPlaceholderText("Phone number")
        self.txt_email.setPlaceholderText("Email address")
        self.txt_address.setPlaceholderText("Physical address")

        form.addRow("Supplier Name:", self.txt_name)
        form.addRow("Contact Person:", self.txt_contact)
        form.addRow("Phone:", self.txt_phone)
        form.addRow("Email:", self.txt_email)
        form.addRow("Address:", self.txt_address)

        layout.addLayout(form)
        layout.addStretch()

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_save = QPushButton(
            "Update Supplier" if self.supplier else "Save Supplier"
        )

        self.btn_cancel.setObjectName("cancelButton")
        self.btn_save.setObjectName("saveButton")

        self.btn_cancel.setMinimumHeight(42)
        self.btn_save.setMinimumHeight(42)

        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save.clicked.connect(self.save_supplier)

        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_save)

        layout.addLayout(buttons)

    def load_supplier_data(self):
        self.txt_name.setText(self.supplier.get("name") or "")
        self.txt_contact.setText(self.supplier.get("contact_person") or "")
        self.txt_phone.setText(self.supplier.get("phone") or "")
        self.txt_email.setText(self.supplier.get("email") or "")
        self.txt_address.setPlainText(self.supplier.get("address") or "")

    def save_supplier(self):
        name = self.txt_name.text().strip()

        if not name:
            Notification.warning(
                self,
                "Missing Information",
                "Supplier name is required."
            )
            self.txt_name.setFocus()
            return

        data = {
            "name": name,
            "contact_person": self.txt_contact.text().strip(),
            "phone": self.txt_phone.text().strip(),
            "email": self.txt_email.text().strip(),
            "address": self.txt_address.toPlainText().strip(),
        }

        headers = {"Authorization": f"Token {self.token}"}

        self.btn_save.setEnabled(False)
        self.btn_cancel.setEnabled(False)

        try:
            if self.supplier_id:
                response = requests.patch(
                    f"{API_URL}{self.supplier_id}/",
                    json=data,
                    headers=headers,
                    timeout=15
                )
            else:
                response = requests.post(
                    API_URL,
                    json=data,
                    headers=headers,
                    timeout=15
                )

            if response.status_code in (200, 201):
                Notification.success(
                    self,
                    "Supplier updated successfully."
                    if self.supplier_id
                    else "Supplier saved successfully."
                )
                self.accept()
            else:
                Notification.error(
                    self,
                    "Save Failed",
                    f"Could not save supplier:\n{format_api_error(response)}"
                )

        except requests.RequestException as error:
            Notification.error(
                self,
                "Connection Error",
                f"Could not connect to the server:\n{error}"
            )
        finally:
            self.btn_save.setEnabled(True)
            self.btn_cancel.setEnabled(True)

    def apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #FFFFFF;
                color: #172033;
                font-family: "Segoe UI";
            }

            QLabel {
                color: #334155;
                font-size: 12px;
                background: transparent;
            }

            QLabel#dialogHeading {
                color: #172033;
                font-size: 21px;
                font-weight: 700;
            }

            QLabel#dialogSubtitle {
                color: #64748B;
                font-size: 12px;
            }

            QLineEdit, QTextEdit {
                background-color: #F8FAFC;
                color: #172033;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 9px 11px;
                font-size: 13px;
                selection-background-color: #2563EB;
                selection-color: #FFFFFF;
            }

            QLineEdit:focus, QTextEdit:focus {
                border: 1px solid #2563EB;
                background-color: #FFFFFF;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 10px 16px;
                font-size: 12px;
                font-weight: 700;
            }

            QPushButton#cancelButton {
                background-color: #E8EDF5;
                color: #334155;
            }

            QPushButton#cancelButton:hover {
                background-color: #DCE4EF;
            }

            QPushButton#saveButton {
                background-color: #2563EB;
                color: #FFFFFF;
            }

            QPushButton#saveButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton:disabled {
                background-color: #E2E8F0;
                color: #94A3B8;
            }
        """)


class SuppliersPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.suppliers = []

        self.setObjectName("pageRoot")
        self.setMinimumSize(820, 520)

        self.setup_ui()
        self.apply_styles()
        self.load_suppliers()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(12)

        # COMPACT HEADER BAR (DashboardWindow renders the main page title)
        header_card = QFrame()
        header_card.setObjectName("headerCard")

        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(16, 10, 16, 10)
        header_layout.setSpacing(12)

        title_section = QVBoxLayout()
        title_section.setSpacing(2)

        title = QLabel("Supplier Directory")
        title.setObjectName("sectionTitle")

        subtitle = QLabel(
            "Manage your suppliers and their contact information."
        )
        subtitle.setObjectName("muted")

        title_section.addWidget(title)
        title_section.addWidget(subtitle)

        header_layout.addLayout(title_section)
        header_layout.addStretch()

        self.lbl_count_badge = QLabel("0 suppliers")
        self.lbl_count_badge.setObjectName("countBadge")
        header_layout.addWidget(self.lbl_count_badge)

        self.btn_add = QPushButton("+  Add Supplier")
        self.btn_add.setObjectName("primaryButton")
        self.btn_add.setMinimumHeight(40)
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add.clicked.connect(self.add_supplier)
        header_layout.addWidget(self.btn_add)

        main_layout.addWidget(header_card)

        # SEARCH TOOLBAR
        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")

        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 12, 14, 12)
        toolbar.setSpacing(10)

        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("searchInput")
        self.txt_search.setMinimumHeight(40)
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.setPlaceholderText(
            "Search suppliers by name, contact person, phone, email or address..."
        )
        self.txt_search.textChanged.connect(self.filter_suppliers)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setObjectName("secondaryButton")
        self.btn_refresh.setMinimumHeight(40)
        self.btn_refresh.setMinimumWidth(95)
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.load_suppliers)

        toolbar.addWidget(self.txt_search, 1)
        toolbar.addWidget(self.btn_refresh)

        main_layout.addWidget(toolbar_card)

        # SUPPLIER TABLE
        table_card = QFrame()
        table_card.setObjectName("tableCard")

        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(12, 12, 12, 12)
        table_layout.setSpacing(10)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "SUPPLIER NAME",
            "CONTACT PERSON",
            "PHONE",
            "EMAIL",
            "ADDRESS",
            "ACTIONS",
        ])

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(54)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)

        self.table.setColumnWidth(2, 145)
        self.table.setColumnWidth(5, 156)

        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(True)
        self.table.setWordWrap(False)

        self.table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.table.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )

        table_layout.addWidget(self.table, 1)

        footer_layout = QHBoxLayout()
        self.lbl_count = QLabel("Total suppliers: 0")
        self.lbl_count.setObjectName("countLabel")
        footer_layout.addWidget(self.lbl_count)
        footer_layout.addStretch()

        table_layout.addLayout(footer_layout)
        main_layout.addWidget(table_card, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)

        if hasattr(self, "table"):
            available_width = self.table.viewport().width()
            if available_width > 0:
                if available_width < 700:
                    self.table.setColumnWidth(2, 120)
                    self.table.setColumnWidth(5, 136)
                else:
                    self.table.setColumnWidth(2, 145)
                    self.table.setColumnWidth(5, 156)

    def load_suppliers(self):
        headers = {"Authorization": f"Token {self.token}"}
        self.btn_refresh.setEnabled(False)

        try:
            response = requests.get(
                API_URL,
                headers=headers,
                timeout=15
            )

            if response.status_code == 200:
                result = response.json()

                if isinstance(result, dict):
                    self.suppliers = result.get("results", [])
                elif isinstance(result, list):
                    self.suppliers = result
                else:
                    self.suppliers = []

                self.filter_suppliers()
            else:
                Notification.warning(
                    self,
                    "Loading Failed",
                    f"Could not load suppliers.\n{format_api_error(response)}"
                )

        except requests.RequestException as error:
            Notification.error(
                self,
                "Connection Error",
                f"Could not connect to the server:\n{error}"
            )
        finally:
            self.btn_refresh.setEnabled(True)

    def filter_suppliers(self):
        search_text = self.txt_search.text().strip().lower()

        if not search_text:
            filtered = list(self.suppliers)
        else:
            filtered = [
                supplier for supplier in self.suppliers
                if search_text in " ".join([
                    str(supplier.get("name") or ""),
                    str(supplier.get("contact_person") or ""),
                    str(supplier.get("phone") or ""),
                    str(supplier.get("email") or ""),
                    str(supplier.get("address") or ""),
                ]).lower()
            ]

        self.display_suppliers(filtered, is_filtered=bool(search_text))

    def display_suppliers(self, suppliers, is_filtered=False):
        self.table.setRowCount(0)

        for supplier in suppliers:
            row = self.table.rowCount()
            self.table.insertRow(row)

            values = [
                supplier.get("name") or "",
                supplier.get("contact_person") or "-",
                supplier.get("phone") or "-",
                supplier.get("email") or "-",
                supplier.get("address") or "-",
            ]

            for column, value in enumerate(values):
                text = str(value)
                item = QTableWidgetItem(text)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignVCenter
                    | Qt.AlignmentFlag.AlignLeft
                )
                item.setToolTip("" if text == "-" else text)
                self.table.setItem(row, column, item)

            # ACTION BUTTONS
            actions_widget = QWidget()
            actions_widget.setStyleSheet("background: transparent;")

            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 4, 4, 4)
            actions_layout.setSpacing(5)

            btn_edit = QPushButton("Edit")
            btn_delete = QPushButton("Delete")

            btn_edit.setObjectName("editButton")
            btn_delete.setObjectName("dangerSoftButton")

            btn_edit.setMinimumHeight(30)
            btn_delete.setMinimumHeight(30)
            btn_edit.setMinimumWidth(48)
            btn_delete.setMinimumWidth(58)

            btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)

            btn_edit.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed
            )
            btn_delete.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed
            )

            btn_edit.setToolTip("Edit supplier")
            btn_delete.setToolTip("Delete supplier")

            btn_edit.clicked.connect(
                lambda checked=False, s=supplier: self.edit_supplier(s)
            )
            btn_delete.clicked.connect(
                lambda checked=False, s=supplier: self.delete_supplier(s)
            )

            actions_layout.addWidget(btn_edit)
            actions_layout.addWidget(btn_delete)

            self.table.setCellWidget(row, 5, actions_widget)
            self.table.setRowHeight(row, 54)

        shown = len(suppliers)
        total = len(self.suppliers)

        if is_filtered:
            self.lbl_count.setText(f"Showing {shown} of {total} suppliers")
            self.lbl_count_badge.setText(f"{shown} / {total} shown")
        else:
            unit = "supplier" if total == 1 else "suppliers"
            self.lbl_count.setText(f"Total suppliers: {total}")
            self.lbl_count_badge.setText(f"{total} {unit}")

    def add_supplier(self):
        dialog = SupplierForm(self.token, parent=self)
        if dialog.exec():
            self.load_suppliers()

    def edit_supplier(self, supplier):
        dialog = SupplierForm(self.token, supplier=supplier, parent=self)
        if dialog.exec():
            self.load_suppliers()

    def delete_supplier(self, supplier):
        supplier_name = supplier.get("name", "this supplier")

        confirmation = Notification.question(
            self,
            "Confirm Deletion",
            f"Are you sure you want to delete {supplier_name}?\n\n"
            "Products linked to this supplier will remain in the "
            "system, but their supplier association will be cleared."
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        headers = {"Authorization": f"Token {self.token}"}

        try:
            response = requests.delete(
                f"{API_URL}{supplier['id']}/",
                headers=headers,
                timeout=15
            )

            if response.status_code in (200, 204):
                Notification.success(
                    self,
                    "Supplier deleted successfully.",
                    title="Deleted"
                )
                self.load_suppliers()
            else:
                Notification.error(
                    self,
                    "Deletion Failed",
                    f"Could not delete supplier.\n{format_api_error(response)}"
                )

        except requests.RequestException as error:
            Notification.error(
                self,
                "Connection Error",
                f"Could not connect to the server:\n{error}"
            )

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget#pageRoot {
                background-color: #F3F6FB;
                color: #172033;
                font-family: "Segoe UI";
                font-size: 13px;
            }

            QFrame#headerCard,
            QFrame#toolbarCard,
            QFrame#tableCard {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
            }

            QLabel#sectionTitle {
                color: #172033;
                font-size: 15px;
                font-weight: 700;
                background: transparent;
            }

            QLabel#muted {
                color: #64748B;
                font-size: 12px;
                background: transparent;
            }

            QLabel#countBadge {
                background-color: #EFF6FF;
                color: #1D4ED8;
                padding: 5px 11px;
                border-radius: 10px;
                font-size: 11px;
                font-weight: 700;
            }

            QLineEdit {
                background-color: #F8FAFC;
                color: #172033;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 9px 12px;
                font-size: 13px;
                selection-background-color: #2563EB;
                selection-color: #FFFFFF;
            }

            QLineEdit:focus {
                border: 1px solid #2563EB;
                background-color: #FFFFFF;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 9px 14px;
                font-weight: 600;
                font-size: 12px;
            }

            QPushButton#primaryButton {
                background-color: #2563EB;
                color: #FFFFFF;
                padding: 10px 16px;
                font-weight: 700;
            }

            QPushButton#primaryButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#secondaryButton {
                background-color: #E8EDF5;
                color: #334155;
            }

            QPushButton#secondaryButton:hover {
                background-color: #DCE4EF;
            }

            QPushButton#editButton {
                background-color: #2563EB;
                color: #FFFFFF;
                padding: 5px 7px;
                font-size: 11px;
                font-weight: 700;
            }

            QPushButton#editButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#dangerSoftButton {
                background-color: #FEE2E2;
                color: #B91C1C;
                padding: 5px 7px;
                font-size: 11px;
                font-weight: 700;
            }

            QPushButton#dangerSoftButton:hover {
                background-color: #FECACA;
            }

            QPushButton:disabled {
                background-color: #E2E8F0;
                color: #94A3B8;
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

            QTableWidget::item:selected {
                background-color: #DBEAFE;
                color: #1E3A8A;
            }

            QHeaderView::section {
                background-color: #F1F5F9;
                color: #475569;
                padding: 10px 8px;
                border: none;
                border-right: 1px solid #E2E8F0;
                border-bottom: 1px solid #CBD5E1;
                font-size: 11px;
                font-weight: 700;
            }

            QLabel#countLabel {
                color: #64748B;
                font-size: 12px;
                font-weight: 600;
                background: transparent;
            }

            QScrollBar:vertical {
                background: #F1F5F9;
                width: 9px;
                margin: 0;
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
                margin: 0;
                border-radius: 4px;
            }

            QScrollBar::handle:horizontal {
                background: #CBD5E1;
                min-width: 25px;
                border-radius: 4px;
            }

            QScrollBar::add-line,
            QScrollBar::sub-line {
                width: 0;
                height: 0;
            }
        """)