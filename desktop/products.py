from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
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
    QVBoxLayout,
    QWidget,
)

from api_client import APIError, api_client
from categories import CategoriesDialog
from notifications import Notification


class ProductForm(QDialog):

    def __init__(self, token=None, product=None, parent=None):
        super().__init__(parent)

        self.token = token
        self.product = product
        self.image_path = None
        self._saving = False
        self._initial_category_id = product.get("category") if product else None
        self._initial_supplier_id = product.get("supplier") if product else None

        self.setWindowTitle("Edit Product" if product else "Add New Product")
        self.setMinimumWidth(500)

        self.build_form()
        if product:
            self.load_product()

        self.load_categories()
        self.load_suppliers()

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
        self.supplier_input.addItem("No Supplier", None)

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
        self.image_button.setCursor(Qt.CursorShape.PointingHandCursor)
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

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setMinimumHeight(40)
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton("Save Product")
        self.save_button.setObjectName("primaryButton")
        self.save_button.setMinimumHeight(40)
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.clicked.connect(self.save_product)

        buttons.addStretch()
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

    def load_categories(self):
        api_client.get(
            "/api/inventory/categories/",
            timeout=10,
            owner=self,
            on_success=self._on_categories_loaded,
            on_error=self._on_categories_error,
        )

    def _on_categories_loaded(self, data):
        categories = data.get("results", []) if isinstance(data, dict) else data
        categories = categories if isinstance(categories, list) else []

        self.category_input.clear()
        for category in categories:
            self.category_input.addItem(category["name"], category["id"])

        if self._initial_category_id is not None:
            index = self.category_input.findData(self._initial_category_id)
            if index >= 0:
                self.category_input.setCurrentIndex(index)

    def _on_categories_error(self, err: APIError):
        if err.kind != "auth":
            Notification.warning(
                self, "Categories", f"Could not load categories:\n{err.message}"
            )

    def load_suppliers(self):
        api_client.get(
            "/api/inventory/suppliers/",
            timeout=10,
            owner=self,
            on_success=self._on_suppliers_loaded,
            on_error=self._on_suppliers_error,
        )

    def _on_suppliers_loaded(self, data):
        suppliers = data.get("results", []) if isinstance(data, dict) else data
        suppliers = suppliers if isinstance(suppliers, list) else []

        self.supplier_input.clear()
        self.supplier_input.addItem("No Supplier", None)
        for supplier in suppliers:
            self.supplier_input.addItem(supplier["name"], supplier["id"])

        if self._initial_supplier_id is not None:
            index = self.supplier_input.findData(self._initial_supplier_id)
            if index >= 0:
                self.supplier_input.setCurrentIndex(index)

    def _on_suppliers_error(self, err: APIError):
        if err.kind != "auth":
            Notification.warning(
                self, "Suppliers", f"Could not load suppliers:\n{err.message}"
            )

    def load_product(self):
        product = self.product
        self.name_input.setText(product.get("name", ""))
        self.barcode_input.setText(product.get("barcode") or "")
        self.purchase_price.setValue(float(product.get("purchase_price") or 0))
        self.selling_price.setValue(float(product.get("selling_price") or 0))
        self.stock_input.setValue(float(product.get("current_stock") or 0))
        self.reorder_input.setValue(float(product.get("reorder_level") or 0))
        self.unit_input.setCurrentText(product.get("unit", "pcs"))
        self.active_input.setChecked(product.get("is_active", True))

        if product.get("image"):
            self.display_existing_image(product["image"])

    def display_existing_image(self, image_url):
        self.image_label.setText("Loading...")

        def on_success(pixmap: QPixmap):
            if not self.image_path:
                self.image_label.setPixmap(pixmap)

        def on_error(_err: APIError):
            if not self.image_path:
                self.image_label.setText("Unavailable")

        api_client.get_pixmap(
            image_url,
            size=100,
            timeout=10,
            owner=self,
            on_success=on_success,
            on_error=on_error,
        )

    def choose_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Product Image", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if not file_path:
            return

        pixmap = QPixmap(file_path)
        if pixmap.isNull():
            Notification.warning(self, "Image Error", "Selected file is not a valid image.")
            return

        self.image_path = file_path
        self.image_label.setPixmap(
            pixmap.scaled(
                100,
                100,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _set_saving(self, saving):
        self._saving = saving
        for widget in (
            self.name_input,
            self.barcode_input,
            self.category_input,
            self.supplier_input,
            self.purchase_price,
            self.selling_price,
            self.stock_input,
            self.reorder_input,
            self.unit_input,
            self.active_input,
            self.image_button,
            self.cancel_button,
            self.save_button,
        ):
            widget.setEnabled(not saving)
        self.save_button.setText("Saving..." if saving else "Save Product")

    def save_product(self):
        if self._saving:
            return

        name = self.name_input.text().strip()
        category_id = self.category_input.currentData()

        if not name:
            Notification.warning(self, "Validation", "Product name is required.")
            self.name_input.setFocus()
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
        file_paths = {"image": self.image_path} if self.image_path else None

        self._set_saving(True)

        if self.product:
            api_client.patch(
                f"/api/inventory/products/{self.product['id']}/",
                data=data,
                file_paths=file_paths,
                timeout=30,
                owner=self,
                on_success=self._on_save_success,
                on_error=self._on_save_error,
                on_finished=self._on_save_finished,
            )
        else:
            api_client.post(
                "/api/inventory/products/",
                data=data,
                file_paths=file_paths,
                timeout=30,
                owner=self,
                on_success=self._on_save_success,
                on_error=self._on_save_error,
                on_finished=self._on_save_finished,
            )

    def _on_save_success(self, _data):
        if self.image_path:
            api_client.clear_image_cache()
        Notification.success(self, "Product saved successfully.", title="Success")
        self.accept()

    def _on_save_error(self, err: APIError):
        if err.kind != "auth":
            title = "Image Error" if err.kind == "file" else "Save Failed"
            Notification.error(self, title, err.message)

    def _on_save_finished(self):
        self._set_saving(False)


class ProductsPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.products = []
        self._load_generation = 0
        self._deactivating = False

        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(300)
        self.search_timer.timeout.connect(self.load_products)

        self.setObjectName("pageRoot")
        self.build_interface()
        self.load_products()

    def build_interface(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(14)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")
        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 12, 14, 12)
        toolbar.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by product name or barcode...")
        self.search_input.setMinimumHeight(40)
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        self.search_input.returnPressed.connect(self.load_products)

        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setMinimumHeight(40)
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.clicked.connect(self.load_products)

        self.add_button = QPushButton("+ Add Product")
        self.add_button.setObjectName("primaryButton")
        self.add_button.setMinimumHeight(40)
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self.add_product)

        self.edit_button = QPushButton("Edit")
        self.edit_button.setMinimumHeight(40)
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_button.clicked.connect(self.edit_product)

        self.deactivate_button = QPushButton("Deactivate")
        self.deactivate_button.setObjectName("dangerSoftButton")
        self.deactivate_button.setMinimumHeight(40)
        self.deactivate_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.deactivate_button.clicked.connect(self.deactivate_product)

        self.categories_button = QPushButton("Categories")
        self.categories_button.setMinimumHeight(40)
        self.categories_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.categories_button.clicked.connect(self.manage_categories)

        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(self.refresh_button)
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.edit_button)
        toolbar.addWidget(self.deactivate_button)
        toolbar.addWidget(self.categories_button)
        main_layout.addWidget(toolbar_card)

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
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 68)

        table_layout.addWidget(self.table)
        main_layout.addWidget(table_card, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        main_layout.addWidget(self.status_label)

    def _on_search_changed(self):
        self.search_timer.start()

    def load_products(self):
        self.search_timer.stop()
        self._load_generation += 1
        generation = self._load_generation

        search = self.search_input.text().strip()
        params = {"q": search} if search else None

        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("Loading...")
        self.status_label.setText("Loading products...")

        def on_success(result):
            if generation != self._load_generation:
                return
            if isinstance(result, dict):
                self.products = result.get("results", [])
            elif isinstance(result, list):
                self.products = result
            else:
                self.products = []
            self.populate_table(generation)

        def on_error(err: APIError):
            if generation != self._load_generation:
                return
            if err.kind != "auth":
                self.status_label.setText(f"Could not load products: {err.message}")

        def on_finished():
            if generation == self._load_generation:
                self.refresh_button.setEnabled(True)
                self.refresh_button.setText("Refresh")

        api_client.get(
            "/api/inventory/products/",
            params=params,
            timeout=15,
            owner=self,
            on_success=on_success,
            on_error=on_error,
            on_finished=on_finished,
        )

    def populate_table(self, generation):
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.products))

        for row, product in enumerate(self.products):
            self.table.setItem(row, 0, QTableWidgetItem())
            if product.get("image"):
                self.load_table_image(product["image"], row, generation)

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

    def load_table_image(self, image_url, row, generation):
        def on_success(pixmap: QPixmap):
            if generation != self._load_generation or row >= self.table.rowCount():
                return
            label = QLabel()
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("background: transparent;")
            label.setPixmap(pixmap)
            self.table.setCellWidget(row, 0, label)

        api_client.get_pixmap(
            image_url,
            size=48,
            timeout=10,
            owner=self,
            on_success=on_success,
        )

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
        if self._deactivating:
            return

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

        self._deactivating = True
        self.deactivate_button.setEnabled(False)

        def on_success(_data):
            Notification.success(self, "Product deactivated successfully.", title="Success")
            self.load_products()

        def on_error(err: APIError):
            if err.kind != "auth":
                Notification.error(self, "Error", err.message)

        def on_finished():
            self._deactivating = False
            self.deactivate_button.setEnabled(True)

        api_client.patch(
            f"/api/inventory/products/{product['id']}/",
            json={"is_active": False},
            timeout=15,
            owner=self,
            on_success=on_success,
            on_error=on_error,
            on_finished=on_finished,
        )

    def manage_categories(self):
        CategoriesDialog(token=self.token, parent=self).exec()
        self.load_products()