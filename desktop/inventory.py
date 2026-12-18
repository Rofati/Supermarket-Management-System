import requests
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QFrame, QTabWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit,
    QFormLayout, QMessageBox
)

from notifications import Notification


BASE_URL = "http://127.0.0.1:8000/api/inventory/"


class InventoryPage(QWidget):

    def __init__(self, token, username="User", parent=None):
        super().__init__(parent)

        self.username = username
        self.token = str(token).strip()
        if self.token.startswith("Token "):
            self.token = self.token[6:].strip()

        self.headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json",
        }
        self.products = []
        self.product_lookup = {}

        self.setObjectName("pageRoot")
        self.init_ui()
        self.load_inventory()

    def notify_error(self, message):
        Notification.error(self, "Inventory", str(message))

    def notify_success(self, message):
        Notification.success(self, str(message), title="Inventory")

    def notify_warning(self, message):
        Notification.warning(self, "Inventory", str(message))

    def api_get(self, endpoint, params=None):
        response = requests.get(
            BASE_URL + endpoint, headers=self.headers, params=params, timeout=15
        )
        response.raise_for_status()
        return response.json()

    def api_post(self, endpoint, payload):
        response = requests.post(
            BASE_URL + endpoint, headers=self.headers, json=payload, timeout=15
        )
        response.raise_for_status()
        return response.json() if response.content else {}

    def get_error_message(self, error):
        response = getattr(error, "response", None)
        if response is not None:
            try:
                data = response.json()
                if isinstance(data, dict):
                    if "detail" in data:
                        return str(data["detail"])
                    if "error" in data:
                        return str(data["error"])
                    return "; ".join(f"{k}: {v}" for k, v in data.items())
                return str(data)
            except ValueError:
                return response.text or str(error)
        return str(error)

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(14)

        action_bar = QHBoxLayout()
        hint = QLabel("Monitor live stock levels, adjustments, damages, and movement history.")
        hint.setObjectName("muted")

        refresh_button = QPushButton("Refresh Inventory")
        refresh_button.setObjectName("primaryButton")
        refresh_button.clicked.connect(self.load_inventory)

        action_bar.addWidget(hint)
        action_bar.addStretch()
        action_bar.addWidget(refresh_button)
        main_layout.addLayout(action_bar)

        summary_layout = QGridLayout()
        summary_layout.setSpacing(12)

        self.total_products_value = self.create_summary_card(
            summary_layout, 0, 0, "TOTAL PRODUCTS", "0"
        )
        self.low_stock_value = self.create_summary_card(
            summary_layout, 0, 1, "LOW STOCK", "0"
        )
        self.out_of_stock_value = self.create_summary_card(
            summary_layout, 0, 2, "OUT OF STOCK", "0"
        )
        self.stock_valuation_value = self.create_summary_card(
            summary_layout, 0, 3, "STOCK VALUATION", "KSh 0.00"
        )
        main_layout.addLayout(summary_layout)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_stock_tab(), "Stock Levels")
        self.tabs.addTab(self.create_low_stock_tab(), "Low Stock")
        self.tabs.addTab(self.create_adjustment_tab(), "Stock Adjustment")
        self.tabs.addTab(self.create_damage_tab(), "Damaged Stock")
        self.tabs.addTab(self.create_returns_tab(), "Stock Returns")
        self.tabs.addTab(self.create_movements_tab(), "Movement History")

        main_layout.addWidget(self.tabs, 1)

    def create_summary_card(self, layout, row, column, heading, value):
        card = QFrame()
        card.setObjectName("statCard")

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(6)

        heading_label = QLabel(heading)
        heading_label.setObjectName("statTitle")

        value_label = QLabel(value)
        value_label.setObjectName("statValue")

        card_layout.addWidget(heading_label)
        card_layout.addWidget(value_label)
        layout.addWidget(card, row, column)
        return value_label

    def create_table(self, headers):
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(44)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setSortingEnabled(True)
        return table

    def set_table_data(self, table, rows):
        table.setSortingEnabled(False)
        table.setRowCount(0)
        for row_data in rows:
            row = table.rowCount()
            table.insertRow(row)
            for column, value in enumerate(row_data):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
                )
                table.setItem(row, column, item)
        table.setSortingEnabled(True)

    def create_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        search_layout = QHBoxLayout()
        self.stock_search = QLineEdit()
        self.stock_search.setPlaceholderText("Search product name, barcode or category...")
        self.stock_search.returnPressed.connect(self.load_stock)

        search_button = QPushButton("Search")
        search_button.setObjectName("primaryButton")
        search_button.clicked.connect(self.load_stock)

        search_layout.addWidget(self.stock_search)
        search_layout.addWidget(search_button)
        layout.addLayout(search_layout)

        self.stock_table = self.create_table([
            "ID", "Product", "Barcode", "Category",
            "Current Stock", "Reorder Level", "Unit", "Status",
        ])
        layout.addWidget(self.stock_table)
        return widget

    def create_low_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        description = QLabel("Products that have fallen below their reorder level.")
        description.setObjectName("muted")
        layout.addWidget(description)

        self.low_stock_table = self.create_table([
            "ID", "Product", "Barcode", "Category",
            "Current Stock", "Reorder Level", "Unit",
        ])
        layout.addWidget(self.low_stock_table)
        return widget

    def create_adjustment_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(12)

        self.adjust_product = QComboBox()
        self.adjust_action = QComboBox()
        self.adjust_action.addItem("Increase Stock", "INCREASE")
        self.adjust_action.addItem("Decrease Stock", "DECREASE")

        self.adjust_quantity = QDoubleSpinBox()
        self.adjust_quantity.setRange(0.001, 999999999)
        self.adjust_quantity.setDecimals(3)
        self.adjust_quantity.setValue(1)

        self.adjust_reference = QLineEdit()
        self.adjust_reference.setPlaceholderText("Optional reference number")

        self.adjust_notes = QTextEdit()
        self.adjust_notes.setMaximumHeight(110)
        self.adjust_notes.setPlaceholderText("Enter the reason for this stock adjustment...")

        form.addRow("Select Product:", self.adjust_product)
        form.addRow("Adjustment Type:", self.adjust_action)
        form.addRow("Quantity:", self.adjust_quantity)
        form.addRow("Reference:", self.adjust_reference)
        form.addRow("Reason:", self.adjust_notes)
        layout.addLayout(form)

        button = QPushButton("Save Stock Adjustment")
        button.setObjectName("primaryButton")
        button.setMinimumHeight(42)
        button.clicked.connect(
            lambda: self.submit_adjustment(
                self.adjust_product, self.adjust_action.currentData(),
                self.adjust_quantity, self.adjust_reference, self.adjust_notes
            )
        )
        layout.addWidget(button)
        layout.addStretch()
        return widget

    def create_damage_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(12)

        self.damage_product = QComboBox()
        self.damage_quantity = QDoubleSpinBox()
        self.damage_quantity.setRange(0.001, 999999999)
        self.damage_quantity.setDecimals(3)
        self.damage_quantity.setValue(1)

        self.damage_reference = QLineEdit()
        self.damage_reference.setPlaceholderText("Optional damage reference")

        self.damage_notes = QTextEdit()
        self.damage_notes.setMaximumHeight(110)
        self.damage_notes.setPlaceholderText("Describe the damaged goods...")

        form.addRow("Select Product:", self.damage_product)
        form.addRow("Quantity:", self.damage_quantity)
        form.addRow("Reference:", self.damage_reference)
        form.addRow("Reason:", self.damage_notes)
        layout.addLayout(form)

        button = QPushButton("Record Damaged Stock")
        button.setObjectName("dangerButton")
        button.setMinimumHeight(42)
        button.clicked.connect(
            lambda: self.submit_adjustment(
                self.damage_product, "DAMAGE",
                self.damage_quantity, self.damage_reference, self.damage_notes
            )
        )
        layout.addWidget(button)
        layout.addStretch()
        return widget

    def create_returns_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(12)

        self.return_product = QComboBox()
        self.return_quantity = QDoubleSpinBox()
        self.return_quantity.setRange(0.001, 999999999)
        self.return_quantity.setDecimals(3)
        self.return_quantity.setValue(1)

        self.return_reference = QLineEdit()
        self.return_reference.setPlaceholderText("Original sale or return reference")

        self.return_notes = QTextEdit()
        self.return_notes.setMaximumHeight(110)
        self.return_notes.setPlaceholderText("Enter the reason for the stock return...")

        form.addRow("Select Product:", self.return_product)
        form.addRow("Quantity:", self.return_quantity)
        form.addRow("Reference:", self.return_reference)
        form.addRow("Reason:", self.return_notes)
        layout.addLayout(form)

        button = QPushButton("Record Stock Return")
        button.setObjectName("primaryButton")
        button.setMinimumHeight(42)
        button.clicked.connect(
            lambda: self.submit_adjustment(
                self.return_product, "RETURN",
                self.return_quantity, self.return_reference, self.return_notes
            )
        )
        layout.addWidget(button)
        layout.addStretch()
        return widget

    def create_movements_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        search_layout = QHBoxLayout()
        self.movement_search = QLineEdit()
        self.movement_search.setPlaceholderText("Search product, reference or notes...")
        self.movement_search.returnPressed.connect(self.load_movements)

        search_button = QPushButton("Search")
        search_button.setObjectName("primaryButton")
        search_button.clicked.connect(self.load_movements)

        search_layout.addWidget(self.movement_search)
        search_layout.addWidget(search_button)
        layout.addLayout(search_layout)

        self.movements_table = self.create_table([
            "Date", "Product", "Barcode", "Movement Type",
            "Quantity", "Reference", "Notes",
        ])
        layout.addWidget(self.movements_table)
        return widget

    def load_inventory(self):
        self.load_summary()
        self.load_stock()
        self.load_low_stock()
        self.load_movements()
        self.load_product_choices()

    def load_summary(self):
        try:
            data = self.api_get("products/summary/")
            self.total_products_value.setText(str(data.get("total_products", 0)))
            self.low_stock_value.setText(str(data.get("low_stock", 0)))
            self.out_of_stock_value.setText(str(data.get("out_of_stock", 0)))
            valuation = Decimal(str(data.get("stock_valuation", 0)))
            self.stock_valuation_value.setText(f"KSh {valuation:,.2f}")
        except requests.exceptions.HTTPError as error:
            self.notify_error("Unable to load inventory summary: " + self.get_error_message(error))
        except requests.exceptions.RequestException as error:
            self.notify_error(f"Unable to connect to the inventory API: {error}")
        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid inventory summary response: {error}")

    def load_stock(self):
        try:
            search = self.stock_search.text().strip()
            data = self.api_get("products/", params={"q": search} if search else None)
            if isinstance(data, dict):
                data = data.get("results", [])
            self.products = data or []

            rows = []
            for product in self.products:
                stock = Decimal(str(product.get("current_stock", 0)))
                reorder = Decimal(str(product.get("reorder_level", 0)))
                if stock <= 0:
                    status = "OUT OF STOCK"
                elif stock <= reorder:
                    status = "LOW STOCK"
                else:
                    status = "IN STOCK"

                rows.append([
                    product.get("id", ""),
                    product.get("name", ""),
                    product.get("barcode") or "-",
                    product.get("category_name", "-"),
                    f"{stock:,.3f}",
                    f"{reorder:,.3f}",
                    product.get("unit", "pcs"),
                    status,
                ])

            self.set_table_data(self.stock_table, rows)

            for row in range(self.stock_table.rowCount()):
                status_item = self.stock_table.item(row, 7)
                if status_item:
                    text = status_item.text()
                    if text == "OUT OF STOCK":
                        status_item.setForeground(QColor("#DC2626"))
                    elif text == "LOW STOCK":
                        status_item.setForeground(QColor("#D97706"))
                    else:
                        status_item.setForeground(QColor("#15803D"))
        except requests.exceptions.RequestException as error:
            self.notify_error("Unable to load stock levels: " + self.get_error_message(error))
        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid stock data: {error}")

    def load_low_stock(self):
        try:
            data = self.api_get("products/low_stock/")
            if isinstance(data, dict):
                data = data.get("results", [])
            rows = [
                [
                    p.get("id", ""), p.get("name", ""), p.get("barcode") or "-",
                    p.get("category_name", "-"),
                    f"{Decimal(str(p.get('current_stock', 0))):,.3f}",
                    f"{Decimal(str(p.get('reorder_level', 0))):,.3f}",
                    p.get("unit", "pcs"),
                ]
                for p in data
            ]
            self.set_table_data(self.low_stock_table, rows)
        except requests.exceptions.RequestException as error:
            self.notify_error("Unable to load low-stock products: " + self.get_error_message(error))
        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid low-stock data: {error}")

    def load_movements(self):
        try:
            search = self.movement_search.text().strip()
            data = self.api_get("movements/", params={"q": search} if search else None)
            if isinstance(data, dict):
                data = data.get("results", [])
            rows = [
                [
                    str(m.get("created_at", "")).replace("T", " ")[:19],
                    m.get("product_name", "-"),
                    m.get("product_barcode") or "-",
                    m.get("movement_type", ""),
                    m.get("quantity", 0),
                    m.get("reference") or "-",
                    m.get("notes") or "-",
                ]
                for m in data
            ]
            self.set_table_data(self.movements_table, rows)
        except requests.exceptions.RequestException as error:
            self.notify_error("Unable to load movement history: " + self.get_error_message(error))

    def load_product_choices(self):
        try:
            data = self.api_get("products/", params={"active": "true"})
            if isinstance(data, dict):
                data = data.get("results", [])
            self.products = data or []
            self.product_lookup = {str(p["id"]): p for p in self.products}

            for combo in (self.adjust_product, self.damage_product, self.return_product):
                combo.clear()
                for p in self.products:
                    label = f'{p["name"]} ({p.get("current_stock", 0)} {p.get("unit", "pcs")})'
                    combo.addItem(label, p["id"])
        except requests.exceptions.RequestException as error:
            self.notify_error("Unable to load product choices: " + self.get_error_message(error))

    def submit_adjustment(self, product_combo, action, quantity_spin, reference_input, notes_input):
        product_id = product_combo.currentData()
        if product_id is None:
            self.notify_warning("Please select a product.")
            return

        quantity = quantity_spin.value()
        reference = reference_input.text().strip()
        notes = notes_input.toPlainText().strip()

        if quantity <= 0:
            self.notify_warning("Quantity must be greater than zero.")
            return
        if not notes:
            self.notify_warning("Please provide a reason for this stock movement.")
            return

        product_name = self.product_lookup.get(str(product_id), {}).get("name", "this product")
        confirmation = Notification.question(
            self,
            "Confirm Stock Movement",
            f"Record this {action.lower()} movement for {product_name}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            result = self.api_post(
                f"products/{product_id}/adjust_stock/",
                {"action": action, "quantity": str(quantity), "reference": reference, "notes": notes},
            )
            self.notify_success(result.get("message", "Stock movement recorded successfully."))
            reference_input.clear()
            notes_input.clear()
            quantity_spin.setValue(1)
            self.load_inventory()
        except requests.exceptions.HTTPError as error:
            self.notify_error("Unable to record stock movement: " + self.get_error_message(error))
        except requests.exceptions.RequestException as error:
            self.notify_error(f"Unable to connect to the inventory API: {error}")