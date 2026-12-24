"""Tests for config_flow.py: _validate_monitor_times and config flow steps."""
from __future__ import annotations

from datetime import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import homeassistant.helpers.selector as ha_selector

from custom_components.carrismetropolitana.config_flow import (
    MONITOR_TIME_SELECTOR,
    CarrisMetropolitanaConfigFlow,
    OptionsFlow,
    _validate_monitor_times,
)
from custom_components.carrismetropolitana.const import (
    CONF_LINE_IDS,
    CONF_MONITOR_TIME,
    CONF_MUNICIPALITY_IDS,
    CONF_STOP_IDS,
    CONF_WINDOW_END,
    CONF_WINDOW_START,
)


class TestValidateMonitorTimes:
    # --- accepted inputs: windows format [{start, end}, ...] ---

    def test_accepts_none(self):
        assert _validate_monitor_times(None) is True

    def test_accepts_empty_list(self):
        assert _validate_monitor_times([]) is True

    def test_accepts_empty_string(self):
        assert _validate_monitor_times("") is True

    def test_accepts_single_window_strings(self):
        assert _validate_monitor_times([{"start": "07:30", "end": "08:30"}]) is True

    def test_accepts_multiple_windows(self):
        assert _validate_monitor_times(
            [{"start": "07:30", "end": "08:30"}, {"start": "18:00", "end": "19:00"}]
        ) is True

    def test_accepts_window_with_time_objects(self):
        assert _validate_monitor_times(
            [{"start": time(7, 30), "end": time(8, 30)}]
        ) is True

    def test_accepts_overnight_window(self):
        assert _validate_monitor_times([{"start": "23:00", "end": "02:00"}]) is True

    def test_accepts_window_with_seconds(self):
        assert _validate_monitor_times([{"start": "07:30:00", "end": "08:30:30"}]) is True

    # --- accepted legacy point-time inputs (backward compatibility) ---

    def test_accepts_legacy_single_hhmm(self):
        assert _validate_monitor_times("08:00") is True

    def test_accepts_legacy_comma_separated(self):
        assert _validate_monitor_times("08:00, 18:30") is True

    def test_accepts_legacy_time_object(self):
        assert _validate_monitor_times(time(8, 0)) is True

    def test_accepts_legacy_list(self):
        assert _validate_monitor_times(["08:00", "18:30"]) is True

    # --- rejected inputs ---

    def test_rejects_window_with_invalid_hour(self):
        assert _validate_monitor_times([{"start": "25:00", "end": "08:30"}]) is False

    def test_rejects_window_with_invalid_minute(self):
        assert _validate_monitor_times([{"start": "07:30", "end": "08:60"}]) is False

    def test_rejects_window_missing_end(self):
        assert _validate_monitor_times([{"start": "07:30"}]) is False

    def test_rejects_window_with_equal_start_end(self):
        assert _validate_monitor_times([{"start": "08:00", "end": "08:00"}]) is False

    def test_rejects_window_with_garbage(self):
        assert _validate_monitor_times([{"start": "abc", "end": "08:30"}]) is False

    def test_rejects_one_invalid_window_among_valid(self):
        assert _validate_monitor_times(
            [{"start": "07:30", "end": "08:30"}, {"start": "25:00", "end": "19:00"}]
        ) is False

    def test_rejects_legacy_abc(self):
        assert _validate_monitor_times("abc") is False

    def test_rejects_legacy_hour_25(self):
        assert _validate_monitor_times("25:00") is False

    def test_rejects_legacy_trailing_comma(self):
        assert _validate_monitor_times("08:00,") is False


# ---------------------------------------------------------------------------
# Config flow steps
# ---------------------------------------------------------------------------

def _make_flow():
    flow = CarrisMetropolitanaConfigFlow()
    flow.hass = MagicMock()
    return flow


def _mock_api(municipalities=None, lines=None, stops=None):
    api = MagicMock()
    api.get_municipalities_v1 = AsyncMock(return_value=municipalities or [])
    api.get_lines = AsyncMock(return_value=lines or [])
    api.get_stops = AsyncMock(return_value=stops or [])
    return api


MOCK_MUNICIPALITIES = [
    {"id": "11", "name": "Lisboa"},
    {"id": "12", "name": "Porto"},
]

MOCK_LINES = [
    {"id": "L1", "short_name": "101", "long_name": "Route 101", "municipality_ids": ["11"]},
    {"id": "L2", "short_name": "202", "long_name": "Route 202", "municipality_ids": ["12"]},
]

MOCK_STOPS = [
    {"id": "S1", "name": "Stop 1", "municipality_id": "11", "lat": 38.7, "lon": -9.1},
    {"id": "S2", "name": "Stop 2", "municipality_id": "12", "lat": 41.1, "lon": -8.6},
]


