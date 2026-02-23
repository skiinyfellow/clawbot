#!/usr/bin/env python3
"""BTC - Ghost to Post - Test Different Time Windows"""

import ccxt
import pandas as pd
import requests

RR = 3
RISK = 0.01

exchange = ccxt.gate({'enableRateLimit': True})
ohlcv = exchange.fetch_ohlcv('BTC/USDT', '5m', limit=2000)
df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
df['hour'] = df['timestamp'].dt.hour

# Detect swings
df['swing_high'] = (df['high'].rolling(21, center=True).max() == df['high']).astype(int)
df['swing_low'] = (df['low'].rolling(21, center=True).min() == df['low']).astype(int)

# ATR
tr1 = df['high'] - df['low']
tr2 = abs(df['high'] - df['close'].shift(1))
tr3 = abs(df['low'] - df['close'].shift(1))
df['atr'] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()
df['atr'] = df['atr'].fillna(100)

results = []

# Test different windows
windows = [
    ('All Hours', lambda h: True),
    ('00-02 (Midnight)', lambda h: 0 <= h <= 2),
    ('09-11', lambda h: 9 <= h <= 11),
    ('09-10', lambda h: 9 <= h <= 10),
    ('10-11', lambda h: 10 <= h <= 11),
    ('12-14', lambda h: 12 <= h <= 14),
    ('14-16', lambda h: 14 <= h <= 16),
    ('18-20', lambda h: 18 <= h <= 20),
]

for name, filter_fn in windows:
    capital = 100
    wins = losses = 0

    for i in range(25, len(df) - 1):
        row = df.iloc[i]
        hour = row['hour']
        next_row = df.iloc[i+1]

        if not filter_fn(hour):
            continue

        if row['swing_high'] == 1:
            entry = next_row['open']
            atr = row['atr']
            stop = entry + atr
            target = entry - atr * RR

            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close >= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    break
                elif close <= target:
                    capital *= (1 + RISK * RR)
                    wins += 1
                    break

        elif row['swing_low'] == 1:
            entry = next_row['open']
            atr = row['atr']
            stop = entry - atr
            target = entry + atr * RR

            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close <= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    break
                elif close >= target:
                    capital *= (1 + RISK * RR)
                    wins += 1
                    break

    trades = wins + losses
    wr = wins / trades * 100 if trades > 0 else 0

    results.append({'name': name, 'capital': capital, 'trades': trades, 'wr': wr})
    print(f"{name}: ${capital:.0f} | {trades} trades | WR: {wr:.0f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 BTC - GHOST TO POST TIME WINDOWS
5m | 1% Risk | 1:3 RR

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    msg += f"\n{r['name']}: ${r['capital']:,.0f} | {r['trades']} trades | WR: {r['wr']:.0f}%"

msg += '''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
