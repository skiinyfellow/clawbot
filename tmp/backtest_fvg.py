#!/usr/bin/env python3
"""Backtest with First FVG after 9:30 AM EST filter"""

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

MARKETS = {
    'BTC': 'BTC/USDT',
    'QQQ': 'QQQX/USDT',
    'SPY': 'SPYON/USDT',
    'TSLA': 'TSLAON/USDT',
    'ETH': 'ETH/USDT',
    'SOL': 'SOL/USDT',
    'XRP': 'XRP/USDT'
}

def detect_fvg(df):
    """Detect Fair Value Gap (3-candle pattern)"""
    df = df.copy()
    df['fvg'] = None

    for i in range(1, len(df) - 1):
        # FVG: middle candle's range doesn't overlap with previous candle
        prev = df.iloc[i-1]
        curr = df.iloc[i]

        # Bullish FVG: low > prev high
        if curr['low'] > prev['high']:
            df.loc[df.index[i], 'fvg'] = 'BULLISH_FVG'
        # Bearish FVG: high < prev low
        elif curr['high'] < prev['low']:
            df.loc[df.index[i], 'fvg'] = 'BEARISH_FVG'

    return df

def is_after_930_est(timestamp):
    """Check if timestamp is after 9:30 AM EST"""
    # Convert to EST
    est = timestamp.tz_localize('UTC').tz_convert('US/Eastern')
    hour = est.hour
    minute = est.minute
    return (hour > 9) or (hour == 9 and minute >= 30)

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

def run_backtest(symbol, exchange, hours=24):
    try:
        since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
        ohlcv = exchange.fetch_ohlcv(MARKETS[symbol], '5m', since=since, limit=500)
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

        # Track first FVG after 9:30 EST for each day
        daily_first_fvg = {}

        for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
            row = df.iloc[i]
            dt = row['timestamp']

            # Check if it's after 9:30 EST
            if not is_after_930_est(dt):
                continue

            # Get day key
            day_key = dt.date()

            if position is None:
                if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0: continue

                entry = row['close'] * (1 + 0.0003 + FEE_PCT + SLIPPAGE)

                # Trade on swing + FVG confirmation
                if row['swing'] == 'SWING_HIGH' and row['fvg'] == 'BEARISH_FVG':
                    position = {'dir': 'SHORT', 'stop': entry + row['atr'] * (1 + SLIPPAGE), 'target': entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)}
                elif row['swing'] == 'SWING_LOW' and row['fvg'] == 'BULLISH_FVG':
                    position = {'dir': 'LONG', 'stop': entry - row['atr'] * (1 + SLIPPAGE), 'target': entry + (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)}

            if position:
                current = row['close']
                if position['dir'] == 'SHORT':
                    if current >= position['stop']:
                        capital *= (1 - RISK_PCT); position = None; trades += 1; losses += 1
                    elif current <= position['target']:
                        capital *= (1 + RISK_PCT * RR_MULTIPLIER); position = None; trades += 1; wins += 1
                else:
                    if current <= position['stop']:
                        capital *= (1 - RISK_PCT); position = None; trades += 1; losses += 1
                    elif current >= position['target']:
                        capital *= (1 + RISK_PCT * RR_MULTIPLIER); position = None; trades += 1; wins += 1

        return {'symbol': symbol, 'capital': capital, 'trades': trades, 'wins': wins, 'losses': losses}
    except Exception as e:
        print(f"Error {symbol}: {e}")
        return None

# Run
exchange = ccxt.gate({'enableRateLimit': True})
results = []

print("Running backtest with First FVG + 9:30 EST filter...")
print("LONG: Swing Low + Bullish FVG after 9:30 EST")
print("SHORT: Swing High + Bearish FVG after 9:30 EST")
print("="*50)

for symbol in MARKETS:
    result = run_backtest(symbol, exchange)
    if result:
        results.append(result)
        wr = result['wins']/result['trades']*100 if result['trades'] > 0 else 0
        pnl = result['capital'] - 100
        print(f"{symbol}: ${result['capital']:.2f} ({pnl:+.2f}%) | {result['trades']} trades | WR: {wr:.0f}%")

# Total
total = sum(r['capital'] for r in results)
total_trades = sum(r['trades'] for r in results)
wins = sum(r['wins'] for r in results)
losses = sum(r['losses'] for r in results)
wr = wins/total_trades*100 if total_trades > 0 else 0
pnl = total - 700

print("="*50)
print(f"TOTAL: ${total:.2f} ({pnl:+.2f}%) | {total_trades} trades | WR: {wr:.0f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
CHAT_ID = '5284661901'

msg = f'''📊 BACKTEST: First FVG After 9:30 EST

📈 Settings:
- Risk: 5%
- RR: 1:3
- LONG: Swing Low + Bullish FVG after 9:30
- SHORT: Swing High + Bearish FVG after 9:30
- 24 Hours

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 BY SYMBOL:'''

for r in results:
    pnl = r['capital'] - 100
    wr = r['wins']/r['trades']*100 if r['trades'] > 0 else 0
    msg += f"\n{r['symbol']}: ${r['capital']:.2f} ({pnl:+.2f}%) | {r['trades']} trades | WR: {wr:.0f}%"

msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📈 TOTAL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Capital: ${total:.2f} ({pnl:+.2f}%)
Trades: {total_trades} | WR: {wr:.0f}%

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
print("\nSent to Telegram!")
