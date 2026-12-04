"""Dataset handles (mapping, events, preview, download) and database connections."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import numpy as np
import pandas as pd
import pytest

from amygda_ai_engine_sdk import (
    ColumnMapping,
    ConflictError,
    Dataset,
    DatasetFailed,
    DatasetTimeout,
    ValidationError,
)
from amygda_ai_engine_sdk._util import frame_from_table_json, to_iso
from amygda_ai_engine_sdk.datasets import Connection


@pytest.fixture
def path(helpers):
    return f"/v1/sessions/{helpers.SID}/datasets/{helpers.DS}"


@pytest.fixture
def dataset(session, helpers):
    return Dataset(session, helpers.load("dataset"))


def test_dataset_attributes(dataset, helpers):
    assert (dataset.id, dataset.name, dataset.kind, dataset.origin, dataset.state) == (
        helpers.DS, "rail_demo", "timeseries", "upload", "ready",
    )  # fmt: skip
    assert dataset.rows == 588 and dataset.mapping_state == "confirmed"
    assert [column.name for column in dataset.columns] == ["equipment", "timestamp", "engine_speed"]
    assert (
        dataset.columns[0].role == "equipment_id"
        and dataset.columns[0].canonical_name == "equipment_id"
    )
    assert dataset.mapping["equipment_id"] == "equipment"
    assert dataset.features == ["engine_speed", "fuel_pressure_absolute"]
    assert dataset.equipment_ids == ["car_1_1", "car_1_2", "car_1_3", "car_1_4"]
    assert dataset.time_range == (
        datetime(2024, 6, 1, tzinfo=timezone.utc),  # noqa: UP017
        datetime(2024, 10, 25, tzinfo=timezone.utc),  # noqa: UP017
    )
    assert dataset.fingerprint == "sha256:3b1f0c"
    assert dataset.derived_role is None and dataset.events is None and dataset.error is None
    assert dataset.source["filename"] == "rail_demo.csv"
    assert "rail_demo" in repr(dataset) and "confirmed" in repr(dataset)


def test_unmapped_dataset_has_no_canonical_facts(session, helpers):
    raw = dict(helpers.load("dataset"), mapping=None, mapping_state="unmapped", canonical=None)
    dataset = Dataset(session, raw)
    assert dataset.features == [] and dataset.time_range is None and dataset.fingerprint is None


def test_refresh_and_events(api, dataset, helpers, path):
    events_id = "ds_01jdw3k8q2m5x7r9t1v3y5z7c1"
    api.add("GET", path, dict(helpers.load("dataset"), rows=600, events_dataset_id=events_id))
    assert dataset.refresh() is dataset and dataset.rows == 600
    api.add("GET", f"/v1/sessions/{helpers.SID}/datasets/{events_id}",
            dict(helpers.load("dataset"), id=events_id, kind="events", name="failures"))  # fmt: skip
    assert dataset.events.kind == "events" and dataset.events.name == "failures"


def test_mapping_suggest_validate_set(api, dataset, helpers, path):
    api.add("GET", f"{path}/mapping/suggest", helpers.load("mapping_suggestion"))
    suggestion = dataset.suggest_mapping()
    assert (
        suggestion.mapping["equipment_id"] == "equipment"
        and suggestion.confidence["timestamp"] == 0.97
    )
    text = str(suggestion)
    assert "timestamp = 'timestamp'  (confidence 0.97)" in text
    assert "Every value parses as a date." in text and "alternatives: site" in text

    api.add("POST", f"{path}/mapping/validate", {"ok": False, "report": None, "issues": [
        {"severity": "error", "code": "unparseable_timestamps", "message": "12 timestamps do not parse."}]})  # fmt: skip
    outcome = dataset.validate_mapping(suggestion.mapping, timestamp_format="%d/%m/%Y")
    assert api.body() == {**suggestion.mapping, "timestamp_format": "%d/%m/%Y"}
    assert not outcome.ok and outcome.issues[0].code == "unparseable_timestamps"

    confirmed = helpers.load("dataset")
    api.add("PUT", f"{path}/mapping", confirmed)
    api.add("PATCH", f"{path}/mapping", confirmed)
    mapping = ColumnMapping(timestamp="timestamp", equipment_id="equipment")
    assert dataset.set_mapping(mapping) is dataset
    assert api.last().method == "PUT" and api.body()["equipment_id"] == "equipment"
    assert api.body()["deduplicate"] == "first"
    dataset.set_mapping({"timestamp": "timestamp"}, timezone="Europe/London")
    assert api.last().method == "PUT" and api.body() == {
        "timestamp": "timestamp",
        "timezone": "Europe/London",
    }
    dataset.set_mapping(
        timestamp="timestamp", timestamp_format="%Y-%m-%d", equipment_id="equipment"
    )
    assert api.last().method == "PATCH"
    assert api.body() == {
        "timestamp": "timestamp",
        "timestamp_format": "%Y-%m-%d",
        "equipment_id": "equipment",
    }

    api.add(
        "PUT",
        f"{path}/mapping",
        helpers.error(
            422, "invalid_mapping", "Column 'ts' does not exist.", reason="missing_column"
        ),
    )
    with pytest.raises(ValidationError) as caught:
        dataset.set_mapping({"timestamp": "ts"})
    assert (
        caught.value.code == "invalid_mapping"
        and caught.value.details["reason"] == "missing_column"
    )


def test_link_events_rename_delete(api, dataset, session, helpers, path):
    events = Dataset(session, dict(helpers.load("dataset"), id="ds_events", kind="events"))
    api.add(
        "PATCH", path, dict(helpers.load("dataset"), events_dataset_id="ds_events", name="renamed")
    )
    dataset.link_events(events)
    assert (
        api.body() == {"events_dataset_id": "ds_events"}
        and dataset.events_dataset_id == "ds_events"
    )
    dataset.link_events(None)
    assert api.body() == {"events_dataset_id": None}
    dataset.rename("renamed")
    assert api.body() == {"name": "renamed"} and dataset.name == "renamed"
    api.add("DELETE", path, [httpx.Response(204), helpers.error(404, "dataset_not_found"),
                             helpers.error(409, "dataset_in_use")])  # fmt: skip
    dataset.delete()
    dataset.delete()  # already gone
    with pytest.raises(ConflictError):
        dataset.delete()


def test_preview_returns_typed_frame(api, dataset, helpers, path):
    api.add("GET", f"{path}/preview", helpers.load("table"))
    frame = dataset.preview(5, view="raw")
    assert api.last().url.params["limit"] == "5" and api.last().url.params["view"] == "raw"
    assert list(frame.columns) == ["equipment_id", "start_time", "n_points", "peak_confidence"]
    assert frame["start_time"].dtype == "datetime64[ns]"
    assert frame["start_time"].iloc[0] == pd.Timestamp("2024-07-06")
    assert frame["n_points"].dtype == "int64" and frame["n_points"].tolist() == [3, 1]
    assert frame["peak_confidence"].dtype == "float64" and np.isnan(
        frame["peak_confidence"].iloc[1]
    )
    assert frame["equipment_id"].tolist() == ["car_1_1", "car_1_3"]
    dataset.preview()
    assert "view" not in api.last().url.params


def test_table_json_edge_cases():
    payload = {
        "columns": [
            {"name": "id", "dtype": "string"},
            {"name": "at", "dtype": "datetime"},
            {"name": "n", "dtype": "int"},
            {"name": "flag", "dtype": "bool"},
            {"name": "x", "dtype": "float"},
        ],
        "rows": [
            ["007", "2024-07-06T00:00:00.250Z", 3, True, 1.5],
            [None, None, None, None, None],
            ["42", "2024-07-07T23:59:59Z", 5, False, 2],
        ],
    }
    frame = frame_from_table_json(payload)
    assert frame["id"].tolist() == ["007", None, "42"]  # string ids stay strings
    assert frame["at"].dtype == "datetime64[ns]" and frame["at"].dt.tz is None
    assert frame["at"].iloc[0] == pd.Timestamp("2024-07-06 00:00:00.250") and pd.isna(
        frame["at"].iloc[1]
    )
    assert (
        str(frame["n"].dtype) == "Int64"
        and frame["n"].tolist()[0] == 3
        and pd.isna(frame["n"].iloc[1])
    )
    assert str(frame["flag"].dtype) == "boolean" and pd.isna(frame["flag"].iloc[1])
    assert frame["x"].dtype == "float64" and np.isnan(frame["x"].iloc[1])
    empty = frame_from_table_json({"columns": payload["columns"], "rows": []})
    assert len(empty) == 0 and list(empty.columns) == ["id", "at", "n", "flag", "x"]
    assert empty["at"].dtype == "datetime64[ns]"
    columnar = frame_from_table_json(
        {"columns": payload["columns"][:2], "data": {"id": ["a"], "at": ["2024-01-01T00:00:00Z"]}}
    )
    assert columnar["at"].iloc[0] == pd.Timestamp("2024-01-01")


def test_to_iso():
    assert to_iso(None) is None
    assert to_iso("2025-01-01T00:00:00Z") == "2025-01-01T00:00:00Z"
    assert to_iso(datetime(2025, 1, 1, 12)) == "2025-01-01T12:00:00Z"
    assert to_iso(pd.Timestamp("2025-01-01 12:00", tz="Europe/Paris")) == "2025-01-01T11:00:00Z"


def test_stats_values_series(api, dataset, helpers, path):
    api.add("GET", f"{path}/stats", helpers.load("dataset_stats"))
    stats = dataset.stats()
    assert stats.rows == 588 and stats.columns[0]["missing_pct"] == 1.36
    assert stats.equipment[0]["equipment_id"] == "car_1_1"

    api.add("GET", f"{path}/values", {"column": "equipment_id", "dtype": "string", "distinct_count": 2,
                                      "values": ["car_1_1", "car_1_2"], "truncated": False})  # fmt: skip
    assert dataset.values("equipment_id", search="car", limit=10) == ["car_1_1", "car_1_2"]
    assert dict(api.last().url.params) == {"column": "equipment_id", "search": "car", "limit": "10"}

    api.add("GET", f"{path}/series", {
        "columns": [{"name": "timestamp", "dtype": "datetime"}, {"name": "engine_speed", "dtype": "float"}],
        "rows": [["2024-06-01T00:00:00Z", 1204.2], ["2024-06-02T00:00:00Z", None]], "decimated": False})  # fmt: skip
    series = dataset.series(
        "car_1_1", ["engine_speed", "fuel"], start=datetime(2024, 6, 1), max_points=100
    )
    assert series["timestamp"].tolist() == [pd.Timestamp("2024-06-01"), pd.Timestamp("2024-06-02")]
    params = api.last().url.params
    assert params["features"] == "engine_speed,fuel" and params["start"] == "2024-06-01T00:00:00Z"
    assert params["max_points"] == "100" and "end" not in params


def test_to_frame_downloads_parquet(api, dataset, helpers, path):
    original = pd.DataFrame(
        {
            "equipment_id": ["007", "007", "car_2"],
            "timestamp": pd.to_datetime(["2024-06-01", "2024-06-02", "2024-06-01"]),
            "engine_speed": [1204.2, np.nan, 3.0],
            "cycle": pd.array([1, None, 2], dtype="Int64"),
        }
    )
    api.add("GET", f"{path}/download", lambda request: httpx.Response(
        200, content=helpers.parquet_bytes(original), headers={"Content-Type": "application/vnd.apache.parquet"}))  # fmt: skip
    frame = dataset.to_frame()
    assert dict(api.last().url.params) == {"format": "parquet", "view": "canonical"}
    assert frame["equipment_id"].tolist() == ["007", "007", "car_2"]
    assert frame["timestamp"].dtype.kind == "M" and frame["timestamp"].dt.tz is None
    assert np.isnan(frame["engine_speed"].iloc[1])
    assert frame["cycle"].iloc[0] == 1 and pd.isna(frame["cycle"].iloc[1])
    dataset.to_frame(view="raw")
    assert api.last().url.params["view"] == "raw"


def test_download_to_file(api, dataset, helpers, path, tmp_path):
    api.add("GET", f"{path}/download", lambda request: httpx.Response(200, content=b"a,b\n1,2\n"))
    target = tmp_path / "nested" / "rail.csv"
    assert dataset.download(target, format="csv", view="raw") == target
    assert target.read_bytes() == b"a,b\n1,2\n"
    assert not (tmp_path / "nested" / "rail.csv.part").exists()
    assert dict(api.last().url.params) == {"format": "csv", "view": "raw"}
    api.add(
        "GET",
        f"{path}/download",
        helpers.error(409, "dataset_not_mapped", "Map the columns first."),
    )
    with pytest.raises(ConflictError, match="Map the columns first"):
        dataset.download(tmp_path / "x.parquet")
    assert not (tmp_path / "x.parquet").exists()


def test_download_retries_transient_failures(api, dataset, helpers, path):
    api.add("GET", f"{path}/download", [helpers.error(503, "storage_unavailable"), httpx.ConnectError("reset"),
                                         httpx.Response(200, content=helpers.parquet_bytes(pd.DataFrame({"a": [1]})))])  # fmt: skip
    assert dataset.to_frame()["a"].tolist() == [1]
    assert api.sleeps == [0.5, 1.0]


def test_wait_for_connector_load(api, session, helpers, path):
    loading = dict(helpers.load("dataset"), state="loading", origin="connector")
    api.add("GET", path, [loading, loading, dict(loading, state="ready")])
    dataset = Dataset(session, loading)
    assert dataset.wait().state == "ready"
    assert api.sleeps == [1.0, 1.5, 2.25]

    failed = dict(
        loading,
        state="failed",
        error={"code": "connector_error", "message": "Authentication failed."},
    )
    api.add("GET", path, failed)
    with pytest.raises(DatasetFailed, match="Authentication failed") as caught:
        Dataset(session, loading).wait()
    assert caught.value.code == "connector_error" and caught.value.dataset.state == "failed"

    api.add("GET", path, loading)
    with pytest.raises(DatasetTimeout) as timed_out:
        Dataset(session, loading).wait(timeout=4)
    assert isinstance(timed_out.value, TimeoutError)


# ------------------------------------------------------------------ connections


@pytest.fixture
def connection(session, helpers):
    return Connection(session, helpers.load("connection"))


def test_connection_test_tables_columns_preview(api, connection, helpers):
    base = f"/v1/sessions/{helpers.SID}/connections/{helpers.CON}"
    assert (connection.name, connection.driver, connection.host, connection.port) == (
        "plant historian", "postgresql", "db.example.internal", 5432,
    )  # fmt: skip
    api.add("POST", f"{base}/test", {"ok": False, "latency_ms": None, "server_version": None,
                                     "error": {"code": "authentication_failed", "message": "Wrong password."}})  # fmt: skip
    outcome = connection.test()
    assert not outcome.ok and outcome.error["code"] == "authentication_failed"

    api.add(
        "GET",
        f"{base}/tables",
        {"data": [{"schema": "public", "name": "stats", "type": "view"}], "truncated": False},
    )
    tables = connection.tables(schema="public")
    assert (tables[0].table_schema, tables[0].name, tables[0].type) == ("public", "stats", "view")
    assert api.last().url.params["schema"] == "public"

    api.add(
        "GET",
        f"{base}/tables/stats/columns",
        {
            "data": [
                {"name": "ts", "db_type": "timestamptz", "dtype": "datetime", "nullable": False}
            ]
        },
    )
    columns = connection.columns("stats")
    assert (columns[0].name, columns[0].dtype, columns[0].nullable) == ("ts", "datetime", False)

    api.add("POST", f"{base}/preview", helpers.load("table"))
    frame = connection.preview("stats", limit=10, schema="public")
    assert api.body() == {"source": {"table": "stats", "schema": "public"}, "limit": 10}
    assert len(frame) == 2
    connection.preview(query="SELECT 1")
    assert api.body() == {"source": {"query": "SELECT 1"}, "limit": 100}
    with pytest.raises(ValueError, match="exactly one"):
        connection.preview()
    with pytest.raises(ValueError, match="exactly one"):
        connection.preview("stats", "SELECT 1")
    api.add(
        "POST",
        f"{base}/preview",
        helpers.error(422, "invalid_query", "Only a single SELECT is allowed."),
    )
    with pytest.raises(ValidationError, match="single SELECT"):
        connection.preview(query="DROP TABLE x")

    api.add("DELETE", base, httpx.Response(204))
    connection.delete()
    assert api.last().method == "DELETE"


def test_connection_load(api, connection, helpers, path):
    loading = dict(helpers.load("dataset"), state="loading", origin="connector")
    route = f"/v1/sessions/{helpers.SID}/datasets/from-connector"
    api.add("POST", route, httpx.Response(202, json=loading))
    api.add("GET", path, dict(loading, state="ready"))
    dataset = connection.load(
        "one_hour_stats", name="hourly", schema="public", columns=["timestamp", "speed"],
        time_column="timestamp", start="2025-01-01T00:00:00Z", end=datetime(2025, 6, 1),
        where=[{"column": "equipment_id", "op": "in", "value": ["car_1_1"]}], row_limit=1000,
    )  # fmt: skip
    assert dataset.state == "ready"
    request = api.calls("POST", route)[0]
    assert json.loads(request.content) == {
        "connection_id": helpers.CON,
        "name": "hourly",
        "kind": "timeseries",
        "source": {
            "table": "one_hour_stats",
            "schema": "public",
            "columns": ["timestamp", "speed"],
        },
        "time_filter": {
            "column": "timestamp",
            "start": "2025-01-01T00:00:00Z",
            "end": "2025-06-01T00:00:00Z",
        },
        "where": [{"column": "equipment_id", "op": "in", "value": ["car_1_1"]}],
        "row_limit": 1000,
        "mapping": "auto",
    }
    assert request.headers["Idempotency-Key"].startswith("idem_")

    still_loading = connection.load(
        query="SELECT * FROM t", kind="events", mapping={"timestamp": "ts"}, wait=False
    )
    assert still_loading.state == "loading"
    assert api.body() == {"connection_id": helpers.CON, "name": None, "kind": "events",
                          "source": {"query": "SELECT * FROM t"}, "mapping": {"timestamp": "ts"}}  # fmt: skip
    connection.load("t", mapping=None, wait=False)
    assert "mapping" not in api.body()
    with pytest.raises(ValueError, match="time_column"):
        connection.load("t", start="2025-01-01")
    with pytest.raises(ValueError, match="apply to table"):
        connection.load(query="SELECT 1", columns=["a"])
