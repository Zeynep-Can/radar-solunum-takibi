"""Veri akışının her adımı için test (radar gerekmez; simülatör + Acconeer mock).

Adım numaraları docs/veri_akisi.md ile aynı.
"""
import queue
import time

import numpy as np
import pandas as pd
import pytest

from config import DEFAULT, RadarSettings
from ml.baselines import RULE_BASED, ThresholdClassifier
from ml.dataset import frames_to_windows
from processing import breathing as br
from processing.engine import Engine
from processing.features import FEATURE_NAMES
from processing.presence import PresenceDetector, PresenceResult
from processing.segment import SegmentSelector
from processing.state import AppState
from radar.sources import ReplaySource, SerialSource, SimScenario, SimSource
from reference import polar, sync

R = DEFAULT.radar
FS = R.frame_rate_hz
DIST = R.distances_m


# --- L2: seri port bant genişliği (K4) --------------------------------------
def test_link_budget():
    assert 0.7 < RadarSettings(sweeps_per_frame=16).link_usage() < 0.8
    assert RadarSettings(sweeps_per_frame=8).link_usage() < 0.4


# --- L3: veri kaynakları aynı Frame'i üretir (K15) ---------------------------
def test_sim_frame_contract():
    f = next(iter(SimSource(SimScenario(segments=[(2, "still")]))))
    assert f.iq.shape == (R.sweeps_per_frame, R.num_points) and f.iq.dtype == np.complex64
    assert f.mean_sweep().shape == (R.num_points,)


def test_npz_replay_roundtrip(tmp_path):
    sim = SimSource(SimScenario(segments=[(3, "still")]))
    sim.save_npz(tmp_path / "x.npz")
    rep = ReplaySource(tmp_path / "x.npz")
    frames = list(rep)
    assert len(frames) == 60 and frames[10].t == pytest.approx(0.5)


def test_mock_serial_source():
    frames = list(SerialSource(mock=True, max_frames=5))
    assert len(frames) == 5 and frames[0].iq.shape == (R.sweeps_per_frame, R.num_points)


