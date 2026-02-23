#!/usr/bin/env python3
"""NASDAQ - Blind Buy at each hour"""

import ccxt
import pandas as pd
import requests

SL = 125
TP = 250
RISK = 0.01

exchange = ccxt.gate({'enableRateLimit': True})
ohlcv = exchange.fetch_ohlcv('QQQON/USDT', '5m', limit=2000)
df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
df['timestamp_est'] = df['timestamp'].dt.tz_localize('UTC').dt.tz_convert('US/Eastern')
df['hour'] = df['timestamp_est'].dt.hour

results = []

for hour in range(24):
    capital = 100
    wins = losses = 0

    for i in range(1, len(df) - 1):
        if df.iloc[i]['hour'] == hour:
            entry = df.iloc[i+1]['open']
            stop = entry - SL
            target = entry + TP

            for j in range(i+1, min(i+60, len(df))):
                close = df.iloc[j]['close']
                if close <= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    break
                elif close >= target:
                    capital *= (1 + RISK * 2)
                    wins += 1
                    break

    trades = wins + losses
    wr = wins / trades * 100 if trades > 0 else 0
    results.append({'hour': f"{hour:02d}:00", 'capital': capital, 'trades': trades, 'wr': wr})

results.sort(key=lambda x: x['capital'], reverse=True)

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 NASDAQ - BLIND BUY BY HOUR
5m | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results[:10]:
    msg += f"\n{r['hour']}: ${r['capital']:,.0f} | {r['trades']} trades | WR: {r['wr']:.0f}%"

msg += '''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
for r in results[:10]:
    print(f"{r['hour']}: ${r['capital']:.0f} | {r['trades']} trades")
