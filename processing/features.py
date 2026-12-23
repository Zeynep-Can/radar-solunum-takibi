from __future__ import annotations

import numpy as np
from scipy import signal

from config import DEFAULT, BreathingSettings, ClassifierSettings

FEATURE_NAMES = [
    "intra_mean", "intra_max", "intra_std",
    "inter_mean", "inter_max", "inter_std",
    "amp_var_max",
    "disp_std_mm",
    "breath_band_ratio",
    "move_band_ratio",
    "spectral_entropy",
    "peak_to_noise",
]


def _band_power(f, p, band):
    m = (f >= band[0]) & (f <= band[1])
    return p[m].sum()


def window_features(mean_sweeps: np.ndarray, intra: np.ndarray, inter: np.ndarray, fs: float,
                    b: BreathingSettings = DEFAULT.breathing,
                    c: ClassifierSettings = DEFAULT.classifier) -> np.ndarray:
    from processing.breathing import displacement_mm

    amp = np.abs(mean_sweeps)
    amp_var = amp.var(axis=0) / (amp.mean(axis=0) ** 2 + 1e-12)
    d = int(np.argmax(np.abs(mean_sweeps - mean_sweeps.mean(axis=0)).var(axis=0)))
    disp = displacement_mm(mean_sweeps[:, d])
    f, p = signal.periodogram(disp - disp.mean(), fs=fs)
    total = p[f > 0.05].sum() + 1e-12
    pn = p[(f > 0.05)] / total
    entropy = float(-(pn * np.log(pn + 1e-12)).sum() / np.log(len(pn)))
    br = _band_power(f, p, b.band_hz)
    m = (f >= b.band_hz[0]) & (f <= b.band_hz[1])
    ptn = float(p[m].max() / (np.median(p[m]) + 1e-12)) if m.any() else 0.0
    return np.array([
        intra.mean(), intra.max(), intra.std(),
        inter.mean(), inter.max(), inter.std(),
        amp_var.max(),
        disp.std(),
        br / total,
        _band_power(f, p, c.moving_band_hz) / total,
        entropy,
        ptn,
    ], dtype=float)
