from api_client import APIError
from notifications import Notification


def handle_api_error(parent, title, err, prefix=None):
    if isinstance(err, APIError):
        if err.kind == "auth":
            return
        message = err.message
    else:
        message = str(err)

    if prefix:
        message = f"{prefix}: {message}"

    Notification.error(parent, title, message)


class RequestGuard:

    def __init__(self):
        self._generation = 0

    def next(self):
        self._generation += 1
        return self._generation

    def invalidate(self):
        self._generation += 1

    def is_current(self, generation):
        return generation == self._generation


class BatchTracker:

    def __init__(self, button=None, idle_text="Refresh", busy_text="Loading...", on_busy_changed=None):
        self._button = button
        self._idle_text = idle_text
        self._busy_text = busy_text
        self._on_busy_changed = on_busy_changed
        self._pending = 0
        self._error_shown = False

    def reset(self):
        self._error_shown = False

    def begin(self):
        was_idle = self._pending == 0
        self._pending += 1
        if was_idle:
            self._apply_busy_state(True)

    def end(self):
        self._pending = max(0, self._pending - 1)
        if self._pending == 0:
            self._apply_busy_state(False)

    def handle_error(self, parent, title, err, prefix=None, is_batch=True):
        if isinstance(err, APIError) and err.kind == "auth":
            return
        if is_batch:
            if self._error_shown:
                return
            self._error_shown = True
        handle_api_error(parent, title, err, prefix=prefix)

    def _apply_busy_state(self, busy):
        if self._button is not None:
            self._button.setEnabled(not busy)
            self._button.setText(self._busy_text if busy else self._idle_text)
        if callable(self._on_busy_changed):
            self._on_busy_changed(busy)


class BusyLock:

    def __init__(self, button=None, busy_text="Saving...", widgets=None):
        self._button = button
        self._busy_text = busy_text
        self._idle_text = button.text() if button is not None else ""
        self._widgets = list(widgets) if widgets else []
        self._busy = False

    @property
    def is_busy(self):
        return self._busy

    def start(self, button=None, busy_text=None):
        if self._busy:
            return False

        if button is not None:
            self._button = button
            self._idle_text = button.text()
        if busy_text is not None:
            self._busy_text = busy_text

        self._busy = True
        self._set_widgets_enabled(False)
        if self._button is not None:
            self._button.setEnabled(False)
            self._button.setText(self._busy_text)
        return True

    def finish(self):
        if not self._busy:
            return
        self._busy = False
        self._set_widgets_enabled(True)
        if self._button is not None:
            self._button.setEnabled(True)
            self._button.setText(self._idle_text)

    def _set_widgets_enabled(self, enabled):
        for widget in self._widgets:
            widget.setEnabled(enabled)