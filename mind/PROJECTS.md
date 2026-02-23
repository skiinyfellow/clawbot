# PROJECTS.md — Active Context

## CLAWBOT — Autonomous Cross-Market Probability Trader

### Objective
Build an algorithmic trading bot that trades across Polymarket (probability markets) and MT5 (forex/crypto) with multiple strategies.

### Current Stage
- Core trading engines implemented
- Backtesting module complete with vectorbt
- Credentials configured (MetaAPI, Polymarket, Telegram)
- Mission Control Suite built (Content Pipeline, Calendar, Memory, Team, Office)

### Constraints
- MetaAPI sandbox mode limitations (SSL cert issues)
- Polymarket live trading requires real credentials
- Running on main machine (for now)

### Key Technical Decisions
- All engines support BOTH markets (Polymarket & MT5)
- Engine 1: Liquidity Fade - 5% risk, 1:5 RR
- Engine 2: DJ Mode - Kelly sizing, Double after win, Vault 25%
- Engine 3: Suspension Blocks - 3-candle patterns with gaps
- Engine 4: Hourly First FVG - First FVG each hour
- Position sizing: 25% fractional Kelly, clamped 1-5%
- Vault: 25% of profits protected
- Single-double betting: 5% → 10% → reset
- Market selection via CLI: --market polymarket|mt5|both

### Revenue Model
- Algorithmic trading with real money
- Probability trading on Polymarket
- Forex/crypto on MT5

### Next Action
- Test live trading with real credentials
- Run backtests on historical data

---

## Mission Control Suite

### Objective
Productivity tools for managing CLAWBOT and content creation.

### Current Stage
- All 5 tools built and functional

### Components
1. Content Pipeline: 7-stage Kanban for content
2. Mission Calendar: Monthly scheduler
3. Memory Screen: Document viewer
4. Team Structure: Org chart
5. Digital Office: Visual workspace

### Next Action
- Integrate with CLAWBOT for task tracking
