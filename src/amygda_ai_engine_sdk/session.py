"""Sessions and the module namespaces generated from the API's module list.

A ``Session`` is a private, temporary workspace on the server: datasets are loaded into
it once, runs are started against them, and deleting the session deletes everything. Each
analytics module of the connected API appears as an attribute (``session.change_detection``)
whose methods are the module's operations (``.tune(dataset, objective="recall")``).
"""

from __future__ import annotations

import io
import json
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Any, Literal, cast

import pandas as pd

from amygda_ai_engine_sdk._http import UPLOAD_TIMEOUT, new_idempotency_key
from amygda_ai_engine_sdk._util import (
    SUPPORTED_UPLOAD_SUFFIXES,
    UNSET,
    Unset,
    as_path,
    frame_to_parquet,
    parse_time,
    upload_suffix,
)
from amygda_ai_engine_sdk.datasets import Connection, Dataset
from amygda_ai_engine_sdk.errors import ConfigurationError, NotFoundError
from amygda_ai_engine_sdk.models import (
    ColumnMapping,
    ConnectionsInfo,
    EventsMapping,
    ModuleInfo,
    OperationInfo,
)
from amygda_ai_engine_sdk.runs import (
    DerivedInput,
    ProgressArg,
    Result,
    Run,
    Suggestion,
    Validation,
)

if TYPE_CHECKING:
    from amygda_ai_engine_sdk.client import Client
    from amygda_ai_engine_sdk.modules import (
        ChangeDetection,
        DataUnderstanding,
        Explainability,
        FeatureIntelligence,
        PatternSearch,
        PrognosticsRct,
        PrognosticsRul,
        StateMapping,
        Trendability,
    )

__all__ = ["ModuleNamespace", "PrognosticsNamespace", "Session"]

MappingArg = dict[str, Any] | ColumnMapping | EventsMapping | Literal["auto"] | None
DatasetRef = Dataset | str
_URL_DRIVERS = {
    "postgresql": "postgresql",
    "postgres": "postgresql",
    "mysql": "mysql",
    "mssql": "mssql",
    "bigquery": "bigquery",
}


