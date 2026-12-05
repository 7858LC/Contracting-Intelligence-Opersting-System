"""Rule pack registry — maps jurisdiction identifiers to rule definitions."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvaluationFactor:
    name: str
    weight: float
    factor_type: str
    description: str
    rating_scale: str = "adjectival"
    is_mandatory: bool = False


@dataclass
class RulePack:
    id: str
    name: str
    jurisdiction: str
    authority: str
    primary_regulation: str
    version: str
    evaluation_factors: list[EvaluationFactor] = field(default_factory=list)
    mandatory_requirements: list[str] = field(default_factory=list)
    evaluation_methodologies: list[str] = field(default_factory=list)
    thresholds: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    # How evaluators rate proposals under this pack, written as the section of
    # the Award Simulator's system prompt that defines the rating scales. Empty
    # means DOD_RATING_FRAMEWORK, the simulator's long-standing default.
    rating_framework: str = ""


DOD_RATING_FRAMEWORK = """EVALUATION FRAMEWORKS YOU IMPLEMENT:

1. FAR 15.305 TRADEOFF PROCESS:
   - Technical/Management Approach
   - Past Performance
   - Price/Cost

2. DOD COLOR/ADJECTIVAL RATINGS (DFARS PGI 215.3):
   - Blue/Outstanding (95-100): Proposal exceeds requirements, very low risk
   - Purple/Good (80-94): Proposal exceeds some requirements, low risk
   - Green/Acceptable (65-79): Proposal meets requirements, moderate risk
   - Yellow/Marginal (40-64): Proposal does not clearly meet requirements, high risk
   - Red/Unacceptable (0-39): Proposal fails to meet requirements, cannot be corrected

3. PAST PERFORMANCE RATINGS (PPIRS):
   - Exceptional (5): Performance significantly exceeds expectations
   - Very Good (4): Performance exceeds expectations
   - Satisfactory (3): Performance meets expectations
   - Marginal (2): Performance does not meet some expectations
   - Unsatisfactory (1): Performance does not meet expectations

4. RISK RATINGS:
   - Low: Little doubt performance will be successful
   - Moderate: Some doubt performance will be successful
   - High: Significant doubt performance will be successful

"""

NASA_RATING_FRAMEWORK = """EVALUATION FRAMEWORK: NASA SOURCE SELECTION
(FAR Part 15 as supplemented by NFS 1815.3)

1. FACTORS: Mission Suitability, Past Performance, and Price (or Cost). The
   solicitation's Section M sets their relative importance and the Mission
   Suitability subfactors and point weights; follow it whenever it is given.

