"""Typed models of the API's resources.

These are the SDK's own pydantic models: field-for-field copies of the shapes in the interface
contract (the SDK never imports the analytics core). Every model ignores unknown fields, so a
newer server that adds a field does not break an older SDK.
"""

from __future__ import annotations

import textwrap
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

__all__ = [
    "Annotation",
    "Axis",
    "Band",
    "BoxSpec",
    "ChartSpec",
    "ColorEncoding",
    "ColumnInfo",
    "ColumnMapping",
    "ConnectionTest",
    "ConnectionsInfo",
    "DatasetStats",
    "DbColumnInfo",
    "DendrogramSpec",
    "DerivedInfo",
    "EventsMapping",
    "Facet",
    "Filter",
    "Health",
    "HeatmapSpec",
    "HistogramSpec",
    "Issue",
    "KeyInfo",
    "KeyLimits",
    "MappingSuggestion",
    "MappingValidation",
    "MatrixSpec",
    "ModuleInfo",
    "NamedConnection",
    "OperationInfo",
    "OperationInputs",
    "OperationOutputs",
    "Provenance",
    "RationaleItem",
    "RunError",
    "RunEvent",
    "SampleInfo",
    "Series",
    "SessionInfo",
    "TableColumn",
    "TableInfo",
    "TableMeta",
    "TableView",
    "Usage",
    "VersionInfo",
]


