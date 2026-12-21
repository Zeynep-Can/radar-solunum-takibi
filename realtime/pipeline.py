"""Gerçek zamanlı boru hattı (K14): üç katman + kuyruk. Raspberry Pi 5'te çalışır.

    [AcquisitionThread]  source → Frame → queue.Queue(maxsize=200)        (L3: radar hiç beklemez)
    [ProcessingThread ]  queue → Engine.step → SharedState + oturum logu  (L4)
    [Dash sunucusu    ]  SharedState → tarayıcı (laptop/telefon)           (L5, dashboard.py)

Kuyruk dolarsa (işleme yetişemiyorsa) en eski kare atılır ve `dropped` sayacı artar;
bu sayı panoda gösterilir (gerçek zamanlılık ölçütü: kare kaybı < %1).
"""
from __future__ import annotations

import csv
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from config import DEFAULT, AppSettings
from processing.engine import Engine


@dataclass
class SharedState:
    """İşleme iş parçacığının yazdığı, panonun okuduğu son durum (kilit ile korunur)."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    t: float = 0.0
    state: str = "NO_PRESENCE"
    label: str = "-"
    intra: float = 0.0
    inter: float = 0.0
    bpm: float | None = None
    bpm_history: deque = field(default_factory=lambda: deque(maxlen=360))       # (t, bpm)
    score_history: deque = field(default_factory=lambda: deque(maxlen=1200))    # (t, intra, inter)
    displacement: np.ndarray = field(default_factory=lambda: np.zeros(0))
    segment_m: str = "-"
    frames: int = 0
    dropped: int = 0
    delayed: int = 0
    saturated: int = 0
    latency_ms: float = 0.0          # kare kuyruğa girdiği andan işlenmesine kadar
    running: bool = True

    def snapshot(self) -> dict:
        with self.lock:
            return {k: (list(v) if isinstance(v, deque) else v) for k, v in self.__dict__.items() if k != "lock"}


class AcquisitionThread(threading.Thread):
    def __init__(self, source, q: queue.Queue, shared: SharedState):
        super().__init__(daemon=True, name="acquisition")
        self.source, self.q, self.shared = source, q, shared
        # Canlı radar beklemez (kuyruk doluysa en eski kare atılır). Dosya/simülatör gerçek zamandan
        # hızlı okunuyorsa kare atılmaz, kuyruk boşalana kadar beklenir.
        self.drop_when_full = getattr(source, "realtime", True)

    def run(self):
        try:
            for frame in self.source:
                if not self.shared.running:
                    break
                frame.extra["t_enq"] = time.monotonic()
                if not self.drop_when_full:
                    self.q.put(frame)
                    continue
                try:
                    self.q.put_nowait(frame)
                except queue.Full:
                    self.q.get_nowait()
                    self.q.put_nowait(frame)
                    with self.shared.lock:
                        self.shared.dropped += 1
        finally:
            self.q.put(None)


class ProcessingThread(threading.Thread):
    def __init__(self, engine: Engine, q: queue.Queue, shared: SharedState, log_path: Path | None,
                 settings: AppSettings = DEFAULT):
        super().__init__(daemon=True, name="processing")
        self.engine, self.q, self.shared, self.log_path, self.st = engine, q, shared, log_path, settings
        self.dist = settings.radar.distances_m

    def run(self):
        writer = None
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            fh = self.log_path.open("w", newline="")
            writer = csv.writer(fh)
            writer.writerow(["t", "state", "label", "intra", "inter", "bpm", "segment_m", "latency_ms"])
        while True:
            frame = self.q.get()
            if frame is None:
                break
            o = self.engine.step(frame)
            lat = (time.monotonic() - frame.extra.get("t_enq", time.monotonic())) * 1e3
            sh = self.shared
            with sh.lock:
                sh.t, sh.state, sh.intra, sh.inter = o.t, o.state.value, o.intra, o.inter
                sh.frames += 1
                sh.delayed += o.flags["delayed"]
                sh.saturated += o.flags["saturated"]
                sh.latency_ms = 0.9 * sh.latency_ms + 0.1 * lat
                sh.score_history.append((o.t, o.intra, o.inter))
                if o.label:
                    sh.label = o.label
                if o.segment is not None:
                    sh.segment_m = f"{self.dist[o.segment[0]]:.2f}–{self.dist[o.segment[-1]]:.2f} m"
                if o.state.value != "ESTIMATE_BREATHING":
                    sh.bpm = None
                if o.breathing is not None:
                    sh.bpm = o.breathing.bpm
                    sh.displacement = o.breathing.displacement_mm
                    sh.bpm_history.append((o.t, o.breathing.bpm))
            if writer and (o.label or o.breathing):
                writer.writerow([f"{o.t:.2f}", o.state.value, o.label or "", f"{o.intra:.3f}", f"{o.inter:.3f}",
                                 "" if not (o.breathing and o.breathing.bpm) else f"{o.breathing.bpm:.2f}",
                                 sh.segment_m, f"{lat:.1f}"])
        self.shared.running = False
        if writer:
            fh.close()


def start(source, classifier, settings: AppSettings = DEFAULT, log_path: Path | None = None):
    shared = SharedState()
    q: queue.Queue = queue.Queue(maxsize=200)
    eng = Engine(classifier, settings)
    acq, proc = AcquisitionThread(source, q, shared), ProcessingThread(eng, q, shared, log_path, settings)
    acq.start()
    proc.start()
    return shared, acq, proc
