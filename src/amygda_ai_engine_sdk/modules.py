"""The analysis modules, one class per module and one method per operation.

`session.change_detection` is a `ChangeDetection`, `session.prognostics.rul` a
`PrognosticsRul`, and so on. Each method runs one operation: pass the dataset, then any
settings as keyword arguments. Settings you leave out take the server's defaults.

This file is generated from the engine's module descriptions; do not edit it by hand.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from amygda_ai_engine_sdk._util import UNSET, Unset
from amygda_ai_engine_sdk.session import ModuleNamespace

if TYPE_CHECKING:
    from amygda_ai_engine_sdk.datasets import Dataset
    from amygda_ai_engine_sdk.runs import DerivedInput, ProgressArg, Result, Run, Suggestion
    from amygda_ai_engine_sdk.session import DatasetRef

__all__ = [
    "MODULE_CLASSES",
    "ChangeDetection",
    "DataUnderstanding",
    "Explainability",
    "FeatureIntelligence",
    "PatternSearch",
    "PrognosticsRct",
    "PrognosticsRul",
    "StateMapping",
    "Trendability",
]


def _given(**settings: Any) -> dict[str, Any]:
    """The settings the caller actually passed."""
    return {key: value for key, value in settings.items() if not isinstance(value, Unset)}


class DataUnderstanding(ModuleNamespace):
    """Data Understanding (`data_understanding`).

    Checks whether the data is good enough to analyse.

    Answers: is this data complete and clean enough to analyse, and where are the problems? Start
    here. `quality_summary` gives a verdict on missing data and outliers; `missing_data` and
    `outliers` show where the problems are, per equipment and over time; `profile` describes every
    feature.

    Operations:

    - `quality_summary`: Data health check.
    - `missing_data`: Missing data.
    - `outliers`: Outliers.
    - `profile`: Feature profiler.
    """

    def quality_summary(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        iqr_k: float | Unset = UNSET,
        missing_good_below_pct: float | Unset = UNSET,
        missing_acceptable_below_pct: float | Unset = UNSET,
        outlier_good_below_pct: float | Unset = UNSET,
        outlier_acceptable_below_pct: float | Unset = UNSET,
        outlier_basis: Literal["per_equipment", "fleet"] | Unset = UNSET,
        trend_window: int | Unset = UNSET,
        ignore_zero_mode: bool | Unset = UNSET,
        missing_basis: Literal["features", "all_columns"] | Unset = UNSET,
        stuck_min_run_pct: float | Unset = UNSET,
        gap_factor: float | Unset = UNSET,
        irregular_interval_ratio: float | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Data health check.

        Rates the dataset on missing data, outliers, stuck sensors and sampling, describes every
        feature and equipment, and says which analyses the data is ready for.

        Run this first on a new dataset. `verdict` is `good` when the missing-data, outlier, sensor
        and sampling ratings are all good, `poor` when any is poor, otherwise `acceptable`.

        - `missing_pct` is the share of empty feature cells (set `missing_basis` to count every
          column); `missing_pct_all_columns` and `missing_pct_features` give both.
        - `outlier_pct` is the share of readings outside each equipment's own Tukey fences, after
          removing slow drift and ignoring idle zeros, so a fleet of different but healthy
          equipment is not rated poor. `outlier_pct_fleet` compares every reading with the pooled
          fleet instead.
        - `stuck_sensors` lists sensors that never vary, repeat one value or send nothing for a
          long stretch on some equipment; `equipment_summary` says how regular the sampling of each
          equipment is.
        - `fitness` says for each analysis module whether the data is ready, needs caution or is
          blocked, and why; `recommended_features` are the features worth analysing (not constant,
          stuck or sparse, one per group of redundant features).
        - `rows_dropped_unparsed_timestamp` and `duplicates_dropped` say what was removed when the
          file was loaded.

        Next: `missing_data` to see where values are missing, `outliers` to see which equipment has
        outliers.

        Typical run time: seconds.

        Data needed:

        - Events are optional: the linked events dataset is used when there is one.
        - Any timeseries dataset; a linked events dataset lets the fitness table count usable
          run-ups to events.

        What the result holds:

        `result.summary` holds:

        - `rows` (int)
        - `columns` (int)
        - `feature_count` (int)
        - `equipment_count` (int)
        - `time_start` (datetime)
        - `time_end` (datetime)
        - `median_interval_seconds` (float): Median over equipment of each equipment's median
          positive time step.
        - `missing_pct` (float): Empty cells over the features (or all columns).
        - `missing_pct_features` (float): Empty cells over the features.
        - `missing_rating` (string): good, acceptable or poor.
        - `outlier_rating` (string): good, acceptable or poor.
        - `verdict` (string): good, acceptable or poor.
        - `outlier_pct` (float): Outliers, per equipment (or across the fleet).
        - `rows_dropped_unparsed_timestamp` (int)
        - `duplicates_dropped` (int)
        - `missing_pct_all_columns` (float): Empty cells over all columns.
        - `outlier_pct_fleet` (float): Outliers against the fleet.
        - `outlier_pct_per_equipment` (float): Outliers against each equipment's own range.
        - `sensor_rating` (string): good, acceptable or poor.
        - `sampling_rating` (string): good, acceptable or poor.
        - `stuck_sensor_count` (int): Stuck or flatlined equipment sensors.
        - `not_reporting_count` (int): Sensors silent for a long stretch.
        - `stuck_features` (list): Features stuck or flatlined somewhere.
        - `irregular_equipment_count` (int)
        - `batched_equipment_count` (int): Equipment whose readings arrive in short bursts with
          long pauses.
        - `missing_pct_typical_equipment` (float): Median over equipment of each equipment's empty
          cells (same basis as `missing_pct`).
        - `equipment_missing_above_threshold` (int): Equipment whose empty cells reach the 'good
          below' threshold.
        - `outlier_equipment_skipped` (int): Equipment with too few readings of every feature to
          judge outliers.
        - `constant_features` (list): Features with a single value everywhere.
        - `recommended_features` (list): Features worth analysing (first 50).
        - `recommended_count` (int)
        - `modules_ready` (int): Rows of `fitness` that are ready.
        - `modules_blocked` (int): Rows of `fitness` that are blocked.

        Tables, read with `result.table(name)`:

        - `column_summary`: One row per column of the dataset, in dataset order.
        - `equipment_summary`: One row per equipment, sorted by equipment id.
        - `stuck_sensors`: One row per equipment, feature and problem found, ordered by problem
          (flatlined, stuck, not_reporting), equipment, then feature order.
        - `fitness`: One row per analysis module, in workflow order: whether the data is ready for
          it.

        Charts, drawn with `result.plot(id)`:

        - `missing_by_column`: Missing data by feature
        - `outliers_by_feature`: Outliers by feature
        - `equipment_overview`: Equipment overview
        - `stuck_sensors`: Stuck and silent sensors
        - `fitness`: Ready for analysis

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals checked for outliers. Default: chosen from the data.
            iqr_k: A reading is an outlier when it lies more than this many interquartile ranges
                outside the middle half of the values. Allowed: above 0 up to 10. Default: `1.5`.
                Advanced.
            missing_good_below_pct: Missing data below this share is rated good. Allowed: from 0 up
                to 100 %. Default: `10.0`. Advanced.
            missing_acceptable_below_pct: Missing data below this share is rated acceptable,
                otherwise poor. Allowed: from 0 up to 100 %. Default: `20.0`. Advanced.
            outlier_good_below_pct: Outliers below this share are rated good. Allowed: from 0 up to
                100 %. Default: `20.0`. Advanced.
            outlier_acceptable_below_pct: Outliers below this share are rated acceptable, otherwise
                poor. Allowed: from 0 up to 100 %. Default: `40.0`. Advanced.
            outlier_basis: Per equipment: each equipment is compared with its own normal range,
                after removing slow drift, so a fleet of different but healthy equipment is not
                rated poor. Whole fleet: every reading is compared with the range of all equipment
                pooled. One of `"per_equipment"`, `"fleet"` (Against the whole fleet). Default:
                `"per_equipment"`. Advanced.
            trend_window: Per equipment, each reading is compared with the median of this many
                surrounding readings, so slow drift and wear are not counted as outliers. 0
                compares the raw readings. Allowed: from 0 up to 10000 rows. Default: `25`.
                Advanced.
            ignore_zero_mode: Per equipment, exact zeros on at least 5 % of the readings (equipment
                idle or switched off) are not counted as outliers. Default: `True`. Advanced.
            missing_basis: The features only, or every column including context columns such as
                location. One of `"features"`, `"all_columns"`. Default: `"features"`. Advanced.
            stuck_min_run_pct: A sensor is reported as stuck on an equipment when one value
                repeats, or no value arrives, for at least this share of the equipment's readings
                in a row. Allowed: above 0 up to 100 %. Default: `10.0`. Advanced.
            gap_factor: An interval between two readings counts as a gap when it is longer than
                this many times the equipment's typical interval. Allowed: above 1 up to 1000.
                Default: `3.0`. Advanced.
            irregular_interval_ratio: An equipment is sampled irregularly when its long intervals
                (95th percentile) are more than this many times its typical interval. Allowed:
                above 1 up to 1000. Default: `2.0`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "quality_summary",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                iqr_k=iqr_k,
                missing_good_below_pct=missing_good_below_pct,
                missing_acceptable_below_pct=missing_acceptable_below_pct,
                outlier_good_below_pct=outlier_good_below_pct,
                outlier_acceptable_below_pct=outlier_acceptable_below_pct,
                outlier_basis=outlier_basis,
                trend_window=trend_window,
                ignore_zero_mode=ignore_zero_mode,
                missing_basis=missing_basis,
                stuck_min_run_pct=stuck_min_run_pct,
                gap_factor=gap_factor,
                irregular_interval_ratio=irregular_interval_ratio,
            ),
        )

    def missing_data(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        missing_threshold_pct: float | Unset = UNSET,
        features: list[str] | Unset | None = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        max_time_buckets: int | Unset = UNSET,
        rounding_decimals: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Missing data.

        Shows which features are missing for which equipment and how availability changes over
        time, by feature or by equipment.

        Use it to decide which signals and equipment have enough data to analyse.

        - `missing_by_equipment` lists the missing share of every feature per equipment; a pair is
          flagged when the rounded share reaches `missing_threshold_pct`.
        - `availability` holds the share present per feature, equipment and time bucket; the finest
          time step that needs at most `max_time_buckets` buckets is used (`bucket_size` in the
          summary). 100 means every row in the bucket has a value; a missing bucket means the
          equipment has no rows there. It is charted twice: one feature across the equipment, and
          one equipment across the features.

        Next: drop or ignore features that are mostly empty, then run `outliers`.

        Typical run time: seconds.

        Data needed:

        - Any timeseries dataset.

        What the result holds:

        `result.summary` holds:

        - `bucket_size` (string): pandas frequency alias, e.g. 12h.
        - `bucket_count` (int)
        - `flagged_pairs` (int): Equipment and feature pairs above the threshold.
        - `flagged_columns` (list): Distinct flagged features (at most 50).
        - `worst_column` (string)
        - `worst_missing_pct` (float): Unrounded, over the analysed equipment.

        Tables, read with `result.table(name)`:

        - `missing_by_equipment`: Missing share of every feature (and other column) per equipment.
        - `availability`: Share of rows with a value per column, equipment and time bucket.

        Charts, drawn with `result.plot(id)`:

        - `missing_summary`: Features above the threshold
        - `availability_heatmap`: Data availability over time
        - `availability_by_equipment`: Data availability over time

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            missing_threshold_pct: A feature is flagged for an equipment when its missing share
                reaches this value. Allowed: from 0 up to 100 %. Default: `10.0`.
            features: Features whose availability over time is shown. Any column may be chosen,
                numeric or not. Default: chosen from the data.
            equipment_ids: Equipment to analyse. Default: chosen from the data.
            max_time_buckets: The availability chart uses the finest time step that needs no more
                buckets than this. Allowed: from 2 up to 200. Default: `40`. Advanced.
            rounding_decimals: The missing share is rounded to this many decimals before it is
                compared with the threshold. Allowed: from 0 up to 4. Default: `0`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "missing_data",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                missing_threshold_pct=missing_threshold_pct,
                features=features,
                equipment_ids=equipment_ids,
                max_time_buckets=max_time_buckets,
                rounding_decimals=rounding_decimals,
            ),
        )

    def outliers(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        iqr_k: float | Unset = UNSET,
        min_outlier_pct: float | Unset = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        min_points: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Outliers.

        Finds, per equipment, the features with readings outside the Tukey fences and shows them
        over time.

        Use it to find equipment whose sensors misbehave.

        - `outliers_by_equipment` holds every equipment and feature pair that has outliers, with
          its share and severity bucket; `meets_minimum` marks the pairs at or above
          `min_outlier_pct`.
        - Fences are computed per equipment, so these shares differ from the fleet-wide
          `outlier_pct` of `quality_summary`.
        - For every feature (or each of `detail_features`) the statistics and the series are
          returned for every selected equipment that has outliers and at least `min_points`
          readings.

        A high share on a signal that switches between a few levels (for example speed at
        standstill) is often normal behaviour, not a fault.

        Typical run time: seconds.

        Data needed:

        - Any timeseries dataset.

        What the result holds:

        `result.summary` holds:

        - `equipment_analysed` (int)
        - `features_analysed` (int)
        - `pairs_with_outliers` (int)
        - `pairs_meeting_minimum` (int)
        - `worst_feature` (string)
        - `worst_equipment_id` (string)
        - `worst_outlier_pct` (float)
        - `detail_features` (list)

        Tables, read with `result.table(name)`:

        - `outliers_by_equipment`: One row per equipment and feature that has outliers.
        - `outlier_stats`: Statistics per detail feature and equipment that has outliers.
        - `outlier_series`: Readings of the detail features with their outlier flag (thinned for
          display).

        Charts, drawn with `result.plot(id)`:

        - `outlier_heatmap`: Outlier share by equipment and feature
        - `outlier_buckets`: Severity by equipment
        - `outlier_series`: Outliers over time
        - `outlier_stats`: Outlier statistics

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            iqr_k: A reading is an outlier when it lies more than this many interquartile ranges
                outside the middle half of the values of its equipment. Allowed: above 0 up to 10.
                Default: `1.5`. Advanced.
            min_outlier_pct: Equipment and feature pairs with at least this share of outliers are
                flagged. Allowed: from 0 up to 100 %. Default: `20.0`.
            equipment_ids: Equipment to analyse. Default: chosen from the data.
            features: Signals checked for outliers. Default: chosen from the data.
            min_points: Equipment with fewer readings of a feature are left out of its series.
                Allowed: from 3. Default: `10`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "outliers",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                iqr_k=iqr_k,
                min_outlier_pct=min_outlier_pct,
                equipment_ids=equipment_ids,
                features=features,
                min_points=min_points,
            ),
        )

    def profile(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        engine: Literal["native", "ydata"] | Unset = UNSET,
        columns: list[str] | Unset | None = UNSET,
        html_report: bool | Unset = UNSET,
        histogram_bins: int | Unset = UNSET,
        correlation_threshold: float | Unset = UNSET,
        max_rows: int | Unset | None = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Feature profiler.

        Profiles every feature: counts, distinct values, moments, quantiles, histograms,
        correlations and alerts.

        Use it for a feature-by-feature look at the data.

        - The built-in profiler is the default. `engine="ydata"` produces the ydata-profiling
          result (and, with `html_report`, its HTML report as a download); it needs the `profiling`
          extra and is slower.
        - `alerts` lists what deserves a look: constant columns, many missing values or zeros,
          skewed distributions, highly correlated pairs, duplicated rows.
        - Histograms and correlations are computed the same way with both profilers.

        Typical run time: tens_of_seconds.

        Data needed:

        - Any timeseries dataset.

        What the result holds:

        `result.summary` holds:

        - `engine` (string)
        - `columns_profiled` (int)
        - `rows_profiled` (int)
        - `alerts_count` (int)
        - `numeric_columns` (int)
        - `categorical_columns` (int)
        - `constant_columns` (int)
        - `html_report` (bool)

        Tables, read with `result.table(name)`:

        - `column_profile`: One row per profiled column.
        - `alerts`: Data characteristics worth reviewing.
        - `correlations`: Pearson correlation of every pair of numeric columns (full square matrix,
          long form).
        - `histograms`: Equal-width histogram of every numeric column.

        Charts, drawn with `result.plot(id)`:

        - `column_profile`: Feature profile
        - `alerts`: Alerts
        - `histograms`: Distributions
        - `correlation_heatmap`: Correlations

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            engine: The built-in profiler, or ydata-profiling (needs the 'profiling' extra) for its
                full report. One of `"native"` (Built-in), `"ydata"` (ydata-profiling). Default:
                `"native"`.
            columns: Features to profile. Default: chosen from the data.
            html_report: Also produce the ydata-profiling HTML report as a download. Default:
                `False`.
            histogram_bins: Number of equal-width bins of each histogram. Allowed: from 5 up to
                100. Default: `20`. Advanced.
            correlation_threshold: Two numeric features are reported as highly correlated when the
                absolute correlation reaches this value (built-in profiler). Allowed: from 0 up to
                1. Default: `0.9`. Advanced.
            max_rows: Profile at most this many rows, taken from the start of each equipment in
                proportion to its size. Empty uses every row. Allowed: from 1000. Default: chosen
                from the data.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "profile",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                engine=engine,
                columns=columns,
                html_report=html_report,
                histogram_bins=histogram_bins,
                correlation_threshold=correlation_threshold,
                max_rows=max_rows,
            ),
        )


class FeatureIntelligence(ModuleNamespace):
    """Feature Intelligence (`feature_intelligence`).

    Finds sensors that carry the same information and helps you keep one of each group.

    Answers: *which sensors carry the same information, and which one of each group should I keep?*
    Start with `group_features`, inspect a group with `pairwise_relationships`, then build the
    reduced dataset with `select_features`. Works on any dataset with at least 2 numeric features;
    events are not used. Trendability is a separate module (`trendability`).

    Operations:

    - `group_features`: Group related features.
    - `pairwise_relationships`: Pairwise relationships.
    - `select_features`: Build reduced dataset.
    """

    def group_features(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        similarity_threshold: float | Unset = UNSET,
        method: Literal["pearson", "spearman", "kendall"] | Unset = UNSET,
        scope: Literal["within_equipment", "fleet"] | Unset = UNSET,
        min_periods: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Group related features.

        Finds groups of features that carry the same information and recommends one feature to keep
        from each group.

        Use it to see which sensors move together. Two features are *related* when the absolute
        value of their correlation is above the similarity level; related features are then merged
        into groups along the similarity map (dendrogram). The level only decides which features
        take part: the height at which the map is cut into groups is found automatically, and
        features can be chained into one group through a common neighbour.

        Read the table: features with the same group number can stand in for each other, and the
        similarity score says how well a feature represents its group (mean |correlation| with the
        other members). Ungrouped features have no substitute, so they are always recommended. A
        warning tells you when the level is above the strongest correlation in the data and nothing
        can be grouped, and when a group is only held together by a chain of members.

        By default the correlation is measured within each equipment, so a difference in level
        between equipment does not count as a relationship; pairs with too few shared rows are
        listed in `sparse_pairs` and not grouped.

        The pair plots (`group_pairs`, one group at a time) show how the members of a group move
        together.

        Next: `select_features` to build the reduced dataset (the recommendation, plus any features
        you add), `pairwise_relationships` to compare features of your own choice.

        Typical run time: seconds.

        Data needed:

        - At least 3 rows.
        - Any timeseries dataset with at least 2 numeric features.

        What the result holds:

        `result.summary` holds:

        - `features_analysed` (int): Features that vary and were compared.
        - `features_excluded` (list): Constant or empty features left out.
        - `incomplete_pairs` (int): Feature pairs with too little overlapping data.
        - `similarity_threshold` (float)
        - `max_abs_correlation` (float): Strongest |correlation| of any pair.
        - `groups` (int)
        - `features_grouped` (int)
        - `features_ungrouped` (int)
        - `cutoff` (float): Distance at which the map is cut; empty if no groups.
        - `recommended_features` (list)
        - `recommended_count` (int)
        - `scope` (string): within_equipment | fleet.
        - `min_periods` (int): Minimum shared rows for a correlation.
        - `sparse_pairs` (int): Pairs left out for too few shared rows.
        - `loosely_linked_groups` (int): Groups held together only by a chain of members.

        Tables, read with `result.table(name)`:

        - `feature_groups`: One row per analysed feature, ordered by group (ungrouped last), then
          similarity score (highest first), then feature name.
        - `correlations`: The full correlation matrix, one row per cell; grouped features first in
          group order, then the ungrouped ones, so a heatmap shows groups as blocks.
        - `group_summary`: One row per group of related features.
        - `dendrogram_segments`: Dendrogram of the grouped features: 4 points per link, ordered by
          link and point.
        - `dendrogram_leaves`: Leaf labels of the dendrogram, ordered by position.
        - `sparse_pairs`: Feature pairs with fewer shared rows than the minimum; their correlation
          is left out.
        - `group_points`: Rows drawn in the pair plots: for each group (in group order) an evenly
          spaced sample of the rows with the raw values of its most representative members (up to
          5). One float column per drawn feature follows the fixed columns; it is empty outside its
          group's rows.

        Charts, drawn with `result.plot(id)`:

        - `dendrogram`: Feature similarity map
        - `correlation_heatmap`: Correlation heatmap
        - `group_pairs`: Pair plots of a group
        - `feature_groups`: Feature groups
        - `group_summary`: Groups

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals to compare with each other. Default: chosen from the data.
            similarity_threshold: Two features are related when the absolute value of their
                correlation is strictly greater than this. Allowed: from 0 up to 1. Default:
                `0.75`.
            method: How the correlation between two features is measured. One of `"pearson"`,
                `"spearman"` (Spearman (rank)), `"kendall"` (Kendall (rank)). Default: `"pearson"`.
                Advanced.
            scope: Within each equipment: each feature is first centred on its equipment's median,
                so the correlation shows how features move together inside an equipment. Whole
                fleet: the raw values of every equipment are pooled, so a difference in level
                between equipment can look like a correlation. One of `"within_equipment"` (Within
                each equipment), `"fleet"` (Whole fleet pooled). Default: `"within_equipment"`.
            min_periods: A pair of features is only correlated when both have a value on at least
                this many rows; pairs with fewer are listed and treated as unrelated. Allowed: from
                3 up to 100000. Default: `30`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "group_features",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                similarity_threshold=similarity_threshold,
                method=method,
                scope=scope,
                min_periods=min_periods,
            ),
        )

    def pairwise_relationships(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        max_points: int | Unset = UNSET,
        histogram_bins: int | Unset = UNSET,
        method: Literal["pearson", "spearman", "kendall"] | Unset = UNSET,
        scope: Literal["within_equipment", "fleet"] | Unset = UNSET,
        min_periods: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Pairwise relationships.

        Scatter plots, correlations and histograms of a handful of features, to check how they
        relate.

        Use it after `group_features` to look inside a group: pick 2 to 8 features (by default up
        to 5 members of the largest group). Points on a tight line confirm that two features carry
        the same information; a cloud means they do not. The scatter plots show an evenly spaced
        sample of the rows; correlations, histograms and ranges use every row. Correlations are
        measured within each equipment by default (each feature centred on its equipment's median);
        the scatter plots show the raw values.

        Typical run time: seconds.

        Data needed:

        - At least 3 rows.
        - Any timeseries dataset with at least 2 numeric features.

        What the result holds:

        `result.summary` holds:

        - `features` (list)
        - `rows` (int): Rows in the dataset.
        - `rows_drawn` (int): Rows shown in each scatter plot.
        - `strongest_pair` (string): The two most strongly correlated features.
        - `strongest_correlation` (float): -1 to 1.
        - `scope` (string): within_equipment | fleet.
        - `sparse_pairs` (int): Pairs left out for too few shared rows.

        Tables, read with `result.table(name)`:

        - `pair_correlations`: Correlation of every ordered pair of the selected features, the
          diagonal included.
        - `pair_points`: The rows drawn in the scatter plots, in dataset order; one float column
          per selected feature follows the fixed columns.
        - `histograms`: Equal-width histogram of each selected feature over all rows.
        - `feature_ranges`: Range of each selected feature over all rows.
        - `sparse_pairs`: Feature pairs with fewer shared rows than the minimum; their correlation
          is left out.

        Charts, drawn with `result.plot(id)`:

        - `pair_grid`: Pairwise relationships
        - `pair_correlations`: Correlation of the selected features
        - `histograms`: Distribution of each feature

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals to plot against each other (2 to 8). Default: chosen from the data.
            max_points: Rows drawn in each scatter plot: an evenly spaced sample over the dataset
                order. Allowed: from 100 up to 20000. Default: `2000`.
            histogram_bins: Number of bins of each feature's histogram. Allowed: from 5 up to 100.
                Default: `10`.
            method: How the correlation between two features is measured. One of `"pearson"`,
                `"spearman"` (Spearman (rank)), `"kendall"` (Kendall (rank)). Default: `"pearson"`.
                Advanced.
            scope: Within each equipment: each feature is first centred on its equipment's median,
                so the correlation shows how features move together inside an equipment. Whole
                fleet: the raw values of every equipment are pooled, so a difference in level
                between equipment can look like a correlation. One of `"within_equipment"` (Within
                each equipment), `"fleet"` (Whole fleet pooled). Default: `"within_equipment"`.
            min_periods: A pair of features is only correlated when both have a value on at least
                this many rows; pairs with fewer are listed and treated as unrelated. Allowed: from
                3 up to 100000. Default: `30`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "pairwise_relationships",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                max_points=max_points,
                histogram_bins=histogram_bins,
                method=method,
                scope=scope,
                min_periods=min_periods,
            ),
        )

    def select_features(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        similarity_threshold: float | Unset = UNSET,
        scope: Literal["within_equipment", "fleet"] | Unset = UNSET,
        min_periods: int | Unset = UNSET,
        context_columns: list[str] | Unset | None = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Build reduced dataset.

        Keeps the chosen features (by default one per group plus every ungrouped feature) and
        returns the reduced dataset.

        Use it when you have decided which features to keep. Leave the features empty to take the
        recommendation of `group_features` at the given similarity level. The table says for every
        feature whether it is kept and, if not, which kept feature makes it redundant. Save the
        derived dataset `selected_features` to run other modules on the reduced data.

        Typical run time: seconds.

        Data needed:

        - At least 3 rows.
        - Any timeseries dataset with at least 2 numeric features.

        What the result holds:

        `result.summary` holds:

        - `features_selected` (list)
        - `features_dropped` (list)
        - `context_columns` (list)
        - `rows` (int)
        - `columns` (int): Columns of the reduced dataset.

        Tables, read with `result.table(name)`:

        - `selection`: One row per candidate feature, in dataset order.

        Charts, drawn with `result.plot(id)`:

        - `selection`: Feature selection

        Outputs you can save as datasets with `save_derived=`:

        - `selected_features`: All rows of the dataset, reduced to the selected features and
          context columns.

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals kept in the reduced dataset. Default: chosen from the data.
            similarity_threshold: Similarity level of the grouping that recommends features and
                explains the selection. Allowed: from 0 up to 1. Default: `0.75`.
            scope: Within each equipment: each feature is first centred on its equipment's median,
                so the correlation shows how features move together inside an equipment. Whole
                fleet: the raw values of every equipment are pooled, so a difference in level
                between equipment can look like a correlation. One of `"within_equipment"` (Within
                each equipment), `"fleet"` (Whole fleet pooled). Default: `"within_equipment"`.
            min_periods: A pair of features is only correlated when both have a value on at least
                this many rows; pairs with fewer are listed and treated as unrelated. Allowed: from
                3 up to 100000. Default: `30`. Advanced.
            context_columns: Other columns copied to the reduced dataset for reference. Default:
                chosen from the data.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "select_features",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                similarity_threshold=similarity_threshold,
                scope=scope,
                min_periods=min_periods,
                context_columns=context_columns,
            ),
        )


class StateMapping(ModuleNamespace):
    """Equipment State Mapping (`state_mapping`).

    Finds the distinct operating states of a fleet by laying its readings out on a map (UMAP) and
    grouping the map into states (HDBSCAN).

    Use it to answer: what distinct operating states does the fleet show, and when was each asset
    in which state? Start with 'Find optimal state map', which searches the map settings for you.
    Use 'Embed with chosen settings' to try your own settings and 'Re-cluster an existing map' to
    change how finely a map is split into states. Save the state labels as a dataset to explain the
    states in Explainability.

    Operations:

    - `optimise`: Find optimal state map.
    - `embed_and_cluster`: Embed with chosen settings.
    - `recluster`: Re-cluster an existing map.
    """

    def optimise(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        n_trials: int | Unset = UNSET,
        min_cluster_size: int | Unset = UNSET,
        max_rows: int | Unset = UNSET,
        min_rows_per_equipment: int | Unset = UNSET,
        sampling_method: Literal["even", "stride_head"] | Unset = UNSET,
        metrics: list[
            Literal["euclidean", "manhattan", "cosine", "mahalanobis", "canberra", "correlation"]
        ]
        | Unset = UNSET,
        n_neighbors_max: int | Unset = UNSET,
        n_components: Literal[2, 3] | Unset = UNSET,
        min_samples: int | Unset | None = UNSET,
        cluster_selection_method: Literal["auto", "eom", "leaf"] | Unset = UNSET,
        scaling: Literal["standard", "robust"] | Unset = UNSET,
        stability_runs: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Find optimal state map.

        Searches UMAP settings (neighbourhood size, point spread, distance metric) for the
        best-scoring state map, then groups it into states.

        Answers: which operating states does this data fall into, without having to pick map
        settings yourself. Use it first on a new fleet. The search tries `n_trials` settings,
        groups each map into states with your state settings and keeps the map whose states are the
        most valid and complete (little noise) while the map stays faithful to the data. Key
        settings: `features` (the signals that define a state; leave out counters and ids),
        `min_cluster_size` (the smallest group that counts as a state: raise it for fewer, broader
        states), `max_rows` (the row budget the map is built from; every other row then takes the
        state of its nearest sampled rows), `stability_runs` (repeat runs that check the states
        come back). Run time grows with the number of trials and with the square of the row budget.
        Read the time in each state, how long spells last and how states follow each other in the
        state tables, and save `state_labels` to explain the states.

        Typical run time: minutes.

        Data needed:

        - At least 10 rows.
        - Needs at least two numeric features that vary. The map is built from a balanced sample of
          the rows (row budget in the config); every other row then takes the state of its nearest
          sampled rows, so every row gets a state.

        What the result holds:

        `result.summary` holds:

        - `rows_available` (int): Rows of the selected equipment.
        - `rows_sampled` (int): Rows the state map is built from.
        - `equipment_count` (int)
        - `features_used` (list)
        - `features_dropped` (list): Constant features left out.
        - `n_neighbors` (int)
        - `min_dist` (float)
        - `metric` (string)
        - `n_components` (int)
        - `min_cluster_size` (int)
        - `cluster_structure` (string): distinct or continuous.
        - `n_clusters` (int): Number of states found (noise not counted).
        - `noise_points` (int)
        - `noise_pct` (float)
        - `score` (float): Quality score of the map, 0 to 1.
        - `trustworthiness` (float)
        - `distance_correlation` (float)
        - `silhouette` (float)
        - `hdbscan_validity` (float)
        - `rows_labelled` (int): Rows that got a state: every selected row.
        - `noise_pct_all_rows` (float): Share of all labelled rows left as noise.
        - `state_changes` (int): Changes from one state to another over all rows.
        - `scaling` (string): standard or robust.
        - `assignment_agreement_pct` (float): How often the nearest-neighbour vote that labels the
          rows outside the sample gives back a sampled row's own state when that row is left out,
          in percent.
        - `stability_runs` (int): Repeat runs with other seeds actually made.
        - `stability_ari_mean` (float): Mean adjusted Rand index of the repeat runs against this
          run, -1 to 1 (1 = the same states); null without stability checks.
        - `stability_ari_min` (float): Lowest adjusted Rand index of the repeat runs.
        - `stability_min_jaccard` (float): Stability of the least stable state, 0 to 1 (below 0.5
          it is unstable).
        - `n_trials` (int)
        - `trials_failed` (int)
        - `best_trial` (int): 0-based number of the best trial.
        - `search_objective` (float): Search objective of the best trial, 0 to 1.

        Tables, read with `result.table(name)`:

        - `embedding`: One row per sampled reading, in sample order: its place on the state map,
          its state, and the raw value of every feature used (one column per feature).
        - `clusters`: One row per state, ascending, noise (-1) last.
        - `quality`: The quality score of the map and its four components (0 to 1, higher is
          better).
        - `sampling`: One row per equipment: rows it has and rows that went into the sample.
        - `state_timeline`: One row per spell: a run of consecutive rows of one equipment in one
          state, over every row. A spell ends when the state changes, at a gap in the data and at
          the end of the equipment's data. Ordered by equipment, then time.
        - `state_dwell`: One row per state (noise last): how often and how long the fleet stays in
          it.
        - `state_transitions`: Transition matrix: one row per ordered pair of different states
          (noise left out).
        - `time_in_state`: One row per equipment and state it was in (noise last).
        - `trials`: One row per search trial, in the order tried.

        Charts, drawn with `result.plot(id)`:

        - `state_map`: State map
        - `state_map_3d`: State map (3-D)
        - `cluster_sizes`: State sizes
        - `states_over_time`: States over time
        - `quality`: Map quality
        - `time_in_state`: Time in each state
        - `state_transitions`: State changes
        - `state_dwell`: How long each state lasts
        - `tuning_history`: Search history

        Outputs you can save as datasets with `save_derived=`:

        - `state_labels`: Every selected row with its state-map coordinates (umap_1, umap_2, umap_3
          for a 3-D map), state (cluster; 1-based, -1 is noise), membership_probability (0 to 1)
          and in_sample (whether the row was in the sample the map was built from; the other rows
          take the state of their nearest sampled rows).

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals that describe the operating state. At least two are needed. Default:
                chosen from the data.
            equipment_ids: Equipment to include in the state map. Default: chosen from the data.
            n_trials: Number of settings the search tries. More trials take longer. Allowed: from 5
                up to 200. Default: `20`.
            min_cluster_size: Fewest points that may form a state. Larger values give fewer,
                broader states. Allowed: from 2 up to 500. Default: `5`.
            max_rows: Total number of rows sampled across all equipment. Run time grows with the
                square of this number. Allowed: from 50 up to 20000. Default: `200`.
            min_rows_per_equipment: Every equipment contributes at least this many rows, whatever
                the budget. Allowed: from 1 up to 1000. Default: `10`. Advanced.
            sampling_method: How the rows of each equipment are picked when it has more than its
                share. One of `"even"` (Evenly across the whole timeline), `"stride_head"` (Every
                k-th row from the start (can miss the latest rows)). Default: `"even"`. Advanced.
            metrics: Distance metrics the search may choose from. Default: `["euclidean",
                "manhattan", "cosine", "mahalanobis", "canberra", "correlation"]`. Advanced.
            n_neighbors_max: Upper bound of the neighbourhood sizes the search tries. Never more
                than the number of sampled rows minus one. Allowed: from 3 up to 200. Default:
                `100`. Advanced.
            n_components: Number of dimensions of the state map. One of `2`, `3`. Default: `2`.
                Advanced.
            min_samples: How dense a region must be to count as a state. Larger values label more
                points as noise. Allowed: from 1 up to 500. Default: chosen from the data.
                Advanced.
            cluster_selection_method: How states are cut from the density tree. One of `"auto"`
                (Automatic (from the shape of the map)), `"eom"` (Excess of mass: fewer, larger
                states), `"leaf"` (Leaf: more, finer states). Default: `"auto"`. Advanced.
            scaling: How the features are put on a common scale before the map is built. Robust
                scaling uses the median and interquartile range, so rare spikes do not squeeze the
                ordinary readings together. One of `"standard"` (Standard: mean and standard
                deviation), `"robust"` (Robust: median and interquartile range (for data with
                spikes)). Default: `"standard"`. Advanced.
            stability_runs: Extra runs with other random seeds that check whether the same states
                come back. 0 skips the check; each run takes about as long as building one map.
                Allowed: from 0 up to 10. Default: `0`.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "optimise",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                equipment_ids=equipment_ids,
                n_trials=n_trials,
                min_cluster_size=min_cluster_size,
                max_rows=max_rows,
                min_rows_per_equipment=min_rows_per_equipment,
                sampling_method=sampling_method,
                metrics=metrics,
                n_neighbors_max=n_neighbors_max,
                n_components=n_components,
                min_samples=min_samples,
                cluster_selection_method=cluster_selection_method,
                scaling=scaling,
                stability_runs=stability_runs,
            ),
        )

    def embed_and_cluster(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        n_neighbors: int | Unset = UNSET,
        min_dist: float | Unset = UNSET,
        metric: Literal[
            "euclidean", "manhattan", "cosine", "mahalanobis", "canberra", "correlation"
        ]
        | Unset = UNSET,
        min_cluster_size: int | Unset = UNSET,
        find_state_size: bool | Unset = UNSET,
        max_rows: int | Unset = UNSET,
        min_rows_per_equipment: int | Unset = UNSET,
        sampling_method: Literal["even", "stride_head"] | Unset = UNSET,
        n_components: Literal[2, 3] | Unset = UNSET,
        min_samples: int | Unset | None = UNSET,
        cluster_selection_method: Literal["auto", "eom", "leaf"] | Unset = UNSET,
        scaling: Literal["standard", "robust"] | Unset = UNSET,
        stability_runs: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Embed with chosen settings.

        Builds the state map with the UMAP settings you choose, scores it and groups it into
        states.

        Use it to explore settings by hand or to reproduce a map found by the search: the same
        settings, sampling and seed give the same map. Key settings: `n_neighbors` (larger keeps
        the global layout, smaller shows local detail), `min_dist` (how tightly points pack),
        `metric`, and `min_cluster_size` (the smallest group that counts as a state). The quality
        score is the one the search uses, so runs can be compared. Save `state_labels` to explain
        the states.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 10 rows.
        - Needs at least two numeric features that vary. The map is built from a balanced sample of
          the rows (row budget in the config); every other row then takes the state of its nearest
          sampled rows, so every row gets a state.

        What the result holds:

        `result.summary` holds:

        - `rows_available` (int): Rows of the selected equipment.
        - `rows_sampled` (int): Rows the state map is built from.
        - `equipment_count` (int)
        - `features_used` (list)
        - `features_dropped` (list): Constant features left out.
        - `n_neighbors` (int)
        - `min_dist` (float)
        - `metric` (string)
        - `n_components` (int)
        - `min_cluster_size` (int)
        - `cluster_structure` (string): distinct or continuous.
        - `n_clusters` (int): Number of states found (noise not counted).
        - `noise_points` (int)
        - `noise_pct` (float)
        - `score` (float): Quality score of the map, 0 to 1.
        - `trustworthiness` (float)
        - `distance_correlation` (float)
        - `silhouette` (float)
        - `hdbscan_validity` (float)
        - `rows_labelled` (int): Rows that got a state: every selected row.
        - `noise_pct_all_rows` (float): Share of all labelled rows left as noise.
        - `state_changes` (int): Changes from one state to another over all rows.
        - `scaling` (string): standard or robust.
        - `assignment_agreement_pct` (float): How often the nearest-neighbour vote that labels the
          rows outside the sample gives back a sampled row's own state when that row is left out,
          in percent.
        - `stability_runs` (int): Repeat runs with other seeds actually made.
        - `stability_ari_mean` (float): Mean adjusted Rand index of the repeat runs against this
          run, -1 to 1 (1 = the same states); null without stability checks.
        - `stability_ari_min` (float): Lowest adjusted Rand index of the repeat runs.
        - `stability_min_jaccard` (float): Stability of the least stable state, 0 to 1 (below 0.5
          it is unstable).

        Tables, read with `result.table(name)`:

        - `embedding`: One row per sampled reading, in sample order: its place on the state map,
          its state, and the raw value of every feature used (one column per feature).
        - `clusters`: One row per state, ascending, noise (-1) last.
        - `quality`: The quality score of the map and its four components (0 to 1, higher is
          better).
        - `sampling`: One row per equipment: rows it has and rows that went into the sample.
        - `state_timeline`: One row per spell: a run of consecutive rows of one equipment in one
          state, over every row. A spell ends when the state changes, at a gap in the data and at
          the end of the equipment's data. Ordered by equipment, then time.
        - `state_dwell`: One row per state (noise last): how often and how long the fleet stays in
          it.
        - `state_transitions`: Transition matrix: one row per ordered pair of different states
          (noise left out).
        - `time_in_state`: One row per equipment and state it was in (noise last).

        Charts, drawn with `result.plot(id)`:

        - `state_map`: State map
        - `state_map_3d`: State map (3-D)
        - `cluster_sizes`: State sizes
        - `states_over_time`: States over time
        - `quality`: Map quality
        - `time_in_state`: Time in each state
        - `state_transitions`: State changes
        - `state_dwell`: How long each state lasts

        Outputs you can save as datasets with `save_derived=`:

        - `state_labels`: Every selected row with its state-map coordinates (umap_1, umap_2, umap_3
          for a 3-D map), state (cluster; 1-based, -1 is noise), membership_probability (0 to 1)
          and in_sample (whether the row was in the sample the map was built from; the other rows
          take the state of their nearest sampled rows).

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals that describe the operating state. At least two are needed. Default:
                chosen from the data.
            equipment_ids: Equipment to include in the state map. Default: chosen from the data.
            n_neighbors: How many nearby points shape each point's position. Small values show fine
                detail, large values the overall structure. Allowed: from 3 up to 200. Default:
                `15`.
            min_dist: How tightly points are packed. Small values give tighter groups. Allowed:
                from 0 up to 0.99. Default: `0.1`.
            metric: How the similarity of two readings is measured. One of `"euclidean"`
                (Euclidean: straight-line distance. Good all-rounder for most data.), `"manhattan"`
                (Manhattan: grid-like distance (like walking city blocks). Good when features are
                independent.), `"cosine"` (Cosine: compares direction, ignores magnitude. Good for
                comparing patterns/trends.), `"mahalanobis"` (Mahalanobis: accounts for
                correlations between features. Good for correlated data.), `"canberra"` (Canberra:
                sensitive to small changes near zero. Good for sparse data with many zeros.),
                `"correlation"` (Correlation: similar to cosine but centered. Good for comparing
                relative patterns.). Default: `"euclidean"`.
            min_cluster_size: Fewest points that may form a state. Larger values give fewer,
                broader states. Allowed: from 2 up to 500. Default: `5`.
            find_state_size: Try a range of minimum state sizes on the finished map and keep the
                one that gives the clearest states (well separated, little noise). The minimum
                state size above is then ignored; the one chosen is in the result. Default:
                `False`.
            max_rows: Total number of rows sampled across all equipment. Run time grows with the
                square of this number. Allowed: from 50 up to 20000. Default: `200`.
            min_rows_per_equipment: Every equipment contributes at least this many rows, whatever
                the budget. Allowed: from 1 up to 1000. Default: `10`. Advanced.
            sampling_method: How the rows of each equipment are picked when it has more than its
                share. One of `"even"` (Evenly across the whole timeline), `"stride_head"` (Every
                k-th row from the start (can miss the latest rows)). Default: `"even"`. Advanced.
            n_components: Number of dimensions of the state map. One of `2`, `3`. Default: `2`.
                Advanced.
            min_samples: How dense a region must be to count as a state. Larger values label more
                points as noise. Allowed: from 1 up to 500. Default: chosen from the data.
                Advanced.
            cluster_selection_method: How states are cut from the density tree. One of `"auto"`
                (Automatic (from the shape of the map)), `"eom"` (Excess of mass: fewer, larger
                states), `"leaf"` (Leaf: more, finer states). Default: `"auto"`. Advanced.
            scaling: How the features are put on a common scale before the map is built. Robust
                scaling uses the median and interquartile range, so rare spikes do not squeeze the
                ordinary readings together. One of `"standard"` (Standard: mean and standard
                deviation), `"robust"` (Robust: median and interquartile range (for data with
                spikes)). Default: `"standard"`. Advanced.
            stability_runs: Extra runs with other random seeds that check whether the same states
                come back. 0 skips the check; each run takes about as long as building one map.
                Allowed: from 0 up to 10. Default: `0`.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "embed_and_cluster",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                equipment_ids=equipment_ids,
                n_neighbors=n_neighbors,
                min_dist=min_dist,
                metric=metric,
                min_cluster_size=min_cluster_size,
                find_state_size=find_state_size,
                max_rows=max_rows,
                min_rows_per_equipment=min_rows_per_equipment,
                sampling_method=sampling_method,
                n_components=n_components,
                min_samples=min_samples,
                cluster_selection_method=cluster_selection_method,
                scaling=scaling,
                stability_runs=stability_runs,
            ),
        )

    def recluster(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        embedding_columns: list[str] | Unset | None = UNSET,
        min_cluster_size: int | Unset = UNSET,
        find_state_size: bool | Unset = UNSET,
        min_samples: int | Unset | None = UNSET,
        cluster_selection_method: Literal["auto", "eom", "leaf"] | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Re-cluster an existing map.

        Groups an existing state map into states again, without recomputing the map.

        Use it when the map is right but the states are too fine or too coarse. Run it on a saved
        state-labels dataset and change `min_cluster_size` (larger gives fewer states),
        `min_samples` (larger marks more rows as unassigned) or `cluster_selection_method` (`leaf`
        gives many small states, `eom` fewer large ones). Every row of the dataset is used. No
        quality score is computed, because the data the map was built from is not part of the run.

        Typical run time: seconds.

        Data needed:

        - The dataset must have a `state_labels` column mapped.
        - The dataset needs the columns `umap_1`, `umap_2`.
        - At least 10 rows.
        - Needs the map columns umap_1 and umap_2 (an export with UMAP1 and UMAP2 works when they
          are named in the config).

        What the result holds:

        `result.summary` holds:

        - `rows_available` (int): Rows of the selected equipment.
        - `rows_sampled` (int): Rows the state map is built from.
        - `equipment_count` (int)
        - `features_used` (list)
        - `features_dropped` (list): Constant features left out.
        - `n_neighbors` (int)
        - `min_dist` (float)
        - `metric` (string)
        - `n_components` (int)
        - `min_cluster_size` (int)
        - `cluster_structure` (string): distinct or continuous.
        - `n_clusters` (int): Number of states found (noise not counted).
        - `noise_points` (int)
        - `noise_pct` (float)
        - `score` (float): Quality score of the map, 0 to 1.
        - `trustworthiness` (float)
        - `distance_correlation` (float)
        - `silhouette` (float)
        - `hdbscan_validity` (float)
        - `rows_labelled` (int): Rows that got a state: every selected row.
        - `noise_pct_all_rows` (float): Share of all labelled rows left as noise.
        - `state_changes` (int): Changes from one state to another over all rows.

        Tables, read with `result.table(name)`:

        - `embedding`: One row per sampled reading, in sample order: its place on the state map,
          its state, and the raw value of every feature used (one column per feature).
        - `clusters`: One row per state, ascending, noise (-1) last.
        - `quality`: The quality score of the map and its four components (0 to 1, higher is
          better).
        - `sampling`: One row per equipment: rows it has and rows that went into the sample.
        - `state_timeline`: One row per spell: a run of consecutive rows of one equipment in one
          state, over every row. A spell ends when the state changes, at a gap in the data and at
          the end of the equipment's data. Ordered by equipment, then time.
        - `state_dwell`: One row per state (noise last): how often and how long the fleet stays in
          it.
        - `state_transitions`: Transition matrix: one row per ordered pair of different states
          (noise left out).
        - `time_in_state`: One row per equipment and state it was in (noise last).

        Charts, drawn with `result.plot(id)`:

        - `state_map`: State map
        - `cluster_sizes`: State sizes
        - `states_over_time`: States over time
        - `time_in_state`: Time in each state
        - `state_transitions`: State changes
        - `state_dwell`: How long each state lasts

        Outputs you can save as datasets with `save_derived=`:

        - `state_labels`: Every selected row with its state-map coordinates (umap_1, umap_2, umap_3
          for a 3-D map), state (cluster; 1-based, -1 is noise), membership_probability (0 to 1)
          and in_sample (whether the row was in the sample the map was built from; the other rows
          take the state of their nearest sampled rows).

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            embedding_columns: The two or three columns that hold the coordinates of the state map.
                Default: chosen from the data.
            min_cluster_size: Fewest points that may form a state. Larger values give fewer,
                broader states. Allowed: from 2 up to 500. Default: `5`.
            find_state_size: Try a range of minimum state sizes on the finished map and keep the
                one that gives the clearest states (well separated, little noise). The minimum
                state size above is then ignored; the one chosen is in the result. Default:
                `False`.
            min_samples: How dense a region must be to count as a state. Larger values label more
                points as noise. Allowed: from 1 up to 500. Default: chosen from the data.
                Advanced.
            cluster_selection_method: How states are cut from the density tree. One of `"auto"`
                (Automatic (from the shape of the map)), `"eom"` (Excess of mass: fewer, larger
                states), `"leaf"` (Leaf: more, finer states). Default: `"auto"`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "recluster",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                embedding_columns=embedding_columns,
                min_cluster_size=min_cluster_size,
                find_state_size=find_state_size,
                min_samples=min_samples,
                cluster_selection_method=cluster_selection_method,
            ),
        )


class Explainability(ModuleNamespace):
    """State Explainability (`explainability`).

    What makes each operating state different.

    Answers: what makes each operating state different from the others? Use it after Equipment
    State Mapping, on the saved `state_labels` dataset (or any dataset with a state column, named
    in `cluster_column`). Look at `cluster_overview` first, then ask which features drive a state
    (`feature_impact`), how features relate inside it (`cluster_correlations`) and how their values
    are spread (`distributions`).

    Operations:

    - `cluster_overview`: State overview.
    - `feature_impact`: Feature impact.
    - `cluster_correlations`: Correlations within states.
    - `distributions`: Distributions across states.
    """

    def cluster_overview(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        cluster_column: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        embedding_columns: list[str] | Unset | None = UNSET,
        color_options: list[str] | Unset | None = UNSET,
        boundary_min_points: int | Unset = UNSET,
        boundary_max_radius: float | Unset = UNSET,
        boundary_min_density: float | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """State overview.

        The states in the 2-D embedding, their sizes and how each feature sits in them.

        Start here. Each point is a row of the data; points that sit together behave alike. Colour
        the points by a signal to see which states it separates, and read the state profile to see
        which features run high or low in each state. Key settings: `cluster_column` and
        `embedding_columns` (found automatically on a saved `state_labels` dataset),
        `color_options` (the signals offered for colouring).

        Typical run time: seconds.

        Data needed:

        - The dataset must have a `state_labels` column mapped.
        - The dataset needs the columns `cluster`, `umap_1`, `umap_2`.
        - Needs a dataset with one cluster label per row, normally the state_labels dataset saved
          from state_mapping. The columns are named in the config, so an export with Cluster, UMAP1
          and UMAP2 works too.

        What the result holds:

        `result.summary` holds:

        - `rows` (int)
        - `n_clusters` (int): States, not counting noise.
        - `noise_points` (int)
        - `noise_pct` (float)
        - `largest_cluster` (int)
        - `largest_cluster_share_pct` (float)
        - `equipment_count` (int)

        Tables, read with `result.table(name)`:

        - `points`: One row per data row in the embedding, with the columns offered as colour
          options.
        - `clusters`: One row per state: size and boundary circle. Noise comes last.
        - `cluster_feature_means`: One row per state and feature: how the feature sits in the state
          against the rest.
        - `state_descriptions`: One row per state (noise last): the state in a sentence.

        Charts, drawn with `result.plot(id)`:

        - `pattern_explorer`: Pattern explorer
        - `cluster_sizes`: Rows per state
        - `cluster_profile`: State profile
        - `state_descriptions`: The states in words

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            cluster_column: Column holding the state (cluster) label of each row; -1 marks noise.
                Default: chosen from the data.
            features: Signals summarised per state in the state profile. Default: chosen from the
                data.
            embedding_columns: The two columns holding the 2-D embedding coordinates. Default:
                chosen from the data.
            color_options: Columns the viewer may colour the points by, besides the state. Default:
                chosen from the data.
            boundary_min_points: States with fewer rows than this get no boundary circle. Allowed:
                from 3. Default: `5`. Advanced.
            boundary_max_radius: Upper limit of a boundary circle's radius, in embedding units.
                Allowed: above 0. Default: `3.0`. Advanced.
            boundary_min_density: A boundary is drawn only when the points per unit area inside it
                exceed this. Allowed: from 0. Default: `0.2`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "cluster_overview",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                cluster_column=cluster_column,
                features=features,
                embedding_columns=embedding_columns,
                color_options=color_options,
                boundary_min_points=boundary_min_points,
                boundary_max_radius=boundary_max_radius,
                boundary_min_density=boundary_min_density,
            ),
        )

    def feature_impact(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        cluster_column: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        clusters: list[int] | Unset | None = UNSET,
        min_importance_ratio: float | Unset = UNSET,
        n_estimators: int | Unset = UNSET,
        max_rows: int | Unset | None = UNSET,
        holdout_folds: int | Unset = UNSET,
        min_holdout_accuracy: float | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Feature impact.

        Which features tell each state from the rest, from a model explained with SHAP.

        For every chosen state a small model learns to tell its rows from all others. The bars show
        how much each feature drives that decision; the colour says whether higher or lower values
        push the model towards the state. Each model is also checked on stretches of time it did
        not see: a state whose held-out balanced accuracy is below the trust threshold is flagged,
        and its bars should not be relied on. Key settings: `clusters` (which states to explain;
        default all), `features` (default the dataset's features), `max_rows` (rows sampled for the
        models; more is slower but steadier).

        Typical run time: tens_of_seconds. Needs the `explain` extra on the server.

        Data needed:

        - The dataset must have a `state_labels` column mapped.
        - The dataset needs the columns `cluster`.
        - At least 3 rows.
        - Needs a dataset with one cluster label per row, normally the state_labels dataset saved
          from state_mapping. The columns are named in the config, so an export with Cluster, UMAP1
          and UMAP2 works too.

        What the result holds:

        `result.summary` holds:

        - `clusters_analysed` (list)
        - `features_used` (int)
        - `rows_used` (int)
        - `top_feature_overall` (string): Highest mean importance share across the states.
        - `surrogate_min_accuracy` (float): Lowest held-out balanced accuracy among the per-state
          models, 0-1 (0.5 is guessing); null when it cannot be measured.
        - `surrogate_min_training_accuracy` (float): Lowest accuracy of the per-state models on the
          rows they were fitted on.
        - `unreliable_states` (int): States whose held-out balanced accuracy is below the trust
          threshold.

        Tables, read with `result.table(name)`:

        - `importance`: One row per analysed state and feature, ordered by state and rank.
        - `cluster_stats`: One row per analysed state and feature: the state against all other
          rows.
        - `model_quality`: One row per analysed state: how well its surrogate model separates it.

        Charts, drawn with `result.plot(id)`:

        - `feature_importance`: Feature impact per state
        - `importance_matrix`: Feature impact across states
        - `importance_table`: Feature impact
        - `cluster_stats`: State statistics
        - `model_quality`: How far to trust each explanation

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            cluster_column: Column holding the state (cluster) label of each row; -1 marks noise.
                Default: chosen from the data.
            features: Signals the surrogate model may use to tell a state from the rest. Default:
                chosen from the data.
            clusters: Cluster ids to analyse; -1 (noise) is analysed only when listed. Default:
                chosen from the data.
            min_importance_ratio: Features whose importance is at most this fraction of the state's
                largest importance are marked as not significant. Allowed: from 0 up to 1. Default:
                `0.01`.
            n_estimators: Number of trees in each surrogate random forest. Allowed: from 10 up to
                1000. Default: `100`. Advanced.
            max_rows: Upper limit of rows used; above it each state contributes rows spread evenly
                over its occurrences, in proportion to its size. Empty uses every row. Allowed:
                from 100. Default: chosen from the data. Advanced.
            holdout_folds: The model of each state is refitted this many times, each time without
                one stretch of every equipment's timeline, and scored on the rows it did not see.
                More folds take longer. Allowed: from 2 up to 10. Default: `5`. Advanced.
            min_holdout_accuracy: Held-out balanced accuracy a state's model needs for its
                explanation to be trusted; below it the state is flagged. 0.5 is no better than
                guessing. Allowed: from 0.5 up to 1. Default: `0.7`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "feature_impact",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                cluster_column=cluster_column,
                features=features,
                clusters=clusters,
                min_importance_ratio=min_importance_ratio,
                n_estimators=n_estimators,
                max_rows=max_rows,
                holdout_folds=holdout_folds,
                min_holdout_accuracy=min_holdout_accuracy,
            ),
        )

    def cluster_correlations(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        cluster_column: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        clusters: list[int] | Unset | None = UNSET,
        correlation_threshold: float | Unset = UNSET,
        method: Literal["pearson", "spearman", "kendall"] | Unset = UNSET,
        min_pair_rows: int | Unset = UNSET,
        significance_level: float | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Correlations within states.

        How the features move together inside each state, and which form groups.

        Features that are strongly correlated inside a state carry the same information there.
        Compare two states to see relationships that hold in one and break in the other: the
        comparison tests each change and marks the significant ones after allowing for the many
        pairs tested. Raise `correlation_threshold` to keep only the tightest groups. Key settings:
        `clusters` (the states to compare), `method` (`pearson` for straight-line relationships,
        `spearman` for any steady rise or fall).

        Typical run time: seconds.

        Data needed:

        - The dataset must have a `state_labels` column mapped.
        - The dataset needs the columns `cluster`.
        - At least 3 rows.
        - Needs a dataset with one cluster label per row, normally the state_labels dataset saved
          from state_mapping. The columns are named in the config, so an export with Cluster, UMAP1
          and UMAP2 works too.

        What the result holds:

        `result.summary` holds:

        - `clusters_analysed` (list)
        - `features_used` (int)
        - `correlation_threshold` (float)
        - `strongest_pair` (string)
        - `strongest_correlation` (float): -1 to 1.
        - `groups_total` (int)
        - `significant_differences` (int): Feature pairs whose correlation differs significantly
          between the two states.

        Tables, read with `result.table(name)`:

        - `correlations`: One row per analysed state and feature pair: the full square matrix.
        - `feature_groups`: One row per analysed state and feature with the feature's group in that
          state.
        - `correlation_differences`: Filled when exactly two states are analysed: feature pairs by
          the evidence that their correlation differs (smallest p-value first, then the largest
          change); pairs not tested last.

        Charts, drawn with `result.plot(id)`:

        - `correlation_heatmap`: Correlations within states
        - `feature_groups`: Feature groups per state
        - `correlation_differences`: Where the two states differ

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            cluster_column: Column holding the state (cluster) label of each row; -1 marks noise.
                Default: chosen from the data.
            features: Signals whose correlations are computed inside each state. Default: chosen
                from the data.
            clusters: Cluster ids to analyse; -1 (noise) is analysed only when listed. Default:
                chosen from the data.
            correlation_threshold: Feature pairs whose absolute correlation is above this form
                feature groups. Allowed: from 0 up to 1. Default: `0.75`.
            method: How the correlation between two features is measured. One of `"pearson"`,
                `"spearman"`, `"kendall"`. Default: `"pearson"`. Advanced.
            min_pair_rows: Fewest rows with both values present for a correlation to be reported
                and compared between states. Allowed: from 3 up to 10000. Default: `10`. Advanced.
            significance_level: A change in correlation between two states counts as significant
                when its false-discovery-adjusted p-value (q-value) is below this. Allowed: above 0
                up to 0.5. Default: `0.05`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "cluster_correlations",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                cluster_column=cluster_column,
                features=features,
                clusters=clusters,
                correlation_threshold=correlation_threshold,
                method=method,
                min_pair_rows=min_pair_rows,
                significance_level=significance_level,
            ),
        )

    def distributions(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        cluster_column: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        include_noise: bool | Unset = UNSET,
        whisker_k: float | Unset = UNSET,
        max_outliers_per_box: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Distributions across states.

        Box plots of the chosen features, one box per state.

        Boxes that do not overlap mark a feature that separates the states; boxes at the same level
        mark one that does not. Points beyond the whiskers are unusual rows. Key settings:
        `features` (the signals to plot), `include_noise` (show the rows no state claimed),
        `whisker_k` (how far whiskers reach, in interquartile ranges).

        Typical run time: seconds.

        Data needed:

        - The dataset must have a `state_labels` column mapped.
        - The dataset needs the columns `cluster`.
        - Needs a dataset with one cluster label per row, normally the state_labels dataset saved
          from state_mapping. The columns are named in the config, so an export with Cluster, UMAP1
          and UMAP2 works too.

        What the result holds:

        `result.summary` holds:

        - `features` (list)
        - `clusters` (list)
        - `rows` (int)

        Tables, read with `result.table(name)`:

        - `box_stats`: One row per feature and state: the numbers of its box plot.
        - `box_outliers`: One row per outlier point shown (at most the configured number per box).

        Charts, drawn with `result.plot(id)`:

        - `distributions`: Distributions across states
        - `box_stats`: Distribution statistics

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            cluster_column: Column holding the state (cluster) label of each row; -1 marks noise.
                Default: chosen from the data.
            features: Signals to compare across states, one box plot panel each. Default: chosen
                from the data.
            include_noise: Whether the rows labelled as noise (-1) get a box of their own. Default:
                `True`.
            whisker_k: Whiskers reach the most extreme value within this many interquartile ranges
                of the quartiles. Allowed: above 0. Default: `1.5`. Advanced.
            max_outliers_per_box: Outlier points kept per box, the most extreme first; the true
                count is always reported. Allowed: from 0 up to 5000. Default: `200`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "distributions",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                cluster_column=cluster_column,
                features=features,
                include_noise=include_noise,
                whisker_k=whisker_k,
                max_outliers_per_box=max_outliers_per_box,
            ),
        )


