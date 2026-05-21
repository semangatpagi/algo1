# RiskManager Follow-ups — Design Spec

> Status: **Approved** (2026-05-21)
> Next: superpowers:writing-plans → implementation
> Slice: close known RiskManager gaps **before** building backtest infrastructure

---

## Goal

Tutup tiga gap yang sudah tercatat sejak slice Risk Manager dan diingatkan ulang
oleh final Opus reviewer slice MA Crossover, dalam satu slice kecil:

1. **Max-notional cap** — cegah `position_size` mengembalikan size yang
   notional-nya melebihi available margin (tight SL + large equity → outsized
   notional).
2. **`quantity > 0` guard** di `validate_order` — reject order dengan qty ≤ 0
   sebelum sampai broker.
3. **Wiped-account behavior coverage** — test eksplisit `update_equity(0)` dan
   negatif (perilaku sudah benar; cuma butuh test).

Slice ini adalah **prerequisite** untuk slice berikutnya (backtest infrastructure).
Final Opus reviewer slice sebelumnya: *"max-notional gap akan kritikal saat backtest
run di historical drawdown dengan 1% risk-per-trade pada aset volatil."* Backtest
tanpa cap = hasil tidak terpercaya.

## Scope

**In scope:**
- Tambah param `max_notional_pct` di `RiskManager.__init__` + validasi pola sama.
- `position_size` raise `InsufficientMarginError` kalau notional komputasi > cap.
- `validate_order` reject qty ≤ 0 dengan `OrderRejectedError` (fire sebelum SL check).
- 9 test baru di `tests/unit/test_risk_manager.py` (4 init, 4 max-notional, 3 quantity, 2 wiped-account).

**Out of scope (sengaja):**
- Multi-currency margin — `InsufficientMarginError` di-construct dengan `currency="USDT"`
  hardcoded untuk MVP. Caller (orchestrator/broker layer) yang nantinya pass
  currency yang tepat.
- Leverage support — batas `max_notional_pct ≤ 1` deliberate; relax saat broker
  layer dukung leverage. Hari ini = single-position, no-leverage paper.
- Per-instrument notional caps — current cap = portfolio-level via equity;
  per-symbol caps adalah follow-up saat multi-position dibuka.
- Refactor `validate_order` signature — tidak terima price/balance; cap check
  hidup di `position_size` (lihat D2).

## Profit Considerations

Slice ini **bukan edge**, **bukan strategi tambahan**. Ini menutup *footgun* yang
akan mencemari backtest pertama kita: tanpa max-notional cap, backtest akan
silently produce trade yang tidak fillable di real broker, dan metric (return,
Sharpe, expectancy) hasil simulasi tidak merepresentasikan apa yang akan
terjadi live. **Profit measurement yang benar dimulai dari simulator yang jujur.**

Konsisten dengan revisi roadmap pasca-MA-Crossover di distill: profit-measurement
infrastructure adalah prioritas #1, dan slice ini memungkinkannya jadi reliable.

## Tensions Surfaced

Tidak ada tension baru yang muncul di slice ini. Tension #1 dan #2 dari slice
MA Crossover tetap relevan tapi tidak terpengaruh oleh perubahan di sini.

Satu tension *kecil* yang patut dicatat: `InsufficientMarginError` butuh
`currency` argument; saat ini caller `RiskManager` tidak tahu currency. Resolusi
MVP: hardcode `"USDT"` (sesuai default PaperBroker `base_currency`). Saat
multi-currency / multi-broker datang, RiskManager menerima `base_currency`
sebagai konstruktor param atau accept currency di `position_size`. Tidak
dibangun sekarang (YAGNI).

## Decisions

### D1 — Max-notional cap default = 100% × equity, configurable, validated `(0, 1]`

Default `max_notional_pct = Decimal("1.0")` = no-leverage line (notional tidak
boleh melebihi equity). Match dengan PaperBroker yang reject saat `cost + fee >
balance`. User bisa set lebih ketat (mis. `0.8` untuk buffer fee+slippage atau
multi-position headroom). Validasi `__init__`: `0 < max_notional_pct ≤ 1` →
`ValueError` jika dilanggar. Pola persis sama dengan `risk_per_trade_pct` dan
`max_drawdown_pct`.

