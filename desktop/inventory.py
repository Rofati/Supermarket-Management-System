
import requests

from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QFrame,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLineEdit,
    QComboBox,
    QDoubleSpinBox,
    QTextEdit,
    QFormLayout,
    QMessageBox,
)

from notifications import Notification


BASE_URL = "http://127.0.0.1:8000/api/inventory/"


DARK_STYLE = """
QWidget {
    background-color: #111827;
    color: #E5E7EB;
    font-family: Segoe UI;
    font-size: 13px;
}

QLabel {
    color: #E5E7EB;
}

QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit {
    background-color: #1F2937;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 8px;
    color: white;
    min-height: 20px;
}

QComboBox QAbstractItemView {
    background-color: #1F2937;
    color: white;
    selection-background-color: #374151;
}

QPushButton {
    background-color: #DC2626;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 9px 16px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #B91C1C;
}

QPushButton:disabled {
    background-color: #4B5563;
    color: #9CA3AF;
}

QTabWidget::pane {
    border: 1px solid #374151;
    border-radius: 6px;
    background-color: #111827;
}

QTabBar::tab {
    background-color: #1F2937;
    color: #D1D5DB;
    padding: 10px 18px;
    margin-right: 3px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
}

QTabBar::tab:selected {
    background-color: #DC2626;
    color: white;
}

QTableWidget {
    background-color: #1F2937;
    alternate-background-color: #273449;
    color: #E5E7EB;
    gridline-color: #374151;
    border: 1px solid #374151;
    border-radius: 6px;
    selection-background-color: #374151;
    selection-color: white;
}

QHeaderView::section {
    background-color: #374151;
    color: white;
    padding: 9px;
    border: none;
    font-weight: 600;
}

QTextEdit {
    min-height: 70px;
}
"""