class ChangeDetection(ModuleNamespace):
    """Change Detection (`change_detection`).

    Finds when a signal starts behaving differently, per equipment, and checks whether those
    changes line up with known events.

    Answers: *when did this asset start behaving differently, and do those changes line up with
    known events?* A smoothed control chart (EWMA) gives every row a confidence score; a change is
    a run of rows whose confidence is at or beyond +1 or -1.

    Typical flow: `tune` (or `detect` with your own settings) → save the `change_scores` dataset →
    `generate_alerts` to combine features into alerts and score them against events →
    `cluster_change_types` to group the changes by shape.

    Operations:

    - `tune`: Tune detection.
    - `detect`: Detect changes.
    - `generate_alerts`: Generate alerts.
    - `cluster_change_types`: Cluster change types.
    """

    def tune(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        direction: Literal["both", "positive", "negative"] | Unset = UNSET,
        objective: Literal["auto", "change_count", "recall", "precision", "f1"] | Unset = UNSET,
        min_positive_changes: int | Unset = UNSET,
        max_positive_changes: int | Unset = UNSET,
        min_negative_changes: int | Unset = UNSET,
        max_negative_changes: int | Unset = UNSET,
        min_changes: int | Unset = UNSET,
        min_days_to_event: float | Unset = UNSET,
        max_lead_days: float | Unset | None = UNSET,
        reset_after_gap_days: float | Unset | None = UNSET,
        reset_after_events: bool | Unset = UNSET,
        n_trials: int | Unset = UNSET,
        pre_n: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Tune detection.

        Searches the EWMA settings of each chosen feature, against the linked events or towards a
        wanted number of changes, and applies the best ones.

        **When to use.** Start here: it finds how sensitive the detector should be for each
        feature. With events linked it maximises F1 (or recall or precision) of the changes against
        the events; without events it looks for the most changes inside the range you allow. One
        feature is a univariate analysis, two to five a multivariate one.

        **Reading the output.** `changes` lists every run of rows whose confidence is at or beyond
        +1 (a positive change) or -1 (a negative change), per feature and equipment; `parameters`
        gives the settings and how many changes they produce. The settings apply to all equipment.
        Next: `generate_alerts` on the `change_scores` dataset to turn the scores into alerts, or
        `cluster_change_types` to group the changes by shape.

        **With events.** A change detects an event when it starts at most `max_lead_days` before it
        and ends no more than `min_days_to_event` days before it; `changes` gives each change's
        status and lead time, `events_evaluated` each event's outcome (events that cannot be
        detected, such as those in the first rows that set the baseline, are marked excluded and
        left out of recall), and `performance_by_equipment` the results and false alarms per month
        of each equipment. `trials` and the tuning-history chart show every combination tried.
        Scores are percentages (0-100) for the event metrics and counts for the change-count
        metric. The tuned scores are measured on the same events the settings were chosen on, so
        they flatter; `holdout_recall_pct`, `holdout_precision_pct` and `holdout_f1_pct` re-choose
        the settings with each event hidden in turn and are the fairer estimate (`holdout_folds`
        shows each case).

        Typical run time: minutes.

        Data needed:

        - At least 30 rows.
        - Events are optional: the linked events dataset is used when there is one.
        - Events change the default objective from change count to F1.

        What the result holds:

        `result.summary` holds:

        - `features_tuned` (int)
        - `features` (list)
        - `objective` (string): The metric maximised (resolved).
        - `direction` (string)
        - `events_used` (bool): Whether the objective scored against events.
        - `n_trials` (int): Trials per feature.
        - `total_changes` (int): Changes over all features and equipment.
        - `positive_changes` (int)
        - `negative_changes` (int)
        - `best_score` (float): Mean of the per-feature best objective values.
        - `equipment_count` (int)
        - `tp` (int): Events detected (null without events).
        - `fn` (int): Events missed (null without events).
        - `fp` (int): Detections without an event after them (null without events).
        - `recall_pct` (float): 0-100; null without events.
        - `precision_pct` (float): 0-100; null without events.
        - `f1_pct` (float): 0-100; null without events.
        - `lead_time_min_days` (float): Null without detected events.
        - `lead_time_p10_days` (float)
        - `lead_time_median_days` (float)
        - `lead_time_p90_days` (float)
        - `lead_time_max_days` (float)
        - `events_detectable` (int): Events that could be detected (the recall denominator).
        - `events_excluded` (int): Events left out because they could not be detected (before the
          data or its warm-up, after it ends, or on equipment without data).
        - `max_lead_days` (float): Longest warning time counted, in days.
        - `holdout_recall_pct` (float): Share of events found by settings tuned without them (leave
          one event out); null with fewer than two events.
        - `holdout_precision_pct` (float): Precision of the held-out settings.
        - `holdout_f1_pct` (float): F1 of the held-out settings.
        - `holdout_parameter_changes` (int): Folds whose chosen settings differ from the ones tuned
          on every event; many means the choice is unstable.
        - `holdout_folds` (int): Number of held-out events checked.

        Tables, read with `result.table(name)`:

        - `parameters`: One row per feature: its EWMA settings and the changes they produce.
        - `changes`: One row per change (both directions), ordered by feature, equipment and start
          time.
        - `series`: Signal, smoothed trend and confidence per feature and equipment (thinned for
          display).
        - `events`: The linked events (no rows without events).
        - `events_evaluated`: Each linked event with its outcome, per feature (no rows without
          events).
        - `performance_by_equipment`: Detection results per feature and equipment.
        - `holdout_folds`: Leave-one-event-out check: for each event, the settings tuning picks
          when that event is hidden, and whether they still detect it (no rows with fewer than two
          events).
        - `trials`: Every parameter combination tried, per feature in trial order.

        Charts, drawn with `result.plot(id)`:

        - `ewma_series`: Change detection
        - `confidence_series`: Confidence
        - `parameters`: Feature summary
        - `changes`: Changes
        - `tuning_history`: Tuning history

        Outputs you can save as datasets with `save_derived=`:

        - `change_scores`: The dataset plus, per processed feature, the EWMA mean, spread,
          magnitude, smoothed score, confidence and run length. Feed it to generate_alerts or
          cluster_change_types.

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals to tune, each on its own: one is univariate, two to five
                multivariate. Default: chosen from the data.
            direction: Which changes the tuning target counts and the charts show. One of `"both"`,
                `"positive"`, `"negative"`. Default: `"both"`.
            objective: What tuning maximises. Recall, precision and F1 score the changes against
                the linked events; change count looks for the most changes inside the allowed
                range. One of `"auto"` (Automatic), `"change_count"`, `"recall"`, `"precision"`,
                `"f1"` (F1 score). Default: `"auto"`.
            min_positive_changes: Fewest positive changes accepted, counted over all equipment;
                bounds every objective. Allowed: from 0 up to 50. Default: `1`.
            max_positive_changes: Most positive changes accepted, counted over all equipment;
                bounds every objective. Allowed: from 1 up to 50. Default: `5`.
            min_negative_changes: Fewest negative changes accepted, counted over all equipment;
                bounds every objective. Allowed: from 0 up to 50. Default: `1`.
            max_negative_changes: Most negative changes accepted, counted over all equipment;
                bounds every objective. Allowed: from 1 up to 50. Default: `5`.
            min_changes: Fewest changes accepted in the counted direction(s) together, over all
                equipment; bounds every objective. With events, set to the number of events so that
                each one can be found. Allowed: from 0 up to 100. Default: `0`.
            min_days_to_event: A change counts as detecting an event that happens on or after its
                start and at most this many days after its end. Allowed: from 0 days. Default:
                `10.0`. Advanced.
            max_lead_days: Only changes that start at most this many days before an event count as
                warning of it, so long changes that merely overlap an event are not counted as
                detections. Allowed: above 0 days. Default: chosen from the data. Advanced.
            reset_after_gap_days: When the readings of an equipment stop for longer than this many
                days, start learning its normal level again from the readings after the gap.
                Allowed: above 0 days. Default: chosen from the data. Advanced.
            reset_after_events: Start learning the normal level again after every linked event of
                the equipment, for example after a repair or a part change. Default: `False`.
                Advanced.
            n_trials: Number of parameter combinations tried for each feature. Allowed: from 10 up
                to 1000. Default: `120`. Advanced.
            pre_n: How many of the first readings set the normal level; held fixed during the
                search. Allowed: from 3 up to 10000. Default: `14`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "tune",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                direction=direction,
                objective=objective,
                min_positive_changes=min_positive_changes,
                max_positive_changes=max_positive_changes,
                min_negative_changes=min_negative_changes,
                max_negative_changes=max_negative_changes,
                min_changes=min_changes,
                min_days_to_event=min_days_to_event,
                max_lead_days=max_lead_days,
                reset_after_gap_days=reset_after_gap_days,
                reset_after_events=reset_after_events,
                n_trials=n_trials,
                pre_n=pre_n,
            ),
        )

    def detect(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        ewma: list[dict[str, Any]] | Unset | None = UNSET,
        direction: Literal["both", "positive", "negative"] | Unset = UNSET,
        min_days_to_event: float | Unset = UNSET,
        max_lead_days: float | Unset | None = UNSET,
        reset_after_gap_days: float | Unset | None = UNSET,
        reset_after_events: bool | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Detect changes.

        Applies given EWMA settings to each feature and lists the changes; no search.

        **When to use.** When you already know the settings, or to adjust what `tune` found: a
        smaller weight or forget factor reacts only to sustained shifts, a larger one to short
        ones. Linked events are drawn on the charts and the changes are scored against them.

        **Reading the output.** `changes` lists every run of rows whose confidence is at or beyond
        +1 (a positive change) or -1 (a negative change), per feature and equipment; `parameters`
        gives the settings and how many changes they produce. The settings apply to all equipment.
        Next: `generate_alerts` on the `change_scores` dataset to turn the scores into alerts, or
        `cluster_change_types` to group the changes by shape.

        **With events.** A change detects an event when it starts at most `max_lead_days` before it
        and ends no more than `min_days_to_event` days before it; `changes` gives each change's
        status and lead time, `events_evaluated` each event's outcome (events that cannot be
        detected, such as those in the first rows that set the baseline, are marked excluded and
        left out of recall), and `performance_by_equipment` the results and false alarms per month
        of each equipment.

        Typical run time: seconds.

        Data needed:

        - At least 30 rows.
        - Events are optional: the linked events dataset is used when there is one.
        - Events are drawn on the charts and the changes are scored against them.

        What the result holds:

        `result.summary` holds:

        - `features` (list): Features processed.
        - `direction` (string): Direction the charts mark and the objective counts.
        - `total_changes` (int): Changes over all features and equipment.
        - `positive_changes` (int)
        - `negative_changes` (int)
        - `equipment_count` (int)
        - `events_used` (bool)
        - `tp` (int): Events detected (null without events).
        - `fn` (int): Events missed (null without events).
        - `fp` (int): Detections without an event after them (null without events).
        - `recall_pct` (float): 0-100; null without events.
        - `precision_pct` (float): 0-100; null without events.
        - `f1_pct` (float): 0-100; null without events.
        - `lead_time_min_days` (float): Null without detected events.
        - `lead_time_p10_days` (float)
        - `lead_time_median_days` (float)
        - `lead_time_p90_days` (float)
        - `lead_time_max_days` (float)
        - `events_detectable` (int): Events that could be detected (the recall denominator).
        - `events_excluded` (int): Events left out because they could not be detected (before the
          data or its warm-up, after it ends, or on equipment without data).
        - `max_lead_days` (float): Longest warning time counted, in days.

        Tables, read with `result.table(name)`:

        - `parameters`: One row per feature: its EWMA settings and the changes they produce.
        - `changes`: One row per change (both directions), ordered by feature, equipment and start
          time.
        - `series`: Signal, smoothed trend and confidence per feature and equipment (thinned for
          display).
        - `events`: The linked events (no rows without events).
        - `events_evaluated`: Each linked event with its outcome, per feature (no rows without
          events).
        - `performance_by_equipment`: Detection results per feature and equipment.

        Charts, drawn with `result.plot(id)`:

        - `ewma_series`: Change detection
        - `confidence_series`: Confidence
        - `parameters`: Feature summary
        - `changes`: Changes

        Outputs you can save as datasets with `save_derived=`:

        - `change_scores`: The dataset plus, per processed feature, the EWMA mean, spread,
          magnitude, smoothed score, confidence and run length. Feed it to generate_alerts or
          cluster_change_types.

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            ewma: One row of settings per feature to analyse. Default: chosen from the data.
                Each item is a dict with:

                - `feature` (str): The signal these settings apply to. Default: none. Required.
                - `pre_n` (int): How many of the first readings set the normal level the rest is
                  compared with. More readings give a steadier baseline but start detecting later.
                  The suggestion covers about two weeks of readings. Allowed: from 3 up to 10000.
                  Default: `14`.
                - `forget_factor` (float): How quickly the normal level follows the signal, per
                  reading. Small values (0.05) keep a long memory, so slow drifts show as changes;
                  large values (0.5) adapt fast and flag only sudden shifts. Readings taken more
                  often than daily need smaller values for the same memory: the tuning works them
                  out from the sampling. Allowed: from 0.0001 up to 1. Default: `0.1`.
                - `weight` (float): How much each new reading counts. Small values (0.1) smooth out
                  noise and react only to sustained shifts; large values (0.8) react to short ones
                  too. Allowed: from 0.01 up to 1. Default: `0.3`.
                - `threshold` (float): How far the smoothed signal must move from normal before a
                  change is flagged. Higher means fewer, clearer changes; lower catches smaller
                  ones. Allowed: above 0. Default: `1.0`.
                - `mag_limit` (float): Ignore shifts smaller than this, in the signal's own units
                  (0 keeps every shift). Use it to drop changes too small to matter. Allowed: from
                  0. Default: `0.0`.
                - `direction` (Literal["both", "positive", "negative"] | None): Which changes of
                  this signal count: positive, negative or both. Leave empty to use the change
                  direction chosen for the whole run. One of `"both"`, `"positive"`, `"negative"`.
                  Default: chosen from the data.
            direction: Which changes count, for every feature: positive, negative or both. The
                charts mark and, with events, score these; the changes table always lists both. One
                of `"both"`, `"positive"`, `"negative"`. Default: `"both"`.
            min_days_to_event: A change counts as detecting an event that happens on or after its
                start and at most this many days after its end. Allowed: from 0 days. Default:
                `10.0`. Advanced.
            max_lead_days: Only changes that start at most this many days before an event count as
                warning of it, so long changes that merely overlap an event are not counted as
                detections. Allowed: above 0 days. Default: chosen from the data. Advanced.
            reset_after_gap_days: When the readings of an equipment stop for longer than this many
                days, start learning its normal level again from the readings after the gap.
                Allowed: above 0 days. Default: chosen from the data. Advanced.
            reset_after_events: Start learning the normal level again after every linked event of
                the equipment, for example after a repair or a part change. Default: `False`.
                Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "detect",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                ewma=ewma,
                direction=direction,
                min_days_to_event=min_days_to_event,
                max_lead_days=max_lead_days,
                reset_after_gap_days=reset_after_gap_days,
                reset_after_events=reset_after_events,
            ),
        )

    def generate_alerts(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        features: list[str] | Unset | None = UNSET,
        ewma: list[dict[str, Any]] | Unset | None = UNSET,
        direction: Literal["both", "positive", "negative"] | Unset = UNSET,
        objective: Literal["auto", "alert_count", "recall", "precision", "f1"] | Unset = UNSET,
        min_alerts: int | Unset = UNSET,
        max_alerts: int | Unset = UNSET,
        prediction_threshold: float | Unset | None = UNSET,
        counter_threshold: int | Unset | None = UNSET,
        min_days_to_event: float | Unset = UNSET,
        max_lead_days: float | Unset | None = UNSET,
        reset_after_gap_days: float | Unset | None = UNSET,
        reset_after_events: bool | Unset = UNSET,
        evaluation_window: int | Unset = UNSET,
        n_trials: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Generate alerts.

        Combines the confidence scores of the chosen features into one score, raises an alert where
        it stays above a threshold, and scores the alerts against events.

        **When to use.** After `tune` or `detect`, on their `change_scores` dataset (or on raw data
        with EWMA settings). The alert threshold and the number of consecutive rows required are
        tuned unless you fix them.

        **Reading the output.** `alerts` has one row per alert; with events each is a true positive
        (an event follows within the allowed days) or a false positive. `recall_pct`,
        `precision_pct` and `f1_pct` are percentages (0-100). `tp` and `fn` count events, `fp`
        counts alerts, so `tp + fp` is not the number of alerts. Lead times are days from an
        alert's start to the event; an alert that starts more than `max_lead_days` before an event
        does not count as warning of it. Events that could not be detected (before the data or its
        warm-up, after it ends) are listed as excluded and left out of recall.
        `score_contributions` shows which feature drives each alert, `performance_by_equipment` the
        results and false alarms per month of each equipment. When the thresholds were searched,
        the `holdout_*` scores (each event hidden in turn) are the fairer estimate of how they will
        do on new events.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 30 rows.
        - Events are optional: the linked events dataset is used when there is one.
        - Runs on a change_scores dataset, or on raw features when `ewma` is given.

        What the result holds:

        `result.summary` holds:

        - `features` (list)
        - `direction` (string)
        - `objective` (string): The metric maximised (resolved).
        - `events_used` (bool)
        - `prediction_threshold` (float): Alert threshold used.
        - `counter_threshold` (int): Consecutive rows required.
        - `alerts_total` (int)
        - `tp` (int): Events detected (null without events).
        - `fn` (int): Events missed (null without events).
        - `fp` (int): Detections without an event after them (null without events).
        - `recall_pct` (float): 0-100; null without events.
        - `precision_pct` (float): 0-100; null without events.
        - `f1_pct` (float): 0-100; null without events.
        - `lead_time_min_days` (float): Null without detected events.
        - `lead_time_p10_days` (float)
        - `lead_time_median_days` (float)
        - `lead_time_p90_days` (float)
        - `lead_time_max_days` (float)
        - `events_detectable` (int): Events that could be detected (the recall denominator).
        - `events_excluded` (int): Events left out because they could not be detected (before the
          data or its warm-up, after it ends, or on equipment without data).
        - `max_lead_days` (float): Longest warning time counted, in days.
        - `best_score` (float): Objective value of the settings used.
        - `holdout_recall_pct` (float): Share of events found by settings tuned without them (leave
          one event out); null with fewer than two events.
        - `holdout_precision_pct` (float): Precision of the held-out settings.
        - `holdout_f1_pct` (float): F1 of the held-out settings.
        - `holdout_parameter_changes` (int): Folds whose chosen settings differ from the ones tuned
          on every event; many means the choice is unstable.
        - `holdout_folds` (int): Number of held-out events checked.

        Tables, read with `result.table(name)`:

        - `alerts`: One row per alert, ordered by equipment and start time.
        - `events_evaluated`: The events with their outcome (no rows without events).
        - `detections`: Events with their outcome plus the alerts that matched no event, in time
          order.
        - `confusion`: Counts of detected events, missed events and alerts without an event.
        - `score_series`: The combined score per equipment over time (thinned for display).
        - `score_contributions`: Each feature's term in the score, from 10 rows before to 5 rows
          after every alert.
        - `confidence_by_equipment`: Signed confidence statistics per equipment and feature
          (negative values are negative changes).
        - `trials`: Every threshold combination tried (no rows when nothing was tuned).
        - `performance_by_equipment`: Alert results per equipment.
        - `holdout_folds`: Leave-one-event-out check: for each event, the thresholds the search
          picks when that event is hidden, and whether they still detect it (no rows with fewer
          than two events).

        Charts, drawn with `result.plot(id)`:

        - `alerts_timeline`: Alerts over time
        - `confidence_by_equipment`: Confidence by equipment
        - `alert_contributions`: What drives each alert
        - `confusion`: Alerts against events
        - `detections`: Detections
        - `alerts`: Alerts

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            features: Signals whose confidence scores are combined into the alert score. Default:
                chosen from the data.
            ewma: Compute the confidence scores from the raw signals with these settings instead of
                reading them from the dataset. Default: chosen from the data.
                Each item is a dict with:

                - `feature` (str): The signal these settings apply to. Default: none. Required.
                - `pre_n` (int): How many of the first readings set the normal level the rest is
                  compared with. More readings give a steadier baseline but start detecting later.
                  The suggestion covers about two weeks of readings. Allowed: from 3 up to 10000.
                  Default: `14`.
                - `forget_factor` (float): How quickly the normal level follows the signal, per
                  reading. Small values (0.05) keep a long memory, so slow drifts show as changes;
                  large values (0.5) adapt fast and flag only sudden shifts. Readings taken more
                  often than daily need smaller values for the same memory: the tuning works them
                  out from the sampling. Allowed: from 0.0001 up to 1. Default: `0.1`.
                - `weight` (float): How much each new reading counts. Small values (0.1) smooth out
                  noise and react only to sustained shifts; large values (0.8) react to short ones
                  too. Allowed: from 0.01 up to 1. Default: `0.3`.
                - `threshold` (float): How far the smoothed signal must move from normal before a
                  change is flagged. Higher means fewer, clearer changes; lower catches smaller
                  ones. Allowed: above 0. Default: `1.0`.
                - `mag_limit` (float): Ignore shifts smaller than this, in the signal's own units
                  (0 keeps every shift). Use it to drop changes too small to matter. Allowed: from
                  0. Default: `0.0`.
                - `direction` (Literal["both", "positive", "negative"] | None): Which changes of
                  this signal count: positive, negative or both. Leave empty to use the change
                  direction chosen for the whole run. One of `"both"`, `"positive"`, `"negative"`.
                  Default: chosen from the data.
            direction: Alert on positive changes, negative changes or both. A direction set for a
                signal in the EWMA settings takes precedence for that signal. One of `"both"`,
                `"positive"`, `"negative"`. Default: `"both"`.
            objective: What the threshold search maximises. Recall, precision and F1 score the
                alerts against the linked events; alert count looks for the most alerts inside the
                range. One of `"auto"` (Automatic), `"alert_count"`, `"recall"`, `"precision"`,
                `"f1"` (F1 score). Default: `"auto"`.
            min_alerts: Fewest alerts accepted, counted over all equipment; bounds every objective.
                Allowed: from 0. Default: `5`.
            max_alerts: Most alerts accepted, counted over all equipment; bounds every objective.
                Allowed: from 1. Default: `20`.
            prediction_threshold: The combined score must reach this value to raise an alert.
                Allowed: above 0. Default: chosen from the data.
            counter_threshold: Number of consecutive rows at or above the threshold before an alert
                starts. Allowed: from 1 up to 20. Default: chosen from the data.
            min_days_to_event: An alert counts as detecting an event that happens on or after its
                start and at most this many days after its end. Allowed: from 0 days. Default:
                `10.0`. Advanced.
            max_lead_days: Only alerts that start at most this many days before an event count as
                warning of it, so long alerts that merely overlap an event are not counted as
                detections. Allowed: above 0 days. Default: chosen from the data. Advanced.
            reset_after_gap_days: When the readings of an equipment stop for longer than this many
                days, start learning its normal level again from the readings after the gap.
                Allowed: above 0 days. Default: chosen from the data. Advanced.
            reset_after_events: Start learning the normal level again after every linked event of
                the equipment, for example after a repair or a part change. Default: `False`.
                Advanced.
            evaluation_window: Alerts closer together than this many rows are merged into one.
                Allowed: from 1 up to 1000 rows. Default: `1`. Advanced.
            n_trials: Number of threshold combinations tried. Allowed: from 5 up to 500. Default:
                `50`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "generate_alerts",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                features=features,
                ewma=ewma,
                direction=direction,
                objective=objective,
                min_alerts=min_alerts,
                max_alerts=max_alerts,
                prediction_threshold=prediction_threshold,
                counter_threshold=counter_threshold,
                min_days_to_event=min_days_to_event,
                max_lead_days=max_lead_days,
                reset_after_gap_days=reset_after_gap_days,
                reset_after_events=reset_after_events,
                evaluation_window=evaluation_window,
                n_trials=n_trials,
            ),
        )

    def cluster_change_types(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        feature: str | Unset | None = UNSET,
        ewma: dict[str, Any] | Unset | None = UNSET,
        direction: Literal["both", "positive", "negative"] | Unset = UNSET,
        n_clusters: int | Unset | None = UNSET,
        window_before: int | Unset = UNSET,
        window_after: int | Unset = UNSET,
        tags: dict[str, Any] | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Cluster change types.

        Groups the detected changes of one feature by the shape of the signal around them and lets
        you name the groups.

        **When to use.** After `tune` or `detect`, to see whether the changes of a feature fall
        into a few recurring shapes (steps, ramps). It needs at least four changes to choose the
        number of clusters itself.

        **Reading the output.** `cluster_shapes` draws every change with the centre of its cluster;
        a silhouette near 1 means a change fits its cluster well, near 0 or below that it does not.
        Clustering is repeatable, so run again with `tags` (cluster number to change type) to label
        the same clusters.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 30 rows.
        - Runs on a change_scores dataset, or on a raw feature when `ewma` is given.

        What the result holds:

        `result.summary` holds:

        - `feature` (string)
        - `n_changes` (int): Changes clustered.
        - `n_clusters` (int)
        - `n_clusters_automatic` (bool): Whether the number was chosen for you.
        - `silhouette_avg` (float): Mean silhouette, -1 to 1.
        - `tagged_clusters` (int)

        Tables, read with `result.table(name)`:

        - `change_clusters`: One row per clustered change: positive changes first, then negative,
          each by equipment and start time.
        - `cluster_members`: The normalised shape of every change, one row per sample.
        - `cluster_centres`: The centre shape of every cluster.
        - `silhouette_by_k`: Mean silhouette for each number of clusters tried.
        - `cluster_summary`: One row per cluster.

        Charts, drawn with `result.plot(id)`:

        - `cluster_shapes`: Change shapes by cluster
        - `silhouette_by_k`: Silhouette by number of clusters
        - `silhouette_samples`: Silhouette of each change
        - `cluster_summary`: Clusters

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            feature: The signal whose changes are clustered by shape. Default: chosen from the
                data.
            ewma: Compute the confidence scores from the raw signal with these settings instead of
                reading them from the dataset. Default: chosen from the data.
            direction: Which changes to cluster. One of `"both"`, `"positive"`, `"negative"`.
                Default: `"both"`.
            n_clusters: How many shapes to look for. Allowed: from 2 up to 9. Default: chosen from
                the data.
            window_before: Rows of the signal taken before the start of each change. Allowed: from
                0 up to 500 rows. Default: `20`. Advanced.
            window_after: Rows of the signal taken after the end of each change. Allowed: from 0 up
                to 500 rows. Default: `20`. Advanced.
            tags: Name the clusters: cluster number to one of step_down, step_up, stable,
                sustained_step_up, sustained_step_down, ramp_down, ramp_up. Default: empty.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "cluster_change_types",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                feature=feature,
                ewma=ewma,
                direction=direction,
                n_clusters=n_clusters,
                window_before=window_before,
                window_after=window_after,
                tags=tags,
            ),
        )


