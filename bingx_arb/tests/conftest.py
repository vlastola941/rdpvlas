import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def pair_frame_factory():
    def factory(z_scores, b_price=100.0, start="2024-01-02 10:00:00"):
        z_scores = list(z_scores)
        index = pd.date_range(start=start, periods=len(z_scores), freq="15min", tz="UTC")
        frame = pd.DataFrame(
            {
                "A": [b_price * np.exp(z) for z in z_scores],
                "B": [b_price] * len(z_scores),
            },
            index=index,
        )
        return frame

    return factory
