# MA Crossover Strategy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first strategy layer — abstract `Strategy` interface + `MACrossover` (20/50 EMA crossover) — and prove the full path OHLCV → Signal → RiskManager → Order → PaperBroker → Fill with one integration test.

**Architecture:** `src/algo1/strategy/` mirrors `brokers/` (ABC + concrete). `Strategy.on_bar(ohlcv: pd.DataFrame) -> Signal | None` is sync pure logic, stateless full-window (recompute EMA each call — anti look-ahead by construction). `MACrossover` emits a `Signal` only on a fresh EMA crossover bar; stop loss = fixed % from entry. `strategy/` depends only on `core/` (one-way layering). No orchestrator class (caller wires the chain in the integration test).

**Tech Stack:** Python 3.11, pandas (`ewm(span, adjust=False)`), `decimal.Decimal` for ALL monetary values (float only for indicator values), Pydantic v2 models from `core/`, pytest + pytest-asyncio (auto mode), ruff, mypy strict. **Always run tests with `make test`** — not `uv run pytest` directly (iCloud path with spaces breaks the editable install; the Makefile sets `PYTHONPATH=src`). `make typecheck` checks `src/algo1` only (tests are not type-checked).

**Spec:** `docs/superpowers/specs/2026-05-19-ma-crossover-strategy-design.md` (approved, incl. Profit Considerations).

---

## File Map

| Action | Path | Responsibility |
|--------|------|----------------|
| Create | `src/algo1/strategy/__init__.py` | Package init, re-export `Strategy`, `MACrossover` |
| Create | `src/algo1/strategy/base.py` | Abstract `Strategy` (ABC) — `on_bar` contract |
| Create | `src/algo1/strategy/ma_crossover.py` | `MACrossover` — construction, validation, signal logic |
| Create | `tests/unit/test_strategy_base.py` | `Strategy` ABC behaviour |
| Create | `tests/unit/test_ma_crossover.py` | `MACrossover` unit tests (10 cases from spec) |
| Create | `tests/integration/test_strategy_to_broker.py` | End-to-end Signal → Risk → PaperBroker → Fill |
| Create | `tests/fixtures/__init__.py` | OHLCV builders (`ohlcv_from_closes`, `golden_cross_df`, `death_cross_df`) — currently empty |
| Modify | `tests/conftest.py` | Add `golden_cross_ohlcv` / `death_cross_ohlcv` fixtures |

---

## Task 1: Strategy ABC + package scaffold

**Files:**
- Create: `src/algo1/strategy/__init__.py`
- Create: `src/algo1/strategy/base.py`
- Create: `tests/unit/test_strategy_base.py`

- [ ] **Step 1: Write the failing test**

  Create `tests/unit/test_strategy_base.py`:

  ```python
  import pandas as pd
  import pytest

  from algo1.strategy.base import Strategy


  def test_strategy_cannot_be_instantiated_directly() -> None:
      with pytest.raises(TypeError):
          Strategy()  # type: ignore[abstract]


  def test_subclass_without_on_bar_cannot_instantiate() -> None:
      class Incomplete(Strategy):
          pass

      with pytest.raises(TypeError):
          Incomplete()  # type: ignore[abstract]


  def test_subclass_with_on_bar_instantiates_and_returns_none() -> None:
      class NullStrategy(Strategy):
          def on_bar(self, ohlcv: pd.DataFrame) -> None:
              return None

      strat = NullStrategy()
      assert strat.on_bar(pd.DataFrame({"close": [1.0, 2.0]})) is None
  ```

- [ ] **Step 2: Run the test to verify it fails**

  Run: `make test ARGS="tests/unit/test_strategy_base.py -v"`
  Expected: FAIL — `ModuleNotFoundError: No module named 'algo1.strategy'`

- [ ] **Step 3: Create the abstract base**

  Create `src/algo1/strategy/base.py`:

  ```python
  from __future__ import annotations

  from abc import ABC, abstractmethod

  import pandas as pd

  from ..core.models import Signal


  class Strategy(ABC):
      """
      Abstract interface for all strategies.

      `on_bar` is called once per CLOSED bar. The caller must pass an OHLCV
      DataFrame whose last row is the most recent CLOSED bar — never a
      still-forming bar. This makes look-ahead bias impossible by construction.
      """

      @abstractmethod
      def on_bar(self, ohlcv: pd.DataFrame) -> Signal | None:
          """Return a Signal if there is a setup on the last bar, else None."""
          ...
  ```

- [ ] **Step 4: Create the package init**

  Create `src/algo1/strategy/__init__.py`:

  ```python
  from .base import Strategy

  __all__ = ["Strategy"]
  ```

