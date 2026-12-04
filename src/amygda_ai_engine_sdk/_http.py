"""HTTP plumbing: configuration, retries, error mapping, version checks and the SSE reader.

Nothing in here knows about sessions, datasets or runs. ``HttpTransport`` is the single place
through which every request of the SDK goes, so its rules (which calls are retried, what is
sent in the headers, how an error envelope becomes an exception) live in one file.
"""

from __future__ import annotations

import json
import os
import platform
import re
import time
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

import httpx

from amygda_ai_engine_sdk._version import __version__
from amygda_ai_engine_sdk.errors import (
    ApiError,
    AuthenticationError,
    CompatibilityError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
)

#: The Amygda cloud. Your own installation: set ``AIENGINE_BASE_URL`` (e.g. ``http://localhost:8000``).
DEFAULT_BASE_URL = "https://ai-engine-v2-api-5zahewac6q-nw.a.run.app"
API_KEY_ENV = "AIENGINE_API_KEY"
BASE_URL_ENV = "AIENGINE_BASE_URL"
TIMEOUT_ENV = "AIENGINE_TIMEOUT"
DEFAULT_TIMEOUT = 30.0
UPLOAD_TIMEOUT = 600.0

#: Oldest API contract version this SDK can talk to.
MIN_API_VERSION = "1.0.0"
#: Major version of the HTTP contract this SDK was written for (the ``/v1`` routes).
API_MAJOR = 1

_RETRY_STATUSES = frozenset({502, 503, 504})
_IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "DELETE"})
_UNAUTHENTICATED_PATHS = frozenset({"/v1/health", "/v1/ready", "/v1/version", "/health"})
_BACKOFF_BASE_SECONDS = 0.5
_MAX_RETRY_AFTER_SECONDS = 60.0
_DOWNLOAD_CHUNK = 1 << 16


def parse_version(text: str) -> tuple[int, int, int]:
    """Return the ``(major, minor, patch)`` of a semver-like string; missing parts are 0.

    Pre-release and build suffixes are ignored (``"2.0.0a1"`` → ``(2, 0, 0)``).
    """
    match = re.match(r"\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", text or "")
    if not match:
        raise ValueError(f"not a version: {text!r}")
    major, minor, patch = (int(part) if part else 0 for part in match.groups())
    return major, minor, patch


def check_api_version(api_version: str) -> None:
    """Raise :class:`CompatibilityError` unless ``api_version`` is one this SDK supports."""
    try:
        found = parse_version(api_version)
    except ValueError:
        raise CompatibilityError(
            f"The API reported an unreadable version {api_version!r}; cannot check compatibility."
        ) from None
    if found[0] != API_MAJOR:
        raise CompatibilityError(
            f"The API is version {api_version} (major {found[0]}) but this SDK ({__version__}) "
            f"speaks major {API_MAJOR}. Install the SDK release that matches the API."
        )
    if found < parse_version(MIN_API_VERSION):
        raise CompatibilityError(
            f"The API is version {api_version}, older than the minimum {MIN_API_VERSION} this SDK "
            f"({__version__}) needs. Upgrade the API, or install an older SDK."
        )


def mask_key(api_key: str | None) -> str:
    """Return the displayable prefix of an API key (``aie_Zk3q…``), never the key itself."""
    if not api_key:
        return "<no key>"
    return f"{api_key[:8]}…"


def _new_request_id() -> str:
    return f"sdk_{uuid.uuid4().hex}"


def new_idempotency_key() -> str:
    """Return a fresh ``Idempotency-Key`` value."""
    return f"idem_{uuid.uuid4().hex}"


