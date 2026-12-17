
from app.api.routes.identity import entitlement_response
from app.models.identity import UserProfile


def test_free_profile_receives_free_entitlements():
    profile = UserProfile(
        user_id="user-1",
        plan="free",
        is_admin=False,
    )

    result = entitlement_response(profile)

    assert result["plan"] == "free"
    assert result["is_admin"] is False
    assert "basic_currency_scores" in result["features"]
    assert "trading_journal" not in result["features"]


def test_starter_profile_receives_starter_entitlements():
    profile = UserProfile(
        user_id="user-2",
        plan="starter",
        is_admin=False,
    )

    result = entitlement_response(profile)

    assert result["plan"] == "starter"
    assert result["is_admin"] is False
    assert "cot_positioning" in result["features"]
    assert "trading_journal" not in result["features"]


def test_pro_profile_receives_pro_entitlements():
    profile = UserProfile(
        user_id="user-3",
        plan="pro",
        is_admin=False,
    )

    result = entitlement_response(profile)

    assert result["plan"] == "pro"
    assert "trading_journal" in result["features"]


def test_admin_receives_effective_pro_entitlements():
    profile = UserProfile(
        user_id="admin-1",
        plan="free",
        is_admin=True,
    )

    result = entitlement_response(profile)

    assert result["plan"] == "pro"
    assert result["is_admin"] is True
    assert "trading_journal" in result["features"]
