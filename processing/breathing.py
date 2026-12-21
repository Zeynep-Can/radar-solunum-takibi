"""Solunum hızı (L4e) — K9, K10. Her `update_s` (10 sn) saniyede bir, son `window_s` (20 sn) üzerinden.

Girdi : mean_sweeps (N, D) karmaşık — tampondaki son 20 sn'nin sweep ortalamaları
        segment (k,)              — göğüs hücreleri (segment.py)
Çıktı : BreathingEstimate (nefes/dk, kullanılan hücreler, ağırlıklar, birleşik yer değiştirme)

Her hücre için:
  1. Statik bileşeni çıkar (z − ortalama z)       → faz merkezi orijine taşınır, unwrap kararlı olur
  2. Faz → unwrap → yer değiştirme d = φ·λ/(4π) [mm]
  3. Doğrusal eğilimi çıkar, bant geçiren 0.1–0.6 Hz (Butterworth, sıfır fazlı)
  4. PSD (Welch) → solunum bandındaki tepe
  5. Kalite kontrolü (K8 ikinci aşama): tepe/gürültü ≥ min_peak_to_noise ve ikinci tepe ≤ oran × tepe
Birleştirme:
  weighted : geçerli hücrelerin yer değiştirmeleri, solunum bandı PSD gücüyle ağırlıklı toplanır
             (faz değil, yer değiştirme toplanır → sinyaller birbirini söndürmez)
  best     : en güçlü tek hücre (ablasyon için)
Son olarak birleşik sinyalin PSD tepesi + parabolik interpolasyon → nefes/dk.

Hesap yükü: 3 hücre × 400 örnek, 10 sn'de bir → Pi'de birkaç ms.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

from config import DEFAULT, WAVELENGTH_M, BreathingSettings


def displacement_mm(z: np.ndarray) -> np.ndarray:
    z = z - z.mean()
    phase = np.unwrap(np.angle(z))
    d = phase * WAVELENGTH_M / (4 * np.pi) * 1e3
    return signal.detrend(d)


def bandpass(x: np.ndarray, fs: float, band: tuple, order: int = 4) -> np.ndarray:
    sos = signal.butter(order, band, btype="bandpass", fs=fs, output="sos")
    return signal.sosfiltfilt(sos, x)


def psd(x: np.ndarray, fs: float):
    nfft = max(4096, 1 << int(np.ceil(np.log2(len(x)))))
    f, p = signal.periodogram(x * signal.windows.hann(len(x)), fs=fs, nfft=nfft)
    return f, p


def peak_in_band(f: np.ndarray, p: np.ndarray, band: tuple):
    """Banttaki tepe frekansı (parabolik interpolasyonlu), tepe/gürültü ve ikinci tepe oranı."""
    m = (f >= band[0]) & (f <= band[1])
    fb, pb = f[m], p[m]
    k = int(np.argmax(pb))
    if 0 < k < len(pb) - 1:
        a, b, c = np.log(pb[k - 1:k + 2] + 1e-30)
        den = a - 2 * b + c
        delta = 0.5 * (a - c) / den if den != 0 else 0.0
        fpk = fb[k] + delta * (fb[1] - fb[0])
    else:
        fpk = fb[k]
    noise = np.median(pb) + 1e-30
    peaks, _ = signal.find_peaks(pb)
    others = sorted((pb[i] for i in peaks if abs(fb[i] - fb[k]) > 0.05), reverse=True)
    second = others[0] / pb[k] if others else 0.0
    return float(fpk), float(pb[k] / noise), float(second), float(pb.sum())


@dataclass
class BreathingEstimate:
    bpm: float | None
    cells: np.ndarray              # kullanılan (geçerli) hücreler
    weights: np.ndarray
    displacement_mm: np.ndarray    # birleşik, filtreli yer değiştirme
    peak_to_noise: float
    valid: bool


def estimate(mean_sweeps: np.ndarray, segment: np.ndarray, fs: float,
             s: BreathingSettings = DEFAULT.breathing, combine: str | None = None) -> BreathingEstimate:
    combine = combine or s.combine
    disp, power, ok = [], [], []
    for d in segment:
        x = bandpass(displacement_mm(mean_sweeps[:, d]), fs, s.band_hz, s.filter_order)
        f, p = psd(x, fs)
        _, pn, second, pw = peak_in_band(f, p, s.band_hz)
        disp.append(x)
        power.append(pw)
        ok.append(pn >= s.min_peak_to_noise and second <= s.max_second_peak_ratio)
    disp, power, ok = np.array(disp), np.array(power), np.array(ok)

    if not ok.any():
        return BreathingEstimate(None, np.array([], int), np.array([]), np.zeros(len(mean_sweeps)), 0.0, False)

    if combine == "best":
        i = int(np.argmax(np.where(ok, power, -1)))
        w = np.zeros(len(segment))
        w[i] = 1.0
    else:
        w = np.where(ok, power, 0.0)
        w = w / w.sum()
    # hücreler arası işaret farkını düzelt (aynı göğüs hareketi zıt fazlı görünebilir)
    ref = disp[int(np.argmax(w))]
    signs = np.sign(np.sum(disp * ref, axis=1))
    signs[signs == 0] = 1
    combined = np.sum((w * signs)[:, None] * disp, axis=0)
    f, p = psd(combined, fs)
    fpk, pn, _, _ = peak_in_band(f, p, s.band_hz)
    return BreathingEstimate(fpk * 60.0, np.asarray(segment)[ok], w[ok], combined, pn, True)