class Model(BaseModel):
    """Base of every SDK model: unknown fields from a newer server are ignored."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    def to_dict(self) -> dict[str, Any]:
        """Return the model as a JSON-safe dict."""
        return self.model_dump(mode="json", by_alias=True)


# --------------------------------------------------------------------------- meta


class Health(Model):
    """Answer of ``GET /v1/health``: liveness plus the versions the server runs."""

    status: str
    api_version: str
    core_version: str
    min_sdk_version: str | None = None


class VersionInfo(Model):
    """Answer of ``GET /v1/version``: versions, environment, build and enabled features."""

    api_version: str
    core_version: str
    min_sdk_version: str | None = None
    environment: str | None = None
    build: dict[str, Any] = Field(default_factory=dict)
    features: dict[str, Any] = Field(default_factory=dict)


class KeyLimits(Model):
    """Limits that apply to the calling API key (``None`` = the server did not say)."""

    max_sessions: int | None = None
    max_concurrent_runs: int | None = None
    max_upload_mb: float | None = None
    max_dataset_rows: int | None = None
    session_ttl_seconds: int | None = None
    session_max_ttl_seconds: int | None = None


class KeyInfo(Model):
    """Answer of ``GET /v1/me``: who the API key belongs to and its limits. Never the secret."""

    key_id: str
    key_name: str | None = None
    key_prefix: str | None = None
    org_id: str | None = None
    org_name: str | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None
    limits: KeyLimits = Field(default_factory=KeyLimits)


class Usage(Model):
    """Usage of the calling key over a period (``GET /v1/usage``)."""

    start: datetime | None = Field(default=None, alias="from")
    end: datetime | None = Field(default=None, alias="to")
    group_by: str = "day"
    totals: dict[str, Any] = Field(default_factory=dict)
    data: list[dict[str, Any]] = Field(default_factory=list)


class SampleInfo(Model):
    """A sample dataset shipped with the deployment (``GET /v1/samples``)."""

    name: str
    title: str | None = None
    summary: str | None = None
    """One line; ``description`` is the detail."""
    description: str | None = None
    rows: int | None = None
    columns: int | None = None
    kind: str = "timeseries"
    suggested_modules: list[str] = Field(default_factory=list)
    events_sample: str | None = None
    sector: str | None = None
    """Industry of the scenario of a built-in sample: ``rail``, ``airline`` or ``airport``."""
    source: str | None = None
    """``synthetic`` (generated) or ``demo`` for a built-in sample."""


class SessionInfo(Model):
    """A session as listed by ``Client.sessions()``."""

    id: str
    name: str | None = None
    state: str = "active"
    created_at: datetime | None = None
    last_active_at: datetime | None = None
    expires_at: datetime | None = None
    ttl_seconds: int | None = None
    metadata: dict[str, str] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
    storage_bytes: int | None = None


# ---------------------------------------------------------------- result envelope


class Issue(Model):
    """Something a careful analyst should know: a validation error, a warning or a note.

    ``severity`` is ``error``, ``warning`` or ``info``; ``code`` is a stable snake_case
    identifier; ``message`` is one plain-language sentence. ``field`` / ``column`` /
    ``equipment_id`` say what the issue concerns when that is known.
    """

    severity: str
    code: str
    message: str
    field: str | None = None
    column: str | None = None
    equipment_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)

    def __str__(self) -> str:
        where = self.field or self.column or self.equipment_id
        suffix = f" [{where}]" if where else ""
        return f"{self.severity}: {self.message} ({self.code}){suffix}"


class Provenance(Model):
    """Everything needed to reproduce a result: resolved config, seed, data fingerprint, versions."""

    module: str
    operation: str
    requested_config: dict[str, Any] = Field(default_factory=dict)
    config: dict[str, Any] = Field(default_factory=dict)
    seed: int = 42
    data_fingerprint: str = ""
    dataset_name: str = ""
    core_version: str = ""
    library_versions: dict[str, str] = Field(default_factory=dict)
    python_version: str = ""
    platform: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float | None = None


class RationaleItem(Model):
    """Why ``suggest_config`` chose ``value`` for ``field``, citing the data fact it used."""

    field: str
    value: Any = None
    reason: str = ""


class TableMeta(Model):
    """Name, row count, columns and description of one result table (rows are fetched on demand)."""

    name: str
    rows: int | None = None
    columns: list[dict[str, Any]] = Field(default_factory=list)
    description: str | None = None


class DerivedInfo(Model):
    """A derived dataset a run produced; ``saved_dataset_id`` is set once it has been saved."""

    name: str
    role: str | None = None
    description: str | None = None
    rows: int | None = None
    columns: list[dict[str, Any]] = Field(default_factory=list)
    saved_dataset_id: str | None = None


class RunError(Model):
    """Why a run failed: stable ``code``, plain-language ``message`` and structured ``details``."""

    code: str
    message: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class RunEvent(Model):
    """One event of a run's progress stream.

    ``event`` is ``state``, ``progress`` or ``warning``. ``state`` events carry ``state`` (and
    ``error`` when failed); ``progress`` events carry ``progress`` (0..1) and ``message``;
    ``warning`` events carry ``issue``.
    """

    event: str
    seq: int | None = None
    run_id: str | None = None
    at: datetime | None = None
    state: str | None = None
    progress: float | None = None
    message: str | None = None
    queue_position: int | None = None
    duration_seconds: float | None = None
    issue: Issue | None = None
    error: RunError | None = None

    @property
    def terminal(self) -> bool:
        """Whether this event ends the run (``succeeded``, ``failed`` or ``cancelled``)."""
        return self.event == "state" and self.state in ("succeeded", "failed", "cancelled")


# ----------------------------------------------------------------------- mappings


class ColumnMapping(Model):
    """How raw columns map onto the canonical timeseries frame. Column names are RAW names.

    ``timestamp_format`` is a strptime pattern, ``"iso8601"``, ``"epoch_s"``, ``"epoch_ms"`` or
    ``None`` (auto-detect). ``equipment_id=None`` means a single-asset dataset.
    ``features=None`` means every numeric column that has no other role.
    """

    timestamp: str
    timestamp_format: str | None = None
    timezone: str | None = None
    equipment_id: str | None = None
    features: list[str] | None = None
    cycle: str | None = None
    context: list[str] = Field(default_factory=list)
    ignore: list[str] = Field(default_factory=list)
    deduplicate: Literal["first", "last", "none"] = "first"


class EventsMapping(Model):
    """How raw columns of an events file map onto equipment, event time, type and id."""

    timestamp: str
    timestamp_format: str | None = None
    timezone: str | None = None
    equipment_id: str | None = None
    event_type: str | None = None
    event_id: str | None = None


class MappingSuggestion(Model):
    """The server's proposed mapping with a confidence (0..1), reasons and alternatives per role."""

    mapping: dict[str, Any]
    confidence: dict[str, float] = Field(default_factory=dict)
    reasons: dict[str, list[str]] = Field(default_factory=dict)
    alternatives: dict[str, list[str]] = Field(default_factory=dict)

    def __str__(self) -> str:
        lines = ["Suggested mapping:"]
        for role, column in self.mapping.items():
            confidence = self.confidence.get(role)
            shown = f"  {role} = {column!r}"
            if confidence is not None:
                shown += f"  (confidence {confidence:.2f})"
            lines.append(shown)
            lines.extend(f"      - {reason}" for reason in self.reasons.get(role, []))
            if self.alternatives.get(role):
                lines.append(f"      alternatives: {', '.join(self.alternatives[role])}")
        return "\n".join(lines)


