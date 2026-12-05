"""Demo-tenant seeder against a real, migrated Postgres.

Proves the three properties a demo seeder has to have to be safe to run
against production: it produces a tenant a real owner can log into and see
populated through the real HTTP + RLS stack; rerunning it never duplicates
anything; and it refuses to touch a real tenant whose slug collides.
"""

from __future__ import annotations

import random
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient

from cios.demo.profile import DemoProfile, load_profile
from cios.demo.seeder import DEMO_MARKER, DemoSeedError, seed_reference_data

SAMPLE = Path(__file__).parents[2] / "scripts" / "demo_profiles" / "sample_fictional.json"
PASSWORD = "DemoSeedTest123!"


def _ip() -> dict:
    return {
        "X-Forwarded-For": f"10.{random.randint(0, 255)}.{random.randint(0, 255)}."
        f"{random.randint(1, 254)}"
    }


def _unique_profile() -> DemoProfile:
    """Tests share one database, so give each its own slug and owner."""
    profile = load_profile(SAMPLE)
    suffix = uuid.uuid4().hex[:8]
    profile.tenant.slug = f"demo-seed-test-{suffix}"
    profile.owner.email = f"demo-seed-{suffix}@example.com"
    return profile


async def _login(client: AsyncClient, email: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}, headers=_ip()
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_seeded_tenant_is_visible_to_its_owner_through_the_api(client: AsyncClient):
    profile = _unique_profile()
    report = await seed_reference_data(profile, PASSWORD)

    assert report.tenant_created
    assert report.created["opportunities"] == 2
    assert report.created["award_simulations"] == 1
    # 2 opportunity analyses + 1 bid decision + 1 simulation, none run yet.
    assert sorted(j.kind for j in report.ai_jobs) == [
        "award_simulation",
        "bid_decision",
        "opportunity_analysis",
        "opportunity_analysis",
    ]

    headers = await _login(client, profile.owner.email)

    opps = await client.get("/api/v1/opportunities", headers=headers)
    assert opps.status_code == 200, opps.text
    assert {o["solicitation_number"] for o in opps.json()["items"]} == {
        "SAMPLE-RFP-0001",
        "SAMPLE-RFQ-0002",
    }

    sims = await client.get("/api/v1/award-simulations", headers=headers)
    assert sims.status_code == 200, sims.text
    [sim] = sims.json()["items"]
    assert sim["name"] == "Recompete red team v1 (sample)"
    assert sim["status"] == "queued"

    onboarding = await client.get("/api/v1/onboarding/status", headers=headers)
    assert onboarding.status_code == 200, onboarding.text
    assert onboarding.json()["completion_percentage"] == 100


async def test_rerun_updates_in_place_and_never_duplicates():
    profile = _unique_profile()
    first = await seed_reference_data(profile, PASSWORD)

    profile.opportunities[0].title = "Renamed on second run"
    second = await seed_reference_data(profile, None)  # None keeps the password

    assert second.tenant_id == first.tenant_id
    assert second.owner_user_id == first.owner_user_id
    assert not second.tenant_created
    assert sum(second.created.values()) == 0
    assert second.updated["opportunities"] == 2

    from sqlalchemy import func, select, text

    from cios.core.database import async_session_factory
    from cios.models.award_simulation import AwardSimulation
    from cios.models.bid_decision import BidDecision
    from cios.models.opportunity import Opportunity

    async with async_session_factory() as db:
        await db.execute(
            text("SELECT set_config('app.current_tenant', :t, true)"),
            {"t": str(first.tenant_id)},
        )
        for model, expected in ((Opportunity, 2), (BidDecision, 1), (AwardSimulation, 1)):
            count = (
                await db.execute(
                    select(func.count())
                    .select_from(model)
                    .where(model.tenant_id == first.tenant_id)
                )
            ).scalar_one()
            assert count == expected, model.__tablename__
        titles = (
            (
                await db.execute(
                    select(Opportunity.title).where(Opportunity.tenant_id == first.tenant_id)
                )
            )
            .scalars()
            .all()
        )
        assert "Renamed on second run" in titles


async def test_refuses_to_overwrite_a_real_tenant(client: AsyncClient):
    suffix = uuid.uuid4().hex[:8]
    slug = f"real-co-{suffix}"
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"real-{suffix}@example.com",
            "password": "RealCompany123!",
            "full_name": "Real Owner",
            "company_name": f"Real Co {suffix}",
            "company_slug": slug,
        },
        headers=_ip(),
    )
    assert resp.status_code in (200, 201), resp.text

    profile = _unique_profile()
    profile.tenant.slug = slug
    with pytest.raises(DemoSeedError, match="non-demo tenant"):
        await seed_reference_data(profile, PASSWORD)

    from sqlalchemy import select

    from cios.core.database import async_session_factory
    from cios.models.tenant import Tenant

    async with async_session_factory() as db:
        tenant = (await db.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one()
        assert not (tenant.settings or {}).get(DEMO_MARKER)
        assert tenant.name == f"Real Co {suffix}"


async def test_creating_an_owner_requires_a_password():
    with pytest.raises(DemoSeedError, match="password"):
        await seed_reference_data(_unique_profile(), None)


def test_onboarding_steps_match_the_endpoint():
    from cios.api.v1.endpoints import onboarding
    from cios.demo import seeder

    assert seeder.ONBOARDING_STEPS == onboarding.ONBOARDING_STEPS
