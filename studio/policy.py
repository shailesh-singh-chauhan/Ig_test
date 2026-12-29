from __future__ import annotations

ALLOWED_PLATFORMS = {
    "Instagram Reels",
    "YouTube Shorts",
    "YouTube long-form",
    "Facebook Reels",
}


def validate_request(topic: str, platforms: list[str], language: str) -> None:
    if not topic or not topic.strip():
        raise ValueError("A non-empty topic is required")
    if not platforms:
        raise ValueError("Select at least one platform")
    unsupported = set(platforms) - ALLOWED_PLATFORMS
    if unsupported:
        raise ValueError(f"Unsupported platforms: {', '.join(sorted(unsupported))}")
    if language not in {"Hindi + English", "Hindi", "English"}:
        raise ValueError("Unsupported content language")


def paid_generation_allowed(*, enabled: bool, approved_budget_usd: float | None,
                            estimated_cost_usd: float) -> bool:
    """Fail closed: a paid generation needs an enabled switch and a known budget."""
    if not enabled or approved_budget_usd is None:
        return False
    if estimated_cost_usd < 0 or approved_budget_usd < 0:
        return False
    return estimated_cost_usd <= approved_budget_usd


def publishing_allowed(*, enabled: bool, quality_passed: bool, owner_approval: bool) -> bool:
    """Autonomous preparation is allowed; public publishing remains explicitly gated."""
    return enabled and quality_passed and owner_approval
