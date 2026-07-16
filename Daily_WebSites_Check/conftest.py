import json
import os
import argparse
from pathlib import Path
from typing import Any, Generator

import pytest

from utilities.logger import get_logger
from utilities.report import (
	load_execution_report,
	write_execution_report,
	write_html_report,
	write_timestamped_html_report,
)


def _load_credentials_file(credentials_path: Path) -> dict[str, str]:
	if not credentials_path.exists():
		return {}

	with credentials_path.open("r", encoding="utf-8") as f:
		raw = json.load(f)

	if not isinstance(raw, dict):
		raise ValueError(f"Credentials file must be a JSON object: {credentials_path}")

	return {str(key): str(value) for key, value in raw.items() if value is not None}


def _resolve_env_value(value: Any, credentials_map: dict[str, str]) -> Any:
	if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
		env_key = value[2:-1].strip()
		env_value = os.getenv(env_key, "")
		if env_value:
			return env_value
		return credentials_map.get(env_key, "")
	return value


def _resolve_env_recursive(data: Any, credentials_map: dict[str, str]) -> Any:
	if isinstance(data, dict):
		return {key: _resolve_env_recursive(value, credentials_map) for key, value in data.items()}
	if isinstance(data, list):
		return [_resolve_env_recursive(item, credentials_map) for item in data]
	return _resolve_env_value(data, credentials_map)


def pytest_addoption(parser: pytest.Parser) -> None:
	parser.addoption("--headless", action="store_true", default=False, help="Run browser in headless mode.")
	try:
		parser.addoption("--slowmo", action="store", default=0, type=int, help="Slow down Playwright actions (ms).")
	except argparse.ArgumentError:
		# Another plugin (for example pytest-playwright) may already define --slowmo.
		pass
	parser.addoption(
		"--config",
		action="store",
		default="config/websites.json",
		help="Path to websites configuration JSON.",
	)
	parser.addoption(
		"--credentials-file",
		action="store",
		default="config/credentials.local.json",
		help="Optional JSON file with key/value fallbacks for ${ENV_KEY} placeholders.",
	)
	parser.addoption("--base-timeout", action="store", default=60000, type=int, help="Timeout per step in ms.")
	parser.addoption(
		"--max-concurrency",
		action="store",
		default=0,
		type=int,
		help="Maximum number of websites to check concurrently (0 = run all sites at once).",
	)
	parser.addoption(
		"--retry-count",
		action="store",
		default=1,
		type=int,
		help="Retry count for transient website failures.",
	)
	parser.addoption(
		"--retry-delay-ms",
		action="store",
		default=1500,
		type=int,
		help="Delay between retries in milliseconds.",
	)
	parser.addoption(
		"--screenshot-dir",
		action="store",
		default="artifacts/screenshots",
		help="Directory to store screenshots.",
	)
	parser.addoption(
		"--report-path",
		action="store",
		default="artifacts/report.json",
		help="Path to save execution report.",
	)
	parser.addoption(
		"--html-report-path",
		action="store",
		default="artifacts/report.html",
		help="Path to save visual HTML report.",
	)
	parser.addoption(
		"--reports-dir",
		action="store",
		default="Reports",
		help="Directory to save timestamped visual HTML reports.",
	)


@pytest.fixture(scope="session")
def settings(pytestconfig: pytest.Config) -> dict[str, Any]:
	root_path = Path(str(pytestconfig.rootpath)).resolve()

	def _resolve_option_path(option_name: str) -> Path:
		value_path = Path(pytestconfig.getoption(option_name))
		if value_path.is_absolute():
			return value_path
		return (root_path / value_path).resolve()

	screenshot_dir = _resolve_option_path("--screenshot-dir")
	report_path = _resolve_option_path("--report-path")
	screenshot_dir.mkdir(parents=True, exist_ok=True)
	report_path.parent.mkdir(parents=True, exist_ok=True)

	return {
		"headless": bool(pytestconfig.getoption("--headless")),
		"slow_mo": int(pytestconfig.getoption("--slowmo")),
		"config_path": _resolve_option_path("--config"),
		"credentials_path": _resolve_option_path("--credentials-file"),
		"base_timeout": int(pytestconfig.getoption("--base-timeout")),
		"max_concurrency": int(pytestconfig.getoption("--max-concurrency")),
		"retry_count": int(pytestconfig.getoption("--retry-count")),
		"retry_delay_ms": int(pytestconfig.getoption("--retry-delay-ms")),
		"screenshot_dir": screenshot_dir,
		"report_path": report_path,
		"html_report_path": _resolve_option_path("--html-report-path"),
		"reports_dir": _resolve_option_path("--reports-dir"),
	}


@pytest.fixture(scope="session")
def logger(settings: dict[str, Any]):
	log_path = settings["report_path"].parent / "website_monitor.log"
	run_logger = get_logger("website_monitor", log_path)
	run_logger.info("-" * 120)
	return run_logger


@pytest.fixture(scope="session")
def websites(settings: dict[str, Any]) -> list[dict[str, Any]]:
	config_path = settings["config_path"]
	credentials_map = _load_credentials_file(settings["credentials_path"])
	if not config_path.exists():
		raise FileNotFoundError(f"Config file not found: {config_path}")

	with config_path.open("r", encoding="utf-8") as f:
		raw_data = json.load(f)

	if not isinstance(raw_data, list) or not raw_data:
		raise ValueError("websites.json must contain a non-empty list of website definitions.")

	parsed: list[dict[str, Any]] = []
	for idx, site in enumerate(raw_data, start=1):
		if not isinstance(site, dict):
			raise ValueError(f"Site entry at position {idx} must be an object.")

		enabled = bool(site.get("enabled", True))
		if not enabled:
			continue

		name = str(site.get("name", "")).strip()
		url = str(site.get("url", "")).strip()
		if not name:
			raise ValueError(f"Site entry at position {idx} is missing 'name'.")
		if not url:
			raise ValueError(f"Site '{name}' is missing 'url'.")

		parsed.append(_resolve_env_recursive(site, credentials_map))

	if not parsed:
		raise ValueError("No enabled websites found in configuration.")

	return parsed


@pytest.fixture
def report_store(settings: dict[str, Any]) -> Generator[dict[str, Any], None, None]:
	report = load_execution_report(settings["report_path"])
	yield report
	write_execution_report(settings["report_path"], report)
	write_html_report(settings["html_report_path"], report)
	write_timestamped_html_report(settings["reports_dir"], report)
