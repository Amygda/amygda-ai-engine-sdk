"""Client: meta routes, readiness, discovery and introspection, session management."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest

from amygda_ai_engine_sdk import CompatibilityError, NotFoundError, Session


def test_health_and_version(api, client, helpers):
    api.add("GET", "/v1/version", helpers.load("version"))
    health = client.health()
    assert (health.status, health.api_version, health.core_version, health.min_sdk_version) == (
        "ok", "1.0.0", "2.0.0", "0.1.0",
    )  # fmt: skip
    version = client.version()
    assert version.environment == "local"
    assert version.features["extras"] == ["prognostics", "explain"]


def test_wait_until_ready_polls_then_handshakes(api, client, helpers):
    api.add("GET", "/v1/ready", [httpx.ConnectError("refused"), helpers.error(503, "not_ready"),
                                 {"status": "ready"}])  # fmt: skip
    health = client.wait_until_ready(timeout=30)
    assert health.api_version == "1.0.0"
    assert api.sleeps == [1.0, 1.0]
    api.add("GET", "/v1/me", {"key_id": "key_1"})
    client.me()
    # The handshake was done by wait_until_ready: exactly one health call in total.
    assert len(api.calls("GET", "/v1/health")) == 1


def test_wait_until_ready_times_out(api, client, helpers):
    api.add("GET", "/v1/ready", helpers.error(503, "not_ready", "Database is starting."))
    with pytest.raises(TimeoutError, match="not_ready: Database is starting"):
        client.wait_until_ready(timeout=3)
    assert api.sleeps == [1.0, 1.0, 1.0]


def test_wait_until_ready_checks_api_version(api, client, helpers):
    api.add("GET", "/v1/ready", {"status": "ready"})
    api.add("GET", "/v1/health", dict(helpers.load("health"), api_version="2.0.0"))
    api.headers["X-API-Version"] = "2.0.0"
    with pytest.raises(CompatibilityError):
        client.wait_until_ready()


def test_wait_until_ready_checks_min_sdk_version(api, client, helpers, monkeypatch):
    api.add("GET", "/v1/ready", {"status": "ready"})
    api.add("GET", "/v1/health", dict(helpers.load("health"), min_sdk_version="9.0.0"))
    monkeypatch.setattr("amygda_ai_engine_sdk.client.__version__", "0.1.0")
    with pytest.raises(CompatibilityError, match=r"at least 9.0.0"):
        client.wait_until_ready()


def test_me_and_usage(api, client, helpers):
    api.add("GET", "/v1/me", helpers.load("me"))
    api.add("GET", "/v1/usage", helpers.load("usage"))
    me = client.me()
    assert me.key_prefix == "aie_Zk3q9d2L"
    assert me.limits.max_upload_mb == 512
    usage = client.usage(datetime(2026, 11, 1, tzinfo=timezone.utc), "2026-12-01T00:00:00Z", "day")  # noqa: UP017
    assert usage.totals["runs"] == 37
    assert usage.start == datetime(2026, 11, 1, tzinfo=timezone.utc)  # noqa: UP017
    params = api.last().url.params
    assert params["from"] == "2026-11-01T00:00:00Z"
    assert params["to"] == "2026-12-01T00:00:00Z"
    assert params["group_by"] == "day"


def test_modules_are_cached(api, client, helpers):
    api.add("GET", "/v1/modules", helpers.load("modules"))
    first = client.modules()
    assert [module.id for module in first] == [
        "change_detection",
        "pattern_search",
        "prognostics.rul",
    ]
    client.modules()
    assert len(api.calls("GET", "/v1/modules")) == 1
    client.modules(refresh=True)
    assert len(api.calls("GET", "/v1/modules")) == 2
    module = client.module("change_detection")
    assert module.operation_ids == ["tune", "detect"]
    assert module.operation("tune").default_config["n_trials"] == 120
    with pytest.raises(NotFoundError, match="Modules: change_detection, pattern_search"):
        client.module("nope")
    with pytest.raises(KeyError, match="Operations: tune, detect"):
        module.operation("nope")


def test_describe_as_text(api, client, helpers):
    api.add("GET", "/v1/modules", helpers.load("modules"))
    overview = client.describe()
    assert "change_detection — Change Detection" in overview
    assert "search_joint [experimental]" in overview
    assert "forecast_fleet [not available]" in overview
    module_text = client.describe("change_detection")
    assert "Guidance:" in module_text and "tune — Search EWMA parameters" in module_text
    text = client.describe("change_detection", "tune")
    assert text.startswith("change_detection.tune — Tune detection")
    assert "Start here." in text
    assert "events: optional" in text and "minimum rows: 30" in text
    assert "n_trials: integer = 120  (>= 10, <= 1000; advanced)" in text
    assert "direction: string = 'both'  (one of 'both', 'positive', 'negative')" in text
    assert "features: list[string] | null = None  (null = every numeric feature)" in text
    assert "Derived datasets:" in text and "change_scores" in text
    unavailable = client.describe("prognostics.rul", "forecast_fleet")
    assert "NOT AVAILABLE" in unavailable and "prognostics" in unavailable


def test_describe_as_dict(api, client, helpers):
    api.add("GET", "/v1/modules", helpers.load("modules"))
    overview = client.describe(as_dict=True)
    assert overview["modules"][0]["operations"] == ["tune", "detect"]
    info = client.describe("change_detection", "tune", as_dict=True)
    assert info["module"] == "change_detection" and info["operation"] == "tune"
    assert info["default_config"] == {
        "features": None,
        "direction": "both",
        "objective": None,
        "n_trials": 120,
    }
    fields = {entry["name"]: entry for entry in info["fields"]}
    assert list(fields) == ["features", "direction", "objective", "n_trials"]  # x-ui-order
    assert fields["n_trials"] == {
        "name": "n_trials", "type": "integer", "default": 120, "description": "Number of search trials.",
        "minimum": 10, "maximum": 1000, "advanced": True,
    }  # fmt: skip
    assert fields["direction"]["enum"] == ["both", "positive", "negative"]
    assert info["outputs"]["derived"][0]["name"] == "change_scores"
    assert info["inputs"]["events"] == "optional"
    json.dumps(info)  # JSON-safe for agents
    assert client.describe("change_detection", as_dict=True)["id"] == "change_detection"
    with pytest.raises(NotFoundError, match="Operations: tune, detect"):
        client.describe("change_detection", "nope")
    with pytest.raises(ValueError):
        client.describe(operation="tune")


def test_samples_and_timestamp_formats(api, client, helpers):
    api.add("GET", "/v1/samples", helpers.load("samples"))
    api.add(
        "GET",
        "/v1/meta/timestamp-formats",
        {"data": [{"label": "YYYY-MM-DD", "format": "%Y-%m-%d"}]},
    )
    assert client.samples()[0].events_sample == "rail_demo_events"
    assert (client.samples()[0].sector, client.samples()[0].source) == ("rail", "synthetic")
    assert client.timestamp_formats() == [{"label": "YYYY-MM-DD", "format": "%Y-%m-%d"}]


def test_create_session(api, client, helpers):
    api.add("POST", "/v1/sessions", httpx.Response(201, json=helpers.load("session")))
    session = client.session("rail fleet review", ttl_hours=2, metadata={"team": "ops"})
    assert isinstance(session, Session)
    assert (
        session.id == helpers.SID and session.name == "rail fleet review" and session.keep is False
    )
    assert session.expires_at == datetime(2026, 11, 30, 12, 53, tzinfo=timezone.utc)  # noqa: UP017
    assert api.body() == {
        "name": "rail fleet review",
        "ttl_seconds": 7200,
        "metadata": {"team": "ops"},
    }
    assert helpers.SID in repr(session)


def test_get_session_keeps_by_default(api, client, helpers):
    api.add("GET", f"/v1/sessions/{helpers.SID}", helpers.load("session"))
    session = client.get_session(helpers.SID)
    assert session.keep is True
    session.close()
    assert api.calls("DELETE") == []
    api.add("GET", "/v1/sessions/ses_gone", helpers.error(404, "session_not_found"))
    with pytest.raises(NotFoundError):
        client.get_session("ses_gone")


def test_delete_session_tolerates_missing(api, client, helpers):
    api.add(
        "DELETE",
        f"/v1/sessions/{helpers.SID}",
        [httpx.Response(204), helpers.error(404, "session_not_found")],
    )
    client.delete_session(helpers.SID)
    client.delete_session(helpers.SID)
    assert len(api.calls("DELETE")) == 2


def test_client_context_manager_closes_pool(api):
    with api.client() as client:
        client.health()
    with pytest.raises(RuntimeError):
        client.health()


def test_operation_outputs_accept_artifact_names():
    """The server lists artifacts as plain file names (e.g. data_understanding.profile)."""
    from amygda_ai_engine_sdk.models import OperationOutputs

    outputs = OperationOutputs.model_validate({"artifacts": ["profile_report.html"]})
    assert outputs.artifacts == [{"name": "profile_report.html"}]
