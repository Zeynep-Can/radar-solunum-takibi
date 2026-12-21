"""Varlık skorları (L4b) — K8. Hazır dedektör kullanılmadan, Acconeer Presence Detector
kılavuzunda (v1.14.0, Bölüm 2.2) yayımlanan formüllerle kendimiz hesaplıyoruz.

Her kare için:
  intra (hızlı hareket) : sweep'lerin sweep ortalamasından sapması
  inter (yavaş hareket) : ortalama sweep genliğinin hızlı ve yavaş alçak geçiren filtre farkı
  gürültü               : sweep'ler üzerinde 3 kez fark alınmış sinyalin ortalama mutlak değeri
Skorlar gürültüye bölünür (normalize). Çıktı: derinlik bazlı skorlar + max + o max'ın mesafesi.

Hesap yükü: kare başına O(S·D) ≈ 16×120 karmaşık işlem, Pi'de ihmal edilebilir.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from config import DEFAULT, PresenceSettings


def alpha_from_tau(tau_s: float, fs: float) -> float:
    """Zaman sabitinden üstel yumuşatma katsayısı: α = exp(−1/(τ·fs))."""
    return float(np.exp(-1.0 / (tau_s * fs))) if tau_s > 0 else 0.0


def alpha_from_cutoff(fc: float, fs: float) -> float:
    """−3 dB kesim frekansından katsayı (Acconeer kılavuzundaki kapalı form)."""
    if fc >= fs / 2:
        return 0.0
    c = np.cos(2 * np.pi * fc / fs)
    return float(2 - c - np.sqrt(c * c - 4 * c + 3))


@dataclass
class PresenceResult:
    intra_depth: np.ndarray     # (D,) normalize intra skorları
    inter_depth: np.ndarray     # (D,) normalize inter skorları
    intra: float                # çıktı filtresinden geçmiş max intra
    inter: float                # çıktı filtresinden geçmiş max inter
    detected: bool
    distance_index: int         # tespit varsa skorun en yüksek olduğu hücre, yoksa -1


class PresenceDetector:
    def __init__(self, num_points: int, sweeps_per_frame: int, frame_rate: float,
                 settings: PresenceSettings = DEFAULT.presence):
        if sweeps_per_frame < 4:
            raise ValueError("gürültü tahmini için sweeps_per_frame >= 4 olmalı")
        s, fs = settings, frame_rate
        self.s = s
        self.ns = sweeps_per_frame
        self.a_intra = alpha_from_tau(s.intra_frame_time_const, fs)
        self.a_intra_out = alpha_from_tau(s.intra_output_time_const, fs)
        self.a_fast = alpha_from_cutoff(s.inter_frame_fast_cutoff, fs)
        self.a_slow = alpha_from_cutoff(s.inter_frame_slow_cutoff, fs)
        self.a_inter_dev = alpha_from_tau(s.inter_frame_deviation_time_const, fs)
        self.a_inter_out = alpha_from_tau(s.inter_output_time_const, fs)
        self.a_noise = alpha_from_tau(s.noise_time_const, fs)
        self.noise_norm = 1.0 / np.sqrt(sum(c * c for c in (1, 3, 3, 1)))   # N_diff = 3
        z = np.zeros(num_points)
        self.intra_dev = z.copy()
        self.inter_dev = z.copy()
        self.y_fast = None
        self.y_slow = None
        self.noise = None
        self.intra_out = 0.0
        self.inter_out = 0.0

    def update(self, iq: np.ndarray) -> PresenceResult:
        """iq: (S, D) karmaşık kare."""
        ns = self.ns
        mean = iq.mean(axis=0)

        # gürültü tahmini: sweep'ler üzerinde 3 kez fark
        d3 = np.diff(iq, n=3, axis=0)
        n_now = np.abs(d3).mean(axis=0) * self.noise_norm
        self.noise = n_now if self.noise is None else self.a_noise * self.noise + (1 - self.a_noise) * n_now
        noise = np.maximum(self.noise, 1e-9)

        # intra: kare içi sapma
        dev = np.sqrt(ns / (ns - 1)) * np.abs(iq - mean).mean(axis=0)
        self.intra_dev = self.a_intra * self.intra_dev + (1 - self.a_intra) * dev
        intra_depth = self.intra_dev / noise

        # inter: kareler arası genlik değişimi
        y = np.abs(mean)
        if self.y_fast is None:
            self.y_fast, self.y_slow = y.copy(), y.copy()
        self.y_fast = self.a_fast * self.y_fast + (1 - self.a_fast) * y
        self.y_slow = self.a_slow * self.y_slow + (1 - self.a_slow) * y
        inter_now = np.sqrt(ns) * np.abs(self.y_fast - self.y_slow)
        self.inter_dev = self.a_inter_dev * self.inter_dev + (1 - self.a_inter_dev) * inter_now
        inter_depth = self.inter_dev / noise

        self.intra_out = self.a_intra_out * self.intra_out + (1 - self.a_intra_out) * intra_depth.max()
        self.inter_out = self.a_inter_out * self.inter_out + (1 - self.a_inter_out) * inter_depth.max()

        intra_hit = self.intra_out > self.s.intra_threshold
        inter_hit = self.inter_out > self.s.inter_threshold
        detected = bool(intra_hit or inter_hit)
        if intra_hit:            # hızlı skor daha güncel → mesafe ondan (Acconeer önerisi)
            idx = int(intra_depth.argmax())
        elif inter_hit:
            idx = int(inter_depth.argmax())
        else:
            idx = -1
        return PresenceResult(intra_depth, inter_depth, self.intra_out, self.inter_out, detected, idx)
