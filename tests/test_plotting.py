"""ChartSpec → plotly for every chart kind, facets, annotations and the palette."""

from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("plotly")

from amygda_ai_engine_sdk import ChartSpec
from amygda_ai_engine_sdk._util import frame_from_table_json
from amygda_ai_engine_sdk.models import ChartKind
from amygda_ai_engine_sdk.plotting import (
    PALETTE,
    SCALES,
    SERIES_COLORS,
    color,
    render,
    series_color,
    trace_summary,
)

SHARED_FIXTURES = sorted((Path(__file__).parent / "fixtures" / "charts").glob("*.json"))


def _times(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2024-06-01", periods=n, freq="D")


@pytest.fixture
def ewma_tables() -> dict[str, pd.DataFrame]:
    rows = []
    for feature in ("engine_speed", "fuel"):
        for equipment in ("car_1_1", "car_1_2"):
            for index, stamp in enumerate(_times(5)):
                rows.append({"feature": feature, "equipment_id": equipment, "timestamp": stamp,
                             "value": float(index), "ewma_mean": index / 2})  # fmt: skip
    changes = pd.DataFrame(
        {
            "feature": ["engine_speed", "engine_speed", "fuel"],
            "equipment_id": ["car_1_1", "car_1_1", "car_1_2"],
            "start_time": pd.to_datetime(["2024-06-02", "2024-06-04", "2024-06-03"]),
            "end_time": pd.to_datetime(["2024-06-03", "2024-06-05", "2024-06-04"]),
            "direction": ["positive", "negative", "positive"],
        }
    )
    events = pd.DataFrame(
        {
            "equipment_id": ["car_1_1", "car_1_2"],
            "timestamp": pd.to_datetime(["2024-06-05", "2024-06-01"]),
        }
    )
    return {"series": pd.DataFrame(rows), "changes": changes, "events": events}


@pytest.fixture
def ewma_chart(helpers) -> ChartSpec:
    return ChartSpec.model_validate(helpers.load("chart_ewma_series"))


# ----------------------------------------------------------------------- palette


def test_palette_matches_the_contract():
    assert (
        PALETTE["ink"] == "#041133"
        and PALETTE["accent"] == "#165FFB"
        and PALETTE["danger"] == "#EC0016"
    )
    assert SERIES_COLORS == ["#165FFB", "#FFAA2E", "#2FB58A", "#9D2EC5", "#EC0016", "#47DBCD",
                             "#041133", "#F77F00", "#661D98", "#8891A3"]  # fmt: skip
    assert SCALES["diverging"] == ["#EC0016", "#FFFFFF", "#165FFB"]
    assert (
        series_color(0) == "#165FFB"
        and series_color(10) == "#165FFB"
        and series_color(11) == "#FFAA2E"
    )
    assert color("success") == "#2FB58A" and color("#123456") == "#123456"
    with pytest.raises(ValueError, match="Unknown colour token"):
        color("chartreuse")


# -------------------------------------------------------------------------- line


def test_line_contract_example(ewma_chart, ewma_tables):
    figure = render(ewma_chart, ewma_tables)
    # Defaults: first facet values (engine_speed, car_1_1).
    assert trace_summary(figure) == [
        {"type": "scatter", "name": "Signal", "mode": "lines", "n_points": 5},
        {"type": "scatter", "name": "Smoothed trend", "mode": "lines", "n_points": 5},
        {"type": "scatter", "name": "Positive change", "mode": "lines", "n_points": 1},
        {"type": "scatter", "name": "Negative change", "mode": "lines", "n_points": 1},
        {"type": "scatter", "name": "Event", "mode": "lines", "n_points": 1},
    ]
    assert (
        figure.data[0].line.color == PALETTE["series_4"]
        and figure.data[1].line.color == PALETTE["accent"]
    )
    shapes = figure.layout.shapes
    spans = [shape for shape in shapes if shape.type == "rect"]
    lines = [shape for shape in shapes if shape.type == "line"]
    assert len(spans) == 2 and len(lines) == 3  # 2 changes of this car + 1 event
    assert {span.fillcolor for span in spans} == {PALETTE["success"], PALETTE["danger"]}
    assert all(span.layer == "below" and span.opacity == 0.15 for span in spans)
    assert all(line.layer == "above" and line.line.width == 3 for line in lines)
    assert spans[0].x0 == "2024-06-02T00:00:00" and spans[0].yref == "y domain"
    layout = figure.layout
    assert layout.hovermode == "x unified"
    assert layout.xaxis.type == "date" and layout.xaxis.title.text == "Timestamp"
    assert layout.yaxis.title.text == "Value"
    assert (
        layout.title.text
        == "Change detection<br><sup>feature = engine_speed, equipment_id = car_1_1</sup>"
    )
    assert layout.font.family.startswith("Inter") and layout.font.size == 13
    assert layout.title.font.family.startswith("Manrope") and layout.title.font.size == 16
    assert (layout.margin.l, layout.margin.r, layout.margin.t, layout.margin.b) == (60, 24, 56, 48)
    assert layout.xaxis.gridcolor == "#ECEDF3" and layout.plot_bgcolor == "#FFFFFF"
    assert layout.legend.orientation == "h" and layout.height == 420


def test_facet_selection_filters_every_table_that_has_the_column(ewma_chart, ewma_tables):
    figure = render(ewma_chart, ewma_tables, feature="fuel", equipment_id="car_1_2")
    names = [trace.name for trace in figure.data]
    assert names == [
        "Signal",
        "Smoothed trend",
        "Positive change",
        "Event",
    ]  # no negative change here
    # events has no "feature" column: filtered by equipment only.
    event_lines = [
        shape
        for shape in figure.layout.shapes
        if shape.type == "line" and shape.line.color == PALETTE["warning"]
    ]
    assert [shape.x0 for shape in event_lines] == ["2024-06-01T00:00:00"]
    with pytest.raises(ValueError, match="no facet 'site'"):
        render(ewma_chart, ewma_tables, site="x")
    with pytest.raises(ValueError, match=r"no value 'car_9'. Values: car_1_1, car_1_2"):
        render(ewma_chart, ewma_tables, equipment_id="car_9")


def test_missing_tables(ewma_chart, ewma_tables):
    without_events = {name: frame for name, frame in ewma_tables.items() if name != "events"}
    assert "Event" not in [trace.name for trace in render(ewma_chart, without_events).data]
    with pytest.raises(KeyError, match="needs the table 'series'"):
        render(ewma_chart, {"changes": ewma_tables["changes"]})


def test_render_accepts_a_dict_and_is_deterministic(helpers, ewma_tables):
    spec = helpers.load("chart_ewma_series")
    assert render(spec, ewma_tables).to_json() == render(spec, ewma_tables).to_json()


def test_line_bands_split_dash_y2_and_nulls():
    frame = pd.DataFrame(
        {
            "t": list(_times(4)) * 2,
            "unit": ["a"] * 4 + ["b"] * 4,
            "value": [1.0, np.nan, 3.0, 4.0, 2.0, 3.0, 4.0, 5.0],
            "low": [0.0] * 8,
            "high": [5.0] * 8,
            "load": [10.0] * 8,
        }
    )
    frame.loc[3, "t"] = pd.NaT
    chart = {
        "id": "c", "kind": "line", "title": "Bands", "table": "main",
        "x": {"field": "t", "type": "time"}, "y": {"title": "Value", "range": [0, None]},
        "y2": {"title": "Load", "reversed": True},
        "bands": [{"lower": "low", "upper": "high", "name": "Expected", "filter": [{"field": "unit", "value": "a"}]}],
        "series": [
            {"y": "value", "split_by": "unit"},
            {"y": "load", "name": "Load", "axis": "y2", "dash": "dot", "mode": "markers",
             "filter": [{"field": "unit", "op": "ne", "value": "a"}], "visible": "legendonly"},
        ],
        "legend": "right",
    }  # fmt: skip
    figure = render(chart, {"main": frame})
    summary = trace_summary(figure)
    assert [(item["name"], item["mode"], item["n_points"]) for item in summary] == [
        ("Expected", "lines", 3),  # lower bound (null x dropped)
        ("Expected", "lines", 3),  # upper bound, filled to the lower one
        ("value a", "lines", 3),  # null y kept: it breaks the line
        ("value b", "lines", 4),
        ("Load", "markers", 4),
    ]
    lower, upper, first, second, load = figure.data
    assert (
        upper.fill == "tonexty"
        and upper.fillcolor == "rgba(22,95,251,0.2)"
        and lower.showlegend is False
    )
    assert np.isnan(first.y[1])
    assert first.line.color == series_color(0) and second.line.color == series_color(1)
    assert (
        load.yaxis == "y2" and load.visible == "legendonly" and load.marker.color == series_color(1)
    )
    assert (
        figure.layout.yaxis2.title.text == "Load" and figure.layout.yaxis2.autorange == "reversed"
    )
    assert list(figure.layout.yaxis.range) == [0, None]
    assert figure.layout.legend.orientation == "v"


def test_large_traces_use_webgl():
    n = 5001
    frame = pd.DataFrame({"t": np.arange(n), "v": np.arange(n, dtype=float)})
    chart = {
        "id": "c",
        "kind": "line",
        "title": "Big",
        "table": "main",
        "x": {"field": "t"},
        "series": [{"y": "v"}],
    }
    assert trace_summary(render(chart, {"main": frame}))[0]["type"] == "scattergl"
    assert trace_summary(render(chart, {"main": frame.iloc[:5000]}))[0]["type"] == "scatter"


def test_grid_facet_small_multiples():
    frame = pd.DataFrame(
        {"unit": ["a", "a", "b", "b", "c", "c"], "t": [1, 2] * 3, "v": [1.0, 2.0] * 3}
    )
    chart = {"id": "c", "kind": "line", "title": "Grid", "table": "main", "height": 200,
             "facet": [{"field": "unit", "mode": "grid", "columns": 2}],
             "x": {"field": "t"}, "series": [{"y": "v", "name": "V"}],
             "annotations": [{"type": "hline", "y": 1.5, "color": "danger", "dash": "dash", "label": "Limit"}]}  # fmt: skip
    figure = render(chart, {"main": frame})
    assert len(figure.data) == 3
    assert [trace.showlegend for trace in figure.data] == [True, False, False]  # one legend entry
    assert {trace.xaxis for trace in figure.data} == {"x", "x2", "x3"}
    assert figure.layout.height == 400  # two rows of 200 px
    titles = [note.text for note in figure.layout.annotations]
    assert titles[:3] == ["a", "b", "c"] and titles.count("Limit") == 3
    assert len(figure.layout.shapes) == 3 and {shape.yref for shape in figure.layout.shapes} == {
        "y",
        "y2",
        "y3",
    }
    single = render(chart, {"main": frame}, unit="b")  # a value turns the grid into one panel
    assert len(single.data) == 1 and single.layout.height == 200


# ----------------------------------------------------------------------- scatter


@pytest.fixture
def embedding() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "umap_1": [0.0, 1.0, 2.0, 3.0, np.nan, 5.0],
            "umap_2": [0.0, 1.0, 0.5, 2.0, 1.0, 3.0],
            "umap_3": [1.0, 1.0, 2.0, 2.0, 3.0, 3.0],
            "cluster": [0, 0, 1, -1, 1, 1],
            "score": [0.1, 0.5, 0.9, 0.2, 0.3, 1.0],
            "equipment_id": ["a", "a", "b", "b", "c", "c"],
        }
    )


