import json

import pandas as pd

from martin_luk_sorokafin_research.compare import main
from martin_luk_sorokafin_research.synthetic import synthetic_frame


def test_synthetic_smoke_frame_is_seeded_and_deterministic():
    first = synthetic_frame(120, seed=7)
    second = synthetic_frame(120, seed=7)
    pd.testing.assert_frame_equal(first, second)
    assert {"open", "high", "low", "close", "volume"}.issubset(first.columns)


def test_compare_cli_synthetic_smoke_writes_summary(tmp_path):
    output = tmp_path / "ablation.json"
    summary = main(["--synthetic-smoke", "--periods", "120", "--folds", "2", "--output", str(output)])
    assert output.exists()
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["summary"]
    assert {item["variant"] for item in summary} >= {"clean_combined", "all_core", "option_levels"}
