"""NASA rule pack: the Award Simulator rates NASA bids on NASA's scales.

Before this pack existed the simulator's system prompt hardcoded the DoD color
scale and PPIRS past-performance scale for every opportunity, so a NASA
proposal would have been rated "Outstanding/Blue" on a scale its Source
Evaluation Board never uses. The definitions pinned here are the ones NASA
JSC states in Section M.4(d) and M.5 of solicitation 80JSC026R0021 (CLDC
draft RFP, July 2026), implementing NFS 1815.305(a)(3)(A).
"""

from __future__ import annotations

import os
import uuid

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost/test")
os.environ.setdefault("JWT_SECRET", "test_secret_minimum_32_characters_long")
os.environ.setdefault("ENCRYPTION_KEY", "0" * 64)
os.environ.setdefault("ANTHROPIC_API_KEY", "test_key")

from cios.procurement_rules.registry import (  # noqa: E402
    DOD_RATING_FRAMEWORK,
    NASA_RATING_FRAMEWORK,
    RulePackRegistry,
    rating_framework_for,
)


def test_nasa_pack_is_registered():
    registry = RulePackRegistry()
    pack = registry.get("us_federal_nasa")
    assert pack is not None
    assert pack.authority == "NASA"
    assert "us_federal_nasa" in {p["id"] for p in registry.list_packs()}
    names = [f["name"] for f in registry.get_evaluation_factors("us_federal_nasa")]
    assert names == ["Mission Suitability", "Past Performance", "Price"]


@pytest.mark.parametrize(
    "rating",
    [
        "Excellent (91-100",
        "Very Good (71-90)",
        "Good (51-70)",
        "Fair (31-50)",
        "Poor (0-30)",
    ],
)
def test_mission_suitability_scale_matches_section_m(rating):
    assert rating in NASA_RATING_FRAMEWORK


@pytest.mark.parametrize(
    "level", ["Very High", "High", "Moderate", "Low", "Very Low", "Level of Confidence", "Neutral"]
)
def test_past_performance_is_a_confidence_level(level):
    assert level in NASA_RATING_FRAMEWORK


def test_nasa_framework_uses_no_colors_and_no_summary_rating():
    assert "Blue" not in NASA_RATING_FRAMEWORK
    assert 'set "color" to null' in NASA_RATING_FRAMEWORK
    assert "No summary\n   adjectival rating is assigned" in NASA_RATING_FRAMEWORK


@pytest.mark.parametrize(
    ("pack_id", "expected"),
    [
        ("us_federal_nasa", NASA_RATING_FRAMEWORK),
        ("us_federal_far", DOD_RATING_FRAMEWORK),
        ("us_federal_dfars", DOD_RATING_FRAMEWORK),
        # Packs without a framework of their own, and unknown ids, keep the
        # DoD framework the simulator has always used: no behavior change.
        ("state_generic", DOD_RATING_FRAMEWORK),
        ("not-a-pack", DOD_RATING_FRAMEWORK),
        (None, DOD_RATING_FRAMEWORK),
    ],
)
def test_framework_selection(pack_id, expected):
    assert rating_framework_for(pack_id) == expected


def test_output_schema_no_longer_hardcodes_dod_names():
    from cios.agents.award_simulator_agent import build_system_prompt

    nasa = build_system_prompt("us_federal_nasa")
    assert "<Outstanding|Good|Acceptable|Marginal|Unacceptable>" not in nasa
    assert "<<RATING_FRAMEWORK>>" not in nasa
    assert "Excellent (91-100" in nasa
    assert "Blue/Outstanding" not in nasa


@pytest.mark.parametrize(
    ("rule_pack", "present", "absent"),
    [
        ("us_federal_nasa", "Excellent (91-100", "Blue/Outstanding"),
        ("us_federal_far", "Blue/Outstanding", "Excellent (91-100"),
    ],
)
async def test_agent_sends_the_packs_framework(monkeypatch, rule_pack, present, absent):
    from cios.agents import award_simulator_agent as mod
    from cios.agents.base import AgentContext

    sent: dict[str, str] = {}

    async def capture(self, system_prompt, user_message, **kwargs):
        sent["system"] = system_prompt
        return "{}"

    monkeypatch.setattr(mod.AwardSimulatorAgent, "_call_claude", capture)
    await mod.AwardSimulatorAgent()._execute(
        AgentContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), rule_pack=rule_pack),
        opportunity_data={"title": "Demo"},
        proposal_content={"management": "Risk Management Plan text"},
    )
    assert present in sent["system"]
    assert absent not in sent["system"]
