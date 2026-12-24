"""Tests for the windowed polling logic in coordinator.py."""
from __future__ import annotations

from datetime import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.carrismetropolitana.const import (
    WINDOW_AFTER_MINUTES,
    WINDOW_BEFORE_MINUTES,
)
from custom_components.carrismetropolitana.coordinator import CarrisCoordinator


def _make_coordinator(monitor_time=None, stop_ids=None, line_ids=None):
    """Build a CarrisCoordinator with a mocked API and no real Hass."""
    api = MagicMock()
    api.get_arrivals_by_stop = AsyncMock(return_value=[])
    api.get_vehicles = AsyncMock(return_value=[])
    api.get_alerts = AsyncMock(return_value=[])
    return CarrisCoordinator(
        hass=MagicMock(),
        api=api,
        municipality_ids=["11"],
        line_ids=line_ids or [],
        stop_ids=stop_ids or [],
        monitor_time=monitor_time,
    )


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


# ---------------------------------------------------------------------------
# _parse_monitor_times
# ---------------------------------------------------------------------------

class TestParseMonitorTimes:
    def test_none_returns_empty_list(self):
        assert CarrisCoordinator._parse_monitor_times(None) == []

    def test_single_time_object(self):
        t = time(8, 0)
        assert CarrisCoordinator._parse_monitor_times(t) == [t]

    def test_hhmm_string(self):
        result = CarrisCoordinator._parse_monitor_times("08:00")
        assert result == [time(8, 0)]

    def test_hhmmss_string_preserves_seconds(self):
        result = CarrisCoordinator._parse_monitor_times("08:00:30")
        assert result == [time(8, 0, 30)]

    def test_comma_separated_string(self):
        result = CarrisCoordinator._parse_monitor_times("08:00, 18:30")
        assert result == [time(8, 0), time(18, 30)]

    def test_whitespace_tolerated(self):
        result = CarrisCoordinator._parse_monitor_times(" 08:00 , 18:30 ")
        assert result == [time(8, 0), time(18, 30)]

    def test_list_of_time_objects(self):
        result = CarrisCoordinator._parse_monitor_times([time(8, 0), time(18, 30)])
        assert result == [time(8, 0), time(18, 30)]

    def test_mixed_list(self):
        result = CarrisCoordinator._parse_monitor_times([time(8, 0), "18:30"])
        assert result == [time(8, 0), time(18, 30)]

    def test_invalid_items_skipped_valid_kept(self):
        result = CarrisCoordinator._parse_monitor_times("abc, 08:00, 25:00, 18:30")
        assert result == [time(8, 0), time(18, 30)]

    def test_invalid_hour_25_skipped(self):
        result = CarrisCoordinator._parse_monitor_times("25:00")
        assert result == []

    def test_invalid_minute_70_skipped(self):
        result = CarrisCoordinator._parse_monitor_times("08:70")
        assert result == []

    def test_empty_string_returns_empty(self):
        assert CarrisCoordinator._parse_monitor_times("") == []

    def test_just_comma_returns_empty(self):
        assert CarrisCoordinator._parse_monitor_times(",") == []


# ---------------------------------------------------------------------------
# _parse_monitor_windows
# ---------------------------------------------------------------------------

class TestParseMonitorWindows:
    def test_windows_strings(self):
        result = CarrisCoordinator._parse_monitor_windows(
            [{"start": "07:30", "end": "08:30"}, {"start": "18:00", "end": "19:00"}]
        )
        assert result == [(450, 510), (1080, 1140)]

    def test_windows_time_objects(self):
        result = CarrisCoordinator._parse_monitor_windows(
            [{"start": time(7, 30), "end": time(8, 30)}]
        )
        assert result == [(450, 510)]

    def test_overnight_window(self):
        result = CarrisCoordinator._parse_monitor_windows(
            [{"start": "23:00", "end": "02:00"}]
        )
        assert result == [(1380, 120)]

    def test_invalid_window_skipped(self):
        result = CarrisCoordinator._parse_monitor_windows(
            [{"start": "25:00", "end": "08:30"}, {"start": "07:30", "end": "08:30"}]
        )
        assert result == [(450, 510)]

    def test_equal_start_end_skipped(self):
        assert CarrisCoordinator._parse_monitor_windows(
            [{"start": "08:00", "end": "08:00"}]
        ) == []

    def test_non_windows_input_returns_empty(self):
        assert CarrisCoordinator._parse_monitor_windows("08:00") == []
        assert CarrisCoordinator._parse_monitor_windows(None) == []


# ---------------------------------------------------------------------------
# _in_monitoring_window
# ---------------------------------------------------------------------------

