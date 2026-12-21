"""Solunum hızı değerlendirmesi ve ablasyon (K9, K10, K12) — laptopta.

Her 'still' kaydı için 20 sn pencere, 10 sn adım:
  radar yöntemleri : weighted (ana), best (tek hücre), + Lambrecht tipi kural tabanlı 3 yöntem
  referans         : Polar H10 ACC (polar_file + senkron) veya metronom (ref_bpm)
Metrikler: MAE, RMSE (nefes/dk), geçerli pencere oranı.

    python -m ml.evaluate_breathing --polar-dir data/polar
"""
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
    """Offline: inter skorunun zaman ortalaması en yüksek hücre etrafı (canlıdaki seçimin sabit hâli)."""
    S, D = frames[0].iq.shape
    pres = PresenceDetector(D, S, fs)
    acc = np.zeros(D)
    for fr in frames:
        p = pres.update(fr.iq)
        if fr.t > skip_s:
            acc += p.inter_depth
    c = int(acc.argmax())
    return np.arange(max(0, c - n // 2), min(D, c + n // 2 + 1))


def reference_rates(m, windows, ms, fs, polar_dir, seg):
    if m.get("ref_method") == "polar_h10" and isinstance(m.get("polar_file"), str) and polar_dir:
        t, acc, afs = polar.load_acc(Path(polar_dir) / m["polar_file"])
        rough = t[0] - float(m["start_unix"])
        disp = br.displacement_mm(ms[:, seg[len(seg) // 2]])
        off = sync.offset_s(disp, fs, np.linalg.norm(acc, axis=1), afs, rough)
        tt = t - float(m["start_unix"]) - off
        x = polar.breathing_signal(acc, afs)
        return [polar.rate_in_window(x[(tt >= a) & (tt < b)], afs) for a, b in windows]
    if pd.notna(m.get("ref_bpm")):
        return [float(m["ref_bpm"])] * len(windows)
    return [np.nan] * len(windows)



def evaluate(meta: pd.DataFrame, raw_dir: Path, polar_dir: Path | None) -> pd.DataFrame:
    s = DEFAULT.breathing
    rows = []
    for _, m in meta[meta.scenario == "still"].iterrows():
        src = ReplaySource(raw_dir / m.file)
        frames, fs = list(src), src.frame_rate
        ms = np.array([f.mean_sweep() for f in frames])
        seg = chest_segment(frames, fs)
        n = int(s.window_s * fs)
        starts = range(int(8 * fs), len(ms) - n, int(s.update_s * fs))
        windows = [(i / fs, (i + n) / fs) for i in starts]
        refs = reference_rates(m, windows, ms, fs, polar_dir, seg)
        for (a, b), i, ref in zip(windows, starts, refs):
            w = ms[i:i + n]
            row = {"file": m.file, "subject": m.subject, "t0": a, "ref": ref}
            for mode in ("weighted", "best"):
                e = br.estimate(w, seg, fs, s, combine=mode)
                row[mode] = e.bpm if e.valid else np.nan
            for name, fn in RULE_BASED.items():
                row[name] = fn(w, fs, seg, s)
            rows.append(row)
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for col in ["weighted", "best", *RULE_BASED]:
        err = (df[col] - df.ref).dropna()
        out.append({"method": col, "MAE": err.abs().mean(), "RMSE": np.sqrt((err ** 2).mean()),
                    "valid_%": 100 * df[col].notna().mean(), "n": len(err)})
    return pd.DataFrame(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--meta", default=ROOT / "data/metadata.csv", type=Path)
    p.add_argument("--raw", default=ROOT / "data/raw", type=Path)
    p.add_argument("--polar-dir", default=None, type=Path)
    a = p.parse_args()
    df = evaluate(pd.read_csv(a.meta), a.raw, a.polar_dir)
    df.to_csv(ROOT / "results/breathing_windows.csv", index=False)
    print(summarize(df).to_string(index=False, float_format="%.2f"))


if __name__ == "__main__":
    main()
