# Internal Readiness Signals — Forward Work (Not Yet Built)

## The gap

Every signal CIOS currently reasons over is external and solicitation-side.
`EvidenceDocumentType` (`cios/wph/constants.py`) is the full accepted evidence
package — sources sought, RFI, draft/final solicitation, Section L/M, industry
day, Q&A, historical award, incumbent info — and every `SignalCategory` derived
from it (evaluation emphasis, incumbent advantage, schedule pressure, etc.) is
a read on the *opportunity*, not on the *pursuing company*. `ContractorProfile`
carries a static `capabilities` dict and `past_performance` list, but nothing
in the pipeline captures live internal state: team bandwidth right now, how
many other pursuits are already drawing on the same capture team, staffing
bench depth for the specific labor categories this SOW needs, or an honest
internal read on whether "we've done this before" is actually true versus
relationship-flattered.

That gap is exactly what lets relationship bias work on a bid/no-bid room:
the room has strong external signal (the customer trusts us) and zero
structured internal signal (do we actually have the bench to deliver this),
so the external signal fills the vacuum unchallenged.

## Where these signals would reside

Not as `EvidenceDocumentType`/`ExtractedSignal` — those are document-shaped and
solicitation-sourced. Internal readiness is operational state, not a document
to ingest. Proposed home: a new pure-domain dataclass in `cios/wph/schemas.py`
alongside `ExtractedSignal`, e.g. `InternalReadinessSignal`, with a parallel
`SignalCategory`-style enum in `cios/wph/constants.py`
(`TEAM_BANDWIDTH`, `ACTIVE_B_AND_P_LOAD`, `STAFFING_BENCH_DEPTH`,
`INTERNAL_PAST_PERFORMANCE_HONESTY`, `CAPTURE_TEAM_CONFIDENCE`).

Two source types, buildable independently:
1. **Already-collected platform data, no new UI required.** A tenant's own
   in-flight `BidDecision`/`WPHCapturePackage` rows are a proxy for current
   B&P load; existing `CapabilityGapAnalysisRun` history is a proxy for
   capability gaps the tenant has already identified elsewhere. This can be
   computed from data CIOS already stores.
2. **A new explicit input**, later: a short "capture readiness" form tied to
   Gate 0/1 (bench depth for this labor category, honest past-performance
   self-rating, capture-team confidence) — start with (1), add (2) once (1)
   proves the surfacing pattern is useful.

## Where and when it surfaces

Not folded into `WinningProfile.attributes`' weighted average. The codebase
already has precedent for this exact judgment call —
`ShapingRiskFlag`/`VehicleContestabilityFlag`/`TaskOrderFairOpportunityFlag`
are all kept as separate top-level flags on `WinningProfile` specifically so a
"this may not be winnable regardless of proposal quality" read doesn't get
buried inside ordinary evaluation-factor math (see the docstrings on those
classes). Internal readiness is the same category of signal, just pointed
inward: "we may not be ready to chase this regardless of solicitation fit."

Proposed: a new `InternalReadinessFlag` on `WinningProfile`/`Assessment`
(`cios/wph/schemas.py`), feeding `PDQEngine.assess()`'s decisiveness/risk
output the same way `vehicle_contestability` already does today
(`cios/wph/pdq.py`), and surfaced as its own field on `BidDecision`
(`apps/api/cios/models/bid_decision.py` already has a `relationship_score`
column with no internal-readiness sibling) — visible in the Bid/No-Bid Engine
UI (`bid-decision-view.tsx`) next to the existing factor scores.

Timing matters as much as placement: this has to compute and surface at
`create_bid_decision`/Gate 0→1, before B&P commitment — not bolted on later
at capture-package generation, once the pursuit is already funded and the
room has emotional/budget sunk cost pushing toward BID regardless of what the
signal says.

## Status

Not implemented. No model, schema, or endpoint changes yet. This document
exists so the shape of the work is decided before it's built, per the
Winning Profile Hypothesis architecture doc's own separation-of-concerns
precedent.
