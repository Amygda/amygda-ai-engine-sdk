"""Transport rules: configuration, headers, error mapping, retries, pagination, SSE, versions."""

from __future__ import annotations

import httpx
import pytest

from amygda_ai_engine_sdk import (
    ApiError,
    AuthenticationError,
    Client,
    CompatibilityError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    ServerError,
    ValidationError,
    __version__,
)
from amygda_ai_engine_sdk._http import (
    DEFAULT_BASE_URL,
    HttpTransport,
    check_api_version,
    mask_key,
    parse_sse,
    parse_version,
)


def test_env_configuration(monkeypatch, api, helpers):
    monkeypatch.setenv("AIENGINE_API_KEY", helpers.API_KEY)
    monkeypatch.setenv("AIENGINE_BASE_URL", "https://engine.example.com/")
    monkeypatch.setenv("AIENGINE_TIMEOUT", "12.5")
    client = Client(transport=httpx.MockTransport(api.handler))
    assert client.base_url == "https://engine.example.com"
    assert client.timeout == 12.5
    api.add("GET", "/v1/me", helpers.load("me"))
    client.me()
    assert api.last().headers["X-API-Key"] == helpers.API_KEY


def test_arguments_win_over_environment(monkeypatch, api):
    monkeypatch.setenv("AIENGINE_API_KEY", "aie_from_env_000000000000")
    monkeypatch.setenv("AIENGINE_BASE_URL", "https://env.example.com")
    client = api.client(api_key="aie_from_arg_000000000000", base_url="http://arg.test", timeout=3)
    assert client.base_url == "http://arg.test"
    assert client.timeout == 3
    api.add("GET", "/v1/me", {"key_id": "key_1"})
    client.me()
    assert api.last().headers["X-API-Key"] == "aie_from_arg_000000000000"


def test_default_base_url_is_the_amygda_cloud():
    assert Client(api_key="aie_x").base_url == DEFAULT_BASE_URL
    assert DEFAULT_BASE_URL.startswith("https://")


def test_base_url_env_points_at_your_own_installation(monkeypatch):
    monkeypatch.setenv("AIENGINE_BASE_URL", "http://localhost:8000/")
    assert Client(api_key="aie_x").base_url == "http://localhost:8000"


@pytest.mark.parametrize("url", ["localhost:8000", "ftp://host", "http://"])
def test_bad_base_url_is_a_configuration_error(url):
    with pytest.raises(ConfigurationError):
        Client(api_key="aie_x", base_url=url)


def test_bad_timeout_env(monkeypatch):
    monkeypatch.setenv("AIENGINE_TIMEOUT", "soon")
    with pytest.raises(ConfigurationError):
        Client(api_key="aie_x")
    with pytest.raises(ConfigurationError):
        Client(api_key="aie_x", timeout=0)
    with pytest.raises(ConfigurationError):
        Client(api_key="aie_x", max_retries=-1)


def test_no_key_allows_health_only(api):
    client = api.client(api_key=None)
    assert client.health().status == "ok"
    assert "X-API-Key" not in api.requests[-1].headers
    with pytest.raises(ConfigurationError, match="AIENGINE_API_KEY"):
        client.me()
    assert len(api.requests) == 1  # nothing was sent for me()


def test_key_never_in_repr(api, helpers):
    client = api.client()
    shown = repr(client) + repr(client._http)
    assert helpers.API_KEY not in shown
    assert "aie_Zk3q…" in shown
    assert mask_key(None) == "<no key>"


def test_headers(api, client):
    api.add("GET", "/v1/me", {"key_id": "key_1"})
    client.me()
    headers = api.last().headers
    assert headers["User-Agent"].startswith(f"amygda-ai-engine-sdk/{__version__} python/3.")
    assert headers["X-Request-ID"].startswith("sdk_")
    assert headers["Accept"] == "application/json"


def test_first_authenticated_request_does_the_handshake_once(api, client):
    api.add("GET", "/v1/me", {"key_id": "key_1"})
    client.me()
    client.me()
    assert [request.url.path for request in api.requests] == ["/v1/health", "/v1/me", "/v1/me"]


