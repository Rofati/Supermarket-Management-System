import requests

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
    QTextEdit, QMessageBox, QFormLayout, QAbstractItemView, QFrame
)
from PySide6.QtCore import Qt

from notifications import Notification


BASE_URL = "http://127.0.0.1:8000/api/inventory/"


class CategoryForm(QDialog):

    def __init__(self, token, category=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.category = category

        self.setWindowTitle("Edit Category" if category else "Add Category")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        heading = QLabel("Edit Category" if category else "Add Category")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)

        form = QFormLayout()
        form.setSpacing(12)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter category name")
        self.name_input.setMinimumHeight(40)

        self.description_input = QTextEdit()
        self.description_input.setPlaceholderText("Enter category description (optional)")
        self.description_input.setMaximumHeight(100)

        form.addRow("Category Name:", self.name_input)
        form.addRow("Description:", self.description_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        cancel_button = QPushButton("Cancel")
        cancel_button.setMinimumHeight(40)
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton("Save Category")
        save_button.setObjectName("primaryButton")
        save_button.setMinimumHeight(40)
        save_button.clicked.connect(self.save_category)

        buttons.addStretch()
        buttons.addWidget(cancel_button)
        buttons.addWidget(save_button)
        layout.addLayout(buttons)

        if category:
            self.name_input.setText(category.get("name", ""))
            self.description_input.setPlainText(category.get("description", ""))

    def api_headers(self):
        return {"Authorization": f"Token {self.token}"}

    def save_category(self):
        name = self.name_input.text().strip()
        description = self.description_input.toPlainText().strip()

        if not name:
            Notification.warning(self, "Validation", "Category name is required.")
            return

        data = {"name": name, "description": description}

        try:
            if self.category:
                response = requests.patch(
                    BASE_URL + f"categories/{self.category['id']}/",
                    json=data, headers=self.api_headers(), timeout=15
                )
            else:
                response = requests.post(
                    BASE_URL + "categories/",
                    json=data, headers=self.api_headers(), timeout=15
                )

            response.raise_for_status()
            Notification.success(self, "Category saved successfully.")
            self.accept()

        except requests.RequestException as error:
            message = str(error)
            if error.response is not None:
                try:
                    message = str(error.response.json())
                except ValueError:
                    message = error.response.text
            Notification.error(self, "Save Failed", message)


class CategoriesDialog(QDialog):

    def __init__(self, token, parent=None):
        super().__init__(parent)

        self.token = token
        self.categories = []

        self.setWindowTitle("Category Management")
        self.resize(820, 560)

        self.build_interface()
        self.load_categories()

    def api_headers(self):
        return {"Authorization": f"Token {self.token}"}

    def build_interface(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        heading = QLabel("Product Categories")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")
        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 10, 14, 10)
        toolbar.setSpacing(8)

        add_button = QPushButton("+ Add Category")
        add_button.setObjectName("primaryButton")
        add_button.clicked.connect(self.add_category)

        edit_button = QPushButton("Edit Category")
        edit_button.clicked.connect(self.edit_category)

        delete_button = QPushButton("Delete Category")
        delete_button.setObjectName("dangerSoftButton")
        delete_button.clicked.connect(self.delete_category)

        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.load_categories)

        toolbar.addWidget(add_button)
        toolbar.addWidget(edit_button)
        toolbar.addWidget(delete_button)
        toolbar.addStretch()
        toolbar.addWidget(refresh_button)
        layout.addWidget(toolbar_card)

        table_card = QFrame()
        table_card.setObjectName("tableCard")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Category Name", "Description"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setAlternatingRowColors(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        table_layout.addWidget(self.table)
        layout.addWidget(table_card, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        layout.addWidget(self.status_label)

    def load_categories(self):
        try:
            response = requests.get(
                BASE_URL + "categories/", headers=self.api_headers(), timeout=15
            )
            response.raise_for_status()
            result = response.json()
            self.categories = result.get("results", []) if isinstance(result, dict) else result

            self.table.setRowCount(len(self.categories))
            for row, category in enumerate(self.categories):
                values = [
                    category.get("id", ""),
                    category.get("name", ""),
                    category.get("description", ""),
                ]
                for column, value in enumerate(values):
                    self.table.setItem(row, column, QTableWidgetItem(str(value)))

            self.status_label.setText(f"{len(self.categories)} category(s) displayed")

        except requests.RequestException as error:
            self.status_label.setText(f"Could not load categories: {error}")

    def selected_category(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.categories):
            Notification.warning(self, "Select Category", "Please select a category first.")
            return None
        return self.categories[row]

    def add_category(self):
        if CategoryForm(token=self.token, parent=self).exec():
            self.load_categories()

    def edit_category(self):
        category = self.selected_category()
        if category and CategoryForm(token=self.token, category=category, parent=self).exec():
            self.load_categories()

    def delete_category(self):
        category = self.selected_category()
        if not category:
            return

        confirm = Notification.question(
            self,
            "Confirm Deletion",
            f"Delete category '{category['name']}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            response = requests.delete(
                BASE_URL + f"categories/{category['id']}/",
                headers=self.api_headers(), timeout=15
            )
            response.raise_for_status()
            Notification.success(self, "Category deleted successfully.")
            self.load_categories()
        except requests.RequestException as error:
            message = str(error)
            if error.response is not None:
                try:
                    message = str(error.response.json())
                except ValueError:
                    message = error.response.text
            Notification.error(self, "Delete Failed", message)