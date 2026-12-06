"""Session: lifecycle, uploads (DataFrame round-trips, streamed files), connectors, runs, namespaces."""

from __future__ import annotations

import gzip
import io
import json

import httpx
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from amygda_ai_engine_sdk import (
    UNSET,
    ColumnMapping,
    ConfigurationError,
    Connection,
    Dataset,
    EventsMapping,
    ModuleNamespace,
    NotFoundError,
    Result,
    Run,
    Suggestion,
    ValidationError,
)


@pytest.fixture
def sid(helpers):
    return helpers.SID


@pytest.fixture
def base(sid):
    return f"/v1/sessions/{sid}"


def _uploaded(api, helpers) -> tuple[dict, pd.DataFrame | bytes]:
    parts = helpers.multipart(api.calls("POST")[-1])
    filename, content = parts["file"]
    if filename.endswith(".parquet"):
        return parts, pq.read_table(io.BytesIO(content)).to_pandas()
    return parts, content


# ------------------------------------------------------------------ lifecycle


def test_context_manager_deletes_session(api, client, helpers, base):
    api.add("POST", "/v1/sessions", httpx.Response(201, json=helpers.load("session")))
    api.add("DELETE", base, httpx.Response(204))
    with client.session() as session:
        assert session.id == helpers.SID
    assert len(api.calls("DELETE", base)) == 1
    session.close()  # idempotent
    assert len(api.calls("DELETE", base)) == 1


def test_session_is_deleted_when_the_block_raises(api, client, helpers, base):
    api.add("POST", "/v1/sessions", httpx.Response(201, json=helpers.load("session")))
    api.add("DELETE", base, httpx.Response(204))
    with pytest.raises(RuntimeError), client.session():
        raise RuntimeError("analysis went wrong")
    assert len(api.calls("DELETE", base)) == 1


def test_keep_session_survives_close_but_not_delete(api, client, helpers, base):
    api.add("POST", "/v1/sessions", httpx.Response(201, json=helpers.load("session")))
    api.add("DELETE", base, httpx.Response(204))
    with client.session(keep=True) as session:
        pass
    assert api.calls("DELETE") == []
    session.delete()
    assert len(api.calls("DELETE", base)) == 1


def test_close_treats_404_as_already_gone(api, client, helpers, base):
    api.add("POST", "/v1/sessions", httpx.Response(201, json=helpers.load("session")))
    api.add("DELETE", base, helpers.error(404, "session_not_found"))
    with client.session():
        pass


def test_touch_and_refresh(api, session, helpers, base):
    later = dict(helpers.load("session"), expires_at="2026-12-01T00:00:00Z", name="renamed")
    api.add("POST", f"{base}/touch", later)
    assert session.touch() is session
    assert session.expires_at.isoformat() == "2026-12-01T00:00:00+00:00"
    api.add("GET", base, dict(later, counts={"datasets": 9}))
    assert session.refresh().counts == {"datasets": 9}
    assert session.name == "renamed"


# -------------------------------------------------------------------- uploads


@pytest.fixture
def upload_routes(api, helpers, base):
    api.add("GET", "/v1/me", helpers.load("me"))
    api.add("POST", f"{base}/datasets", httpx.Response(201, json=helpers.load("dataset")))


def test_upload_dataframe_round_trip(api, session, helpers, upload_routes):
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2024-06-01 00:00:00", "2024-06-02 12:30:00.250", None], format="ISO8601"
            ),
            "equipment": ["007", "008", None],
            "speed": [1204.2, np.nan, 1.5],
            "count": [1, 2, 3],
            "ok": [True, False, True],
        },
        index=[10, 20, 30],
    )
    dataset = session.upload(frame, name="rail")
    assert isinstance(dataset, Dataset) and dataset.id == helpers.DS
    parts, sent = _uploaded(api, helpers)
    assert parts["file"][0] == "rail.parquet"
    assert parts["name"] == "rail" and parts["kind"] == "timeseries" and parts["mapping"] == "auto"
    assert "events_dataset_id" not in parts and "csv_options" not in parts
    assert list(sent.columns) == ["timestamp", "equipment", "speed", "count", "ok"]  # index dropped
    pd.testing.assert_frame_equal(sent, frame.reset_index(drop=True), check_dtype=False)
    assert sent["timestamp"].dtype.kind == "M" and pd.isna(sent["timestamp"].iloc[2])
    assert sent["equipment"].tolist()[:2] == ["007", "008"]  # string ids keep leading zeros
    assert sent["equipment"].iloc[2] is None
    assert np.isnan(sent["speed"].iloc[1])
    assert sent["count"].dtype == "int64" and sent["ok"].dtype == bool


