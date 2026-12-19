import math

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from api_client import api_client
from async_helpers import BusyLock, handle_api_error
from formatters import extract_results
from settings_store import settings_store


STATUS_BG_MAP = {
    "#15803D": "#DCFCE7",
    "#059669": "#DCFCE7",
    "#DC2626": "#FEE2E2",
    "#D97706": "#FEF3C7",
    "#2563EB": "#EFF6FF",
    "#7C3AED": "#F3E8FF",
    "#64748B": "#F1F5F9",
}


def create_table(
    headers,
    resize_modes=None,
    row_height=44,
    sortable=False,
    selection_behavior=QAbstractItemView.SelectionBehavior.SelectRows,
    selection_mode=QAbstractItemView.SelectionMode.SingleSelection,
):
    table = QTableWidget()
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setAlternatingRowColors(True)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(selection_behavior)
    table.setSelectionMode(selection_mode)
    table.setSortingEnabled(sortable)
    table.setShowGrid(False)
    table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(row_height)

    header = table.horizontalHeader()
    header.setHighlightSections(False)
    header.setStretchLastSection(False)

    for col in range(len(headers)):
        mode = QHeaderView.ResizeMode.Stretch
        if isinstance(resize_modes, dict) and col in resize_modes:
            mode = resize_modes[col]
        elif isinstance(resize_modes, (list, tuple)) and col < len(resize_modes):
            mode = resize_modes[col]
        header.setSectionResizeMode(col, mode)

    return table


def make_table_item(text, align=None, color=None, bold=False, user_data=None):
    item = QTableWidgetItem("" if text is None else str(text))
    if align is not None:
        item.setTextAlignment(align)
    if color:
        item.setForeground(QColor(color))
    if bold:
        font = item.font()
        font.setBold(True)
        item.setFont(font)
    if user_data is not None:
        item.setData(Qt.ItemDataRole.UserRole, user_data)
    return item


def set_table_rows(table, rows, alignments=None, row_data=None):
    was_sorting = table.isSortingEnabled()
    if was_sorting:
        table.setSortingEnabled(False)

    table.setRowCount(len(rows))
    for row_idx, row_values in enumerate(rows):
        for col_idx, value in enumerate(row_values):
            if isinstance(value, QTableWidgetItem):
                item = value
            else:
                align = None
                if isinstance(alignments, dict):
                    align = alignments.get(col_idx)
                elif isinstance(alignments, (list, tuple)) and col_idx < len(alignments):
                    align = alignments[col_idx]
                item = make_table_item(value, align=align)

            if col_idx == 0 and row_data is not None and row_idx < len(row_data):
                item.setData(Qt.ItemDataRole.UserRole, row_data[row_idx])

            table.setItem(row_idx, col_idx, item)

    if was_sorting:
        table.setSortingEnabled(True)


def get_selected_row_data(table, col=0):
    row = table.currentRow()
    if row < 0:
        return None
    item = table.item(row, col)
    if item is None:
        return None
    return item.data(Qt.ItemDataRole.UserRole)


