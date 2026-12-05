"""Demo-tenant profile schema.

A profile is a JSON file describing one demo tenant end to end: the company,
its owner login, its reference data (capabilities, past performance,
competitors, opportunities), and which AI pipelines to run on top of it
(bid/no-bid decisions, award simulations).

Every model forbids unknown keys, so a typo in a hand-edited profile fails
loudly at load time instead of silently seeding a field as empty.

Profiles built from a real company's data must NOT be committed — this repo
is public. Keep them under ``scripts/demo_profiles/private/`` (gitignored)
and pass the path to ``scripts/seed_demo_tenant.py`` at run time.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TenantSpec(_Strict):
    name: str = Field(min_length=1, max_length=256)
    slug: str = Field(min_length=1, max_length=128, pattern=r"^[a-z0-9][a-z0-9-]*$")
    # growth is the lowest tier that unlocks every module the demo walks
    # through (award_simulator, competitive_intel, capabilities, teaming —
    # see cios/core/features.py), so a demo never hits an upgrade wall.
    plan: str = "growth"
    naics_codes: list[str] = []
    small_business_designations: list[str] = []
    annual_revenue_band: str | None = None
    employee_count_band: str | None = None
    cage_code: str | None = Field(default=None, max_length=8)
    sam_unique_id: str | None = Field(default=None, max_length=64)
    primary_jurisdictions: list[str] = ["us_federal"]


class OwnerSpec(_Strict):
    email: str = Field(min_length=3, max_length=256)
    full_name: str = Field(min_length=1, max_length=256)


class CapabilitySpec(_Strict):
    name: str = Field(min_length=1, max_length=256)
    category: str = Field(min_length=1, max_length=64)
    description: str | None = None
    proficiency_level: int | None = Field(default=None, ge=1, le=5)
    maturity_level: str | None = None
    is_certified: bool = False
    certifications: list[str] = []
    naics_codes: list[str] = []
    psc_codes: list[str] = []
    tools_and_technologies: list[str] = []
    team_members_count: int | None = Field(default=None, ge=0)
    last_demonstrated: str | None = None


class PastPerformanceSpec(_Strict):
    # Required (unlike the model) because it is this record's idempotency key.
    contract_number: str = Field(min_length=1, max_length=128)
    contract_title: str = Field(min_length=1, max_length=512)
    customer_name: str = Field(min_length=1, max_length=256)
    customer_agency: str | None = None
    contract_type: str | None = None
    contract_value: float | None = Field(default=None, ge=0)
    period_start: str | None = None
    period_end: str | None = None
    scope_of_work: str | None = None
    key_accomplishments: list[str] = []
    challenges_overcome: list[str] = []
    outcomes: list[str] = []
    cpars_rating: str | None = None
    naics_codes: list[str] = []
    psc_codes: list[str] = []
    prime_or_sub: str = Field(default="prime", pattern=r"^(prime|sub)$")
    teaming_partners: list[str] = []


class CompetitorSpec(_Strict):
    company_name: str = Field(min_length=1, max_length=256)
    cage_code: str | None = Field(default=None, max_length=8)
    naics_codes: list[str] = []
    capabilities_summary: str | None = None
    known_strengths: list[str] = []
    known_weaknesses: list[str] = []
    annual_contract_volume: float | None = Field(default=None, ge=0)
    past_awards: list[dict] = []
    pricing_tendency: str | None = None
    threat_level: str = Field(default="medium", pattern=r"^(low|medium|high|critical)$")
    socioeconomic_statuses: list[str] = []
    certifications: list[str] = []
    notes: str | None = None


class OpportunitySpec(_Strict):
    # Profile-local handle that bid_decisions/simulations reference.
    key: str = Field(min_length=1, max_length=64)
    # Required (unlike the model) because it is this record's idempotency key.
    solicitation_number: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=512)
    description: str | None = None
    agency: str | None = None
    sub_agency: str | None = None
    office: str | None = None
    naics_codes: list[str] = []
    psc_codes: list[str] = []
    set_aside_type: str | None = None
    solicitation_type: str | None = None
    contract_type: str | None = None
    estimated_value_min: float | None = Field(default=None, ge=0)
    estimated_value_max: float | None = Field(default=None, ge=0)
    posted_at: datetime | None = None
    response_deadline: datetime | None = None
    source: str = "sam_gov"
    source_url: str | None = None
    incumbent: str | None = None
    # list[dict], matching OpportunityCreate in api/v1/endpoints/opportunities.py.
    evaluation_criteria: list[dict] = []
    key_requirements: list[dict] = []
    anticipated_competitors: list = []
    pipeline_stage: str = "tracking"
    # Same default as OpportunityCreate; must be a pack id registered in
    # cios/procurement_rules/registry.py (the model's own "us_federal"
    # default is not one).
    procurement_rule_pack: str = Field(
        default="us_federal_far", pattern=r"^us_federal_(far|dfars|nasa)$"
    )


class BidDecisionSpec(_Strict):
    opportunity_key: str
    go_no_go_threshold: float = Field(default=65.0, ge=0, le=100)


class ProposalContent(_Strict):
    # The four keys AwardSimulatorAgent reads (agents/award_simulator_agent.py).
    technical: str = ""
    management: str = ""
    past_performance: str = ""
    price: str = ""


class SimulationSpec(_Strict):
    opportunity_key: str
    name: str = Field(min_length=1, max_length=256)
    evaluation_methodology: str = "BEST_VALUE_TRADEOFF"
    evaluation_factors: list[dict] = []
    proposal_content: ProposalContent = ProposalContent()


class DemoProfile(_Strict):
    tenant: TenantSpec
    owner: OwnerSpec
    capabilities: list[CapabilitySpec] = []
    past_performance: list[PastPerformanceSpec] = []
    competitors: list[CompetitorSpec] = []
    opportunities: list[OpportunitySpec] = []
    bid_decisions: list[BidDecisionSpec] = []
    simulations: list[SimulationSpec] = []

    @model_validator(mode="after")
    def _check_references_and_keys(self) -> DemoProfile:
        def dupes(values: list[str]) -> set[str]:
            seen: set[str] = set()
            repeated: set[str] = set()
            for v in values:
                if v in seen:
                    repeated.add(v)
                seen.add(v)
            return repeated

        checks = {
            "opportunities[].key": [o.key for o in self.opportunities],
            "opportunities[].solicitation_number": [
                o.solicitation_number for o in self.opportunities
            ],
            "capabilities[].name": [c.name for c in self.capabilities],
            "past_performance[].contract_number": [
                p.contract_number for p in self.past_performance
            ],
            "competitors[].company_name": [c.company_name for c in self.competitors],
            "simulations[].name": [s.name for s in self.simulations],
            "bid_decisions[].opportunity_key": [b.opportunity_key for b in self.bid_decisions],
        }
        for field, values in checks.items():
            if d := dupes(values):
                raise ValueError(f"duplicate {field}: {sorted(d)}")

        keys = {o.key for o in self.opportunities}
        refs = [b.opportunity_key for b in self.bid_decisions] + [
            s.opportunity_key for s in self.simulations
        ]
        if missing := sorted(set(refs) - keys):
            raise ValueError(f"unknown opportunity_key reference(s): {missing}")
        return self


def load_profile(path: str | Path) -> DemoProfile:
    return DemoProfile.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
