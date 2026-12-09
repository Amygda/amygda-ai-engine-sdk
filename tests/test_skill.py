"""The bundled agent skill and the example notebooks.

- packaging: the skill tree is complete and ``skill install`` copies all of it;
- lint: every SDK call written in the skill and the notebooks exists with that signature, and
  every module operation, config field, table, summary key, derived dataset and chart they name
  exists in the skill's operation catalogue (``references/catalog.json``, a snapshot of the
  API's ``GET /v1/modules``);
- the run-log helper ``scripts/aie_log.py``;
- the notebooks are valid nbformat 4 documents with their outputs cleared.

Regenerate the catalogue against a running API (after a module changes)::

    AIENGINE_BASE_URL=... AIENGINE_API_KEY=... python packages/sdk/tests/test_skill.py
"""

from __future__ import annotations

import ast
import functools
import importlib.util
import inspect
import json
import os
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, ClassVar

import pytest

import amygda_ai_engine_sdk
from amygda_ai_engine_sdk import (
    Client,
    Connection,
    Dataset,
    Result,
    Run,
    Session,
    Suggestion,
    Validation,
    cli,
)
from amygda_ai_engine_sdk.modules import MODULE_CLASSES

SKILL_DIR = Path(amygda_ai_engine_sdk.__file__).parent / "skill" / cli.SKILL_NAME
CATALOG_PATH = SKILL_DIR / "references" / "catalog.json"
EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"

EXPECTED_FILES = {
    "SKILL.md",
    "references/catalog.json",
    "references/setup.md",
    "references/sessions-and-data.md",
    "references/method.md",
    "references/errors.md",
    "references/report.md",
    "references/pipeline.md",
    "references/conversation.md",
    "references/workflows/data-quality.md",
    "references/workflows/change-detection.md",
    "references/workflows/operating-states.md",
    "references/workflows/features.md",
    "references/workflows/pattern-search.md",
    "references/workflows/prognostics.md",
    "references/workflows/health-review.md",
    "scripts/aie_log.py",
    "scripts/pipeline_template.py.txt",
    "assets/report-viewer.js",
    "assets/report-viewer.css",
}

EXPECTED_NOTEBOOKS = {
    "quickstart.ipynb",
    "01_data_quality.ipynb",
    "02_change_detection.ipynb",
    "03_operating_states.ipynb",
    "04_features.ipynb",
    "05_pattern_search.ipynb",
    "06_prognostics.ipynb",
    "07_health_review.ipynb",
}


def skill_files() -> set[str]:
    return {
        path.relative_to(SKILL_DIR).as_posix()
        for path in SKILL_DIR.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }


def catalog() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return data


# ===================================================================== packaging


def test_skill_tree_is_complete() -> None:
    files = skill_files()
    assert files >= EXPECTED_FILES, sorted(EXPECTED_FILES - files)
    assert not [name for name in files if name.endswith((".pyc", ".DS_Store"))]


def test_frontmatter_names_the_skill_and_triggers_on_equipment_analytics() -> None:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"---\nname: (?P<name>.+)\ndescription: (?P<description>.+)\n---\n", text)
    assert match, "SKILL.md must start with name/description frontmatter"
    assert match["name"] == cli.SKILL_NAME
    description = match["description"].lower()
    assert len(description) <= 1024
    for word in ("equipment", "sensor", "time series", "remaining useful life", "sdk"):
        assert word in description
    assert len(text.splitlines()) < 150, "keep SKILL.md short; details belong in references/"


