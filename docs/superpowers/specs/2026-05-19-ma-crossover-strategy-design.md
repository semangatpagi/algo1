# Strategy Interface + MA Crossover — Design Spec

> Status: **Approved** (2026-05-19)
> Next: superpowers:writing-plans → implementation
> Slice: first end-to-end path **OHLCV → Signal → Risk → Order → PaperBroker → Fill**

---

## Goal

Bangun "otak" pertama bot: lapisan strategi yang melihat data harga lalu memutuskan
sinyal beli/jual. Ini melengkapi mesin yang sudah ada (core models, PaperBroker,
RiskManager — 47 tests hijau) dengan bagian yang menggerakkan sinyal.

Strategi pertama sengaja **simpel** (MA Crossover) — sesuai `energy.md`: strategy =
MEDIUM energy, swappable, "yang penting end-to-end flow jalan". Edge dicari belakangan;
infrastruktur dulu.

## Scope

**In scope:**
- Abstract `Strategy` (ABC) — kontrak semua strategi ke depan.
- `MACrossover` — concrete strategy, EMA fast/slow crossover.
- Unit tests untuk `MACrossover` (mock OHLCV, deterministik, no network).
- **1 integration test** yang membuktikan rantai penuh:
  Signal → `RiskManager.position_size` → `Order` → `RiskManager.validate_order`
  → `PaperBroker.place_order` → `Fill`.

