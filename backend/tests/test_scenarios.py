import pytest

from conftest import play
from kvoice.core.config import _y

SCENARIOS = _y("fixtures/scenarios.yaml")["scenarios"]


@pytest.mark.parametrize("name", SCENARIOS)
def test_scenario_reaches_expected_end(name):
    _, out = play(name)
    exp = SCENARIOS[name]["expect"]
    assert out["outcome"] == exp["outcome"], out["reply"]
    if "screen" in exp:
        assert out["screen"] == exp["screen"]
    if "verified" in exp:
        assert out["data"].get("verified", False) == exp["verified"]
