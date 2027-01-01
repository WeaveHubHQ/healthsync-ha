"""Webhook handling for the PocketSync integration."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from .const import (
    DEFAULT_METRIC_UNITS,
    DOMAIN,
    signal_metric_update,
    signal_new_metric,
)
from .metrics import convert, is_known
from .normalize import expand
from .timestamps import parse_timestamp
from .validation import sample_error

MAX_TEXT = 100
MAX_HISTORY = 10
RATE_LIMIT_REQUESTS = 1200  # Max requests per window
RATE_LIMIT_WINDOW = timedelta(minutes=1)  # Time window for rate limiting
_LOGGER = logging.getLogger(__name__)


@dataclass
class MetricState:
    """State container for a health metric."""

    value: float | int | None
    unit: str
    last_updated: datetime
    source_device: str | None = None
    samples: deque[float] = field(default_factory=lambda: deque(maxlen=MAX_HISTORY))

    def as_attributes(self) -> dict[str, Any]:
        values = list(self.samples)
        attrs: dict[str, Any] = {
            "last_updated": self.last_updated.isoformat(),
            "source_device": self.source_device,
        }
        if values:
            attrs["min"] = min(values)
            attrs["max"] = max(values)
            attrs["avg"] = sum(values) / len(values)
        return attrs


class AppleHealthManager:
    """Manage metric storage and webhook dispatch."""

    def __init__(self, hass: HomeAssistant, entry_id: str, options: dict[str, Any]) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.options = options
        self.metrics: dict[str, MetricState] = {}
        self._rate_limit_timestamps: deque[datetime] = deque(maxlen=RATE_LIMIT_REQUESTS)
        self._warned: set[tuple[str, str]] = set()

    def register(self, webhook_id: str) -> Callable[[], None]:
        """Register the webhook and return a function that removes it."""

        async def _handle_webhook(hass: HomeAssistant, _id: str, request) -> web.Response:
            # Rate limiting check
            now = dt_util.utcnow()
            self._rate_limit_timestamps.append(now)

            # Clean old timestamps outside the window
            cutoff = now - RATE_LIMIT_WINDOW
            while self._rate_limit_timestamps and self._rate_limit_timestamps[0] < cutoff:
                self._rate_limit_timestamps.popleft()

            # Check if rate limit exceeded
            if len(self._rate_limit_timestamps) > RATE_LIMIT_REQUESTS:
                _LOGGER.warning(
                    "Rate limit exceeded: %d requests in last %s",
                    len(self._rate_limit_timestamps),
                    RATE_LIMIT_WINDOW,
                )
                return web.Response(
                    text="rate limit exceeded",
                    status=429,
                    headers={"Content-Type": "text/plain", "Retry-After": "60"},
                )

            try:
                payload = await request.json()
            except Exception as err:
                _LOGGER.warning("Webhook received non-JSON payload: %s", type(err).__name__)
                return web.Response(
                    text="invalid json",
                    status=400,
                    content_type="text/plain",
                )

            if isinstance(payload, list):
                # Validate list size to prevent DoS
                if len(payload) > 100:
                    _LOGGER.warning("Webhook payload too large: %d items, max 100", len(payload))
                    return web.Response(
                        text="payload too large",
                        status=413,
                        content_type="text/plain",
                    )
                _LOGGER.debug("Processing batch webhook items: count=%d", len(payload))
                for item in payload:
                    if isinstance(item, dict):
                        exp = expand(item)
                        for sub in (item,) if exp is None else exp:
                            self._process_payload(sub)
            elif isinstance(payload, dict):
                exp = expand(payload)
                for sub in (payload,) if exp is None else exp:
                    self._process_payload(sub)
            else:
                _LOGGER.warning("Webhook payload ignored (not dict/list): %s", type(payload))
            # Also when a sample was ignored: the apps resend the whole batch on an
            # error status, so one bad sample would block their sync for good.
            return web.Response(text="ok", status=200, content_type="text/plain")

        webhook.async_register(
            self.hass,
            DOMAIN,
            f"{DOMAIN}_{self.entry_id}",
            webhook_id,
            _handle_webhook,
        )
        _LOGGER.debug("Webhook registered")
        return lambda: webhook.async_unregister(self.hass, webhook_id)

    def _warn_once(self, metric: str, reason: str) -> None:
        """Log a problem with a metric the first time only, never with its value."""
        if (metric, reason) not in self._warned:
            self._warned.add((metric, reason))
            _LOGGER.warning("Metric %r: %s", metric, reason)

    def _process_payload(self, payload: dict[str, Any]) -> None:
        """Validate and dispatch one sample."""
        metric = payload.get("metric")
        if metric == "body_mass":
            metric = "weight"
        unit = payload.get("unit")
        if not isinstance(unit, str) or not unit:
            unit = DEFAULT_METRIC_UNITS.get(metric, "") if isinstance(metric, str) else ""
        unit = unit[:MAX_TEXT]

        if error := sample_error(metric, unit, payload):
            self._warn_once(
                metric[:MAX_TEXT] if isinstance(metric, str) else "(none)",
                f"sample ignored, {error}",
            )
            return
        if not is_known(metric):
            self._warn_once(metric, "unknown metric, kept as sent")

        value = payload.get("value")
        if value is not None:
            value, unit = convert(metric, value, unit, self.options)
        device = payload.get("device")
        device = device[:MAX_TEXT] if isinstance(device, str) else None
        now = dt_util.utcnow()
        # A phone clock that runs ahead must not block every later sample.
        ts = min(parse_timestamp(payload.get("timestamp")) or now, now)

        state = self.metrics.get(metric)
        if state is not None and ts < state.last_updated:
            return  # older (history) sample must not overwrite a newer value
        if state is None:
            state = self.metrics[metric] = MetricState(value, unit, ts, device)
            async_dispatcher_send(self.hass, signal_new_metric(self.entry_id), metric)
        else:
            state.value = value
            state.unit = unit
            state.last_updated = ts
            state.source_device = device or state.source_device
        if value is not None:
            state.samples.append(float(value))
        # Send metric-specific signal for efficiency (only target sensor receives it)
        async_dispatcher_send(self.hass, signal_metric_update(self.entry_id, metric))
