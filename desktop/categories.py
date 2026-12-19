from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import BusyLock, RequestGuard, handle_api_error
from formatters import extract_results
from notifications import Notification
from ui_widgets import (
    FormDialog,
    create_table,
    get_selected_row_data,
    set_table_rows,
)


class CategoryForm(FormDialog):

    def __init__(self, token=None, category=None, parent=None):
        self.token = token
        self.category = category

        super().__init__(
            title="Edit Category" if category else "Add Category",
            parent=parent,
            submit_text="Save Category",
            busy_text="Saving...",
            width=440,
        )

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter category name")
        self.name_input.setMinimumHeight(40)

        self.description_input = QTextEdit()
        self.description_input.setPlaceholderText("Enter category description (optional)")
        self.description_input.setMaximumHeight(100)

        self.add_field("Category Name:", self.name_input)
        self.add_field("Description:", self.description_input)

        if category:
            self.name_input.setText(category.get("name", ""))
            self.description_input.setPlainText(category.get("description", ""))

    def on_submit(self):
        name = self.name_input.text().strip()
        description = self.description_input.toPlainText().strip()

        if not name:
            Notification.warning(self, "Validation", "Category name is required.")
            self.name_input.setFocus()
            return

        if not self.start_saving():
            return

        payload = {"name": name, "description": description}
        if self.category:
            request_fn = api_client.patch
            url = endpoints.category_detail(self.category["id"])
        else:
            request_fn = api_client.post
            url = endpoints.CATEGORIES

        request_fn(
            url,
            json=payload,
            timeout=15,
            owner=self,
            on_success=self._on_save_success,
            on_error=self.handle_save_error,
            on_finished=self.finish_saving,
        )

    def _on_save_success(self, _data):
        Notification.success(self, "Category saved successfully.")
        self.accept()


class CategoriesDialog(QDialog):

    def __init__(self, token=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.categories = []
        self._load_guard = RequestGuard()

        self.setWindowTitle("Category Management")
        self.resize(820, 560)

        self.build_interface()
        self._delete_lock = BusyLock(self.delete_button, busy_text="Deleting...")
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

        self.table = create_table(
            ["ID", "Category Name", "Description"],
            resize_modes={0: QHeaderView.ResizeMode.ResizeToContents},
        )
        table_layout.addWidget(self.table)
        layout.addWidget(table_card, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        layout.addWidget(self.status_label)

    def load_categories(self):
        generation = self._load_guard.next()
        self.refresh_button.setEnabled(False)
        self.status_label.setText("Loading categories...")

        api_client.get(
            endpoints.CATEGORIES,
            timeout=15,
            owner=self,
            on_success=lambda result: self._on_categories_loaded(generation, result),
            on_error=lambda err: self._on_categories_error(generation, err),
            on_finished=lambda: self._on_categories_finished(generation),
        )

    def _on_categories_loaded(self, generation, result):
        if not self._load_guard.is_current(generation):
            return

        self.categories = extract_results(result)
        rows = [
            [
                category.get("id", ""),
                category.get("name", ""),
                category.get("description", ""),
            ]
            for category in self.categories
        ]
        set_table_rows(self.table, rows, row_data=self.categories)
        self.status_label.setText(f"{len(self.categories)} category(s) displayed")

    def _on_categories_error(self, generation, err: APIError):
        if not self._load_guard.is_current(generation) or err.kind == "auth":
            return
        self.status_label.setText(f"Could not load categories: {err.message}")

    def _on_categories_finished(self, generation):
        if self._load_guard.is_current(generation):
            self.refresh_button.setEnabled(True)

    def selected_category(self):
        category = get_selected_row_data(self.table)
        if not category:
            Notification.warning(self, "Select Category", "Please select a category first.")
            return None
        return category

    def add_category(self):
        if CategoryForm(token=self.token, parent=self).exec():
            self.load_categories()

    def edit_category(self):
        category = self.selected_category()
        if category and CategoryForm(token=self.token, category=category, parent=self).exec():
            self.load_categories()

    def delete_category(self):
        if self._delete_lock.is_busy:
            return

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

        if not self._delete_lock.start():
            return

        api_client.delete(
            endpoints.category_detail(category["id"]),
            timeout=15,
            owner=self,
            on_success=self._on_delete_success,
            on_error=self._on_delete_error,
            on_finished=self._delete_lock.finish,
        )

    def _on_delete_success(self, _data):
        Notification.success(self, "Category deleted successfully.")
        self.load_categories()

    def _on_delete_error(self, err: APIError):
        handle_api_error(self, "Delete Failed", err)