class Trendability(ModuleNamespace):
    """Feature Trendability (`trendability`).

    Finds the sensors that trend consistently as an asset approaches an event.

    Answers: which sensors trend consistently as an asset approaches an event?

    A cycle is one step of a countdown to an event: 0 at the event, larger further before it. If
    the data already has such a column, run `rank_features` directly. Otherwise link an events
    dataset, run `label_cycles`, save its `cycles` dataset and run `rank_features` on that.

    Operations:

    - `label_cycles`: Label cycles to event.
    - `rank_features`: Rank features by trendability.
    """

    def label_cycles(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        cycle_unit: Literal["hours", "6_hours", "12_hours", "days", "weeks"] | Unset | None = UNSET,
        timeframe_value: int | Unset | None = UNSET,
        timeframe_unit: Literal["hours", "days", "weeks"] | Unset | None = UNSET,
        gap_value: int | Unset | None = UNSET,
        gap_unit: Literal["hours", "days", "weeks"] | Unset | None = UNSET,
        min_segment_rows: int | Unset = UNSET,
        bound_by_adjacent_events: bool | Unset = UNSET,
        resample: Literal["auto", "never"] | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Label cycles to event.

        Counts every row's distance to each event of its equipment and cuts the data into run-ups
        to events and normal windows.

        Use this when the data has no cycle column but you have a list of events (failures,
        maintenance). Start from the suggested settings: the cycle unit follows the sampling
        interval, the timeframe says how far before an event the data counts as event-related, and
        the gap tolerance says when missing data breaks a run-up.

        Read the `segments` table: a segment meets the data requirement when it has enough
        continuous rows and reaches close to the event. Save the `cycles` dataset and run
        `rank_features` on it.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 2 rows.
        - An events dataset is required: the one linked to the dataset, or `events=`.
        - A timeseries dataset with at least 1 numeric feature and a linked events dataset.

        What the result holds:

        `result.summary` holds:

        - `events_total` (int)
        - `events_used` (int): Events that contributed at least one segment.
        - `events_skipped` (int)
        - `segments_total` (int)
        - `event_segments` (int)
        - `event_segments_valid` (int): Event segments meeting the requirement.
        - `normal_segments` (int)
        - `rows_in` (int)
        - `rows_labelled` (int)
        - `rows_dropped_gap` (int)
        - `cycle_unit` (string)
        - `timeframe_cycles` (float): The timeframe in cycle units.
        - `timeframe_days` (float)
        - `gap_days` (float)
        - `detected_frequency` (string): Sampling category of the data.
        - `median_interval_seconds` (float)
        - `resampled` (bool)
        - `resample_frequency` (string): Empty when the data was not resampled.

        Tables, read with `result.table(name)`:

        - `segments`: One row per segment (a run-up to an event, or a normal window before or after
          it), ordered by source equipment, event time and segment type.
        - `events_used`: One row per event, ordered by equipment and time.

        Charts, drawn with `result.plot(id)`:

        - `segments`: Segments
        - `segment_rows`: Rows per segment
        - `events_used`: Events

        Outputs you can save as datasets with `save_derived=`:

        - `cycles`: The labelled rows, one equipment id per segment, ready for rank_features.

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            cycle_unit: The time unit cycles to event are counted in. It cannot be finer than the
                sampling of the data. One of `"hours"`, `"6_hours"`, `"12_hours"`, `"days"`,
                `"weeks"`. Default: chosen from the data.
            timeframe_value: How far back before each event the data counts as event-related.
                Allowed: from 1 up to 60. Default: chosen from the data.
            timeframe_unit: Unit of the timeframe before the event. One of `"hours"`, `"days"`,
                `"weeks"`. Default: chosen from the data.
            gap_value: The largest gap between two data points that still counts as continuous
                data. A segment is cut at a longer gap. Allowed: from 1 up to 30. Default: chosen
                from the data.
            gap_unit: Unit of the data gap tolerance. One of `"hours"`, `"days"`, `"weeks"`.
                Default: chosen from the data.
            min_segment_rows: A segment needs more than this many rows to meet the data
                requirement. Allowed: from 1 up to 10000. Default: `10`. Advanced.
            bound_by_adjacent_events: Each event's window ends at the previous and the next event
                of the same equipment, so the run-ups to different events do not overlap. Default:
                `True`. Advanced.
            resample: Automatic: average the data to the cycle unit unless it is already sampled at
                it, counting the cycles back from each event so the last one ends at the event and
                no average mixes readings from before and after it. Never: use the rows as they
                are. One of `"auto"` (Automatic), `"never"`. Default: `"auto"`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "label_cycles",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                cycle_unit=cycle_unit,
                timeframe_value=timeframe_value,
                timeframe_unit=timeframe_unit,
                gap_value=gap_value,
                gap_unit=gap_unit,
                min_segment_rows=min_segment_rows,
                bound_by_adjacent_events=bound_by_adjacent_events,
                resample=resample,
            ),
        )

    def rank_features(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        cycle_column: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        segments: Literal["event_valid", "event_all", "all"] | Unset = UNSET,
        method: Literal["pearson", "kendall"] | Unset = UNSET,
        threshold: float | Unset | None = UNSET,
        min_sign_consistency: float | Unset = UNSET,
        min_units: int | Unset = UNSET,
        unit_weighting: Literal["rows", "equal"] | Unset = UNSET,
        rank_by: Literal["contrast", "score"] | Unset = UNSET,
        min_contrast: float | Unset = UNSET,
        min_cycle: int | Unset = UNSET,
        cutoff_divisor: int | Unset | None = UNSET,
        chart_features: list[str] | Unset | None = UNSET,
        chart_ids: list[str] | Unset | None = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Rank features by trendability.

        Scores how consistently each feature moves as the equipment approaches an event and ranks
        the features by it.

        Run it on a dataset with a cycle column, or on the `cycles` dataset from `label_cycles`.
        The score is the correlation between a feature and the countdown to the event, averaged
        over several window lengths and over the units: +1 rises steadily towards the event, -1
        falls steadily, 0 shows no trend.

        A feature is trending when its score is above the threshold, most units agree on its
        direction (`sign_consistency`) and, on labelled data, it trends clearly more before the
        event than in the normal windows further back (`contrast`); `status` says which check a
        feature failed. Check `score_by_cutoff` to see whether a trend holds over the whole run-up
        and `raw_series` to see it in the data. The `trending_features` dataset keeps only the
        trending features for the next step.

        Typical run time: minutes.

        Data needed:

        - At least 3 rows.
        - A dataset with a cycle column (from its mapping, or produced by label_cycles).

        What the result holds:

        `result.summary` holds:

        - `cycle_column` (string)
        - `method` (string)
        - `segments` (string): The segment selection that was applied.
        - `units_total` (int)
        - `units_used` (int)
        - `features_scored` (int)
        - `max_cycle` (int)
        - `cutoffs` (list): The cut-offs used (the first 50).
        - `threshold` (float)
        - `trending_count` (int)
        - `trending_features` (list): In score order (the first 50).
        - `trending_up` (int)
        - `trending_down` (int)
        - `top_feature` (string)
        - `top_score` (float): Signed score of the top feature.
        - `ranked_by` (string): contrast | score: what the ranking used.
        - `unit_weighting` (string): rows | equal.
        - `min_sign_consistency` (float)
        - `baseline_units` (int): Normal windows scored as the baseline.
        - `inconsistent_count` (int): Features above the threshold whose units disagree.
        - `low_contrast_count` (int): Features above the threshold that trend as much in the normal
          windows.
        - `too_few_units` (bool): Fewer than 5 units could be scored.

        Tables, read with `result.table(name)`:

        - `scores`: One row per scored feature, strongest trend first.
        - `scores_by_unit`: One row per feature and unit, ordered by feature rank, then score
          (highest first).
        - `scores_by_cutoff`: One row per feature, unit and cut-off, ordered by feature rank, unit,
          then cut-off (largest first).
        - `units`: One row per scored unit, in chart order: most trending features with data first.
        - `raw_series`: Raw values of every scored feature and unit over the scored cycle range, in
          rank order (chart data: each feature-unit line is thinned so the table stays bounded).
        - `baseline_by_unit`: One row per feature and normal window before an event, scored like
          the run-ups over the same window lengths; ordered by feature rank, then score. Empty when
          the data has no normal windows or everything is scored.

        Charts, drawn with `result.plot(id)`:

        - `trendability_scores`: Trendability score per feature
        - `score_by_cutoff`: Trendability score by cycles
        - `score_by_unit`: Trendability score by unit
        - `raw_series`: Raw data by unit
        - `unit_comparison`: Feature scores per unit
        - `scores`: Scores

        Outputs you can save as datasets with `save_derived=`:

        - `trending_features`: The input reduced to its ids, cycle column and trending features.

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            cycle_column: The column that counts down to the event (0 at the event). Default:
                chosen from the data.
            features: Signals to score. Default: chosen from the data.
            segments: Which segments of a labelled dataset are scored: run-ups to an event that
                meet the data requirement, all run-ups to an event, or everything including normal
                windows. Datasets without segment labels are always scored in full. One of
                `"event_valid"` (Event segments with enough data), `"event_all"` (All event
                segments), `"all"` (All segments, including normal windows). Default:
                `"event_valid"`.
            method: Pearson measures how linear the trend towards the event is; Kendall measures
                how consistently the signal moves in one direction. One of `"pearson"`
                (Trendability (Pearson)), `"kendall"` (Monotonicity (Kendall)). Default:
                `"pearson"`.
            threshold: A feature is trending when the absolute value of its score is above this.
                Allowed: from 0 up to 1. Default: chosen from the data.
            min_sign_consistency: A feature is trending only when at least this share of the units
                it was scored on move in the same direction before the event. 0.5 is what chance
                gives. Allowed: from 0 up to 1. Default: `0.7`.
            min_units: A feature is trending only when it could be scored on at least this many
                units (run-ups to an event, or equipment). Allowed: from 1 up to 1000. Default:
                `3`. Advanced.
            unit_weighting: How the units' scores are averaged: weighted by the rows each unit
                contributes, so a run-up with a few rows counts less than a long one, or every unit
                equally. One of `"rows"` (By rows), `"equal"` (Equally). Default: `"rows"`.
                Advanced.
            rank_by: Contrast ranks by how much stronger the trend is before an event than in the
                normal windows further back, so steady drift or seasonality does not rank high.
                Score ranks by the trend before the event alone. Without normal windows both rank
                by score. One of `"contrast"` (Contrast with normal windows), `"score"`. Default:
                `"contrast"`.
            min_contrast: Where normal windows were scored, a feature is trending only when its
                absolute score before the event exceeds its absolute score in the normal windows by
                at least this much. Allowed: from 0 up to 1. Default: `0.2`. Advanced.
            min_cycle: Rows closer to the event than this many cycles are ignored. Rows after the
                event are never scored. Allowed: from 0. Default: `0`. Advanced.
            cutoff_divisor: The score is averaged over windows that start at different distances
                from the event; the step between them is the largest cycle divided by this number.
                Allowed: from 1 up to 100. Default: chosen from the data. Advanced.
            chart_features: Features drawn in the detail charts. Default: chosen from the data.
            chart_ids: Equipment or segments drawn in the detail charts. Default: chosen from the
                data.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "rank_features",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                cycle_column=cycle_column,
                features=features,
                segments=segments,
                method=method,
                threshold=threshold,
                min_sign_consistency=min_sign_consistency,
                min_units=min_units,
                unit_weighting=unit_weighting,
                rank_by=rank_by,
                min_contrast=min_contrast,
                min_cycle=min_cycle,
                cutoff_divisor=cutoff_divisor,
                chart_features=chart_features,
                chart_ids=chart_ids,
            ),
        )


