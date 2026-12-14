import pytest
from pydantic import ValidationError

from app.api.schemas.identity import AdminProfileUpdate, ProfileUpdate
from app.services.entitlements import has_feature


def test_profile_update_does_not_accept_plan_or_admin():
    with pytest.raises(ValidationError):
        ProfileUpdate(display_name="Alice", plan="pro")


def test_admin_plan_update_contract():
    assert AdminProfileUpdate(plan="pro", display_name="Trader").plan == "pro"


def test_entitlements():
    assert has_feature("pro", "trading_journal") and not has_feature("starter", "trading_journal")
