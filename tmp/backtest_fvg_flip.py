#!/usr/bin/env python3
"""BTC - FVG Flip Strategy (No SL/TP)"""

import ccxt
import pandas as pd
import requests

# Get data
exchange = ccxt.gate({'enableRateLimit': True})
ohlcv = exchange.fetch_ohlcv('BTC/USDT', '5m', limit=2000)
df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])

# Detect FVG (Fair Value Gap)
# Bullish FVG: low[i] > high[i-2]
# Bearish FVG: high[i] < low[i-2]
df['bullish_fvg'] = (df['low'] > df['high'].shift(2)).astype(int)
df['bearish_fvg'] = (df['high'] < df['low'].shift(2)).astype(int)

# Detect swing for reversal
df['swing_high'] = (df['high'].rolling(21, center=True).max() == df['high']).astype(int)
df['swing_low'] = (df['low'].rolling(21, center=True).min() == df['low']).astype(int)

# ATR
tr1 = df['high'] - df['low']
tr2 = abs(df['high'] - df['close'].shift(1))
tr3 = abs(df['low'] - df['close'].shift(1))
df['atr'] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()
df['atr'] = df['atr'].fillna(100)

print(f"FVG signals: {df['bullish_fvg'].sum()} bullish, {df['bearish_fvg'].sum()} bearish")

# === FVG Flip Strategy ===
capital = 100
position = None  # None, 'LONG', 'SHORT'
entry_price = 0
wins = losses = 0

for i in range(25, len(df) - 1):
    row = df.iloc[i]
    current_price = df.iloc[i+1]['open']  # Entry at next candle open

    # Check for signal
    bullish_fvg = row['bullish_fvg'] == 1
    bearish_fvg = row['bearish_fvg'] == 1

    # Check for swing reversal
    swing_high = row['swing_high'] == 1
    swing_low = row['swing_low'] == 1

    if position is None:
        # No position - look for entry
        if bullish_fvg:
            position = 'LONG'
            entry_price = current_price
        elif bearish_fvg:
            position = 'SHORT'
            entry_price = current_price
    else:
        # Have position - check for exit/reverse
        exit_price = current_price

        if position == 'LONG':
            # Check for reversal: bearish FVG OR swing high
            if bearish_fvg or swing_high:
                # Close long, flip to short
                pnl = (exit_price - entry_price) / entry_price
                capital *= (1 + pnl)
                if pnl > 0:
                    wins += 1
                else:
                    losses += 1
                # Flip to short
                position = 'SHORT'
                entry_price = exit_price

        elif position == 'SHORT':
            # Check for reversal: bullish FVG OR swing low
            if bullish_fvg or swing_low:
                # Close short, flip to long
                pnl = (entry_price - exit_price) / entry_price
                capital *= (1 + pnl)
                if pnl > 0:
                    wins += 1
                else:
                    losses += 1
                # Flip to long
                position = 'LONG'
                entry_price = exit_price

# Close any open position at end
if position == 'LONG':
    final_pnl = (df.iloc[-1]['close'] - entry_price) / entry_price
    capital *= (1 + final_pnl)
    if final_pnl > 0:
        wins += 1
    else:
        losses += 1
elif position == 'SHORT':
    final_pnl = (entry_price - df.iloc[-1]['close']) / entry_price
    capital *= (1 + final_pnl)
    if final_pnl > 0:
        wins += 1
    else:
        losses += 1

trades = wins + losses
wr = wins / trades * 100 if trades > 0 else 0

print(f"Capital: ${capital:.2f}")
print(f"Trades: {trades} | WR: {wr:.0f}%")
print(f"Wins: {wins} | Losses: {losses}")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = f'''📊 BTC - FVG FLIP STRATEGY
5m | Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Strategy:
- Enter on FVG (bullish/bearish)
- No SL/TP
- Flip on opposite FVG or swing

Capital: ${capital:,.2f}
Trades: {trades} | WR: {wr:.0f}%
Wins: {wins} | Losses: {losses}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
