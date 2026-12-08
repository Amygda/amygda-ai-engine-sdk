# Sessions and data

## Sessions

A session is a private, temporary workspace on the server: it holds the datasets, database
connections and runs. **Ending a session deletes everything in it** (uploads, derived
datasets, results). Idle sessions expire after their TTL (24 h by default; every call resets
the clock).

Agents run one short process per step, so create the session with `keep=True` and save its id
in the work folder; later steps re-attach.

```python
import sys

sys.path.insert(0, "SKILL_DIR/scripts")  # the folder this skill was read from
import aie_log
from amygda_ai_engine_sdk import Client

client = Client()
session = client.session(name="pump fleet review", keep=True, ttl_hours=48)
aie_log.save_state(session)
print(session.id, session.expires_at)
```

Later steps:

```python
client = Client()
session = aie_log.attach(client)  # get_session(saved id), keep=True
dataset = aie_log.dataset(session, "fleet")
```

`attach` checks the session is still there. If it has ended (idle past its TTL, deleted, or
created with another API key), it raises `aie_log.SessionEnded`: its data is gone. Tell the
user in one line and offer to rebuild it; `aie_log.rebuild(client)` runs `aie-work/rerun.py`
in a new session and points the saved labels at the rebuilt datasets. An `aie-work/` folder
left from an earlier day is the usual cause: check `python aie_log.py state` before reusing
one.

- `client.sessions()` lists this key's sessions; reuse one the user names instead of creating a
  new one. Keys have a session limit (`client.me().limits`).
- `session.touch()` extends the idle TTL; `session.refresh()` reloads it.
- Ask the user before ending a session, and remind them the data will be deleted:
  `session.delete()` (always deletes) or `client.delete_session(session_id)`. Do it when they
  are done, so data does not linger.
- In a notebook or one-off script `with client.session(name="...") as session:` deletes the
  session when the block ends.

## Sample data

The AI Engine ships sample datasets, the same as the web app's, generated for each scenario
(rail, airline, airport), so a user without data at hand can try every goal. When the user
picks sample data, ask the goal first if it is not known, then offer the samples that suit it,
as multiple choice, recommended first:

```python
print(aie_log.sample_choices(client, goal=3))  # goal number from SKILL.md's table
```

or `python <this skill's folder>/scripts/aie_log.py samples 3`. Without a goal it lists every
sample; show that list whenever the user asks what samples there are, and let them switch at any
time (`aie_log.set_aside()`, then start on the new sample). Load the pick into the session:

```python
dataset = session.load_sample("emu_traction_motors")  # mapped; its events come linked
aie_log.set_profile(data="sample: emu_traction_motors")
```

Then go on as with the user's own data, starting with the health check. Say in each answer's
lead, and in the report's subtitle, that the data is a made-up sample (name its scenario), so no
one mistakes the findings for their fleet. Take limits and windows the sample's description
gives (`client.samples()`), and still ask at the step as usual. With no samples on the AI Engine
(`sample_choices` says so) or when the user wants their own data, say what to bring:

> I need an export of the sensor readings: a CSV or Excel file with a date-time column, one
> column per sensor, and a column naming each unit. A few months of readings is enough; your
> maintenance system or data team can usually export it. Failure or maintenance dates make
> later steps stronger; bring them too if you have them.

Do not guess signals or units before the data is there.

## Loading data

### Files and DataFrames

```python
dataset = session.upload("pumps.csv", name="fleet")  # .csv, .csv.gz or .parquet
dataset = session.upload(frame, name="fleet")  # a pandas DataFrame (sent as Parquet)
events = session.upload_events("failures.csv", name="failures")
dataset = dataset.link_events(events)
aie_log.save_state(session, fleet=dataset, failures=events)
aie_log.source("failures", upload_events="failures.csv")
aie_log.source("fleet", upload="pumps.csv", mapping=MAPPING, events="failures")
```

