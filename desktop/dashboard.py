from datetime import date, datetime, timedelta
import importlib
import inspect
import traceback

from PySide6.QtCore import QByteArray, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import endpoints
from api_client import api_client
from async_helpers import RequestGuard
from formatters import (
    extract_results,
    format_currency,
    format_timestamp,
    sale_status,
)
from inventory import InventoryPage
from notifications import Notification
from pos import POSPage
from products import ProductsPage
from settings_store import settings_store
from suppliers import SuppliersPage
from theme import resource_path
from ui_widgets import (
    EmptyStateOverlay,
    bind_refresh_shortcut,
    create_stat_card,
    create_table,
    make_status_cell,
    make_table_item,
    set_table_rows,
)


SVG_TEMPLATE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
    '<g fill="none" stroke="white" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round">{body}</g>'
    "</svg>"
)

RIGHT_ALIGN = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
LEFT_ALIGN = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
CENTER_ALIGN = Qt.AlignmentFlag.AlignCenter

EXCLUDED_SALE_STATUSES = {
    "OPEN",
    "VOID",
    "VOIDED",
    "CANCELLED",
    "CANCELED",
    "REFUNDED",
}


def _load_sales_chart_class():
    for module_name in ("charts", "chart"):
        try:
            mod = importlib.import_module(module_name)
        except ImportError:
            continue

        for class_name in ("SalesTrendChart", "BarChartWidget"):
            cls = getattr(mod, class_name, None)
            if cls is not None:
                return cls

    return None


def _parse_local_date(raw_value):
    if not raw_value:
        return None

    if isinstance(raw_value, datetime):
        dt = raw_value
        return dt.astimezone().date() if dt.tzinfo else dt.date()

    if isinstance(raw_value, date):
        return raw_value

    text = str(raw_value).strip()
    if not text:
        return None

    try:
        iso_text = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(iso_text)
        return dt.astimezone().date() if dt.tzinfo else dt.date()
    except ValueError:
        pass

    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _sale_product_names(sale):
    if not isinstance(sale, dict):
        return "Product details unavailable"

    direct_names = (
        sale.get("product_names")
        or sale.get("products_summary")
        or sale.get("product_summary")
    )

    if isinstance(direct_names, str) and direct_names.strip():
        return direct_names.strip()

    line_items = (
        sale.get("items")
        or sale.get("sale_items")
        or sale.get("lines")
        or sale.get("products")
        or []
    )

    if isinstance(line_items, dict):
        line_items = (
            line_items.get("results")
            or line_items.get("items")
            or []
        )

    names = []

    if isinstance(line_items, (list, tuple)):
        for line in line_items:
            if isinstance(line, str):
                name = line.strip()
                quantity = None

            elif isinstance(line, dict):
                product = line.get("product")

                if isinstance(product, dict):
                    name = (
                        product.get("name")
                        or product.get("product_name")
                        or product.get("title")
                        or ""
                    )
                elif isinstance(product, str):
                    name = product
                else:
                    name = ""

                name = (
                    line.get("product_name")
                    or line.get("name")
                    or line.get("title")
                    or name
                )

                quantity = (
                    line.get("quantity")
                    or line.get("qty")
                    or line.get("sold_quantity")
                )

            else:
                continue

            name = str(name or "").strip()

            if not name:
                continue

            if quantity not in (None, "", 0, "0", 1, "1"):
                names.append(f"{quantity} × {name}")
            else:
                names.append(name)

    if names:
        return ", ".join(names)

    return "Product details unavailable"


