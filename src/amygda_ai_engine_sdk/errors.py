"""Exceptions raised by the SDK.

Every error derives from :class:`AIEngineSDKError`, so ``except AIEngineSDKError`` catches
anything the SDK raises on purpose. HTTP failures are :class:`ApiError` subclasses built from
the API's error envelope; a run that ends badly raises :class:`RunFailed`,
:class:`RunCancelled` or :class:`RunTimeout` from ``Run.wait``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from amygda_ai_engine_sdk.datasets import Dataset
    from amygda_ai_engine_sdk.runs import Run

__all__ = [
    "AIEngineSDKError",
    "ApiError",
    "AuthenticationError",
    "CompatibilityError",
    "ConfigurationError",
    "ConflictError",
    "DatasetFailed",
    "DatasetTimeout",
    "NotFoundError",
    "RateLimitError",
    "RunCancelled",
    "RunFailed",
    "RunTimeout",
    "ServerError",
    "ValidationError",
]


class AIEngineSDKError(Exception):
    """Base class of every error raised by the SDK."""


class ConfigurationError(AIEngineSDKError):
    """The client is not usable as configured (no API key, malformed base URL, bad argument).

    Raised before any request is sent.
    """


class CompatibilityError(AIEngineSDKError):
    """The API and this SDK cannot work together.

    Raised when the API is older than ``MIN_API_VERSION``, has a different major version, or
    answers ``426 sdk_too_old`` (this SDK is older than the server accepts). The message says
    which side to upgrade.
    """


class ApiError(AIEngineSDKError):
    """The API answered with an error status.

    Attributes:
        status_code: HTTP status.
        code: stable machine-readable code from the error envelope, e.g. ``dataset_not_mapped``
            (``http_error`` when the body was not an error envelope).
        message: one-sentence human-readable explanation.
        details: extra structured information (always a dict, possibly empty).
        request_id: the ``X-Request-ID`` to quote when asking for support.
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        request_id: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details: dict[str, Any] = details or {}
        self.request_id = request_id
        suffix = f" (request {request_id})" if request_id else ""
        super().__init__(f"HTTP {status_code} {code}: {message}{suffix}")


class AuthenticationError(ApiError):
    """401 or 403: the API key is missing, invalid, revoked, expired or not allowed to do this."""


class NotFoundError(ApiError):
    """404: the resource does not exist, was purged, or belongs to another API key."""


class ConflictError(ApiError):
    """409: the resource is in the wrong state (dataset not mapped, run not finished, name taken)."""


class ValidationError(ApiError):
    """422: the request, config, mapping or data was rejected.

    Attributes:
        errors: field-level schema errors (``details.errors``): dicts with ``loc``, ``msg``,
            ``type``.
        issues: data validation issues (``details.issues``): dicts shaped like ``Issue``.
    """

    @property
    def errors(self) -> list[dict[str, Any]]:
        """Field-level schema errors, empty when the server sent none."""
        value = self.details.get("errors")
        return list(value) if isinstance(value, list) else []

    @property
    def issues(self) -> list[dict[str, Any]]:
        """Data validation issues, empty when the server sent none."""
        value = self.details.get("issues")
        return list(value) if isinstance(value, list) else []

    def __str__(self) -> str:
        lines = [super().__str__()]
        for error in self.errors:
            loc = ".".join(str(part) for part in error.get("loc", []))
            lines.append(
                f"  - {loc}: {error.get('msg', '')}" if loc else f"  - {error.get('msg', '')}"
            )
        for issue in self.issues:
            lines.append(f"  - [{issue.get('code', 'issue')}] {issue.get('message', '')}")
        return "\n".join(lines)


class RateLimitError(ApiError):
    """429: too many requests, sessions or queued runs.

    Attributes:
        retry_after: seconds the server asked the client to wait, when it said so.
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        request_id: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(status_code, code, message, details, request_id)
        self.retry_after = retry_after


class ServerError(ApiError):
    """5xx: the API failed, a backend is unavailable or an optional dependency is missing."""


class RunFailed(AIEngineSDKError):
    """A run finished in state ``failed``.

    Attributes:
        run: the :class:`~amygda_ai_engine_sdk.Run` that failed.
        code: run error code, e.g. ``insufficient_data`` or ``model_fit_failed``.
        message: plain-language explanation from the server.
        details: extra structured information.
    """

    def __init__(
        self, run: Run, code: str, message: str, details: dict[str, Any] | None = None
    ) -> None:
        self.run = run
        self.code = code
        self.message = message
        self.details: dict[str, Any] = details or {}
        super().__init__(f"Run {run.id} failed ({code}): {message}")


class RunCancelled(AIEngineSDKError):
    """A run finished in state ``cancelled``. ``.run`` is the cancelled run."""

    def __init__(self, run: Run) -> None:
        self.run = run
        super().__init__(f"Run {run.id} was cancelled.")


class RunTimeout(AIEngineSDKError):
    """``Run.wait`` gave up waiting. The run keeps going on the server; ``.run`` can be waited on again."""

    def __init__(self, run: Run, timeout: float) -> None:
        self.run = run
        self.timeout = timeout
        super().__init__(
            f"Run {run.id} did not finish within {timeout:g} s (state {run.state!r}); "
            "it is still running on the server."
        )


class DatasetFailed(AIEngineSDKError):
    """A dataset load (from a database connection) ended in state ``failed``.

    Attributes:
        dataset: the failed :class:`Dataset`.
        code: e.g. ``connector_error``, ``invalid_query`` or ``limit_exceeded``.
        message: plain-language explanation from the server.
    """

    def __init__(self, dataset: Dataset, code: str, message: str) -> None:
        self.dataset = dataset
        self.code = code
        self.message = message
        super().__init__(f"Dataset {dataset.id} failed to load ({code}): {message}")


class DatasetTimeout(AIEngineSDKError, TimeoutError):
    """``Dataset.wait`` gave up; the load continues on the server and can be waited on again."""

    def __init__(self, dataset: Dataset, timeout: float) -> None:
        self.dataset = dataset
        self.timeout = timeout
        super().__init__(f"Dataset {dataset.id} was not ready within {timeout:g} s.")