**Out of scope (sengaja — anti over-engineer, `energy.md`):**
- Kelas orchestrator / live loop (caller manual menyambung di integration test).
- Exit/`FLAT` signal — model `Side` cuma `LONG`/`SHORT` (lihat Tension #2).
- Max-notional cap — follow-up RiskManager yang sudah tercatat di distill, bukan di sini.
- Streaming/incremental EMA — recompute over window dulu (lihat Decision D1).
- Multi-strategy, registry, AI auto-strategy — POST-MVP (sudah diputuskan di decisions.md).

## Tensions Surfaced

Dicatat eksplisit (aturan CLAUDE.md: surface, jangan resolve diam-diam).

1. **`Signal` tidak punya `entry_price`.** `RiskManager.position_size(entry_price,
   stop_loss_price, equity)` butuh entry price. Resolusi: strategy emit *intent*
   (side + stop_loss_price); caller mengisi `entry_price` = harga `close` bar
   terakhir (market entry). Tidak mengubah model `Signal`.
2. **`Side` hanya `LONG`/`SHORT` — tidak ada `FLAT`/`EXIT`.** Strategy tidak bisa
   mengekspresikan "tutup posisi". Konsekuensi: MA Crossover bersifat
   *stop-and-reverse*, dan sinyal di-emit **hanya pada bar crossover** (transisi),
   bukan tiap bar selama kondisi benar (mencegah spam order — `frustrations.md`).
   Penanganan posisi terbuka saat sinyal berlawanan = tanggung jawab layer
   execution (belum ada — di luar scope slice ini).

## Profit Considerations

Ditambahkan 2026-05-19 atas arahan user: *"saya tetap mengejar profit, masukkan
dalam pertimbangan."* Refine (bukan kontradiksi) `energy.md` "safety >
sophistication" — MVP diterima, tapi profit tetap di radar, bukan ditunda tanpa
batas.

**Kejujuran desain:** MA Crossover 20/50 adalah **pembuktian pipa, bukan edge**.
Crossover klasik umumnya rugi setelah fee + slippage di mayoritas aset. Slice ini
berharga karena membuktikan rantai OHLCV→Fill, **bukan** karena menghasilkan cuan.
Jangan tafsirkan "pipeline hijau" = "bot profit".

**Dampak ke scope slice ini:** tidak ada — scope tetap seperti disetujui (anti
over-engineer, `energy.md`). Profit ditangani lewat **urutan prioritas roadmap**,
bukan dengan membengkakkan slice.

**Prioritas pasca-slice (revisi):** setelah pipa terbukti, prioritas berikutnya
**bukan** menambah strategi, melainkan **infrastruktur ukur profit** —
backtest/walk-forward, fee + slippage dimasukkan ke PnL, metrik expectancy /
R-multiple / Sharpe. Tanpa ini, "mengejar profit" = menebak. Sejalan
`frustrations.md` (backtest != live, walk-forward dulu) & `monkeymind.md`
(expectancy, R-multiple, Sharpe).

**Hook yang sudah ada (tidak perlu rework):** `Fill` punya `fee`/`fee_currency`;
`Position` punya `unrealized_pnl` & `r_multiple`. Desain ini tidak menutup jalan
ke pengukuran profit nanti.

## Architecture

```
src/algo1/strategy/
├── __init__.py        # re-export Strategy, MACrossover
├── base.py            # abstract Strategy (ABC)
└── ma_crossover.py    # MACrossover concrete
```

Sejajar pola `brokers/base.py` (`BrokerAdapter` ABC + concrete adapter).
`strategy/` tidak bergantung ke `brokers/` maupun `risk/` — hanya ke `core/`
(models, types). Dependency satu arah, sesuai layered architecture (decisions.md).

### `Strategy` (ABC) — `base.py`

```python
class Strategy(ABC):
    @abstractmethod
    def on_bar(self, ohlcv: pd.DataFrame) -> Signal | None:
        """Dipanggil sekali per bar yang sudah close.
        Return Signal jika ada setup, None jika tidak."""
```

`on_bar` **sync** (pure logic — indicator calc), sesuai `conventions.md`
("async di hot path network I/O, sync di pure logic").

### `MACrossover` — `ma_crossover.py`

Konstruksi (semua metadata dari config, DataFrame hanya OHLCV):

```python
MACrossover(
    symbol: Symbol,
    timeframe: Timeframe,
    strategy_id: str,
    fast_period: int = 20,
    slow_period: int = 50,
    stop_loss_pct: Decimal = Decimal("0.02"),
)
```

Validasi `__init__`: `0 < fast_period < slow_period`, `0 < stop_loss_pct < 1`
→ `ValueError` jika dilanggar (pola sama seperti `RiskManager.__init__`).

## Kontrak DataFrame (`ohlcv`)

- Kolom wajib: `open`, `high`, `low`, `close` (`volume` opsional, tidak dipakai MVP).
- Index: `DatetimeIndex`, urut **ascending**.
- Baris terakhir = bar **terakhir yang sudah close**. Caller bertanggung jawab
  TIDAK memasukkan bar yang masih forming → anti look-ahead by construction
  (`frustrations.md`: look-ahead = silent killer).

## Decisions

### D1 — `on_bar` stateless full-window (bukan streaming)

Tiap call menerima window OHLCV lengkap, recompute EMA atas window, deteksi
crossover di bar terakhir. **Alasan:** (a) anti look-ahead by construction —
strategi tak pernah melihat bar belum-close; (b) deterministik & mudah ditest;
(c) tanpa hidden state untuk di-debug saat live crash. **Trade-off:** recompute
boros di live, tapi latency budget bukan HFT (<500ms) dan benar > cepat untuk
uang. Streaming EMA = POST-MVP.

### D2 — EMA `ewm(span=N, adjust=False)`

EMA rekursif standar (match TradingView/mayoritas platform). Indikator pakai
**float** (`conventions.md`: float hanya untuk indicator value). Konversi ke
`Decimal` di boundary saat menghitung harga monetary.

### D3 — Stop loss = fixed % dari entry

- `entry_price = Decimal(str(close.iloc[-1]))`
- LONG → `stop_loss_price = entry_price * (1 - stop_loss_pct)`
- SHORT → `stop_loss_price = entry_price * (1 + stop_loss_pct)`

Monetary = `Decimal` (hard rule, decisions.md). Caller round ke lot/tick size
broker (bukan tanggung jawab strategy — sama prinsip dengan `position_size`).

### D4 — Sinyal pada transisi, bukan state

- Golden cross: `fast[t-1] <= slow[t-1]` **dan** `fast[t] > slow[t]` → `LONG`
- Death cross: `fast[t-1] >= slow[t-1]` **dan** `fast[t] < slow[t]` → `SHORT`
- Selain itu → `None`

Emit hanya di bar crossover → tidak spam order tiap bar `fast > slow`.

### D5 — Warmup

`len(ohlcv) < slow_period + 1` → `return None` (butuh bar sekarang + sebelumnya
untuk deteksi transisi). EMA warmup `ewm` bersifat aproksimasi di awal seri;
acceptable untuk MVP, dicatat sebagai keterbatasan diketahui.

### D6 — `take_profit_price = None`

MA Crossover stop-and-reverse — exit lewat sinyal berlawanan, bukan TP tetap.
TP = None untuk MVP.

## Data Flow (Signal → Fill)

```
ohlcv (DataFrame, bar sudah close)
   │  MACrossover.on_bar()
   ▼
Signal(side, stop_loss_price, symbol, timeframe, strategy_id, timestamp)
   │  caller: entry_price = Decimal(str(close.iloc[-1]))   ← Tension #1
   ▼
qty = RiskManager.position_size(entry_price, signal.stop_loss_price, equity)
   ▼
order = Order(..., quantity=qty, stop_loss_price=signal.stop_loss_price)
   ▼
RiskManager.validate_order(order)        # lolos: SL ada
   ▼
result = await PaperBroker.place_order(order)   # FILLED + Fill
```

Urutan **wajib** ikut distill: `position_size → build Order → validate_order →
place_order`. Jangan dibalik.

## Testing

### Unit — `tests/unit/test_ma_crossover.py`

| # | Kasus | Ekspektasi |
|---|-------|-----------|
| 1 | `len(df) < slow_period + 1` | `None` (warmup) |
| 2 | Golden cross di bar terakhir | `Signal` side=LONG, SL < entry |
| 3 | Death cross di bar terakhir | `Signal` side=SHORT, SL > entry |
| 4 | `fast > slow` konsisten tapi tanpa transisi baru | `None` (anti-spam) |
| 5 | Sideways / tanpa crossover | `None` |
| 6 | SL math LONG vs SHORT (nilai eksak) | sesuai D3 |
| 7 | `signal.timestamp == df.index[-1]` | benar |
| 8 | `signal.symbol/timeframe/strategy_id` dari konstruktor | benar |
| 9 | Custom `fast_period`/`slow_period`/`stop_loss_pct` | terpakai |
| 10 | `__init__` invalid args (`fast >= slow`, `stop_pct` di luar (0,1)) | `ValueError` |

Semua DataFrame di-construct manual (no network, no look-ahead).

### Integration — `tests/integration/test_strategy_to_broker.py`

Synthetic OHLCV (downtrend → uptrend) yang dijamin golden cross di bar terakhir.
Jalankan full data flow di atas; assert: `signal.side == LONG`,
`signal.stop_loss_price < entry_price`, `result.status == FILLED`, ada `Fill`,
`fill.quantity == qty`. Async via pytest-asyncio (mode auto sudah aktif).

### Gate

`make test` (bukan `uv run pytest` langsung — iCloud path workaround) hijau
seluruhnya; total > 47. `make lint && make typecheck` bersih.

## File Map

| Action | Path |
|--------|------|
| Create | `src/algo1/strategy/__init__.py` |
| Create | `src/algo1/strategy/base.py` |
| Create | `src/algo1/strategy/ma_crossover.py` |
| Create | `tests/unit/test_ma_crossover.py` |
| Create | `tests/integration/test_strategy_to_broker.py` |

Dependency: `pandas` + `numpy` — **sudah terpasang & terdaftar** di
`pyproject.toml` (`pandas>=2.0`, `numpy>=1.26`; env: pandas 3.0.3, numpy 2.4.5).
Tidak ada dependency baru. **Tidak** pakai `pandas-ta` (tak support Python 3.11
— decisions.md).