class PatternSearch(ModuleNamespace):
    """Pattern Search (`pattern_search`).

    Query by example: has this behaviour happened before, and where? Returns the windows most
    similar to a chosen time window.

    Use it once an interesting episode has been spotted (a change, a fault, an unusual state) to
    find the same behaviour on other equipment or earlier in time. Nothing is recommended in the
    sense of actions; the result is a ranked list of similar windows.

    Operations:

    - `search`: Find similar windows.
    - `search_joint`: Find co-occurring patterns in two datasets.
    """

    def search(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        query_equipment_id: str | Unset | None = UNSET,
        query_start: str | Unset | None = UNSET,
        query_end: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        top_k: int | Unset = UNSET,
        min_correlation: float | Unset = UNSET,
        min_score_pct: float | Unset = UNSET,
        horizon: int | Unset | None = UNSET,
        similarity_method: Literal["auto", "euclidean", "dtw"] | Unset = UNSET,
        normalise: bool | Unset = UNSET,
        search_start: str | Unset | None = UNSET,
        search_end: str | Unset | None = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        exclude_query_window: bool | Unset = UNSET,
        max_interpolation_gap: int | Unset = UNSET,
        max_window_missing_frac: float | Unset = UNSET,
        dtw_row_threshold: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Find similar windows.

        Given a time window on one equipment, find the most similar windows of the same length
        across the fleet's history.

        Pick an equipment, brush the window that shows the behaviour of interest and choose the
        signals that define it. Candidates are retrieved from every equipment and ranked by
        distance to the query; windows are compared by sample count, so the data should be sampled
        at a similar rate everywhere. `horizon` returns the readings after each match, how each
        feature moved over them and, when the data has events or a state column, the time to the
        next event or change of state. Read `correlation` (shape similarity, -1 to 1; unrelated
        windows sit near 0) and `percentile_vs_all_windows` (how rare so close a window is);
        matches below `min_correlation` are dropped. `score_pct` is a fixed decay of the distance,
        kept for continuity: it stays high even for unrelated windows and differs between the
        Euclidean and DTW methods.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 3 rows.
        - Events are optional: the linked events dataset is used when there is one.
        - Events, when attached, give the time from each match to the equipment's next event.

        What the result holds:

        `result.summary` holds:

        - `query_equipment_id` (string)
        - `query_start` (datetime): First timestamp of the prepared query.
        - `query_end` (datetime): Last timestamp of the prepared query.
        - `window_length` (int): Samples in the query window.
        - `sampling_interval_seconds` (float): Median step of the query.
        - `method_used` (string): euclidean or dtw, one choice for the run.
        - `features` (list)
        - `equipment_searched` (int)
        - `equipment_skipped` (int)
        - `rows_searched` (int)
        - `candidates_scored` (int)
        - `matches_found` (int)
        - `best_score_pct` (float)
        - `best_equipment_id` (string)
        - `best_start_time` (datetime)
        - `best_correlation` (float): Shape similarity of the best match, -1 to 1.
        - `horizon` (int): Readings returned after each match.

        Tables, read with `result.table(name)`:

        - `matches`: One row per match, best first.
        - `match_feature_scores`: One row per match and feature.
        - `query_series`: The prepared query window, one row per feature and sample.
        - `match_series`: The matched windows, one row per match, feature and sample.
        - `comparison`: Query and match side by side per sample, in raw units and as z-scores.
        - `export`: The query rows followed by each match's rows, one column per feature.
        - `after_series`: What happened after each match: the readings that follow its window, one
          row per match, feature and reading (at most the look-ahead).
        - `match_outcomes`: How each feature moved over the look-ahead after each match.

        Charts, drawn with `result.plot(id)`:

        - `matches`: Matches
        - `match_overlay`: Query and match
        - `match_overlay_normalised`: Query and match (normalised)
        - `feature_contributions`: Similarity per feature
        - `match_timeline`: Where the matches occur
        - `after_match`: What happened next

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            query_equipment_id: The equipment whose time window is the pattern to look for.
                Default: chosen from the data.
            query_start: First timestamp of the pattern to look for (inclusive). Default: chosen
                from the data.
            query_end: Last timestamp of the pattern to look for (inclusive). Default: chosen from
                the data.
            features: Signals that make up the pattern; all of them are compared together. Default:
                chosen from the data.
            top_k: How many of the most similar windows to return. Allowed: from 1 up to 50.
                Default: `5`.
            min_correlation: Matches whose shape correlates with the query less than this (mean
                Pearson correlation over the features, -1 to 1) are dropped after ranking.
                Unrelated windows sit near 0; 0.5 keeps clearly similar shapes, 0.8 only close
                ones. Allowed: from -1 up to 1. Default: `0.5`.
            min_score_pct: Matches scoring below this are dropped after ranking. The score is a
                fixed decay of the distance and stays high even for unrelated windows; prefer the
                minimum similarity. Allowed: from 0 up to 100 %. Default: `0.0`. Advanced.
            horizon: How many readings after each match to return, to see what happened next. 0
                turns it off. Allowed: from 0 up to 100000 samples. Default: chosen from the data.
            similarity_method: How candidate windows are scored. Auto uses DTW when the longest
                series is short enough and Euclidean otherwise; the choice is made once for the
                whole run. One of `"auto"`, `"euclidean"`, `"dtw"` (Dynamic time warping). Default:
                `"auto"`.
            normalise: Compare shapes rather than absolute levels when retrieving candidate
                windows. Default: `True`.
            search_start: Only data at or after this time is searched. Default: chosen from the
                data.
            search_end: Only data at or before this time is searched. Default: chosen from the
                data.
            equipment_ids: Equipment whose history is searched for the pattern. Default: chosen
                from the data.
            exclude_query_window: Do not return windows of the query equipment that overlap the
                query itself. Default: `True`.
            max_interpolation_gap: Gaps of at most this many consecutive missing readings are
                interpolated. Allowed: from 0 up to 100 samples. Default: `3`. Advanced.
            max_window_missing_frac: A candidate window is skipped when more than this share of its
                values was originally missing. Allowed: from 0 up to 1. Default: `0.2`. Advanced.
            dtw_row_threshold: With the Auto method, DTW is used when the longest searched series
                has at most this many rows. Allowed: from 1 rows. Default: `2880`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "search",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                query_equipment_id=query_equipment_id,
                query_start=query_start,
                query_end=query_end,
                features=features,
                top_k=top_k,
                min_correlation=min_correlation,
                min_score_pct=min_score_pct,
                horizon=horizon,
                similarity_method=similarity_method,
                normalise=normalise,
                search_start=search_start,
                search_end=search_end,
                equipment_ids=equipment_ids,
                exclude_query_window=exclude_query_window,
                max_interpolation_gap=max_interpolation_gap,
                max_window_missing_frac=max_window_missing_frac,
                dtw_row_threshold=dtw_row_threshold,
            ),
        )

    def search_joint(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        query_equipment_id: str | Unset | None = UNSET,
        query_start: str | Unset | None = UNSET,
        query_end: str | Unset | None = UNSET,
        features: list[str] | Unset | None = UNSET,
        secondary_features: list[str] | Unset | None = UNSET,
        top_k: int | Unset = UNSET,
        min_correlation: float | Unset = UNSET,
        search_start: str | Unset | None = UNSET,
        search_end: str | Unset | None = UNSET,
        alignment_tolerance_frac: float | Unset = UNSET,
        exclude_query_window: bool | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Find co-occurring patterns in two datasets.

        Find times at which a pattern in this dataset and a pattern in a second dataset occur
        together on the same equipment.

        Experimental. Choose a second dataset whose equipment ids overlap with this one, an
        equipment, a window and the signals of each dataset. Each side is matched on its own and
        the matches are paired when they start close together in time. The query window must not
        contain gaps. Read `correlation` (shape similarity, -1 to 1; unrelated windows sit near 0)
        and `percentile_vs_all_windows` (how rare so close a window is); matches below
        `min_correlation` are dropped. `score_pct` is a fixed decay of the distance, kept for
        continuity: it stays high even for unrelated windows and differs between the Euclidean and
        DTW methods.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 3 rows.
        - `inputs={"secondary": ...}` (required): A second timeseries dataset with equipment ids
          that overlap this one.

        What the result holds:

        `result.summary` holds:

        - `query_equipment_id` (string)
        - `query_start` (datetime)
        - `query_end` (datetime)
        - `window_length_primary` (int)
        - `window_length_secondary` (int)
        - `common_equipment` (int)
        - `matches_found` (int)
        - `best_score_pct` (float)
        - `best_correlation` (float): Shape similarity of the best joint match, -1 to 1.

        Tables, read with `result.table(name)`:

        - `matches`: One row per joint match, best first.
        - `match_feature_scores`: One row per joint match and feature of either dataset.
        - `comparison`: Query and match side by side per sample, for the features of both datasets.

        Charts, drawn with `result.plot(id)`:

        - `matches`: Matches
        - `match_overlay`: Query and match
        - `feature_contributions`: Contribution per feature

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            query_equipment_id: The equipment whose time window is the pattern to look for.
                Default: chosen from the data.
            query_start: First timestamp of the pattern to look for (inclusive). Default: chosen
                from the data.
            query_end: Last timestamp of the pattern to look for (inclusive). Default: chosen from
                the data.
            features: Signals of the primary dataset that make up the pattern. Default: chosen from
                the data.
            secondary_features: Signals of the secondary dataset that make up the pattern. Default:
                chosen from the data.
            top_k: How many of the best joint matches to return. Allowed: from 1 up to 50. Default:
                `5`.
            min_correlation: Joint matches whose shape correlates with the query less than this
                (mean Pearson correlation over the features of both datasets, -1 to 1) are dropped.
                Allowed: from -1 up to 1. Default: `0.5`.
            search_start: Only data at or after this time is searched, in both datasets. Default:
                chosen from the data.
            search_end: Only data at or before this time is searched, in both datasets. Default:
                chosen from the data.
            alignment_tolerance_frac: A secondary match is paired with a primary match when their
                start times differ by at most this fraction of the query duration. Allowed: from 0
                up to 1. Default: `0.2`.
            exclude_query_window: Do not return windows of the query equipment that overlap the
                query itself. Default: `True`.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "search_joint",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                query_equipment_id=query_equipment_id,
                query_start=query_start,
                query_end=query_end,
                features=features,
                secondary_features=secondary_features,
                top_k=top_k,
                min_correlation=min_correlation,
                search_start=search_start,
                search_end=search_end,
                alignment_tolerance_frac=alignment_tolerance_frac,
                exclude_query_window=exclude_query_window,
            ),
        )


