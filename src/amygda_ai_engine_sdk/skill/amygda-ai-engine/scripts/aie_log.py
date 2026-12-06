"""Session state and run log for agents using the Amygda ai-engine skill.

Agents usually run one short Python process per step, so the session id, the dataset ids and a
record of every run have to live on disk between steps. Everything is kept in one work folder,
``aie-work/`` in the current directory (override with the ``AIE_WORKDIR`` environment variable):

- ``state.json``: session id and name, API base URL, dataset ids by label. Never the API key.
- ``runs.jsonl``: one JSON line per recorded run: the question it answered, the config used,
  what was changed from the suggestion and why, summary, warnings and provenance.
- ``reproduce/<run_id>.py``: a script that re-runs that one analysis in the same session
  (``Result.reproduce()``); it stops working when the session ends.
- ``rerun.py``: one standalone script that rebuilds every recorded step in a **new** session,
  from the data sources given to :func:`source`. Rewritten after every :func:`record`.
- ``figures/``: charts written with :func:`figure`, :func:`fleet_figure` and :func:`review_page`.

Use it from a step script::

    import sys; sys.path.insert(0, "<skill folder>/scripts")
    import aie_log
    from amygda_ai_engine_sdk import Client

    session = aie_log.attach(Client())
    dataset = aie_log.dataset(session, "fleet")

or from the shell: ``python aie_log.py runs`` lists the recorded runs, ``python aie_log.py
state`` prints the state, ``python aie_log.py show <run_id>`` prints one record.

Only the Python standard library is imported here; the SDK objects are passed in.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WORKDIR_ENV = "AIE_WORKDIR"
DEFAULT_WORKDIR = "aie-work"
STATE_FILE = "state.json"
RUNS_FILE = "runs.jsonl"
REPRODUCE_DIR = "reproduce"
FIGURES_DIR = "figures"
RERUN_FILE = "rerun.py"


def workdir() -> Path:
    """Return the work folder, creating it when needed."""
    path = Path(os.environ.get(WORKDIR_ENV) or DEFAULT_WORKDIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _id(obj: Any) -> str:
    return str(getattr(obj, "id", obj))


# ------------------------------------------------------------------------ state


def load_state() -> dict[str, Any]:
    """Return the saved state, or an empty state when nothing was saved yet."""
    path = workdir() / STATE_FILE
    if not path.is_file():
        return {"session_id": None, "datasets": {}}
    state: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    state.setdefault("datasets", {})
    return state


def save_state(session: Any = None, **datasets: Any) -> dict[str, Any]:
    """Remember the session and datasets (by label) for later steps; returns the new state.

    ``datasets`` maps a label of your choice to a ``Dataset`` or a dataset id, for example
    ``save_state(session, fleet=dataset, failures=events)``. Labels are merged into what is
    already saved. Starting a different session clears the saved dataset ids.
    """
    state = load_state()
    if session is not None:
        session_id = _id(session)
        if state.get("session_id") not in (None, session_id):
            state["datasets"] = {}
        state["session_id"] = session_id
        state["session_name"] = getattr(session, "name", None)
        client = getattr(session, "client", None)
        base_url = getattr(client, "base_url", None)
        if base_url:
            state["base_url"] = str(base_url)
    for label, dataset in datasets.items():
        state["datasets"][label] = _id(dataset)
    state["updated_at"] = _now()
    (workdir() / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


class SessionEnded(RuntimeError):
    """The saved session no longer exists on the server (its data is gone)."""


def attach(client: Any) -> Any:
    """Re-attach to the saved session (``keep=True``: leaving the script does not delete it).

    Raises:
        SessionEnded: the session has ended: it was idle past its time limit, was deleted, or
            was created with another API key. The message says how to rebuild it.
    """
    state = load_state()
    session_id = state.get("session_id")
    if not session_id:
        raise RuntimeError(
            f"No session saved in {workdir() / STATE_FILE}; create one with client.session(...) "
            "and call save_state(session) first."
        )
    try:
        return client.get_session(session_id)
    except Exception as exc:
        if type(exc).__name__ != "NotFoundError":
            raise
        rerun = workdir() / RERUN_FILE
        last = state.get("updated_at") or "unknown"
        how = (
            f"Rebuild it in a new session with aie_log.rebuild(client) (runs {rerun})."
            if rerun.is_file()
            else "Start a new session and load the data again."
        )
        raise SessionEnded(
            f"Session {session_id} has ended (last saved {last}): it was idle past its time "
            f"limit, was deleted, or belongs to another API key, and its data is gone. {how}"
        ) from exc


def dataset(session: Any, label: str) -> Any:
    """Return the saved dataset ``label`` (falls back to a dataset of that name in the session)."""
    dataset_id = load_state()["datasets"].get(label)
    return session.dataset(dataset_id or label)


def source(
    label: str,
    *,
    upload: str | None = None,
    upload_events: str | None = None,
    sample: str | None = None,
    code: str | None = None,
    mapping: dict[str, Any] | None = None,
    events: str | None = None,
) -> dict[str, Any]:
    """Remember how dataset ``label`` was made, so ``rerun.py`` can make it again.

    Give exactly one of ``upload`` (a file path), ``upload_events`` (an events file),
    ``sample`` (a sample name) or ``code`` (Python lines that assign ``data["<label>"]``, for
    example a database load; read passwords from ``os.environ``, never write them).
    ``mapping`` is what you passed to ``set_mapping``; ``events`` is the label of the events
    dataset linked to it. Call it when the dataset is created, next to ``save_state``.
    """
    given = {"upload": upload, "upload_events": upload_events, "sample": sample, "code": code}
    kinds = [kind for kind, value in given.items() if value is not None]
    if len(kinds) != 1:
        raise ValueError("source() needs exactly one of upload, upload_events, sample or code")
    entry: dict[str, Any] = {"kind": kinds[0], "value": given[kinds[0]]}
    if mapping:
        entry["mapping"] = dict(mapping)
    if events:
        entry["events"] = events
    state = load_state()
    state.setdefault("sources", {})[label] = entry
    state["updated_at"] = _now()
    (workdir() / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    write_rerun()
    return entry


# ---------------------------------------------------------------------- run log


def _changes(suggested: dict[str, Any], used: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        key: {"suggested": suggested.get(key), "used": used.get(key)}
        for key in sorted(set(suggested) | set(used))
        if key in used and suggested.get(key) != used.get(key)
    }


def record(
    result: Any,
    *,
    question: str,
    reasons: dict[str, str] | None = None,
    suggestion: Any = None,
    note: str | None = None,
    in_rerun: bool = True,
) -> dict[str, Any]:
    """Append a run to ``runs.jsonl``, write its reproduce script and update ``rerun.py``.

    Args:
        result: the SDK ``Result``.
        question: what this run was meant to answer, in the user's terms.
        reasons: config field to the reason it was set as it was (every field you changed
            from the suggestion should have one).
        suggestion: the ``Suggestion`` the config started from, if any. The fields that differ
            between it and the config you sent are recorded under ``changed_from_suggestion``.
        note: anything else worth keeping (for example, what the user asked to try).
        in_rerun: ``False`` leaves the run out of ``rerun.py`` (a trial you discarded).
    """
    entry: dict[str, Any] = dict(result.to_dict())
    provenance = entry.get("provenance") or {}
    requested = provenance.get("requested_config") or entry.get("config") or {}
    entry["recorded_at"] = _now()
    entry["question"] = question
    entry["reasons"] = dict(reasons or {})
    if suggestion is not None:
        suggested = dict(getattr(suggestion, "config", suggestion))
        entry["suggested_config"] = suggested
        entry["changed_from_suggestion"] = _changes(suggested, dict(requested))
        unexplained = sorted(set(entry["changed_from_suggestion"]) - set(entry["reasons"]))
        if unexplained:
            entry["unexplained_changes"] = unexplained
    if note:
        entry["note"] = note
    entry["in_rerun"] = in_rerun
    run_id = entry.get("run_id") or _id(getattr(result, "run", "run"))
    reproduce_dir = workdir() / REPRODUCE_DIR
    reproduce_dir.mkdir(exist_ok=True)
    script = reproduce_dir / f"{run_id}.py"
    script.write_text(result.reproduce(), encoding="utf-8")
    entry["reproduce_file"] = str(script)
    with (workdir() / RUNS_FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, default=str) + "\n")
    write_rerun()
    return entry


def runs() -> list[dict[str, Any]]:
    """Return every recorded run, oldest first."""
    path = workdir() / RUNS_FILE
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


# ------------------------------------------------------------------------ rerun


def _rerun_script(state: dict[str, Any], entries: list[dict[str, Any]]) -> str:
    sources: dict[str, Any] = state.get("sources", {})
    label_of = {dataset_id: label for label, dataset_id in state.get("datasets", {}).items()}
    lines = [
        '"""Rebuilds the recorded analysis in a new session, from the original data.',
        "",
        "Written by aie_log after every recorded step. Run it with the same AIENGINE_API_KEY",
        "(and AIENGINE_BASE_URL) set: python rerun.py. Every step uses its final config and",
        'seed, so the numbers match the run log as long as the data is unchanged."""',
        "",
        "import os  # noqa: F401  (data loads may read passwords from os.environ)",
        "",
        "from amygda_ai_engine_sdk import Client",
        "",
        "client = Client()",
        f"session = client.session(name={state.get('session_name') or 'rerun'!r}, keep=True)",
        "data = {}",
        "",
    ]
    for label, entry in sources.items():
        kind, value = entry["kind"], entry["value"]
        if kind == "upload":
            lines.append(f"data[{label!r}] = session.upload({value!r}, name={label!r})")
        elif kind == "upload_events":
            lines.append(f"data[{label!r}] = session.upload_events({value!r}, name={label!r})")
        elif kind == "sample":
            lines.append(f"data[{label!r}] = session.load_sample({value!r}, name={label!r})")
        else:
            lines.extend(str(value).rstrip().splitlines())
        if entry.get("mapping"):
            lines.append(f"data[{label!r}].set_mapping(**{entry['mapping']!r})")
    for label, entry in sources.items():
        if entry.get("events"):
            lines.append(f"data[{label!r}].link_events(data[{entry['events']!r}])")
    saved_label: dict[str, str] = {}
    for entry in entries:
        for name, dataset_id in (entry.get("saved_datasets") or {}).items():
            label_of.setdefault(dataset_id, label_of.get(dataset_id) or name)
            saved_label[dataset_id] = label_of[dataset_id]

    def ref(dataset_id: Any) -> str:
        label = label_of.get(str(dataset_id))
        return f"data[{label!r}]" if label else f"data[{str(dataset_id)!r}]"

    missing = sorted(
        {
            str(entry.get("dataset_id"))
            for entry in entries
            if entry.get("dataset_id")
            and label_of.get(str(entry["dataset_id"])) not in sources
            and str(entry["dataset_id"]) not in saved_label
        }
    )
    for dataset_id in missing:
        lines.append(
            f"# TODO: dataset {dataset_id} was not given to aie_log.source(); load it here as "
            f"{ref(dataset_id)}."
        )
    for number, entry in enumerate(entries, start=1):
        provenance = entry.get("provenance") or {}
        saves = [
            name
            for name, dataset_id in (entry.get("saved_datasets") or {}).items()
            if dataset_id in saved_label
        ]
        lines += ["", f"# Step {number}: {entry.get('question') or ''}".rstrip()]
        lines.append(
            f"print('step {number}: {entry.get('module')}.{entry.get('operation')}', flush=True)"
        )
        arguments = [
            f"    {entry.get('module')!r},",
            f"    {entry.get('operation')!r},",
            f"    {ref(entry.get('dataset_id'))},",
            f"    {entry.get('config') or {}!r},",
            f"    seed={provenance.get('seed', 42)},",
        ]
        if entry.get("events_dataset_id"):
            arguments.append(f"    events={ref(entry['events_dataset_id'])},")
        if entry.get("inputs"):
            inputs = ", ".join(f"{role!r}: {ref(i)}" for role, i in entry["inputs"].items())
            arguments.append(f"    inputs={{{inputs}}},")
        if saves:
            arguments.append(f"    save_derived={saves!r},")
        lines += ["result = session.run(", *arguments, ")", "print(result.summary, flush=True)"]
        for name in saves:
            label = saved_label[entry["saved_datasets"][name]]
            lines.append(f"data[{label!r}] = session.dataset(result.saved_datasets[{name!r}])")
    lines += [
        "",
        "print(f'Session {session.id} is kept; delete it with session.delete() when done.')",
    ]
    return "\n".join(lines) + "\n"


