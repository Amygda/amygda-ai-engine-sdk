"""Run (polling, SSE, cancel) and Result (tables, charts, derived, provenance, reproduce)."""

from __future__ import annotations

import io
import json

import httpx
import numpy as np
import pandas as pd
import pytest

from amygda_ai_engine_sdk import (
    ConflictError,
    Dataset,
    Result,
    Run,
    RunCancelled,
    RunFailed,
    RunTimeout,
    Suggestion,
)
from amygda_ai_engine_sdk.runs import _ProgressDisplay


@pytest.fixture
def path(helpers):
    return f"/v1/sessions/{helpers.SID}/runs/{helpers.RUN}"


def _state(helpers, state: str, progress: float, message: str | None = None, **extra):
    return dict(helpers.load("run"), state=state, progress=progress, message=message, **extra)


@pytest.fixture
def run(session, helpers):
    return Run(session, _state(helpers, "queued", 0.0))


@pytest.fixture
def result(api, session, helpers, path) -> Result:
    done = _state(helpers, "succeeded", 1.0, resolved_config={"n_trials": 120})
    api.add("GET", f"{path}/result", helpers.load("run_result"))
    return Run(session, done).result()


def _sse(*events: tuple[int, str, dict]) -> httpx.Response:
    text = "".join(
        f"id: {seq}\nevent: {name}\ndata: {json.dumps(data)}\n\n" for seq, name, data in events
    )
    return httpx.Response(
        200,
        content=(": keep-alive\n\n" + text).encode(),
        headers={"Content-Type": "text/event-stream"},
    )


# ----------------------------------------------------------------------- waiting


def test_wait_polls_with_backoff_and_reports_progress(api, run, helpers, path):
    api.add("GET", path, [
        _state(helpers, "queued", 0.0),
        _state(helpers, "running", 0.1, "Tuning: trial 10/120"),
        _state(helpers, "running", 0.1, "Tuning: trial 10/120"),
        _state(helpers, "running", 0.8, "Tuning: trial 100/120"),
        _state(helpers, "succeeded", 1.0, "Done", resolved_config={"n_trials": 120}),
    ])  # fmt: skip
    api.add("GET", f"{path}/result", helpers.load("run_result"))
    seen: list[tuple[float, str]] = []
    result = run.wait(
        poll_interval=1.0, progress=lambda fraction, message: seen.append((fraction, message))
    )
    assert isinstance(result, Result) and run.state == "succeeded" and run.done
    assert seen == [
        (0.0, "queued"),
        (0.1, "Tuning: trial 10/120"),
        (0.8, "Tuning: trial 100/120"),
        (1.0, "Done"),
    ]
    assert api.sleeps == [1.0, 1.5, 2.25, 3.375, 5.0]  # grows by 1.5x, capped at 5 s
    assert result.config == {
        "features": ["engine_speed"],
        "objective": "recall",
        "direction": "both",
        "n_trials": 120,
    }


def test_wait_raises_run_failed(api, run, helpers, path):
    error = {
        "code": "insufficient_data",
        "message": "Only 12 rows for car_1_4.",
        "details": {"rows": 12},
    }
    api.add("GET", path, _state(helpers, "failed", 0.3, error=error))
    with pytest.raises(RunFailed, match="Only 12 rows") as caught:
        run.wait(progress=False)
    assert caught.value.run is run and caught.value.code == "insufficient_data"
    assert caught.value.details == {"rows": 12}
    assert api.calls("GET", f"{path}/result") == []


def test_wait_raises_run_cancelled(api, run, helpers, path):
    api.add("GET", path, _state(helpers, "cancelled", 0.3))
    with pytest.raises(RunCancelled) as caught:
        run.wait(progress=False)
    assert caught.value.run.state == "cancelled"