class MappingValidation(Model):
    """Dry-run outcome of a mapping: ``ok``, the canonicalisation ``report`` and any ``issues``."""

    ok: bool
    report: dict[str, Any] | None = None
    issues: list[Issue] = Field(default_factory=list)


class ColumnInfo(Model):
    """One column of a dataset: raw name and dtype, its role and its canonical name."""

    name: str
    dtype: str | None = None
    role: str | None = None
    canonical_name: str | None = None
    non_null: int | None = None
    distinct: int | None = None


class DatasetStats(Model):
    """Per-column and per-equipment statistics of a dataset (``Dataset.stats()``)."""

    dataset_id: str
    view: str = "canonical"
    rows: int = 0
    columns: list[dict[str, Any]] = Field(default_factory=list)
    equipment: list[dict[str, Any]] = Field(default_factory=list)
    equipment_truncated: bool = False


# --------------------------------------------------------------------- connectors


class NamedConnection(Model):
    """A database connection pre-registered by the deployment's operator."""

    id: str
    name: str
    driver: str
    description: str | None = None


class ConnectionsInfo(Model):
    """What database access this key has: named connections and the user-connection policy."""

    user_connections_enabled: bool = False
    allowed_drivers: list[str] = Field(default_factory=list)
    named: list[NamedConnection] = Field(default_factory=list)


class ConnectionTest(Model):
    """Outcome of ``Connection.test()``. ``ok=False`` carries the reason in ``error``."""

    ok: bool
    latency_ms: float | None = None
    server_version: str | None = None
    error: dict[str, Any] | None = None


class TableInfo(Model):
    """A table or view visible through a connection."""

    table_schema: str | None = Field(default=None, alias="schema")
    name: str
    type: str = "table"


class DbColumnInfo(Model):
    """A column of a database table: database type and the dtype it will load as."""

    name: str
    db_type: str | None = None
    dtype: str | None = None
    nullable: bool | None = None


# ------------------------------------------------------------------------ modules


class OperationInputs(Model):
    """What an operation needs besides its config: events, a derived role, extra inputs."""

    events: str = "unused"
    requires_role: str | None = None
    requires_columns: list[str] = Field(default_factory=list)
    accepts_roles: list[str] = Field(default_factory=list)
    extra: list[Any] = Field(default_factory=list)
    min_rows: int | None = None
    notes: str = ""