class DashboardWindow(QWidget):

    logout_requested = Signal()

    MENU_ITEMS = [
        "Overview",
        "Point of Sale",
        "Products",
        "Inventory",
        "Purchases",
        "Suppliers",
        "Payments",
        "Expenses",
        "Employees",
        "Reports",
        "Settings",
    ]

    ROLE_PERMISSIONS = {
        "admin": set(MENU_ITEMS),

        "manager": {
            "Overview",
            "Point of Sale",
            "Products",
            "Inventory",
            "Purchases",
            "Suppliers",
            "Payments",
            "Expenses",
            "Employees",
            "Reports",
        },

        "inventory": {
            "Overview",
            "Products",
            "Inventory",
            "Purchases",
            "Suppliers",
        },

        "storekeeper": {
            "Overview",
            "Products",
            "Inventory",
            "Purchases",
            "Suppliers",
        },

        "cashier": {
            "Overview",
            "Point of Sale",
        },

        "accountant": {
            "Overview",
            "Payments",
            "Expenses",
            "Reports",
        },
    }

    PAGE_REGISTRY = {
        "Point of Sale": (POSPage, "pos_page", None),
        "Products": (ProductsPage, "products_page", "load_products"),
        "Inventory": (InventoryPage, "inventory_page", "load_inventory"),
        "Suppliers": (SuppliersPage, "suppliers_page", "load_suppliers"),
    }

    OPTIONAL_PAGES = {
        "Purchases": (
            "purchases",
            "PurchasesPage",
            "purchases_page",
            "load_purchases",
        ),
        "Payments": (
            "payments",
            "PaymentsPage",
            "payments_page",
            "load_all",
        ),
        "Expenses": (
            "expenses",
            "ExpensesPage",
            "expenses_page",
            "load_expenses",
        ),
        "Employees": (
            "employees",
            "EmployeesPage",
            "employees_page",
            "load_employees",
        ),
        "Reports": (
            "reports",
            "ReportsPage",
            "reports_page",
            "load_reports",
        ),
        "Settings": (
            "settings",
            "SettingsPage",
            "settings_page",
            "load_settings",
        ),
    }

    MENU_ICONS = {
        "Overview": (
            '<rect x="3" y="3" width="8" height="8" rx="2"/>'
            '<rect x="13" y="3" width="8" height="5" rx="2"/>'
            '<rect x="13" y="10" width="8" height="11" rx="2"/>'
            '<rect x="3" y="13" width="8" height="8" rx="2"/>'
        ),
        "Point of Sale": (
            '<rect x="3" y="4" width="18" height="16" rx="2"/>'
            '<path d="M3 9h18M7 14h2m3 0h2m3 0h1M7 17h10"/>'
        ),
        "Products": (
            '<path d="m12 3 9 5-9 5-9-5 9-5Z"/>'
            '<path d="m3 8 9 5 9-5M3 8v9l9 5 9-5V8M12 13v9"/>'
        ),
        "Inventory": (
            '<path d="M3 7h18v13H3zM3 7l2-4h14l2 4"/>'
            '<path d="M9 12h6m-3-3v6"/>'
        ),
        "Purchases": (
            '<circle cx="9" cy="21" r="1"/>'
            '<circle cx="19" cy="21" r="1"/>'
            '<path d="M2 3h2l2.5 12h12L21 7H5"/>'
        ),
        "Suppliers": (
            '<circle cx="9" cy="8" r="3.5"/>'
            '<path d="M2 21c0-3.5 3-6 7-6s7 2.5 7 6"/>'
            '<path d="M16 5.5a3.5 3.5 0 0 1 0 7M18 15c2.5 1 4 3 4 6"/>'
        ),
        "Payments": (
            '<rect x="2" y="5" width="20" height="14" rx="2"/>'
            '<path d="M2 10h20M6 15h4"/>'
        ),
        "Expenses": (
            '<path d="M4 3h16v18H4z"/>'
            '<path d="M8 8h8M8 12h8M8 16h5"/>'
        ),
        "Employees": (
            '<circle cx="9" cy="8" r="3.5"/>'
            '<path d="M2 21c0-3.5 3-6 7-6s7 2.5 7 6"/>'
            '<path d="M17 8h5m-2.5-2.5v5"/>'
        ),
        "Reports": (
            '<path d="M3 3v18h18"/>'
            '<path d="M8 16v-5m5 5V6m5 10V9" stroke-width="2"/>'
        ),
        "Settings": (
            '<path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z"/>'
            '<path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.6'
            "a8 8 0 0 1-1.7 1l-.3 1.8h-2.8l-.3-1.8"
            "a8 8 0 0 1-1.7-1l-1.7.6-1.4-2.4 1.4-1.1"
            "a8 8 0 0 1 0-2l-1.4-1.1 1.4-2.4 1.7.6"
            "a8 8 0 0 1 1.7-1l.3-1.8h2.8l.3 1.8"
            'a8 8 0 0 1 1.7 1l1.7-.6 1.4 2.4-1.4 1.1'
            'a8 8 0 0 1 0 2Z" stroke-width="1.5"/>'
        ),
    }

    OVERVIEW_CARDS = [
        (
            "total_sales",
            "TOTAL SALES",
            "KSh 0.00",
            "Today's sales",
            "Point of Sale",
            "#2563EB",
        ),
        (
            "total_products",
            "TOTAL PRODUCTS",
            "0",
            "Registered products",
            "Products",
            "#7C3AED",
        ),
        (
            "low_stock",
            "LOW STOCK ITEMS",
            "0",
            "Require attention",
            "Inventory",
            "#D97706",
        ),
        (
            "stock_valuation",
            "STOCK VALUATION",
            "KSh 0.00",
            "Current inventory value",
            "Inventory",
            "#059669",
        ),
    ]

    QUICK_ACTIONS = [
        ("Open POS", "Point of Sale"),
        ("Manage Products", "Products"),
        ("View Inventory", "Inventory"),
        ("View Reports", "Reports"),
    ]

    def __init__(self, user_data, parent=None):
        super().__init__(parent)

        self.user_data = user_data or {}

        if self.user_data:
            api_client.set_session(self.user_data)

        self.token = api_client.token
        self.username = api_client.username

        self.pages = {}
        self.menu_buttons = {}
        self.stat_labels = {}

        self._current_page_name = "Overview"

        self._stats_guard = RequestGuard()
        self._sales_guard = RequestGuard()
        self._sales_summary_guard = RequestGuard()
        self._sales_trend_guard = RequestGuard()

        self._server_today_sales_received = False
        self._server_sales_trend_received = False

        self.sales_chart = None

        self.overview_cards = []
        self.quick_action_buttons = []
        self.overview_cards_layout = None
        self.quick_actions_layout = None

        self.allowed_pages = self._resolve_allowed_pages()

        self.setObjectName("dashboardRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.setup_ui()
        self.apply_styles()

        bind_refresh_shortcut(self, self.refresh_current_page)
        self.navigate("Overview")

    def _has_explicit_role_info(self):
        return any(
            key in self.user_data and self.user_data.get(key) is not None
            for key in ("role", "is_superuser", "is_staff")
        )

    def _resolve_allowed_pages(self):
        if not self._has_explicit_role_info():
            return set(self.MENU_ITEMS)

        return set(
            self.ROLE_PERMISSIONS.get(
                api_client.role,
                {"Overview", "Point of Sale"},
            )
        )

    def create_menu_icon(self, name):
        svg_body = self.MENU_ICONS.get(name)

        if not svg_body:
            return QIcon()

        svg_bytes = QByteArray(
            SVG_TEMPLATE.format(body=svg_body).encode("utf-8")
        )

        renderer = QSvgRenderer(svg_bytes)

        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()

        return QIcon(pixmap)

    def _build_sidebar_brand(self):
        brand_header = QHBoxLayout()
        brand_header.setContentsMargins(0, 0, 0, 0)
        brand_header.setSpacing(10)

        logo_pixmap = QPixmap(resource_path("assets/logo.png"))

        if not logo_pixmap.isNull():
            logo_badge = QFrame()
            logo_badge.setObjectName("sidebarLogoBadge")
            logo_badge.setFixedSize(42, 42)

            badge_layout = QVBoxLayout(logo_badge)
            badge_layout.setContentsMargins(4, 4, 4, 4)
            badge_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            logo_label = QLabel()
            logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

            logo_label.setPixmap(
                logo_pixmap.scaled(
                    34,
                    34,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

            badge_layout.addWidget(logo_label)
            brand_header.addWidget(logo_badge)

        brand_text_layout = QVBoxLayout()
        brand_text_layout.setContentsMargins(0, 0, 0, 0)
        brand_text_layout.setSpacing(2)

        self.brand_label = QLabel(settings_store.store_name.upper())
        self.brand_label.setObjectName("brand")

        subtitle = QLabel("MANAGEMENT SYSTEM")
        subtitle.setObjectName("brandSubtitle")

        brand_text_layout.addWidget(self.brand_label)
        brand_text_layout.addWidget(subtitle)

        brand_header.addLayout(brand_text_layout, 1)

        return brand_header

    def setup_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setMinimumWidth(190)
        self.sidebar.setMaximumWidth(245)
        self.sidebar.setFixedWidth(245)

        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(15, 18, 15, 16)
        sidebar_layout.setSpacing(5)

        sidebar_layout.addLayout(self._build_sidebar_brand())
        sidebar_layout.addSpacing(22)

        menu_label = QLabel("WORKSPACE")
        menu_label.setObjectName("menuLabel")

        sidebar_layout.addWidget(menu_label)
        sidebar_layout.addSpacing(7)

        for item in self.MENU_ITEMS:
            if item not in self.allowed_pages:
                continue

            button = QPushButton(item)
            button.setObjectName("menuButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(40)
            button.setIcon(self.create_menu_icon(item))
            button.setIconSize(QSize(19, 19))

            button.clicked.connect(
                lambda checked=False, name=item: self.navigate(name)
            )

            sidebar_layout.addWidget(button)
            self.menu_buttons[item] = button

        sidebar_layout.addStretch()

        separator = QFrame()
        separator.setObjectName("sidebarSeparator")
        separator.setFrameShape(QFrame.Shape.HLine)

        sidebar_layout.addWidget(separator)

        user_caption = QLabel("SIGNED IN AS")
        user_caption.setObjectName("userCaption")

        sidebar_layout.addWidget(user_caption)

        username_label = QLabel(self.username)
        username_label.setObjectName("usernameLabel")
        username_label.setWordWrap(True)

        sidebar_layout.addWidget(username_label)

        if self._has_explicit_role_info():
            role_label = QLabel(api_client.role.upper())
            role_label.setObjectName("roleBadge")
            sidebar_layout.addWidget(role_label)

        logout_button = QPushButton("Logout")
        logout_button.setObjectName("logoutButton")
        logout_button.setCursor(Qt.CursorShape.PointingHandCursor)
        logout_button.clicked.connect(self.logout)

        sidebar_layout.addSpacing(10)
        sidebar_layout.addWidget(logout_button)

        self.content_area = QFrame()
        self.content_area.setObjectName("contentArea")

        self.content_layout = QVBoxLayout(self.content_area)
        self.content_layout.setContentsMargins(28, 22, 28, 22)
        self.content_layout.setSpacing(10)

        self.page_title = QLabel("Overview")
        self.page_title.setObjectName("pageTitle")

        self.page_subtitle = QLabel(
            "Welcome to RA Supermarket Management System"
        )
        self.page_subtitle.setObjectName("pageSubtitle")
        self.page_subtitle.setWordWrap(True)

        self.content_layout.addWidget(self.page_title)
        self.content_layout.addWidget(self.page_subtitle)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pageStack")

        self.content_layout.addWidget(self.stack, 1)

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.content_area, 1)

    def _create_overview_card(self, title, body_text=None):
        card = QFrame()
        card.setObjectName("card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(13)

        title_label = QLabel(title)
        title_label.setObjectName("sectionTitle")

        card_layout.addWidget(title_label)

        if body_text:
            body_label = QLabel(body_text)
            body_label.setObjectName("muted")
            card_layout.addWidget(body_label)

        return card, card_layout

    def _create_welcome_banner(self):
        banner = QFrame()
        banner.setObjectName("welcomeBanner")
        banner.setMinimumHeight(92)

        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(22, 18, 22, 18)
        banner_layout.setSpacing(16)

        welcome_text_layout = QVBoxLayout()
        welcome_text_layout.setContentsMargins(0, 0, 0, 0)
        welcome_text_layout.setSpacing(6)

        display_name = str(self.username or "User").strip()

        welcome_title = QLabel(f"Welcome back, {display_name}")
        welcome_title.setObjectName("welcomeTitle")
        welcome_title.setWordWrap(True)

        welcome_subtitle = QLabel(
            "Here is your store performance at a glance."
        )
        welcome_subtitle.setObjectName("welcomeSubtitle")
        welcome_subtitle.setWordWrap(True)

        welcome_text_layout.addWidget(welcome_title)
        welcome_text_layout.addWidget(welcome_subtitle)

        date_container = QFrame()
        date_container.setObjectName("welcomeDateContainer")

        date_layout = QVBoxLayout(date_container)
        date_layout.setContentsMargins(14, 9, 14, 9)
        date_layout.setSpacing(3)

        today = date.today()

        date_label = QLabel(today.strftime("%A, %d %B"))
        date_label.setObjectName("welcomeDate")
        date_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        year_label = QLabel(today.strftime("%Y"))
        year_label.setObjectName("welcomeYear")
        year_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        date_layout.addWidget(date_label)
        date_layout.addWidget(year_label)

        banner_layout.addLayout(welcome_text_layout, 1)
        banner_layout.addWidget(date_container)

        return banner

    def _open_low_stock_inventory(self):
        self.navigate("Inventory", low_stock_only=True)

    def create_overview_page(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        scroll.setObjectName("overviewScroll")

        page = QWidget()
        page.setObjectName("pageRoot")

        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 6, 12)
        layout.setSpacing(16)

        layout.addWidget(self._create_welcome_banner())

        self.overview_cards_layout = QGridLayout()
        self.overview_cards_layout.setContentsMargins(0, 0, 0, 0)
        self.overview_cards_layout.setHorizontalSpacing(14)
        self.overview_cards_layout.setVerticalSpacing(14)

        for key, title, value, description, target, accent in (
            self.OVERVIEW_CARDS
        ):
            default_val = (
                format_currency(0)
                if key in ("total_sales", "stock_valuation")
                else value
            )

            can_nav = target in self.allowed_pages

            if can_nav and key == "low_stock":
                click_handler = self._open_low_stock_inventory
            elif can_nav:
                click_handler = lambda t=target: self.navigate(t)
            else:
                click_handler = None

            card, value_label = create_stat_card(
                title=title,
                value=default_val,
                accent_color=accent,
                subtitle=description,
                clickable=can_nav,
                on_click=click_handler,
            )

            card.setAttribute(
                Qt.WidgetAttribute.WA_StyledBackground,
                True,
            )

            card_name = card.objectName() or "statCard"
            card.setObjectName(card_name)

            self.stat_labels[key] = value_label
            self.overview_cards.append(card)

        layout.addLayout(self.overview_cards_layout)

        sales_card, sales_layout = self._create_overview_card(
            "Sales Performance"
        )

        sales_card.setObjectName("salesPerformanceCard")

        chart_cls = _load_sales_chart_class()

        if chart_cls is not None:
            self.sales_chart = chart_cls(parent=sales_card)
            self.sales_chart.setMinimumHeight(210)

            if (
                hasattr(self.sales_chart, "bar_clicked")
                and "Payments" in self.allowed_pages
            ):
                self.sales_chart.bar_clicked.connect(
                    lambda _label, _val: self.navigate("Payments")
                )

            sales_layout.addWidget(self.sales_chart)

        else:
            placeholder = QLabel(
                "Sales performance and trends will appear here."
            )
            placeholder.setObjectName("muted")
            placeholder.setWordWrap(True)

            sales_layout.addWidget(placeholder)

        layout.addWidget(sales_card)

        actions_card, actions_layout = self._create_overview_card(
            "Quick Actions"
        )

        self.quick_actions_layout = QGridLayout()
        self.quick_actions_layout.setContentsMargins(0, 0, 0, 0)
        self.quick_actions_layout.setHorizontalSpacing(10)
        self.quick_actions_layout.setVerticalSpacing(10)

        for text, page_name in self.QUICK_ACTIONS:
            if page_name not in self.allowed_pages:
                continue

            button = QPushButton(text)
            button.setObjectName("quickActionButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(46)

            button.clicked.connect(
                lambda checked=False, name=page_name: self.navigate(name)
            )

            self.quick_action_buttons.append(button)

        actions_layout.addLayout(self.quick_actions_layout)
        layout.addWidget(actions_card)

        activity_card, activity_layout = self._create_overview_card(
            "Recent Activity"
        )

        self.activity_table = create_table(
            ["PRODUCT", "CASHIER", "TOTAL", "STATUS", "DATE"],
            resize_modes={
                0: QHeaderView.ResizeMode.Stretch,
                1: QHeaderView.ResizeMode.ResizeToContents,
                2: QHeaderView.ResizeMode.Fixed,
                3: QHeaderView.ResizeMode.Fixed,
                4: QHeaderView.ResizeMode.Fixed,
            },
            row_height=46,
        )

        activity_header = self.activity_table.horizontalHeader()

        activity_header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )

        activity_header.setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.ResizeToContents,
        )

        activity_header.setSectionResizeMode(
            2,
            QHeaderView.ResizeMode.Fixed,
        )

        activity_header.setSectionResizeMode(
            3,
            QHeaderView.ResizeMode.Fixed,
        )

        activity_header.setSectionResizeMode(
            4,
            QHeaderView.ResizeMode.Fixed,
        )

        self.activity_table.setColumnWidth(2, 140)
        self.activity_table.setColumnWidth(3, 125)
        self.activity_table.setColumnWidth(4, 165)

        activity_header.setMinimumSectionSize(78)
        activity_header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignVCenter
        )

        header_alignments = {
            0: LEFT_ALIGN,
            1: LEFT_ALIGN,
            2: RIGHT_ALIGN,
            3: CENTER_ALIGN,
            4: LEFT_ALIGN,
        }

        for column, alignment in header_alignments.items():
            header_item = self.activity_table.horizontalHeaderItem(column)

            if header_item is not None:
                header_item.setTextAlignment(alignment)

        self.activity_table.verticalHeader().setVisible(False)
        self.activity_table.setAlternatingRowColors(True)
        self.activity_table.setShowGrid(False)
        self.activity_table.setWordWrap(False)
        self.activity_table.setMinimumHeight(205)

        self.activity_table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.activity_table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.activity_empty = EmptyStateOverlay(
            self.activity_table,
            title="No recent sales yet",
            subtitle=(
                "Completed POS transactions will appear here automatically."
            ),
        )

        self.activity_empty.show_empty()

        activity_layout.addWidget(self.activity_table)
        layout.addWidget(activity_card)

        layout.addStretch()

        scroll.setWidget(page)

        self._update_overview_layouts()

        return scroll

    def _clear_grid_layout(self, grid_layout):
        while grid_layout.count():
            item = grid_layout.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.setParent(None)

    def _update_overview_layouts(self):
        if (
            self.overview_cards_layout is None
            or self.quick_actions_layout is None
        ):
            return

        content_width = max(
            320,
            self.content_area.width() - 80,
        )

        if content_width >= 1350:
            card_columns = 4
        elif content_width >= 700:
            card_columns = 2
        else:
            card_columns = 1

        self._clear_grid_layout(self.overview_cards_layout)

        for index, card in enumerate(self.overview_cards):
            row = index // card_columns
            column = index % card_columns

            self.overview_cards_layout.addWidget(
                card,
                row,
                column,
            )

        for column in range(card_columns):
            self.overview_cards_layout.setColumnStretch(column, 1)

        if content_width >= 1050:
            action_columns = 4
        elif content_width >= 570:
            action_columns = 2
        else:
            action_columns = 1

        self._clear_grid_layout(self.quick_actions_layout)

        for index, button in enumerate(self.quick_action_buttons):
            row = index // action_columns
            column = index % action_columns

            self.quick_actions_layout.addWidget(
                button,
                row,
                column,
            )

        for column in range(action_columns):
            self.quick_actions_layout.setColumnStretch(column, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)

        width = self.width()

        if width < 1050:
            sidebar_width = 195
            margins = (16, 15, 16, 15)

        elif width < 1250:
            sidebar_width = 215
            margins = (20, 18, 20, 18)

        else:
            sidebar_width = 245
            margins = (28, 22, 28, 22)

        if self.sidebar.width() != sidebar_width:
            self.sidebar.setFixedWidth(sidebar_width)

        if self.content_layout.contentsMargins() != margins:
            self.content_layout.setContentsMargins(*margins)

        self._update_overview_layouts()

    def load_overview_stats(self):
        self._server_today_sales_received = False
        self._server_sales_trend_received = False

        stats_gen = self._stats_guard.next()

        api_client.get(
            endpoints.PRODUCTS_SUMMARY,
            owner=self,
            on_success=lambda data: self._apply_overview_stats(
                stats_gen,
                data,
            ),
        )

        summary_url = getattr(
            endpoints,
            "POS_SALES_SUMMARY",
            "/api/auth/pos/sales/summary/",
        )

        summary_gen = self._sales_summary_guard.next()

        api_client.get(
            summary_url,
            owner=self,
            on_success=lambda data: self._apply_sales_summary(
                summary_gen,
                data,
            ),
        )

        trend_url = getattr(
            endpoints,
            "POS_SALES_TREND",
            "/api/auth/pos/sales/trend/",
        )

        trend_gen = self._sales_trend_guard.next()

        api_client.get(
            trend_url,
            params={"days": 7},
            owner=self,
            on_success=lambda data: self._apply_sales_trend(
                trend_gen,
                data,
            ),
        )

        sales_gen = self._sales_guard.next()

        api_client.get(
            endpoints.POS_SALES,
            params={"page_size": 100},
            owner=self,
            on_success=lambda data: self._apply_recent_sales(
                sales_gen,
                data,
            ),
            on_error=lambda _err: self._apply_recent_sales(
                sales_gen,
                [],
            ),
        )

    def _apply_overview_stats(self, generation, data):
        if (
            not self._stats_guard.is_current(generation)
            or not isinstance(data, dict)
        ):
            return

        updates = {
            "total_products": str(data.get("total_products", 0)),
            "low_stock": str(data.get("low_stock", 0)),
            "stock_valuation": format_currency(
                data.get("stock_valuation", 0)
            ),
        }

        if (
            not self._server_today_sales_received
            and (
                "today_sales" in data
                or "total_sales" in data
            )
        ):
            self._server_today_sales_received = True

            val = data.get(
                "today_sales",
                data.get("total_sales", 0),
            )

            updates["total_sales"] = format_currency(val)

        for key, text in updates.items():
            label = self.stat_labels.get(key)

            if label is not None:
                label.setText(text)

    def _apply_sales_summary(self, generation, data):
        if (
            not self._sales_summary_guard.is_current(generation)
            or not isinstance(data, dict)
        ):
            return

        if (
            "today_sales" not in data
            and "today_revenue" not in data
        ):
            return

        self._server_today_sales_received = True

        val = data.get(
            "today_sales",
            data.get("today_revenue", 0),
        )

        label = self.stat_labels.get("total_sales")

        if label is not None:
            label.setText(format_currency(val))

    def _apply_sales_trend(self, generation, data):
        if not self._sales_trend_guard.is_current(generation):
            return

        series = extract_results(data)

        if (
            not series
            or self.sales_chart is None
            or not hasattr(self.sales_chart, "set_data")
        ):
            return

        chart_points = []

        for entry in series:
            if not isinstance(entry, dict):
                continue

            day = _parse_local_date(entry.get("date"))

            short_label = (
                day.strftime("%a")
                if day
                else str(entry.get("label") or "")
            )

            tooltip = (
                day.strftime("%a, %d %b %Y")
                if day
                else short_label
            )

            total_val = float(entry.get("total") or 0)

            chart_points.append(
                (short_label, total_val, tooltip)
            )

        if chart_points:
            self._server_sales_trend_received = True
            self.sales_chart.set_data(chart_points)

    def _apply_recent_sales(self, generation, data):
        if not self._sales_guard.is_current(generation):
            return

        sales = extract_results(data)

        today = date.today()

        last_7_days = [
            today - timedelta(days=offset)
            for offset in range(6, -1, -1)
        ]

        daily_totals = {
            day: 0.0
            for day in last_7_days
        }

        rows = []
        statuses = []
        today_total = 0.0

        visible_sales = []

        for sale in sales:
            if not isinstance(sale, dict):
                continue

            cashier = (
                sale.get("cashier_name")
                or sale.get("cashier")
                or "-"
            )

            if isinstance(cashier, dict):
                cashier = (
                    cashier.get("full_name")
                    or cashier.get("username")
                    or cashier.get("name")
                    or "-"
                )

            total_val = float(
                sale.get("total_amount")
                or sale.get("total")
                or 0
            )

            raw_status = str(
                sale.get("status", "COMPLETED")
            )

            status_text, status_color = sale_status(raw_status)

            created = (
                sale.get("completed_at")
                or sale.get("created_at")
                or ""
            )

            if len(visible_sales) < 10:
                product_text = _sale_product_names(sale)

                product_item = make_table_item(
                    product_text,
                    bold=True,
                )

                product_item.setToolTip(product_text)
                product_item.setTextAlignment(LEFT_ALIGN)

                cashier_item = make_table_item(str(cashier))
                cashier_item.setTextAlignment(LEFT_ALIGN)

                total_item = make_table_item(
                    format_currency(total_val),
                    align=RIGHT_ALIGN,
                )

                total_item.setTextAlignment(RIGHT_ALIGN)

                date_item = make_table_item(
                    format_timestamp(created)
                )

                date_item.setTextAlignment(LEFT_ALIGN)

                rows.append(
                    [
                        product_item,
                        cashier_item,
                        total_item,
                        make_table_item(""),
                        date_item,
                    ]
                )

                statuses.append(
                    (status_text, status_color)
                )

                visible_sales.append(sale)

            if raw_status.upper() not in EXCLUDED_SALE_STATUSES:
                sale_day = _parse_local_date(created)

                if sale_day in daily_totals:
                    daily_totals[sale_day] += total_val

                if sale_day == today:
                    today_total += total_val

        set_table_rows(
            self.activity_table,
            rows,
            row_data=visible_sales,
        )

        for row_idx, (status_text, status_color) in enumerate(statuses):
            self.activity_table.setCellWidget(
                row_idx,
                3,
                make_status_cell(
                    status_text,
                    color=status_color,
                ),
            )

        self.activity_empty.set_visible_for_count(
            len(rows),
            title="No recent sales yet",
            subtitle=(
                "Completed POS transactions will appear here automatically."
            ),
        )

        sales_label = self.stat_labels.get("total_sales")

        if (
            sales_label is not None
            and not self._server_today_sales_received
        ):
            sales_label.setText(
                format_currency(today_total)
            )

        if (
            not self._server_sales_trend_received
            and self.sales_chart is not None
            and hasattr(self.sales_chart, "set_data")
        ):
            chart_points = [
                (
                    day.strftime("%a"),
                    daily_totals[day],
                    day.strftime("%a, %d %b %Y"),
                )
                for day in last_7_days
            ]

            self.sales_chart.set_data(chart_points)

    def create_placeholder_page(self, page_name):
        page = QWidget()
        page.setObjectName("pageRoot")

        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel(page_name)
        title.setObjectName("placeholderTitle")

        description = QLabel(
            f"The {page_name} module will be available here."
        )

        description.setObjectName("muted")
        description.setWordWrap(True)

        layout.addWidget(
            title,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        layout.addWidget(
            description,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        return page

    def _instantiate_page(self, page_cls):
        kwargs = {
            "token": self.token,
            "username": self.username,
        }

        try:
            params = inspect.signature(
                page_cls.__init__
            ).parameters

            if (
                "user_data" in params
                or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD
                    for p in params.values()
                )
            ):
                kwargs["user_data"] = self.user_data

        except (TypeError, ValueError):
            pass

        return page_cls(**kwargs)

    def _load_optional_page(self, page_name):
        spec = self.OPTIONAL_PAGES.get(page_name)

        if not spec:
            return None

        module_name, class_name, attr_name, refresh_method = spec

        try:
            mod = importlib.import_module(module_name)
            page_cls = getattr(mod, class_name)

        except ModuleNotFoundError as exc:
            if exc.name == module_name:
                return None

            traceback.print_exc()
            return None

        except Exception:
            traceback.print_exc()
            return None

        self.PAGE_REGISTRY[page_name] = (
            page_cls,
            attr_name,
            refresh_method,
        )

        page = self._instantiate_page(page_cls)
        setattr(self, attr_name, page)

        return page

    def get_or_create_page(self, page_name):
        if page_name in self.pages:
            return self.pages[page_name], False

        if page_name == "Overview":
            page = self.create_overview_page()

        elif page_name in self.PAGE_REGISTRY:
            page_cls, attr_name, _refresh_method = (
                self.PAGE_REGISTRY[page_name]
            )

            page = self._instantiate_page(page_cls)
            setattr(self, attr_name, page)

        else:
            page = (
                self._load_optional_page(page_name)
                or self.create_placeholder_page(page_name)
            )

        self.stack.addWidget(page)
        self.pages[page_name] = page

        return page, True

    def refresh_page(self, page_name, page, newly_created):
        if page_name == "Overview":
            self.load_overview_stats()
            return

        if newly_created:
            return

        entry = self.PAGE_REGISTRY.get(page_name)
        method_name = entry[2] if entry else None

        for candidate in (
            method_name,
            "refresh_data",
        ):
            if not candidate:
                continue

            refresh_method = getattr(
                page,
                candidate,
                None,
            )

            if callable(refresh_method):
                refresh_method()
                return

    def refresh_current_page(self):
        page = self.pages.get(self._current_page_name)

        if page is not None:
            self.refresh_page(
                self._current_page_name,
                page,
                newly_created=False,
            )

    def _apply_page_navigation_options(
        self,
        page_name,
        page,
        options,
    ):
        if not options:
            return False

        if (
            page_name == "Inventory"
            and "low_stock_only" in options
        ):
            low_stock_only = bool(
                options["low_stock_only"]
            )

            for method_name in (
                "set_low_stock_filter",
                "show_low_stock_only",
            ):
                method = getattr(
                    page,
                    method_name,
                    None,
                )

                if callable(method):
                    if method_name == "show_low_stock_only":
                        if low_stock_only:
                            method()
                            return True
                    else:
                        method(low_stock_only)
                        return True

        return False

    def navigate(self, page_name, **options):
        if page_name not in self.allowed_pages:
            return

        self._current_page_name = page_name

        page, newly_created = self.get_or_create_page(
            page_name
        )

        self.stack.setCurrentWidget(page)

        self.page_title.setText(page_name)

        self.page_subtitle.setText(
            f"{settings_store.store_name} Management System  /  "
            f"{page_name}"
        )

        for name, button in self.menu_buttons.items():
            button.setProperty(
                "active",
                name == page_name,
            )

            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

        handled_refresh = self._apply_page_navigation_options(
            page_name,
            page,
            options,
        )

        if not handled_refresh:
            self.refresh_page(
                page_name,
                page,
                newly_created,
            )

    def logout(self):
        reply = Notification.question(
            self,
            "Confirm Logout",
            "Are you sure you want to logout?",
            (
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            ),
            QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.logout_requested.emit()

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget#dashboardRoot {
                background-color: #F3F6FB;
            }

            QFrame#contentArea {
                background-color: #F3F6FB;
                border: none;
            }

            QFrame#sidebar {
                background-color: #14233B;
                border: none;
            }

            QFrame#sidebarLogoBadge {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 11px;
            }

            QLabel#brand {
                color: #FFFFFF;
                font-size: 15px;
                font-weight: 800;
                letter-spacing: 0.5px;
            }

            QLabel#brandSubtitle {
                color: #A8B8CE;
                font-size: 9px;
                font-weight: 600;
                letter-spacing: 1.3px;
            }

            QLabel#menuLabel {
                color: #8FA3BE;
                font-size: 9px;
                font-weight: 800;
                letter-spacing: 1.5px;
                padding-left: 5px;
            }

            QPushButton#menuButton {
                background-color: transparent;
                color: #C5D1E1;
                border: 1px solid transparent;
                border-radius: 9px;
                text-align: left;
                padding-left: 12px;
                padding-right: 8px;
                font-size: 12px;
                font-weight: 600;
            }

            QPushButton#menuButton:hover {
                background-color: #263D5C;
                color: #FFFFFF;
                border: 1px solid #344D70;
            }

            QPushButton#menuButton[active="true"] {
                background-color: #2563EB;
                color: #FFFFFF;
                border: 1px solid #3B82F6;
                font-weight: 700;
            }

            QFrame#sidebarSeparator {
                background-color: #344761;
                max-height: 1px;
                border: none;
                margin-top: 5px;
                margin-bottom: 10px;
            }

            QLabel#userCaption {
                color: #8FA3BE;
                font-size: 9px;
                font-weight: 800;
                letter-spacing: 1.2px;
            }

            QLabel#usernameLabel {
                color: #FFFFFF;
                font-size: 13px;
                font-weight: 700;
            }

            QLabel#roleBadge {
                color: #93C5FD;
                font-size: 9px;
                font-weight: 800;
                letter-spacing: 1.3px;
            }

            QPushButton#logoutButton {
                background-color: #263D5C;
                color: #E2EAF4;
                border: 1px solid #3A506D;
                border-radius: 9px;
                padding: 10px;
                font-size: 11px;
                font-weight: 700;
            }

            QPushButton#logoutButton:hover {
                background-color: #B91C1C;
                border: 1px solid #DC2626;
                color: #FFFFFF;
            }

            QLabel#pageTitle {
                color: #172B46;
                font-size: 24px;
                font-weight: 800;
                padding-bottom: 1px;
            }

            QLabel#pageSubtitle {
                color: #7B8BA1;
                font-size: 11px;
                font-weight: 500;
            }

            QStackedWidget#pageStack {
                background-color: transparent;
                border: none;
            }

            QScrollArea#overviewScroll {
                background-color: transparent;
                border: none;
            }

            QWidget#pageRoot {
                background-color: transparent;
            }

            QFrame#welcomeBanner {
                background-color: #FFFFFF;
                border: 1px solid #DFE8F3;
                border-left: 5px solid #2563EB;
                border-radius: 13px;
            }

            QLabel#welcomeTitle {
                color: #172B46;
                font-size: 17px;
                font-weight: 800;
            }

            QLabel#welcomeSubtitle {
                color: #718198;
                font-size: 11px;
                font-weight: 500;
            }

            QFrame#welcomeDateContainer {
                background-color: #F2F6FC;
                border: 1px solid #E4EBF5;
                border-radius: 9px;
            }

            QLabel#welcomeDate {
                color: #344B69;
                font-size: 10px;
                font-weight: 800;
            }

            QLabel#welcomeYear {
                color: #8292A8;
                font-size: 10px;
                font-weight: 600;
            }

            QFrame#card,
            QFrame#salesPerformanceCard {
                background-color: #FFFFFF;
                border: 1px solid #E1E8F0;
                border-radius: 13px;
            }

            QFrame#card:hover,
            QFrame#salesPerformanceCard:hover {
                border: 1px solid #C9D8EB;
            }

            QFrame#card QLabel,
            QFrame#salesPerformanceCard QLabel {
                background-color: transparent;
                border: none;
            }

            QFrame#statCard {
                background-color: #FFFFFF;
                border: 1px solid #E1E8F0;
                border-radius: 13px;
            }

            QFrame#statCard:hover {
                background-color: #FBFDFF;
                border: 1px solid #93BDF5;
            }

            QFrame#statCard QLabel {
                background-color: transparent;
                border: none;
            }

            QLabel#sectionTitle {
                color: #1B304D;
                font-size: 14px;
                font-weight: 800;
                padding-bottom: 2px;
            }

            QLabel#statTitle {
                color: #74849A;
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 0.6px;
            }

            QLabel#statValue {
                color: #172B46;
                font-size: 25px;
                font-weight: 800;
            }

            QLabel#statDescription {
                color: #8190A4;
                font-size: 10px;
                font-weight: 500;
            }

            QLabel#muted {
                color: #718198;
                font-size: 11px;
            }

            QTableWidget {
                background-color: #FFFFFF;
                alternate-background-color: #F7FAFE;
                color: #263B56;
                border: 1px solid #E3EAF2;
                border-radius: 9px;
                gridline-color: transparent;
                selection-background-color: #E5EFFD;
                selection-color: #17345C;
                padding: 2px;
                outline: none;
            }

            QTableWidget::item {
                padding: 8px 10px;
                border: none;
                border-bottom: 1px solid #EDF2F7;
            }

            QTableWidget::item:selected {
                background-color: #E5EFFD;
                color: #17345C;
            }

            QHeaderView::section {
                background-color: #EDF3FA;
                color: #52657F;
                font-size: 10px;
                font-weight: 800;
                padding: 12px 12px;
                border: none;
                border-bottom: 1px solid #DCE6F1;
            }

            QScrollBar:vertical {
                background-color: #EDF2F7;
                width: 9px;
                margin: 2px;
                border-radius: 4px;
            }

            QScrollBar::handle:vertical {
                background-color: #B8C7D9;
                min-height: 25px;
                border-radius: 4px;
            }

            QScrollBar::handle:vertical:hover {
                background-color: #8FA5BF;
            }

            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0px;
                border: none;
            }

            QScrollBar:horizontal {
                background-color: #EDF2F7;
                height: 9px;
                margin: 2px;
                border-radius: 4px;
            }

            QScrollBar::handle:horizontal {
                background-color: #B8C7D9;
                min-width: 25px;
                border-radius: 4px;
            }

            QScrollBar::handle:horizontal:hover {
                background-color: #8FA5BF;
            }

            QScrollBar::add-line:horizontal,
            QScrollBar::sub-line:horizontal {
                width: 0px;
                border: none;
            }

            QPushButton#quickActionButton {
                background-color: #F0F6FF;
                color: #2457A6;
                border: 1px solid #D6E5F8;
                border-radius: 9px;
                padding: 12px 14px;
                font-size: 11px;
                font-weight: 700;
                text-align: left;
            }

            QPushButton#quickActionButton:hover {
                background-color: #2563EB;
                color: #FFFFFF;
                border: 1px solid #2563EB;
            }

            QPushButton#quickActionButton:pressed {
                background-color: #1D4ED8;
                border: 1px solid #1D4ED8;
            }

            QLabel#placeholderTitle {
                color: #172B46;
                font-size: 25px;
                font-weight: 800;
            }
        """)