class TestInMonitoringWindow:
    def test_no_times_configured_always_true(self):
        coord = _make_coordinator(monitor_time=None)
        for mins in (0, _minutes("07:14"), _minutes("08:00"), _minutes("23:00"), 1439):
            assert coord._in_monitoring_window(mins) is True

    def test_single_time_boundaries(self):
        coord = _make_coordinator(monitor_time="08:00")
        assert coord._in_monitoring_window(_minutes("07:15")) is True
        assert coord._in_monitoring_window(_minutes("08:15")) is True
        assert coord._in_monitoring_window(_minutes("07:14")) is False
        assert coord._in_monitoring_window(_minutes("08:16")) is False
        assert coord._in_monitoring_window(_minutes("23:00")) is False

    def test_multiple_times_gap(self):
        coord = _make_coordinator(monitor_time="08:00, 18:30")
        assert coord._in_monitoring_window(_minutes("08:00")) is True
        assert coord._in_monitoring_window(_minutes("18:30")) is True
        assert coord._in_monitoring_window(_minutes("12:00")) is False

    def test_midnight_crossing(self):
        coord = _make_coordinator(monitor_time="00:10")
        assert coord._in_monitoring_window(_minutes("23:25")) is True
        assert coord._in_monitoring_window(_minutes("00:25")) is True
        assert coord._in_monitoring_window(_minutes("23:24")) is False
        assert coord._in_monitoring_window(_minutes("00:26")) is False

    def test_multiple_times_including_midnight(self):
        coord = _make_coordinator(monitor_time="00:10, 08:00")
        assert coord._in_monitoring_window(_minutes("23:30")) is True
        assert coord._in_monitoring_window(_minutes("00:10")) is True
        assert coord._in_monitoring_window(_minutes("08:00")) is True
        assert coord._in_monitoring_window(_minutes("12:00")) is False

    def test_windows_format_boundaries(self):
        coord = _make_coordinator(monitor_time=[
            {"start": "07:30", "end": "08:30"},
            {"start": "18:00", "end": "19:00"},
        ])
        assert coord._in_monitoring_window(_minutes("07:29")) is False
        assert coord._in_monitoring_window(_minutes("07:30")) is True
        assert coord._in_monitoring_window(_minutes("08:00")) is True
        assert coord._in_monitoring_window(_minutes("08:30")) is True
        assert coord._in_monitoring_window(_minutes("08:31")) is False
        assert coord._in_monitoring_window(_minutes("12:00")) is False
        assert coord._in_monitoring_window(_minutes("18:00")) is True
        assert coord._in_monitoring_window(_minutes("19:00")) is True
        assert coord._in_monitoring_window(_minutes("19:01")) is False

    def test_windows_format_overnight(self):
        coord = _make_coordinator(monitor_time=[{"start": "23:00", "end": "02:00"}])
        assert coord._in_monitoring_window(_minutes("22:59")) is False
        assert coord._in_monitoring_window(_minutes("23:00")) is True
        assert coord._in_monitoring_window(_minutes("23:59")) is True
        assert coord._in_monitoring_window(_minutes("00:00")) is True
        assert coord._in_monitoring_window(_minutes("02:00")) is True
        assert coord._in_monitoring_window(_minutes("02:01")) is False
        assert coord._in_monitoring_window(_minutes("12:00")) is False

    def test_empty_windows_list_always_true(self):
        coord = _make_coordinator(monitor_time=[])
        for mins in (0, _minutes("03:00"), _minutes("12:00"), 1439):
            assert coord._in_monitoring_window(mins) is True

    def test_windows_take_precedence_over_legacy_times(self):
        coord = _make_coordinator(monitor_time=[{"start": "10:00", "end": "11:00"}])
        assert coord.monitor_times == []
        assert coord._in_monitoring_window(_minutes("10:30")) is True
        assert coord._in_monitoring_window(_minutes("08:00")) is False


# ---------------------------------------------------------------------------
# _async_update_data window gate
# ---------------------------------------------------------------------------