def test_recorder_h5_roundtrip(tmp_path, monkeypatch):
    from radar import recorder

    monkeypatch.setattr(recorder, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(recorder, "META_CSV", tmp_path / "metadata.csv")
    monkeypatch.setattr(recorder, "MARK_CSV", tmp_path / "markers.csv")
    out = recorder.record("s99", "still", 0.8, 2, mock=True, countdown_s=0)
    meta = pd.read_csv(tmp_path / "metadata.csv")
    assert meta.iloc[0].frames == 40 and meta.iloc[0].sweeps_per_frame == R.sweeps_per_frame
    frames = list(ReplaySource(out))
    assert len(frames) == 40 and frames[0].iq.shape == (R.sweeps_per_frame, R.num_points)


# --- L4b: varlık skorları ----------------------------------------------------
def _scores(label, seconds=20):
    p = PresenceDetector(R.num_points, R.sweeps_per_frame, FS)
    out = [p.update(f.iq) for f in SimSource(SimScenario(segments=[(seconds, label)]))]
    return np.mean([o.intra for o in out[-100:]]), np.mean([o.inter for o in out[-100:]])


def test_presence_scores_order():
    e_intra, e_inter = _scores("empty")
    s_intra, s_inter = _scores("still")
    m_intra, _ = _scores("moving")
    assert s_inter > e_inter          # nefes → yavaş skor artar
    assert m_intra > 2 * s_intra      # hareket → hızlı skor belirgin artar


# --- L4d: segment ve 'sadece insan' filtresi (K8) -----------------------------
def _pres(intra, inter):
    return PresenceResult(np.asarray(intra, float), np.asarray(inter, float), 1.0, 2.0, True, int(np.argmax(inter)))


def test_human_only_rejects_inter_only_target():
    D = 20
    sel = SegmentSelector(D, FS)
    intra = np.ones(D)
    intra[5] = 1.4                    # insan: hızlı skorda da iz var
    inter = np.zeros(D)
    inter[5], inter[15] = 2.0, 3.0    # vantilatör (15) yavaş skorda daha güçlü
    seg = None
    for _ in range(int(DEFAULT.segment.determine_duration_s * FS) + 1):
        seg = sel.update(_pres(intra, inter)) if seg is None else seg
    assert seg is not None and 5 in seg and 15 not in seg


# --- L4e: solunum hızı (K9, K10) ---------------------------------------------
@pytest.mark.parametrize("bpm", [8, 12, 15, 20, 28])
def test_breathing_rate(bpm):
    iq = SimSource(SimScenario(segments=[(20, "still")], bpm=bpm)).generate()[0]
    ms = iq.mean(axis=1)
    seg = np.arange(np.argmin(abs(DIST - 0.85)) - 1, np.argmin(abs(DIST - 0.85)) + 2)
    for mode in ("weighted", "best"):
        e = br.estimate(ms, seg, FS, combine=mode)
        assert e.valid and abs(e.bpm - bpm) < 0.5, (mode, e.bpm)
    for name, fn in RULE_BASED.items():
        assert abs(fn(ms, FS, seg) - bpm) < 1.5, name


def test_breathing_rejects_noise_only():
    iq = SimSource(SimScenario(segments=[(20, "empty")])).generate()[0]
    e = br.estimate(iq.mean(axis=1), np.arange(50, 53), FS)
    assert not e.valid or e.peak_to_noise < 10


# --- L4: motor uçtan uca (durum makinesi + segment + solunum) -----------------
def test_engine_end_to_end():
    src = SimSource(SimScenario(segments=[(30, "empty"), (60, "still"), (15, "moving"), (60, "still")], bpm=15))
    eng = Engine(ThresholdClassifier())
    states, bpms = set(), []
    for f in src:
        o = eng.step(f)
        states.add(o.state)
        if o.breathing and o.breathing.valid:
            bpms.append(o.breathing.bpm)
    assert {AppState.NO_PRESENCE, AppState.ESTIMATE_BREATHING, AppState.MOVING} <= states
    assert len(bpms) >= 5 and np.median(np.abs(np.array(bpms) - 15)) < 0.5


# --- Referans + senkron (K6, K16) ---------------------------------------------
def test_sync_recovers_offset():
    taps = (3.0, 3.6, 4.2)
    iq = SimSource(SimScenario(segments=[(30, "still")], taps_at_s=taps)).generate()[0]
    c = np.argmin(abs(DIST - 0.85))
    disp = br.displacement_mm(iq.mean(axis=1)[:, c])
    afs, true_off = 100.0, 2.37
    ta = np.arange(int(30 * afs)) / afs
    acc = 1000 + 5 * np.sin(2 * np.pi * 0.25 * ta) + np.random.default_rng(1).normal(0, 0.5, len(ta))
    for tk in taps:
        acc += 80 * np.exp(-((ta - (tk + true_off)) / 0.03) ** 2)
    assert sync.offset_s(disp, FS, acc, afs) == pytest.approx(true_off, abs=0.1)


def test_polar_csv_rate(tmp_path):
    afs, n = 100.0, 3000
    t = 1_766_000_000 + np.arange(n) / afs
    z = 1000 + 20 * np.sin(2 * np.pi * (14 / 60) * (t - t[0]))
    df = pd.DataFrame({"Phone timestamp": [pd.Timestamp(x, unit="s").isoformat() for x in t],
                       "sensor timestamp [ns]": (np.arange(n) * 1e7).astype(int),
                       "X [mg]": np.full(n, 5.0), "Y [mg]": np.full(n, -3.0), "Z [mg]": z})
    p = tmp_path / "acc.txt"
    df.to_csv(p, sep=";", index=False)
    tt, acc, fs = polar.load_acc(p)
    assert fs == pytest.approx(afs, rel=0.01)
    assert polar.rate_in_window(polar.breathing_signal(acc, fs), fs) == pytest.approx(14, abs=0.5)


# --- ML: veri seti + LOSO eğitimi (K11, K12) ----------------------------------
def test_dataset_and_loso():
    from ml.train import loso

    rows = []
    for subj, (bpm, chest, seed) in {"s01": (12, 0.7, 1), "s02": (16, 0.85, 2), "s03": (20, 1.0, 3)}.items():
        for lab, segs in {"empty": [(40, "empty")], "still": [(40, "still")],
                          "moving": [(10, "still"), (30, "moving")]}.items():
            sc = SimScenario(segments=segs, bpm=bpm, chest_m=chest, seed=seed)
            frames = list(SimSource(sc))
            moving = [(10.0, 40.0)] if lab == "moving" else []
            base = "still" if lab == "moving" else lab
            for f, y, t in frames_to_windows(frames, FS, base, moving):
                rows.append(dict(zip(FEATURE_NAMES, f), label=y, subject=subj))
    df = pd.DataFrame(rows)
    assert set(df.label) == {"empty", "still", "moving"}
    res = loso(df)
    assert res["random_forest"]["macro_f1"] > 0.8


# --- L3–L5: iş parçacıkları + kuyruk + pano ----------------------------------
def test_realtime_threads_and_dashboard():
    from realtime.dashboard import build_app
    from realtime.pipeline import start

    src = SimSource(SimScenario(segments=[(40, "still")]))
    shared, acq, proc = start(src, ThresholdClassifier(), DEFAULT, None)
    proc.join(timeout=60)
    s = shared.snapshot()
    assert s["frames"] == 800 and s["dropped"] == 0
    assert s["state"] in ("ESTIMATE_BREATHING", "DETERMINE_DISTANCE")
    build_app(shared)