def test_scatter_categorical_colour(embedding):
    centres = pd.DataFrame({"x": [0.5], "y": [0.5], "r": [1.0], "label": ["State 0"]})
    chart = {
        "id": "c", "kind": "scatter", "title": "Embedding", "table": "points", "equal_axes": True,
        "x": {"field": "umap_1"}, "y": {"field": "umap_2"}, "size": "score", "hover": ["equipment_id", "score"],
        "color": {"field": "cluster", "category_colors": {"-1": "neutral"}, "category_labels": {"-1": "Noise"}},
        "annotations": [
            {"type": "circle", "table": "centres", "x_field": "x", "y_field": "y", "r_field": "r", "text_field": "label"},
            {"type": "text", "x": 3, "y": 3, "text": "note"},
        ],
    }  # fmt: skip
    figure = render(chart, {"points": embedding, "centres": centres})
    assert trace_summary(figure) == [
        {"type": "scatter", "name": "0", "mode": "markers", "n_points": 2},
        {
            "type": "scatter",
            "name": "1",
            "mode": "markers",
            "n_points": 2,
        },  # the null-x point is dropped
        {"type": "scatter", "name": "Noise", "mode": "markers", "n_points": 1},
    ]
    zero, one, noise = figure.data
    assert zero.marker.color == series_color(0) and one.marker.color == series_color(1)
    assert noise.marker.color == PALETTE["neutral"]
    assert min(zero.marker.size) == 6 and max(one.marker.size) == 20  # sized over the whole panel
    assert zero.customdata.tolist() == [["a", 0.1], ["a", 0.5]]
    assert "equipment_id: %{customdata[0]}" in zero.hovertemplate
    assert figure.layout.hovermode == "closest" and figure.layout.yaxis.scaleanchor == "x"
    circle = figure.layout.shapes[0]
    assert circle.type == "circle" and (circle.x0, circle.x1, circle.y0, circle.y1) == (
        -0.5,
        1.5,
        -0.5,
        1.5,
    )
    assert [note.text for note in figure.layout.annotations] == ["State 0", "note"]


