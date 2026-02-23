#!/usr/bin/env python3
"""Backtest with RSI Filter: RSI < 20 for LONG, RSI > 80 for SHORT"""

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

def calculate_rsi(prices, period=14):
    """Calculate RSI"""
    delta = prices.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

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
        df = df.tail(hours * 12)
        df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
        df['rsi'] = calculate_rsi(df['close']).fillna(50)
        df = detect_swings(df)

        capital = 100
        trades = wins = losses = 0
        position = None

        for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
            row = df.iloc[i]
            rsi = row['rsi']

            if position is None:
                if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0: continue

                entry = row['close'] * (1 + 0.0003 + FEE_PCT + SLIPPAGE)

                # RSI FILTER
                if row['swing'] == 'SWING_HIGH' and rsi > 80:  # SHORT
                    position = {'dir': 'SHORT', 'stop': entry + row['atr'] * (1 + SLIPPAGE), 'target': entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)}
                elif row['swing'] == 'SWING_LOW' and rsi < 20:  # LONG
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

print("Running backtest with RSI filter...")
print("LONG: Swing Low + RSI < 20")
print("SHORT: Swing High + RSI > 80")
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

msg = f'''📊 BACKTEST WITH RSI FILTER

📈 Settings:
- Risk: 5%
- RR: 1:3
- LONG: Swing Low + RSI < 20
- SHORT: Swing High + RSI > 80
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
