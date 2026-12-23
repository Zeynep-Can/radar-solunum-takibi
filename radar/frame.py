from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Frame:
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
        return self.iq.mean(axis=0)