def test_scatter_continuous_colour(embedding):
    chart = {"id": "c", "kind": "scatter", "title": "Score", "table": "points", "x": {"field": "umap_1"},
             "y": {"field": "umap_2"}, "color": {"field": "score", "type": "continuous", "scale": "diverging",
                                                 "range": [0, 1], "title": "Score"}}  # fmt: skip
    figure = render(chart, {"points": embedding})
    assert len(figure.data) == 1
    marker = figure.data[0].marker
    assert list(marker.color) == [0.1, 0.5, 0.9, 0.2, 1.0]
    assert [stop[1] for stop in marker.colorscale] == SCALES["diverging"]
    assert (marker.cmin, marker.cmax, marker.colorbar.title.text) == (0, 1, "Score")
    assert figure.layout.showlegend is False


def test_scatter_splom(embedding):
    chart = {"id": "c", "kind": "scatter", "title": "Pairs", "table": "points",
             "splom": ["umap_1", "umap_2", "umap_3"], "color": {"field": "cluster"}}  # fmt: skip
    figure = render(chart, {"points": embedding})
    assert [item["type"] for item in trace_summary(figure)] == ["splom"] * 3
    assert trace_summary(figure)[0] == {"type": "splom", "name": "0", "mode": None, "n_points": 2}
    assert figure.data[0].diagonal.visible is False
    assert [dimension.label for dimension in figure.data[0].dimensions] == [
        "umap_1",
        "umap_2",
        "umap_3",
    ]


