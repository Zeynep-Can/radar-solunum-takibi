from __future__ import annotations

from dataclasses import dataclass, field

C_M_S = 299_792_458.0
CENTER_FREQ_HZ = 60.5e9
WAVELENGTH_M = C_M_S / CENTER_FREQ_HZ
POINT_SPACING_M = 0.0025
MAX_BAUD = 2_000_000

LABELS = ("empty", "still", "moving")


@dataclass(frozen=True)
class RadarSettings:
    start_point: int = 120
    num_points: int = 120
    step_length: int = 4
    profile: int = 3
    hwaas: int = 16
    sweeps_per_frame: int = 16
    frame_rate_hz: float = 20.0
    receiver_gain: int = 16
    double_buffering: bool = False

    @property
    def distances_m(self):
        import numpy as np

        return (self.start_point + np.arange(self.num_points) * self.step_length) * POINT_SPACING_M

    def link_bitrate(self) -> float:
        return self.num_points * self.sweeps_per_frame * 4 * 10 * self.frame_rate_hz

    def link_usage(self, baud: int = MAX_BAUD) -> float:
        return self.link_bitrate() / baud

    def to_sensor_config(self):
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
    determine_duration_s: float = 6.0
    distance_lp_time_const: float = 1.0
    num_cells: int = 3
    cell_stride: int = 1
    human_only: bool = True
    human_intra_ratio: float = 1.05
    human_lookback_s: float = 10.0
    empty_baseline_factor: float = 1.5


@dataclass(frozen=True)
class BreathingSettings:
    window_s: float = 20.0
    update_s: float = 10.0
    band_hz: tuple = (0.1, 0.6)
    filter_order: int = 4
    combine: str = "weighted"
    min_peak_to_noise: float = 2.0
    max_second_peak_ratio: float = 0.3


@dataclass(frozen=True)
class ClassifierSettings:
    window_s: float = 6.0
    update_s: float = 1.0
    moving_band_hz: tuple = (1.0, 5.0)


@dataclass(frozen=True)
class StateSettings:
    moving_hold_s: float = 3.0
    empty_hold_s: float = 5.0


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
