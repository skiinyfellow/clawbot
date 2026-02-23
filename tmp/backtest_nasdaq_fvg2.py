#!/usr/bin/env python3
"""Backtest NASDAQ - Trade first FVG during market hours"""

import ccxt
import pandas as pd
import numpy as np
import requests

RISK_PCT = 0.05
RR_MULTIPLIER = 3
FEE_PCT = 0.002
SLIPPAGE = 0.001

MARKET = 'QQQX/USDT'

def detect_fvg(df):
    df = df.copy()
    df['fvg'] = None
    for i in range(1, len(df) - 1):
        prev = df.iloc[i-1]
        curr = df.iloc[i]
        if curr['low'] > prev['high']:
            df.loc[df.index[i], 'fvg'] = 'BULLISH'
        elif curr['high'] < prev['low']:
            df.loc[df.index[i], 'fvg'] = 'BEARISH'
    return df

def calc_atr(df):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()

def is_market_hours(ts):
    est = ts.tz_localize('UTC').tz_convert('US/Eastern')
    return (est.hour > 9 or (est.hour == 9 and est.minute >= 30)) and est.hour < 16

def run_backtest(hours=24):
    exchange = ccxt.gate({'enableRateLimit': True})
    since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
    ohlcv = exchange.fetch_ohlcv(MARKET, '5m', since=since, limit=500)

    df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df.tail(hours * 12)
    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
    df = detect_fvg(df)

    capital = 100
    trades = wins = losses = 0
    position = None
    log = []

    for i in range(2, len(df) - 1):
        row = df.iloc[i]
        if not is_market_hours(row['timestamp']):
            continue

        if position is None:
            if pd.isna(row['atr']) or row['atr'] == 0: continue
            entry = row['close'] * (1 + 0.0003 + FEE_PCT + SLIPPAGE)

            # Just FVG, no swing required
            if row['fvg'] == 'BULLISH':  # LONG
                position = {'dir': 'LONG', 'stop': entry - row['atr'] * (1 + SLIPPAGE), 'target': entry + row['atr'] * RR_MULTIPLIER}
            elif row['fvg'] == 'BEARISH':  # SHORT
                position = {'dir': 'SHORT', 'stop': entry + row['atr'] * (1 + SLIPPAGE), 'target': entry - row['atr'] * RR_MULTIPLIER}

        if position:
            if position['dir'] == 'SHORT':
                if row['close'] >= position['stop']:
                    capital *= (1 - RISK_PCT); log.append({'d': 'SHORT', 'r': 'LOSS'}); position = None; trades += 1; losses += 1
                elif row['close'] <= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER); log.append({'d': 'SHORT', 'r': 'WIN'}); position = None; trades += 1; wins += 1
            else:
                if row['close'] <= position['stop']:
                    capital *= (1 - RISK_PCT); log.append({'d': 'LONG', 'r': 'LOSS'}); position = None; trades += 1;
                elif row['close'] >= position['target']:
 losses += 1                    capital *= (1 + RISK_PCT * RR_MULTIPLIER); log.append({'d': 'LONG', 'r': 'WIN'}); position = None; trades += 1; wins += 1

    return {'capital': capital, 'trades': trades, 'wins': wins, 'losses': losses, 'log': log}

result = run_backtest()
wr = result['wins']/result['trades']*100 if result['trades'] > 0 else 0
print(f"NASDAQ: ${result['capital']:.2f} ({result['capital']-100:+.2f}%) | {result['trades']} trades | WR: {wr:.0f}%")

for t in result['log']:
    print(f"  {t['d']} {t['r']}")

TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
msg = f'''📊 NASDAQ BACKTEST (First FVG)

📈 First FVG during market hours (9:30-16:00 EST)
Risk: 5% | RR: 1:3

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 RESULTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Capital: ${result['capital']:.2f} ({result['capital']-100:+.2f}%)
Trades: {result['trades']} | WR: {wr:.0f}%'''

for t in result['log']:
    msg += f"\n{t['d']} {t['r']}"

msg += '\n\n🤖 CLAWBOT'

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("Sent!")