def test_wait_times_out_but_run_keeps_going(api, run, helpers, path):
    api.add("GET", path, _state(helpers, "running", 0.2))
    with pytest.raises(RunTimeout, match="still running on the server") as caught:
        run.wait(timeout=10, progress=False)
    assert caught.value.run is run and caught.value.timeout == 10
    assert sum(api.sleeps) >= 10
    api.add("GET", path, _state(helpers, "succeeded", 1.0))
    api.add("GET", f"{path}/result", helpers.load("run_result"))
    assert run.wait(progress=False).summary["total_changes"] == 14  # waiting again works


def test_iter_progress_yields_changes(api, run, helpers, path):
    api.add(
        "GET",
        path,
        [_state(helpers, "running", 0.5, "half"), _state(helpers, "succeeded", 1.0, "done")],
    )
    assert list(run.iter_progress(poll_interval=0.2)) == [
        (0.0, "queued"),
        (0.5, "half"),
        (1.0, "done"),
    ]


def test_progress_display_line(api, session, helpers, path):
    stream = io.StringIO()
    display = _ProgressDisplay(True, "change_detection.tune", stream)
    display.update(0.0, "queued", "queued")
    display.update(0.42, "Tuning engine_speed: trial 50/120", "running")
    display.update(1.0, "Done", "succeeded")
    display.close()
    lines = stream.getvalue().split("\r")
    assert lines[1].startswith("change_detection.tune [........................]   0% queued")
    assert "[##########..............]  42% running: Tuning engine_speed: trial 50/120" in lines[2]
    assert "[########################] 100% succeeded: Done" in lines[3]
    assert stream.getvalue().endswith("\n")
    # A shorter line is padded so that it overwrites the longer one before it.
    assert len(lines[3].rstrip("\n")) >= len(lines[2])


def test_progress_display_modes(monkeypatch):
    silent = io.StringIO()
    for mode in (False, None):  # None = auto: a StringIO is not a terminal
        display = _ProgressDisplay(mode, "x", silent)
        display.update(0.5, "m", "running")
        display.close()
    assert silent.getvalue() == ""
    monkeypatch.setitem(__import__("sys").modules, "ipykernel", object())
    notebook = io.StringIO()
    display = _ProgressDisplay(None, "x", notebook)  # a Jupyter kernel counts as interactive
    display.update(0.5, "m", "running")
    assert "50%" in notebook.getvalue()


# --------------------------------------------------------------------------- SSE


def test_events_stream(api, run, helpers, path):
    issue = {
        "severity": "warning",
        "code": "constant_feature",
        "message": "x",
        "column": "boost_pressure",
    }
    api.add("GET", f"{path}/events", _sse(
        (1, "state", {"run_id": helpers.RUN, "seq": 1, "at": "2026-11-29T12:10:00Z", "state": "queued", "queue_position": 1}),
        (2, "state", {"seq": 2, "state": "running"}),
        (3, "progress", {"seq": 3, "progress": 0.08, "message": "Tuning engine_speed: trial 10/120"}),
        (4, "warning", {"seq": 4, "issue": issue}),
        (9, "state", {"seq": 9, "state": "succeeded", "progress": 1.0, "duration_seconds": 99.2}),
        (10, "progress", {"seq": 10, "progress": 0.5}),
    ))  # fmt: skip
    events = list(run.events())
    assert [event.event for event in events] == ["state", "state", "progress", "warning", "state"]
    assert events[0].queue_position == 1 and events[0].at.year == 2026
    assert events[2].progress == 0.08 and events[3].issue.column == "boost_pressure"
    assert events[4].terminal and events[4].duration_seconds == 99.2
    assert run.state == "succeeded" and run.progress == 1.0  # nothing after the terminal event
    request = api.calls("GET", f"{path}/events")[0]
    assert (
        request.headers["Accept"] == "text/event-stream" and "Last-Event-ID" not in request.headers
    )


