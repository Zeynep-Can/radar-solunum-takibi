from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from config import DEFAULT
from ml.evaluate_breathing import chest_segment, window_starts
from processing import breathing as br
from radar.sources import ReplaySource
from reference import polar

pytestmark = pytest.mark.recording

DATA = Path(__file__).resolve().parents[1] / "data"
H10_ACC_RATES_HZ = (25, 50, 100, 200)


def recording_rows():
    metadata = DATA / "metadata.csv"
    rows = []
    if metadata.exists():
        rows = [row for _, row in pd.read_csv(metadata).iterrows() if (DATA / "raw" / row.file).exists()]
    if not rows:
        skip = pytest.mark.skip(reason="data/metadata.csv ya da data/raw altında kayıt dosyası yok")
        return [pytest.param(None, marks=skip, id="kayit-yok")]
    return [pytest.param(row, id=row.file) for row in rows]


@pytest.mark.parametrize("row", recording_rows())
def test_replay_contract(row):
    source = ReplaySource(DATA / "raw" / row.file)
    frames = list(source)
    shape = (row.sweeps_per_frame, source.settings.num_points)
    assert all(frame.iq.shape == shape for frame in frames)
    intervals = np.diff([frame.t for frame in frames])
    assert np.all(intervals > 0)
    assert np.median(intervals) == pytest.approx(1 / source.frame_rate, rel=0.02)


@pytest.mark.parametrize("row", recording_rows())
def test_metronome_breathing_rate(row):
    if row.scenario != "still" or row.ref_method != "metronom" or pd.isna(row.ref_bpm):
        pytest.skip("metronom referanslı hareketsiz kayıt değil")
    source = ReplaySource(DATA / "raw" / row.file)
    frames, fs = list(source), source.frame_rate
    mean_sweeps = np.array([frame.mean_sweep() for frame in frames])
    segment = chest_segment(frames, fs)
    window = int(DEFAULT.breathing.window_s * fs)
    estimates = [br.estimate(mean_sweeps[i:i + window], segment, fs) for i in window_starts(len(frames), fs)]
    rates = [estimate.bpm for estimate in estimates if estimate.valid]
    assert rates, "geçerli solunum penceresi yok"
    assert np.median(rates) == pytest.approx(float(row.ref_bpm), abs=1.0)


@pytest.mark.parametrize("row", recording_rows())
def test_polar_accelerometer_file(row):
    name = row.get("polar_file")
    if not isinstance(name, str) or not (DATA / "polar" / name).exists():
        pytest.skip("data/polar altında Polar dosyası yok")
    times, _, fs = polar.load_acc(DATA / "polar" / name)
    assert np.all(np.diff(times) > 0)
    assert any(fs == pytest.approx(rate, rel=0.05) for rate in H10_ACC_RATES_HZ)
