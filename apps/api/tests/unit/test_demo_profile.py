"""Demo-profile validation and AI-pipeline orchestration, no DB.

The profile is hand-edited JSON (often from a real pilot company's data), so
every mistake that would otherwise seed silently wrong data must fail at load
time instead: unknown keys, dangling opportunity references, and duplicate
natural keys (which would make the seeder's upserts collide).
"""

from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError

from cios.demo.profile import DemoProfile, load_profile
from cios.demo.seeder import AIJob, SeedReport, run_ai_pipelines

SAMPLE = Path(__file__).parents[2] / "scripts" / "demo_profiles" / "sample_fictional.json"


@pytest.fixture
def raw() -> dict:
    return json.loads(SAMPLE.read_text())


def test_committed_sample_profile_is_valid() -> None:
    profile = load_profile(SAMPLE)
    assert profile.tenant.plan == "growth"
    assert {s.opportunity_key for s in profile.simulations} <= {
        o.key for o in profile.opportunities
    }


COMMITTED = sorted((SAMPLE.parent).glob("*.json"))


@pytest.mark.parametrize("path", COMMITTED, ids=lambda p: p.name)
def test_every_committed_profile_is_valid_and_visibly_fictional(path: Path) -> None:
    # These files are in a public repo: they must never look like, or be
    # mistaken for, a real company, a real login, or a real solicitation.
    profile = load_profile(path)
    marker = ("(Demo)", "FICTIONAL")
    assert any(m in profile.tenant.name for m in marker)
    assert profile.tenant.slug.startswith("demo-")
    domain = profile.owner.email.rsplit("@", 1)[1]
    assert domain == "example.com" or domain.endswith(".example")
    for c in profile.competitors:
        assert any(m.lower() in c.company_name.lower() for m in ("(demo)", "fictional"))
    for o in profile.opportunities:
        assert o.solicitation_number.startswith(("DEMO-", "SAMPLE-"))
    for p in profile.past_performance:
        assert p.contract_number.startswith(("DEMO-", "SAMPLE-"))


def test_unknown_key_is_rejected(raw: dict) -> None:
    raw["opportunities"][0]["solicitaton_number"] = "typo"
    with pytest.raises(ValidationError, match="solicitaton_number"):
        DemoProfile.model_validate(raw)


def test_dangling_opportunity_reference_is_rejected(raw: dict) -> None:
    raw["simulations"][0]["opportunity_key"] = "does-not-exist"
    with pytest.raises(ValidationError, match="unknown opportunity_key"):
        DemoProfile.model_validate(raw)


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("opportunities", "solicitation_number"),
        ("capabilities", "name"),
        ("past_performance", "contract_number"),
        ("competitors", "company_name"),
    ],
)
def test_duplicate_natural_keys_are_rejected(raw: dict, section: str, field: str) -> None:
    dup = copy.deepcopy(raw[section][0])
    if section == "opportunities":
        dup["key"] = "another-key"
    raw[section].append(dup)
    with pytest.raises(ValidationError, match=f"duplicate {section}"):
        DemoProfile.model_validate(raw)


def test_bad_slug_is_rejected(raw: dict) -> None:
    raw["tenant"]["slug"] = "Has Spaces"
    with pytest.raises(ValidationError):
        DemoProfile.model_validate(raw)


async def test_ai_pipelines_run_in_dependency_order_and_isolate_failures(monkeypatch) -> None:
    import cios.tasks.analysis as analysis
    import cios.tasks.bid_analysis as bid_analysis
    import cios.tasks.simulation as simulation

    calls: list[str] = []

    async def fake_analysis(tid, uid, row_id):
        calls.append("opportunity_analysis")
        raise RuntimeError("Claude timed out")

    async def fake_bid(tid, uid, row_id):
        calls.append("bid_decision")
        return {"status": "completed"}

    async def fake_sim(tid, uid, row_id, proposal):
        calls.append("award_simulation")
        assert proposal == {"technical": "t"}
        return {"status": "completed"}

    monkeypatch.setattr(analysis, "_run_async", fake_analysis)
    monkeypatch.setattr(bid_analysis, "_run_async", fake_bid)
    monkeypatch.setattr(simulation, "_run_simulation_async", fake_sim)

    report = SeedReport(tenant_id=uuid.uuid4(), owner_user_id=uuid.uuid4(), tenant_created=True)
    # Deliberately out of order: the runner must sort them.
    report.ai_jobs = [
        AIJob("award_simulation", "sim", uuid.uuid4(), {"technical": "t"}),
        AIJob("bid_decision", "bid", uuid.uuid4()),
        AIJob("opportunity_analysis", "opp", uuid.uuid4()),
    ]

    await run_ai_pipelines(report)

    assert calls == ["opportunity_analysis", "bid_decision", "award_simulation"]
    statuses = {kind: status for kind, _label, status in report.ai_results}
    assert statuses["opportunity_analysis"].startswith("failed: RuntimeError")
    assert statuses["bid_decision"] == "completed"
    assert statuses["award_simulation"] == "completed"
