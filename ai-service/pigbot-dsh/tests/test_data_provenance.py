# -*- coding: utf-8 -*-
"""
PigBot DSH - read tools must not invent data
============================================

The demo build answered every failed lookup with plausible constants:

* `pig_tools` returned a healthy profile (38.6°C, score 90) for any ear tag,
  including typos and animals the backend could not find.
* `env_tools` advertised "real-time IoT sensor metrics" while returning
  hard-coded presets — there was no sensor integration at all.
* `workflow_tools` anchored its Gompertz projection on a constant 38.2 kg, so a
  real pig's forecast was correct maths over an invented starting weight.

All three now refuse in live mode and label themselves in demo mode. See
`tools/data_source.py`.
"""

import pytest

from tools.data_source import (
    SOURCE_DEMO,
    DataUnavailableError,
    demo_data_allowed,
    get_data_mode,
)
from tools.definitions.env_tools import handle_query_today_environment
from tools.definitions.pig_tools import handle_get_single_pig_snapshot
from tools.definitions.workflow_tools import handle_predict_pig_growth


class TestLiveModeRefusesToInvent:
    """No livestock backend is reachable from the test environment."""

    async def test_pig_snapshot_refuses_without_backend(self, live_data_mode):
        with pytest.raises(DataUnavailableError) as exc:
            await handle_get_single_pig_snapshot({"pig_id": "PIG001"})

        message = str(exc.value)
        assert "PIG001" in message
        # The operator must be told what is missing, not handed a number.
        assert "38.6" not in message and "score" not in message

    async def test_environment_refuses_without_sensors(self, live_data_mode):
        with pytest.raises(DataUnavailableError) as exc:
            await handle_query_today_environment({"area": "01栋保育舍"})

        assert "sensor" in str(exc.value).lower()

    async def test_growth_prediction_refuses_without_baseline(self, live_data_mode):
        """
        A projection anchored on a guessed weight is indistinguishable from a real
        one, so the whole forecast must fail rather than degrade silently.
        """
        with pytest.raises(DataUnavailableError):
            await handle_predict_pig_growth({"pig_id": "PIG001", "target_day_age": 300})

    @pytest.mark.parametrize("unknown_id", ["PIG404", "NOT_A_PIG", "PIG001X"])
    async def test_unknown_ear_tag_is_not_a_healthy_pig(self, live_data_mode, unknown_id):
        """A typo'd ear tag used to return a generic healthy animal."""
        with pytest.raises(DataUnavailableError):
            await handle_get_single_pig_snapshot({"pig_id": unknown_id})


class TestDemoModeIsLabelled:
    """Demo mode stays available for presentations, but never in disguise."""

    async def test_pig_snapshot_marks_demo_data(self):
        out = await handle_get_single_pig_snapshot({"pig_id": "PIG001"})
        assert out["data_source"] == SOURCE_DEMO

    async def test_environment_marks_demo_data(self):
        out = await handle_query_today_environment({"area": "01栋保育舍"})
        assert out["data_source"] == SOURCE_DEMO

    async def test_demo_mode_is_the_suite_default(self):
        """Guards the conftest default these tests depend on."""
        assert demo_data_allowed() is True


class TestModeConfiguration:
    def test_demo_forbidden_in_production(self, monkeypatch):
        monkeypatch.setenv("PIGBOT_DATA_MODE", "demo")
        monkeypatch.setenv("PIGBOT_ENV", "production")
        with pytest.raises(ValueError, match="forbidden"):
            get_data_mode()

    def test_live_is_the_default_when_unset(self, monkeypatch):
        """
        Production behaviour must not depend on remembering to set a variable:
        omitting the flag gives the safe mode, not the demo one.
        """
        monkeypatch.delenv("PIGBOT_DATA_MODE", raising=False)
        monkeypatch.setenv("PIGBOT_ENV", "development")
        assert get_data_mode() == "live"
        assert demo_data_allowed() is False

    def test_unknown_mode_rejected(self, monkeypatch):
        monkeypatch.setenv("PIGBOT_DATA_MODE", "mostly_real")
        with pytest.raises(ValueError):
            get_data_mode()


class TestGrowthBaselineComesFromRecord:
    async def test_projection_uses_record_weight_not_a_constant(self):
        """
        PIG002's record carries 25.5 kg and PIG007's 42.0 kg. The forecast must
        differ accordingly; previously both were anchored on the same constant
        unless the id happened to be one of three hardcoded special cases.
        """
        p2 = await handle_predict_pig_growth({"pig_id": "PIG002", "target_day_age": 300})
        p7 = await handle_predict_pig_growth({"pig_id": "PIG007", "target_day_age": 300})

        w2 = p2["baseline_curve"][-1]["weight_kg"]
        w7 = p7["baseline_curve"][-1]["weight_kg"]
        assert w2 != w7, "a heavier animal must not project the same final weight"
        assert w7 > w2
