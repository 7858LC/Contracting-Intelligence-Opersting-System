"""Fit proposal volumes into the Award Simulator's prompt without silently
dropping most of them.

The simulator used to hard-slice its input to 1,000 characters of the
technical volume and 500 each of management and past performance (price was
not limited at all), so ratings were built from roughly one paragraph per
volume while the output presented them as an evaluation of the whole
proposal. This module replaces those fixed slices with one shared character
budget:

- A volume that fits its fair share is included whole; whatever it leaves
  unused is handed to the volumes that need more ("water-filling"), so a
  short price volume never wastes room a long technical volume could use.
- A volume that still has to be cut is cut at its end with an explicit
  marker, so the evaluating model knows it is reading a partial volume.
- A coverage report records, per volume, how much was read. The simulation
  task stores it in the simulation's evidence so a user can see what a score
  was actually based on.
"""

from __future__ import annotations

from typing import TypedDict

# The four volumes AwardSimulatorAgent reads, in the order they appear in the prompt.
VOLUMES: tuple[str, ...] = ("technical", "management", "past_performance", "price")

TRUNCATION_MARKER = (
    "\n[... volume truncated by CIOS: {included:,} of {total:,} characters included. "
    "Evaluate only what is shown and lower confidence accordingly.]"
)


class VolumeCoverage(TypedDict):
    chars: int  # length of the volume as submitted
    included: int  # characters of it that reached the prompt
    truncated: bool


def fit_proposal(
    proposal_content: dict, budget_chars: int
) -> tuple[dict[str, str], dict[str, VolumeCoverage]]:
    """Return (fitted volumes, coverage report) for the four known volumes.

    The sum of the included characters never exceeds ``budget_chars`` (the
    truncation marker text is not counted; it is a few hundred characters at
    most across all volumes). Missing or empty volumes come back as "" with
    ``chars == 0``. Keys other than the four known volumes are ignored, as
    the agent has always ignored them.
    """
    if budget_chars < 0:
        raise ValueError("budget_chars must be >= 0")

    texts = {v: str(proposal_content.get(v) or "") for v in VOLUMES}
    sizes = {v: len(t) for v, t in texts.items()}

    # Water-filling: repeatedly give every still-unsatisfied volume an equal
    # share of what's left; volumes smaller than their share are satisfied in
    # full and return the remainder to the pool.
    allowance = dict.fromkeys(VOLUMES, 0)
    remaining = budget_chars
    unsatisfied = [v for v in VOLUMES if sizes[v] > 0]
    while unsatisfied and remaining > 0:
        share = remaining // len(unsatisfied)
        if share == 0:
            # Fewer characters left than volumes: hand them out one each in order.
            for v in unsatisfied[:remaining]:
                allowance[v] += 1
            remaining = 0
            break
        # Each pass either satisfies at least one volume, or gives every volume
        # a full share, leaving fewer characters than volumes for the
        # share == 0 branch above. Either way the loop ends.
        for v in unsatisfied:
            give = min(sizes[v] - allowance[v], share)
            allowance[v] += give
            remaining -= give
        unsatisfied = [v for v in unsatisfied if allowance[v] < sizes[v]]

    fitted: dict[str, str] = {}
    coverage: dict[str, VolumeCoverage] = {}
    for v in VOLUMES:
        included = allowance[v]
        truncated = included < sizes[v]
        text = texts[v][:included]
        if truncated:
            text += TRUNCATION_MARKER.format(included=included, total=sizes[v])
        fitted[v] = text
        coverage[v] = {"chars": sizes[v], "included": included, "truncated": truncated}
    return fitted, coverage
