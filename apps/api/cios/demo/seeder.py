"""Seed (or refresh) a demo tenant from a DemoProfile.

Two phases, deliberately separate:

1. ``seed_reference_data`` — one short transaction that upserts the tenant,
   its owner login, and every reference row (capabilities, past performance,
   competitors, opportunities), plus the pending bid-decision and simulation
   rows the AI phase fills in. No network calls; safe to rerun.
2. ``run_ai_pipelines`` — runs the REAL product pipelines (the same
   ``_run_async`` bodies the Celery tasks execute) so every score and finding
   in the demo is genuine model output, never hand-written. Each pipeline
   manages its own short-lived sessions — see tasks/analysis.py for why a
   session must never span a Claude call.

Idempotency: every row is keyed on a natural key (tenant slug, owner email,
capability name, contract number, competitor name, solicitation number,
simulation name), so rerunning updates in place instead of duplicating.
Completed AI results are kept unless ``rerun=True``.

Safety: a tenant is only ever touched if it carries the demo marker in
``Tenant.settings`` — an existing real tenant whose slug collides with a
profile's slug is refused, never overwritten.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from cios.core.database import async_session_factory
from cios.core.security import hash_password
from cios.demo.profile import DemoProfile
from cios.models.award_simulation import AwardSimulation
from cios.models.bid_decision import BidDecision
from cios.models.capability import Capability
from cios.models.competitor import Competitor
from cios.models.opportunity import Opportunity
from cios.models.past_performance import PastPerformance
from cios.models.tenant import Tenant, TenantMember

log = structlog.get_logger(__name__)

DEMO_MARKER = "demo_seed"

# Mirrors api/v1/endpoints/onboarding.py's ONBOARDING_STEPS. Imported rather
# than copied would pull the whole FastAPI router in; the integration test
# asserts the two lists stay equal.
ONBOARDING_STEPS = [
    "company_profile",
    "naics_codes",
    "past_performance",
    "capabilities",
    "certifications",
    "teaming_partners",
    "competitors",
    "preferences",
]


class DemoSeedError(Exception):
    """Raised when seeding would be unsafe or the input is unusable."""


@dataclass
class AIJob:
    kind: str  # "opportunity_analysis" | "bid_decision" | "award_simulation"
    label: str
    row_id: uuid.UUID
    proposal_content: dict[str, str] | None = None


@dataclass
class SeedReport:
    tenant_id: uuid.UUID
    owner_user_id: uuid.UUID
    tenant_created: bool
    created: Counter = field(default_factory=Counter)
    updated: Counter = field(default_factory=Counter)
    ai_jobs: list[AIJob] = field(default_factory=list)
    ai_results: list[tuple[str, str, str]] = field(default_factory=list)


def _aware(value: Any) -> Any:
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


async def _set_tenant(db: AsyncSession, tenant_id: uuid.UUID) -> None:
    # Transaction-local (is_local=true): every RLS-scoped statement below runs
    # inside this one transaction, and nothing leaks onto a pooled connection.
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(tenant_id)},
    )


async def _upsert(
    db: AsyncSession,
    model: type,
    tenant_id: uuid.UUID,
    key_field: str,
    values: dict[str, Any],
    report: SeedReport,
    extra_where: tuple = (),
) -> Any:
    key_col = getattr(model, key_field)
    row = (
        await db.execute(
            select(model).where(
                model.tenant_id == tenant_id, key_col == values[key_field], *extra_where
            )
        )
    ).scalar_one_or_none()
    values = {k: _aware(v) for k, v in values.items()}
    if row is None:
        row = model(tenant_id=tenant_id, **values)
        db.add(row)
        report.created[model.__tablename__] += 1
    else:
        for k, v in values.items():
            setattr(row, k, v)
        report.updated[model.__tablename__] += 1
    await db.flush()
    return row


async def seed_reference_data(
    profile: DemoProfile,
    owner_password: str | None,
    *,
    rerun_ai: bool = False,
) -> SeedReport:
    """Upsert everything except AI output, in one transaction."""
    t = profile.tenant
    async with async_session_factory() as db:
        tenant = (
            await db.execute(select(Tenant).where(Tenant.slug == t.slug))
        ).scalar_one_or_none()

        tenant_created = tenant is None
        if tenant is not None and not (tenant.settings or {}).get(DEMO_MARKER):
            raise DemoSeedError(
                f"Tenant slug '{t.slug}' already belongs to a non-demo tenant "
                f"(id={tenant.id}). Refusing to overwrite it — choose another slug."
            )

        tenant_fields = t.model_dump()
        if tenant is None:
            tenant = Tenant(**tenant_fields, settings={DEMO_MARKER: True})
            db.add(tenant)
        else:
            for k, v in tenant_fields.items():
                setattr(tenant, k, v)
            tenant.settings = {**(tenant.settings or {}), DEMO_MARKER: True}
        # A demo must open on the dashboard, not the onboarding wizard.
        tenant.onboarding_completed_steps = list(ONBOARDING_STEPS)
        tenant.onboarding_completed_at = tenant.onboarding_completed_at or datetime.now(UTC)
        tenant.is_active = True
        await db.flush()
        await _set_tenant(db, tenant.id)

        email = profile.owner.email.lower()  # auth lowercases every email it stores
        owner = (
            await db.execute(
                select(TenantMember).where(
                    TenantMember.tenant_id == tenant.id,
                    func.lower(TenantMember.email) == email,
                )
            )
        ).scalar_one_or_none()
        if owner is None:
            if not owner_password or len(owner_password) < 8:
                raise DemoSeedError(
                    "Creating the demo owner needs a password of at least 8 characters."
                )
            owner = TenantMember(
                tenant_id=tenant.id,
                user_id=uuid.uuid4(),
                email=email,
                full_name=profile.owner.full_name,
                password_hash=hash_password(owner_password),
                role="owner",
            )
            db.add(owner)
        else:
            owner.full_name = profile.owner.full_name
            owner.role = "owner"
            owner.is_active = True
            if owner_password:
                owner.password_hash = hash_password(owner_password)
        await db.flush()

        report = SeedReport(
            tenant_id=tenant.id, owner_user_id=owner.user_id, tenant_created=tenant_created
        )

        for c in profile.capabilities:
            await _upsert(db, Capability, tenant.id, "name", c.model_dump(), report)
        for p in profile.past_performance:
            await _upsert(db, PastPerformance, tenant.id, "contract_number", p.model_dump(), report)
        for c in profile.competitors:
            await _upsert(db, Competitor, tenant.id, "company_name", c.model_dump(), report)

        opp_ids: dict[str, uuid.UUID] = {}
        for o in profile.opportunities:
            values = o.model_dump(exclude={"key"})
            opp = await _upsert(db, Opportunity, tenant.id, "solicitation_number", values, report)
            opp_ids[o.key] = opp.id
            if rerun_ai or opp.analyzed_at is None:
                report.ai_jobs.append(AIJob("opportunity_analysis", o.solicitation_number, opp.id))

        for b in profile.bid_decisions:
            opp_id = opp_ids[b.opportunity_key]
            decision = (
                await db.execute(
                    select(BidDecision).where(
                        BidDecision.tenant_id == tenant.id,
                        BidDecision.opportunity_id == opp_id,
                        BidDecision.is_archived.is_(False),
                    )
                )
            ).scalar_one_or_none()
            if decision is None:
                decision = BidDecision(
                    tenant_id=tenant.id,
                    opportunity_id=opp_id,
                    created_by=owner.user_id,
                    go_no_go_threshold=b.go_no_go_threshold,
                )
                db.add(decision)
                report.created["bid_decisions"] += 1
                await db.flush()
            if rerun_ai or decision.recommendation is None:
                report.ai_jobs.append(AIJob("bid_decision", b.opportunity_key, decision.id))

        for s in profile.simulations:
            sim = await _upsert(
                db,
                AwardSimulation,
                tenant.id,
                "name",
                {
                    "name": s.name,
                    "opportunity_id": opp_ids[s.opportunity_key],
                    "evaluation_methodology": s.evaluation_methodology,
                    "evaluation_factors": s.evaluation_factors,
                },
                report,
            )
            if rerun_ai or sim.status != "completed":
                sim.status = "queued"
                report.ai_jobs.append(
                    AIJob("award_simulation", s.name, sim.id, s.proposal_content.model_dump())
                )

        await db.commit()
        return report


async def run_ai_pipelines(
    report: SeedReport,
    on_progress: Callable[[str], None] = lambda _msg: None,
) -> SeedReport:
    """Run each pending job through the real product pipeline, in order:
    opportunity analysis feeds the bid decision, both precede simulation.
    One job failing is recorded and the rest still run."""
    from cios.tasks.analysis import _run_async as run_opportunity_analysis
    from cios.tasks.bid_analysis import _run_async as run_bid_analysis
    from cios.tasks.simulation import _run_simulation_async

    tid, uid = str(report.tenant_id), str(report.owner_user_id)
    order = {"opportunity_analysis": 0, "bid_decision": 1, "award_simulation": 2}

    for job in sorted(report.ai_jobs, key=lambda j: order[j.kind]):
        on_progress(f"{job.kind}: {job.label} ...")
        call: Callable[[], Awaitable[Any]]
        if job.kind == "opportunity_analysis":
            call = lambda j=job: run_opportunity_analysis(tid, uid, str(j.row_id))  # noqa: E731
        elif job.kind == "bid_decision":
            call = lambda j=job: run_bid_analysis(tid, uid, str(j.row_id))  # noqa: E731
        else:
            call = lambda j=job: _run_simulation_async(  # noqa: E731
                tid, uid, str(j.row_id), j.proposal_content or {}
            )
        try:
            result = await call()
            if isinstance(result, dict) and result.get("error"):
                status = f"error: {result['error']}"
            elif isinstance(result, dict):
                status = result.get("status", "ok")
            else:
                status = "ok"
        except Exception as exc:  # recorded, not raised: one bad job must not sink the rest
            log.error("demo_seed_ai_job_failed", kind=job.kind, row_id=str(job.row_id))
            status = f"failed: {type(exc).__name__}: {str(exc)[:200]}"
        report.ai_results.append((job.kind, job.label, status))
        on_progress(f"{job.kind}: {job.label} -> {status}")
    return report
