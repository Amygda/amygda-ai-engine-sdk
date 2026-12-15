"""Runs and their results.

Starting an operation creates a ``Run`` on the server. ``Run.wait`` blocks until it
finishes and returns a ``Result``: the headline ``summary``, result tables as DataFrames,
charts, the resolved ``config`` and the ``provenance`` needed to reproduce every number.
"""

from __future__ import annotations

import os
import pprint
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

import httpx
import pandas as pd
from pydantic import Field

from amygda_ai_engine_sdk._util import as_path, frame_from_parquet, parse_time
from amygda_ai_engine_sdk.errors import (
    ConflictError,
    NotFoundError,
    RunCancelled,
    RunFailed,
    RunTimeout,
    ValidationError,
)
from amygda_ai_engine_sdk.models import (
    ChartSpec,
    DerivedInfo,
    Issue,
    Model,
    Provenance,
    RationaleItem,
    RunError,
    RunEvent,
    TableMeta,
)

if TYPE_CHECKING:
    import plotly.graph_objects as go

    from amygda_ai_engine_sdk.datasets import Dataset
    from amygda_ai_engine_sdk.session import Session

__all__ = ["ProgressArg", "Result", "Run", "Suggestion", "Validation"]

#: ``progress=`` argument: ``None`` (auto), ``True``/``False``, or ``callback(fraction, message)``.
ProgressArg = bool | Callable[[float, str], None] | None

TERMINAL_STATES = frozenset({"succeeded", "failed", "cancelled"})
_POLL_MAX_SECONDS = 5.0
_POLL_GROWTH = 1.5
_SSE_MAX_RECONNECTS = 5
_BAR_WIDTH = 24


class Suggestion(Model):
    """A config proposed by the server for one operation on one dataset.

    Pass it as ``config`` to the operation; print ``explain`` to see why each value was
    chosen.

    Attributes:
        module, operation: what the config is for.
        config: the fully resolved config.
        rationale: one item per decided field: ``field``, ``value``, ``reason``.
        warnings: things to know before running (too few rows, constant features…).
    """

    module: str | None = None
    operation: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    rationale: list[RationaleItem] = Field(default_factory=list)
    warnings: list[Issue] = Field(default_factory=list)

    def explain(self) -> str:
        """Return readable multi-line text: each chosen value with its reason, then warnings."""
        target = f" for {self.module}.{self.operation}" if self.module and self.operation else ""
        lines = [f"Suggested config{target}:"]
        explained = {item.field for item in self.rationale}
        for item in self.rationale:
            lines.append(f"  {item.field} = {item.value!r}")
            lines.append(f"      {item.reason}")
        others = {key: value for key, value in self.config.items() if key not in explained}
        if others:
            lines.append("  Other fields (defaults):")
            lines.extend(f"    {key} = {value!r}" for key, value in others.items())
        if self.warnings:
            lines.append("Warnings:")
            lines.extend(f"  - {issue}" for issue in self.warnings)
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.explain()


class Validation(Model):
    """Outcome of checking a config against the data without running.

    Attributes:
        ok: ``False`` when any issue has severity ``error``.
        issues: errors, warnings and notes.
        resolved_config: the config with every default filled in.
    """

    ok: bool
    issues: list[Issue] = Field(default_factory=list)
    resolved_config: dict[str, Any] = Field(default_factory=dict)

    def raise_for_errors(self) -> None:
        """Raise ``ValidationError`` listing the issues when ``ok`` is false."""
        if self.ok:
            return
        errors = [issue for issue in self.issues if issue.severity == "error"]
        raise ValidationError(
            422,
            "invalid_data",
            f"The config does not fit the data ({len(errors)} error(s)).",
            {"issues": [issue.to_dict() for issue in self.issues]},
        )


@dataclass(frozen=True)
class DerivedInput:
    """A derived output of a finished run, used as the data of another run without saving it.

    Get one with ``Result.derived_input`` and pass it where a dataset goes, e.g.
    ``session.state_mapping.recluster(result.derived_input("state_labels"), min_cluster_size=20)``.
    """

    run_id: str
    name: str