def test_upload_dataframe_datetime_index_and_timezones(api, session, helpers, upload_routes):
    index = pd.date_range("2024-06-01", periods=3, freq="h", tz="Europe/London", name="when")
    frame = pd.DataFrame({"speed": [1.0, 2.0, 3.0]}, index=index)
    session.upload(frame)
    parts, sent = _uploaded(api, helpers)
    assert parts["file"][0] == "dataframe.parquet"
    assert list(sent.columns) == ["timestamp", "speed"]
    assert str(sent["timestamp"].dt.tz) == "Europe/London"  # tz kept; the server converts to UTC
    assert sent["timestamp"].iloc[0] == index[0]


def test_upload_dataframe_mixed_objects_categoricals_and_names(
    api, session, helpers, upload_routes
):
    frame = pd.DataFrame(
        {
            "mixed": [1, "two", 3.5, None],
            "category": pd.Categorical(["a", "b", "a", None]),
            7: [1, 2, 3, 4],
        }
    )
    session.upload(frame)
    _parts, sent = _uploaded(api, helpers)
    assert sent["mixed"].tolist() == ["1", "two", "3.5", None]
    assert sent["category"].tolist() == ["a", "b", "a", None]
    assert "7" in sent.columns


def test_upload_dataframe_rejects_bad_columns(session, upload_routes):
    with pytest.raises(ValueError, match="duplicate column names"):
        session.upload(pd.DataFrame([[1, 2]], columns=["a", "a"]))
    multi = pd.DataFrame([[1, 2]], columns=pd.MultiIndex.from_tuples([("a", "x"), ("a", "y")]))
    with pytest.raises(ValueError, match="MultiIndex"):
        session.upload(multi)


def test_upload_mapping_events_and_csv_options(api, session, helpers, upload_routes):
    mapping = ColumnMapping(timestamp="ts", equipment_id="asset", timestamp_format="%Y-%m-%d")
    session.upload(pd.DataFrame({"ts": ["2024-01-01"]}), mapping=mapping, events="ds_events")
    parts, _ = _uploaded(api, helpers)
    sent_mapping = json.loads(parts["mapping"])
    assert sent_mapping["timestamp"] == "ts" and sent_mapping["deduplicate"] == "first"
    assert parts["events_dataset_id"] == "ds_events"
    session.upload(pd.DataFrame({"ts": ["2024-01-01"]}), mapping={"timestamp": "ts"})
    assert json.loads(_uploaded(api, helpers)[0]["mapping"]) == {"timestamp": "ts"}
    session.upload(pd.DataFrame({"ts": ["2024-01-01"]}), mapping=None)
    assert "mapping" not in _uploaded(api, helpers)[0]


def test_upload_csv_path_is_streamed_as_is(api, session, helpers, upload_routes, tmp_path):
    path = tmp_path / "rail demo.csv"
    path.write_bytes(b"timestamp;speed\n2024-06-01;1,5\n")
    session.upload(path, csv_options={"delimiter": ";", "decimal": ","})
    parts, _content = _uploaded(api, helpers)
    assert parts["file"] == ("rail demo.csv", b"timestamp;speed\n2024-06-01;1,5\n")
    assert json.loads(parts["csv_options"]) == {"delimiter": ";", "decimal": ","}
    assert "name" not in parts  # the server names it after the file
    request = api.calls("POST")[-1]
    assert request.headers["content-type"].startswith("multipart/form-data")


def test_upload_gzip_and_parquet_paths(api, session, helpers, upload_routes, tmp_path):
    zipped = tmp_path / "data.CSV.GZ"
    zipped.write_bytes(gzip.compress(b"a,b\n1,2\n"))
    session.upload(str(zipped))
    assert _uploaded(api, helpers)[0]["file"][0] == "data.CSV.GZ"
    parquet = tmp_path / "data.parquet"
    pd.DataFrame({"a": [1]}).to_parquet(parquet)
    session.upload(parquet)
    _parts, sent = _uploaded(api, helpers)
    assert sent["a"].tolist() == [1]