def error_from_response(response: httpx.Response) -> ApiError | CompatibilityError:
    """Build the exception for an error response from its error envelope."""
    status = response.status_code
    request_id = response.headers.get("X-Request-ID")
    code = "http_error"
    message = response.reason_phrase or f"HTTP {status}"
    details: dict[str, Any] = {}
    try:
        payload = response.json()
    except (ValueError, UnicodeDecodeError):
        payload = None
    envelope = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(envelope, dict):
        code = str(envelope.get("code") or code)
        message = str(envelope.get("message") or message)
        if isinstance(envelope.get("details"), dict):
            details = envelope["details"]
        request_id = envelope.get("request_id") or request_id
    else:
        text = response.text.strip()
        if text:
            message = text[:500]

    if status == 426 and code == "sdk_too_old":
        return CompatibilityError(
            f"The API refuses this SDK version ({__version__}): {message} "
            "Upgrade amygda-ai-engine-sdk."
        )
    if code == "dependency_missing" and details.get("extra"):
        message = f"{message} (missing extra on the server: {details['extra']})"
    if status in (401, 403):
        return AuthenticationError(status, code, message, details, request_id)
    if status == 404:
        return NotFoundError(status, code, message, details, request_id)
    if status == 409:
        return ConflictError(status, code, message, details, request_id)
    if status == 422:
        return ValidationError(status, code, message, details, request_id)
    if status == 429:
        return RateLimitError(
            status, code, message, details, request_id, _retry_after_seconds(response)
        )
    if status >= 500:
        return ServerError(status, code, message, details, request_id)
    return ApiError(status, code, message, details, request_id)


