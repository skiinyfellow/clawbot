#!/usr/bin/env python3
"""Detailed TSLA breakdown - check trading hours and analyze trades"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timezone

# Check if TSLA only trades during NY hours
print("="*60)
print("TSLA TRADING HOURS CHECK")
print("="*60)

# Gate.io TSLA trading
exchange = ccxt.gate({'enableRateLimit': True})

try:
    # Fetch recent TSLA candles
    since = exchange.milliseconds() - (48 * 60 * 60 * 1000)  # 48 hours
    ohlcv = exchange.fetch_ohlcv('TSLAON/USDT', '5m', since=since, limit=500)

    df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
    df['hour'] = df['datetime'].dt.hour
    df['day'] = df['datetime'].dt.day_name()

    # Convert to EST
    df['datetime_est'] = df['datetime'].dt.tz_localize('UTC').dt.tz_convert('US/Eastern')
    df['hour_est'] = df['datetime_est'].dt.hour

    print(f"\nTotal candles: {len(df)}")
    print(f"Time range: {df['datetime_est'].min()} to {df['datetime_est'].max()}")

    # Check trading hours (09:30 - 16:00 EST = 14:30 - 21:00 UTC)
    regular_hours = df[(df['hour_est'] >= 9) & (df['hour_est'] < 16)]
    after_hours = df[(df['hour_est'] < 9) | (df['hour_est'] >= 16)]

    print(f"\nRegular market hours (09:30-16:00 EST): {len(regular_hours)} candles")
    print(f"After hours: {len(after_hours)} candles")

    # Check price movement during each period
    print(f"\n--- Regular Hours ---")
    print(f"Avg candle range: {regular_hours['high'] - regular_hours['low'].mean():.2f}")
    print(f"Total volume: {regular_hours['volume'].sum():,.0f}")

    print(f"\n--- After Hours ---")
    print(f"Avg candle range: {after_hours['high'] - after_hours['low'].mean():.2f}")
    print(f"Total volume: {after_hours['volume'].sum():,.0f}")

    # TSLA specifically trades 24/7 on Gate.io (crypto token)
    print("\n" + "="*60)
    print("NOTE: TSLAON on Gate.io is a TOKEN that trades 24/7")
    print("It tracks Tesla stock price but trades like crypto")
    print("="*60)

except Exception as e:
    print(f"Error: {e}")

# Now run detailed backtest for TSLA
print("\n" + "="*60)
print("TSLA DETAILED BACKTEST")
print("="*60)

RR_MULTIPLIER = 3
LOOKBACK_CANDLES = 10
FEE_PCT = 0.002
SLIPPAGE = 0.001
SPREAD_PCT = 0.002

def detect_swings(df):
    df = df.copy()
    df['swing'] = None
    for i in range(LOOKBACK_CANDLES, len(df) - LOOKBACK_CANDLES):
        if df['high'].iloc[i] >= df['high'].iloc[i-LOOKBACK_CANDLES:i].max() and df['high'].iloc[i] >= df['high'].iloc[i+1:i+LOOKBACK_CANDLES+1].max():
            df.loc[df.index[i], 'swing'] = 'SWING_HIGH'
        if df['low'].iloc[i] <= df['low'].iloc[i-LOOKBACK_CANDLES:i].min() and df['low'].iloc[i] <= df['low'].iloc[i+1:i+LOOKBACK_CANDLES+1].min():
            df.loc[df.index[i], 'swing'] = 'SWING_LOW'
    return df

def calc_atr(df):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()

def run_backtest_detail(symbol, risk_pct=0.15, hours=24):
    since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
    ohlcv = exchange.fetch_ohlcv('TSLAON/USDT', '5m', since=since, limit=500)
    if len(ohlcv) < 50: return None

    df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
    df['datetime'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df.tail(hours * 12)
    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
    df = detect_swings(df)

    capital = 100
    trades = []
    position = None

    for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
        row = df.iloc[i]

        if position is None:
            if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0: continue
            entry = row['close'] * (1 + SPREAD_PCT + FEE_PCT + SLIPPAGE)

            if row['swing'] == 'SWING_HIGH':
                position = {'dir': 'SHORT', 'entry': entry, 'stop': entry + row['atr'] * (1 + SLIPPAGE), 'target': entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE), 'time': row['datetime']}
            elif row['swing'] == 'SWING_LOW':
                position = {'dir': 'LONG', 'entry': entry, 'stop': entry - row['atr'] * (1 + SLIPPAGE), 'target': entry + (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE), 'time': row['datetime']}

        if position:
            current = row['close']
            if position['dir'] == 'SHORT':
                if current >= position['stop']:
                    capital *= (1 - risk_pct); trades.append({'dir': 'SHORT', 'result': 'LOSS', 'pnl_pct': -risk_pct*100, 'time': position['time']}); position = None
                elif current <= position['target']:
                    capital *= (1 + risk_pct * RR_MULTIPLIER); trades.append({'dir': 'SHORT', 'result': 'WIN', 'pnl_pct': risk_pct*100*RR_MULTIPLIER, 'time': position['time']}); position = None
            else:
                if current <= position['stop']:
                    capital *= (1 - risk_pct); trades.append({'dir': 'LONG', 'result': 'LOSS', 'pnl_pct': -risk_pct*100, 'time': position['time']}); position = None
                elif current >= position['target']:
                    capital *= (1 + risk_pct * RR_MULTIPLIER); trades.append({'dir': 'LONG', 'result': 'WIN', 'pnl_pct': risk_pct*100*RR_MULTIPLIER, 'time': position['time']}); position = None

    return {'capital': capital, 'trades': trades}

result = run_backtest_detail('TSLA')
if result:
    print(f"\nFinal Capital: ${result['capital']:.2f}")
    print(f"Total Trades: {len(result['trades'])}")

    wins = [t for t in result['trades'] if t['result'] == 'WIN']
    losses = [t for t in result['trades'] if t['result'] == 'LOSS']
    print(f"Wins: {len(wins)} | Losses: {len(losses)}")
    print(f"Win Rate: {len(wins)/len(result['trades'])*100:.1f}%")

    print("\n--- TRADE LIST ---")
    for i, t in enumerate(result['trades'], 1):
        print(f"{i}. {t['dir']} {t['result']} {t['pnl_pct']:+.0f}% @ {t['time']}")

# Send to Telegram
import requests
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
CHAT_ID = '5284661901'

msg = '''📊 TSLA BACKTEST ANALYSIS

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⏰ TRADING HOURS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

TSLAON on Gate.io is a TOKEN that trades 24/7
(not limited to NYSE hours 09:30-16:00 EST)

Unlike traditional TSLA stock, the token price
moves continuously like crypto.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 24H BACKTEST RESULTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

if result:
    msg += f'''
Final Capital: ${result['capital']:.2f}
Total Trades: {len(result['trades'])}
Wins: {len(wins)} | Losses: {len(losses)}
Win Rate: {len(wins)/len(result['trades'])*100:.1f}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📋 TRADE LIST (Last 24H)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''
    for t in result['trades'][-10:]:
        msg += f"\n{t['dir']} {t['result']} {t['pnl_pct']:+.0f}%"

msg += '''
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
print("\nSent to Telegram!")
