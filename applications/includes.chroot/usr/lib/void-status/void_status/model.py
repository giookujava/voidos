"""Result model for VOID OS status checks.

Every status shown to the user (Privacy Dashboard, top-bar indicator, CLI)
is derived from a CheckResult produced by an actual check. A check that could
not run returns UNVERIFIED or NOT_AVAILABLE, never PROTECTED.
"""

from __future__ import annotations

import dataclasses
import enum
from typing import Dict, List


class State(str, enum.Enum):
    PROTECTED = "protected"          # verified working
    WARNING = "warning"              # works with a caveat / degraded
    FAILED = "failed"                # verified NOT working
    UNVERIFIED = "unverified"        # could not be checked
    NOT_AVAILABLE = "not_available"  # feature not present in this build
    INFO = "info"                    # informational, no security verdict


@dataclasses.dataclass
class CheckResult:
    id: str
    title: str
    state: State
    summary: str
    details: List[str] = dataclasses.field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "title": self.title,
            "state": self.state.value,
            "summary": self.summary,
            "details": list(self.details),
        }


# Checks that must ALL be PROTECTED before VOID OS may tell the user that the
# connection is protected.
REQUIRED_FOR_PROTECTED = ("firewall", "tor", "dns", "ipv6", "swap")


def overall_state(results: List[CheckResult]) -> State:
    """Combine results into one headline state.

    PROTECTED only if every required check is PROTECTED. Any FAILED required
    check makes the headline FAILED; anything else (missing, unverified,
    warning) makes it UNVERIFIED/WARNING. Never optimistic.
    """
    by_id = {r.id: r for r in results}
    required = [by_id.get(i) for i in REQUIRED_FOR_PROTECTED]
    if any(r is None for r in required):
        return State.UNVERIFIED
    states = [r.state for r in required]  # type: ignore[union-attr]
    if all(s == State.PROTECTED for s in states):
        return State.PROTECTED
    if any(s == State.FAILED for s in states):
        return State.FAILED
    if any(s in (State.UNVERIFIED, State.NOT_AVAILABLE) for s in states):
        return State.UNVERIFIED
    return State.WARNING


def warnings_from(results: List[CheckResult]) -> List[str]:
    out = []
    for r in results:
        if r.state in (State.FAILED, State.WARNING):
            out.append(f"{r.title}: {r.summary}")
    return out
