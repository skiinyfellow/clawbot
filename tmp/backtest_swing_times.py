#!/usr/bin/env python3
"""BTC - Ghost to Post at Specific Times"""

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

print(f"Data: {len(df)} candles")

# === BACKTEST ===
# Trading windows: Midnight (00-02) OR 09:00-11:00
capital = 100
wins = losses = 0

for i in range(25, len(df) - 1):
    row = df.iloc[i]
    hour = row['hour']
    next_row = df.iloc[i+1]

    # Check if in trading window
    in_window = (hour >= 0 and hour <= 2) or (hour >= 9 and hour <= 11)
    if not in_window:
        continue

    # Check for swing signal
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
                break
            elif close <= target:
                capital *= (1 + RISK * RR)
                wins += 1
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
                break
            elif close >= target:
                capital *= (1 + RISK * RR)
                wins += 1
                break

trades = wins + losses
wr = wins / trades * 100 if trades > 0 else 0

print(f"Capital: ${capital:.2f}")
print(f"Trades: {trades} | WR: {wr:.0f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = f'''📊 BTC - GHOST TO POST AT SPECIFIC TIMES
5m | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Strategy:
- Swing High/Low at specific times
- Stop: 1 ATR | Target: 3 ATR
- Risk: 1%
- Times: 00-02 or 09-11

Capital: ${capital:,.2f}
Trades: {trades} | WR: {wr:.0f}%
Wins: {wins} | Losses: {losses}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
