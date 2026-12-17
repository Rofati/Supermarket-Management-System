
import requests
from decimal import Decimal, InvalidOperation

from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QLineEdit,
    QVBoxLayout, QHBoxLayout, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox,
    QDialog, QComboBox, QFormLayout, QDialogButtonBox,
    QAbstractItemView, QSplitter
)
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QKeySequence, QShortcut, QPixmap, QIcon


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
        self.searching_products = False

        self.product_image_cache = {}

        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(300)
        self.search_timer.timeout.connect(
            lambda: self.search_product(show_feedback=False)
        )

        self.setMinimumSize(900, 600)

        self.setStyleSheet("""
            QWidget {
                font-family: "Segoe UI";
                color: #172033;
                font-size: 12px;
            }

            QWidget#pos_root {
                background: #F3F6FB;
            }

            QFrame#panel {
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
            }

            QFrame#header_card {
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
            }

            QLabel#page_title {
                font-size: 23px;
                font-weight: 700;
                color: #172033;
            }

            QLabel#page_subtitle {
                color: #778399;
                font-size: 12px;
            }

            QLabel#section_title {
                font-size: 15px;
                font-weight: 700;
                color: #172033;
            }

            QLabel#muted {
                color: #8490A3;
                font-size: 11px;
            }

            QLabel#cashier_caption {
                color: #8490A3;
                font-size: 9px;
                font-weight: 700;
            }

            QLabel#cashier_name {
                color: #1D4ED8;
                font-size: 12px;
                font-weight: 700;
            }

            QLabel#sale_status {
                background: #DCFCE7;
                color: #15803D;
                padding: 9px 12px;
                border-radius: 7px;
                font-size: 10px;
                font-weight: 700;
            }

            QLabel#summary_caption {
                color: #778399;
                font-size: 11px;
            }

            QLabel#summary_value {
                color: #172033;
                font-size: 14px;
                font-weight: 700;
            }

            QLabel#total_caption {
                color: #172033;
                font-size: 13px;
                font-weight: 700;
            }

            QLabel#total_value {
                color: #1D4ED8;
                font-size: 25px;
                font-weight: 800;
            }

            QLabel#balance_value {
                color: #DC2626;
                font-size: 21px;
                font-weight: 800;
            }

            QLabel#cart_count {
                background: #EFF6FF;
                color: #1D4ED8;
                padding: 5px 9px;
                border-radius: 10px;
                font-size: 10px;
                font-weight: 700;
            }

            QLineEdit {
                background: #F8FAFC;
                border: 1px solid #D9E1EC;
                border-radius: 8px;
                padding: 11px 13px;
                font-size: 13px;
                color: #172033;
                selection-background-color: #BFDBFE;
            }

            QLineEdit:focus {
                border: 1px solid #2563EB;
                background: #FFFFFF;
            }

            QTableWidget {
                background: #FFFFFF;
                alternate-background-color: #F8FAFC;
                border: 1px solid #DCE4EF;
                gridline-color: #CBD5E1;
                font-size: 11px;
                selection-background-color: #DBEAFE;
                selection-color: #1E3A8A;
                outline: none;
            }

            QTableWidget::item {
                padding: 6px;
                border-right: 1px solid #DCE4EF;
                border-bottom: 1px solid #DCE4EF;
            }

            QTableWidget::item:selected {
                background: #DBEAFE;
                color: #1E3A8A;
            }

            QHeaderView::section {
                background: #F4F7FB;
                color: #68758B;
                padding: 9px 5px;
                border: none;
                border-right: 1px solid #DCE4EF;
                border-bottom: 1px solid #CBD5E1;
                font-size: 10px;
                font-weight: 700;
            }

            QPushButton {
                border: none;
                border-radius: 7px;
                padding: 10px 13px;
                font-size: 11px;
                font-weight: 700;
            }

            QPushButton#primary {
                background: #2563EB;
                color: #FFFFFF;
            }

            QPushButton#primary:hover {
                background: #1D4ED8;
            }

            QPushButton#secondary {
                background: #EFF4FA;
                color: #475569;
            }

            QPushButton#secondary:hover {
                background: #E2EAF4;
            }

            QPushButton#success {
                background: #059669;
                color: #FFFFFF;
            }

            QPushButton#success:hover {
                background: #047857;
            }

            QPushButton#danger {
                background: #FEE2E2;
                color: #B91C1C;
                padding: 2px;
                font-size: 10px;
                font-weight: 700;
            }

            QPushButton#danger:hover {
                background: #FECACA;
            }

            QPushButton#quantity {
                background: #EFF6FF;
                color: #1D4ED8;
                padding: 1px;
                font-size: 14px;
                font-weight: 700;
            }

            QPushButton#quantity:hover {
                background: #DBEAFE;
            }

            QPushButton:disabled {
                background: #E8EDF4;
                color: #A0AABA;
            }

            QComboBox {
                background: #F8FAFC;
                border: 1px solid #D9E1EC;
                border-radius: 7px;
                padding: 9px;
                color: #172033;
            }

            QComboBox:focus {
                border: 1px solid #2563EB;
            }

            QSplitter::handle {
                background: transparent;
                width: 8px;
            }

            QDialog {
                background: #FFFFFF;
            }
        """)

        self.build_interface()
        self.setup_shortcuts()
        self.update_sale_controls()

        QTimer.singleShot(100, self.start_new_sale)

    # -------------------------------------------------
    # RESPONSIVE WINDOW
    # -------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Recalculate cart columns whenever the window changes.
        if hasattr(self, "cart_table"):
            QTimer.singleShot(
                0,
                self.adjust_responsive_layout
            )

    def adjust_responsive_layout(self):

        if not hasattr(self, "cart_table"):
            return

        available_width = self.cart_table.viewport().width()

        if available_width <= 0:
            return

        # Responsive cart column sizing.
        if available_width >= 520:

            qty_width = 50
            price_width = 82
            total_width = 92
            actions_width = 150

            button_size = 28
            remove_width = 70
            button_gap = 4

        elif available_width >= 430:

            qty_width = 44
            price_width = 72
            total_width = 80
            actions_width = 130

            button_size = 25
            remove_width = 60
            button_gap = 3

        else:

            qty_width = 40
            price_width = 62
            total_width = 70
            actions_width = 120

            button_size = 23
            remove_width = 56
            button_gap = 2

        # Reserve space for the fixed columns.
        fixed_width = (
            qty_width
            + price_width
            + total_width
            + actions_width
        )

        product_width = available_width - fixed_width

        # Ensure the product column remains usable.
        if product_width < 75:

            difference = 75 - product_width

            actions_reduction = min(
                difference,
                actions_width - 112
            )

            actions_width -= actions_reduction
            difference -= actions_reduction

            if difference > 0:
                total_reduction = min(
                    difference,
                    total_width - 65
                )
                total_width -= total_reduction
                difference -= total_reduction

            if difference > 0:
                price_reduction = min(
                    difference,
                    price_width - 55
                )
                price_width -= price_reduction

        self.cart_table.setColumnWidth(1, qty_width)
        self.cart_table.setColumnWidth(2, price_width)
        self.cart_table.setColumnWidth(3, total_width)
        self.cart_table.setColumnWidth(4, actions_width)

        # Product column automatically uses remaining space.
        self.cart_table.horizontalHeader().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch
        )

        # Update existing action buttons.
        for row in range(self.cart_table.rowCount()):

            widget = self.cart_table.cellWidget(row, 4)

            if widget is None:
                continue

            buttons = widget.findChildren(QPushButton)

            if len(buttons) != 3:
                continue

            decrease_button = buttons[0]
            increase_button = buttons[1]
            remove_button = buttons[2]

            decrease_button.setFixedSize(
                button_size,
                button_size
            )

            increase_button.setFixedSize(
                button_size,
                button_size
            )

            remove_button.setFixedSize(
                remove_width,
                button_size
            )

            remove_button.setText("Remove")
            remove_button.setStyleSheet(
                "font-size: 9px; padding: 1px;"
            )

            layout = widget.layout()

            if layout is not None:
                layout.setSpacing(button_gap)

    # -------------------------------------------------
    # API
    # -------------------------------------------------

    def api_headers(self):
        return {"Authorization": f"Token {self.token}"}

    def api_error_message(self, response):
        try:
            data = response.json()

            if isinstance(data, dict):
                return (
                    data.get("error")
                    or data.get("detail")
                    or str(data)
                )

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
        main.setContentsMargins(10, 10, 10, 10)
        main.setSpacing(10)

        # HEADER
        header = QFrame()
        header.setObjectName("header_card")

        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 12, 18, 12)
        header_layout.setSpacing(12)

        title_section = QVBoxLayout()
        title_section.setSpacing(3)

        title = QLabel("Point of Sale")
        title.setObjectName("page_title")

        subtitle = QLabel(
            "Process customer purchases and payments."
        )
        subtitle.setObjectName("page_subtitle")

        title_section.addWidget(title)
        title_section.addWidget(subtitle)

        header_layout.addLayout(title_section)
        header_layout.addStretch()

        cashier_frame = QFrame()
        cashier_frame.setStyleSheet("""
            QFrame {
                background: #EFF6FF;
                border: 1px solid #DBEAFE;
                border-radius: 8px;
            }
        """)

        cashier_layout = QVBoxLayout(cashier_frame)
        cashier_layout.setContentsMargins(13, 7, 13, 7)
        cashier_layout.setSpacing(2)

        cashier_caption = QLabel("CASHIER")
        cashier_caption.setObjectName("cashier_caption")

        cashier_name = QLabel(self.username)
        cashier_name.setObjectName("cashier_name")

        cashier_layout.addWidget(cashier_caption)
        cashier_layout.addWidget(cashier_name)

        header_layout.addWidget(cashier_frame)

        self.sale_label = QLabel("STARTING SALE...")
        self.sale_label.setObjectName("sale_status")

        header_layout.addWidget(self.sale_label)

        main.addWidget(header)

        # MAIN CONTENT
        content = QSplitter(Qt.Orientation.Horizontal)
        content.setChildrenCollapsible(False)
        content.setHandleWidth(8)

        # LEFT: PRODUCT AREA

        left = QFrame()
        left.setObjectName("panel")

        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(15, 15, 15, 15)
        left_layout.setSpacing(10)

        product_header = QHBoxLayout()

        product_heading = QVBoxLayout()
        product_heading.setSpacing(2)

        product_title = QLabel("Products")
        product_title.setObjectName("section_title")

        product_subtitle = QLabel(
            "Search by name or scan a barcode."
        )
        product_subtitle.setObjectName("muted")

        product_heading.addWidget(product_title)
        product_heading.addWidget(product_subtitle)

        product_header.addLayout(product_heading)
        product_header.addStretch()

        shortcut_hint = QLabel("Ctrl + F  Search")
        shortcut_hint.setObjectName("muted")

        product_header.addWidget(shortcut_hint)

        left_layout.addLayout(product_header)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setMinimumHeight(43)
        self.search_input.setPlaceholderText(
            "  Scan barcode or type product name..."
        )

        self.search_input.textChanged.connect(
            self.on_search_text_changed
        )

        self.search_input.returnPressed.connect(
            self.search_product_from_enter
        )

        self.search_button = QPushButton("Search")
        self.search_button.setObjectName("primary")
        self.search_button.setMinimumHeight(43)
        self.search_button.setMinimumWidth(85)
        self.search_button.clicked.connect(self.search_product)

        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_button)

        left_layout.addLayout(search_row)

        results_heading = QHBoxLayout()

        results_title = QLabel("Matching Products")
        results_title.setObjectName("section_title")

        self.results_count_label = QLabel("0 products")
        self.results_count_label.setObjectName("muted")

        results_heading.addWidget(results_title)
        results_heading.addStretch()
        results_heading.addWidget(self.results_count_label)

        left_layout.addLayout(results_heading)

        self.product_results = QTableWidget()
        self.product_results.setColumnCount(5)

        self.product_results.setHorizontalHeaderLabels([
            "IMAGE", "PRODUCT", "BARCODE", "PRICE (KSH)", "STOCK"
        ])

        header_view = self.product_results.horizontalHeader()

        header_view.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Fixed
        )
        header_view.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        header_view.setSectionResizeMode(
            2, QHeaderView.ResizeMode.Fixed
        )
        header_view.setSectionResizeMode(
            3, QHeaderView.ResizeMode.Fixed
        )
        header_view.setSectionResizeMode(
            4, QHeaderView.ResizeMode.Fixed
        )

        self.product_results.setColumnWidth(0, 88)
        self.product_results.setColumnWidth(2, 125)
        self.product_results.setColumnWidth(3, 105)
        self.product_results.setColumnWidth(4, 65)

        self.product_results.setIconSize(QSize(75, 75))
        self.product_results.verticalHeader().setVisible(False)

        self.product_results.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.product_results.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.product_results.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.product_results.setAlternatingRowColors(True)
        self.product_results.setShowGrid(False)
        self.product_results.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )

        self.product_results.cellClicked.connect(
            self.add_product_from_row
        )

        left_layout.addWidget(self.product_results, 1)

        footer_hint = QLabel(
            "Tip: Click any product to add it to the current sale. "
            "Barcode scanners work directly in the search field."
        )
        footer_hint.setObjectName("muted")
        footer_hint.setWordWrap(True)

        left_layout.addWidget(footer_hint)

        # RIGHT: CURRENT SALE

        right = QFrame()
        right.setObjectName("panel")

        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(13, 15, 13, 15)
        right_layout.setSpacing(10)

        cart_header = QHBoxLayout()

        cart_title = QLabel("Current Sale")
        cart_title.setObjectName("section_title")

        self.cart_count_label = QLabel("0 items")
        self.cart_count_label.setObjectName("cart_count")

        cart_header.addWidget(cart_title)
        cart_header.addStretch()
        cart_header.addWidget(self.cart_count_label)

        right_layout.addLayout(cart_header)

        self.cart_table = QTableWidget()
        self.cart_table.setColumnCount(5)

        self.cart_table.setHorizontalHeaderLabels([
            "PRODUCT", "QTY", "PRICE", "TOTAL", "ACTIONS"
        ])

        cart_header_view = self.cart_table.horizontalHeader()

        cart_header_view.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        for column in range(1, 5):
            cart_header_view.setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.Fixed
            )

        self.cart_table.verticalHeader().setVisible(False)

        self.cart_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.cart_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.setShowGrid(True)
        self.cart_table.setGridStyle(Qt.PenStyle.SolidLine)
        self.cart_table.setWordWrap(False)

        self.cart_table.setMinimumHeight(180)
        self.cart_table.verticalHeader().setDefaultSectionSize(54)

        # Do not allow the table to force horizontal scrolling.
        self.cart_table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        right_layout.addWidget(self.cart_table, 1)

        # SUMMARY CARD

        summary_frame = QFrame()
        summary_frame.setStyleSheet("""
            QFrame {
                background: #F7F9FC;
                border: 1px solid #E5EAF1;
                border-radius: 9px;
            }
        """)

        summary_layout = QVBoxLayout(summary_frame)
        summary_layout.setContentsMargins(13, 11, 13, 11)
        summary_layout.setSpacing(8)

        subtotal_row = QHBoxLayout()

        subtotal_title = QLabel("Subtotal")
        subtotal_title.setObjectName("summary_caption")

        self.subtotal_label = QLabel("KSh 0.00")
        self.subtotal_label.setObjectName("summary_value")

        subtotal_row.addWidget(subtotal_title)
        subtotal_row.addStretch()
        subtotal_row.addWidget(self.subtotal_label)

        total_row = QHBoxLayout()

        total_title = QLabel("TOTAL")
        total_title.setObjectName("total_caption")

        self.total_label = QLabel("KSh 0.00")
        self.total_label.setObjectName("total_value")

        total_row.addWidget(total_title)
        total_row.addStretch()
        total_row.addWidget(self.total_label)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet(
            "background:#E2E8F0;max-height:1px;border:none;"
        )

        paid_row = QHBoxLayout()

        paid_title = QLabel("Paid")
        paid_title.setObjectName("summary_caption")

        self.paid_label = QLabel("KSh 0.00")
        self.paid_label.setObjectName("summary_value")

        paid_row.addWidget(paid_title)
        paid_row.addStretch()
        paid_row.addWidget(self.paid_label)

        balance_row = QHBoxLayout()

        balance_title = QLabel("BALANCE DUE")
        balance_title.setObjectName("total_caption")

        self.balance_label = QLabel("KSh 0.00")
        self.balance_label.setObjectName("balance_value")

        balance_row.addWidget(balance_title)
        balance_row.addStretch()
        balance_row.addWidget(self.balance_label)

        summary_layout.addLayout(subtotal_row)
        summary_layout.addLayout(total_row)
        summary_layout.addWidget(separator)
        summary_layout.addLayout(paid_row)
        summary_layout.addLayout(balance_row)

        right_layout.addWidget(summary_frame)

        # ACTION BUTTONS

        action_row = QHBoxLayout()
        action_row.setSpacing(7)

        self.new_sale_button = QPushButton("New Sale")
        self.new_sale_button.setObjectName("secondary")
        self.new_sale_button.setMinimumHeight(42)
        self.new_sale_button.clicked.connect(self.start_new_sale)

        self.checkout_button = QPushButton("Complete Sale  (F9)")
        self.checkout_button.setObjectName("success")
        self.checkout_button.setMinimumHeight(42)
        self.checkout_button.clicked.connect(self.complete_sale)

        action_row.addWidget(self.new_sale_button)
        action_row.addWidget(self.checkout_button, 1)

        right_layout.addLayout(action_row)

        content.addWidget(left)
        content.addWidget(right)

        content.setStretchFactor(0, 55)
        content.setStretchFactor(1, 45)
        content.setSizes([600, 490])

        main.addWidget(content, 1)

        # Initial responsive sizing after layout is ready.
        QTimer.singleShot(
            100,
            self.adjust_responsive_layout
        )

    # -------------------------------------------------
    # SHORTCUTS
    # -------------------------------------------------

    def setup_shortcuts(self):

        self.search_shortcut = QShortcut(
            QKeySequence("Ctrl+F"), self
        )
        self.search_shortcut.activated.connect(
            self.focus_search
        )

        self.checkout_shortcut = QShortcut(
            QKeySequence("F9"), self
        )
        self.checkout_shortcut.activated.connect(
            self.complete_sale
        )

        self.new_sale_shortcut = QShortcut(
            QKeySequence("Ctrl+N"), self
        )
        self.new_sale_shortcut.activated.connect(
            self.start_new_sale
        )

    def focus_search(self):
        self.search_input.setFocus()
        self.search_input.selectAll()

    # -------------------------------------------------
    # SALE CONTROLS
    # -------------------------------------------------

    def update_sale_controls(self):

        active = self.sale_id is not None

        self.checkout_button.setEnabled(
            active
            and bool(self.cart)
            and not self.processing_checkout
        )

        self.new_sale_button.setEnabled(
            active and not self.processing_checkout
        )

        self.search_button.setEnabled(
            active and not self.processing_product
        )

        self.search_input.setEnabled(active)

    # -------------------------------------------------
    # START NEW SALE
    # -------------------------------------------------

    def start_new_sale(self):

        if self.sale_id is not None or self.starting_sale:
            return

        self.starting_sale = True
        self.sale_label.setText("STARTING SALE...")

        try:
            data = self.request_api(
                "POST",
                "sales/"
            )

            self.sale_id = data["id"]
            self.sale_reference = data.get("reference", "")

            self.sale_data = data
            self.cart = data.get("items", [])
            self.payments = data.get("payments", [])

            self.sale_label.setText(
                f"SALE: {self.sale_reference}"
            )

            self.refresh_cart()
            self.focus_search()

        except requests.RequestException as error:
            self.sale_label.setText("SALE NOT STARTED")
            self.show_error(error)

        finally:
            self.starting_sale = False
            self.update_sale_controls()

    # -------------------------------------------------
    # PRODUCT SEARCH
    # -------------------------------------------------

    def on_search_text_changed(self, text):

        self.search_timer.stop()

        if not text.strip():
            self.product_results.setRowCount(0)
            self.results_count_label.setText("0 products")
            return

        if self.sale_id is not None:
            self.search_timer.start()

    def search_product_from_enter(self):

        self.search_timer.stop()
        self.search_product()

    def search_product(self, show_feedback=True):

        if self.searching_products:
            return

        query = self.search_input.text().strip()

        if not query or self.sale_id is None:
            return

        self.search_timer.stop()
        self.searching_products = True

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

                image_item = QTableWidgetItem()
                image_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                image_url = (
                    product.get("image")
                    or product.get("image_url")
                )

                thumbnail = self.load_product_thumbnail(
                    image_url
                )

                if thumbnail is not None:
                    image_item.setIcon(QIcon(thumbnail))
                else:
                    image_item.setText("No image")

                self.product_results.setItem(
                    row, 0, image_item
                )

                name_item = QTableWidgetItem(
                    product.get("name", "")
                )

                name_item.setData(
                    Qt.ItemDataRole.UserRole,
                    product
                )

                self.product_results.setItem(
                    row, 1, name_item
                )

                barcode_item = QTableWidgetItem(
                    str(product.get("barcode") or "-")
                )

                barcode_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                self.product_results.setItem(
                    row, 2, barcode_item
                )

                price_item = QTableWidgetItem(
                    f'{float(product.get("selling_price", 0)):,.2f}'
                )

                price_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight
                    | Qt.AlignmentFlag.AlignVCenter
                )

                self.product_results.setItem(
                    row, 3, price_item
                )

                stock_item = QTableWidgetItem(
                    str(product.get("current_stock", 0))
                )

                stock_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )

                self.product_results.setItem(
                    row, 4, stock_item
                )

                self.product_results.setRowHeight(row, 84)

            self.results_count_label.setText(
                f"{len(products)} products"
            )

            if products:

                self.product_results.selectRow(0)

                exact_barcode_product = next(
                    (
                        product for product in products
                        if str(
                            product.get("barcode") or ""
                        ).strip() == query
                    ),
                    None
                )

                if exact_barcode_product is not None:
                    self.add_product_from_data(
                        exact_barcode_product
                    )

            elif show_feedback:

                QMessageBox.information(
                    self,
                    "Product Search",
                    "No matching products found."
                )

        except requests.RequestException as error:
            self.show_error(error)

        finally:
            self.searching_products = False

    # -------------------------------------------------
    # PRODUCT IMAGE
    # -------------------------------------------------

    def load_product_thumbnail(self, image_url):

        if not image_url:
            return None

        if image_url in self.product_image_cache:
            return self.product_image_cache[image_url]

        try:
            response = requests.get(
                image_url,
                headers=self.api_headers(),
                timeout=5
            )

            response.raise_for_status()

            pixmap = QPixmap()

            if not pixmap.loadFromData(response.content):
                self.product_image_cache[image_url] = None
                return None

            thumbnail = pixmap.scaled(
                75,
                75,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

            self.product_image_cache[image_url] = thumbnail

            return thumbnail

        except requests.RequestException:
            self.product_image_cache[image_url] = None
            return None

    # -------------------------------------------------
    # ADD PRODUCT
    # -------------------------------------------------

    def add_product_from_row(self, row, column):

        if self.processing_product:
            return

        item = self.product_results.item(row, 1)

        if item is None:
            return

        product = item.data(
            Qt.ItemDataRole.UserRole
        )

        if product:
            self.add_product_from_data(product)

    def add_product_from_data(self, product):

        if self.sale_id is None or self.processing_product:
            return

        barcode = product.get("barcode")

        if not barcode:

            QMessageBox.warning(
                self,
                "Missing Barcode",
                "This product does not have a barcode."
            )

            return

        self.processing_product = True
        self.update_sale_controls()

        try:
            self.request_api(
                "POST",
                f"sales/{self.sale_id}/items/",
                json={
                    "barcode": barcode,
                    "quantity": "1"
                }
            )

            self.load_sale()

            self.search_input.clear()
            self.focus_search()

        except requests.RequestException as error:
            self.show_error(error)

        finally:
            self.processing_product = False
            self.update_sale_controls()

            if self.sale_id is not None:
                self.search_input.setFocus()

    # -------------------------------------------------
    # LOAD SALE
    # -------------------------------------------------

    def load_sale(self):

        if self.sale_id is None:
            return

        sale = self.request_api(
            "GET",
            f"sales/{self.sale_id}/"
        )

        self.sale_data = sale
        self.cart = sale.get("items", [])
        self.payments = sale.get("payments", [])

        self.refresh_cart()

    # -------------------------------------------------
    # QUANTITY MANAGEMENT
    # -------------------------------------------------

    def change_quantity(
        self,
        item_id,
        current_quantity,
        change
    ):

        if self.sale_id is None:
            return

        new_quantity = float(current_quantity) + change

        if new_quantity <= 0:
            return

        try:
            self.request_api(
                "PATCH",
                f"sales/{self.sale_id}/items/{item_id}/",
                json={
                    "quantity": str(new_quantity)
                }
            )

            self.load_sale()

        except requests.RequestException as error:
            self.show_error(error)

    # -------------------------------------------------
    # REMOVE CART ITEM
    # -------------------------------------------------

    def remove_cart_item(self, item_id, product_name):

        if self.sale_id is None:
            return

        answer = QMessageBox.question(
            self,
            "Remove Product",
            f"Remove {product_name} from this sale?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self.request_api(
                "DELETE",
                f"sales/{self.sale_id}/items/{item_id}/"
            )

            self.load_sale()

        except requests.RequestException as error:
            self.show_error(error)

    # -------------------------------------------------
    # REFRESH CART
    # -------------------------------------------------

    def refresh_cart(self):

        self.cart_table.setRowCount(0)

        self.subtotal = float(
            self.sale_data.get("subtotal", 0)
        )

        self.total_amount = float(
            self.sale_data.get(
                "total_amount",
                self.subtotal
            )
        )

        self.total_paid = float(
            self.sale_data.get("total_paid", 0)
        )

        self.balance = float(
            self.sale_data.get(
                "balance",
                max(
                    self.total_amount - self.total_paid,
                    0
                )
            )
        )

        item_count = 0

        for item in self.cart:

            row = self.cart_table.rowCount()
            self.cart_table.insertRow(row)

            quantity = float(
                item.get("quantity", 0)
            )

            unit_price = float(
                item.get("unit_price", 0)
            )

            line_total = float(
                item.get("line_total", 0)
            )

            item_count += quantity

            product_name = item.get(
                "product_name",
                ""
            )

            name_item = QTableWidgetItem(product_name)
            name_item.setToolTip(product_name)

            self.cart_table.setItem(
                row, 0, name_item
            )

            quantity_text = (
                str(int(quantity))
                if quantity.is_integer()
                else str(quantity)
            )

            quantity_item = QTableWidgetItem(
                quantity_text
            )

            quantity_item.setTextAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            self.cart_table.setItem(
                row, 1, quantity_item
            )

            price_item = QTableWidgetItem(
                f"{unit_price:,.2f}"
            )

            price_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )

            self.cart_table.setItem(
                row, 2, price_item
            )

            total_item = QTableWidgetItem(
                f"{line_total:,.2f}"
            )

            total_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )

            self.cart_table.setItem(
                row, 3, total_item
            )

            # RESPONSIVE ACTION BUTTONS

            action_widget = QWidget()

            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(2, 2, 2, 2)
            action_layout.setSpacing(4)

            decrease_button = QPushButton("−")
            decrease_button.setObjectName("quantity")
            decrease_button.setToolTip("Decrease quantity")
            decrease_button.setEnabled(quantity > 1)

            decrease_button.clicked.connect(
                lambda checked=False,
                iid=item["id"],
                qty=quantity:
                self.change_quantity(iid, qty, -1)
            )

            increase_button = QPushButton("+")
            increase_button.setObjectName("quantity")
            increase_button.setToolTip("Increase quantity")

            increase_button.clicked.connect(
                lambda checked=False,
                iid=item["id"],
                qty=quantity:
                self.change_quantity(iid, qty, 1)
            )

            remove_button = QPushButton("Remove")
            remove_button.setObjectName("danger")
            remove_button.setToolTip(
                "Remove product from sale"
            )

            remove_button.clicked.connect(
                lambda checked=False,
                iid=item["id"],
                name=product_name:
                self.remove_cart_item(iid, name)
            )

            action_layout.addWidget(decrease_button)
            action_layout.addWidget(increase_button)
            action_layout.addWidget(remove_button)

            self.cart_table.setCellWidget(
                row, 4, action_widget
            )

            self.cart_table.setRowHeight(row, 54)

        self.subtotal_label.setText(
            f"KSh {self.subtotal:,.2f}"
        )

        self.total_label.setText(
            f"KSh {self.total_amount:,.2f}"
        )

        self.paid_label.setText(
            f"KSh {self.total_paid:,.2f}"
        )

        self.balance_label.setText(
            f"KSh {self.balance:,.2f}"
        )

        self.cart_count_label.setText(
            f"{item_count:g} items"
        )

        self.update_sale_controls()

        # Resize buttons after all cart rows have been created.
        QTimer.singleShot(
            0,
            self.adjust_responsive_layout
        )

    # -------------------------------------------------
    # CHECKOUT
    # -------------------------------------------------

    def complete_sale(self):

        if self.sale_id is None:

            QMessageBox.warning(
                self,
                "Checkout",
                "There is no active sale."
            )

            return

        if not self.cart:

            QMessageBox.warning(
                self,
                "Checkout",
                "Add products before completing the sale."
            )

            return

        if self.processing_checkout:
            return

        self.open_checkout_dialog()

    # -------------------------------------------------
    # PAYMENT DIALOG
    # -------------------------------------------------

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
                color: #172033;
            }

            QLabel#checkout_muted {
                font-size: 12px;
                color: #778399;
            }

            QFrame#balance_card {
                background: #EFF6FF;
                border: 1px solid #DBEAFE;
                border-radius: 10px;
            }

            QLabel#balance_caption {
                color: #64748B;
                font-size: 11px;
                font-weight: bold;
            }

            QLabel#balance_amount {
                color: #1D4ED8;
                font-size: 25px;
                font-weight: bold;
            }

            QLineEdit, QComboBox {
                background: #F8FAFC;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 10px;
                color: #172033;
                min-height: 20px;
            }

            QLineEdit:focus, QComboBox:focus {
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

        subtitle = QLabel(
            f"Sale reference: {self.sale_reference}"
        )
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

        balance_amount = QLabel(
            f"KSh {self.balance:,.2f}"
        )
        balance_amount.setObjectName("balance_amount")

        balance_layout.addWidget(balance_caption)
        balance_layout.addWidget(balance_amount)

        layout.addWidget(balance_card)

        form = QFormLayout()
        form.setSpacing(13)

        method = QComboBox()
        method.addItems([
            "CASH",
            "MPESA",
            "CARD"
        ])

        amount = QLineEdit()
        amount.setPlaceholderText("Enter amount")
        amount.setText(f"{self.balance:.2f}")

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
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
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

        def current_payment_amount():

            raw_amount = (
                amount.text()
                .strip()
                .replace(",", "")
                .replace(" ", "")
            )

            try:
                return Decimal(raw_amount)

            except (
                InvalidOperation,
                TypeError,
                ValueError
            ):
                return Decimal("0")

        def update_payment_button(_value=None):

            if (
                current_payment_amount()
                >= Decimal(str(self.balance))
                - Decimal("0.009")
            ):
                pay_button.setText(
                    "Pay & Complete Sale"
                )
            else:
                pay_button.setText(
                    "Record Partial Payment"
                )

        amount.textChanged.connect(
            update_payment_button
        )

        update_payment_button()

        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout.addWidget(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        payment_amount = current_payment_amount().quantize(
            Decimal("0.01")
        )

        if payment_amount <= Decimal("0"):

            QMessageBox.warning(
                self,
                "Invalid Payment",
                "Enter an amount greater than zero."
            )

            return

        if (
            payment_amount
            > Decimal(str(self.balance))
            + Decimal("0.009")
        ):

            QMessageBox.warning(
                self,
                "Invalid Payment",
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
                    f"Remaining balance: "
                    f"KSh {self.balance:,.2f}\n\n"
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
            self.results_count_label.setText("0 products")
            self.cart_table.setRowCount(0)

            self.sale_label.setText("NO ACTIVE SALE")
            self.sale_label.setStyleSheet("""
                background: #F1F5F9;
                color: #64748B;
                padding: 9px 12px;
                border-radius: 7px;
                font-size: 10px;
                font-weight: 700;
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