- [ ] **Step 5: Run the test to verify it passes**

  Run: `make test ARGS="tests/unit/test_strategy_base.py -v"`
  Expected: PASS — 3 tests

- [ ] **Step 6: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors

- [ ] **Step 7: Commit**

  ```bash
  git add src/algo1/strategy/__init__.py src/algo1/strategy/base.py tests/unit/test_strategy_base.py
  git commit -m "feat(strategy): add abstract Strategy interface"
  ```

---

## Task 2: MACrossover construction + validation

**Files:**
- Create: `src/algo1/strategy/ma_crossover.py`
- Modify: `src/algo1/strategy/__init__.py`
- Create: `tests/unit/test_ma_crossover.py`

- [ ] **Step 1: Write the failing tests**

  Create `tests/unit/test_ma_crossover.py`:

  ```python
  from decimal import Decimal

  import pytest

  from algo1.core.types import Timeframe
  from algo1.strategy.ma_crossover import MACrossover


  def _mc(**kwargs: object) -> MACrossover:
      params: dict[str, object] = {
          "symbol": "BTC-PERP",
          "timeframe": Timeframe.H1,
          "strategy_id": "ma_cross_test",
      }
      params.update(kwargs)
      return MACrossover(**params)  # type: ignore[arg-type]


  def test_construction_sets_defaults() -> None:
      mc = _mc()
      assert mc.symbol == "BTC-PERP"
      assert mc.timeframe == Timeframe.H1
      assert mc.strategy_id == "ma_cross_test"
      assert mc.fast_period == 20
      assert mc.slow_period == 50
      assert mc.stop_loss_pct == Decimal("0.02")


  def test_construction_accepts_custom_params() -> None:
      mc = _mc(fast_period=5, slow_period=13, stop_loss_pct=Decimal("0.05"))
      assert mc.fast_period == 5
      assert mc.slow_period == 13
      assert mc.stop_loss_pct == Decimal("0.05")


  def test_fast_must_be_less_than_slow() -> None:
      with pytest.raises(ValueError, match="fast_period"):
          _mc(fast_period=50, slow_period=50)
      with pytest.raises(ValueError, match="fast_period"):
          _mc(fast_period=60, slow_period=50)


  def test_periods_must_be_positive() -> None:
      with pytest.raises(ValueError, match="fast_period"):
          _mc(fast_period=0, slow_period=50)


  def test_stop_loss_pct_must_be_in_open_unit_interval() -> None:
      with pytest.raises(ValueError, match="stop_loss_pct"):
          _mc(stop_loss_pct=Decimal("0"))
      with pytest.raises(ValueError, match="stop_loss_pct"):
          _mc(stop_loss_pct=Decimal("1"))
  ```

- [ ] **Step 2: Run the tests to verify they fail**

  Run: `make test ARGS="tests/unit/test_ma_crossover.py -v"`
  Expected: FAIL — `ModuleNotFoundError: No module named 'algo1.strategy.ma_crossover'`

- [ ] **Step 3: Create `MACrossover` with construction + validation**

  Create `src/algo1/strategy/ma_crossover.py`:

  ```python
  from __future__ import annotations

  from decimal import Decimal

  import pandas as pd

  from ..core.models import Signal
  from ..core.types import Symbol, Timeframe
  from .base import Strategy


  class MACrossover(Strategy):
      """
      EMA fast/slow crossover. Stop-and-reverse: LONG on golden cross,
      SHORT on death cross. Emits a Signal ONLY on the crossover bar
      (a fresh transition), never every bar the condition holds.

      Stop loss is a fixed percentage from entry. Take profit is unused
      (exit happens via the opposite crossover).
      """

      def __init__(
          self,
          symbol: Symbol,
          timeframe: Timeframe,
          strategy_id: str,
          fast_period: int = 20,
          slow_period: int = 50,
          stop_loss_pct: Decimal = Decimal("0.02"),
      ) -> None:
          if not (0 < fast_period < slow_period):
              raise ValueError(
                  f"fast_period must be > 0 and < slow_period "
                  f"(got fast_period={fast_period}, slow_period={slow_period})"
              )
          if not (Decimal(0) < stop_loss_pct < Decimal(1)):
              raise ValueError(
                  f"stop_loss_pct must be in (0, 1), got {stop_loss_pct}"
              )

          self.symbol = symbol
          self.timeframe = timeframe
          self.strategy_id = strategy_id
          self.fast_period = fast_period
          self.slow_period = slow_period
          self.stop_loss_pct = stop_loss_pct

      def on_bar(self, ohlcv: pd.DataFrame) -> Signal | None:
          # Real signal logic added in Task 3.
          return None
  ```

