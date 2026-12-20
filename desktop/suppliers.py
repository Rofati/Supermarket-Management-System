import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import BusyLock, RequestGuard, handle_api_error
from formatters import extract_results
from notifications import Notification
from ui_widgets import (
    DebouncedSearchBar,
    EmptyStateOverlay,
    FormDialog,
    create_table,
    get_selected_row_data,
    make_table_item,
    set_table_rows,
)


DEFAULT_PAGE_SIZE = 25


class _TablePaginationBar(QFrame):
    """Lightweight DRF-compatible pagination footer for supplier tables."""

    page_changed = Signal(int)

    def __init__(self, page_size=DEFAULT_PAGE_SIZE, parent=None):
        super().__init__(parent)
        self.page_size = page_size
        self.current_page = 1
        self.total_pages = 1
        self.total_count = 0

        self.setObjectName("paginationBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("""
            QFrame#paginationBar {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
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
            total_pages = max(1, math.ceil(total / effective_size)) if total > 0 else 1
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
        self.page_label.setText(f"Page {self.current_page} of {total_pages}")
        self.prev_button.setEnabled(has_prev and self.current_page > 1)
        self.next_button.setEnabled(has_next and self.current_page < total_pages)
        self.setVisible(True)

    def _go_prev(self):
        if self.current_page > 1:
            self.page_changed.emit(self.current_page - 1)

    def _go_next(self):
        if self.current_page < self.total_pages:
            self.page_changed.emit(self.current_page + 1)


class SupplierForm(FormDialog):

    def __init__(self, token=None, supplier=None, parent=None):
        self.token = token
        self.supplier = supplier
        self.supplier_id = supplier.get("id") if supplier else None

        super().__init__(
            title="Edit Supplier" if supplier else "Add New Supplier",
            parent=parent,
            submit_text="Update Supplier" if supplier else "Save Supplier",
            busy_text="Saving...",
            width=480,
            subtitle=(
                "Update supplier information."
                if supplier
                else "Enter the supplier's details below."
            ),
        )

        self.setSizeGripEnabled(True)
        self.form_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        self.txt_name = QLineEdit()
        self.txt_contact = QLineEdit()
        self.txt_phone = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_address = QTextEdit()

        for field, placeholder in (
            (self.txt_name, "Enter supplier/business name"),
            (self.txt_contact, "Contact person's name"),
            (self.txt_phone, "Phone number"),
            (self.txt_email, "Email address"),
        ):
            field.setMinimumHeight(40)
            field.setPlaceholderText(placeholder)

        self.txt_address.setMinimumHeight(85)
        self.txt_address.setMaximumHeight(120)
        self.txt_address.setPlaceholderText("Physical address")

        self.add_field("Supplier Name:", self.txt_name)
        self.add_field("Contact Person:", self.txt_contact)
        self.add_field("Phone:", self.txt_phone)
        self.add_field("Email:", self.txt_email)
        self.add_field("Address:", self.txt_address)

        if supplier:
            self.load_supplier_data()

    def load_supplier_data(self):
        self.txt_name.setText(self.supplier.get("name") or "")
        self.txt_contact.setText(self.supplier.get("contact_person") or "")
        self.txt_phone.setText(self.supplier.get("phone") or "")
        self.txt_email.setText(self.supplier.get("email") or "")
        self.txt_address.setPlainText(self.supplier.get("address") or "")

    def on_submit(self):
        name = self.txt_name.text().strip()
        if not name:
            Notification.warning(
                self,
                "Missing Information",
                "Supplier name is required.",
            )
            self.txt_name.setFocus()
            return

        if not self.start_saving():
            return

        payload = {
            "name": name,
            "contact_person": self.txt_contact.text().strip(),
            "phone": self.txt_phone.text().strip(),
            "email": self.txt_email.text().strip(),
            "address": self.txt_address.toPlainText().strip(),
        }

        if self.supplier_id:
            request_fn = api_client.patch
            url = endpoints.supplier_detail(self.supplier_id)
        else:
            request_fn = api_client.post
            url = endpoints.SUPPLIERS

        request_fn(
            url,
            json=payload,
            timeout=15,
            owner=self,
            on_success=self._on_save_success,
            on_error=self.handle_save_error,
            on_finished=self.finish_saving,
        )

    def _on_save_success(self, _data):
        Notification.success(
            self,
            "Supplier updated successfully."
            if self.supplier_id
            else "Supplier saved successfully.",
        )
        self.accept()


class SuppliersPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username
        self.suppliers = []
        self._current_page = 1
        self._raw_response = None
        self._load_guard = RequestGuard()
        self._delete_lock = BusyLock()

        self.setObjectName("pageRoot")
        self.setMinimumSize(820, 520)

        self.setStyleSheet("""
            QFrame#card, QFrame#toolbarCard, QFrame#tableCard {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
            }
            QFrame#card QLabel, QFrame#toolbarCard QLabel, QFrame#tableCard QLabel {
                background-color: transparent;
                border: none;
            }
            QFrame#card QLabel#countBadge {
                background-color: #EFF6FF;
                color: #1D4ED8;
                padding: 5px 11px;
                border-radius: 10px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#tableEditButton {
                background-color: #2563EB;
                color: #FFFFFF;
                padding: 5px 7px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#tableEditButton:hover {
                background-color: #1D4ED8;
            }
            QPushButton#tableDeleteButton {
                background-color: #FEE2E2;
                color: #B91C1C;
                padding: 5px 7px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#tableDeleteButton:hover {
                background-color: #FECACA;
            }
        """)

        self.setup_ui()
        self.load_suppliers()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(12)

        header_card = QFrame()
        header_card.setObjectName("card")
        header_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(16, 10, 16, 10)
        header_layout.setSpacing(12)

        title_section = QVBoxLayout()
        title_section.setSpacing(2)

        title = QLabel("Supplier Directory")
        title.setObjectName("sectionTitle")

        subtitle = QLabel("Manage your suppliers and their contact information.")
        subtitle.setObjectName("muted")

        title_section.addWidget(title)
        title_section.addWidget(subtitle)

        header_layout.addLayout(title_section)
        header_layout.addStretch()

        self.lbl_count_badge = QLabel("0 suppliers")
        self.lbl_count_badge.setObjectName("countBadge")
        header_layout.addWidget(self.lbl_count_badge)

        self.btn_add = QPushButton("+  Add Supplier")
        self.btn_add.setObjectName("primaryButton")
        self.btn_add.setMinimumHeight(40)
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_add.clicked.connect(self.add_supplier)
        header_layout.addWidget(self.btn_add)

        main_layout.addWidget(header_card)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("toolbarCard")
        toolbar_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(14, 12, 14, 12)
        toolbar.setSpacing(10)

        self.txt_search = DebouncedSearchBar(
            placeholder="Search suppliers by name, contact person, phone, email or address...",
            delay_ms=300,
        )
        self.txt_search.setMinimumHeight(40)
        self.txt_search.search_triggered.connect(self._on_search_changed)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setMinimumHeight(40)
        self.btn_refresh.setMinimumWidth(95)
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.load_suppliers)

        toolbar.addWidget(self.txt_search, 1)
        toolbar.addWidget(self.btn_refresh)

        main_layout.addWidget(toolbar_card)

        table_card = QFrame()
        table_card.setObjectName("tableCard")
        table_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(12, 12, 12, 12)
        table_layout.setSpacing(10)

        self.table = create_table(
            [
                "SUPPLIER NAME",
                "CONTACT PERSON",
                "PHONE",
                "EMAIL",
                "ADDRESS",
                "ACTIONS",
            ],
            resize_modes={
                2: QHeaderView.ResizeMode.Fixed,
                5: QHeaderView.ResizeMode.Fixed,
            },
            row_height=54,
        )
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setShowGrid(True)
        self.table.setWordWrap(False)
        self.table.setColumnWidth(2, 145)
        self.table.setColumnWidth(5, 156)
        self.table.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self.empty_state = EmptyStateOverlay(
            self.table,
            title="No suppliers yet",
            subtitle="Click '+ Add Supplier' to register your first vendor.",
        )
        self.empty_state.show_empty()

        table_layout.addWidget(self.table, 1)

        footer_layout = QHBoxLayout()
        self.lbl_count = QLabel("Total suppliers: 0")
        self.lbl_count.setObjectName("statusLabel")
        footer_layout.addWidget(self.lbl_count)
        footer_layout.addStretch()

        table_layout.addLayout(footer_layout)
        main_layout.addWidget(table_card, 1)

        self.pagination = _TablePaginationBar(page_size=DEFAULT_PAGE_SIZE)
        self.pagination.page_changed.connect(self._on_page_changed)
        main_layout.addWidget(self.pagination)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "table"):
            available_width = self.table.viewport().width()
            if available_width > 0:
                if available_width < 700:
                    self.table.setColumnWidth(2, 120)
                    self.table.setColumnWidth(5, 136)
                else:
                    self.table.setColumnWidth(2, 145)
                    self.table.setColumnWidth(5, 156)

    def _on_search_changed(self, _text=None):
        self._current_page = 1
        self.load_suppliers()

    def _on_page_changed(self, page):
        self._current_page = page
        self.load_suppliers()

    def _on_row_double_clicked(self, _row, column):
        if column == 5:
            return
        supplier = get_selected_row_data(self.table)
        if supplier:
            self.edit_supplier(supplier)

    def refresh_data(self):
        self.load_suppliers()

    def load_suppliers(self):
        generation = self._load_guard.next()
        search = self.txt_search.text().strip()
        params = {"page": self._current_page}
        if search:
            params["q"] = search

        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Loading...")

        api_client.get(
            endpoints.SUPPLIERS,
            params=params,
            timeout=15,
            owner=self,
            on_success=lambda result: self._on_suppliers_loaded(generation, result),
            on_error=lambda err: self._on_suppliers_error(generation, err),
            on_finished=lambda: self._on_suppliers_finished(generation),
        )

    def _on_suppliers_loaded(self, generation, result):
        if not self._load_guard.is_current(generation):
            return

        items = extract_results(result)
        if not items and self._current_page > 1:
            self._current_page -= 1
            self.load_suppliers()
            return

        self._raw_response = result
        self.suppliers = items
        self.filter_suppliers()

    def _on_suppliers_error(self, generation, err: APIError):
        if not self._load_guard.is_current(generation):
            return
        handle_api_error(self, "Loading Failed", err)

    def _on_suppliers_finished(self, generation):
        if self._load_guard.is_current(generation):
            self.btn_refresh.setEnabled(True)
            self.btn_refresh.setText("Refresh")

    def filter_suppliers(self, _text=None):
        search_text = self.txt_search.text().strip().lower()

        if not search_text:
            filtered = list(self.suppliers)
        else:
            filtered = [
                supplier for supplier in self.suppliers
                if search_text in " ".join([
                    str(supplier.get("name") or ""),
                    str(supplier.get("contact_person") or ""),
                    str(supplier.get("phone") or ""),
                    str(supplier.get("email") or ""),
                    str(supplier.get("address") or ""),
                ]).lower()
            ]

        self.display_suppliers(filtered, is_filtered=bool(search_text))

    def _create_actions_cell(self, supplier):
        actions_widget = QWidget()
        actions_widget.setStyleSheet("background: transparent;")

        actions_layout = QHBoxLayout(actions_widget)
        actions_layout.setContentsMargins(4, 4, 4, 4)
        actions_layout.setSpacing(5)

        btn_edit = QPushButton("Edit")
        btn_delete = QPushButton("Delete")

        btn_edit.setObjectName("tableEditButton")
        btn_delete.setObjectName("tableDeleteButton")

        for btn, min_width, tip in (
            (btn_edit, 48, "Edit supplier"),
            (btn_delete, 58, "Delete supplier"),
        ):
            btn.setMinimumHeight(30)
            btn.setMinimumWidth(min_width)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.setToolTip(tip)

        btn_edit.clicked.connect(
            lambda checked=False, s=supplier: self.edit_supplier(s)
        )
        btn_delete.clicked.connect(
            lambda checked=False, s=supplier: self.delete_supplier(s)
        )

        actions_layout.addWidget(btn_edit)
        actions_layout.addWidget(btn_delete)
        return actions_widget

    def display_suppliers(self, suppliers, is_filtered=False):
        self.table.clearContents()
        left_align = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        rows = []

        for supplier in suppliers:
            values = [
                supplier.get("name") or "",
                supplier.get("contact_person") or "-",
                supplier.get("phone") or "-",
                supplier.get("email") or "-",
                supplier.get("address") or "-",
            ]
            row_items = []
            for value in values:
                text = str(value)
                item = make_table_item(text, align=left_align)
                item.setToolTip("" if text == "-" else text)
                row_items.append(item)
            row_items.append(make_table_item(""))
            rows.append(row_items)

        set_table_rows(self.table, rows, row_data=suppliers)

        for row, supplier in enumerate(suppliers):
            self.table.setCellWidget(row, 5, self._create_actions_cell(supplier))
            self.table.setRowHeight(row, 54)

        search = self.txt_search.text().strip()
        self.empty_state.set_visible_for_count(
            len(suppliers),
            title="No matching suppliers" if search else "No suppliers yet",
            subtitle=(
                f'Nothing matched "{search}". Try another name, contact, phone, or email.'
                if search
                else "Click '+ Add Supplier' to register your first vendor."
            ),
        )

        self.pagination.update_from_response(
            self._raw_response, self._current_page, len(suppliers)
        )

        shown = len(suppliers)
        if isinstance(self._raw_response, dict) and "count" in self._raw_response:
            total = int(self._raw_response.get("count") or 0)
        else:
            total = len(self.suppliers)

        if is_filtered and shown != total:
            self.lbl_count.setText(f"Showing {shown} of {total} suppliers")
            self.lbl_count_badge.setText(f"{shown} / {total} shown")
        else:
            unit = "supplier" if total == 1 else "suppliers"
            self.lbl_count.setText(f"Total suppliers: {total}")
            self.lbl_count_badge.setText(f"{total} {unit}")

    def add_supplier(self):
        if SupplierForm(self.token, parent=self).exec():
            self._current_page = 1
            self.load_suppliers()

    def edit_supplier(self, supplier):
        if SupplierForm(self.token, supplier=supplier, parent=self).exec():
            self.load_suppliers()

    def delete_supplier(self, supplier):
        if self._delete_lock.is_busy:
            return

        supplier_name = supplier.get("name", "this supplier")
        confirmation = Notification.question(
            self,
            "Confirm Deletion",
            f"Are you sure you want to delete {supplier_name}?\n\n"
            "Products linked to this supplier will remain in the "
            "system, but their supplier association will be cleared.",
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        if not self._delete_lock.start():
            return

        api_client.delete(
            endpoints.supplier_detail(supplier["id"]),
            timeout=15,
            owner=self,
            on_success=self._on_delete_success,
            on_error=self._on_delete_error,
            on_finished=self._delete_lock.finish,
        )

    def _on_delete_success(self, _data):
        Notification.success(
            self,
            "Supplier deleted successfully.",
            title="Deleted",
        )
        self.load_suppliers()

    def _on_delete_error(self, err: APIError):
        handle_api_error(self, "Deletion Failed", err)