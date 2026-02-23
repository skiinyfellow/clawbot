#!/usr/bin/env python3
"""NASDAQ - Buy at 18:01 EST - SL or TP only"""

import ccxt
import pandas as pd
import requests

SL_PCT = 0.02  # 2%
TP_PCT = 0.04  # 4%
RISK = 0.01

exchange = ccxt.gate({'enableRateLimit': True})
ohlcv = exchange.fetch_ohlcv('QQQON/USDT', '5m', limit=2000)
df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
df['hour'] = df['timestamp'].dt.hour
df['day'] = df['timestamp'].dt.date

capital = 100
wins = losses = 0

for i in range(1, len(df) - 1):
    if df.iloc[i]['hour'] != 23:
        continue

    entry = df.iloc[i+1]['open']
    stop = entry * (1 - SL_PCT)
    target = entry * (1 + TP_PCT)
    trade_day = df.iloc[i]['day']

    for j in range(i+1, len(df)):
        # Stop if new day (missed both SL and TP)
        if df.iloc[j]['day'] != trade_day:
            losses += 1
            capital *= (1 - RISK)
            break

        low = df.iloc[j]['low']
        high = df.iloc[j]['high']

        if low <= stop:
            losses += 1
            capital *= (1 - RISK)
            break
        elif high >= target:
            wins += 1
            capital *= (1 + RISK * 2)  # 1:2 RR
            break

trades = wins + losses
wr = wins / trades * 100 if trades > 0 else 0

print(f"Capital: ${capital:.2f} | Trades: {trades} | WR: {wr:.0f}%")

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = f'''📊 NASDAQ - BLIND BUY 18:01 EST
5m | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Strategy: Buy at 18:01 EST
Stop: -2% | Target: +4% (1:2)
Only SL or TP, not EOD

Capital: ${capital:,.2f}
Trades: {trades} | WR: {wr:.0f}%
Wins: {wins} | Losses: {losses}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
