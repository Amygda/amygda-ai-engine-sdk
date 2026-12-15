# Method: configs, runs, provenance

This is what makes an ai-engine analysis repeatable. Follow it for every run.

## 1. Know the operation

```python
print(session.change_detection.describe("tune"))  # what it does, when to use it, every field
session.change_detection.operations  # operation ids the server offers
session.change_detection.default_config("tune")  # None values are decided from the data
session.change_detection.schema("tune")  # JSON schema: types, bounds, enums
```

`describe()` lists the inputs an operation needs (events required/optional/unused, a derived
dataset role such as `state_labels`, required columns, minimum rows), its config fields with
defaults and bounds, and its outputs: summary keys, tables, charts and derived datasets. Fields
marked `advanced` rarely need changing.

## 2. Start from the suggestion

```python
suggestion = session.change_detection.suggest_config("tune", dataset, features=["temperature"])
print(suggestion.explain())  # each chosen value with its reason
suggestion.warnings  # problems the server already sees
```

Keyword arguments to `suggest_config` are the fields you have already decided (from the user's
goal); the server fills in the rest from the data. `session.suggest_config(module, operation,
dataset, base_config={...})` is the generic form.

## 3. Choose the config for the user's goal

The suggestion is a sound default, not the answer. Adjust it to what the user is trying to
achieve, and record a reason per change. Typical reasons:

- *Goal:* "few, trustworthy alerts" means optimise precision or F1, not recall.
- *Domain fact from the user:* the real limit of a signal, the maintenance interval, the window
  in which a failure is foreseeable, the equipment that matters.
- *Data fact from ai-engine:* `quality_summary` showed a column is 40 % empty, so leave it out;
  `group_features` showed two sensors are duplicates, so use one.
- *A previous run:* "too many changes (263) for a review, so lower sensitivity".

Never set a value just to make a result look better without telling the user. When the
operation has a search (`tune`, `optimise`, `generate_alerts`), prefer letting ai-engine search
and constrain the search (objective, ranges, trials) over hand-picking the answer.

Pass the config as the suggestion plus overrides:

```python
result = session.change_detection.tune(dataset, suggestion, objective="f1", n_trials=200)
```

or as a plain dict: `session.change_detection.tune(dataset, {"features": ["temperature"]})`.
Unknown fields are rejected by the server (`ValidationError`), so a typo cannot silently
change the analysis.

## 4. Validate long runs first

```python
states_suggestion = session.state_mapping.suggest_config("optimise", dataset)
check = session.state_mapping.validate("optimise", dataset, states_suggestion, n_trials=50)
print(check.ok, [str(issue) for issue in check.issues])
check.resolved_config  # the config the run would use
```

`validate` answers `ok=False` with `issues` when the data cannot support the run (no cycle
column, no events, too few rows) and includes an `estimated_runtime` note: a run estimated at
hours is a reason to lower `max_rows` / `n_trials` before starting, and to tell the user.
A malformed config (unknown field, value out of bounds) raises `ValidationError` instead.

For minute-scale runs use `wait=False`, then wait with a progress line:

```python
run = session.state_mapping.optimise(dataset, states_suggestion, n_trials=50, wait=False)
aie_log.save_state(session)  # the run id is also recoverable with session.runs()
result = run.wait(timeout=1800, progress=aie_log.progress("states"))
```

`aie_log.progress(label)` prints the step name, the percentage the server reports, the elapsed
time and the server's message, one flushed line per change, so the user sees the run moving.
Never pass `progress=False`.

From a later process: `run = session.get_run(run_id)`, `run.refresh().state`, `run.wait()`,
`run.cancel()`. `session.runs(module="state_mapping")` lists runs and their states.

### Speed

- **Start independent runs together.** Runs that do not need each other's output (the four
  explanation runs on one set of state labels; `cluster_change_types` for several features)
  go in at once with `wait=False`, then are waited on in turn. Stay within the key's limit,
  `client.me().limits.max_concurrent_runs` (example below).
- **Quick pass first.** Run the suggested sample size without stability repeats
  (`stability_runs=0`) and enlarge only when a warning asks for it (for example
  `sample_is_small_share` or `states_unstable`); say so when you do.
- **One process for a session of work** where your environment allows it (a notebook kernel
  or one long-lived Python process), instead of a new process per step. When you do run one
  script per step, start it with `aie_log.attach(client)`.
- **Scripts you write print a line per step** (`print(..., flush=True)`) so progress shows as
  it happens. Never pipe their output through `tail` or `head`: that hides progress until the
  end and can hide the error.

