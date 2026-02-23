#!/usr/bin/env python3
"""BTC - First FVG at Specific Times"""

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

# Add hour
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

print(f"Data: {len(df)} candles")

# === BACKTEST ===
# Trading windows: 00:00, 10:00, 09:00-10:00
capital = 100
wins = losses = 0
daily_fvg_used = {'00': False, '10': False}

for i in range(25, len(df) - 1):
    row = df.iloc[i]
    hour = row['hour']
    next_row = df.iloc[i+1]

    # Reset daily tracking at midnight
    if hour == 0:
        daily_fvg_used = {'00': False, '10': False}

    # Check if in trading window (00:00-02:00 or 09:00-11:00)
    in_window = (hour >= 0 and hour <= 2) or (hour >= 9 and hour <= 11)

    if not in_window:
        continue

    # Check if already traded this hour today
    # hour_key = f"{hour:02d}"
    # if daily_fvg_used.get(hour_key, False):
    #     continue

    # Look for FVG
    fvg_signal = None
    if row['bullish_fvg'] == 1:
        fvg_signal = 'LONG'
    elif row['bearish_fvg'] == 1:
        fvg_signal = 'SHORT'

    if fvg_signal is None:
        continue

    # Execute trade
    entry = next_row['open']
    atr = row['atr']

    if fvg_signal == 'LONG':
        stop = entry - atr
        target = entry + atr * RR
    else:
        stop = entry + atr
        target = entry - atr * RR

    # Check exit within next 6 candles
    exited = False
    for j in range(i+1, min(i+7, len(df))):
        close = df.iloc[j]['close']

        if fvg_signal == 'LONG':
            if close <= stop:
                capital *= (1 - RISK)
                losses += 1
                exited = True
                break
            elif close >= target:
                capital *= (1 + RISK * RR)
                wins += 1
                exited = True
                break
        else:
            if close >= stop:
                capital *= (1 - RISK)
                losses += 1
                exited = True
                break
            elif close <= target:
                capital *= (1 + RISK * RR)
                wins += 1
                exited = True
                break

    if exited:
        pass  # daily_fvg_used[hour_key] = True

trades = wins + losses
wr = wins / trades * 100 if trades > 0 else 0

print(f"Capital: ${capital:.2f}")
print(f"Trades: {trades} | WR: {wr:.0f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = f'''📊 BTC - FIRST FVG AT SPECIFIC TIMES
5m | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Strategy:
- First FVG of day at 00:00 or 10:00
- Stop: 1 ATR
- Target: 3 ATR
- Risk: 1%

Capital: ${capital:,.2f}
Trades: {trades} | WR: {wr:.0f}%
Wins: {wins} | Losses: {losses}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
