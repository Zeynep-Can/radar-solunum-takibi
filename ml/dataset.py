from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from config import DEFAULT
from processing.features import FEATURE_NAMES, window_features
from processing.presence import PresenceDetector
from radar.sources import ReplaySource

ROOT = Path(__file__).resolve().parents[1]


def moving_intervals(markers: pd.DataFrame, file: str) -> list[tuple[float, float]]:
    t = sorted(markers.loc[markers.file == file, "t_s"].tolist())
    if len(t) % 2:
        raise ValueError(f"{file}: markers.csv'de tek sayıda işaret var ({len(t)}); işaretler başla/bitir çifti olmalı.")
    return [(t[i], t[i + 1]) for i in range(0, len(t), 2)]


def frames_to_windows(frames, fs: float, base_label: str, moving: list, skip_s: float = 8.0,
                      settings=DEFAULT):
    c = settings.classifier
    sweeps, points = frames[0].iq.shape
    pres = PresenceDetector(points, sweeps, fs, settings.presence)
    ms, ia, ie, out = [], [], [], []
    n_win = int(c.window_s * fs)
    next_t = c.window_s
    for fr in frames:
        p = pres.update(fr.iq)
        ms.append(fr.mean_sweep())
        ia.append(p.intra)
        ie.append(p.inter)
        if fr.t >= next_t and len(ms) >= n_win:
            next_t = fr.t + c.update_s
            t0, t1 = fr.t - c.window_s, fr.t
            if t0 < skip_s:
                continue
            overlap = [max(0, min(t1, b) - max(t0, a)) for a, b in moving]
            if any(0 < o < c.window_s for o in overlap):
                continue
            label = "moving" if any(o >= c.window_s for o in overlap) else base_label
            f = window_features(np.array(ms[-n_win:]), np.array(ia[-n_win:]), np.array(ie[-n_win:]),
                                fs, settings.breathing, c)
            out.append((f, label, t1))
    return out


def build(meta_csv: Path, markers_csv: Path, raw_dir: Path) -> pd.DataFrame:
    meta = pd.read_csv(meta_csv)
    markers = pd.read_csv(markers_csv) if markers_csv.exists() else pd.DataFrame(columns=["file", "t_s"])
    rows = []
    for _, m in meta.iterrows():
        src = ReplaySource(raw_dir / m.file)
        frames = list(src)
        for f, lab, t in frames_to_windows(frames, src.frame_rate, m.scenario, moving_intervals(markers, m.file)):
            rows.append(dict(zip(FEATURE_NAMES, f), label=lab, subject=m.subject, file=m.file, t_end=t))
    return pd.DataFrame(rows)


def main():
    p = argparse.ArgumentParser(description="Kayıtlardan pencere özellikleri çıkarıp eğitim tablosu üretir.")
    p.add_argument("--meta", default=ROOT / "data/metadata.csv", type=Path)
    p.add_argument("--markers", default=ROOT / "data/markers.csv", type=Path)
    p.add_argument("--raw", default=ROOT / "data/raw", type=Path)
    p.add_argument("--out", default=ROOT / "data/features.csv", type=Path)
    a = p.parse_args()
    df = build(a.meta, a.markers, a.raw)
    df.to_csv(a.out, index=False)
    print(df.groupby(["subject", "label"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
