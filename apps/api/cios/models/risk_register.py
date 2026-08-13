"""Risk Register & Continuous Risk Management Engine — implements CLD-RMP-0001
(Risk Management Plan, Commercial LEO Destinations Program) §4-5, Appendix C-D.

This is the "risk register of record" the RMP specifies in §4.11/§6.1: a
single configuration-controlled instance of the risk information system,
covering the Identify -> Analyze -> Plan -> Track -> Control lifecycle
(§4.1-4.5), automatic escalation (§4.7), acceptance/closure/problem
conversion (§4.8), and an immutable audit trail (§5.2). Scoring and
escalation logic live in cios/core/risk_scoring.py so the same rule set
governs every write path, not one implementation per call site.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cios.core.database import Base

from .base import TenantMixin, TimestampMixin, UUIDMixin


class RiskPrimaryType(StrEnum):
    """DRD-mandated risk type — Appendix D "Classification" block."""

    SAFETY = "safety"
    TECHNICAL_HARDWARE = "technical_hardware"
    TECHNICAL_SOFTWARE = "technical_software"
    PROGRAMMATIC = "programmatic"
    SUPPORTABILITY = "supportability"
    COST = "cost"
    SCHEDULE = "schedule"


class EnterpriseDimension(StrEnum):
    """§2.5 secondary classification axis — who needs visibility."""

    CERTIFICATION_QUALIFICATION = "certification_qualification"
    TECHNICAL_ENGINEERING = "technical_engineering"
    PROGRAMMATIC_CONTRACTUAL = "programmatic_contractual"
    OPERATIONAL_STRATEGIC = "operational_strategic"
    ENTERPRISE_INTEGRATION = "enterprise_integration"


class HandlingStrategy(StrEnum):
    """§4.3, §4.9 — the standard handling set."""

    MITIGATE = "mitigate"
    AVOID = "avoid"
    TRANSFER = "transfer"
    ACCEPT = "accept"
    DE_SCOPE = "de_scope"


class RiskStatus(StrEnum):
    """Appendix D "Tracking" block."""

    OPEN = "open"
    MITIGATING = "mitigating"
    ACCEPTED = "accepted"
    CLOSED = "closed"
    PROBLEM = "problem"
    WATCH = "watch"


class RiskBand(StrEnum):
    """Appendix C.3 score bands."""

    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"
    WATCH = "watch"


class PhasePersistence(StrEnum):
    """Appendix D "Extensibility" block — §7.1 lineage classification."""

    PHASE_01_ONLY = "phase_01_only"
    PERSISTS_TO_OPERATIONS = "persists_to_operations"
    CERTIFICATION_DEPENDENT = "certification_dependent"


class RiskRecord(Base, UUIDMixin, TimestampMixin, TenantMixin):
    __tablename__ = "risk_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "risk_id", name="uq_risk_record_tenant_risk_id"),
        Index("idx_risk_record_tenant_status", "tenant_id", "status"),
        Index("idx_risk_record_tenant_band", "tenant_id", "band"),
        Index("idx_risk_record_tenant_top_risk", "tenant_id", "is_top_risk"),
        Index("idx_risk_record_tenant_escalation", "tenant_id", "requires_escalation"),
    )

    # ── Identification ───────────────────────────────────────────────────
    risk_id: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    risk_statement: Mapped[str] = mapped_column(Text, nullable=False)
    identified_by: Mapped[str] = mapped_column(String(256), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(256), nullable=False)
    ipt_domain: Mapped[str] = mapped_column(String(64), nullable=False)

    # ── Classification ───────────────────────────────────────────────────
    primary_type: Mapped[str] = mapped_column(String(32), nullable=False)
    enterprise_dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    wbs_ims_linkage: Mapped[str | None] = mapped_column(String(128))
    cascade_flag: Mapped[bool] = mapped_column(Boolean, default=False)

    # ── Analysis (§4.2, Appendix C) ──────────────────────────────────────
    likelihood: Mapped[int | None] = mapped_column(Integer)
    consequence_safety: Mapped[int | None] = mapped_column(Integer)
    consequence_technical: Mapped[int | None] = mapped_column(Integer)
    consequence_cost: Mapped[int | None] = mapped_column(Integer)
    consequence_schedule: Mapped[int | None] = mapped_column(Integer)
    reported_consequence_category: Mapped[str | None] = mapped_column(String(16))
    reported_consequence_value: Mapped[int | None] = mapped_column(Integer)
    score: Mapped[int | None] = mapped_column(Integer)
    band: Mapped[str] = mapped_column(String(8), default=RiskBand.WATCH)
    score_history: Mapped[list] = mapped_column(JSONB, default=list)
    uncertainty_characterization: Mapped[str | None] = mapped_column(Text)
    assumption_dependency: Mapped[str | None] = mapped_column(Text)
    quantitative_analysis_reference: Mapped[str | None] = mapped_column(String(512))

    # ── Handling (§4.3) ───────────────────────────────────────────────────
    strategy: Mapped[str | None] = mapped_column(String(16))
    mitigation_plan: Mapped[str | None] = mapped_column(Text)
    mitigation_tasks: Mapped[list] = mapped_column(JSONB, default=list)
    predicted_post_mitigation_score: Mapped[int | None] = mapped_column(Integer)
    fallback_action: Mapped[str | None] = mapped_column(Text)
    fallback_initiation_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fallback_initiated: Mapped[bool] = mapped_column(Boolean, default=False)

    # ── Acceptance / closure (§4.8) ──────────────────────────────────────
    accepted_by: Mapped[str | None] = mapped_column(String(256))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acceptance_rationale: Mapped[str | None] = mapped_column(Text)
    monitoring_trigger: Mapped[str | None] = mapped_column(Text)
    reopen_condition: Mapped[str | None] = mapped_column(Text)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closure_evidence: Mapped[str | None] = mapped_column(Text)

    # ── Problem conversion (§4.8) ────────────────────────────────────────
    is_problem: Mapped[bool] = mapped_column(Boolean, default=False)
    problem_owner: Mapped[str | None] = mapped_column(String(256))
    corrective_action_plan: Mapped[str | None] = mapped_column(Text)
    problem_converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # ── Tracking (§4.4, §4.7, §4.10) ─────────────────────────────────────
    status: Mapped[str] = mapped_column(String(16), default=RiskStatus.OPEN, index=True)
    triggers_and_thresholds: Mapped[list] = mapped_column(JSONB, default=list)
    last_update_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=text("NOW()"),
    )
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_escalation: Mapped[bool] = mapped_column(Boolean, default=False)
    escalation_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    propagation_domains: Mapped[list] = mapped_column(JSONB, default=list)
    nasa_action_required: Mapped[bool] = mapped_column(Boolean, default=False)
    cost_impact_exceeds_threshold: Mapped[bool] = mapped_column(Boolean, default=False)
    schedule_float_consumed_pct: Mapped[int | None] = mapped_column(Integer)
    top_risk_override: Mapped[bool] = mapped_column(Boolean, default=False)
    is_top_risk: Mapped[bool] = mapped_column(Boolean, default=False)

    # ── Extensibility (§7.1) ─────────────────────────────────────────────
    predecessor_risk_id: Mapped[str | None] = mapped_column(String(32))
    successor_risk_id: Mapped[str | None] = mapped_column(String(32))
    phase_persistence: Mapped[str] = mapped_column(
        String(32), default=PhasePersistence.PHASE_01_ONLY
    )

    audit_entries: Mapped[list["RiskAuditLogEntry"]] = relationship(
        back_populates="risk_record", cascade="all, delete-orphan", lazy="select"
    )


class RiskAuditLogEntry(Base, UUIDMixin, TenantMixin):
    """§5.2 — immutable change log. Never updated or deleted once written;
    every field change on a RiskRecord gets one row here, including the
    prior value, so a future reviewer can reconstruct why a call was
    reasonable given what was known at the time (§7.1)."""

    __tablename__ = "risk_audit_log"
    __table_args__ = (Index("idx_risk_audit_record", "risk_record_id", "created_at"),)

    risk_record_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("risk_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    prior_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    changed_by: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    risk_record: Mapped["RiskRecord"] = relationship(back_populates="audit_entries")