class TestAsyncUpdateDataGate:
    @pytest.mark.asyncio
    async def test_outside_window_skips_api_calls(self):
        coord = _make_coordinator(monitor_time="08:00", stop_ids=["123"], line_ids=["456"])
        coord.data = {"cached": True}

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=12, minute=0)
            result = await coord._async_update_data()

        assert result == {"cached": True}
        coord.api.get_arrivals_by_stop.assert_not_called()
        coord.api.get_vehicles.assert_not_called()
        coord.api.get_alerts.assert_not_called()

    @pytest.mark.asyncio
    async def test_outside_window_first_run_returns_empty_dict(self):
        coord = _make_coordinator(monitor_time="08:00", stop_ids=["123"])
        coord.data = None

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=12, minute=0)
            result = await coord._async_update_data()

        assert result == {}
        coord.api.get_arrivals_by_stop.assert_not_called()

    @pytest.mark.asyncio
    async def test_inside_window_calls_api(self):
        coord = _make_coordinator(monitor_time="08:00", stop_ids=["123"], line_ids=["456"])
        coord.api.get_arrivals_by_stop = AsyncMock(return_value=[{"line_id": "456"}])
        coord.api.get_vehicles = AsyncMock(return_value=[{"line_id": "456", "stop_id": "123"}])
        coord.api.get_alerts = AsyncMock(return_value=[{"id": "alert1"}])

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=8, minute=0)
            result = await coord._async_update_data()

        coord.api.get_arrivals_by_stop.assert_called_once_with("123")
        coord.api.get_vehicles.assert_called_once()
        coord.api.get_alerts.assert_called_once()
        assert "arrivals" in result
        assert "vehicles" in result
        assert "alerts" in result

    @pytest.mark.asyncio
    async def test_windows_outside_skips_api_calls(self):
        coord = _make_coordinator(
            monitor_time=[{"start": "07:30", "end": "08:30"}], stop_ids=["123"]
        )
        coord.data = {"cached": True}

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=12, minute=0)
            result = await coord._async_update_data()

        assert result == {"cached": True}
        coord.api.get_arrivals_by_stop.assert_not_called()

    @pytest.mark.asyncio
    async def test_windows_inside_calls_api(self):
        coord = _make_coordinator(
            monitor_time=[{"start": "07:30", "end": "08:30"}], stop_ids=["123"]
        )
        coord.api.get_arrivals_by_stop = AsyncMock(return_value=[])

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=8, minute=0)
            await coord._async_update_data()

        coord.api.get_arrivals_by_stop.assert_called_once_with("123")

    @pytest.mark.asyncio
    async def test_no_monitor_times_always_fetches(self):
        coord = _make_coordinator(monitor_time=None, stop_ids=["123"])
        coord.api.get_arrivals_by_stop = AsyncMock(return_value=[])

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=3, minute=0)
            await coord._async_update_data()

        coord.api.get_arrivals_by_stop.assert_called_once_with("123")

    @pytest.mark.asyncio
    async def test_arrivals_exception_handled(self):
        coord = _make_coordinator(monitor_time=None, stop_ids=["123"])
        coord.api.get_arrivals_by_stop = AsyncMock(side_effect=Exception("API down"))

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=8, minute=0)
            result = await coord._async_update_data()

        # Per-stop exceptions are caught in _fetch_all_arrivals, returning empty list per stop
        assert result["arrivals"] == {"123": []}

    @pytest.mark.asyncio
    async def test_vehicles_exception_handled(self):
        coord = _make_coordinator(monitor_time=None, line_ids=["456"])
        coord.api.get_vehicles = AsyncMock(side_effect=Exception("API down"))

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=8, minute=0)
            result = await coord._async_update_data()

        assert result["vehicles"] == {}

    @pytest.mark.asyncio
    async def test_alerts_exception_handled(self):
        coord = _make_coordinator(monitor_time=None)
        coord.api.get_alerts = AsyncMock(side_effect=Exception("API down"))

        with patch(
            "custom_components.carrismetropolitana.coordinator.dt_util.now"
        ) as mock_now:
            mock_now.return_value = MagicMock(hour=8, minute=0)
            result = await coord._async_update_data()

        assert result["alerts"] == []


# ---------------------------------------------------------------------------
# _fetch_all_arrivals
# ---------------------------------------------------------------------------

class TestFetchAllArrivals:
    @pytest.mark.asyncio
    async def test_no_stop_ids_returns_empty(self):
        coord = _make_coordinator(stop_ids=[])
        result = await coord._fetch_all_arrivals()
        assert result == {}

    @pytest.mark.asyncio
    async def test_fetches_for_all_stops(self):
        coord = _make_coordinator(stop_ids=["s1", "s2"])
        coord.api.get_arrivals_by_stop = AsyncMock(return_value=[{"line_id": "L1"}])
        result = await coord._fetch_all_arrivals()
        assert result == {"s1": [{"line_id": "L1"}], "s2": [{"line_id": "L1"}]}

    @pytest.mark.asyncio
    async def test_non_list_response_becomes_empty(self):
        coord = _make_coordinator(stop_ids=["s1"])
        coord.api.get_arrivals_by_stop = AsyncMock(return_value={"not": "a list"})
        result = await coord._fetch_all_arrivals()
        assert result == {"s1": []}

    @pytest.mark.asyncio
    async def test_exception_for_one_stop_does_not_fail_others(self):
        coord = _make_coordinator(stop_ids=["s1", "s2"])
        call_count = 0

        async def mock_get(stop_id):
            nonlocal call_count
            call_count += 1
            if stop_id == "s1":
                raise Exception("fail")
            return [{"line_id": "L1"}]

        coord.api.get_arrivals_by_stop = mock_get
        result = await coord._fetch_all_arrivals()
        assert result == {"s1": [], "s2": [{"line_id": "L1"}]}


