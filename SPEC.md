# CLAWBOT - Cross-Market Probability Trader

---

## 🐸 WIRING BLUEPRINT

**CLAWBOT is a three-layer machine:**

```
MARKET DATA  →  DECISION ENGINE  →  EXECUTION
```

Each layer is independent, redundant, and hot-swappable.

### 1. MARKET DATA LAYER (Reality Feed)

| Source | Purpose |
|--------|---------|
| MetaTrader 5 (via MetaAPI) | NAS100 OHLC, ticks, depth |
| Polymarket | Odds, volume, liquidity |
| Crypto Feeds (BTC) | Bayesian prior engine |

**Why MT5?** Tick-accurate, all timeframes, no scraping, no delays

**Validation:** No gaps, no duplicates, no timestamp drift. Corruption → DATA HALT

### 2. SIGNAL ENGINE (Liquidity Brain)

Inputs: MT5 candles, BTC feeds, Polymarket odds

Outputs: {direction, FVG_zone, entry, stop, target, posterior_probability, market_price, edge}

No signal → no trade.

### 3. RISK ENGINE (Capital Brain)

Chooses: Which engine, how much, whether allowed

Runs: Kelly, DJ ladder, Drawdown caps, Monte Carlo

### 4. EXECUTION LAYER (Hands)

**MT5:** Market orders, stop loss, take profit
**Polymarket:** Buy outcome, close, lock profits

Atomic: If order fails → abort

### 5. AUTONOMOUS LOOP

Fetch → Validate → Detect → Calculate → Size → Execute → Repeat

### 🧠 What Makes It Unkillable

| Threat | Defense |
|--------|---------|
| Bad signals | Liquidity + FVG + Structure |
| False belief | Bayesian posterior |
| Overbetting | Kelly |
| Losing streak | DJ ladder |
| Black swan | Monte Carlo |
| Thin markets | Liquidity filter |

---

## Project Overview

- **Project Name**: CLAWBOT
- **Type**: Autonomous trading system
- **Core Functionality**: Harvests stop-hunts and exploits LMSR lag through probabilistic arbitrage across MetaAPI (MT5) and Polymarket
- **Target Users**: Quantitative traders seeking asymmetric edge

---

## 🐸 THE FOUR ENGINES

All four engines fire off the same **Liquidity Fade Trigger** signal but use different money management:

### 🔥 THE SHARED SIGNAL — Liquidity Fade

Fires only when ALL of this is true:

1. **Liquidity Sweep** - Price takes out obvious highs/lows (stops harvested)
2. **Fair Value Gap (FVG)** - After sweep, price moves violently leaving a vacuum
3. **Return into FVG** - Price retraces into the gap (trapped traders fill)
4. **Market Structure Shift** - Lower highs / higher lows confirm reversal

---

### 🟢 ENGINE 1 — Liquidity Fade (Standard)

**The professional trader mode.**

- Risk: 5% per trade
- Reward: 1:5 (5R)
- One position at a time
- No martingale
- No compounding beyond normal equity growth

This is what hedge funds run. Slow. Relentless. Very hard to kill.

---

### 🔴 ENGINE 2 — Degen Liquidity Fade

**The nuclear version.**

- Same signal, same 5R target
- Risk: 100% of capital on every trade
- One loss = wipeout
- Manual reload required

Explosive upside. Not for survival — for strike capital.

---

### 🟣 ENGINE 3 — DJ Mode (Polymarket)

**The dangerous one.**

Trades beliefs, not price. Uses:
- Polymarket odds (crowd belief)
- Bitcoin price feeds
- Bayesian posterior probability

If posterior > market by 8%+, it's a bet with edge.

**Then applies controlled martingale:**

```
risk = base_balance × 0.05 × 2^ladder_level

Win → double
2 wins → reset (LOCK profits)
Loss → reset (base_balance preserved)
```

This is how casinos work. Winning streaks compound. Losing streaks harmless.

---

### 🟡 ENGINE 4 — DJ Mode Income (ATM Machine)

**Your salary engine.**

- Same Bayesian edge
- Same Polymarket
- No martingale
- Fractional Kelly only
- Max drawdown limits
- Monthly profit skimming

Goal: Pay you forever.

