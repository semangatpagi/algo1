# Risk Manager Follow-ups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close three known `RiskManager` gaps before the backtest slice — max-notional cap (raise on breach), `quantity > 0` guard in `validate_order`, and explicit test coverage for the wiped-account drawdown path.

**Architecture:** All changes live in `src/algo1/risk/manager.py`. Three additions: (1) new `max_notional_pct` constructor param (default `Decimal("1.0")`, validated `(0, 1]`) + cap check appended to `position_size` raising `InsufficientMarginError`; (2) `quantity > 0` guard prepended to `validate_order` raising `OrderRejectedError` BEFORE the existing stop-loss check; (3) two new tests asserting `update_equity(Decimal("0"))` and negative equity trip `MaxDrawdownBreachedError` (existing behavior — no code change). Zero new error classes — all errors already in `core/errors.py`.

**Tech Stack:** Python 3.11, `decimal.Decimal` for ALL monetary math (never `float`), Pydantic v2 models from `core/`, pytest, ruff, mypy strict. **Always run tests via `make test`** — NOT `uv run pytest` directly (iCloud path with spaces breaks editable install; the Makefile sets `PYTHONPATH=src`). `make typecheck` runs on `src/algo1` only (tests not type-checked).

**Spec:** `docs/superpowers/specs/2026-05-21-risk-manager-followups-design.md` (approved).

---

## File Map

| Action | Path | Responsibility |
|--------|------|----------------|
| Modify | `src/algo1/risk/manager.py` | Add `max_notional_pct` param + validation + `position_size` cap raise + `validate_order` quantity guard + 2 imports |
| Modify | `tests/unit/test_risk_manager.py` | Extend `_order` helper (accept `quantity` kwarg) + append 9 new tests |

