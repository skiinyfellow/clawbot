#!/usr/bin/env python3
"""BTC - First Swing each hour at specific times"""

import ccxt
import pandas as pd
import requests

RR = 3
RISK = 0.01

# Get data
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

# Hours to trade: 00, 01, 09, 10, 11
TRADE_HOURS = [0, 1, 9, 10, 11]

capital = 100
wins = losses = 0
last_traded_hour = -1

for i in range(25, len(df) - 1):
    row = df.iloc[i]
    hour = row['hour']
    next_row = df.iloc[i+1]

    if hour not in TRADE_HOURS:
        continue

    if hour == last_traded_hour:
        continue

    if row['swing_high'] == 1:
        # SHORT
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

    elif row['swing_low'] == 1:
        # LONG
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

trades = wins + losses
wr = wins / trades * 100 if trades > 0 else 0

print(f"Capital: ${capital:.2f}")
print(f"Trades: {trades} | WR: {wr:.0f}%")

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = f'''📊 BTC - FIRST SWING HOURLY
5m | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Strategy:
- First Swing at: 00, 01, 09, 10, 11
- One trade per hour max
- Stop: 1 ATR | Target: 3 ATR
- Risk: 1%

Capital: ${capital:,.2f}
Trades: {trades} | WR: {wr:.0f}%
Wins: {wins} | Losses: {losses}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