class StatCard(QFrame):

    clicked = Signal()

    def __init__(
        self,
        title,
        value="0",
        accent_color=None,
        subtitle=None,
        clickable=False,
        parent=None,
    ):
        super().__init__(parent)
        self._clickable = bool(clickable)
        self._pressed = False

        self.setObjectName("statCard")
        self.setProperty("clickable", self._clickable)
        if self._clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("statCardTitle")
        layout.addWidget(self.title_label)

        self.value_label = QLabel(str(value))
        self.value_label.setObjectName("statCardValue")
        if accent_color:
            self.value_label.setStyleSheet(f"color: {accent_color};")
        layout.addWidget(self.value_label)

        self.subtitle_label = None
        if subtitle is not None:
            self.subtitle_label = QLabel(str(subtitle))
            self.subtitle_label.setObjectName("statCardSubtitle")
            layout.addWidget(self.subtitle_label)

    def set_value(self, value):
        self.value_label.setText(str(value))

    def set_subtitle(self, text):
        if self.subtitle_label is None:
            self.subtitle_label = QLabel(str(text))
            self.subtitle_label.setObjectName("statCardSubtitle")
            self.layout().addWidget(self.subtitle_label)
        else:
            self.subtitle_label.setText(str(text))

    def mousePressEvent(self, event):
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if (
            self._clickable
            and self._pressed
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._pressed = False
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        self._pressed = False
        super().mouseReleaseEvent(event)


def create_stat_card(
    title,
    value="0",
    accent_color=None,
    subtitle=None,
    clickable=False,
    on_click=None,
):
    card = StatCard(
        title=title,
        value=value,
        accent_color=accent_color,
        subtitle=subtitle,
        clickable=clickable or callable(on_click),
    )
    if callable(on_click):
        card.clicked.connect(on_click)
    return card, card.value_label


class StatusPill(QLabel):

    def __init__(self, text, color="#2563EB", bg_color=None, parent=None):
        super().__init__(str(text), parent)
        self.setObjectName("statusPill")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_status(text, color, bg_color)

    def set_status(self, text, color="#2563EB", bg_color=None):
        self.setText(str(text))
        fg = str(color or "#2563EB").upper()
        bg = bg_color or STATUS_BG_MAP.get(fg, "#EFF6FF")
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; "
            "border-radius: 10px; padding: 3px 10px; "
            "font-size: 11px; font-weight: 700;"
        )


def make_status_cell(text, color="#2563EB", bg_color=None):
    container = QWidget()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(6, 4, 6, 4)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(StatusPill(text, color=color, bg_color=bg_color))
    return container


class EmptyStateOverlay(QFrame):

    def __init__(
        self,
        target,
        title="No records found",
        subtitle="Try adjusting your search or filters.",
    ):
        host = (
            target.viewport()
            if isinstance(target, QAbstractItemView)
            else target
        )
        super().__init__(host)
        self._host = host
        self._default_title = title
        self._default_subtitle = subtitle

        self.setObjectName("emptyStateOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("emptyStateTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("emptyStateSubtitle")
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setWordWrap(True)

        layout.addWidget(self.title_label)
        layout.addWidget(self.subtitle_label)

        self._host.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched, event):
        if watched is self._host and event.type() == QEvent.Type.Resize:
            self.setGeometry(self._host.rect())
        return super().eventFilter(watched, event)

    def show_empty(self, title=None, subtitle=None):
        self.title_label.setText(
            self._default_title if title is None else str(title)
        )
        sub = self._default_subtitle if subtitle is None else str(subtitle)
        self.subtitle_label.setText(sub)
        self.subtitle_label.setVisible(bool(sub))
        self.setGeometry(self._host.rect())
        self.show()
        self.raise_()

    def show_loading(self, message="Loading records..."):
        self.show_empty(title=message, subtitle="")

    def hide_overlay(self):
        self.hide()

    def set_visible_for_count(self, count, title=None, subtitle=None):
        if count <= 0:
            self.show_empty(title=title, subtitle=subtitle)
        else:
            self.hide_overlay()


