"""Centralized plan entitlements. Keep this mapping aligned with Keycloak's plan claim mapper."""

PLAN_RANK = {"free": 0, "starter": 1, "pro": 2}
FEATURES = {
    "free": {"basic_currency_scores"},
    "starter": {
        "basic_currency_scores",
        "all_currency_scores",
        "macro_history",
        "cot_positioning",
        "pair_comparison",
        "scorecard",
    },
    "pro": {
        "basic_currency_scores",
        "all_currency_scores",
        "macro_history",
        "cot_positioning",
        "pair_comparison",
        "scorecard",
        "trading_journal",
    },
}


def normalize_plan(plan: str | None) -> str:
    value = (plan or "free").lower()
    return value if value in PLAN_RANK else "free"


def has_feature(plan: str | None, feature: str) -> bool:
    return feature in FEATURES[normalize_plan(plan)]
