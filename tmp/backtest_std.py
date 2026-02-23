#!/usr/bin/env python3
"""All Symbols - Standard Ghost to the Post - 5m"""

import ccxt
import pandas as pd
import requests

RR = 3
RISK = 0.15
SYMBOLS = ['BTC', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']
GATE_SYMBOLS = {'BTC': 'BTC/USDT', 'QQQ': 'QQQON/USDT', 'TSLA': 'TSLAON/USDT', 'SOL': 'SOL/USDT', 'ETH': 'ETH/USDT', 'XRP': 'XRP/USDT'}

results = []

for symbol in SYMBOLS:
    print(f"  {symbol}...")

    exchange = ccxt.gate({'enableRateLimit': True})
    gate_sym = GATE_SYMBOLS.get(symbol, f"{symbol}/USDT")
    try:
        ohlcv = exchange.fetch_ohlcv(gate_sym, '5m', limit=2000)
    except:
        print(f"    Skip {symbol}")
        continue

    df = pd.DataFrame(ohlcv, columns=['timestamp','open','high','low','close','volume'])

    # Detect swings
    df['swing_high'] = (df['high'].rolling(21, center=True).max() == df['high']).astype(int)
    df['swing_low'] = (df['low'].rolling(21, center=True).min() == df['low']).astype(int)

    # ATR
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    df['atr'] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()
    df['atr'] = df['atr'].fillna(df['atr'].mean())

    # Backtest
    capital = 100
    wins = losses = 0
    trades_log = []

    for i in range(25, len(df) - 7):
        row = df.iloc[i]
        if row['swing_high'] == 0 and row['swing_low'] == 0:
            continue

        entry = df.iloc[i+1]['close']
        atr = df.iloc[i]['atr']

        if row['swing_high'] == 1:  # SHORT
            stop = entry + atr
            target = entry - atr * RR
            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close >= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    trades_log.append('loss')
                    break
                elif close <= target:
                    capital *= (1 + RISK * RR)
                    wins += 1
                    trades_log.append('win')
                    break
        elif row['swing_low'] == 1:  # LONG
            stop = entry - atr
            target = entry + atr * RR
            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close <= stop:
                    capital *= (1 - RISK)
                    losses += 1
                    trades_log.append('loss')
                    break
                elif close >= target:
                    capital *= (1 + RISK * RR)
                    wins += 1
                    trades_log.append('win')
                    break

    trades = wins + losses
    wr = wins / trades * 100 if trades > 0 else 0

    results.append({
        'symbol': symbol,
        'capital': capital,
        'trades': trades,
        'wr': wr
    })
    print(f"    ${capital:.0f} | {trades} trades | WR: {wr:.0f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'

msg = '''📊 ALL SYMBOLS - 5m BACKTEST
Ghost to the Post (15% risk, 1:3 RR)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    msg += f"\n{r['symbol']}: ${r['capital']:,.0f} | {r['trades']} trades | WR: {r['wr']:.0f}%"

# Summary
total_capital = 1
for r in results:
    total_capital *= r['capital'] / 100

msg += f'''

Total Portfolio: ${total_capital * 100:,.0f} (from $100)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT Ghost to the Post'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nSent to Telegram!")
