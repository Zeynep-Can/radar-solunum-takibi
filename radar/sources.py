from __future__ import annotations

import time
from pathlib import Path
from typing import Iterator

import numpy as np

from config import DEFAULT, RadarSettings
from radar.frame import Frame

DEFAULT_PORT = "/dev/ttyUSB0"


class SerialSource:
    def __init__(self, port: str = DEFAULT_PORT, settings: RadarSettings = DEFAULT.radar,
                 max_frames: int | None = None):
        self.port, self.settings, self.max_frames = port, settings, max_frames
        self.client = None
        self.t0_unix: float | None = None

    def open(self):
        from acconeer.exptool import a121

        self.client = a121.Client.open(serial_port=self.port)
        self.client.setup_session(self.settings.to_sensor_config())
        return self.client

    def __iter__(self) -> Iterator[Frame]:
        if self.client is None:
            self.open()
        try:
            self.client.start_session()
            t_first = None
            i = 0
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
        client, self.client = self.client, None
        if client is None:
            return
        try:
            if client.session_is_started:
                client.stop_session()
        finally:
            client.close()


def _settings_from_sensor_config(config) -> RadarSettings:
    if config.frame_rate is None:
        raise ValueError("Kayıtta sabit kare hızı (frame_rate) yok; bu kayıt kullanılamaz.")
    return RadarSettings(
        start_point=config.start_point,
        num_points=config.num_points,
        step_length=config.step_length,
        profile=config.profile.value,
        hwaas=config.hwaas,
        sweeps_per_frame=config.sweeps_per_frame,
        frame_rate_hz=float(config.frame_rate),
        receiver_gain=config.receiver_gain,
        double_buffering=config.double_buffering,
    )


class ReplaySource:
    def __init__(self, path: str | Path, realtime: bool = False):
        from acconeer.exptool import a121

        self.path, self.realtime = Path(path), realtime
        with a121.open_record(str(self.path)) as record:
            self.settings = _settings_from_sensor_config(record.session_config.sensor_config)
            self._frames = self._read_frames(record.results)
        self.frame_rate = self.settings.frame_rate_hz

    @staticmethod
    def _read_frames(results) -> list[Frame]:
        frames = []
        first_tick_time = None
        for index, result in enumerate(results):
            if first_tick_time is None:
                first_tick_time = result.tick_time
            frames.append(Frame(
                iq=np.asarray(result.frame, dtype=np.complex64),
                t=float(result.tick_time - first_tick_time),
                index=index,
                saturated=bool(result.data_saturated),
                delayed=bool(result.frame_delayed),
                calib_needed=bool(result.calibration_needed),
                temperature=result.temperature,
            ))
        return frames

    def __len__(self):
        return len(self._frames)

    def __iter__(self) -> Iterator[Frame]:
        start = time.monotonic()
        for frame in self._frames:
            if self.realtime:
                wait = frame.t - (time.monotonic() - start)
                if wait > 0:
                    time.sleep(wait)
            yield frame


def is_serial_spec(spec: str) -> bool:
    return spec == "serial" or spec.startswith("serial:")


def open_source(spec: str, realtime: bool = False, settings: RadarSettings = DEFAULT.radar):
    if is_serial_spec(spec):
        port = spec.partition(":")[2] or DEFAULT_PORT
        return SerialSource(port=port, settings=settings)
    return ReplaySource(spec, realtime=realtime)
