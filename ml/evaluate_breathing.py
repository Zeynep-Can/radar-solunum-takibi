from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from config import DEFAULT
from ml.baselines import RULE_BASED
from processing import breathing as br
from processing.presence import PresenceDetector
from radar.sources import ReplaySource
from reference import polar, sync

ROOT = Path(__file__).resolve().parents[1]


def chest_segment(frames, fs, n=DEFAULT.segment.num_cells, skip_s=8.0):
    sweeps, points = frames[0].iq.shape
    pres = PresenceDetector(points, sweeps, fs)
    inter_sum = np.zeros(points)
    for fr in frames:
        p = pres.update(fr.iq)
        if fr.t > skip_s:
            inter_sum += p.inter_depth
    c = int(inter_sum.argmax())
    return np.arange(max(0, c - n // 2), min(points, c + n // 2 + 1))


MIN_REFERENCE_COVERAGE = 0.9


def polar_rates(m, windows, ms, fs, polar_dir, seg):
    t, acc, acc_fs = polar.load_acc(Path(polar_dir) / m["polar_file"])
    t_rel_radar = t - float(m["start_unix"])
    disp = br.displacement_mm(ms[:, seg[len(seg) // 2]])
    acc_lag = sync.offset_s(disp, fs, np.linalg.norm(acc, axis=1), t_rel_radar)
    t_aligned = t_rel_radar - acc_lag
    x = polar.breathing_signal(acc, acc_fs)
    rates = []
    for start, end in windows:
        piece = x[(t_aligned >= start) & (t_aligned < end)]
        long_enough = len(piece) >= MIN_REFERENCE_COVERAGE * (end - start) * acc_fs
        rates.append(polar.rate_in_window(piece, acc_fs) if long_enough else np.nan)
    return rates


def reference_rates(m, windows, ms, fs, polar_dir, seg):
    if m.get("ref_method") == "polar_h10" and isinstance(m.get("polar_file"), str) and polar_dir:
        return polar_rates(m, windows, ms, fs, polar_dir, seg)
    if pd.notna(m.get("ref_bpm")):
        return [float(m["ref_bpm"])] * len(windows)
    return [np.nan] * len(windows)


def window_starts(num_frames: int, fs: float, s=DEFAULT.breathing, skip_s: float = 8.0) -> range:
    n = int(s.window_s * fs)
    return range(int(skip_s * fs), num_frames - n + 1, int(s.update_s * fs))


def evaluate_recording(m, raw_dir: Path, polar_dir: Path | None) -> list[dict]:
    s = DEFAULT.breathing
    src = ReplaySource(raw_dir / m.file)
    frames, fs = list(src), src.frame_rate
    ms = np.array([f.mean_sweep() for f in frames])
    seg = chest_segment(frames, fs)
    n = int(s.window_s * fs)
    starts = window_starts(len(ms), fs)
    windows = [(i / fs, (i + n) / fs) for i in starts]
    refs = reference_rates(m, windows, ms, fs, polar_dir, seg)
    rows = []
    for (start, _), i, ref in zip(windows, starts, refs):
        w = ms[i:i + n]
        row = {"file": m.file, "subject": m.subject, "t0": start, "ref": ref}
        for mode in ("weighted", "best"):
            e = br.estimate(w, seg, fs, s, combine=mode)
            row[mode] = e.bpm if e.valid else np.nan
        for name, fn in RULE_BASED.items():
            row[name] = fn(w, fs, seg, s)
        rows.append(row)
    return rows


def evaluate(meta: pd.DataFrame, raw_dir: Path, polar_dir: Path | None) -> pd.DataFrame:
    rows = []
    for _, m in meta[meta.scenario == "still"].iterrows():
        try:
            rows.extend(evaluate_recording(m, raw_dir, polar_dir))
        except (ValueError, OSError) as error:
            print(f"ATLANDI: {m.file}: {error}")
    columns = ["file", "subject", "t0", "ref", "weighted", "best", *RULE_BASED]
    return pd.DataFrame(rows, columns=columns)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for col in ["weighted", "best", *RULE_BASED]:
        err = (df[col] - df.ref).dropna()
        out.append({"method": col, "MAE": err.abs().mean(), "RMSE": np.sqrt((err ** 2).mean()),
                    "valid_%": 100 * df[col].notna().mean(), "n": len(err)})
    return pd.DataFrame(out)


def main():
    p = argparse.ArgumentParser(description="Hareketsiz kayıtlarda solunum hızı yöntemlerini referansla karşılaştırır.")
    p.add_argument("--meta", default=ROOT / "data/metadata.csv", type=Path)
    p.add_argument("--raw", default=ROOT / "data/raw", type=Path)
    p.add_argument("--polar-dir", default=None, type=Path)
    a = p.parse_args()
    df = evaluate(pd.read_csv(a.meta), a.raw, a.polar_dir)
    df.to_csv(ROOT / "results/breathing_windows.csv", index=False)
    print(summarize(df).to_string(index=False, float_format="%.2f"))


if __name__ == "__main__":
    main()
