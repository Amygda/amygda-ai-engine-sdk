"""Dataset and database-connection handles.

A ``Dataset`` is a table living in a session on the server; the object here is a handle
with its metadata and methods to map its columns, look at it and download it. A
``Connection`` is a read-only database connection from which datasets can be loaded.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import pandas as pd

from amygda_ai_engine_sdk._http import new_idempotency_key
from amygda_ai_engine_sdk._util import (
    as_path,
    frame_from_parquet,
    frame_from_table_json,
    parse_time,
    to_iso,
)
from amygda_ai_engine_sdk.errors import DatasetFailed, DatasetTimeout, NotFoundError
from amygda_ai_engine_sdk.models import (
    ColumnInfo,
    ColumnMapping,
    ConnectionTest,
    DatasetStats,
    DbColumnInfo,
    EventsMapping,
    MappingSuggestion,
    MappingValidation,
    TableInfo,
)

if TYPE_CHECKING:
    from amygda_ai_engine_sdk.session import Session

__all__ = ["Connection", "Dataset"]

_WAIT_POLL_SECONDS = 1.0
_WAIT_POLL_MAX_SECONDS = 5.0


class Dataset:
    """Handle of a dataset in a session.

    Attributes:
        id: ``ds_…`` id.
        name: name, unique in the session.
        kind: ``"timeseries"`` or ``"events"``.
        origin: ``"upload"``, ``"connector"``, ``"sample"`` or ``"derived"``.
        state: ``"loading"``, ``"ready"`` or ``"failed"``.
        rows: number of raw rows.
        columns: raw columns with dtype, role and canonical name (empty on handles that came
            from ``session.datasets()``; call ``refresh``).
        mapping: the stored (or suggested) column mapping.
        mapping_state: ``"unmapped"``, ``"suggested"`` or ``"confirmed"``. Analytics need
            ``"confirmed"``.
        features: numeric feature columns of the mapped dataset.
        equipment_ids: equipment ids present (at most 1000; use ``values`` for more).
        time_range: first and last timestamp, or ``None`` before mapping.
        fingerprint: hash of the mapped data, recorded in the provenance of every result.
        derived_role: for derived datasets, what they contain (``change_scores``,
            ``state_labels``…); operations that need a role check this.
        error: ``{"code", "message"}`` when ``state == "failed"``.
        source: where the data came from (file name and format, or connection and table).
        raw: the full resource as returned by the API.
    """

    def __init__(self, session: Session, data: dict[str, Any]) -> None:
        self._session = session
        self._http = session._http
        self.id: str = str(data["id"])
        self.name: str = ""
        self.kind: str = "timeseries"
        self.origin: str = "upload"
        self.state: str = "ready"
        self.rows: int = 0
        self.columns: list[ColumnInfo] = []
        self.mapping: dict[str, Any] | None = None
        self.mapping_state: str = "unmapped"
        self.features: list[str] = []
        self.equipment_ids: list[str] = []
        self.time_range: tuple[datetime, datetime] | None = None
        self.fingerprint: str | None = None
        self.derived_role: str | None = None
        self.events_dataset_id: str | None = None
        self.error: dict[str, Any] | None = None
        self.source: dict[str, Any] = {}
        self.raw: dict[str, Any] = {}
        self._apply(data)

    def _apply(self, data: dict[str, Any]) -> Dataset:
        self.raw = dict(data)
        self.name = str(data.get("name") or "")
        self.kind = str(data.get("kind") or "timeseries")
        self.origin = str(data.get("origin") or "upload")
        self.state = str(data.get("state") or "ready")
        self.rows = int(data.get("rows") or 0)
        self.columns = [ColumnInfo.model_validate(item) for item in data.get("columns") or []]
        self.mapping = data.get("mapping")
        self.mapping_state = str(data.get("mapping_state") or "unmapped")
        canonical = data.get("canonical") or {}
        self.features = list(canonical.get("features") or [])
        self.equipment_ids = [str(value) for value in canonical.get("equipment_ids") or []]
        start, end = parse_time(canonical.get("time_start")), parse_time(canonical.get("time_end"))
        self.time_range = (start, end) if start is not None and end is not None else None
        self.fingerprint = canonical.get("fingerprint")
        self.derived_role = data.get("derived_role")
        self.events_dataset_id = data.get("events_dataset_id")
        self.error = data.get("error")
        self.source = dict(data.get("source") or {})
        return self

    @property
    def _path(self) -> str:
        return f"{self._session._path}/datasets/{self.id}"

    @property
    def events(self) -> Dataset | None:
        """The events dataset linked to this one (fetched on access), or ``None``."""
        if self.events_dataset_id is None:
            return None
        payload = self._http.get_json(f"{self._session._path}/datasets/{self.events_dataset_id}")
        return Dataset(self._session, payload)

    def __repr__(self) -> str:
        return (
            f"Dataset(id={self.id!r}, name={self.name!r}, kind={self.kind!r}, rows={self.rows}, "
            f"state={self.state!r}, mapping_state={self.mapping_state!r})"
        )

    # ---------------------------------------------------------------- lifecycle

    def refresh(self) -> Dataset:
        """Re-read the dataset from the server (state, columns, mapping) and return it."""
        return self._apply(self._http.get_json(self._path))

    def wait(self, timeout: float = 600.0) -> Dataset:
        """Block until a loading dataset is ready (loads from a database run in the background).

        Raises:
            DatasetFailed: the load failed; ``.code`` and ``.message`` say why.
            DatasetTimeout: still loading after ``timeout`` seconds.
        """
        deadline = self._http.clock() + timeout
        delay = _WAIT_POLL_SECONDS
        while True:
            if self.state == "ready":
                return self
            if self.state == "failed":
                error = self.error or {}
                raise DatasetFailed(
                    self, str(error.get("code") or "failed"), str(error.get("message") or "")
                )
            if self._http.clock() >= deadline:
                raise DatasetTimeout(self, timeout)
            self._http.sleep(delay)
            delay = min(delay * 1.5, _WAIT_POLL_MAX_SECONDS)
            self.refresh()

    def delete(self) -> None:
        """Delete the dataset. Runs that used it keep their results."""
        try:
            self._http.request("DELETE", self._path)
        except NotFoundError:
            return

    # ------------------------------------------------------------------ mapping

    def suggest_mapping(self) -> MappingSuggestion:
        """Return the server's proposed mapping with confidence and reasons per role.

        ``print(dataset.suggest_mapping())`` gives a readable summary.
        """
        return MappingSuggestion.model_validate(
            self._http.get_json(f"{self._path}/mapping/suggest")
        )

    def validate_mapping(
        self, mapping: dict[str, Any] | ColumnMapping | EventsMapping | None = None, **fields: Any
    ) -> MappingValidation:
        """Dry-run a mapping: nothing is stored.

        Args:
            mapping: a full mapping; ``**fields`` are merged on top (or used alone).

        Returns:
            ``ok``, the canonicalisation ``report`` (rows kept, duplicates dropped…) and ``issues``.
        """
        body = {**_mapping_dict(mapping), **fields}
        response = self._http.request("POST", f"{self._path}/mapping/validate", json_body=body)
        return MappingValidation.model_validate(response.json())

    def set_mapping(
        self, mapping: dict[str, Any] | ColumnMapping | EventsMapping | None = None, **fields: Any
    ) -> Dataset:
        """Store the column mapping and confirm it.

        ``set_mapping(mapping)`` replaces the whole mapping; ``set_mapping(timestamp="ts",
        equipment_id="asset")`` changes only those fields, on top of the current (or
        suggested) mapping. Column names are the raw names of the uploaded table.

        Raises:
            ValidationError: a column is missing or the timestamps cannot be parsed
                (``error.details`` has the reason and sample failures).
        """
        if mapping is not None:
            body = {**_mapping_dict(mapping), **fields}
            response = self._http.request("PUT", f"{self._path}/mapping", json_body=body)
        else:
            response = self._http.request("PATCH", f"{self._path}/mapping", json_body=fields)
        return self._apply(response.json())

    def link_events(self, events: Dataset | str | None) -> Dataset:
        """Link an events dataset (every run on this dataset then uses it); ``None`` unlinks."""
        events_id = events.id if isinstance(events, Dataset) else events
        response = self._http.request(
            "PATCH", self._path, json_body={"events_dataset_id": events_id}
        )
        return self._apply(response.json())

    def rename(self, name: str) -> Dataset:
        """Rename the dataset (names are unique in a session)."""
        return self._apply(self._http.request("PATCH", self._path, json_body={"name": name}).json())

    # --------------------------------------------------------------------- data

    def preview(self, n: int = 100, *, view: str | None = None) -> pd.DataFrame:
        """Return the first ``n`` rows as a DataFrame.

        Args:
            n: number of rows (the server caps it, by default at 1000).
            view: ``"raw"`` (as uploaded) or ``"canonical"`` (after mapping). Default:
                canonical when mapped, else raw.
        """
        payload = self._http.get_json(f"{self._path}/preview", params={"limit": n, "view": view})
        return frame_from_table_json(payload)

    def stats(self) -> DatasetStats:
        """Return per-column statistics and per-equipment row counts and time ranges."""
        return DatasetStats.model_validate(self._http.get_json(f"{self._path}/stats"))

    def values(self, column: str, *, search: str | None = None, limit: int = 200) -> list[Any]:
        """Return the distinct values of a column (canonical name), sorted, optionally filtered."""
        params = {"column": column, "search": search, "limit": limit}
        return list(self._http.get_json(f"{self._path}/values", params=params).get("values", []))

    def series(
        self,
        equipment_id: str,
        features: list[str],
        *,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        max_points: int = 5000,
    ) -> pd.DataFrame:
        """Return the time series of up to 20 features of one equipment (decimated for plotting).

        The frame has a ``timestamp`` column and one column per feature. For the complete
        data use ``to_frame``.
        """
        params = {
            "equipment_id": equipment_id,
            "features": ",".join(features),
            "start": to_iso(start),
            "end": to_iso(end),
            "max_points": max_points,
        }
        return frame_from_table_json(self._http.get_json(f"{self._path}/series", params=params))

    def to_frame(self, *, view: str = "canonical") -> pd.DataFrame:
        """Download the whole dataset as a DataFrame.

        Args:
            view: ``"canonical"`` (mapped: ``equipment_id``, ``timestamp``, features) or
                ``"raw"`` (as uploaded).
        """
        content = self._http.download(
            f"{self._path}/download", params={"format": "parquet", "view": view}
        )
        assert isinstance(content, bytes)
        return frame_from_parquet(content)

    def download(
        self, path: str | os.PathLike[str], *, format: str = "parquet", view: str = "canonical"
    ) -> Path:
        """Download the dataset to a file (``format="parquet"`` or ``"csv"``) and return its path."""
        destination = as_path(path)
        self._http.download(
            f"{self._path}/download",
            params={"format": format, "view": view},
            destination=destination,
        )
        return destination


class Connection:
    """Handle of a read-only database connection.

    Attributes:
        id: ``con_…`` id, or ``named:<name>`` for a connection pre-registered by the operator.
        name: label.
        driver: ``postgresql``, ``mysql``, ``mssql`` or ``bigquery``.
        host, port, database, username: non-secret connection details (``None`` for named
            connections). The password is never returned by the API and never held here.
    """

    def __init__(self, session: Session, data: dict[str, Any]) -> None:
        self._session = session
        self._http = session._http
        self.id: str = str(data["id"])
        self.name: str = str(data.get("name") or "")
        self.driver: str = str(data.get("driver") or "")
        self.host: str | None = data.get("host")
        self.port: int | None = data.get("port")
        self.database: str | None = data.get("database")
        self.username: str | None = data.get("username")

    @property
    def _path(self) -> str:
        return f"{self._session._path}/connections/{self.id}"

    def __repr__(self) -> str:
        return f"Connection(id={self.id!r}, name={self.name!r}, driver={self.driver!r})"

    def test(self) -> ConnectionTest:
        """Try to connect. Always returns; ``ok=False`` carries the reason in ``error``."""
        return ConnectionTest.model_validate(
            self._http.request("POST", f"{self._path}/test").json()
        )

    def tables(self, schema: str | None = None) -> list[TableInfo]:
        """List the tables and views visible through the connection (at most 2000)."""
        payload = self._http.get_json(f"{self._path}/tables", params={"schema": schema})
        return [TableInfo.model_validate(item) for item in payload.get("data", [])]

    def columns(self, table: str, schema: str | None = None) -> list[DbColumnInfo]:
        """List the columns of a table with their database type and the dtype they load as."""
        payload = self._http.get_json(
            f"{self._path}/tables/{table}/columns", params={"schema": schema}
        )
        return [DbColumnInfo.model_validate(item) for item in payload.get("data", [])]

    def preview(
        self,
        table: str | None = None,
        query: str | None = None,
        limit: int = 100,
        *,
        schema: str | None = None,
    ) -> pd.DataFrame:
        """Return the first rows of a table, or of a single read-only ``SELECT`` query."""
        body = {"source": _source(table, query, schema, None), "limit": limit}
        response = self._http.request("POST", f"{self._path}/preview", json_body=body)
        return frame_from_table_json(response.json())

    def load(
        self,
        table: str | None = None,
        query: str | None = None,
        *,
        name: str | None = None,
        kind: str = "timeseries",
        schema: str | None = None,
        columns: list[str] | None = None,
        time_column: str | None = None,
        start: datetime | str | None = None,
        end: datetime | str | None = None,
        where: list[dict[str, Any]] | None = None,
        row_limit: int | None = None,
        mapping: dict[str, Any] | ColumnMapping | EventsMapping | Literal["auto"] | None = "auto",
        wait: bool = True,
        timeout: float = 600.0,
    ) -> Dataset:
        """Load a table (or the result of a ``SELECT``) into the session as a dataset.

        Args:
            table: table name; or give ``query``.
            query: one read-only ``SELECT`` statement (``time_column``/``where`` do not apply).
            name: dataset name (default: the table name).
            kind: ``"timeseries"`` or ``"events"``.
            schema: database schema of the table.
            columns: load only these columns.
            time_column: column to filter on with ``start`` and ``end``.
            start: load only rows from this time on.
            end: load only rows up to this time.
            where: extra filters: ``[{"column": "site", "op": "in", "value": ["a", "b"]}]``
                with ops ``eq, ne, in, gt, ge, lt, le``.
            row_limit: stop after this many rows (the server has its own cap).
            mapping: as in ``Session.upload``.
            wait: block until the load has finished (it runs in the background).
            timeout: seconds to wait when ``wait=True``.

        Raises:
            DatasetFailed: the database refused, the query was not read-only, or a limit was hit.
        """
        body: dict[str, Any] = {
            "connection_id": self.id,
            "name": name,
            "kind": kind,
            "source": _source(table, query, schema, columns),
        }
        if time_column is not None:
            body["time_filter"] = {
                "column": time_column,
                "start": to_iso(start),
                "end": to_iso(end),
            }
        elif start is not None or end is not None:
            raise ValueError("start/end need time_column=... to say which column they filter.")
        if where:
            body["where"] = where
        if row_limit is not None:
            body["row_limit"] = row_limit
        if mapping is not None:
            body["mapping"] = "auto" if mapping == "auto" else _mapping_dict(mapping)
        response = self._http.request(
            "POST",
            f"{self._session._path}/datasets/from-connector",
            json_body=body,
            headers={"Idempotency-Key": new_idempotency_key()},
            retry=True,
        )
        dataset = Dataset(self._session, response.json())
        return dataset.wait(timeout) if wait else dataset

    def delete(self) -> None:
        """Delete the connection; its stored credentials are destroyed."""
        try:
            self._http.request("DELETE", self._path)
        except NotFoundError:
            return


def _mapping_dict(mapping: dict[str, Any] | ColumnMapping | EventsMapping | None) -> dict[str, Any]:
    if mapping is None:
        return {}
    if isinstance(mapping, ColumnMapping | EventsMapping):
        return mapping.model_dump(mode="json")
    return dict(mapping)


def _source(
    table: str | None, query: str | None, schema: str | None, columns: list[str] | None
) -> dict[str, Any]:
    if (table is None) == (query is None):
        raise ValueError("Give exactly one of table=... or query=....")
    if query is not None:
        if schema is not None or columns is not None:
            raise ValueError("schema/columns apply to table=..., not to query=....")
        return {"query": query}
    source: dict[str, Any] = {"table": table}
    if schema is not None:
        source["schema"] = schema
    if columns is not None:
        source["columns"] = columns
    return source
