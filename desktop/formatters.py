from decimal import Decimal, InvalidOperation


def extract_results(data):
    if isinstance(data, dict):
        results = data.get("results", [])
        return results if isinstance(results, list) else []
    if isinstance(data, list):
        return data
    return []


def to_decimal(value, default="0"):
    if value is None or value == "":
        return Decimal(default)
    if isinstance(value, Decimal):
        return value
    try:
        cleaned = str(value).strip().replace(",", "").replace(" ", "")
        return Decimal(cleaned) if cleaned else Decimal(default)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)


def format_ksh(value):
    return f"KSh {to_decimal(value):,.2f}"


def format_money(value):
    return f"{to_decimal(value):,.2f}"


def format_qty(value, decimals=3):
    return f"{to_decimal(value):,.{decimals}f}"


def format_compact_qty(value):
    number = to_decimal(value).normalize()
    if number == number.to_integral():
        return str(int(number))
    return format(number, "f")


def format_timestamp(value):
    if not value:
        return "-"
    return str(value).replace("T", " ")[:19]


def stock_status(current_stock, reorder_level):
    stock = to_decimal(current_stock)
    reorder = to_decimal(reorder_level)
    if stock <= 0:
        return "OUT OF STOCK", "#DC2626"
    if stock <= reorder:
        return "LOW STOCK", "#D97706"
    return "IN STOCK", "#15803D"


def active_status(is_active):
    if is_active:
        return "Active", "#15803D"
    return "Inactive", "#64748B"