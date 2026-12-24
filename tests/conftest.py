"""Pytest configuration: stub homeassistant modules so the integration code
can be imported and tested without a full Home Assistant runtime."""
from __future__ import annotations

import sys
import types
from datetime import datetime
from unittest.mock import MagicMock


def _make_module(name: str) -> types.ModuleType:
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    return mod


# --- homeassistant core ---------------------------------------------------
ha = _make_module("homeassistant")
ha_core = _make_module("homeassistant.core")


class HomeAssistant:
    pass


def callback(func):
    return func


ha_core.HomeAssistant = HomeAssistant
ha_core.callback = callback
ha.core = ha_core

# --- homeassistant.helpers ------------------------------------------------
ha_helpers = _make_module("homeassistant.helpers")
ha.helpers = ha_helpers

ha_uc = _make_module("homeassistant.helpers.update_coordinator")


class UpdateFailed(Exception):
    pass


class DataUpdateCoordinator:
    def __init__(self, hass, logger, name=None, update_interval=None):
        self.hass = hass
        self.logger = logger
        self.name = name
        self.update_interval = update_interval
        self.data = None

    def __class_getitem__(cls, item):
        return cls


ha_uc.DataUpdateCoordinator = DataUpdateCoordinator
ha_uc.UpdateFailed = UpdateFailed

ha_aiohttp = _make_module("homeassistant.helpers.aiohttp_client")


def async_get_clientsession(hass):
    return MagicMock()


ha_aiohttp.async_get_clientsession = async_get_clientsession

ha_selector = _make_module("homeassistant.helpers.selector")


class TextSelectorType:
    TEXT = "text"


class TextSelectorConfig:
    def __init__(self, type=None, placeholder=None):
        self.type = type
        self.placeholder = placeholder


class TextSelector:
    def __init__(self, config):
        self.config = config


class TimeSelector:
    def __init__(self, config=None):
        self.config = config


_OBJECT_SELECTOR_CONFIG_KEYS = frozenset(
    {"fields", "multiple", "label_field", "description_field", "translation_key"}
)


class ObjectSelectorConfig:
    """Mimic HA's ObjectSelector config validation (unknown keys rejected)."""

    def __init__(self, **config):
        unknown = set(config) - _OBJECT_SELECTOR_CONFIG_KEYS
        if unknown:
            raise ValueError(
                f"not a valid option at {sorted(unknown)[0]!r}"
            )
        for key in _OBJECT_SELECTOR_CONFIG_KEYS:
            setattr(self, key, config.get(key))
        if getattr(self, "multiple") is None:
            self.multiple = False


class ObjectSelector:
    def __init__(self, config):
        self.config = config


ha_selector.TextSelector = TextSelector
ha_selector.TextSelectorConfig = TextSelectorConfig
ha_selector.TextSelectorType = TextSelectorType
ha_selector.TimeSelector = TimeSelector
ha_selector.ObjectSelector = ObjectSelector
ha_selector.ObjectSelectorConfig = ObjectSelectorConfig

ha_cv = _make_module("homeassistant.helpers.config_validation")


def multi_select(options):
    return options


ha_cv.multi_select = multi_select

# --- homeassistant.util ---------------------------------------------------
ha_util = _make_module("homeassistant.util")
ha.util = ha_util

ha_dt = _make_module("homeassistant.util.dt")


def _now():
    return datetime.now()


ha_dt.now = _now
ha_util.dt = ha_dt

# --- homeassistant.config_entries -----------------------------------------
ha_ce = _make_module("homeassistant.config_entries")


class ConfigFlow:
    def __init_subclass__(cls, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.domain = domain

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}


class OptionsFlow:
    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}


class ConfigEntry:
    def __init__(self, data=None, options=None):
        self.data = data or {}
        self.options = options or {}


ha_ce.ConfigFlow = ConfigFlow
ha_ce.OptionsFlow = OptionsFlow
ha_ce.ConfigEntry = ConfigEntry
ha.config_entries = ha_ce

# --- homeassistant.data_entry_flow ----------------------------------------
ha_def = _make_module("homeassistant.data_entry_flow")
ha_def.FlowResult = dict
ha.data_entry_flow = ha_def

# --- aiohttp --------------------------------------------------------------
aiohttp = _make_module("aiohttp")


class ClientTimeout:
    def __init__(self, total=None):
        self.total = total


class ClientSession:
    pass


aiohttp.ClientTimeout = ClientTimeout
aiohttp.ClientSession = ClientSession

# --- voluptuous -----------------------------------------------------------
vol = _make_module("voluptuous")


class _Marker:
    def __init__(self, key, default=None):
        self.key = key
        self.default = default

    def __hash__(self):
        return hash(self.key)

    def __eq__(self, other):
        return self.key == (other.key if isinstance(other, _Marker) else other)


class Required(_Marker):
    pass


class Optional(_Marker):
    pass


class Schema:
    def __init__(self, schema):
        self.schema = schema


vol.Schema = Schema
vol.Required = Required
vol.Optional = Optional