def test_every_referenced_file_exists() -> None:
    for path in sorted(SKILL_DIR.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for name in re.findall(
            r"`((?:\.\./|references/|scripts/)?[\w./-]+\.(?:md|json|py))`", text
        ):
            if name.startswith(("references/", "scripts/")):
                target = SKILL_DIR / name
            elif (path.parent / name).exists() or "/" in name:
                target = path.parent / name
            else:  # bare name: a sibling or a file under references/
                candidates = [path.parent / name, SKILL_DIR / "references" / name]
                target = next((c for c in candidates if c.exists()), candidates[0])
            if name.endswith(".py") and not name.startswith("scripts/"):
                continue  # user scripts such as aie-work/reproduce/<run_id>.py
            assert target.exists(), f"{path.relative_to(SKILL_DIR)} names missing {name}"


def test_skill_install_copies_the_complete_tree(tmp_path: Path) -> None:
    destination = tmp_path / "skills"
    assert cli.main(["skill", "install", "--path", str(destination)]) == 0
    installed = destination / cli.SKILL_NAME
    copied = {
        path.relative_to(installed).as_posix() for path in installed.rglob("*") if path.is_file()
    }
    assert copied == skill_files() | {cli.SKILL_MARKER}
    for name in skill_files():
        assert (installed / name).read_bytes() == (SKILL_DIR / name).read_bytes(), name
    assert cli.main(["skill", "uninstall", "--path", str(destination)]) == 0
    assert not installed.exists()


def test_catalog_covers_every_session_namespace() -> None:
    modules = catalog()["modules"]
    declared = {
        name
        for name, member in inspect.getmembers(Session)
        if isinstance(member, property)
        and str(inspect.signature(member.fget).return_annotation)  # type: ignore[arg-type]
        in {"PrognosticsNamespace", *(cls.__name__ for cls in MODULE_CLASSES.values())}
    }
    assert declared == {module.split(".")[0] for module in modules}
    for module, info in modules.items():
        assert info["operations"], module
        for operation in info["operations"].values():
            assert {"config", "summary", "tables", "charts", "derived"} <= set(operation)


# ========================================================================== lint


@dataclass(frozen=True)
class Typ:
    """What the linter knows about an expression: an SDK class, maybe a module operation."""

    kind: str  # class name, "namespace" or "group"
    module: str | None = None
    operation: str | None = None


CLASSES: dict[str, type] = {
    "Client": Client,
    "Session": Session,
    "Dataset": Dataset,
    "Connection": Connection,
    "Run": Run,
    "Result": Result,
    "Suggestion": Suggestion,
    "Validation": Validation,
}
#: variable names the skill uses without assigning them in the same block
DEFAULT_VARIABLES = {
    "client": Typ("Client"),
    "session": Typ("Session"),
    "dataset": Typ("Dataset"),
    "events": Typ("Dataset"),
    "labels": Typ("Dataset"),
    "scores": Typ("Dataset"),
    "cycles": Typ("Dataset"),
    "connection": Typ("Connection"),
    "run": Typ("Run"),
    "result": Typ("Result"),
    "suggestion": Typ("Suggestion"),
}
RUN_KWARGS = {"events", "inputs", "seed", "name", "save_derived", "wait", "timeout", "progress"}
NAMESPACE_HELPERS = {
    "describe",
    "suggest_config",
    "validate",
    "run",
    "default_config",
    "schema",
    "operations",
    "info",
}
#: calls on these classes that return another SDK object
RETURNS = {
    ("Client", "session"): "Session",
    ("Client", "get_session"): "Session",
    ("Session", "upload"): "Dataset",
    ("Session", "upload_events"): "Dataset",
    ("Session", "load_sample"): "Dataset",
    ("Session", "dataset"): "Dataset",
    ("Session", "connect"): "Connection",
    ("Session", "connection"): "Connection",
    ("Session", "get_run"): "Run",
    ("Session", "suggest_config"): "Suggestion",
    ("Session", "validate"): "Validation",
    ("Dataset", "set_mapping"): "Dataset",
    ("Dataset", "link_events"): "Dataset",
    ("Dataset", "refresh"): "Dataset",
    ("Dataset", "wait"): "Dataset",
    ("Connection", "load"): "Dataset",
    ("Result", "save_derived"): "Dataset",
    ("Run", "refresh"): "Run",
}


@functools.cache
def instance_attributes(cls: type) -> set[str]:
    """Public names on ``cls``: methods, properties, pydantic fields and ``self.x`` in __init__."""
    names = {name for name in dir(cls) if not name.startswith("_")}
    names |= set(getattr(cls, "model_fields", {}))
    for klass in cls.__mro__:
        init = klass.__dict__.get("__init__")
        if inspect.isfunction(init):
            names |= set(re.findall(r"self\.([a-z]\w*)\s*(?::[^=\n]+)?=", inspect.getsource(init)))
    return names


class Linter(ast.NodeVisitor):
    def __init__(self, source: str, catalogue: dict[str, Any]) -> None:
        self.source = source
        self.modules: dict[str, Any] = catalogue["modules"]
        self.env: dict[str, Typ] = dict(DEFAULT_VARIABLES)
        self.errors: list[str] = []

    # -------------------------------------------------------------- helpers
    def fail(self, node: ast.AST, message: str) -> None:
        self.errors.append(f"{self.source}:{getattr(node, 'lineno', '?')}: {message}")

    def operation(self, module: str | None, operation: str | None) -> dict[str, Any] | None:
        if module is None or operation is None:
            return None
        found: dict[str, Any] | None = (
            self.modules.get(module, {}).get("operations", {}).get(operation)
        )
        return found

    def type_of(self, node: ast.AST) -> Typ | None:
        if isinstance(node, ast.Name):
            return self.env.get(node.id)
        if isinstance(node, ast.Attribute):
            owner = self.type_of(node.value)
            if owner is None:
                return None
            if owner.kind == "Session":
                if node.attr in self.modules:
                    return Typ("namespace", node.attr)
                if any(module.startswith(f"{node.attr}.") for module in self.modules):
                    return Typ("group", node.attr)
            if owner.kind == "group":
                return Typ("namespace", f"{owner.module}.{node.attr}")
            if owner.kind == "Result" and node.attr == "run":
                return Typ("Run", owner.module, owner.operation)
            return None
        if isinstance(node, ast.Call):
            return self.call_type(node)
        return None

    def call_type(self, node: ast.Call) -> Typ | None:
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "aie_log"
        ):
            return {"attach": Typ("Session"), "dataset": Typ("Dataset")}.get(func.attr)
        if not isinstance(func, ast.Attribute):
            return None
        owner = self.type_of(func.value)
        if owner is None:
            return None
        if owner.kind == "namespace":
            first = node.args[0] if node.args else None
            named = text_of(first)
            if func.attr == "suggest_config":
                return Typ("Suggestion", owner.module, named)
            if func.attr == "validate":
                return Typ("Validation", owner.module, named)
            if func.attr == "run":
                return Typ(self.result_kind(node), owner.module, named)
            if func.attr not in NAMESPACE_HELPERS:
                return Typ(self.result_kind(node), owner.module, func.attr)
            return None
        if owner.kind == "Session" and func.attr == "run" and len(node.args) >= 2:
            module, operation = (text_of(arg) for arg in node.args[:2])
            return Typ(self.result_kind(node), module, operation)
        if owner.kind == "Run" and func.attr in {"wait", "result"}:
            return Typ("Result", owner.module, owner.operation)
        returned = RETURNS.get((owner.kind, func.attr))
        return Typ(returned) if returned else None

    @staticmethod
    def result_kind(node: ast.Call) -> str:
        for keyword in node.keywords:
            if keyword.arg == "wait" and isinstance(keyword.value, ast.Constant):
                return "Result" if keyword.value.value else "Run"
        return "Result"

    # ---------------------------------------------------------------- visits
    def visit_Assign(self, node: ast.Assign) -> None:
        self.generic_visit(node)
        typ = self.type_of(node.value)
        for target in node.targets:
            if isinstance(target, ast.Name):
                if typ is not None:
                    self.env[target.id] = typ
                else:
                    self.env.pop(target.id, None)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            typ = self.type_of(item.context_expr)
            if isinstance(item.optional_vars, ast.Name) and typ is not None:
                self.env[item.optional_vars.id] = typ
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        owner = self.type_of(node.value)
        if owner is not None:
            if owner.kind == "namespace":
                spec = self.modules.get(owner.module or "")
                if spec is None:
                    self.fail(node, f"unknown module {owner.module}")
                elif node.attr not in NAMESPACE_HELPERS and node.attr not in spec["operations"]:
                    self.fail(node, f"{owner.module} has no operation {node.attr}")
            elif owner.kind in CLASSES and node.attr not in instance_attributes(
                CLASSES[owner.kind]
            ):
                self.fail(node, f"{owner.kind} has no attribute {node.attr}")
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        key = node.slice.value if isinstance(node.slice, ast.Constant) else None
        if isinstance(key, str) and isinstance(node.value, ast.Attribute):
            owner = self.type_of(node.value.value)
            spec = self.operation(owner.module, owner.operation) if owner else None
            if spec is not None and owner is not None:
                if owner.kind == "Result" and node.value.attr == "summary":
                    self.check(node, key, spec["summary"], "summary key")
                if owner.kind == "Run" and node.value.attr == "saved_datasets":
                    self.check(node, key, spec["derived"], "derived dataset")
        self.generic_visit(node)

    def check(
        self, node: ast.AST, name: str, allowed: list[str] | dict[str, Any], what: str
    ) -> None:
        if name not in allowed:
            self.fail(node, f"unknown {what} {name!r}; known: {', '.join(allowed)}")

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Attribute):
            owner = self.type_of(func.value)
            if owner is not None and owner.kind == "namespace":
                self.check_namespace_call(node, owner.module or "", func.attr)
            elif (
                owner is not None
                and owner.kind == "Session"
                and func.attr
                in {
                    "run",
                    "suggest_config",
                    "validate",
                }
            ):
                self.check_generic_call(node)
            elif owner is not None and owner.kind in CLASSES:
                self.check_signature(node, CLASSES[owner.kind], func.attr)
                if owner.kind == "Result":
                    self.check_result_call(node, owner, func.attr)
        self.generic_visit(node)

    def check_namespace_call(self, node: ast.Call, module: str, attr: str) -> None:
        spec = self.modules.get(module)
        if spec is None:
            return  # reported by visit_Attribute
        if attr in {"suggest_config", "validate", "run", "describe", "default_config", "schema"}:
            name = text_of(node.args[0] if node.args else None)
            if name is None:
                return
            if name not in spec["operations"]:
                self.fail(node, f"{module} has no operation {name}")
                return
            if attr in {"suggest_config", "validate"}:
                self.check_config_kwargs(node, module, name, {"events", "inputs"})
            if attr == "run":
                self.check_config_kwargs(node, module, name, RUN_KWARGS)
            return
        if attr in spec["operations"]:
            self.check_config_kwargs(node, module, attr, RUN_KWARGS)

    def check_generic_call(self, node: ast.Call) -> None:
        names = [text_of(arg) for arg in node.args[:2]]
        if (
            len(names) == 2
            and all(isinstance(name, str) for name in names)
            and self.operation(names[0], names[1]) is None
        ):
            self.fail(node, f"unknown operation {names[0]}.{names[1]}")
        self.check_signature(node, Session, getattr(node.func, "attr", ""))

    def check_config_kwargs(
        self, node: ast.Call, module: str, operation: str, extra: set[str]
    ) -> None:
        spec = self.modules[module]["operations"][operation]
        for keyword in node.keywords:
            if keyword.arg is None:
                continue
            if keyword.arg not in spec["config"] and keyword.arg not in extra:
                self.fail(node, f"{module}.{operation} has no config field {keyword.arg}")
            if keyword.arg == "save_derived" and isinstance(keyword.value, ast.List):
                for element in keyword.value.elts:
                    derived = text_of(element)
                    if derived is not None:
                        self.check(node, derived, spec["derived"], "derived dataset")

    def check_signature(self, node: ast.Call, cls: type, attr: str) -> None:
        member = getattr(cls, attr, None)
        if member is None or not callable(member) or isinstance(member, type):
            return
        try:
            signature = inspect.signature(member)
        except (TypeError, ValueError):
            return
        parameters = signature.parameters
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters.values()):
            return
        for keyword in node.keywords:
            if keyword.arg is not None and keyword.arg not in parameters:
                self.fail(node, f"{cls.__name__}.{attr}() has no parameter {keyword.arg}")

    def check_result_call(self, node: ast.Call, owner: Typ, attr: str) -> None:
        spec = self.operation(owner.module, owner.operation)
        first = text_of(node.args[0] if node.args else None)
        if spec is None or first is None:
            return
        outputs = {
            "table": ("tables", "table"),
            "save_derived": ("derived", "derived dataset"),
            "plot": ("charts", "chart"),
            "chart": ("charts", "chart"),
        }
        if attr in outputs:
            key, what = outputs[attr]
            self.check(node, first, spec[key], what)