- [ ] **Step 4: Re-export from the package init**

  Replace `src/algo1/strategy/__init__.py` with:

  ```python
  from .base import Strategy
  from .ma_crossover import MACrossover

  __all__ = ["MACrossover", "Strategy"]
  ```

- [ ] **Step 5: Run the tests to verify they pass**

  Run: `make test ARGS="tests/unit/test_ma_crossover.py -v"`
  Expected: PASS — 5 tests

- [ ] **Step 6: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors

- [ ] **Step 7: Commit**

  ```bash
  git add src/algo1/strategy/ma_crossover.py src/algo1/strategy/__init__.py tests/unit/test_ma_crossover.py
  git commit -m "feat(strategy): add MACrossover construction + param validation"
  ```

---

## Task 3: `on_bar` signal logic + behaviour tests

**Files:**
- Create: `tests/fixtures/__init__.py` (currently empty)
- Modify: `tests/conftest.py` — add cross fixtures
- Modify: `src/algo1/strategy/ma_crossover.py` — implement real `on_bar`
- Modify: `tests/unit/test_ma_crossover.py` — add behaviour tests

- [ ] **Step 1: Create the shared OHLCV builders**

  Create `tests/fixtures/__init__.py`:

  ```python
  from __future__ import annotations

  import numpy as np
  import pandas as pd

  FAST_PERIOD = 20
  SLOW_PERIOD = 50


  def ohlcv_from_closes(closes: np.ndarray) -> pd.DataFrame:
      """Build an OHLCV DataFrame from a close series (OHLC all = close)."""
      idx = pd.date_range("2026-01-01", periods=len(closes), freq="h")
      c = pd.Series(closes, index=idx, dtype="float64")
      return pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)


  def golden_cross_df() -> pd.DataFrame:
      """OHLCV sliced so the LAST bar is exactly a 20/50 EMA golden cross."""
      closes = np.concatenate([np.linspace(100, 50, 60), np.linspace(50, 130, 60)])
      df = ohlcv_from_closes(closes)
      fast = df["close"].ewm(span=FAST_PERIOD, adjust=False).mean()
      slow = df["close"].ewm(span=SLOW_PERIOD, adjust=False).mean()
      cross = (fast > slow) & (fast.shift(1) <= slow.shift(1))
      arr = cross.to_numpy()
      assert arr.any(), "fixture must contain a golden cross"
      pos = int(arr.argmax())
      return df.iloc[: pos + 1]


  def death_cross_df() -> pd.DataFrame:
      """OHLCV sliced so the LAST bar is exactly a 20/50 EMA death cross."""
      closes = np.concatenate([np.linspace(50, 130, 60), np.linspace(130, 50, 60)])
      df = ohlcv_from_closes(closes)
      fast = df["close"].ewm(span=FAST_PERIOD, adjust=False).mean()
      slow = df["close"].ewm(span=SLOW_PERIOD, adjust=False).mean()
      cross = (fast < slow) & (fast.shift(1) >= slow.shift(1))
      arr = cross.to_numpy()
      assert arr.any(), "fixture must contain a death cross"
      pos = int(arr.argmax())
      return df.iloc[: pos + 1]
  ```

- [ ] **Step 2: Add fixtures to conftest**

  Append to `tests/conftest.py` (keep the existing `paper_broker` fixture):

  ```python
  import pandas as pd

  from tests.fixtures import death_cross_df, golden_cross_df


  @pytest.fixture
  def golden_cross_ohlcv() -> pd.DataFrame:
      return golden_cross_df()


  @pytest.fixture
  def death_cross_ohlcv() -> pd.DataFrame:
      return death_cross_df()
  ```

