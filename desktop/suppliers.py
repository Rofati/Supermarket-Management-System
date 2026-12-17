
import requests

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QDialog, QFormLayout, QTextEdit,
    QAbstractItemView, QFrame, QSizePolicy, QSpacerItem
)
from PySide6.QtCore import Qt


API_URL = "http://127.0.0.1:8000/api/inventory/suppliers/"


class SupplierForm(QDialog):

    def __init__(self, token, supplier=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.supplier = supplier
        self.supplier_id = supplier.get("id") if supplier else None

        self.setWindowTitle(
            "Edit Supplier" if supplier else "Add New Supplier"
        )
        self.setMinimumSize(380, 430)
        self.resize(520, 510)
        self.setSizeGripEnabled(True)

        self.setup_ui()
        self.apply_styles()

        if supplier:
            self.load_supplier_data()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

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

        layout.addWidget(heading)
        layout.addWidget(subtitle)

        form = QFormLayout()
        form.setSpacing(14)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        self.txt_name = QLineEdit()
        self.txt_contact = QLineEdit()
        self.txt_phone = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_address = QTextEdit()

        self.txt_address.setMinimumHeight(85)
        self.txt_address.setMaximumHeight(120)

        self.txt_name.setPlaceholderText("Enter supplier/business name")
        self.txt_contact.setPlaceholderText("Contact person's name")
        self.txt_phone.setPlaceholderText("Phone number")
        self.txt_email.setPlaceholderText("Email address")
        self.txt_address.setPlaceholderText("Physical address")

        self.txt_name.setMinimumHeight(40)
        self.txt_contact.setMinimumHeight(40)
        self.txt_phone.setMinimumHeight(40)
        self.txt_email.setMinimumHeight(40)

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
        self.btn_save = QPushButton("Save Supplier")

        self.btn_cancel.setObjectName("cancelButton")
        self.btn_save.setObjectName("saveButton")

        self.btn_cancel.setMinimumHeight(42)
        self.btn_save.setMinimumHeight(42)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save.clicked.connect(self.save_supplier)

        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_save)

        layout.addLayout(buttons)

    def load_supplier_data(self):
        self.txt_name.setText(self.supplier.get("name") or "")
        self.txt_contact.setText(
            self.supplier.get("contact_person") or ""
        )
        self.txt_phone.setText(self.supplier.get("phone") or "")
        self.txt_email.setText(self.supplier.get("email") or "")
        self.txt_address.setPlainText(
            self.supplier.get("address") or ""
        )

    def save_supplier(self):
        name = self.txt_name.text().strip()

        if not name:
            QMessageBox.warning(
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
            "address": self.txt_address.toPlainText().strip()
        }

        headers = {
            "Authorization": f"Token {self.token}"
        }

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
                QMessageBox.information(
                    self,
                    "Success",
                    "Supplier saved successfully."
                )
                self.accept()
            else:
                try:
                    error = response.json()
                except ValueError:
                    error = response.text

                QMessageBox.warning(
                    self,
                    "Save Failed",
                    f"Could not save supplier:\n{error}"
                )

        except requests.RequestException as error:
            QMessageBox.critical(
                self,
                "Connection Error",
                f"Could not connect to the server:\n{error}"
            )

    def apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #F3F6FB;
                color: #172033;
                font-family: "Segoe UI";
            }

            QLabel {
                color: #334155;
                font-size: 12px;
            }

            QLabel#dialogHeading {
                color: #172033;
                font-size: 23px;
                font-weight: 700;
            }

            QLabel#dialogSubtitle {
                color: #64748B;
                font-size: 12px;
            }

            QLineEdit, QTextEdit {
                background-color: #FFFFFF;
                color: #172033;
                border: 1px solid #DCE3ED;
                border-radius: 7px;
                padding: 9px;
                font-size: 13px;
                selection-background-color: #2563EB;
            }

            QLineEdit:focus, QTextEdit:focus {
                border: 1px solid #2563EB;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 10px 16px;
                font-size: 12px;
                font-weight: 600;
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
                color: white;
            }

            QPushButton#saveButton:hover {
                background-color: #1D4ED8;
            }
        """)


class SuppliersPage(QWidget):

    def __init__(self, token, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.suppliers = []

        self.setup_ui()
        self.apply_styles()
        self.load_suppliers()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(16)

        # PAGE HEADER
        heading_layout = QHBoxLayout()
        heading_layout.setSpacing(12)

        title_section = QVBoxLayout()
        title_section.setSpacing(4)

        title = QLabel("Supplier Management")
        title.setObjectName("pageTitle")

        subtitle = QLabel(
            "Manage your suppliers and their contact information."
        )
        subtitle.setObjectName("pageSubtitle")

        title_section.addWidget(title)
        title_section.addWidget(subtitle)

        heading_layout.addLayout(title_section)
        heading_layout.addStretch()

        self.btn_add = QPushButton("+  Add Supplier")
        self.btn_add.setObjectName("primaryButton")
        self.btn_add.setMinimumHeight(40)
        self.btn_add.clicked.connect(self.add_supplier)

        heading_layout.addWidget(self.btn_add)

        main_layout.addLayout(heading_layout)

        # SEARCH TOOLBAR CARD
        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")

        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 12, 14, 12)
        toolbar.setSpacing(10)

        self.txt_search = QLineEdit()
        self.txt_search.setObjectName("searchInput")
        self.txt_search.setMinimumHeight(42)
        self.txt_search.setPlaceholderText(
            "Search suppliers by name, contact person, phone or email..."
        )
        self.txt_search.textChanged.connect(self.filter_suppliers)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setObjectName("refreshButton")
        self.btn_refresh.setMinimumHeight(42)
        self.btn_refresh.setMinimumWidth(95)
        self.btn_refresh.clicked.connect(self.load_suppliers)

        toolbar.addWidget(self.txt_search, 1)
        toolbar.addWidget(self.btn_refresh)

        main_layout.addWidget(toolbar_card)

        # TABLE CARD
        table_card = QFrame()
        table_card.setObjectName("tableCard")

        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(10, 10, 10, 10)
        table_layout.setSpacing(0)

        self.table = QTableWidget()

        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Supplier Name",
            "Contact Person",
            "Phone",
            "Email",
            "Address",
            "Actions"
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
        self.table.verticalHeader().setDefaultSectionSize(56)

        header = self.table.horizontalHeader()

        # Flexible columns automatically use available width.
        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        # Actions receive enough space for both buttons.
        header.setSectionResizeMode(
            5, QHeaderView.ResizeMode.ResizeToContents
        )

        self.table.setColumnWidth(5, 150)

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

        table_layout.addWidget(self.table)

        main_layout.addWidget(table_card, 1)

        # FOOTER
        footer_layout = QHBoxLayout()

        self.lbl_count = QLabel("Total suppliers: 0")
        self.lbl_count.setObjectName("countLabel")

        footer_layout.addWidget(self.lbl_count)
        footer_layout.addStretch()

        main_layout.addLayout(footer_layout)

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Keep the actions column practical on smaller screens.
        if hasattr(self, "table"):
            available_width = self.table.viewport().width()

            if available_width < 650:
                self.table.setColumnWidth(5, 130)
            else:
                self.table.setColumnWidth(5, 155)

    def load_suppliers(self):
        headers = {
            "Authorization": f"Token {self.token}"
        }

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
                QMessageBox.warning(
                    self,
                    "Loading Failed",
                    f"Could not load suppliers.\n"
                    f"Server response: {response.status_code}"
                )

        except requests.RequestException as error:
            QMessageBox.critical(
                self,
                "Connection Error",
                f"Could not connect to the server:\n{error}"
            )

    def filter_suppliers(self):
        search_text = self.txt_search.text().strip().lower()

        filtered = []

        for supplier in self.suppliers:
            searchable = " ".join([
                str(supplier.get("name") or ""),
                str(supplier.get("contact_person") or ""),
                str(supplier.get("phone") or ""),
                str(supplier.get("email") or ""),
                str(supplier.get("address") or "")
            ]).lower()

            if search_text in searchable:
                filtered.append(supplier)

        self.display_suppliers(filtered)

    def display_suppliers(self, suppliers):
        self.table.setRowCount(0)

        for supplier in suppliers:
            row = self.table.rowCount()
            self.table.insertRow(row)

            values = [
                supplier.get("name", ""),
                supplier.get("contact_person", ""),
                supplier.get("phone", ""),
                supplier.get("email", ""),
                supplier.get("address", "")
            ]

            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value or ""))

                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignVCenter |
                    Qt.AlignmentFlag.AlignLeft
                )

                item.setToolTip(str(value or ""))

                self.table.setItem(row, column, item)

            # ACTION BUTTONS
            actions_widget = QWidget()

            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 4, 4, 4)
            actions_layout.setSpacing(5)

            btn_edit = QPushButton("Edit")
            btn_delete = QPushButton("Delete")

            btn_edit.setObjectName("editButton")
            btn_delete.setObjectName("deleteButton")

            btn_edit.setMinimumHeight(30)
            btn_delete.setMinimumHeight(30)

            btn_edit.setMinimumWidth(48)
            btn_delete.setMinimumWidth(58)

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
                lambda checked=False, s=supplier:
                self.edit_supplier(s)
            )

            btn_delete.clicked.connect(
                lambda checked=False, s=supplier:
                self.delete_supplier(s)
            )

            actions_layout.addWidget(btn_edit)
            actions_layout.addWidget(btn_delete)

            self.table.setCellWidget(row, 5, actions_widget)

        self.lbl_count.setText(
            f"Total suppliers: {len(suppliers)}"
        )

    def add_supplier(self):
        dialog = SupplierForm(self.token, parent=self)

        if dialog.exec():
            self.load_suppliers()

    def edit_supplier(self, supplier):
        dialog = SupplierForm(
            self.token,
            supplier=supplier,
            parent=self
        )

        if dialog.exec():
            self.load_suppliers()

    def delete_supplier(self, supplier):
        supplier_name = supplier.get("name", "this supplier")

        confirmation = QMessageBox.question(
            self,
            "Confirm Deletion",
            f"Are you sure you want to delete {supplier_name}?\n\n"
            "Products linked to this supplier will remain in the "
            "system, but their supplier association will be cleared.",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        headers = {
            "Authorization": f"Token {self.token}"
        }

        try:
            response = requests.delete(
                f"{API_URL}{supplier['id']}/",
                headers=headers,
                timeout=15
            )

            if response.status_code == 204:
                QMessageBox.information(
                    self,
                    "Deleted",
                    "Supplier deleted successfully."
                )
                self.load_suppliers()

            else:
                QMessageBox.warning(
                    self,
                    "Deletion Failed",
                    f"Could not delete supplier.\n"
                    f"Server response: {response.status_code}"
                )

        except requests.RequestException as error:
            QMessageBox.critical(
                self,
                "Connection Error",
                f"Could not connect to the server:\n{error}"
            )

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #F3F6FB;
                color: #172033;
                font-family: "Segoe UI";
                font-size: 13px;
            }

            QLabel#pageTitle {
                color: #172033;
                font-size: 25px;
                font-weight: 700;
            }

            QLabel#pageSubtitle {
                color: #64748B;
                font-size: 12px;
            }

            QFrame#toolbarCard,
            QFrame#tableCard {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
            }

            QLineEdit {
                background-color: #FFFFFF;
                color: #172033;
                border: 1px solid #DCE3ED;
                border-radius: 7px;
                padding: 9px 12px;
                font-size: 13px;
            }

            QLineEdit:focus {
                border: 1px solid #2563EB;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 9px 13px;
                font-weight: 600;
                font-size: 12px;
            }

            QPushButton#primaryButton {
                background-color: #2563EB;
                color: white;
                padding: 10px 17px;
            }

            QPushButton#primaryButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#refreshButton {
                background-color: #E8EDF5;
                color: #334155;
            }

            QPushButton#refreshButton:hover {
                background-color: #DCE4EF;
            }

            QPushButton#editButton {
                background-color: #2563EB;
                color: white;
                padding: 5px 7px;
                font-size: 11px;
            }

            QPushButton#editButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#deleteButton {
                background-color: #FEE2E2;
                color: #B91C1C;
                padding: 5px 7px;
                font-size: 11px;
            }

            QPushButton#deleteButton:hover {
                background-color: #FECACA;
            }

            QTableWidget {
                background-color: #FFFFFF;
                alternate-background-color: #F8FAFC;
                color: #334155;
                gridline-color: #E2E8F0;
                border: none;
                border-radius: 7px;
                selection-background-color: #DBEAFE;
                selection-color: #172033;
                font-size: 12px;
            }

            QTableWidget::item {
                padding: 7px;
                border-bottom: 1px solid #E8EDF4;
            }

            QHeaderView::section {
                background-color: #F1F5F9;
                color: #475569;
                padding: 12px 8px;
                border: none;
                border-right: 1px solid #E2E8F0;
                border-bottom: 1px solid #DCE3ED;
                font-size: 11px;
                font-weight: 700;
            }

            QLabel#countLabel {
                color: #64748B;
                font-size: 12px;
                font-weight: 600;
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
