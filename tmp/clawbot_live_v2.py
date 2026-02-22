#!/usr/bin/env python3
"""
CLAWBOT LIVE Trading Monitor
Ghost to the Post Strategy - REAL MONEY TRADING
Matches paper trading exactly
"""

import ccxt
import pandas as pd
import json
import os
import sys
import time
import requests
from datetime import datetime

# ==================== CONFIGURATION ====================
# Exchange Settings - CHANGE THIS TO 'gate' or 'kucoin'
EXCHANGE = 'gate'

# API Keys - REPLACE WITH YOUR KEYS
KUCOIN_API_KEY = 'YOUR_KUCOIN_API_KEY'
KUCOIN_API_SECRET = 'YOUR_KUCOIN_API_SECRET'
KUCOIN_PASSPHRASE = 'YOUR_KUCOIN_PASSPHRASE'

GATE_API_KEY = 'YOUR_GATE_API_KEY'
GATE_API_SECRET = 'YOUR_GATE_API_SECRET'

# Trading Settings - Same as paper
SYMBOLS = ['BTC-USD', 'QQQ', 'TSLA', 'SOL', 'ETH', 'XRP']
TIMEFRAME = '5m'
RISK_PCT = 0.15  # 15% risk - matches paper
RR_MULTIPLIER = 3  # 1:3 Risk:Reward
ATR_PERIOD = 14
CHECK_INTERVAL = 15  # Same as paper
SLIPPAGE_BUFFER = 0.001

# Exchange fees
FEE_PCT = 0.002  # Gate 0.2%
SPREAD_PCT = 0.0003

# Telegram
TELEGRAM_TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
TELEGRAM_CHAT_ID = '5284661901'

# Files
DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_live_trades.json'
LOG_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_live.log'

# State
PAUSED = False
PAUSE_UNTIL = None
# ==================== END CONFIG ====================

# Initialize exchange
exchange = None
kucoin = None
gate = None

def init_exchange():
    global exchange, kucoin, gate
    kucoin = ccxt.kucoin({'enableRateLimit': True})
    gate = ccxt.gate({'enableRateLimit': True})

    if EXCHANGE == 'kucoin':
        if KUCOIN_API_KEY == 'YOUR_KUCOIN_API_KEY':
            print("ERROR: Please set KuCoin API keys in config!")
            return False
        exchange = ccxt.kucoin({
            'apiKey': KUCOIN_API_KEY,
            'secret': KUCOIN_API_SECRET,
            'password': KUCOIN_PASSPHRASE,
            'enableRateLimit': True,
        })
    elif EXCHANGE == 'gate':
        if GATE_API_KEY == 'YOUR_GATE_API_KEY':
            print("ERROR: Please set Gate API keys in config!")
            return False
        exchange = ccxt.gate({
            'apiKey': GATE_API_KEY,
            'secret': GATE_API_SECRET,
            'enableRateLimit': True,
        })
    return True

# Symbol mappings
crypto_symbols = {'BTC-USD': ('BTC/USDT', kucoin), 'ETH-USD': ('ETH/USDT', kucoin), 'SOL': ('SOL/USDT', gate), 'XRP': ('XRP/USDT', gate)}
stock_symbols = {'QQQ': ('QQQX/USDT', gate), 'TSLA': ('TSLAON/USDT', gate)}

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": msg}, timeout=10)
    except:
        pass

def log(msg):
    timestamp = datetime.now().strftime('%H:%M:%S')
    line = f"[{timestamp}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, 'a') as f:
        f.write(line + '\n')

def load_trades():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'trades': [], 'capital': 1000, 'start_time': datetime.now().isoformat()}

def save_trades(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2, default=str)

def get_atr(df, period=14):
    tr1 = df['high'] - df['low']
    tr2 = abs(df['high'] - df['close'].shift(1))
    tr3 = abs(df['low'] - df['close'].shift(1))
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(period).mean()