- [ ] **Step 3: Write the failing behaviour tests**

  Append to `tests/unit/test_ma_crossover.py` (add the imports at the top of the file alongside the existing ones):

  ```python
  import numpy as np
  import pandas as pd

  from algo1.core.types import Side
  from tests.fixtures import ohlcv_from_closes


  # ── on_bar: warmup / no-signal ────────────────────────────────────────────────


  def test_on_bar_returns_none_during_warmup() -> None:
      mc = _mc()
      df = ohlcv_from_closes(np.linspace(100, 110, 30))  # 30 < slow_period + 1
      assert mc.on_bar(df) is None


  def test_on_bar_returns_none_on_flat_market() -> None:
      mc = _mc()
      df = ohlcv_from_closes(np.full(120, 100.0))  # constant price, no crossover
      assert mc.on_bar(df) is None


  def test_on_bar_returns_none_when_already_crossed() -> None:
      # Cross happens early in the rise; last bar is far past it (no fresh transition)
      mc = _mc()
      closes = np.concatenate([np.linspace(100, 50, 60), np.linspace(50, 130, 80)])
      df = ohlcv_from_closes(closes)
      assert mc.on_bar(df) is None


  # ── on_bar: golden cross → LONG ───────────────────────────────────────────────


  def test_on_bar_golden_cross_emits_long(golden_cross_ohlcv: pd.DataFrame) -> None:
      mc = _mc()
      signal = mc.on_bar(golden_cross_ohlcv)
      assert signal is not None
      assert signal.side == Side.LONG
      assert signal.symbol == "BTC-PERP"
      assert signal.timeframe == Timeframe.H1
      assert signal.strategy_id == "ma_cross_test"
      assert signal.take_profit_price is None
      entry = Decimal(str(float(golden_cross_ohlcv["close"].iloc[-1])))
      assert signal.stop_loss_price == entry * (Decimal(1) - Decimal("0.02"))
      assert signal.stop_loss_price < entry


  def test_on_bar_signal_timestamp_is_last_bar(golden_cross_ohlcv: pd.DataFrame) -> None:
      mc = _mc()
      signal = mc.on_bar(golden_cross_ohlcv)
      assert signal is not None
      expected = pd.Timestamp(golden_cross_ohlcv.index[-1]).to_pydatetime()
      assert signal.timestamp == expected


  # ── on_bar: death cross → SHORT ───────────────────────────────────────────────


  def test_on_bar_death_cross_emits_short(death_cross_ohlcv: pd.DataFrame) -> None:
      mc = _mc()
      signal = mc.on_bar(death_cross_ohlcv)
      assert signal is not None
      assert signal.side == Side.SHORT
      entry = Decimal(str(float(death_cross_ohlcv["close"].iloc[-1])))
      assert signal.stop_loss_price == entry * (Decimal(1) + Decimal("0.02"))
      assert signal.stop_loss_price > entry


  # ── on_bar: custom params honoured ────────────────────────────────────────────


  def test_on_bar_custom_stop_loss_pct(golden_cross_ohlcv: pd.DataFrame) -> None:
      mc = _mc(stop_loss_pct=Decimal("0.05"))
      signal = mc.on_bar(golden_cross_ohlcv)
      assert signal is not None
      entry = Decimal(str(float(golden_cross_ohlcv["close"].iloc[-1])))
      assert signal.stop_loss_price == entry * (Decimal(1) - Decimal("0.05"))
  ```

- [ ] **Step 4: Run the tests to verify they fail**

  Run: `make test ARGS="tests/unit/test_ma_crossover.py -v"`
  Expected: FAIL — golden/death/timestamp tests fail because `on_bar` still returns `None` (warmup/flat/already-crossed tests already pass)

- [ ] **Step 5: Implement the real `on_bar`**

  In `src/algo1/strategy/ma_crossover.py`, replace the placeholder `on_bar` body with:

  ```python
      def on_bar(self, ohlcv: pd.DataFrame) -> Signal | None:
          # Need the current bar plus the previous one to detect a transition.
          if len(ohlcv) < self.slow_period + 1:
              return None

          close = ohlcv["close"]
          fast = close.ewm(span=self.fast_period, adjust=False).mean()
          slow = close.ewm(span=self.slow_period, adjust=False).mean()

          fast_prev = float(fast.iloc[-2])
          fast_now = float(fast.iloc[-1])
          slow_prev = float(slow.iloc[-2])
          slow_now = float(slow.iloc[-1])

          if fast_prev <= slow_prev and fast_now > slow_now:
              side = Side.LONG
          elif fast_prev >= slow_prev and fast_now < slow_now:
              side = Side.SHORT
          else:
              return None

          entry_price = Decimal(str(float(close.iloc[-1])))
          if side == Side.LONG:
              stop_loss_price = entry_price * (Decimal(1) - self.stop_loss_pct)
              note = f"golden cross {self.fast_period}/{self.slow_period} EMA"
          else:
              stop_loss_price = entry_price * (Decimal(1) + self.stop_loss_pct)
              note = f"death cross {self.fast_period}/{self.slow_period} EMA"

          timestamp = pd.Timestamp(ohlcv.index[-1]).to_pydatetime()

          return Signal(
              symbol=self.symbol,
              side=side,
              timestamp=timestamp,
              strategy_id=self.strategy_id,
              timeframe=self.timeframe,
              stop_loss_price=stop_loss_price,
              take_profit_price=None,
              notes=note,
          )
  ```

  Add `Side` to the existing `core.types` import line so it reads:

  ```python
  from ..core.types import Side, Symbol, Timeframe
  ```

