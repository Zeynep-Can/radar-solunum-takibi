"""Projenin tüm ayarları tek yerde.

Her değerin yanında hangi karara dayandığı yazıyor (K-numaraları docs/mimari.md, Bölüm 1).
"ONAY BEKLİYOR" yazan değerler henüz karara bağlanmadı.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# --- Fiziksel sabitler -------------------------------------------------------
C_M_S = 299_792_458.0
CENTER_FREQ_HZ = 60.5e9                      # A121 merkez frekansı (yaklaşık)
WAVELENGTH_M = C_M_S / CENTER_FREQ_HZ        # ≈ 4.96 mm → 360° faz = λ/2 ≈ 2.5 mm
POINT_SPACING_M = 0.0025                     # A121 mesafe ızgarası: 1 nokta = 2.5 mm
MAX_BAUD = 2_000_000                         # XM125 exploration server'ın bildirdiği üst sınır

# Etiketler (K11)
LABELS = ("empty", "still", "moving")


@dataclass(frozen=True)
class RadarSettings:
    """Sensör ayarları (L0–L1). Değerlerin gerekçesi: docs/plan.md Bölüm 3."""

    start_point: int = 120          # 0.30 m (Profil 3 için en az 0.28 m)
    num_points: int = 120           # step 4 → 10 mm → 0.30–1.49 m
    step_length: int = 4
    profile: int = 3
    hwaas: int = 16                 # 120×16 sweep'te ≈34 ms/kare, 50 ms'ye sığar
    sweeps_per_frame: int = 16      # K4: kart gelince 16 ve 8 test edilip seçilecek
    frame_rate_hz: float = 20.0
    receiver_gain: int = 16         # data_saturated gelirse düşür
    double_buffering: bool = False  # faz bozulmasını önlemek için kapalı

    @property
    def distances_m(self):
        import numpy as np

        return (self.start_point + np.arange(self.num_points) * self.step_length) * POINT_SPACING_M

    def link_bitrate(self) -> float:
        """Seri porttan geçmesi gereken bit/s (karmaşık int16 = 4 bayt, UART'ta bayt başı 10 bit)."""
        return self.num_points * self.sweeps_per_frame * 4 * 10 * self.frame_rate_hz

    def link_usage(self, baud: int = MAX_BAUD) -> float:
        return self.link_bitrate() / baud

    def to_sensor_config(self):
        """acconeer-exptool SensorConfig nesnesine çevirir (radar kütüphanesi yalnızca burada gerekir)."""
        from acconeer.exptool import a121

        return a121.SensorConfig(
            start_point=self.start_point,
            num_points=self.num_points,
            step_length=self.step_length,
            profile=getattr(a121.Profile, f"PROFILE_{self.profile}"),
            hwaas=self.hwaas,
            sweeps_per_frame=self.sweeps_per_frame,
            frame_rate=self.frame_rate_hz,
            receiver_gain=self.receiver_gain,
            double_buffering=self.double_buffering,
        )


@dataclass(frozen=True)
class PresenceSettings:
    """Varlık skorları (L4b). Varsayılanlar Acconeer Presence Detector kılavuzundaki değerler."""

    intra_frame_time_const: float = 0.15
    intra_output_time_const: float = 0.3
    inter_frame_fast_cutoff: float = 6.0
    inter_frame_slow_cutoff: float = 0.2
    inter_frame_deviation_time_const: float = 0.5
    inter_output_time_const: float = 2.0
    noise_time_const: float = 10.0
    intra_threshold: float = 1.3
    inter_threshold: float = 1.0


@dataclass(frozen=True)
class SegmentSettings:
    """Göğüs segmenti seçimi (L4d) — K8."""

    determine_duration_s: float = 6.0      # Acconeer önerisi 5–10 sn
    distance_lp_time_const: float = 1.0
    num_cells: int = 3                     # merkez ± 1 hücre (Acconeer varsayılanı 3 nokta)
    human_only: bool = True                # insan: hem intra hem inter tepe; vantilatör: yalnız inter
    human_intra_ratio: float = 1.05        # aday hücrenin son N sn'deki intra max'ı / tüm hücrelerin medyanı ≥ bu oran
                                           # (simülasyonla seçildi; Hafta 3'te gerçek veriyle ayarlanacak)
    human_lookback_s: float = 10.0
    empty_baseline_factor: float = 1.5     # boş oda kaydından mesafeye özel eşik = factor × baseline


@dataclass(frozen=True)
class BreathingSettings:
    """Solunum hızı (L4e) — K9, K10."""

    window_s: float = 20.0                 # K10
    update_s: float = 10.0                 # K10
    band_hz: tuple = (0.1, 0.6)            # 6–36 nefes/dk
    filter_order: int = 4
    combine: str = "weighted"              # K9: "weighted" (ana yöntem) | "best" (ablasyon)
    # Kalite maskesi — kaynağı doğrulanmadı (docs/mimari.md Bölüm 6); kendi verimizle ayarlanacak
    min_peak_to_noise: float = 2.0
    max_second_peak_ratio: float = 0.3


@dataclass(frozen=True)
class ClassifierSettings:
    """Durum sınıflandırması (L4f) — K11, K12."""

    window_s: float = 6.0                  # ONAY BEKLİYOR
    update_s: float = 1.0                  # ONAY BEKLİYOR (öneri: 1 sn)
    moving_band_hz: tuple = (1.0, 5.0)


@dataclass(frozen=True)
class StateSettings:
    """Durum makinesi (L4c)."""

    moving_hold_s: float = 3.0             # hareket bittikten sonra bu kadar sakin kalınca mesafe yeniden aranır
    empty_hold_s: float = 5.0              # bu kadar süre 'empty' gelirse NO_PRESENCE


@dataclass(frozen=True)
class AppSettings:
    radar: RadarSettings = field(default_factory=RadarSettings)
    presence: PresenceSettings = field(default_factory=PresenceSettings)
    segment: SegmentSettings = field(default_factory=SegmentSettings)
    breathing: BreathingSettings = field(default_factory=BreathingSettings)
    classifier: ClassifierSettings = field(default_factory=ClassifierSettings)
    state: StateSettings = field(default_factory=StateSettings)
    dashboard_port: int = 8050


DEFAULT = AppSettings()
