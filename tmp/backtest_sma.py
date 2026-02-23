#!/usr/bin/env python3
"""
CLAWBOT Backtest: SMA 18/360 Crossover
- LONG: SMA 18 crosses above SMA 360
- SHORT: SMA 18 crosses below SMA 360
"""

import ccxt
import pandas as pd
import numpy as np

# Config
SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP', 'SPY', 'AMD', 'NVDA', 'AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'NFLX', 'COIN', 'AVAX', 'DOT', 'ADA', 'LINK']
TIMEFRAME = '5m'
RISK_PCT = 0.03
RR_MULTIPLIER = 3
ATR_PERIOD = 14
FEE_PCT = 0.002
SPREAD_PCT = 0.0003
SLIPPAGE_BUFFER = 0.001

gate = ccxt.gate({'enableRateLimit': True})
kucoin = ccxt.kucoin({'enableRateLimit': True})

crypto_symbols = {
    'BTC-USD': ('BTC/USDT', kucoin),
    'ETH-USD': ('ETH/USDT', kucoin),
    'SOL': ('SOL/USDT', gate),
    'XRP': ('XRP/USDT', gate),
    'COIN': ('COIN/USDT', gate),
    'AVAX': ('AVAX/USDT', gate),
    'DOT': ('DOT/USDT', gate),
    'ADA': ('ADA/USDT', gate),
    'LINK': ('LINK/USDT', gate),
}
stock_symbols = {
    'QQQ': ('QQQX/USDT', gate),
    'TSLA': ('TSLAON/USDT', gate),
    'SPY': ('SPYX/USDT', gate),
    'AMD': ('AMDUSDT', gate),
    'NVDA': ('NVDAUSDT', gate),
    'AAPL': ('AAPLUSDT', gate),
    'MSFT': ('MSFTUSDT', gate),
    'GOOGL': ('GOOGLUSDT', gate),
    'AMZN': ('AMZNUSDT', gate),
    'META': ('METAUSDT', gate),
    'NFLX': ('NFLXUSDT', gate),
}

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

def detect_sma_crossover(df, fast=18, slow=360):
    """SMA Crossover Signal"""
    df = df.copy()
    df['sma_fast'] = df['close'].rolling(fast).mean()
    df['sma_slow'] = df['close'].rolling(slow).mean()
    df['swing'] = None

    if len(df) < slow + 10:
        return df

    for i in range(slow, len(df)):
        current_fast = df['sma_fast'].iloc[i]
        current_slow = df['sma_slow'].iloc[i]
        prev_fast = df['sma_fast'].iloc[i-1]
        prev_slow = df['sma_slow'].iloc[i-1]

        if pd.isna(current_fast) or pd.isna(current_slow):
            continue

        # LONG: Fast crosses above Slow
        if prev_fast <= prev_slow and current_fast > current_slow:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'
        # SHORT: Fast crosses below Slow
        elif prev_fast >= prev_slow and current_fast < current_slow:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'

    return df

def run_backtest(symbol):
    print(f"\n{'='*50}")
    print(f"Backtesting {symbol}")
    print(f"{'='*50}")

    df = fetch_ohlcv(symbol, TIMEFRAME)
    if df is None or len(df) < 400:
        return None

    print(f"Loaded {len(df)} candles from {df.index[0]} to {df.index[-1]}")

    df['atr'] = get_atr(df, ATR_PERIOD)
    df = detect_sma_crossover(df, 18, 360)

    capital = 100
    trades = []
    position = None

    for i in range(370, len(df) - 1):
        current = df.iloc[i]
        next_candle = df.iloc[i + 1]

        if current['swing'] is None or pd.isna(current['atr']):
            continue

        if position:
            direction = position['direction']
            if direction == 'SHORT':
                if next_candle['low'] <= position['stop']:
                    capital *= (1 - RISK_PCT)
                    trades.append({'result': 'STOP', 'pnl_pct': -RISK_PCT * 100})
                    position = None
                elif next_candle['high'] >= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                    exit_price = next_candle['high'] if direction == 'SHORT' else next_candle['low']
                    pnl_points = (position['entry'] - exit_price) if direction == 'SHORT' else (exit_price - position['entry'])
                    trades.append({'result': 'WIN', 'pnl_pct': RISK_PCT * 100 * RR_MULTIPLIER, 'entry': position['entry'], 'exit': exit_price, 'points': pnl_points})
                    position = None
            else:
                if next_candle['high'] >= position['stop']:
                    capital *= (1 - RISK_PCT)
                    exit_price = next_candle['high']
                    pnl_points = (position['entry'] - exit_price) if direction == 'SHORT' else (exit_price - position['entry'])
                    trades.append({'result': 'STOP', 'pnl_pct': -RISK_PCT * 100, 'entry': position['entry'], 'exit': exit_price, 'points': pnl_points})
                    position = None
                elif next_candle['low'] <= position['target']:
                    capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                    exit_price = next_candle['low']
                    pnl_points = (position['entry'] - exit_price) if direction == 'SHORT' else (exit_price - position['entry'])
                    trades.append({'result': 'WIN', 'pnl_pct': RISK_PCT * 100 * RR_MULTIPLIER, 'entry': position['entry'], 'exit': exit_price, 'points': pnl_points})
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
        trades.append({'result': 'OPEN', 'pnl_pct': 0, 'points': 0})

    # Print all trades with dollar PnL
    print("\n--- TRADES ---")
    sim_capital = 100
    total_points = 0
    for i, t in enumerate(trades):
        if t['result'] != 'OPEN':
            pnl_dollar = sim_capital * (t['pnl_pct'] / 100)
            sim_capital += pnl_dollar
            points = t.get('points', 0)
            total_points += points
            print(f"Trade {i+1}: {t['result']} | PnL: {t['pnl_pct']:+.1f}% (${pnl_dollar:+.2f}) | Points: {points:+.2f} | Cap: ${sim_capital:.2f}")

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
    print(f"Total Points: {total_points:+.2f}")
    print(f"Final Capital: ${sim_capital:.2f}")

    return {'symbol': symbol, 'trades': total, 'wins': wins, 'losses': losses, 'win_rate': win_rate, 'return_pct': ret, 'points': total_points, 'final_capital': sim_capital}

print("CLAWBOT Backtest: SMA 18/360 Crossover")
print("LONG: SMA 18 crosses above SMA 360")
print("SHORT: SMA 18 crosses below SMA 360")
print(f"Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")

results = []
for symbol in SYMBOLS:
    result = run_backtest(symbol)
    if result:
        results.append(result)

print("\n" + "="*60)
print("SMA 18/360 CROSSOVER")
print("="*60)
print(f"\n{'Symbol':<10} {'Trades':<8} {'Wins':<6} {'Losses':<8} {'WR%':<8} {'Points':<12} {'Return%':<10}")
print("-" * 70)
for r in results:
    pts = r.get('points', 0)
    print(f"{r['symbol']:<10} {r['trades']:<8} {r['wins']:<6} {r['losses']:<8} {r['win_rate']:<8.1f} {pts:<+12.2f} {r['return_pct']:<10.1f}")

total_trades = sum(r['trades'] for r in results)
total_wins = sum(r['wins'] for r in results)
total_points = sum(r.get('points', 0) for r in results)
total_capital = sum(r.get('final_capital', 100) for r in results)
if total_trades > 0:
    print(f"\nTotal: {total_trades} trades | {total_wins/(total_trades)*100:.1f}% WR")
    print(f"Total Points: {total_points:+.2f}")
    print(f"Total Capital (each started $100): ${total_capital:.2f}")