def text_of(node: ast.AST | None) -> str | None:
    """The value of a string literal, else ``None``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def lint_python(code: str, source: str) -> list[str]:
    linter = Linter(source, catalog())
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        return [f"{source}: not valid Python: {error}"]
    linter.visit(tree)
    return linter.errors


def python_blocks(markdown: str) -> Iterator[tuple[int, str]]:
    for match in re.finditer(r"```python\n(.*?)```", markdown, flags=re.S):
        yield markdown[: match.start()].count("\n") + 1, match.group(1)


def test_skill_code_blocks_use_only_existing_sdk_calls() -> None:
    errors: list[str] = []
    blocks = 0
    for path in sorted(SKILL_DIR.rglob("*.md")):
        for line, code in python_blocks(path.read_text(encoding="utf-8")):
            blocks += 1
            errors += lint_python(code, f"{path.relative_to(SKILL_DIR)}@{line}")
    assert blocks >= 20
    assert not errors, "\n".join(errors)


def test_skill_prose_names_only_existing_operations() -> None:
    modules = catalog()["modules"]
    pattern = re.compile(
        r"(?<![\w.])("
        + "|".join(re.escape(m) for m in sorted(modules, key=len, reverse=True))
        + r")\.([a-z_]+)\b"
    )
    errors = []
    for path in sorted(SKILL_DIR.rglob("*.md")):
        for match in pattern.finditer(path.read_text(encoding="utf-8")):
            module, operation = match.groups()
            if module == "prognostics" or operation in NAMESPACE_HELPERS | {"md"}:
                continue
            if operation not in modules[module]["operations"]:
                errors.append(f"{path.name}: {module}.{operation}")
    assert not errors, errors


def test_skill_mentions_every_module_and_operation() -> None:
    text = "\n".join(p.read_text(encoding="utf-8") for p in SKILL_DIR.rglob("*.md"))
    for module, info in catalog()["modules"].items():
        for operation in info["operations"]:
            short = module.split(".")[-1]
            assert re.search(rf"{re.escape(short)}\W+{operation}|`{operation}`", text) or (
                operation in text
            ), f"{module}.{operation} is not covered by any workflow"


def test_linter_catches_mistakes() -> None:
    bad = """
result = session.change_detection.tune(dataset, objectiv="f1")
session.change_detection.tun(dataset)
dataset.preview(rows=5)
result.table("no_such_table")
result.summary["no_such_key"]
session.prognostics.rul.forecast_everything(dataset)
session.run("trendability", "rank", dataset)
"""
    errors = lint_python(bad, "bad")
    for expected in (
        "no config field objectiv",
        "no operation tun",
        "no parameter rows",
        "unknown table 'no_such_table'",
        "unknown summary key 'no_such_key'",
        "no operation forecast_everything",
        "unknown operation trendability.rank",
    ):
        assert any(expected in error for error in errors), (expected, errors)


# ================================================================ run log helper


def load_aie_log() -> ModuleType:
    spec = importlib.util.spec_from_file_location("aie_log", SKILL_DIR / "scripts" / "aie_log.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeRun:
    id = "run_1"
    operation = "tune"


class FakeResult:
    run = FakeRun()

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": "run_1",
            "module": "change_detection",
            "operation": "tune",
            "config": {"objective": "recall", "features": ["t"], "n_trials": 120},
            "provenance": {
                "requested_config": {"objective": "f1", "features": ["t"], "n_trials": 300},
                "seed": 42,
            },
            "summary": {"total_changes": 3},
        }

    def reproduce(self) -> str:
        return "print('again')\n"


class FakeSession:
    id = "ses_1"
    name = "review"

    def __init__(self) -> None:
        self.client = type("C", (), {"base_url": "http://localhost:8000"})()

    def dataset(self, key: str) -> str:
        return f"dataset:{key}"


class FakeClient:
    def get_session(self, session_id: str) -> str:
        return f"session:{session_id}"


class NotFoundError(Exception):
    """Stands in for the SDK's error (aie_log matches it by name)."""