def test_upload_path_checks_before_sending(api, session, helpers, upload_routes, tmp_path):
    with pytest.raises(FileNotFoundError):
        session.upload(tmp_path / "missing.csv")
    excel = tmp_path / "data.xlsx"
    excel.write_bytes(b"PK")
    with pytest.raises(ValueError, match="Unsupported file type"):
        session.upload(excel)
    api.add("GET", "/v1/me", dict(helpers.load("me"), limits={"max_upload_mb": 0.001}))
    session.client.me()
    big = tmp_path / "big.csv"
    big.write_bytes(b"x" * 5000)
    with pytest.raises(ValueError, match=r"above this API key's upload limit of 0.001 MB"):
        session.upload(big)
    with pytest.raises(ValueError, match="The DataFrame is"):
        session.upload(pd.DataFrame({"a": range(2000)}))
    assert api.calls("POST") == []


def test_upload_uses_long_timeout(api, session, helpers, upload_routes, monkeypatch):
    seen = {}
    original = session._http._client.request

    def spy(method, path, **kwargs):
        seen[path] = kwargs["timeout"]
        return original(method, path, **kwargs)

    monkeypatch.setattr(session._http._client, "request", spy)
    session.upload(pd.DataFrame({"a": [1]}))
    assert seen[f"/v1/sessions/{helpers.SID}/datasets"] == 600.0
    assert seen["/v1/me"] == 30.0


def test_upload_events(api, session, helpers, upload_routes):
    events = pd.DataFrame({"when": ["2024-07-01"], "asset": ["car_1_1"]})
    session.upload_events(
        events, name="failures", mapping=EventsMapping(timestamp="when", equipment_id="asset")
    )
    parts, _ = _uploaded(api, helpers)
    assert parts["kind"] == "events" and parts["name"] == "failures"
    assert json.loads(parts["mapping"])["equipment_id"] == "asset"


def test_upload_server_rejection(api, session, helpers, base):
    api.add("GET", "/v1/me", helpers.load("me"))
    api.add("POST", f"{base}/datasets", helpers.error(422, "invalid_file", "The file is empty."))
    with pytest.raises(ValidationError, match="The file is empty"):
        session.upload(pd.DataFrame({"a": [1]}))


def test_load_sample_datasets_and_lookup(api, session, helpers, base):
    dataset = helpers.load("dataset")
    api.add("POST", f"{base}/datasets/from-sample", httpx.Response(201, json=dataset))
    loaded = session.load_sample("rail_demo", name="demo")
    assert loaded.origin == "upload" and loaded.mapping_state == "confirmed"
    assert api.body() == {"sample": "rail_demo", "name": "demo", "with_events": True}

    listed = {k: v for k, v in dataset.items() if k != "columns"}
    api.add("GET", f"{base}/datasets", {"data": [listed], "next_cursor": None, "has_more": False})
    api.add("GET", f"{base}/datasets/{helpers.DS}", dataset)
    assert [item.name for item in session.datasets()] == ["rail_demo"]
    assert session.datasets()[0].columns == []
    by_id = session.dataset(helpers.DS)
    by_name = session.dataset("rail_demo")
    assert by_id.id == by_name.id == helpers.DS
    assert len(by_name.columns) == 3  # refreshed with full details
    with pytest.raises(NotFoundError, match="No dataset with id or name 'nope'"):
        session.dataset("nope")


# ------------------------------------------------------------------ connectors


def test_connections_connect_and_lookup(api, session, helpers, base, tmp_path):
    api.add("GET", "/v1/connections", helpers.load("connections"))
    info = session.connections()
    assert info.user_connections_enabled and info.named[0].id == "named:warehouse"

    api.add("POST", f"{base}/connections", httpx.Response(201, json=helpers.load("connection")))
    url = "postgresql+psycopg://reader:hunter2@db.example.internal:5432/historian"
    connection = session.connect("plant historian", url=url)
    assert isinstance(connection, Connection)
    assert api.body() == {"name": "plant historian", "driver": "postgresql", "url": url}
    assert "hunter2" not in repr(connection) and not hasattr(connection, "password")

    session.connect(
        "h", driver="mysql", host="db", port=3306, database="d", username="u", password="p"
    )
    assert api.body() == {"name": "h", "driver": "mysql", "host": "db", "port": 3306, "database": "d",
                          "username": "u", "password": "p"}  # fmt: skip

    credentials = tmp_path / "sa.json"
    credentials.write_text(
        json.dumps({"client_email": "sa@example.iam", "type": "service_account"})
    )
    session.connect("bq", driver="bigquery", project="proj", credentials_file=credentials)
    assert api.body()["credentials_json"]["client_email"] == "sa@example.iam"
    assert "credentials_file" not in api.body()

    with pytest.raises(ConfigurationError, match="needs driver"):
        session.connect("x", host="db")
    with pytest.raises(ConfigurationError, match="needs driver"):
        session.connect("x", url="oracle://db")
    with pytest.raises(ConfigurationError, match="not both"):
        session.connect("x", url=url, host="db")

    api.add(
        "GET",
        f"{base}/connections",
        {"data": [helpers.load("connection")], "next_cursor": None, "has_more": False},
    )
    assert session.connection("plant historian").id == helpers.CON
    assert session.connection(helpers.CON).driver == "postgresql"
    named = session.connection("named:warehouse")
    assert (named.id, named.name, named.driver) == ("named:warehouse", "warehouse", "postgresql")
    with pytest.raises(NotFoundError):
        session.connection("nope")


