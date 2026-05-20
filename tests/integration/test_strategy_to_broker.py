from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from algo1.brokers.paper import PaperBroker
from algo1.core.models import Order
from algo1.core.types import OrderStatus, OrderType, Side, Timeframe
from algo1.risk.manager import RiskManager
from algo1.strategy.ma_crossover import MACrossover
from tests.fixtures import golden_cross_df


async def test_signal_flows_through_risk_to_filled_order() -> None:
    equity = Decimal("10000")
    df = golden_cross_df()

    strategy = MACrossover(
        symbol="BTC-PERP",
        timeframe=Timeframe.H1,
        strategy_id="ma_cross_e2e",
    )
    rm = RiskManager(initial_equity=equity)
    broker = PaperBroker(initial_balance=equity, base_currency="USDT")

    # 1. Strategy emits a signal
    signal = strategy.on_bar(df)
    assert signal is not None
    assert signal.side == Side.LONG
    assert signal.stop_loss_price is not None

    # 2. Caller supplies entry = last close (Signal has no entry_price — Tension #1)
    entry_price = Decimal(str(float(df["close"].iloc[-1])))
    assert signal.stop_loss_price < entry_price

    # 3. Risk-managed position size, then build the order
    qty = rm.position_size(entry_price, signal.stop_loss_price, equity)
    order = Order(
        client_order_id=str(uuid.uuid4()),
        symbol=signal.symbol,
        side=signal.side,
        order_type=OrderType.MARKET,
        quantity=qty,
        stop_loss_price=signal.stop_loss_price,
        created_at=datetime.now(UTC),
        strategy_id=signal.strategy_id,
    )

    # 4. Risk gate passes (stop loss present)
    rm.validate_order(order)

    # 5. Broker fills the market order
    broker.update_price(signal.symbol, entry_price)
    result = await broker.place_order(order)

    # 6. Full chain proven
    assert result.status == OrderStatus.FILLED
    assert len(result.fills) == 1
    # PaperBroker fills exact quantity; lot-size rounding is caller responsibility
    # (see RiskManager.position_size docstring).
    assert result.fills[0].quantity == qty
    assert result.fills[0].symbol == "BTC-PERP"
    positions = await broker.get_open_positions()
    assert len(positions) == 1
    assert positions[0].side == Side.LONG
    assert positions[0].quantity == qty
