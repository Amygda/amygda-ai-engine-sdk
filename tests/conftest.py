"""Shared test doubles: a scriptable fake API behind ``httpx.MockTransport``."""

from __future__ import annotations

import copy
import io
import json
from collections.abc import Callable
from email.parser import BytesParser
from email.policy import HTTP
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from amygda_ai_engine_sdk import Client

FIXTURES = Path(__file__).parent / "fixtures" / "api"
API_KEY = "aie_Zk3q9d2LmN8pQrStUvWxYz0123456789abcdefghijk"
SID = "ses_01jdw3k8q2m5x7r9t1v3y5z7b9"
DS = "ds_01jdw3k8q2m5x7r9t1v3y5z7b9"
RUN = "run_01jdw3k8q2m5x7r9t1v3y5z7b9"
CON = "con_01jdw3k8q2m5x7r9t1v3y5z7b9"

Responder = Callable[[httpx.Request], httpx.Response]


def load(name: str) -> Any:
    """Return a deep copy of an API example fixture."""
    return json.loads((FIXTURES / f"{name}.json").read_text())


def error(status: int, code: str, message: str = "nope", **details: Any) -> httpx.Response:
    """Build an error-envelope response."""
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": "req_test0001",
        }
    }
    return httpx.Response(status, json=body)


def parquet_bytes(frame: pd.DataFrame) -> bytes:
    sink = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), sink)
    return sink.getvalue()


def multipart(request: httpx.Request) -> dict[str, Any]:
    """Parse a multipart request into ``{field: text}`` plus ``{"file": (filename, bytes)}``."""
    raw = (
        b"Content-Type: " + request.headers["content-type"].encode() + b"\r\n\r\n" + request.content
    )
    message = BytesParser(policy=HTTP).parsebytes(raw)
    out: dict[str, Any] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        payload = part.get_payload(decode=True)
        assert isinstance(payload, bytes)
        out[str(name)] = (filename, payload) if filename else payload.decode()
    return out


class FakeApi:
    """Routes ``(method, path)`` to scripted responses and records every request.

    A route value is a response, a JSON-able object (→ 200), a callable taking the request, or
    a list of those consumed in order (the last one repeats).
    """

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.routes: dict[tuple[str, str], Any] = {}
        self.sleeps: list[float] = []
        self.now = 0.0
        self.headers = {"X-API-Version": "1.0.0", "X-Core-Version": "2.0.0"}
        self.add("GET", "/v1/health", load("health"))

    def add(self, method: str, path: str, response: Any, status: int = 200) -> None:
        if (
            status != 200
            and not isinstance(response, httpx.Response | list)
            and not callable(response)
        ):
            response = httpx.Response(status, json=response)
        self.routes[(method, path)] = response

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.method, request.url.path)
        if key not in self.routes:
            return error(404, "not_found", f"no route {key}")
        value = self.routes[key]
        if isinstance(value, list):
            value = value.pop(0) if len(value) > 1 else value[0]
        if callable(value):
            value = value(request)
        if isinstance(value, Exception):
            raise value
        if not isinstance(value, httpx.Response):
            value = httpx.Response(200, json=copy.deepcopy(value))
        for name, header in self.headers.items():
            value.headers.setdefault(name, header)
        return value

    def calls(self, method: str | None = None, path: str | None = None) -> list[httpx.Request]:
        """Recorded requests, without the automatic health handshake unless asked for."""
        return [
            request
            for request in self.requests
            if (method is None or request.method == method)
            and ((path is None and request.url.path != "/v1/health") or request.url.path == path)
        ]

    def last(self) -> httpx.Request:
        return self.calls()[-1]

    def body(self, index: int = -1) -> Any:
        return json.loads(self.calls()[index].content)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def client(self, **kwargs: Any) -> Client:
        kwargs.setdefault("api_key", API_KEY)
        kwargs.setdefault("base_url", "http://api.test")
        client = Client(transport=httpx.MockTransport(self.handler), **kwargs)
        client._http.sleep = self.sleep
        client._http.clock = lambda: self.now
        return client


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("AIENGINE_API_KEY", "AIENGINE_BASE_URL", "AIENGINE_TIMEOUT"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def api() -> FakeApi:
    return FakeApi()


@pytest.fixture
def client(api: FakeApi) -> Client:
    return api.client()


@pytest.fixture
def session(api: FakeApi, client: Client):
    api.add("GET", f"/v1/sessions/{SID}", load("session"))
    return client.get_session(SID)


@pytest.fixture
def helpers():
    """Helper functions for tests (importlib import mode has no shared test modules)."""

    class Helpers:
        pass

    Helpers.load = staticmethod(load)
    Helpers.error = staticmethod(error)
    Helpers.parquet_bytes = staticmethod(parquet_bytes)
    Helpers.multipart = staticmethod(multipart)
    Helpers.API_KEY = API_KEY
    Helpers.SID, Helpers.DS, Helpers.RUN, Helpers.CON = SID, DS, RUN, CON
    return Helpers
