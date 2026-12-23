from __future__ import annotations

import numpy as np

from config import DEFAULT
from processing import breathing as br
from processing.features import FEATURE_NAMES

_I_INTRA = FEATURE_NAMES.index("intra_mean")
_I_INTER = FEATURE_NAMES.index("inter_mean")


class ThresholdClassifier:
    def __init__(self, intra_thr: float = DEFAULT.presence.intra_threshold,
                 inter_thr: float = DEFAULT.presence.inter_threshold):
        self.intra_thr, self.inter_thr = intra_thr, inter_thr

    def __call__(self, feats: np.ndarray) -> str:
        if feats[_I_INTRA] > self.intra_thr:
            return "moving"
        if feats[_I_INTER] > self.inter_thr:
            return "still"
        return "empty"

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.array([self(x) for x in X])


def _cell_spectra(mean_sweeps, fs, cells, s=DEFAULT.breathing):
    out = []
    for d in cells:
        x = br.bandpass(br.displacement_mm(mean_sweeps[:, d]), fs, s.band_hz, s.filter_order)
        out.append(br.psd(x, fs))
    return out


def rate_highest_peak(mean_sweeps, fs, cells, s=DEFAULT.breathing) -> float:
    specs = _cell_spectra(mean_sweeps, fs, cells, s)
    f = specs[0][0]
    in_band = (f >= s.band_hz[0]) & (f <= s.band_hz[1])
    _, strongest = max(specs, key=lambda spectrum: spectrum[1][in_band].max())
    return br.peak_in_band(f, strongest, s.band_hz)[0] * 60


def rate_accumulated_peak(mean_sweeps, fs, cells, s=DEFAULT.breathing) -> float:
    specs = _cell_spectra(mean_sweeps, fs, cells, s)
    f = specs[0][0]
    total = np.sum([p for _, p in specs], axis=0)
    return br.peak_in_band(f, total, s.band_hz)[0] * 60


def rate_accumulated_weighted_mean(mean_sweeps, fs, cells, s=DEFAULT.breathing) -> float:
    specs = _cell_spectra(mean_sweeps, fs, cells, s)
    f = specs[0][0]
    total = np.sum([p for _, p in specs], axis=0)
    m = (f >= s.band_hz[0]) & (f <= s.band_hz[1])
    return float((f[m] * total[m]).sum() / (total[m].sum() + 1e-30) * 60)


RULE_BASED = {
    "highest_peak": rate_highest_peak,
    "accumulated_peak": rate_accumulated_peak,
    "accumulated_weighted_mean": rate_accumulated_weighted_mean,
}
