"""Session state and run log for agents using the Amygda ai-engine skill.

Agents usually run one short Python process per step, so the session id, the dataset ids and a
record of every run have to live on disk between steps. Everything is kept in one work folder,
``aie-work/`` in the current directory (override with the ``AIE_WORKDIR`` environment variable):

- ``state.json``: session id and name, API base URL, dataset ids by label, the user's intake
  answers (:func:`set_profile`). Never the API key.
- ``runs.jsonl``: one JSON line per recorded run: the question it answered, the config used,
  what was changed from the suggestion and why, summary, warnings and provenance.
- ``reproduce/<run_id>.py``: a script that re-runs that one analysis (``Result.reproduce()``):
  in the same session while it is open; after it ends, in a new one, which needs the uploaded
  files filled into the script's ``SOURCES``.
- ``rerun.py``: one standalone script that rebuilds every recorded step in a **new** session,
  from the data sources given to :func:`source`. Rewritten after every :func:`record`.
- ``figures/``: charts written with :func:`figure`, :func:`fleet_figure` and :func:`review_page`.

Use it from a step script::

    import sys; sys.path.insert(0, "<skill folder>/scripts")
    import aie_log
    from amygda_ai_engine_sdk import Client

    session = aie_log.attach(Client())
    dataset = aie_log.dataset(session, "fleet")

or from the shell: ``python aie_log.py setup`` describes what is already set up (server,
key, sessions, this folder), ``python aie_log.py runs`` lists the recorded runs, ``python aie_log.py
state`` prints the state, ``python aie_log.py show <run_id>`` prints one record.

Only the Python standard library is imported here; the SDK objects are passed in.
"""

from __future__ import annotations

import json
import os
import pprint
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import quote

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
            state["derived"] = {}
        state["session_id"] = session_id
        state["session_name"] = getattr(session, "name", None)
        client = getattr(session, "client", None)
        base_url = getattr(client, "base_url", None)
        if base_url:
            state["base_url"] = str(base_url)
    derived_added = False
    for label, dataset in datasets.items():
        state["datasets"][label] = _id(dataset)
        # A dataset saved from a run's output remembers the run, so rerun.py can recreate it
        # whether it was saved before or after the run was recorded.
        origin = getattr(dataset, "source", None) or {}
        if isinstance(origin, dict) and origin.get("type") == "derived" and origin.get("run_id"):
            state.setdefault("derived", {})[_id(dataset)] = {
                "run_id": str(origin["run_id"]),
                "name": str(origin.get("name") or ""),
            }
            derived_added = True
    state["updated_at"] = _now()
    (workdir() / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    if derived_added and (workdir() / RUNS_FILE).is_file():
        write_rerun()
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


def exclude(run_id: str) -> Path:
    """Leave a recorded run out of ``rerun.py``: a trial you replaced with a better run.

    The run stays in the log (and in the report if a section shows it); returns ``rerun.py``.
    """
    path = workdir() / RUNS_FILE
    entries = runs()
    if not any(entry.get("run_id") == run_id for entry in entries):
        raise KeyError(f"{run_id} is not in the run log")
    for entry in entries:
        if entry.get("run_id") == run_id:
            entry["in_rerun"] = False
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries), encoding="utf-8")
    return write_rerun()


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
    by_run: dict[str, dict[str, str]] = {}
    for dataset_id, origin in (state.get("derived") or {}).items():
        by_run.setdefault(origin["run_id"], {})[origin["name"]] = dataset_id
    for entry in entries:
        entry["saved_datasets"] = {
            **by_run.get(str(entry.get("run_id")), {}),
            **(entry.get("saved_datasets") or {}),
        }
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


# ------------------------------------------------------------------------ setup

CLOUD = "Amygda cloud"


def _where(base_url: str | None) -> str:
    default = (_default_url() or "").rstrip("/")
    if not base_url or base_url.rstrip("/") == default:
        return CLOUD
    host = re.sub(r"^\w+://", "", base_url).split("/")[0].split(":")[0]
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        return f"this machine ({base_url})"
    return f"own installation ({base_url})"


def _when(value: Any) -> str:
    if value is None:
        return "unknown"
    text = value.isoformat() if hasattr(value, "isoformat") else str(value)
    return text[:16].replace("T", " ")


