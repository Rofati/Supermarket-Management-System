import math
from decimal import Decimal

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from formatters import format_currency


def _nice_ceiling(max_value: float, ticks: int = 4) -> float:
    """Round max_value up to a clean axis ceiling divisible by `ticks`."""
    if max_value <= 0:
        return float(ticks * 250)

    raw_step = max_value / ticks
    magnitude = 10 ** math.floor(math.log10(raw_step))
    residual = raw_step / magnitude

    if residual <= 1.0:
        nice_step = 1.0 * magnitude
    elif residual <= 2.0:
        nice_step = 2.0 * magnitude
    elif residual <= 2.5:
        nice_step = 2.5 * magnitude
    elif residual <= 5.0:
        nice_step = 5.0 * magnitude
    else:
        nice_step = 10.0 * magnitude

    return nice_step * ticks


def _compact_axis_value(value: float) -> str:
    """Format Y-axis tick values compactly (e.g. 0, 2.5k, 120k, 1.4M)."""
    abs_val = abs(value)
    if abs_val >= 1_000_000:
        scaled = value / 1_000_000
        return f"{scaled:.0f}M" if scaled.is_integer() else f"{scaled:.1f}M"
    if abs_val >= 1_000:
        scaled = value / 1_000
        return f"{scaled:.0f}k" if scaled.is_integer() else f"{scaled:.1f}k"
    return f"{int(round(value))}"


def _rounded_top_rect_path(rect: QRectF, radius: float) -> QPainterPath:
    """Create a path with rounded top corners and a flat baseline."""
    r = max(0.0, min(radius, rect.width() / 2.0, rect.height()))
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    right = x + w
    bottom = y + h

    path = QPainterPath()
    path.moveTo(x, bottom)
    path.lineTo(x, y + r)
    if r > 0:
        path.quadTo(x, y, x + r, y)
        path.lineTo(right - r, y)
        path.quadTo(right, y, right, y + r)
    else:
        path.lineTo(right, y)
    path.lineTo(right, bottom)
    path.closeSubpath()
    return path


