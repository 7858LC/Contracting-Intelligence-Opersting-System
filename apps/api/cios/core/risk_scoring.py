"""Risk scoring and escalation engine — CLD-RMP-0001 §4.2, §4.7, Appendix C.

Pure functions only (no DB/ORM access) so the same logic runs identically
from the API layer (on every create/update), the Celery staleness sweep, and
tests — the RMP's own requirement that "a single 5x5 matrix" not "quietly
turn into four slightly different matrices" (§3.6) depends on there being
exactly one implementation of the scoring rule, not one per call site.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

Band = Literal["red", "yellow", "green", "watch"]
ConsequenceCategory = Literal["safety", "technical", "cost", "schedule"]

CONSEQUENCE_CATEGORIES: tuple[ConsequenceCategory, ...] = (
    "safety",
    "technical",
    "cost",
    "schedule",
)

# Appendix C.2 / Figure C.2 — Enterprise Risk Assessment 5x5 matrix.
# Indexed [likelihood - 1][consequence - 1], both 1-5. Rows run likelihood
# 1 (Improbable) to 5 (Near certain); columns run consequence 1 (Negligible)
# to 5 (Catastrophic). Asymmetric by design (§C.3): the upper-right region is
# red, the lower-left is green, and — per the safety-column override applied
# separately below — a catastrophic *safety* consequence can never land in
# green through arithmetic alone, even where this base grid would put it in
# yellow at low likelihood.
_MATRIX: tuple[tuple[Band, ...], ...] = (
    ("green", "green", "green", "yellow", "yellow"),  # likelihood 1
    ("green", "green", "yellow", "yellow", "red"),  # likelihood 2
    ("green", "yellow", "yellow", "red", "red"),  # likelihood 3
    ("yellow", "yellow", "red", "red", "red"),  # likelihood 4
    ("yellow", "red", "red", "red", "red"),  # likelihood 5
)

# §4.4 — a risk with no owner update in 45 days is automatically flagged stale.
STALENESS_DAYS = 45

# §4.7 — "potential schedule impact consuming more than the defined
# percentage of total float on the critical path." The RMP leaves the exact
# threshold as a $A/$B/%-float parameter populated at contract award and held
# under configuration control (§4.6); this default stands in until a tenant
# sets its own via contract-specific configuration (not yet modeled — MVP
# scope).
DEFAULT_SCHEDULE_FLOAT_THRESHOLD_PCT = 50.0


def _clamp_1_5(value: int) -> int:
    return max(1, min(5, value))


@dataclass(frozen=True)
class ScoreResult:
    reported_consequence_category: ConsequenceCategory
    reported_consequence_value: int
    score: int  # likelihood x reported consequence, per Appendix D "Analysis" block
    band: Band


def score_risk(likelihood: int, consequence_by_category: dict[str, int]) -> ScoreResult:
    """Appendix C.1/C.2: qualitative L x C scoring.

    ``consequence_by_category`` must carry all four DRD categories (safety,
    technical, cost, schedule), each 1-5. The reported consequence is
    "whichever single category scores highest" (§Appendix C preamble) — safety
    is never averaged with, or offset by, the others.
    """
    li = _clamp_1_5(likelihood)

    missing = [c for c in CONSEQUENCE_CATEGORIES if c not in consequence_by_category]
    if missing:
        raise ValueError(f"Missing consequence categories: {missing}")

    reported_category, reported_value = max(
        ((c, _clamp_1_5(consequence_by_category[c])) for c in CONSEQUENCE_CATEGORIES),
        key=lambda pair: pair[1],
    )

    band: Band = _MATRIX[li - 1][reported_value - 1]

    # Appendix C.3, Red band definition: "any safety consequence of 4 or 5 at
    # any likelihood" — a standing override on top of the base grid, not just
    # a consequence of where the grid happens to land. This is the mechanism
    # that keeps a low-likelihood catastrophic safety consequence out of
    # green/yellow, which is the whole point of banding the safety column
    # more conservatively than cost/schedule (§Appendix C preamble).
    safety_value = _clamp_1_5(consequence_by_category["safety"])
    if safety_value >= 4:
        band = "red"

    return ScoreResult(
        reported_consequence_category=reported_category,
        reported_consequence_value=reported_value,
        score=li * reported_value,
        band=band,
    )


@dataclass(frozen=True)
class EscalationInput:
    """Everything §4.7's trigger set needs, decoupled from the ORM model so
    this stays a pure function. ``score_history`` is oldest-first; only the
    band of each entry is needed for the "yellow rising two periods" trigger."""

    band: Band | None
    safety_consequence_value: int | None
    cascade_flag: bool
    nasa_action_required: bool
    propagation_domain_count: int
    fallback_initiation_date: datetime | None
    fallback_initiated: bool
    cost_impact_exceeds_threshold: bool
    schedule_float_consumed_pct: float | None
    schedule_float_threshold_pct: float
    prior_bands: tuple[Band, ...]  # most-recent-first, excluding current
    status: str


def evaluate_escalation(inp: EscalationInput, *, as_of: datetime | None = None) -> list[str]:
    """§4.7 — automatic, no-discretion escalation triggers. Returns the list
    of triggered reasons (empty if none fired); any non-empty result means
    the risk escalates to the next tier with no local override, per the
    RMP's explicit "escalation carries no discretion" rule (§3.1)."""
    now = as_of or datetime.now(UTC)
    reasons: list[str] = []

    if inp.safety_consequence_value is not None and inp.safety_consequence_value >= 4:
        reasons.append("safety_severity_4_or_5")

    if inp.band == "red":
        reasons.append("red_band")
    elif inp.band == "yellow" and len(inp.prior_bands) >= 1 and inp.prior_bands[0] == "yellow":
        # "increased across two consecutive reporting periods" — trend, not a
        # single yellow reading; needs the immediately-prior period to have
        # also been yellow-or-worse before this counts as rising.
        reasons.append("yellow_band_rising_two_periods")

    if inp.cost_impact_exceeds_threshold:
        reasons.append("cost_impact_above_threshold")

    if (
        inp.schedule_float_consumed_pct is not None
        and inp.schedule_float_consumed_pct > inp.schedule_float_threshold_pct
    ):
        reasons.append("schedule_float_above_threshold")

    if inp.cascade_flag:
        reasons.append("cascade_cross_phase_implications")

    if (
        inp.fallback_initiation_date is not None
        and not inp.fallback_initiated
        and now > inp.fallback_initiation_date
        and inp.status not in ("closed", "accepted")
    ):
        reasons.append("fallback_initiation_date_missed")

    if inp.propagation_domain_count >= 2:
        reasons.append("propagates_to_two_or_more_domains")

    if inp.nasa_action_required:
        reasons.append("nasa_action_required")

    return reasons


def is_stale(last_update_at: datetime, *, as_of: datetime | None = None) -> bool:
    """§4.4 — no owner update in 45 days."""
    now = as_of or datetime.now(UTC)
    return (now - last_update_at) > timedelta(days=STALENESS_DAYS)