def test_events_resume_with_last_event_id(api, run, helpers, path):
    api.add("GET", f"{path}/events", [
        _sse((1, "state", {"state": "running"}), (2, "progress", {"progress": 0.3, "message": "a"})),
        httpx.ReadError("connection dropped"),
        _sse((3, "progress", {"progress": 0.9, "message": "b"}), (4, "state", {"state": "failed", "error": {"code": "timeout", "message": "Too slow."}})),
    ])  # fmt: skip
    api.add("GET", path, _state(helpers, "running", 0.3))
    events = list(run.events())
    assert [event.seq or event.progress or event.state for event in events] == [
        "running",
        0.3,
        0.9,
        "failed",
    ]
    resumed = [
        request.headers.get("Last-Event-ID") for request in api.calls("GET", f"{path}/events")
    ]
    assert resumed == [None, "2", "2"]
    assert run.state == "failed" and run.error.code == "timeout"


def test_events_drain_when_run_finished_while_disconnected(api, run, helpers, path):
    api.add("GET", f"{path}/events", [
        _sse((1, "state", {"state": "running"})),
        _sse((2, "state", {"state": "succeeded", "progress": 1.0})),
    ])  # fmt: skip
    api.add("GET", path, _state(helpers, "succeeded", 1.0))
    events = list(run.events())
    assert [event.state for event in events] == ["running", "succeeded"]
    assert api.sleeps == []


def test_events_give_up_on_a_dead_stream(api, run, helpers, path):
    api.add("GET", f"{path}/events", _sse())
    api.add("GET", path, _state(helpers, "running", 0.3))
    assert list(run.events()) == []
    assert len(api.calls("GET", f"{path}/events")) == 6


# --------------------------------------------------------------- cancel / delete


def test_cancel_result_delete(api, run, helpers, path):
    api.add(
        "POST",
        f"{path}/cancel",
        httpx.Response(202, json=_state(helpers, "running", 0.4, cancel_requested=True)),
    )
    assert run.cancel() is run and run.state == "running"
    api.add("POST", f"{path}/cancel", helpers.error(409, "run_not_cancellable"))
    api.add("GET", path, _state(helpers, "succeeded", 1.0))
    assert run.cancel().state == "succeeded"  # already finished: left as it is

    api.add("GET", f"{path}/result", helpers.error(409, "run_not_finished", state="running"))
    with pytest.raises(ConflictError) as caught:
        run.result()
    assert caught.value.details["state"] == "running"

    api.add("DELETE", path, [httpx.Response(204), helpers.error(404, "run_not_found")])
    run.delete()
    run.delete()


# ------------------------------------------------------------------------ Result


def test_result_fields(result, helpers):
    assert result.summary == {"features_tuned": 1, "total_changes": 14, "positive_changes": 8,
                              "negative_changes": 6, "best_score": 100.0}  # fmt: skip
    assert result.table_names == ["parameters", "changes", "series"]
    assert result.table_info("changes").rows == 14
    assert result.provenance.seed == 42 and result.provenance.data_fingerprint == "sha256:3b1f0c"
    assert (
        result.provenance.core_version == "2.0.0"
        and result.provenance.library_versions["optuna"] == "4.1.0"
    )
    assert result.config["direction"] == "both"
    assert [str(issue) for issue in result.warnings] == [
        "warning: boost_pressure is constant and was skipped. (constant_feature) [boost_pressure]"
    ]
    assert result.diagnostics["info"] == {}
    assert result.derived["change_scores"].role == "change_scores"
    assert result.chart("ewma_series").kind == "line"
    assert result.charts[0].table_names() == ["series", "changes", "events"]
    with pytest.raises(KeyError, match="Charts: ewma_series"):
        result.chart("nope")
    text = repr(result)
    assert "change_detection.tune" in text and "succeeded" in text and "total_changes" in text