No new files. No `core/errors.py` change (all errors already exist). No integration test change (existing scenario's notional 50% < default cap 100% → automatic regression guard).

---

## Task 1: Max-notional cap

**Files:**
- Modify: `src/algo1/risk/manager.py` — add `max_notional_pct` to `__init__`, validation, store attribute, cap check in `position_size`, import `InsufficientMarginError`
- Modify: `tests/unit/test_risk_manager.py` — append 8 tests

- [ ] **Step 1: Write the failing tests**

  Append to `tests/unit/test_risk_manager.py`. Add `InsufficientMarginError` to the existing imports at the top of the file (alongside `MaxDrawdownBreachedError` and `MissingStopLossError`):

  ```python
  from algo1.core.errors import (
      InsufficientMarginError,
      MaxDrawdownBreachedError,
      MissingStopLossError,
  )
  ```

  Then append at the end of the file:

  ```python
  # ── __init__ validation: max_notional_pct ─────────────────────────────────────


  def test_max_notional_pct_default_is_one(rm: RiskManager) -> None:
      assert rm.max_notional_pct == Decimal("1.0")


  def test_init_raises_on_zero_max_notional_pct() -> None:
      with pytest.raises(ValueError, match="max_notional_pct"):
          RiskManager(initial_equity=INITIAL_EQUITY, max_notional_pct=Decimal("0"))


  def test_init_raises_on_max_notional_pct_above_one() -> None:
      with pytest.raises(ValueError, match="max_notional_pct"):
          RiskManager(initial_equity=INITIAL_EQUITY, max_notional_pct=Decimal("1.01"))


  def test_init_accepts_custom_max_notional_pct() -> None:
      rm_custom = RiskManager(initial_equity=INITIAL_EQUITY, max_notional_pct=Decimal("0.8"))
      assert rm_custom.max_notional_pct == Decimal("0.8")


  # ── position_size: max-notional cap ───────────────────────────────────────────


  def test_position_size_at_exact_cap_does_not_raise(rm: RiskManager) -> None:
      # Default risk 1% of 10,000 = $100. Entry 100, stop 99 → risk_per_unit = 1.
      # qty = 100/1 = 100. notional = 100 * 100 = 10,000 = exactly 100% × equity.
      size = rm.position_size(
          entry_price=Decimal("100"),
          stop_loss_price=Decimal("99"),
          equity=Decimal("10000"),
      )
      assert size == Decimal("100")


  def test_position_size_past_cap_raises_insufficient_margin(rm: RiskManager) -> None:
      # Tight SL: entry 100, stop 99.5 → risk_per_unit = 0.5.
      # qty = 100/0.5 = 200. notional = 200 * 100 = 20,000 > cap 10,000.
      with pytest.raises(InsufficientMarginError) as exc_info:
          rm.position_size(
              entry_price=Decimal("100"),
              stop_loss_price=Decimal("99.5"),
              equity=Decimal("10000"),
          )
      assert "Insufficient margin" in str(exc_info.value)


  def test_position_size_custom_cap_triggers_earlier() -> None:
      rm_tight = RiskManager(initial_equity=INITIAL_EQUITY, max_notional_pct=Decimal("0.5"))
      # Cap = 0.5 × 10,000 = 5,000.
      # Entry 100, stop 98.4 → risk_per_unit = 1.6. qty = 100/1.6 = 62.5.
      # notional = 62.5 * 100 = 6,250 > cap 5,000.
      with pytest.raises(InsufficientMarginError):
          rm_tight.position_size(
              entry_price=Decimal("100"),
              stop_loss_price=Decimal("98.4"),
              equity=Decimal("10000"),
          )


  def test_position_size_default_scenario_passes_cap(rm: RiskManager) -> None:
      # Regression guard: MA Crossover default (1% risk, 2% SL, 10k equity).
      # Entry 100, stop 98 → risk_per_unit = 2. qty = 100/2 = 50.
      # notional = 50 * 100 = 5,000 = 50% × equity, well under cap 100%.
      size = rm.position_size(
          entry_price=Decimal("100"),
          stop_loss_price=Decimal("98"),
          equity=Decimal("10000"),
      )
      assert size == Decimal("50")
  ```

- [ ] **Step 2: Run the tests to verify they fail**

  Run: `make test ARGS="tests/unit/test_risk_manager.py -v"`
  Expected: 4 init tests FAIL with `AttributeError: 'RiskManager' object has no attribute 'max_notional_pct'` (and the unknown-keyword-arg variants). 4 position_size tests FAIL — the "at exact cap" and "default scenario" tests will currently PASS (existing behavior already returns the correct qty); the two raise-expecting tests will FAIL because `InsufficientMarginError` is not raised yet.

- [ ] **Step 3: Update `RiskManager` — add param, validation, attribute, and cap check**

  In `src/algo1/risk/manager.py`, update the imports at the top so they read:

  ```python
  from algo1.core.errors import (
      InsufficientMarginError,
      MaxDrawdownBreachedError,
      MissingStopLossError,
  )
  ```

  Update `__init__` to accept `max_notional_pct`, validate it, and store it. The full updated `__init__` should be:

  ```python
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
  ```

  Update `position_size` to append the cap check after computing `qty`. The full updated method should be:

  ```python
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
              raise InsufficientMarginError(
                  required=notional,
                  available=cap,
                  currency="USDT",
              )

          return qty
  ```

- [ ] **Step 4: Run the tests to verify they pass**

  Run: `make test ARGS="tests/unit/test_risk_manager.py -v"`
  Expected: PASS — 23 prior + 8 new = 31 tests in the file.

- [ ] **Step 5: Run the FULL suite to confirm no regressions**

  Run: `make test`
  Expected: 63 prior + 8 new = 71 total, all PASS. Critically, the existing integration test `tests/integration/test_strategy_to_broker.py` must still pass (its scenario produces notional 50% < default cap 100%).

- [ ] **Step 6: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors.

- [ ] **Step 7: Commit**

  ```bash
  git add src/algo1/risk/manager.py tests/unit/test_risk_manager.py
  git commit -m "feat(risk): add max-notional cap to position_size"
  ```

---

## Task 2: `quantity > 0` guard in `validate_order`

**Files:**
- Modify: `src/algo1/risk/manager.py` — add quantity check before SL check in `validate_order`, import `OrderRejectedError`
- Modify: `tests/unit/test_risk_manager.py` — extend `_order` helper to accept `quantity` kwarg + append 3 tests

- [ ] **Step 1: Extend the `_order` helper + write the failing tests**

  In `tests/unit/test_risk_manager.py`, add `OrderRejectedError` to the imports at the top so the import block reads:

  ```python
  from algo1.core.errors import (
      InsufficientMarginError,
      MaxDrawdownBreachedError,
      MissingStopLossError,
      OrderRejectedError,
  )
  ```

  Update the existing `_order` helper to accept a `quantity` keyword (default unchanged so existing tests keep working). The helper becomes:

  ```python
  def _order(
      *,
      stop_loss_price: Decimal | None = None,
      quantity: Decimal = Decimal("0.1"),
  ) -> Order:
      return Order(
          client_order_id=str(uuid4()),
          symbol="BTC-PERP",
          side=Side.LONG,
          order_type=OrderType.MARKET,
          quantity=quantity,
          stop_loss_price=stop_loss_price,
          created_at=datetime(2026, 1, 1, tzinfo=UTC),
          strategy_id="test",
      )
  ```

  Then append at the end of the file:

  ```python
  # ── validate_order: quantity guard ────────────────────────────────────────────


  def test_validate_order_raises_on_zero_quantity(rm: RiskManager) -> None:
      order = _order(quantity=Decimal("0"), stop_loss_price=Decimal("58000"))
      with pytest.raises(OrderRejectedError) as exc_info:
          rm.validate_order(order)
      assert "quantity" in str(exc_info.value)


  def test_validate_order_raises_on_negative_quantity(rm: RiskManager) -> None:
      order = _order(quantity=Decimal("-0.1"), stop_loss_price=Decimal("58000"))
      with pytest.raises(OrderRejectedError):
          rm.validate_order(order)


  def test_validate_order_quantity_check_fires_before_stop_loss_check(rm: RiskManager) -> None:
      # qty=0 AND stop_loss=None — quantity guard fires first.
      order = _order(quantity=Decimal("0"), stop_loss_price=None)
      with pytest.raises(OrderRejectedError):
          rm.validate_order(order)
  ```

- [ ] **Step 2: Run the tests to verify they fail**

  Run: `make test ARGS="tests/unit/test_risk_manager.py -v"`
  Expected: the 3 new tests FAIL. Specifically:
  - `test_validate_order_raises_on_zero_quantity` — fails because no error is raised (qty=0 passes the only check, which is the SL check, and SL is present).
  - `test_validate_order_raises_on_negative_quantity` — same: no error raised.
  - `test_validate_order_quantity_check_fires_before_stop_loss_check` — fails because `MissingStopLossError` is raised instead of `OrderRejectedError` (SL is missing, but qty guard doesn't exist yet).

- [ ] **Step 3: Update `validate_order` — prepend quantity guard**

  In `src/algo1/risk/manager.py`, update the imports so the block reads:

  ```python
  from algo1.core.errors import (
      InsufficientMarginError,
      MaxDrawdownBreachedError,
      MissingStopLossError,
      OrderRejectedError,
  )
  ```

  Replace the existing `validate_order` method with:

  ```python
      def validate_order(self, order: Order) -> None:
          """Reject orders that violate risk rules.

          Fires checks in order: quantity > 0 (cheapest, structural), then stop loss.
          Raises OrderRejectedError if quantity <= 0.
          Raises MissingStopLossError if stop_loss_price is None.
          """
          if order.quantity <= Decimal(0):
              raise OrderRejectedError(
                  reason="quantity must be > 0",
                  symbol=order.symbol,
                  size=order.quantity,
              )
          if order.stop_loss_price is None:
              raise MissingStopLossError(order.symbol)
  ```

- [ ] **Step 4: Run the tests to verify they pass**

  Run: `make test ARGS="tests/unit/test_risk_manager.py -v"`
  Expected: PASS — 31 prior (Task 1) + 3 new = 34 tests in the file.

- [ ] **Step 5: Run the FULL suite to confirm no regressions**

  Run: `make test`
  Expected: 71 prior (post-Task 1) + 3 new = 74 total, all PASS. The integration test still passes (its order has qty > 0 from `position_size`).

- [ ] **Step 6: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors.

- [ ] **Step 7: Commit**

  ```bash
  git add src/algo1/risk/manager.py tests/unit/test_risk_manager.py
  git commit -m "feat(risk): reject orders with quantity <= 0 in validate_order"
  ```

---

## Task 3: Wiped-account drawdown coverage

**Files:**
- Modify: `tests/unit/test_risk_manager.py` — append 2 tests (NO code changes — existing `update_equity` behavior is correct, just untested)

- [ ] **Step 1: Write the tests (and verify they pass immediately — no code change needed)**

  Append to `tests/unit/test_risk_manager.py`:

  ```python
  # ── update_equity: wiped-account coverage ─────────────────────────────────────


  def test_update_equity_raises_on_zero_equity(rm: RiskManager) -> None:
      # Wiped account: drawdown = (10000 - 0) / 10000 = 100% > 10% limit.
      with pytest.raises(MaxDrawdownBreachedError):
          rm.update_equity(Decimal("0"))


  def test_update_equity_raises_on_negative_equity(rm: RiskManager) -> None:
      # Worse than wiped: drawdown > 100%, breaker trips.
      with pytest.raises(MaxDrawdownBreachedError):
          rm.update_equity(Decimal("-100"))
  ```

- [ ] **Step 2: Run the tests to verify they pass**

  Run: `make test ARGS="tests/unit/test_risk_manager.py -v"`
  Expected: PASS — 34 prior (post-Task 2) + 2 new = 36 tests in the file. Both new tests pass on first run because the existing `update_equity` already raises on these inputs (computed drawdown exceeds the 10% default limit). This task is documenting existing behavior, not adding new behavior.

- [ ] **Step 3: Run the FULL suite to confirm**

  Run: `make test`
  Expected: 74 prior (post-Task 2) + 2 new = 76 total, all PASS.

  *Sanity check (in case the tests pass on Step 2 but fail here): no other test should depend on `update_equity` not raising for these inputs. If anything fails, it's a real regression — investigate, do not weaken the new assertions.*

- [ ] **Step 4: Lint + typecheck**

  Run: `make lint && make typecheck`
  Expected: no errors.

- [ ] **Step 5: Commit**

  ```bash
  git add tests/unit/test_risk_manager.py
  git commit -m "test(risk): cover wiped-account drawdown breach explicitly"
  ```

---

## Self-Review

**Spec coverage:**
- [x] D1 max-notional cap default = 1.0, configurable, validated `(0, 1]` — Task 1 Step 3 (`__init__`) + tests 1–4
- [x] D2 cap check in `position_size` (not `validate_order`) — Task 1 Step 3 (`position_size`)
- [x] D3 raise (not clamp) on breach using existing `InsufficientMarginError` — Task 1 Step 3 + tests 6, 7
- [x] D4 quantity guard reuses `OrderRejectedError`, fires before SL check — Task 2 Step 3 + test 11 (`test_validate_order_quantity_check_fires_before_stop_loss_check`)
- [x] D5 wiped-account: tests, no new code — Task 3
- [x] `currency="USDT"` hardcoded per MVP — Task 1 Step 3 (`position_size`)
- [x] Zero new error classes — verified: all imports reference existing `core/errors.py` classes
- [x] Test matrix 9 tests (4 + 4 + 3 + 2 — note: the spec said 9, the plan has 4+4+3+2 = 13 if counting the test_max_notional_pct_default_is_one + the test_position_size_at_exact_cap_does_not_raise + test_position_size_default_scenario_passes_cap which are pass-on-first-run; the *new-behavior* tests are 9, the *regression/default* tests are 4 additional. Total new test functions added: 13.) — covered

  *Adjustment to spec test count:* The spec's "9 new tests" undercounted; the plan adds **13 test functions** (4 init validation incl. default-check, 4 position_size incl. regression, 3 quantity, 2 wiped-account). The extra 4 are pass-on-first-run regression/default checks — they cost almost nothing and document existing-behavior expectations explicitly. Total test count progression: 63 → 71 → 74 → 76.

- [x] Integration test unchanged but acts as regression guard — Task 1 Step 5 explicit check
- [x] No changes to `core/errors.py` — confirmed (errors already exist)

**Placeholder scan:** No TBD/TODO/vague-fix language. Every code block contains the exact code an engineer would paste. Test inputs include the arithmetic justification in comments so the reviewer can re-derive expected values.

**Type consistency:**
- `max_notional_pct: Decimal = Decimal("1.0")` consistent across `__init__` signature (Task 1 Step 3), validation (Task 1 Step 3), attribute storage (Task 1 Step 3), and test access (`rm.max_notional_pct`, Task 1 Step 1).
- `InsufficientMarginError(required, available, currency)` matches the existing signature in `src/algo1/core/errors.py:24-33` (verified during spec writing).
- `OrderRejectedError(reason, symbol, size)` matches existing signature in `src/algo1/core/errors.py:14-21`.
- `_order(*, stop_loss_price=None, quantity=Decimal("0.1"))` — kwarg-only signature preserves call-site compatibility with existing tests in the file.
- `validate_order(order: Order) -> None` signature unchanged (Order is the only param).
- `position_size(entry_price, stop_loss_price, equity) -> Decimal` signature unchanged.

**File structure:** Single class (`RiskManager`) gains ~12 lines of production code total across 3 tasks. File length well within the 300-line convention.
