from __future__ import annotations

from decimal import Decimal

from algo1.core.errors import (
    InsufficientMarginError,
    MaxDrawdownBreachedError,
    MissingStopLossError,
)
from algo1.core.models import Order


class RiskManager:
    """Enforces risk rules before orders reach a broker."""

    def __init__(
        self,
        initial_equity: Decimal,
        risk_per_trade_pct: Decimal = Decimal("0.01"),
        max_drawdown_pct: Decimal = Decimal("0.10"),
        max_notional_pct: Decimal = Decimal("1.0"),
    ) -> None:
        if initial_equity <= Decimal(0):
            raise ValueError("initial_equity must be positive")
        if not (Decimal(0) < risk_per_trade_pct <= Decimal(1)):
            raise ValueError("risk_per_trade_pct must be in (0, 1]")
        if not (Decimal(0) < max_drawdown_pct <= Decimal(1)):
            raise ValueError("max_drawdown_pct must be in (0, 1]")
        if not (Decimal(0) < max_notional_pct <= Decimal(1)):
            raise ValueError("max_notional_pct must be in (0, 1]")

        self.risk_per_trade_pct = risk_per_trade_pct
        self.max_drawdown_pct = max_drawdown_pct
        self.max_notional_pct = max_notional_pct
        self._peak_equity = initial_equity

    @property
    def peak_equity(self) -> Decimal:
        return self._peak_equity

    def validate_order(self, order: Order) -> None:
        """Raise MissingStopLossError if the order has no stop_loss_price."""
        if order.stop_loss_price is None:
            raise MissingStopLossError(order.symbol)

    def position_size(
        self,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        equity: Decimal,
    ) -> Decimal:
        """Compute quantity so that hitting stop_loss_price loses risk_per_trade_pct × equity.

        Returns quantity in base asset units (e.g. BTC, XAU).
        Caller is responsible for rounding to the instrument's lot size before order submission.
        Raises ValueError if entry_price == stop_loss_price (zero risk distance).
        Raises ValueError if equity is not positive.
        Raises InsufficientMarginError if the computed notional exceeds max_notional_pct × equity.
        """
        if equity <= Decimal(0):
            raise ValueError(f"equity must be positive, got {equity}")
        risk_amount = equity * self.risk_per_trade_pct
        risk_per_unit = abs(entry_price - stop_loss_price)
        if risk_per_unit == Decimal(0):
            raise ValueError(
                f"entry_price == stop_loss_price ({entry_price}) — risk per unit is zero"
            )
        qty = risk_amount / risk_per_unit

        notional = qty * entry_price
        cap = self.max_notional_pct * equity
        if notional > cap:
            # MVP: hardcoded USDT; promote to constructor param when multi-currency is needed.
            raise InsufficientMarginError(
                required=notional,
                available=cap,
                currency="USDT",
            )

        return qty

    def update_equity(self, current_equity: Decimal) -> None:
        """Update peak equity tracker. Raise MaxDrawdownBreachedError if drawdown exceeds limit.

        Call once per equity snapshot — after each fill or bar close.
        """
        if current_equity > self._peak_equity:
            self._peak_equity = current_equity
        drawdown = (self._peak_equity - current_equity) / self._peak_equity
        if drawdown > self.max_drawdown_pct:
            raise MaxDrawdownBreachedError(drawdown, self.max_drawdown_pct)
