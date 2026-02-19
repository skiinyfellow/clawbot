# CLAWBOT - Autonomous Cross-Market Probability Trader

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue.svg" alt="Python">
  <img src="https://img.shields.io/badge/license-MIT-green.svg" alt="License">
  <img src="https://img.shields.io/badge/telegram-notifications-red.svg" alt="Telegram">
</p>

Autonomous trading bot that trades across Polymarket (probability markets) and MT5 (forex/crypto) with multiple strategies.

## Features

- **4 Trading Engines** - Choose the strategy that fits your risk tolerance
- **Dual Market Support** - Trade both Polymarket and MT5 from one bot
- **Kelly Sizing** - Dynamic position sizing with fractional Kelly
- **Vault System** - Automatic profit protection
- **24/7 Operation** - Run continuously with health monitoring
- **Telegram Alerts** - Get notified of trades, signals, and errors

## Engines

| # | Engine | Description |
|---|--------|-------------|
| 1 | Liquidity Fade | 5% risk, 1:2 reward ratio |
| 2 | DJ Mode | Kelly sizing, double after win, 25% vault, 1:2 RR |
| 3 | Suspension Blocks | 3-candle patterns with gaps + imbalances |
| 4 | Hourly First FVG | First FVG on 5m at each hour open |
| 5 | LFG | Liquidity + FVG + HTF for Polymarket + MT5 (5m/15m/1h) |

All engines support **Polymarket**, **MT5**, or **both** markets.

## Quick Start

## Combined Setup Example (Engines 5 + 2 + 4)

Running **Engines 5, 2, and 4** together on **both** Polymarket and MT5:

| Engine | Role | Trigger | Sizing |
|--------|------|---------|--------|
| 5: LFG | Signal Gen | Liquidity + Compression + FVG + HTF + Displacement | Kelly via DJ |
| 2: DJ Mode | Execution | Any valid signal | Kelly + Vault |
| 4: Hourly FVG | Signal Gen | First FVG on 5m @ hour open | Kelly via DJ |

### Execution Flow

| Time | Event | Engine | Action |
|------|-------|--------|--------|
| 09:00 | Hour open | 4 | Look for first FVG on 5m |
| 09:15 | LFG detects compression | 5 | Confidence 45% → signal |
| 09:15 | DJ Mode receives | 2 | Kelly 3.2% calculated |
| 09:15 | Execute | 2 | Long @ 1.2450, SL 1.2425, TP 1.2525 |
| 09:32 | TP hit | 2 | +2R, 25% to vault |
| 09:45 | LFG signal | 5 | Confidence 60% → signal |
| 09:45 | DJ Mode | 2 | Double → 6.4% position |
| 10:00 | Hour open | 4 | First FVG forms, 70% cont → signal |
| 10:00 | DJ Mode | 2 | Execute with 5% Kelly |

### Summary
- **LFG** generates structural signals based on liquidity, compression, FVG stacking, HTF bias
- **DJ Mode** handles execution with Kelly sizing, 1:2 RR, double after win, vault protection
- **Hourly FVG** provides additional signals at each hour open
- All three run in parallel on both Polymarket and MT5



```bash
# Clone and install
git clone https://github.com/skiinyfellow/blackjackclawbottrader.git
cd blackjackclawbottrader
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your API keys

# Run in simulation
python main.py --simulate

# Run with specific engine and market
python main.py --engine 2 --market both
```

## Configuration

Edit `config/config.yaml`:

```yaml
engine: 2
markets:
  enabled: both

metaapi:
  account_id: "your_account_id"
  token: "your_token"

polymarket:
  api_key: "your_api_key"
  api_secret: "your_secret"
```

## CLI Commands

```bash
python main.py                 # Start bot
python main.py --simulate     # Paper trade mode
python main.py --engine 3     # Use specific engine
python main.py --market mt5   # Trade MT5 only
python main.py on             # Turn on (while running)
python main.py off            # Turn off (while running)
python main.py status         # Show status
python main.py engines        # List engines
```

## Risk Management

- **Kelly Fraction**: 25% (reduces variance while maintaining growth)
- **Position Limits**: 1-5% of capital
- **Vault**: 25% of profits protected after each win
- **Single-Double**: After win: 5% → 10% → reset

## Requirements

- Python 3.11+
- MetaAPI account (for MT5 data)
- Polymarket account (for probability trading)
- Telegram bot (for notifications)

## Project Structure

```
clawbot/
├── config/
│   └── config.yaml          # Main configuration
├── src/
│   ├── module_1_collector.py   # Data collection
│   ├── module_2_fade.py        # Liquidity fade strategy
│   ├── module_3_bayesian.py    # Bayesian edge detection
│   ├── module_4_polymarket.py  # Polymarket integration
│   ├── module_5_sizing.py      # Kelly sizing
│   ├── module_6_montecarlo.py  # Monte Carlo simulation
│   ├── module_7_execution.py  # Order execution
│   ├── module_8_loop.py       # Main loop
│   ├── module_9_suspension.py # Suspension blocks
│   ├── module_10_hourly_fvg.py # Hourly FVG
│   └── module_11_backtest.py  # Backtesting
├── main.py
└── requirements.txt
```

## Security

- Never commit credentials - use `.env` files
- Run in simulation mode (`--simulate`) before live trading
- Use allowlists for Telegram access

## License

MIT