class GoneClient:
    def get_session(self, session_id: str) -> str:
        raise NotFoundError(session_id)


def test_aie_log_state_and_attach(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path / "work"))
    aie_log = load_aie_log()
    with pytest.raises(RuntimeError, match="No session saved"):
        aie_log.attach(FakeClient())
    state = aie_log.save_state(FakeSession(), fleet="ds_1")
    assert state["session_id"] == "ses_1" and state["datasets"] == {"fleet": "ds_1"}
    assert state["base_url"] == "http://localhost:8000"
    assert "key" not in json.dumps(state).lower()
    assert aie_log.attach(FakeClient()) == "session:ses_1"
    assert aie_log.dataset(FakeSession(), "fleet") == "dataset:ds_1"
    assert aie_log.dataset(FakeSession(), "other") == "dataset:other"
    other = FakeSession()
    other.id = "ses_2"
    assert aie_log.save_state(other)["datasets"] == {}  # a new session forgets old ids


def test_aie_log_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    suggestion = type(
        "S", (), {"config": {"objective": "recall", "features": ["t"], "n_trials": 120}}
    )()
    entry = aie_log.record(
        FakeResult(),
        question="when?",
        suggestion=suggestion,
        reasons={"objective": "few false alarms"},
    )
    assert entry["changed_from_suggestion"] == {
        "n_trials": {"suggested": 120, "used": 300},
        "objective": {"suggested": "recall", "used": "f1"},
    }
    assert entry["unexplained_changes"] == ["n_trials"]
    assert (tmp_path / "reproduce" / "run_1.py").read_text() == "print('again')\n"
    assert [run["run_id"] for run in aie_log.runs()] == ["run_1"]
    assert aie_log._main(["show", "run_1"]) == 0
    assert '"question": "when?"' in capsys.readouterr().out
    assert aie_log._main(["show", "nope"]) == 1


def test_aie_log_ended_session_says_how_to_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    aie_log.save_state(FakeSession(), fleet="ds_1")
    with pytest.raises(aie_log.SessionEnded, match="Start a new session"):
        aie_log.attach(GoneClient())
    aie_log.source("fleet", sample="rail")
    with pytest.raises(aie_log.SessionEnded, match=r"aie_log.rebuild\(client\)"):
        aie_log.attach(GoneClient())


class ChainResult(FakeResult):
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def to_dict(self) -> dict[str, Any]:
        return self.data


def test_aie_log_writes_a_standalone_rerun_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    aie_log.save_state(FakeSession(), fleet="ds_1", failures="ds_2", labelled="ds_3")
    aie_log.source("failures", upload_events="failures.csv")
    aie_log.source("fleet", upload="pumps.csv", mapping={"timestamp": "t"}, events="failures")
    common = {"provenance": {"seed": 7}, "summary": {}}
    aie_log.record(
        ChainResult(
            {
                **common,
                "run_id": "run_1",
                "module": "state_mapping",
                "operation": "optimise",
                "dataset_id": "ds_1",
                "config": {"max_rows": 1800},
                "saved_datasets": {"state_labels": "ds_3"},
            }
        ),
        question="which states?",
    )
    aie_log.record(
        ChainResult({**common, "run_id": "run_x", "module": "m", "operation": "o"}),
        question="a discarded trial",
        in_rerun=False,
    )
    aie_log.record(
        ChainResult(
            {
                **common,
                "run_id": "run_2",
                "module": "explainability",
                "operation": "feature_impact",
                "dataset_id": "ds_3",
                "events_dataset_id": "ds_2",
                "config": {},
            }
        ),
        question="what drives them?",
    )
    script = (tmp_path / "rerun.py").read_text()
    compile(script, "rerun.py", "exec")
    assert "session.upload('pumps.csv', name='fleet')" in script
    assert "data['fleet'].set_mapping(**{'timestamp': 't'})" in script
    assert "data['fleet'].link_events(data['failures'])" in script
    assert "save_derived=['state_labels']" in script and "seed=7" in script
    assert "data['labelled'] = session.dataset(result.saved_datasets['state_labels'])" in script
    assert "    data['labelled'],\n" in script and "events=data['failures']" in script
    assert "discarded" not in script and "ses_1" not in script and "ds_1" not in script


def test_aie_log_rerun_recreates_data_saved_after_the_run_was_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    aie_log.save_state(FakeSession(), fleet="ds_1")
    aie_log.source("fleet", upload="pumps.csv")
    common = {"provenance": {"seed": 42}, "summary": {}, "config": {}}
    run = {**common, "run_id": "run_1", "module": "state_mapping", "operation": "optimise"}
    aie_log.record(ChainResult({**run, "dataset_id": "ds_1"}), question="which states?")
    # the usual order: record the run, then save its output and remember it under a label
    labels = type(
        "D",
        (),
        {"id": "ds_3", "source": {"type": "derived", "run_id": "run_1", "name": "state_labels"}},
    )()
    aie_log.save_state(FakeSession(), states=labels)
    assert "TODO" not in (tmp_path / "rerun.py").read_text()
    aie_log.record(
        ChainResult(
            {
                **common,
                "run_id": "run_2",
                "module": "explainability",
                "operation": "feature_impact",
                "dataset_id": "ds_3",
            }
        ),
        question="what drives them?",
    )
    script = (tmp_path / "rerun.py").read_text()
    compile(script, "rerun.py", "exec")
    assert "TODO" not in script and "save_derived=['state_labels']" in script
    assert "data['states'] = session.dataset(result.saved_datasets['state_labels'])" in script
    assert script.index("data['states'] =") < script.index("    data['states'],\n")


def test_aie_log_progress_prints_changes_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    show = load_aie_log().progress("states")
    show(0.0, "queued")
    show(0.0, "queued")
    show(0.456, "trial 9 of 20")
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 and lines[1].startswith("states   46 %  0:00  trial 9 of 20")


def test_aie_log_imports_on_the_oldest_supported_python() -> None:
    """The SDK supports Python 3.10; the helper must import there (no datetime.UTC)."""
    tree = ast.parse((SKILL_DIR / "scripts" / "aie_log.py").read_text())
    names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "datetime"
        for alias in node.names
    }
    assert "UTC" not in names


# ===================================================================== notebooks


def notebooks() -> list[Path]:
    return sorted(EXAMPLES_DIR.glob("*.ipynb"))


def test_every_workflow_has_a_notebook() -> None:
    assert {path.name for path in notebooks()} == EXPECTED_NOTEBOOKS


