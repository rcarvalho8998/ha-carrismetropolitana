"""Shared time-parsing helpers for monitor windows."""
from __future__ import annotations

from datetime import time
from typing import Any


def parse_time(value: Any) -> time | None:
    """Parse a time object or HH:MM[:SS] string into a time, or None."""
    if isinstance(value, time):
        return value
    if value is None:
        return None
    parts = str(value).strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
        s = int(parts[2]) if len(parts) == 3 else 0
    except ValueError:
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59):
        return None
    return time(h, m, s)


def to_minutes(value: Any) -> int | None:
    """Convert a time object or HH:MM[:SS] string to minutes since midnight."""
    t = parse_time(value)
    if t is None:
        return None
    return t.hour * 60 + t.minute
