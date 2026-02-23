#!/usr/bin/env python3
"""Optimization: 10 different scenarios for NASDAQ"""

import ccxt
import pandas as pd
import numpy as np
import requests

MARKET = 'QQQX/USDT'

def detect_fvg(df):
    df = df.copy()
    df['fvg'] = None
    for i in range(1, len(df) - 1):
        prev = df.iloc[i-1]
        curr = df.iloc[i]
        if curr['low'] > prev['high']:
            df.loc[df.index[i], 'fvg'] = 'BULLISH'
        elif curr['high'] < prev['low']:
            df.loc[df.index[i], 'fvg'] = 'BEARISH'
    return df

def detect_swings(df):
    df = df.copy()
    df['swing'] = None
    for i in range(10, len(df) - 10):
        if df['high'].iloc[i] >= df['high'].iloc[i-10:i].max() and df['high'].iloc[i] >= df['high'].iloc[i+1:i+11].max():
            df.loc[df.index[i], 'swing'] = 'SWING_HIGH'
        if df['low'].iloc[i] <= df['low'].iloc[i-10:i].min() and df['low'].iloc[i] <= df['low'].iloc[i+1:i+11].min():
            df.loc[df.index[i], 'swing'] = 'SWING_LOW'
    return df

def calc_atr(df):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()

def is_market_hours(ts):
    est = ts.tz_localize('UTC').tz_convert('US/Eastern')
    return (est.hour > 9 or (est.hour == 9 and est.minute >= 30)) and est.hour < 16

def run_scenario(df, risk, rr, use_fvg, use_swing, use_ma_filter, degen_mode):
    """Run a specific scenario"""
    capital = 100
    trades = wins = losses = 0
    position = None

    # Calculate MA if needed
    if use_ma_filter:
        df['ma20'] = df['close'].rolling(20).mean()

    for i in range(11, len(df) - 1):
        row = df.iloc[i]
        if not is_market_hours(row['timestamp']):
            continue

        # Apply filters
        ma_ok = not use_ma_filter or (use_ma_filter and row['close'] > row['ma20'])

        if position is None:
            if pd.isna(row['atr']) or row['atr'] == 0: continue
            entry = row['close'] * 1.003  # entry cost

            signal = False
            direction = None

            if use_swing and row.get('swing') == 'SWING_HIGH' and row.get('fvg') == 'BEARISH' and ma_ok:
                signal = True
                direction = 'SHORT'
            elif use_swing and row.get('swing') == 'SWING_LOW' and row.get('fvg') == 'BULLISH' and ma_ok:
                signal = True
                direction = 'LONG'
            elif use_fvg and not use_swing and row.get('fvg') in ['BULLISH', 'BEARISH'] and ma_ok:
                signal = True
                direction = 'LONG' if row.get('fvg') == 'BULLISH' else 'SHORT'

            if signal:
                # Degenerate mode: increase position size
                pos_size = risk * 3 if degen_mode else risk
                if direction == 'SHORT':
                    position = {'dir': 'SHORT', 'stop': entry + row['atr'], 'target': entry - row['atr'] * rr, 'size': pos_size}
                else:
                    position = {'dir': 'LONG', 'stop': entry - row['atr'], 'target': entry + row['atr'] * rr, 'size': pos_size}

        if position:
            if position['dir'] == 'SHORT':
                if row['close'] >= position['stop']:
                    capital *= (1 - position['size']); position = None; trades += 1; losses += 1
                elif row['close'] <= position['target']:
                    capital *= (1 + position['size'] * rr); position = None; trades += 1; wins += 1
            else:
                if row['close'] <= position['stop']:
                    capital *= (1 - position['size']); position = None; trades += 1; losses += 1
                elif row['close'] >= position['target']:
                    capital *= (1 + position['size'] * rr); position = None; trades += 1; wins += 1

    return {'capital': capital, 'trades': trades, 'wins': wins, 'losses': losses}

# Load data
exchange = ccxt.gate({'enableRateLimit': True})
since = exchange.milliseconds() - (30 * 24 * 60 * 60 * 1000)
ohlcv = exchange.fetch_ohlcv(MARKET, '5m', since=since, limit=2000)
df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
df = detect_fvg(df)
df = detect_swings(df)

print(f"Loaded {len(df)} candles")

# Scenarios
scenarios = [
    {"name": "Base FVG", "risk": 0.05, "rr": 3, "fvg": True, "swing": False, "ma": False, "degen": False},
    {"name": "FVG + Swing", "risk": 0.05, "rr": 3, "fvg": True, "swing": True, "ma": False, "degen": False},
    {"name": "FVG + MA Filter", "risk": 0.05, "rr": 3, "fvg": True, "swing": False, "ma": True, "degen": False},
    {"name": "Swing Only", "risk": 0.05, "rr": 3, "fvg": False, "swing": True, "ma": False, "degen": False},
    {"name": "Degen Mode", "risk": 0.15, "rr": 3, "fvg": True, "swing": True, "ma": False, "degen": True},
    {"name": "Aggressive RR", "risk": 0.05, "rr": 5, "fvg": True, "swing": True, "ma": False, "degen": False},
    {"name": "Conservative", "risk": 0.02, "rr": 2, "fvg": True, "swing": True, "ma": False, "degen": False},
    {"name": "High Risk", "risk": 0.10, "rr": 3, "fvg": True, "swing": True, "ma": False, "degen": False},
    {"name": "MA Only", "risk": 0.05, "rr": 3, "fvg": False, "swing": False, "ma": True, "degen": False},
    {"name": "All Filters", "risk": 0.05, "rr": 3, "fvg": True, "swing": True, "ma": True, "degen": False},
]

print("\nRunning 10 scenarios...")
results = []

for s in scenarios:
    r = run_scenario(df, s['risk'], s['rr'], s['fvg'], s['swing'], s['ma'], s['degen'])
    wr = r['wins']/r['trades']*100 if r['trades'] > 0 else 0
    results.append({**s, **r, 'wr': wr})
    print(f"{s['name']}: ${r['capital']:.2f} ({r['capital']-100:+.0f}%) | {r['trades']} trades | WR: {wr:.0f}%")

# Find best
best = max(results, key=lambda x: x['capital'])

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 NASDAQ OPTIMIZATION (10 Scenarios)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    emoji = '🏆' if r['capital'] == best['capital'] else '  '
    msg += f"\n{emoji} {r['name']}"
    msg += f"\n   Risk: {r['risk']*100:.0f}% | RR: 1:{r['rr']}"
    msg += f"\n   Capital: ${r['capital']:.2f} ({r['capital']-100:+.1f}%)"
    msg += f"\n   Trades: {r['trades']} | WR: {r['wr']:.0f}%"

msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🏆 BEST: {best['name']}
   ${best['capital']:.2f}

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nSent to Telegram!")