class PaginationBar(QFrame):

    page_changed = Signal(int)

    def __init__(self, page_size=None, parent=None):
        super().__init__(parent)
        self.setObjectName("paginationBar")

        self._page = 1
        self._page_size = (
            settings_store.page_size if page_size is None else max(1, int(page_size))
        )
        self._total_count = 0
        self._total_pages = 1

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        self.summary_label = QLabel("Showing 0 records")
        self.summary_label.setObjectName("paginationSummary")
        layout.addWidget(self.summary_label)

        layout.addStretch()

        self.prev_button = QPushButton("Previous")
        self.prev_button.setObjectName("paginationButton")
        self.prev_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_button.setMinimumHeight(32)
        self.prev_button.setMinimumWidth(84)
        self.prev_button.clicked.connect(self._go_prev)

        self.page_label = QLabel("Page 1 of 1")
        self.page_label.setObjectName("paginationPage")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_label.setMinimumWidth(92)

        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("paginationButton")
        self.next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_button.setMinimumHeight(32)
        self.next_button.setMinimumWidth(84)
        self.next_button.clicked.connect(self._go_next)

        layout.addWidget(self.prev_button)
        layout.addWidget(self.page_label)
        layout.addWidget(self.next_button)

        self._refresh_controls(has_prev=False, has_next=False)

    @property
    def current_page(self):
        return self._page

    @property
    def page_size(self):
        return self._page_size

    def set_page_size(self, page_size):
        self._page_size = max(1, int(page_size))

    def reset(self):
        self._page = 1
        self.update_state(1, 0)

    def update_state(
        self,
        page,
        total_count,
        *,
        page_size=None,
        visible_count=None,
        has_next=None,
        has_prev=None,
    ):
        if page_size is not None:
            self._page_size = max(1, int(page_size))

        self._total_count = max(0, int(total_count))
        self._total_pages = max(1, math.ceil(self._total_count / self._page_size))
        self._page = max(1, min(int(page), self._total_pages))

        if self._total_count == 0:
            self.summary_label.setText("Showing 0 records")
        else:
            start = (self._page - 1) * self._page_size + 1
            if visible_count is not None:
                end = min(self._total_count, start + max(0, int(visible_count)) - 1)
            else:
                end = min(self._total_count, self._page * self._page_size)
            self.summary_label.setText(
                f"Showing {start}-{end} of {self._total_count}"
            )

        self.page_label.setText(f"Page {self._page} of {self._total_pages}")

        can_prev = self._page > 1 if has_prev is None else bool(has_prev)
        can_next = (
            self._page < self._total_pages if has_next is None else bool(has_next)
        )
        self._refresh_controls(has_prev=can_prev, has_next=can_next)

    def _refresh_controls(self, has_prev, has_next):
        self.prev_button.setEnabled(has_prev)
        self.next_button.setEnabled(has_next)

    def _go_prev(self):
        if self._page > 1:
            self._page -= 1
            self.page_changed.emit(self._page)

    def _go_next(self):
        if self._page < self._total_pages:
            self._page += 1
            self.page_changed.emit(self._page)


def bind_refresh_shortcut(widget, callback, key_sequence=Qt.Key.Key_F5):
    shortcut = QShortcut(QKeySequence(key_sequence), widget)
    shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    shortcut.activated.connect(callback)
    return shortcut


class DebouncedSearchBar(QLineEdit):

    search_triggered = Signal(str)

    def __init__(self, placeholder="Search...", delay_ms=300, parent=None):
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.setMinimumHeight(38)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self._emit_search)

        self.textChanged.connect(self._on_text_changed)
        self.returnPressed.connect(self.trigger_now)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
            self.trigger_now()
            event.accept()
            return
        super().keyPressEvent(event)

    def _on_text_changed(self, _text):
        self._timer.start()

    def _emit_search(self):
        self.search_triggered.emit(self.text().strip())

    def trigger_now(self):
        self._timer.stop()
        self._emit_search()


def populate_combo(
    combo,
    items,
    label_fn=None,
    value_key="id",
    empty_label=None,
    selected_value=None,
):
    previous_value = (
        selected_value if selected_value is not None else combo.currentData()
    )

    combo.blockSignals(True)
    combo.clear()

    if empty_label is not None:
        combo.addItem(empty_label, None)

    for item in items:
        label = label_fn(item) if callable(label_fn) else str(item.get("name", ""))
        value = item.get(value_key) if isinstance(item, dict) else item
        combo.addItem(label, value)

    if previous_value is not None:
        index = combo.findData(previous_value)
        if index >= 0:
            combo.setCurrentIndex(index)

    combo.blockSignals(False)