def test_result_tables_download_once(api, result, helpers, path):
    changes = pd.DataFrame(
        {
            "equipment_id": ["007", "car_1_3"],
            "start_time": pd.to_datetime(["2024-07-06", "2024-08-20"]),
            "n_points": [3, 1],
            "peak_confidence": [1.82, np.nan],
        }
    )
    served = {"parameters": pd.DataFrame({"feature": ["engine_speed"], "forget_factor": [0.9]}),
              "changes": changes, "series": pd.DataFrame({"timestamp": pd.to_datetime(["2024-06-01"])})}  # fmt: skip
    for name, frame in served.items():
        api.add(
            "GET",
            f"{path}/tables/{name}",
            httpx.Response(200, content=helpers.parquet_bytes(frame)),
        )
    table = result.table("changes")
    pd.testing.assert_frame_equal(table, changes)
    assert table["equipment_id"].iloc[0] == "007" and np.isnan(table["peak_confidence"].iloc[1])
    assert api.last().url.params["format"] == "parquet"
    table.loc[0, "n_points"] = 999  # callers get a copy
    assert result.table("changes")["n_points"].tolist() == [3, 1]
    assert len(api.calls("GET", f"{path}/tables/changes")) == 1
    assert result.to_frame()["feature"].tolist() == ["engine_speed"]  # first declared table
    assert list(result.tables()) == ["parameters", "changes", "series"]
    assert len(api.calls("GET", f"{path}/tables/parameters")) == 1
    with pytest.raises(KeyError, match="Tables: parameters, changes, series"):
        result.table("nope")


def test_result_plot_fetches_the_tables_the_chart_reads(api, result, helpers, path):
    pytest.importorskip("plotly")
    series = pd.DataFrame(
        {
            "feature": ["engine_speed"] * 4,
            "equipment_id": ["car_1_1", "car_1_1", "car_1_2", "car_1_2"],
            "timestamp": pd.to_datetime(["2024-06-01", "2024-06-02"] * 2),
            "value": [1.0, 2.0, 3.0, 4.0],
            "ewma_mean": [1.0, 1.5, 3.0, 3.5],
        }
    )
    changes = pd.DataFrame(
        {
            "feature": ["engine_speed"],
            "equipment_id": ["car_1_2"],
            "start_time": pd.to_datetime(["2024-06-02"]),
            "end_time": pd.to_datetime(["2024-06-02"]),
            "direction": ["positive"],
        }
    )
    api.add(
        "GET", f"{path}/tables/series", httpx.Response(200, content=helpers.parquet_bytes(series))
    )
    api.add(
        "GET", f"{path}/tables/changes", httpx.Response(200, content=helpers.parquet_bytes(changes))
    )
    figure = result.plot("ewma_series", equipment_id="car_1_2")
    assert [trace.name for trace in figure.data] == ["Signal", "Smoothed trend", "Positive change"]
    assert list(figure.data[0].y) == [3.0, 4.0]
    # "events" is named by the chart but is not a table of this result: it is not requested.
    assert api.calls("GET", f"{path}/tables/events") == []
    assert result.plot().layout.title.text.startswith("Change detection")  # first chart by default


def test_saved_datasets_on_the_result(result):
    assert result.saved_datasets == {}
    # saved by the server because the run was submitted with save_derived=[...]
    result.derived["change_scores"].saved_dataset_id = "ds_server"
    assert result.saved_datasets == {"change_scores": "ds_server"}
    assert result.to_dict()["saved_datasets"] == {"change_scores": "ds_server"}
    assert result.to_dict()["dataset_id"] == result.run.dataset_id


def test_save_derived(api, result, session, helpers, path):
    saved = dict(
        helpers.load("dataset"), id="ds_scores", origin="derived", derived_role="change_scores"
    )
    api.add("POST", f"{path}/derived/change_scores/save", httpx.Response(201, json=saved))
    dataset = result.save_derived()
    assert isinstance(dataset, Dataset) and dataset.derived_role == "change_scores"
    assert api.body() == {"name": None}
    assert result.run.saved_datasets == {"change_scores": "ds_scores"}
    assert result.derived["change_scores"].saved_dataset_id == "ds_scores"
    assert result.saved_datasets == {"change_scores": "ds_scores"}
    result.save_derived("change_scores", as_name="scores v2")
    assert api.body() == {"name": "scores v2"}
    with pytest.raises(KeyError, match="Derived outputs: change_scores"):
        result.save_derived("nope")
    result.derived["other"] = result.derived["change_scores"]
    with pytest.raises(ValueError, match="needs a name"):
        result.save_derived()