# ------------------------------------------------------------------------ runs


@pytest.fixture
def run_routes(api, helpers, base):
    queued = dict(helpers.load("run"), state="queued", progress=0.0, message=None)
    done = dict(
        helpers.load("run"), state="succeeded", progress=1.0, resolved_config={"n_trials": 120}
    )
    api.add("GET", "/v1/modules", helpers.load("modules"))
    api.add("POST", f"{base}/runs", httpx.Response(202, json=queued))
    api.add("GET", f"{base}/runs/{helpers.RUN}", done)
    api.add("GET", f"{base}/runs/{helpers.RUN}/result", helpers.load("run_result"))
    return queued


def test_run_body_and_result(api, session, helpers, base, run_routes):
    result = session.run(
        "change_detection", "tune", helpers.DS, {"objective": "recall", "n_trials": 50},
        seed=7, name="first", save_derived=["change_scores"], progress=False, n_trials=80,
    )  # fmt: skip
    assert isinstance(result, Result)
    request = api.calls("POST", f"{base}/runs")[0]
    assert json.loads(request.content) == {
        "module": "change_detection",
        "operation": "tune",
        "dataset_id": helpers.DS,
        "inputs": {},
        "config": {"objective": "recall", "n_trials": 80},  # overrides win
        "seed": 7,
        "name": "first",
        "save_derived": ["change_scores"],
    }
    assert request.headers["Idempotency-Key"].startswith("idem_")


def test_run_events_semantics(api, session, helpers, base, run_routes):
    session.run("change_detection", "tune", helpers.DS, wait=False)
    assert "events_dataset_id" not in api.body()  # UNSET: use the linked events
    session.run("change_detection", "tune", helpers.DS, events=UNSET, wait=False)
    assert "events_dataset_id" not in api.body()
    session.run("change_detection", "tune", helpers.DS, events=None, wait=False)
    assert api.body()["events_dataset_id"] is None  # explicit: run without events
    session.run("change_detection", "tune", helpers.DS, events="ds_other", wait=False)
    assert api.body()["events_dataset_id"] == "ds_other"
    dataset = Dataset(session, helpers.load("dataset"))
    session.run("pattern_search", "search_joint", dataset, inputs={"secondary": dataset},
                save_derived="all", wait=False)  # fmt: skip
    assert api.body()["dataset_id"] == helpers.DS
    assert api.body()["inputs"] == {"secondary": helpers.DS}
    assert api.body()["save_derived"] == "all"


def test_run_on_an_unsaved_derived_output(api, session, run_routes):
    from amygda_ai_engine_sdk import DerivedInput

    session.run("state_mapping", "recluster", DerivedInput("run_1", "state_labels"), wait=False)
    body = api.body()
    assert body["source"] == {"run_id": "run_1", "derived": "state_labels"}
    assert "dataset_id" not in body


def test_run_wait_false_returns_run(api, session, helpers, run_routes):
    run = session.run("change_detection", "tune", helpers.DS, wait=False)
    assert isinstance(run, Run) and run.state == "queued" and not run.done
    assert api.calls("GET", f"/v1/sessions/{helpers.SID}/runs/{helpers.RUN}") == []


