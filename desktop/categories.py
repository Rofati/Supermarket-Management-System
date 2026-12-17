
import requests

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QLineEdit, QTextEdit, QMessageBox,
    QFormLayout, QAbstractItemView
)
from PySide6.QtCore import Qt


BASE_URL = "http://127.0.0.1:8000/api/inventory/"

DARK_STYLE = """
QWidget {
    background-color: #111827;
    color: #F1F5F9;
    font-family: Segoe UI;
    font-size: 12px;
}

QLabel {
    color: #F1F5F9;
    background: transparent;
}

QLineEdit, QTextEdit {
    background-color: #1F2937;
    color: white;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 8px;
}

QPushButton {
    background-color: #263449;
    color: white;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 9px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #334155;
}

QPushButton#primary_button {
    background-color: #2563EB;
    color: white;
    border: none;
}

QPushButton#primary_button:hover {
    background-color: #1D4ED8;
}

QTableWidget {
    background-color: #172033;
    alternate-background-color: #1E293B;
    color: white;
    border: 1px solid #334155;
    gridline-color: #334155;
    selection-background-color: #1D4ED8;
    selection-color: white;
}

QHeaderView::section {
    background-color: #263449;
    color: white;
    padding: 10px;
    border: none;
    border-bottom: 1px solid #475569;
    font-weight: 700;
}
"""


class CategoryForm(QDialog):

    def __init__(self, token, category=None, parent=None):

        super().__init__(parent)

        self.token = token
        self.category = category

        self.setWindowTitle(
            "Edit Category" if category else "Add Category"
        )
        self.setMinimumWidth(400)
        self.setStyleSheet(DARK_STYLE)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter category name")

        self.description_input = QTextEdit()
        self.description_input.setPlaceholderText(
            "Enter category description (optional)"
        )
        self.description_input.setMaximumHeight(100)

        form.addRow("Category Name:", self.name_input)
        form.addRow("Description:", self.description_input)

        layout.addLayout(form)

        buttons = QHBoxLayout()

        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton("Save Category")
        save_button.setObjectName("primary_button")
        save_button.clicked.connect(self.save_category)

        buttons.addStretch()
        buttons.addWidget(cancel_button)
        buttons.addWidget(save_button)

        layout.addLayout(buttons)

        if category:
            self.name_input.setText(category.get("name", ""))
            self.description_input.setPlainText(
                category.get("description", "")
            )

    def api_headers(self):

        return {
            "Authorization": f"Token {self.token}"
        }

    def save_category(self):

        name = self.name_input.text().strip()
        description = self.description_input.toPlainText().strip()

        if not name:
            QMessageBox.warning(
                self,
                "Validation",
                "Category name is required."
            )
            return

        data = {
            "name": name,
            "description": description
        }

        try:

            if self.category:
                url = BASE_URL + f"categories/{self.category['id']}/"

                response = requests.patch(
                    url,
                    json=data,
                    headers=self.api_headers(),
                    timeout=15
                )

            else:
                url = BASE_URL + "categories/"

                response = requests.post(
                    url,
                    json=data,
                    headers=self.api_headers(),
                    timeout=15
                )

            response.raise_for_status()

            QMessageBox.information(
                self,
                "Success",
                "Category saved successfully."
            )

            self.accept()

        except requests.RequestException as error:

            message = str(error)

            if error.response is not None:
                try:
                    message = str(error.response.json())
                except ValueError:
                    message = error.response.text

            QMessageBox.critical(
                self,
                "Save Failed",
                message
            )


class CategoriesDialog(QDialog):

    def __init__(self, token, parent=None):

        super().__init__(parent)

        self.token = token
        self.categories = []

        self.setWindowTitle("Category Management")
        self.resize(750, 500)
        self.setStyleSheet(DARK_STYLE)

        self.build_interface()
        self.load_categories()

    def api_headers(self):

        return {
            "Authorization": f"Token {self.token}"
        }

    def build_interface(self):

        layout = QVBoxLayout(self)
        layout.setSpacing(15)

        heading = QLabel("Product Categories")
        heading.setStyleSheet(
            "font-size: 20px; font-weight: 700; color: white;"
        )

        layout.addWidget(heading)

        toolbar = QHBoxLayout()

        add_button = QPushButton("+ Add Category")
        add_button.setObjectName("primary_button")
        add_button.clicked.connect(self.add_category)

        edit_button = QPushButton("Edit Category")
        edit_button.clicked.connect(self.edit_category)

        delete_button = QPushButton("Delete Category")
        delete_button.clicked.connect(self.delete_category)

        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.load_categories)

        toolbar.addWidget(add_button)
        toolbar.addWidget(edit_button)
        toolbar.addWidget(delete_button)
        toolbar.addStretch()
        toolbar.addWidget(refresh_button)

        layout.addLayout(toolbar)

        self.table = QTableWidget()
        self.table.setColumnCount(3)

        self.table.setHorizontalHeaderLabels([
            "ID",
            "Category Name",
            "Description"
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
        self.table.setAlternatingRowColors(True)

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )

        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )

        layout.addWidget(self.table)

        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("color: #94A3B8;")

        layout.addWidget(self.status_label)

    def load_categories(self):

        try:

            response = requests.get(
                BASE_URL + "categories/",
                headers=self.api_headers(),
                timeout=15
            )

            response.raise_for_status()

            result = response.json()

            if isinstance(result, dict):
                self.categories = result.get("results", [])
            else:
                self.categories = result

            self.table.setRowCount(len(self.categories))

            for row, category in enumerate(self.categories):

                values = [
                    category.get("id", ""),
                    category.get("name", ""),
                    category.get("description", "")
                ]

                for column, value in enumerate(values):

                    item = QTableWidgetItem(str(value))
                    item.setForeground(Qt.GlobalColor.white)

                    self.table.setItem(row, column, item)

            self.status_label.setText(
                f"{len(self.categories)} category(s) displayed"
            )

        except requests.RequestException as error:

            self.status_label.setText(
                f"Could not load categories: {error}"
            )

    def selected_category(self):

        row = self.table.currentRow()

        if row < 0 or row >= len(self.categories):

            QMessageBox.warning(
                self,
                "Select Category",
                "Please select a category first."
            )

            return None

        return self.categories[row]

    def add_category(self):

        dialog = CategoryForm(
            token=self.token,
            parent=self
        )

        if dialog.exec():
            self.load_categories()

    def edit_category(self):

        category = self.selected_category()

        if not category:
            return

        dialog = CategoryForm(
            token=self.token,
            category=category,
            parent=self
        )

        if dialog.exec():
            self.load_categories()

    def delete_category(self):

        category = self.selected_category()

        if not category:
            return

        confirm = QMessageBox.question(
            self,
            "Confirm Deletion",
            f"Delete category '{category['name']}'?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        )

        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:

            response = requests.delete(
                BASE_URL + f"categories/{category['id']}/",
                headers=self.api_headers(),
                timeout=15
            )

            response.raise_for_status()

            QMessageBox.information(
                self,
                "Success",
                "Category deleted successfully."
            )

            self.load_categories()

        except requests.RequestException as error:

            message = str(error)

            if error.response is not None:
                try:
                    message = str(error.response.json())
                except ValueError:
                    message = error.response.text

            QMessageBox.critical(
                self,
                "Delete Failed",
                message
            )
