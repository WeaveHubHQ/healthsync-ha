"""Timestamps from the apps."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util


def parse_timestamp(value: Any) -> datetime | None:
    """Return an ISO 8601 timestamp in UTC. Without an offset it is local time."""
    if not isinstance(value, str):
        return None
    try:
        return dt_util.as_utc(datetime.fromisoformat(value))
    except (ValueError, OverflowError):
        return None