### D2 — Cap check di `position_size`, BUKAN `validate_order`

Size dihitung di `position_size`; itu tempat paling natural untuk cek apakah
size yang dihasilkan reasonable. `validate_order(order)` saat ini punya
signature minimal (cuma order) dan tidak punya akses ke `equity` atau
`entry_price` (Order tidak punya field price untuk MARKET orders). Cap check
di `position_size` menghindari signature creep di `validate_order` dan
fail-fast — size yang invalid tidak pernah dibangun jadi Order.

### D3 — Raise pada breach, JANGAN clamp (user-decided)

Notional melebihi cap → `raise InsufficientMarginError`. Caller (strategy
runner/orchestrator) skip trade. Tidak silent clamp ke size lebih kecil.
Alasan: clamp = silent under-risking yang user kira strategi-nya jalan padahal
risk per trade < target 1%. Eksplisit-raise = "trade ini tidak bisa dilakukan
dengan parameter yang kamu set" — surface ke caller, biar dia putuskan
(skip vs adjust SL vs adjust risk_per_trade_pct).

### D4 — `quantity > 0` guard pakai `OrderRejectedError` existing, fire SEBELUM SL check

Reuse `OrderRejectedError(reason, symbol, size)` — sudah ada di `errors.py:14`,
semantically fit ("risk manager reject this order"). Tidak nambah error class
baru (project keeps errors lean — lihat `dead-ends.md` dan `patterns.md`).
Fire ordering di `validate_order`:

1. `if order.quantity <= 0:` → `OrderRejectedError`
2. `if order.stop_loss_price is None:` → `MissingStopLossError`

Quantity check fire dulu karena qty ≤ 0 = order tidak punya bentuk yang valid
(invalid sebelum bahkan mempertanyakan SL). Test eksplisit: qty=0 AND
stop_loss=None → `OrderRejectedError` (bukan `MissingStopLossError`).

### D5 — Wiped-account: test eksplisit, no new code

Existing behavior: `update_equity(Decimal("0"))` → drawdown = `(peak-0)/peak`
= 100% > 10% threshold → `MaxDrawdownBreachedError`. Negative equity:
`update_equity(Decimal("-100"))` → drawdown > 100% → tetap breach. Ini sudah
benar. Yang kurang: test coverage. Tidak ada code change; cuma 2 test baru.

## Architecture

### Perubahan signature `RiskManager.__init__`

```python
def __init__(
    self,
    initial_equity: Decimal,
    risk_per_trade_pct: Decimal = Decimal("0.01"),
    max_drawdown_pct: Decimal = Decimal("0.10"),
    max_notional_pct: Decimal = Decimal("1.0"),   # NEW
) -> None:
    # existing init_equity / risk_per_trade_pct / max_drawdown_pct guards ...
    if not (Decimal(0) < max_notional_pct <= Decimal(1)):
        raise ValueError("max_notional_pct must be in (0, 1]")

    self.max_notional_pct = max_notional_pct
    # ... rest as before
```

### `position_size` — append cap check after existing math

```python
def position_size(self, entry_price, stop_loss_price, equity) -> Decimal:
    # ... existing equity/risk guards + qty math ...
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

### `validate_order` — prepend quantity guard

```python
def validate_order(self, order: Order) -> None:
    if order.quantity <= Decimal(0):
        raise OrderRejectedError(
            reason="quantity must be > 0",
            symbol=order.symbol,
            size=order.quantity,
        )
    if order.stop_loss_price is None:
        raise MissingStopLossError(order.symbol)
