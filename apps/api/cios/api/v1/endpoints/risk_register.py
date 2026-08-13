"""Risk Register & Continuous Risk Management Engine — REST API.

Implements the CRM lifecycle from CLD-RMP-0001 §4: Identify (create),
Analyze (score via Appendix C), Plan/Track (patch), Control (accept/close/
convert-to-problem, §4.8), Communicate (dashboard + top-risk view, §4.10).
Every write recomputes score/band/escalation through cios.core.risk_scoring
so there is exactly one scoring rule in force, and every changed field is
recorded in the immutable risk_audit_log (§5.2).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from cios.core.dependencies import DB, AdminAuth, Auth, Pages
from cios.core.risk_scoring import (
    DEFAULT_SCHEDULE_FLOAT_THRESHOLD_PCT,
    EscalationInput,
    evaluate_escalation,
    score_risk,
)
from cios.models.risk_register import (
    EnterpriseDimension,
    HandlingStrategy,
    PhasePersistence,
    RiskAuditLogEntry,
    RiskBand,
    RiskPrimaryType,
    RiskRecord,
)

router = APIRouter()


# ── Pydantic schemas ─────────────────────────────────────────────────────────


class RiskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=256)
    risk_statement: str = Field(..., min_length=1)
    identified_by: str = Field(..., min_length=1, max_length=256)
    source: str = Field(..., min_length=1, max_length=64)
    owner_name: str = Field(..., min_length=1, max_length=256)
    ipt_domain: str = Field(..., min_length=1, max_length=64)
    primary_type: RiskPrimaryType
    enterprise_dimension: EnterpriseDimension
    wbs_ims_linkage: str | None = None
    cascade_flag: bool = False

    @field_validator("risk_statement")
    @classmethod
    def _must_be_condition_consequence(cls, v: str) -> str:
        # §4.1: "Given [condition], there is a possibility that [event], which
        # would result in [consequence]." An unfalsifiable statement can't be
        # tracked to closure with any credibility — the RMO rejects records
        # that fail this construction rather than scoring them as written.
        if "possibility" not in v.lower():
            raise ValueError(
                "Risk statement must follow the mandated condition-consequence "
                "construction: 'Given [condition], there is a possibility that "
                "[event], which would result in [consequence].'"
            )
        return v


class RiskUpdate(BaseModel):
    """Analyze/Plan/Track fields (§4.2-4.4). Status here is restricted to the
    three self-service states — accept/close/convert-to-problem are separate,
    authority-gated endpoints per §3.3's RACI (closure and acceptance require
    accountable-authority approval, not just the risk owner)."""

    title: str | None = None
    owner_name: str | None = None
    ipt_domain: str | None = None
    wbs_ims_linkage: str | None = None
    cascade_flag: bool | None = None
    likelihood: int | None = Field(None, ge=1, le=5)
    consequence_safety: int | None = Field(None, ge=1, le=5)
    consequence_technical: int | None = Field(None, ge=1, le=5)
    consequence_cost: int | None = Field(None, ge=1, le=5)
    consequence_schedule: int | None = Field(None, ge=1, le=5)
    uncertainty_characterization: str | None = None
    assumption_dependency: str | None = None
    quantitative_analysis_reference: str | None = None
    strategy: HandlingStrategy | None = None
    mitigation_plan: str | None = None
    mitigation_tasks: list[dict[str, Any]] | None = None
    predicted_post_mitigation_score: int | None = None
    fallback_action: str | None = None
    fallback_initiation_date: datetime | None = None
    fallback_initiated: bool | None = None
    triggers_and_thresholds: list[str] | None = None
    propagation_domains: list[str] | None = None
    nasa_action_required: bool | None = None
    cost_impact_exceeds_threshold: bool | None = None
    schedule_float_consumed_pct: int | None = Field(None, ge=0, le=100)
    top_risk_override: bool | None = None
    predecessor_risk_id: str | None = None
    successor_risk_id: str | None = None
    phase_persistence: PhasePersistence | None = None
    status: Literal["open", "mitigating", "watch"] | None = None
    rationale: str | None = None


class RiskAcceptRequest(BaseModel):
    accepted_by: str = Field(..., min_length=1, max_length=256)
    acceptance_rationale: str = Field(..., min_length=1)
    monitoring_trigger: str = Field(..., min_length=1)
    reopen_condition: str = Field(..., min_length=1)


class RiskCloseRequest(BaseModel):
    closure_evidence: str = Field(..., min_length=1)


class RiskConvertToProblemRequest(BaseModel):
    problem_owner: str = Field(..., min_length=1, max_length=256)
    corrective_action_plan: str = Field(..., min_length=1)


class RiskResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    risk_id: str
    title: str
    risk_statement: str
    identified_by: str
    source: str
    owner_name: str
    ipt_domain: str
    primary_type: str
    enterprise_dimension: str
    wbs_ims_linkage: str | None
    cascade_flag: bool
    likelihood: int | None
    consequence_safety: int | None
    consequence_technical: int | None
    consequence_cost: int | None
    consequence_schedule: int | None
    reported_consequence_category: str | None
    reported_consequence_value: int | None
    score: int | None
    band: str
    score_history: list
    uncertainty_characterization: str | None
    assumption_dependency: str | None
    quantitative_analysis_reference: str | None
    strategy: str | None
    mitigation_plan: str | None
    mitigation_tasks: list
    predicted_post_mitigation_score: int | None
    fallback_action: str | None
    fallback_initiation_date: datetime | None
    fallback_initiated: bool
    accepted_by: str | None
    accepted_at: datetime | None
    acceptance_rationale: str | None
    monitoring_trigger: str | None
    reopen_condition: str | None
    closed_at: datetime | None
    closure_evidence: str | None
    is_problem: bool
    problem_owner: str | None
    corrective_action_plan: str | None
    problem_converted_at: datetime | None
    status: str
    triggers_and_thresholds: list
    last_update_at: datetime
    is_stale: bool
    requires_escalation: bool
    escalation_reasons: list
    propagation_domains: list
    nasa_action_required: bool
    cost_impact_exceeds_threshold: bool
    schedule_float_consumed_pct: int | None
    top_risk_override: bool
    is_top_risk: bool
    predecessor_risk_id: str | None
    successor_risk_id: str | None
    phase_persistence: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AuditLogEntryResponse(BaseModel):
    id: uuid.UUID
    field_name: str
    prior_value: str | None
    new_value: str | None
    changed_by: uuid.UUID
    rationale: str | None
    created_at: datetime

    class Config:
        from_attributes = True


class TopRiskItem(BaseModel):
    id: uuid.UUID
    risk_id: str
    title: str
    band: str
    score: int | None
    status: str
    primary_type: str
    requires_escalation: bool
    nasa_action_required: bool


class DashboardStats(BaseModel):
    total_risks: int
    band_counts: dict[str, int]
    status_counts: dict[str, int]
    stale_count: int
    escalation_count: int
    problem_count: int
    top_risks: list[TopRiskItem]


class RiskListResponse(BaseModel):
    items: list[RiskResponse]
    total: int
    page: int
    page_size: int


class AuditLogListResponse(BaseModel):
    items: list[AuditLogEntryResponse]
    total: int
    page: int
    page_size: int


# ── Helpers ────────────────────────────────────────────────────────────────


async def _get_risk_or_404(db: DB, risk_record_id: uuid.UUID, tenant_id: uuid.UUID) -> RiskRecord:
    result = await db.execute(
        select(RiskRecord).where(
            RiskRecord.id == risk_record_id,
            RiskRecord.tenant_id == tenant_id,
        )
    )
    risk = result.scalar_one_or_none()
    if not risk:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Risk record not found")
    return risk


async def _generate_risk_id(db: DB, tenant_id: uuid.UUID) -> str:
    """[PRG]-R-[nnnn] per Appendix D. Sequential and human-legible, not a
    UUID, because risk IDs are referenced by humans in review minutes and
    decision records (§5.2) — collisions are guarded by the tenant-scoped
    unique constraint, not by this count being perfectly race-free."""
    result = await db.execute(
        select(func.count()).select_from(RiskRecord).where(RiskRecord.tenant_id == tenant_id)
    )
    n = result.scalar_one()
    return f"RISK-R-{n + 1:04d}"


def _rescore(risk: RiskRecord) -> None:
    likelihood = risk.likelihood
    safety = risk.consequence_safety
    technical = risk.consequence_technical
    cost = risk.consequence_cost
    schedule = risk.consequence_schedule
    if (
        likelihood is None
        or safety is None
        or technical is None
        or cost is None
        or schedule is None
    ):
        risk.reported_consequence_category = None
        risk.reported_consequence_value = None
        risk.score = None
        risk.band = RiskBand.WATCH
        return

    result = score_risk(
        likelihood,
        {"safety": safety, "technical": technical, "cost": cost, "schedule": schedule},
    )
    risk.reported_consequence_category = result.reported_consequence_category
    risk.reported_consequence_value = result.reported_consequence_value
    risk.score = result.score
    risk.band = result.band


def _recompute_escalation_and_top_risk(risk: RiskRecord, prior_bands: tuple[str, ...]) -> None:
    reasons = evaluate_escalation(
        EscalationInput(
            band=risk.band,  # type: ignore[arg-type]
            safety_consequence_value=risk.consequence_safety,
            cascade_flag=risk.cascade_flag,
            nasa_action_required=risk.nasa_action_required,
            propagation_domain_count=len(risk.propagation_domains or []),
            fallback_initiation_date=risk.fallback_initiation_date,
            fallback_initiated=risk.fallback_initiated,
            cost_impact_exceeds_threshold=risk.cost_impact_exceeds_threshold,
            schedule_float_consumed_pct=(
                float(risk.schedule_float_consumed_pct)
                if risk.schedule_float_consumed_pct is not None
                else None
            ),
            schedule_float_threshold_pct=DEFAULT_SCHEDULE_FLOAT_THRESHOLD_PCT,
            prior_bands=prior_bands,  # type: ignore[arg-type]
            status=risk.status,
        )
    )
    risk.requires_escalation = bool(reasons)
    risk.escalation_reasons = reasons

    # §4.10 top-risk designation — system-derived, manually overridable upward
    # only (Appendix D), never downward: top_risk_override can force a risk
    # onto the slate but can't suppress one the criteria already selected.
    criteria_met = (
        risk.band == RiskBand.RED
        or (risk.consequence_safety or 0) >= 4
        or risk.nasa_action_required
        or risk.is_problem
    )
    risk.is_top_risk = criteria_met or risk.top_risk_override


def _append_score_history(risk: RiskRecord, *, changed_by: uuid.UUID) -> None:
    entry = {
        "at": datetime.now(UTC).isoformat(),
        "likelihood": risk.likelihood,
        "consequence": {
            "safety": risk.consequence_safety,
            "technical": risk.consequence_technical,
            "cost": risk.consequence_cost,
            "schedule": risk.consequence_schedule,
        },
        "score": risk.score,
        "band": risk.band,
        "changed_by": str(changed_by),
    }
    # Reassignment, not in-place mutation — SQLAlchemy only detects JSONB
    # column changes on reassignment (same pattern as PIRWatchlist.company_ids).
    risk.score_history = [*risk.score_history, entry]


def _audit(
    db: DB,
    risk: RiskRecord,
    tenant_id: uuid.UUID,
    field_name: str,
    prior_value: Any,
    new_value: Any,
    changed_by: uuid.UUID,
    rationale: str | None,
) -> None:
    db.add(
        RiskAuditLogEntry(
            tenant_id=tenant_id,
            risk_record_id=risk.id,
            field_name=field_name,
            prior_value=str(prior_value) if prior_value is not None else None,
            new_value=str(new_value) if new_value is not None else None,
            changed_by=changed_by,
            rationale=rationale,
            created_at=datetime.now(UTC),
        )
    )


_ANALYSIS_FIELDS = {
    "likelihood",
    "consequence_safety",
    "consequence_technical",
    "consequence_cost",
    "consequence_schedule",
}


# ── Create (Identify, §4.1) ──────────────────────────────────────────────────


@router.post("/risks", response_model=RiskResponse, status_code=status.HTTP_201_CREATED)
async def create_risk(payload: RiskCreate, user: Auth, db: DB) -> RiskRecord:
    risk_id = await _generate_risk_id(db, user.tenant_id)
    risk = RiskRecord(
        tenant_id=user.tenant_id,
        risk_id=risk_id,
        status="open",
        band=RiskBand.WATCH,
        **payload.model_dump(),
    )
    # A cascade-flagged or NASA-action risk escalates immediately on
    # identification (§4.7) — escalation isn't something that waits for the
    # first Analyze pass.
    _recompute_escalation_and_top_risk(risk, prior_bands=())
    db.add(risk)
    try:
        # flush(), not commit(): committing here would end the transaction
        # and return this session's physical connection to the pool, so the
        # very next statement (refresh()) could be handed a *different*
        # connection — one whose Postgres backend never had app.current_tenant
        # set, which RLS then reads as no tenant context and hides the row
        # that was just inserted. Staying inside one open transaction (flush,
        # then refresh, then let get_db()'s outer commit finalize it — same
        # pattern as create_opportunity) keeps it all on one connection.
        await db.flush()
    except IntegrityError:
        # Rare tenant-scoped race on the sequential risk_id (uq_risk_record_
        # tenant_risk_id) — surface as a conflict rather than risk re-issuing
        # a colliding ID against a rolled-back, now-detached ORM object.
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Risk ID assignment conflict, please retry",
        )
    await db.refresh(risk)
    return risk


# ── List / detail ────────────────────────────────────────────────────────────


@router.get("/risks", response_model=RiskListResponse)
async def list_risks(
    user: Auth,
    db: DB,
    pages: Pages,
    status_filter: str | None = Query(None, alias="status"),
    band: str | None = Query(None),
    primary_type: str | None = Query(None),
    cascade_flag: bool | None = Query(None),
    requires_escalation: bool | None = Query(None),
    is_top_risk: bool | None = Query(None),
    is_stale: bool | None = Query(None),
    search: str | None = Query(None),
    sort_by: str = Query("created_at"),
    order: str = Query("desc"),
) -> dict:
    q = select(RiskRecord).where(RiskRecord.tenant_id == user.tenant_id)

    if status_filter:
        q = q.where(RiskRecord.status == status_filter)
    if band:
        q = q.where(RiskRecord.band == band)
    if primary_type:
        q = q.where(RiskRecord.primary_type == primary_type)
    if cascade_flag is not None:
        q = q.where(RiskRecord.cascade_flag.is_(cascade_flag))
    if requires_escalation is not None:
        q = q.where(RiskRecord.requires_escalation.is_(requires_escalation))
    if is_top_risk is not None:
        q = q.where(RiskRecord.is_top_risk.is_(is_top_risk))
    if is_stale is not None:
        q = q.where(RiskRecord.is_stale.is_(is_stale))
    if search:
        q = q.where(
            (RiskRecord.title.ilike(f"%{search}%")) | (RiskRecord.risk_id.ilike(f"%{search}%"))
        )

    sort_col = getattr(RiskRecord, sort_by, RiskRecord.created_at)
    q = q.order_by(sort_col.desc() if order == "desc" else sort_col.asc())

    total_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()
    risks = (await db.execute(q.offset(pages.offset).limit(pages.limit))).scalars().all()

    return {
        "items": [RiskResponse.model_validate(r).model_dump() for r in risks],
        "total": total,
        "page": pages.page,
        "page_size": pages.page_size,
    }


# ── Communicate: dashboard + top-risk slate (§4.10) ──────────────────────────
#
# Declared before /risks/{risk_record_id} below: FastAPI/Starlette matches
# routes in registration order, and a bare {risk_record_id}: uuid.UUID path
# param would otherwise catch "/risks/dashboard" first and 422 trying to
# parse "dashboard" as a UUID instead of ever reaching this handler.


@router.get("/risks/dashboard", response_model=DashboardStats)
async def get_dashboard_stats(user: Auth, db: DB) -> DashboardStats:
    tid = user.tenant_id

    total_result = await db.execute(
        select(func.count()).select_from(RiskRecord).where(RiskRecord.tenant_id == tid)
    )
    total = total_result.scalar_one()

    band_rows = await db.execute(
        select(RiskRecord.band, func.count(RiskRecord.id))
        .where(RiskRecord.tenant_id == tid)
        .group_by(RiskRecord.band)
    )
    band_counts = dict.fromkeys(("red", "yellow", "green", "watch"), 0)
    for b, cnt in band_rows.fetchall():
        band_counts[b] = cnt

    status_rows = await db.execute(
        select(RiskRecord.status, func.count(RiskRecord.id))
        .where(RiskRecord.tenant_id == tid)
        .group_by(RiskRecord.status)
    )
    status_counts: dict[str, int] = {s: cnt for s, cnt in status_rows.fetchall()}

    stale_result = await db.execute(
        select(func.count())
        .select_from(RiskRecord)
        .where(RiskRecord.tenant_id == tid, RiskRecord.is_stale.is_(True))
    )
    escalation_result = await db.execute(
        select(func.count())
        .select_from(RiskRecord)
        .where(RiskRecord.tenant_id == tid, RiskRecord.requires_escalation.is_(True))
    )
    problem_result = await db.execute(
        select(func.count())
        .select_from(RiskRecord)
        .where(RiskRecord.tenant_id == tid, RiskRecord.is_problem.is_(True))
    )

    top_risks_result = await db.execute(
        select(RiskRecord)
        .where(RiskRecord.tenant_id == tid, RiskRecord.is_top_risk.is_(True))
        .order_by(RiskRecord.score.desc().nullslast())
        .limit(10)
    )

    return DashboardStats(
        total_risks=total,
        band_counts=band_counts,
        status_counts=status_counts,
        stale_count=stale_result.scalar_one(),
        escalation_count=escalation_result.scalar_one(),
        problem_count=problem_result.scalar_one(),
        top_risks=[
            TopRiskItem(
                id=r.id,
                risk_id=r.risk_id,
                title=r.title,
                band=r.band,
                score=r.score,
                status=r.status,
                primary_type=r.primary_type,
                requires_escalation=r.requires_escalation,
                nasa_action_required=r.nasa_action_required,
            )
            for r in top_risks_result.scalars().all()
        ],
    )


@router.get("/risks/{risk_record_id}", response_model=RiskResponse)
async def get_risk(risk_record_id: uuid.UUID, user: Auth, db: DB) -> RiskRecord:
    return await _get_risk_or_404(db, risk_record_id, user.tenant_id)


# ── Update (Analyze / Plan / Track, §4.2-4.4) ────────────────────────────────


@router.patch("/risks/{risk_record_id}", response_model=RiskResponse)
async def update_risk(
    risk_record_id: uuid.UUID, payload: RiskUpdate, user: Auth, db: DB
) -> RiskRecord:
    risk = await _get_risk_or_404(db, risk_record_id, user.tenant_id)

    # §4.4: a risk with no owner update in 45 days is auto-flagged stale.
    # Prior bands, oldest exclusion, most-recent-first — needed for the
    # "yellow rising two periods" escalation trigger before we append a new
    # score_history entry below.
    prior_bands = tuple(entry["band"] for entry in reversed(risk.score_history))

    changes = payload.model_dump(exclude_none=True, exclude={"rationale"})
    changed_fields: set[str] = set()
    for field, new_val in changes.items():
        old_val = getattr(risk, field)
        if old_val != new_val:
            _audit(
                db, risk, user.tenant_id, field, old_val, new_val, user.user_id, payload.rationale
            )
            setattr(risk, field, new_val)
            changed_fields.add(field)

    if changed_fields & _ANALYSIS_FIELDS:
        _rescore(risk)
        _append_score_history(risk, changed_by=user.user_id)

    _recompute_escalation_and_top_risk(risk, prior_bands)

    risk.last_update_at = datetime.now(UTC)
    risk.is_stale = False

    # See create_risk's comment: flush (not commit) keeps this on the
    # same connection through the follow-up refresh, so RLS still sees it.
    await db.flush()
    await db.refresh(risk)
    return risk


# ── Control: accept / close / convert-to-problem (§4.8) ─────────────────────


@router.post("/risks/{risk_record_id}/accept", response_model=RiskResponse)
async def accept_risk(
    risk_record_id: uuid.UUID, payload: RiskAcceptRequest, user: AdminAuth, db: DB
) -> RiskRecord:
    risk = await _get_risk_or_404(db, risk_record_id, user.tenant_id)
    if risk.status in ("closed", "problem"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot accept a risk in '{risk.status}' status",
        )

    for field, new_val in payload.model_dump().items():
        _audit(db, risk, user.tenant_id, field, getattr(risk, field), new_val, user.user_id, None)
        setattr(risk, field, new_val)

    risk.status = "accepted"
    risk.accepted_at = datetime.now(UTC)
    risk.last_update_at = datetime.now(UTC)
    risk.is_stale = False

    # See create_risk's comment: flush (not commit) keeps this on the
    # same connection through the follow-up refresh, so RLS still sees it.
    await db.flush()
    await db.refresh(risk)
    return risk


@router.post("/risks/{risk_record_id}/close", response_model=RiskResponse)
async def close_risk(
    risk_record_id: uuid.UUID, payload: RiskCloseRequest, user: AdminAuth, db: DB
) -> RiskRecord:
    risk = await _get_risk_or_404(db, risk_record_id, user.tenant_id)
    if risk.status == "closed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Risk already closed")

    _audit(
        db,
        risk,
        user.tenant_id,
        "closure_evidence",
        None,
        payload.closure_evidence,
        user.user_id,
        None,
    )
    risk.closure_evidence = payload.closure_evidence
    risk.status = "closed"
    risk.closed_at = datetime.now(UTC)
    risk.last_update_at = datetime.now(UTC)
    risk.is_stale = False

    # See create_risk's comment: flush (not commit) keeps this on the
    # same connection through the follow-up refresh, so RLS still sees it.
    await db.flush()
    await db.refresh(risk)
    return risk


@router.post("/risks/{risk_record_id}/convert-to-problem", response_model=RiskResponse)
async def convert_to_problem(
    risk_record_id: uuid.UUID, payload: RiskConvertToProblemRequest, user: AdminAuth, db: DB
) -> RiskRecord:
    risk = await _get_risk_or_404(db, risk_record_id, user.tenant_id)
    if risk.is_problem:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Already converted to a problem"
        )

    # The original risk history and identifier carry forward — this is a
    # status change on the same record, not a new record (§4.8).
    for field, new_val in payload.model_dump().items():
        _audit(db, risk, user.tenant_id, field, getattr(risk, field), new_val, user.user_id, None)
        setattr(risk, field, new_val)

    risk.is_problem = True
    risk.status = "problem"
    risk.problem_converted_at = datetime.now(UTC)
    risk.last_update_at = datetime.now(UTC)
    risk.is_stale = False
    risk.is_top_risk = True  # every problem record is reported (§4.10)

    # See create_risk's comment: flush (not commit) keeps this on the
    # same connection through the follow-up refresh, so RLS still sees it.
    await db.flush()
    await db.refresh(risk)
    return risk


# ── Audit trail ───────────────────────────────────────────────────────────────


@router.get("/risks/{risk_record_id}/audit-log", response_model=AuditLogListResponse)
async def get_risk_audit_log(risk_record_id: uuid.UUID, user: Auth, db: DB, pages: Pages) -> dict:
    await _get_risk_or_404(db, risk_record_id, user.tenant_id)

    q = (
        select(RiskAuditLogEntry)
        .where(
            RiskAuditLogEntry.risk_record_id == risk_record_id,
            RiskAuditLogEntry.tenant_id == user.tenant_id,
        )
        .order_by(RiskAuditLogEntry.created_at.desc())
    )
    total_result = await db.execute(select(func.count()).select_from(q.subquery()))
    total = total_result.scalar_one()
    rows = (await db.execute(q.offset(pages.offset).limit(pages.limit))).scalars().all()

    return {
        "items": [AuditLogEntryResponse.model_validate(r).model_dump() for r in rows],
        "total": total,
        "page": pages.page,
        "page_size": pages.page_size,
    }