@pytest.mark.parametrize(
    ("status", "code", "expected"),
    [
        (400, "bad_request", ApiError),
        (401, "unauthorized", AuthenticationError),
        (403, "forbidden", AuthenticationError),
        (404, "session_not_found", NotFoundError),
        (409, "dataset_not_mapped", ConflictError),
        (413, "payload_too_large", ApiError),
        (415, "unsupported_media_type", ApiError),
        (422, "invalid_config", ValidationError),
        (429, "too_many_runs", RateLimitError),
        (500, "internal_error", ServerError),
        (501, "dependency_missing", ServerError),
        (502, "connector_error", ServerError),
    ],
)
def test_error_mapping(api, helpers, status, code, expected):
    client = api.client(max_retries=0)
    api.add(
        "GET", "/v1/me", helpers.error(status, code, "Something specific.", extra="prognostics")
    )
    with pytest.raises(expected) as caught:
        client.me()
    exc = caught.value
    assert type(exc) is expected
    assert (exc.status_code, exc.code, exc.message) == (status, code, exc.message)
    assert "Something specific." in exc.message
    assert exc.details["extra"] == "prognostics"
    assert exc.request_id == "req_test0001"
    assert code in str(exc) and "req_test0001" in str(exc)
    if code == "dependency_missing":
        assert "prognostics" in exc.message


def test_validation_error_exposes_errors_and_issues(api, client, helpers):
    api.add("GET", "/v1/me", httpx.Response(422, json=helpers.load("error_invalid_config")))
    with pytest.raises(ValidationError) as caught:
        client.me()
    assert caught.value.errors[0]["loc"] == ["config", "max_positive_changes"]
    assert caught.value.issues == []
    assert "config.max_positive_changes: must be >= min_positive_changes" in str(caught.value)


def test_non_json_error_body(api, client):
    api.add("GET", "/v1/me", httpx.Response(500, text="<html>Bad gateway</html>"))
    with pytest.raises(ServerError) as caught:
        api.client(max_retries=0).me()
    assert caught.value.code == "http_error"
    assert "Bad gateway" in caught.value.message


def test_426_sdk_too_old_is_a_compatibility_error(api, client, helpers):
    api.add("GET", "/v1/me", helpers.error(426, "sdk_too_old", "Need SDK 9.0.0."))
    with pytest.raises(CompatibilityError, match="Upgrade amygda-ai-engine-sdk"):
        client.me()
    api.add("GET", "/v1/me", helpers.error(426, "upgrade_required"))
    with pytest.raises(ApiError) as caught:
        client.me()
    assert type(caught.value) is ApiError


def test_get_is_retried_with_exponential_backoff(api, client, helpers):
    api.add("GET", "/v1/me", [helpers.error(503, "not_ready"), helpers.error(502, "x"),
                              helpers.error(504, "x"), {"key_id": "key_1"}])  # fmt: skip
    assert client.me().key_id == "key_1"
    assert api.sleeps == [0.5, 1.0, 2.0]
    assert len(api.calls("GET", "/v1/me")) == 4


def test_retries_are_bounded(api, helpers):
    client = api.client(max_retries=2)
    api.add("GET", "/v1/me", helpers.error(503, "storage_unavailable"))
    with pytest.raises(ServerError):
        client.me()
    assert len(api.calls("GET", "/v1/me")) == 3


def test_429_waits_for_retry_after(api, client, helpers):
    limited = helpers.error(429, "rate_limited")
    limited.headers["Retry-After"] = "7"
    api.add("GET", "/v1/me", [limited, {"key_id": "key_1"}])
    client.me()
    assert api.sleeps == [7.0]


def test_429_exhausted_carries_retry_after(api, helpers):
    limited = helpers.error(429, "rate_limited")
    limited.headers["Retry-After"] = "3"
    api.add("GET", "/v1/me", limited)
    with pytest.raises(RateLimitError) as caught:
        api.client(max_retries=0).me()
    assert caught.value.retry_after == 3.0