```

### Imports yang ditambah ke `manager.py`

```python
from algo1.core.errors import (
    InsufficientMarginError,      # NEW import
    MaxDrawdownBreachedError,
    MissingStopLossError,
    OrderRejectedError,           # NEW import
)
```

## Error Usage Map (semua existing — zero new error classes)

| Kondisi | Error class | Lokasi raise |
|---|---|---|
| `max_notional_pct` di-construct di luar (0,1] | `ValueError` | `__init__` |
| Notional komputasi > cap | `InsufficientMarginError(required, available, "USDT")` | `position_size` |
| Order qty ≤ 0 | `OrderRejectedError(reason="quantity must be > 0", symbol, size)` | `validate_order` |
| Order tanpa SL | `MissingStopLossError(symbol)` | `validate_order` (existing) |
| Drawdown > limit (termasuk wiped account) | `MaxDrawdownBreachedError(current, limit)` | `update_equity` (existing) |

## Test Matrix

Total 9 test baru di `tests/unit/test_risk_manager.py`.

### `__init__` validation untuk `max_notional_pct` (4 tests)

| # | Kasus | Ekspektasi |
|---|---|---|
| 1 | Default value → `rm.max_notional_pct == Decimal("1.0")` | pass |
| 2 | `max_notional_pct = Decimal("0")` | `ValueError`, match "max_notional_pct" |
| 3 | `max_notional_pct = Decimal("1.01")` | `ValueError` |
| 4 | `max_notional_pct = Decimal("0.8")` → tersimpan | pass |

### `position_size` max-notional behavior (4 tests)

| # | Kasus | Ekspektasi |
|---|---|---|
| 5 | Notional == cap exactly (e.g. qty × entry = 100% × equity) | tidak raise, return qty |
| 6 | Notional just past cap (tight SL → big size) | `InsufficientMarginError`, message contains "Insufficient margin" |
| 7 | Custom cap = 0.5 → triggers earlier (notional 60% > cap 50%) | `InsufficientMarginError` |
| 8 | Regression: default scenario (1% risk, 2% SL, 10k equity → notional 5000 = 50%) | tetap lolos, return qty |

### `validate_order` quantity guard (3 tests)

| # | Kasus | Ekspektasi |
|---|---|---|
| 9 | `quantity = Decimal("0")` (with valid SL) | `OrderRejectedError`, message contains "quantity" |
| 10 | `quantity = Decimal("-0.1")` | `OrderRejectedError` |
| 11 | `quantity = 0` AND `stop_loss = None` | `OrderRejectedError` (qty check fires first, NOT `MissingStopLossError`) |

### Wiped-account drawdown (2 tests — perilaku existing, coverage gap)

| # | Kasus | Ekspektasi |
|---|---|---|
| 12 | `update_equity(Decimal("0"))` | `MaxDrawdownBreachedError` |
| 13 | `update_equity(Decimal("-100"))` | `MaxDrawdownBreachedError` |

Note: existing test `test_update_equity_no_error_at_exact_limit` dan friends tetap
hijau — tidak ada perubahan ke `update_equity` logic.

## File Map

| Action | Path |
|---|---|
| Modify | `src/algo1/risk/manager.py` (~10 lines: new param + validation + position_size cap check + validate_order quantity guard + imports) |
| Modify | `tests/unit/test_risk_manager.py` (~9 tests appended) |

**Tidak modify:**
- `src/algo1/core/errors.py` — semua error class sudah ada
- `tests/integration/test_strategy_to_broker.py` — MA Crossover default scenario (notional 50%) lolos cap 100%; integration test jadi regression guard otomatis bahwa existing path tidak ter-affect

**Gate:** `make test` total 63 → 72 hijau; `make lint && make typecheck` bersih.

## Regression Safety

Integration test slice sebelumnya (`tests/integration/test_strategy_to_broker.py`)
menggunakan:
- equity = `Decimal("10000")`
- risk_per_trade_pct = `0.01` (default), SL pct = `0.02` (default MA Crossover)
- Notional ≈ `100/0.02` = `5000` USDT (50% × equity)

Dengan cap default `1.0` (100%), 5000 < 10000 → tetap lolos. Integration test
jadi *built-in regression guard* untuk slice ini: kalau cap check salah
diimplementasi, integration test akan fail. Tidak perlu modify test apapun.
