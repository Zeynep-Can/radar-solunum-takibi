from __future__ import annotations

from collections import deque

import numpy as np

from config import DEFAULT, SegmentSettings
from processing.presence import PresenceResult, alpha_from_tau


def segment_around(center: int, num_cells: int, stride: int, num_points: int) -> np.ndarray:
    offsets = (np.arange(num_cells) - num_cells // 2) * stride
    cells = center + offsets
    return cells[(cells >= 0) & (cells < num_points)]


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
        self.intra_hist.clear()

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
        self.intra_hist.append(p.intra_depth)
        if not p.detected:
            return None
        idx = self._candidate(p)
        if idx < 0:
            return None
        self.filtered = idx if self.filtered is None else self.a * self.filtered + (1 - self.a) * idx
        self.elapsed += 1.0 / self.fs
        if self.elapsed >= self.s.determine_duration_s:
            self.segment = segment_around(int(round(self.filtered)), self.s.num_cells, self.s.cell_stride, self.D)
            return self.segment
        return None