def test_scatter3d(embedding):
    chart = {"id": "c", "kind": "scatter3d", "title": "3D", "table": "points", "hover": ["equipment_id"],
             "x": {"field": "umap_1", "title": "U1"}, "y": {"field": "umap_2"}, "z": {"field": "umap_3"},
             "color": {"field": "cluster", "category_labels": {"-1": "Noise"}}}  # fmt: skip
    figure = render(chart, {"points": embedding})
    assert trace_summary(figure) == [
        {"type": "scatter3d", "name": "0", "mode": "markers", "n_points": 2},
        {"type": "scatter3d", "name": "1", "mode": "markers", "n_points": 2},
        {"type": "scatter3d", "name": "Noise", "mode": "markers", "n_points": 1},
    ]
    assert (
        figure.layout.scene.xaxis.title.text == "U1"
        and figure.layout.scene.zaxis.title.text == "umap_3"
    )
    with pytest.raises(ValueError, match=r"z.field"):
        render({**chart, "z": None}, {"points": embedding})


# --------------------------------------------------------------------------- bar


def test_bar_series_horizontal_with_threshold():
    frame = pd.DataFrame(
        {"feature": ["a", "b", "c"], "importance": [0.5, 0.3, 0.2], "baseline": [0.1, 0.1, 0.1]}
    )
    chart = {"id": "c", "kind": "bar", "title": "Importance", "table": "main", "orientation": "h", "barmode": "stack",
             "x": {"field": "feature", "title": "Feature", "reversed": True}, "y": {"title": "Importance"},
             "series": [{"y": "importance", "name": "Importance", "color": "accent"}, {"y": "baseline", "name": "Baseline"}],
             "annotations": [{"type": "vline", "x": 0.25, "color": "danger", "label": "Threshold"}]}  # fmt: skip
    figure = render(chart, {"main": frame})
    assert trace_summary(figure) == [
        {"type": "bar", "name": "Importance", "mode": None, "n_points": 3},
        {"type": "bar", "name": "Baseline", "mode": None, "n_points": 3},
    ]
    first = figure.data[0]
    assert (
        first.orientation == "h"
        and list(first.y) == ["a", "b", "c"]
        and list(first.x) == [0.5, 0.3, 0.2]
    )
    assert first.marker.color == PALETTE["accent"] and figure.data[1].marker.color == series_color(
        1
    )
    assert figure.layout.barmode == "stack"
    # Screen orientation: the category axis is vertical, the value axis horizontal.
    assert (
        figure.layout.yaxis.title.text == "Feature" and figure.layout.yaxis.autorange == "reversed"
    )
    assert figure.layout.xaxis.title.text == "Importance"
    line = figure.layout.shapes[0]
    assert (line.x0, line.x1, line.yref) == (0.25, 0.25, "y domain")
    assert figure.layout.annotations[0].text == "Threshold"


