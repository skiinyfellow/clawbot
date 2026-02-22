#!/usr/bin/env python3
"""
CLAWBOT LIVE Trading Monitor
Ghost to the Post Strategy - REAL MONEY TRADING
Risk: $10 per trade | RR: 1:3
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import os
import requests
import time

# ==================== CONFIGURATION ====================
# Exchange Settings
EXCHANGE = 'kucoin'  # 'kucoin' or 'gate'

# API Keys - REPLACE WITH YOUR KEYS
KUCOIN_API_KEY = 'YOUR_KUCOIN_API_KEY'
KUCOIN_API_SECRET = 'YOUR_KUCOIN_API_SECRET'
KUCOIN_PASSPHRASE = 'YOUR_KUCOIN_PASSPHRASE'

GATE_API_KEY = 'YOUR_GATE_API_KEY'
GATE_API_SECRET = 'YOUR_GATE_API_SECRET'

# Trading Settings
SYMBOLS = ['BTC/USDT']  # Live symbol
TIMEFRAME = '5m'
RISK_AMOUNT = 10        # $10 risk per trade
RR_MULTIPLIER = 3       # 1:3 Risk:Reward
ATR_PERIOD = 14
CHECK_INTERVAL = 60      # Check every 60 seconds

# Safety Limits
MAX_TRADES_PER_DAY = 10
MAX_DAILY_LOSS = 50     # Stop if daily loss exceeds $50

# Telegram
TELEGRAM_TOKEN = '8422964344:AAHswTUoFZ4ugI4lpvUwHG5qeMa0LLY95L4'
TELEGRAM_CHAT_ID = '5284661901'

# Files
DATA_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_live_trades.json'
LOG_FILE = '/home/node/a0/workspace/c2a978d1-e9c7-41cb-931a-3360100007ca-workspace/tmp/clawbot_live.log'
# ==================== END CONFIG ====================

# Initialize exchange
exchange = None

def init_exchange():
    global exchange
    if EXCHANGE == 'kucoin':
        exchange = ccxt.kucoin({
            'apiKey': KUCOIN_API_KEY,
            'secret': KUCOIN_API_SECRET,
            'password': KUCOIN_PASSPHRASE,
            'enableRateLimit': True,
        })
    elif EXCHANGE == 'gate':
        exchange = ccxt.gate({
            'apiKey': GATE_API_KEY,
            'secret': GATE_API_SECRET,
            'enableRateLimit': True,
        })

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
        requests.post(url, data=data, timeout=10)
    except Exception as e:
        log(f"Telegram error: {e}")

def log(msg):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_FILE, 'a') as f:
        f.write(line + '\n')

def get_balance():
    """Get account balance"""
    try:
        if EXCHANGE == 'kucoin':
            balance = exchange.fetch_balance()
            return balance['total'].get('USDT', 0)
        elif EXCHANGE == 'gate':
            balance = exchange.fetch_balance()
            return balance['total'].get('USDT', 0)
    except Exception as e:
        log(f"Balance error: {e}")
        return 0

def fetch_ohlcv(symbol, timeframe='5m', limit=200):
    """Fetch OHLCV data"""
    try:
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        return df
    except Exception as e:
        log(f"Fetch error: {e}")
        return None

def get_atr(df, period=14):
    high = df['high']
    low = df['low']
    close = df['close']
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(period).mean()
    return atr

def detect_swing_high_low(df):
    signals = []
    for i in range(10, len(df) - 10):
        current = df.iloc[i]
        left = df.iloc[i-10:i]
        right = df.iloc[i+1:i+11]

        if current['high'] > left['high'].max() and current['high'] > right['high'].max():
            signals.append(('SWING_HIGH', i, current['high'], current.name))
        elif current['low'] < left['low'].min() and current['low'] < right['low'].min():
            signals.append(('SWING_LOW', i, current['low'], current.name))
    return signals

def load_trades():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'trades': [], 'capital': get_balance(), 'start_time': datetime.now().isoformat()}

def save_trades(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2, default=str)

def place_order(symbol, direction, entry, stop, target, position_size):
    """Place a real order"""
    try:
        order_type = 'limit'

        if direction == 'SHORT':
            # Sell/Short
            order = exchange.create_order(
                symbol=symbol,
                type=order_type,
                side='sell',
                amount=position_size,
                price=entry
            )
            log(f"Placed SELL order: {position_size} @ ${entry}")
            return order
        else:
            # Buy/Long
            order = exchange.create_order(
                symbol=symbol,
                type=order_type,
                side='buy',
                amount=position_size,
                price=entry
            )
            log(f"Placed BUY order: {position_size} @ ${entry}")
            return order
    except Exception as e:
        log(f"Order error: {e}")
        return None

def check_order_filled(order_id, symbol, direction):
    """Check if order is filled"""
    try:
        order = exchange.fetch_order(order_id, symbol)
        if order['status'] == 'closed':
            return True, order['price']
        return False, None
    except:
        return False, None

def close_position(symbol, direction, amount):
    """Close position at market"""
    try:
        if direction == 'SHORT':
            # Buy to cover
            order = exchange.create_market_order(symbol, 'buy', amount)
        else:
            # Sell to close
            order = exchange.create_market_order(symbol, 'sell', amount)
        log(f"Closed position: {direction} {amount}")
        return order
    except Exception as e:
        log(f"Close error: {e}")
        return None

def check_daily_limits(trades):
    """Check if we've hit daily limits"""
    today = datetime.now().strftime('%Y-%m-%d')
    daily_trades = [t for t in trades if t.get('time', '').startswith(today)]

    if len(daily_trades) >= MAX_TRADES_PER_DAY:
        return True, "Max trades per day"

    daily_pnl = sum(t.get('pnl', 0) for t in daily_trades)
    if daily_pnl <= -MAX_DAILY_LOSS:
        return True, f"Max daily loss: ${daily_pnl}"

    return False, None

