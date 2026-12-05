"""The Award Simulator reads the proposal it scores.

It used to slice the technical volume to 1,000 characters and management and
past performance to 500 each (price unbounded), so its ratings were built
from about a paragraph per volume. These tests pin the replacement: one
shared budget, unused room reallocated, visible truncation, a coverage
report, and a bounded API input.
"""

from __future__ import annotations

import os
import uuid

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost/test")
os.environ.setdefault("JWT_SECRET", "test_secret_minimum_32_characters_long")
os.environ.setdefault("ENCRYPTION_KEY", "0" * 64)
os.environ.setdefault("ANTHROPIC_API_KEY", "test_key")

from cios.agents.proposal_budget import VOLUMES, fit_proposal  # noqa: E402


def _included_total(coverage: dict) -> int:
    return sum(c["included"] for c in coverage.values())


def test_everything_fits_unchanged_when_under_budget():
    proposal = {"technical": "T" * 5000, "management": "M" * 3000, "price": "$1"}
    fitted, coverage = fit_proposal(proposal, budget_chars=100_000)
    assert fitted["technical"] == "T" * 5000
    assert fitted["management"] == "M" * 3000
    assert fitted["price"] == "$1"
    assert fitted["past_performance"] == ""
    assert not any(c["truncated"] for c in coverage.values())
    assert coverage["past_performance"] == {"chars": 0, "included": 0, "truncated": False}


def test_short_volumes_give_their_unused_room_to_long_ones():
    # Equal shares would be 250 each; price needs 10, management 40, so the
    # technical volume should get everything they leave behind.
    proposal = {"technical": "T" * 5000, "management": "M" * 40, "price": "P" * 10}
    fitted, coverage = fit_proposal(proposal, budget_chars=1000)
    assert coverage["management"]["included"] == 40
    assert coverage["price"]["included"] == 10
    assert coverage["technical"]["included"] == 950
    assert coverage["technical"]["truncated"] is True
    assert _included_total(coverage) == 1000


@pytest.mark.parametrize("budget", [0, 1, 3, 7, 999, 12_345])
def test_budget_is_never_exceeded(budget):
    proposal = {v: "x" * 10_000 for v in VOLUMES}
    _, coverage = fit_proposal(proposal, budget_chars=budget)
    assert _included_total(coverage) == budget  # all volumes are long, so it's fully used


def test_truncation_is_marked_in_the_text_the_model_sees():
    fitted, coverage = fit_proposal({"technical": "A" * 3000}, budget_chars=1000)
    assert fitted["technical"].startswith("A" * 1000)
    assert "volume truncated by CIOS: 1,000 of 3,000 characters included" in fitted["technical"]
    assert coverage["technical"] == {"chars": 3000, "included": 1000, "truncated": True}


def test_unknown_keys_are_ignored_and_none_is_empty():
    fitted, coverage = fit_proposal({"technical": None, "appendix": "zzz"}, budget_chars=100)
    assert set(fitted) == set(VOLUMES)
    assert fitted["technical"] == ""
    assert "zzz" not in "".join(fitted.values())


def test_negative_budget_is_rejected():
    with pytest.raises(ValueError):
        fit_proposal({}, budget_chars=-1)


async def test_agent_sends_text_far_beyond_the_old_limits(monkeypatch):
    from cios.agents import award_simulator_agent as mod
    from cios.agents.base import AgentContext

    sent: dict[str, str] = {}

    async def capture(self, system_prompt, user_message, **kwargs):
        sent["message"] = user_message
        return "{}"

    monkeypatch.setattr(mod.AwardSimulatorAgent, "_call_claude", capture)

    technical = "Technical approach sentence. " * 200  # ~5,800 chars; old limit 1,000
    management = "Named program manager. " * 100  # ~2,300 chars; old limit 500
    past = "CPARS Exceptional on a similar effort. " * 50  # ~1,950 chars; old limit 500
    agent = mod.AwardSimulatorAgent()
    out = await agent._execute(
        AgentContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4()),
        opportunity_data={"title": "Demo"},
        proposal_content={
            "technical": technical,
            "management": management,
            "past_performance": past,
            "price": "$1",
        },
    )

    assert technical in sent["message"]
    assert management in sent["message"]
    assert past in sent["message"]
    assert "volume truncated" not in sent["message"]
    assert out["proposal_coverage"]["technical"] == {
        "chars": len(technical),
        "included": len(technical),
        "truncated": False,
    }


def test_api_rejects_an_oversized_proposal():
    from pydantic import ValidationError

    from cios.api.v1.endpoints.award_simulations import MAX_PROPOSAL_CHARS, SimulationCreate

    ok = SimulationCreate(
        opportunity_id=uuid.uuid4(), name="ok", proposal_content={"technical": "x" * 1000}
    )
    assert ok.proposal_content["technical"] == "x" * 1000
    with pytest.raises(ValidationError, match="limit"):
        SimulationCreate(
            opportunity_id=uuid.uuid4(),
            name="too big",
            proposal_content={"technical": "x" * (MAX_PROPOSAL_CHARS + 1)},
        )