@pytest.mark.parametrize("path", notebooks(), ids=lambda path: path.name)
def test_notebook_is_valid_cleared_and_uses_existing_sdk_calls(path: Path) -> None:
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4 and notebook["nbformat_minor"] >= 4
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    assert set(notebook) == {"cells", "metadata", "nbformat", "nbformat_minor"}
    code = []
    for cell in notebook["cells"]:
        assert cell["cell_type"] in {"markdown", "code"}
        assert isinstance(cell["source"], list | str) and "id" in cell
        assert isinstance(cell["metadata"], dict)
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None, "clear outputs"
            code.append("".join(cell["source"]))
        else:
            assert "outputs" not in cell and "execution_count" not in cell
    source = "\n\n".join(code)
    assert not re.search(r"aie_[A-Za-z0-9]{20,}", path.read_text(encoding="utf-8")), "key in file"
    assert "tests/golden" not in source and ".parquet" not in source, "use synthetic data"
    errors = lint_python(source, path.name)
    assert not errors, "\n".join(errors)


# ======================================================= catalogue (regeneration)


def build_catalog(client: Client) -> dict[str, Any]:
    """Build ``references/catalog.json`` from a running API."""
    version = client.version()
    modules: dict[str, Any] = {}
    for info in client.modules():
        operations = {}
        for operation in info.operation_ids:
            spec = client.describe(info.id, operation, as_dict=True)
            inputs, outputs = spec["inputs"], spec["outputs"]
            operations[operation] = {
                "title": spec["title"],
                "description": spec["description"],
                "typical_runtime": spec["typical_runtime"],
                "stability": spec["stability"],
                "events": inputs.get("events"),
                "requires_role": inputs.get("requires_role"),
                "requires_columns": inputs.get("requires_columns") or [],
                "extra_inputs": inputs.get("extra") or [],
                "min_rows": inputs.get("min_rows"),
                "config": {field["name"]: field.get("default") for field in spec["fields"]},
                "summary": [item["name"] for item in outputs.get("summary", [])],
                "tables": {
                    item["name"]: [column["name"] for column in item.get("columns") or []]
                    for item in outputs.get("tables", [])
                },
                "charts": [item["id"] for item in outputs.get("charts", [])],
                "derived": [item["name"] for item in outputs.get("derived", [])],
            }
        modules[info.id] = {
            "title": info.title,
            "lifecycle_stage": info.lifecycle_stage,
            "description": info.description,
            "operations": operations,
        }
    return {
        "_note": (
            "Snapshot of GET /v1/modules for offline reference and the skill's lint test. The "
            "connected server is authoritative: check client.describe(module, operation)."
        ),
        "generated_from": {
            "api_version": version.api_version,
            "core_version": version.core_version,
        },
        "modules": modules,
    }


#: read at import time: the autouse fixture in conftest.py removes AIENGINE_* during tests
LIVE_API = (
    {"base_url": os.environ.get("AIENGINE_BASE_URL"), "api_key": os.environ.get("AIENGINE_API_KEY")}
    if os.environ.get("AIENGINE_SKILL_CATALOG_CHECK")
    else None
)


@pytest.mark.skipif(
    LIVE_API is None,
    reason="set AIENGINE_SKILL_CATALOG_CHECK=1 (plus AIENGINE_BASE_URL and AIENGINE_API_KEY) "
    "to compare the catalogue with a running API",
)
def test_catalog_matches_live_api() -> None:  # pragma: no cover - needs a server
    assert LIVE_API is not None
    with Client(**LIVE_API) as live_client:
        live = build_catalog(live_client)
    assert live["modules"] == catalog()["modules"]


if __name__ == "__main__":  # pragma: no cover - maintenance entry point
    with Client() as live_client:
        live_client.wait_until_ready()
        data = build_catalog(live_client)
    CATALOG_PATH.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {CATALOG_PATH} ({len(data['modules'])} modules)")
    sys.exit(0)


def test_aie_log_fleet_figure_and_review_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    go = pytest.importorskip("plotly.graph_objects")
    import pandas as pd

    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()

    class Chart:
        table = "series"

    class PlotResult:
        run = FakeRun()

        def chart(self, chart_id: str) -> Chart:
            return Chart()

        def table(self, name: str) -> pd.DataFrame:
            return pd.DataFrame({"equipment_id": ["p2", "p1", "p2"]})

        def plot(self, chart_id: str, **facets: Any) -> Any:
            return go.Figure(go.Scatter(y=[1, 2], name=facets["equipment_id"]))

    fleet = aie_log.fleet_figure(PlotResult(), "confidence_series")
    html = fleet.read_text()
    assert fleet.name == "tune_confidence_series_fleet.html"  # no run ids in chat paths
    assert html.count("plotly-graph-div") == 2 and html.index("p1") < html.index("p2")
    assert aie_log.fleet_figure(PlotResult(), "confidence_series") == fleet  # redrawn in place
    other = PlotResult()
    other.run = type("R", (), {"id": "run_2", "operation": "tune"})()
    assert aie_log.fleet_figure(other, "confidence_series").name == (
        "tune_confidence_series_fleet_2.html"
    )
    page = aie_log.review_page("Review", [("Changes", fleet)])
    assert "<h2>Changes</h2>" in page.read_text()
    assert "src='tune_confidence_series_fleet.html'" in page.read_text()


def test_aie_log_profile_is_kept_across_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    assert aie_log.profile() == {}
    aie_log.set_profile(role="reliability engineer", statistics="plain", goal=None)
    aie_log.save_state(FakeSession(), fleet="ds_1")
    other = FakeSession()
    other.id = "ses_2"
    aie_log.save_state(other)
    saved = aie_log.set_profile(goal="fleet condition")
    assert saved == aie_log.profile()
    assert saved == {
        "role": "reliability engineer",
        "statistics": "plain",
        "goal": "fleet condition",
    }