def setup_check(client: Any = None) -> str:
    """Describe what is already set up, before a new analysis. Changes nothing.

    Where the AI Engine is (Amygda cloud, an own installation or this machine), whether it
    answers, the key's name and session limit, this key's sessions on the server, and what the
    work folder holds from earlier (its session, goal, runs, report, pipeline). ``client`` is a
    ``Client``; without one only the local parts are described. Never shows the API key.
    """
    folder = Path(os.environ.get(WORKDIR_ENV) or DEFAULT_WORKDIR).resolve()
    lines = ["Setup"]
    base_url = os.environ.get("AIENGINE_BASE_URL") or None
    lines.append(f"- AI Engine: {_where(base_url)}")
    lines.append(
        "- API key: "
        + ("set" if os.environ.get("AIENGINE_API_KEY") else "not set (AIENGINE_API_KEY)")
    )
    state = load_state() if folder.is_dir() else {}
    saved = state.get("session_id")
    sessions: list[Any] | None = None
    if client is not None:
        try:
            health = client.health()
            lines.append(f"- Server: answering, version {getattr(health, 'api_version', '?')}")
            info = client.me()
            limit = getattr(getattr(info, "limits", None), "max_sessions", None)
            owner = " · ".join(str(v) for v in (info.key_name, info.org_name) if v)
            lines.append(f"- Key: {owner or 'unnamed'}; up to {limit or 'unlimited'} sessions")
            sessions = list(client.sessions())
        except Exception as exc:  # the summary says what failed; the agent decides
            lines.append(f"- Server: not reachable or refused ({type(exc).__name__}: {exc})")
    if sessions is None:
        # Only then is running it on this machine a likely choice.
        lines.append(
            "- Docker (to run it on this machine): "
            + ("installed" if shutil.which("docker") else "not installed")
        )
    kept = _set_aside_folders()
    if sessions is not None:
        if not sessions:
            lines.append("- Sessions on the server: none")
        else:
            lines.append(f"- Sessions on the server: {len(sessions)}")
            for item in sessions:
                counts = item.counts or {}
                size = (item.storage_bytes or 0) / 1e6
                mark = (
                    "  <- this work folder's session"
                    if item.id == saved
                    else f"  <- work kept in {kept[item.id]}"
                    if item.id in kept
                    else ""
                )
                lines.append(
                    f"  - {item.name or 'unnamed'} ({item.id}): {counts.get('datasets', 0)} "
                    f"datasets, {counts.get('runs', 0)} runs, {size:.1f} MB; last used "
                    f"{_when(item.last_active_at)}, expires {_when(item.expires_at)}{mark}"
                )
    if not saved and not (folder / RUNS_FILE).is_file():
        lines.append(f"- Work folder {folder}: empty")
        return "\n".join(lines)
    lines.append(f"- Work folder {folder}, last changed {_when(state.get('updated_at'))}:")
    if saved:
        alive = (
            ""
            if sessions is None
            else (
                " (on the server)"
                if any(item.id == saved for item in sessions)
                else " (ended: its data is gone)"
            )
        )
        lines.append(f"  - session {state.get('session_name') or 'unnamed'} ({saved}){alive}")
        if state.get("base_url"):
            made_on = _where(state["base_url"])
            differs = "" if made_on == _where(base_url) else " (not where the key now points)"
            lines.append(f"  - made on: {made_on}{differs}")
    goal = (state.get("profile") or {}).get("goal")
    if goal:
        lines.append(f"  - goal: {goal}")
    entries = [entry for entry in runs() if entry.get("in_rerun", True)]
    if entries:
        last = entries[-1].get("question") or entries[-1].get("operation")
        lines.append(f"  - {len(entries)} recorded runs, last: {last}")
    doc = _load_report()
    if doc["sections"]:
        lines.append(f"  - report: {len(doc['sections'])} sections ({folder / REPORT_HTML})")
    if (folder / PIPELINE_FILE).is_file():
        lines.append(f"  - pipeline: {folder / PIPELINE_FILE}")
    return "\n".join(lines)


def _default_url() -> str | None:
    try:
        from amygda_ai_engine_sdk import DEFAULT_BASE_URL
    except ImportError:
        return None
    return str(DEFAULT_BASE_URL)


