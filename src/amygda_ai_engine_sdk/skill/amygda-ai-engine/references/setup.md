# Setup

## Install

```bash
python -m pip install "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"
amygda-ai-engine version   # SDK version (and the API's when reachable)
```

Python 3.10 or newer; `[plot]` adds charts. Install into the project's virtual environment
(create one with `python3 -m venv .venv` when there is none) and run `python` and
`amygda-ai-engine` from that environment (`.venv/bin/...`) in every command of this skill.

The skill ships inside the SDK. To (re)install it for an agent:

```bash
amygda-ai-engine skill install                  # Claude Code: ./.claude/skills/amygda-ai-engine
amygda-ai-engine skill install --agent codex    # Codex, Cursor, Copilot, Gemini...: ./.agents/skills/
amygda-ai-engine skill install --global         # in the home directory instead of the project
```

It only replaces or removes copies it installed itself (it writes a marker file).

## Setup check

Run it at the start of every conversation, before the start questions; it reads and changes
nothing:

```bash
python <this skill's folder>/scripts/aie_log.py setup   # the Python the SDK is installed in
```

"Connection: not tried (... No module named 'amygda_ai_engine_sdk')" means that Python is not
the one the SDK is installed in: run it with the project's `.venv/bin/python`.

It says where the key points (Amygda cloud, an own installation, or this machine), whether the
server answers, the key's name and session limit, every session this key has on the server
(name, size, last used, expiry, which one the work folder uses) and what `aie-work/` holds from
earlier (its session and whether it still exists, goal, runs, report, pipeline). In Python:
`aie_log.setup_check(client)`.

Give the user the gist in two or three lines, including where it runs, then ask only what is
open, in the same round as the start questions, recommended option first:

- **Where to run**, only when no key or server works yet, or the user asks about or hints at
  another place (data that must stay on site, a server of their own); otherwise the gist says
  where it runs and the user can change it: Amygda cloud (nothing to install; data stays in a temporary session) · their own
  installation (a URL from their administrator) · this machine (needs Docker and their licence
  file from Amygda; data never leaves it). Each option says what it needs; a user with
  neither a key nor a licence asks Amygda for one. Recommend what already works; recommend this machine or their
  installation when the user says the data must not leave their site. The choice decides the
  setup below: cloud needs only `AIENGINE_API_KEY` with `AIENGINE_BASE_URL` unset; an own
  installation needs both; this machine needs Docker running (`docker info`) and
  `amygda-ai-engine local up --licence <file>` first (below). The user sets
  the variables themselves; run the setup check again afterwards.
- **Earlier work** in `aie-work/`: continue it (re-attach; `rebuild` when its session ended) ·
  start fresh, keeping it (`aie_log.set_aside()` moves it to `aie-work-<date>-<time>`, and
  carries the user's role and statistics answers to the new folder) · start fresh, deleting its
  session. Carry out the choice first, before `set_profile`, `save_state` or anything else
  writes to the folder. Recommend continuing when its goal matches what the user asks now. Work
  made against another place than the key now points to cannot be continued there: recommend
  starting fresh, or `rebuild` to repeat it on the new place.
- **Sessions on the server** other than the work folder's: list them by name, size and last use,
  and ask per session: keep · delete. A key can be shared by a team, so a session the user
  does not recognise may be a colleague's: say so, and recommend keeping it. A session marked "work kept in aie-work-…" belongs to
  work set aside earlier; say so, since deleting it leaves that work unable to continue
  (its `rerun.py` can still rebuild it). Recommend deleting only sessions the user knows are theirs
  and no longer needs, and only when the key is near its session limit; otherwise keep, they
  expire on their own. Delete only those
  the user names, with `client.delete_session(id)`, after saying their data goes with them.
  A session the user names to continue can be adopted: `aie_log.save_state(client.get_session(id,
  keep=True))` into an empty work folder.

Nothing is deleted, moved or switched without the user's answer. With nothing open (cloud key
works, no sessions, empty folder), say so in one line and go straight to the start questions.

## Connect

The SDK reads its settings from environment variables. With Amygda's cloud only the API key is
needed; `AIENGINE_BASE_URL` is set only when the user runs the AI Engine themselves.

| Variable | Meaning | Default |
|---|---|---|
| `AIENGINE_API_KEY` | API key (`aie_...`) | required |
| `AIENGINE_BASE_URL` | address of the user's own installation | Amygda's cloud |
| `AIENGINE_TIMEOUT` | seconds per ordinary request | 30 |

Rules for the key:

- Ask the user to set it in their shell or a secrets manager; never ask them to paste it into
  the chat. If they do, do not repeat it, do not write it to any file (scripts, notebooks,
  `aie-work/`), and suggest rotating it.
- Never pass it with `--api-key` or `Client(api_key=...)` in a script you write; rely on the
  environment. The SDK never prints it (objects show `aie_Zk3q...` only).

Check the connection before anything else:

```python
from amygda_ai_engine_sdk import Client

client = Client()  # ConfigurationError when AIENGINE_API_KEY is missing
health = client.wait_until_ready(timeout=60)  # also checks API/SDK compatibility
print(client.version())  # api_version, core_version, environment
print(client.me())  # key name, org and limits (max sessions, runs, upload MB)
```

or from the shell: `amygda-ai-engine health --wait 60` (exit code 0 when ready).

`CompatibilityError` means the API and SDK versions cannot work together; the message says
which one to upgrade (for the SDK: `python -m pip install -U "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"`).

## Hosted, on-prem or local

| Deployment | `AIENGINE_BASE_URL` | Key comes from |
|---|---|---|
| Amygda cloud | not set | Amygda |
| On-prem | the URL of their installation | their administrator (`amygda-ai-engine-admin keys create`) |
| Local (Docker) | `http://localhost:8000` (or `--port`) | `amygda-ai-engine-admin`, see below |

Running ai-engine on the user's own machine needs Docker and the licence file Amygda issued to
the user (it is checked offline; without it `local up` stops and the API refuses requests):

```bash
amygda-ai-engine local up --licence acme.licence --port 8000   # starts the API
amygda-ai-engine local status             # is it running?
amygda-ai-engine local logs -f            # server logs
amygda-ai-engine local down               # stop it (data stays in the data directory)
```

Check Docker first (`docker info`); if it is missing or stopped, send the user to
<https://docs.docker.com/get-docker/>. `local up` prints the base URL and the two commands that
create the first API key. The user runs them in their own terminal (the key is shown once and
must not pass through you) and exports the key themselves.

Data never leaves the machine with a local or on-prem deployment; say so if the user worries
about uploading sensor data. With the hosted service, data lives in a session that is deleted
when the session ends or expires.

## Discover what the server offers

Every module, operation, setting and default comes from `describe()`; check there rather than
assuming.

```python
print(client.describe())  # every module, one line per operation
print(client.describe("change_detection"))  # one module and its guidance
print(client.describe("change_detection", "tune"))  # fields, defaults, bounds, outputs
spec = client.describe("change_detection", "tune", as_dict=True)  # the same as data
```

Shell equivalents: `amygda-ai-engine modules`, `amygda-ai-engine describe change_detection tune`.
`references/catalog.json` is an offline snapshot of the same information.
