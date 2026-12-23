import numpy as np
import pytest

from processing.presence import alpha_from_cutoff, alpha_from_tau
from processing.segment import segment_around
from radar.recorder import SUBJECT_CODE


def test_alpha_from_tau_matches_exponential_definition():
    assert alpha_from_tau(2.0, 20.0) == pytest.approx(np.exp(-1 / 40))
    assert alpha_from_tau(0.0, 20.0) == 0.0


def test_alpha_from_cutoff_is_zero_above_nyquist_and_increases_as_cutoff_drops():
    assert alpha_from_cutoff(10.0, 20.0) == 0.0
    assert alpha_from_cutoff(0.2, 20.0) > alpha_from_cutoff(6.0, 20.0) > 0.0


@pytest.mark.parametrize("stride, expected", [(1, [49, 50, 51]), (3, [47, 50, 53]), (6, [44, 50, 56])])
def test_segment_around_uses_stride(stride, expected):
    assert segment_around(50, 3, stride, 120).tolist() == expected


def test_segment_around_clips_to_range():
    assert segment_around(1, 3, 6, 120).tolist() == [1, 7]


@pytest.mark.parametrize("code, valid", [("s01", True), ("s123", True), ("none", False), ("s1", False), ("S01", False)])
def test_subject_code(code, valid):
    assert bool(SUBJECT_CODE.fullmatch(code)) is valid