```python
limit = client.me().limits.max_concurrent_runs or 2
features = ["temperature", "pressure", "vibration", "flow"]
results = []
for start in range(0, len(features), limit):
    batch = [
        session.change_detection.cluster_change_types(scores, feature=name, wait=False)
        for name in features[start : start + limit]
    ]
    results += [run.wait(progress=aie_log.progress("shapes")) for run in batch]
```

## 5. Read the result

```python
print(result)  # module.operation, state, summary keys
for issue in result.warnings:  # read these first
    print(issue.severity, issue.code, issue.message)
result.summary  # headline numbers (names are listed in describe())
result.diagnostics  # extra detail some operations return
result.table_names  # tables available
table = result.table(result.table_names[0])  # pandas DataFrame, downloaded once
result.to_frame()  # the operation's primary table
result.charts  # chart specs
result.derived  # derived datasets the run can save
```

Charts: `result.plot("ewma_series", equipment_id="pump_1")` returns a plotly figure (needs the
`plot` extra). Save it for the user with `aie_log.figure(result, "ewma_series",
equipment_id="pump_1")` (writes HTML into `aie-work/figures/`), then tell them the path. A
chart only displays ai-engine's numbers; it is not analysis outside ai-engine.

Derived datasets chain modules together: pass `save_derived=["change_scores"]` to the run, or
call `result.save_derived("change_scores")` afterwards; either returns or records a new
dataset in the session (`result.saved_datasets` maps names to ids). Save the id with
`aie_log.save_state(session, scores=derived_dataset)`.

## 6. Record the run

```python
aie_log.record(
    result,
    question="When did pump temperatures shift, and did shifts precede failures?",
    suggestion=suggestion,
    reasons={
        "objective": "user wants few false alarms, so F1 rather than recall",
        "n_trials": "more trials because two features are tuned together",
    },
)
```

`record` stores the run id, module and operation, the requested and resolved config, what was
changed from the suggestion (and flags changes without a reason), summary, warnings, provenance
(seed, data fingerprint, core and library versions, timings) and writes
`aie-work/reproduce/<run_id>.py` from `result.reproduce()`.

## 7. Reproduce and compare

- Same data (`result.provenance.data_fingerprint`), config (`result.config`) and seed
  (`result.provenance.seed`, default 42) give the same numbers. Running a reproduce script is
  the proof; do it when the user asks whether a result is stable or when results are disputed.
- Run-level arguments that `describe()` does not list, because they are not config fields:
  `seed=` (default 42), `save_derived=`, `wait=`, `timeout=`, `progress=`, `name=` on
  `session.run(...)` / `session.<module>.<operation>(...)`.
- To test sensitivity, change the seed (`seed=7`) or one config field and compare summaries;
  report both runs. A conclusion that flips with the seed is not a conclusion. Do this routinely
  after every search (`change_detection.tune`, `generate_alerts`, `state_mapping.optimise`): at
  tens of trials the chosen settings can differ by seed. Keep the check in the run log; mention
  it in chat and the report only when the conclusion changes with the seed.
- `result.to_dict()` is a JSON-safe record of a result (no table rows). An earlier run's result:
  `session.get_run(run_id).result()`.
- **`aie-work/rerun.py` rebuilds the whole analysis in a new session.** `aie_log` rewrites it
  after the first recorded run and after every step: it loads the data the way you told
  `aie_log.source()` (upload, sample, or a database load), links events, then runs every
  recorded step with its final config and seed, chaining saved derived datasets. Record a
  discarded trial with `in_rerun=False` to leave it out; when a later run replaces one already
  recorded (a first tuning pass, a run with the wrong signals), call `aie_log.exclude(run_id)`. `result.reproduce()` scripts re-attach
  to the session while it is open; once it is gone they rebuild one step in a new session but
  need the uploaded files filled into their `SOURCES`. `rerun.py` rebuilds everything on its own.
  Before the session is deleted, run `rerun.py` once, confirm it gives the same numbers, and
  give the user its path.

## Stepping outside ai-engine

You may compute things ai-engine does not offer (a unit conversion, a custom aggregation, a
domain formula the user supplies). When you do:

- say "outside ai-engine" next to the number, say how it was computed, and keep the code;
- never present it as an ai-engine output or mix it into a table of ai-engine numbers
  without marking it;
- prefer an ai-engine operation when one answers the question, and say if a module could do it.
