#!/usr/bin/env python3
"""
CLAWBOT Backtest: Original Ghost to the Post (No Filter)
"""

import ccxt
import pandas as pd
import numpy as np

# Config
SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']
TIMEFRAME = '5m'
RISK_PCT = 0.03
RR_MULTIPLIER = 3
ATR_PERIOD = 14
FEE_PCT = 0.002
SPREAD_PCT = 0.0003
SLIPPAGE_BUFFER = 0.001

gate = ccxt.gate({'enableRateLimit': True})
kucoin = ccxt.kucoin({'enableRateLimit': True})

crypto_symbols = {'BTC-USD': ('BTC/USDT', kucoin), 'ETH-USD': ('ETH/USDT', kucoin), 'SOL': ('SOL/USDT', gate), 'XRP': ('XRP/USDT', gate)}
stock_symbols = {'QQQ': ('QQQX/USDT', gate), 'TSLA': ('TSLAON/USDT', gate)}

def fetch_ohlcv(symbol, timeframe, limit=2000):
    if symbol in crypto_symbols:
        cc, ex = crypto_symbols[symbol]
    elif symbol in stock_symbols:
        cc, ex = stock_symbols[symbol]
    else:
        cc = f"{symbol}/USDT"
        ex = gate
    try:
        ohlcv = ex.fetch_ohlcv(cc, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        return df
    except Exception as e:
        print(f"Error: {e}")
        return None

def get_atr(df, period=14):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(period).mean()

def detect_swings(df):
    """Ghost to the Post - no filter"""
    df = df.copy()
    df['swing'] = None
    for i in range(20, len(df)):
        past_highs = df['high'].iloc[i-20:i+1]
        if df['high'].iloc[i] >= past_highs.max():
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
        past_lows = df['low'].iloc[i-20:i+1]
        if df['low'].iloc[i] <= past_lows.min():
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'
    return df

def run_backtest(symbol):
    print(f"\n{'='*50}")
    print(f"Backtesting {symbol}")
    print(f"{'='*50}")

    df = fetch_ohlcv(symbol, TIMEFRAME)
    if df is None or len(df) < 100:
        return None

    print(f"Loaded {len(df)} candles from {df.index[0]} to {df.index[-1]}")

    df['atr'] = get_atr(df, ATR_PERIOD)
    df = detect_swings(df)

    capital = 100
    trades = []
    position = None

    for i in range(50, len(df) - 1):
        current = df.iloc[i]
        next_candle = df.iloc[i + 1]

        if current['swing'] is None or pd.isna(current['atr']):
            continue

        if position:
            entry = position['entry']
            stop = position['stop']
            target = position['target']
            direction = position['direction']

            if direction == 'SHORT':
                if next_candle['low'] <= stop:
                    capital *= (1 - RISK_PCT)
                    trades.append({'result': 'STOP', 'pnl_pct': -RISK_PCT * 100})
                    position = None
                elif next_candle['high'] >= target:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                    trades.append({'result': 'WIN', 'pnl_pct': RISK_PCT * 100 * RR_MULTIPLIER})
                    position = None
            else:
                if next_candle['high'] >= stop:
                    capital *= (1 - RISK_PCT)
                    trades.append({'result': 'STOP', 'pnl_pct': -RISK_PCT * 100})
                    position = None
                elif next_candle['low'] <= target:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                    trades.append({'result': 'WIN', 'pnl_pct': RISK_PCT * 100 * RR_MULTIPLIER})
                    position = None

        if not position:
            entry_price = current['close'] * (1 + SPREAD_PCT + FEE_PCT)
            if current['swing'] == 'SWING_HIGH':
                direction = 'SHORT'
                stop = entry_price + current['atr'] * (1 + SLIPPAGE_BUFFER)
                target = entry_price - (current['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE_BUFFER)
            else:
                direction = 'LONG'
                stop = entry_price - current['atr'] * (1 + SLIPPAGE_BUFFER)
                target = entry_price + (current['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE_BUFFER)
            position = {'entry': entry_price, 'stop': stop, 'target': target, 'direction': direction}

    if position:
        trades.append({'result': 'OPEN', 'pnl_pct': 0})

    if not trades:
        print(f"No trades")
        return None

    wins = len([t for t in trades if t['result'] == 'WIN'])
    losses = len([t for t in trades if t['result'] == 'STOP'])
    total = len(trades)
    win_rate = (wins / total * 100) if total > 0 else 0
    ret = ((capital - 100) / 100) * 100

    print(f"Trades: {total} | Wins: {wins} | Losses: {losses}")
    print(f"Win Rate: {win_rate:.1f}%")
    print(f"Return: {ret:.1f}%")

    return {'symbol': symbol, 'trades': total, 'wins': wins, 'losses': losses, 'win_rate': win_rate, 'return_pct': ret}

print("CLAWBOT Backtest: Original Ghost to the Post")
print(f"Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")

results = []
for symbol in SYMBOLS:
    result = run_backtest(symbol)
    if result:
        results.append(result)

print("\n" + "="*60)
print("ORIGINAL STRATEGY (No Filter)")
print("="*60)
print(f"\n{'Symbol':<10} {'Trades':<8} {'Wins':<6} {'Losses':<8} {'WR%':<8} {'Return%':<10}")
print("-" * 55)
for r in results:
    print(f"{r['symbol']:<10} {r['trades']:<8} {r['wins']:<6} {r['losses']:<8} {r['win_rate']:<8.1f} {r['return_pct']:<10.1f}")

total_trades = sum(r['trades'] for r in results)
total_wins = sum(r['wins'] for r in results)
print(f"\nTotal: {total_trades} trades | {total_wins/(total_trades)*100:.1f}% WR")
