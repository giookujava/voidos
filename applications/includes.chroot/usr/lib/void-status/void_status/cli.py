"""void-status command line interface.

As root (void-status.service, every 60 s) it runs all checks and writes
/run/void/status.json. As a normal user it reads that file; a report older
than STALE_AFTER seconds is shown as UNVERIFIED, never as protected.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import tempfile
from typing import Dict, List

from .checks import Env, run_all
from .model import CheckResult, State, overall_state, warnings_from

SCHEMA = 1
DEFAULT_STATUS_FILE = "/run/void/status.json"
STALE_AFTER = 180  # seconds; the timer refreshes every 60 s

HEADLINES = {
    State.PROTECTED: "Protected: network traffic is routed through Tor.",
    State.WARNING: "Attention needed: see the warnings below.",
    State.FAILED: "NOT protected.",
    State.UNVERIFIED: "Protection could not be verified.",
}


def build_report(results: List[CheckResult], now: _dt.datetime) -> Dict[str, object]:
    overall = overall_state(results)
    return {
        "schema": SCHEMA,
        "generated_at": now.isoformat(),
        "overall": overall.value,
        "headline": HEADLINES.get(overall, HEADLINES[State.UNVERIFIED]),
        "checks": [r.to_dict() for r in results],
        "warnings": warnings_from(results),
    }


def apply_staleness(report: Dict[str, object], now: _dt.datetime) -> Dict[str, object]:
    try:
        generated = _dt.datetime.fromisoformat(str(report["generated_at"]))
        age = (now - generated).total_seconds()
    except (KeyError, ValueError, TypeError):
        age = float("inf")
    if age > STALE_AFTER:
        report = dict(report)
        report["overall"] = State.UNVERIFIED.value
        report["headline"] = HEADLINES[State.UNVERIFIED]
        report["warnings"] = [f"Status is stale (last update {int(age)} s ago)."] + \
            list(report.get("warnings", []))
    return report


def write_atomic(path: str, report: Dict[str, object]) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, mode=0o755, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".status.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
            fh.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def summary_line(report: Dict[str, object]) -> str:
    parts = [f"overall={report['overall']}"]
    parts += [f"{c['id']}={c['state']}" for c in report["checks"]]  # type: ignore[index]
    # Short machine-readable reason for privileges problems, on the summary line
    # itself (the only line guaranteed to reach the VM tests' serial log).
    for c in report["checks"]:  # type: ignore[union-attr]
        if c["id"] == "privileges" and c["state"] in ("warning", "failed"):
            why = ";".join(str(d) for d in c.get("details", []))
            parts.append("privileges_why=" + re.sub(r"[^A-Za-z0-9_.,;:/=-]+", "_", why)[:160])
    return "void-status: " + " ".join(parts)


def detail_lines(report: Dict[str, object]) -> List[str]:
    """Reasons for everything that is not protected/info, one line each."""
    out = []
    for c in report["checks"]:  # type: ignore[union-attr]
        if c["state"] in ("warning", "failed", "unverified"):
            details = "; ".join(str(d) for d in c.get("details", []))[:300]
            out.append(f"void-status-detail: {c['id']}={c['state']}: {c['summary']}" +
                       (f" [{details}]" if details else ""))
    return out


def render_text(report: Dict[str, object]) -> str:
    marks = {"protected": "OK  ", "warning": "WARN", "failed": "FAIL",
             "unverified": "????", "not_available": "N/A ", "info": "INFO"}
    lines = [f"VOID OS privacy status - {report['headline']}",
             f"(generated {report['generated_at']})", ""]
    for c in report["checks"]:  # type: ignore[union-attr]
        lines.append(f"[{marks.get(c['state'], c['state'])}] {c['title']}: {c['summary']}")
    if report.get("warnings"):
        lines += ["", "Warnings:"] + [f"  - {w}" for w in report["warnings"]]  # type: ignore[union-attr]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="void-status",
                                     description="Show VOID OS privacy and security status.")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--write", metavar="PATH", help="write the report to PATH (atomic)")
    parser.add_argument("--summary", action="store_true",
                        help="print a one-line machine-readable summary")
    parser.add_argument("--live", action="store_true",
                        help="run checks now instead of reading the cached report")
    parser.add_argument("--from", dest="source", default=DEFAULT_STATUS_FILE,
                        help=f"cached report to read (default {DEFAULT_STATUS_FILE})")
    parser.add_argument("--root", default="/", help=argparse.SUPPRESS)
    parser.add_argument("--require-protected", action="store_true",
                        help="exit with status 1 unless the overall state is protected")
    args = parser.parse_args(argv)

    now = _dt.datetime.now(_dt.timezone.utc)
    use_cache = not args.live and not args.write and os.geteuid() != 0 \
        and os.path.exists(args.source)
    if use_cache:
        try:
            with open(args.source, encoding="utf-8") as fh:
                report = apply_staleness(json.load(fh), now)
        except (OSError, ValueError) as exc:
            print(f"void-status: cannot read {args.source}: {exc}", file=sys.stderr)
            return 2
    else:
        report = build_report(run_all(Env(root=args.root)), now)

    if args.write:
        write_atomic(args.write, report)
    if args.summary:
        print(summary_line(report), flush=True)
        for detail in detail_lines(report):  # one write per line
            print(detail, flush=True)
    if args.json:
        print(json.dumps(report, indent=2))
    elif not args.summary:
        print(render_text(report))

    if args.require_protected and report["overall"] != State.PROTECTED.value:
        return 1
    return 0