class OperationOutputs(Model):
    """What an operation returns: summary keys, tables, charts, derived datasets, artifacts."""

    summary: list[dict[str, Any]] = Field(default_factory=list)
    tables: list[dict[str, Any]] = Field(default_factory=list)
    charts: list[dict[str, Any]] = Field(default_factory=list)
    derived: list[dict[str, Any]] = Field(default_factory=list)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("artifacts", mode="before")
    @classmethod
    def _artifact_names(cls, value: Any) -> Any:
        """The server lists artifacts as plain file names; keep them as ``{"name": ...}``."""
        if isinstance(value, list):
            return [{"name": item} if isinstance(item, str) else item for item in value]
        return value


class OperationInfo(Model):
    """One operation of a module as described by the server (``GET /v1/modules``).

    ``config_schema`` is the JSON schema of the operation's config, ``default_config`` its
    defaults, ``guidance`` plain-language advice on when and how to use it.
    """

    id: str
    title: str = ""
    description: str = ""
    guidance: str = ""
    stability: str = "stable"
    typical_runtime: str | None = None
    requires_extra: str | None = None
    available: bool = True
    inputs: OperationInputs = Field(default_factory=OperationInputs)
    config_schema: dict[str, Any] = Field(default_factory=dict)
    default_config: dict[str, Any] = Field(default_factory=dict)
    outputs: OperationOutputs = Field(default_factory=OperationOutputs)

    def fields(self) -> list[dict[str, Any]]:
        """Return the config fields in declaration order.

        Each entry has ``name``, ``type``, ``default``, ``description``, and, when the schema
        states them, ``enum``, ``minimum``, ``maximum``, ``nullable``, ``auto`` (what ``null``
        means), ``unit`` and ``advanced``.
        """
        properties = self.config_schema.get("properties") or {}
        ordered = sorted(
            properties.items(), key=lambda item: (item[1].get("x-ui-order", 10**6), item[0])
        )
        out: list[dict[str, Any]] = []
        for name, schema in ordered:
            entry: dict[str, Any] = {
                "name": name,
                "type": _schema_type(schema),
                "default": self.default_config.get(name, schema.get("default")),
                "description": schema.get("description") or schema.get("title") or "",
            }
            for source, target in (
                ("enum", "enum"),
                ("minimum", "minimum"),
                ("maximum", "maximum"),
                ("exclusiveMinimum", "exclusive_minimum"),
                ("exclusiveMaximum", "exclusive_maximum"),
                ("x-nullable", "nullable"),
                ("x-auto", "auto"),
                ("x-ui-unit", "unit"),
            ):
                if source in schema:
                    entry[target] = schema[source]
            if schema.get("x-ui-advanced") or schema.get("x-ui-group") == "advanced":
                entry["advanced"] = True
            out.append(entry)
        return out

    def describe(self, module: str | None = None) -> str:
        """Return a readable description: purpose, guidance, inputs, config fields, outputs."""
        name = f"{module}.{self.id}" if module else self.id
        lines = [f"{name} — {self.title}".rstrip(" —")]
        flags = []
        if self.stability != "stable":
            flags.append(self.stability)
        if self.typical_runtime:
            flags.append(f"typical runtime: {self.typical_runtime}")
        if not self.available:
            flags.append(f"NOT AVAILABLE in this deployment (needs extra {self.requires_extra!r})")
        if flags:
            lines.append(f"  [{'; '.join(flags)}]")
        lines.extend(_wrapped(self.description))
        if self.guidance:
            lines.append("")
            lines.append("Guidance:")
            lines.extend(_wrapped(self.guidance))
        lines.append("")
        lines.append("Inputs:")
        lines.append(f"  events: {self.inputs.events}")
        if self.inputs.requires_role:
            lines.append(f"  needs a dataset with derived role: {self.inputs.requires_role}")
        if self.inputs.requires_columns:
            lines.append(f"  needs columns: {', '.join(self.inputs.requires_columns)}")
        if self.inputs.extra:
            lines.append(
                f"  extra inputs: {', '.join(_extra_name(item) for item in self.inputs.extra)}"
            )
        if self.inputs.min_rows:
            lines.append(f"  minimum rows: {self.inputs.min_rows}")
        if self.inputs.notes:
            lines.extend(_wrapped(self.inputs.notes))
        lines.append("")
        lines.append("Config fields (name: type = default):")
        fields = self.fields()
        if not fields:
            lines.append("  (none)")
        for entry in fields:
            head = f"  {entry['name']}: {entry['type']} = {entry['default']!r}"
            notes = []
            if "enum" in entry:
                notes.append("one of " + ", ".join(repr(value) for value in entry["enum"]))
            bounds = _bounds(entry)
            if bounds:
                notes.append(bounds)
            if entry.get("unit"):
                notes.append(f"unit: {entry['unit']}")
            if entry.get("auto"):
                notes.append(f"null = {entry['auto']}")
            if entry.get("advanced"):
                notes.append("advanced")
            if notes:
                head += f"  ({'; '.join(notes)})"
            lines.append(head)
            lines.extend(_wrapped(entry["description"], indent="      "))
        for label, items, key in (
            ("Summary keys", self.outputs.summary, "name"),
            ("Tables", self.outputs.tables, "name"),
            ("Charts", self.outputs.charts, "id"),
            ("Derived datasets", self.outputs.derived, "name"),
            ("Artifacts", self.outputs.artifacts, "name"),
        ):
            if not items:
                continue
            lines.append("")
            lines.append(f"{label}:")
            for item in items:
                text = item.get("description") or item.get("title") or ""
                lines.append(f"  {item.get(key)}" + (f" — {text}" if text else ""))
        return "\n".join(lines)