def test_derived_input(result):
    assert result.derived_input().name == "change_scores"
    assert result.derived_input("change_scores").run_id == result.run.id
    with pytest.raises(KeyError, match="Derived outputs"):
        result.derived_input("nope")


def test_artifact(api, result, path, tmp_path):
    api.add(
        "GET",
        f"{path}/artifacts/profile_report",
        lambda request: httpx.Response(200, content=b"<html>report</html>"),
    )
    assert result.artifact("profile_report") == b"<html>report</html>"
    target = tmp_path / "report.html"
    assert result.artifact("profile_report", target) == target
    assert target.read_bytes() == b"<html>report</html>"


def test_to_dict_is_json_safe(result, helpers):
    record = result.to_dict()
    assert json.loads(json.dumps(record)) == record
    assert record["run_id"] == helpers.RUN and record["session_id"] == helpers.SID
    assert record["summary"]["total_changes"] == 14
    assert record["config"]["n_trials"] == 120
    assert record["provenance"]["seed"] == 42
    assert record["warnings"][0]["code"] == "constant_feature"
    assert record["tables"][1] == {"name": "changes", "rows": 14}
    assert record["charts"] == ["ewma_series"]


EVENTS_DS = "ds_01jdw3k8q2m5x7r9t1v3y5z7c1"


def _events_dataset(helpers):
    return dict(
        helpers.load("dataset"),
        id=EVENTS_DS,
        name="rail_events",
        kind="events",
        origin="sample",
        source={"type": "sample", "sample": "rail_events"},
        events_dataset_id=None,
    )


def test_reproduce_reattaches_while_the_session_is_open(api, client, result, helpers, monkeypatch):
    base = f"/v1/sessions/{helpers.SID}"
    api.add("GET", f"{base}/datasets/{helpers.DS}", helpers.load("dataset"))
    api.add("GET", f"{base}/datasets/{EVENTS_DS}", _events_dataset(helpers))
    snippet = result.reproduce()
    compile(snippet, "<reproduce>", "exec")
    assert f"session = client.get_session('{helpers.SID}')" in snippet
    assert f"data['rail_demo'] = session.dataset('{helpers.DS}')" in snippet
    assert "'rail_demo': None,  # uploaded as rail_demo.csv" in snippet
    assert "data['rail_events'] = session.load_sample('rail_events'" in snippet
    assert "events=data['rail_events']," in snippet
    assert "seed=42," in snippet and "sha256:3b1f0c" in snippet

    # Execute it against the fake API while the session is open.
    done = dict(helpers.load("run"), state="succeeded", progress=1.0)
    api.add("POST", f"{base}/runs", httpx.Response(202, json=done))
    api.add("GET", f"{base}/runs/{helpers.RUN}", done)
    monkeypatch.setattr("amygda_ai_engine_sdk.Client", lambda: client)
    namespace: dict = {}
    exec(snippet, namespace)
    body = json.loads(api.calls("POST", f"{base}/runs")[0].content)
    assert body["module"] == "change_detection" and body["operation"] == "tune"
    assert body["dataset_id"] == helpers.DS and body["seed"] == 42
    assert body["config"] == result.config
    assert body["events_dataset_id"] == EVENTS_DS
    assert namespace["result"].summary == result.summary


