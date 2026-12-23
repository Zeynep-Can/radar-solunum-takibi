import numpy as np
import pytest

from config import DEFAULT, POINT_SPACING_M, RadarSettings


def test_sixteen_sweeps_use_about_77_percent_of_link():
    assert RadarSettings(sweeps_per_frame=16).link_usage() == pytest.approx(0.77, abs=0.01)


def test_eight_sweeps_use_under_40_percent_of_link():
    assert RadarSettings(sweeps_per_frame=8).link_usage() < 0.4


def test_distances_match_settings():
    radar = DEFAULT.radar
    distances = radar.distances_m
    assert len(distances) == radar.num_points
    assert distances[0] == pytest.approx(radar.start_point * POINT_SPACING_M)
    assert np.allclose(np.diff(distances), radar.step_length * POINT_SPACING_M)
