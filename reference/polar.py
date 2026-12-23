from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal

from config import DEFAULT, BreathingSettings
from processing import breathing as br


def _to_unix(col: pd.Series) -> np.ndarray:
    if pd.api.types.is_numeric_dtype(col):
        v = col.to_numpy(float)
        return v / 1e9 if v.max() > 1e15 else v / 1e3 if v.max() > 1e12 else v
    ts = pd.to_datetime(col.astype(str), format="ISO8601")
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize(datetime.now().astimezone().tzinfo)
    return ts.dt.as_unit("ns").astype("int64").to_numpy() / 1e9


def _find_column(names: dict, matches) -> str:
    found = next((original for lowered, original in names.items() if matches(lowered)), None)
    if found is None:
        raise ValueError(f"Polar ACC dosyasında beklenen sütun yok; sütunlar: {list(names.values())}")
    return found


def load_acc(path: str | Path):
    df = pd.read_csv(path, sep=None, engine="python")
    names = {column.lower().strip(): column for column in df.columns}
    wall_clock_column = _find_column(names, lambda name: "time" in name and "sensor" not in name)
    axis_columns = [_find_column(names, lambda name, axis=axis: name.startswith(axis)) for axis in "xyz"]
    t = _to_unix(df[wall_clock_column])
    acc = df[axis_columns].to_numpy(float)
    fs = 1.0 / np.median(np.diff(t))
    return t, acc, fs


def breathing_signal(acc: np.ndarray, fs: float, s: BreathingSettings = DEFAULT.breathing) -> np.ndarray:
    a = signal.detrend(acc, axis=0)
    _, _, vt = np.linalg.svd(a - a.mean(axis=0), full_matrices=False)
    pc = a @ vt[0]
    return br.bandpass(pc, fs, s.band_hz, s.filter_order)


def rate_in_window(x: np.ndarray, fs: float, s: BreathingSettings = DEFAULT.breathing) -> float:
    f, p = br.psd(x, fs)
    return br.peak_in_band(f, p, s.band_hz)[0] * 60
