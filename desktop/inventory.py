from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from api_client import APIError, api_client
from notifications import Notification


class InventoryPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.products = []
        self.product_lookup = {}
        self._pending_refresh_calls = 0
        self._batch_error_shown = False
        self._submitting = False

        self.setObjectName("pageRoot")
        self.init_ui()
        self.load_inventory()

    def notify_error(self, message):
        Notification.error(self, "Inventory", str(message))

    def notify_success(self, message):
        Notification.success(self, str(message), title="Inventory")

    def notify_warning(self, message):
        Notification.warning(self, "Inventory", str(message))

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(14)

        action_bar = QHBoxLayout()
        hint = QLabel("Monitor live stock levels, adjustments, damages, and movement history.")
        hint.setObjectName("muted")

        self.refresh_button = QPushButton("Refresh Inventory")
        self.refresh_button.setObjectName("primaryButton")
        self.refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_button.clicked.connect(self.load_inventory)

        action_bar.addWidget(hint)
        action_bar.addStretch()
        action_bar.addWidget(self.refresh_button)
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
        self.stock_search.returnPressed.connect(lambda: self.load_stock(is_batch=False))

        self.stock_search_button = QPushButton("Search")
        self.stock_search_button.setObjectName("primaryButton")
        self.stock_search_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stock_search_button.clicked.connect(lambda: self.load_stock(is_batch=False))

        search_layout.addWidget(self.stock_search)
        search_layout.addWidget(self.stock_search_button)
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

        self.adjust_button = QPushButton("Save Stock Adjustment")
        self.adjust_button.setObjectName("primaryButton")
        self.adjust_button.setMinimumHeight(42)
        self.adjust_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.adjust_button.clicked.connect(
            lambda: self.submit_adjustment(
                self.adjust_product,
                self.adjust_action.currentData(),
                self.adjust_quantity,
                self.adjust_reference,
                self.adjust_notes,
                self.adjust_button,
            )
        )
        layout.addWidget(self.adjust_button)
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

        self.damage_button = QPushButton("Record Damaged Stock")
        self.damage_button.setObjectName("dangerButton")
        self.damage_button.setMinimumHeight(42)
        self.damage_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.damage_button.clicked.connect(
            lambda: self.submit_adjustment(
                self.damage_product,
                "DAMAGE",
                self.damage_quantity,
                self.damage_reference,
                self.damage_notes,
                self.damage_button,
            )
        )
        layout.addWidget(self.damage_button)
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

        self.return_button = QPushButton("Record Stock Return")
        self.return_button.setObjectName("primaryButton")
        self.return_button.setMinimumHeight(42)
        self.return_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.return_button.clicked.connect(
            lambda: self.submit_adjustment(
                self.return_product,
                "RETURN",
                self.return_quantity,
                self.return_reference,
                self.return_notes,
                self.return_button,
            )
        )
        layout.addWidget(self.return_button)
        layout.addStretch()
        return widget

    def create_movements_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        search_layout = QHBoxLayout()
        self.movement_search = QLineEdit()
        self.movement_search.setPlaceholderText("Search product, reference or notes...")
        self.movement_search.returnPressed.connect(lambda: self.load_movements(is_batch=False))

        self.movement_search_button = QPushButton("Search")
        self.movement_search_button.setObjectName("primaryButton")
        self.movement_search_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.movement_search_button.clicked.connect(lambda: self.load_movements(is_batch=False))

        search_layout.addWidget(self.movement_search)
        search_layout.addWidget(self.movement_search_button)
        layout.addLayout(search_layout)

        self.movements_table = self.create_table([
            "Date", "Product", "Barcode", "Movement Type",
            "Quantity", "Reference", "Notes",
        ])
        layout.addWidget(self.movements_table)
        return widget

    def _begin_refresh_task(self):
        self._pending_refresh_calls += 1
        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("Loading...")

    def _end_refresh_task(self):
        self._pending_refresh_calls = max(0, self._pending_refresh_calls - 1)
        if self._pending_refresh_calls == 0:
            self.refresh_button.setEnabled(True)
            self.refresh_button.setText("Refresh Inventory")

    def _handle_load_error(self, prefix, err: APIError, is_batch=False):
        if err.kind == "auth":
            return
        if is_batch:
            if self._batch_error_shown:
                return
            self._batch_error_shown = True
        self.notify_error(f"{prefix}: {err.message}")

    def load_inventory(self):
        self._batch_error_shown = False
        self.load_summary(is_batch=True)
        self.load_stock(is_batch=True)
        self.load_low_stock(is_batch=True)
        self.load_movements(is_batch=True)
        self.load_product_choices(is_batch=True)

    def load_summary(self, is_batch=False):
        if is_batch:
            self._begin_refresh_task()

        api_client.get(
            "/api/inventory/products/summary/",
            timeout=15,
            owner=self,
            on_success=self._on_summary_loaded,
            on_error=lambda err: self._handle_load_error(
                "Unable to load inventory summary", err, is_batch=is_batch
            ),
            on_finished=self._end_refresh_task if is_batch else None,
        )

    def _on_summary_loaded(self, data):
        if not isinstance(data, dict):
            return
        try:
            self.total_products_value.setText(str(data.get("total_products", 0)))
            self.low_stock_value.setText(str(data.get("low_stock", 0)))
            self.out_of_stock_value.setText(str(data.get("out_of_stock", 0)))
            valuation = Decimal(str(data.get("stock_valuation", 0)))
            self.stock_valuation_value.setText(f"KSh {valuation:,.2f}")
        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid inventory summary response: {error}")

    def load_stock(self, is_batch=False):
        if is_batch:
            self._begin_refresh_task()
        else:
            self.stock_search_button.setEnabled(False)

        search = self.stock_search.text().strip()
        api_client.get(
            "/api/inventory/products/",
            params={"q": search} if search else None,
            timeout=15,
            owner=self,
            on_success=self._on_stock_loaded,
            on_error=lambda err: self._handle_load_error(
                "Unable to load stock levels", err, is_batch=is_batch
            ),
            on_finished=(
                self._end_refresh_task
                if is_batch
                else lambda: self.stock_search_button.setEnabled(True)
            ),
        )

    def _on_stock_loaded(self, data):
        if isinstance(data, dict):
            data = data.get("results", [])
        self.products = data if isinstance(data, list) else []

        try:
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
        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid stock data: {error}")

    def load_low_stock(self, is_batch=False):
        if is_batch:
            self._begin_refresh_task()

        api_client.get(
            "/api/inventory/products/low_stock/",
            timeout=15,
            owner=self,
            on_success=self._on_low_stock_loaded,
            on_error=lambda err: self._handle_load_error(
                "Unable to load low-stock products", err, is_batch=is_batch
            ),
            on_finished=self._end_refresh_task if is_batch else None,
        )

    def _on_low_stock_loaded(self, data):
        if isinstance(data, dict):
            data = data.get("results", [])
        items = data if isinstance(data, list) else []

        try:
            rows = [
                [
                    p.get("id", ""),
                    p.get("name", ""),
                    p.get("barcode") or "-",
                    p.get("category_name", "-"),
                    f"{Decimal(str(p.get('current_stock', 0))):,.3f}",
                    f"{Decimal(str(p.get('reorder_level', 0))):,.3f}",
                    p.get("unit", "pcs"),
                ]
                for p in items
            ]
            self.set_table_data(self.low_stock_table, rows)
        except (ValueError, TypeError, InvalidOperation) as error:
            self.notify_error(f"Invalid low-stock data: {error}")

    def load_movements(self, is_batch=False):
        if is_batch:
            self._begin_refresh_task()
        else:
            self.movement_search_button.setEnabled(False)

        search = self.movement_search.text().strip()
        api_client.get(
            "/api/inventory/movements/",
            params={"q": search} if search else None,
            timeout=15,
            owner=self,
            on_success=self._on_movements_loaded,
            on_error=lambda err: self._handle_load_error(
                "Unable to load movement history", err, is_batch=is_batch
            ),
            on_finished=(
                self._end_refresh_task
                if is_batch
                else lambda: self.movement_search_button.setEnabled(True)
            ),
        )

    def _on_movements_loaded(self, data):
        if isinstance(data, dict):
            data = data.get("results", [])
        items = data if isinstance(data, list) else []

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
            for m in items
        ]
        self.set_table_data(self.movements_table, rows)

    def load_product_choices(self, is_batch=False):
        if is_batch:
            self._begin_refresh_task()

        api_client.get(
            "/api/inventory/products/",
            params={"active": "true"},
            timeout=15,
            owner=self,
            on_success=self._on_product_choices_loaded,
            on_error=lambda err: self._handle_load_error(
                "Unable to load product choices", err, is_batch=is_batch
            ),
            on_finished=self._end_refresh_task if is_batch else None,
        )

    def _on_product_choices_loaded(self, data):
        if isinstance(data, dict):
            data = data.get("results", [])
        active_products = data if isinstance(data, list) else []
        self.product_lookup = {str(p["id"]): p for p in active_products}

        for combo in (self.adjust_product, self.damage_product, self.return_product):
            previous_id = combo.currentData()
            combo.clear()
            for p in active_products:
                label = f'{p["name"]} ({p.get("current_stock", 0)} {p.get("unit", "pcs")})'
                combo.addItem(label, p["id"])
            if previous_id is not None:
                index = combo.findData(previous_id)
                if index >= 0:
                    combo.setCurrentIndex(index)

    def submit_adjustment(
        self,
        product_combo,
        action,
        quantity_spin,
        reference_input,
        notes_input,
        submit_button,
    ):
        if self._submitting:
            return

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

        original_text = submit_button.text()
        self._submitting = True
        submit_button.setEnabled(False)
        submit_button.setText("Saving...")

        def on_success(result):
            message = (
                result.get("message")
                if isinstance(result, dict) and result.get("message")
                else "Stock movement recorded successfully."
            )
            self.notify_success(message)
            reference_input.clear()
            notes_input.clear()
            quantity_spin.setValue(1)
            self.load_inventory()

        def on_error(err: APIError):
            if err.kind != "auth":
                self.notify_error(f"Unable to record stock movement: {err.message}")

        def on_finished():
            self._submitting = False
            submit_button.setEnabled(True)
            submit_button.setText(original_text)

        api_client.post(
            f"/api/inventory/products/{product_id}/adjust_stock/",
            json={
                "action": action,
                "quantity": str(quantity),
                "reference": reference,
                "notes": notes,
            },
            timeout=15,
            owner=self,
            on_success=on_success,
            on_error=on_error,
            on_finished=on_finished,
        )