---

### 🧠 The Monte Carlo Guardian

Every engine is filtered by one final boss:

**Before any trade:** Clawbot simulates 50,000 futures.

If Risk of ruin > 10% → Trade rejected.

This is why the system doesn't die.

---

## Strategy: Liquidity Grab → FVG Trigger

**Sequential Flow:**
1. **Detect Liquidity Grab** - Sweep Up (grab to highs) or Sweep Down (grab to lows)
2. **Find First FVG After Grab** - First Fair Value Gap after the grab
3. **Trigger to Check Polymarket** - When pattern forms, check Polymarket for mispricing
4. **Execute Trade** - If Bayesian edge ≥ 8%

**Trigger Logic:**
- Liquidity Grab High + First Bearish FVG = **SHORT** trigger
- Liquidity Grab Low + First Bullish FVG = **LONG** trigger

**Confidence Scoring:**
- FVG within 3 bars = 90% confidence
- FVG within 5 bars = 75% confidence
- FVG within 10 bars = 60% confidence
- FVG beyond 10 bars = 40% confidence

---

## Module Specifications

### MODULE 1 — METAAPI (MT5) DATA COLLECTOR

**Function**: Pull OHLCV data from MetaAPI (MT5)

**Inputs**:
- Symbols: NAS100, BTCUSD
- Timeframes: M1 (1min), M5 (5min), M15 (15min)
- Candle count: 500 per symbol/timeframe

**Refresh Rates**:
- M1 → 60 seconds
- M5 → 300 seconds
- M15 → 900 seconds

**Validation Rules**:
- No missing candles (check for NaN)
- No price jumps > 6σ (standard deviations)
- Timestamps must be monotonically increasing

**Output**: Validated DataFrame with OHLCV data

**Error Handling**: Raise `DataIntegrityError` → HALT if validation fails

---

### MODULE 2 — LIQUIDITY FADE ENGINE

**Function**: Detect liquidity sweeps, FVGs, and generate sequential triggers

**Indicators**:

**Fair Value Gap (FVG)**:
- Bullish: Low(i) > High(i-2)
- Bearish: High(i) < Low(i-2)

**Swing High**: High(i) > High(i-1) AND High(i) > High(i+1)
**Swing Low**: Low(i) < Low(i-1) AND Low(i) < Low(i+1)

**Liquidity Grab Detection**:
- Grab High (Sweep Up): High breaks last SwingHigh and closes below
- Grab Low (Sweep Down): Low breaks last SwingLow and closes above

**Sequential Trigger**:
- Find liquidity grab
- Find FIRST FVG after the grab
- This is the trigger signal

**Output**: Signal enum (LONG, SHORT, NO_TRADE) with confidence

---

### MODULE 3 — BAYESIAN PRICE ENGINE

**Function**: Compute posterior probability from multi-source data

**Formula**:
```
P_posterior ∝ momentum × volatility × correlation × cross-exchange convergence
```

**Inputs**:
- BTCUSD feed (momentum, volatility)
- NAS100 feed (momentum, volatility)
- Correlation matrix
- Cross-exchange convergence score

**Polymarket Implied**:
- P₀ from LMSR: p = exp(qᵢ/b) / Σ exp(q/b)

**Edge Calculation**:
```
EDGE = P_posterior - P₀
```

**Threshold**: Require EDGE ≥ 8% (0.08)

**Output**: EDGE value, posterior probability, implied probability

---

### MODULE 4 — POLYMARKET EXECUTION BRIDGE

**Function**: Execute trades on Polymarket via LMSR

**LMSR Formula**:
```
C(q) = b × ln(Σ exp(q/b))
p = exp(qᵢ/b) / Σ exp(q/b)
```
Where b = liquidity parameter

**Liquidity Filter**:
- Orderbook depth ≥ $10,000
- Spread ≤ 1.5%

**Output**: Order execution confirmation or HALT

---

### MODULE 5 — POSITION SIZING

**Function**: Calculate Kelly-based position size

**Kelly Formula**:
```
f* = (bp - q) / b
```
Where:
- b = odds received (reward/risk ratio)
- p = probability of win
- q = probability of loss (1-p)

