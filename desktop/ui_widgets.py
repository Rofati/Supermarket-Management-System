from PySide6.QtCore import Qt, QSize, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon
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
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from api_client import api_client
from async_helpers import BusyLock, handle_api_error
from formatters import extract_results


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


def create_stat_card(title, value="0", accent_color=None):
    card = QFrame()
    card.setObjectName("statCard")

    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(6)

    title_label = QLabel(title)
    title_label.setObjectName("statCardTitle")

    value_label = QLabel(str(value))
    value_label.setObjectName("statCardValue")
    if accent_color:
        value_label.setStyleSheet(f"color: {accent_color};")

    layout.addWidget(title_label)
    layout.addWidget(value_label)

    return card, value_label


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

    def _on_text_changed(self, _text):
        self._timer.start()

    def _emit_search(self):
        self.search_triggered.emit(self.text().strip())

    def trigger_now(self):
        self._timer.stop()
        self._emit_search()


def populate_combo(combo, items, label_fn=None, value_key="id", empty_label=None, selected_value=None):
    previous_value = selected_value if selected_value is not None else combo.currentData()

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