def _set_aside_folders() -> dict[str, str]:
    """Session id to the set-aside work folder (``aie-work-<time>``) that used it."""
    folder = Path(os.environ.get(WORKDIR_ENV) or DEFAULT_WORKDIR).resolve()
    found: dict[str, str] = {}
    for other in sorted(folder.parent.glob(f"{folder.name}-*")):
        try:
            session_id = json.loads((other / STATE_FILE).read_text(encoding="utf-8"))["session_id"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if session_id:
            found[str(session_id)] = other.name
    return found


def set_aside() -> Path | None:
    """Move the work folder to ``<folder>-<date>-<time>`` so a new analysis starts empty.

    Call it before anything else writes to the folder for the new analysis. Nothing is
    deleted: the old run log, report and scripts stay in the moved folder. The user's role and
    statistics answers carry over to the new folder (the goal and the data choice do not). Returns the moved
    folder's full path, or None when there was nothing to move.
    """
    folder = Path(os.environ.get(WORKDIR_ENV) or DEFAULT_WORKDIR)
    if not folder.is_dir() or not any(folder.iterdir()):
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = folder.with_name(f"{folder.name}-{stamp}")
    kept = dict(load_state().get("profile") or {})
    kept.pop("goal", None)
    kept.pop("data", None)  # a new analysis asks again which data
    folder.rename(target)
    if kept:
        set_profile(**kept)
    return target.resolve()


# --------------------------------------------------------------------- sample data

GOAL_MODULES: dict[int, tuple[str, ...]] = {
    1: ("data_understanding", "state_mapping", "explainability"),
    2: ("data_understanding", "change_detection"),
    3: ("data_understanding", "change_detection"),
    4: ("data_understanding", "feature_intelligence", "trendability"),
    5: ("data_understanding", "trendability", "prognostics"),
    6: ("data_understanding", "pattern_search"),
    7: (
        "data_understanding",
        "state_mapping",
        "explainability",
        "change_detection",
        "feature_intelligence",
        "trendability",
        "prognostics",
    ),
    8: ("data_understanding",),
}
"""The modules each start-question goal (1-8, as numbered in SKILL.md) runs."""

GOALS_WITH_EVENTS = (2, 3)
"""Goals whose steps are scored against failure or maintenance events."""


def sample_choices(client: Any, goal: int | None = None) -> str:
    """The AI Engine's sample datasets as a numbered list to offer the user.

    With ``goal`` (1-8, as in SKILL.md's goal table) only the samples that suit its steps are
    listed, best fit first, and the first is marked as recommended; without it, every sample.
    Event logs are not listed on their own: they come linked with the data they belong to
    (``session.load_sample(name)``).
    """
    samples = [item for item in client.samples() if item.kind != "events"]
    if not samples:
        return "This AI Engine offers no sample datasets."
    wanted = GOAL_MODULES.get(goal or 0, ())

    def fit(item: Any) -> int:
        modules = {str(name).split(".")[0] for name in item.suggested_modules}
        score = len(modules & set(wanted)) * 2
        score += 1 if wanted and wanted[-1] in modules else 0  # suits the goal's last step
        if goal in GOALS_WITH_EVENTS or goal == 7:
            score += 1 if item.events_sample else 0
        return score

    if wanted:
        # a sample suits a goal when it suits one of its analyses beyond the health check
        core = set(wanted) if goal == 8 else set(wanted) - {"data_understanding"}
        suited = [
            item
            for item in samples
            if {str(name).split(".")[0] for name in item.suggested_modules} & core
        ]
        samples = sorted(suited, key=lambda item: -fit(item)) or samples
    lines = []
    for number, item in enumerate(samples, start=1):
        recommended = " (recommended)" if wanted and number == 1 else ""
        events = "; its failure/maintenance log comes linked" if item.events_sample else ""
        sector = f" [{item.sector}]" if item.sector else ""
        summary = (item.summary or "").rstrip(".")
        lines.append(
            f"{number}. {item.title or item.name}{recommended}{sector}: {summary}{events}."
            f"  (name: {item.name})"
        )
    return "\n".join(lines)


# --------------------------------------------------------------------- pipeline

PIPELINE_FILE = "pipeline.py"
PIPELINE_TEMPLATE = "pipeline_template.py.txt"


def write_pipeline(
    steps: dict[str, Any],
    *,
    outputs: dict[str, list[str]] | None = None,
    freeze: dict[str, Any] | None = None,
    attention: str | None = None,
    attention_note: str = "",
    title: str = "Analysis pipeline",
    description: str = "",
) -> Path:
    """Write ``pipeline.py``: the final analysis as a script to deploy on new data.

    ``steps``: label to recorded result (or run id), in the order they run; a step that reads
    data made by another step needs that step listed too. Searches are not repeated: steps run
    with their recorded config, and ``freeze`` fixes values a run found itself, label to the
    summary keys to copy into its config (``{"alerts": ["prediction_threshold",
    "counter_threshold"]}``) or to explicit values; a fixed step's objective becomes ``auto``, so
    it runs with or without an event log. ``outputs``: label to the tables written as
    CSV. ``attention``: a Python expression over ``results`` (label to result), ``data`` and
    ``latest`` (the last timestamp in the data); when true the script exits with code 2, and
    ``attention_note`` says what that means. Returns the path.
    """
    state = load_state()
    sources: dict[str, Any] = state.get("sources", {})
    source_of = {state.get("datasets", {}).get(label): label for label in sources}
    origin: dict[str, Any] = dict(state.get("derived") or {})
    logged = {str(entry.get("run_id")): entry for entry in runs()}
    for entry in logged.values():
        for name, dataset_id in (entry.get("saved_datasets") or {}).items():
            origin.setdefault(dataset_id, {"run_id": entry.get("run_id"), "name": name})
    step_of: dict[str, str] = {}
    plan_steps: list[dict[str, Any]] = []
    used_sources: set[str] = set()

    def ref(dataset_id: Any, label: str) -> dict[str, str]:
        if dataset_id in source_of:
            used_sources.add(source_of[dataset_id])
            return {"source": source_of[dataset_id]}
        made_by = origin.get(dataset_id) or {}
        producer_label = step_of.get(str(made_by.get("run_id")))
        if producer_label:
            producer = next(item for item in plan_steps if item["label"] == producer_label)
            if made_by["name"] not in producer["save"]:
                producer["save"].append(made_by["name"])
            return {"step": producer_label, "saved": made_by["name"]}
        where = made_by.get("run_id") or "a dataset not given to aie_log.source()"
        raise ValueError(
            f"step {label!r} reads dataset {dataset_id} made by {where}; list that step "
            "before it, or record the dataset with aie_log.source()"
        )

    for label, item in steps.items():
        run_id = _id(getattr(item, "run", item))
        if run_id not in logged:
            raise KeyError(f"{run_id} is not in the run log; record it first")
        entry = logged[run_id]
        config = dict(entry.get("config") or {})
        fixed = (freeze or {}).get(label) or {}
        summary = entry.get("summary") or {}
        for key in fixed:
            value = fixed[key] if isinstance(fixed, dict) else summary.get(key)
            if value is None:
                raise KeyError(f"{label}: the run's summary has no {key!r} to fix")
            config[key] = value
        if fixed and "objective" in config:
            # With its found values fixed the step no longer searches, so its objective only
            # decides how results are scored: "auto" scores against events when an event log
            # is given and runs without one otherwise.
            config["objective"] = "auto"
        plan_steps.append(
            {
                "label": label,
                "question": entry.get("question") or "",
                "module": entry.get("module"),
                "operation": entry.get("operation"),
                "dataset": ref(entry.get("dataset_id"), label),
                "inputs": {
                    role: ref(dataset_id, label)
                    for role, dataset_id in (entry.get("inputs") or {}).items()
                },
                "config": config,
                "seed": (entry.get("provenance") or {}).get("seed", 42),
                "save": [],
            }
        )
        step_of[run_id] = label
    unknown = sorted(set(outputs or {}) - set(steps))
    if unknown:
        raise KeyError(f"outputs name steps that are not listed: {unknown}")
    events = {sources[label].get("events") for label in used_sources} - {None}
    chosen = {label: sources[label] for label in sources if label in used_sources | events}
    plan = {
        "name": re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "pipeline",
        "title": title,
        "sources": chosen,
        "steps": plan_steps,
        "outputs": dict(outputs or {}),
        "attention": attention,
        "attention_note": attention_note,
    }
    described = []
    for label, entry in chosen.items():
        kind = "event log, optional" if entry["kind"] == "upload_events" else entry["kind"]
        where = "" if entry["kind"] == "code" else f": {entry['value']}"
        described.append(f"{label} ({kind}{where})")
    template = (Path(__file__).resolve().parent / PIPELINE_TEMPLATE).read_text(encoding="utf-8")
    text = (
        template.replace("__TITLE__", title)
        .replace("__DESCRIPTION__", description or "The final analysis, ready to run on new data.")
        .replace("__INPUTS__", ", ".join(described) or "none")
        .replace("__ATTENTION__", attention_note or "something needs attention")
        .replace("__PLAN__", pprint.pformat(plan, width=96, sort_dicts=False))
    )
    path = workdir() / PIPELINE_FILE
    path.write_text(text, encoding="utf-8")
    return path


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


# ---------------------------------------------------------------------- the user


def set_profile(**answers: Any) -> dict[str, Any]:
    """Remember the intake answers (role, statistics comfort, goal, ...) for later steps.

    For example ``set_profile(role="reliability engineer", statistics="plain", goal="fleet
    condition")``. Answers are merged into what is already saved and survive a new session;
    ``None`` values are ignored. Returns the saved profile.
    """
    state = load_state()
    saved = dict(state.get("profile") or {})
    saved.update({key: value for key, value in answers.items() if value is not None})
    state["profile"] = saved
    (workdir() / STATE_FILE).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return saved


def profile() -> dict[str, Any]:
    """Return the saved intake answers (empty until :func:`set_profile` is called)."""
    return dict(load_state().get("profile") or {})


# ---------------------------------------------------------------- health check

_RATING = {"good": "✓ Good", "acceptable": "! Acceptable", "poor": "✕ Poor"}
_READY = {"ready": "✓ Ready", "caution": "! With care", "blocked": "✕ Not yet"}
_CHECKS = {
    "missing_rating": "missing data",
    "outlier_rating": "outliers",
    "sensor_rating": "sensors",
    "sampling_rating": "sampling",
}


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _fmt(value: Any) -> str:
    number = _num(value)
    if number is None:
        return "-"
    if number == int(number):
        return f"{int(number):,}"
    return f"{number:,.2f}" if abs(number) < 1 else f"{number:,.1f}"


def _interval(seconds: Any) -> str:
    value = _num(seconds)
    if value is None:
        return "-"
    for size, unit in ((86400, "day"), (3600, "h"), (60, "min")):
        if value >= size:
            amount = _fmt(round(value / size, 1))
            return f"{amount} {unit}{'s' if unit == 'day' and amount != '1' else ''}"
    return f"{_fmt(value)} s"


def _rows(result: Any, name: str) -> list[dict[str, Any]]:
    if name not in getattr(result, "table_names", []):
        return []
    rows: list[dict[str, Any]] = result.table(name).to_dict("records")
    return rows


def _features_to_check(result: Any) -> list[tuple[int, str, str]]:
    """(severity, feature, problems) for every feature with a problem, worst first."""
    config = getattr(result, "config", {}) or {}
    missing_limit = _num(config.get("missing_good_below_pct"))
    outlier_limit = _num(config.get("outlier_good_below_pct"))
    missing_poor = _num(config.get("missing_acceptable_below_pct"))
    outlier_poor = _num(config.get("outlier_acceptable_below_pct"))
    sensors: dict[str, dict[str, set[str]]] = {}
    for row in _rows(result, "stuck_sensors"):
        kinds = sensors.setdefault(str(row.get("feature")), {})
        kinds.setdefault(str(row.get("issue")), set()).add(str(row.get("equipment_id")))
    found = []
    for row in _rows(result, "column_summary"):
        if row.get("role") != "feature":
            continue
        name = str(row.get("column"))
        problems: list[str] = []
        severity = 0
        if row.get("is_constant") is True:
            problems.append("never changes")
            severity = 2
        for issue, label in (
            ("flatlined", "flat"),
            ("stuck", "stuck"),
            ("not_reporting", "silent"),
        ):
            units = sensors.get(name, {}).get(issue)
            if units:
                problems.append(f"{label} on {len(units)} equipment")
                severity = max(severity, 1 if issue == "not_reporting" else 2)
        for key, limit, poor, label in (
            ("missing_pct", missing_limit, missing_poor, "missing"),
            ("outlier_pct", outlier_limit, outlier_poor, "outliers"),
        ):
            value = _num(row.get(key))
            if value is not None and limit is not None and value >= limit:
                problems.append(f"{_fmt(value)} % {label}")
                severity = max(severity, 2 if poor is not None and value >= poor else 1)
        if problems:
            found.append((severity, name, ", ".join(problems)))
    return sorted(found, key=lambda item: (-item[0], item[1]))


def quality_card(result: Any, max_features: int = 5, modules: list[str] | None = None) -> str:
    """The health check as a short status breakdown, in Markdown, ready to show the user.

    ``result`` is a ``data_understanding.quality_summary`` result. The card has the verdict
    and what drives it, the four ratings (missing data, outliers, sensors, sampling) with the
    number behind each, which analyses the data is ready for, and the features that need a
    look (at most ``max_features``; the rest are counted). Every value is read from the result.
    ``modules``: list only these in "Ready for" (the user's goal), for example
    ``["change_detection"]``; by default every analysis is listed.
    """
    s = result.summary
    verdict = str(s.get("verdict") or "")
    drivers = [
        label for key, label in _CHECKS.items() if verdict != "good" and s.get(key) == verdict
    ]
    which = (
        " and ".join([", ".join(drivers[:-1]), drivers[-1]])
        if len(drivers) > 1
        else "".join(drivers)
    )
    if verdict == "good":
        headline = "the data is good enough to analyse."
    elif verdict == "poor":
        headline = f"the data needs attention: {which} rated poor."
    else:
        headline = f"usable, with {which} worth checking."
    equipment = int(_num(s.get("equipment_count")) or 0)
    span = " to ".join(str(s.get(key) or "")[:10] for key in ("time_start", "time_end"))
    lines = [
        f"**Data health: {_RATING.get(verdict, verdict)}**: {headline}",
        f"{_fmt(s.get('rows'))} rows · {equipment} equipment · "
        f"{_fmt(s.get('feature_count'))} features · {span}",
        "",
        "| Check | Status | What was found |",
        "|---|---|---|",
    ]
    typical = _num(s.get("missing_pct_typical_equipment"))
    batched = int(_num(s.get("batched_equipment_count")) or 0)
    irregular = int(_num(s.get("irregular_equipment_count")) or 0)
    sampling = [
        f"{batched} of {equipment} record in bursts" if batched else "",
        f"{irregular} of {equipment} irregular" if irregular else "",
    ]
    found = {
        "missing_rating": f"{_fmt(s.get('missing_pct_features'))} % of feature values missing"
        + (f" (typical equipment {_fmt(typical)} %)" if typical is not None else ""),
        "outlier_rating": f"{_fmt(s.get('outlier_pct'))} % of readings outside the normal range",
        "sensor_rating": f"{_fmt(s.get('stuck_sensor_count') or 0)} stuck or flat, "
        f"{_fmt(s.get('not_reporting_count') or 0)} long silences",
        "sampling_rating": f"a reading every {_interval(s.get('median_interval_seconds'))}; "
        + ("; ".join(part for part in sampling if part) or "regular on every equipment"),
    }
    for key, label in _CHECKS.items():
        rating = str(s.get(key) or "")
        lines.append(
            f"| {label.capitalize()} | {_RATING.get(rating, rating or '-')} | {found[key]} |"
        )
    ready = [row for row in _rows(result, "fitness") if not modules or row.get("module") in modules]
    if ready:
        lines += ["", "| Ready for | Status | Why |", "|---|---|---|"]
        for row in ready:
            status = str(row.get("status") or "")
            reasons = str(row.get("reasons") or "").strip() or "-"
            title = row.get("title") or row.get("module")
            lines.append(f"| {title} | {_READY.get(status, status)} | {reasons} |")
    features = _features_to_check(result)
    if features:
        shown = "; ".join(f"`{name}` {problems}" for _, name, problems in features[:max_features])
        more = len(features) - max_features
        lines += [
            "",
            f"**Needs a look** ({len(features)} of {_fmt(s.get('feature_count'))} features): "
            + shown
            + (f"; and {more} more" if more > 0 else "")
            + ".",
        ]
    dropped = [
        f"{_fmt(s.get(key))} {label}"
        for key, label in (
            ("rows_dropped_unparsed_timestamp", "rows with unreadable timestamps dropped"),
            ("duplicates_dropped", "duplicate rows dropped"),
        )
        if (_num(s.get(key)) or 0) > 0
    ]
    if dropped:
        lines += ["", "Loading: " + "; ".join(dropped) + "."]
    return "\n".join(lines)


# --------------------------------------------------------------------- the report

REPORT_FILE = "report.json"
REPORT_HTML = "report.html"
REPORT_LINKS = "report-links"
VIEWER_ENV = "AIE_REPORT_VIEWER"
TABLE_PAGE = 5000


def _load_report() -> dict[str, Any]:
    path = workdir() / REPORT_FILE
    if path.is_file():
        doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return doc
    return {"title": "Analysis report", "subtitle": "", "summary": "", "sections": []}


def _save_report(doc: dict[str, Any]) -> None:
    (workdir() / REPORT_FILE).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def view(
    result: Any,
    *,
    chart: str | None = None,
    tab: str | None = None,
    caption: str = "",
) -> dict[str, Any]:
    """One result shown in the report, drawn by the app's own boards.

    By default the result's overview (headline, the module's boards, summary tiles and main
    chart); ``chart="id"`` shows one chart, ``tab="title"`` one of the module's explorer tabs.
    ``result`` is a ``Result``, a ``Run`` or a run id. ``caption``: what to look for, one line.
    """
    run = getattr(result, "run", result)
    entry: dict[str, Any] = {"run": _id(run), "show": "overview"}
    if chart:
        entry.update(show="chart", chart=chart)
    elif tab:
        entry.update(show="tab", tab=tab)
    if caption:
        entry["caption"] = caption
    return entry


def report_header(
    title: str | None = None, *, subtitle: str | None = None, summary: str | None = None
) -> dict[str, Any]:
    """Set the report's title, one-line subtitle and the summary at the top (Markdown).

    Rewrite the summary whenever the conclusions change: it is what a reader who opens the
    report today needs to know, not a history of the conversation.
    """
    doc = _load_report()
    for key, value in (("title", title), ("subtitle", subtitle), ("summary", summary)):
        if value is not None:
            doc[key] = value
    _save_report(doc)
    return doc


def report_section(
    section_id: str,
    title: str,
    body: str = "",
    views: list[dict[str, Any]] | None = None,
    *,
    based_on: list[Any] | None = None,
    after: str | None = None,
    before: str | None = None,
) -> dict[str, Any]:
    """Add or replace one section: its analysis in Markdown and the results that support it.

    A section with the same ``section_id`` is replaced in place, so redoing a step updates its
    section instead of adding another. New sections go at the end, or ``after`` / ``before``
    another section's id; giving either also moves an existing section there.
    ``based_on``: earlier steps the section's results rest on but does not show (the tuning
    behind an alert run, the labelling behind a ranking); they join "How it was analysed".
    """
    doc = _load_report()
    section = {
        "id": section_id,
        "title": title,
        "body": body,
        "views": list(views or []),
        "based_on": [_id(getattr(item, "run", item)) for item in based_on or []],
    }
    sections = doc["sections"]
    ids = [item["id"] for item in sections]
    if section_id in ids and after not in ids and before not in ids:
        sections[ids.index(section_id)] = section
    else:
        sections[:] = [item for item in sections if item["id"] != section_id]
        ids = [item["id"] for item in sections]
        if before in ids:
            sections.insert(ids.index(before), section)
        elif after in ids:
            sections.insert(ids.index(after) + 1, section)
        else:
            sections.append(section)
    _save_report(doc)
    return doc


def report() -> dict[str, Any]:
    """The report as it stands: title, subtitle, summary and sections (id, title, body, views).

    Read it before changing one part of a section, then pass the section back whole.
    """
    return _load_report()


def report_remove(section_id: str) -> dict[str, Any]:
    """Drop a section that no longer helps the reader."""
    doc = _load_report()
    doc["sections"] = [item for item in doc["sections"] if item["id"] != section_id]
    _save_report(doc)
    return doc


def report_link(section_id: str = "summary", text: str | None = None) -> str:
    """A Markdown link that opens ``report.html`` at one section, for the chat answer.

    The link points at a small page in ``report-links/`` that opens the report at the section.

    ``section_id`` is a section's id, ``summary`` (once ``report_header`` set one) or
    ``method`` ("How it was analysed").
    ``text`` defaults to the section's title. Write the report before linking to it.
    """
    doc = _load_report()
    titles = {"method": "How it was analysed"}
    if doc.get("summary"):
        titles["summary"] = "Summary"
    titles.update({item["id"]: item["title"] for item in doc["sections"]})
    if section_id not in titles:
        raise KeyError(f"the report has no section {section_id!r}; sections: {list(titles)}")
    # A file:// link loses its #section when the system hands it to the browser (macOS does),
    # so the link opens a small page that, inside the browser, moves on to report.html#section.
    target = f"../{REPORT_HTML}#{quote(section_id)}"
    stub = workdir() / REPORT_LINKS / f"{re.sub(r'[^A-Za-z0-9_-]', '-', section_id)}.html"
    stub.parent.mkdir(parents=True, exist_ok=True)
    stub.write_text(
        "<!doctype html><meta charset='utf-8'><title>Opening the report</title>"
        f"<meta http-equiv='refresh' content='0;url={escape(target)}'>"
        f"<script>location.replace({json.dumps(target)})</script>"
        f"<a href='{escape(target)}'>Open the report</a>",
        encoding="utf-8",
    )
    return f"[{text or titles[section_id]}]({stub.resolve().as_uri()})"


def _viewer() -> tuple[str, str]:
    folder = os.environ.get(VIEWER_ENV)
    candidates = [Path(folder)] if folder else []
    candidates.append(Path(__file__).resolve().parent.parent / "assets")
    for base in candidates:
        script, style = base / "report-viewer.js", base / "report-viewer.css"
        if script.is_file() and style.is_file():
            return script.read_text(encoding="utf-8"), style.read_text(encoding="utf-8")
    raise RuntimeError(
        "The report viewer is missing (report-viewer.js and report-viewer.css); "
        f"set {VIEWER_ENV} to the folder that holds them."
    )


def _snapshot(session: Any, run_ids: list[str]) -> dict[str, Any]:
    """The API answers the report's boards need, for the given runs only."""
    http = session._http
    base = f"/v1/sessions/{_id(session)}"
    responses: dict[str, Any] = {}
    tables: dict[str, Any] = {}

    def get(path: str, **params: Any) -> Any:
        if path not in responses:
            responses[path] = http.get_json(path, params=params or None)
        return responses[path]

    get("/v1/meta/chart-spec")
    get("/v1/modules", include="summary")
    listed = get(f"{base}/runs", limit=200)
    keep = set(run_ids)
    listed["data"] = [item for item in listed.get("data", []) if item.get("id") in keep]
    datasets: set[str] = set()
    for run_id in run_ids:
        run = get(f"{base}/runs/{run_id}")
        get(f"/v1/modules/{run['module']}")
        result = get(f"{base}/runs/{run_id}/result")
        datasets.update(i for i in (run.get("dataset_id"), run.get("events_dataset_id")) if i)
        for meta in result.get("tables", []):
            name = meta["name"]
            rows: list[Any] = []
            columns: list[Any] = []
            while True:
                page = http.get_json(
                    f"{base}/runs/{run_id}/tables/{name}",
                    params={"offset": len(rows), "limit": TABLE_PAGE},
                )
                columns = page["columns"]
                rows.extend(page["rows"])
                if not page["rows"] or len(rows) >= page["total_rows"]:
                    break
            tables[f"{run_id}/{name}"] = {"columns": columns, "rows": rows}
    for dataset_id in sorted(datasets):
        get(f"{base}/datasets/{dataset_id}")
    return {"responses": responses, "tables": tables}


LIST_SHOWN = 6


def _plain(value: Any) -> str:
    """A setting's value as text: numbers trimmed, lists joined, unset values as automatic."""
    if value is None:
        return "automatic"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return _fmt(value)
    if isinstance(value, (list, tuple)):
        items = [_plain(item) for item in value]
        more = len(items) - LIST_SHOWN
        return ", ".join(items[:LIST_SHOWN]) + (f" and {more} more" if more > 0 else "")
    if isinstance(value, dict):
        return ", ".join(f"{key} {_plain(item)}" for key, item in value.items())
    return str(value)


def _settings(config: dict[str, Any], operation: dict[str, Any]) -> list[str]:
    """The settings a step used that differ from the operation's defaults, titled as in the app."""
    schema = (operation.get("config_schema") or {}).get("properties") or {}
    defaults = operation.get("default_config") or {}
    lines = []
    for key, value in config.items():
        if defaults.get(key, None) == value or (key not in defaults and value in (None, [], {})):
            continue
        prop = schema.get(key) or {}
        title = prop.get("title") or key.replace("_", " ").capitalize()
        if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
            inner_schema = (prop.get("items") or {}).get("properties") or {}
            for item in value:
                label = item.get("feature") or item.get("name") or ""
                parts = [
                    f"{(inner_schema.get(name) or {}).get('title', name)} {_plain(setting)}"
                    for name, setting in item.items()
                    if name not in ("feature", "name")
                    and setting != (inner_schema.get(name) or {}).get("default")
                ]
                lines.append(f"{title}, {label}: " + (", ".join(parts) or "defaults"))
        else:
            lines.append(f"{title}: {_plain(value)}")
    return lines


def _method_rows(doc: dict[str, Any], responses: dict[str, Any], base: str) -> list[dict[str, Any]]:
    """One row per step behind the report, in the order they were run."""
    used: dict[str, list[str]] = {}
    for section in doc["sections"]:
        ids = [view["run"] for view in section["views"]] + list(section.get("based_on") or [])
        for run_id in ids:
            titles = used.setdefault(run_id, [])
            if section["title"] not in titles:
                titles.append(section["title"])
    logged = {str(entry.get("run_id")): entry for entry in runs()}
    order = [run_id for run_id in logged if run_id in used]
    order += [run_id for run_id in used if run_id not in logged]
    rows = []
    for run_id in order:
        entry = logged.get(run_id) or {}
        run = responses.get(f"{base}/runs/{run_id}") or {}
        module = responses.get(f"/v1/modules/{run.get('module') or entry.get('module')}") or {}
        operation_id = run.get("operation") or entry.get("operation")
        operation: dict[str, Any] = next(
            (item for item in module.get("operations", []) if item.get("id") == operation_id), {}
        )
        config = entry.get("config") or run.get("config") or {}
        reasons = entry.get("reasons") or {}
        why = (
            "; ".join(str(value) for value in reasons.values())
            if isinstance(reasons, dict)
            else str(reasons)
        )
        rows.append(
            {
                "run": run_id,
                "analysis": entry.get("question") or operation.get("title") or str(operation_id),
                "operation": operation.get("title") or str(operation_id),
                "settings": _settings(config, operation),
                "why": why,
                "used_in": used[run_id],
            }
        )
    return rows


def write_report(session: Any) -> Path:
    """Write ``report.html``: the report with the app's boards and charts, in one file.

    It holds a copy of every result it shows, so it opens offline, can be sent to others and
    keeps working after the session ends. Call it after every change to the report.
    """
    doc = _load_report()
    cited = [view["run"] for section in doc["sections"] for view in section["views"]]
    run_ids = list(dict.fromkeys(cited))
    script, style = _viewer()
    snapshot = _snapshot(session, run_ids)
    responses = snapshot["responses"]
    base = f"/v1/sessions/{_id(session)}"
    for section in doc["sections"]:
        for run_id in section.get("based_on") or []:
            # Supporting steps appear in the method table only: their run and module, no tables.
            key = f"{base}/runs/{run_id}"
            if key not in responses:
                responses[key] = session._http.get_json(key)
            module_key = f"/v1/modules/{responses[key]['module']}"
            if module_key not in responses:
                responses[module_key] = session._http.get_json(module_key)
    payload = {
        **doc,
        "updated_at": _now(),
        "session_id": _id(session),
        "method": _method_rows(doc, responses, base),
        "snapshot": snapshot,
    }
    data = json.dumps(payload, separators=(",", ":"), default=str).replace("</", "<\\/")
    title = str(doc.get("title") or "Analysis report").replace("<", "&lt;")
    safe_script = script.replace("</script", "<\\/script")
    html = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{title}</title><style>{style}</style></head><body>"
        f"<div id='root'></div><script type='application/json' id='aie-report-data'>{data}</script>"
        f"<script>{safe_script}</script></body></html>"
    )
    path = workdir() / REPORT_HTML
    path.write_text(html, encoding="utf-8")
    return path


