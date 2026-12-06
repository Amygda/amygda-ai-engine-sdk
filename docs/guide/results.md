# Read the results

Every analysis returns a [`Result`](../reference/runs.md):

```python
result.summary          # headline numbers, as a dict
result.warnings         # what to keep in mind when reading them
result.table_names      # the tables it produced
result.table("changes") # one table as a pandas DataFrame
result.plot("ewma_series", equipment_id="car_1_1").show()   # a chart (needs [plot])
```

**Read the warnings before trusting the numbers.** They say, for example, when there was too
little data for a reliable answer, or when a setting was adjusted to fit your data.

Each analysis lists its summary values, tables and charts on its [module page](../modules/index.md)
under "What the result holds".

## Charts

`result.charts` lists the charts. `result.plot(chart_id)` returns a Plotly figure; pass a facet
such as `equipment_id=` to draw it for one piece of equipment. Install the SDK with `[plot]`
to use it.

## Keep or share a result

```python
result.to_dict()               # everything, as plain Python data
result.artifact("report.html", "report.html")   # save a file the analysis produced
print(result.reproduce())      # code that re-runs this analysis
```

`result.provenance` records the data, settings, seed and engine version that produced it.
