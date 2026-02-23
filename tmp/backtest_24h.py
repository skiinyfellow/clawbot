#!/usr/bin/env python3
"""
24-Hour Backtest for CLAWBOT Ghost to the Post Strategy
Markets: BTC, NASDAQ, SPY, TSLA, SOL, ETH
Risk: 1% per trade
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json

# Settings
RISK_PCT = 0.01  # 1% risk per trade
RR_MULTIPLIER = 3  # 1:3 Risk:Reward
LOOKBACK_CANDLES = 10  # 10 candles left + 10 right = 21 candle pivot

# Exchange fees (Gate.io)
FEE_PCT = 0.002  # Gate 0.2%
SPREAD_PCT = {
    'BTC': 0.0001,
    'QQQ': 0.0003,
    'SPY': 0.0013,
    'TSLA': 0.002,
    'ETH': 0.0001,
    'SOL': 0.0005
}
SLIPPAGE = 0.001  # 0.1% slippage

# Markets to test (using Gate.io stock tokens for US stocks)
MARKETS = {
    'BTC': 'BTC/USDT',
    'QQQ': 'QQQX/USDT',  # NASDAQ on Gate
    'SPY': 'SPYON/USDT',  # SPY on Gate
    'TSLA': 'TSLAON/USDT',  # TSLA on Gate
    'ETH': 'ETH/USDT',
    'SOL': 'SOL/USDT'
}

def detect_swing_high_low(df):
    """Detect swing high/low using 10 candles left + 10 right"""
    df = df.copy()
    df['swing'] = None

    for i in range(LOOKBACK_CANDLES, len(df) - LOOKBACK_CANDLES):
        left = df.iloc[i-LOOKBACK_CANDLES:i]['high'].max()
        right = df.iloc[i+1:i+LOOKBACK_CANDLES+1]['high'].max()
        current_high = df.iloc[i]['high']

        if current_high >= left and current_high >= right:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'

        left_low = df.iloc[i-LOOKBACK_CANDLES:i]['low'].min()
        right_low = df.iloc[i+1:i+LOOKBACK_CANDLES+1]['low'].min()
        current_low = df.iloc[i]['low']

        if current_low <= left_low and current_low <= right_low:
            df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'

    return df

def calculate_atr(df, period=14):
    """Calculate ATR"""
    high = df['high']
    low = df['low']
    close = df['close']

    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))

    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=period).mean()
    return atr

def run_backtest(symbol, exchange, timeframe='5m', hours=24):
    """Run backtest for a single market"""
    print(f"\n{'='*50}")
    print(f"Testing: {symbol}")
    print(f"{'='*50}")

    try:
        # Fetch data - last 48 hours to have enough history
        since = exchange.milliseconds() - (hours * 2 * 60 * 60 * 1000)
        ohlcv = exchange.fetch_ohlcv(MARKETS[symbol], timeframe, since=since, limit=500)

        if len(ohlcv) < 50:
            print(f"  Not enough data: {len(ohlcv)} candles")
            return None

        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')

        # Keep only last 24 hours for backtest
        df = df.tail(hours * 12)  # 5m candles = 12 per hour

        # Calculate ATR
        df['atr'] = calculate_atr(df)
        df['atr'] = df['atr'].fillna(df['atr'].mean())

        # Detect swing highs/lows
        df = detect_swing_high_low(df)

        # Trading simulation
        capital = 10000
        trades = []
        position = None

        spread = SPREAD_PCT.get(symbol, 0.0001)

        for i in range(LOOKBACK_CANDLES + 1, len(df) - 1):
            row = df.iloc[i]
            current_price = row['close']
            atr = row['atr']
            swing = row['swing']

            # Skip if no swing or no ATR
            if pd.isna(swing) or pd.isna(atr) or atr == 0:
                continue

            # Entry with spread + fee + slippage
            entry = current_price * (1 + spread + FEE_PCT + SLIPPAGE)

            if swing == 'SWING_HIGH':
                # SHORT
                stop = entry + atr * (1 + SLIPPAGE)
                target = entry - (atr * RR_MULTIPLIER) * (1 - SLIPPAGE)

                # Check if stop or target hit before current candle
                # For simplicity, check next candle
                if i + 1 < len(df):
                    next_row = df.iloc[i + 1]
                    next_price = next_row['close']

                    if next_price >= stop:
                        # Stopped - lose 1%
                        capital *= (1 - RISK_PCT)
                        trades.append({'type': 'SHORT', 'result': 'STOPPED', 'pnl': -RISK_PCT})
                    elif next_price <= target:
                        # Target hit - win 3%
                        capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                        trades.append({'type': 'SHORT', 'result': 'TAKE_PROFIT', 'pnl': RISK_PCT * RR_MULTIPLIER})

            elif swing == 'SWING_LOW':
                # LONG
                stop = entry - atr * (1 + SLIPPAGE)
                target = entry + (atr * RR_MULTIPLIER) * (1 - SLIPPAGE)

                if i + 1 < len(df):
                    next_row = df.iloc[i + 1]
                    next_price = next_row['close']

                    if next_price <= stop:
                        capital *= (1 - RISK_PCT)
                        trades.append({'type': 'LONG', 'result': 'STOPPED', 'pnl': -RISK_PCT})
                    elif next_price >= target:
                        capital *= (1 + RISK_PCT * RR_MULTIPLIER)
                        trades.append({'type': 'LONG', 'result': 'TAKE_PROFIT', 'pnl': RISK_PCT * RR_MULTIPLIER})

        wins = sum(1 for t in trades if t['result'] == 'TAKE_PROFIT')
        losses = sum(1 for t in trades if t['result'] == 'STOPPED')
        total = len(trades)
        win_rate = (wins / total * 100) if total > 0 else 0
        pnl_pct = (capital - 10000) / 10000 * 100

        print(f"  Trades: {total}")
        print(f"  Wins: {wins} | Losses: {losses}")
        print(f"  Win Rate: {win_rate:.1f}%")
        print(f"  PnL: {pnl_pct:+.2f}%")
        print(f"  Final Capital: ${capital:,.2f}")

        return {
            'symbol': symbol,
            'trades': total,
            'wins': wins,
            'losses': losses,
            'win_rate': win_rate,
            'pnl_pct': pnl_pct,
            'final_capital': capital
        }

    except Exception as e:
        print(f"  Error: {e}")
        return None

# Main
print("="*60)
print("CLAWBOT 24-HOUR BACKTEST")
print(f"Risk per trade: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")
print("="*60)

# Initialize exchange (Gate.io)
exchange = ccxt.gate({'enableRateLimit': True})

results = []
for symbol in MARKETS:
    result = run_backtest(symbol, exchange, hours=24)
    if result:
        results.append(result)

# Combined results
print("\n" + "="*60)
print("COMBINED RESULTS")
print("="*60)

total_trades = sum(r['trades'] for r in results)
total_wins = sum(r['wins'] for r in results)
total_losses = sum(r['losses'] for r in results)
combined_wr = (total_wins / total_trades * 100) if total_trades > 0 else 0

# Calculate combined PnL (starting with $10k each, then combining)
combined_capital = sum(r['final_capital'] for r in results)
combined_pnl = (combined_capital - 60000) / 60000 * 100  # 6 markets * $10k

print(f"\nTotal Trades: {total_trades}")
print(f"Total Wins: {total_wins} | Total Losses: {total_losses}")
print(f"Combined Win Rate: {combined_wr:.1f}%")
print(f"\nCombined PnL: {combined_pnl:+.2f}%")
print(f"Combined Final Capital: ${combined_capital:,.2f}")
print(f"(Started with $10,000 per market = $60,000 total)")

# Summary table
print("\n" + "="*60)
print("SUMMARY BY MARKET")
print("="*60)
print(f"{'Market':<10} {'Trades':<8} {'W/L':<8} {'Win%':<8} {'PnL%':<10}")
print("-"*50)
for r in results:
    print(f"{r['symbol']:<10} {r['trades']:<8} {r['wins']}/{r['losses']:<6} {r['win_rate']:<8.1f} {r['pnl_pct']:+.2f}%")
