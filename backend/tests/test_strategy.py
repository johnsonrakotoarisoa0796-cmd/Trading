from app.strategy import Candle, analyse


def make_candles(count=80, trend=0.0002):
    result = []
    price = 1.10
    for index in range(count):
        close = price * (1 + trend)
        result.append(Candle(index + 1, price, close + 0.0002, price - 0.0002, close, 100))
        price = close
    return result


def test_insufficient_history_holds():
    assert analyse("EURUSD", make_candles(10)).decision == "HOLD"


def test_trending_market_returns_explainable_signal():
    signal = analyse("EURUSD", make_candles())
    assert signal.decision in {"BUY", "SELL", "HOLD"}
    assert signal.bars_used == 80
    assert any(reason.startswith("ema_trend=") for reason in signal.reasons)


def test_signal_score_is_bounded():
    signal = analyse("XAUUSD", make_candles())
    assert -1.0 <= signal.score <= 1.0
    assert 0.0 <= signal.confidence <= 1.0
