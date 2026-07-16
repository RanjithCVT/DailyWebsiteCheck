import json
from html import escape
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


def load_execution_report(path: Path) -> dict[str, Any]:
	if path.exists():
		with path.open("r", encoding="utf-8") as f:
			data = json.load(f)
			if isinstance(data, dict):
				data.setdefault("runs", [])
				return data

	return {"runs": []}


def append_run(report: dict[str, Any], results: list[dict[str, Any]]) -> None:
	run = {
		"executed_at": datetime.now().isoformat(timespec="seconds"),
		"total": len(results),
		"passed": sum(1 for item in results if item.get("status") == "PASS"),
		"failed": sum(1 for item in results if item.get("status") != "PASS"),
		"results": results,
	}
	report.setdefault("runs", []).append(run)


def write_execution_report(path: Path, report: dict[str, Any]) -> None:
	path.parent.mkdir(parents=True, exist_ok=True)
	with path.open("w", encoding="utf-8") as f:
		json.dump(report, f, indent=2)


def _normalize_screenshot_path(screenshot: str, html_path: Path) -> str:
	if not screenshot:
		return ""

	shot_path = Path(screenshot)
	if shot_path.is_absolute():
		try:
			return str(shot_path.resolve().relative_to(html_path.parent.resolve())).replace("\\", "/")
		except ValueError:
			return shot_path.as_uri()

	return screenshot.replace("\\", "/")


def _count_statuses(results: list[dict[str, Any]]) -> dict[str, int]:
	counts = {"passed": 0, "failed": 0, "error": 0, "cancelled": 0}
	for item in results:
		status = str(item.get("status", "")).upper()
		if status == "PASS":
			counts["passed"] += 1
		elif status == "ERROR":
			counts["error"] += 1
		elif status == "CANCELLED":
			counts["cancelled"] += 1
		else:
			counts["failed"] += 1
	return counts


def _percent(count: int, total: int) -> int:
	if total <= 0:
		return 0
	return int(round((count / total) * 100))


