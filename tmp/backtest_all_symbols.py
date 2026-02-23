#!/usr/bin/env python3
"""All Symbols - CHAOS-MAX vs CONTROLLED SAVAGE - 5m"""

import ccxt
import pandas as pd
import requests

RR = 3
SYMBOLS = ['BTC', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']
GATE_SYMBOLS = {'BTC': 'BTC/USDT', 'QQQ': 'QQQON/USDT', 'TSLA': 'TSLAON/USDT', 'SOL': 'SOL/USDT', 'ETH': 'ETH/USDT', 'XRP': 'XRP/USDT'}

results = []

for symbol in SYMBOLS:
    print(f"  {symbol}...")

    # Get data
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

    # === CHAOS-MAX ===
    capital_c = 100
    risk_c = 0.15
    wins_c = losses_c = 0

    for i in range(25, len(df) - 7):
        row = df.iloc[i]
        if row['swing_high'] == 0 and row['swing_low'] == 0:
            continue

        entry = df.iloc[i+1]['close']
        atr = df.iloc[i]['atr']

        if row['swing_high'] == 1:
            stop = entry + atr
            target = entry - atr * RR
            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close >= stop:
                    capital_c *= (1 - risk_c)
                    losses_c += 1
                    risk_c = 0.15
                    break
                elif close <= target:
                    capital_c *= (1 + risk_c * RR)
                    wins_c += 1
                    risk_c = min(0.25, risk_c * 1.25)
                    break
        elif row['swing_low'] == 1:
            stop = entry - atr
            target = entry + atr * RR
            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close <= stop:
                    capital_c *= (1 - risk_c)
                    losses_c += 1
                    risk_c = 0.15
                    break
                elif close >= target:
                    capital_c *= (1 + risk_c * RR)
                    wins_c += 1
                    risk_c = min(0.25, risk_c * 1.25)
                    break

    trades_c = wins_c + losses_c
    wr_c = wins_c / trades_c * 100 if trades_c > 0 else 0

    # === CONTROLLED SAVAGE ===
    capital_s = 100
    base_risk = 0.04
    risk_s = base_risk
    wins_s = losses_s = 0
    last_20 = []

    for i in range(25, len(df) - 7):
        row = df.iloc[i]
        if row['swing_high'] == 0 and row['swing_low'] == 0:
            continue

        if len(last_20) >= 20:
            wr = sum(1 for x in last_20[-20:] if x > 0) / 20
            if wr < 0.35:
                risk_s = base_risk * 0.5
            elif wr > 0.55:
                risk_s = min(0.06, base_risk * 1.25)
            else:
                risk_s = base_risk

        entry = df.iloc[i+1]['close']
        atr = df.iloc[i]['atr']

        if row['swing_high'] == 1:
            stop = entry + atr
            target = entry - atr * RR
            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close >= stop:
                    capital_s *= (1 - risk_s)
                    losses_s += 1
                    last_20.append(-risk_s)
                    risk_s = base_risk
                    break
                elif close <= target:
                    capital_s *= (1 + risk_s * RR)
                    wins_s += 1
                    last_20.append(risk_s * RR)
                    break
        elif row['swing_low'] == 1:
            stop = entry - atr
            target = entry + atr * RR
            for j in range(i+1, min(i+7, len(df))):
                close = df.iloc[j]['close']
                if close <= stop:
                    capital_s *= (1 - risk_s)
                    losses_s += 1
                    last_20.append(-risk_s)
                    risk_s = base_risk
                    break
                elif close >= target:
                    capital_s *= (1 + risk_s * RR)
                    wins_s += 1
                    last_20.append(risk_s * RR)
                    break

    trades_s = wins_s + losses_s
    wr_s = wins_s / trades_s * 100 if trades_s > 0 else 0

    results.append({
        'symbol': symbol,
        'chaos': {'capital': capital_c, 'trades': trades_c, 'wr': wr_c},
        'savage': {'capital': capital_s, 'trades': trades_s, 'wr': wr_s}
    })
    print(f"    CHAOS: ${capital_c:.0f} | {trades_c} trades | WR: {wr_c:.0f}%")
    print(f"    SAVAGE: ${capital_s:.0f} | {trades_s} trades | WR: {wr_s:.0f}%")

# Send to Telegram
TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'

msg = '''📊 ALL SYMBOLS - 5m BACKTEST
Ghost to the Post

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚔️ CHAOS-MAX MODE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    c = r['chaos']
    msg += f"\n{r['symbol']}: ${c['capital']:,.0f} | {c['trades']} trades | WR: {c['wr']:.0f}%"

msg += '''
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🧠 CONTROLLED SAVAGE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━'''

for r in results:
    s = r['savage']
    msg += f"\n{r['symbol']}: ${s['capital']:,.0f} | {s['trades']} trades | WR: {s['wr']:.0f}%"

msg += '''

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🤖 CLAWBOT'''

requests.post(f'https://api.telegram.org/bot{TOKEN}/sendMessage', data={'chat_id': '5284661901', 'text': msg})
print("\nSent to Telegram!")
