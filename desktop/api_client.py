from contextlib import ExitStack
from dataclasses import dataclass
import os
from typing import Any, Callable, Optional, Union

import requests
from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QPixmap
from shiboken6 import isValid


DEFAULT_BASE_URL = "http://127.0.0.1:8000"
AUTH_HEADER_PREFIX = "Token"


@dataclass
class APIError:
    kind: str
    title: str
    message: str
    status_code: Optional[int] = None
    payload: Any = None


def _extract_error_message(response: requests.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        text = response.text.strip()
        return text if text and len(text) < 300 else f"Request failed (HTTP {response.status_code})."

    if isinstance(data, dict):
        for key in ("error", "detail", "message"):
            if key in data and data[key]:
                return str(data[key])

        parts = []
        for field, value in data.items():
            label = str(field).replace("_", " ").title()
            if isinstance(value, list) and value:
                parts.append(f"{label}: {', '.join(str(v) for v in value)}")
            elif value:
                parts.append(f"{label}: {value}")
        if parts:
            return "\n".join(parts)

    if isinstance(data, list) and data:
        return "\n".join(str(item) for item in data)

    return f"Request failed (HTTP {response.status_code})."


class _WorkerSignals(QObject):
    success = Signal(object)
    error = Signal(object)
    finished = Signal()


class _APIWorker(QRunnable):

    def __init__(
        self,
        method: str,
        url: str,
        headers: dict,
        params: Optional[dict] = None,
        json_body: Any = None,
        data: Optional[dict] = None,
        file_paths: Optional[dict[str, str]] = None,
        expect_bytes: bool = False,
        timeout: int = 10,
    ):
        super().__init__()
        self.setAutoDelete(False)
        self.signals = _WorkerSignals()
        self.method = method
        self.url = url
        self.headers = headers
        self.params = params
        self.json_body = json_body
        self.data = data
        self.file_paths = file_paths
        self.expect_bytes = expect_bytes
        self.timeout = timeout

    def run(self):
        try:
            with ExitStack() as stack:
                files = None
                if self.file_paths:
                    files = {}
                    for field_name, path in self.file_paths.items():
                        handle = stack.enter_context(open(path, "rb"))
                        files[field_name] = (os.path.basename(path), handle)

                response = requests.request(
                    method=self.method,
                    url=self.url,
                    headers=self.headers,
                    params=self.params,
                    json=self.json_body,
                    data=self.data,
                    files=files,
                    timeout=self.timeout,
                )

            if 200 <= response.status_code < 300:
                if self.expect_bytes:
                    self.signals.success.emit(response.content)
                elif response.status_code == 204 or not response.content.strip():
                    self.signals.success.emit(None)
                else:
                    try:
                        self.signals.success.emit(response.json())
                    except ValueError:
                        self.signals.error.emit(
                            APIError(
                                kind="parse",
                                title="Invalid Server Response",
                                message="The server returned data in an unexpected format.",
                                status_code=response.status_code,
                            )
                        )
            elif response.status_code == 401:
                self.signals.error.emit(
                    APIError(
                        kind="auth",
                        title="Authentication Required",
                        message=_extract_error_message(response),
                        status_code=401,
                    )
                )
            else:
                self.signals.error.emit(
                    APIError(
                        kind="http",
                        title="Request Failed",
                        message=_extract_error_message(response),
                        status_code=response.status_code,
                    )
                )

        except OSError as err:
            self.signals.error.emit(
                APIError(
                    kind="file",
                    title="File Error",
                    message=str(err),
                )
            )
        except requests.exceptions.Timeout:
            self.signals.error.emit(
                APIError(
                    kind="timeout",
                    title="Connection Timeout",
                    message="The server took too long to respond. Please try again.",
                )
            )
        except requests.exceptions.ConnectionError:
            self.signals.error.emit(
                APIError(
                    kind="connection",
                    title="Connection Error",
                    message=(
                        "Cannot connect to the supermarket server.\n\n"
                        "Please ensure the Django server is running and reachable."
                    ),
                )
            )
        except requests.exceptions.RequestException as err:
            self.signals.error.emit(
                APIError(
                    kind="unknown",
                    title="Network Error",
                    message=str(err),
                )
            )
        except Exception as err:
            self.signals.error.emit(
                APIError(
                    kind="unknown",
                    title="System Error",
                    message=str(err),
                )
            )
        finally:
            self.signals.finished.emit()


class _MainThreadDispatcher(QObject):

    def __init__(
        self,
        worker: _APIWorker,
        on_success: Optional[Callable[[Any], None]],
        on_error: Optional[Callable[[APIError], None]],
        on_finished: Optional[Callable[[], None]],
        owner: Optional[QObject],
        on_unauthorized: Optional[Callable[[], None]],
        cleanup: Callable[[], None],
    ):
        super().__init__()
        self.worker = worker
        self.on_success = on_success
        self.on_error = on_error
        self.on_finished = on_finished
        self.owner = owner
        self.on_unauthorized = on_unauthorized
        self.cleanup = cleanup

        worker.signals.success.connect(self._handle_success)
        worker.signals.error.connect(self._handle_error)
        worker.signals.finished.connect(self._handle_finished)

    def _owner_alive(self) -> bool:
        return self.owner is None or isValid(self.owner)

    @Slot(object)
    def _handle_success(self, data):
        if self._owner_alive() and self.on_success:
            self.on_success(data)

    @Slot(object)
    def _handle_error(self, err: APIError):
        if err.kind == "auth" and self.on_unauthorized:
            self.on_unauthorized()
        if self._owner_alive() and self.on_error:
            self.on_error(err)

    @Slot()
    def _handle_finished(self):
        try:
            if self._owner_alive() and self.on_finished:
                self.on_finished()
        finally:
            self.cleanup()


class APIClient(QObject):

    unauthorized = Signal()

    def __init__(self):
        super().__init__()
        self.settings = QSettings("RA Technologies", "RA Supermarket")
        self.thread_pool = QThreadPool.globalInstance()
        self._active_dispatchers: set[_MainThreadDispatcher] = set()
        self._image_cache: dict[tuple[str, Optional[int], Optional[int]], QPixmap] = {}

        self.token: Optional[str] = None
        self.user_data: dict = {}

    @property
    def base_url(self) -> str:
        url = str(self.settings.value("server/base_url", DEFAULT_BASE_URL) or DEFAULT_BASE_URL)
        return url.strip().rstrip("/")

    def set_base_url(self, url: str):
        cleaned = url.strip().rstrip("/")
        if cleaned and not cleaned.startswith(("http://", "https://")):
            cleaned = f"http://{cleaned}"
        self.settings.setValue("server/base_url", cleaned or DEFAULT_BASE_URL)
        self.settings.sync()
        self.clear_image_cache()

    def build_url(self, endpoint: str) -> str:
        if endpoint.startswith(("http://", "https://")):
            return endpoint
        path = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        return f"{self.base_url}{path}"

    def set_session(self, user_data: dict):
        self.user_data = user_data or {}
        raw_token = self.user_data.get("token")
        if raw_token:
            token_text = str(raw_token).strip()
            prefix = f"{AUTH_HEADER_PREFIX} "
            if token_text.startswith(prefix):
                token_text = token_text[len(prefix):].strip()
            self.token = token_text
        else:
            self.token = None

    def clear_session(self):
        self.token = None
        self.user_data = {}
        self.clear_image_cache()

    def clear_image_cache(self):
        self._image_cache.clear()

    @property
    def username(self) -> str:
        return str(self.user_data.get("username", "User"))

    @property
    def role(self) -> str:
        if self.user_data.get("role"):
            return str(self.user_data["role"]).lower()
        if self.user_data.get("is_superuser"):
            return "admin"
        if self.user_data.get("is_staff"):
            return "manager"
        return "cashier"

    def has_role(self, *allowed_roles: str) -> bool:
        normalized = {r.lower() for r in allowed_roles}
        return self.role in normalized

    def _emit_unauthorized(self):
        if self.token is not None:
            self.unauthorized.emit()

    def request(
        self,
        method: str,
        endpoint: str,
        *,
        params: Optional[dict] = None,
        json: Any = None,
        data: Optional[dict] = None,
        file_paths: Optional[dict[str, str]] = None,
        expect_bytes: bool = False,
        auth: bool = True,
        timeout: int = 10,
        owner: Optional[QObject] = None,
        on_success: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[APIError], None]] = None,
        on_finished: Optional[Callable[[], None]] = None,
    ):
        headers = {"Accept": "*/*" if expect_bytes else "application/json"}
        if json is not None and data is None and not file_paths:
            headers["Content-Type"] = "application/json"
        if auth and self.token:
            headers["Authorization"] = f"{AUTH_HEADER_PREFIX} {self.token}"

        worker = _APIWorker(
            method=method.upper(),
            url=self.build_url(endpoint),
            headers=headers,
            params=params,
            json_body=json,
            data=data,
            file_paths=file_paths,
            expect_bytes=expect_bytes,
            timeout=timeout,
        )

        dispatcher_ref = []

        def cleanup():
            if dispatcher_ref:
                self._active_dispatchers.discard(dispatcher_ref[0])

        dispatcher = _MainThreadDispatcher(
            worker=worker,
            on_success=on_success,
            on_error=on_error,
            on_finished=on_finished,
            owner=owner,
            on_unauthorized=self._emit_unauthorized if auth else None,
            cleanup=cleanup,
        )
        dispatcher_ref.append(dispatcher)
        self._active_dispatchers.add(dispatcher)

        self.thread_pool.start(worker)

    def get(self, endpoint: str, **kwargs):
        self.request("GET", endpoint, **kwargs)

    def post(self, endpoint: str, **kwargs):
        self.request("POST", endpoint, **kwargs)

    def put(self, endpoint: str, **kwargs):
        self.request("PUT", endpoint, **kwargs)

    def patch(self, endpoint: str, **kwargs):
        self.request("PATCH", endpoint, **kwargs)

    def delete(self, endpoint: str, **kwargs):
        self.request("DELETE", endpoint, **kwargs)

    def get_bytes(self, endpoint: str, *, auth: bool = False, timeout: int = 10, **kwargs):
        self.request(
            "GET",
            endpoint,
            expect_bytes=True,
            auth=auth,
            timeout=timeout,
            **kwargs,
        )

    def get_pixmap(
        self,
        image_url: str,
        *,
        size: Optional[Union[int, tuple[int, int]]] = None,
        auth: bool = False,
        timeout: int = 10,
        owner: Optional[QObject] = None,
        on_success: Optional[Callable[[QPixmap], None]] = None,
        on_error: Optional[Callable[[APIError], None]] = None,
        on_finished: Optional[Callable[[], None]] = None,
    ):
        if not image_url:
            if on_finished and (owner is None or isValid(owner)):
                on_finished()
            return

        full_url = self.build_url(image_url)
        if isinstance(size, int):
            target_w, target_h = size, size
        elif isinstance(size, tuple) and len(size) == 2:
            target_w, target_h = size
        else:
            target_w, target_h = None, None

        cache_key = (full_url, target_w, target_h)
        cached = self._image_cache.get(cache_key)
        if cached is not None:
            if owner is None or isValid(owner):
                if on_success:
                    on_success(cached)
                if on_finished:
                    on_finished()
            return

        def handle_bytes(raw_bytes: bytes):
            pixmap = QPixmap()
            if not pixmap.loadFromData(raw_bytes) or pixmap.isNull():
                if on_error:
                    on_error(
                        APIError(
                            kind="parse",
                            title="Image Error",
                            message="Could not decode image data.",
                        )
                    )
                return

            if target_w and target_h:
                pixmap = pixmap.scaled(
                    target_w,
                    target_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )

            self._image_cache[cache_key] = pixmap
            if on_success:
                on_success(pixmap)

        self.get_bytes(
            full_url,
            auth=auth,
            timeout=timeout,
            owner=owner,
            on_success=handle_bytes,
            on_error=on_error,
            on_finished=on_finished,
        )


api_client = APIClient()