class ModuleInfo(Model):
    """One analytics module and its operations as described by the server."""

    id: str
    title: str = ""
    description: str = ""
    guidance: str = ""
    lifecycle_stage: str | None = None
    order: int | None = None
    available: bool = True
    operations: list[OperationInfo] = Field(default_factory=list)

    @property
    def operation_ids(self) -> list[str]:
        """Operation ids in the server's order."""
        return [operation.id for operation in self.operations]

    def operation(self, operation: str) -> OperationInfo:
        """Return one operation, or raise ``KeyError`` naming the operations that exist."""
        for candidate in self.operations:
            if candidate.id == operation:
                return candidate
        raise KeyError(
            f"Module {self.id!r} has no operation {operation!r}. "
            f"Operations: {', '.join(self.operation_ids) or '(none)'}."
        )

    def describe(self) -> str:
        """Return a readable overview of the module and a one-line summary of each operation."""
        lines = [f"{self.id} — {self.title}".rstrip(" —")]
        if self.lifecycle_stage:
            lines.append(f"  [lifecycle stage: {self.lifecycle_stage}]")
        lines.extend(_wrapped(self.description))
        if self.guidance:
            lines.append("")
            lines.append("Guidance:")
            lines.extend(_wrapped(self.guidance))
        lines.append("")
        lines.append("Operations:")
        for operation in self.operations:
            marks = []
            if operation.stability != "stable":
                marks.append(operation.stability)
            if not operation.available:
                marks.append("not available")
            mark = f" [{', '.join(marks)}]" if marks else ""
            lines.append(f"  {operation.id}{mark} — {operation.description or operation.title}")
        return "\n".join(lines)


def _schema_type(schema: dict[str, Any]) -> str:
    kind = str(schema.get("type") or "any")
    if kind == "array":
        items = schema.get("items")
        inner = _schema_type(items) if isinstance(items, dict) else "any"
        kind = f"list[{inner}]"
    if schema.get("x-nullable"):
        kind += " | null"
    return kind


def _bounds(entry: dict[str, Any]) -> str:
    parts = []
    if "minimum" in entry:
        parts.append(f">= {entry['minimum']}")
    if "exclusive_minimum" in entry:
        parts.append(f"> {entry['exclusive_minimum']}")
    if "maximum" in entry:
        parts.append(f"<= {entry['maximum']}")
    if "exclusive_maximum" in entry:
        parts.append(f"< {entry['exclusive_maximum']}")
    return ", ".join(parts)


