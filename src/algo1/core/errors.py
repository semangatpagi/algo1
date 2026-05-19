from decimal import Decimal


class AlgoError(Exception):
    """Base exception for all ALGO1 errors."""


# ── Order errors ──────────────────────────────────────────────────────────────

class OrderError(AlgoError):
    """Base for order-related failures."""


class OrderRejectedError(OrderError):
    """Exchange or risk manager rejected the order."""

    def __init__(self, reason: str, symbol: str, size: Decimal) -> None:
        self.reason = reason
        self.symbol = symbol
        self.size = size
        super().__init__(f"OrderRejected [{symbol} ×{size}]: {reason}")


class InsufficientMarginError(OrderError):
    """Account does not have enough margin to place the order."""

    def __init__(self, required: Decimal, available: Decimal, currency: str = "USDT") -> None:
        self.required = required
        self.available = available
        self.currency = currency
        super().__init__(
            f"Insufficient margin: need {required:.2f} {currency}, have {available:.2f} {currency}"
        )


class MissingStopLossError(OrderError):
    """Order has no stop loss — rejected by risk manager."""

    def __init__(self, symbol: str) -> None:
        super().__init__(f"Order for {symbol} has no stop_loss_price — rejected by risk manager")


class DuplicateClientOrderIdError(OrderError):
    """Client order ID already used — indicates a bug in order generation."""

    def __init__(self, client_order_id: str) -> None:
        super().__init__(f"client_order_id already exists: {client_order_id}")


# ── Broker errors ─────────────────────────────────────────────────────────────

class BrokerError(AlgoError):
    """Base for broker/exchange communication failures."""


class BrokerConnectionError(BrokerError):
    """Cannot reach the exchange."""


class BrokerRateLimitError(BrokerError):
    """Rate limit exceeded. Caller should back off."""

    def __init__(self, retry_after_seconds: float | None = None) -> None:
        self.retry_after_seconds = retry_after_seconds
        msg = "Rate limit exceeded"
        if retry_after_seconds is not None:
            msg += f" — retry after {retry_after_seconds:.1f}s"
        super().__init__(msg)


class BrokerTimeoutError(BrokerError):
    """Request timed out. Order state unknown — must reconcile."""

    def __init__(self, client_order_id: str) -> None:
        self.client_order_id = client_order_id
        super().__init__(
            f"Timeout placing order {client_order_id} — state unknown, reconcile before retrying"
        )


# ── Risk errors ───────────────────────────────────────────────────────────────

class RiskCheckFailedError(AlgoError):
    """Risk manager blocked a trade."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"Risk check failed: {reason}")


class MaxDrawdownBreachedError(RiskCheckFailedError):
    """Equity has dropped past the max drawdown threshold."""

    def __init__(self, current_drawdown_pct: Decimal, limit_pct: Decimal) -> None:
        super().__init__(
            f"Max drawdown breached: current={current_drawdown_pct:.2%}, limit={limit_pct:.2%}"
        )