# ---------------------------------------------------------------------- figures


FIGURE_INDEX = "index.json"


def _figure_path(result: Any, filename: str | None, chart_id: str | None, suffix: str) -> Path:
    """``figures/<operation>_<chart>[_suffix].html``, readable in chat (no run ids).

    Drawing the same chart of the same run again overwrites its file; another run of the same
    operation gets ``_2``, ``_3``, so an earlier answer's chart is not replaced.
    """
    figures = workdir() / FIGURES_DIR
    figures.mkdir(exist_ok=True)
    if filename:
        return figures / (filename if filename.endswith(".html") else f"{filename}.html")
    run = getattr(result, "run", None)
    operation = str(getattr(run, "operation", "") or "result")
    base = "_".join(part for part in (operation, chart_id or "chart", suffix) if part)
    base = re.sub(r"[^A-Za-z0-9_.-]+", "-", base)
    index_path = figures / FIGURE_INDEX
    index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.is_file() else {}
    run_id = _id(run) if run is not None else ""
    name, number = base, 1
    while index.get(name, run_id) != run_id:
        number += 1
        name = f"{base}_{number}"
    index[name] = run_id
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return figures / f"{name}.html"


def figure(
    result: Any, chart_id: str | None = None, filename: str | None = None, **facets: Any
) -> Path:
    """Render one of the result's charts to an HTML file in ``figures/``; returns its path.

    Needs the SDK's ``plot`` extra (plotly). ``facets`` select what the chart shows, for
    example ``equipment_id="pump_1"``.
    """
    fig = result.plot(chart_id, **facets)
    suffix = "_".join(f"{value}" for value in facets.values())
    path = _figure_path(result, filename, chart_id, suffix)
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
    # one file per choice of the other facets (a feature), so they do not overwrite each other
    path = _figure_path(
        result, filename, chart_id, "_".join([*(str(v) for v in facets.values()), "fleet"])
    )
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
    if command == "samples":
        from amygda_ai_engine_sdk import Client

        with Client() as client:
            goal = int(sys.argv[2]) if len(sys.argv) > 2 else None
            print(sample_choices(client, goal))
        return 0
    if command == "setup":
        try:
            from amygda_ai_engine_sdk import Client

            with Client() as client:
                print(setup_check(client))
        except Exception as exc:  # no key or no SDK: describe what can be seen locally
            print(setup_check())
            print(f"- Connection: not tried ({type(exc).__name__}: {exc})")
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
    print(
        "usage: aie_log.py [setup | samples [GOAL] | runs | state | show RUN_ID]", file=sys.stderr
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
