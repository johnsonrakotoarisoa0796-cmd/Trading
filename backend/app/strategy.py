from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Sequence


@dataclass(frozen=True)
class Candle:
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class Signal:
    symbol: str
    decision: str
    score: float
    confidence: float
    reasons: tuple[str, ...]
    bars_used: int


def ema(values: Sequence[float], period: int) -> float:
    alpha = 2.0 / (period + 1.0)
    result = values[0]
    for value in values[1:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def rsi(values: Sequence[float], period: int = 14) -> float:
    changes = [b - a for a, b in zip(values[-period - 1:-1], values[-period:])]
    gains = sum(max(x, 0.0) for x in changes) / period
    losses = sum(max(-x, 0.0) for x in changes) / period
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    ratio = gains / losses
    return 100.0 - 100.0 / (1.0 + ratio)


def analyse(symbol: str, candles: Sequence[Candle]) -> Signal:
    """Explainable five-component research ensemble. It never submits orders."""
    if len(candles) < 30:
        return Signal(symbol, "HOLD", 0.0, 0.0, ("insufficient_history",), len(candles))

    closes = [float(c.close) for c in candles]
    if any(not isfinite(v) or v <= 0 for v in closes):
        return Signal(symbol, "HOLD", 0.0, 0.0, ("invalid_price_data",), len(candles))

    reasons: list[str] = []
    components: list[float] = []

    # 1. Trend: EMA 12 versus EMA 26 on the same available history.
    fast = ema(closes[-60:], 12)
    slow = ema(closes[-60:], 26)
    trend = 1.0 if fast > slow else -1.0 if fast < slow else 0.0
    components.append(0.30 * trend)
    reasons.append("ema_trend=" + ("bullish" if trend > 0 else "bearish" if trend < 0 else "flat"))

    # 2. Mean reversion: RSI extremes; neutral between thresholds.
    rsi_value = rsi(closes, 14)
    reversion = 0.5 if rsi_value < 30 else -0.5 if rsi_value > 70 else 0.0
    components.append(0.15 * reversion)
    reasons.append(f"rsi={rsi_value:.1f}")

    # 3. Breakout: close of last completed candle versus previous 20 bars.
    prior = candles[-21:-1]
    last = candles[-1]
    prior_high = max(c.high for c in prior)
    prior_low = min(c.low for c in prior)
    breakout = 1.0 if last.close > prior_high else -1.0 if last.close < prior_low else 0.0
    components.append(0.25 * breakout)
    reasons.append("breakout=" + ("up" if breakout > 0 else "down" if breakout < 0 else "none"))

    # 4. Momentum: ten-bar close-to-close return.
    momentum_return = closes[-1] / closes[-11] - 1.0
    momentum = 1.0 if momentum_return > 0.001 else -1.0 if momentum_return < -0.001 else 0.0
    components.append(0.20 * momentum)
    reasons.append(f"momentum_10={momentum_return:.5f}")

    # 5. Volatility regime: ATR fraction is a filter, not a directional signal.
    ranges = []
    for previous, current in zip(candles[-15:-1], candles[-14:]):
        ranges.append(max(current.high - current.low,
                          abs(current.high - previous.close),
                          abs(current.low - previous.close)))
    atr_fraction = (sum(ranges) / max(1, len(ranges))) / last.close
    if not 0.00005 <= atr_fraction <= 0.02:
        reasons.append("volatility_regime_outside_filter")
        return Signal(symbol, "HOLD", 0.0, 0.0, tuple(reasons), len(candles))
    reasons.append(f"atr_fraction={atr_fraction:.5f}")

    score = max(-1.0, min(1.0, sum(components)))
    decision = "BUY" if score >= 0.35 else "SELL" if score <= -0.35 else "HOLD"
    return Signal(symbol, decision, round(score, 4), round(abs(score), 4),
                  tuple(reasons), len(candles))