def test_bar_value_field_with_colour():
    frame = pd.DataFrame(
        {"feature": ["a", "b", "c"], "score": [1.0, 2.0, 3.0], "group": ["x", "y", "x"]}
    )
    base = {
        "id": "c",
        "kind": "bar",
        "title": "Scores",
        "table": "main",
        "x": {"field": "feature"},
        "y": {"field": "score"},
    }
    grouped = render({**base, "color": {"field": "group"}}, {"main": frame})
    assert [(item["name"], item["n_points"]) for item in trace_summary(grouped)] == [
        ("x", 2),
        ("y", 1),
    ]
    continuous = render(
        {**base, "color": {"field": "score", "type": "continuous"}}, {"main": frame}
    )
    assert len(continuous.data) == 1 and list(continuous.data[0].marker.color) == [1.0, 2.0, 3.0]
    plain = render(base, {"main": frame})
    assert plain.data[0].marker.color == PALETTE["accent"] and plain.layout.showlegend is False
    with pytest.raises(ValueError, match=r"needs series, or y.field"):
        render({**base, "y": None}, {"main": frame})


# ------------------------------------------------------------- box, heatmap, etc.


def test_box_precomputed_statistics():
    stats = pd.DataFrame(
        {
            "feature": ["a", "b", "a", "b"],
            "cluster": [0, 0, 1, 1],
            "q1": [1.0, 2.0, 1.5, 2.5],
            "median": [2.0, 3.0, 2.5, 3.5],
            "q3": [3.0, 4.0, 3.5, 4.5],
            "lower_whisker": [0.0, 1.0, 0.5, 1.5],
            "upper_whisker": [4.0, 5.0, 4.5, 5.5],
            "mean": [2.1, 3.1, 2.6, 3.6],
        }
    )
    outliers = pd.DataFrame({"feature": ["a", "b", "b"], "value": [9.0, -3.0, 11.0]})
    chart = {"id": "c", "kind": "box", "title": "Distributions", "table": "stats", "y": {"title": "Value"},
             "box": {"group": "feature", "mean": "mean", "outliers_table": "outliers", "color_by": "cluster"}}  # fmt: skip
    figure = render(chart, {"stats": stats, "outliers": outliers})
    assert trace_summary(figure) == [
        {"type": "box", "name": "0", "mode": None, "n_points": 2},
        {"type": "box", "name": "1", "mode": None, "n_points": 2},
        {"type": "scatter", "name": "Outliers", "mode": "markers", "n_points": 3},
    ]
    box = figure.data[0]
    assert (
        list(box.q1) == [1.0, 2.0] and list(box.median) == [2.0, 3.0] and list(box.q3) == [3.0, 4.0]
    )
    assert (
        list(box.lowerfence) == [0.0, 1.0]
        and list(box.upperfence) == [4.0, 5.0]
        and list(box.mean) == [2.1, 3.1]
    )
    assert list(box.x) == ["a", "b"] and figure.layout.yaxis.title.text == "Value"
    single = render(
        {**chart, "orientation": "h", "box": {"group": "feature"}}, {"stats": stats.iloc[:2]}
    )
    assert (
        len(single.data) == 1
        and list(single.data[0].y) == ["a", "b"]
        and single.data[0].orientation == "h"
    )


def test_heatmap_pivots_orders_and_annotates():
    cells = pd.DataFrame(
        {
            "feature_x": ["b", "a", "b", "a"],
            "feature_y": ["b", "b", "a", "a"],
            "correlation": [1.0, -0.25, -0.25, 1.0],
        }
    ).iloc[:3]  # one cell is missing
    chart = {"id": "c", "kind": "heatmap", "title": "Correlation", "table": "cells",
             "heatmap": {"x": "feature_x", "y": "feature_y", "z": "correlation", "scale": "diverging",
                         "z_range": [-1, 1], "annotate": True, "x_order": "sorted"}}  # fmt: skip
    figure = render(chart, {"cells": cells})
    heat = figure.data[0]
    assert trace_summary(figure) == [{"type": "heatmap", "name": None, "mode": None, "n_points": 4}]
    assert list(heat.x) == ["a", "b"] and list(heat.y) == ["b", "a"]  # x sorted, y in table order
    assert list(heat.z[0]) == [-0.25, 1.0] and heat.z[1][1] == -0.25 and np.isnan(heat.z[1][0])
    assert [list(row) for row in heat.text] == [["-0.25", "1.00"], ["", "-0.25"]]
    assert (heat.zmin, heat.zmax) == (-1, 1)
    assert [stop[1] for stop in heat.colorscale] == SCALES["diverging"]
    assert figure.layout.xaxis.type == "category"
    too_many = render(
        {**chart, "heatmap": {**chart["heatmap"], "max_annotated_cells": 3}}, {"cells": cells}
    )
    assert too_many.data[0].text is None
    centred = render(
        {
            **chart,
            "heatmap": {
                "x": "feature_x",
                "y": "feature_y",
                "z": "correlation",
                "scale": "diverging",
            },
        },
        {"cells": cells},
    )
    assert centred.data[0].zmid == 0