class Run:
    """One execution of an operation.

    Attributes:
        id: ``run_…`` id. Persist it to pick the run up again with ``session.get_run(id)``.
        module, operation: what is running.
        name: the label given at submission.
        state: ``queued``, ``running``, ``succeeded``, ``failed`` or ``cancelled``.
        progress: 0..1.
        message: what the run is doing right now.
        config: the config as submitted.
        resolved_config: the config with defaults filled in (set once the run has started).
        seed: random seed of the run.
        dataset_id, events_dataset_id, inputs: the data the run uses.
        source: ``{"run_id", "derived"}`` when the run read a derived output of an earlier
            run without saving it, else ``None``.
        error: why the run failed (``code``, ``message``, ``details``), else ``None``.
        saved_datasets: derived output name → id of the dataset it was saved as.
        created_at, started_at, finished_at: timestamps (UTC).
    """

    def __init__(self, session: Session, data: dict[str, Any]) -> None:
        self._session = session
        self._http = session._http
        self.id: str = str(data["id"])
        self.module: str = ""
        self.operation: str = ""
        self.name: str | None = None
        self.state: str = "queued"
        self.progress: float = 0.0
        self.message: str | None = None
        self.config: dict[str, Any] = {}
        self.resolved_config: dict[str, Any] | None = None
        self.seed: int = 42
        self.dataset_id: str | None = None
        self.events_dataset_id: str | None = None
        self.inputs: dict[str, str] = {}
        self.source: dict[str, str] | None = None
        self.error: RunError | None = None
        self.saved_datasets: dict[str, str] = {}
        self.created_at: datetime | None = None
        self.started_at: datetime | None = None
        self.finished_at: datetime | None = None
        self._apply(data)

    def _apply(self, data: dict[str, Any]) -> Run:
        self.module = str(data.get("module") or self.module)
        self.operation = str(data.get("operation") or self.operation)
        self.name = data.get("name")
        self.state = str(data.get("state") or "queued")
        self.progress = float(data.get("progress") or 0.0)
        self.message = data.get("message")
        if data.get("config") is not None:
            self.config = dict(data["config"])
        self.resolved_config = data.get("resolved_config") or self.resolved_config
        self.seed = int(data["seed"]) if data.get("seed") is not None else self.seed
        self.dataset_id = data.get("dataset_id")
        self.events_dataset_id = data.get("events_dataset_id")
        self.inputs = dict(data.get("inputs") or {})
        self.source = dict(data["source"]) if data.get("source") else None
        self.error = RunError.model_validate(data["error"]) if data.get("error") else None
        self.saved_datasets = dict(data.get("saved_datasets") or {})
        self.created_at = parse_time(data.get("created_at"))
        self.started_at = parse_time(data.get("started_at"))
        self.finished_at = parse_time(data.get("finished_at"))
        return self

    @property
    def _path(self) -> str:
        return f"{self._session._path}/runs/{self.id}"

    @property
    def done(self) -> bool:
        """Whether the run has finished (succeeded, failed or cancelled)."""
        return self.state in TERMINAL_STATES

    def __repr__(self) -> str:
        return (
            f"Run(id={self.id!r}, {self.module}.{self.operation}, state={self.state!r}, "
            f"progress={self.progress:.0%})"
        )

    def refresh(self) -> Run:
        """Re-read state, progress and message from the server and return the run."""
        return self._apply(self._http.get_json(self._path))

    def iter_progress(
        self, poll_interval: float = 1.0, timeout: float | None = None
    ) -> Iterator[tuple[float, str]]:
        """Yield ``(fraction, message)`` each time the run's progress or state changes, by polling.

        Ends when the run has finished (inspect ``run.state`` afterwards). Polls
        ``GET /runs/{id}``, backing off from ``poll_interval`` up to 5 s.

        Raises:
            RunTimeout: ``timeout`` seconds passed; the run keeps going on the server.
        """
        deadline = None if timeout is None else self._http.clock() + timeout
        delay = max(poll_interval, 0.0)
        last: tuple[float, str] | None = None
        while True:
            current = (self.progress, self.message or self.state)
            if current != last:
                last = current
                yield current
            if self.done:
                return
            if deadline is not None and self._http.clock() >= deadline:
                assert timeout is not None
                raise RunTimeout(self, timeout)
            self._http.sleep(delay)
            delay = min(max(delay, 0.1) * _POLL_GROWTH, _POLL_MAX_SECONDS)
            self.refresh()

    def wait(
        self,
        timeout: float | None = None,
        poll_interval: float = 1.0,
        progress: ProgressArg = None,
    ) -> Result:
        """Block until the run finishes and return its ``Result``.

        Args:
            timeout: seconds to wait; ``None`` waits as long as it takes.
            poll_interval: first delay between status checks (grows up to 5 s).
            progress: ``None`` shows one progress line when in a terminal or notebook;
                ``True`` always shows it; ``False`` is silent; a callable
                ``(fraction, message)`` is called on every change.

        Raises:
            RunFailed: the run failed; ``.code`` and ``.message`` say why.
            RunCancelled: the run was cancelled.
            RunTimeout: not finished within ``timeout``; the run keeps going and can be
                waited on again.
        """
        display = _ProgressDisplay(progress, f"{self.module}.{self.operation}")
        try:
            for fraction, message in self.iter_progress(poll_interval, timeout):
                display.update(fraction, message, self.state)
        finally:
            display.close()
        if self.state == "failed":
            error = self.error or RunError(code="internal_error", message="The run failed.")
            raise RunFailed(self, error.code, error.message, error.details)
        if self.state == "cancelled":
            raise RunCancelled(self)
        return self.result()

    def events(self) -> Iterator[RunEvent]:
        """Stream the run's events (state changes, progress, warnings) over SSE.

        Replays what has already happened, then follows the run live, and stops after the
        terminal state event. A dropped connection is resumed from the last event seen
        (``Last-Event-ID``). The run's ``state``, ``progress`` and ``message`` are updated as
        events arrive.
        """
        last_id: str | None = None
        failures = 0
        draining = False
        while True:
            received = False
            try:
                for message in self._http.sse(f"{self._path}/events", last_event_id=last_id):
                    received = True
                    last_id = message.id or last_id
                    event = RunEvent.model_validate({**message.data, "event": message.event})
                    self._absorb(event)
                    yield event
                    if event.terminal:
                        return
            except httpx.TransportError:
                if failures >= _SSE_MAX_RECONNECTS:
                    raise
            failures = 0 if received else failures + 1
            if draining or failures > _SSE_MAX_RECONNECTS:
                return
            if self.refresh().done:
                # The run finished while the stream was down: one more pass replays the rest.
                draining = True
                continue
            self._http.sleep(min(0.5 * (2**failures), _POLL_MAX_SECONDS))

    def _absorb(self, event: RunEvent) -> None:
        if event.state is not None:
            self.state = event.state
        if event.progress is not None:
            self.progress = event.progress
        if event.message is not None:
            self.message = event.message
        if event.error is not None:
            self.error = event.error

    def cancel(self) -> Run:
        """Ask the server to cancel the run. A run that has already finished is left as it is."""
        try:
            return self._apply(self._http.request("POST", f"{self._path}/cancel").json())
        except ConflictError:
            return self.refresh()

    def result(self) -> Result:
        """Return the ``Result`` of a succeeded run.

        Raises:
            ConflictError: the run has not succeeded (``error.details["state"]`` says where it is).
        """
        payload = self._http.get_json(f"{self._path}/result")
        if self.state != "succeeded":
            self.refresh()
        return Result(self, payload)

    def delete(self) -> None:
        """Delete a finished run and its results. Datasets saved from it are kept."""
        try:
            self._http.request("DELETE", self._path)
        except NotFoundError:
            return