def _retry_after_seconds(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        return None


@dataclass(frozen=True)
class SSEMessage:
    """One parsed server-sent event: its ``id``, ``event`` name and decoded JSON ``data``."""

    id: str | None
    event: str
    data: dict[str, Any]


def parse_sse(lines: Iterator[str]) -> Iterator[SSEMessage]:
    """Parse an iterator of text lines into server-sent events.

    Follows the SSE framing rules the API uses: fields ``id``, ``event`` and ``data`` (several
    ``data`` lines are joined with a newline), a blank line ends an event, and lines starting
    with ``:`` are comments (the ``: keep-alive`` heartbeat). Events whose data is not a JSON
    object are skipped.
    """
    event_id: str | None = None
    event_name = "message"
    data_lines: list[str] = []
    for raw in lines:
        line = raw.rstrip("\r\n")
        if line == "":
            if data_lines:
                try:
                    data = json.loads("\n".join(data_lines))
                except ValueError:
                    data = None
                if isinstance(data, dict):
                    yield SSEMessage(event_id, event_name, data)
            event_id, event_name, data_lines = None, "message", []
            continue
        if line.startswith(":"):
            continue
        name, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if name == "id":
            event_id = value
        elif name == "event":
            event_name = value
        elif name == "data":
            data_lines.append(value)


class HttpTransport:
    """Thin wrapper over ``httpx.Client`` applying the SDK's request rules.

    Args:
        api_key: the secret key, or ``None`` to fall back to ``AIENGINE_API_KEY``.
        base_url: the API root, or ``None`` to fall back to ``AIENGINE_BASE_URL`` and then
            the Amygda cloud (``DEFAULT_BASE_URL``).
        timeout: seconds for ordinary requests (``None`` → ``AIENGINE_TIMEOUT`` → 30).
        max_retries: how many times a retryable request is repeated.
        transport: an ``httpx`` transport, used by tests (``httpx.MockTransport``).
        sleep: function used to wait between retries (tests pass a recorder).
        clock: monotonic clock used for client-side timeouts (tests pass a fake).
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        timeout: float | None = None,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        resolved_url = (base_url or os.environ.get(BASE_URL_ENV) or DEFAULT_BASE_URL).strip()
        parsed = httpx.URL(resolved_url) if "://" in resolved_url else None
        if parsed is None or parsed.scheme not in ("http", "https") or not parsed.host:
            raise ConfigurationError(
                f"base_url must look like 'https://host[:port]', got {resolved_url!r}."
            )
        if max_retries < 0:
            raise ConfigurationError("max_retries must be 0 or more.")
        self.base_url = resolved_url.rstrip("/")
        self.timeout = _resolve_timeout(timeout)
        self.max_retries = max_retries
        self.sleep = sleep
        self.clock = clock
        self._api_key = (api_key or os.environ.get(API_KEY_ENV) or "").strip() or None
        self._handshake_done = False
        self.api_version: str | None = None
        self.core_version: str | None = None
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout,
            transport=transport,
            headers={
                "User-Agent": (
                    f"amygda-ai-engine-sdk/{__version__} "
                    f"python/{'.'.join(platform.python_version_tuple()[:2])}"
                ),
                "Accept": "application/json",
            },
        )

    # ------------------------------------------------------------------ basics

    @property
    def has_key(self) -> bool:
        """Whether an API key is configured."""
        return self._api_key is not None

    @property
    def key_prefix(self) -> str:
        """Displayable key prefix; the key itself is never exposed."""
        return mask_key(self._api_key)

    def close(self) -> None:
        """Close the underlying connection pool."""
        self._client.close()

    def __repr__(self) -> str:
        return f"HttpTransport(base_url={self.base_url!r}, api_key={self.key_prefix!r})"

    # ---------------------------------------------------------------- requests

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Any = None,
        data: Mapping[str, str] | None = None,
        files: Mapping[str, tuple[str, IO[bytes], str]] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout: float | None = None,
        retry: bool | None = None,
    ) -> httpx.Response:
        """Send one request and return the successful response.

        Raises an :class:`ApiError` subclass for an error status. ``retry`` overrides the
        default rule (GET/HEAD/DELETE are retried, other methods are not); callers pass
        ``retry=True`` only together with an ``Idempotency-Key``.
        """
        request_headers = self._headers(path, headers)
        self._handshake(path)
        should_retry = method.upper() in _IDEMPOTENT_METHODS if retry is None else retry
        attempts = self.max_retries + 1 if should_retry else 1
        cleaned = _clean_params(params)
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                response = self._client.request(
                    method,
                    path,
                    params=cleaned,
                    json=json_body,
                    data=data,
                    files=files,
                    headers=request_headers,
                    timeout=self.timeout if timeout is None else timeout,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ReadError,
                    httpx.RemoteProtocolError):  # fmt: skip
                if last:
                    raise
                self.sleep(_BACKOFF_BASE_SECONDS * (2**attempt))
                continue
            if not last and response.status_code in _RETRY_STATUSES:
                self.sleep(_BACKOFF_BASE_SECONDS * (2**attempt))
                continue
            if not last and response.status_code == 429:
                wait = _retry_after_seconds(response)
                self.sleep(
                    min(wait, _MAX_RETRY_AFTER_SECONDS)
                    if wait is not None
                    else _BACKOFF_BASE_SECONDS * (2**attempt)
                )
                continue
            return self._checked(response)
        raise AssertionError("unreachable: the retry loop always returns or raises")

    def get_json(self, path: str, *, params: Mapping[str, Any] | None = None) -> Any:
        """GET ``path`` and return the decoded JSON body."""
        return self.request("GET", path, params=params).json()

    def paginate(
        self, path: str, *, params: Mapping[str, Any] | None = None
    ) -> Iterator[dict[str, Any]]:
        """Yield every item of a cursor-paginated list route, following ``next_cursor``."""
        query: dict[str, Any] = dict(params or {})
        query.setdefault("limit", 200)
        while True:
            page = self.get_json(path, params=query)
            yield from page.get("data", [])
            cursor = page.get("next_cursor")
            if not page.get("has_more") or not cursor:
                return
            query["cursor"] = cursor

    def download(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        destination: Path | None = None,
    ) -> bytes | Path:
        """Stream a file route. Returns the bytes, or ``destination`` after writing to it."""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            if attempt:
                self.sleep(_BACKOFF_BASE_SECONDS * (2 ** (attempt - 1)))
            try:
                with self._stream("GET", path, params=params, accept="*/*") as response:
                    if response.status_code in _RETRY_STATUSES and attempt < self.max_retries:
                        continue
                    if response.is_error:
                        response.read()
                        raise error_from_response(response)
                    if destination is None:
                        return b"".join(response.iter_bytes(_DOWNLOAD_CHUNK))
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    partial = destination.with_name(destination.name + ".part")
                    try:
                        with partial.open("wb") as handle:
                            for chunk in response.iter_bytes(_DOWNLOAD_CHUNK):
                                handle.write(chunk)
                        partial.replace(destination)
                    finally:
                        partial.unlink(missing_ok=True)
                    return destination
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ReadError,
                    httpx.RemoteProtocolError) as exc:  # fmt: skip
                last_error = exc
        assert last_error is not None
        raise last_error

    def sse(self, path: str, *, last_event_id: str | None = None) -> Iterator[SSEMessage]:
        """Open an SSE route once and yield its events until the server closes the stream."""
        headers = {"Last-Event-ID": last_event_id} if last_event_id else None
        with self._stream(
            "GET", path, accept="text/event-stream", headers=headers, read_timeout=None
        ) as response:
            if response.is_error:
                response.read()
                raise error_from_response(response)
            yield from parse_sse(response.iter_lines())

    # ----------------------------------------------------------------- helpers

    @contextmanager
    def _stream(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        accept: str,
        headers: Mapping[str, str] | None = None,
        read_timeout: float | None = UPLOAD_TIMEOUT,
    ) -> Iterator[httpx.Response]:
        request_headers = self._headers(path, {"Accept": accept, **(headers or {})})
        self._handshake(path)
        timeout = httpx.Timeout(self.timeout, read=read_timeout)
        with self._client.stream(
            method, path, params=_clean_params(params), headers=request_headers, timeout=timeout
        ) as response:
            self._note_versions(response)
            yield response

    def _headers(self, path: str, extra: Mapping[str, str] | None) -> dict[str, str]:
        headers = {"X-Request-ID": _new_request_id()}
        if path not in _UNAUTHENTICATED_PATHS:
            if self._api_key is None:
                raise ConfigurationError(
                    f"No API key: pass Client(api_key=...) or set the {API_KEY_ENV} environment "
                    "variable. Only health() and wait_until_ready() work without one."
                )
            headers["X-API-Key"] = self._api_key
        elif self._api_key is not None:
            headers["X-API-Key"] = self._api_key
        if extra:
            headers.update(extra)
        return headers

    def _handshake(self, path: str) -> None:
        """Before the first authenticated request, read ``/v1/health`` and check versions."""
        if self._handshake_done or path in _UNAUTHENTICATED_PATHS:
            return
        self._handshake_done = True
        try:
            payload = self.request("GET", "/v1/health").json()
        except BaseException:
            self._handshake_done = False
            raise
        if isinstance(payload, dict) and payload.get("api_version"):
            check_api_version(str(payload["api_version"]))

    def mark_compatible(self) -> None:
        """Record that the version handshake has been done (by ``wait_until_ready``)."""
        self._handshake_done = True

    def _note_versions(self, response: httpx.Response) -> None:
        api_version = response.headers.get("X-API-Version")
        core_version = response.headers.get("X-Core-Version")
        if core_version:
            self.core_version = core_version
        if api_version and api_version != self.api_version:
            self.api_version = api_version
            check_api_version(api_version)

    def _checked(self, response: httpx.Response) -> httpx.Response:
        if response.is_error:
            raise error_from_response(response)
        self._note_versions(response)
        return response


def _resolve_timeout(timeout: float | None) -> float:
    if timeout is not None:
        value = float(timeout)
    else:
        raw = os.environ.get(TIMEOUT_ENV)
        if raw is None or raw.strip() == "":
            return DEFAULT_TIMEOUT
        try:
            value = float(raw)
        except ValueError:
            raise ConfigurationError(
                f"{TIMEOUT_ENV} must be a number of seconds, got {raw!r}."
            ) from None
    if value <= 0:
        raise ConfigurationError("timeout must be greater than 0 seconds.")
    return value


def _clean_params(params: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Drop ``None`` values and render booleans the way the API expects (``true``/``false``)."""
    if not params:
        return None
    cleaned: dict[str, Any] = {}
    for key, value in params.items():
        if value is None:
            continue
        cleaned[key] = ("true" if value else "false") if isinstance(value, bool) else value
    return cleaned or None
