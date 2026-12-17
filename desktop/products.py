
import os
import requests

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QDialog, QFormLayout, QComboBox, QDoubleSpinBox,
    QCheckBox, QFileDialog, QAbstractItemView
)

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap

from categories import CategoriesDialog
from notifications import Notification


BASE_URL = "http://127.0.0.1:8000/api/inventory/"
MEDIA_BASE_URL = "http://127.0.0.1:8000"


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

QLineEdit, QComboBox, QDoubleSpinBox {
    background-color: #1F2937;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 8px;
    selection-background-color: #2563EB;
    selection-color: white;
}

QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #3B82F6;
}

QLineEdit::placeholder {
    color: #94A3B8;
}

QComboBox QAbstractItemView {
    background-color: #1F2937;
    color: #F8FAFC;
    selection-background-color: #2563EB;
    selection-color: white;
    border: 1px solid #475569;
}

QPushButton {
    background-color: #263449;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 9px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #334155;
    border-color: #60A5FA;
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
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 8px;
    gridline-color: #334155;
    selection-background-color: #1D4ED8;
    selection-color: white;
}

QTableWidget::item {
    color: #F8FAFC;
    padding: 6px;
}

QTableWidget::item:selected {
    background-color: #1D4ED8;
    color: white;
}

QHeaderView::section {
    background-color: #263449;
    color: #F8FAFC;
    padding: 10px;
    border: none;
    border-bottom: 1px solid #475569;
    font-weight: 700;
}

QCheckBox {
    color: #F8FAFC;
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
}

QScrollBar:vertical {
    background: #111827;
    width: 10px;
}

QScrollBar::handle:vertical {
    background: #475569;
    border-radius: 4px;
    min-height: 25px;
}

QScrollBar:horizontal {
    background: #111827;
    height: 10px;
}

