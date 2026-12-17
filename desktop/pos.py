
import requests

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QLineEdit,
    QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox,
    QDoubleSpinBox, QDialog, QComboBox,
    QFormLayout, QDialogButtonBox, QAbstractItemView
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut


API_URL = "http://127.0.0.1:8000/api/auth/pos/"


class POSPage(QWidget):

    def __init__(self, token=None, username="User"):
        super().__init__()

        self.token = token
        self.username = username

        self.sale_id = None
        self.sale_reference = None
        self.cart = []
        self.payments = []
        self.sale_data = {}

        self.subtotal = 0.0
        self.total_amount = 0.0
        self.total_paid = 0.0
        self.balance = 0.0

        self.starting_sale = False
        self.processing_product = False
        self.processing_checkout = False

        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(300)
        self.search_timer.timeout.connect(
            lambda: self.search_product(show_feedback=False)
        )

        self.setStyleSheet("""
            QWidget {
                font-family: Segoe UI;
                color: #172554;
            }

            QFrame#panel {
                background: #FFFFFF;
                border: 1px solid #E5EAF2;
                border-radius: 12px;
            }

            QLabel#heading {
                font-size: 23px;
                font-weight: bold;
                color: #172554;
            }

            QLabel#section_title {
                font-size: 15px;
                font-weight: bold;
                color: #172554;
            }

            QLabel#muted {
                color: #64748B;
                font-size: 12px;
            }

            QLabel#summary_value {
                font-size: 17px;
                font-weight: bold;
                color: #172554;
            }

            QLabel#total_value {
                font-size: 25px;
                font-weight: bold;
                color: #2563EB;
            }

            QLabel#balance_value {
                font-size: 23px;
                font-weight: bold;
                color: #DC2626;
            }

            QLineEdit {
                background: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 12px;
                font-size: 13px;
                color: #172554;
            }

            QLineEdit:focus {
                border: 1px solid #2563EB;
                background: white;
            }

            QTableWidget {
                background: white;
                alternate-background-color: #F8FAFC;
                border: none;
                gridline-color: #E5EAF2;
                font-size: 12px;
                selection-background-color: #BFDBFE;
                selection-color: #1E3A8A;
            }

            QTableWidget::item:selected {
                background-color: #BFDBFE;
                color: #1E3A8A;
            }

            QTableWidget::item:hover {
                background-color: #EFF6FF;
                color: #172554;
            }

            QHeaderView::section {
                background: #F1F5F9;
                color: #475569;
                padding: 11px;
                border: none;
                font-weight: bold;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 11px;
                font-weight: bold;
                font-size: 12px;
            }

            QPushButton#primary {
                background: #2563EB;
                color: white;
            }

            QPushButton#primary:hover {
                background: #1D4ED8;
            }

            QPushButton#secondary {
                background: #EFF6FF;
                color: #1D4ED8;
            }

            QPushButton#secondary:hover {
                background: #DBEAFE;
            }

            QPushButton#success {
                background: #059669;
                color: white;
            }

            QPushButton#success:hover {
                background: #047857;
            }

            QPushButton#danger {
                background: #FEE2E2;
                color: #B91C1C;
                padding: 5px 9px;
                min-width: 76px;
            }

            QPushButton#danger:hover {
                background: #FECACA;
            }

            QPushButton#quantity {
                background: #EFF6FF;
                color: #1D4ED8;
                padding: 5px;
                min-width: 27px;
                max-width: 27px;
                min-height: 27px;
                max-height: 27px;
            }

            QPushButton:disabled {
                background: #E2E8F0;
                color: #94A3B8;
            }

            QDoubleSpinBox, QComboBox {
                background: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 9px;
                color: #172554;
            }

            QDialog {
                background: white;
            }
        """)

        self.build_interface()
        self.setup_shortcuts()
        self.update_sale_controls()

        QTimer.singleShot(100, self.start_new_sale)

    # -------------------------------------------------
    # API
    # -------------------------------------------------

    def api_headers(self):
        return {"Authorization": f"Token {self.token}"}

    def api_error_message(self, response):
        try:
            data = response.json()

            if isinstance(data, dict):
                return data.get("error") or data.get("detail") or str(data)

            return str(data)

        except ValueError:
            return response.text or "Unexpected server error."

    def show_error(self, error):
        message = str(error)

        if isinstance(error, requests.HTTPError):
            if error.response is not None:
                message = self.api_error_message(error.response)

        QMessageBox.critical(self, "POS Error", message)

    def request_api(self, method, endpoint, **kwargs):
        response = requests.request(
            method,
            API_URL + endpoint,
            headers=self.api_headers(),
            timeout=10,
            **kwargs
        )

        response.raise_for_status()
        return response.json()

    # -------------------------------------------------
    # INTERFACE
    # -------------------------------------------------

    def build_interface(self):

        main = QVBoxLayout(self)
        main.setContentsMargins(5, 5, 5, 5)
        main.setSpacing(15)

        header = QHBoxLayout()
        title_section = QVBoxLayout()

        title = QLabel("Point of Sale")
        title.setObjectName("heading")

        subtitle = QLabel(
            "Scan or search products to build the current sale."
        )
        subtitle.setObjectName("muted")

        title_section.addWidget(title)
        title_section.addWidget(subtitle)

        header.addLayout(title_section)
        header.addStretch()

        cashier_frame = QFrame()
        cashier_frame.setStyleSheet("""
            QFrame {
                background: #EFF6FF;
                border-radius: 8px;
            }
        """)

        cashier_layout = QVBoxLayout(cashier_frame)
        cashier_layout.setContentsMargins(15, 8, 15, 8)

        cashier_title = QLabel("CASHIER")
        cashier_title.setStyleSheet(
            "font-size:10px;font-weight:bold;color:#64748B;"
        )

        cashier_name = QLabel(self.username)
        cashier_name.setStyleSheet(
            "font-size:13px;font-weight:bold;color:#1D4ED8;"
        )

        cashier_layout.addWidget(cashier_title)
        cashier_layout.addWidget(cashier_name)

        header.addWidget(cashier_frame)

        self.sale_label = QLabel("STARTING SALE...")
        self.sale_label.setStyleSheet("""
            background: #FEF3C7;
            color: #92400E;
            padding: 10px 14px;
            border-radius: 7px;
            font-size: 11px;
            font-weight: bold;
        """)

        header.addWidget(self.sale_label)
        main.addLayout(header)

        content = QHBoxLayout()
        content.setSpacing(15)

        left = QFrame()
        left.setObjectName("panel")

        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(18, 18, 18, 18)
        left_layout.setSpacing(13)

        search_title = QLabel("Product Search")
        search_title.setObjectName("section_title")

        search_subtitle = QLabel(
            "Scan a barcode or type a product name. "
            "Select a result to add it to this sale."
        )
        search_subtitle.setObjectName("muted")
        search_subtitle.setWordWrap(True)

        left_layout.addWidget(search_title)
        left_layout.addWidget(search_subtitle)

        search_row = QHBoxLayout()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Scan barcode or search product..."
        )

        self.search_input.textChanged.connect(
            self.on_search_text_changed
        )

        self.search_input.returnPressed.connect(self.search_product)

        self.search_button = QPushButton("Search")
        self.search_button.setObjectName("primary")
        self.search_button.clicked.connect(self.search_product)

        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_button)

        left_layout.addLayout(search_row)

        results_header = QLabel("Matching Products")
        results_header.setObjectName("section_title")

        left_layout.addWidget(results_header)

        self.product_results = QTableWidget(0, 4)
        self.product_results.setHorizontalHeaderLabels([
            "Product", "Barcode", "Price", "Stock"
        ])

        self.product_results.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.product_results.setMaximumHeight(185)

        self.product_results.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.product_results.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.product_results.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.product_results.verticalHeader().setVisible(False)
        self.product_results.cellClicked.connect(self.add_selected_product)

        left_layout.addWidget(self.product_results)

        add_row = QHBoxLayout()

        self.add_product_button = QPushButton(
            "🛒  Add Selected Product"
        )
        self.add_product_button.setObjectName("secondary")
        self.add_product_button.setMinimumHeight(40)
        self.add_product_button.clicked.connect(self.add_selected_product)

        add_row.addWidget(self.add_product_button)
        add_row.addStretch()

        left_layout.addLayout(add_row)

        cart_header = QHBoxLayout()

        cart_title = QLabel("Current Sale")
        cart_title.setObjectName("section_title")

        self.cart_count_label = QLabel("0 items")
        self.cart_count_label.setObjectName("muted")

        cart_header.addWidget(cart_title)
        cart_header.addStretch()
        cart_header.addWidget(self.cart_count_label)

        left_layout.addLayout(cart_header)

        self.cart_table = QTableWidget(0, 5)
        self.cart_table.setHorizontalHeaderLabels([
            "Product", "Quantity", "Unit Price", "Total", "Actions"
        ])

        cart_header = self.cart_table.horizontalHeader()

        cart_header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        for column in range(1, 5):
            cart_header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )

        self.cart_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.cart_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setAlternatingRowColors(True)

        left_layout.addWidget(self.cart_table, 1)

        right = QFrame()
        right.setObjectName("panel")
        right.setFixedWidth(290)

        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(18, 18, 18, 18)
        right_layout.setSpacing(13)

        summary_title = QLabel("Sale Summary")
        summary_title.setObjectName("section_title")

        right_layout.addWidget(summary_title)

        self.subtotal_label = QLabel("KSh 0.00")
        self.subtotal_label.setObjectName("summary_value")

        self.total_label = QLabel("KSh 0.00")
        self.total_label.setObjectName("total_value")

        self.paid_label = QLabel("KSh 0.00")
        self.paid_label.setObjectName("summary_value")

        self.balance_label = QLabel("KSh 0.00")
        self.balance_label.setObjectName("balance_value")

        self.add_summary_row(right_layout, "Subtotal", self.subtotal_label)
        self.add_summary_row(right_layout, "Total Amount", self.total_label)
        self.add_summary_row(right_layout, "Amount Paid", self.paid_label)

        right_layout.addSpacing(5)
        right_layout.addWidget(QLabel("BALANCE DUE"))
        right_layout.addWidget(self.balance_label)
        right_layout.addSpacing(12)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet("color:#E5EAF2;background:#E5EAF2;")

        right_layout.addWidget(separator)

        self.complete_button = QPushButton("Complete Sale")
        self.complete_button.setObjectName("success")
        self.complete_button.setMinimumHeight(46)
        self.complete_button.clicked.connect(self.complete_sale)

        right_layout.addWidget(self.complete_button)
        right_layout.addStretch()

        help_label = QLabel(
            "F3  Search Products\n"
            "F5  Checkout\n\n"
            "Use Complete Sale to record customer "
            "payments and finish the transaction."
        )

        help_label.setWordWrap(True)
        help_label.setStyleSheet("""
            background: #F8FAFC;
            color: #64748B;
            border-radius: 7px;
            padding: 10px;
            font-size: 11px;
        """)

        right_layout.addWidget(help_label)

        content.addWidget(left, 1)
        content.addWidget(right)

        main.addLayout(content, 1)

    def add_summary_row(self, layout, title, value_label):
        row = QHBoxLayout()

        label = QLabel(title)
        label.setObjectName("muted")

        row.addWidget(label)
        row.addStretch()
        row.addWidget(value_label)

        layout.addLayout(row)

    # -------------------------------------------------
    # KEYBOARD SHORTCUTS
    # -------------------------------------------------

    def setup_shortcuts(self):

        shortcuts = [
            ("F3", lambda: self.search_input.setFocus()),
            ("F5", self.complete_sale)
        ]

        self.shortcuts = []

        for key, callback in shortcuts:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)

    # -------------------------------------------------
    # SALE CONTROLS
    # -------------------------------------------------

    def update_sale_controls(self):

        active = self.sale_id is not None
        has_items = bool(self.cart)

        self.add_product_button.setEnabled(active)
        self.search_input.setEnabled(active)
        self.search_button.setEnabled(active)

        self.complete_button.setEnabled(
            active and has_items and not self.processing_checkout
        )

    # -------------------------------------------------
    # AUTOMATIC SALE CREATION
    # -------------------------------------------------

    def start_new_sale(self):

        if self.sale_id is not None or self.starting_sale:
            return

        self.starting_sale = True

        self.sale_label.setText("STARTING SALE...")
        self.search_input.setEnabled(False)
        self.search_button.setEnabled(False)

        try:
            data = self.request_api("POST", "sales/")

            self.sale_id = data["id"]
            self.sale_reference = data["reference"]

            self.cart = data.get("items", [])
            self.payments = data.get("payments", [])
            self.sale_data = data

            self.sale_label.setText(f"SALE: {self.sale_reference}")
            self.sale_label.setStyleSheet("""
                background: #DCFCE7;
                color: #15803D;
                padding: 10px 14px;
                border-radius: 7px;
                font-size: 11px;
                font-weight: bold;
            """)

            self.refresh_cart()

            self.search_input.setEnabled(True)
            self.search_button.setEnabled(True)
            self.search_input.setFocus()

        except (requests.RequestException, KeyError, ValueError) as error:
            self.sale_label.setText("SALE NOT STARTED")
            self.show_error(error)

        finally:
            self.starting_sale = False
            self.update_sale_controls()

    # -------------------------------------------------
    # LIVE PRODUCT SEARCH
    # -------------------------------------------------

    def on_search_text_changed(self, text):

        query = text.strip()
        self.search_timer.stop()

        if not query:
            self.product_results.setRowCount(0)
            return

        if self.sale_id is None:
            return

        self.search_timer.start()

    def search_product(self, show_feedback=True):

        query = self.search_input.text().strip()

        if self.sale_id is None:
            return

        if not query:
            self.product_results.setRowCount(0)
            return

        try:
            products = self.request_api(
                "GET",
                "products/",
                params={"q": query}
            )

            self.product_results.setRowCount(0)

            for product in products:

                row = self.product_results.rowCount()
                self.product_results.insertRow(row)

                values = [
                    product.get("name", ""),
                    product.get("barcode") or "-",
                    f'{float(product["selling_price"]):,.2f}',
                    product.get("current_stock", 0)
                ]

                for column, value in enumerate(values):

                    item = QTableWidgetItem(str(value))

                    if column == 0:
                        item.setData(Qt.ItemDataRole.UserRole, product)

                    if column in (2, 3):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                    self.product_results.setItem(row, column, item)

            if products:
                self.product_results.selectRow(0)

                if (
                    len(products) == 1
                    and products[0].get("barcode") == query
                ):
                    self.add_product_from_data(products[0])

            elif show_feedback:
                QMessageBox.information(
                    self, "Product Search", "No matching products found."
                )

        except (
            requests.RequestException, KeyError, ValueError, TypeError
        ) as error:
            self.show_error(error)

    # -------------------------------------------------
    # ADD PRODUCT
    # -------------------------------------------------

    def add_selected_product(self, row=None, column=None):

        if self.processing_product:
            return

        if row is None:
            row = self.product_results.currentRow()

        if row < 0:
            return

        item = self.product_results.item(row, 0)

        if item is None:
            return

        product = item.data(Qt.ItemDataRole.UserRole)

        if not product:
            return

        self.add_product_from_data(product)

    def add_product_from_data(self, product):

        if self.sale_id is None or self.processing_product:
            return

        barcode = product.get("barcode")

        if not barcode:
            QMessageBox.warning(
                self,
                "Missing Barcode",
                "This product has no barcode and cannot be added "
                "through the current POS endpoint."
            )
            return

        self.search_timer.stop()
        self.processing_product = True
        self.product_results.setEnabled(False)
        self.add_product_button.setEnabled(False)

        try:
            self.request_api(
                "POST",
                f"sales/{self.sale_id}/items/",
                json={"barcode": barcode, "quantity": "1"}
            )

            self.load_sale()

            self.search_input.clear()
            self.search_input.setFocus()

        except requests.RequestException as error:
            self.show_error(error)

        finally:
            self.processing_product = False
            self.product_results.setEnabled(True)
            self.update_sale_controls()

    # -------------------------------------------------
    # LOAD SALE
    # -------------------------------------------------

    def load_sale(self):

        if self.sale_id is None:
            return

        sale = self.request_api("GET", f"sales/{self.sale_id}/")

        self.sale_data = sale
        self.cart = sale.get("items", [])
        self.payments = sale.get("payments", [])

        self.refresh_cart()

    # -------------------------------------------------
    # CART MANAGEMENT
    # -------------------------------------------------

    def format_quantity(self, quantity):

        value = float(quantity)

        if value.is_integer():
            return str(int(value))

        return f"{value:.3f}".rstrip("0").rstrip(".")

    def change_quantity(self, item_id, current_quantity, change):

        if self.sale_id is None:
            return

        new_quantity = float(current_quantity) + change

        if new_quantity <= 0:
            return

        try:
            self.request_api(
                "PATCH",
                f"sales/{self.sale_id}/items/{item_id}/",
                json={"quantity": str(new_quantity)}
            )

            self.load_sale()

        except requests.RequestException as error:
            self.show_error(error)

    def remove_cart_item(self, item_id, product_name):

        if self.sale_id is None:
            return

        confirmation = QMessageBox.question(
            self,
            "Remove Product",
            f"Remove {product_name} from this sale?",
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            self.request_api(
                "DELETE",
                f"sales/{self.sale_id}/items/{item_id}/"
            )

            self.load_sale()

        except requests.RequestException as error:
            self.show_error(error)

    def refresh_cart(self):

        self.cart_table.setRowCount(0)

        self.subtotal = float(self.sale_data.get("subtotal", 0))
        self.total_amount = float(
            self.sale_data.get("total_amount", self.subtotal)
        )
        self.total_paid = float(self.sale_data.get("total_paid", 0))
        self.balance = float(
            self.sale_data.get(
                "balance",
                max(self.total_amount - self.total_paid, 0)
            )
        )

        item_count = 0

        for item in self.cart:

            row = self.cart_table.rowCount()
            self.cart_table.insertRow(row)

            quantity = float(item["quantity"])
            unit_price = float(item["unit_price"])
            line_total = float(item["line_total"])

            item_count += quantity

            values = [
                item.get("product_name", ""),
                self.format_quantity(quantity),
                f"{unit_price:,.2f}",
                f"{line_total:,.2f}"
            ]

            for column, value in enumerate(values):

                table_item = QTableWidgetItem(str(value))

                if column > 0:
                    table_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.cart_table.setItem(row, column, table_item)

            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(4, 2, 4, 2)
            action_layout.setSpacing(5)

            decrease_button = QPushButton("−")
            decrease_button.setObjectName("quantity")
            decrease_button.setToolTip("Decrease quantity")
            decrease_button.setEnabled(quantity > 1)

            decrease_button.clicked.connect(
                lambda checked=False, iid=item["id"], qty=quantity:
                self.change_quantity(iid, qty, -1)
            )

            increase_button = QPushButton("+")
            increase_button.setObjectName("quantity")
            increase_button.setToolTip("Increase quantity")

            increase_button.clicked.connect(
                lambda checked=False, iid=item["id"], qty=quantity:
                self.change_quantity(iid, qty, 1)
            )

            remove_button = QPushButton("Remove")
            remove_button.setObjectName("danger")
            remove_button.setToolTip("Remove product from sale")
            remove_button.setMinimumWidth(78)
            remove_button.setFixedHeight(29)

            remove_button.clicked.connect(
                lambda checked=False, iid=item["id"],
                name=item.get("product_name", "product"):
                self.remove_cart_item(iid, name)
            )

            action_layout.addWidget(decrease_button)
            action_layout.addWidget(increase_button)
            action_layout.addWidget(remove_button)

            self.cart_table.setCellWidget(row, 4, action_widget)
            self.cart_table.setRowHeight(row, 38)

        self.subtotal_label.setText(f"KSh {self.subtotal:,.2f}")
        self.total_label.setText(f"KSh {self.total_amount:,.2f}")
        self.paid_label.setText(f"KSh {self.total_paid:,.2f}")
        self.balance_label.setText(f"KSh {self.balance:,.2f}")

        self.cart_count_label.setText(
            f"{self.format_quantity(item_count)} items"
        )

        self.update_sale_controls()

    # -------------------------------------------------
    # CHECKOUT / PAYMENT
    # -------------------------------------------------

    def complete_sale(self):

        if self.sale_id is None:
            QMessageBox.warning(self, "Checkout", "No active sale.")
            return

        if not self.cart:
            QMessageBox.warning(
                self, "Checkout",
                "Add products before completing the sale."
            )
            return

        if self.processing_checkout:
            return

        self.open_checkout_dialog()

    def open_checkout_dialog(self):

        dialog = QDialog(self)
        dialog.setWindowTitle("Customer Checkout")
        dialog.setMinimumWidth(440)
        dialog.setModal(True)

        dialog.setStyleSheet("""
            QDialog {
                background: #FFFFFF;
            }

            QLabel {
                color: #334155;
            }

            QLabel#checkout_heading {
                font-size: 21px;
                font-weight: bold;
                color: #172554;
            }

            QLabel#checkout_muted {
                font-size: 12px;
                color: #64748B;
            }

            QFrame#balance_card {
                background: #EFF6FF;
                border: 1px solid #DBEAFE;
                border-radius: 10px;
            }

            QLabel#balance_caption {
                color: #64748B;
                font-size: 12px;
                font-weight: bold;
            }

            QLabel#balance_amount {
                color: #1D4ED8;
                font-size: 25px;
                font-weight: bold;
            }

            QLineEdit, QComboBox, QDoubleSpinBox {
                background: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 10px;
                color: #172554;
                min-height: 20px;
            }

            QLineEdit:focus, QComboBox:focus,
            QDoubleSpinBox:focus {
                border: 1px solid #2563EB;
                background: white;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 11px 17px;
                font-weight: bold;
                min-width: 100px;
            }

            QPushButton#checkout_button {
                background: #059669;
                color: white;
            }

            QPushButton#checkout_button:hover {
                background: #047857;
            }

            QPushButton#cancel_button {
                background: #F1F5F9;
                color: #475569;
            }

            QPushButton#cancel_button:hover {
                background: #E2E8F0;
            }
        """)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(17)

        heading = QLabel("Complete Customer Sale")
        heading.setObjectName("checkout_heading")

        subtitle = QLabel(f"Sale reference: {self.sale_reference}")
        subtitle.setObjectName("checkout_muted")

        layout.addWidget(heading)
        layout.addWidget(subtitle)

        balance_card = QFrame()
        balance_card.setObjectName("balance_card")

        balance_layout = QVBoxLayout(balance_card)
        balance_layout.setContentsMargins(16, 14, 16, 14)
        balance_layout.setSpacing(5)

        balance_caption = QLabel("OUTSTANDING BALANCE")
        balance_caption.setObjectName("balance_caption")

        balance_amount = QLabel(f"KSh {self.balance:,.2f}")
        balance_amount.setObjectName("balance_amount")

        balance_layout.addWidget(balance_caption)
        balance_layout.addWidget(balance_amount)

        layout.addWidget(balance_card)

        form = QFormLayout()
        form.setSpacing(13)

        method = QComboBox()
        method.addItems(["CASH", "MPESA", "CARD"])

        # No currency prefix: enter plain numbers such as 200 or 500.
        amount = QDoubleSpinBox()
        amount.setDecimals(2)
        amount.setMinimum(0.01)
        amount.setMaximum(max(self.balance, 0.01))
        amount.setSingleStep(100)
        amount.setValue(self.balance)
        amount.setPrefix("")
        amount.setSuffix("")
        amount.setGroupSeparatorShown(False)
        amount.setKeyboardTracking(False)
        amount.setAccelerated(True)

        reference = QLineEdit()
        reference.setPlaceholderText(
            "Enter transaction reference if applicable"
        )

        form.addRow("Payment Method", method)
        form.addRow("Amount Received (KSh)", amount)
        form.addRow("Transaction Reference", reference)

        layout.addLayout(form)

        hint = QLabel(
            "For split payments, enter the amount received "
            "through this method. You can record another "
            "payment for the remaining balance."
        )
        hint.setWordWrap(True)
        hint.setObjectName("checkout_muted")

        layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )

        pay_button = buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )
        pay_button.setObjectName("checkout_button")

        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        cancel_button.setObjectName("cancel_button")

        pay_button.setText("Pay & Complete Sale")
        cancel_button.setText("Cancel")

        def update_payment_button(value):
            if value >= self.balance - 0.009:
                pay_button.setText("Pay & Complete Sale")
            else:
                pay_button.setText("Record Partial Payment")

        amount.valueChanged.connect(update_payment_button)
        update_payment_button(amount.value())

        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout.addWidget(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        payment_amount = round(amount.value(), 2)

        if payment_amount <= 0:
            QMessageBox.warning(
                self, "Invalid Payment",
                "Enter an amount greater than zero."
            )
            return

        if payment_amount > self.balance + 0.009:
            QMessageBox.warning(
                self, "Invalid Payment",
                "The payment cannot exceed the outstanding balance."
            )
            return

        self.processing_checkout = True
        self.update_sale_controls()

        try:
            self.request_api(
                "POST",
                f"sales/{self.sale_id}/payments/",
                json={
                    "method": method.currentText(),
                    "amount": str(payment_amount),
                    "reference": reference.text().strip()
                }
            )

            self.load_sale()

            if self.balance <= 0.009:
                self.finalize_sale()
            else:
                QMessageBox.information(
                    self,
                    "Payment Recorded",
                    f"Payment recorded successfully.\n\n"
                    f"Remaining balance: KSh {self.balance:,.2f}\n\n"
                    f"Click Complete Sale again to record "
                    f"the next payment."
                )

        except requests.RequestException as error:
            self.show_error(error)

            try:
                self.load_sale()
            except requests.RequestException:
                pass

        finally:
            self.processing_checkout = False
            self.update_sale_controls()

    # -------------------------------------------------
    # FINALIZE SALE
    # -------------------------------------------------

    def finalize_sale(self):

        if self.sale_id is None:
            return

        completed_reference = self.sale_reference

        try:
            self.request_api(
                "POST",
                f"sales/{self.sale_id}/complete/"
            )

            self.sale_id = None
            self.sale_reference = None

            self.cart = []
            self.payments = []
            self.sale_data = {}

            self.subtotal = 0.0
            self.total_amount = 0.0
            self.total_paid = 0.0
            self.balance = 0.0

            self.search_timer.stop()
            self.search_input.clear()
            self.product_results.setRowCount(0)
            self.cart_table.setRowCount(0)

            self.sale_label.setText("NO ACTIVE SALE")
            self.sale_label.setStyleSheet("""
                background: #F1F5F9;
                color: #64748B;
                padding: 10px 14px;
                border-radius: 7px;
                font-size: 11px;
                font-weight: bold;
            """)

            self.refresh_cart()
            self.update_sale_controls()

            QMessageBox.information(
                self,
                "Sale Completed",
                f"Sale {completed_reference} "
                f"completed successfully."
            )

            self.start_new_sale()

        except requests.RequestException as error:
            self.show_error(error)
