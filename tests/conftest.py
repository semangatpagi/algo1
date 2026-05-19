from decimal import Decimal

import pytest

from algo1.brokers.paper import PaperBroker


@pytest.fixture
def paper_broker() -> PaperBroker:
    """Standard paper broker seeded with 10,000 USDT and common prices."""
    b = PaperBroker(initial_balance=Decimal("10000"), base_currency="USDT")
    b.update_price("BTC-PERP", Decimal("60000"))
    b.update_price("XAUTUSDT", Decimal("2000"))
    b.update_price("ETH-PERP", Decimal("3000"))
    return b
