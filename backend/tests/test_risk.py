from app.risk import RiskLimits, evaluate_risk


def test_risk_below_limit_is_accepted():
    ok, reason = evaluate_risk(daily_pnl_pct=0, open_positions_for_symbol=0,
        requested_risk_pct=0.2, limits=RiskLimits())
    assert ok and reason == "risk_checks_passed"


def test_excess_risk_is_rejected():
    ok, reason = evaluate_risk(daily_pnl_pct=0, open_positions_for_symbol=0,
        requested_risk_pct=0.5, limits=RiskLimits())
    assert not ok and reason == "risk_per_trade_limit_exceeded"


def test_daily_loss_limit_is_rejected():
    ok, reason = evaluate_risk(daily_pnl_pct=-1, open_positions_for_symbol=0,
        requested_risk_pct=0.1, limits=RiskLimits())
    assert not ok and reason == "daily_loss_limit_reached"
