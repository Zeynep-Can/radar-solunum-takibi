"""Baseline yöntemler (K12).

1. ThresholdClassifier — Acconeer tipi eşik yöntemi: intra skoru eşiği geçerse 'moving',
   inter skoru geçerse 'still', ikisi de geçmezse 'empty'. Eşikler elle ayarlanır (Acconeer
   kılavuzundaki varsayılanlar: intra 1.3, inter 1.0). ML'in katkısını göstermek için karşılaştırma noktası.

2. Kural tabanlı solunum hızı yöntemleri — Lambrecht vd. (2025, arXiv 2504.03772) çalışmasındaki
   yöntem adlarıyla (en yüksek tepe / birikimli en yüksek tepe / birikimli ağırlıklı ortalama).
   NOT: Buradaki tanımlar yöntem adlarından çıkarılmış yorumlardır. Makaledeki tanımlarla
   karşılaştırılıp doğrulanmalı (Sude).
"""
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
    """En güçlü tepeye sahip tek hücrenin tepe frekansı."""
    best = max(((br.peak_in_band(f, p, s.band_hz), ) for f, p in _cell_spectra(mean_sweeps, fs, cells, s)),
               key=lambda r: r[0][3])
    return best[0][0] * 60


def rate_accumulated_peak(mean_sweeps, fs, cells, s=DEFAULT.breathing) -> float:
    """Hücre spektrumları toplanır, toplam spektrumun tepesi."""
    specs = _cell_spectra(mean_sweeps, fs, cells, s)
    f = specs[0][0]
    total = np.sum([p for _, p in specs], axis=0)
    return br.peak_in_band(f, total, s.band_hz)[0] * 60


def rate_accumulated_weighted_mean(mean_sweeps, fs, cells, s=DEFAULT.breathing) -> float:
    """Toplam spektrumun solunum bandındaki güç-ağırlıklı ortalama frekansı."""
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
