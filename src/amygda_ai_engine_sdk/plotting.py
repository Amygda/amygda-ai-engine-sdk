"""Turn a :class:`~amygda_ai_engine_sdk.ChartSpec` and result tables into a plotly figure.

``render(chart, tables, **facets)`` follows the same rendering rules as the web app, so a chart looks the same in a notebook
and in the browser. It is deterministic: the same spec and tables always give the same figure.

Needs plotly: ``pip install "amygda-ai-engine-sdk[plot]"``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pandas as pd

from amygda_ai_engine_sdk.models import (
    Annotation,
    Axis,
    ChartSpec,
    ColorEncoding,
    Facet,
    Filter,
    Series,
)

if TYPE_CHECKING:
    import plotly.graph_objects as go

__all__ = ["PALETTE", "SCALES", "SERIES_COLORS", "color", "render", "series_color", "trace_summary"]

#: Colour tokens of the contract (§1.8.3). The web app ships the same table.
PALETTE: dict[str, str] = {
    "ink": "#041133",
    "accent": "#165FFB",
    "muted": "#8891A3",
    "neutral": "#C9CED8",
    "success": "#2FB58A",
    "warning": "#FFAA2E",
    "danger": "#EC0016",
    "series_1": "#165FFB",
    "series_2": "#FFAA2E",
    "series_3": "#2FB58A",
    "series_4": "#9D2EC5",
    "series_5": "#EC0016",
    "series_6": "#47DBCD",
    "series_7": "#041133",
    "series_8": "#F77F00",
    "series_9": "#661D98",
    "series_10": "#8891A3",
}

#: Categorical colours in order (``series_1`` … ``series_10``), cycled.
SERIES_COLORS: list[str] = [PALETTE[f"series_{index}"] for index in range(1, 11)]

#: Continuous colour scales of the contract.
SCALES: dict[str, list[str]] = {
    "sequential": ["#FFFFFF", "#D6E5FF", "#165FFB", "#041133"],
    "diverging": ["#EC0016", "#FFFFFF", "#165FFB"],
    "availability": ["#EC0016", "#FFAA2E", "#2FB58A"],
    "binary": ["#FFFFFF", "#041133"],
}

_GRID_COLOR = "#ECEDF3"
_WEBGL_THRESHOLD = 5000
_DASHES = {"solid": "solid", "dash": "dash", "dot": "dot", "dashdot": "dashdot"}
_AXIS_TYPES = {"linear": "linear", "log": "log", "time": "date", "category": "category"}
_GRID_KINDS = frozenset(
    {"line", "scatter", "bar", "box", "heatmap", "histogram", "confusion_matrix"}
)
_MISSING_LABEL = "(missing)"


def color(token: str) -> str:
    """Return the hex of a palette token; ``#RRGGBB`` values pass through.

    Raises:
        ValueError: unknown token.
    """
    if token.startswith("#"):
        return token
    try:
        return PALETTE[token]
    except KeyError:
        raise ValueError(f"Unknown colour token {token!r}.") from None


def series_color(position: int) -> str:
    """Return the ``position``-th categorical colour (0-based, cycling ``series_1..10``)."""
    return SERIES_COLORS[position % len(SERIES_COLORS)]


def render(
    chart: ChartSpec | Mapping[str, Any], tables: Mapping[str, pd.DataFrame], **facets: Any
) -> go.Figure:
    """Build the plotly figure of a chart.

    Args:
        chart: the chart specification (a :class:`ChartSpec` or its dict form).
        tables: the result tables the chart reads, by name (``chart.table_names()`` lists
            them). Secondary tables (annotations, outliers) may be missing; the default table
            may not.
        **facets: the value to show for a facet field, e.g. ``equipment_id="car_1_1"``. A
            facet without a value shows its default (the first value in table order). Giving
            a value for a ``grid`` facet shows that one panel instead of small multiples.

    Returns:
        A ``plotly.graph_objects.Figure``.

    Raises:
        ImportError: plotly is not installed.
        KeyError: a required table is missing.
        ValueError: an unknown facet field or facet value.
    """
    _require_plotly()
    spec = chart if isinstance(chart, ChartSpec) else ChartSpec.model_validate(dict(chart))
    frames = {name: frame for name, frame in tables.items() if frame is not None}
    if spec.kind != "dendrogram":
        if spec.table is None or spec.table not in frames:
            raise KeyError(
                f"Chart {spec.id!r} needs the table {spec.table!r}; got: {', '.join(frames) or '(none)'}."
            )
        frames[spec.table] = _apply_filters(frames[spec.table], spec.filter)
    selection, grid, grid_values = _resolve_facets(spec, frames, facets)
    frames = _select(frames, selection)

    if spec.kind == "scatter3d":
        figure = _scatter3d_figure(spec, frames)
    elif spec.kind == "table":
        figure = _table_figure(spec, frames)
    elif spec.kind == "scatter" and spec.splom:
        figure = _splom_figure(spec, frames)
    else:
        figure = _cartesian_figure(spec, frames, grid, grid_values)
    _apply_layout(figure, spec, selection)
    return figure


def trace_summary(figure: go.Figure) -> list[dict[str, Any]]:
    """Describe a figure's traces as ``{"type", "name", "mode", "n_points"}`` dicts, in order.

    Used by tests to compare this renderer with the web renderer on shared fixtures.
    """
    out: list[dict[str, Any]] = []
    for trace in figure.data:
        kind = trace.type
        if kind in ("heatmap",):
            z = trace.z if trace.z is not None else []
            count = sum(len(row) for row in z)
        elif kind == "table":
            values = trace.cells.values if trace.cells.values is not None else []
            count = len(values[0]) if len(values) else 0
        elif kind == "splom":
            count = len(trace.dimensions[0].values) if trace.dimensions else 0
        else:
            axis = trace.y if getattr(trace, "orientation", None) == "h" else trace.x
            count = len(axis) if axis is not None else 0
        out.append(
            {
                "type": kind,
                "name": trace.name,
                "mode": getattr(trace, "mode", None),
                "n_points": count,
            }
        )
    return out


# --------------------------------------------------------------------------- data


def _require_plotly() -> None:
    try:
        import plotly.graph_objects  # noqa: F401
    except ImportError:
        raise ImportError(
            'Plotting needs plotly. Install it with: pip install "amygda-ai-engine-sdk[plot]"'
        ) from None


def _apply_filters(frame: pd.DataFrame, filters: Sequence[Filter]) -> pd.DataFrame:
    for item in filters:
        if item.field not in frame.columns:
            continue
        column = frame[item.field]
        if item.op == "eq":
            mask = column == item.value
        elif item.op == "ne":
            mask = column != item.value
        elif item.op == "in":
            mask = column.isin(list(item.value or []))
        elif item.op == "gt":
            mask = column > item.value
        elif item.op == "ge":
            mask = column >= item.value
        elif item.op == "lt":
            mask = column < item.value
        elif item.op == "le":
            mask = column <= item.value
        elif item.op == "is_null":
            mask = column.isna()
        elif item.op == "not_null":
            mask = column.notna()
        else:
            raise ValueError(f"Unknown filter op {item.op!r}.")
        frame = frame[mask.fillna(False).astype(bool)]
    return frame


def _distinct(column: pd.Series) -> list[Any]:
    """Distinct non-null values in order of first appearance."""
    return list(pd.unique(column.dropna()))


def _resolve_facets(
    spec: ChartSpec, frames: Mapping[str, pd.DataFrame], requested: Mapping[str, Any]
) -> tuple[dict[str, str], Facet | None, list[str]]:
    """Decide the selected value of every facet and which facet (if any) becomes a grid."""
    fields = [facet.field for facet in spec.facet]
    unknown = [name for name in requested if name not in fields]
    if unknown:
        raise ValueError(
            f"Chart {spec.id!r} has no facet {unknown[0]!r}. Facets: {', '.join(fields) or '(none)'}."
        )
    default = frames.get(spec.table or "")
    selection: dict[str, str] = {}
    grid: Facet | None = None
    grid_values: list[str] = []
    current = default
    for facet in spec.facet:
        if current is None or facet.field not in current.columns:
            continue
        values = [str(value) for value in _distinct(current[facet.field])]
        wanted = requested.get(facet.field)
        gridable = spec.kind in _GRID_KINDS and not (spec.kind == "scatter" and spec.splom)
        if wanted is None and facet.mode == "grid" and grid is None and gridable:
            grid, grid_values = facet, values
            continue
        if wanted is not None:
            chosen = str(wanted)
            if chosen not in values:
                shown = ", ".join(values[:20]) + (" …" if len(values) > 20 else "")
                raise ValueError(
                    f"Facet {facet.field!r} has no value {chosen!r}. Values: {shown or '(none)'}."
                )
        elif facet.default is not None and facet.default in values:
            chosen = facet.default
        elif values:
            chosen = values[0]
        else:
            continue
        selection[facet.field] = chosen
        current = current[current[facet.field].astype(str) == chosen]
    return selection, grid, grid_values


def _select(
    frames: Mapping[str, pd.DataFrame], selection: Mapping[str, str]
) -> dict[str, pd.DataFrame]:
    """Filter every table that has a facet's column to the facet's selected value."""
    out: dict[str, pd.DataFrame] = {}
    for name, frame in frames.items():
        for column, value in selection.items():
            if column in frame.columns:
                frame = frame[frame[column].astype(str) == value]
        out[name] = frame
    return out


def _plain(value: Any) -> Any:
    """Make a cell value safe for plotly layout objects (shapes, annotations)."""
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def _rgba(hex_color: str, opacity: float) -> str:
    red, green, blue = (int(hex_color[index : index + 2], 16) for index in (1, 3, 5))
    return f"rgba({red},{green},{blue},{opacity:g})"


def _colorscale(name: str | None) -> list[list[Any]]:
    stops = SCALES.get(name or "sequential")
    if stops is None:
        raise ValueError(f"Unknown colour scale {name!r}. Scales: {', '.join(SCALES)}.")
    last = len(stops) - 1
    return [[index / last, stop] for index, stop in enumerate(stops)]


# -------------------------------------------------------------------------- panels


@dataclass
class _Legend:
    """Legend bookkeeping shared by all panels: each name gets one entry."""

    seen: set[str] = field(default_factory=set)

    def show(self, name: str | None) -> bool:
        if not name or name in self.seen:
            return False
        self.seen.add(name)
        return True


@dataclass
class _Panel:
    """One subplot: where traces and shapes go, and the tables filtered for it."""

    figure: go.Figure
    row: int
    col: int
    tables: dict[str, pd.DataFrame]
    legend: _Legend
    has_y2: bool

    def table(self, name: str | None) -> pd.DataFrame | None:
        return self.tables.get(name) if name else None

    def add(
        self, trace: Any, *, name: str | None = None, y2: bool = False, legend: bool = True
    ) -> None:
        trace.update(legendgroup=name, showlegend=legend and self.legend.show(name))
        self.figure.add_trace(
            trace, row=self.row, col=self.col, secondary_y=(y2 if self.has_y2 else None)
        )

    def shape(self, *, y2: bool = False, **shape: Any) -> None:
        self.figure.add_shape(
            row=self.row, col=self.col, secondary_y=(y2 if self.has_y2 else None), **shape
        )

    def note(self, **annotation: Any) -> None:
        self.figure.add_annotation(row=self.row, col=self.col, **annotation)


def _cartesian_figure(
    spec: ChartSpec, frames: dict[str, pd.DataFrame], grid: Facet | None, grid_values: list[str]
) -> go.Figure:
    from plotly.subplots import make_subplots

    has_y2 = spec.y2 is not None or any(series.axis == "y2" for series in spec.series)
    if grid is not None and grid_values:
        cols = max(1, min(grid.columns, len(grid_values)))
        rows = -(-len(grid_values) // cols)
        titles: list[str] | None = list(grid_values)
        panels_tables = [_select(frames, {grid.field: value}) for value in grid_values]
    else:
        rows, cols, titles = 1, 1, None
        panels_tables = [frames]
    figure = make_subplots(
        rows=rows,
        cols=cols,
        subplot_titles=titles,
        specs=[[{"secondary_y": has_y2} for _ in range(cols)] for _ in range(rows)],
    )
    legend = _Legend()
    builder = _BUILDERS[spec.kind]
    for index, tables in enumerate(panels_tables):
        panel = _Panel(figure, index // cols + 1, index % cols + 1, tables, legend, has_y2)
        builder(panel, spec)
        _draw_annotations(panel, spec)
    figure.update_layout(height=spec.height * rows)
    _apply_axes(figure, spec, has_y2)
    return figure


# ------------------------------------------------------------------ line / scatter


def _xy_trace(x: pd.Series, y: pd.Series, mode: str, **style: Any) -> Any:
    """A scatter trace following rule 12 (nulls) and rule 3 (WebGL above 5 000 points)."""
    import plotly.graph_objects as go

    keep = x.notna() & y.notna() if mode == "markers" else x.notna()
    x, y = x[keep], y[keep]
    trace_type = go.Scattergl if len(x) > _WEBGL_THRESHOLD else go.Scatter
    return trace_type(x=x.to_numpy(), y=y.to_numpy(), mode=mode, **style), keep


def _split(frame: pd.DataFrame, split_by: str | None) -> list[tuple[Any, pd.DataFrame]]:
    if not split_by or split_by not in frame.columns:
        return [(None, frame)]
    return [(value, frame[frame[split_by] == value]) for value in _distinct(frame[split_by])]


def _hover(spec: ChartSpec, frame: pd.DataFrame, keep: pd.Series | None = None) -> dict[str, Any]:
    columns = [name for name in spec.hover if name in frame.columns]
    if not columns:
        return {}
    data = frame.loc[keep, columns] if keep is not None else frame[columns]
    lines = [f"{name}: %{{customdata[{index}]}}" for index, name in enumerate(columns)]
    template = "%{x}, %{y}<br>" + "<br>".join(lines)
    return {"customdata": data.astype(object).to_numpy(), "hovertemplate": template}


def _draw_bands(panel: _Panel, spec: ChartSpec) -> None:
    x_field = spec.x.field if spec.x else None
    for band in spec.bands:
        frame = panel.table(band.table or spec.table)
        if frame is None or x_field not in frame.columns:
            continue
        frame = _apply_filters(frame, band.filter)
        fill = _rgba(color(band.color), band.opacity)
        for value, part in _split(frame, band.split_by):
            name = band.name or f"{band.lower} to {band.upper}"
            name = f"{name} {value}" if value is not None else name
            lower, _ = _xy_trace(
                part[x_field],
                part[band.lower],
                "lines",
                line={"width": 0},
                hoverinfo="skip",
                name=name,
            )
            upper, _ = _xy_trace(
                part[x_field],
                part[band.upper],
                "lines",
                line={"width": 0},
                fill="tonexty",
                fillcolor=fill,
                name=name,
            )
            panel.add(lower, name=name, legend=False)
            panel.add(upper, name=name)


def _series_style(series: Series, hex_color: str) -> dict[str, Any]:
    style: dict[str, Any] = {"opacity": series.opacity, "visible": series.visible}
    if "lines" in series.mode:
        style["line"] = {"color": hex_color, "width": series.width, "dash": _DASHES[series.dash]}
    if "markers" in series.mode:
        style["marker"] = {
            "color": hex_color,
            "size": series.marker_size,
            "symbol": series.marker_symbol,
        }
    return style


def _draw_series(panel: _Panel, spec: ChartSpec) -> None:
    for position, series in enumerate(spec.series):
        frame = panel.table(series.table or spec.table)
        x_field = series.x or (spec.x.field if spec.x else None)
        if frame is None or x_field not in frame.columns or series.y not in frame.columns:
            continue
        frame = _apply_filters(frame, series.filter)
        for offset, (value, part) in enumerate(_split(frame, series.split_by)):
            name = series.name or series.y
            name = f"{name} {value}" if value is not None else name
            hex_color = color(series.color) if series.color else series_color(position + offset)
            trace, keep = _xy_trace(
                part[x_field],
                part[series.y],
                series.mode,
                name=name,
                **_series_style(series, hex_color),
            )
            trace.update(_hover(spec, part, keep))
            panel.add(trace, name=name, y2=series.axis == "y2")


def _build_line(panel: _Panel, spec: ChartSpec) -> None:
    _draw_bands(panel, spec)
    _draw_series(panel, spec)


def _category_groups(
    frame: pd.DataFrame, encoding: ColorEncoding
) -> list[tuple[str, str, pd.DataFrame]]:
    """Split a frame by a categorical colour column: (label, hex colour, rows) per value."""
    column = frame[encoding.field]
    groups: list[tuple[str, str, pd.DataFrame]] = []
    for position, value in enumerate(_distinct(column)):
        key = str(_plain(value))
        label = encoding.category_labels.get(key, key)
        override = encoding.category_colors.get(key)
        hex_color = color(override) if override else series_color(position)
        groups.append((label, hex_color, frame[column == value]))
    missing = frame[column.isna()]
    if len(missing):
        groups.append((_MISSING_LABEL, PALETTE["neutral"], missing))
    return groups


def _continuous_marker(frame: pd.DataFrame, encoding: ColorEncoding) -> dict[str, Any]:
    marker: dict[str, Any] = {
        "color": pd.to_numeric(frame[encoding.field], errors="coerce").to_numpy(),
        "colorscale": _colorscale(encoding.scale),
        "showscale": True,
        "colorbar": {"title": {"text": encoding.title or encoding.field}},
    }
    if encoding.range:
        low, high = encoding.range[0], encoding.range[1]
        if low is not None:
            marker["cmin"] = low
        if high is not None:
            marker["cmax"] = high
    return marker


def _marker_sizes(frame: pd.DataFrame, size_field: str | None) -> Any:
    if not size_field or size_field not in frame.columns:
        return 7
    values = pd.to_numeric(frame[size_field], errors="coerce")
    low, high = values.min(), values.max()
    if pd.isna(low) or high == low:
        return 7
    return (6 + 14 * (values - low) / (high - low)).fillna(6).to_numpy()


def _build_scatter(panel: _Panel, spec: ChartSpec) -> None:
    _draw_bands(panel, spec)
    if spec.series:
        _draw_series(panel, spec)
        return
    frame = panel.table(spec.table)
    x_field = spec.x.field if spec.x else None
    y_field = spec.y.field if spec.y else None
    if frame is None or x_field is None or y_field is None:
        raise ValueError(f"Scatter chart {spec.id!r} needs x.field and y.field (or splom).")
    # Sizes are scaled over the whole panel so that groups stay comparable.
    frame = frame[frame[x_field].notna() & frame[y_field].notna()]  # rule 12
    sized = frame.assign(__size=_marker_sizes(frame, spec.size))
    encoding = spec.color if spec.color and spec.color.field in frame.columns else None
    if encoding is not None and encoding.type == "categorical":
        groups = _category_groups(sized, encoding)
    else:
        groups = [(spec.title or y_field, PALETTE["accent"], sized)]
    for label, hex_color, part in groups:
        marker: dict[str, Any] = {"color": hex_color}
        if encoding is not None and encoding.type == "continuous":
            marker = _continuous_marker(part, encoding)
        trace, keep = _xy_trace(part[x_field], part[y_field], "markers", name=label, marker=marker)
        trace.marker.size = part.loc[keep, "__size"].to_numpy()
        trace.update(_hover(spec, part, keep))
        panel.add(trace, name=label, legend=encoding is not None and encoding.type == "categorical")


# ---------------------------------------------------------------------------- bar


def _bar(categories: pd.Series, values: pd.Series, horizontal: bool, **style: Any) -> Any:
    import plotly.graph_objects as go

    if horizontal:
        return go.Bar(x=values.to_numpy(), y=categories.to_numpy(), orientation="h", **style)
    return go.Bar(x=categories.to_numpy(), y=values.to_numpy(), **style)


def _build_bar(panel: _Panel, spec: ChartSpec) -> None:
    frame = panel.table(spec.table)
    category = spec.x.field if spec.x else None
    if frame is None or category is None or category not in frame.columns:
        raise ValueError(f"Bar chart {spec.id!r} needs x.field naming the category column.")
    horizontal = spec.orientation == "h"
    if spec.series:
        for position, series in enumerate(spec.series):
            source = panel.table(series.table) if series.table else frame
            if source is None:
                continue
            part_all = _apply_filters(source, series.filter)
            for offset, (value, part) in enumerate(_split(part_all, series.split_by)):
                name = series.name or series.y
                name = f"{name} {value}" if value is not None else name
                hex_color = color(series.color) if series.color else series_color(position + offset)
                trace = _bar(
                    part[series.x or category],
                    part[series.y],
                    horizontal,
                    name=name,
                    marker={"color": hex_color},
                    opacity=series.opacity,
                    visible=series.visible,
                )
                panel.add(trace, name=name, y2=series.axis == "y2")
    else:
        value_field = spec.y.field if spec.y else None
        if value_field is None or value_field not in frame.columns:
            raise ValueError(f"Bar chart {spec.id!r} needs series, or y.field with color.")
        encoding = spec.color if spec.color and spec.color.field in frame.columns else None
        if encoding is not None and encoding.type == "categorical":
            for label, hex_color, part in _category_groups(frame, encoding):
                trace = _bar(
                    part[category],
                    part[value_field],
                    horizontal,
                    name=label,
                    marker={"color": hex_color},
                )
                panel.add(trace, name=label)
        else:
            marker = (
                _continuous_marker(frame, encoding)
                if encoding is not None
                else {"color": PALETTE["accent"]}
            )
            name = spec.y.title if spec.y and spec.y.title else value_field
            panel.add(
                _bar(frame[category], frame[value_field], horizontal, name=name, marker=marker),
                name=name,
                legend=False,
            )
    panel.figure.update_layout(barmode=spec.barmode)


# ---------------------------------------------------------------------------- box


def _build_box(panel: _Panel, spec: ChartSpec) -> None:
    import plotly.graph_objects as go

    box = spec.box
    frame = panel.table(spec.table)
    if box is None or frame is None:
        raise ValueError(f"Box chart {spec.id!r} needs table and box.")
    horizontal = spec.orientation == "h"
    if box.color_by and box.color_by in frame.columns:
        groups = [
            (str(_plain(value)), series_color(position), frame[frame[box.color_by] == value])
            for position, value in enumerate(_distinct(frame[box.color_by]))
        ]
    else:
        groups = [(spec.title or box.group, PALETTE["accent"], frame)]
    for label, hex_color, part in groups:
        stats: dict[str, Any] = {
            "q1": part[box.q1].to_numpy(),
            "median": part[box.median].to_numpy(),
            "q3": part[box.q3].to_numpy(),
            "lowerfence": part[box.lower].to_numpy(),
            "upperfence": part[box.upper].to_numpy(),
        }
        if box.mean and box.mean in part.columns:
            stats["mean"] = part[box.mean].to_numpy()
        position_axis = {"y" if horizontal else "x": part[box.group].astype(str).to_numpy()}
        trace = go.Box(
            name=label,
            marker={"color": hex_color},
            orientation="h" if horizontal else "v",
            **position_axis,
            **stats,
        )
        panel.add(trace, name=label, legend=bool(box.color_by))
    outliers = panel.table(box.outliers_table)
    if outliers is not None and len(outliers) and box.group in outliers.columns:
        positions = outliers[box.group].astype(str).to_numpy()
        values = outliers[box.outliers_value].to_numpy()
        trace = go.Scatter(
            x=values if horizontal else positions,
            y=positions if horizontal else values,
            mode="markers",
            name="Outliers",
            marker={"color": PALETTE["muted"], "size": 5},
        )
        panel.add(trace, name="Outliers")


# ------------------------------------------------------------------------ heatmap


def _ordered(column: pd.Series, order: str) -> list[Any]:
    values = _distinct(column)
    return sorted(values) if order == "sorted" else values


def _matrix(
    frame: pd.DataFrame, x: str, y: str, z: str, xs: list[Any], ys: list[Any]
) -> pd.DataFrame:
    pivot = frame.pivot_table(
        index=y, columns=x, values=z, aggfunc="first", dropna=False, sort=False
    )
    return pivot.reindex(index=ys, columns=xs)


def _axis_labels(values: list[Any]) -> list[Any]:
    """Category labels as plotly should see them: non-numeric, non-time values become strings."""
    if all(isinstance(value, int | float | pd.Timestamp) for value in values):
        return [_plain(value) for value in values]
    return [str(value) for value in values]


def _is_categorical(values: list[Any]) -> bool:
    return not all(isinstance(value, int | float | pd.Timestamp) for value in values)


def _cell_text(matrix: pd.DataFrame, number_format: str) -> list[list[str]]:
    def one(value: Any) -> str:
        if pd.isna(value):
            return ""
        try:
            return format(value, number_format)
        except (TypeError, ValueError):
            return str(value)

    return [[one(value) for value in row] for row in matrix.to_numpy().tolist()]


def _build_heatmap(panel: _Panel, spec: ChartSpec) -> None:
    import plotly.graph_objects as go

    heat = spec.heatmap
    frame = panel.table(spec.table)
    if heat is None or frame is None:
        raise ValueError(f"Heatmap chart {spec.id!r} needs table and heatmap.")
    xs, ys = _ordered(frame[heat.x], heat.x_order), _ordered(frame[heat.y], heat.y_order)
    matrix = _matrix(frame, heat.x, heat.y, heat.z, xs, ys)
    options: dict[str, Any] = {}
    if heat.z_range:
        low, high = heat.z_range[0], heat.z_range[1]
        if low is not None:
            options["zmin"] = low
        if high is not None:
            options["zmax"] = high
    elif heat.scale == "diverging":
        options["zmid"] = 0
    # Numbers in the cells only while the cells are wide enough to hold them; the hover has them all.
    if heat.annotate and matrix.size <= heat.max_annotated_cells and len(xs) <= 12:
        options["text"] = _cell_text(matrix, heat.z_format)
        options["texttemplate"] = "%{text}"
        options["textfont"] = {"size": 10}
    z_title = heat.z_title or heat.z
    z_format = f":{heat.z_format}" if heat.z_format else ""
    x_title = spec.x.title if spec.x and spec.x.title else heat.x
    y_title = spec.y.title if spec.y and spec.y.title else heat.y
    trace = go.Heatmap(
        x=_axis_labels(xs),
        y=_axis_labels(ys),
        z=matrix.to_numpy(dtype=float, na_value=float("nan")).tolist(),
        colorscale=_colorscale(heat.scale),
        # A slim bar beside the grid rather than a second chart's worth of colour.
        colorbar={
            "title": {"text": z_title, "side": "right", "font": {"size": 11}},
            "thickness": 10,
            "len": 0.85,
            "outlinewidth": 0,
            "ticks": "outside",
            "ticklen": 3,
            "tickfont": {"size": 10},
        },
        # Hairline gaps make each cell a tile; on very dense grids they would swallow the cells.
        xgap=1 if len(xs) <= 150 else 0,
        ygap=(3 if len(ys) <= 12 else 1) if len(ys) <= 60 else 0,
        hoverongaps=False,
        hovertemplate=(
            f"{y_title}: %{{y}}<br>{x_title}: %{{x}}<br>{z_title}: <b>%{{z{z_format}}}</b>"
            "<extra></extra>"
        ),
        **options,
    )
    panel.add(trace, legend=False)
    if _is_categorical(xs):
        panel.figure.update_xaxes(type="category", row=panel.row, col=panel.col)
    if _is_categorical(ys):
        panel.figure.update_yaxes(type="category", row=panel.row, col=panel.col)
    # The tiles are the grid: no grid lines or zero lines through them.
    panel.figure.update_xaxes(
        showgrid=False, zeroline=False, ticks="outside", ticklen=4, row=panel.row, col=panel.col
    )
    panel.figure.update_yaxes(
        showgrid=False, zeroline=False, ticks="", automargin=True, row=panel.row, col=panel.col
    )


def _build_confusion_matrix(panel: _Panel, spec: ChartSpec) -> None:
    import plotly.graph_objects as go

    matrix_spec = spec.matrix
    frame = panel.table(spec.table)
    if matrix_spec is None or frame is None:
        raise ValueError(f"Confusion matrix chart {spec.id!r} needs table and matrix.")
    frame = frame.assign(
        **{
            matrix_spec.actual: frame[matrix_spec.actual].astype(str),
            matrix_spec.predicted: frame[matrix_spec.predicted].astype(str),
        }
    )
    actual = list(matrix_spec.actual_labels) or _distinct(frame[matrix_spec.actual])
    predicted = list(matrix_spec.predicted_labels) or list(actual)
    matrix = _matrix(
        frame, matrix_spec.predicted, matrix_spec.actual, matrix_spec.value, predicted, actual
    ).astype(float)
    number_format = ".0f"
    if matrix_spec.normalise == "row":
        matrix, number_format = matrix.div(matrix.sum(axis=1), axis=0), ".2f"
    elif matrix_spec.normalise == "column":
        matrix, number_format = matrix.div(matrix.sum(axis=0), axis=1), ".2f"
    trace = go.Heatmap(
        x=predicted,
        y=actual,
        z=matrix.to_numpy().tolist(),
        colorscale=_colorscale("sequential"),
        text=_cell_text(matrix, number_format),
        texttemplate="%{text}",
        hoverongaps=False,
        showscale=False,
    )
    panel.add(trace, legend=False)
    panel.figure.update_xaxes(
        type="category", title_text="Predicted", side="top", row=panel.row, col=panel.col
    )
    # First actual label on the top row, so the diagonal runs from top-left to bottom-right.
    panel.figure.update_yaxes(
        type="category", title_text="Actual", autorange="reversed", row=panel.row, col=panel.col
    )


# ------------------------------------------------------------- dendrogram, histogram


def _build_dendrogram(panel: _Panel, spec: ChartSpec) -> None:
    import plotly.graph_objects as go

    dendrogram = spec.dendrogram
    if dendrogram is None:
        raise ValueError(f"Dendrogram chart {spec.id!r} needs dendrogram.")
    segments = panel.table(dendrogram.segments_table)
    leaves = panel.table(dendrogram.leaves_table)
    if segments is None or leaves is None:
        raise KeyError(
            f"Chart {spec.id!r} needs the tables {dendrogram.segments_table!r} and "
            f"{dendrogram.leaves_table!r}."
        )
    sideways = dendrogram.orientation in ("left", "right")
    for _link_id, link in segments.groupby("link_id", sort=True):
        link = link.sort_values("point_order")
        group = int(link["group"].iloc[0]) if "group" in link.columns else 0
        hex_color = PALETTE["muted"] if group <= 0 else series_color(group - 1)
        position, distance = link["position"].to_numpy(), link["distance"].to_numpy()
        trace = go.Scatter(
            x=distance if sideways else position,
            y=position if sideways else distance,
            mode="lines",
            line={"color": hex_color, "width": 1.5},
            hoverinfo="skip",
        )
        panel.add(trace, legend=False)
    ticks = {
        "tickmode": "array",
        "tickvals": leaves["position"].tolist(),
        "ticktext": leaves["label"].astype(str).tolist(),
    }
    where = {"row": panel.row, "col": panel.col}
    if sideways:
        panel.figure.update_yaxes(**ticks, **where)
        if dendrogram.orientation == "left":
            panel.figure.update_xaxes(autorange="reversed", **where)
    else:
        panel.figure.update_xaxes(**ticks, **where)
        if dendrogram.orientation == "bottom":
            panel.figure.update_yaxes(autorange="reversed", **where)
    if dendrogram.cutoff is not None:
        line = {"color": PALETTE["danger"], "width": 1.5, "dash": "dash"}
        if sideways:
            panel.shape(type="line", x0=dendrogram.cutoff, x1=dendrogram.cutoff, y0=0, y1=1,
                        xref="x", yref="y domain", line=line, layer="above")  # fmt: skip
        else:
            panel.shape(type="line", x0=0, x1=1, y0=dendrogram.cutoff, y1=dendrogram.cutoff,
                        xref="x domain", yref="y", line=line, layer="above")  # fmt: skip
        if dendrogram.cutoff_label:
            anchor = (
                {
                    "x": dendrogram.cutoff,
                    "y": 1,
                    "xref": "x",
                    "yref": "y domain",
                    "yanchor": "bottom",
                }
                if sideways
                else {
                    "x": 1,
                    "y": dendrogram.cutoff,
                    "xref": "x domain",
                    "yref": "y",
                    "xanchor": "right",
                    "yanchor": "bottom",
                }
            )
            panel.note(
                text=dendrogram.cutoff_label,
                showarrow=False,
                font={"color": PALETTE["danger"]},
                **anchor,
            )


def _build_histogram(panel: _Panel, spec: ChartSpec) -> None:
    import plotly.graph_objects as go

    histogram = spec.histogram
    frame = panel.table(spec.table)
    if histogram is None or frame is None:
        raise ValueError(f"Histogram chart {spec.id!r} needs table and histogram.")
    groups = _split(frame, histogram.group_by)
    grouped = len(groups) > 1 or groups[0][0] is not None
    for position, (value, part) in enumerate(groups):
        left = pd.to_numeric(part[histogram.left], errors="coerce")
        right = pd.to_numeric(part[histogram.right], errors="coerce")
        name = str(_plain(value)) if value is not None else (spec.title or "Count")
        trace = go.Bar(
            x=((left + right) / 2).to_numpy(),
            y=part[histogram.count].to_numpy(),
            width=(right - left).to_numpy(),
            name=name,
            marker={"color": series_color(position)},
            opacity=0.65 if grouped else 1.0,
        )
        panel.add(trace, name=name, legend=grouped)
    panel.figure.update_layout(bargap=0, barmode="overlay" if grouped else "group")


_BUILDERS = {
    "line": _build_line,
    "scatter": _build_scatter,
    "bar": _build_bar,
    "box": _build_box,
    "heatmap": _build_heatmap,
    "confusion_matrix": _build_confusion_matrix,
    "dendrogram": _build_dendrogram,
    "histogram": _build_histogram,
}


# -------------------------------------------------------------------- annotations


def _annotation_rows(panel: _Panel, annotation: Annotation) -> list[dict[str, Any]]:
    """The positions of an annotation: one literal row, or one row per table row."""
    if annotation.table is None:
        return [
            {
                "x": annotation.x,
                "y": annotation.y,
                "x0": annotation.x0,
                "x1": annotation.x1,
                "y0": annotation.y0,
                "y1": annotation.y1,
                "text": annotation.text,
            }
        ]
    frame = panel.table(annotation.table)
    if frame is None:
        return []
    frame = _apply_filters(frame, annotation.filter)
    rows: list[dict[str, Any]] = []
    fields = {
        "x": annotation.x_field,
        "y": annotation.y_field,
        "x0": annotation.x0_field,
        "x1": annotation.x1_field,
        "r": annotation.r_field,
        "text": annotation.text_field,
    }
    literals = {"x": annotation.x, "y": annotation.y, "x0": annotation.x0, "x1": annotation.x1,
                "y0": annotation.y0, "y1": annotation.y1, "text": annotation.text}  # fmt: skip
    used = {key: name for key, name in fields.items() if name and name in frame.columns}
    for record in frame[list(dict.fromkeys(used.values()))].to_dict("records"):
        row = dict(literals)
        row.update({key: _plain(record[name]) for key, name in used.items()})
        rows.append(row)
    return rows


def _present(*values: Any) -> bool:
    return all(
        value is not None and not (isinstance(value, float) and pd.isna(value)) for value in values
    )


def _draw_annotations(panel: _Panel, spec: ChartSpec) -> None:
    import plotly.graph_objects as go

    for annotation in spec.annotations:
        hex_color = color(annotation.color)
        y2 = annotation.axis == "y2"
        line = {"color": hex_color, "width": annotation.width, "dash": _DASHES[annotation.dash]}
        drawn = 0
        for row in _annotation_rows(panel, annotation):
            x, y, kind = _plain(row.get("x")), row.get("y"), annotation.type
            label_at: dict[str, Any] | None = None
            if kind == "hline" and _present(y):
                panel.shape(type="line", x0=0, x1=1, y0=y, y1=y, xref="x domain", yref="y", line=line,
                            opacity=annotation.opacity, layer="above", y2=y2)  # fmt: skip
                label_at = {
                    "x": 1,
                    "y": y,
                    "xref": "x domain",
                    "yref": "y",
                    "xanchor": "right",
                    "yanchor": "bottom",
                }
            elif kind == "vline" and _present(x):
                panel.shape(type="line", x0=x, x1=x, y0=0, y1=1, xref="x", yref="y domain", line=line,
                            opacity=annotation.opacity, layer="above")  # fmt: skip
                label_at = {
                    "x": x,
                    "y": 1,
                    "xref": "x",
                    "yref": "y domain",
                    "xanchor": "left",
                    "yanchor": "top",
                }
            elif kind == "vspan" and _present(row.get("x0"), row.get("x1")):
                panel.shape(type="rect", x0=_plain(row["x0"]), x1=_plain(row["x1"]), y0=0, y1=1, xref="x",
                            yref="y domain", fillcolor=hex_color, opacity=annotation.opacity,
                            line={"width": 0}, layer="below")  # fmt: skip
                label_at = {
                    "x": _plain(row["x0"]),
                    "y": 1,
                    "xref": "x",
                    "yref": "y domain",
                    "xanchor": "left",
                    "yanchor": "top",
                }
            elif kind == "hspan" and _present(row.get("y0"), row.get("y1")):
                panel.shape(type="rect", x0=0, x1=1, y0=row["y0"], y1=row["y1"], xref="x domain", yref="y",
                            fillcolor=hex_color, opacity=annotation.opacity, line={"width": 0},
                            layer="below", y2=y2)  # fmt: skip
                label_at = {
                    "x": 1,
                    "y": row["y1"],
                    "xref": "x domain",
                    "yref": "y",
                    "xanchor": "right",
                    "yanchor": "top",
                }
            elif kind == "circle" and _present(x, y, row.get("r")):
                radius = row["r"]
                panel.shape(type="circle", x0=x - radius, x1=x + radius, y0=y - radius, y1=y + radius,
                            xref="x", yref="y", line=line, opacity=annotation.opacity, layer="above")  # fmt: skip
                if _present(row.get("text")):
                    panel.note(x=x, y=y + radius, text=str(row["text"]), showarrow=False,
                               yanchor="bottom", font={"color": hex_color})  # fmt: skip
            elif kind == "text" and _present(x, y, row.get("text")):
                panel.note(
                    x=x, y=y, text=str(row["text"]), showarrow=False, font={"color": hex_color}
                )
            else:
                continue
            drawn += 1
            if annotation.label and label_at is not None:
                panel.note(
                    text=annotation.label,
                    showarrow=False,
                    font={"color": hex_color, "size": 11},
                    **label_at,
                )
        if drawn and annotation.name and annotation.table is not None:
            # Shapes have no legend entry of their own: a legend-only trace stands in (rule 2).
            spans = annotation.type in ("vspan", "hspan")
            style: dict[str, Any] = (
                {
                    "mode": "markers",
                    "marker": {
                        "color": hex_color,
                        "symbol": "square",
                        "size": 12,
                        "opacity": max(annotation.opacity, 0.3),
                    },
                }
                if spans
                else {"mode": "lines", "line": line}
            )
            panel.add(go.Scatter(x=[None], y=[None], name=annotation.name, hoverinfo="skip", **style),
                      name=annotation.name)  # fmt: skip


# ------------------------------------------------------- scatter3d, splom, table


def _scatter3d_figure(spec: ChartSpec, frames: dict[str, pd.DataFrame]) -> go.Figure:
    import plotly.graph_objects as go

    frame = frames[spec.table or ""]
    fields = [axis.field if axis else None for axis in (spec.x, spec.y, spec.z)]
    if any(name is None or name not in frame.columns for name in fields):
        raise ValueError(f"Chart {spec.id!r} needs x.field, y.field and z.field.")
    x_field, y_field, z_field = (str(name) for name in fields)
    frame = frame.dropna(subset=[x_field, y_field, z_field])
    encoding = spec.color if spec.color and spec.color.field in frame.columns else None
    categorical = encoding is not None and encoding.type == "categorical"
    groups = (
        _category_groups(frame, encoding)
        if encoding is not None and categorical
        else [(spec.title or z_field, PALETTE["accent"], frame)]
    )
    figure = go.Figure()
    for label, hex_color, part in groups:
        marker: dict[str, Any] = {"color": hex_color, "size": 3}
        if encoding is not None and not categorical:
            marker = {**_continuous_marker(part, encoding), "size": 3}
        columns = [name for name in spec.hover if name in part.columns]
        figure.add_trace(
            go.Scatter3d(
                x=part[x_field].to_numpy(),
                y=part[y_field].to_numpy(),
                z=part[z_field].to_numpy(),
                mode="markers",
                name=label,
                marker=marker,
                showlegend=categorical,
                customdata=part[columns].astype(object).to_numpy() if columns else None,
                hovertemplate=(
                    "%{x}, %{y}, %{z}<br>"
                    + "<br>".join(f"{name}: %{{customdata[{i}]}}" for i, name in enumerate(columns))
                    if columns
                    else None
                ),
            )
        )
    figure.update_layout(
        height=spec.height,
        scene={
            "xaxis": {"title": {"text": _axis_title(spec.x)}},
            "yaxis": {"title": {"text": _axis_title(spec.y)}},
            "zaxis": {"title": {"text": _axis_title(spec.z)}},
        },
    )
    return figure


def _splom_figure(spec: ChartSpec, frames: dict[str, pd.DataFrame]) -> go.Figure:
    import plotly.graph_objects as go

    frame = frames[spec.table or ""]
    columns = [name for name in spec.splom or [] if name in frame.columns]
    encoding = spec.color if spec.color and spec.color.field in frame.columns else None
    categorical = encoding is not None and encoding.type == "categorical"
    groups = (
        _category_groups(frame, encoding)
        if encoding is not None and categorical
        else [(spec.title or "Points", PALETTE["accent"], frame)]
    )
    figure = go.Figure()
    for label, hex_color, part in groups:
        marker: dict[str, Any] = {"color": hex_color, "size": 4}
        if encoding is not None and not categorical:
            marker = {**_continuous_marker(part, encoding), "size": 4}
        figure.add_trace(
            go.Splom(
                dimensions=[{"label": name, "values": part[name].to_numpy()} for name in columns],
                diagonal_visible=False,
                name=label,
                marker=marker,
                showlegend=categorical,
            )
        )
    figure.update_layout(height=max(spec.height, 180 * len(columns)))
    return figure


def _format_cell(value: Any, number_format: str | None) -> str:
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ""
    if number_format == "datetime" and isinstance(value, pd.Timestamp):
        return str(value.strftime("%Y-%m-%d %H:%M:%S"))
    if number_format == "date" and isinstance(value, pd.Timestamp):
        return str(value.strftime("%Y-%m-%d"))
    if number_format == "duration_seconds" and isinstance(value, int | float):
        seconds = round(float(value))
        days, rest = divmod(seconds, 86400)
        hours, rest = divmod(rest, 3600)
        minutes, secs = divmod(rest, 60)
        clock = f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{days}d {clock}" if days else clock
    if isinstance(value, pd.Timestamp):
        return str(value.strftime("%Y-%m-%d %H:%M:%S"))
    if number_format and not isinstance(value, str | bool):
        try:
            return format(value, number_format)
        except (TypeError, ValueError):
            return str(value)
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


def _table_figure(spec: ChartSpec, frames: dict[str, pd.DataFrame]) -> go.Figure:
    import plotly.graph_objects as go

    frame = frames[spec.table or ""]
    view = spec.table_view
    if view is not None and view.sort_by and view.sort_by in frame.columns:
        frame = frame.sort_values(view.sort_by, ascending=not view.descending, kind="stable")
    if view is not None and view.columns:
        columns = [(item.field, item.title or item.field, item.format, item.align)
                   for item in view.columns if item.field in frame.columns]  # fmt: skip
    else:
        columns = [(name, name, None, None) for name in frame.columns]
    cells, fills, aligns = [], [], []
    for name, _title, number_format, align in columns:
        values = frame[name].tolist()
        cells.append([_format_cell(value, number_format) for value in values])
        numeric = pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(
            frame[name]
        )
        aligns.append(align or ("right" if numeric else "left"))
        if view is not None and view.badge_field == name:
            fills.append([_badge_fill(view.badge_colors.get(str(value))) for value in values])
        else:
            fills.append(["#FFFFFF"] * len(values))
    figure = go.Figure(
        go.Table(
            header={
                "values": [f"<b>{title}</b>" for _name, title, _format, _align in columns],
                "fill": {"color": "#F4F5F9"},
                "font": {"color": PALETTE["ink"], "size": 13},
                "align": aligns,
                "line": {"color": _GRID_COLOR},
            },
            cells={
                "values": cells,
                "fill": {"color": fills},
                "align": aligns,
                "line": {"color": _GRID_COLOR},
                "height": 26,
            },
            name=spec.table,
        )
    )
    figure.update_layout(height=min(max(spec.height, 120 + 26 * min(len(frame), 25)), 900))
    return figure


def _badge_fill(token: str | None) -> str:
    return _rgba(color(token), 0.25) if token else "#FFFFFF"


# ------------------------------------------------------------------------- layout


def _axis_title(axis: Axis | None) -> str | None:
    if axis is None:
        return None
    return axis.title or axis.field


def _axis_options(axis: Axis | None, *, default_title: str | None = None) -> dict[str, Any]:
    if axis is None:
        return {"title_text": default_title} if default_title else {}
    options: dict[str, Any] = {}
    title = axis.title or default_title
    if title:
        options["title_text"] = title
    if axis.type != "linear":
        options["type"] = _AXIS_TYPES[axis.type]
    if axis.range and any(value is not None for value in axis.range):
        options["range"] = list(axis.range)
    if axis.reversed:
        options["autorange"] = "reversed"
    if axis.format:
        options["tickformat"] = axis.format
    if axis.categories:
        options["categoryorder"] = "array"
        options["categoryarray"] = list(axis.categories)
    return options


def _apply_axes(figure: go.Figure, spec: ChartSpec, has_y2: bool) -> None:
    common = {"gridcolor": _GRID_COLOR, "zerolinecolor": _GRID_COLOR, "linecolor": _GRID_COLOR}
    figure.update_xaxes(**common)
    figure.update_yaxes(**common)
    x_axis, y_axis = spec.x, spec.y
    if spec.kind in ("bar", "box") and spec.orientation == "h":
        # The spec's x names the category column; on screen it is the vertical axis.
        x_axis, y_axis = spec.y, spec.x
    x_options = _axis_options(x_axis, default_title=_axis_title(x_axis))
    y_options = _axis_options(y_axis, default_title=_axis_title(y_axis))
    if x_options:
        figure.update_xaxes(**x_options)
    if y_options:
        if has_y2:
            figure.update_yaxes(secondary_y=False, **y_options)
        else:
            figure.update_yaxes(**y_options)
    if has_y2:
        y2_options = _axis_options(spec.y2, default_title=_axis_title(spec.y2))
        figure.update_yaxes(secondary_y=True, showgrid=False, **y2_options)
    if spec.equal_axes:
        figure.update_yaxes(scaleanchor="x", scaleratio=1)


def _apply_layout(figure: go.Figure, spec: ChartSpec, selection: Mapping[str, str]) -> None:
    subtitle = ", ".join(f"{name} = {value}" for name, value in selection.items())
    title = spec.title + (f"<br><sup>{subtitle}</sup>" if subtitle else "")
    entries = sum(1 for trace in figure.data if getattr(trace, "showlegend", False) and trace.name)
    layout: dict[str, Any] = {
        "template": "plotly_white",
        "paper_bgcolor": "#FFFFFF",
        "plot_bgcolor": "#FFFFFF",
        "font": {"family": "Inter, sans-serif", "size": 13, "color": PALETTE["ink"]},
        "title": {
            "text": title,
            "font": {"family": "Manrope, sans-serif", "size": 16, "color": PALETTE["ink"]},
        },
        "margin": {"l": 60, "r": 24, "t": 56, "b": 48},
        "hovermode": "x unified" if spec.kind == "line" else "closest",
    }
    placement = spec.legend
    if placement == "auto":
        placement = "top" if entries <= 6 else "right"
    if placement == "none" or entries == 0:
        layout["showlegend"] = False
    elif placement == "top":
        layout["showlegend"] = True
        layout["legend"] = {
            "orientation": "h",
            "x": 0,
            "xanchor": "left",
            "y": 1.0,
            "yanchor": "bottom",
        }
    else:
        layout["showlegend"] = True
        layout["legend"] = {
            "orientation": "v",
            "x": 1.02,
            "xanchor": "left",
            "y": 1.0,
            "yanchor": "top",
        }
    figure.update_layout(**layout)
