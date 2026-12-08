# Amygda AI Engine SDK

Analyse industrial equipment sensor data from Python, or let your AI coding agent do it for you:
check data quality, detect changes, find operating states and what drives them, pick the
sensors that matter, search for past patterns, and forecast remaining useful life.

**Documentation: <https://amygda.github.io/amygda-ai-engine-sdk/>**: a guide, every analysis
with its settings and results, and a reference for every class.

## Install

```bash
pip install "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"
```

Python 3.10 or newer. Leave out `[plot]` if you do not need charts.

## Cloud or your own machine

The SDK works the same either way; only the setup differs.

| | Amygda cloud | Your own machine |
|---|---|---|
| Where the analysis runs | on Amygda's servers | on your computer or server, in Docker |
| Where your data goes | uploaded to Amygda for the session, deleted when it ends | nowhere: it stays on your machine |
| What you get from Amygda | an **API key** | a **licence file** |
| What you need to install | only this SDK | this SDK and [Docker](https://docs.docker.com/get-docker/) |
| Who creates API keys | Amygda | you, with one command |
| Web app | the address Amygda gave you | `http://localhost:8080` (start it with `--with-web`) |

### Amygda cloud

Ask Amygda for an API key. Set it once in your shell (or in your notebook's environment):

```bash
export AIENGINE_API_KEY=<your key>
amygda-ai-engine health      # says "ready" when everything is set up
```

That is all; continue with the [quickstart](#quickstart).

### Your own machine

Ask Amygda for a licence. You receive a licence file (for example `my-company.licence`); it
says who may run the AI Engine and until when, and it is checked on your machine without
contacting Amygda. With Docker running:

```bash
amygda-ai-engine local up --licence my-company.licence --with-web
```

This downloads and starts the AI Engine (`http://localhost:8000`) and the web app
(`http://localhost:8080`). The first time, create an API key with the two commands it prints:

```bash
docker compose -p amygda-ai-engine exec api amygda-ai-engine-admin orgs create "My team"
docker compose -p amygda-ai-engine exec api amygda-ai-engine-admin keys create --org "My team" --name "my key"
```

The key is shown once; keep it safe. Then point the SDK at your machine as well as setting
the key:

```bash
export AIENGINE_BASE_URL=http://localhost:8000
export AIENGINE_API_KEY=<the key you just created>
amygda-ai-engine health
```

`amygda-ai-engine local down` stops it; your data is kept for next time. When your licence
is renewed, run `local up` again with the new file.

### Keys and licences in short

- **API key**: needed for every request, cloud or local. Keep it in `AIENGINE_API_KEY`, not in
  your code or notebooks.
- **Address**: only on your own machine (`AIENGINE_BASE_URL=http://localhost:8000`) or an
  installation your team runs (the address they give you). Without it the SDK connects to
  Amygda's cloud.
- **Licence file**: needed only on your own machine. Without a valid one the AI Engine starts
  but refuses every request, and `amygda-ai-engine health` tells you what is wrong.

## Work with an AI agent

The SDK comes with a skill that teaches Claude Code, Codex, Cursor, GitHub Copilot, Gemini and
other coding agents to run these analyses for you. You ask in plain words; the agent picks the
analysis, starts from settings suggested for your data, explains any change it makes, reads the
warnings before reporting numbers, and keeps a log of every run with code to reproduce it (in
`aie-work/`).

1. Install the SDK and connect it, as above (cloud: set `AIENGINE_API_KEY`; own machine:
   `local up`, then `AIENGINE_BASE_URL` and `AIENGINE_API_KEY`; an installation your team
   runs: its address in `AIENGINE_BASE_URL` and `AIENGINE_API_KEY`).
2. In the folder where you will work with the agent, install the skill:

   ```bash
   amygda-ai-engine skill install                  # Claude Code
   amygda-ai-engine skill install --agent codex    # Codex
   amygda-ai-engine skill install --agent cursor   # also: copilot, gemini, agents, other
   amygda-ai-engine skill install --global         # for every project, not just this folder
   ```

3. Start a new agent session in that folder (agents load skills when a session starts) and ask,
   for example:
   - "Check whether `pumps.csv` is good enough to analyse."
   - "When did each pump change behaviour, and did the changes come before the failures in
     `failures.csv`?"
   - "Which sensors trend before a failure, and how long until pump 3 reaches a wear of 5.0?"
   - "Do a full health review of this fleet."

No data to hand yet? Ask the agent to use sample data: it suggests samples that suit what
you want to do (trains, aircraft, airport equipment), and you can ask for the full list or
switch at any time. `amygda-ai-engine samples` lists them too.

The agent uses the `AIENGINE_API_KEY` set in your environment and never writes it down. Set it
in the shell you start the agent from; do not paste the key into the chat.

### For agents setting this up

If a user asks you to set up the Amygda AI Engine SDK:

1. **Python environment.** Use the project's virtual environment if it has one (`.venv`);
   otherwise create it with `python3 -m venv .venv` (Python 3.10 or newer). Run every command
   below with that environment's programs (`.venv/bin/python`, `.venv/bin/amygda-ai-engine`;
   `.venv\Scripts\` on Windows). Install the SDK into it:
   `.venv/bin/python -m pip install "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"`.
2. **Ask where the AI Engine should run**, as a choice that says what each one needs
   (see the table above):
   - **Amygda cloud**: needs an API key from Amygda; nothing else to install. Data is uploaded
     to a session and deleted when the session ends. The user sets `AIENGINE_API_KEY`.
   - **This machine**: needs Docker, installed and running, and a licence file from Amygda.
     Data never leaves the machine. Check `docker info`; if Docker is missing or stopped, send
     the user to <https://docs.docker.com/get-docker/> and wait. Then run
     `amygda-ai-engine local up --licence <their licence file>`. It prints two commands that
     create the first API key: the user runs them in their own terminal, because the key is
     shown once and must not pass through you. The user sets
     `AIENGINE_BASE_URL=http://localhost:8000` and `AIENGINE_API_KEY`.
   - **An installation their team already runs**: needs its address and an API key from
     whoever runs it. The user sets `AIENGINE_BASE_URL` to that address and
     `AIENGINE_API_KEY`.

   A user with neither a key nor a licence asks Amygda for one: an API key for the cloud, a
   licence file for this machine. Never ask for the key in the chat and never write it to a
   file; the user sets the variables in the shell they start you from.
3. Run `amygda-ai-engine health`. It must say `ready`; otherwise its message says what is
   missing (key, address or licence).
4. Run `amygda-ai-engine skill install` (with `--agent` for your agent) in the user's working
   folder. Then tell the user, in plain words, to close this agent and start it again in the
   same folder, from a shell where the variables are set, so the skill loads. From then on,
   follow the skill.

## Quickstart

```python
from amygda_ai_engine_sdk import Client

client = Client()
client.wait_until_ready()

with client.session(name="rail review") as session:
    dataset = session.upload("rail.csv")  # or a pandas DataFrame
    if dataset.mapping_state != "confirmed":
        print(dataset.suggest_mapping())
        dataset.set_mapping(timestamp="timestamp", equipment_id="equipment")

    suggestion = session.change_detection.suggest_config("tune", dataset)
    print(suggestion.explain())  # the settings chosen for your data, and why

    result = session.change_detection.tune(dataset, suggestion)
    print(result.summary)
    for warning in result.warnings:  # read these before trusting the numbers
        print(warning)
    changes = result.table("changes")  # pandas DataFrame
    result.plot("ewma_series", equipment_id="car_1_1").show()

    print(result.reproduce())  # code that re-runs exactly this analysis
```

A session is a private workspace; it and everything in it are deleted when the `with` block
ends. Pass `keep=True` to keep it.

To see what you can run and which settings each analysis takes:

```python
print(client.describe())  # every analysis
print(client.describe("change_detection", "tune"))  # one analysis: settings and advice
```

## Examples

Each notebook makes its own example data, so you can run it straight away:

| Notebook | Question |
|---|---|
| [`quickstart`](examples/quickstart.ipynb) | the whole flow in one place |
| [`01_data_quality`](examples/01_data_quality.ipynb) | is my data good enough? |
| [`02_change_detection`](examples/02_change_detection.ipynb) | when did my assets change, and did changes come before failures? |
| [`03_operating_states`](examples/03_operating_states.ipynb) | which operating states exist, and what drives them? |
| [`04_features`](examples/04_features.ipynb) | which sensors are redundant, and which trend before failures? |
| [`05_pattern_search`](examples/05_pattern_search.ipynb) | has this pattern happened before? |
| [`06_prognostics`](examples/06_prognostics.ipynb) | how long until the limit? |
| [`07_health_review`](examples/07_health_review.ipynb) | a full health review of a fleet |

## Loading data

```python
dataset = session.upload(frame, name="rail")  # a pandas DataFrame
dataset = session.upload("rail.csv.gz")  # .csv, .csv.gz or .parquet
events = session.upload_events("failures.csv")  # failures or maintenance events
dataset.link_events(events)

dataset.preview(10)
dataset.to_frame()
```

For Excel files, read them with pandas and upload the DataFrame.

From a database (use a read-only account; the password is deleted with the session):

```python
connection = session.connect("historian", url="postgresql://reader:...@db.example.com/historian")
connection.tables()
dataset = connection.load(
    "hourly_stats", time_column="timestamp", start="2025-01-01", end="2025-06-01"
)
```

## Results

```python
result.summary  # headline numbers
result.warnings  # what to keep in mind when reading them
result.table("name")  # a result table as a DataFrame
result.plot("chart")  # a chart (needs [plot])
result.reproduce()  # code that re-runs this analysis
```

Long analyses can run in the background:

```python
run = session.state_mapping.optimise(dataset, wait=False)
result = run.wait(progress=True)
labelled = result.save_derived("state_labels")  # use a result as input to the next step
impact = session.explainability.feature_impact(labelled)
```

The same data, settings and seed always give the same result; `result.provenance` records them.

## When something goes wrong

Every error the SDK raises is an `AIEngineSDKError`, and its message says what to do.

| Error | Usually means |
|---|---|
| `ConfigurationError` | no API key set, or `AIENGINE_BASE_URL` is mistyped |
| `AuthenticationError` | the key is wrong, revoked or expired |
| `CompatibilityError` | the SDK and the AI Engine are too far apart; the message says which to update |
| `ValidationError` | a setting is out of range; the message names it |
| `RateLimitError` | too many requests at once; wait and retry |
| `RunFailed`, `RunTimeout` | an analysis failed or is still running (it keeps going; call `run.wait()` again) |

Brief network problems are retried automatically.

## Command line

```bash
amygda-ai-engine health                   # is the AI Engine ready, and does your key work?
amygda-ai-engine modules                  # the analyses you can run
amygda-ai-engine describe change_detection tune
amygda-ai-engine sessions list
amygda-ai-engine sessions delete --all

amygda-ai-engine local up --licence FILE [--port 8000] [--with-web]
amygda-ai-engine local status | logs | down
```

`--with-web` also starts the web app at `http://localhost:8080`.

## Licence

Apache-2.0 (see [`LICENSE`](LICENSE)). Using the AI Engine itself needs an API key or a
licence from Amygda.
