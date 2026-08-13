"""Risk Register Celery tasks — §4.4 staleness sweep.

"A risk with no owner update in 45 days gets automatically flagged stale and
lands on the PRB exception report." This task is what actually walks the
register and sets that flag; nothing else in the system does it on a
schedule (the API layer only clears the flag on a live owner update).
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import structlog
from sqlalchemy import select, text

from cios.tasks import celery_app

log = structlog.get_logger(__name__)


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


@celery_app.task(name="cios.tasks.risk_register.sweep_stale_risks", queue="analysis")
def sweep_stale_risks() -> dict:
    """Celery Beat task: flag risks with no owner update in 45+ days, across
    every active tenant."""
    return _run(_async_sweep_stale_risks())


async def _async_sweep_stale_risks() -> dict:
    from cios.core.database import async_session_factory
    from cios.models.tenant import Tenant

    async with async_session_factory() as db:
        result = await db.execute(select(Tenant.id).where(Tenant.is_active.is_(True)))
        tenant_ids = [row[0] for row in result.fetchall()]

    flagged_total = 0
    for tenant_id in tenant_ids:
        flagged_total += await _sweep_tenant(tenant_id)

    log.info("risk_register_stale_sweep_complete", tenants=len(tenant_ids), flagged=flagged_total)
    return {"tenants_checked": len(tenant_ids), "risks_flagged_stale": flagged_total}


async def _sweep_tenant(tenant_id: uuid.UUID) -> int:
    from cios.core.database import async_session_factory
    from cios.core.risk_scoring import is_stale
    from cios.models.risk_register import RiskRecord

    async with async_session_factory() as db:
        # Celery tasks run outside the request dependency chain that sets
        # this for API routes (core/dependencies.py's get_current_user) —
        # nothing sets tenant context here unless this does it explicitly.
        await db.execute(
            text("SELECT set_config('app.current_tenant', :tenant_id, false)"),
            {"tenant_id": str(tenant_id)},
        )

        result = await db.execute(
            select(RiskRecord).where(
                RiskRecord.tenant_id == tenant_id,
                RiskRecord.status.notin_(["closed", "accepted"]),
                RiskRecord.is_stale.is_(False),
            )
        )
        risks = result.scalars().all()

        flagged = 0
        for risk in risks:
            if is_stale(risk.last_update_at):
                risk.is_stale = True
                flagged += 1

        if flagged:
            await db.commit()

        return flagged