def test_reproduce_after_the_session_ended_asks_for_the_uploaded_data(
    api, client, result, helpers, monkeypatch
):
    base = f"/v1/sessions/{helpers.SID}"
    api.add("GET", f"{base}/datasets/{helpers.DS}", helpers.load("dataset"))
    api.add("GET", f"{base}/datasets/{EVENTS_DS}", _events_dataset(helpers))
    snippet = result.reproduce()
    api.routes.pop(("GET", base))  # the session has ended
    monkeypatch.setattr("amygda_ai_engine_sdk.Client", lambda: client)
    with pytest.raises(ValueError, match=r"has ended\. Set SOURCES"):
        exec(snippet, {})
    rebuild = snippet.split("except NotFoundError:")[1]
    assert "session = client.session(name='reproduce run_" in rebuild
    assert (
        "data['rail_demo'] = session.upload(SOURCES['rail_demo'], name='rail_demo', mapping="
        in rebuild
    )
    assert "data['rail_demo'] = data['rail_demo'].link_events(data['rail_events'])" not in rebuild


def test_reproduce_rebuilds_derived_data_by_rerunning_the_earlier_run(api, session, helpers, path):
    base = f"/v1/sessions/{helpers.SID}"
    derived = dict(
        helpers.load("dataset"),
        id="ds_scores",
        name="tune_change_scores",
        origin="derived",
        source={"type": "derived", "run_id": "run_tune", "name": "change_scores"},
        events_dataset_id=EVENTS_DS,
    )
    sample = dict(
        helpers.load("dataset"),
        id="ds_sample",
        name="rail_sample",
        origin="sample",
        source={"type": "sample", "sample": "rail"},
        events_dataset_id=EVENTS_DS,
    )
    earlier = dict(
        helpers.load("run"),
        id="run_tune",
        state="succeeded",
        dataset_id="ds_sample",
        events_dataset_id=EVENTS_DS,
        resolved_config={"n_trials": 30},
        seed=7,
    )
    api.add("GET", f"{base}/datasets/ds_scores", derived)
    api.add("GET", f"{base}/datasets/ds_sample", sample)
    api.add("GET", f"{base}/datasets/{EVENTS_DS}", _events_dataset(helpers))
    api.add("GET", f"{base}/runs/run_tune", earlier)
    done = dict(
        helpers.load("run"),
        state="succeeded",
        dataset_id="ds_scores",
        events_dataset_id=None,
        inputs={"secondary": "ds_sample"},
    )
    api.add("GET", f"{path}/result", helpers.load("run_result"))
    snippet = Run(session, done).result().reproduce()
    compile(snippet, "<reproduce>", "exec")
    assert "SOURCES" not in snippet  # everything can be rebuilt without the user's files
    assert "events=None,  # no events were used" in snippet
    assert "inputs={'secondary': data['rail_sample']}," in snippet
    assert "data['rail_sample'] = session.load_sample('rail', name='rail_sample'" in snippet
    assert "data['rail_sample'] = data['rail_sample'].link_events(data['rail_events'])" in snippet
    assert (
        "step_1 = session.run('change_detection', 'tune', data['rail_sample'], "
        "config={'n_trials': 30}, events=data['rail_events'], seed=7, "
        "save_derived=['change_scores'])  # was run_tune"
    ) in snippet
    assert (
        "data['tune_change_scores'] = session.dataset(step_1.saved_datasets['change_scores'])"
        in snippet
    )


def test_suggestion_explain(helpers):
    suggestion = Suggestion.model_validate(
        dict(
            helpers.load("suggestion"),
            warnings=[{"severity": "warning", "code": "few_rows", "message": "Only 40 rows."}],
        )
    )
    text = suggestion.explain()
    assert text.splitlines()[0] == "Suggested config for change_detection.tune:"
    assert "  objective = 'change_count'" in text
    assert "No events dataset is linked" in text
    assert "    n_trials = 120" in text  # fields without a rationale are still listed
    assert "warning: Only 40 rows. (few_rows)" in text
    assert str(suggestion) == text