def main():
    log("=" * 50)
    log("CLAWBOT LIVE TRADING MONITOR STARTED")
    log(f"Exchange: {EXCHANGE}")
    log(f"Risk: ${RISK_AMOUNT} per trade")
    log(f"RR: 1:{RR_MULTIPLIER}")
    log("=" * 50)

    init_exchange()

    # Verify API
    balance = get_balance()
    if balance <= 0:
        log(f"ERROR: No balance! Got ${balance}")
        send_telegram(f"❌ LIVE TRADING FAILED: No balance or invalid API keys")
        return
    log(f"Account balance: ${balance:.2f}")

    data = load_trades()
    last_signals = {}
    last_report = datetime.now()

    while True:
        log(f"--- Checking {datetime.now().strftime('%H:%M:%S')} ---")

        # Check daily limits
        limit_hit, reason = check_daily_limits(data.get('trades', []))
        if limit_hit:
            log(f"Daily limit hit: {reason}")
            send_telegram(f"⚠️ Daily limit reached: {reason}")
            time.sleep(3600)  # Sleep 1 hour
            continue

        for symbol in SYMBOLS:
            df = fetch_ohlcv(symbol)
            if df is None:
                continue

            df['atr'] = get_atr(df, ATR_PERIOD)
            signals = detect_swing_high_low(df)

            if not signals:
                continue

            latest = signals[-1]
            sig_type, idx, sig_price, timestamp = latest

            sig_key = f"{symbol}_{sig_type}_{sig_price}"

            # Check for existing open position
            open_trade = None
            for t in data.get('trades', []):
                if t.get('status') == 'OPEN' and t.get('symbol') == symbol:
                    open_trade = t
                    break

            if open_trade:
                # Manage existing position
                try:
                    current_price = exchange.fetch_ticker(symbol)['last']
                except:
                    current_price = df.iloc[-1]['close']

                entry = open_trade['entry']
                stop = open_trade['stop']
                target = open_trade['target']
                direction = open_trade['direction']

                exited = False

                if direction == 'SHORT':
                    if current_price >= stop:
                        # Stop hit
                        pnl = -RISK_AMOUNT
                        open_trade['status'] = 'STOPPED'
                        open_trade['close_time'] = datetime.now().isoformat()
                        open_trade['close_price'] = current_price
                        open_trade['pnl'] = pnl
                        exited = True
                        log(f"STOPPED: {symbol} @ ${current_price}")
                        send_telegram(f"🔴 STOPPED {symbol}\nEntry: ${entry}\nExit: ${current_price}\nP&L: -${RISK_AMOUNT}")
                    elif current_price <= target:
                        # Target hit
                        pnl = RISK_AMOUNT * RR_MULTIPLIER
                        open_trade['status'] = 'TAKE_PROFIT'
                        open_trade['close_time'] = datetime.now().isoformat()
                        open_trade['close_price'] = current_price
                        open_trade['pnl'] = pnl
                        exited = True
                        log(f"TAKE PROFIT: {symbol} @ ${current_price}")
                        send_telegram(f"🟢 TAKE PROFIT {symbol}\nEntry: ${entry}\nExit: ${current_price}\nP&L: +${pnl}")
                else:  # LONG
                    if current_price <= stop:
                        pnl = -RISK_AMOUNT
                        open_trade['status'] = 'STOPPED'
                        open_trade['close_time'] = datetime.now().isoformat()
                        open_trade['close_price'] = current_price
                        open_trade['pnl'] = pnl
                        exited = True
                        log(f"STOPPED: {symbol} @ ${current_price}")
                        send_telegram(f"🔴 STOPPED {symbol}\nEntry: ${entry}\nExit: ${current_price}\nP&L: -${RISK_AMOUNT}")
                    elif current_price >= target:
                        pnl = RISK_AMOUNT * RR_MULTIPLIER
                        open_trade['status'] = 'TAKE_PROFIT'
                        open_trade['close_time'] = datetime.now().isoformat()
                        open_trade['close_price'] = current_price
                        open_trade['pnl'] = pnl
                        exited = True
                        log(f"TAKE PROFIT: {symbol} @ ${current_price}")
                        send_telegram(f"🟢 TAKE PROFIT {symbol}\nEntry: ${entry}\nExit: ${current_price}\nP&L: +${pnl}")

                if exited:
                    save_trades(data)
            elif sig_key not in last_signals:
                # New signal - enter trade
                atr = df.iloc[-1]['atr']

                if sig_type == 'SWING_HIGH':
                    direction = 'SHORT'
                    entry = sig_price
                    stop = entry + atr
                    target = entry - (atr * RR_MULTIPLIER)
                else:
                    direction = 'LONG'
                    entry = sig_price
                    stop = entry - atr
                    target = entry + (atr * RR_MULTIPLIER)

                # Calculate position size based on $10 risk
                stop_distance = abs(entry - stop)
                position_size = RISK_AMOUNT / stop_distance

                log(f"NEW SIGNAL: {symbol} {direction}")
                log(f"  Entry: ${entry:.2f}, Stop: ${stop:.2f}, Target: ${target:.2f}")
                log(f"  Position size: {position_size:.6f} BTC")

                # Send signal alert (NOTIFY ONLY - await confirmation)
                # For fully automated, uncomment place_order below
                send_telegram(f"🎯 SIGNAL: {symbol} {direction}\nEntry: ${entry:.2f}\nStop: ${stop:.2f}\nTarget: ${target:.2f}\nSize: {position_size:.6f}\n\n⚠️ Awaiting manual confirmation...")

                # For demo/safety: just log the trade without placing real order
                # To enable live trading, uncomment:
                # order = place_order(symbol, direction, entry, stop, target, position_size)
                # if order:
                #     trade = {
                #         'time': datetime.now().isoformat(),
                #         'symbol': symbol,
                #         'type': sig_type,
                #         'direction': direction,
                #         'entry': entry,
                #         'stop': stop,
                #         'target': target,
                #         'position_size': position_size,
                #         'order_id': order['id'],
                #         'status': 'OPEN'
                #     }
                #     data['trades'].append(trade)
                #     save_trades(data)

                # For now, just track as signal (paper simulation of live)
                trade = {
                    'time': datetime.now().isoformat(),
                    'symbol': symbol,
                    'type': sig_type,
                    'direction': direction,
                    'entry': entry,
                    'stop': stop,
                    'target': target,
                    'position_size': position_size,
                    'status': 'OPEN',
                    'live': False  # Not actually placed yet
                }
                data['trades'].append(trade)
                save_trades(data)

                last_signals[sig_key] = trade

        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