def test_aie_log_quality_card_mirrors_the_health_report() -> None:
    import pandas as pd

    aie_log = load_aie_log()
    tables = {
        "fitness": pd.DataFrame(
            {
                "module": ["change_detection", "prognostics.rul"],
                "title": ["Change Detection", "Prognostics (RUL)"],
                "status": ["ready", "blocked"],
                "reasons": ["", "No events linked."],
            }
        ),
        "column_summary": pd.DataFrame(
            {
                "column": ["equipment", "temp", "vib", "flow", "speed"],
                "role": ["equipment_id", "feature", "feature", "feature", "feature"],
                "missing_pct": [0.0, 1.0, 42.0, 0.0, 0.5],
                "outlier_pct": [None, 0.4, 2.0, 0.1, 6.0],
                "is_constant": [False, False, False, True, False],
            }
        ),
        "stuck_sensors": pd.DataFrame(
            {"feature": ["temp", "temp"], "equipment_id": ["p1", "p2"], "issue": ["stuck"] * 2}
        ),
    }

    class QualityResult:
        table_names: ClassVar[list[str]] = list(tables)
        config: ClassVar[dict[str, float]] = {
            "missing_good_below_pct": 5.0,
            "missing_acceptable_below_pct": 20.0,
            "outlier_good_below_pct": 5.0,
            "outlier_acceptable_below_pct": 10.0,
        }
        summary: ClassVar[dict[str, Any]] = {
            "verdict": "poor",
            "missing_rating": "acceptable",
            "outlier_rating": "good",
            "sensor_rating": "poor",
            "sampling_rating": "good",
            "rows": 12000,
            "equipment_count": 4,
            "feature_count": 4,
            "time_start": "2026-01-01T00:00:00",
            "time_end": "2026-03-31T23:00:00",
            "missing_pct_features": 10.9,
            "missing_pct_typical_equipment": 8.0,
            "outlier_pct": 2.1,
            "stuck_sensor_count": 3,
            "not_reporting_count": 1,
            "median_interval_seconds": 600.0,
            "batched_equipment_count": 1,
            "irregular_equipment_count": 0,
            "duplicates_dropped": 12,
        }

        def table(self, name: str) -> pd.DataFrame:
            return tables[name]

    card = aie_log.quality_card(QualityResult())
    assert card.startswith("**Data health: ✕ Poor**: the data needs attention: sensors rated poor.")
    assert "12,000 rows · 4 equipment · 4 features · 2026-01-01 to 2026-03-31" in card
    assert "| Missing data | ! Acceptable | 10.9 % of feature values missing (typical" in card
    assert "| Sensors | ✕ Poor | 3 stuck or flat, 1 long silences |" in card
    assert "a reading every 10 min; 1 of 4 record in bursts" in card
    assert "| Change Detection | ✓ Ready | - |" in card
    assert "| Prognostics (RUL) | ✕ Not yet | No events linked. |" in card
    # worst first (never changes, stuck, past the acceptable limit), then the softer ones
    assert (
        "**Needs a look** (4 of 4 features): `flow` never changes; `temp` stuck on 2 "
        "equipment; `vib` 42 % missing; `speed` 6 % outliers." in card
    )
    assert "12 duplicate rows dropped" in card
    assert "Needs a look** (4 of 4 features): `flow` never changes; and 3 more." in (
        aie_log.quality_card(QualityResult(), max_features=1)
    )
    focused = aie_log.quality_card(QualityResult(), modules=["change_detection"])
    assert "Change Detection" in focused and "Prognostics (RUL)" not in focused


class FakeHttp:
    """Answers the report snapshot's API calls from a small fixed set of responses."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.rows = [["p1", 1.0], ["p2", 2.0], ["p3", 3.0]]
        self.responses: dict[str, Any] = {
            "/v1/meta/chart-spec": {"version": 1},
            "/v1/modules": {"data": []},
            "/v1/sessions/ses_1/runs": {"data": [{"id": "run_1"}, {"id": "run_other"}]},
            "/v1/sessions/ses_1/runs/run_1": {
                "id": "run_1",
                "module": "change_detection",
                "operation": "tune",
                "dataset_id": "ds_1",
            },
            "/v1/sessions/ses_1/runs/run_0": {
                "id": "run_0",
                "module": "change_detection",
                "operation": "tune",
            },
            "/v1/sessions/ses_1/runs/run_1/result": {"tables": [{"name": "scores"}], "charts": []},
            "/v1/sessions/ses_1/datasets/ds_1": {"id": "ds_1"},
            "/v1/modules/change_detection": {
                "operations": [
                    {
                        "id": "tune",
                        "title": "Tune detection",
                        "default_config": {"objective": "f1", "features": None, "n_trials": 120},
                        "config_schema": {
                            "properties": {"objective": {"title": "Optimisation metric"}}
                        },
                    }
                ]
            },
        }

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self.calls.append(path)
        if path.endswith("/tables/scores"):
            offset, limit = (params or {})["offset"], (params or {})["limit"]
            return {
                "columns": [{"name": "equipment_id"}, {"name": "score"}],
                "rows": self.rows[offset : offset + limit],
                "total_rows": len(self.rows),
            }
        return json.loads(json.dumps(self.responses[path]))


def test_aie_log_report_sections_replace_in_place_and_write_one_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path / "work"))
    viewer = tmp_path / "viewer"
    viewer.mkdir()
    (viewer / "report-viewer.js").write_text("var a='</script>';", encoding="utf-8")
    (viewer / "report-viewer.css").write_text("body{}", encoding="utf-8")
    monkeypatch.setenv("AIE_REPORT_VIEWER", str(viewer))
    aie_log = load_aie_log()
    monkeypatch.setattr(aie_log, "TABLE_PAGE", 2)
    aie_log.record(
        FakeResult(), question="When did the pumps change?", reasons={"o": "fewer misses"}
    )

    aie_log.report_header("Pumps", summary="**Pump 2 first.**")
    aie_log.report_section("data", "The data", "Complete.")
    aie_log.report_section("changes", "When they changed", "Old text.")
    aie_log.report_section(
        "changes",
        "When they changed",
        "New text.",
        [aie_log.view(FakeResult(), chart="scores", caption="look here")],
        based_on=["run_0"],
    )
    aie_log.report_section("first", "First", after="data")
    aie_log.report_section("first", "First", before="data")
    assert [section["id"] for section in aie_log.report()["sections"]] == [
        "first",
        "data",
        "changes",
    ]
    doc = aie_log.report_remove("first")
    assert [section["id"] for section in doc["sections"]] == ["data", "changes"]
    assert doc["sections"][1]["body"] == "New text."
    assert doc["sections"][1]["views"] == [
        {"run": "run_1", "show": "chart", "chart": "scores", "caption": "look here"}
    ]
    assert aie_log.view("run_1", tab="Matches")["show"] == "tab"

    session = FakeSession()
    session._http = FakeHttp()  # type: ignore[attr-defined]
    path = aie_log.write_report(session)
    html = path.read_text(encoding="utf-8")
    assert path.name == "report.html" and html.count("</script>") == 2
    data = re.search(r"id='aie-report-data'>(.*?)</script>", html, re.S)
    assert data is not None
    payload = json.loads(data.group(1).replace("<\\/", "</"))
    snapshot = payload["snapshot"]
    # Only the runs the report shows are copied, with their whole tables, paged.
    assert snapshot["tables"]["run_1/scores"]["rows"] == session._http.rows
    assert snapshot["responses"]["/v1/sessions/ses_1/runs"]["data"] == [{"id": "run_1"}]
    assert "/v1/sessions/ses_1/runs/run_0/result" not in snapshot["responses"]
    # The method table: logged steps behind a section, settings that differ from the defaults.
    assert payload["method"] == [
        {
            "run": "run_1",
            "analysis": "When did the pumps change?",
            "operation": "Tune detection",
            "settings": ["Optimisation metric: recall", "Features: t"],
            "why": "fewer misses",
            "used_in": ["When they changed"],
        },
        {
            "run": "run_0",
            "analysis": "Tune detection",
            "operation": "Tune detection",
            "settings": [],
            "why": "",
            "used_in": ["When they changed"],
        },
    ]


def test_aie_log_report_link_opens_the_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    aie_log.report_section("states", "Operating states", "Three states.")
    links = tmp_path / "report-links"
    url = links.resolve().as_uri()
    # the link opens a page that moves on to report.html#section inside the browser, since a
    # file:// link loses its #section when the system hands it to the browser
    assert aie_log.report_link("states") == f"[Operating states]({url}/states.html)"
    page = (links / "states.html").read_text(encoding="utf-8")
    assert 'location.replace("../report.html#states")' in page
    assert "url=../report.html#states" in page
    with pytest.raises(KeyError, match="no section 'summary'"):
        aie_log.report_link()  # no summary written yet
    aie_log.report_header("Doors", summary="**Eight states.**")
    assert aie_log.report_link() == f"[Summary]({url}/summary.html)"
    assert aie_log.report_link("method", text="how") == f"[how]({url}/method.html)"
    with pytest.raises(KeyError, match="no section 'drift'"):
        aie_log.report_link("drift")


class SetupClient:
    """Answers the calls setup_check makes; ``fail`` makes the server unreachable."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.deleted: list[str] = []

    def health(self) -> Any:
        if self.fail:
            raise ConnectionError("refused")
        return SimpleNamespace(api_version="1.1.0")

    def me(self) -> Any:
        return SimpleNamespace(
            key_name="team", org_name="Acme", limits=SimpleNamespace(max_sessions=10)
        )

    def sessions(self) -> list[Any]:
        when = datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)
        return [
            SimpleNamespace(
                id=name,
                name=name.title(),
                counts={"datasets": 2, "runs": 5},
                storage_bytes=3_400_000,
                last_active_at=when,
                expires_at=when,
            )
            for name in ("ses_1", "ses_old")
        ]

    def delete_session(self, session_id: str) -> None:
        self.deleted.append(session_id)