`aie_log.source` records how each dataset was made, so `aie-work/rerun.py` can make it again
in a new session; call it for every dataset you create. `mapping` is what you passed to
`set_mapping` (leave it out when the suggested mapping was used as it is). For a DataFrame you
built, save it to a file first and give that path.

- Excel is not accepted: read it with pandas and upload the DataFrame. Reading or reshaping a
  file is preparation, not analysis; still tell the user what you changed (dropped rows,
  renamed columns, merged sheets).
- `csv_options={"delimiter": ";", "decimal": ","}` for unusual CSVs; delimiter and encoding
  are otherwise detected.
- Size limit per upload: `client.me().limits.max_upload_mb`.
- Prefer uploading the raw data and letting ai-engine do the analysis; do not pre-filter,
  resample or fill gaps yourself unless the user asks (and then say so in the report).

### Samples

`client.samples()` lists sample datasets when the deployment ships them;
`session.load_sample(name)` loads one with its mapping. Use them for demos, never in place of
the user's data.

### Databases

```python
policy = session.connections()  # allowed drivers, named connections
connection = session.connect("historian", url="postgresql://reader@db.internal/historian")
print(connection.test())
connection.tables()
connection.preview("hourly_stats", limit=20)
dataset = connection.load(
    "hourly_stats", name="fleet", time_column="ts", start="2025-01-01", end="2025-06-01"
)
```

- Use a read-only account. The password goes in the URL or `password=`; take it from the
  user's environment (`os.environ[...]`) inside the script, never from the chat, never written
  to a file. Credentials are encrypted server-side and destroyed with the session.
- An administrator may have registered named connections: `policy.named` lists them and
  `session.connection("named:<name>")` uses one without credentials.
- `connection.load(query="SELECT ...")` loads the result of a query; `row_limit=` caps rows.
- For `rerun.py`, give the load as code that reads the password from the environment:
  `aie_log.source("fleet", code=LOAD_CODE)`, where `LOAD_CODE` holds the `session.connect`
  and `connection.load` lines with `password=os.environ["HISTORIAN_PASSWORD"]` and assigns
  `data["fleet"]`.

## Column mapping

Analytics need a confirmed mapping: which column is the timestamp, which the equipment id,
which are features (numeric signals), context (text kept for reference), or a cycle counter.

```python
print(dataset.mapping_state, dataset.mapping)  # "confirmed" means ready
if dataset.mapping_state != "confirmed":
    print(dataset.suggest_mapping())  # proposal with confidence and reasons
    check = dataset.validate_mapping(timestamp="ts", equipment_id="asset")
    print(check.ok, check.report, check.issues)
    dataset = dataset.set_mapping(timestamp="ts", equipment_id="asset")
```

Fields of a mapping: `timestamp`, `timestamp_format` (strptime pattern, `"iso8601"`,
`"epoch_s"`, `"epoch_ms"`, or `None` to detect), `timezone`, `equipment_id` (`None` for a
single asset), `features` (`None` = every numeric column with no other role), `cycle`,
`context`, `ignore`, `deduplicate` (`"first"`, `"last"`, `"none"`). Events mappings use
`timestamp`, `timestamp_format`, `timezone`, `equipment_id`, `event_type`, `event_id`.

Confirm the mapping with the user when the suggestion's confidence is low, when several columns
could be the equipment id, or when `report` shows dropped rows (unparsed timestamps,
duplicates). Their meaning matters more than the guess.

## Looking at a dataset

```python
dataset.rows, dataset.features, dataset.equipment_ids, dataset.time_range
dataset.preview(10)  # first rows as a DataFrame
stats = dataset.stats()  # per-column and per-equipment statistics (server-side)
dataset.values("equipment", limit=50)  # distinct values of a column
frame = dataset.series("pump_1", ["vibration"], start="2025-02-01")  # one asset, for plotting
session.datasets()  # everything in the session, derived datasets too
```

Numbers from `stats()` come from ai-engine and can be quoted. Use `to_frame()` / `download()`
only to give the user their data back or to plot it, not to compute your own statistics.