def test_connection_errors_are_retried_then_raised(api, client):
    api.add(
        "GET", "/v1/me", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), {"key_id": "k"}]
    )
    assert client.me().key_id == "k"
    api.add("GET", "/v1/me", httpx.ConnectError("refused"))
    with pytest.raises(httpx.ConnectError):
        client.me()


def test_plain_post_is_not_retried(api, client, helpers):
    api.add("POST", "/v1/sessions", helpers.error(503, "not_ready"))
    with pytest.raises(ServerError):
        client.session()
    assert len(api.calls("POST", "/v1/sessions")) == 1
    assert api.sleeps == []


def test_pagination_follows_cursors(api, client, helpers):
    session = helpers.load("session")
    pages = [
        {"data": [dict(session, id="ses_a")], "next_cursor": "c1", "has_more": True},
        {"data": [dict(session, id="ses_b")], "next_cursor": "c2", "has_more": True},
        {"data": [dict(session, id="ses_c")], "next_cursor": None, "has_more": False},
    ]
    api.add("GET", "/v1/sessions", pages)
    assert [item.id for item in client.sessions()] == ["ses_a", "ses_b", "ses_c"]
    cursors = [request.url.params.get("cursor") for request in api.calls("GET", "/v1/sessions")]
    assert cursors == [None, "c1", "c2"]
    assert api.calls("GET", "/v1/sessions")[0].url.params["limit"] == "200"


def test_parse_sse():
    lines = [
        ": keep-alive",
        "id: 1",
        "event: state",
        'data: {"state": "queued",',
        'data:  "queue_position": 1}',
        "",
        "event: progress",
        'data: {"progress": 0.5}',
        "",
        "data: not json",
        "",
        "id: 9",
        'data: {"x": 1}',
        "",
        'data: {"dropped": "no blank line after"}',
    ]
    events = list(parse_sse(iter(lines)))
    assert [(e.id, e.event, e.data) for e in events] == [
        ("1", "state", {"state": "queued", "queue_position": 1}),
        (None, "progress", {"progress": 0.5}),
        ("9", "message", {"x": 1}),
    ]


def test_parse_version_and_check(monkeypatch):
    assert parse_version("1.2.3") == (1, 2, 3)
    assert parse_version("v2") == (2, 0, 0)
    assert parse_version("2.0.0a1") == (2, 0, 0)
    with pytest.raises(ValueError):
        parse_version("latest")
    check_api_version("1.0.0")
    check_api_version("1.7.2")
    with pytest.raises(CompatibilityError, match="major"):
        check_api_version("2.0.0")
    monkeypatch.setattr("amygda_ai_engine_sdk._http.MIN_API_VERSION", "1.2.0")
    check_api_version("1.2.0")
    with pytest.raises(CompatibilityError, match="older"):
        check_api_version("1.1.9")
    with pytest.raises(CompatibilityError, match="unreadable"):
        check_api_version("n/a")


def test_handshake_rejects_incompatible_api(api, client, helpers):
    api.add("GET", "/v1/health", dict(helpers.load("health"), api_version="2.1.0"))
    api.headers["X-API-Version"] = "2.1.0"
    api.add("GET", "/v1/me", {"key_id": "key_1"})
    with pytest.raises(CompatibilityError):
        client.me()
    assert api.calls("GET", "/v1/me") == []


def test_version_header_is_checked_on_every_response(api, client):
    api.add("GET", "/v1/me", {"key_id": "key_1"})
    client.me()
    api.headers["X-API-Version"] = "3.0.0"  # the server was replaced mid-session
    with pytest.raises(CompatibilityError):
        client.me()


def test_transport_records_versions(api):
    transport = HttpTransport(
        "aie_k", "http://api.test", transport=httpx.MockTransport(api.handler)
    )
    transport.get_json("/v1/health")
    assert (transport.api_version, transport.core_version) == ("1.0.0", "2.0.0")
    transport.close()
