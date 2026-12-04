"""Amygda ai-engine SDK: a thin, typed client for the ai-engine API.

Quick start::

    from amygda_ai_engine_sdk import Client

    client = Client()                 # your key from AIENGINE_API_KEY
    client.wait_until_ready()
    print(client.describe())          # what the API can do

    with client.session(name="review") as session:
        dataset = session.upload("rail.csv")
        suggestion = session.change_detection.suggest_config("tune", dataset)
        print(suggestion.explain())
        result = session.change_detection.tune(dataset, suggestion)
        print(result.summary, result.warnings)
        changes = result.table("changes")

``client.modules()`` lists what you can run and ``client.describe(module, operation)`` the
settings of one analysis. The client connects to the Amygda cloud with your API key; to use the
AI Engine on your own machine instead, set ``AIENGINE_BASE_URL`` (e.g. ``http://localhost:8000``
after ``amygda-ai-engine local up``).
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
