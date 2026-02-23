#!/usr/bin/env python3
"""Optimization: 10 scenarios - NASDAQ"""

import ccxt
import pandas as pd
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

def run_scenario(df, risk, rr, strategy):
    capital = 100
    trades = wins = losses = 0
    position = None

    df = df.copy()
    df['ma20'] = df['close'].rolling(20).mean()

    for i in range(11, len(df) - 1):
        row = df.iloc[i]
        if not is_market_hours(row['timestamp']):
            continue

        if pd.isna(row['atr']) or row['atr'] == 0:
            continue

        entry = row['close'] * 1.003
        direction = None

        # Strategy logic
        if strategy == 'fvg':
            if row.get('fvg') == 'BULLISH':
                direction = 'LONG'
            elif row.get('fvg') == 'BEARISH':
                direction = 'SHORT'
        elif strategy == 'swing':
            if row.get('swing') == 'SWING_HIGH':
                direction = 'SHORT'
            elif row.get('swing') == 'SWING_LOW':
                direction = 'LONG'
        elif strategy == 'fvg_swing':
            if row.get('swing') == 'SWING_HIGH' and row.get('fvg') == 'BEARISH':
                direction = 'SHORT'
            elif row.get('swing') == 'SWING_LOW' and row.get('fvg') == 'BULLISH':
                direction = 'LONG'
        elif strategy == 'fvg_ma':
            if row.get('fvg') == 'BULLISH' and row['close'] > row['ma20']:
                direction = 'LONG'
            elif row.get('fvg') == 'BEARISH' and row['close'] > row['ma20']:
                direction = 'SHORT'
        elif strategy == 'swing_ma':
            if row.get('swing') == 'SWING_HIGH' and row['close'] > row['ma20']:
                direction = 'SHORT'
            elif row.get('swing') == 'SWING_LOW' and row['close'] > row['ma20']:
                direction = 'LONG'
        elif strategy == 'all':
            if row.get('swing') == 'SWING_HIGH' and row.get('fvg') == 'BEARISH' and row['close'] > row['ma20']:
                direction = 'SHORT'
            elif row.get('swing') == 'SWING_LOW' and row.get('fvg') == 'BULLISH' and row['close'] > row['ma20']:
                direction = 'LONG'

        if direction and position is None:
            if direction == 'SHORT':
                position = {'dir': 'SHORT', 'stop': entry + row['atr'], 'target': entry - row['atr'] * rr}
            else:
                position = {'dir': 'LONG', 'stop': entry - row['atr'], 'target': entry + row['atr'] * rr}

        if position:
            if position['dir'] == 'SHORT':
                if row['close'] >= position['stop']:
                    capital *= (1 - risk); position = None; trades += 1; losses += 1
                elif row['close'] <= position['target']:
                    capital *= (1 + risk * rr); position = None; trades += 1; wins += 1
            else:
                if row['close'] <= position['stop']:
                    capital *= (1 - risk); position = None; trades += 1; losses += 1
                elif row['close'] >= position['target']:
                    capital *= (1 + risk * rr); position = None; trades += 1; wins += 1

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
    {"name": "1. FVG Only (5%, 1:3)", "risk": 0.05, "rr": 3, "strategy": "fvg"},
    {"name": "2. Swing Only (5%, 1:3)", "risk": 0.05, "rr": 3, "strategy": "swing"},
    {"name": "3. FVG + Swing (5%, 1:3)", "risk": 0.05, "rr": 3, "strategy": "fvg_swing"},
    {"name": "4. FVG + MA (5%, 1:3)", "risk": 0.05, "rr": 3, "strategy": "fvg_ma"},
    {"name": "5. Swing + MA (5%, 1:3)", "risk": 0.05, "rr": 3, "strategy": "swing_ma"},
    {"name": "6. All Filters (5%, 1:3)", "risk": 0.05, "rr": 3, "strategy": "all"},
    {"name": "7. FVG (10%, 1:2)", "risk": 0.10, "rr": 2, "strategy": "fvg"},
    {"name": "8. FVG (10%, 1:4)", "risk": 0.10, "rr": 4, "strategy": "fvg"},
    {"name": "9. FVG (15%, 1:3)", "risk": 0.15, "rr": 3, "strategy": "fvg"},
    {"name": "10. FVG (1%, 1:5)", "risk": 0.01, "rr": 5, "strategy": "fvg"},
]

results = []
for s in scenarios:
    r = run_scenario(df, s['risk'], s['rr'], s['strategy'])
    wr = r['wins']/r['trades']*100 if r['trades'] > 0 else 0
    results.append({**s, **r, 'wr': wr})
    print(f"{s['name']}: ${r['capital']:.2f} ({r['capital']-100:+.0f}%) | {r['trades']} trades | WR: {wr:.0f}%")

best = max(results, key=lambda x: x['capital'])

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 NASDAQ OPTIMIZATION (10 Scenarios)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    emoji = '🏆' if r['capital'] == best['capital'] else '  '
    msg += f"\n{emoji} {r['name']}"
    msg += f"\n   Capital: ${r['capital']:.2f} ({r['capital']-100:+.1f}%)"
    msg += f"\n   Trades: {r['trades']} | WR: {r['wr']:.0f}%"

msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🏆 BEST: {best['name']}
   ${best['capital']:.2f}

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nSent!")