def test_heatmap_with_time_axis_and_facet():
    frame = pd.DataFrame(
        {
            "feature": ["f1"] * 4 + ["f2"] * 4,
            "day": list(_times(2)) * 4,
            "equipment_id": ["a", "a", "b", "b"] * 2,
            "availability_pct": [100.0, 50.0, 0.0, 75.0, 10.0, 20.0, 30.0, 40.0],
        }
    )
    chart = {"id": "c", "kind": "heatmap", "title": "Availability", "table": "cells",
             "facet": [{"field": "feature", "mode": "tabs", "default": "f2"}], "x": {"type": "time"},
             "heatmap": {"x": "day", "y": "equipment_id", "z": "availability_pct", "scale": "availability", "z_range": [0, 100]}}  # fmt: skip
    figure = render(chart, {"cells": frame})
    assert [list(row) for row in figure.data[0].z] == [
        [10.0, 20.0],
        [30.0, 40.0],
    ]  # the facet default f2
    assert figure.layout.xaxis.type == "date" and figure.layout.yaxis.type == "category"
    first = render(chart, {"cells": frame}, feature="f1").data[0].z
    assert [list(row) for row in first] == [[100.0, 50.0], [0.0, 75.0]]


def test_confusion_matrix():
    frame = pd.DataFrame(
        {
            "actual": ["failure", "failure", "normal"],
            "predicted": ["failure", "normal", "normal"],
            "count": [8, 2, 30],
        }
    )
    chart = {"id": "c", "kind": "confusion_matrix", "title": "Alerts vs events", "table": "matrix",
             "matrix": {"actual_labels": ["failure", "normal"]}}  # fmt: skip
    figure = render(chart, {"matrix": frame})
    heat = figure.data[0]
    assert trace_summary(figure) == [{"type": "heatmap", "name": None, "mode": None, "n_points": 4}]
    assert list(heat.x) == ["failure", "normal"] and list(heat.y) == ["failure", "normal"]
    assert list(heat.z[0]) == [8.0, 2.0] and np.isnan(heat.z[1][0]) and heat.z[1][1] == 30.0
    assert [list(row) for row in heat.text] == [
        ["8", "2"],
        ["", "30"],
    ]  # the missing cell is left blank
    assert [stop[1] for stop in heat.colorscale] == SCALES["sequential"]
    assert (
        figure.layout.yaxis.autorange == "reversed"
        and figure.layout.xaxis.title.text == "Predicted"
    )
    normalised = render(
        {**chart, "matrix": {"actual_labels": ["failure", "normal"], "normalise": "row"}},
        {"matrix": frame},
    )
    assert list(normalised.data[0].text[0]) == ["0.80", "0.20"]


