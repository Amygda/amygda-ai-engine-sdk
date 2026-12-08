"""Example data to try the AI Engine with before you have your own (deprecated).

Deprecated: the AI Engine's sample datasets are the ones to use. ``client.samples()`` lists
them and ``session.load_sample(name)`` loads one, with its events linked.

A made-up fleet of four pumps, read every hour for 60 days. Each pump runs in three operating
modes through the day (night, day and an afternoon peak), its bearing wears steadily, it runs
hot in the two weeks before a bearing failure, and the bearing is replaced at that failure.
``motor_current`` follows ``flow`` closely (a redundant sensor), and ``pressure`` has a few
gaps. The same call always gives the same data.

    from amygda_ai_engine_sdk.example_data import pump_fleet

    readings, failures = pump_fleet()

From the shell, ``amygda-ai-engine example-data`` writes both tables as CSV files.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

__all__ = ["DESCRIPTION", "WEAR_LIMIT", "pump_fleet", "write_csv"]

WEAR_LIMIT = 5.0
"""A bearing wear level to use as the limit when estimating time to the limit."""

DESCRIPTION = (
    "Example data: a made-up fleet of 4 pumps (pump_1 to pump_4), read every hour for 60 days "
    "from 2025-01-01. Sensors: flow, motor_current, pressure, vibration, temperature and "
    "bearing_wear. Each pump has three operating modes a day, a wearing bearing, runs hot "
    "before one bearing failure (listed in the failures file) and has its bearing replaced "
    f"then. Use bearing_wear = {WEAR_LIMIT} as an example limit."
)


def pump_fleet(
    n_equipment: int = 4, days: int = 60, seed: int = 7
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The example sensor readings and failure dates.

    Returns ``(readings, failures)``: ``readings`` has ``timestamp``, ``equipment`` and one
    column per sensor; ``failures`` has ``equipment``, ``event_time`` and ``event_type``.

    Deprecated: use ``client.samples()`` and ``session.load_sample(name)``.
    """
    warnings.warn(
        "pump_fleet is deprecated: use client.samples() and session.load_sample(name)",
        DeprecationWarning,
        stacklevel=2,
    )
    rng = np.random.default_rng(seed)
    time = pd.date_range("2025-01-01", periods=days * 24, freq="h")
    hour = time.hour.to_numpy()
    rows = np.arange(len(time))
    frames, failures = [], []
    for k in range(n_equipment):
        mode = np.where(hour < 6, 0, np.where((hour >= 13) & (hour < 18), 2, 1))
        load = np.array([0.1, 0.6, 0.95])[mode] + rng.normal(0, 0.03, len(time))
        failure = int(len(time) * (0.55 + 0.1 * k))
        age = np.where(rows > failure, rows - failure, rows)  # bearing replaced at the failure
        wear = 1 + 0.002 * age**1.15 + rng.normal(0, 0.05, len(time))
        flow = 20 + 80 * load + rng.normal(0, 2, len(time))
        hot = (rows > failure - 14 * 24) & (rows <= failure)  # runs hot before the failure
        frames.append(
            pd.DataFrame(
                {
                    "timestamp": time,
                    "equipment": f"pump_{k + 1}",
                    "flow": flow,
                    "motor_current": 5 + 0.3 * flow + rng.normal(0, 0.5, len(time)),
                    "pressure": 2 + 4 * load + rng.normal(0, 0.15, len(time)),
                    "vibration": 0.8 + 0.6 * load + 0.4 * wear + rng.normal(0, 0.05, len(time)),
                    "temperature": 60
                    + 0.5 * np.sin(2 * np.pi * hour / 24)
                    + rng.normal(0, 0.4, len(time))
                    + np.where(hot, 4.0, 0.0),
                    "bearing_wear": wear,
                }
            )
        )
        failures.append(
            {
                "equipment": f"pump_{k + 1}",
                "event_time": time[failure],
                "event_type": "bearing_failure",
            }
        )
    readings = pd.concat(frames, ignore_index=True)
    readings.loc[rng.choice(len(readings), 300, replace=False), "pressure"] = np.nan  # gaps
    return readings, pd.DataFrame(failures)


def write_csv(folder: str | Path = "example-data") -> tuple[Path, Path]:
    """Write the example as ``pumps.csv`` and ``pump_failures.csv`` in ``folder``."""
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        readings, failures = pump_fleet()
    readings_path, failures_path = target / "pumps.csv", target / "pump_failures.csv"
    readings.to_csv(readings_path, index=False)
    failures.to_csv(failures_path, index=False)
    return readings_path, failures_path
