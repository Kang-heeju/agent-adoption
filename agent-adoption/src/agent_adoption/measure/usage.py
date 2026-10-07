"""Adding up model usage across calls, for cost tracking."""

from collections.abc import Sequence

from agent_adoption.models import LlmUsage


def total_usage(usages: Sequence[LlmUsage]) -> LlmUsage | None:
    """Sum of `usages` (one model assumed); cost is None if any call's price is unknown."""
    if not usages:
        return None
    costs = [usage.cost_usd for usage in usages]
    return LlmUsage(
        model=usages[0].model,
        calls=sum(usage.calls for usage in usages),
        input_tokens=sum(usage.input_tokens for usage in usages),
        output_tokens=sum(usage.output_tokens for usage in usages),
        cost_usd=None if None in costs else sum(cost for cost in costs if cost is not None),
    )