class Result:
    """What a succeeded run produced.

    Attributes:
        run: the ``Run``.
        summary: headline findings as a flat dict (keys are listed by ``describe``).
        config: the resolved config that produced this result (defaults filled in).
        provenance: seed, data fingerprint, library versions, timings.
        warnings: what a careful analyst should know. **Read these before interpreting.**
        diagnostics: ``{"warnings": [...], "info": {...}}`` as returned by the API.
        table_names: names of the result tables, in the operation's declared order.
        charts: chart specifications (render with ``plot``).
        derived: derived datasets that can be saved with ``save_derived``.
        saved_datasets: derived output name → id of the dataset it was saved as.
        artifacts: files the run produced (fetch with ``artifact``).
    """

    def __init__(self, run: Run, data: dict[str, Any]) -> None:
        self.run = run
        self._http = run._http
        self._tables_meta = [TableMeta.model_validate(item) for item in data.get("tables") or []]
        self._frames: dict[str, pd.DataFrame] = {}
        self.summary: dict[str, Any] = dict(data.get("summary") or {})
        self.provenance = Provenance.model_validate(
            data.get("provenance") or {"module": run.module, "operation": run.operation}
        )
        self.config: dict[str, Any] = dict(
            self.provenance.config or run.resolved_config or run.config
        )
        self.diagnostics: dict[str, Any] = dict(data.get("diagnostics") or {})
        self.warnings = [
            Issue.model_validate(item) for item in self.diagnostics.get("warnings") or []
        ]
        self.table_names = [meta.name for meta in self._tables_meta]
        self.charts = [ChartSpec.model_validate(item) for item in data.get("charts") or []]
        self.derived = {
            str(item["name"]): DerivedInfo.model_validate(item)
            for item in data.get("derived_datasets") or []
        }
        self.artifacts: list[dict[str, Any]] = list(data.get("artifacts") or [])

    # ------------------------------------------------------------------- tables

    def table_info(self, name: str) -> TableMeta:
        """Return name, row count, columns and description of a result table (no download)."""
        for meta in self._tables_meta:
            if meta.name == name:
                return meta
        raise KeyError(f"No table {name!r}. Tables: {', '.join(self.table_names) or '(none)'}.")

    def table(self, name: str) -> pd.DataFrame:
        """Return a result table as a DataFrame.

        The whole table is downloaded as Parquet the first time and cached on this object;
        every call returns a fresh copy.

        Raises:
            KeyError: the result has no such table; the message lists the ones it has.
        """
        self.table_info(name)
        if name not in self._frames:
            content = self._http.download(
                f"{self.run._path}/tables/{name}", params={"format": "parquet"}
            )
            assert isinstance(content, bytes)
            self._frames[name] = frame_from_parquet(content)
        return self._frames[name].copy()

    def tables(self) -> dict[str, pd.DataFrame]:
        """Return every result table by name."""
        return {name: self.table(name) for name in self.table_names}

    def to_frame(self) -> pd.DataFrame:
        """Return the operation's primary table (the first one it declares)."""
        if not self.table_names:
            raise KeyError("This result has no tables.")
        return self.table(self.table_names[0])

    # ------------------------------------------------------------------- charts

    def chart(self, chart_id: str) -> ChartSpec:
        """Return a chart specification by id.

        Raises:
            KeyError: no such chart; the message lists the ones the result has.
        """
        for chart in self.charts:
            if chart.id == chart_id:
                return chart
        ids = ", ".join(chart.id for chart in self.charts) or "(none)"
        raise KeyError(f"No chart {chart_id!r}. Charts: {ids}.")

    def plot(self, chart_id: str | None = None, **facets: Any) -> go.Figure:
        """Draw one of the result's charts as a plotly figure.

        Needs the ``plot`` extra (``pip install "amygda-ai-engine-sdk[plot]"``). The figure is
        built from the chart specification and the full result tables, by the same rules the
        web app uses.

        Args:
            chart_id: which chart; ``None`` = the first one.
            **facets: which slice to show for charts split by a column, e.g.
                ``equipment_id="car_1_1", feature="engine_speed"``. Default: the first value.
        """
        from amygda_ai_engine_sdk import plotting

        if chart_id is None:
            if not self.charts:
                raise KeyError("This result has no charts.")
            chart = self.charts[0]
        else:
            chart = self.chart(chart_id)
        known = set(self.table_names)
        tables = {name: self.table(name) for name in chart.table_names() if name in known}
        return plotting.render(chart, tables, **facets)

    # ------------------------------------------------------------------ outputs

    def save_derived(self, name: str | None = None, *, as_name: str | None = None) -> Dataset:
        """Save a derived output as a dataset of the session, ready for other operations.

        Args:
            name: which derived output; may be omitted when the result has exactly one.
            as_name: name of the new dataset (default: ``<run name or operation>_<name>``).

        Saving the same output twice returns the dataset created the first time.
        """
        from amygda_ai_engine_sdk.datasets import Dataset

        if name is None:
            if len(self.derived) != 1:
                raise ValueError(
                    "save_derived() needs a name; this result has the derived outputs: "
                    f"{', '.join(self.derived) or '(none)'}."
                )
            name = next(iter(self.derived))
        elif name not in self.derived:
            raise KeyError(
                f"No derived output {name!r}. Derived outputs: {', '.join(self.derived) or '(none)'}."
            )
        response = self._http.request(
            "POST", f"{self.run._path}/derived/{name}/save", json_body={"name": as_name}
        )
        dataset = Dataset(self.run._session, response.json())
        self.derived[name].saved_dataset_id = dataset.id
        self.run.saved_datasets[name] = dataset.id
        return dataset

    def derived_input(self, name: str | None = None) -> DerivedInput:
        """A derived output as the data of another run, without saving it as a dataset.

        Args:
            name: which derived output; may be omitted when the result has exactly one.

        The other run reads the output from this run's result, so this run must not be deleted
        while it is queued or running. Use ``save_derived`` to keep the output as a dataset.
        """
        if name is None:
            if len(self.derived) != 1:
                raise ValueError(
                    "derived_input() needs a name; this result has the derived outputs: "
                    f"{', '.join(self.derived) or '(none)'}."
                )
            name = next(iter(self.derived))
        elif name not in self.derived:
            raise KeyError(
                f"No derived output {name!r}. Derived outputs: {', '.join(self.derived) or '(none)'}."
            )
        return DerivedInput(self.run.id, name)

    def artifact(self, name: str, path: str | os.PathLike[str] | None = None) -> bytes | Path:
        """Download a file the run produced (e.g. the HTML profile report).

        Returns the bytes, or the path after writing to ``path``. Artifacts embed values from
        your data; treat an HTML artifact like any downloaded file.
        """
        destination = None if path is None else as_path(path)
        return self._http.download(f"{self.run._path}/artifacts/{name}", destination=destination)

    # ------------------------------------------------------------ reproducibility

    @property
    def saved_datasets(self) -> dict[str, str]:
        """Derived output name → id of the dataset it was saved as (with ``save_derived`` on the
        run or ``Result.save_derived``); empty when nothing was saved."""
        saved = {name: info.saved_dataset_id for name, info in self.derived.items()}
        merged = {name: dataset_id for name, dataset_id in saved.items() if dataset_id}
        merged.update(self.run.saved_datasets)
        return merged

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe record of the result: ids, summary, config, provenance, warnings.

        Table rows are not included (only names and row counts).
        """
        return {
            "run_id": self.run.id,
            "session_id": self.run._session.id,
            "module": self.run.module,
            "operation": self.run.operation,
            "state": self.run.state,
            "dataset_id": self.run.dataset_id,
            "events_dataset_id": self.run.events_dataset_id,
            "inputs": dict(self.run.inputs),
            "summary": dict(self.summary),
            "config": dict(self.config),
            "provenance": self.provenance.to_dict(),
            "warnings": [issue.to_dict() for issue in self.warnings],
            "tables": [{"name": meta.name, "rows": meta.rows} for meta in self._tables_meta],
            "charts": [chart.id for chart in self.charts],
            "derived": {name: info.to_dict() for name, info in self.derived.items()},
            "saved_datasets": self.saved_datasets,
        }

    def reproduce(self) -> str:
        """Return a Python script that runs the same analysis again, now or later.

        While the session is open the script re-attaches to it and reuses its data. Once the
        session has ended (closed, deleted or expired) it starts a new session and rebuilds the
        input: samples are loaded again, outputs of earlier runs are recreated by re-running
        those runs, and uploaded data is uploaded again from what you put in the script's
        ``SOURCES`` (the same file path or DataFrame). The resolved config and the seed are
        fixed, so the numbers match as long as the data is the same (the script compares
        ``result.provenance.data_fingerprint`` with the original).
        """
        run = self.run
        plan = _Reproduction(run._session)
        if run.source:
            main = plan.derived_input(run.source["run_id"], run.source["derived"])
        else:
            main = plan.dataset(str(run.dataset_id))
        arguments = [
            f"    {run.module!r},",
            f"    {run.operation!r},",
            f"    {main},",
            "    config=" + _indent_literal(self.config) + ",",
        ]
        if run.events_dataset_id:
            arguments.append(f"    events={plan.dataset(run.events_dataset_id)},")
        else:
            arguments.append("    events=None,  # no events were used")
        if run.inputs:
            refs = ", ".join(f"{key!r}: {plan.dataset(value)}" for key, value in run.inputs.items())
            arguments.append(f"    inputs={{{refs}}},")
        arguments.append(f"    seed={self.provenance.seed},")
        fingerprint = self.provenance.data_fingerprint
        lines = [
            f"# Reproduces run {run.id} ({run.module}.{run.operation}).",
            f"# Data fingerprint then: {fingerprint or 'unknown'}; "
            f"core version: {self.provenance.core_version or 'unknown'}.",
            "from amygda_ai_engine_sdk import Client, NotFoundError",
            "",
        ]
        if plan.sources:
            lines += [
                "# Needed only once the original session has ended: the same data you uploaded,",
                "# as a file path or a DataFrame.",
                "SOURCES = {",
                *(f"    {label!r}: None,  # {note}" for label, note in plan.sources.items()),
                "}",
                "",
            ]
        lines += [
            "client = Client()  # reads AIENGINE_API_KEY and AIENGINE_BASE_URL",
            "data = {}",
            "try:",
            "    # The original session, while it is still open: reuse its data.",
            f"    session = client.get_session({run._session.id!r})",
            *(f"    {line}" for line in plan.live),
            "except NotFoundError:",
            "    # The session has ended: start a new one and rebuild the same input.",
        ]
        if plan.sources:
            lines += [
                "    missing = [label for label, value in SOURCES.items() if value is None]",
                "    if missing:",
                "        raise ValueError(",
                f'            "Session {run._session.id} has ended. Set SOURCES[...] to the same data "',
                '            f"for {missing} and run this again."',
                "        )",
            ]
        lines += [
            f"    session = client.session(name={'reproduce ' + run.id!r}, keep=True)",
            *(f"    {line}" for line in plan.rebuild),
            "result = session.run(",
            *arguments,
            ")",
            "print(result.summary)",
        ]
        if fingerprint:
            lines += [
                f"if result.provenance.data_fingerprint != {fingerprint!r}:",
                '    print("The data differs from the original run, so the numbers can differ.")',
            ]
        return "\n".join(lines) + "\n"

    def __repr__(self) -> str:
        keys = ", ".join(self.summary) or "(none)"
        return (
            f"Result({self.run.module}.{self.run.operation}, state={self.run.state!r}, "
            f"summary keys: {keys})"
        )


def _indent_literal(value: Any) -> str:
    text = pprint.pformat(value, indent=1, width=88, sort_dicts=False)
    return text.replace("\n", "\n    ")


class _Reproduction:
    """Works out how to get every input of a run, in the original session and in a new one.

    ``live`` re-attaches to the datasets of the open session; ``rebuild`` recreates them in a
    new session (samples loaded again, run outputs recreated by re-running the run, uploads
    from ``SOURCES``). Datasets go into ``data[<name>]``.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self.live: list[str] = []
        self.rebuild: list[str] = []
        self.sources: dict[str, str] = {}
        self._live_done: dict[str, str] = {}
        self._rebuilt: dict[str, str] = {}
        self._labels: set[str] = set()
        self._steps = 0

    def _label(self, name: str) -> str:
        label, number = name or "dataset", 2
        while label in self._labels:
            label, number = f"{name}_{number}", number + 1
        self._labels.add(label)
        return label

    def dataset(self, dataset_id: str) -> str:
        """``data[<label>]`` for a dataset the run reads directly."""
        if dataset_id not in self._live_done:
            ref = self._rebuild_dataset(dataset_id)
            self._live_done[dataset_id] = ref
            self.live.append(f"{ref} = session.dataset({dataset_id!r})")
        return self._live_done[dataset_id]

    def derived_input(self, run_id: str, name: str) -> str:
        """A derived output used without saving it (``Result.derived_input``)."""
        self.live.append(f"source = session.get_run({run_id!r}).result()")
        self.rebuild.append(f"source = {self._rerun(run_id, save=None)}")
        return f"source.derived_input({name!r})"

    def _rebuild_dataset(self, dataset_id: str) -> str:
        if dataset_id in self._rebuilt:
            return self._rebuilt[dataset_id]
        try:
            dataset = self._session.dataset(dataset_id)
        except NotFoundError:
            label = self._label(dataset_id)
            ref = f"data[{label!r}]"
            self.sources[label] = f"dataset {dataset_id}, no longer in the session"
            self.rebuild.append(f"{ref} = session.upload(SOURCES[{label!r}], name={label!r})")
            self._rebuilt[dataset_id] = ref
            return ref
        label = self._label(dataset.name)
        ref = f"data[{label!r}]"
        source = dataset.source or {}
        kind = source.get("type") or dataset.origin
        upload = "upload_events" if dataset.kind == "events" else "upload"
        mapping = f", mapping={dataset.mapping!r}" if dataset.mapping else ""
        if kind == "sample" and source.get("sample"):
            self.rebuild.append(
                f"{ref} = session.load_sample({source['sample']!r}, name={label!r}, "
                "with_events=False)"
            )
        elif kind == "derived" and source.get("run_id"):
            step = self._rerun(str(source["run_id"]), save=str(source.get("name") or ""))
            self.rebuild.append(
                f"{ref} = session.dataset({step}.saved_datasets[{source.get('name')!r}])"
            )
        else:
            if kind == "upload" and source.get("filename"):
                note = f"uploaded as {source['filename']}"
            elif kind == "connector":
                where = source.get("table") or source.get("query") or "a database"
                note = f"loaded from {where}"
            else:
                note = f"the data of dataset {dataset_id}"
            self.sources[label] = note
            self.rebuild.append(
                f"{ref} = session.{upload}(SOURCES[{label!r}], name={label!r}{mapping})"
            )
        self._rebuilt[dataset_id] = ref
        if dataset.kind != "events" and dataset.events_dataset_id and kind != "derived":
            events = self._rebuild_dataset(dataset.events_dataset_id)
            self.rebuild.append(f"{ref} = {ref}.link_events({events})")
        return ref

    def _rerun(self, run_id: str, *, save: str | None) -> str:
        """Lines that run an earlier run again in the new session; returns the result's name."""
        earlier = self._session.get_run(run_id)
        if earlier.source:
            source_step = self._rerun(earlier.source["run_id"], save=None)
            data = f"{source_step}.derived_input({earlier.source['derived']!r})"
        else:
            data = self._rebuild_dataset(str(earlier.dataset_id))
        arguments = [repr(earlier.module), repr(earlier.operation), data]
        arguments.append(f"config={earlier.resolved_config or earlier.config!r}")
        if earlier.events_dataset_id:
            arguments.append(f"events={self._rebuild_dataset(earlier.events_dataset_id)}")
        else:
            arguments.append("events=None")
        if earlier.inputs:
            refs = ", ".join(
                f"{key!r}: {self._rebuild_dataset(value)}" for key, value in earlier.inputs.items()
            )
            arguments.append(f"inputs={{{refs}}}")
        arguments.append(f"seed={earlier.seed}")
        if save:
            arguments.append(f"save_derived=[{save!r}]")
        self._steps += 1
        name = f"step_{self._steps}"
        self.rebuild.append(f"{name} = session.run({', '.join(arguments)})  # was {run_id}")
        return name


