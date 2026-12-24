
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from settings_store import settings_store


# ============================================================
# TIMEZONE CONFIGURATION
# ============================================================

# RA Supermarket uses East Africa Time (UTC+3).
# ZoneInfo provides proper IANA timezone handling.
# Fixed UTC+3 fallback supports Windows installations without tzdata.

try:
    LOCAL_TIMEZONE = ZoneInfo("Africa/Nairobi")
except ZoneInfoNotFoundError:
    LOCAL_TIMEZONE = timezone(
        timedelta(hours=3),
        name="EAT"
    )


# ============================================================
# PAYMENT METHOD LABELS
# ============================================================

PAYMENT_METHOD_LABELS = {
    "CASH": "Cash",
    "MPESA": "M-Pesa",
    "M-PESA": "M-Pesa",
    "CARD": "Card",
    "BANK": "Bank Transfer",
    "CREDIT": "Store Credit",
    "CHEQUE": "Cheque",
}


# ============================================================
# SALE STATUS STYLES
# ============================================================

SALE_STATUS_STYLES = {
    "COMPLETED": ("COMPLETED", "#15803D"),
    "PAID": ("PAID", "#15803D"),
    "OPEN": ("OPEN", "#2563EB"),
    "HELD": ("HELD", "#D97706"),
    "VOIDED": ("VOIDED", "#DC2626"),
    "CANCELLED": ("CANCELLED", "#DC2626"),
    "REFUNDED": ("REFUNDED", "#7C3AED"),
}


# ============================================================
# PURCHASE STATUS STYLES
# ============================================================

PURCHASE_STATUS_STYLES = {
    "RECEIVED": ("RECEIVED", "#15803D"),
    "PARTIAL": ("PARTIAL", "#D97706"),
    "ORDERED": ("ORDERED", "#2563EB"),
    "PENDING": ("PENDING", "#D97706"),
    "DRAFT": ("DRAFT", "#64748B"),
    "CANCELLED": ("CANCELLED", "#DC2626"),
}


# ============================================================
# API RESULT HELPERS
# ============================================================

def extract_results(data):
    if isinstance(data, dict):
        results = data.get("results", [])
        return results if isinstance(results, list) else []

    if isinstance(data, list):
        return data

    return []


def extract_paginated(data):
    if isinstance(data, dict) and "results" in data:

        results = data.get("results", [])
        items = results if isinstance(results, list) else []

        try:
            count = int(data.get("count", len(items)))
        except (TypeError, ValueError):
            count = len(items)

        return (
            items,
            count,
            data.get("next"),
            data.get("previous"),
        )

    if isinstance(data, list):
        return data, len(data), None, None

    return [], 0, None, None


# ============================================================
# DECIMAL AND NUMBER FORMATTING
# ============================================================

def to_decimal(value, default="0"):

    if value is None or value == "":
        return Decimal(default)

    if isinstance(value, Decimal):
        return value

    try:
        cleaned = (
            str(value)
            .strip()
            .replace(",", "")
            .replace(" ", "")
        )

        return Decimal(cleaned) if cleaned else Decimal(default)

    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)


# ============================================================
# CURRENCY FORMATTING
# ============================================================

def format_currency(value, symbol=None):

    prefix = (
        settings_store.currency_symbol
        if symbol is None
        else symbol
    )

    return f"{prefix} {to_decimal(value):,.2f}"


def format_ksh(value):
    return format_currency(value)


def format_money(value):
    return f"{to_decimal(value):,.2f}"


# ============================================================
# QUANTITY FORMATTING
# ============================================================

def format_qty(value, decimals=3):
    return f"{to_decimal(value):,.{decimals}f}"


def format_compact_qty(value):

    number = to_decimal(value).normalize()

    if number == number.to_integral():
        return str(int(number))

    return format(number, "f")


# ============================================================
# DATETIME PARSING AND TIMEZONE CONVERSION
# ============================================================

