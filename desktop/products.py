import os
import requests

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QDialog, QFormLayout, QComboBox, QDoubleSpinBox,
    QCheckBox, QFileDialog, QAbstractItemView, QFrame
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QColor

from categories import CategoriesDialog
from notifications import Notification


BASE_URL = "http://127.0.0.1:8000/api/inventory/"
MEDIA_BASE_URL = "http://127.0.0.1:8000"


class ProductForm(QDialog):

    def __init__(self, token, product=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.product = product
        self.image_path = None

        self.setWindowTitle("Edit Product" if product else "Add New Product")
        self.setMinimumWidth(500)

        self.build_form()
        if product:
            self.load_product()

    def build_form(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        heading = QLabel("Edit Product" if self.product else "Add New Product")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)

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
        self.unit_input.addItems(
            ["pcs", "kg", "g", "litre", "ml", "pack", "box", "bottle"]
        )

        self.active_input = QCheckBox("Product is active")
        self.active_input.setChecked(True)

        self.image_label = QLabel("No image")
        self.image_label.setFixedSize(110, 110)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("""
            background-color: #F8FAFC;
            border: 1px dashed #CBD5E1;
            border-radius: 8px;
            color: #64748B;
        """)

        self.image_button = QPushButton("Choose Product Image")
        self.image_button.clicked.connect(self.choose_image)

        image_layout = QVBoxLayout()
        image_layout.setContentsMargins(0, 0, 0, 0)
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
        buttons.setSpacing(10)

        cancel_button = QPushButton("Cancel")
        cancel_button.setMinimumHeight(40)
        cancel_button.clicked.connect(self.reject)

        save_button = QPushButton("Save Product")
        save_button.setObjectName("primaryButton")
        save_button.setMinimumHeight(40)
        save_button.clicked.connect(self.save_product)

        buttons.addStretch()
        buttons.addWidget(cancel_button)
        buttons.addWidget(save_button)
        layout.addLayout(buttons)

        self.load_categories()
        self.load_suppliers()

    def api_headers(self):
        return {"Authorization": f"Token {self.token}"}

    def load_categories(self):
        try:
            response = requests.get(
                BASE_URL + "categories/", headers=self.api_headers(), timeout=10
            )
            response.raise_for_status()
            categories = response.json()
            if isinstance(categories, dict):
                categories = categories.get("results", [])

            self.category_input.clear()
            for category in categories:
                self.category_input.addItem(category["name"], category["id"])
        except requests.RequestException as error:
            Notification.warning(self, "Categories", f"Could not load categories:\n{error}")

    def load_suppliers(self):
        self.supplier_input.clear()
        self.supplier_input.addItem("No Supplier", None)
        try:
            response = requests.get(
                BASE_URL + "suppliers/", headers=self.api_headers(), timeout=10
            )
            response.raise_for_status()
            suppliers = response.json()
            if isinstance(suppliers, dict):
                suppliers = suppliers.get("results", [])

            for supplier in suppliers:
                self.supplier_input.addItem(supplier["name"], supplier["id"])
        except requests.RequestException as error:
            Notification.warning(self, "Suppliers", f"Could not load suppliers:\n{error}")

    def load_product(self):
        product = self.product
        self.name_input.setText(product.get("name", ""))
        self.barcode_input.setText(product.get("barcode") or "")

        category_index = self.category_input.findData(product.get("category"))
        if category_index >= 0:
            self.category_input.setCurrentIndex(category_index)

        supplier_index = self.supplier_input.findData(product.get("supplier"))
        if supplier_index >= 0:
            self.supplier_input.setCurrentIndex(supplier_index)

        self.purchase_price.setValue(float(product.get("purchase_price") or 0))
        self.selling_price.setValue(float(product.get("selling_price") or 0))
        self.stock_input.setValue(float(product.get("current_stock") or 0))
        self.reorder_input.setValue(float(product.get("reorder_level") or 0))
        self.unit_input.setCurrentText(product.get("unit", "pcs"))
        self.active_input.setChecked(product.get("is_active", True))

        if product.get("image"):
            self.display_existing_image(product["image"])

    def display_existing_image(self, image_url):
        try:
            response = requests.get(self.get_image_url(image_url), timeout=10)
            response.raise_for_status()
            pixmap = QPixmap()
            pixmap.loadFromData(response.content)
            if not pixmap.isNull():
                self.image_label.setPixmap(
                    pixmap.scaled(
                        100, 100,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
        except requests.RequestException:
            self.image_label.setText("Unavailable")

    def get_image_url(self, image_url):
        if image_url.startswith("/"):
            return MEDIA_BASE_URL + image_url
        if not image_url.startswith("http"):
            return MEDIA_BASE_URL + "/" + image_url
        return image_url

    def choose_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Product Image", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if not file_path:
            return
        self.image_path = file_path
        pixmap = QPixmap(file_path)
        self.image_label.setPixmap(
            pixmap.scaled(
                100, 100,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def save_product(self):
        name = self.name_input.text().strip()
        category_id = self.category_input.currentData()

        if not name:
            Notification.warning(self, "Validation", "Product name is required.")
            return
        if category_id is None:
            Notification.warning(self, "Validation", "Please select a category.")
            return

        supplier_id = self.supplier_input.currentData()
        data = {
            "name": name,
            "barcode": self.barcode_input.text().strip(),
            "category": str(category_id),
            "supplier": str(supplier_id) if supplier_id is not None else "",
            "purchase_price": str(self.purchase_price.value()),
            "selling_price": str(self.selling_price.value()),
            "current_stock": str(self.stock_input.value()),
            "reorder_level": str(self.reorder_input.value()),
            "unit": self.unit_input.currentText().strip() or "pcs",
            "is_active": str(self.active_input.isChecked()).lower(),
        }

        files = {}
        opened_file = None

        try:
            if self.image_path:
                opened_file = open(self.image_path, "rb")
                files["image"] = (os.path.basename(self.image_path), opened_file)

            if self.product:
                response = requests.patch(
                    BASE_URL + f"products/{self.product['id']}/",
                    data=data, files=files or None, headers=self.api_headers(), timeout=30
                )
            else:
                response = requests.post(
                    BASE_URL + "products/",
                    data=data, files=files or None, headers=self.api_headers(), timeout=30
                )

            response.raise_for_status()
            Notification.success(self, "Product saved successfully.", title="Success")
            self.accept()

        except requests.RequestException as error:
            message = str(error)
            if error.response is not None:
                try:
                    message = str(error.response.json())
                except ValueError:
                    message = error.response.text
            Notification.error(self, "Save Failed", message)
        except OSError as error:
            Notification.error(self, "Image Error", str(error))
        finally:
            if opened_file:
                opened_file.close()


class ProductsPage(QWidget):

    def __init__(self, token, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.products = []

        self.setObjectName("pageRoot")
        self.build_interface()
        self.load_products()

    def api_headers(self):
        return {"Authorization": f"Token {self.token}"}

    def build_interface(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(14)

        # Toolbar card
        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")
        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 12, 14, 12)
        toolbar.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by product name or barcode...")
        self.search_input.setMinimumHeight(40)
        self.search_input.textChanged.connect(self.load_products)

        refresh_button = QPushButton("Refresh")
        refresh_button.setMinimumHeight(40)
        refresh_button.clicked.connect(self.load_products)

        add_button = QPushButton("+ Add Product")
        add_button.setObjectName("primaryButton")
        add_button.setMinimumHeight(40)
        add_button.clicked.connect(self.add_product)

        edit_button = QPushButton("Edit")
        edit_button.setMinimumHeight(40)
        edit_button.clicked.connect(self.edit_product)

        deactivate_button = QPushButton("Deactivate")
        deactivate_button.setObjectName("dangerSoftButton")
        deactivate_button.setMinimumHeight(40)
        deactivate_button.clicked.connect(self.deactivate_product)

        categories_button = QPushButton("Categories")
        categories_button.setMinimumHeight(40)
        categories_button.clicked.connect(self.manage_categories)

        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(refresh_button)
        toolbar.addWidget(add_button)
        toolbar.addWidget(edit_button)
        toolbar.addWidget(deactivate_button)
        toolbar.addWidget(categories_button)
        main_layout.addWidget(toolbar_card)

        # Table card
        table_card = QFrame()
        table_card.setObjectName("tableCard")
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(10, 10, 10, 10)

        self.table = QTableWidget()
        self.table.setColumnCount(10)
        self.table.setHorizontalHeaderLabels([
            "Image", "Product Name", "Barcode", "Category", "Supplier",
            "Purchase Price", "Selling Price", "Stock", "Unit", "Status",
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setIconSize(QSize(48, 48))
        self.table.verticalHeader().setDefaultSectionSize(62)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        table_layout.addWidget(self.table)
        main_layout.addWidget(table_card, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        main_layout.addWidget(self.status_label)

    def load_products(self):
        search = self.search_input.text().strip()
        try:
            response = requests.get(
                BASE_URL + "products/",
                params={"q": search}, headers=self.api_headers(), timeout=15
            )
            response.raise_for_status()
            result = response.json()
            self.products = result.get("results", []) if isinstance(result, dict) else result
            self.populate_table()
        except requests.RequestException as error:
            self.status_label.setText(f"Could not load products: {error}")

    def populate_table(self):
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.products))

        for row, product in enumerate(self.products):
            self.table.setItem(row, 0, QTableWidgetItem())
            if product.get("image"):
                self.load_table_image(product["image"], row)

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
                if column in (5, 6, 7):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, column, item)

            if product.get("is_low_stock"):
                self.table.item(row, 7).setForeground(QColor("#DC2626"))

            status_item = self.table.item(row, 9)
            status_item.setForeground(
                QColor("#15803D") if product.get("is_active") else QColor("#64748B")
            )

        self.status_label.setText(f"{len(self.products)} product(s) displayed")

    def load_table_image(self, image_url, row):
        try:
            if image_url.startswith("/"):
                image_url = MEDIA_BASE_URL + image_url
            elif not image_url.startswith("http"):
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
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                self.table.setCellWidget(row, 0, label)
        except requests.RequestException:
            pass

    def selected_product(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.products):
            Notification.warning(self, "Select Product", "Please select a product first.")
            return None
        return self.products[row]

    def add_product(self):
        if ProductForm(token=self.token, parent=self).exec():
            self.load_products()

    def edit_product(self):
        product = self.selected_product()
        if product and ProductForm(token=self.token, product=product, parent=self).exec():
            self.load_products()

    def deactivate_product(self):
        product = self.selected_product()
        if not product:
            return
        if not product.get("is_active"):
            Notification.information(self, "Product", "This product is already inactive.")
            return

        confirm = Notification.question(
            self,
            "Confirm Deactivation",
            f"Deactivate {product['name']}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        try:
            response = requests.patch(
                BASE_URL + f"products/{product['id']}/",
                json={"is_active": False}, headers=self.api_headers(), timeout=15
            )
            response.raise_for_status()
            Notification.success(self, "Product deactivated successfully.", title="Success")
            self.load_products()
        except requests.RequestException as error:
            message = str(error)
            if error.response is not None:
                try:
                    message = str(error.response.json())
                except ValueError:
                    message = error.response.text
            Notification.error(self, "Error", message)

    def manage_categories(self):
        CategoriesDialog(token=self.token, parent=self).exec()
        self.load_products()