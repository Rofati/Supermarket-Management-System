from PySide6.QtCore import QObject, QSettings, Signal


ORG_NAME = "RA Technologies"
APP_NAME = "RA Supermarket"

DEFAULTS = {
    "api/base_url": "http://127.0.0.1:8000",
    "api/timeout": 15,
    "store/name": "RA SUPERMARKET",
    "store/tagline": "Quality Everyday Essentials",
    "store/address": "",
    "store/phone": "",
    "store/tax_pin": "",
    "store/currency": "KSh",
    "receipt/header": "",
    "receipt/footer": "Thank you for shopping with us!",
    "receipt/paper_width_mm": 80,
    "receipt/auto_print": False,
    "receipt/show_preview": True,
    "printer/default_name": "",
    "ui/page_size": 25,
}


class SettingsStore(QObject):

    settings_changed = Signal(str)
    api_url_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings = QSettings(ORG_NAME, APP_NAME)

    @staticmethod
    def normalize_url(url):
        cleaned = str(url or "").strip().rstrip("/")
        if not cleaned:
            return DEFAULTS["api/base_url"]
        if not cleaned.startswith(("http://", "https://")):
            cleaned = f"http://{cleaned}"
        return cleaned

    def get(self, key, default=None):
        fallback = DEFAULTS.get(key) if default is None else default
        value = self._settings.value(key, fallback)
        if value is None:
            return fallback
        return value

    def get_str(self, key, default=None):
        fallback = DEFAULTS.get(key, "") if default is None else default
        value = self.get(key, fallback)
        return str(value) if value is not None else str(fallback)

    def get_int(self, key, default=None):
        fallback = DEFAULTS.get(key, 0) if default is None else default
        value = self.get(key, fallback)
        try:
            return int(value)
        except (TypeError, ValueError):
            return int(fallback)

    def get_bool(self, key, default=None):
        fallback = DEFAULTS.get(key, False) if default is None else default
        value = self.get(key, fallback)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        return str(value).strip().lower() in ("1", "true", "yes", "on")

    def set(self, key, value):
        if key == "api/base_url":
            value = self.normalize_url(value)

        previous_url = self.api_base_url if key == "api/base_url" else None
        self._settings.setValue(key, value)
        self._settings.sync()
        self.settings_changed.emit(key)

        if key == "api/base_url" and value != previous_url:
            self.api_url_changed.emit(value)

    def update(self, values):
        if not values:
            return

        previous_url = self.api_base_url
        for key, value in values.items():
            if key == "api/base_url":
                value = self.normalize_url(value)
            self._settings.setValue(key, value)

        self._settings.sync()
        self.settings_changed.emit("*")

        new_url = self.api_base_url
        if new_url != previous_url:
            self.api_url_changed.emit(new_url)

    def reset_defaults(self):
        previous_url = self.api_base_url
        for key, value in DEFAULTS.items():
            self._settings.setValue(key, value)
        self._settings.sync()
        self.settings_changed.emit("*")

        new_url = self.api_base_url
        if new_url != previous_url:
            self.api_url_changed.emit(new_url)

    def all_settings(self):
        data = {}
        for key, default in DEFAULTS.items():
            if isinstance(default, bool):
                data[key] = self.get_bool(key, default)
            elif isinstance(default, int):
                data[key] = self.get_int(key, default)
            else:
                data[key] = self.get_str(key, default)
        return data

    def store_profile(self):
        return {
            "name": self.get_str("store/name"),
            "tagline": self.get_str("store/tagline"),
            "address": self.get_str("store/address"),
            "phone": self.get_str("store/phone"),
            "tax_pin": self.get_str("store/tax_pin"),
            "currency": self.get_str("store/currency"),
            "header": self.get_str("receipt/header"),
            "footer": self.get_str("receipt/footer"),
            "paper_width_mm": self.get_int("receipt/paper_width_mm"),
            "auto_print": self.get_bool("receipt/auto_print"),
            "show_preview": self.get_bool("receipt/show_preview"),
            "printer_name": self.get_str("printer/default_name"),
        }

    @property
    def api_base_url(self):
        return self.normalize_url(self.get_str("api/base_url"))

    @api_base_url.setter
    def api_base_url(self, url):
        self.set("api/base_url", url)

    @property
    def api_timeout(self):
        return max(3, self.get_int("api/timeout"))

    @property
    def store_name(self):
        return self.get_str("store/name") or "RA SUPERMARKET"

    @property
    def currency_symbol(self):
        return self.get_str("store/currency") or "KSh"

    @property
    def printer_name(self):
        return self.get_str("printer/default_name")

    @property
    def page_size(self):
        return max(5, self.get_int("ui/page_size"))


settings_store = SettingsStore()