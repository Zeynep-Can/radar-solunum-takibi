"""Veri sözleşmesi: radardan sonraki her katmanın aldığı tek nesne.

Kaynak ne olursa olsun (seri port, kayıt dosyası, simülatör) işleme katmanı yalnızca
`Frame` görür (K15). Böylece aynı kod canlıda, testte ve offline analizde çalışır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Frame:
    """Tek radar karesi.

    iq          : complex64, şekil (S, D) = (sweeps_per_frame, num_points). Sweep × mesafe.
    t           : kaydın başından itibaren saniye (sensör tick'inden; yoksa host saati)
    index       : kare sırası (0'dan başlar)
    saturated   : ADC doygunluğu → receiver_gain düşürülmeli
    delayed     : kare gecikti → seri port veya işleme yetişemiyor
    calib_needed: sıcaklık 15 °C'den fazla değişti → yeniden kalibrasyon
    temperature : sensör sıcaklığı (°C, yalnızca bağıl karşılaştırma için)
    """

    iq: np.ndarray
    t: float
    index: int
    saturated: bool = False
    delayed: bool = False
    calib_needed: bool = False
    temperature: float | None = None
    extra: dict = field(default_factory=dict)

    @property
    def bad(self) -> bool:
        return self.saturated or self.delayed or self.calib_needed

    def mean_sweep(self) -> np.ndarray:
        """(D,) koherent sweep ortalaması. Yavaş hareketlerde bilgi kaybı olmaz (L4a)."""
        return self.iq.mean(axis=0)
