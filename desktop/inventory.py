from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import BatchTracker, BusyLock, RequestGuard, handle_api_error
from formatters import (
    extract_results,
    format_ksh,
    format_qty,
    format_timestamp,
    stock_status,
)
from notifications import Notification
from ui_widgets import (
    DebouncedSearchBar,
    create_stat_card,
    create_table,
    make_table_item,
    populate_combo,
    set_table_rows,
)


LEFT_ALIGN = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft


class InventoryPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.products = []
        self.product_lookup = {}
        self._product_combos = []
        self._stock_guard = RequestGuard()
        self._movements_guard = RequestGuard()
        self._submit_lock = BusyLock()

        self.setObjectName("pageRoot")
        self.init_ui()
        self._batch = BatchTracker(
            button=self.refresh_button,
            idle_text="Refresh Inventory",
            busy_text="Loading...",
        )
        self.load_inventory()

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

        cards = [
            ("total_products_value", "TOTAL PRODUCTS", "0"),
            ("low_stock_value", "LOW STOCK", "0"),
            ("out_of_stock_value", "OUT OF STOCK", "0"),
            ("stock_valuation_value", "STOCK VALUATION", "KSh 0.00"),
        ]
        for col, (attr, heading, initial) in enumerate(cards):
            card, value_label = create_stat_card(heading, initial)
            setattr(self, attr, value_label)
            summary_layout.addWidget(card, 0, col)

        main_layout.addLayout(summary_layout)

        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_stock_tab(), "Stock Levels")
        self.tabs.addTab(self.create_low_stock_tab(), "Low Stock")
        self.tabs.addTab(
            self._create_movement_tab(
                action_mode="ADJUST",
                button_text="Save Stock Adjustment",
                button_style="primaryButton",
                ref_placeholder="Optional reference number",
                notes_placeholder="Enter the reason for this stock adjustment...",
                action_choices=[
                    ("Increase Stock", "INCREASE"),
                    ("Decrease Stock", "DECREASE"),
                ],
            ),
            "Stock Adjustment",
        )
        self.tabs.addTab(
            self._create_movement_tab(
                action_mode="DAMAGE",
                button_text="Record Damaged Stock",
                button_style="dangerButton",
                ref_placeholder="Optional damage reference",
                notes_placeholder="Describe the damaged goods...",
            ),
            "Damaged Stock",
        )
        self.tabs.addTab(
            self._create_movement_tab(
                action_mode="RETURN",
                button_text="Record Stock Return",
                button_style="primaryButton",
                ref_placeholder="Original sale or return reference",
                notes_placeholder="Enter the reason for the stock return...",
            ),
            "Stock Returns",
        )
        self.tabs.addTab(self.create_movements_tab(), "Movement History")

        main_layout.addWidget(self.tabs, 1)

    def _create_search_row(self, placeholder, on_search):
        search_layout = QHBoxLayout()

        search_input = DebouncedSearchBar(placeholder=placeholder, delay_ms=300)
        search_input.search_triggered.connect(lambda _q: on_search())

        search_button = QPushButton("Search")
        search_button.setObjectName("primaryButton")
        search_button.setCursor(Qt.CursorShape.PointingHandCursor)
        search_button.clicked.connect(search_input.trigger_now)

        search_layout.addWidget(search_input)
        search_layout.addWidget(search_button)
        return search_layout, search_input, search_button

    def create_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        search_layout, self.stock_search, self.stock_search_button = self._create_search_row(
            "Search product name, barcode or category...",
            lambda: self.load_stock(is_batch=False),
        )
        layout.addLayout(search_layout)

        self.stock_table = create_table(
            [
                "ID", "Product", "Barcode", "Category",
                "Current Stock", "Reorder Level", "Unit", "Status",
            ],
            sortable=True,
        )
        layout.addWidget(self.stock_table)
        return widget

    def create_low_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        description = QLabel("Products that have fallen below their reorder level.")
        description.setObjectName("muted")
        layout.addWidget(description)

        self.low_stock_table = create_table(
            [
                "ID", "Product", "Barcode", "Category",
                "Current Stock", "Reorder Level", "Unit",
            ],
            sortable=True,
        )
        layout.addWidget(self.low_stock_table)
        return widget

    def _create_movement_tab(
        self,
        action_mode,
        button_text,
        button_style,
        ref_placeholder,
        notes_placeholder,
        action_choices=None,
    ):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(12)

        product_combo = QComboBox()
        self._product_combos.append(product_combo)

        action_combo = None
        if action_choices:
            action_combo = QComboBox()
            for label, value in action_choices:
                action_combo.addItem(label, value)

        quantity_spin = QDoubleSpinBox()
        quantity_spin.setRange(0.001, 999999999)
        quantity_spin.setDecimals(3)
        quantity_spin.setValue(1)

        reference_input = QLineEdit()
        reference_input.setPlaceholderText(ref_placeholder)

        notes_input = QTextEdit()
        notes_input.setMaximumHeight(110)
        notes_input.setPlaceholderText(notes_placeholder)

        form.addRow("Select Product:", product_combo)
        if action_combo is not None:
            form.addRow("Adjustment Type:", action_combo)
        form.addRow("Quantity:", quantity_spin)
        form.addRow("Reference:", reference_input)
        form.addRow("Reason:", notes_input)
        layout.addLayout(form)

        submit_button = QPushButton(button_text)
        submit_button.setObjectName(button_style)
        submit_button.setMinimumHeight(42)
        submit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        submit_button.clicked.connect(
            lambda: self.submit_adjustment(
                product_combo,
                action_combo.currentData() if action_combo is not None else action_mode,
                quantity_spin,
                reference_input,
                notes_input,
                submit_button,
            )
        )
        layout.addWidget(submit_button)
        layout.addStretch()
        return widget

    def create_movements_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        search_layout, self.movement_search, self.movement_search_button = self._create_search_row(
            "Search product, reference or notes...",
            lambda: self.load_movements(is_batch=False),
        )
        layout.addLayout(search_layout)

        self.movements_table = create_table(
            [
                "Date", "Product", "Barcode", "Movement Type",
                "Quantity", "Reference", "Notes",
            ],
            sortable=True,
        )
        layout.addWidget(self.movements_table)
        return widget

    def load_inventory(self):
        self._batch.reset()
        self.load_summary(is_batch=True)
        self.load_stock(is_batch=True)
        self.load_low_stock(is_batch=True)
        self.load_movements(is_batch=True)
        self.load_product_choices(is_batch=True)

    def load_summary(self, is_batch=False):
        if is_batch:
            self._batch.begin()

        api_client.get(
            endpoints.PRODUCTS_SUMMARY,
            timeout=15,
            owner=self,
            on_success=self._on_summary_loaded,
            on_error=lambda err: self._batch.handle_error(
                self,
                "Inventory",
                err,
                prefix="Unable to load inventory summary",
                is_batch=is_batch,
            ),
            on_finished=self._batch.end if is_batch else None,
        )

    def _on_summary_loaded(self, data):
        if not isinstance(data, dict):
            return
        self.total_products_value.setText(str(data.get("total_products", 0)))
        self.low_stock_value.setText(str(data.get("low_stock", 0)))
        self.out_of_stock_value.setText(str(data.get("out_of_stock", 0)))
        self.stock_valuation_value.setText(format_ksh(data.get("stock_valuation", 0)))

    def load_stock(self, is_batch=False):
        generation = self._stock_guard.next()
        if is_batch:
            self._batch.begin()
        else:
            self.stock_search_button.setEnabled(False)

        search = self.stock_search.text().strip()

        def on_finished():
            if is_batch:
                self._batch.end()
            elif self._stock_guard.is_current(generation):
                self.stock_search_button.setEnabled(True)

        api_client.get(
            endpoints.PRODUCTS,
            params={"q": search} if search else None,
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_stock_loaded(generation, data),
            on_error=lambda err: self._on_guarded_error(
                self._stock_guard,
                generation,
                "Unable to load stock levels",
                err,
                is_batch=is_batch,
            ),
            on_finished=on_finished,
        )

    def _on_stock_loaded(self, generation, data):
        if not self._stock_guard.is_current(generation):
            return

        self.products = extract_results(data)
        rows = []
        for product in self.products:
            status_text, status_color = stock_status(
                product.get("current_stock", 0),
                product.get("reorder_level", 0),
            )
            rows.append([
                product.get("id", ""),
                product.get("name", ""),
                product.get("barcode") or "-",
                product.get("category_name", "-"),
                format_qty(product.get("current_stock", 0)),
                format_qty(product.get("reorder_level", 0)),
                product.get("unit", "pcs"),
                make_table_item(status_text, align=LEFT_ALIGN, color=status_color),
            ])

        set_table_rows(
            self.stock_table,
            rows,
            alignments=[LEFT_ALIGN] * 8,
            row_data=self.products,
        )

    def load_low_stock(self, is_batch=False):
        if is_batch:
            self._batch.begin()

        api_client.get(
            endpoints.PRODUCTS_LOW_STOCK,
            timeout=15,
            owner=self,
            on_success=self._on_low_stock_loaded,
            on_error=lambda err: self._batch.handle_error(
                self,
                "Inventory",
                err,
                prefix="Unable to load low-stock products",
                is_batch=is_batch,
            ),
            on_finished=self._batch.end if is_batch else None,
        )

    def _on_low_stock_loaded(self, data):
        items = extract_results(data)
        rows = [
            [
                product.get("id", ""),
                product.get("name", ""),
                product.get("barcode") or "-",
                product.get("category_name", "-"),
                format_qty(product.get("current_stock", 0)),
                format_qty(product.get("reorder_level", 0)),
                product.get("unit", "pcs"),
            ]
            for product in items
        ]
        set_table_rows(
            self.low_stock_table,
            rows,
            alignments=[LEFT_ALIGN] * 7,
            row_data=items,
        )

    def load_movements(self, is_batch=False):
        generation = self._movements_guard.next()
        if is_batch:
            self._batch.begin()
        else:
            self.movement_search_button.setEnabled(False)

        search = self.movement_search.text().strip()

        def on_finished():
            if is_batch:
                self._batch.end()
            elif self._movements_guard.is_current(generation):
                self.movement_search_button.setEnabled(True)

        api_client.get(
            endpoints.MOVEMENTS,
            params={"q": search} if search else None,
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_movements_loaded(generation, data),
            on_error=lambda err: self._on_guarded_error(
                self._movements_guard,
                generation,
                "Unable to load movement history",
                err,
                is_batch=is_batch,
            ),
            on_finished=on_finished,
        )

    def _on_movements_loaded(self, generation, data):
        if not self._movements_guard.is_current(generation):
            return

        items = extract_results(data)
        rows = [
            [
                format_timestamp(movement.get("created_at")),
                movement.get("product_name", "-"),
                movement.get("product_barcode") or "-",
                movement.get("movement_type", ""),
                movement.get("quantity", 0),
                movement.get("reference") or "-",
                movement.get("notes") or "-",
            ]
            for movement in items
        ]
        set_table_rows(
            self.movements_table,
            rows,
            alignments=[LEFT_ALIGN] * 7,
            row_data=items,
        )

    def load_product_choices(self, is_batch=False):
        if is_batch:
            self._batch.begin()

        api_client.get(
            endpoints.PRODUCTS,
            params={"active": "true"},
            timeout=15,
            owner=self,
            on_success=self._on_product_choices_loaded,
            on_error=lambda err: self._batch.handle_error(
                self,
                "Inventory",
                err,
                prefix="Unable to load product choices",
                is_batch=is_batch,
            ),
            on_finished=self._batch.end if is_batch else None,
        )

    def _on_product_choices_loaded(self, data):
        active_products = extract_results(data)
        self.product_lookup = {str(p["id"]): p for p in active_products}
        label_fn = lambda p: f'{p["name"]} ({p.get("current_stock", 0)} {p.get("unit", "pcs")})'

        for combo in self._product_combos:
            populate_combo(combo, active_products, label_fn=label_fn)

    def _on_guarded_error(self, guard, generation, prefix, err: APIError, is_batch=False):
        if not guard.is_current(generation):
            return
        self._batch.handle_error(self, "Inventory", err, prefix=prefix, is_batch=is_batch)

    def submit_adjustment(
        self,
        product_combo,
        action,
        quantity_spin,
        reference_input,
        notes_input,
        submit_button,
    ):
        if self._submit_lock.is_busy:
            return

        product_id = product_combo.currentData()
        if product_id is None:
            Notification.warning(self, "Inventory", "Please select a product.")
            return

        quantity = quantity_spin.value()
        reference = reference_input.text().strip()
        notes = notes_input.toPlainText().strip()

        if quantity <= 0:
            Notification.warning(self, "Inventory", "Quantity must be greater than zero.")
            return
        if not notes:
            Notification.warning(
                self,
                "Inventory",
                "Please provide a reason for this stock movement.",
            )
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

        if not self._submit_lock.start(button=submit_button, busy_text="Saving..."):
            return

        def on_success(result):
            message = (
                result.get("message")
                if isinstance(result, dict) and result.get("message")
                else "Stock movement recorded successfully."
            )
            Notification.success(self, str(message), title="Inventory")
            reference_input.clear()
            notes_input.clear()
            quantity_spin.setValue(1)
            self.load_inventory()

        api_client.post(
            endpoints.product_adjust_stock(product_id),
            json={
                "action": action,
                "quantity": str(quantity),
                "reference": reference,
                "notes": notes,
            },
            timeout=15,
            owner=self,
            on_success=on_success,
            on_error=lambda err: handle_api_error(
                self,
                "Inventory",
                err,
                prefix="Unable to record stock movement",
            ),
            on_finished=self._submit_lock.finish,
        )