**Implementation**:
- Use Fractional Kelly: 0.25 × f*
- Clamp risk between 1% and 5% of capital

**Output**: Position size in dollars

---

### MODULE 6 — MONTE CARLO CAPITAL ENGINE

**Function**: Simulate equity paths to assess risk

**Simulation Parameters**:
- Paths: 50,000
- Use current win rate
- Use current risk-reward ratio
- Use Kelly sizing

**Metrics**:
- Risk of ruin (probability of reaching $0)
- Median return
- 95th percentile drawdown

**Threshold**: If ruin > 10% → HALT

**Output**: Risk report with approval/rejection

---

### MODULE 7 — EXECUTION HANDLER

**Function**: Execute approved trades on Polymarket

**Prerequisites**:
- Liquidity Grab + FVG Trigger: ACTIVE
- Bayesian edge: ≥ 8%
- Polymarket: mispricing detected
- Liquidity: sufficient
- Monte Carlo: approved

**Output**: Trade confirmation with entry price, position size

---

### MODULE 8 — AUTONOMOUS LOOP

**Function**: Main trading loop with 24/7 features

**Sequence**:
1. Pull MetaAPI data
2. Update liquidity map
3. Compute Liquidity Grab + FVG triggers
4. Compute posterior probability
5. Read Polymarket prices
6. Run Monte Carlo simulation
7. Calculate Kelly size
8. Execute or skip
9. Log result + monitor drawdown

**Loop**: Infinite while running (1 minute cycle)

**24/7 Features**:
- Auto-restart after 5 consecutive errors
- Health check file (`.clawbot_health`)
- On/off switch via files
- Status monitoring

**Control Commands**:
```bash
python main.py              # Start
python main.py on          # Turn on
python main.py off         # Turn off
python main.py status      # Show status
python main.py --simulate  # Paper trade
```

---

## Technical Architecture

### Project Structure
```
clawbot/
├── config/
│   └── config.yaml          # Configuration file
├── src/
│   ├── __init__.py
│   ├── module_1_collector.py    # MetaAPI Data Collector
│   ├── module_2_fade.py         # Liquidity Fade Engine
│   ├── module_3_bayesian.py     # Bayesian Price Engine
│   ├── module_4_polymarket.py   # Polymarket Bridge
│   ├── module_5_sizing.py       # Position Sizing
│   ├── module_6_montecarlo.py   # Monte Carlo Engine
│   ├── module_7_execution.py    # Execution Handler
│   ├── module_8_loop.py         # Autonomous Loop
│   └── utils/
│       ├── __init__.py
│       ├── logger.py
│       ├── validators.py
│       └── indicators.py
├── main.py                     # Entry point
├── .env                        # API credentials
├── .env.example                # Env template
├── .clawbot_on                 # On switch file
├── .clawbot_off                # Off switch file
├── .clawbot_health             # Health status file
├── requirements.txt
└── SPEC.md
```

### Dependencies
- pandas
- numpy
- requests
- pyyaml
- python-dotenv

### Environment Variables
```
METAAPI_ACCOUNT_ID=your_metaapi_account_id
METAAPI_TOKEN=your_metaapi_token
POLYMARKET_API_KEY=your_polymarket_api_key
POLYMARKET_API_SECRET=your_polymarket_api_secret
INITIAL_CAPITAL=10000
```

---

## API Costs

### MetaAPI
- Free tier available
- Paid plans from ~$20/month for real-time data

### Polymarket
- **Public data** (prices, orderbooks): **FREE**
- **Trading API key**: **FREE** (from your account)
- **No API fees** - just need a funded account to trade

---

## Acceptance Criteria

1. All 8 modules implement their specified logic
2. Data validation raises errors for integrity issues
3. Sequential trigger correctly identifies Liquidity Grab + First FVG
4. Bayesian engine computes edge with 8% threshold
5. Kelly sizing respects 1-5% risk bounds
6. Monte Carlo halts if ruin > 10%
7. Execution only occurs when all conditions met
8. Loop runs continuously with proper error handling
9. On/off switch works via CLI commands
10. Health check file updates each cycle
11. Auto-restart after consecutive errors
12. Configuration externalized to config.yaml and .env
13. Logging captures all decisions
