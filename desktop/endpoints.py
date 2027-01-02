
AUTH_BASE = "/api/auth/"
AUTH_LOGIN = f"{AUTH_BASE}login/"
LOGIN = AUTH_LOGIN
AUTH_LOGOUT = f"{AUTH_BASE}logout/"
AUTH_ME = f"{AUTH_BASE}me/"
EMPLOYEES = f"{AUTH_BASE}users/"

INVENTORY_BASE = "/api/inventory/"
PRODUCTS = f"{INVENTORY_BASE}products/"
PRODUCTS_SUMMARY = f"{PRODUCTS}summary/"
PRODUCTS_LOW_STOCK = f"{PRODUCTS}low_stock/"
PRODUCTS_OUT_OF_STOCK = f"{PRODUCTS}out_of_stock/"
MOVEMENTS = f"{INVENTORY_BASE}movements/"
CATEGORIES = f"{INVENTORY_BASE}categories/"
SUPPLIERS = f"{INVENTORY_BASE}suppliers/"

POS_BASE = f"{AUTH_BASE}pos/"
POS_PRODUCTS = f"{POS_BASE}products/"
POS_SALES = f"{POS_BASE}sales/"
POS_SALES_SUMMARY = f"{POS_SALES}summary/"
POS_SALES_TREND = f"{POS_SALES}trend/"
POS_PAYMENTS = f"{POS_BASE}payments/"

PURCHASES = "/api/purchases/"

EXPENSES = "/api/expenses/"
EXPENSE_CATEGORIES = f"{EXPENSES}categories/"
EXPENSES_SUMMARY = f"{EXPENSES}summary/"

REPORTS_BASE = "/api/reports/"
REPORTS_DAILY_Z = f"{REPORTS_BASE}daily-z/"
REPORTS_SALES = f"{REPORTS_BASE}sales/"
REPORTS_TOP_PRODUCTS = f"{REPORTS_BASE}top-products/"
REPORTS_INVENTORY_VALUATION = f"{REPORTS_BASE}inventory-valuation/"

API_HEALTH = AUTH_ME


def employee_detail(user_id):
    return f"{EMPLOYEES}{user_id}/"


def employee_toggle_active(user_id):
    return f"{EMPLOYEES}{user_id}/toggle_active/"


def employee_reset_password(user_id):
    return f"{EMPLOYEES}{user_id}/reset_password/"


def product_detail(product_id):
    return f"{PRODUCTS}{product_id}/"


def product_adjust_stock(product_id):
    return f"{PRODUCTS}{product_id}/adjust_stock/"


def category_detail(category_id):
    return f"{CATEGORIES}{category_id}/"


def supplier_detail(supplier_id):
    return f"{SUPPLIERS}{supplier_id}/"


def pos_sale_detail(sale_id):
    return f"{POS_SALES}{sale_id}/"


def pos_sale_items(sale_id):
    return f"{POS_SALES}{sale_id}/items/"


def pos_sale_item_detail(sale_id, item_id):
    return f"{POS_SALES}{sale_id}/items/{item_id}/"


def pos_sale_payments(sale_id):
    return f"{POS_SALES}{sale_id}/payments/"


def pos_sale_complete(sale_id):
    return f"{POS_SALES}{sale_id}/complete/"


def pos_sale_void(sale_id):
    return f"{POS_SALES}{sale_id}/void/"


def pos_sale_hold(sale_id):
    return f"{POS_SALES}{sale_id}/hold/"


def pos_sale_resume(sale_id):
    return f"{POS_SALES}{sale_id}/resume/"


def pos_sale_receipt(sale_id):
    return f"{POS_SALES}{sale_id}/receipt/"


def purchase_detail(purchase_id):
    return f"{PURCHASES}{purchase_id}/"


def purchase_receive(purchase_id):
    return f"{PURCHASES}{purchase_id}/receive/"


def purchase_cancel(purchase_id):
    return f"{PURCHASES}{purchase_id}/cancel/"


def expense_detail(expense_id):
    return f"{EXPENSES}{expense_id}/"
