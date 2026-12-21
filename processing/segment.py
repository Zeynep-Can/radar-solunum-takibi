"""Göğüs segmenti seçimi (L4d) — K8, ilk aşama.

1. DETERMINE_DISTANCE durumunda `determine_duration_s` boyunca varlık mesafesi alçak geçiren
   filtreden geçirilir; süre sonunda filtre çıkışı = kişinin mesafesi (Acconeer yaklaşımı).
2. İnsan dışı hareketlere karşı (vantilatör, perde):
   - human_only: aday hücrede son `human_lookback_s` içinde intra skoru diğer hücrelere göre yükselmiş
     olmalı (insan hem hızlı hem yavaş skorda iz bırakır, vantilatör çoğunlukla yalnız yavaş skorda).
     Oran eşiği (human_intra_ratio) gerçek veriyle ayarlanacak.
   - Boş oda kaydı varsa mesafeye özel eşik: inter_d > factor × boş_oda_inter_d.
3. Çıktı: merkez hücrenin etrafında `num_cells` hücrelik segment (sınırlar içinde).

İkinci aşama (spektral kalite kontrolü) breathing.py içinde, her 10 sn'lik hesapta yapılır.
"""
from __future__ import annotations

from collections import deque

import numpy as np

from config import DEFAULT, SegmentSettings
from processing.presence import PresenceResult, alpha_from_tau


class SegmentSelector:
    def __init__(self, num_points: int, frame_rate: float, settings: SegmentSettings = DEFAULT.segment,
                 empty_inter_baseline: np.ndarray | None = None):
        self.s, self.fs, self.D = settings, frame_rate, num_points
        self.a = alpha_from_tau(settings.distance_lp_time_const, frame_rate)
        self.intra_hist: deque = deque(maxlen=int(settings.human_lookback_s * frame_rate))
        self.baseline = empty_inter_baseline
        self.reset()

    def reset(self):
        self.filtered: float | None = None
        self.elapsed = 0.0
        self.segment: np.ndarray | None = None

    def _candidate(self, p: PresenceResult) -> int:
        inter = p.inter_depth.copy()
        if self.baseline is not None:
            inter[inter < self.s.empty_baseline_factor * self.baseline] = 0.0
        if self.s.human_only and self.intra_hist:
            recent_intra = np.max(np.stack(self.intra_hist), axis=0)
            rel = recent_intra / (np.median(recent_intra) + 1e-12)
            inter[rel < self.s.human_intra_ratio] = 0.0
        if inter.max() <= 0:
            return -1
        return int(inter.argmax())

    def update(self, p: PresenceResult) -> np.ndarray | None:
        """Her karede çağrılır. Segment hazır olunca (D_seg,) indeks dizisi döner, yoksa None."""
        self.intra_hist.append(p.intra_depth)
        if not p.detected:
            return None
        idx = self._candidate(p)
        if idx < 0:
            return None
        self.filtered = idx if self.filtered is None else self.a * self.filtered + (1 - self.a) * idx
        self.elapsed += 1.0 / self.fs
        if self.elapsed >= self.s.determine_duration_s:
            c = int(round(self.filtered))
            h = self.s.num_cells // 2
            lo, hi = max(0, c - h), min(self.D, c + h + 1)
            self.segment = np.arange(lo, hi)
            return self.segment
        return None