class TestConfigFlowSteps:
    @pytest.mark.asyncio
    async def test_step_user_shows_form_when_no_municipalities(self):
        flow = _make_flow()
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            mock_api_cls.return_value = _mock_api(municipalities=MOCK_MUNICIPALITIES)
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await flow.async_step_user()

        assert result["type"] == "form"
        assert result["step_id"] == "user"
        assert flow._municipalities == {"11": "Lisboa", "12": "Porto"}

    @pytest.mark.asyncio
    async def test_step_user_cannot_connect_on_api_error(self):
        flow = _make_flow()
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            api = _mock_api()
            api.get_municipalities_v1 = AsyncMock(side_effect=Exception("API down"))
            mock_api_cls.return_value = api
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await flow.async_step_user()

        assert result["type"] == "form"
        assert result["errors"]["base"] == "cannot_connect"

    @pytest.mark.asyncio
    async def test_step_user_no_municipalities_selected(self):
        flow = _make_flow()
        flow._municipalities = {"11": "Lisboa"}
        result = await flow.async_step_user(user_input={CONF_MUNICIPALITY_IDS: []})
        assert result["type"] == "form"
        assert result["errors"]["base"] == "no_municipalities_selected"

    @pytest.mark.asyncio
    async def test_step_user_proceeds_to_lines(self):
        flow = _make_flow()
        flow._municipalities = {"11": "Lisboa"}
        flow._lines = {"L1": "101 — Route 101"}
        result = await flow.async_step_user(user_input={CONF_MUNICIPALITY_IDS: ["11"]})
        assert flow._selected_municipalities == ["11"]

    @pytest.mark.asyncio
    async def test_step_lines_shows_form(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            mock_api_cls.return_value = _mock_api(lines=MOCK_LINES)
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await flow.async_step_lines()

        assert result["type"] == "form"
        assert result["step_id"] == "lines"
        assert "L1" in flow._lines

    @pytest.mark.asyncio
    async def test_step_lines_no_lines_found(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            mock_api_cls.return_value = _mock_api(lines=[])
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await flow.async_step_lines()

        assert result["errors"]["base"] == "no_lines_found"

    @pytest.mark.asyncio
    async def test_step_lines_proceeds_to_stops(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        flow._lines = {"L1": "101 — Route 101"}
        flow._stops = {"S1": "Stop 1 (S1)"}
        result = await flow.async_step_lines(user_input={CONF_LINE_IDS: ["L1"]})
        assert flow._selected_lines == ["L1"]

    @pytest.mark.asyncio
    async def test_step_stops_shows_form(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            mock_api_cls.return_value = _mock_api(stops=MOCK_STOPS)
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await flow.async_step_stops()

        assert result["type"] == "form"
        assert result["step_id"] == "stops"
        assert "S1" in flow._stops

    @pytest.mark.asyncio
    async def test_step_stops_invalid_monitor_time(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        flow._stops = {"S1": "Stop 1 (S1)"}
        result = await flow.async_step_stops(user_input={
            CONF_STOP_IDS: ["S1"],
            CONF_MONITOR_TIME: [{"start": "25:00", "end": "08:30"}],
        })
        assert result["type"] == "form"
        assert result["errors"]["base"] == "invalid_monitor_time"

    @pytest.mark.asyncio
    async def test_step_stops_creates_entry(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        flow._selected_lines = ["L1"]
        flow._municipalities = {"11": "Lisboa"}
        flow._stops = {"S1": "Stop 1 (S1)"}
        flow._stop_coords = {"S1": {"lat": 38.7, "lon": -9.1}}
        result = await flow.async_step_stops(user_input={
            CONF_STOP_IDS: ["S1"],
            CONF_MONITOR_TIME: [
                {"start": time(7, 30), "end": time(8, 30)},
                {"start": "18:00", "end": "19:00"},
            ],
        })
        assert result["type"] == "create_entry"
        assert result["data"][CONF_MONITOR_TIME] == [
            {"start": "07:30", "end": "08:30"},
            {"start": "18:00", "end": "19:00"},
        ]

    @pytest.mark.asyncio
    async def test_step_stops_creates_entry_empty_windows(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        flow._selected_lines = ["L1"]
        flow._municipalities = {"11": "Lisboa"}
        flow._stops = {"S1": "Stop 1 (S1)"}
        flow._stop_coords = {}
        result = await flow.async_step_stops(user_input={
            CONF_STOP_IDS: ["S1"],
            CONF_MONITOR_TIME: [],
        })
        assert result["type"] == "create_entry"
        assert result["data"][CONF_MONITOR_TIME] == []

    @pytest.mark.asyncio
    async def test_step_stops_no_stops_available(self):
        flow = _make_flow()
        flow._selected_municipalities = ["11"]
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            mock_api_cls.return_value = _mock_api(stops=[])
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await flow.async_step_stops()

        assert result["type"] == "form"
        assert "warning" in result.get("description_placeholders", {})


# ---------------------------------------------------------------------------
# Options flow
# ---------------------------------------------------------------------------

class TestOptionsFlow:
    def _make_options_flow(self):
        of = OptionsFlow()
        of.hass = MagicMock()
        of.config_entry = MagicMock()
        of.config_entry.data = {
            CONF_MUNICIPALITY_IDS: ["11"],
            CONF_LINE_IDS: ["L1"],
            CONF_STOP_IDS: ["S1"],
            CONF_MONITOR_TIME: "08:00",
        }
        of.config_entry.options = {}
        return of

    @pytest.mark.asyncio
    async def test_options_init_shows_form(self):
        of = self._make_options_flow()
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            mock_api_cls.return_value = _mock_api(lines=MOCK_LINES, stops=MOCK_STOPS)
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await of.async_step_init()

        assert result["type"] == "form"
        assert result["step_id"] == "init"

    @pytest.mark.asyncio
    async def test_options_init_invalid_monitor_time(self):
        of = self._make_options_flow()
        of._lines = {"L1": "101"}
        of._stops = {"S1": "Stop 1"}
        result = await of.async_step_init(user_input={
            CONF_LINE_IDS: ["L1"],
            CONF_STOP_IDS: ["S1"],
            CONF_MONITOR_TIME: [{"start": "abc", "end": "08:30"}],
        })
        assert result["type"] == "form"
        assert result["errors"]["base"] == "invalid_monitor_time"

    @pytest.mark.asyncio
    async def test_options_init_creates_entry(self):
        of = self._make_options_flow()
        of._lines = {"L1": "101"}
        of._stops = {"S1": "Stop 1"}
        result = await of.async_step_init(user_input={
            CONF_LINE_IDS: ["L2"],
            CONF_STOP_IDS: ["S2"],
            CONF_MONITOR_TIME: [
                {"start": time(18, 0), "end": time(19, 0)},
            ],
        })
        assert result["type"] == "create_entry"
        assert result["data"][CONF_MONITOR_TIME] == [{"start": "18:00", "end": "19:00"}]

    @pytest.mark.asyncio
    async def test_options_init_migrates_legacy_point_time(self):
        of = self._make_options_flow()
        of._lines = {"L1": "101"}
        of._stops = {"S1": "Stop 1"}
        result = await of.async_step_init(user_input={
            CONF_LINE_IDS: ["L1"],
            CONF_STOP_IDS: ["S1"],
            CONF_MONITOR_TIME: "08:00",
        })
        assert result["type"] == "create_entry"
        # 08:00 point target -> window [07:15, 08:15]
        assert result["data"][CONF_MONITOR_TIME] == [
            {"start": "07:15", "end": "08:15"}
        ]

    @pytest.mark.asyncio
    async def test_options_init_api_error(self):
        of = self._make_options_flow()
        with patch(
            "custom_components.carrismetropolitana.config_flow.CarrisMetropolitanaAPI"
        ) as mock_api_cls:
            api = _mock_api()
            api.get_lines = AsyncMock(side_effect=Exception("API down"))
            mock_api_cls.return_value = api
            with patch(
                "custom_components.carrismetropolitana.config_flow.async_get_clientsession"
            ):
                result = await of.async_step_init()

        assert result["type"] == "form"
        assert result["errors"]["base"] == "cannot_connect"


# ---------------------------------------------------------------------------
# MONITOR_TIME_SELECTOR regression (HA 2025.8+ removed 'schema' in favour of 'fields')
# ---------------------------------------------------------------------------


class TestMonitorTimeSelector:
    def test_selector_uses_fields_format(self):
        config = MONITOR_TIME_SELECTOR.config
        assert config.multiple is True
        fields = config.fields
        assert set(fields) == {CONF_WINDOW_START, CONF_WINDOW_END}
        for field in fields.values():
            assert field["required"] is True
            assert isinstance(field["selector"], ha_selector.TimeSelector)

    def test_selector_config_rejects_legacy_schema_option(self):
        with pytest.raises(ValueError, match="not a valid option"):
            ha_selector.ObjectSelector(
                ha_selector.ObjectSelectorConfig(
                    multiple=True,
                    schema={
                        CONF_WINDOW_START: ha_selector.TimeSelector(),
                        CONF_WINDOW_END: ha_selector.TimeSelector(),
                    },
                )
            )
