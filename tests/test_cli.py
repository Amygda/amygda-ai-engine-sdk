"""Command line: API commands against the fake API, skill install and local compose in tmp dirs."""

from __future__ import annotations

import functools
import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

import amygda_ai_engine_sdk
from amygda_ai_engine_sdk import DEFAULT_BASE_URL, Client, __version__, cli

PACKAGE_ROOT = Path(__file__).parents[1]


@pytest.fixture
def run(api, monkeypatch, capsys, helpers):
    """Run the CLI against the fake API; returns (exit code, stdout, stderr)."""
    monkeypatch.setenv("AIENGINE_API_KEY", helpers.API_KEY)
    monkeypatch.setattr(
        cli, "Client", functools.partial(Client, transport=httpx.MockTransport(api.handler))
    )

    def invoke(*argv: str) -> tuple[int, str, str]:
        code = cli.main(list(argv))
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return invoke


# ------------------------------------------------------------------ API commands


def test_no_command_prints_help(run):
    code, out, _ = run()
    assert code == 2 and "COMMAND" in out


def test_version(run, api):
    code, out, _ = run("version")
    assert code == 0
    assert out.splitlines() == [
        f"amygda-ai-engine-sdk {__version__}",
        f"API 1.0.0 (core 2.0.0) at {DEFAULT_BASE_URL}",
    ]
    code, out, _ = run("version", "--json", "--base-url", "http://other.test")
    assert json.loads(out) == {"sdk_version": __version__, "base_url": "http://other.test",
                               "api_version": "1.0.0", "core_version": "2.0.0"}  # fmt: skip


def test_version_without_api(run, api):
    api.add("GET", "/v1/health", httpx.ConnectError("refused"))
    code, out, _ = run("version")
    assert code == 0 and out.splitlines() == [
        f"amygda-ai-engine-sdk {__version__}",
        "API not reachable",
    ]


def test_health(run, api, helpers):
    api.add("GET", "/v1/ready", {"status": "ready"})
    api.add("GET", "/v1/me", helpers.load("me"))
    code, out, _ = run("health")
    assert code == 0 and out.strip() == f"ready: API 1.0.0 (core 2.0.0) at {DEFAULT_BASE_URL}"
    code, out, _ = run("--json", "health")  # global options work before the command too
    assert code == 0 and json.loads(out)["api_version"] == "1.0.0"

    api.add("GET", "/v1/ready", helpers.error(503, "not_ready", "Worker is starting."))
    code, out, err = run("health")
    assert code == 1 and out == "" and "Worker is starting" in err

    api.add("GET", "/v1/ready", {"status": "ready"})
    api.add("GET", "/v1/health", dict(helpers.load("health"), api_version="2.0.0"))
    code, _, err = run("health")
    assert code == 1 and "major" in err


def test_health_reports_a_key_or_licence_problem(run, api, helpers):
    api.add("GET", "/v1/ready", {"status": "ready"})
    api.add(
        "GET",
        "/v1/me",
        helpers.error(403, "licence_required", "This installation cannot be used: no licence."),
    )
    code, out, err = run("health")
    assert code == 1 and out == "" and "no licence" in err


def test_modules(run, api, helpers):
    api.add("GET", "/v1/modules", helpers.load("modules"))
    code, out, _ = run("modules")
    assert code == 0
    assert "change_detection - Change Detection" in out
    assert "  tune: Search EWMA parameters per feature" in out
    assert "  search_joint [experimental]:" in out
    assert "  forecast_fleet [not available]:" in out
    code, out, _ = run("modules", "--json")
    listed = json.loads(out)
    assert [module["id"] for module in listed] == [
        "change_detection",
        "pattern_search",
        "prognostics.rul",
    ]
    assert listed[0]["operations"][0] == {
        "id": "tune", "title": "Tune detection", "stability": "stable", "available": True,
        "description": "Search EWMA parameters per feature, against known events when available.",
    }  # fmt: skip