def _build_html(path: Path, runs: list[dict[str, Any]], latest_run: dict[str, Any], results: list[dict[str, Any]]) -> str:
	total = int(latest_run.get("total", len(results))) if isinstance(latest_run, dict) else len(results)
	status_counts = _count_statuses(results)
	passed = status_counts["passed"]
	failed = status_counts["failed"]
	error = status_counts["error"]
	cancelled = status_counts["cancelled"]

	passed_pct = _percent(passed, total)
	failed_pct = _percent(failed, total)
	error_pct = _percent(error, total)
	cancelled_pct = max(0, 100 - passed_pct - failed_pct - error_pct) if total > 0 else 0

	executed_at = escape(str(latest_run.get("executed_at", "-")))

	details_rows: list[str] = []
	for item in results:
		site = escape(str(item.get("site", "")))
		url = escape(str(item.get("url", "")))
		status_raw = str(item.get("status", "")).upper()
		status = "PASS" if status_raw == "PASS" else status_raw if status_raw else "FAIL"
		status_class = "pass" if status == "PASS" else "fail" if status == "FAIL" else "other"
		duration = escape(str(item.get("duration_seconds", "")))
		error_text = escape(str(item.get("error", "")))
		screenshot = _normalize_screenshot_path(str(item.get("screenshot", "")), path)
		screenshot_cell = f'<a href="{escape(screenshot)}" target="_blank">View</a>' if screenshot else "-"
		details_rows.append(
			"<tr>"
			f"<td>{site}</td>"
			f"<td><a href=\"{url}\" target=\"_blank\">{url}</a></td>"
			f"<td><span class=\"status-badge {status_class}\">{status}</span></td>"
			f"<td>{duration}</td>"
			f"<td>{error_text or '-'}</td>"
			f"<td>{screenshot_cell}</td>"
			"</tr>"
		)

	if not details_rows:
		details_rows.append('<tr><td colspan="6">No run data available yet.</td></tr>')

	return f"""<!doctype html>
<html lang=\"en\">
<head>
	<meta charset=\"utf-8\">
	<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
	<title>Website Monitor Report</title>
	<style>
		:root {{
			--bg: #f3f4f6;
			--panel: #ffffff;
			--line: #d1d5db;
			--text: #202124;
			--muted: #6b7280;
			--passed: #2db55d;
			--failed: #e11d2e;
			--error: #f59e0b;
			--cancelled: #bdbdbd;
		}}
		* {{ box-sizing: border-box; }}
		body {{
			margin: 0;
			font-family: "Segoe UI", Tahoma, sans-serif;
			background: var(--bg);
			color: var(--text);
			padding: 20px;
		}}
		.panel {{
			max-width: 980px;
			margin: 0 auto;
			background: var(--panel);
			border: 1px solid var(--line);
			border-radius: 14px;
			padding: 18px;
		}}
		.header {{
			display: flex;
			justify-content: space-between;
			align-items: center;
			gap: 10px;
			flex-wrap: wrap;
		}}
		h2 {{
			margin: 0;
			font-size: 36px;
		}}
		.header-actions a {{
			text-decoration: none;
			border: 1px solid var(--line);
			padding: 8px 12px;
			border-radius: 10px;
			color: var(--text);
			font-weight: 600;
		}}
		.sub {{
			margin-top: 6px;
			color: var(--muted);
			font-size: 14px;
		}}
		.chart-wrap {{
			display: grid;
			place-items: center;
			padding: 14px 0 10px;
		}}
		.donut {{
			width: 188px;
			height: 188px;
			border-radius: 50%;
			background: conic-gradient(
				var(--passed) 0 {passed_pct}%,
				var(--failed) {passed_pct}% {passed_pct + failed_pct}%,
				var(--error) {passed_pct + failed_pct}% {passed_pct + failed_pct + error_pct}%,
				var(--cancelled) {passed_pct + failed_pct + error_pct}% 100%
			);
			position: relative;
		}}
		.donut::after {{
			content: "";
			position: absolute;
			inset: 42px;
			background: var(--panel);
			border-radius: 50%;
		}}
		.legend {{
			display: flex;
			gap: 18px;
			justify-content: center;
			flex-wrap: wrap;
			margin: 8px 0 16px;
		}}
		.legend-item {{
			display: flex;
			align-items: center;
			gap: 6px;
			font-size: 18px;
		}}
		.dot {{ width: 10px; height: 10px; border-radius: 2px; }}
		.dot.passed {{ background: var(--passed); }}
		.dot.failed {{ background: var(--failed); }}
		.dot.error {{ background: var(--error); }}
		.dot.cancelled {{ background: var(--cancelled); }}
		table {{
			width: 100%;
			border-collapse: collapse;
			font-size: 18px;
			border: 1px solid var(--line);
			border-radius: 10px;
			overflow: hidden;
		}}
		th, td {{
			padding: 10px 14px;
			border-bottom: 1px solid var(--line);
			text-align: left;
		}}
		th {{
			background: #f8fafc;
			font-weight: 600;
		}}
		.badge {{
			display: inline-flex;
			align-items: center;
			justify-content: center;
			min-width: 44px;
			padding: 3px 10px;
			border-radius: 10px;
			font-weight: 700;
			border: 1px solid;
		}}
		.badge.passed {{ color: #15803d; border-color: #86efac; background: #f0fdf4; }}
		.badge.failed {{ color: #b91c1c; border-color: #fda4af; background: #fff1f2; }}
		.badge.error {{ color: #b45309; border-color: #fcd34d; background: #fffbeb; }}
		.badge.cancelled {{ color: #6b7280; border-color: #d1d5db; background: #f3f4f6; }}
		.status-badge {{
			display: inline-block;
			min-width: 54px;
			padding: 4px 10px;
			text-align: center;
			border-radius: 999px;
			color: #ffffff;
			font-weight: 700;
			font-size: 12px;
			line-height: 1.2;
		}}
		.status-badge.pass {{ background: #16a34a; }}
		.status-badge.fail {{ background: #dc2626; }}
		.status-badge.other {{ background: #6b7280; }}
		.details {{
			margin-top: 18px;
		}}
		.details h3 {{
			margin: 0 0 8px;
			font-size: 20px;
		}}
		.details table {{ font-size: 14px; }}
		a {{ color: #0f4c81; }}
		@media (max-width: 720px) {{
			h2 {{ font-size: 28px; }}
			table {{ font-size: 14px; }}
			.legend-item {{ font-size: 14px; }}
		}}
	</style>
</head>
<body>
	<div class=\"panel\">
		<div class=\"header\">
			<div>
				<h2>Test case results by status</h2>
				<div class=\"sub\">Latest run: {executed_at} | Total: {total} | Stored Runs: {len(runs)}</div>
			</div>
			<div class=\"header-actions\"><a href=\"#details\">View all</a></div>
		</div>

		<div class=\"chart-wrap\"><div class=\"donut\" aria-label=\"Status chart\"></div></div>

		<div class=\"legend\">
			<div class=\"legend-item\"><span class=\"dot passed\"></span> Passed</div>
			<div class=\"legend-item\"><span class=\"dot failed\"></span> Failed</div>
			<div class=\"legend-item\"><span class=\"dot error\"></span> Error</div>
			<div class=\"legend-item\"><span class=\"dot cancelled\"></span> Cancelled</div>
		</div>

		<table>
			<thead>
				<tr>
					<th>Test status</th>
					<th>Percentage</th>
					<th>Total number</th>
				</tr>
			</thead>
			<tbody>
				<tr><td>Passed</td><td>{passed_pct}%</td><td><span class=\"badge passed\">{passed}</span></td></tr>
				<tr><td>Failed</td><td>{failed_pct}%</td><td><span class=\"badge failed\">{failed}</span></td></tr>
				<tr><td>Error</td><td>{error_pct}%</td><td><span class=\"badge error\">{error}</span></td></tr>
				<tr><td>Cancelled</td><td>{cancelled_pct}%</td><td><span class=\"badge cancelled\">{cancelled}</span></td></tr>
			</tbody>
		</table>

		<div class=\"details\" id=\"details\">
			<h3>Website details</h3>
			<table>
				<thead>
					<tr>
						<th>Site</th>
						<th>URL</th>
						<th>Status</th>
						<th>Duration (s)</th>
						<th>Error</th>
						<th>Screenshot</th>
					</tr>
				</thead>
				<tbody>
					{''.join(details_rows)}
				</tbody>
			</table>
		</div>
	</div>
</body>
</html>
"""


def write_html_report(path: Path, report: dict[str, Any]) -> None:
	runs = report.get("runs", []) if isinstance(report, dict) else []
	latest_run = runs[-1] if runs else {}
	results = latest_run.get("results", []) if isinstance(latest_run, dict) else []
	html = _build_html(path, runs, latest_run, results)
	path.parent.mkdir(parents=True, exist_ok=True)
	with path.open("w", encoding="utf-8") as f:
		f.write(html)


def write_timestamped_html_report(reports_dir: Path, report: dict[str, Any]) -> Optional[Path]:
	runs = report.get("runs", []) if isinstance(report, dict) else []
	latest_run = runs[-1] if runs else None
	if not latest_run:
		return None

	executed_at = str(latest_run.get("executed_at", "")).strip()
	try:
		run_time = datetime.fromisoformat(executed_at)
	except ValueError:
		run_time = datetime.now()

	filename = f"report_{run_time.strftime('%Y%m%d_%H%M%S')}.html"
	output_path = (reports_dir / filename).resolve()
	write_html_report(output_path, report)
	return output_path
