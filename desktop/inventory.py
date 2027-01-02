
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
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
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import (
    BatchTracker,
    BusyLock,
    RequestGuard,
    handle_api_error,
)
from formatters import (
    extract_results,
    format_currency,
    format_qty,
    format_timestamp,
    stock_status,
)
from notifications import Notification
from ui_widgets import (
    AnimatedComboBox,
    DebouncedSearchBar,
    EmptyStateOverlay,
    create_stat_card,
    create_table,
    make_table_item,
    populate_combo,
    set_table_rows,
)


LEFT_ALIGN = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
DEFAULT_PAGE_SIZE = 25


class _TablePaginationBar(QFrame):
    """Lightweight DRF-compatible pagination footer for inventory tables."""

    page_changed = Signal(int)

    def __init__(self, page_size=DEFAULT_PAGE_SIZE, parent=None):
        super().__init__(parent)

        self.page_size = page_size
        self.current_page = 1
        self.total_pages = 1
        self.total_count = 0

        self.setObjectName("paginationBar")
        self.setStyleSheet("""
            QFrame#paginationBar {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
            }
            QLabel#paginationInfo {
                background-color: transparent;
                border: none;
                color: #64748B;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton#paginationButton {
                background-color: #F8FAFC;
                color: #172033;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#paginationButton:hover:enabled {
                background-color: #EFF6FF;
                color: #2563EB;
                border-color: #93C5FD;
            }
            QPushButton#paginationButton:disabled {
                background-color: #F8FAFC;
                color: #94A3B8;
                border-color: #E2E8F0;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)

        self.info_label = QLabel("Showing 0 items")
        self.info_label.setObjectName("paginationInfo")

        self.prev_button = QPushButton("Previous")
        self.prev_button.setObjectName("paginationButton")
        self.prev_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_button.clicked.connect(self._go_prev)

        self.page_label = QLabel("Page 1 of 1")
        self.page_label.setObjectName("paginationInfo")

        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("paginationButton")
        self.next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_button.clicked.connect(self._go_next)

        layout.addWidget(self.info_label)
        layout.addStretch()
        layout.addWidget(self.prev_button)
        layout.addWidget(self.page_label)
        layout.addWidget(self.next_button)

        self.setVisible(False)

    def update_from_response(self, data, current_page, item_count):
        self.current_page = max(1, int(current_page))

        if isinstance(data, dict) and "count" in data:
            total = int(data.get("count") or 0)
            has_next = bool(data.get("next"))
            has_prev = bool(data.get("previous"))

            effective_size = self.page_size

            if has_next and item_count > 0:
                effective_size = item_count

            total_pages = (
                max(1, math.ceil(total / effective_size))
                if total > 0 else 1
            )
        else:
            total = item_count
            has_next = False
            has_prev = False
            effective_size = max(item_count, 1)
            total_pages = 1

        self.total_count = total
        self.total_pages = total_pages

        if total == 0:
            self.info_label.setText("Showing 0 items")
            self.page_label.setText("Page 1 of 1")
            self.prev_button.setEnabled(False)
            self.next_button.setEnabled(False)
            self.setVisible(False)
            return

        start = (self.current_page - 1) * effective_size + 1
        end = min(start + item_count - 1, total)

        self.info_label.setText(f"Showing {start}–{end} of {total}")
        self.page_label.setText(
            f"Page {self.current_page} of {total_pages}"
        )

        self.prev_button.setEnabled(
            has_prev and self.current_page > 1
        )
        self.next_button.setEnabled(
            has_next and self.current_page < total_pages
        )

        self.setVisible(True)

    def _go_prev(self):
        if self.current_page > 1:
            self.page_changed.emit(self.current_page - 1)

    def _go_next(self):
        if self.current_page < self.total_pages:
            self.page_changed.emit(self.current_page + 1)


class InventoryPage(QWidget):

    STOCK_TAB_INDEX = 0
    LOW_STOCK_TAB_INDEX = 1

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username

        self.products = []
        self.product_lookup = {}
        self._product_combos = []

        self._stock_page = 1
        self._low_stock_page = 1
        self._movements_page = 1

        self._low_stock_filter_active = False
        self._out_of_stock_filter_active = False

        self._stock_guard = RequestGuard()
        self._low_stock_guard = RequestGuard()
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

        hint = QLabel(
            "Monitor live stock levels, adjustments, damages, and movement history."
        )
        hint.setObjectName("muted")

        self.refresh_button = QPushButton("Refresh Inventory")
        self.refresh_button.setObjectName("primaryButton")
        self.refresh_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.refresh_button.clicked.connect(self.load_inventory)

        action_bar.addWidget(hint)
        action_bar.addStretch()
        action_bar.addWidget(self.refresh_button)

        main_layout.addLayout(action_bar)

        summary_layout = QGridLayout()
        summary_layout.setSpacing(12)

        cards = [
            (
                "total_products_value",
                "TOTAL PRODUCTS",
                "0",
                None,
                self._show_all_stock,
            ),
            (
                "low_stock_value",
                "LOW STOCK",
                "0",
                "#D97706",
                self.show_low_stock_only,
            ),
            (
                "out_of_stock_value",
                "OUT OF STOCK",
                "0",
                "#DC2626",
                self.show_out_of_stock_only,
            ),
            (
                "stock_valuation_value",
                "STOCK VALUATION",
                format_currency(0),
                "#059669",
                None,
            ),
        ]

        for col, (attr, heading, initial, accent, on_click) in enumerate(cards):
            card, value_label = create_stat_card(
                title=heading,
                value=initial,
                accent_color=accent,
                clickable=on_click is not None,
                on_click=on_click,
            )

            card_name = card.objectName() or "statCard"
            card.setObjectName(card_name)

            card.setStyleSheet(
                f"QFrame#{card_name} {{"
                "  background-color: #FFFFFF;"
                "  border: 1px solid #CBD5E1;"
                "  border-radius: 10px;"
                "}"
                f"QFrame#{card_name}:hover {{"
                "  border: 1px solid #3B82F6;"
                "  background-color: #F8FAFC;"
                "}"
                "QLabel {"
                "  background-color: transparent;"
                "  border: none;"
                "}"
            )

            setattr(self, attr, value_label)
            summary_layout.addWidget(card, 0, col)

        main_layout.addLayout(summary_layout)

        self.tabs = QTabWidget()

        self.tabs.addTab(
            self.create_stock_tab(),
            "Stock Levels",
        )

        self.tabs.addTab(
            self.create_low_stock_tab(),
            "Low Stock",
        )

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
                notes_placeholder="Enter the reason for this stock return...",
            ),
            "Stock Returns",
        )

        self.tabs.addTab(
            self.create_movements_tab(),
            "Movement History",
        )

        main_layout.addWidget(self.tabs, 1)

    def _create_search_row(self, placeholder, on_search):
        search_layout = QHBoxLayout()

        search_input = DebouncedSearchBar(
            placeholder=placeholder,
            delay_ms=300,
        )

        search_input.search_triggered.connect(
            lambda _q: on_search()
        )

        search_button = QPushButton("Search")
        search_button.setObjectName("primaryButton")
        search_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        search_button.clicked.connect(search_input.trigger_now)

        search_layout.addWidget(search_input)
        search_layout.addWidget(search_button)

        return search_layout, search_input, search_button

    def _configure_inventory_table(self, table):
        header = table.horizontalHeader()

        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignVCenter
            | Qt.AlignmentFlag.AlignLeft
        )

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        header.setStretchLastSection(True)
        header.setMinimumSectionSize(72)

        header.setStyleSheet("""
            QHeaderView::section {
                background-color: #14243D;
                color: #FFFFFF;
                padding: 11px 8px;
                border: none;
                border-right: 1px solid #263B59;
                border-bottom: 2px solid #2563EB;
                font-size: 12px;
                font-weight: 600;
            }

            QHeaderView::section:hover {
                background-color: #1E3A5F;
            }
        """)

        table.setWordWrap(False)

        table.setHorizontalScrollMode(
            table.ScrollMode.ScrollPerPixel
        )

        table.setTextElideMode(
            Qt.TextElideMode.ElideRight
        )

    def create_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        (
            search_layout,
            self.stock_search,
            self.stock_search_button,
        ) = self._create_search_row(
            "Search product name, barcode or category...",
            self._on_stock_search,
        )

        layout.addLayout(search_layout)

        self.stock_table = create_table(
            [
                "ID",
                "Product",
                "Barcode",
                "Category",
                "Current Stock",
                "Reorder Level",
                "Unit",
                "Status",
            ],
            sortable=True,
        )

        self._configure_inventory_table(self.stock_table)

        self.stock_empty = EmptyStateOverlay(
            self.stock_table,
            title="No inventory items found",
            subtitle=(
                "Add products or adjust your search filter "
                "to see stock levels."
            ),
        )

        self.stock_empty.show_empty()

        layout.addWidget(self.stock_table, 1)

        self.stock_pagination = _TablePaginationBar(
            page_size=DEFAULT_PAGE_SIZE
        )

        self.stock_pagination.page_changed.connect(
            self._on_stock_page_changed
        )

        layout.addWidget(self.stock_pagination)

        return widget

    def create_low_stock_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        header_row = QHBoxLayout()

        self.filtered_stock_description = QLabel(
            "Products that have fallen at or below their reorder level."
        )
        self.filtered_stock_description.setObjectName("muted")

        view_all_btn = QPushButton("View All Stock")
        view_all_btn.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        view_all_btn.clicked.connect(self._show_all_stock)

        header_row.addWidget(self.filtered_stock_description)
        header_row.addStretch()
        header_row.addWidget(view_all_btn)

        layout.addLayout(header_row)

        self.low_stock_table = create_table(
            [
                "ID",
                "Product",
                "Barcode",
                "Category",
                "Current Stock",
                "Reorder Level",
                "Unit",
            ],
            sortable=True,
        )

        self._configure_inventory_table(self.low_stock_table)

        self.low_stock_empty = EmptyStateOverlay(
            self.low_stock_table,
            title="All stock levels are healthy",
            subtitle=(
                "No products are currently at or below "
                "their reorder level."
            ),
        )

        self.low_stock_empty.show_empty()

        layout.addWidget(self.low_stock_table, 1)

        self.low_stock_pagination = _TablePaginationBar(
            page_size=DEFAULT_PAGE_SIZE
        )

        self.low_stock_pagination.page_changed.connect(
            self._on_low_stock_page_changed
        )

        layout.addWidget(self.low_stock_pagination)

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

        product_combo = AnimatedComboBox()
        self._product_combos.append(product_combo)

        action_combo = None

        if action_choices:
            action_combo = AnimatedComboBox()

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
        submit_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        submit_button.clicked.connect(
            lambda: self.submit_adjustment(
                product_combo,
                (
                    action_combo.currentData()
                    if action_combo is not None
                    else action_mode
                ),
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

        (
            search_layout,
            self.movement_search,
            self.movement_search_button,
        ) = self._create_search_row(
            "Search product, reference or notes...",
            self._on_movement_search,
        )

        layout.addLayout(search_layout)

        self.movements_table = create_table(
            [
                "Date",
                "Product",
                "Barcode",
                "Movement Type",
                "Quantity",
                "Reference",
                "Notes",
            ],
            sortable=True,
        )

        self._configure_inventory_table(self.movements_table)

        self.movements_empty = EmptyStateOverlay(
            self.movements_table,
            title="No stock movements recorded",
            subtitle=(
                "Stock adjustments, damages, returns, "
                "and sales will appear here."
            ),
        )

        self.movements_empty.show_empty()

        layout.addWidget(self.movements_table, 1)

        self.movements_pagination = _TablePaginationBar(
            page_size=DEFAULT_PAGE_SIZE
        )

        self.movements_pagination.page_changed.connect(
            self._on_movements_page_changed
        )

        layout.addWidget(self.movements_pagination)

        return widget

    def _show_all_stock(self):
        self.set_low_stock_filter(False)

    def show_low_stock_only(self):
        self.set_low_stock_filter(True)

    def show_out_of_stock_only(self):
        self.set_low_stock_filter(
            True,
            out_of_stock_only=True,
        )

    def set_low_stock_filter(
        self,
        low_stock_only=True,
        out_of_stock_only=False,
    ):
        """
        Supports dashboard shortcuts for low-stock and
        out-of-stock products.
        """

        self._low_stock_filter_active = bool(low_stock_only)
        self._out_of_stock_filter_active = bool(
            low_stock_only and out_of_stock_only
        )

        if self._low_stock_filter_active:
            self._low_stock_page = 1

            if self._out_of_stock_filter_active:
                self.tabs.setTabText(
                    self.LOW_STOCK_TAB_INDEX,
                    "Out of Stock",
                )
                self.filtered_stock_description.setText(
                    "Products with no available stock."
                )
                self.low_stock_empty.set_visible_for_count(
                    0,
                    title="No out-of-stock products",
                    subtitle=(
                        "All active products currently have stock available."
                    ),
                )
            else:
                self.tabs.setTabText(
                    self.LOW_STOCK_TAB_INDEX,
                    "Low Stock",
                )
                self.filtered_stock_description.setText(
                    "Products above zero stock but at or below their reorder level."
                )

            self.tabs.setCurrentIndex(self.LOW_STOCK_TAB_INDEX)
            self.load_low_stock(is_batch=False)

        else:
            self.tabs.setTabText(
                self.LOW_STOCK_TAB_INDEX,
                "Low Stock",
            )
            self._stock_page = 1
            self.tabs.setCurrentIndex(self.STOCK_TAB_INDEX)
            self.load_stock(is_batch=False)

    def _on_stock_search(self):
        self._stock_page = 1
        self.load_stock(is_batch=False)

    def _on_stock_page_changed(self, page):
        self._stock_page = page
        self.load_stock(is_batch=False)

    def _on_low_stock_page_changed(self, page):
        self._low_stock_page = page
        self.load_low_stock(is_batch=False)

    def _on_movement_search(self):
        self._movements_page = 1
        self.load_movements(is_batch=False)

    def _on_movements_page_changed(self, page):
        self._movements_page = page
        self.load_movements(is_batch=False)

    def refresh_data(self):
        self.load_inventory()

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
            on_finished=(
                self._batch.end if is_batch else None
            ),
        )

    def _on_summary_loaded(self, data):
        if not isinstance(data, dict):
            return

        self.total_products_value.setText(
            str(data.get("total_products", 0))
        )

        self.low_stock_value.setText(
            str(data.get("low_stock", 0))
        )

        self.out_of_stock_value.setText(
            str(data.get("out_of_stock", 0))
        )

        self.stock_valuation_value.setText(
            format_currency(data.get("stock_valuation", 0))
        )

    def load_stock(self, is_batch=False):
        generation = self._stock_guard.next()

        if is_batch:
            self._batch.begin()
        else:
            self.stock_search_button.setEnabled(False)

        search = self.stock_search.text().strip()

        params = {
            "page": self._stock_page,
        }

        if search:
            params["q"] = search

        def on_finished():
            if is_batch:
                self._batch.end()
            elif self._stock_guard.is_current(generation):
                self.stock_search_button.setEnabled(True)

        api_client.get(
            endpoints.PRODUCTS,
            params=params,
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_stock_loaded(
                generation,
                data,
            ),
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
                make_table_item(
                    status_text,
                    align=LEFT_ALIGN,
                    color=status_color,
                ),
            ])

        set_table_rows(
            self.stock_table,
            rows,
            alignments=[LEFT_ALIGN] * 8,
            row_data=self.products,
        )

        search = self.stock_search.text().strip()

        self.stock_empty.set_visible_for_count(
            len(self.products),
            title=(
                "No matching products"
                if search
                else "No inventory items found"
            ),
            subtitle=(
                f'Nothing matched "{search}". '
                "Try another name, barcode, or category."
                if search
                else "Add products to start tracking stock levels."
            ),
        )

        self.stock_pagination.update_from_response(
            data,
            self._stock_page,
            len(self.products),
        )

    def load_low_stock(self, is_batch=False):
        generation = self._low_stock_guard.next()

        if is_batch:
            self._batch.begin()

        endpoint = (
            endpoints.PRODUCTS_OUT_OF_STOCK
            if self._out_of_stock_filter_active
            else endpoints.PRODUCTS_LOW_STOCK
        )

        api_client.get(
            endpoint,
            params={
                "page": self._low_stock_page,
            },
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_low_stock_loaded(
                generation,
                data,
            ),
            on_error=lambda err: self._on_guarded_error(
                self._low_stock_guard,
                generation,
                (
                    "Unable to load out-of-stock products"
                    if self._out_of_stock_filter_active
                    else "Unable to load low-stock products"
                ),
                err,
                is_batch=is_batch,
            ),
            on_finished=(
                self._batch.end if is_batch else None
            ),
        )

    def _on_low_stock_loaded(self, generation, data):
        if not self._low_stock_guard.is_current(generation):
            return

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

        is_out_of_stock = self._out_of_stock_filter_active

        if is_out_of_stock:
            title = (
                "No matching out-of-stock products"
                if not items and self._low_stock_page > 1
                else "No out-of-stock products"
            )
            subtitle = (
                "There are no active products with zero stock."
            )
        else:
            title = "All stock levels are healthy"
            subtitle = (
                "No products are currently above zero stock "
                "and at or below their reorder level."
            )

        self.low_stock_empty.set_visible_for_count(
            len(items),
            title=title,
            subtitle=subtitle,
        )

        self.low_stock_pagination.update_from_response(
            data,
            self._low_stock_page,
            len(items),
        )

    def load_movements(self, is_batch=False):
        generation = self._movements_guard.next()

        if is_batch:
            self._batch.begin()
        else:
            self.movement_search_button.setEnabled(False)

        search = self.movement_search.text().strip()

        params = {
            "page": self._movements_page,
        }

        if search:
            params["q"] = search

        def on_finished():
            if is_batch:
                self._batch.end()
            elif self._movements_guard.is_current(generation):
                self.movement_search_button.setEnabled(True)

        api_client.get(
            endpoints.MOVEMENTS,
            params=params,
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_movements_loaded(
                generation,
                data,
            ),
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

        search = self.movement_search.text().strip()

        self.movements_empty.set_visible_for_count(
            len(items),
            title=(
                "No matching movements"
                if search
                else "No stock movements recorded"
            ),
            subtitle=(
                f'Nothing matched "{search}". '
                "Try another product, reference, or note."
                if search
                else (
                    "Stock adjustments, damages, returns, "
                    "and sales will appear here."
                )
            ),
        )

        self.movements_pagination.update_from_response(
            data,
            self._movements_page,
            len(items),
        )

    def load_product_choices(self, is_batch=False):
        if is_batch:
            self._batch.begin()

        api_client.get(
            endpoints.PRODUCTS,
            params={
                "active": "true",
                "page_size": 500,
            },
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
            on_finished=(
                self._batch.end if is_batch else None
            ),
        )

    def _on_product_choices_loaded(self, data):
        active_products = extract_results(data)

        self.product_lookup = {
            str(product["id"]): product
            for product in active_products
        }

        label_fn = lambda product: (
            f'{product["name"]} '
            f'({product.get("current_stock", 0)} '
            f'{product.get("unit", "pcs")})'
        )

        for combo in self._product_combos:
            populate_combo(
                combo,
                active_products,
                label_fn=label_fn,
            )

    def _on_guarded_error(
        self,
        guard,
        generation,
        prefix,
        err: APIError,
        is_batch=False,
    ):
        if not guard.is_current(generation):
            return

        self._batch.handle_error(
            self,
            "Inventory",
            err,
            prefix=prefix,
            is_batch=is_batch,
        )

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
            Notification.warning(
                self,
                "Inventory",
                "Please select a product.",
            )
            return

        quantity = quantity_spin.value()
        reference = reference_input.text().strip()
        notes = notes_input.toPlainText().strip()

        if quantity <= 0:
            Notification.warning(
                self,
                "Inventory",
                "Quantity must be greater than zero.",
            )
            return

        if not notes:
            Notification.warning(
                self,
                "Inventory",
                "Please provide a reason for this stock movement.",
            )
            return

        product_name = self.product_lookup.get(
            str(product_id),
            {},
        ).get(
            "name",
            "this product",
        )

        confirmation = Notification.question(
            self,
            "Confirm Stock Movement",
            (
                f"Record this {action.lower()} movement "
                f"for {product_name}?"
            ),
            (
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            ),
            QMessageBox.StandardButton.No,
        )

        if confirmation != QMessageBox.StandardButton.Yes:
            return

        if not self._submit_lock.start(
            button=submit_button,
            busy_text="Saving...",
        ):
            return

        def on_success(result):
            message = (
                result.get("message")
                if (
                    isinstance(result, dict)
                    and result.get("message")
                )
                else "Stock movement recorded successfully."
            )

            Notification.success(
                self,
                str(message),
                title="Inventory",
            )

            reference_input.clear()
            notes_input.clear()
            quantity_spin.setValue(1)

            self._movements_page = 1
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
