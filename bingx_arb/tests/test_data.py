import pandas as pd

from pairsbot.data import align_pair


def test_align_pair_uses_inner_timestamp_join():
    index_a = pd.date_range("2024-01-01", periods=3, freq="15min", tz="UTC")
    index_b = index_a[1:]
    series_a = pd.Series([1.0, 2.0, 3.0], index=index_a)
    series_b = pd.Series([4.0, 5.0], index=index_b)
    aligned = align_pair(series_a, series_b)
    assert list(aligned.index) == list(index_b)
    assert list(aligned["A"]) == [2.0, 3.0]
