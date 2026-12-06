# Load your data

An analysis runs on a **dataset**: sensor readings over time, one row per reading, for one or
more pieces of equipment.

## From a file or a DataFrame

```python
dataset = session.upload("rail.csv")             # .csv, .csv.gz or .parquet
dataset = session.upload(frame, name="rail")     # a pandas DataFrame
```

For Excel files, read them with pandas and upload the DataFrame.

## Tell the AI Engine which column is which

Each dataset needs a **mapping**: which column holds the time, and which (if any) names the
piece of equipment. Every other numeric column is treated as a sensor.

```python
print(dataset.suggest_mapping())   # what the AI Engine thinks, and how sure it is
dataset.set_mapping(timestamp="timestamp", equipment_id="equipment")
```

If the suggestion is right, `dataset.mapping_state` is already `"confirmed"` and you can skip
this step.

## Failures and maintenance events

Some analyses compare sensor behaviour with known events, such as failures or repairs. Upload
them separately and link them to the sensor data:

```python
events = session.upload_events("failures.csv")
dataset.link_events(events)
```

## From a database

Use a read-only account. The password is kept only for this session and deleted with it.

```python
connection = session.connect("historian", url="postgresql://reader:...@db.example.com/historian")
connection.tables()
dataset = connection.load(
    "hourly_stats", time_column="timestamp", start="2025-01-01", end="2025-06-01"
)
```

## Example data

To try things out without your own data:

```python
for sample in client.samples():       # the example datasets available
    print(sample.name, "-", sample.summary)
dataset = session.load_sample(client.samples()[0].name)
```

Sample datasets arrive already mapped, with their events linked.

## Look at what you loaded

```python
dataset.preview(10)    # first rows
dataset.stats()        # rows, time range, equipment, columns
dataset.to_frame()     # the whole dataset as a DataFrame
```

See [`Dataset`](../reference/datasets.md) for every option.