def test_aie_log_setup_check_describes_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path / "aie-work"))
    monkeypatch.setenv("AIENGINE_API_KEY", "aie_secret_value")
    monkeypatch.delenv("AIENGINE_BASE_URL", raising=False)
    aie_log = load_aie_log()
    client = SetupClient()

    text = aie_log.setup_check(client)
    assert "AI Engine: Amygda cloud" in text and "API key: set" in text
    assert "aie_secret_value" not in text
    assert "Key: team · Acme; up to 10 sessions" in text
    assert "Ses_Old (ses_old): 2 datasets, 5 runs, 3.4 MB; last used 2026-12-07 09:30" in text
    assert "Work folder" in text and text.endswith(": empty")
    assert not (tmp_path / "aie-work").exists()  # looking creates nothing
    assert "Docker" not in text  # the server answers: nothing to install

    aie_log.save_state(FakeSession())  # made against http://localhost:8000
    aie_log.set_profile(goal="alerts that catch failures early")
    aie_log.record(FakeResult(), question="When did the pumps change?")
    text = aie_log.setup_check(client)
    assert "Ses_1 (ses_1): 2 datasets" in text.split("<- this work folder's session")[0]
    assert "session review (ses_1) (on the server)" in text
    assert "made on: this machine (http://localhost:8000) (not where the key now points)" in text
    assert "goal: alerts that catch failures early" in text
    assert "1 recorded runs, last: When did the pumps change?" in text
    assert client.deleted == []

    monkeypatch.setenv("AIENGINE_BASE_URL", "https://engine.acme.example")
    text = aie_log.setup_check(SetupClient(fail=True))
    assert "AI Engine: own installation (https://engine.acme.example)" in text
    assert "Server: not reachable or refused (ConnectionError: refused)" in text
    assert "Docker (to run it on this machine)" in text
    assert "Sessions on the server" not in text
    assert "  - session review (ses_1)" in text.splitlines()


def test_aie_log_set_aside_keeps_the_old_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path / "aie-work"))
    aie_log = load_aie_log()
    assert aie_log.set_aside() is None
    aie_log.save_state(FakeSession())
    aie_log.set_profile(role="engineer", statistics="main ideas", goal="alerts")
    moved = aie_log.set_aside()
    assert moved is not None and moved.is_absolute() and moved.name.startswith("aie-work-")
    assert (moved / "state.json").is_file()
    assert aie_log.load_state()["session_id"] is None
    # The user's answers about themselves carry over; the goal is asked again.
    assert aie_log.profile() == {"role": "engineer", "statistics": "main ideas"}
    text = aie_log.setup_check(SetupClient())
    assert "Ses_1 (ses_1): 2 datasets, 5 runs, 3.4 MB" in text
    assert f"<- work kept in {moved.name}" in text


def test_aie_log_settings_read_as_text() -> None:
    aie_log = load_aie_log()
    assert aie_log._plain(None) == "automatic"
    assert aie_log._plain(True) == "yes"
    assert aie_log._plain(0.30) == "0.30"
    assert aie_log._plain(list("abcdefgh")) == "a, b, c, d, e, f and 2 more"
    operation = {
        "default_config": {"ewma": None},
        "config_schema": {
            "properties": {
                "ewma": {
                    "title": "EWMA settings",
                    "items": {"properties": {"weight": {"title": "Weight", "default": 0.3}}},
                }
            }
        },
    }
    config = {"ewma": [{"feature": "t", "weight": 0.3}, {"feature": "p", "weight": 0.5}]}
    assert aie_log._settings(config, operation) == [
        "EWMA settings, t: defaults",
        "EWMA settings, p: Weight 0.50",
    ]


def test_aie_log_exclude_leaves_a_replaced_run_out_of_rerun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path))
    aie_log = load_aie_log()
    aie_log.record(FakeResult(), question="first try")
    aie_log.exclude("run_1")
    assert aie_log.runs()[0]["in_rerun"] is False
    with pytest.raises(KeyError):
        aie_log.exclude("run_9")


class PipelineEntry(FakeResult):
    """A recorded result with the fields the pipeline reads."""

    def __init__(self, run_id: str, operation: str, dataset_id: str, **extra: Any) -> None:
        self.run = type("R", (), {"id": run_id, "operation": operation})()
        self.entry = {
            "run_id": run_id,
            "module": "change_detection",
            "operation": operation,
            "dataset_id": dataset_id,
            "config": {"objective": "f1", "prediction_threshold": None},
            "provenance": {"seed": 7},
            **extra,
        }

    def to_dict(self) -> dict[str, Any]:
        return dict(self.entry)