def _parse_datetime(value):
    """
    Parse API datetime values and convert timezone-aware
    timestamps into Africa/Nairobi.

    Important:
    - UTC timestamps are converted to Nairobi time.
    - Timestamps already containing +03:00 remain unchanged.
    - Naive timestamps are treated as local Nairobi time.
    - Date-only values remain local dates.
    """

    if isinstance(value, datetime):
        parsed = value

    elif isinstance(value, date):
        return datetime(
            value.year,
            value.month,
            value.day,
        )

    elif not value:
        return None

    else:
        text = str(value).strip()

        if not text:
            return None

        # Handle ISO 8601 UTC notation.
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"

        try:
            parsed = datetime.fromisoformat(text)

        except (ValueError, TypeError):
            return None

    # Convert timezone-aware timestamps to Nairobi time.
    if parsed.tzinfo is not None:
        try:
            parsed = parsed.astimezone(LOCAL_TIMEZONE)
        except (ValueError, OverflowError):
            return None

    # Naive timestamps are treated as local time.
    return parsed


# ============================================================
# TIMESTAMP FORMATTING
# ============================================================

def format_timestamp(value):
    """
    Display date and time in Nairobi timezone.

    Example:
    API:      2026-12-24T04:15:01Z
    Display:  2026-12-24 07:15:01
    """

    if not value:
        return "-"

    parsed = _parse_datetime(value)

    if parsed is not None:
        return parsed.strftime("%Y-%m-%d %H:%M:%S")

    return str(value).replace("T", " ")[:19]


# ============================================================
# DATE FORMATTING
# ============================================================

def format_date(value):

    if not value:
        return "-"

    parsed = _parse_datetime(value)

    if parsed is not None:
        return parsed.strftime("%Y-%m-%d")

    return str(value)[:10]


# ============================================================
# TIME FORMATTING
# ============================================================

def format_time(value, include_seconds=False):

    if not value:
        return "-"

    parsed = _parse_datetime(value)

    if parsed is not None:

        return parsed.strftime(
            "%H:%M:%S" if include_seconds else "%H:%M"
        )

    text = str(value).replace("T", " ")

    if " " in text:
        time_part = text.split(" ", 1)[1]

        return (
            time_part[:8]
            if include_seconds
            else time_part[:5]
        )

    return (
        text[:8]
        if include_seconds
        else text[:5]
    )


# ============================================================
# SHORT DATE FORMATTING
# ============================================================

def format_short_date(value):

    if not value:
        return "-"

    parsed = _parse_datetime(value)

    if parsed is not None:
        return parsed.strftime("%b %d")

    return str(value)[:10]


# ============================================================
# STOCK STATUS
# ============================================================

def stock_status(current_stock, reorder_level):

    stock = to_decimal(current_stock)
    reorder = to_decimal(reorder_level)

    if stock <= 0:
        return "OUT OF STOCK", "#DC2626"

    if stock <= reorder:
        return "LOW STOCK", "#D97706"

    return "IN STOCK", "#15803D"


# ============================================================
# ACTIVE STATUS
# ============================================================

def active_status(is_active):

    if is_active:
        return "Active", "#15803D"

    return "Inactive", "#64748B"


# ============================================================
# SALE STATUS
# ============================================================

def sale_status(status):

    key = str(status or "").strip().upper()

    return SALE_STATUS_STYLES.get(
        key,
        (key or "-", "#64748B")
    )


# ============================================================
# PURCHASE STATUS
# ============================================================

def purchase_status(status):

    key = str(status or "").strip().upper()

    return PURCHASE_STATUS_STYLES.get(
        key,
        (key or "-", "#64748B")
    )


# ============================================================
# PAYMENT METHOD
# ============================================================

def payment_method_label(method):

    key = str(method or "").strip().upper()

    return PAYMENT_METHOD_LABELS.get(
        key,
        key.title() if key else "-"
    )


# ============================================================
# CSV EXPORT
# ============================================================

def write_csv(filepath, headers, rows):

    with open(
        filepath,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as handle:

        writer = csv.writer(handle)

        if headers:
            writer.writerow(headers)

        for row in rows:

            writer.writerow([
                "" if cell is None else cell
                for cell in row
            ])
