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

QUEUE_POLL_S = 0.5


@dataclass
class SharedState:
    lock: threading.Lock = field(default_factory=threading.Lock)
    t: float = 0.0
    state: str = "NO_PRESENCE"
    label: str = "-"
    intra: float = 0.0
    inter: float = 0.0
    bpm: float | None = None
    bpm_history: deque = field(default_factory=lambda: deque(maxlen=360))
    score_history: deque = field(default_factory=lambda: deque(maxlen=1200))
    displacement: np.ndarray = field(default_factory=lambda: np.zeros(0))
    segment_m: str = "-"
    frames: int = 0
    dropped: int = 0
    delayed: int = 0
    saturated: int = 0
    latency_ms: float = 0.0
    running: bool = True
    error: str | None = None

    def fail(self, stage: str, error: Exception) -> None:
        message = f"{stage}: {type(error).__name__}: {error}"
        print(f"HATA: {message}")
        with self.lock:
            self.error = message

    def snapshot(self) -> dict:
        with self.lock:
            return {k: (list(v) if isinstance(v, deque) else v) for k, v in self.__dict__.items() if k != "lock"}


class AcquisitionThread(threading.Thread):
    def __init__(self, source, q: queue.Queue, shared: SharedState):
        super().__init__(daemon=True, name="acquisition")
        self.source, self.q, self.shared = source, q, shared
        self.drop_when_full = getattr(source, "realtime", True)

    def run(self):
        try:
            self._pump()
        except Exception as error:
            if self.shared.running:
                self.shared.fail("Radar okuma hatası", error)
        finally:
            self._put_waiting(None)

    def _pump(self):
        for frame in self.source:
            if not self.shared.running:
                break
            frame.extra["t_enq"] = time.monotonic()
            if self.drop_when_full:
                self._put_dropping_oldest(frame)
            else:
                self._put_waiting(frame)

    def _put_waiting(self, item):
        while self.shared.running:
            try:
                self.q.put(item, timeout=QUEUE_POLL_S)
                return
            except queue.Full:
                continue

    def _put_dropping_oldest(self, frame):
        while True:
            try:
                self.q.put_nowait(frame)
                return
            except queue.Full:
                self._drop_oldest()

    def _drop_oldest(self):
        try:
            self.q.get_nowait()
        except queue.Empty:
            return
        with self.shared.lock:
            self.shared.dropped += 1


class ProcessingThread(threading.Thread):
    def __init__(self, engine: Engine, q: queue.Queue, shared: SharedState, log_path: Path | None,
                 settings: AppSettings = DEFAULT):
        super().__init__(daemon=True, name="processing")
        self.engine, self.q, self.shared, self.log_path, self.st = engine, q, shared, log_path, settings
        self.dist = settings.radar.distances_m

    def run(self):
        try:
            if self.log_path is None:
                self._consume(None)
            else:
                self._consume_with_log()
        except Exception as error:
            self.shared.fail("İşleme hatası", error)
        finally:
            self.shared.running = False

    def _consume_with_log(self):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("w", newline="") as log_file:
            writer = csv.writer(log_file)
            writer.writerow(["t", "state", "label", "intra", "inter", "bpm", "segment_m", "latency_ms"])
            self._consume(writer)

    def _consume(self, writer):
        while self.shared.running:
            try:
                frame = self.q.get(timeout=QUEUE_POLL_S)
            except queue.Empty:
                continue
            if frame is None:
                return
            self._process(frame, writer)

    def _process(self, frame, writer):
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


def start(source, classifier, settings: AppSettings = DEFAULT, log_path: Path | None = None):
    shared = SharedState()
    q: queue.Queue = queue.Queue(maxsize=200)
    eng = Engine(classifier, settings)
    acq, proc = AcquisitionThread(source, q, shared), ProcessingThread(eng, q, shared, log_path, settings)
    acq.start()
    proc.start()
    return shared, acq, proc
