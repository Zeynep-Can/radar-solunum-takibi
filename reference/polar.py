"""Polar H10 referansı (K6, K16) — telefondaki Polar Sensor Logger uygulamasının ACC (ivme) dosyası.

Beklenen dosya: noktalı virgül ayraçlı CSV, sütunlar yaklaşık
    Phone timestamp ; sensor timestamp [ns] ; X [mg] ; Y [mg] ; Z [mg]
NOT: Sütun adları uygulama sürümüne göre değişebilir. Ayrıştırıcı esnek yazıldı, ama ilk gerçek
dosya geldiğinde kontrol edilmeli (Sude).

ACC → solunum:
  1. 3 eksen → ana bileşen (PCA): nefesle en çok değişen eksen kombinasyonu
  2. Radarla AYNI bant geçiren (0.1–0.6 Hz) ve AYNI PSD tepe yöntemi → referans nefes/dk
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal

from config import DEFAULT, BreathingSettings
from processing import breathing as br


def _to_unix(col: pd.Series) -> np.ndarray:
    """Sayısal (ns/ms/s) veya metin zaman damgası → unix saniye.
    Saat dilimi yazmayan metinler telefonun yerel saati kabul edilir (bu bilgisayarın saat dilimi)."""
    if pd.api.types.is_numeric_dtype(col):
        v = col.to_numpy(float)
        return v / 1e9 if v.max() > 1e15 else v / 1e3 if v.max() > 1e12 else v
    ts = pd.to_datetime(col.astype(str), format="ISO8601")
    if ts.dt.tz is None:
        ts = ts.dt.tz_localize(datetime.now().astimezone().tzinfo)
    return ts.astype("int64").to_numpy() / 1e9


def load_acc(path: str | Path):
    """→ (t_unix[N], acc[N,3] mg, fs)"""
    df = pd.read_csv(path, sep=None, engine="python")
    cols = {c.lower(): c for c in df.columns}
    pick = lambda key: next(cols[c] for c in cols if c.strip().startswith(key))  # noqa: E731
    tcol = next((cols[c] for c in cols if "phone" in c and "time" in c), df.columns[0])
    t = _to_unix(df[tcol])
    acc = df[[pick("x"), pick("y"), pick("z")]].to_numpy(float)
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