QScrollBar::handle:horizontal {
    background: #475569;
    border-radius: 4px;
    min-width: 25px;
}
"""


class ProductForm(QDialog):

    def __init__(self, token, product=None, parent=None):

        super().__init__(parent)

        self.token = token
        self.product = product
        self.image_path = None

        self.setWindowTitle(
            "Edit Product" if product else "Add New Product"
        )

        self.setMinimumWidth(480)
        self.setStyleSheet(DARK_STYLE)

        self.build_form()

        if product:
            self.load_product()

    def build_form(self):

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(12)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter product name")

        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Enter barcode")

        self.category_input = QComboBox()
        self.supplier_input = QComboBox()

        self.purchase_price = QDoubleSpinBox()
        self.purchase_price.setMaximum(999999999)
        self.purchase_price.setDecimals(2)
        self.purchase_price.setPrefix("KSh ")

        self.selling_price = QDoubleSpinBox()
        self.selling_price.setMaximum(999999999)
        self.selling_price.setDecimals(2)
        self.selling_price.setPrefix("KSh ")

        self.stock_input = QDoubleSpinBox()
        self.stock_input.setMaximum(999999999)
        self.stock_input.setDecimals(3)

        self.reorder_input = QDoubleSpinBox()
        self.reorder_input.setMaximum(999999999)
        self.reorder_input.setDecimals(3)
        self.reorder_input.setValue(5)

        self.unit_input = QComboBox()
        self.unit_input.setEditable(True)
        self.unit_input.addItems([
            "pcs", "kg", "g", "litre", "ml",
            "pack", "box", "bottle"
        ])

        self.active_input = QCheckBox("Product is active")
        self.active_input.setChecked(True)

        self.image_label = QLabel("No image selected")
        self.image_label.setFixedSize(110, 110)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.image_label.setStyleSheet("""
            background-color: #263449;
            border: 1px dashed #64748B;
            border-radius: 8px;
            color: #CBD5E1;
        """)

        self.image_button = QPushButton("Choose Product Image")
        self.image_button.clicked.connect(self.choose_image)

        image_layout = QVBoxLayout()
        image_layout.addWidget(self.image_label)
        image_layout.addWidget(self.image_button)

        image_widget = QWidget()
        image_widget.setLayout(image_layout)

        form.addRow("Product Name:", self.name_input)
        form.addRow("Barcode:", self.barcode_input)
        form.addRow("Category:", self.category_input)
        form.addRow("Supplier:", self.supplier_input)
        form.addRow("Purchase Price:", self.purchase_price)
        form.addRow("Selling Price:", self.selling_price)
        form.addRow("Current Stock:", self.stock_input)
        form.addRow("Reorder Level:", self.reorder_input)
        form.addRow("Unit:", self.unit_input)
        form.addRow("Product Image:", image_widget)
        form.addRow("", self.active_input)

        layout.addLayout(form)

        buttons = QHBoxLayout()

        save_button = QPushButton("Save Product")
        save_button.setObjectName("primary_button")
        save_button.clicked.connect(self.save_product)

        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)

        buttons.addStretch()
        buttons.addWidget(cancel_button)
        buttons.addWidget(save_button)

        layout.addLayout(buttons)

        self.load_categories()
        self.load_suppliers()

    def api_headers(self):

        return {
            "Authorization": f"Token {self.token}"
        }

    def load_categories(self):

        try:

            response = requests.get(
                BASE_URL + "categories/",
                headers=self.api_headers(),
                timeout=10
            )

            response.raise_for_status()

            categories = response.json()

            if isinstance(categories, dict):
                categories = categories.get("results", [])

            self.category_input.clear()

            for category in categories:
                self.category_input.addItem(
                    category["name"],
                    category["id"]
                )

        except requests.RequestException as error:

            Notification.warning(
                self,
                "Categories",
                f"Could not load categories:\n{error}"
            )

    def load_suppliers(self):

        self.supplier_input.clear()
        self.supplier_input.addItem("No Supplier", None)

        try:

            response = requests.get(
                BASE_URL + "suppliers/",
                headers=self.api_headers(),
                timeout=10
            )

            response.raise_for_status()

            suppliers = response.json()

            if isinstance(suppliers, dict):
                suppliers = suppliers.get("results", [])

            for supplier in suppliers:
                self.supplier_input.addItem(
                    supplier["name"],
                    supplier["id"]
                )

        except requests.RequestException as error:

            Notification.warning(
                self,
                "Suppliers",
                f"Could not load suppliers:\n{error}"
            )

    def load_product(self):

        product = self.product

        self.name_input.setText(product.get("name", ""))
        self.barcode_input.setText(product.get("barcode") or "")

        category_index = self.category_input.findData(
            product.get("category")
        )

        if category_index >= 0:
            self.category_input.setCurrentIndex(category_index)

        supplier_index = self.supplier_input.findData(
            product.get("supplier")
        )

        if supplier_index >= 0:
            self.supplier_input.setCurrentIndex(supplier_index)

        self.purchase_price.setValue(
            float(product.get("purchase_price") or 0)
        )

        self.selling_price.setValue(
            float(product.get("selling_price") or 0)
        )

        self.stock_input.setValue(
            float(product.get("current_stock") or 0)
        )

        self.reorder_input.setValue(
            float(product.get("reorder_level") or 0)
        )

        self.unit_input.setCurrentText(
            product.get("unit", "pcs")
        )

        self.active_input.setChecked(
            product.get("is_active", True)
        )

        image_url = product.get("image")

        if image_url:
            self.display_existing_image(image_url)

    def display_existing_image(self, image_url):

        try:

            image_url = self.get_image_url(image_url)

            response = requests.get(image_url, timeout=10)
            response.raise_for_status()

            pixmap = QPixmap()
            pixmap.loadFromData(response.content)

            if not pixmap.isNull():

                self.image_label.setPixmap(
                    pixmap.scaled(
                        100, 100,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                )

        except requests.RequestException:

            self.image_label.setText("Image unavailable")

    def get_image_url(self, image_url):

        if image_url.startswith("/"):
            return MEDIA_BASE_URL + image_url

        if not image_url.startswith("http"):
            return MEDIA_BASE_URL + "/" + image_url

        return image_url

    def choose_image(self):

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Product Image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)"
        )

        if not file_path:
            return

        self.image_path = file_path

        pixmap = QPixmap(file_path)

        self.image_label.setPixmap(
            pixmap.scaled(
                100, 100,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
        )

    def save_product(self):

        name = self.name_input.text().strip()
        category_id = self.category_input.currentData()

        if not name:

            Notification.warning(
                self,
                "Validation",
                "Product name is required."
            )

            return

        if category_id is None:

            Notification.warning(
                self,
                "Validation",
                "Please select a category."
            )

            return

        data = {
            "name": name,
            "barcode": self.barcode_input.text().strip(),
            "category": str(category_id),
            "purchase_price": str(self.purchase_price.value()),
            "selling_price": str(self.selling_price.value()),
            "current_stock": str(self.stock_input.value()),
            "reorder_level": str(self.reorder_input.value()),
            "unit": self.unit_input.currentText().strip() or "pcs",
            "is_active": str(self.active_input.isChecked()).lower(),
        }

        supplier_id = self.supplier_input.currentData()

        data["supplier"] = (
            str(supplier_id) if supplier_id is not None else ""
        )

        files = {}
        opened_file = None

        try:

            if self.image_path:

                opened_file = open(self.image_path, "rb")

                files["image"] = (
                    os.path.basename(self.image_path),
                    opened_file
                )

            headers = self.api_headers()

            if self.product:

                url = BASE_URL + f"products/{self.product['id']}/"

                response = requests.patch(
                    url,
                    data=data,
                    files=files if files else None,
                    headers=headers,
                    timeout=30
                )

            else:

                url = BASE_URL + "products/"

                response = requests.post(
                    url,
                    data=data,
                    files=files if files else None,
                    headers=headers,
                    timeout=30
                )

            response.raise_for_status()

            Notification.success(
                self,
                "Product saved successfully.",
                title="Success"
            )

            self.accept()

        except requests.RequestException as error:

            message = str(error)

            if error.response is not None:

                try:
                    message = str(error.response.json())

                except ValueError:
                    message = error.response.text

            Notification.error(
                self,
                "Save Failed",
                message
            )

        except OSError as error:

            Notification.error(
                self,
                "Image Error",
                str(error)
            )

        finally:

            if opened_file:
                opened_file.close()


class ProductsPage(QWidget):

    def __init__(self, token, username="User", parent=None):

        super().__init__(parent)

        self.token = token
        self.username = username
        self.products = []

        self.build_interface()
        self.load_products()

    def api_headers(self):

        return {
            "Authorization": f"Token {self.token}"
        }

    def build_interface(self):

        main_layout = QVBoxLayout(self)

        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(18)

        # TOOLBAR

        toolbar = QHBoxLayout()

        self.search_input = QLineEdit()

        self.search_input.setPlaceholderText(
            "Search by product name or barcode..."
        )

        self.search_input.setMinimumHeight(42)
        self.search_input.textChanged.connect(self.load_products)

        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.load_products)

        add_button = QPushButton("+ Add Product")
        add_button.setObjectName("primary_button")
        add_button.clicked.connect(self.add_product)

        edit_button = QPushButton("Edit Product")
        edit_button.clicked.connect(self.edit_product)

        deactivate_button = QPushButton("Deactivate")
        deactivate_button.clicked.connect(self.deactivate_product)

        categories_button = QPushButton("Manage Categories")
        categories_button.clicked.connect(self.manage_categories)

        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(refresh_button)
        toolbar.addWidget(add_button)
        toolbar.addWidget(edit_button)
        toolbar.addWidget(deactivate_button)
        toolbar.addWidget(categories_button)

        main_layout.addLayout(toolbar)

        # PRODUCT TABLE

        self.table = QTableWidget()

        self.table.setColumnCount(10)

        self.table.setHorizontalHeaderLabels([
            "Image",
            "Product Name",
            "Barcode",
            "Category",
            "Supplier",
            "Purchase Price",
            "Selling Price",
            "Stock",
            "Unit",
            "Status",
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

        self.table.setIconSize(QSize(48, 48))
        self.table.verticalHeader().setDefaultSectionSize(65)

        main_layout.addWidget(self.table)

        self.status_label = QLabel("Ready")

        self.status_label.setStyleSheet(
            "color: #94A3B8; font-size: 12px;"
        )

        main_layout.addWidget(self.status_label)

        self.setStyleSheet(DARK_STYLE)

    def load_products(self):

        search = self.search_input.text().strip()

        try:

            response = requests.get(
                BASE_URL + "products/",
                params={"q": search},
                headers=self.api_headers(),
                timeout=15
            )

            response.raise_for_status()

            result = response.json()

            if isinstance(result, dict):
                self.products = result.get("results", [])
            else:
                self.products = result

            self.populate_table()

        except requests.RequestException as error:

            self.status_label.setText(
                f"Could not load products: {error}"
            )

    def populate_table(self):

        self.table.setRowCount(len(self.products))

        for row, product in enumerate(self.products):

            # IMAGE

            image_item = QTableWidgetItem()
            image_url = product.get("image")

            if image_url:
                self.load_table_image(image_url, row)

            self.table.setItem(row, 0, image_item)

            # PRODUCT DETAILS

            values = [
                product.get("name", ""),
                product.get("barcode") or "-",
                product.get("category_name", ""),
                product.get("supplier_name") or "-",
                f"KSh {float(product.get('purchase_price') or 0):,.2f}",
                f"KSh {float(product.get('selling_price') or 0):,.2f}",
                str(product.get("current_stock", 0)),
                product.get("unit", ""),
                "Active" if product.get("is_active") else "Inactive",
            ]

            for column, value in enumerate(values, start=1):

                item = QTableWidgetItem(str(value))
                item.setForeground(Qt.GlobalColor.white)

                if column in [5, 6, 7]:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignCenter
                    )

                self.table.setItem(row, column, item)

            if product.get("is_low_stock"):

                self.table.item(row, 7).setForeground(
                    Qt.GlobalColor.red
                )

            if not product.get("is_active"):

                self.table.item(row, 9).setForeground(
                    Qt.GlobalColor.gray
                )

        self.status_label.setText(
            f"{len(self.products)} product(s) displayed"
        )

    def load_table_image(self, image_url, row):

        try:

            image_url = MEDIA_BASE_URL + image_url if image_url.startswith("/") else image_url

            if not image_url.startswith("http"):
                image_url = MEDIA_BASE_URL + "/" + image_url

            response = requests.get(image_url, timeout=10)
            response.raise_for_status()

            pixmap = QPixmap()
            pixmap.loadFromData(response.content)

            if not pixmap.isNull():

                label = QLabel()
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)

                label.setPixmap(
                    pixmap.scaled(
                        48, 48,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                )

                self.table.setCellWidget(row, 0, label)

        except requests.RequestException:
            pass

    def selected_product(self):

        row = self.table.currentRow()

        if row < 0 or row >= len(self.products):

            Notification.warning(
                self,
                "Select Product",
                "Please select a product first."
            )

            return None

        return self.products[row]

    def add_product(self):

        dialog = ProductForm(
            token=self.token,
            parent=self
        )

        if dialog.exec():
            self.load_products()

    def edit_product(self):

        product = self.selected_product()

        if not product:
            return

        dialog = ProductForm(
            token=self.token,
            product=product,
            parent=self
        )

        if dialog.exec():
            self.load_products()

    def deactivate_product(self):

        product = self.selected_product()

        if not product:
            return

        if not product.get("is_active"):

            Notification.information(
                self,
                "Product",
                "This product is already inactive."
            )

            return

        confirm = Notification.question(
            self,
            "Confirm Deactivation",
            f"Deactivate {product['name']}?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:

            response = requests.patch(
                BASE_URL + f"products/{product['id']}/",
                json={"is_active": False},
                headers=self.api_headers(),
                timeout=15
            )

            response.raise_for_status()

            Notification.success(
                self,
                "Product deactivated successfully.",
                title="Success"
            )

            self.load_products()

        except requests.RequestException as error:

            message = str(error)

            if error.response is not None:

                try:
                    message = str(error.response.json())

                except ValueError:
                    message = error.response.text

            Notification.error(
                self,
                "Error",
                message
            )

    def manage_categories(self):

        dialog = CategoriesDialog(
            token=self.token,
            parent=self
        )

        dialog.exec()

        # Refresh product list after category management.
        self.load_products()
