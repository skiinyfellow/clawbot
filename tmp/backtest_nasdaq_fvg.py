#!/usr/bin/env python3
"""Backtest NASDAQ only - First FVG after 9:30 AM EST"""

import ccxt
import pandas as pd
import numpy as np
import requests

# Settings
RISK_PCT = 0.05
RR_MULTIPLIER = 3
LOOKBACK_CANDLES = 10
FEE_PCT = 0.002
SLIPPAGE = 0.001

MARKET = 'QQQX/USDT'  # NASDAQ on Gate

def detect_fvg(df):
    """Detect Fair Value Gap"""
    df = df.copy()
    df['fvg'] = None

    for i in range(1, len(df) - 1):
        prev = df.iloc[i-1]
        curr = df.iloc[i]

        # Bullish FVG: low > prev high
        if curr['low'] > prev['high']:
            df.loc[df.index[i], 'fvg'] = 'BULLISH_FVG'
        # Bearish FVG: high < prev low
        elif curr['high'] < prev['low']:
            df.loc[df.index[i], 'fvg'] = 'BEARISH_FVG'

    return df

def is_market_hours(timestamp):
    """Check if timestamp is during market hours (9:30 AM - 4 PM EST)"""
    est = timestamp.tz_localize('UTC').tz_convert('US/Eastern')
    hour = est.hour
    minute = est.minute
    # Market hours: 9:30 - 16:00
    return (hour > 9 or (hour == 9 and minute >= 30)) and hour < 16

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

def run_backtest(hours=24):
    exchange = ccxt.gate({'enableRateLimit': True})

    since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
    ohlcv = exchange.fetch_ohlcv(MARKET, '5m', since=since, limit=500)
    if len(ohlcv) < 50: return None

    df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df.tail(hours * 12)

    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
    df = detect_swings(df)
    df = detect_fvg(df)

    capital = 100
    trades = wins = losses = 0
    position = None

    print(f"Total candles: {len(df)}")

    # Track trades
    trade_log = []

    for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
        row = df.iloc[i]
        dt = row['timestamp']

        # Only trade during market hours
        if not is_market_hours(dt):
            continue

        if position is None:
            if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0: continue

            entry = row['close'] * (1 + 0.0003 + FEE_PCT + SLIPPAGE)

            # Swing High + Bearish FVG = SHORT
            if row['swing'] == 'SWING_HIGH' and row['fvg'] == 'BEARISH_FVG':
                position = {'dir': 'SHORT', 'stop': entry + row['atr'] * (1 + SLIPPAGE), 'target': entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE), 'time': dt}
            # Swing Low + Bullish FVG = LONG
            elif row['swing'] == 'SWING_LOW' and row['fvg'] == 'BULLISH_FVG':
                position = {'dir': 'LONG', 'stop': entry - row['atr'] * (1 + SLIPPAGE), 'target': entry + (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE), 'time': dt}

        if position:
            current = row['close']
            if position['dir'] == 'SHORT':
                if current >= position['stop']:
                    capital *= (1 - RISK_PCT); trade_log.append({'dir': 'SHORT', 'result': 'LOSS', 'time': dt}); position = None; trades += 1; losses += 1
                elif current <= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER); trade_log.append({'dir': 'SHORT', 'result': 'WIN', 'time': dt}); position = None; trades += 1; wins += 1
            else:
                if current <= position['stop']:
                    capital *= (1 - RISK_PCT); trade_log.append({'dir': 'LONG', 'result': 'LOSS', 'time': dt}); position = None; trades += 1; losses += 1
                elif current >= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER); trade_log.append({'dir': 'LONG', 'result': 'WIN', 'time': dt}); position = None; trades += 1; wins += 1

    return {'capital': capital, 'trades': trades, 'wins': wins, 'losses': losses, 'log': trade_log}

# Run
print("Running NASDAQ backtest...")
print("First FVG + Market Hours (9:30-16:00 EST)")
print("="*50)

result = run_backtest()

if result:
    wr = result['wins']/result['trades']*100 if result['trades'] > 0 else 0
    pnl = result['capital'] - 100
    print(f"\nNASDAQ: ${result['capital']:.2f} ({pnl:+.2f}%)")
    print(f"Trades: {result['trades']} | Wins: {result['wins']} | Losses: {result['losses']}")
    print(f"Win Rate: {wr:.0f}%")

    print("\n--- Trade Log ---")
    for t in result['log']:
        print(f"{t['time']} | {t['dir']} | {t['result']}")

    # Send to Telegram
    TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
    CHAT_ID = '5284661901'

    msg = f'''📊 NASDAQ BACKTEST

📈 First FVG After 9:30 EST
- Risk: 5%
- RR: 1:3
- Market Hours: 9:30-16:00 EST

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 RESULTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Capital: ${result['capital']:.2f} ({pnl:+.2f}%)
Trades: {result['trades']}
Wins: {result['wins']} | Losses: {result['losses']}
Win Rate: {wr:.0f}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📋 TRADES'''

    for t in result['log']:
        msg += f"\n{t['time']} | {t['dir']} | {t['result']}"

    msg += '''

🤖 CLAWBOT'''

    requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
    print("\nSent to Telegram!")
else:
    print("Error running backtest")
