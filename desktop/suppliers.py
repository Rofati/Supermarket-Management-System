
import requests

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QDialog, QFormLayout, QTextEdit,
    QAbstractItemView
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
        self.setMinimumWidth(450)

        self.setup_ui()
        self.apply_styles()

        if supplier:
            self.load_supplier_data()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(15)

        heading = QLabel(
            "Edit Supplier" if self.supplier else "Add New Supplier"
        )
        heading.setStyleSheet(
            "font-size: 20px; font-weight: bold; color: #F1F5F9;"
        )
        layout.addWidget(heading)

        form = QFormLayout()
        form.setSpacing(12)

        self.txt_name = QLineEdit()
        self.txt_contact = QLineEdit()
        self.txt_phone = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_address = QTextEdit()

        self.txt_address.setFixedHeight(85)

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

        buttons = QHBoxLayout()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_save = QPushButton("Save Supplier")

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
                background-color: #111827;
                color: #F1F5F9;
            }

            QLabel {
                color: #E5E7EB;
            }

            QLineEdit, QTextEdit {
                background-color: #1F2937;
                color: #F1F5F9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 9px;
                font-size: 13px;
            }

            QLineEdit:focus, QTextEdit:focus {
                border: 1px solid #2563EB;
            }

            QPushButton {
                background-color: #374151;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 16px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #4B5563;
            }

            QPushButton#saveButton {
                background-color: #2563EB;
            }
        """)

        self.btn_save.setObjectName("saveButton")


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
        main_layout.setContentsMargins(25, 25, 25, 25)
        main_layout.setSpacing(18)

        # PAGE HEADING
        heading_layout = QHBoxLayout()

        title_section = QVBoxLayout()

        title = QLabel("Supplier Management")
        title.setStyleSheet(
            "font-size: 25px; font-weight: bold; color: #F1F5F9;"
        )

        subtitle = QLabel(
            "Manage your suppliers and their contact information."
        )
        subtitle.setStyleSheet(
            "font-size: 13px; color: #9CA3AF;"
        )

        title_section.addWidget(title)
        title_section.addWidget(subtitle)

        heading_layout.addLayout(title_section)
        heading_layout.addStretch()

        self.btn_add = QPushButton("+ Add Supplier")
        self.btn_add.clicked.connect(self.add_supplier)

        heading_layout.addWidget(self.btn_add)

        main_layout.addLayout(heading_layout)

        # SEARCH AND REFRESH
        toolbar = QHBoxLayout()

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText(
            "Search by supplier name, contact person or phone..."
        )
        self.txt_search.textChanged.connect(self.filter_suppliers)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self.load_suppliers)

        toolbar.addWidget(self.txt_search)
        toolbar.addWidget(self.btn_refresh)

        main_layout.addLayout(toolbar)

        # SUPPLIER TABLE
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
        self.table.verticalHeader().setVisible(False)

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Interactive
        )
        header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Interactive
        )
        header.setSectionResizeMode(
            2, QHeaderView.ResizeMode.Interactive
        )
        header.setSectionResizeMode(
            3, QHeaderView.ResizeMode.Interactive
        )
        header.setSectionResizeMode(
            4, QHeaderView.ResizeMode.Interactive
        )
        header.setSectionResizeMode(
            5, QHeaderView.ResizeMode.Fixed
        )

        # COLUMN WIDTHS
        self.table.setColumnWidth(0, 180)  # Supplier Name
        self.table.setColumnWidth(1, 180)  # Contact Person
        self.table.setColumnWidth(2, 150)  # Phone
        self.table.setColumnWidth(3, 140)  # Email
        self.table.setColumnWidth(4, 150)  # Address
        self.table.setColumnWidth(5, 170)  # Actions

        self.table.setAlternatingRowColors(True)

        main_layout.addWidget(self.table)

        self.lbl_count = QLabel("Total suppliers: 0")
        self.lbl_count.setStyleSheet(
            "color: #9CA3AF; font-size: 12px;"
        )

        main_layout.addWidget(self.lbl_count)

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
                self.table.setItem(row, column, item)

            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(5)

            btn_edit = QPushButton("Edit")
            btn_delete = QPushButton("Delete")

            btn_edit.clicked.connect(
                lambda checked=False, s=supplier: self.edit_supplier(s)
            )

            btn_delete.clicked.connect(
                lambda checked=False, s=supplier: self.delete_supplier(s)
            )

            btn_edit.setObjectName("editButton")
            btn_delete.setObjectName("deleteButton")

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
                background-color: #111827;
                color: #F1F5F9;
                font-size: 13px;
            }

            QLineEdit {
                background-color: #1F2937;
                color: #F1F5F9;
                border: 1px solid #374151;
                border-radius: 6px;
                padding: 10px;
            }

            QLineEdit:focus {
                border: 1px solid #2563EB;
            }

            QPushButton {
                background-color: #374151;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 9px 13px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #4B5563;
            }

            QPushButton#editButton {
                background-color: #2563EB;
                padding: 6px 10px;
            }

            QPushButton#deleteButton {
                background-color: #DC2626;
                padding: 6px 10px;
            }

            QPushButton#editButton:hover {
                background-color: #1D4ED8;
            }

            QPushButton#deleteButton:hover {
                background-color: #B91C1C;
            }

            QTableWidget {
                background-color: #172033;
                alternate-background-color: #1E293B;
                color: #F1F5F9;
                gridline-color: #374151;
                border: 1px solid #374151;
                border-radius: 7px;
                selection-background-color: #1D4ED8;
            }

            QHeaderView::section {
                background-color: #263449;
                color: #F1F5F9;
                padding: 10px;
                border: none;
                border-bottom: 1px solid #475569;
                font-weight: bold;
            }
        """)