class PipelineResult:
    def __init__(self, summary: dict[str, Any], alerting: bool) -> None:
        import pandas as pd

        self.summary = summary
        self.saved_datasets = {"change_scores": "ds_scores_new"}
        end = pd.Timestamp("2026-03-01" if alerting else "2026-02-01")
        self._alerts = pd.DataFrame({"equipment_id": ["d1"], "end_time": [end]})

    def table(self, name: str) -> Any:
        return self._alerts


class PipelineDataset:
    def __init__(self) -> None:
        from datetime import datetime, timezone

        self.time_range = (datetime(2025, 1, 1), datetime(2026, 3, 1, tzinfo=timezone.utc))
        self.calls: list[Any] = []

    def set_mapping(self, **mapping: Any) -> None:
        self.calls.append(("mapping", mapping))

    def link_events(self, events: Any) -> None:
        self.calls.append(("events", events))


class PipelineSession:
    def __init__(self, alerting: bool, fail: bool) -> None:
        self.alerting, self.fail = alerting, fail
        self.runs: list[tuple[str, Any, dict[str, Any]]] = []

    def __enter__(self) -> PipelineSession:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def upload(self, path: str, name: str) -> PipelineDataset:
        return PipelineDataset()

    def upload_events(self, path: str, name: str) -> str:
        return f"events:{path}"

    def dataset(self, dataset_id: str) -> str:
        return f"dataset:{dataset_id}"

    def run(self, module: str, operation: str, dataset: Any, config: Any, **kw: Any) -> Any:
        if self.fail:
            raise RuntimeError("server down")
        self.runs.append((operation, dataset, dict(config)))
        return PipelineResult({"op": operation}, self.alerting)


def test_aie_log_pipeline_fixes_found_values_and_runs_on_new_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import runpy

    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path / "work"))
    aie_log = load_aie_log()
    session = FakeSession()
    aie_log.save_state(session, doors="ds_doors", faults="ds_faults")
    aie_log.source("faults", upload_events="faults.csv")
    aie_log.source("doors", upload="doors.csv", mapping={"equipment_id": "id"}, events="faults")
    tune = PipelineEntry("run_t", "tune", "ds_doors")
    detect = PipelineEntry(
        "run_d", "detect", "ds_doors", saved_datasets={"change_scores": "ds_scores"}
    )
    alerts = PipelineEntry(
        "run_a",
        "generate_alerts",
        "ds_scores",
        summary={"prediction_threshold": 5.0, "counter_threshold": 3},
    )
    for result in (tune, detect, alerts):
        aie_log.record(result, question=result.run.operation)

    with pytest.raises(ValueError, match="list that step before it"):
        aie_log.write_pipeline({"alerts": alerts})
    with pytest.raises(KeyError, match="no 'missing' to fix"):
        aie_log.write_pipeline({"scores": detect, "alerts": alerts}, freeze={"alerts": ["missing"]})
    path = aie_log.write_pipeline(
        {"scores": detect, "alerts": alerts},
        freeze={"alerts": ["prediction_threshold", "counter_threshold"]},
        outputs={"alerts": ["alerts"]},
        attention='(results["alerts"].table("alerts")["end_time"] >= latest).any()',
        attention_note="a door is alerting",
        title="Door alerts",
    )
    text = path.read_text(encoding="utf-8")
    assert path.name == "pipeline.py" and "run_t" not in text  # tuning is not repeated
    assert "2 done, a door is alerting" in text
    compile(text, str(path), "exec")
    namespace = runpy.run_path(str(path))
    plan = namespace["PLAN"]
    assert [step["label"] for step in plan["steps"]] == ["scores", "alerts"]
    assert plan["steps"][0]["save"] == ["change_scores"]
    assert plan["steps"][1]["dataset"] == {"step": "scores", "saved": "change_scores"}
    assert plan["steps"][1]["config"] == {
        "objective": "auto",
        "prediction_threshold": 5.0,
        "counter_threshold": 3,
    }
    assert plan["steps"][0]["config"]["objective"] == "f1"  # not fixed: left as analysed
    assert plan["steps"][0]["seed"] == 7

    def main_with(alerting: bool, fail: bool, *argv: str) -> tuple[int, dict[str, Any]]:
        fake = PipelineSession(alerting, fail)
        client = type(
            "C",
            (),
            {
                "__enter__": lambda self: self,
                "__exit__": lambda self, *exc: None,
                "session": lambda self, name: fake,
            },
        )
        out = tmp_path / f"out-{alerting}-{fail}"
        code = namespace["main"].__globals__
        code["Client"] = client
        status = namespace["main"]([*argv, "--out", str(out)])
        return status, json.loads((out / "summary.json").read_text())

    status, summary = main_with(False, False, "--data", "doors=new.csv")
    assert status == 0 and summary["status"] == "ok" and summary["outputs"] == ["alerts_alerts.csv"]
    assert summary["inputs"] == {"doors": "new.csv"} and summary["data_until"].startswith("2026-03")
    status, summary = main_with(True, False)
    assert status == 2 and summary["attention"] == "a door is alerting"
    status, summary = main_with(False, True)
    assert status == 1 and summary["error"] == "RuntimeError: server down"
    assert namespace["main"](["--data", "nope=x.csv"]) == 1


def test_aie_log_sample_choices_suit_the_goal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AIE_WORKDIR", str(tmp_path / "aie-work"))
    aie_log = load_aie_log()

    def sample(
        name: str, modules: list[str], events: str | None = None, kind: str = "timeseries"
    ) -> Any:
        return SimpleNamespace(
            name=name, title=name.title(), summary=f"{name} signals.", kind=kind,
            suggested_modules=modules, events_sample=events, sector="rail",
        )  # fmt: skip

    client = SimpleNamespace(
        samples=lambda: [
            sample("conveyors", ["data_understanding"]),
            sample("motors", ["change_detection", "data_understanding"], events="motor_log"),
            sample("motor_log", [], kind="events"),
            sample("bearings", ["prognostics.rul"]),
            sample("filters", ["prognostics.rct"]),
            sample("doors", ["trendability"], events="door_log"),
        ]
    )
    text = aie_log.sample_choices(client, goal=3)  # alerts against failures
    assert text.splitlines() == [
        "1. Motors (recommended) [rail]: motors signals; its failure/maintenance log comes "
        "linked.  (name: motors)"
    ]
    text = aie_log.sample_choices(client, goal=5)  # remaining life: the prognostics samples lead
    assert [line.split(".")[1].split()[0] for line in text.splitlines()] == [
        "Bearings", "Filters", "Doors"
    ]  # fmt: skip
    everything = aie_log.sample_choices(client)
    assert len(everything.splitlines()) == 5 and "recommended" not in everything
    assert "Motor_Log" not in everything
    empty = SimpleNamespace(samples=lambda: [])
    assert aie_log.sample_choices(empty, goal=1) == "This AI Engine offers no sample datasets."
