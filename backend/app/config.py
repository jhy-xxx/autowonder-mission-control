"""Runtime settings for the AutoWonder data-collection layer.

Every value is read from environment variables so that no platform address,
account or secret is ever hard-coded into the repository.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

DEFAULT_DISPATCH_INTERVAL = 2.0
DEFAULT_RESOURCE_INTERVAL = 10.0
DEFAULT_REQUEST_TIMEOUT = 10.0

BASE_URL_ENV = "AW_BASE_URL"
USERNAME_ENV = "AW_USERNAME"
PASSWORD_ENV = "AW_PASSWORD"
WORKSPACE_ENV = "AW_WORKSPACE_ID"
DISPATCH_INTERVAL_ENV = "AW_DISPATCH_INTERVAL"
RESOURCE_INTERVAL_ENV = "AW_RESOURCE_INTERVAL"
REQUEST_TIMEOUT_ENV = "AW_REQUEST_TIMEOUT"


class ConfigError(ValueError):
    """Raised when required configuration is missing or malformed."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable settings consumed by :class:`~app.aw_client.AwClient` and the poller."""

    base_url: str
    username: str
    password: str = field(repr=False)
    workspace_id: str | None = None
    dispatch_interval: float = DEFAULT_DISPATCH_INTERVAL
    resource_interval: float = DEFAULT_RESOURCE_INTERVAL
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        """Build settings from ``environ`` (defaults to ``os.environ``)."""
        env = os.environ if environ is None else environ

        base_url = _required(env, BASE_URL_ENV)
        username = _required(env, USERNAME_ENV)
        password = _required(env, PASSWORD_ENV)

        workspace_id = _optional(env, WORKSPACE_ENV)

        return cls(
            base_url=_strip_trailing_slash(base_url),
            username=username,
            password=password,
            workspace_id=workspace_id,
            dispatch_interval=_positive_float(
                env, DISPATCH_INTERVAL_ENV, DEFAULT_DISPATCH_INTERVAL
            ),
            resource_interval=_positive_float(
                env, RESOURCE_INTERVAL_ENV, DEFAULT_RESOURCE_INTERVAL
            ),
            request_timeout=_positive_float(
                env, REQUEST_TIMEOUT_ENV, DEFAULT_REQUEST_TIMEOUT
            ),
        )


def _required(env: Mapping[str, str], key: str) -> str:
    value = _optional(env, key)
    if value is None:
        raise ConfigError(f"missing required environment variable: {key}")
    return value


def _optional(env: Mapping[str, str], key: str) -> str | None:
    raw = env.get(key)
    if raw is None:
        return None
    value = raw.strip()
    return value or None


def _positive_float(env: Mapping[str, str], key: str, default: float) -> float:
    raw = _optional(env, key)
    if raw is None:
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"environment variable {key} must be a number") from exc
    if value <= 0:
        raise ConfigError(f"environment variable {key} must be greater than zero")
    return value


def _strip_trailing_slash(url: str) -> str:
    return url.rstrip("/")