def test_dendrogram():
    segments = pd.DataFrame(
        {
            "link_id": [1, 1, 1, 1, 0, 0, 0, 0],
            "point_order": [0, 1, 2, 3, 3, 2, 1, 0],
            "position": [10.0, 10.0, 25.0, 25.0, 20.0, 20.0, 30.0, 30.0][::1],
            "distance": [0.0, 2.0, 2.0, 1.0, 0.0, 1.0, 1.0, 0.0],
            "group": [0, 0, 0, 0, 2, 2, 2, 2],
        }
    )
    leaves = pd.DataFrame(
        {"position": [10.0, 20.0, 30.0], "label": ["speed", "fuel", "load"], "group": [1, 2, 2]}
    )
    chart = {"id": "c", "kind": "dendrogram", "title": "Feature groups",
             "dendrogram": {"segments_table": "segments", "leaves_table": "leaves", "cutoff": 1.5, "cutoff_label": "Cut"}}  # fmt: skip
    figure = render(chart, {"segments": segments, "leaves": leaves})
    assert trace_summary(figure) == [
        {"type": "scatter", "name": None, "mode": "lines", "n_points": 4},
        {"type": "scatter", "name": None, "mode": "lines", "n_points": 4},
    ]
    link0, link1 = figure.data
    assert list(link0.y) == [
        30.0,
        30.0,
        20.0,
        20.0,
    ]  # ordered by point_order; distance on x ("right")
    assert list(link0.x) == [0.0, 1.0, 1.0, 0.0]
    assert link0.line.color == series_color(1) and link1.line.color == PALETTE["muted"]
    assert list(figure.layout.yaxis.tickvals) == [10.0, 20.0, 30.0]
    assert list(figure.layout.yaxis.ticktext) == ["speed", "fuel", "load"]
    cutoff = figure.layout.shapes[0]
    assert (cutoff.x0, cutoff.x1, cutoff.line.dash, cutoff.line.color) == (
        1.5,
        1.5,
        "dash",
        PALETTE["danger"],
    )
    assert figure.layout.annotations[0].text == "Cut" and figure.layout.showlegend is False
    top = render(
        {**chart, "dendrogram": {**chart["dendrogram"], "orientation": "bottom"}},
        {"segments": segments, "leaves": leaves},
    )
    assert (
        list(top.data[0].x) == [30.0, 30.0, 20.0, 20.0] and top.layout.yaxis.autorange == "reversed"
    )
    assert top.layout.shapes[0].y0 == 1.5 and list(top.layout.xaxis.ticktext) == [
        "speed",
        "fuel",
        "load",
    ]
    with pytest.raises(KeyError, match="needs the tables"):
        render(chart, {"segments": segments})


def test_histogram():
    bins = pd.DataFrame(
        {
            "bin_left": [0.0, 1.0, 2.0, 0.0, 1.0],
            "bin_right": [1.0, 2.0, 4.0, 1.0, 2.0],
            "count": [5, 9, 2, 1, 4],
            "cluster": ["a", "a", "a", "b", "b"],
        }
    )
    chart = {"id": "c", "kind": "histogram", "title": "Distribution", "table": "bins", "histogram": {},
             "annotations": [{"type": "vspan", "x0": 1, "x1": 2, "color": "neutral", "opacity": 0.3}]}  # fmt: skip
    plain = render(chart, {"bins": bins.iloc[:3]})
    assert trace_summary(plain) == [
        {"type": "bar", "name": "Distribution", "mode": None, "n_points": 3}
    ]
    bar = plain.data[0]
    assert (
        list(bar.x) == [0.5, 1.5, 3.0]
        and list(bar.width) == [1.0, 1.0, 2.0]
        and list(bar.y) == [5, 9, 2]
    )
    assert plain.layout.bargap == 0 and plain.layout.shapes[0].type == "rect"
    grouped = render({**chart, "histogram": {"group_by": "cluster"}}, {"bins": bins})
    assert [(item["name"], item["n_points"]) for item in trace_summary(grouped)] == [
        ("a", 3),
        ("b", 2),
    ]
    assert grouped.layout.barmode == "overlay"


def test_table_view():
    frame = pd.DataFrame(
        {
            "equipment_id": ["a", "b", "c"],
            "rul_days": [12.3456, np.nan, 3.0],
            "status": ["ok", "insufficient_data", "ok"],
            "at": pd.to_datetime(["2024-06-01 10:00", "2024-06-02", None], format="mixed"),
            "took": [59.6, 3725.0, 90061.0],
        }
    )
    chart = {"id": "c", "kind": "table", "title": "Forecasts", "table": "forecasts",
             "table_view": {"sort_by": "rul_days", "badge_field": "status", "badge_colors": {"ok": "success"},
                            "columns": [{"field": "equipment_id", "title": "Equipment"},
                                        {"field": "rul_days", "title": "RUL (days)", "format": ".1f"},
                                        {"field": "status"}, {"field": "at", "format": "date"},
                                        {"field": "took", "format": "duration_seconds"}]}}  # fmt: skip
    figure = render(chart, {"forecasts": frame})
    assert trace_summary(figure) == [
        {"type": "table", "name": "forecasts", "mode": None, "n_points": 3}
    ]
    table = figure.data[0]
    assert list(table.header.values) == [
        "<b>Equipment</b>",
        "<b>RUL (days)</b>",
        "<b>status</b>",
        "<b>at</b>",
        "<b>took</b>",
    ]
    assert list(table.cells.values[0]) == ["c", "a", "b"]  # sorted by rul_days, nulls last
    assert list(table.cells.values[1]) == ["3.0", "12.3", ""]
    assert list(table.cells.values[3]) == ["", "2024-06-01", "2024-06-02"]
    assert list(table.cells.values[4]) == ["1d 01:01:01", "00:01:00", "01:02:05"]
    assert list(table.cells.fill.color[2]) == [
        "rgba(47,181,138,0.25)",
        "rgba(47,181,138,0.25)",
        "#FFFFFF",
    ]
    assert list(table.cells.align) == ["left", "right", "left", "left", "right"]
    everything = render(
        {"id": "c", "kind": "table", "title": "All", "table": "forecasts"}, {"forecasts": frame}
    )
    assert len(everything.data[0].cells.values) == 5