def _extra_name(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("name") or item)
    return str(item)


def _wrapped(text: str, indent: str = "  ") -> list[str]:
    if not text:
        return []
    return textwrap.wrap(text, width=96, initial_indent=indent, subsequent_indent=indent)


# ---------------------------------------------------------------------- ChartSpec

Color = str
Dash = Literal["solid", "dash", "dot", "dashdot"]
ChartKind = Literal[
    "line",
    "scatter",
    "scatter3d",
    "bar",
    "box",
    "heatmap",
    "dendrogram",
    "histogram",
    "confusion_matrix",
    "table",
]


class Filter(Model):
    """A row filter: ``field op value`` (ops: eq, ne, in, gt, ge, lt, le, is_null, not_null)."""

    field: str
    op: str = "eq"
    value: Any = None


class Axis(Model):
    """One axis: source column, title, scale type, range, direction, tick format, category order."""

    field: str | None = None
    title: str | None = None
    type: Literal["linear", "log", "time", "category"] = "linear"
    range: list[float | str | None] | None = None
    reversed: bool = False
    format: str | None = None
    categories: list[str] | None = None


class Facet(Model):
    """A column that splits the chart: one value at a time (select/tabs) or small multiples (grid)."""

    field: str
    mode: Literal["select", "tabs", "grid"] = "select"
    title: str | None = None
    columns: int = 2
    default: str | None = None


class Series(Model):
    """One line/marker/bar series: the y column plus its style."""

    y: str
    name: str | None = None
    x: str | None = None
    table: str | None = None
    filter: list[Filter] = Field(default_factory=list)
    mode: Literal["lines", "markers", "lines+markers"] = "lines"
    color: Color | None = None
    dash: Dash = "solid"
    width: float = 2
    marker_size: float = 6
    marker_symbol: str = "circle"
    opacity: float = 1.0
    axis: Literal["y", "y2"] = "y"
    visible: bool | Literal["legendonly"] = True
    split_by: str | None = None


class Band(Model):
    """A shaded band between a lower and an upper column."""

    lower: str
    upper: str
    name: str | None = None
    table: str | None = None
    filter: list[Filter] = Field(default_factory=list)
    color: Color = "accent"
    opacity: float = 0.2
    split_by: str | None = None


class ColorEncoding(Model):
    """Colour points or bars by a column, categorically or on a continuous scale."""

    field: str
    type: Literal["categorical", "continuous"] = "categorical"
    options: list[str] = Field(default_factory=list)
    scale: str | None = None
    range: list[float | None] | None = None
    title: str | None = None
    category_colors: dict[str, Color] = Field(default_factory=dict)
    category_labels: dict[str, str] = Field(default_factory=dict)


class Annotation(Model):
    """A reference shape: literal (``x``/``y``…) or table-driven (one shape per row)."""

    type: Literal["hline", "vline", "hspan", "vspan", "circle", "text"]
    x: float | str | None = None
    y: float | None = None
    x0: float | str | None = None
    x1: float | str | None = None
    y0: float | None = None
    y1: float | None = None
    text: str | None = None
    table: str | None = None
    x_field: str | None = None
    y_field: str | None = None
    x0_field: str | None = None
    x1_field: str | None = None
    r_field: str | None = None
    text_field: str | None = None
    filter: list[Filter] = Field(default_factory=list)
    name: str | None = None
    label: str | None = None
    color: Color = "muted"
    dash: Dash = "solid"
    width: float = 1.5
    opacity: float = 1.0
    axis: Literal["y", "y2"] = "y"


class BoxSpec(Model):
    """Columns holding precomputed box statistics, one row per box."""

    group: str
    q1: str = "q1"
    median: str = "median"
    q3: str = "q3"
    lower: str = "lower_whisker"
    upper: str = "upper_whisker"
    mean: str | None = None
    outliers_table: str | None = None
    outliers_value: str = "value"
    color_by: str | None = None


