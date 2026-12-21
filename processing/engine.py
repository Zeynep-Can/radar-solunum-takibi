"""İşleme motoru (L4) — canlı uygulama (realtime/pipeline.py), offline değerlendirme ve veri seti
oluşturma AYNI motoru kullanır. Tek girişi `Frame`, tek çıkışı `EngineOutput`.

Kare başına akış (frame.t anında):
  4a  mean_sweep = frame.iq.mean(axis=0)                    → halka tampona (window_s × fs satır)
  4b  presence.update(frame.iq)                             → intra/inter skorlar
  4f  her classifier.update_s'de: window_features → classifier → etiket
  4c  state.on_label(etiket)                                → durum
  4d  DETERMINE_DISTANCE iken: segment.update(presence)     → göğüs hücreleri
  4e  ESTIMATE_BREATHING iken her breathing.update_s'de: breathing.estimate → nefes/dk
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from config import DEFAULT, AppSettings
from processing import breathing as br
from processing.features import FEATURE_NAMES, window_features
from processing.presence import PresenceDetector
from processing.segment import SegmentSelector
from processing.state import AppState, StateMachine
from radar.frame import Frame

Classifier = Callable[[np.ndarray], str]   # özellik vektörü → 'empty' | 'still' | 'moving'


@dataclass
class EngineOutput:
    t: float
    state: AppState
    intra: float
    inter: float
    label: str | None = None                 # bu karede yeni sınıflandırma yapıldıysa
    features: np.ndarray | None = None
    breathing: br.BreathingEstimate | None = None   # bu karede yeni solunum hesabı yapıldıysa
    segment: np.ndarray | None = None
    flags: dict = field(default_factory=dict)


class Engine:
    def __init__(self, classifier: Classifier, settings: AppSettings = DEFAULT,
                 empty_inter_baseline: np.ndarray | None = None):
        r = settings.radar
        self.st = settings
        self.fs = r.frame_rate_hz
        self.classifier = classifier
        self.presence = PresenceDetector(r.num_points, r.sweeps_per_frame, self.fs, settings.presence)
        self.segmenter = SegmentSelector(r.num_points, self.fs, settings.segment, empty_inter_baseline)
        self.sm = StateMachine(settings.state)
        nbuf = int(max(settings.breathing.window_s, settings.classifier.window_s) * self.fs)
        self.buf = deque(maxlen=nbuf)          # mean sweeps
        self.intra_hist = deque(maxlen=nbuf)
        self.inter_hist = deque(maxlen=nbuf)
        self.segment: np.ndarray | None = None
        self._next_cls = settings.classifier.window_s
        self._next_br: float | None = None
        self.last_label = "empty"

    def _recent(self, seconds: float):
        n = int(seconds * self.fs)
        ms = np.array(list(self.buf)[-n:])
        return ms, np.array(list(self.intra_hist)[-n:]), np.array(list(self.inter_hist)[-n:])

    def step(self, frame: Frame) -> EngineOutput:
        t = frame.t
        self.buf.append(frame.mean_sweep())
        p = self.presence.update(frame.iq)
        self.intra_hist.append(p.intra)
        self.inter_hist.append(p.inter)
        out = EngineOutput(t, self.sm.state, p.intra, p.inter,
                           flags={"saturated": frame.saturated, "delayed": frame.delayed})

        # 4f + 4c: sınıflandırma ve durum
        if t >= self._next_cls:
            self._next_cls = t + self.st.classifier.update_s
            ms, ia, ie = self._recent(self.st.classifier.window_s)
            feats = window_features(ms, ia, ie, self.fs, self.st.breathing, self.st.classifier)
            label = self.classifier(feats)
            out.label, out.features = label, feats
            self.last_label = label
            if self.sm.on_label(label, t):
                self.segmenter.reset()
                self.segment = None
                self._next_br = None

        # 4d: segment
        if self.sm.state == AppState.DETERMINE_DISTANCE:
            seg = self.segmenter.update(p)
            if seg is not None:
                self.segment = seg
                self.sm.segment_found()
                self._next_br = t + self.st.breathing.update_s
        elif self.sm.state != AppState.ESTIMATE_BREATHING:
            self.segmenter.reset()

        # 4e: solunum (pencere dolduğunda ve her update_s'de)
        if (self.sm.state == AppState.ESTIMATE_BREATHING and self._next_br is not None
                and t >= self._next_br and len(self.buf) >= int(self.st.breathing.window_s * self.fs)):
            self._next_br = t + self.st.breathing.update_s
            ms, _, _ = self._recent(self.st.breathing.window_s)
            out.breathing = br.estimate(ms, self.segment, self.fs, self.st.breathing)
        out.state = self.sm.state
        out.segment = self.segment
        return out


__all__ = ["Engine", "EngineOutput", "FEATURE_NAMES"]
