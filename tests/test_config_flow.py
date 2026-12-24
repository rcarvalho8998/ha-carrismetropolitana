"""Tests for config_flow.py: _validate_monitor_times and config flow steps."""
from __future__ import annotations

from datetime import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.carrismetropolitana.config_flow import (
    CarrisMetropolitanaConfigFlow,
    OptionsFlow,
    _validate_monitor_times,
)
from custom_components.carrismetropolitana.const import (
    CONF_LINE_IDS,
    CONF_MONITOR_TIME,
    CONF_MUNICIPALITY_IDS,
    CONF_STOP_IDS,
)


class TestValidateMonitorTimes:
    # --- accepted inputs ---

    def test_accepts_none(self):
        assert _validate_monitor_times(None) is True

    def test_accepts_single_hhmm(self):
        assert _validate_monitor_times("08:00") is True

    def test_accepts_comma_separated(self):
        assert _validate_monitor_times("08:00, 18:30") is True

    def test_accepts_hhmmss(self):
        assert _validate_monitor_times("08:00:30") is True

    def test_accepts_time_object(self):
        assert _validate_monitor_times(time(8, 0)) is True

    def test_accepts_list(self):
        assert _validate_monitor_times(["08:00", "18:30"]) is True

    def test_accepts_tuple(self):
        assert _validate_monitor_times(("08:00",)) is True

    def test_accepts_whitespace_around_items(self):
        assert _validate_monitor_times(" 08:00 , 18:30 ") is True

    def test_accepts_empty_string(self):
        assert _validate_monitor_times("") is True

    def test_accepts_midnight(self):
        assert _validate_monitor_times("00:00") is True

    def test_accepts_latest_time(self):
        assert _validate_monitor_times("23:59:59") is True

    # --- rejected inputs ---

    def test_rejects_abc(self):
        assert _validate_monitor_times("abc") is False

    def test_rejects_hour_25(self):
        assert _validate_monitor_times("25:00") is False

    def test_rejects_single_digit_no_colon(self):
        assert _validate_monitor_times("8") is False

    def test_rejects_minute_60(self):
        assert _validate_monitor_times("08:60") is False

    def test_rejects_trailing_garbage_semicolon(self):
        assert _validate_monitor_times("08:00; 18:00") is False

    def test_rejects_too_many_colons(self):
        assert _validate_monitor_times("08:00:00:00") is False

    def test_rejects_negative_hour(self):
        assert _validate_monitor_times("-1:00") is False

    def test_rejects_one_invalid_item_among_valid(self):
        assert _validate_monitor_times("08:00, abc, 18:30") is False

    def test_rejects_trailing_comma(self):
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
            CONF_MONITOR_TIME: "25:00",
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
            CONF_MONITOR_TIME: "08:00",
        })
        assert result["type"] == "create_entry"
        assert result["data"][CONF_MONITOR_TIME] == "08:00"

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
            CONF_MONITOR_TIME: "abc",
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
            CONF_MONITOR_TIME: "18:30",
        })
        assert result["type"] == "create_entry"
        assert result["data"][CONF_MONITOR_TIME] == "18:30"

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
