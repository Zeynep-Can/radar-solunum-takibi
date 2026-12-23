from __future__ import annotations

import numpy as np
from scipy import signal


def tap_times(x: np.ndarray, fs: float, search_s: float = 30.0, n_taps: int = 3) -> np.ndarray:
    x = np.asarray(x, float)[: int(search_s * fs)]
    if len(x) < int(fs):
        raise ValueError("senkron araması için sinyal çok kısa")
    sos = signal.butter(2, min(3.0, fs / 2 * 0.8), btype="highpass", fs=fs, output="sos")
    e = np.abs(signal.sosfiltfilt(sos, x - x.mean()))
    peaks, props = signal.find_peaks(e, height=np.percentile(e, 99) * 0.5, distance=int(0.25 * fs))
    if len(peaks) < n_taps:
        raise ValueError(f"senkron vuruşu bulunamadı ({len(peaks)} tepe). Kaydın başında 3 vuruş var mı?")
    top = np.sort(peaks[np.argsort(props["peak_heights"])[-n_taps:]])
    return top / fs


def offset_s(radar_disp: np.ndarray, radar_fs: float, acc_mag: np.ndarray, acc_t_rel_radar: np.ndarray,
             search_s: float = 30.0, clock_margin_s: float = 10.0) -> float:
    in_search = (acc_t_rel_radar >= -clock_margin_s) & (acc_t_rel_radar < search_s + clock_margin_s)
    if in_search.sum() < 2:
        raise ValueError("ivme kaydı radar kaydının başlangıcıyla örtüşmüyor")
    acc_times = acc_t_rel_radar[in_search]
    acc_fs = 1.0 / np.median(np.diff(acc_times))
    radar_taps = tap_times(radar_disp, radar_fs, search_s)
    acc_taps = tap_times(np.asarray(acc_mag)[in_search], acc_fs, search_s + 2 * clock_margin_s) + acc_times[0]
    return float(np.median(acc_taps - radar_taps))
