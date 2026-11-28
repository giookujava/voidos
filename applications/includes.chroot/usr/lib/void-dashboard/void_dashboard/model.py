"""Privacy Dashboard view model (no GTK: unit-testable).

The dashboard never computes security state itself. It only displays the
report written by void-status.service (/run/void/status.json) and applies
the same staleness rule as the void-status CLI: a missing, unreadable,
malformed or stale report is shown as UNVERIFIED.
"""

from __future__ import annotations

import datetime as _dt
import json
from typing import Dict, List, Optional

STATUS_FILE = "/run/void/status.json"
STALE_AFTER = 180  # seconds, same as void_status.cli.STALE_AFTER
SUPPORTED_SCHEMA = 1

LABELS = {
    "protected": "Protected",
    "warning": "Attention",
    "failed": "Not protected",
    "unverified": "Unverified",
    "not_available": "Not available",
    "info": "Info",
}

# Dashboard sections in the order of the specification (README / Phase 4).
SECTIONS = [
    ("Connection", ["network", "tor", "firewall", "dns", "ipv6", "mac"]),
    ("Data", ["encryption", "live", "persistence", "swap"]),
    ("System", ["privileges", "session_password", "apparmor", "integrity", "kernel",
                "updates", "tor_browser"]),
]


class Row:
    def __init__(self, check_id: str, title: str, state: str, summary: str, details: List[str]):
        self.id = check_id
        self.title = title
        self.state = state if state in LABELS else "unverified"
        self.label = LABELS[self.state]
        self.summary = summary
        self.details = details


class DashboardModel:
    def __init__(self, overall: str, headline: str, generated_at: Optional[str],
                 sections: List[tuple], warnings: List[str]):
        self.overall = overall if overall in LABELS else "unverified"
        self.overall_label = LABELS[self.overall]
        self.headline = headline
        self.generated_at = generated_at
        self.sections = sections
        self.warnings = warnings


def _unverified(reason: str) -> DashboardModel:
    rows = [(name, [Row(i, i.replace("_", " ").title(), "unverified", reason, [])
                    for i in ids]) for name, ids in SECTIONS]
    return DashboardModel("unverified", "Protection could not be verified.", None, rows, [reason])


def build_model(text: Optional[str], now: _dt.datetime) -> DashboardModel:
    if text is None:
        return _unverified("No status report found (void-status has not run).")
    try:
        report = json.loads(text)
    except ValueError:
        return _unverified("The status report is malformed.")
    if not isinstance(report, dict) or report.get("schema") != SUPPORTED_SCHEMA:
        return _unverified("Unsupported status report format.")

    try:
        generated = _dt.datetime.fromisoformat(str(report.get("generated_at")))
        age = (now - generated).total_seconds()
    except (TypeError, ValueError):
        return _unverified("The status report has no valid timestamp.")

    checks: Dict[str, dict] = {}
    for c in report.get("checks", []):
        if isinstance(c, dict) and "id" in c:
            checks[str(c["id"])] = c

    sections = []
    for name, ids in SECTIONS:
        rows = []
        for i in ids:
            c = checks.get(i)
            if c is None:
                rows.append(Row(i, i.replace("_", " ").title(), "unverified",
                                "Not reported by void-status.", []))
            else:
                rows.append(Row(i, str(c.get("title", i)), str(c.get("state", "unverified")),
                                str(c.get("summary", "")), [str(d) for d in c.get("details", [])]))
        sections.append((name, rows))

    overall = str(report.get("overall", "unverified"))
    headline = str(report.get("headline", ""))
    warnings = [str(w) for w in report.get("warnings", [])]
    if age > STALE_AFTER:
        overall = "unverified"
        headline = "Protection could not be verified."
        warnings.insert(0, f"Status is stale (last update {int(age)} s ago).")
    return DashboardModel(overall, headline, str(report.get("generated_at")), sections, warnings)


def load(path: str = STATUS_FILE, now: Optional[_dt.datetime] = None) -> DashboardModel:
    now = now or _dt.datetime.now(_dt.timezone.utc)
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        text = None
    return build_model(text, now)
