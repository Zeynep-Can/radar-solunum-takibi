"""Veri kaynakları (L2–L3): hepsi `Frame` üreten yineleyiciler (K15).

    SerialSource  : XE125 (exploration server) → USB seri port → Frame
    ReplaySource  : kayıtlı .h5 (Acconeer formatı) veya .npz (simülatör) → Frame
    SimSource     : sentetik oda + göğüs + gürültü → Frame (radar yokken geliştirme ve test)

Kullanım:
    src = open_source("sim")              # veya "serial:/dev/ttyUSB0", "data/raw/x.h5"
    for frame in src: ...
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import numpy as np

from config import DEFAULT, WAVELENGTH_M, RadarSettings
from radar.frame import Frame


class SerialSource:
    """Gerçek radar. Bağlantı: XE125 USB-C → Pi USB (GPIO pini kullanılmaz)."""

    def __init__(self, port: str = "/dev/ttyUSB0", settings: RadarSettings = DEFAULT.radar,
                 mock: bool = False, max_frames: int | None = None):
        self.port, self.settings, self.mock, self.max_frames = port, settings, mock, max_frames
        self.client = None
        self.t0_unix: float | None = None

    def open(self):
        from acconeer.exptool import a121

        self.client = a121.Client.open(mock=True) if self.mock else a121.Client.open(serial_port=self.port)
        self.client.setup_session(self.settings.to_sensor_config())
        return self.client

    def __iter__(self) -> Iterator[Frame]:
        if self.client is None:
            self.open()
        self.client.start_session()
        t_first = None
        i = 0
        try:
            while self.max_frames is None or i < self.max_frames:
                r = self.client.get_next()
                if t_first is None:
                    t_first = r.tick_time
                    self.t0_unix = time.time()
                yield Frame(
                    iq=np.asarray(r.frame, dtype=np.complex64),
                    t=float(r.tick_time - t_first),
                    index=i,
                    saturated=bool(r.data_saturated),
                    delayed=bool(r.frame_delayed),
                    calib_needed=bool(r.calibration_needed),
                    temperature=r.temperature,
                )
                i += 1
        finally:
            self.close()

    def close(self):
        if self.client is not None:
            try:
                self.client.stop_session()
            except Exception:  # noqa: BLE001
                pass
            self.client.close()
            self.client = None


class ReplaySource:
    """Kayıt dosyasını kare kare oynatır. realtime=True ise kare hızında bekler (demo için)."""

    def __init__(self, path: str | Path, realtime: bool = False):
        self.path, self.realtime = Path(path), realtime
        self.frame_rate, self.frames, self.t, self.flags = self._load()

    def _load(self):
        if self.path.suffix == ".npz":
            d = np.load(self.path)
            frames = d["iq"]
            fr = float(d["frame_rate"])
            t = d["t"] if "t" in d else np.arange(len(frames)) / fr
            return fr, frames, t, {}
        from acconeer.exptool import a121

        rec = a121.load_record(str(self.path))
        fr = rec.session_config.sensor_config.frame_rate
        frames = rec.frames
        ticks = np.array([r.tick_time for r in rec.results], dtype=float)
        flags = {
            "saturated": np.array([r.data_saturated for r in rec.results]),
            "delayed": np.array([r.frame_delayed for r in rec.results]),
            "calib": np.array([r.calibration_needed for r in rec.results]),
        }
        return fr, frames, ticks - ticks[0], flags

    def __len__(self):
        return len(self.frames)

    def __iter__(self) -> Iterator[Frame]:
        start = time.monotonic()
        for i, iq in enumerate(self.frames):
            if self.realtime:
                wait = self.t[i] - (time.monotonic() - start)
                if wait > 0:
                    time.sleep(wait)
            yield Frame(
                iq=np.asarray(iq, dtype=np.complex64), t=float(self.t[i]), index=i,
                saturated=bool(self.flags["saturated"][i]) if self.flags else False,
                delayed=bool(self.flags["delayed"][i]) if self.flags else False,
                calib_needed=bool(self.flags["calib"][i]) if self.flags else False,
            )


@dataclass
class SimScenario:
    """Simülasyon senaryosu. segments: [(süre_s, durum)], durum ∈ {'empty','still','moving'}.

    taps_at_s: göğse vuruş anları (senkron testleri için, K16).
    """

    segments: list = field(default_factory=lambda: [(60.0, "still")])
    chest_m: float = 0.85
    bpm: float = 15.0
    amp_mm: float = 2.5          # tepe-tepe 5 mm (oturan yetişkin için tipik)
    reflectivity: float = 0.4    # göğüs yansımasının bağıl gücü
    noise: float = 0.05
    fan_m: float | None = None           # insan dışı periyodik hareket (vantilatör/perde) testi için
    taps_at_s: tuple = ()
    seed: int = 0


class SimSource:
    """Sentetik sweep × mesafe IQ üretir. Fizik: faz = 4π·d/λ, darbe zarfı Gauss."""

    def __init__(self, scenario: SimScenario | None = None, settings: RadarSettings = DEFAULT.radar,
                 realtime: bool = False):
        self.sc = scenario or SimScenario()
        self.s = settings
        self.realtime = realtime
        self.frame_rate = settings.frame_rate_hz

    def _labels_at(self, t: np.ndarray) -> np.ndarray:
        edges = np.cumsum([0.0] + [d for d, _ in self.sc.segments])
        out = np.empty(len(t), dtype=object)
        for (dur, lab), a in zip(self.sc.segments, edges[:-1]):
            out[(t >= a) & (t < a + dur)] = lab
        return out

    def generate(self):
        """Tüm kaydı üretir: (iq[F,S,D], t[F], labels[F])."""
        sc, s = self.sc, self.s
        rng = np.random.default_rng(sc.seed)
        fs = s.frame_rate_hz
        total = sum(d for d, _ in sc.segments)
        n = int(total * fs)
        t = np.arange(n) / fs
        labels = self._labels_at(t)
        dist = s.distances_m

        def pulse(center):
            return np.exp(-((dist - center) / 0.03) ** 2)

        # sabit yansımalar (masa, duvar)
        static = 2.0 * pulse(0.45) * np.exp(1j * 0.3) + 1.5 * pulse(1.35) * np.exp(1j * 2.0)
        x = np.repeat(static[None, None, :], n, axis=0).repeat(s.sweeps_per_frame, axis=1).astype(complex)

        present = labels != "empty"
        breath = sc.amp_mm * 1e-3 * np.sin(2 * np.pi * sc.bpm / 60 * t)
        # hareket: yavaş rastgele yürüyüş (cm) + sweep içi hızlı titreşim
        drift = np.cumsum(rng.normal(0, 0.004, n))
        drift -= np.convolve(drift, np.ones(int(fs * 2)) / (fs * 2), mode="same")
        moving = labels == "moving"
        pos = sc.chest_m + breath + np.where(moving, drift, 0.0)
        for k, tk in enumerate(sc.taps_at_s):  # kısa, keskin itme (≈1 cm, 0.15 s)
            pos += 0.01 * np.exp(-((t - tk) / 0.04) ** 2)

        # sweep'ler kare içinde art arda ölçülür (≈2 ms aralık): hızlı hareket sweep'ler arasında faz farkı yaratır
        sweep_dt = 0.0021
        vel = np.gradient(pos) * fs
        for si in range(s.sweeps_per_frame):
            p = pos + vel * si * sweep_dt
            amp = np.where(present, sc.reflectivity, 0.0)[:, None] * np.exp(-((dist[None, :] - p[:, None]) / 0.03) ** 2)
            x[:, si, :] += amp * np.exp(1j * 4 * np.pi * p[:, None] / WAVELENGTH_M)
        if sc.fan_m is not None:
            fan = 0.002 * np.sin(2 * np.pi * 0.4 * t)
            x += (0.8 * pulse(sc.fan_m)[None, None, :] *
                  np.exp(1j * 4 * np.pi * (sc.fan_m + fan)[:, None, None] / WAVELENGTH_M))
        x += sc.noise * (rng.standard_normal(x.shape) + 1j * rng.standard_normal(x.shape))
        return x.astype(np.complex64), t, labels

    def save_npz(self, path: str | Path):
        iq, t, labels = self.generate()
        np.savez_compressed(path, iq=iq, t=t, labels=labels.astype(str), frame_rate=self.frame_rate)

    def __iter__(self) -> Iterator[Frame]:
        iq, t, labels = self.generate()
        start = time.monotonic()
        for i in range(len(t)):
            if self.realtime:
                wait = t[i] - (time.monotonic() - start)
                if wait > 0:
                    time.sleep(wait)
            yield Frame(iq=iq[i], t=float(t[i]), index=i, extra={"label": labels[i]})


def open_source(spec: str, realtime: bool = False, settings: RadarSettings = DEFAULT.radar):
    """'sim' | 'mock' | 'serial[:PORT]' | dosya yolu (.h5 / .npz)."""
    if spec == "sim":
        return SimSource(SimScenario(segments=[(30, "empty"), (60, "still"), (15, "moving"), (60, "still")]),
                         settings=settings, realtime=realtime)
    if spec == "mock":
        return SerialSource(mock=True, settings=settings)
    if spec.startswith("serial"):
        port = spec.split(":", 1)[1] if ":" in spec else "/dev/ttyUSB0"
        return SerialSource(port=port, settings=settings)
    return ReplaySource(spec, realtime=realtime)
