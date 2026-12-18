from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from api_client import APIError, api_client
from notifications import Notification


class CategoryForm(QDialog):

    def __init__(self, token=None, category=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.category = category
        self._saving = False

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

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setMinimumHeight(40)
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton("Save Category")
        self.save_button.setObjectName("primaryButton")
        self.save_button.setMinimumHeight(40)
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.clicked.connect(self.save_category)

        buttons.addStretch()
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

        if category:
            self.name_input.setText(category.get("name", ""))
            self.description_input.setPlainText(category.get("description", ""))

    def _set_saving(self, saving):
        self._saving = saving
        self.save_button.setEnabled(not saving)
        self.cancel_button.setEnabled(not saving)
        self.name_input.setEnabled(not saving)
        self.description_input.setEnabled(not saving)
        self.save_button.setText("Saving..." if saving else "Save Category")

    def save_category(self):
        if self._saving:
            return

        name = self.name_input.text().strip()
        description = self.description_input.toPlainText().strip()

        if not name:
            Notification.warning(self, "Validation", "Category name is required.")
            self.name_input.setFocus()
            return

        data = {"name": name, "description": description}
        self._set_saving(True)

        if self.category:
            api_client.patch(
                f"/api/inventory/categories/{self.category['id']}/",
                json=data,
                timeout=15,
                owner=self,
                on_success=self._on_save_success,
                on_error=self._on_save_error,
                on_finished=self._on_save_finished,
            )
        else:
            api_client.post(
                "/api/inventory/categories/",
                json=data,
                timeout=15,
                owner=self,
                on_success=self._on_save_success,
                on_error=self._on_save_error,
                on_finished=self._on_save_finished,
            )

    def _on_save_success(self, _data):
        Notification.success(self, "Category saved successfully.")
        self.accept()

    def _on_save_error(self, err: APIError):
        if err.kind != "auth":
            Notification.error(self, "Save Failed", err.message)

    def _on_save_finished(self):
        self._set_saving(False)


class CategoriesDialog(QDialog):

    def __init__(self, token=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.categories = []

        self.setWindowTitle("Category Management")
        self.resize(820, 560)

        self.build_interface()
        self.load_categories()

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

        self.add_button = QPushButton("+ Add Category")
        self.add_button.setObjectName("primaryButton")
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self.add_category)

        self.edit_button = QPushButton("Edit Category")
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.clicked.connect(self.edit_category)

        self.delete_button = QPushButton("Delete Category")
        self.delete_button.setObjectName("dangerSoftButton")
        self.delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_button.clicked.connect(self.delete_category)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.clicked.connect(self.load_categories)

        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.edit_button)
        toolbar.addWidget(self.delete_button)
        toolbar.addStretch()
        toolbar.addWidget(self.refresh_button)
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
        self.refresh_button.setEnabled(False)
        self.status_label.setText("Loading categories...")

        api_client.get(
            "/api/inventory/categories/",
            timeout=15,
            owner=self,
            on_success=self._on_categories_loaded,
            on_error=self._on_categories_error,
            on_finished=lambda: self.refresh_button.setEnabled(True),
        )

    def _on_categories_loaded(self, result):
        if isinstance(result, dict):
            self.categories = result.get("results", [])
        elif isinstance(result, list):
            self.categories = result
        else:
            self.categories = []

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

    def _on_categories_error(self, err: APIError):
        self.status_label.setText(f"Could not load categories: {err.message}")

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

        self.delete_button.setEnabled(False)
        api_client.delete(
            f"/api/inventory/categories/{category['id']}/",
            timeout=15,
            owner=self,
            on_success=self._on_delete_success,
            on_error=self._on_delete_error,
            on_finished=lambda: self.delete_button.setEnabled(True),
        )

    def _on_delete_success(self, _data):
        Notification.success(self, "Category deleted successfully.")
        self.load_categories()

    def _on_delete_error(self, err: APIError):
        if err.kind != "auth":
            Notification.error(self, "Delete Failed", err.message)