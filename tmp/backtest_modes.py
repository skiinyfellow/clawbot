#!/usr/bin/env python3
"""Backtest: CHAOS-MAX vs CONTROLLED SAVAGE"""

import ccxt
import pandas as pd
import numpy as np
import requests

SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']
RR = 3

def get_data(symbol):
    exchange = ccxt.gate({'enableRateLimit': True})
    try:
        ohlcv = exchange.fetch_ohlcv(f"{symbol}/USDT", '5m', limit=2000)
        df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
    except:
        return None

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

# === CHAOS-MAX MODE ===
def chaos_max(df, symbol):
    capital = 100
    risk = 0.15
    wins = losses = 0

    df = df.copy()
    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
    daily_start = capital

    for i in range(11, len(df) - 2):
        row = df.iloc[i]
        if pd.isna(row.get('atr')) or row.get('atr', 0) == 0:
            continue

        # Daily stop
        if capital <= daily_start * 0.6:
            break

        # Check for swing signal
        if row.get('swing') == 'SWING_HIGH':
            # SHORT
            entry = df.iloc[i+1]['open']
            stop = entry + row['atr']
            target = entry - row['atr'] * RR

            # Check next candle
            next_close = df.iloc[i+1]['close']
            if next_close >= stop:
                capital *= (1 - risk)
                losses += 1
                risk = 0.15
            elif next_close <= target:
                capital *= (1 + risk * RR)
                wins += 1
                risk = min(0.25, risk * 1.25)

        elif row.get('swing') == 'SWING_LOW':
            # LONG
            entry = df.iloc[i+1]['open']
            stop = entry - row['atr']
            target = entry + row['atr'] * RR

            next_close = df.iloc[i+1]['close']
            if next_close <= stop:
                capital *= (1 - risk)
                losses += 1
                risk = 0.15
            elif next_close >= target:
                capital *= (1 + risk * RR)
                wins += 1
                risk = min(0.25, risk * 1.25)

    total = wins + losses
    return {'capital': capital, 'wins': wins, 'losses': losses, 'trades': total, 'wr': wins/total*100 if total > 0 else 0}

# === CONTROLLED SAVAGE MODE ===
def controlled_savage(df, symbol):
    capital = 100
    base_risk = 0.04
    risk = base_risk
    wins = losses = 0
    last_20 = []

    df = df.copy()
    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
    daily_start = capital
    week_start = capital

    for i in range(11, len(df) - 2):
        row = df.iloc[i]
        if pd.isna(row.get('atr')) or row.get('atr', 0) == 0:
            continue

        # Stops
        if capital <= daily_start * 0.9:
            break
        if capital <= week_start * 0.8:
            break

        # Regime filter
        if len(last_20) >= 20:
            wr = sum(1 for x in last_20[-20:] if x > 0) / 20
            if wr < 0.35:
                risk = base_risk * 0.5
            elif wr > 0.55:
                risk = min(0.06, base_risk * 1.25)
            else:
                risk = base_risk

        if row.get('swing') == 'SWING_HIGH':
            entry = df.iloc[i+1]['open']
            stop = entry + row['atr']
            target = entry - row['atr'] * RR
            next_close = df.iloc[i+1]['close']

            if next_close >= stop:
                capital *= (1 - risk)
                losses += 1
                last_20.append(-risk)
                risk = base_risk
            elif next_close <= target:
                capital *= (1 + risk * RR)
                wins += 1
                last_20.append(risk * RR)

        elif row.get('swing') == 'SWING_LOW':
            entry = df.iloc[i+1]['open']
            stop = entry - row['atr']
            target = entry + row['atr'] * RR
            next_close = df.iloc[i+1]['close']

            if next_close <= stop:
                capital *= (1 - risk)
                losses += 1
                last_20.append(-risk)
                risk = base_risk
            elif next_close >= target:
                capital *= (1 + risk * RR)
                wins += 1
                last_20.append(risk * RR)

    total = wins + losses
    return {'capital': capital, 'wins': wins, 'losses': losses, 'trades': total, 'wr': wins/total*100 if total > 0 else 0}

# === RUN ===
print("Running backtests...")
results = []

for symbol in SYMBOLS:
    print(f"  {symbol}...")
    df = get_data(symbol)
    if df is None:
        continue
    df = detect_swings(df)

    chaos = chaos_max(df.copy(), symbol)
    ctrl = controlled_savage(df.copy(), symbol)

    results.append({
        'symbol': symbol,
        'chaos': chaos,
        'ctrl': ctrl
    })

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = '''📊 CHAOS-MAX vs CONTROLLED SAVAGE
Backtest Results - Max History

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚔️ CHAOS-MAX MODE
15% base | +25% win | Max 25% | Daily -40%'''

for r in results:
    c = r['chaos']
    msg += f"\n{r['symbol']}: ${c['capital']:,.0f} | {c['trades']} trades | WR: {c['wr']:.0f}%"

msg += '''
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🧠 CONTROLLED SAVAGE
4% base | +50% after 2wins | Max 6%
Regime filter | Daily -10% | Weekly -20%'''

for r in results:
    c = r['ctrl']
    msg += f"\n{r['symbol']}: ${c['capital']:,.0f} | {c['trades']} trades | WR: {c['wr']:.0f}%"

msg += '''

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nDone!")
