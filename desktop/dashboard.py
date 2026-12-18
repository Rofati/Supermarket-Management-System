from decimal import Decimal, InvalidOperation

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame, QStackedWidget,
    QMessageBox, QGridLayout
)
from PySide6.QtCore import Qt, Signal, QByteArray, QSize
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

from api_client import api_client
from inventory import InventoryPage
from notifications import Notification
from pos import POSPage
from products import ProductsPage
from suppliers import SuppliersPage
from theme import resource_path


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
            "Reports",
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
    }

    MENU_ICONS = {
        "Overview": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <rect x="3" y="3" width="8" height="8" rx="2"
        fill="none" stroke="white" stroke-width="1.8"/>
        <rect x="13" y="3" width="8" height="5" rx="2"
        fill="none" stroke="white" stroke-width="1.8"/>
        <rect x="13" y="10" width="8" height="11" rx="2"
        fill="none" stroke="white" stroke-width="1.8"/>
        <rect x="3" y="13" width="8" height="8" rx="2"
        fill="none" stroke="white" stroke-width="1.8"/>
        </svg>
        """,

        "Point of Sale": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <rect x="3" y="4" width="18" height="16" rx="2"
        fill="none" stroke="white" stroke-width="1.8"/>
        <path d="M3 9h18M7 14h2m3 0h2m3 0h1M7 17h10"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        </svg>
        """,

        "Products": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="m12 3 9 5-9 5-9-5 9-5Z"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linejoin="round"/>
        <path d="m3 8 9 5 9-5M3 8v9l9 5 9-5V8M12 13v9"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linejoin="round"/>
        </svg>
        """,

        "Inventory": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M3 7h18v13H3zM3 7l2-4h14l2 4"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linejoin="round"/>
        <path d="M9 12h6m-3-3v6"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        </svg>
        """,

        "Purchases": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <circle cx="9" cy="21" r="1" fill="none"
        stroke="white" stroke-width="1.8"/>
        <circle cx="19" cy="21" r="1" fill="none"
        stroke="white" stroke-width="1.8"/>
        <path d="M2 3h2l2.5 12h12L21 7H5"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        """,

        "Suppliers": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <circle cx="9" cy="8" r="3.5" fill="none"
        stroke="white" stroke-width="1.8"/>
        <path d="M2 21c0-3.5 3-6 7-6s7 2.5 7 6"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        <path d="M16 5.5a3.5 3.5 0 0 1 0 7M18 15c2.5 1 4 3 4 6"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        </svg>
        """,

        "Payments": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <rect x="2" y="5" width="20" height="14" rx="2"
        fill="none" stroke="white" stroke-width="1.8"/>
        <path d="M2 10h20M6 15h4"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        </svg>
        """,

        "Expenses": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M4 3h16v18H4z"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linejoin="round"/>
        <path d="M8 8h8M8 12h8M8 16h5"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        </svg>
        """,

        "Employees": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <circle cx="9" cy="8" r="3.5" fill="none"
        stroke="white" stroke-width="1.8"/>
        <path d="M2 21c0-3.5 3-6 7-6s7 2.5 7 6"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        <path d="M17 8h5m-2.5-2.5v5"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        </svg>
        """,

        "Reports": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M3 3v18h18"
        fill="none" stroke="white" stroke-width="1.8"
        stroke-linecap="round"/>
        <path d="M8 16v-5m5 5V6m5 10V9"
        fill="none" stroke="white" stroke-width="2"
        stroke-linecap="round"/>
        </svg>
        """,

        "Settings": """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z"
        fill="none" stroke="white" stroke-width="1.8"/>
        <path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.6
        a8 8 0 0 1-1.7 1l-.3 1.8h-2.8l-.3-1.8
        a8 8 0 0 1-1.7-1l-1.7.6-1.4-2.4 1.4-1.1
        a8 8 0 0 1 0-2l-1.4-1.1 1.4-2.4 1.7.6
        a8 8 0 0 1 1.7-1l.3-1.8h2.8l.3 1.8
        a8 8 0 0 1 1.7 1l1.7-.6 1.4 2.4-1.4 1.1
        a8 8 0 0 1 0 2Z"
        fill="none" stroke="white" stroke-width="1.5"
        stroke-linejoin="round"/>
        </svg>
        """,
    }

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
        self.allowed_pages = self._resolve_allowed_pages()

        self.setObjectName("dashboardRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.setup_ui()
        self.apply_styles()
        self.navigate("Overview")

    def _has_explicit_role_info(self):
        return any(
            key in self.user_data and self.user_data.get(key) is not None
            for key in ("role", "is_superuser", "is_staff")
        )

    def _resolve_allowed_pages(self):
        if not self._has_explicit_role_info():
            return set(self.MENU_ITEMS)
        return set(self.ROLE_PERMISSIONS.get(api_client.role, {"Overview", "Point of Sale"}))

    def create_menu_icon(self, name):
        svg_data = self.MENU_ICONS.get(name)
        if not svg_data:
            return QIcon()

        renderer = QSvgRenderer(QByteArray(svg_data.strip().encode("utf-8")))
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()

        return QIcon(pixmap)

    def setup_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(245)

        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(15, 18, 15, 16)
        sidebar_layout.setSpacing(4)

        brand_header = QHBoxLayout()
        brand_header.setContentsMargins(0, 0, 0, 0)
        brand_header.setSpacing(10)

        logo_path = resource_path("assets/logo.png")
        logo_pixmap = QPixmap(logo_path)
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
        else:
            print(f"[Logo Warning] Could not load sidebar logo: {logo_path}")

        brand_text_layout = QVBoxLayout()
        brand_text_layout.setContentsMargins(0, 0, 0, 0)
        brand_text_layout.setSpacing(2)

        brand = QLabel("RA SUPERMARKET")
        brand.setObjectName("brand")

        subtitle = QLabel("MANAGEMENT SYSTEM")
        subtitle.setObjectName("brandSubtitle")

        brand_text_layout.addWidget(brand)
        brand_text_layout.addWidget(subtitle)
        brand_header.addLayout(brand_text_layout, 1)

        sidebar_layout.addLayout(brand_header)
        sidebar_layout.addSpacing(16)

        menu_label = QLabel("MAIN MENU")
        menu_label.setObjectName("menuLabel")

        sidebar_layout.addWidget(menu_label)
        sidebar_layout.addSpacing(4)

        for item in self.MENU_ITEMS:
            if item not in self.allowed_pages:
                continue

            button = QPushButton(item)
            button.setObjectName("menuButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(38)
            button.setIcon(self.create_menu_icon(item))
            button.setIconSize(QSize(20, 20))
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

        user_caption = QLabel("LOGGED IN AS")
        user_caption.setObjectName("userCaption")
        sidebar_layout.addWidget(user_caption)

        username_label = QLabel(self.username)
        username_label.setObjectName("usernameLabel")
        sidebar_layout.addWidget(username_label)

        if self._has_explicit_role_info():
            role_label = QLabel(api_client.role.upper())
            role_label.setObjectName("roleBadge")
            sidebar_layout.addWidget(role_label)

        logout_button = QPushButton("Logout")
        logout_button.setObjectName("logoutButton")
        logout_button.setCursor(Qt.CursorShape.PointingHandCursor)
        logout_button.clicked.connect(self.logout)

        sidebar_layout.addSpacing(8)
        sidebar_layout.addWidget(logout_button)

        self.content_area = QFrame()
        self.content_area.setObjectName("contentArea")

        content_layout = QVBoxLayout(self.content_area)
        content_layout.setContentsMargins(28, 22, 28, 22)
        content_layout.setSpacing(12)

        self.page_title = QLabel("Overview")
        self.page_title.setObjectName("pageTitle")

        self.page_subtitle = QLabel(
            "Welcome to RA Supermarket Management System"
        )
        self.page_subtitle.setObjectName("pageSubtitle")

        content_layout.addWidget(self.page_title)
        content_layout.addWidget(self.page_subtitle)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pageStack")
        content_layout.addWidget(self.stack, 1)

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.content_area, 1)

    def create_overview_page(self):
        page = QWidget()
        page.setObjectName("pageRoot")

        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(16)

        cards_layout = QGridLayout()
        cards_layout.setSpacing(14)
        cards_layout.setColumnStretch(0, 1)
        cards_layout.setColumnStretch(1, 1)

        card_data = [
            ("total_sales", "TOTAL SALES", "KSh 0.00", "Today's sales"),
            ("total_products", "TOTAL PRODUCTS", "0", "Registered products"),
            ("low_stock", "LOW STOCK ITEMS", "0", "Require attention"),
            ("stock_valuation", "STOCK VALUATION", "KSh 0.00", "Current inventory value"),
        ]

        for index, (key, title, value, description) in enumerate(card_data):
            card = QFrame()
            card.setObjectName("statCard")

            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(18, 16, 18, 16)
            card_layout.setSpacing(6)

            title_label = QLabel(title)
            title_label.setObjectName("statTitle")

            value_label = QLabel(value)
            value_label.setObjectName("statValue")

            description_label = QLabel(description)
            description_label.setObjectName("statDescription")

            card_layout.addWidget(title_label)
            card_layout.addWidget(value_label)
            card_layout.addWidget(description_label)

            self.stat_labels[key] = value_label
            cards_layout.addWidget(card, index // 2, index % 2)

        layout.addLayout(cards_layout)

        sales_card = QFrame()
        sales_card.setObjectName("overviewCard")

        sales_layout = QVBoxLayout(sales_card)
        sales_layout.setContentsMargins(20, 18, 20, 18)

        sales_title = QLabel("Sales Overview")
        sales_title.setObjectName("sectionTitle")

        sales_text = QLabel("Sales performance and trends will appear here.")
        sales_text.setObjectName("placeholderText")

        sales_layout.addWidget(sales_title)
        sales_layout.addSpacing(8)
        sales_layout.addWidget(sales_text)

        layout.addWidget(sales_card)

        actions_card = QFrame()
        actions_card.setObjectName("overviewCard")

        actions_layout = QVBoxLayout(actions_card)
        actions_layout.setContentsMargins(20, 18, 20, 18)

        actions_title = QLabel("Quick Actions")
        actions_title.setObjectName("sectionTitle")

        actions_layout.addWidget(actions_title)
        actions_layout.addSpacing(10)

        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(10)

        quick_actions = [
            ("Open POS", "Point of Sale"),
            ("Manage Products", "Products"),
            ("View Inventory", "Inventory"),
            ("View Reports", "Reports"),
        ]

        for text, page_name in quick_actions:
            if page_name not in self.allowed_pages:
                continue
            button = QPushButton(text)
            button.setObjectName("quickActionButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda checked=False, name=page_name: self.navigate(name)
            )
            buttons_layout.addWidget(button)

        actions_layout.addLayout(buttons_layout)
        layout.addWidget(actions_card)

        activity_card = QFrame()
        activity_card.setObjectName("overviewCard")

        activity_layout = QVBoxLayout(activity_card)
        activity_layout.setContentsMargins(20, 18, 20, 18)

        activity_title = QLabel("Recent Activity")
        activity_title.setObjectName("sectionTitle")

        activity_text = QLabel(
            "Recent transactions and system activities will appear here."
        )
        activity_text.setObjectName("placeholderText")

        activity_layout.addWidget(activity_title)
        activity_layout.addSpacing(8)
        activity_layout.addWidget(activity_text)

        layout.addWidget(activity_card)
        layout.addStretch()

        return page

    def load_overview_stats(self):
        api_client.get(
            "/api/inventory/products/summary/",
            owner=self,
            on_success=self._apply_overview_stats,
        )

    def _apply_overview_stats(self, data):
        if not isinstance(data, dict):
            return

        if "total_products" in self.stat_labels:
            self.stat_labels["total_products"].setText(
                str(data.get("total_products", 0))
            )

        if "low_stock" in self.stat_labels:
            self.stat_labels["low_stock"].setText(
                str(data.get("low_stock", 0))
            )

        if "stock_valuation" in self.stat_labels:
            try:
                valuation = Decimal(str(data.get("stock_valuation", 0)))
                self.stat_labels["stock_valuation"].setText(
                    f"KSh {valuation:,.2f}"
                )
            except (ValueError, TypeError, InvalidOperation):
                pass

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
        description.setObjectName("placeholderText")

        layout.addWidget(title, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(description, alignment=Qt.AlignmentFlag.AlignCenter)

        return page

    def get_or_create_page(self, page_name):
        if page_name in self.pages:
            return self.pages[page_name], False

        if page_name == "Overview":
            page = self.create_overview_page()
        elif page_name == "Point of Sale":
            page = POSPage(token=self.token, username=self.username)
            self.pos_page = page
        elif page_name == "Products":
            page = ProductsPage(token=self.token, username=self.username)
            self.products_page = page
        elif page_name == "Inventory":
            page = InventoryPage(token=self.token, username=self.username)
            self.inventory_page = page
        elif page_name == "Suppliers":
            page = SuppliersPage(token=self.token, username=self.username)
            self.suppliers_page = page
        else:
            page = self.create_placeholder_page(page_name)

        self.stack.addWidget(page)
        self.pages[page_name] = page
        return page, True

    def refresh_page(self, page_name, page, newly_created):
        if page_name == "Overview":
            self.load_overview_stats()
            return

        if newly_created or page_name == "Point of Sale":
            return

        for method_name in (
            "refresh_data",
            "load_products",
            "load_inventory",
            "load_suppliers",
        ):
            refresh_method = getattr(page, method_name, None)
            if callable(refresh_method):
                refresh_method()
                return

    def navigate(self, page_name):
        if page_name not in self.allowed_pages:
            return

        page, newly_created = self.get_or_create_page(page_name)
        self.stack.setCurrentWidget(page)
        self.page_title.setText(page_name)
        self.page_subtitle.setText(
            f"RA Supermarket Management System  /  {page_name}"
        )

        for name, button in self.menu_buttons.items():
            button.setProperty("active", name == page_name)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

        self.refresh_page(page_name, page, newly_created)

    def logout(self):
        reply = Notification.question(
            self,
            "Confirm Logout",
            "Are you sure you want to logout?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.logout_requested.emit()

    def apply_styles(self):
        self.setStyleSheet("""
            QWidget#dashboardRoot, QFrame#contentArea {
                background-color: #F3F6FB;
            }

            QFrame#sidebar {
                background-color: #111D32;
            }

            QFrame#sidebarLogoBadge {
                background-color: #FFFFFF;
                border-radius: 9px;
            }

            QLabel#brand {
                color: #FFFFFF;
                font-size: 15px;
                font-weight: 700;
                letter-spacing: 0.6px;
            }

            QLabel#brandSubtitle {
                color: #94A3B8;
                font-size: 9px;
                letter-spacing: 1.4px;
            }

            QLabel#menuLabel {
                color: #94A3B8;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1px;
            }

            QPushButton#menuButton {
                background-color: transparent;
                color: #CBD5E1;
                border: none;
                border-radius: 7px;
                text-align: left;
                padding-left: 12px;
                font-size: 13px;
                font-weight: 500;
            }

            QPushButton#menuButton:hover {
                background-color: #263B59;
                color: #FFFFFF;
            }

            QPushButton#menuButton[active="true"] {
                background-color: #2563EB;
                color: #FFFFFF;
                font-weight: 700;
            }

            QFrame#sidebarSeparator {
                background-color: #334155;
                max-height: 1px;
                border: none;
            }

            QLabel#userCaption {
                color: #94A3B8;
                font-size: 9px;
                font-weight: 700;
            }

            QLabel#usernameLabel {
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 700;
            }

            QLabel#roleBadge {
                color: #93C5FD;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1px;
            }

            QPushButton#logoutButton {
                background-color: #263B59;
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 11px;
                font-size: 12px;
                font-weight: 600;
            }

            QPushButton#logoutButton:hover {
                background-color: #DC2626;
            }

            QLabel#pageTitle {
                color: #172033;
                font-size: 25px;
                font-weight: 700;
            }

            QLabel#pageSubtitle {
                color: #64748B;
                font-size: 12px;
            }

            QStackedWidget#pageStack {
                background-color: transparent;
                border: none;
            }

            QFrame#statCard, QFrame#overviewCard {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
            }

            QLabel#statTitle {
                color: #64748B;
                font-size: 11px;
                font-weight: 700;
            }

            QLabel#statValue {
                color: #172033;
                font-size: 24px;
                font-weight: 700;
            }

            QLabel#statDescription {
                color: #94A3B8;
                font-size: 11px;
            }

            QLabel#sectionTitle {
                color: #172033;
                font-size: 16px;
                font-weight: 700;
            }

            QLabel#placeholderText {
                color: #64748B;
                font-size: 12px;
            }

            QLabel#placeholderTitle {
                color: #172033;
                font-size: 26px;
                font-weight: 700;
            }

            QPushButton#quickActionButton {
                background-color: #EFF6FF;
                color: #2563EB;
                border: 1px solid #DBEAFE;
                border-radius: 7px;
                padding: 12px 14px;
                font-size: 12px;
                font-weight: 700;
            }

            QPushButton#quickActionButton:hover {
                background-color: #2563EB;
                color: #FFFFFF;
            }
        """)