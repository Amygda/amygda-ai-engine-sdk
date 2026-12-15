# Run an analysis

Each analysis is a method on the session, grouped by module:

```python
result = session.data_understanding.quality_summary(dataset)
result = session.change_detection.tune(dataset, n_trials=200)
result = session.prognostics.rul.forecast_single(dataset, feature="wear", threshold=5.0)
```

The [Modules](../modules/index.md) pages list every analysis, the data it needs, every setting
with its allowed values and default, and what the result holds.

## Settings

Every setting is an optional keyword argument. Leave one out and the AI Engine uses its
default.

```python
session.change_detection.tune(dataset, objective="recall", n_trials=50)
```

A misspelled setting raises a `TypeError` straight away, before anything is sent.

## Let the AI Engine choose the settings

Most analyses can suggest settings that suit your data, with the reason for each:

```python
suggestion = session.change_detection.suggest_config("tune", dataset)
print(suggestion.explain())

result = session.change_detection.tune(dataset, suggestion)              # as suggested
result = session.change_detection.tune(dataset, suggestion, n_trials=50) # with one change
```

Keyword arguments always win over the suggestion.

## Long analyses

By default the call waits for the result. Pass `wait=False` to get a **run** back straight away
and carry on:

```python
run = session.state_mapping.optimise(dataset, wait=False)
...
result = run.wait(progress=True)    # shows a progress bar
```

`run.cancel()` stops it. `session.runs()` lists the runs in the session.

## Chain analyses

Some results can feed the next analysis, for example operating-state labels feeding an
explanation of what drives each state:

```python
states = session.state_mapping.optimise(dataset)
labelled = states.save_derived("state_labels")
impact = session.explainability.feature_impact(labelled)
```

## Repeat an analysis

The same data, settings and seed always give the same result. `result.reproduce()` returns a
script that re-runs exactly this analysis:

```python
from pathlib import Path

Path("reproduce.py").write_text(result.reproduce())
```

While the session is open, the script re-attaches to it (`ses_…` is the session, `ds_…` a
dataset in it). Once the session has ended, it starts a new session and rebuilds the input:
samples are loaded again, results of earlier steps are recreated by running those steps again,
and data you uploaded is uploaded again from the script's `SOURCES`. Fill those in with the
same file paths or DataFrames. The script compares the data fingerprint with the original run,
so you know whether the numbers are comparable.

See [`Session`](../reference/session.md) and [`Run`](../reference/runs.md) for every option.
