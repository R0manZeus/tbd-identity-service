from app.services.entitlements import has_feature, normalize_plan


def test_plan_features():
    assert normalize_plan(None) == "free"
    assert has_feature("pro", "trading_journal")
    assert not has_feature("starter", "trading_journal")
    assert has_feature("starter", "cot_positioning")
