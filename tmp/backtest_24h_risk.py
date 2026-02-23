#!/usr/bin/env python3
"""
24-Hour Backtest for CLAWBOT - Multiple Risk Levels
Starting balance: $100 per market
Risk: 1%, 3%, 5% per trade
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime
import json

# Settings
RR_MULTIPLIER = 3
LOOKBACK_CANDLES = 10
RISK_LEVELS = [0.01, 0.03, 0.05]

# Exchange fees (Gate.io)
FEE_PCT = 0.002
SPREAD_PCT = {
    'BTC': 0.0001,
    'QQQ': 0.0003,
    'SPY': 0.0013,
    'TSLA': 0.002,
    'ETH': 0.0001,
    'SOL': 0.0005
}
SLIPPAGE = 0.001

MARKETS = {
    'BTC': 'BTC/USDT',
    'QQQ': 'QQQX/USDT',
    'SPY': 'SPYON/USDT',
    'TSLA': 'TSLAON/USDT',
    'ETH': 'ETH/USDT',
    'SOL': 'SOL/USDT'
}

def detect_swing_high_low(df):
    df = df.copy()
    df['swing'] = None
    for i in range(LOOKBACK_CANDLES, len(df) - LOOKBACK_CANDLES):
        left = df.iloc[i-LOOKBACK_CANDLES:i]['high'].max()
        right = df.iloc[i+1:i+LOOKBACK_CANDLES+1]['high'].max()
        current_high = df.iloc[i]['high']
        if current_high >= left and current_high >= right:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
        left_low = df.iloc[i-LOOKBACK_CANDLES:i]['low'].min()
        right_low = df.iloc[i+1:i+LOOKBACK_CANDLES+1]['low'].min()
        current_low = df.iloc[i]['low']
        if current_low <= left_low and current_low <= right_low:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'
    return df

def calculate_atr(df, period=14):
    high, low, close = df['high'], df['low'], df['close']
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()

def run_backtest(symbol, exchange, risk_pct, hours=24):
    try:
        since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
        ohlcv = exchange.fetch_ohlcv(MARKETS[symbol], '5m', since=since, limit=500)
        if len(ohlcv) < 50:
            return None
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df = df.tail(hours * 12)
        df['atr'] = calculate_atr(df).fillna(calculate_atr(df).mean())
        df = detect_swing_high_low(df)

        capital = 100
        trades = 0
        spread = SPREAD_PCT.get(symbol, 0.0001)

        for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
            row = df.iloc[i]
            if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0:
                continue
            entry = row['close'] * (1 + spread + FEE_PCT + SLIPPAGE)

            if row['swing'] == 'SWING_HIGH':
                stop = entry + row['atr'] * (1 + SLIPPAGE)
                target = entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)
                if i + 1 < len(df):
                    next_price = df.iloc[i + 1]['close']
                    if next_price >= stop:
                        capital *= (1 - risk_pct)
                        trades += 1
                    elif next_price <= target:
                        capital *= (1 + risk_pct * RR_MULTIPLIER)
                        trades += 1
            elif row['swing'] == 'SWING_LOW':
                stop = entry - row['atr'] * (1 + SLIPPAGE)
                target = entry + (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)
                if i + 1 < len(df):
                    next_price = df.iloc[i + 1]['close']
                    if next_price <= stop:
                        capital *= (1 - risk_pct)
                        trades += 1
                    elif next_price >= target:
                        capital *= (1 + risk_pct * RR_MULTIPLIER)
                        trades += 1

        return {'symbol': symbol, 'capital': capital, 'trades': trades}
    except Exception as e:
        return None

# Run backtests
exchange = ccxt.gate({'enableRateLimit': True})
results = {r: [] for r in RISK_LEVELS}

print("Running backtests...")
for risk in RISK_LEVELS:
    print(f"\n=== RISK: {risk*100}% ===")
    for symbol in MARKETS:
        result = run_backtest(symbol, exchange, risk)
        if result:
            results[risk].append(result)
            print(f"  {symbol}: ${result['capital']:.2f} ({result['trades']} trades)")

# Calculate totals
print("\n" + "="*60)
print("24-HOUR BACKTEST RESULTS (Starting $100)")
print("="*60)

for risk in RISK_LEVELS:
    total = sum(r['capital'] for r in results[risk])
    total_trades = sum(r['trades'] for r in results[risk])
    pnl = total - 600  # 6 markets * $100
    pnl_pct = (total - 600) / 600 * 100
    print(f"\n{risk*100}% Risk:")
    print(f"  Combined Capital: ${total:.2f}")
    print(f"  Total Trades: {total_trades}")
    print(f"  PnL: ${pnl:.2f} ({pnl_pct:+.2f}%)")

# Send to Telegram
import requests
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
CHAT_ID = '5284661901'

msg = f'''📊 CLAWBOT 24H BACKTEST (Last 24 Hours)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💰 STARTING BALANCE: $100/market
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📊 BY RISK LEVEL:'''

for risk in RISK_LEVELS:
    total = sum(r['capital'] for r in results[risk])
    total_trades = sum(r['trades'] for r in results[risk])
    pnl = total - 600
    pnl_pct = (total - 600) / 600 * 100
    msg += f'''

{risk*100}% RISK:
  Combined: ${total:.2f} ({pnl_pct:+.2f}%)
  Total Trades: {total_trades}'''

msg += '''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 BY MARKET (1% Risk)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results[0.01]:
    pnl = r['capital'] - 100
    msg += f"\n{r['symbol']}: ${r['capital']:.2f} ({pnl:+.2f}%)"

total_1pct = sum(r['capital'] for r in results[0.01])
msg += f'''
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💵 TOTAL (1% Risk): ${total_1pct:.2f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
print("\nSent to Telegram!")
