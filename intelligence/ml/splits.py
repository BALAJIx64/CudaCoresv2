"""Deterministic run-level dataset splitting to prevent temporal window leakage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class DatasetSplit:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    manifest: dict[str, Any]


def split_by_run(df: pd.DataFrame, train_frac: float = 0.7, val_frac: float = 0.15) -> DatasetSplit:
    """Split rows strictly by independent run_id and seed (never splitting a run across sets)."""
    if df.empty:
        return DatasetSplit(df, df, df, {"train_runs": [], "val_runs": [], "test_runs": []})

    runs_meta = (
        df[["run_id", "scenario_type", "seed"]]
        .drop_duplicates()
        .sort_values(["scenario_type", "seed", "run_id"])
        .reset_index(drop=True)
    )
    train_runs, val_runs, test_runs = [], [], []
    for _, grp in runs_meta.groupby("scenario_type", sort=True):
        ids = grp["run_id"].tolist()
        n = len(ids)
        if n == 1:
            train_runs.extend(ids)
        elif n == 2:
            train_runs.append(ids[0])
            test_runs.append(ids[1])
        else:
            n_train = max(1, int(round(n * train_frac)))
            n_val = max(1, int(round(n * val_frac)))
            if n_train + n_val >= n:
                n_train = max(1, n - 2)
                n_val = 1
            train_runs.extend(ids[:n_train])
            val_runs.extend(ids[n_train : n_train + n_val])
            test_runs.extend(ids[n_train + n_val :])

    train_set, val_set, test_set = set(train_runs), set(val_runs), set(test_runs)
    assert not (train_set & val_set) and not (train_set & test_set) and not (val_set & test_set)

    return DatasetSplit(
        train=df[df["run_id"].isin(train_set)].reset_index(drop=True),
        val=df[df["run_id"].isin(val_set)].reset_index(drop=True),
        test=df[df["run_id"].isin(test_set)].reset_index(drop=True),
        manifest={
            "train_runs": sorted(train_runs),
            "val_runs": sorted(val_runs),
            "test_runs": sorted(test_runs),
            "train_rows": int(df["run_id"].isin(train_set).sum()),
            "val_rows": int(df["run_id"].isin(val_set).sum()),
            "test_rows": int(df["run_id"].isin(test_set).sum()),
        },
    )

