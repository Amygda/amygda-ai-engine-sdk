# Workflow: is my data good enough?

Module `data_understanding`. Run it first on any new dataset; every other workflow depends on
its answer. In the app the operations are called Data health check (`quality_summary`), Missing
data, Outliers and Feature profiler (`profile`); use those names with the user. Events are
optional: linked events let the fitness table count usable run-ups.

## Steps

```python
quality = session.data_understanding.quality_summary(dataset)
print(
    quality.summary["verdict"], quality.summary["missing_rating"], quality.summary["outlier_rating"]
)
for issue in quality.warnings:
    print(issue)
columns = quality.table("column_summary")  # one row per column
assets = quality.table("equipment_summary")  # one row per equipment
aie_log.record(quality, question="Is the fleet data good enough to analyse?")
```

Then, depending on what the verdict says:

| Finding | Next call | Why |
|---|---|---|
| `missing_rating` acceptable/poor | `session.data_understanding.missing_data(dataset)` | where and when values are missing |
| `outlier_rating` acceptable/poor | `session.data_understanding.outliers(dataset)` | which equipment/sensor misbehaves |
| user wants a feature-by-feature look | `session.data_understanding.profile(dataset)` | counts, distributions, correlations, alerts |

```python
gaps = session.data_understanding.missing_data(dataset, missing_threshold_pct=20.0)
gaps.summary["flagged_pairs"], gaps.summary["worst_column"], gaps.summary["worst_missing_pct"]
gaps.table("missing_by_equipment")

odd = session.data_understanding.outliers(dataset, min_outlier_pct=10.0)
odd.summary["worst_feature"], odd.summary["worst_equipment_id"], odd.summary["worst_outlier_pct"]
odd.table("outliers_by_equipment")

profile = session.data_understanding.profile(dataset)
profile.table("alerts")  # constant columns, skew, highly correlated pairs, duplicates
```

## Decisions

- **Rating thresholds** (`missing_good_below_pct`, `outlier_good_below_pct`, ...) encode what
  "good" means. Keep the defaults unless the user's domain says otherwise (for example, a
  sensor that only reports on change is legitimately sparse), and record why.
- **`features`**: restrict to the signals the user cares about when the dataset has many
  irrelevant columns, so the verdict speaks about what will be analysed.
- **`iqr_k`**: 1.5 is the classic Tukey fence; raise to 3 for "extreme only" when signals have
  heavy tails by nature.
- **`missing_threshold_pct`** in `missing_data` (app label "Missing data: good below"): the
  share at which a feature/equipment pair is flagged; set it to the tolerance of the next
  analysis. `min_outlier_pct` in `outliers` ("Outliers: good below") is the same idea for
  outliers.
- **`availability`** (from `missing_data`) holds the share present per feature, equipment and
  time bucket; slice it by feature to compare equipment, or by equipment to compare features.
- **`outlier_series`** (from `outliers`) covers every analysed feature by default; pass
  `detail_features` to narrow it on a large fleet.
- **`outliers.equipment_ids`**: by default the first equipment when there are more than five;
  pass the equipment list explicitly for a fleet review.
- `profile(engine="ydata", html_report=True)` produces the full HTML profiling report as an artifact
  (`profile.artifact("profile_report.html", "aie-work/profile.html")`) only when the server has
  the `profiling` extra; otherwise the built-in profiler is the default and is enough.

## Reading the outputs

- `verdict` is `good` when the missing-data, outlier, sensor and sampling ratings are all good,
  `poor` when any is poor, otherwise `acceptable`.
- `missing_pct` counts empty cells over all columns (identifiers included);
  `missing_pct_features` over the analysed features only. Quote the one that matches the
  question.
- `outlier_pct` (health check) is judged per equipment after removing slow drift
  (`outlier_basis="fleet"` compares with the pooled fleet instead); `outliers` uses plain
  per-equipment fences. They are close but not identical; say which one you quote.
- A high outlier share on a signal that switches between a few levels (idle/running) is often
  normal operation, not a fault. Say so when the profile or the series suggests it.
- `rows_dropped_unparsed_timestamp` and `duplicates_dropped` show what the mapping removed;
  non-zero values deserve a sentence in the report.

## The status card

On new data the health check is shown, not summarised: print `aie_log.quality_card(quality)`
and pass it to the user as it is. It mirrors the app's health report: the verdict and what
drives it, the four ratings (missing data, outliers, sensors, sampling) with the number behind
each, what the data is ready for, and the features that need a look.

```python
print(aie_log.quality_card(quality))
```

## Charts

None by default; the card carries the answer. When the user asks about quality, or a rating is
poor, add the chart for what went wrong: `missing_by_column` or `availability_heatmap` (from
`missing_data`) for gaps, `outlier_heatmap` (from `outliers`) for outliers, `stuck_sensors` for
stuck or silent sensors, `equipment_overview` for sampling.

## What to tell the user

The card, then one sentence on what it means for the user's goal, in the language of their
profile (for example "Good enough for the state map; vibration is left out because it is 40 %
empty."), then the closing question with the goal's next step. If the verdict is `poor`, or the
goal's next analysis is "Not yet", stop and ask: fix the data, narrow `features`, or go on with
care. When the user asked about quality itself, follow the answer format in `../../SKILL.md`
below the card: the bullets say what to exclude or fix.

## Before choosing a module

`quality_summary` also returns `stuck_sensors` (flatlined, stuck or not-reporting sensors per
equipment), sampling regularity per equipment in `equipment_summary`, a `fitness` table (ready /
caution / blocked with reasons, per downstream module) and `recommended_features` in the summary.
Use the fitness rows to pick the next step and the recommended features as the starting set.
