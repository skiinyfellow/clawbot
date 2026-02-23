#!/usr/bin/env python3
"""Backtest TSLA - Ghost to the Post with Risk 1-25%"""

import ccxt
import pandas as pd
import requests

MARKET = 'TSLAON/USDT'  # TSLA on Gate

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

def run_scenario(df, risk, rr):
    capital = 100
    trades = wins = losses = 0
    position = None

    df = df.copy()
    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())

    for i in range(11, len(df) - 1):
        row = df.iloc[i]
        if not is_market_hours(row['timestamp']):
            continue
        if pd.isna(row['atr']) or row['atr'] == 0:
            continue

        if position is None:
            entry = row['close'] * 1.003
            # Ghost to the Post: Swing High = SHORT, Swing Low = LONG
            if row.get('swing') == 'SWING_HIGH':
                position = {'dir': 'SHORT', 'stop': entry + row['atr'], 'target': entry - row['atr'] * rr}
            elif row.get('swing') == 'SWING_LOW':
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

# Load max data
exchange = ccxt.gate({'enableRateLimit': True})
since = exchange.milliseconds() - (30 * 24 * 60 * 60 * 1000)
ohlcv = exchange.fetch_ohlcv(MARKET, '5m', since=since, limit=2000)
df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
df = detect_swings(df)

print(f"Loaded {len(df)} candles")

# Test risks 1-25%
risks = [0.01, 0.02, 0.03, 0.05, 0.10, 0.15, 0.20, 0.25]
results = []

for risk in risks:
    r = run_scenario(df, risk, 3)
    wr = r['wins']/r['trades']*100 if r['trades'] > 0 else 0
    results.append({'risk': risk*100, **r, 'wr': wr})
    print(f"Risk {risk*100:.0f}%: ${r['capital']:.2f} ({r['capital']-100:+.0f}%) | {r['trades']} trades | WR: {wr:.0f}%")

best = max(results, key=lambda x: x['capital'])

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 TSLA BACKTEST - Ghost to the Post
Risk 1-25% | RR 1:3 | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    emoji = '🏆' if r['capital'] == best['capital'] else '  '
    msg += f"\n{emoji} Risk {r['risk']:.0f}%"
    msg += f"\n   ${r['capital']:.2f} ({r['capital']-100:+.0f}%) | {r['trades']} trades | WR: {r['wr']:.0f}%"

msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🏆 BEST: Risk {best['risk']:.0f}%
   ${best['capital']:.2f} ({best['capital']-100:+.0f}%)

🤖 CLAWBOT Ghost to the Post'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nSent!")
