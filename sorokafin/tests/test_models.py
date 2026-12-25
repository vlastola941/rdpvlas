import pandas as pd

from sorokafin.models import CrossConfig, CubeConfig, detect_cross, detect_engulfing, update_cube_setup


def _frame(values, periods=12):
    index = pd.date_range("2024-01-01", periods=periods, freq="15min", tz="UTC")
    rows = []
    for position in range(periods):
        rows.append({"open": 100 + position * 0.1, "high": 100.5 + position * 0.1, "low": 99.5 + position * 0.1, "close": 100.2 + position * 0.1})
    frame = pd.DataFrame(rows, index=index)
    for position, values_row in values.items():
        frame.loc[index[position], ["open", "high", "low", "close"]] = values_row
    return frame, index


def _cross_frame():
    return _frame(
        {
            5: [100.0, 101.2, 99.8, 101.0],
            6: [101.0, 102.2, 100.8, 102.0],
            7: [102.0, 103.2, 101.8, 103.0],
            8: [103.2, 103.5, 99.4, 99.5],
        }
    )


def test_cross_requires_body_cover_and_close_beyond_first_open():
    frame, _ = _cross_frame()
    signal = detect_cross(frame, 8, CrossConfig())
    assert signal is not None
    assert signal.direction == "SELL"
    assert signal.entry == 103.0
    assert signal.stop == 103.5
    assert signal.target == 101.0
    invalid = frame.copy()
    invalid.loc[invalid.index[8], "close"] = 100.5
    assert detect_cross(invalid, 8, CrossConfig()) is None


def test_cross_atr_filter_can_reject_small_fourth_body():
    frame, _ = _cross_frame()
    assert detect_cross(frame, 8, CrossConfig(min_body_atr=100.0)) is None


def test_cube_reverse_breakout_uses_closed_confirmation():
    frame, index = _frame(
        {
            4: [100.0, 101.0, 99.0, 100.5],
            5: [101.0, 101.5, 98.0, 98.5],
            6: [99.0, 100.0, 98.5, 99.5],
            7: [100.0, 103.0, 99.0, 102.5],
        }
    )
    setup = detect_engulfing(frame, 5, CubeConfig())
    assert setup is not None and setup.direction == "LONG"
    assert update_cube_setup(setup, frame, 6, CubeConfig()) is None
    signal = update_cube_setup(setup, frame, 7, CubeConfig(reward_multiple=1.5))
    assert signal is not None
    assert signal.direction == "LONG"
    assert signal.cube_height == 4.5
    assert signal.target_offset == 6.75
    assert signal.limit_price is None


def test_cube_setup_expires_before_late_breakout():
    frame, _ = _frame(
        {
            4: [100.0, 101.0, 99.0, 100.5],
            5: [101.0, 101.5, 98.0, 98.5],
            7: [100.0, 103.0, 99.0, 102.5],
        }
    )
    setup = detect_engulfing(frame, 5, CubeConfig(max_wait_bars=1))
    assert setup is not None
    assert update_cube_setup(setup, frame, 7, CubeConfig(max_wait_bars=1)) is None