- [ ] **Step 6: Run the tests to verify they pass**

  Run: `make test ARGS="tests/unit/test_ma_crossover.py tests/unit/test_strategy_base.py -v"`
  Expected: PASS — all `MACrossover` tests (5 construction + 7 behaviour) and 3 base tests

- [ ] **Step 7: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors.
  Contingency: if mypy reports pandas-related `Any`/return errors for `ma_crossover.py`, add this exact block to `pyproject.toml` and re-run:

  ```toml
  [[tool.mypy.overrides]]
  module = "algo1.strategy.ma_crossover"
  warn_return_any = false
  ```

- [ ] **Step 8: Commit**

  ```bash
  git add src/algo1/strategy/ma_crossover.py tests/unit/test_ma_crossover.py tests/conftest.py tests/fixtures/__init__.py pyproject.toml
  git commit -m "feat(strategy): implement MACrossover on_bar EMA crossover logic"
  ```

---

## Task 4: End-to-end integration test

**Files:**
- Create: `tests/integration/test_strategy_to_broker.py`

- [ ] **Step 1: Write the failing integration test**

  Create `tests/integration/test_strategy_to_broker.py`:

  ```python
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
      assert result.fills[0].quantity == qty
      assert result.fills[0].symbol == "BTC-PERP"
      positions = await broker.get_open_positions()
      assert len(positions) == 1
      assert positions[0].side == Side.LONG
  ```

- [ ] **Step 2: Run the test to verify it fails first, then passes**

  Run: `make test ARGS="tests/integration/test_strategy_to_broker.py -v"`
  Expected: PASS (all components from Tasks 1–3 already exist). If it FAILS, the failure is a real integration bug — debug with `superpowers:systematic-debugging`, do not weaken the assertions.

- [ ] **Step 3: Run the full suite**

  Run: `make test`
  Expected: all tests PASS — 47 previous + 3 base + 12 ma_crossover + 1 integration

- [ ] **Step 4: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors

- [ ] **Step 5: Commit**

  ```bash
  git add tests/integration/test_strategy_to_broker.py
  git commit -m "test(strategy): add end-to-end Signal->Risk->PaperBroker->Fill integration test"
  ```

---

## Self-Review

**Spec coverage:**
- [x] `Strategy` ABC — Task 1
- [x] `MACrossover` construction + validation (`fast<slow`, `stop_pct` in (0,1)) — Task 2
- [x] D1 stateless full-window `on_bar` — Task 3 (recompute EMA each call)
- [x] D2 EMA `ewm(span, adjust=False)` — Task 3
- [x] D3 stop loss fixed % from entry, Decimal, LONG vs SHORT — Task 3 + tests
- [x] D4 signal on transition only (golden/death), else None — Task 3 + anti-spam test
- [x] D5 warmup `len < slow+1 → None` — Task 3 + warmup test
- [x] D6 `take_profit_price = None` — Task 3 + assertion
- [x] Signal metadata (symbol/timeframe/strategy_id/timestamp from last bar) — Task 3 tests
- [x] Tension #1 (caller supplies entry = last close) — Task 4 step 2
- [x] Tension #2 (LONG/SHORT only, stop-and-reverse) — encoded in `on_bar`; no FLAT
- [x] Unit test matrix (10 cases) — Tasks 2–3
- [x] Integration test full chain in mandated call order — Task 4
- [x] Gate: `make test` green, `make lint && make typecheck` clean — every task

**Placeholder scan:** No TBD/TODO. The Task 2 `on_bar` returning `None` is an explicit, tested intermediate state (TDD), replaced with full code in Task 3 — not a placeholder.

**Type consistency:** `Strategy.on_bar(ohlcv: pd.DataFrame) -> Signal | None` is identical in `base.py`, `ma_crossover.py`, and all tests. `MACrossover(symbol, timeframe, strategy_id, fast_period=20, slow_period=50, stop_loss_pct=Decimal("0.02"))` consistent across Tasks 2–4. `position_size(entry_price, stop_loss_price, equity)` and `validate_order(order)` match the existing `RiskManager` API (verified against `src/algo1/risk/manager.py`). `PaperBroker.update_price` then `await place_order` matches `src/algo1/brokers/paper.py`.

**Out of scope (per spec):** orchestrator class, FLAT/exit signal, max-notional cap, streaming EMA — none introduced.
