"""Session state and run log for agents using the Amygda ai-engine skill.

Agents usually run one short Python process per step, so the session id, the dataset ids and a
record of every run have to live on disk between steps. Everything is kept in one work folder,
``aie-work/`` in the current directory (override with the ``AIE_WORKDIR`` environment variable):

- ``state.json``: session id and name, API base URL, dataset ids by label. Never the API key.
- ``runs.jsonl``: one JSON line per recorded run: the question it answered, the config used,
  what was changed from the suggestion and why, summary, warnings and provenance.
- ``reproduce/<run_id>.py``: a script that re-runs that analysis (``Result.reproduce()``).
- ``figures/``: charts written with :func:`figure`.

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
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

WORKDIR_ENV = "AIE_WORKDIR"
DEFAULT_WORKDIR = "aie-work"
STATE_FILE = "state.json"
RUNS_FILE = "runs.jsonl"
REPRODUCE_DIR = "reproduce"
FIGURES_DIR = "figures"


def workdir() -> Path:
    """Return the work folder, creating it when needed."""
    path = Path(os.environ.get(WORKDIR_ENV) or DEFAULT_WORKDIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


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


def attach(client: Any) -> Any:
    """Re-attach to the saved session (``keep=True``: leaving the script does not delete it)."""
    session_id = load_state().get("session_id")
    if not session_id:
        raise RuntimeError(
            f"No session saved in {workdir() / STATE_FILE}; create one with client.session(...) "
            "and call save_state(session) first."
        )
    return client.get_session(session_id)


def dataset(session: Any, label: str) -> Any:
    """Return the saved dataset ``label`` (falls back to a dataset of that name in the session)."""
    dataset_id = load_state()["datasets"].get(label)
    return session.dataset(dataset_id or label)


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
) -> dict[str, Any]:
    """Append a run to ``runs.jsonl`` and write its reproduce script; returns the record.

    Args:
        result: the SDK ``Result``.
        question: what this run was meant to answer, in the user's terms.
        reasons: config field to the reason it was set as it was (every field you changed
            from the suggestion should have one).
        suggestion: the ``Suggestion`` the config started from, if any. The fields that differ
            between it and the config you sent are recorded under ``changed_from_suggestion``.
        note: anything else worth keeping (for example, what the user asked to try).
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
    run_id = entry.get("run_id") or _id(getattr(result, "run", "run"))
    reproduce_dir = workdir() / REPRODUCE_DIR
    reproduce_dir.mkdir(exist_ok=True)
    script = reproduce_dir / f"{run_id}.py"
    script.write_text(result.reproduce(), encoding="utf-8")
    entry["reproduce_file"] = str(script)
    with (workdir() / RUNS_FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, default=str) + "\n")
    return entry


def runs() -> list[dict[str, Any]]:
    """Return every recorded run, oldest first."""
    path = workdir() / RUNS_FILE
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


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