class Session:
    """A workspace on the server holding datasets, database connections and runs.

    Create one with ``Client.session`` (deleted when closed) or re-attach with
    ``Client.get_session`` (kept when closed). Typical use::

        with client.session(name="rail review") as session:
            dataset = session.upload("rail.csv")              # or a DataFrame
            print(session.describe("change_detection", "tune"))
            suggestion = session.change_detection.suggest_config("tune", dataset)
            result = session.change_detection.tune(dataset, suggestion)
            result.table("changes")

    Attributes:
        id: ``ses_…`` id. Persist it to re-attach from another process.
        name: the label given at creation.
        expires_at: when the server will delete the session if it stays idle.
        keep: when ``False``, ``close`` (and leaving the ``with`` block) deletes the
            session on the server.
    """

    def __init__(self, client: Client, data: dict[str, Any], *, keep: bool) -> None:
        self._client = client
        self._http = client._http
        self.keep = keep
        self._closed = False
        self._namespaces: dict[str, ModuleNamespace] = {}
        self.id: str = str(data["id"])
        self.name: str | None = None
        self.expires_at: datetime | None = None
        self.created_at: datetime | None = None
        self.metadata: dict[str, str] = {}
        self.counts: dict[str, int] = {}
        self._apply(data)

    def _apply(self, data: dict[str, Any]) -> None:
        self.name = data.get("name")
        self.expires_at = parse_time(data.get("expires_at"))
        self.created_at = parse_time(data.get("created_at"))
        self.metadata = dict(data.get("metadata") or {})
        self.counts = dict(data.get("counts") or {})

    @property
    def client(self) -> Client:
        """The ``Client`` this session belongs to."""
        return self._client

    @property
    def _path(self) -> str:
        return f"/v1/sessions/{self.id}"

    # --------------------------------------------------------------- lifecycle

    def touch(self) -> Session:
        """Extend the session's expiry without doing anything else."""
        self._apply(self._http.request("POST", f"{self._path}/touch").json())
        return self

    def refresh(self) -> Session:
        """Re-read name, expiry and counts from the server."""
        self._apply(self._http.get_json(self._path))
        return self

    def close(self) -> None:
        """Finish with the session: delete it on the server unless ``keep`` is true.

        Safe to call more than once; a session that is already gone is not an error.
        """
        if self._closed:
            return
        self._closed = True
        if not self.keep:
            self._delete()

    def delete(self) -> None:
        """Delete the session and everything in it now, whatever ``keep`` says."""
        self._closed = True
        self._delete()

    def _delete(self) -> None:
        try:
            self._http.request("DELETE", self._path)
        except NotFoundError:
            return

    def __enter__(self) -> Session:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"Session(id={self.id!r}, name={self.name!r}, keep={self.keep})"

    # -------------------------------------------------------------------- data

    def upload(
        self,
        data: pd.DataFrame | str | os.PathLike[str],
        *,
        name: str | None = None,
        mapping: MappingArg = "auto",
        events: Dataset | str | None = None,
        csv_options: dict[str, Any] | None = None,
    ) -> Dataset:
        """Load a table of sensor data into the session.

        Args:
            data: a DataFrame (sent as Parquet; a ``DatetimeIndex`` becomes a ``timestamp``
                column, other indexes are dropped) or a path to a ``.csv``, ``.csv.gz`` or
                ``.parquet`` file (streamed from disk as it is).
            name: dataset name, unique in the session. Default: the file name without its
                extension, or ``"dataframe"``.
            mapping: which column is the timestamp, which the equipment id, and so on.
                ``"auto"`` lets the server apply its own suggestion when it is confident
                (check ``dataset.mapping_state == "confirmed"`` afterwards); a dict or
                ``ColumnMapping`` is applied as given; ``None`` uploads without mapping.
            events: an events dataset (or its id) to link straight away.
            csv_options: ``delimiter``, ``encoding``, ``decimal``, ``quotechar``, ``skiprows``
                for CSV files; delimiter and encoding are detected when absent.

        Returns:
            The new ``Dataset``. Analytics need ``mapping_state == "confirmed"``.

        Raises:
            FileNotFoundError: the path does not exist.
            ValueError: unsupported extension, or the file is larger than this key's limit.
            ValidationError: the server could not parse the file or apply the mapping.
        """
        return self._upload(data, "timeseries", name, mapping, events, csv_options)

    def upload_events(
        self,
        data: pd.DataFrame | str | os.PathLike[str],
        *,
        name: str | None = None,
        mapping: MappingArg = "auto",
        csv_options: dict[str, Any] | None = None,
    ) -> Dataset:
        """Load a table of events (failures, maintenance) into the session.

        Same as ``upload`` with ``kind="events"``; the mapping is an
        ``EventsMapping`` (event time, equipment, optional type and id). Link the result
        to sensor data with ``dataset.link_events(events)``.
        """
        return self._upload(data, "events", name, mapping, None, csv_options)

    def _upload(
        self,
        data: pd.DataFrame | str | os.PathLike[str],
        kind: str,
        name: str | None,
        mapping: MappingArg,
        events: Dataset | str | None,
        csv_options: dict[str, Any] | None,
    ) -> Dataset:
        fields: dict[str, str] = {"kind": kind}
        if name is not None:
            fields["name"] = name
        if mapping is not None:
            fields["mapping"] = "auto" if mapping == "auto" else json.dumps(_mapping_dict(mapping))
        if events is not None:
            fields["events_dataset_id"] = _dataset_id(events)
        if csv_options:
            fields["csv_options"] = json.dumps(csv_options)
        limit_mb = self._client._max_upload_mb()
        timeout = max(self._http.timeout, UPLOAD_TIMEOUT)
        if isinstance(data, pd.DataFrame):
            content = frame_to_parquet(data)
            _check_size(len(content), limit_mb, "The DataFrame")
            filename = f"{name or 'dataframe'}.parquet"
            files = {"file": (filename, io.BytesIO(content), "application/vnd.apache.parquet")}
            response = self._http.request(
                "POST", f"{self._path}/datasets", data=fields, files=files, timeout=timeout
            )
            return Dataset(self, response.json())
        path = as_path(data)
        if not path.is_file():
            raise FileNotFoundError(f"No such file: {path}")
        suffix = upload_suffix(path)
        if suffix is None:
            raise ValueError(
                f"Unsupported file type {path.name!r}: upload one of "
                f"{', '.join(SUPPORTED_UPLOAD_SUFFIXES)} (read Excel files with pandas and "
                "upload the DataFrame)."
            )
        _check_size(path.stat().st_size, limit_mb, f"The file {path.name}")
        media_type = "application/vnd.apache.parquet" if suffix == ".parquet" else "text/csv"
        with path.open("rb") as handle:
            response = self._http.request(
                "POST",
                f"{self._path}/datasets",
                data=fields,
                files={"file": (path.name, handle, media_type)},
                timeout=timeout,
            )
        return Dataset(self, response.json())

    def load_sample(
        self, sample: str, *, name: str | None = None, with_events: bool = True
    ) -> Dataset:
        """Create a dataset from one of the deployment's samples (see ``client.samples()``).

        Sample datasets arrive mapped and, when the sample has events, with those linked
        (pass ``with_events=False`` to skip them).
        """
        body = {"sample": sample, "name": name, "with_events": with_events}
        response = self._http.request("POST", f"{self._path}/datasets/from-sample", json_body=body)
        return Dataset(self, response.json())

    def datasets(self) -> list[Dataset]:
        """Return the session's datasets, newest first (without column details; ``refresh()`` adds them)."""
        return [Dataset(self, item) for item in self._http.paginate(f"{self._path}/datasets")]

    def dataset(self, dataset_id_or_name: str) -> Dataset:
        """Return one dataset by ``ds_…`` id or by name.

        Raises:
            NotFoundError: no dataset of this session has that id or name.
        """
        if dataset_id_or_name.startswith("ds_"):
            try:
                payload = self._http.get_json(f"{self._path}/datasets/{dataset_id_or_name}")
                return Dataset(self, payload)
            except NotFoundError:
                pass
        for candidate in self.datasets():
            if dataset_id_or_name in (candidate.id, candidate.name):
                return candidate.refresh()
        raise NotFoundError(
            404,
            "dataset_not_found",
            f"No dataset with id or name {dataset_id_or_name!r} in this session.",
        )

    # -------------------------------------------------------------- connectors

    def connections(self) -> ConnectionsInfo:
        """Return the database access this key has: pre-registered connections and the policy."""
        return ConnectionsInfo.model_validate(self._http.get_json("/v1/connections"))

    def connect(
        self, name: str, *, url: str | None = None, driver: str | None = None, **fields: Any
    ) -> Connection:
        """Register a read-only database connection for this session.

        Give either a SQLAlchemy-style ``url`` or separate fields. Credentials are encrypted on
        the server, never returned, and destroyed with the session. Use a read-only database
        account.

        Args:
            name: label, unique in the session.
            url: e.g. ``"postgresql://reader:secret@db.example.internal:5432/historian"``.
            driver: ``"postgresql"``, ``"mysql"``, ``"mssql"`` or ``"bigquery"``; inferred
                from the URL scheme when a URL is given.
            **fields: ``host``, ``port``, ``database``, ``username``, ``password``,
                ``options``; for BigQuery ``project``, ``dataset``, ``location`` and
                ``credentials_json`` (dict) or ``credentials_file`` (a path read here, on your
                machine, and sent as ``credentials_json``).

        Raises:
            AuthenticationError: user connections are disabled, or the driver or host is not
                allowed (``error.details["reason"]``).
        """
        if driver is None and url is not None:
            scheme = url.split("://", 1)[0].split("+", 1)[0].lower()
            driver = _URL_DRIVERS.get(scheme)
        if driver is None:
            raise ConfigurationError(
                "connect() needs driver=... ('postgresql', 'mysql', 'mssql' or 'bigquery')."
            )
        body: dict[str, Any] = {"name": name, "driver": driver}
        if url is not None:
            if fields:
                raise ConfigurationError("Pass either url=... or separate fields, not both.")
            body["url"] = url
        else:
            fields = dict(fields)
            credentials_file = fields.pop("credentials_file", None)
            if credentials_file is not None:
                fields["credentials_json"] = json.loads(
                    Path(credentials_file).expanduser().read_text()
                )
            body.update(fields)
        response = self._http.request("POST", f"{self._path}/connections", json_body=body)
        return Connection(self, response.json())

    def connection(self, connection_id_or_name: str) -> Connection:
        """Return a connection by ``con_…`` id, by name, or a pre-registered one as ``"named:<name>"``.

        Raises:
            NotFoundError: nothing matches.
        """
        for item in self._http.paginate(f"{self._path}/connections"):
            if connection_id_or_name in (item.get("id"), item.get("name")):
                return Connection(self, item)
        wanted = connection_id_or_name.removeprefix("named:")
        for named in self.connections().named:
            if named.name == wanted:
                return Connection(
                    self, {"id": named.id, "name": named.name, "driver": named.driver}
                )
        raise NotFoundError(
            404, "connection_not_found", f"No connection with id or name {connection_id_or_name!r}."
        )

    # -------------------------------------------------------------------- runs

    def run(
        self,
        module: str,
        operation: str,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
        **config_overrides: Any,
    ) -> Result | Run:
        """Run one operation of one module on a dataset.

        ``session.run("change_detection", "tune", ds, {"objective": "recall"})`` is the same
        as ``session.change_detection.tune(ds, objective="recall")``.

        Args:
            module: module id (``client.modules()`` lists them).
            operation: operation id within the module.
            dataset: the ``Dataset`` (or its id) to analyse; its mapping must be confirmed.
                Or a derived output of an earlier run, unsaved: ``result.derived_input(name)``.
            config: a dict, a ``Suggestion`` from ``suggest_config``, or ``None`` for the
                operation's defaults. ``describe(module, operation)`` documents the fields.
            events: ``UNSET`` (default) uses the events linked to the dataset; ``None`` runs
                without events; a dataset uses that one for this run only.
            inputs: extra datasets by name for operations that declare them.
            seed: random seed; the same data, config and seed give the same result.
            name: a label for the run.
            save_derived: names of derived outputs to save as datasets when the run succeeds
                (``"all"`` for every one); find them in ``result.run.saved_datasets``.
            wait: ``True`` blocks until the run finishes and returns a ``Result``;
                ``False`` returns the queued ``Run`` at once.
            timeout: seconds to wait when ``wait=True`` (``None`` = no limit).
            progress: ``None`` shows one progress line in a terminal or notebook; ``False`` is
                silent; ``True`` always shows it; a callable ``(fraction, message)`` is called
                on every change.
            **config_overrides: config fields merged on top of ``config``. A config field
                that has the name of one of the arguments above must go in ``config``.

        Raises:
            ValidationError: the config was rejected (unknown or invalid fields).
            ConflictError: the dataset is not ready or not mapped.
            RunFailed, RunCancelled, RunTimeout: when waiting.
        """
        body: dict[str, Any] = {
            "module": module,
            "operation": operation,
            "inputs": {key: _dataset_id(value) for key, value in (inputs or {}).items()},
            "config": _merge_config(config, config_overrides),
            "seed": seed,
            "name": name,
            "save_derived": save_derived if save_derived is not None else [],
        }
        if isinstance(dataset, DerivedInput):
            body["source"] = {"run_id": dataset.run_id, "derived": dataset.name}
        else:
            body["dataset_id"] = _dataset_id(dataset)
        if not isinstance(events, Unset):
            body["events_dataset_id"] = None if events is None else _dataset_id(events)
        response = self._http.request(
            "POST",
            f"{self._path}/runs",
            json_body=body,
            headers={"Idempotency-Key": new_idempotency_key()},
            retry=True,
        )
        run = Run(self, response.json())
        if not wait:
            return run
        return run.wait(timeout=timeout, progress=progress)

    def suggest_config(
        self,
        module: str,
        operation: str,
        dataset: DatasetRef,
        *,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        base_config: dict[str, Any] | None = None,
    ) -> Suggestion:
        """Ask the server for a config suited to this dataset, with the reason for each choice.

        Call this before running: ``print(suggestion.explain())`` shows what was chosen and
        why, and the suggestion can be passed as ``config`` to ``run``.

        Args:
            base_config: fields you have already decided; the suggestion keeps them.
        """
        body = self._config_body(module, operation, dataset, events, inputs)
        body["base_config"] = base_config or {}
        response = self._http.request("POST", f"{self._path}/suggest-config", json_body=body)
        return Suggestion.model_validate(response.json())

    def validate(
        self,
        module: str,
        operation: str,
        dataset: DatasetRef,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
    ) -> Validation:
        """Check a config against the data without running anything.

        ``config=None`` validates the server's suggested config. A config that breaks its
        schema raises ``ValidationError``; data problems come back as ``issues``.
        """
        body = self._config_body(module, operation, dataset, events, inputs)
        if config is not None:
            body["config"] = _merge_config(config, {})
        response = self._http.request("POST", f"{self._path}/validate", json_body=body)
        return Validation.model_validate(response.json())

    def _config_body(
        self,
        module: str,
        operation: str,
        dataset: DatasetRef,
        events: Dataset | str | Unset | None,
        inputs: dict[str, DatasetRef] | None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "module": module,
            "operation": operation,
            "dataset_id": _dataset_id(dataset),
            "inputs": {key: _dataset_id(value) for key, value in (inputs or {}).items()},
        }
        if not isinstance(events, Unset):
            body["events_dataset_id"] = None if events is None else _dataset_id(events)
        return body

    def runs(self, *, module: str | None = None, state: str | None = None) -> list[Run]:
        """Return the session's runs, newest first, optionally filtered.

        Args:
            module: only runs of this module.
            state: one state or a comma list (``"queued,running"``).
        """
        params = {"module": module, "state": state, "include": "config"}
        return [
            Run(self, item) for item in self._http.paginate(f"{self._path}/runs", params=params)
        ]

    def get_run(self, run_id: str) -> Run:
        """Return a run by ``run_…`` id (for example to wait for it from another process)."""
        return Run(self, self._http.get_json(f"{self._path}/runs/{run_id}"))

    # ------------------------------------------------------------- introspection

    def modules(self) -> list[ModuleInfo]:
        """Shortcut for ``Client.modules``."""
        return self._client.modules()

    def describe(
        self, module: str | None = None, operation: str | None = None, *, as_dict: bool = False
    ) -> str | dict[str, Any]:
        """Shortcut for ``Client.describe``: text (or a dict) about modules and operations."""
        if as_dict:
            return self._client.describe(module, operation, as_dict=True)
        return self._client.describe(module, operation)

    # --------------------------------------------------------- module namespaces

    def namespace(self, module: str) -> ModuleNamespace:
        """Return the namespace of a module by id (``"change_detection"``, ``"prognostics.rul"``)."""
        if module not in self._namespaces:
            from amygda_ai_engine_sdk.modules import MODULE_CLASSES

            cls = MODULE_CLASSES.get(module, ModuleNamespace)
            self._namespaces[module] = cls(self, self._client.module(module))
        return self._namespaces[module]

    @property
    def data_understanding(self) -> DataUnderstanding:
        """Data quality: summary verdict, missing data, outliers, profile."""
        return cast("DataUnderstanding", self.namespace("data_understanding"))

    @property
    def change_detection(self) -> ChangeDetection:
        """When did an asset start behaving differently: tune, detect, alerts, change types."""
        return cast("ChangeDetection", self.namespace("change_detection"))

    @property
    def state_mapping(self) -> StateMapping:
        """Which operating states exist: embed and cluster the sensor data."""
        return cast("StateMapping", self.namespace("state_mapping"))

    @property
    def explainability(self) -> Explainability:
        """Why the states differ: feature impact, correlations and distributions per state."""
        return cast("Explainability", self.namespace("explainability"))

    @property
    def feature_intelligence(self) -> FeatureIntelligence:
        """Which features carry the same information: grouping, relationships, selection."""
        return cast("FeatureIntelligence", self.namespace("feature_intelligence"))

    @property
    def trendability(self) -> Trendability:
        """Which features trend towards failure: label cycles, rank features."""
        return cast("Trendability", self.namespace("trendability"))

    @property
    def pattern_search(self) -> PatternSearch:
        """Where else does a pattern occur: search a window across the fleet."""
        return cast("PatternSearch", self.namespace("pattern_search"))

    @property
    def prognostics(self) -> PrognosticsNamespace:
        """How long until a limit is reached: ``.rul`` and ``.rct`` forecasts."""
        return PrognosticsNamespace(self, "prognostics")

    def __getattr__(self, name: str) -> Any:
        # Reached only for attributes that do not exist: a module a newer server added.
        if name.startswith("_"):
            raise AttributeError(name)
        modules = [info.id for info in self._client.modules()]
        if name in modules:
            return self.namespace(name)
        if any(module.startswith(f"{name}.") for module in modules):
            return PrognosticsNamespace(self, name)
        raise AttributeError(
            f"Session has no attribute {name!r}; the API offers the modules: {', '.join(modules)}."
        )


