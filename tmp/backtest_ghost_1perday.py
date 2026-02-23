#!/usr/bin/env python3
"""
CLAWBOT Backtest: Original Ghost to the Post
"""

import ccxt
import pandas as pd
import numpy as np

SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP', 'SPY', 'AMD', 'NVDA', 'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'COIN', 'AVAX', 'DOT', 'ADA', 'LINK']
TIMEFRAME = '5m'
RISK_PCT = 0.03
RR_MULTIPLIER = 3
ATR_PERIOD = 14
FEE_PCT = 0.002
SPREAD_PCT = 0.0003
SLIPPAGE_BUFFER = 0.001

gate = ccxt.gate({'enableRateLimit': True})
kucoin = ccxt.kucoin({'enableRateLimit': True})

crypto_symbols = {'BTC-USD': ('BTC/USDT', kucoin), 'ETH-USD': ('ETH/USDT', kucoin), 'SOL': ('SOL/USDT', gate), 'XRP': ('XRP/USDT', gate), 'COIN': ('COIN/USDT', gate), 'AVAX': ('AVAX/USDT', gate), 'DOT': ('DOT/USDT', gate), 'ADA': ('ADA/USDT', gate), 'LINK': ('LINK/USDT', gate)}
stock_symbols = {'QQQ': ('QQQX/USDT', gate), 'TSLA': ('TSLAON/USDT', gate), 'SPY': ('SPYX/USDT', gate), 'AMD': ('AMDUSDT', gate), 'NVDA': ('NVDAUSDT', gate), 'AAPL': ('AAPLUSDT', gate), 'MSFT': ('MSFTUSDT', gate), 'GOOGL': ('GOOGLUSDT', gate), 'AMZN': ('AMZNUSDT', gate), 'META': ('METAUSDT', gate)}

def fetch_ohlcv(symbol, limit=2000):
    if symbol in crypto_symbols:
        cc, ex = crypto_symbols[symbol]
    elif symbol in stock_symbols:
        cc, ex = stock_symbols[symbol]
    else:
        cc = f"{symbol}/USDT"
        ex = gate
    try:
        ohlcv = ex.fetch_ohlcv(cc, TIMEFRAME, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        return df
    except:
        return None

def get_atr(df, period=14):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(period).mean()

def detect_swings(df):
    df = df.copy()
    df['swing'] = None
    traded_today = set()
    for i in range(20, len(df)):
        current = df.iloc[i]
        today_date = current.name.date()
        if today_date in traded_today:
            continue
        past_highs = df['high'].iloc[i-20:i+1]
        is_swing_high = df['high'].iloc[i] >= past_highs.max()
        past_lows = df['low'].iloc[i-20:i+1]
        is_swing_low = df['low'].iloc[i] <= past_lows.min()
        if is_swing_high:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
            traded_today.add(today_date)
        elif is_swing_low:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'
            traded_today.add(today_date)
    return df

def run_backtest(symbol):
    print(f"\n{symbol}")
    df = fetch_ohlcv(symbol)
    if df is None or len(df) < 100:
        return None
    print(f"  {len(df)} candles, {df.index[0]} to {df.index[-1]}")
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
            direction = position['direction']
            if direction == 'SHORT':
                if next_candle['low'] <= position['stop']:
                    capital *= (1 - RISK_PCT)
                    trades.append({'result': 'STOP', 'pnl': -RISK_PCT * 100})
                    position = None
                elif next_candle['high'] >= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                    trades.append({'result': 'WIN', 'pnl': RISK_PCT * 100 * RR_MULTIPLIER})
                    position = None
            else:
                if next_candle['high'] >= position['stop']:
                    capital *= (1 - RISK_PCT)
                    trades.append({'result': 'STOP', 'pnl': -RISK_PCT * 100})
                    position = None
                elif next_candle['low'] <= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                    trades.append({'result': 'WIN', 'pnl': RISK_PCT * 100 * RR_MULTIPLIER})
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
    wins = len([t for t in trades if t['result'] == 'WIN'])
    losses = len([t for t in trades if t['result'] == 'STOP'])
    total = len(trades)
    win_rate = (wins / total * 100) if total > 0 else 0
    ret = ((capital - 100) / 100) * 100
    print(f"  Trades: {total} | WR: {win_rate:.1f}% | Return: {ret:.1f}%")
    return {'symbol': symbol, 'trades': total, 'wins': wins, 'losses': losses, 'win_rate': win_rate, 'return_pct': ret}

print("GHOST TO THE POST - 1 trade per day")
print(f"Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")
results = []
for symbol in SYMBOLS:
    result = run_backtest(symbol)
    if result:
        results.append(result)

print("\n" + "="*50)
print("SUMMARY")
total = sum(r['trades'] for r in results)
wins = sum(r['wins'] for r in results)
print(f"Total: {total} trades | {wins/(total)*100:.1f}% WR")
for r in results:
    print(f"  {r['symbol']}: {r['trades']} trades, {r['win_rate']:.1f}% WR, {r['return_pct']:+.1f}%")
