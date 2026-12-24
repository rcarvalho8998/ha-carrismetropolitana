# Unit tests — task spec

Goal: add a pytest suite covering **at least 90% of the new polling logic** added in
`vibe/windowed-polling-8e8bba` (PR #1). Do NOT modify the feature code in this PR
unless a test exposes a bug; if it does, fix minimally and note it.

## Scope (files under test)

- `custom_components/carrismetropolitana/coordinator.py`
  - `_parse_monitor_times()` — all input shapes
  - `_in_monitoring_window()` — window math
  - `_async_update_data()` — window gate: outside window => no API calls, returns cached data;
    inside window => API called
- `custom_components/carrismetropolitana/config_flow.py`
  - `_validate_monitor_times()` — valid/invalid inputs

## Required test cases

### `_parse_monitor_times`
- `None` -> `[]`
- single `datetime.time` -> `[time]`
- `"HH:MM"` string -> `[time(h, m)]`
- `"HH:MM:SS"` string -> seconds preserved
- `"08:00, 18:30"` -> two entries; whitespace tolerated (`" 08:00 , 18:30 "`)
- list of time objects and mixed list
- invalid items (`"abc"`, `"25:00"`, `"08:70"`) are skipped with a warning, valid ones kept
- empty string / `","` -> `[]`

### `_in_monitoring_window` (constants: 45 min before, 15 min after, 30 s poll)
- no times configured -> always True (backward compatible)
- single time 08:00 -> True at 07:15 and 08:15 (boundaries), False at 07:14 / 08:16 / 23:00
- multiple times `08:00, 18:30` -> True in either window, False at 12:00 (gap)
- midnight crossing: `00:10` -> True at 23:25 and 00:25, False at 23:24 / 00:26
- multiple times incl. midnight: `00:10, 08:00`

### `_async_update_data` gate (mock the API client)
- outside every window: `api.get_arrivals_by_stop` / `get_vehicles` / `get_alerts` are NOT
  called; returns previous `coordinator.data` (or `{}` on first run)
- inside a window: API methods are called

### `_validate_monitor_times`
- accepts `"08:00"`, `"08:00, 18:30"`, `"08:00:30"`, time object, list, None
- rejects `"abc"`, `"25:00"`, `"8"`, `"08:60"`, `"08:00,"` trailing garbage like `"08:00; 18:00"`

## Setup

- Add `tests/` with `conftest.py`; use plain `pytest` + `pytest-asyncio` and mock
  `CarrisMetropolitanaAPI` (no real HTTP). `pytest-homeassistant-custom-component` is
  optional; if used, add it to `requirements_test.txt`.
- Add a GitHub Actions workflow running `pytest` with coverage
  (`pytest --cov=custom_components/carrismetropolitana --cov-report=term-missing`)
  and **fail the job if coverage of `coordinator.py` and `config_flow.py` < 90%**.
- Document how to run tests in the PR description.

## Definition of done

- `pytest` passes locally and in CI
- coverage gate >= 90% on the scoped files
- no changes to feature behavior (PR #1 logic untouched unless bug fix)