class PrognosticsRul(ModuleNamespace):
    """Prognostics (RUL) (`prognostics.rul`).

    Forecasts a signal with a trend model and reports the remaining useful life: the days until it
    crosses its limit.

    Answers: *how many days until this sensor crosses its limit?* A separate trend forecast
    (Prophet, no seasonality) is fitted per equipment on the last days of one signal. Use
    `forecast_single` to study one equipment and `forecast_fleet` to rank all of them. Set the
    threshold to the real limit of the signal: the suggested value is only the highest or lowest
    value seen so far. The data must be sampled at least daily and span at least two days; events
    are not used. For signals that degrade along a curve between maintenance resets, see
    `prognostics.rct`.

    Operations:

    - `forecast_single`: Forecast one equipment.
    - `forecast_fleet`: Forecast the fleet.
    """

    def forecast_single(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        feature: str | Unset | None = UNSET,
        threshold_type: Literal["upper", "lower"] | Unset = UNSET,
        threshold: float | Unset | None = UNSET,
        data_window_days: int | Unset = UNSET,
        future_days: int | Unset = UNSET,
        start_after_reset: bool | Unset = UNSET,
        apply_smoothing: bool | Unset = UNSET,
        smoothing_window: int | Unset = UNSET,
        max_forecast_days: int | Unset = UNSET,
        critical_days: float | Unset = UNSET,
        stale_after_days: int | Unset = UNSET,
        backtest_holdout_days: int | Unset = UNSET,
        changepoint_threshold: float | Unset = UNSET,
        equipment_id: str | Unset | None = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Forecast one equipment.

        Fits a trend forecast to one signal of one equipment and reports how many days remain until
        it crosses the threshold.

        Use it to study one equipment in detail: pick the signal, set its real limit as the
        threshold and choose how much recent history the forecast should follow (the data window).
        **Reading the result.** The trend model is followed as 1000 simulated trends (Prophet's own
        uncertainty about future trend changes) over the look-ahead. Each simulated trend first
        reaches the threshold at some time; `rul_to_threshold_days` is the median of those times
        and the conservative and liberal values are the 10th and 90th percentiles. Trends that do
        not reach it within the look-ahead count as later, so a value is empty when it lies beyond
        the look-ahead, and `crossing_probability` says how many trends cross. `rul_days` and its
        bounds are the same values when they fall inside the forecasting period.
        `reliability_exceeded` flags a forecast whose interval grew wider than the signal's range
        before the crossing. Status: `critical` (median at or below the critical limit, counted
        from the latest reading in the data), `stale` (no recent reading), `warning` (median inside
        the forecasting period), `watch` (only the earliest bound inside it), `ok`, `unknown` (no
        forecast). The forecast chart shows the fitted readings, the forecast with its interval,
        the threshold and where the trend changed. If the result says there are too few readings,
        widen the data window. Run `forecast_fleet` to rank every equipment with the same settings.

        Typical run time: seconds. Needs the `prognostics` extra on the server.

        Data needed:

        - At least 14 rows.
        - Any timeseries dataset with one numeric feature to forecast, sampled at least daily and
          spanning at least two days. Sub-hourly data is averaged to hourly values.

        What the result holds:

        `result.summary` holds:

        - `equipment_id` (string)
        - `feature` (string)
        - `threshold` (float)
        - `threshold_type` (string)
        - `fit_status` (string)
        - `status` (string): critical, stale, warning, watch, ok or unknown.
        - `rul_days` (float): Median days to the crossing, inside the period.
        - `rul_conservative_days` (float)
        - `rul_liberal_days` (float)
        - `rul_to_threshold_days` (float): Median days to the crossing.
        - `rul_to_threshold_conservative_days` (float): 10th percentile.
        - `rul_to_threshold_liberal_days` (float): 90th percentile.
        - `crossing_probability` (float): Share of the simulated trends that cross within the
          look-ahead.
        - `predicted_crossing_time` (datetime)
        - `horizon_days_used` (float)
        - `reliability_exceeded` (bool)
        - `last_timestamp` (datetime)
        - `last_value` (float)
        - `points_fitted` (int)
        - `sampling_interval_seconds` (float): Median interval of the fitted readings: one forecast
          step.
        - `resampled_hourly` (bool)
        - `backtest_forecasts` (int): Forecasts checked against held-out days.
        - `backtest_coverage` (float): Share of checked forecasts whose 10th-90th percentiles
          agreed with what happened.
        - `backtest_mae_days` (float): Mean absolute error of the predicted crossing where one was
          seen.
        - `backtest_signal_mae` (float): Mean absolute error of the forecast on held-out readings.

        Tables, read with `result.table(name)`:

        - `rul`: One row per equipment, most urgent first: by the earliest bound (10th percentile)
          counted from the latest reading in the data, then by the median, then by equipment; stale
          equipment after those, equipment without a fitted model last.
        - `history`: The signal per equipment, ordered by equipment and time.
        - `forecast`: The fitted model over the data window and the final forecast horizon, ordered
          by equipment and time.
        - `changepoints`: The potential trend changes of each fitted model, ordered by equipment
          and time.
        - `backtest`: The forecast made from points inside the held-out period and compared with
          what happened, one row per equipment and origin, ordered by equipment and origin.

        Charts, drawn with `result.plot(id)`:

        - `rul`: Remaining useful life
        - `history`: Signal history
        - `forecast`: Forecast to the threshold

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            feature: The signal to forecast against the threshold. Default: chosen from the data.
            threshold_type: Upper: the limit is reached when the forecast rises to the threshold.
                Lower: when it falls to the threshold. One of `"upper"` (Upper limit), `"lower"`
                (Lower limit). Default: `"upper"`.
            threshold: The limit of the signal. Left empty, the highest (upper) or lowest (lower)
                value seen in the fleet is used as a placeholder; replace it with the real limit.
                Default: chosen from the data.
            data_window_days: Only the last N days of each equipment are used to fit the forecast.
                Allowed: from 7 up to 365 days. Default: `30`.
            future_days: How far ahead to look for a crossing. The status of an equipment says
                whether the threshold is reached inside this period. The readings of the data
                window must span at least half of it. Allowed: from 1 up to 365 days. Default:
                `14`.
            start_after_reset: Fit only the readings after the signal's last reset: a sharp return
                to its starting level, such as a part replaced or a repair. A trend fitted across a
                reset mixes the worn part with the new one. The data window still limits how far
                back the fit reaches. Default: `True`. Advanced.
            apply_smoothing: Smooth the signal before fitting: a rolling straight-line fit, which
                follows the latest readings at the end of the series instead of lagging behind
                them. Default: `False`.
            smoothing_window: Number of readings in each rolling fit (odd). Allowed: from 3 up to
                15 readings. Default: `5`.
            max_forecast_days: How far ahead the simulated trends are followed to find when they
                cross the threshold. A crossing later than this is reported as beyond the
                look-ahead. Allowed: from 1 up to 3650 days. Default: `180`. Advanced.
            critical_days: A remaining life (median, counted from the latest reading in the data)
                at or below this many days is marked critical. Allowed: from 0 days. Default:
                `1.0`. Advanced.
            stale_after_days: Equipment whose last reading is more than this many days older than
                the latest reading in the data is marked stale: its forecast may no longer describe
                it. Allowed: from 1 up to 3650 days. Default: `7`. Advanced.
            backtest_holdout_days: Check the forecast against what happened: hide the last this
                many days, forecast from three points inside them and compare with the actual
                readings and crossing. 0 turns the check off. Each point is one more model fit per
                equipment. Allowed: from 0 up to 365 days. Default: `0`. Advanced.
            changepoint_threshold: Trend changes whose size (in the model's scaled units) is at
                least this are marked as significant changepoints. Allowed: from 0. Default:
                `0.01`. Advanced.
            equipment_id: The equipment to forecast. Default: chosen from the data.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "forecast_single",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                feature=feature,
                threshold_type=threshold_type,
                threshold=threshold,
                data_window_days=data_window_days,
                future_days=future_days,
                start_after_reset=start_after_reset,
                apply_smoothing=apply_smoothing,
                smoothing_window=smoothing_window,
                max_forecast_days=max_forecast_days,
                critical_days=critical_days,
                stale_after_days=stale_after_days,
                backtest_holdout_days=backtest_holdout_days,
                changepoint_threshold=changepoint_threshold,
                equipment_id=equipment_id,
            ),
        )

    def forecast_fleet(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        feature: str | Unset | None = UNSET,
        threshold_type: Literal["upper", "lower"] | Unset = UNSET,
        threshold: float | Unset | None = UNSET,
        data_window_days: int | Unset = UNSET,
        future_days: int | Unset = UNSET,
        start_after_reset: bool | Unset = UNSET,
        apply_smoothing: bool | Unset = UNSET,
        smoothing_window: int | Unset = UNSET,
        max_forecast_days: int | Unset = UNSET,
        critical_days: float | Unset = UNSET,
        stale_after_days: int | Unset = UNSET,
        backtest_holdout_days: int | Unset = UNSET,
        changepoint_threshold: float | Unset = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        include_forecasts: bool | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Forecast the fleet.

        Runs the same forecast for every equipment and ranks them by the days remaining until the
        signal crosses the threshold.

        Use it to find which equipment needs attention first. Every equipment is fitted separately
        with the same signal, threshold and settings. **Reading the result.** The trend model is
        followed as 1000 simulated trends (Prophet's own uncertainty about future trend changes)
        over the look-ahead. Each simulated trend first reaches the threshold at some time;
        `rul_to_threshold_days` is the median of those times and the conservative and liberal
        values are the 10th and 90th percentiles. Trends that do not reach it within the look-ahead
        count as later, so a value is empty when it lies beyond the look-ahead, and
        `crossing_probability` says how many trends cross. `rul_days` and its bounds are the same
        values when they fall inside the forecasting period. `reliability_exceeded` flags a
        forecast whose interval grew wider than the signal's range before the crossing. Status:
        `critical` (median at or below the critical limit, counted from the latest reading in the
        data), `stale` (no recent reading), `warning` (median inside the forecasting period),
        `watch` (only the earliest bound inside it), `ok`, `unknown` (no forecast). Equipment with
        too few readings in the data window, a flat signal or a failed fit stays in the table with
        its `fit_status` and a message, and the run continues. Open an equipment in the forecast
        chart, or run `forecast_single` for it, to see why it is ranked where it is.

        Typical run time: tens_of_seconds. Needs the `prognostics` extra on the server.

        Data needed:

        - At least 14 rows.
        - Any timeseries dataset with one numeric feature to forecast, sampled at least daily and
          spanning at least two days. Sub-hourly data is averaged to hourly values.

        What the result holds:

        `result.summary` holds:

        - `feature` (string)
        - `threshold` (float)
        - `threshold_type` (string)
        - `future_days` (int)
        - `stale_after_days` (int)
        - `as_of` (datetime): The latest reading in the data: remaining life counts from it.
        - `equipment_total` (int)
        - `equipment_ok` (int): Equipment with a fitted forecast.
        - `equipment_insufficient` (int)
        - `equipment_flat` (int)
        - `equipment_failed` (int)
        - `critical_count` (int)
        - `warning_count` (int)
        - `watch_count` (int)
        - `ok_count` (int)
        - `stale_count` (int)
        - `unknown_count` (int)
        - `min_rul_days` (float): Shortest remaining life inside the forecasting period.
        - `min_rul_equipment_id` (string)
        - `most_urgent_equipment_id` (string): The first reporting (not stale) equipment of the
          ranked table; empty when none.
        - `resampled_hourly` (bool)
        - `backtest_forecasts` (int): Forecasts checked against held-out days.
        - `backtest_coverage` (float): Share of checked forecasts whose 10th-90th percentiles
          agreed with what happened.
        - `backtest_mae_days` (float): Mean absolute error of the predicted crossing where one was
          seen.
        - `backtest_signal_mae` (float): Mean absolute error of the forecast on held-out readings.

        Tables, read with `result.table(name)`:

        - `rul`: One row per equipment, most urgent first: by the earliest bound (10th percentile)
          counted from the latest reading in the data, then by the median, then by equipment; stale
          equipment after those, equipment without a fitted model last.
        - `history`: The signal per equipment, ordered by equipment and time.
        - `forecast`: The fitted model over the data window and the final forecast horizon, ordered
          by equipment and time.
        - `changepoints`: The potential trend changes of each fitted model, ordered by equipment
          and time.
        - `backtest`: The forecast made from points inside the held-out period and compared with
          what happened, one row per equipment and origin, ordered by equipment and origin.

        Charts, drawn with `result.plot(id)`:

        - `rul`: Remaining useful life
        - `history`: Signal history
        - `forecast`: Forecast to the threshold
        - `rul_by_equipment`: Days to threshold by equipment

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            feature: The signal to forecast against the threshold. Default: chosen from the data.
            threshold_type: Upper: the limit is reached when the forecast rises to the threshold.
                Lower: when it falls to the threshold. One of `"upper"` (Upper limit), `"lower"`
                (Lower limit). Default: `"upper"`.
            threshold: The limit of the signal. Left empty, the highest (upper) or lowest (lower)
                value seen in the fleet is used as a placeholder; replace it with the real limit.
                Default: chosen from the data.
            data_window_days: Only the last N days of each equipment are used to fit the forecast.
                Allowed: from 7 up to 365 days. Default: `30`.
            future_days: How far ahead to look for a crossing. The status of an equipment says
                whether the threshold is reached inside this period. The readings of the data
                window must span at least half of it. Allowed: from 1 up to 365 days. Default:
                `14`.
            start_after_reset: Fit only the readings after the signal's last reset: a sharp return
                to its starting level, such as a part replaced or a repair. A trend fitted across a
                reset mixes the worn part with the new one. The data window still limits how far
                back the fit reaches. Default: `True`. Advanced.
            apply_smoothing: Smooth the signal before fitting: a rolling straight-line fit, which
                follows the latest readings at the end of the series instead of lagging behind
                them. Default: `False`.
            smoothing_window: Number of readings in each rolling fit (odd). Allowed: from 3 up to
                15 readings. Default: `5`.
            max_forecast_days: How far ahead the simulated trends are followed to find when they
                cross the threshold. A crossing later than this is reported as beyond the
                look-ahead. Allowed: from 1 up to 3650 days. Default: `180`. Advanced.
            critical_days: A remaining life (median, counted from the latest reading in the data)
                at or below this many days is marked critical. Allowed: from 0 days. Default:
                `1.0`. Advanced.
            stale_after_days: Equipment whose last reading is more than this many days older than
                the latest reading in the data is marked stale: its forecast may no longer describe
                it. Allowed: from 1 up to 3650 days. Default: `7`. Advanced.
            backtest_holdout_days: Check the forecast against what happened: hide the last this
                many days, forecast from three points inside them and compare with the actual
                readings and crossing. 0 turns the check off. Each point is one more model fit per
                equipment. Allowed: from 0 up to 365 days. Default: `0`. Advanced.
            changepoint_threshold: Trend changes whose size (in the model's scaled units) is at
                least this are marked as significant changepoints. Allowed: from 0. Default:
                `0.01`. Advanced.
            equipment_ids: The equipment to forecast. Default: chosen from the data.
            include_forecasts: Off: only the remaining-life table is returned and the history,
                forecast and changepoint tables stay empty (a smaller result for large fleets).
                Default: `True`.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "forecast_fleet",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                feature=feature,
                threshold_type=threshold_type,
                threshold=threshold,
                data_window_days=data_window_days,
                future_days=future_days,
                start_after_reset=start_after_reset,
                apply_smoothing=apply_smoothing,
                smoothing_window=smoothing_window,
                max_forecast_days=max_forecast_days,
                critical_days=critical_days,
                stale_after_days=stale_after_days,
                backtest_holdout_days=backtest_holdout_days,
                changepoint_threshold=changepoint_threshold,
                equipment_ids=equipment_ids,
                include_forecasts=include_forecasts,
            ),
        )


class PrognosticsRct(ModuleNamespace):
    """Prognostics (RCT) (`prognostics.rct`).

    Projects a degrading signal along a power-law curve with Monte Carlo noise and reports the
    remaining cycles (readings) and days until it reaches its limit.

    Answers: *how many readings, and how much time, until this degrading signal reaches its limit,
    and with what uncertainty?* It suits signals that wear along a curve between maintenance
    resets: only the current cycle (after the last reset) is fitted. Use `forecast_single` to study
    one equipment and `forecast_fleet` to rank all of them. Set the threshold to the real limit of
    the signal: the suggested value is only the highest or lowest value seen so far. The data must
    be sampled at least daily and span at least two days; events are not used. For a trend forecast
    in days without cycles, see `prognostics.rul`.

    Operations:

    - `forecast_single`: Forecast one equipment.
    - `forecast_fleet`: Forecast the fleet.
    """

    def forecast_single(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        feature: str | Unset | None = UNSET,
        threshold_type: Literal["upper", "lower"] | Unset = UNSET,
        threshold: float | Unset | None = UNSET,
        forecast_horizon_days: int | Unset = UNSET,
        critical_days: int | Unset = UNSET,
        stale_after_days: int | Unset = UNSET,
        n_simulations: int | Unset = UNSET,
        phase1_points: int | Unset | None = UNSET,
        max_exponent: float | Unset | None = UNSET,
        min_remaining_points: int | Unset = UNSET,
        equipment_id: str | Unset | None = UNSET,
        cycle_start: str | Unset | None = UNSET,
        include_timeline: bool | Unset = UNSET,
        timeline_step: int | Unset = UNSET,
        include_backtest: bool | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Forecast one equipment.

        Fits a power-law degradation curve to the current cycle of one signal and simulates how
        many readings, and how many days, remain until it reaches the threshold.

        Use it to study one equipment: pick the signal, set its real limit as the threshold and
        check the cycle start, which is detected as the last maintenance-like reset back towards
        the baseline (move it if the detection is wrong; only readings from there on are fitted).
        **Reading the result.** A power-law curve `start + a·t^b` is fitted to the readings of the
        current degradation cycle (t is the time since the cycle start, so irregular sampling is
        handled) and continued as 1000 simulated paths from the current level. Each path draws its
        own curve from the uncertainty of the fit and, when the residuals drift, a random walk;
        when the fitted curve heads for the threshold every path heads for it too, so the
        uncertainty changes how fast the signal gets there, not its direction. Measurement noise
        widens the band of simulated readings but does not decide the crossing. The curve's linear
        warm-up and maximum bend, left empty, are chosen by replaying the forecast in the past
        cycles of every equipment in the data and keeping the pair whose crossings were closest
        (the summary and a notice say which). `remaining_cycles` is the median number of readings
        until a path first reaches the threshold (1 = the next reading); the lower and upper values
        are the 10th and 90th percentiles. Paths that do not cross within the look-ahead (twice the
        forecast horizon, at least 60 readings) count as crossing later, so a percentile is empty
        when it lies beyond the look-ahead and `crossing_probability` says how many paths cross.
        `remaining_days` converts readings to days with the median sampling interval. Status:
        `critical` (median at or below the critical limit, counted from the latest reading in the
        data), `stale` (no recent reading), `warning` (median inside the forecast horizon), `watch`
        (only the earliest bound inside it), `ok`, `unknown` (no fitted curve). The history chart
        shows the readings, the cycle start, the median simulated reading with its 80 % band and
        the predicted crossing; the timeline shows how the estimate evolved along the cycle (its
        last point is the current estimate). `no_crossing` means fewer than half of the simulated
        paths reach the threshold within the look-ahead: the signal is not heading there fast
        enough. The backtest replays the forecast inside past cycles that reached the threshold and
        reports how far off it was and how often the actual crossing fell inside the 10th-90th
        percentiles. Run `forecast_fleet` to rank every equipment with the same settings.

        Typical run time: seconds.

        Data needed:

        - At least 3 rows.
        - Any timeseries dataset with one numeric degrading feature, sampled at least daily and
          spanning at least two days. Sub-hourly data is averaged to hourly values.

        What the result holds:

        `result.summary` holds:

        - `equipment_id` (string)
        - `feature` (string)
        - `threshold` (float)
        - `threshold_type` (string)
        - `fit_status` (string): ok, not_enough_data, not_converged, no_crossing.
        - `status` (string): critical, stale, warning, watch, ok or unknown.
        - `current_value` (float): The last reading of the cycle.
        - `cycle_start` (datetime)
        - `cycle_start_detected` (bool)
        - `forecast_start` (datetime): The last reading: where the projection starts.
        - `remaining_cycles` (float): Median crossing, in readings (1 = next).
        - `remaining_cycles_lower` (float): 10th percentile.
        - `remaining_cycles_upper` (float): 90th percentile.
        - `remaining_days` (float)
        - `remaining_days_lower` (float)
        - `remaining_days_upper` (float)
        - `crossing_time` (datetime)
        - `within_horizon` (bool)
        - `crossing_probability` (float): Share of the simulated paths that reach the threshold
          within the look-ahead.
        - `lookahead_days` (float): How far the simulation looks ahead.
        - `sampling_interval_seconds` (float): One projection step.
        - `observations_used` (int): Readings of the cycle that were fitted.
        - `n_simulations` (int)
        - `crossing_paths` (int): Simulated paths that reach the threshold.
        - `coefficient_a` (float)
        - `coefficient_b` (float)
        - `sigma` (float): Standard deviation of the fit residuals.
        - `noise_sd` (float): Measurement noise of the simulated readings.
        - `walk_sd` (float): Random drift per square-root day (0: none).
        - `start_value` (float): The fitted start of the curve.
        - `converged` (bool)
        - `resampled_hourly` (bool)
        - `phase1_points_used` (int): The linear warm-up the curve was fitted with.
        - `max_exponent_used` (float): The maximum bend the curve was fitted with.
        - `curve_settings_source` (string): given (both set in the config), past_cycles (chosen
          from forecasts replayed in past cycles) or defaults (too few past cycles reached the
          threshold).
        - `curve_settings_forecasts` (int): Past forecasts the curve settings were chosen on.
        - `curve_settings_error_days` (float): Mean error of those past forecasts' crossings with
          the chosen settings, in days.
        - `curve_settings_default_error_days` (float): The same with the defaults (a linear warm-up
          of 15 readings, a maximum bend of 4).
        - `backtest_forecasts` (int): Forecasts replayed inside past cycles.
        - `backtest_coverage` (float): Share of past crossings inside the predicted 10th-90th
          percentiles.
        - `backtest_mae_days` (float): Mean absolute error of the replayed median predictions.

        Tables, read with `result.table(name)`:

        - `rct`: One row per equipment, most urgent first: by the earliest bound (10th percentile)
          counted from the latest reading in the data, then by the median, then by equipment; stale
          equipment after those, equipment without a fitted curve last.
        - `history`: The readings of each forecast equipment, ordered by equipment and time.
        - `forecast`: The projection after the last reading, ordered by equipment and step.
        - `timeline`: The estimate re-computed along the cycle from the readings up to each date,
          ordered by equipment and time.
        - `backtest`: The forecast replayed inside past cycles that reached the threshold, one row
          per forecast, ordered by equipment, cycle and forecast time.
        - `backtest_by_lead`: Backtest accuracy by how early the forecast was made, one row per
          lead fraction.

        Charts, drawn with `result.plot(id)`:

        - `rct`: Remaining cycles to threshold
        - `history_forecast`: History and forecast
        - `rct_timeline`: Remaining time along the cycle

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            feature: The degrading signal to project to the threshold. Default: chosen from the
                data.
            threshold_type: Upper: the limit is reached when the signal rises to the threshold.
                Lower: when it falls to the threshold. One of `"upper"` (Upper limit), `"lower"`
                (Lower limit). Default: `"upper"`.
            threshold: The limit of the signal. Left empty, the typical level reached just before
                past maintenance resets is suggested (the median of those peaks); without past
                resets, the highest (upper) or lowest (lower) value seen. Replace it with the real
                limit when you know it. Default: chosen from the data.
            forecast_horizon_days: The horizon the crossing is judged against (`within_horizon`).
                The simulation looks twice this far ahead, and at least 60 readings. Allowed: from
                1 up to 600 days. Default: `90`.
            critical_days: A predicted remaining time (median, counted from the latest reading in
                the data) at or below this many days is marked critical. Allowed: from 1 days.
                Default: `20`.
            stale_after_days: Equipment whose last reading is more than this many days older than
                the latest reading in the data is marked stale: its estimate may no longer describe
                it. Allowed: from 1 up to 3650 days. Default: `7`. Advanced.
            n_simulations: Number of simulated degradation paths the estimate and its bounds come
                from. Allowed: from 100 up to 20000. Default: `1000`. Advanced.
            phase1_points: While the cycle has at most this many readings the curve is fitted as a
                straight line (exponent 1); afterwards the exponent is fitted too. Left empty, it
                is chosen from the past cycles of the equipment in the data (15 or 30 readings,
                whichever predicted their crossings best), else 15. Allowed: from 3 up to 1000
                readings. Default: chosen from the data. Advanced.
            max_exponent: How sharply the curve may bend: the largest exponent it may take (1 is a
                straight line). A low limit keeps noisy cycles from being read as a sudden runaway.
                Left empty, it is chosen from the past cycles of the equipment in the data (3, 4, 6
                or 10, whichever predicted their crossings best), else 4. Allowed: from 1 up to 10.
                Default: chosen from the data. Advanced.
            min_remaining_points: Cycle-start detection only accepts a reset that leaves at least
                this many readings after it. Allowed: from 3 up to 1000 readings. Default: `30`.
                Advanced.
            equipment_id: The equipment to forecast. Default: chosen from the data.
            cycle_start: Where the current degradation cycle began (after the last maintenance-like
                reset); only readings from here on are fitted. Default: chosen from the data.
            include_timeline: Re-estimate the remaining time along the cycle to show how it
                evolved. Default: `True`.
            timeline_step: One timeline estimate every this many readings. Allowed: from 1 up to
                100 readings. Default: `5`. Advanced.
            include_backtest: Replay the forecast inside every past cycle that reached the
                threshold (at a quarter, half and three quarters of the way to the crossing) and
                compare the predicted crossing with the actual one. Default: `True`.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "forecast_single",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                feature=feature,
                threshold_type=threshold_type,
                threshold=threshold,
                forecast_horizon_days=forecast_horizon_days,
                critical_days=critical_days,
                stale_after_days=stale_after_days,
                n_simulations=n_simulations,
                phase1_points=phase1_points,
                max_exponent=max_exponent,
                min_remaining_points=min_remaining_points,
                equipment_id=equipment_id,
                cycle_start=cycle_start,
                include_timeline=include_timeline,
                timeline_step=timeline_step,
                include_backtest=include_backtest,
            ),
        )

    def forecast_fleet(
        self,
        dataset: DatasetRef | DerivedInput,
        config: dict[str, Any] | Suggestion | None = None,
        *,
        feature: str | Unset | None = UNSET,
        threshold_type: Literal["upper", "lower"] | Unset = UNSET,
        threshold: float | Unset | None = UNSET,
        forecast_horizon_days: int | Unset = UNSET,
        critical_days: int | Unset = UNSET,
        stale_after_days: int | Unset = UNSET,
        n_simulations: int | Unset = UNSET,
        phase1_points: int | Unset | None = UNSET,
        max_exponent: float | Unset | None = UNSET,
        min_remaining_points: int | Unset = UNSET,
        equipment_ids: list[str] | Unset | None = UNSET,
        cycle_starts: dict[str, Any] | Unset = UNSET,
        include_forecasts: bool | Unset = UNSET,
        include_timeline: bool | Unset = UNSET,
        include_backtest: bool | Unset = UNSET,
        timeline_step: int | Unset = UNSET,
        events: Dataset | str | Unset | None = UNSET,
        inputs: dict[str, DatasetRef] | None = None,
        seed: int = 42,
        name: str | None = None,
        save_derived: list[str] | Literal["all"] | None = None,
        wait: bool = True,
        timeout: float | None = None,
        progress: ProgressArg = None,
    ) -> Result | Run:
        """Forecast the fleet.

        Runs the same power-law projection for every equipment and ranks them by the days remaining
        until the signal reaches the threshold.

        Use it to find which equipment needs attention first. Each equipment gets its own cycle
        start (detected, or given in `cycle_starts`) and its own fit, with the same signal,
        threshold and settings. **Reading the result.** A power-law curve `start + a·t^b` is fitted
        to the readings of the current degradation cycle (t is the time since the cycle start, so
        irregular sampling is handled) and continued as 1000 simulated paths from the current
        level. Each path draws its own curve from the uncertainty of the fit and, when the
        residuals drift, a random walk; when the fitted curve heads for the threshold every path
        heads for it too, so the uncertainty changes how fast the signal gets there, not its
        direction. Measurement noise widens the band of simulated readings but does not decide the
        crossing. The curve's linear warm-up and maximum bend, left empty, are chosen by replaying
        the forecast in the past cycles of every equipment in the data and keeping the pair whose
        crossings were closest (the summary and a notice say which). `remaining_cycles` is the
        median number of readings until a path first reaches the threshold (1 = the next reading);
        the lower and upper values are the 10th and 90th percentiles. Paths that do not cross
        within the look-ahead (twice the forecast horizon, at least 60 readings) count as crossing
        later, so a percentile is empty when it lies beyond the look-ahead and
        `crossing_probability` says how many paths cross. `remaining_days` converts readings to
        days with the median sampling interval. Status: `critical` (median at or below the critical
        limit, counted from the latest reading in the data), `stale` (no recent reading), `warning`
        (median inside the forecast horizon), `watch` (only the earliest bound inside it), `ok`,
        `unknown` (no fitted curve). Equipment with fewer than 3 readings in its cycle, a failed
        fit or no crossing stays in the table with its `fit_status` and a message, and the run
        continues. Turn on the forecast curves or the timelines to chart every equipment (slower),
        or run `forecast_single` for one of them.

        Typical run time: tens_of_seconds.

        Data needed:

        - At least 3 rows.
        - Any timeseries dataset with one numeric degrading feature, sampled at least daily and
          spanning at least two days. Sub-hourly data is averaged to hourly values.

        What the result holds:

        `result.summary` holds:

        - `feature` (string)
        - `threshold` (float)
        - `threshold_type` (string)
        - `forecast_horizon_days` (int)
        - `critical_days` (int)
        - `stale_after_days` (int)
        - `as_of` (datetime): The latest reading in the data: remaining time counts from it.
        - `equipment_total` (int)
        - `equipment_ok` (int): Equipment with an estimate.
        - `equipment_not_enough_data` (int)
        - `equipment_not_converged` (int)
        - `equipment_no_crossing` (int)
        - `critical_count` (int)
        - `warning_count` (int)
        - `watch_count` (int)
        - `ok_count` (int)
        - `stale_count` (int)
        - `healthy_count` (int): Same as ok_count (kept for existing readers).
        - `unknown_count` (int)
        - `min_remaining_days` (float): Shortest median remaining time.
        - `min_remaining_equipment_id` (string)
        - `most_urgent_equipment_id` (string): The first reporting (not stale) equipment of the
          ranked table; empty when none.
        - `resampled_hourly` (bool)
        - `phase1_points_used` (int): The linear warm-up the curve was fitted with.
        - `max_exponent_used` (float): The maximum bend the curve was fitted with.
        - `curve_settings_source` (string): given (both set in the config), past_cycles (chosen
          from forecasts replayed in past cycles) or defaults (too few past cycles reached the
          threshold).
        - `curve_settings_forecasts` (int): Past forecasts the curve settings were chosen on.
        - `curve_settings_error_days` (float): Mean error of those past forecasts' crossings with
          the chosen settings, in days.
        - `curve_settings_default_error_days` (float): The same with the defaults (a linear warm-up
          of 15 readings, a maximum bend of 4).
        - `backtest_forecasts` (int): Forecasts replayed inside past cycles.
        - `backtest_coverage` (float): Share of past crossings inside the predicted 10th-90th
          percentiles.
        - `backtest_mae_days` (float): Mean absolute error of the replayed median predictions.

        Tables, read with `result.table(name)`:

        - `rct`: One row per equipment, most urgent first: by the earliest bound (10th percentile)
          counted from the latest reading in the data, then by the median, then by equipment; stale
          equipment after those, equipment without a fitted curve last.
        - `history`: The readings of each forecast equipment, ordered by equipment and time.
        - `forecast`: The projection after the last reading, ordered by equipment and step.
        - `timeline`: The estimate re-computed along the cycle from the readings up to each date,
          ordered by equipment and time.
        - `backtest`: The forecast replayed inside past cycles that reached the threshold, one row
          per forecast, ordered by equipment, cycle and forecast time.
        - `backtest_by_lead`: Backtest accuracy by how early the forecast was made, one row per
          lead fraction.

        Charts, drawn with `result.plot(id)`:

        - `rct`: Remaining cycles to threshold
        - `remaining_by_equipment`: Remaining days by equipment
        - `history_forecast`: History and forecast
        - `rct_timeline`: Remaining time along the cycle

        Args:
            dataset: The dataset to analyse (a `Dataset` or its id), or an unsaved output of an
                earlier run: `result.derived_input(name)`.
            config: Settings as a dict, or a `Suggestion` from `suggest_config`; the keyword
                arguments below are applied on top.
            feature: The degrading signal to project to the threshold. Default: chosen from the
                data.
            threshold_type: Upper: the limit is reached when the signal rises to the threshold.
                Lower: when it falls to the threshold. One of `"upper"` (Upper limit), `"lower"`
                (Lower limit). Default: `"upper"`.
            threshold: The limit of the signal. Left empty, the typical level reached just before
                past maintenance resets is suggested (the median of those peaks); without past
                resets, the highest (upper) or lowest (lower) value seen. Replace it with the real
                limit when you know it. Default: chosen from the data.
            forecast_horizon_days: The horizon the crossing is judged against (`within_horizon`).
                The simulation looks twice this far ahead, and at least 60 readings. Allowed: from
                1 up to 600 days. Default: `90`.
            critical_days: A predicted remaining time (median, counted from the latest reading in
                the data) at or below this many days is marked critical. Allowed: from 1 days.
                Default: `20`.
            stale_after_days: Equipment whose last reading is more than this many days older than
                the latest reading in the data is marked stale: its estimate may no longer describe
                it. Allowed: from 1 up to 3650 days. Default: `7`. Advanced.
            n_simulations: Number of simulated degradation paths the estimate and its bounds come
                from. Allowed: from 100 up to 20000. Default: `1000`. Advanced.
            phase1_points: While the cycle has at most this many readings the curve is fitted as a
                straight line (exponent 1); afterwards the exponent is fitted too. Left empty, it
                is chosen from the past cycles of the equipment in the data (15 or 30 readings,
                whichever predicted their crossings best), else 15. Allowed: from 3 up to 1000
                readings. Default: chosen from the data. Advanced.
            max_exponent: How sharply the curve may bend: the largest exponent it may take (1 is a
                straight line). A low limit keeps noisy cycles from being read as a sudden runaway.
                Left empty, it is chosen from the past cycles of the equipment in the data (3, 4, 6
                or 10, whichever predicted their crossings best), else 4. Allowed: from 1 up to 10.
                Default: chosen from the data. Advanced.
            min_remaining_points: Cycle-start detection only accepts a reset that leaves at least
                this many readings after it. Allowed: from 3 up to 1000 readings. Default: `30`.
                Advanced.
            equipment_ids: The equipment to forecast. Default: chosen from the data.
            cycle_starts: Optional per-equipment cycle starts (equipment id to ISO-8601 timestamp);
                every other equipment's cycle start is detected automatically. Default: empty.
            include_forecasts: Off: only the remaining-time table is returned and the history and
                forecast tables stay empty (a smaller result for large fleets). Default: `True`.
            include_timeline: Re-estimate the remaining time along every cycle (slow on large
                fleets). Default: `False`.
            include_backtest: Replay the forecast inside every past cycle of every equipment that
                reached the threshold and compare the predicted crossing with the actual one
                (slower). Default: `False`.
            timeline_step: One timeline estimate every this many readings. Allowed: from 1 up to
                100 readings. Default: `5`. Advanced.
            events: Events for this run: left out uses the linked events dataset; `None` runs
                without events.
            inputs: Extra datasets by name, for the inputs listed under Data needed.
            seed: Random seed; the same data, settings and seed give the same result.
            name: A label for the run.
            save_derived: Outputs to save as datasets when the run succeeds (`"all"` for every
                one).
            wait: `True` waits for the result; `False` returns the queued `Run` at once.
            timeout: Seconds to wait (`None` waits as long as it takes).
            progress: `None` shows a progress line, `False` is silent, or a callable `(fraction,
                message)` receives every update.

        Returns:
            Result: the finished run's result (a `Run` when `wait=False`).

        Raises:
            ValidationError: a setting was rejected.
            ConflictError: the dataset is not ready or not mapped.
            RunFailed: the run failed (`RunCancelled`, `RunTimeout` when cancelled or out of time).
        """
        return self.run(
            "forecast_fleet",
            dataset,
            config,
            events=events,
            inputs=inputs,
            seed=seed,
            name=name,
            save_derived=save_derived,
            wait=wait,
            timeout=timeout,
            progress=progress,
            **_given(
                feature=feature,
                threshold_type=threshold_type,
                threshold=threshold,
                forecast_horizon_days=forecast_horizon_days,
                critical_days=critical_days,
                stale_after_days=stale_after_days,
                n_simulations=n_simulations,
                phase1_points=phase1_points,
                max_exponent=max_exponent,
                min_remaining_points=min_remaining_points,
                equipment_ids=equipment_ids,
                cycle_starts=cycle_starts,
                include_forecasts=include_forecasts,
                include_timeline=include_timeline,
                include_backtest=include_backtest,
                timeline_step=timeline_step,
            ),
        )


#: Module id to its class; `Session.namespace` uses it.
MODULE_CLASSES: dict[str, type[ModuleNamespace]] = {
    "data_understanding": DataUnderstanding,
    "feature_intelligence": FeatureIntelligence,
    "state_mapping": StateMapping,
    "explainability": Explainability,
    "change_detection": ChangeDetection,
    "trendability": Trendability,
    "pattern_search": PatternSearch,
    "prognostics.rul": PrognosticsRul,
    "prognostics.rct": PrognosticsRct,
}
