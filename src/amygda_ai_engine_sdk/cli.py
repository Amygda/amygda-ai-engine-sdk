"""The ``amygda-ai-engine`` command line.

Commands: ``version``, ``health``, ``modules``, ``describe``, ``sessions``, ``skill`` (install
the bundled agent skill) and ``local`` (run ai-engine on this machine with Docker Compose).
The API key comes from ``AIENGINE_API_KEY`` and is never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from contextlib import AbstractContextManager
from importlib import resources
from pathlib import Path
from typing import Any

import httpx

from amygda_ai_engine_sdk._version import __version__
from amygda_ai_engine_sdk.client import Client
from amygda_ai_engine_sdk.errors import AIEngineSDKError

__all__ = ["main"]

SKILL_NAME = "amygda-ai-engine"
SKILL_MARKER = ".amygda-ai-engine-skill.json"
COMPOSE_PROJECT = "amygda-ai-engine"
#: Where each agent looks for project skills. Agents without a folder of their own share
#: ``.agents/skills``.
AGENT_SKILL_DIRS = {
    "claude": ".claude/skills",
    "agents": ".agents/skills",
    "codex": ".agents/skills",
    "cursor": ".agents/skills",
    "copilot": ".agents/skills",
    "gemini": ".agents/skills",
    "other": ".agents/skills",
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return the process exit code (0 = success)."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "handler", None):
        parser.print_help()
        return 2
    try:
        return int(args.handler(args))
    except (AIEngineSDKError, httpx.TransportError, TimeoutError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except _CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


class _CliError(Exception):
    """A problem to report to the user without a traceback."""


def _build_parser() -> argparse.ArgumentParser:
    # The same options are accepted before and after the command. The copies on the
    # sub-commands use SUPPRESS so that an absent option does not overwrite one given earlier.
    top = argparse.ArgumentParser(add_help=False)
    common = argparse.ArgumentParser(add_help=False)
    for target, defaults in ((top, True), (common, False)):
        target.add_argument(
            "--base-url",
            default=None if defaults else argparse.SUPPRESS,
            help="your own installation, e.g. http://localhost:8000 (default: AIENGINE_BASE_URL, else the Amygda cloud)",
        )
        target.add_argument(
            "--api-key",
            default=None if defaults else argparse.SUPPRESS,
            help="API key (discouraged: prefer the AIENGINE_API_KEY environment variable)",
        )
        target.add_argument(
            "--json",
            action="store_true",
            default=False if defaults else argparse.SUPPRESS,
            help="machine-readable output",
        )

    parser = argparse.ArgumentParser(
        prog="amygda-ai-engine", description="Amygda ai-engine SDK command line.", parents=[top]
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    version = commands.add_parser(
        "version", parents=[common], help="show the SDK and AI Engine versions"
    )
    version.set_defaults(handler=_cmd_version)

    health = commands.add_parser(
        "health", parents=[common], help="check the AI Engine is ready and your key works"
    )
    health.add_argument(
        "--wait", type=float, default=0.0, metavar="SECONDS", help="wait up to this long"
    )
    health.set_defaults(handler=_cmd_health)

    modules = commands.add_parser("modules", parents=[common], help="list modules and operations")
    modules.set_defaults(handler=_cmd_modules)

    describe = commands.add_parser(
        "describe", parents=[common], help="describe a module or an operation"
    )
    describe.add_argument("module", nargs="?")
    describe.add_argument("operation", nargs="?")
    describe.set_defaults(handler=_cmd_describe)

    sessions = commands.add_parser("sessions", help="manage this key's sessions")
    session_commands = sessions.add_subparsers(
        dest="sessions_command", metavar="ACTION", required=True
    )
    session_list = session_commands.add_parser(
        "list", parents=[common], help="list active sessions"
    )
    session_list.set_defaults(handler=_cmd_sessions_list)
    session_delete = session_commands.add_parser("delete", parents=[common], help="delete sessions")
    session_delete.add_argument("session_id", nargs="?")
    session_delete.add_argument(
        "--all", action="store_true", help="delete every session of this key"
    )
    session_delete.set_defaults(handler=_cmd_sessions_delete)

    skill = commands.add_parser("skill", help="install the bundled agent skill")
    skill_commands = skill.add_subparsers(dest="skill_command", metavar="ACTION", required=True)
    for action, handler in (("install", _cmd_skill_install), ("uninstall", _cmd_skill_uninstall)):
        sub = skill_commands.add_parser(action, help=f"{action} the skill")
        sub.add_argument(
            "--agent", "--target", dest="agent", default="claude", choices=sorted(AGENT_SKILL_DIRS),
            help="which agent's skills folder to use (default: claude)",
        )  # fmt: skip
        where = sub.add_mutually_exclusive_group()
        where.add_argument(
            "--global", dest="global_", action="store_true", help="use the home directory"
        )
        where.add_argument(
            "--path", type=Path, metavar="DIR", help="skills directory to use instead"
        )
        sub.set_defaults(handler=handler)

    samples = commands.add_parser(
        "samples", parents=[common], help="list the sample datasets to try the AI Engine with"
    )
    samples.set_defaults(handler=_cmd_samples)

    example = commands.add_parser(
        "example-data", help="deprecated: use `samples` and Session.load_sample"
    )
    example.add_argument(
        "--out", type=Path, default=Path("example-data"), metavar="DIR",
        help="folder to write pumps.csv and pump_failures.csv to (default: ./example-data)",
    )  # fmt: skip
    example.set_defaults(handler=_cmd_example_data)

    local = commands.add_parser("local", help="run ai-engine on this machine with Docker Compose")
    local_commands = local.add_subparsers(dest="local_command", metavar="ACTION", required=True)
    up = local_commands.add_parser("up", help="start the local stack")
    up.add_argument("--port", type=int, default=8000, help="host port of the API (default 8000)")
    up.add_argument("--data-dir", type=Path, default=None, metavar="DIR", help="where data is kept")
    up.add_argument("--with-web", action="store_true", help="also start the web app")
    up.add_argument(
        "--licence",
        type=Path,
        default=None,
        metavar="FILE",
        help="the licence file Amygda issued (default: the AIENGINE_LICENCE variable)",
    )
    up.set_defaults(handler=_cmd_local_up)
    down = local_commands.add_parser("down", help="stop the local stack")
    down.set_defaults(handler=_cmd_local_down)
    status = local_commands.add_parser("status", help="show the local stack's containers")
    status.set_defaults(handler=_cmd_local_status)
    logs = local_commands.add_parser("logs", help="show the local stack's logs")
    logs.add_argument("-f", "--follow", action="store_true", help="keep following")
    logs.set_defaults(handler=_cmd_local_logs)
    return parser


def _client(args: argparse.Namespace, **overrides: Any) -> Client:
    return Client(api_key=args.api_key, base_url=args.base_url, **overrides)


def _emit(payload: Any) -> None:
    print(json.dumps(payload, indent=2, default=str))


# ------------------------------------------------------------------ API commands


def _cmd_version(args: argparse.Namespace) -> int:
    info: dict[str, Any] = {"sdk_version": __version__}
    try:
        with _client(args, timeout=5.0, max_retries=0) as client:
            health = client.health()
        info.update(
            base_url=client.base_url,
            api_version=health.api_version,
            core_version=health.core_version,
        )
    except (AIEngineSDKError, httpx.HTTPError):
        info["api"] = "not reachable"
    if args.json:
        _emit(info)
        return 0
    print(f"amygda-ai-engine-sdk {info['sdk_version']}")
    if "api_version" in info:
        print(f"API {info['api_version']} (core {info['core_version']}) at {info['base_url']}")
    else:
        print("API not reachable")
    return 0


def _cmd_health(args: argparse.Namespace) -> int:
    with _client(args, max_retries=0) as client:
        health = client.wait_until_ready(timeout=args.wait)
        # One call that needs the key: a wrong key or a missing licence shows up here, with
        # the API's own explanation, instead of at the first analysis.
        client.me()
        if args.json:
            _emit({"base_url": client.base_url, **health.to_dict()})
        else:
            print(
                f"ready: API {health.api_version} (core {health.core_version}) at {client.base_url}"
            )
    return 0


def _cmd_modules(args: argparse.Namespace) -> int:
    with _client(args) as client:
        modules = client.modules()
    if args.json:
        _emit(
            [
                {
                    "id": module.id,
                    "title": module.title,
                    "description": module.description,
                    "available": module.available,
                    "operations": [
                        {
                            "id": operation.id,
                            "title": operation.title,
                            "description": operation.description,
                            "stability": operation.stability,
                            "available": operation.available,
                        }
                        for operation in module.operations
                    ],
                }
                for module in modules
            ]
        )
        return 0
    for module in modules:
        print(f"{module.id} - {module.title}")
        for operation in module.operations:
            marks = [operation.stability] if operation.stability != "stable" else []
            if not operation.available:
                marks.append("not available")
            suffix = f" [{', '.join(marks)}]" if marks else ""
            print(f"  {operation.id}{suffix}: {operation.description or operation.title}")
    return 0


def _cmd_describe(args: argparse.Namespace) -> int:
    with _client(args) as client:
        if args.json:
            _emit(client.describe(args.module, args.operation, as_dict=True))
        else:
            print(client.describe(args.module, args.operation))
    return 0


def _cmd_sessions_list(args: argparse.Namespace) -> int:
    with _client(args) as client:
        sessions = client.sessions()
    if args.json:
        _emit([session.to_dict() for session in sessions])
        return 0
    if not sessions:
        print("no active sessions")
    for session in sessions:
        expires = session.expires_at.isoformat() if session.expires_at else "?"
        print(f"{session.id}  {session.name or '-'}  expires {expires}")
    return 0


def _cmd_sessions_delete(args: argparse.Namespace) -> int:
    if bool(args.session_id) == bool(args.all):
        raise _CliError("give a session id or --all (not both)")
    with _client(args) as client:
        targets = [session.id for session in client.sessions()] if args.all else [args.session_id]
        for session_id in targets:
            client.delete_session(session_id)
    if args.json:
        _emit({"deleted": targets})
    else:
        print(f"deleted {len(targets)} session(s)")
    return 0


# ------------------------------------------------------------------------- skill


def bundled_skill() -> AbstractContextManager[Path]:
    """Context manager giving the directory of the skill shipped inside this package."""
    return resources.as_file(resources.files("amygda_ai_engine_sdk") / "skill" / SKILL_NAME)


def bundled_compose_file() -> AbstractContextManager[Path]:
    """Context manager giving the Docker Compose file shipped inside this package."""
    return resources.as_file(
        resources.files("amygda_ai_engine_sdk") / "local" / "docker-compose.yml"
    )


def _skill_destination(args: argparse.Namespace) -> Path:
    root: Path
    if args.path is not None:
        root = Path(args.path).expanduser()
    else:
        base = Path.home() if args.global_ else Path.cwd()
        root = base / AGENT_SKILL_DIRS[args.agent]
    return root / SKILL_NAME


def _is_ours(directory: Path) -> bool:
    return (directory / SKILL_MARKER).is_file()


def _cmd_samples(args: argparse.Namespace) -> int:
    with _client(args) as client:
        samples = client.samples()
    if args.json:
        _emit([sample.to_dict() for sample in samples])
        return 0
    if not samples:
        print("this AI Engine offers no sample datasets")
    for sample in samples:
        if sample.kind == "events":
            continue  # loaded together with the data they belong to
        extras = [sample.sector or "", f"suits: {', '.join(sample.suggested_modules)}"]
        if sample.events_sample:
            extras.append(f"with events ({sample.events_sample})")
        print(f"{sample.name}  {sample.title or ''}: {sample.summary or ''}")
        print(f"    {'; '.join(item for item in extras if item)}")
    print("load one in Python with session.load_sample(name); its events come linked")
    return 0


def _cmd_example_data(args: argparse.Namespace) -> int:
    from amygda_ai_engine_sdk.example_data import DESCRIPTION, write_csv

    print(
        "note: example-data is deprecated; `amygda-ai-engine samples` lists the sample datasets "
        "and session.load_sample(name) loads one",
        file=sys.stderr,
    )
    readings, failures = write_csv(args.out)
    print(f"wrote {readings} and {failures}")
    print(DESCRIPTION)
    return 0


def _cmd_skill_install(args: argparse.Namespace) -> int:
    destination = _skill_destination(args)
    if destination.exists():
        if not destination.is_dir() or (any(destination.iterdir()) and not _is_ours(destination)):
            raise _CliError(
                f"{destination} exists and was not installed by this command; "
                "move it away or choose another --path"
            )
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with bundled_skill() as source:
        if not (source / "SKILL.md").is_file():
            raise _CliError("this installation of the SDK does not contain the skill")
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    marker = {"installed_by": "amygda-ai-engine-sdk", "version": __version__, "skill": SKILL_NAME}
    (destination / SKILL_MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
    print(f"installed skill {SKILL_NAME} {__version__} to {destination}")
    return 0


def _cmd_skill_uninstall(args: argparse.Namespace) -> int:
    destination = _skill_destination(args)
    if not destination.exists():
        print(f"nothing to remove at {destination}")
        return 0
    if not destination.is_dir() or not _is_ours(destination):
        raise _CliError(f"{destination} was not installed by this command; not removing it")
    shutil.rmtree(destination)
    print(f"removed skill {SKILL_NAME} from {destination}")
    return 0


# ------------------------------------------------------------------------- local


def _compose(arguments: list[str], extra_env: dict[str, str] | None = None) -> int:
    """Run ``docker compose`` with the bundled compose file and return its exit code."""
    if shutil.which("docker") is None:
        raise _CliError(
            "docker was not found on PATH; install Docker Desktop or Docker Engine first"
        )
    with bundled_compose_file() as compose_file:
        command = ["docker", "compose", "-f", str(compose_file), "-p", COMPOSE_PROJECT, *arguments]
        completed = subprocess.run(command, env={**os.environ, **(extra_env or {})}, check=False)
    return completed.returncode


def _licence_token(path: Path | None) -> str:
    """The licence for the local stack: from ``--licence FILE`` or ``AIENGINE_LICENCE``."""
    if path is not None:
        try:
            token = path.expanduser().read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise _CliError(f"the licence file could not be read: {exc}") from exc
    else:
        token = os.environ.get("AIENGINE_LICENCE", "").strip()
    if not token:
        raise _CliError(
            "a licence is needed to run ai-engine locally: pass --licence FILE with the licence "
            "file from Amygda, or set AIENGINE_LICENCE"
        )
    if not token.startswith("aielic1."):
        raise _CliError("that is not an ai-engine licence (it should start with 'aielic1.')")
    return token


def _cmd_local_up(args: argparse.Namespace) -> int:
    licence = _licence_token(args.licence)
    data_dir = (args.data_dir or Path.cwd() / "ai-engine-data").expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    env = {
        "AIENGINE_LOCAL_PORT": str(args.port),
        "AIENGINE_LOCAL_DATA_DIR": str(data_dir),
        "AIENGINE_LICENCE": licence,
    }
    arguments = ["--profile", "web"] if args.with_web else []
    code = _compose([*arguments, "up", "-d"], env)
    if code != 0:
        return code
    base_url = f"http://localhost:{args.port}"
    print(f"ai-engine is starting at {base_url} (data in {data_dir})")
    if args.with_web:
        web_port = os.environ.get("AIENGINE_LOCAL_WEB_PORT", "8080")
        print(f"The web app is at http://localhost:{web_port} (sign in with your API key)")
    admin = f"docker compose -p {COMPOSE_PROJECT} exec api amygda-ai-engine-admin"
    print("Create an API key (once):")
    print(f'  {admin} orgs create "My team"')
    print(f'  {admin} keys create --org "My team" --name "my key"')
    print("Then point the SDK at it:")
    print(f"  export AIENGINE_BASE_URL={base_url}")
    print("  export AIENGINE_API_KEY=<the key printed above>")
    print("  amygda-ai-engine health --wait 60")
    return 0


def _cmd_local_down(args: argparse.Namespace) -> int:
    return _compose(["--profile", "web", "down"])


def _cmd_local_status(args: argparse.Namespace) -> int:
    return _compose(["--profile", "web", "ps"])


def _cmd_local_logs(args: argparse.Namespace) -> int:
    return _compose(["--profile", "web", "logs", *(["--follow"] if args.follow else [])])


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
