import pygame
import pytest

from plugins.parameter_window import _BAR_LEN, _VALUE_GAP, _VALUE_W, _fit_text
from uilib.config import Config

# Values the pedal really shows: a 5-digit frequency, a signed dB, a percentage.
# At the old 42 px column every one of these but the shortest was cut.
REAL_VALUES = ["20000 Hz", "12500Hz", "1.25kHz", "-12.5dB", "100.0%", "440 Hz", "0.5dB"]


@pytest.fixture(scope="module")
def value_font():
    pygame.init()
    return Config().get_font("small")


@pytest.mark.parametrize("value", REAL_VALUES)
def test_a_real_value_is_not_cut_by_the_value_column(value: str, value_font):
    assert _fit_text(value, value_font, _VALUE_W) == value


def test_the_window_reserves_room_for_its_own_columns():
    """_window_size builds the width from these constants, so raising one can no
    longer leave the window too narrow for the column it widened."""
    from plugins.parameter_window import _MIN_ROW_WINDOW_W

    assert _MIN_ROW_WINDOW_W >= _BAR_LEN + _VALUE_GAP + _VALUE_W
