# Amygda AI Engine SDK

Analyse industrial equipment sensor data from Python: check data quality, detect changes,
find operating states and what drives them, pick the sensors that matter, search for past
patterns, and forecast remaining useful life.

## Install

```bash
pip install "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"
```

Python 3.10 or newer. Leave out `[plot]` if you do not need charts.

## A first analysis

Set your API key once (see [Connect](guide/connect.md)), then:

```python
from amygda_ai_engine_sdk import Client

client = Client()

with client.session(name="rail review") as session:
    dataset = session.upload("rail.csv")  # or a pandas DataFrame
    dataset.set_mapping(timestamp="timestamp", equipment_id="equipment")

    result = session.data_understanding.quality_summary(dataset)
    print(result.summary["verdict"])  # good, acceptable or poor

    suggestion = session.change_detection.suggest_config("tune", dataset)
    result = session.change_detection.tune(dataset, suggestion, n_trials=200)
    print(result.table("changes"))
    result.plot("ewma_series").show()
```

## Where to look

<div class="grid cards" markdown>

- **[Guide](guide/connect.md)**: connect, load data, run analyses, read results, handle errors.
- **[Modules](modules/index.md)**: every analysis, its settings, the data it needs and what
  it returns.
- **[Reference](reference/client.md)**: every class and method of the SDK.
- **[Examples](examples/quickstart.ipynb)**: notebooks you can run straight away; each makes
  its own example data.

</div>

Inside Python, `help()` works on everything too: `help(session.change_detection.tune)` shows
the same documentation as the [Change Detection](modules/change_detection.md) page.
