from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


CONFIG_PATH = Path("config.yaml")
BUCKET_NAME_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")
REGION_PATTERN = re.compile(r"^[a-z]{2}(?:-[a-z0-9]+)+-\d$")


class ConfigError(ValueError):
    """Raised when config.yaml is missing or invalid."""


@dataclass(frozen=True)
class PortalConfig:
    bucket_name: str
    username: str
    password: str
    region: str


def load_portal_config(config_path: Path | str = CONFIG_PATH) -> PortalConfig:
    path = Path(config_path)
    if not path.is_file():
        raise ConfigError(
            "Missing config.yaml. Copy example_config.yaml to config.yaml and fill in your values."
        )

    try:
        raw_config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"Malformed YAML in {path}: {exc}") from exc

    if not isinstance(raw_config, dict):
        raise ConfigError(f"{path} must contain a YAML mapping of configuration keys.")

    bucket_name = _required_string(raw_config, "bucket_name", path)
    username = _required_string(raw_config, "username", path)
    password = _required_string(raw_config, "password", path)
    region = _required_string(raw_config, "region", path)

    _validate_bucket_name(bucket_name)
    _validate_region(region)

    return PortalConfig(
        bucket_name=bucket_name,
        username=username,
        password=password,
        region=region,
    )


def _required_string(raw_config: dict[str, Any], key: str, path: Path) -> str:
    value = raw_config.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{path} must define a non-empty string value for '{key}'.")
    return value.strip()


def _validate_bucket_name(bucket_name: str) -> None:
    if not BUCKET_NAME_PATTERN.fullmatch(bucket_name):
        raise ConfigError(
            "Invalid bucket_name. Use 3-63 characters with lowercase letters, numbers, and hyphens only; "
            "start and end with a letter or number."
        )


def _validate_region(region: str) -> None:
    if not REGION_PATTERN.fullmatch(region):
        raise ConfigError(
            "Invalid region. Use an AWS region identifier such as 'us-east-1' or 'eu-west-1'."
        )