def test_run_submission_is_retried_with_the_same_idempotency_key(
    api, session, helpers, base, run_routes
):
    api.add(
        "POST",
        f"{base}/runs",
        [helpers.error(503, "not_ready"), httpx.Response(202, json=run_routes)],
    )
    session.run("change_detection", "tune", helpers.DS, wait=False)
    posts = api.calls("POST", f"{base}/runs")
    assert len(posts) == 2
    assert posts[0].headers["Idempotency-Key"] == posts[1].headers["Idempotency-Key"]
    session.run("change_detection", "tune", helpers.DS, wait=False)
    assert (
        api.calls("POST", f"{base}/runs")[2].headers["Idempotency-Key"]
        != posts[0].headers["Idempotency-Key"]
    )


def test_run_accepts_a_suggestion(api, session, helpers, base, run_routes):
    suggestion = Suggestion.model_validate(helpers.load("suggestion"))
    session.run("change_detection", "tune", helpers.DS, suggestion, n_trials=10, wait=False)
    assert api.body()["config"] == {**suggestion.config, "n_trials": 10}


def test_invalid_config_raises_validation_error(api, session, helpers, base):
    api.add("POST", f"{base}/runs", httpx.Response(422, json=helpers.load("error_invalid_config")))
    with pytest.raises(ValidationError) as caught:
        session.run("change_detection", "tune", helpers.DS, {"bogus": 1})
    assert caught.value.code == "invalid_config"


def test_suggest_config_and_validate(api, session, helpers, base):
    api.add("POST", f"{base}/suggest-config", helpers.load("suggestion"))
    suggestion = session.suggest_config(
        "change_detection", "tune", helpers.DS, base_config={"features": ["engine_speed"]}
    )
    assert api.body() == {"module": "change_detection", "operation": "tune", "dataset_id": helpers.DS,
                          "inputs": {}, "base_config": {"features": ["engine_speed"]}}  # fmt: skip
    assert suggestion.config["objective"] == "change_count"

    issue = {
        "severity": "error",
        "code": "insufficient_data",
        "message": "Only 12 rows.",
        "equipment_id": "car_1_4",
    }
    api.add(
        "POST",
        f"{base}/validate",
        {"ok": False, "issues": [issue], "resolved_config": {"n_trials": 120}},
    )
    validation = session.validate("change_detection", "tune", helpers.DS, suggestion, events=None)
    assert api.body()["config"] == suggestion.config and api.body()["events_dataset_id"] is None
    assert not validation.ok and validation.resolved_config == {"n_trials": 120}
    with pytest.raises(ValidationError) as caught:
        validation.raise_for_errors()
    assert caught.value.issues[0]["code"] == "insufficient_data"
    assert "Only 12 rows." in str(caught.value)

    session.validate("change_detection", "tune", helpers.DS)
    assert "config" not in api.body()  # omitted config = validate the suggested config
    api.add("POST", f"{base}/validate", {"ok": True, "issues": [], "resolved_config": {}})
    session.validate("change_detection", "tune", helpers.DS).raise_for_errors()


def test_runs_and_get_run(api, session, helpers, base):
    run = helpers.load("run")
    api.add("GET", f"{base}/runs", {"data": [run], "next_cursor": None, "has_more": False})
    api.add("GET", f"{base}/runs/{helpers.RUN}", run)
    runs = session.runs(module="change_detection", state="queued,running")
    assert [item.id for item in runs] == [helpers.RUN]
    params = api.last().url.params
    assert params["module"] == "change_detection" and params["state"] == "queued,running"
    fetched = session.get_run(helpers.RUN)
    assert fetched.state == "running" and fetched.progress == 0.42
    assert fetched.config == {"features": ["engine_speed"], "objective": "recall"}
    assert "42%" in repr(fetched)


# ------------------------------------------------------------------ namespaces


def test_namespace_operation_is_session_run(api, session, helpers, base, run_routes):
    namespace = session.change_detection
    assert isinstance(namespace, ModuleNamespace)
    assert namespace.operations == ["tune", "detect"]
    assert session.change_detection is namespace  # cached
    assert len(api.calls("GET", "/v1/modules")) == 1
    namespace.tune(helpers.DS, objective="recall", wait=False)
    by_method = api.body()
    session.run("change_detection", "tune", helpers.DS, {"objective": "recall"}, wait=False)
    assert by_method == api.body()
    result = namespace.tune(helpers.DS, {"n_trials": 30}, progress=False)
    assert isinstance(result, Result)
    namespace.run("detect", helpers.DS, {"a": 1}, wait=False)
    assert api.body()["operation"] == "detect"


