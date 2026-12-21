"""Radar ↔ Polar H10 zaman hizalaması (K16): saat + 3 vuruş izi.

Kaba hizalama : metadata.csv'deki start_unix (Pi saati) ve telefonun zaman damgaları
İnce hizalama : kaydın başındaki 3 göğüs vuruşu hem radar yer değiştirmesinde hem ivmede keskin
                tepeler oluşturur. İki dizinin ilk 3-tepe kümesi bulunur, ilk tepeler arası fark = ofset.

ofset > 0 → H10 olayları radara göre ofset saniye SONRA kaydedilmiş görünüyor.
Kullanım: t_h10_hizalı = t_h10_unix − start_unix − ofset
"""
from __future__ import annotations

import numpy as np
from scipy import signal


def tap_times(x: np.ndarray, fs: float, search_s: float = 30.0, n_taps: int = 3) -> np.ndarray:
    """Yüksek geçiren enerjideki ilk `n_taps` belirgin tepe (sn)."""
    x = np.asarray(x, float)[: int(search_s * fs)]
    sos = signal.butter(2, min(3.0, fs / 2 * 0.8), btype="highpass", fs=fs, output="sos")
    e = np.abs(signal.sosfiltfilt(sos, x - x.mean()))
    peaks, props = signal.find_peaks(e, height=np.percentile(e, 99) * 0.5, distance=int(0.25 * fs))
    if len(peaks) < n_taps:
        raise ValueError(f"senkron vuruşu bulunamadı ({len(peaks)} tepe). Kaydın başında 3 vuruş var mı?")
    top = np.sort(peaks[np.argsort(props["peak_heights"])[-n_taps:]])
    return top / fs


def offset_s(radar_disp: np.ndarray, radar_fs: float, acc_mag: np.ndarray, acc_fs: float,
             acc_t0_rel: float = 0.0) -> float:
    """radar_disp: radar yer değiştirmesi (kayıt başından), acc_mag: ivme büyüklüğü.
    acc_t0_rel: ivme dizisinin ilk örneğinin radar başlangıcına göre kaba zamanı (saatlerden)."""
    tr = tap_times(radar_disp, radar_fs)
    ta = tap_times(acc_mag, acc_fs) + acc_t0_rel
    return float(np.median(ta - tr))
