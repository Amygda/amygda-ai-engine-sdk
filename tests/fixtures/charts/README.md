# Chart-renderer fixtures

Test cases for the chart renderer, `amygda_ai_engine_sdk.plotting.render`
(`tests/test_plotting.py::test_shared_chart_fixtures`). The web app's renderer is tested against
the same files, so a chart looks the same in both. Every renderer must produce, for every
file, exactly the trace list in `expected_traces`.
Neither renderer's tests edit these files.

## File shape

```json
{
  "description": "what the case exercises",
  "chart": { "...ChartSpec, defaults omitted..." },
  "tables": { "<name>": { "...table JSON, all rows..." } },
  "facets": { "<facet field>": "<value to show>" },
  "expected_traces": [ { "type": "scatter", "name": "Signal", "mode": "lines", "n_points": 12 } ]
}
```

`n_points` is the length of the trace's category/position axis (x, or y for horizontal bars),
the number of cells for `heatmap`, the number of rows for `table`, and the number of points
per dimension for `splom`. Shapes (`hline`, `vline`, spans, circles, the dendrogram cutoff)
are layout shapes, not traces, so they do not appear in `expected_traces`.

## Cases (one per chart kind plus the §1.8.5 example)

| File | Kind | Exercises |
|---|---|---|
| `line_ewma_series.json` | line | the §1.8.5 example: two facet levels, a null gap, table-driven spans and lines |
| `line_rul_forecast.json` | line | band (`fill="tonexty"`), dashed series, `y2` axis, literal `hline` |
| `scatter_embedding.json` | scatter | categorical colour on integer labels with `category_colors`/`category_labels`, circle annotations |
| `scatter_splom.json` | scatter (`splom`) | scatter matrix, one trace per colour category |
| `scatter3d_embedding.json` | scatter3d | continuous colour (one trace) |
| `bar_feature_importance.json` | bar | horizontal bars, `vline` on the value axis |
| `bar_availability_stacked.json` | bar | `y.field` + categorical `color`, `barmode="stack"`, grid facet |
| `box_state_profile.json` | box | precomputed statistics, `color_by`, outliers table |
| `heatmap_correlation.json` | heatmap | long table pivot, diverging scale on [-1, 1], cell text |
| `dendrogram_features.json` | dendrogram | one line per link, leaf ticks, dashed cutoff |
| `histogram_scores.json` | histogram | precomputed bins, `group_by`, overlay, `vline` |
| `confusion_matrix_alerts.json` | confusion_matrix | label order, row normalisation |
| `table_changes.json` | table | `table_view` columns, formats, sort, badge |

## Renderer conventions these fixtures pin down

Where the chart rules leave a detail open, the fixtures fix the SDK renderer's choice so the web
renderer can match it:

- Categories (colour groups, `split_by`, `group_by`, `color_by`) appear in table order, after
  filters and facets; the trace name is the category label (`category_labels` applied).
- A named table-driven annotation adds one legend-only trace (one `null` point) only when at
  least one of its rows survives the annotation's filter and the facets. Literal annotations
  never add a legend entry.
- A band is two traces with the band's name (lower, then upper with `fill="tonexty"`); only the
  upper one shows in the legend.
- A single uncoloured or continuously coloured scatter/scatter3d/splom trace is named after
  the chart title. Heatmap, confusion-matrix and dendrogram traces have no name; a `table`
  trace is named after its table.
- Grid facets draw every panel's traces in facet-value order.

## Where they come from

The data is synthetic and seeded. The files are generated and checked against the API's chart
validation by Amygda and copied here unchanged; edit them only by regenerating them there.