def load_combo_options(
    combo,
    endpoint,
    owner=None,
    label_fn=None,
    value_key="id",
    empty_label=None,
    selected_value=None,
    params=None,
    error_title="Load Failed",
    on_loaded=None,
    on_error=None,
):
    def _on_success(data):
        items = extract_results(data)
        populate_combo(
            combo,
            items,
            label_fn=label_fn,
            value_key=value_key,
            empty_label=empty_label,
            selected_value=selected_value,
        )
        if callable(on_loaded):
            on_loaded(items)

    def _on_error(err):
        if callable(on_error):
            on_error(err)
        elif owner is not None:
            handle_api_error(owner, error_title, err)

    api_client.get(
        endpoint,
        params=params,
        owner=owner,
        on_success=_on_success,
        on_error=_on_error,
    )


def load_cell_pixmap(
    table,
    row,
    col,
    url,
    size=36,
    owner=None,
    is_valid_fn=None,
    as_icon=False,
):
    if not url:
        return

    def _apply(pixmap):
        if callable(is_valid_fn) and not is_valid_fn():
            return
        if row >= table.rowCount() or col >= table.columnCount():
            return
        if pixmap is None or pixmap.isNull():
            return

        scaled = pixmap.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        if as_icon:
            item = table.item(row, col)
            if item is None:
                item = QTableWidgetItem()
                table.setItem(row, col, item)
            table.setIconSize(QSize(size, size))
            item.setIcon(QIcon(scaled))
        else:
            label = QLabel()
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setPixmap(scaled)
            table.setCellWidget(row, col, label)

    api_client.get_pixmap(url, owner=owner, on_success=_apply)


class FormDialog(QDialog):

    def __init__(
        self,
        title,
        parent=None,
        submit_text="Save",
        busy_text="Saving...",
        width=460,
        subtitle=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.setModal(True)

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(24, 22, 24, 22)
        self._root_layout.setSpacing(16)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("dialogTitle")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        self.title_label.setFont(title_font)
        self._root_layout.addWidget(self.title_label)

        if subtitle:
            self.subtitle_label = QLabel(subtitle)
            self.subtitle_label.setObjectName("dialogSubtitle")
            self.subtitle_label.setWordWrap(True)
            self._root_layout.addWidget(self.subtitle_label)

        self.form_layout = QFormLayout()
        self.form_layout.setSpacing(12)
        self.form_layout.setLabelAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._root_layout.addLayout(self.form_layout)

        self._button_row = QHBoxLayout()
        self._button_row.setSpacing(10)
        self._button_row.addStretch()

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.setMinimumHeight(38)
        self.cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton(submit_text)
        self.save_button.setObjectName("primaryButton")
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_button.setMinimumHeight(38)
        self.save_button.clicked.connect(self.on_submit)

        self._button_row.addWidget(self.cancel_button)
        self._button_row.addWidget(self.save_button)
        self._root_layout.addLayout(self._button_row)

        self._busy_lock = BusyLock(
            self.save_button,
            busy_text=busy_text,
            widgets=[self.cancel_button],
        )

    def add_field(self, label, widget):
        self.form_layout.addRow(label, widget)
        self._busy_lock._widgets.append(widget)
        return widget

    def insert_above_buttons(self, widget_or_layout):
        index = self._root_layout.count() - 1
        if hasattr(widget_or_layout, "isWidgetType") and widget_or_layout.isWidgetType():
            self._root_layout.insertWidget(index, widget_or_layout)
        else:
            self._root_layout.insertLayout(index, widget_or_layout)

    def start_saving(self):
        return self._busy_lock.start()

    def finish_saving(self):
        self._busy_lock.finish()

    def handle_save_error(self, err, title="Save Failed"):
        handle_api_error(self, title, err)

    def on_submit(self):
        raise NotImplementedError