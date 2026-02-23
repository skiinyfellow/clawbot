#!/usr/bin/env python3
"""
24-Hour Backtest - Fixed: Holds positions until stop/target hit
"""

import ccxt
import pandas as pd
import numpy as np
import requests

RR_MULTIPLIER = 3
LOOKBACK_CANDLES = 10
RISK_LEVELS = [0.01, 0.03, 0.05]
FEE_PCT = 0.002
SLIPPAGE = 0.001
SPREAD_PCT = {'BTC': 0.0001, 'QQQ': 0.0003, 'SPY': 0.0013, 'TSLA': 0.002, 'ETH': 0.0001, 'SOL': 0.0005}

MARKETS = {'BTC': 'BTC/USDT', 'QQQ': 'QQQX/USDT', 'SPY': 'SPYON/USDT', 'TSLA': 'TSLAON/USDT', 'ETH': 'ETH/USDT', 'SOL': 'SOL/USDT'}

def detect_swings(df):
    df = df.copy()
    df['swing'] = None
    for i in range(LOOKBACK_CANDLES, len(df) - LOOKBACK_CANDLES):
        h, l = df['high'], df['low']
        if h.iloc[i] >= h.iloc[i-LOOKBACK_CANDLES:i].max() and h.iloc[i] >= h.iloc[i+1:i+LOOKBACK_CANDLES+1].max():
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
        if l.iloc[i] <= l.iloc[i-LOOKBACK_CANDLES:i].min() and l.iloc[i] <= l.iloc[i+1:i+LOOKBACK_CANDLES+1].min():
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'
    return df

def calc_atr(df):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()

def run_backtest(symbol, exchange, risk_pct, hours=24):
    try:
        since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
        ohlcv = exchange.fetch_ohlcv(MARKETS[symbol], '5m', since=since, limit=500)
        if len(ohlcv) < 50: return None

        df = pd.DataFrame(ohlcv, columns=['t','o','h','l','c','v']).tail(hours * 12)
        df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
        df = detect_swings(df)

        capital = 100
        trades = 0
        wins = 0
        losses = 0
        spread = SPREAD_PCT.get(symbol, 0.0001)

        # Track open position
        position = None

        for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
            row = df.iloc[i]

            # If no position, check for entry signal
            if position is None:
                if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0:
                    continue

                entry = row['c'] * (1 + spread + FEE_PCT + SLIPPAGE)

                if row['swing'] == 'SWING_HIGH':
                    position = {
                        'dir': 'SHORT',
                        'entry': entry,
                        'stop': entry + row['atr'] * (1 + SLIPPAGE),
                        'target': entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)
                    }
                elif row['swing'] == 'SWING_LOW':
                    position = {
                        'dir': 'LONG',
                        'entry': entry,
                        'stop': entry - row['atr'] * (1 + SLIPPAGE),
                        'target': entry + (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)
                    }

            # If we have a position, check if it closes
            if position:
                current = row['c']

                if position['dir'] == 'SHORT':
                    if current >= position['stop']:
                        capital *= (1 - risk_pct); position = None; trades += 1; losses += 1
                    elif current <= position['target']:
                        capital *= (1 + risk_pct * RR_MULTIPLIER); position = None; trades += 1; wins += 1
                else:  # LONG
                    if current <= position['stop']:
                        capital *= (1 - risk_pct); position = None; trades += 1; losses += 1
                    elif current >= position['target']:
                        capital *= (1 + risk_pct * RR_MULTIPLIER); position = None; trades += 1; wins += 1

        return {'symbol': symbol, 'capital': capital, 'trades': trades, 'wins': wins, 'losses': losses}
    except Exception as e:
        print(f"Error {symbol}: {e}")
        return None

# Run
exchange = ccxt.gate({'enableRateLimit': True})
results = {r: [] for r in RISK_LEVELS}

print("Running backtests...")
for risk in RISK_LEVELS:
    print(f"\n=== {risk*100}% Risk ===")
    for symbol in MARKETS:
        result = run_backtest(symbol, exchange, risk)
        if result and result['trades'] > 0:
            results[risk].append(result)
            wr = result['wins']/result['trades']*100
            print(f"  {symbol}: ${result['capital']:.2f} | {result['trades']} trades | {result['wins']}W/{result['losses']}L ({wr:.0f}%)")

# Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
CHAT_ID = '5284661901'

msg = '''📊 CLAWBOT 24H BACKTEST ($100 TOTAL)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 STARTING: $100 (6 markets = $600)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📈 BY RISK LEVEL:'''

for risk in RISK_LEVELS:
    total = sum(r['capital'] for r in results[risk])
    total_trades = sum(r['trades'] for r in results[risk])
    wins = sum(r['wins'] for r in results[risk])
    losses = sum(r['losses'] for r in results[risk])
    wr = wins/total_trades*100 if total_trades > 0 else 0
    pnl = total - 600
    msg += f'''

{risk*100}% RISK:
  Total: ${total:.2f} ({pnl:+.2f}%)
  Trades: {total_trades} | WR: {wr:.0f}%'''

msg += '''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 BY MARKET (1% Risk)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results[0.01]:
    pnl = r['capital'] - 100
    wr = r['wins']/r['trades']*100 if r['trades'] > 0 else 0
    msg += f"\n{r['symbol']}: ${r['capital']:.2f} ({pnl:+.2f}%) | {r['trades']} trades | WR: {wr:.0f}%"

total_1 = sum(r['capital'] for r in results[0.01])
msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💵 TOTAL (1%): ${total_1:.2f} ({total_1-600:+})
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
print("\nDone!")