class ModuleNamespace:
    """The operations of one module, bound to a session.

    Every operation the server lists is a method: ``namespace.<operation>(dataset,
    config=None, *, events=UNSET, inputs=None, seed=42, name=None, save_derived=None,
    wait=True, timeout=None, progress=None, **config_overrides)`` returning a
    ``Result`` (or a ``Run`` with ``wait=False``). ``help(namespace.<operation>)``
    and ``namespace.describe("<operation>")`` show the operation's own documentation, taken
    from the server.

    Attributes:
        info: the module's ``ModuleInfo`` as described by the server.
        operations: operation ids in the server's order.
    """

    def __init__(self, session: Session, info: ModuleInfo) -> None:
        self._session = session
        self.info = info

    @property
    def operations(self) -> list[str]:
        """Operation ids of this module, in the server's order."""
        return self.info.operation_ids

    def _operation(self, operation: str) -> OperationInfo:
        try:
            return self.info.operation(operation)
        except KeyError:
            raise AttributeError(
                f"Module {self.info.id!r} has no operation {operation!r}. "
                f"The API offers: {', '.join(self.operations) or '(none)'}."
            ) from None

    def default_config(self, operation: str) -> dict[str, Any]:
        """Return the operation's default config (``None`` values mean "decided from the data")."""
        return dict(self._operation(operation).default_config)

    def schema(self, operation: str) -> dict[str, Any]:
        """Return the JSON schema of the operation's config."""
        return dict(self._operation(operation).config_schema)

    def describe(
        self, operation: str | None = None, *, as_dict: bool = False
    ) -> str | dict[str, Any]:
        """Describe the module, or one of its operations, as text or as a dict.

        See ``Client.describe`` for the content.
        """
        if operation is not None:
            self._operation(operation)
        return self._session.describe(self.info.id, operation, as_dict=as_dict)

    def suggest_config(
        self,
        operation: str,
        dataset: DatasetRef,
        *,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        **base: Any,
    ) -> Suggestion:
        """Ask for a config suited to the data; ``**base`` are fields you have already decided."""
        self._operation(operation)
        return self._session.suggest_config(
            self.info.id, operation, dataset, events=events, inputs=inputs, base_config=base
        )

    def validate(
        self,
        operation: str,
        dataset: DatasetRef,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        **overrides: Any,
    ) -> Validation:
        """Check a config against the data without running; ``**overrides`` are merged on top."""
        self._operation(operation)
        merged = _merge_config(config, overrides) if (config is not None or overrides) else None
        return self._session.validate(
            self.info.id, operation, dataset, merged, events=events, inputs=inputs
        )

    def run(
        self,
        operation: str,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        **kwargs: Any,
    ) -> Result | Run:
        """Run ``operation``; same arguments as ``Session.run`` without the module."""
        self._operation(operation)
        return self._session.run(self.info.id, operation, dataset, config, **kwargs)

    def __getattr__(self, name: str) -> Callable[..., Result | Run]:
        if name.startswith("_"):
            raise AttributeError(name)
        info = self._operation(name)
        module = self.info.id

        def operation(
            dataset: DatasetRef, config: dict[str, Any] | Suggestion | None = None, **kwargs: Any
        ) -> Result | Run:
            return self._session.run(module, name, dataset, config, **kwargs)

        operation.__name__ = name
        operation.__qualname__ = f"{module}.{name}"
        operation.__doc__ = (
            f"{info.describe(module)}\n\n"
            "Call: (dataset, config=None, *, events=UNSET, inputs=None, seed=42, name=None, "
            "save_derived=None, wait=True, timeout=None, progress=None, **config_overrides) "
            "-> Result (or Run when wait=False)."
        )
        return operation

    def __dir__(self) -> list[str]:
        return sorted({*super().__dir__(), *self.operations})

    def __repr__(self) -> str:
        return f"ModuleNamespace({self.info.id!r}, operations={self.operations})"