class InventoryPage(QWidget):

    def __init__(self, token, username="User", parent=None):
        super().__init__(parent)

        self.username = username

        # Django REST Framework uses Token authentication.
        # The login endpoint returns the raw token key.
        self.token = str(token).strip()

        if self.token.startswith("Token "):
            self.token = self.token[6:].strip()

        self.headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json",
        }

        self.products = []
        self.product_lookup = {}

        self.setStyleSheet(DARK_STYLE)

        self.init_ui()
        self.load_inventory()

    # ---------------------------------------------------------
    # NOTIFICATIONS
    # ---------------------------------------------------------

    def notify_error(self, message):
        Notification.error(self, "Inventory", str(message))

    def notify_success(self, message):
        Notification.success(self, "Inventory", str(message))

    def notify_warning(self, message):
        Notification.warning(self, "Inventory", str(message))

    # ---------------------------------------------------------
    # API HELPERS
    # ---------------------------------------------------------

    def api_get(self, endpoint, params=None):
        response = requests.get(
            BASE_URL + endpoint,
            headers=self.headers,
            params=params,
            timeout=15,
        )

        response.raise_for_status()
        return response.json()

    def api_post(self, endpoint, payload):
        response = requests.post(
            BASE_URL + endpoint,
            headers=self.headers,
            json=payload,
            timeout=15,
        )

        response.raise_for_status()

        if response.content:
            return response.json()

        return {}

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

                    return "; ".join(
                        f"{key}: {value}"
                        for key, value in data.items()
                    )

                return str(data)

            except ValueError:
                return response.text or str(error)

        return str(error)

    # ---------------------------------------------------------
    # MAIN UI
    # ---------------------------------------------------------

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(16)

        # Header
        header_layout = QHBoxLayout()

        title = QLabel("Inventory Management")
        title.setStyleSheet(
            "font-size: 23px; font-weight: 700; color: white;"
        )

        subtitle = QLabel("Monitor stock levels and stock movements")
        subtitle.setStyleSheet("color: #9CA3AF;")

        title_layout = QVBoxLayout()
        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)

        refresh_button = QPushButton("Refresh Inventory")
        refresh_button.clicked.connect(self.load_inventory)

        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        header_layout.addWidget(refresh_button)

        main_layout.addLayout(header_layout)

        # Summary cards
        summary_layout = QGridLayout()
        summary_layout.setSpacing(12)

        self.total_products_value = self.create_summary_card(
            summary_layout, 0, 0, "Total Products", "0"
        )

        self.low_stock_value = self.create_summary_card(
            summary_layout, 0, 1, "Low Stock", "0"
        )

        self.out_of_stock_value = self.create_summary_card(
            summary_layout, 0, 2, "Out of Stock", "0"
        )

        self.stock_valuation_value = self.create_summary_card(
            summary_layout, 0, 3, "Stock Valuation", "KES 0.00"
        )

        main_layout.addLayout(summary_layout)

        # Tabs
        self.tabs = QTabWidget()

        stock_tab = self.create_stock_tab()
        low_stock_tab = self.create_low_stock_tab()
        adjustment_tab = self.create_adjustment_tab()
        damage_tab = self.create_damage_tab()
        returns_tab = self.create_returns_tab()
        movements_tab = self.create_movements_tab()

        self.tabs.addTab(stock_tab, "Stock Levels")
        self.tabs.addTab(low_stock_tab, "Low Stock")
        self.tabs.addTab(adjustment_tab, "Stock Adjustment")
        self.tabs.addTab(damage_tab, "Damaged Stock")
        self.tabs.addTab(returns_tab, "Stock Returns")
        self.tabs.addTab(movements_tab, "Movement History")

        main_layout.addWidget(self.tabs)

    # ---------------------------------------------------------
    # SUMMARY CARDS
    # ---------------------------------------------------------

    def create_summary_card(self, layout, row, column, heading, value):
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background-color: #1F2937;
                border: 1px solid #374151;
                border-radius: 8px;
            }
        """)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(15, 12, 15, 12)

        heading_label = QLabel(heading)
        heading_label.setStyleSheet(
            "color: #9CA3AF; font-size: 12px; border: none;"
        )

        value_label = QLabel(value)
        value_label.setStyleSheet(
            "font-size: 21px; font-weight: 700; "
            "color: white; border: none;"
        )

        card_layout.addWidget(heading_label)
        card_layout.addWidget(value_label)

        layout.addWidget(card, row, column)

        return value_label

    # ---------------------------------------------------------
    # TABLE HELPER
    # ---------------------------------------------------------

    def create_table(self, headers):
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)

        table.setAlternatingRowColors(True)
        table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )
        table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )

        table.verticalHeader().setVisible(False)

        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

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
                    Qt.AlignmentFlag.AlignVCenter
                    | Qt.AlignmentFlag.AlignLeft
                )
                table.setItem(row, column, item)

        table.setSortingEnabled(True)

    # ---------------------------------------------------------
    # STOCK LEVELS TAB
    # ---------------------------------------------------------

    def create_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        search_layout = QHBoxLayout()

        self.stock_search = QLineEdit()
        self.stock_search.setPlaceholderText(
            "Search product name, barcode or category..."
        )

        search_button = QPushButton("Search")
        search_button.clicked.connect(self.load_stock)

        self.stock_search.returnPressed.connect(self.load_stock)

        search_layout.addWidget(self.stock_search)
        search_layout.addWidget(search_button)

        layout.addLayout(search_layout)

        self.stock_table = self.create_table([
            "ID",
            "Product",
            "Barcode",
            "Category",
            "Current Stock",
            "Reorder Level",
            "Unit",
            "Status",
        ])

        layout.addWidget(self.stock_table)

        return widget

    # ---------------------------------------------------------
    # LOW STOCK TAB
    # ---------------------------------------------------------

    def create_low_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        description = QLabel(
            "Products that have fallen below their reorder level."
        )
        description.setStyleSheet("color: #9CA3AF;")

        layout.addWidget(description)

        self.low_stock_table = self.create_table([
            "ID",
            "Product",
            "Barcode",
            "Category",
            "Current Stock",
            "Reorder Level",
            "Unit",
        ])

        layout.addWidget(self.low_stock_table)

        return widget

    # ---------------------------------------------------------
    # STOCK ADJUSTMENT TAB
    # ---------------------------------------------------------

    def create_adjustment_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        form = QFormLayout()

        self.adjust_product = QComboBox()

        self.adjust_action = QComboBox()
        self.adjust_action.addItem("Increase Stock", "INCREASE")
        self.adjust_action.addItem("Decrease Stock", "DECREASE")

        self.adjust_quantity = QDoubleSpinBox()
        self.adjust_quantity.setRange(0.001, 999999999)
        self.adjust_quantity.setDecimals(3)
        self.adjust_quantity.setValue(1)

        self.adjust_reference = QLineEdit()
        self.adjust_reference.setPlaceholderText(
            "Optional reference number"
        )

        self.adjust_notes = QTextEdit()
        self.adjust_notes.setPlaceholderText(
            "Enter the reason for this stock adjustment..."
        )

        form.addRow("Select Product:", self.adjust_product)
        form.addRow("Adjustment Type:", self.adjust_action)
        form.addRow("Quantity:", self.adjust_quantity)
        form.addRow("Reference:", self.adjust_reference)
        form.addRow("Reason:", self.adjust_notes)

        layout.addLayout(form)

        button = QPushButton("Save Stock Adjustment")
        button.clicked.connect(
            lambda: self.submit_stock_action(
                self.adjust_product,
                self.adjust_action,
                self.adjust_quantity,
                self.adjust_reference,
                self.adjust_notes,
            )
        )

        layout.addWidget(button)
        layout.addStretch()

        return widget

    # ---------------------------------------------------------
    # DAMAGED STOCK TAB
    # ---------------------------------------------------------

    def create_damage_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        form = QFormLayout()

        self.damage_product = QComboBox()

        self.damage_quantity = QDoubleSpinBox()
        self.damage_quantity.setRange(0.001, 999999999)
        self.damage_quantity.setDecimals(3)
        self.damage_quantity.setValue(1)

        self.damage_reference = QLineEdit()
        self.damage_reference.setPlaceholderText(
            "Optional damage reference"
        )

        self.damage_notes = QTextEdit()
        self.damage_notes.setPlaceholderText(
            "Describe the damaged goods..."
        )

        form.addRow("Select Product:", self.damage_product)
        form.addRow("Quantity:", self.damage_quantity)
        form.addRow("Reference:", self.damage_reference)
        form.addRow("Reason:", self.damage_notes)

        layout.addLayout(form)

        button = QPushButton("Record Damaged Stock")
        button.clicked.connect(
            lambda: self.submit_fixed_action(
                self.damage_product,
                "DAMAGE",
                self.damage_quantity,
                self.damage_reference,
                self.damage_notes,
            )
        )

        layout.addWidget(button)
        layout.addStretch()

        return widget

    # ---------------------------------------------------------
    # STOCK RETURNS TAB
    # ---------------------------------------------------------

    def create_returns_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        form = QFormLayout()

        self.return_product = QComboBox()

        self.return_quantity = QDoubleSpinBox()
        self.return_quantity.setRange(0.001, 999999999)
        self.return_quantity.setDecimals(3)
        self.return_quantity.setValue(1)

        self.return_reference = QLineEdit()
        self.return_reference.setPlaceholderText(
            "Original sale or return reference"
        )

        self.return_notes = QTextEdit()
        self.return_notes.setPlaceholderText(
            "Enter the reason for the stock return..."
        )

        form.addRow("Select Product:", self.return_product)
        form.addRow("Quantity:", self.return_quantity)
        form.addRow("Reference:", self.return_reference)
        form.addRow("Reason:", self.return_notes)

        layout.addLayout(form)

        button = QPushButton("Record Stock Return")
        button.clicked.connect(
            lambda: self.submit_fixed_action(
                self.return_product,
                "RETURN",
                self.return_quantity,
                self.return_reference,
                self.return_notes,
            )
        )

        layout.addWidget(button)
        layout.addStretch()

        return widget

    # ---------------------------------------------------------
    # MOVEMENT HISTORY TAB
    # ---------------------------------------------------------

    def create_movements_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        search_layout = QHBoxLayout()

        self.movement_search = QLineEdit()
        self.movement_search.setPlaceholderText(
            "Search product, reference or notes..."
        )

        search_button = QPushButton("Search")
        search_button.clicked.connect(self.load_movements)

        self.movement_search.returnPressed.connect(
            self.load_movements
        )

        search_layout.addWidget(self.movement_search)
        search_layout.addWidget(search_button)

        layout.addLayout(search_layout)

        self.movements_table = self.create_table([
            "Date",
            "Product",
            "Barcode",
            "Movement Type",
            "Quantity",
            "Reference",
            "Notes",
        ])

        layout.addWidget(self.movements_table)

        return widget

    # ---------------------------------------------------------
    # LOAD INVENTORY
    # ---------------------------------------------------------

    def load_inventory(self):
        self.load_summary()
        self.load_stock()
        self.load_low_stock()
        self.load_movements()
        self.load_product_choices()

    def load_summary(self):
        try:
            data = self.api_get("products/summary/")

            self.total_products_value.setText(
                str(data.get("total_products", 0))
            )

            self.low_stock_value.setText(
                str(data.get("low_stock", 0))
            )

            self.out_of_stock_value.setText(
                str(data.get("out_of_stock", 0))
            )

            valuation = Decimal(
                str(data.get("stock_valuation", 0))
            )

            self.stock_valuation_value.setText(
                f"KES {valuation:,.2f}"
            )

        except requests.exceptions.HTTPError as error:
            self.notify_error(
                "Unable to load inventory summary: "
                + self.get_error_message(error)
            )

        except requests.exceptions.RequestException as error:
            self.notify_error(
                f"Unable to connect to the inventory API: {error}"
            )

        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(
                f"Invalid inventory summary response: {error}"
            )

    # ---------------------------------------------------------
    # LOAD STOCK
    # ---------------------------------------------------------

    def load_stock(self):
        try:
            search = self.stock_search.text().strip()

            data = self.api_get(
                "products/",
                params={"q": search} if search else None,
            )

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
                    status_text = status_item.text()

                    if status_text == "OUT OF STOCK":
                        status_item.setForeground(QColor("#F87171"))
                    elif status_text == "LOW STOCK":
                        status_item.setForeground(QColor("#FBBF24"))
                    else:
                        status_item.setForeground(QColor("#34D399"))

        except requests.exceptions.RequestException as error:
            self.notify_error(
                "Unable to load stock levels: "
                + self.get_error_message(error)
            )

        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid stock data: {error}")

    # ---------------------------------------------------------
    # LOAD LOW STOCK
    # ---------------------------------------------------------

    def load_low_stock(self):
        try:
            data = self.api_get("products/low_stock/")

            if isinstance(data, dict):
                data = data.get("results", [])

            rows = []

            for product in data:
                stock = Decimal(str(product.get("current_stock", 0)))
                reorder = Decimal(str(product.get("reorder_level", 0)))

                rows.append([
                    product.get("id", ""),
                    product.get("name", ""),
                    product.get("barcode") or "-",
                    product.get("category_name", "-"),
                    f"{stock:,.3f}",
                    f"{reorder:,.3f}",
                    product.get("unit", "pcs"),
                ])

            self.set_table_data(self.low_stock_table, rows)

        except requests.exceptions.RequestException as error:
            self.notify_error(
                "Unable to load low-stock products: "
                + self.get_error_message(error)
            )

        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid low-stock data: {error}")

    # ---------------------------------------------------------
    # LOAD MOVEMENT HISTORY
    # ---------------------------------------------------------

    def load_movements(self):
        try:
            search = self.movement_search.text().strip()

            data = self.api_get(
                "movements/",
                params={"q": search} if search else None,
            )

            if isinstance(data, dict):
                data = data.get("results", [])

            rows = []

            for movement in data:
                created_at = movement.get("created_at", "")
                quantity = movement.get("quantity", 0)

                rows.append([
                    str(created_at).replace("T", " ")[:19],
                    movement.get("product_name", "-"),
                    movement.get("product_barcode") or "-",
                    movement.get("movement_type", ""),
                    quantity,
                    movement.get("reference") or "-",
                    movement.get("notes") or "-",
                ])

            self.set_table_data(self.movements_table, rows)

        except requests.exceptions.RequestException as error:
            self.notify_error(
                "Unable to load movement history: "
                + self.get_error_message(error)
            )

    # ---------------------------------------------------------
    # PRODUCT CHOICES
    # ---------------------------------------------------------

    def load_product_choices(self):
        try:
            data = self.api_get(
                "products/",
                params={"active": "true"},
            )

            if isinstance(data, dict):
                data = data.get("results", [])

            self.products = data or []

            self.product_lookup = {
                str(product["id"]): product
                for product in self.products
            }

            combos = [
                self.adjust_product,
                self.damage_product,
                self.return_product,
            ]

            for combo in combos:
                combo.clear()

                for product in self.products:
                    label = (
                        f'{product["name"]} '
                        f'({product.get("current_stock", 0)} '
                        f'{product.get("unit", "pcs")})'
                    )

                    combo.addItem(
                        label,
                        product["id"],
                    )

        except requests.exceptions.RequestException as error:
            self.notify_error(
                "Unable to load product choices: "
                + self.get_error_message(error)
            )

    # ---------------------------------------------------------
    # STOCK ACTIONS
    # ---------------------------------------------------------

    def submit_stock_action(
        self,
        product_combo,
        action_combo,
        quantity_spin,
        reference_input,
        notes_input,
    ):
        action = action_combo.currentData()

        self.submit_adjustment(
            product_combo,
            action,
            quantity_spin,
            reference_input,
            notes_input,
        )

    def submit_fixed_action(
        self,
        product_combo,
        action,
        quantity_spin,
        reference_input,
        notes_input,
    ):
        self.submit_adjustment(
            product_combo,
            action,
            quantity_spin,
            reference_input,
            notes_input,
        )

    def submit_adjustment(
        self,
        product_combo,
        action,
        quantity_spin,
        reference_input,
        notes_input,
    ):
        product_id = product_combo.currentData()

        if product_id is None:
            self.notify_warning("Please select a product.")
            return

        quantity = quantity_spin.value()
        reference = reference_input.text().strip()
        notes = notes_input.toPlainText().strip()

        if quantity <= 0:
            self.notify_warning(
                "Quantity must be greater than zero."
            )
            return

        if not notes:
            self.notify_warning(
                "Please provide a reason for this stock movement."
            )
            return

        product = self.product_lookup.get(str(product_id), {})
        product_name = product.get("name", "this product")

        confirmation = QMessageBox.question(
            self,
            "Confirm Stock Movement",
            (
                f"Are you sure you want to record this "
                f"{action.lower()} movement for {product_name}?"
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        payload = {
            "action": action,
            "quantity": str(quantity),
            "reference": reference,
            "notes": notes,
        }

        try:
            result = self.api_post(
                f"products/{product_id}/adjust_stock/",
                payload,
            )

            self.notify_success(
                result.get(
                    "message",
                    "Stock movement recorded successfully.",
                )
            )

            reference_input.clear()
            notes_input.clear()
            quantity_spin.setValue(1)

            self.load_inventory()

        except requests.exceptions.HTTPError as error:
            self.notify_error(
                "Unable to record stock movement: "
                + self.get_error_message(error)
            )

        except requests.exceptions.RequestException as error:
            self.notify_error(
                f"Unable to connect to the inventory API: {error}"
            )
