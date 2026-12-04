"""The :class:`Client`: entry point of the SDK.

A client holds the connection settings (API key, base URL, time-outs, retries) and gives
access to everything that is not tied to one session: health and version checks, module
discovery and the list of sessions. All analytics happen inside a :class:`Session`
(``client.session()``).
"""

from __future__ import annotations

from datetime import datetime
from types import TracebackType
from typing import Any, Literal, overload

import httpx

from amygda_ai_engine_sdk._http import (
    HttpTransport,
    check_api_version,
    parse_version,
)
from amygda_ai_engine_sdk._util import to_iso
from amygda_ai_engine_sdk._version import __version__
from amygda_ai_engine_sdk.errors import (
    ApiError,
    CompatibilityError,
    NotFoundError,
    ServerError,
)
from amygda_ai_engine_sdk.models import (
    Health,
    KeyInfo,
    ModuleInfo,
    SampleInfo,
    SessionInfo,
    Usage,
    VersionInfo,
)
from amygda_ai_engine_sdk.session import Session

__all__ = ["Client"]

_READY_POLL_SECONDS = 1.0


class Client:
    """Connection to an ai-engine API.

    Connects to the Amygda cloud unless ``base_url`` (or ``AIENGINE_BASE_URL``) points at your
    own installation, such as ``http://localhost:8000`` after ``amygda-ai-engine local up``.

    Args:
        api_key: the API key. Falls back to the ``AIENGINE_API_KEY`` environment variable.
            Without a key only :meth:`health` and :meth:`wait_until_ready` work; every other
            call raises :class:`~amygda_ai_engine_sdk.ConfigurationError` before any request.
        base_url: address of your own installation, e.g. ``http://localhost:8000``. Falls back
            to ``AIENGINE_BASE_URL`` and then to the Amygda cloud.
        timeout: seconds for ordinary requests. ``None`` reads ``AIENGINE_TIMEOUT``
            (default 30). Uploads and downloads use at least 600 s.
        max_retries: how often a safe request (GET/HEAD/DELETE and run submission) is repeated
            after a connection error, a read time-out, a 502/503/504 or a 429.
        transport: an ``httpx`` transport; used by tests (``httpx.MockTransport``).

    Example:
        >>> client = Client()                      # reads AIENGINE_API_KEY
        >>> client.wait_until_ready()
        >>> with client.session(name="review") as session:
        ...     dataset = session.upload("rail.csv")
        ...     result = session.data_understanding.quality_summary(dataset)

    The key is never printed: ``repr(client)`` shows only its first characters.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        timeout: float | None = None,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = HttpTransport(
            api_key, base_url, timeout=timeout, max_retries=max_retries, transport=transport
        )
        self._modules: list[ModuleInfo] | None = None
        self._key_info: KeyInfo | None = None

    # -------------------------------------------------------------------- meta

    @property
    def base_url(self) -> str:
        """Root URL of the API this client talks to."""
        return self._http.base_url

    @property
    def timeout(self) -> float:
        """Seconds allowed for an ordinary request."""
        return self._http.timeout

    def health(self) -> Health:
        """Return the API's liveness and the versions it runs. Needs no API key."""
        return Health.model_validate(self._http.get_json("/v1/health"))

    def version(self) -> VersionInfo:
        """Return versions, environment, build and enabled features. Needs no API key."""
        return VersionInfo.model_validate(self._http.get_json("/v1/version"))

    def wait_until_ready(self, timeout: float = 120.0) -> Health:
        """Block until the API is ready, then check that it and this SDK are compatible.

        Polls ``GET /v1/ready`` once a second (a starting container answers 503, a starting
        host refuses the connection), then reads ``/v1/health``.

        Args:
            timeout: seconds to wait before giving up.

        Returns:
            The :class:`~amygda_ai_engine_sdk.models.Health` of the ready API.

        Raises:
            TimeoutError: the API did not become ready in time (the message says why).
            CompatibilityError: the API is older than ``MIN_API_VERSION``, has another major
                version, or requires a newer SDK than this one.
        """
        deadline = self._http.clock() + timeout
        last_problem = "no answer"
        while True:
            try:
                self._http.request("GET", "/v1/ready", retry=False)
                break
            except ServerError as exc:
                last_problem = f"{exc.code}: {exc.message}"
            except httpx.TransportError as exc:
                last_problem = f"{type(exc).__name__}: {exc}"
            if self._http.clock() >= deadline:
                raise TimeoutError(
                    f"The API at {self.base_url} was not ready after {timeout:g} s ({last_problem})."
                )
            self._http.sleep(_READY_POLL_SECONDS)
        health = self.health()
        check_api_version(health.api_version)
        _check_sdk_version(health.min_sdk_version)
        self._http.mark_compatible()
        return health

    def me(self) -> KeyInfo:
        """Return who the API key belongs to and its limits (never the secret)."""
        info = KeyInfo.model_validate(self._http.get_json("/v1/me"))
        self._key_info = info
        return info

    def usage(
        self,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        group_by: str = "day",
    ) -> Usage:
        """Return this key's usage (runs, run seconds, rows, upload bytes).

        Args:
            start: beginning of the period (default: 30 days ago).
            end: end of the period (default: now).
            group_by: ``"day"``, ``"module"`` or ``"none"``.
        """
        params = {"from": to_iso(start), "to": to_iso(end), "group_by": group_by}
        return Usage.model_validate(self._http.get_json("/v1/usage", params=params))

    # --------------------------------------------------------------- discovery

    def modules(self, *, refresh: bool = False) -> list[ModuleInfo]:
        """Return every analytics module with its operations, config schemas and guidance.

        The list comes from ``GET /v1/modules`` and is cached on the client; pass
        ``refresh=True`` to read it again. Nothing about modules is built into the SDK, so
        this is the authoritative description of what the connected API can do.
        """
        if self._modules is None or refresh:
            payload = self._http.get_json("/v1/modules")
            self._modules = [ModuleInfo.model_validate(item) for item in payload.get("data", [])]
        return list(self._modules)

    def module(self, module: str) -> ModuleInfo:
        """Return one module by id (e.g. ``"change_detection"``, ``"prognostics.rul"``).

        Raises:
            NotFoundError: the API has no such module; the message lists the ones it has.
        """
        available = self.modules()
        for candidate in available:
            if candidate.id == module:
                return candidate
        raise NotFoundError(
            404,
            "unknown_module",
            f"Unknown module {module!r}. Modules: {', '.join(m.id for m in available)}.",
        )

    @overload
    def describe(
        self,
        module: str | None = None,
        operation: str | None = None,
        *,
        as_dict: Literal[False] = False,
    ) -> str: ...

    @overload
    def describe(
        self, module: str | None = None, operation: str | None = None, *, as_dict: Literal[True]
    ) -> dict[str, Any]: ...

    def describe(
        self, module: str | None = None, operation: str | None = None, *, as_dict: bool = False
    ) -> str | dict[str, Any]:
        """Describe the API's analytics for a human or an agent.

        - ``describe()``: every module with a one-line summary of each operation.
        - ``describe("change_detection")``: one module, its guidance and operations.
        - ``describe("change_detection", "tune")``: one operation: what it does, when to use
          it, the inputs it needs, every config field with type, default, bounds and meaning,
          and the summary keys, tables, charts and derived datasets it returns.

        Args:
            module: module id, or ``None`` for the overview.
            operation: operation id within ``module``.
            as_dict: return structured data instead of text. For an operation the dict has
                ``module``, ``operation``, ``title``, ``description``, ``guidance``,
                ``stability``, ``available``, ``inputs``, ``fields`` (list of ``name``, ``type``,
                ``default``, ``description``, bounds…), ``default_config``, ``config_schema``
                and ``outputs``.
        """
        if module is None:
            if operation is not None:
                raise ValueError("describe(operation=...) needs a module.")
            modules = self.modules()
            if as_dict:
                return {
                    "modules": [
                        {
                            "id": info.id,
                            "title": info.title,
                            "description": info.description,
                            "lifecycle_stage": info.lifecycle_stage,
                            "available": info.available,
                            "operations": info.operation_ids,
                        }
                        for info in modules
                    ]
                }
            return "\n\n".join(info.describe() for info in modules)
        info = self.module(module)
        if operation is None:
            return info.to_dict() if as_dict else info.describe()
        try:
            op = info.operation(operation)
        except KeyError as exc:
            raise NotFoundError(404, "unknown_operation", str(exc.args[0])) from None
        if not as_dict:
            return op.describe(module)
        return {
            "module": module,
            "operation": op.id,
            "title": op.title,
            "description": op.description,
            "guidance": op.guidance,
            "stability": op.stability,
            "typical_runtime": op.typical_runtime,
            "requires_extra": op.requires_extra,
            "available": op.available,
            "inputs": op.inputs.to_dict(),
            "fields": op.fields(),
            "default_config": dict(op.default_config),
            "config_schema": dict(op.config_schema),
            "outputs": op.outputs.to_dict(),
        }

    def samples(self) -> list[SampleInfo]:
        """Return the sample datasets this deployment ships (empty when samples are off)."""
        payload = self._http.get_json("/v1/samples")
        return [SampleInfo.model_validate(item) for item in payload.get("data", [])]

    def timestamp_formats(self) -> list[dict[str, Any]]:
        """Return the timestamp formats the mapping step offers (``label`` and ``format``)."""
        payload = self._http.get_json("/v1/meta/timestamp-formats")
        return list(payload.get("data", []))

    # ---------------------------------------------------------------- sessions

    def session(
        self,
        name: str | None = None,
        *,
        ttl_hours: float | None = None,
        keep: bool = False,
        metadata: dict[str, str] | None = None,
    ) -> Session:
        """Create a session: the private workspace that holds datasets, connections and runs.

        Use it as a context manager. Leaving the block deletes the session and everything in
        it on the server, unless ``keep=True``.

        Args:
            name: a label for your own reference.
            ttl_hours: idle time after which the server deletes the session (the server
                clamps it to its limits; default 24 h). Every call on the session resets it.
            keep: do not delete the session when it is closed. Use this when another process
                will re-attach with :meth:`get_session` (agents that run one call per process).
            metadata: up to 16 short string pairs stored with the session, never interpreted.
        """
        body: dict[str, Any] = {
            "name": name,
            "ttl_seconds": None if ttl_hours is None else round(ttl_hours * 3600),
            "metadata": metadata,
        }
        response = self._http.request("POST", "/v1/sessions", json_body=body)
        return Session(self, response.json(), keep=keep)

    def get_session(self, session_id: str, *, keep: bool = True) -> Session:
        """Re-attach to an existing session by id.

        Args:
            session_id: ``ses_…`` id of a session created with this API key.
            keep: defaults to ``True`` here, so closing the returned object does not delete
                the session.

        Raises:
            NotFoundError: the session does not exist, has expired or belongs to another key.
        """
        payload = self._http.get_json(f"/v1/sessions/{session_id}")
        return Session(self, payload, keep=keep)

    def sessions(self) -> list[SessionInfo]:
        """Return this key's active sessions, most recently active first."""
        return [SessionInfo.model_validate(item) for item in self._http.paginate("/v1/sessions")]

    def delete_session(self, session_id: str) -> None:
        """Delete a session and everything in it. A session that is already gone is not an error."""
        try:
            self._http.request("DELETE", f"/v1/sessions/{session_id}")
        except NotFoundError:
            return

    # --------------------------------------------------------------- lifecycle

    def close(self) -> None:
        """Close the connection pool. Sessions are not touched."""
        self._http.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"Client(base_url={self.base_url!r}, api_key={self._http.key_prefix!r})"

    # ---------------------------------------------------------------- internal

    def _max_upload_mb(self) -> float | None:
        """Upload limit of this key in MB (cached), or ``None`` when the server does not say."""
        if self._key_info is None:
            try:
                self.me()
            except ApiError:
                return None
        return self._key_info.limits.max_upload_mb if self._key_info is not None else None


def _check_sdk_version(min_sdk_version: str | None) -> None:
    """Raise :class:`CompatibilityError` when the API requires a newer SDK than this one."""
    if not min_sdk_version or __version__.startswith("0.0.0+"):
        return
    try:
        too_old = parse_version(__version__) < parse_version(min_sdk_version)
    except ValueError:
        return
    if too_old:
        raise CompatibilityError(
            f"This SDK is version {__version__} but the API needs at least {min_sdk_version}. "
            "Upgrade amygda-ai-engine-sdk."
        )
