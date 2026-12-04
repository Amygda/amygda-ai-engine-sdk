"""Small shared helpers: the ``UNSET`` sentinel, timestamps and DataFrame conversions."""

from __future__ import annotations

import enum
import io
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SUPPORTED_UPLOAD_SUFFIXES: Final = (".csv", ".csv.gz", ".parquet")


class Unset(enum.Enum):
    """Type of :data:`UNSET`: "the caller did not pass this argument"."""

    UNSET = "UNSET"

    def __repr__(self) -> str:
        return "UNSET"

    def __bool__(self) -> bool:
        return False


#: Default of ``events=`` arguments: use the dataset's linked events. Different from ``None``,
#: which means "run without events".
UNSET: Final = Unset.UNSET


def to_iso(value: Any) -> str | None:
    """Render a timestamp-like value as ISO-8601 UTC with a ``Z`` suffix (``None`` stays ``None``).

    Strings are passed through untouched; naive datetimes are taken as UTC.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value
    stamp = pd.Timestamp(value)
    stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
    text: str = stamp.isoformat().replace("+00:00", "Z")
    return text


def parse_time(value: Any) -> datetime | None:
    """Parse an API timestamp into an aware UTC ``datetime`` (``None`` stays ``None``)."""
    if value is None or isinstance(value, datetime):
        return value
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)  # noqa: UP017


def frame_from_table_json(payload: dict[str, Any]) -> pd.DataFrame:
    """Turn the API's table JSON into a DataFrame with proper dtypes.

    ``datetime`` columns become UTC-naive ``datetime64[ns]`` (the same as a Parquet download),
    ``int`` columns with nulls become nullable ``Int64``, ``bool`` columns with nulls become
    ``boolean``, ``float`` nulls are ``NaN`` and string nulls are ``None``. Both the row form
    (``rows``) and the columnar form (``data``) are accepted.
    """
    columns = payload.get("columns") or []
    names = [str(column["name"]) for column in columns]
    if isinstance(payload.get("data"), dict):
        frame = pd.DataFrame({name: list(payload["data"].get(name, [])) for name in names})
    else:
        frame = pd.DataFrame(payload.get("rows") or [], columns=names)
    for column in columns:
        name, dtype = str(column["name"]), column.get("dtype")
        values = frame[name]
        if dtype == "datetime":
            frame[name] = (
                pd.to_datetime(values, utc=True, format="ISO8601")
                .dt.tz_localize(None)
                .astype("datetime64[ns]")
            )
        elif dtype == "int":
            frame[name] = values.astype("Int64") if values.isna().any() else values.astype("int64")
        elif dtype == "float":
            frame[name] = pd.to_numeric(values, errors="coerce").astype("float64")
        elif dtype == "bool":
            frame[name] = values.astype("boolean") if values.isna().any() else values.astype(bool)
        else:
            frame[name] = values.astype(object).where(values.notna(), None)
    return frame


def frame_from_parquet(content: bytes) -> pd.DataFrame:
    """Read Parquet bytes into a DataFrame with a plain ``RangeIndex``."""
    frame: pd.DataFrame = pq.read_table(io.BytesIO(content)).to_pandas()
    return frame.reset_index(drop=True)


def frame_to_parquet(frame: pd.DataFrame) -> bytes:
    """Serialise a DataFrame for upload, following ``sdk.md`` §4.2 "Upload behaviour".

    The index is dropped, except a ``DatetimeIndex``, which becomes a ``timestamp`` column
    (when the frame already has a ``timestamp`` column the index is dropped like any other).
    Column names are rendered as strings; ``object`` columns holding values of mixed types and
    categorical columns are cast to string; timezone-aware datetimes are kept as they are.
    """
    if isinstance(frame.columns, pd.MultiIndex):
        raise ValueError("Cannot upload a DataFrame with MultiIndex columns; flatten them first.")
    data = frame.copy()
    data.columns = [str(column) for column in data.columns]
    duplicated = sorted({name for name in data.columns if list(data.columns).count(name) > 1})
    if duplicated:
        raise ValueError(f"Cannot upload a DataFrame with duplicate column names: {duplicated}.")
    if isinstance(data.index, pd.DatetimeIndex) and "timestamp" not in data.columns:
        data = data.rename_axis("timestamp").reset_index()
    else:
        data = data.reset_index(drop=True)
    for name in data.columns:
        column = data[name]
        if isinstance(column.dtype, pd.CategoricalDtype):
            column = column.astype(object)
        if column.dtype == object and pd.api.types.infer_dtype(column, skipna=True) not in (
            "string",
            "empty",
            "boolean",
            "integer",
            "floating",
            "datetime",
            "datetime64",
            "date",
        ):
            column = column.map(lambda value: None if _is_missing(value) else str(value))
        data[name] = column
    sink = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(data, preserve_index=False), sink)
    return sink.getvalue()


def _is_missing(value: Any) -> bool:
    return (
        value is None
        or value is pd.NA
        or value is pd.NaT
        or (isinstance(value, float) and value != value)
    )


def upload_suffix(path: Path) -> str | None:
    """Return the supported upload suffix of ``path`` (``.csv``, ``.csv.gz``, ``.parquet``) or ``None``."""
    lowered = path.name.lower()
    for suffix in sorted(SUPPORTED_UPLOAD_SUFFIXES, key=len, reverse=True):
        if lowered.endswith(suffix):
            return suffix
    return None


def as_path(value: str | os.PathLike[str]) -> Path:
    """Expand ``~`` and return a ``Path``."""
    return Path(os.fspath(value)).expanduser()