class PrognosticsNamespace:
    """A group of modules sharing an id prefix: ``session.prognostics.rul`` is ``prognostics.rul``.

    Attributes are resolved against the API's module list, so ``.rul`` and ``.rct`` are
    ``ModuleNamespace`` objects for the modules ``prognostics.rul`` and ``prognostics.rct``.
    """

    def __init__(self, session: Session, prefix: str) -> None:
        self._session = session
        self._prefix = prefix

    @property
    def modules(self) -> list[str]:
        """Names available under this group (``["rul", "rct"]``)."""
        start = f"{self._prefix}."
        return [
            info.id[len(start) :] for info in self._session.modules() if info.id.startswith(start)
        ]

    @property
    def rul(self) -> PrognosticsRul:
        """Remaining useful life: forecast when a feature reaches a threshold."""
        return cast("PrognosticsRul", self._session.namespace(f"{self._prefix}.rul"))

    @property
    def rct(self) -> PrognosticsRct:
        """Remaining cycle time forecasts."""
        return cast("PrognosticsRct", self._session.namespace(f"{self._prefix}.rct"))

    def __getattr__(self, name: str) -> ModuleNamespace:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in self.modules:
            raise AttributeError(
                f"{self._prefix!r} has no module {name!r}. "
                f"The API offers: {', '.join(self.modules) or '(none)'}."
            )
        return self._session.namespace(f"{self._prefix}.{name}")

    def __dir__(self) -> list[str]:
        return sorted({*super().__dir__(), *self.modules})

    def __repr__(self) -> str:
        return f"PrognosticsNamespace({self._prefix!r}, modules={self.modules})"


def _dataset_id(dataset: DatasetRef) -> str:
    return dataset.id if isinstance(dataset, Dataset) else str(dataset)


def _mapping_dict(mapping: Any) -> dict[str, Any]:
    if isinstance(mapping, ColumnMapping | EventsMapping):
        return mapping.model_dump(mode="json")
    return dict(mapping)


def _merge_config(
    config: dict[str, Any] | Suggestion | None, overrides: dict[str, Any]
) -> dict[str, Any]:
    base = config.config if isinstance(config, Suggestion) else (config or {})
    return {**base, **overrides}


def _check_size(size_bytes: int, limit_mb: float | None, what: str) -> None:
    if limit_mb is not None and size_bytes > limit_mb * 1024 * 1024:
        raise ValueError(
            f"{what} is {size_bytes / 1024 / 1024:.1f} MB, above this API key's upload limit of "
            f"{limit_mb:g} MB."
        )
