#!/usr/bin/env python3
"""BTC - First FVG each hour - all hours tested"""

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

# Detect FVG
df['bullish_fvg'] = (df['low'] > df['high'].shift(2)).astype(int)
df['bearish_fvg'] = (df['high'] < df['low'].shift(2)).astype(int)

# ATR
tr1 = df['high'] - df['low']
tr2 = abs(df['high'] - df['close'].shift(1))
tr3 = abs(df['low'] - df['close'].shift(1))
df['atr'] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()
df['atr'] = df['atr'].fillna(100)

results = []

# Test each hour
for target_hour in range(24):
    capital = 100
    wins = losses = 0
    last_traded_hour = -1

    for i in range(25, len(df) - 1):
        row = df.iloc[i]
        hour = row['hour']
        next_row = df.iloc[i+1]

        if hour != target_hour:
            continue
        if hour == last_traded_hour:
            continue

        if row['bullish_fvg'] == 1:
            entry = next_row['open']
            atr = row['atr']
            stop = entry - atr
            target = entry + atr * RR

            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close <= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    last_traded_hour = hour
                    break
                elif close >= target:
                    capital *= (1 + RISK * RR)
                    wins += 1
                    last_traded_hour = hour
                    break

        elif row['bearish_fvg'] == 1:
            entry = next_row['open']
            atr = row['atr']
            stop = entry + atr
            target = entry - atr * RR

            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close >= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    last_traded_hour = hour
                    break
                elif close <= target:
                    capital *= (1 + RISK * RR)
                    wins += 1
                    last_traded_hour = hour
                    break

    trades = wins + losses
    wr = wins / trades * 100 if trades > 0 else 0
    results.append({'hour': f"{target_hour:02d}:00", 'capital': capital, 'trades': trades, 'wr': wr})

# Sort by capital
results.sort(key=lambda x: x['capital'], reverse=True)

# Send top 10
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 BTC - FIRST FVG BY HOUR
5m | Ranked by Capital

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results[:10]:
    msg += f"\n{r['hour']}: ${r['capital']:,.0f} | {r['trades']} trades | WR: {r['wr']:.0f}%"

msg += '''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
for r in results[:10]:
    print(f"{r['hour']}: ${r['capital']:.0f} | {r['trades']} trades | WR: {r['wr']:.0f}%")