def test_describe(run, api, helpers):
    api.add("GET", "/v1/modules", helpers.load("modules"))
    code, out, _ = run("describe", "change_detection", "tune")
    assert code == 0 and out.startswith("change_detection.tune") and "n_trials" in out
    code, out, _ = run("describe", "change_detection", "tune", "--json")
    assert json.loads(out)["default_config"]["n_trials"] == 120
    code, _, err = run("describe", "nope")
    assert code == 1 and "Unknown module 'nope'" in err


def test_sessions(run, api, helpers):
    session = helpers.load("session")
    page = {
        "data": [session, dict(session, id="ses_other", name=None)],
        "next_cursor": None,
        "has_more": False,
    }
    api.add("GET", "/v1/sessions", page)
    code, out, _ = run("sessions", "list")
    assert (
        code == 0
        and out.splitlines()[0]
        == f"{helpers.SID}  rail fleet review  expires 2026-11-30T12:53:00+00:00"
    )
    code, out, _ = run("sessions", "list", "--json")
    assert [item["id"] for item in json.loads(out)] == [helpers.SID, "ses_other"]

    api.add("DELETE", f"/v1/sessions/{helpers.SID}", httpx.Response(204))
    api.add("DELETE", "/v1/sessions/ses_other", httpx.Response(204))
    code, out, _ = run("sessions", "delete", helpers.SID)
    assert code == 0 and out.strip() == "deleted 1 session(s)"
    code, out, _ = run("sessions", "delete", "--all")
    assert code == 0 and out.strip() == "deleted 2 session(s)"
    assert len(api.calls("DELETE")) == 3
    code, _, err = run("sessions", "delete")
    assert code == 1 and "session id or --all" in err


def test_missing_key_is_reported_without_a_traceback(run, monkeypatch):
    monkeypatch.delenv("AIENGINE_API_KEY")
    code, out, err = run("modules")
    assert code == 1 and out == "" and err.startswith("error: No API key")


def test_cli_never_prints_the_api_key(run, api, helpers):
    api.add("GET", "/v1/modules", helpers.load("modules"))
    api.add("GET", "/v1/ready", {"status": "ready"})
    outputs = [
        run("version"),
        run("health"),
        run("modules", "--api-key", helpers.API_KEY),
        run("describe", "nope"),
    ]
    assert all(helpers.API_KEY not in out + err for _code, out, err in outputs)
    assert api.calls("GET", "/v1/modules")[0].headers["X-API-Key"] == helpers.API_KEY


# -------------------------------------------------------------------------- skill


def test_package_data_is_bundled():
    with cli.bundled_skill() as skill:
        text = (skill / "SKILL.md").read_text()
        assert text.startswith("---\nname: amygda-ai-engine\n") and "description:" in text
    with cli.bundled_compose_file() as compose:
        assert "services:" in compose.read_text()
    assert (Path(amygda_ai_engine_sdk.__file__).parent / "py.typed").is_file()


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ((), ".claude/skills/amygda-ai-engine"),
        (("--agent", "claude"), ".claude/skills/amygda-ai-engine"),
        (("--target", "agents"), ".agents/skills/amygda-ai-engine"),
        (("--agent", "codex"), ".agents/skills/amygda-ai-engine"),
    ],
)
def test_skill_install_into_project(run, tmp_path, monkeypatch, argv, expected):
    monkeypatch.chdir(tmp_path)
    code, out, _ = run("skill", "install", *argv)
    destination = tmp_path / expected
    assert code == 0 and str(destination) in out
    assert (destination / "SKILL.md").read_text().startswith("---\nname: amygda-ai-engine")
    marker = json.loads((destination / cli.SKILL_MARKER).read_text())
    assert marker == {
        "installed_by": "amygda-ai-engine-sdk",
        "version": __version__,
        "skill": "amygda-ai-engine",
    }


