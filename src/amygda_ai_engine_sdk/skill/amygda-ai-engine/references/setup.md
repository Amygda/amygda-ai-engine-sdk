# Setup

## Install

```bash
pip install "amygda-ai-engine-sdk[plot]"   # SDK + plotly for charts; Python 3.10+
amygda-ai-engine version                    # SDK version (and the API's when reachable)
```

The skill ships inside the SDK. To (re)install it for an agent:

```bash
amygda-ai-engine skill install                  # Claude Code: ./.claude/skills/amygda-ai-engine
amygda-ai-engine skill install --agent codex    # Codex, Cursor, Copilot, Gemini...: ./.agents/skills/
amygda-ai-engine skill install --global         # in the home directory instead of the project
```

It only replaces or removes copies it installed itself (it writes a marker file).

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
which one to upgrade (`pip install -U amygda-ai-engine-sdk` for the SDK).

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

`local up` prints the base URL and the two commands that create the first API key. Let the user
run them and export the key themselves.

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