# ---------------------------------------------------------------------------
# _fetch_vehicles
# ---------------------------------------------------------------------------

class TestFetchVehicles:
    @pytest.mark.asyncio
    async def test_no_line_ids_returns_empty(self):
        coord = _make_coordinator(line_ids=[])
        result = await coord._fetch_vehicles()
        assert result == {}

    @pytest.mark.asyncio
    async def test_filters_by_configured_lines(self):
        coord = _make_coordinator(line_ids=["L1", "L2"])
        coord.api.get_vehicles = AsyncMock(return_value=[
            {"line_id": "L1", "id": "v1"},
            {"line_id": "L3", "id": "v2"},
            {"line_id": "L2", "id": "v3"},
            {"not_dict": True},
        ])
        result = await coord._fetch_vehicles()
        assert result == {
            "L1": [{"line_id": "L1", "id": "v1"}],
            "L2": [{"line_id": "L2", "id": "v3"}],
        }

    @pytest.mark.asyncio
    async def test_exception_returns_empty(self):
        coord = _make_coordinator(line_ids=["L1"])
        coord.api.get_vehicles = AsyncMock(side_effect=Exception("API down"))
        result = await coord._fetch_vehicles()
        assert result == {}


# ---------------------------------------------------------------------------
# _fetch_alerts
# ---------------------------------------------------------------------------

class TestFetchAlerts:
    @pytest.mark.asyncio
    async def test_returns_list(self):
        coord = _make_coordinator()
        coord.api.get_alerts = AsyncMock(return_value=[{"id": "a1"}])
        result = await coord._fetch_alerts()
        assert result == [{"id": "a1"}]

    @pytest.mark.asyncio
    async def test_non_list_response_becomes_empty(self):
        coord = _make_coordinator()
        coord.api.get_alerts = AsyncMock(return_value={"not": "a list"})
        result = await coord._fetch_alerts()
        assert result == []

    @pytest.mark.asyncio
    async def test_exception_returns_empty(self):
        coord = _make_coordinator()
        coord.api.get_alerts = AsyncMock(side_effect=Exception("API down"))
        result = await coord._fetch_alerts()
        assert result == []


# ---------------------------------------------------------------------------
# Cached data getters
# ---------------------------------------------------------------------------

class TestCachedDataGetters:
    @pytest.mark.asyncio
    async def test_get_arrivals_for_stop_no_data(self):
        coord = _make_coordinator()
        coord.data = None
        assert await coord.get_arrivals_for_stop("s1") == []

    @pytest.mark.asyncio
    async def test_get_arrivals_for_stop(self):
        coord = _make_coordinator()
        coord.data = {"arrivals": {"s1": [{"line_id": "L1"}]}}
        assert await coord.get_arrivals_for_stop("s1") == [{"line_id": "L1"}]
        assert await coord.get_arrivals_for_stop("s2") == []

    @pytest.mark.asyncio
    async def test_get_vehicles_for_line_no_data(self):
        coord = _make_coordinator()
        coord.data = None
        assert await coord.get_vehicles_for_line("L1") == []

    @pytest.mark.asyncio
    async def test_get_vehicles_for_line(self):
        coord = _make_coordinator()
        coord.data = {"vehicles": {"L1": [{"id": "v1"}]}}
        assert await coord.get_vehicles_for_line("L1") == [{"id": "v1"}]
        assert await coord.get_vehicles_for_line("L2") == []

    @pytest.mark.asyncio
    async def test_get_alerts_no_data(self):
        coord = _make_coordinator()
        coord.data = None
        assert await coord.get_alerts() == []

    @pytest.mark.asyncio
    async def test_get_alerts(self):
        coord = _make_coordinator()
        coord.data = {"alerts": [{"id": "a1"}]}
        assert await coord.get_alerts() == [{"id": "a1"}]

    @pytest.mark.asyncio
    async def test_is_stop_served_no_data(self):
        coord = _make_coordinator()
        coord.data = None
        assert await coord.is_stop_served("s1", "L1") is False

    @pytest.mark.asyncio
    async def test_is_stop_served_via_arrivals(self):
        coord = _make_coordinator()
        coord.data = {"arrivals": {"s1": [{"line_id": "L1"}]}, "vehicles": {}}
        assert await coord.is_stop_served("s1", "L1") is True
        assert await coord.is_stop_served("s1", "L2") is False

    @pytest.mark.asyncio
    async def test_is_stop_served_via_vehicles(self):
        coord = _make_coordinator()
        coord.data = {"arrivals": {}, "vehicles": {"L1": [{"stop_id": "s1"}]}}
        assert await coord.is_stop_served("s1", "L1") is True
        assert await coord.is_stop_served("s2", "L1") is False
