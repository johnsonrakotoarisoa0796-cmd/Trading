from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    max_risk_per_trade_pct: float = 0.25
    max_daily_loss_pct: float = 1.0
    max_open_positions_per_symbol: int = 1


def evaluate_risk(*, daily_pnl_pct: float, open_positions_for_symbol: int,
                  requested_risk_pct: float, limits: RiskLimits) -> tuple[bool, str]:
    """Pure risk-check helper; not connected to any order execution in v0.1."""
    if requested_risk_pct <= 0:
        return False, "requested_risk_must_be_positive"
    if requested_risk_pct > limits.max_risk_per_trade_pct:
        return False, "risk_per_trade_limit_exceeded"
    if daily_pnl_pct <= -abs(limits.max_daily_loss_pct):
        return False, "daily_loss_limit_reached"
    if open_positions_for_symbol >= limits.max_open_positions_per_symbol:
        return False, "max_positions_for_symbol_reached"
    return True, "risk_checks_passed"