class _ProgressDisplay:
    """One-line progress display for terminals and notebooks, or a user callback."""

    def __init__(self, progress: ProgressArg, label: str, stream: TextIO | None = None) -> None:
        self._callback = progress if callable(progress) else None
        self._stream = stream if stream is not None else sys.stderr
        self._label = label
        self._width = 0
        if self._callback is not None or progress is False:
            self._show = False
        elif progress is True:
            self._show = True
        else:
            self._show = _interactive(self._stream)

    def update(self, fraction: float, message: str, state: str) -> None:
        if self._callback is not None:
            self._callback(fraction, message)
            return
        if not self._show:
            return
        fraction = min(max(fraction, 0.0), 1.0)
        filled = round(fraction * _BAR_WIDTH)
        bar = "#" * filled + "." * (_BAR_WIDTH - filled)
        text = f"{self._label} [{bar}] {fraction:4.0%} {state}"
        if message and message != state:
            text += f": {message}"
        text = text[:160]
        padding = " " * max(self._width - len(text), 0)
        self._width = len(text)
        self._stream.write(f"\r{text}{padding}")
        self._stream.flush()

    def close(self) -> None:
        if self._show and self._width:
            self._stream.write("\n")
            self._stream.flush()


def _interactive(stream: TextIO) -> bool:
    """Whether output goes to a person: a TTY, or a Jupyter kernel."""
    if "ipykernel" in sys.modules:
        return True
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())
