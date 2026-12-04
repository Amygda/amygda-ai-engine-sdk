"""Amygda ai-engine SDK: a thin, typed client for the ai-engine API.

Quick start::

    from amygda_ai_engine_sdk import Client

    client = Client()                 # AIENGINE_API_KEY, AIENGINE_BASE_URL
    client.wait_until_ready()
    print(client.describe())          # what the API can do

    with client.session(name="review") as session:
        dataset = session.upload("rail.csv")
        suggestion = session.change_detection.suggest_config("tune", dataset)
        print(suggestion.explain())
        result = session.change_detection.tune(dataset, suggestion)
        print(result.summary, result.warnings)
        changes = result.table("changes")

The SDK holds no analytics and no defaults of its own: operations, config fields and guidance
come from the connected API (``client.modules()``, ``client.describe(module, operation)``).
``base_url`` is the only difference between the hosted service, an on-prem installation and a
laptop.
"""

from amygda_ai_engine_sdk._http import DEFAULT_BASE_URL, MIN_API_VERSION
from amygda_ai_engine_sdk._util import UNSET, Unset
from amygda_ai_engine_sdk._version import __version__
from amygda_ai_engine_sdk.client import Client
from amygda_ai_engine_sdk.datasets import Connection, Dataset
from amygda_ai_engine_sdk.errors import (
    AIEngineSDKError,
    ApiError,
    AuthenticationError,
    CompatibilityError,
    ConfigurationError,
    ConflictError,
    DatasetFailed,
    DatasetTimeout,
    NotFoundError,
    RateLimitError,
    RunCancelled,
    RunFailed,
    RunTimeout,
    ServerError,
    ValidationError,
)
from amygda_ai_engine_sdk.models import (
    ChartSpec,
    ColumnMapping,
    EventsMapping,
    Health,
    Issue,
    KeyInfo,
    MappingSuggestion,
    ModuleInfo,
    OperationInfo,
    Provenance,
    RunEvent,
    SessionInfo,
)
from amygda_ai_engine_sdk.runs import DerivedInput, Result, Run, Suggestion, Validation
from amygda_ai_engine_sdk.session import ModuleNamespace, PrognosticsNamespace, Session

__all__ = [
    "DEFAULT_BASE_URL",
    "MIN_API_VERSION",
    "UNSET",
    "AIEngineSDKError",
    "ApiError",
    "AuthenticationError",
    "ChartSpec",
    "Client",
    "ColumnMapping",
    "CompatibilityError",
    "ConfigurationError",
    "ConflictError",
    "Connection",
    "Dataset",
    "DatasetFailed",
    "DatasetTimeout",
    "DerivedInput",
    "EventsMapping",
    "Health",
    "Issue",
    "KeyInfo",
    "MappingSuggestion",
    "ModuleInfo",
    "ModuleNamespace",
    "NotFoundError",
    "OperationInfo",
    "PrognosticsNamespace",
    "Provenance",
    "RateLimitError",
    "Result",
    "Run",
    "RunCancelled",
    "RunEvent",
    "RunFailed",
    "RunTimeout",
    "ServerError",
    "Session",
    "SessionInfo",
    "Suggestion",
    "Unset",
    "Validation",
    "ValidationError",
    "__version__",
]
