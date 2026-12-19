AUTH_BASE = "/api/auth/"
AUTH_LOGIN = f"{AUTH_BASE}login/"
LOGIN = AUTH_LOGIN
AUTH_LOGOUT = f"{AUTH_BASE}logout/"
AUTH_ME = f"{AUTH_BASE}me/"

INVENTORY_BASE = "/api/inventory/"
PRODUCTS = f"{INVENTORY_BASE}products/"
PRODUCTS_SUMMARY = f"{PRODUCTS}summary/"
PRODUCTS_LOW_STOCK = f"{PRODUCTS}low_stock/"
MOVEMENTS = f"{INVENTORY_BASE}movements/"
CATEGORIES = f"{INVENTORY_BASE}categories/"
SUPPLIERS = f"{INVENTORY_BASE}suppliers/"

POS_BASE = f"{AUTH_BASE}pos/"
POS_PRODUCTS = f"{POS_BASE}products/"
POS_SALES = f"{POS_BASE}sales/"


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