def write_rerun() -> Path:
    """Write ``rerun.py`` from the saved sources and the recorded runs; returns its path."""
    entries = [entry for entry in runs() if entry.get("in_rerun", True)]
    path = workdir() / RERUN_FILE
    path.write_text(_rerun_script(load_state(), entries), encoding="utf-8")
    return path


def rebuild(client: Any) -> Any:
    """Run ``rerun.py`` in this process, make its new session the saved one, and return it.

    Use it when :func:`attach` raises :class:`SessionEnded`. The dataset labels point at the
    rebuilt datasets afterwards; the run log keeps the old run ids, and the new runs are not
    recorded again.
    """
    import runpy

    path = workdir() / RERUN_FILE
    if not path.is_file():
        raise RuntimeError(f"{path} does not exist; record a run first.")
    namespace = runpy.run_path(str(path), init_globals={"Client": lambda: client})
    session = namespace["session"]
    sources = load_state().get("sources", {})
    save_state(session, **namespace["data"])
    state = load_state()
    state["sources"] = sources
    (workdir() / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return session


# --------------------------------------------------------------------- progress


def progress(label: str) -> Any:
    """A ``progress=`` callback that prints ``label  45 %  0:12  message`` on each change.

    Lines are flushed, so they show while the run is going even when output is captured:
    ``run.wait(progress=aie_log.progress("states"))``.
    """
    started = time.monotonic()
    last: list[Any] = [None]

    def show(fraction: float, message: str) -> None:
        current = (round(fraction * 100), message)
        if current == last[0]:
            return
        last[0] = current
        elapsed = int(time.monotonic() - started)
        print(
            f"{label}  {current[0]:3d} %  {elapsed // 60}:{elapsed % 60:02d}  {message}",
            flush=True,
        )

    return show


# ---------------------------------------------------------------------- figures


def figure(
    result: Any, chart_id: str | None = None, filename: str | None = None, **facets: Any
) -> Path:
    """Render one of the result's charts to an HTML file in ``figures/``; returns its path.

    Needs the SDK's ``plot`` extra (plotly). ``facets`` select what the chart shows, for
    example ``equipment_id="pump_1"``.
    """
    fig = result.plot(chart_id, **facets)
    figures = workdir() / FIGURES_DIR
    figures.mkdir(exist_ok=True)
    suffix = "_".join(f"{value}" for value in facets.values())
    name = filename or "_".join(
        part for part in (_id(result.run), chart_id or "chart", suffix) if part
    )
    path = figures / (name if name.endswith(".html") else f"{name}.html")
    fig.write_html(str(path), include_plotlyjs="cdn")
    return path


def _facet_values(result: Any, chart_id: str | None, field: str) -> list[str]:
    chart = result.chart(chart_id) if chart_id else result.charts[0]
    table = result.table(chart.table) if chart.table else result.to_frame()
    return [str(value) for value in sorted(table[field].dropna().unique())]


def fleet_figure(
    result: Any,
    chart_id: str | None = None,
    *,
    equipment: list[str] | None = None,
    columns: int = 2,
    filename: str | None = None,
    **facets: Any,
) -> Path:
    """Draw a chart once per equipment, side by side on one page; returns the HTML path.

    Use it for fleet results, so every unit is shown and not only the first. ``equipment``
    defaults to every equipment in the chart's table; ``facets`` fix other choices.
    """
    units = equipment or _facet_values(result, chart_id, "equipment_id")
    panels = []
    for index, unit in enumerate(units):
        fig = result.plot(chart_id, equipment_id=unit, **facets)
        fig.update_layout(title=str(unit), height=340, margin={"t": 40, "b": 30})
        script = "cdn" if index == 0 else False
        panels.append(f"<div>{fig.to_html(full_html=False, include_plotlyjs=script)}</div>")
    figures = workdir() / FIGURES_DIR
    figures.mkdir(exist_ok=True)
    name = filename or f"{_id(result.run)}_{chart_id or 'chart'}_fleet"
    path = figures / (name if name.endswith(".html") else f"{name}.html")
    path.write_text(
        "<!doctype html><meta charset='utf-8'><title>"
        + (chart_id or "chart")
        + "</title><style>body{font-family:sans-serif;margin:16px}"
        f".grid{{display:grid;grid-template-columns:repeat({columns},1fr);gap:12px}}</style>"
        f"<div class='grid'>{''.join(panels)}</div>",
        encoding="utf-8",
    )
    return path


def review_page(title: str, items: list[tuple[str, Any]], filename: str = "review.html") -> Path:
    """Collect charts into one page for the write-up; returns its path.

    ``items`` are ``(caption, path)`` pairs, with paths from :func:`figure` or
    :func:`fleet_figure`, in the order the write-up discusses them.
    """
    figures = workdir() / FIGURES_DIR
    figures.mkdir(exist_ok=True)
    blocks = []
    for caption, item in items:
        target = Path(item)
        relative = os.path.relpath(target.resolve(), figures.resolve())
        blocks.append(f"<h2>{caption}</h2><iframe src='{relative}' loading='lazy'></iframe>")
    path = figures / filename
    path.write_text(
        f"<!doctype html><meta charset='utf-8'><title>{title}</title>"
        "<style>body{font-family:sans-serif;margin:24px;max-width:1200px}"
        "iframe{width:100%;height:560px;border:1px solid #ddd}h2{font-size:16px}</style>"
        f"<h1>{title}</h1>{''.join(blocks)}",
        encoding="utf-8",
    )
    return path


# -------------------------------------------------------------------------- cli


def _main(argv: list[str]) -> int:
    command = argv[0] if argv else "runs"
    if command == "state":
        print(json.dumps(load_state(), indent=2))
        return 0
    if command == "runs":
        for entry in runs():
            print(
                f"{entry.get('run_id')}  {entry.get('module')}.{entry.get('operation')}  "
                f"{entry.get('recorded_at')}  {entry.get('question')}"
            )
        return 0
    if command == "show" and len(argv) == 2:
        for entry in runs():
            if entry.get("run_id") == argv[1]:
                print(json.dumps(entry, indent=2, default=str))
                return 0
        print(f"no recorded run {argv[1]}", file=sys.stderr)
        return 1
    print("usage: aie_log.py [runs | state | show RUN_ID]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