class SalesTrendChart(QWidget):
    """Lightweight custom QPainter 7-day sales bar chart with hover tooltips."""

    bar_clicked = Signal(str, float)

    # Light-slate & primary blue palette matching dashboard cards
    COLOR_GRID = QColor("#E2E8F0")
    COLOR_BASELINE = QColor("#CBD5E1")
    COLOR_AXIS_TEXT = QColor("#64748B")
    COLOR_VALUE_TEXT = QColor("#172033")
    COLOR_EMPTY_TEXT = QColor("#94A3B8")
    COLOR_BAR_TOP = QColor("#3B82F6")
    COLOR_BAR_BOTTOM = QColor("#2563EB")
    COLOR_BAR_HOVER_TOP = QColor("#2563EB")
    COLOR_BAR_HOVER_BOTTOM = QColor("#1D4ED8")
    COLOR_BAR_ZERO = QColor("#E2E8F0")
    COLOR_HOVER_BAND = QColor("#EFF6FF")

    def __init__(self, parent=None, empty_message="No sales data for this period"):
        super().__init__(parent)

        self._points: list[dict] = []
        self._bar_hitboxes: list[tuple[int, QRectF]] = []
        self._hovered_index: int = -1
        self._empty_message = empty_message
        self._tick_count = 4

        self.setObjectName("salesTrendChart")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

    def sizeHint(self) -> QSize:
        return QSize(480, 230)

    def minimumSizeHint(self) -> QSize:
        return QSize(260, 170)

    def set_empty_message(self, message: str) -> None:
        self._empty_message = message
        self.update()

    def clear(self) -> None:
        self._points = []
        self._bar_hitboxes = []
        self._hovered_index = -1
        QToolTip.hideText()
        self.update()

    def set_data(self, data) -> None:
        """
        Accepts a sequence of:
        - (label, value) or (label, value, tooltip_title) tuples
        - dicts with keys like {"label"|"day"|"date", "value"|"total"|"amount"|"sales"}
        """
        normalized: list[dict] = []
        for entry in data or []:
            if isinstance(entry, dict):
                label = str(
                    entry.get("label")
                    or entry.get("day")
                    or entry.get("date")
                    or ""
                )
                raw_val = (
                    entry.get("value")
                    if "value" in entry
                    else entry.get("total", entry.get("amount", entry.get("sales", 0)))
                )
                tooltip_title = str(entry.get("tooltip") or entry.get("date") or label)
            elif isinstance(entry, (tuple, list)) and len(entry) >= 2:
                label = str(entry[0])
                raw_val = entry[1]
                tooltip_title = str(entry[2]) if len(entry) >= 3 else label
            else:
                continue

            try:
                value = float(Decimal(str(raw_val or 0)))
            except Exception:
                value = 0.0

            normalized.append(
                {
                    "label": label,
                    "value": value,
                    "tooltip_title": tooltip_title,
                }
            )

        self._points = normalized
        self._hovered_index = -1
        self.update()

    def _index_at(self, pos: QPointF) -> int:
        for index, rect in self._bar_hitboxes:
            if rect.contains(pos):
                return index
        return -1

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        idx = self._index_at(pos)

        if idx != self._hovered_index:
            self._hovered_index = idx
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if idx >= 0
                else Qt.CursorShape.ArrowCursor
            )
            self.update()

        if idx >= 0:
            point = self._points[idx]
            tip = (
                f"<b>{point['tooltip_title']}</b><br>"
                f"{format_currency(point['value'])}"
            )
            QToolTip.showText(event.globalPosition().toPoint(), tip, self)
        else:
            QToolTip.hideText()

        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hovered_index != -1:
            self._hovered_index = -1
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at(event.position())
            if 0 <= idx < len(self._points):
                point = self._points[idx]
                self.bar_clicked.emit(point["label"], point["value"])
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        self._bar_hitboxes = []
        rect = self.rect()

        if not self._points:
            self._paint_empty_state(painter, rect)
            painter.end()
            return

        axis_font = QFont(self.font())
        axis_font.setPointSize(9)
        axis_font.setWeight(QFont.Weight.Normal)

        value_font = QFont(self.font())
        value_font.setPointSize(9)
        value_font.setWeight(QFont.Weight.DemiBold)

        metrics = QFontMetrics(axis_font)

        max_val = max((p["value"] for p in self._points), default=0.0)
        y_max = _nice_ceiling(max_val, self._tick_count)

        # Measure widest Y-axis label so numbers never clip
        tick_labels = [
            _compact_axis_value(y_max * i / self._tick_count)
            for i in range(self._tick_count + 1)
        ]
        max_tick_w = max(metrics.horizontalAdvance(lbl) for lbl in tick_labels)

        left_pad = max(42, max_tick_w + 14)
        right_pad = 14
        top_pad = 22
        bottom_pad = metrics.height() + 14

        plot_rect = QRectF(
            left_pad,
            top_pad,
            max(10.0, rect.width() - left_pad - right_pad),
            max(10.0, rect.height() - top_pad - bottom_pad),
        )

        # 1. Horizontal grid lines & Y-axis labels
        painter.setFont(axis_font)
        for i in range(self._tick_count + 1):
            ratio = i / self._tick_count
            y = plot_rect.bottom() - ratio * plot_rect.height()

            if i == 0:
                pen = QPen(self.COLOR_BASELINE, 1.0, Qt.PenStyle.SolidLine)
            else:
                pen = QPen(self.COLOR_GRID, 1.0, Qt.PenStyle.DashLine)

            painter.setPen(pen)
            painter.drawLine(
                QPointF(plot_rect.left(), y),
                QPointF(plot_rect.right(), y),
            )

            label_rect = QRectF(
                0,
                y - metrics.height() / 2.0,
                plot_rect.left() - 8,
                metrics.height(),
            )
            painter.setPen(self.COLOR_AXIS_TEXT)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                tick_labels[i],
            )

        # 2. Bars, hover column highlight, and X-axis labels
        count = len(self._points)
        slot_width = plot_rect.width() / count
        bar_width = max(12.0, min(44.0, slot_width * 0.56))

        for i, point in enumerate(self._points):
            slot_left = plot_rect.left() + i * slot_width
            bar_x = slot_left + (slot_width - bar_width) / 2.0
            is_hovered = i == self._hovered_index

            # Full-column hitbox makes hovering effortless even on zero-sale days
            hitbox = QRectF(
                slot_left,
                plot_rect.top(),
                slot_width,
                plot_rect.height() + bottom_pad,
            )
            self._bar_hitboxes.append((i, hitbox))

            if is_hovered:
                band_rect = QRectF(
                    slot_left + 2.0,
                    plot_rect.top(),
                    max(4.0, slot_width - 4.0),
                    plot_rect.height(),
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self.COLOR_HOVER_BAND)
                painter.drawRoundedRect(band_rect, 6.0, 6.0)

            val = max(0.0, point["value"])
            if val > 0 and y_max > 0:
                bar_h = max(4.0, (val / y_max) * plot_rect.height())
                bar_rect = QRectF(
                    bar_x,
                    plot_rect.bottom() - bar_h,
                    bar_width,
                    bar_h,
                )
                gradient = QLinearGradient(
                    bar_rect.left(),
                    bar_rect.top(),
                    bar_rect.left(),
                    bar_rect.bottom(),
                )
                if is_hovered:
                    gradient.setColorAt(0.0, self.COLOR_BAR_HOVER_TOP)
                    gradient.setColorAt(1.0, self.COLOR_BAR_HOVER_BOTTOM)
                else:
                    gradient.setColorAt(0.0, self.COLOR_BAR_TOP)
                    gradient.setColorAt(1.0, self.COLOR_BAR_BOTTOM)

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(gradient)
                painter.drawPath(_rounded_top_rect_path(bar_rect, 6.0))
            else:
                stub_h = 3.0
                bar_rect = QRectF(
                    bar_x,
                    plot_rect.bottom() - stub_h,
                    bar_width,
                    stub_h,
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self.COLOR_BAR_ZERO)
                painter.drawPath(_rounded_top_rect_path(bar_rect, 2.0))

            # Compact value readout above the hovered bar
            if is_hovered:
                painter.setFont(value_font)
                painter.setPen(self.COLOR_VALUE_TEXT)
                val_text = _compact_axis_value(point["value"])
                val_rect = QRectF(
                    slot_left - 6.0,
                    max(0.0, bar_rect.top() - metrics.height() - 4.0),
                    slot_width + 12.0,
                    metrics.height() + 2.0,
                )
                painter.drawText(
                    val_rect,
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                    val_text,
                )

            # X-axis label
            painter.setFont(value_font if is_hovered else axis_font)
            painter.setPen(self.COLOR_VALUE_TEXT if is_hovered else self.COLOR_AXIS_TEXT)
            x_label_rect = QRectF(
                slot_left,
                plot_rect.bottom() + 6.0,
                slot_width,
                metrics.height() + 2.0,
            )
            painter.drawText(
                x_label_rect,
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                point["label"],
            )

        painter.end()

    def _paint_empty_state(self, painter: QPainter, rect: QRectF) -> None:
        font = QFont(self.font())
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(self.COLOR_EMPTY_TEXT)
        painter.drawText(
            rect,
            Qt.AlignmentFlag.AlignCenter,
            self._empty_message,
        )