def test_skill_install_global_and_path(run, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    assert run("skill", "install", "--global")[0] == 0
    assert (home / ".claude/skills/amygda-ai-engine/SKILL.md").is_file()
    custom = tmp_path / "custom skills"
    assert run("skill", "install", "--path", str(custom))[0] == 0
    assert (custom / "amygda-ai-engine/SKILL.md").is_file()
    with pytest.raises(SystemExit):
        run("skill", "install", "--global", "--path", str(custom))


def test_skill_install_updates_its_own_copy_only(run, tmp_path):
    destination = tmp_path / "amygda-ai-engine"
    assert run("skill", "install", "--path", str(tmp_path))[0] == 0
    (destination / "SKILL.md").write_text("stale")
    (destination / "leftover.md").write_text("from an older version")
    assert run("skill", "install", "--path", str(tmp_path))[0] == 0  # reinstall replaces our copy
    assert (destination / "SKILL.md").read_text().startswith("---")
    assert not (destination / "leftover.md").exists()

    foreign = tmp_path / "other" / "amygda-ai-engine"
    foreign.mkdir(parents=True)
    (foreign / "SKILL.md").write_text("someone else's skill")
    code, _, err = run("skill", "install", "--path", str(tmp_path / "other"))
    assert code == 1 and "was not installed by this command" in err
    assert (foreign / "SKILL.md").read_text() == "someone else's skill"
    code, _, err = run("skill", "uninstall", "--path", str(tmp_path / "other"))
    assert code == 1 and "not removing it" in err and foreign.exists()


def test_skill_uninstall(run, tmp_path):
    assert run("skill", "install", "--path", str(tmp_path))[0] == 0
    code, out, _ = run("skill", "uninstall", "--path", str(tmp_path))
    assert code == 0 and "removed skill" in out and not (tmp_path / "amygda-ai-engine").exists()
    code, out, _ = run("skill", "uninstall", "--path", str(tmp_path))
    assert code == 0 and "nothing to remove" in out


# -------------------------------------------------------------------------- local


@pytest.fixture
def docker(monkeypatch):
    """Record docker invocations instead of running them."""
    calls: list[dict] = []

    def fake_run(command, env=None, check=False):
        compose_file = Path(command[command.index("-f") + 1])
        calls.append({"command": command, "env": env, "compose_exists": compose_file.is_file()})
        return subprocess.CompletedProcess(command, fake_run.returncode)

    fake_run.returncode = 0
    monkeypatch.setenv("AIENGINE_LICENCE", "aielic1.from-env.sig")
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/local/bin/docker")
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    return calls, fake_run


def test_local_up(run, docker, tmp_path, monkeypatch):
    calls, _ = docker
    monkeypatch.chdir(tmp_path)
    code, out, _ = run("local", "up", "--port", "18123")
    assert code == 0
    command = calls[0]["command"]
    assert command[:3] == ["docker", "compose", "-f"] and command[3].endswith("docker-compose.yml")
    assert command[4:] == ["-p", "amygda-ai-engine", "up", "-d"]
    assert calls[0]["compose_exists"]
    assert calls[0]["env"]["AIENGINE_LOCAL_PORT"] == "18123"
    data_dir = Path(calls[0]["env"]["AIENGINE_LOCAL_DATA_DIR"])
    assert data_dir == (tmp_path / "ai-engine-data").resolve() and data_dir.is_dir()
    assert "http://localhost:18123" in out and "amygda-ai-engine-admin keys create" in out
    assert "export AIENGINE_BASE_URL=http://localhost:18123" in out
    assert calls[0]["env"]["AIENGINE_LICENCE"] == "aielic1.from-env.sig"


def test_local_up_takes_the_licence_from_a_file(run, docker, tmp_path):
    calls, _ = docker
    licence = tmp_path / "acme.licence"
    licence.write_text("aielic1.from-file.sig\n")
    assert run("local", "up", "--licence", str(licence), "--data-dir", str(tmp_path / "d"))[0] == 0
    assert calls[0]["env"]["AIENGINE_LICENCE"] == "aielic1.from-file.sig"


@pytest.mark.parametrize(
    ("licence", "message"),
    [
        (None, "a licence is needed to run ai-engine locally"),
        ("not a licence", "that is not an ai-engine licence"),
    ],
)
def test_local_up_needs_a_licence(run, docker, tmp_path, monkeypatch, licence, message):
    calls, _ = docker
    if licence is None:
        monkeypatch.delenv("AIENGINE_LICENCE")
    else:
        monkeypatch.setenv("AIENGINE_LICENCE", licence)
    code, _, err = run("local", "up", "--data-dir", str(tmp_path / "d"))
    assert code == 1 and message in err and calls == []
    assert not (tmp_path / "d").exists()


def test_local_up_reports_an_unreadable_licence_file(run, docker, tmp_path):
    code, _, err = run("local", "up", "--licence", str(tmp_path / "missing.licence"))
    assert code == 1 and "the licence file could not be read" in err


def test_local_up_with_web_and_data_dir(run, docker, tmp_path):
    calls, _ = docker
    data = tmp_path / "engine data"
    code, out, _ = run("local", "up", "--with-web", "--data-dir", str(data))
    assert code == 0 and "web app is at http://localhost:8080" in out
    assert calls[0]["command"][6:] == ["--profile", "web", "up", "-d"]
    assert calls[0]["env"]["AIENGINE_LOCAL_PORT"] == "8000"
    assert calls[0]["env"]["AIENGINE_LOCAL_DATA_DIR"] == str(data.resolve()) and data.is_dir()


def test_local_down_status_logs(run, docker):
    calls, _ = docker
    assert run("local", "down")[0] == 0
    assert run("local", "status")[0] == 0
    assert run("local", "logs", "-f")[0] == 0
    assert [call["command"][6:] for call in calls] == [
        ["--profile", "web", "down"],
        ["--profile", "web", "ps"],
        ["--profile", "web", "logs", "--follow"],
    ]


def test_local_passes_on_docker_failures(run, docker):
    _, fake_run = docker
    fake_run.returncode = 3
    code, out, _ = run("local", "up")
    assert code == 3 and "Create an API key" not in out


def test_local_without_docker(run, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    code, _, err = run("local", "status")
    assert code == 1 and "docker was not found" in err


def test_bundled_compose_file_is_valid_yaml():
    yaml = pytest.importorskip("yaml")
    with cli.bundled_compose_file() as compose:
        document = yaml.safe_load(compose.read_text())
    assert set(document["services"]) == {"api", "web"}
    assert document["services"]["web"]["profiles"] == ["web"]
    assert document["services"]["api"]["ports"] == ["127.0.0.1:${AIENGINE_LOCAL_PORT:-8000}:8000"]


# ---------------------------------------------------------------- package hygiene


def test_console_script_entry_point():
    pyproject = (PACKAGE_ROOT / "pyproject.toml").read_text()
    assert 'amygda-ai-engine = "amygda_ai_engine_sdk.cli:main"' in pyproject
    completed = subprocess.run([sys.executable, "-m", "amygda_ai_engine_sdk.cli", "skill", "--help"],
                               capture_output=True, text=True, check=False)  # fmt: skip
    assert completed.returncode == 0 and "install" in completed.stdout


def test_sdk_does_not_import_core_api_or_plotly():
    script = (
        "import sys, amygda_ai_engine_sdk, amygda_ai_engine_sdk.cli\n"
        "bad = [m for m in ('amygda_ai_engine', 'amygda_ai_engine_api', 'plotly') if m in sys.modules]\n"
        "print(bad)\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )
    assert completed.stdout.strip() == "[]"
    sources = (PACKAGE_ROOT / "src" / "amygda_ai_engine_sdk").glob("*.py")
    for source in sources:
        text = source.read_text()
        assert "import amygda_ai_engine\n" not in text and "from amygda_ai_engine " not in text
        assert "amygda_ai_engine_api" not in text and "from amygda_ai_engine." not in text


def test_public_exports_have_docstrings():
    import inspect

    missing = []
    for name in amygda_ai_engine_sdk.__all__:
        item = getattr(amygda_ai_engine_sdk, name)
        if not (inspect.isclass(item) or inspect.isfunction(item)):
            continue
        if not inspect.getdoc(item):
            missing.append(name)
        if inspect.isclass(item):
            for attribute, member in vars(item).items():
                public = not attribute.startswith("_") and (
                    inspect.isfunction(member) or isinstance(member, property)
                )
                if public and not inspect.getdoc(member):
                    missing.append(f"{name}.{attribute}")
    assert missing == []


def test_quickstart_notebook_is_valid_and_unexecuted():
    notebook = json.loads((PACKAGE_ROOT / "examples" / "quickstart.ipynb").read_text())
    assert notebook["nbformat"] == 4 and notebook["nbformat_minor"] >= 5
    assert notebook["metadata"]["kernelspec"]["name"] == "python3"
    ids = [cell["id"] for cell in notebook["cells"]]
    assert len(ids) == len(set(ids)) and len(ids) > 10
    for cell in notebook["cells"]:
        assert cell["cell_type"] in ("markdown", "code") and isinstance(cell["source"], list)
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            compile("".join(cell["source"]), "<cell>", "exec")
        assert "aie_" not in "".join(cell["source"])
    try:
        import nbformat
    except ImportError:
        return
    nbformat.validate(nbformat.from_dict(notebook))


def test_example_data_writes_the_same_pump_fleet_every_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from amygda_ai_engine_sdk.example_data import pump_fleet

    with pytest.warns(DeprecationWarning, match="load_sample"):
        readings, failures = pump_fleet()
    assert readings.shape == (4 * 60 * 24, 8)
    assert list(failures["equipment"]) == ["pump_1", "pump_2", "pump_3", "pump_4"]
    assert readings["pressure"].isna().sum() == 300
    with pytest.warns(DeprecationWarning):
        again, _ = pump_fleet()
    assert readings.equals(again)

    assert cli.main(["example-data", "--out", str(tmp_path / "data")]) == 0
    out = capsys.readouterr().out
    assert "pumps.csv" in out and "made-up fleet of 4 pumps" in out
    assert (tmp_path / "data" / "pumps.csv").stat().st_size > 0
    assert (tmp_path / "data" / "pump_failures.csv").read_text().count("bearing_failure") == 4


SAMPLES = {
    "data": [
        {"name": "motors", "title": "Traction motors", "summary": "Daily motor signals.",
         "kind": "timeseries", "suggested_modules": ["change_detection"],
         "events_sample": "motor_changes", "sector": "rail", "source": "synthetic"},
        {"name": "motor_changes", "title": "Motor changes", "kind": "events",
         "suggested_modules": [], "sector": "rail"},
        {"name": "filters", "title": "Hydraulic filters", "summary": "Filter pressure.",
         "kind": "timeseries", "suggested_modules": ["prognostics.rct"], "sector": "airline"},
    ]
}  # fmt: skip


def test_samples_lists_the_data_samples(run, api):
    api.add("GET", "/v1/samples", SAMPLES)
    code, out, _ = run("samples")
    assert code == 0
    assert "motors  Traction motors: Daily motor signals." in out
    assert "with events (motor_changes)" in out and "suits: prognostics.rct" in out
    assert "motor_changes  " not in out  # events come linked with their data
    code, out, _ = run("samples", "--json")
    assert [item["name"] for item in json.loads(out)] == ["motors", "motor_changes", "filters"]