# ------------------------------------------------------------------- annotations


def test_annotation_kinds_and_legend_rule():
    frame = pd.DataFrame({"t": [1, 2, 3], "v": [1.0, 2.0, 3.0]})
    limits = pd.DataFrame(
        {
            "level": [1.5, 2.5, np.nan],
            "kind": ["a", "a", "b"],
            "lo": [0.0, 1.0, 2.0],
            "hi": [0.5, 1.5, 2.5],
        }
    )
    chart = {
        "id": "c", "kind": "line", "title": "Annotated", "table": "main", "x": {"field": "t"},
        "series": [{"y": "v", "name": f"S{index}"} for index in range(5)],
        "annotations": [
            {"type": "hline", "table": "limits", "y_field": "level", "name": "Limit", "color": "danger"},
            {"type": "hspan", "table": "limits", "x0_field": "lo", "x1_field": "hi", "y0": 0, "y1": 1, "name": "Window", "color": "neutral", "opacity": 0.4},
            {"type": "hline", "y": 2.0, "name": "Literal lines get no legend entry"},
            {"type": "vline", "table": "limits", "x_field": "lo", "filter": [{"field": "kind", "value": "zzz"}], "name": "Nothing drawn"},
            {"type": "vline", "table": "absent", "x_field": "lo", "name": "Table missing"},
        ],
    }  # fmt: skip
    figure = render(chart, {"main": frame, "limits": limits})
    names = [trace.name for trace in figure.data]
    assert names == ["S0", "S1", "S2", "S3", "S4", "Limit", "Window"]
    assert figure.data[5].mode == "lines" and figure.data[6].mode == "markers"
    kinds = [shape.type for shape in figure.layout.shapes]
    assert kinds == ["line", "line", "rect", "rect", "rect", "line"]  # the null level is skipped
    assert figure.layout.legend.orientation == "v"  # 7 entries: more than 6 goes to the right
    six = render(
        {**chart, "annotations": chart["annotations"][:1]}, {"main": frame, "limits": limits}
    )
    assert six.layout.legend.orientation == "h"
    hidden = render({**chart, "legend": "none"}, {"main": frame, "limits": limits})
    assert hidden.layout.showlegend is False


def test_chart_filter_applies_to_the_default_table_only():
    frame = pd.DataFrame(
        {"t": [1, 2, 3, 4], "v": [1.0, 2.0, 3.0, 4.0], "keep": [True, True, False, True]}
    )
    other = pd.DataFrame({"t": [1, 2], "w": [5.0, 6.0], "keep": [False, False]})
    chart = {"id": "c", "kind": "line", "title": "Filtered", "table": "main", "x": {"field": "t", "type": "log"},
             "filter": [{"field": "keep", "op": "eq", "value": True}, {"field": "v", "op": "in", "value": [1.0, 2.0, 4.0]},
                        {"field": "v", "op": "ge", "value": 2.0}, {"field": "v", "op": "not_null"}],
             "series": [{"y": "v"}, {"y": "w", "table": "other"}]}  # fmt: skip
    figure = render(chart, {"main": frame, "other": other})
    assert list(figure.data[0].x) == [2, 4] and list(figure.data[1].y) == [5.0, 6.0]
    assert figure.layout.xaxis.type == "log"


# ---------------------------------------------------------- shared contract fixtures


def test_shared_chart_fixtures_cover_every_chart_kind():
    kinds = {json.loads(path.read_text())["chart"]["kind"] for path in SHARED_FIXTURES}
    assert kinds == set(get_args(ChartKind))


@pytest.mark.parametrize("fixture", SHARED_FIXTURES, ids=lambda path: path.stem)
def test_shared_chart_fixtures(fixture):
    payload = json.loads(fixture.read_text())
    tables = {name: frame_from_table_json(table) for name, table in payload["tables"].items()}
    figure = render(payload["chart"], tables, **payload.get("facets", {}))
    assert trace_summary(figure) == payload["expected_traces"]