def test_namespace_introspection(api, session, helpers, run_routes):
    namespace = session.change_detection
    assert namespace.info.title == "Change Detection"
    assert namespace.default_config("tune")["direction"] == "both"
    assert namespace.schema("tune")["title"] == "TuneConfig"
    assert "tune" in dir(namespace) and "detect" in dir(namespace)
    assert namespace.tune.__name__ == "tune"
    assert "Args:" in namespace.tune.__doc__ and "n_trials:" in namespace.tune.__doc__
    assert namespace.describe("tune").startswith("change_detection.tune")
    assert namespace.describe("tune", as_dict=True)["operation"] == "tune"
    assert "Operations:" in namespace.describe()
    assert "change_detection" in repr(namespace)
    assert session.describe("change_detection", "tune") == session.client.describe(
        "change_detection", "tune"
    )
    assert session.modules()[0].id == "change_detection"


def test_modules_are_typed_classes(api, session, helpers, run_routes):
    from amygda_ai_engine_sdk.modules import ChangeDetection, PrognosticsRul

    assert isinstance(session.change_detection, ChangeDetection)
    assert isinstance(session.prognostics.rul, PrognosticsRul)
    session.change_detection.detect(helpers.DS, direction="positive", wait=False)
    body = api.body()
    assert body["operation"] == "detect" and body["config"] == {"direction": "positive"}
    session.change_detection.detect(helpers.DS, {"pre_n": 20}, direction="negative", wait=False)
    assert api.body()["config"] == {"pre_n": 20, "direction": "negative"}  # keywords win
    session.change_detection.detect(helpers.DS, wait=False)
    assert api.body()["config"] == {}  # nothing set: the server's defaults
    with pytest.raises(TypeError, match="directon"):
        session.change_detection.detect(helpers.DS, directon="positive")  # type: ignore[call-arg]


def test_unknown_operation_lists_what_the_server_offers(session, run_routes):
    with pytest.raises(AttributeError, match="The API offers: tune, detect"):
        session.change_detection.optimise  # noqa: B018
    with pytest.raises(AttributeError, match="The API offers: tune, detect"):
        session.change_detection.default_config("optimise")
    with pytest.raises(AttributeError):
        session.change_detection.run("optimise", "ds_x")


def test_namespace_suggest_and_validate(api, session, helpers, base, run_routes):
    api.add("POST", f"{base}/suggest-config", helpers.load("suggestion"))
    api.add("POST", f"{base}/validate", {"ok": True, "issues": [], "resolved_config": {}})
    session.change_detection.suggest_config(
        "tune", helpers.DS, features=["engine_speed"], events=None
    )
    assert api.body()["base_config"] == {"features": ["engine_speed"]}
    assert api.body()["events_dataset_id"] is None
    session.change_detection.validate("tune", helpers.DS, {"n_trials": 5}, direction="positive")
    assert api.body()["config"] == {"n_trials": 5, "direction": "positive"}
    session.change_detection.validate("tune", helpers.DS)
    assert "config" not in api.body()


def test_prognostics_namespace(api, session, helpers, base, run_routes):
    assert session.prognostics.modules == ["rul"]
    session.prognostics.rul.forecast_fleet(
        helpers.DS, feature="risk_score", threshold=40, wait=False
    )
    assert api.body()["module"] == "prognostics.rul" and api.body()["operation"] == "forecast_fleet"
    assert api.body()["config"] == {"feature": "risk_score", "threshold": 40}
    assert "rul" in dir(session.prognostics)
    with pytest.raises(NotFoundError, match=r"prognostics.rct"):
        session.prognostics.rct  # noqa: B018  (this server has no RCT module)
    with pytest.raises(AttributeError, match="The API offers: rul"):
        session.prognostics.other  # noqa: B018


def test_modules_missing_or_added_on_the_server(api, session, helpers, run_routes):
    with pytest.raises(NotFoundError, match="Unknown module 'state_mapping'"):
        session.state_mapping  # noqa: B018
    modules = helpers.load("modules")
    modules["data"].append(dict(modules["data"][0], id="anomaly_ranking"))
    modules["data"].append(dict(modules["data"][0], id="fleet.compare"))
    api.add("GET", "/v1/modules", modules)
    session.client.modules(refresh=True)
    assert session.anomaly_ranking.info.id == "anomaly_ranking"  # a module newer than this SDK
    assert session.fleet.compare.info.id == "fleet.compare"
    with pytest.raises(AttributeError, match="the API offers the modules"):
        session.not_a_module  # noqa: B018
