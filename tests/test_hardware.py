import time

import numpy as np
import pandas as pd
import pytest

from config import DEFAULT
from radar import recorder
from radar.sources import ReplaySource, SerialSource

pytestmark = pytest.mark.hardware

RADAR = DEFAULT.radar
FRAME_SHAPE = (RADAR.sweeps_per_frame, RADAR.num_points)


def test_server_info(radar_port):
    source = SerialSource(port=radar_port)
    try:
        client = source.open()
        assert client.server_info.connected_sensors
    finally:
        source.close()


def test_frame_shape(radar_port):
    frames = list(SerialSource(port=radar_port, max_frames=5))
    assert len(frames) == 5
    for frame in frames:
        assert frame.iq.shape == FRAME_SHAPE
        assert np.iscomplexobj(frame.iq)


def test_thirty_second_run_keeps_rate_without_flags(radar_port):
    source = SerialSource(port=radar_port, max_frames=int(30 * RADAR.frame_rate_hz))
    arrivals, delayed, saturated = [], 0, 0
    for frame in source:
        arrivals.append(time.monotonic())
        delayed += frame.delayed
        saturated += frame.saturated
    assert delayed == 0
    assert saturated == 0
    rate = (len(arrivals) - 1) / (arrivals[-1] - arrivals[0])
    assert rate == pytest.approx(RADAR.frame_rate_hz, rel=0.05)


def test_record_then_replay(radar_port, tmp_path, monkeypatch):
    monkeypatch.setattr(recorder, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(recorder, "META_CSV", tmp_path / "metadata.csv")
    monkeypatch.setattr(recorder, "MARK_CSV", tmp_path / "markers.csv")
    path = recorder.record("test", "still", 0.8, 5, port=radar_port, countdown_s=0)
    metadata = pd.read_csv(tmp_path / "metadata.csv")
    assert len(metadata) == 1
    assert metadata.iloc[0].file == path.name
    frames = list(ReplaySource(path))
    assert len(frames) == metadata.iloc[0].frames == int(5 * RADAR.frame_rate_hz)
    assert all(frame.iq.shape == FRAME_SHAPE for frame in frames)