2. MISSION SUITABILITY (NFS 1815.305(a)(3)(A)): every subfactor receives an
   adjectival rating AND a numerical score. Subfactor points are weighted per
   Section M and added into a total Mission Suitability score. No summary
   adjectival rating is assigned to the factor as a whole. No color ratings.
   - Excellent (91-100 percent of the subfactor's points): a comprehensive and
     thorough proposal of exceptional merit with one or more significant
     strengths. No deficiency or significant weakness exists.
   - Very Good (71-90): no deficiency; demonstrates overall competence. One or
     more significant strengths have been found, and strengths outbalance any
     weaknesses that exist.
   - Good (51-70): no deficiency; shows a reasonably sound response. There may
     be strengths or weaknesses, or both. As a whole, weaknesses not offset by
     strengths do not significantly detract from the offeror's response.
   - Fair (31-50): no deficiency; one or more weaknesses. Weaknesses outbalance
     any strengths.
   - Poor (0-30): one or more deficiencies or significant weaknesses that
     demonstrate a lack of overall competence or would require a major proposal
     revision to correct.

3. FINDINGS: identify and document significant strengths, strengths,
   weaknesses, significant weaknesses and deficiencies.
   - Significant strength: greatly enhances the potential for successful
     contract performance.
   - Strength: has some positive impact on successful contract performance.
   - Weakness, significant weakness and deficiency: as defined in FAR 15.001.

4. PAST PERFORMANCE: a level of confidence that the offeror will successfully
   perform, judged from the relevance ("pertinence") and quality of its record:
   Very High, High, Moderate, Low or Very Low Level of Confidence, or Neutral for
   an offeror with no relevant record (evaluated neither favorably nor
   unfavorably).

5. PRICE: price analysis of the Total Evaluated Price (FAR 15.404-1), plus
   cost realism where the solicitation calls for it. Price is not given an
   adjectival rating.

6. RISK: programmatic risk is assessed within each Mission Suitability
   subfactor and shows in its findings and rating, not as a separate color.

IN THE OUTPUT: put the Mission Suitability rating name above in "adjectival"
(for the Past Performance factor, its confidence level); set "color" to null;
give "score" as the percentage of the subfactor's points (0-100) within the
rating's range. Cite the NFS or FAR section and the Section M paragraph for
every finding.

"""


US_FEDERAL_FAR = RulePack(
    id="us_federal_far",
    name="US Federal — Federal Acquisition Regulation",
    jurisdiction="federal",
    authority="GSA / DoD / NASA",
    primary_regulation="48 CFR Parts 1–53",
    version="2024-01",
    evaluation_methodologies=["LPTA", "BEST_VALUE_TRADEOFF", "SOLE_SOURCE"],
    mandatory_requirements=[
        "SAM.gov registration active",
        "NAICS code match",
        "Set-aside eligibility verified",
        "Integrity and ethics certifications",
        "Buy American Act compliance",
    ],
    evaluation_factors=[
        EvaluationFactor("Technical Approach", 0.40, "technical", "FAR 15.305(a)", "DOD_COLOR"),
        EvaluationFactor("Management Approach", 0.20, "management", "FAR 15.305(a)", "DOD_COLOR"),
        EvaluationFactor("Past Performance", 0.20, "past_performance", "FAR 15.305(a)(2)", "PPIRS"),
        EvaluationFactor("Price/Cost", 0.20, "price", "FAR 15.305(a)(1)", "numeric"),
    ],
    thresholds={
        "micro_purchase": 10_000,
        "simplified_acquisition": 250_000,
        "sole_source_competitive": 750_000,
        "full_and_open_competition": 250_000,
    },
    rating_framework=DOD_RATING_FRAMEWORK,
)

US_FEDERAL_DFARS = RulePack(
    id="us_federal_dfars",
    name="US Federal — Defense FAR Supplement",
    jurisdiction="federal_defense",
    authority="DoD",
    primary_regulation="48 CFR Chapter 2",
    version="2024-01",
    evaluation_methodologies=["LPTA", "BEST_VALUE_TRADEOFF", "BEST_VALUE_CONTINUUM"],
    mandatory_requirements=[
        "CMMC level certification (if applicable)",
        "Security clearance (if applicable)",
        "ITAR/EAR compliance",
        "NIST 800-171 compliance",
        "SAM.gov registration",
    ],
    evaluation_factors=[
        EvaluationFactor(
            "Technical/Management Approach", 0.40, "technical", "DFARS 215.3", "DOD_COLOR"
        ),
        EvaluationFactor("Past Performance", 0.30, "past_performance", "DFARS 215.305", "PPIRS"),
        EvaluationFactor("Price", 0.20, "price", "DFARS 215.4", "numeric"),
        EvaluationFactor(
            "Small Business Utilization", 0.10, "small_business", "DFARS 252.219", "DOD_COLOR"
        ),
    ],
    thresholds={
        "commercial_item": 2_000_000,
        "certified_cost_data": 2_000_000,
        "source_selection_board": 10_000_000,
    },
    rating_framework=DOD_RATING_FRAMEWORK,
)

US_FEDERAL_NASA = RulePack(
    id="us_federal_nasa",
    name="US Federal — NASA FAR Supplement",
    jurisdiction="federal",
    authority="NASA",
    primary_regulation="48 CFR Chapter 18 (NFS) with FAR Part 15",
    version="2026-07",
    evaluation_methodologies=["BEST_VALUE_TRADEOFF"],
    mandatory_requirements=[
        "SAM.gov registration active",
        "Proposal acceptable under NFS 1815.305-70 (unacceptable proposals are eliminated)",
    ],
    # Relative weights are illustrative defaults for a common NASA structure
    # (Mission Suitability and Past Performance together about equal to Price;
    # Mission Suitability significantly more important than Past Performance).
    # A solicitation's own Section M overrides them.
    evaluation_factors=[
        EvaluationFactor(
            "Mission Suitability", 0.35, "technical", "NFS 1815.305(a)(3)(A)", "NASA_ADJECTIVAL"
        ),
        EvaluationFactor(
            "Past Performance", 0.15, "past_performance", "FAR 15.305(a)(2)", "NASA_CONFIDENCE"
        ),
        EvaluationFactor("Price", 0.50, "price", "FAR 15.404-1", "numeric"),
    ],
    notes=(
        "Rating definitions as stated in NASA JSC solicitation 80JSC026R0021 (CLDC draft RFP, "
        "July 2026), Section M.4(d) and M.5, implementing NFS 1815.305(a)(3)(A)."
    ),
    rating_framework=NASA_RATING_FRAMEWORK,
)

STATE_GENERIC = RulePack(
    id="state_generic",
    name="State Government — Generic Uniform Procurement",
    jurisdiction="state",
    authority="State Procurement Authority",
    primary_regulation="Uniform Commercial Code / State Procurement Act",
    version="2024-01",
    evaluation_methodologies=["LPTA", "BEST_VALUE", "COMPETITIVE_SEALED_BIDS"],
    mandatory_requirements=[
        "State business registration",
        "Vendor registration in state system",
        "Insurance certificates",
        "Performance bond (construction)",
    ],
    evaluation_factors=[
        EvaluationFactor(
            "Technical Capability", 0.35, "technical", "State procurement code", "numeric"
        ),
        EvaluationFactor("Cost/Price", 0.35, "price", "State procurement code", "numeric"),
        EvaluationFactor(
            "Experience/Past Performance", 0.20, "past_performance", "State code", "numeric"
        ),
        EvaluationFactor(
            "Small/Disadvantaged Business", 0.10, "small_business", "State SBE law", "numeric"
        ),
    ],
    thresholds={
        "informal_quotes": 25_000,
        "formal_rfp": 100_000,
    },
)

EU_PUBLIC_PROCUREMENT = RulePack(
    id="eu_public_procurement",
    name="European Union — Public Procurement Directives",
    jurisdiction="eu",
    authority="European Commission",
    primary_regulation="Directive 2014/24/EU",
    version="2024-01",
    evaluation_methodologies=["MEAT", "LOWEST_PRICE", "OPEN_PROCEDURE", "RESTRICTED_PROCEDURE"],
    mandatory_requirements=[
        "EU business registration",
        "ESPD (European Single Procurement Document)",
        "Tax compliance certificate",
        "Social security compliance",
    ],
    evaluation_factors=[
        EvaluationFactor(
            "Quality/Technical Merit", 0.40, "technical", "Art. 67, Dir. 2014/24/EU", "numeric"
        ),
        EvaluationFactor("Price", 0.30, "price", "Art. 67, Dir. 2014/24/EU", "numeric"),
        EvaluationFactor(
            "Environmental/Social Criteria", 0.20, "sustainability", "Art. 67", "numeric"
        ),
        EvaluationFactor("After-Sales Service", 0.10, "service", "Art. 67", "numeric"),
    ],
    thresholds={
        "below_threshold": 140_000,
        "above_threshold_services": 140_000,
        "above_threshold_works": 5_382_000,
    },
)

WORLD_BANK = RulePack(
    id="world_bank",
    name="World Bank — Procurement Regulations",
    jurisdiction="multilateral",
    authority="World Bank Group",
    primary_regulation="Procurement Regulations for IPF Borrowers (2016, rev. 2020)",
    version="2020-07",
    evaluation_methodologies=["QCBS", "QBS", "LCS", "FBS", "CQS", "DC"],
    mandatory_requirements=[
        "World Bank vendor registration",
        "Country eligibility confirmation",
        "Debarment check",
        "Anti-corruption declaration",
    ],
    evaluation_factors=[
        EvaluationFactor(
            "Technical Proposal", 0.70, "technical", "Sec. IV, WB Proc. Regs.", "numeric_100"
        ),
        EvaluationFactor(
            "Financial Proposal", 0.30, "price", "Sec. IV, WB Proc. Regs.", "numeric_100"
        ),
    ],
    thresholds={
        "shopping": 100_000,
        "ncb": 1_000_000,
        "icb": 1_000_000,
    },
)


class RulePackRegistry:
    _packs: dict[str, RulePack] = {
        "us_federal_far": US_FEDERAL_FAR,
        "us_federal_dfars": US_FEDERAL_DFARS,
        "us_federal_nasa": US_FEDERAL_NASA,
        "state_generic": STATE_GENERIC,
        "eu_public_procurement": EU_PUBLIC_PROCUREMENT,
        "world_bank": WORLD_BANK,
    }

    def get(self, pack_id: str) -> RulePack | None:
        return self._packs.get(pack_id)

    def list_packs(self) -> list[dict]:
        return [
            {"id": p.id, "name": p.name, "jurisdiction": p.jurisdiction, "authority": p.authority}
            for p in self._packs.values()
        ]

    def get_evaluation_factors(self, pack_id: str) -> list[dict]:
        pack = self.get(pack_id)
        if not pack:
            return []
        return [
            {
                "name": f.name,
                "weight": f.weight,
                "type": f.factor_type,
                "description": f.description,
                "rating_scale": f.rating_scale,
                "is_mandatory": f.is_mandatory,
            }
            for f in pack.evaluation_factors
        ]


def rating_framework_for(pack_id: str | None) -> str:
    """The rating-framework prompt section for a rule pack; packs without one,
    and unknown ids, get the DoD framework the simulator always used."""
    pack = RulePackRegistry().get(pack_id or "")
    return (pack.rating_framework if pack else "") or DOD_RATING_FRAMEWORK
