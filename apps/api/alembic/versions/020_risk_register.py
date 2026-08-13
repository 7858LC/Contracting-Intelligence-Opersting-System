"""020 — Risk Register & Continuous Risk Management Engine schema.

Implements the register of record specified by CLD-RMP-0001 §4-5,
Appendix C-D: risk_records (identification/classification/analysis/
handling/tracking/extensibility blocks) and risk_audit_log (§5.2's
immutable change trail — no updated_at/soft-delete, rows are append-only).

Revision ID: 020_risk_register
Revises: 019_opportunity_analyzed_at
Create Date: 2026-08-13
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "020_risk_register"
down_revision = "019_opportunity_analyzed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "risk_records",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            onupdate=sa.text("now()"),
            nullable=False,
        ),
        # Identification
        sa.Column("risk_id", sa.String(32), nullable=False),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("risk_statement", sa.Text, nullable=False),
        sa.Column("identified_by", sa.String(256), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("owner_name", sa.String(256), nullable=False),
        sa.Column("ipt_domain", sa.String(64), nullable=False),
        # Classification
        sa.Column("primary_type", sa.String(32), nullable=False),
        sa.Column("enterprise_dimension", sa.String(32), nullable=False),
        sa.Column("wbs_ims_linkage", sa.String(128), nullable=True),
        sa.Column("cascade_flag", sa.Boolean, nullable=False, server_default="false"),
        # Analysis
        sa.Column("likelihood", sa.Integer, nullable=True),
        sa.Column("consequence_safety", sa.Integer, nullable=True),
        sa.Column("consequence_technical", sa.Integer, nullable=True),
        sa.Column("consequence_cost", sa.Integer, nullable=True),
        sa.Column("consequence_schedule", sa.Integer, nullable=True),
        sa.Column("reported_consequence_category", sa.String(16), nullable=True),
        sa.Column("reported_consequence_value", sa.Integer, nullable=True),
        sa.Column("score", sa.Integer, nullable=True),
        sa.Column("band", sa.String(8), nullable=False, server_default="watch"),
        sa.Column("score_history", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("uncertainty_characterization", sa.Text, nullable=True),
        sa.Column("assumption_dependency", sa.Text, nullable=True),
        sa.Column("quantitative_analysis_reference", sa.String(512), nullable=True),
        # Handling
        sa.Column("strategy", sa.String(16), nullable=True),
        sa.Column("mitigation_plan", sa.Text, nullable=True),
        sa.Column("mitigation_tasks", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("predicted_post_mitigation_score", sa.Integer, nullable=True),
        sa.Column("fallback_action", sa.Text, nullable=True),
        sa.Column("fallback_initiation_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fallback_initiated", sa.Boolean, nullable=False, server_default="false"),
        # Acceptance / closure
        sa.Column("accepted_by", sa.String(256), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acceptance_rationale", sa.Text, nullable=True),
        sa.Column("monitoring_trigger", sa.Text, nullable=True),
        sa.Column("reopen_condition", sa.Text, nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closure_evidence", sa.Text, nullable=True),
        # Problem conversion
        sa.Column("is_problem", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("problem_owner", sa.String(256), nullable=True),
        sa.Column("corrective_action_plan", sa.Text, nullable=True),
        sa.Column("problem_converted_at", sa.DateTime(timezone=True), nullable=True),
        # Tracking
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column("triggers_and_thresholds", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column(
            "last_update_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_stale", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("requires_escalation", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("escalation_reasons", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("propagation_domains", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("nasa_action_required", sa.Boolean, nullable=False, server_default="false"),
        sa.Column(
            "cost_impact_exceeds_threshold", sa.Boolean, nullable=False, server_default="false"
        ),
        sa.Column("schedule_float_consumed_pct", sa.Integer, nullable=True),
        sa.Column("top_risk_override", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("is_top_risk", sa.Boolean, nullable=False, server_default="false"),
        # Extensibility
        sa.Column("predecessor_risk_id", sa.String(32), nullable=True),
        sa.Column("successor_risk_id", sa.String(32), nullable=True),
        sa.Column(
            "phase_persistence", sa.String(32), nullable=False, server_default="phase_01_only"
        ),
        sa.UniqueConstraint("tenant_id", "risk_id", name="uq_risk_record_tenant_risk_id"),
    )
    # Standalone single-column indexes, one per mapped_column(index=True) in
    # the model (TenantMixin.tenant_id, RiskRecord.status) — distinct from
    # the composite indexes below, and required for `alembic check` to see
    # no drift.
    op.create_index("ix_risk_records_tenant_id", "risk_records", ["tenant_id"])
    op.create_index("ix_risk_records_status", "risk_records", ["status"])
    op.create_index("idx_risk_record_tenant_status", "risk_records", ["tenant_id", "status"])
    op.create_index("idx_risk_record_tenant_band", "risk_records", ["tenant_id", "band"])
    op.create_index("idx_risk_record_tenant_top_risk", "risk_records", ["tenant_id", "is_top_risk"])
    op.create_index(
        "idx_risk_record_tenant_escalation", "risk_records", ["tenant_id", "requires_escalation"]
    )
    op.execute("ALTER TABLE risk_records ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE risk_records FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY risk_records_tenant_isolation ON risk_records
            USING (tenant_id::text = current_setting('app.current_tenant', true))
    """)

    op.create_table(
        "risk_audit_log",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("risk_record_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_name", sa.String(64), nullable=False),
        sa.Column("prior_value", sa.Text, nullable=True),
        sa.Column("new_value", sa.Text, nullable=True),
        sa.Column("changed_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rationale", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["risk_record_id"], ["risk_records.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_risk_audit_log_tenant_id", "risk_audit_log", ["tenant_id"])
    op.create_index("ix_risk_audit_log_risk_record_id", "risk_audit_log", ["risk_record_id"])
    op.create_index("idx_risk_audit_record", "risk_audit_log", ["risk_record_id", "created_at"])
    op.execute("ALTER TABLE risk_audit_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE risk_audit_log FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY risk_audit_log_tenant_isolation ON risk_audit_log
            USING (tenant_id::text = current_setting('app.current_tenant', true))
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS risk_audit_log_tenant_isolation ON risk_audit_log")
    op.drop_table("risk_audit_log")
    op.execute("DROP POLICY IF EXISTS risk_records_tenant_isolation ON risk_records")
    op.drop_table("risk_records")