class HeatmapSpec(Model):
    """Columns of a long table (one row per cell) and how to colour and order the matrix."""

    x: str
    y: str
    z: str
    scale: str = "sequential"
    z_range: list[float | None] | None = None
    annotate: bool = False
    z_format: str = ".2f"
    z_title: str | None = None
    x_order: Literal["table", "sorted"] = "table"
    y_order: Literal["table", "sorted"] = "table"
    max_annotated_cells: int = 900


class DendrogramSpec(Model):
    """Tables with precomputed dendrogram segments and leaves, orientation and cut-off line."""

    segments_table: str
    leaves_table: str
    orientation: Literal["left", "right", "top", "bottom"] = "right"
    cutoff: float | None = None
    cutoff_label: str | None = None


class HistogramSpec(Model):
    """Columns holding precomputed histogram bins."""

    left: str = "bin_left"
    right: str = "bin_right"
    count: str = "count"
    group_by: str | None = None


class MatrixSpec(Model):
    """Columns and label order of a confusion matrix held as a long table."""

    actual: str = "actual"
    predicted: str = "predicted"
    value: str = "count"
    actual_labels: list[str] = Field(default_factory=list)
    predicted_labels: list[str] = Field(default_factory=list)
    normalise: Literal["none", "row", "column"] = "none"


class TableColumn(Model):
    """One column of a table view: source field, header, format and alignment."""

    field: str
    title: str | None = None
    format: str | None = None
    align: Literal["left", "right", "center"] | None = None


class TableView(Model):
    """How a result table is shown: columns, sort order, page size and an optional badge column."""

    columns: list[TableColumn] = Field(default_factory=list)
    sort_by: str | None = None
    descending: bool = False
    page_size: int = 25
    badge_field: str | None = None
    badge_colors: dict[str, Color] = Field(default_factory=dict)


class ChartSpec(Model):
    """A chart described as data: which columns of which result tables go on which channel.

    A ChartSpec never embeds data. ``Result.plot`` (or ``plotting.render``) turns it into a
    plotly figure, following the same rules as the web app, so both draw the same chart.
    """

    id: str
    kind: ChartKind
    title: str = ""
    description: str | None = None
    table: str | None = None
    filter: list[Filter] = Field(default_factory=list)
    facet: list[Facet] = Field(default_factory=list)
    x: Axis | None = None
    y: Axis | None = None
    y2: Axis | None = None
    z: Axis | None = None
    series: list[Series] = Field(default_factory=list)
    bands: list[Band] = Field(default_factory=list)
    color: ColorEncoding | None = None
    size: str | None = None
    hover: list[str] = Field(default_factory=list)
    orientation: Literal["v", "h"] = "v"
    barmode: Literal["group", "stack", "relative", "overlay"] = "group"
    annotations: list[Annotation] = Field(default_factory=list)
    box: BoxSpec | None = None
    heatmap: HeatmapSpec | None = None
    dendrogram: DendrogramSpec | None = None
    histogram: HistogramSpec | None = None
    matrix: MatrixSpec | None = None
    table_view: TableView | None = None
    legend: Literal["auto", "top", "right", "none"] = "auto"
    height: int = 420
    equal_axes: bool = False
    splom: list[str] | None = None

    def table_names(self) -> list[str]:
        """Return every result table this chart reads, default table first, without duplicates."""
        names: list[str | None] = [self.table]
        names.extend(series.table for series in self.series)
        names.extend(band.table for band in self.bands)
        names.extend(annotation.table for annotation in self.annotations)
        if self.box is not None:
            names.append(self.box.outliers_table)
        if self.dendrogram is not None:
            names.extend([self.dendrogram.segments_table, self.dendrogram.leaves_table])
        seen: list[str] = []
        for name in names:
            if name and name not in seen:
                seen.append(name)
        return seen