def fetch_ohlcv(symbol, timeframe, limit=200):
    if symbol in crypto_symbols:
        cc, ex = crypto_symbols[symbol]
    elif symbol in stock_symbols:
        cc, ex = stock_symbols[symbol]
    else:
        cc = f"{symbol}/USDT"
        ex = exchange

    try:
        ohlcv = ex.fetch_ohlcv(cc, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df.set_index('timestamp', inplace=True)
        return df
    except Exception as e:
        log(f"Fetch error: {e}")
        return None

def detect_swings(df):
    """Same as paper - Ghost to the Post 21 candles"""
    df = df.copy()
    df['swing'] = None
    i = len(df) - 1
    if i < 20:
        return df
    # Swing High: current high is highest of past 21 candles
    if df['high'].iloc[i] >= df['high'].iloc[i-20:i+1].max():
        df.iloc[i, df.columns.get_loc('swing')] = 'SWING_HIGH'
    # Swing Low: current low is lowest of past 21 candles
    if df['low'].iloc[i] <= df['low'].iloc[i-20:i+1].min():
        df.iloc[i, df.columns.get_loc('swing')] = 'SWING_LOW'
    return df

def check_symbol(symbol):
    try:
        df = fetch_ohlcv(symbol, TIMEFRAME)
        if df is None or len(df) < 30:
            return None, "No data"

        df['atr'] = get_atr(df, ATR_PERIOD)
        df = detect_swings(df)

        if df.iloc[-1]['swing']:
            latest = df.iloc[-1]
            return {
                'symbol': symbol,
                'type': latest['swing'],
                'price': latest['close'],
                'current_price': latest['close'],
                'atr': latest['atr']
            }, None
        return None, "No signal"
    except Exception as e:
        return None, str(e)

def place_order(symbol, direction, entry, stop, target, position_size):
    """Place a real order"""
    try:
        cc = None
        if symbol in crypto_symbols:
            cc, _ = crypto_symbols[symbol]
        elif symbol in stock_symbols:
            cc, _ = stock_symbols[symbol]
        else:
            cc = f"{symbol}/USDT"

        if direction == 'SHORT':
            order = exchange.create_order(
                symbol=cc,
                type='limit',
                side='sell',
                amount=position_size,
                price=entry
            )
            log(f"Placed SELL order: {position_size} @ ${entry}")
            return order
        else:
            order = exchange.create_order(
                symbol=cc,
                type='limit',
                side='buy',
                amount=position_size,
                price=entry
            )
            log(f"Placed BUY order: {position_size} @ ${entry}")
            return order
    except Exception as e:
        log(f"Order error: {e}")
        send_telegram(f"❌ Order failed: {e}")
        return None

def close_position_live(symbol, direction, amount):
    """Close position at market"""
    try:
        cc = None
        if symbol in crypto_symbols:
            cc, _ = crypto_symbols[symbol]
        elif symbol in stock_symbols:
            cc, _ = stock_symbols[symbol]
        else:
            cc = f"{symbol}/USDT"

        if direction == 'SHORT':
            order = exchange.create_market_order(cc, 'buy', amount)
        else:
            order = exchange.create_market_order(cc, 'sell', amount)
        log(f"Closed position: {direction} {amount}")
        return order
    except Exception as e:
        log(f"Close error: {e}")
        return None

def main():
    log("=" * 50)
    log("CLAWBOT LIVE TRADING STARTED")
    log(f"Exchange: {EXCHANGE}")
    log(f"Symbols: {SYMBOLS}")
    log(f"Risk: {RISK_PCT*100}% | RR: 1:{RR_MULTIPLIER}")
    log("=" * 50)

    if not init_exchange():
        send_telegram("❌ LIVE TRADING FAILED: Check API keys")
        return

    send_telegram(f"🤖 CLAWBOT LIVE Started\n\nExchange: {EXCHANGE}\nSymbols: {len(SYMBOLS)}\nRisk: {RISK_PCT*100}%")

    data = load_trades()
    log(f"Loaded {len(data['trades'])} trades, capital: ${data.get('capital', 1000):.2f}")

    while True:
        try:
            if PAUSED and PAUSE_UNTIL and time.time() > PAUSE_UNTIL:
                PAUSED = False
                PAUSE_UNTIL = None
                send_telegram("▶️ Auto-resumed")

            if PAUSED:
                time.sleep(CHECK_INTERVAL)
                continue

            for symbol in SYMBOLS:
                log(f"Checking {symbol}...")
                signal_info, error = check_symbol(symbol)

                # Check open positions FIRST (same as paper)
                open_positions = [t for t in data['trades'] if t.get('status') == 'OPEN' and t.get('symbol') == symbol]

                if open_positions:
                    existing = open_positions[0]
                    # Get current price
                    if signal_info:
                        current = signal_info['current_price']
                    else:
                        try:
                            if symbol in crypto_symbols:
                                cc, ex = crypto_symbols[symbol]
                            elif symbol in stock_symbols:
                                cc, ex = stock_symbols[symbol]
                            current = ex.fetch_ticker(cc)['last']
                        except:
                            continue

                    if existing['status'] == 'OPEN':
                        if existing['direction'] == 'SHORT':
                            if current >= existing['stop']:
                                # Stop hit - CLOSE POSITION LIVE
                                close_position_live(symbol, existing['direction'], existing['position_size'])
                                existing['status'] = 'STOPPED'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = -RISK_PCT * 100
                                data['capital'] *= (1 - RISK_PCT)
                                log(f"🔴 {symbol} SHORT STOPPED")
                                send_telegram(f"🔴 {symbol} STOPPED\nP&L: -{RISK_PCT*100}%")
                                save_trades(data)
                            elif current <= existing['target']:
                                # Target hit - CLOSE POSITION LIVE
                                close_position_live(symbol, existing['direction'], existing['position_size'])
                                existing['status'] = 'TAKE_PROFIT'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                                data['capital'] *= (1 + RISK_PCT * RR_MULTIPLIER)
                                log(f"🟢 {symbol} SHORT TARGET HIT")
                                send_telegram(f"🟢 {symbol} TARGET HIT\nP&L: +{RISK_PCT*100*RR_MULTIPLIER}%")
                                save_trades(data)
                        else:  # LONG
                            if current <= existing['stop']:
                                close_position_live(symbol, existing['direction'], existing['position_size'])
                                existing['status'] = 'STOPPED'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = -RISK_PCT * 100
                                data['capital'] *= (1 - RISK_PCT)
                                log(f"🔴 {symbol} LONG STOPPED")
                                send_telegram(f"🔴 {symbol} STOPPED\nP&L: -{RISK_PCT*100}%")
                                save_trades(data)
                            elif current >= existing['target']:
                                close_position_live(symbol, existing['direction'], existing['position_size'])
                                existing['status'] = 'TAKE_PROFIT'
                                existing['close_time'] = datetime.now().isoformat()
                                existing['close_price'] = current
                                existing['pnl_pct'] = RISK_PCT * 100 * RR_MULTIPLIER
                                data['capital'] *= (1 + RISK_PCT * RR_MULTIPLIER)
                                log(f"🟢 {symbol} LONG TARGET HIT")
                                send_telegram(f"🟢 {symbol} TARGET HIT\nP&L: +{RISK_PCT*100*RR_MULTIPLIER}%")
                                save_trades(data)

                # Check for new signals (if no open position)
                elif signal_info and not open_positions:
                    direction = 'SHORT' if signal_info['type'] == 'SWING_HIGH' else 'LONG'
                    entry = signal_info['current_price'] * (1 + SPREAD_PCT + FEE_PCT)

                    if direction == 'SHORT':
                        stop = entry + signal_info['atr'] * (1 + SLIPPAGE_BUFFER)
                        target = entry - (signal_info['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE_BUFFER)
                    else:
                        stop = entry - signal_info['atr'] * (1 + SLIPPAGE_BUFFER)
                        target = entry + (signal_info['atr'] * RR_MULTIPLIER) * (1 - SLIPPAGE_BUFFER)

                    risk_amount = data['capital'] * RISK_PCT
                    position_size = risk_amount / abs(entry - stop)

                    # Place real order
                    order = place_order(symbol, direction, entry, stop, target, position_size)

                    if order:
                        trade = {
                            'time': datetime.now().isoformat(),
                            'symbol': symbol,
                            'type': signal_info['type'],
                            'direction': direction,
                            'entry': entry,
                            'stop': stop,
                            'target': target,
                            'position_size': position_size,
                            'order_id': order.get('id'),
                            'status': 'OPEN'
                        }
                        data['trades'].append(trade)
                        save_trades(data)

                        log(f"🟢 {symbol} {direction} @ ${entry}")
                        send_telegram(f"🟢 {symbol} {direction}\nEntry: ${entry:.2f}\nStop: ${stop:.2f}\nTarget: ${target:.2f}")

            time.sleep(CHECK_INTERVAL)

        except Exception as e:
            log(f"ERROR: {e}")
            send_telegram(f"⚠️ Error: {e}")
            time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
