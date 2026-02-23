#!/usr/bin/env python3
"""TSLA Backtest - Multiple Risk Levels"""

import ccxt
import pandas as pd
import requests

RR_MULTIPLIER = 3
LOOKBACK_CANDLES = 10
FEE_PCT = 0.002
SLIPPAGE = 0.001
SPREAD_PCT = 0.002
RISK_LEVELS = [0.01, 0.02, 0.03, 0.05, 0.10, 0.15, 0.50]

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

def run_backtest(risk_pct, hours=24):
    exchange = ccxt.gate({'enableRateLimit': True})
    since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
    ohlcv = exchange.fetch_ohlcv('TSLAON/USDT', '5m', since=since, limit=500)
    if len(ohlcv) < 50: return None

    df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])
    df = df.tail(hours * 12)
    df['atr'] = calc_atr(df).fillna(calc_atr(df).mean())
    df = detect_swings(df)

    capital = 100
    trades = wins = losses = 0
    position = None

    for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
        row = df.iloc[i]
        if position is None:
            if pd.isna(row['swing']) or pd.isna(row['atr']) or row['atr'] == 0: continue
            entry = row['close'] * (1 + SPREAD_PCT + FEE_PCT + SLIPPAGE)
            if row['swing'] == 'SWING_HIGH':
                position = {'dir': 'SHORT', 'stop': entry + row['atr'] * (1 + SLIPPAGE), 'target': entry - (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)}
            elif row['swing'] == 'SWING_LOW':
                position = {'dir': 'LONG', 'stop': entry - row['atr'] * (1 + SLIPPAGE), 'target': entry + (row['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE)}
        if position:
            current = row['close']
            if position['dir'] == 'SHORT':
                if current >= position['stop']:
                    capital *= (1 - risk_pct); position = None; trades += 1; losses += 1
                elif current <= position['target']:
                    capital *= (1 + risk_pct * RR_MULTIPLIER); position = None; trades += 1; wins += 1
            else:
                if current <= position['stop']:
                    capital *= (1 - risk_pct); position = None; trades += 1; losses += 1
                elif current >= position['target']:
                    capital *= (1 + risk_pct * RR_MULTIPLIER); position = None; trades += 1; wins += 1

    return {'capital': capital, 'trades': trades, 'wins': wins, 'losses': losses}

print("Running TSLA backtest...")
results = []
for risk in RISK_LEVELS:
    r = run_backtest(risk)
    if r:
        results.append((risk, r))
        print(f"  {risk*100}%: ${r['capital']:.2f} | {r['trades']} trades | WR: {r['wins']/r['trades']*100:.1f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
CHAT_ID = '5284661901'

msg = '''📊 TSLA 24H BACKTEST (1 Trade at a Time)

💰 Starting: $100
📈 RR: 1:3 | 24 Hours
✅ Costs: Spread 0.2% + Fee 0.2% + Slippage 0.1%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 RESULTS BY RISK LEVEL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for risk, r in results:
    pnl = r['capital'] - 100
    wr = r['wins']/r['trades']*100 if r['trades'] > 0 else 0
    msg += f'''

{risk*100}% RISK:
  Capital: ${r['capital']:.2f} ({pnl:+.2f}%)
  Trades: {r['trades']} | Wins: {r['wins']} | Losses: {r['losses']}
  Win Rate: {wr:.1f}%'''

best = max(results, key=lambda x: x[1][1]['capital'])
msg += f'''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🏆 BEST: {best[0]*100}% Risk
   Final: ${best[1][1]['capital']:.2f}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': CHAT_ID, 'text': msg})
print("\nSent to Telegram!")
