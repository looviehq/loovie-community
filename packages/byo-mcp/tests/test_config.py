from __future__ import annotations

import pytest

from loovie_byo_mcp.config import DEFAULT_BASE_URL, Settings
from loovie_byo_mcp.entrypoints._args import parse_settings


def test_from_env_defaults() -> None:
    assert Settings.from_env({}) == Settings()


def test_from_env_reads_values() -> None:
    settings = Settings.from_env(
        {
            "LOOVIE_BYO_URL": "http://gpu-box:8188",
            "LOOVIE_API_TOKEN": "secret",
            "LOOVIE_BYO_TIMEOUT": "12.5",
            "LOOVIE_BYO_POLL_INTERVAL": "0.25",
            "LOOVIE_BYO_JOB_TIMEOUT": "60",
            "LOOVIE_BYO_MCP_TRANSPORT": "http",
            "LOOVIE_BYO_MCP_PORT": "9999",
        }
    )
    assert settings.base_url == "http://gpu-box:8188"
    assert settings.token == "secret"
    assert settings.request_timeout == 12.5
    assert settings.poll_interval == 0.25
    assert settings.job_timeout == 60.0
    assert settings.transport == "http"
    assert settings.port == 9999


def test_from_env_ignores_invalid_numbers() -> None:
    settings = Settings.from_env({"LOOVIE_BYO_TIMEOUT": "soon", "LOOVIE_BYO_MCP_PORT": "x"})
    assert settings.request_timeout == Settings().request_timeout
    assert settings.port == Settings().port


def test_with_overrides_keeps_existing_values_for_none() -> None:
    base = Settings(base_url="http://a:1", token="tok")
    updated = base.with_overrides(base_url="http://b:2", token=None)
    assert updated.base_url == "http://b:2"
    assert updated.token == "tok"


def test_parse_settings_flags_win_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOOVIE_BYO_URL", "http://env:1234")
    settings, level = parse_settings(["--url", "http://flag:9999", "--log-level", "debug"])
    assert settings.base_url == "http://flag:9999"
    assert level == "DEBUG"


def test_parse_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOOVIE_BYO_URL", raising=False)
    settings, level = parse_settings([])
    assert settings.base_url == DEFAULT_BASE_URL
    assert level == "INFO"
