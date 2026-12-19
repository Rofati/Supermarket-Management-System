from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import BusyLock, RequestGuard, handle_api_error
from categories import CategoriesDialog
from formatters import active_status, extract_results, format_ksh
from notifications import Notification
from ui_widgets import (
    DebouncedSearchBar,
    FormDialog,
    create_table,
    get_selected_row_data,
    load_cell_pixmap,
    load_combo_options,
    make_table_item,
    set_table_rows,
)


UNITS = ["pcs", "kg", "g", "litre", "ml", "pack", "box", "bottle"]


class ProductForm(FormDialog):

    def __init__(self, token=None, product=None, parent=None):
        self.token = token
        self.product = product
        self.image_path = None
        self._initial_category_id = product.get("category") if product else None
        self._initial_supplier_id = product.get("supplier") if product else None

        super().__init__(
            title="Edit Product" if product else "Add New Product",
            parent=parent,
            submit_text="Save Product",
            busy_text="Saving...",
            width=500,
        )

        self.build_fields()
        if product:
            self.load_product()

        load_combo_options(
            self.category_input,
            endpoints.CATEGORIES,
            owner=self,
            selected_value=self._initial_category_id,
            error_title="Categories",
        )
        load_combo_options(
            self.supplier_input,
            endpoints.SUPPLIERS,
            owner=self,
            empty_label="No Supplier",
            selected_value=self._initial_supplier_id,
            error_title="Suppliers",
        )

    def _create_spinbox(self, decimals, prefix="", value=0.0):
        spinbox = QDoubleSpinBox()
        spinbox.setMaximum(999999999)
        spinbox.setDecimals(decimals)
        if prefix:
            spinbox.setPrefix(prefix)
        if value:
            spinbox.setValue(value)
        return spinbox

    def build_fields(self):
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter product name")

        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Enter barcode")

        self.category_input = QComboBox()
        self.supplier_input = QComboBox()
        self.supplier_input.addItem("No Supplier", None)

        self.purchase_price = self._create_spinbox(2, prefix="KSh ")
        self.selling_price = self._create_spinbox(2, prefix="KSh ")
        self.stock_input = self._create_spinbox(3)
        self.reorder_input = self._create_spinbox(3, value=5.0)

        self.unit_input = QComboBox()
        self.unit_input.setEditable(True)
        self.unit_input.addItems(UNITS)

        self.active_input = QCheckBox("Product is active")
        self.active_input.setChecked(True)

        self.image_label = QLabel("No image")
        self.image_label.setObjectName("imagePreview")
        self.image_label.setFixedSize(110, 110)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.image_button = QPushButton("Choose Product Image")
        self.image_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.image_button.clicked.connect(self.choose_image)

        image_widget = QWidget()
        image_layout = QVBoxLayout(image_widget)
        image_layout.setContentsMargins(0, 0, 0, 0)
        image_layout.addWidget(self.image_label)
        image_layout.addWidget(self.image_button)

        self.add_field("Product Name:", self.name_input)
        self.add_field("Barcode:", self.barcode_input)
        self.add_field("Category:", self.category_input)
        self.add_field("Supplier:", self.supplier_input)
        self.add_field("Purchase Price:", self.purchase_price)
        self.add_field("Selling Price:", self.selling_price)
        self.add_field("Current Stock:", self.stock_input)
        self.add_field("Reorder Level:", self.reorder_input)
        self.add_field("Unit:", self.unit_input)
        self.add_field("Product Image:", image_widget)
        self.add_field("", self.active_input)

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

    def on_submit(self):
        name = self.name_input.text().strip()
        category_id = self.category_input.currentData()

        if not name:
            Notification.warning(self, "Validation", "Product name is required.")
            self.name_input.setFocus()
            return
        if category_id is None:
            Notification.warning(self, "Validation", "Please select a category.")
            return

        if not self.start_saving():
            return

        supplier_id = self.supplier_input.currentData()
        payload = {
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

        if self.product:
            request_fn = api_client.patch
            url = endpoints.product_detail(self.product["id"])
        else:
            request_fn = api_client.post
            url = endpoints.PRODUCTS

        request_fn(
            url,
            data=payload,
            file_paths=file_paths,
            timeout=30,
            owner=self,
            on_success=self._on_save_success,
            on_error=self._on_save_error,
            on_finished=self.finish_saving,
        )

    def _on_save_success(self, _data):
        if self.image_path:
            api_client.clear_image_cache()
        Notification.success(self, "Product saved successfully.", title="Success")
        self.accept()

    def _on_save_error(self, err: APIError):
        title = "Image Error" if err.kind == "file" else "Save Failed"
        self.handle_save_error(err, title=title)


class ProductsPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.products = []
        self._load_guard = RequestGuard()

        self.setObjectName("pageRoot")
        self.build_interface()
        self._deactivate_lock = BusyLock(
            self.deactivate_button,
            busy_text="Deactivating...",
        )
        self.load_products()

    def _create_toolbar_button(self, text, slot, object_name=None):
        button = QPushButton(text)
        if object_name:
            button.setObjectName(object_name)
        button.setMinimumHeight(40)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        return button

    def build_interface(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(14)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")
        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 12, 14, 12)
        toolbar.setSpacing(8)

        self.search_input = DebouncedSearchBar(
            placeholder="Search by product name or barcode...",
            delay_ms=300,
        )
        self.search_input.setMinimumHeight(40)
        self.search_input.search_triggered.connect(self.load_products)

        self.refresh_button = self._create_toolbar_button("Refresh", self.load_products)
        self.add_button = self._create_toolbar_button(
            "+ Add Product", self.add_product, object_name="primaryButton"
        )
        self.edit_button = self._create_toolbar_button("Edit", self.edit_product)
        self.deactivate_button = self._create_toolbar_button(
            "Deactivate", self.deactivate_product, object_name="dangerSoftButton"
        )
        self.categories_button = self._create_toolbar_button(
            "Categories", self.manage_categories
        )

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

        headers = [
            "Image", "Product Name", "Barcode", "Category", "Supplier",
            "Purchase Price", "Selling Price", "Stock", "Unit", "Status",
        ]
        resize_modes = [
            QHeaderView.ResizeMode.Fixed,
            QHeaderView.ResizeMode.Stretch,
            *[QHeaderView.ResizeMode.ResizeToContents] * 8,
        ]

        self.table = create_table(headers, resize_modes=resize_modes, row_height=62)
        self.table.setIconSize(QSize(48, 48))
        self.table.setColumnWidth(0, 68)

        table_layout.addWidget(self.table)
        main_layout.addWidget(table_card, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        main_layout.addWidget(self.status_label)

    def load_products(self, _query=None):
        generation = self._load_guard.next()
        search = self.search_input.text().strip()
        params = {"q": search} if search else None

        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("Loading...")
        self.status_label.setText("Loading products...")

        api_client.get(
            endpoints.PRODUCTS,
            params=params,
            timeout=15,
            owner=self,
            on_success=lambda result: self._on_products_loaded(generation, result),
            on_error=lambda err: self._on_products_error(generation, err),
            on_finished=lambda: self._on_products_finished(generation),
        )

    def _on_products_loaded(self, generation, result):
        if not self._load_guard.is_current(generation):
            return
        self.products = extract_results(result)
        self.populate_table(generation)

    def _on_products_error(self, generation, err: APIError):
        if not self._load_guard.is_current(generation) or err.kind == "auth":
            return
        self.status_label.setText(f"Could not load products: {err.message}")

    def _on_products_finished(self, generation):
        if self._load_guard.is_current(generation):
            self.refresh_button.setEnabled(True)
            self.refresh_button.setText("Refresh")

    def populate_table(self, generation):
        self.table.clearContents()
        rows = []

        for product in self.products:
            stock_color = "#DC2626" if product.get("is_low_stock") else None
            status_text, status_color = active_status(product.get("is_active"))

            rows.append([
                make_table_item(""),
                product.get("name", ""),
                product.get("barcode") or "-",
                product.get("category_name", ""),
                product.get("supplier_name") or "-",
                make_table_item(
                    format_ksh(product.get("purchase_price")),
                    align=Qt.AlignmentFlag.AlignCenter,
                ),
                make_table_item(
                    format_ksh(product.get("selling_price")),
                    align=Qt.AlignmentFlag.AlignCenter,
                ),
                make_table_item(
                    product.get("current_stock", 0),
                    align=Qt.AlignmentFlag.AlignCenter,
                    color=stock_color,
                ),
                product.get("unit", ""),
                make_table_item(status_text, color=status_color),
            ])

        set_table_rows(self.table, rows, row_data=self.products)

        for row, product in enumerate(self.products):
            if product.get("image"):
                load_cell_pixmap(
                    self.table,
                    row,
                    0,
                    product["image"],
                    size=48,
                    owner=self,
                    is_valid_fn=lambda g=generation: self._load_guard.is_current(g),
                )

        self.status_label.setText(f"{len(self.products)} product(s) displayed")

    def selected_product(self):
        product = get_selected_row_data(self.table)
        if not product:
            Notification.warning(self, "Select Product", "Please select a product first.")
            return None
        return product

    def add_product(self):
        if ProductForm(token=self.token, parent=self).exec():
            self.load_products()

    def edit_product(self):
        product = self.selected_product()
        if product and ProductForm(token=self.token, product=product, parent=self).exec():
            self.load_products()

    def deactivate_product(self):
        if self._deactivate_lock.is_busy:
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

        if not self._deactivate_lock.start():
            return

        api_client.patch(
            endpoints.product_detail(product["id"]),
            json={"is_active": False},
            timeout=15,
            owner=self,
            on_success=self._on_deactivate_success,
            on_error=self._on_deactivate_error,
            on_finished=self._deactivate_lock.finish,
        )

    def _on_deactivate_success(self, _data):
        Notification.success(self, "Product deactivated successfully.", title="Success")
        self.load_products()

    def _on_deactivate_error(self, err: APIError):
        handle_api_error(self, "Error", err)

    def manage_categories(self):
        CategoriesDialog(token=self.token, parent=self).exec()
        self.load_products()